"""Task 38 Part B.3: `[LOOK:<ref>]` resolved into one `look_at` frame.

The three things that could be wrong and would be silent:

  * the tag never reaching the resolver because it arrived split across two
    deltas -- the exact fault contract 4.3 records for `[EMOTION:`, where a
    split tag matched neither strip and "the robot said 'EMOTION focused' out
    loud, three times in one reply";
  * the brain commanding a look the app it replaces would have refused, by
    forgetting the Pi's own `bearing_conf` floor;
  * the deployed app's delta text changing, which would break the way back
    from this whole slice.

Each has its own test and each of those has its seen-to-fail beside it.

WHAT NEEDS THE ROBOT AND IS NOT HERE: that the head actually turns. Task 38
Part F reads that from the shell's `pose` frames after a `[LOOK:shelf]`. This
file proves the brain emits a conformant frame with the right bearing; it
proves nothing about a motor.
"""

from __future__ import annotations

import json
import pathlib

import jsonschema
import pytest
from brain.body import v2
from brain.body.look import (
    LOOK_AT_PERSONS,
    LOOK_HOLD_MS,
    LOOK_MIN_BEARING_CONF,
    LookAtTap,
    look_at_for,
)
from brain.console import perception_views as pv
from brain.store import Store

REPO = pathlib.Path(__file__).resolve().parents[2]
V2_SCHEMA = json.loads(
    (REPO / "docs" / "contracts" / "body-protocol-v2.schema.json").read_text("utf-8")
)

PID = "450ed9"
NOW = "2026-09-12T21:22:48.784Z"


@pytest.fixture()
def store(tmp_path):
    """Task 31's objects and task 32's person, in the shapes the live store
    really has them (transcribed in `tests/contract/test_console_perception_views.py`,
    which read them off a read-only copy on 2026-09-12).

    `lamp` is this file's addition and is the only invented row: something
    under the Pi's 0.25 `bearing_conf` floor has to exist for the floor to be
    seen doing anything.
    """
    store = Store.open(tmp_path / "hexapod.db")
    for key, label, yaw, conf in (
        ("obj:shelf:156", "shelf", -0.6596, 0.9896),
        ("obj:desk:9", "desk", -0.5710, 0.7749),
        ("obj:lamp:1", "lamp", 0.2000, 0.1000),
    ):
        store.set("entities", key, {
            "kind": "object", "label": label, "yaw": yaw, "frame": "head_camera",
            "last_seen": NOW, "confidence": conf, "source": "head",
        }, writer="perception.objects")
    store.set("entities", f"anon:{PID}", {
        "kind": "person", "label": "Ryan", "face_person_id": PID, "yaw": -0.3493,
        "frame": "head_camera", "last_seen": NOW, "confidence": 1.0,
        "source": "head",
    }, writer="perception.persons")
    store.set("state", "room_now", {"json": {
        "ts": NOW, "camera_ok": True, "camera": "ok", "people": 1, "unknowns": 0,
        "names": ["Ryan"], "n_present": 1, "last_present_ts": NOW,
        "camera_dark_s": 0.0, "camera_frozen_s": 0.0, "frame_age_s": 0.0,
        "last_frame_ts": NOW, "gaze": {}, "identity_states": {},
        "roster_frame": "head_camera", "lighting": {"class": "normal", "mean": 0.39},
        "roster": [{
            "key": "id:Ryan", "identity": "Ryan", "pid": PID, "status": "known",
            "attentive": True, "last_seen": NOW, "last_seen_age_s": 0.4,
            "present_s": 597.5, "in_view": True, "entered": True,
            "confidence": 0.7046, "persistence": 1.0, "bearing_rad": -0.1026,
            "bearing_deg": -5.88, "frame": "head_camera",
        }],
        "objects": [{"key": "obj:shelf:156", "label": "shelf", "confidence": 0.9896,
                     "bearing_rad": -0.6596, "bearing_deg": -37.79}],
        "events": [], "gist": None, "writer": "perception.room",
    }}, writer="perception.room")
    return store


