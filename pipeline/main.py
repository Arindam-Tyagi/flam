"""Run the pipeline: python -m pipeline.main <raw_dir> <out_dir>

Pass 1 streams every raw record through
    read -> normalize -> language -> quality filters -> dedup -> PII
writing a ledger row for every dropped doc and the surviving docs to a temporary file.
While streaming it also picks the eval set (lowest sha1 of doc id per language).

Pass 2 streams the surviving docs again: eval items are held out, training docs that
leak an eval item are dropped (stage=contamination), the rest go to clean/.

Restart safety: everything is written to <out_dir>/.tmp_run (deleted at start) and only
moved into place at the very end, so a killed run leaves no half output behind.
Determinism: sorted input files, fixed seeds, no timestamps, sorted JSON keys.
"""

import gzip
import hashlib
import io
import json
import os
import shutil
import sys
import time
from collections import Counter

from pipeline import config, dedup, evalset, filters, langid, normalize, pii, reader

PASS_ONE_STAGES = ["read", "lang", "filter", "dedup"]
# manifest.json is moved last: if it exists, the run finished.
OUTPUT_NAMES = ["clean", "ledger.jsonl.gz", "eval.jsonl", "contamination.jsonl",
                "contamination_candidates.jsonl", "manifest.json"]


# ------------------------------------------------------------------ small helpers

def open_gzip_writer(path):
    """gzip text writer with mtime=0, so the same content always gives the same bytes."""
    return io.TextIOWrapper(gzip.GzipFile(path, "wb", compresslevel=6, mtime=0), encoding="utf-8", newline="\n")


def to_json(row):
    return json.dumps(row, ensure_ascii=False, sort_keys=True)


def write_jsonl(path, rows):
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        for row in rows:
            f.write(to_json(row) + "\n")


def sha256_of_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def write_ledger(ledger, doc_id, status, stage=None, reason=None, dup_of=None):
    ledger.write(to_json({"id": doc_id, "status": status, "stage": stage, "reason": reason, "dup_of": dup_of}) + "\n")


# ------------------------------------------------------------------ per-document stages

