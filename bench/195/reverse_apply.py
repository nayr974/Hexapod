"""Reverse-apply for task 195: restore the pre-195 writers and watch the rows vanish.

Same shape as `bench/189/` and `bench/192/`'s harnesses -- baseline first and the run
stops if it is red, a sanity line either side that MUST DIFFER, a post-condition
comparing `git diff` before and after rather than asserting a clean tree, `--base` as a
consumed argument, and no `-q` (addopts carries one; a second makes `-qq`).

**THIS IS THE FOURTH COPY OF THIS SHAPE AND THE LAST ONE THAT SHOULD EXIST.** Brief 199
makes it `tools/reverse_apply.py` with the arms as data; these four bench copies stay as
records of the runs they certified. A harness retyped per task is where a clause gets
dropped -- 164's post-condition fault was exactly that.

The arm. Pre-195 the decay pass recorded its aggregates ONLY in the `state` row
`mind.curiosity_decay`, which the next pass overwrites every 300 s, and `drop_curiosity`
wrote no ledger row at all. All-time ledger events containing `decay`: 0 (gx10-1's
census). So on the restored source every arm below reads an EMPTY ledger where the
fixed source reads one row per pass.
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

BASE, _args = "HEAD", []
_rest = list(sys.argv[1:])
while _rest:
    _a = _rest.pop(0)
    if _a == "--base":
        BASE = _rest.pop(0) if _rest else sys.exit("--base needs a ref")
    elif not _a.startswith("--"):
        _args.append(_a)
REPO = Path(_args[0]).resolve() if _args else Path(__file__).resolve().parents[2]
assert (REPO / "pyproject.toml").is_file(), f"not a repo root: {REPO}"
PY = REPO / ".venv/bin/python"
assert PY.is_file(), f"no interpreter at {PY}"

C = "tests/rules/test_mind_curiosity.py"
ARMS = [
    ("1  the decay pass records only a state row the next pass overwrites",
     "mind/src/mind/curiosity.py",
     ["grep", "-c", "DECAY_EVENT"],
     [f"{C}::test_ONE_DECAY_ROW_PER_PASS_AND_ITS_COUNTS_EQUAL_THE_STATE_ROWS",
      f"{C}::test_A_PASS_THAT_ARCHIVES_NOTHING_STILL_WRITES_ITS_ROW",
      f"{C}::test_AN_EXPIRED_ARM_IS_COUNTED_BY_ITS_KIND_not_by_its_key"]),

    #: STEP 2's writer lives in another module, so it is its own arm: restoring
    #: `curiosity.py` alone leaves `drop_curiosity` writing its row, and an arm
    #: that reddened for the other file's change would be measuring the wrong one.
    ("2  drop_curiosity writes no ledger row",
     "mind/src/mind/residents.py",
     ["grep", "-c", "curiosity.drop"],
     [f"{C}::test_AN_EXPIRED_ARM_IS_COUNTED_BY_ITS_KIND_not_by_its_key",
      f"{C}::test_THE_DROP_ROW_FOLDS_A_BUDGET_OVERFLOW_TO_THE_BUDGET_NAME"]),
]


def sh(args: list[str], cwd: Path = REPO) -> str:
    return subprocess.run(args, cwd=cwd, capture_output=True, text=True).stdout


def diff_of(path: str) -> str:
    return sh(["git", "diff", "--", path])


def drop_pyc(path: str) -> None:
    if not path.endswith(".py"):
        return
    src = REPO / path
    cache = src.parent / "__pycache__"
    if cache.is_dir():
        for f in cache.glob(f"{src.stem}.*.pyc"):
            f.unlink()
    st = src.stat()
    os.utime(src, (st.st_atime, st.st_mtime + 2))


def run(nodes: list[str]) -> tuple[int, str]:
    out = subprocess.run(
        [str(PY), "-m", "pytest", *nodes, "--tb=line", "-p", "no:randomly"],
        cwd=REPO, capture_output=True, text=True)
    return out.returncode, out.stdout + out.stderr


def summary(text: str) -> str:
    for line in reversed(text.splitlines()):
        if " passed" in line or " failed" in line or " error" in line:
            return line.strip()
    return "(NO SUMMARY LINE -- the flag doubling, or the run died)"


print("=" * 78)
print(f"PRECONDITION: the {BASE} blob must DIFFER from the working file")
print("=" * 78)
for step, path, cmd, _nodes in ARMS:
    head, live = sh(["git", "show", f"{BASE}:{path}"]), (REPO / path).read_text()
    assert head != live, (
        f"{path}: {BASE} and the working tree are identical -- 195 has "
        f"landed, or nothing changed. Either way this would measure one tree twice.")
    print(f"  differs  {path}  ({BASE} {len(head)} bytes, working {len(live)})")

print()
print("=" * 78)
print("BASELINE: the arms on the POST-192 tree, which must be green")
print("=" * 78)
for step, path, cmd, nodes in ARMS:
    code, out = run(nodes)
    print(f"  {'PASS' if code == 0 else 'RED '}  step {step}")
    print(f"        {summary(out)}")
    if code != 0:
        print(out[-2000:])
        sys.exit("a failing baseline proves nothing and looks like proving everything")

print()
print("=" * 78)
print(f"ARMS: the PRE-195 source ({BASE}) restored, each arm must REPRODUCE")
print("=" * 78)
still_green = 0
for step, path, cmd, nodes in ARMS:
    src = REPO / path
    snapshot, diff_before = src.read_text(), diff_of(path)
    before = sh([*cmd, path]).strip()
    src.write_text(sh(["git", "show", f"{BASE}:{path}"]))
    drop_pyc(path)
    after = sh([*cmd, path]).strip()
    print(f"\nstep {step}")
    print(f"  sanity `{' '.join(cmd)}`  post-195 {before}  ->  pre-195 {after}")
    assert before != after, (
        "THE SWITCH DID NOT SWITCH: both sides read the same. This is 178's fault "
        "(an honest count of the wrong tree), and the run stops rather than print +0.")
    code, out = run(nodes)
    print(f"  {'REPRODUCED' if code != 0 else 'STILL GREEN'}  {summary(out)}")
    if code == 0:
        still_green += 1
        print("  ^^ the arm did not reproduce: the test does not pin what it claims")
    else:
        for line in out.splitlines():
            if line.startswith(("FAILED", "ERROR")):
                print(f"    {line}")
    src.write_text(snapshot)
    drop_pyc(path)
    restored, diff_after = src.read_text() == snapshot, diff_of(path)
    print(f"  restored bytes-equal {restored}  "
          f"diff-identical-to-before {diff_after == diff_before}  "
          f"(baseline was {'DIRTY' if diff_before.strip() else 'CLEAN'})")
    assert restored and diff_after == diff_before, f"{path} DID NOT COME BACK"

print()
print("=" * 78)
print(f"{len(ARMS)} arm(s), {len(ARMS) - still_green} reproduced, {still_green} still green")
print("=" * 78)
sys.exit(1 if still_green else 0)
