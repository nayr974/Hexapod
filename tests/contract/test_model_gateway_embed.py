"""`ModelGateway.embed`: the contract's embed path.

`docs/contracts/model-gateway.md`, "The embed path" (task 11 Part C). The three
engine methods are covered by `test_model_gateway.py`; this file is the fourth
one, which is different in kind -- it calls no engine, so there is no stub
server here and no wire shape to assert. What the contract promises instead is:

* 384 floats per text, in order, unit length;
* deterministic -- the same text gives the same vector, byte for byte;
* one `ledger` row per call, with `tier` the literal `"embed"`;
* `deadline_s` raises `DeadlineExceeded` like every other method;
* the width matches the store's `embeddings` table.

The bge-small tests at the end skip themselves when the pinned snapshot is not
on the box, the same way the `live` tests skip when a tier is down: the rest of
the suite must run on a machine with no models.
"""

from __future__ import annotations

import math

import pytest
from brain.gateway import (
    EMBED_DIM,
    MODEL_REPO,
    MODEL_REVISION,
    BgeSmallEmbedder,
    DeadlineExceeded,
    GatewayConfig,
    HashEmbedder,
    InMemoryLedger,
    ModelGateway,
    TierConfig,
)
from brain.store import EMBEDDING_DIM

#: EVERY TEST HERE EMBEDS LOCALLY AND DIALS NOTHING, but a gateway still needs
#: a config: `ModelGateway()` with none raises `GatewayUnconfigured` rather
#: than inventing loopback :8000 and :8004 (147 B.2, `GatewayConfig.default()`
#: removed 2026-10-13). These two addresses are this file's own.
OFFLINE = GatewayConfig(
    a=TierConfig(base_url="http://127.0.0.1:9000", served_model_name="tier-a"),
    b=TierConfig(base_url="http://127.0.0.1:9004", served_model_name="tier-b"),
)


def gateway(embedder=None) -> ModelGateway:
    return ModelGateway(OFFLINE, ledger=InMemoryLedger(),
                        embedder=embedder or HashEmbedder())


def unit(vector) -> float:
    return math.sqrt(sum(v * v for v in vector))


# -- the shape ----------------------------------------------------------------


@pytest.mark.asyncio
async def test_embed_returns_384_floats_per_text_in_order():
    gw = gateway()
    vectors = await gw.embed(["the kettle boiled", "the hallway is dark", "tuesday"])
    assert len(vectors) == 3
    assert all(len(v) == EMBED_DIM for v in vectors)
    assert all(isinstance(x, float) for x in vectors[0])
    # Order is the caller's order: the second text alone equals the second slot.
    again = await gw.embed(["the hallway is dark"])
    assert again[0] == vectors[1]


def test_the_gateway_s_width_is_the_store_s_width():
    """The gateway never imports the store, so the two constants meet here."""
    assert EMBED_DIM == EMBEDDING_DIM == 384


@pytest.mark.asyncio
async def test_vectors_are_unit_length():
    """Cosine distance from sqlite-vec is only a cosine if both sides are unit."""
    vectors = await gateway().embed(["the kettle in the kitchen tripped the breaker"])
    assert unit(vectors[0]) == pytest.approx(1.0, abs=1e-9)


@pytest.mark.asyncio
async def test_embed_is_deterministic():
    text = "what did ryan say about the charger on the hallway table"
    first = await gateway().embed([text])
    second = await gateway().embed([text])
    assert first == second


@pytest.mark.asyncio
async def test_no_texts_is_no_vectors_and_no_model_call():
    assert await gateway().embed([]) == []


@pytest.mark.asyncio
async def test_a_wrong_width_embedder_is_refused():
    gw = gateway(HashEmbedder(dim=128))
    with pytest.raises(Exception) as caught:
        await gw.embed(["the kettle boiled"])
    assert "128" in str(caught.value)


# -- the ledger ---------------------------------------------------------------


