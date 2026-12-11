"""BRIEF 738 (5): the three "not recorded" rows of the 737 audit.

* A mull his voice held or cancelled was logged at INFO alone ("IL:4754,
  4816, 4391 ... so it is not recorded"): now one `mind.inner_life.held` row,
  `held` (it waited out the hold before it started) or `cancelled` (a reply
  coming aborted its call; it runs again after).
* The subconscious's voice pauses went to `/health` alone: now one
  `subconscious.paused` row each.
* A curiosity the mull minted recorded no grounds ("beat_ids absent"): now it
  `cites` its pass and the tool calls the pass made.

The two mull scenarios are 598's own (a mull due before a greeting's first
token; a mull in flight when a greeting starts), driven here unchanged with
the row asserted after them.
"""

from __future__ import annotations

import dataclasses
import json
from types import SimpleNamespace

import pytest
from brain.mind_loop import inner_life, speech_outcome, subconscious
from brain.store import Store
from brain.tools import ToolContext
from brain.tools import memory as memory_tool
from brain.tools.config import ToolsConfig
from brain.tools.registry import ToolRegistry

from .test_598_the_hold_is_up_from_the_moment_a_reply_is_coming import (
    test_a_mull_due_before_a_greetings_first_token_starts_after_its_last_audio as _held_case,
)
from .test_598_the_hold_is_up_from_the_moment_a_reply_is_coming import (
    test_a_mull_in_flight_when_a_greeting_starts_is_aborted_due_again_and_reruns as _cancelled,
)


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "rows-738.db") as handle:
        yield handle


@pytest.fixture()
def recorder(monkeypatch):
    fresh = speech_outcome.SpeechOutcomeRecorder()
    monkeypatch.setattr(speech_outcome, "RECORDER", fresh)
    return fresh


def _rows(store, source, event):
    return [r["json"] for r in store.query("ledger", where={"source": source})
            if isinstance(r.get("json"), dict) and r["json"].get("event") == event]


@pytest.mark.asyncio
async def test_a_mull_the_hold_held_writes_its_row(store, recorder):
    await _held_case(store, recorder)
    rows = _rows(store, inner_life.LEDGER_SOURCE, inner_life.HELD_EVENT)
    assert [(r["outcome"], r["what"]) for r in rows] == [(inner_life.HELD_HELD, "mull")], rows


@pytest.mark.asyncio
async def test_a_mull_a_reply_cancelled_writes_its_row(store, recorder):
    await _cancelled(store, recorder)
    rows = _rows(store, inner_life.LEDGER_SOURCE, inner_life.HELD_EVENT)
    outcomes = [(r["outcome"], r["what"]) for r in rows]
    assert (inner_life.HELD_CANCELLED, "mull") in outcomes, rows
    (cancelled,) = [r for r in rows if r["outcome"] == inner_life.HELD_CANCELLED]
    assert cancelled["lost"], "what aborted it is named"


@pytest.mark.asyncio
async def test_a_subconscious_pass_his_speech_paused_writes_its_row(store):
    """The pass's call comes back aborted by his speech (`ABORTED`): the
    events carry to the next pass, and now a row says so."""
    sub = subconscious.Subconscious.__new__(subconscious.Subconscious)
    sub.store = store
    event = SimpleNamespace(table="ledger", row_id=1, kind="scene_event")
    sub._paused_row([event], why=subconscious.ABORTED, at="call", now=1_764_500_000.0)
    (row,) = _rows(store, subconscious.LEDGER_SOURCE, subconscious.PAUSED_EVENT)
    assert row["why"] == subconscious.ABORTED and row["carried"] == 1


def test_the_pause_is_written_where_the_counter_moves():
    """Both places that count `PAUSED` write the row (the look his onset
    closed, and the call his speech aborted)."""
    import inspect

    src = inspect.getsource(subconscious.Subconscious.pass_once)
    assert src.count("counters[PAUSED] += 1") == src.count("self._paused_row") == 2


def _pass_ctx(store, run_id="r738-mull"):
    extra = ({"pass_kind": "quiet_pressure"} if "pass_kind" in {
        f.name for f in dataclasses.fields(ToolContext)} else {})
    return ToolContext(store=store, session_id="reachy-iv", run_id=run_id, read_only=True,
                       turn_source="inner_life", **extra)


@pytest.mark.asyncio
async def test_a_question_the_mull_notes_cites_its_pass_and_what_it_looked_up(store):
    lid = store.append("ledger", {"source": "gateway", "json": {
        "event": "tool_call", "tool": "recall_memory", "run_id": "r738-mull",
        "session_id": "reachy-iv"}}, writer="test.738")
    registry = ToolRegistry([*memory_tool.build(dataclasses.replace(ToolsConfig.from_env({})))])
    res = await registry.execute("note_curiosity", json.dumps(
        {"question": "Which printer does he run three plates on?", "rests_on": "guess"}),
        _pass_ctx(store))
    assert res.result["ok"] is True, res
    row = store.get("state", res.result["key"])["json"]
    cites = row.get("cites") or []
    assert {"table": "run", "id": "r738-mull", "kind": "quiet_pressure"} in cites, cites
    assert {"table": "ledger", "id": lid, "kind": "tool_call"} in cites, cites
    assert not any(c.get("table") == "turns" for c in cites), "never read as his turn"


@pytest.mark.asyncio
async def test_a_wonder_the_mull_mints_cites_its_pass(store):
    """The mull's own WONDER line (origin `live`, 439 of the week's keys)."""
    lid = store.append("ledger", {"source": "gateway", "json": {
        "event": "tool_call", "tool": "web_search", "run_id": "r738-wonder",
        "session_id": "reachy-iv"}}, writer="test.738")
    assert inner_life._stamp_cites is not None
    from mind import curiosity

    got = curiosity.add(store, "Which printer does he run three plates on?",
                        now=1_764_500_000.0)
    key = got["key"]
    assert inner_life._stamp_cites(store, key, run_id="r738-wonder", kind="scene_change")
    cites = store.get("state", key)["json"]["cites"]
    assert cites[0] == {"table": "run", "id": "r738-wonder", "kind": "scene_change"}
    assert {"table": "ledger", "id": lid, "kind": "tool_call"} in cites
    assert not inner_life._stamp_cites(store, key, run_id="r-other", kind="x"), \
        "a row that cites something is left"
