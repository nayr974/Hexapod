"""Reverse-apply for task 189: restore each PRE-189 source and watch the new arms fail.

The rule this serves (gx10-1, 2026-10-03, adopted here for 139.3 and used since):
a fix's test REPRODUCES THE DEFECT ON THE PRE-FIX CODE. A mutation audit shows a
regression would be caught; only a reverse-apply shows the fault was ever there.

Shape, and why each clause exists:

  * The baseline runs first and the run STOPS if it is red. A failing baseline
    proves nothing and looks like proving everything (task 112 C.3).

  * Each arm prints a SANITY LINE either side that MUST DIFFER. 178's harness
    ran `git stash push ... || git checkout HEAD~1 -- ...`, the stash succeeded,
    the fallback never ran, and both halves measured the same tree -- an honest
    count of the wrong tree, printed as a tidy +0. A switch between two trees is
    asserted to have switched.

  * The post-condition names the state it compares to. 164's harness asserted
    `git diff --quiet` after restoring, which equals "restored" only on a
    COMMITTED baseline; 189's three subjects are uncommitted work, so the
    assertion is that the bytes equal the snapshot AND that `git diff` on the
    path is byte-identical to what it was BEFORE the arm. Both are printed, so a
    reader can tell a clean baseline from a dirty one instead of inferring it.

  * The pre-189 source is `git show HEAD:<path>`, which is the right source only
    while 189 is uncommitted. The harness asserts the HEAD blob DIFFERS from the
    working file before it does anything, so running it after 189 lands fails
    loudly instead of measuring one tree twice -- the same fault one level up.

No `.pyc` handling for the shell script (read fresh every invocation); the two
Python subjects get their caches dropped and their mtimes pushed forward,
because CPython validates a `.pyc` on whole-second mtime plus source size and a
restore landing in the same second as the mutation serves the stale bytecode
(task 112 C.6).
"""
from __future__ import annotations

import os
import subprocess
import sys
import time
from pathlib import Path

#: THE BASE IS AN ARGUMENT, AND THE HARNESS FOUND OUT WHY BY REFUSING ITSELF.
#: The first version read the pre-189 source from `HEAD`, which is right only
#: while 189 is uncommitted. The moment steps 0-2 were committed the
#: precondition fired -- "HEAD and the working tree are identical, this harness
#: would measure one tree twice" -- which is the 178 fault caught by the clause
#: written to catch it, on the harness itself. `--base <ref>` is the fix, with
#: `origin/main` the pre-189 tree once 189's own commit exists.
#: Parsed by hand and CONSUMING the flag's value, because the first version
#: filtered out arguments starting with `--` and left `origin/main` behind to
#: be read as the repo path ("not a repo root: .../origin/main"). A flag whose
#: VALUE is not consumed is a positional argument wearing a flag's clothes.
BASE, _args = "HEAD", []
_rest = list(sys.argv[1:])
while _rest:
    _a = _rest.pop(0)
    if _a == "--base":
        BASE = _rest.pop(0) if _rest else sys.exit("--base needs a ref")
    elif not _a.startswith("--"):
        _args.append(_a)
REPO = Path(_args[0]).resolve() if _args \
    else Path(__file__).resolve().parents[2]
assert (REPO / "pyproject.toml").is_file(), f"not a repo root: {REPO}"
PY = REPO / ".venv/bin/python"
assert PY.is_file(), f"no interpreter at {PY}"

