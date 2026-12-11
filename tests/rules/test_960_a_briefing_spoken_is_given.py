"""Brief 960: a briefing SPOKEN to him is given, whatever turn spoke it.

12-11: the robot read today's briefing out unasked when he arrived (a
presence turn, 15:30Z, `briefing_read` ok); the tool marked the task only on
a voice or web turn, so it stood open, and at 16:02 the robot offered it
again ("the briefing's still sitting here unread") and, asked "Didn't you
read it when I woke up?", invented a reason. The fix, tested here:

(1) a reply that read the briefing and REACHED HIM (its speech outcome,
    `spoken` or `cut`) marks it given at its last spoken token, on any turn;
    a read never spoken (an inner pass, a dropped reply) marks nothing;
(2) every offer (the Self block line, the agenda raise, the room raise)
    reads that one mark;
(3) the context after delivery says it gave today's briefing and when;
(4) a part given (a greeting with the weather, or a reply he cut) keeps it
    due for THE REST only, and the offer names the rest, never "unread".

Every day is derived from the clock this run is under; no date literal.
"""

from __future__ import annotations

import asyncio
import datetime as dt
import time
from types import SimpleNamespace
from typing import Any
from zoneinfo import ZoneInfo

import pytest
from brain.integrations import briefing as briefing_module
from brain.mind_loop.speech_outcome import RECORDER
from brain.store import Store
from brain.tools import ToolContext
from mind.common import DEFAULT_TZ

from mind import intentions

SESSION = "reachy"
TZ = DEFAULT_TZ
TID = intentions.BRIEFING_TASK_ID
WRITER = "test.960"
STORM = "A storm crossed the island overnight, knocking out power to thousands of homes."
TRANSIT = "Transit talks resumed and stalled again over weekend bus schedules."
SUMMARY_TEXT = ("A wet morning on the island.\n\n## Highlights\n\n"
                f"{STORM}\n\n{TRANSIT}")


#: The test's wall clock (epoch), set by each step; the heard listener and
#: the tool read it.
CLOCK = [0.0]


@pytest.fixture
def store(tmp_path):
    from brain.mind_loop import speech_outcome

    with Store.open(tmp_path / "hexapod-960.db") as handle:
        was = RECORDER._store
        listeners = list(getattr(speech_outcome, "HEARD_LISTENERS", []))
        RECORDER.bind(handle)
        CLOCK[0] = at(_day(), "06:00")
        #: The brain's start (960b: the listener is the one live marker).
        bind = getattr(briefing_module, "bind_delivery", None)
        if bind is not None:
            bind(handle, clock=lambda: utc(CLOCK[0]))
        try:
            yield handle
        finally:
            RECORDER.bind(was)
            if hasattr(speech_outcome, "HEARD_LISTENERS"):
                speech_outcome.HEARD_LISTENERS[:] = listeners


def _day() -> dt.date:
    local = dt.datetime.fromtimestamp(time.time(), ZoneInfo(TZ)) - dt.timedelta(hours=4)
    return local.date() - dt.timedelta(days=3)


def at(day: dt.date, hhmm: str) -> float:
    hour, minute = (int(p) for p in hhmm.split(":"))
    return dt.datetime(day.year, day.month, day.day, hour, minute,
                       tzinfo=ZoneInfo(TZ)).timestamp()


def utc(epoch: float) -> dt.datetime:
    return dt.datetime.fromtimestamp(epoch, dt.UTC)


class StubGateway:
    def __init__(self, text: str = SUMMARY_TEXT) -> None:
        self.text = text

    async def complete(self, request):
        return type("R", (), {"text": self.text})()


def run_job(store: Any, when: float, text: str = SUMMARY_TEXT) -> None:
    """The REAL summarise job, its fetch's cache fresh: it makes today's task."""
    store.set("state", briefing_module.CACHE_KEY, {"json": {
        "fetched_at": utc(when).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "sources": [{"source": "https://feed.example", "ok": True, "items": 3}],
        "items": [{"title": f"headline {i}", "source": "https://feed.example"}
                  for i in range(3)], "ok": 1}}, writer=WRITER)
    asyncio.run(briefing_module.summarize_handler(
        store=store, gateway=StubGateway(text), clock=lambda: utc(when))())
    assert intentions.briefing_row(intentions.load(store))["due"], "the fixture's task"


