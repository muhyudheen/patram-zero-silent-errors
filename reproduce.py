"""One command for every number in the README: python reproduce.py

Works from Patram's saved answers, so it needs no GPU and takes under a minute. It
1. checks that the checker and the scoring rules are still the files that were frozen before the final test,
2. runs the evaluation and compares the printout with the submitted one,
3. scores the CORD receipts and compares that printout too,
4. fits version 2 of the checker, scores the new test and the final test with it, and compares that printout as well,
5. draws the chart in the write-up.
"""
import hashlib
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).parent
WRITTEN_BY_US = {"src/voter_settings.json", "src/voter2_settings.json"}  # written again by evaluate.py and evaluate2.py, with the line endings of your system


def frozen(name, want):
    data = (ROOT / name).read_bytes()
    unix = data.replace(b"\r\n", b"\n")
    return want in {hashlib.sha256(d).hexdigest() for d in (data, unix, unix.replace(b"\n", b"\r\n"))}


def run(script):
    out = subprocess.run([sys.executable, "-X", "utf8", str(ROOT / script)], cwd=ROOT, capture_output=True, encoding="utf-8",
                         env={**os.environ, "PYTHONIOENCODING": "utf-8"})
    print(out.stdout, flush=True)
    if out.returncode:
        sys.exit(f"{script} failed:\n{out.stderr}")
    return out.stdout


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    pairs = [line.split(" *") for f in ("frozen.txt", "frozen_cord.txt", "frozen2.txt") for line in (ROOT / "results" / f).read_text().splitlines()]
    changed = [name for want, name in pairs if name not in WRITTEN_BY_US and not frozen(name, want)]
    print("FROZEN FILES:", f"CHANGED since the freeze: {changed}" if changed else "unchanged since the freeze", "\n")

    print("=== VERSION 1: FINAL TEST ===\n")
    lines = lambda text: [line.rstrip() for line in text.strip().splitlines()]
    same = lines(run("evaluate.py")) == lines((ROOT / "results/final_report.txt").read_text(encoding="utf-8"))
    print("REPRODUCED: identical to the submitted report.\n" if same else
          "NOT IDENTICAL to results/final_report.txt. Check that you installed the versions in requirements.txt.\n")

    if (ROOT / "data/patram_cord.jsonl").exists():
        print("=== VERSION 1: CORD ===\n")
        cord_same = lines(run("evaluate_cord.py")) == lines((ROOT / "results/cord_report.txt").read_text(encoding="utf-8"))
        same = same and cord_same
        print("REPRODUCED: identical to the submitted CORD report.\n" if cord_same else "NOT IDENTICAL to results/cord_report.txt.\n")
    print("=== VERSION 2 ===\n")
    same2 = lines(run("evaluate2.py")) == lines((ROOT / "results/version2_report.txt").read_text(encoding="utf-8"))
    same = same and same2
    print("REPRODUCED: identical to the submitted version 2 report.\n" if same2 else "NOT IDENTICAL to results/version2_report.txt.\n")
    run("make_chart.py")
    sys.exit(1 if changed or not same else 0)


if __name__ == "__main__":
    main()