#: (step, path, sanity command, the tests that must go red)
#:
#: The sanity command is a `grep -c` whose count MUST differ between the two
#: trees. It is the switch's own witness, not a comment claiming the switch
#: happened.
ARMS = [
    ("0  the scene trigger is still armed and still fires",
     "brain/src/brain/mind_loop/inner_life.py",
     ["grep", "-c", "armed\\[TRIGGER_SCENE\\] = r.newest_object_id"],
     ["tests/rules/test_inner_life.py::test_A_NEW_OBJECT_IS_NO_LONGER_A_TRIGGER",
      "tests/rules/test_inner_life.py::test_THE_TRIGGER_SET_IS_THE_THREE_and_scene_change_is_not_in_it",
      "tests/rules/test_inner_life.py::test_A_STALE_ARMED_SCENE_KEY_DOES_NOT_FIRE"]),

    ("0b the receipt still HOLDS on a clash and --force-window still forces",
     "tools/four_gates.sh",
     ["grep", "-c", "^      exit 95$"],
     ["tests/test_four_gates.py::test_THE_GRID_DOES_NOT_HOLD_AND_THE_GATES_RUN",
      "tests/test_four_gates.py::test_FORCE_WINDOW_IS_ACCEPTED_AND_IGNORED_AND_SAYS_SO",
      "tests/test_four_gates.py::test_THE_VERDICT_LINE_NAMES_THE_IN_FLIGHT_JOB_IT_KILLS",
      "tests/test_four_gates.py::test_A_COMING_FIRE_IS_NAMED_WITHOUT_THE_IN_FLIGHT_WORDING",
      "tests/test_four_gates.py::test_THE_RECEIPT_PROCEEDS_INSIDE_A_RUNNING_CALL_and_names_what_it_kills",
      "tests/test_four_gates.py::test_AN_UNREADABLE_GRID_IS_NOT_AN_EMPTY_ONE_in_the_verdict"]),

    ("0b the grid names no casualty and no recovery",
     "tools/job_grid.py",
     ["grep", "-c", "grid: KILLED -- "],
     ["tests/test_job_grid.py::test_THE_KILLED_LINE_NAMES_THE_JOB_AND_ITS_RECOVERY",
      "tests/test_job_grid.py::test_A_KILLED_LINE_IS_PRINTED_FOR_EVERY_FIRE_THE_WINDOW_TOUCHES"]),

    #: STEPS 0 AND 1 SHARE A FILE, so they share a restore and are split by
    #: TEST SET rather than by path. Named separately because they are
    #: separate claims: one is a trigger that no longer fires, the other an
    #: idea that is no longer thrown away.
    ("1  an IDEA with an unknown moment is DROPPED, not kept",
     "brain/src/brain/mind_loop/inner_life.py",
     ["grep", "-c", "idea_default_moment"],
     ["tests/rules/test_inner_life.py::test_AN_IDEA_WITH_AN_UNKNOWN_MOMENT_IS_KEPT_UNDER_THE_DEFAULT",
      "tests/rules/test_inner_life.py::test_THE_DEFAULTED_MOMENT_IS_THE_AGENDAS_OWN_AND_TAKES_ANY_OPENING",
      "tests/rules/test_inner_life.py::test_THE_DROPS_ARE_COUNTED_BY_REASON_not_as_a_bare_number"]),

    ("1  the shape parser requires the pipe, so a moment-less IDEA is malformed",
     "brain/src/brain/mind_loop/deliver.py",
     ["grep", "-c", "if not subject.strip():"],
     ["tests/rules/test_inner_life.py::test_AN_IDEA_WITH_AN_UNKNOWN_MOMENT_IS_KEPT_UNDER_THE_DEFAULT",
      "tests/rules/test_inner_life.py::test_A_LINE_THE_PARSER_REFUSES_IS_COUNTED_so_the_row_can_say_IT_TRIED"]),

    ("2  the LIMIT cuts the population before the window and the predicate",
     "brain/src/brain/mind_loop/inner_life.py",
     ["grep", "-c", "_rows_since_sql"],
     ["tests/rules/test_inner_life.py::test_SIX_HUNDRED_REFUSAL_ROWS_DO_NOT_HIDE_SIX_PASSES",
      "tests/rules/test_inner_life.py::test_THE_WINDOW_BOUND_IS_IN_THE_SQL_and_a_string_at_cannot_pass_it",
      "tests/rules/test_inner_life.py::test_THE_QUERY_PLAN_STILL_USES_THE_EVENT_INDEX"]),

    ("0c the push gate does not certify console/, the live-served directory",
     "tools/push_gate.sh",
     ["grep", "-c", "^CODE_SUBTREES=.*console"],
     ["tests/test_push_gate.py::test_A_MOVED_console_SUBTREE_REFUSES_THE_UNION_ROUTE",
      "tests/test_push_gate.py::test_EVERY_TOP_LEVEL_PATH_IS_CERTIFIED_OR_DECLARED_DOCS"]),
]


