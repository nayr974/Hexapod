"""BRIEF 535 (decision 198): timers. At its time the robot wakes and does what
was asked, whoever is or is not there.

Ryan: "can we also add a "timer" feature? In this case, the robot will actively
wake and do what it was asked even if nobody is around". A timer is a KIND in
513's ledger and tool; a task ("remind me") still only becomes due and waits.

Doubles only: a temp-file store, the real `RunEngine` and `GateStack` over a
scripted gateway, a `ManualClock` for the engine and a list clock for the
firer. Every instant is derived from a robot-day computed from the clock the
run is under (`_day`), so `make test-clock` walks it; no date literal, no
wall-clock sleep.
"""

from __future__ import annotations

import asyncio
import dataclasses
import datetime as dt
import json
import time
from typing import Any
from zoneinfo import ZoneInfo

import pytest
from brain.body.mute import SOURCE_VOICE, MuteSwitch
from brain.mind_loop import timers as timers_mod
from brain.store import Store
from brain.tools import ToolContext, ToolRegistry
from brain.tools import memory as memory_tool
from brain.tools.config import ToolsConfig
from brain.turn import ManualClock, RunState, Turn
from brain.turn.engine import RunEngine
from brain.turn.gates import MODE_ENFORCE, MODE_OFF, GateConfig, GateStack
from brain.turn.states import Admission
from mind.common import DEFAULT_TZ, read_state

from mind import intentions
from tests.conftest import rest_sink_to

pytestmark = pytest.mark.asyncio

SESSION = "reachy"
TZ = DEFAULT_TZ
HIS_REPLY = "Half past four, by my reckoning."
TIMER_REPLY = "Your pasta timer is up."


@pytest.fixture
def store(tmp_path):
    with Store.open(tmp_path / "timers-535.db") as handle:
        yield handle


def _day(offset: int = 0) -> dt.date:
    local = dt.datetime.fromtimestamp(time.time(), ZoneInfo(TZ)) - dt.timedelta(hours=4)
    return local.date() - dt.timedelta(days=3) + dt.timedelta(days=offset)


def at(day: dt.date, hhmm: str) -> float:
    hour, minute = (int(p) for p in hhmm.split(":"))
    return dt.datetime(day.year, day.month, day.day, hour, minute,
                       tzinfo=ZoneInfo(TZ)).timestamp()


@pytest.fixture
def day() -> dt.date:
    """The robot-day, read ONCE per test, at the test's own time. Never at
    import: a full suite imports this file minutes before it runs it, and a
    04:00-local turnover in between made T0 and the test's own day disagree by
    one (2026-11-28, gx10-1; pinned by the last test in this file)."""
    return _day()


@pytest.fixture
def t0(day: dt.date) -> float:
    return at(day, "14:00")


class Gateway:
    """Each stream waits on its own gate (open unless `hold` names its index),
    then says its scripted line."""

    def __init__(self, replies: list[str], hold: tuple[int, ...] = ()) -> None:
        self.replies = list(replies)
        self.requests: list[Any] = []
        self.gates: dict[int, asyncio.Event] = {}
        self.hold = hold

    def stream_turn(self, req):
        index = len(self.requests)
        self.requests.append(req)
        gate = self.gates.setdefault(index, asyncio.Event())
        if index not in self.hold:
            gate.set()
        return self._run(index, gate)

    async def _run(self, index: int, gate: asyncio.Event):
        from brain.gateway import TextDelta

        await gate.wait()
        yield TextDelta(text=self.replies[min(index, len(self.replies) - 1)])

    def release(self, index: int) -> None:
        self.gates.setdefault(index, asyncio.Event()).set()

    async def aclose(self) -> None:
        pass


class Sink:
    def __init__(self) -> None:
        self.frames: list[dict] = []

    def __call__(self, session_id: str, frame: dict) -> None:
        self.frames.append(dict(frame))

    def of(self, kind: str) -> list[dict]:
        return [f for f in self.frames if f.get("type") == kind]


