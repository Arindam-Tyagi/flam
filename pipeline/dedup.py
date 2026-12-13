"""Exact and near-duplicate removal. The first doc we see is kept."""

import hashlib

import numpy as np
from datasketch import MinHash, MinHashLSH

from pipeline import config


def new_state():
    return {
        "exact": {},   # sha1 of comparison key -> id of first doc
        "lsh": MinHashLSH(threshold=config.NEAR_DUP_THRESHOLD, num_perm=config.NUM_PERM),
        "kept": {},    # doc id -> (order, minhash values)
    }


def shingles(key):
    words = key.split()
    n = config.SHINGLE_WORDS
    if len(words) <= n:
        return {" ".join(words)}
    return {" ".join(words[i:i + n]) for i in range(len(words) - n + 1)}


def make_minhash(key):
    m = MinHash(num_perm=config.NUM_PERM, seed=config.MINHASH_SEED)
    m.update_batch([s.encode("utf-8") for s in sorted(shingles(key))])
    return m


def similarity(values_a, values_b):
    # share of minhash values that are equal = estimated Jaccard similarity
    return float(np.mean(values_a == values_b))


def check_duplicate(state, doc_id, key):
    """Return (reason, dup_of) for a duplicate, else register the doc and return (None, None)."""
    digest = hashlib.sha1(key.encode("utf-8")).digest()
    if digest in state["exact"]:
        return "exact_dup", state["exact"][digest]

    m = make_minhash(key)
    best_order = None
    best_id = None
    for candidate in state["lsh"].query(m):
        order, values = state["kept"][candidate]
        if similarity(m.hashvalues, values) >= config.NEAR_DUP_THRESHOLD:
            if best_order is None or order < best_order:
                best_order = order
                best_id = candidate
    if best_id is not None:
        return "near_dup", best_id

    state["exact"][digest] = doc_id
    state["lsh"].insert(doc_id, m)
    state["kept"][doc_id] = (len(state["kept"]), m.hashvalues)
    return None, None
