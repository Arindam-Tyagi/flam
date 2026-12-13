#!/usr/bin/env bash
# Downloads the raw sources into raw/. The only step that needs the internet.
set -euo pipefail
cd "$(dirname "$0")"
if python --version >/dev/null 2>&1; then PYTHON=python; else PYTHON=python3; fi
"$PYTHON" -u download.py raw
