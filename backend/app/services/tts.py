"""Japanese text-to-speech through the local VOICEVOX engine (Phase 3B).

VOICEVOX makes audio in two calls: /audio_query (text -> pronunciation plan, JSON) and
/synthesis (plan -> WAV). Each WAV is cached on disk, so a sentence played twice is made
only once. When the engine is closed, VoicevoxDown is raised and the page falls back to
the browser's own voice.
"""
import hashlib
import json
import threading
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

MAX_CHARS = 200
TIMEOUT = 30           # one sentence takes about 1-3 s on CPU; the first call loads the voice
SPEAKERS_TIMEOUT = 5


class VoicevoxDown(Exception):
    """The engine is not running or did not answer in time."""


class VoicevoxError(Exception):
    """The engine answered with an error (for example an unknown speaker id)."""


def _request(method, url, body=None, timeout=TIMEOUT):
    """One HTTP call to VOICEVOX; returns the raw bytes. Kept small so tests can replace it."""
    data = json.dumps(body).encode("utf-8") if body is not None else None
    if method == "POST" and data is None:
        data = b""  # /audio_query is a POST with its inputs in the URL
    request = urllib.request.Request(url, data=data, method=method,
                                     headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.read()
    except urllib.error.HTTPError as exc:  # must come first: HTTPError is also an OSError
        detail = exc.read().decode("utf-8", errors="replace")[:300]
        raise VoicevoxError(f"VOICEVOX returned HTTP {exc.code}: {detail}") from exc
    except (OSError, ValueError) as exc:   # refused, timed out, bad URL
        raise VoicevoxDown(str(exc)) from exc


def cache_key(text, speaker):
    return hashlib.sha256(f"{speaker}\n{text}".encode("utf-8")).hexdigest()


def synthesize(base_url, text, speaker, cache_dir):
    """WAV bytes for text, and True when they came from the cache."""
    path = Path(cache_dir) / f"{cache_key(text, speaker)}.wav"
    if path.is_file():
        return path.read_bytes(), True

    query_url = f"{base_url}/audio_query?" + urllib.parse.urlencode({"text": text, "speaker": speaker})
    query = json.loads(_request("POST", query_url))
    synthesis_url = f"{base_url}/synthesis?" + urllib.parse.urlencode({"speaker": speaker})
    wav = _request("POST", synthesis_url, body=query)

    # Write to a temporary name first, so a half-written file is never served from the cache.
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f"{path.stem}.{threading.get_ident()}.tmp")
    temporary.write_bytes(wav)
    temporary.replace(path)
    return wav, False


def list_speakers(base_url):
    """Every voice: [{"name": ..., "styles": [{"id": ..., "name": ...}]}]."""
    raw = json.loads(_request("GET", f"{base_url}/speakers", timeout=SPEAKERS_TIMEOUT))
    return [{"name": s["name"],
             "styles": [{"id": style["id"], "name": style["name"]} for style in s.get("styles", [])]}
            for s in raw]


def speaker_name(speakers, speaker_id):
    """The character name for a style id, for the credit line ("VOICEVOX:<name>")."""
    for speaker in speakers:
        if any(style["id"] == speaker_id for style in speaker["styles"]):
            return speaker["name"]
    return None
