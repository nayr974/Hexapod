"""BRIEF 771: the same-page judging runs before the cards.

personality.md 7.2. 735's judging sat after the cards inside the
`page_cards` leg, and on its first night the cards took the whole window
(14 passes, 293 calls, 12 cards unreached, 0 `page.judged`). Now the pairs
are judged at the HEAD of the leg, so a merge also saves a card call, and a
pair the window does not reach opens the next night (oldest due first).

The window is driven on a fake clock: every model call moves both the
turn's clock and the window's clock `CALL_S`; `Digest.window_end` holds a
set number of calls. Every fixture is written by the writers (`pages_harness`).
"""

from __future__ import annotations

import re
from dataclasses import replace

import pytest
from brain.store import Store

from mind import page_cards, page_same, pages
from tests.rules import pages_harness as H

CALL_S = 50.0
#: Pages with one fact each: cards due beside the pairs' four.
OTHERS = ("Bertram", "Cordelia", "Desmond", "Eloise", "Fitzgerald", "Gwendolyn")


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "pages-771.db") as handle:
        yield handle


class Clock:
    def __init__(self, wall: float) -> None:
        self.mono = 1000.0
        self.at = wall

    def tick(self) -> None:
        self.mono += CALL_S
        self.at += CALL_S


class Night:
    """A gateway on the fake clock: every call ticks it; a card call gets a
    bare card, a `page_same` call `verdicts[(A, B)]` (or `("*", "*")`).
    `calls` is every call in order: ("card", page name) or ("same", A, B)."""

    def __init__(self, clock: Clock, verdicts: dict) -> None:
        self.clock = clock
        self.verdicts = verdicts
        self.calls: list[tuple[str, ...]] = []

    def complete_json(self, messages, schema, *, schema_name="response", max_tokens=None,
                      deadline_s=None, consumer=""):
        self.clock.tick()
        body = "\n".join(str(m.get("content") or "") for m in messages if m["role"] == "user")
        if schema_name != "page_same":
            name = re.search(r"^Page: (.*?) \(", body, re.M)
            self.calls.append(("card", name.group(1) if name else "?"))
            tok, line = next(iter(H.shown_rows(messages).items()))
            return {"gist": "someone he knows", "gist_from": [1],
                    "summary": "Someone he knows.", "summary_from": [1],
                    "known": [{"text": line[:80] or "someone he knows", "refs": [tok]}],
                    "missing": [], "unsure": [], "not_about": []}
        names = tuple(re.findall(r"^Page [AB]: (.*?)(?: \(also goes by.*)?$", body, re.M))
        self.calls.append(("same", *names))
        reply = self.verdicts.get(names, self.verdicts.get(("*", "*")))
        assert reply is not None, f"an unscripted judgement: {names}"
        rows = dict(re.findall(r"^\[([abt]\d+)\] (.*)$", body, re.M))
        return reply(rows) if callable(reply) else reply

    def same(self) -> list[tuple[str, ...]]:
        return [c[1:] for c in self.calls if c[0] == "same"]

    def cards(self) -> list[str]:
        return [c[1] for c in self.calls if c[0] == "card"]


def cannot_tell(rows):
    return {"verdict": "cannot_tell", "reason": "nothing ties them", "cites": []}


def same_on(needle: str):
    def build(rows):
        hits = [t for t, line in rows.items() if needle in line and t.startswith("t")]
        assert hits, (needle, rows)
        return {"verdict": "same", "reason": "the row names both", "cites": [hits[0]]}
    return build


def pair(store, first: str, n: int) -> None:
    H.told_fact(store, first, "plays chess on Sundays", run_id=f"run-{first}-a{n}")
    H.told_fact(store, f"{first} Oak", "lives on the other side of town",
                run_id=f"run-{first}-b{n}")


def others(store) -> None:
    for n, name in enumerate(OTHERS):
        H.told_fact(store, name, "keeps bees behind the shed", run_id=f"run-other-{n}")


