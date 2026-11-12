"""Brief 448: a long absence makes an object new again.

444 made "new" mean no `entities` row of the label at any time, so a candle
put away in September and lit again in March was not new and the robot said
nothing. (1) A label counts as held only if an object row of it was seen
within `VIEW_FORGOTTEN_S` (30 days, `DURABLE_ABANDON_S`'s span) before the
sighting. (2) The question names the gap: never held says "I haven't seen a
<label> in this room before."; held but not within the horizon says "I
haven't seen a <label> in here since <month> <day>." with the last sighting's
local date. (3) The decay pass's known-fixture archive uses the same horizon.
(4) The 3 h window stays the re-arm rule for an OPEN row.

Every instant is derived from the row the test seeded: `entities.ts` is
stamped by the store, so the sighting is placed relative to the stamp read
back. No date literal.
"""

from __future__ import annotations

import time
from typing import Any

import pytest
from brain.store import Store
from mind.common import epoch, iso, local_dt

from mind import curiosity, residents

DAY = 86400.0
LABEL = "candle"
KEY = f"{residents.CURIOSITY_PREFIX}view.object.{LABEL}"


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "test-448.db") as handle:
        yield handle


def _entity(store, label: str, *, name: str = "track-1",
            last_seen_after: float = 0.0) -> tuple[float, float]:
    """One perception object row; returns (store-stamped birth, its last_seen)."""
    key = f"{label}-{name}"
    store.set("entities", key, {"kind": "object", "label": label,
                                "last_seen": iso(time.time()), "confidence": 0.9},
              writer="test")
    born = float(epoch(store.get("entities", key)["ts"]))
    seen = born + last_seen_after
    store.set("entities", key, {"kind": "object", "label": label,
                                "last_seen": iso(seen), "confidence": 0.9},
              writer="test")
    return born, float(epoch(store.get("entities", key)["last_seen"]))


def _moment(store, now: float) -> Any:
    from brain.social import moment as moment_mod

    made = moment_mod.Moment.__new__(moment_mod.Moment)
    made._store = store              # noqa: SLF001
    made._view_noted = None          # noqa: SLF001
    made._wall = lambda: now         # noqa: SLF001
    made.curiosities_noted = 0
    return made


def _row(store, key: str) -> dict | None:
    got = store.get("state", key)
    return dict(got["json"]) if got else None


def _since(seen: float) -> str:
    return local_dt(seen).strftime("%B %-d")


def test_THE_HORIZON_IS_THE_DURABLE_ABANDON_SPAN():
    assert residents.VIEW_FORGOTTEN_S == residents.DURABLE_ABANDON_S


def test_A_LABEL_LAST_SEEN_PAST_THE_HORIZON_MINTS_THE_SINCE_WORDING(store):
    _born, seen = _entity(store, LABEL)
    sighting = seen + residents.VIEW_FORGOTTEN_S + DAY
    _moment(store, sighting)._note_view(why="object", subject=LABEL)   # noqa: SLF001
    row = _row(store, KEY)
    assert row is not None
    assert row["question"] == f"I haven't seen a {LABEL} in here since {_since(seen)}."
    assert row["status"] == "open"


def test_A_LABEL_SEEN_INSIDE_THE_HORIZON_MINTS_NOTHING(store):
    _born, seen = _entity(store, LABEL)
    sighting = seen + residents.VIEW_FORGOTTEN_S - DAY
    _moment(store, sighting)._note_view(why="object", subject=LABEL)   # noqa: SLF001
    assert _row(store, KEY) is None


def test_A_LONG_LIVED_TRACK_SEEN_INSIDE_THE_HORIZON_IS_HELD(store):
    """gx10-1 holds rows tracked for 36 days: the row's last_seen is the sighting."""
    born, seen = _entity(store, LABEL, last_seen_after=residents.VIEW_FORGOTTEN_S)
    sighting = seen + residents.VIEW_FORGOTTEN_S - DAY
    assert sighting - born > residents.VIEW_FORGOTTEN_S
    assert residents.label_held_before(store, LABEL, sighting) is True
    _moment(store, sighting)._note_view(why="object", subject=LABEL)   # noqa: SLF001
    assert _row(store, KEY) is None


def test_A_LABEL_NEVER_SEEN_MINTS_THE_BEFORE_WORDING(store):
    _entity(store, "lamp")
    now = time.time()
    assert residents.label_last_seen(store, LABEL, now) is None
    _moment(store, now)._note_view(why="object", subject=LABEL)   # noqa: SLF001
    row = _row(store, KEY)
    assert row is not None
    assert row["question"] == f"I haven't seen a {LABEL} in this room before."


def test_THE_DECAY_PASS_LEAVES_THE_LONG_ABSENT_ROW_OPEN(store):
    _born, seen = _entity(store, LABEL)
    birth = seen + residents.VIEW_FORGOTTEN_S + DAY
    store.set("state", KEY, {"json": {
        "question": f"I haven't seen a {LABEL} in here since {_since(seen)}.",
        "status": "open", "salience": 0.3,
        "kind": residents.KIND_VIEW_OBJECT, "topic": LABEL,
        "origin": residents.VIEW_ORIGIN, "ephemeral": False,
        "first_seen": iso(birth), "last_touched_ts": birth,
        "last_decay_ts": birth}}, writer="test")
    curiosity.decay_curiosities(store, birth + 60.0)
    row = _row(store, KEY)
    assert row["status"] == "open", row.get("archived_why")
