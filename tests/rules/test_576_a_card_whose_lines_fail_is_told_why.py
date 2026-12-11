"""BRIEF 576: a card whose lines all fail citation is told why and tried again.

Six of gx10-1's 28 carded pages were empty (tribble-card, thai-food,
wingspan-game, allison-s-spreadsheet, work, ryan). Their last runs (state
`mind.page.<slug>` -> `run`, read by the planning session) split as:

  * `lines_unknowable` (five of six; `read_reply` via `stamp`): a line that
    cites tokens shown for this page, every one a `heard` or `thought` row,
    which `pages.KNOWABLE` never lets hold a known line alone. The prompt
    says so; the MODEL is wrong. Thai-food has ONLY thought rows: nothing on
    it can be known, and no line could ever survive.
  * `lines_uncited` (allison-s-spreadsheet, 5 of 5): no token in a line's
    refs resolved. A ref element holding more than one token ("r3, r4",
    "[r3][r4]") was read as one unknown key: the CHECKER read the shown
    tokens one way only, and now reads every shown token inside an element.
    Anything else (a bare number, a token never shown) stays refused, and
    the retry names it.
  * `gist_refused` (all six, with lines kept on tribble-card and work): the
    gist rested on no KEPT line, so it was blanked with the lines, and a page
    with no knowable row could never have a gist at all. Now the gist and
    the summary are judged by their own check: not empty, not a question,
    resting on a kept line, or -- when no line is kept -- naming none (it
    then says what this is and what is not known). One that names only
    refused lines is still refused: it carries what the card refused.

The 553 retry now carries each refused line with its reason and the tokens
valid on this page, marking which can hold a known line; a reply with no
line kept on a page that has a knowable row is asked again, and kept as the
card when the retry is no better.
"""

from __future__ import annotations

import logging
import time
from typing import Any

import pytest
from brain.store import Store
from mind.common import iso

from mind import page_cards, pages
from tests.rules import pages_harness as H

PARTNER = "Allison is his partner"
CLINIC = "Allison works at the clinic"


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "pages-576.db") as handle:
        yield handle


# ---------------------------------------------------------- pure page shapes


def shape(makeup: dict[tuple[str, str], int], *, name: str = "Page") -> tuple[
        dict[str, Any], list[dict[str, Any]]]:
    """A page holding `makeup` ({(kind, standing): count}) and the rows a call
    is shown for it, tokens r1.. in filing order."""
    members, shown = [], []
    now = time.time()
    n = 0
    for (kind, standing), count in makeup.items():
        for _ in range(count):
            n += 1
            ref = f"{kind}:row-{n}"
            members.append({"ref": ref, "kind": kind, "standing": standing,
                            "at": iso(now - (n % 20) * 86400.0)})
            shown.append({"token": f"r{n}", "ref": ref, "kind": kind, "standing": standing,
                          "held": pages.HELD_KEPT, "when": "", "text": f"row {n}"})
    return {"id": name.lower(), "name": name, "kind": "topic", "members": members}, shown


def tokens_of(shown: list[dict[str, Any]], *standings: str) -> list[str]:
    return [r["token"] for r in shown if r["standing"] in standings]


WEAK = (pages.HEARD, pages.THOUGHT)
STRONG = tuple(pages.KNOWABLE)


def reply(known: list[tuple[str, list[str]]], *, gist_from: list[int],
          summary_from: list[int], gist: str = "Page: a subject of his",
          summary: str = "A subject he and I have touched on.") -> dict[str, Any]:
    return {"gist": gist, "gist_from": gist_from, "summary": summary,
            "summary_from": summary_from,
            "known": [{"text": t, "refs": r} for t, r in known],
            "missing": ["what he thinks of it"], "unsure": [], "not_about": []}


