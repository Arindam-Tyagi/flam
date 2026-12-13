"""Read every file under raw_dir one record at a time.

Each record is a dict with id, source, text and skip. If a record is bad, skip holds
the reason and text is None. A bad record never stops the run.
"""

import csv
import gzip
import io
import json
import os

import pyarrow.parquet as pq

from pipeline import config

csv.field_size_limit(2**31 - 1)

KNOWN_TYPES = ["jsonl", "ndjson", "json", "txt", "csv", "tsv", "parquet"]


def list_files(raw_dir):
    paths = []
    for folder, dirs, files in os.walk(raw_dir):
        for name in files:
            full_path = os.path.join(folder, name)
            rel_path = os.path.relpath(full_path, raw_dir).replace(os.sep, "/")
            paths.append(rel_path)
    paths.sort()
    return paths


def source_of(rel_path):
    # raw/<source>/<file> -> source. A file directly in raw/ uses its own name.
    parts = rel_path.split("/")
    if len(parts) > 1:
        return parts[0]
    return parts[0].split(".")[0]


def file_kind(rel_path):
    name = rel_path.lower()
    if name.endswith(".gz"):
        name = name[:-3]
    for kind in KNOWN_TYPES:
        if name.endswith("." + kind):
            return kind
    return None


# The readers below yield (position, obj, reason).
# Bytes are decoded with "surrogateescape" so bad UTF-8 does not crash here;
# make_record() finds it later and skips the record.

def read_jsonl(f):
    line_no = 0
    for raw in f:
        line_no += 1
        line = raw.decode("utf-8", "surrogateescape").lstrip("\ufeff")
        if not line.strip():
            continue
        try:
            obj = json.loads(line)
        except ValueError:
            yield line_no, None, "bad_json"
            continue
        yield line_no, obj, None


def read_json(f):
    # A .json file can be one big array or JSON lines.
    start = f.read(64).decode("utf-8", "surrogateescape")
    start = start.lstrip("\ufeff \t\r\n")
    f.seek(0)
    if start.startswith("["):
        yield from read_json_array(f)
    else:
        yield from read_jsonl(f)


def read_json_array(f):
    # Read the array in chunks and decode one element at a time,
    # so a huge file never has to fit in memory.
    stream = io.TextIOWrapper(f, encoding="utf-8-sig", errors="surrogateescape")
    decoder = json.JSONDecoder()
    buf = stream.read(config.JSON_CHUNK_CHARS)
    pos = buf.index("[") + 1
    index = 0
    while True:
        while pos < len(buf) and buf[pos] in " \t\r\n,":
            pos += 1
        if pos < len(buf) and buf[pos] == "]":
            return
        try:
            obj, end = decoder.raw_decode(buf, pos)
        except ValueError:
            more = stream.read(config.JSON_CHUNK_CHARS)
            too_long = len(buf) - pos > config.MAX_RECORD_CHARS
            if not more or too_long:
                # broken element: we can't find the next one, so stop this file
                if buf[pos:].strip():
                    yield index + 1, None, "bad_json"
                return
            buf = buf[pos:] + more
            pos = 0
            continue
        index += 1
        yield index, obj, None
        pos = end


def read_txt(f):
    line_no = 0
    for raw in f:
        line_no += 1
        line = raw.decode("utf-8", "surrogateescape").rstrip("\r\n")
        if line.strip():
            yield line_no, {"text": line}, None


def read_csv(f, delimiter):
    stream = io.TextIOWrapper(f, encoding="utf-8-sig", errors="surrogateescape", newline="")
    rows = csv.DictReader(stream, delimiter=delimiter)
    while True:
        try:
            row = next(rows)
        except StopIteration:
            return
        except csv.Error:
            yield rows.line_num, None, "bad_csv_row"
            continue
        yield rows.line_num, row, None


def read_parquet(path):
    pf = pq.ParquetFile(path)
    wanted = config.TEXT_FIELDS + config.ID_FIELDS
    columns = [name for name in pf.schema_arrow.names if name.lower() in wanted]
    if not columns:
        columns = None
    row_no = 0
    for batch in pf.iter_batches(batch_size=config.PARQUET_BATCH_SIZE, columns=columns):
        for row in batch.to_pylist():
            row_no += 1
            yield row_no, row, None


def read_raw(path, kind):
    if kind == "parquet":
        yield from read_parquet(path)
        return
    if path.lower().endswith(".gz"):
        f = gzip.open(path, "rb")
    else:
        f = open(path, "rb")
    with f:
        if kind == "jsonl" or kind == "ndjson":
            yield from read_jsonl(f)
        elif kind == "json":
            yield from read_json(f)
        elif kind == "txt":
            yield from read_txt(f)
        elif kind == "tsv":
            yield from read_csv(f, "\t")
        else:
            yield from read_csv(f, ",")


def find_field(obj, candidates):
    # case-insensitive lookup, first matching candidate wins
    for candidate in candidates:
        for key in obj:
            if isinstance(key, str) and key.lower() == candidate:
                return key
    return None


def is_valid_unicode(text):
    try:
        text.encode("utf-8")
        return True
    except UnicodeEncodeError:
        return False


def own_id(obj, source, seen_ids):
    # Use the record's own id if it has a usable one that we haven't seen yet.
    key = find_field(obj, config.ID_FIELDS)
    if key is None:
        return None
    value = obj[key]
    if value is None or isinstance(value, (dict, list)):
        return None
    value = str(value).strip()
    doc_id = source + ":" + value
    if value == "" or not is_valid_unicode(doc_id) or doc_id in seen_ids:
        return None
    seen_ids.add(doc_id)
    return doc_id


def make_record(rel_path, source, position, obj, reason, seen_ids):
    doc_id = rel_path + ":" + str(position)
    text = None
    if reason is None and not isinstance(obj, dict):
        reason = "not_an_object"
    if reason is None:
        found_id = own_id(obj, source, seen_ids)
        if found_id:
            doc_id = found_id
        key = find_field(obj, config.TEXT_FIELDS)
        if key is None:
            reason = "no_text_field"
        elif not isinstance(obj[key], str):
            reason = "non_string_text"
        elif not obj[key].strip():
            reason = "empty_text"
        elif not is_valid_unicode(obj[key]):
            reason = "invalid_utf8"
        else:
            text = obj[key]
    return {"id": doc_id, "source": source, "text": text, "skip": reason}


def read_records(raw_dir):
    seen_ids = set()
    for rel_path in list_files(raw_dir):
        source = source_of(rel_path)
        kind = file_kind(rel_path)
        if kind is None:
            yield {"id": rel_path, "source": source, "text": None, "skip": "unknown_file_type"}
            continue
        position = 0
        try:
            full_path = os.path.join(raw_dir, rel_path)
            for position, obj, reason in read_raw(full_path, kind):
                yield make_record(rel_path, source, position, obj, reason, seen_ids)
        except Exception:
            # corrupt or truncated file: keep what we got and move on
            yield {"id": rel_path + ":" + str(position + 1), "source": source,
                   "text": None, "skip": "file_read_error"}