@pytest.mark.asyncio
async def test_one_ledger_row_per_call_on_the_embed_tier():
    gw = gateway()
    await gw.embed(["the kettle boiled", "the hallway is dark"], tags={"consumer": "recall"})
    assert len(gw.ledger.rows) == 1
    row = gw.ledger.rows[0]
    assert row["method"] == "embed"
    assert row["tier"] == "embed", "no engine tier can take this value"
    assert row["completion_tokens"] == 2, "one vector per text"
    assert row["prompt_tokens"] and row["prompt_tokens"] > 0
    assert row["cached_tokens"] is None and row["ttft_ms"] is None
    assert row["error"] is None
    assert row["finish_reason"] == "stop"
    assert row["total_ms"] >= 0.0
    assert row["tags"] == {"consumer": "recall"}
    assert row["ts"].startswith("20")


@pytest.mark.asyncio
async def test_a_failed_call_writes_a_row_too():
    class Boom:
        dim = EMBED_DIM

        def encode(self, texts, *, query: bool = False):
            raise RuntimeError("the snapshot is gone")

    gw = gateway(Boom())
    with pytest.raises(RuntimeError):
        await gw.embed(["the kettle boiled"])
    assert len(gw.ledger.rows) == 1
    assert gw.ledger.rows[0]["error"] == "RuntimeError"
    assert "snapshot" in gw.ledger.rows[0]["error_message"]


# -- the deadline -------------------------------------------------------------


@pytest.mark.asyncio
async def test_a_passed_deadline_raises_and_is_recorded():
    import time

    class Slow:
        dim = EMBED_DIM

        def encode(self, texts, *, query: bool = False):
            time.sleep(0.2)
            return [[0.0] * EMBED_DIM for _ in texts]

    gw = gateway(Slow())
    with pytest.raises(DeadlineExceeded):
        await gw.embed(["the kettle boiled"], deadline_s=0.02)
    assert gw.ledger.rows[0]["error"] == "DeadlineExceeded"
    assert gw.ledger.rows[0]["deadline_s"] == 0.02


# -- the pinned model ---------------------------------------------------------

_BGE = BgeSmallEmbedder()
needs_bge = pytest.mark.skipif(
    not _BGE.available(),
    reason=f"no {MODEL_REPO} @ {MODEL_REVISION[:8]} snapshot at {_BGE.model_dir}",
)


@needs_bge
@pytest.mark.asyncio
async def test_bge_small_gives_384_unit_deterministic_vectors():
    gw = gateway(BgeSmallEmbedder())
    text = "the kettle in the kitchen keeps tripping the breaker"
    first = await gw.embed([text])
    second = await gw.embed([text])
    assert len(first[0]) == EMBED_DIM
    assert unit(first[0]) == pytest.approx(1.0, abs=1e-5)
    assert first == second, "the same text, the same bytes, every call"


@needs_bge
@pytest.mark.asyncio
async def test_bge_small_orders_the_obvious_pair_correctly():
    """Not an eval. One pair, so a broken pooling or a shuffled batch shows up."""
    gw = gateway(BgeSmallEmbedder())
    query, near, far = await gw.embed(
        [
            "why does the kitchen breaker keep tripping",
            "the kettle in the kitchen trips the breaker when the toaster is on",
            "book the car in for its service next tuesday",
        ]
    )
    dot = lambda a, b: sum(x * y for x, y in zip(a, b, strict=True))  # noqa: E731
    assert dot(query, near) > dot(query, far) + 0.1


@needs_bge
@pytest.mark.asyncio
async def test_the_query_prefix_changes_the_vector():
    """bge's retrieval instruction goes on the query and not on stored text."""
    gw = gateway(BgeSmallEmbedder())
    plain = await gw.embed(["the kettle boiled"])
    asked = await gw.embed(["the kettle boiled"], query=True)
    assert plain != asked
