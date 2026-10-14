#!/usr/bin/env python3
"""TASKS 152 AND 164: reverse-apply each fix, ALONE, and record the red.

**ONE HARNESS, TWO TASKS, DELIBERATELY NOT COPIED.** 164's arms were added to
this table rather than to a `bench/164/reverse_apply.py`, because an instrument
duplicated per task is how `box_census.sh` came to carry a blind matcher and a
missing gate in two places at once (CLAUDE.md, 2026-10-03). The arms say which
task they belong to; the machinery is one copy with one set of guards.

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
  * THE FILE IS RESTORED IN A `finally` AND THEN CHECKED TWO WAYS: its bytes
    equal the snapshot, AND `git diff` on that path is byte-identical to what it
    was before the arm. A harness that restores from its own snapshot can
    un-write work landed since (task 112 C.3), so "we wrote the bytes back" is
    not enough on its own.
    **THE FIRST VERSION ASSERTED `git diff --quiet` AND WAS WRONG ABOUT ITS
    REFERENCE**, which 164's arms found immediately: 152's three files were
    committed, so clean-against-HEAD was the same thing as restored; 164's three
    were uncommitted work, so `git diff` is non-empty before the arm and after
    it, and all three arms reported "THE FILE DID NOT COME BACK CLEAN" on a tree
    that was perfectly restored. A post-condition has to name the state it is
    comparing to, not the state it expects the world to be in.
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
    #: ---------------------------------------------------------- task 164
    "moment_stash": {
        "path": "brain/src/brain/social/moment.py",
        "old": "        self._in_conversation = in_conversation",
        "new": ("        self._in_conversation = False"
                "  # REVERSE-APPLIED: pre-164, the tick tells nobody"),
        "tests": [
            "tests/rules/test_social_facing_caller.py::test_THE_TICK_READS_IT_AND_PERFORM_SENDS_IT",
        ],
        "symptom": ("the tick computes the reading and stashes nothing, so every "
                    "act animates in full -- the pre-164 robot exactly"),
    },
    "perform_site": {
        "path": "brain/src/brain/social/perform.py",
        #: The rung 0-3 site. The anchor spans two lines because
        #: `in_conversation=in_conversation` appears THREE times in this file
        #: (the `_words` call, this call, and the `l4.words` call) and a
        #: one-line anchor would patch whichever came first -- the
        #: four-identical-anchors fault of task 134, which is why the harness
        #: asserts the count is 1 before it writes.
        "old": """                               valence=valence, beeps=beeps, speaking=speaking,
                               in_conversation=in_conversation)""",
        "new": """                               valence=valence, beeps=beeps, speaking=speaking)
                               # REVERSE-APPLIED: pre-164 (perform.py:98)""",
        "tests": [
            "tests/rules/test_social_facing_caller.py::test_EVERY_PRODUCTION_INITIATE_CALLER_PASSES_IN_CONVERSATION",
            "tests/rules/test_social_facing_caller.py::test_PERFORM_PASSES_IT_AT_THE_RUNG_0_TO_3_SITE_WITHOUT_A_TICK",
        ],
        "symptom": ("the decision performer drops the reading at the door, so "
                    "rungs 0 to 3 animate the facing channels during a reply"),
    },
    "l4_site": {
        "path": "brain/src/brain/social/l4.py",
        "old": """            acted = answerer.initiate(rung=rung, who=who, why=why or "l4_instead",
                                      valence=valence,
                                      in_conversation=in_conversation)""",
        "new": """            acted = answerer.initiate(rung=rung, who=who, why=why or "l4_instead",
                                      valence=valence)""",
        "tests": [
            "tests/rules/test_social_facing_caller.py::test_EVERY_PRODUCTION_INITIATE_CALLER_PASSES_IN_CONVERSATION",
            "tests/rules/test_social_facing_caller.py::test_THE_INSTEAD_ROUTE_FORWARDS_IT_TOO",
        ],
        "symptom": ("the INSTEAD route's lower-rung act drops it, so a reply "
                    "that answers with a smaller act still moves the head"),
    },
    "body_skip": {
        "path": "body/src/body/motion/voices.py",
        #: 0.8.10's body half: the ONE place the withheld channels are chosen.
        "old": """                skip_channels=(
                    FACING_CHANNELS if name in self.state.no_facing else ()
                ),""",
        "new": """                skip_channels=(),  # REVERSE-APPLIED: pre-0.8.10""",
        "tests": [
            "tests/body/motion/test_emotion_full_range.py::test_a_reply_collapses_every_row_onto_the_no_rules_row",
            "tests/body/motion/test_act_facing_off.py::test_facing_off_contributes_zero_facing_pull",
        ],
        "symptom": ("the body takes the flag and withholds nothing, so the "
                    "sweep's OFF rows read the full table again (55.04 deg "
                    "worst) with the brain sending facing:false"),
    },
    #: ------------------------------------- task 166's own fixture fault
    "peer_one_recv": {
        "path": "tests/rules/test_decision_off_the_loop.py",
        #: The fake peer's read, as it was when `make test-orders` caught it.
        #: An arm on a TEST file because the defect WAS in the test: a fixture
        #: whose error path produced a plausible answer, which is the thing a
        #: reverse-apply exists to demonstrate wherever it lives.
        "old": """                while True:
                    chunk = conn.recv(65536)""",
        "new": """                while False:  # REVERSE-APPLIED: one recv, pre-fix
                    chunk = conn.recv(65536)""",
        "tests": [
            "tests/rules/test_decision_off_the_loop.py::test_THE_FAKE_PEER_SURVIVES_A_REQUEST_SPLIT_ACROSS_TWO_SEGMENTS",
        ],
        "symptom": ("one `recv` is not a request: under load the peer saw the "
                    "headers alone, failed the parse, and answered the first "
                    "option -- which in the response question maps to the same "
                    "verdict the live path produces, so a lost request read as "
                    "a collected answer"),
    },
    #: ---------------------------------------------------------- task 167
    "tap_facing": {
        "path": "brain/src/brain/body/emotion.py",
        "old": """                    tag, self.alpha, run_id=run_id,
                    anchor_samples=anchor_samples, facing=facing,""",
        "new": """                    tag, self.alpha, run_id=run_id,
                    anchor_samples=anchor_samples,  # REVERSE-APPLIED: pre-167""",
        "tests": [
            "tests/rules/test_emotion_tap_facing.py::test_A_TAG_DURING_A_CONVERSATION_GIVES_UP_THE_HEAD",
            "tests/rules/test_emotion_tap_facing.py::test_EVERY_WRITER_OF_AN_EMOTION_FRAME_PASSES_FACING",
        ],
        "symptom": ("the reply's own tag goes out with no `facing` key, which "
                    "the wire reads as the full animation -- the robot aiming "
                    "its head with an animation built at weight 2.0 'to "
                    "dominate gaze tracking' while it answers him"),
    },
    "tap_wiring": {
        "path": "brain/src/brain/app.py",
        "old": "            in_conversation=self._scene_in_conversation,",
        "new": "            # REVERSE-APPLIED: pre-167, the tap is built blind",
        "tests": [
            "tests/rules/test_emotion_tap_facing.py::test_APP_PY_BUILDS_THE_TAP_WITH_THE_READING",
        ],
        "symptom": ("the fix exists and nothing wires it -- 164's own fault "
                    "one task later, which is why the construction is pinned"),
    },
    #: ---------------------------------------------------------- task 163
    "turn_source": {
        "path": "brain/src/brain/turn/engine.py",
        #: The table lookup, back to 137 E2's single `if`. Anchored on both
        #: lines together: `ROBOT_TURN_SOURCES` appears twice in the file (the
        #: import and this use) and `internal` would match nothing unique, so a
        #: one-line anchor would be the four-identical-sites shape task 134 paid
        #: for. Uniqueness asserted by the harness before the write.
        "old": """    internal = ROBOT_TURN_SOURCES.get(getattr(turn, "trigger", None))
    if internal is not None:
        return internal""",
        #: A FUNCTION-LOCAL import, because the fix made `engine.py`'s
        #: module-level `SOCIAL_SOURCE`/`SOCIAL_TRIGGER` dead and lint removed
        #: them. Keeping two unused imports alive so a bench harness could
        #: inject code would be the tail wagging the dog; the injected text
        #: carries its own import instead, and the BEHAVIOUR it restores is
        #: identical to pre-163.
        "new": """    # REVERSE-APPLIED: pre-163, three of four internal paths read NULL
    from .states import SOCIAL_SOURCE, SOCIAL_TRIGGER
    if getattr(turn, "trigger", None) == SOCIAL_TRIGGER:
        return SOCIAL_SOURCE""",
        "tests": [
            "tests/rules/test_turn_source.py::test_EVERY_PRODUCTION_ROBOT_BUILDER_GETS_ITS_OWN_SOURCE",
            "tests/rules/test_turn_source.py::test_THE_FOUR_SOURCES_ARE_DISTINCT",
        ],
        "symptom": ("the presence wake and both inner-voice turns write "
                    "`turns.source` NULL, which is also what a person on an "
                    "unrecognised channel gets -- so the history renderer, the "
                    "inner voice's grounding block and the console all show the "
                    "robot's own turns as RYAN'S, and the model answers its own "
                    "directive as something he said (442 rows since 09-06)"),
    },
    "grounding_site": {
        "path": "brain/src/brain/mind_loop/deliver.py",
        "old": """        robot = ROBOT_GROUNDING.get(str(row.get("source") or "")) if role == "user" else None
        if robot is not None:""",
        "new": """        robot = (ROBOT_GROUNDING.get(SOCIAL_SOURCE)
                 if role == "user" and row.get("source") == SOCIAL_SOURCE else None)
        if robot is not None:  # REVERSE-APPLIED: pre-163, social only""",
        "tests": [
            "tests/rules/test_turn_source.py::test_THE_GROUNDING_BLOCK_LABELS_ALL_FOUR_AND_STILL_SAYS_RYAN_FOR_HIS",
        ],
        "symptom": ("the inner voice is shown the robot's own presence wake and "
                    "both of its own proposal turns as things RYAN said, and "
                    "reasons about his evening from sentences he never spoke -- "
                    "137 E2's own warning, in the three paths it did not name"),
    },
    "history_site": {
        "path": "brain/src/brain/context/history.py",
        "old": """        elif row.get("source") in ROBOT_ROW_MARKERS:""",
        "new": """        elif row.get("source") == SOCIAL_SOURCE:  # REVERSE-APPLIED: pre-163""",
        "tests": [
            "tests/rules/test_turn_source.py::test_THE_RENDERER_PUTS_ALL_FOUR_UNDER_THE_ROBOT_LABEL_AND_NULL_UNDER_HIS",
        ],
        "symptom": ("the history the model is given labels the robot's own "
                    "presence and inner-voice turns with RYAN'S label, which is "
                    "the fault this file's own comment calls THE ONE PLACE A "
                    "WRONG LABEL PUTS THE ROBOT'S WORDS IN RYAN'S MOUTH"),
    },
    #: ---------------------------------------------------------- task 169
    "social_filler": {
        "path": "brain/src/brain/body/sfx.py",
        #: The two-line call, anchored on the `if` and its body together so the
        #: anchor is unique: `_suppress_social` is named twice in the file (its
        #: definition and this call) and `_is_social_bid` three times, so a
        #: one-line anchor on either would be the four-identical-sites shape
        #: task 134 paid for. Asserted unique by the harness before the write.
        "old": """            if run_id and _is_social_bid(frame):
                self._suppress_social(session_id, run_id)""",
        "new": """            # REVERSE-APPLIED: pre-169, the bid beeps while it thinks""",
        "tests": [
            "tests/rules/test_social_bid_is_silent.py::test_A_SOCIAL_BID_MAKES_NO_THINKING_NOISE",
            "tests/rules/test_social_bid_is_silent.py::test_A_BID_THAT_STAYS_SILENT_MAKES_NO_SOUND_AT_ALL",
            "tests/rules/test_social_bid_is_silent.py::test_THE_SUPPRESSION_IS_NOT_COUNTED_AS_A_CANCEL_BEFORE_SOUND",
        ],
        "symptom": ("the robot loops the `ambient` bank for the whole wait on "
                    "its own social bid -- measured at a 5.75 s mean and a "
                    "14.85 s worst over 89 bids, so 4.75 s of beeping on "
                    "average and 13.85 s at worst, which is Ryan's '10-15s' "
                    "exactly; and on a bid that then stays silent it is a long "
                    "noise followed by nothing at all"),
    },
    #: ---------------------------------------------------------- task 152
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
    #: The REFERENCE for the post-condition: whatever `git diff` says now,
    #: clean or dirty, is what it must say afterwards.
    diff_before = run(["git", "diff", "--", str(spec["path"])]).stdout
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

    if path.read_text() != source:
        print(f"{name}: THE FILE'S BYTES DID NOT COME BACK -- {spec['path']} "
              f"differs from the snapshot; restore it by hand before anything "
              f"else runs")
        return 2
    diff_after = run(["git", "diff", "--", str(spec["path"])]).stdout
    if diff_after != diff_before:
        print(f"{name}: `git diff` ON {spec['path']} CHANGED ACROSS THE ARM "
              f"({len(diff_before)} -> {len(diff_after)} bytes); the bytes match "
              f"the snapshot, so something else moved underneath -- read it "
              f"before anything else runs")
        return 2
    state = "clean" if not diff_before else f"dirty, {len(diff_before)} diff bytes"
    print(f"    restored: bytes match the snapshot and `git diff "
          f"{spec['path']}` is unchanged ({state})")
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