def gates(store, t0: float, **knobs) -> GateStack:
    knobs.setdefault("addressing_mode", MODE_OFF)
    knobs.setdefault("rest_mode", MODE_ENFORCE)
    return GateStack(config=dataclasses.replace(GateConfig(), **knobs), store=store,
                     clock=ManualClock(), wall_clock=lambda: t0)


def engine_for(store, gateway, *, gate=None):
    sink = Sink()
    engine = RunEngine(store=store, gateway=gateway, broadcast=sink,
                       clock=ManualClock(1_000.0), gate=gate)
    return engine, sink


class Clock:
    def __init__(self, now: float) -> None:
        self.now = now

    def __call__(self) -> float:
        return self.now


#: BRIEF 677: a task he set is changed or cancelled only on his asking turn,
#: so a change or remove here runs on a run of its own whose turn asks for it.
_ASKS = [0]


def _his_ask(store: Any, arguments: dict[str, Any], run_id: str) -> str:
    if arguments.get("action") not in ("change", "remove"):
        return run_id
    got, _ = intentions.find_task(intentions.load(store), ident=arguments.get("id"),
                                  what=arguments.get("what"),
                                  done_too=bool(arguments.get("later")))
    if got is None:
        return run_id
    _ASKS[0] += 1
    run_id = f"{run_id}-ask-{_ASKS[0]}"
    label = (got.get("timer") or {}).get("label") or ""
    store.append("turns", {"session_id": SESSION, "role": "user", "source": "voice",
                           "run_id": run_id,
                           "text": f"please change or cancel {got.get('do')} {label}"},
                 writer="test")
    return run_id


async def atool(store: Any, arguments: dict[str, Any], *, now: float) -> dict[str, Any]:
    ctx = ToolContext(store=store, session_id=SESSION,
                      run_id=_his_ask(store, arguments, "run-535"))
    reg = ToolRegistry()
    reg.register_family("memory", memory_tool.build(ToolsConfig.from_env({})))
    memory_tool.TASK_CLOCK[0] = lambda: now
    try:
        return (await reg.execute("task", json.dumps(arguments), ctx)).result
    finally:
        memory_tool.TASK_CLOCK[0] = time.time


async def pasta(store, t0: float, minutes: float = 25) -> dict[str, Any]:
    out = await atool(store, {"action": "schedule", "kind": "timer", "in_minutes": minutes,
                              "label": "pasta"}, now=t0)
    assert out["ok"], out
    assert out["kind"] == "timer"
    return out


def rows_of(store) -> list[dict[str, Any]]:
    return list((read_state(store, intentions.STATE) or {}).get("intentions") or ())


def row(store, ident: str) -> dict[str, Any]:
    return next(r for r in rows_of(store) if r["id"] == ident)


def timer_user_rows(store) -> list[dict]:
    return [r for r in store.query("turns", order="id asc")
            if r.get("role") == "user" and r.get("source") == "timer"]


def spoken(store) -> list[str]:
    return [str(r["text"]) for r in store.query("turns", order="id asc")
            if r.get("role") == "assistant" and r.get("text")]


async def fire(firer, engine, clock: Clock, when: float) -> dict[str, Any]:
    clock.now = when
    got = await firer.tick()
    await engine.drain()
    return got


# ------------------------------------------------------------ (2) it fires


