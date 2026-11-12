"""BRIEF 455: two more openings and the quiet edge.

The initiative read's openings pass (decision 170): brief 131 declared four
opening detectors and shipped one; `ambient_gate` and `pause_after_speech` were
declared and never emitted, and no "present but gone quiet" edge existed, so a
want the design prices could not be spent while he sat at his desk in silence.
Built here:

  (1) `SceneTask` keeps a cursor over the gateway's gate rows and feeds each one
      whose `gate` ends in `:ambient` to `AmbientGateWindow.admit`: the first
      after five quiet minutes is an `ambient_gate` opening, the next two none;
  (2) `pause_after_speech`, one edge per turn of his when the seconds since it
      ended cross 5 with the robot silent, no onset and no run in flight;
  (3) at either of those the gate's candidates are the glance and emotion rungs
      only, never speech (overheard speech waits for the complete stack);
  (4) `quiet_settled`, once when a present person's focus band crosses into
      `silent` with no turn in flight, and not again until it leaves `silent`;
      a FULL occasion, and `agenda.RAISE_MOMENTS` admits it.

Every instant is derived from a row this file seeds (the 380 seed row's own
store stamp); there is no date literal here. Every store is a real `Store`
under tmp_path.
"""

from __future__ import annotations

from typing import Any

import pytest
from brain.social import moment as moment_mod
from brain.social import rows
from brain.social import scene as scene_mod
from brain.store import Store
from mind.common import iso

from .test_380_a_scene_event_reaches_the_mind import seeded_now
from .test_452_the_room_gets_a_wordless_answer import _openings, _room

WHO = "id:Ryan"
GATEWAY = "gateway"


@pytest.fixture()
def store(tmp_path):
    """A real `Store` on tmp_path. Never the live one."""
    with Store.open(tmp_path / "bench-455.db") as handle:
        yield handle


def _gate_row(store, *, gate: str, who: str | None = WHO) -> int:
    """One gateway `gate` row in `Gateway._record`'s own shape."""
    return store.append("ledger", {"source": GATEWAY, "json": {
        "kind": "gate", "session_id": "reachy", "speaker": "speaker_1",
        "trigger": "voice", "admit": False, "gate": gate,
        "reason": "", "trace": gate.split(),
        "modes": {"presence": "shadow", "rest": "enforce", "floor": "enforce",
                  "addressing": "enforce"},
        "detail": {"addressing": {"who": who}},
        "rest": {"w": 1.0, "resting": False}, "ms": 0.4}}, writer="brain.gateway")


def _conversation(*, since: float | None, speaking: bool = False,
                  onset: bool = False, runs: int = 0) -> dict[str, Any]:
    return scene_mod.conversation_block(
        runs_in_flight=runs, speaking=speaking, onset_busy=onset,
        since_last_turn_end_s=since, muted=False)


