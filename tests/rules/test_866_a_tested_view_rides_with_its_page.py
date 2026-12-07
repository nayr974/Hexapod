"""BRIEF 866 (decision 374): a tested view rides with its page, in a short form.

personality.md 5.3 (the position paragraph) and 7.2; the reasoned-opinions
design, section 5, the "his turn is on the subject" row. His words: "it needs
an automatic part, we may need to save a shorter opinion to serve to the
context versus a deeper lookup".

THE SHORT FORM: the FORM call writes `brief` (at most 240 characters, stored
whole); a TEST that revises the claim rewrites it in the same call. THE
AUTOMATIC PART: wherever a page's card already rides into a reply's prompt
(the turn's page section, `blocks.render_page_on_turn`; the warm memory's PAGE
item, `warm_memory.WarmMemory.search` into `late_context`), a page holding a
TESTED position carries "What I think: <brief>" beside its card, paid for by
widening that item's budget, with ONE instruction per prompt. THE DEEP FORM
(`recall_lines`) is unchanged. No model is called: the two position calls are
scripted.
"""

from __future__ import annotations

import asyncio
from typing import Any

import pytest
from brain.context import blocks
from brain.context import warm_memory as W
from brain.context.assembly import LATE_SLOT, PAGE_ON_TURN_SLOT
from brain.store import Store
from brain.turn import late_context as lc

from mind import pages
from mind import position as P
from tests.rules import pages_harness as H
from tests.rules.live_state import no_live_state_dir  # noqa: F401
from tests.rules.test_404_what_is_on_its_mind_reaches_the_prompt import (
    SESSION,
    sealed_brain,
)
from tests.rules.test_762_a_position_on_a_page import Script, _form, _run, _turn, _two_hosts
from tests.rules.test_799_recall_in_the_first_request import (
    GAME,
    PAGES,
    SHELF,
    Embedder,
    _legs_for,
    _seed_pages,
)

BRIEF = ("I think heat pumps are worth it in a cold climate: the measured COP stays "
         "above two at minus fifteen.")
SHELF_BRIEF = "I think the bracket should be replaced, not re-glued: the wood is split."
GAME_BRIEF = "I think six hours is too long for a game night; a shorter scenario plays better."
ON_PUMPS = "What do you make of heat pumps for this house?"
ON_WEATHER = "It looks like rain again this afternoon."


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "pages-866.db") as handle:
        yield handle


@pytest.fixture(autouse=True)
def _fresh():
    P.forget_want()
    P._RUNNING.clear()
    P._BACKOFF.clear()
    yield
    P.forget_want()
    P._RUNNING.clear()
    P._BACKOFF.clear()


def held(state: str = P.HELD, brief: str = BRIEF, **extra: Any) -> dict[str, Any]:
    out = {"claim": _form()["claim"], "state": state,
           "reasons": [{"text": "they keep working in deep cold", "refs": ["x"]},
                       {"text": "the bills came down", "refs": ["y"]}],
           "against": {"text": "critics say they struggle", "sources": []},
           "would_change": "a study of real bills at minus twenty-five", **extra}
    if brief:
        out["brief"] = brief
    return out


def page_row(pid: str, name: str, position: dict[str, Any] | None = None) -> dict:
    """A carded page for the pure renderers (`pages.empty_page`'s shape)."""
    row = pages.empty_page(pid, name=name)
    row.update({"gist": f"{name}: something it reads about", "status": "active",
                "charge": 0.2, "card_at": "set", "rev": 1,
                "known": [{"id": "k1", "text": "a line", "refs": ["t1"],
                           "standing": pages.TOLD, "confirmed": True}],
                "short": {"summary": f"About {name}.", "known": ["a line (told)"],
                          "missing": "what it costs to run"}})
    if position is not None:
        row[P.FIELD] = position
    return row


def slot(ctx, name: str) -> str:
    return next((s.text for s in ctx.slots if s.name == name), "")


def ride(brief: str) -> str:
    return f"{P.RIDE_PREFIX}{brief}"


# ------------------------------------------------------------ the short form


def test_the_form_call_writes_a_brief_and_it_is_stored_whole(store) -> None:
    assert "brief" in P.FORM_SCHEMA["required"]
    assert "brief" in P.TEST_SCHEMA["properties"]
    assert "240" in P.FORM_SYSTEM
    page, _ = _two_hosts(store)
    _run(store, page["id"], Script(form={**_form(), "brief": BRIEF}))
    got = pages.load_page(store, page["id"])[P.FIELD]
    assert got["state"] == P.HELD
    assert got["brief"] == BRIEF, "stored whole"


