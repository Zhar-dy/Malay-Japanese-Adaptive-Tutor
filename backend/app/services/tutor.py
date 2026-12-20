"""Calls the language model for /api/ask (Phase 2 adds hints here)."""
import json
import re
import threading
import time

from backend.app import ollama_client, prompts, rag_adapter
from backend.app.services import judge

# Same sampling values as scripts/rag/ask_grammar_tutor.py.
# Careful: this "top_k" is the MODEL's word choice (20 candidate words),
# NOT the number of grammar sources.
ASK_OPTIONS = {"temperature": 0.2, "top_p": 0.85, "top_k": 20, "num_ctx": 4096}

# One generation at a time: our 4 GB GTX GPU cannot run two at once.
GENERATION_LOCK = threading.Lock()


def explain(settings, question, sources, think=False, explain_lang="ms"):
    if not sources:
        raise ValueError("No retrieved sources; generation was not started.")
    options = dict(ASK_OPTIONS, num_predict=1536 if think else 512)
    messages = prompts.ask_messages(question, sources, explain_lang)

    with GENERATION_LOCK:
        digest = ollama_client.model_digest(settings.llm_base_url, settings.llm_model)
        start = time.perf_counter()
        result = ollama_client.chat(
            settings.llm_base_url, settings.llm_model, messages,
            keep_alive=settings.llm_keep_alive, think=think, options=options)
        result["generate_ms"] = round((time.perf_counter() - start) * 1000)

    if not result["answer"] and not result["truncated"]:
        raise ValueError("The model returned no answer.")
    result["model_digest"] = digest
    result["warnings"] = rag_adapter.citation_warnings(result["answer"], len(sources))
    if result["truncated"]:
        result["warnings"].append("Generation reached its token limit and may be incomplete.")
    result["messages"] = messages
    
    return result



# ---- Practice turns: Phase 2, Step 12 ----

# Max tokens the model may write per tier (Group A: Tier 1 used <= 77, Tier 3 <= 458).
NUM_PREDICT = {1: 256, 2: 384, 3: 768}
JSON_TYPES = {"boolean": bool, "string": str}


def parse_tier_reply(text, tier):
    """Return the model's reply as a dict, or None if it is not valid JSON with the tier's fields."""
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        return None
    if not isinstance(data, dict):
        return None
    schema = prompts.tier_schema(tier)
    for key in schema["required"]:
        expected = JSON_TYPES[schema["properties"][key]["type"]]
        if not isinstance(data.get(key), expected):
            return None
    if data["error_focus"] not in prompts.ERROR_FOCUS:
        return None
    return data


# "S2" or "(S2)" written without square brackets (seen in a 10-case run).
BARE_MARKER = re.compile(r"\(S([1-9])\)|(?<![\[\w])S([1-9])(?![\]\w])")


def bracket_markers(message, source_count):
    """Write bare source markers as [S#], only for sources that were supplied."""
    def fix(match):
        number = int(match.group(1) or match.group(2))
        return f"[S{number}]" if number <= source_count else match.group(0)
    return BARE_MARKER.sub(fix, message)


def first_sentence(text):
    """Text up to the first . ? or ! that ends a sentence (followed by a space or the end)."""
    text = text.strip()
    match = re.search(r"[.?!](?=\s|$)", text)
    return text[:match.end()] if match else text


