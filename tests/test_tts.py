"""VOICEVOX audio (Phase 3B) with the engine faked: VOICEVOX does not need to be running."""
import dataclasses
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from fastapi.testclient import TestClient

from backend.app import main
from backend.app.services import tts

FAKE_WAV = b"RIFF....WAVEfake"
FAKE_SPEAKERS = [
    {"name": "四国めたん", "speaker_uuid": "a", "styles": [{"name": "ノーマル", "id": 2}]},
    {"name": "ずんだもん", "speaker_uuid": "b",
     "styles": [{"name": "あまあま", "id": 1}, {"name": "ノーマル", "id": 3}]},
]


class FakeVoicevox:
    """Stands in for tts._request: records calls, answers like the real engine."""

    def __init__(self):
        self.calls = []
        self.down = False

    def __call__(self, method, url, body=None, timeout=tts.TIMEOUT):
        self.calls.append((method, url, body))
        if self.down:
            raise tts.VoicevoxDown("connection refused")
        if "/audio_query?" in url:
            return json.dumps({"accent_phrases": [], "speedScale": 1.0}).encode()
        if "/synthesis?" in url:
            return FAKE_WAV
        if url.endswith("/speakers"):
            return json.dumps(FAKE_SPEAKERS, ensure_ascii=False).encode()
        raise AssertionError(f"Unexpected VOICEVOX call: {method} {url}")


class TtsServiceTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.fake = FakeVoicevox()
        patch = mock.patch.object(tts, "_request", self.fake)
        patch.start()
        self.addCleanup(patch.stop)

    def test_first_play_asks_voicevox_second_play_uses_the_cache(self):
        wav, cached = tts.synthesize("http://vv", "これは本です。", 1, self.tmp.name)
        self.assertEqual((wav, cached), (FAKE_WAV, False))
        self.assertEqual(len(self.fake.calls), 2)                 # audio_query + synthesis
        self.assertIn("speaker=1", self.fake.calls[0][1])
        self.assertEqual(self.fake.calls[1][2]["speedScale"], 1.0)  # the plan is sent back
        wav, cached = tts.synthesize("http://vv", "これは本です。", 1, self.tmp.name)
        self.assertEqual((wav, cached), (FAKE_WAV, True))
        self.assertEqual(len(self.fake.calls), 2)                 # no new call
        self.assertEqual(list(Path(self.tmp.name).glob("*.tmp")), [])

    def test_another_speaker_is_another_cache_entry(self):
        tts.synthesize("http://vv", "本", 1, self.tmp.name)
        _, cached = tts.synthesize("http://vv", "本", 3, self.tmp.name)
        self.assertFalse(cached)

    def test_engine_down_raises_and_caches_nothing(self):
        self.fake.down = True
        with self.assertRaises(tts.VoicevoxDown):
            tts.synthesize("http://vv", "本", 1, self.tmp.name)
        self.assertEqual(list(Path(self.tmp.name).iterdir()), [])

    def test_speakers_are_simplified_and_named(self):
        voices = tts.list_speakers("http://vv")
        self.assertEqual(voices[1], {"name": "ずんだもん", "styles": [
            {"id": 1, "name": "あまあま"}, {"id": 3, "name": "ノーマル"}]})
        self.assertEqual(tts.speaker_name(voices, 3), "ずんだもん")
        self.assertIsNone(tts.speaker_name(voices, 99))


class TtsApiTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name)
        settings = dataclasses.replace(
            main.settings, app_db_path=root / "tutor.sqlite3", voicevox_speaker=1,
            extra_index_path=root / "no_extra_index.sqlite3", classifier_dir=root / "no_model")
        self.fake = FakeVoicevox()
        info = {"config": {"model": "embeddinggemma:300m"}, "complete": True, "dimensions": 3}
        for patch in (mock.patch.object(main, "settings", settings),
                      mock.patch("backend.app.rag_adapter.load_index", return_value=(info, [])),
                      mock.patch.object(tts, "_request", self.fake)):
            patch.start()
            self.addCleanup(patch.stop)
        self.client = TestClient(main.app)
        self.client.__enter__()
        self.addCleanup(self.client.__exit__, None, None, None)
        self.cache = root / "tts_cache"

    def test_tts_returns_wav_and_caches_it(self):
        first = self.client.post("/api/tts", json={"text": "これは本です。"})
        self.assertEqual(first.status_code, 200)
        self.assertEqual(first.headers["content-type"], "audio/wav")
        self.assertEqual(first.content, FAKE_WAV)
        self.assertEqual(first.headers["x-tts-cache"], "miss")
        second = self.client.post("/api/tts", json={"text": "これは本です。"})
        self.assertEqual(second.headers["x-tts-cache"], "hit")
        self.assertEqual(len(list(self.cache.glob("*.wav"))), 1)

    def test_tts_uses_the_speaker_from_settings_or_the_request(self):
        self.client.post("/api/tts", json={"text": "本"})
        self.assertIn("speaker=1", self.fake.calls[0][1])
        self.client.post("/api/tts", json={"text": "本", "speaker": 3})
        self.assertIn("speaker=3", self.fake.calls[2][1])

    def test_tts_when_voicevox_is_closed_is_503(self):
        self.fake.down = True
        response = self.client.post("/api/tts", json={"text": "これは本です。"})
        self.assertEqual(response.status_code, 503)
        self.assertIn("VOICEVOX", response.json()["detail"])

    def test_tts_input_limits_are_422(self):
        for body in ({"text": "Saya makan nasi."}, {"text": ""}, {"text": "あ" * 201},
                     {"text": "本", "speaker": -1}):
            with self.subTest(body=body):
                self.assertEqual(self.client.post("/api/tts", json=body).status_code, 422)
        self.assertEqual(self.fake.calls, [])

    def test_speakers_gives_the_credit_line(self):
        data = self.client.get("/api/tts/speakers").json()
        self.assertEqual(data["default_speaker"], 1)
        self.assertEqual(data["credit"], "VOICEVOX:ずんだもん")
        self.assertEqual(len(data["speakers"]), 2)

    def test_speakers_when_voicevox_is_closed_is_503(self):
        self.fake.down = True
        self.assertEqual(self.client.get("/api/tts/speakers").status_code, 503)


if __name__ == "__main__":
    unittest.main()
