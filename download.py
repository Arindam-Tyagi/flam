"""Download the raw data into raw/<source>/. The only step that needs internet.

URLs are pinned to a fixed version and every file's sha256 is checked.
Usage: python download.py [raw_dir]
"""

import hashlib
import os
import shutil
import sys
import time
import urllib.request

WIKI_COMMIT = "b04c8d1ceb2f5cd4588862100d08de323dccfbaa"
SANGRAHA_COMMIT = "8b813c3f62d37b2fa174d68c31e8b35ae2fe85e8"

SOURCES = [
    {
        "source": "wikipedia_hi",
        "url": "https://huggingface.co/datasets/wikimedia/wikipedia/resolve/"
               + WIKI_COMMIT + "/20231101.hi/train-00001-of-00002.parquet",
        "license": "CC BY-SA 3.0 / GFDL",
        "filename": "train-00001-of-00002.parquet",
        "sha256": "6ea66949ce2be6be06059370816f778d97f31b263f8b235d805a445dc0584d20",
    },
    {
        "source": "sangraha_hi",
        "url": "https://huggingface.co/datasets/ai4bharat/sangraha/resolve/"
               + SANGRAHA_COMMIT + "/verified/hin/data-31.parquet",
        "license": "CC BY 4.0",
        "filename": "data-31.parquet",
        "sha256": "7fe326bf20e43b0d087be8740e6d46e2456e9c31fd21d7b63588eea7c40609e8",
    },
    {
        "source": "phinc",
        "url": "https://zenodo.org/records/3605597/files/"
               "English-Hindi%20code-mixed%20parallel%20corpus.csv?download=1",
        "license": "CC BY 4.0",
        "filename": "English-Hindi code-mixed parallel corpus.csv",
        # Zenodo only lists an md5 (8d423e1a34abf6a936c79fe7aa0727d6), which matched
        "sha256": "325ba383cd6d73e0c3128885e2a79133e612ec03d18c8b55506d0b4b12ec68ed",
    },
]

RETRIES = 3


def sha256_of_file(path):
    with open(path, "rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def download_file(url, dest):
    # write to .part first so a killed download never looks finished
    part = dest + ".part"
    request = urllib.request.Request(url, headers={"User-Agent": "corpus-downloader/1.0"})
    for attempt in range(1, RETRIES + 1):
        try:
            with urllib.request.urlopen(request, timeout=60) as response:
                with open(part, "wb") as out:
                    shutil.copyfileobj(response, out, 1024 * 1024)
            os.replace(part, dest)
            return
        except OSError as e:
            print("  attempt", attempt, "failed:", e)
            if attempt == RETRIES:
                raise
            time.sleep(5 * attempt)


def fetch_source(src, raw_dir):
    folder = os.path.join(raw_dir, src["source"])
    os.makedirs(folder, exist_ok=True)
    dest = os.path.join(folder, src["filename"])
    if os.path.exists(dest) and sha256_of_file(dest) == src["sha256"]:
        print("[skip]", dest, "already present with the expected hash")
        return
    print("[get ]", src["url"])
    download_file(src["url"], dest)
    actual = sha256_of_file(dest)
    if actual != src["sha256"]:
        sys.exit("HASH MISMATCH for " + dest + "\n  expected " + src["sha256"] + "\n  got      " + actual)
    print("[ok  ]", dest, os.path.getsize(dest), "bytes, sha256 matches")


def main():
    raw_dir = "raw"
    if len(sys.argv) > 1:
        raw_dir = sys.argv[1]
    for src in SOURCES:
        fetch_source(src, raw_dir)


if __name__ == "__main__":
    main()
