"""BRIEF 570: the card pass runs until the window's end.

The 11-20 08:45Z window: 22 cards were due; 16 calls were made at about 49 s
each, 11 cards written, 1 failed, and 10 were unreached when the leg's 780 s
wall ended it, with the window done at 09:01:13Z and two hours forty of it
unused. The bound is the window's end, as 561 made it for holds.

Now a pass whose turn (`page_cards.turn_s`) runs out with pages still due
YIELDS (`nightly.YIELD_KEY`); the pool does not stamp it and offers it again
after every other pending leg (`NightlyPool.run`), until nothing is due or
the window (`Digest.window_end`) ends. The tests run the REAL pool and the
REAL card leg on a fake clock: every scripted call moves it 49 s, and both
the turn's clock and the window's clock read it (no real sleeps). The last
test is (3)'s fix: a question the old budget archived whose line the writer
reworded is retired, not left on a reason that archives nothing.
"""

from __future__ import annotations

from dataclasses import replace
from typing import Any

import pytest
from brain.store import Store
from mind.nightly import DONE, Digest, Faculty, NightlyPool

from mind import curiosity, page_cards, pages, residents
from tests.rules import pages_harness as H

#: Thirty people, one fact each: thirty pages, thirty cards due.
NAMES = ("Allison", "Bertram", "Cordelia", "Desmond", "Eloise", "Fitzgerald", "Gwendolyn",
         "Horatio", "Imogen", "Jasper", "Katarina", "Leopold", "Marguerite", "Nathaniel",
         "Ophelia", "Percival", "Quentin", "Rosalind", "Sebastian", "Theodora", "Ulysses",
         "Valentina", "Winifred", "Xavier", "Yolanda", "Zebedee", "Archibald", "Beatrix",
         "Cornelius", "Dorothea")
CALL_S = 49.0
HOURS_3 = 3 * 3600.0
OLD_BUDGET_WHY = "over the durable budget (8)"


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "pages-570.db") as handle:
        yield handle


class Clock:
    """One fake clock for the turn (monotonic) and the window (epoch)."""

    def __init__(self, wall: float) -> None:
        self.mono = 1000.0
        self.at = wall

    def tick(self, s: float) -> None:
        self.mono += s
        self.at += s

    def wall(self) -> float:
        return self.at


class Timed(H.Gateway):
    """Every call takes `CALL_S` on the fake clock, then answers a card."""

    def __init__(self, clock: Clock) -> None:
        super().__init__()
        self.clock = clock

    def complete_json(self, messages, schema, **kw):
        self.calls.append({"messages": list(messages), "consumer": kw.get("consumer")})
        self.clock.tick(CALL_S)
        return any_card(messages)


def any_card(messages: Any) -> dict[str, Any]:
    tok, line = next(iter(H.shown_rows(messages).items()))
    return {"gist": "someone he knows", "gist_from": [1],
            "summary": "Someone he knows.", "summary_from": [1],
            "known": [{"text": line[:80] or "someone he knows", "refs": [tok]}],
            "missing": [], "unsure": [], "not_about": []}


def thirty_due(store, monkeypatch, n: int = 30) -> tuple[float, Clock]:
    at = H.wall(store)
    for i, who in enumerate(NAMES[:n]):
        H.told_fact(store, who, f"{who} is his friend from the climbing gym", run_id=f"run-{i}")
    H.run_pages(store, at)
    assert len(page_cards.due_pages(store, now=H.night_now(at))) == n
    clock = Clock(H.night_now(at))
    monkeypatch.setattr(page_cards, "turn_clock", lambda: clock.mono)
    monkeypatch.setattr(page_cards, "window_clock", clock.wall)
    monkeypatch.setattr(page_cards, "run_clock", lambda: H.night_now(at))
    return at, clock


def window(store, at: float, clock: Clock, gw: Timed, *, length_s: float,
           later: Any = None) -> dict[str, dict[str, Any]]:
    """The real pool over the real card leg (and `later`, ORDER 70, after
    it), one slot, in a window `length_s` long on the fake clock."""
    legs = [Faculty(name="page_cards", run=page_cards.nightly, timeout_s=900.0,
                    tier="a", priority=2, order=62)]
    if later is not None:
        legs.append(Faculty(name="later", run=later, timeout_s=60.0, order=70))
    pool = NightlyPool(faculties=legs, size=1)

    def runner(f: Faculty, st, digest: Digest, day):
        ctx = replace(digest, gateway=gw if f.name == "page_cards" else None,
                      tier=f.tier, priority=f.priority)
        return (DONE, dict(f.run(st, ctx, day)), dict(ctx.data), 0)

    pool._runner = runner
    pool.window_end = clock.wall() + length_s
    out = pool.run(store, target_date=H.day_of(at), resume=False, now=clock.wall)
    return {f["name"]: f for f in out["faculties"]}


# ------------------------------------- 1. thirty cards in three hours, all written


