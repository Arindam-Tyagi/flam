# DECISIONS

All numbers come from one run of `./run.sh raw out` (`out/manifest.json`, copied to `results/manifest.json`).

## 1. Sources
| source | license | raw docs (file size) | clean docs | clean text |
|---|---|---|---|---|
| Hindi Wikipedia (`wikimedia/wikipedia` 20231101.hi, file 2/2) | CC BY-SA 3.0 / GFDL | 81,546 (103 MB parquet) | 74,524 (74,508 hi, 16 hi-Latn) | 246 MiB |
| AI4Bharat Sangraha, verified Hindi (`data-31.parquet`) | CC BY 4.0 | 160,929 (344 MB parquet) | 157,288 (157,258 hi, 30 hi-Latn) | 828 MiB |
| PHINC Hinglish tweets (Zenodo 3605597) | CC BY 4.0 | 13,738 (2.1 MB CSV) | 11,325 (11,322 hi-Latn, 3 hi) | 1 MiB |
- **Hinglish sources I tried:**
  - L3Cube HingCorpus was **rejected**: its license is CC BY-NC-SA, which is non-commercial, and it is only shared as an unversioned Google Drive link.
  - CMU Hinglish DoG was **rejected**: its license is unclear and its text is translated.
  - Sangraha `hin_Latn` was **not used**: it is machine-transliterated, so it is synthetic.
  - URLs, hashes and dates are in `SOURCES.md`.

## 2. Funnel (in → out per stage)
| stage | hi | hi-Latn | dropped (reason: count) |
|---|---|---|---|
| read | 256,213 records (language unknown yet) | | empty_text: 1 |
| lang | 240,497 kept | 11,467 kept | en: 3,597; other: 651 |
| filter | 240,497 → 240,382 | 11,467 → 11,428 | too_short 85, markup 24, garbled_encoding 21, url_heavy 16, repeated_lines 8 |
| dedup | 240,382 → 231,939 | 11,428 → 11,398 | exact 4,325, near 4,148 |
| PII (no drops) | | | redacted: PHONE 987, EMAIL 119, AADHAAR 4, PAN 2 |
| eval holdout | 231,939 → 231,769 | 11,398 → 11,368 | 200 held out |
| contamination | 231,769 → 231,769 | 11,368 → 11,368 | 0 |
| **clean** | **231,769** | **11,368** | 243,137 docs in total; the ledger has 256,213 rows, one per input |

## 3. Near-duplicates
- **Method:** MinHash (datasketch, 128 permutations, seed 1) on word 5-grams of the comparison key, with an LSH index. The comparison key is lowercased, has punctuation and the danda removed, uses ASCII digits and drops ZWJ/ZWNJ. Exact duplicates are caught first with a sha1 of the same key. The first doc seen is kept, and `dup_of` points to it.
- **Threshold: 0.8.** I chose it after running `tools/inspect_dups.py` on all the data.
  - The tool counts these docs at each level: ≥0.6: 12,668; ≥0.7: 10,734; ≥0.8: 9,187; ≥0.9: 6,256. Exact copies are 4,413.
  - The tool counts higher than the pipeline because it also compares against docs that were already dropped.
  - **Below 0.7, the pairs are different Sangraha news pages that share a sidebar.** That is too aggressive.
  - **From 0.8 to 0.9, the pairs are mostly Wikipedia bot stubs** built from one sentence template.
- **Three pairs near the threshold, with my call on each:**
  - **(a) PHINC 3275 vs 8024, similarity 0.79.** The same tweet, once as "RT @SrkianAjh : …". **It is a duplicate, and 0.8 misses it.** The `RT @user` prefix and the @mentions lower the similarity of short texts. Fix: strip them before shingling.
  - **(b) `wikipedia_hi:1076993` vs `1225863`, similarity 0.83.** Two different Odisha towns from the same template ("X भारत के ओड़िशा राज्य के गंजाम ज़िले में स्थित एक नगर है"). **This is not a true copy, but dropping it is acceptable.** It adds a fact and almost no new language, and keeping thousands of these teaches the model the template.
  - **(c) `sangraha_hi:c9d15e94…` vs `e1214bb4…`, similarity 0.84.** The same COVID-vaccine press note with updated numbers. **It is a duplicate and is correctly dropped.**

## 4. Filters: docs removed that should not have been
I found these with `tools/inspect_drops.py`. The first version of the rules dropped 997 docs, and the rules were then changed:
1. **PHINC 11557**, "Matlab yahan kuch dhang ka bolo toh public ko hajmola khana padta hai…": good Hinglish that ends in a mojibake `Â â€¦`.
   - It was dropped as `garbled_encoding`.
   - The rule now needs at least 0.3 mojibake markers per word, which saved 155 tweets.
2. **`sangraha_hi:d533d7d5…`**, a poem ("जिन्दगी अपनों से खुद सिमटती गयी ................"): dropped as `mostly_symbols` because of the dots.
   - Runs like "......" now count as one character.
3. **`wikipedia_hi:731372`**, the 2016 Olympic medal table: dropped as `repeated_lines` because the cells "0" and "1" repeat.
   - The rule now measures the share of *characters* in repeated lines, which saved 22 tables and songs.
   - Also, `url_heavy` used to drop 662 tweets that quote one link. It now asks for fewer than 5 words per link.

