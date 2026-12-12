"""Run the whole pipeline on a tiny messy input: one ledger row per input record,
and a rerun (even after a killed run left .tmp_run behind) gives byte-identical output."""

import gzip
import hashlib
import json
import os

from pipeline import main as pipeline_main


def make_raw(raw):
    os.makedirs(raw / "src")
    lines = [
        json.dumps({"id": i, "text": f"यह दस्तावेज़ संख्या {i} है और इसमें कुछ अलग बातें लिखी हैं जो दूसरे दस्तावेज़ों में नहीं हैं {'क' * i}"},
                   ensure_ascii=False)
        for i in range(30)
    ]
    lines += ['{"id": 100, "text": "broken', '{"id": 101}', '{"id": 102, "text": "The weather is nice today in London."}',
              json.dumps({"id": 103, "text": "yaar aaj bahut garmi hai, ghar se bahar mat nikalna"})]
    (raw / "src" / "a.jsonl").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return len(lines)


def hash_tree(folder):
    digests = {}
    for root, _dirs, files in os.walk(folder):
        for name in files:
            path = os.path.join(root, name)
            digests[os.path.relpath(path, folder)] = hashlib.sha256(open(path, "rb").read()).hexdigest()
    return digests


def test_ledger_complete_and_rerun_identical(tmp_path):
    n_records = make_raw(tmp_path / "raw")
    out = tmp_path / "out"
    os.makedirs(out)
    pipeline_main.main(str(tmp_path / "raw"), str(out))
    first = hash_tree(out)

    with gzip.open(out / "ledger.jsonl.gz", "rt", encoding="utf-8") as f:
        ledger = [json.loads(line) for line in f]
    assert len(ledger) == n_records
    assert len({row["id"] for row in ledger}) == n_records
    eval_ids = {json.loads(line)["id"] for line in open(out / "eval.jsonl", encoding="utf-8")}
    with gzip.open(out / "clean" / "part-00000.jsonl.gz", "rt", encoding="utf-8") as f:
        clean_ids = {json.loads(line)["id"] for line in f}
    assert eval_ids and not (eval_ids & clean_ids)

    os.makedirs(out / ".tmp_run" / "clean")                       # pretend a run was killed
    (out / ".tmp_run" / "clean" / "part-00000.jsonl.gz").write_bytes(b"half written")
    pipeline_main.main(str(tmp_path / "raw"), str(out))
    assert hash_tree(out) == first