def stamp_ts(store: Any, table: str, rid: int, when: float) -> None:
    """`ts` is the store's to write; a row's instant is set from the test day."""
    import sqlite3

    con = sqlite3.connect(store.path)
    try:
        con.execute(f"UPDATE {table} SET ts = ? WHERE id = ?",  # noqa: S608 - test's own
                    (utc(when).isoformat(timespec="milliseconds").replace("+00:00", "Z"),
                     rid))
        con.commit()
    finally:
        con.close()


def read_on(store: Any, *, now: float, run_id: str, source: str) -> None:
    """The tool on a run, with the rows the engine and the registry write for
    it: one `tool_calls` row (the answer) and the `tool_call` ledger row."""
    import json

    from brain import row_keys as rk

    CLOCK[0] = now
    (tool,) = briefing_module.build_tools(store, clock=lambda: utc(now))
    ctx = ToolContext(store=store, session_id=SESSION, run_id=run_id, turn_source=source)
    answer = asyncio.run(tool.executor({}, ctx))
    assert answer["ok"] is True
    rid = store.append("tool_calls", {"run_id": run_id, "name": "briefing_read",
                                      "arguments": "{}", "result": json.dumps(answer),
                                      "ms": 1, "error": None}, writer=WRITER)
    stamp_ts(store, "tool_calls", int(rid), now)
    lid = store.append("ledger", {"source": rk.TOOL_CALL_SOURCE, "json": {
        "event": rk.TOOL_CALL_EVENT, rk.TOOL_CALL_FAMILY: "briefing",
        rk.TOOL_CALL_NAME: "briefing_read", rk.TOOL_CALL_OK: True,
        rk.TOOL_CALL_RUN_ID: run_id, "session_id": SESSION}}, writer=WRITER)
    stamp_ts(store, "ledger", int(lid), now)


def reply(store: Any, run_id: str, text: str, source: str) -> None:
    store.append("turns", {"session_id": SESSION, "role": "assistant", "source": source,
                           "run_id": run_id, "text": text}, writer=WRITER)


def observer(text: str, spoken: int | None = None) -> Any:
    n = len(text)
    return SimpleNamespace(run_id="", progress=SimpleNamespace(
        spoken_chars=n if spoken is None else spoken, emitted_chars=n))


def speak(run_id: str, text: str) -> None:
    """The gateway's own calls for a reply spoken to its end."""
    obs = observer(text)
    RECORDER.note_terminal(obs, "final", run_id=run_id)
    RECORDER.note_audio(obs, True, "audio.start", run_id=run_id)
    RECORDER.note_audio(obs, False, "audio.end", run_id=run_id, spoken_ms=4000)


def cut(run_id: str, text: str, heard: int) -> None:
    """His barge-in, `heard` characters into the reply."""
    obs = observer(text, spoken=heard)
    RECORDER.note_audio(obs, True, "audio.start", run_id=run_id)
    RECORDER.note_audio(obs, False, "barge_in", run_id=run_id, spoken_ms=1500)


def row_of(store: Any) -> dict:
    return intentions.briefing_row(intentions.load(store))


def self_lines(store: Any, now: float) -> list[str]:
    from brain.context.self_block import compose

    got = store.get("state", intentions.STATE)
    rows = {intentions.STATE: got["json"]} if got else {}
    return [x for x in compose(rows, now=now, tz=TZ) if x.startswith("Morning briefing:")]


def offers(store: Any, now: float) -> list[str]:
    """Every word an offer of it is made with: the agenda item and its raise
    note, and the room raise."""
    out = [i.why + " | " + intentions.task_note(store, i.store_key, now=now)
           for i in intentions.agenda_items(store, now=now, tz=TZ) if i.subject == TID]
    out += [intentions.room_task_note(r, now=now) for r in intentions.room_tasks_due(store)
            if r.get("id") == TID]
    return out