def test_thirty_due_cards_at_49_s_each_in_a_three_hour_window_are_all_written(
        store, monkeypatch) -> None:
    """30 x 49 s is 1,470 s, past one 780 s turn: the leg yields after its
    first pass and the pool offers it again; every card is written, nothing
    is left due. MUTATION: drop the re-offer in `NightlyPool.run` (`again`)
    and the leg is stamped after 16 cards."""
    at, clock = thirty_due(store, monkeypatch)
    gw = Timed(clock)

    runs = window(store, at, clock, gw, length_s=HOURS_3)

    cards = runs["page_cards"]
    assert cards["state"] == DONE, cards
    assert len(cards["outcome"]["written"]) == 30, cards["outcome"]
    assert cards["outcome"]["unreached"] == []
    assert cards["outcome"]["passes"] >= 2, "more than one turn of work"
    assert len(gw.calls) == 30
    assert page_cards.due_pages(store, now=H.night_now(at)) == []


# ------------------------------- 2. the window ends mid-pass: the rest first next night


def test_a_window_that_ends_mid_pass_leaves_the_rest_due_and_first_next_night(
        store, monkeypatch) -> None:
    """A window of 1,000 s: the first pass writes 16 by its turn, the second
    starts calls only while the window is open, and the pages it does not
    reach stay due, marked to go first the next night, before a page that
    would otherwise sort ahead of them. MUTATION: drop `closed()` from the
    loop in `page_cards.nightly` and the second pass writes them all."""
    at, clock = thirty_due(store, monkeypatch)
    gw = Timed(clock)

    runs = window(store, at, clock, gw, length_s=1000.0)

    out = runs["page_cards"]["outcome"]
    assert runs["page_cards"]["state"] == DONE
    left = list(out["unreached"])
    assert 0 < len(left) < 30 - 16, out
    assert len(out["written"]) + len(left) == 30
    for pid in left:
        page = pages.load_page(store, pid)
        assert page_cards.wants_card(page) and not page_cards.has_card(page)
        assert page.get("unreached_at"), pid

    #: The next night: a new page, never written, is due too; the pages the
    #: window did not reach go before it.
    H.told_fact(store, "Zinnia", "Zinnia is his friend from the climbing gym", run_id="run-z")
    H.run_pages(store, at)
    nxt = [str(p["id"]) for p in page_cards.due_pages(store, now=H.night_now(at))]
    assert "zinnia" in nxt
    assert nxt[:len(left)] == [p for p in nxt if p in set(left)]
    assert set(nxt[:len(left)]) == set(left)


# ----------------------------- 3. a later leg still runs between the card passes


def test_a_later_leg_still_runs_when_the_card_leg_has_more_than_one_pass(
        store, monkeypatch) -> None:
    """One slot: the card leg yields after its first turn and the later leg
    (ORDER 70) runs BEFORE its second pass, not after the whole of it.
    MUTATION: put a yielded leg at the FRONT of `pending` and `later` sees
    all thirty calls made."""
    at, clock = thirty_due(store, monkeypatch)
    gw = Timed(clock)
    seen: list[int] = []

    def later(st, digest, day):
        seen.append(len(gw.calls))
        return {"ok": True}

    runs = window(store, at, clock, gw, length_s=HOURS_3, later=later)

    assert runs["later"]["state"] == DONE
    assert len(seen) == 1 and 0 < seen[0] < 30, seen
    assert len(runs["page_cards"]["outcome"]["written"]) == 30


# ---------------- (3) a reworded line's question, archived by the old budget


def test_a_reworded_gap_retires_the_question_the_old_budget_archived(store) -> None:
    """11-20: five of the eighteen stayed on the old budget's reason because
    the card was rewritten with those missing lines REWORDED: the new words
    armed new rows, the old entries fell out of `asks`, and `retire_filled`
    skipped the old rows as not open. Now such a row is retired as `gap
    filled`, with its drop row. MUTATION: drop `or evicted(row)` in
    `page_cards.retire_filled`."""
    at = H.wall(store)
    H.told_fact(store, "Allison", "Allison is his partner", run_id="run-a")
    H.told_fact(store, "Allison", "Allison works at the clinic", kind="life", run_id="run-b")
    known = [("She is his partner", ["Allison is his partner"])]
    H.night(store, at, H.Gateway(H.card_reply(known=known, missing=["Thai dishes."],
                                              gist="Allison: his partner",
        summary="She is his partner.")))
    (old_key, _), = [(k, r) for k, r in curiosity.open_rows(store)
                     if r.get("origin") == page_cards.ASK_ORIGIN]
    residents.drop_curiosity(store, old_key, at + 10.0, OLD_BUDGET_WHY)

    H.told_fact(store, "Allison", "Allison likes spicy food", kind="life", run_id="run-c")
    H.night(store, at, H.Gateway(H.card_reply(
        known=known, missing=["The specific Thai dishes she likes."],
        gist="Allison: his partner",
        summary="She is his partner.")))

    old = store.get("state", old_key)["json"]
    assert old["status"] == "archived" and old["archived_why"] == page_cards.GAP_FILLED, old
    (ask,) = pages.load_page(store, "allison")["asks"].values()
    assert ask["key"] != old_key and ask["line"] == "The specific Thai dishes she likes."
    assert curiosity.is_open(store.get("state", ask["key"])["json"])
    kinds = [r["json"]["kind"] for r in store.query("ledger", order="id")
             if (r.get("json") or {}).get("event") == "curiosity.drop"]
    assert kinds[-1] == page_cards.GAP_FILLED
