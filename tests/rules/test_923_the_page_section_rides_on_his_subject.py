"""BRIEF 923 (personality.md 7.1, 7.2): the page section rides when his turn
is on its subject.

Live: from 876's publish (12-07 17:38:28Z) to the 12-09 export, 2 of 324
turns of his drew a page section, against 7 of 119 on 12-07 before it (868:
774 of 2,241). Nine of them matched a viewed page's name and none rode. The
cause: 876 sized the section into the tail's room less the late tail's plain
part, and a tail with memory in hand has none left, so `render_page_on_turn`
had no room for the page's first line and nothing rode.

The fixtures below are synthesized to the same matcher hits on the same page
names (none of them is his words).
"""

from __future__ import annotations

import pytest
from brain.context import blocks
from brain.context.assembly import LATE_SLOT, PAGE_ON_TURN_SLOT
from brain.store import Store
from brain.turn import late_context as lc

from mind import agenda, prices
from mind import position as P
from tests.rules.live_state import no_live_state_dir  # noqa: F401
from tests.rules.test_404_what_is_on_its_mind_reaches_the_prompt import (
    SESSION,
    sealed_brain,
)
from tests.rules.test_866_a_tested_view_rides_with_its_page import (
    held,
    page_row,
    ride,
    slot,
)
from tests.rules.test_876_a_view_rides_whole_and_is_named import RECALL, _late

#: The six viewed pages and nine turns on them (synthesized).
PAGES = {
    "cucumber-and-blue-cheese-dressing": "Cucumber and blue cheese dressing",
    "3d-printing": "3D Printing",
    "slay-the-spire": "Slay the Spire",
    "gta-vi": "GTA VI",
    "new-name": "New name",
    "runa": "Runa",
}
TURNS = [
    ("cucumber-and-blue-cheese-dressing",
     "I made the cucumber and blue cheese dressing again tonight."),
    ("3d-printing", "The 3D printing job failed halfway through the night."),
    ("3d-printing", "Do you know much about 3D printing with different filaments?"),
    ("slay-the-spire", "I think I'll play some Slay the Spire after dinner."),
    ("slay-the-spire", "Slay the Spire got a new character this week."),
    ("gta-vi", "They pushed GTA VI back again."),
    ("new-name", "Have you thought any more about a new name for yourself?"),
    ("runa", "Runa came by earlier today."),
    ("runa", "What do you remember about Runa?"),
]
NOW = 1.0e9
#: The section's own room (923), read so the test fails on its assertion.
ROOM = getattr(blocks, "PAGE_ON_TURN_ROOM_TOKENS", 240)
#: The decline reasons, read the same way.
NO_ROOM = getattr(blocks, "PAGE_NO_ROOM", "no_room")
STALE = getattr(blocks, "PAGE_STALE_LIST", "stale_list")
NOT_SUBJECT = getattr(blocks, "PAGE_NOT_SUBJECT", "not_subject")


def brief_of(pid: str) -> str:
    return f"I think {PAGES[pid]} is worth the time; I keep coming back to it."


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "pages-923.db") as handle:
        yield handle


def matched_of(ctx) -> tuple:
    return tuple(getattr(ctx, "pages_matched", ()) or ())


def _viewed() -> tuple:
    return blocks.pages_on_turn([page_row(pid, name, held(brief=brief_of(pid)))
                                 for pid, name in PAGES.items()])


def _full(brain, words: str, late: str) -> None:
    """The tail exactly full with today's late tail and no page section."""
    brain.assembler.pages_on_turn = ()
    brain.assembler.tail_budget = 10_000
    floor = brain.assembler.build(words, session_id=SESSION, now=NOW, recall=RECALL,
                                  late=late).tail_tokens
    brain.assembler.tail_budget = floor


def test_the_nine_turns_each_ride_their_page_and_its_view_with_todays_late_tail(
        store) -> None:
    brain = sealed_brain(store)
    late = _late()
    viewed = _viewed()
    for pid, words in TURNS:
        assert blocks.match_page_on_turn(viewed, words)["id"] == pid, words
        _full(brain, words, late)
        brain.assembler.pages_on_turn = viewed
        ctx = brain.assembler.build(words, session_id=SESSION, now=NOW, recall=RECALL,
                                    late=late)
        assert ctx.pages_rode == (pid,), (words, ctx.pages_rode,
                                          getattr(ctx, "pages_matched", None))
        assert ride(brief_of(pid)) in slot(ctx, PAGE_ON_TURN_SLOT).splitlines(), words
        assert ctx.views_rode == (pid,), words
        assert slot(ctx, LATE_SLOT), "the late tail still rides"


