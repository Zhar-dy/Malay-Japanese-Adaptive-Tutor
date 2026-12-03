"""Tests for query rewriting (no Ollama needed)."""
import json
import unittest

from backend.app.services import rewrite


def hit(name):
    return {"id": f"openjlpt:grammar:{name}", "metadata": {"pattern": name}}


class ParsePointsTest(unittest.TestCase):
    def test_pattern_and_name_become_one_phrase(self):
        text = json.dumps({"grammar_points": [
            {"category": "particle", "pattern": "〜を", "name_en": "object particle"},
            {"category": "word_order", "pattern": "語順", "name_en": "verb at the end"},
        ]}, ensure_ascii=False)
        self.assertEqual(rewrite.parse_points(text),
                         ["〜を (object particle)", "語順 (verb at the end)"])

    def test_broken_reply_gives_empty_list(self):
        self.assertEqual(rewrite.parse_points("not json"), [])
        self.assertEqual(rewrite.parse_points('{"other": 1}'), [])

    def test_keeps_at_most_three_points(self):
        points = [{"category": "other", "pattern": f"p{n}", "name_en": "x"} for n in range(5)]
        text = json.dumps({"grammar_points": points})
        self.assertEqual(len(rewrite.parse_points(text)), 3)

    def test_empty_point_is_skipped(self):
        text = json.dumps({"grammar_points": [{"category": "other", "pattern": " ", "name_en": ""}]})
        self.assertEqual(rewrite.parse_points(text), [])


class RewriteMessagesTest(unittest.TestCase):
    def test_only_meaning_and_attempt_are_sent(self):
        messages = rewrite.rewrite_messages("Saya makan nasi.", "私は食べますご飯を。")
        sent = json.loads(messages[1]["content"])
        self.assertEqual(set(sent), {"intended_meaning", "learner_attempt"})


class MergeHitsTest(unittest.TestCase):
    def test_round_robin_without_repeats(self):
        normal = [hit("a"), hit("b"), hit("c")]
        named = [hit("x"), hit("a"), hit("y")]
        merged = rewrite.merge_hits([normal, named], 3)
        self.assertEqual([h["metadata"]["pattern"] for h in merged], ["a", "x", "b"])

    def test_stops_at_top_k(self):
        merged = rewrite.merge_hits([[hit("a")], [hit("b")], [hit("c")], [hit("d")]], 3)
        self.assertEqual(len(merged), 3)

    def test_no_lists_gives_empty(self):
        self.assertEqual(rewrite.merge_hits([], 3), [])