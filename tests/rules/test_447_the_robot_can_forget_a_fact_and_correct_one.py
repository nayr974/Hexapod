"""Brief 447: the robot can forget a fact and correct one (decision 169).

"can a robot forget a fact, or edit a fact? I think we should allow for
both." A fact row is never deleted: `forget_fact` marks it `retracted`,
`remember_fact` with `replaces` marks the old one `superseded`, and every
reader of `fact.*` rows -- the tool's `_recall_facts`, its day-stamped leg,
the automatic recall block and the people nightly's `adopt_tool_facts` --
skips both and a `valid_until` in the past. Every day here is derived from a
row the test seeded; no date literal.
"""

from __future__ import annotations

import dataclasses
import datetime as _dt

import pytest
from brain.context.recall import recall
from brain.store import Store
from brain.tools import ToolContext
from brain.tools import memory as memory_tool
from brain.tools.config import ToolsConfig

from mind import people

pytestmark = pytest.mark.asyncio

SESSION = "reachy"
TEA = "Ryan drinks tea every morning."
COFFEE = "Ryan drinks coffee, not tea."
#: Long enough for the automatic block's 24-character floor, and holding the
#: fact's own words: an exact-word query.
BLOCK_QUERY = "does Ryan drinks tea every morning"


@pytest.fixture
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as opened:
        yield opened


def _tools():
    cfg = dataclasses.replace(ToolsConfig.from_env({}))
    return {tool.name: tool for tool in memory_tool.build(cfg)}


def _ctx(store, run_id="r447", session=SESSION):
    return ToolContext(store=store, session_id=session, run_id=run_id)


def _words(store, key):
    row = store.get("state", key) if key else None
    #: Its first three words: enough to name it (half its subject words),
    #: and not the words the recall block is asked about afterwards.
    words = (row or {}).get("json", {}).get("fact", "") if row else ""
    return " ".join(str(words).split()[:3])


async def _call(store, name, run_id="r447", **args):
    #: BRIEF 677: a withdrawal runs on his asking turn, so the run has one
    #: that names what is withdrawn (`memory.withdrawal_refused`).
    if name == "forget_fact":
        words = _words(store, args.get("key")) or " ".join(
            str(args.get("fact") or "").split()[:3])
        store.append("turns", {"session_id": SESSION, "role": "user", "source": "voice",
                               "run_id": run_id, "text": f"forget that {words}"},
                     writer="test")
    elif name == "remember_fact" and args.get("replaces"):
        new = " ".join(str(args.get("fact")).split()[:3])
        store.append("turns", {"session_id": SESSION, "role": "user", "source": "voice",
                               "run_id": run_id, "text": f"{new}, not "
                               f"{_words(store, args['replaces'])}"}, writer="test")
    return await _tools()[name].executor(args, _ctx(store, run_id))


async def _remember(store, fact=TEA, run_id="r447", **args):
    got = await _call(store, "remember_fact", run_id, who="ryan", fact=fact, **args)
    assert got["ok"] is True, got
    return got


async def _recall(store, query):
    return await _call(store, "recall_memory", query=query, kind="fact")


def _ledger(store, event):
    return [r["json"] for r in store.query("ledger", {"source": "memory"}, order="id")
            if r["json"].get("event") == event]


def _row_day(store, key):
    """The robot day of the seeded row, from its own stamp."""
    return _dt.date.fromisoformat(store.get("state", key)["json"]["last_seen"][:10])


