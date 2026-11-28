#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
python scripts/run_pipeline.py --phase all --resume --offline
python scripts/run_pipeline.py --phase verify --resume --offline
