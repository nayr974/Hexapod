"""BRIEF 363: the mode reaches the eyes while the robot rests. `personality.md` 3.2, with 2.5.

The finding (gx10-2 at 361's publish, 2026-11-05, read-only): with the robot
resting, perception rewrites `gaze.json` at the rest rate, just past the
relay's 400 ms staleness horizon, so EVERY document is refused, nothing is
pushed, and the `conversation` stamp 356 put on the gaze frame never leaves
the brain. The Pi read `eyes.conversation` state unknown, notes 0: decision
140's resting colour hung on gaze freshness, which it has nothing to do with.

WHY A FRAME OF ITS OWN AND NOT A TARGET-LESS GAZE FRAME. On the body a gaze
frame with `target: null` is the RELEASE shape (contract 4.10.2: the head's
release path starts at once, `GazeConsumer.releases` climbs), and a gaze
frame with neither `target` nor `hold` fails the schema's `oneOf` and is
dropped by `frames.apply` before the shell sees it. So the flag travels as
`{"type": "conversation", "ts", "conversation"}` (contract 4.15), which the
motion path does not route and an older body ignores (invariant 12).

Every relay assertion runs on `tests/rules/test_body_gaze_relay.py`'s rig: the
real producer, the real document, the real relay, a real hub client. Every
eye assertion runs on the body's eyes harness with the scripted serial. Times
derive from the rig's dial; no date literal appears here.
"""

from __future__ import annotations

import asyncio

import jsonschema
import pytest
from body.motion import consumer as motionframes
from body.motion.gaze import GazeConsumer
from brain.body import gaze_relay as relaymod
from brain.body import v2
from brain.body.gaze_relay import GazeRelay
from brain.body.hub import Hub

from body import frames as bframes
from tests.body.test_shell_eyes import settle
from tests.rules.test_361_the_eyes_show_the_mode_not_the_moment import (
    IDLE,
    PALE,
    gaze,
    shell,
)
from tests.rules.test_body_gaze_relay import SESSION, VALIDATOR, Rig, _wire

#: Read off the modules, so on the pre-363 tree every test COLLECTS and fails
#: on its own assertion.
FLAG_TYPE = getattr(relaymod, "FLAG_TYPE", "conversation")
HEARTBEAT_S = getattr(relaymod, "FLAG_HEARTBEAT_S", 1.0)
HEARTBEAT_ENV = getattr(relaymod, "FLAG_HEARTBEAT_ENV", "BRAIN_GAZE_FLAG_HEARTBEAT_S")
POLL_S = Rig.TICK_DT_S


def flags(frames: list[dict]) -> list[dict]:
    return [f for f in frames if f.get("type") == FLAG_TYPE]


def bound(rig: Rig, value=False) -> dict:
    """Bind the relay to a dial the test turns, as `Brain.start` binds the gate."""
    dial = {"open": value}
    rig.relay.conversation = lambda: dial["open"]
    return dial


def resting_rig(tmp_path) -> Rig:
    """THE LIVE STATE: the producer tracked, then fell to its rest rate. The
    document is the producer's own, aged 450 ms against its 400 ms horizon."""
    rig = Rig(tmp_path)
    rig.acquire()
    rig.poll()
    rig.drain()
    rig.wall[0] += 0.45
    return rig


def through_the_link(app, frame: dict) -> bool:
    """`link.py`'s order: `frames.apply`, and the shell's consumers only if
    it was applied."""
    applied = bframes.apply(app.state, frame)
    if applied:
        app._on_brain_frame(frame)  # noqa: SLF001
    return applied


# ==========================================================================
# 1. the relay: the flag travels whatever the gaze's age
# ==========================================================================


def test_a_stale_document_with_the_conversation_closed_delivers_a_flag_only_frame(tmp_path):
    rig = resting_rig(tmp_path)
    bound(rig, False)
    pushed_before = rig.relay.counters.pushed
    assert rig.poll() == 0, "a stale document still relays nothing"
    sent = rig.drain()
    assert rig.relay.last_refusal == "stale"
    assert [f["type"] for f in sent] == [FLAG_TYPE]
    frame = sent[0]
    assert frame["conversation"] is False
    assert "target" not in frame and "hold" not in frame
    VALIDATOR.validate(frame)
    v2.validate_out(frame)
    assert rig.relay.counters.pushed == pushed_before, "a flag is not a gaze push"
    assert bframes.apply(rig.state, frame) is True
    assert bframes.conversation_value(frame) == ("ok", False)


def test_an_edge_to_open_during_refusals_is_delivered_within_one_poll(tmp_path):
    rig = resting_rig(tmp_path)
    dial = bound(rig, False)
    rig.poll()
    assert [f["conversation"] for f in flags(rig.drain())] == [False]
    rig.wall[0] += POLL_S
    rig.poll()
    assert flags(rig.drain()) == [], "the level is not re-sent every poll"
    dial["open"] = True
    rig.wall[0] += POLL_S
    rig.poll()
    assert [f["conversation"] for f in flags(rig.drain())] == [True]


