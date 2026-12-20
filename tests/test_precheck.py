import unittest

from backend.app.services import precheck


class HasJapaneseTest(unittest.TestCase):
    def test_romaji_and_punctuation_only_are_not_japanese(self):
        for text in ["gohan wo tabemasu", "watashi wa gakusei desu.", "。", "", None, "123"]:
            self.assertFalse(precheck.has_japanese(text), text)

    def test_any_kana_or_kanji_is_japanese(self):
        for text in ["私はご飯を食べます。", "わたしはがくせいです", "コーヒー", "ｺｰﾋｰ", "gohan を tabemasu"]:
            self.assertTrue(precheck.has_japanese(text), text)


class WaForTopicTest(unittest.TestCase):
    def test_wa_written_for_the_topic_particle(self):
        cases = {
            "私わご飯を食べます。": "私わ",
            "わたしわがくせいです。": "わたしわ",
            "これわ本です。": "これわ",
            "今日わ日曜日です。": "今日わ",
            "コーヒーわおいしいです。": "コーヒーわ",
            "田中さんわ先生です。": "さんわ",
            "私わいつも七時に起きます。": "私わ",
        }
        for text, spot in cases.items():
            self.assertEqual(precheck.find_wa_for_topic(text), spot, text)

    def test_wa_inside_words_is_not_flagged(self):
        for text in ["私はご飯を食べます。", "授業が終わります。", "授業が終わった。", "日本語がわかります。",
                     "これわかりますか。", "電話をかけます。", "わたしは学生です。", "宿題をわすれました。",
                     "味わう", "かわいいです。", "こわいです。", ""]:
            self.assertIsNone(precheck.find_wa_for_topic(text), text)


if __name__ == "__main__":
    unittest.main()
