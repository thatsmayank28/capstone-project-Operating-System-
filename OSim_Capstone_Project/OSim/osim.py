#!/usr/bin/env python3
"""OSim - Integrated OS Resource-Management Simulator.

Interactive menu:   python3 osim.py [--data data/sample_input.json]
Non-interactive:    python3 osim.py --auto [--outdir outputs]
Exit codes: 0 success, 2 bad dataset / arguments.
"""
import argparse
import os
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)

from osrm import analysis, bash_bridge, deadlock, memory, scheduler, storage  # noqa: E402
from osrm import reporting as rp  # noqa: E402
from osrm.validators import (ValidationError, load_dataset, validate_banker,  # noqa: E402
                             validate_disk, validate_frames, validate_processes,
                             validate_quantum, validate_reference_string,
                             validate_request, validate_sizes, to_int)

LOG = None


class InputClosed(Exception):
    """stdin reached EOF (e.g. piped input ended)."""


# ------------------------------------------------------------------ input helpers
def ask(prompt):
    try:
        raw = input(prompt).strip()
    except EOFError:
        raise InputClosed()
    if not sys.stdin.isatty():      # echo piped input so transcripts read like a terminal
        print(raw)
    return raw


def ask_int(prompt, lo, hi):
    while True:
        raw = ask(prompt)
        try:
            val = to_int(raw, "choice")
            if not lo <= val <= hi:
                raise ValidationError(f"enter a number between {lo} and {hi}")
            return val
        except ValidationError as exc:
            print(f"  ! {exc}")
            LOG.warning("invalid input '%s': %s", raw, exc)


def ask_validated(prompt, validator):
    """Keep asking until validator(raw) succeeds."""
    while True:
        raw = ask(prompt)
        try:
            return validator(raw)
        except ValidationError as exc:
            print(f"  ! {exc}")
            LOG.warning("invalid input '%s': %s", raw, exc)


def ask_numbers(prompt):
    def conv(raw):
        return [to_int(x, "value") for x in raw.replace(",", " ").split()]
    return ask_validated(prompt, conv)


def source_choice(what):
    print(f"  Use {what} from [1] loaded dataset  [2] manual entry")
    return ask_int("  Choice: ", 1, 2)


def manual_processes():
    n = ask_int("  Number of processes (1-100): ", 1, 100)
    procs = []
    for i in range(n):
        while True:
            raw = ask(f"  P{i + 1}: pid arrival burst priority > ")
            parts = raw.split()
            try:
                if len(parts) != 4:
                    raise ValidationError("enter exactly: pid arrival burst priority")
                cand = {"pid": parts[0], "arrival": parts[1], "burst": parts[2], "priority": parts[3]}
                procs = validate_processes(procs + [cand])
                break
            except ValidationError as exc:
                print(f"  ! {exc}")
                LOG.warning("invalid process entry '%s': %s", raw, exc)
    return procs


# ------------------------------------------------------------------- menu actions
def act_cpu(data):
    procs = data["processes"] if source_choice("processes") == 1 else manual_processes()
    q = data["quantum"]
    print("  [1] FCFS [2] SJF [3] SRTF [4] Round Robin [5] Priority [6] Compare all")
    c = ask_int("  Algorithm: ", 1, 6)
    if c in (4, 6):
        q = ask_validated(f"  Time quantum (default {q}): ", lambda r: validate_quantum(r or q))
    results = scheduler.run_all(procs, q) if c == 6 else [scheduler.ALGORITHMS[str(c)][1](procs, q)]
    for r in results:
        print(rp.render_cpu(r))
        print()
    if c == 6:
        rows = [[r["algorithm"], rp.fmt(r["avg_waiting"]), rp.fmt(r["avg_turnaround"]),
                 rp.fmt(r["avg_response"]), r["context_switches"], rp.fmt(r["cpu_utilization"], 1) + "%"]
                for r in results]
        print(rp.table(["Algorithm", "Avg wait", "Avg TAT", "Avg resp", "Ctx sw", "CPU util"], rows,
                       "== Comparison =="))
    LOG.info("cpu scheduling run: %s on %d processes", ",".join(r["algorithm"] for r in results), len(procs))


