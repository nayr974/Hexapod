"""Brief 629 (4): the console's mood view shows slow, fast, felt, the trend and
the live causes.

`/api/mind/affect` (`console.mind_views.affect`) carried the mood row raw and
the history's layers; the page drew felt valence and arousal only. It now
serves a `mood` block read off the row AT THE READ (the fast layer and the
traces decayed to now, by the mind's own `decay_fast`): the three layers, the
trend words the self block prints, and each live cause with its trace. The
page (`console/index.html`, the Affect view) draws them.
"""

from __future__ import annotations

import datetime as _dt
import pathlib

import pytest
from brain.console import mind_views
from brain.store import Store
from mind.common import write_state

from mind import mood

REPO = pathlib.Path(__file__).resolve().parents[2]
CAUSE = "ryan:cut it off"


@pytest.fixture
def store(tmp_path):
    with Store.open(tmp_path / "bench-629.db") as s:
        yield s


def test_the_affect_view_serves_the_layers_the_trend_and_the_causes(store) -> None:
    #: the view's own clock (`affect` reads `datetime.now`), so the row and
    #: the read are on one clock however the suite's clock is shifted
    now = _dt.datetime.now(_dt.UTC).timestamp()
    state = mood.fresh_state(now - 600.0, alone=False)
    state["valence"] = state["slow_valence"] = mood.BASE_V
    state["arousal"] = state["slow_arousal"] = 0.45
    mood.derive(state, now - 600.0)
    for i in range(3):
        mood.push(state, *mood.DISLIKE, cause=CAUSE, now=now - 300.0 + i * 60.0)
    state["updated_at"] = now
    write_state(store, mood.STATE, state, writer=mood.WRITER)

    got = mind_views.affect(store)["mood"]
    assert got["slow"]["valence"] == pytest.approx(mood.BASE_V, abs=1e-6)
    assert got["fast"]["valence"] < -0.05
    # read AT THE READ: three minutes of the fast layer's decay since the row
    assert got["fast"]["valence"] > state["fast_valence"] + 0.01
    assert got["felt"]["valence"] == pytest.approx(
        got["slow"]["valence"] + got["fast"]["valence"], abs=1e-6)
    assert got["trend"] == "getting irritated"
    causes = {c["cause"]: c for c in got["causes"]}
    assert CAUSE in causes
    assert causes[CAUSE]["trace"] < -1.5
    assert causes[CAUSE]["words"] == "Ryan cut it off, again and again"


def test_the_affect_page_draws_them() -> None:
    page = (REPO / "console" / "index.html").read_text("utf-8")
    view = page[page.index('VIEWS.push({ id: "affect"'):]
    view = view[:view.index("VIEWS.push(", 10)]
    for word in ("r.mood", "slow", "fast", "felt", "trend", "causes"):
        assert word in view, word