def test_a_brief_over_240_is_refused_and_the_position_stored_without_it_rides_nothing(
        store) -> None:
    long = ("I think " + "x" * 240)[:241]
    assert len(long) == 241
    exact = ("I think " + "y" * 240)[:240]
    rows = [{"token": "r1", "ref": "a", "hosts": ["a.example.com"]},
            {"token": "r2", "ref": "b", "hosts": ["b.example.org"]}]
    reply = {**_form(), "brief": long}
    got, why = P.read_form(reply, rows, [])
    assert got is not None and why == "", "the position itself is kept"
    assert "brief" not in got
    assert P.read_form({**_form(), "brief": exact}, rows, [])[0]["brief"] == exact
    assert P.ride_line(page_row("p", "Heat pumps", {**got, "state": P.HELD})) == ""
    #: A stored over-long brief (written by any route) rides nothing either.
    assert P.ride_line(page_row("p", "Heat pumps", held(brief=long))) == ""
    assert P.ride_line(page_row("p", "Heat pumps", held(brief=exact))) == ride(exact)


def test_a_test_that_revises_the_claim_rewrites_the_brief_in_the_same_call(store) -> None:
    page, at = _two_hosts(store)
    #: Formed earlier, untested, with its brief; a newer row and an argument since.
    formed = {**held(state=P.UNTESTED), "call": "pos-866", "at": round(at - 100.0, 3),
              "offered": [], "history": []}
    assert P.record(store, page["id"], now=at - 100.0, what="formed", position=formed)
    _turn(store, pages.load_page(store, page["id"]), "the bills went up here", at=at)
    from tests.rules.test_762_a_position_on_a_page import _finding

    _finding(store, pages.load_page(store, page["id"]),
             "A newer study found bills rose after the switch.",
             "https://newer.example.net/s", at=at)
    new = "I now think heat pumps pay only with cheap power: the newer study saw bills rise."
    moved = {"arguments": [{"n": 1, "verdict": P.MOVED, "defeats": 2, "stands": 0,
                            "evidence": ["n1"], "why": "the newer study"}],
             "claim": "I now think heat pumps pay only where power is cheap.", "brief": new}
    script = Script(test=moved)
    out = _run(store, page["id"], script)
    assert out["outcome"] == P.REVISED, out
    assert [c["name"] for c in script.calls] == ["position_test"], "the same call"
    got = pages.load_page(store, page["id"])[P.FIELD]
    assert got["brief"] == new
    #: A held test leaves the brief as it was.
    kept = {**moved, "arguments": [{**moved["arguments"][0], "verdict": P.OUTWEIGHED,
                                    "stands": 1}], "brief": "something else"}
    assert P.read_brief(kept["brief"]) == "something else"


# ----------------------------------------------------- the page on the turn


def _brain_with(store, *rows: dict):
    brain = sealed_brain(store)
    brain.assembler.pages_on_turn = blocks.pages_on_turn(list(rows))
    return brain


def test_a_tested_page_on_the_turn_carries_its_view_and_every_card_line_it_had(
        store) -> None:
    with_view = _brain_with(store, page_row("heat-pumps", "Heat pumps", held()))
    on = with_view.assembler.build(ON_PUMPS, session_id=SESSION, now=1.0e9)
    plain = _brain_with(store, page_row("heat-pumps", "Heat pumps"))
    off = plain.assembler.build(ON_PUMPS, session_id=SESSION, now=1.0e9)
    section, before = slot(on, PAGE_ON_TURN_SLOT), slot(off, PAGE_ON_TURN_SLOT)
    assert before, "the card rides without a view"
    #: BRIEF 867 (b): the plain card carries the no-view line instead.
    assert P.NO_VIEW_INSTRUCTION in before.splitlines()
    for line in before.splitlines():
        if line in P.INSTRUCTIONS:
            continue
        assert line in section.splitlines(), f"a card line was dropped: {line!r}"
    assert ride(BRIEF) in section.splitlines()
    assert section.count(P.RIDE_INSTRUCTION) == 1
    assert on.messages[-1]["content"].count(P.RIDE_INSTRUCTION) == 1
    #: Paid by widening: every other slot is byte-equal at every fill level.
    floor = off.tail_tokens
    for budget in range(max(1, floor - 6), floor + 40):
        with_view.assembler.tail_budget = plain.assembler.tail_budget = budget
        a = with_view.assembler.build(ON_PUMPS, session_id=SESSION, now=1.0e9)
        b = plain.assembler.build(ON_PUMPS, session_id=SESSION, now=1.0e9)
        assert {s.name: s.text for s in a.slots if s.name != PAGE_ON_TURN_SLOT} == \
            {s.name: s.text for s in b.slots if s.name != PAGE_ON_TURN_SLOT}, budget
        cards = [c for c in slot(b, PAGE_ON_TURN_SLOT).splitlines()
                 if c not in P.INSTRUCTIONS]
        assert all(c in slot(a, PAGE_ON_TURN_SLOT).splitlines() for c in cards), budget


