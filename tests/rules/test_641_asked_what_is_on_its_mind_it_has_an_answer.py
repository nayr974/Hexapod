"""Brief 641: asked what is on its mind, it has an answer.

Decision 241, Ryan: "When I ask the robot what it's thinking, what's on its
mind, or if it has something to talk about it nearly always does not." The
sealed `## On my mind` said "background, not something to say" with no
exception for his asking (502), and what the research FOUND reached no reply.

1. His asking is an invitation: the sealed instruction gains one clause, and a
   turn the lexical matcher reads as asking gets a TAIL section of its own,
   `## He asked what is on my mind` (the agenda's one item, held included; two
   findings; the last thoughts), so the sealed prefix does not move; an empty
   mind is said honestly.
2. It is the same queue: the reply on that item is the agenda raising it,
   origin `invited`.
3. One read-only lookup tool for going deeper, its argument validated.

Every instant is derived from a row this file seeds or the store stamps; no
date literal, no sleep, no model. A store double is not needed: a temp-file
`Store`, whose `append` is the production one (`*, writer: str`).
"""

from __future__ import annotations

import json
import pathlib
import time

import pytest
from brain.context.assembly import ContextAssembler, LiveBlockSource
from brain.context.history import HistorySource
from brain.gateway import TextDelta
from brain.store import Store
from brain.tools import ToolContext, ToolRegistry, ToolsConfig, build_core_families
from brain.turn import ManualClock, RunEngine
from brain.turn.turns import Turn

from mind import agenda, curiosity
from tests.rules.live_state import no_live_state_dir  # noqa: F401

REPO = pathlib.Path(__file__).resolve().parents[2]
PROMPTS = REPO / "prompts"
SESSION = "reachy"

#: The brief's words for the section and the honest line.
HEADER = "## He asked what is on my mind"
EMPTY_WORDS = "Nothing is on my mind just now"
THOUGHT_MARK = "my own thought, not his words"

KETTLE_Q = "Why does the kettle click twice before it boils?"
KETTLE_FOUND = "A bimetal strip flexes as it heats and snaps the switch twice."
LAMP_SUBJECT = "the brass lamp he moved to the reading corner"
MAGNET_SUBJECT = "the magnetic levitation kit he ordered last week"


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "bench-641.db") as handle:
        yield handle


def stub_tokens(text: str) -> int:
    return int(round(len(text.split()) / 0.75))


def assembler(store) -> ContextAssembler:
    asm = ContextAssembler(PROMPTS, count_tokens=stub_tokens,
                           live=LiveBlockSource(store, count_tokens=stub_tokens),
                           history=HistorySource(store))
    asm.align(stub_tokens)
    return asm


def a_turn_stamp(store) -> float:
    """The instant the store stamps a row now: every test's `now`."""
    from brain.context.blocks import as_epoch

    rid = store.append("turns", {"session_id": "bench-641-clock", "role": "user",
                                 "text": "tick", "source": "voice"}, writer="test.641")
    row = store.query("turns", where={"id": rid}, limit=1)[0]
    return float(as_epoch(row["ts"]))


def the_kettle_on_the_agenda(store, *, now: float) -> str:
    """A curiosity of his kettle (the decider's top item, want 9) and a lower
    deliberation (want 4) on the agenda, and a finding on the kettle."""
    from brain.context import findings

    key = curiosity.add(store, KETTLE_Q, now=now - 900)["key"]
    agenda.offer(store, agenda.Item(subject=KETTLE_Q, origin="curiosity", store_key=key),
                 now=now - 800)
    agenda.offer(store, agenda.Item(subject=MAGNET_SUBJECT, origin="deliberation"),
                 now=now - 700)
    findings.record_curiosity_finding(store, key, question=KETTLE_Q, text=KETTLE_FOUND,
                                      source="https://example.org/kettle", at=now - 600,
                                      writer="test.641")
    return key


def tail_of(ctx) -> str:
    return ctx.messages[-1]["content"]


def everything(ctx) -> str:
    return "\n".join(str(m.get("content") or "") for m in ctx.messages)


def kettle_ident(store) -> str:
    rows = agenda.load(store).get("items") or []
    return next(str(r["id"]) for r in rows if r.get("origin") == "curiosity")


