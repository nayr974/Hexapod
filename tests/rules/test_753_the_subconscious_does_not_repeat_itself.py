"""BRIEF 753: the subconscious does not repeat itself.

737's audit: 844 of 1,223 thoughts in a week were near-repeats (the embedder,
cosine >= `mind.subject.MEANING_BAR`) of an earlier one, and 436 rode his
reply as "Just noticed:". Here a thought at the bar or over to one of its own
still held (a hold that halves every `REPEAT_HALF_LIFE_S` since it was last
seen) REINFORCES that earlier thought -- a count and a last-seen time -- and
is not a new thought: no thought row, no surface line, no attention, no mull.
Only a new thought does those.

1. The same sighting three times in ten minutes: one thought, two
   reinforcements.
2. A different thing seen beside it is its own thought.
3. A repeat after the hold has decayed is a new thought.
4. The hold is a half-life, and a reinforcement holds it longer.

Every instant is derived from a row this file seeds; no date literal. Tier B
and the embedder are faked; no model is called.
"""

from __future__ import annotations

import math
from typing import Any

import pytest
from mind.common import append_ledger, read_state

from mind import subject

from .test_457_the_subconscious_notices import (
    Gateway,
    bench,
    present,
    rows,
    sc,
    store,  # noqa: F401 - the fixture
    thought,
)

MUG = "he picked the green mug back up"
MUG_AGAIN = "he lifts the green mug again"
WINDOW = "the blinds are open and the light has changed"


def _unit(v: list[float]) -> list[float]:
    n = math.sqrt(sum(x * x for x in v))
    return [x / n for x in v]


#: MUG and MUG_AGAIN are near in meaning (cosine about 0.95, over the bar);
#: WINDOW is far from both (cosine 0).
VECTORS = {
    MUG: _unit([1.0, 0.0, 0.0]),
    MUG_AGAIN: _unit([1.0, 0.33, 0.0]),
    WINDOW: _unit([0.0, 0.0, 1.0]),
}


class EmbedGateway(Gateway):
    """The Tier B client and the embedder, faked."""

    def __init__(self, replies: list[Any]) -> None:
        super().__init__(replies)
        self.embedded: list[str] = []

    async def embed(self, texts, **_kw) -> list[list[float]]:
        self.embedded.extend(texts)
        return [VECTORS[t] for t in texts]


def _bench(store_, replies):  # noqa: F811
    fac, _gw, box = bench(store_, [])
    gw = EmbedGateway(replies)
    fac.mind.gateway = gw
    return fac, gw, box


def _sev(store_, text: str) -> int:
    return append_ledger(store_, "perception", {
        "event": "sev_event", "emitted": True, "text": text, "salience": 0.95,
        "novelty": 0.8}, writer="test")


async def _pass(fac, store_, text: str) -> None:
    present(store_, fac.now())
    _sev(store_, text)
    got = await fac.run()
    assert got["started"], got
    if fac._task is not None:
        await fac._task


def reinforced(store_) -> list[dict[str, Any]]:
    mod = sc()
    return [r["json"] for r in store_.query("ledger", where={"source": mod.LEDGER_SOURCE},
                                            order="id")
            if r["json"].get("event") == mod.REPEAT_EVENT]


def surface_recent(store_) -> list[dict[str, Any]]:
    mod = sc()
    surface = read_state(store_, mod.SUBCONSCIOUS_SURFACE_KEY) or {}
    return list(surface.get(mod.NOTICED_RECENT) or [])


def test_the_bar_is_the_embedders_and_the_hold_a_stated_half_life():
    mod = sc()
    assert mod.REPEAT_BAR == subject.MEANING_BAR == 0.78
    assert mod.REPEAT_HALF_LIFE_S > 0
    assert 0 < mod.REPEAT_HOLD_FLOOR < 1
    assert math.isclose(sum(a * b for a, b in zip(VECTORS[MUG], VECTORS[MUG_AGAIN],
                                                  strict=True)), 0.95, abs_tol=0.01)


def test_the_hold_halves_every_half_life_and_a_reinforcement_holds_longer():
    mod = sc()
    hl = mod.REPEAT_HALF_LIFE_S
    entry = mod.kept_entry(1, MUG, VECTORS[MUG], now=0.0)
    assert math.isclose(mod.hold(entry, 0.0), 1.0)
    assert math.isclose(mod.hold(entry, hl), 0.5)
    assert math.isclose(mod.hold(entry, 2 * hl), 0.25)
    again = mod.reinforce(entry, hl / 2)
    assert (again["count"], again["last_seen"], again["first_at"]) == (2, hl / 2, 0.0)
    #: Seen twice, it is held past the point a single sighting let go.
    assert mod.hold(again, hl * 1.6) >= mod.REPEAT_HOLD_FLOOR > mod.hold(entry, hl * 1.6)
    #: What matches: at or over the bar, and still held.
    kept = [entry]
    assert mod.repeat_of(VECTORS[MUG_AGAIN], kept, hl / 2)[0] is entry
    assert mod.repeat_of(VECTORS[WINDOW], kept, hl / 2) is None
    assert mod.repeat_of(VECTORS[MUG_AGAIN], kept, 2 * hl) is None


