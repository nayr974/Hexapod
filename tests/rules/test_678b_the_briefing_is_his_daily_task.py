"""Brief 678b: the briefing is his daily task.

Ryan, on 678: "I asked in the original spec for a scheduled task ... Let's
have the briefing job schedule it on the first run after the nightly job ...
if it's not closed for the day, close it and create a new one for the new
day." Decision 192: "it should ready a task that is nagging the robot so that
if I walk into the office at 9am it's on it's list to do".

(1) The briefing job (`briefing_summarize`, its first summary after the
    nightly window) writes the day's task in the intentions ledger, 513's
    shape: give Ryan today's briefing, asked by him, due from then.
(2) A task like any other: listed, its want grows; DONE when `briefing_read`
    runs on his turn, or on his "done" / "skip it"; a raise is its offer only.
(3) Yesterday's, still due when today's is made, is MISSED; nothing deleted.
(4) 678's ritual is closed, not deleted; the briefing is never offered twice.
(5) "stop the morning briefing" stores ONE setting the job reads; "every
    morning" restores it; both through the task tool on 677's rule.

Every day is derived from the clock this run is under; no date literal.
"""

from __future__ import annotations

import asyncio
import datetime as dt
import json
import time
from typing import Any
from zoneinfo import ZoneInfo

import pytest
from brain.integrations import briefing as briefing_module
from brain.store import Store
from brain.tools import ToolContext, ToolRegistry
from brain.tools import memory as memory_tool
from brain.tools.config import ToolsConfig
from mind.common import DEFAULT_TZ, read_state

from mind import agenda, intentions, rituals

SESSION = "reachy"
TZ = DEFAULT_TZ
TID = getattr(intentions, "BRIEFING_TASK_ID", "task morning briefing")
WRITER = "test.678b"
SUMMARY_TEXT = ("A wet morning on the island.\n\n## Highlights\n\n"
                "A storm crossed the island overnight.\n\n"
                "Transit talks resumed and stalled again.")


@pytest.fixture
def store(tmp_path):
    with Store.open(tmp_path / "hexapod-678b.db") as handle:
        yield handle


def _day(offset: int = 0) -> dt.date:
    local = dt.datetime.fromtimestamp(time.time(), ZoneInfo(TZ)) - dt.timedelta(hours=4)
    return local.date() - dt.timedelta(days=3) + dt.timedelta(days=offset)


def at(day: dt.date, hhmm: str) -> float:
    hour, minute = (int(p) for p in hhmm.split(":"))
    return dt.datetime(day.year, day.month, day.day, hour, minute,
                       tzinfo=ZoneInfo(TZ)).timestamp()


def utc(epoch: float) -> dt.datetime:
    return dt.datetime.fromtimestamp(epoch, dt.UTC)


class StubGateway:
    async def complete(self, request):
        return type("R", (), {"text": SUMMARY_TEXT})()


def ledger(store: Any) -> list[dict]:
    return [r["json"] if isinstance(r["json"], dict) else json.loads(r["json"])
            for r in store.query("ledger", where={"source": intentions.LEDGER_SOURCE},
                                 order="id")]


def run_job(store: Any, when: float) -> dict:
    """The REAL summarise job, its fetch's cache fresh, at `when`."""
    store.set("state", briefing_module.CACHE_KEY, {"json": {
        "fetched_at": utc(when).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "sources": [{"source": "https://feed.example", "ok": True, "items": 3}],
        "items": [{"title": f"headline {i}", "source": "https://feed.example"}
                  for i in range(3)], "ok": 1}}, writer=WRITER)
    return asyncio.run(briefing_module.summarize_handler(
        store=store, gateway=StubGateway(), clock=lambda: utc(when))())


def row_of(store: Any) -> dict | None:
    return intentions.briefing_row(intentions.load(store))


def listed(store: Any, now: float) -> dict | None:
    return next((t for t in intentions.list_tasks(store, now=now) if t["id"] == TID), None)


def self_lines(store: Any, now: float) -> list[str]:
    from brain.context.self_block import compose

    got = store.get("state", intentions.STATE)
    rows = {intentions.STATE: got["json"]} if got else {}
    return [x for x in compose(rows, now=now, tz=TZ) if x.startswith("Morning briefing:")]


def briefing_items(store: Any, now: float) -> list[agenda.Item]:
    """Every agenda item for the briefing, from BOTH faculties that could hold
    one: the intentions (the task) and the rituals (678's beat)."""
    mine = [i for i in intentions.agenda_items(store, now=now, tz=TZ) if i.subject == TID]
    beats = [i for i in rituals.agenda_items(store, now=now, tz=TZ)
             if "briefing" in str(i.subject) or "briefing" in str(i.ritual_id or "")]
    return mine + beats


