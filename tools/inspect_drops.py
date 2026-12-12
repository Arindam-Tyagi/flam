"""Print random dropped docs for each (stage, reason), to look for false positives.

Usage: python tools/inspect_drops.py <raw_dir> [per_reason] [seed]
Runs the per-document stages (read, normalize, language, filters) directly on raw data.
"""

import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.stdout.reconfigure(encoding="utf-8")  # Windows consoles cannot print Devanagari otherwise

from pipeline import main as pipeline_main  # noqa: E402
from pipeline import reader  # noqa: E402


def sample_drops(raw_dir, per_reason, seed):
    """Reservoir sampling: a fair random sample per reason without keeping all drops."""
    rng = random.Random(seed)
    seen = {}      # (stage, reason) -> how many dropped so far
    samples = {}   # (stage, reason) -> list of docs
    for record in reader.read_records(raw_dir):
        doc = pipeline_main.clean_record(record)
        if not doc["drop"]:
            continue
        key = doc["drop"]
        seen[key] = seen.get(key, 0) + 1
        bucket = samples.setdefault(key, [])
        if len(bucket) < per_reason:
            bucket.append(doc)
        else:
            j = rng.randrange(seen[key])
            if j < per_reason:
                bucket[j] = doc
    return seen, samples


def main():
    raw_dir = sys.argv[1]
    per_reason = int(sys.argv[2]) if len(sys.argv) > 2 else 5
    seed = int(sys.argv[3]) if len(sys.argv) > 3 else 0
    seen, samples = sample_drops(raw_dir, per_reason, seed)
    for key in sorted(samples):
        print(f"\n===== {key[0]} / {key[1]}: {seen[key]} dropped =====")
        for doc in samples[key]:
            text = (doc["text"] or "")[:300].replace("\n", " / ")
            print(f"- [{doc['id']}] ({doc['lang']}) {text}")


if __name__ == "__main__":
    main()
