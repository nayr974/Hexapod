"""Brief 667: recall keeps its deadline.

Live (gx10-1, 14 days to 2026-11-27): twelve of his voice turns had their
request leave 4.4-19.1 s after the commit while the `recall` row said
`deadline_s 0.4` and `query_ms` 4.3-19.0 s. The 0.4 s was a budget the legs
checked BETWEEN reads; the turn awaited the worker thread (`recall_for_turn`'s
`asyncio.to_thread`) with no bound of its own, so one slow read inside the
span -- on the live store `HistorySource.heard_during`, which `_hydrate_turns`
reaches through `labelled` -- held the request for as long as it took.

1. a 5 s read inside recall's span lets the request leave at the deadline;
2. the late result reaches 645's holding place under its memory rule: never in
   the reply being written, it rides a same-subject next turn;
3. his onset cancels it, and the thread issues no read after;
4. an in-time recall is unchanged, and its row carries the marks;
5. the read that was slow costs the same whatever the store's size;
6. commit-to-submit is its own row and its own series.

Real `Store` on tmp_path, the production `recall_for_turn`; the gateway is a
double and the slow read is a `threading.Event` the test releases.
"""

from __future__ import annotations

import asyncio
import json
import sqlite3
import threading
import time
from typing import Any

import pytest
from brain.context import recall as recall_mod
from brain.context.history import HistorySource
from brain.gateway import TextDelta, UsageDelta
from brain.store import Store
from brain.tools import ToolRegistry
from brain.turn import ManualClock, RunEngine
from brain.turn import late_context as late_mod
from brain.turn.turns import Turn

from tests.rules.live_state import no_live_state_dir  # noqa: F401
from tests.rules.test_tool_loop import Sink

SESSION = "reachy"
KETTLE = "the kitchen kettle tripped the breaker again last night"
#: His turn: over 24 characters, and its words find the seeded line.
ASKED = "Did the kitchen kettle trip the breaker again?"
#: The next turn, on the same subject (the holding place's word overlap).
AGAIN = "So the kitchen kettle tripped the breaker again?"
TAIL_HEADER = "## Looked up for this turn"
#: What a 5 s read is, as a bound on the gate the test holds it with.
SLOW_S = 5.0
#: The deadline under test, and the slack a loop on a loaded box may need.
DEADLINE_S = 0.4
SLACK_S = 0.6



class Gateway:
    """`stream_turn` answers at once and stamps when the request left."""

    def __init__(self, replies: list[str]) -> None:
        self.replies = list(replies)
        self.requests: list[Any] = []
        self.sent_at: list[float] = []

    def stream_turn(self, req):
        self.requests.append(req)
        self.sent_at.append(time.monotonic())
        text = self.replies[min(len(self.requests), len(self.replies)) - 1]
        return self._run(text)

    async def _run(self, text):
        yield TextDelta(text=text)
        yield UsageDelta(prompt_tokens=10, cached_tokens=0, completion_tokens=5)

    async def complete_json(self, req):
        return {"web_query": "", "memory_query": ""}

    async def aclose(self) -> None:
        pass


class SlowStore:
    """The store, with ONE read inside recall's span held on a gate: the
    session scope's `turns` read by id (`_scope_to_session`), which every
    recall with a turn hit makes after its legs. Reads after the held one are
    counted, so a cancelled recall can be seen to stop."""

    def __init__(self, store: Any) -> None:
        self._store = store
        self.gate = threading.Event()
        self.held = threading.Event()
        self.armed = True
        self.after: list[str] = []

    def query(self, table, where=None, order=None, limit=None):
        if self.held.is_set():
            self.after.append(table)
        if (self.armed and table == "turns" and isinstance((where or {}).get("id"), list)):
            self.armed = False
            self.held.set()
            self.gate.wait(SLOW_S)
        return self._store.query(table, where=where, order=order, limit=limit)

    def __getattr__(self, name):
        return getattr(self._store, name)


@pytest.fixture
def store(tmp_path):
    with Store.open(tmp_path / "hexapod-667.db") as handle:
        handle.append("turns", {"session_id": SESSION, "turn_seq": 0, "role": "user",
                                "text": KETTLE, "speaker": "ryan", "source": "voice"},
                      writer="test")
        yield handle


