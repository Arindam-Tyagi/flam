"""Print the sha256 of every output file, to prove two runs are byte-identical.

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
            print(hashlib.sha256(f.read()).hexdigest(), os.path.relpath(path, out_dir).replace(os.sep, "/"))
