"""Reverse-apply for task 202: the mull under the one gate.

**THE FOURTH COPY OF THIS SHAPE** (152/164's, 189's, 192's, now this), and the
fourth time its clauses have had to be re-typed by hand. That is the signal it
should be `tools/reverse_apply.py` with the arms as data; brief 199 is that
task and it is next in this box's queue. Carried intact from 192's copy: a
baseline that must be green FIRST, a sanity line either side that MUST DIFFER,
a post-condition comparing `git diff` before and after rather than asserting a
clean tree, `--base` as a consumed argument, `.pyc` dropped and the mtime
pushed forward on every write, and no `-q` (addopts carries one; a second makes
`-qq` and eats the summary line).

**WHY 202 NEEDS TWO KINDS OF ARM.** A whole-file restore does not decompose for
this task: the four production files import each other's new names, so
restoring one alone reddens the others for the wrong reason. So arm 0 restores
the SET as a unit -- "before 202, every one of these tests fails" -- and arms 1
to 3 are line-level restores of the three load-bearing numbers, each of which
IS the pre-202 behaviour for its own claim. Every line mutation asserts its
anchor count is exactly 1 before it is written, which is the mutation-harness
rule task 134 earned.

What the arms claim:

  0  the five doors and the mull itself: before 202 nothing offers a `mull`
     candidate, nothing routes rung 6, nothing discharges the need, and the
     faculty decides for itself behind `QUIET_FLOOR`, `QUIET_MIN_GAP_S`,
     `PASSES_PER_HOUR`, `IDEAS_PER_DAY` and `MIN_SINCE_HIS_TURN_S`.
  1  the value scale (139.1 in a new source): the raw 0-to-1 level against a
     floor of 11.0, so no mull can ever clear its own cost.
  2  the his-turn damper gone (85's door, in its absence): nothing holds a
     mull at 30 s or 90 s after his turn.
  3  the discharge read off the run id rather than the outcome: 198's
     `TierUnavailable` is ADMITTED and dies, so a dead engine discharges the
     need and an outage looks, to the ramp, like an evening of thinking.
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

BASE, _args = "origin/main", []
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

IL = "tests/rules/test_inner_life.py"
G = "tests/rules/test_social_gate.py"
P = "tests/rules/test_social_perform.py"
V = "tests/rules/test_social_value_scales.py"

#: (label, [paths restored whole], sanity cmd, [test nodes])
WHOLE = [
    ("0  the five doors, the mull candidate, the routing and the discharge",
     ["brain/src/brain/mind_loop/inner_life.py",
      "brain/src/brain/social/moment.py",
      "brain/src/brain/social/rows.py",
      "brain/src/brain/social/perform.py",
      "mind/src/mind/drives.py",
      "mind/src/mind/mood.py"],
     ["grep", "-c", "RUNG_MULL"],
     [f"{V}::test_the_mull_converts_the_need_into_the_gates_units",
      f"{V}::test_A_PENDING_EVENT_RAISES_THE_SAME_WANT_AND_ACCUMULATES",
      f"{P}::test_A_DECIDED_MULL_REACHES_THE_INNER_LIFE_AND_NOT_THE_WORDS_JOB",
      f"{G}::test_A_FULL_OBLIGATION_STILL_ACTS_THE_INSTANT_HE_STOPS",
      f"{IL}::test_A_MULL_TAKES_THE_PASS_AND_DISCHARGES_THE_NEED",
      f"{IL}::test_THE_120_S_DOOR_IS_GONE_AND_THE_DAMPER_HAS_IT"]),
]

#: (label, path, old, new, [test nodes]) -- the anchor count is asserted 1.
LINES = [
    ("1  the raw 0-to-1 level, unconverted (139.1 in a new source)",
     "mind/src/mind/drives.py",
     "VALUE_PER_RESTLESS = 16.0", "VALUE_PER_RESTLESS = 1.0",
     [f"{V}::test_the_mull_converts_the_need_into_the_gates_units",
      f"{V}::test_the_value_table_every_source_against_the_floor_it_must_clear"]),

    ("2  no damper on his turn's recency (85's door, in its absence)",
     "brain/src/brain/social/moment.py",
     "W_HIS_TURN = 22.0", "W_HIS_TURN = 0.0",
     [f"{G}::test_HIS_TURNS_RECENCY_IS_A_FADING_DAMPER_AND_NOT_A_DOOR",
      f"{G}::test_THE_DAMPER_FADES_LINEARLY_AND_REACHES_EXACTLY_ZERO"]),

    ("3  the discharge on any terminal, so a dead engine discharges",
     "brain/src/brain/mind_loop/inner_life.py",
     'DISCHARGING_STATES = ("FINAL", "SILENT")',
     'DISCHARGING_STATES = ("FINAL", "SILENT", "ABORTED", "ERROR")',
     [f"{IL}::test_A_REFUSED_ENGINE_CALL_DISCHARGES_NOTHING"]),
]


def sh(args: list[str], cwd: Path = REPO) -> str:
    return subprocess.run(args, cwd=cwd, capture_output=True, text=True).stdout


def diff_of(paths: list[str]) -> str:
    return sh(["git", "diff", "--", *paths])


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


ALL_NODES = sorted({n for _l, _p, _c, nodes in WHOLE for n in nodes}
                   | {n for _l, _p, _o, _n2, nodes in LINES for n in nodes})

print("=" * 78)
print(f"PRECONDITION: the {BASE} blob must DIFFER from the working file")
print("=" * 78)
for _label, paths, _cmd, _nodes in WHOLE:
    for path in paths:
        head, live = sh(["git", "show", f"{BASE}:{path}"]), (REPO / path).read_text()
        assert head != live, (
            f"{path}: {BASE} and the working tree are identical -- 202 has landed, "
            f"or nothing changed. Either way this would measure one tree twice.")
        print(f"  differs  {path}  ({BASE} {len(head)} bytes, working {len(live)})")
for _label, path, old, _new, _nodes in LINES:
    n = (REPO / path).read_text().count(old)
    assert n == 1, f"{path}: the anchor {old!r} appears {n} times, not 1"
    print(f"  anchor   {path}  {old!r} x1")

print()
print("=" * 78)
print("BASELINE: every arm's tests on the POST-202 tree, which must be green")
print("=" * 78)
code, out = run(ALL_NODES)
print(f"  {'PASS' if code == 0 else 'RED '}  {summary(out)}")
if code != 0:
    print(out[-3000:])
    sys.exit("a failing baseline proves nothing and looks like proving everything")

still_green = 0
print()
print("=" * 78)
print(f"WHOLE-FILE ARMS: the PRE-202 source ({BASE}) restored as a SET")
print("=" * 78)
for label, paths, cmd, nodes in WHOLE:
    snapshots = {p: (REPO / p).read_text() for p in paths}
    diff_before = diff_of(paths)
    before = sum(int(sh([*cmd, p]).strip() or 0) for p in paths)
    for p in paths:
        (REPO / p).write_text(sh(["git", "show", f"{BASE}:{p}"]))
        drop_pyc(p)
    after = sum(int(sh([*cmd, p]).strip() or 0) for p in paths)
    print(f"\n{label}")
    print(f"  sanity `{' '.join(cmd)}` over the set  post-202 {before}  ->  pre-202 {after}")
    assert before != after, (
        "THE SWITCH DID NOT SWITCH: both sides read the same. This is 178's fault "
        "(an honest count of the wrong tree), and the run stops rather than print +0.")
    code, out = run(nodes)
    print(f"  {'REPRODUCED' if code != 0 else 'STILL GREEN'}  {summary(out)}")
    if code == 0:
        still_green += 1
        print("  ^^ the arm did not reproduce: the tests do not pin what they claim")
    else:
        for line in out.splitlines():
            if line.startswith(("FAILED", "ERROR")):
                print(f"    {line}")
    for p, text in snapshots.items():
        (REPO / p).write_text(text)
        drop_pyc(p)
    restored = all((REPO / p).read_text() == t for p, t in snapshots.items())
    diff_after = diff_of(paths)
    print(f"  restored bytes-equal {restored}  "
          f"diff-identical-to-before {diff_after == diff_before}  "
          f"(baseline was {'DIRTY' if diff_before.strip() else 'CLEAN'})")
    assert restored and diff_after == diff_before, "the set DID NOT COME BACK"

print()
print("=" * 78)
print("LINE ARMS: one load-bearing number restored to its pre-202 behaviour")
print("=" * 78)
for label, path, old, new, nodes in LINES:
    src = REPO / path
    snapshot, diff_before = src.read_text(), diff_of([path])
    assert snapshot.count(old) == 1, f"{path}: the anchor moved under this run"
    src.write_text(snapshot.replace(old, new))
    drop_pyc(path)
    print(f"\n{label}")
    print(f"  sanity  {old!r}  ->  {new!r}")
    assert src.read_text().count(new) == 1, "the write did not take"
    code, out = run(nodes)
    print(f"  {'REPRODUCED' if code != 0 else 'STILL GREEN'}  {summary(out)}")
    if code == 0:
        still_green += 1
        print("  ^^ the arm did not reproduce: the tests do not pin what they claim")
    else:
        for line in out.splitlines():
            if line.startswith(("FAILED", "ERROR")):
                print(f"    {line}")
    src.write_text(snapshot)
    drop_pyc(path)
    restored, diff_after = src.read_text() == snapshot, diff_of([path])
    print(f"  restored bytes-equal {restored}  "
          f"diff-identical-to-before {diff_after == diff_before}  "
          f"(baseline was {'DIRTY' if diff_before.strip() else 'CLEAN'})")
    assert restored and diff_after == diff_before, f"{path} DID NOT COME BACK"

total = len(WHOLE) + len(LINES)
print()
print("=" * 78)
print(f"{total} arm(s), {total - still_green} reproduced, {still_green} still green")
print("=" * 78)
sys.exit(1 if still_green else 0)
