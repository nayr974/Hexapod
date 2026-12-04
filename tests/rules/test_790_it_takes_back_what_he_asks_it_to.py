"""Brief 790: it takes back what he asks it to.

Live 12-04 17:51-17:52Z. The robot raised its own question "Did Ryan ever send
Allison's spreadsheet to Alex?" (`curiosity.about-allison-s-spreadsheet-did-
ryan-ever-send-a`, written by `mind.residents`, origin `page`: minted from the
"Allison's spreadsheet" page) as "Your spreadsheet's been on my mind"; he did
not know it; it said it had "filed it under Allison's name"; he said "I'd
remove that"; it said "On it." with no call (`tool_loop.calls` 0, 27 tools
offered, `forget_fact` among them); asked again, it said "I don't have a way
to delete a memory myself". The thing was NOT a fact row: `forget_fact` took
only `fact.*` keys, so the tool he needed could not reach it.

(2) `forget_fact` takes back the robot's own question too, by its key: marked
(`taken_back`, archived `retracted`), one `curiosity.taken_back` ledger row,
unfiled from every page now (`page.unfiled`, the page's history) and not
filed again by the nightly; nothing deleted. His consent is 677's rule, and
"that" may be the robot's own unprompted line he is answering. The own-line
block carries the question's key, so the reply can aim at it.
(3) A turn of his that asks a removal is held to its terminal; a reply that
says it is done or being done with no write tool run is not spoken and is
re-asked once with the tools offered.
(4) TOOLS.md says it can take back a fact or a page line when he asks, and
cannot erase the record of the conversation; its "Forget that" line is wide.

No date literal, no sleep, no model.
"""

from __future__ import annotations

import dataclasses
import json
import pathlib
import time

import pytest
from brain.gateway import TextDelta, ToolCallDelta
from brain.store import Store
from brain.tools import ToolContext
from brain.tools import memory as memory_tool
from brain.tools.config import ToolsConfig

from tests.rules.test_645_a_lookup_starts_early_and_folds_into_the_reply import (
    Gateway,
    engine_for,
    his_turn,
    judged,
    judgement_done,
    spoken,
)
from tests.rules.test_tool_loop import tool

REPO = pathlib.Path(__file__).resolve().parents[2]
SESSION = "reachy"
KEY = "curiosity.about-allison-s-spreadsheet-did-ryan-ever-send-a"
QUESTION = "About Allison's spreadsheet: Did Ryan ever send Allison's spreadsheet to Alex?"
AGENDA_ID = "curiosity:id:Ryan:curiosity about allison s spreadsheet did ryan e"
LINE = ("Hey Ryan. Your spreadsheet's been on my mind. Did you ever figure out what "
        "was wrong with it?")
FILED = ("I don't remember which one it was, and that's the problem. I clearly filed it "
         "under Allison's name and now I can't tell if I made it up.")
HIS_REMOVE = "I'd remove that I'd remove that robot."
#: Literals, so an arm fails by assertion and not by import on the old tree.
TAKEN_BACK_EVENT = "curiosity.taken_back"
CLAIM_DIRECTIVE = "nothing was written"


@pytest.fixture
def store(tmp_path):
    with Store.open(tmp_path / "hexapod-790.db") as opened:
        yield opened


def _tools():
    cfg = dataclasses.replace(ToolsConfig.from_env({}))
    return {t.name: t for t in memory_tool.build(cfg)}


_SEQ = [0]


def _turn(store, role, text, *, run_id, source="voice"):
    _SEQ[0] += 1
    store.append("turns", {"session_id": SESSION, "turn_seq": _SEQ[0], "role": role,
                           "text": text, "run_id": run_id,
                           "source": source if role == "user" else None}, writer="test")


