"""Disk-scheduling algorithms. Each returns service order, head path and movement."""


def _result(name, head, order, path):
    moves = [abs(b - a) for a, b in zip(path, path[1:])]
    return {"algorithm": name, "start": head, "order": order, "path": path,
            "movement": sum(moves), "avg_seek": sum(moves) / len(order) if order else 0.0}


def _dedupe(path):
    out = []
    for c in path:
        if not out or out[-1] != c:
            out.append(c)
    return out


def _split(queue, head):
    lower = sorted([c for c in queue if c < head], reverse=True)
    upper = sorted([c for c in queue if c >= head])
    return lower, upper


def fcfs(queue, head, cylinders):
    return _result("FCFS", head, list(queue), [head] + list(queue))


def sstf(queue, head, cylinders):
    pending, cur, order = list(queue), head, []
    while pending:
        nxt = min(pending, key=lambda c: (abs(c - cur), c))
        pending.remove(nxt)
        order.append(nxt)
        cur = nxt
    return _result("SSTF", head, order, [head] + order)


def scan(queue, head, cylinders, direction="up"):
    lower, upper = _split(queue, head)
    if direction == "up":
        order = upper + lower
        path = [head] + upper + [cylinders - 1] + lower
    else:
        order = lower + upper
        path = [head] + lower + [0] + upper
    return _result("SCAN", head, order, _dedupe(path))


def cscan(queue, head, cylinders):
    lower, upper = _split(queue, head)
    lower_asc = sorted(lower)
    order = upper + lower_asc
    path = [head] + upper
    if lower_asc:
        path += [cylinders - 1, 0] + lower_asc
    return _result("C-SCAN", head, order, _dedupe(path))


def look(queue, head, cylinders, direction="up"):
    lower, upper = _split(queue, head)
    order = upper + lower if direction == "up" else lower + upper
    return _result("LOOK", head, order, [head] + order)


def clook(queue, head, cylinders):
    lower, upper = _split(queue, head)
    order = upper + sorted(lower)
    return _result("C-LOOK", head, order, [head] + order)


DISK = {"1": ("FCFS", fcfs), "2": ("SSTF", sstf), "3": ("SCAN", scan),
        "4": ("C-SCAN", cscan), "5": ("LOOK", look), "6": ("C-LOOK", clook)}
