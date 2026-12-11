"""BRIEF 859: he asked it to think something over, a first-class kind of item.

personality.md 4 (the inner life: mulling, research on its own) and 3.4 (the
agenda). Ryan, 2026-12-06: "I've told the robot to think something over. Is
is actually capable of doing this?", "a passive long-tail task, not a
immediate request", and to planning's proposal: "I think this should be a
first class thing yes".

THE FIXTURE is the exchange of 12-06 from 19:28:59Z (turns 55027 to 55039 on
the live store, read mode=ro), its rows BUILT HERE through the store's own
append, never copied: he says it might need a new name, asks it to think
about it, the robot says it will, he says "Yeah, just think it over."; the
runs made no tool call. Every stamp is the store's own clock.
"""

from __future__ import annotations

import asyncio
import json
import time
from typing import Any

import pytest
from brain.context.warm_memory import MemoryLegs, WarmMemory
from brain.gateway import TextDelta
from brain.mind_loop import inner_life as il
from brain.mind_loop.loop import MindConfig, MindLoop
from brain.store import Store
from brain.tools import ToolContext, ToolRegistry
from brain.tools import memory as memory_tool
from brain.tools.config import ToolsConfig
from brain.turn import ManualClock, RunEngine

from mind import agenda, asked, reach, residents

SESSION = "reachy"
NAME_TALK = "Been thinking uh you might need a new name, Reachy."
NAME_REPLY = "Oh? That's a big one. What were you thinking? [EMOTION:curious]"
HIS_ASK = "I actually don't have one picked out. I was wondering if you might think about it."
ASK_REPLY = ("That's a real gift, thanks. I'll actually think about it and come back to "
             "you with a few real options.")
JUST_THINK = "Yeah, just think it over."
WILL_DO = ("I will. Give me a bit -- I'd rather bring you something I actually like "
           "than the first thing that sounded good.")
CAPITAL = "What's the capital of France?"


@pytest.fixture
def store(tmp_path):
    with Store.open(tmp_path / "hexapod-859.db") as handle:
        yield handle


def turn(store: Any, role: str, text: str, run_id: str) -> int:
    row = {"session_id": SESSION, "role": role, "text": text, "run_id": run_id}
    if role == "user":
        row["source"] = "voice"
    return int(store.append("turns", row, writer="test-859"))


def asks(store: Any) -> list[dict[str, Any]]:
    return asked.items(store)


def tools() -> ToolRegistry:
    reg = ToolRegistry()
    reg.register_family("memory", memory_tool.build(ToolsConfig.from_env({})))
    return reg


def think_over(store: Any, run_id: str, arguments: dict[str, Any]) -> Any:
    ctx = ToolContext(store=store, session_id=SESSION, run_id=run_id)
    return asyncio.run(tools().execute("think_over", json.dumps(arguments), ctx))


def name_exchange(store: Any, *, replied: bool = True) -> int:
    turn(store, "user", NAME_TALK, "r-name")
    turn(store, "assistant", NAME_REPLY, "r-name")
    ident = turn(store, "user", HIS_ASK, "r-ask")
    if replied:
        turn(store, "assistant", ASK_REPLY, "r-ask")
    return ident


# ======================================================================
# (1) the ask is always kept
# ======================================================================


def test_his_ask_with_the_tool_called_writes_ONE_asked_item(store):
    asked.backstop(store, now=time.time(), session=SESSION)  # first sight: the cursor
    ident = name_exchange(store, replied=False)
    got = think_over(store, "r-ask", {"what": "a new name for yourself",
                                      "why": "thousands of kits are called Reachy"})
    assert got.ok, got
    turn(store, "assistant", ASK_REPLY, "r-ask")
    [item] = asks(store)
    assert item["state"] == asked.OPEN and item["turns"] == [ident]
    assert item["by"] == asked.BY_TOOL and item["what"] == "a new name for yourself"
    #: The backstop after the reply finds the run kept one: nothing more.
    asked.backstop(store, now=time.time(), session=SESSION)
    assert len(asks(store)) == 1


def test_his_ask_with_NO_tool_call_still_yields_the_item_AFTER_the_turn(store):
    asked.backstop(store, now=time.time(), session=SESSION)
    ident = name_exchange(store, replied=False)
    #: The reply has not been written: nothing is kept for it yet, so nothing
    #: may be claimed for it either.
    asked.backstop(store, now=time.time(), session=SESSION)
    assert asks(store) == []
    turn(store, "assistant", ASK_REPLY, "r-ask")
    asked.backstop(store, now=time.time(), session=SESSION)
    [item] = asks(store)
    assert item["turns"] == [ident] and item["by"] == asked.BY_BACKSTOP
    assert "new name" in item["context"], item["context"]
    #: "Yeah, just think it over." is the same ask: it joins, cited.
    again = turn(store, "user", JUST_THINK, "r-just")
    turn(store, "assistant", WILL_DO, "r-just")
    asked.backstop(store, now=time.time(), session=SESSION)
    [item] = asks(store)
    assert item["turns"] == [ident, again]
    #: The reply is told to say it will only once the item exists.
    assert "only after this returned ok" in memory_tool.THINK_OVER_DESCRIPTION
    from pathlib import Path

    text = (Path(__file__).resolve().parents[2] / "prompts/TOOLS.md").read_text("utf-8")
    assert "| `think_over` |" in text and "only after it returned ok" in text