async def test_a_RETRACTED_fact_is_not_returned_by_the_tool_nor_the_block_on_exact_words(store):
    key = (await _remember(store))["key"]
    before = await _recall(store, TEA)
    assert before["found"] == 1, before
    assert "every morning" in recall(store, BLOCK_QUERY, embed=None, session_id=SESSION).block

    got = await _call(store, "forget_fact", "r447-forget", key=key, why="he said forget that")
    assert got == {"ok": True, "forgotten": [key], "said": memory_tool.withdrawn_said(
        [(key, store.get("state", key)["json"])], "Forgotten"),
                   "note": "forgotten; it will not be recalled again."}, got

    after = await _recall(store, TEA)
    assert after["found"] == 0, after
    block = recall(store, BLOCK_QUERY, embed=None, session_id=SESSION)
    assert "every morning" not in block.block and key not in block.block, block.block
    row = store.get("state", key)["json"]
    assert row["fact"] == TEA, "kept, never deleted"
    assert row["status"] == "retracted" and row["why"] == "he said forget that"
    assert row["retracted_run_id"] == "r447-forget" and row["retracted_at"]


async def test_REPLACES_writes_the_new_row_marks_the_old_and_recall_returns_only_the_new(store):
    old = (await _remember(store))["key"]
    got = await _remember(store, COFFEE, run_id="r447-fix", kind="pref", replaces=old)
    new = got["key"]
    assert got["superseded"] == [old], got

    row = store.get("state", old)["json"]
    assert row["fact"] == TEA, "kept, never deleted"
    assert (row["status"], row["superseded_by"], row["superseded_run_id"]) == (
        "superseded", new, "r447-fix")
    assert store.get("state", new)["json"]["fact"] == COFFEE
    lines = (await _recall(store, "Ryan drinks tea coffee"))["memories"]
    assert len(lines) == 1 and lines[0].endswith(COFFEE), lines
    block = recall(store, BLOCK_QUERY, embed=None, session_id=SESSION).block
    assert "every morning" not in block, block


async def test_the_same_words_under_a_NEW_KIND_supersede_the_old_kind(store):
    old = (await _remember(store, kind="state"))["key"]
    new = (await _remember(store, kind="pref"))["key"]
    assert new != old
    assert store.get("state", old)["json"]["status"] == "superseded"
    lines = (await _recall(store, TEA))["memories"]
    assert len(lines) == 1 and f"[{new}]" in lines[0], lines


async def test_a_VALID_UNTIL_in_the_past_is_skipped_by_the_tools_reader(store):
    key = (await _remember(store))["key"]
    day = _row_day(store, key)
    await _remember(store, valid_until=(day - _dt.timedelta(days=2)).isoformat())
    assert (await _recall(store, TEA))["found"] == 0
    assert "every morning" not in recall(
        store, BLOCK_QUERY, embed=None, session_id=SESSION).block

    await _remember(store, valid_until=(day + _dt.timedelta(days=2)).isoformat())
    assert (await _recall(store, TEA))["found"] == 1, "a future end is still true"
    assert len(_ledger(store, "fact.superseded")) == 2, "each new end is a correction"


@pytest.mark.parametrize("key", [
    "curiosity.why-the-hall-light-flickers",
    "fact.ryan.opinion.likes-tea",
    "fact.Ryan.pref.likes tea",
    "fact.ryan.pref.no-such-fact",
])
async def test_a_BAD_KEY_is_refused_as_a_tool_error_and_nothing_is_written(store, key):
    await _remember(store)
    rows = len(store.query("ledger", {}))
    forgot = await _call(store, "forget_fact", key=key)
    assert forgot["ok"] is False and key in forgot["error"], forgot
    fixed = await _call(store, "remember_fact", who="ryan", fact=COFFEE, replaces=key)
    assert fixed["ok"] is False and key in fixed["error"], fixed
    assert len(store.query("ledger", {})) == rows
    assert (await _recall(store, TEA))["found"] == 1


async def test_forget_refuses_a_NON_STRING_key_both_forms_and_neither(store):
    for args in ({"key": 7}, {"key": "fact.ryan.pref.x", "who": "ryan"}, {"who": "ryan"}, {}):
        got = await _call(store, "forget_fact", **args)
        assert got["ok"] is False and got["error"], (args, got)


