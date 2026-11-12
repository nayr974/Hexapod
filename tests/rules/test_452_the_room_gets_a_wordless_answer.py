"""BRIEF 452: the room gets a wordless answer.

Decision 170 ("Right now, the robot is okay as a mostly passive assistant, but
I'm still only barely seeing signs of dynamic behavior."), from the initiative
read's map items 4 and 5: the room's changes reached the gate as rows and
nothing was done with the body. Three wordless answers are built:

  (1) `bid.rung_for` answers an `activity_change` opening with a glance when
      the head is not already following, and with `curious` 0.2 (the antenna
      rung) when the change is attributable to one named person;
  (2) `SceneTask.openings_for` writes the declared-and-never-emitted `arrival`
      opening on a `person.enter` the room carries, once per
      `REGREET_AFTER_SECONDS` per key, and `rung_for` answers it with a glance
      toward the arrival (the greeting stays with the wake path);
  (3) a scene event that arms the inner life BELOW `IMMEDIATE_BAND` gets one
      glance toward its source through the social decider, `why: scene_arm`,
      outside `SCENE_CAP_PER_DAY` and inside the per-who refractory.

Every instant is derived from a row this file seeds (the 380 seed row's own
store stamp); there is no date literal here. Every store is a real `Store`
under tmp_path.
"""

from __future__ import annotations

from typing import Any

import pytest
from brain.mind_loop import inner_life as il
from brain.row_keys import PERSON_ENTER, ROOM_EVENTS, ROOM_STATE_KEY
from brain.social import bid as bid_mod
from brain.social import moment as moment_mod
from brain.social import rows
from brain.social import scene as scene_mod
from brain.store import Store
from mind.common import iso, read_state, write_state

from .test_380_a_scene_event_reaches_the_mind import armed, seeded_now, sev_event

WHO = "id:Ryan"
PERCEPTION = "perception.room"


@pytest.fixture()
def store(tmp_path):
    """A real `Store` on tmp_path. Never the live one."""
    with Store.open(tmp_path / "bench-452.db") as handle:
        yield handle


class _Relay:
    """`GazeRelay`'s seam: `set_policy(policy, now=)` -> bool."""

    def __init__(self) -> None:
        self.policies: list = []

    def set_policy(self, policy, *, now=None) -> bool:
        self.policies.append(policy)
        return True


class _Hub:
    """`Hub.broadcast_robot` -> (queued, dropped); every frame is kept."""

    def __init__(self) -> None:
        self.frames: list = []

    def broadcast_robot(self, session_id, frame):
        self.frames.append(frame)
        return (1, 0)

    def robot_clients(self, session_id):
        return ["c"]


def _acts(store) -> list[dict[str, Any]]:
    return [r["json"] for r in store.query("ledger", where={"source": rows.SOURCE},
                                           order="id")
            if (r.get("json") or {}).get("event") == rows.ACT]


def _openings(store, kind: str) -> list[dict[str, Any]]:
    return [r["json"] for r in store.query("ledger", where={"source": rows.SOURCE},
                                           order="id")
            if (r.get("json") or {}).get("event") == rows.OPENING
            and r["json"].get("kind") == kind]


# --------------------------------------------- (1) the activity change is answered


def test_an_activity_change_opening_returns_a_glance_and_None_when_following():
    """WHAT REDS THIS (pre-452): `rung_for` answered only the attentive and
    ambient kinds, so an activity change was a row and nothing more."""
    kind = rows.OPENING_ACTIVITY_CHANGE
    assert bid_mod.rung_for(kind=kind, episode_s=None, policy_kind=None) == rows.RUNG_GLANCE
    assert bid_mod.rung_for(kind=kind, episode_s=None, policy_kind="explore") == rows.RUNG_GLANCE
    assert bid_mod.rung_for(kind=kind, episode_s=None, policy_kind="follow") is None
    #: a change one named person owns earns the antennas, `curious` 0.2
    assert bid_mod.rung_for(kind=kind, episode_s=None, policy_kind=None,
                            who=WHO) == rows.RUNG_EMOTION
    assert bid_mod.RUNG1_TAG == "curious" and bid_mod.RUNG1_INTENSITY == 0.2


