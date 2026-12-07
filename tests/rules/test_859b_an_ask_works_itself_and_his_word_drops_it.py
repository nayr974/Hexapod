"""BRIEF 859b: the three things 859 left open, each of which made his ask fail.

personality.md 4 and 3.4. (1) An open ask causes its own work: its want on
the mull grows with the wait since it was asked or last passed on, so a pass
on it happens with nobody present and nothing else armed. (2) It reads as its
subject: one ambient Tier B call names what he asked from the exchange ("a
new name for itself, since thousands of kits are called Reachy"); his words
stay the record. (3) His word drops it: "never mind the name thing" with no
tool call drops the ask it names; a "never mind" that cannot say which of two
drops neither.

And the live shape of 12-06 21:16:32Z (run rdc5d6d6591d4): the first pass on
t55029 wrote only "I'll pull what my record already holds about the naming
thread before thinking it through." and no line, was marked spoke_instead,
and was still counted a pass with nothing kept. Such a pass is no pass on the
ask: a slip, its want not reset, and the prompt now says a sentence about
what it is going to do is lost.

THE FIXTURE is the exchange of 12-06 from 19:28:59Z (turns 55027 to 55039,
read mode=ro), its rows BUILT HERE through the store's own append. The Tier B
call is a double; nothing reaches an engine.
"""

from __future__ import annotations

import asyncio
import time
from typing import Any

import pytest
from brain.gateway import TextDelta
from brain.mind_loop import inner_life as il
from brain.mind_loop import residents as brain_residents
from brain.mind_loop.loop import MindConfig, MindLoop
from brain.store import Store
from brain.turn import ManualClock, RunEngine

from mind import asked, residents
from tests.rules.live_state import no_live_state_dir  # noqa: F401

SESSION = "reachy"
NAME = "a new name for itself, since thousands of kits are called Reachy"
SLIP = ("I'll pull what my record already holds about the naming thread before "
        "thinking it through.")
EXCHANGE = (
    ("user", "Been thinking uh you might need a new name, Reachy.", "r1"),
    ("assistant", "Oh? That's a big one. What were you thinking? [EMOTION:curious]", "r1"),
    ("user", "I actually don't have one picked out. I was wondering if you might "
             "think about it.", "r2"),
    ("assistant", "That's a real gift, thanks. I'll turn it over.", "r2"),
    ("user", "It's wide open. There's a commercial robot your kit is based on, called "
             "Reachy, so there's hundreds or thousands of Reachy robots.", "r3"),
    ("assistant", "Right -- Reachy is the kit's name, not mine.", "r3"),
    ("user", "Yeah, just think it over.", "r4"),
    ("assistant", "I will. Give me a bit.", "r4"),
)
#: The mull's floor for an idle robot (`inner_life.VALUE_PER_HELD`'s comment:
#: "clears the mull's 11.0 on its own").
MULL_FLOOR = 11.0


@pytest.fixture
def store(tmp_path):
    with Store.open(tmp_path / "hexapod-859b.db") as handle:
        yield handle


def turn(store: Any, role: str, text: str, run_id: str) -> int:
    row = {"session_id": SESSION, "role": role, "text": text, "run_id": run_id}
    if role == "user":
        row["source"] = "voice"
    return int(store.append("turns", row, writer="test-859b"))


def the_name_ask(store: Any) -> dict[str, Any]:
    asked.backstop(store, now=time.time(), session=SESSION)
    for role, text, run in EXCHANGE:
        turn(store, role, text, run)
    asked.backstop(store, now=time.time(), session=SESSION)
    [item] = asked.items(store)
    return item


class Scripted:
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


def mull(store: Any, reply: str, now: float, wants: Any = ()) -> Scripted:
    gateway = Scripted(reply)
    engine = RunEngine(store=store, gateway=gateway, broadcast=lambda s, f: None,
                       clock=ManualClock(1000.0), merge_window_s=0.0)
    mind = MindLoop(store=store, gateway=None, engine=engine,
                    config=MindConfig(enabled=True, inner_life=True), clock=lambda: now)
    asyncio.run(il.InnerLife(mind).mull("act", wants=list(wants)))
    return gateway


