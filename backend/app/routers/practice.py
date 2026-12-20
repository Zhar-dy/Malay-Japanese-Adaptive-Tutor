"""Scaffolded practice endpoints. The tier is decided here (scaffold.py), never by the model."""
from fastapi import APIRouter, HTTPException, Request

from backend.app import rag_adapter
from backend.app.schemas import (LevelChangeRequest, PracticeResponse, PracticeStartRequest,
                                 PracticeTurnRequest)
from backend.app.services import (adapt, cases, judge, language, level, precheck, rewrite, romaji,
                                  scaffold, store, tutor)
from backend.app.services.retrieval import ollama_errors, retrieve

router = APIRouter(prefix="/api/practice")

NO_GUARD = {"leak_checked": False, "leak_detected": False, "matched_pattern": None,
            "regenerated": False, "replaced": False}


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
    require_japanese(attempt)
    return meaning, attempt


def require_japanese(attempt):
    """A romaji sentence gets a fixed message: no model call, nothing saved, the tier stays."""
    if not precheck.has_japanese(attempt):
        raise HTTPException(422, precheck.NEED_JAPANESE)


def rewrite_and_merge(request, meaning, attempt, levels, hits, top_k):
    """Query rewriting (Group D): search by the grammar points the model names, then merge.

    hits is the normal search, so its best hit is always kept. Returns (hits, points, ms).
    """
    state = request.app.state
    allowed = rag_adapter.filter_entries(state.entries, levels)
    with ollama_errors():
        points, ms = rewrite.name_grammar_points(state.settings, meaning, attempt)
        if precheck.find_wa_for_topic(attempt):  # 私わ: make sure the topic-particle rule is found
            points = [precheck.WA_GRAMMAR_POINT] + [p for p in points if p != precheck.WA_GRAMMAR_POINT]
        hit_lists = [hits]
        for point in points:
            vector = rag_adapter.embed_question(point, state.index_info)
            hit_lists.append(rag_adapter.rank_entries(vector, allowed, top_k))
    return rewrite.merge_hits(hit_lists, top_k), points, ms


def get_reply(settings, case, state, event, attempt, **turn_args):
    """One reply for this event: the fixed "Betul!" on a reference match, otherwise the model
    at the next tier (with the leak guard)."""
    if event == "attempt" and case is not None and judge.matches_reference(
            attempt, case["accepted_answers_ja"]):
        return dict(tutor.deterministic_solved(case, turn_args.get("explain_lang", "ms")),
                    guard=dict(NO_GUARD))

    # Known wrong: a case's own learner sentence, or "help" (the last attempt was already
    # judged wrong). The model is told so and may not overrule it.
    known_wrong = event == "help" or (case is not None and judge.normalise(attempt)
                                      == judge.normalise(case["learner_input_ja"]))
    # わ written for the topic particle (私わ) is always wrong: say where, so the hint aims there.
    wa_spot = precheck.find_wa_for_topic(attempt)
    with ollama_errors():
        reply = tutor.guarded_turn(settings, case, tier=scaffold.tier_if_wrong(state),
                                   attempt=attempt, known_wrong=known_wrong or bool(wa_spot),
                                   wa_spot=wa_spot, **turn_args)
    if wa_spot and not known_wrong and reply["verdict"]["judged_by"] == "case":
        reply["verdict"]["judged_by"] = "rule"  # wrong because of the わ check, not a case
    if event == "help":  # nothing new to judge
        reply["verdict"] = {"attempt_is_correct": False, "judged_by": "not_judged",
                            "error_focus": reply["verdict"]["error_focus"]}
    return reply


def sentence_for(state, reply, attempt, case):
    """Tier 3: the corrected sentence. Solved: the learner's own sentence. Otherwise None."""
    if state.status == "solved":
        ja = attempt
    elif state.tier >= scaffold.MAX_TIER:
        ja = reply["corrected_ja"]
    else:
        return None
    if not ja:
        return None  # e.g. an unparsed Tier 3 reply: no sentence to show
    # A case's own Malay meaning is the validated translation; otherwise the model's.
    ms = case["intended_meaning_ms"] if case else reply["translation_ms"]
    return {"ja": ja, **romaji.to_romaji(ja), "ms": ms}


def level_estimates(estimator, attempt, state, sentence, learner_level):
    """BERT estimates (Phase 3A) for the learner's sentence and, once the full correction is
    shown, for the tutor's sentence. Returns (level_estimate, extra warnings)."""
    learner = estimator.estimate(attempt)
    tutor = estimator.estimate(sentence["ja"]) if state.status == "revealed" and sentence else None
    warnings = []
    if tutor and tutor["available"] and level.harder_than(tutor["label"], learner_level):
        warnings.append(level.TUTOR_ABOVE_LEVEL)
    return {"learner_input": learner, "tutor_output": tutor}, warnings