def his_turn(store: Any, run_id: str, text: str) -> None:
    store.append("turns", {"session_id": SESSION, "role": "user", "source": "voice",
                           "run_id": run_id, "text": text}, writer=WRITER)


def task(store: Any, arguments: dict[str, Any], *, now: float, run_id: str = "r-task",
         said: str | None = None) -> dict:
    """The task tool on a turn of his whose words were `said`."""
    if said is not None:
        his_turn(store, run_id, said)
    ctx = ToolContext(store=store, session_id=SESSION, run_id=run_id, turn_source="voice")
    reg = ToolRegistry()
    reg.register_family("memory", memory_tool.build(ToolsConfig.from_env({})))
    memory_tool.TASK_CLOCK[0] = lambda: now
    try:
        return asyncio.run(reg.execute("task", json.dumps(arguments), ctx)).result
    finally:
        memory_tool.TASK_CLOCK[0] = time.time


def _spoken(store: Any, run_id: str, text: str, *, now: float) -> None:
    """BRIEF 960 -> 960b: the reply of `run_id`, its `briefing_read` row as the
    engine writes it, spoken to its end (the gateway's calls) with the
    brain's heard listener bound, at `now`."""
    from types import SimpleNamespace

    from brain.mind_loop import speech_outcome
    from brain.mind_loop.speech_outcome import RECORDER

    store.append("tool_calls", {"run_id": run_id, "name": "briefing_read",
                                "arguments": "{}", "result": json.dumps({"ok": True}),
                                "ms": 1, "error": None}, writer=WRITER)
    store.append("turns", {"session_id": SESSION, "role": "assistant", "source": "voice",
                           "run_id": run_id, "text": text}, writer=WRITER)
    obs = SimpleNamespace(run_id="", progress=SimpleNamespace(
        spoken_chars=len(text), emitted_chars=len(text)))
    was, listeners = RECORDER._store, list(speech_outcome.HEARD_LISTENERS)
    RECORDER.bind(store)
    briefing_module.bind_delivery(store, clock=lambda: utc(now))
    try:
        RECORDER.note_terminal(obs, "final", run_id=run_id)
        RECORDER.note_audio(obs, True, "audio.start", run_id=run_id)
        RECORDER.note_audio(obs, False, "audio.end", run_id=run_id, spoken_ms=4000)
    finally:
        RECORDER.bind(was)
        speech_outcome.HEARD_LISTENERS[:] = listeners


async def _read(store: Any, *, now: float, source: str = "voice",
                run_id: str = "r-read") -> dict:
    (tool,) = briefing_module.build_tools(store, clock=lambda: utc(now))
    ctx = ToolContext(store=store, session_id=SESSION, run_id=run_id, turn_source=source)
    return await tool.executor({}, ctx)


# ====================================================================== (1)


def test_the_jobs_first_run_after_the_nightly_makes_the_days_task_listed(store):
    day = _day()
    #: 03:17 is inside the nightly window: the night's, it makes nothing.
    run_job(store, at(day, "03:17"))
    assert row_of(store) is None
    made_at = at(day, "06:17")
    payload = run_job(store, made_at)
    assert payload["stories"], "the fixture is a summary"
    row = row_of(store)
    assert row is not None and intentions.is_task(row)
    assert row["do"] == "give Ryan today's briefing"
    assert row[intentions.ASKED_BY_FIELD] == "ryan"
    assert row["source"] == intentions.BRIEFING_JOB and row["on_his_word"]
    assert row["due"]["day"] == intentions.robot_day(made_at, TZ).isoformat()
    shown = listed(store, made_at + 60)
    assert shown is not None and shown["origin"] == "ryan" and shown["due_since"]
    #: The tool's own list, as he would ask it.
    got = task(store, {"action": "list"}, now=made_at + 60)
    assert TID in {t["id"] for t in got["tasks"]}
    #: A later run that day finds it made: one occurrence, one ledger `due`.
    run_job(store, at(day, "09:17"))
    assert row_of(store)["due"]["since"] == pytest.approx(made_at)
    dues = [r for r in ledger(store) if r.get("event") == "due"]
    assert len(dues) == 1


