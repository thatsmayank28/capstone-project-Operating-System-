"""Central input validation shared by every module (menu, JSON loader, tests)."""
import json
import os


class ValidationError(ValueError):
    """Raised whenever user or dataset input breaks a rule."""


MAX_PROCESSES = 100
MAX_FRAMES = 64
MAX_CYLINDERS = 100000


def to_int(value, name="value"):
    """Convert to int, rejecting bools, non-integral floats and junk strings."""
    if isinstance(value, bool):
        raise ValidationError(f"{name} must be an integer, got boolean")
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        if value != int(value):
            raise ValidationError(f"{name} must be a whole number, got {value}")
        return int(value)
    if isinstance(value, str):
        try:
            return int(value.strip())
        except ValueError:
            raise ValidationError(f"{name} must be an integer, got '{value}'")
    raise ValidationError(f"{name} must be an integer, got {type(value).__name__}")


def validate_processes(procs):
    """Return a normalised list of process dicts (pid, arrival, burst, priority)."""
    if not isinstance(procs, list) or not procs:
        raise ValidationError("process list must be a non-empty list")
    if len(procs) > MAX_PROCESSES:
        raise ValidationError(f"at most {MAX_PROCESSES} processes are allowed")
    out, seen = [], set()
    for i, p in enumerate(procs):
        if not isinstance(p, dict):
            raise ValidationError(f"process #{i + 1} must be an object")
        pid = str(p.get("pid", "")).strip()
        if not pid:
            raise ValidationError(f"process #{i + 1} has an empty pid")
        if pid in seen:
            raise ValidationError(f"duplicate pid '{pid}'")
        seen.add(pid)
        arrival = to_int(p.get("arrival", 0), f"{pid}.arrival")
        burst = to_int(p.get("burst", 0), f"{pid}.burst")
        priority = to_int(p.get("priority", 0), f"{pid}.priority")
        if arrival < 0:
            raise ValidationError(f"{pid}: arrival must be >= 0")
        if burst <= 0:
            raise ValidationError(f"{pid}: burst must be > 0")
        if priority < 0:
            raise ValidationError(f"{pid}: priority must be >= 0")
        out.append({"pid": pid, "arrival": arrival, "burst": burst, "priority": priority})
    return out


def validate_quantum(q):
    q = to_int(q, "quantum")
    if q < 1:
        raise ValidationError("time quantum must be >= 1")
    return q


def validate_frames(n):
    n = to_int(n, "frames")
    if not 1 <= n <= MAX_FRAMES:
        raise ValidationError(f"frames must be between 1 and {MAX_FRAMES}")
    return n


def validate_reference_string(refs):
    if isinstance(refs, str):
        refs = [x for x in refs.replace(",", " ").split()]
    if not isinstance(refs, (list, tuple)) or not refs:
        raise ValidationError("reference string must not be empty")
    out = [to_int(r, "page") for r in refs]
    if any(r < 0 for r in out):
        raise ValidationError("page numbers must be >= 0")
    return out


def validate_sizes(values, name):
    if not isinstance(values, (list, tuple)) or not values:
        raise ValidationError(f"{name} list must not be empty")
    out = [to_int(v, name) for v in values]
    if any(v <= 0 for v in out):
        raise ValidationError(f"every {name} must be > 0")
    return out


def validate_banker(available, maximum, allocation):
    """Check vector/matrix shapes and that allocation <= max. Returns int copies."""
    if not isinstance(available, list) or not available:
        raise ValidationError("available vector must not be empty")
    m = len(available)
    avail = [to_int(x, "available") for x in available]
    if any(x < 0 for x in avail):
        raise ValidationError("available must be >= 0")
    if (not isinstance(maximum, list) or not isinstance(allocation, list)
            or not maximum or len(maximum) != len(allocation)):
        raise ValidationError("max and allocation must be non-empty matrices with equal rows")
    mx, al = [], []
    for i, (mrow, arow) in enumerate(zip(maximum, allocation)):
        if not isinstance(mrow, list) or not isinstance(arow, list) \
                or len(mrow) != m or len(arow) != m:
            raise ValidationError(f"row P{i} has the wrong length (expected {m} resources)")
        mrow = [to_int(x, "max") for x in mrow]
        arow = [to_int(x, "allocation") for x in arow]
        if any(x < 0 for x in mrow + arow):
            raise ValidationError(f"row P{i} contains a negative value")
        if any(a > b for a, b in zip(arow, mrow)):
            raise ValidationError(f"P{i}: allocation exceeds declared maximum")
        mx.append(mrow)
        al.append(arow)
    return avail, mx, al


