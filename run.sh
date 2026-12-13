#!/usr/bin/env bash
# Usage: ./run.sh <raw_dir> <out_dir>   (works offline)
set -euo pipefail
export PYTHONPATH="$(cd "$(dirname "$0")" && pwd)"
if python --version >/dev/null 2>&1; then PYTHON=python; else PYTHON=python3; fi
"$PYTHON" -m pipeline.main "$1" "$2"
