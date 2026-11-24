"""BRIEF 607: a card that cites a line that is not there.

WHAT WAS SEEN. On 11-22 the-briefing's card failed EmptyCard (gx10-1's
`brain.log.1`): call 1 at 08:52:07, "the summary names known line 5, 6,
which does not exist"; call 2 at 08:52:24, "the gist names no known line it
rests on". Every citation of the first reply was thrown out with the one
that was not there, nothing was left, and the page went a night without its
card. The reply itself was not stored, so the cause rested on a log mark.

NOW. A gist's or summary's citation of a known line the reply did not write
is dropped on its own (`page_cards._from_why`) and the sentence stands on
the real lines it names, so the card is written from them. Only when a
sentence then rests on no real line is the card asked once more: that is
`ask`'s existing call 2 (553's one retry), not a third call, and its note
now states the line numbers that exist (`refusal_note`). If call 2 also
rests on nothing, the leg reports the failure as before, and every refused
reply is kept on the leg's row (`page_cards.pass`, `replies`).

No timer, counter or cap beyond that one re-ask.
"""

from __future__ import annotations

from typing import Any

import pytest
from brain.store import Store

from mind import page_cards, pages
from tests.rules import pages_harness as H

PARTNER = "Allison is his partner"
CLINIC = "Allison works at the clinic"
PIANO = "Allison plays the piano"
LINES = [("She is his partner", [PARTNER]), ("She works at the clinic", [CLINIC]),
         ("She plays the piano", [PIANO])]


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "pages-607.db") as handle:
        yield handle


def her_page(store) -> float:
    """Her page, holding three told facts: a card of three known lines."""
    at = H.wall(store)
    for fact in (PARTNER, CLINIC, PIANO):
        H.told_fact(store, "Allison", fact)
    H.run_pages(store, at)
    assert len(pages.members(pages.load_page(store, "allison"))) >= 3
    return at


def citing(gist_from, summary_from) -> Any:
    return H.card_reply(known=LINES, gist="Allison: his partner, at the clinic",
                        gist_from=gist_from, summary="Allison is his partner and works "
                        "at the clinic.", summary_from=summary_from)


def pass_rows(store) -> list[dict[str, Any]]:
    return H.events(store, page_cards.PASS_EVENT)


def test_a_reply_citing_lines_2_5_and_6_of_three_is_written_from_line_2(store) -> None:
    """Lines 5 and 6 do not exist; line 2 does. The two citations are
    dropped, the gist and the summary stand on line 2, and the card is
    written on the first call. RED before: `_from_why` refused the whole
    gist ("names known line 5, 6, which does not exist"), the reply was no
    card, and the page was asked again (here, an unscripted call: failed).
    MUTATION: put back the refusal of any absent number and this is red."""
    at = her_page(store)
    gateway = H.Gateway(citing((2, 5, 6), (2, 6)))
    out = H.run_cards(store, at, gateway)
    assert out["failed"] == {}, out["failed"]
    assert "allison" in out["written"]
    assert len(gateway.calls) == 1
    page = pages.load_page(store, "allison")
    assert [k["text"] for k in page["known"]] == [t for t, _ in LINES]
    two = page["known"][1]["id"]
    assert page["gist_from"] == [two] and page["summary_from"] == [two]
    assert page["gist"] == "Allison: his partner, at the clinic"
    assert page["summary"].startswith("Allison is his partner")
    assert not out.get("replies"), out.get("replies")


def test_a_reply_citing_only_lines_not_there_is_asked_once_with_the_numbers(store) -> None:
    """Every number the gist and summary name is past the three lines: no
    sentence rests on a real line, so the card is asked once more (553's
    call 2, not a third call) and the request states the line numbers that
    exist; the second reply's card is written. RED before: the retry was
    told the numbers were absent but never which numbers exist. MUTATION:
    drop the numbers from `refusal_note` and this is red."""
    at = her_page(store)
    gateway = H.Gateway(citing((5, 6), (5, 6)), citing((1,), (1, 3)))
    out = H.run_cards(store, at, gateway)
    assert out["failed"] == {}, out["failed"]
    assert "allison" in out["written"]
    assert len(gateway.calls) == 2
    asked = str(gateway.calls[1]["messages"][-1]["content"])
    assert "gist_from and summary_from may name only 1, 2, 3" in asked, asked
    assert "5, 6" in asked
    page = pages.load_page(store, "allison")
    assert page["gist_from"] == [page["known"][0]["id"]]
    assert page["summary_from"] == [page["known"][0]["id"], page["known"][2]["id"]]
    #: The refused first reply is kept on the leg's row too.
    kept = out["replies"]["allison"]
    assert [r["call"] for r in kept] == [1]
    assert kept[0]["reply"]["gist_from"] == [5, 6]


def test_the_raw_reply_is_on_the_legs_row_after_a_failure(store) -> None:
    """Both calls rest on nothing: the leg reports the failure, and the
    `page_cards.pass` row carries each reply word for word with its call and
    why. RED before: the row held only the why. MUTATION: drop the reply
    from `ask`'s try and this is red."""
    at = her_page(store)
    first, second = citing((5, 6), (6,)), citing((7,), (4,))
    gateway = H.Gateway(first, second)
    out = H.run_cards(store, at, gateway)
    assert out["failed"].get("allison", "").startswith(page_cards.EMPTY_CARD), out["failed"]
    assert len(gateway.calls) == 2
    sent = [first(gateway.calls[0]["messages"]), second(gateway.calls[1]["messages"])]
    (row,) = pass_rows(store)
    kept = row["replies"]["allison"]
    assert [r["call"] for r in kept] == [1, 2]
    assert [r["reply"] for r in kept] == sent
    assert all(r["why"].startswith(page_cards.EMPTY_CARD) for r in kept)
    assert row["failed"]["allison"] == kept[-1]["why"]
