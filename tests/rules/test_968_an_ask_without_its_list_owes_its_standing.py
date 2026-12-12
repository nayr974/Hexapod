"""BRIEF 968 (rider, planning): an ask from before 969 owes its list.

969 writes an ask's candidates with its standing text (`REFLECT
CANDIDATES`, `write_standing`), but only on a pass that was asked to
restate (`standing_owed`). An ask still talked of whose row has NO
`candidates` field (written before 969) was never asked, so it never got a
list. Now that absence owes the restate once: the next mull is asked, writes
the standing text and the list, and is not asked again on that ground. An
EMPTY list ("CANDIDATES: none") is written: [] owes nothing.

No model is called: the 859c drive double answers the mull.
"""

from __future__ import annotations

from typing import Any

import pytest
from mind.common import cas_update

from mind import asked
from tests.rules.test_859c_an_ask_spends_what_caused_it_and_waits_out_a_dead_engine import (
    ledger_events,
    sent,
)
from tests.rules.test_859e_an_ask_keeps_where_it_stands import (
    NEW,
    NOW,
    OLD,
    RESTATE_ASK,
    pass_on,
    seed,
    store,  # noqa: F401 - the fixture
)


def unlisted(store: Any, *, state: str = asked.OPEN) -> dict[str, Any]:  # noqa: F811
    """An ask with standing text and, as before 969, no candidates field."""
    item = seed(store, notes=5, standing=OLD, state=state)

    def op(rows: dict[str, Any]) -> None:
        asked.find(rows, item["id"]).pop(asked.CANDIDATES, None)

    cas_update(store, asked.STATE, [op], writer=asked.WRITER, shape=asked._shape)
    got = asked.by_key(store, asked.key_of(item))
    #: his words on it are seen: only the missing list can owe it.
    assert not got.get(asked.LOST_SINCE) and not asked.his_unseen(got)
    assert asked.CANDIDATES not in got
    return got


@pytest.mark.parametrize("named,listed", [("Enya-B, Nix", ["Enya-B", "Nix"]),
                                          ("none", [])], ids=["names", "empty"])
def test_an_ask_without_its_list_owes_its_standing_once(store, named, listed):  # noqa: F811
    item = unlisted(store)
    assert asked.standing_owed(item)
    drive, got = pass_on(store, item,
                         f"REFLECT STANDING: {NEW}\nREFLECT CANDIDATES: {named}\n"
                         "THOUGHT Enya-B it is.")
    assert RESTATE_ASK in sent(drive.requests[0])
    assert got[asked.STANDING_TEXT] == NEW
    assert got[asked.CANDIDATES] == listed
    [row] = ledger_events(store, asked.EV_STANDING)
    assert row["candidates"] == listed
    assert not asked.standing_owed(got), "the list is written: not owed again"
    drive, again = pass_on(store, got, "REFLECT Nix is short.", at=NOW + 3600.0)
    assert RESTATE_ASK not in sent(drive.requests[0])
    assert again[asked.STANDING_TEXT] == NEW


def test_a_dropped_or_merged_ask_without_its_list_owes_nothing(store):  # noqa: F811
    item = unlisted(store)
    for state in (asked.DROPPED, asked.MERGED):
        assert not asked.standing_owed({**item, "state": state}), state
    for state in asked.TALK_STATES:
        assert asked.standing_owed({**item, "state": state}), state
