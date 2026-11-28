#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
python scripts/preflight.py --output artifacts/preflight.json
python scripts/build_worlds.py --output-dir artifacts/legacy/fixture --seed 20261127 --train-groups 4 --dev-groups 2 --test-groups 2 --people-per-group 8
python scripts/smoke_check.py --worlds artifacts/legacy/fixture --output artifacts/smoke_report.json
python scripts/run_pipeline.py --phase all --resume --offline
python scripts/package_stage.py