# =========================================================================
# 1. the invitation
# =========================================================================


def test_whats_on_your_mind_yields_the_section_with_the_top_item_and_a_finding(store):
    now = a_turn_stamp(store)
    the_kettle_on_the_agenda(store, now=now)
    asm = assembler(store)

    asked = asm.build("What's on your mind?", now=now, speaker="Ryan", session_id=SESSION)
    tail = tail_of(asked)
    assert HEADER in tail, tail
    section = tail[tail.index(HEADER):]
    assert KETTLE_Q in section, "the decider's top item (want 9) is the one"
    assert MAGNET_SUBJECT not in section, "ONE item, not a list"
    assert KETTLE_FOUND in section, "a finding: what it looked into and found"

    ordinary = asm.build("What should I cook for dinner tonight?", now=now,
                         speaker="Ryan", session_id=SESSION)
    assert HEADER not in everything(ordinary), "an ordinary turn has no section"
    assert KETTLE_FOUND not in everything(ordinary)


def test_his_phrasings_are_invitations_and_his_other_turns_are_not():
    from brain.context.invited import invitation

    for said in ("What's up, robot?", "What's up? Okay.", "What's on your mind today, robot?",
                 "anything else on your mind?", "On your mind robot.",
                 "Oh, what's been on your mind, robot?", "What have you been thinking about?",
                 "what you thinking about robot", "Just wondering what you've been thinking about.",
                 "What have you been up to, little buddy?", "Um just curious what you're up to.",
                 "Do you have anything to talk about?", "Anything you want to talk about, robot?",
                 "Is there anything you're curious about?", "What do you want, robot?",
                 "Arm on the Okay. What do you want?",
                 "You looked at me like you had something to say."):
        assert invitation(said), said
    for said in ("She wants to know what's up.", "Well, it's been on your mind, Reachy.",
                 "what do you want to do about it", "What should I cook for dinner tonight?",
                 "Thinking of all this, I went to sleep.", "I was thinking.",
                 "No, I'm just curious what got stuck."):
        assert not invitation(said), said


def test_the_sealed_instruction_says_his_asking_is_his_turn_bearing_on_these():
    from brain.context.blocks import ON_MY_MIND_INSTRUCTION

    text = ON_MY_MIND_INSTRUCTION
    assert text.startswith("This is background, not something to say"), "502 stands"
    assert ("When he asks me directly what I am thinking, what is on my mind, what I "
            "have been up to or whether I have anything to talk about, that IS his turn "
            "bearing on these, and I answer from them.") in text


def test_a_held_item_appears_on_an_invitation_and_not_otherwise(store):
    """Held by the decider (raised ten minutes ago, its pressure over its want),
    it is not offered at an opening, and asked, it is the one."""
    now = a_turn_stamp(store)
    agenda.offer(store, agenda.Item(subject=LAMP_SUBJECT, origin="deliberation"),
                 now=now - 3600)
    state = agenda.load(store)
    ident = str(state["items"][0]["id"])
    agenda.mark_raised(state, ident, now=now - 600)
    agenda.save(store, state)
    assert not agenda.due(agenda.load(store), now=now, moment=agenda.MOMENT_ANY), \
        "the decider holds it"
    asm = assembler(store)

    asked = asm.build("What's up, robot?", now=now, speaker="Ryan", session_id=SESSION)
    assert HEADER in tail_of(asked) and LAMP_SUBJECT in tail_of(asked), tail_of(asked)
    ordinary = asm.build("Lovely weather this afternoon.", now=now, speaker="Ryan",
                         session_id=SESSION)
    assert LAMP_SUBJECT not in everything(ordinary)


def test_an_item_502_held_out_of_the_seal_is_given_to_an_invitation_only(store):
    """502's hold: the robot spoke on the sleeves, so they left the seal; asked
    what is on its mind, the held item is the one (held items INCLUDED)."""
    from tests.rules.test_502_on_my_mind_does_not_steer_a_reply import (
        SLEEVE_DUST,
        SLEEVE_Q,
        sealed_brain,
        the_robot_raised_the_sleeves,
        the_sleeve_mind,
    )

    now = time.time()
    the_sleeve_mind(store, now=now)
    the_robot_raised_the_sleeves(store)
    brain = sealed_brain(store)
    assert brain.assembler.on_my_mind_held, "502 holds the sleeves"
    brain.assembler.live = LiveBlockSource(store)

    asked = brain.assembler.build("Anything on your mind, robot?", session_id=SESSION)
    section = tail_of(asked)[tail_of(asked).index(HEADER):]
    assert SLEEVE_DUST in section or SLEEVE_Q in section, section
    ordinary = brain.assembler.build("What should I cook for dinner tonight?",
                                     session_id=SESSION)
    assert SLEEVE_DUST not in everything(ordinary) and SLEEVE_Q not in everything(ordinary)