def test_an_untested_position_rides_nowhere(store) -> None:
    row = page_row("heat-pumps", "Heat pumps", held(state=P.UNTESTED))
    assert P.ride_line(row) == ""
    brain = _brain_with(store, row)
    ctx = brain.assembler.build(ON_PUMPS, session_id=SESSION, now=1.0e9)
    assert slot(ctx, PAGE_ON_TURN_SLOT), "the card still rides"
    text = ctx.messages[-1]["content"]
    assert P.RIDE_PREFIX not in text and P.RIDE_INSTRUCTION not in text
    assert W._page_item("heat-pumps", row, None).view == ""


def test_no_page_matched_means_no_instruction_line(store) -> None:
    brain = _brain_with(store, page_row("heat-pumps", "Heat pumps", held()))
    ctx = brain.assembler.build(ON_WEATHER, session_id=SESSION, now=1.0e9)
    assert PAGE_ON_TURN_SLOT not in [s.name for s in ctx.slots]
    assert P.RIDE_INSTRUCTION not in ctx.messages[-1]["content"]
    facts = lc.LateContext._memory_text(lc._RunLate(run_id="", session_id="", heard=""),
                                        "rain", {"ok": True, "memories": [
                                            "ryan · he likes the rain"]})
    assert facts and P.RIDE_INSTRUCTION not in facts


# ------------------------------------------------------------ the warm leg


def _with_views(store, briefs: dict[str, str]) -> None:
    for pid, brief in briefs.items():
        page = store.get("state", f"mind.page.{pid}")["json"]
        page[P.FIELD] = held(brief=brief)
        store.set("state", f"mind.page.{pid}", {"json": page}, writer="test-866")


@pytest.mark.asyncio
async def test_the_warm_page_carries_its_view_beside_its_card(store) -> None:
    _seed_pages(store)
    _with_views(store, {SHELF: SHELF_BRIEF})
    _warm, legs = _legs_for(store, Embedder())
    lines = await legs(SESSION, "What did we decide about the kitchen shelf bracket?")
    assert lines[0].startswith("Kitchen shelf bracket"), lines
    assert lines[1] == ride(SHELF_BRIEF), lines
    game = await legs(SESSION, "How long did that Twilight Imperium board game take?")
    assert game[0].startswith("Twilight Imperium") and P.RIDE_PREFIX not in " ".join(game)


@pytest.mark.asyncio
async def test_two_different_subjects_each_carry_their_own_view_not_crossed(
        store, monkeypatch) -> None:
    _seed_pages(store)
    _with_views(store, {SHELF: SHELF_BRIEF, GAME: GAME_BRIEF})
    monkeypatch.setattr(W, "PAGE_LINES", 2)
    _warm, legs = _legs_for(store, Embedder())
    lines = await legs(SESSION, f"{PAGES[SHELF][1]} and {PAGES[GAME][1]}")
    shelf = next(i for i, x in enumerate(lines) if x.startswith("Kitchen shelf bracket"))
    game = next(i for i, x in enumerate(lines) if x.startswith("Twilight Imperium"))
    assert lines[shelf + 1] == ride(SHELF_BRIEF), lines
    assert lines[game + 1] == ride(GAME_BRIEF), lines
    text = lc.LateContext._memory_text(lc._RunLate(run_id="", session_id="", heard=""),
                                       "both", {"ok": True, "memories": lines})
    out = text.splitlines()
    assert out[out.index(f"- {lines[shelf]}") + 1] == f"- {ride(SHELF_BRIEF)}"
    assert out[out.index(f"- {lines[game]}") + 1] == f"- {ride(GAME_BRIEF)}"
    assert text.count(P.RIDE_INSTRUCTION) == 1
    #: Across the two routes: one subject's page on the turn, the other's warm
    #: line late; each view under its own card, the instruction once.
    late = lc.LateContext._memory_text(
        lc._RunLate(run_id="", session_id="", heard=""), "game",
        {"ok": True, "memories": [lines[game], lines[game + 1]]})
    brain = _brain_with(store, page_row("heat-pumps", "Heat pumps", held()))
    ctx = brain.assembler.build(ON_PUMPS, session_id=SESSION, now=1.0e9, late=late)
    section, carried = slot(ctx, PAGE_ON_TURN_SLOT), slot(ctx, LATE_SLOT)
    assert ride(BRIEF) in section and ride(GAME_BRIEF) not in section
    assert ride(GAME_BRIEF) in carried and ride(BRIEF) not in carried
    assert ctx.messages[-1]["content"].count(P.RIDE_INSTRUCTION) == 1


