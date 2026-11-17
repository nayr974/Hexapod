"""BRIEF 538 (decision 200): a task that comes due while he is in the room is
done then.

Ryan: "when a scheduled task passes AND I am already in the room I do think the
robot should act on it as there's no trigger. I might say "remind me at 2:00"
but then if I don't say anyting to the robot hours may go by without it
reminding me". 513 made a due task wait for an opening; his being present is
the opening. One arm per clause:

* present and silent, no arrival and no turn of his: spoken within the tick;
* someone speaking, or the robot mid-reply: spoken at the first pause;
* "be quiet": his own task is spoken, the robot's own waits;
* the room empty at its time: 513 unchanged, done at his arrival's opening;
* a refused (BUSY) raise spends nothing, and a raise during his voice run
  waits for his reply to end; it is spoken once.

Doubles only: a temp-file store, the real `RunEngine` (and `GateStack` where
the gate matters) over a scripted gateway, a list clock for the raiser.
Presence is perception's `person.enter`/`person.leave` ledger rows; the pause
is the scene row's conversation block. Every instant is derived from a
robot-day computed from the clock the run is under (`_day`), so `make
test-clock` walks it; no date literal, no wall-clock sleep.
"""

from __future__ import annotations

import asyncio
import dataclasses
import datetime as dt
import time
from typing import Any
from zoneinfo import ZoneInfo

import pytest
from brain.social import perform as perform_mod
from brain.social import rows as social_rows
from brain.store import Store
from brain.turn import ManualClock, RunState, Turn
from brain.turn.engine import RunEngine
from brain.turn.gates import MODE_ENFORCE, MODE_OFF, GateConfig, GateStack
from brain.turn.states import Admission
from mind.common import DEFAULT_TZ, append_ledger, iso, read_state

from mind import agenda, intentions

try:  #: pre-538 there is no raiser: the robot of 513, which raises nothing.
    from brain.mind_loop import room_tasks as room_mod
except ImportError:  # pragma: no cover - the fail-first arm
    room_mod = None

pytestmark = pytest.mark.asyncio

SESSION = "reachy"
TZ = DEFAULT_TZ
REPLY = "It's two: you wanted to call the vet."
HIS_REPLY = "Half past four, by my reckoning."


@pytest.fixture
def store(tmp_path):
    with Store.open(tmp_path / "room-tasks-538.db") as handle:
        yield handle


def _day(offset: int = 0) -> dt.date:
    local = dt.datetime.fromtimestamp(time.time(), ZoneInfo(TZ)) - dt.timedelta(hours=4)
    return local.date() - dt.timedelta(days=3) + dt.timedelta(days=offset)


def at(hhmm: str, day: dt.date | None = None) -> float:
    day = day or _day()
    hour, minute = (int(p) for p in hhmm.split(":"))
    return dt.datetime(day.year, day.month, day.day, hour, minute,
                       tzinfo=ZoneInfo(TZ)).timestamp()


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


class Clock:
    def __init__(self, now: float) -> None:
        self.now = now

    def __call__(self) -> float:
        return self.now


class _NoRaiser:
    """What the robot did before 538 at a tick: nothing."""

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        pass

    async def tick(self) -> dict[str, Any]:
        return {"settled": [], "submitted": [], "engine": True}


def raiser(store, engine, clock, **doors):
    cls = room_mod.RoomTaskRaiser if room_mod is not None else _NoRaiser
    return cls(store, lambda: engine, session_id=SESSION, clock=clock, **doors)


def engine_for(store, gateway, *, gate=None):
    sink = Sink()
    engine = RunEngine(store=store, gateway=gateway, broadcast=sink,
                       clock=ManualClock(1_000.0), gate=gate)
    return engine, sink


def gates(store, wall: float) -> GateStack:
    return GateStack(config=dataclasses.replace(
        GateConfig(), addressing_mode=MODE_OFF, rest_mode=MODE_ENFORCE,
        presence_mode=MODE_ENFORCE), store=store, clock=ManualClock(), wall_clock=lambda: wall)


def task(store, do: str = "tell him to call the vet", *, hhmm: str = "14:00",
         asked_by: str = "ryan") -> dict[str, Any]:
    row, _said, why = intentions.schedule_task(
        store, do, {"time": hhmm, "date": "today"}, now=at("09:00"),
        source="turn:seed", asked_by=asked_by, tz=TZ)
    assert row is not None, why
    return row


