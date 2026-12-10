"""Audio for Japanese text (Phase 3B): POST /api/tts and GET /api/tts/speakers."""
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import Response

from backend.app.schemas import TtsRequest
from backend.app.services import romaji, tts

router = APIRouter(prefix="/api/tts")

DOWN_MESSAGE = "VOICEVOX is not running. Open it and retry, or use the browser voice."


def cache_dir(settings):
    """Next to the log database (data/app/tts_cache, git-ignored)."""
    return settings.app_db_path.parent / "tts_cache"


@router.post("")
def speak(body: TtsRequest, request: Request):
    """WAV audio for one Japanese text. Header X-TTS-Cache says "hit" or "miss"."""
    settings = request.app.state.settings
    text = body.text.strip()
    if not romaji.has_japanese(text):
        raise HTTPException(422, "The text has no Japanese characters.")
    speaker = settings.voicevox_speaker if body.speaker is None else body.speaker
    try:
        wav, cached = tts.synthesize(settings.voicevox_url, text, speaker, cache_dir(settings))
    except tts.VoicevoxDown as exc:
        raise HTTPException(503, DOWN_MESSAGE) from exc
    except tts.VoicevoxError as exc:
        raise HTTPException(502, str(exc)) from exc
    return Response(content=wav, media_type="audio/wav",
                    headers={"X-TTS-Cache": "hit" if cached else "miss"})


@router.get("/speakers")
def speakers(request: Request):
    """The voices VOICEVOX offers, the default one, and its credit line."""
    settings = request.app.state.settings
    try:
        voices = tts.list_speakers(settings.voicevox_url)
    except tts.VoicevoxDown as exc:
        raise HTTPException(503, DOWN_MESSAGE) from exc
    except tts.VoicevoxError as exc:
        raise HTTPException(502, str(exc)) from exc
    name = tts.speaker_name(voices, settings.voicevox_speaker)
    return {
        "default_speaker": settings.voicevox_speaker,
        "credit": f"VOICEVOX:{name}" if name else None,  # VOICEVOX terms ask for this credit
        "speakers": voices,
    }
