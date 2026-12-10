"""Romaji for Japanese text the page shows (labelled "auto" in the UI). No model call."""
from fastapi import APIRouter

from backend.app.schemas import AnnotateRequest, AnnotateResponse
from backend.app.services import romaji

router = APIRouter(prefix="/api")


@router.post("/annotate", response_model=AnnotateResponse)
def annotate(body: AnnotateRequest):
    """Each text in order, with its romaji and the engine that made it."""
    return {"items": [{"text": text, **romaji.to_romaji(text)} for text in body.texts]}
