"""TASK 168's RED-FIRST HARNESS. Reverse-apply one named mutation, run one
named test, restore, and assert the bytes came back.

    python bench/168/red.py <mutant-name>        # from the worktree root
    python bench/168/red.py --list

Exit 0 means the mutant was CAUGHT (the named test failed); 1 means it survived,
which is a hole. Every arm's output is in `docs/results/168-...md` section 5.

THE THREE THINGS THIS HARNESS DOES THAT A NAIVE ONE DOES NOT, each a rule this
repo has paid for:

  * **THE ANCHOR'S COUNT IS ASSERTED BEFORE THE WRITE.** A non-unique anchor
    mutates the wrong site and scores a hole that is another function's
    silence (task 134). It fired on the first run here: two tests in one file
    shared a two-line assertion block.
  * **THE `.pyc` IS DROPPED ON BOTH SIDES.** CPython validates bytecode on
    source mtime in WHOLE SECONDS and source size, so a same-length mutation
    written in the same second as the restore runs the PREVIOUS compile --
    a false hole, or worse, stale bytecode reddening the next baseline
    (task 112 C.6).
  * **THE RESTORE IS ASSERTED ON THE BYTES, not on `git diff --quiet`**, which
    equals "restored" only when the baseline was committed; run against
    uncommitted work it reports a perfectly restored tree as dirty
    (gx10-2, 2026-10-13).

THE REPO ROOT IS DERIVED FROM THIS FILE, never spelled: the two boxes spell
`~/Repos` differently and a copy of this script in another worktree with a
literal path would assert the OLD tree and PASS -- a guard that cannot fail,
succeeding loudly while measuring nothing (gx10-1, 2026-10-03).
"""
import hashlib
import os
import pathlib
import subprocess
import sys

#: bench/168/red.py -> the worktree root. DERIVED, see the header.
WT = pathlib.Path(__file__).resolve().parents[2]
PY = os.environ.get("HEXAPOD_PY", "/home/ryan/Repos/Hexapod/.venv/bin/python")
ENV = {
    "UV_PROJECT_ENVIRONMENT": os.environ.get(
        "UV_PROJECT_ENVIRONMENT", "/home/ryan/Repos/Hexapod/.venv"),
    "UV_NO_SYNC": "1",
    #: THE WORKTREE GUARD. Without it `brain` resolves from the LIVE tree
    #: through the venv's `.pth` files and every arm below measures the wrong
    #: source. Asserted, not assumed, in `main`.
    "PYTHONPATH": ":".join(str(WT / p / "src") for p in ("brain", "perception", "body", "mind")),
    "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
    "HOME": os.environ.get("HOME", ""),
}

#: M2's anchor: the whole bookkeeping block of the promotion test, as ONE
#: string so the anchor is unique and byte-exact. It cannot be wrapped -- a
#: reflowed anchor matches nothing and the arm would silently measure nothing.
BLOCK = '    #: 1. THE DRAIN READ IT AND MOVED A LEVEL. Both numbers, because `migrated`\n    #: alone cannot tell a follower that moved nothing from one no row has\n    #: reached -- the pair is 2026-10-13\'s own correction.\n    assert rig.task.migration_rows == 1\n    assert rig.task.migrated == 1\n    assert rig.moment.focus_of(ANON_KEY) == 0.0, "the level stayed on the dead key"\n    assert rig.moment.focus_of(RYAN_KEY) >= rows.FOCUS_FOLLOW_F\n\n    #: 2. AND `best_focus` ANSWERS THE SURVIVOR WITH BOTH KEYS STILL PRESENT,\n    #: which is the step the live event never took.\n    who, level = rig.moment.best_focus([ANON_KEY, RYAN_KEY])\n    assert who == RYAN_KEY, (who, level)\n\n    #: 3. THE POLICY IN FORCE ON THE REAL RELAY, through `set_policy` and its\n    #: hold, not a recorded offer.\n    assert rig.policy == Follow(RYAN_KEY), rig.policy\n\n'  # noqa: E501

#: THE PROMOTION TEST'S ROW CALL, ANCHORED THROUGH ITS OWN COMMENT. The bare
#: call `migration_row(rig.store, key=RYAN_KEY, retired_from=ANON_KEY)` appears
#: TWICE in that file since the census test was added, and the uniqueness
#: assertion below caught it on the first re-run from this committed copy --
#: which is the whole reason the assertion exists and why a two-line anchor is
#: not fussiness.
PROMOTION_ROW = (
    "    #: THE ROW. Perception's own shape, `key` the key migrated TO and\n"
    "    #: `retired_from` the one the room's redirect table retired.\n"
    "    migration_row(rig.store, key=RYAN_KEY, retired_from=ANON_KEY)\n"
)

