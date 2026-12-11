"""BRIEF 957: its own reply is not ground for a record (decision 402).

The read (12-11): reply t61682 to "Do you dream?" ("it comes out as a diary I
don't trust afterwards ... I got a bit of one last night about the shelf.")
came to rest as the inner life's gist ("The shelf made it into last night's
diary ..."), a NOTE moment ("... got the honest answer, diary included") and
thirteen curiosities ("What does the diary say about tonight?"). Ryan: an
invented memory is "fine character so long as it's not stored as record of
fact".

Each test seeds the exchange and asks one writer; on main each wrote the
claim. A claim about its own past citing a row of what it DID (a tool call
of a reply) is kept. Every instant is the clock read once (`t0`) and the
rows the test seeds; no date literal.
"""

from __future__ import annotations

import dataclasses
import datetime as _dt
import pathlib
import time

import pytest
from brain.mind_loop import deliver, route_effects
from brain.mind_loop import inner_life as il
from brain.store import Store
from brain.store import store as store_mod
from brain.tools import ToolContext
from brain.tools import memory as memory_tool
from brain.tools.config import ToolsConfig
from mind.common import iso

from mind import selfhood
from tests.rules.live_state import no_live_state_dir  # noqa: F401

REPO = pathlib.Path(__file__).resolve().parents[2]
SESSION = "reachy"
HIS = "Do you dream?"
REPLY = ("Yes. Not like you do, though. It comes out as a diary I don't trust "
         "afterwards, pieces of the day put back together wrong. I got a bit of one "
         "last night about the shelf.")
GIST = ("The shelf made it into last night's diary and now into tonight's "
        "conversation; that thing keeps coming back on its own.")
MOMENT = 'He asked me "Do you dream?" and got the honest answer, diary included.'
PAST_ACT = "Last night I played him the record he likes"
REFUSED = "own_word.refused"


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as handle:
        yield handle


def _at(monkeypatch, at: float) -> None:
    monkeypatch.setattr(store_mod, "utcnow", lambda: iso(at))


def _exchange(store, monkeypatch, at: float) -> tuple[int, int]:
    """His question and the reply said aloud, in one run."""
    _at(monkeypatch, at)
    his = store.append("turns", {"session_id": SESSION, "role": "user", "source": "voice",
                                 "text": HIS, "run_id": "r957"}, writer="test")
    _at(monkeypatch, at + 4)
    reply = store.append("turns", {"session_id": SESSION, "role": "assistant",
                                   "text": REPLY, "run_id": "r957",
                                   "speech_outcome": "spoken"}, writer="test")
    return his, reply


def _act(store, monkeypatch, at: float) -> int:
    """A tool call of a reply's run (not a thinking pass): a row of what it did."""
    _at(monkeypatch, at)
    store.append("turns", {"session_id": SESSION, "role": "user", "source": "voice",
                           "text": "Play me that record.", "run_id": "r957-play"},
                 writer="test")
    return store.append("tool_calls", {"run_id": "r957-play", "name": "music_play",
                                       "arguments": {"query": "the record"}, "result": {},
                                       "ms": 3}, writer="test")


def _refusals(store) -> list[dict]:
    return [r["json"] for r in store.query("ledger", where={"source": "route"}, order="id")
            if (r.get("json") or {}).get("event") == REFUSED]


def _moments(store) -> list[str]:
    return [str((r.get("json") or {}).get("moment") or "")
            for r in store.query("ledger", where={"source": "memory"}, order="id")
            if (r.get("json") or {}).get("event") == "mark_moment"]


def _tools():
    cfg = dataclasses.replace(ToolsConfig.from_env({}))
    return {tool.name: tool for tool in memory_tool.build(cfg)}


async def _call(store, name, **args):
    ctx = ToolContext(store=store, session_id=SESSION, run_id="r957-tool")
    return await _tools()[name].executor(args, ctx)


# ------------------------------------------- (1) labelled as something it SAID


def test_the_inner_life_is_shown_its_reply_as_something_it_said(store, monkeypatch):
    t0 = time.time()
    _exchange(store, monkeypatch, t0 - 30)
    block = deliver.conversation_block(store, now=t0, tz=_dt.UTC, ended_at=t0 - 20)
    assert "you said (out loud): Yes. Not like you do" in block, block
    assert "not a record of what happened" in block
    grounding = deliver.grounding_block(store, t0)
    assert "you said (out loud): Yes. Not like you do" in grounding
    assert "not a record of what happened" in grounding


def test_the_subconscious_and_the_digest_read_its_reply_as_said():
    from mind.digest import PROMPT_RULES

    text = (REPO / "prompts" / "subconscious.md").read_text(encoding="utf-8")
    assert "not a record of what happened" in text
    assert any("not a record of what happened" in rule for rule in PROMPT_RULES)


# ------------------------------------- (2) the inner life does not keep it


def test_the_inner_life_shown_its_own_invented_line_keeps_no_record(store, monkeypatch):
    t0 = time.time()
    _exchange(store, monkeypatch, t0 - 30)
    counts = il.apply_effects(store, [{"kind": "NOTE", "text": MOMENT},
                                      {"kind": "REFLECT", "text": GIST}], now=t0)
    assert _moments(store) == [], _moments(store)
    assert counts["dropped"] == 2, counts
    assert [r["site"] for r in _refusals(store)] == ["inner_life.note", "inner_life.reflect"]


def test_the_gist_of_its_own_diary_line_is_not_kept(store, monkeypatch):
    t0 = time.time()
    _exchange(store, monkeypatch, t0 - 30)
    assert il.kept_gist(store, GIST, now=t0) == ""
    assert il.kept_gist(store, "He sounded tired tonight.", now=t0) == \
        "He sounded tired tonight."


