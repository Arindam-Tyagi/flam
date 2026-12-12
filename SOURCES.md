# Sources

All files are saved under `raw/<source>/` exactly as downloaded (no edits, no conversion) by `./download.sh`.
URLs are pinned to a fixed Hugging Face commit or Zenodo record; `download.py` checks the sha256 of every file.

| source | name | URL (pinned) | license | download date | file | bytes | sha256 | raw docs (rows in file) |
|---|---|---|---|---|---|---|---|---|
| wikipedia_hi | Hindi Wikipedia, `wikimedia/wikipedia` config `20231101.hi`, file 2 of 2 | https://huggingface.co/datasets/wikimedia/wikipedia/resolve/b04c8d1ceb2f5cd4588862100d08de323dccfbaa/20231101.hi/train-00001-of-00002.parquet | CC BY-SA 3.0 / GFDL | 2026-12-12 | train-00001-of-00002.parquet | 102950659 | 6ea66949ce2be6be06059370816f778d97f31b263f8b235d805a445dc0584d20 | 81,546 |
| sangraha_hi | AI4Bharat Sangraha, verified Hindi, `ai4bharat/sangraha` `verified/hin/data-31.parquet` | https://huggingface.co/datasets/ai4bharat/sangraha/resolve/8b813c3f62d37b2fa174d68c31e8b35ae2fe85e8/verified/hin/data-31.parquet | CC BY 4.0 | 2026-12-12 | data-31.parquet | 344059658 | 7fe326bf20e43b0d087be8740e6d46e2456e9c31fd21d7b63588eea7c40609e8 | 160,929 |
| phinc | PHINC: Parallel Hinglish Social Media Code-Mixed Corpus (Srivastava & Singh, WNUT 2020), Zenodo record 3605597 | https://zenodo.org/records/3605597/files/English-Hindi%20code-mixed%20parallel%20corpus.csv?download=1 | CC BY 4.0 | 2026-12-12 | English-Hindi code-mixed parallel corpus.csv | 2125039 | 325ba383cd6d73e0c3128885e2a79133e612ec03d18c8b55506d0b4b12ec68ed | 13,738 |

Why these files: one whole published file per source (not a row slice), so each raw file can be checked
against the hash the host publishes. Wikipedia file 2 of 2 and Sangraha `data-31` (the smallest verified Hindi
file) were picked only to keep the download small; any fixed file would do.

## Hinglish sources tried

| candidate | result | why |
|---|---|---|
| L3Cube HingCorpus (github.com/l3cube-pune/code-mixed-nlp) | rejected | License is CC BY-NC-SA 4.0 (non-commercial); training a model at a company is commercial use. Also Twitter-scraped and only shared as a Google Drive link (no versioning or published hash). |
| PHINC (Zenodo 3605597, mirrored at HF `veezbo/phinc`) | **accepted** | CC BY 4.0. 13,738 real code-mixed Hinglish social-media sentences (plus human English translations, which the pipeline ignores). Downloaded from the original Zenodo record, whose published md5 we checked. |
| CMU Hinglish DoG (HF `festvox/cmu_hinglish_dog`) | rejected | License listed as "More Information Needed" (the CC BY-SA tag appears to come from the Wikipedia movie pages it is grounded in); Hinglish side is translated, not naturally written. |
| Sangraha synthetic `hin_Latn` | not used | CC BY 4.0, but it is machine-transliterated Hindi Wikipedia, not real Hinglish. |

Total raw rows: 256,213 (81,546 + 160,929 + 13,738).