def test_the_sealed_prefix_is_byte_identical_between_an_invited_and_an_ordinary_turn(store):
    now = a_turn_stamp(store)
    the_kettle_on_the_agenda(store, now=now)
    asm = assembler(store)
    asked = asm.build("What have you been thinking about?", now=now, speaker="Ryan",
                      session_id=SESSION)
    ordinary = asm.build("What should I cook for dinner tonight?", now=now,
                         speaker="Ryan", session_id=SESSION)
    assert HEADER in tail_of(asked), "the invited turn carries its section"
    assert asked.messages[0]["content"].encode() == ordinary.messages[0]["content"].encode()
    assert HEADER not in asked.messages[0]["content"]
    assert asked.prefix_tokens == ordinary.prefix_tokens


def test_an_empty_mind_yields_the_honest_line(store):
    now = a_turn_stamp(store)
    asm = assembler(store)
    asked = asm.build("Do you have anything to talk about?", now=now, speaker="Ryan",
                      session_id=SESSION)
    section = tail_of(asked)[tail_of(asked).index(HEADER):]
    assert EMPTY_WORDS in section, section
    assert asked.invited is not None and not asked.invited.get("id"), "nothing to raise"


def test_an_inferred_fact_carries_its_mark(store):
    """Decision 214: a fact it worked out itself is said as its own thought."""
    from mind import people

    now = a_turn_stamp(store)
    key = "fact.ryan.state.he-is-training-for-a-marathon"
    store.set("state", key, {"json": {"who": "ryan", "kind": "state",
                                      "fact": "He is training for a spring marathon",
                                      people.STANDING_FIELD: people.THOUGHT_STANDING}},
              writer="test.641")
    agenda.offer(store, agenda.Item(subject="his marathon training", origin="deliberation",
                                    store_key=key), now=now - 60)
    asm = assembler(store)
    tail = tail_of(asm.build("What's on your mind?", now=now, speaker="Ryan",
                             session_id=SESSION))
    line = next(ln for ln in tail.splitlines() if "spring marathon" in ln)
    assert THOUGHT_MARK in line, line


# =========================================================================
# 2. the same queue
# =========================================================================


class ScriptedGateway:
    def __init__(self, *replies) -> None:
        self.replies = list(replies)
        self.requests: list = []

    def stream_turn(self, req):
        self.requests.append(req)
        return self._run(self.replies.pop(0) if self.replies else "Not much.")

    async def _run(self, reply):
        yield TextDelta(text=reply)

    async def aclose(self) -> None:
        pass


@pytest.mark.asyncio
async def test_after_the_reply_the_item_is_raised_with_origin_invited_and_not_offered_again(
        store):
    from brain.context import blocks, prelude
    from mind.candidates import ref_for

    from mind import cooling

    now = a_turn_stamp(store)
    key = the_kettle_on_the_agenda(store, now=now)
    ident = kettle_ident(store)
    asm = assembler(store)
    gw = ScriptedGateway("I keep wondering why the kettle clicks twice before it boils.")
    engine = RunEngine(store=store, gateway=gw, assembler=asm, broadcast=lambda s, f: None,
                       clock=ManualClock(1000.0), merge_window_s=0.0)
    await engine.submit(Turn(text="What's on your mind, robot?", session_id=SESSION,
                             speaker="Ryan", via="voice"))
    await engine.settle()
    assert HEADER in gw.requests[0].messages[-1]["content"]

    raised = [r["json"] for r in store.query("ledger", where={"source": agenda.LEDGER_SOURCE},
                                             order="id")
              if isinstance(r["json"], dict) and r["json"].get("event") == agenda.EVENT_RAISED]
    assert [(r.get("agenda_ref"), r.get("origin")) for r in raised] == \
        [(ref_for(ident), agenda.INVITED_ORIGIN)], raised
    state = agenda.load(store)
    assert agenda.raised_at(state, ident) is not None
    later = agenda.raised_at(state, ident) + 60
    #: The decider does not bring it to him again unprompted ...
    offered = [r["id"] for r in agenda.due(state, now=later, moment=agenda.MOMENT_ANY)]
    assert ident not in offered, offered
    #: ... 310's cooling watches his response to it as to any raise ...
    assert any(c.get("ident") == ident for c in state.get(cooling.PENDING_KEY) or ()), \
        state.get(cooling.PENDING_KEY)
    #: ... the next invitation offers the next item ...
    pick = agenda.invited_pick(state, now=later)
    assert pick is not None and pick["id"] != ident
    #: ... and 502's held reading sees it as spoken.
    rows = prelude.on_my_mind_rows(store, now=later)
    assert key in {k for k, _ in blocks.on_my_mind_held(rows, later)}


