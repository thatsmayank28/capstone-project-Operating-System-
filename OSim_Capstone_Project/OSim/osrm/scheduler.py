"""CPU scheduling: FCFS, SJF, SRTF, Round Robin, Priority.

Every function takes a validated process list and returns the same result
dictionary so the menu, CSV tables, traces and charts share one format.
"""
from collections import deque

IDLE = "idle"


def _merge(gantt):
    merged = []
    for pid, s, e in gantt:
        if merged and merged[-1][0] == pid and merged[-1][2] == s:
            merged[-1] = (pid, merged[-1][1], e)
        else:
            merged.append((pid, s, e))
    return merged


def _finish(name, procs, gantt, first_start, completion):
    gantt = _merge(gantt)
    rows = {}
    for p in procs:
        pid = p["pid"]
        tat = completion[pid] - p["arrival"]
        rows[pid] = {
            "arrival": p["arrival"], "burst": p["burst"], "priority": p["priority"],
            "completion": completion[pid], "turnaround": tat,
            "waiting": tat - p["burst"], "response": first_start[pid] - p["arrival"],
        }
    n = len(procs)
    busy = [g for g in gantt if g[0] != IDLE]
    end = gantt[-1][2] if gantt else 0
    total_burst = sum(p["burst"] for p in procs)
    return {
        "algorithm": name, "gantt": gantt, "processes": rows,
        "avg_waiting": sum(r["waiting"] for r in rows.values()) / n,
        "avg_turnaround": sum(r["turnaround"] for r in rows.values()) / n,
        "avg_response": sum(r["response"] for r in rows.values()) / n,
        "context_switches": max(0, len(busy) - 1),
        "cpu_utilization": 100.0 * total_burst / end if end else 0.0,
        "throughput": n / end if end else 0.0, "makespan": end,
    }


def _non_preemptive(name, procs, key):
    pending = sorted(procs, key=lambda p: (p["arrival"], p["pid"]))
    t, gantt, first, comp = 0, [], {}, {}
    while pending:
        ready = [p for p in pending if p["arrival"] <= t]
        if not ready:
            nxt = min(p["arrival"] for p in pending)
            gantt.append((IDLE, t, nxt))
            t = nxt
            continue
        p = min(ready, key=key)
        pending.remove(p)
        first[p["pid"]] = t
        gantt.append((p["pid"], t, t + p["burst"]))
        t += p["burst"]
        comp[p["pid"]] = t
    return _finish(name, procs, gantt, first, comp)


def fcfs(procs):
    return _non_preemptive("FCFS", procs, lambda p: (p["arrival"], p["pid"]))


def sjf(procs):
    return _non_preemptive("SJF", procs, lambda p: (p["burst"], p["arrival"], p["pid"]))


def priority(procs):
    """Non-preemptive priority; lower number = higher priority."""
    return _non_preemptive("Priority", procs,
                           lambda p: (p["priority"], p["arrival"], p["pid"]))


def srtf(procs):
    """Preemptive SJF, decided every time unit."""
    rem = {p["pid"]: p["burst"] for p in procs}
    by_pid = {p["pid"]: p for p in procs}
    t, gantt, first, comp = 0, [], {}, {}
    while rem:
        ready = [pid for pid in rem if by_pid[pid]["arrival"] <= t]
        if not ready:
            nxt = min(by_pid[pid]["arrival"] for pid in rem)
            gantt.append((IDLE, t, nxt))
            t = nxt
            continue
        pid = min(ready, key=lambda x: (rem[x], by_pid[x]["arrival"], x))
        first.setdefault(pid, t)
        gantt.append((pid, t, t + 1))
        t += 1
        rem[pid] -= 1
        if rem[pid] == 0:
            del rem[pid]
            comp[pid] = t
    return _finish("SRTF", procs, gantt, first, comp)


def round_robin(procs, quantum):
    order = sorted(procs, key=lambda p: (p["arrival"], p["pid"]))
    rem = {p["pid"]: p["burst"] for p in procs}
    t, i, queue, gantt, first, comp = 0, 0, deque(), [], {}, {}
    n = len(order)

    def admit(now):
        nonlocal i
        while i < n and order[i]["arrival"] <= now:
            queue.append(order[i]["pid"])
            i += 1

    admit(t)
    while queue or i < n:
        if not queue:
            nxt = order[i]["arrival"]
            gantt.append((IDLE, t, nxt))
            t = nxt
            admit(t)
            continue
        pid = queue.popleft()
        first.setdefault(pid, t)
        run = min(quantum, rem[pid])
        gantt.append((pid, t, t + run))
        t += run
        rem[pid] -= run
        admit(t)                 # arrivals join before the pre-empted process
        if rem[pid] > 0:
            queue.append(pid)
        else:
            comp[pid] = t
    return _finish(f"RR(q={quantum})", procs, gantt, first, comp)


def run_all(procs, quantum):
    return [fcfs(procs), sjf(procs), srtf(procs), round_robin(procs, quantum), priority(procs)]


ALGORITHMS = {
    "1": ("FCFS", lambda p, q: fcfs(p)),
    "2": ("SJF", lambda p, q: sjf(p)),
    "3": ("SRTF", lambda p, q: srtf(p)),
    "4": ("Round Robin", lambda p, q: round_robin(p, q)),
    "5": ("Priority", lambda p, q: priority(p)),
}
