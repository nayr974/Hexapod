"""BRIEF 955: a card is due only when its page changed (personality.md 5.3, 7.3).

The live nights wrote the same pages again and again: on 12-11 18 pages were
rewritten 65 times in one window with no row filed on any of them between
the first rewrite and the last (slay-the-spire four times, 09:09 to 10:25Z),
while each pass made about 30 calls for about 10 new cards. What the due rule
read there was `digest_due`: a page still over its bound after one digest is
due again, and the card was cut again after every digest from the same
members. A card the cite check refused was likewise asked again every night
on the members it had been refused on (`card_failed` leaves it due).

The rule now: a carded page is due when it GAINED a member since its card
(`dirty`) or holds an event the writer must answer (a proposed link, a goal
closed); an oversized page is still distilled a span a night, without its
card being cut again; and a card refused on a set of members is not asked
again until the page holds a member that set did not.
"""

from __future__ import annotations

from typing import Any

import pytest
from brain.store import Store

from mind import page_cards, pages
from tests.rules import pages_harness as H

THINGS = ("gardening", "sailing", "pottery", "chess", "baking", "cycling", "birdsong",
          "crosswords")
PARTNER = "Allison is his partner"


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "pages-955.db") as handle:
        yield handle


class ByConsumer:
    """A nightly gateway that answers each call by its consumer: a digest
    call with `digest`, a card call with `card`; records every consumer."""

    def __init__(self, card: Any, digest: Any = None) -> None:
        self.card, self.digest = card, digest
        self.calls: list[str] = []

    def complete_json(self, messages, schema, *, schema_name="response", max_tokens=None,
                      deadline_s=None, consumer=""):
        self.calls.append(consumer)
        answer = self.digest if consumer == page_cards.DIGEST_CONSUMER else self.card
        if answer is None:
            raise AssertionError(f"an unscripted model call: {consumer}")
        return answer(list(messages)) if callable(answer) else answer

    def cards(self) -> int:
        return self.calls.count(page_cards.CONSUMER)


def card() -> Any:
    return H.card_reply(known=[("She is his partner", [PARTNER])],
                        gist="Allison: his partner", summary="His partner.")


def refused() -> Any:
    """A reply the cite check refuses: its one known line cites a token the
    call was never shown, so the gist and summary rest on nothing kept."""
    return H.card_reply(known=[("She is his partner", ["!r99"])],
                        gist="Allison: his partner", summary="His partner.")


def digest_reply(messages) -> dict:
    rows = H.shown_rows(messages)
    assert rows, "a digest call with no rows"
    return {"lines": [{"text": "She likes several pastimes", "refs": list(rows)}]}


def test_two_nights_with_no_change_to_an_oversized_page_cut_its_card_once(
        store, monkeypatch) -> None:
    """The live shape: a page over its bound after the night's digest
    (`digest_due`). It gained a row, so its card is cut once; on the next
    two nights nothing reaches it, and its card is not cut again (its
    digests go on, a span a night). MAIN: the card was cut every night."""
    at = H.wall(store)
    H.told_fact(store, "Allison", PARTNER, run_id="run-p")
    for n, thing in enumerate(THINGS):
        H.told_fact(store, "Allison", f"Allison likes {thing}", kind="pref",
                    run_id=f"run-{n}")
    assert H.night(store, at, ByConsumer(card()))["written"] == ["allison"]
    monkeypatch.setattr(page_cards, "INPUT_TOKENS", 120)
    monkeypatch.setattr(page_cards, "SPAN_TOKENS", 60)
    for n in range(4):
        H.told_fact(store, "Allison", f"Allison likes knitting pattern {n}", kind="pref",
                    run_id=f"run-k{n}")
    gained = ByConsumer(card(), digest_reply)
    H.night(store, at + H.DAY, gained)
    assert gained.cards() == 1, gained.calls
    page = pages.load_page(store, "allison")
    assert page.get("digest_due") is True, "the setup: still over the bound"
    rev, card_at = page.get("rev"), page.get("card_at")

    quiet = ByConsumer(card(), digest_reply)
    outs = [H.night(store, at + n * H.DAY, quiet) for n in (2, 3)]

    assert quiet.cards() == 0, quiet.calls
    page = pages.load_page(store, "allison")
    assert (page.get("rev"), page.get("card_at")) == (rev, card_at)
    assert all(out["written"] == [] for out in outs), outs
    assert quiet.calls.count(page_cards.DIGEST_CONSUMER) >= 1, "its digests go on"


def test_a_card_refused_by_the_cite_check_is_not_asked_again_on_the_same_members(
        store) -> None:
    """The refused card (asked twice, refused twice) is not asked again the
    next night with nothing new on the page. MAIN: two calls every night."""
    at = H.wall(store)
    H.told_fact(store, "Allison", PARTNER, run_id="run-p")
    first = ByConsumer(refused())
    out = H.night(store, at, first)
    assert first.cards() == 2 and "allison" in out["failed"], (first.calls, out)
    assert not page_cards.has_card(pages.load_page(store, "allison"))

    again = ByConsumer(refused())
    out = H.night(store, at + H.DAY, again)

    assert again.calls == [], again.calls
    assert not page_cards.wants_card(pages.load_page(store, "allison"), H.night_now(at))
    assert out["failed"] == {}, out


def test_a_refused_page_that_gains_a_member_is_asked_again(store) -> None:
    """The refusal holds for the members it was refused on, no longer."""
    at = H.wall(store)
    H.told_fact(store, "Allison", PARTNER, run_id="run-p")
    H.night(store, at, ByConsumer(refused()))
    H.told_fact(store, "Allison", "Allison moved to Squamish", kind="life", run_id="run-new")

    gw = ByConsumer(card())
    out = H.night(store, at + H.DAY, gw)

    assert gw.cards() == 1 and out["written"] == ["allison"], (gw.calls, out)
    assert "card_refused_on" not in pages.load_page(store, "allison")


def test_a_carded_page_that_gained_a_member_is_cut(store) -> None:
    """The control: a row filed on a carded page makes it due, and it is cut
    once over the new row."""
    at = H.wall(store)
    H.told_fact(store, "Allison", PARTNER, run_id="run-p")
    assert H.night(store, at, ByConsumer(card()))["written"] == ["allison"]
    assert not page_cards.wants_card(pages.load_page(store, "allison"), H.night_now(at))
    H.told_fact(store, "Allison", "Allison moved to Squamish", kind="life", run_id="run-new")
    assert page_cards.wants_card(pages.load_page(store, "allison"), H.night_now(at))

    gw = ByConsumer(card())
    out = H.night(store, at + H.DAY, gw)

    assert gw.cards() == 1 and out["written"] == ["allison"], (gw.calls, out)


def test_time_alone_does_not_make_an_unchanged_page_due(store) -> None:
    """A page with nothing new is not cut again however long its card has
    stood: its want against its bar was a schedule over the same members.
    MAIN: due again once the want cleared the bar (about two weeks)."""
    at = H.wall(store)
    H.told_fact(store, "Allison", PARTNER, run_id="run-p")
    assert H.night(store, at, ByConsumer(card()))["written"] == ["allison"]
    page = pages.load_page(store, "allison")
    later = H.night_now(at) + 60 * H.DAY
    assert page_cards.want(page, later) >= page_cards.bar(page, later), "the setup"

    assert not page_cards.wants_card(page, later)