def test_the_warm_block_drops_no_card_line_for_a_view() -> None:
    run = lc._RunLate(run_id="", session_id="", heard="")
    facts = [f"ryan · a told fact number {n} with some words in it"
             for n in range(30)]
    card = "Heat pumps: what it reads about them"
    plain = lc.LateContext._memory_text(run, "q", {"ok": True, "memories": [card, *facts]})
    viewed = lc.LateContext._memory_text(run, "q", {"ok": True, "memories": [
        card, ride(BRIEF), *facts]})
    for line in plain.splitlines():
        assert line in viewed.splitlines(), line
    assert f"- {ride(BRIEF)}" in viewed.splitlines()
    #: A view whose card was already carried by the quick recall does not ride alone.
    carried = lc._RunLate(run_id="", session_id="", heard="", recall_texts=(card,))
    alone = lc.LateContext._memory_text(carried, "q", {"ok": True, "memories": [
        card, ride(BRIEF), facts[0]]})
    assert P.RIDE_PREFIX not in alone and P.RIDE_INSTRUCTION not in alone


# ------------------------------------------------------------ the deep form


def test_recalls_deep_form_is_byte_equal_with_a_brief_stored(store) -> None:
    page, _ = _two_hosts(store)
    _run(store, page["id"], Script(form={**_form(), "brief": BRIEF}))
    stored = pages.load_page(store, page["id"])
    assert stored[P.FIELD]["brief"] == BRIEF
    without = {**stored, P.FIELD: {k: v for k, v in stored[P.FIELD].items() if k != "brief"}}
    assert P.recall_lines(stored) == P.recall_lines(without)
    got = H.call(store, "recall_memory", {"about": "Heat pumps"})
    assert got["position"] == P.recall_lines(without)
    assert all(BRIEF not in line for line in got["position"])


def test_the_catch_up_writes_only_brief_and_one_row_each(store, monkeypatch) -> None:
    import importlib.util
    import sys
    from pathlib import Path

    path = Path(__file__).resolve().parents[2] / "tools" / "catch_up_866_briefs.py"
    spec = importlib.util.spec_from_file_location("catch_up_866_briefs", path)
    tool = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = tool
    spec.loader.exec_module(tool)

    page, _ = _two_hosts(store)
    _run(store, page["id"], Script(form=_form()))
    before = pages.load_page(store, page["id"])[P.FIELD]
    assert "brief" not in before
    found = tool.held_positions(store)
    assert [r["page"] for r in found] == [page["id"]]
    draft = {"briefs": [{"page": page["id"], "call": before.get("call"), "brief": BRIEF}]}
    with pytest.raises(SystemExit):
        tool.write_briefs(store, draft, expect=2, now=H.wall(store))
    done = tool.write_briefs(store, draft, expect=1, now=H.wall(store))
    assert done["written"] == [page["id"]]
    after = pages.load_page(store, page["id"])[P.FIELD]
    assert after == {**before, "brief": BRIEF}, "no other field touched"
    rows = [r for r in H.events(store, pages.EV_POSITION) if r.get("what") == "brief"]
    assert len(rows) == 1 and rows[0]["brief"] == BRIEF and rows[0]["by"] == tool.BY
    over = {"briefs": [{"page": page["id"], "call": before.get("call"),
                        "brief": "x" * 241}]}
    with pytest.raises(SystemExit):
        tool.write_briefs(store, over, expect=1, now=H.wall(store))
    monkeypatch.setattr(tool, "brain_active", lambda: "active")
    with pytest.raises(SystemExit):
        tool.apply("unused.db", "unused.json", expect=1, now=0.0)
    assert asyncio.iscoroutinefunction(tool.ask_brief)
