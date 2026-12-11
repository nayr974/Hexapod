"""BRIEF 513 (decision 192): tasks with a time. A clock makes a task DUE and
never makes the robot speak; a due task waits for its opening, its want
growing the longer it stays undone.

Ryan: "'Give me the briefing every morning' might schedule a task at 7am, but
the robot shouldn't give a briefing to an empty room at 7am - it should ready a
task that is nagging the robot so that if I walk into the office at 9am it's on
it's list to do".

Every instant below is derived from a robot-day the test computes from the
clock it is run under (`_day`), so `make test-clock` walks it; there is no date
literal. Doubles only: a temp-file store, a scripted engine, a scripted reading
pass.
"""

from __future__ import annotations

import asyncio
import datetime as dt
import json
import time
from typing import Any
from zoneinfo import ZoneInfo

import pytest
from brain.social import perform as perform_mod
from brain.social import rows as social_rows
from brain.store import Store
from brain.tools import ToolContext, ToolRegistry
from brain.tools import memory as memory_tool
from brain.tools.config import ToolsConfig
from mind.common import DEFAULT_TZ, read_state

from mind import agenda, daynotes, intentions, residents

SESSION = "reachy"
RUN = "run-513"
TZ = DEFAULT_TZ


@pytest.fixture
def store(tmp_path):
    with Store.open(tmp_path / "tasks-513.db") as handle:
        yield handle


def _day(offset: int = 0) -> dt.date:
    """A robot-day a few days back from the clock this run is under."""
    local = dt.datetime.fromtimestamp(time.time(), ZoneInfo(TZ)) - dt.timedelta(hours=4)
    return local.date() - dt.timedelta(days=3) + dt.timedelta(days=offset)


def at(day: dt.date, hhmm: str) -> float:
    hour, minute = (int(p) for p in hhmm.split(":"))
    return dt.datetime(day.year, day.month, day.day, hour, minute,
                       tzinfo=ZoneInfo(TZ)).timestamp()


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


def call(store: Any, arguments: dict[str, Any], *, now: float):
    ctx = ToolContext(store=store, session_id=SESSION, run_id=_his_ask(store, arguments, RUN))
    reg = ToolRegistry()
    reg.register_family("memory", memory_tool.build(ToolsConfig.from_env({})))
    memory_tool.TASK_CLOCK[0] = lambda: now
    try:
        return asyncio.run(reg.execute("task", json.dumps(arguments), ctx)).result
    finally:
        memory_tool.TASK_CLOCK[0] = time.time


def rows_of(store: Any) -> list[dict[str, Any]]:
    return list((read_state(store, intentions.STATE) or {}).get("intentions") or ())


def ledger_of(store: Any) -> list[dict[str, Any]]:
    return [r["json"] for r in store.query("ledger", where={"source": intentions.LEDGER_SOURCE},
                                           order="id asc") if isinstance(r.get("json"), dict)]


def daily(store: Any, do: str = "tell him the morning briefing", *, hhmm: str = "07:00",
          asked_by: str = "ryan", repeat: str = "daily") -> dict[str, Any]:
    row, said, why = intentions.schedule_task(
        store, do, {"repeat": repeat, "time": hhmm}, now=at(_day(), "06:00"),
        source="turn:seed", asked_by=asked_by, tz=TZ)
    assert row is not None, why
    assert said
    return row


def task_items(store: Any, *, now: float) -> list[dict[str, Any]]:
    agenda.collect(store, now=now, writers=(intentions,))
    return [dict(r) for r in (agenda.load(store, now=now).get("items") or ())
            if str(r.get("origin")) == "intention"]