WHOLE = (f"Hey Ryan. Partly cloudy here, high of 7. {STORM} And {TRANSIT}")


def test_a_briefing_spoken_on_an_unasked_arrival_turn_is_not_offered_again(store):
    day = _day()
    run_job(store, at(day, "06:20"))
    #: 12-11's shape: his arrival, an unasked turn that read it out.
    read_on(store, now=at(day, "08:30"), run_id="r-arrive", source="presence")
    reply(store, "r-arrive", WHOLE, "presence")
    speak("r-arrive", WHOLE)
    row = row_of(store)
    assert "due" not in row, "spoken to him on an arrival turn: given"
    assert row[intentions.GIVEN_FIELD]["whole"] is True
    later = at(day, "09:02")
    assert offers(store, later) == [], "no rung offers it again"
    assert not intentions.briefing_due(intentions.load(store), now=later)["due"]
    assert intentions.refresh_tasks(store, now=later, tz=TZ)["due"] == []


def test_the_context_after_delivery_says_it_gave_it_and_when(store):
    day = _day()
    run_job(store, at(day, "06:20"))
    read_on(store, now=at(day, "09:02"), run_id="r-his", source="voice")
    reply(store, "r-his", WHOLE, "voice")
    speak("r-his", WHOLE)
    (line,) = self_lines(store, at(day, "10:00"))
    assert "gave him today's briefing at 09:02" in line
    assert "unread" not in line and "has not had it" not in line


def test_a_part_given_offers_only_the_rest(store):
    day = _day()
    run_job(store, at(day, "06:20"))
    #: A read on his arrival that he cut after the weather and the first
    #: story (960b: a read SPOKEN to its end is all of it, by that fact).
    part = f"Hey Ryan. Partly cloudy here, high of 7. {STORM}"
    whole = f"{part} And {TRANSIT}"
    read_on(store, now=at(day, "08:30"), run_id="r-part", source="presence")
    reply(store, "r-part", whole, "presence")
    cut("r-part", whole, heard=len(part))
    row = row_of(store)
    assert row.get("due"), "a part given leaves THE REST due"
    given = row[intentions.GIVEN_FIELD]
    assert given["whole"] is False and given["told"] == [0]
    now = at(day, "09:00")
    (line,) = self_lines(store, now)
    assert "part of today's briefing at 8:30 am" in line and "Transit talks" in line
    assert "storm" not in line.lower(), "the part given is not offered again"
    assert "has not had it yet" not in line and "came in" not in line
    for words in offers(store, now):
        assert "Transit talks" in words and "storm" not in words.lower(), words
    #: His barge-in cuts the next reply inside the rest: still due, the
    #: rest still named; then the rest spoken whole closes it.
    rest = f"The other one: {TRANSIT}"
    read_on(store, now=at(day, "09:10"), run_id="r-cut", source="voice")
    reply(store, "r-cut", rest, "voice")
    cut("r-cut", rest, heard=len("The other one:"))
    assert row_of(store).get("due"), "cut before the story: the rest is still his"
    read_on(store, now=at(day, "09:20"), run_id="r-rest", source="voice")
    reply(store, "r-rest", rest, "voice")
    speak("r-rest", rest)
    assert "due" not in row_of(store)
    assert "gave him today's briefing at 09:20" in self_lines(store, at(day, "09:30"))[0]


def test_a_read_never_spoken_marks_nothing(store):
    day = _day()
    run_job(store, at(day, "06:20"))
    #: An inner pass reads it to itself: no audio, ever.
    read_on(store, now=at(day, "07:00"), run_id="r-inner", source="inner_life")
    reply(store, "r-inner", WHOLE, "inner_life")
    RECORDER.note_run_end(observer(""), "final", run_id="r-inner")
    #: His turn read it, and the reply was dropped before a frame of it went out.
    read_on(store, now=at(day, "09:02"), run_id="r-dropped", source="voice")
    reply(store, "r-dropped", WHOLE, "voice")
    RECORDER.note_cancelled(observer(WHOLE, spoken=0), run_id="r-dropped", why="drop")
    row = row_of(store)
    assert row.get("due"), "a read never spoken is not given"
    assert intentions.GIVEN_FIELD not in row
    (line,) = self_lines(store, at(day, "09:05"))
    assert "has not had it yet" in line


