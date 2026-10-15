"""TASK 181: the inner life, driven trigger by trigger and effect by effect.

Ryan, RYAN-DECISIONS 71: *"I would like it to be analyzing what it's seeing,
events, looking up information, and coming up with ideas for future
conversation or that influence its own personality."*

The shape of this file is the brief's step 6, and the discipline behind it is
this repo's: **every fixture is built by calling the writer**, never by
hand-writing a dict shaped like the row. That is not ceremony here -- it
caught a real defect while this file was being written. `take_readings` first
asked for `scene["ended"]`, and `scene.scene_row` puts the conversation's
verdict at `scene["conversation"]["ended"]` with NO top-level key, so the
trigger would have read False for ever and the faculty would have been
green, registered, ticking and inert. A hand-written fixture would have
agreed with the reader's invention.
"""

from __future__ import annotations

import asyncio
import inspect
import json
import pathlib
import sys

import pytest
from brain.gateway import TextDelta
from brain.mind_loop import inner_life as il
from brain.mind_loop.loop import MindConfig, MindLoop
from brain.row_keys import HIS_TURN_SOURCES, TURN_ROLE_HIS
from brain.scheduler.jobs import JobSpec
from brain.scheduler.scheduler import Scheduler
from brain.social import scene as scene_mod
from brain.store import Store
from brain.turn import ManualClock, RunEngine
from mind.common import read_state, write_state

pytestmark = pytest.mark.asyncio

NOW = 1_788_000_000.0
TS = "2026-10-14T23:00:00Z"


@pytest.fixture
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as s:
        yield s


# --------------------------------------------------------------- the rows
#
# Each helper calls the module that OWNS the row. Where a writer takes a
# builder (`scene_row`, `conversation_block`) the builder is called; where the
# row is a plain state key the owning module's own writer is used.


def write_scene(store, *, ended: bool, ts: str = TS) -> None:
    row = scene_mod.scene_row(
        people=[],
        ts=ts,
        conversation=scene_mod.conversation_block(
            runs_in_flight=0 if ended else 1,
            speaking=False,
            onset_busy=False,
            #: `ENDED_QUIET_S` has passed, or it has not. The verdict is the
            #: builder's conjunction, never a literal written here.
            since_last_turn_end_s=600.0 if ended else 1.0,
            muted=False,
        ),
    )
    store.set("state", "social.scene", {"json": row}, writer="test")


def write_object_enter(store, key: str = "obj:kettle:1") -> int:
    store.append("ledger", {"source": "perception",
                            "json": {"event": "object.enter", "key": key}},
                 writer="test")
    row = store._conn.execute("SELECT MAX(id) FROM ledger").fetchone()
    return int(row[0])


def write_briefing(store, fetched_at: str) -> None:
    store.set("state", "briefing.summary",
              {"json": {"fetched_at": fetched_at, "items": 3}}, writer="test")


def write_restless(store, level: float) -> None:
    write_state(store, "mind.drives", {"levels": {"restless": level}}, writer="test")


def armed(store, now=NOW, cursor=None):
    """TASK 186: fold this tick's readings into the cursor, then choose.

    Two calls because the faculty does two things on every tick: it
    REMEMBERS the world's levels (so a flag that stays true cannot re-arm)
    and it picks what to think about. A test that only called the chooser
    would be testing a tick that never happens.
    """
    readings = il.take_readings(store, now)
    folded, _changed = il.arm(readings, dict(cursor or {}), now=now)
    return folded, il.choose_trigger(readings, folded, now=now)


def write_his_turn(store, *, source: str = "voice") -> str:
    """One turn through the real writer, and its OWN `ts` back.

    **`turns.ts` IS WRITTEN BY THE STORE, NOT THE CALLER** (`store.py:534`
    refuses it: "turns.ts is written by the store"), so this cannot plant a
    stamp and the test must read the one the store wrote. That is the better
    test anyway: the reader is asked about the column as production fills it.
    """
    store.append("turns", {"session_id": "reachy", "role": TURN_ROLE_HIS,
                           "text": "hello", "source": source},
                 writer="test")
    row = store._conn.execute("SELECT ts FROM turns ORDER BY id DESC LIMIT 1").fetchone()
    return str(row[0])


# ----------------------------------------------------------- the readings


def test_the_scene_reader_takes_ENDED_FROM_THE_CONVERSATION_BLOCK(store):
    """THE DEFECT THIS FILE FOUND. `ended` is nested; there is no top-level
    key, so a reader that asked for one would be False for ever."""
    write_scene(store, ended=True)
    row = json.loads(store.get("state", "social.scene")["json"]) if isinstance(
        store.get("state", "social.scene")["json"], str
    ) else store.get("state", "social.scene")["json"]
    assert "ended" not in row, "if this ever becomes top-level, the reader may simplify"
    assert row["conversation"]["ended"] is True

    readings = il.take_readings(store, NOW)
    assert readings.scene_ended is True
    assert readings.scene_ts == TS


def test_the_readings_are_empty_on_an_empty_store(store):
    """Every source absent reads as no trigger, not as a crash and not as a
    trigger: an empty store is the state a fresh box boots in."""
    readings = il.take_readings(store, NOW)
    assert readings == il.Readings(scene_ended=False, scene_ts="", newest_object_id=None,
                                   briefing_at="", restless=0.0, last_pass_at=None,
                                   since_his_turn_s=None)
    assert il.choose_trigger(readings, {}, now=NOW) is None


# ------------------------------------------------------------ the triggers


