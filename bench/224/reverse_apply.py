"""224's arms, driven RED against the pre-224 tree. The EIGHTH hand copy.

(`tools/reverse_apply.py` is task 199; seven copies exist and this is the
eighth, which is the argument for 199 and not an excuse to skip the arm.)

**A FIX'S TEST REPRODUCES THE DEFECT ON THE PRE-FIX CODE** (CLAUDE.md,
2026-10-03): a mutation audit shows a regression would be caught and never
that the fault was ever real. Brief 224 step 3 asks for exactly this --
"reverse-apply reproduces the live defect (passed 0, dropped > 0 under
`Follow('anon:…')`)".

**THE FIX HAS TWO HALVES AND EACH IS DRIVEN ALONE**, because a single arm that
reverts everything cannot tell a load-bearing change from a passenger:

  * the WRITER (`perception/gaze.py`) putting the roster key on the frame;
  * the READER (`brain/body/gaze_policy.py`) preferring it in `frame_who`.

Reverting either one alone must redden the follow arms, and the harness says
which. The pose-row latch (step 6) is a third, independent arm.

**ONE ARM IS A CONTROL THAT MUST STAY GREEN ON BOTH TREES**: a frame for one
`anon:` person under a `Follow` naming another is dropped before AND after
224, because the fix is the frame and not a looser matcher. An arm that goes
red on the pre-224 tree for THAT would mean the flip had cost the refusal.
"""

from __future__ import annotations

import os
import subprocess
import sys
import types
from pathlib import Path

BASE = "origin/main"
_args: list[str] = []
_rest = list(sys.argv[1:])
while _rest:
    _a = _rest.pop(0)
    if _a == "--base":
        BASE = _rest.pop(0) if _rest else sys.exit("--base needs a ref")
    elif not _a.startswith("--"):
        _args.append(_a)
REPO = Path(_args[0]).resolve() if _args else Path(__file__).resolve().parents[2]
assert (REPO / "pyproject.toml").is_file(), f"not a repo root: {REPO}"
PY_EXE = REPO / ".venv/bin/python"
assert PY_EXE.is_file(), f"no interpreter at {PY_EXE}"

WRITER = "perception/src/perception/gaze.py"
MIRROR = "brain/src/brain/body/v2.py"
READER = "brain/src/brain/body/gaze_policy.py"
RELAY = "brain/src/brain/body/gaze_relay.py"

T_POL = "tests/rules/test_social_gaze_policy.py"
T_PER = "tests/rules/test_perception_gaze.py"
T_GLA = "tests/rules/test_social_gaze_arrival_glance.py"
T_POSE = "tests/rules/test_pose_row_carries_the_look.py"

#: The follow seam itself: these need the key on the frame AND read from it.
FOLLOW_ARMS = [
    f"{T_POL}::test_an_unnamed_person_is_followed_once_the_frame_carries_the_roster_key",
    f"{T_POL}::test_the_bottom_rung_is_carried_too_and_is_not_the_wire_integer",
    f"{T_GLA}::test_BOTH_MINTED_SPACES_COUNT_AND_NOTHING_ELSE_DOES",
    f"{T_GLA}::test_THE_ANON_MEMBER_IS_SEEN_TO_BE_LOAD_BEARING",
]
#: The frame's own shape, which only the two builders can satisfy.
BUILDER_ARMS = [
    f"{T_PER}::test_the_builders_produce_the_same_frames_the_brains_own_builders_do",
    f"{T_POL}::test_a_frame_from_an_older_perception_still_reads_by_the_old_ladder",
    f"{T_POL}::test_a_null_who_from_a_keyed_producer_is_not_rewritten_into_a_label_key",
]
#: Step 6, independent of the frame: the latch that outlived its policy.
POSE_ARMS = [
    f"{T_POSE}::test_A_POLICY_THAT_HAS_PUSHED_NOTHING_DOES_NOT_REPORT_THE_LAST_ONES_STAMP",
    f"{T_POSE}::test_THE_RELAYS_OWN_METHOD_HAS_THE_SHAPE_THE_DOUBLE_ABOVE_RETURNS",
]
#: Predate 224 (or must hold on both trees) and must stay green under every
#: arm below, or a restore that reddens everything scores as a reproduction
#: while really measuring that the tree is broken.
OLD = [
    f"{T_POL}::test_a_frame_for_another_anon_person_is_still_dropped",
    f"{T_POL}::test_a_follow_on_the_roster_key_relays_the_face_it_names",
    f"{T_GLA}::test_A_NEW_PERSON_UNDER_EXPLORE_IS_GLANCED_AT_ON_THE_FIRST_FRAME",
    f"{T_GLA}::test_A_SLEEPING_ROBOT_DOES_NOT_GLANCE_AND_SAYS_SO",
]