def test_the_answerer_glances_at_an_activity_change(store):
    now = seeded_now(store)
    relay, hub = _Relay(), _Hub()
    m = moment_mod.Moment(store, relay=relay, clock=lambda: now, wall=lambda: now)
    ans = bid_mod.Answerer(store, m, hub=hub, relay=relay, session_id="reachy",
                           clock=lambda: now, wall=lambda: now)
    opening = scene_mod.opening_row(kind=rows.OPENING_ACTIVITY_CHANGE, strength=1.0,
                                    detector="activity_confirmed_change",
                                    window_s=rows.ACTIVITY_CADENCE_S, who=None,
                                    ts=iso(now))
    row = ans.answer(opening)
    assert row is not None and row["rung"] == rows.RUNG_GLANCE
    assert row["kind"] == rows.ACT_GLANCE and row["why"] == rows.OPENING_ACTIVITY_CHANGE
    assert row["delivered"] is True and relay.policies, "no glance reached the relay"


def test_an_activity_change_names_the_one_named_person_and_nobody_in_a_crowd(store):
    """The SEV actor's fail-closed rule (`sev._actor`): a name only when the
    room holds exactly one person and that person is named."""
    now = seeded_now(store)
    task = scene_mod.SceneTask(store, scene_mod.SceneFeed(),
                               clock=lambda: 100.0, wall=lambda: now)
    conversation = scene_mod.conversation_block(
        runs_in_flight=0, speaking=False, onset_busy=False,
        since_last_turn_end_s=None, muted=False)

    def person(who: str, identity: str) -> dict[str, Any]:
        return scene_mod.scene_person(who=who, identity=identity, since_s=40.0,
                                      bearing_deg=-5.0, attentive=False,
                                      attentive_since_s=None, absence_before_s=None)

    task._activity = "desk"
    one = scene_mod.scene_row(people=[person(WHO, rows.IDENTITY_NAMED)],
                              conversation=conversation, ts=iso(now), activity="eating")
    got = [o for o in task.openings_for(one) if o["kind"] == rows.OPENING_ACTIVITY_CHANGE]
    assert [o["who"] for o in got] == [WHO]

    two = scene_mod.scene_row(people=[person(WHO, rows.IDENTITY_NAMED),
                                      person("anon:450ed9", rows.IDENTITY_ANON)],
                              conversation=conversation, ts=iso(now), activity="desk")
    got = [o for o in task.openings_for(two) if o["kind"] == rows.OPENING_ACTIVITY_CHANGE]
    assert [o["who"] for o in got] == [None]


# --------------------------------------------------- (2) the arrival opening


def _room(store, *, wall: float, events: list[dict[str, Any]]) -> None:
    """`state.room_now` with the room's events as `RoomStage._events` writes
    them: perception's own `Event.as_dict`, its `at` in the row's ISO clock."""
    from perception.people import Event

    out = []
    for ev in events:
        d = Event(PERSON_ENTER, 0.0, ev["key"], identity=ev.get("identity")).as_dict()
        d["at"] = iso(ev["at"])
        out.append(d)
    store.set("state", ROOM_STATE_KEY, {"json": {
        "ts": iso(wall), "camera_ok": True, "camera": "ok", "people": 1,
        "unknowns": 0, "n_present": 1, "names": ["Ryan"], "roster": [{
            "key": WHO, "identity": "Ryan", "pid": None, "status": "known",
            "attentive": False, "last_seen": iso(wall), "last_seen_age_s": 0.2,
            "present_s": 4.0, "in_view": True, "entered": True,
            "confidence": 0.7, "persistence": 1.0, "bearing_rad": -0.1,
            "bearing_deg": -5.9, "frame": "head_camera"}],
        ROOM_EVENTS: out, "roster_frame": "head_camera", "writer": PERCEPTION,
    }}, writer=PERCEPTION)