#: The six live pages: member makeup, and a reply that reproduces the run
#: counters each last stored (uncited, unknowable, gist refused, summary
#: refused, known kept).
LIVE = {
    "tribble-card": ({("curiosity", "thought"): 8, ("turn", "told"): 1,
                      ("finding", "found"): 1, ("turn", "heard"): 1},
                     dict(uncited=0, unknowable=3, gist=1, summary=0, known=2)),
    "thai-food": ({("curiosity", "thought"): 7},
                  dict(uncited=0, unknowable=1, gist=1, summary=1, known=0)),
    "wingspan-game": ({("turn", "heard"): 35, ("moment", "thought"): 9,
                       ("curiosity", "thought"): 7, ("day", "thought"): 3,
                       ("fact", "seen"): 1},
                      dict(uncited=0, unknowable=6, gist=1, summary=1, known=0)),
    "allison-s-spreadsheet": ({("turn", "heard"): 5, ("turn", "told"): 4,
                               ("curiosity", "thought"): 4, ("moment", "thought"): 3,
                               ("day", "thought"): 1},
                              dict(uncited=5, unknowable=0, gist=1, summary=1, known=0)),
    "work": ({("turn", "heard"): 28, ("moment", "thought"): 16, ("curiosity", "thought"): 7,
              ("turn", "told"): 5, ("fact", "told"): 3, ("finding", "found"): 1,
              ("goal", "thought"): 1, ("day", "thought"): 1},
             dict(uncited=0, unknowable=6, gist=1, summary=0, known=2)),
    "ryan": ({("fact", "told"): 1, ("curiosity", "thought"): 1, ("moment", "thought"): 2,
              ("day", "thought"): 2},
             dict(uncited=0, unknowable=6, gist=1, summary=1, known=0)),
}


def live_reply(slug: str, shown: list[dict[str, Any]], want: dict[str, int]) -> dict[str, Any]:
    """The first reply as the live run counters say it was: weak-only lines
    first, then (where some survived) lines on strong rows; uncited lines
    hold two tokens in one ref element; the gist rests on line 1 (refused);
    the summary on the kept lines when there are any."""
    weak, strong = tokens_of(shown, *WEAK), tokens_of(shown, *STRONG)
    known: list[tuple[str, list[str]]] = []
    for i in range(want["unknowable"]):
        known.append((f"{slug} weak line {i}", [weak[i % len(weak)]]))
    for i in range(want["uncited"]):
        known.append((f"{slug} line {i}", [f"{strong[i % len(strong)]}, "
                                           f"{weak[i % len(weak)]}"]))
    for i in range(want["known"]):
        known.append((f"{slug} kept line {i}", [strong[i % len(strong)]]))
    kept = list(range(len(known) - want["known"] + 1, len(known) + 1))
    return reply(known, gist_from=[1], summary_from=kept or [1])


@pytest.mark.parametrize("slug", list(LIVE))
def test_each_live_page_is_told_each_refused_line_with_its_reason_and_the_valid_tokens(
        slug) -> None:
    """Each of the six pages' shapes: what was refused, and the retry note
    that says why. The weak-only lines and the line resting on refused
    lines stay refused (the model was wrong); the note names each refused
    line with its reason, every token shown and which of them can hold a
    known line, or that none can. MUTATION: drop the reasons or the token
    list from `refusal_note` and this fails."""
    makeup, want = LIVE[slug]
    page, shown = shape(makeup, name=slug)
    first = live_reply(slug, shown, want)

    card, counts = page_cards.read_reply(page, first, shown)
    #: The checker's own fix (a ref element with two tokens) moves
    #: allison-s-spreadsheet's uncited lines: they now resolve.
    assert counts["lines_uncited"] == 0
    assert counts["lines_unknowable"] == want["unknowable"]
    assert len(card["known"]) == want["known"] + want["uncited"]
    why = page_cards.card_refused(page, first, shown)
    if not want["unknowable"]:
        #: allison-s-spreadsheet: the checker was wrong, and its fix alone
        #: makes the same reply a whole card.
        assert counts["gist_refused"] == 0 and why == ""
        return
    assert counts["gist_refused"] == 1, "a gist resting only on a refused line is refused"
    assert why.startswith(page_cards.EMPTY_CARD) and "gist" in why
    note = page_cards.refusal_note(page, first, shown)
    if want["unknowable"]:
        assert "known line 1" in note and "heard and thought rows" in note
    assert f"r1 to r{len(shown)}" in note
    strong = tokens_of(shown, *STRONG)
    if strong:
        assert "can hold a known line" in note and ", ".join(strong) in note
    else:
        assert "No row shown for this page is told, found or seen" in note


