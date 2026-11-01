"""Task 358: an arrival is one wake.

THE LIVE SHAPE THIS PINS. On 2026-10-31 at 22:53Z and on 2026-11-01 at 01:15Z
the store held, for ONE pid, a `wake` row of kind `arrival:anon:450ed9` and
then one of kind `arrival:Ryan`, 3.9 s and 1.9 s apart, both from writer
`perception.room` with payload keys `kind, identity, key, pid, named, away_s,
observed_s, at_ts`; the later dwell wake on that pid was `unknown:450ed9:dwell`.
The ledger mints the pid about a second before the gallery's strict entry
names him, so one entry was two wakes, and the brain refused the first.

The rule now (`people.ARRIVAL_ID_GRACE_S_DEFAULT`): an unnamed arrival is HELD
for the identity grace. Named inside it -> one `arrival:<name>` carrying the
entry's instant. Lapsed unnamed -> one `arrival:anon:<pid>` at the lapse,
carrying the entry's instant. Gone inside it -> no wake.

Every time here is derived from the rows the run produces (the event that
minted the pid, the wake's own `at`), never from a literal clock value.
"""

from __future__ import annotations

import dataclasses
import logging

import pytest
from perception.people import (
    ARRIVAL_ID_GRACE_ENV,
    ARRIVAL_ID_GRACE_S_DEFAULT,
    arrival_id_grace_s,
)
from perception.room import RoomStage, _iso

from perception import people as people_mod
from tests.rules.test_perception_identity_linger import (
    RYAN,
    STRANGER,
    TICK,
    _rig,
    axis,
    moving_face,
)
from tests.rules.wake_kinds import arrivals

GRACE = ARRIVAL_ID_GRACE_S_DEFAULT


# ------------------------------------------------------------------ the rig


class Run:
    """The identity-linger rig, recording every wake with the tick it left on."""

    def __init__(self) -> None:
        self.stage, self.faces, self.clock = _rig()
        self.n = 0
        self.wakes: list[tuple[float, dict]] = []

    def step(self, frames) -> None:
        self.faces.see(frames(self.n))
        self.stage.assign_stage(None)
        self.stage.update_stage(None)
        for w in self.stage.pending_wakes:
            self.wakes.append((self.clock[0], w))
        self.stage.pending_wakes.clear()
        self.clock[0] += TICK
        self.n += 1

    def run(self, seconds: float, frames) -> None:
        end = self.clock[0] + seconds
        while self.clock[0] < end:
            self.step(frames)

    def until(self, pred, frames, *, limit: float = 30.0) -> None:
        end = self.clock[0] + limit
        while not pred() and self.clock[0] < end:
            self.step(frames)
        assert pred(), "the condition never arrived inside the limit"

    def events(self, kind: str) -> list:
        return [e for e in self.stage.people.events if e.type == kind]

    def arrival_wakes(self) -> list[tuple[float, dict]]:
        got = arrivals([w for _, w in self.wakes])
        return [(t, w) for t, w in self.wakes if any(w is g for g in got)]


def unnamed(emb, x: float = 100.0):
    """A moving person the gallery does not (yet) name."""
    return lambda n: [dataclasses.replace(moving_face(emb=emb, x=x, tick_n=n),
                                          match=None)]


def named(x: float = 100.0):
    return lambda n: [moving_face(emb=RYAN, x=x, tick_n=n)]


def minted(run: Run) -> list:
    """`person.key_migrated` onto the `anon:` rung: the tick the pid exists."""
    return [e for e in run.events("person.key_migrated")
            if e.key.startswith("anon:")]


def nobody(_n):
    return []


# =====================================================================
# 1. the live shape: minted unnamed, named ~2 s later -> ONE wake
# =====================================================================


def _a_return(run: Run) -> tuple[object, object]:
    """Ryan's first visit banks his pid; he leaves past the 600 s refractory and
    comes back. THE LIVE SHAPE: the ledger hands the returning face his
    existing pid at once (`anon:<pid>` at the entry), and the gallery's strict
    entry names him a second or so later -- `arrival:anon:450ed9` then
    `arrival:Ryan` before this task. Returns (the enter, the naming)."""
    run.run(30.0, named())
    run.run(700.0, nobody)
    assert run.events("person.leave")
    run.wakes.clear()
    n_enter = len(run.events("person.enter"))
    n_named = len(run.events("person.identity_resolved"))
    run.run(GRACE + 10.0, named())
    enter = run.events("person.enter")[n_enter]
    naming = run.events("person.identity_resolved")[n_named]
    return enter, naming


