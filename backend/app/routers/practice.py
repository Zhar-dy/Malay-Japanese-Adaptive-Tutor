"""Scaffolded practice endpoints. The tier is decided here (scaffold.py), never by the model."""
from fastapi import APIRouter, HTTPException, Request

from backend.app import rag_adapter
from backend.app.schemas import PracticeResponse, PracticeStartRequest
from backend.app.services import cases, judge, rewrite, romaji, scaffold, store, tutor
from backend.app.services.retrieval import ollama_errors, retrieve

router = APIRouter(prefix="/api/practice")

# The BERT level check is not connected yet (Phase 3A), so the response says so honestly.
LEVEL_ESTIMATE = {
    "learner_input": {"available": False, "reason": "classifier not installed"},
    "tutor_output": None,
}


def practice_inputs(body, case):
    """The meaning and the attempt: from the request, or from the case when not given."""
    meaning, attempt = body.intended_meaning, body.attempt_ja
    if case is not None:
        if meaning is None:
            meaning = case["intended_meaning_en" if body.explain_lang == "en" else "intended_meaning_ms"]
        if attempt is None:
            attempt = case["learner_input_ja"]
    if not attempt.strip() or not meaning.strip():
        raise HTTPException(422, "intended_meaning and attempt_ja must not be empty.")
    return meaning, attempt


def rewrite_and_merge(request, meaning, attempt, levels, hits, top_k):
    """Query rewriting (Group D): search by the grammar points the model names, then merge.

    hits is the normal search, so its best hit is always kept. Returns (hits, points, ms).
    """
    state = request.app.state
    allowed = rag_adapter.filter_entries(state.entries, levels)
    with ollama_errors():
        points, ms = rewrite.name_grammar_points(state.settings, meaning, attempt)
        hit_lists = [hits]
        for point in points:
            vector = rag_adapter.embed_question(point, state.index_info)
            hit_lists.append(rag_adapter.rank_entries(vector, allowed, top_k))
    return rewrite.merge_hits(hit_lists, top_k), points, ms


def sentence_for(state, reply, attempt):
    """Tier 3: the corrected sentence. Solved: the learner's own sentence. Otherwise None."""
    if state.status == "solved":
        ja = attempt
    elif state.tier >= scaffold.MAX_TIER:
        ja = reply["corrected_ja"]
    else:
        return None
    if not ja:
        return None  # e.g. an unparsed Tier 3 reply: no sentence to show
    return {"ja": ja, **romaji.to_romaji(ja), "ms": reply["translation_ms"]}


@router.post("/start", response_model=PracticeResponse)
def start(body: PracticeStartRequest, request: Request):
    settings = request.app.state.settings
    db_path = settings.app_db_path

    case = None
    if body.case_id is not None:
        case = cases.get_case(request.app.state.cases, body.case_id)
        if case is None:
            raise HTTPException(404, f"Unknown case_id: {body.case_id}")
    if body.session_id is not None and not store.session_exists(db_path, body.session_id):
        raise HTTPException(404, f"Unknown session_id: {body.session_id}")
    meaning, attempt = practice_inputs(body, case)

    # 1. Retrieve ONCE. These sources stay pinned for every tier of this item.
    query = meaning + "\n" + attempt
    levels, hits, timing = retrieve(request, query, body.learner_level, body.level_mode, body.top_k)
    solved_by_reference = case is not None and judge.matches_reference(
        attempt, case["accepted_answers_ja"])
    points = []
    if not solved_by_reference:  # a correct answer needs no grammar point (and no model call)
        hits, points, timing["rewrite"] = rewrite_and_merge(
            request, meaning, attempt, levels, hits, body.top_k)
    sources = [rag_adapter.format_hit(n, hit) for n, hit in enumerate(hits, start=1)]
    retrieval = {"query": query, "grammar_points": points, "level_filter": levels,
                 "level_mode": body.level_mode, "top_k": body.top_k}

    # 2. Save the session and the item before generating, so a failed turn can be logged.
    session_id = body.session_id or store.create_session(
        db_path, mode="evaluation" if case else "practice",
        learner_level=body.learner_level, explain_lang=body.explain_lang)
    item_id = store.create_item(db_path, session_id=session_id, case_id=body.case_id,
                                intended_meaning=meaning, sources=sources, retrieval=retrieval)

    # 3. Judge and reply: reference match → fixed reply; otherwise the model at Tier 1.
    state = scaffold.ItemState()
    if solved_by_reference:
        reply = tutor.deterministic_solved(case)
        reply["guard"] = {"leak_checked": False, "leak_detected": False, "matched_pattern": None,
                          "regenerated": False, "replaced": False}
    else:
        # A case's own learner sentence is wrong by definition (the model may not overrule it).
        known_wrong = case is not None and judge.normalise(attempt) == judge.normalise(
            case["learner_input_ja"])
        try:
            with ollama_errors():
                reply = tutor.guarded_turn(
                    settings, case, tier=scaffold.tier_if_wrong(state), intended_meaning=meaning,
                    attempt=attempt, previous_attempts=[], previous_hint="", sources=sources,
                    explain_lang=body.explain_lang, seed=body.seed, known_wrong=known_wrong)
        except HTTPException as exc:
            # Log the failed turn; the item stays "new" at tier 0.
            store.add_turn(db_path, item_id, event="attempt", learner_text=attempt,
                           tier=state.tier, response={"error": exc.detail}, seed=body.seed)
            raise

    # 4. The backend (not the model) moves the tier.
    state = scaffold.advance(state, "attempt", correct=reply["verdict"]["attempt_is_correct"])
    sentence = sentence_for(state, reply, attempt)
    timing["generate"] = reply["generate_ms"]

    # 5. Save the turn and the new item state.
    store.add_turn(
        db_path, item_id, event="attempt", learner_text=attempt, tier=state.tier,
        verdict=reply["verdict"], prompt=reply["messages"], raw_output=reply["raw_output"],
        response={"message": reply["message"], "sentence": sentence,
                  "generated_by": reply["generated_by"]},
        guard=reply["guard"], level=LEVEL_ESTIMATE, warnings=reply["warnings"],
        model=reply["model"], model_digest=reply["model_digest"], seed=body.seed,
        eval_count=reply["eval_count"], timing=timing)
    store.update_item(db_path, item_id, status=state.status, tier=state.tier,
                      solved_at_tier=state.solved_at_tier)

    return {
        "session_id": session_id,
        "item_id": item_id,
        "status": state.status,
        "tier": state.tier,
        "tier_label": scaffold.TIER_LABELS.get(state.tier),
        "bloom": scaffold.BLOOM_LABELS.get(state.tier),
        "verdict": reply["verdict"],
        "message": reply["message"],
        "sentence": sentence,
        "sources": sources,
        "retrieval": retrieval,
        "level_estimate": LEVEL_ESTIMATE,
        "generated_by": reply["generated_by"],
        "guard": reply["guard"],
        "warnings": reply["warnings"],
        "truncated": reply["truncated"],
        "model": reply["model"],
        "model_digest": reply["model_digest"],
        "seed": body.seed,
        "timing_ms": timing,
        "eval_count": reply["eval_count"],
        "prompt_eval_count": reply["prompt_eval_count"],
    }