def _valid(frame):
    jsonschema.Draft202012Validator(V2_SCHEMA).validate(frame)
    defs = V2_SCHEMA["$defs"]
    jsonschema.Draft202012Validator(
        {**defs[frame["type"]], "$defs": defs}
    ).validate(frame)
    missing = [f for f in defs[frame["type"]].get("x-emitter-required", ())
               if f not in frame]
    assert not missing, missing
    return frame


class _Downstream:
    """The broadcast the tap wraps: every frame, in order, with its session."""

    def __init__(self) -> None:
        self.frames: list[tuple[str, dict]] = []

    def __call__(self, session_id: str, frame: dict) -> None:
        self.frames.append((session_id, frame))

    def of(self, kind: str) -> list[dict]:
        return [f for _, f in self.frames if f.get("type") == kind]


def _delta(run_id: str, seq: int, text: str) -> dict:
    return {"type": "assistant_delta", "run_id": run_id, "seq": seq, "text": text}


# =====================================================================
# 1. the resolve
# =====================================================================


def test_an_object_resolves_to_a_conformant_look_at(store):
    frame = look_at_for(store, "shelf")
    assert frame is not None
    _valid(frame)
    assert frame["kind"] == "object"
    assert frame["label"] == "shelf"
    assert frame["hold_ms"] == LOOK_HOLD_MS
    assert frame["pitch_deg"] == 0.0
    # the SAME bearing the route serves the Pi today, not a second derivation
    answer = pv.object_bearing(store, "shelf", persons=False)
    assert frame["yaw_deg"] == answer["yaw_deg"]


def test_a_ref_nothing_knows_about_produces_no_frame(store):
    """None means "say nothing", never "say zero".

    A `look_at` at yaw 0 is a command to face straight ahead, which is not
    what "I do not know where that is" means -- and on `found: false` the
    deployed app falls through to its own live wide-attention selector, which
    is the behaviour that must be left alone (results 36 G.5 item 2).
    """
    assert look_at_for(store, "unicorn") is None
    assert look_at_for(store, "") is None
    assert look_at_for(store, None) is None


def test_the_pis_own_confidence_floor_is_applied(store):
    """SEEN TO FAIL, with the pair either side of the floor.

    `core_tools._try_object_look` refuses the turn when `yaw_deg is None or
    bearing_conf < 0.25`. If the brain did not apply it, `[LOOK:lamp]` would
    become a head turn the app being replaced would have refused -- a
    behaviour change smuggled in as a protocol change.
    """
    lamp = pv.object_bearing(store, "lamp", persons=False)
    shelf = pv.object_bearing(store, "shelf", persons=False)
    assert lamp["found"] is True                       # the route DOES answer
    assert lamp["bearing_conf"] < LOOK_MIN_BEARING_CONF <= shelf["bearing_conf"]

    assert look_at_for(store, "lamp") is None          # ... and the brain does not
    assert look_at_for(store, "shelf") is not None
    # and the floor is the thing doing it, not the ref
    assert look_at_for(store, "lamp", min_conf=0.0) is not None


def test_the_person_branch_is_off_and_is_seen_to_be_the_thing_that_is_off(store):
    """Task 35 Part H stays off, and the test shows the switch, not the silence.

    An assertion that `[LOOK:Ryan]` resolves to nothing proves nothing on its
    own -- a broken resolver would pass it. So the same call is made with the
    branch ON, where it answers `kind: person`, and OFF, where it answers
    nothing. The reason it is off is results 36 G.5 item 2: the Pi falls
    through to its own selector on `found: false` and that client is live, so
    an answer would replace a closed loop with an open one.
    """
    assert LOOK_AT_PERSONS is False
    assert look_at_for(store, "Ryan", persons=False) is None
    on = look_at_for(store, "Ryan", persons=True)
    assert on is not None and on["kind"] == "person"
    _valid(on)


# =====================================================================
# 2. the tap
# =====================================================================