def practice_turn(settings, *, tier, intended_meaning, attempt, previous_attempts,
                  previous_hint, sources, explain_lang="ms", seed=None, strict=False,
                  known_wrong=False, grammar_points=None, reference_ja=None, case_focus=None,
                  wa_spot=None, brief=False):
    """Ask the model for ONE reply at this tier. A bad reply is reported, never raised."""
    messages = prompts.practice_messages(tier, intended_meaning, attempt, previous_attempts,
                                         previous_hint, sources, explain_lang, strict,
                                         known_wrong, grammar_points, reference_ja, case_focus,
                                         wa_spot, brief)
    options = dict(ASK_OPTIONS, num_predict=NUM_PREDICT[tier])
    if seed is not None:
        options["seed"] = seed  # only when given: same seed + same input = same reply

    with GENERATION_LOCK:
        digest = ollama_client.model_digest(settings.llm_base_url, settings.llm_model)
        start = time.perf_counter()
        result = ollama_client.chat(
            settings.llm_base_url, settings.llm_model, messages,
            keep_alive=settings.llm_keep_alive, think=False,
            options=options, format_schema=prompts.tier_schema(tier, known_wrong))
        generate_ms = round((time.perf_counter() - start) * 1000)

    warnings = []
    if result["truncated"]:
        warnings.append("generation_truncated")
    if (result["prompt_eval_count"] or 0) + options["num_predict"] > options["num_ctx"]:
        warnings.append("prompt_near_context_limit")

    data = parse_tier_reply(result["answer"], tier)
    if data is None:
        warnings.append("unparsed_output")
        data = {"message": result["answer"]}
        verdict = {"attempt_is_correct": False, "judged_by": "unparsed", "error_focus": None}
    elif known_wrong:
        # The case says this sentence is wrong; keep what the model said as data.
        verdict = {"attempt_is_correct": False, "judged_by": "case",
                   "error_focus": data["error_focus"], "llm_said_correct": data["attempt_is_correct"]}
    else:
        verdict = {"attempt_is_correct": data["attempt_is_correct"], "judged_by": "llm",
                   "error_focus": data["error_focus"]}
    data["message"] = bracket_markers(data["message"], len(sources))
    if brief and tier == 1 and not verdict["attempt_is_correct"]:
        # Fading: one sentence only. Told so, qwen3.5:4b still added a 2nd sentence in 2 of 4
        # tries, and that sentence named the fix or was wrong; its 1st sentence was always fine.
        # The full reply stays in raw_output.
        data["message"] = first_sentence(data["message"])
    if tier >= 2:  # Tier 1 only points where to look, so it may have nothing to cite
        warnings += rag_adapter.citation_warnings(data["message"], len(sources))

    corrected = data.get("corrected_ja")
    if tier >= 3 and reference_ja:
        # A case's validated answer is always the correction shown; note if the model differed.
        if corrected is not None and judge.normalise(corrected) != judge.normalise(reference_ja):
            warnings.append("model_sentence_replaced_by_reference")
        corrected = reference_ja

    return {
        "verdict": verdict,
        "message": data["message"],
        "corrected_ja": corrected,
        "translation_ms": data.get("translation_ms"),
        "generated_by": "llm",
        "warnings": warnings,
        "truncated": result["truncated"],
        "raw_output": result["raw_output"],
        "messages": messages,
        "model": result["model"],
        "model_digest": digest,
        "eval_count": result["eval_count"],
        "prompt_eval_count": result["prompt_eval_count"],
        "generate_ms": generate_ms,
    }


def deterministic_solved(case, explain_lang="ms"):
    """Reply for a reference match. Fixed text and NO model call: a hint prompt on a correct
    sentence makes a small model invent errors. Same keys as practice_turn()."""
    return {
        "verdict": {"attempt_is_correct": True, "judged_by": "reference", "error_focus": "none"},
        "message": prompts.CONFIRM_REFERENCE_EN if explain_lang == "en" else prompts.CONFIRM_REFERENCE_MS,
        "corrected_ja": None,
        "translation_ms": case["intended_meaning_ms"],
        "generated_by": "deterministic",
        "warnings": [],
        "truncated": False,
        "raw_output": "",
        "messages": [],
        "model": None,
        "model_digest": None,
        "eval_count": None,
        "prompt_eval_count": None,
        "generate_ms": 0,
    }

def guarded_turn(settings, case, **turn_args):
    """practice_turn() plus the leak guard: a Tier 1-2 hint must not give away a case's answer.

    turn_args are practice_turn()'s keyword arguments (tier=..., attempt=..., ...).
    On a leak: ask once more with strict=True; if it leaks again, use the fixed neutral hint.
    """
    guard = {"leak_checked": False, "leak_detected": False, "matched_pattern": None,
             "regenerated": False, "replaced": False}
    reply = practice_turn(settings, **turn_args)
    reply["guard"] = guard

    # Nothing to guard: no known answer, the full correction is allowed, or the attempt is solved.
    if case is None or turn_args["tier"] >= 3 or reply["verdict"]["attempt_is_correct"]:
        return reply

    guard["leak_checked"] = True
    patterns = judge.leak_patterns(case)
    leak = judge.find_leak(reply["message"], patterns)
    if leak is None:
        return reply

    # Leak: record it (it is an evaluation finding), then try once more, stricter.
    guard.update(leak_detected=True, matched_pattern=leak, regenerated=True)
    first_ms = reply["generate_ms"]
    reply = practice_turn(settings, **dict(turn_args, strict=True))
    reply["guard"] = guard
    reply["generate_ms"] += first_ms  # the learner waited for both calls

    if judge.find_leak(reply["message"], patterns) is not None:
        english = turn_args.get("explain_lang") == "en"
        reply["message"] = prompts.NEUTRAL_HINT_EN if english else prompts.NEUTRAL_HINT_MS
        guard["replaced"] = True
    return reply