async def test_a_timer_FIRES_ALOUD_IN_AN_EMPTY_ROOM_and_the_row_says_asked_fired_late(store, t0):
    out = await pasta(store, t0)
    gateway = Gateway([TIMER_REPLY])
    engine, sink = engine_for(store, gateway, gate=gates(store, t0))
    clock = Clock(t0 + 60)
    firer = timers_mod.TimerFirer(store, lambda: engine, session_id=SESSION, clock=clock)

    #: Not yet: a minute in, nothing fires and nothing is due.
    assert (await fire(firer, engine, clock, t0 + 60))["submitted"] == []
    assert not gateway.requests
    #: Nobody in the room: no `person.enter`, no room row at all.
    assert not store.query("ledger", where={"source": "perception"})

    got = await fire(firer, engine, clock, t0 + 25 * 60 + 2)
    assert [s["admission"] for s in got["submitted"]] == [Admission.RUN_NOW.value]
    await fire(firer, engine, clock, t0 + 25 * 60 + 5)  # settles from the store

    assert spoken(store) == [TIMER_REPLY]
    [user] = timer_user_rows(store)
    assert "pasta" in user["text"] and "[timer]" in user["text"]
    done = row(store, out["id"])
    assert done["status"] == "fired"
    [entry] = done["timer"]["fires"]
    assert entry["asked"] == pytest.approx(t0 + 25 * 60)
    assert entry["late_s"] == pytest.approx(entry["fired"] - entry["asked"])
    assert entry["run_id"] == got["submitted"][0]["run_id"]
    fired_rows = [r["json"] for r in store.query("ledger", where={"source": "intentions"})
                  if r["json"].get("event") == "timer_fired"]
    assert len(fired_rows) == 1 and "late_s" in fired_rows[0]


async def test_it_fires_FROM_A_NAP_and_wakes_the_robot_first(store, t0):
    await pasta(store, t0)
    stack = gates(store, t0)
    rest_sink_to(stack.rest, 1.0)
    assert stack.rest.asleep
    gateway = Gateway([TIMER_REPLY])
    engine, sink = engine_for(store, gateway, gate=stack)
    #: The control: the robot's own impulse is refused in its sleep.
    run_id, admission = await engine.submit(Turn(text="a remark", trigger="proactive",
                                                 via=None))
    assert run_id is None and admission is Admission.DROPPED
    clock = Clock(t0 + 25 * 60)
    firer = timers_mod.TimerFirer(store, lambda: engine, session_id=SESSION, clock=clock)
    got = await fire(firer, engine, clock, t0 + 25 * 60)
    assert [s["admission"] for s in got["submitted"]] == [Admission.RUN_NOW.value]
    assert not stack.rest.asleep, "the timer woke it"
    kinds = [f["type"] for f in sink.frames]
    assert "rest" in kinds and kinds.index("rest") < kinds.index("assistant_delta")
    assert spoken(store) == [TIMER_REPLY]


async def test_it_fires_UNDER_BE_QUIET(store, t0):
    await pasta(store, t0)
    stack = gates(store, t0)
    #: "Be quiet": the mute he asked for by voice (501, 511), and the rest
    #: scalar's quiet line -- every volunteering door is shut.
    MuteSwitch(store, broadcast=lambda frame, session=None: 0, writer="brain.test").set(
        True, source=SOURCE_VOICE)
    assert MuteSwitch(store, broadcast=lambda frame, session=None: 0, writer="brain.test").read()
    rest_sink_to(stack.rest, 0.35)
    assert stack.rest.quiet
    gateway = Gateway([TIMER_REPLY])
    engine, _ = engine_for(store, gateway, gate=stack)
    run_id, admission = await engine.submit(Turn(text="a remark", trigger="proactive",
                                                 via=None))
    assert run_id is None, "the control: the robot does not volunteer"
    clock = Clock(t0 + 25 * 60)
    firer = timers_mod.TimerFirer(store, lambda: engine, session_id=SESSION, clock=clock)
    await fire(firer, engine, clock, t0 + 25 * 60)
    assert spoken(store) == [TIMER_REPLY]


# ------------------------------------------- his reply first, never dropped


def _his(text: str, i: int = 0) -> Turn:
    return Turn(text=text, session_id=SESSION, speaker="speaker_1", speaker_epoch="e1",
                trigger="voice", via="voice", client_msg_id=f"m{i}")