# ============================================ planning's additions (A) (B) (C)


def his_turn(store: Any, run_id: str, text: str) -> None:
    store.append("turns", {"session_id": SESSION, "role": "user", "source": "voice",
                           "run_id": run_id, "text": text}, writer=WRITER)


def task_call(store: Any, arguments: dict[str, Any], *, now: float, run_id: str) -> dict:
    import json

    from brain.tools import ToolRegistry
    from brain.tools import memory as memory_tool
    from brain.tools.config import ToolsConfig

    ctx = ToolContext(store=store, session_id=SESSION, run_id=run_id, turn_source="voice")
    reg = ToolRegistry()
    reg.register_family("memory", memory_tool.build(ToolsConfig.from_env({})))
    memory_tool.TASK_CLOCK[0] = lambda: now
    try:
        return asyncio.run(reg.execute("task", json.dumps(arguments), ctx)).result
    finally:
        memory_tool.TASK_CLOCK[0] = time.time


def spoken_turn_at(store: Any, run_id: str, text: str, when: float) -> int:
    """An assistant turn spoken to its end at `when` (the record a restart reads)."""
    import sqlite3

    rid = store.append("turns", {"session_id": SESSION, "role": "assistant",
                                 "source": "voice", "run_id": run_id, "text": text,
                                 "speech_outcome": "spoken"}, writer=WRITER)
    stamp = utc(when).isoformat(timespec="milliseconds").replace("+00:00", "Z")
    con = sqlite3.connect(store.path)
    try:
        con.execute("UPDATE turns SET ts = ? WHERE id = ?", (stamp, rid))
        con.commit()
    finally:
        con.close()
    return int(rid)


def test_A_a_reply_that_reads_it_from_context_with_no_tool_is_given(store):
    """12-11 16:02:45Z: a voice reply read the briefing out of its context
    ("here it is now: partly cloudy, high of 7 ...") with no briefing_read."""
    day = _day()
    run_job(store, at(day, "06:20"))
    clock = [at(day, "09:00")]
    briefing_module.bind_delivery(store, clock=lambda: utc(clock[0]))
    #: Chat that tells no story is no delivery.
    chat = "Morning, Ryan. Partly cloudy here, high of 7."
    reply(store, "r-chat", chat, "voice")
    speak("r-chat", chat)
    assert row_of(store).get("due"), "the weather alone is not the briefing"
    clock[0] = at(day, "09:05")
    said = f"Here it is now: partly cloudy, high of 7. {STORM} Also, {TRANSIT}"
    reply(store, "r-context", said, "voice")
    speak("r-context", said)
    row = row_of(store)
    assert "due" not in row, "told from context, no tool: given"
    assert row[intentions.GIVEN_FIELD]["whole"] is True
    assert "gave him today's briefing at 09:05" in self_lines(store, at(day, "09:30"))[0]


def test_B_his_mark_it_done_closes_today_as_given_and_never_stops_it(store):
    """12-11 16:51:23Z: "You've read it out twice, little buddy, you can just
    mark that as resolved." The robot called `remove` by id, was refused twice
    (he had not said stop), and said "Right. Resolved." with nothing done."""
    day = _day()
    run_job(store, at(day, "06:20"))
    his_turn(store, "r-done", "You've read it out twice, little buddy, you can just mark "
                              "that as resolved.")
    got = task_call(store, {"action": "remove", "id": TID}, now=at(day, "09:51"),
                    run_id="r-done")
    assert got["ok"] is True and got["status"] == "given today", got
    row = row_of(store)
    assert "due" not in row and row[intentions.GIVEN_FIELD]["whole"] is True
    state = intentions.load(store)
    assert intentions.briefing_setting(state)["on"] is True, "given is never stopped"
    assert offers(store, at(day, "10:00")) == []
    assert "gave him today's briefing at 09:51" in self_lines(store, at(day, "10:00"))[0]