def raise_it(store: Any, item: dict[str, Any], *, when: float) -> None:
    decision = {"act": True, "rung": social_rows.RUNG_WORDS, "why": "opening",
                "agenda_id": item["id"], "source": "agenda", "subject": item["subject"],
                "origin": "intention", "value": float(item["value"]), "who": None,
                "store_key": item.get("store_key") or ""}

    class _Engine:
        async def submit(self, turn: Any):
            from brain.turn.states import Admission

            for state in ("PENDING", "FINAL"):
                store.append("runs", {"run_id": RUN, "session_id": SESSION, "state": state},
                             writer="brain.turn.engine")
            store.append("turns", {"session_id": SESSION, "turn_seq": 2, "role": "assistant",
                                   "text": "Morning! Here is the briefing.", "run_id": RUN},
                         writer="brain.turn.engine")
            return RUN, Admission.RUN_NOW

    asyncio.run(perform_mod.perform(
        decision, store=store, engine=_Engine(), speech_enabled=True, rest_factor=0.0,
        tts_ok=lambda: True, session_id=SESSION, now=when))


# ----------------------------------------------------------- due, never spoken


def test_a_0700_daily_task_is_NOT_SPOKEN_TO_AN_EMPTY_ROOM_and_is_done_at_his_0900_arrival(store):
    row = daily(store)
    seven = at(_day(), "07:01")
    intentions.refresh_tasks(store, now=seven, tz=TZ)
    due = rows_of(store)[0]["due"]
    assert due["since"] == at(_day(), "07:00"), due

    items = task_items(store, now=seven)
    assert [i["subject"] for i in items] == [row["id"]], items
    state = agenda.load(store, now=seven)
    #: Owed to him: due only where somebody is attending. Nobody is, at 07:01.
    for moment in (agenda.MOMENT_ANY, agenda.MOMENT_QUIET_SETTLED, agenda.MOMENT_NOTICED):
        assert agenda.due(state, now=seven, moment=moment) == [], moment
    #: And nothing spoke: the clock wrote a `due` row and no act.
    assert [r["event"] for r in ledger_of(store)] == ["add", "schedule", "due"]

    nine = at(_day(), "09:00")
    intentions.refresh_tasks(store, now=nine, tz=TZ)
    state = agenda.load(store, now=nine)
    ready = agenda.due(state, now=nine, moment=agenda.MOMENT_ATTENTIVE)
    assert [r["subject"] for r in ready] == [row["id"]]
    note = residents.note_for_key(store, ready[0]["store_key"])
    assert "tell him the morning briefing" in note and "late" in note, note

    raise_it(store, ready[0], when=nine)
    done = rows_of(store)[0]
    assert done["status"] == "open", "a recurring task stays for tomorrow"
    assert "due" not in done and done["done_ts"] == nine
    assert done["late_s"] == pytest.approx(nine - at(_day(), "07:00"))
    assert task_items(store, now=nine + 1.0) == []
    assert "done" in [r["event"] for r in ledger_of(store)][-3:]


def test_its_WANT_AT_0900_EXCEEDS_its_want_at_0701_and_the_item_is_repriced(store):
    daily(store)
    seven = at(_day(), "07:01")
    nine = at(_day(), "09:00")
    intentions.refresh_tasks(store, now=seven, tz=TZ)
    row = rows_of(store)[0]
    assert intentions.task_want(row, now=nine) > intentions.task_want(row, now=seven)
    early = task_items(store, now=seven)[0]["value"]
    intentions.refresh_tasks(store, now=nine, tz=TZ)
    late = [r for r in agenda.load(store, now=nine)["items"]
            if r["origin"] == "intention"][0]["value"]
    assert late > early, (early, late)


def test_THE_WANT_GROWS_STEADILY_NOT_BY_DOUBLING():
    """BRIEF 517 (planning's ruling on 513): no cap stands, but doubling does
    not -- a reminder left through a two-week absence would reach 2^28 times
    its start, a hard override by another name. start x (1 + hours undone / 12)."""
    since = at(_day(), "07:00")
    hours = 3600.0
    for asked_by, start in (("ryan", intentions.TASK_HIS_WANT),
                            ("self", intentions.TASK_OWN_WANT)):
        row = {"due": {"since": since}, "asked_by": asked_by}
        want = lambda h, row=row: intentions.task_want(row, now=since + h * hours)  # noqa: E731
        assert want(0) == pytest.approx(start)
        assert want(12) == pytest.approx(2 * start)
        assert want(24) == pytest.approx(3 * start), "a day undone is three times its start"
        assert want(14 * 24) == pytest.approx(29 * start), "two weeks is 29 times, not 2^28"
        assert want(14 * 24) < 2.0 ** 28 * start / 1e6
        #: unbounded: it keeps growing, no cap
        assert want(60 * 24) > want(14 * 24)