def test_the_regreet_window_is_perceptions_own():
    from perception.people import REGREET_AFTER_SECONDS

    assert rows.ARRIVAL_REGREET_S == REGREET_AFTER_SECONDS


def test_an_arrival_opening_is_written_on_person_enter_and_not_again_inside_regreet(store):
    """WHAT REDS THIS (pre-452): `arrival` was declared (`rows.OPENING_KINDS`)
    and no writer emitted it."""
    t0 = seeded_now(store)
    wall = [t0]
    task = scene_mod.SceneTask(store, scene_mod.SceneFeed(),
                               clock=lambda: wall[0], wall=lambda: wall[0])
    enter = {"key": WHO, "identity": "Ryan", "at": t0 + 1.0}
    wall[0] = t0 + 2.0
    _room(store, wall=wall[0], events=[enter])
    task.tick()
    got = _openings(store, rows.OPENING_ARRIVAL)
    assert [o["who"] for o in got] == [WHO], got

    #: the same event, still in the room's 60 s window, is not a second arrival
    wall[0] = t0 + 3.0
    _room(store, wall=wall[0], events=[enter])
    task.tick()
    assert len(_openings(store, rows.OPENING_ARRIVAL)) == 1

    #: a new enter of the same key inside REGREET_AFTER_SECONDS is not either
    again = {"key": WHO, "identity": "Ryan", "at": t0 + 120.0}
    wall[0] = t0 + 121.0
    _room(store, wall=wall[0], events=[again])
    task.tick()
    assert len(_openings(store, rows.OPENING_ARRIVAL)) == 1

    #: past it, the arrival is a new one
    late = {"key": WHO, "identity": "Ryan", "at": t0 + 1.0 + rows.ARRIVAL_REGREET_S + 5.0}
    wall[0] = late["at"] + 1.0
    _room(store, wall=wall[0], events=[late])
    task.tick()
    assert [o["who"] for o in _openings(store, rows.OPENING_ARRIVAL)] == [WHO, WHO]


def test_an_enter_from_before_the_process_started_is_not_an_arrival(store):
    """A restart is a publish: the room's 60 s window can still carry an enter
    the previous process already answered."""
    t0 = seeded_now(store)
    task = scene_mod.SceneTask(store, scene_mod.SceneFeed(),
                               clock=lambda: t0, wall=lambda: t0)
    _room(store, wall=t0, events=[{"key": WHO, "identity": "Ryan", "at": t0 - 20.0}])
    task.tick()
    assert _openings(store, rows.OPENING_ARRIVAL) == []


def test_an_arrival_opening_is_answered_with_a_glance_toward_the_arrival(store):
    now = seeded_now(store)
    relay, hub = _Relay(), _Hub()
    m = moment_mod.Moment(store, relay=relay, clock=lambda: now, wall=lambda: now)
    ans = bid_mod.Answerer(store, m, hub=hub, relay=relay, session_id="reachy",
                           clock=lambda: now, wall=lambda: now)
    assert bid_mod.rung_for(kind=rows.OPENING_ARRIVAL, episode_s=None,
                            policy_kind="follow") is None
    opening = scene_mod.opening_row(kind=rows.OPENING_ARRIVAL, strength=1.0,
                                    detector="person_enter",
                                    window_s=rows.ARRIVAL_REGREET_S, who=WHO, ts=iso(now))
    row = ans.answer(opening)
    assert row is not None and row["rung"] == rows.RUNG_GLANCE and row["who"] == WHO
    assert getattr(relay.policies[-1], "who", None) == WHO
    assert hub.frames == [], "a glance is a policy, never a frame of words"


