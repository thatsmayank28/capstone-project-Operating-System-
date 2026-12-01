#!/usr/bin/env bash
# Summarise the OSim activity log with grep/awk. Usage: log_summary.sh [logfile]
log="${1:-$(dirname "$0")/../logs/activity.log}"
if [ ! -s "$log" ]; then
  echo "error: log file '$log' is missing or empty" >&2
  exit 1
fi
echo "total_entries=$(wc -l < "$log")"
for lvl in INFO WARNING ERROR; do
  echo "${lvl}_count=$(grep -c "| $lvl |" "$log")"
done
echo "--- entries per module ---"
awk -F' [|] ' 'NF>=4 {c[$3]++} END {for (m in c) printf "module_%s=%d\n", m, c[m]}' "$log" | sort
echo "--- last 3 errors/warnings ---"
grep -E '[|] (WARNING|ERROR) [|]' "$log" | tail -3 || true
