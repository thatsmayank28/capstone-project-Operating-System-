"""Python-to-Bash bridge: runs the helper scripts in scripts/ via subprocess."""
import os
import subprocess

SCRIPT_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts")


class BashError(RuntimeError):
    """Raised when a Bash helper fails, times out or is missing."""


def run_script(name, args=(), timeout=10):
    path = os.path.join(SCRIPT_DIR, name)
    if not os.path.isfile(path):
        raise BashError(f"script not found: {name}")
    try:
        proc = subprocess.run(["bash", path, *map(str, args)], capture_output=True,
                              text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        raise BashError(f"{name} timed out after {timeout}s")
    except FileNotFoundError:
        raise BashError("bash is not installed on this system")
    if proc.returncode != 0:
        raise BashError(f"{name} failed (exit {proc.returncode}): {proc.stderr.strip()}")
    return proc.stdout


def sysinfo():
    """Return host statistics as a dict of ints/strings."""
    out = {}
    for line in run_script("sysinfo.sh").splitlines():
        if "=" in line:
            k, v = line.split("=", 1)
            out[k] = float(v) if "." in v else int(v)
    return out


def log_summary(logfile=None):
    return run_script("log_summary.sh", [logfile] if logfile else [])