def test_one_look_at_reaches_the_socket_and_the_delta_text_is_untouched(store):
    """The whole of B.3, and the constraint beside it.

    The deployed app parses `[LOOK:shelf]` out of the delta itself, so the
    bytes it receives must not change. v2's plain-text rule (contract 4.3) is
    a later slice's; this part adds a frame and removes nothing.
    """
    down = _Downstream()
    tap = LookAtTap(store, down)
    tap("reachy", _delta("r1", 0, "Look at that. [LOOK:shelf] It is new."))
    tap("reachy", {"type": "run_state", "run_id": "r1", "state": "final",
                   "reason": ""})

    looks = down.of("look_at")
    assert len(looks) == 1
    assert looks[0]["label"] == "shelf"
    _valid(looks[0])

    # the delta the body receives, byte for byte what the engine emitted
    delta = down.of("assistant_delta")[0]
    assert delta["text"] == "Look at that. [LOOK:shelf] It is new."
    # and the look follows the delta rather than displacing it
    assert [f["type"] for _, f in down.frames] == [
        "assistant_delta", "look_at", "run_state"]


def test_a_tag_split_across_two_deltas_still_resolves(store):
    """THE FAULT CLASS THIS SHAPE EXISTS FOR, with its seen-to-fail.

    Contract 4.3 and `gateway_voice/session.py:2002-2015`: on run
    `rc6c907da4b13` an `[EMOTION:` split across two deltas matched neither
    strip and was spoken as prose. The first assertion below is that neither
    half parses alone -- which is what a per-delta matcher would see -- and
    the second is that the accumulated text does.
    """
    from brain.context.emotion_tags import parse_tags

    halves = ("Over there: [LO", "OK:shelf] -- the top one.")
    assert parse_tags(halves[0])[1] == []          # SEEN TO FAIL, per delta
    assert parse_tags(halves[1])[1] == []
    assert parse_tags("".join(halves))[1] != []    # ... and together

    down = _Downstream()
    tap = LookAtTap(store, down)
    for seq, half in enumerate(halves):
        tap("reachy", _delta("r2", seq, half))
    assert [f["label"] for f in down.of("look_at")] == ["shelf"]


def test_one_look_per_run_however_many_tags_the_reply_carries(store):
    """Contract 4.11 is a ONE-SHOT look. Two tags are still one frame."""
    down = _Downstream()
    tap = LookAtTap(store, down)
    tap("reachy", _delta("r3", 0, "[LOOK:shelf] and "))
    tap("reachy", _delta("r3", 1, "[LOOK:desk] as well."))
    assert [f["label"] for f in down.of("look_at")] == ["shelf"]
    assert tap.asks == 1 and tap.sent == 1


def test_a_ref_that_resolves_to_nothing_is_asked_once_and_counted(store):
    """The counter is what makes "the brain was never asked" and "the brain
    could not answer" different readings rather than the same silence."""
    down = _Downstream()
    tap = LookAtTap(store, down)
    for seq in range(5):
        tap("reachy", _delta("r4", seq, "[LOOK:unicorn] " if seq == 0 else "more."))
    assert down.of("look_at") == []
    assert tap.asks == 1 and tap.sent == 0 and tap.unresolved == 1


def test_a_later_run_gets_its_own_look(store):
    down = _Downstream()
    tap = LookAtTap(store, down)
    tap("reachy", _delta("r5", 0, "[LOOK:shelf]"))
    tap("reachy", {"type": "run_state", "run_id": "r5", "state": "final", "reason": ""})
    tap("reachy", _delta("r6", 0, "[LOOK:desk]"))
    assert [f["label"] for f in down.of("look_at")] == ["shelf", "desk"]
    assert tap.snapshot()["live_runs"] == 1


def test_the_terminal_drops_the_buffer_and_the_buffers_are_bounded(store):
    down = _Downstream()
    tap = LookAtTap(store, down, max_runs=2)
    for run in ("a", "b", "c", "d"):
        tap("reachy", _delta(run, 0, "no tag here"))
    assert tap.snapshot()["live_runs"] == 2
    tap("reachy", {"type": "run_state", "run_id": "d", "state": "final", "reason": ""})
    assert tap.snapshot()["live_runs"] == 1


