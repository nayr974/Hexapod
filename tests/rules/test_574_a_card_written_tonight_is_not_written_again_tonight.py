"""BRIEF 574: a card written tonight is not written again tonight.

The 11-21 08:45Z window reported 33 card calls against 26 due over two
passes (570's re-offer). The question was WHY a page written in the first
pass was still due in the second. Read in the code, a write spends every arm
of `page_cards.wants_card`: `card_at` is stamped (the bar is raised from
it), `dirty` is set from the rows the call was not shown, the jumps are
cleared, `unreached_at` is dropped; and a pass's own link rulings raise a
neighbour by `page_links.LINKED_JUMP` (0.25, once), under the 3.0 bar a
write leaves. What makes a page written in the first pass due in the second
is a row FILED to it after its write (`pages.file`): by the brain's tools
while the window runs, or by a later page's `not_about` naming it. That is
new, and it is rightly due.

These tests run the REAL pool and the REAL card leg on a fake clock (49 s a
call, both the turn's clock and the window's): 26 carded pages due again by
the pressure of link proposals (3.9 (b), the 11-21 night's shape), ruled in
the pass itself (kept with a reason, or refused), so the rulings' nudges run.
"""

from __future__ import annotations

from dataclasses import replace
from typing import Any

import pytest
from brain.store import Store
from mind.nightly import DONE, Digest, Faculty, NightlyPool

from mind import page_cards, page_links, pages
from tests.rules import pages_harness as H

NAMES = ("Allison", "Bertram", "Cordelia", "Desmond", "Eloise", "Fitzgerald", "Gwendolyn",
         "Horatio", "Imogen", "Jasper", "Katarina", "Leopold", "Marguerite", "Nathaniel",
         "Ophelia", "Percival", "Quentin", "Rosalind", "Sebastian", "Theodora", "Ulysses",
         "Valentina", "Winifred", "Xavier", "Yolanda", "Zebedee")
CALL_S = 49.0
HOURS_3 = 3 * 3600.0
DAYS_2 = 2 * 86400.0


class Clock:
    def __init__(self, wall: float) -> None:
        self.mono = 1000.0
        self.at = wall

    def wall(self) -> float:
        return self.at


def card(messages: Any) -> dict[str, Any]:
    """A card from the first row shown, and a ruling on every proposed link
    shown: an even-numbered proposal kept with a reason, an odd one refused."""
    import re

    body = messages[-1]["content"]
    tok, line = next(iter(H.shown_rows(messages).items()))
    links = [{"to": t, "keep": int(t[1:]) % 2 == 0, "why": "they climb together",
              "refs": [tok]} for t in re.findall(r"^\[(l\d+)\]", body, flags=re.M)]
    return {"gist": "someone he knows", "gist_from": [1],
            "summary": "Someone he knows.", "summary_from": [1],
            "known": [{"text": line[:80] or "someone he knows", "refs": [tok]}],
            "missing": [], "unsure": [], "not_about": [], "links": links}


class Timed(H.Gateway):
    """Every call takes `CALL_S` on the fake clock; records the page asked."""

    def __init__(self, clock: Clock | None = None) -> None:
        super().__init__()
        self.clock = clock
        self.pages: list[str] = []

    def complete_json(self, messages, schema, **kw):
        self.calls.append({"consumer": kw.get("consumer")})
        head = messages[-1]["content"].splitlines()[0]
        self.pages.append(head.removeprefix("Page: ").split(" (")[0])
        if self.clock is not None:
            self.clock.mono += CALL_S
            self.clock.at += CALL_S
        return card(messages)


@pytest.fixture()
def carded(tmp_path, monkeypatch):
    """26 pages carded on one night; two days on, each holds two link
    proposals (a ring), so each is due again by its want against its bar."""
    with Store.open(tmp_path / "pages-574.db") as store:
        at = H.wall(store)
        for i, who in enumerate(NAMES):
            #: BRIEF 935: a keep cites a row about both pages: each names its
            #: two neighbours in the ring of proposals below.
            prev, nxt = NAMES[i - 1], NAMES[(i + 1) % len(NAMES)]
            H.told_fact(store, who, f"{who} is his friend from the climbing gym, "
                        f"with {prev} and {nxt}", run_id=f"run-{i}")
        first = H.night(store, at, Timed())
        assert len(first["written"]) == 26, first
        later = H.night_now(at) + DAYS_2
        ids = sorted(str(p["id"]) for p in pages.all_pages(store))
        assert page_cards.due_pages(store, now=later) == [], "the control: nothing due"
        for a, b in zip(ids, [*ids[1:], ids[0]], strict=True):
            assert page_links.propose_pair(store, a, b, 0.8, now=later)
        assert len(page_cards.due_pages(store, now=later)) == 26
        clock = Clock(later)
        monkeypatch.setattr(page_cards, "turn_clock", lambda: clock.mono)
        monkeypatch.setattr(page_cards, "window_clock", clock.wall)
        monkeypatch.setattr(page_cards, "run_clock", lambda: later)
        yield store, later, clock


