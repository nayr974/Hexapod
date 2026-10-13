#!/usr/bin/env python3
"""TASK 152: reverse-apply each fix the sequence exercises, ALONE, and record
the red.

**WHY REVERSE-APPLY AND NOT A MUTANT.** CLAUDE.md, 2026-10-03: "A FIX'S TEST
REPRODUCES THE DEFECT ON THE PRE-FIX CODE, not only kills a mutant of the fix"
-- a mutation audit shows that a regression would be caught and never that the
fault was ever reproduced. The brief asks for exactly this, one fix at a time.

THE HARNESS'S OWN RULES, every one of them paid for in this repo:

  * THE BASELINE RUNS FIRST and the run stops if it is red. A failing baseline
    proves nothing and looks like proving everything (task 112's entity pages:
    six mutants scored as caught with none tested).
  * THE ANCHOR'S COUNT IS ASSERTED 1 before the edit. `voices.py` carried the
    same line four times and a `replace(..., 1)` patched a site no test watched
    (task 134).
  * THE `.pyc` IS DROPPED AND THE SOURCE MTIME PUSHED FORWARD. CPython
    validates bytecode on source mtime in WHOLE SECONDS plus size, so a
    same-length edit inside one second runs the previous compile -- a false
    hole, or stale bytecode that reds the next baseline (task 112 C.6).
  * THE FILE IS RESTORED IN A `finally` AND THEN DIFFED AGAINST GIT. A harness
    that restores from its own snapshot can un-write work landed since
    (task 112 C.3), so the check is `git diff --quiet` on the path, not "we
    wrote the bytes back".
  * THE VERDICT IS READ FROM ANCHORED `^FAILED ` LINES, never a summary parsed
    from a guessed position (task 112 B.4).
"""

from __future__ import annotations

import argparse
import pathlib
import subprocess
import sys
import time

REPO = pathlib.Path(__file__).resolve().parents[2]
PYTEST = (REPO / ".venv" / "bin" / "python", "-m", "pytest")

#: Each arm: the file, the single line to replace, its replacement, the tests
#: that must go red, and what the robot does when the fix is absent.
ARMS: dict[str, dict[str, object]] = {
    "frame_who": {
        "path": "brain/src/brain/body/gaze_policy.py",
        "old": '        return f"{ID_KEY_PREFIX}{label}"',
        "new": "        return label  # REVERSE-APPLIED: the pre-3cf370a4 bare label",
        "tests": [
            "tests/rules/test_rearm_sequence.py::test_A_NAMED_FOLLOW_PASSES_THE_FRAMES_IT_IS_NAMED_FOR",
            "tests/rules/test_rearm_sequence.py::test_AN_UNLABELLED_FRAME_FALLS_BACK_TO_THE_TRACK_KEY",
        ],
        "symptom": ("a named Follow compares 'Ryan' against 'id:Ryan' and drops "
                    "every frame while /health reads policy: follow "
                    "(8,429 dropped, passed frozen at 22, 2026-10-09)"),
    },
    "facing": {
        "path": "brain/src/brain/social/bid.py",
        "old": "        queued, parts, render = self._send(rung, who, facing=not in_conversation)",
        "new": ("        queued, parts, render = self._send(rung, who, facing=True)"
                "  # REVERSE-APPLIED: pre-156(b)"),
        "tests": [
            "tests/rules/test_rearm_sequence.py::test_STAGE_2_WHEN_THE_FLAG_IS_PASSED_THE_REAL_BODY_GIVES_UP_THE_HEAD",
        ],
        "symptom": ("the act's curious animation keeps the two facing channels "
                    "and pulls the head 48.70 deg off his face during a reply"),
    },
    "heartbeat": {
        "path": "perception/src/perception/gaze.py",
        #: `GazeDocument.heartbeat`'s one write. The anchor is unique in the
        #: file (checked: 1), and `GazeStage.heartbeat` three hundred lines
        #: above is a DIFFERENT method that writes nothing by design -- which
        #: is exactly the two-sites-one-line shape task 134 paid for, so the
        #: count assertion below is not a formality here.
        "old": "        ok = self._write()",
        "new": ("        ok = True  # REVERSE-APPLIED: pre-149 item 2, "
                "no heartbeat write"),
        "tests": [
            "tests/rules/test_rearm_sequence.py::test_STAGE_8_THE_HEARTBEAT_KEEPS_THE_FEED_FRESH_WITHOUT_PUSHING_A_FRAME",
            "tests/rules/test_rearm_sequence.py::test_STAGE_8_THREE_MISSED_HEARTBEATS_STILL_READ_FRESH",
        ],
        "symptom": ("the document is never rewritten, so an idle room reads as "
                    "`stale` or leaves no document at all -- twelve minutes of "
                    "it on 2026-10-09 with 0 ERROR at either end"),
    },
}