def test_the_heartbeat_holds_its_period_on_a_driven_clock_and_writes_no_row(tmp_path):
    rows: list[dict] = []
    twin_rows: list[dict] = []
    rig = Rig(tmp_path)
    rig.relay.ledger = rows.append
    bound(rig, False)
    twin_hub = Hub()
    twin_hub.register(SESSION, "robot")
    #: The same relay over the same document and clock, with no flag bound.
    twin = GazeRelay(twin_hub, session_id=SESSION, path=rig.path,
                     clock=lambda: rig.wall[0], ledger=twin_rows.append)
    rig.acquire()
    rig.poll()
    twin.poll()
    rig.drain()
    rig.wall[0] += 0.45
    sent_at: list[float] = []
    polls = int(10.0 / POLL_S)
    for _ in range(polls):
        rig.poll()
        twin.poll()
        if flags(rig.drain()):
            sent_at.append(rig.wall[0])
        rig.wall[0] += POLL_S
    assert len(sent_at) in (10, 11), sent_at
    gaps = [b - a for a, b in zip(sent_at, sent_at[1:], strict=False)]
    assert all(HEARTBEAT_S - 1e-6 <= g <= HEARTBEAT_S + POLL_S + 1e-6 for g in gaps), gaps
    assert rows == twin_rows, "no ledger row per flag frame"
    assert rig.relay.counters.as_dict() == twin.counters.as_dict()


def test_a_fresh_document_yields_exactly_one_frame_carrying_both(tmp_path):
    rig = Rig(tmp_path)
    bound(rig, False)
    rig.acquire()
    rig.relay.poll()
    rig.drain()
    gaze_frames = 0
    for _ in range(int(3 * HEARTBEAT_S / POLL_S)):
        rig.tick([relay_face()])
        rig.poll()
        sent = rig.drain()
        assert flags(sent) == [], "a fresh frame carries the flag; no second frame"
        for frame in sent:
            assert frame["type"] == "gaze" and isinstance(frame.get("target"), dict)
            assert frame["conversation"] is False
        gaze_frames += len(sent)
    assert gaze_frames > 0
    snap = rig.relay.snapshot()
    assert snap["flag_only_sent"] == 0


def relay_face():
    from tests.rules.test_body_gaze_relay import face

    return face()


@pytest.mark.parametrize("arm", ["absent", "unreadable", "malformed"])
def test_the_absent_and_unreadable_arms_send_the_flag_as_the_stale_arm_does(tmp_path, arm):
    rig = Rig(tmp_path)
    twin_hub = Hub()
    twin_hub.register(SESSION, "robot")
    if arm == "unreadable":
        rig.path.mkdir()
    elif arm == "malformed":
        rig.path.write_text("{not json", encoding="utf-8")
    twin = GazeRelay(twin_hub, session_id=SESSION, path=rig.path,
                     clock=lambda: rig.wall[0])
    bound(rig, True)
    rig.poll()
    twin.poll()
    sent = rig.drain()
    assert [(f["type"], f["conversation"]) for f in sent] == [(FLAG_TYPE, True)]
    assert getattr(rig.relay.counters, arm) == 1
    assert rig.relay.last_refusal == twin.last_refusal == arm
    assert rig.relay.counters.as_dict() == twin.counters.as_dict(), (
        "the refusal's order and counters are unchanged by the flag")
    assert rig.relay.snapshot()["last_push_age_s"] is None, "a flag is not a push"


def test_with_no_client_nothing_is_sent_and_a_reconnect_hears_it_at_once(tmp_path):
    """THE CHOICE: with no robot client the heartbeat is silent (nothing is
    broadcast, `flag_only_sent` does not climb) and a client that connects
    hears the flag on the next poll, not a heartbeat later -- its body reset
    the flag to UNKNOWN on `link_up`."""
    rig = resting_rig(tmp_path)
    bound(rig, False)
    rig.poll()
    rig.drain()
    sent_before = rig.relay.snapshot()["flag_only_sent"]
    rig.hub.unregister(rig.client)
    for _ in range(int(3 * HEARTBEAT_S / POLL_S)):
        rig.wall[0] += POLL_S
        rig.poll()
    assert rig.relay.snapshot()["flag_only_sent"] == sent_before
    client = rig.hub.register(SESSION, "robot")
    rig.wall[0] += POLL_S
    rig.poll()
    got = [f for f in client.queue if isinstance(f, dict)]
    assert [(f["type"], f["conversation"]) for f in got] == [(FLAG_TYPE, False)]


@pytest.mark.asyncio
async def test_the_heartbeat_stops_when_the_relay_stops(tmp_path):
    hub = Hub()
    client = hub.register(SESSION, "robot")
    relay = GazeRelay(hub, session_id=SESSION, path=tmp_path / "absent.json",
                      poll_period_s=0.005, conversation=lambda: False)
    relay.flag_heartbeat_s = 0.01
    relay.start()
    await asyncio.sleep(0.1)
    await relay.stop()
    running = len(flags(list(client.queue)))
    assert running >= 2
    await asyncio.sleep(0.1)
    assert len(flags(list(client.queue))) == running
    assert relay.snapshot()["running"] is False


