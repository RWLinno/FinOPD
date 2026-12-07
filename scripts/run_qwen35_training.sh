#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
: "${FINOPD_BASE_MODEL:?Set local Qwen3.5-9B path}"
: "${FINOPD_POLICY_DATA:?Set private episode directory}"
: "${FINOPD_TRAIN_OUTPUT:?Set private output directory}"
"${FINOPD_PYTHON:-python3}" scripts/training/train_policy.py --base "$FINOPD_BASE_MODEL" --data "$FINOPD_POLICY_DATA" --output "$FINOPD_TRAIN_OUTPUT" --steps "${FINOPD_TRAIN_STEPS:-64}"
