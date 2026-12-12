"""Quality filters: a few simple, named rules. Each returns a reason code or None.

Written so that legitimate-but-unusual text survives:
  * short proverbs / dohe   -> MIN_WORDS is only 3
  * poems with refrains     -> repeated lines only count in longer texts, measured in characters
  * tables of numbers       -> digits count as "good" characters, and repeated short cells
                               ("0", "1") hardly add to the repeated-characters share
  * tweets quoting a link   -> URLs are judged per link, not by how long the URL is
"""

import re

from pipeline import config

# Characters that are neither letters/digits (\w), spaces, nor Devanagari (whose vowel
# signs are not \w in Python). "_" is \w but we count it as a symbol.
SYMBOL_RE = re.compile(r"[^\w\s\u0900-\u0963\u0966-\u097f]|_")
SPACE_RE = re.compile(r"\s")
SYMBOL_RUN_RE = re.compile(r"([^\w\s])\1+")   # "......" or "!!!!" -> one character
URL_RE = re.compile(r"https?://\S+|www\.\S+")
MARKUP_RE = re.compile(
    r"</?[a-zA-Z][^<>]{0,200}>"          # HTML tags
    r"|&(?:nbsp|amp|lt|gt|quot|#\d+);"   # HTML entities
    r"|\{\{|\}\}|\[\[|\]\]|'''|\{\||\|\}"  # wiki templates, links, bold, tables
)


def too_short(text):
    return len(text.split()) < config.MIN_WORDS


def garbled_encoding(text):
    hits = sum(text.count(marker) for marker in config.MOJIBAKE_MARKERS)
    words = max(len(text.split()), 1)
    return hits >= config.MOJIBAKE_MIN_HITS and hits / words >= config.MOJIBAKE_MIN_PER_WORD


def markup(text):
    hits = len(MARKUP_RE.findall(text))
    words = max(len(text.split()), 1)
    return hits >= config.MARKUP_MIN_HITS and hits / words > config.MARKUP_MAX_PER_WORD


def mostly_symbols(text):
    text = SYMBOL_RUN_RE.sub(r"\1", text)
    non_space = len(text) - len(SPACE_RE.findall(text))
    if non_space == 0:
        return True
    return len(SYMBOL_RE.findall(text)) / non_space > config.MAX_SYMBOL_SHARE


def url_heavy(text):
    urls = len(URL_RE.findall(text))
    if urls == 0:
        return False
    words_outside_urls = len(URL_RE.sub(" ", text).split())
    return words_outside_urls / urls < config.MIN_WORDS_PER_URL


def repeated_lines(text):
    lines = [line for line in text.split("\n") if line]
    if len(lines) < config.REPEAT_MIN_LINES:
        return False
    seen, repeated_chars = set(), 0
    for line in lines:
        if line in seen:
            repeated_chars += len(line)
        seen.add(line)
    return repeated_chars / sum(len(line) for line in lines) > config.MAX_DUP_LINE_CHAR_SHARE


RULES = [too_short, garbled_encoding, markup, mostly_symbols, url_heavy, repeated_lines]


def check_quality(text):
    """Return the name of the first rule the text fails, or None if it passes all."""
    for rule in RULES:
        if rule(text):
            return rule.__name__
    return None