def sh(args: list[str], cwd: Path = REPO) -> str:
    return subprocess.run(args, cwd=cwd, capture_output=True, text=True).stdout


def sanity(cmd: list[str], path: str) -> str:
    return sh([*cmd, path]).strip()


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
    #: NO `-q`: `pyproject.toml:55` already carries one in `addopts`, and a
    #: second makes it `-qq`, which suppresses the summary line -- the flag
    #: doubling that blinded both boxes' collection counts (187, and gx10-1's
    #: reaped-run retraction the day before).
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
    head = sh(["git", "show", f"{BASE}:{path}"])
    live = (REPO / path).read_text()
    assert head != live, (
        f"{path}: {BASE} and the working tree are identical. 189 has landed, or "
        f"nothing was changed -- either way this harness would measure one tree "
        f"twice and print a confident +0.")
    print(f"  differs  {path}  ({BASE} {len(head)} bytes, working {len(live)})")

print()
print("=" * 78)
print("BASELINE: every arm on the POST-189 tree, which must be green")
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
print(f"ARMS: the PRE-189 source ({BASE}) restored, each arm must REPRODUCE")
print("=" * 78)
still_green = 0
for step, path, cmd, nodes in ARMS:
    target = REPO / path
    post = target.read_text()
    pre = sh(["git", "show", f"{BASE}:{path}"])
    diff_before = diff_of(path)
    s_post = sanity(cmd, path)
    try:
        target.write_text(pre)
        drop_pyc(path)
        time.sleep(1.1)   #: the same-second .pyc trap, from the other side
        s_pre = sanity(cmd, path)
        assert s_pre != s_post, (
            f"THE SWITCH DID NOT SWITCH: `{' '.join(cmd)} {path}` reads {s_pre} "
            f"on both trees. This is 178's harness fault exactly -- both halves "
            f"measuring the same tree and printing an honest count of it.")
        code, out = run(nodes)
    finally:
        target.write_text(post)
        drop_pyc(path)
    diff_after = diff_of(path)

    print(f"  step {step}")
    print(f"        sanity `{' '.join(cmd[2:])}`: post-189 {s_post} -> pre-189 {s_pre}  (they differ)")
    print(f"        {summary(out)}")
    failed = [ln.split("::")[-1].split()[0] for ln in out.splitlines()
              if ln.startswith("FAILED")]
    print(f"        reproduced on: {', '.join(failed) if failed else '(none)'}")
    if code == 0:
        still_green += 1
        print("        *** STILL GREEN ON THE PRE-189 SOURCE -- the arm proves nothing ***")
    else:
        print("        REPRODUCED")

    assert target.read_text() == post, f"{path} was not restored to its bytes"
    assert diff_after == diff_before, (
        f"{path}: `git diff` is not what it was before the arm.\n"
        f"  before: {len(diff_before)} bytes\n  after:  {len(diff_after)} bytes")
    print(f"        restored: bytes identical, and `git diff` identical "
          f"({len(diff_before)} bytes, a {'DIRTY' if diff_before else 'CLEAN'} baseline)")
    print()

print("=" * 78)
print(f"{len(ARMS) - still_green} of {len(ARMS)} arms reproduced; {still_green} still green")
print("=" * 78)
sys.exit(1 if still_green else 0)