@pytest.mark.parametrize("slug", list(LIVE))
def test_each_live_page_answered_as_the_note_says_is_a_whole_card(slug) -> None:
    """The reply the note asks for: lines on the told, found or seen rows
    (none on thai-food), the gist and summary on them, or on none. It is a
    card and nothing asks again."""
    makeup, _ = LIVE[slug]
    page, shown = shape(makeup, name=slug)
    strong = tokens_of(shown, *STRONG)
    known = [(f"line on {t}", [t]) for t in strong[:page_cards.KNOWN_MAX]]
    good = reply(known, gist_from=[1] if known else [], summary_from=[1] if known else [])

    assert page_cards.card_refused(page, good, shown) == ""
    assert page_cards.lines_wanting(page, good, shown) == ""
    card, _ = page_cards.read_reply(page, good, shown)
    assert len(card["known"]) == len(known)
    assert card["gist"] and card["summary"]


def test_a_page_of_thoughts_has_a_card_that_says_what_is_not_known() -> None:
    """Thai-food: seven thought rows, nothing knowable. A gist and summary
    that rest on no line are sound by their own check and the card has no
    known line. MUTATION: refuse a gist naming no line whatever is kept
    (the 575 rule) and thai-food can never have a card."""
    page, shown = shape(LIVE["thai-food"][0], name="Thai food")
    honest = reply([], gist_from=[], summary_from=[],
                   gist="Thai food: something I have wondered about",
                   summary="I have only my own questions about Thai food; nothing is known yet.")

    assert page_cards.card_refused(page, honest, shown) == ""
    assert page_cards.lines_wanting(page, honest, shown) == ""
    card, counts = page_cards.read_reply(page, honest, shown)
    assert card["gist"].startswith("Thai food") and card["summary"]
    assert card["known"] == [] and card["gist_from"] == [] and counts["gist_refused"] == 0


def test_a_gist_naming_no_line_while_lines_are_kept_is_still_refused() -> None:
    """Tribble-card and work: two lines kept and the gist blanked. A gist
    on a page with kept lines must rest on one (3.3); a gist naming a kept
    line and a refused one keeps the kept one, as before."""
    page, shown = shape(LIVE["tribble-card"][0], name="Tribble card")
    strong, weak = tokens_of(shown, *STRONG), tokens_of(shown, *WEAK)
    lines = [("weak", [weak[0]]), ("told", [strong[0]]), ("found", [strong[1]])]

    _, counts = page_cards.read_reply(page, reply(lines, gist_from=[], summary_from=[2]), shown)
    assert counts["gist_refused"] == 1
    why = page_cards.card_refused(page, reply(lines, gist_from=[], summary_from=[2]), shown)
    assert "names no known line" in why

    card, counts = page_cards.read_reply(page, reply(lines, gist_from=[1, 3],
                                                     summary_from=[2]), shown)
    assert counts["gist_refused"] == 0 and len(card["gist_from"]) == 1


# --------------------------------------------- the checker reads every token


@pytest.mark.parametrize("refs", [["r2, r3"], ["[r2][r3]"], ["r2 r3"], ["(r2)", "r3."],
                                  "r2, r3"], ids=["comma", "brackets", "space", "punct", "str"])
def test_a_ref_element_holding_several_shown_tokens_cites_each(refs) -> None:
    """The prompt shows `[r2]`; a reply writing two tokens in one element
    cites both. MUTATION: restore `_cited`'s one-key-an-element read and
    the comma, bracket and space arms fail."""
    page, shown = shape({("fact", "told"): 3})
    card, counts = page_cards.read_reply(
        page, reply([("a line", refs)], gist_from=[1], summary_from=[1]), shown)
    assert counts["lines_uncited"] == 0
    assert card["known"][0]["refs"] == ["fact:row-2", "fact:row-3"]


