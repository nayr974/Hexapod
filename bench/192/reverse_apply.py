"""Reverse-apply for task 192 step 0: restore the pre-192 `last_pass_at` and watch it
report the REFUSAL's stamp.

Same shape as `bench/189/reverse_apply.py`, deliberately and with its clauses intact:
a baseline that must be green first, a sanity line either side that MUST DIFFER, a
post-condition comparing `git diff` before and after rather than asserting a clean
tree, `--base` as a consumed argument, and no `-q` (addopts carries one; a second
makes `-qq` and eats the summary line).

**THIS IS THE THIRD COPY OF THIS SHAPE** (152/164's, 189's, now this). That is the
signal it should be `tools/reverse_apply.py` with the arms as data -- a harness
retyped per task is the duplication this repo keeps paying for, and the copy is
exactly where a clause gets dropped. ROUTED to the planning session rather than
built here: 192's own steps are the watcher launcher and the reconciliation helper,
and widening it mid-brief is the scope creep 189 declined for `last_pass_at` itself.

The arm. Pre-192, `last_pass_at` read:

    rows = _rows_since(store, now - IDEA_WINDOW_S, limit=1)

-- no predicate, so post-186 the newest row of ANY kind answers, including the
`capped` row every refused tick writes. The three arms below are the three claims:
the stamp is the pass's, the quiet trigger is gated from it, and a falsy-but-present
`run_id` cannot erase it.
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

T = "tests/rules/test_inner_life.py"
M = "tests/rules/test_mind_mood.py"
ARMS = [
    ("0  last_pass_at answers with the newest row of ANY kind, refusals included",
     "brain/src/brain/mind_loop/inner_life.py",
     ["grep", "-c", "needs_run_id=True,"],
     [f"{T}::test_A_REFUSAL_AFTER_A_PASS_DOES_NOT_MOVE_THE_LAST_PASS_STAMP",
      f"{T}::test_THE_QUIET_TRIGGER_IS_GATED_FROM_THE_PASS_and_not_from_the_refusal",
      f"{T}::test_A_FALSY_RUN_ID_DOES_NOT_ERASE_THE_LAST_PASS"]),

    #: STEP 0a. The pre-192 builder omits `drives=`, so `MoodInputs.drives`
    #: takes its None default and the history row's `$.drives` is `{}` -- the
    #: shape 3,103 live rows carry. The arm that must go red is the one
    #: driving `tick`, because the two failing-open arms pass on BOTH trees by
    #: design: an absent row gives `{}` either way. That is correct and worth
    #: stating -- a reverse-apply arm whose every test reddens would mean the
    #: fail-open guarantee had been broken.
    ("0a the mood builder never passes drives, so $.drives is {} for ever",
     "mind/src/mind/mood.py",
     ["grep", "-c", 'read_state(store, "mind.drives")'],
     [f"{M}::test_THE_TICK_WRITES_A_NON_EMPTY_DRIVES_OBJECT"]),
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
        f"{path}: {BASE} and the working tree are identical -- 192 step 0 has "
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
print(f"ARMS: the PRE-192 source ({BASE}) restored, each arm must REPRODUCE")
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
    print(f"  sanity `{' '.join(cmd)}`  post-192 {before}  ->  pre-192 {after}")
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