MUTANTS = {
    # name: (relative path, [(anchor, replacement, expected_count), ...], nodeid)
    "M1-promotion-row-gone": (
        "tests/rules/test_social_gaze_promotion.py",
        [(PROMOTION_ROW, "    # THE ROW REMOVED (red arm M1)\n", 1)],
        "tests/rules/test_social_gaze_promotion.py::"
        "test_THE_PROMOTION_ROW_MOVES_THE_POLICY_AND_HIS_FRAMES_PASS_FROM_THE_FIRST_ONE",
    ),
    "M2-promotion-row-gone-reach-the-frames": (
        "tests/rules/test_social_gaze_promotion.py",
        [(PROMOTION_ROW, "    # THE ROW REMOVED (red arm M2)\n", 1),
         (BLOCK, "", 1)],
        "tests/rules/test_social_gaze_promotion.py::"
        "test_THE_PROMOTION_ROW_MOVES_THE_POLICY_AND_HIS_FRAMES_PASS_FROM_THE_FIRST_ONE",
    ),
    "M3-demotion-row-gone": (
        "tests/rules/test_social_gaze_promotion.py",
        [("    migration_row(rig.store, key=DEMOTED_KEY, was_key=RYAN_KEY)\n",
          "    # THE ROW REMOVED (red arm M3)\n", 1)],
        "tests/rules/test_social_gaze_promotion.py::"
        "test_THE_DEMOTION_ROW_MOVES_THE_POLICY_TOO_so_the_two_halves_are_one_rule",
    ),
    "M5-row-per-tick-not-per-change": (
        "brain/src/brain/body/gaze_relay.py",
        [("        dropping = passed == 0\n"
          "        if dropping == self.dropping:\n"
          "            return None\n",
          "        dropping = passed == 0\n"
          "        if False:  # red arm M5: a per-tick writer\n"
          "            return None\n", 1)],
        "tests/rules/test_body_gaze_relay.py::"
        "test_the_drop_state_writes_one_row_per_CHANGE_and_never_one_per_poll",
    ),
    "M6-whos-added-only-when-non-None": (
        "brain/src/brain/body/gaze_relay.py",
        [("            row_keys.GAZE_DROP_POLICY_WHO: (\n"
          "                policy_who if isinstance(policy_who, str) and policy_who else None),\n"
          "            row_keys.GAZE_DROP_FRAME_WHO: (\n"
          "                frame_who if isinstance(frame_who, str) and frame_who else None),\n",
          "", 1),
         ("        self.dropping = dropping\n",
          "        if isinstance(policy_who, str) and policy_who:\n"
          "            row[row_keys.GAZE_DROP_POLICY_WHO] = policy_who\n"
          "        if isinstance(frame_who, str) and frame_who:\n"
          "            row[row_keys.GAZE_DROP_FRAME_WHO] = frame_who\n"
          "        self.dropping = dropping\n", 1)],
        "tests/rules/test_body_gaze_relay.py::"
        "test_both_whos_are_PRESENT_AND_NULL_and_never_an_absent_key",
    ),
    "M7-a-blind-poll-read-as-a-drop": (
        "brain/src/brain/body/gaze_relay.py",
        [("        offered = passed + refused\n"
          "        if offered <= 0:\n"
          "            self.blind_polls += 1\n"
          "            return None\n",
          "        offered = passed + refused\n"
          "        if False:  # red arm M7: the free zero read as a state\n"
          "            self.blind_polls += 1\n"
          "            return None\n", 1)],
        "tests/rules/test_body_gaze_relay.py::"
        "test_a_poll_that_offered_the_policy_nothing_is_not_a_drop",
    ),
    "M8-phase-key-omitted-when-null": (
        "body/src/body/motion/gaze.py",
        [('            "attention": {\n'
          '                "phase": self._waiting_phase(),\n',
          '            "attention": {\n'
          '                **({"phase": p} if (p := self._waiting_phase()) else {}),\n',
          1)],
        "tests/body/motion/test_gaze_consumer.py::"
        "test_the_attention_phase_is_on_the_snapshot_in_EVERY_PHASE_as_null_not_absent",
    ),
    "M9-the-phase-is-never-wired-at-all": (
        "body/src/body/motion/gaze.py",
        [('            "attention": {\n'
          '                "phase": self._waiting_phase(),\n'
          '                "released_at": self._released_at,\n',
          '            "attention": {\n'
          '                "phase": None,  # red arm M9: snapshot never calls it\n'
          '                "released_at": None,\n',
          1)],
        "tests/body/motion/test_gaze_consumer.py",
    ),
    "M10-the-age-is-a-second-spelling": (
        "body/src/body/motion/gaze.py",
        [('                "released_age_s": (None if (age := self._released_s()) is None\n'
          '                                   else round(age, 3)),\n',
          '                "released_age_s": (None if self._released_at is None\n'
          '                                   else round(_ms_between_or_none(\n'
          '                                       self._released_at,\n'
          '                                       self._now_iso or self._released_at\n'
          '                                   ) / 1000.0 + 0.6, 3)),\n',
          1)],
        "tests/body/motion/test_gaze_consumer.py::"
        "test_the_published_phase_and_the_published_age_are_ONE_elapsed",
    ),
    "M4-follower-made-key-agnostic": (
        "brain/src/brain/body/gaze_policy.py",
        [("        if isinstance(policy, Follow):\n"
          "            passes = policy.who is None or who == policy.who\n",
          "        if isinstance(policy, Follow):\n"
          "            passes = True  # red arm M4: the 'fix' a reader would make\n", 1)],
        "tests/rules/test_social_gaze_promotion.py",
    ),
}