@pytest.mark.parametrize("refs", [["2"], ["r9"], ["k1"], []], ids=["bare", "unshown",
                                                                  "line-id", "none"])
def test_a_ref_never_shown_stays_refused_and_the_note_says_which(refs) -> None:
    page, shown = shape({("fact", "told"): 3})
    bad = reply([("a line", refs)], gist_from=[1], summary_from=[1])
    _, counts = page_cards.read_reply(page, bad, shown)
    assert counts["lines_uncited"] == 1
    note = page_cards.refusal_note(page, bad, shown)
    assert ("cites no token" in note) if not refs else (f"{refs[0]}" in note
                                                         and "not a token shown" in note)


# ------------------------------------------------------- on the real night


def allison(store) -> float:
    at = H.wall(store)
    H.told_fact(store, "Allison", PARTNER, run_id="run-a")
    H.told_fact(store, "Allison", CLINIC, kind="life", run_id="run-b")
    H.run_pages(store, at)
    return at


def test_a_model_citing_a_wrong_token_and_then_the_right_one_when_told_gets_a_whole_card(
        store) -> None:
    """First reply: every line cites a token never shown. The retry says
    which line, why, and the tokens valid on the page; the second reply
    cites right, and the card is whole. MUTATION: send 553's bare note
    (drop `explain` from `ask`) and the second reply, which cites only what
    the note named, finds no token and the page fails."""
    at = allison(store)

    def told_right(messages: Any) -> dict[str, Any]:
        note = messages[-1]["content"]
        assert "known line 1" in note and "r99" in note and "not a token shown" in note
        import re
        (strong,) = re.findall(r"can hold a known line[^:]*: ([^.]*)\.", note)
        toks = [t.strip() for t in strong.split(",")]
        partner = H.token(messages, PARTNER)
        assert partner in toks
        return H.card_reply(known=[("She is his partner", ["!" + partner])],
                            gist="Allison: his partner",
                            summary="Allison is his partner.")(messages)

    gw = H.Gateway(H.card_reply(known=[("She is his partner", ["!r99"])],
                                gist="Allison: his partner",
                                summary="Allison is his partner."), told_right)
    out = H.run_cards(store, at, gw)

    assert len(gw.calls) == 2 and out["written"] == ["allison"], out
    page = pages.load_page(store, "allison")
    assert [k["text"] for k in page["known"]] == ["She is his partner"]
    assert page["gist"] == "Allison: his partner" and page["gist_from"]


def test_no_line_kept_on_a_page_with_a_told_row_is_asked_again_then_kept(
        store, caplog) -> None:
    """A sound gist and summary resting on no line, every line refused:
    the retry is asked (a told row could hold a line). When the retry is
    WORSE (not a card), the first reply's gist and summary are STORED with
    no known line, and the reasons are logged. MUTATION: drop the fallback
    in `ask` and the page fails."""
    at = allison(store)
    none = H.card_reply(known=[("She is his partner", ["!7"])], gist="Allison: his partner",
                        gist_from=(), summary="Allison is his partner.", summary_from=())
    gw = H.Gateway(none, lambda m: {**none(m), "summary": ""})
    with caplog.at_level(logging.WARNING):
        out = H.run_cards(store, at, gw)

    assert len(gw.calls) == 2, "asked again: a told row could hold a line"
    assert out["written"] == ["allison"] and out["failed"] == {}
    page = pages.load_page(store, "allison")
    assert page["gist"] == "Allison: his partner" and page["summary"]
    assert page["known"] == [] and not page_cards.empty_card(page)
    #: Ruling (b): built from told rows with no line kept, it is still not fact.
    assert page[page_cards.CARD_STANDING] == page_cards.NOTHING_KNOWN
    assert page_cards.gist_of(page) == "Allison: his partner (nothing known)"
    assert [t["error"] for t in page["card_try"]["tries"]] == [
        page_cards.LINES_REFUSED, page_cards.EMPTY_CARD]
    assert any("not a token shown" in r.getMessage() for r in caplog.records)


