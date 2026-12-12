#!/usr/bin/env bash
# Downloads the raw sources into raw/. The only step that needs the internet.
set -euo pipefail
cd "$(dirname "$0")"
python -u download.py raw   # -u: print progress lines immediately
