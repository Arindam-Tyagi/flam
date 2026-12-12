"""Streaming reader: yields one record at a time from every file under raw_dir.

Every yielded record is a dict:
    {"id": str, "source": str, "text": str or None, "skip": None or reason}

A bad record never stops the run. It comes out with skip=<reason> so main.py
can count it and write a ledger row (status=dropped, stage=read).

Skip reasons:
    unknown_file_type  file extension we cannot read (one row for the whole file)
    file_read_error    the file broke partway (corrupt parquet, truncated .gz, ...)
    bad_json           a line / array element that is not valid JSON
    bad_csv_row        a CSV row the csv module refuses
    not_an_object      valid JSON, but not a {...} object
    no_text_field      none of config.TEXT_FIELDS is present
    non_string_text    the text field is a number, list, ...
    empty_text         the text field is empty or only whitespace
    invalid_utf8       the text contains bytes that are not valid UTF-8
Blank lines are not documents, so they are ignored without a ledger row.
"""

import csv
import gzip
import io
import json
import os
import sys

import pyarrow.parquet as pq

from pipeline import config

# Rows in a CSV file can be very long (whole articles).
csv.field_size_limit(min(sys.maxsize, 2**31 - 1))


# ------------------------------------------------------------ file listing

def list_files(raw_dir):
    """All files under raw_dir as relative '/'-separated paths, sorted.
    Sorting makes the order (and so the output) the same on every machine."""
    paths = []
    for folder, _dirs, files in os.walk(raw_dir):
        for name in files:
            full = os.path.join(folder, name)
            paths.append(os.path.relpath(full, raw_dir).replace(os.sep, "/"))
    return sorted(paths)


def source_of(rel_path):
    """The source name is the top folder under raw_dir.
    A file directly inside raw_dir uses its own name (without extensions)."""
    parts = rel_path.split("/")
    if len(parts) > 1:
        return parts[0]
    return parts[0].split(".")[0]


def file_kind(rel_path):
    """Return (kind, is_gzipped). kind is None for file types we cannot read."""
    name = rel_path.lower()
    gz = name.endswith(".gz")
    if gz:
        name = name[:-3]
    for ext, kind in [(".jsonl", "jsonl"), (".ndjson", "jsonl"), (".json", "json"),
                      (".txt", "txt"), (".csv", "csv"), (".tsv", "tsv"), (".parquet", "parquet")]:
        if name.endswith(ext):
            return kind, gz
    return None, gz


# --------------------------------------------- one generator per file type
# Each yields (position, obj, reason): position is the 1-based line / row
# number, obj is a dict (or None), reason is a skip reason (or None).
# Bytes are decoded with "surrogateescape": invalid UTF-8 never raises here,
# it turns into special characters that make_record() detects later.

def read_jsonl(f):
    for line_no, raw in enumerate(f, start=1):
        line = raw.decode("utf-8", "surrogateescape").lstrip("\ufeff")
        if not line.strip():
            continue
        try:
            yield line_no, json.loads(line), None
        except ValueError:
            yield line_no, None, "bad_json"


def read_json(f):
    """A .json file is either one JSON array of objects, or JSON lines."""
    first = f.read(64).decode("utf-8", "surrogateescape").lstrip("\ufeff \t\r\n")
    f.seek(0)
    if first.startswith("["):
        yield from read_json_array(f)
    else:
        yield from read_jsonl(f)


def read_json_array(f):
    """Stream the elements of a big JSON array without loading the whole file:
    keep a text buffer and pull one complete element at a time out of it."""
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
            # Either the element is cut off at the end of the buffer (read more),
            # or it is broken. A broken element means we cannot find where the next
            # one starts, so we report it once and stop reading this file.
            more = stream.read(config.JSON_CHUNK_CHARS)
            if not more or len(buf) - pos > config.MAX_RECORD_CHARS:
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
    if config.TXT_DOC_MODE == "paragraph":
        yield from read_txt_paragraphs(f)
        return
    for line_no, raw in enumerate(f, start=1):
        line = raw.decode("utf-8", "surrogateescape").rstrip("\r\n")
        if line.strip():
            yield line_no, {"text": line}, None


def read_txt_paragraphs(f):
    """Documents separated by blank lines; position = first line of the paragraph."""
    lines, start, size = [], 0, 0
    for line_no, raw in enumerate(f, start=1):
        line = raw.decode("utf-8", "surrogateescape").rstrip("\r\n")
        if line.strip():
            if not lines:
                start = line_no
            lines.append(line)
            size += len(line)
        if lines and (not line.strip() or size > config.MAX_RECORD_CHARS):
            yield start, {"text": "\n".join(lines)}, None
            lines, size = [], 0
    if lines:
        yield start, {"text": "\n".join(lines)}, None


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
    row_no = 0
    for batch in pf.iter_batches(batch_size=config.PARQUET_BATCH_SIZE, columns=columns or None):
        for row in batch.to_pylist():
            row_no += 1
            yield row_no, row, None


def read_raw(path, kind, gz):
    """Pick the right generator for a file."""
    if kind == "parquet":
        yield from read_parquet(path)
        return
    opener = gzip.open if gz else open
    with opener(path, "rb") as f:
        if kind == "jsonl":
            yield from read_jsonl(f)
        elif kind == "json":
            yield from read_json(f)
        elif kind == "txt":
            yield from read_txt(f)
        elif kind == "csv":
            yield from read_csv(f, ",")
        elif kind == "tsv":
            yield from read_csv(f, "\t")


# ------------------------------------------------------ record -> document

def find_field(obj, candidates):
    """Return the actual key in obj that matches the first candidate (case-insensitive)."""
    for candidate in candidates:
        for key in obj:
            if isinstance(key, str) and key.lower() == candidate:
                return key
    return None


def is_valid_unicode(text):
    """False if text holds lone surrogates: undecodable bytes (via surrogateescape)
    or broken \\ud800-style escapes in JSON. Such text cannot be written as UTF-8."""
    try:
        text.encode("utf-8")
        return True
    except UnicodeEncodeError:
        return False


def own_id(obj, source, seen_ids):
    """The source's own id as '<source>:<id>', or None if it has none, or if that
    id was already used (ids in messy files are not always unique)."""
    key = find_field(obj, config.ID_FIELDS)
    if key is None or obj[key] is None or isinstance(obj[key], (dict, list)):
        return None
    value = str(obj[key]).strip()
    doc_id = f"{source}:{value}"
    if not value or not is_valid_unicode(doc_id) or doc_id in seen_ids:
        return None
    seen_ids.add(doc_id)
    return doc_id


def make_record(rel_path, source, position, obj, reason, seen_ids):
    """Turn one raw item into a record, deciding whether it must be skipped."""
    doc_id = f"{rel_path}:{position}"
    if reason is None and not isinstance(obj, dict):
        reason = "not_an_object"
    text = None
    if reason is None:
        doc_id = own_id(obj, source, seen_ids) or doc_id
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
    """The main entry point: every record from every file, in a fixed order."""
    seen_ids = set()
    for rel_path in list_files(raw_dir):
        source = source_of(rel_path)
        kind, gz = file_kind(rel_path)
        if kind is None:
            yield {"id": rel_path, "source": source, "text": None, "skip": "unknown_file_type"}
            continue
        position = 0
        try:
            for position, obj, reason in read_raw(os.path.join(raw_dir, rel_path), kind, gz):
                yield make_record(rel_path, source, position, obj, reason, seen_ids)
        except Exception:  # corrupt or truncated file: keep what we read, note it, go on
            yield {"id": f"{rel_path}:{position + 1}", "source": source, "text": None,
                   "skip": "file_read_error"}