def test_the_health_detail_carries_the_flag_keys(tmp_path):
    rig = resting_rig(tmp_path)
    bound(rig, False)
    snap = rig.relay.snapshot()
    assert snap["flag_only_sent"] == 0 and snap["flag_last_sent_age_s"] is None
    rig.poll()
    rig.wall[0] += 0.5
    snap = rig.relay.snapshot()
    assert snap["flag_only_sent"] == 1
    assert snap["flag_last_sent_age_s"] == pytest.approx(0.5, abs=1e-3)
    assert {"flag_only_sent", "flag_last_sent_age_s"} <= GazeRelay.SNAPSHOT_KEYS
    assert "pushed" in snap["counters"]


def test_the_heartbeat_is_read_from_the_brains_env():
    from brain.app import Config

    assert Config.from_env({}).gaze_flag_heartbeat_s == HEARTBEAT_S == 1.0
    assert Config.from_env({HEARTBEAT_ENV: "0.5"}).gaze_flag_heartbeat_s == 0.5
    assert Config.from_env({HEARTBEAT_ENV: "nope"}).gaze_flag_heartbeat_s == 1.0
    assert Config.from_env({HEARTBEAT_ENV: "-3"}).gaze_flag_heartbeat_s == 1.0


# ==========================================================================
# 2. the body: a flag-only frame is a conversation note and nothing else
# ==========================================================================


def relayed_flag(tmp_path, value) -> dict:
    """A flag frame the BRAIN's relay made, off a refused document: not typed."""
    hub = Hub()
    client = hub.register(SESSION, "robot")
    relay = GazeRelay(hub, session_id=SESSION, path=tmp_path / "absent.json",
                      conversation=lambda: value)
    relay.poll(now=0.0)
    sent = flags(list(client.queue))
    assert len(sent) == 1, list(client.queue)
    VALIDATOR.validate(sent[0])
    return sent[0]


def test_a_flag_only_frame_moves_the_resting_colour(tmp_path):
    app, port = shell()
    assert through_the_link(app, relayed_flag(tmp_path, False)) is True
    settle(app.eyes)
    assert port.last_rgb() == PALE
    assert app.eyes.snapshot()["resting"] == "overheard"
    port.clear()
    assert through_the_link(app, relayed_flag(tmp_path, True)) is True
    settle(app.eyes)
    assert port.last_rgb() == IDLE
    assert app.conversation.notes == 2
    app.eyes.stop()


def test_a_null_flag_rests_blue_and_a_hello_still_forgets(tmp_path):
    """361's fail-open is kept on the new frame: null is UNKNOWN, idle blue."""
    app, port = shell()
    through_the_link(app, relayed_flag(tmp_path, False))
    settle(app.eyes)
    through_the_link(app, relayed_flag(tmp_path, None))
    settle(app.eyes)
    assert port.last_rgb() == IDLE
    assert app.eyes.snapshot()["resting"] == "unknown"
    app.eyes.stop()


def test_a_flag_only_frame_issues_no_head_command_against_the_real_consumer(tmp_path):
    app, port = shell()
    consumer = GazeConsumer(app.state)
    app.gaze = consumer
    app.motion_frames = motionframes.MotionFrames(gaze=consumer)
    now = bframes.iso_ms()
    target = gaze(False)
    assert through_the_link(app, target) is True
    consumer.tick(now)
    before = (consumer.snapshot(), app.state.target, app.state.hold,
              app.state.local_tracker_suppressed, consumer.get_attention_target())
    for value in (True, False, True):
        frame = relayed_flag(tmp_path, value)
        assert app.motion_frames.handle(frame) is False, "motion does not route it"
        assert through_the_link(app, frame) is True
        consumer.tick(now)
    after = (consumer.snapshot(), app.state.target, app.state.hold,
             app.state.local_tracker_suppressed, consumer.get_attention_target())
    assert after == before, "no head command, no gaze counter, no staleness change"
    assert app.state.target is before[1]
    settle(app.eyes)
    assert port.last_rgb() == IDLE
    app.eyes.stop()


def test_the_frame_is_in_both_sides_lists_and_the_builder_is_the_brains():
    assert FLAG_TYPE in v2.ROBOT_FRAMES and FLAG_TYPE in bframes.ROBOT_FRAMES
    assert v2.reaches_robot_socket(FLAG_TYPE)
    frame = v2.build_conversation(None, ts=_wire(0.0))
    assert frame == {"type": FLAG_TYPE, "ts": _wire(0.0), "conversation": None}
    VALIDATOR.validate(frame)
    with pytest.raises(jsonschema.ValidationError):
        VALIDATOR.validate({"type": FLAG_TYPE, "ts": _wire(0.0)})
    with pytest.raises(jsonschema.ValidationError):
        VALIDATOR.validate({"type": FLAG_TYPE, "ts": _wire(0.0), "conversation": 1})
    assert bframes.conversation_value({"type": FLAG_TYPE, "conversation": 1}) == (
        "refused", None)
