"""Phase 2 Step 10: which grammar rules does retrieval find for each evaluation case?

Runs retrieval only (no LLM) and writes a table you fill in by hand.
Example (from the project folder, Ollama open):
.venv\\Scripts\\python.exe scripts\\eval\\audit_retrieval.py
.venv\\Scripts\\python.exe scripts\\eval\\audit_retrieval.py --rewrite
"""
import argparse
from pathlib import Path
import sys
from urllib import error

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))  # so "backend.app" can be imported (same trick as rag_adapter.py)

from backend.app import rag_adapter
from backend.app.config import load_settings
from backend.app.services import rewrite
from backend.app.services.cases import load_cases

DEFAULT_OUT = ROOT / "data" / "app" / "eval_runs" / "retrieval_audit.md"
REWRITE_OUT = ROOT / "data" / "app" / "eval_runs" / "retrieval_audit_rewrite.md"
TOP_K = 3


def retrieve_for_case(case, info, entries, settings=None):
    """Same query the practice endpoint will use: meaning + newline + learner attempt.

    With settings, the model also names the grammar points (query rewriting); each point is
    searched too and the results are merged. Returns (hits, named points).
    """
    query = case["intended_meaning_ms"] + "\n" + case["learner_input_ja"]
    levels = rag_adapter.allowed_levels(case["target_level"], "at_or_below")
    allowed = rag_adapter.filter_entries(entries, levels)
    vector = rag_adapter.embed_question(query, info)
    hit_lists = [rag_adapter.rank_entries(vector, allowed, TOP_K)]
    points = []
    if settings is not None:
        points, _ = rewrite.name_grammar_points(
            settings, case["intended_meaning_ms"], case["learner_input_ja"])
        for point in points:
            point_vector = rag_adapter.embed_question(point, info)
            hit_lists.append(rag_adapter.rank_entries(point_vector, allowed, TOP_K))
    return rewrite.merge_hits(hit_lists, TOP_K), points


def cell(hit):
    """One table cell: pattern (level, score)."""
    metadata = hit["metadata"]
    return f"{metadata.get('pattern')} ({metadata['jlpt_level']}, {hit['score']:.3f})"


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, default=None)
    parser.add_argument("--rewrite", action="store_true",
                        help="also search by the grammar points the model names (needs the LLM)")
    args = parser.parse_args()
    out = args.out or (REWRITE_OUT if args.rewrite else DEFAULT_OUT)

    settings = load_settings()
    try:
        info, entries = rag_adapter.load_index(settings.index_path)
        extra = rag_adapter.load_extra_entries(settings.extra_index_path, info)
    except (OSError, ValueError) as exc:
        sys.exit(f"Cannot load the grammar index: {exc}")
    print(f"Searching {len(entries)} OpenJLPT entries + {len(extra)} supplementary entries.")
    entries = entries + extra

    rows = [
        "| Case | Title | Named points | S1 | S2 | S3 | Relevant rule? (fill in) |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    first_text = None
    for case in load_cases():
        try:
            hits, points = retrieve_for_case(case, info, entries, settings if args.rewrite else None)
        except (error.URLError, TimeoutError) as exc:
            sys.exit(f"Cannot reach Ollama. Open it and retry. ({exc})")
        cells = [cell(hit) for hit in hits] + [""] * (TOP_K - len(hits))
        named = "; ".join(points)
        rows.append(f"| {case['id']} | {case['title']} | {named} | " + " | ".join(cells) + " |  |")
        print(f"{case['id']}: " + "; ".join(cells))
        if points:
            print(f"         named: {named}")
        if first_text is None and hits:
            first_text = (case["id"], hits[0]["text"])

    mode = "with query rewriting" if args.rewrite else "plain search"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(f"# Retrieval audit (top 3, at or below the case level, {mode})\n\n"
                   + "\n".join(rows) + "\n", encoding="utf-8")
    print(f"\nWrote {out}")

    if first_text:
        print(f"\nFull text of {first_text[0]} S1, to see what one grammar entry contains:\n")
        print(first_text[1])


if __name__ == "__main__":
    main()