@pytest.fixture
def finished(monkeypatch):
    """Set when `recall` itself returns on its worker thread."""
    done = threading.Event()
    real = recall_mod.recall

    def watched(*args, **kwargs):
        try:
            return real(*args, **kwargs)
        finally:
            done.set()

    monkeypatch.setattr(recall_mod, "recall", watched)
    return done


def engine_for(store, gateway, slow: SlowStore | None):
    sink = Sink()

    async def hook(store_, text, **kwargs):
        return await recall_mod.recall_for_turn(slow if slow is not None else store_,
                                                text, **kwargs)

    engine = RunEngine(store=store, gateway=gateway, broadcast=sink,
                       clock=ManualClock(1_000.0), tools=ToolRegistry([]),
                       recall=hook, recall_deadline_s=DEADLINE_S, merge_window_s=0.0)
    engine.late_context = late_mod.LateContext(gateway)
    return engine, sink


async def his_turn(engine, words: str) -> float:
    t0 = time.monotonic()
    await engine.submit(Turn(text=words, session_id=SESSION, via="voice"))
    await engine.settle()
    return t0


def tail_of(req) -> str:
    return next(str(m["content"]) for m in reversed(req.messages) if m["role"] == "user")


def recall_rows(store) -> list[dict]:
    rows = store.query("ledger", where={"source": "gateway", "event": "recall"},
                       order="id asc")
    return [r["json"] for r in rows]


async def wait_thread(done: threading.Event) -> None:
    assert await asyncio.to_thread(done.wait, SLOW_S + 2.0), "recall never returned"


# ---------------------------------------------------------------- 1. the deadline


@pytest.mark.asyncio
async def test_a_5_s_query_lets_the_request_leave_at_the_deadline(store, finished):
    slow = SlowStore(store)
    gateway = Gateway(["Hm, I think so."])
    engine, _sink = engine_for(store, gateway, slow)
    try:
        t0 = await his_turn(engine, ASKED)
        assert slow.held.is_set(), "the slow read was never reached"
        (sent,) = gateway.sent_at
        assert sent - t0 < DEADLINE_S + SLACK_S, \
            f"the request left {sent - t0:.2f} s after the commit"
        #: It went without the block, and the row says the recall was late.
        (row,) = recall_rows(store)
        assert row["late"] is True and row["reason"] == "deadline", row
        assert row["chars"] == 0 and row["hits"] == 0, row
    finally:
        slow.gate.set()
        await wait_thread(finished)


# ---------------------------------------------------------- 2. the holding place


@pytest.mark.asyncio
async def test_the_late_result_reaches_the_holding_place(store, finished):
    slow = SlowStore(store)
    gateway = Gateway(["Hm, I think so.", "Yes, it did."])
    engine, _sink = engine_for(store, gateway, slow)
    late = engine.late_context
    try:
        await his_turn(engine, ASKED)
        assert KETTLE not in tail_of(gateway.requests[0]), "never in the reply it missed"
        (lookup,) = late.holding.every()
        assert lookup.source == late_mod.MEMORY and lookup.in_flight
        slow.gate.set()
        await asyncio.gather(lookup.task, return_exceptions=True)
        assert lookup.state == late_mod.KEPT, (lookup.state, lookup.reason)
        assert KETTLE in lookup.text
        #: It rides his next turn on the same subject, in the lookup's tail.
        await his_turn(engine, AGAIN)
        tail = tail_of(gateway.requests[1])
        assert TAIL_HEADER in tail and KETTLE in tail[tail.index(TAIL_HEADER):], tail
        assert lookup.state == late_mod.IN_TAIL
    finally:
        slow.gate.set()
        await wait_thread(finished)


# ---------------------------------------------------------------- 3. his onset