class Judge:
    """The Tier B double: records the request, answers a subject."""

    def __init__(self, subject: str) -> None:
        self.subject = subject
        self.requests: list[Any] = []

    async def complete_json(self, req):
        self.requests.append(req)
        return {"subject": self.subject}


# ======================================================================
# (1) an open ask causes its own work
# ======================================================================


def test_an_open_ask_with_nobody_present_and_no_other_trigger_gets_a_pass(store):
    now = time.time()
    _, item = asked.ask(store, what="I was wondering if you might think about it.",
                        turn=55029, now=now - 3600.0, by=asked.BY_BACKSTOP)
    key = asked.key_of(item)
    want = f"{asked.WANT_PREFIX}{item['id']}"
    held = dict(il.held_wants(store, now))
    #: Nothing else is held on this store: the ask's own want is the drive.
    assert set(held) == {want}, held
    assert held[want] > MULL_FLOOR, held
    gateway = mull(store, "REFLECT Something short, a small thing's name.\n"
                          "THOUGHT Pip, maybe.", now, wants=[want])
    sent = " ".join(str(m.get("content")) for m in gateway.requests[0].messages)
    assert key in sent
    got = asked.by_key(store, key)
    assert got["passes"] == 1
    assert dict(il.held_wants(store, now)).get(want, 0.0) < 1.0, "a pass eases it"


def test_a_pass_that_spoke_instead_is_no_pass_on_the_ask(store):
    """The live shape of 12-06 21:16:32Z, run rdc5d6d6591d4."""
    now = time.time()
    _, item = asked.ask(store, what="I was wondering if you might think about it.",
                        turn=55029, now=now - 3600.0, by=asked.BY_BACKSTOP)
    want = f"{asked.WANT_PREFIX}{item['id']}"
    gateway = mull(store, SLIP, now, wants=[want])
    sent = " ".join(str(m.get("content")) for m in gateway.requests[0].messages)
    assert "Never say you will look something up" in sent
    assert "Write a REFLECT line on where your thinking stands" in sent
    got = asked.by_key(store, asked.key_of(item))
    assert got["passes"] == 0 and got["slips"] == 1
    #: BRIEF 859c (b): a slip spends the ask's want all the same (it was
    #: "not reset" here until 859c); its opening goes to the next pass.
    assert dict(il.held_wants(store, now)).get(want, 0.0) < 1.0, "a slip spends it"
    assert got["slip_opening"] == SLIP


# ======================================================================
# (2) it reads as its subject
# ======================================================================


def test_the_vague_turn_yields_a_subject_naming_the_name(store):
    item = the_name_ask(store)
    assert item["what"].startswith("I actually don't have one picked out")
    judge = Judge(NAME)
    got = asyncio.run(brain_residents.derive_asked_subjects(store, judge, time.time()))
    assert got == [{"id": item["id"], "subject": NAME}]
    [req] = judge.requests
    text = req.messages[-1]["content"]
    assert "you might need a new name" in text and "thousands of Reachy robots" in text
    assert req.priority == 1 and req.tier == "b"
    kept = asked.by_key(store, asked.key_of(item))
    assert kept["subject"] == NAME and kept["what"] == item["what"], "his words stay"
    assert NAME in asked.state_line(kept)
    assert asked.on_line(store, asked.key_of(item), kind="RESOLVE", source="Pip.",
                         now=time.time())
    assert NAME in residents.note_for_key(store, asked.key_of(item))
    from brain.console import domain_views

    [row] = domain_views.mind_domain(store, "asked", now=time.time())["items"]
    assert NAME in row["text"] and row["subject"] == NAME
    #: Asked once: an ask with a subject is not asked again.
    assert asyncio.run(brain_residents.derive_asked_subjects(store, judge, time.time())) == []


