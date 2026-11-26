"""Social autonomy A2: the `sensors` frame reaches the brain, and the orient reflex.

Every `sensors` frame is built by the BODY's own builder (`body.frames.sensors`,
the one `body/shell/audio.py:maybe_send_sensors` calls), proved against the
frozen v2 schema, and fed through the brain's real dispatcher into the real
telemetry sink, so the arm this package adds is exercised the way a live frame
reaches it. The reflex is driven with a real `GazeRelay` whose policy is the
real driver, in the rig `test_social_gaze_policy.py` uses when a face matters.
"""

from __future__ import annotations

import asyncio
import json
import pathlib
import random

import brain.row_keys as bk
import jsonschema
import pytest
from brain.body import BodyTelemetry, orient
from brain.body.gaze_policy import Explore, GazePolicyDriver, Orient
from brain.body.gaze_relay import GazeRelay
from brain.body.hub import Hub
from brain.body.orient import (
    FACE_RECENT_S,
    MIN_OFF_DEG,
    ORIENT_TTL_S,
    REFRACTORY_S,
    OrientReflex,
)
from brain.body.telemetry import LEDGER_SOURCE
from brain.store import Store

from body import frames as bframes
from tests.rules.telemetry_harness import dispatch
from tests.rules.test_body_gaze_relay import Rig

REPO = pathlib.Path(__file__).resolve().parents[2]
VALIDATOR = jsonschema.Draft202012Validator(json.loads(
    (REPO / "docs" / "contracts" / "body-protocol-v2.schema.json").read_text("utf-8")))


def sensors(doa_deg, confidence=None) -> dict:
    frame = bframes.sensors(doa_deg=doa_deg, doa_confidence=confidence)
    VALIDATOR.validate(frame)
    return frame


def feed(store, telemetry, frame, session="reachy") -> None:
    asyncio.run(dispatch(None, session, frame, telemetry=telemetry))


def doa_rows(store) -> list[dict]:
    rows = [r["json"] for r in store.query("ledger", where={"source": LEDGER_SOURCE},
                                           order="id asc")]
    return [r for r in rows if r.get(bk.EVENT) == bk.BODY_DOA_EVENT]


class Clock:
    def __init__(self, at: float = 1000.0) -> None:
        self.at = at

    def __call__(self) -> float:
        return self.at


def reflex_rig(tmp_path):
    clock = Clock()
    relay = GazeRelay(Hub(), session_id="reachy", path=tmp_path / "absent.json",
                      clock=clock,
                      policy=GazePolicyDriver(Explore(), rng=random.Random(1), at=clock.at))
    return clock, relay, OrientReflex(relay)


@pytest.fixture(autouse=True)
def _a_side_named(monkeypatch):
    """BRIEF 652b: the body's reading is 0..180 with 90 ahead, and which end
    is left is unproven (`orient.DOA_LEFT_END` None turns nothing far off).
    These tests drive the reflex's own mechanics, so they name a side, `low`,
    and write each sound as the head-frame bearing it was (positive left)
    converted to the body's reading by `raw`."""
    monkeypatch.setattr(orient, "DOA_LEFT_END", "low")


def raw(head_deg: float) -> float:
    """A head-frame bearing (positive left) as the body's reading, under `low`."""
    return orient.DOA_AHEAD_DEG - head_deg


# ---- the frame reaches the store -------------------------------------------


def test_a_sensors_frame_with_a_bearing_writes_one_doa_row(tmp_path) -> None:
    with Store.open(tmp_path / "hexapod.db") as store:
        telemetry = BodyTelemetry(store)
        feed(store, telemetry, bframes.pose(12.0, 1.0, False))
        feed(store, telemetry, sensors(75.0))
        rows = doa_rows(store)
    assert len(rows) == 1
    row = rows[0]
    assert row["doa_deg"] == 75.0
    assert row["doa_confidence"] is None
    assert row["head_yaw_deg"] == 12.0, "the bearing is recorded with where the head was"
    # BRIEF 639c: and which pose that head yaw is (`sent` here: the frame
    # this test feeds carries no measurement).
    assert set(row) == {bk.EVENT, "session_id", "ts", "doa_deg", "doa_confidence",
                        "head_yaw_deg", "head_yaw_source"}
    assert row["head_yaw_source"] == "sent"
    assert telemetry.snapshot()["sensors"] == 1 and telemetry.snapshot()["doas"] == 1


def test_a_null_bearing_is_counted_and_writes_nothing(tmp_path) -> None:
    """Contract 3.9: null until the array is measured. A null is not a zero."""
    with Store.open(tmp_path / "hexapod.db") as store:
        telemetry = BodyTelemetry(store)
        feed(store, telemetry, sensors(None))
        assert doa_rows(store) == []
    assert telemetry.snapshot()["sensors"] == 1 and telemetry.snapshot()["doas"] == 0


def test_the_doa_consumer_raising_is_counted_and_the_row_still_lands(tmp_path) -> None:
    def boom(*_a):
        raise RuntimeError("consumer bug")

    with Store.open(tmp_path / "hexapod.db") as store:
        telemetry = BodyTelemetry(store, on_doa=boom)
        feed(store, telemetry, sensors(80.0))
        assert len(doa_rows(store)) == 1
    assert telemetry.errors == 1


# ---- the reflex --------------------------------------------------------------