def test_THE_CONVERSATION_ENDING_ARMS_ONE_PASS_PER_FLIP_not_per_tick(store):
    """TASK 186's live defect, pinned.

    The scene rewrites its row every tick, so the FIRST version -- "the row
    is newer than my cursor and `ended` is true" -- was true on every tick
    for as long as the conversation stayed ended. Live on 2026-10-15 the
    faculty spent its whole hourly budget, six passes in five minutes, on
    ONE conversation ending. A level is armed on its TRANSITION.
    """
    write_scene(store, ended=True)
    cursor, trigger = armed(store)
    assert trigger is not None and trigger.kind == il.TRIGGER_ENDED

    #: TWENTY TICKS with the flag still true and the row rewritten each
    #: time: no second arming. This is the arm that would have caught it.
    for minute in range(20):
        write_scene(store, ended=True, ts=f"2026-10-15T01:{minute:02d}:00Z")
        cursor2, _ = il.arm(il.take_readings(store, NOW), cursor, now=NOW)
        assert cursor2["armed"].get(il.TRIGGER_ENDED), "still armed, not re-armed"
        cursor = cursor2
    #: once the pass takes it, it is disarmed and twenty more ticks of the
    #: same standing flag arm nothing.
    cursor = {**cursor, "armed": {}}
    for minute in range(20, 40):
        write_scene(store, ended=True, ts=f"2026-10-15T01:{minute:02d}:00Z")
        cursor, trigger = armed(store, cursor=cursor)
        assert trigger is None, f"re-armed on a standing flag at minute {minute}"

    #: A SECOND FLIP ARMS A SECOND. false then true.
    write_scene(store, ended=False, ts="2026-10-15T02:00:00Z")
    cursor, trigger = armed(store, cursor=cursor)
    assert trigger is None
    write_scene(store, ended=True, ts="2026-10-15T02:01:00Z")
    cursor, trigger = armed(store, cursor=cursor)
    assert trigger is not None and trigger.kind == il.TRIGGER_ENDED


def test_A_CONVERSATION_STILL_RUNNING_IS_NOT_A_TRIGGER(store):
    write_scene(store, ended=False)
    assert armed(store)[1] is None


def test_A_NEW_OBJECT_IS_A_TRIGGER_and_only_once(store):
    ident = write_object_enter(store)
    cursor, trigger = armed(store)
    assert trigger is not None and trigger.kind == il.TRIGGER_SCENE
    assert cursor["seen"]["object_id"] == ident
    #: a VALUE edge needs no level: the id only moves when the event happens
    taken = {**cursor, "armed": {}}
    assert armed(store, cursor=taken)[1] is None
    write_object_enter(store, "obj:mug:2")
    assert armed(store, cursor=taken)[1] is not None


def test_A_BRIEFING_FILL_IS_A_TRIGGER_and_only_once(store):
    write_briefing(store, "2026-10-14T22:17:00Z")
    cursor, trigger = armed(store)
    assert trigger is not None and trigger.kind == il.TRIGGER_BRIEFING
    taken = {**cursor, "armed": {}}
    assert armed(store, cursor=taken)[1] is None
    write_briefing(store, "2026-10-15T01:17:00Z")
    assert armed(store, cursor=taken)[1] is not None


def test_QUIET_WITH_PRESSURE_IS_A_TRIGGER_and_both_terms_are_required(store):
    #: restless below the floor: nothing, however long it has been quiet
    write_restless(store, il.QUIET_FLOOR - 0.01)
    assert armed(store)[1] is None
    #: at the floor, with no pass ever: a trigger
    write_restless(store, il.QUIET_FLOOR)
    _cursor, trigger = armed(store)
    assert trigger is not None and trigger.kind == il.TRIGGER_QUIET
    #: **AND IT IS THE ONE LEVEL TRIGGER**, by brief 186 step 3: the thing it
    #: is an edge against is TIME, not a row, and its own spacing is what
    #: stops it repeating -- so it is not armed and not disarmed.
    readings = il.take_readings(store, NOW)
    recent = il.Readings(**{**readings.__dict__, "last_pass_at": NOW - 60.0})
    assert il.choose_trigger(recent, {}, now=NOW) is None
    older = il.Readings(**{**readings.__dict__,
                           "last_pass_at": NOW - il.QUIET_MIN_GAP_S - 1})
    assert il.choose_trigger(older, {}, now=NOW) is not None


def test_THE_TRIGGERS_HAVE_A_PRIORITY_AND_IT_IS_THE_ROOM_FIRST(store):
    """Two due at once: what happened in the room outranks what it read."""
    write_scene(store, ended=True)
    write_briefing(store, "2026-10-14T22:17:00Z")
    write_restless(store, 0.9)
    cursor, trigger = armed(store)
    assert trigger is not None and trigger.kind == il.TRIGGER_ENDED
    #: with the room's event thought about (disarmed), the next one down is
    #: taken -- and the briefing is still armed from the same tick, which is
    #: the point of arming rather than re-deriving.
    after = il.choose_trigger(il.take_readings(store, NOW),
                              {**cursor, "armed": {k: v for k, v in
                                                   cursor["armed"].items()
                                                   if k != il.TRIGGER_ENDED}},
                              now=NOW)
    assert after is not None and after.kind == il.TRIGGER_BRIEFING


# --------------------------------------------------------------- his turns


