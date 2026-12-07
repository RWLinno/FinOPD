#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
export FINOPD_ENABLE_YFINANCE=1
"${FINOPD_PYTHON:-python3}" scripts/daily_brief.py --mode "${FINOPD_DAILY_MODE:-offline}"