def session_progress(db_path, session):
    """Fading + level suggestion across sentences (adapt.py). Free practice sessions only:
    evaluation runs every case the same way."""
    if not session or session["mode"] != "practice":
        return None
    return adapt.progress(store.session_items(db_path, session["id"]),
                          session["learner_level"] or "N5")


def play_turn(request, *, item, case, event, attempt, meaning, previous_attempts,
              previous_hint, explain_lang, seed, timing):
    """Shared by /start and /turn: reply → move the tier → save → response.

    If generation fails, the failed turn is saved and the tier does NOT move.
    """
    settings = request.app.state.settings
    db_path = settings.app_db_path
    state = scaffold.ItemState(item["status"], item["tier"], item["solved_at_tier"])
    if state.status in ("solved", "revealed"):
        raise HTTPException(409, f"This item is already {state.status}.")
    if event == "help" and state.status == "new":
        raise HTTPException(409, "Send an attempt before asking for help.")
    if event == "attempt":
        require_japanese(attempt)  # before anything is saved

    learner_text = attempt if event == "attempt" else None  # help adds no new sentence
    try:
        reply = get_reply(settings, case, state, event, attempt,
                          intended_meaning=meaning, previous_attempts=previous_attempts,
                          previous_hint=previous_hint, sources=item["sources"],
                          grammar_points=item["retrieval"].get("grammar_points"),
                          # Case items: the validated answer (hidden at Tiers 1-2, shown at 3).
                          reference_ja=case["accepted_answers_ja"][0] if case else None,
                          # Case items: the validated error type and note, so the hint aims right.
                          case_focus={"error_category": case["error_category"],
                                      "note": case.get("context_note")} if case else None,
                          explain_lang=explain_lang, seed=seed,
                          # Fading: decided when the item started (only Tier 1 uses it).
                          brief=bool(item["retrieval"].get("brief_hint")))
    except HTTPException as exc:
        store.add_turn(db_path, item["id"], event=event, learner_text=learner_text,
                       tier=state.tier, response={"error": exc.detail}, seed=seed)
        raise

    # The backend (not the model) moves the tier.
    state = scaffold.advance(state, event, correct=reply["verdict"]["attempt_is_correct"])
    sentence = sentence_for(state, reply, attempt, case)
    timing["generate"] = reply["generate_ms"]
    learner_level = (item.get("session") or {}).get("learner_level") or "N5"
    level_estimate, level_warnings = level_estimates(request.app.state.level, attempt, state,
                                                     sentence, learner_level)
    warnings = reply["warnings"] + level_warnings

    store.add_turn(
        db_path, item["id"], event=event, learner_text=learner_text,
        tier=state.tier, verdict=reply["verdict"], prompt=reply["messages"],
        raw_output=reply["raw_output"],
        response={"message": reply["message"], "sentence": sentence,
                  "generated_by": reply["generated_by"]},
        guard=reply["guard"], level=level_estimate, warnings=warnings,
        model=reply["model"], model_digest=reply["model_digest"], seed=seed,
        eval_count=reply["eval_count"], timing=timing)
    store.update_item(db_path, item["id"], status=state.status, tier=state.tier,
                      solved_at_tier=state.solved_at_tier)
    progress = session_progress(db_path, store.get_session(db_path, item["session_id"]))

    return {
        "session_id": item["session_id"],
        "item_id": item["id"],
        "status": state.status,
        "tier": state.tier,
        "tier_label": scaffold.TIER_LABELS.get(state.tier),
        "bloom": scaffold.BLOOM_LABELS.get(state.tier),
        "verdict": reply["verdict"],
        "message": reply["message"],
        "sentence": sentence,
        "sources": item["sources"],
        "retrieval": item["retrieval"],
        "level_estimate": level_estimate,
        "generated_by": reply["generated_by"],
        "guard": reply["guard"],
        "warnings": warnings,
        "truncated": reply["truncated"],
        "model": reply["model"],
        "model_digest": reply["model_digest"],
        "seed": seed,
        "timing_ms": timing,
        "eval_count": reply["eval_count"],
        "prompt_eval_count": reply["prompt_eval_count"],
        "progress": progress,
    }


