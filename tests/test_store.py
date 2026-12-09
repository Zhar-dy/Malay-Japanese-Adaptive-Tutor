"""Tests for saving practice items and turns (a temporary database, never the real one)."""
import tempfile
import unittest
from pathlib import Path

from backend.app.services import store

SOURCES = [{"ref": "S1", "chunk_id": "openjlpt:grammar:x", "jlpt_level": "N5", "text": "語順"}]


class StoreTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.db = Path(tmp.name) / "tutor.sqlite3"
        store.init_db(self.db)

    def new_item(self):
        session_id = store.create_session(self.db, mode="practice", learner_level="N5",
                                          explain_lang="ms")
        return store.create_item(self.db, session_id=session_id, case_id="case-01",
                                 intended_meaning="Saya makan nasi.", sources=SOURCES,
                                 retrieval={"top_k": 3})

    def test_round_trip(self):
        item_id = self.new_item()
        store.add_turn(self.db, item_id, event="attempt", learner_text="私は食べますご飯を。",
                       tier=1, verdict={"attempt_is_correct": False}, warnings=[])
        store.add_turn(self.db, item_id, event="help", tier=2, guard={"replaced": False})
        store.update_item(self.db, item_id, status="in_progress", tier=2)

        item = store.get_item(self.db, item_id)
        self.assertEqual(item["status"], "in_progress")
        self.assertEqual(item["tier"], 2)
        self.assertEqual(item["sources"], SOURCES)              # JSON decoded
        self.assertEqual(item["session"]["explain_lang"], "ms")
        self.assertEqual([t["n"] for t in item["turns"]], [1, 2])  # in order
        self.assertEqual([t["event"] for t in item["turns"]], ["attempt", "help"])
        self.assertEqual(item["turns"][0]["verdict"], {"attempt_is_correct": False})
        self.assertIsNone(item["turns"][1]["verdict"])          # not given = None

    def test_new_item_starts_at_tier_0(self):
        item = store.get_item(self.db, self.new_item())
        self.assertEqual((item["status"], item["tier"], item["turns"]), ("new", 0, []))

    def test_unknown_item_is_none(self):
        self.assertIsNone(store.get_item(self.db, "no-such-id"))

    def test_unknown_turn_field_is_rejected(self):
        with self.assertRaises(ValueError):
            store.add_turn(self.db, self.new_item(), event="attempt", colour="red")


if __name__ == "__main__":
    unittest.main()