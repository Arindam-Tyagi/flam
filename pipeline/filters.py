"""Quality rules. Each rule returns True if the text should be dropped."""

import re

from pipeline import config

# anything that is not a letter, digit, space or Devanagari sign ("_" counts as a symbol)
SYMBOL_RE = re.compile(r"[^\w\s\u0900-\u0963\u0966-\u097f]|_")
SPACE_RE = re.compile(r"\s")
SYMBOL_RUN_RE = re.compile(r"([^\w\s])\1+")
URL_RE = re.compile(r"https?://\S+|www\.\S+")
MARKUP_RE = re.compile(
    r"</?[a-zA-Z][^<>]{0,200}>"
    r"|&(?:nbsp|amp|lt|gt|quot|#\d+);"
    r"|\{\{|\}\}|\[\[|\]\]|'''|\{\||\|\}"
)


def word_count(text):
    return len(text.split())


def too_short(text):
    return word_count(text) < config.MIN_WORDS


def garbled_encoding(text):
    hits = 0
    for marker in config.MOJIBAKE_MARKERS:
        hits += text.count(marker)
    words = max(word_count(text), 1)
    return hits >= config.MOJIBAKE_MIN_HITS and hits / words >= config.MOJIBAKE_MIN_PER_WORD


def markup(text):
    hits = len(MARKUP_RE.findall(text))
    words = max(word_count(text), 1)
    return hits >= config.MARKUP_MIN_HITS and hits / words > config.MARKUP_MAX_PER_WORD


def mostly_symbols(text):
    # "......" counts as one symbol
    text = SYMBOL_RUN_RE.sub(r"\1", text)
    non_space = len(text) - len(SPACE_RE.findall(text))
    if non_space == 0:
        return True
    symbols = len(SYMBOL_RE.findall(text))
    return symbols / non_space > config.MAX_SYMBOL_SHARE


def url_heavy(text):
    urls = len(URL_RE.findall(text))
    if urls == 0:
        return False
    other_words = word_count(URL_RE.sub(" ", text))
    return other_words / urls < config.MIN_WORDS_PER_URL


def repeated_lines(text):
    lines = [line for line in text.split("\n") if line]
    if len(lines) < config.REPEAT_MIN_LINES:
        return False
    seen = set()
    repeated_chars = 0
    total_chars = 0
    for line in lines:
        if line in seen:
            repeated_chars += len(line)
        seen.add(line)
        total_chars += len(line)
    return repeated_chars / total_chars > config.MAX_DUP_LINE_CHAR_SHARE


RULES = [too_short, garbled_encoding, markup, mostly_symbols, url_heavy, repeated_lines]


def check_quality(text):
    """Return the name of the first rule that fails, or None."""
    for rule in RULES:
        if rule(text):
            return rule.__name__
    return None