def _assert_worktree() -> None:
    """Every package resolves INSIDE this worktree, or nothing below measures it."""
    probe = (
        "import sys, brain, perception, body, mind\n"
        "for m in (brain, perception, body, mind):\n"
        "    assert m.__file__.startswith(sys.argv[1]), (m.__name__, m.__file__)\n"
        "print('worktree guard ok:', sys.argv[1])"
    )
    out = subprocess.run([PY, "-c", probe, str(WT)],
                         cwd=str(WT), env=ENV, capture_output=True, text=True)
    print(out.stdout.strip() or out.stderr.strip(), flush=True)
    assert out.returncode == 0, "the worktree guard failed; every arm is void"


def main(name: str) -> int:
    _assert_worktree()
    rel, edits, nodeid = MUTANTS[name]
    path = WT / rel
    before = path.read_bytes()
    text = before.decode()
    for anchor, repl, expect in edits:
        found = text.count(anchor)
        print(f"[{name}] anchor count {found} (expected {expect}) for "
              f"{anchor.strip()[:72]!r}", flush=True)
        assert found == expect, f"anchor is not unique: {found} != {expect}"
        text = text.replace(anchor, repl)
    assert text != before.decode(), "the mutation changed nothing"
    path.write_bytes(text.encode())
    # The .pyc trap: same-second, same-length writes serve stale bytecode.
    for pyc in (path.parent / "__pycache__").glob(f"{path.stem}.*.pyc"):
        pyc.unlink()
    try:
        out = subprocess.run(
            [PY, "-m", "pytest", nodeid, "-q", "--tb=long", "-p", "no:randomly"],
            cwd=str(WT), env=ENV, capture_output=True, text=True)
        print(f"----- {name}: pytest exit {out.returncode} -----", flush=True)
        print(out.stdout[-9000:])
        if out.stderr.strip():
            print("--- stderr ---")
            print(out.stderr[-2000:])
    finally:
        path.write_bytes(before)
        for pyc in (path.parent / "__pycache__").glob(f"{path.stem}.*.pyc"):
            pyc.unlink()
    after = path.read_bytes()
    print(f"[{name}] restored: bytes equal = {after == before}, "
          f"sha256 {hashlib.sha256(after).hexdigest()[:16]} "
          f"(snapshot {hashlib.sha256(before).hexdigest()[:16]})")
    assert after == before, "THE FILE DID NOT COME BACK BYTE-IDENTICAL"
    return out.returncode


if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] in ("--list", "-h", "--help"):
        print(f"worktree: {WT}")
        for key in MUTANTS:
            print(" ", key)
        sys.exit(2)
    #: EXIT 0 WHEN THE MUTANT WAS CAUGHT, which is the verdict a chainer wants:
    #: pytest failing is this harness succeeding.
    #: AND A CRASH IS NOT A SURVIVING MUTANT. Exit 2, loudly: an anchor that
    #: no longer matches reports "the test did not fail" under a naive
    #: convention, which reads as a HOLE in the suite and is the opposite of
    #: the truth.
    try:
        caught = main(sys.argv[1]) != 0
    except Exception as exc:  # noqa: BLE001 - the harness's own verdict
        print(f"HARNESS ERROR (not a verdict about the suite): "
              f"{type(exc).__name__}: {exc}")
        sys.exit(2)
    print("CAUGHT" if caught else "SURVIVED -- a hole")
    sys.exit(0 if caught else 1)
