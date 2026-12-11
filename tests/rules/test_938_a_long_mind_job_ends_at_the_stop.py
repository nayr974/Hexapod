"""BRIEF 938: a long mind job ends at a stop, and is not long without reason.

Live 12-10 23:31:33Z: "mind: stopping; awaiting 3 thread(s) in flight:
mind_curiosity_decay (decay_curiosities, 24.2s), mind_inner_life
(BgeSmallEmbedder.encode, 22.2s), ..." then "stop abandoned with 1 thread(s)
still in flight: mind_curiosity_decay (decay_curiosities, 27.1s)".

The decay pass held about 1,400 open questions and made a `get` and a
`set_if` of each one, every row restamped every 300 s: 2,807 store calls a
pass, each a GIL hand-back beside the brain's busy threads. It is now one
read and one batched write per `DECAY_BATCH` rows, of the rows whose value
moves, with the job's stop read between batches. The inner life's encode was
one `encode` of every text; it runs in batches of `EMBED_STOP_BATCH`, reading
the stop between them. All on a synthesized store.
"""

from __future__ import annotations

import asyncio
import collections
import json
import threading

import pytest
from brain.gateway import GatewayConfig, ModelGateway, TierConfig
from brain.gateway import gateway as gateway_mod
from brain.store import Store, holders
from mind.residents import read_live_curiosities

from mind import curiosity

NOW = 1_788_000_000.0
STEP = 300.0
OPEN = 1400
WAIT_S = 10.0


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as handle:
        yield handle


def _seed(store, n: int) -> None:
    """`n` open questions, one written by `add` and the rest its copies."""
    curiosity.add(store, "why does the template question exist at all", now=NOW)
    _key, row = read_live_curiosities(store)[0]
    for i in range(n - 1):
        body = json.loads(json.dumps(row))
        body["question"] = f"synthesized question number {i}"
        body["topic"] = f"synth {i}"
        store.set("state", f"curiosity.synth-{i:04d}", {"json": body}, writer="test938")


class _Counting:
    """The store, every public call counted by name."""

    def __init__(self, inner):
        self._inner = inner
        self.calls: collections.Counter[str] = collections.Counter()

    def __getattr__(self, name):
        attr = getattr(self._inner, name)
        if not callable(attr) or name.startswith("_"):
            return attr

        def counted(*args, **kwargs):
            self.calls[name] += 1
            return attr(*args, **kwargs)
        return counted


def _rows(store) -> dict[str, dict]:
    return dict(read_live_curiosities(store))


def test_a_decay_pass_over_1400_rows_makes_a_bounded_number_of_store_calls(store):
    """RED before 938: 2,807 calls (a `get` and a `set_if` per row)."""
    _seed(store, OPEN)
    counting = _Counting(store)
    counts = curiosity.decay_curiosities(counting, NOW + STEP, could_ask=True)
    assert counts["decayed"] == OPEN
    total = sum(counting.calls.values())
    #: 28 batches of 50 and the pass's own reads and rows; never one a row.
    assert total <= 64, (total, dict(counting.calls))
    assert all(r["last_decay_ts"] == NOW + STEP for r in _rows(store).values())


def test_a_row_whose_value_does_not_move_is_not_written(store):
    """He cannot be asked: the first pass holds every row (the held flag
    moves), the second moves none and writes none. RED before 938: 1,400
    `set_if`s on the second pass too."""
    _seed(store, OPEN)
    curiosity.decay_curiosities(store, NOW + STEP, could_ask=False)
    counting = _Counting(store)
    curiosity.decay_curiosities(counting, NOW + 2 * STEP, could_ask=False)
    assert counting.calls["set_if_many"] == 0, dict(counting.calls)
    #: `_render`'s one row is the only compare-and-set.
    assert counting.calls["set_if"] <= 1, dict(counting.calls)
    #: and nothing is lost: the third pass (askable, so it writes) holds all
    #: three intervals, the unwritten second one among them.
    curiosity.decay_curiosities(store, NOW + 3 * STEP, could_ask=True)
    for row in _rows(store).values():
        assert row["held_s"] == pytest.approx(3 * STEP), row


