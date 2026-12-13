# Clean Hindi + Hinglish training corpus

A small, reproducible pipeline that turns public Hindi and Hinglish text into training-ready data.
It reads raw files as a stream, cleans them, labels the language, filters junk, removes duplicates,
redacts personal data, holds out an eval set, and removes any training document that leaks it.
It keeps a ledger with one row for every input document.

| | |
|---|---|
| Raw documents | 256,213 from 3 sources |
| Clean documents | 231,769 Hindi (`hi`) + 11,368 Hinglish (`hi-Latn`) |
| Eval set | 200 items (170 `hi`, 30 `hi-Latn`), 0 leaks into training |
| Run time | about 11 minutes, about 1.2 GB memory, single process |

Numbers, trade-offs and examples are in [DECISIONS.md](DECISIONS.md). Sources and licenses are in [SOURCES.md](SOURCES.md).

---

## Quick start

```bash
pip install -r requirements.txt      # Python 3.13, pinned versions
./download.sh                        # only step that needs internet, ~450 MB, sha256-checked
./run.sh raw out                     # runs offline
python -m pytest -q                  # 55 tests
```

`run.sh` works with any folder of input files, for example `./run.sh my_messy_folder my_out`.

---

## Project structure

```
flam/
├── download.sh            # downloads raw data (calls download.py)
├── download.py            # pinned URLs + sha256 check for every source
├── run.sh                 # ./run.sh <raw_dir> <out_dir>
├── requirements.txt       # pinned versions
│
├── pipeline/
│   ├── main.py            # runs everything: pass 1 and pass 2, ledger, manifest
│   ├── config.py          # ALL thresholds and settings (one place to change things)
│   ├── reader.py          # streams jsonl / json / txt / csv / tsv / parquet (+ .gz)
│   ├── normalize.py       # Unicode NFC, invisible characters, whitespace, comparison key
│   ├── langid.py          # hi / hi-Latn / en / other
│   ├── filters.py         # quality rules, each with its own drop reason
│   ├── dedup.py           # exact (sha1) and near-duplicate (MinHash + LSH)
│   ├── pii.py             # <EMAIL>, <AADHAAR>, <PAN>, <PHONE>
│   └── evalset.py         # eval set selection and contamination checks
│
├── tools/
│   ├── inspect_drops.py   # random dropped docs per reason (to find wrong drops)
│   ├── inspect_dups.py    # near-duplicate pairs per similarity level (to pick the threshold)
│   ├── make_sample.py     # 1,000-row random sample of the clean output
│   └── hash_outputs.py    # sha256 of every output file (to prove two runs match)
│
├── tests/                 # one test file per stage + an end-to-end test
│
├── eval.jsonl             # the eval set from our run
├── sample/                # 1,000 random clean documents from our run
├── results/               # manifest, full ledger and contamination files from our run
│
├── DECISIONS.md           # one-page write-up with real numbers
└── SOURCES.md             # name, URL, license, date, hash per source
```

`raw/` (downloaded data) and `out/` (full output) are not committed.

---

## How it works

```mermaid
flowchart TD
    A[raw/ files] --> B[read]
    B --> C[normalize]
    C --> D[language label]
    D --> E[quality filters]
    E --> F[dedup: exact + near]
    F --> G[PII redaction]
    G --> H[(survivors, temp file)]
    G -. pick lowest sha1 per language .-> I[eval set]
    H --> J{eval item?}
    J -- yes --> K[eval.jsonl]
    J -- no --> L{leaks an eval item?}
    L -- yes --> M[dropped: contamination]
    L -- no --> N[clean/]
    B & D & E & F -. dropped docs .-> O[ledger]
    M -.-> O
    N -.-> O
```

The pipeline makes **two passes**.

**Pass 1** handles one record at a time, so memory stays small:

| Step | File | What it does |
|---|---|---|
| Read | `reader.py` | Walks `raw_dir` in sorted order and picks a reader by file type. Bad records (broken JSON, missing text, invalid UTF-8, corrupt file) are skipped with a reason; the run never crashes on them. |
| Normalize | `normalize.py` | Unicode NFC, deletes invisible characters, tidies spaces and line breaks. ZWJ/ZWNJ are kept in the text (they change how Devanagari renders) and removed only in the comparison key. |
| Language | `langid.py` | Counts letters by script. Mostly Devanagari with common Hindi words → `hi`. Mostly Latin with romanised Hindi words (hai, nahi, kya…) → `hi-Latn`. Everything else → `en` / `other`, dropped. Source labels are not trusted. |
| Filter | `filters.py` | `too_short`, `garbled_encoding`, `markup`, `mostly_symbols`, `url_heavy`, `repeated_lines`. Tuned so short proverbs, poems and number tables survive. |
| Dedup | `dedup.py` | Exact: sha1 of the comparison key. Near: MinHash on word 5-grams + LSH, threshold 0.8 (chosen from real pairs). The first doc is kept. |
| PII | `pii.py` | Replaces emails, Indian phone numbers, Aadhaar (checksum must pass) and PAN with tags. Years, prices, pincodes and other numbers survive. |

Survivors go to a temporary file. While streaming, each survivor is offered to the eval picker,
which keeps the documents with the lowest `sha1(id)` per language.

**Pass 2** reads the survivors again:

1. Eval items are held out and written to `eval.jsonl`.
2. Every other document is checked against the eval set four ways: exact text, normalized text,
   MinHash near-copy, and **cross-script** (a Devanagari eval item typed in Latin script, matched
   on a consonant skeleton: "नहीं करना" and "nahi karna" both become "nh krn").
3. Leaking documents are dropped; everything else goes to `clean/`.

### Safe to rerun

- Output is written to `<out_dir>/.tmp_run` and moved into place only at the end. A killed run
  leaves nothing half-written; the next run deletes the leftovers and starts again.
- Sorted input order, fixed seeds, gzip without timestamps and sorted JSON keys make the output
  byte-identical on every run, including after a kill and restart (checked with `tools/hash_outputs.py`).

---

## Outputs

| Path | Contents |
|---|---|
| `out/clean/part-*.jsonl.gz` | one row per kept document: `id`, `text`, `lang`, `source` |
| `out/ledger.jsonl.gz` | one row per input document: `id`, `status` (kept / dropped), `stage`, `reason`, `dup_of` |
| `out/eval.jsonl` | the eval set |
| `out/contamination.jsonl` | one row per eval item that leaked: `eval_id`, `train_ids`, `method` |
| `out/contamination_candidates.jsonl` | weaker matches below the cut-off, for manual review |
| `out/manifest.json` | sources, input file hashes, all settings, per-stage counts per language |

Ledger rows from our run:

```json
{"dup_of": null, "id": "wikipedia_hi:502486", "reason": null, "stage": null, "status": "kept"}
{"dup_of": "wikipedia_hi:517891", "id": "wikipedia_hi:517895", "reason": "near_dup", "stage": "dedup", "status": "dropped"}
```

---

## Changing behaviour

Every threshold lives in [`pipeline/config.py`](pipeline/config.py). Common changes:

| Change | Where |
|---|---|
| Near-duplicate threshold | `NEAR_DUP_THRESHOLD` |
| Minimum document length | `MIN_WORDS` |
| Keep another language | add it to `KEEP_LANGS` (and `EVAL_SIZE`) |
| Eval set size | `EVAL_SIZE`, `EVAL_MAX_SHARE` |
| Text is in a different column | add the name to `TEXT_FIELDS` |
| New filter rule | write a function in `filters.py` and add it to `RULES` |
| New PII type | add one line to `PII_TYPES` in `pii.py` |
| New file format | add it to `KNOWN_TYPES` and write a reader in `reader.py` |

Run `python -m pytest -q` after a change.

---

## Review tools

```bash
python tools/inspect_drops.py raw 10      # 10 random dropped docs per reason
python tools/inspect_dups.py raw 4        # 4 near-duplicate pairs around 0.6 / 0.7 / 0.8 / 0.9
python tools/make_sample.py out sample    # 1,000-row random sample (seed 0)
python tools/hash_outputs.py out          # hash every output file
```

---

## Sources

| Source | License | Raw docs |
|---|---|---|
| Hindi Wikipedia (`wikimedia/wikipedia`, 20231101.hi) | CC BY-SA 3.0 / GFDL | 81,546 |
| AI4Bharat Sangraha, verified Hindi | CC BY 4.0 | 160,929 |
| PHINC Hinglish tweets (Zenodo 3605597) | CC BY 4.0 | 13,738 |

Pinned URLs, file hashes and download date are in [SOURCES.md](SOURCES.md).
