"""Brief 949, turn-latency invariant 25: the raised taste's match is in process.

The match takes his words and an `encode` callable (the gateway's own
bge-small embedder) and nothing else: no engine call before the first token,
and the match with its embed under 5 ms at p99 against a warm matrix the
size of the live tastes (`docs/rules/turn-latency-invariants.md` 25).

The timing arm needs the pinned bge-small snapshot (the brain boxes hold
it); without it that arm is skipped and the in-process arm still runs.
"""

from __future__ import annotations

import statistics
import time

import pytest

from mind import taste, taste_depth

#: The live tastes held (947a: 577 became 332), and up to 7 occasions each.
TASTES = 340
OCCASIONS = 3
P99_MS = 5.0
#: His kinds of turn: the short ones quick recall skips (under 24 chars) too.
UTTERANCES = (
    "Butter?", "What do you think?", "Read it.", "Please.", "The whole thing.",
    "Did you remove it?", "Tell me about the Samsung story again.",
    "I'm going to put butter in your joints, little robot.",
    "Can you look up the weather in Vancouver for tomorrow morning?",
    "So I watched Akira last night and the bike scene is still incredible.",
)


def state_of(n: int, now: float) -> dict:
    targets = {}
    for i in range(n):
        occ = [{"at": now - 86400.0 * (k + 1), "sign": 1 if i % 2 else -1,
                "exchange": 10 * i + k, "turns": [10 * i + k + 1], "words": f"thing {i}"}
               for k in range(OCCASIONS)]
        depth = taste_depth.replay([(o["at"], o["sign"]) for o in occ])
        targets[f"concept::thing {i}"] = {"label": f"thing number {i}",
                                          taste.OCCASIONS: occ, taste.DEPTH: depth}
    return {"targets": targets, taste.DEPTH_ON: {"by": "test.949"}}


def words(occ) -> str:
    return f"he said something about {occ['words']} on exchange {occ['exchange']}"


class NoEngine:
    """A gateway whose every engine method raises: the match must not reach one."""

    def __getattr__(self, name):
        raise AssertionError(f"the match reached the gateway: {name}")


def test_THE_MATCH_CALLS_NO_ENGINE_AND_READS_NO_STORE(monkeypatch):
    """MUTATION IT REDS ON: the match routed through the gateway (its embed,
    a Tier B judge) or a store read on the turn."""
    import inspect

    from brain.context import raised_taste
    from brain.context.raised_taste import TasteVectors, match
    from brain.gateway import ModelGateway
    from brain.gateway.embed import HashEmbedder
    from brain.store import Store

    for name in ("complete_json", "complete", "stream", "embed"):
        if hasattr(ModelGateway, name):
            monkeypatch.setattr(ModelGateway, name, NoEngine().__getattr__)
    monkeypatch.setattr(Store, "query", NoEngine().__getattr__)
    monkeypatch.setattr(Store, "get", NoEngine().__getattr__)
    now = time.time()
    enc = HashEmbedder()
    vectors = TasteVectors()
    vectors.refresh_from(state_of(20, now), words=words, now=now)
    vectors.embed_with(enc.encode)
    got = match(vectors, "he said something about thing 3 on exchange 30", enc.encode,
                floor=0.5, now=now)
    assert got is not None and got.key == "concept::thing 3"
    assert list(inspect.signature(raised_taste.match).parameters)[:3] == [
        "vectors", "text", "encode"]


def test_THE_MATCH_WITH_ITS_EMBED_IS_UNDER_5_MS_AT_P99():
    """MUTATION IT REDS ON: a second embed per turn (a long turn embedded
    again beside quick recall's query vector: 4.9 to 6.5 ms on gx10-2 alone),
    each occasion re-embedded at the turn, or the match made by an engine
    call."""
    from brain.context.raised_taste import TasteVectors, match
    from brain.context.warm_memory import short
    from brain.gateway.embed import BgeSmallEmbedder

    bge = BgeSmallEmbedder()
    if not bge.available():
        pytest.skip("no bge-small snapshot on this box")
    bge.load()
    now = time.time()
    vectors = TasteVectors()
    vectors.refresh_from(state_of(TASTES, now), words=words, now=now)
    vectors.embed_with(bge.encode)
    assert vectors.health()["vectors"] == TASTES * OCCASIONS

    def query(texts):
        return bge.encode(texts)

    #: A turn of 24 characters or more already has its vector (the engine's
    #: own row embed of his turn): the match takes it and embeds nothing.
    shared = {t: query([t])[0] for t in UTTERANCES if not short(t)}

    def no_embed(_texts):
        raise AssertionError("a turn with its query vector was embedded again")

    def one(text):
        if text in shared:
            return match(vectors, text, no_embed, now=now, vector=shared[text])
        return match(vectors, text, query, now=now)

    for text in UTTERANCES:  # warm
        one(text)
    took = []
    for _round in range(30):
        for text in UTTERANCES:
            t0 = time.perf_counter()
            one(text)
            took.append((time.perf_counter() - t0) * 1000.0)
    p99 = statistics.quantiles(took, n=100)[98]
    assert p99 < P99_MS, f"p99 {p99:.2f} ms over {len(took)} matches"
