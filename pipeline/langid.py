"""Language label from simple, explainable rules (source labels are not trusted).

    1. Count letters only (Devanagari vowel signs count as letters). No letters -> "other"
    2. Mostly Devanagari letters:
         short text, or enough common Hindi words     -> "hi"   (English words mixed in are fine)
         otherwise (Marathi, Sanskrit, Nepali, ...)   -> "other"
    3. Mostly Latin letters:
         enough common romanised Hindi words          -> "hi-Latn"
         otherwise                                    -> "en"
    4. Anything else (Urdu script, Bengali, ...)      -> "other"
"""

import re

from pipeline import config

LETTER_RE = re.compile(r"[^\W\d_]")                  # any letter, any script
DEVANAGARI_LETTER_RE = re.compile(r"[\u0904-\u0939\u093d\u0950\u0958-\u0961\u0972-\u097f]")
# Devanagari vowel signs (matras like ा ि ी े) and nasal marks are not "letters" for Python,
# but they are vowels, just like a/e/i/o/u in Latin. Without counting them, Latin text gets
# about twice the weight in mixed documents.
DEVANAGARI_SIGN_RE = re.compile(r"[\u0900-\u0903\u093a-\u093c\u093e-\u094c\u094e\u094f\u0955-\u0957\u0962\u0963]")
LATIN_LETTER_RE = re.compile(r"[A-Za-z]")
DEVANAGARI_WORD_RE = re.compile(r"[\u0900-\u0963\u0966-\u097f\u200c\u200d]+")  # danda excluded
LATIN_WORD_RE = re.compile(r"[a-z]+")

HINDI_WORDS = set(config.HINDI_WORDS)
ROMAN_HINDI_WORDS = set(config.ROMAN_HINDI_WORDS)


def share_of_known_words(words, known):
    """Return (hits, hits / number of words)."""
    if not words:
        return 0, 0.0
    hits = sum(1 for w in words if w in known)
    return hits, hits / len(words)


def detect_language(text):
    signs = len(DEVANAGARI_SIGN_RE.findall(text))
    letters = len(LETTER_RE.findall(text)) + signs
    if letters == 0:
        return "other"
    devanagari = len(DEVANAGARI_LETTER_RE.findall(text)) + signs
    latin = len(LATIN_LETTER_RE.findall(text))

    if devanagari / letters >= config.DEVANAGARI_MIN_SHARE:
        words = DEVANAGARI_WORD_RE.findall(text)
        if len(words) < config.HI_WORD_CHECK_MIN_WORDS:
            return "hi"
        _, share = share_of_known_words(words, HINDI_WORDS)
        return "hi" if share >= config.HI_MIN_HINDI_WORD_SHARE else "other"

    if latin / letters >= config.LATIN_MIN_SHARE:
        hits, share = share_of_known_words(LATIN_WORD_RE.findall(text.lower()), ROMAN_HINDI_WORDS)
        if hits >= config.HI_LATN_MIN_HITS and share >= config.HI_LATN_MIN_WORD_SHARE:
            return "hi-Latn"
        return "en"

    return "other"
