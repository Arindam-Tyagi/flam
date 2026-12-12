#!/usr/bin/env bash
# Usage: ./run.sh <raw_dir> <out_dir>   (works offline)
set -euo pipefail
python -m pipeline.main "$1" "$2"