def test_HIS_TURN_IS_VOICE_OR_WEB_AND_NOT_THE_ROBOTS_OWN_ROW(store):
    """A `role='user'` row is not his turn: migration 0020 gave the social
    layer `role='user'` rows with `source='social'`, and the quiet gate read
    255 s of quiet on a 71-minute silence for exactly this."""
    robot_ts = write_his_turn(store, source="social")
    at = il._epoch(robot_ts) + 60.0
    assert il.since_his_turn_s(store, now=at) is None, "the robot's own row is not his"

    his_ts = write_his_turn(store, source="voice")
    assert il.since_his_turn_s(store, now=il._epoch(his_ts) + 30.0) == pytest.approx(
        30.0, abs=0.01)
    #: AND `overheard` is not his either: it is speech in the room that was
    #: not addressed to the robot, counted separately by name.
    write_his_turn(store, source="overheard")
    assert il.since_his_turn_s(store, now=il._epoch(his_ts) + 30.0) == pytest.approx(
        30.0, abs=0.01)


def test_his_sources_agree_with_the_quiet_gate():
    """THE PIN. `brain/` does not import `tools/`, so the pair is spelled
    twice; this is what keeps the two spellings one list -- the `row_keys`
    mirror rule pointed at a tool."""
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "tools"))
    import quiet_gate

    assert tuple(HIS_TURN_SOURCES) == tuple(quiet_gate.RYAN_SOURCES)
    assert TURN_ROLE_HIS == quiet_gate.RYAN_ROLE


# ---------------------------------------------------------- the grammar


GRAMMAR = "\n".join([
    "FEEL curious 0.7 the kettle",
    "NOTE he mentioned the kettle again",
    "REFLECT I notice I like the kitchen",
    "REMEMBER the kettle is the loud one",
    "WONDER why that kettle whistles so loudly",
    "IDEA ask him about the kettle | pause_after_speech",
    "GOAL g1 done",
])


def test_EVERY_GRAMMAR_LINE_LANDS_IN_THE_STORE_THAT_OWNS_IT(store):
    """One pass's output, and each effect asserted where it really went."""
    from mind.mood import STATE as MOOD_STATE
    from mind.mood import tick as mood_tick

    mood_tick(store, NOW)  # a mood state must exist for an episode to raise
    _r, effects, _p, _t = il.deliver.parse_output(GRAMMAR, effect_re=il.deliver.INNER_LIFE_RE)
    counts = il.apply_effects(store, effects, now=NOW, ideas_left=8)

    assert counts["FEEL"] == 1 and counts["NOTE"] == 1 and counts["REFLECT"] == 1
    assert counts["REMEMBER"] == 1 and counts["WONDER"] == 1 and counts["IDEA"] == 1
    assert counts["GOAL"] == 1 and counts["dropped"] == 0

    mood = read_state(store, MOOD_STATE) or {}
    episode = (mood.get("episodes") or {}).get("curious") or {}
    assert episode.get("source") == il.SOURCE
    assert float(episode.get("intensity") or 0) > 0

    from mind.agenda import load as load_agenda
    items = (load_agenda(store).get("items") or [])
    assert [i["origin"] for i in items] == [il.SOURCE]
    assert items[0]["best_moment"] == "pause_after_speech"
    assert items[0]["shelf_life_s"] == il.IDEA_SHELF_LIFE_S

    curiosities = [r for r in store.query("state", order="key asc")
                   if str(r["key"]).startswith("curiosity.")]
    assert len(curiosities) == 1

    #: THE MOMENT ROWS, by the event name the WRITER uses -- read from
    #: `mind.residents` rather than typed, because a reader that guesses an
    #: event name gets an empty list and an empty list passes nothing.
    from mind.residents import MOMENT_EVENT

    rows = [json.loads(r["json"]) if isinstance(r["json"], str) else r["json"]
            for r in store.query("ledger", order="id asc")]
    moments = [m for m in rows if m.get("event") == MOMENT_EVENT]
    assert len(moments) == 4, [m.get("source") for m in moments]
    #: NOTE, REFLECT, REMEMBER and GOAL, each tagged so becoming can tell the
    #: inner life's jottings from the lived ground (personality.md 7.3).
    assert {m["source"] for m in moments} == {
        il.SOURCE, f"{il.SOURCE}_reflect", f"{il.SOURCE}_remember", f"{il.SOURCE}_goal"}
    assert all(str(m["source"]).startswith(il.SOURCE) for m in moments)


def test_THE_FRAME_SHOWS_THE_MODEL_THE_MOMENTS_IT_MUST_CHOOSE_FROM():
    """A CLOSED SET THE MODEL HAS NOT BEEN SHOWN IS A SET IT CANNOT HIT.

    The first frame asked for `IDEA <subject> | <moment>` and named no
    moments, so every idea would have been dropped by the vocabulary check
    and the faculty would have produced feelings and notes and NO ideas --
    exactly the half of decision 71 Ryan named last. The frame reads the
    agenda's own tuple, so a sixth moment reaches the prompt the day it
    reaches the enum.
    """
    from mind.agenda import MOMENTS

    for moment in MOMENTS:
        assert moment in il.FRAME, moment


def test_A_FEEL_WITH_A_TAG_THE_MOOD_ENGINE_DOES_NOT_HAVE_IS_DROPPED(store):
    """The vocabulary is checked where it lives. `raise_episode` ignores an
    unknown tag SILENTLY, so a faculty that did not check would report a
    feeling it never had."""
    from mind.mood import tick as mood_tick

    mood_tick(store, NOW)
    _r, effects, _p, _t = il.deliver.parse_output(
        "FEEL ecstatic 0.9", effect_re=il.deliver.INNER_LIFE_RE)
    counts = il.apply_effects(store, effects, now=NOW, ideas_left=8)
    assert counts["FEEL"] == 0 and counts["dropped"] == 1


