"""Eval set selection and contamination check.

Eval set: per language, the kept docs with the LOWEST sha1(doc id). This is deterministic
and does not depend on file order. We keep only the current best few in a small heap,
so memory stays tiny while streaming.

Contamination: every training doc is checked against every eval item with 4 methods:
  exact         same text
  normalized    same comparison key (case, punctuation, digits, ZWJ/ZWNJ ignored)
  near_dup      MinHash similarity >= NEAR_DUP_THRESHOLD (reuses the dedup LSH index)
  cross_script  a Devanagari eval item written in Latin script in a hi-Latn training doc
"""

import hashlib
import heapq
import re

from indic_transliteration import sanscript

from pipeline import config, dedup, normalize


# ------------------------------------------------------------------ eval picking

def new_picker():
    return {lang: [] for lang in config.EVAL_SIZE}


def offer(picker, doc):
    """Keep doc if its sha1(id) is among the lowest EVAL_SIZE[lang] seen so far."""
    heap = picker.get(doc["lang"])
    if heap is None:
        return
    rank = int(hashlib.sha1(doc["id"].encode("utf-8")).hexdigest(), 16)
    item = (-rank, doc["id"], doc)   # heapq is a min-heap, so -rank keeps the lowest ranks
    if len(heap) < config.EVAL_SIZE[doc["lang"]]:
        heapq.heappush(heap, item)
    elif item[0] > heap[0][0]:
        heapq.heapreplace(heap, item)


def picked_docs(picker, docs_per_lang):
    """The chosen eval docs, sorted by id. At most EVAL_MAX_SHARE of each language's
    docs (docs_per_lang) are held out; the ones with the lowest sha1(id) are kept."""
    chosen = []
    for lang, heap in picker.items():
        limit = min(len(heap), int(config.EVAL_MAX_SHARE * docs_per_lang.get(lang, 0)))
        lowest_first = sorted(heap, reverse=True)     # items are (-rank, ...): biggest = lowest rank
        chosen += [item[2] for item in lowest_first[:limit]]
    return sorted(chosen, key=lambda d: d["id"])


# ------------------------------------------------------------------ cross-script helpers

NASAL_RE = re.compile(r"M|\.N|\.n")     # ITRANS anusvara / chandrabindu: Hinglish mostly drops them
NOT_LETTER_RE = re.compile(r"[^a-z ]+")
VOWEL_RE = re.compile(r"[aeiou]")
REPEAT_RE = re.compile(r"(.)\1+")


def latin_skeleton_words(latin_text):
    """Loose form of Latin-script Hindi: lowercase, w->v, z->j, vowels removed,
    repeated letters collapsed. 'nahi karna hai' and 'nahIM karanA hai' both -> 'nh krn h'."""
    text = NOT_LETTER_RE.sub(" ", latin_text.lower()).replace("w", "v").replace("z", "j")
    words = [REPEAT_RE.sub(r"\1", VOWEL_RE.sub("", w)) for w in text.split()]
    return [w for w in words if w]


def devanagari_to_skeleton_words(text):
    itrans = sanscript.transliterate(text, sanscript.DEVANAGARI, sanscript.ITRANS)
    return latin_skeleton_words(NASAL_RE.sub("", itrans))


def word_ngrams(words, n):
    return {" ".join(words[i:i + n]) for i in range(len(words) - n + 1)}


# ------------------------------------------------------------------ contamination

def build_eval_index(eval_docs):
    """Lookup tables for the exact, normalized and cross-script checks."""
    index = {"exact": {}, "normalized": {}, "cross_script": {}}
    for doc in eval_docs:
        index["exact"][hashlib.sha1(doc["text"].encode("utf-8")).digest()] = doc["id"]
        key = normalize.comparison_key(doc["text"])
        index["normalized"][hashlib.sha1(key.encode("utf-8")).digest()] = doc["id"]
        if doc["lang"] == "hi":
            grams = word_ngrams(devanagari_to_skeleton_words(doc["text"]), config.CROSS_SCRIPT_SHINGLE_WORDS)
            for gram in grams:
                index["cross_script"].setdefault(gram, set()).add(doc["id"])
    return index


def near_dup_matches(eval_docs, dedup_state):
    """Use the dedup LSH index (all kept docs) to find training docs similar to each eval item.
    Returns (matches, borderline): lists of (eval_id, train_id, method, score)."""
    eval_ids = {doc["id"] for doc in eval_docs}
    matches, borderline = [], []
    for doc in eval_docs:
        m = dedup.make_minhash(normalize.comparison_key(doc["text"]))
        for candidate in sorted(dedup_state["lsh"].query(m)):
            if candidate in eval_ids:
                continue
            score = dedup.similarity(m.hashvalues, dedup_state["kept"][candidate][1])
            row = (doc["id"], candidate, "near_dup", round(score, 3))
            if score >= config.NEAR_DUP_THRESHOLD:
                matches.append(row)
            elif score >= config.BORDERLINE_MIN_SCORE:
                borderline.append(row)
    return matches, borderline


def check_train_doc(index, doc):
    """Check one training doc with the exact, normalized and cross-script methods.
    Returns (matches, borderline): lists of (eval_id, train_id, method, score)."""
    matches, borderline = [], []
    eval_id = index["exact"].get(hashlib.sha1(doc["text"].encode("utf-8")).digest())
    if eval_id:
        matches.append((eval_id, doc["id"], "exact", 1.0))
    key = normalize.comparison_key(doc["text"])
    eval_id = index["normalized"].get(hashlib.sha1(key.encode("utf-8")).digest())
    if eval_id:
        matches.append((eval_id, doc["id"], "normalized", 1.0))

    if doc["lang"] == "hi-Latn" and index["cross_script"]:
        grams = word_ngrams(latin_skeleton_words(doc["text"]), config.CROSS_SCRIPT_SHINGLE_WORDS)
        shared = {}   # eval id -> number of shared 3-grams
        for gram in grams:
            for eval_id in index["cross_script"].get(gram, ()):
                shared[eval_id] = shared.get(eval_id, 0) + 1
        for eval_id, count in sorted(shared.items()):
            containment = count / len(grams)
            row = (eval_id, doc["id"], "cross_script", round(containment, 3))
            if count >= config.CROSS_SCRIPT_MIN_SHARED and containment >= config.CROSS_SCRIPT_MIN_CONTAINMENT:
                matches.append(row)
            elif count >= 2 and containment >= config.BORDERLINE_MIN_SCORE:
                borderline.append(row)
    return matches, borderline
