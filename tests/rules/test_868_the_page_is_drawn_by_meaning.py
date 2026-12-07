"""BRIEF 868: the page a turn draws is its subject by meaning, not one word.

`docs/architecture/personality.md` 5.3 / 3.7. The word matcher stays the
nominee (`blocks.match_page_on_turn`, in memory, no call); a nominee whose
match rests on ONE word of a longer name is kept only when his turn is near
the page by meaning (`blocks.PAGE_NEAR_FLOOR`), his turn's vector being the
warm route's own embed (`MemoryLegs.vector_for`, a dict read) and the page's
its nightly vector read with the prelude (`prelude.page_vector_rows` ->
`pages_on_turn`). A vector not in hand drops the nominee; nothing waits.
Rider (867's, owed): the warm route carries the no-view line.

Vectors here are made-up unit vectors: no model is run.
"""

from __future__ import annotations

import asyncio

import pytest
from brain.context import blocks
from brain.context import warm_memory as W
from brain.context.assembly import LATE_SLOT, PAGE_ON_TURN_SLOT
from brain.store import Store
from brain.turn import late_context as lc

from mind import position as P
from mind import subject as S
from tests.rules.live_state import no_live_state_dir  # noqa: F401
from tests.rules.test_404_what_is_on_its_mind_reaches_the_prompt import (
    SESSION,
    sealed_brain,
)
from tests.rules.test_799_recall_in_the_first_request import (
    SHELF,
    Embedder,
    _legs_for,
    _seed_pages,
)
from tests.rules.test_866_a_tested_view_rides_with_its_page import held, page_row

SLEEVES = "dragon-shield-sleeves"
DRAGON_TURN = "Would you rather be a dragon or a unicorn?"
SLEEVES_TURN = "My sleeves are getting worn, should I replace them?"
NAMED_TURN = "My dragon shield sleeves are getting worn."
DIM = 384  # bge-small (`blocks.PAGE_VECTOR_DIM`)


def _e(i: int) -> list[float]:
    out = [0.0] * DIM
    out[i] = 1.0
    return out


def _between(cos: float) -> list[float]:
    """A unit vector whose cosine with `_e(0)` is `cos`."""
    out = [0.0] * DIM
    out[0], out[1] = cos, (1.0 - cos * cos) ** 0.5
    return out


#: The page's vector; a turn on it, and a turn of the word in another sense.
PAGE_VEC, NEAR, FAR = _e(0), _between(0.8), _between(0.3)


def _lexicon(*names: str) -> S.Lexicon:
    said = set().union(*(S.words(n) for n in names))
    return S.Lexicon(carried={w: 1 for w in said}, named=frozenset(said), subjects=len(names))


def _sleeves(vector=PAGE_VEC) -> tuple[dict, ...]:
    """The page as the prelude hands it, its own vector beside it (868's
    `pages_on_turn(..., vectors)`; set here so the pre-868 tree runs too)."""
    rows = [page_row(SLEEVES, "Dragon Shield sleeves")]
    return tuple({**e, "vector": tuple(vector) if vector else None}
                 for e in blocks.pages_on_turn(rows))


LEX = _lexicon("Dragon Shield sleeves", "Dragons")


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "pages-868.db") as handle:
        yield handle


def _brain(store, entries, turn_vector):
    brain = sealed_brain(store)
    brain.assembler.pages_on_turn = entries
    brain.assembler.pages_lexicon = LEX
    brain.assembler.turn_vector = turn_vector
    return brain


def _slot(ctx, name: str) -> str:
    return next((s.text for s in ctx.slots if s.name == name), "")


# ------------------------------------------------------- (1) the dragon turn


def test_the_dragon_turn_draws_no_page(store) -> None:
    entries = _sleeves()
    #: As the assembler builds it, with the warm route's vector in hand.
    brain = _brain(store, entries, lambda sid, text: FAR)
    ctx = brain.assembler.build(DRAGON_TURN, session_id=SESSION, now=1.0e9)
    assert PAGE_ON_TURN_SLOT not in [s.name for s in ctx.slots]
    assert blocks.match_page_on_turn(entries, DRAGON_TURN, lexicon=LEX,
                                     vector=FAR) is None
    assert blocks.PAGE_NEAR_FLOOR == 0.62, "the floor is named once (bench/868)"


# --------------------------------------------- (2) a turn naming the sleeves


def test_a_turn_naming_the_sleeves_draws_them(store) -> None:
    entries = _sleeves()
    got = blocks.match_page_on_turn(entries, SLEEVES_TURN, lexicon=LEX, vector=NEAR)
    assert got is not None and got["id"] == SLEEVES
    assert got["matched"]["words"] == ["sleev"] and got["matched"]["near"] == 0.8
    brain = _brain(store, entries, lambda sid, text: NEAR)
    ctx = brain.assembler.build(SLEEVES_TURN, session_id=SESSION, now=1.0e9)
    assert "Dragon Shield sleeves" in _slot(ctx, PAGE_ON_TURN_SLOT)


