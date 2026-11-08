"""Brief 402: a person the robot knows has a name.

Ryan, 2026-11-08 (decision 154): *"is 'People I know' in the daily prelude
generated? It has people that never were registered with a face. I don't think
we should include 'anon cda8c2' and similar unregistered users as people it
knows"*.

It is generated, from `state.mind.people`, and the gate that mints a record
(`people.enrolled`) admitted EVERY `entities` row of kind person by
`slug(label or key)` -- so a stranger's nameless `anon:cda8c2` row passed as
the name `anon cda8c2`. Read on gx10-1 (state `mind.people`, read-only,
2026-11-08 04:05Z): 12 records, TEN of them `anon <pid>`, all minted by the
nightly of 2026-09-12 (target 09-11, four) and 2026-09-14 (target 09-13, six)
through the `seen & known` loop. Three parts, each pinned here:

  1. THE GATE IS AN IDENTITY: only `id:<name>` rows enrol, in both minting
     loops; `note` mints nothing for an anon key and says so on its row.
  2. THE MINTED ONES ARE TOMBSTONED, not deleted: moved to `forgotten`, one
     `people` ledger row each carrying the record it retired.
  3. THE RENDERER REFUSES THEM, so a stale store cannot print a hash.
"""

from __future__ import annotations

import datetime as _dt
from datetime import date
from typing import Any
from zoneinfo import ZoneInfo

import pytest
from brain.context.blocks import render_known_people
from brain.context.prelude import render_prelude
from brain.store import Store
from mind.nightly import Digest as Context

from mind import people

TZ = ZoneInfo("America/Vancouver")
DAY = date(2026, 9, 13)


def at(hour: int, *, day: date = DAY) -> float:
    return _dt.datetime(day.year, day.month, day.day, hour, tzinfo=TZ).timestamp()


def iso(ts: float) -> str:
    return _dt.datetime.fromtimestamp(ts, _dt.UTC).isoformat(timespec="milliseconds") \
        .replace("+00:00", "Z")


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as handle:
        yield handle


class Gateway:
    """Every curator call answers the same empty curation."""

    def complete_json(self, messages, schema, *, schema_name="response", max_tokens=None,
                      deadline_s=None, consumer="nightly"):
        return {"add": [], "drop": [], "summary": ""}


def ctx(names: list[str], day: date = DAY) -> Context:
    return Context(target_date=day, gateway=Gateway(), data={
        "day_summary": "A day at the desk.", "events": [],
        "people": [{"name": n, "note": ""} for n in names],
        "emotional_texture": "calm", "themes": [], "reactions": [],
        "questions": [], "intentions": [],
    })


def person(store, key: str, *, label: str | None = None, seen: float | None = None) -> None:
    """A person entity in the shape gx10-1 holds: `anon:` rows carry NO label."""
    store.set("entities", key, {"kind": "person", "label": label,
                                "last_seen": iso(seen if seen is not None else at(13))},
              writer="t")


def people_rows(store) -> list[dict[str, Any]]:
    return [r["json"] for r in store.query("ledger", where={"source": "people"},
                                           order="id asc", limit=500)]


# ------------------------------------------------------------- 1. the gate


def test_an_anon_person_entity_mints_no_record_on_the_nightly(store):
    """The live path of 09-11 and 09-13: a nameless stranger seen on the day."""
    person(store, "id:Ryan", label="Ryan")
    person(store, "anon:cda8c2")
    person(store, "tr:0ea83e")
    outcome = people.nightly(store, ctx([]), DAY)
    assert outcome["ok"] is True
    assert set(people.load(store)["people"]) == {"ryan"}
    assert people.enrolled(store, people.load(store)) == {"ryan"}


def test_a_digest_naming_a_stranger_mints_nothing(store):
    """The digest-name admission: the stranger's slug is in the digest AND on the
    roster as a key -- the old gate admitted it on the key's own slug."""
    person(store, "id:Ryan", label="Ryan", seen=at(9, day=date(2026, 9, 1)))
    person(store, "anon:cda8c2", seen=at(9, day=date(2026, 9, 1)))
    people.nightly(store, ctx(["Ryan", "anon cda8c2", "anon:cda8c2"]), DAY)
    assert set(people.load(store)["people"]) == {"ryan"}


def test_a_named_identity_past_the_first_500_roster_rows_still_enrols(store):
    """The live roster holds 1,312 person rows, 1,220 of them `anon:`. The gate read
    the first 500 in rowid order, so a name enrolled later (`id:Siddhang`, created
    2026-10-19) was never in the set it tested. The gate reads the identities."""
    for i in range(520):
        person(store, f"anon:{i:06x}", seen=at(9, day=date(2026, 9, 1)))
    person(store, "id:Siddhang", label="Siddhang")
    assert "siddhang" in people.enrolled(store, people.empty_state())


