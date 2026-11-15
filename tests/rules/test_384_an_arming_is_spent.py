"""BRIEF 384: an arming is spent, and the cap counts what was spent.

gx10-2's read of 2026-11-07 (03:45-04:06Z): 380's `scene_change` armed eight
times, the inner life ran one pass (an arrival), and the day's cap of 8 was
spent by armings no pass ever took. The cause was the gate: the inner life's
60 s tick only ARMED, and the one spender was the social gate's mull, which is
asked only at an opening and priced one armed event at `VALUE_PER_EVENT` 8.0
against the mull's 11.0 with the stimulation need at zero.

Three parts:

  (1) AN ARMING IS SPENT -- the tick takes a live scene arming itself, behind
      a conversation that ended, an arrival and his turn, ahead of the rest.
  (2) THE CAP COUNTS PASSES RUN -- an arming dropped unspent or replaced
      charges nothing; `/health` shows armed, spent, dropped and capped; and
      the day's spent count is reset ONCE at this landing's restart.
  (3) THE BIND HAS A FLOOR -- `BIND_SCORE_FLOOR` is derived from
      `topics.score`'s scale, and the robot's own reaction lines are never
      what an event is matched against.

Every instant is derived from a row this file seeds; no date literal. The
store is a tmp_path file that is not named `hexapod.db`.
"""

from __future__ import annotations

from typing import Any

import pytest
from brain.mind_loop import inner_life as il
from brain.social import rows
from brain.store import Store
from brain.store import store as store_mod
from mind.common import DEFAULT_TZ, iso, local_date, read_state, write_state

from mind import topics

from .test_380_a_scene_event_reaches_the_mind import (
    armed,
    bench,
    local_noon,
    seeded_now,
    spent,
    strong,
)
from .test_382_a_reaction_spoken_at_once import turn
from .test_social_l4 import SESSION

PASS = "THOUGHT he is busy with the mug."


@pytest.fixture()
def store(tmp_path):
    """A real store under tmp_path, NOT named `hexapod.db`."""
    with Store.open(tmp_path / "bench-384.db") as handle:
        yield handle


def il_rows(store, event: str) -> list[dict[str, Any]]:
    return [r["json"] for r in store.query("ledger", where={"source": il.LEDGER_SOURCE},
                                           order="id")
            if r["json"].get("event") == event]


def scene_passes(store) -> list[dict[str, Any]]:
    return [r for r in il_rows(store, il.LEDGER_EVENT)
            if r.get("trigger") == il.TRIGGER_SCENE]


def seen_of(store) -> dict[str, Any]:
    return dict((read_state(store, il.STATE) or {}).get("seen") or {})


# ------------------------------------------------- (1) an arming is spent


@pytest.mark.asyncio
async def test_an_arming_yields_a_scene_pass_on_the_next_tick(store):
    """WHAT REDS THIS (pre-384): `run()` only armed; the pass waited for the
    social gate's mull, which never afforded one armed event."""
    now = seeded_now(store)
    _loop, faculty, gateway = bench(store, [now], PASS)
    strong(store, now - 3.0)
    got = await faculty.run()
    assert got.get("scene_pass", {}).get("trigger") == il.TRIGGER_SCENE, got
    assert len(scene_passes(store)) == 1
    assert faculty.trigger_counts[il.TRIGGER_SCENE] == 1
    assert il.TRIGGER_SCENE not in got["armed"], "the arming was not spent"
    #: the tick's pass is the plain budget, so it fits the job's wall cap
    assert scene_passes(store)[0]["research"] is False
    assert il.scene_today(seen_of(store), now=now) == 1
    #: and nothing is left for the mull to take again
    assert il.live_armed((read_state(store, il.STATE) or {}).get("armed"), now=now) == []


@pytest.mark.asyncio
async def test_his_turn_and_an_arrival_go_first_and_the_arming_waits(store, monkeypatch):
    now = seeded_now(store)
    box = [now]
    _loop, faculty, _gw = bench(store, box, PASS)
    turn(store, monkeypatch, "hold on a second", at=now - 5.0)
    monkeypatch.setattr(store_mod, "utcnow", lambda: iso(box[0]))
    strong(store, now - 3.0)
    got = await faculty.run()
    assert "scene_pass" not in got and scene_passes(store) == []
    assert il.TRIGGER_SCENE in got["armed"], "his turn spent the arming"
    #: past the hold, still inside the arming's freshness: the next tick takes it
    box[0] = now + il.SCENE_HIS_TURN_HOLD_S + 1.0
    assert box[0] - now < il.SCENE_ARMED_MAX_AGE_S
    got = await faculty.run()
    assert got.get("scene_pass", {}).get("trigger") == il.TRIGGER_SCENE, got


