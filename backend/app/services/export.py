"""Evidence export (Phase 3C): one practice item as JSON, and every case × tier as CSV rows.

Rows are built from the log (turns table), so the same code serves a live lecturer session and a
saved run: a saved run keeps the item id of each case, and its turns are in the log too.
"""
import csv
import io

from backend.app.services import scaffold

COLUMNS = [
    "source", "case_id", "title", "error_category", "review_status", "item_id", "turn",
    "event", "tier", "tier_label", "bloom", "learner_input_ja", "intended_meaning",
    "accepted_answer_ja", "attempt_is_correct", "judged_by", "error_focus", "generated_by",
    "message", "sentence_ja", "sentence_romaji", "sentence_ms", "sources", "retrieval_query",
    "grammar_points", "learner_level", "learner_level_p", "tutor_level", "tutor_level_p",
    "warnings", "leak_detected", "regenerated", "replaced", "seconds", "generate_ms",
    "eval_count", "model", "model_digest", "seed", "item_status", "note",
]


def _top(estimate):
    """(label, probability) of a level estimate, or ("", "") when there is none."""
    if not estimate or not estimate.get("available"):
        return "", ""
    label = estimate.get("label")
    return label, round((estimate.get("probs") or {}).get(label, 0), 4)


def _sources(item):
    return "; ".join(f"{s['ref']} {s.get('pattern') or s['chunk_id']} ({s['jlpt_level']}, {s['score']:.3f})"
                     for s in item.get("sources") or [])


def saved_turns(item):
    """Turns that produced a reply (a failed turn has {"error": ...} as its response)."""
    return [t for t in item["turns"] if not (t.get("response") or {}).get("error")]


def case_rows(item, case, source, seconds=None):
    """One row per saved turn of an item. seconds: the run's wall-clock seconds per turn, if known."""
    case = case or {}
    retrieval = item.get("retrieval") or {}
    rows = []
    turns = saved_turns(item)
    for index, turn in enumerate(turns):
        verdict = turn.get("verdict") or {}
        response = turn.get("response") or {}
        sentence = response.get("sentence") or {}
        guard = turn.get("guard") or {}
        level = turn.get("level") or {}
        learner, learner_p = _top(level.get("learner_input"))
        tutor, tutor_p = _top(level.get("tutor_output"))
        tier = turn.get("tier")
        rows.append({
            "source": source,
            "case_id": item.get("case_id") or "",
            "title": case.get("title", ""),
            "error_category": case.get("error_category", ""),
            "review_status": case.get("review_status", ""),
            "item_id": item["id"],
            "turn": turn.get("n"),
            "event": turn.get("event"),
            "tier": tier,
            "tier_label": scaffold.TIER_LABELS.get(tier, "Betul!" if verdict.get("attempt_is_correct") else ""),
            "bloom": scaffold.BLOOM_LABELS.get(tier, ""),
            "learner_input_ja": turn.get("learner_text") or "",
            "intended_meaning": item.get("intended_meaning", ""),
            "accepted_answer_ja": " / ".join(case.get("accepted_answers_ja") or []),
            "attempt_is_correct": verdict.get("attempt_is_correct"),
            "judged_by": verdict.get("judged_by"),
            "error_focus": verdict.get("error_focus"),
            "generated_by": response.get("generated_by"),
            "message": response.get("message", ""),
            "sentence_ja": sentence.get("ja", ""),
            "sentence_romaji": sentence.get("romaji", ""),
            "sentence_ms": sentence.get("ms", ""),
            "sources": _sources(item),
            "retrieval_query": retrieval.get("query", ""),
            "grammar_points": " · ".join(retrieval.get("grammar_points") or []),
            "learner_level": learner,
            "learner_level_p": learner_p,
            "tutor_level": tutor,
            "tutor_level_p": tutor_p,
            "warnings": " · ".join(turn.get("warnings") or []),
            "leak_detected": guard.get("leak_detected", ""),
            "regenerated": guard.get("regenerated", ""),
            "replaced": guard.get("replaced", ""),
            "seconds": seconds[index] if seconds and index < len(seconds) else "",
            "generate_ms": (turn.get("timing") or {}).get("generate", ""),
            "eval_count": turn.get("eval_count"),
            "model": turn.get("model") or "",
            "model_digest": (turn.get("model_digest") or "")[:12],
            "seed": turn.get("seed"),
            "item_status": item.get("status"),
            "note": "",
        })
    return rows


def missing_row(case, source, note):
    """A placeholder row so the CSV still lists a case whose item is not in the log."""
    return {**{column: "" for column in COLUMNS}, "source": source, "case_id": case["id"],
            "title": case.get("title", ""), "error_category": case.get("error_category", ""),
            "review_status": case.get("review_status", ""), "note": note}


def to_csv(rows):
    """CSV text with a UTF-8 BOM, so Excel shows the Japanese correctly."""
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=COLUMNS, lineterminator="\r\n")
    writer.writeheader()
    for row in rows:
        writer.writerow({key: "" if row.get(key) is None else row.get(key) for key in COLUMNS})
    return "﻿" + buffer.getvalue()