def run_night(store, monkeypatch, gateway: Night, *, calls: int) -> dict:
    """The `pages` leg, then one `page_cards` pass whose window holds
    `calls` model calls (the turn is not what ends it)."""
    at = H.wall(store)
    H.run_pages(store, at)
    clock = gateway.clock
    monkeypatch.setattr(page_cards, "turn_clock", lambda: clock.mono)
    monkeypatch.setattr(page_cards, "window_clock", lambda: clock.at)
    monkeypatch.setattr(page_cards, "turn_s", lambda: 1e9)
    day = H.day_of(at)
    digest = replace(H.ctx(day, gateway), window_end=clock.at + calls * CALL_S - 1.0)
    return page_cards.nightly(store, digest, day, now=H.night_now(at))


def test_both_pairs_are_judged_before_the_first_card_call(store, monkeypatch) -> None:
    """More cards due than the window holds, and two same-due pairs: the
    two judgements are the night's first two calls."""
    pair(store, "Abe", 1)
    pair(store, "Cal", 1)
    others(store)
    gw = Night(Clock(H.wall(store)), {("*", "*"): cannot_tell})
    out = run_night(store, monkeypatch, gw, calls=4)
    assert out["due"] > 2, out
    assert [c[0] for c in gw.calls[:2]] == ["same", "same"], gw.calls
    assert set(out["same"]["judged"]) == {"abe|abe-oak", "cal|cal-oak"}
    assert out["night"]["unreached"] > 0, out["night"]


def test_a_pair_judged_last_night_is_not_judged_again_tonight(store, monkeypatch) -> None:
    """766: a ruling stands; the next night judges neither pair again, and
    every call it makes is a card."""
    pair(store, "Abe", 1)
    pair(store, "Cal", 1)
    others(store)
    gw = Night(Clock(H.wall(store)), {("*", "*"): cannot_tell})
    first = run_night(store, monkeypatch, gw, calls=3)
    assert set(first["same"]["judged"]) == {"abe|abe-oak", "cal|cal-oak"}
    tonight = Night(gw.clock, {})
    second = run_night(store, monkeypatch, tonight, calls=3)
    assert tonight.same() == [], tonight.calls
    assert tonight.cards(), tonight.calls
    assert second["same"]["judged"] == {}


def test_a_window_closed_after_one_judgement_leaves_the_second_first_tonight(
        store, monkeypatch) -> None:
    """The window holds one call: one pair is judged, the other stays due;
    tonight a newer pair that would rank ahead of it (names more alike)
    waits, and tonight's first call is the pair left over."""
    pair(store, "Abe", 1)
    pair(store, "Cal", 1)
    others(store)
    gw = Night(Clock(H.wall(store)), {("*", "*"): cannot_tell})
    first = run_night(store, monkeypatch, gw, calls=1)
    assert gw.calls == [("same", "Abe", "Abe Oak")], gw.calls
    assert first["same"]["unreached"] == ["cal|cal-oak"]
    assert not pages.load_page(store, "cal").get("merged_into")
    pair(store, "Benedict", 2)
    tonight = Night(gw.clock, {("*", "*"): cannot_tell})
    second = run_night(store, monkeypatch, tonight, calls=1)
    assert tonight.calls == [("same", "Cal", "Cal Oak")], tonight.calls
    assert second["same"]["unreached"] == ["benedict|benedict-oak"]


def test_a_merge_in_the_step_leaves_one_card_call_for_the_kept_page(
        store, monkeypatch) -> None:
    """Two pages judged one: the kept page is asked for its card once, the
    page merged into it never."""
    H.told_fact(store, "John", "built a boat-and-islands game that is not yet published",
                run_id="run-john")
    H.told_fact(store, "Jon Funk", "is someone Ryan asked whether I remembered",
                run_id="run-jon")
    H.question(store, "Who is the Jon/John Funk Ryan asked if I remembered, and how "
               "does he know him?", about="Jon Funk", at=H.wall(store))
    gw = Night(Clock(H.wall(store)), {("John", "Jon Funk"): same_on("Jon/John Funk")})
    out = run_night(store, monkeypatch, gw, calls=50)
    assert gw.calls[0] == ("same", "John", "Jon Funk"), gw.calls
    assert len(out["same"]["merged"]) == 1, out["same"]
    merged = H.events(store, page_same.EV_MERGED)[-1]
    keep = pages.load_page(store, merged["keep"])
    gone = pages.load_page(store, merged["gone"])
    assert gw.cards().count(keep["name"]) == 1, gw.calls
    assert gw.cards().count(gone["name"]) == 0, gw.calls