# ------------------------------------------- (3) a sub-band arming gets a glance


def _scene(store, *, wall: float) -> None:
    person = scene_mod.scene_person(
        who=WHO, identity=rows.IDENTITY_NAMED, since_s=40.0, bearing_deg=-5.0,
        attentive=False, attentive_since_s=None, absence_before_s=None)
    conversation = scene_mod.conversation_block(
        runs_in_flight=0, speaking=False, onset_busy=False,
        since_last_turn_end_s=None, muted=False)
    store.set("state", rows.SCENE_STATE, {"json": scene_mod.scene_row(
        people=[person], conversation=conversation, ts=iso(wall), activity="desk",
        interruptible=0.9)}, writer=scene_mod.WRITER)


def _rig(store, wall: list[float], *, rest=None):
    relay, hub = _Relay(), _Hub()
    m = moment_mod.Moment(store, relay=relay, rest=rest, clock=lambda: wall[0],
                          wall=lambda: wall[0])
    ans = bid_mod.Answerer(store, m, hub=hub, relay=relay, session_id="reachy",
                           clock=lambda: wall[0], wall=lambda: wall[0])
    task = moment_mod.MomentTask(store, m, answerer=ans, clock=lambda: wall[0])
    return task, hub, relay


def test_a_sub_band_arming_produces_one_glance_row_and_no_speech_and_no_cap(store):
    """WHAT REDS THIS (pre-452): an arming below the speech band reached the
    inner life's pass and nothing else -- the body did nothing about it."""
    t0 = seeded_now(store)
    wall = [t0]
    task, hub, relay = _rig(store, wall)
    _scene(store, wall=t0)
    task.tick()
    assert _acts(store) == []

    #: novelty clears the floor, salience under the strong band: armed, not immediate
    lid = sev_event(store, text="reaches for the lamp", at=t0 + 1.0, novelty=0.8,
                    vl=0.4, name="Ryan")
    cursor, _trigger = armed(store, t0 + 2.0)
    arming = cursor["armed"][il.TRIGGER_SCENE]
    assert arming["ledger_id"] == lid
    assert arming["salience"] < il.IMMEDIATE_BAND[1] <= arming["salience"] + 1.0
    write_state(store, il.STATE, cursor, writer=il.WRITER)
    spent_before = il.scene_today(cursor["seen"], now=t0 + 2.0)

    wall[0] = t0 + 3.0
    _scene(store, wall=wall[0])
    task.tick()
    acts = _acts(store)
    assert len(acts) == 1, acts
    act = acts[0]
    assert act["why"] == rows.WHY_SCENE_ARM == "scene_arm"
    assert act["rung"] == rows.RUNG_GLANCE and act["kind"] == rows.ACT_GLANCE
    assert act["who"] == WHO and getattr(relay.policies[-1], "who", None) == WHO
    assert act["cause"]["kind"] == bid_mod.CAUSE_EVENT
    assert act["cause"]["source"] == str(lid)
    #: no words: no frame went out, no spoken rung, no turn
    assert hub.frames == []
    assert not [a for a in acts if a["rung"] in rows.WINDOW_SPOKEN_RUNGS]
    assert store.query("turns") == []
    #: the day's SCENE_CAP count is the inner life's, and the glance did not move it
    seen = (read_state(store, il.STATE) or {}).get("seen") or {}
    assert il.scene_today(seen, now=wall[0]) == spent_before

    #: the same arming is glanced at once
    wall[0] = t0 + rows.ACT_COOLDOWN_S + 10.0
    _scene(store, wall=wall[0])
    task.tick()
    assert len(_acts(store)) == 1


