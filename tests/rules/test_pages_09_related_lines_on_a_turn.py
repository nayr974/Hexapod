"""Topic pages, landing 9: related lines on a turn.

`docs/architecture/topics-design-draft.md` 3.7 ("Related information, when
there is room") and section 5 landing 9. A wrong link in a reply steers it,
so the related lines arrive one landing after links and under the same
budget rule: only whole, only after the page's own lines, never in place of
anything already in the tail, and never a subject the robot keeps raising.

DRAFT: written on a box with no pytest; none of these arms has been run.
"""

from __future__ import annotations

import pytest
from brain.context import blocks
from brain.context.assembly import PAGE_ON_TURN_SLOT
from brain.context.prelude import prelude_for_store
from brain.store import Store

from mind import interests, pages
from tests.rules import pages_harness as H
from tests.rules.test_404_what_is_on_its_mind_reaches_the_prompt import (
    SESSION,
    sealed_brain,
)

ON_ALLISON = "Did Allison say when she is coming back?"
WHY = "the same row is filed under both"
RELATED = f"Related, {WHY}: Tofino trip: next month"


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "pages-09.db") as handle:
        yield handle


def words(text: str) -> int:
    return len(text.split())


def linked(store) -> float:
    """Allison and the Tofino trip, linked by a row they share (landing 8)."""
    at = H.wall(store)
    H.told_fact(store, "Allison", "Allison is his partner", run_id="run-a")
    seed = H.his_turn(store, "the Tofino trip is booked for next month")
    state = interests.load(store)
    interests.touch(state, "Tofino trip", source=interests.SOURCE_THEME, ref=f"turn:{seed}",
                    now=at)
    interests.save(store, state, now=at)
    H.told_fact(store, "Ryan", "Ryan and Allison are going on the Tofino trip in May",
                kind="event", run_id="run-both")

    def reply(messages):
        if "Page: Allison" in messages[-1]["content"]:
            return H.card_reply(known=[("She is his partner", ["is his partner"])],
                                gist="Allison: his partner", summary="His partner.")(messages)
        return H.card_reply(known=[("The Tofino trip is booked", ["is booked"])],
                            gist="Tofino trip: next month", summary="A trip.")(messages)

    H.night(store, at, H.Gateway(reply, reply))
    H.run_pages(store, at)
    assert pages.load_page(store, "allison")["related"], "the fixture did not link them"
    return at


def entry(related=(), **short) -> dict:
    base = {"summary": "His partner.", "known": ("She is his partner (told)",), "missing": ""}
    return {"id": "allison", "name": "Allison", "names": ("Allison",),
            "short": {**base, **short}, "related": tuple(related)}


def slot(ctx, name: str) -> str:
    return next((s.text for s in ctx.slots if s.name == name), "")


# ------------------------------------------------------------------ pure


def test_the_two_strongest_links_in_the_nights_order() -> None:
    page = {"related": [{"to": "a", "why": "why a", "gist": "A: one"},
                        {"to": "b", "why": "why b", "gist": "B: two"},
                        {"to": "c", "why": "why c", "gist": "C: three"},
                        {"to": "d", "why": "", "gist": "D: no reason"}]}

    assert blocks.page_related_lines(page) == ("Related, why a: A: one",
                                               "Related, why b: B: two")
    assert blocks.page_related_lines(page, raised=["a"]) == ("Related, why b: B: two",
                                                             "Related, why c: C: three")
    assert blocks.page_related_lines({"related": [page["related"][3]]}) == ()
    assert blocks.page_related_lines({}) == ()


