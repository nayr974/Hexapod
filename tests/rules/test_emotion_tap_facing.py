"""TASK 167: the reply's own emotion tag may not aim the head mid-conversation.

**THE FAULT.** `v2.build_emotion` has TWO production callers and task 164
guarded one. `social/bid.py:511` is an initiated act, through
`perform.perform`, and 164 threaded `facing` to it. `body/emotion.py:503` is
`EmotionTap` — task 40 Part F's `[EMOTION:<tag>]`, parsed out of the reply's
own delta text and emitted on the voice socket anchored to spoken offsets —
and it passed nothing, so every frame it has ever sent carried no `facing` key
at all, which on the wire means the full animation with both head-aiming
channels live. Live confirmation from the robot's own `/status` (gx10-1,
2026-10-14T00:0xZ): `motion.emotion.applied` 326, `facing_off` **0** — the
body's withholding has never once engaged.

**WHY THE WALK IN 164 COULD NOT SEE IT.** 164's pin walks every production
`.initiate(` caller. That is a correct census of the ACT path and the wrong
population for the frame: the writer census for an emotion frame is every call
that reaches `build_emotion`, and that set has two members. CLAUDE.md's "a
guard written on one path is checked against EVERY path that can write the
same row", with a frame type in place of the row. The pin here is that census,
with no exceptions.

**WHAT THIS FILE DOES NOT CLAIM.** It does not claim to explain Ryan's 23:42Z
report. The emotion is exonerated for the lurch on three independent grounds
(results 167 §0): the `body.emotion` row is 1.430 s AFTER the head's
excursion, `happy`'s head pull is chin-UP (`emotion_specs.py:296`, `-0.55`,
and `:251`'s own comment spells the convention `-pitch = up`), and `happy`
carries no `CH_HEAD_YAW` pull at all while the excursion had 25-55 deg of yaw.
What the fix stops is a reply's animation AIMING the head, which the spec's own
comment says it was built to do: *"weight 2.0 to dominate gaze tracking"*.
"""

from __future__ import annotations

import ast
import pathlib

import pytest
from brain.body import emotion as tap_mod
from brain.body.v2 import build_emotion
from brain.social import rows as social_rows
from brain.social import scene as scene_mod
from brain.store import Store

REPO = pathlib.Path(__file__).resolve().parents[2]
SESSION = "reachy"

#: The production packages. A call under `tests/` may legitimately omit the
#: argument; including them would make the pin fail for the wrong reason.
PRODUCTION = ("brain/src", "mind/src", "perception/src", "body/src")


@pytest.fixture()
def store(tmp_path):
    return Store.open(tmp_path / "hexapod.db")


class _Sink:
    """The downstream the tap writes to: records every frame, as the hub would."""

    def __init__(self) -> None:
        self.frames: list[tuple[str, dict]] = []

    def __call__(self, session_id: str, frame: dict) -> None:
        self.frames.append((session_id, frame))

    @property
    def emotions(self) -> list[dict]:
        return [f for _s, f in self.frames if f.get("type") == "emotion"]


def _scene_row(store, *, runs_in_flight: int) -> dict:
    """`state.social.scene`, by the writer's own constructors.

    `conversation_block` DERIVES the state, so neither arm types the word the
    reading branches on — which is the whole reason `scene.in_conversation`
    reads the row rather than re-deriving the verdict.
    """
    row = scene_mod.scene_row(
        people=[scene_mod.scene_person(
            who="id:Ryan", identity=social_rows.IDENTITY_NAMED, since_s=30.0,
            bearing_deg=4.0, attentive=True, attentive_since_s=12.0,
            absence_before_s=None)],
        conversation=scene_mod.conversation_block(
            runs_in_flight=runs_in_flight, speaking=False, onset_busy=False,
            since_last_turn_end_s=1.0, muted=False),
        ts="2026-10-14T00:00:00.000Z")
    store.set("state", social_rows.SCENE_STATE, {"json": row},
              writer=scene_mod.WRITER)
    return row


def _tap(sink, store=None):
    """The real tap, with the real reader bound exactly as the ONE
    `emotion_tap(` call in `app.py` binds it (grep the call).
    """
    kw = {}
    if store is not None:
        kw["in_conversation"] = lambda: scene_mod.in_conversation(store)
    return tap_mod.emotion_tap(sink, **kw)


def _say(tap, text: str, *, run_id: str = "r-167") -> None:
    """One assistant delta carrying a tag, through the tap's own entry point."""
    tap(SESSION, {"type": "assistant_delta", "run_id": run_id, "text": text})


