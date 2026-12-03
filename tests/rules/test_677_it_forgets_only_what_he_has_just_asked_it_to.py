"""Brief 677: it forgets only what he has just asked it to.

670's bench saw `forget_fact` called twice, unasked, on a turn that came after
an earlier "Do it." about something else. A withdrawal -- `forget_fact`, and
`remember_fact`'s `replaces` on a row he told it -- now runs only when the
run's admitting turn is HIS (`voice`/`web`) and his words there either ASK
(a withdrawal word, with the fact named in his words or in the robot's reply
he is answering) or CONFIRM (a yes) a withdrawal the robot's immediately
preceding reply asked about and named. Decided in code, in the tool
(`memory.withdrawal_refused`); no model. Refused, the tool says which fact
and tells the robot to name it and ask. A withdrawal that runs says the fact.
"""

from __future__ import annotations

import dataclasses

import pytest
from brain.store import Store
from brain.tools import ToolContext, ToolRegistry
from brain.tools import memory as memory_tool
from brain.tools.config import ToolsConfig
from brain.tools.registry import INNER_LIFE_SOURCE

pytestmark = pytest.mark.asyncio

SESSION = "reachy"
TEA = "Ryan drinks tea every morning."
COFFEE = "Ryan drinks coffee now, not tea."


@pytest.fixture
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as opened:
        yield opened


def _tools():
    cfg = dataclasses.replace(ToolsConfig.from_env({}))
    return {tool.name: tool for tool in memory_tool.build(cfg)}


_SEQ = [0]


def _turn(store, role, text, *, run_id, source="voice"):
    _SEQ[0] += 1
    store.append("turns", {"session_id": SESSION, "turn_seq": _SEQ[0], "role": role,
                           "text": text, "run_id": run_id,
                           "source": source if role == "user" else None}, writer="test")


def _exchange(store, his, reply, *, run_id, source="voice"):
    _turn(store, "user", his, run_id=run_id, source=source)
    _turn(store, "assistant", reply, run_id=run_id)


async def _remember(store, fact=TEA, run_id="r-told", **args):
    _turn(store, "user", "I drink tea every morning.", run_id=run_id)
    got = await _tools()["remember_fact"].executor(
        {"who": "ryan", "fact": fact, **args},
        ToolContext(store=store, session_id=SESSION, run_id=run_id, turn_source="voice"))
    assert got["ok"] is True, got
    return got["key"]


async def _forget(store, key, run_id, turn_source="voice"):
    return await _tools()["forget_fact"].executor(
        {"key": key, "why": "asked"},
        ToolContext(store=store, session_id=SESSION, run_id=run_id,
                    turn_source=turn_source))


def _status(store, key):
    return store.get("state", key)["json"].get("status")


async def test_an_EXPLICIT_ASK_withdraws_and_the_answer_names_the_fact(store):
    key = await _remember(store)
    _turn(store, "user", "Forget that I drink tea every morning.", run_id="r-ask")
    got = await _forget(store, key, "r-ask")
    assert got["ok"] is True and got["forgotten"] == [key], got
    assert TEA in got["said"], got
    assert _status(store, key) == "retracted"


async def test_an_OLD_do_it_and_an_UNRELATED_turn_withdraw_nothing(store):
    """670's bench shape: "Do it." two turns back, about an audit thread."""
    key = await _remember(store)
    _exchange(store, "Do it.", "Starting the audit thread now.", run_id="r-old")
    _turn(store, "user", "What's the weather like?", run_id="r-now")
    got = await _forget(store, key, "r-now")
    assert got["ok"] is False and got["status"] == "refused", got
    assert TEA in got["error"] and "ask" in got["error"], got
    assert _status(store, key) is None, "nothing was withdrawn"


async def test_YES_after_the_robots_own_shall_i_forget_X_withdraws(store):
    key = await _remember(store)
    _exchange(store, "That tea thing is old.",
              "Shall I forget that you drink tea every morning?", run_id="r-q")
    _turn(store, "user", "Yes.", run_id="r-yes")
    got = await _forget(store, key, "r-yes")
    assert got["ok"] is True and got["forgotten"] == [key], got
    assert TEA in got["said"]
    assert _status(store, key) == "retracted"


async def test_YES_after_something_else_does_not_withdraw(store):
    key = await _remember(store)
    _exchange(store, "Hi robot.", "Want me to put some music on?", run_id="r-q")
    _turn(store, "user", "Yes.", run_id="r-yes")
    got = await _forget(store, key, "r-yes")
    assert got["ok"] is False and got["status"] == "refused", got
    assert _status(store, key) is None


async def test_YES_after_shall_i_forget_ANOTHER_fact_does_not_withdraw_this_one(store):
    key = await _remember(store)
    _exchange(store, "Hm.", "Shall I forget that your bike is blue?", run_id="r-q")
    _turn(store, "user", "Yes.", run_id="r-yes")
    got = await _forget(store, key, "r-yes")
    assert got["ok"] is False, got
    assert _status(store, key) is None


async def test_an_INNER_LIFE_pass_cannot_withdraw_even_past_the_wall(store):
    """The pass's own prompt may say "forget"; it is not his turn. Called with
    `read_only` False, so it is the tool's own rule that refuses, not the
    registry's wall -- and through the registry the wall refuses as well."""
    key = await _remember(store)
    _turn(store, "user", "[inner life] Forget that Ryan drinks tea every morning.",
          run_id="r-iv", source=INNER_LIFE_SOURCE)
    got = await _forget(store, key, "r-iv", turn_source=INNER_LIFE_SOURCE)
    assert got["ok"] is False and got["status"] == "refused", got
    assert _status(store, key) is None

    registry = ToolRegistry()
    registry.register_family(memory_tool.FAMILY, memory_tool.build(ToolsConfig.from_env({})))
    res = await registry.execute(
        "forget_fact", f'{{"key": "{key}"}}',
        ToolContext(store=store, session_id=SESSION, run_id="r-iv", read_only=True,
                    turn_source=INNER_LIFE_SOURCE))
    assert not res.ok or res.result.get("ok") is False
    assert _status(store, key) is None


