"""Task 129 (social autonomy, phase A): the must-fail harness.

    uv run python bench/129/cloud/mutate.py <spec.json>

A spec is {"file": path, "tests": [paths], "mutants": {name: [old, new]}}.
CLAUDE.md's mutation rules: the baseline runs FIRST on the unmutated file and
the harness stops if it is red; each write drops the module's .pyc and pushes
the source mtime forward (the same-second, same-length trap, task 112 C.6);
verdicts come from anchored `FAILED ` / `ERROR ` lines; the file is restored
in a `finally` and compared byte for byte with the original.
"""
import glob
import json
import os
import pathlib
import subprocess
import sys
import time

spec = json.loads(pathlib.Path(sys.argv[1]).read_text())
P = pathlib.Path(spec["file"])
orig = P.read_text()


def write(text):
    P.write_text(text)
    for c in glob.glob(str(P.parent / "__pycache__" / (P.stem + "*.pyc"))):
        os.remove(c)
    t = time.time() + 2
    os.utime(P, (t, t))


def run():
    r = subprocess.run(["uv", "run", "pytest", "-p", "no:warnings", "-rfE", *spec["tests"]],
                       capture_output=True, text=True)
    return [ln for ln in r.stdout.splitlines() if ln.startswith(("FAILED ", "ERROR "))], r.returncode


base, rc = run()
print(f"baseline on the unmutated file: rc={rc} failed={len(base)}")
if rc != 0 or base:
    sys.exit("the baseline is red; a mutant would prove nothing")
try:
    for name, (a, b) in spec["mutants"].items():
        if orig.count(a) != 1:
            print(f"{name}: SPEC ERROR, the text occurs {orig.count(a)} times")
            continue
        write(orig.replace(a, b))
        failed, rc = run()
        verdict = "CAUGHT" if failed else "SURVIVED"
        print(f"{name}: {verdict} rc={rc}")
        for f in failed:
            print("   ", f.split("::")[-1].split(" - ")[0])
finally:
    write(orig)
print("restored byte for byte:", P.read_text() == orig)
