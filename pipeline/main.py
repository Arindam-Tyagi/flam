"""Run the pipeline: python -m pipeline.main <raw_dir> <out_dir>

Stages so far: read -> normalize -> language -> quality filters. Prints counts.
"""

import sys
import time
from collections import Counter

from pipeline import config, filters, langid, normalize, reader


def clean_record(record):
    """Run one record through the per-document stages.
    Returns a doc dict; doc["drop"] is None if it survived, else (stage, reason)."""
    doc = {"id": record["id"], "source": record["source"], "lang": "unknown", "text": None, "drop": None}
    if record["skip"]:
        doc["drop"] = ("read", record["skip"])
        return doc
    doc["text"] = normalize.normalize_text(record["text"])
    doc["lang"] = langid.detect_language(doc["text"])
    if doc["lang"] not in config.KEEP_LANGS:
        doc["drop"] = ("lang", "lang_" + doc["lang"])
        return doc
    reason = filters.check_quality(doc["text"])
    if reason:
        doc["drop"] = ("filter", reason)
    return doc


def main(raw_dir, out_dir):
    start = time.time()
    kept = Counter()      # (source, lang) -> docs that survived
    dropped = Counter()   # (stage, reason, lang) -> docs dropped
    for record in reader.read_records(raw_dir):
        doc = clean_record(record)
        if doc["drop"]:
            dropped[doc["drop"] + (doc["lang"],)] += 1
        else:
            kept[(doc["source"], doc["lang"])] += 1

    print(f"finished in {time.time() - start:.1f}s")
    for key, n in sorted(kept.items()):
        print("  kept", key, n)
    for key, n in sorted(dropped.items()):
        print("  dropped", key, n)


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit("usage: python -m pipeline.main <raw_dir> <out_dir>")
    main(sys.argv[1], sys.argv[2])