def test_a_sound_gist_and_summary_on_a_page_of_thoughts_is_stored_in_one_call(store) -> None:
    """A page whose every row is a thought (thai-food): nothing to ask
    again, the honest gist and summary are the card."""
    at = allison(store)
    page = pages.load_page(store, "allison")
    for m in page["members"]:
        m["standing"] = pages.THOUGHT
    pages.save_page(store, page, now=H.night_now(at))
    gw = H.Gateway(H.card_reply(gist="Allison: someone I have wondered about",
                                gist_from=(), summary="I know nothing of her yet.",
                                summary_from=()))
    out = H.run_cards(store, at, gw)

    assert len(gw.calls) == 1 and out["written"] == ["allison"]
    page = pages.load_page(store, "allison")
    assert page["gist"] == "Allison: someone I have wondered about" and page["known"] == []


def test_a_page_that_still_fails_stays_due_and_logs_each_reason(store, caplog) -> None:
    """Both replies rest the gist on a line citing a token never shown:
    failed, not due again on the same rows (955), and each WARNING (555)
    and the kept attempt name the line and why."""
    at = allison(store)
    bad = H.card_reply(known=[("She is his partner", ["!r99"])], gist="Allison: his partner",
                       summary="Allison is his partner.")
    gw = H.Gateway(bad, bad)
    with caplog.at_level(logging.WARNING):
        out = H.run_cards(store, at, gw)

    assert out["failed"].get("allison", "").startswith(page_cards.EMPTY_CARD)
    page = pages.load_page(store, "allison")
    #: BRIEF 955: refused by the cite check, it is not asked again on the
    #: same members (it was due again every night before).
    assert not page_cards.wants_card(page, H.night_now(at))
    assert all("r99" in t["why"] and "not a token shown" in t["why"]
               for t in page["card_try"]["tries"])
    warned = [r.getMessage() for r in caplog.records if r.levelno == logging.WARNING
              and "page allison" in r.getMessage()]
    assert len(warned) == 2 and all("not a token shown" in w for w in warned)


# ------------------- planning's ruling (b): hearsay is never fact (569 on pages)

#: The ryan and allison-s-spreadsheet shapes on Allison's page: every row
#: heard or thought, none told, found or seen.
RYAN = {0: pages.HEARD, 1: pages.THOUGHT, 2: pages.THOUGHT, 3: pages.THOUGHT}
SPREADSHEET = {0: pages.HEARD, 1: pages.HEARD, 2: pages.THOUGHT, 3: pages.THOUGHT}


def weak_page(store, standings: dict[int, str]) -> float:
    at = allison(store)
    page = pages.load_page(store, "allison")
    for i, m in enumerate(page["members"]):
        m["standing"] = standings.get(i, pages.THOUGHT)
    pages.save_page(store, page, now=H.night_now(at))
    return at


HEDGED_GIST = "Allison: he has mentioned her"
HEDGED_SUMMARY = "I overheard her name; I don't know yet who she is to him."


#: BRIEF 961 (decision 410): the heard rows are no longer shown to the
#: writer (they are held in the overheard section), so a card cut from the
#: rest of these pages rests on thought alone.
@pytest.mark.parametrize("standings,want", [(RYAN, pages.THOUGHT),
                                            (SPREADSHEET, pages.THOUGHT),
                                            ({}, pages.THOUGHT)],
                         ids=["ryan", "allison-s-spreadsheet", "thoughts-only"])
