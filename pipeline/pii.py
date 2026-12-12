"""PII redaction: emails, Indian phone numbers, Aadhaar and PAN numbers.

Each kind is replaced by a tag (<EMAIL>, <PHONE>, <AADHAAR>, <PAN>) and counted.
Order matters: Aadhaar runs before phone, so a 12-digit Aadhaar is never half-matched
as a phone number. Only ASCII digits are matched.

Things that must survive: years, prices, pincodes, scores, dates, long counts
like 1,67,47,07,695, and random 12-digit numbers that fail the Aadhaar checksum.
"""

import re
from collections import Counter

EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")

# 12 digits, first digit 2-9, optionally grouped 4-4-4 with spaces or dashes.
# Must also pass the Verhoeff checksum (checked in redact_aadhaar).
AADHAAR_RE = re.compile(r"(?<![0-9])[2-9][0-9]{3}[ -]?[0-9]{4}[ -]?[0-9]{4}(?![0-9])")

# 5 capital letters, 4 digits, 1 capital letter, as a whole word.
PAN_RE = re.compile(r"\b[A-Z]{5}[0-9]{4}[A-Z]\b")

# Optional +91 / 91 / 0, then 10 digits starting with 6-9; spaces or dashes allowed
# between digits. Not part of a longer digit run (the lookarounds).
PHONE_RE = re.compile(r"(?<![0-9])(?:(?:\+91|91|0)[ -]?)?[6-9](?:[ -]?[0-9]){9}(?![0-9])")

# Verhoeff checksum tables (the checksum used by Aadhaar).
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


def redact(text):
    """Return (redacted_text, Counter of redactions by type)."""
    counts = Counter()

    def replace_aadhaar(match):
        digits = match.group().replace(" ", "").replace("-", "")
        if verhoeff_valid(digits):
            counts["AADHAAR"] += 1
            return "<AADHAAR>"
        return match.group()

    text, counts["EMAIL"] = EMAIL_RE.subn("<EMAIL>", text)
    text = AADHAAR_RE.sub(replace_aadhaar, text)
    text, counts["PAN"] = PAN_RE.subn("<PAN>", text)
    text, counts["PHONE"] = PHONE_RE.subn("<PHONE>", text)
    return text, +counts   # +counts drops the zero entries
