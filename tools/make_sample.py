"""Random sample of the clean output with a fixed seed.

Usage: python tools/make_sample.py <out_dir> <sample_dir> [n=1000] [seed=0]
"""

import glob
import gzip
import json
import os
import random
import sys


def doc_id(line):
    return json.loads(line)["id"]


def main():
    out_dir = sys.argv[1]
    sample_dir = sys.argv[2]
    n = 1000
    seed = 0
    if len(sys.argv) > 3:
        n = int(sys.argv[3])
    if len(sys.argv) > 4:
        seed = int(sys.argv[4])
    rng = random.Random(seed)

    # reservoir sampling: one pass, only n docs in memory
    sample = []
    seen = 0
    for part in sorted(glob.glob(os.path.join(out_dir, "clean", "*.jsonl.gz"))):
        with gzip.open(part, "rt", encoding="utf-8") as f:
            for line in f:
                seen += 1
                if len(sample) < n:
                    sample.append(line)
                else:
                    j = rng.randrange(seen)
                    if j < n:
                        sample[j] = line

    sample.sort(key=doc_id)
    os.makedirs(sample_dir, exist_ok=True)
    with open(os.path.join(sample_dir, "clean_sample.jsonl"), "w", encoding="utf-8", newline="\n") as f:
        f.writelines(sample)
    print("sampled", len(sample), "of", seen, "clean docs")


if __name__ == "__main__":
    main()