def _seed(store, *, now):
    """The live shape: the question, its agenda item, the Allison page that
    holds it, and the robot's own line raised from it."""
    from mind import interests, pages

    store.set("state", KEY, {"json": {
        "question": QUESTION, "status": "open", "kind": "question", "origin": "page",
        "topic": "person:Allison", "salience": 0.94, "created_at": "x"}},
        writer="mind.residents")
    store.set("state", "mind.agenda", {"json": {"version": 1, "items": [
        {"id": AGENDA_ID, "subject": "curiosity about allison s spreadsheet did ryan e",
         "origin": "curiosity", "store_key": KEY}]}}, writer="mind.agenda")
    pages.file_written(store, "fact.allison.relation.lives-here", kind=pages.K_FACT,
                       standing="told", now=now, pid="allison", name="Allison",
                       page_kind=interests.KIND_PERSON, may_mint=True)
    pages.file_written(store, KEY, kind=pages.K_CURIOSITY, standing=pages.THOUGHT, now=now,
                       pid="allison", name="Allison", page_kind=interests.KIND_PERSON)
    _turn(store, "user", "(nobody said anything to me just now)", run_id="r-line",
          source="social")
    _turn(store, "assistant", LINE, run_id="r-line")
    store.set("state", "social.own_line", {"json": {
        "at": now - 30, "said": LINE, "session_id": SESSION, "run_id": "r-line",
        "turn_id": None, "origin": "curiosity", "agenda_id": AGENDA_ID,
        "agenda_ref": "x", "want": "curiosity about allison s spreadsheet did ryan e",
        "finding": None, "taken_up_at": None, "taken_up_run": None, "curiosity": ""}},
        writer="brain.social.own_line")
    _turn(store, "user", "I don't know what spreadsheet you're talking about.",
          run_id="r-deny")
    _turn(store, "assistant", FILED, run_id="r-deny")


async def _forget(store, args, run_id, turn_source="voice"):
    return await _tools()["forget_fact"].executor(
        args, ToolContext(store=store, session_id=SESSION, run_id=run_id,
                          turn_source=turn_source))


def _row(store):
    return store.get("state", KEY)["json"]


def _ledger(store, event):
    return [r["json"] for r in store.query("ledger")
            if isinstance(r["json"], dict) and r["json"].get("event") == event]


# ======================================================================
# (2) the tool reaches its own question, by key; marked, unfiled, not deleted
# ======================================================================


@pytest.mark.asyncio
async def test_his_remove_that_takes_back_the_question_its_own_line_came_from(store):
    from mind import curiosity, pages

    now = time.time()
    _seed(store, now=now)
    _turn(store, "user", HIS_REMOVE, run_id="r-remove")
    got = await _forget(store, {"key": KEY, "why": "he said to remove it"}, "r-remove")
    assert got["ok"] is True, got
    row = _row(store)
    assert row["question"] == QUESTION, "nothing deleted: the row keeps its words"
    assert not curiosity.is_open(row) and row.get("taken_back"), row
    (mark,) = _ledger(store, TAKEN_BACK_EVENT)
    assert mark["key"] == KEY and mark["run_id"] == "r-remove"
    assert KEY in got.get("said", "") or QUESTION in got.get("said", "")
    page = pages.load_page(store, "allison")
    assert pages.member(page, KEY) is None, "it left her page at once"
    assert pages.member(page, "fact.allison.relation.lives-here") is not None
    unfiled = [e for e in _ledger(store, pages.EV_UNFILED) if e["ref"] == KEY]
    assert unfiled and unfiled[0]["page"] == "allison", "the page's history shows it"


@pytest.mark.asyncio
async def test_a_turn_that_does_not_ask_takes_nothing_back(store):
    from mind import curiosity

    _seed(store, now=time.time())
    _turn(store, "user", "What's the weather doing later?", run_id="r-weather")
    got = await _forget(store, {"key": KEY}, "r-weather")
    assert got["ok"] is False and got.get("status") == "refused", got
    assert curiosity.is_open(_row(store))
    assert _ledger(store, TAKEN_BACK_EVENT) == []


@pytest.mark.asyncio
async def test_a_key_that_is_neither_a_fact_nor_its_question_is_refused(store):
    _seed(store, now=time.time())
    _turn(store, "user", HIS_REMOVE, run_id="r-remove")
    got = await _forget(store, {"key": "curiosity.no-such-question"}, "r-remove")
    assert got["ok"] is False and "no question of mine" in got["error"]


def test_the_nightly_does_not_file_a_taken_back_question_again(store):
    from mind import pages

    now = time.time()
    _seed(store, now=now)
    row = dict(_row(store), status="archived", archived_why="retracted",
               taken_back="r-remove")
    store.set("state", KEY, {"json": row}, writer="mind.residents")
    day = time.strftime("%Y-%m-%d", time.gmtime(now))
    filings, withdrawn = pages.collect_keyed(store, {}, day=day)
    assert KEY in withdrawn
    assert all(f.get("ref") != KEY for f in filings)


