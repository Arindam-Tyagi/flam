"""Pick the eval set and find training docs that leak it.

Eval set: per language, the docs with the lowest sha1(id).
Leak checks: exact text, comparison key, MinHash near-dup, and cross-script
(Devanagari eval text vs. the same words typed in Latin script).
"""

import hashlib
import re

from indic_transliteration import sanscript

from pipeline import config, dedup, normalize


def sha1_digest(text):
    return hashlib.sha1(text.encode("utf-8")).digest()


# ---------- picking the eval set

def new_picker():
    return {lang: [] for lang in config.EVAL_SIZE}


def offer(picker, doc):
    # keep only the EVAL_SIZE docs with the lowest rank seen so far
    lang = doc["lang"]
    if lang not in picker:
        return
    rank = int(hashlib.sha1(doc["id"].encode("utf-8")).hexdigest(), 16)
    chosen = picker[lang]
    chosen.append((rank, doc["id"], doc))
    if len(chosen) > config.EVAL_SIZE[lang]:
        chosen.remove(max(chosen))


def picked_docs(picker, docs_per_lang):
    # never hold out more than EVAL_MAX_SHARE of a language
    result = []
    for lang, chosen in picker.items():
        limit = int(config.EVAL_MAX_SHARE * docs_per_lang.get(lang, 0))
        for rank, doc_id, doc in sorted(chosen)[:limit]:
            result.append(doc)
    result.sort(key=lambda doc: doc["id"])
    return result


# ---------- cross-script: turn both scripts into a rough consonant skeleton

NASAL_RE = re.compile(r"M|\.N|\.n")
NOT_LETTER_RE = re.compile(r"[^a-z ]+")
VOWEL_RE = re.compile(r"[aeiou]")
REPEAT_RE = re.compile(r"(.)\1+")


def latin_skeleton_words(text):
    # "nahi karna hai" -> ["nh", "krn", "h"]
    text = NOT_LETTER_RE.sub(" ", text.lower())
    text = text.replace("w", "v").replace("z", "j")
    words = []
    for word in text.split():
        word = VOWEL_RE.sub("", word)
        word = REPEAT_RE.sub(r"\1", word)
        if word:
            words.append(word)
    return words


def devanagari_to_skeleton_words(text):
    latin = sanscript.transliterate(text, sanscript.DEVANAGARI, sanscript.ITRANS)
    latin = NASAL_RE.sub("", latin)
    return latin_skeleton_words(latin)


def word_ngrams(words, n):
    return {" ".join(words[i:i + n]) for i in range(len(words) - n + 1)}


# ---------- contamination

def build_eval_index(eval_docs):
    index = {"exact": {}, "normalized": {}, "cross_script": {}}
    for doc in eval_docs:
        index["exact"][sha1_digest(doc["text"])] = doc["id"]
        key = normalize.comparison_key(doc["text"])
        index["normalized"][sha1_digest(key)] = doc["id"]
        if doc["lang"] == "hi":
            words = devanagari_to_skeleton_words(doc["text"])
            for gram in word_ngrams(words, config.CROSS_SCRIPT_SHINGLE_WORDS):
                if gram not in index["cross_script"]:
                    index["cross_script"][gram] = set()
                index["cross_script"][gram].add(doc["id"])
    return index


def near_dup_matches(eval_docs, dedup_state):
    """Find training docs similar to eval docs using the dedup LSH index."""
    eval_ids = {doc["id"] for doc in eval_docs}
    matches = []
    borderline = []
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
    """Return (matches, borderline) for one training doc. Rows are (eval_id, train_id, method, score)."""
    matches = []
    borderline = []

    eval_id = index["exact"].get(sha1_digest(doc["text"]))
    if eval_id:
        matches.append((eval_id, doc["id"], "exact", 1.0))

    key = normalize.comparison_key(doc["text"])
    eval_id = index["normalized"].get(sha1_digest(key))
    if eval_id:
        matches.append((eval_id, doc["id"], "normalized", 1.0))

    if doc["lang"] != "hi-Latn" or not index["cross_script"]:
        return matches, borderline

    grams = word_ngrams(latin_skeleton_words(doc["text"]), config.CROSS_SCRIPT_SHINGLE_WORDS)
    shared = {}
    for gram in grams:
        for eval_id in index["cross_script"].get(gram, []):
            shared[eval_id] = shared.get(eval_id, 0) + 1
    for eval_id, count in sorted(shared.items()):
        containment = count / len(grams)
        row = (eval_id, doc["id"], "cross_script", round(containment, 3))
        if count >= config.CROSS_SCRIPT_MIN_SHARED and containment >= config.CROSS_SCRIPT_MIN_CONTAINMENT:
            matches.append(row)
        elif count >= 2 and containment >= config.BORDERLINE_MIN_SCORE:
            borderline.append(row)
    return matches, borderline