# ------------------------------------ (3) a whole name or two words, no vector


def test_a_whole_name_or_two_word_match_is_kept_without_the_vector() -> None:
    #: A one-word NAME said whole is kept with no vector, and it outranks a
    #: one-word nominee of a longer name whatever their ids (the lower id,
    #: the sleeves, won the tie before 868).
    rows = [page_row("a-" + SLEEVES, "Dragon Shield sleeves"), page_row("dragons", "Dragons")]
    both = blocks.pages_on_turn(rows)
    whole = blocks.match_page_on_turn(both, DRAGON_TURN, lexicon=LEX)
    assert whole is not None and whole["id"] == "dragons"
    entries = _sleeves(vector=None)
    got = blocks.match_page_on_turn(entries, NAMED_TURN, lexicon=LEX, vector=None)
    assert got is not None and got["id"] == SLEEVES and "near" not in got["matched"]
    two = blocks.match_page_on_turn(entries, "Are dragon shields any good?",
                                    lexicon=LEX, vector=None)
    assert two is not None and two["id"] == SLEEVES


# -------------------------------- (4) a missing vector drops, delays nothing


@pytest.mark.asyncio
async def test_a_missing_vector_drops_a_one_word_nominee_and_delays_nothing(store) -> None:
    #: No turn vector (no warm route): dropped.
    brain = _brain(store, _sleeves(), None)
    ctx = brain.assembler.build(SLEEVES_TURN, session_id=SESSION, now=1.0e9)
    assert PAGE_ON_TURN_SLOT not in [s.name for s in ctx.slots]
    #: No page vector, or no turn vector: dropped, not awaited.
    assert blocks.match_page_on_turn(_sleeves(vector=None), SLEEVES_TURN, lexicon=LEX,
                                     vector=NEAR) is None
    assert blocks.match_page_on_turn(_sleeves(), SLEEVES_TURN, lexicon=LEX,
                                     vector=None) is None

    #: The warm route's embed still in flight when the prompt is built: the
    #: assembler reads no vector (a dict read) and builds at once, no page.
    entered, release = asyncio.Event(), asyncio.Event()

    class Held(Embedder):
        async def embed(self, texts, **kwargs):
            entered.set()
            await release.wait()
            return [NEAR for _ in texts]

    _warm, legs = _legs_for(store, Held())
    leg = asyncio.ensure_future(legs(SESSION, SLEEVES_TURN))
    await entered.wait()
    assert legs.vector_for(SESSION, SLEEVES_TURN) is None
    brain = _brain(store, _sleeves(), legs.vector_for)
    ctx = brain.assembler.build(SLEEVES_TURN, session_id=SESSION, now=1.0e9)
    assert PAGE_ON_TURN_SLOT not in [s.name for s in ctx.slots]
    assert not leg.done(), "the build did not wait on the embed"
    release.set()
    await leg
    #: Once the warm route has made it, the same turn reuses it: no new call.
    got = legs.vector_for(SESSION, SLEEVES_TURN)
    assert got is not None and abs(sum(a * b for a, b in zip(got, NEAR, strict=True)) - 1.0) < 1e-6
    ctx = brain.assembler.build(SLEEVES_TURN, session_id=SESSION, now=1.0e9)
    assert "Dragon Shield sleeves" in _slot(ctx, PAGE_ON_TURN_SLOT)


# ------------------------------------------ (5) the rider: the warm no-view line