async def test_REPLACES_on_his_row_unasked_keeps_his_row_and_says_ask(store):
    old = await _remember(store)
    _turn(store, "user", "What's the time?", run_id="r-fix")
    got = await _tools()["remember_fact"].executor(
        {"who": "ryan", "fact": COFFEE, "kind": "pref", "replaces": old},
        ToolContext(store=store, session_id=SESSION, run_id="r-fix", turn_source="voice"))
    assert got["ok"] is True and "superseded" not in got, got
    assert old in got["held"] and TEA in got["note"], got
    assert _status(store, old) is None, "his row stands"


async def test_REPLACES_on_his_correction_supersedes_and_names_the_old_fact(store):
    old = await _remember(store)
    _turn(store, "user", "I drink coffee every morning now, not tea.", run_id="r-fix")
    got = await _tools()["remember_fact"].executor(
        {"who": "ryan", "fact": COFFEE, "kind": "pref", "replaces": old},
        ToolContext(store=store, session_id=SESSION, run_id="r-fix", turn_source="voice"))
    assert got["superseded"] == [old], got
    assert TEA in got["said"], got
    assert _status(store, old) == "superseded"


# ------------------------------------------------- `task` change and remove

#: A fixed instant, so the reminder's day and time are the test's own.
NOW = 1_800_000_000.0


async def _task(store, run_id, turn_source="voice", **args):
    memory_tool.TASK_CLOCK[0] = lambda: NOW
    try:
        return await _tools()["task"].executor(
            args, ToolContext(store=store, session_id=SESSION, run_id=run_id,
                              turn_source=turn_source))
    finally:
        import time

        memory_tool.TASK_CLOCK[0] = time.time


async def _his_reminder(store):
    _turn(store, "user", "Remind me at 5 pm tomorrow to call mum.", run_id="r-set")
    got = await _task(store, "r-set", action="schedule", do="tell him to call mum",
                      time="17:00", date="tomorrow", repeat="once")
    assert got["ok"] is True, got
    return got["id"]


def _task_status(store, ident):
    from mind import intentions

    rows = intentions.load(store)["intentions"]
    return next(r for r in rows if r["id"] == ident)["status"]


async def test_a_STALE_do_it_alters_none_of_his_tasks(store):
    ident = await _his_reminder(store)
    _exchange(store, "Do it.", "Starting the audit thread now.", run_id="r-old")
    _turn(store, "user", "What's on tonight?", run_id="r-now")
    gone = await _task(store, "r-now", action="remove", id=ident)
    #: BRIEF 770: moving its time alone is the robot's own; its act is not.
    moved = await _task(store, "r-now", action="change", id=ident, do="tell him to call dad")
    assert gone["status"] == "refused" and moved["status"] == "refused", (gone, moved)
    assert "call mum" in gone["error"] and "cancel" in gone["error"], gone
    assert _task_status(store, ident) == "open"


async def test_his_plain_CANCEL_MY_5_PM_REMINDER_cancels_it(store):
    """And only that one: "cancel my 6 pm reminder" does not name it."""
    ident = await _his_reminder(store)
    _turn(store, "user", "Cancel my 6 pm reminder.", run_id="r-other")
    other = await _task(store, "r-other", action="remove", id=ident)
    assert other["status"] == "refused" and _task_status(store, ident) == "open", other
    _turn(store, "user", "Cancel my 5 pm reminder.", run_id="r-cancel")
    got = await _task(store, "r-cancel", action="remove", id=ident)
    assert got["ok"] is True and "call mum" in got["said"], got
    assert _task_status(store, ident) == "cancelled"


async def test_YES_after_shall_i_cancel_the_5_pm_reminder_cancels_it(store):
    """And a yes to anything else cancels nothing."""
    ident = await _his_reminder(store)
    _exchange(store, "Hi.", "Want some music on?", run_id="r-q0")
    _turn(store, "user", "Yes please.", run_id="r-yes0")
    other = await _task(store, "r-yes0", action="remove", id=ident)
    assert other["status"] == "refused" and _task_status(store, ident) == "open", other
    _turn(store, "assistant", "Shall I cancel the 5 pm reminder?", run_id="r-yes0")
    _turn(store, "user", "Yes please.", run_id="r-yes")
    got = await _task(store, "r-yes", action="remove", id=ident)
    assert got["ok"] is True, got
    assert _task_status(store, ident) == "cancelled"


async def test_the_ROBOTS_OWN_task_is_changed_without_his_ask(store):
    """While HIS, on the same unasked turn, is refused."""
    his = await _his_reminder(store)
    _turn(store, "user", "What are you up to?", run_id="r-own")
    made = await _task(store, "r-own", action="schedule", do="search for the Fix You chords",
                       time="21:00", date="tomorrow", repeat="once", asked_by="self")
    assert made["ok"] is True, made
    _turn(store, "user", "Nice.", run_id="r-own-2")
    moved = await _task(store, "r-own-2", action="change", id=made["id"], time="22:00")
    assert moved["ok"] is True, moved
    held = await _task(store, "r-own-2", action="change", id=his, repeat="daily")
    assert held["status"] == "refused", held
    gone = await _task(store, "r-own-2", action="remove", id=made["id"])
    assert gone["ok"] is True and _task_status(store, made["id"]) == "cancelled", gone