def _scene_at(now: float, conversation: dict[str, Any],
              *, people: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    if people is None:
        people = [scene_mod.scene_person(
            who=WHO, identity=rows.IDENTITY_NAMED, since_s=600.0, bearing_deg=-5.0,
            attentive=False, attentive_since_s=None, absence_before_s=None)]
    return scene_mod.scene_row(people=people, conversation=conversation,
                               ts=iso(now), activity="desk")


def _kinds(openings: list[dict[str, Any]], kind: str) -> list[dict[str, Any]]:
    return [o for o in openings if o["kind"] == kind]


# ---------------------------------------------------- (1) the ambient gate


def test_an_ambient_gate_row_after_five_quiet_minutes_is_one_opening_and_the_next_two_none(
        store):
    """WHAT REDS THIS (pre-455): `AmbientGateWindow` was built and `describe()`
    was its only caller, so no gate row ever became an opening."""
    t0 = seeded_now(store)
    clock = [1000.0]
    #: a gate row from before the task began is the last process's
    _gate_row(store, gate="presence:present rest:awake floor:classifier:ambient")
    task = scene_mod.SceneTask(store, scene_mod.SceneFeed(),
                               clock=lambda: clock[0], wall=lambda: t0 + clock[0])
    _room(store, wall=t0 + clock[0], events=[])
    task.tick()
    assert _openings(store, rows.OPENING_AMBIENT_GATE) == []

    #: an admitted turn's gate row is not the room's
    _gate_row(store, gate="presence:present rest:awake floor:solo addressing:open")
    clock[0] += 1.0
    _room(store, wall=t0 + clock[0], events=[])
    task.tick()
    assert _openings(store, rows.OPENING_AMBIENT_GATE) == []

    _gate_row(store, gate="presence:present rest:awake floor:classifier:ambient")
    clock[0] += 1.0
    _room(store, wall=t0 + clock[0], events=[])
    task.tick()
    got = _openings(store, rows.OPENING_AMBIENT_GATE)
    assert [o["who"] for o in got] == [WHO], got

    #: the next two inside the quiet window are not openings
    for step in (30.0, 60.0):
        _gate_row(store, gate="floor:margin:ambient", who=None)
        clock[0] += step
        _room(store, wall=t0 + clock[0], events=[])
        task.tick()
    assert len(_openings(store, rows.OPENING_AMBIENT_GATE)) == 1
    assert task.describe()["ambient"]["suppressed_since"] == rows.AMBIENT_SUPPRESS_N

    #: five quiet minutes on, the room's next word is an opening again, and a
    #: who that is not a roster key (a diarizer tag) is not put on it
    _gate_row(store, gate="floor:classifier:ambient", who="speaker_1")
    clock[0] += rows.AMBIENT_QUIET_S + 1.0
    _room(store, wall=t0 + clock[0], events=[])
    task.tick()
    assert [o["who"] for o in _openings(store, rows.OPENING_AMBIENT_GATE)] == [WHO, None]


# ------------------------------------------------- (2) the pause after speech


def test_a_pause_edge_is_written_once_per_turn_and_not_while_a_run_is_in_flight(store):
    """WHAT REDS THIS (pre-455): `pause_after_speech` was declared and no
    writer emitted it."""
    t0 = seeded_now(store)
    task = scene_mod.SceneTask(store, scene_mod.SceneFeed(),
                               clock=lambda: 100.0, wall=lambda: t0)

    def pauses(**conv: Any) -> list[dict[str, Any]]:
        return _kinds(task.openings_for(_scene_at(t0, _conversation(**conv))),
                      rows.OPENING_PAUSE_AFTER_SPEECH)

    assert pauses(since=1.0) == []
    assert pauses(since=4.0) == []
    got = pauses(since=rows.PAUSE_AFTER_SPEECH_S + 0.5)
    assert len(got) == 1 and got[0]["who"] == WHO, got
    #: once per turn: the same quiet goes on and is no second edge
    assert pauses(since=rows.PAUSE_AFTER_SPEECH_S + 3.0) == []
    assert pauses(since=40.0) == []

    #: his next turn: the robot answering it (a run, then speech) is no pause,
    #: and the quiet once it is done is
    assert pauses(since=0.8, runs=1) == []
    assert pauses(since=6.0, runs=1) == []
    assert pauses(since=9.0, speaking=True) == []
    assert pauses(since=11.0, onset=True) == []
    assert len(pauses(since=14.0)) == 1
    assert pauses(since=15.0) == []

    #: a turn the process never saw end (hours old at a restart) is no pause
    fresh = scene_mod.SceneTask(store, scene_mod.SceneFeed(),
                                clock=lambda: 100.0, wall=lambda: t0)
    assert _kinds(fresh.openings_for(_scene_at(t0, _conversation(since=3600.0))),
                  rows.OPENING_PAUSE_AFTER_SPEECH) == []


# --------------------------------------------- (3) both are wordless occasions


def _gated_task(store, rest=None):
    """The task as the app builds it (`test_social_initiate.build`'s shape), its
    wall clock taken from the row this file seeds."""
    from tests.rules.test_social_initiate import _Answerer

    t0 = seeded_now(store)
    moment = moment_mod.Moment(store, rest=rest, clock=lambda: 1000.0, wall=lambda: t0)
    gate = moment_mod.Gate(store, moment, clock=lambda: 1000.0, wall=lambda: t0,
                           rng=None)
    task = moment_mod.MomentTask(store, moment, answerer=_Answerer(), gate=gate,
                                 clock=lambda: 1000.0)
    return moment, gate, task


def _intention(store, wall: float) -> None:
    """An agenda intention the economics admit at rung 4 (`test_social_initiate`
    `an_agenda_intention`'s reason), through the agenda's own writer."""
    from mind import agenda

    state = agenda.load(store)
    agenda.add(state, agenda.Item(subject="water the plants", origin="intention",
                                  target=WHO), now=wall)
    agenda.save(store, state)


def _initiate(task, kind: str) -> list[dict[str, Any]]:
    return task._initiate(
        scene={"people": [{"who": WHO, "attentive": False}]}, present=[WHO],
        speaking=False, answered=set(),
        openings=[(7, {"event": rows.OPENING, "kind": kind, "who": WHO})])


@pytest.mark.parametrize("kind", [rows.OPENING_AMBIENT_GATE,
                                  rows.OPENING_PAUSE_AFTER_SPEECH])
def test_an_ambient_or_pause_occasion_yields_no_speech_candidate(store, kind):
    """WHAT REDS THIS (pre-455): every opening was a speech occasion with no
    kind filter, so a rung-4 want was decided -- and spoken -- at the room's
    overheard word."""
    moment, gate, task = _gated_task(store)
    _intention(store, moment._wall())
    seen: list[int] = []
    real = gate.decide

    def spy(candidate, **kw):
        seen.append(int(candidate.lowest_rung))
        return real(candidate, **kw)

    gate.decide = spy
    decisions = _initiate(task, kind)
    assert [d for d in decisions if int(d.get("rung", -1)) in rows.WINDOW_SPOKEN_RUNGS] == []
    assert not [r for r in seen if r not in moment_mod.WORDLESS_OCCASION_RUNGS], seen


def test_the_same_want_IS_decided_at_a_full_occasion(store):
    """The control: the same intention at an attentive opening acts at rung 4,
    so the wordless arm's silence is the filter and not the economics."""
    moment, _gate, task = _gated_task(store)
    _intention(store, moment._wall())
    acted = [d for d in _initiate(task, rows.OPENING_ATTENTIVE) if d.get("act")]
    assert [d["rung"] for d in acted] == [rows.RUNG_WORDS], acted


def test_the_wordless_rungs_are_the_glance_and_emotion_rungs():
    assert set(moment_mod.WORDLESS_OCCASION_RUNGS) == {
        r for r, k in rows.KIND_FOR_RUNG.items() if k in (rows.ACT_GLANCE, rows.ACT_EMOTION)}
    assert not set(moment_mod.WORDLESS_OCCASION_RUNGS) & set(rows.WINDOW_SPOKEN_RUNGS)


def test_a_glance_want_is_still_offered_at_an_ambient_occasion(store):
    from mind.candidates import Candidate

    _moment, gate, task = _gated_task(store)
    glance = Candidate(source="curiosity", target=WHO, value=4.0,
                       lowest_rung=rows.RUNG_GLANCE, why="loom-1")
    words = Candidate(source="agenda", target=WHO, value=40.0,
                      lowest_rung=rows.RUNG_WORDS, why="intention")
    task._drain = lambda scene: [glance, words]
    seen: list[int] = []
    real = gate.decide

    def spy(candidate, **kw):
        seen.append(int(candidate.lowest_rung))
        return real(candidate, **kw)

    gate.decide = spy
    _initiate(task, rows.OPENING_AMBIENT_GATE)
    #: BRIEF 467 (1): the queue's glance, then the occasion's own glance and
    #: emotion; never the rung-4 want.
    assert seen == [rows.RUNG_GLANCE, rows.RUNG_GLANCE, rows.RUNG_EMOTION]


# ------------------------------------------------------ (4) the quiet edge


def _focus_to_silent(store, t0: float, *, moment_clock: list[float]):
    """A real `Moment` raised by his addressed turn and ticked down through the
    bands: its own `social.focus` rows are the edge the scene reads."""
    m = moment_mod.Moment(store, clock=lambda: moment_clock[0],
                          wall=lambda: t0 + moment_clock[0])
    m.note(WHO, rows.FOCUS_RAISED_ADDRESSED)
    m.tick(present=[WHO], interruptible=0.9, robot_speaking=False)
    return m


def _silent_after(f0: float = 1.0) -> float:
    """Seconds for `f0` to decay under `FOCUS_TRAILING_F`, plus a margin."""
    import math

    return rows.FOCUS_HALF_LIFE_S * math.log2(f0 / rows.FOCUS_TRAILING_F) + 30.0


def test_a_crossing_into_silent_is_one_quiet_settled_and_a_second_tick_in_silent_none(store):
    """WHAT REDS THIS (pre-455): there was no "present but gone quiet" edge,
    so the restless want could not be spent while he sat silent at his desk."""
    t0 = seeded_now(store)
    clock = [0.0]
    task = scene_mod.SceneTask(store, scene_mod.SceneFeed(),
                               clock=lambda: clock[0], wall=lambda: t0 + clock[0])
    m = _focus_to_silent(store, t0, moment_clock=clock)
    clock[0] = _silent_after() - 200.0
    m.tick(present=[WHO], interruptible=0.9, robot_speaking=False)
    _room(store, wall=t0 + clock[0], events=[])
    task.tick()
    assert _openings(store, rows.OPENING_QUIET_SETTLED) == [], "trailing is not quiet"

    clock[0] = _silent_after()
    m.tick(present=[WHO], interruptible=0.9, robot_speaking=False)
    _room(store, wall=t0 + clock[0], events=[])
    task.tick()
    got = _openings(store, rows.OPENING_QUIET_SETTLED)
    assert [o["who"] for o in got] == [WHO], got

    #: a second tick in silent is no second edge
    clock[0] += 60.0
    m.tick(present=[WHO], interruptible=0.9, robot_speaking=False)
    _room(store, wall=t0 + clock[0], events=[])
    task.tick()
    assert len(_openings(store, rows.OPENING_QUIET_SETTLED)) == 1

    #: out of silent and back in: a new edge
    m.note(WHO, rows.FOCUS_RAISED_ADDRESSED)
    m.tick(present=[WHO], interruptible=0.9, robot_speaking=False)
    clock[0] += _silent_after()
    m.tick(present=[WHO], interruptible=0.9, robot_speaking=False)
    _room(store, wall=t0 + clock[0], events=[])
    task.tick()
    assert len(_openings(store, rows.OPENING_QUIET_SETTLED)) == 2


def test_a_crossing_with_a_turn_in_flight_or_nobody_present_is_none(store):
    t0 = seeded_now(store)
    task = scene_mod.SceneTask(store, scene_mod.SceneFeed(),
                               clock=lambda: 0.0, wall=lambda: t0)
    edge = moment_mod.focus_row(ts=iso(t0), who=WHO, f=0.2,
                                from_band=rows.FOCUS_BAND_TRAILING, raised_by="addressed")
    store.append("ledger", {"source": rows.SOURCE, "json": edge}, writer=moment_mod.WRITER)
    busy = task.openings_for(_scene_at(t0, _conversation(since=900.0, runs=1)))
    assert _kinds(busy, rows.OPENING_QUIET_SETTLED) == []
    other = dict(edge, who="anon:450ed9")
    store.append("ledger", {"source": rows.SOURCE, "json": other}, writer=moment_mod.WRITER)
    empty = task.openings_for(_scene_at(t0, _conversation(since=900.0), people=[]))
    assert _kinds(empty, rows.OPENING_QUIET_SETTLED) == []


def test_an_agenda_item_set_to_quiet_settled_is_due_at_it(store):
    """WHAT REDS THIS (pre-455): `Item` refused any moment outside
    `RAISE_MOMENTS`, which was the attentive episode and `any`."""
    from mind import agenda

    t0 = seeded_now(store)
    item = agenda.Item(subject="the plant by the window", origin="intention",
                       target=WHO, best_moment=agenda.MOMENT_QUIET_SETTLED)
    state = agenda.add(agenda.empty_state(), item, now=t0)
    due = agenda.due(state, now=t0 + 1.0, moment=agenda.MOMENT_QUIET_SETTLED,
                     present=[WHO])
    assert [r["id"] for r in due] == [item.ident()]
    assert agenda.due(state, now=t0 + 1.0, moment=agenda.MOMENT_ATTENTIVE,
                      present=[WHO]) == []
    #: and the one raiser asks at it on a tick that carries the opening
    scene = {"people": [{"who": WHO, "attentive": False}]}
    assert moment_mod._opening_kind(
        scene, kinds={rows.OPENING_QUIET_SETTLED}) == agenda.MOMENT_QUIET_SETTLED
    assert moment_mod._opening_kind(scene) == agenda.MOMENT_ANY
    assert rows.OPENING_QUIET_SETTLED == agenda.MOMENT_QUIET_SETTLED
    assert agenda.MOMENT_QUIET_SETTLED in agenda.RAISE_MOMENTS


# ------------------------- 459: rest's `quiet` (the eyes' first heavy blink)
#
# NOT the `quiet_settled` opening: that is HIS focus going silent; this is the
# ROBOT's rest scalar latched at its first heavy blink (`RestScalar.quiet`).


def _resting_quiet():
    """459's depth where `quiet()` is True and `asleep()` still False."""
    from tests.conftest import rest_scalar_at

    from .test_452_the_room_gets_a_wordless_answer import QUIET_DEPTH

    scalar = rest_scalar_at(QUIET_DEPTH)
    assert scalar.quiet is True
    return scalar


@pytest.mark.parametrize("kind", [rows.OPENING_AMBIENT_GATE,
                                  rows.OPENING_PAUSE_AFTER_SPEECH,
                                  rows.OPENING_QUIET_SETTLED])
def test_none_of_455s_occasions_asks_the_gate_once_the_robot_is_resting_quiet(store, kind):
    """Covered by 459's door on the occasion's drain (`MomentTask._initiate`
    reads `Moment.quiet()`), held here for the three new kinds: neither a glance
    want (offered at every occasion) nor a spoken one reaches the gate."""
    from mind.candidates import Candidate

    moment, gate, task = _gated_task(store, rest=_resting_quiet())
    assert moment.quiet() is True and moment.asleep() is False
    task._drain = lambda scene: [
        Candidate(source="curiosity", target=WHO, value=4.0,
                  lowest_rung=rows.RUNG_GLANCE, why="loom-1"),
        Candidate(source="agenda", target=WHO, value=40.0,
                  lowest_rung=rows.RUNG_WORDS, why="intention")]
    asked: list[Any] = []
    real = gate.decide

    def spy(candidate, **kw):
        asked.append(candidate)
        return real(candidate, **kw)

    gate.decide = spy
    assert _initiate(task, kind) == [] and asked == []


def test_the_ambient_gates_glance_is_refused_once_the_robot_is_resting_quiet(store):
    """Covered by 459's door in `Answerer.answer` (`Moment.quiet()`); the quiet
    edge has no answer at all (`rung_for` is None), and BRIEF 467 (1) named the
    pause beside the ambient gate (a glance), refused at the same door."""
    from brain.social import bid as bid_mod

    from .test_452_the_room_gets_a_wordless_answer import _Hub, _Relay

    now = seeded_now(store)
    relay, hub = _Relay(), _Hub()
    m = moment_mod.Moment(store, relay=relay, rest=_resting_quiet(),
                          clock=lambda: now, wall=lambda: now)
    ans = bid_mod.Answerer(store, m, hub=hub, relay=relay, session_id="reachy",
                           clock=lambda: now, wall=lambda: now)
    for kind in (rows.OPENING_AMBIENT_GATE, rows.OPENING_PAUSE_AFTER_SPEECH,
                 rows.OPENING_QUIET_SETTLED):
        assert bid_mod.rung_for(kind=kind, episode_s=None, policy_kind=None) is (
            None if kind == rows.OPENING_QUIET_SETTLED else rows.RUNG_GLANCE)
        opening = scene_mod.opening_row(kind=kind, strength=1.0, detector="d",
                                        window_s=1.0, who=WHO, ts=iso(now))
        assert ans.answer(opening) is None, kind
    assert relay.policies == [] and hub.frames == []