def test_an_arming_inside_the_band_is_left_to_the_reaction(store):
    """At or above `IMMEDIATE_BAND` the reaction is spoken at once (382); the
    glance is for what the speech band does not take."""
    t0 = seeded_now(store)
    wall = [t0]
    task, hub, _relay = _rig(store, wall)
    sev_event(store, text="lifts the chair overhead", at=t0 + 1.0, novelty=0.8,
              vl=0.7, name="Ryan")
    cursor, _trigger = armed(store, t0 + 2.0)
    assert cursor["armed"][il.TRIGGER_SCENE]["salience"] >= il.IMMEDIATE_BAND[1]
    write_state(store, il.STATE, cursor, writer=il.WRITER)
    wall[0] = t0 + 3.0
    _scene(store, wall=wall[0])
    task.tick()
    assert [a for a in _acts(store) if a["why"] == "scene_arm"] == []


def test_a_sub_band_arming_inside_the_per_who_refractory_is_not_glanced_at(store):
    t0 = seeded_now(store)
    wall = [t0]
    task, _hub, _relay = _rig(store, wall)
    task._moment._cooldowns[WHO] = t0 + rows.ACT_COOLDOWN_S
    sev_event(store, text="reaches for the lamp", at=t0 + 1.0, novelty=0.8,
              vl=0.4, name="Ryan")
    cursor, _trigger = armed(store, t0 + 2.0)
    write_state(store, il.STATE, cursor, writer=il.WRITER)
    wall[0] = t0 + 3.0
    _scene(store, wall=wall[0])
    task.tick()
    assert _acts(store) == []


def test_an_arming_live_when_the_task_starts_is_not_glanced_at(store):
    """A restart is a publish: the arming the previous process saw is taken
    up as seen, not answered a second time."""
    t0 = seeded_now(store)
    sev_event(store, text="reaches for the lamp", at=t0 + 1.0, novelty=0.8,
              vl=0.4, name="Ryan")
    cursor, _trigger = armed(store, t0 + 2.0)
    write_state(store, il.STATE, cursor, writer=il.WRITER)
    wall = [t0 + 3.0]
    task, _hub, _relay = _rig(store, wall)
    _scene(store, wall=wall[0])
    task.tick()
    assert _acts(store) == []


# ------------------------------------------------ (6) a glance at an object


@pytest.fixture()
def look_store(tmp_path):
    """Task 31's shelf (and 38's under-floor lamp) in the shapes
    `test_body_look_at.py` transcribed off the live store, stamped from the
    clock at seeding."""
    import time as _time

    from brain.console import perception_views as pv

    with Store.open(tmp_path / "bench-452-look.db") as handle:
        now = pv._iso(_time.time())
        for key, label, yaw, conf in (("obj:shelf:156", "shelf", -0.6596, 0.9896),
                                      ("obj:lamp:1", "lamp", 0.2000, 0.1000)):
            handle.set("entities", key, {
                "kind": "object", "label": label, "yaw": yaw, "frame": "head_camera",
                "last_seen": now, "confidence": conf, "source": "head",
            }, writer="perception.objects")
        yield handle