def act_paging(data):
    m = data["memory"]
    if source_choice("reference string") == 1:
        refs, frames = m["reference_string"], m["frames"]
    else:
        refs = ask_validated("  Reference string (e.g. 7 0 1 2 0 3): ", validate_reference_string)
        frames = ask_validated("  Number of frames (1-64): ", validate_frames)
    print("  [1] FIFO [2] LRU [3] OPT [4] Compare all")
    c = ask_int("  Algorithm: ", 1, 4)
    algs = [memory.PAGING[k] for k in "123"] if c == 4 else [memory.PAGING[str(c)]]
    for name, fn in algs:
        print(rp.render_paging(fn(refs, frames)))
        print()
    LOG.info("page replacement run: %s, %d refs, %d frames", ",".join(a[0] for a in algs), len(refs), frames)


def act_alloc(data):
    m = data["memory"]
    if source_choice("partitions/processes") == 1:
        parts, reqs = m["partitions"], m["requests"]
    else:
        parts = ask_validated("  Partition sizes (space separated): ",
                              lambda r: validate_sizes(r.replace(",", " ").split(), "partition"))
        reqs = ask_validated("  Process sizes (space separated): ",
                             lambda r: validate_sizes(r.replace(",", " ").split(), "process size"))
    print("Partitions:", parts, " Processes:", reqs)
    for fn in (memory.first_fit, memory.best_fit, memory.worst_fit):
        print(rp.render_allocation(fn(parts, reqs), parts))
        print()
    LOG.info("partition allocation run: %d partitions, %d processes", len(parts), len(reqs))


def act_deadlock(data):
    d = data["deadlock"]
    print("  [1] Safety check  [2] Resource request  [3] Deadlock detection  [4] All dataset requests")
    c = ask_int("  Choice: ", 1, 4)
    if c == 1:
        print(rp.render_safety(deadlock.is_safe(d["available"], d["max"], d["allocation"])))
        LOG.info("banker safety check run")
    elif c == 2:
        n, m = len(d["max"]), len(d["available"])

        def conv(raw):
            parts = raw.split()
            if len(parts) != m + 1:
                raise ValidationError(f"enter: process_index followed by {m} request values")
            return validate_request(parts[0], parts[1:], n, m)
        pid, vec = ask_validated(f"  Request (process_index + {m} values) > ", conv)
        res = deadlock.request_resources(pid, vec, d["available"], d["max"], d["allocation"])
        print(rp.render_request(pid, vec, res))
        LOG.info("resource request P%d %s -> %s", pid, vec, "granted" if res["granted"] else "denied")
    elif c == 3:
        det = d.get("detection")
        if not det:
            print("  ! dataset has no detection section")
            LOG.warning("detection requested but dataset has none")
            return
        res = deadlock.detect(det["available"], det["allocation"], det["request"])
        print("== Deadlock detection ==")
        print("DEADLOCK among: " + ", ".join(f"P{i}" for i in res["processes"])
              if res["deadlocked"] else "No deadlock detected.")
        LOG.info("deadlock detection run: deadlocked=%s", res["deadlocked"])
    else:
        for r in d["requests"]:
            res = deadlock.request_resources(r["pid"], r["vector"], d["available"], d["max"], d["allocation"])
            print(rp.render_request(r["pid"], r["vector"], res))
        LOG.info("%d dataset requests evaluated", len(d["requests"]))


