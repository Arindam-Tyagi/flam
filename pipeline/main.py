"""Run the pipeline: python -m pipeline.main <raw_dir> <out_dir>

Pass 1: read, normalize, language, filters, dedup, PII. Survivors go to a temp file.
Pass 2: hold out the eval set, drop training docs that leak it, write clean/.
Everything is written to <out_dir>/.tmp_run and moved into place at the end.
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
# manifest.json goes last: if it exists, the run finished
OUTPUT_NAMES = ["clean", "ledger.jsonl.gz", "eval.jsonl", "contamination.jsonl",
                "contamination_candidates.jsonl", "manifest.json"]


def open_gzip_writer(path):
    # mtime=0 so the same content always gives the same bytes
    raw = gzip.GzipFile(path, "wb", compresslevel=6, mtime=0)
    return io.TextIOWrapper(raw, encoding="utf-8", newline="\n")


def to_json(row):
    return json.dumps(row, ensure_ascii=False, sort_keys=True)


def write_jsonl(path, rows):
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        for row in rows:
            f.write(to_json(row) + "\n")


def sha256_of_file(path):
    with open(path, "rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def write_ledger(ledger, doc_id, status, stage=None, reason=None, dup_of=None):
    row = {"id": doc_id, "status": status, "stage": stage, "reason": reason, "dup_of": dup_of}
    ledger.write(to_json(row) + "\n")


def record_drop(ledger, stats, doc_id, stage, reason, lang, dup_of=None):
    stats["dropped"][(stage, reason, lang)] += 1
    write_ledger(ledger, doc_id, "dropped", stage, reason, dup_of)


def clean_record(record):
    """Run the per-document stages. doc["drop"] is None or (stage, reason)."""
    doc = {"id": record["id"], "source": record["source"], "lang": "unknown",
           "text": None, "drop": None}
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


def pass_one(raw_dir, tmp_dir, ledger, stats):
    dedup_state = dedup.new_state()
    picker = evalset.new_picker()
    survivors = open_gzip_writer(os.path.join(tmp_dir, "survivors.jsonl.gz"))
    count = 0
    for record in reader.read_records(raw_dir):
        count += 1
        if count % 50000 == 0:
            print("  pass 1:", count, "records", flush=True)
        stats["source_in"][record["source"]] += 1

        doc = clean_record(record)
        dup_of = None
        if doc["drop"] is None:
            key = normalize.comparison_key(doc["text"])
            reason, dup_of = dedup.check_duplicate(dedup_state, doc["id"], key)
            if reason:
                doc["drop"] = ("dedup", reason)

        # funnel: count the doc in every stage it reached
        # (language is unknown at the read stage, so that one is counted as "all")
        for stage in PASS_ONE_STAGES:
            lang = doc["lang"]
            if stage == "read":
                lang = "all"
            stats["entered"][(stage, lang)] += 1
            if doc["drop"] and doc["drop"][0] == stage:
                break

        if doc["drop"]:
            stage, reason = doc["drop"]
            lang = doc["lang"]
            if stage == "read":
                lang = "all"
            record_drop(ledger, stats, doc["id"], stage, reason, lang, dup_of)
            continue

        text, counts = pii.redact(doc["text"])
        stats["pii"].update(counts)
        row = {"id": doc["id"], "source": doc["source"], "lang": doc["lang"], "text": text}
        survivors.write(to_json(row) + "\n")
        stats["survived_pass_one"][doc["lang"]] += 1
        evalset.offer(picker, row)

    survivors.close()
    return dedup_state, picker


def pass_two(tmp_dir, ledger, dedup_state, picker, stats):
    eval_docs = evalset.picked_docs(picker, stats["survived_pass_one"])
    eval_ids = {doc["id"] for doc in eval_docs}
    index = evalset.build_eval_index(eval_docs)
    matches, borderline = evalset.near_dup_matches(eval_docs, dedup_state)

    leaks = {}   # train id -> (eval id, method), first match wins
    for eval_id, train_id, method, score in matches:
        if train_id not in leaks:
            leaks[train_id] = (eval_id, method)

    writer = new_clean_writer(os.path.join(tmp_dir, "clean"))
    survivors_path = os.path.join(tmp_dir, "survivors.jsonl.gz")
    with gzip.open(survivors_path, "rt", encoding="utf-8") as survivors:
        for line in survivors:
            doc = json.loads(line)
            lang = doc["lang"]

            stats["entered"][("eval_holdout", lang)] += 1
            if doc["id"] in eval_ids:
                record_drop(ledger, stats, doc["id"], "eval_holdout", "held_out_for_eval", lang)
                continue

            stats["entered"][("contamination", lang)] += 1
            leak = find_leak(index, doc, leaks, matches, borderline)
            if leak:
                eval_id, method = leak
                record_drop(ledger, stats, doc["id"], "contamination", "leak_" + method, lang, eval_id)
                continue

            write_clean_doc(writer, doc)
            stats["kept"][lang] += 1
            stats["source_kept"][doc["source"]] += 1
            write_ledger(ledger, doc["id"], "kept")

    close_clean_writer(writer)
    os.remove(survivors_path)

    write_eval_outputs(tmp_dir, eval_docs, matches, borderline)
    stats["eval"] = Counter()
    for doc in eval_docs:
        stats["eval"][doc["lang"]] += 1
    stats["contamination"] = contamination_summary(matches, leaks, borderline)


def find_leak(index, doc, leaks, matches, borderline):
    """Return (eval_id, method) if this training doc leaks an eval item, else None."""
    found, maybe = evalset.check_train_doc(index, doc)
    matches.extend(found)
    borderline.extend(maybe)
    for eval_id, train_id, method, score in found:
        if doc["id"] not in leaks:
            leaks[doc["id"]] = (eval_id, method)
    return leaks.get(doc["id"])


def new_clean_writer(clean_dir):
    # writes clean/part-00000.jsonl.gz, part-00001, ... with CLEAN_PART_MAX_DOCS docs each
    os.makedirs(clean_dir)
    return {"dir": clean_dir, "file": None, "part": 0, "docs_in_part": 0}


def write_clean_doc(writer, doc):
    if writer["file"] is None or writer["docs_in_part"] == config.CLEAN_PART_MAX_DOCS:
        close_clean_writer(writer)
        name = "part-" + str(writer["part"]).zfill(5) + ".jsonl.gz"
        writer["file"] = open_gzip_writer(os.path.join(writer["dir"], name))
        writer["part"] += 1
        writer["docs_in_part"] = 0
    writer["file"].write(to_json(doc) + "\n")
    writer["docs_in_part"] += 1


def close_clean_writer(writer):
    if writer["file"]:
        writer["file"].close()


def write_eval_outputs(tmp_dir, eval_docs, matches, borderline):
    candidate_rows = []
    for eval_id, train_id, method, score in sorted(borderline):
        candidate_rows.append({"eval_id": eval_id, "train_id": train_id,
                               "method": method, "score": score})
    write_jsonl(os.path.join(tmp_dir, "eval.jsonl"), eval_docs)
    write_jsonl(os.path.join(tmp_dir, "contamination.jsonl"), contamination_rows(matches))
    write_jsonl(os.path.join(tmp_dir, "contamination_candidates.jsonl"), candidate_rows)


def contamination_summary(matches, leaks, borderline):
    affected = set()
    by_method = Counter()
    for eval_id, train_id, method, score in matches:
        affected.add(eval_id)
        by_method[method] += 1
    return {
        "eval_items_affected": len(affected),
        "train_docs_removed": len(leaks),
        "matches_by_method": dict(by_method),
        "borderline_candidates": len(borderline),
    }


def contamination_rows(matches):
    # one row per eval item that leaked
    by_eval = {}
    for eval_id, train_id, method, score in matches:
        if eval_id not in by_eval:
            by_eval[eval_id] = {"train_ids": set(), "methods": set()}
        by_eval[eval_id]["train_ids"].add(train_id)
        by_eval[eval_id]["methods"].add(method)
    rows = []
    for eval_id in sorted(by_eval):
        entry = by_eval[eval_id]
        rows.append({"eval_id": eval_id,
                     "train_ids": sorted(entry["train_ids"]),
                     "method": "+".join(sorted(entry["methods"]))})
    return rows


def build_manifest(raw_dir, stats):
    funnel = {}
    for (stage, lang), n_in in stats["entered"].items():
        n_dropped = 0
        for (drop_stage, reason, drop_lang), n in stats["dropped"].items():
            if drop_stage == stage and drop_lang == lang:
                n_dropped += n
        if stage not in funnel:
            funnel[stage] = {}
        funnel[stage][lang] = {"in": n_in, "out": n_in - n_dropped}

    dropped = {}
    for (stage, reason, lang), n in stats["dropped"].items():
        if stage not in dropped:
            dropped[stage] = {}
        if reason not in dropped[stage]:
            dropped[stage][reason] = {}
        dropped[stage][reason][lang] = n

    inputs = []
    for rel_path in reader.list_files(raw_dir):
        full_path = os.path.join(raw_dir, rel_path)
        inputs.append({"file": rel_path, "sha256": sha256_of_file(full_path),
                       "bytes": os.path.getsize(full_path)})

    settings = {name: value for name, value in vars(config).items() if name.isupper()}

    sources = {}
    for source, n_in in stats["source_in"].items():
        sources[source] = {"docs_in": n_in, "docs_kept": stats["source_kept"][source]}

    return {
        "sources": sources,
        "inputs": inputs,
        "config": settings,
        "stage_order": PASS_ONE_STAGES + ["pii", "eval_holdout", "contamination"],
        "funnel": funnel,
        "dropped": dropped,
        "pii_redactions": dict(stats["pii"]),
        "eval_items": dict(stats["eval"]),
        "contamination": stats["contamination"],
        "clean_docs": dict(stats["kept"]),
    }


def promote(tmp_dir, out_dir):
    # move finished outputs from .tmp_run into out_dir, replacing old ones
    for name in OUTPUT_NAMES:
        target = os.path.join(out_dir, name)
        if os.path.isdir(target):
            shutil.rmtree(target)
        elif os.path.exists(target):
            os.remove(target)
        os.replace(os.path.join(tmp_dir, name), target)
    shutil.rmtree(tmp_dir)


def main(raw_dir, out_dir):
    if not os.path.isdir(raw_dir):
        sys.exit("raw_dir must be a folder (put the input file(s) inside one): " + raw_dir)
    start = time.time()
    tmp_dir = os.path.join(out_dir, ".tmp_run")
    if os.path.exists(tmp_dir):
        shutil.rmtree(tmp_dir)   # leftovers of a killed run
    os.makedirs(tmp_dir)
    stats = {"entered": Counter(), "dropped": Counter(), "pii": Counter(),
             "kept": Counter(), "survived_pass_one": Counter(),
             "source_in": Counter(), "source_kept": Counter()}

    ledger = open_gzip_writer(os.path.join(tmp_dir, "ledger.jsonl.gz"))
    dedup_state, picker = pass_one(raw_dir, tmp_dir, ledger, stats)
    print("  pass 1 done in", round(time.time() - start), "s", flush=True)
    pass_two(tmp_dir, ledger, dedup_state, picker, stats)
    ledger.close()

    manifest = build_manifest(raw_dir, stats)
    with open(os.path.join(tmp_dir, "manifest.json"), "w", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(manifest, ensure_ascii=False, sort_keys=True, indent=2) + "\n")
    promote(tmp_dir, out_dir)

    print("finished in", round(time.time() - start), "s")
    print("  clean docs:", dict(stats["kept"]), " eval:", dict(stats["eval"]))
    print("  contamination:", stats["contamination"])
    print("  PII redactions:", dict(stats["pii"]))


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit("usage: python -m pipeline.main <raw_dir> <out_dir>")
    main(sys.argv[1], sys.argv[2])