def window(store, later: float, clock: Clock, gw: Timed, *, between: Any = None
           ) -> dict[str, dict[str, Any]]:
    """The real pool over the real card leg, one slot, and `between` (ORDER
    70), which runs after the card leg's first pass and before its second."""
    legs = [Faculty(name="page_cards", run=page_cards.nightly, timeout_s=900.0,
                    tier="a", priority=2, order=62)]
    if between is not None:
        legs.append(Faculty(name="between", run=between, timeout_s=60.0, order=70))
    pool = NightlyPool(faculties=legs, size=1)

    def runner(f: Faculty, st, digest: Digest, day):
        ctx = replace(digest, gateway=gw if f.name == "page_cards" else None,
                      tier=f.tier, priority=f.priority)
        return (DONE, dict(f.run(st, ctx, day)), dict(ctx.data), 0)

    pool._runner = runner
    pool.window_end = clock.wall() + HOURS_3
    out = pool.run(store, target_date=H.day_of(later), resume=False, now=clock.wall)
    return {f["name"]: f for f in out["faculties"]}


def first_pass_written(store) -> list[str]:
    """The pages the yielded first pass wrote (its record, `record_pass`)."""
    return list(store.get("state", pages.PASS_STATE)["json"]["last_cards"]["written"])


def test_a_page_written_in_pass_one_with_nothing_new_is_not_due_in_pass_two(carded) -> None:
    """Between the passes, every page the first pass wrote is NOT due: its
    write spent what made it due (the proposals' jumps, `card_at` raising the
    bar), and the rulings' nudges to its neighbours stay under the bar.
    MUTATION: keep the jumps a rewrite answered (drop `page["jumps"] = []` in
    `page_cards.apply_reply`) and every first-pass page is due again."""
    store, later, clock = carded
    gw = Timed(clock)
    still_due: dict[str, list[str]] = {}

    def between(st, digest, day):
        written = first_pass_written(st)
        assert 0 < len(written) < 26, written
        for pid in written:
            page = pages.load_page(st, pid)
            if page_cards.wants_card(page, later):
                still_due[pid] = [str(j.get("why")) for j in page.get("jumps") or ()]
        return {"ok": True, "written": len(written)}

    runs = window(store, later, clock, gw, between=between)

    assert runs["between"]["state"] == DONE, runs["between"]
    assert still_due == {}, still_due
    nudged = [p for p in pages.all_pages(store)
              if any(j.get("why") == page_links.LINKED_JUMP_WHY for j in p.get("jumps") or ())]
    assert nudged, "the pass's kept links nudged their neighbours (the path is exercised)"


def test_a_page_that_receives_a_filed_row_between_the_passes_is_due(carded) -> None:
    """A fact he tells about a page the first pass wrote, filed while the
    window runs: that page is due again, and the second pass writes it over
    the new row. 27 calls for 26 distinct pages. MUTATION: drop the `dirty`
    arm from `page_cards.wants_card` and it is not written again (26 calls)."""
    store, later, clock = carded
    gw = Timed(clock)
    told: list[str] = []

    def between(st, digest, day):
        pid = first_pass_written(st)[0]
        page = pages.load_page(st, pid)
        H.told_fact(st, str(page["name"]), f"{page['name']} moved to Squamish",
                    kind="life", run_id="run-between")
        assert page_cards.wants_card(pages.load_page(st, pid), later)
        told.append(pid)
        return {"ok": True}

    runs = window(store, later, clock, gw, between=between)

    out = runs["page_cards"]["outcome"]
    (pid,) = told
    name = str(pages.load_page(store, pid)["name"])
    assert gw.pages.count(name) == 2, gw.pages
    assert len(gw.calls) == 27 == out["calls"], (len(gw.calls), out["calls"])
    assert out["night"]["due"] == 26 and out["night"]["written"] == 26, out["night"]
    assert not page_cards.wants_card(pages.load_page(store, pid), later)


def test_a_night_of_two_passes_over_26_due_pages_with_nothing_new_makes_26_calls(
        carded) -> None:
    """26 due at 49 s a call: the first pass writes 16 in its 780 s turn and
    yields; the second writes the ten it did not reach and none of the
    sixteen again. 26 calls, each page asked once, nothing left due.
    MUTATION: keep the jumps a rewrite answered (drop `page["jumps"] = []` in
    `page_cards.apply_reply`) and the second pass writes the sixteen again."""
    store, later, clock = carded
    gw = Timed(clock)

    runs = window(store, later, clock, gw)

    cards = runs["page_cards"]
    out = cards["outcome"]
    assert cards["state"] == DONE, cards
    assert out["passes"] == 2, out["passes"]
    assert len(gw.calls) == 26 == out["calls"], (len(gw.calls), out["calls"])
    assert sorted(gw.pages) == sorted(set(gw.pages)), gw.pages
    assert out["night"] == {"due": 26, "written": 26, "held": 0, "unreached": 0,
                            "failed": 0}, out["night"]
    assert page_cards.due_pages(store, now=later) == []