def test_a_label_glance_resolves_a_bearing_and_a_person_glance_is_unchanged(look_store):
    """RULING (6). WHAT REDS THIS (pre-ruling): `Glance` took a person and
    nothing else, so no social or mind code could aim the head at an object."""
    import random

    from brain.body import look
    from brain.body.gaze_policy import Explore, GazePolicyDriver, Glance, describe

    frame = look.look_at_for(look_store, "shelf")
    assert frame is not None
    g = look.glance_for(look_store, "shelf")
    assert g is not None and g.who is None and g.label == "shelf"
    assert g.yaw_deg == pytest.approx(frame["yaw_deg"])
    #: the [LOOK:] tag's own hold, 2.5 s
    assert g.dwell_s == pytest.approx(look.LOOK_HOLD_MS / 1000.0)
    assert look.glance_for(look_store, "nothing-here") is None
    #: the lamp is under the Pi's bearing_conf floor: the same refusal
    assert look.glance_for(look_store, "lamp") is None
    assert describe(g) == {"policy": "glance", "label": "shelf",
                           "dwell_s": pytest.approx(2.5)}

    #: the driver turns the head toward the bearing, passes no face, and returns
    driver = GazePolicyDriver(Explore(checkin_s=(500.0, 600.0)),
                              rng=random.Random(452), at=0.0)
    driver.set(g, 1.0)
    pushed = [driver.tick(1.0 + 0.125 * n) for n in range(1, 16)]
    yaws = [f["target"]["yaw_deg"] for f in pushed if f]
    assert yaws and abs(yaws[-1] - g.yaw_deg) < abs(yaws[0] - g.yaw_deg) + 1e-9
    assert abs(yaws[-1] - g.yaw_deg) < 1.0, yaws
    driver.tick(1.0 + g.dwell_s + 0.1)
    assert isinstance(driver.policy, Explore)

    #: a person glance is the same value it always was
    person = Glance("id:Ryan", dwell_s=2.0)
    assert person == Glance(who="id:Ryan", dwell_s=2.0)
    assert person.label is None and person.yaw_deg is None
    assert describe(person) == {"policy": "glance", "who": "id:Ryan", "dwell_s": 2.0}


# ------------------------------------------------- (8) a track start


def _scrobble(store, at: float, *, title: str, artist: str = "Boards of Canada",
              fresh: bool = False) -> None:
    """One `scrobble` row through the REAL writer (`mind.music.scrobble`).
    `fresh` forgets the last track first, which is how one track is logged twice
    (a restart's re-read, a second zone)."""
    from mind import music

    if fresh:
        write_state(store, music.MUSIC_STATE, {}, writer=music.WRITER)
    got = music.scrobble(store, {"state": "playing", "title": title,
                                 "artist": artist, "zone": "Office"}, at)
    assert got["logged"], got


def _music_acts(store) -> list[dict[str, Any]]:
    return [a for a in _acts(store) if a["why"] == "music_start"]


def test_two_scrobbles_of_one_track_produce_one_act(store):
    """RULING (8). WHAT REDS THIS (pre-ruling): nothing in brain or body read a
    scrobble, so a track starting in his presence did nothing to the body."""
    t0 = seeded_now(store)
    wall = [t0]
    task, hub, _relay = _rig(store, wall)
    _scene(store, wall=t0)
    task.tick()
    _scrobble(store, t0 + 1.0, title="Roygbiv")
    wall[0] = t0 + 2.0
    _scene(store, wall=wall[0])
    task.tick()
    acts = _music_acts(store)
    assert len(acts) == 1, _acts(store)
    act = acts[0]
    assert act["rung"] == rows.RUNG_EMOTION and act["kind"] == rows.ACT_EMOTION
    assert act["why"] == rows.WHY_MUSIC_START and act["who"] == WHO
    #: one antenna emotion at 0.2, and no words
    assert len(hub.frames) == 1 and hub.frames[0]["type"] == "emotion"
    assert store.query("turns") == []

    #: the same track logged again is not a second start
    _scrobble(store, t0 + 5.0, title="Roygbiv", fresh=True)
    wall[0] = t0 + 6.0
    _scene(store, wall=wall[0])
    task.tick()
    assert len(_music_acts(store)) == 1

    #: the next track is
    _scrobble(store, t0 + 200.0, title="Aquarius")
    wall[0] = t0 + 201.0
    _scene(store, wall=wall[0])
    task.tick()
    assert len(_music_acts(store)) == 2


def test_a_track_start_with_nobody_present_gets_nothing(store):
    t0 = seeded_now(store)
    wall = [t0]
    task, hub, _relay = _rig(store, wall)
    _scrobble(store, t0 + 1.0, title="Roygbiv")
    wall[0] = t0 + 2.0
    task.tick()
    assert _music_acts(store) == [] and hub.frames == []


# ------------------------------------- 459: no wordless bid once the eyes blink


