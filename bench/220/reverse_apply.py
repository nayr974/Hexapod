"""Reverse-apply for task 220: a conversation is an exchange with a person.

**THE FIFTH COPY OF THIS SHAPE** (152/164's, 189's, 192's, 202's, now this).
202's own header said the signal is that it should be `tools/reverse_apply.py`
with the arms as data, and brief 199 is that task; it is still in this box's
queue behind 209, and widening 220's span to build it would be the scope creep
the handoff forbids. Carried intact from 202's copy: a baseline that must be
green FIRST, a sanity line either side that MUST DIFFER, a post-condition
comparing `git diff` before and after rather than asserting a clean tree,
`--base` as a consumed argument, `.pyc` dropped and the mtime pushed forward on
every write, and no `-q` (addopts carries one; a second makes `-qq` and eats
the summary line).

What the arms claim:

  0  the two corrected readers restored as a SET: before 220 the scene and the
     response window both took the newest `role='user'` row of ANY source, and
     the pair's one owner (`row_keys.HIS_TURN_SOURCES`) reached neither.
  1  the scene's reading alone: `where={"role": "user"}`. This is the live
     defect -- a presence greeting or a social remark makes `ended` false and
     then true 25 s later, which is the false-to-true edge the inner life arms
     on, with nobody having spoken. Ryan saw it three times in one evening.
  2  the response window's reading alone: the robot's own directive comes back
     as "What the person then said: ..." in front of the decision engine.

Arms 1 and 2 are ONE TOKEN each and are the behavioural half; arm 0 also
reverts the docstrings, which is why the pair is run rather than either alone.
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

T = "tests/rules/test_a_conversation_is_an_exchange_with_a_person.py"
SCENE_NODES = [
    f"{T}::test_A_SOCIAL_REMARK_DOES_NOT_MOVE_THE_SCENES_LAST_TURN",
    f"{T}::test_A_PRESENCE_GREETING_DOES_NOT_MOVE_IT_EITHER",
    f"{T}::test_ENDED_STAYS_TRUE_ACROSS_THE_ROBOTS_OWN_GREETING",
    f"{T}::test_A_HOUSE_WHERE_ONLY_THE_ROBOT_HAS_SPOKEN_HAS_NO_ENDED_CONVERSATION",
    f"{T}::test_THREE_ROBOT_UTTERANCES_ARM_NOTHING",
    f"{T}::test_A_ROBOT_ROW_AFTER_THE_ARMING_DOES_NOT_ARM_A_SECOND_PASS",
]
DECIDE_NODES = [
    f"{T}::test_THE_RESPONSE_WINDOW_NEVER_READS_THE_ROBOTS_OWN_WORDS_AS_THE_PERSONS",
    f"{T}::test_THE_RESPONSE_WINDOWS_LOOKBACK_IS_NOT_EATEN_BY_ROBOT_ROWS",
]
SPELLING = [f"{T}::test_NEITHER_CORRECTED_READER_SPELLS_THE_PAIR_ITSELF"]
SELF_FEED_NODES = [
    f"{T}::test_THE_FACULTYS_OWN_WAKE_TURN_DOES_NOT_FEED_IT_AN_EDGE",
    f"{T}::test_THE_SOURCE_FILTER_ALONE_ALREADY_REFUSES_THE_WAKE_TURN",
]
#: What the SESSION refuses and the source cannot. Arm 1b's claim was first
#: written against the wake turn and that arm came back STILL GREEN, which is
#: how the amendment's premise was corrected: `source IN ('voice','web')` is
#: NULL for a NULL source, so the source filter already refuses the faculty's
#: own wake turn. The session's own job is this.
SESSION_NODES = [
    f"{T}::test_A_VOICE_TURN_IN_ANOTHER_SESSION_IS_NOT_THIS_CONVERSATIONS"]
RUNS_NODES = [
    f"{T}::test_A_RUN_IN_ANOTHER_SESSION_IS_NOT_A_RUN_IN_THIS_CONVERSATION",
    f"{T}::test_THE_CONSOLES_OWN_QUESTION_IS_STILL_EVERY_SESSION",
]
BRAKE_NODES = [
    f"{T}::test_THE_ARMING_WRITES_ONE_ROW_CARRYING_THE_FOUR_CLAUSE_VALUES",
    f"{T}::test_THE_ROW_IS_WRITTEN_AT_THE_EDGE_AND_NOT_WHILE_IT_STAYS_ARMED",
    f"{T}::test_AN_ENDED_PASS_OVER_A_CONVERSATION_OF_THE_ROBOTS_OWN_IS_DECLINED",
    f"{T}::test_AN_ENDED_PASS_OVER_A_REAL_EXCHANGE_IS_NOT_DECLINED",
    f"{T}::test_AN_EMPTY_SPAN_IS_NOT_A_REFUSAL",
]

#: (label, [paths restored whole], sanity cmd, [test nodes])
WHOLE = [
    ("0  both readers, before `HIS_TURN_SOURCES` or the session reached either",
     ["brain/src/brain/social/scene.py", "brain/src/brain/social/decide.py"],
     ["grep", "-c", "HIS_TURN_SOURCES"],
     [*SCENE_NODES, *DECIDE_NODES, *SPELLING, *SELF_FEED_NODES,
      *SESSION_NODES, *RUNS_NODES]),

    ("3  the two brakes, before the arming left a row and a pass could be declined",
     ["brain/src/brain/mind_loop/inner_life.py",
      "brain/src/brain/mind_loop/deliver.py"],
     ["grep", "-c", "conversation_rows\\|ARMED_EVENT"],
     BRAKE_NODES),
]

#: (label, path, old, new, [test nodes]) -- the anchor count is asserted 1.
LINES = [
    ("1  the scene's last turn is ANY turn in ANY session again (the live defect)",
     "brain/src/brain/social/scene.py",
     'where={"session_id": self._session_id,\n'
     '                       "role": TURN_ROLE_HIS,\n'
     '                       "source": list(HIS_TURN_SOURCES)},',
     'where={"role": "user"},',
     [*SCENE_NODES, *SELF_FEED_NODES, *SESSION_NODES]),

    ("1b the SOURCE filter alone: what the SESSION refuses and it cannot",
     "brain/src/brain/social/scene.py",
     'where={"session_id": self._session_id,\n'
     '                       "role": TURN_ROLE_HIS,\n'
     '                       "source": list(HIS_TURN_SOURCES)},',
     'where={"role": TURN_ROLE_HIS, "source": list(HIS_TURN_SOURCES)},',
     SESSION_NODES),

    ("1c the run count over EVERY session: the second self-feed, other clause",
     "brain/src/brain/social/scene.py",
     'return len(_runs_in_flight(self._store, self.RUNS_WINDOW_S,\n'
     '                                       self._session_id))',
     'return len(_runs_in_flight(self._store, self.RUNS_WINDOW_S))',
     RUNS_NODES),

    ("2  the response window reads the robot's own words as the person's",
     "brain/src/brain/social/decide.py",
     'where={"session_id": session_id, "role": rk.TURN_ROLE_HIS,\n'
     '                   "source": list(rk.HIS_TURN_SOURCES)},',
     'where={"session_id": session_id, "role": "user"},',
     DECIDE_NODES),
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
            f"{path}: {BASE} and the working tree are identical -- 220 has landed, "
            f"or nothing changed. Either way this would measure one tree twice.")
        print(f"  differs  {path}  ({BASE} {len(head)} bytes, working {len(live)})")
for _label, path, old, _new, _nodes in LINES:
    n = (REPO / path).read_text().count(old)
    assert n == 1, f"{path}: the anchor appears {n} times, not 1"
    print(f"  anchor   {path}  x1")

print()
print("=" * 78)
print("BASELINE: every arm's tests on the POST-220 tree, which must be green")
print("=" * 78)
code, out = run(ALL_NODES)
print(f"  {'PASS' if code == 0 else 'RED '}  {summary(out)}")
if code != 0:
    print(out[-3000:])
    sys.exit("a failing baseline proves nothing and looks like proving everything")

still_green = 0
print()
print("=" * 78)
print(f"WHOLE-FILE ARMS: the PRE-220 source ({BASE}) restored as a SET")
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
    print(f"  sanity `{' '.join(cmd)}` over the set  post-220 {before}  ->  pre-220 {after}")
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
print("LINE ARMS: one reader's `where` restored to its pre-220 shape")
print("=" * 78)
for label, path, old, new, nodes in LINES:
    src = REPO / path
    snapshot, diff_before = src.read_text(), diff_of([path])
    assert snapshot.count(old) == 1, f"{path}: the anchor moved under this run"
    src.write_text(snapshot.replace(old, new))
    drop_pyc(path)
    print(f"\n{label}")
    print(f"  sanity  the `where` dict now reads  {new!r}")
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