async def test_DURING_HIS_REPLY_it_fires_AFTER_the_reply_ends_and_his_words_are_whole(store, t0):
    out = await pasta(store, t0)
    gateway = Gateway([HIS_REPLY, TIMER_REPLY], hold=(0,))
    engine, sink = engine_for(store, gateway)
    his_run, _ = await engine.submit(_his("what time is it"))
    await engine.drain()
    clock = Clock(t0 + 25 * 60)
    firer = timers_mod.TimerFirer(store, lambda: engine, session_id=SESSION, clock=clock)
    got = await fire(firer, engine, clock, t0 + 25 * 60)
    assert [s["admission"] for s in got["submitted"]] == [Admission.QUEUED.value]
    assert len(gateway.requests) == 1, "nothing starts while his reply speaks"
    gateway.release(0)
    await engine.drain()
    await engine.drain()

    terminals = {f["run_id"]: f["state"] for f in sink.of("run_state")}
    assert terminals[his_run] == RunState.FINAL.wire
    assert spoken(store) == [HIS_REPLY, TIMER_REPLY]
    his_text = "".join(f["text"] for f in sink.of("assistant_delta") if f["run_id"] == his_run)
    assert his_text == HIS_REPLY
    users = [r["text"] for r in store.query("turns", order="id asc") if r["role"] == "user"]
    assert "what time is it" in users
    assert not [t for t in users if "what time is it" in t and "timer" in t]
    await fire(firer, engine, clock, t0 + 25 * 60 + 9)
    assert row(store, out["id"])["status"] == "fired"


async def test_it_is_NEVER_DROPPED_BUSY_and_NEVER_MERGED_and_two_timers_both_fire(store):
    gateway = Gateway([HIS_REPLY, TIMER_REPLY, "Your tea timer is up."], hold=(0,))
    engine, sink = engine_for(store, gateway)
    his_run, _ = await engine.submit(_his("it was the director's cut", 0))
    await engine.drain()
    a = Turn(text="[timer] pasta", trigger="timer", via=None, run_id="ta")
    b = Turn(text="[timer] tea", trigger="timer", via=None, run_id="tb")
    assert await engine.submit(a) == ("ta", Admission.QUEUED)
    #: His next fragment inside the merge window still merges with HIS turn.
    merged, _ = await engine.submit(_his("what was the director's cut", 1))
    assert await engine.submit(b) == ("tb", Admission.QUEUED)
    await engine.drain()
    gateway.release(1)  # the merged re-run of his words
    gateway.release(0)
    for _ in range(4):
        await engine.drain()
    states = {f["run_id"]: f["state"] for f in sink.of("run_state")}
    assert states["ta"] == RunState.FINAL.wire and states["tb"] == RunState.FINAL.wire
    users = [r["text"] for r in store.query("turns", order="id asc") if r["role"] == "user"]
    assert not [t for t in users if "director" in t and "timer" in t], users
    assert [r for r in timer_user_rows(store)] and len(timer_user_rows(store)) == 2


# ---------------------------------------------------------- (3), (4) once


async def test_it_fires_ONCE_and_a_restart_after_it_spoke_does_not_fire_it_again(store, t0):
    out = await pasta(store, t0)
    gateway = Gateway([TIMER_REPLY])
    engine, _ = engine_for(store, gateway)
    clock = Clock(t0 + 25 * 60)
    firer = timers_mod.TimerFirer(store, lambda: engine, session_id=SESSION, clock=clock,
                                  boot="a")
    await fire(firer, engine, clock, t0 + 25 * 60)
    #: A restart before this boot settled it: the new boot finds the words.
    again = timers_mod.TimerFirer(store, lambda: engine, session_id=SESSION, clock=clock,
                                  boot="b")
    for step in (5, 60, 3600):
        await fire(again, engine, clock, t0 + 25 * 60 + step)
    assert len(gateway.requests) == 1
    assert len(timer_user_rows(store)) == 1
    assert row(store, out["id"])["status"] == "fired"


