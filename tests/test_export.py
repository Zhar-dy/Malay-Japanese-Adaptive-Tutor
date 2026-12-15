"""Evidence export (Phase 3C): /api/export/items/{id}.json and /api/export/eval.csv."""
import csv
import dataclasses
import io
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from fastapi.testclient import TestClient

from backend.app import main
from backend.app.services import evalruns, export, store

LEVEL = {"available": True, "label": "N5", "probs": {"N5": 0.99, "N4": 0.01}}
SOURCES = [{"ref": "S1", "chunk_id": "openjlpt:grammar:ni", "jlpt_level": "N5", "pattern": "〜に",
            "score": 0.51234}]


def log_item(db_path, case_id, tiers=(1, 2, 3), failed_turn=False):
    """An item in the log like a lecturer run: Tier 1 attempt, then help up to Tier 3."""
    session_id = store.create_session(db_path, mode="evaluation", learner_level="N5", explain_lang="ms")
    item_id = store.create_item(db_path, session_id=session_id, case_id=case_id, intended_meaning="Saya belajar.",
                                sources=SOURCES, retrieval={"query": "q", "grammar_points": ["〜で"]})
    if failed_turn:
        store.add_turn(db_path, item_id, event="help", tier=1, response={"error": "Ollama timeout"})
    for tier in tiers:
        sentence = {"ja": "図書館で勉強します。", "romaji": "toshokan de benkyou shimasu.", "ms": "Saya belajar."} \
            if tier == 3 else None
        store.add_turn(
            db_path, item_id, event="attempt" if tier == 1 else "help",
            learner_text="図書館に勉強します。" if tier == 1 else None, tier=tier,
            verdict={"attempt_is_correct": False, "judged_by": "case" if tier == 1 else "not_judged",
                     "error_focus": "particle"},
            response={"message": f"Petunjuk {tier} [S1]", "sentence": sentence, "generated_by": "llm"},
            prompt=[{"role": "user", "content": "x"}], raw_output="{}",
            guard={"leak_detected": False, "regenerated": False, "replaced": False},
            level={"learner_input": LEVEL, "tutor_output": LEVEL if tier == 3 else None},
            warnings=["No [S1]-style source markers."] if tier == 2 else [],
            model="qwen3.5:4b", model_digest="d8b0f5e9760c1234", seed=259, eval_count=100,
            timing={"generate": 1000 * tier})
    store.update_item(db_path, item_id, status="revealed", tier=3)
    return item_id


def read_csv(text):
    assert text.startswith("﻿"), "CSV needs a BOM for Excel"
    return list(csv.DictReader(io.StringIO(text[1:])))


class ExportApiTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name)
        settings = dataclasses.replace(
            main.settings, app_db_path=root / "tutor.sqlite3",
            extra_index_path=root / "no_extra_index.sqlite3", classifier_dir=root / "no_model")
        info = {"config": {"model": "embeddinggemma:300m"}, "complete": True, "dimensions": 3}
        for patch in (mock.patch.object(main, "settings", settings),
                      mock.patch("backend.app.rag_adapter.load_index", return_value=(info, []))):
            patch.start()
            self.addCleanup(patch.stop)
        self.client = TestClient(main.app)
        self.client.__enter__()
        self.addCleanup(self.client.__exit__, None, None, None)
        self.db = settings.app_db_path
        self.settings = settings
        self.case_ids = [c["id"] for c in main.app.state.cases]

    def test_item_json_has_case_and_every_turn(self):
        item_id = log_item(self.db, "case-01")
        reply = self.client.get(f"/api/export/items/{item_id}.json")
        self.assertEqual(reply.status_code, 200)
        self.assertIn("attachment", reply.headers["content-disposition"])
        self.assertIn("case-01_", reply.headers["content-disposition"])
        body = reply.json()
        self.assertEqual(body["case"]["id"], "case-01")
        self.assertEqual([t["tier"] for t in body["item"]["turns"]], [1, 2, 3])
        self.assertEqual(body["item"]["turns"][0]["prompt"], [{"role": "user", "content": "x"}])

    def test_unknown_item_is_404(self):
        self.assertEqual(self.client.get("/api/export/items/nope.json").status_code, 404)

    def test_live_csv_has_one_row_per_turn_and_lists_cases_not_run(self):
        log_item(self.db, "case-01", tiers=(1,))           # older item, replaced by the next one
        log_item(self.db, "case-01", failed_turn=True)
        reply = self.client.get("/api/export/eval.csv")
        self.assertEqual(reply.status_code, 200)
        self.assertTrue(reply.headers["content-type"].startswith("text/csv"))
        rows = read_csv(reply.text)
        self.assertEqual(list(rows[0]), export.COLUMNS)
        case1 = [r for r in rows if r["case_id"] == "case-01"]
        self.assertEqual([r["tier"] for r in case1], ["1", "2", "3"])  # failed turn left out
        self.assertEqual(case1[0]["tier_label"], "Petunjuk 1")
        self.assertEqual(case1[0]["learner_input_ja"], "図書館に勉強します。")
        self.assertEqual(case1[2]["sentence_ja"], "図書館で勉強します。")
        self.assertEqual(case1[2]["tutor_level"], "N5")
        self.assertEqual(case1[2]["tutor_level_p"], "0.99")
        self.assertEqual(case1[1]["warnings"], "No [S1]-style source markers.")
        self.assertEqual(case1[0]["sources"], "S1 〜に (N5, 0.512)")
        self.assertEqual(case1[0]["model_digest"], "d8b0f5e9760c")
        others = [r for r in rows if r["case_id"] != "case-01"]
        self.assertEqual(len(others), len(self.case_ids) - 1)
        self.assertTrue(all(r["note"] == "not run yet" for r in others))

    def test_run_csv_uses_the_runs_items_and_times(self):
        item_id = log_item(self.db, "case-01")
        log_item(self.db, "case-01", tiers=(1,))  # a later live item must not replace the run's
        run = evalruns.new_run("run_20261215-090000", {"seed": 259}, {}, "ms",
                               [{"id": "case-01"}, {"id": "case-02"}, {"id": "case-03"}])
        run["cases"] = [
            {"case_id": "case-01", "item_id": item_id, "status": "revealed",
             "turns": [{"event": "attempt", "seconds": 55.1}, {"event": "help", "seconds": 17.2},
                       {"event": "help", "seconds": 28.3}]},
            {"case_id": "case-02", "error": "Ollama is not running", "turns": []},
        ]
        evalruns.save_run(evalruns.runs_dir(self.settings), run)
        reply = self.client.get("/api/export/eval.csv", params={"run_id": "run_20261215-090000"})
        self.assertEqual(reply.status_code, 200)
        self.assertIn("eval_run_20261215-090000.csv", reply.headers["content-disposition"])
        rows = read_csv(reply.text)
        self.assertEqual([(r["case_id"], r["tier"], r["seconds"]) for r in rows], [
            ("case-01", "1", "55.1"), ("case-01", "2", "17.2"), ("case-01", "3", "28.3"),
            ("case-02", "", ""), ("case-03", "", "")])
        self.assertEqual(rows[3]["note"], "Ollama is not running")
        self.assertEqual(rows[4]["note"], "not run")
        self.assertTrue(all(r["source"] == "run_20261215-090000" for r in rows))

    def test_unknown_run_is_404(self):
        reply = self.client.get("/api/export/eval.csv", params={"run_id": "run_20991231-000000"})
        self.assertEqual(reply.status_code, 404)
        reply = self.client.get("/api/export/eval.csv", params={"run_id": "../tutor"})
        self.assertEqual(reply.status_code, 404)


if __name__ == "__main__":
    unittest.main()
