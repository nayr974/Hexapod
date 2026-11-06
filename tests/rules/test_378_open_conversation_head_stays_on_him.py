"""BRIEF 378: in an open conversation the head stays on him.

Ryan, 2026-11-06: "the robot still keeps looking away in active back and forth
conversation". gx10-2's read of six open conversations (974 s): 36 asides, 12
of them look-aways of 8.5 to 35 s because the aside took his face out of frame
and nothing sent the head back; 3 fired while he spoke because the deferral's
import had failed since 226; explore pushed in the pauses because its refusal
read the scene's momentary state and not the conversation flag; one
`[LOOK:ryan]` sent a head_camera yaw as an absolute.

Every arm below was run against origin/main before the change and failed there.
"""

from __future__ import annotations

import math
import random

import pytest
from brain.body import gaze_policy as gp
from brain.body.gaze_policy import Explore, Follow, GazePolicyDriver
from brain.body.gaze_relay import GazeRelay
from brain.body.hub import Hub
from brain.body.look import look_at_for
from brain.body.telemetry import BodyTelemetry
from brain.mind_loop import activities as act
from brain.social import moment as moment_mod
from brain.social import rows as social_rows
from brain.store import Store

from brain import row_keys
from tests.rules.test_318_the_robot_has_its_own_business import (
    IN_WINDOW,
    FakeReading,
    FakeRelay,
    build,
    quiet_scene,
    run_tick,
    seed_restless,
)
from tests.rules.test_body_look_at import NOW_T
from tests.rules.test_body_look_at import store as look_store  # noqa: F401 - fixture
from tests.rules.test_social_one_focus import _owner

WHO = "id:Ryan"
HIS_YAW = 30.0
BAND = (15.0, 40.0)        # rows.GLANCE_ASIDE_HIGH_S
DWELL = social_rows.GLANCE_ASIDE_DWELL_S


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as handle:
        yield handle


def face(yaw: float = HIS_YAW) -> dict:
    return {"target": {"yaw_deg": yaw, "pitch_deg": 0.0}, "label": "Ryan",
            "who": WHO, "track_id": 1, "ttl_ms": 500}


def _scene(store, *, onset_busy: bool) -> None:
    """The scene's conversation row, through `conversation_block`, the writer."""
    from brain.social.scene import conversation_block

    block = conversation_block(runs_in_flight=0, speaking=False,
                               onset_busy=onset_busy,
                               since_last_turn_end_s=None, muted=False)
    store.set("state", social_rows.SCENE_STATE,
              {"json": {"conversation": block, "people": []}}, writer="test.378")


# ================================================== (1) the deferral works


def _defer_owner(store):
    """`_owner` with `Brain._scene_conversation` BOUND, so the arm drives the
    real reader of the scene row and not a double of it."""
    from brain.app import Brain

    owner = _owner(store)
    owner._scene_conversation = lambda: Brain._scene_conversation(owner)
    return owner


def test_THE_DEFERRAL_IS_TRUE_WHILE_HE_SPEAKS(store):
    """Red before 378: `app._aside_defer` imported `his_turn_live` from
    `social.scene`, where it does not live, outside its try -- ImportError."""
    from brain.app import Brain

    owner = _defer_owner(store)
    _scene(store, onset_busy=True)
    assert Brain._aside_defer(owner) is True
    _scene(store, onset_busy=False)
    assert Brain._aside_defer(owner) is False


def test_AN_IMPORT_FAILURE_DEFERS_AND_IS_COUNTED(store, monkeypatch):
    """A deferral that cannot be read DEFERS (fails closed) and `/health` says so."""
    from brain.app import Brain

    owner = _defer_owner(store)
    _scene(store, onset_busy=False)
    monkeypatch.delattr(moment_mod, "his_turn_live")
    assert Brain._aside_defer(owner) is None

    for seam in (lambda: Brain._aside_defer(owner), lambda: 1 / 0):
        d = GazePolicyDriver(Follow(WHO), rng=random.Random(7),
                             aside_band=lambda _f: BAND, aside_dwell=DWELL,
                             aside_defer=seam, rest=lambda: (0.0, False))
        t = 0.0
        while t < 120.0:
            d.tick(t)
            d.on_frame(face(), t)
            t += 0.1
        assert d.counts.asides == 0, "an aside fired on a deferral nobody could read"
        assert d.counts.asides_defer_failed > 0
        assert "asides_defer_failed" in d.snapshot(at=t)["counts"]


# ======================================== (2) small, rare, and sent back


def _open_driver(speaking: dict, rows: list) -> GazePolicyDriver:
    return GazePolicyDriver(
        Follow(WHO), rng=random.Random(11),
        # the robot-speaking half-band, the busiest cadence there is
        aside_band=lambda _f: (BAND[0] * social_rows.GLANCE_ASIDE_SPEAKING_MUL,
                               BAND[1] * social_rows.GLANCE_ASIDE_SPEAKING_MUL),
        aside_dwell=DWELL, aside_defer=lambda: speaking["now"],
        on_aside=lambda *a: rows.append(a), conversation=lambda: True,
        rest=lambda: (0.0, False))