async def test_a_claim_lost_in_a_RESTART_fires_ONCE_at_boot_saying_how_late(store, t0):
    out = await pasta(store, t0)

    class Dead:
        """The brain that died holding it: submit took it, nothing ran."""

        async def submit(self, turn):
            return turn.run_id, Admission.QUEUED

    clock = Clock(t0 + 25 * 60)
    dead = timers_mod.TimerFirer(store, lambda: Dead(), session_id=SESSION, clock=clock,
                                 boot="a")
    await dead.tick()
    assert row(store, out["id"]).get("firing")
    #: Three hours later, the brain is back.
    gateway = Gateway([TIMER_REPLY])
    engine, _ = engine_for(store, gateway)
    boot = timers_mod.TimerFirer(store, lambda: engine, session_id=SESSION, clock=clock,
                                 boot="b")
    later = t0 + 25 * 60 + 3 * 3600
    await fire(boot, engine, clock, later)
    await fire(boot, engine, clock, later + 2)
    await fire(boot, engine, clock, later + 60)
    assert len(gateway.requests) == 1
    [user] = timer_user_rows(store)
    assert "3 hours late" in user["text"], user["text"]
    done = row(store, out["id"])
    assert done["status"] == "fired"
    [entry] = done["timer"]["fires"]
    assert entry["late_s"] >= 3 * 3600


async def test_one_MISSED_WHILE_DOWN_fires_at_boot_saying_how_late(store, t0):
    await pasta(store, t0, minutes=10)
    gateway = Gateway([TIMER_REPLY])
    engine, _ = engine_for(store, gateway)
    clock = Clock(t0 + 50 * 60)
    firer = timers_mod.TimerFirer(store, lambda: engine, session_id=SESSION, clock=clock)
    await fire(firer, engine, clock, t0 + 50 * 60)
    [user] = timer_user_rows(store)
    assert "40 minutes late" in user["text"], user["text"]


async def test_a_CANCELLED_timer_never_fires_and_its_row_remains(store, t0):
    out = await pasta(store, t0)
    gone = await atool(store, {"action": "remove", "what": "the pasta timer"}, now=t0 + 60)
    assert gone["ok"], gone
    gateway = Gateway([TIMER_REPLY])
    engine, _ = engine_for(store, gateway)
    clock = Clock(t0 + 26 * 60)
    firer = timers_mod.TimerFirer(store, lambda: engine, session_id=SESSION, clock=clock)
    await fire(firer, engine, clock, t0 + 26 * 60)
    assert not gateway.requests
    assert row(store, out["id"])["status"] == "cancelled"


async def test_a_timer_with_an_ACT_does_the_act_once(store, t0):
    out = await atool(store, {"action": "schedule", "kind": "timer", "in_minutes": 5,
                              "label": "music", "do": "play some jazz"}, now=t0)
    assert out["ok"], out
    gateway = Gateway(["Playing some jazz."])
    engine, _ = engine_for(store, gateway)
    clock = Clock(t0 + 5 * 60)
    firer = timers_mod.TimerFirer(store, lambda: engine, session_id=SESSION, clock=clock)
    for step in (0, 3, 120):
        await fire(firer, engine, clock, t0 + 5 * 60 + step)
    [user] = timer_user_rows(store)
    assert "play some jazz" in user["text"]
    assert len(gateway.requests) == 1
    assert row(store, out["id"])["status"] == "fired"


# ------------------------------------------- the tool, and "remind me"


async def test_REMIND_ME_still_makes_a_TASK_THAT_WAITS(store, t0, day):
    out = await atool(store, {"action": "schedule", "do": "tell him to call the vet",
                              "time": "15:00", "date": "today"}, now=t0)
    assert out["ok"] and out["kind"] == "task", out
    gateway = Gateway(["Call the vet."])
    engine, _ = engine_for(store, gateway)
    clock = Clock(at(day, "15:01"))
    firer = timers_mod.TimerFirer(store, lambda: engine, session_id=SESSION, clock=clock)
    await fire(firer, engine, clock, at(day, "15:01"))
    assert not gateway.requests, "a task is never spoken by the clock"
    intentions.refresh_tasks(store, now=at(day, "15:01"), offer=False, tz=TZ)
    task = row(store, out["id"])
    assert task.get("due") and task["status"] == "open"
    assert not intentions.is_timer(task)


