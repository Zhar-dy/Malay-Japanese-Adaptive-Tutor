"""Sentence difficulty estimate with the Colab-trained JLPT BERT (Phase 3A).

The model is loaded lazily on CPU, the first time a sentence is estimated. When the model
folder or the libraries are missing, every answer says {"available": false, "reason": ...}:
the tutor never shows a made-up level.
"""
import importlib.util
import json
import re
import threading
from pathlib import Path

LEVELS = ["N5", "N4", "N3", "N2", "N1"]  # easiest first
NOTE = "Sentence difficulty estimate trained on silver labels; not a proficiency measurement."
LIBRARIES = ["torch", "transformers", "fugashi", "unidic_lite"]  # fugashi + unidic_lite: MeCab
JAPANESE = re.compile(r"[぀-ヿ㐀-䶿一-鿿]")  # kana or kanji

TUTOR_ABOVE_LEVEL = "tutor_output_above_learner_level"


def has_japanese(text):
    return bool(text) and JAPANESE.search(text) is not None


def harder_than(label, level):
    """True when label is a harder JLPT level than level (N4 is harder than N5)."""
    return LEVELS.index(label) > LEVELS.index(level)


def model_folder(model_dir):
    """The folder that holds config.json. The Colab zip has a final/ folder inside, so
    unzipping it into models/jlpt-bert/ may leave the files one level down."""
    model_dir = Path(model_dir)
    for folder in (model_dir, model_dir / "final"):
        if (folder / "config.json").is_file():
            return folder
    return None


def missing_reason(model_dir, libraries=LIBRARIES):
    """Why the classifier cannot run, or None when everything it needs is present."""
    if model_folder(model_dir) is None:
        return f"No trained model in {model_dir} (unzip the Colab export there)."
    missing = [name for name in libraries if importlib.util.find_spec(name) is None]
    if missing:
        return f"Missing Python packages: {', '.join(missing)} (see requirements-classifier.txt)."
    return None


def read_model_info(folder):
    """The model block of every answer, from metrics.json written on Colab."""
    try:
        metrics = json.loads((folder / "metrics.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"base": None, "trained_on": None, "test_agreement": None}
    return {
        "base": metrics.get("base_model"),
        "trained_on": metrics.get("dataset"),
        "trained_date": metrics.get("trained_on"),
        "test_agreement": metrics.get("test_accuracy"),
        "test_macro_f1": metrics.get("test_macro_f1"),
    }


class TransformersPredictor:
    """The real model. Kept apart so tests can use a fake with the same two members."""

    def __init__(self, folder):
        import torch  # heavy imports only when the model is really used
        from transformers import AutoModelForSequenceClassification, AutoTokenizer
        from transformers.utils import logging as hf_logging

        hf_logging.disable_progress_bar()  # no "Loading weights" bar in the server log

        self._torch = torch
        self.tokenizer = AutoTokenizer.from_pretrained(folder)
        self.model = AutoModelForSequenceClassification.from_pretrained(folder)
        self.model.eval()
        id2label = self.model.config.id2label
        self.labels = [id2label[i] for i in range(len(id2label))]
        try:
            metrics = json.loads((folder / "metrics.json").read_text(encoding="utf-8"))
            self.max_length = int(metrics.get("max_length", 128))
        except (OSError, ValueError):
            self.max_length = 128

    def __call__(self, texts):
        """Probabilities per text, in the order of self.labels."""
        with self._torch.inference_mode():
            batch = self.tokenizer(texts, truncation=True, max_length=self.max_length,
                                   padding=True, return_tensors="pt")
            return self._torch.softmax(self.model(**batch).logits, dim=-1).tolist()


class LevelEstimator:
    """One per app. Thread-safe: requests run in a thread pool."""

    def __init__(self, model_dir, predictor_factory=TransformersPredictor, libraries=LIBRARIES):
        self.model_dir = Path(model_dir)
        self.predictor_factory = predictor_factory
        self.libraries = libraries  # tests with a fake predictor need none
        self._predictor = None
        self._info = None
        self._load_error = None
        self._lock = threading.Lock()

    def unavailable_reason(self):
        if self._load_error:
            return self._load_error
        if self._predictor is not None:
            return None
        return missing_reason(self.model_dir, self.libraries)

    def status(self):
        """For /api/health: cheap, never loads the model."""
        reason = self.unavailable_reason()
        if reason:
            return {"available": False, "reason": reason}
        return {"available": True, "loaded": self._predictor is not None,
                "model": read_model_info(model_folder(self.model_dir))}

    def _get_predictor(self):
        with self._lock:
            if self._predictor is None and self._load_error is None:
                reason = missing_reason(self.model_dir, self.libraries)
                if reason:
                    return None
                folder = model_folder(self.model_dir)
                try:
                    self._predictor = self.predictor_factory(folder)
                    self._info = read_model_info(folder)
                except Exception as exc:  # a broken export must not break the tutor
                    self._load_error = f"Model failed to load: {exc}"
        return self._predictor

    def warm_up(self):
        """Load the model in a background thread (about 8 s on CPU), so the first practice
        turn does not wait for it. Does nothing when the model or libraries are missing."""
        if self.unavailable_reason() is None and self._predictor is None:
            threading.Thread(target=self._get_predictor, name="level-warm-up", daemon=True).start()

    def estimate(self, text):
        """One sentence → the /api/level answer."""
        if not has_japanese(text):
            return {"available": False, "reason": "No Japanese characters to estimate."}
        predictor = self._get_predictor()
        if predictor is None:
            return {"available": False, "reason": self.unavailable_reason()}
        try:
            probs = predictor([text])[0]
        except Exception as exc:
            return {"available": False, "reason": f"Estimate failed: {exc}"}
        by_label = dict(zip(predictor.labels, probs))
        label = max(by_label, key=by_label.get)
        return {
            "available": True,
            "label": label,
            "probs": {level: round(by_label.get(level, 0.0), 6) for level in LEVELS},
            "model": self._info,
            "note": NOTE,
        }