#: 459's line: `RestScalar.quiet` from the first heavy blink, and still awake
#: enough that `asleep()` reads False -- the depth where the two doors differ.
QUIET_DEPTH = 0.3


def _quiet_rest():
    from tests.conftest import rest_scalar_at

    scalar = rest_scalar_at(QUIET_DEPTH)
    assert scalar.quiet is True
    return scalar


def test_a_sub_band_arming_is_not_glanced_at_once_the_robot_is_quiet(store):
    """BRIEF 459 x 452 (3). WHAT REDS THIS (pre-fix): `scene_glance` read
    `asleep()`, so between the first heavy blink and sleep it still glanced."""
    t0 = seeded_now(store)
    wall = [t0]
    task, hub, relay = _rig(store, wall, rest=_quiet_rest())
    assert task._moment.quiet() is True and task._moment.asleep() is False
    _scene(store, wall=t0)
    task.tick()
    sev_event(store, text="reaches for the lamp", at=t0 + 1.0, novelty=0.8,
              vl=0.4, name="Ryan")
    cursor, _trigger = armed(store, t0 + 2.0)
    write_state(store, il.STATE, cursor, writer=il.WRITER)
    wall[0] = t0 + 3.0
    _scene(store, wall=wall[0])
    task.tick()
    #: no act and no glance (the moment's own openness rendering may still set
    #: its explore policy; that is not a bid)
    assert _acts(store) == []
    assert [p for p in relay.policies if getattr(p, "kind", "") == "glance"] == []


def test_a_track_start_gets_no_emotion_once_the_robot_is_quiet(store):
    """BRIEF 459 x 452 (8). WHAT REDS THIS (pre-fix): `music_start` read
    `asleep()`, so a quiet robot still perked its antennas at a new track."""
    t0 = seeded_now(store)
    wall = [t0]
    task, hub, _relay = _rig(store, wall, rest=_quiet_rest())
    _scene(store, wall=t0)
    task.tick()
    _scrobble(store, t0 + 1.0, title="Roygbiv")
    wall[0] = t0 + 2.0
    _scene(store, wall=wall[0])
    task.tick()
    assert _music_acts(store) == [] and hub.frames == []


def test_the_opening_answers_are_refused_once_quiet(store):
    """The activity-change and arrival answers go through `Answerer.answer`,
    whose door 459 already moved to `quiet()`: covered, held here."""
    now = seeded_now(store)
    relay, hub = _Relay(), _Hub()
    m = moment_mod.Moment(store, relay=relay, rest=_quiet_rest(),
                          clock=lambda: now, wall=lambda: now)
    ans = bid_mod.Answerer(store, m, hub=hub, relay=relay, session_id="reachy",
                           clock=lambda: now, wall=lambda: now)
    for kind, who in ((rows.OPENING_ACTIVITY_CHANGE, None), (rows.OPENING_ARRIVAL, WHO)):
        opening = scene_mod.opening_row(kind=kind, strength=1.0, detector="d",
                                        window_s=1.0, who=who, ts=iso(now))
        assert ans.answer(opening) is None, kind
    assert _acts(store) == [] and relay.policies == []


def test_an_object_glance_pushes_nothing_once_quiet(look_store):
    """The look-at-object `Glance` moves the head only through the driver's
    `tick`, whose 459 `quiet` stop already holds the head: covered, held here."""
    import random

    from brain.body import look
    from brain.body.gaze_policy import Explore, GazePolicyDriver

    g = look.glance_for(look_store, "shelf")
    assert g is not None
    scalar = _quiet_rest()
    driver = GazePolicyDriver(Explore(checkin_s=(500.0, 600.0)),
                              rng=random.Random(452), at=0.0,
                              rest=lambda: (scalar.depth, scalar.resting, scalar.quiet))
    driver.set(g, 1.0)
    assert [driver.tick(1.0 + 0.125 * n) for n in range(1, 16)] == [None] * 15
