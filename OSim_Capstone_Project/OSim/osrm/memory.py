"""Memory management: page replacement (FIFO/LRU/OPT) and partition allocation."""


def _simulate(refs, frames, choose_victim):
    memory, trace, faults = [], [], 0
    meta = {"loaded": {}, "used": {}}   # load time / last-use time per page
    for t, page in enumerate(refs):
        evicted = None
        if page in memory:
            fault = False
        else:
            fault = True
            faults += 1
            if len(memory) >= frames:
                evicted = choose_victim(memory, refs, t, meta)
                memory[memory.index(evicted)] = page
            else:
                memory.append(page)
            meta["loaded"][page] = t
        meta["used"][page] = t
        trace.append({"step": t + 1, "ref": page, "frames": list(memory),
                      "fault": fault, "evicted": evicted})
    n = len(refs)
    return {"faults": faults, "hits": n - faults, "references": n, "frames": frames,
            "hit_ratio": (n - faults) / n, "fault_rate": faults / n, "trace": trace}


def _fifo_victim(memory, refs, t, meta):
    return min(memory, key=lambda p: meta["loaded"][p])


def _lru_victim(memory, refs, t, meta):
    return min(memory, key=lambda p: meta["used"][p])


def _opt_victim(memory, refs, t, meta):
    def next_use(p):
        try:
            return refs.index(p, t + 1)
        except ValueError:
            return float("inf")
    far = max(next_use(p) for p in memory)
    return next(p for p in memory if next_use(p) == far)   # first in frame order


def fifo(refs, frames):
    r = _simulate(refs, frames, _fifo_victim)
    r["algorithm"] = "FIFO"
    return r


def lru(refs, frames):
    r = _simulate(refs, frames, _lru_victim)
    r["algorithm"] = "LRU"
    return r


def opt(refs, frames):
    r = _simulate(refs, frames, _opt_victim)
    r["algorithm"] = "OPT"
    return r


PAGING = {"1": ("FIFO", fifo), "2": ("LRU", lru), "3": ("OPT", opt)}


# ----------------------------------------------------------------- partitions
def _allocate(name, partitions, requests, pick):
    free = list(range(len(partitions)))
    result, used = [], 0
    for idx, size in enumerate(requests):
        fits = [j for j in free if partitions[j] >= size]
        j = pick(fits, partitions) if fits else None
        if j is None:
            result.append({"process": idx, "size": size, "partition": None, "waste": None})
        else:
            free.remove(j)
            used += size
            result.append({"process": idx, "size": size, "partition": j,
                           "waste": partitions[j] - size})
    placed = [r for r in result if r["partition"] is not None]
    return {
        "algorithm": name, "allocations": result,
        "placed": len(placed), "unplaced": len(result) - len(placed),
        "internal_fragmentation": sum(r["waste"] for r in placed),
        "utilization": 100.0 * used / sum(partitions),
        "external_free": sum(partitions[j] for j in free),
    }


def first_fit(partitions, requests):
    return _allocate("First-fit", partitions, requests, lambda f, p: f[0])


def best_fit(partitions, requests):
    return _allocate("Best-fit", partitions, requests, lambda f, p: min(f, key=lambda j: (p[j], j)))


def worst_fit(partitions, requests):
    return _allocate("Worst-fit", partitions, requests, lambda f, p: max(f, key=lambda j: (p[j], -j)))