def test_two_agreeing_samples_far_off_turn_the_head_once_toward_the_sound(tmp_path) -> None:
    clock, relay, reflex = reflex_rig(tmp_path)
    assert reflex.feed(raw(80.0), None, 0.0, clock.at) is False, "one sample is not enough"
    clock.at += 1.0
    assert reflex.feed(raw(76.0), None, 0.0, clock.at) is True
    policy = relay.policy.policy
    assert isinstance(policy, Orient)
    assert policy.yaw_deg == 60.0, "clamped to the head's reach"
    assert policy.ttl_s == ORIENT_TTL_S
    # The glance pushes targets toward the sound and then gives the head back.
    client = relay.hub.register("reachy", "robot")
    yaws = []
    for _ in range(int(ORIENT_TTL_S / 0.125) + 8):
        clock.at += 0.125
        relay.poll()
        while client.queue:
            frame = client.queue.popleft()
            if isinstance(frame.get("target"), dict):
                yaws.append(frame["target"]["yaw_deg"])
    assert yaws and max(yaws) > 30.0, "the head did not turn toward the sound"
    assert isinstance(relay.policy.policy, Explore)


def test_a_sound_near_the_front_or_samples_that_disagree_do_nothing(tmp_path) -> None:
    clock, relay, reflex = reflex_rig(tmp_path)
    reflex.feed(raw(MIN_OFF_DEG - 5), None, 0.0, clock.at)
    clock.at += 1.0
    assert reflex.feed(raw(MIN_OFF_DEG - 5), None, 0.0, clock.at) is False
    # the discriminating pair: the first far, the second near but agreeing
    # within AGREE_DEG. Only the near check refuses it.
    reflex.feed(raw(MIN_OFF_DEG + 2), None, 0.0, clock.at)
    clock.at += 1.0
    assert reflex.feed(raw(MIN_OFF_DEG - 5), None, 0.0, clock.at) is False
    reflex.feed(raw(80.0), None, 0.0, clock.at)
    clock.at += 1.0
    assert reflex.feed(raw(-80.0), None, 0.0, clock.at) is False, "two sounds, two sides"
    reflex.feed(raw(80.0), None, 0.0, clock.at)
    clock.at += 5.0
    assert reflex.feed(raw(80.0), None, 0.0, clock.at) is False, "too far apart in time"
    assert reflex.counts["orients"] == 0


def test_a_low_confidence_when_one_is_sent_is_refused(tmp_path) -> None:
    clock, relay, reflex = reflex_rig(tmp_path)
    reflex.feed(raw(80.0), 0.3, 0.0, clock.at)
    clock.at += 1.0
    assert reflex.feed(raw(80.0), 0.3, 0.0, clock.at) is False
    reflex.feed(raw(80.0), 0.9, 0.0, clock.at)
    clock.at += 1.0
    assert reflex.feed(raw(80.0), 0.9, 0.0, clock.at) is True


def test_the_refractory_holds_between_orients(tmp_path) -> None:
    clock, relay, reflex = reflex_rig(tmp_path)
    reflex.feed(raw(80.0), None, 0.0, clock.at)
    clock.at += 1.0
    assert reflex.feed(raw(80.0), None, 0.0, clock.at) is True
    clock.at += ORIENT_TTL_S + 0.5
    relay.poll()                                 # the orient ends
    reflex.feed(raw(-80.0), None, 0.0, clock.at)
    clock.at += 1.0
    assert reflex.feed(raw(-80.0), None, 0.0, clock.at) is False
    assert reflex.counts["refractory"] == 1
    clock.at += REFRACTORY_S
    reflex.feed(raw(-80.0), None, 0.0, clock.at)
    clock.at += 1.0
    assert reflex.feed(raw(-80.0), None, 0.0, clock.at) is True


def test_no_orient_while_a_face_is_tracked_even_when_explore_drops_it(tmp_path) -> None:
    """The acceptance line: zero orients while a face is tracked. Under
    `Explore` the face is NOT on the slot between check-ins, which is the case
    a reading of `last_push_at` alone would get wrong."""
    rig = Rig(tmp_path)
    rig.acquire()
    rig.relay.policy = GazePolicyDriver(Explore(checkin_s=(500.0, 600.0)),
                                        rng=random.Random(1), at=rig.wall[0])
    reflex = OrientReflex(rig.relay)
    from tests.rules.test_body_gaze_relay import face

    orients = 0
    for i in range(80):
        rig.tick([face()])
        rig.poll()
        rig.drain()
        if i % 8 == 0:
            orients += reflex.feed(raw(85.0), None, 0.0, rig.wall[0])
    assert rig.relay.counters.policy_dropped > 0, "explore was not dropping the face"
    assert orients == 0
    assert reflex.counts["face_on_slot"] > 0
    # ... and once the face is gone for longer than FACE_RECENT_S, it may turn.
    for _ in range(int(FACE_RECENT_S / 0.125) + 16):
        rig.tick([])
        rig.poll()
        rig.drain()
    reflex.feed(raw(85.0), None, 0.0, rig.wall[0])
    rig.wall[0] += 1.0
    assert reflex.feed(raw(85.0), None, 0.0, rig.wall[0]) is True


def test_telemetry_feeds_the_reflex_end_to_end(tmp_path) -> None:
    clock, relay, reflex = reflex_rig(tmp_path)
    with Store.open(tmp_path / "hexapod.db") as store:
        telemetry = BodyTelemetry(store, clock=clock, on_doa=reflex.feed)
        feed(store, telemetry, bframes.pose(-10.0, 0.0, False))
        feed(store, telemetry, sensors(raw(-85.0)))
        clock.at += 1.0
        feed(store, telemetry, sensors(raw(-82.0)))
    policy = relay.policy.policy
    assert isinstance(policy, Orient)
    assert policy.yaw_deg == -60.0