def test_an_unnamed_pid_named_inside_the_grace_is_one_named_wake_at_the_entry():
    run = Run()
    enter, naming = _a_return(run)
    assert enter.key == f"anon:{enter.pid}" and naming.pid == enter.pid, (
        "the live shape: one pid, unnamed at the entry")
    assert 0 < naming.at - enter.at < GRACE, "named inside the grace"

    got = run.arrival_wakes()
    assert [w["kind"] for _, w in got] == ["arrival:Ryan"], got
    left_at, wake = got[0]
    assert left_at == pytest.approx(naming.at), "written at the naming"
    assert wake["pid"] == enter.pid
    assert wake["at"] == pytest.approx(enter.at), (
        "THE ENTRY'S OWN INSTANT, so `away_s` and the value edge read the entry")
    assert wake["held_s"] == pytest.approx(naming.at - enter.at, abs=1e-3)
    assert wake["observed_s"] == pytest.approx(
        enter.at - run.stage.people.watching_since, abs=1e-3)
    assert run.stage.people.arrival_holds_named == 1
    assert not run.stage.people._held_arrivals


# =====================================================================
# 2. lapsed unnamed -> ONE arrival:anon:<pid>, at the lapse; dwell unchanged
# =====================================================================


def test_an_unnamed_pid_past_the_grace_is_one_anon_wake_at_the_lapse():
    run = Run()
    run.until(lambda: bool(minted(run)), unnamed(STRANGER))
    entry = minted(run)[0]
    run.run(25.0, unnamed(STRANGER))

    got = run.arrival_wakes()
    assert [w["kind"] for _, w in got] == [f"arrival:anon:{entry.pid}"], got
    left_at, wake = got[0]
    assert left_at - entry.at == pytest.approx(GRACE, abs=TICK + 1e-6), (
        "held for the grace, written when it lapsed -- not at the mint")
    assert wake["at"] == pytest.approx(entry.at)
    assert wake["held_s"] == pytest.approx(left_at - entry.at, abs=1e-3)
    assert wake["pid"] == entry.pid and wake["named"] is False

    # THE DWELL WAKE IS NOT THE HOLD'S: still one, still at 20 s of dwell.
    dwell = [(t, w) for t, w in run.wakes if w["kind"].endswith(":dwell")]
    assert [w["kind"] for _, w in dwell] == [f"unknown:{entry.pid}:dwell"]
    assert dwell[0][1]["dwell_s"] == pytest.approx(20.0, abs=TICK)


# =====================================================================
# 3. gone inside the grace -> NO wake, ever
# =====================================================================


def test_an_unnamed_pid_gone_inside_the_grace_wakes_nobody():
    run = Run()
    run.until(lambda: bool(minted(run)), unnamed(STRANGER))
    run.run(0.5, unnamed(STRANGER))
    # he walks out: no detections from here on, for long past the grace and
    # long enough for the row to leave
    run.run(60.0, nobody)
    assert run.events("person.leave"), "the row did leave"
    assert run.arrival_wakes() == []
    assert run.stage.people.arrival_holds_gone == 1
    assert not run.stage.people._held_arrivals, "nothing leaks"


# =====================================================================
# 4. a named pid re-entering is arrival:<name> AT ONCE
# =====================================================================


def test_a_named_arrival_is_written_at_once():
    """A subject that is a name at the entry is never held: the wake is in
    `wakes` the moment the rule decides it. And on the return above, the
    greeting leaves on the naming tick -- never pushed to the grace's end."""
    model = people_mod.PeopleModel()
    model.watching_since = 0.0
    entity = people_mod.PersonEntity(key="id:Ryan", track_id="t1",
                                     first_seen=10.0, last_seen=10.0,
                                     identity="Ryan", pid="abc123",
                                     status="known")
    model._maybe_arrival_wake(entity, 10.0)
    assert [w["kind"] for w in model.wakes] == ["arrival:Ryan"]
    assert model.wakes[0]["at"] == 10.0 and "held_s" not in model.wakes[0]
    assert not model._held_arrivals

    run = Run()
    enter, naming = _a_return(run)
    got = run.arrival_wakes()
    assert len(got) == 1, got
    assert got[0][0] == pytest.approx(naming.at)
    assert got[0][0] < enter.at + GRACE


# =====================================================================
# 5. two pids together: one wake each, held independently, and a held
#    stranger never delays a named arrival
# =====================================================================


