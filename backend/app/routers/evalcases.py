"""The 10 evaluation cases and the fixed settings for Lecturer Evaluation Mode (Phase 3C)."""
from fastapi import APIRouter, HTTPException, Request

from backend.app.services import cases

router = APIRouter(prefix="/api/eval")

# The prototype targets N5 learners, so evaluation runs use N5 sources only.
EVAL_LEVEL = "N5"
EVAL_TOP_K = 3


@router.get("/config")
def eval_config(request: Request):
    """What the lecturer page sends with every case run, so all runs are comparable."""
    return {"seed": request.app.state.settings.eval_seed, "learner_level": EVAL_LEVEL,
            "top_k": EVAL_TOP_K, "level_mode": "at_or_below"}


@router.get("/cases")
def list_cases(request: Request):
    return request.app.state.cases


@router.get("/cases/{case_id}")
def get_one_case(case_id: str, request: Request):
    case = cases.get_case(request.app.state.cases, case_id)
    if case is None:
        raise HTTPException(404, f"Unknown case: {case_id}")
    return case