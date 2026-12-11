"""BRIEF 575: an empty card is never stored, and a reply is never dropped at the yield.

The 11-21 08:45Z window (gx10-1's ledger): 33 card calls, 23 `page.revised`
rows, and 5 of those rows held a card whose gist and summary were 0
characters. A `page.revised` row holds the card AS IT WAS before the write
(`record_version`), so an empty card there is one the store held: written by
a reply whose gist and summary were "" (the schema let them be) or were
refused in code (`read_reply`: resting on no known line kept), and stored
all the same. Now such a reply is NOT A CARD (`card_refused`): a failed
call, asked again once (553), then `card_failed`, the old card kept, no
`page.revised`, and every empty card already stored is due (`empty_card`).

The ten calls with no revision are not replies dropped at the yield: every
reply in hand is written before the loop reads the wall again, and a call
that returned a card makes no `page.revised` row when it is the page's
FIRST card (`apply_reply`: nothing to keep) or changed no line
(`record_version`). The last two tests pin the yield and the count on the
real pool and the real card leg, on a fake clock.
"""

from __future__ import annotations

import logging
from dataclasses import replace
from typing import Any

import jsonschema
import pytest
from brain.store import Store
from mind.nightly import DONE, YIELD_KEY, Digest, Faculty, NightlyPool

from mind import page_cards, pages
from tests.rules import pages_harness as H

PARTNER = "Allison is his partner"
CLINIC = "Allison works at the clinic"
NURSE = "Allison is a nurse at the clinic"
GIST = "Allison: his partner"
SUMMARY = "Allison is his partner, and she works at a clinic in the town."
CALL_S = 49.0
HOURS_3 = 3 * 3600.0
NAMES = ("Allison", "Bertram", "Cordelia", "Desmond", "Eloise", "Fitzgerald", "Gwendolyn",
         "Horatio", "Imogen", "Jasper", "Katarina", "Leopold", "Marguerite", "Nathaniel",
         "Ophelia", "Percival", "Quentin", "Rosalind", "Sebastian", "Theodora")


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "pages-575.db") as handle:
        yield handle


def revisions(store) -> list[dict[str, Any]]:
    return [r["json"] for r in store.query("ledger", order="id")
            if (r.get("json") or {}).get("event") == pages.EV_REVISED]


def whole(messages: Any) -> dict[str, Any]:
    return H.card_reply(known=[("She is his partner", [PARTNER])], gist=GIST,
                        summary=SUMMARY)(messages)


def carded(store) -> tuple[float, dict[str, Any]]:
    """Allison's page with a whole card, then a fact filed that makes it due."""
    at = H.wall(store)
    H.told_fact(store, "Allison", PARTNER, run_id="run-a")
    H.told_fact(store, "Allison", CLINIC, kind="life", run_id="run-b")
    H.night(store, at, H.Gateway(whole))
    before = pages.load_page(store, "allison")
    assert before["gist"] == GIST and before["summary"] == SUMMARY
    H.told_fact(store, "Allison", NURSE, run_id="run-c")
    H.run_pages(store, at)
    assert page_cards.wants_card(pages.load_page(store, "allison"), H.night_now(at))
    return at, before


# ------------------------- 1. a reply with an empty gist is refused, the card kept

EMPTY = [
    pytest.param({"gist": ""}, id="empty-gist"),
    pytest.param({"gist": "   \n "}, id="blank-gist"),
    pytest.param({"summary": ""}, id="empty-summary"),
    pytest.param({"gist_from": [], "summary_from": []}, id="refused-in-code"),
]


@pytest.mark.parametrize("hole", EMPTY)
def test_an_empty_card_reply_is_refused_the_old_card_stays_and_the_page_stays_due(
        store, caplog, hole) -> None:
    """Both calls (553's one retry) answer a card with no gist (or no
    summary, or one refused in code): nothing of the card moves, no
    `page.revised` is written, the page is still due and goes first the next
    night, and each refused call is one WARNING (555). MUTATION: drop the
    `card_refused` guard in `apply_reply` and pass `check=None` in
    `nightly`, and the empty card is stored with a revision."""
    at, before = carded(store)
    rows = len(revisions(store))

    def empty(messages: Any) -> dict[str, Any]:
        reply = H.card_reply(known=[("She is his partner", [PARTNER]),
                                    ("She is a nurse", [NURSE])],
                             gist=GIST, summary=SUMMARY)(messages)
        return {**reply, **hole}

    gw = H.Gateway(empty, empty)
    with caplog.at_level(logging.WARNING):
        out = H.run_cards(store, at, gw)

    page = pages.load_page(store, "allison")
    assert len(gw.calls) == 2, "asked again once"
    assert page["gist"] == GIST and page["summary"] == SUMMARY
    assert page_cards.card_view(page) == page_cards.card_view(before), "the old card stays"
    assert page["rev"] == before["rev"] and page["card_at"] == before["card_at"]
    assert len(revisions(store)) == rows, "no page.revised for a reply that is not a card"
    assert out["written"] == [] and page_cards.EMPTY_CARD in out["failed"]["allison"]
    #: BRIEF 955: refused on these members, it is not asked again on them;
    #: a member it did not hold makes it due (test_955).
    assert page[page_cards.REFUSED_ON] == sorted(H.refs(page))
    assert not page_cards.wants_card(page, H.night_now(at)), "not again on the same rows"
    assert page.get("card_failed_at") and page["card_try"]["outcome"] == "failed"
    assert [t["error"] for t in page["card_try"]["tries"]] == [page_cards.EMPTY_CARD] * 2
    warned = [r for r in caplog.records
              if r.levelno == logging.WARNING and page_cards.EMPTY_CARD in r.getMessage()]
    assert len(warned) == 2 and all("page allison" in r.getMessage() for r in warned)


