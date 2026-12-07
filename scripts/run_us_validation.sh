#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
"${FINOPD_PYTHON:-python3}" scripts/evaluate_us.py --data "${FINOPD_DATA:?set local data CSV}" --output outputs/us_chronological.json
