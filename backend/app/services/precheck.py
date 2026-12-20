"""Fixed checks on a learner's sentence, before any model call.

Pure logic: standard library only. Two things a small model handled badly in free practice:
- a sentence typed in romaji ("gohan wo tabemasu") was explained as if it were Japanese;
- わ written for the topic particle は (私わ) got a hint about some other part of the sentence.
"""
import re

# Hiragana, katakana (full and half width) and kanji. Punctuation such as 。 does not count.
JAPANESE = re.compile(r"[\u3041-\u3096\u30a1-\u30fa\u30fc\uff66-\uff9d\u3400-\u4dbf\u4e00-\u9fff々]")

# Characters after わ that make it part of a word, not a particle: 終わる / 終わります / 終わった /
# 終わらない / 終われば / 味わう / わかる / わすれる. These are left alone. い, え and お are NOT
# here: topic わ is often followed by them (私わいつも, コーヒーわおいしい), and the words they
# would protect (味わい, 味わえる) are above N5.
WORD_AFTER_WA = "るりられろっうかすせ"

KANJI_OR_KATAKANA = r"[\u3400-\u4dbf\u4e00-\u9fff々\u30a1-\u30fa\u30fc]"
# Common N5 words written in hiragana that are often the topic (わたしわ, これわ ...).
TOPIC_KANA_WORDS = ("わたしたち", "わたし", "あなた", "あそこ", "これ", "それ", "あれ", "ここ",
                    "そこ", "きょう", "あした", "かのじょ", "かれ", "ぼく", "さん")

WA_FOR_TOPIC = re.compile(
    rf"(?:{KANJI_OR_KATAKANA}+|{'|'.join(TOPIC_KANA_WORDS)})わ(?![{WORD_AFTER_WA}])")

# What the search and the model are told when the rule fires. No は here: the Tier 1 hint must
# not name the correct particle, and the model reads these words.
WA_GRAMMAR_POINT = "topic particle wa (marks the topic of the sentence)"


def has_japanese(text):
    """True when the text has at least one hiragana, katakana or kanji character."""
    return bool(JAPANESE.search(text or ""))


def find_wa_for_topic(text):
    """The part where わ is written for the topic particle (e.g. "私わ"), or None."""
    match = WA_FOR_TOPIC.search(text or "")
    return match.group(0) if match else None

# Shown instead of a hint when the sentence has no Japanese characters (no model call).
NEED_JAPANESE = ("Sila tulis ayat dalam tulisan Jepun (hiragana, katakana atau kanji), bukan romaji. "
                 "/ Please write the sentence in Japanese script, not romaji.")