def test_B_the_robots_own_done_needs_the_speech_record(store):
    day = _day()
    run_job(store, at(day, "06:20"))
    #: No word of his, nothing spoken: refused, still due, still on.
    his_turn(store, "r-ask", "What's on today?")
    got = task_call(store, {"action": "change", "what": "mark the briefing done"},
                    now=at(day, "09:00"), run_id="r-ask")
    assert got["ok"] is False and row_of(store).get("due"), got
    #: Spoken today (a reply that told it, before the listener was bound):
    #: the record lets the robot close it as given.
    spoken_turn_at(store, "r-said", f"The news: {STORM} {TRANSIT}", at(day, "08:30"))
    his_turn(store, "r-ask2", "Anything else?")
    got = task_call(store, {"action": "change", "what": "mark the briefing done"},
                    now=at(day, "09:10"), run_id="r-ask2")
    assert got["ok"] is True and got["status"] == "given today", got
    assert intentions.briefing_setting(intentions.load(store))["on"] is True


def test_C_a_briefing_spoken_before_a_restart_is_given_at_start(store):
    day = _day()
    run_job(store, at(day, "06:20"))
    spoken_turn_at(store, "r-before", f"Morning! {STORM} And {TRANSIT}", at(day, "08:30"))
    assert row_of(store).get("due"), "the fixture: open when the brain went down"
    #: The brain comes up.
    briefing_module.bind_delivery(store, clock=lambda: utc(at(day, "09:00")))
    row = row_of(store)
    assert "due" not in row, "spoken today: settled at start"
    assert "gave him today's briefing at 08:30" in self_lines(store, at(day, "09:05"))[0]
    #: The start wires it (one call beside the recorder's bind).
    import inspect

    from brain import app

    assert "bind_delivery(self.store)" in inspect.getsource(app)


# ======================================================= 960b: the live misses

PRICE = ("Vancouver's benchmark home price slipped again in November, the sixth "
         "monthly drop in a row.")
WINDOWS = "Microsoft pushed a Windows update that broke printing for some offices."
MCLEAN = "Don McLean announced a farewell tour with a stop in Victoria next spring."
FIRST = f"An uneasy morning.\n\n## Highlights\n\n{PRICE}\n\n{WINDOWS}\n\n{MCLEAN}"
LATER = ("A quiet afternoon.\n\n## Highlights\n\n"
         "Ferry sailings were cancelled after a mechanical fault on the Coastal Renaissance.\n\n"
         "The legislature passed a housing bill after a late-night sitting.\n\n"
         "A rare snowy owl was spotted near the airport for a third day.\n\n"
         "Hydro crews restored service across the peninsula by evening.\n\n"
         "City council delayed a vote on the bike lane network until January.")


def said_at(store: Any, run_id: str, text: str, when: float, *,
            outcome: str = "spoken") -> int:
    """An assistant turn of the record, its audio's outcome already written."""
    rid = store.append("turns", {"session_id": SESSION, "role": "assistant",
                                 "source": "presence", "run_id": run_id, "text": text,
                                 "speech_outcome": outcome}, writer=WRITER)
    stamp_ts(store, "turns", int(rid), when)
    return int(rid)


def restart(store: Any, when: float) -> None:
    CLOCK[0] = when
    briefing_module.bind_delivery(store, clock=lambda: utc(CLOCK[0]))


