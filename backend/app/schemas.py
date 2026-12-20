"""Shapes of the JSON the API accepts and returns. Pydantic checks them for us."""
from typing import Annotated, Literal, Optional

from pydantic import BaseModel, Field, model_validator

Level = Literal["N5", "N4", "N3", "N2", "N1"]


class SearchRequest(BaseModel):
    query: str = Field(min_length=1, max_length=1000)
    level: Optional[Level] = None
    level_mode: Literal["exact", "at_or_below"] = "exact"
    top_k: int = Field(default=5, ge=1, le=20)


class Hit(BaseModel):
    ref: str
    chunk_id: str
    jlpt_level: str
    pattern: Optional[str] = None
    score: float
    text: str
    source_url: Optional[str] = None


class SearchResponse(BaseModel):
    query: str
    level_filter: Optional[list[str]]
    embedding_model: str
    hits: list[Hit]
    timing_ms: dict[str, int]

class AskRequest(BaseModel):
    question: str = Field(min_length=1, max_length=1000)
    level: Optional[Level] = None
    level_mode: Literal["exact", "at_or_below"] = "exact"
    top_k: int = Field(default=3, ge=1, le=3)
    think: bool = False
    explain_lang: Literal["auto", "ms", "en"] = "auto"  # auto: follow the learner's input


class AskResponse(BaseModel):
    answer: str
    sources: list[Hit]
    warnings: list[str]
    truncated: bool
    model: str
    model_digest: Optional[str]
    timing_ms: dict[str, Optional[int]]
    eval_count: Optional[int]
    prompt_eval_count: Optional[int] = None
    item_id: Optional[str] = None
    explain_lang: Optional[str] = None  # the language actually used ("ms" or "en")


# ---- Practice (scaffolding) endpoints ----

class PracticeStartRequest(BaseModel):
    session_id: Optional[str] = None       # None = start a new session
    intended_meaning: Optional[str] = Field(default=None, min_length=1, max_length=500)
    attempt_ja: Optional[str] = Field(default=None, min_length=1, max_length=500)
    learner_level: Level = "N5"
    level_mode: Literal["exact", "at_or_below"] = "at_or_below"
    top_k: int = Field(default=3, ge=1, le=3)
    case_id: Optional[str] = None          # "case-01"... fills the two texts above if missing
    explain_lang: Literal["auto", "ms", "en"] = "auto"  # auto: follow the learner's input
    seed: Optional[int] = None

    @model_validator(mode="after")
    def needs_texts_or_case(self):
        if self.case_id is None and (self.intended_meaning is None or self.attempt_ja is None):
            raise ValueError("give intended_meaning and attempt_ja, or a case_id")
        return self


class PracticeTurnRequest(BaseModel):
    event: Literal["attempt", "help"]          # "help" = I'm still stuck, no new sentence
    attempt_ja: Optional[str] = Field(default=None, max_length=500)

    @model_validator(mode="after")
    def attempt_needs_text(self):
        if self.event == "attempt" and not (self.attempt_ja or "").strip():
            raise ValueError("an attempt needs attempt_ja")
        return self


class Verdict(BaseModel):
    attempt_is_correct: bool
    judged_by: Literal["reference", "llm", "case", "rule", "unparsed", "not_judged"]
    error_focus: Optional[str] = None
    llm_said_correct: Optional[bool] = None    # only when judged_by is "case"


class Sentence(BaseModel):                     # Tier 3 or solved only
    ja: str
    romaji: Optional[str] = None
    romaji_engine: Optional[str] = None
    ms: Optional[str] = None


class Guard(BaseModel):
    leak_checked: bool = False
    leak_detected: bool = False
    matched_pattern: Optional[str] = None
    regenerated: bool = False
    replaced: bool = False


class PracticeResponse(BaseModel):
    session_id: str
    item_id: str
    status: Literal["in_progress", "solved", "revealed"]
    tier: int
    tier_label: Optional[str] = None           # None at tier 0 (solved at once)
    bloom: Optional[str] = None
    verdict: Verdict
    message: str
    sentence: Optional[Sentence] = None
    sources: list[Hit]
    retrieval: dict
    level_estimate: dict
    generated_by: Literal["llm", "deterministic"]
    guard: Guard
    warnings: list[str]
    truncated: bool
    model: Optional[str] = None
    model_digest: Optional[str] = None
    seed: Optional[int] = None
    timing_ms: dict[str, Optional[int]]
    eval_count: Optional[int] = None
    prompt_eval_count: Optional[int] = None
    progress: Optional[dict] = None             # free practice only (adapt.progress)


class LevelChangeRequest(BaseModel):
    learner_level: Level                        # the level the learner accepted


# ---- Romaji for Japanese text shown in the UI ----

class AnnotateRequest(BaseModel):
    texts: list[Annotated[str, Field(max_length=200)]] = Field(min_length=1, max_length=20)


class Annotation(BaseModel):
    text: str
    romaji: str
    romaji_engine: str


class AnnotateResponse(BaseModel):
    items: list[Annotation]


# ---- Sentence difficulty estimate (Phase 3A) ----

class LevelRequest(BaseModel):
    text: str = Field(min_length=1, max_length=500)


class LevelResponse(BaseModel):
    available: bool
    label: Optional[Literal["N5", "N4", "N3", "N2", "N1"]] = None
    probs: Optional[dict[str, float]] = None
    model: Optional[dict] = None
    note: Optional[str] = None
    reason: Optional[str] = None       # only when available is false

# ---- Audio (Phase 3B) ----

class TtsRequest(BaseModel):
    text: str = Field(min_length=1, max_length=200)
    speaker: Optional[int] = Field(default=None, ge=0)  # None = VOICEVOX_SPEAKER from .env
