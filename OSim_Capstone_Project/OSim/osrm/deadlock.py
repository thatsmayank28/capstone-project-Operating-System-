"""Deadlock handling: Banker's safety check, resource-request and detection."""


def need_matrix(maximum, allocation):
    return [[m - a for m, a in zip(mr, ar)] for mr, ar in zip(maximum, allocation)]


def is_safe(available, maximum, allocation):
    """Banker's safety algorithm (cyclic scan). Returns dict with trace and sequence."""
    need = need_matrix(maximum, allocation)
    n = len(maximum)
    work, finish, seq, steps = list(available), [False] * n, [], []
    pos = 0
    while len(seq) < n:
        found = False
        for k in range(n):
            i = (pos + k) % n
            if not finish[i] and all(x <= w for x, w in zip(need[i], work)):
                before = list(work)
                work = [w + a for w, a in zip(work, allocation[i])]
                finish[i] = True
                seq.append(i)
                steps.append({"process": i, "need": need[i], "work_before": before,
                              "work_after": list(work)})
                pos = i + 1
                found = True
                break
        if not found:
            break
    safe = len(seq) == n
    return {"safe": safe, "sequence": seq, "steps": steps,
            "need": need, "stuck": [i for i in range(n) if not finish[i]]}


def request_resources(pid, request, available, maximum, allocation):
    """Resource-request algorithm. Never mutates the caller's state."""
    need = need_matrix(maximum, allocation)
    if any(r > n for r, n in zip(request, need[pid])):
        return {"granted": False, "reason": "request exceeds the process's declared maximum claim",
                "safety": None}
    if any(r > a for r, a in zip(request, available)):
        return {"granted": False, "reason": "resources not available - process must wait",
                "safety": None}
    new_avail = [a - r for a, r in zip(available, request)]
    new_alloc = [list(row) for row in allocation]
    new_alloc[pid] = [a + r for a, r in zip(new_alloc[pid], request)]
    safety = is_safe(new_avail, maximum, new_alloc)
    if safety["safe"]:
        return {"granted": True, "reason": "granting leaves the system in a safe state",
                "safety": safety}
    return {"granted": False, "reason": "granting would leave the system in an UNSAFE state",
            "safety": safety}


def detect(available, allocation, request):
    """Deadlock detection for multi-instance resources."""
    n = len(allocation)
    work = list(available)
    finish = [all(a == 0 for a in allocation[i]) for i in range(n)]
    progress = True
    while progress:
        progress = False
        for i in range(n):
            if not finish[i] and all(r <= w for r, w in zip(request[i], work)):
                work = [w + a for w, a in zip(work, allocation[i])]
                finish[i] = True
                progress = True
    dead = [i for i in range(n) if not finish[i]]
    return {"deadlocked": bool(dead), "processes": dead}
