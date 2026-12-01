[README.md](https://github.com/user-attachments/files/35655425/README.md)
# OSim - Integrated OS Resource-Management Simulator

Capstone project for the Operating Systems course. OSim is **one integrated Python
application** that simulates CPU scheduling, memory management, deadlock handling and
disk scheduling from a single menu and a single JSON dataset. Bash scripts supply live
host statistics and log summaries. All modules share one validation layer, one result
format, one logger and one reporting layer.

## Requirements
* Python 3.9+ with `matplotlib` and `Pillow` (Pillow is only needed for screenshots)
* Bash, `awk`, `grep`, `df` (Linux / macOS / WSL)

## Project layout
```
osim.py                  entry point (menu + --auto mode)
osrm/validators.py       every input rule
osrm/scheduler.py        FCFS, SJF, SRTF, Round Robin, Priority
osrm/memory.py           FIFO/LRU/OPT paging; first/best/worst-fit allocation
osrm/deadlock.py         Banker's safety, resource request, detection
osrm/storage.py          FCFS, SSTF, SCAN, C-SCAN, LOOK, C-LOOK
osrm/analysis.py         datasets, comparisons, CSV tables, charts
osrm/reporting.py        text tables, Gantt, CSV, charts, activity logger
osrm/bash_bridge.py      Python -> Bash (subprocess, timeout, BashError)
scripts/sysinfo.sh       live CPU / memory / disk statistics (/proc, df)
scripts/log_summary.sh   activity-log summary (grep / awk)
run_all.sh               tests -> auto run -> log summary -> screenshots
data/sample_input.json   sample input for every module
tests/test_osrm.py       automated tests
outputs/                 traces/, tables/, charts/, screenshots/
logs/activity.log        every action, warning and error
```

## Execution steps
```bash
pip install matplotlib pillow
bash run_all.sh                      # reproduces every output file
python3 osim.py                      # interactive menu
python3 osim.py --auto               # run all modules, write traces/tables/charts
python3 osim.py --data my.json       # use another dataset
python3 -m unittest discover -s tests -v
```
Exit codes: `0` success, `2` bad dataset.

## Menu
1 CPU scheduling - 2 Page replacement - 3 Partition allocation - 4 Deadlock (Banker's) -
5 Disk scheduling - 6 Performance analysis - 7 System info (Bash) - 8 Log summary (Bash) -
9 Show dataset - 0 Exit. Options 1, 2, 3 and 5 accept either the loaded dataset or manual entry.

## Sample input (`data/sample_input.json`)
Processes with arrival/burst/priority, quantum, a page reference string, memory
partitions and process sizes, a Banker's state with resource requests and a detection
scenario, and a disk queue with head position and cylinder count.

## Assumptions
Integer time units; zero context-switch cost; lower priority number = higher priority;
fixed memory partitions; SCAN/C-SCAN go to the disk edge; C-SCAN/C-LOOK count the return
jump; results are simulations, not measurements of a live kernel.

## Evidence
`outputs/traces/` (text traces and test results), `outputs/tables/` (CSV),
`outputs/charts/` (PNG), `outputs/screenshots/` (terminal captures), `logs/activity.log`.
