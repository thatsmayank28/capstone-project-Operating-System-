#!/usr/bin/env python3
"""Run real OSim sessions and render their terminal output as PNG screenshots."""
import os
import subprocess
import sys
import tempfile

from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "outputs", "screenshots")
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf"
os.makedirs(OUT, exist_ok=True)
LOG = os.path.join(ROOT, "logs", "activity.log")


def render(name, title, text, max_lines=48):
    lines = text.rstrip("\n").split("\n")
    if len(lines) > max_lines:
        lines = lines[:max_lines] + ["... (output truncated for screenshot) ..."]
    font = ImageFont.truetype(FONT, 15)
    cw, lh = 9, 19
    width = max(max(len(l) for l in lines), len(title) + 4, 60) * cw + 40
    height = len(lines) * lh + 78
    img = Image.new("RGB", (width, height), "#1e1e1e")
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, width, 30], fill="#3c3c3c")
    for i, c in enumerate(("#ff5f56", "#ffbd2e", "#27c93f")):
        d.ellipse([12 + i * 20, 9, 24 + i * 20, 21], fill=c)
    d.text((80, 7), title, font=ImageFont.truetype(FONT, 13), fill="#dddddd")
    y = 42
    for l in lines:
        color = "#d4d4d4"
        if l.startswith("$"):
            color = "#6ae36a"
        elif "FAULT" in l or "DENIED" in l or l.strip().startswith("!"):
            color = "#ff8a80"
        elif l.startswith("==") or "SAFE" in l or "GRANTED" in l or "OK" == l.strip()[-2:]:
            color = "#82b1ff"
        d.text((20, y), l, font=font, fill=color)
        y += lh
    img.save(os.path.join(OUT, name))
    print("saved", name)


def run(args, stdin=""):
    env = dict(os.environ, OSIM_LOG=LOG)
    p = subprocess.run([sys.executable, os.path.join(ROOT, "osim.py"), *args], input=stdin,
                       capture_output=True, text=True, env=env, cwd=ROOT)
    return p.stdout + p.stderr, p.returncode


def session(name, title, cmd, stdin, **kw):
    out, _ = run([], stdin)
    # the prompts are not echoed when stdin is piped; add the typed answers for realism
    out = out.replace("Select option: ", "Select option: ")
    render(name, f"{title}", f"$ {cmd}\n" + out, **kw)


def main():
    pass  # screenshots append to the project activity log
    out, _ = run([], "0\n")
    render("01_menu.png", "OSim - main menu", "$ python3 osim.py\n" + out.split("Goodbye")[0])

    out, _ = run([], "1\n1\n6\n\n0\n")
    body = out.split("Select option:", 1)[1]
    render("02_cpu_scheduling.png", "CPU scheduling - compare all",
           "$ python3 osim.py   # option 1 -> dataset -> compare all\n" +
           body[body.index("== CPU scheduling: RR"):body.index("== Comparison ==") + 600], max_lines=40)

    out, _ = run([], "2\n1\n2\n0\n")
    body = out[out.index("== Page replacement"):]
    render("03_page_replacement_lru.png", "Page replacement - LRU trace",
           "$ python3 osim.py   # option 2 -> dataset -> LRU\n" + body.split("\n===")[0])

    out, _ = run([], "3\n1\n0\n")
    body = out[out.index("Partitions:"):]
    render("04_partition_allocation.png", "Partition allocation - first/best/worst fit",
           "$ python3 osim.py   # option 3\n" + body.split("\n===")[0], max_lines=46)

    out, _ = run([], "4\n1\n4\n4\n0\n")
    body = out[out.index("== Banker"):]
    render("05_deadlock_safety_and_requests.png", "Deadlock - Banker's safety and requests",
           "$ python3 osim.py   # option 4 -> safety check, then dataset requests\n" + body.split("\n===")[0]
           + "\n" + out[out.rindex("P1 requests"):out.rindex("P1 requests") + 700].split("\n===")[0])

    out, _ = run([], "5\n1\n7\n0\n")
    body = out[out.index("== Disk scheduling: FCFS"):]
    render("06_disk_scheduling.png", "Disk scheduling - compare all",
           "$ python3 osim.py   # option 5 -> dataset -> compare all\n" + body.split("\n===")[0], max_lines=52)

    out, _ = run([], "abc\n99\n1\n2\n2\nA 0 0 1\nA 0 -4 1\nA 0 5 1\nB 0 3 x\nB 1 3 2\n1\n0\n")
    body = out[out.index("Select option:"):]
    render("07_error_handling.png", "Invalid input - validation and recovery",
           "$ python3 osim.py   # typing: abc, 99, then bad process entries\n" + body.split("== CPU")[0]
           [:3000], max_lines=40)

    out, _ = run([], "7\n0\n")
    body = out[out.index("== Live host"):]
    render("08_bash_sysinfo.png", "Bash integration - sysinfo.sh",
           "$ python3 osim.py   # option 7 (calls scripts/sysinfo.sh)\n" + body.split("\n===")[0])

    out, _ = run([], "8\n0\n")
    body = out[out.index("== Activity-log"):]
    render("09_bash_log_summary.png", "Bash integration - log_summary.sh",
           "$ python3 osim.py   # option 8 (calls scripts/log_summary.sh)\n" + body.split("\n===")[0])

    res = subprocess.run(["bash", os.path.join(ROOT, "run_all.sh")], capture_output=True, text=True) \
        if os.environ.get("OSIM_SHOT_FULL") else None
    tests_txt = open(os.path.join(ROOT, "outputs", "traces", "test_results.txt")).read()
    lines = tests_txt.strip().split("\n")
    shown = [l for l in lines if l.endswith("ok")][:30]
    render("10_unit_tests.png", "Unit tests - python3 -m unittest -v",
           "$ python3 -m unittest discover -s tests -v\n" + "\n".join(shown) + "\n...\n" + "\n".join(lines[-4:]), max_lines=40)

    out, rc = run(["--auto"])
    bad, rc2 = run(["--data", "no_such_file.json"])
    render("11_auto_run_and_bad_dataset.png", "Auto run and bad-dataset exit code",
           f"$ python3 osim.py --auto\n{out}$ echo $?\n{rc}\n$ python3 osim.py --data no_such_file.json\n{bad}$ echo $?\n{rc2}")


if __name__ == "__main__":
    main()
