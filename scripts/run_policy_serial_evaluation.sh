#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
: "${FINOPD_BASE_MODEL:?Set base path}"
: "${FINOPD_POLICY_DATA:?Set data directory}"
: "${FINOPD_TRAIN_OUTPUT:?Set trained output directory}"
"${FINOPD_PYTHON:-python3}" scripts/training/score_serial.py --base "$FINOPD_BASE_MODEL" --adapter "$FINOPD_TRAIN_OUTPUT/best" --data "$FINOPD_POLICY_DATA" --output "$FINOPD_TRAIN_OUTPUT/serial_evaluation" --mode "${FINOPD_EVAL_MODE:-adapter}"
