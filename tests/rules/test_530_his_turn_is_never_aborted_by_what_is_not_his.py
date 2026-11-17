"""Brief 530: a turn of his is never aborted by something that is not his,
and the abort's cause is written on the row.

STEP 0 (gx10-1, read-only, session `reachy`, his voice/web turns since
2026-11-14): 23 of 195 ended ABORTED -- 13 the Pi's `barge_in` and 10
`superseded-merge`, every one of the ten folded into HIS OWN next voice
fragment (0.9-4.6 s later), and all 23 answered at the end of the chain. The
`run_aborted` row said `superseded` and not BY WHAT, so "his next fragment"
had to be inferred from the turn after it. Two things are therefore built:

* THE GUARD. `submit`'s merge route took any turn of equal or lower priority,
  so a presence wake, an inner-life pass, the inner voice or a proactive line
  arriving inside the 12 s merge window was JOINED to his words and aborted
  his reply (`superseded-merge`). Seen on 0 of the 23, reproduced here on the
  pre-fix code for every robot-side trigger. Now it queues behind his reply:
  voice wins over perception.
* THE CAUSE. `run_aborted` carries `by_trigger` and `by_run_id` -- the turn
  that caused the abort, when the engine knows it -- and the `runs` ABORTED
  row carries the cause in `error` (`superseded:voice`, `barge_in`), so the
  529 query that joins `turns` to `runs` reads the cause without the ledger.
"""

from __future__ import annotations

import asyncio

import pytest
from brain.store import Store
from brain.turn import ManualClock, RunState, Turn
from brain.turn.engine import MERGE_REASON

from tests.rules.test_turn_route import HeldGateway, ledger, make_engine, turns_of

pytestmark = pytest.mark.asyncio


@pytest.fixture
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as store:
        yield store


@pytest.fixture
def clock():
    return ManualClock(1_000.0)

REPLY = "Half past four, by my reckoning."
NOT_HIS = ["presence", "inner_life", "inner_voice", "proactive", "iv_proposal"]


def his(text: str, i: int = 0) -> Turn:
    return Turn(text=text, session_id="reachy", speaker="speaker_1",
                speaker_epoch="e1", trigger="voice", via="voice",
                client_msg_id=f"m{i}")


def runs_rows(store, run_id: str) -> list[dict]:
    return [r for r in store.query("runs", order="id asc") if r["run_id"] == run_id]


@pytest.mark.parametrize("trigger", NOT_HIS)
async def test_a_turn_not_his_mid_reply_leaves_his_reply_whole(store, clock, trigger):
    gateway = HeldGateway(reply=REPLY)
    engine, sink = make_engine(store, gateway, clock)
    his_run, _ = await engine.submit(his("what time is it"))
    await asyncio.sleep(0)
    clock.advance(1.0)  # well inside the 12 s merge window
    await engine.submit(Turn(text="Ryan is at the desk.", trigger=trigger, via=None))
    await asyncio.sleep(0)
    gateway.release.set()
    await engine.drain()

    terminals = {f["run_id"]: f for f in sink.of("run_state")}
    assert terminals[his_run]["state"] == RunState.FINAL.wire, terminals[his_run]
    his_text = "".join(f["text"] for f in sink.of("assistant_delta")
                       if f["run_id"] == his_run)
    assert his_text == REPLY
    assert not [r for r in ledger(store, "run_aborted") if r["run_id"] == his_run]
    # His words were not joined with the robot's own line.
    user_texts = [r["text"] for r in turns_of(store, "user")]
    assert "what time is it" in user_texts
    assert not [t for t in user_texts if "what time is it" in t and "desk" in t]


async def test_his_own_fragment_still_merges_and_the_cause_names_it(store, clock):
    gateway = HeldGateway(reply=REPLY)
    engine, sink = make_engine(store, gateway, clock)
    first, _ = await engine.submit(his("it was the director's cut", 0))
    await asyncio.sleep(0)
    clock.advance(1.0)
    second, _ = await engine.submit(his("what was the director's cut", 1))
    await asyncio.sleep(0)
    gateway.release.set()
    await engine.drain()

    [row] = [r for r in ledger(store, "run_aborted") if r["run_id"] == first]
    assert row["reason"] == MERGE_REASON
    assert row["why"] == "superseded"
    assert row["by_trigger"] == "voice"
    assert row["by_run_id"] == second
    aborted = [r for r in runs_rows(store, first) if r["state"] == "ABORTED"]
    assert [r["error"] for r in aborted] == ["superseded:voice"]


async def test_a_body_barge_writes_its_cause_on_the_runs_row(store, clock):
    gateway = HeldGateway(reply=REPLY)
    engine, _ = make_engine(store, gateway, clock)
    run_id, _ = await engine.submit(his("tell me a story"))
    await asyncio.sleep(0)
    assert await engine.abort("reachy", run_id, reason="barge_in", origin="body")
    await engine.drain()
    [row] = [r for r in ledger(store, "run_aborted") if r["run_id"] == run_id]
    assert row["why"] == "barge_in"
    assert row["by_trigger"] is None and row["by_run_id"] is None
    aborted = [r for r in runs_rows(store, run_id) if r["state"] == "ABORTED"]
    assert [r["error"] for r in aborted] == ["barge_in"]


async def test_only_the_error_terminal_and_the_abort_carry_error(store, clock):
    gateway = HeldGateway(reply=REPLY)
    engine, _ = make_engine(store, gateway, clock)
    run_id, _ = await engine.submit(his("hello"))
    gateway.release.set()
    await engine.drain()
    assert {r["error"] for r in runs_rows(store, run_id)} == {None}
