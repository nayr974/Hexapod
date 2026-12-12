"""Brief 896: every wait between admission and the request is a named leg.

Live (12-07 -> 12-08): on his turns whose `turn_admitted` -> `turn_request`
took >= 1 s, the four 667 legs of `commit_to_submit` (recall, invited, embed,
build) summed to about 50-100 ms, so 1,063-1,657 ms of the span was carried by
no leg and the p90 could not be attributed.

The row's `legs` now carry the waits of the span itself, read on one clock and
contiguous (`turn_rows.COMMIT_TO_SUBMIT_SPAN_LEGS`), and the row's
`admitted_ms` is the span they partition:

1. a turn made to wait 200 ms on each one shows the wait under its own leg,
   and no other leg carries it;
2. on a turn driven end to end, the legs' sum equals admission -> request,
   stamped independently by the test, within 5 ms.

Real `Store` on tmp_path and the production assembler; the gateway is 667's
double, every wait a fake that sleeps.
"""

from __future__ import annotations

import asyncio
import time
from typing import Any

import pytest
from brain.context import recall as recall_mod
from brain.context.assembly import ContextAssembler, LiveBlockSource
from brain.context.history import HistorySource
from brain.store import Store
from brain.tools import ToolRegistry
from brain.turn import RunEngine
from brain.turn import late_context as late_mod
from brain.turn import rows as turn_rows
from brain.turn.turns import Turn

from tests.rules.live_state import no_live_state_dir  # noqa: F401
from tests.rules.test_645_a_lookup_starts_early_and_folds_into_the_reply import (
    PROMPTS,
    stub_tokens,
)
from tests.rules.test_667_recall_keeps_its_deadline import ASKED, KETTLE, SESSION, Gateway
from tests.rules.test_tool_loop import Sink

#: The fake wait, and the floor the leg that carries it must reach.
WAIT_S = 0.2
FLOOR_MS = WAIT_S * 1000 * 0.9
#: The brief's bound on the legs' sum against the span.
WITHIN_MS = 5.0
#: The legs that partition the span, by name: the console and readers key on
#: them, so the names are pinned here and not read back from the module.
SPAN_LEGS = (
    "admit_ms", "recall_wait_ms", "late_wait_ms", "invited_wait_ms",
    "presence_wake_ms", "history_gate_ms", "setup_ms", "ahead_ms",
    "assemble_ms", "request_row_ms", "writer_queue_ms", "request_write_ms",
)


def test_the_span_legs_are_named_once():
    assert getattr(turn_rows, "COMMIT_TO_SUBMIT_SPAN_LEGS", None) == SPAN_LEGS


@pytest.fixture
def store(tmp_path):
    with Store.open(tmp_path / "hexapod-896.db") as handle:
        handle.append("turns", {"session_id": SESSION, "turn_seq": 0, "role": "user",
                                "text": KETTLE, "speaker": "ryan", "source": "voice"},
                      writer="test")
        yield handle


class SlowRowStore:
    """The store, with the `turn_request` row's append held `hold_s`, and
    the moment each one returned stamped (`time.monotonic`)."""

    def __init__(self, store: Any, hold_s: float = WAIT_S) -> None:
        self._store = store
        self.hold_s = hold_s
        self.written: list[float] = []

    def append(self, table, row, *, writer: str):
        body = row.get("json") if isinstance(row, dict) else None
        his = isinstance(body, dict) and body.get("event") == turn_rows.TURN_REQUEST_EVENT
        if his and self.hold_s:
            time.sleep(self.hold_s)
        out = self._store.append(table, row, writer=writer)
        if his:
            self.written.append(time.monotonic())
        return out

    def __getattr__(self, name):
        return getattr(self._store, name)


def engine_for(store, gateway, recall_wait_s: float = 0.0):
    async def hook(store_, text, **kwargs):
        if recall_wait_s:
            await asyncio.sleep(recall_wait_s)
        return await recall_mod.recall_for_turn(store_, text, **kwargs)

    #: The engine's own clock (no `clock=`): the loop's monotonic one.
    engine = RunEngine(store=store, gateway=gateway, broadcast=Sink(),
                       tools=ToolRegistry([]), recall=hook, recall_deadline_s=2.0,
                       merge_window_s=0.0)
    engine.late_context = late_mod.LateContext(gateway)
    asm = ContextAssembler(PROMPTS, count_tokens=stub_tokens,
                           live=LiveBlockSource(store, count_tokens=stub_tokens),
                           history=HistorySource(store))
    asm.align(stub_tokens)
    engine.assembler = asm
    return engine


async def his_turn(engine, words: str = ASKED) -> None:
    await engine.submit(Turn(text=words, session_id=SESSION, via="voice"))
    await engine.settle()


def the_row(store) -> dict:
    (row,) = [r["json"] for r in store.query(
        "ledger", where={"source": "gateway", "event": "commit_to_submit"})]
    return row


async def _sleep_future() -> Any:
    await asyncio.sleep(WAIT_S)
    return None


def _slow_admission(engine, store, monkeypatch):
    real = engine._record_name_fixup

    def slow(*args, **kwargs):
        time.sleep(WAIT_S)
        return real(*args, **kwargs)

    monkeypatch.setattr(engine, "_record_name_fixup", slow)