def test_AN_IDEA_WITH_A_MOMENT_THE_AGENDA_DOES_NOT_HAVE_IS_DROPPED(store):
    _r, effects, _p, _t = il.deliver.parse_output(
        "IDEA say hello | whenever", effect_re=il.deliver.INNER_LIFE_RE)
    counts = il.apply_effects(store, effects, now=NOW, ideas_left=8)
    assert counts["IDEA"] == 0 and counts["dropped"] == 1
    from mind.agenda import load as load_agenda
    assert (load_agenda(store).get("items") or []) == []


@pytest.mark.parametrize("line", [
    "RESOLVE curiosity.kettle",
    "RESOLVE curiosity.kettle |",
    "RESOLVE | https://example.invalid",
])
def test_A_RESOLVE_WITHOUT_A_SOURCE_IS_REFUSED_AT_THE_PARSER(line):
    """Brief 181 step 3: a resolution with no citation is the model marking
    its own homework."""
    _r, effects, _p, _t = il.deliver.parse_output(line, effect_re=il.deliver.INNER_LIFE_RE)
    assert effects == []


def test_A_RESOLVE_OF_A_CURIOSITY_NOBODY_ASKED_IS_REFUSED(store):
    """The model can name a key it never saw, exactly as it can name a tool
    it was never offered."""
    _r, effects, _p, _t = il.deliver.parse_output(
        "RESOLVE curiosity.nothing | https://example.invalid/x",
        effect_re=il.deliver.INNER_LIFE_RE)
    counts = il.apply_effects(store, effects, now=NOW, ideas_left=8)
    assert counts["RESOLVE"] == 0 and counts["dropped"] == 1


def test_A_RESOLVE_WITH_A_SOURCE_CLOSES_THE_CURIOSITY_IT_NAMES(store):
    from brain.mind_loop import route_effects

    key = route_effects.note_curiosity(store, "why does the kettle whistle", now=NOW)
    assert key is not None
    _r, effects, _p, _t = il.deliver.parse_output(
        f"RESOLVE {key} | https://example.invalid/kettles",
        effect_re=il.deliver.INNER_LIFE_RE)
    counts = il.apply_effects(store, effects, now=NOW, ideas_left=8)
    assert counts["RESOLVE"] == 1 and counts["dropped"] == 0
    row = il._state(store, key) or {}
    assert row.get("status") == "resolved"
    assert row.get("resolved_source") == "https://example.invalid/kettles"


def test_THE_IDEA_BUDGET_STOPS_AT_ITS_LIMIT_INSIDE_ONE_PASS(store):
    lines = "\n".join(f"IDEA subject {n} | pause_after_speech" for n in range(5))
    _r, effects, _p, _t = il.deliver.parse_output(lines, effect_re=il.deliver.INNER_LIFE_RE)
    counts = il.apply_effects(store, effects, now=NOW, ideas_left=2)
    assert counts["IDEA"] == 2 and counts["dropped"] == 3


# ====================================================================
# the registration, the guards, the budgets and one pass end to end
# ====================================================================


class SchedulerDouble:
    """`add_job` with the REAL signature, asserted below.

    A double of a registry mirrors the real signature or the test counts what
    the caller's `except` swallowed: task 136 D2's scheduler double was
    missing one keyword and nine registrations went into an except, so the job
    count came out wrong and nothing said why.
    """

    def __init__(self) -> None:
        self.jobs: list[JobSpec] = []
        self.handlers: dict[str, object] = {}
        self.armed: list[tuple[str, float]] = []

    def add_job(self, spec, handler=None, *, delay_s=None, now=None):
        self.jobs.append(spec)
        if handler is not None:
            self.handlers[spec.handler or spec.name] = handler
        if delay_s is not None:
            self.armed.append((spec.name, float(delay_s)))
        return spec

    def schedule_in(self, name, delay_s, *, now=None):
        self.armed.append((name, float(delay_s)))


def _shape(fn):
    """A signature's NAMES, KINDS and DEFAULTS -- not its annotations.

    The real `add_job` is annotated and a double need not be; what must match
    is what a CALLER can pass, which is these three.
    """
    return [(p.name, p.kind, p.default)
            for p in inspect.signature(fn).parameters.values()]


def test_THE_SCHEDULER_DOUBLE_MIRRORS_THE_REAL_add_job():
    assert _shape(SchedulerDouble.add_job) == _shape(Scheduler.add_job)


def make_loop(store, *, engine=None, asleep=None, **kw):
    return MindLoop(store=store, gateway=None, engine=engine,
                    config=MindConfig(enabled=True, **kw),
                    clock=lambda: NOW, asleep=asleep)


def test_THE_KNOB_OFF_REGISTERS_NOTHING_AND_THE_TRIGGERS_FIRE_NOTHING(store):
    """THE REVERSE-APPLY, which for a new faculty is its ABSENCE (brief step 6).

    All four trigger rows are written and the job is not registered, so
    nothing can read them. The arm matters because "the knob is off" and "the
    faculty is broken" must not look the same: with the knob off there is no
    handler at all, and that is asserted rather than inferred from a quiet
    log.
    """
    write_scene(store, ended=True)
    write_object_enter(store)
    write_briefing(store, "2026-10-14T22:17:00Z")
    write_restless(store, 0.9)

    scheduler = SchedulerDouble()
    loop = make_loop(store, inner_life=False)
    assert il.register_jobs(scheduler, loop) == []
    assert scheduler.jobs == [] and scheduler.handlers == {}
    assert getattr(loop, "inner_life", None) is None
    #: and the rows are still there, unread: no cursor was written either, so
    #: turning the knob on later finds the events waiting.
    assert read_state(store, il.STATE) is None


