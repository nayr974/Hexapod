"""BRIEF 461: the ambient opening hears the room.

455's finding: its gate-row cursor admitted only a `gate` ending in `:ambient`
(the floor's drop), and since 387 room talk not meant for the robot is ruled by
the addressing gate instead -- `addressing:overheard` (and, inside an opening
aimed at nobody, `addressing:no_who`), both stored as overheard. So 455's
`ambient_gate` opening was built and almost never fired. Built here:

  (1) the cursor admits the overheard class (`scene.OVERHEARD_GATES`) beside
      `:ambient`, through the same `AmbientGateWindow`: the first after five
      quiet minutes is an opening, the next two none;
  (2) the occasion stays WORDLESS (decision 174, "think only"): glance and
      emotion rungs only, held by 459's `quiet`, and it names who spoke when
      the row does (the row's `speaker` when a roster key);
  (3) the kind keeps the name `ambient_gate`; the detector says which class.

Every instant is derived from a row this file seeds; there is no date literal
here. Every store is a real `Store` under tmp_path.
"""

from __future__ import annotations

from typing import Any

import pytest
from brain.social import moment as moment_mod
from brain.social import rows
from brain.social import scene as scene_mod
from brain.store import Store
from mind.candidates import Candidate

from .test_380_a_scene_event_reaches_the_mind import seeded_now
from .test_452_the_room_gets_a_wordless_answer import _openings, _room
from .test_455_two_more_openings_and_the_quiet_edge import (
    _gated_task,
    _initiate,
    _intention,
    _resting_quiet,
)

WHO = "id:Ryan"
GATEWAY = "gateway"
OVERHEARD = f"addressing:{rows.ADDRESSING_WHY_OVERHEARD}"
NO_WHO = f"addressing:{rows.ADDRESSING_WHY_NO_WHO}"


@pytest.fixture()
def store(tmp_path):
    """A real `Store` on tmp_path. Never the live one."""
    with Store.open(tmp_path / "bench-461.db") as handle:
        yield handle


def _gate_row(store, *, gate: str, speaker: str | None = WHO,
              admit: bool = False) -> int:
    """One gateway `gate` row in `Gateway._record`'s shape for an addressing
    drop: `gate` is the dropping ruling's verdict, the conversation CLOSED so
    `detail.addressing.who` is None and the one who spoke is `speaker`."""
    why = gate.rpartition(":")[2]
    return store.append("ledger", {"source": GATEWAY, "json": {
        "kind": "gate", "session_id": "reachy", "speaker": speaker,
        "trigger": "voice", "admit": admit, "gate": gate,
        "reason": "not addressed to the robot; stored as overheard",
        "trace": ["presence:present", "rest:awake", "floor:solo", gate],
        "modes": {"presence": "shadow", "rest": "enforce", "floor": "enforce",
                  "addressing": "enforce"},
        "detail": {"addressing": {"from": rows.ADDRESSING_CLOSED,
                                  "to": rows.ADDRESSING_CLOSED, "why": why,
                                  "who": None, "token": None, "overheard": 1}},
        "rest": {"w": 1.0, "resting": False}, "ms": 0.4}}, writer="brain.gateway")


def _task(store, clock: list[float]):
    t0 = seeded_now(store)
    task = scene_mod.SceneTask(store, scene_mod.SceneFeed(),
                               clock=lambda: clock[0], wall=lambda: t0 + clock[0])
    return t0, task


def _tick(store, task, t0: float, clock: list[float], step: float) -> None:
    clock[0] += step
    _room(store, wall=t0 + clock[0], events=[])
    task.tick()


def _ambient(store) -> list[dict[str, Any]]:
    return _openings(store, rows.OPENING_AMBIENT_GATE)


def _one_overheard_opening(store) -> dict[str, Any]:
    """An overheard gate row turned into its opening by the scene's own tick."""
    clock = [1000.0]
    t0, task = _task(store, clock)
    _tick(store, task, t0, clock, 0.0)
    _gate_row(store, gate=OVERHEARD)
    _tick(store, task, t0, clock, 1.0)
    got = _ambient(store)
    assert len(got) == 1, got
    return got[0]


# ------------------------------------------------- (1) the cursor hears it