def test_TEN_OPEN_MINUTES_GIVE_AT_MOST_TEN_SMALL_ASIDES_EACH_SENT_BACK():
    """An open conversation of 10 simulated minutes: he speaks 9 s of every
    15. At most one aside a minute, none starting in his speech, none past the
    frame bound, and every one followed by a return frame at his bearing."""
    speaking = {"now": False}
    rows: list = []
    d = _open_driver(speaking, rows)
    bound = gp.open_aside_bound_deg()
    assert bound == pytest.approx(98.0 / 4.0), "derived from the 98 deg HFOV"
    starts: list[tuple[float, bool]] = []
    returns: list[tuple[float, float]] = []
    t, step = 0.0, 0.1
    while t < 600.0:
        speaking["now"] = (t % 15.0) < 9.0
        before, back = d.counts.asides, d.counts.aside_returns
        pushed = d.tick(t)
        if d.counts.asides != before:
            starts.append((t, speaking["now"]))
        if d.counts.aside_returns != back:
            assert pushed is not None, "the dwell ended with no return frame"
            returns.append((t, d.goal_yaw))
        d.on_frame(face(), t)
        t += step
    assert 1 <= len(starts) <= 10, starts
    assert not [s for s, spoke in starts if spoke], "an aside began in his speech"
    gaps = [b[0] - a[0] for a, b in zip(starts, starts[1:], strict=False)]
    assert all(g >= gp.OPEN_ASIDE_MIN_GAP_S - step for g in gaps), gaps
    assert len(rows) == len(starts), "one row per aside"
    for dwell, bearing, _at, return_deg, was_open in rows:
        assert abs(bearing - HIS_YAW) <= bound + 1e-9, (bearing, bound)
        assert DWELL[0] <= dwell <= DWELL[1]
        assert return_deg == pytest.approx(HIS_YAW)
        assert was_open is True
    assert len(returns) == len(starts)
    assert all(goal == pytest.approx(HIS_YAW) for _t, goal in returns)


def test_THE_DWELL_ENDS_WITH_A_RETURN_OPEN_OR_NOT():
    """Outside an open conversation the aside is the 226 aside (35 deg or more
    away) -- and its dwell still ends with the head sent back to him, slewing,
    until his face passes again. Before 378 the dwell-end tick returned None."""
    rows: list = []
    d = GazePolicyDriver(Follow(WHO), rng=random.Random(7),
                         aside_band=lambda _f: BAND, aside_dwell=DWELL,
                         on_aside=lambda *a: rows.append(a),
                         rest=lambda: (0.0, False))
    t = 0.0
    while d.counts.asides == 0:
        d.tick(t)
        d.on_frame(face(), t)
        t += 0.1
    assert abs(d.goal_yaw - HIS_YAW) >= gp.AWAY_CLEAR_DEG
    while d._aside_until is not None:
        t += 0.1
        out = d.tick(t)
    assert out is not None and d.goal_yaw == pytest.approx(HIS_YAW), "no return"
    yaws = [out["target"]["yaw_deg"]]
    for _ in range(80):                      # perception has not got him yet
        t += 0.1
        got = d.tick(t)
        if got is not None:
            yaws.append(got["target"]["yaw_deg"])
    assert yaws[-1] == pytest.approx(HIS_YAW, abs=0.5), yaws
    assert rows and rows[0][3] == pytest.approx(HIS_YAW)
    # and the first face of his that passes ends the return
    d._return_until = t + 10.0
    assert d.on_frame(face(), t) is not None
    assert d._return_until is None


# ======================== (3) the hold and explore read the conversation flag


def _relay(tmp_path, flag: dict, rows: list | None = None) -> GazeRelay:
    hub = Hub()
    hub.register("reachy", "robot")
    return GazeRelay(hub, session_id="reachy", path=tmp_path / "gaze.json",
                     clock=lambda: 1000.0, conversation=lambda: flag["open"],
                     ledger=None if rows is None else rows.append)


def test_EXPLORE_IS_REFUSED_THROUGHOUT_THE_FLAG_PAUSES_INCLUDED(tmp_path):
    """No hold armed (the scene is idle between his turns), the flag OPEN."""
    flag = {"open": True}
    relay = _relay(tmp_path, flag)
    assert relay.set_policy(Follow(WHO)) is True
    assert relay.hold.in_force(1000.0) is False, "the pause: nothing armed"
    assert relay.set_policy(Explore()) is False
    assert relay.policy.policy == Follow(WHO)
    assert relay.counters.hold_by_flag >= 1
    assert relay.counters.hold_refused_explore == 1
    flag["open"] = False
    assert relay.set_policy(Explore()) is True, "closed, the room is the robot's"