def test_a_resolver_that_raises_never_breaks_the_broadcast(store):
    """The robot is served first and this second; nothing here may cost a
    delta. A store that raises is logged and stepped over."""

    class _Raises:
        def get(self, *a, **k):
            raise RuntimeError("no store")

        def query(self, *a, **k):
            raise RuntimeError("no store")

    down = _Downstream()
    tap = LookAtTap(_Raises(), down)
    tap("reachy", _delta("r7", 0, "[LOOK:shelf]"))
    assert down.of("assistant_delta")          # the delta still went out
    assert down.of("look_at") == []
    assert tap.unresolved == 1


def test_look_at_is_a_frame_the_robot_socket_carries_and_the_old_app_ignores():
    """Contract 4.0 and v1 section 4: it reaches a robot client, and a v1 body
    "must still ignore unknown types" -- which is what makes this additive for
    the app on the robot right now."""
    from body import frames as body_frames

    assert v2.reaches_robot_socket("look_at") is True
    frame = v2.build_look_at(yaw_deg=24.0, pitch_deg=0.0, kind="object",
                             label="shelf", hold_ms=LOOK_HOLD_MS)
    # the v2 shell acts on it ...
    state = body_frames.BodyState()
    assert body_frames.apply(state, frame) is True
    assert state.last_look_at["kind"] == "object"


# =====================================================================
# 7. task 111 D.6: the frame the look is aimed in
# =====================================================================


def _with_pose(store, head_yaw_deg, *, key="obj:shelf:156", yaw=-0.6596):
    """The shelf row as perception writes it once a body IS reporting a pose.

    Written through `Store.set` with migration 0017's columns, which is what
    `perception/objects.py:entity_rows` writes; `body_yaw_deg` is that
    module's own arithmetic, `head_yaw - degrees(bearing)`.
    """
    import math

    store.set("entities", key, {
        "kind": "object", "label": "shelf", "yaw": yaw, "frame": "head_camera",
        "last_seen": NOW, "confidence": 0.9896, "source": "head",
        "body_yaw_deg": round(head_yaw_deg - math.degrees(yaw), 2),
        "yaw_frame": "body", "head_yaw_deg": head_yaw_deg, "pose_age_s": 0.04,
    }, writer="perception.objects")


@pytest.mark.parametrize("head_yaw", [0.0, 30.0, -30.0])
def test_a_look_is_aimed_in_the_body_frame_when_the_row_carries_one(store, head_yaw):
    """TASK 111 D.6, the defect this whole slice is for.

    The body's reader drives head+body yaw hard toward `yaw_deg` as an
    ABSOLUTE angle; the route's `yaw_deg` is camera-relative. They agree only
    at head yaw 0 -- which is why 0 is tested and is not enough on its own --
    so every look that resolved was off by exactly the current head yaw.

    The frame sent must now be the row's compensated angle, and it must be the
    ROW's number: no arithmetic happens at the call site, so this asserts the
    frame carries what the store holds rather than what a second derivation
    would produce.
    """
    _with_pose(store, head_yaw)
    frame = look_at_for(store, "shelf")
    assert frame is not None
    _valid(frame)
    answer = pv.object_bearing(store, "shelf", persons=False)
    assert answer["yaw_frame"] == "body"
    assert frame["yaw_deg"] == answer["body_yaw_deg"]
    # and it is NOT the camera-relative one, at the two angles where they differ
    if head_yaw:
        assert frame["yaw_deg"] != answer["yaw_deg"]


def test_a_row_with_no_pose_is_aimed_exactly_as_it_was_before_d6(store):
    """The fall-through, byte for byte.

    Every object row in the store reads `head_camera` until perception has run
    against a body reporting a pose, so this is the live path today. It must be
    the behaviour this file asserted before D.6 existed -- the route's
    `yaw_deg`, unchanged -- and NOT a refusal: refusing would turn the one look
    that resolves every eleven days into none.
    """
    frame = look_at_for(store, "shelf")
    assert frame is not None
    answer = pv.object_bearing(store, "shelf", persons=False)
    assert answer["yaw_frame"] == "head_camera"
    assert answer["body_yaw_deg"] is None
    assert frame["yaw_deg"] == answer["yaw_deg"]
    assert frame == v2.build_look_at(
        yaw_deg=answer["yaw_deg"], pitch_deg=0.0, kind="object",
        label="shelf", hold_ms=LOOK_HOLD_MS, ts=frame["ts"])