@pytest.mark.asyncio
async def test_his_onset_cancels_the_late_recall(store, finished):
    #: A ledger hit, so the call has a read left after the held one (the fact
    #: check, `_facts_in_force`, which no budget gates): only the stop ends it.
    store.append("ledger", {"source": "memory", "json": {
        "event": "mark_moment", "text": KETTLE}}, writer="test")
    slow = SlowStore(store)
    gateway = Gateway(["Hm, I think so."])
    engine, _sink = engine_for(store, gateway, slow)
    late = engine.late_context
    try:
        await his_turn(engine, ASKED)
        (lookup,) = late.holding.every()
        assert late.on_onset() == 1
        await asyncio.gather(lookup.task, return_exceptions=True)
        assert lookup.task.cancelled()
        assert lookup.state == late_mod.DROPPED and lookup.reason == "his onset"
    finally:
        slow.gate.set()
        await wait_thread(finished)
    #: The thread stopped where it was: no read after the held one.
    assert slow.after == [], slow.after
    assert not lookup.text


# ------------------------------------------------------- 4. in time, unchanged


@pytest.mark.asyncio
async def test_an_in_time_recall_is_unchanged(store, finished):
    gateway = Gateway(["Yes, it did."])
    engine, _sink = engine_for(store, gateway, None)
    await his_turn(engine, ASKED)
    assert engine.late_context.holding.every() == [], "nothing was held"
    (row,) = recall_rows(store)
    assert row["late"] is False and row["reason"] == "" and row["hits"] >= 1, row
    assert row["chars"] > 0 and row["legs"] == ["turns_fts", "ledger_fts"], row
    marks = row["marks"]
    assert marks["start_ms"] <= marks["return_ms"] <= marks["deadline_ms"], marks
    assert marks["deadline_ms"] - marks["start_ms"] == pytest.approx(DEADLINE_S * 1000)


# ------------------------------------------------- 5. the read that was slow


def _overheard_store(tmp_path, name: str, gateway_rows: int):
    """An overheard line, then `gateway_rows` gateway rows after it, as the
    live store holds millions of `body.pose` rows after an old overheard line."""
    path = tmp_path / name
    with Store.open(path) as handle:
        handle.append("turns", {"session_id": SESSION, "turn_seq": 1, "role": "user",
                                "text": KETTLE, "speaker": None, "source": "overheard"},
                      writer="test")
    conn = sqlite3.connect(path)
    (row,) = conn.execute("select id, ts from turns").fetchall()
    conn.executemany(
        "insert into ledger (ts, writer, source, json) values (?, 'test', 'gateway', ?)",
        [(row[1], json.dumps({"event": "body.pose", "n": n})) for n in range(gateway_rows)])
    conn.commit()
    conn.close()
    return Store.open(path)


def _steps_of_heard_during(store: Store) -> int:
    steps = [0]
    opener = store._open_reader

    def counted():
        conn = opener()
        conn.set_progress_handler(lambda: steps.__setitem__(0, steps[0] + 1) or 0, 50)
        return conn

    store._open_reader = counted
    rows = store.query("turns", where={"source": "overheard"})
    steps[0] = 0
    HistorySource(store).heard_during(rows)
    return steps[0]


def test_the_overheard_track_read_does_not_grow_with_the_store(tmp_path):
    with _overheard_store(tmp_path, "small.db", 100) as small, \
            _overheard_store(tmp_path, "big.db", 5000) as big:
        few, many = _steps_of_heard_during(small), _steps_of_heard_during(big)
    assert many <= max(3 * few, 40), (few, many)


# ----------------------------------------------------- 6. commit to submit


@pytest.mark.asyncio
async def test_commit_to_submit_is_its_own_row_and_series(store):
    from brain.console import series_views

    gateway = Gateway(["Yes, it did."])
    engine, _sink = engine_for(store, gateway, None)
    await his_turn(engine, ASKED)
    rows = store.query("ledger", where={"source": "gateway", "event": "commit_to_submit"})
    (row,) = [r["json"] for r in rows]
    assert row["ms"] >= 0 and row["source"] == "voice" and row["recall_late"] is False, row
    out = series_views.series(store, "commit_to_submit")
    assert len(out["points"]) == 1 and out["points"][0]["unit"] == "ms", out


def test_the_console_names_the_leg():
    from brain.console import series_views

    assert "commit_to_submit" in series_views.NAMES
    page = (__import__("pathlib").Path(__file__).resolve().parents[2]
            / "console" / "index.html").read_text()
    assert 'seriesPanel("commit_to_submit")' in page



# ------------------------------------- 7. the cut-point read, the same defect