def test_due_on_arrival_its_want_grows_and_it_rides_his_good_morning(store):
    day = _day()
    made_at = at(day, "06:17")
    run_job(store, made_at)
    row = row_of(store)
    assert row["due"]["since"] == pytest.approx(made_at), "due from the job's run"
    (item,) = [i for i in intentions.agenda_items(store, now=made_at, tz=TZ)
               if i.subject == TID]
    assert item.value == pytest.approx(intentions.TASK_HIS_WANT)
    assert item.best_moment == agenda.MOMENT_ATTENTIVE
    later = intentions.task_want(row, now=at(day, "18:17"))
    assert later == pytest.approx(2 * intentions.TASK_HIS_WANT), "517: it grows undone"
    (line,) = self_lines(store, at(day, "09:00"))
    assert "good morning" in line and "briefing_read" in line and "anything for him" in line
    from brain.context.blocks import render_self

    rows = {intentions.STATE: store.get("state", intentions.STATE)["json"]}
    assert "Morning briefing:" in render_self(rows, now=at(day, "09:00"), budget=1, tz=TZ)


# ====================================================================== (2)


def test_done_by_briefing_read_on_his_turn_and_still_listed(store):
    day = _day()
    run_job(store, at(day, "06:17"))
    #: An inner pass reading it closes nothing: it is read TO HIM.
    asyncio.run(_read(store, now=at(day, "08:00"), source="inner_life", run_id="r-inner"))
    assert row_of(store).get("due"), "an inner read is not his"
    out = asyncio.run(_read(store, now=at(day, "09:02")))
    assert out["ok"] is True
    #: BRIEF 960: read TO HIM is the reply SPOKEN: the call alone gives nothing.
    assert row_of(store).get("due"), "read, not yet said"
    _spoken(store, "r-read", "Here's the news. " + SUMMARY_TEXT, now=at(day, "09:02"))
    row = row_of(store)
    assert "due" not in row and row["done_by"] == "his_ask", "513's own word for it"
    assert row["status"] == "open", "the job's row stands for tomorrow"
    shown = listed(store, at(day, "09:05"))
    assert shown is not None and shown["done_at"] and shown["due_since"] == ""
    assert [i for i in intentions.agenda_items(store, now=at(day, "09:05"), tz=TZ)
            if i.subject == TID] == []
    (line,) = self_lines(store, at(day, "09:05"))
    assert "gave him today's briefing at 09:02" in line, "960: given, and when"


def test_raised_offered_and_declined_is_done_by_513s_own_rule(store):
    """Ryan: "The original behavior was fine, I just want a daily task set up":
    a raise ends it, as any 513 task's does (`_fired_task`)."""
    day = _day()
    run_job(store, at(day, "06:17"))
    raised = at(day, "09:00")
    assert intentions.task_note(store, intentions.TASK_NOTE_PREFIX + TID, now=raised) \
        .startswith("his briefing for today came in at"), "the raise is a one-line offer"
    intentions.fired(store, TID, now=raised)
    row = row_of(store)
    assert "due" not in row and row["done_by"] == "raised"
    assert intentions.spent_by_firing(row)
    assert self_lines(store, raised + 20) == []
    assert listed(store, raised + 20) is not None, "still listed, done"


def test_his_skip_it_closes_today_and_tomorrow_is_its_own(store):
    day = _day()
    run_job(store, at(day, "06:17"))
    out = task(store, {"action": "change", "what": "skip the briefing today"},
               now=at(day, "09:00"), said="Skip the briefing today.")
    assert out["ok"] and out["status"] == "skipped today", out
    assert row_of(store)["done_by"] == intentions.BY_SKIPPED
    assert self_lines(store, at(day, "09:05")) == []
    run_job(store, at(day + dt.timedelta(days=1), "06:17"))
    assert row_of(store)["due"]["day"] == (day + dt.timedelta(days=1)).isoformat()
    assert row_of(store).get("missed", []) == [], "a skipped day is closed, not missed"


# ====================================================================== (3)


def test_missed_at_the_next_days_making_and_a_fresh_one_is_due(store):
    day = _day()
    tomorrow = day + dt.timedelta(days=1)
    run_job(store, at(day, "06:17"))
    #: 05:00 the next robot-day: yesterday's is still held (513), and the
    #: Self block does not carry yesterday's as this morning's.
    early = at(tomorrow, "05:00")
    assert row_of(store)["due"]["day"] == day.isoformat()
    assert self_lines(store, early) == []
    run_job(store, at(tomorrow, "06:17"))
    row = row_of(store)
    assert row["missed"] == [day.isoformat()]
    assert row["due"]["day"] == tomorrow.isoformat()
    assert row["due"]["since"] == pytest.approx(at(tomorrow, "06:17"))
    assert listed(store, at(tomorrow, "06:20"))["missed"] == [day.isoformat()]
    #: Nothing deleted: the one row, and the ledger says which day was missed.
    assert [r["id"] for r in intentions.load(store)["intentions"]].count(TID) == 1
    missed = ledger(store)
    assert any(m.get("event") == "missed" and m.get("day") == day.isoformat()
               for m in missed)


