"""Print near-duplicate pairs at different similarity levels, to choose NEAR_DUP_THRESHOLD.

Usage: python tools/inspect_dups.py <raw_dir> [pairs_per_level] [seed]

Runs read -> normalize -> language -> filters, then pairs every doc with its most
similar EARLIER doc (MinHash estimate, LSH at a low 0.5 threshold so we see the
range). Prints how many docs each threshold would drop, then sample pairs around
0.6 / 0.7 / 0.8 / 0.9, starting each snippet where the two texts first differ.
"""

import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.stdout.reconfigure(encoding="utf-8")

from datasketch import MinHashLSH  # noqa: E402

from pipeline import config, dedup, main as pipeline_main, normalize, reader  # noqa: E402

LOW_THRESHOLD = 0.5


def find_pairs(raw_dir):
    lsh = MinHashLSH(threshold=LOW_THRESHOLD, num_perm=config.NUM_PERM)
    hashvalues, texts, pairs = {}, {}, []
    for record in reader.read_records(raw_dir):
        doc = pipeline_main.clean_record(record)
        if doc["drop"]:
            continue
        m = dedup.make_minhash(normalize.comparison_key(doc["text"]))
        best = (0.0, None)
        for candidate in lsh.query(m):
            sim = dedup.similarity(m.hashvalues, hashvalues[candidate])
            if sim > best[0]:
                best = (sim, candidate)
        if best[1] is not None:
            pairs.append((best[0], best[1], doc["id"]))
        lsh.insert(doc["id"], m)
        hashvalues[doc["id"]] = m.hashvalues
        texts[doc["id"]] = doc["text"][:3000]
    return pairs, texts


def show_pair(sim, id_a, id_b, texts):
    a, b = texts[id_a], texts[id_b]
    start = 0
    while start < min(len(a), len(b)) and a[start] == b[start]:
        start += 1
    start = max(0, start - 80)
    print(f"\n  sim={sim:.2f}   first: {id_a}   later: {id_b}   (from char {start})")
    print("    A:", a[start:start + 260].replace("\n", " / "))
    print("    B:", b[start:start + 260].replace("\n", " / "))


def main():
    raw_dir = sys.argv[1]
    per_level = int(sys.argv[2]) if len(sys.argv) > 2 else 4
    rng = random.Random(int(sys.argv[3]) if len(sys.argv) > 3 else 0)
    pairs, texts = find_pairs(raw_dir)
    print("Docs that each threshold would drop (exact copies included):")
    for t in [0.5, 0.6, 0.7, 0.8, 0.9, 1.0]:
        print(f"  >= {t:.1f}: {sum(1 for p in pairs if p[0] >= t)}")
    for level in [0.6, 0.7, 0.8, 0.9]:
        band = sorted(p for p in pairs if level - 0.05 <= p[0] < level + 0.05)
        print(f"\n===== around {level} ({len(band)} pairs in [{level - 0.05:.2f}, {level + 0.05:.2f})) =====")
        for sim, id_a, id_b in rng.sample(band, min(per_level, len(band))):
            show_pair(sim, id_a, id_b, texts)


if __name__ == "__main__":
    main()