def test_an_overheard_row_after_five_quiet_minutes_is_one_ambient_gate_and_the_next_two_none(
        store):
    """WHAT REDS THIS (pre-461): the cursor admitted only a `gate` ending in
    `:ambient`, so an `addressing:overheard` row -- today's ruling for room
    talk -- was never an opening."""
    clock = [1000.0]
    #: a row from before the task began is the last process's
    _gate_row(store, gate=OVERHEARD)
    t0, task = _task(store, clock)
    _tick(store, task, t0, clock, 0.0)
    assert _ambient(store) == []

    #: an admitted turn is not the room's, whatever its verdict word
    _gate_row(store, gate="addressing:open", admit=True)
    _tick(store, task, t0, clock, 1.0)
    assert _ambient(store) == []

    _gate_row(store, gate=OVERHEARD)
    _tick(store, task, t0, clock, 1.0)
    got = _ambient(store)
    assert [o["who"] for o in got] == [WHO], got
    assert got[0]["detector"] == scene_mod.DETECTOR_GATE_OVERHEARD

    #: the next two inside the quiet window are not openings, through the SAME
    #: window as the floor's `:ambient` drop
    _gate_row(store, gate=NO_WHO, speaker="speaker_1")
    _tick(store, task, t0, clock, 30.0)
    _gate_row(store, gate="floor:margin:ambient", speaker=None)
    _tick(store, task, t0, clock, 60.0)
    assert len(_ambient(store)) == 1
    assert task.describe()["ambient"]["suppressed_since"] == rows.AMBIENT_SUPPRESS_N

    #: five quiet minutes on, the next overheard line opens again; a diarizer
    #: tag is not a person the head can find, so it names nobody
    _gate_row(store, gate=NO_WHO, speaker="speaker_1")
    _tick(store, task, t0, clock, rows.AMBIENT_QUIET_S + 1.0)
    got = _ambient(store)
    assert [o["who"] for o in got] == [WHO, None], got
    assert {o["kind"] for o in got} == {rows.OPENING_AMBIENT_GATE}


def test_the_overheard_class_is_the_addressing_drops_stored_as_overheard():
    """Named from the code: `addressing.step_voice` returns `overhear=True`
    with exactly these two whys, and the gateway's verdict is
    `addressing:<why>`."""
    assert scene_mod.OVERHEARD_GATES == frozenset({OVERHEARD, NO_WHO})


# ------------------------------------------- (2) the occasion stays wordless


def test_the_overheard_occasion_yields_no_speech_candidate(store):
    """WHAT REDS THIS (pre-461): no opening at all; with it, a rung-4 want is
    held to the wordless rungs (decision 174: overheard speech draws no words)."""
    opening = _one_overheard_opening(store)
    moment, gate, task = _gated_task(store)
    _intention(store, moment._wall())
    seen: list[int] = []
    real = gate.decide

    def spy(candidate, **kw):
        seen.append(int(candidate.lowest_rung))
        return real(candidate, **kw)

    gate.decide = spy
    decisions = _initiate(task, opening["kind"])
    assert [d for d in decisions
            if int(d.get("rung", -1)) in rows.WINDOW_SPOKEN_RUNGS] == [], decisions
    assert not [r for r in seen if r not in moment_mod.WORDLESS_OCCASION_RUNGS], seen


def test_nothing_is_emitted_at_the_overheard_opening_while_the_robot_is_quiet(store):
    """WHAT REDS THIS (pre-461): no opening at all. With it, 459's `quiet`
    holds both doors: the occasion's drain asks the gate nothing, and the
    answer's glance is refused."""
    from brain.social import bid as bid_mod

    from .test_452_the_room_gets_a_wordless_answer import _Hub, _Relay

    opening = _one_overheard_opening(store)
    now = seeded_now(store)
    relay, hub = _Relay(), _Hub()
    m = moment_mod.Moment(store, relay=relay, rest=_resting_quiet(),
                          clock=lambda: now, wall=lambda: now)
    ans = bid_mod.Answerer(store, m, hub=hub, relay=relay, session_id="reachy",
                           clock=lambda: now, wall=lambda: now)
    assert m.quiet() is True
    assert ans.answer(opening) is None
    assert relay.policies == [] and hub.frames == []

    _moment, gate, task = _gated_task(store, rest=_resting_quiet())
    task._drain = lambda scene: [
        Candidate(source="curiosity", target=WHO, value=4.0,
                  lowest_rung=rows.RUNG_GLANCE, why="loom-1")]
    asked: list[Any] = []
    real = gate.decide

    def spy(candidate, **kw):
        asked.append(candidate)
        return real(candidate, **kw)

    gate.decide = spy
    assert _initiate(task, opening["kind"]) == [] and asked == []