def test_NOT_NOW_eases_the_want_and_it_COMES_BACK(store):
    row = daily(store)
    nine = at(_day(), "09:00")
    intentions.refresh_tasks(store, now=nine, tz=TZ)
    before = intentions.task_want(rows_of(store)[0], now=nine)
    out = call(store, {"action": "change", "id": row["id"], "later": True}, now=nine)
    assert out["ok"] is True, out
    eased = rows_of(store)[0]
    assert intentions.task_want(eased, now=nine) < before / 2
    assert intentions.task_want(eased, now=nine + 6 * 3600) > before


# ------------------------------------------------------------- one occurrence


def test_a_MISSED_DAY_leaves_ONE_occurrence_and_the_row_says_missed(store):
    row = daily(store)
    intentions.refresh_tasks(store, now=at(_day(), "07:01"), tz=TZ)
    nextday = at(_day(1), "07:01")
    intentions.refresh_tasks(store, now=nextday, tz=TZ)
    got = rows_of(store)[0]
    assert got["due"]["since"] == at(_day(1), "07:00")
    assert got["missed"] == [_day().isoformat()], got["missed"]
    items = task_items(store, now=nextday)
    assert [i["subject"] for i in items] == [row["id"]]


def test_a_ONE_TIME_task_a_day_late_STAYS_DUE_and_says_how_late(store):
    row, _said, why = intentions.schedule_task(
        store, "remind him to call the vet",
        {"repeat": "once", "date": _day(1).isoformat(), "time": "15:00"},
        now=at(_day(), "06:00"), source="turn:seed", asked_by="ryan", tz=TZ)
    assert row is not None, why
    later = at(_day(2), "16:00")
    intentions.sweep(store, _day(20), tz=TZ)
    intentions.refresh_tasks(store, now=later, tz=TZ)
    got = rows_of(store)[0]
    assert got["status"] == "open" and got["due"]["since"] == at(_day(1), "15:00")
    note = intentions.task_note(store, intentions.TASK_NOTE_PREFIX + row["id"], now=later)
    assert "a day late" in note, note


# ---------------------------------------------------------- by tool and speech


def test_SCHEDULE_CHANGE_LIST_by_tool_say_back_what_was_set(store):
    now = at(_day(), "06:00")
    #: BRIEF 678: the morning briefing is a ritual now (`rituals.briefing_switch`,
    #: its own test), so the task here is another of his mornings.
    made = call(store, {"action": "schedule", "do": "tell him the weather",
                        "repeat": "weekdays", "time": "morning", "asked_by": "ryan"}, now=now)
    assert made["ok"] is True, made
    assert "7:00 am" in made["said"] and "weekday" in made["said"], made
    assert "default" in made["default"], made
    changed = call(store, {"action": "change", "id": made["id"], "time": "eight"}, now=now)
    assert changed["ok"] is True and "8:00 am" in changed["said"], changed
    assert rows_of(store)[0]["schedule"]["time"] == "08:00"
    listed = call(store, {"action": "list"}, now=now)
    assert [t["id"] for t in listed["tasks"]] == [made["id"]]
    assert listed["tasks"][0]["origin"] == "ryan"


