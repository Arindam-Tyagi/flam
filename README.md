# Clean Hindi + Hinglish training corpus

1. Setup (Python 3.13): `pip install -r requirements.txt`
2. Download the raw data (the only step that needs internet, ~450 MB, hash-checked): `./download.sh`
3. Run the pipeline (offline): `./run.sh raw out` → `out/clean/`, `ledger.jsonl.gz`, `eval.jsonl`, `contamination.jsonl`, `manifest.json`
4. Tests: `python -m pytest -q`
5. Settings and thresholds: all in `pipeline/config.py`. Review tools: `tools/inspect_drops.py`, `tools/inspect_dups.py`
6. Sample for reviewers: `python tools/make_sample.py out sample`; check two runs match: `python tools/hash_outputs.py out`
7. In this repo from our run: `eval.jsonl` (200 held-out docs), `sample/clean_sample.jsonl` (1,000 random clean docs), `results/` (manifest, full ledger, contamination files)
8. Sources and licenses: `SOURCES.md`. Choices, numbers and trade-offs: `DECISIONS.md`
