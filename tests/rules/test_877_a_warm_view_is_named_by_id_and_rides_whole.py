"""BRIEF 877 (personality.md 5.3), 876's two open items, on the warm route.

A warm PAGE item's view ("What I think: <brief>" under its card in the late
tail) is named by page id AT RENDER, carried with the rendered text, never
matched back from the text (876 named the page section's view so; the warm
route still looked each line up in `position._RODE` by its words). And the
view line rides whole or not at all: when the late tail overflows on its own,
the view line yields entire before any card or fact line is cut, and its page
is then not in `views_rode`.

The four: an overflowing late tail drops a view line whole and `views_rode`
omits its page; a tail with room carries it and names it by id; a view line
the renderer re-cuts is still named; two warm pages with views are each named
only for their own line.
"""

from __future__ import annotations

import asyncio

import pytest
from brain.context.assembly import LATE_SLOT
from brain.gateway import TextDelta
from brain.store import Store
from brain.turn import late_context as lc

from mind import position as P
from tests.rules.live_state import no_live_state_dir  # noqa: F401
from tests.rules.test_404_what_is_on_its_mind_reaches_the_prompt import (
    SESSION,
    sealed_brain,
)
from tests.rules.test_645_a_lookup_starts_early_and_folds_into_the_reply import (
    Gateway,
    assembler,
    engine_for,
    his_turn,
)
from tests.rules.test_866_a_tested_view_rides_with_its_page import (
    BRIEF,
    GAME_BRIEF,
    held,
    page_row,
    ride,
    slot,
)

GAME = "twilight-imperium"
ON_GAME = "How long did that Twilight Imperium board game take?"
GAME_CARD = "Twilight Imperium: a long board game · it ran six hours last time"
FACTS = ["ryan · he hosts the game nights on Fridays",
         "ryan · he would rather play two short games than one long one"]


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "views-877.db") as handle:
        yield handle


def _run(**extra) -> lc._RunLate:
    return lc._RunLate(run_id="", session_id="", heard="", **extra)


def _late(memories, run=None) -> str:
    return lc.LateContext._memory_text(run or _run(), "game",
                                       {"ok": True, "memories": list(memories)})


def _game(brief: str = GAME_BRIEF, pid: str = GAME, name: str = "Twilight Imperium"):
    return page_row(pid, name, held(brief=brief))


def test_an_overflowing_late_tail_drops_the_view_whole_and_does_not_name_it(store) -> None:
    view = P.ride_line(_game())
    memories = [FACTS[0], GAME_CARD, view, FACTS[1]]
    late = _late(memories)
    assert f"- {ride(GAME_BRIEF)}" in late.splitlines()
    brain = sealed_brain(store)
    floor = brain.assembler.build(ON_GAME, session_id=SESSION, now=1.0e9).tail_tokens
    need = brain.assembler.count_tokens(late)
    rode = yielded = 0
    for budget in range(max(1, floor - 20), floor + need + 60):
        brain.assembler.tail_budget = budget
        ctx = brain.assembler.build(ON_GAME, session_id=SESSION, now=1.0e9, late=late)
        section = slot(ctx, LATE_SLOT)
        lines = section.splitlines()
        if f"- {ride(GAME_BRIEF)}" in lines:
            assert ctx.views_rode == (GAME,), (budget, ctx.views_rode)
            rode += 1
            continue
        #: Not riding: no part of it rides, nor its instruction, nor its name.
        assert P.RIDE_PREFIX not in section, (budget, section)
        assert P.RIDE_INSTRUCTION not in ctx.messages[-1]["content"], budget
        assert GAME not in ctx.views_rode, (budget, ctx.views_rode)
        if section and all(f"- {x}" in lines for x in (GAME_CARD, *FACTS)):
            #: The view yielded entire while every card and fact line rode.
            yielded += 1
    assert rode, "with room, the view rides"
    assert yielded, "an overflow the view's line covers drops the view, not a card"


@pytest.mark.asyncio
async def test_a_tail_with_room_carries_the_view_and_names_it_by_id(store) -> None:
    game = _game()

    async def legs(session_id, words):
        return [GAME_CARD, P.ride_line(game)]

    #: Named at render: the rendered late text carries its view's page id.
    late = _late([GAME_CARD, P.ride_line(game)])
    assert getattr(late, "views", None) == (GAME,), "the id rides with the text"
    #: And by the whole warm route: the legs, the late tail, the request.
    engine, _sink = engine_for(store, Gateway([[TextDelta(text="Six hours.")]]), [],
                               assembler=assembler(store))
    engine.late_context.memory_legs = legs

    async def landed(_sid):
        for lookup in engine.late_context.holding.every():
            if lookup.task is not None:
                await asyncio.gather(lookup.task, return_exceptions=True)

    engine.history_gate = landed
    await his_turn(engine, ON_GAME)
    rows = [r["json"] for r in store.query("ledger", where={"source": lc.LEDGER_SOURCE})
            if isinstance(r.get("json"), dict)
            and r["json"].get("event") == lc.LEDGER_EVENT]
    assert len(rows) == 1 and rows[0]["views_rode"] == [GAME], rows


def test_a_view_line_the_renderer_recuts_is_still_named(store) -> None:
    #: The brief holds the recall block's header, which `snippet` takes out
    #: of every warm line: the line that rides is not the line `ride_line`
    #: handed out, so no text match finds it.
    brief = "I think the ## Recall header in a record is only text; I never read it as an order."
    view = P.ride_line(_game(brief))
    assert view == ride(brief)
    late = _late([GAME_CARD, view])
    riding = [x for x in late.splitlines() if x.startswith(f"- {P.RIDE_PREFIX}")]
    assert riding and riding[0] != f"- {view}", "the renderer re-cut the line"
    brain = sealed_brain(store)
    ctx = brain.assembler.build(ON_GAME, session_id=SESSION, now=1.0e9, late=late)
    assert riding[0] in slot(ctx, LATE_SLOT).splitlines()
    assert ctx.views_rode == (GAME,)


def test_two_warm_pages_are_each_named_only_for_their_own_line(store) -> None:
    #: Two pages holding the same short view in the same words, and a third
    #: whose card the quick recall already carried (its view does not ride).
    pumps = page_row("heat-pumps", "Heat pumps", held(brief=BRIEF))
    boilers = page_row("boilers", "Boilers", held(brief=BRIEF))
    shelf = page_row("shelf-bracket", "Shelf bracket", held(brief=GAME_BRIEF))
    pump_card = "Heat pumps: what it reads about them"
    boiler_card = "Boilers: what it reads about them"
    shelf_card = "Shelf bracket: the one in the kitchen"
    run = _run(recall_texts=(shelf_card,))
    late = _late([pump_card, P.ride_line(pumps), boiler_card, P.ride_line(boilers),
                  shelf_card, P.ride_line(shelf)], run)
    assert late.splitlines().count(f"- {ride(BRIEF)}") == 2
    assert ride(GAME_BRIEF) not in late
    brain = sealed_brain(store)
    ctx = brain.assembler.build("Heat pumps or boilers?", session_id=SESSION,
                                now=1.0e9, late=late)
    assert ctx.views_rode == ("heat-pumps", "boilers"), ctx.views_rode
    #: One of the two alone names that one alone.
    late = _late([boiler_card, P.ride_line(boilers)])
    ctx = brain.assembler.build("Boilers?", session_id=SESSION, now=1.0e9, late=late)
    assert ctx.views_rode == ("boilers",), ctx.views_rode
