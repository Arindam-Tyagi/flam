"""Label each text as hi, hi-Latn, en or other using simple rules."""

import re

from pipeline import config

LETTER_RE = re.compile(r"[^\W\d_]")
DEVANAGARI_LETTER_RE = re.compile(r"[\u0904-\u0939\u093d\u0950\u0958-\u0961\u0972-\u097f]")
# vowel signs (matras) are not letters for Python, but we count them as letters
DEVANAGARI_SIGN_RE = re.compile(r"[\u0900-\u0903\u093a-\u093c\u093e-\u094c\u094e\u094f\u0955-\u0957\u0962\u0963]")
LATIN_LETTER_RE = re.compile(r"[A-Za-z]")
DEVANAGARI_WORD_RE = re.compile(r"[\u0900-\u0963\u0966-\u097f\u200c\u200d]+")
LATIN_WORD_RE = re.compile(r"[a-z]+")

HINDI_WORDS = set(config.HINDI_WORDS)
ROMAN_HINDI_WORDS = set(config.ROMAN_HINDI_WORDS)


def count_known_words(words, known):
    return len([word for word in words if word in known])


def detect_language(text):
    signs = len(DEVANAGARI_SIGN_RE.findall(text))
    letters = len(LETTER_RE.findall(text)) + signs
    if letters == 0:
        return "other"
    devanagari = len(DEVANAGARI_LETTER_RE.findall(text)) + signs
    latin = len(LATIN_LETTER_RE.findall(text))

    if devanagari / letters >= config.DEVANAGARI_MIN_SHARE:
        words = DEVANAGARI_WORD_RE.findall(text)
        # short texts like proverbs skip the word check
        if len(words) < config.HI_WORD_CHECK_MIN_WORDS:
            return "hi"
        share = count_known_words(words, HINDI_WORDS) / len(words)
        if share >= config.HI_MIN_HINDI_WORD_SHARE:
            return "hi"
        return "other"

    if latin / letters >= config.LATIN_MIN_SHARE:
        words = LATIN_WORD_RE.findall(text.lower())
        if not words:
            return "en"
        hits = count_known_words(words, ROMAN_HINDI_WORDS)
        if hits >= config.HI_LATN_MIN_HITS and hits / len(words) >= config.HI_LATN_MIN_WORD_SHARE:
            return "hi-Latn"
        return "en"

    return "other"