def test_related_lines_appear_only_when_their_whole_size_fits() -> None:
    """Whole lines, after ALL of the page's own, yielding last first."""
    one, two = "Related, their plans: Tofino trip: next month", "Related, work: his job: busy"
    it = entry(related=(one, two))
    own = ["## What I know about Allison", "His partner.", "- She is his partner (told)"]
    full = [*own, one, two]
    seen = set()
    for room in range(0, words("\n".join(full)) + 4):
        section = blocks.render_page_on_turn(it, room=room, count_tokens=words)
        lines = section.splitlines()
        assert lines == full[:len(lines)], f"not a whole prefix at room {room}"
        assert words(section) <= room or section == ""
        assert len(lines) != 1, "never the header alone"
        if any(x.startswith("Related") for x in lines):
            assert lines[:len(own)] == own, "never without the page's own lines"
        seen.add(len(lines))
    assert seen == {0, 2, 3, 4, 5}


def test_a_page_with_no_line_of_its_own_carries_no_related_line() -> None:
    bare = entry(related=("Related, x: y",), summary="", known=())

    assert blocks.render_page_on_turn(bare, room=500, count_tokens=words) == ""


# ----------------------------------------------------------- on a real turn


def test_a_turn_on_allison_carries_the_related_line_after_her_own(store) -> None:
    linked(store)
    brain = sealed_brain(store)

    ctx = brain.assembler.build(ON_ALLISON, session_id=SESSION)

    lines = slot(ctx, PAGE_ON_TURN_SLOT).splitlines()
    assert lines[0] == "## What I know about Allison"
    assert lines[-1] == RELATED and lines.index(RELATED) >= 2
    assert sum(1 for x in lines if x.startswith("Related, ")) == 1


def test_a_related_line_never_takes_the_place_of_anything_in_the_tail(store) -> None:
    """With recall in the tail and the budget swept, every other slot --
    recall among them -- is byte-equal with pages on and off, and the
    related line is the first thing to yield."""
    linked(store)
    brain = sealed_brain(store)
    held = brain.assembler.pages_on_turn
    recall = "## Recall\n- he said the ferry leaves at nine\n--- end recall ---"
    brain.assembler.pages_on_turn = ()
    floor = brain.assembler.build(ON_ALLISON, session_id=SESSION, recall=recall,
                                  now=1.0e9).tail_tokens
    with_related = without = 0
    for budget in range(floor, floor + 60):
        brain.assembler.tail_budget = budget
        brain.assembler.pages_on_turn = ()
        off = brain.assembler.build(ON_ALLISON, session_id=SESSION, recall=recall, now=1.0e9)
        brain.assembler.pages_on_turn = held
        on = brain.assembler.build(ON_ALLISON, session_id=SESSION, recall=recall, now=1.0e9)

        assert {s.name: s.text for s in on.slots if s.name != PAGE_ON_TURN_SLOT} \
            == {s.name: s.text for s in off.slots}, f"a slot moved at budget {budget}"
        assert slot(on, "recall") == slot(off, "recall") != ""
        section = slot(on, PAGE_ON_TURN_SLOT)
        if RELATED in section:
            with_related += 1
            assert section.splitlines()[-1] == RELATED
        elif section:
            without += 1
    assert with_related and without, "the sweep never saw the related line yield"


def test_a_linked_page_the_robot_keeps_raising_is_left_out(store) -> None:
    """Brief 500's pressure, read when the prelude is built: a subject it has
    lately raised unprompted is not offered again as background."""
    linked(store)
    fresh = prelude_for_store(store, None)
    assert [e["related"] for e in fresh.pages_on_turn if e["id"] == "allison"] == [(RELATED,)]

    store.append("turns", {"session_id": SESSION, "role": "user", "source": "voice",
                           "text": "It is raining again this afternoon.", "run_id": "r0"},
                 writer="test")
    store.append("turns", {"session_id": SESSION, "role": "assistant",
                           "text": "How is the Tofino trip planning going?", "run_id": "r0"},
                 writer="test")
    after = prelude_for_store(store, None)

    assert [e["related"] for e in after.pages_on_turn if e["id"] == "allison"] == [()]
    brain = sealed_brain(store)
    section = slot(brain.assembler.build(ON_ALLISON, session_id=SESSION), PAGE_ON_TURN_SLOT)
    assert section and "Related, " not in section, "her own lines still arrive"