def test_the_frame_name_decides_and_not_the_presence_of_a_number(store):
    """A row carrying a compensated angle under `head_camera` is aimed the OLD
    way, and a row carrying none under `body` is too.

    Reading `body_yaw_deg` because it is not null, without checking
    `yaw_frame`, is the same defect with a different number in it -- so both
    halves of that mistake are driven here.
    """
    store.set("entities", "obj:shelf:156", {
        "kind": "object", "label": "shelf", "yaw": -0.6596, "frame": "head_camera",
        "last_seen": NOW, "confidence": 0.9896, "source": "head",
        # a number is present and the frame says it is NOT the one to use
        "body_yaw_deg": 99.0, "yaw_frame": "head_camera",
    }, writer="perception.objects")
    answer = pv.object_bearing(store, "shelf", persons=False)
    frame = look_at_for(store, "shelf")
    assert frame["yaw_deg"] == answer["yaw_deg"] != 99.0

    store.set("entities", "obj:shelf:156", {
        "kind": "object", "label": "shelf", "yaw": -0.6596, "frame": "head_camera",
        "last_seen": NOW, "confidence": 0.9896, "source": "head",
        # the frame claims `body` and there is no angle to read
        "body_yaw_deg": None, "yaw_frame": "body",
    }, writer="perception.objects")
    frame = look_at_for(store, "shelf")
    assert frame is not None
    assert frame["yaw_deg"] == pv.object_bearing(store, "shelf", persons=False)["yaw_deg"]


def test_the_look_line_says_which_frame_it_aimed_in(store, caplog):
    """So the first `[LOOK:` turns after a pose arrives are readable from the
    log alone, without going to the store to find out which branch answered."""
    import logging

    _with_pose(store, 30.0)
    with caplog.at_level(logging.INFO, logger="brain.body.look"):
        assert look_at_for(store, "shelf") is not None
    line = "\n".join(r.getMessage() for r in caplog.records)
    assert "in body" in line, line
    caplog.clear()
    store.set("entities", "obj:shelf:156", {
        "kind": "object", "label": "shelf", "yaw": -0.6596, "frame": "head_camera",
        "last_seen": NOW, "confidence": 0.9896, "source": "head",
        "body_yaw_deg": None, "yaw_frame": "head_camera",
    }, writer="perception.objects")
    with caplog.at_level(logging.INFO, logger="brain.body.look"):
        assert look_at_for(store, "shelf") is not None
    assert "in head_camera" in "\n".join(r.getMessage() for r in caplog.records)


def test_the_call_site_does_no_geometry_of_its_own():
    """The one subtraction lives in `perception/room.py`, where the bearing and
    the head pose are in hand at the same instant.

    **This is asserted over the source and not over behaviour, because
    behaviour cannot see it.** A re-derivation at this call site from the
    answer's OWN `head_yaw_deg` and `azimuth_rad` produces exactly the number
    the row already carries -- they were written from one instant -- so a
    mutation that re-derives passes every test in this file. What is wrong with
    it is not the answer but the SECOND SPELLING: two copies of one geometry is
    how an axis ends up mirrored in one place and not the other, which is the
    fault task 111 D.6 is fixing in the first place. A weaker guarantee than a
    driven one, and named as weaker.
    """
    import ast
    import inspect
    import textwrap

    from brain.body import look as look_mod

    src = textwrap.dedent(inspect.getsource(look_mod.look_at_for))
    body = ast.parse(src)
    for node in ast.walk(body):
        if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name):
            assert node.value.id != "math", "look_at_for does geometry of its own"
        if isinstance(node, ast.Name):
            assert node.id not in {"degrees", "radians", "atan2"}, node.id
    # and it never reads the raw bearing: the angle it sends is one the route
    # already decided, under a frame the route already named.
    consts = {n.value for n in ast.walk(body)
              if isinstance(n, ast.Constant) and isinstance(n.value, str)}
    assert "azimuth_rad" not in consts, "look_at_for reaches for the raw bearing"