# ----------------------------------------------- the writer population


def _build_emotion_calls() -> list[tuple[str, int, list[str]]]:
    """Every `build_emotion(...)` call under the production packages, by AST."""
    import warnings

    found: list[tuple[str, int, list[str]]] = []
    for prefix in PRODUCTION:
        for path in sorted((REPO / prefix).rglob("*.py")):
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", SyntaxWarning)
                tree = ast.parse(path.read_text())
            for node in ast.walk(tree):
                if not isinstance(node, ast.Call):
                    continue
                func = node.func
                name = (func.attr if isinstance(func, ast.Attribute)
                        else func.id if isinstance(func, ast.Name) else "")
                if name != "build_emotion":
                    continue
                if path.name == "v2.py":
                    continue          # the definition's own module
                found.append((str(path.relative_to(REPO)), node.lineno,
                              sorted(k.arg for k in node.keywords if k.arg)))
    return found


def test_EVERY_WRITER_OF_AN_EMOTION_FRAME_PASSES_FACING():
    """**THE POPULATION IS THE FRAME'S WRITERS, NOT ONE PATH'S CALLERS.**

    164 asserted every `.initiate(` caller passed `in_conversation` and was
    green while this writer passed nothing, because `EmotionTap` reaches
    `build_emotion` without going near `initiate`. The census that answers
    "can an emotion frame leave here unguarded" is every call to the thing
    that BUILDS one.

    No exceptions: 166 proposed landing this with a declared exception for
    `emotion.py:503`, and 167 fixes that site instead, so the pin is clean.
    """
    calls = _build_emotion_calls()
    assert len(calls) >= 2, (
        f"the walk found {len(calls)} `build_emotion(` call(s) under "
        f"{PRODUCTION}: {calls}. Under two it has stopped seeing the two "
        f"writers this task is about and an empty pass would mean nothing")
    missing = [(p, n, kw) for p, n, kw in calls if "facing" not in kw]
    assert missing == [], (
        f"these writers build an emotion frame without deciding `facing`, so "
        f"the frame goes out with the key ABSENT, which the wire reads as the "
        f"full animation with both head-aiming channels live: {missing}. "
        f"All writers seen: {calls}")


def test_THE_TWO_WRITERS_ARE_THE_ACT_PATH_AND_THE_REPLY_TAP():
    """Named, so a third writer is a red and not a silent pass."""
    files = sorted({p for p, _n, _kw in _build_emotion_calls()})
    assert files == ["brain/src/brain/body/emotion.py",
                     "brain/src/brain/social/bid.py"], files


# ------------------------------------------- the tap, both ways, end to end


def test_A_TAG_DURING_A_CONVERSATION_GIVES_UP_THE_HEAD(store):
    """ARM 1: the reading says a conversation is in progress -> `facing: false`.

    Driven through the real tap (its parser, its run bookkeeping, its
    downstream) with the real reader over a writer-built scene row, so the
    only thing supplying the answer is the row `MomentTask` reads.
    """
    _scene_row(store, runs_in_flight=1)
    sink = _Sink()
    tap = _tap(sink, store)
    _say(tap, "Hey, you're back [EMOTION:happy]")

    frames = sink.emotions
    assert frames, "the tag emitted no emotion frame at all"
    assert frames[-1]["tag"] == "happy", frames[-1]
    assert frames[-1].get("facing") is False, (
        f"the reply's tag went out as {frames[-1]!r}: with no `facing: false` "
        f"the body applies the full animation, and the spec's own comment "
        f"says the pull's weight was chosen 'to dominate gaze tracking'")
    assert tap.facing_withheld == 1 and tap.facing_full == 0, tap.snapshot()
    assert tap.facing_unreadable == 0


def test_THE_SAME_TAG_AT_IDLE_KEEPS_ITS_FULL_ANIMATION(store):
    """ARM 2, and it is what stops this being a blanket flattening.

    At idle the animation is the one Ryan asked to have back, so the key is
    ABSENT — which is the wire's own way of saying today's behaviour, the
    `anchor_samples` convention, and not `facing: true` spelled out.
    """
    _scene_row(store, runs_in_flight=0)
    sink = _Sink()
    tap = _tap(sink, store)
    _say(tap, "the kettle is boiling [EMOTION:happy]")

    frames = sink.emotions
    assert frames, "no emotion frame at idle"
    assert "facing" not in frames[-1], (
        f"the idle tag carried facing={frames[-1].get('facing')!r}; absent "
        f"means the full animation on both sides of the wire, and flattening "
        f"an idle animation is the regression 0.8.10 was reverted to avoid")
    assert tap.facing_full == 1 and tap.facing_withheld == 0, tap.snapshot()