def test_a_live_note_about_an_anon_key_mints_no_record_and_says_so(store):
    assert people.note(store, "anon:cda8c2", "stood by the door",
                       date=DAY.isoformat()) is False
    assert people.note(store, "anon cda8c2", "stood by the door",
                       date=DAY.isoformat()) is False
    assert people.load(store)["people"] == {}
    rows = [r for r in people_rows(store) if r.get("event") == "note"]
    assert len(rows) == 2
    assert all(r["minted"] is False and r["why"] == "not_an_identity" for r in rows)
    #: A named person's note still mints, as it always did.
    assert people.note(store, "Ryan", "said hello", date=DAY.isoformat()) is True
    assert set(people.load(store)["people"]) == {"ryan"}


# ------------------------------------------------- 2. the minted ones retire


def test_an_existing_anon_record_is_tombstoned_and_a_named_one_untouched(store):
    person(store, "id:Ryan", label="Ryan", seen=at(9, day=date(2026, 9, 1)))
    state = people.empty_state()
    ryan = people.new_record("ryan", date="2026-09-06")
    ryan["facts"] = [{"text": "likes the warm bulb", "kind": "pref",
                      "provenance": "stated", "salience": 0.9, "at": "2026-09-06"}]
    stranger = people.new_record("anon:cda8c2", date="2026-09-13")
    stranger["summary"] = "Ryan restored robot vision briefly."
    state["people"] = {"ryan": ryan, "anon cda8c2": stranger}
    people.save(store, state)

    outcome = people.nightly(store, ctx([]), date(2026, 11, 8))
    after = people.load(store)
    assert set(after["people"]) == {"ryan"}
    assert after["forgotten"] == ["anon cda8c2"]
    assert after["people"]["ryan"]["facts"][0]["text"] == "likes the warm bulb"
    assert outcome["tombstoned"] == ["anon cda8c2"]
    rows = [r for r in people_rows(store) if r.get("event") == "tombstone"]
    assert len(rows) == 1
    assert rows[0]["person"] == "anon cda8c2"
    assert rows[0]["why"] == "not_an_identity"
    #: NOT DELETED: the row carries the record it retired.
    assert rows[0]["record"]["summary"] == "Ryan restored robot vision briefly."
    nightly_row = [r for r in people_rows(store) if r.get("event") == "nightly"][-1]
    assert nightly_row["tombstoned"] == ["anon cda8c2"]

    #: IDEMPOTENT: the second night finds nothing to retire and writes no row.
    again = people.nightly(store, ctx([]), date(2026, 11, 9))
    assert again["tombstoned"] == []
    assert len([r for r in people_rows(store) if r.get("event") == "tombstone"]) == 1


# ------------------------------------------------------ 3. the renderer


def _store_holding_both() -> dict[str, Any]:
    out: dict[str, Any] = {}
    for name in ("Ryan", "anon-cda8c2", "anon:781c35", "tr:0ea83e"):
        record = people.new_record(name, date="2026-09-13")
        out[record["name"]] = record
    #: The live shape: key `anon cda8c2`, display `anon cda8c2`.
    live = people.new_record("anon cda8c2", date="2026-09-14")
    out["anon cda8c2"] = live
    #: A display that is a hash under an innocent-looking key is refused too.
    odd = people.new_record("someone else", date="2026-09-14")
    odd["display"] = "anon 450ed9"
    out[odd["name"]] = odd
    return out


def test_the_renderer_prints_ryan_and_not_the_hash():
    text = render_known_people(_store_holding_both())
    assert "Ryan" in text
    for hash_ in ("anon", "cda8c2", "781c35", "0ea83e", "450ed9"):
        assert hash_ not in text


def test_a_store_of_only_strangers_renders_no_block():
    only = {k: v for k, v in _store_holding_both().items() if k != "ryan"}
    assert render_known_people(only) == ""


def test_the_prelude_built_from_both_names_ryan_alone():
    prelude = render_prelude(None, service_day=date(2026, 11, 8),
                             known_people=_store_holding_both())
    assert "## People I know\nRyan." in prelude.text
    assert "anon" not in prelude.text


@pytest.mark.parametrize("value, stranger", [
    ("anon:cda8c2", True), ("anon cda8c2", True), ("anon-cda8c2", True),
    ("ANON CDA8C2", True), ("tr:0ea83e", True), ("tr 0ea83e", True),
    ("ryan", False), ("Ryan", False), ("id:Ryan", False), ("Anon", False),
    ("anonymous", False), ("", False), (None, False),
])
def test_the_one_predicate(value, stranger):
    assert people.is_stranger_key(value) is stranger