def act_disk(data):
    d = data["disk"]
    if source_choice("request queue") == 1:
        queue, head, cyl = d["queue"], d["head"], d["cylinders"]
    else:
        cyl = ask_validated("  Number of cylinders (2-100000): ", lambda r: to_int(r, "cylinders"))
        head = ask_validated("  Initial head position: ", lambda r: to_int(r, "head"))
        queue, head, cyl = ask_validated("  Request queue: ", lambda r: validate_disk(r, head, cyl))
    print("  [1] FCFS [2] SSTF [3] SCAN [4] C-SCAN [5] LOOK [6] C-LOOK [7] Compare all")
    c = ask_int("  Algorithm: ", 1, 7)
    algs = [storage.DISK[k] for k in "123456"] if c == 7 else [storage.DISK[str(c)]]
    results = []
    for name, fn in algs:
        r = fn(queue, head, cyl)
        results.append(r)
        print(rp.render_disk(r))
        print()
    if c == 7:
        print(rp.table(["Algorithm", "Total movement", "Avg seek"],
                       [[r["algorithm"], r["movement"], rp.fmt(r["avg_seek"])] for r in results],
                       "== Comparison =="))
    LOG.info("disk scheduling run: %d requests, head %d", len(queue), head)


def act_analysis(data, outdir):
    _, text = analysis.run_analysis(outdir, data["quantum"], LOG)
    print(text)
    print(f"Tables -> {os.path.join(outdir, 'tables')}   Charts -> {os.path.join(outdir, 'charts')}")


def act_sysinfo(data):
    info = bash_bridge.sysinfo()
    rows = [[k, v] for k, v in info.items()]
    print(rp.table(["Metric (from sysinfo.sh)", "Value"], rows, "== Live host statistics =="))
    LOG.info("sysinfo.sh executed (%d metrics)", len(info))


def act_logsummary(data):
    print("== Activity-log summary (log_summary.sh) ==")
    print(bash_bridge.log_summary(rp.default_log_path()))
    LOG.info("log_summary.sh executed")


def act_show(data):
    print(f"Dataset: {data['_path']}")
    print(rp.table(["PID", "Arrival", "Burst", "Priority"],
                   [[p["pid"], p["arrival"], p["burst"], p["priority"]] for p in data["processes"]]))
    print("Quantum:", data["quantum"], "| Frames:", data["memory"]["frames"],
          "| Disk head:", data["disk"]["head"], "| Cylinders:", data["disk"]["cylinders"])


MENU = """
==================== OSim - OS Resource Manager ====================
 1. CPU scheduling        (FCFS / SJF / SRTF / RR / Priority)
 2. Page replacement      (FIFO / LRU / OPT)
 3. Partition allocation  (first / best / worst fit)
 4. Deadlock handling     (Banker's safety, request, detection)
 5. Disk scheduling       (FCFS / SSTF / SCAN / C-SCAN / LOOK / C-LOOK)
 6. Performance analysis  (tables + charts)
 7. System info           (Bash: sysinfo.sh)
 8. Activity-log summary  (Bash: log_summary.sh)
 9. Show loaded dataset
 0. Exit
====================================================================="""


def menu_loop(data, outdir):
    actions = {1: act_cpu, 2: act_paging, 3: act_alloc, 4: act_deadlock, 5: act_disk,
               7: act_sysinfo, 8: act_logsummary, 9: act_show}
    LOG.info("interactive session started")
    while True:
        print(MENU)
        try:
            choice = ask_int("Select option: ", 0, 9)
            if choice == 0:
                break
            if choice == 6:
                act_analysis(data, outdir)
            else:
                actions[choice](data)
        except InputClosed:
            print("\nInput closed - exiting.")
            LOG.warning("stdin closed; session ended")
            return 0
        except KeyboardInterrupt:
            print("\nInterrupted - exiting.")
            LOG.warning("keyboard interrupt")
            return 0
        except (ValidationError, bash_bridge.BashError) as exc:
            print(f"  ! {exc}")
            LOG.error("%s: %s", type(exc).__name__, exc)
        except Exception as exc:                      # last-resort guard: keep menu alive
            print(f"  ! unexpected error: {exc}")
            LOG.error("unexpected %s: %s", type(exc).__name__, exc)
    LOG.info("interactive session ended normally")
    print("Goodbye.")
    return 0