def test_NO_CALLABLE_IS_TODAYS_BEHAVIOUR_AND_SAYS_SO(store):
    """The absent-reading arm: a tap built without the callable animates in
    full. Ryan's rule (`moment.py:1802-1803`): a missing reading must fall on
    the side of ANIMATING, never of flattening."""
    sink = _Sink()
    tap = _tap(sink)                      # no store, no callable
    _say(tap, "hello [EMOTION:happy]")
    assert "facing" not in sink.emotions[-1]
    assert tap.facing_full == 1 and tap.facing_withheld == 0


def test_A_RAISING_READER_KEEPS_THE_ANIMATION_AND_IS_COUNTED(store):
    """And it is never silent: `facing_unreadable` is the only place a reader
    that is broken rather than absent can be seen."""
    sink = _Sink()

    def boom() -> bool:
        raise RuntimeError("the scene row is unreadable")

    tap = tap_mod.emotion_tap(sink, in_conversation=boom)
    _say(tap, "hello [EMOTION:happy]")
    assert "facing" not in sink.emotions[-1], "a broken reader flattened a frame"
    assert tap.facing_unreadable == 1, tap.snapshot()
    assert tap.facing_full == 1


def test_THE_COUNTERS_ARE_ON_THE_SNAPSHOT_SO_A_ZERO_CAN_BE_READ(store):
    """`facing_off` on the BODY is 0 today and cannot move on this path,
    because `build_emotion` omits the key when `facing` is true and
    `_read_facing` counts only an explicit `false`. So the brain needs its own
    count: brain-withheld against body-received is a pair that can DISAGREE,
    and a wire that lost them is invisible to either alone."""
    sink = _Sink()
    tap = _tap(sink)
    snap = tap.snapshot()
    for key in ("facing_withheld", "facing_full", "facing_unreadable"):
        assert key in snap, f"{key} is not on the surface a reader can see"


# --------------------------------------------------- the reader is shared


def test_THE_READING_HAS_ONE_SPELLER(store):
    """`scene.in_conversation` is the only place the state set is read.

    Two call sites spelling `conversation.state in CONVERSATION_ACTIVE_STATES`
    would be the two-spellings fault with the one reading the whole social
    layer shares -- which `moment.py:1782-1789` already argues against for the
    first consumer. Asserted over the production packages by AST: the set's
    name appears only where it is DEFINED and where the one reader uses it.
    """
    import warnings

    users: list[tuple[str, int]] = []
    for prefix in PRODUCTION:
        for path in sorted((REPO / prefix).rglob("*.py")):
            text = path.read_text()
            if "CONVERSATION_ACTIVE_STATES" not in text:
                continue
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", SyntaxWarning)
                tree = ast.parse(text)
            for node in ast.walk(tree):
                if (isinstance(node, ast.Attribute)
                        and node.attr == "CONVERSATION_ACTIVE_STATES") or (
                        isinstance(node, ast.Name)
                        and node.id == "CONVERSATION_ACTIVE_STATES"):
                    users.append((str(path.relative_to(REPO)), node.lineno))
    files = sorted({p for p, _n in users})
    assert files == ["brain/src/brain/social/moment.py",
                     "brain/src/brain/social/rows.py",
                     "brain/src/brain/social/scene.py"], (
        f"the state set is read in {files}; it is DEFINED in rows.py, read by "
        f"the shared helper in scene.py and by the tick that already has the "
        f"row in hand. A fourth file is a second speller")


def test_THE_READER_IS_PERMISSIVE_ON_AN_UNREADABLE_ROW(store):
    """Absent row, malformed row, missing conversation block: all NOT a
    conversation, which animates in full. The failure falls on the side Ryan
    asked for."""
    assert scene_mod.in_conversation(store) is False       # no row at all
    store.set("state", social_rows.SCENE_STATE, {"json": "not a dict"},
              writer=scene_mod.WRITER)
    assert scene_mod.in_conversation(store) is False
    store.set("state", social_rows.SCENE_STATE, {"json": {"people": []}},
              writer=scene_mod.WRITER)
    assert scene_mod.in_conversation(store) is False
    #: AND THE POSITIVE CONTROL, or the three above are an empty instrument.
    _scene_row(store, runs_in_flight=1)
    assert scene_mod.in_conversation(store) is True