# ====================================================================== (5)


def test_stop_on_his_turn_stores_the_setting_and_nothing_is_made_or_offered(store):
    from brain.console import domain_views

    day = _day()
    run_job(store, at(day, "06:17"))
    #: Not asked on this turn (no words of his): 677 refuses, nothing moves.
    refused = task(store, {"action": "remove", "what": "the morning briefing"},
                   now=at(day, "08:59"), run_id="r-none")
    assert refused["ok"] is False and refused["status"] == "refused"
    assert intentions.briefing_setting(intentions.load(store))["on"] is True
    off = task(store, {"action": "remove", "what": "the morning briefing"},
               now=at(day, "09:00"), said="Stop the morning briefing.")
    assert off["ok"] and off["status"] == "off", off
    state = intentions.load(store)
    assert state[intentions.BRIEFING_SETTING]["on"] is False
    assert row_of(store)["done_by"] == intentions.BY_STOPPED, "today's is closed"
    assert briefing_items(store, at(day, "09:05")) == []
    assert self_lines(store, at(day, "09:05")) == []
    tomorrow = day + dt.timedelta(days=1)
    run_job(store, at(tomorrow, "06:17"))
    assert not row_of(store).get("due"), "the job reads the setting: nothing made"
    assert briefing_items(store, at(tomorrow, "09:00")) == []
    assert self_lines(store, at(tomorrow, "09:00")) == []
    shown = domain_views.mind_domain(store, "tasks", now=at(tomorrow, "09:00"))
    assert shown["morning_briefing"]["on"] is False


def test_every_morning_restores_it(store):
    day = _day()
    tomorrow = day + dt.timedelta(days=1)
    task(store, {"action": "remove", "what": "the morning briefing"},
         now=at(day, "05:00"), said="Stop the morning briefing.")
    run_job(store, at(day, "06:17"))
    assert row_of(store) is None, "stopped before any was made: none is"
    on = task(store, {"action": "schedule", "do": "give me the briefing every morning",
                      "repeat": "daily", "time": "morning"}, now=at(day, "20:00"),
              run_id="r-on", said="Give me the briefing every morning.")
    assert on["ok"] and on["status"] == "on", on
    assert intentions.briefing_setting(intentions.load(store))["on"] is True
    run_job(store, at(tomorrow, "06:17"))
    assert row_of(store)["due"]["day"] == tomorrow.isoformat()
    #: One row: his "every morning" made no second task beside the job's.
    assert [r for r in intentions.load(store)["intentions"] if intentions.is_task(r)] \
        == [row_of(store)]


def test_an_ordinary_task_still_goes_to_the_tasks(store):
    out = task(store, {"action": "schedule", "do": "say take the bins out",
                       "repeat": "weekly", "days": ["thursday"], "time": "eight"},
               now=at(_day(), "06:00"))
    assert out["ok"] and out.get("kind") == "task" and out["id"] != TID


# ====================================================================== (4)


def test_the_ritual_row_is_closed_not_deleted_and_it_is_never_offered_twice(store):
    day = _day()
    #: The live row as 678 left it: its morning-briefing beat confirmed.
    state = rituals.empty_state(date=day.isoformat())
    beat = rituals.new_ritual(id="morning-briefing", title="Morning briefing",
                              prompt="Offer it.", status="confirmed", priority=40,
                              origin="seed",
                              trigger={"kind": "briefing_arrived", "person": "ryan"})
    state["rituals"].append(beat)
    store.set("state", rituals.STATE, {"json": state}, writer=WRITER)
    assert "morning-briefing" not in {s["id"] for s in rituals.SEEDS}, "the seed goes"
    row = rituals.find(rituals.load(store, date=day.isoformat()), "morning-briefing")
    assert row is not None, "closed, not deleted"
    assert row["status"] == rituals.STATUS_CLOSED and not rituals.live(row)
    run_job(store, at(day, "06:17"))
    now = at(day, "09:00")
    (only,) = briefing_items(store, now)
    assert only.origin == "intention", "the task's one item, no ritual beside it"
    claimed = rituals.claim(store, now=now, present=["Ryan"], ritual_id="morning-briefing",
                            tz=TZ)
    assert claimed is None
    #: And the row stays closed through a save of the rituals row.
    rituals.claim(store, now=now, present=["Ryan"], tz=TZ)
    kept = read_state(store, rituals.STATE)
    assert [r["status"] for r in kept["rituals"] if r["id"] == "morning-briefing"] \
        == [rituals.STATUS_CLOSED]
