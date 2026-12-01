#!/usr/bin/env bash
# Live host statistics for OSim (reads /proc and df). Output: key=value lines.
set -u
cpus=$(nproc 2>/dev/null || grep -c '^processor' /proc/cpuinfo)
read -r l1 l5 l15 _ < /proc/loadavg
mem_total=$(awk '/^MemTotal:/ {print int($2/1024)}' /proc/meminfo)
mem_avail=$(awk '/^MemAvailable:/ {print int($2/1024)}' /proc/meminfo)
mem_used=$((mem_total - mem_avail))
swap_total=$(awk '/^SwapTotal:/ {print int($2/1024)}' /proc/meminfo)
read -r disk_total disk_used disk_pct < <(df -Pm / | awk 'NR==2 {gsub("%","",$5); print $2, $3, $5}')
procs=$(ls -d /proc/[0-9]* 2>/dev/null | wc -l)
echo "cpu_cores=$cpus"
echo "load_1min=$l1"
echo "load_5min=$l5"
echo "load_15min=$l15"
echo "mem_total_mb=$mem_total"
echo "mem_used_mb=$mem_used"
echo "mem_used_pct=$((100 * mem_used / mem_total))"
echo "swap_total_mb=$swap_total"
echo "disk_total_mb=$disk_total"
echo "disk_used_mb=$disk_used"
echo "disk_used_pct=$disk_pct"
echo "running_processes=$procs"
