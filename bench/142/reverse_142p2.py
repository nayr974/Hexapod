"""REVERSE-APPLY 142 Part 2 piece by piece. Same harness rules as bench/141's.

Each arm puts one file back to the code that was live before Part 2 and runs the test
meant to catch it. Baseline on the unmutated tree first, stop if red; anchor count
asserted 1; the module's .pyc dropped and the source mtime pushed forward on every
write, because most of these edits keep the file's length and CPython validates
bytecode on whole-second mtime and size.
"""
from __future__ import annotations

import os
import subprocess
import sys
import time
from pathlib import Path

#: Derived from this file's own location (`<repo>/bench/142/`), never typed, and
#: ASSERTED -- the scratchpad copy of this harness derived the wrong root and died on
#: a missing interpreter three directories up, which is the same shape as
#: `check_live.py:25`'s hardcoded path having never run on the other box. A root that
#: cannot be checked is a root that will be wrong somewhere.
REPO = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 \
    else Path(__file__).resolve().parents[2]
assert (REPO / "pyproject.toml").is_file(), f"not a repo root: {REPO}"
PY = REPO / ".venv/bin/python"
assert PY.is_file(), f"no interpreter at {PY}"

MOMENT = "brain/src/brain/social/moment.py"
ROWS = "brain/src/brain/social/rows.py"
TEST = "tests/rules/test_social_focus_inputs.py"
OTHER = "tests/rules/test_social_moment.py"

ARMS = [
    (
        #: THE FIRST VERSION OF THIS ARM SURVIVED, and it deserved to: it renamed
        #: `FOCUS_RAISED_LOOK`'s VALUE from "look" to "look_DISABLED", and every use of
        #: it is symbolic, so the mechanism went on working under a new spelling. An
        #: EQUIVALENT MUTANT, named rather than closed with a fixture nobody would want
        #: (a test asserting the literal string would pin a spelling and not a
        #: behaviour). The pre-Part-2 state is the CALL not existing, which is this.
        "the look is not wired into the raise path at all (pre-Part-2)",
        MOMENT,
        """        raised = self._raise_for_looks(people or [], present)
""",
        """        raised = 0
""",
        f"{TEST}::test_A_LOOK_RAISES_THE_LEVEL_THROUGH_THE_PRODUCTION_PATH",
    ),
    (
        "the look raises on the LEVEL instead of the episode edge (the ramp)",
        MOMENT,
        '''            if seen is not None and since >= seen:
                continue                      # the same look, still held
''',
        "",
        f"{TEST}::test_A_HELD_LOOK_RAISES_ONCE_AND_NOT_PER_TICK",
    ),
    (
        "the episode's stamp is kept when the look ends (look-away-look reads as one)",
        MOMENT,
        '''                self._attentive_seen.pop(who, None)
''',
        '''                pass
''',
        f"{TEST}::test_LOOK_AWAY_LOOK_IS_TWO_RAISES",
    ),
    (
        "a look raises for a person who is not present (a stale scene row)",
        MOMENT,
        '''            if not isinstance(who, str) or who not in present:
                continue
            if not person.get("attentive"):''',
        '''            if not isinstance(who, str):
                continue
            if not person.get("attentive"):''',
        f"{TEST}::test_AN_ABSENT_PERSON_AND_AN_UNSTAMPED_LOOK_RAISE_NOTHING",
    ),
    (
        "an unstamped look (attentive_since None) is treated as an edge",
        MOMENT,
        '''            since = person.get("attentive_since")
            if since is None:
                continue
''',
        '''            since = person.get("attentive_since")
            if since is None:
                since = 0.0
''',
        f"{TEST}::test_AN_ABSENT_PERSON_AND_AN_UNSTAMPED_LOOK_RAISE_NOTHING",
    ),
    (
        "the thought raises once per OFFER rather than once per (person, want)",
        MOMENT,
        '''            if self._thought_raised.get(key):
                continue
            self._thought_raised[key] = True
''',
        "",
        f"{TEST}::test_ONE_RAISE_PER_PERSON_AND_WANT_however_many_ticks_reoffer_it",
    ),
    (
        "the thought's target is matched by NAME as well (the invented join)",
        MOMENT,
        '''            who = getattr(candidate, "target", None)
            if not isinstance(who, str) or who not in present:
                continue
            key = (who, str(getattr(candidate, "why", "") or''',
        '''            who = getattr(candidate, "target", None)
            if not isinstance(who, str):
                continue
            if who not in present:
                who = next((p for p in present if p.endswith(who)), who)
            key = (who, str(getattr(candidate, "why", "") or''',
        f"{TEST}::test_AN_UNTARGETED_WANT_AND_A_NAME_INSTEAD_OF_A_KEY_RAISE_NOTHING",
    ),
    (
        "a look SETS the level like a turn instead of adding to it",
        MOMENT,
        '''    if reason in (rows.FOCUS_RAISED_ADDRESSED, rows.FOCUS_RAISED_REPLY):
        return 1.0
''',
        '''    if reason in (rows.FOCUS_RAISED_ADDRESSED, rows.FOCUS_RAISED_REPLY,
                  rows.FOCUS_RAISED_LOOK):
        return 1.0
''',
        f"{OTHER}::test_a_LOOK_RAISES_F_NOW_by_RYANS_WORD_and_the_vocabulary_is_still_CLOSED",
    ),
    (
        "one look reaches the follow band (FOCUS_LOOK at the band edge itself)",
        ROWS,
        "FOCUS_LOOK_REACHES = 3",
        "FOCUS_LOOK_REACHES = 1",
        f"{TEST}::test_THE_AMOUNTS_ARE_DERIVED_FROM_THE_BANDS_not_chosen",
    ),
    (
        "the derivation loses its epsilon (the repeated-addition margin)",
        ROWS,
        '''FOCUS_LOOK = (FOCUS_FOLLOW_F / FOCUS_LOOK_REACHES
              + 8.0 * sys.float_info.epsilon)''',
        '''FOCUS_LOOK = FOCUS_FOLLOW_F / FOCUS_LOOK_REACHES - 8.0 * sys.float_info.epsilon''',
        f"{TEST}::test_THE_AMOUNTS_ARE_DERIVED_FROM_THE_BANDS_not_chosen",
    ),
]