def test_a_SPOKEN_REQUEST_reaches_the_tool_in_his_words(store):
    """"remind me Thursday at three to call the vet", "make it eight", "stop the
    weather in the morning": the model passes his words; the tool reads them.
    BRIEF 678: "stop the morning briefing" switches the ritual instead (678's
    own test), so the recurring task here is the weather."""
    now = at(_day(), "06:00")
    vet = call(store, {"action": "schedule", "do": "remind him to call the vet",
                       "repeat": "once", "date": "thursday", "time": "three",
                       "asked_by": "ryan"}, now=now)
    assert vet["ok"] is True and "Thursday" in vet["said"] and "3:00 pm" in vet["said"], vet
    brief = call(store, {"action": "schedule", "do": "tell him the morning weather",
                         "repeat": "daily", "time": "morning", "asked_by": "ryan"}, now=now)
    assert brief["ok"] is True, brief
    eight = call(store, {"action": "change", "what": "the morning weather", "time": "eight"},
                 now=now)
    assert eight["ok"] is True and eight["id"] == brief["id"], eight
    stop = call(store, {"action": "remove", "what": "the morning weather"}, now=now)
    assert stop["ok"] is True and stop["id"] == brief["id"], stop
    status = {r["id"]: r["status"] for r in rows_of(store)}
    assert status == {vet["id"]: "open", brief["id"]: "cancelled"}, status


def test_a_REMOVED_task_NEVER_FIRES_and_its_ROW_REMAINS(store):
    row = daily(store)
    out = call(store, {"action": "remove", "id": row["id"]}, now=at(_day(), "06:30"))
    assert out["ok"] is True, out
    for day in range(3):
        intentions.refresh_tasks(store, now=at(_day(day), "09:00"), tz=TZ)
        assert task_items(store, now=at(_day(day), "09:00")) == []
    kept = rows_of(store)
    assert [(r["id"], r["status"]) for r in kept] == [(row["id"], "cancelled")]
    assert "due" not in kept[0]


# --------------------------------------------------------------- its own hand


def test_an_OWN_HAND_task_RUNS_AT_ITS_TIME_UNATTENDED_and_what_it_found_is_told(store):
    row = daily(store, "search for the weekend weather", hhmm="07:00", asked_by="self")
    seven = at(_day(), "07:01")
    got = intentions.refresh_tasks(store, now=seven, tz=TZ)
    assert got["own_hand"] == [row["id"]], got
    #: Not an agenda item: nobody needs to be there for it.
    assert task_items(store, now=seven) == []
    reading = intentions.task_reading(store, row["id"], now=seven)
    assert "weekend weather" in reading["topic"]
    found = {"found": [{"text": "Sunny Saturday, rain Sunday.", "source": "https://w.example"}]}
    out = intentions.record_task_finding(store, row["id"], found, now=seven + 60.0)
    assert out["advanced"] is True, out
    done = rows_of(store)[0]
    assert done["done_ts"] == seven + 60.0 and "due" not in done
    items = task_items(store, now=seven + 61.0)
    assert len(items) == 1 and items[0]["best_moment"] == agenda.MOMENT_ANY, items
    assert "Sunny Saturday" in residents.note_for_key(store, items[0]["store_key"])
    raise_it(store, items[0], when=seven + 3600.0)
    assert rows_of(store)[0]["found"]["told"] is True
    assert task_items(store, now=seven + 3601.0) == []


def test_the_LOOP_hands_a_due_own_hand_task_to_the_reading_pass(store):
    from brain.mind_loop.loop import MindConfig, MindLoop

    row = daily(store, "search for the weekend weather", asked_by="self")
    seven = at(_day(), "07:01")
    ran: list[str] = []

    class _Jobs:
        async def run_task(self, ident: str) -> dict[str, Any]:
            ran.append(ident)
            return {"outcome": "ran"}

    loop = MindLoop(store=store, gateway=None,
                    config=MindConfig(enabled=True, prompts_root="prompts",
                                      intent_enabled=False, social_speech=True),
                    clock=lambda: seven)
    loop.reflective = _Jobs()

    async def spin() -> dict[str, Any]:
        out = await loop.tick_residents()
        await asyncio.sleep(0)
        await asyncio.gather(*loop._task_runs.values())
        return out

    out = asyncio.run(spin())
    assert out["tasks"]["own_hand"] == [row["id"]], out
    assert ran == [row["id"]]