**Language step:** Devanagari vowel signs were not counted as letters, so about 1,300 Hindi news pages with English sidebars were dropped as `en`. Fixed.

**Still wrongly dropped (accepted for now):**
- 7 film songs with long choruses (`repeated_lines`, e.g. "कजरा मोहब्बत वाला").
- Short tweets with garbled emoji (PHINC 403) or a 3-word caption plus a link (PHINC 1658).

## 5. Eval set and contamination
- **Eval set:** `eval.jsonl` has 200 docs: 170 hi (120 Sangraha, 50 Wikipedia) and 30 hi-Latn (PHINC).
  - It takes the kept docs with the lowest sha1(id), capped at 10% of each language.
  - **What it measures:** held-out perplexity on clean Hindi and Hinglish text from the same sources, reported per language.
- **Methods:** every training doc is checked against every eval item in four ways:
  1. exact text
  2. comparison key (the normalized form)
  3. MinHash ≥ 0.8, reusing the dedup index
  4. **cross-script:** each Devanagari eval item is transliterated (indic-transliteration, ITRANS) and reduced to a consonant skeleton: no vowels, no nasal marks, w→v, repeated letters collapsed. So "नहीं करना है" and "nahi karna hai" both become "nh krn h". Then the hi-Latn training docs that share at least 5 skeleton word-3-grams, covering at least 50% of their 3-grams, are found.
- **Result: 0 eval items affected, 0 training docs removed.**
  - Methods 1–3 are expected to find nothing here. Dedup already ran on the same pool before the eval set was picked, so they protect against new data.
  - 68 candidates below the cut-off are listed in `results/contamination_candidates.jsonl`.
- **Rejected candidate:** eval `sangraha_hi:753f8c55…` (Tata Nano vs Bajaj Qute news) against training PHINC 15672, "ek se ek hai iss desh mein!".
  - They share 3 of the tweet's 5 skeleton 3-grams, but only on function words ("k s k h" = "ek se ek hai").
  - The content is unrelated, so this is not a leak.
  - My first cut-off of 3 shared 3-grams would have removed it, so I raised the minimum to 5.

## 6. Reproducibility in 6 months
- **`./download.sh`:** URLs are pinned to a Hugging Face commit or Zenodo record, and each file's sha256 is checked. It fails loudly if the bytes changed.
- **`requirements.txt`:** versions are pinned, including numpy and scipy, which MinHash depends on. Python was 3.13.6.
- **Fixed choices:** files are read in sorted order, the MinHash seed and permutation count are fixed, the eval set is the lowest sha1(id), and the sample uses seed 0.
- **Outputs:** no timestamps (gzip mtime=0), sorted JSON keys, and every config value plus input hash is in `manifest.json`.
- **Verified:** two full runs gave byte-identical outputs (all 8 files). So did a run hard-killed after 7 minutes and then restarted: everything is written to `out/.tmp_run` and moved into place at the end.
- **Cost:** one run takes about 11.5 min single-threaded, with about 1.2 GB peak memory.

## 7. Scale to 2 TB
**Memory breaks first.** The exact-dup hash set and the MinHash LSH index, together with the stored MinHash values (about 1 KB per doc), live in RAM: about 1.2 GB for 250k docs, so billions of docs will not fit. Single-process speed also breaks: about 370 docs/s means roughly a month for 2 TB (about a billion docs).

**The fix:**
- Make the per-document stages a parallel map over files (Spark or Ray, or just many processes).
- Shard dedup by hash: exact duplicates by key-hash prefix, near duplicates by LSH band value.
- Keep the indexes on disk or in a distributed store, and choose "first seen" by a stable order key (source, file, line) instead of arrival order.
- Keep the two-pass design, writing intermediate files per shard.

## 8. Wrap-up
**Not done yet, in priority order:**
1. Clean tweet artifacts before dedup and filtering: `RT @user :`, @mentions, t.co links and mojibake emoji (repair cp1252→utf-8). This would also fix pair (a) and the remaining dropped tweets.
2. Require a context word (आधार/aadhaar/UID) for Aadhaar. 1 in 10 random 12-digit numbers pass Verhoeff, so at least 3 of the 4 redactions are false: "3000 3000 9500", a census count, and a URL id.
3. More, and less Twitter-only, Hinglish. PHINC gives just 11k short tweets.
4. A small character n-gram classifier to separate Marathi, Nepali and Sanskrit from Hindi better than the 8% function-word rule.
5. Parallel processing and a lock file against two runs writing into the same output folder.

**Effect on the model:**
- Hinglish comes only from tweets, so the model will produce @handles and hashtags in Hinglish.
- Dropping template stubs reduces "X … में स्थित एक गाँव है" boilerplate in generations.
- Redaction teaches `<PHONE>` and similar tags in place of numbers.

**Ambiguous parts of the brief, and my call on each:**
- Eval items are in the ledger as `dropped`, stage `eval_holdout`, because they are not in train.
- Kept docs have stage `null`.
- Ids are `<source>:<own id>`, or `<file>:<line>` when the record has no id of its own or its id repeats.
- Blank lines are not documents.
- Any Latin text that is not Hinglish is labelled `en`.
- URLs and @mentions are kept, because they are not PII in the brief.
- The extra file `contamination_candidates.jsonl` is there for review.

**Time spent:** about 4 hours.