def clean_record(record):
    """Run one record through the per-document stages (dedup needs shared state, so it is separate).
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


# ------------------------------------------------------------------ pass 1

def pass_one(raw_dir, tmp_dir, ledger, stats):
    """Stream all raw records: drop, dedup, redact. Returns (dedup_state, eval picker)."""
    dedup_state = dedup.new_state()
    picker = evalset.new_picker()
    survivors = open_gzip_writer(os.path.join(tmp_dir, "survivors.jsonl.gz"))
    for n, record in enumerate(reader.read_records(raw_dir), start=1):
        if n % 50_000 == 0:
            print(f"  pass 1: {n} records", flush=True)
        doc = clean_record(record)
        dup_of = None
        if not doc["drop"]:
            reason, dup_of = dedup.check_duplicate(dedup_state, doc["id"], normalize.comparison_key(doc["text"]))
            if reason:
                doc["drop"] = ("dedup", reason)

        # funnel counts: the doc entered every stage up to the one that dropped it.
        # The language is only known after the read stage, so "read" is counted as "all".
        last = PASS_ONE_STAGES.index(doc["drop"][0]) if doc["drop"] else len(PASS_ONE_STAGES) - 1
        for stage in PASS_ONE_STAGES[:last + 1]:
            stats["entered"][(stage, "all" if stage == "read" else doc["lang"])] += 1

        if doc["drop"]:
            stage, reason = doc["drop"]
            stats["dropped"][(stage, reason, "all" if stage == "read" else doc["lang"])] += 1
            write_ledger(ledger, doc["id"], "dropped", stage, reason, dup_of)
            continue
        doc["text"], counts = pii.redact(doc["text"])
        stats["pii"].update(counts)
        row = {"id": doc["id"], "source": doc["source"], "lang": doc["lang"], "text": doc["text"]}
        survivors.write(to_json(row) + "\n")
        stats["survived_pass_one"][doc["lang"]] += 1
        evalset.offer(picker, row)
    survivors.close()
    return dedup_state, picker


# ------------------------------------------------------------------ pass 2

def pass_two(tmp_dir, ledger, dedup_state, picker, stats):
    """Hold out the eval set, remove training docs that leak it, write clean/ parts."""
    eval_docs = evalset.picked_docs(picker, stats["survived_pass_one"])
    eval_ids = {doc["id"] for doc in eval_docs}
    index = evalset.build_eval_index(eval_docs)
    matches, borderline = evalset.near_dup_matches(eval_docs, dedup_state)
    leaks = {}   # train id -> (eval id, method); the first match found wins
    for eval_id, train_id, method, _score in matches:
        leaks.setdefault(train_id, (eval_id, method))

    clean_dir = os.path.join(tmp_dir, "clean")
    os.makedirs(clean_dir)
    clean, part, in_part = None, 0, 0
    survivors_path = os.path.join(tmp_dir, "survivors.jsonl.gz")
    with gzip.open(survivors_path, "rt", encoding="utf-8") as survivors:
        for line in survivors:
            doc = json.loads(line)
            stats["entered"][("eval_holdout", doc["lang"])] += 1
            if doc["id"] in eval_ids:
                stats["dropped"][("eval_holdout", "held_out_for_eval", doc["lang"])] += 1
                write_ledger(ledger, doc["id"], "dropped", "eval_holdout", "held_out_for_eval")
                continue

            stats["entered"][("contamination", doc["lang"])] += 1
            found, maybe = evalset.check_train_doc(index, doc)
            matches.extend(found)
            borderline.extend(maybe)
            for eval_id, _train_id, method, _score in found:
                leaks.setdefault(doc["id"], (eval_id, method))
            if doc["id"] in leaks:
                eval_id, method = leaks[doc["id"]]
                stats["dropped"][("contamination", "leak_" + method, doc["lang"])] += 1
                write_ledger(ledger, doc["id"], "dropped", "contamination", "leak_" + method, eval_id)
                continue

            if clean is None or in_part == config.CLEAN_PART_MAX_DOCS:   # start a new part file
                if clean:
                    clean.close()
                clean = open_gzip_writer(os.path.join(clean_dir, f"part-{part:05d}.jsonl.gz"))
                part, in_part = part + 1, 0
            clean.write(to_json(doc) + "\n")
            in_part += 1
            stats["kept"][doc["lang"]] += 1
            write_ledger(ledger, doc["id"], "kept")
    if clean:
        clean.close()
    os.remove(survivors_path)

    write_jsonl(os.path.join(tmp_dir, "eval.jsonl"), eval_docs)
    write_jsonl(os.path.join(tmp_dir, "contamination.jsonl"), contamination_rows(matches))
    write_jsonl(os.path.join(tmp_dir, "contamination_candidates.jsonl"),
                [{"eval_id": e, "train_id": t, "method": m, "score": s} for e, t, m, s in sorted(borderline)])
    stats["eval"] = Counter(doc["lang"] for doc in eval_docs)
    stats["contamination"] = {
        "eval_items_affected": len({m[0] for m in matches}),
        "train_docs_removed": len(leaks),
        "matches_by_method": dict(Counter(m[2] for m in matches)),
        "borderline_candidates": len(borderline),
    }


def contamination_rows(matches):
    """One row per affected eval item: eval_id, train_ids, method (several methods joined by '+')."""
    by_eval = {}
    for eval_id, train_id, method, _score in matches:
        entry = by_eval.setdefault(eval_id, {"train_ids": set(), "methods": set()})
        entry["train_ids"].add(train_id)
        entry["methods"].add(method)
    return [{"eval_id": eval_id, "train_ids": sorted(e["train_ids"]), "method": "+".join(sorted(e["methods"]))}
            for eval_id, e in sorted(by_eval.items())]


# ------------------------------------------------------------------ manifest + finish

def build_manifest(raw_dir, stats):
    funnel = {}
    for (stage, lang), n_in in stats["entered"].items():
        n_dropped = sum(n for (s, _reason, l), n in stats["dropped"].items() if s == stage and l == lang)
        funnel.setdefault(stage, {})[lang] = {"in": n_in, "out": n_in - n_dropped}
    dropped = {}
    for (stage, reason, lang), n in stats["dropped"].items():
        dropped.setdefault(stage, {}).setdefault(reason, {})[lang] = n
    return {
        "inputs": [{"file": rel, "sha256": sha256_of_file(os.path.join(raw_dir, rel)),
                    "bytes": os.path.getsize(os.path.join(raw_dir, rel))} for rel in reader.list_files(raw_dir)],
        "config": {name: value for name, value in vars(config).items() if name.isupper()},
        "stage_order": PASS_ONE_STAGES + ["pii", "eval_holdout", "contamination"],
        "funnel": funnel,
        "dropped": dropped,
        "skipped_at_read": dropped.get("read", {}),
        "pii_redactions": dict(stats["pii"]),
        "eval_items": dict(stats["eval"]),
        "contamination": stats["contamination"],
        "clean_docs": dict(stats["kept"]),
    }


def promote(tmp_dir, out_dir):
    """Move the finished outputs from .tmp_run into out_dir, replacing old ones."""
    for name in OUTPUT_NAMES:
        target = os.path.join(out_dir, name)
        if os.path.isdir(target):
            shutil.rmtree(target)
        elif os.path.exists(target):
            os.remove(target)
        os.replace(os.path.join(tmp_dir, name), target)
    shutil.rmtree(tmp_dir)


def main(raw_dir, out_dir):
    start = time.time()
    tmp_dir = os.path.join(out_dir, ".tmp_run")
    if os.path.exists(tmp_dir):
        shutil.rmtree(tmp_dir)            # leftovers of a killed run
    os.makedirs(tmp_dir)
    stats = {"entered": Counter(), "dropped": Counter(), "pii": Counter(), "kept": Counter(),
             "survived_pass_one": Counter()}

    ledger = open_gzip_writer(os.path.join(tmp_dir, "ledger.jsonl.gz"))
    dedup_state, picker = pass_one(raw_dir, tmp_dir, ledger, stats)
    print(f"  pass 1 done in {time.time() - start:.0f}s", flush=True)
    pass_two(tmp_dir, ledger, dedup_state, picker, stats)
    ledger.close()

    manifest = build_manifest(raw_dir, stats)
    with open(os.path.join(tmp_dir, "manifest.json"), "w", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(manifest, ensure_ascii=False, sort_keys=True, indent=2) + "\n")
    promote(tmp_dir, out_dir)

    print(f"finished in {time.time() - start:.0f}s")
    print("  clean docs:", dict(stats["kept"]), " eval:", dict(stats["eval"]))
    print("  contamination:", stats["contamination"])
    print("  PII redactions:", dict(stats["pii"]))


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit("usage: python -m pipeline.main <raw_dir> <out_dir>")
    main(sys.argv[1], sys.argv[2])