def test_a_card_from_heard_or_thought_rows_is_stored_with_that_standing_and_shown_with_it(
        store, standings, want) -> None:
    """A card with no known line kept carries, IN CODE, the standing of the
    rows it was built from (`card_standing`: heard over thought, never told,
    found or seen), and every level that shows it says so: the index on a
    turn, the page handed a turn, the card (recall, a pass), the console.
    MUTATION: drop the mark from `gist_of`/`summary_of` and the turn shows
    the hearsay as fact; drop `card_standing` from `apply_reply` and the
    field is gone."""
    from brain.console import pages_views
    from brain.context import blocks

    at = weak_page(store, standings)
    gw = H.Gateway(H.card_reply(gist=HEDGED_GIST, gist_from=(), summary=HEDGED_SUMMARY,
                                summary_from=()))
    out = H.run_cards(store, at, gw)
    assert out["written"] == ["allison"], out
    page = pages.load_page(store, "allison")
    assert page["known"] == [] and page[page_cards.CARD_STANDING] == want

    mark = page_cards.standing_mark(page)
    assert want in mark and "nothing known" in mark
    index = blocks.render_pages_index([page])
    assert f"{HEDGED_GIST} ({mark})" in index
    (handed,) = blocks.pages_on_turn([page])
    assert handed["gist"].endswith(f"({mark})") and handed["short"]["summary"].endswith(
        f"({mark})")
    card = page_cards.card_for(store, "Allison")
    assert f"{HEDGED_GIST} ({mark})" in card and f"{HEDGED_SUMMARY} ({mark})" in card
    view = pages_views.levels(page, {})
    assert view["standing"] == want and view["gist"]["text"].endswith(f"({mark})")


def test_a_card_with_a_kept_line_carries_no_hearsay_standing(store) -> None:
    """A rewrite that keeps a told line drops the mark it had."""
    at = weak_page(store, RYAN)
    H.run_cards(store, at, H.Gateway(H.card_reply(gist=HEDGED_GIST, gist_from=(),
                                                  summary=HEDGED_SUMMARY, summary_from=())))
    page = pages.load_page(store, "allison")
    for m in page["members"]:
        m["standing"] = pages.TOLD
    page["dirty"] = True
    pages.save_page(store, page, now=H.night_now(at))
    H.run_cards(store, at, H.Gateway(H.card_reply(
        known=[("She is his partner", [PARTNER])], gist="Allison: his partner",
        summary="Allison is his partner.")))
    page = pages.load_page(store, "allison")
    assert page["known"] and not page.get(page_cards.CARD_STANDING)
    assert page_cards.gist_of(page) == "Allison: his partner"


def test_the_prompt_asks_for_hedged_wording_when_no_line_can_be_kept() -> None:
    #: BRIEF 961: no heard row is shown, so the hedge is for thought alone.
    assert "I wonder whether" in page_cards.SYSTEM and "I overheard" not in page_cards.SYSTEM
    page, shown = shape({("moment", "thought"): 2, ("turn", "heard"): 1})
    note = page_cards.refusal_note(page, reply([], gist_from=[1], summary_from=[]), shown)
    assert "I wonder whether" in note and "I don't know yet" in note


def test_a_gist_naming_only_a_known_line_that_does_not_exist_is_refused() -> None:
    """A gist naming line 2 of a reply with one line, beside a kept line,
    rests on nothing: refused, and the why says the line is not there.
    BRIEF 607 changed the second arm this test had ([1, 5]): a number past
    the reply's lines is dropped on its own, so a gist naming line 1 and 5
    stands on line 1 (`test_607_a_card_that_cites_a_line_that_is_not_there`)."""
    page, shown = shape({("fact", "told"): 2})
    bad = reply([("a told line", ["r1"])], gist_from=[2], summary_from=[1])
    _, counts = page_cards.read_reply(page, bad, shown)
    assert counts["gist_refused"] == 1
    why = page_cards.card_refused(page, bad, shown)
    assert "does not exist" in why
    card, counts = page_cards.read_reply(page, reply([("a told line", ["r1"])],
                                                     gist_from=[1, 5], summary_from=[1]), shown)
    assert counts["gist_refused"] == 0 and len(card["gist_from"]) == 1
