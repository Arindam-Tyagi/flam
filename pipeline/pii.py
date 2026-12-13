"""Replace emails, Indian phone numbers, Aadhaar and PAN numbers with tags."""

import re

EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
# 12 digits starting with 2-9, maybe grouped 4-4-4. Must also pass the Verhoeff check.
AADHAAR_RE = re.compile(r"(?<![0-9])[2-9][0-9]{3}[ -]?[0-9]{4}[ -]?[0-9]{4}(?![0-9])")
PAN_RE = re.compile(r"\b[A-Z]{5}[0-9]{4}[A-Z]\b")
# optional +91 / 91 / 0, then 10 digits starting with 6-9
PHONE_RE = re.compile(r"(?<![0-9])(?:(?:\+91|91|0)[ -]?)?[6-9](?:[ -]?[0-9]){9}(?![0-9])")

VERHOEFF_D = [
    [0, 1, 2, 3, 4, 5, 6, 7, 8, 9], [1, 2, 3, 4, 0, 6, 7, 8, 9, 5],
    [2, 3, 4, 0, 1, 7, 8, 9, 5, 6], [3, 4, 0, 1, 2, 8, 9, 5, 6, 7],
    [4, 0, 1, 2, 3, 9, 5, 6, 7, 8], [5, 9, 8, 7, 6, 0, 4, 3, 2, 1],
    [6, 5, 9, 8, 7, 1, 0, 4, 3, 2], [7, 6, 5, 9, 8, 2, 1, 0, 4, 3],
    [8, 7, 6, 5, 9, 3, 2, 1, 0, 4], [9, 8, 7, 6, 5, 4, 3, 2, 1, 0],
]
VERHOEFF_P = [
    [0, 1, 2, 3, 4, 5, 6, 7, 8, 9], [1, 5, 7, 6, 2, 8, 3, 0, 9, 4],
    [5, 8, 0, 3, 7, 9, 6, 1, 4, 2], [8, 9, 1, 6, 0, 4, 3, 5, 2, 7],
    [9, 4, 5, 3, 1, 2, 6, 8, 7, 0], [4, 2, 8, 6, 5, 7, 3, 9, 0, 1],
    [2, 7, 9, 3, 8, 0, 6, 4, 1, 5], [7, 0, 4, 6, 9, 1, 3, 2, 5, 8],
]


def verhoeff_valid(digits):
    check = 0
    for i, ch in enumerate(reversed(digits)):
        check = VERHOEFF_D[check][VERHOEFF_P[i % 8][int(ch)]]
    return check == 0


def replace_aadhaar(match):
    digits = match.group().replace(" ", "").replace("-", "")
    if verhoeff_valid(digits):
        return "<AADHAAR>"
    return match.group()


# (name, pattern, replacement), run in this order. Aadhaar runs before phone so a
# 12-digit number is not cut in half. The replacement can be a function that decides per match.
PII_TYPES = [
    ("EMAIL", EMAIL_RE, "<EMAIL>"),
    ("AADHAAR", AADHAAR_RE, replace_aadhaar),
    ("PAN", PAN_RE, "<PAN>"),
    ("PHONE", PHONE_RE, "<PHONE>"),
]


def redact(text):
    """Return (new_text, counts)."""
    counts = {}
    for name, pattern, replacement in PII_TYPES:
        tag = "<" + name + ">"
        before = text.count(tag)
        text = pattern.sub(replacement, text)
        n = text.count(tag) - before
        if n:
            counts[name] = n
    return text, counts
