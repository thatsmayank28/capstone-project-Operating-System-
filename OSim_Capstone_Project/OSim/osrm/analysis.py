"""Phase-3 analysis: common datasets, algorithm comparison, tables and charts."""
import os
import random

from . import scheduler, memory, storage
from . import reporting as rp
from .reporting import fmt

CPU_ALGOS = ["FCFS", "SJF", "SRTF", "RR", "Priority"]

DATASET_A = [  # sample mix
    {"pid": "P1", "arrival": 0, "burst": 5, "priority": 2},
    {"pid": "P2", "arrival": 1, "burst": 3, "priority": 1},
    {"pid": "P3", "arrival": 2, "burst": 8, "priority": 4},
    {"pid": "P4", "arrival": 3, "burst": 6, "priority": 3},
    {"pid": "P5", "arrival": 4, "burst": 2, "priority": 2},
]
DATASET_B = [  # convoy: one long job arrives first
    {"pid": "P1", "arrival": 0, "burst": 24, "priority": 3},
    {"pid": "P2", "arrival": 1, "burst": 3, "priority": 1},
    {"pid": "P3", "arrival": 2, "burst": 3, "priority": 2},
    {"pid": "P4", "arrival": 3, "burst": 4, "priority": 1},
    {"pid": "P5", "arrival": 4, "burst": 2, "priority": 2},
]
DATASET_C = [  # everything arrives at t = 0
    {"pid": "P1", "arrival": 0, "burst": 6, "priority": 3},
    {"pid": "P2", "arrival": 0, "burst": 8, "priority": 1},
    {"pid": "P3", "arrival": 0, "burst": 7, "priority": 4},
    {"pid": "P4", "arrival": 0, "burst": 3, "priority": 2},
    {"pid": "P5", "arrival": 0, "burst": 4, "priority": 5},
]

BELADY = [1, 2, 3, 4, 1, 2, 5, 1, 2, 3, 4, 5]
TEXTBOOK_STRING = [7, 0, 1, 2, 0, 3, 0, 4, 2, 3, 0, 3, 2, 1, 2, 0, 1, 7, 0, 1]


def random_workload(seed, n=8):
    rng = random.Random(seed)
    return [{"pid": f"P{i + 1}", "arrival": rng.randint(0, 20),
             "burst": rng.randint(1, 15), "priority": rng.randint(1, 5)} for i in range(n)]


def locality_string(seed=7, length=40):
    """Reference string with locality: mostly re-uses a small working set."""
    rng = random.Random(seed)
    out, ws = [], [1, 2, 3, 4]
    for _ in range(length):
        if rng.random() < 0.15:
            ws[rng.randrange(len(ws))] = rng.randint(1, 9)
        out.append(rng.choice(ws))
    return out


def disk_queues(cylinders=200):
    rng = random.Random(11)
    return {
        "Textbook (head 53)": ([98, 183, 37, 122, 14, 124, 65, 67], 53),
        "Random (head 100)": ([rng.randrange(cylinders) for _ in range(12)], 100),
        "Clustered (head 20)": ([10, 12, 15, 25, 30, 33, 150, 152, 155, 160], 20),
    }


def cpu_compare(procs, quantum):
    return scheduler.run_all(procs, quantum)


def cpu_dataset_table(quantum, n_random=30):
    """Return {dataset: {algo: {metric: value}}} for datasets A-D."""
    sets = {"A: mixed": [DATASET_A], "B: convoy": [DATASET_B], "C: all at t=0": [DATASET_C],
            f"D: {n_random} random (mean)": [random_workload(s) for s in range(n_random)]}
    table = {}
    for name, workloads in sets.items():
        acc = {a: {"waiting": 0, "turnaround": 0, "response": 0, "cs": 0, "util": 0}
               for a in CPU_ALGOS}
        for w in workloads:
            for key, res in zip(CPU_ALGOS, cpu_compare(w, quantum)):
                acc[key]["waiting"] += res["avg_waiting"]
                acc[key]["turnaround"] += res["avg_turnaround"]
                acc[key]["response"] += res["avg_response"]
                acc[key]["cs"] += res["context_switches"]
                acc[key]["util"] += res["cpu_utilization"]
        n = len(workloads)
        table[name] = {a: {k: v / n for k, v in m.items()} for a, m in acc.items()}
    return table


