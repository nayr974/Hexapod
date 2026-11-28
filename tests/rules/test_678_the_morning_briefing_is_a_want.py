"""Brief 678: the morning briefing is a want of its own.

(1) A seeded ritual `morning-briefing` beside morning-greeting and
welcome-back: once each of his days, when that day's briefing has arrived, it
makes ONE agenda item of origin ritual, which ends with the day (or when
given) and carries the content by reference.
(2) It rides his good morning: on his first exchange of the day while it is
due, the reply is told to go on into the briefing, and reading it marks it
given (`via: greeting`).
(3) Ungreeted, it is offered: the item competes at a ritual's value, the raise
claims it with a one-line offer; his yes reads it, a no or a rebuff declines it
for the day; the beat's own firing pressure holds a second offer.
(4) Asked, the reply reads it: 11-25's "Fair enough. Let me look." ended on a
promise after an acknowledgement, no call was made, and 670's continuation
read only a reply's OPENING -- now a reply that ends on a promise is continued
and the call is made.
(5) "give me the briefing every morning", "stop the morning briefing" and
"skip the briefing today" switch the ritual through the task tool, both ways.
(6) The console's agenda view shows the ritual, today's item and how it ended.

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
from brain.gateway import TextDelta, ToolCallDelta
from brain.store import Store
from brain.tools import ToolContext, ToolRegistry
from brain.tools import memory as memory_tool
from brain.tools.config import ToolsConfig
from mind.common import DEFAULT_TZ, read_state

from mind import agenda, rituals

SESSION = "reachy"
TZ = DEFAULT_TZ
RID = "morning-briefing"
WRITER = "test.678"


@pytest.fixture
def store(tmp_path):
    with Store.open(tmp_path / "hexapod-678.db") as handle:
        yield handle


def _day(offset: int = 0) -> dt.date:
    local = dt.datetime.fromtimestamp(time.time(), ZoneInfo(TZ)) - dt.timedelta(hours=4)
    return local.date() - dt.timedelta(days=2) + dt.timedelta(days=offset)


def at(day: dt.date, hhmm: str) -> float:
    hour, minute = (int(p) for p in hhmm.split(":"))
    return dt.datetime(day.year, day.month, day.day, hour, minute,
                       tzinfo=ZoneInfo(TZ)).timestamp()


def iso(epoch: float) -> str:
    return dt.datetime.fromtimestamp(epoch, dt.UTC).isoformat().replace("+00:00", "Z")


def arrive(store: Any, day: dt.date, hhmm: str = "05:20", *, stories: int = 3) -> float:
    """The summarise job's row for `day`, written at `hhmm` local."""
    when = at(day, hhmm)
    store.set("state", "briefing.summary", {"json": {
        "at": iso(when), "for_date": day.isoformat(), "no_news": False,
        "stories": [f"Story {i}." for i in range(stories)],
        "text": "Opener.\n\n## Highlights\n\n" + "\n\n".join(
            f"Story {i}." for i in range(stories))}}, writer=WRITER)
    return when


def two_seed_row(store: Any, day: dt.date) -> None:
    """The live shape before 678: the September row with the two seeds."""
    state = rituals.empty_state(date=day.isoformat())
    state["rituals"] = [r for r in state["rituals"] if r["id"] != RID]
    store.set("state", rituals.STATE, {"json": state}, writer=WRITER)


def items_of(store: Any, now: float) -> list[agenda.Item]:
    return [i for i in rituals.agenda_items(store, now=now, tz=TZ)
            if i.ritual_id == RID]


# ====================================================================== (1)


def test_the_ritual_is_seeded_beside_the_two_and_added_to_a_live_row(store):
    day = _day()
    seeds = {s["id"] for s in rituals.SEEDS}
    assert {"morning-greeting", "welcome-back", RID} <= seeds
    two_seed_row(store, day)
    row = rituals.find(rituals.load(store, date=day.isoformat()), RID)
    assert row is not None and row["status"] == "confirmed"
    assert row["trigger"]["kind"] == rituals.KIND_BRIEFING