def test_THE_KNOB_ON_REGISTERS_ONE_QUIET_POLLING_JOB(store):
    scheduler = SchedulerDouble()
    loop = make_loop(store, inner_life=True)
    assert il.register_jobs(scheduler, loop) == [il.JOB]
    (spec,) = scheduler.jobs
    assert spec.name == il.JOB and spec.every_s == il.POLL_S
    assert spec.quiet is True, "it ticks every minute; the ledger is never pruned"
    assert spec.wall_cap_s > il.PASS_TIMEOUT_S, (
        "a cap under the pass's own deadline cancels the handler mid-pass and "
        "loses the whole row (scheduler.py:389)")
    assert il.JOB in scheduler.handlers


# ------------------------------------------------------------- the guards


async def test_NO_PASS_WHILE_A_RUN_IS_IN_FLIGHT(store):
    write_scene(store, ended=True)
    loop = make_loop(store, engine=object(), inner_life=True)
    #: `admission` is the probe the engine wires in production (`SpeechHold`'s
    #: fifth holder): a run ALIVE on his session, which `hold()` does not set.
    loop._hold.admission = lambda: True
    faculty = il.InnerLife(loop)
    got = await faculty.run()
    assert got["skipped"] == "a run is in flight"
    assert got["trigger"] == il.TRIGGER_ENDED
    #: **THE EVENT IS STILL ARMED**: it has not been thought about, so the
    #: next free tick finds it. Disarming on a block would make every busy
    #: minute silently eat a trigger.
    #:
    #: TASK 186: the LEVEL is written even on a blocked tick -- that is the
    #: fold that stops a standing flag re-arming -- so the state row exists
    #: and the assertion is about `armed`, not about the row's absence.
    saved = read_state(store, il.STATE) or {}
    assert saved["armed"].get(il.TRIGGER_ENDED)
    assert saved["levels"] == {"ended": True}


async def test_NO_PASS_INSIDE_120_S_OF_HIS_TURN(store):
    write_scene(store, ended=True)
    his_ts = write_his_turn(store, source="voice")
    at = il._epoch(his_ts)
    loop = MindLoop(store=store, gateway=None, engine=object(),
                    config=MindConfig(enabled=True, inner_life=True),
                    clock=lambda: at + il.MIN_SINCE_HIS_TURN_S - 1.0)
    got = await il.InnerLife(loop).run()
    assert "since his last turn" in got["skipped"], got
    #: and one second the other side of the bound, the same tick passes the
    #: guard (it goes on to the engine, which this loop does not have).
    loop_after = MindLoop(store=store, gateway=None, engine=None,
                          config=MindConfig(enabled=True, inner_life=True),
                          clock=lambda: at + il.MIN_SINCE_HIS_TURN_S + 1.0)
    assert (await il.InnerLife(loop_after).run())["skipped"] == "no engine"


async def test_NO_PASS_WHILE_RESTING_driven_by_the_production_rest_scalar(store):
    """TASK 171's lesson: the fixture reaches sleep by the production path.

    `rest_scalar_at(1.0)` solves `w` through the scalar's own formula and lets
    `_recompute` set `resting`, because a fixture that assigns the boundary
    lands on the one `w` where depth is 1.0 and `resting` is still False.
    """
    from tests.conftest import rest_scalar_at

    write_scene(store, ended=True)
    scalar = rest_scalar_at(1.0)
    assert scalar.resting is True, "the fixture must really be asleep"
    loop = make_loop(store, engine=object(), inner_life=True,
                     asleep=lambda: scalar.resting)
    assert (await il.InnerLife(loop).run())["skipped"] == "resting"
    assert (read_state(store, il.STATE) or {})["armed"].get(il.TRIGGER_ENDED)

    awake = rest_scalar_at(0.0)
    assert awake.resting is False
    loop_awake = make_loop(store, engine=None, inner_life=True,
                           asleep=lambda: awake.resting)
    assert (await il.InnerLife(loop_awake).run())["skipped"] == "no engine"


# ------------------------------------------------------------ the budgets


def _pass_rows(store, n: int, *, at: float, run_id: bool = True) -> None:
    """`n` rows this faculty would have written. TASK 186: a PASS carries a
    `run_id` -- that is the predicate the cap counts, and a row without one
    is a refusal or a block, which must not count."""
    for i in range(n):
        payload = {"event": il.LEDGER_EVENT, "at": at - i,
                   "trigger": il.TRIGGER_QUIET, "effects": {}}
        if run_id:
            payload["run_id"] = f"r{i:012d}"
        store.append("ledger", {"source": il.LEDGER_SOURCE, "json": payload},
                     writer="test")


async def test_THE_PASS_CAP_REFUSES_THE_NEXT_ONE_AND_WRITES_A_ROW(store):
    write_scene(store, ended=True)
    _pass_rows(store, il.PASSES_PER_HOUR, at=NOW - 10)
    assert il.passes_this_hour(store, now=NOW) == il.PASSES_PER_HOUR
    loop = make_loop(store, engine=object(), inner_life=True)
    got = await il.InnerLife(loop).run()
    assert got["skipped"] == "capped" and got["used"] == il.PASSES_PER_HOUR
    rows = [json.loads(r["json"]) if isinstance(r["json"], str) else r["json"]
            for r in store.query("ledger", order="id asc")]
    capped = [r for r in rows if r.get("capped")]
    assert len(capped) == 1 and capped[0]["capped"] == "passes"
    #: **THE EVENT STAYS ARMED ON A CAP** (task 186): the hour is full, so
    #: the thought happens when the window clears rather than being spent by
    #: an hour that could not take it.
    assert (read_state(store, il.STATE) or {})["armed"].get(il.TRIGGER_ENDED)