# ------------------------------------------------ the production wiring


def test_APP_PY_BUILDS_THE_TAP_WITH_THE_READING():
    """The construction, by AST: a fix nothing wires is the fault 164 just paid.

    `in_conversation` must be passed at the one `emotion_tap(` call in
    `app.py`, and the value must be the brain's own bound reader rather than a
    literal — a `True` or `False` here would be the boot's answer for ever.
    """
    tree = ast.parse((REPO / "brain/src/brain/app.py").read_text())
    sites = [n for n in ast.walk(tree)
             if isinstance(n, ast.Call)
             and isinstance(n.func, ast.Attribute)
             and n.func.attr == "emotion_tap"]
    assert len(sites) == 1, f"{len(sites)} `emotion_tap(` calls in app.py"
    kwargs = {k.arg: k.value for k in sites[0].keywords if k.arg}
    assert "in_conversation" in kwargs, (
        f"app.py builds the tap without the reading ({sorted(kwargs)}), so "
        f"every reply's tag animates in full on the live robot")
    value = kwargs["in_conversation"]
    assert not isinstance(value, ast.Constant), (
        "the reading is a literal, so it is the boot's answer for ever")


def test_build_emotion_OMITS_THE_KEY_WHEN_IT_IS_TRUE():
    """Why the body's `facing_off` cannot move until this task lands.

    `build_emotion` leaves `facing` OUT when true (the `anchor_samples`
    pattern), and the body's `_read_facing` counts only an explicit `false`.
    So on the tap's path the key was structurally absent and `facing_off`'s 0
    over 326 applied frames was a true zero answering a different question --
    gx10-1's finding, pinned here so the after-read is not taken against an
    instrument that cannot move.
    """
    assert "facing" not in build_emotion("happy", 0.5)
    assert "facing" not in build_emotion("happy", 0.5, facing=True)
    assert build_emotion("happy", 0.5, facing=False)["facing"] is False


# ------------------- step 5: the tap's own frame, all the way to the head
#
# 164's magnitude arm ran the body header's sweep with the flag set by hand.
# This runs it with the flag set by THE TAP, from a `[EMOTION:happy]` delta on
# a run, through `build_emotion`, through the body's wire parse, into the real
# integrator — so the only input is a reply's text and a scene row.


def _through_the_body(frame: dict, face_yaw_deg: float, face_pitch_deg: float):
    """The brain's frame -> the body's parse -> the real integrator.

    Returns the worst `|head - face|` on each facing channel over the header's
    own 6 s window, by the same method `body/__init__.py:32-38` records.
    """
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "efr", REPO / "tests/body/motion/test_emotion_full_range.py")
    efr = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(efr)

    from body.motion.consumer import MotionFrames

    class _Recorder:
        def __init__(self) -> None:
            self.bumps: list[tuple[str, float, bool]] = []

        def queue_emotion(self, emotion_name, delta=0.8, *, facing=True):
            self.bumps.append((emotion_name, delta, facing))

        def queue_emotion_clear(self) -> None:
            raise AssertionError("a tag frame must not clear the emotion")

    recorder = _Recorder()
    frames = MotionFrames(manager=recorder)
    assert frames.handle(frame) is True, f"the body refused {frame!r}"
    name, _delta, facing = recorder.bumps[0]
    return efr._track(name, face_yaw_deg, face_pitch_deg, facing=facing), frames


