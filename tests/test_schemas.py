"""Practice request shapes: checked by Pydantic before any endpoint code runs."""
import unittest

from pydantic import ValidationError

from backend.app.schemas import PracticeStartRequest


class PracticeStartRequestTest(unittest.TestCase):
    def test_defaults(self):
        request = PracticeStartRequest(intended_meaning="Saya makan nasi.", attempt_ja="私は食べますご飯を。")
        self.assertEqual((request.learner_level, request.level_mode, request.top_k), ("N5", "at_or_below", 3))
        self.assertIsNone(request.case_id)
        self.assertIsNone(request.seed)

    def test_case_id_alone_is_enough(self):
        self.assertEqual(PracticeStartRequest(case_id="case-01").case_id, "case-01")

    def test_texts_needed_without_case(self):
        with self.assertRaises(ValidationError):
            PracticeStartRequest(intended_meaning="Saya makan nasi.")   # no attempt_ja
        with self.assertRaises(ValidationError):
            PracticeStartRequest()

    def test_empty_attempt_and_too_many_sources_are_rejected(self):
        with self.assertRaises(ValidationError):
            PracticeStartRequest(intended_meaning="Saya makan nasi.", attempt_ja="")
        with self.assertRaises(ValidationError):
            PracticeStartRequest(case_id="case-01", top_k=4)


if __name__ == "__main__":
    unittest.main()