# ------------------------------------------------------------ (3) moments


@pytest.mark.asyncio
async def test_a_moment_citing_only_its_reply_about_its_past_is_refused(store, monkeypatch):
    t0 = time.time()
    _his, reply = _exchange(store, monkeypatch, t0 - 30)
    got = await _call(store, "mark_moment", moment=f"{PAST_ACT} (turn {reply}).")
    assert got["ok"] is False, got
    assert _moments(store) == []
    assert _refusals(store)[-1]["site"] == "mark_moment"


@pytest.mark.asyncio
async def test_a_moment_citing_a_row_of_what_it_did_is_kept(store, monkeypatch):
    t0 = time.time()
    _exchange(store, monkeypatch, t0 - 30)
    act = _act(store, monkeypatch, t0 - 3600)
    got = await _call(store, "mark_moment", moment=f"{PAST_ACT} (tool {act}).")
    assert got["ok"] is True, got
    assert _moments(store) == [f"{PAST_ACT} (tool {act})."]


@pytest.mark.asyncio
async def test_a_moment_that_claims_nothing_of_its_past_is_kept(store, monkeypatch):
    t0 = time.time()
    _exchange(store, monkeypatch, t0 - 30)
    got = await _call(store, "mark_moment", moment="He asked me whether I dream.")
    assert got["ok"] is True, got
    assert _refusals(store) == []


# ----------------------------------------------------------- (4) findings


def _question(store, t0: float) -> str:
    key = route_effects.note_curiosity(store, "What is on the shelf in the office?", now=t0)
    assert key
    return key


def test_a_finding_citing_only_its_reply_about_its_past_is_refused(store, monkeypatch):
    t0 = time.time()
    his, _reply = _exchange(store, monkeypatch, t0 - 30)
    key = _question(store, t0 - 10)
    counts = il.apply_effects(store, [{
        "kind": "DETAIL", "key": key, "source": f"turn {his}",
        "text": "My diary from last night has the shelf in it."}], now=t0)
    assert counts["dropped"] == 1, counts
    row = store.get("state", key)["json"]
    assert not row.get("details"), row
    assert _refusals(store)[-1]["site"] == "inner_life.detail"


def test_a_finding_citing_a_row_of_what_it_did_is_kept(store, monkeypatch):
    t0 = time.time()
    _exchange(store, monkeypatch, t0 - 30)
    act = _act(store, monkeypatch, t0 - 3600)
    key = _question(store, t0 - 10)
    counts = il.apply_effects(store, [{
        "kind": "DETAIL", "key": key, "source": f"tool {act}",
        "text": f"{PAST_ACT}, and the shelf is where it lives."}], now=t0)
    assert counts["dropped"] == 0, counts
    assert store.get("state", key)["json"].get("details")
    assert _refusals(store) == []


# ------------------------------------------------- (5) self-observations


def test_a_self_observation_resting_on_its_reply_about_its_past_is_refused(
        store, monkeypatch):
    t0 = time.time()
    his, reply = _exchange(store, monkeypatch, t0 - 30)
    for refs in ([f"turns:{reply}"], [f"turns:{his}"], []):
        got = selfhood.offer(store, "I dreamed about the shelf last night.",
                             origin=selfhood.ORIGIN_INNER, now=t0, refs=refs)
        assert got["outcome"] == "refused", (refs, got)
    assert selfhood.observations(store) == {}


def test_a_self_observation_on_what_it_did_is_kept(store, monkeypatch):
    t0 = time.time()
    _his, reply = _exchange(store, monkeypatch, t0 - 30)
    act = _act(store, monkeypatch, t0 - 3600)
    got = selfhood.offer(store, "I played him the record he likes last night.",
                         origin=selfhood.ORIGIN_INNER, now=t0, refs=[f"tool_calls:{act}"])
    assert got["outcome"] == "new", got
    #: test_789's ground stands: its reply is the evidence of how it talks.
    got = selfhood.offer(store, "I answer him in one breath when he asks me something.",
                         origin=selfhood.ORIGIN_INNER, now=t0, refs=[f"turns:{reply}"])
    assert got["outcome"] == "new", got


# ------------------------------------------------ (6) curiosities' premises


@pytest.mark.asyncio
async def test_a_curiosity_premised_on_its_own_diary_is_refused(store, monkeypatch):
    t0 = time.time()
    _exchange(store, monkeypatch, t0 - 30)
    outcome, key = route_effects.note_curiosity_outcome(
        store, "What does the diary say about tonight?", now=t0)
    assert key is None, (outcome, key)
    got = await _call(store, "note_curiosity",
                      question="Does the diary ever get the pieces right?")
    assert got["ok"] is False, got
    assert [r["site"] for r in _refusals(store)] == ["note_curiosity", "note_curiosity"]
    #: a question that presupposes nothing of its past is still minted
    assert route_effects.note_curiosity(store, "What is on the shelf in the office?",
                                        now=t0)


# ---------------------------------------------------------------- (7) facts


@pytest.mark.asyncio
async def test_a_fact_about_its_own_past_resting_on_its_word_is_refused(store, monkeypatch):
    t0 = time.time()
    _exchange(store, monkeypatch, t0 - 30)
    got = await _call(store, "remember_fact", who="reachy",
                      fact="I keep a dream diary and wrote in it last night.")
    assert got["ok"] is False, got
    got = await _call(store, "remember_fact", who="ryan",
                      fact="Ryan keeps his diary dates in the calendar.")
    assert got["ok"] is True, got