def test_one_item_a_day_once_the_days_briefing_has_arrived(store):
    day = _day()
    two_seed_row(store, day)
    assert items_of(store, at(day, "07:00")) == [], "nothing arrived, nothing offered"
    arrive(store, day - dt.timedelta(days=1))
    assert items_of(store, at(day, "07:00")) == [], "yesterday's briefing is not today's"
    summary_at = arrive(store, day)
    (item,) = items_of(store, at(day, "07:00"))
    assert item.origin == "ritual" and item.ritual_id == RID
    #: By reference: the row and the summary's own stamp, never its text.
    assert item.condition["ref"] == "state.briefing.summary"
    assert item.condition["summary_at"] == iso(summary_at)
    assert "Story" not in json.dumps(item.as_row(now=at(day, "07:00")))


def test_the_item_ends_with_the_day(store):
    day = _day()
    arrive(store, day)
    now = at(day, "07:00")
    state = agenda.empty_state()
    (item,) = items_of(store, now)
    agenda.add(state, item, now=now)
    store.set("state", agenda.STATE, {"json": state}, writer=WRITER)
    #: Re-offered at noon, it keeps its 07:00 stamp and still ends at midnight.
    (again,) = items_of(store, at(day, "12:00"))
    agenda.add(state, again, now=at(day, "12:00"))
    assert agenda.sweep(state, now=at(day, "23:59"), tz=TZ) == []
    assert agenda.sweep(state, now=at(day + dt.timedelta(days=1), "00:01"), tz=TZ) \
        == [item.ident()]


def test_given_ends_the_day_and_takes_the_item_off(store):
    day = _day()
    arrive(store, day)
    now = at(day, "07:00")
    state = agenda.empty_state()
    (item,) = items_of(store, now)
    agenda.add(state, item, now=now)
    store.set("state", agenda.STATE, {"json": state}, writer=WRITER)
    assert rituals.briefing_given(store, now=at(day, "07:30"), first_today=False)
    assert [r for r in read_state(store, agenda.STATE)["items"]
            if r.get("ritual_id") == RID] == []
    assert items_of(store, at(day, "09:00")) == []
    tomorrow = day + dt.timedelta(days=1)
    arrive(store, tomorrow)
    assert len(items_of(store, at(tomorrow, "07:00"))) == 1, "and tomorrow is its own"


# ====================================================================== (2)


def _rows(store: Any) -> dict[str, Any]:
    out = {}
    for key in (rituals.STATE, "briefing.summary"):
        got = store.get("state", key)
        if got is not None:
            out[key] = got["json"]
    return out


def _self_lines(store: Any, now: float) -> list[str]:
    from brain.context.self_block import compose

    rows = _rows(store)
    return compose({k: v for k, v in rows.items() if v is not None}, now=now, tz=TZ)


def test_while_due_his_good_morning_is_told_to_go_on_into_it(store):
    day = _day()
    two_seed_row(store, day)
    arrive(store, day)
    lines = _self_lines(store, at(day, "07:40"))
    due = [x for x in lines if x.startswith("Morning briefing:")]
    assert due and "good morning" in due[0] and "briefing_read" in due[0]
    assert "anything for him" in due[0], "his 'something for me?' is this"
    from brain.context.blocks import render_self

    rows = _rows(store)
    #: Carried whole whatever the budget (11-25: the news line is the last).
    assert "Morning briefing:" in render_self(rows, now=at(day, "07:40"), budget=1, tz=TZ)
    rituals.briefing_given(store, now=at(day, "07:45"), first_today=True)
    assert not [x for x in _self_lines(store, at(day, "07:50"))
                if x.startswith("Morning briefing:")]


async def _briefing_read(store: Any, *, now: float, run_id: str) -> dict:
    from brain.integrations import briefing as briefing_mod

    (tool,) = briefing_mod.build_tools(
        store, clock=lambda: dt.datetime.fromtimestamp(now, dt.UTC))
    ctx = ToolContext(store=store, session_id=SESSION, run_id=run_id, turn_source="voice")
    return await tool.executor({}, ctx)