def run(args: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(args, cwd=REPO, capture_output=True, text=True)


def failed_lines(out: str) -> list[str]:
    return [line for line in out.splitlines() if line.startswith("FAILED ")]


def arm(name: str) -> int:
    spec = ARMS[name]
    path = REPO / str(spec["path"])
    tests = list(spec["tests"])  # type: ignore[arg-type]
    if not tests or spec["old"] is None:
        print(f"{name}: not wired in this harness yet; skipped")
        return 0

    print(f"\n=== {name}: {spec['symptom']}")
    print(f"--- baseline: {len(tests)} test(s) on the unmodified tree")
    base = run([*PYTEST, *tests, "-q", "--no-header", "-p", "no:randomly"])
    if base.returncode != 0:
        print(base.stdout[-4000:])
        print(f"{name}: BASELINE RED -- nothing is proved by a mutant from here")
        return 2
    print(f"    baseline green ({base.stdout.strip().splitlines()[-1]})")

    source = path.read_text()
    old, new = str(spec["old"]), str(spec["new"])
    count = source.count(old)
    if count != 1:
        print(f"{name}: the anchor appears {count} times in {spec['path']}; "
              f"a reverse-apply must name exactly one site")
        return 2

    try:
        path.write_text(source.replace(old, new, 1))
        #: The stale-bytecode guard, both halves.
        for pyc in path.parent.glob("__pycache__/*.pyc"):
            pyc.unlink()
        stamp = time.time() + 2.0
        import os
        os.utime(path, (stamp, stamp))
        red = run([*PYTEST, *tests, "-q", "--no-header", "-p", "no:randomly"])
        anchored = failed_lines(red.stdout)
        print(f"--- reverse-applied: exit {red.returncode}, "
              f"{len(anchored)} anchored FAILED line(s)")
        for line in anchored:
            print(f"    {line}")
        #: The one assertion that matters, printed in full: the defect's words.
        for block in red.stdout.split("\n_"):
            if "assert" in block and "E  " in block:
                for line in block.splitlines():
                    if line.startswith("E "):
                        print(f"    | {line}")
                break
        if red.returncode == 0:
            print(f"{name}: STILL GREEN WITHOUT THE FIX -- the sequence does "
                  f"not exercise it, which is the finding")
            return 1
        if len(anchored) != len(tests):
            print(f"{name}: {len(anchored)} of {len(tests)} went red; the "
                  f"others do not depend on this fix")
    finally:
        path.write_text(source)
        for pyc in path.parent.glob("__pycache__/*.pyc"):
            pyc.unlink()
        stamp = time.time() + 2.0
        import os
        os.utime(path, (stamp, stamp))

    clean = run(["git", "diff", "--quiet", "--", str(spec["path"])])
    if clean.returncode != 0:
        print(f"{name}: THE FILE DID NOT COME BACK CLEAN -- `git diff` is "
              f"non-empty on {spec['path']}; restore it by hand before anything "
              f"else runs")
        return 2
    print(f"    restored, `git diff --quiet {spec['path']}` clean")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("arms", nargs="*", default=None,
                        help=f"one or more of {sorted(ARMS)}; default all wired")
    args = parser.parse_args()
    names = args.arms or [n for n in ARMS if ARMS[n]["old"] is not None]
    worst = 0
    for name in names:
        if name not in ARMS:
            print(f"unknown arm {name!r}; known: {sorted(ARMS)}")
            return 2
        worst = max(worst, arm(name))
    print(f"\nworst exit {worst}")
    return worst


if __name__ == "__main__":
    sys.exit(main())