def test_THE_CAP_IS_A_WINDOW_not_a_total(store):
    _pass_rows(store, il.PASSES_PER_HOUR, at=NOW - il.PASS_WINDOW_S - 60)
    assert il.passes_this_hour(store, now=NOW) == 0


def test_THE_CAPS_FAIL_CLOSED_WHEN_THE_LEDGER_CANNOT_BE_READ():
    """An unreadable hour is not an empty one: returning 0 would uncap the
    faculty for as long as the ledger stayed unreadable."""
    class Broken:
        @property
        def _conn(self):
            raise RuntimeError("no store")

    assert il.passes_this_hour(Broken(), now=NOW) == il.PASSES_PER_HOUR
    assert il.ideas_today(Broken(), now=NOW) == il.IDEAS_PER_DAY


def test_THE_IDEA_CAP_IS_COUNTED_OFF_THE_ROWS_OWN_EFFECT_COUNTS(store):
    for n in (3, 4):
        store.append("ledger", {"source": il.LEDGER_SOURCE,
                                "json": {"event": il.LEDGER_EVENT, "at": NOW - 100,
                                         "trigger": il.TRIGGER_QUIET,
                                         "effects": {"IDEA": n, "NOTE": 1}}},
                     writer="test")
    assert il.ideas_today(store, now=NOW) == 7


# ------------------------------------------------------- one pass, for real


class ScriptedGateway:
    """`stream_turn` yields the deltas given for each successive request."""

    def __init__(self, *replies) -> None:
        self.replies = list(replies)
        self.requests: list[object] = []

    def stream_turn(self, req):
        self.requests.append(req)
        reply = self.replies.pop(0) if self.replies else ""
        return self._run(reply)

    async def _run(self, reply):
        if reply is None:
            await asyncio.Event().wait()
        if reply:
            yield TextDelta(text=reply)

    async def aclose(self) -> None:
        pass


def make_engine(store, gateway, **kw):
    kw.setdefault("merge_window_s", 0.0)
    return RunEngine(store=store, gateway=gateway, broadcast=lambda s, f: None,
                     clock=ManualClock(1000.0), **kw)


async def test_ONE_PASS_END_TO_END_lands_its_effects_and_writes_ONE_ROW(store):
    """The trigger, the turn, the grammar, the effects, the row -- in one go,
    through the real `RunEngine` with a scripted gateway. Nothing reaches the
    robot: the pass runs on `reachy-iv` and the sink is a lambda."""
    from mind.mood import tick as mood_tick

    mood_tick(store, NOW)
    write_scene(store, ended=True)
    gateway = ScriptedGateway(GRAMMAR.replace("| lull", "| pause_after_speech"))
    engine = make_engine(store, gateway)
    loop = make_loop(store, engine=engine, inner_life=True)
    got = await il.InnerLife(loop).run()

    assert got["trigger"] == il.TRIGGER_ENDED
    assert got["state"].value if hasattr(got["state"], "value") else got["state"]
    assert got["effects"]["NOTE"] == 1 and got["effects"]["IDEA"] == 1

    #: THE TURN: the robot's own session, read-only, ambient on the wire.
    (request,) = gateway.requests
    turn = il.InnerLife(loop).turn(il.Trigger("k", "w", "o"))
    assert turn.session_id == "reachy-iv" and turn.read_only is True
    assert turn.via is None and turn.wire_priority == 1

    #: ONE ROW, and it carries counts and NEVER a word of what was thought.
    rows = [json.loads(r["json"]) if isinstance(r["json"], str) else r["json"]
            for r in store.query("ledger", order="id asc")]
    passes = [r for r in rows if r.get("event") == il.LEDGER_EVENT]
    assert len(passes) == 1
    row = passes[0]
    assert row["trigger"] == il.TRIGGER_ENDED
    assert row["effects"]["NOTE"] == 1
    assert row["run_id"] and isinstance(row["ms"], int)
    for word in ("kettle", "kitchen", "whistle"):
        assert word not in json.dumps(row), f"the row carries the text: {word}"

    #: DISARMED, so the next tick does not think about the same ending again
    #: -- and the level is remembered, so the standing flag does not re-arm.
    saved = read_state(store, il.STATE) or {}
    assert not saved["armed"].get(il.TRIGGER_ENDED)
    assert saved["levels"] == {"ended": True}
    assert (await il.InnerLife(loop).run())["skipped"] == "no trigger"


async def test_A_PASS_WITH_NOTHING_TO_SAY_WRITES_ITS_ROW_AND_NO_EFFECTS(store):
    """Silence is an outcome, not an absence: the row says the pass happened
    and that it changed nothing. A faculty whose quiet passes left no row
    would read as a faculty that never ran."""
    write_scene(store, ended=True)
    engine = make_engine(store, ScriptedGateway("I have nothing to add."))
    loop = make_loop(store, engine=engine, inner_life=True)
    got = await il.InnerLife(loop).run()
    assert set(got["effects"].values()) == {0}, got["effects"]
    rows = [json.loads(r["json"]) if isinstance(r["json"], str) else r["json"]
            for r in store.query("ledger", order="id asc")]
    passes = [r for r in rows if r.get("event") == il.LEDGER_EVENT]
    #: THE ROW CARRIES ONLY WHAT HAPPENED: zeros are dropped, so `effects: {}`
    #: reads as "a pass that changed nothing" and a reader counting kinds
    #: never has to tell a 0 from an absence on this row.
    assert len(passes) == 1 and passes[0]["effects"] == {}


