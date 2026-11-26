"""Brief 637 (5): how it woke shows, through 627's fast layer and 629's line.

Surfacing by itself with the need spent is a small lift (`self:rested`);
woken by a trigger out of deep sleep it is groggy -- energy down, a little
sour, `"<who>:woke it"` -- fading on the fast layer's half-lives; a wake out of
a doze is neither and writes nothing. The app's hook (`Brain._rest_woke`) is
driven with no loop running, so it applies in the call.

No date literal: every instant is a local time on the day of a row this
test's store stamped.
"""

from __future__ import annotations

import datetime as _dt
from types import SimpleNamespace
from typing import Any
from zoneinfo import ZoneInfo

import pytest
from brain.app import Brain
from brain.store import Store
from mind.common import DEFAULT_TZ, epoch, read_state

from mind import mood


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "bench-637.db") as handle:
        yield handle


def _start(store: Any) -> float:
    store.append("ledger", {"source": "mood", "json": {"event": "anchor.637"}},
                 writer="test.637")
    stamp = epoch(store.query("ledger", order="id desc", limit=1)[0]["ts"])
    day = _dt.datetime.fromtimestamp(stamp, ZoneInfo(DEFAULT_TZ)).date()
    t0 = _dt.datetime.combine(day, _dt.time(14), ZoneInfo(DEFAULT_TZ)).timestamp()
    mood.tick(store, t0, inputs=mood.MoodInputs(present=()))
    return t0


def _row(store: Any) -> dict[str, Any]:
    return dict(read_state(store, mood.STATE) or {})


def test_a_trigger_out_of_deep_sleep_is_groggy_and_fades(store):
    t0 = _start(store)
    before = _row(store)
    applied = mood.woke_row(store, t0 + 60, how=mood.WOKE_GROGGY, who="Ryan")
    assert applied is not None and applied["cause"] == "ryan:woke it"
    row = _row(store)
    assert row["fast_valence"] < before.get("fast_valence", 0.0)
    assert row["fast_arousal"] < before.get("fast_arousal", 0.0)
    assert "Ryan woke it" in row["mood_line"]
    assert "again and again" not in row["mood_line"]
    # fading by 627's half-lives: half the arousal dip after its half-life
    late = mood.decay_fast(dict(row), t0 + 60 + mood.HL_FAST_AROUSAL_MIN * 60)
    assert late["fast_arousal"] == pytest.approx(row["fast_arousal"] / 2, rel=1e-6)


def test_a_wake_out_of_a_doze_is_neither(store):
    t0 = _start(store)
    before = _row(store)
    assert mood.woke_push("", "Ryan") is None
    assert mood.woke_row(store, t0 + 60, how="", who="Ryan") is None
    assert _row(store) == before


def test_surfacing_by_itself_is_a_small_lift(store):
    t0 = _start(store)
    before = _row(store)
    applied = mood.woke_row(store, t0 + 60, how=mood.WOKE_RESTED)
    assert applied is not None and applied["cause"] == "self:rested"
    row = _row(store)
    assert row["fast_valence"] > before.get("fast_valence", 0.0)
    assert 0.0 < mood.strength(*mood.RESTED_LIFT) < 1.0
    assert "cheering up: rested" in row["mood_line"]


def test_a_diarizer_tag_is_nobody_by_name():
    assert mood.woke_who("speaker_1") == "someone"
    assert mood.woke_who("id:Ryan") == "ryan"
    assert mood.woke_who(None) == "someone"


def test_the_app_hook_feels_it_and_names_who_is_present(store, monkeypatch):
    t0 = _start(store)
    # The hook stamps the wake with the app's own clock; it is this test's
    # instant, not the wall clock's, or before 14:00 local the wake lands
    # earlier than the anchor's tick and nothing shows.
    monkeypatch.setattr("brain.app.time", SimpleNamespace(time=lambda: t0 + 60))
    say = SimpleNamespace(known_present=lambda now: ["id:Ryan"])
    app = SimpleNamespace(store=store, mind=SimpleNamespace(say_task=say, config=None))
    Brain._rest_woke(app, mood.WOKE_GROGGY, "voice", "speaker_1")
    causes = mood.live_causes(_row(store), t0 + 120)
    assert [c["cause"] for c in causes] == ["ryan:woke it"]
