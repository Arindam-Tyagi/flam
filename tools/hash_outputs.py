"""Print the sha256 of every file in an output folder, to compare two runs.

Usage: python tools/hash_outputs.py <out_dir>
"""

import hashlib
import os
import sys

out_dir = sys.argv[1]
for root, dirs, files in os.walk(out_dir):
    dirs.sort()
    for name in sorted(files):
        path = os.path.join(root, name)
        with open(path, "rb") as f:
            digest = hashlib.file_digest(f, "sha256").hexdigest()
        rel_path = os.path.relpath(path, out_dir).replace(os.sep, "/")
        print(digest, rel_path)
