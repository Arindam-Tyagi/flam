"""Random sample of the cleaned output (fixed seed), for reviewers.

Usage: python tools/make_sample.py <out_dir> <sample_dir> [n=1000] [seed=0]
Writes <sample_dir>/clean_sample.jsonl, sorted by id. Reservoir sampling: one pass,
only n docs in memory.
"""

import glob
import gzip
import json
import os
import random
import sys


def main():
    out_dir, sample_dir = sys.argv[1], sys.argv[2]
    n = int(sys.argv[3]) if len(sys.argv) > 3 else 1000
    rng = random.Random(int(sys.argv[4]) if len(sys.argv) > 4 else 0)
    sample, seen = [], 0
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
    os.makedirs(sample_dir, exist_ok=True)
    sample.sort(key=lambda line: json.loads(line)["id"])
    with open(os.path.join(sample_dir, "clean_sample.jsonl"), "w", encoding="utf-8", newline="\n") as f:
        f.writelines(sample)
    print(f"sampled {len(sample)} of {seen} clean docs")


if __name__ == "__main__":
    main()
