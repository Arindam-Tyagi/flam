"""The reader must survive broken input: skip bad records with a reason, never crash."""

import gzip
import json

from pipeline import reader


def read_all(raw_dir):
    return list(reader.read_records(str(raw_dir)))


def test_broken_jsonl_lines_are_skipped_with_reasons(tmp_path):
    src = tmp_path / "messy"
    src.mkdir()
    lines = [
        b'{"id": 1, "text": "\xe0\xa4\xa8\xe0\xa4\xae\xe0\xa4\xb8\xe0\xa5\x8d\xe0\xa4\xa4\xe0\xa5\x87"}',  # good (Hindi)
        b'{"id": 2, "text": "broken json',          # bad_json
        b'{"id": 3, "text": "bad byte \xff here"}',  # invalid_utf8
        b'{"id": 4, "title": "no text"}',            # no_text_field
        b'{"id": 5, "text": 12345}',                 # non_string_text
        b'{"id": 6, "text": "   "}',                 # empty_text
        b'["a", "list"]',                            # not_an_object
        b'',                                         # blank line: ignored
        b'{"id": 1, "Content": "duplicate id"}',     # good; id 1 reused -> falls back to path:line
    ]
    (src / "a.jsonl").write_bytes(b"\n".join(lines) + b"\n")

    records = read_all(tmp_path)
    reasons = [r["skip"] for r in records]
    assert reasons == [None, "bad_json", "invalid_utf8", "no_text_field",
                       "non_string_text", "empty_text", "not_an_object", None]
    assert records[0]["id"] == "messy:1"
    assert records[0]["text"] == "नमस्ते"
    assert records[-1]["id"] == "messy/a.jsonl:9"
    assert records[-1]["text"] == "duplicate id"
    assert all(r["source"] == "messy" for r in records)


def test_other_formats_and_bad_files(tmp_path):
    (tmp_path / "s").mkdir()
    (tmp_path / "s" / "b.csv").write_text("Sentence,English\nyeh accha hai,this is good\n", encoding="utf-8")
    (tmp_path / "s" / "c.json").write_text(json.dumps([{"text": "one"}, {"text": "two"}]), encoding="utf-8")
    (tmp_path / "s" / "d.txt").write_text("line one\n\nline two\n", encoding="utf-8")
    (tmp_path / "s" / "e.pdf").write_bytes(b"%PDF")                           # unknown type
    (tmp_path / "s" / "f.jsonl.gz").write_bytes(gzip.compress(b'{"text": "ok"}\n')[:-8])  # truncated gz
    (tmp_path / "s" / "g.parquet").write_bytes(b"not really parquet")         # corrupt file

    records = read_all(tmp_path)
    texts = [r["text"] for r in records if r["skip"] is None]
    skips = [r["skip"] for r in records if r["skip"]]
    assert texts[:5] == ["yeh accha hai", "one", "two", "line one", "line two"]
    assert "unknown_file_type" in skips
    assert skips.count("file_read_error") >= 1   # the corrupt parquet (and maybe the gz)


def test_files_are_read_in_sorted_order(tmp_path):
    for name in ["z.txt", "a.txt", "m.txt"]:
        (tmp_path / name).write_text(name, encoding="utf-8")
    assert [r["text"] for r in read_all(tmp_path)] == ["a.txt", "m.txt", "z.txt"]