async def test_THE_PASS_YIELDS_WHILE_THE_ROBOT_IS_SPEAKING(store):
    """6.1's yield rule: an ambient consumer does not think through the end
    of the robot's own sentence. Two holds, both asked."""
    write_scene(store, ended=True)
    loop = make_loop(store, engine=object(), inner_life=True)
    loop._hold.hold("speaking", run_id="r1")
    assert loop.held() is True
    got = await il.InnerLife(loop).run()
    assert got["skipped"] == "held"
    assert (read_state(store, il.STATE) or {})["armed"].get(il.TRIGGER_ENDED)
    loop._hold.release("speaking")
    #: and with the hold released the same tick gets past the valve
    assert (await il.InnerLife(make_loop(store, engine=None, inner_life=True)).run()
            )["skipped"] == "no engine"


# ------------------------------------------------------------- the firewall


def test_THE_INNER_LIFES_MOMENTS_ARE_REFLECTIVE_AND_NOT_LIVED():
    """personality.md section 8's first firewall: "reflective is not lived".

    A thought the robot had about a conversation is not a thing that happened
    in the room. Without this the nightly pass treats its own jottings as
    evidence about the world, which is emergence feeding on itself.
    """
    from mind.residents import INNER_LIFE_SOURCES, REFLECTIVE_SOURCES

    assert set(il.MOMENT_SOURCES) == set(INNER_LIFE_SOURCES)
    assert INNER_LIFE_SOURCES <= REFLECTIVE_SOURCES


def test_EVERY_SOURCE_THE_FACULTY_WRITES_IS_DECLARED(store):
    """The writer against the declaration, so a fifth tag cannot appear in a
    row without appearing in the firewall -- the `row_keys` shape."""
    from mind.mood import tick as mood_tick
    from mind.residents import INNER_LIFE_SOURCES, MOMENT_EVENT

    mood_tick(store, NOW)
    _r, effects, _p, _t = il.deliver.parse_output(
        GRAMMAR.replace("| lull", "| pause_after_speech"),
        effect_re=il.deliver.INNER_LIFE_RE)
    il.apply_effects(store, effects, now=NOW, ideas_left=8)
    rows = [json.loads(r["json"]) if isinstance(r["json"], str) else r["json"]
            for r in store.query("ledger", order="id asc")]
    written = {r["source"] for r in rows if r.get("event") == MOMENT_EVENT}
    assert written and written <= INNER_LIFE_SOURCES, written


#: **TASK 183 MOVED THIS FILE'S TWO-COPY ARM OUT.** It asserted the two
#: definitions equal; the set now has ONE owner and the pin lives in
#: `tests/rules/test_reflective_sources_owner.py` with BOTH bounds -- one
#: definition AND at least two production importers, because an upper bound
#: alone is satisfied by a constant nobody uses (gx10-1's find: before 183
#: the tree held two definitions and ZERO production imports). What stays
#: here is the assertion that is about THIS faculty: its moment sources are
#: reflective.


def test_THE_PASS_RUNS_ON_A_SESSION_RECALL_DOES_NOT_READ():
    """`reachy-iv` stays out of recall (brief step 5). Asserted against
    recall's own declared sources and the session the turn carries."""
    from brain.context.recall import LEDGER_SOURCES
    from brain.mind_loop.deliver import PROPOSER_SESSION

    assert PROPOSER_SESSION == "reachy-iv"
    #: recall reads the LEDGER by source, and this faculty's rows are not in
    #: that list: its bookkeeping is not handed back to the model as memory.
    assert il.LEDGER_SOURCE not in LEDGER_SOURCES


# ======================================================================
# TASK 186: the cap counted its own refusals, and the trigger fired on a level
# ======================================================================
#
# The first live read, gx10-1, 2026-10-15: six passes 06:01-06:06Z, then 50
# consecutive refused ticks with `used` climbing 6, 7, 8 ... 55, one a
# minute, every row `capped='passes'`. Two defects compounding -- the cap
# counted the rows its own refusals wrote, and the trigger re-fired on a
# standing flag -- and both are in code I wrote a warning comment above.


def test_THE_CAP_COUNTS_PASSES_AND_NOT_ITS_OWN_REFUSALS(store):
    """THE LIVE DEFECT, pinned. Six passes and sixty refusals leave used at 6."""
    _pass_rows(store, il.PASSES_PER_HOUR, at=NOW - 600)
    assert il.passes_this_hour(store, now=NOW) == 6

    #: sixty refused ticks, as the field wrote them: a row with `capped` and
    #: NO `run_id`.
    for i in range(60):
        store.append("ledger", {"source": il.LEDGER_SOURCE,
                                "json": {"event": il.LEDGER_EVENT, "at": NOW - 60 + i,
                                         "trigger": il.TRIGGER_ENDED,
                                         "capped": "passes", "used": 6 + i}},
                     writer="test")
    assert il.passes_this_hour(store, now=NOW) == 6, (
        "the cap counted its own refusals: an instrument that counts itself")


