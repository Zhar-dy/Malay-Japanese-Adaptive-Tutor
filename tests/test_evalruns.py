"""Saved evaluation runs (Phase 3C): the run logic with a fake server, and the /api/eval/runs endpoints."""
import dataclasses
from datetime import datetime
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from fastapi.testclient import TestClient

from backend.app import main
from backend.app.services import evalruns

CONFIG = {"seed": 259, "learner_level": "N5", "top_k": 3, "level_mode": "at_or_below"}
CASE = {"id": "case-04", "title": "Locative", "learner_input_ja": "私は図書館に勉強します。"}
HEALTH = {"llm_model": "qwen3.5:4b", "classifier": {"available": True},
          "ollama": {"reachable": True, "models": {
              "qwen3.5:4b": {"installed": True, "digest": "d8b0f5e9760c"},
              "embeddinggemma:300m": {"installed": True, "digest": "85462619ee72"}}}}


class FakeServer:
    """Answers like /api/practice: Tier 1, 2, 3 (revealed); the log has a prompt per turn."""

    def __init__(self, solved_at_once=False):
        self.calls = []
        self.tier = 0
        self.solved_at_once = solved_at_once

    def __call__(self, method, path, body=None):
        self.calls.append((method, path, body))
        if method == "GET":
            return {"turns": [{"response": {"message": "x"}, "prompt": [{"role": "user", "content": f"p{t}"}],
                               "raw_output": f"raw{t}"} for t in range(1, self.tier + 1)]
                    + [{"response": {"error": "a failed turn is skipped"}}]}
        if self.solved_at_once:
            self.tier = 1
            return {"item_id": "i1", "status": "solved", "tier": 0, "verdict": {"judged_by": "reference"}}
        self.tier += 1
        status = "revealed" if self.tier == 3 else "in_progress"
        return {"item_id": "i1", "status": status, "tier": self.tier, "verdict": {"judged_by": "case"}}


class RunCaseTests(unittest.TestCase):
    def test_plays_tier_1_to_3_with_the_fixed_settings(self):
        server = FakeServer()
        ticks = iter(range(100))
        result = evalruns.run_case(server, CASE, CONFIG, clock=lambda: next(ticks) * 10.0)
        self.assertEqual(result["status"], "revealed")
        self.assertEqual([t["event"] for t in result["turns"]], ["attempt", "help", "help"])
        self.assertEqual([t["response"]["tier"] for t in result["turns"]], [1, 2, 3])
        start = server.calls[0]
        self.assertEqual(start[1], "/api/practice/start")
        self.assertEqual(start[2], {**CONFIG, "case_id": "case-04", "explain_lang": "ms"})
        self.assertEqual(server.calls[2], ("POST", "/api/practice/i1/turn", {"event": "help"}))
        # The raw prompt of each turn comes from the log; the failed turn is ignored.
        self.assertEqual([t["raw"]["raw_output"] for t in result["turns"]], ["raw1", "raw2", "raw3"])
        self.assertEqual(result["turns"][0]["seconds"], 10.0)

    def test_stops_when_solved(self):
        result = evalruns.run_case(FakeServer(solved_at_once=True), CASE, CONFIG)
        self.assertEqual((result["status"], len(result["turns"])), ("solved", 1))

    def test_models_come_from_health(self):
        self.assertEqual(evalruns.models_from_health(HEALTH), {
            "llm_model": "qwen3.5:4b", "llm_digest": "d8b0f5e9760c",
            "embedding_model": "embeddinggemma:300m", "embedding_digest": "85462619ee72",
            "classifier_available": True})


class RunFilesTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.folder = Path(self.tmp.name)

    def make_run(self, when, error=None):
        run = evalruns.new_run(evalruns.new_run_id(when), CONFIG, HEALTH, "ms", [CASE])
        run["cases"].append({"case_id": "case-04", "turns": [], **({"error": error} if error else {})})
        run["complete"] = error is None
        evalruns.save_run(self.folder, run)
        return run

    def test_list_is_newest_first_and_skips_other_files(self):
        old = self.make_run(datetime(2026, 12, 10, 9, 0, 0))
        new = self.make_run(datetime(2026, 12, 15, 9, 0, 0), error="HTTP 503")
        (self.folder / "step23_20261210-161424.json").write_text('{"seed": 259}', encoding="utf-8")
        (self.folder / "run_20261201-000000.json").write_text("not json", encoding="utf-8")
        runs = evalruns.list_runs(self.folder)
        self.assertEqual([r["run_id"] for r in runs], [new["run_id"], old["run_id"]])
        self.assertEqual((runs[0]["cases_done"], runs[0]["cases_total"], runs[0]["complete"]), (0, 1, False))
        self.assertEqual(runs[1]["llm_digest"], "d8b0f5e9760c")
        self.assertEqual(list(self.folder.glob("*.tmp")), [])

    def test_load_rejects_bad_ids(self):
        run = self.make_run(datetime(2026, 12, 15, 9, 0, 0))
        self.assertEqual(evalruns.load_run(self.folder, run["run_id"])["seed"], 259)
        for bad in ("../tutor", "run_x", "run_20261215-090000.json", "run_20991231-000000"):
            with self.subTest(bad=bad):
                self.assertIsNone(evalruns.load_run(self.folder, bad))


class RunApiTests(unittest.TestCase):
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
        self.folder = root / "eval_runs"

    def test_no_runs_yet_is_an_empty_list(self):
        self.assertEqual(self.client.get("/api/eval/runs").json(), [])

    def test_list_and_get_a_run(self):
        run = evalruns.new_run("run_20261215-090000", CONFIG, HEALTH, "ms", [CASE])
        evalruns.save_run(self.folder, run)
        listed = self.client.get("/api/eval/runs").json()
        self.assertEqual([r["run_id"] for r in listed], ["run_20261215-090000"])
        full = self.client.get("/api/eval/runs/run_20261215-090000").json()
        self.assertEqual(full["format"], evalruns.FORMAT)
        self.assertEqual(json.dumps(full["case_ids"]), '["case-04"]')

    def test_unknown_run_is_404(self):
        self.assertEqual(self.client.get("/api/eval/runs/run_20991231-000000").status_code, 404)
        self.assertEqual(self.client.get("/api/eval/runs/..%2Ftutor").status_code, 404)


if __name__ == "__main__":
    unittest.main()