def test_the_own_line_block_carries_the_key_of_the_question_it_came_from(store):
    from brain.social import own_line

    _seed(store, now=time.time())
    text = own_line.block(store, session_id=SESSION, pending=HIS_REMOVE)
    assert "What I meant to say with it" in text
    assert KEY in text, text


# ======================================================================
# (4) the prompt: what it can take back, and what it cannot erase
# ======================================================================


def test_tools_md_says_it_can_take_back_a_fact_or_a_page_line_and_not_the_record():
    text = (REPO / "prompts" / "TOOLS.md").read_text(encoding="utf-8")
    flat = " ".join(text.split())
    for said in ('"remove that"', '"take that off her page"', '"that\'s wrong"'):
        assert said in flat, said
    assert "take back a fact or a line on someone's page" in flat
    assert "cannot erase the record of the conversation" in flat


def test_forget_fact_describes_its_reach_to_its_own_questions():
    desc = memory_tool.FORGET_DESCRIPTION
    assert "question" in desc and "remove that" in desc


# ======================================================================
# (3) a claimed write with no write behind it is held and re-asked once
# ======================================================================


def forget_tool(calls):
    async def forget_fact(args, ctx):
        calls.append(dict(args))
        return {"ok": True, "forgotten": [KEY]}
    return tool("forget_fact", forget_fact, family="memory", read_only=False,
                takes=("who", "fact", "key", "why"))


def messages_text(req) -> str:
    return json.dumps(req.messages)


@pytest.mark.asyncio
async def test_on_it_with_no_write_is_held_and_re_asked_once_with_the_tool(store):
    calls: list = []
    gateway = Gateway([[TextDelta(text="On it.")],
                       [ToolCallDelta(id="c1", name="forget_fact",
                                      arguments_json=json.dumps({"key": KEY}))],
                       [TextDelta(text="Okay, that question is off her page.")]],
                      judge=judged())
    engine, sink = engine_for(store, gateway, [forget_tool(calls)])
    engine.history_gate = lambda sid: judgement_done(engine)
    await his_turn(engine, HIS_REMOVE)
    assert len(gateway.requests) == 3, [messages_text(r)[-200:] for r in gateway.requests]
    second = gateway.requests[1]
    assert second.tools, "re-asked with the tools offered"
    assert CLAIM_DIRECTIVE in messages_text(second)
    assert calls == [{"key": KEY}]
    said = spoken(sink)
    assert "On it" not in said, "the claim was held, not spoken"
    assert said.strip().endswith("Okay, that question is off her page.")


@pytest.mark.asyncio
async def test_the_claim_is_re_asked_only_once(store):
    gateway = Gateway([[TextDelta(text="On it.")], [TextDelta(text="Done, it's gone.")]],
                      judge=judged())
    engine, sink = engine_for(store, gateway, [forget_tool([])])
    engine.history_gate = lambda sid: judgement_done(engine)
    await his_turn(engine, HIS_REMOVE)
    assert len(gateway.requests) == 2


@pytest.mark.asyncio
async def test_a_reply_with_the_write_behind_it_is_spoken_as_written(store):
    calls: list = []
    gateway = Gateway([[TextDelta(text="Sure."),
                        ToolCallDelta(id="c1", name="forget_fact",
                                      arguments_json=json.dumps({"key": KEY}))],
                       [TextDelta(text=" It's gone.")]],
                      judge=judged())
    engine, sink = engine_for(store, gateway, [forget_tool(calls)])
    engine.history_gate = lambda sid: judgement_done(engine)
    await his_turn(engine, HIS_REMOVE)
    assert calls and all(CLAIM_DIRECTIVE not in messages_text(r) for r in gateway.requests)
    assert "gone" in spoken(sink)


@pytest.mark.asyncio
async def test_a_turn_that_asks_no_removal_is_not_held(store):
    gateway = Gateway([[TextDelta(text="On it.")]], judge=judged())
    engine, sink = engine_for(store, gateway, [forget_tool([])])
    engine.history_gate = lambda sid: judgement_done(engine)
    await his_turn(engine, "Can you turn the music down a bit?")
    assert len(gateway.requests) == 1
    assert spoken(sink).startswith("On it.")


def test_pages_reads_the_mark_curiosity_writes():
    from mind import curiosity, pages

    assert pages.TAKEN_BACK_FIELD == curiosity.TAKEN_BACK_FIELD