def test_THE_CAP_COUNTS_BY_RUN_ID_so_a_BLOCKED_or_REFUSED_row_is_not_a_pass(store):
    """The predicate is POSITIVE -- a row that reached the model -- so a row
    shape added later is excluded by default rather than admitted."""
    _pass_rows(store, 3, at=NOW - 100, run_id=False)
    assert il.passes_this_hour(store, now=NOW) == 0
    _pass_rows(store, 3, at=NOW - 100, run_id=True)
    assert il.passes_this_hour(store, now=NOW) == 3


async def test_A_REFUSAL_EPISODE_IS_ONE_ROW_AND_ITS_CLOSE_SAYS_HOW_LONG(store):
    """Brief 186 step 2. Sixty refused ticks wrote sixty rows in the field;
    a census then has to subtract its own instrument's noise."""
    write_scene(store, ended=True)
    _pass_rows(store, il.PASSES_PER_HOUR, at=NOW - 600)
    loop = make_loop(store, engine=object(), inner_life=True)
    faculty = il.InnerLife(loop)

    for tick in range(10):
        got = await faculty.run()
        assert got["skipped"] == "capped"
        assert got["capped_ticks"] == tick + 1

    rows = [json.loads(r["json"]) if isinstance(r["json"], str) else r["json"]
            for r in store.query("ledger", order="id asc")]
    capped = [r for r in rows if r.get("capped") == "passes"]
    assert len(capped) == 1, f"{len(capped)} rows for one refusal episode"
    assert capped[0]["used"] == il.PASSES_PER_HOUR

    #: AND THE CLOSE IS ONE ROW SAYING HOW LONG, which is the fact the sixty
    #: rows could not state: "refused for N ticks" rather than N rows.
    faculty._cap_cleared(NOW + 600)
    rows = [json.loads(r["json"]) if isinstance(r["json"], str) else r["json"]
            for r in store.query("ledger", order="id asc")]
    cleared = [r for r in rows if r.get("capped") == "cleared"]
    assert len(cleared) == 1
    assert cleared[0]["ticks"] == 10 and cleared[0]["for_s"] == 600.0


async def test_THE_SEVENTH_PASS_RUNS_WHEN_THE_WINDOW_CLEARS(store):
    """The other half of step 1: the event stays armed through the cap, so
    the thought happens late rather than never."""
    write_scene(store, ended=True)
    _pass_rows(store, il.PASSES_PER_HOUR, at=NOW - 600)
    gateway = ScriptedGateway("NOTE a thought that waited")
    engine = make_engine(store, gateway)
    loop = make_loop(store, engine=engine, inner_life=True)
    faculty = il.InnerLife(loop)
    assert (await faculty.run())["skipped"] == "capped"

    #: the window moves past the six passes; nothing else changes.
    later = NOW + il.PASS_WINDOW_S + 1
    loop.now = lambda: later
    faculty.now = lambda: later
    got = await faculty.run()
    assert got.get("run_id"), got
    assert got["effects"]["NOTE"] == 1


def test_THE_DROPS_ARE_COUNTED_BY_REASON_not_as_a_bare_number(store):
    """Brief 186 step 4's instrument. The sixth live pass dropped one line
    and the row could only say `1`; a hallucinated mood tag, an invented
    moment and a resolution with no curiosity are three different repairs."""
    from mind.mood import tick as mood_tick

    mood_tick(store, NOW)
    text = "\n".join([
        "FEEL ecstatic 0.9",
        "IDEA something | whenever",
        "RESOLVE curiosity.nothing | https://example.invalid/x",
        "NOTE a real one",
    ])
    _r, effects, _p, _t = il.deliver.parse_output(text, effect_re=il.deliver.INNER_LIFE_RE)
    counts = il.apply_effects(store, effects, now=NOW, ideas_left=8)
    assert counts["dropped"] == 3
    assert counts["drops"] == {
        "feel_unknown_tag": 1,
        "idea_unknown_moment": 1,
        "resolve_no_such_curiosity": 1,
    }
    assert counts["NOTE"] == 1


def test_A_LINE_THE_PARSER_REFUSES_IS_COUNTED_so_the_row_can_say_IT_TRIED():
    """A malformed line never reaches the applier, so `effects` and `dropped`
    both miss it: "the model wrote no IDEA" and "it wrote one the parser
    refused" were the same row. They are different findings about the model."""
    text = "IDEA no pipe at all\nRESOLVE a key with no source\nNOTE fine"
    _r, effects, _p, _t = il.deliver.parse_output(text, effect_re=il.deliver.INNER_LIFE_RE)
    assert [e["kind"] for e in effects] == ["NOTE"]
    assert il.deliver.malformed_effects(text, effect_re=il.deliver.INNER_LIFE_RE) == 2
    #: and a well-formed output counts zero, so the number is a reading and
    #: not a constant
    assert il.deliver.malformed_effects(
        "IDEA a thing | lull\nNOTE fine", effect_re=il.deliver.INNER_LIFE_RE) == 0


def test_THE_FRAME_ASKS_FOR_AN_IDEA_in_the_words_of_decision_71():
    """Six live passes produced feelings, notes and reflections and ZERO
    ideas. The frame listed IDEA among seven options and the trigger's line
    said only "think about what was said", so nothing ever asked for one."""
    assert "IDEA" in il.FRAME
    assert "worth returning to" in il.FRAME
    #: and the trigger that fired all six times asks for it too
    trigger = il.choose_trigger(
        il.Readings(scene_ended=True, scene_ts=TS), {"armed": {il.TRIGGER_ENDED: TS}},
        now=NOW)
    assert trigger is not None and "worth returning to later" in trigger.observation