def test_two_strangers_entering_together_are_one_wake_each():
    run = Run()
    other = axis(3)

    def both(n):
        return unnamed(STRANGER, x=100.0)(n) + unnamed(other, x=1200.0)(n)

    run.until(lambda: len(minted(run)) == 2, both)
    entries = {e.pid: e.at for e in minted(run)}
    run.run(10.0, both)
    got = run.arrival_wakes()
    assert sorted(w["kind"] for _, w in got) == sorted(
        f"arrival:anon:{p}" for p in entries), got
    for t, w in got:
        assert w["at"] == pytest.approx(entries[w["pid"]])
        assert t - entries[w["pid"]] == pytest.approx(GRACE, abs=TICK + 1e-6)


def test_a_held_stranger_never_delays_a_named_arrival():
    run = Run()
    run.until(lambda: bool(minted(run)), unnamed(STRANGER, x=1200.0))
    stranger = minted(run)[0]

    def both(n):
        return unnamed(STRANGER, x=1200.0)(n) + named(x=100.0)(n)

    run.until(lambda: bool(run.events("person.identity_resolved")
                           or any(w["kind"] == "arrival:Ryan" for _, w in run.wakes)),
              both)
    run.run(10.0, both)
    kinds = [(t, w["kind"]) for t, w in run.arrival_wakes()]
    ryan = [t for t, k in kinds if k == "arrival:Ryan"]
    anon = [t for t, k in kinds if k == f"arrival:anon:{stranger.pid}"]
    assert len(ryan) == 1 and len(anon) == 1, kinds
    assert ryan[0] < stranger.at + GRACE, (
        "Ryan's greeting left while the stranger was still held")
    assert anon[0] - stranger.at == pytest.approx(GRACE, abs=TICK + 1e-6)


# =====================================================================
# 6. the grace is the environment's; a bad value falls back with one line
# =====================================================================


def test_the_grace_reads_the_env_and_a_bad_value_falls_back_once(caplog):
    assert arrival_id_grace_s({}) == ARRIVAL_ID_GRACE_S_DEFAULT
    assert arrival_id_grace_s({ARRIVAL_ID_GRACE_ENV: "2.5"}) == 2.5
    assert arrival_id_grace_s({ARRIVAL_ID_GRACE_ENV: "0"}) == 0.0
    for bad in ("soon", "-1", "nan", "inf"):
        caplog.clear()
        with caplog.at_level(logging.WARNING, logger=people_mod.__name__):
            assert arrival_id_grace_s({ARRIVAL_ID_GRACE_ENV: bad}) == \
                ARRIVAL_ID_GRACE_S_DEFAULT
        lines = [r for r in caplog.records if ARRIVAL_ID_GRACE_ENV in r.getMessage()]
        assert len(lines) == 1, (bad, caplog.records)


def test_the_model_takes_its_grace_from_the_env(monkeypatch):
    monkeypatch.setenv(ARRIVAL_ID_GRACE_ENV, "1.5")
    assert people_mod.PeopleModel().arrival_id_grace_s == 1.5
    run_model = people_mod.PeopleModel()
    assert run_model.arrival_id_grace_s == 1.5


# =====================================================================
# 7. the row: `at_ts` is the entry's wall instant
# =====================================================================


class _Sink:
    def __init__(self) -> None:
        self.rows: list[dict] = []

    def deliver(self, wake: dict) -> bool:
        self.rows.append(wake)
        return True


def test_a_held_wakes_at_ts_is_the_entrys_wall_instant():
    run = Run()
    wall0 = 1_800_000_000.0
    mono0 = run.clock[0]
    sink = _Sink()
    room = RoomStage(run.stage, faces=run.faces, store=None, wakes=sink,
                     wall=lambda: wall0 + (run.clock[0] - mono0))
    run.until(lambda: bool(minted(run)), unnamed(STRANGER))
    entry = minted(run)[0]
    # drive the room stage on the same ticks from here, draining its wakes
    end = run.clock[0] + GRACE + 2.0
    while run.clock[0] < end:
        run.faces.see(unnamed(STRANGER)(run.n))
        run.stage.assign_stage(None)
        run.stage.update_stage(None)
        room._drain_wakes(wall0 + (run.clock[0] - mono0))
        run.clock[0] += TICK
        run.n += 1
    rows = [r for r in sink.rows if r["kind"].startswith("arrival:")]
    assert len(rows) == 1, sink.rows
    assert rows[0]["at_ts"] == _iso(wall0 + (entry.at - mono0)), (
        "the ledger row's own stamp is the entry, not the lapse")
