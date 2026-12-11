"""Brief 540: what he answers when the robot asks is kept as what he told it.

Step 0's design read: an answered question wrote his words onto the curiosity
row only (`curiosity.resolve`), and `recall_memory` never reads a
`curiosity.` row, so unless the model also called `remember_fact` the answer
was kept nowhere it could be found again. And `remember_fact` offers
provenance `inferred`, which `people.PROVENANCE_SALIENCE` lacked, so
`people.add_fact` filed it as `observed`.

Every instant is derived from the row the test seeded (`turns.ts` is stamped
by the store and read back); no date literal. The store is a temporary file,
never the live one.
"""

from __future__ import annotations

import dataclasses
import time

import pytest
from brain.mind_loop import inner_life as il
from brain.mind_loop import route_effects
from brain.social import perform
from brain.store import Store
from brain.tools import ToolContext
from brain.tools import memory as memory_tool
from brain.tools.config import ToolsConfig
from mind.common import epoch

from mind import agenda, cooling, people

SESSION = "reachy"
QUESTION = "What is he recording into it, and does he want anyone to know?"
ANSWER = "The microphone's there for work meetings."
WHO_QUESTION = "Who's Allison?"
WHO_ANSWER = "She's my partner."
#: BRIEF 879 (b): a turn-sourced RESOLVE carries the statement quoting his answer.
STATED = " | what he is recording: the microphone's there for work meetings"
WHO_STATED = " | Allison: she's my partner"


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as handle:
        yield handle


def _question(store, *, at: float, question: str = QUESTION, topic: str | None = None) -> str:
    key = route_effects.note_curiosity(store, question, now=at, why="inner_life idea",
                                       topic=topic, rests_on="guess")
    assert key is not None
    return key


def _turn(store, text: str, source: str, *, asked: str = QUESTION) -> dict:
    #: BRIEF 715 (6): his answer follows a spoken line of the robot's that
    #: put the question to him; only then is it a fact he told it.
    store.append("turns", {"session_id": SESSION, "role": "assistant", "text": asked,
                           "speech_outcome": "spoken"}, writer="test")
    turn_id = store.append("turns", {"session_id": SESSION, "role": "user",
                                     "source": source, "text": text}, writer="test")
    return store.query("turns", where={"id": turn_id}, limit=1)[0]


def _raise(store, key: str, *, at: float) -> None:
    item = agenda.Item(subject=key, origin="topic", best_moment=agenda.MOMENT_ANY,
                       why="topic", store_key=key, topic_key=cooling.topic_key(QUESTION))
    state = agenda.load(store, now=at)
    agenda.add(state, item, now=at)
    assert agenda.save(store, state)
    assert perform._mark_raised(store, {"agenda_id": item.ident(), "origin": "topic"},
                                at=at, session_id=SESSION)


def _facts(store) -> dict[str, dict]:
    return {r["key"]: r["json"] for r in store.query("state", {"key": {"like": "fact.%"}})}


def _ctx(store):
    return ToolContext(store=store, session_id=SESSION, run_id="r540")


def _tools():
    return {t.name: t for t in memory_tool.build(dataclasses.replace(ToolsConfig.from_env({})))}


async def _recall(store, query: str, **args) -> str:
    got = await _tools()["recall_memory"].executor(
        {"query": query, "kind": "fact", **args}, _ctx(store))
    assert got["ok"] is True, got
    return "\n".join(got.get("memories") or [])


def _apply(store, line: str, *, now: float):
    _r, effects, _p, _t = il.deliver.parse_output(line, effect_re=il.deliver.INNER_LIFE_RE)
    return il.apply_effects(store, effects, now=now)


