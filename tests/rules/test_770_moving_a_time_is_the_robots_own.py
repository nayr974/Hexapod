"""Brief 770: moving a task's time is the robot's own; today's briefing takes a time.

Ryan: "I'm not sure if the robot tried to change the time of the briefing task
or something else, but it should be able to I would think"; amended: "I did
give the robot my word, but I think it should be free to move it".

(1)+(B) `change` whose only fields (besides action/id/what) are `later`,
        `time` or `date` skips 677's rule on any task, his or its own; 677
        still holds `do`, the recurrence, `remove`, and the briefing's skip.
(2)     `change` naming the briefing with a `time` holds TODAY's briefing not
        due before that local time today; tomorrow's is made as ever.
(3)     A call 677 refused, made again in the session's last ten minutes, is
        answered "already refused at HH:MM; ask him, do not call again".

Every day is derived from the clock this run is under or from the row the
test seeds; no date literal.
"""

from __future__ import annotations

import asyncio
import copy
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
from mind.common import DEFAULT_TZ

from mind import intentions

SESSION = "reachy"
TZ = DEFAULT_TZ
TID = intentions.BRIEFING_TASK_ID
WRITER = "test.770"


@pytest.fixture
def store(tmp_path):
    with Store.open(tmp_path / "hexapod-770.db") as handle:
        yield handle


def _day(offset: int = 0) -> dt.date:
    local = dt.datetime.fromtimestamp(time.time(), ZoneInfo(TZ)) - dt.timedelta(hours=4)
    return local.date() - dt.timedelta(days=3) + dt.timedelta(days=offset)


def at(day: dt.date, hhmm: str) -> float:
    hour, minute = (int(p) for p in hhmm.split(":"))
    return dt.datetime(day.year, day.month, day.day, hour, minute,
                       tzinfo=ZoneInfo(TZ)).timestamp()


_SEQ = [0]


def turn(store: Any, role: str, text: str, *, run_id: str, source: str | None = "voice") -> None:
    _SEQ[0] += 1
    store.append("turns", {"session_id": SESSION, "turn_seq": _SEQ[0], "role": role,
                           "text": text, "run_id": run_id,
                           "source": source if role == "user" else None}, writer=WRITER)


def task(store: Any, arguments: dict[str, Any], *, now: float, run_id: str = "r-task") -> dict:
    ctx = ToolContext(store=store, session_id=SESSION, run_id=run_id, turn_source="voice")
    reg = ToolRegistry()
    reg.register_family("memory", memory_tool.build(ToolsConfig.from_env({})))
    memory_tool.TASK_CLOCK[0] = lambda: now
    try:
        return asyncio.run(reg.execute("task", json.dumps(arguments), ctx)).result
    finally:
        memory_tool.TASK_CLOCK[0] = time.time


def row(store: Any, ident: str) -> dict:
    return copy.deepcopy(next(r for r in intentions.load(store)["intentions"]
                              if r["id"] == ident))


class StubGateway:
    async def complete(self, request):
        return type("R", (), {"text": "A wet morning.\n\n## Highlights\n\nRain."})()


