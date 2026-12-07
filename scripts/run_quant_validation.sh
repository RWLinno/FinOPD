#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
: "${FINOPD_VALIDATION_DATA:?Set private US daily panel CSV}"
args=(--data "$FINOPD_VALIDATION_DATA")
if [[ -n "${FINOPD_FACTOR_MANIFEST:-}" ]]; then args+=(--private-factors "$FINOPD_FACTOR_MANIFEST"); fi
"${FINOPD_PYTHON:-python3}" scripts/quant_validation.py "${args[@]}"
