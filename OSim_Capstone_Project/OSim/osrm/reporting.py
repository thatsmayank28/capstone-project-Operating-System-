"""Reporting layer: text tables, Gantt charts, CSV export, matplotlib charts, logging."""
import csv
import logging
import os

LOG_FORMAT = "%(asctime)s | %(levelname)s | %(module)s | %(message)s"
_logger = None


def default_log_path():
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return os.environ.get("OSIM_LOG", os.path.join(root, "logs", "activity.log"))


def get_logger(path=None):
    """Return the single shared activity logger (file handler created once)."""
    global _logger
    if _logger is not None and path is None:
        return _logger
    path = path or default_log_path()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    logger = logging.getLogger("osim")
    logger.setLevel(logging.DEBUG)
    for h in list(logger.handlers):
        logger.removeHandler(h)
    handler = logging.FileHandler(path, encoding="utf-8")
    handler.setFormatter(logging.Formatter(LOG_FORMAT))
    logger.addHandler(handler)
    logger.propagate = False
    _logger = logger
    return logger


# --------------------------------------------------------------------- tables
def table(headers, rows, title=None):
    rows = [[str(c) for c in r] for r in rows]
    widths = [max(len(str(h)), *(len(r[i]) for r in rows)) if rows else len(str(h))
              for i, h in enumerate(headers)]
    line = "+" + "+".join("-" * (w + 2) for w in widths) + "+"
    fmt = "| " + " | ".join("{:<%d}" % w for w in widths) + " |"
    out = []
    if title:
        out.append(title)
    out += [line, fmt.format(*headers), line]
    out += [fmt.format(*r) for r in rows]
    out.append(line)
    return "\n".join(out)


def fmt(x, nd=2):
    return f"{x:.{nd}f}"


def render_gantt(gantt):
    bar, axis = "|", " "
    for pid, s, e in gantt:
        w = max(len(pid) + 2, e - s)
        bar += pid.center(w) + "|"
        axis += str(s).ljust(w + 1)
    axis += str(gantt[-1][2])
    return bar + "\n" + axis


def render_cpu(res):
    rows = [[pid, r["arrival"], r["burst"], r["priority"], r["completion"],
             r["turnaround"], r["waiting"], r["response"]]
            for pid, r in res["processes"].items()]
    out = [table(["PID", "Arrival", "Burst", "Prio", "Completion", "Turnaround",
                  "Waiting", "Response"], rows, f"== CPU scheduling: {res['algorithm']} ==")]
    out.append("Gantt chart:\n" + render_gantt(res["gantt"]))
    out.append(f"Avg waiting={fmt(res['avg_waiting'])}  Avg turnaround={fmt(res['avg_turnaround'])}  "
               f"Avg response={fmt(res['avg_response'])}  Context switches={res['context_switches']}  "
               f"CPU util={fmt(res['cpu_utilization'], 1)}%  Throughput={fmt(res['throughput'], 3)}/unit")
    return "\n".join(out)


def render_paging(res):
    rows = []
    for t in res["trace"]:
        rows.append([t["step"], t["ref"], " ".join(str(f) for f in t["frames"]),
                     "FAULT" if t["fault"] else "hit",
                     "-" if t["evicted"] is None else t["evicted"]])
    out = [table(["Step", "Ref", "Frames", "Result", "Evicted"], rows,
                 f"== Page replacement: {res['algorithm']} ({res['frames']} frames) ==")]
    out.append(f"Faults={res['faults']}  Hits={res['hits']}  Hit ratio={fmt(res['hit_ratio'] * 100, 1)}%  "
               f"Fault rate={fmt(res['fault_rate'] * 100, 1)}%")
    return "\n".join(out)


def render_allocation(res, partitions):
    rows = []
    for a in res["allocations"]:
        if a["partition"] is None:
            rows.append([f"P{a['process']}", a["size"], "NOT PLACED", "-"])
        else:
            rows.append([f"P{a['process']}", a["size"],
                         f"#{a['partition']} ({partitions[a['partition']]})", a["waste"]])
    out = [table(["Process", "Size", "Partition", "Internal frag."], rows,
                 f"== Partition allocation: {res['algorithm']} ==")]
    out.append(f"Placed={res['placed']}  Unplaced={res['unplaced']}  "
               f"Internal fragmentation={res['internal_fragmentation']}  "
               f"Utilisation={fmt(res['utilization'], 1)}%  Free partitions total={res['external_free']}")
    return "\n".join(out)


def render_safety(res):
    out = ["== Banker's algorithm: safety check =="]
    rows = [[f"P{s['process']}", s["need"], s["work_before"], s["work_after"]] for s in res["steps"]]
    if rows:
        out.append(table(["Run", "Need", "Work before", "Work after"], rows))
    if res["safe"]:
        out.append("SAFE state. Safe sequence: " + " -> ".join(f"P{i}" for i in res["sequence"]))
    else:
        out.append("UNSAFE state. Processes that cannot finish: "
                   + ", ".join(f"P{i}" for i in res["stuck"]))
    return "\n".join(out)


def render_request(pid, vec, res):
    verdict = "GRANTED" if res["granted"] else "DENIED"
    line = f"P{pid} requests {vec}: {verdict} - {res['reason']}"
    if res["granted"] and res["safety"]:
        line += "\n   safe sequence: " + " -> ".join(f"P{i}" for i in res["safety"]["sequence"])
    return line


def render_disk(res):
    return (f"== Disk scheduling: {res['algorithm']} ==\n"
            f"Head start : {res['start']}\n"
            f"Service    : {' '.join(map(str, res['order']))}\n"
            f"Head path  : {' -> '.join(map(str, res['path']))}\n"
            f"Total head movement = {res['movement']} cylinders  "
            f"(avg seek {fmt(res['avg_seek'])})")


# ------------------------------------------------------------------------ I/O
def write_csv(path, headers, rows):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(headers)
        w.writerows(rows)


def write_text(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text.rstrip() + "\n")


def bar_chart(path, labels, series, title, ylabel, xlabel=""):
    """series: {name: [values]} - grouped bar chart."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    os.makedirs(os.path.dirname(path), exist_ok=True)
    fig, ax = plt.subplots(figsize=(8, 4.4))
    n = len(series)
    width = 0.8 / n
    for k, (name, vals) in enumerate(series.items()):
        xs = [i + (k - (n - 1) / 2) * width for i in range(len(labels))]
        bars = ax.bar(xs, vals, width, label=name)
        for b, v in zip(bars, vals):
            ax.annotate(f"{v:.1f}" if isinstance(v, float) and v != int(v) else f"{int(v)}",
                        (b.get_x() + b.get_width() / 2, v), ha="center", va="bottom", fontsize=7)
    ax.set_xticks(range(len(labels)))
    ax.set_xticklabels(labels)
    ax.set_title(title)
    ax.set_ylabel(ylabel)
    ax.set_xlabel(xlabel)
    ax.legend(fontsize=8, ncol=min(n, 5))
    ax.grid(axis="y", alpha=0.3)
    fig.tight_layout()
    fig.savefig(path, dpi=130)
    plt.close(fig)


def line_chart(path, xs, series, title, ylabel, xlabel):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    os.makedirs(os.path.dirname(path), exist_ok=True)
    fig, ax = plt.subplots(figsize=(8, 4.4))
    for name, vals in series.items():
        ax.plot(xs, vals, marker="o", label=name)
    ax.set_xticks(xs)
    ax.set_title(title)
    ax.set_ylabel(ylabel)
    ax.set_xlabel(xlabel)
    ax.legend()
    ax.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(path, dpi=130)
    plt.close(fig)