def write(path: Path, text: str) -> None:
    with path.open("w") as fh:
        fh.write(text)
    for cached in (path.parent / "__pycache__").glob(f"{path.stem}.*.pyc"):
        cached.unlink()
    stamp = time.time() + 10.0
    os.utime(path, (stamp, stamp))


def run(node: str) -> tuple[int, str]:
    out = subprocess.run(
        [str(PY), "-m", "pytest", node, "-q", "--tb=line", "-p", "no:randomly"],
        cwd=REPO, capture_output=True, text=True,
        env={**os.environ, "PYTHONPATH": ""})
    return out.returncode, out.stdout + out.stderr


print("=== BASELINE ===")
for _why, _f, _o, _n, node in ARMS:
    code, out = run(node)
    print(f"  {'PASS' if code == 0 else 'RED '}  {node.split('::')[-1][:70]}")
    if code != 0:
        print(out[-1500:])
        sys.exit("a failing baseline proves nothing and looks like proving everything")

print("\n=== ARMS ===")
green = 0
for why, rel, old, new, node in ARMS:
    path = REPO / rel
    src = path.read_text()
    n = src.count(old)
    assert n == 1, f"anchor appears {n} times in {rel}: {why}"
    try:
        write(path, src.replace(old, new, 1))
        code, out = run(node)
    finally:
        write(path, src)
    first = next((ln for ln in out.splitlines()
                  if ln.startswith(("FAILED", "E   ")) or "assert" in ln), "")
    verdict = "REPRODUCED" if code != 0 else "*** STILL GREEN ***"
    if code == 0:
        green += 1
    print(f"  {verdict}  {why}\n      {first.strip()[:130]}")

print("\n=== restored? ===")
print(subprocess.run(["git", "diff", "--stat", "--", MOMENT, ROWS],
                     cwd=REPO, capture_output=True, text=True).stdout or "(no diff)")
print(f"{len(ARMS) - green} of {len(ARMS)} reproduced; {green} still green")