@pytest.mark.asyncio
async def test_the_same_sighting_three_times_in_ten_minutes_is_one_thought_and_two_reinforcements(
        store):  # noqa: F811
    """WHAT REDS THIS (737): the word guard filed only a repeat sharing more
    than half its words inside a hard ten minutes, so the same thing said in
    other words was a new thought each time: rode the reply, opened
    attention, armed the mull."""
    mod = sc()
    fac, _gw, box = _bench(store, [thought("mull", 6, text=MUG),
                                   thought("notice", 6, text=MUG_AGAIN),
                                   thought("mull", 7, text=MUG)])
    t0 = box[0]
    for i, text in enumerate(("Ryan picks up a green mug", "Ryan stands at the window",
                              "Ryan sits back in the chair")):
        box[0] = t0 + 240 * i
        await _pass(fac, store, text)
    thoughts = [r for r in rows(store) if r["kind"] != "nothing"]
    assert [(r["kind"], r["thought"]) for r in thoughts] == [("mull", MUG)]
    first_id = store.query("ledger", where={"source": mod.LEDGER_SOURCE},
                           order="id")
    first_id = next(r["id"] for r in first_id
                    if r["json"].get("event") == mod.LEDGER_EVENT)
    got = reinforced(store)
    assert [(r["of"], r["count"]) for r in got] == [(first_id, 2), (first_id, 3)]
    assert got[-1]["last_seen"] == t0 + 480 and got[-1]["first_at"] == t0
    #: Rides no reply: one line on the surface, the first.
    assert [e["ledger_id"] for e in surface_recent(store)] == [first_id]
    #: Arms nothing: the newest mull is the first thought.
    from brain.mind_loop.inner_life import newest_subconscious_mull

    assert newest_subconscious_mull(store)[0] == first_id
    kept = (read_state(store, mod.STATE) or {}).get(mod.KEPT_KEY) or []
    assert [(k["ledger_id"], k["count"]) for k in kept] == [(first_id, 3)]


@pytest.mark.asyncio
async def test_a_reinforced_notice_feeds_no_attention(store):  # noqa: F811
    fac, _gw, box = _bench(store, [thought("notice", 6, text=MUG),
                                   thought("notice", 6, text=MUG_AGAIN)])
    attended: list[str] = []
    real = fac.attend

    def spy(state, t, events, **kw):
        attended.append(t.thought)
        return real(state, t, events, **kw)

    fac.attend = spy
    await _pass(fac, store, "Ryan picks up a green mug")
    box[0] += 120
    await _pass(fac, store, "Ryan stands at the window")
    assert attended == [MUG]
    assert len(reinforced(store)) == 1


@pytest.mark.asyncio
async def test_a_different_thing_seen_beside_it_is_its_own_thought(store):  # noqa: F811
    fac, _gw, box = _bench(store, [thought("notice", 6, text=MUG),
                                   thought("notice", 6, text=WINDOW)])
    await _pass(fac, store, "Ryan picks up a green mug")
    box[0] += 60
    await _pass(fac, store, "the blinds go up by the window")
    assert [r["thought"] for r in rows(store) if r["kind"] == "notice"] == [MUG, WINDOW]
    assert reinforced(store) == []
    assert len(surface_recent(store)) == 2


@pytest.mark.asyncio
async def test_a_repeat_after_the_hold_has_decayed_is_a_new_thought(store):  # noqa: F811
    mod = sc()
    fac, _gw, box = _bench(store, [thought("notice", 6, text=MUG),
                                   thought("notice", 6, text=MUG_AGAIN)])
    await _pass(fac, store, "Ryan picks up a green mug")
    box[0] += 2 * mod.REPEAT_HALF_LIFE_S
    await _pass(fac, store, "Ryan stands at the window")
    assert [r["thought"] for r in rows(store) if r["kind"] == "notice"] == [MUG, MUG_AGAIN]
    assert reinforced(store) == []
    #: The decayed one is let go; only the new one is held.
    kept = (read_state(store, mod.STATE) or {}).get(mod.KEPT_KEY) or []
    assert [k["thought"] for k in kept] == [MUG_AGAIN]


@pytest.mark.asyncio
async def test_with_no_embedder_the_word_guard_still_stands(store):  # noqa: F811
    """No vector (no embedder, a failure): nothing is reinforced and 460's
    word guard files the repeat as before."""
    fac, gw, box = bench(store, [thought("notice", 6, text=MUG),
                                 thought("notice", 6, text=MUG)])
    await _pass(fac, store, "Ryan picks up a green mug")
    box[0] += 60
    await _pass(fac, store, "Ryan stands at the window")
    assert [(r["kind"], r["filed"]) for r in rows(store)] == [("notice", None),
                                                              ("nothing", "duplicate")]
    assert reinforced(store) == []
