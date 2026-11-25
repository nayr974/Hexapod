"""Brief 439: an untouched ephemeral question ages out.

BRIEF 625: a decay pass that ages a row is one where he could be asked
(`could_ask=True`); held time is `test_625`'s.

`decay_curiosities` stamped `last_decay_ts = now` and THEN read
`touched = last_touched_ts or last_decay_ts`, so a row nobody had touched read
0 s stale on every pass and neither the 3 h ephemeral abandon nor the 30 d
durable one could fire for it; and `note_curiosity`, the inner-life writer,
stamped `last_seen` and never `last_touched_ts`, so every row it made was such
a row (438 finding 1: 10 of 10 live ephemeral rows, salience 0.000-0.007).

Every pass time here is derived from the row the test seeded (its
`first_seen` / `created_at`), never from a date literal.
"""

from __future__ import annotations

import time

import pytest
from brain.mind_loop import route_effects
from brain.store import Store
from mind.common import epoch

from mind import curiosity

HOUR = 3600.0
DAY = 86400.0


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as handle:
        yield handle


def _raw(store, key):
    return store.get("state", key)["json"]


def _untouched(store, key):
    """The live shape 438 read: a row the pre-439 writer made, no touch stamp."""
    raw = dict(_raw(store, key))
    raw.pop("last_touched_ts", None)
    store.set("state", key, {"json": raw}, writer="test")
    return raw


def _born(row) -> float:
    return epoch(row.get("first_seen")) or epoch(row.get("created_at"))


def _decay_row(store):
    import json as _json

    rows = []
    for row in store.query("ledger", where={"source": curiosity.LEDGER_SOURCE}, order="id asc"):
        payload = row["json"]
        if isinstance(payload, str):
            payload = _json.loads(payload)
        if isinstance(payload, dict) and payload.get("event") == curiosity.DECAY_EVENT:
            rows.append(payload)
    return rows[-1]


def _status(store, key):
    return _raw(store, key).get("status")


def test_AN_EPHEMERAL_ROW_NOBODY_TOUCHED_BORN_4_H_BEFORE_THE_PASS_IS_ARCHIVED(store):
    key = route_effects.note_curiosity(store, "what is the hum by the window", now=time.time())
    row = _untouched(store, key)
    assert "last_touched_ts" not in row and row.get("ephemeral") is True

    curiosity.decay_curiosities(store, _born(row) + 4 * HOUR, could_ask=True)

    assert _status(store, key) in curiosity.CLOSED_STATUSES, _raw(store, key)
    assert _decay_row(store)["archived"] == {"ephemeral untouched 3 h": 1}


def test_A_ROW_BORN_4_H_AGO_BUT_NOTED_1_H_AGO_SURVIVES_and_ages_from_the_note(store):
    first = time.time()
    key = route_effects.note_curiosity(store, "what is the hum by the window", now=first)
    born = _born(_raw(store, key))
    route_effects.note_curiosity(store, "what is the hum by the window", now=born + 3 * HOUR)
    assert _raw(store, key)["times"] == 2

    curiosity.decay_curiosities(store, born + 4 * HOUR, could_ask=True)
    assert _status(store, key) not in curiosity.CLOSED_STATUSES, _raw(store, key)
    assert _decay_row(store)["archived"] == {}

    #: and the clock the re-note started does run out, 3 h after the note
    curiosity.decay_curiosities(store, born + 6 * HOUR + 1.0, could_ask=True)
    assert _status(store, key) in curiosity.CLOSED_STATUSES, _raw(store, key)
    assert _decay_row(store)["archived"] == {"ephemeral untouched 3 h": 1}


def test_A_DURABLE_ROW_WITH_NO_TOUCH_FOR_31_D_IS_ARCHIVED(store):
    curiosity.add(store, "why does the freezer cycle twice a night", now=time.time())
    key = next(k for k, _r in curiosity.read_curiosities(store))
    row = _untouched(store, key)
    assert not row.get("ephemeral") and "first_seen" not in row and row.get("created_at")

    curiosity.decay_curiosities(store, _born(row) + 31 * DAY, could_ask=True)

    assert _status(store, key) in curiosity.CLOSED_STATUSES, _raw(store, key)
    assert _decay_row(store)["archived"] == {"durable untouched 30 d": 1}


def test_A_SECOND_PASS_10_MIN_AFTER_THE_FIRST_DOES_NOT_REVIVE_THE_CLOCK(store):
    key = route_effects.note_curiosity(store, "what is the hum by the window", now=time.time())
    born = _born(_untouched(store, key))

    curiosity.decay_curiosities(store, born + 2 * HOUR + 55 * 60.0, could_ask=True)
    assert _status(store, key) not in curiosity.CLOSED_STATUSES
    assert _raw(store, key)["last_decay_ts"] == born + 2 * HOUR + 55 * 60.0

    curiosity.decay_curiosities(store, born + 3 * HOUR + 5 * 60.0, could_ask=True)
    assert _status(store, key) in curiosity.CLOSED_STATUSES, _raw(store, key)
    assert _decay_row(store)["archived"] == {"ephemeral untouched 3 h": 1}


def test_NOTE_CURIOSITY_WRITES_LAST_TOUCHED_TS_when_it_mints_and_when_it_re_notes(store):
    minted = time.time()
    key = route_effects.note_curiosity(store, "what is the hum by the window", now=minted)
    row = _raw(store, key)
    assert row["last_touched_ts"] == minted, row
    assert row["last_seen"] == curiosity.iso(minted)

    again = _born(row) + HOUR
    route_effects.note_curiosity(store, "what is the hum by the window", now=again)
    row = _raw(store, key)
    assert row["times"] == 2 and row["last_touched_ts"] == again, row
    assert row["last_seen"] == curiosity.iso(again)
