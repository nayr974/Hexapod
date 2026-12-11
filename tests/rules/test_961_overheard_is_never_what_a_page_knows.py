"""BRIEF 961 (decision 410, personality.md 5.3, decision 375): AN OVERHEARD
ROW IS NEVER PART OF WHAT A PAGE KNOWS.

Ryan, asked whether overheard talk should stop being filed onto subject
pages: "yes, unless it it's own section that clearly differentiates it as
unconfirmed and unreliable". 953's blind 30 (12-11): in 5 of 30 filings a
page's summary framed OVERHEARD room talk as told to it ("I was told...",
"we discussed...").

(a) a member whose row is overheard (the `heard` standing, from the row's
    source) is held in a section of its own; the card writer is not shown
    it, so the summary and lines are cut from the other members alone;
(b) where a page rides into a reply or a mull, its own content comes first
    and the section rides last, in room left over, under its mark word for
    word; `recall_memory`'s page rows mark it the same;
(c) an overheard row proposes no link, grounds none, and is no independent
    mention that makes a candidate a page;
(d) a carded page holding heard members is due ONE re-cut that moves them.

Every row is written by its writer (`turns` append, `pages.file`); every
stamp is the store's own (`H.wall`); no date literal.
"""

from __future__ import annotations

from typing import Any

import pytest
from brain.context import blocks
from brain.store import Store

from mind import page_cards, page_links, pages
from tests.rules import pages_harness as H

TOLD = ("I bake sourdough every Sunday", "my starter is called Clint",
        "the sourdough needs a long proof in the fridge")
HEARD = ("someone said the sourdough at the market is overpriced",
         "they were arguing about rye flour", "the sourdough place closed down",
         "a guest wants to try sourdough pizza", "two people discussed sourdough starters")


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "pages-961.db") as handle:
        yield handle


def seed(store: Any, at: float, pid: str = "sourdough") -> tuple[dict, set[str], set[str]]:
    """A subject page of three told rows (his turns) and five heard ones
    (overheard turns), filed by the one filer. `(page, told refs, heard refs)`."""
    page = pages.empty_page(pid, name=pid)
    told, heard = set(), set()
    for texts, source, into in ((TOLD, "voice", told), (HEARD, "overheard", heard)):
        for text in texts:
            ref = f"t{H.his_turn(store, text, source=source)}"
            assert pages.file(store, page, ref, kind=pages.K_TURN, via=pages.VIA_WRITER,
                              standing=pages.turn_standing(source), now=at)
            into.add(ref)
    pages.save_page(store, page, now=at)
    return page, told, heard


def cites_every_row(messages: Any) -> dict[str, Any]:
    """A writer that rests its one line, and so its summary, on EVERY row it
    was shown: whatever is shown is what the summary is cut from."""
    tokens = list(H.shown_rows(messages))
    return {"gist": "Sourdough: what I keep on it", "gist_from": [1],
            "summary": "I was told about sourdough.", "summary_from": [1],
            "known": [{"text": "Sourdough is baked here", "refs": tokens}],
            "missing": [], "unsure": [], "not_about": []}


def test_a_card_from_three_told_rows_and_five_heard_cites_none_of_the_heard(store) -> None:
    """MAIN: the heard rows were shown to the writer beside the told, and a
    summary resting on every shown row rested on the overheard talk."""
    at = H.wall(store)
    _, told, heard = seed(store, at)
    gw = H.Gateway(cites_every_row)
    out = H.run_cards(store, at, gw)
    assert out["written"] == ["sourdough"], out
    shown = " | ".join(H.shown_rows(gw.calls[0]["messages"]).values())
    assert not [h for h in HEARD if h in shown], "a heard row was shown to the writer"
    page = pages.load_page(store, "sourdough")
    cited = {r for k in page["known"] for r in k["refs"]}
    assert cited and cited <= told, cited
    assert not cited & heard


def test_the_heard_rows_are_held_in_the_section_cited(store) -> None:
    at = H.wall(store)
    _, _, heard = seed(store, at)
    H.run_cards(store, at, H.Gateway(cites_every_row))
    page = pages.load_page(store, "sourdough")
    section = page.get(page_cards.OVERHEARD_FIELD) or []
    assert section, "no overheard section"
    assert {x["ref"] for x in section} <= heard
    assert all(x["text"] in HEARD for x in section)
    assert len(section) <= page_cards.OVERHEARD_MAX
    #: Its own section, marked, last in the card a mull is handed.
    lines = page_cards.render_card(page, overheard=True)
    marked = [i for i, line in enumerate(lines) if page_cards.OVERHEARD_MARK in line]
    assert marked and marked == list(range(len(lines) - len(marked), len(lines))), lines
    assert not any(page_cards.OVERHEARD_MARK in line for line in page_cards.render_card(page))
    #: (e) the console's page view shows the section apart from the card.
    from brain.console import pages_views

    view = pages_views.levels(page, {})
    assert view["overheard"]["mark"] == page_cards.OVERHEARD_MARK
    assert view["overheard"]["members"] == len(heard)
    assert [x["rows"][0]["ref"] for x in view["overheard"]["items"]] == [
        x["ref"] for x in section]
    assert not any(page_cards.OVERHEARD_MARK in line for line in view["card"])