@pytest.mark.asyncio
async def test_the_warm_route_carries_the_no_view_line_under_867s_rule(store) -> None:
    _seed_pages(store)
    _warm, legs = _legs_for(store, Embedder())
    lines = await legs(SESSION, "What did we decide about the kitchen shelf bracket?")
    assert lines[0].startswith("Kitchen shelf bracket"), lines
    assert lines[1] == P.NO_VIEW_INSTRUCTION, "the card with no view is marked"
    run = lc._RunLate(run_id="", session_id="", heard="")
    facts = [f"ryan · a told fact number {n} with some words in it" for n in range(30)]
    with_line = lc.LateContext._memory_text(run, "q", {"ok": True,
                                                       "memories": [*lines[:2], *facts]})
    plain = lc.LateContext._memory_text(run, "q", {"ok": True,
                                                   "memories": [lines[0], *facts]})
    #: After the cards, last; it displaces no card line of the bounded block.
    assert with_line.splitlines()[-1] == P.NO_VIEW_INSTRUCTION
    assert with_line.splitlines()[:-1] == plain.splitlines()
    #: Only where `no_view`: a page with a tested view carries its view, not it.
    page = store.get("state", f"mind.page.{SHELF}")["json"]
    page[P.FIELD] = held(brief="I think the bracket should be replaced.")
    assert W._page_item(SHELF, page, None).no_view is False
    #: In the prompt: paid for by widening and the first to yield, every other
    #: slot byte-equal with and without it, at every fill from the one where
    #: his own words and the clock fit whole (below it 866's widening for a
    #: warm view gives them room too, as it always has).
    brain = sealed_brain(store)
    floor = brain.assembler.build("ok", session_id=SESSION, now=1.0e9).tail_tokens
    seen = set()
    for budget in range(floor, floor + 400, 3):
        brain.assembler.tail_budget = budget
        a = brain.assembler.build("ok", session_id=SESSION, now=1.0e9, late=plain)
        b = brain.assembler.build("ok", session_id=SESSION, now=1.0e9, late=with_line)
        assert {s.name: s.text for s in a.slots if s.name != LATE_SLOT} == \
            {s.name: s.text for s in b.slots if s.name != LATE_SLOT}, budget
        #: Not one card word lost to it: what the block keeps without the
        #: line (`fit_tail` cuts whole words from the end) leads what it
        #: keeps with it, so the line is the first to go.
        def words(text: str) -> list[str]:
            return text.removesuffix("\u2026").split()

        kept_a, kept_b = words(_slot(a, LATE_SLOT)), words(_slot(b, LATE_SLOT))
        assert kept_b[:len(kept_a)] == kept_a, budget
        got = _slot(b, LATE_SLOT).splitlines()
        if P.NO_VIEW_INSTRUCTION in got:
            assert _slot(a, LATE_SLOT) == plain, "the cards whole before the line"
            assert got[-1] == P.NO_VIEW_INSTRUCTION, budget
            seen.add("line")
        else:
            seen.add("yielded")
    assert "line" in seen, seen
    #: (868's wiring) the prelude reads each page's own vector, one range read.
    from brain.context.prelude import page_vector_rows

    assert len(page_vector_rows(store).get(SHELF) or ()) == DIM


# ------------- (6) planning's blocker: a page carded now is drawable by day


def test_a_page_carded_now_is_drawable_by_one_word_with_no_nightly_run(tmp_path) -> None:
    """The card is written by its real writer (`page_cards.write_card`, the
    card leg); NO nightly vector job runs and no vector is seeded. The warm
    keeper, woken by the card's write, makes the page's vector by day and
    writes the `mind.page_vector.<id>` row; the re-seal carries the card to
    the assembler's list; the one-word turn then draws the page."""
    import time as _time

    from brain.context.warm_memory import MemoryLegs, WarmMemory

    from mind import curiosity, pages
    from tests.rules import pages_harness as H
    from tests.rules.test_404_what_is_on_its_mind_reaches_the_prompt import _clocked

    class Gateway:
        def __init__(self) -> None:
            self.calls: list = []

        async def embed(self, texts, **kwargs):
            self.calls.append((list(texts), kwargs.get("tags")))
            return [PAGE_VEC for _ in texts]

    with Store.open(tmp_path / "pages-868-day.db") as store:
        brain = sealed_brain(store)
        _clocked(brain)
        warm = WarmMemory(store)
        warm.attach()
        warm.load()
        who = "Allison Mercer"
        at = H.wall(store)
        H.told_fact(store, who, f"{who} is his partner", run_id="run-a")
        H.told_fact(store, who, f"{who} works at the clinic", kind="life", run_id="run-b")
        out = H.night(store, at, H.Gateway(H.card_reply(
            known=[("She is his partner", ["is his partner"]),
                   ("She works at a clinic", ["works at the clinic"])],
            missing=["when she is around"], gist=f"{who}: his partner",
            summary="His partner; she works at a clinic.", summary_from=(1, 2))))
        assert out["written"], out
        pid = pages.person_id(who)
        assert store.get("state", f"mind.page_vector.{pid}") is None, "no nightly job ran"
        #: The keeper's pass, as its wake runs it: refresh, the owed pages.
        gateway = Gateway()
        warm.refresh()
        keep = getattr(warm, "keep_pages", None)
        if keep is not None:
            asyncio.run(keep(gateway))
        warm.refresh()
        #: The re-seal that carries a card born after the seal to the list.
        curiosity.add(store, "Why is the hallway light on at noon?", now=_time.time())
        result = asyncio.run(brain.mind_reseal.tick())
        assert result and result["ran"], result
        assert pid in [e["id"] for e in brain.assembler.pages_on_turn]
        legs = MemoryLegs(warm, gateway, store=store)
        brain.assembler.turn_vector = lambda sid, text: NEAR
        brain.assembler.page_vector = getattr(legs, "page_vector", None)
        ctx = brain.assembler.build("Is Allison coming too?", session_id=SESSION, now=1.0e9)
        assert who in _slot(ctx, PAGE_ON_TURN_SLOT), "drawn on one word, by day"
        row = store.get("state", f"mind.page_vector.{pid}")["json"]
        assert row["card_at"] == pages.load_page(store, pid)["card_at"]
        assert gateway.calls and gateway.calls[0][1] == {"consumer": "pages.embed"}
