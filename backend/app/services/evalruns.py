"""Saved evaluation runs (Phase 3C): every case played Tier 1 -> 3 once, stored as one JSON
file, so the lecturer session can replay them without waiting for the model.

A run file lives in data/app/eval_runs/run_<YYYYmmdd-HHMMSS>.json. Older files in that folder
(retrieval audits, the Step 23 run) have no "format" key and are skipped.
"""
from datetime import datetime, timezone
import json
import re
import time

FORMAT = "tutor-eval-run/1"
RUN_ID = re.compile(r"^run_\d{8}-\d{6}$")
MAX_TURNS = 4  # Tier 1 + two "help" turns is enough; one spare in case an item stays in progress


def runs_dir(settings):
    """Next to the log database (data/app/eval_runs, git-ignored)."""
    return settings.app_db_path.parent / "eval_runs"


def new_run_id(now=None):
    return "run_" + (now or datetime.now()).strftime("%Y%m%d-%H%M%S")


def save_run(folder, run):
    """Write the run (also when it is only partly done). Temp file + rename: never half-written."""
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{run['run_id']}.json"
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(run, ensure_ascii=False, indent=1), encoding="utf-8")
    temporary.replace(path)
    return path


def load_run(folder, run_id):
    """The whole run, or None if the id is malformed, missing, or not a run file."""
    if not RUN_ID.match(run_id):
        return None  # also stops "../" tricks
    path = folder / f"{run_id}.json"
    if not path.is_file():
        return None
    run = json.loads(path.read_text(encoding="utf-8"))
    return run if run.get("format") == FORMAT else None


def summary(run):
    cases = run.get("cases", [])
    return {
        "run_id": run["run_id"],
        "created_at": run.get("created_at"),
        "complete": run.get("complete", False),
        "seed": run.get("seed"),
        "explain_lang": run.get("explain_lang"),
        "llm_model": run.get("models", {}).get("llm_model"),
        "llm_digest": run.get("models", {}).get("llm_digest"),
        "cases_done": sum(1 for c in cases if not c.get("error")),
        "cases_total": len(run.get("case_ids") or cases),  # planned cases, so a partial run shows 1/10
    }


def list_runs(folder):
    """Summaries of every run file, newest first. Unreadable or foreign files are skipped."""
    if not folder.is_dir():
        return []
    runs = []
    for path in folder.glob("run_*.json"):
        try:
            run = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if run.get("format") == FORMAT and RUN_ID.match(run.get("run_id", "")):
            runs.append(summary(run))
    return sorted(runs, key=lambda r: r["run_id"], reverse=True)


def models_from_health(health):
    """Model names and digests, as /api/health reported them when the run started."""
    models = health.get("ollama", {}).get("models", {}) or {}
    llm = health.get("llm_model")
    embedding = next((name for name in models if name != llm), None)
    return {
        "llm_model": llm,
        "llm_digest": (models.get(llm) or {}).get("digest"),
        "embedding_model": embedding,
        "embedding_digest": (models.get(embedding) or {}).get("digest") if embedding else None,
        "classifier_available": health.get("classifier", {}).get("available", False),
    }


def run_case(call, case, config, explain_lang="ms", clock=time.perf_counter):
    """Play one case like a learner who stays stuck: the case's own sentence, then "help" until
    the full correction. call(method, path, body=None) returns the JSON reply or raises.

    Returns {"case_id", "item_id", "status", "turns": [{event, seconds, response, raw}]}.
    """
    result = {"case_id": case["id"], "item_id": None, "status": None, "turns": []}
    body = {"case_id": case["id"], "seed": config["seed"], "learner_level": config["learner_level"],
            "top_k": config["top_k"], "level_mode": config["level_mode"], "explain_lang": explain_lang}
    event, path = "attempt", "/api/practice/start"
    while len(result["turns"]) < MAX_TURNS:
        started = clock()
        response = call("POST", path, body)
        seconds = round(clock() - started, 1)
        result["item_id"], result["status"] = response["item_id"], response["status"]
        # The prompt and raw output are only in the log, not in the practice reply.
        item = call("GET", f"/api/practice/{response['item_id']}")
        saved = [t for t in item["turns"] if not (t.get("response") or {}).get("error")]
        last = saved[-1] if saved else {}
        result["turns"].append({
            "event": event, "seconds": seconds, "response": response,
            "raw": {"prompt": last.get("prompt"), "raw_output": last.get("raw_output")},
        })
        if response["status"] in ("solved", "revealed"):
            break
        event, path, body = "help", f"/api/practice/{response['item_id']}/turn", {"event": "help"}
    return result


def new_run(run_id, config, health, explain_lang, cases):
    return {
        "format": FORMAT,
        "run_id": run_id,
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "complete": False,
        "seed": config["seed"],
        "explain_lang": explain_lang,
        "config": config,
        "models": models_from_health(health),
        "case_ids": [c["id"] for c in cases],
        "cases": [],
    }