WHOLE = [
    ("1  THE READER ALONE: the key is on the frame and `frame_who` ignores it",
     [READER], ["grep", "-c", 'frame.get("who")'], FOLLOW_ARMS),
    ("2  THE WRITER ALONE: the reader prefers a key no frame carries",
     [WRITER, MIRROR], ["grep", "-c", '"who": who'],
     FOLLOW_ARMS + BUILDER_ARMS),
    ("3  THE POSE LATCH (step 6), independent of the frame",
     [RELAY], ["grep", "-c", "live_kind"], POSE_ARMS),
]


def sh(args: list[str], cwd: Path = REPO) -> str:
    return subprocess.run(args, cwd=cwd, capture_output=True, text=True).stdout


def diff_of(paths: list[str]) -> str:
    return sh(["git", "diff", "--", *paths])


def drop_pyc(path: str) -> None:
    """A mutant that keeps the file's LENGTH and lands in the same second runs
    the PREVIOUS compile (CPython validates a .pyc on mtime in whole seconds
    and source size), so the cache is dropped and the mtime pushed forward."""
    src = REPO / path
    cache = src.parent / "__pycache__"
    if cache.is_dir():
        for f in cache.glob(f"{src.stem}.*.pyc"):
            f.unlink()
    st = src.stat()
    os.utime(src, (st.st_atime, st.st_mtime + 2))


def run(nodes: list[str]) -> tuple[int, str]:
    out = subprocess.run(
        [str(PY_EXE), "-m", "pytest", *nodes, "--tb=line", "-p", "no:randomly"],
        cwd=REPO, capture_output=True, text=True)
    return out.returncode, out.stdout + out.stderr


def summary(text: str) -> str:
    for line in reversed(text.splitlines()):
        if " passed" in line or " failed" in line or " error" in line:
            return line.strip()
    return "(NO SUMMARY LINE -- the -q doubling, or the run died)"


def probe_pre224_cannot_name_an_unrecognised_person() -> bool:
    """**THE BRIEF'S OWN SENTENCE, OBSERVED**, not inferred from a red suite.

    The pre-224 `frame_who` is loaded as its own module and driven against a
    REAL post-224 frame from perception's builder. Returns True only when both
    halves are seen:

      * the pre-224 reader answers `track:7` for a frame whose roster key is
        `anon:1b7ef7` -- the namespace mismatch that dropped every frame;
      * the pre-224 writer has no `who` parameter at all, so the key could not
        have been put on the frame even if the reader had wanted it.

    A probe whose halves disagree has measured nothing.
    """
    import perception.gaze as live_writer

    frame = live_writer.build_target(
        yaw_deg=-4.0, pitch_deg=1.0, frame_ts="a", ts="b", ttl_ms=400,
        track_id=7, label=None, who="anon:1b7ef7")
    assert frame.get("who") == "anon:1b7ef7", frame

    src = sh(["git", "show", f"{BASE}:{READER}"])
    assert src, f"could not read {BASE}:{READER}"
    name = "gaze_policy_pre224"
    mod = types.ModuleType(name)
    mod.__file__ = str(REPO / READER)
    mod.__package__ = "brain.body"
    #: REGISTERED WHILE IT EXECUTES, AND ONLY WHILE. `@dataclass` resolves
    #: `sys.modules[cls.__module__].__dict__` to read annotations, so a module
    #: exec'd outside `sys.modules` dies at the first frozen dataclass with an
    #: AttributeError about NoneType -- which looks like the old source being
    #: broken rather than the probe's own wiring. It is removed in the
    #: `finally` so nothing else in this process can see the old reader under
    #: any name.
    sys.modules[name] = mod
    try:
        exec(compile(src, str(REPO / READER), "exec"), mod.__dict__)  # noqa: S102
        answered = mod.frame_who(frame)
    finally:
        sys.modules.pop(name, None)

    writer_src = sh(["git", "show", f"{BASE}:{WRITER}"])
    assert writer_src, f"could not read {BASE}:{WRITER}"
    sig_has_who = "    who: str | None = None,\n" in writer_src

    print(f"  PRE-224 frame_who(frame with who='anon:1b7ef7') -> {answered!r}")
    print(f"  PRE-224 build_target declares a `who` parameter: {sig_has_who}")
    ok = answered == "track:7" and not sig_has_who
    print("  REPRODUCES: a Follow('anon:1b7ef7') compares its key against "
          "'track:7' and drops every frame, and the writer could not have "
          "helped it" if ok else
          "  ^^ the probe did not reproduce: one half did not happen, so it "
          "has measured nothing")
    return ok