def test_a_turn_with_a_full_late_tail_still_carries_the_page_section_whole(store) -> None:
    brain = sealed_brain(store)
    pid, words = TURNS[3]
    lines = [f"ryan · Slay the Spire note {n}: a long remembered line about a run "
             "that went badly at the third act boss." for n in range(40)]
    late = lc.LateContext._memory_text(lc._RunLate(run_id="", session_id="", heard=""),
                                       "Reachy", {"ok": True, "memories": lines})
    viewed = _viewed()
    whole = blocks.render_page_on_turn(next(e for e in viewed if e["id"] == pid),
                                       room=ROOM)
    assert ride(brief_of(pid)) in whole.splitlines()
    brain.assembler.pages_on_turn = viewed
    for budget in (40, 60, 80):
        brain.assembler.tail_budget = budget
        ctx = brain.assembler.build(words, session_id=SESSION, now=NOW, recall=RECALL,
                                    late=late)
        assert LATE_SLOT in ctx.truncated, "the late tail overflows"
        assert slot(ctx, PAGE_ON_TURN_SLOT) == whole, budget
        assert PAGE_ON_TURN_SLOT not in ctx.truncated, budget
        #: Every other slot is as it is with pages off: the section is paid
        #: for by widening, never by another slot.
        brain.assembler.pages_on_turn = ()
        off = brain.assembler.build(words, session_id=SESSION, now=NOW, recall=RECALL,
                                    late=late)
        brain.assembler.pages_on_turn = viewed
        assert {s.name: s.text for s in ctx.slots if s.name != PAGE_ON_TURN_SLOT} == \
            {s.name: s.text for s in off.slots if s.name != PAGE_ON_TURN_SLOT}, budget


def test_a_matched_page_that_does_not_ride_writes_its_reason(store) -> None:
    brain = sealed_brain(store)
    #: Not his turn's subject: "Spire" matches on one word, Slay the Spire on three.
    spire = page_row("spire", "Spire")
    #: No room: a card whose first line its own room cannot hold.
    huge = page_row("gta-vi", "GTA VI")
    huge["short"]["summary"] = "GTA VI " + "and the long trailer " * 200
    brain.assembler.pages_on_turn = blocks.pages_on_turn(
        [page_row("slay-the-spire", "Slay the Spire"), spire, huge])
    ctx = brain.assembler.build(TURNS[3][1], session_id=SESSION, now=NOW)
    got = {m["page"]: (m["rode"], m["reason"]) for m in matched_of(ctx)}
    assert got == {"slay-the-spire": (True, None),
                   "spire": (False, NOT_SUBJECT)}, got
    ctx = brain.assembler.build(TURNS[5][1], session_id=SESSION, now=NOW)
    assert [(m["page"], m["rode"], m["reason"]) for m in matched_of(ctx)] == \
        [("gta-vi", False, NO_ROOM)]
    assert slot(ctx, PAGE_ON_TURN_SLOT) == ""
    #: A stale list: the page was written after the list was built.
    getattr(brain.assembler, "note_page_written", lambda *a: None)("state", "mind.page.runa")
    ctx = brain.assembler.build(TURNS[7][1], session_id=SESSION, now=NOW)
    assert [(m["page"], m["reason"]) for m in matched_of(ctx)] == \
        [("runa", STALE)]
    #: Its own line: his answer to a line not on the page.
    every = getattr(blocks, "matches_on_turn", lambda *a, **k: [])
    matched = every(blocks.pages_on_turn([spire]), TURNS[3][1], line="Did you eat dinner yet?")
    assert [m["id"] for m in matched if m.get("own_line_off")] == ["spire"]
    assert blocks.match_page_on_turn(blocks.pages_on_turn([spire]), TURNS[3][1],
                                     line="Did you eat dinner yet?") is None


@pytest.mark.asyncio
async def test_the_late_context_row_carries_pages_matched(store) -> None:
    from tests.rules.test_o2_views_rode_on_the_turn_row import _turn

    row = await _turn(store, TURNS[3][1], page_row("slay-the-spire", "Slay the Spire"),
                      page_row("spire", "Spire"))
    assert row.get("pages_matched") == [
        {"page": "slay-the-spire", "rode": True, "reason": None},
        {"page": "spire", "rode": False, "reason": NOT_SUBJECT}]


def test_a_view_formed_today_clears_a_quiet_floor_and_one_two_weeks_old_does_not(
        store) -> None:
    from brain.social import moment

    from tests.rules.test_867_it_tells_its_views_and_where_it_has_none import _held

    #: A quiet moment's floor: a remark's rung (5.0) and the said-pressure's
    #: tail; the floors read live ran about 6 to 11.
    quiet = moment.RUNG_COST[4] + 1.0
    page, at = _held(store)
    key = f"{P.TELL_PREFIX}{page['id']}"
    today = {i.store_key: i for i in P.agenda_items(store, now=at + 600.0)}[key]
    old = {i.store_key: i for i in P.agenda_items(store, now=at + 14 * 86400.0)}[key]
    priced_today, _ = agenda.priced(today, {}, dict(prices.DEFAULTS))
    priced_old, _ = agenda.priced(old, {}, dict(prices.DEFAULTS))
    assert priced_today > quiet, (priced_today, today.why)
    assert priced_old < quiet, (priced_old, old.why)
    #: Its base is the console's `price.base.position`, level with an interest's.
    half, terms = agenda.priced(today, {}, {**prices.DEFAULTS, "price.base.position": 4.0})
    assert half == pytest.approx(priced_today / 2) and terms.get("base_scale") == 0.5
    position = prices.BY_NAME.get("price.base.position")
    assert position is not None and \
        position.default == prices.BY_NAME["price.base.interest"].default