def his_turn_row(store: Any, when: float, text: str, run_id: str) -> None:
    """His turn, stamped at `when` by the store's own clock seam."""
    from brain.store import store as store_mod

    real = store_mod.utcnow
    store_mod.utcnow = lambda: iso(when)
    try:
        store.append("turns", {"session_id": SESSION, "role": "user", "source": "voice",
                               "run_id": run_id, "text": text}, writer=WRITER)
    finally:
        store_mod.utcnow = real


def test_read_on_his_first_exchange_of_the_day_is_given_with_his_good_morning(store):
    day = _day()
    arrive(store, day)
    his_turn_row(store, at(day - dt.timedelta(days=1), "21:00"), "Night.", "r-last-night")
    his_turn_row(store, at(day, "07:40"), "Good morning.", "r-morning")
    out = asyncio.run(_briefing_read(store, now=at(day, "07:40") + 2, run_id="r-morning"))
    assert out["ok"] is True
    status = rituals.briefing_status(store, now=at(day, "07:41"), tz=TZ)
    assert status["outcome"] == rituals.GIVEN and status["via"] == rituals.VIA_GREETING


def test_read_later_in_the_day_when_he_asks_is_given_as_asked(store):
    day = _day()
    arrive(store, day)
    his_turn_row(store, at(day, "07:40"), "Morning.", "r-1")
    his_turn_row(store, at(day, "07:58"), "Yeah, that one.", "r-2")
    asyncio.run(_briefing_read(store, now=at(day, "07:58") + 2, run_id="r-2"))
    status = rituals.briefing_status(store, now=at(day, "07:59"), tz=TZ)
    assert status["outcome"] == rituals.GIVEN and status["via"] == rituals.VIA_ASKED


def test_an_inner_pass_reading_it_gives_nothing(store):
    day = _day()
    arrive(store, day)

    async def inner() -> None:
        from brain.integrations import briefing as briefing_mod

        (tool,) = briefing_mod.build_tools(
            store, clock=lambda: dt.datetime.fromtimestamp(at(day, "07:00"), dt.UTC))
        await tool.executor({}, ToolContext(store=store, session_id=SESSION,
                                            run_id="r-iv", turn_source="inner_life"))

    asyncio.run(inner())
    assert rituals.briefing_status(store, now=at(day, "07:01"), tz=TZ)["due"] is True


# ====================================================================== (3)


def test_ungreeted_it_competes_at_a_ritual_value_and_is_claimed_with_one_line(store):
    day = _day()
    arrive(store, day)
    (item,) = items_of(store, at(day, "07:00"))
    assert item.value == agenda.VALUE_BY_ORIGIN["ritual"]
    assert item.must_by is None, "pressure only: not an obligation"
    assert item.best_moment == agenda.MOMENT_ANY
    claimed = rituals.claim(store, now=at(day, "09:00"), present=["Ryan"], ritual_id=RID,
                            tz=TZ)
    assert claimed and claimed["id"] == RID
    assert "one short line" in claimed["cause"] and "do not read it yet" in claimed["cause"]
    from brain.social import perform as perform_mod

    perform_mod._honor_ritual(store, claimed, spoken="Your briefing's in. Want it now?",
                              was_silent=False, at=at(day, "09:00"))
    #: The beat's own firing holds the next offer: pressure, not a count.
    assert items_of(store, at(day, "09:05")) == []
    assert rituals.claim(store, now=at(day, "09:40"), present=["Ryan"], ritual_id=RID,
                         tz=TZ) is None


def _offer(store: Any, day: dt.date, when: float) -> None:
    from brain.social import perform as perform_mod

    claimed = rituals.claim(store, now=when, present=["Ryan"], ritual_id=RID, tz=TZ)
    perform_mod._honor_ritual(store, claimed, spoken="Your briefing's in. Want it now?",
                              was_silent=False, at=when)


