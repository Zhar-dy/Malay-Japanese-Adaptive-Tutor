"""Phase 3C: play every evaluation case Tier 1 -> 3 and save the run for Replay.

Each case is played like a learner who stays stuck: the case's own sentence, then "Saya masih
keliru" until the full correction. The fixed seed and settings come from /api/eval/config, so a
run matches what the lecturer page does live. One run of 10 cases takes about 20 minutes.

Needs the server running (Ollama open). From the project folder:
.venv\\Scripts\\python.exe scripts\\eval\\run_cases.py
.venv\\Scripts\\python.exe scripts\\eval\\run_cases.py --cases case-01,case-04
"""
import argparse
import json
from pathlib import Path
import sys
import time
from urllib import error, request

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))  # so "backend.app" can be imported (same trick as rag_adapter.py)

from backend.app.config import load_settings
from backend.app.services import evalruns

TIMEOUT = 600  # one tier can take a minute or more on a 4 GB GPU


def make_call(base_url):
    def call(method, path, body=None):
        data = json.dumps(body).encode("utf-8") if body is not None else None
        req = request.Request(base_url + path, data=data, method=method,
                              headers={"Content-Type": "application/json"})
        try:
            with request.urlopen(req, timeout=TIMEOUT) as response:
                return json.loads(response.read())
        except error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")[:300]
            raise RuntimeError(f"{method} {path} -> HTTP {exc.code}: {detail}") from exc
    return call


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    parser.add_argument("--cases", help="comma-separated case ids (default: all)")
    parser.add_argument("--explain-lang", default="ms", choices=["ms", "en"])
    args = parser.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")

    call = make_call(args.base_url.rstrip("/"))
    try:
        health = call("GET", "/api/health")
    except (error.URLError, OSError) as exc:
        sys.exit(f"Cannot reach the server at {args.base_url}: {exc}. Start it first (docs/RUNNING.md).")
    if not health.get("ollama", {}).get("reachable"):
        sys.exit("Ollama is not reachable. Open Ollama and try again.")

    config = call("GET", "/api/eval/config")
    cases = call("GET", "/api/eval/cases")
    if args.cases:
        wanted = [c.strip() for c in args.cases.split(",") if c.strip()]
        unknown = set(wanted) - {c["id"] for c in cases}
        if unknown:
            sys.exit(f"Unknown case ids: {', '.join(sorted(unknown))}")
        cases = [c for c in cases if c["id"] in wanted]

    folder = evalruns.runs_dir(load_settings())
    run = evalruns.new_run(evalruns.new_run_id(), config, health, args.explain_lang, cases)
    print(f"{run['run_id']}: {len(cases)} cases, seed {config['seed']}, "
          f"{run['models']['llm_model']} ({(run['models']['llm_digest'] or '?')[:12]})")

    started = time.perf_counter()
    for n, case in enumerate(cases, start=1):
        print(f"[{n}/{len(cases)}] {case['id']} {case['title']} ...", flush=True)
        try:
            result = evalruns.run_case(call, case, config, args.explain_lang)
        except (RuntimeError, error.URLError, OSError, KeyError) as exc:
            result = {"case_id": case["id"], "error": str(exc), "turns": []}
            print(f"    FAILED: {exc}")
        for turn in result["turns"]:
            r = turn["response"]
            print(f"    {turn['event']:7} tier {r['tier']} {r['status']:11} {turn['seconds']:6.1f} s"
                  f"  judged_by={r['verdict']['judged_by']}")
        run["cases"].append(result)
        evalruns.save_run(folder, run)  # save after every case

    run["complete"] = all(not c.get("error") for c in run["cases"])
    path = evalruns.save_run(folder, run)
    minutes = (time.perf_counter() - started) / 60
    print(f"Saved {path} ({'complete' if run['complete'] else 'with errors'}, {minutes:.1f} min)")


if __name__ == "__main__":
    main()