def test_a_retry_that_answers_a_whole_card_is_written(store) -> None:
    """The one retry names why: a whole second reply is the card."""
    at, _ = carded(store)
    gw = H.Gateway(lambda m: {**whole(m), "gist": ""}, H.card_reply(
        known=[("She is a nurse at the clinic", [NURSE])], gist="Allison: a nurse",
        summary="Allison is his partner and a nurse."))

    out = H.run_cards(store, at, gw)

    assert out["written"] == ["allison"] and out["failed"] == {}
    assert "was not a card" in gw.calls[1]["messages"][-1]["content"]
    assert pages.load_page(store, "allison")["gist"] == "Allison: a nurse"


# ----------------------------------- 2. the schema: non-empty, and first


def test_the_schema_rejects_an_empty_gist_and_summary_and_puts_them_first() -> None:
    """MUTATION: drop either `minLength` and its arm fails; put `gist_from`
    back between them and the order fails."""
    check = jsonschema.Draft202012Validator(page_cards.CARD_SCHEMA)
    reply = {"gist": GIST, "summary": SUMMARY, "gist_from": [1], "summary_from": [1],
             "known": [{"text": "She is his partner", "refs": ["r1"]}], "missing": [],
             "unsure": [], "not_about": []}
    check.validate(reply)
    for member in ("gist", "summary"):
        with pytest.raises(jsonschema.ValidationError):
            check.validate({**reply, member: ""})
    props = list(page_cards.CARD_SCHEMA["properties"])
    assert props[:2] == ["gist", "summary"]
    assert page_cards.CARD_SCHEMA["required"][:2] == ["gist", "summary"]


# ----------------------------- 3. an empty card already stored is due again


def test_an_empty_card_in_the_store_is_due_first_and_written_over(store) -> None:
    """The store the 11-21 window left: a carded page with no gist and no
    summary, not dirty, its want under its bar. The landing makes it due
    (read off the row, nothing rewritten) and it goes with the never-written;
    a whole card replaces it and the empty one is the version kept.
    MUTATION: drop `empty_card(page)` from `wants_card`."""
    at = H.wall(store)
    H.told_fact(store, "Allison", PARTNER, run_id="run-a")
    H.told_fact(store, "Bertram", "Bertram is his friend from the gym", run_id="run-b")
    H.night(store, at, H.Gateway(whole, H.card_reply(
        known=[("He climbs", ["Bertram is his friend"])], gist="Bertram: a friend",
        summary="Bertram is his friend from the gym.")))
    page = pages.load_page(store, "allison")
    page["gist"], page["summary"] = "", ""
    pages.save_page(store, page, now=H.night_now(at))
    now = H.night_now(at)
    assert not page_cards.wants_card(pages.load_page(store, "bertram"), now)

    assert [p["id"] for p in page_cards.due_pages(store, now=now)] == ["allison"]

    out = H.run_cards(store, at, H.Gateway(whole))
    assert out["written"] == ["allison"]
    assert pages.load_page(store, "allison")["gist"] == GIST
    (rev,) = revisions(store)
    assert rev["card"]["gist"] == "" and rev["changes"]["gist"]["now"] == GIST
    assert page_cards.due_pages(store, now=now) == []


# ------------------------------------------- the real pool on a fake clock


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


def name_in(messages: Any) -> str:
    user = "\n".join(str(m.get("content") or "") for m in messages if m.get("role") == "user")
    (name,) = [n for n in NAMES if f"{n} is his friend" in user]
    return name


class Timed(H.Gateway):
    """Every call takes `CALL_S` on the fake clock; `answer(name, messages)`
    is the reply. Records which page each call was for, and whether its
    reply was a whole card."""

    def __init__(self, clock: Clock, answer: Any) -> None:
        super().__init__()
        self.clock = clock
        self.answer = answer
        self.whole: list[bool] = []

    def complete_json(self, messages, schema, **kw):
        name = name_in(messages)
        self.calls.append({"name": name, "consumer": kw.get("consumer")})
        self.clock.tick(CALL_S)
        reply = self.answer(name, messages)
        self.whole.append(bool(reply["gist"].strip() and reply["summary"].strip()))
        return reply


