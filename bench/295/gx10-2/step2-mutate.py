#!/usr/bin/env python3
"""One mutation, applied and restored, with the anchor count asserted first."""
import hashlib, pathlib, subprocess, sys, time

W = pathlib.Path("/home/ryan/build/wt-269")
MUTANTS = {
  "M3": ("mind/src/mind/residents.py",
         "    if is_glance(key, row):\n        return BUDGET_GLANCE\n",
         ""),
  "M5": ("mind/src/mind/residents.py",
         "    for name in BUDGET_CAPS:\n",
         '    for name in ("ephemeral", "reflective", "durable"):\n'),
  "M4": ("mind/src/mind/residents.py",
         "    if budget != BUDGET_GLANCE:\n        return salience\n",
         "    if budget is not None:\n        return salience\n"),
}

def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def drop_pyc():
    for d in W.rglob("__pycache__"):
        for f in d.iterdir(): f.unlink()

name = sys.argv[1]
rel, old, new = MUTANTS[name]
p = W / rel
src = p.read_text()
assert src.count(old) == 1, f"{name}: anchor count {src.count(old)}, not 1"
before = sha(p)

tests = ["tests/rules/test_295_a_glance_has_its_own_budget.py",
         "tests/rules/test_289_the_robots_own_glances_are_arms.py"]
cmd = ["/home/ryan/repos/Hexapod/.venv/bin/python", "-m", "pytest", *tests,
       "-p", "no:randomly", "--tb=no", "-q"]

drop_pyc()
clean = subprocess.run(cmd, cwd=W, capture_output=True, text=True)
print(f"=== {name}: UNMUTATED first ===")
print(clean.stdout.strip().splitlines()[-1])
assert clean.returncode == 0, "the unmutated file is not green; the drive says nothing"

p.write_text(src.replace(old, new))
p.touch()
drop_pyc()
time.sleep(0.01)
red = subprocess.run(cmd, cwd=W, capture_output=True, text=True)
print(f"=== {name}: MUTATED ===")
print(red.stdout.strip().splitlines()[-1])
fails = sorted(l.split("::")[-1].split(" ")[0]
               for l in red.stdout.splitlines() if l.startswith("FAILED"))
print(f"--- {len(fails)} red arms:")
for f in fails: print("   ", f)

p.write_text(src)
p.touch()
drop_pyc()
after = sha(p)
print(f"restored byte-identical: {before == after} ({after})")
back = subprocess.run(cmd, cwd=W, capture_output=True, text=True)
print(f"=== {name}: RESTORED ===")
print(back.stdout.strip().splitlines()[-1])
assert back.returncode == 0
