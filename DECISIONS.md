# DECISIONS

Numbers are from one run of `./run.sh raw out` (copy of its manifest: `results/manifest.json`).

## 1. Sources (URLs, hashes, download date: `SOURCES.md`)
| source | license | raw docs, file size | clean docs | clean text |
|---|---|---|---|---|
| Hindi Wikipedia 20231101.hi, file 2/2 | CC BY-SA 3.0 / GFDL | 81,546, 103 MB | 74,524 | 246 MiB |
| AI4Bharat Sangraha verified Hindi, data-31 | CC BY 4.0 | 160,929, 344 MB | 157,288 | 828 MiB |
| PHINC Hinglish tweets (Zenodo 3605597) | CC BY 4.0 | 13,738, 2.1 MB | 11,325 | 1 MiB |

Hinglish tried and rejected: L3Cube HingCorpus (CC BY-NC-SA, Drive-only), CMU Hinglish DoG (license unclear, translated), Sangraha `hin_Latn` (machine-transliterated).

## 2. Funnel (in → out)
| stage | hi | hi-Latn | dropped |
|---|---|---|---|
| read | 256,213 → 256,212 (language not known yet) | | empty_text 1 |
| lang | 240,497 | 11,467 | en 3,597, other 651 |
| filter | → 240,382 | → 11,428 | too_short 85, markup 24, garbled 21, url_heavy 16, repeated_lines 8 |
| dedup | → 231,939 | → 11,398 | exact 4,325, near 4,148 |
| PII | no drops | | PHONE 987, EMAIL 119, AADHAAR 4, PAN 2 redacted |
| eval holdout | → 231,769 | → 11,368 | 200 |
| contamination | → 231,769 | → 11,368 | 0 |

## 3. Near-duplicates
- MinHash (128 perms, seed 1) + LSH on word 5-grams of the comparison key (casefolded, no punctuation or danda, ASCII digits, no ZWJ/ZWNJ). Exact dups first, by sha1 of the same key. First doc kept; `dup_of` points to it.
- **Threshold 0.8**, picked with `tools/inspect_dups.py`: docs dropped at ≥0.6: 12,668; ≥0.7: 10,734; ≥0.8: 9,187; ≥0.9: 6,256. Below 0.7 the pairs are different news pages sharing a sidebar; 0.8–0.9 is mostly Wikipedia bot stubs.
- (a) PHINC 3275 vs 8024, 0.79: same tweet with an "RT @user :" prefix. **Duplicate, missed** at 0.8.
- (b) `wikipedia_hi:1076993` vs `1225863`, 0.83: two Odisha towns from one template. **Not a copy, dropping is fine**: almost no new language.
- (c) `sangraha_hi:c9d15e94…` vs `e1214bb4…`, 0.84: same COVID press note, new numbers. **Duplicate, correctly dropped.**

## 4. Filters: wrong drops (found with `tools/inspect_drops.py`, rules then fixed)
1. PHINC 11557, good Hinglish ending in mojibake "Â â€¦" → `garbled_encoding`. Now needs ≥0.3 markers per word.
2. `sangraha_hi:d533d7d5…`, a poem ending in "........" → `mostly_symbols`. Runs of one symbol now count once.
3. `wikipedia_hi:731372`, Olympic medal table → `repeated_lines`. Now measured in characters, not lines.
- Still dropped and accepted: 7 film songs with long choruses, a few short tweets with garbled emoji.

## 5. Contamination
- Eval: 200 docs (170 hi, 30 hi-Latn), lowest sha1(id) per language, max 10%. **Measures held-out perplexity on clean Hindi and Hinglish from the same sources.**
- Four checks against every training doc: exact text, comparison key, MinHash ≥0.8 (dedup index), and **cross-script**: Devanagari eval text → ITRANS → consonant skeleton ("नहीं करना" and "nahi karna" both → "nh krn"); a hi-Latn doc leaks if it shares ≥5 skeleton 3-grams covering ≥50% of its own.
- **0 eval items affected, 0 training docs removed.** 68 weaker candidates are in `results/contamination_candidates.jsonl`.
- Rejected: eval `sangraha_hi:753f8c55…` (car news) vs PHINC 15672 "ek se ek hai iss desh mein!". Shared only function words ("k s k h"), so the minimum went from 3 to 5.

## 6. Reproducibility
`./download.sh` fetches URLs pinned to a Hugging Face commit / Zenodo record and checks each sha256. `requirements.txt` pins versions (Python 3.13). Sorted input order, fixed seeds, gzip mtime=0 and sorted JSON keys make output byte-identical: verified on two full runs, and on a run killed after 7 minutes and restarted (output is written to `.tmp_run` and moved into place at the end).

## 7. Scale to 2 TB
Memory breaks first: the exact-dup hashes and the MinHash LSH index (~1 KB per doc, 1.2 GB for 250k docs) are in RAM, and one process at ~370 docs/s would take about a month. I would run the per-document stages as a parallel map over files, shard dedup by key hash and LSH band, keep the indexes in a disk-backed store, and decide "first seen" by a stable key (source, file, line) instead of arrival order.

## 8. Wrap-up
Not done, in priority order:
1. Strip tweet noise (RT @user, @mentions, t.co links, mojibake emoji) before dedup; fixes pair (a).
2. Require a context word for Aadhaar: 1 in 10 random 12-digit numbers pass Verhoeff, and at least 3 of the 4 redactions are false.
3. More Hinglish that is not only tweets.
4. A character n-gram model to separate Marathi, Nepali and Sanskrit from Hindi.
5. Parallel processing, and a lock against two runs on one output folder.

Effect on the model: all Hinglish is tweets, so it will produce @handles and hashtags in Hinglish; dropping template stubs cuts "… में स्थित एक गाँव है" boilerplate; it will output `<PHONE>`-style tags instead of numbers.

Calls on ambiguous points: eval items are `dropped` / `eval_holdout` in the ledger; kept rows have stage `null`; ids are `<source>:<own id>`, else `<file>:<line>`; blank lines are not documents; non-Hinglish Latin text is `en`; URLs are not PII.

Time spent: about 4 hours.