# --------------------------------------------------------------------- auto mode
def auto_run(data, outdir):
    tdir = os.path.join(outdir, "traces")
    LOG.info("auto run started")
    procs, q = data["processes"], data["quantum"]

    cpu = [rp.render_cpu(r) for r in scheduler.run_all(procs, q)]
    rp.write_text(os.path.join(tdir, "cpu_trace.txt"), "\n\n".join(cpu))
    rp.write_csv(os.path.join(outdir, "tables", "cpu_sample_results.csv"),
                 ["Algorithm", "AvgWaiting", "AvgTurnaround", "AvgResponse", "ContextSwitches", "CPUUtil%"],
                 [[r["algorithm"], rp.fmt(r["avg_waiting"]), rp.fmt(r["avg_turnaround"]),
                   rp.fmt(r["avg_response"]), r["context_switches"], rp.fmt(r["cpu_utilization"], 1)]
                  for r in scheduler.run_all(procs, q)])

    m = data["memory"]
    pg = [rp.render_paging(f(m["reference_string"], m["frames"])) for _, f in memory.PAGING.values()]
    rp.write_text(os.path.join(tdir, "paging_trace.txt"), "\n\n".join(pg))
    al = [rp.render_allocation(f(m["partitions"], m["requests"]), m["partitions"])
          for f in (memory.first_fit, memory.best_fit, memory.worst_fit)]
    rp.write_text(os.path.join(tdir, "allocation_trace.txt"), "\n\n".join(al))

    d = data["deadlock"]
    dl = [rp.render_safety(deadlock.is_safe(d["available"], d["max"], d["allocation"])), ""]
    for r in d["requests"]:
        dl.append(rp.render_request(r["pid"], r["vector"], deadlock.request_resources(
            r["pid"], r["vector"], d["available"], d["max"], d["allocation"])))
    if d.get("detection"):
        det = deadlock.detect(d["detection"]["available"], d["detection"]["allocation"], d["detection"]["request"])
        dl += ["", "== Deadlock detection ==", "DEADLOCK among: " + ", ".join(f"P{i}" for i in det["processes"])
               if det["deadlocked"] else "No deadlock detected."]
    rp.write_text(os.path.join(tdir, "deadlock_trace.txt"), "\n".join(dl))

    k = data["disk"]
    dk = [rp.render_disk(f(k["queue"], k["head"], k["cylinders"])) for _, f in storage.DISK.values()]
    rp.write_text(os.path.join(tdir, "disk_trace.txt"), "\n\n".join(dk))

    summary, text = analysis.run_analysis(outdir, q, LOG)
    rp.write_text(os.path.join(tdir, "analysis_tables.txt"), text)
    try:
        info = bash_bridge.sysinfo()
        rp.write_text(os.path.join(tdir, "sysinfo.txt"),
                      rp.table(["Metric", "Value"], [[a, b] for a, b in info.items()]))
    except bash_bridge.BashError as exc:
        LOG.error("sysinfo failed: %s", exc)
        print(f"warning: Bash integration unavailable: {exc}")
    print("OSim auto run complete.")
    print(f"  traces : {tdir}")
    print(f"  tables : {os.path.join(outdir, 'tables')}")
    print(f"  charts : {os.path.join(outdir, 'charts')}")
    LOG.info("auto run finished")
    return 0


def main(argv=None):
    global LOG
    ap = argparse.ArgumentParser(description="OSim - integrated OS resource-management simulator")
    ap.add_argument("--data", default=os.path.join(ROOT, "data", "sample_input.json"))
    ap.add_argument("--outdir", default=os.path.join(ROOT, "outputs"))
    ap.add_argument("--auto", action="store_true", help="run every module non-interactively")
    args = ap.parse_args(argv)
    LOG = rp.get_logger()
    try:
        data = load_dataset(args.data)
    except ValidationError as exc:
        print(f"error: {exc}", file=sys.stderr)
        LOG.error("dataset rejected (%s): %s", args.data, exc)
        return 2
    data["_path"] = args.data
    LOG.info("dataset loaded: %s", args.data)
    return auto_run(data, args.outdir) if args.auto else menu_loop(data, args.outdir)


if __name__ == "__main__":
    sys.exit(main())