def test_an_immediate_question_writes_NO_item(store):
    asked.backstop(store, now=time.time(), session=SESSION)
    turn(store, "user", CAPITAL, "r-cap")
    turn(store, "assistant", "Paris.", "r-cap")
    turn(store, "user", "What do you think about it?", "r-q")
    turn(store, "assistant", "I like it.", "r-q")
    turn(store, "user", "I'll think about it myself.", "r-own")
    turn(store, "assistant", "Sure.", "r-own")
    asked.backstop(store, now=time.time(), session=SESSION)
    assert asks(store) == []
    assert not asked.is_ask(CAPITAL)


def test_the_catch_up_keeps_past_asks_by_the_same_route(store, tmp_path):
    """Planning's addition: 12-06's ask, made before the backstop ran, is kept
    by the system's own route over past turns (dry run first)."""
    import importlib.util
    from pathlib import Path

    path = Path(__file__).resolve().parents[2] / "tools/catch_up_859_asks.py"
    spec = importlib.util.spec_from_file_location("catch_up_859", path)
    tool = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tool)
    ident = name_exchange(store)
    again = turn(store, "user", JUST_THINK, "r-just")
    turn(store, "assistant", WILL_DO, "r-just")
    since = store.query("turns", order="id asc", limit=1)[0]["ts"]
    dry = tool.plan(store, since=since, until=None, session=SESSION, now=time.time())
    assert (dry["opened"], dry["joined"]) == (1, 1)
    assert asks(store) == [], "a dry run writes nothing"
    asked.apply_plan(store, dry["actions"])
    [item] = asks(store)
    assert item["turns"] == [ident, again] and item["by"] == asked.BY_BACKSTOP
    assert asked.load(store).get(asked.CURSOR) is None, "the live cursor is not moved"


# ======================================================================
# (2) worked on, ahead of idle wondering
# ======================================================================


class ScriptedGateway:
    def __init__(self, *replies: str) -> None:
        self.replies = list(replies)
        self.requests: list[Any] = []

    def stream_turn(self, req):
        self.requests.append(req)
        reply = self.replies.pop(0) if self.replies else ""
        return self._run(reply)

    async def _run(self, reply):
        if reply:
            yield TextDelta(text=reply)

    async def aclose(self) -> None:
        pass


def _wondering(store: Any, n: int, salience: float, now: float) -> str:
    key = residents.arm_curiosity(store, now=now, faculty="loom", kind="loom",
                                  arm_id=f"wonder-{n}",
                                  question=f"why the shelf number {n} hums at dusk",
                                  watch_terms=[], refractory_s=10800.0,
                                  expires_in_s=5 * 86400.0)
    row = residents._raw(store, key) or {}
    store.set("state", key, {"json": {**row, "salience": salience, "last_decay_ts": now}},
              writer="mind.residents")
    return key


def _mull(store: Any, reply: str, now: float) -> ScriptedGateway:
    gateway = ScriptedGateway(reply)
    engine = RunEngine(store=store, gateway=gateway, broadcast=lambda s, f: None,
                       clock=ManualClock(1000.0), merge_window_s=0.0)
    mind = MindLoop(store=store, gateway=None, engine=engine,
                    config=MindConfig(enabled=True, inner_life=True), clock=lambda: now)
    asyncio.run(il.InnerLife(mind).mull("act"))
    return gateway


def test_with_an_ask_and_TEN_wonderings_of_equal_standing_the_next_pass_takes_the_ask(store):
    now = time.time()
    _, item = asked.ask(store, what=HIS_ASK, turn=55029, now=now, by=asked.BY_BACKSTOP)
    key = asked.key_of(item)
    keys = [_wondering(store, n, asked.STANDING, now) for n in range(10)]
    gateway = _mull(store, "THOUGHT nothing yet", now)
    sent = " ".join(str(m.get("content")) for m in gateway.requests[0].messages)
    assert key in sent and HIS_ASK[:30] in sent
    assert not any(k in sent for k in keys)
    assert asked.by_key(store, key)["passes"] == 1


