"""BRIEF 752: THE INTEREST PRODUCER (design `docs/research/what-it-brings-up-
design-2026-12-01.md` 3.3 row D and section 7 row D).

737: 133 interests and no agenda writer for any of them. A top interest or a
strong taste with evidence in the last seven days now yields one agenda item,
code only, its grounds the entry's own evidence refs, told as something it has
been into; one with no evidence this week yields nothing; priced by 740's
settings (`price.base.interest`).

Each test fails on d49fc9185 (no `interests.agenda_items`, no setting).
Fixture words are the live row's (gx10-1, read-only, 2026-12-03: "Dragon
Shield Sleeves", charge 0.99, its evidence ending in turn 47967).
"""

from __future__ import annotations

import pathlib
import time

import pytest
from brain.store import Store
from mind.common import iso

from mind import agenda, interests, prices, telling

WRITER = "test"
DAY = 86400.0


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as s:
        yield s


def _his_turn(store, text):
    return int(store.append("turns", {"session_id": "reachy", "role": "user",
                                      "source": "voice", "text": text, "run_id": "r752"},
                            writer=WRITER))


def _entry(state, topic, refs, *, at):
    for ref in refs:
        interests.touch(state, topic, source=interests.SOURCE_THEME, ref=ref, now=at)
    e = interests.find(state, topic)
    e["charge"] = 0.99
    return e


def _seed(store, now, *, fresh_at, stale_at):
    told = _his_turn(store, "All those magic cards I talked to you about.")
    state = interests.empty_state()
    _entry(state, "Dragon Shield Sleeves",
           ["mind.inner_life.mull:rb359705d307f", f"turn:{told}"], at=fresh_at)
    _entry(state, "Bird migration", ["mind.inner_life.mull:r0a7477b3c6a4"], at=stale_at)
    store.set("state", interests.STATE, {"json": state}, writer=WRITER)
    return told


def test_a_top_interest_with_evidence_this_week_yields_one_item_with_its_refs(store):
    now = time.time()
    told = _seed(store, now, fresh_at=now - 2 * DAY, stale_at=now - 9 * DAY)
    items = interests.agenda_items(store, now=now)
    assert [i.origin for i in items] == ["interest"]
    item = items[0]
    assert item.store_key.startswith(interests.KEY_PREFIX)
    #: Told as something it has been into.
    assert "Something I've been into lately: Dragon Shield Sleeves" \
        in interests.note(store, item.store_key)
    #: Its grounds are the entry's own refs: his turn told, the mull its thought.
    found = telling.grounds(store, {"origin": "interest", "store_key": item.store_key})
    refs = [g.ref for g in found]
    assert f"turn:{told}" in refs and "mind.inner_life.mull:rb359705d307f" in refs
    assert {g.standing for g in found} == {telling.TOLD, telling.THOUGHT}
    assert telling.form_of(store, {"origin": "interest", "store_key": item.store_key}) \
        == telling.TELL


def test_one_with_no_evidence_this_week_yields_nothing(store):
    now = time.time()
    _seed(store, now, fresh_at=now - 8 * DAY, stale_at=now - 9 * DAY)
    assert interests.agenda_items(store, now=now) == []


def test_a_strong_taste_with_evidence_this_week_yields_one_and_a_weak_one_none(store):
    now = time.time()
    day = iso(now)[:10]
    store.set("state", "mind.opinions", {"json": {"opinions": {
        "matte sleeves": {"target": "matte sleeves", "subject": "reachy", "stance": 0.8,
                          "evidence": ["t1", "t2", "t3"], "status": "active",
                          "last_seen": day, "summary": "they shuffle better"},
        "glossy sleeves": {"target": "glossy sleeves", "subject": "reachy", "stance": 0.3,
                           "evidence": ["t4"], "status": "active", "last_seen": day}}}},
        writer=WRITER)
    items = interests.agenda_items(store, now=now)
    assert [i.store_key for i in items] == ["interest.taste.matte-sleeves"]
    assert "matte sleeves: they shuffle better" in interests.note(store, items[0].store_key)


def test_told_once_until_newer_evidence(store):
    now = time.time()
    _seed(store, now, fresh_at=now - DAY, stale_at=now - 9 * DAY)
    item = interests.agenda_items(store, now=now)[0]
    assert interests.told(store, item.store_key, now=now)
    assert interests.agenda_items(store, now=now + 60) == []


def test_priced_by_the_base_interest_setting(store):
    now = time.time()
    _seed(store, now, fresh_at=now - DAY, stale_at=now - 9 * DAY)
    state = agenda.load(store, now=now)
    agenda.add(state, interests.agenda_items(store, now=now)[0], now=now)
    agenda.save(store, state)
    row = store.get("state", agenda.STATE)["json"]["items"][0]
    assert prices.BY_NAME["price.base.interest"].default == 8.0
    at_default = agenda.to_candidate(row, now=now, prices=prices.read(store)).value
    store.set("knobs", "price.base.interest", {"value": 4.0}, writer=WRITER)
    halved = agenda.to_candidate(row, now=now, prices=prices.read(store)).value
    assert halved == pytest.approx(at_default / 2)


def test_the_agendas_collect_asks_the_producer():
    src = pathlib.Path(__file__).resolve().parents[2] / \
        "brain/src/brain/mind_loop/loop.py"
    text = src.read_text()
    block = text[text.index("writers: tuple[Any, ...] = ("):]
    assert "interests)" in block[:block.index("\n\n")] or "interests," in block[:400]
