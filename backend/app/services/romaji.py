"""Romaji for Japanese text (always shown with the label "auto").

Janome splits the sentence into words and gives each word's reading and part of speech,
so the particle は is read "wa" (not "ha") and ご飯 is one word ("gohan", not "go meshi").
pykakasi then turns each reading (katakana) into romaji. Without Janome, pykakasi works on
the whole text alone (less accurate). Every result says which engine made it.
"""
import re
import unicodedata

import pykakasi

# Hiragana, katakana, kanji and half-width katakana.
JAPANESE = re.compile(r"[぀-ヿ㐀-鿿ｦ-ﾟ]")

# Particles that are NOT read the way they are written.
PARTICLE_ROMAJI = {"は": "wa", "へ": "e"}

_kakasi = pykakasi.kakasi()
try:
    from janome.tokenizer import Tokenizer
    _tokenizer = Tokenizer()  # loads its dictionary once, at import
    ENGINE = "janome+pykakasi"
except ImportError:
    _tokenizer = None
    ENGINE = "pykakasi"


def has_japanese(text):
    """True if the text contains at least one Japanese character."""
    return bool(JAPANESE.search(text))


def tidy(romaji):
    """Full-width punctuation to ASCII, one space between words, and no space before . , ! ?"""
    romaji = re.sub(r"\s+", " ", unicodedata.normalize("NFKC", romaji))
    return re.sub(r"\s+([.,!?])", r"\1", romaji).strip()


def kana_romaji(text):
    """pykakasi on a short piece of text, joined with no spaces."""
    return "".join(token["hepburn"] for token in _kakasi.convert(text))


def joins_previous(pos, previous_pos):
    """True if this word is written together with the one before (tabe + masu = tabemasu)."""
    if pos[0] == "助動詞":            # ます, ました, ません... after a verb or another of them
        return previous_pos in ("動詞", "助動詞")
    if pos[1] == "接続助詞":          # て in 食べて
        return previous_pos == "動詞"
    return False


def janome_romaji(text):
    words, previous_pos = [], None
    for token in _tokenizer.tokenize(text):
        pos = token.part_of_speech.split(",")
        if pos[0] == "助詞" and token.surface in PARTICLE_ROMAJI:
            romaji = PARTICLE_ROMAJI[token.surface]
        else:
            reading = token.reading if token.reading != "*" else token.surface  # "*" = unknown word
            romaji = kana_romaji(reading)
        if words and joins_previous(pos, previous_pos):
            words[-1] += romaji
        else:
            words.append(romaji)
        previous_pos = pos[0]
    return " ".join(word for word in words if word)


def to_romaji(text):
    """Return {"romaji": ..., "romaji_engine": ...} for one piece of text."""
    if not text.strip():
        return {"romaji": "", "romaji_engine": ENGINE}
    if _tokenizer is not None:
        romaji = janome_romaji(text)
    else:
        romaji = " ".join(token["hepburn"] for token in _kakasi.convert(text) if token["hepburn"])
    return {"romaji": tidy(romaji), "romaji_engine": ENGINE}
