"""POST /api/level: JLPT difficulty estimate for one Japanese sentence (Phase 3A)."""
from fastapi import APIRouter, HTTPException, Request

from backend.app.schemas import LevelRequest, LevelResponse
from backend.app.services import level

router = APIRouter(prefix="/api")


@router.post("/level", response_model=LevelResponse, response_model_exclude_none=True)
def estimate_level(body: LevelRequest, request: Request):
    """Five probabilities (N5..N1) and the most likely level. When the model or its
    libraries are missing, the answer is {"available": false, "reason": ...}, never a guess."""
    if not level.has_japanese(body.text):
        raise HTTPException(422, "The text has no Japanese characters.")
    return request.app.state.level.estimate(body.text)
