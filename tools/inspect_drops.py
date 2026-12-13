"""Print random dropped docs for each (stage, reason), to look for wrong drops.

Usage: python tools/inspect_drops.py <raw_dir> [per_reason] [seed]
"""

import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.stdout.reconfigure(encoding="utf-8")

from pipeline import main as pipeline_main  # noqa: E402
from pipeline import reader  # noqa: E402


def sample_drops(raw_dir, per_reason, seed):
    # reservoir sampling: a fair random sample without keeping every drop
    rng = random.Random(seed)
    seen = {}
    samples = {}
    for record in reader.read_records(raw_dir):
        doc = pipeline_main.clean_record(record)
        if not doc["drop"]:
            continue
        key = doc["drop"]
        seen[key] = seen.get(key, 0) + 1
        if key not in samples:
            samples[key] = []
        bucket = samples[key]
        if len(bucket) < per_reason:
            bucket.append(doc)
        else:
            j = rng.randrange(seen[key])
            if j < per_reason:
                bucket[j] = doc
    return seen, samples


def main():
    raw_dir = sys.argv[1]
    per_reason = 5
    seed = 0
    if len(sys.argv) > 2:
        per_reason = int(sys.argv[2])
    if len(sys.argv) > 3:
        seed = int(sys.argv[3])
    seen, samples = sample_drops(raw_dir, per_reason, seed)
    for key in sorted(samples):
        stage, reason = key
        print("\n=====", stage, "/", reason + ":", seen[key], "dropped =====")
        for doc in samples[key]:
            text = (doc["text"] or "")[:300].replace("\n", " / ")
            print("- [" + doc["id"] + "] (" + doc["lang"] + ")", text)


if __name__ == "__main__":
    main()