def test_a_shared_heard_row_proposes_no_link(store) -> None:
    """MAIN: two pages holding the same overheard turn were proposed as a
    pair, and 935b's judge was asked on it."""
    at = H.wall(store)
    a, b = pages.empty_page("rye", name="rye"), pages.empty_page("pizza", name="pizza")
    ref = f"t{H.his_turn(store, 'they want rye flour in the pizza', source='overheard')}"
    for page in (a, b):
        assert pages.file(store, page, ref, kind=pages.K_TURN, via=pages.VIA_WRITER,
                          standing=pages.HEARD, now=at)
    held = {"rye": a, "pizza": b}
    page_links.shared(store, held, now=at)
    assert page_links.pair_state(a, "pizza") == "" and page_links.pair_state(b, "rye") == ""
    assert not H.events(store, pages.EV_LINK_PROPOSED)
    #: and no ground: a link resting only on it does not stand.
    assert page_links.unfounded([ref], a, b)


def test_a_heard_row_is_no_independent_mention(store) -> None:
    """(c): a subject heard only in overheard talk has no page: a heard row
    never makes a held candidate a page."""
    cand = {"candidate": "candidate:rye", "ref": "tool_calls:1", "run": "run-a"}
    item = {"ref": "t42", "kind": pages.K_TURN, "standing": pages.HEARD, "run": "run-b"}
    assert not pages.independent(store, cand, item)
    assert pages.independent(store, cand, {**item, "standing": pages.TOLD})


def carded(**over: Any) -> dict[str, Any]:
    page = pages.empty_page("sourdough", name="sourdough")
    page.update({"card_at": "x", "gist": "Sourdough: his bread", "summary": "He bakes it.",
                 "short": {"summary": "He bakes it.", "known": [], "missing": ""},
                 page_cards.OVERHEARD_FIELD: [
                     {"ref": "t9", "text": "the sourdough place closed down", "when": ""}],
                 page_cards.OVERHEARD_CUT: page_cards.OVERHEARD_FORM})
    page.update(over)
    return page


def test_a_page_rides_with_its_overheard_section_marked_and_last() -> None:
    """(b): the page's own lines first; the section last, in room left over."""
    entry = blocks.pages_on_turn([carded()])[0]
    text = blocks.render_page_on_turn(entry, room=blocks.PAGE_ON_TURN_ROOM_TOKENS)
    lines = text.splitlines()
    assert page_cards.OVERHEARD_MARK in lines[-1], lines
    assert "the sourdough place closed down" in lines[-1]
    assert lines.index("He bakes it.") < len(lines) - 1
    #: No room left over: the page's own lines ride, the section does not.
    #: (the no-view instruction is paid by widening, never out of the room)
    tight = blocks.approx_tokens("\n".join(
        line for line in lines[:-1] if not blocks.is_view_line(line)))
    short = blocks.render_page_on_turn(entry, room=tight)
    assert "He bakes it." in short and page_cards.OVERHEARD_MARK not in short


def test_a_carded_page_with_heard_members_is_due_one_recut() -> None:
    """(d): the existing heard members move into the section at ONE re-cut:
    a page carded before 961 holding a heard member is due; once cut, not."""
    member = {"ref": "t9", "kind": pages.K_TURN, "standing": pages.HEARD, "held": "kept"}
    told = {"ref": "t8", "kind": pages.K_TURN, "standing": pages.TOLD, "held": "kept"}
    before = carded(members=[told, member])
    before.pop(page_cards.OVERHEARD_CUT)
    assert page_cards.wants_card(before)
    assert not page_cards.wants_card(carded(members=[told, member]))
    assert not page_cards.wants_card(carded(members=[told]) | {
        page_cards.OVERHEARD_CUT: None})


def test_the_check_tool_recuts_dry_with_every_member_tagged(store) -> None:
    """`tools/recut_961_pages.py`: the new card from the told rows alone,
    the section apart, every member with its tag; NOTHING stored."""
    import importlib.util
    from pathlib import Path

    path = Path(__file__).resolve().parents[2] / "tools" / "recut_961_pages.py"
    spec = importlib.util.spec_from_file_location("recut_961_pages", path)
    R = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(R)
    at = H.wall(store)
    _, told, heard = seed(store, at)
    before = H.raw_rows(store)
    page_row = store.get("state", pages.page_key("sourdough"))
    gw = H.Gateway(cites_every_row)
    (got,) = [R.recut(store, gw, "sourdough", now=H.night_now(at))]
    assert got["ok"], got
    assert {m["ref"] for m in got["members"] if m["tag"] == "heard"} == heard
    assert {m["ref"] for m in got["members"] if m["shown"]} == told
    assert {r for k in got["card"]["known"] for r in k["refs"]} <= told
    assert {x["ref"] for x in got["overheard"]["items"]} <= heard
    assert got["counts"] == {"members": 8, "heard": 5, "shown": 3}
    H.unchanged(before, H.raw_rows(store))
    assert store.get("state", pages.page_key("sourdough")) == page_row, "the page was written"
    assert len(H.raw_rows(store)["ledger"]) == len(before["ledger"]), "a ledger row was added"


def test_recall_marks_a_heard_page_row_the_same(store) -> None:
    from brain.tools import memory

    at = H.wall(store)
    page, _, heard = seed(store, at)
    lines, _, _ = memory.recall_page_rows(store, page, since=None, budget=4000)
    marked = [line for line in lines if page_cards.OVERHEARD_MARK in line]
    assert len(marked) == len(heard), lines
    assert lines[-len(marked):] == marked, "the heard rows are not last"
