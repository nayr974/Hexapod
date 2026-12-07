"""BRIEF 876 (personality.md 5.3): a held view rides whole, and is named.

Live 2026-12-07 17:06:25Z (turn 55899, run rdbbe06d08704): his "Yeah, yeah,
I've got a whole list of transcription errors for your name." matched the
page `transcription-errors`, whose position was held, and the turn's row
said `pages_rode ["transcription-errors"]`, `views_rode []`. The rebuild from
the store found the entry carried its view and the line was rendered; the
prompt as sent (the `turn_request` row's tail) held the section cut to its
header and half a summary, ending in "...": the late tail was added AFTER the
section was sized and `fit_tail` paid for it by word-trimming the section,
view line and all. So `views_rode` was right that no view rode.

The three: the rebuilt turn carries the view whole and names its page; a
position held after the prelude was built rides on the next turn without a
restart; a view whose line the renderer no longer matches by text is still
named, by page id at render.
"""

from __future__ import annotations

import asyncio

import pytest
from brain.context import blocks
from brain.context.assembly import LATE_SLOT, PAGE_ON_TURN_SLOT
from brain.store import Store
from brain.turn import late_context as lc

from mind import position as P
from tests.rules.live_state import no_live_state_dir  # noqa: F401
from tests.rules.test_404_what_is_on_its_mind_reaches_the_prompt import (
    SESSION,
    _clocked,
    sealed_brain,
)
from tests.rules.test_866_a_tested_view_rides_with_its_page import (
    BRIEF,
    ON_PUMPS,
    held,
    page_row,
    ride,
    slot,
)

TE = "transcription-errors"
#: 55899's words, card and view, as the store held them at 17:06Z.
TURN = "Yeah, yeah, I've got a whole list of transcription errors for your name."
TE_BRIEF = ("Transcription errors aren't one bug but distinct classes: vocab gaps, "
            "silence hallucinations, and role misreads. I hold this because the causes "
            "are structurally different, not just noise.")
TE_SUMMARY = ("Ryan confirmed 'butter bot' was a mistranslation for 'butter but' and "
              "jokingly threatened to install more errors. I hypothesize failures "
              "involving proper noun substitution and invented sentences from silent "
              "audio, though these remain unverified.")
RECALL = "\n".join([
    "## Recall",
    "- 2026-12-07 10:05 · Ryan · Is a transcription error for your name Reachy?",
    "- 2026-12-04 13:46 · Reachy (own note, not speech) · Asked about the crispy bit.",
    "- 2026-11-30 12:47 · Ryan · I'll install more transcription errors in you.",
    "--- end recall ---"])
LATE_LINES = [
    "ryan · Ryan's favourite name contender for Reachy is \"Enby\" — \"Envy\" was a "
    "transcription error, not his word.",
    "reachy · my guess, not confirmed · The search for MH370 resumed on December 6, "
    "2026, twelve years after the plane vanished with 239 people aboard; Ocean "
    "Infinity is on a no-find-no-fee deal worth $70 million with about 2,868 square "
    "miles left to scan."]


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "views-876.db") as handle:
        yield handle


def _te_row(position=None) -> dict:
    row = page_row(TE, "transcription_errors", position)
    row["short"] = {"summary": TE_SUMMARY,
                    "known": ["Ryan confirmed 'butter bot' was a mistranslation for "
                              "'butter but'. (he told me)"],
                    "missing": ""}
    return row


def _late() -> str:
    return lc.LateContext._memory_text(lc._RunLate(run_id="", session_id="", heard=""),
                                       "Reachy", {"ok": True, "memories": LATE_LINES})


def test_the_rebuilt_55899_turn_carries_its_view_whole_and_names_its_page(store) -> None:
    brain = sealed_brain(store)
    brain.assembler.pages_on_turn = blocks.pages_on_turn([_te_row(held(brief=TE_BRIEF))])
    late = _late()
    assert late
    #: Every fill level, from a tail the section only just fits (before the
    #: late tail came) to one with room for all of it: the late tail never
    #: cuts the section it was added after.
    floor = brain.assembler.build(TURN, session_id=SESSION, now=1.0e9,
                                  recall=RECALL).tail_tokens
    rode = 0
    for budget in range(max(1, floor - 60), floor + 120):
        brain.assembler.tail_budget = budget
        ctx = brain.assembler.build(TURN, session_id=SESSION, now=1.0e9,
                                    recall=RECALL, late=late)
        section = slot(ctx, PAGE_ON_TURN_SLOT)
        if not section:
            assert TE not in ctx.views_rode, budget
            continue
        assert PAGE_ON_TURN_SLOT not in ctx.truncated, (budget, section)
        assert ride(TE_BRIEF) in section.splitlines(), (budget, section)
        assert ride(TE_BRIEF) in ctx.messages[-1]["content"], budget
        assert ctx.views_rode == (TE,), (budget, ctx.views_rode)
        assert ctx.pages_rode == (TE,)
        assert slot(ctx, LATE_SLOT), "the late tail still rides"
        rode += 1
    assert rode, "the section rode at some fill level"


def test_a_position_held_after_the_prelude_rides_on_the_next_turn(store) -> None:
    store.set("state", f"mind.page.{TE}", {"json": _te_row()}, writer="test-876")
    brain = sealed_brain(store)
    _clocked(brain)
    entry = next(e for e in brain.assembler.pages_on_turn if e["id"] == TE)
    assert entry["view"] == "", "built before any position"
    brain.mind_reseal.dirty = False
    #: The position pass's own write, after the prelude was built.
    assert P.record(store, TE, now=1.0e9, what="formed", position=held(brief=TE_BRIEF))
    assert brain.mind_reseal.dirty, "a written view owes the off-turn re-seal"
    result = asyncio.run(brain.mind_reseal.tick())
    assert result is not None and not result.get("held"), result
    ctx = brain.assembler.build(TURN, session_id=SESSION, now=1.0e9)
    assert ride(TE_BRIEF) in slot(ctx, PAGE_ON_TURN_SLOT).splitlines()
    assert ctx.views_rode == (TE,)


def test_a_view_whose_line_the_map_no_longer_holds_is_still_named(store) -> None:
    brain = sealed_brain(store)
    brain.assembler.pages_on_turn = blocks.pages_on_turn(
        [page_row("heat-pumps", "Heat pumps", held())])
    #: The rendered line no longer matches `ride_line`'s map (evicted, or the
    #: line re-cut by the renderer): the name is the page's, taken at render.
    #: (877: there is no such map any more; the id rides from render.)
    ctx = brain.assembler.build(ON_PUMPS, session_id=SESSION, now=1.0e9)
    assert ride(BRIEF) in slot(ctx, PAGE_ON_TURN_SLOT).splitlines()
    assert ctx.views_rode == ("heat-pumps",)
    #: A card with no view names nothing.
    brain.assembler.pages_on_turn = blocks.pages_on_turn(
        [page_row("heat-pumps", "Heat pumps")])
    ctx = brain.assembler.build(ON_PUMPS, session_id=SESSION, now=1.0e9)
    assert slot(ctx, PAGE_ON_TURN_SLOT) and ctx.views_rode == ()
