"""Text normalization.

normalize_text()  -> the cleaned text we output (NFC, no invisible chars, tidy whitespace,
                     newlines kept so poems keep their shape).
comparison_key()  -> a rougher form used ONLY to decide "are these the same text?"
                     (lowercase, no punctuation, ASCII digits, no ZWJ/ZWNJ).

The character groups below are turned into regular expressions once, at import.
"""

import re
import unicodedata

# Invisible characters that carry no meaning: deleted from the text.
INVISIBLE = (
    "\u200b"   # zero-width space
    "\ufeff"   # byte order mark / zero-width no-break space
    "\u00ad"   # soft hyphen
    "\u2060"   # word joiner
    "\u180e"   # Mongolian vowel separator
    "\u200e\u200f"                      # left-to-right / right-to-left marks
    "\u202a\u202b\u202c\u202d\u202e"    # bidi embedding / override
    "\u2066\u2067\u2068\u2069"          # bidi isolates
)
# ZWNJ (U+200C) and ZWJ (U+200D) are NOT in this list. In Devanagari they choose
# how a conjunct is drawn (e.g. a half-form instead of a full ligature), and in
# emoji they join sequences, so deleting them could change how the text renders.
# We keep them in the output text and remove them only in comparison_key(), so two
# texts that differ only by ZWJ/ZWNJ still count as duplicates.
JOINERS = "\u200c\u200d"

# Every kind of horizontal space becomes a normal space.
SPACES = "\t\u00a0\u1680\u202f\u205f\u3000" + "".join(chr(c) for c in range(0x2000, 0x200B))
# Every kind of line break becomes "\n".
LINE_BREAKS = "\r\x0b\x0c\x85  "
# Other control characters (except \n and the ones above) are deleted.
CONTROLS = "".join(chr(c) for c in range(0x20) if chr(c) not in "\n\t\r\x0b\x0c") + "\x7f"

# All Unicode punctuation (categories P*), including the danda । and double danda ॥.
# Only the first 65,536 code points: the rest is historic scripts, and leaving it
# out makes the regex about 10x faster.
PUNCTUATION = "".join(chr(c) for c in range(0x10000)
                      if unicodedata.category(chr(c)).startswith("P")) + "|"


def char_class(chars):
    return re.compile("[" + re.escape(chars) + "]")


DELETE_RE = char_class(INVISIBLE + CONTROLS)
SPACE_RE = char_class(SPACES)
LINE_BREAK_RE = char_class(LINE_BREAKS)
MANY_SPACES_RE = re.compile(r" {2,}")
SPACES_AROUND_NEWLINE_RE = re.compile(r" *\n *")
MANY_NEWLINES_RE = re.compile(r"\n{3,}")

KEY_DELETE_RE = char_class(JOINERS)
KEY_PUNCT_RE = char_class(PUNCTUATION)  # "|" is in here: some people type it instead of a danda
DEVANAGARI_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")


def normalize_text(text):
    """Clean the text we keep. Newlines are kept; at most one empty line in a row."""
    text = text.replace("\r\n", "\n")
    text = DELETE_RE.sub("", text)
    text = SPACE_RE.sub(" ", text)
    text = LINE_BREAK_RE.sub("\n", text)
    if not unicodedata.is_normalized("NFC", text):
        text = unicodedata.normalize("NFC", text)
    text = MANY_SPACES_RE.sub(" ", text)
    text = SPACES_AROUND_NEWLINE_RE.sub("\n", text)   # strips every line
    text = MANY_NEWLINES_RE.sub("\n\n", text)
    return text.strip()


def comparison_key(text):
    """Rough form of an already-normalized text, used only for duplicate checks.
    Punctuation (danda included) becomes a space, so 'हुई।' and 'हुई |' compare equal."""
    key = KEY_DELETE_RE.sub("", text.casefold())
    key = KEY_PUNCT_RE.sub(" ", key).translate(DEVANAGARI_DIGITS)
    return " ".join(key.split())