@pytest.mark.asyncio
async def test_HIS_ANSWER_TO_A_RAISED_QUESTION_IS_RECALLED_AS_A_FACT_HE_TOLD_IT(store):
    raised = time.time() - 20.0
    key = _question(store, at=raised - 600.0)
    _raise(store, key, at=raised)
    turn = _turn(store, ANSWER, "voice")

    agenda.collect(store, now=raised + cooling.WINDOW_S + 1.0)

    assert store.get("state", key)["json"]["status"] == "resolved"
    facts = _facts(store)
    assert len(facts) == 1, facts
    (fact,) = facts.values()
    assert fact["provenance"] == "stated"
    assert fact["told_in"] == f"turn:{turn['id']}"
    assert fact["curiosity"] == key and fact["question"] == QUESTION
    assert ANSWER in fact["fact"] and fact["who"] == "ryan"
    #: recall finds it later, by what he said, with the turn cited
    line = await _recall(store, "microphone work meetings")
    assert ANSWER in line and f"turn:{turn['id']}" in line, line
    #: and the people nightly adopts it into his record as told
    record = {"name": "ryan"}
    assert people.adopt_tool_facts(store, record, date=memory_tool._today().isoformat()) == 1
    assert [f["provenance"] for f in record["facts"]] == ["stated"]


def test_A_RESOLVE_CITING_HIS_TURN_WRITES_THE_TOLD_FACT_TOO(store):
    turn = _turn(store, ANSWER, "voice")
    at = epoch(turn["ts"])
    key = _question(store, at=at - 600.0)

    counts = _apply(store, f"RESOLVE {key} | turn {turn['id']}{STATED}", now=at + 120.0)

    assert counts["RESOLVE"] == 1, counts
    (fact,) = _facts(store).values()
    assert fact["told_in"] == f"turn:{turn['id']}" and fact["provenance"] == "stated"


@pytest.mark.asyncio
async def test_A_PERSON_WITH_NO_RECORD_GETS_THE_FACT_UNDER_THEIR_KEY(store):
    turn = _turn(store, WHO_ANSWER, "voice", asked=WHO_QUESTION)
    at = epoch(turn["ts"])
    key = _question(store, at=at - 600.0, question=WHO_QUESTION, topic="Allison")
    assert "allison" not in (people.load(store).get("people") or {})

    _apply(store, f"RESOLVE {key} | turn {turn['id']}{WHO_STATED}", now=at + 120.0)

    facts = _facts(store)
    assert [k.split(".")[1] for k in facts] == ["allison"], facts
    line = await _recall(store, "allison", about="allison")
    assert WHO_ANSWER in line and WHO_QUESTION in line, line


def test_AN_OVERHEARD_LINE_WITH_NO_RAISE_RESOLVES_NOTHING_AND_WRITES_NO_FACT(store):
    """BRIEF 571: his reply filed as overheard INSIDE a raise's window answers
    it (`test_571_*`); an overheard line with no raise behind it has no window
    to be inside, and the inner life's RESOLVE citing it is still refused."""
    raised = time.time() - 20.0
    key = _question(store, at=raised - 600.0)
    heard = _turn(store, ANSWER, "overheard")

    agenda.collect(store, now=raised + cooling.WINDOW_S + 1.0)
    counts = _apply(store, f"RESOLVE {key} | turn {heard['id']}{STATED}",
                    now=epoch(heard["ts"]) + 120.0)

    assert counts["RESOLVE"] == 0, counts
    assert store.get("state", key)["json"]["status"] == "open"
    assert _facts(store) == {}


@pytest.mark.asyncio
async def test_REMEMBER_FACT_INFERRED_IS_STORED_INFERRED_AND_NEVER_RISES_TO_OBSERVED(store):
    got = await _tools()["remember_fact"].executor(
        {"who": "ryan", "fact": "Ryan works from home on Fridays.", "provenance": "inferred"},
        _ctx(store))
    assert got["ok"] is True, got
    assert _facts(store)[got["key"]]["provenance"] == "inferred"

    record = {"name": "ryan"}
    today = memory_tool._today().isoformat()
    assert people.adopt_tool_facts(store, record, date=today) == 1
    (fact,) = record["facts"]
    assert fact["provenance"] == "inferred"
    assert fact["salience"] < people.PROVENANCE_SALIENCE["observed"]


def test_NO_MISSING_NAME_RAISES_A_FACT_and_a_told_fact_keeps_told():
    record = {"name": "ryan"}
    today = memory_tool._today().isoformat()
    told = people.add_fact(record, "plays the trombone", kind="trait",
                           provenance="stated", date=today)
    unknown = people.add_fact(record, "has a hunch about rain", kind="state",
                              provenance="a-guess", date=today)
    assert told["provenance"] == "stated"
    assert unknown["salience"] < people.PROVENANCE_SALIENCE["observed"]
    assert unknown["provenance"] != "observed"
