#!/usr/bin/env bash
# One-command pipeline: tests -> auto run -> log summary -> screenshots.
set -euo pipefail
cd "$(dirname "$0")"
mkdir -p logs outputs/traces
: > logs/activity.log
echo "[1/4] Running unit tests ..."
python3 -m unittest discover -s tests -v > outputs/traces/test_results.txt 2>&1 || { cat outputs/traces/test_results.txt; exit 1; }
tail -4 outputs/traces/test_results.txt
echo "[2/4] Running OSim in auto mode ..."
python3 osim.py --auto
echo "[3/4] Generating screenshots (real sessions, logged) ..."
python3 tools/make_screenshots.py
echo "[4/4] Summarising activity log (Bash) ..."
bash scripts/log_summary.sh | tee outputs/traces/log_summary.txt
echo "Done. See outputs/."
