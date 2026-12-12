"""Download the raw sources into raw/<source_name>/, exactly as published.

This is the ONLY part of the project that uses the internet.
Every URL is pinned to a fixed version (a Hugging Face commit or a Zenodo
record) and every file has an expected sha256, so a download in 6 months
either gives the same bytes or fails loudly.

Usage: python download.py [raw_dir]      (default raw_dir: raw)
"""

import datetime
import hashlib
import os
import sys
import time
import urllib.request

WIKI_COMMIT = "b04c8d1ceb2f5cd4588862100d08de323dccfbaa"
SANGRAHA_COMMIT = "8b813c3f62d37b2fa174d68c31e8b35ae2fe85e8"

SOURCES = [
    {
        "source": "wikipedia_hi",
        "name": "Hindi Wikipedia (wikimedia/wikipedia, config 20231101.hi, file 2 of 2)",
        "url": "https://huggingface.co/datasets/wikimedia/wikipedia/resolve/"
               + WIKI_COMMIT + "/20231101.hi/train-00001-of-00002.parquet",
        "license": "CC BY-SA 3.0 / GFDL",
        "filename": "train-00001-of-00002.parquet",
        "sha256": "6ea66949ce2be6be06059370816f778d97f31b263f8b235d805a445dc0584d20",
    },
    {
        "source": "sangraha_hi",
        "name": "AI4Bharat Sangraha, verified Hindi (ai4bharat/sangraha, verified/hin, file data-31)",
        "url": "https://huggingface.co/datasets/ai4bharat/sangraha/resolve/"
               + SANGRAHA_COMMIT + "/verified/hin/data-31.parquet",
        "license": "CC BY 4.0",
        "filename": "data-31.parquet",
        "sha256": "7fe326bf20e43b0d087be8740e6d46e2456e9c31fd21d7b63588eea7c40609e8",
    },
    {
        "source": "phinc",
        "name": "PHINC: Parallel Hinglish Social Media Code-Mixed Corpus (Zenodo record 3605597)",
        "url": "https://zenodo.org/records/3605597/files/"
               "English-Hindi%20code-mixed%20parallel%20corpus.csv?download=1",
        "license": "CC BY 4.0",
        "filename": "English-Hindi code-mixed parallel corpus.csv",
        # Zenodo publishes only an md5 (8d423e1a34abf6a936c79fe7aa0727d6); this sha256 was
        # pinned from the first download after checking that md5 matched.
        "sha256": "325ba383cd6d73e0c3128885e2a79133e612ec03d18c8b55506d0b4b12ec68ed",
    },
]

CHUNK_SIZE = 1024 * 1024  # 1 MiB
RETRIES = 3


def sha256_of_file(path):
    """Hash a file in chunks so large files never sit in memory."""
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            chunk = f.read(CHUNK_SIZE)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def download_file(url, dest):
    """Stream url to dest. Write to dest.part first, rename only when complete,
    so a killed download never leaves a half file that looks finished."""
    part = dest + ".part"
    request = urllib.request.Request(url, headers={"User-Agent": "corpus-downloader/1.0"})
    for attempt in range(1, RETRIES + 1):
        try:
            with urllib.request.urlopen(request, timeout=60) as response, open(part, "wb") as out:
                while True:
                    chunk = response.read(CHUNK_SIZE)
                    if not chunk:
                        break
                    out.write(chunk)
            os.replace(part, dest)
            return
        except OSError as e:  # urllib errors are OSError subclasses
            print(f"  attempt {attempt} failed: {e}")
            if attempt == RETRIES:
                raise
            time.sleep(5 * attempt)


def fetch_source(src, raw_dir):
    """Download one source file if needed and check its hash. Returns its sha256."""
    folder = os.path.join(raw_dir, src["source"])
    os.makedirs(folder, exist_ok=True)
    dest = os.path.join(folder, src["filename"])

    if os.path.exists(dest) and src["sha256"] and sha256_of_file(dest) == src["sha256"]:
        print(f"[skip] {dest} already present with the expected hash")
        return src["sha256"]

    print(f"[get ] {src['url']}")
    download_file(src["url"], dest)
    actual = sha256_of_file(dest)
    if src["sha256"] and actual != src["sha256"]:
        sys.exit(f"HASH MISMATCH for {dest}\n  expected {src['sha256']}\n  got      {actual}")
    if not src["sha256"]:
        print(f"  WARNING: no expected hash pinned; got {actual}. Pin it in download.py.")
    return actual


def main():
    raw_dir = sys.argv[1] if len(sys.argv) > 1 else "raw"
    today = datetime.date.today().isoformat()
    rows = []
    for src in SOURCES:
        digest = fetch_source(src, raw_dir)
        size = os.path.getsize(os.path.join(raw_dir, src["source"], src["filename"]))
        rows.append((src, digest, size))

    # A markdown table to paste into SOURCES.md (doc counts are added from the pipeline run).
    print("\n| source | name | URL | license | download date | file | bytes | sha256 |")
    print("|---|---|---|---|---|---|---|---|")
    for src, digest, size in rows:
        print(f"| {src['source']} | {src['name']} | {src['url']} | {src['license']} | "
              f"{today} | {src['filename']} | {size} | {digest} |")


if __name__ == "__main__":
    main()