def _last_bid(store: Any, when: float) -> None:
    from brain.social import last_bid

    store.set("state", last_bid.STATE_KEY, {"json": {
        "at": when, "ts": iso(when), "rung": 4, "kind": "remark", "who": "id:Ryan",
        "want": "morning briefing", "said": "Your briefing's in. Want it now?",
        "origin": "ritual", "agenda_id": "ritual:id:Ryan:morning briefing",
        "topic_key": "", "delivered": True, "taken_up": False}}, writer=WRITER)


@pytest.mark.parametrize("answer", ["No, not now.", "Nah.", "I don't care.",
                                    "Not interested."])
def test_a_no_or_a_rebuff_to_the_offer_declines_it_for_the_day(store, answer):
    from brain.social import last_bid

    day = _day()
    arrive(store, day)
    offered = at(day, "09:00")
    _offer(store, day, offered)
    _last_bid(store, offered)
    turn = {"role": "user", "source": "voice", "session_id": SESSION,
            "ts": iso(offered + 20), "text": answer}
    assert last_bid._take_up(store, turn, run_id="r-no", session_id=SESSION, window=None)
    status = rituals.briefing_status(store, now=offered + 30, tz=TZ)
    assert status["outcome"] == rituals.DECLINED and status["via"] == rituals.VIA_BID
    assert items_of(store, at(day, "21:00")) == []


def test_his_yes_reads_it_and_is_given_on_the_offer(store):
    from brain.social import last_bid

    day = _day()
    arrive(store, day)
    offered = at(day, "09:00")
    _offer(store, day, offered)
    lines = _self_lines(store, offered + 10)
    assert any("just offered" in x and "briefing_read" in x for x in lines)
    his_turn_row(store, offered - 3600, "Morning.", "r-early")
    his_turn_row(store, offered + 20, "Yeah, go on.", "r-yes")
    asyncio.run(_briefing_read(store, now=offered + 22, run_id="r-yes"))
    _last_bid(store, offered)
    last_bid._take_up(store, {"role": "user", "source": "voice", "session_id": SESSION,
                              "ts": iso(offered + 20), "text": "Yeah, go on."},
                      run_id="r-yes", session_id=SESSION, window=None)
    status = rituals.briefing_status(store, now=offered + 30, tz=TZ)
    assert status["outcome"] == rituals.GIVEN and status["via"] == rituals.VIA_BID


def test_the_offer_answer_reader():
    for no in ("no", "No thanks.", "not now", "Nope, later.", "skip it", "I don't care"):
        assert rituals.briefing_refused(no), no
    for yes in ("yes", "Yeah, go on.", "Sure.", "Go ahead, read it.", "No way, really? Yes."):
        assert not rituals.briefing_refused(yes), yes


# ====================================================================== (4)


@pytest.mark.asyncio
async def test_asked_for_it_the_reply_that_ends_on_a_promise_makes_the_call(store):
    from tests.rules.test_645_a_lookup_starts_early_and_folds_into_the_reply import (
        Gateway,
        engine_for,
        his_turn,
        judged,
        judgement_done,
        spoken,
    )
    from tests.rules.test_tool_loop import tool

    reads: list = []

    async def briefing_read(args, ctx):
        reads.append(ctx.turn_source)
        return {"ok": True, "stories": ["King tides and storms up the coast."]}

    #: 11-25 15:58:00Z, run rf00f2d556ecc, verbatim: no call, no continuation.
    gateway = Gateway([[TextDelta(text="[EMOTION:happy] Fair enough. Let me look.")],
                       [ToolCallDelta(id="c1", name="briefing_read", arguments_json="{}")],
                       [TextDelta(text=" King tides are meeting storms up the coast.")]],
                      judge=judged())
    engine, sink = engine_for(store, gateway, [tool("briefing_read", briefing_read,
                                                    family="briefing", read_only=True)])
    engine.history_gate = lambda sid: judgement_done(engine)
    await his_turn(engine, "Yeah, that one.")
    assert reads, "the briefing was read on the turn he asked"
    assert spoken(sink).endswith("King tides are meeting storms up the coast.")


