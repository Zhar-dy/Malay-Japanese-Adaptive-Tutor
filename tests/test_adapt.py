"""Adaptation across sentences: fading and the level suggestion (pure logic)."""
import unittest

from backend.app.services import adapt


def item(status, solved_at_tier=None, level="N5"):
    return {"status": status, "solved_at_tier": solved_at_tier, "level": level}


GOOD = item("solved", 0)          # solved at once
GOOD_AFTER_HINT = item("solved", 1)
OK = item("solved", 2)            # needed 2 hints: neither good nor revealed
REVEALED = item("revealed", None)
OPEN = item("in_progress", None)  # left with "Ayat baharu"


class OutcomeTest(unittest.TestCase):
    def test_outcomes(self):
        for case, expected in [(GOOD, "good"), (GOOD_AFTER_HINT, "good"), (OK, "ok"),
                               (REVEALED, "revealed"), (OPEN, None), (item("new"), None)]:
            with self.subTest(case=case):
                self.assertEqual(adapt.outcome(case), expected)


class ProgressTest(unittest.TestCase):
    def test_nothing_finished_yet(self):
        p = adapt.progress([], "N5")
        self.assertEqual((p["finished"], p["good_streak"], p["fade"], p["suggestion"]),
                         (0, 0, False, None))

    def test_one_good_result_is_not_enough(self):
        p = adapt.progress([GOOD], "N5")
        self.assertFalse(p["fade"])
        self.assertIsNone(p["suggestion"])

    def test_two_good_results_fade_and_suggest_the_next_level(self):
        p = adapt.progress([GOOD, GOOD_AFTER_HINT], "N5")
        self.assertTrue(p["fade"])
        self.assertEqual(p["suggestion"], {"direction": "up", "level": "N4", "streak": 2})

    def test_declined_suggestion_comes_back_after_two_more(self):
        self.assertIsNone(adapt.progress([GOOD] * 3, "N5")["suggestion"])
        self.assertTrue(adapt.progress([GOOD] * 3, "N5")["fade"])  # fading stays on
        self.assertEqual(adapt.progress([GOOD] * 4, "N5")["suggestion"]["level"], "N4")

    def test_a_weaker_result_breaks_the_streak(self):
        for breaker in (OK, REVEALED):
            with self.subTest(breaker=breaker):
                p = adapt.progress([GOOD, GOOD, breaker], "N5")
                self.assertEqual(p["good_streak"], 0)
                self.assertFalse(p["fade"])
                self.assertIsNone(p["suggestion"])

    def test_unfinished_items_count_neither_way(self):
        p = adapt.progress([GOOD, OPEN, GOOD], "N5")
        self.assertEqual((p["finished"], p["good_streak"]), (2, 2))
        self.assertTrue(p["fade"])

    def test_two_revealed_suggest_an_easier_level(self):
        items = [item("revealed", level="N4")] * 2
        p = adapt.progress(items, "N4")
        self.assertEqual(p["suggestion"], {"direction": "down", "level": "N5", "streak": 2})
        self.assertFalse(p["fade"])

    def test_no_level_beyond_n5_or_n1(self):
        self.assertIsNone(adapt.progress([REVEALED] * 2, "N5")["suggestion"])
        self.assertIsNone(adapt.progress([item("solved", 0, "N1")] * 2, "N1")["suggestion"])
        self.assertTrue(adapt.progress([item("solved", 0, "N1")] * 2, "N1")["fade"])

    def test_a_level_change_starts_a_fresh_count(self):
        items = [GOOD, GOOD, item("solved", 0, "N4")]
        p = adapt.progress(items, "N4")
        self.assertEqual((p["finished"], p["good_streak"]), (1, 1))
        self.assertFalse(p["fade"])

    def test_level_steps(self):
        self.assertEqual((adapt.harder("N5"), adapt.easier("N5")), ("N4", None))
        self.assertEqual((adapt.harder("N1"), adapt.easier("N1")), (None, "N2"))


if __name__ == "__main__":
    unittest.main()
