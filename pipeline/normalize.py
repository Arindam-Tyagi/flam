"""normalize_text() cleans the text we keep.
comparison_key() is a rougher version used only to find duplicates.
"""

import re
import unicodedata

# invisible characters we delete
INVISIBLE = (
    "\u200b"   # zero-width space
    "\ufeff"   # byte order mark
    "\u00ad"   # soft hyphen
    "\u2060"   # word joiner
    "\u180e"   # mongolian vowel separator
    "\u200e\u200f"
    "\u202a\u202b\u202c\u202d\u202e"
    "\u2066\u2067\u2068\u2069"
)

# ZWNJ and ZWJ change how Devanagari conjuncts are drawn, so we keep them in the
# text and only remove them in the comparison key.
JOINERS = "\u200c\u200d"


def make_spaces():
    chars = "\t\u00a0\u1680\u202f\u205f\u3000"
    for code in range(0x2000, 0x200B):
        chars += chr(code)
    return chars


def make_controls():
    chars = ""
    for code in range(0x20):
        if chr(code) not in "\n\t\r\x0b\x0c":
            chars += chr(code)
    return chars + "\x7f"


def make_punctuation():
    # all punctuation in the first 65536 code points (danda included), plus "|"
    chars = []
    for code in range(0x10000):
        if unicodedata.category(chr(code)).startswith("P"):
            chars.append(chr(code))
    return "".join(chars) + "|"


def char_class(chars):
    return re.compile("[" + re.escape(chars) + "]")


SPACES = make_spaces()
LINE_BREAKS = "\r\x0b\x0c\x85\u2028\u2029"
CONTROLS = make_controls()

DELETE_RE = char_class(INVISIBLE + CONTROLS)
SPACE_RE = char_class(SPACES)
LINE_BREAK_RE = char_class(LINE_BREAKS)
MANY_SPACES_RE = re.compile(r" {2,}")
SPACES_AROUND_NEWLINE_RE = re.compile(r" *\n *")
MANY_NEWLINES_RE = re.compile(r"\n{3,}")

JOINER_RE = char_class(JOINERS)
PUNCT_RE = char_class(make_punctuation())
DEVANAGARI_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")


def normalize_text(text):
    text = text.replace("\r\n", "\n")
    text = DELETE_RE.sub("", text)
    text = SPACE_RE.sub(" ", text)
    text = LINE_BREAK_RE.sub("\n", text)
    if not unicodedata.is_normalized("NFC", text):
        text = unicodedata.normalize("NFC", text)
    text = MANY_SPACES_RE.sub(" ", text)
    text = SPACES_AROUND_NEWLINE_RE.sub("\n", text)
    text = MANY_NEWLINES_RE.sub("\n\n", text)
    return text.strip()


def comparison_key(text):
    key = text.casefold()
    key = JOINER_RE.sub("", key)
    key = PUNCT_RE.sub(" ", key)
    key = key.translate(DEVANAGARI_DIGITS)
    return " ".join(key.split())
