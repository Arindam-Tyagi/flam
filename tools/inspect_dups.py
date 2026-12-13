"""Print near-duplicate pairs at different similarity levels, to pick NEAR_DUP_THRESHOLD.

Usage: python tools/inspect_dups.py <raw_dir> [pairs_per_level] [seed]
Each doc is paired with its most similar earlier doc (LSH at 0.5 so we see the whole range).
"""

import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.stdout.reconfigure(encoding="utf-8")

from datasketch import MinHashLSH  # noqa: E402

from pipeline import config, dedup, normalize, reader  # noqa: E402
from pipeline import main as pipeline_main  # noqa: E402

LOW_THRESHOLD = 0.5


def find_pairs(raw_dir):
    lsh = MinHashLSH(threshold=LOW_THRESHOLD, num_perm=config.NUM_PERM)
    hashvalues = {}
    texts = {}
    pairs = []
    for record in reader.read_records(raw_dir):
        doc = pipeline_main.clean_record(record)
        if doc["drop"]:
            continue
        m = dedup.make_minhash(normalize.comparison_key(doc["text"]))
        best_sim = 0.0
        best_id = None
        for candidate in lsh.query(m):
            sim = dedup.similarity(m.hashvalues, hashvalues[candidate])
            if sim > best_sim:
                best_sim = sim
                best_id = candidate
        if best_id is not None:
            pairs.append((best_sim, best_id, doc["id"]))
        lsh.insert(doc["id"], m)
        hashvalues[doc["id"]] = m.hashvalues
        texts[doc["id"]] = doc["text"][:3000]
    return pairs, texts


def show_pair(sim, id_a, id_b, texts):
    # start both snippets a little before the first character where they differ
    a = texts[id_a]
    b = texts[id_b]
    start = 0
    while start < min(len(a), len(b)) and a[start] == b[start]:
        start += 1
    start = max(0, start - 80)
    print("\n  sim=%.2f   first: %s   later: %s   (from char %d)" % (sim, id_a, id_b, start))
    print("    A:", a[start:start + 260].replace("\n", " / "))
    print("    B:", b[start:start + 260].replace("\n", " / "))


def main():
    raw_dir = sys.argv[1]
    per_level = 4
    seed = 0
    if len(sys.argv) > 2:
        per_level = int(sys.argv[2])
    if len(sys.argv) > 3:
        seed = int(sys.argv[3])
    rng = random.Random(seed)
    pairs, texts = find_pairs(raw_dir)

    print("Docs that each threshold would drop (exact copies included):")
    for threshold in [0.5, 0.6, 0.7, 0.8, 0.9, 1.0]:
        count = len([pair for pair in pairs if pair[0] >= threshold])
        print("  >= %.1f: %d" % (threshold, count))

    for level in [0.6, 0.7, 0.8, 0.9]:
        band = sorted(pair for pair in pairs if level - 0.05 <= pair[0] < level + 0.05)
        print("\n===== around %.1f (%d pairs) =====" % (level, len(band)))
        for sim, id_a, id_b in rng.sample(band, min(per_level, len(band))):
            show_pair(sim, id_a, id_b, texts)


if __name__ == "__main__":
    main()