@router.post("/start", response_model=PracticeResponse)
def start(body: PracticeStartRequest, request: Request):
    db_path = request.app.state.settings.app_db_path

    case = None
    if body.case_id is not None:
        case = cases.get_case(request.app.state.cases, body.case_id)
        if case is None:
            raise HTTPException(404, f"Unknown case_id: {body.case_id}")
    session = store.get_session(db_path, body.session_id) if body.session_id else None
    if body.session_id is not None and session is None:
        raise HTTPException(404, f"Unknown session_id: {body.session_id}")
    meaning, attempt = practice_inputs(body, case)
    # An existing session keeps its own level (it changes only when the learner accepts a
    # suggestion); a new session starts at the requested one.
    learner_level = (session or {}).get("learner_level") or body.learner_level
    # Fading: after 2 good sentences in a row, this sentence's first hint is shorter.
    progress = session_progress(db_path, session) if case is None else None
    brief_hint = bool(progress and progress["fade"])
    # Hints follow the language the learner wrote the meaning in (unless they chose one).
    explain_lang = language.resolve(body.explain_lang, meaning)

    # Retrieve ONCE. These sources stay pinned for every tier of this item.
    query = meaning + "\n" + attempt
    levels, hits, timing = retrieve(request, query, learner_level, body.level_mode, body.top_k)
    points = []
    if not (case is not None and judge.matches_reference(attempt, case["accepted_answers_ja"])):
        # A correct answer needs no grammar point (and no model call).
        hits, points, timing["rewrite"] = rewrite_and_merge(
            request, meaning, attempt, levels, hits, body.top_k)
    sources = [rag_adapter.format_hit(n, hit) for n, hit in enumerate(hits, start=1)]
    retrieval = {"query": query, "grammar_points": points, "level_filter": levels,
                 "level_mode": body.level_mode, "top_k": body.top_k, "explain_lang": explain_lang,
                 "learner_level": learner_level, "brief_hint": brief_hint}

    # Save the session and the item before generating, so a failed turn can be logged.
    session_id = body.session_id or store.create_session(
        db_path, mode="evaluation" if case else "practice",
        learner_level=learner_level, explain_lang=explain_lang)
    item_id = store.create_item(db_path, session_id=session_id, case_id=body.case_id,
                                intended_meaning=meaning, sources=sources, retrieval=retrieval)

    return play_turn(request, item=store.get_item(db_path, item_id), case=case, event="attempt",
                     attempt=attempt, meaning=meaning, previous_attempts=[], previous_hint="",
                     explain_lang=explain_lang, seed=body.seed, timing=timing)


@router.post("/{item_id}/turn", response_model=PracticeResponse)
def turn(item_id: str, body: PracticeTurnRequest, request: Request):
    """The next step on an item: a new attempt, or "help" (go one tier up)."""
    item = store.get_item(request.app.state.settings.app_db_path, item_id)
    if item is None:
        raise HTTPException(404, f"Unknown item_id: {item_id}")
    case = cases.get_case(request.app.state.cases, item["case_id"]) if item["case_id"] else None

    # The learner's earlier attempts (in order, no repeats) and the last hint they saw.
    attempts = []
    for old in item["turns"]:
        if old["event"] == "attempt" and old["learner_text"] and old["learner_text"] not in attempts:
            attempts.append(old["learner_text"])
    hints = [old["response"]["message"] for old in item["turns"]
             if old["response"] and "message" in old["response"]]
    seeds = [old["seed"] for old in item["turns"] if old["seed"] is not None]

    if body.event == "attempt":
        attempt, previous = body.attempt_ja, attempts
    else:  # help: explain the latest attempt again, one tier up
        if not attempts:
            raise HTTPException(409, "Send an attempt before asking for help.")
        attempt, previous = attempts[-1], attempts[:-1]

    return play_turn(request, item=item, case=case, event=body.event, attempt=attempt,
                     meaning=item["intended_meaning"], previous_attempts=previous,
                     previous_hint=hints[-1] if hints else "",
                     # Per item (a session can mix languages); older items: the session's.
                     explain_lang=(item["retrieval"] or {}).get("explain_lang")
                     or item["session"]["explain_lang"],
                     seed=seeds[0] if seeds else None, timing={})


@router.post("/session/{session_id}/level")
def change_level(session_id: str, body: LevelChangeRequest, request: Request):
    """The learner accepted a level suggestion. Later sentences search grammar up to this level,
    and the count for fading and suggestions starts again."""
    db_path = request.app.state.settings.app_db_path
    session = store.get_session(db_path, session_id)
    if session is None:
        raise HTTPException(404, f"Unknown session_id: {session_id}")
    if session["mode"] != "practice":
        raise HTTPException(409, "Only practice sessions change level.")
    store.set_session_level(db_path, session_id, body.learner_level)
    return session_progress(db_path, store.get_session(db_path, session_id))


@router.get("/{item_id}")
def get_item(item_id: str, request: Request):
    """The item (status, tier, sources, retrieval) and all its turns in order."""
    item = store.get_item(request.app.state.settings.app_db_path, item_id)
    if item is None:
        raise HTTPException(404, f"Unknown item_id: {item_id}")
    return item
