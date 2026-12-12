"""Exact and near-duplicate detection. The first doc seen is kept; later copies are dropped.

Exact: sha1 of the comparison key, stored in a dict (digest -> id of the first doc).
Near:  MinHash of word 5-gram shingles + an LSH index (datasketch) to find candidates
       quickly; each candidate's similarity is then checked against the threshold.

Everything lives in one plain dict ("state") built by new_state(). It is all in memory;
DECISIONS.md explains why this is the first thing to break at 2 TB.
"""

import hashlib

import numpy as np
from datasketch import MinHash, MinHashLSH

from pipeline import config


def new_state():
    return {
        "exact": {},     # sha1 digest of comparison key -> id of the first doc with that key
        "lsh": MinHashLSH(threshold=config.NEAR_DUP_THRESHOLD, num_perm=config.NUM_PERM),
        "kept": {},      # doc id -> (order it was added, MinHash hash values)
    }


def shingles(key):
    """Word 5-grams of the comparison key. Texts shorter than 5 words are one shingle."""
    words = key.split()
    n = config.SHINGLE_WORDS
    if len(words) <= n:
        return {" ".join(words)}
    return {" ".join(words[i:i + n]) for i in range(len(words) - n + 1)}


def make_minhash(key):
    m = MinHash(num_perm=config.NUM_PERM, seed=config.MINHASH_SEED)
    m.update_batch([s.encode("utf-8") for s in sorted(shingles(key))])
    return m


def similarity(hashvalues_a, hashvalues_b):
    """Estimated Jaccard similarity: the share of MinHash values that agree."""
    return float(np.mean(hashvalues_a == hashvalues_b))


def check_duplicate(state, doc_id, key):
    """Return (reason, dup_of) if the doc duplicates an earlier kept doc,
    else (None, None) after registering the doc as kept."""
    digest = hashlib.sha1(key.encode("utf-8")).digest()
    if digest in state["exact"]:
        return "exact_dup", state["exact"][digest]

    m = make_minhash(key)
    best = None   # (order, id) of the earliest kept doc that is similar enough
    for candidate in state["lsh"].query(m):
        order, hashvalues = state["kept"][candidate]
        if similarity(m.hashvalues, hashvalues) >= config.NEAR_DUP_THRESHOLD:
            if best is None or order < best[0]:
                best = (order, candidate)
    if best:
        return "near_dup", best[1]

    state["exact"][digest] = doc_id
    state["lsh"].insert(doc_id, m)
    state["kept"][doc_id] = (len(state["kept"]), m.hashvalues)
    return None, None