def run_analysis(outdir, quantum=4, log=None):
    """Run every comparison; write CSV tables, charts and a text report."""
    tdir, cdir = os.path.join(outdir, "tables"), os.path.join(outdir, "charts")
    lines, summary = [], {}

    # ---- CPU
    cpu = cpu_dataset_table(quantum)
    summary["cpu"] = cpu
    labels = list(cpu)
    for metric, fname, title in [("waiting", "cpu_avg_waiting", "Average waiting time"),
                                 ("turnaround", "cpu_avg_turnaround", "Average turnaround time"),
                                 ("response", "cpu_avg_response", "Average response time"),
                                 ("cs", "cpu_context_switches", "Context switches")]:
        rp.write_csv(os.path.join(tdir, fname + ".csv"), ["Dataset"] + CPU_ALGOS,
                     [[d] + [fmt(cpu[d][a][metric], 1) for a in CPU_ALGOS] for d in labels])
        rp.bar_chart(os.path.join(cdir, fname + ".png"), labels,
                     {a: [round(cpu[d][a][metric], 1) for d in labels] for a in CPU_ALGOS},
                     f"{title} by algorithm (RR quantum = {quantum})",
                     title + (" (time units)" if metric != "cs" else ""), "Dataset")
        rows = [[d] + [fmt(cpu[d][a][metric], 1) for a in CPU_ALGOS] for d in labels]
        lines.append(rp.table(["Dataset"] + CPU_ALGOS, rows, f"-- {title} --"))
        lines.append("")

    # ---- Paging
    strings = {"Textbook": TEXTBOOK_STRING, "Belady": BELADY, "Locality": locality_string()}
    frames_range = list(range(1, 8))
    paging = {}
    for sname, refs in strings.items():
        paging[sname] = {alg: [f(refs, n)["faults"] for n in frames_range]
                         for alg, f in (("FIFO", memory.fifo), ("LRU", memory.lru), ("OPT", memory.opt))}
    summary["paging"] = paging
    rows = []
    for sname, algs in paging.items():
        for alg, vals in algs.items():
            rows.append([sname, alg] + vals)
    rp.write_csv(os.path.join(tdir, "page_faults.csv"), ["String", "Algorithm"] + [f"{n} frames" for n in frames_range], rows)
    lines.append(rp.table(["String", "Algorithm"] + [f"{n}f" for n in frames_range], rows,
                          "-- Page faults vs number of frames --"))
    lines.append("")
    rp.line_chart(os.path.join(cdir, "page_faults_vs_frames.png"), frames_range, paging["Textbook"],
                  "Page faults vs frames (textbook reference string)", "Page faults", "Frames")
    rp.line_chart(os.path.join(cdir, "belady_anomaly.png"), frames_range, paging["Belady"],
                  "Belady's anomaly: 1,2,3,4,1,2,5,1,2,3,4,5", "Page faults", "Frames")

    # ---- Allocation
    parts, reqs = [100, 500, 200, 300, 600], [212, 417, 112, 426]
    tight_p, tight_r = [150, 200, 120, 400], [110, 190, 100, 380]
    alloc = {}
    rows = []
    for sname, (p, r) in {"Textbook": (parts, reqs), "Tight fit": (tight_p, tight_r)}.items():
        for res in (memory.first_fit(p, r), memory.best_fit(p, r), memory.worst_fit(p, r)):
            alloc[(sname, res["algorithm"])] = res
            rows.append([sname, res["algorithm"], res["placed"], res["unplaced"],
                         res["internal_fragmentation"], fmt(res["utilization"], 1) + "%"])
    summary["alloc"] = alloc
    hdr = ["Set", "Strategy", "Placed", "Unplaced", "Internal frag.", "Utilisation"]
    rp.write_csv(os.path.join(tdir, "allocation.csv"), hdr, rows)
    lines.append(rp.table(hdr, rows, "-- Partition allocation --"))
    lines.append("")

    # ---- Disk
    queues = disk_queues()
    disk = {}
    for qname, (q, head) in queues.items():
        disk[qname] = {n: f(q, head, 200)["movement"] for _, (n, f) in storage.DISK.items()}
    summary["disk"] = disk
    algs = [n for _, (n, _f) in storage.DISK.items()]
    rows = [[q] + [disk[q][a] for a in algs] for q in disk]
    rp.write_csv(os.path.join(tdir, "disk_head_movement.csv"), ["Queue"] + algs, rows)
    lines.append(rp.table(["Queue"] + algs, rows, "-- Total head movement (200 cylinders) --"))
    rp.bar_chart(os.path.join(cdir, "disk_head_movement.png"), list(disk),
                 {a: [disk[q][a] for q in disk] for a in algs},
                 "Total head movement by algorithm", "Cylinders moved", "Request queue")
    text = "\n".join(lines)
    if log:
        log.info("analysis complete: tables and charts written to %s", outdir)
    return summary, text
