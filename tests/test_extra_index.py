"""Tests for the optional supplementary index (no Ollama or real index needed)."""
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from backend.app import rag_adapter

MAIN_INFO = {"config": {"model_digest": "abc"}}
EXTRA_ENTRIES = [
    {"id": "supplementary:grammar:word-order", "metadata": {"jlpt_level": "N5"}, "vector": [1.0]},
]


class ExtraIndexTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.extra_path = Path(self.tmp.name) / "grammar_extra.sqlite3"

    def test_missing_file_gives_empty_list(self):
        self.assertEqual(rag_adapter.load_extra_entries(self.extra_path, MAIN_INFO), [])

    def test_same_model_returns_entries(self):
        self.extra_path.touch()  # the file only has to exist; load_index is faked
        fake = ({"config": {"model_digest": "abc"}}, EXTRA_ENTRIES)
        with mock.patch.object(rag_adapter, "load_index", return_value=fake):
            self.assertEqual(rag_adapter.load_extra_entries(self.extra_path, MAIN_INFO), EXTRA_ENTRIES)

    def test_different_model_is_refused(self):
        self.extra_path.touch()
        fake = ({"config": {"model_digest": "xyz"}}, EXTRA_ENTRIES)
        with mock.patch.object(rag_adapter, "load_index", return_value=fake):
            with self.assertRaises(ValueError):
                rag_adapter.load_extra_entries(self.extra_path, MAIN_INFO)