def test_the_catch_up_rederives_a_subject_dry_run_first(store, tmp_path):
    import importlib.util
    from pathlib import Path

    path = Path(__file__).resolve().parents[2] / "tools/catch_up_859_asks.py"
    spec = importlib.util.spec_from_file_location("catch_up_859b", path)
    tool = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tool)
    item = the_name_ask(store)
    asked.set_subject(store, item["id"], "think about it", now=time.time())
    db = str(tmp_path / "hexapod-859b.db")
    judge = Judge(NAME)
    dry = asyncio.run(tool.subjects(db=db, env_file="", ids=[item["id"]], apply=False,
                                    gateway=judge, call=lambda make: make()))
    assert dry["subjects"] == [{"id": item["id"], "subject": NAME}]
    assert asked.items(store)[0]["subject"] == "think about it", "a dry run writes nothing"
    asyncio.run(tool.subjects(db=db, env_file="", ids=[item["id"]], apply=True,
                              gateway=judge, call=lambda make: make()))
    assert asked.items(store)[0]["subject"] == NAME


# ======================================================================
# (3) his word drops it
# ======================================================================


def test_never_mind_the_name_thing_with_no_tool_call_drops_that_ask(store):
    item = the_name_ask(store)
    asked.set_subject(store, item["id"], NAME, now=time.time())
    asked.ask(store, what="think about where we should go for the trip", now=time.time(),
              session=SESSION, subject="where to go on the trip")
    turn(store, "user", "Never mind the name thing.", "r5")
    turn(store, "assistant", "Okay.", "r5")
    asked.backstop(store, now=time.time(), session=SESSION)
    states = {i["id"]: i["state"] for i in asked.items(store)}
    assert states[item["id"]] == asked.DROPPED
    assert sorted(states.values()) == [asked.DROPPED, asked.OPEN]
    assert asked.by_key(store, asked.key_of(item))["what"] == item["what"], "nothing deleted"


def test_never_mind_with_two_open_asks_and_no_subject_drops_neither(store):
    the_name_ask(store)
    asked.ask(store, what="think about where we should go for the trip", now=time.time(),
              session=SESSION)
    turn(store, "user", "Never mind.", "r5")
    turn(store, "assistant", "Okay.", "r5")
    asked.backstop(store, now=time.time(), session=SESSION)
    assert {i["state"] for i in asked.items(store)} == {asked.OPEN}


def test_never_mind_it_cannot_place_puts_the_question_in_his_next_request(store):
    """"If it cannot tell which item he means, nothing is dropped and the
    reply asks": his next request carries the open asks by subject and the
    question which he meant, just above his words; his turn after that has
    had it, and it is gone."""
    from brain.context.assembly import ASK_WHICH_SLOT, ContextAssembler, LiveBlockSource
    from brain.context.history import HistorySource

    from tests.rules.test_404_what_is_on_its_mind_reaches_the_prompt import PROMPTS

    item = the_name_ask(store)
    asked.set_subject(store, item["id"], NAME, now=time.time())
    asked.ask(store, what="think about where we should go for the trip", now=time.time(),
              session=SESSION, subject="where to go on the trip")
    turn(store, "user", "Never mind.", "r5")
    turn(store, "assistant", "Okay.", "r5")
    asked.backstop(store, now=time.time(), session=SESSION)
    assert {i["state"] for i in asked.items(store)} == {asked.OPEN}, "nothing dropped"
    built = ContextAssembler(PROMPTS, count_tokens=lambda t: len(t.split()),
                             live=LiveBlockSource(store), history=HistorySource(store))
    words = "I meant the name thing."
    ahead = built.take_ahead(SESSION, user_text=words)
    ctx = built.build(words, session_id=SESSION, ahead=ahead)
    names = [b.name for b in ctx.slots]
    assert ASK_WHICH_SLOT in names and names.index(ASK_WHICH_SLOT) < names.index("user")
    (text,) = [b.text for b in ctx.slots if b.name == ASK_WHICH_SLOT]
    assert NAME in text and "where to go on the trip" in text and "Ask him which" in text
    turn(store, "user", words, "r6")
    turn(store, "assistant", "Got it.", "r6")
    asked.backstop(store, now=time.time(), session=SESSION)
    again = built.build("ok", session_id=SESSION, ahead=built.take_ahead(SESSION))
    assert ASK_WHICH_SLOT not in [b.name for b in again.slots]