def enters(store, when: float, name: str = "Ryan") -> int:
    return append_ledger(store, social_rows.PERCEPTION_SOURCE,
                         {"event": "person.enter", "key": f"id:{name}", "identity": name,
                          "at": iso(when)}, writer="perception.room")


def leaves(store, when: float, name: str = "Ryan") -> int:
    return append_ledger(store, social_rows.PERCEPTION_SOURCE,
                         {"event": "person.leave", "key": f"id:{name}", "identity": name,
                          "at": iso(when)}, writer="perception.room")


def scene(store, when: float, *, speaking: bool = False, onset: bool = False,
          runs: int = 0, since: float | None = None) -> None:
    """The scene row's conversation block, as `SceneTask` writes it."""
    conv = {"state": "speaking" if speaking else ("to_robot" if runs or onset else "idle"),
            "ended": False, "runs_in_flight": runs, "speaking": speaking,
            "onset_busy": onset, "onset_overheard": False,
            "since_last_turn_end_s": since, "muted": False}
    store.set("state", social_rows.SCENE_STATE,
              {"json": {"event": social_rows.SCENE_STATE, "ts": iso(when), "people": [],
                        "conversation": conv, "activity": None, "interruptible": None}},
              writer="brain.social.scene")


def rows_of(store) -> list[dict[str, Any]]:
    return list((read_state(store, intentions.STATE) or {}).get("intentions") or ())


def row(store, ident: str) -> dict[str, Any]:
    return next(r for r in rows_of(store) if r["id"] == ident)


def spoken(store) -> list[str]:
    return [str(r["text"]) for r in store.query("turns", order="id asc")
            if r.get("role") == "assistant" and r.get("text")]


def raise_users(store) -> list[str]:
    return [str(r["text"]) for r in store.query("turns", order="id asc")
            if r.get("role") == "user" and r.get("source") == "timer"]


def ledger_events(store) -> list[dict[str, Any]]:
    return [r["json"] for r in store.query("ledger", where={"source": intentions.LEDGER_SOURCE},
                                           order="id asc") if isinstance(r.get("json"), dict)]


async def spin(store, r, engine, clock: Clock, when: float) -> dict[str, Any]:
    """One residents spin (513's `refresh_tasks`) and one raiser tick."""
    intentions.refresh_tasks(store, now=when, tz=TZ)
    clock.now = when
    got = await r.tick()
    await engine.drain()
    return got


# ------------------------------------------- (1) present and silent: at once


async def test_PRESENT_AND_SILENT_the_task_is_SPOKEN_WITHIN_THE_TICK_with_no_arrival_and_no_turn(
        store):
    out = task(store)
    enter_id = enters(store, at("13:30"))
    #: Nothing since: no turn of his, no arrival at 14:00, the camera's room
    #: row not even written (a lost track is "cannot see", never "left").
    two = at("14:00") + 4
    scene(store, two - 1)
    gateway = Gateway([REPLY])
    engine, _ = engine_for(store, gateway, gate=gates(store, two))
    clock = Clock(two)
    r = raiser(store, engine, clock)

    #: Before its time, nothing.
    assert (await spin(store, r, engine, clock, at("13:59")))["submitted"] == []
    got = await spin(store, r, engine, clock, two)
    assert [s["admission"] for s in got["submitted"]] == [Admission.RUN_NOW.value]
    assert spoken(store) == [REPLY]
    [user] = raise_users(store)
    assert "[task]" in user and "call the vet" in user, user
    assert not [t for t in store.query("turns") if t.get("source") in ("voice", "web")]

    #: Raising it is the task DONE (513's stamp), citing the enter that said
    #: he was here.
    done = row(store, out["id"])
    assert done["status"] == "fired" and done["done_by"] == "raised"
    [cite] = [e for e in ledger_events(store) if e.get("event") == "raised_in_room"]
    assert cite["present_by"] == "person.enter" and cite["enter_id"] == enter_id
    #: Spoken ONCE, and its agenda item went with it.
    for step in (2, 30, 600):
        await spin(store, r, engine, clock, two + step)
    assert spoken(store) == [REPLY]
    assert not [i for i in (agenda.load(store, now=two + 600).get("items") or ())
                if i.get("origin") == "intention"]


# --------------------------------------------- (2) someone speaking: the pause