@pytest.mark.asyncio
async def test_a_reply_not_on_the_item_raises_nothing(store):
    now = a_turn_stamp(store)
    the_kettle_on_the_agenda(store, now=now)
    asm = assembler(store)
    gw = ScriptedGateway("Not much, honestly. How was your day?")
    engine = RunEngine(store=store, gateway=gw, assembler=asm, broadcast=lambda s, f: None,
                       clock=ManualClock(1000.0), merge_window_s=0.0)
    await engine.submit(Turn(text="What's up, robot?", session_id=SESSION, speaker="Ryan",
                             via="voice"))
    await engine.settle()
    assert KETTLE_Q in gw.requests[0].messages[-1]["content"], "the section carried it"
    events = [r["json"].get("event") for r in store.query(
        "ledger", where={"source": agenda.LEDGER_SOURCE}, order="id")
        if isinstance(r["json"], dict)]
    assert agenda.EVENT_RAISED not in events


# =========================================================================
# 3. the lookup
# =========================================================================


def registry() -> ToolRegistry:
    reg = ToolRegistry()
    for family, tools in build_core_families(ToolsConfig()).items():
        reg.register_family(family, tools)
    return reg


@pytest.mark.asyncio
async def test_the_tool_returns_findings_for_a_topic_and_refuses_a_bad_argument(store):
    from brain.context import findings
    from brain.tools import reserved_names

    now = a_turn_stamp(store)
    the_kettle_on_the_agenda(store, now=now)
    other = curiosity.add(store, "Which album was playing when the lights flickered?",
                          now=now - 500)["key"]
    findings.record_curiosity_finding(store, other, question="the lights flickering",
                                      text="The breaker log showed a brownout at dusk.",
                                      source="", at=now - 400, writer="test.641")
    reg = registry()
    name = "on_my_mind"
    assert name in reg and reg.get(name).read_only
    assert reserved_names.refusal_for(name) is None
    assert sum(1 for n in reg.names() if n == name) == 1
    ctx = ToolContext(store=store, session_id=SESSION, run_id="r641")

    got = await reg.execute(name, json.dumps({"topic": "the kettle"}), ctx)
    body = got.result
    assert got.ok and body["ok"] is True, body
    assert any(KETTLE_FOUND in line for line in body["findings"]), body
    assert not any("brownout" in line for line in body["findings"]), body
    assert any("kettle" in q.lower() for q in body["questions"]), body

    everything_ = (await reg.execute(name, "{}", ctx)).result
    assert everything_["ok"] is True and len(everything_["findings"]) == 2, everything_

    for bad in ({"topic": 7}, {"topic": ""}, {"topic": "x" * 121}):
        refused = (await reg.execute(name, json.dumps(bad), ctx)).result
        assert refused["ok"] is False and "topic" in refused["error"], (bad, refused)
    unknown = await reg.execute(name, json.dumps({"colour": "blue"}), ctx)
    assert not unknown.ok or unknown.result.get("ok") is False


def test_the_tool_has_its_row_in_tools_md():
    text = (PROMPTS / "TOOLS.md").read_text(encoding="utf-8")
    row = next((ln for ln in text.splitlines() if ln.startswith("| `on_my_mind` |")), None)
    assert row is not None and "`topic` (optional)" in row, row
