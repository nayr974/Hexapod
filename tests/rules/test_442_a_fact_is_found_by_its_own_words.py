"""Brief 442: a fact is found by its own words.

The check (`docs/results/442-recall-tool-check.md`) re-ran every
`recall_memory` call of 11-04 to 11-11 read-only on gx10-1's store. Its top
cause: `_recall_facts` kept a fact when ANY query word of three letters or more
was a SUBSTRING of the row's key plus text. The key is
`fact.<who>.<kind>.<slug>`, so "ryan" matched every fact about him, "the"
matched "there" and "other", and the rows came back in store order, oldest
first, until the ten lines were full. 564 of the 633 fact lines the replay
returned shared no content word with the query.

Every fact here is a real row from those answers, quoted from
`bench/442/calls.jsonl`, written through `remember_fact`. The ordering test
reads the stamps the store gave the seeded rows; no date literal.
"""

from __future__ import annotations

import asyncio
import dataclasses

import pytest
from brain.store import Store
from brain.tools import ToolContext
from brain.tools import memory as memory_tool
from brain.tools.config import ToolsConfig

pytestmark = pytest.mark.asyncio

#: Call 1761's answer (2026-11-04 04:35Z, reachy-iv), its ten lines in order:
#: every one a fact about Ryan, none about tea or coffee.
CALL_1761_LINES = (
    "The spare key is in the blue tin on the kitchen shelf.",
    "The proof was in three long slips, and he had left them all together",
    'Wants to be a "less" — the full meaning was cut off; only "concerning" came through',
    'Ryan has a recurring phrase "The proof was in three long slips. I had left them '
    'all together." that he repeats daily and never explains.',
    "He finds the beauty of a woman's passion compelling — a recurring line for him lately.",
    "Went to sleep (said so, then said again later).",
    '"Say something to Richie" is a barge-in test phrase, not a request to talk to a '
    "person named Richie — he speaks during the reply to check he can interrupt the TTS.",
    'Repeatedly calls me "Richie"/"Ricci" when my name is Reachy.',
    'Ryan asked twice in a row who my favorite person is, then pushed back with "Why?" '
    "when I said it was him.",
    'Ryan keeps joking that Reachy is an "energy robot" — the running bit since at '
    "least Sept 16, 2026.",
)
#: The row the robot was looking for, written after them (call 1762 found it
#: second among nine strangers).
COFFEE = "Ryan drinks coffee, not tea."


@pytest.fixture
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as opened:
        yield opened


def _tools():
    cfg = dataclasses.replace(ToolsConfig.from_env({}))
    return {tool.name: tool for tool in memory_tool.build(cfg)}


async def _remember(store, fact, who="ryan"):
    got = await _tools()["remember_fact"].executor(
        {"who": who, "fact": fact}, ToolContext(store=store, session_id="reachy", run_id="r442"))
    assert got["ok"] is True, got


async def _recall(store, **args):
    return await _tools()["recall_memory"].executor(
        args, ToolContext(store=store, session_id="reachy-iv", run_id="r442"))


async def _seed(store):
    for fact in CALL_1761_LINES:
        await _remember(store, fact)
    await _remember(store, COFFEE)


async def test_CALL_1761_THE_COFFEE_FACT_COMES_FIRST_AND_THE_SPARE_KEY_NOT_AT_ALL(store):
    """The robot's own query, its own `about`, the ten facts it got and the one it wanted."""
    await _seed(store)

    got = await _recall(store, query="Ryan tea mug drinking coffee tea preference",
                        about="ryan", kind="fact")

    assert got["ok"] is True
    assert got["memories"], got
    assert got["memories"][0].endswith(COFFEE), got["memories"]
    blob = "\n".join(got["memories"])
    assert "spare key" not in blob, blob
    assert "three long slips" not in blob, blob


async def test_CALL_2187_A_BOTTLE_IS_NOT_A_SPARE_KEY(store):
    """"bottle on the desk at the 13:12 look" (2026-11-09 20:54Z) got September facts.

    No seeded fact mentions a bottle, a desk or a look, so the fact leg has
    nothing to say: "the" and "ryan" are not a subject.
    """
    await _seed(store)

    got = await _recall(store, query="bottle on the desk at the 13:12 look", kind="fact")

    assert got["ok"] is True
    assert got["found"] == 0, got["memories"]


async def test_THE_BEST_MATCH_IS_NOT_CUT_BY_THE_TEN_LINES(store):
    """Eleven older facts that share one word with the query, then the one that shares three.

    Before the fix the reader returned rows in store order and the tool kept
    the first ten, so the newest and best match was the one cut.
    """
    for fact in CALL_1761_LINES:
        await _remember(store, f"{fact} (kitchen)")
    await _remember(store, "The kitchen shelf by the window holds his tea tin.")
    await _remember(store, "He keeps the coffee grinder on the kitchen shelf next to the tea tin.")

    got = await _recall(store, query="coffee grinder kitchen shelf", kind="fact")

    assert got["memories"][0].endswith(
        "He keeps the coffee grinder on the kitchen shelf next to the tea tin."), got["memories"]
    assert got["memories"][1].endswith(
        "The kitchen shelf by the window holds his tea tin."), got["memories"]


async def test_EQUAL_MATCHES_COME_NEWEST_FIRST_BY_THE_ROWS_OWN_STAMPS(store):
    """Among facts that match equally, the newest leads; the order is read off the rows."""
    for fact in ("The kettle lives on the left burner.",
                 "The kettle whistles when it boils.",
                 "The kettle was a gift from his sister."):
        await _remember(store, fact)
        await asyncio.sleep(0.005)  # the store stamps in milliseconds; three distinct stamps
    stamps = {row["json"]["fact"]: str(row["updated_at"])
              for row in store.query("state", {"key": {"like": "fact.%"}})}

    got = await _recall(store, query="kettle", kind="fact")

    texts = [line.rsplit(" · ", 1)[-1] for line in got["memories"]]
    assert texts == sorted(stamps, key=lambda f: stamps[f], reverse=True), (texts, stamps)


async def test_A_QUERY_THAT_IS_ONLY_HIS_NAME_STILL_LISTS_HIS_FACTS(store):
    """The name is dropped from the match only when the query has other words."""
    await _seed(store)

    got = await _recall(store, query="Ryan", kind="fact")

    assert got["found"] == 10, got["memories"]


async def test_A_LONG_QUERY_IS_MATCHED_ON_ALL_ITS_WORDS_NOT_ITS_FIRST_48_CHARACTERS(store):
    """`slug()` cuts at 48 characters and appends a digest; the words past the cut were lost."""
    await _seed(store)

    got = await _recall(
        store, kind="fact",
        query="what was it that I was told about the drink he has in the morning, coffee")

    assert got["memories"] and got["memories"][0].endswith(COFFEE), got["memories"]
