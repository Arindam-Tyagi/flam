"""Run the pipeline: python -m pipeline.main <raw_dir> <out_dir>

Stages so far: read -> normalize -> language. Prints counts.
"""

import sys
import time
from collections import Counter

from pipeline import config, langid, normalize, reader


def clean_record(record):
    """Run one record through the per-document stages.
    Returns (doc, None) if it survives, or (None, (stage, reason, lang)) if dropped."""
    if record["skip"]:
        return None, ("read", record["skip"], "unknown")
    text = normalize.normalize_text(record["text"])
    lang = langid.detect_language(text)
    if lang not in config.KEEP_LANGS:
        return None, ("lang", "lang_" + lang, lang)
    return {"id": record["id"], "source": record["source"], "lang": lang, "text": text}, None


def main(raw_dir, out_dir):
    start = time.time()
    kept = Counter()      # (source, lang) -> docs that survived
    dropped = Counter()   # (source, stage, reason) -> docs dropped
    for record in reader.read_records(raw_dir):
        doc, drop = clean_record(record)
        if doc:
            kept[(doc["source"], doc["lang"])] += 1
        else:
            dropped[(record["source"], drop[0], drop[1])] += 1

    print(f"finished in {time.time() - start:.1f}s")
    for key, n in sorted(kept.items()):
        print("  kept", key, n)
    for key, n in sorted(dropped.items()):
        print("  dropped", key, n)


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit("usage: python -m pipeline.main <raw_dir> <out_dir>")
    main(sys.argv[1], sys.argv[2])
