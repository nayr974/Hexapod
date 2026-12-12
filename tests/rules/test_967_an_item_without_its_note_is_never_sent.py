"""BRIEF 967 (personality.md 3.6): AN AGENDA ITEM IS SENT WITH ITS NOTE OR NOT AT ALL.

Live, 12-04 to 12-11: 61 of 61 words calls framed "I have no particular thing
noted to say" (`l4.NO_WANT_FRAME`) were for a REAL agenda item whose key the
one resolver (`residents.note_for_key`) read as "", and none was spoken.

(a) An interest item resolves against every interest that still stands, not
    the producer's pool of the top three with evidence this week: the pool
    decides what MINTS an item. A retired, refuted or faded interest does not
    resolve (decision 393).
(b) A telling keyed by a folded page (`position.gta6` after gta6 -> gta-vi)
    resolves through `merged_into` to the keeper's telling, and is closed as a
    duplicate when the keeper holds its own item.
(c) At the collect an item whose note does not resolve is closed
    (`agenda.expired`, `reason: no_note`), so no words call is ever made for
    it; `NO_WANT_FRAME` stays for an urge with no item (219's pin, in
    `test_social_want_resolved_from_the_faculty.py`, is untouched).

Fixture words are invented here.
"""

from __future__ import annotations

import dataclasses
import time
from typing import Any

import pytest
from brain.social import l4
from brain.store import Store

from mind import agenda, interests, loom, pages, residents
from mind import position as P

WRITER = "test"
DAY = 86400.0
TOPIC = "Dragon Shield Sleeves"


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "hexapod-967.db") as s:
        yield s


# --------------------------------------------------------------- helpers


def _entry(state: dict, topic: str, *, at: float, charge: float) -> dict:
    interests.touch(state, topic, source=interests.SOURCE_THEME,
                    ref=f"mind.inner_life.mull:r-{interests.id_slug(topic)}", now=at)
    e = interests.find(state, topic)
    e["charge"] = charge
    return e


def _save_interests(store, state: dict) -> None:
    store.set("state", interests.STATE, {"json": state}, writer=WRITER)


def _minted_interest(store, now: float) -> agenda.Item:
    """One interest in the producer's pool, its item minted and on the agenda."""
    state = interests.empty_state()
    _entry(state, TOPIC, at=now - DAY, charge=0.3)
    _save_interests(store, state)
    (item,) = interests.agenda_items(store, now=now)
    ag = agenda.load(store, now=now)
    agenda.add(ag, item, now=now)
    agenda.save(store, ag)
    return item


def _items(store) -> list[dict[str, Any]]:
    got = store.get("state", agenda.STATE)
    return list(((got or {}).get("json") or {}).get("items") or ())


def _expired_rows(store) -> list[dict[str, Any]]:
    out = []
    for row in store.query("ledger", where={"source": agenda.LEDGER_SOURCE}, order="id"):
        payload = row.get("json") if isinstance(row, dict) else None
        if isinstance(payload, dict) and payload.get("event") == agenda.EVENT_EXPIRED:
            out.append(payload)
    return out


# ------------------------------------------------- (a) the interest's note


def test_an_interest_item_keeps_its_note_after_it_left_the_top_three(store):
    now = time.time()
    item = _minted_interest(store, now)
    #: Three stronger interests push it out of the producer's pool.
    state = interests.load(store)
    for topic in ("Barn owls", "Tom yum soup", "Against the Day"):
        _entry(state, topic, at=now - DAY, charge=0.99)
    _save_interests(store, state)
    later = now + 3 * DAY
    assert item.store_key not in {f"{interests.KEY_PREFIX}{e['id']}"
                                  for e in interests.producer_entries(store, now=later)}
    note = residents.note_for_key(store, item.store_key)
    assert TOPIC in note, note
    frame = l4.words_frame(subject=item.subject, origin=item.origin, why="opening",
                           note=note, store_key=item.store_key)
    assert l4.NO_WANT_FRAME not in frame and TOPIC in frame
    #: And past its week of evidence the note still stands: the window mints.
    assert TOPIC in residents.note_for_key(store, item.store_key)
    agenda.collect(store, now=later, writers=())
    assert [r["store_key"] for r in _items(store)] == [item.store_key]


@pytest.mark.parametrize("how", ["retired", "refuted", "faded"])
def test_an_interest_that_no_longer_stands_closes_its_item_and_sends_nothing(store, how):
    now = time.time()
    item = _minted_interest(store, now)
    state = interests.load(store)
    weak = interests.find(state, TOPIC)
    if how == "retired":
        strong = _entry(state, "Card sleeves for Dragon Shield decks", at=now, charge=0.9)
        interests.retire_into(strong, weak, now)
    elif how == "refuted":
        weak["charge"] = -0.4
    else:
        weak["status"] = interests.FADED
    _save_interests(store, state)
    assert residents.note_for_key(store, item.store_key) == ""

    agenda.collect(store, now=now + 60.0, writers=())
    assert _items(store) == [], "an item with no note stays on the agenda"
    rows = [r for r in _expired_rows(store) if r.get("topic") == item.store_key]
    assert len(rows) == 1, rows
    assert rows[0]["reason"] == agenda.NO_NOTE_WHY == "no_note"
    assert rows[0]["origin"] == interests.ORIGIN