def test_AN_ACTIVITY_START_IS_REFUSED_THROUGHOUT_THE_FLAG(store):
    now = IN_WINDOW
    seed_restless(store, now, level=0.9)
    quiet_scene(store, now)                       # a pause: nothing in flight
    readings = act.take_readings(store, now, conversation_flag=True)
    assert readings.conversation_open is True
    assert act.choose(readings, now) is None
    relay = FakeRelay(Follow(WHO))
    task = build(store, now, relay=relay, reading=FakeReading(store, now))
    task.mind.conversation_open = lambda: True
    out = run_tick(task)
    assert not (out or {}).get("activity"), out
    assert relay.policy == Follow(WHO), "an activity moved the head off him"


def test_AN_ACTIVITY_STOPPING_IN_HIS_CONVERSATION_REVERTS_TO_HIM(store):
    """Live: one stop inside his conversation reverted to `Follow(anon:...)`,
    the policy the activity had displaced before the conversation began."""
    now = IN_WINDOW
    seed_restless(store, now, level=0.9)
    quiet_scene(store, now)
    relay = FakeRelay(Follow("anon:450ed9"))
    task = build(store, now, relay=relay, reading=FakeReading(store, now))
    task.mind.conversation_open = lambda: False
    out = run_tick(task)
    assert out.get("activity"), out
    assert relay.policy != Follow("anon:450ed9")
    task.mind.clock = now + 10.0
    task.mind.conversation_open = lambda: True
    task.mind.gaze_conversant = lambda: WHO
    run_tick(task)
    assert relay.policy == Follow(WHO)


# ============================================ (4) LOOK's frame and staleness


def _room(store, **changes) -> None:
    row = store.get("state", "room_now")
    payload = dict(row["json"])
    entry = dict(payload["roster"][0], **changes)
    payload["roster"] = [entry]
    store.set("state", "room_now", {"json": payload}, writer="perception.room")


def test_A_HEAD_CAMERA_YAW_IS_SENT_IN_THE_BODY_FRAME(look_store):  # noqa: F811
    """4.3 deg in the camera with the head at 34.7 deg is about 39 deg."""
    _room(look_store, bearing_rad=-math.radians(4.3))
    BodyTelemetry(look_store, clock=lambda: NOW_T).pose(
        {"yaw_deg": 34.7, "pitch_deg": 0.0, "moving": False, "ts": None})
    frame = look_at_for(look_store, "Ryan", persons=True, now=NOW_T)
    assert frame is not None
    assert frame["yaw_deg"] == pytest.approx(39.0, abs=0.1), frame


def test_A_STALE_BEARING_IS_NOT_SENT_WHILE_A_FACE_TRACK_HAS_HIM(look_store):  # noqa: F811
    from brain.console import perception_views as pv

    _room(look_store, last_seen_age_s=pv.IN_VIEW_GRACE_S + 5.0)
    assert look_at_for(look_store, "Ryan", persons=True, now=NOW_T,
                       face_live=lambda key: key == WHO) is None
    # no live track: the last-seen bearing still aims, as before
    assert look_at_for(look_store, "Ryan", persons=True, now=NOW_T,
                       face_live=lambda key: False) is not None


# ====================================================== (5) the rows exist


def test_THE_ASIDE_ROW_CARRIES_ITS_BEARING_DWELL_AND_RETURN(store):
    from brain.app import Brain

    Brain._gaze_aside_row(_owner(store), 1.2, 6.0, 0.0, 30.0, True)
    row = store.query("ledger", where={"source": social_rows.SOURCE},
                      order="id")[0]["json"]
    assert (row["dwell_s"], row["bearing_deg"]) == (1.2, 6.0)
    assert row[social_rows.GAZE_ASIDE_RETURN_DEG] == 30.0
    assert row[social_rows.GAZE_ASIDE_CONVERSATION] is True
    assert set(row) <= social_rows.GAZE_POLICY_KEYS, set(row) - social_rows.GAZE_POLICY_KEYS


def test_THE_HOLD_WRITES_ONE_ROW_PER_ARM_AND_PER_RELEASE(tmp_path):
    flag = {"open": True}
    rows: list = []
    relay = _relay(tmp_path, flag, rows)
    assert relay.hold_head(who=WHO, until=1100.0) is True
    assert relay.hold_head(who=WHO, until=1200.0) is False     # a refresh
    relay.release_head()
    relay.release_head()                                        # idempotent
    hold = [r for r in rows if r.get("event") == row_keys.BODY_GAZE_HOLD_EVENT]
    assert [r[row_keys.GAZE_HOLD_EDGE] for r in hold] == [
        row_keys.GAZE_HOLD_ARM, row_keys.GAZE_HOLD_RELEASE]
    for r in hold:
        assert set(r) == row_keys.GAZE_HOLD_WRITES
        assert WHO not in repr(r), "the hold's rule: no person key on its row"
        assert r[row_keys.GAZE_HOLD_FLAG] is True
    assert hold[1][row_keys.GAZE_HOLD_EXPIRED] is False
    assert relay.counters.hold_rows == 2
