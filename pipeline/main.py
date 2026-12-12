"""Run the pipeline: python -m pipeline.main <raw_dir> <out_dir>

For now (step 3) it runs the reader and normalization and prints counts.
Later stages and the output files are added step by step.
"""

import sys
import time
from collections import Counter

from pipeline import normalize, reader


def main(raw_dir, out_dir):
    start = time.time()
    read_ok = Counter()       # source -> records read fine
    skipped = Counter()       # (source, reason) -> records skipped
    changed = Counter()       # source -> docs whose text changed when normalized
    for record in reader.read_records(raw_dir):
        if record["skip"]:
            skipped[(record["source"], record["skip"])] += 1
            continue
        read_ok[record["source"]] += 1
        if normalize.normalize_text(record["text"]) != record["text"]:
            changed[record["source"]] += 1

    print(f"finished in {time.time() - start:.1f}s")
    for source in sorted(set(read_ok) | {s for s, _ in skipped}):
        print(f"  {source}: {read_ok[source]} ok, {changed[source]} changed by normalize")
        for (src, reason), n in sorted(skipped.items()):
            if src == source:
                print(f"    skipped {reason}: {n}")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit("usage: python -m pipeline.main <raw_dir> <out_dir>")
    main(sys.argv[1], sys.argv[2])