@pytest.mark.parametrize("runs_in_flight,withheld", [(1, True), (0, False)])
def test_STEP_5_THE_SWEEP_WITH_THE_FLAG_SET_BY_THE_TAP(store, runs_in_flight,
                                                       withheld):
    """A reply's tag, and the head it would command, at the 60/15 bearing.

    The header's own method: real integrator at 47 Hz, head seeded ON the
    face, worst over 6 s. The two arms differ only in the scene row, which is
    the point — nothing in this test sets `facing`.
    """
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "efr", REPO / "tests/body/motion/test_emotion_full_range.py")
    efr = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(efr)

    _scene_row(store, runs_in_flight=runs_in_flight)
    sink = _Sink()
    tap = _tap(sink, store)
    _say(tap, "Hey, you're back [EMOTION:happy]")
    frame = sink.emotions[-1]
    assert (frame.get("facing") is False) is withheld, frame

    (yaw, pitch), body = _through_the_body(frame, 60.0, 15.0)
    floor_yaw, floor_pitch = efr._track("confused", 60.0, 15.0, facing=False)

    if withheld:
        #: EVERY ROW ON THE NO-RULES FLOOR, which is 164's own finding: the
        #: channel is GIVEN UP, not rationed. `confused` carries no motion
        #: rules, so its row is what remains with the emotion contributing
        #: nothing to the two facing channels.
        assert yaw == pytest.approx(floor_yaw, rel=1e-3), (
            f"head yaw held {yaw:.4f} deg against the floor's {floor_yaw:.4f}: "
            f"the reply's tag is still aiming the head during a conversation")
        assert pitch == pytest.approx(floor_pitch, rel=1e-3), (
            f"head pitch held {pitch:.4f} deg against {floor_pitch:.4f}")
        assert body.emotion.facing_off == 1, (
            f"facing_off={body.emotion.facing_off}: the body did not see the "
            f"brain's `false`, which is the counter gx10-1 reads after the "
            f"publish and the one that must MOVE")
    else:
        #: AND AT IDLE THE ANIMATION IS INTACT -- `happy`'s chin-UP is 31.60
        #: deg of pitch at this bearing, which is the behaviour Ryan asked to
        #: have back and which this task must not flatten.
        assert pitch > 10.0 * floor_pitch, (
            f"the idle animation's pitch is {pitch:.2f} deg against a floor of "
            f"{floor_pitch:.2f}: a tag at idle has been flattened, which is "
            f"the 0.8.9 regression under a new name")
        assert body.emotion.facing_off == 0


# ------------- step 2: is the row ACTIVE at a presence-trigger reply's first tag?
#
# The brief says measure the row before widening the clause, and the row lives
# in the brain's store on gx10-1 — a box this one never touches. So the
# question is reduced to one the WRITER can answer here, which is stronger than
# a single live sample anyway: a reply's first tag is emitted while that
# reply's own run is in flight, so the question "is the row active then" is
# "does a run in flight make it active", and `conversation_block` decides that
# by itself. Enumerated over its whole reachable input space below, not argued.


def test_STEP_2_A_REPLY_IN_FLIGHT_MAKES_THE_ROW_ACTIVE_BY_THE_WRITERS_OWN_RULE():
    """Every reachable input with a run in flight or audio out is ACTIVE.

    `conversation_block` derives `state` from `runs_in_flight`, `speaking` and
    `onset_busy` and nothing else, so its reachable set is 2x2x2 and can be
    enumerated whole. The tap's first tag goes out on an `assistant_delta` of
    a run that is PENDING or STREAMING — non-terminal, so
    `_runs_in_flight` counts it (`console/api.py:2233-2244`, the latest state
    per `run_id`, the quiet gate's own shape) — and `RUNS_WINDOW_S` is 900 s,
    far longer than a reply, so the window cannot be what excludes it.

    **SO THE SECOND CLAUSE THE BRIEF OFFERS IS NOT NEEDED**, and is not added:
    the reading already covers a reply to him at its first tag. Widening to
    "a run is speaking to a present person" would have been a guess, and
    `rows.py:101-108`'s warning about a fifth state becoming active by
    derivation is the reason not to touch this set on an assumption.
    """
    active = {social_rows.CONVERSATION_SPEAKING, social_rows.CONVERSATION_TO_ROBOT}
    seen: set[tuple[int, bool, bool, str]] = set()
    for runs in (0, 1):
        for speaking in (True, False):
            for onset in (True, False):
                state = scene_mod.conversation_block(
                    runs_in_flight=runs, speaking=speaking, onset_busy=onset,
                    since_last_turn_end_s=None, muted=False)["state"]
                seen.add((runs, speaking, onset, state))
                if runs or speaking or onset:
                    assert state in active, (
                        f"runs={runs} speaking={speaking} onset={onset} gives "
                        f"{state!r}, which is not an active state: a reply's "
                        f"own tag would animate the head in full")
                    assert state in social_rows.CONVERSATION_ACTIVE_STATES
                else:
                    assert state == social_rows.CONVERSATION_IDLE
    assert len(seen) == 8, seen
    #: THE WINDOW CANNOT EXCLUDE A REPLY, read from the constant rather than
    #: assumed: 900 s against a reply of seconds.
    assert scene_mod.SceneTask.RUNS_WINDOW_S >= 60, scene_mod.SceneTask.RUNS_WINDOW_S