def _steps(store: Store, read) -> int:
    steps = [0]
    opener = store._open_reader

    def counted():
        conn = opener()
        conn.set_progress_handler(lambda: steps.__setitem__(0, steps[0] + 1) or 0, 50)
        return conn

    store._open_reader = counted
    rows = store.query("turns", where={"source": "overheard"})
    steps[0] = 0
    read(HistorySource(store), rows)
    return steps[0]


def test_the_cut_point_read_does_not_grow_with_the_store(tmp_path):
    def read(history, rows):
        return history.cut_points(rows)

    with _overheard_store(tmp_path, "small-cut.db", 100) as small, \
            _overheard_store(tmp_path, "big-cut.db", 5000) as big:
        few, many = _steps(small, read), _steps(big, read)
    assert many <= max(3 * few, 40), (few, many)


# ------------------------- 8. the kept-results embed keeps the recall deadline


class HangingEmbedGateway(Gateway):
    """An embedder that never answers (and ignores any deadline it is given)."""

    def __init__(self, replies):
        super().__init__(replies)
        self.embeds: list[Any] = []

    async def embed(self, texts, **kwargs):
        tags = kwargs.get("tags") or {}
        if tags.get("consumer") != "recall":
            self.embeds.append(kwargs.get("deadline_s"))
        await asyncio.Event().wait()


@pytest.mark.asyncio
async def test_the_kept_results_embed_keeps_the_deadline_and_fails_open(store):
    gateway = HangingEmbedGateway(["Yes, it did."])
    engine, _sink = engine_for(store, gateway, None)
    late = engine.late_context
    #: A kept result from an earlier reply, so `prepare` has a subject to embed.
    kept = late_mod.Lookup(ident="lk0", session_id=SESSION, run_id="r-before",
                           source=late_mod.MEMORY, query=ASKED, started_at=late.now(),
                           state=late_mod.KEPT, landed_at=late.now(), text=f"- {KETTLE}")
    late.holding.add(kept)
    t0 = time.monotonic()
    #: Pre-fix the turn waits on the embed for ever; bounded here to fail.
    await asyncio.wait_for(his_turn(engine, AGAIN), 3.0)
    (sent,) = gateway.sent_at
    assert sent - t0 < DEADLINE_S + SLACK_S, f"left {sent - t0:.2f} s after the commit"
    assert gateway.embeds and gateway.embeds[0] == pytest.approx(DEADLINE_S)
    #: Fail open: no early lookup rides, and the kept result is left kept.
    assert TAIL_HEADER not in tail_of(gateway.requests[0])
    assert kept.state == late_mod.KEPT
    (row,) = [r["json"] for r in store.query(
        "ledger", where={"source": "gateway", "event": "commit_to_submit"})]
    assert row["legs"]["embed_ms"] >= DEADLINE_S * 1000 * 0.9, row
    late.on_onset()  # the turn's own late recall waits on the same embedder


@pytest.mark.asyncio
async def test_commit_to_submit_names_each_leg(store):
    from brain.context.assembly import ContextAssembler, LiveBlockSource

    from tests.rules.test_645_a_lookup_starts_early_and_folds_into_the_reply import (
        PROMPTS,
        stub_tokens,
    )

    gateway = Gateway(["Yes, it did."])
    engine, _sink = engine_for(store, gateway, None)
    asm = ContextAssembler(PROMPTS, count_tokens=stub_tokens,
                           live=LiveBlockSource(store, count_tokens=stub_tokens),
                           history=HistorySource(store))
    asm.align(stub_tokens)
    engine.assembler = asm
    await his_turn(engine, "What is on your mind today, anything at all?")
    (row,) = [r["json"] for r in store.query(
        "ledger", where={"source": "gateway", "event": "commit_to_submit"})]
    legs = row["legs"]
    #: BRIEF 896 adds the span's own legs beside these four (its test).
    assert {"recall_ms", "invited_ms", "embed_ms", "build_ms"} <= set(legs), legs
    assert legs["recall_ms"] is not None and legs["recall_ms"] >= 0
    assert legs["build_ms"] is not None and legs["build_ms"] >= 0
    #: No kept result to embed on this turn: the leg did not run.
    assert legs["embed_ms"] is None