@pytest.mark.asyncio
async def test_an_armed_arrival_outranks_the_scene_on_the_tick(store):
    now = seeded_now(store)
    _loop, faculty, _gw = bench(store, [now], PASS)
    strong(store, now - 3.0)
    cursor = {"armed": {il.TRIGGER_ARRIVAL: "arrival:id:Ryan"}, "seen": {"arrival_ts": ""}}
    write_state(store, il.STATE, cursor, writer=il.WRITER)
    got = await faculty.run()
    assert "scene_pass" not in got and scene_passes(store) == []
    assert il.TRIGGER_SCENE in got["armed"] and il.TRIGGER_ARRIVAL in got["armed"]


# ------------------------------------------ (2) the cap counts passes run


def test_a_dropped_arming_leaves_the_count_unmoved(store):
    """WHAT REDS THIS (pre-384): the day's count moved at the ARMING."""
    now = local_noon(seeded_now(store))
    strong(store, now - 2.0)
    cursor, trigger = armed(store, now)
    assert trigger is not None and trigger.kind == il.TRIGGER_SCENE
    assert il.scene_today(cursor["seen"], now=now) == 0
    #: let go past its window, unspent
    later = now + il.SCENE_ARMED_MAX_AGE_S + 1.0
    cursor, trigger = armed(store, later, cursor)
    assert trigger is None
    assert il.scene_today(cursor["seen"], now=later) == 0
    tally = il.scene_tally(cursor["seen"], now=later)
    assert (tally["armed"], tally["dropped"]) == (1, 1)


def test_a_replaced_arming_charges_nothing(store):
    now = local_noon(seeded_now(store))
    strong(store, now - 2.0)
    cursor, _t = armed(store, now)
    strong(store, now + il.SCENE_ARM_HL_S + 3.0, text="swings the lamp round to the wall")
    cursor, trigger = armed(store, now + il.SCENE_ARM_HL_S + 4.0, cursor)
    assert trigger is not None and "lamp" in trigger.observation
    tally = il.scene_tally(cursor["seen"], now=now)
    assert (tally["armed"], tally["dropped"]) == (2, 1)
    assert il.scene_today(cursor["seen"], now=now) == 0


def test_passes_weigh_on_the_next_arming_and_armings_alone_do_not(store):
    """WHAT REDS THIS (pre-384): eleven armings, none spent, capped at eight.
    BRIEF 484 (8): what weighs is the passes run (`scene_stamps`), not a cap."""
    base = local_noon(seeded_now(store))
    cursor: dict[str, Any] = {}
    fired = 0
    for n in range(11):
        at = base + n * (il.SCENE_ARM_HL_S + 5.0)
        strong(store, at, text=f"does a striking thing number {n} with the lamp")
        cursor, trigger = armed(store, at + 1.0, cursor)
        if trigger is not None and trigger.kind == il.TRIGGER_SCENE:
            fired += 1
            cursor = spent(cursor)
    assert fired == 11, "armings alone weighed on the next"
    assert il.scene_today(cursor["seen"], now=base) == 0
    #: now passes run, and they weigh
    ran = 0
    for n in range(11):
        at = base + 3600.0 + n * (4 * il.SCENE_ARM_HL_S)
        strong(store, at, text=f"does a striking thing number {n} with the chair")
        cursor, trigger = armed(store, at + 1.0, cursor)
        if trigger is not None and trigger.kind == il.TRIGGER_SCENE:
            cursor = spent(cursor)
            cursor = {**cursor, "seen": il.scene_spent(cursor["seen"], now=at + 2.0)}
            ran += 1
    assert 2 <= ran < 11, ran
    assert il.scene_today(cursor["seen"], now=base) == ran
    assert cursor["seen"][il.SCENE_VERDICT_KEY] == il.SCENE_HELD
    assert il.scene_tally(cursor["seen"], now=base)["held"] == 11 - ran


@pytest.mark.asyncio
async def test_a_refused_engine_call_is_a_drop_not_a_spend(store):
    now = seeded_now(store)
    _loop, faculty, _gw = bench(store, [now], PASS)

    async def refuse(_turn):
        return None, "busy"

    faculty.mind.engine.submit = refuse  # type: ignore[method-assign]
    strong(store, now - 3.0)
    await faculty.run()
    seen = seen_of(store)
    assert il.scene_today(seen, now=now) == 0
    assert il.scene_tally(seen, now=now)["dropped"] == 1


@pytest.mark.asyncio
async def test_health_shows_armed_spent_dropped_and_held(store):
    now = seeded_now(store)
    loop, faculty, _gw = bench(store, [now], PASS)
    strong(store, now - 3.0)
    await faculty.run()
    scene = loop.health()["inner_life"]["scene"]
    assert set(scene) == set(il.SCENE_HEALTH_FIELDS)
    assert (scene["armed_today"], scene["spent_today"], scene["dropped_today"],
            scene["held_today"]) == (1, 1, 0, 0)


class Scheduler:
    def __init__(self) -> None:
        self.jobs: list[Any] = []

    def add_job(self, spec, handler) -> None:
        self.jobs.append((spec, handler))