async def test_the_tool_VALIDATES_a_timer_and_LIST_says_how_long_is_left(store, t0):
    for bad in ({"kind": "alarm"}, {"kind": "timer", "in_minutes": "ten"},
                {"kind": "timer", "in_minutes": 0}, {"kind": "timer", "in_minutes": 99999},
                {"kind": "timer", "in_minutes": 5, "when": "he_arrives"},
                {"kind": "timer"}, {"in_minutes": 5, "do": "tell him tea"},
                {"kind": "timer", "in_minutes": 5, "label": 7},
                {"kind": "timer", "in_minutes": 5, "do": "dance a jig"}):
        got = await atool(store, {"action": "schedule", **bad}, now=t0)
        assert got["ok"] is False and got["error"], (bad, got)
    out = await pasta(store, t0)
    assert "timer" in out["said"] and "25 minutes" in out["said"]
    listed = await atool(store, {"action": "list"}, now=t0 + 13 * 60)
    [view] = [t for t in listed["tasks"] if t["id"] == out["id"]]
    assert view["kind"] == "timer" and view["label"] == "pasta"
    assert view["remaining_s"] == pytest.approx(12 * 60)
    assert view["remaining"] == "12 minutes"
    #: "make it ten minutes"
    moved = await atool(store, {"action": "change", "what": "pasta", "in_minutes": 10},
                        now=t0 + 13 * 60)
    assert moved["ok"], moved
    assert row(store, out["id"])["next_due_ts"] == pytest.approx(t0 + 23 * 60)


async def test_an_absolute_timer_takes_his_time_of_day(store, t0, day):
    out = await atool(store, {"action": "schedule", "kind": "timer", "time": "15:30",
                              "date": "today", "label": "oven"}, now=t0)
    assert out["ok"], out
    assert row(store, out["id"])["next_due_ts"] == pytest.approx(at(day, "15:30"))


# ------------------------------- this file's own clock, across 04:00 local


async def test_THE_FILES_DAY_HOLDS_ACROSS_04_00_LOCAL_between_import_and_run(store,
                                                                            monkeypatch):
    """The flake of 2026-11-28 (gx10-1, full suite): the module was imported
    just before 04:00 local -- where `_day()`'s minus-four-hours turns over --
    and the absolute-timer test ran just after it, so T0 and the test's own
    `_day()` named days one apart (`1795559400.0 == 1795645800.0`).

    Pinned here, not waited for: a fresh copy of this file is loaded with the
    clock at 03:59:59 local, the clock steps to 04:00:01, and only then are the
    test's fixtures resolved and its body run. Whatever this file reads at
    import must not decide the day a test reads at run time."""
    import importlib.util
    import inspect

    today = dt.datetime.fromtimestamp(time.time(), ZoneInfo(TZ)).date()
    boundary = at(today, "04:00")
    now = [boundary - 1.0]
    monkeypatch.setattr(time, "time", lambda: now[0])
    spec = importlib.util.spec_from_file_location("_t535_fresh_import", __file__)
    fresh = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(fresh)  # the import reading: 03:59:59
    now[0] = boundary + 1.0  # the run reading: 04:00:01
    case = fresh.test_an_absolute_timer_takes_his_time_of_day
    run_day = fresh._day()  # the `day` fixture's reading, at the test's time
    supply = {"store": store, "day": run_day, "t0": at(run_day, "14:00")}
    wants = inspect.signature(case).parameters
    try:
        await case(**{k: v for k, v in supply.items() if k in wants})
    except AssertionError:
        #: The fresh copy is not assertion-rewritten: say the two days here.
        [timer] = [r for r in rows_of(store) if intentions.is_timer(r)]
        assert timer["next_due_ts"] == pytest.approx(at(run_day, "15:30"))
        raise