print("=" * 78)
print("CONTROL: the arms that predate 224 (and the refusal), on the POST tree")
print("=" * 78)
_code, _out = run(OLD)
print(f"  {'PASS' if _code == 0 else 'RED '}  {summary(_out)}")
if _code != 0:
    print(_out[-2000:])
    sys.exit("224 broke something that predates it; nothing below would mean anything")

print()
print("=" * 78)
print(f"PRECONDITION: the {BASE} blobs must DIFFER from the working files")
print("=" * 78)
for _label, paths, _cmd, _nodes in WHOLE:
    for path in paths:
        head, live = sh(["git", "show", f"{BASE}:{path}"]), (REPO / path).read_text()
        assert head != live, f"{path}: {BASE} and the working tree are identical"
        print(f"  differs  {path}  ({BASE} {len(head)} bytes, working {len(live)})")

print()
print("=" * 78)
print("BASELINE: every arm's tests on the POST-224 tree, which must be green")
print("=" * 78)
_all = sorted({n for _l, _p, _c, nodes in WHOLE for n in nodes})
code, out = run(_all)
print(f"  {'PASS' if code == 0 else 'RED '}  {summary(out)}")
if code != 0:
    print(out[-3000:])
    sys.exit("a failing baseline proves nothing and looks like proving everything")

still_green = 0
print()
print("=" * 78)
print("THE PROBE: can the PRE-224 reader name an unrecognised person at all?")
print("=" * 78)
if not probe_pre224_cannot_name_an_unrecognised_person():
    still_green += 1

print()
print("=" * 78)
print(f"WHOLE-FILE ARMS: the PRE-224 source ({BASE}) restored as a SET")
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
    print(f"  sanity `{' '.join(cmd)}` over the set  post-224 {before}  ->  pre-224 {after}")
    try:
        assert before != after, (
            "THE SWITCH DID NOT SWITCH: both sides read the same, which is "
            "178's honest count of the wrong tree. The run stops rather than "
            "print +0.")
        code, out = run(nodes)
        print(f"  {'REPRODUCED' if code != 0 else 'STILL GREEN'}  {summary(out)}")
        if code == 0:
            still_green += 1
            print("  ^^ the arm did not reproduce: the tests do not pin what "
                  "they claim")
        else:
            reds = [ln for ln in out.splitlines() if ln.startswith(("FAILED", "ERROR"))]
            for line in reds[:8]:
                print(f"    {line}")
            if len(reds) > 8:
                print(f"    ... and {len(reds) - 8} more")
            #: **A COLLECTION ERROR IS NOT A REPRODUCTION.** 209's deleted arm
            #: 0 scored twenty `ERROR: not found` lines as one, so the
            #: distinction is printed rather than left to a reader.
            errors = [ln for ln in reds if ln.startswith("ERROR")]
            if errors and not [ln for ln in reds if ln.startswith("FAILED")]:
                still_green += 1
                print("  ^^ EVERY red is a collection ERROR and none is a "
                      "FAILED: this arm measured pytest's inability to "
                      "collect, not the defect. It does not count.")
            #: AND THE REFUSAL MUST SURVIVE THE REVERT: the control arms are
            #: re-run on the PRE tree, because an arm that reddens everything
            #: has measured a broken tree and not this fix.
            ccode, cout = run(OLD)
            print(f"  control on the PRE tree: "
                  f"{'still green' if ccode == 0 else 'ALSO RED'}  {summary(cout)}")
            if ccode != 0:
                still_green += 1
                print("  ^^ the controls went red too, so this arm's reds say "
                      "nothing about 224. It does not count.")
    finally:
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
n = len(WHOLE) + 1
print(f"{n} arm(s), {n - still_green} reproduced, {still_green} still green")
print("=" * 78)
sys.exit(1 if still_green else 0)
