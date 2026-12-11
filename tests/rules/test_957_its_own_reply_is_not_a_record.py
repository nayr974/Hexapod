"""BRIEF 957 (and planning's rework): its own reply is not ground for a record.

The read (12-11): reply t61682 to "Do you dream?" ("it comes out as a diary I
don't trust afterwards ... I got a bit of one last night about the shelf.")
came to rest as the inner life's gist, a NOTE moment and thirteen
curiosities. Ryan: an invented memory is "fine character so long as it's not
stored as record of fact" (decision 402).

THE REWORK: no reading of the words. Every gated write carries a CLOSED field
for what it rests on (`happened` with its row, `he_said` with his turn,
`i_said`, `guess`) and CODE decides: `happened` on its own spoken reply is
refused, `he_said` on a robot turn is refused, `i_said` alone is refused, a
`guess` is stored marked as one and read as one, a ref that does not resolve
is refused. On main every write here was stored as given.

Every instant is the clock read once (`t0`) and the rows the test seeds; no
date literal.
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
from mind.common import iso, read_state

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
MOMENT = "He asked me whether I dream and got the honest answer, diary included."
REFUSED = "own_word.refused"
GUESS_MARK = "(my guess)"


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


def _moments(store) -> list[dict]:
    return [r.get("json") or {} for r in store.query("ledger", where={"source": "memory"},
                                                     order="id")
            if (r.get("json") or {}).get("event") == "mark_moment"]


def _tools():
    cfg = dataclasses.replace(ToolsConfig.from_env({}))
    return {tool.name: tool for tool in memory_tool.build(cfg)}


async def _call(store, name, **args):
    ctx = ToolContext(store=store, session_id=SESSION, run_id="r957-tool")
    return await _tools()[name].executor(args, ctx)


def _note(store, line: str, t0: float) -> dict:
    """One inner-life NOTE line as the pass writes it, parsed and applied."""
    m = deliver.INNER_LIFE_RE.match(line)
    effect = deliver.parse_self_effect(m.group(1), m.group(2))
    return il.apply_effects(store, [effect], now=t0)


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


# --------------------------------- (2) happened on its own spoken reply: refused


def test_happened_on_its_own_spoken_reply_is_refused(store, monkeypatch):
    t0 = time.time()
    _his, reply = _exchange(store, monkeypatch, t0 - 30)
    counts = _note(store, f"NOTE {MOMENT} [rests: happened turn {reply}]", t0)
    assert _moments(store) == [] and counts["dropped"] == 1, counts
    got = _refusals(store)[-1]
    assert (got["site"], got["why"], got["rests_on"]) == \
        ("inner_life.note", "happened_on_its_own_reply", "happened")


@pytest.mark.asyncio
async def test_happened_on_a_row_of_what_it_did_is_stored(store, monkeypatch):
    t0 = time.time()
    _exchange(store, monkeypatch, t0 - 30)
    act = _act(store, monkeypatch, t0 - 3600)
    got = await _call(store, "mark_moment", moment="I played him the record he likes.",
                      rests_on="happened", rests_ref=f"tool {act}")
    assert got["ok"] is True, got
    row = _moments(store)[-1]
    assert (row["moment"], row["rests_on"], row["rests_ref"]) == \
        ("I played him the record he likes.", "happened", f"tool_calls:{act}")
    assert _refusals(store) == []


# ---------------------------------------- (3) he_said on a robot turn: refused


@pytest.mark.asyncio
async def test_he_said_on_a_robot_turn_is_refused_and_on_his_turn_stored(store, monkeypatch):
    t0 = time.time()
    his, reply = _exchange(store, monkeypatch, t0 - 30)
    got = await _call(store, "mark_moment", moment=MOMENT, rests_on="he_said",
                      rests_ref=f"turn {reply}")
    assert got["ok"] is False, got
    assert _refusals(store)[-1]["why"] == "he_said_not_his_turn"
    got = await _call(store, "mark_moment", moment="He asked me whether I dream.",
                      rests_on="he_said", rests_ref=f"turn {his}")
    assert got["ok"] is True, got
    assert [m["moment"] for m in _moments(store)] == ["He asked me whether I dream."]


# --------------------------------------------------- (4) i_said alone: refused


@pytest.mark.asyncio
async def test_i_said_alone_is_refused_at_every_gated_site(store, monkeypatch):
    t0 = time.time()
    _his, reply = _exchange(store, monkeypatch, t0 - 30)
    counts = _note(store, f"NOTE {MOMENT} [rests: i_said]", t0)
    assert counts["dropped"] == 1 and _moments(store) == []
    got = selfhood.offer(store, "I keep a diary of the day.", origin=selfhood.ORIGIN_INNER,
                         now=t0, refs=[f"turns:{reply}"], rests_on="i_said")
    assert got["outcome"] == "refused" and selfhood.observations(store) == {}
    got = await _call(store, "note_curiosity", question="Does the diary get the pieces right?",
                      rests_on="i_said")
    assert got["ok"] is False, got
    outcome, key = route_effects.note_curiosity_outcome(
        store, "What does the diary say about tonight?", now=t0, rests_on="i_said")
    assert key is None, (outcome, key)
    got = await _call(store, "remember_fact", who="reachy",
                      fact="I keep a dream diary.", rests_on="i_said")
    assert got["ok"] is False, got
    assert il.kept_gist(store, f"{GIST} [rests: i_said]", now=t0) == ""
    assert {r["why"] for r in _refusals(store)} == {"i_said_alone"}
    assert len(_refusals(store)) == 6


def test_a_line_with_no_field_is_refused(store, monkeypatch):
    t0 = time.time()
    _exchange(store, monkeypatch, t0 - 30)
    counts = _note(store, f"NOTE {MOMENT}", t0)
    assert counts["dropped"] == 1 and _moments(store) == []
    assert _refusals(store)[-1]["why"] == "no_rests_on"


# ------------------------------------- (5) a guess: stored, and read as a guess


@pytest.mark.asyncio
async def test_a_guess_is_stored_marked_and_read_as_a_guess(store, monkeypatch):
    t0 = time.time()
    _exchange(store, monkeypatch, t0 - 30)
    _note(store, f"NOTE {MOMENT} [rests: guess]", t0)
    row = _moments(store)[-1]
    assert row["moment"] == f"{GUESS_MARK} {MOMENT}" and row["rests_on"] == "guess", row
    #: read back by recall as a guess
    got = await _call(store, "recall_memory", query="honest answer diary")
    assert GUESS_MARK in str(got), got
    #: the gist, kept as the last thought, is read in the next prompt as a guess
    gist = il.kept_gist(store, f"{GIST} [rests: guess]", now=t0)
    assert gist == f"{GUESS_MARK} {GIST}"
    il.note_thought(store, gist, trigger="conversation_ended", now=t0)
    assert read_state(store, il.STATE)[il.LAST_THOUGHT]["text"].startswith(GUESS_MARK)
    #: a self-observation that is a guess is kept, marked, and never stands
    got = selfhood.offer(store, "I dream in pieces.", origin=selfhood.ORIGIN_INNER, now=t0,
                         rests_on="guess")
    obs = selfhood.observations(store)[got["obs"]]
    assert obs["rests_on"] == "guess" and obs["id"] not in selfhood.standing(
        selfhood.observations(store), t0 + 10 * 86400)
    #: a curiosity premised on a guess is kept, the row says so and the
    #: thought it wondered from is marked
    outcome, key = route_effects.note_curiosity_outcome(
        store, "What does the diary say about tonight?", now=t0, rests_on="guess",
        why="inner_life", thought="The diary keeps the shelf.")
    row = store.get("state", key)["json"]
    assert row["rests_on"] == "guess" and row["thought"].startswith(GUESS_MARK), row
    assert _refusals(store) == []


# -------------------------------------------- (6) an unresolvable ref: refused


@pytest.mark.asyncio
async def test_an_unresolvable_ref_is_refused_never_stored(store, monkeypatch):
    t0 = time.time()
    _exchange(store, monkeypatch, t0 - 30)
    got = await _call(store, "mark_moment", moment="I played him the record.",
                      rests_on="happened", rests_ref="tool 999999")
    assert got["ok"] is False, got
    got = await _call(store, "mark_moment", moment="I played him the record.",
                      rests_on="happened", rests_ref="last night")
    assert got["ok"] is False, got
    got = await _call(store, "mark_moment", moment="I played him the record.",
                      rests_on="the record player")
    assert got["ok"] is False, got
    assert _moments(store) == []
    assert [r["why"] for r in _refusals(store)] == ["ref_unresolved", "no_ref", "no_rests_on"]


# ------------------------------------------------------------ findings (DETAIL)


def _question(store, t0: float) -> str:
    key = route_effects.note_curiosity(store, "What is on the shelf in the office?", now=t0,
                                       rests_on="guess")
    assert key
    return key


def test_a_finding_citing_only_its_own_reply_is_refused(store, monkeypatch):
    t0 = time.time()
    _his, reply = _exchange(store, monkeypatch, t0 - 30)
    key = _question(store, t0 - 10)
    counts = il.apply_effects(store, [{
        "kind": "DETAIL", "key": key, "source": f"turn {reply}",
        "text": "The diary from last night has the shelf in it."}], now=t0)
    assert counts["dropped"] == 1, counts
    assert not store.get("state", key)["json"].get("details")
    assert _refusals(store)[-1]["site"] == "inner_life.detail"


def test_a_finding_citing_a_row_of_what_it_did_is_kept(store, monkeypatch):
    t0 = time.time()
    _exchange(store, monkeypatch, t0 - 30)
    act = _act(store, monkeypatch, t0 - 3600)
    key = _question(store, t0 - 10)
    counts = il.apply_effects(store, [{
        "kind": "DETAIL", "key": key, "source": f"tool {act}",
        "text": "The record lives on the shelf."}], now=t0)
    assert counts["dropped"] == 0, counts
    assert store.get("state", key)["json"].get("details")
