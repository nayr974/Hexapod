"""Brief 628: the subconscious's feeling is a push like any other.

457 (5) refreshed a same-tag feeling inside a live episode to the larger of
the two intensities (max, no stacking), and that path pushed nothing to 627's
fast layer. It is now a raise like any other, so a thought that keeps
returning builds: the episode by rule 31's build, the fast layer by 627's
momentum for its cause.

The Tier B client is faked (457's bench); no model is called. No date
literal: 627's `_start` takes its day from a row the store stamped.
"""

from __future__ import annotations

import pytest

from mind import mood

from .test_457_the_subconscious_notices import bench, sc, thought
from .test_627_a_fast_mood_over_the_slow_one_with_momentum import (
    _row,
    _start,
)

#: BRIEF 703 (1): the cause is what the thought is about, its who and its act
#: (no touches and no actor: someone), not `subconscious:<tag>`.
CAUSE = "someone:picked green mug back"


@pytest.fixture()
def store(tmp_path):
    from brain.store import Store

    with Store.open(tmp_path / "bench-628c.db") as handle:
        yield handle


def test_a_doubled_thought_stacks(store):
    """MUTATION IT REDS ON: 457's `refresh=True` back on the subconscious's
    feeling (max, no stacking, no push)."""
    t0 = _start(store)
    fac, _gw, box = bench(store, [])
    t = sc().validate(thought("feel", 6, feeling="curious"))
    assert t.feeling == "curious"

    box[0] = t0 + 60.0
    fac.apply(fac._state(), t, [], now=box[0], frame=False)
    once = _row(store)
    box[0] = t0 + 120.0
    fac.apply(fac._state(), t, [], now=box[0], frame=False)
    twice = _row(store)

    one = once["episodes"]["curious"]["intensity"]
    assert twice["episodes"]["curious"]["intensity"] > one, "the episode did not build"
    assert once["fast_valence"] > 0.0
    assert twice["fast_valence"] > once["fast_valence"], "the second thought pushed nothing"
    #: The trace holds both pushes' strength: the second met the first.
    unit = mood.strength(*(mood.FAST_EPISODE_GAIN * one * d
                           for d in mood.EPISODE_DIRECTION["curious"]))
    assert twice["traces"][CAUSE]["t"] > once["traces"][CAUSE]["t"] > 0.0
    assert twice["traces"][CAUSE]["t"] == pytest.approx(
        mood.renew_trace(  # BRIEF 948: the repeat adds by the saturating shape
            once["traces"][CAUSE]["t"] * mood.half_life_factor(60.0, mood.HL_TRACE_MIN),
            unit, 1.0),
        rel=1e-6)