def run_job(store: Any, when: float) -> dict:
    """The REAL summarise job, its fetch's cache fresh, at `when`."""
    stamp = dt.datetime.fromtimestamp(when, dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    store.set("state", briefing_module.CACHE_KEY, {"json": {
        "fetched_at": stamp,
        "sources": [{"source": "https://feed.example", "ok": True, "items": 3}],
        "items": [{"title": f"headline {i}", "source": "https://feed.example"}
                  for i in range(3)], "ok": 1}}, writer=WRITER)
    return asyncio.run(briefing_module.summarize_handler(
        store=store, gateway=StubGateway(),
        clock=lambda: dt.datetime.fromtimestamp(when, dt.UTC))())


def his_reminder(store: Any, now: float, **extra: Any) -> str:
    turn(store, "user", "Remind me to call mum.", run_id="r-set")
    got = task(store, {"action": "schedule", "do": "tell him to call mum", **extra},
               now=now, run_id="r-set")
    assert got["ok"] is True, got
    return got["id"]


# ====================================================================== (1)


def test_LATER_alone_on_his_due_task_after_not_yet_is_accepted_and_nothing_else_moves(store):
    day = _day()
    ident = his_reminder(store, at(day, "08:00"), time="09:00", date="today", repeat="once")
    intentions.refresh_tasks(store, now=at(day, "09:00"), offer=False)
    before = row(store, ident)
    assert before.get("due"), "due at nine"
    #: The robot's raise did not name the task by its words; he answers it.
    turn(store, "assistant", "Hey -- that thing you wanted a nudge about is up.",
         run_id="r-raise")
    turn(store, "user", "Not yet, robot.", run_id="r-not-yet")
    got = task(store, {"action": "change", "id": ident, "later": True,
                       "what": "call mum"}, now=at(day, "09:05"), run_id="r-not-yet")
    assert got["ok"] is True and got["said"].startswith("later, then:"), got
    after = row(store, ident)
    assert json.dumps(after["schedule"], sort_keys=True) == \
        json.dumps(before["schedule"], sort_keys=True)
    assert after["do"] == before["do"]
    assert after.get("eased"), "eased: it comes back"


def test_TIME_alone_on_his_task_unasked_is_accepted_and_says_the_new_time(store):
    day = _day()
    ident = his_reminder(store, at(day, "08:00"), time="17:00", repeat="days",
                         days=["monday", "thursday"])
    before = row(store, ident)
    turn(store, "user", "What's on tonight?", run_id="r-unasked")
    got = task(store, {"action": "change", "id": ident, "time": "18:00"},
               now=at(day, "08:30"), run_id="r-unasked")
    assert got["ok"] is True, got
    assert "6:00 pm" in got["said"], got
    after = row(store, ident)
    assert after["do"] == before["do"]
    assert {k: v for k, v in after["schedule"].items() if k != "time"} == \
        {k: v for k, v in before["schedule"].items() if k != "time"}
    assert after["schedule"]["time"] == "18:00"


def test_DO_or_REPEAT_unasked_on_his_task_is_still_refused(store):
    day = _day()
    ident = his_reminder(store, at(day, "08:00"), time="17:00", repeat="daily")
    before = row(store, ident)
    turn(store, "user", "What's on tonight?", run_id="r-unasked")
    act = task(store, {"action": "change", "id": ident, "do": "tell him to call dad"},
               now=at(day, "08:30"), run_id="r-unasked")
    rep = task(store, {"action": "change", "id": ident, "repeat": "weekdays"},
               now=at(day, "08:30"), run_id="r-unasked")
    both = task(store, {"action": "change", "id": ident, "time": "18:00",
                        "repeat": "weekdays"}, now=at(day, "08:30"), run_id="r-unasked")
    gone = task(store, {"action": "remove", "id": ident}, now=at(day, "08:30"),
                run_id="r-unasked")
    assert [x.get("status") for x in (act, rep, both, gone)] == ["refused"] * 4
    assert row(store, ident) == before


# ====================================================================== (2)


def test_the_BRIEFING_with_a_time_unasked_is_not_due_before_it_and_tomorrow_is_as_ever(store):
    day = _day()
    tomorrow = day + dt.timedelta(days=1)
    run_job(store, at(day, "06:17"))
    setting = copy.deepcopy(intentions.load(store).get(intentions.BRIEFING_SETTING))
    schedule = row(store, TID)["schedule"]
    got = task(store, {"action": "change", "what": "the morning briefing", "time": "9am"},
               now=at(day, "07:00"), run_id="r-none")
    assert got["ok"] is True and "9:00 am" in got["said"], got
    intentions.refresh_tasks(store, now=at(day, "08:59"), offer=False)
    state = intentions.load(store)
    assert intentions.briefing_due(state, now=at(day, "08:59"))["due"] is False
    assert intentions.task_want(intentions.briefing_row(state), now=at(day, "08:59")) == 0.0
    intentions.refresh_tasks(store, now=at(day, "09:00"), offer=False)
    due = intentions.briefing_due(intentions.load(store), now=at(day, "09:00"))
    assert due["due"] is True and due["since"] == pytest.approx(at(day, "09:00"))
    assert intentions.load(store).get(intentions.BRIEFING_SETTING) == setting
    assert row(store, TID)["schedule"] == schedule
    run_job(store, at(tomorrow, "06:17"))
    made = row(store, TID)
    assert made["due"] == {"since": pytest.approx(at(tomorrow, "06:17")),
                           "day": tomorrow.isoformat()}
    assert "held" not in made and made.get("missed", []) == [day.isoformat()]


def test_the_BRIEFING_skip_unasked_is_still_refused(store):
    day = _day()
    run_job(store, at(day, "06:17"))
    got = task(store, {"action": "change", "what": "skip the briefing today"},
               now=at(day, "08:00"), run_id="r-none")
    assert got["ok"] is False and got["status"] == "refused", got
    assert row(store, TID).get("due"), "still due"


# ====================================================================== (3)


def test_a_SECOND_identical_refused_call_says_already_refused(store):
    day = _day()
    ident = his_reminder(store, at(day, "08:00"), time="17:00", repeat="daily")
    turn(store, "user", "What's on tonight?", run_id="r-unasked")
    first = task(store, {"action": "remove", "id": ident}, now=at(day, "08:30"),
                 run_id="r-unasked")
    second = task(store, {"action": "remove", "id": ident}, now=at(day, "08:34"),
                  run_id="r-unasked")
    assert first["status"] == "refused" and "already refused" not in first["error"]
    assert second["status"] == "refused", second
    assert "already refused at 08:30; ask him, do not call again" in second["error"], second
    #: Words only: the eleventh minute is a fresh refusal, and the task stands.
    late = task(store, {"action": "remove", "id": ident}, now=at(day, "08:45"),
                run_id="r-unasked")
    assert "already refused" not in late["error"]
    assert row(store, ident)["status"] == "open"


# ============================================= the four live runs, 14:41Z 770

#: The briefing row as it stood at 14:41Z (gx10-1, read mode=ro): raised at
#: 14:40:47 ("Morning. Your briefing came in at 6:20 -- want me to read it?"),
#: so DONE by `raised`, `undone_due` held. Values verbatim from the store.
LIVE_ROW = {
    "id": TID, "do": "give Ryan today's briefing",
    "trigger": {"kind": "schedule", "classes": [], "verbs": [], "refractory_s": 3600.0},
    "fire_mode": "recurring", "origin": "self", "stakes": "relational",
    "created_by": "briefing_summarize", "status": "open", "created_at": "2026-11-28",
    "created_ts": 1795904405.012606, "last_fired_ts": 1796308846.2096157, "fired_count": 4,
    "quote": "", "speaker_verified": False, "task": True,
    "schedule": {"repeat": "on_briefing", "tz": "America/Vancouver"}, "asked_by": "ryan",
    "source": "briefing_summarize",
    "on_his_word": "decision 192; 678b (2026-11-28): the briefing job schedules it",
    "last_occurrence_ts": 1796304003.229655, "next_due_ts": None, "made_day": "2026-12-03",
    "summary_at": "2026-12-03T13:20:03.229Z", "done_ts": 1796308846.2096157,
    "late_s": 4843.0, "done_by": "raised", "done_count": 6, "closed_turn": 51268,
    "closed_run": "rb54bdcab9100",
    "undone_due": {"since": 1796304003.229655, "day": "2026-12-03"}}
#: (turn_seq, role, source, run_id, text), turns 51267-51275 of session reachy.
LIVE_TURNS = [
    (44803, "user", "social", "rb54bdcab9100", "(nobody said anything to me just now)"),
    (44804, "assistant", None, "rb54bdcab9100",
     "Morning. Your briefing came in at 6:20 — want me to read it?"),
    (44805, "user", "voice", "r90ab691b7fb2", "Not yet, robot."),
    (44806, "assistant", None, "r90ab691b7fb2", "Okay, it'll keep.\n\nAlright, I'll hold it."),
    (44807, "user", "voice", "r7a96b3c28eba", "Thanks for the robot."),
    (44808, "assistant", None, "r7a96b3c28eba",
     "Ha, you're welcome.\n\nIt'll wait till you're ready."),
    (44809, "user", "voice", "rb172876e8a2a", "You're the best. R.T."),
    (44810, "assistant", None, "rb172876e8a2a", "You're not wrong.\n\nWant it now, or later?"),
    (44811, "user", "voice", "r894e707e7e03", "Neither."),
]
LIVE_RUNS = ("r90ab691b7fb2", "r7a96b3c28eba", "rb172876e8a2a", "r894e707e7e03")


def seed_live(store: Any) -> float:
    state = intentions.load(store)
    state["intentions"] = [copy.deepcopy(LIVE_ROW)]
    intentions.save(store, state)
    for seq, role, source, run_id, text in LIVE_TURNS:
        store.append("turns", {"session_id": SESSION, "turn_seq": seq, "role": role,
                               "text": text, "run_id": run_id, "source": source},
                     writer=WRITER)
    return float(LIVE_ROW["done_ts"]) + 18.0  # 14:41:04Z, run 1's call


def test_the_LIVE_rows_677_admits_not_yet_and_refuses_the_rest_and_later_now_runs(store):
    """Stepped on the real rows: "Not yet, robot." after the robot's own offer
    PASSES 677 (`_named` by the reply's "briefing" against the key's head),
    so run 1's refusal was not 677's on the briefing's true id; the other
    three have no withdrawal word and no yes. Since 770 `later` alone needs
    no asking, and every one of the four runs moves it."""
    now = seed_live(store)
    named = memory_tool.task_named(LIVE_ROW)
    verdicts = []
    for run_id in LIVE_RUNS:
        ctx = ToolContext(store=store, session_id=SESSION, run_id=run_id,
                          turn_source="voice")
        verdicts.append(memory_tool.withdrawal_refused(store, ctx, [(TID, named)],
                                                       ask="change"))
    assert verdicts[0] == ""
    assert all(v.startswith("not done: he has not asked") for v in verdicts[1:])
    for run_id in LIVE_RUNS:
        state = intentions.load(store)
        state["intentions"] = [copy.deepcopy(LIVE_ROW)]
        intentions.save(store, state)
        got = task(store, {"action": "change", "id": TID, "later": True,
                           "what": "the briefing"}, now=now, run_id=run_id)
        assert got["ok"] is True and got["said"].startswith("later, then:"), (run_id, got)
    #: A guessed id alone is no 677 refusal: it is "no open task has the id",
    #: which the gateway's tool_call row also files as `Refused`.
    wrong = task(store, {"action": "change", "id": "morning briefing", "later": True},
                 now=now, run_id=LIVE_RUNS[0])
    assert wrong["ok"] is False and "status" not in wrong
    assert wrong["error"].startswith("no open task has the id 'morning briefing'"), wrong


# ================================================================ ADDITION (4)


def test_a_WRONG_id_with_WHAT_the_briefing_and_LATER_eases_todays_briefing(store):
    day = _day()
    run_job(store, at(day, "06:17"))
    got = task(store, {"action": "change", "id": "morning briefing", "later": True,
                       "what": "the briefing"}, now=at(day, "08:00"), run_id="r-none")
    assert got["ok"] is True and got["id"] == TID and got["said"].startswith("later, then:"), got
    assert row(store, TID).get("eased"), "today's briefing task is eased"


def test_a_WRONG_id_on_the_live_row_with_what_still_finds_it(store):
    now = seed_live(store)
    got = task(store, {"action": "change", "id": "briefing", "later": True,
                       "what": "the morning briefing"}, now=now, run_id=LIVE_RUNS[0])
    assert got["ok"] is True and got["id"] == TID, got


def test_a_WRONG_id_and_no_WHAT_lists_the_open_ids_and_acts(store):
    day = _day()
    ident = his_reminder(store, at(day, "08:00"), time="17:00", repeat="daily")
    got = task(store, {"action": "change", "id": "task call mum", "time": "18:00"},
               now=at(day, "08:30"), run_id="r-none")
    assert got["ok"] is False, got
    assert "no open task has the id 'task call mum'" in got["error"], got
    assert repr(ident) in got["error"] and "tell him to call mum" in got["error"], got


def test_the_DUE_task_line_in_the_prompt_carries_its_id(store):
    day = _day()
    run_job(store, at(day, "06:17"))
    line = intentions.task_line(row(store, TID), now=at(day, "08:00"))
    assert f"(task id: {TID})" in line, line


# ================================================================ ADDITION (5)


def test_the_REFUSED_event_carries_its_text_and_the_call(store):
    day = _day()
    ident = his_reminder(store, at(day, "08:00"), time="17:00", repeat="daily")
    turn(store, "user", "What's on tonight?", run_id="r-unasked")
    args = {"action": "remove", "id": ident}
    got = task(store, args, now=at(day, "08:30"), run_id="r-unasked")
    assert got["status"] == "refused", got
    events = [r["json"] if isinstance(r["json"], dict) else json.loads(r["json"])
              for r in store.query("ledger", where={"source": intentions.LEDGER_SOURCE},
                                   order="id")]
    [refused] = [e for e in events if e.get("event") == "refused"]
    assert refused["error"] == got["error"][:200] and refused["error"]
    assert refused["arguments"] == args
