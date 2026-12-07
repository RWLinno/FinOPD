#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
: "${FINOPD_BASE_MODEL:?Set local Qwen3.5-9B path}"
: "${FINOPD_POLICY_DATA:?Set private episode directory}"
: "${FINOPD_TRAIN_OUTPUT:?Set private output directory}"
"${FINOPD_PYTHON:-python3}" scripts/training/evaluate_policy.py --base "$FINOPD_BASE_MODEL" --adapter "$FINOPD_TRAIN_OUTPUT/best" --data "$FINOPD_POLICY_DATA" --output "$FINOPD_TRAIN_OUTPUT/evaluation"
