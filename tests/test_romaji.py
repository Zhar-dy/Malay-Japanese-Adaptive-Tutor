"""Tests for the romaji service (needs pykakasi; Janome for the sentence tests)."""
import unittest

from backend.app.services.romaji import ENGINE, has_japanese, to_romaji


class RomajiTests(unittest.TestCase):
    def test_kana_becomes_romaji(self):
        self.assertEqual(to_romaji("ねこ")["romaji"].lower(), "neko")

    def test_engine_name_is_reported(self):
        self.assertIn(to_romaji("ねこ")["romaji_engine"], ("janome+pykakasi", "pykakasi"))

    def test_latin_text_has_no_japanese(self):
        self.assertFalse(has_japanese("abc"))
        self.assertFalse(has_japanese(""))

    def test_kanji_kana_and_mixed_text_are_japanese(self):
        for text in ("私", "ねこ", "カタカナ", "Saya suka 寿司"):
            with self.subTest(text=text):
                self.assertTrue(has_japanese(text))

    def test_empty_text_gives_empty_romaji(self):
        self.assertEqual(to_romaji("   ")["romaji"], "")

    def test_punctuation_is_tidy(self):
        self.assertEqual(to_romaji("ねこ。")["romaji"].lower(), "neko.")

    def test_mixed_text_keeps_single_spaces(self):
        self.assertEqual(to_romaji("Saya suka 寿司")["romaji"], "Saya suka sushi")


@unittest.skipUnless(ENGINE == "janome+pykakasi", "Janome is not installed")
class SentenceRomajiTests(unittest.TestCase):
    """Whole sentences: words split correctly, particles read the way they are spoken."""

    def test_sentences(self):
        for text, expected in (
            ("私はご飯を食べます。", "watashi wa gohan wo tabemasu."),   # は = wa; ご飯 one word
            ("これは本です。", "kore wa hon desu."),                     # です stays a word
            ("毎日学校へ行きます。", "mainichi gakkou e ikimasu."),       # へ = e
            ("先生、明日来ますか。", "sensei, ashita kimasu ka."),
            ("昨日、映画を見ました。", "kinou, eiga wo mimashita."),
            ("食べてください。", "tabete kudasai."),                     # て joins the verb
        ):
            with self.subTest(text=text):
                self.assertEqual(to_romaji(text)["romaji"], expected)


if __name__ == "__main__":
    unittest.main()