def test_the_reset_row_at_startup_once(store):
    """The 8 armings of 2026-11-07 were charged as passes; this landing's
    restart zeroes the day's spent count ONCE, with one row, and a second
    restart leaves a count of the new semantics alone."""
    now = local_noon(seeded_now(store))
    seen = {il.SCENE_DAY_KEY: local_date(now, DEFAULT_TZ),
            il.SCENE_TODAY_KEY: 8}
    write_state(store, il.STATE, {"seen": seen, "armed": {}}, writer=il.WRITER)
    loop, _faculty, _gw = bench(store, [now], PASS)
    assert il.register_jobs(Scheduler(), loop) == [il.JOB]
    assert il.scene_today(seen_of(store), now=now) == 0
    [row] = il_rows(store, il.SCENE_RESET_EVENT)
    assert row["was"] == 8 and row["brief"] == 384
    #: a pass after the reset, then a second restart: the count stands
    after = seen_of(store)
    after[il.SCENE_TODAY_KEY] = 1
    write_state(store, il.STATE, {"seen": after, "armed": {}}, writer=il.WRITER)
    il.register_jobs(Scheduler(), loop)
    assert il.scene_today(seen_of(store), now=now) == 1
    assert len(il_rows(store, il.SCENE_RESET_EVENT)) == 1


def test_a_store_with_no_cursor_writes_no_reset(store):
    now = seeded_now(store)
    loop, _faculty, _gw = bench(store, [now], PASS)
    il.register_jobs(Scheduler(), loop)
    assert il_rows(store, il.SCENE_RESET_EVENT) == []
    assert read_state(store, il.STATE) is None


# --------------------------------------------------- (3) the bind's floor


def test_the_floor_is_two_shared_words_on_the_score_scale():
    assert il.BIND_MIN_SHARED == topics.MIN_SHARED == 2
    assert il.BIND_SCORE_FLOOR == pytest.approx(il.BIND_MIN_SHARED / il.BIND_REFERENT_SPAN)
    assert il.BIND_SCORE_FLOOR == pytest.approx(0.25)
    #: two shared words on any referent inside the span clear the floor
    for size in range(il.BIND_MIN_SHARED, il.BIND_REFERENT_SPAN + 1):
        referent = {f"word{k}" for k in range(size)}
        assert il.bind_score(referent, "word0 word1 and other things entirely") > 0.0


def test_a_one_word_overlap_is_not_a_match_and_a_two_content_word_overlap_is(
        store, monkeypatch):
    """The actor's name and stop words are not content words: 'Ryan picks up
    the cup' shares 'ryan', 'the', 'up' and 'cup' with the event below, and
    only 'cup' counts."""
    now = seeded_now(store)
    event = "Ryan lifts the cup up high"
    turn(store, monkeypatch, "Ryan picks up the cup", at=now - 300.0)
    assert il.conversation_match(store, event, actor="Ryan", now=now,
                                 session_id=SESSION) is None
    turn(store, monkeypatch, "lifts the cup every morning", at=now - 200.0)
    got = il.conversation_match(store, event, actor="Ryan", now=now, session_id=SESSION)
    assert got is not None and got["words"] == ["cup", "lifts"], got


def test_two_words_in_a_long_referent_are_under_the_floor(store, monkeypatch):
    """WHAT REDS THIS (pre-384): the floor was 0.0, so two shared words of a
    ten-word description matched a ten-word turn at 0.2."""
    now = seeded_now(store)
    event = ("slowly lifts heavy ceramic kettle above wooden workbench "
             "near window shelf")
    turn(store, monkeypatch, "kettle shelf paint brushes garden hose ladder rope "
         "bucket nails", at=now - 300.0)
    assert len(il.event_referent(event, "Ryan")) == 11
    assert il.conversation_match(store, event, actor="Ryan", now=now,
                                 session_id=SESSION) is None


def test_the_robots_own_reaction_line_is_not_matched(store, monkeypatch):
    """WHAT REDS THIS (pre-384): the robot's spoken reaction to the last mug
    event matched the next mug event, so its own line made the next immediate."""
    now = seeded_now(store)
    event = "picks up the blue mug from the desk"
    turn(store, monkeypatch, "that blue mug again, is it coffee time", at=now - 120.0,
         role="assistant", source=None)
    run_id = f"run-{int(now - 120.0)}-assistant"
    store.append("ledger", {"source": rows.SOURCE, "json": {
        "event": rows.SUBMIT, "delivered": True, "run_id": run_id,
        "agenda_id": "reaction:-:that blue mug again", "why": "act"}},
        writer="brain.social.submit")
    assert il.conversation_match(store, event, actor="Ryan", now=now,
                                 session_id=SESSION) is None
    #: a robot line that was NOT a reaction still matches (382's case b)
    turn(store, monkeypatch, "your blue mug is on the desk", at=now - 60.0,
         role="assistant", source=None)
    got = il.conversation_match(store, event, actor="Ryan", now=now, session_id=SESSION)
    assert got is not None and got["who"] == "the robot's"
