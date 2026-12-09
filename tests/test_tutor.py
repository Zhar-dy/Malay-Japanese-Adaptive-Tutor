"""Tests for practice turns, with Ollama faked (no model needed)."""
import json
import unittest
from types import SimpleNamespace
from unittest import mock

from backend.app import prompts
from backend.app.services import tutor

SETTINGS = SimpleNamespace(llm_base_url="http://fake", llm_model="qwen3.5:4b", llm_keep_alive="5m")
SOURCES = [{"ref": "S1", "chunk_id": "openjlpt:grammar:x", "jlpt_level": "N5", "text": "語順 rule"}]
HINT = {"attempt_is_correct": False, "error_focus": "word_order",
        "message": "Semak kedudukan kata kerja. Di mana ia patut berada? [S1]"}
CASE = {"intended_meaning_ms": "Saya makan nasi."}


class PracticeTurnTest(unittest.TestCase):
    def setUp(self):
        self.calls = []                     # every request the code sends to the fake Ollama
        self.reply = json.dumps(HINT, ensure_ascii=False)
        self.done_reason = "stop"
        patch = mock.patch("backend.app.ollama_client.call", side_effect=self.fake_ollama)
        patch.start()
        self.addCleanup(patch.stop)

    def fake_ollama(self, base_url, endpoint, payload=None, timeout=300):
        self.calls.append((endpoint, payload))
        if endpoint == "tags":
            return {"models": [{"name": SETTINGS.llm_model, "digest": "llm-digest"}]}
        return {"model": SETTINGS.llm_model, "message": {"content": self.reply},
                "done_reason": self.done_reason, "eval_count": 30, "prompt_eval_count": 900}

    def turn(self, **overrides):
        args = dict(tier=1, intended_meaning="Saya makan nasi.", attempt="私は食べますご飯を。",
                    previous_attempts=[], previous_hint="", sources=SOURCES, seed=None)
        args.update(overrides)
        return tutor.practice_turn(SETTINGS, **args)

    def chat_payload(self):
        return [payload for endpoint, payload in self.calls if endpoint == "chat"][0]

    def test_valid_json_gives_the_fields(self):
        result = self.turn()
        self.assertEqual(result["verdict"], {"attempt_is_correct": False, "judged_by": "llm",
                                             "error_focus": "word_order"})
        self.assertEqual(result["message"], HINT["message"])
        self.assertIsNone(result["corrected_ja"])
        self.assertEqual(result["warnings"], [])

    def test_invalid_json_is_reported_not_raised(self):
        self.reply = "Ini bukan JSON"
        result = self.turn()
        self.assertEqual(result["verdict"]["judged_by"], "unparsed")
        self.assertFalse(result["verdict"]["attempt_is_correct"])
        self.assertEqual(result["message"], "Ini bukan JSON")
        self.assertIn("unparsed_output", result["warnings"])

    def test_truncated_reply_is_warned(self):
        self.done_reason = "length"
        self.assertIn("generation_truncated", self.turn()["warnings"])

    def test_tier_3_returns_corrected_sentence(self):
        self.reply = json.dumps(dict(HINT, corrected_ja="私はご飯を食べます。",
                                     translation_ms="Saya makan nasi."), ensure_ascii=False)
        result = self.turn(tier=3)
        self.assertEqual(result["corrected_ja"], "私はご飯を食べます。")

    def test_request_shape(self):
        self.turn(tier=2)
        payload = self.chat_payload()
        self.assertIs(payload["think"], False)                       # top level
        self.assertEqual(payload["format"], prompts.tier_schema(2))  # top level
        self.assertEqual(payload["options"]["num_predict"], 384)     # Tier 2 limit
        self.assertNotIn("seed", payload["options"])

    def test_seed_goes_inside_options_when_given(self):
        self.turn(seed=42)
        self.assertEqual(self.chat_payload()["options"]["seed"], 42)

    def test_deterministic_solved_makes_no_model_call(self):
        result = tutor.deterministic_solved(CASE)
        self.assertEqual(self.calls, [])
        self.assertEqual(result["verdict"]["judged_by"], "reference")
        self.assertEqual(set(result), set(self.turn()))  # same keys as a model reply


class ParseTierReplyTest(unittest.TestCase):
    def test_wrong_type_is_rejected(self):
        text = json.dumps(dict(HINT, attempt_is_correct="no"))
        self.assertIsNone(tutor.parse_tier_reply(text, 1))

    def test_unknown_error_focus_is_rejected(self):
        text = json.dumps(dict(HINT, error_focus="spelling"))
        self.assertIsNone(tutor.parse_tier_reply(text, 1))

    def test_tier_3_needs_corrected_sentence(self):
        self.assertIsNone(tutor.parse_tier_reply(json.dumps(HINT), 3))


if __name__ == "__main__":
    unittest.main()