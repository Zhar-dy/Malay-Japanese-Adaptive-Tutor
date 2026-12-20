import unittest

from backend.app.services import language


class DetectTest(unittest.TestCase):
    def test_malay_meanings_and_questions(self):
        for text in ["Saya makan nasi.", "Saya pergi ke sekolah.", "Esok saya tidak bekerja.",
                     "Apakah fungsi partikel wa?", "Apa beza wa dan ga?"]:
            self.assertEqual(language.detect(text), "ms", text)

    def test_english_meanings_and_questions(self):
        for text in ["I eat rice.", "I go to school.", "I will not work tomorrow.",
                     "What is the function of the particle wa?",
                     "What's the difference between wa and ga?"]:
            self.assertEqual(language.detect(text), "en", text)

    def test_no_clue_or_tie_is_malay(self):
        for text in ["", None, "私はご飯を食べます。", "Ali", "wa ga"]:
            self.assertEqual(language.detect(text), "ms", text)

    def test_word_lists_do_not_overlap(self):
        self.assertEqual(language.MALAY_WORDS & language.ENGLISH_WORDS, set())


class ResolveTest(unittest.TestCase):
    def test_a_chosen_language_wins(self):
        self.assertEqual(language.resolve("ms", "I eat rice."), "ms")
        self.assertEqual(language.resolve("en", "Saya makan nasi."), "en")

    def test_auto_follows_the_text(self):
        self.assertEqual(language.resolve("auto", "I eat rice."), "en")
        self.assertEqual(language.resolve("auto", "Saya makan nasi."), "ms")


if __name__ == "__main__":
    unittest.main()
