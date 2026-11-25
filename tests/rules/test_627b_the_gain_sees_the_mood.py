"""Brief 627b: the gain sees the mood.

personality.md section 5: mood acts only through colouring and gain, and
"readiness is the term that feeds the gain". The mood row stores the stance
as `stance.vector.readiness` (`mood.stance`), but `route_effects.
stance_readiness` and the brief's meta read `stance.readiness`, a key that
never exists, so the gain read 0 whatever the mood. Both readers now go
through `mood.readiness`.

No date literal: the instant is a local hour on the day of a row this test's
store stamped.
"""

from __future__ import annotations

import datetime as _dt
from typing import Any
from zoneinfo import ZoneInfo

import pytest
from brain.mind_loop import brief as bf
from brain.mind_loop import route_effects
from brain.store import Store
from mind.common import DEFAULT_TZ, epoch, read_state, write_state

from mind import mood


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "bench-627b.db") as handle:
        yield handle


def _at_hour(store: Any, hour: int) -> float:
    store.append("ledger", {"source": "mood", "json": {"event": "anchor.627b"}},
                 writer="test.627b")
    stamp = epoch(store.query("ledger", order="id desc", limit=1)[0]["ts"])
    assert stamp is not None
    day = _dt.datetime.fromtimestamp(stamp, ZoneInfo(DEFAULT_TZ)).date()
    return _dt.datetime.combine(day, _dt.time(hour), ZoneInfo(DEFAULT_TZ)).timestamp()


def _keyed_up(store: Any) -> tuple[float, float]:
    """A real mood row, then its stance re-derived by `mood.stance` at a high
    felt arousal: the row carries a non-zero `stance.vector.readiness`."""
    now = _at_hour(store, 14)
    mood.tick(store, now, inputs=mood.MoodInputs(present=()))
    row = dict(read_state(store, mood.STATE) or {})
    row["stance"] = mood.stance(0.6, 0.9, hour=14.0)
    assert write_state(store, mood.STATE, row, writer="test.627b")
    want = row["stance"]["vector"]["readiness"]
    assert want > 0.3
    assert "readiness" not in row["stance"]  # the key the old readers wanted
    return now, want


def test_A_KEYED_UP_MOOD_REACHES_STANCE_READINESS(store):
    _now, want = _keyed_up(store)
    assert route_effects.stance_readiness(store) == pytest.approx(want)


def test_A_KEYED_UP_MOOD_REACHES_THE_BRIEF_AND_THE_ROUTE(store):
    now, want = _keyed_up(store)
    _text, meta = bf.build(store, now)
    assert meta["mood"]["readiness"] == pytest.approx(want)
    from brain.mind_loop.appraise import Appraisal

    appraisal = Appraisal(salience=3, drive="social", suggest="note")
    ctx = route_effects.context_for(store, appraisal, meta, now)
    assert ctx.readiness == pytest.approx(want)
