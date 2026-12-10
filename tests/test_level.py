"""BERT level check (Phase 3A) with a fake predictor: no torch or model needed."""
import json
import tempfile
import unittest
from pathlib import Path

from backend.app.services import level

METRICS = {"base_model": "tohoku-nlp/bert-base-japanese-v3",
           "dataset": "zhardyz/malay-japanese-adaptive-tutor-wjtsentdil",
           "test_accuracy": 0.876, "test_macro_f1": 0.876, "max_length": 128,
           "trained_on": "2026-11-01"}


class FakePredictor:
    """Same two members as the real one: labels (in model order) and a call."""
    loads = 0

    def __init__(self, folder, probs=(0.1, 0.6, 0.2, 0.07, 0.03)):
        FakePredictor.loads += 1
        self.labels = ["N5", "N4", "N3", "N2", "N1"]
        self.probs = list(probs)

    def __call__(self, texts):
        return [self.probs for _ in texts]


def make_model_dir(root, subfolder=""):
    folder = Path(root) / subfolder
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "config.json").write_text("{}", encoding="utf-8")
    (folder / "metrics.json").write_text(json.dumps(METRICS), encoding="utf-8")
    return Path(root)


class HelperTests(unittest.TestCase):
    def test_has_japanese(self):
        self.assertTrue(level.has_japanese("これは本です。"))
        self.assertTrue(level.has_japanese("本"))
        self.assertFalse(level.has_japanese("Saya makan nasi."))
        self.assertFalse(level.has_japanese(""))

    def test_harder_than(self):
        self.assertTrue(level.harder_than("N4", "N5"))
        self.assertFalse(level.harder_than("N5", "N5"))
        self.assertFalse(level.harder_than("N5", "N4"))


class EstimatorTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        FakePredictor.loads = 0

    def estimator(self, model_dir, factory=FakePredictor):
        return level.LevelEstimator(model_dir, predictor_factory=factory, libraries=())

    def test_missing_folder_is_unavailable_never_a_guess(self):
        estimator = self.estimator(Path(self.tmp.name) / "nothing")
        self.assertFalse(estimator.status()["available"])
        result = estimator.estimate("これは本です。")
        self.assertFalse(result["available"])
        self.assertIn("No trained model", result["reason"])
        self.assertNotIn("label", result)
        self.assertEqual(FakePredictor.loads, 0)

    def test_missing_library_is_unavailable(self):
        model_dir = make_model_dir(self.tmp.name)
        estimator = level.LevelEstimator(model_dir, predictor_factory=FakePredictor,
                                         libraries=("no_such_package_xyz",))
        self.assertIn("no_such_package_xyz", estimator.status()["reason"])
        self.assertFalse(estimator.estimate("本です")["available"])

    def test_estimate_gives_five_probabilities_and_the_top_label(self):
        estimator = self.estimator(make_model_dir(self.tmp.name))
        result = estimator.estimate("これは本です。")
        self.assertTrue(result["available"])
        self.assertEqual(result["label"], "N4")
        self.assertEqual(list(result["probs"]), level.LEVELS)
        self.assertAlmostEqual(sum(result["probs"].values()), 1.0, places=4)
        self.assertEqual(result["model"]["base"], METRICS["base_model"])
        self.assertEqual(result["model"]["test_agreement"], 0.876)
        self.assertEqual(result["note"], level.NOTE)

    def test_model_loads_once_and_only_when_used(self):
        estimator = self.estimator(make_model_dir(self.tmp.name))
        status = estimator.status()
        self.assertTrue(status["available"])
        self.assertFalse(status["loaded"])       # health never loads the model
        self.assertEqual(FakePredictor.loads, 0)
        estimator.estimate("本です")
        estimator.estimate("水を飲みます")
        self.assertEqual(FakePredictor.loads, 1)
        self.assertTrue(estimator.status()["loaded"])

    def test_warm_up_loads_in_the_background(self):
        estimator = self.estimator(make_model_dir(self.tmp.name))
        estimator.warm_up()
        for thread in level.threading.enumerate():
            if thread.name == "level-warm-up":
                thread.join(5)
        self.assertEqual(FakePredictor.loads, 1)
        self.assertTrue(estimator.status()["loaded"])

    def test_warm_up_without_model_does_nothing(self):
        estimator = self.estimator(Path(self.tmp.name) / "nothing")
        estimator.warm_up()
        self.assertEqual(FakePredictor.loads, 0)

    def test_colab_final_subfolder_is_found(self):
        estimator = self.estimator(make_model_dir(self.tmp.name, "final"))
        self.assertTrue(estimator.estimate("本です")["available"])

    def test_text_without_japanese_is_not_estimated(self):
        estimator = self.estimator(make_model_dir(self.tmp.name))
        result = estimator.estimate("Saya makan nasi.")
        self.assertFalse(result["available"])
        self.assertEqual(FakePredictor.loads, 0)

    def test_broken_model_reports_why_and_is_not_retried(self):
        calls = []

        def broken(folder):
            calls.append(folder)
            raise OSError("weights missing")

        estimator = self.estimator(make_model_dir(self.tmp.name), factory=broken)
        first = estimator.estimate("本です")
        self.assertFalse(first["available"])
        self.assertIn("weights missing", first["reason"])
        estimator.estimate("本です")
        self.assertEqual(len(calls), 1)
        self.assertFalse(estimator.status()["available"])


if __name__ == "__main__":
    unittest.main()