@pytest.mark.asyncio
async def test_a_stop_mid_pass_ends_within_one_batch_and_the_next_tick_completes_it(
        store, tmp_path):
    """RED before 938: `decay_curiosities` takes no stop and runs the pass."""
    holders.install()
    _seed(store, OPEN)
    hold = holders.Holder("mind")
    gate = threading.Event()
    calls = {"n": 0}

    def should_stop() -> bool:
        calls["n"] += 1
        if calls["n"] == 1:
            gate.set()
            #: the stop begins while the pass is in its first batch's edge
            hold.stopping.wait(WAIT_S)
        return holders.stopping()

    with holders.bound(hold), holders.job_bound("mind_curiosity_decay"):
        work = asyncio.ensure_future(asyncio.to_thread(
            curiosity.decay_curiosities, store, NOW + STEP, could_ask=True,
            should_stop=should_stop))
    await asyncio.to_thread(gate.wait, WAIT_S)
    assert await asyncio.wait_for(hold.stop(), WAIT_S) == 1
    out = await work
    assert out["stopped"] == OPEN - curiosity.DECAY_BATCH, out
    done = [k for k, r in _rows(store).items() if r.get("last_decay_ts") == NOW + STEP]
    assert len(done) == curiosity.DECAY_BATCH, len(done)

    #: the next tick completes the rest, and no row is decayed twice: every
    #: row reads what one uninterrupted pass at the second tick leaves.
    curiosity.decay_curiosities(store, NOW + 2 * STEP, could_ask=True)
    with Store.open(tmp_path / "reference.db") as reference:
        _seed(reference, OPEN)
        curiosity.decay_curiosities(reference, NOW + 2 * STEP, could_ask=True)
        want = _rows(reference)
    got = _rows(store)
    assert set(got) == set(want)
    for key, row in got.items():
        assert row["last_decay_ts"] == NOW + 2 * STEP, key
        assert row["salience"] == pytest.approx(want[key]["salience"], abs=2e-6), key


class _Embedder:
    """A long encode: each call's texts recorded; the first waits on a gate."""

    dim = 384

    def __init__(self) -> None:
        self.batches: list[list[str]] = []
        self.first = threading.Event()
        self.go = threading.Event()

    def encode(self, texts, *, query=False):
        self.batches.append(list(texts))
        if len(self.batches) == 1:
            self.first.set()
            self.go.wait(WAIT_S)
        return [[1.0] + [0.0] * 383 for _ in texts]

    def count_tokens(self) -> int:
        return 1


def _gateway(embedder) -> ModelGateway:
    return ModelGateway(GatewayConfig(
        a=TierConfig(base_url="http://tier-a.invalid", served_model_name="a"),
        b=TierConfig(base_url="http://tier-b.invalid", served_model_name="b")),
        embedder=embedder)


@pytest.mark.asyncio
async def test_a_stop_mid_encode_ends_within_one_batch_and_the_rest_is_made_after():
    """RED before 938: one `encode` of all 30 texts, which no stop ends."""
    holders.install()
    embedder = _Embedder()
    gw = _gateway(embedder)
    texts = [f"kept note {i}" for i in range(30)]
    hold = holders.Holder("mind")
    try:
        with holders.bound(hold), holders.job_bound("mind_inner_life"):
            work = asyncio.ensure_future(gw.embed(texts, deadline_s=WAIT_S))
        await asyncio.to_thread(embedder.first.wait, WAIT_S)
        stopping = asyncio.ensure_future(hold.stop())
        await asyncio.to_thread(hold.stopping.wait, WAIT_S)
        embedder.go.set()
        assert await asyncio.wait_for(stopping, WAIT_S) == 1
        with pytest.raises(holders.HolderStopped) as stopped:
            await work
        made = list(stopped.value.partial)
        assert len(embedder.batches) == 1, [len(b) for b in embedder.batches]
        assert len(embedder.batches[0]) == gateway_mod.EMBED_STOP_BATCH
        assert len(made) == gateway_mod.EMBED_STOP_BATCH
        #: the next tick makes the rest, and no text is encoded twice
        rest = await gw.embed(texts[len(made):], deadline_s=WAIT_S)
        assert len(made) + len(rest) == len(texts)
        encoded = [t for batch in embedder.batches for t in batch]
        assert sorted(encoded) == sorted(texts)
    finally:
        embedder.go.set()
        await gw.aclose()