def test_the_end_of_a_reply_is_read_for_a_promise():
    from brain.context.history import ends_on_promise, opens_with_promise

    for text in ("[EMOTION:happy] Fair enough. Let me look.",
                 "Something for you? Let me check what I've got.",
                 "Sure thing. One sec."):
        assert ends_on_promise(text) and not opens_with_promise(text), text
    for text in ("It's in the blue tin, I think.", "Let me look. It's raining.", ""):
        assert not ends_on_promise(text), text


# ====================================================================== (5)


def task(store: Any, arguments: dict[str, Any], *, now: float) -> dict:
    ctx = ToolContext(store=store, session_id=SESSION, run_id="r-task", turn_source="voice")
    reg = ToolRegistry()
    reg.register_family("memory", memory_tool.build(ToolsConfig.from_env({})))
    memory_tool.TASK_CLOCK[0] = lambda: now
    try:
        return asyncio.run(reg.execute("task", json.dumps(arguments), ctx)).result
    finally:
        memory_tool.TASK_CLOCK[0] = time.time


def test_stop_then_every_morning_switch_the_ritual_both_ways(store):
    day = _day()
    arrive(store, day)
    off = task(store, {"action": "remove", "do": "the morning briefing"}, now=at(day, "06:00"))
    assert off["ok"] and off["status"] == "off"
    assert rituals.find(rituals.load(store), RID)["status"] == rituals.STATUS_OFF
    assert items_of(store, at(day, "07:00")) == []
    assert not [x for x in _self_lines(store, at(day, "07:00")) if x.startswith("Morning")]
    on = task(store, {"action": "schedule", "do": "give me the briefing every morning",
                      "repeat": "daily", "time": "morning"}, now=at(day, "06:30"))
    assert on["ok"] and on["status"] == "on"
    assert len(items_of(store, at(day, "07:00"))) == 1
    #: No task row was made beside it: the briefing would come twice.
    assert not (read_state(store, "mind.intentions") or {}).get("intentions")


def test_skip_today_is_todays_outcome_and_tomorrow_comes_back(store):
    day = _day()
    arrive(store, day)
    out = task(store, {"action": "change", "what": "the briefing today", "later": True},
               now=at(day, "06:00"))
    assert out["ok"] and out["status"] == "skipped today"
    assert rituals.briefing_status(store, now=at(day, "07:00"), tz=TZ)["outcome"] \
        == rituals.SKIPPED
    assert items_of(store, at(day, "07:00")) == []
    tomorrow = day + dt.timedelta(days=1)
    arrive(store, tomorrow)
    assert len(items_of(store, at(tomorrow, "07:00"))) == 1


def test_an_ordinary_task_still_goes_to_the_tasks(store):
    day = _day()
    out = task(store, {"action": "schedule", "do": "say take the bins out",
                       "repeat": "weekly", "days": ["thursday"], "time": "eight"},
               now=at(day, "06:00"))
    assert out["ok"] and out.get("kind") == "task"


# ====================================================================== (6)


def test_the_console_shows_the_ritual_todays_item_and_how_it_ended(store):
    from brain.console import social_views

    day = _day()
    arrive(store, day)
    now = at(day, "07:00")
    state = agenda.empty_state()
    (item,) = items_of(store, now)
    agenda.add(state, item, now=now)
    store.set("state", agenda.STATE, {"json": state}, writer=WRITER)
    view = social_views.agenda(store, now=now + 60)["briefing"]
    assert view["ritual"] == RID and view["on"] is True and view["today"] == "due"
    assert view["item"] and view["item"]["origin"] == "ritual"
    rituals.briefing_given(store, now=now + 120, first_today=True)
    view = social_views.agenda(store, now=now + 180)["briefing"]
    assert view["today"] == rituals.GIVEN and view["via"] == rituals.VIA_GREETING
    assert view["item"] is None
    assert view["days"][0]["day"] == day.isoformat() and view["days"][0]["outcome"] == "given"