def card(name: str, messages: Any, *, gist: str) -> dict[str, Any]:
    tok, line = next(iter(H.shown_rows(messages).items()))
    return {"gist": f"{name}: {gist}", "gist_from": [1], "summary": f"{name} is {gist}.",
            "summary_from": [1], "known": [{"text": line[:80], "refs": [tok]}],
            "missing": [], "unsure": [], "not_about": []}


def due_people(store, monkeypatch, n: int) -> tuple[float, Clock]:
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


def test_a_wall_that_falls_during_the_third_call_stores_that_card_and_yields_after_it(
        store, monkeypatch) -> None:
    """A turn of 2.5 calls: the third call starts inside it and returns past
    it. Its card is written, THEN the pass yields with the other two due.
    The wall is read between calls, never between a reply and its write.
    MUTATION: read the wall after `ask` returns (mark the page unreached and
    `continue` when the turn is spent) and the third card is dropped."""
    at, clock = due_people(store, monkeypatch, 5)
    monkeypatch.setattr(page_cards, "turn_s", lambda: 2.5 * CALL_S)
    gw = Timed(clock, lambda name, m: card(name, m, gist="his climbing friend"))
    order = [str(p["id"]) for p in page_cards.due_pages(store, now=H.night_now(at))]
    day = H.day_of(at)
    ctx = replace(H.ctx(day, gw), window_end=clock.wall() + HOURS_3)

    out = page_cards.nightly(store, ctx, day, now=H.night_now(at))

    assert len(gw.calls) == 3
    assert out[YIELD_KEY] is True, "yields, with the window open and pages due"
    assert out["written"] == order[:3], out
    third = pages.load_page(store, order[2])
    assert page_cards.has_card(third) and third["gist"].endswith("his climbing friend")
    assert out["unreached"] == order[3:]
    assert all(not page_cards.has_card(pages.load_page(store, p)) for p in order[3:])


def test_a_two_pass_night_makes_a_revision_for_every_call_that_returned_a_whole_card(
        store, monkeypatch) -> None:
    """Twenty carded pages, each due again by a fact filed since its card;
    one in four answers an empty gist (twice: 553's retry). Over a night of
    two passes on the real pool, the `page.revised` rows are exactly the
    calls that returned a whole card, each its page's one revision.
    MUTATION: drop the `card_refused` guard (and `check`) and each empty
    reply is stored with a revision of its own."""
    at, clock = due_people(store, monkeypatch, 20)
    first = H.Gateway(*[lambda m: card(name_in(m), m, gist="his climbing friend")] * 20)
    H.run_cards(store, at, first)
    assert len(revisions(store)) == 0, "a first card keeps no previous version"
    for i, who in enumerate(NAMES[:20]):
        H.told_fact(store, who, f"{who} lives near the river", kind="life", run_id=f"run-r{i}")
    H.run_pages(store, at)
    assert len(page_cards.due_pages(store, now=H.night_now(at))) == 20
    empty = set(NAMES[::4])

    def answer(name: str, messages: Any) -> dict[str, Any]:
        reply = card(name, messages, gist="his friend by the river")
        return {**reply, "gist": ""} if name in empty else reply

    gw = Timed(clock, answer)
    legs = [Faculty(name="page_cards", run=page_cards.nightly, timeout_s=900.0,
                    tier="a", priority=2, order=62)]
    pool = NightlyPool(faculties=legs, size=1)

    def runner(f: Faculty, st, digest: Digest, day):
        ctx = replace(digest, gateway=gw, tier=f.tier, priority=f.priority)
        return (DONE, dict(f.run(st, ctx, day)), dict(ctx.data), 0)

    pool._runner = runner
    pool.window_end = clock.wall() + HOURS_3
    got = {f["name"]: f for f in pool.run(store, target_date=H.day_of(at), resume=False,
                                         now=clock.wall)["faculties"]}

    outcome = got["page_cards"]["outcome"]
    assert outcome["passes"] >= 2, "more than one turn of work"
    rows = revisions(store)
    assert len(rows) == sum(gw.whole) == 20 - len(empty)
    #: Each empty reply is asked again once, while the turn has room (553).
    assert 20 < len(gw.calls) <= 20 + len(empty)
    assert sorted(r["page"] for r in rows) == sorted(
        n.lower() for n in NAMES[:20] if n not in empty)
    assert set(outcome["failed"]) == {n.lower() for n in empty}
    for name in empty:
        page = pages.load_page(store, name.lower())
        assert page["gist"] == f"{name}: his climbing friend", "the old card stays"