async def test_DUE_WHILE_SOMEONE_SPEAKS_it_WAITS_FOR_THE_FIRST_PAUSE(store):
    out = task(store)
    enters(store, at("13:30"))
    two = at("14:00")
    gateway = Gateway([REPLY])
    engine, _ = engine_for(store, gateway)
    clock = Clock(two)
    r = raiser(store, engine, clock)

    #: Somebody in the room is talking (an onset, overheard or his).
    scene(store, two, onset=True)
    assert (await spin(store, r, engine, clock, two + 1))["submitted"] == []
    #: The robot is mid-reply.
    scene(store, two + 2, runs=1)
    assert (await spin(store, r, engine, clock, two + 3))["submitted"] == []
    #: His turn has just ended: not yet the pause (`PAUSE_AFTER_SPEECH_S`).
    scene(store, two + 10, since=1.0)
    assert (await spin(store, r, engine, clock, two + 11))["submitted"] == []
    assert not gateway.requests and row(store, out["id"]).get("due")
    #: The pause, read off the same row aged by its own stamp: seconds, not hours.
    got = await spin(store, r, engine, clock, two + 10 + social_rows.PAUSE_AFTER_SPEECH_S)
    assert [s["admission"] for s in got["submitted"]] == [Admission.RUN_NOW.value]
    assert spoken(store) == [REPLY]
    assert row(store, out["id"])["done_by"] == "raised"


# ------------------------------------------------------------ (3) be quiet


async def test_UNDER_BE_QUIET_HIS_task_is_spoken_and_the_ROBOTS_OWN_waits(store):
    his = task(store)
    own = task(store, "tell him about the article on cuttlefish", asked_by="self")
    enters(store, at("13:30"))
    two = at("14:00") + 3
    scene(store, two - 1)
    gateway = Gateway([REPLY, "I meant to tell you about the cuttlefish."])
    engine, _ = engine_for(store, gateway)
    clock = Clock(two)
    told = {"quiet": True}
    r = raiser(store, engine, clock, withdrawn=lambda key: told["quiet"] and key == "id:Ryan")

    await spin(store, r, engine, clock, two)
    await spin(store, r, engine, clock, two + 10)
    assert spoken(store) == [REPLY]
    [user] = raise_users(store)
    assert "call the vet" in user and "be quiet" in user, user
    assert row(store, his["id"])["done_by"] == "raised"
    #: The robot's own keeps to "be quiet" and waits, still due.
    assert row(store, own["id"]).get("due")
    #: The withdrawal lifts; it is raised at the next tick.
    told["quiet"] = False
    await spin(store, r, engine, clock, two + 20)
    assert len(spoken(store)) == 2
    assert row(store, own["id"])["done_by"] == "raised"


# -------------------------------------------------- (4) room empty: 513 stands


async def test_ROOM_EMPTY_at_its_time_513_STANDS_and_the_next_one_due_WITH_HIM_HERE_is_raised(
        store):
    first = task(store)
    two = at("14:00") + 3
    scene(store, two - 1)
    gateway = Gateway([REPLY, "And it's four: the oven."])
    engine, _ = engine_for(store, gateway)
    clock = Clock(two)
    r = raiser(store, engine, clock)

    #: Nobody here at two: due, wanting, silent.
    await spin(store, r, engine, clock, two)
    assert not gateway.requests and row(store, first["id"]).get("due")
    #: He walks in at three. The task came due before he did: 513's opening
    #: (his attention) has it, not the room path.
    enters(store, at("15:00"))
    await spin(store, r, engine, clock, at("15:00") + 5)
    assert not gateway.requests
    state = agenda.load(store, now=at("15:00") + 5)
    [ready] = agenda.due(state, now=at("15:00") + 5, moment=agenda.MOMENT_ATTENTIVE)
    assert ready["subject"] == first["id"]
    await _raise_513(store, ready, when=at("15:01"))
    assert row(store, first["id"])["done_by"] == "raised"

    #: One due at four, with him still here, is raised then.
    second = task(store, "tell him to check the oven", hhmm="16:00")
    got = await spin(store, r, engine, clock, at("16:00") + 2)
    assert [s["id"] for s in got["submitted"]] == [second["id"]]
    assert row(store, second["id"])["done_by"] == "raised"

    #: And after his `person.leave`, one due at five waits for him again.
    leaves(store, at("16:30"))
    third = task(store, "tell him the parcel came", hhmm="17:00")
    await spin(store, r, engine, clock, at("17:00") + 2)
    assert row(store, third["id"]).get("due") and row(store, third["id"])["status"] == "open"
    assert len(gateway.requests) == 1