def test_a_mulling_passes_kept_lines_land_ON_the_item(store):
    now = time.time()
    _, item = asked.ask(store, what="a new name for yourself", turn=7, now=now)
    key = asked.key_of(item)
    _mull(store, "\n".join((
        #: BRIEF 957: each claim line says what it rests on.
        "REFLECT A name of my own should be short and say I am the small one. "
        "[rests: guess]",
        f"RESOLVE {key} | Pip, Mote or Nib: small things that are still themselves.",
        "THOUGHT Pip feels most like mine. [rests: guess]")), now)
    got = asked.by_key(store, key)
    texts = [n["text"] for n in got["notes"]]
    assert any("short and say I am the small one" in t for t in texts), texts
    assert any("Pip feels most like mine" in t for t in texts), texts
    assert got["state"] == asked.HAS
    assert got["came_to"]["text"].startswith("Pip, Mote or Nib")
    [on] = [r for r in agenda.load(store).get("items") or () if r.get("origin") == asked.ORIGIN]
    assert agenda.kept_until_told(on) == key


# ======================================================================
# (3) back to him, marked
# ======================================================================


def test_a_finding_is_ONE_agenda_item_with_no_expiry_named_as_asked_and_telling_closes_it(store):
    now = time.time()
    _, item = asked.ask(store, what="a new name for yourself", turn=7, now=now)
    key = asked.key_of(item)
    assert asked.agenda_items(store, now=now) == []
    assert asked.on_line(store, key, kind="RESOLVE", source="Pip, or Nib.", now=now)
    [made] = asked.agenda_items(store, now=now)
    assert made.origin == asked.ORIGIN and made.until_told == key and made.store_key == key
    assert not agenda.aged_out(made, now, now + 60 * 86400.0), "no shelf life"
    line = residents.note_for_key(store, key)
    assert line.startswith("You asked me to think over") and "Pip, or Nib." in line
    assert reach.told(store, asked.ORIGIN, key, now=now + 5.0)
    assert asked.by_key(store, key)["state"] == asked.TOLD
    assert asked.agenda_items(store, now=now) == []
    assert not reach.told(store, asked.ORIGIN, key, now=now + 6.0), "told once"


@pytest.mark.asyncio
async def test_did_you_think_about_x_gets_the_items_state_in_the_first_request(store):
    from tests.rules.test_645_a_lookup_starts_early_and_folds_into_the_reply import (
        Gateway,
        engine_for,
        his_turn,
        tail_of,
    )

    asked.ask(store, what="a new name for yourself", turn=7, now=time.time(),
              context="him: you might need a new name, Reachy")
    warm = WarmMemory(store)
    await asyncio.to_thread(warm.load)
    gateway = Gateway([[TextDelta(text="Not yet.")]])
    engine, _sink = engine_for(store, gateway, [])
    engine.late_context.memory_legs = MemoryLegs(warm, gateway, store=store)

    async def landed(_sid):
        for lookup in engine.late_context.holding.every():
            if lookup.origin == "warm" and lookup.task is not None:
                await asyncio.gather(lookup.task, return_exceptions=True)

    engine.history_gate = landed
    await his_turn(engine, "Did you think about a new name for yourself yet?")
    tail = tail_of(gateway.requests[0])
    assert "he asked me to think over: a new name for yourself" in tail, tail
    assert "not got to it yet" in tail, tail


def test_never_mind_RETRACTS_by_its_own_route_and_deletes_nothing(store):
    now = time.time()
    _, item = asked.ask(store, what="a new name for yourself", turn=7, now=now)
    key = asked.key_of(item)
    asked.on_line(store, key, kind="RESOLVE", source="Pip.", now=now)
    assert [r for r in agenda.load(store)["items"] if agenda.kept_until_told(r) == key]
    turn(store, "user", "Never mind the name thing.", "r-drop")
    got = think_over(store, "r-drop", {"what": "the name", "drop": True})
    assert got.ok, got
    kept = asked.by_key(store, key)
    assert kept is not None and kept["state"] == asked.DROPPED
    assert kept["what"] == "a new name for yourself"
    assert not [r for r in agenda.load(store)["items"] if agenda.kept_until_told(r) == key]
    assert asked.next_to_work(store, now) is None


# ======================================================================
# (4) he can see them
# ======================================================================


def test_the_console_lists_them_beside_its_goals(store):
    from brain.console import domain_views

    now = time.time()
    asked.ask(store, what="a new name for yourself", turn=7, now=now)
    got = domain_views.mind_domain(store, "asked", now=now)
    [row] = got["items"]
    assert "he asked me to think over: a new name for yourself" in json.dumps(row)
    assert row["state"] == asked.OPEN and row["passes"] == 0 and row["turns"] == [7]