# ------------------------------------------- (c) never a frame with nothing


def test_a_keyed_item_whose_note_does_not_resolve_makes_no_turn_request(store):
    """Through the writers 219's pin uses: a curiosity armed, its item built,
    then its row made unresolvable. After the collect nothing is left for the
    moment to make a candidate of, so no words call is ever submitted."""
    at = time.time()
    key = residents.arm_curiosity(
        store, now=at, faculty="loom", kind="loom", arm_id="loom-967abc", question=(
            "Whether the shelf he keeps meaning to fix is the one by the window."),
        watch_terms=["shelf"], refractory_s=600.0, expires_in_s=86400.0, person="id:Ryan")
    (built,) = loom.agenda_items(store, now=at)
    item = dataclasses.replace(built, origin="topic")
    ag = agenda.load(store, now=at)
    agenda.add(ag, item, now=at)
    agenda.save(store, ag)
    assert [c for c in (agenda.to_candidate(r, now=at) for r in _items(store)) if c]

    residents._write(store, key, {"status": "open", "origin": "loom"})
    assert residents.note_for_key(store, key) == ""
    agenda.collect(store, now=at + 1.0, writers=())
    assert [c for c in (agenda.to_candidate(r, now=at + 1.0) for r in _items(store))
            if c] == [], "an item with no note is still a candidate for a words call"
    (row,) = [r for r in _expired_rows(store) if r.get("topic") == key]
    assert row["reason"] == agenda.NO_NOTE_WHY


def test_an_item_with_no_key_is_not_read_and_stays(store):
    at = time.time()
    ag = agenda.load(store, now=at)
    agenda.add(ag, agenda.Item(subject="the shelf by the window", origin="topic",
                               best_moment=agenda.MOMENT_ANY), now=at)
    agenda.save(store, ag)
    agenda.collect(store, now=at + 1.0, writers=())
    assert len(_items(store)) == 1 and _expired_rows(store) == []


# ------------------------------------------------- (b) a folded page's telling


def _page(store, pid: str, name: str, *, call: str, brief: str, at: float,
          merged_into: str = "") -> None:
    from tests.rules.test_866_a_tested_view_rides_with_its_page import held, page_row

    row = page_row(pid, name, held(brief=brief, call=call))
    row["merged_into"] = merged_into
    assert pages.save_page(store, row, now=at)


FOLDED_BRIEF = "I think the sixth one will be worth the wait: the trailers show the care."
KEEPER_BRIEF = "I think GTA VI will set the bar for open worlds: the detail is unmatched."


def _folded_item(store, at: float) -> agenda.Item:
    """position.gta6 minted while gta6 stood, then gta6 folded into gta-vi."""
    _page(store, "gta6", "GTA 6", call="c-fold", brief=FOLDED_BRIEF, at=at)
    items = {i.store_key: i for i in P.agenda_items(store, now=at)}
    item = items[f"{P.TELL_PREFIX}gta6"]
    ag = agenda.load(store, now=at)
    agenda.add(ag, item, now=at)
    agenda.save(store, ag)
    _page(store, "gta6", "GTA 6", call="c-fold", brief=FOLDED_BRIEF, at=at + 1.0,
          merged_into="gta-vi")
    _page(store, "gta-vi", "GTA VI", call="c-keep", brief=KEEPER_BRIEF, at=at + 1.0)
    return item


def test_a_folded_pages_telling_resolves_its_keepers(store):
    at = time.time()
    item = _folded_item(store, at)
    P.harvest(store, now=at + 2.0)
    note = residents.note_for_key(store, item.store_key)
    assert KEEPER_BRIEF in note and FOLDED_BRIEF not in note, note
    #: Told through the keeper: the keeper's state is marked, not the fold's.
    assert P.told(store, item.store_key, now=at + 3.0)
    assert P.TOLD_FIELD in pages.load_page(store, "gta-vi")[P.FIELD]


def test_a_folded_pages_item_is_closed_as_a_duplicate_when_the_keeper_has_its_own(store):
    at = time.time()
    item = _folded_item(store, at)
    agenda.collect(store, now=at + 2.0, writers=(P,))
    keys = [r["store_key"] for r in _items(store)]
    assert keys == [f"{P.TELL_PREFIX}gta-vi"], keys
    (row,) = [r for r in _expired_rows(store) if r.get("topic") == item.store_key]
    assert row["reason"] == agenda.DUPLICATE_WHY == "duplicate"
    keeper = next(r for r in _items(store) if r["store_key"] == f"{P.TELL_PREFIX}gta-vi")
    from mind.candidates import ref_for

    assert row["kept"] == ref_for(str(keeper["id"]))