async def _raise_513(store, item: dict[str, Any], *, when: float) -> None:
    """513's raise at an opening, through `perform`, as test_513 does it."""
    decision = {"act": True, "rung": social_rows.RUNG_WORDS, "why": "opening",
                "agenda_id": item["id"], "source": "agenda", "subject": item["subject"],
                "origin": "intention", "value": float(item["value"]), "who": None,
                "store_key": item.get("store_key") or ""}

    class _Engine:
        async def submit(self, turn: Any):
            store.append("runs", {"run_id": "run-513", "session_id": SESSION,
                                  "state": "FINAL"}, writer="brain.turn.engine")
            store.append("turns", {"session_id": SESSION, "turn_seq": 2, "role": "assistant",
                                   "text": "You wanted to call the vet.", "run_id": "run-513"},
                         writer="brain.turn.engine")
            return "run-513", Admission.RUN_NOW

    await perform_mod.perform(decision, store=store, engine=_Engine(), speech_enabled=True,
                              rest_factor=0.0, tts_ok=lambda: True, session_id=SESSION,
                              now=when)


# ------------------------------------------ (6) never spent by a refusal; once


async def test_a_BUSY_REFUSAL_leaves_it_UNSPENT_and_it_is_raised_at_the_next_tick(store):
    out = task(store)
    enters(store, at("13:30"))
    two = at("14:00") + 3
    scene(store, two - 1)

    class Busy:
        async def submit(self, turn: Any):
            return None, Admission.BUSY

        async def drain(self) -> None:
            pass

    clock = Clock(two)
    busy = Busy()
    r = raiser(store, busy, clock)
    await spin(store, r, busy, clock, two)
    left = row(store, out["id"])
    assert left.get("due") and left["status"] == "open" and "done_by" not in left
    assert "unfired" in [e.get("event") for e in ledger_events(store)]

    gateway = Gateway([REPLY])
    engine, _ = engine_for(store, gateway)
    r.engine_of = lambda: engine
    await spin(store, r, engine, clock, two + 1)
    assert spoken(store) == [REPLY]
    assert row(store, out["id"])["done_by"] == "raised"


async def test_DURING_HIS_VOICE_RUN_it_WAITS_FOR_HIS_REPLY_and_is_spoken_once(store):
    out = task(store)
    enters(store, at("13:30"))
    two = at("14:00") + 3
    #: The scene has not caught up with his turn; the engine's hold has it.
    scene(store, two - 1)
    gateway = Gateway([HIS_REPLY, REPLY], hold=(0,))
    engine, sink = engine_for(store, gateway)
    his_run, _ = await engine.submit(Turn(text="what time is it", session_id=SESSION,
                                          speaker="speaker_1", speaker_epoch="e1",
                                          trigger="voice", via="voice", client_msg_id="m0"))
    await engine.drain()
    clock = Clock(two)
    r = raiser(store, engine, clock)
    got = await spin(store, r, engine, clock, two)
    assert [s["admission"] for s in got["submitted"]] == [Admission.QUEUED.value]
    assert len(gateway.requests) == 1, "nothing starts while his reply speaks"
    gateway.release(0)
    await engine.drain()
    await engine.drain()
    states = {f["run_id"]: f["state"] for f in sink.of("run_state")}
    assert states[his_run] == RunState.FINAL.wire
    assert spoken(store) == [HIS_REPLY, REPLY]
    for step in (5, 60):
        await spin(store, r, engine, clock, two + step)
    assert spoken(store) == [HIS_REPLY, REPLY]
    assert row(store, out["id"])["done_by"] == "raised"


# ------------------------------------------------------ the pause, one reading


async def test_the_PAUSE_is_the_pause_after_speech_reading_and_no_new_clock():
    from brain.social.scene import speech_paused

    window = social_rows.PAUSE_AFTER_SPEECH_S
    assert speech_paused({"since_last_turn_end_s": None})
    assert not speech_paused({"onset_busy": True})
    assert not speech_paused({"speaking": True})
    assert not speech_paused({"runs_in_flight": 1})
    assert not speech_paused({"since_last_turn_end_s": window - 1.0})
    assert speech_paused({"since_last_turn_end_s": window - 1.0}, aged_s=1.0)
    assert not speech_paused(None)