#: BRIEF 947b RIDER (the load flake, for cause): the late and invited fakes
#: hand back the wait as a COROUTINE, so its 200 ms start when the engine
#: awaits it, inside its own leg. As a future started beside recall (the
#: engine starts both before recall), the time recall took came off the
#: wait, so under the full suite's load (recall 60 ms) the leg read about
#: 140 ms, under its floor of 180: red under load, green alone.
def _slow_late(engine, store, monkeypatch):
    monkeypatch.setattr(engine, "_start_late", lambda *a, **k: _sleep_future())


def _slow_invited(engine, store, monkeypatch):
    monkeypatch.setattr(engine, "_start_invited_reads", lambda run: _sleep_future())


def _slow_presence(engine, store, monkeypatch):
    async def wake(run, face):
        await asyncio.sleep(WAIT_S)

    monkeypatch.setattr(engine, "_answer_presence_wake", wake)


def _slow_gate(engine, store, monkeypatch):
    async def gate(session_id):
        await asyncio.sleep(WAIT_S)

    engine.history_gate = gate


def _slow_setup(engine, store, monkeypatch):
    real = engine._tool_specs

    def slow(run=None):
        time.sleep(WAIT_S)
        return real(run)

    monkeypatch.setattr(engine, "_tool_specs", slow)


def _slow_ahead(engine, store, monkeypatch):
    """The live reads wait on a lock a reseal holds, on their thread."""
    real = engine.assembler.take_ahead

    def slow(*args, **kwargs):
        time.sleep(WAIT_S)
        return real(*args, **kwargs)

    monkeypatch.setattr(engine.assembler, "take_ahead", slow)


def _slow_build(engine, store, monkeypatch):
    real = engine.assembler.build

    def slow(*args, **kwargs):
        time.sleep(WAIT_S)
        return real(*args, **kwargs)

    monkeypatch.setattr(engine.assembler, "build", slow)


def _slow_request_row(engine, store, monkeypatch):
    real = engine._claim_speculation

    def slow(run, request):
        time.sleep(WAIT_S)
        return real(run, request)

    monkeypatch.setattr(engine, "_claim_speculation", slow)


def _busy_writer(engine, store, monkeypatch):
    """The store writer busy with an earlier write when the row is queued."""
    real = engine._claim_speculation

    def queued_behind(run, request):
        engine._write_off_the_loop(time.sleep, WAIT_S)
        return real(run, request)

    monkeypatch.setattr(engine, "_claim_speculation", queued_behind)


def _slow_request_write(engine, store, monkeypatch):
    engine.store = SlowRowStore(store)


WAITS = {
    "admit_ms": _slow_admission,
    "late_wait_ms": _slow_late,
    "invited_wait_ms": _slow_invited,
    "presence_wake_ms": _slow_presence,
    "history_gate_ms": _slow_gate,
    "setup_ms": _slow_setup,
    "ahead_ms": _slow_ahead,
    "assemble_ms": _slow_build,
    "request_row_ms": _slow_request_row,
    "writer_queue_ms": _busy_writer,
    "request_write_ms": _slow_request_write,
}


def _assert_carried_by(row: dict, leg: str) -> None:
    legs = row["legs"]
    assert legs.get(leg) is not None and legs[leg] >= FLOOR_MS, (leg, legs)
    others = {k: legs[k] for k in SPAN_LEGS if k != leg}
    assert all(v is not None and v < FLOOR_MS for v in others.values()), (leg, legs)
    assert abs(sum(legs[k] for k in SPAN_LEGS) - row["admitted_ms"]) <= WITHIN_MS, row


@pytest.mark.asyncio
@pytest.mark.parametrize("leg", sorted(WAITS))
async def test_a_wait_shows_under_its_own_leg(store, monkeypatch, leg):
    engine = engine_for(store, Gateway(["Yes, it did."]))
    WAITS[leg](engine, store, monkeypatch)
    await his_turn(engine)
    _assert_carried_by(the_row(store), leg)


@pytest.mark.asyncio
async def test_a_slow_recall_shows_under_its_wait(store):
    engine = engine_for(store, Gateway(["Yes, it did."]), recall_wait_s=WAIT_S)
    await his_turn(engine)
    row = the_row(store)
    _assert_carried_by(row, "recall_wait_ms")
    #: The 667 leg keeps its meaning beside it.
    assert row["legs"]["recall_ms"] >= FLOOR_MS, row


@pytest.mark.asyncio
async def test_the_legs_sum_to_admission_to_request(store, monkeypatch):
    gateway = Gateway(["Yes, it did."])
    engine = engine_for(store, gateway, recall_wait_s=0.05)
    _slow_gate(engine, store, monkeypatch)
    _slow_build(engine, store, monkeypatch)
    _busy_writer(engine, store, monkeypatch)
    rows = engine.store = SlowRowStore(store, hold_s=0.0)
    admitted: list[float] = []
    real_admit = engine._record_turn_admitted

    def stamped(run, seq, turn_id):
        admitted.append(time.monotonic())
        return real_admit(run, seq, turn_id)

    monkeypatch.setattr(engine, "_record_turn_admitted", stamped)
    await his_turn(engine)
    row = the_row(store)
    #: Request-sent as the live read takes it: the `turn_request` row's
    #: append, on the store writer, after the request has left.
    (sent,) = rows.written
    (at,) = admitted
    assert gateway.sent_at[0] <= sent
    span_ms = (sent - at) * 1000
    total = sum(row["legs"][k] for k in SPAN_LEGS)
    assert span_ms >= 3 * FLOOR_MS, span_ms
    assert abs(total - span_ms) <= WITHIN_MS, (total, span_ms, row["legs"])
    assert abs(row["admitted_ms"] - span_ms) <= WITHIN_MS, (row["admitted_ms"], span_ms)