async def test_forgetting_twice_is_refused_the_second_time(store):
    key = (await _remember(store))["key"]
    assert (await _call(store, "forget_fact", key=key))["ok"] is True
    again = await _call(store, "forget_fact", key=key)
    assert again["ok"] is False and "already retracted" in again["error"], again
    assert len(_ledger(store, "fact.retracted")) == 1


async def test_a_FOREIGN_SESSION_is_refused_as_the_other_writers_are(store):
    key = (await _remember(store))["key"]
    cfg = dataclasses.replace(ToolsConfig.from_env({}), memory_sessions=(SESSION,))
    tool = {t.name: t for t in memory_tool.build(cfg)}["forget_fact"]
    got = await tool.executor({"key": key}, _ctx(store, session="bench-447"))
    assert got == {"ok": False, "status": "refused", "error": memory_tool.NOT_MY_SESSION}
    assert "status" not in store.get("state", key)["json"]


async def test_forget_BY_WHO_AND_WORDS_and_a_tie_is_refused_with_the_keys(store):
    tea = (await _remember(store))["key"]
    green = (await _remember(store, "Ryan drinks green tea at night."))["key"]
    tie = await _call(store, "forget_fact", who="ryan", fact="drinks tea")
    assert tie["ok"] is False and tea in tie["error"] and green in tie["error"], tie
    got = await _call(store, "forget_fact", who="ryan", fact="tea every morning")
    assert got["forgotten"] == [tea], got
    assert store.get("state", green)["json"].get("status") is None


async def test_the_LEDGER_ROWS_carry_the_turn_id(store):
    old = (await _remember(store))["key"]
    new = (await _remember(store, COFFEE, run_id="r447-fix", replaces=old))["key"]
    await _call(store, "forget_fact", "r447-forget", key=new, why="not true any more")
    (sup,) = _ledger(store, "fact.superseded")
    assert (sup["key"], sup["superseded_by"], sup["run_id"], sup["session_id"]) == (
        old, new, "r447-fix", SESSION)
    (ret,) = _ledger(store, "fact.retracted")
    assert (ret["key"], ret["why"], ret["run_id"]) == (new, "not true any more", "r447-forget")
    (made,) = [e for e in _ledger(store, "remember_fact") if e["key"] == new]
    assert made["replaces"] == old


async def test_the_RENDERED_FACT_LINE_carries_its_key(store):
    key = (await _remember(store))["key"]
    (line,) = (await _recall(store, TEA))["memories"]
    assert f" · [{key}] · {TEA}" in line, line
    since = _row_day(store, key) - _dt.timedelta(days=1)
    day = await _call(store, "recall_memory", kind="day", since=since.isoformat(),
                      until=(since + _dt.timedelta(days=2)).isoformat())
    assert any(f"[{key}]" in m for m in day["memories"]), day
    block = recall(store, BLOCK_QUERY, embed=None, session_id=SESSION).block
    assert f"[{key}] · {TEA}" in block, block


async def test_the_PEOPLE_NIGHTLY_skips_a_withdrawn_row_and_archives_its_copy(store):
    key = (await _remember(store))["key"]
    day = _row_day(store, key).isoformat()
    record = people.new_record("ryan", date=day)
    assert people.adopt_tool_facts(store, record, date=day) == 1
    state = people.load(store)
    state["people"] = {"ryan": record}
    people.save(store, state)

    await _call(store, "forget_fact", key=key)
    live = people.load(store)["people"]["ryan"]
    assert live["facts"] == [], "the copy left the record at once"
    archived = people.load_archive(store)["archive"]["ryan"]
    assert [(a["text"], a["archived_as"]) for a in archived] == [(TEA, "retracted")]
    assert people.archive_slice(people.load_archive(store), "ryan", ["tea"]) == []

    again = people.new_record("ryan", date=day)
    again["facts"] = [dict(archived[0], archived_as=None)]
    assert people.adopt_tool_facts(store, again, date=day) == 0
    assert [a["archived_as"] for a in people.decay_facts(again, date=day)] == ["retracted"]
    assert again["facts"] == []