# ------------------------------------------------------------ the boundary


@pytest.mark.parametrize("when", ["at 5pm", "17:00", "tomorrow morning"])
def test_a_CLOCK_WHEN_with_NO_SCHEDULE_is_still_refused(store, when):
    row, why = intentions.intend(store, "ask him what the mic is for", when,
                                 now=at(_day(), "06:00"), source="turn:seed")
    assert row is None and "clock" in str(why)
    out = call(store, {"action": "schedule", "do": "ask him what the mic is for",
                       "when": when, "repeat": "daily", "time": "08:00"},
               now=at(_day(), "06:00"))
    assert out["ok"] is False and "clock" in out["error"], out
    assert rows_of(store) == []


def test_the_robot_day_is_the_notes_day():
    assert intentions.ROBOT_DAY_START_HOUR == daynotes.NOTE_DAY_START_HOUR


# --------------------------------------------------------------- the briefing


def test_the_BRIEFING_does_not_fire_twice_in_one_morning(store):
    """A task of his about the briefing is done once today's briefing has
    been GIVEN to him, and is not offered again that morning. BRIEF 960: the
    given mark (`intentions.briefing_given`, written when a reply that read it
    was spoken), never a tool call alone -- this test seeded a `briefing`
    tool row, a name the tool (`briefing_read`) never had.

    The instants are taken from the running clock (`base`), as before."""
    base = time.time()
    local = dt.datetime.fromtimestamp(base - 7200.0, ZoneInfo(TZ))
    row, _said, why = intentions.schedule_task(
        store, "tell him the morning briefing",
        {"repeat": "daily", "time": f"{local:%H:%M}"}, now=base - 3 * 3600.0,
        source="turn:seed", asked_by="ryan", tz=TZ)
    assert row is not None, why
    due_at = base - 7000.0
    intentions.refresh_tasks(store, now=due_at, tz=TZ)
    assert task_items(store, now=due_at)
    #: A tool call alone gives nothing (960).
    store.append("ledger", {"source": "gateway", "json": {
        "event": "tool_call", "family": "briefing", "tool": "briefing_read", "ok": True,
        "session_id": SESSION}}, writer="brain.tools")
    intentions.refresh_tasks(store, now=base, tz=TZ)
    assert "due" in rows_of(store)[0], "read is not given"
    #: Today's briefing, spoken to him whole.
    intentions.make_briefing_task(store, now=base - 1.0, tz=TZ)
    assert intentions.briefing_given(store, now=base, stories=["the storm"], told=[0])
    asked = base + 60.0
    intentions.refresh_tasks(store, now=asked, tz=TZ)
    done = rows_of(store)[0]
    assert "due" not in done and done["done_by"] == "his_ask", done
    assert task_items(store, now=asked + 1.0) == []
    #: Tomorrow's is its own occurrence, not done by today's ask.
    tomorrow = intentions.next_due(done["schedule"], after=asked)
    intentions.refresh_tasks(store, now=tomorrow + 60.0, tz=TZ)
    assert rows_of(store)[0]["due"]["since"] == tomorrow


# --------------------------------------------------------------- the views


def test_the_MIND_BLOCK_carries_a_due_task_and_the_CONSOLE_lists_tasks(store):
    from brain.console import domain_views
    from brain.context import blocks

    row = daily(store)
    nine = at(_day(), "09:00")
    assert blocks.on_my_mind_intentions(read_state(store, intentions.STATE), nine) == []
    intentions.refresh_tasks(store, now=nine, tz=TZ)
    lines = blocks.on_my_mind_intentions(read_state(store, intentions.STATE), nine)
    assert len(lines) == 1 and "tell him the morning briefing" in lines[0], lines
    page = domain_views.mind_domain(store, "tasks", now=nine)
    assert page["total"] == 1, page
    item = page["items"][0]
    assert item["id"] == row["id"] and item["origin"] == "ryan"
    assert "every day" in item["schedule"] and item["due_since"] and item["next_due"]