def test_960b_a_delivery_of_the_first_of_two_summaries_settles_at_start(store):
    """12-11: read on his arrival (rb40bc4044e14, 15:30:45Z, spoken t61696),
    then the 16:20Z re-summary replaced the stories it had read."""
    day = _day()
    run_job(store, at(day, "06:20"), FIRST)
    #: The record as the live brain left it (no listener heard it then).
    from brain.mind_loop import speech_outcome

    speech_outcome.HEARD_LISTENERS[:] = []
    read_on(store, now=at(day, "08:30"), run_id="r-arrive", source="presence")
    said_at(store, "r-arrive", "Hey Ryan. Partly cloudy here, high of 7. The usual "
            "rundown is in.", at(day, "08:30"))
    run_job(store, at(day, "10:20"), LATER)
    assert row_of(store).get("due")
    restart(store, at(day, "11:00"))
    row = row_of(store)
    assert "due" not in row, "a spoken briefing_read is a delivery by that fact"
    assert row[intentions.GIVEN_FIELD]["run_id"] == "r-arrive"
    assert "gave him today's briefing at 08:30" in self_lines(store, at(day, "11:05"))[0]


def test_960b_three_ok_reads_are_all_found_past_500_ledger_rows(store):
    from brain.mind_loop import speech_outcome

    from brain import row_keys as rk

    day = _day()
    run_job(store, at(day, "06:20"), FIRST)
    speech_outcome.HEARD_LISTENERS[:] = []
    read_on(store, now=at(day, "08:30"), run_id="r-1", source="presence")
    said_at(store, "r-1", "Morning, Ryan. Here's the rundown.", at(day, "08:30"))
    for i in range(500):
        store.append("ledger", {"source": rk.TOOL_CALL_SOURCE, "json": {
            "event": rk.TOOL_CALL_EVENT, rk.TOOL_CALL_NAME: "camera", rk.TOOL_CALL_OK: True,
            rk.TOOL_CALL_RUN_ID: f"r-cam-{i}"}}, writer=WRITER)
    read_on(store, now=at(day, "09:23"), run_id="r-2", source="inner_life")
    read_on(store, now=at(day, "12:26"), run_id="r-3", source="inner_life")
    found = briefing_module.ok_reads(store, since=at(day, "06:20"))
    assert [r["run_id"] for r in found] == ["r-1", "r-2", "r-3"]
    restart(store, at(day, "13:00"))
    assert "due" not in row_of(store), "the first, spoken, is found and settles"


def test_960b_a_no_tool_read_out_matches_the_summary_current_then(store):
    """12-11 16:02:45Z (t61738): read out of context, no tool, from the 13:20
    summary; the 16:20 re-summary is not what it is matched against."""
    from brain.mind_loop import speech_outcome

    day = _day()
    run_job(store, at(day, "06:20"), FIRST)
    speech_outcome.HEARD_LISTENERS[:] = []
    said_at(store, "r-ctx", f"Here it is now: partly cloudy, high of 7. {PRICE} {WINDOWS} "
            f"And {MCLEAN}", at(day, "09:02"))
    run_job(store, at(day, "10:20"), LATER)
    got = briefing_module.spoken_record(store, now=at(day, "11:00"))
    assert [g["run_id"] for g in got] == ["r-ctx"]
    assert got[0]["told"] == [0, 1, 2] and len(got[0]["stories"]) == 3, "the earlier one"
    #: The same words said after the re-summary tell none of ITS stories.
    said_at(store, "r-late", f"Earlier: {PRICE} {WINDOWS} And {MCLEAN}", at(day, "10:40"))
    got = briefing_module.spoken_record(store, now=at(day, "11:00"))
    assert [g["run_id"] for g in got] == ["r-ctx"]
    restart(store, at(day, "11:00"))
    assert "due" not in row_of(store)


def test_960b_a_read_whose_reply_was_never_spoken_does_not_count(store):
    from brain.mind_loop import speech_outcome

    day = _day()
    run_job(store, at(day, "06:20"), FIRST)
    speech_outcome.HEARD_LISTENERS[:] = []
    read_on(store, now=at(day, "08:30"), run_id="r-drop", source="voice")
    said_at(store, "r-drop", f"Here's the news. {PRICE}", at(day, "08:30"),
            outcome="cancelled")
    assert [r["run_id"] for r in briefing_module.ok_reads(store, since=at(day, "06:20"))] \
        == ["r-drop"]
    assert briefing_module.spoken_record(store, now=at(day, "09:00")) == []
    restart(store, at(day, "09:00"))
    assert row_of(store).get("due"), "read, never spoken: not given"