def validate_request(pid, vector, n_procs, n_res):
    pid = to_int(pid, "process index")
    if not 0 <= pid < n_procs:
        raise ValidationError(f"process index must be 0..{n_procs - 1}")
    if not isinstance(vector, list) or len(vector) != n_res:
        raise ValidationError(f"request vector must have {n_res} entries")
    vec = [to_int(x, "request") for x in vector]
    if any(x < 0 for x in vec):
        raise ValidationError("request must be >= 0")
    return pid, vec


def validate_disk(queue, head, cylinders):
    cylinders = to_int(cylinders, "cylinders")
    if not 2 <= cylinders <= MAX_CYLINDERS:
        raise ValidationError(f"cylinders must be between 2 and {MAX_CYLINDERS}")
    head = to_int(head, "head")
    if not 0 <= head < cylinders:
        raise ValidationError(f"head must be within 0..{cylinders - 1}")
    if isinstance(queue, str):
        queue = queue.replace(",", " ").split()
    if not isinstance(queue, (list, tuple)) or not queue:
        raise ValidationError("request queue must not be empty")
    q = [to_int(x, "cylinder request") for x in queue]
    for x in q:
        if not 0 <= x < cylinders:
            raise ValidationError(f"cylinder {x} is outside 0..{cylinders - 1}")
    return q, head, cylinders


def load_dataset(path):
    """Load and structurally validate the JSON dataset."""
    if not os.path.isfile(path):
        raise ValidationError(f"dataset file not found: {path}")
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
    except json.JSONDecodeError as exc:
        raise ValidationError(f"dataset is not valid JSON: {exc}")
    if not isinstance(data, dict):
        raise ValidationError("dataset root must be an object")
    for key in ("processes", "quantum", "memory", "deadlock", "disk"):
        if key not in data:
            raise ValidationError(f"dataset is missing section '{key}'")
    data["processes"] = validate_processes(data["processes"])
    data["quantum"] = validate_quantum(data["quantum"])
    mem = data["memory"]
    if not isinstance(mem, dict):
        raise ValidationError("'memory' must be an object")
    mem["reference_string"] = validate_reference_string(mem.get("reference_string"))
    mem["frames"] = validate_frames(mem.get("frames"))
    mem["partitions"] = validate_sizes(mem.get("partitions"), "partition")
    mem["requests"] = validate_sizes(mem.get("requests"), "process size")
    dl = data["deadlock"]
    if not isinstance(dl, dict):
        raise ValidationError("'deadlock' must be an object")
    dl["available"], dl["max"], dl["allocation"] = validate_banker(
        dl.get("available"), dl.get("max"), dl.get("allocation"))
    reqs = dl.get("requests", [])
    if not isinstance(reqs, list):
        raise ValidationError("'deadlock.requests' must be a list")
    clean = []
    for r in reqs:
        pid, vec = validate_request(r.get("pid"), r.get("vector"),
                                    len(dl["max"]), len(dl["available"]))
        clean.append({"pid": pid, "vector": vec})
    dl["requests"] = clean
    det = dl.get("detection")
    if det is not None:
        a, _, al2 = validate_banker(det.get("available"), det.get("allocation"),
                                    det.get("allocation"))
        rq = det.get("request")
        if (not isinstance(rq, list) or len(rq) != len(al2)
                or any(not isinstance(r, list) or len(r) != len(a) for r in rq)):
            raise ValidationError("detection.request must match allocation shape")
        det["request"] = [[to_int(x, "request") for x in r] for r in rq]
        if any(x < 0 for r in det["request"] for x in r):
            raise ValidationError("detection.request must be >= 0")
        det["available"], det["allocation"] = a, al2
    d = data["disk"]
    d["queue"], d["head"], d["cylinders"] = validate_disk(
        d.get("queue"), d.get("head"), d.get("cylinders"))
    return data
