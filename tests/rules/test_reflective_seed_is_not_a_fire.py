"""264: a reflective faculty's seed stamp reads as a fire.

`/health.mind.reflective.last.<faculty>` reads `residents.run_key`, the
REFRACTORY stamp — and `residents.seed` writes that key at boot for every
unseen faculty, as `now - refractory + offset`, so the phase offsets survive
a restart. A faculty that has never run therefore publishes a timestamp, and
a reader taking `last` as a fire time reports it as having fired.

Measured by gx10-1, 2026-10-24 (results 263 part 7):
`/health.mind.reflective.last.belief` carried `2026-09-07T05:00:35.762Z` on a
faculty whose knob is unset, with no `last_tally_at` and an outcome bucket of
`{"knob off": 2}`. Belief's (900, 600) puts the seed at boot − 300 s, which
matched `mind.reflective`'s first write TO THE MILLISECOND — the match that
made it a measurement rather than a suspicion.

Every fixture here reaches its state through `residents.seed` and
`residents.stamp`, never by assigning the row.
"""

from __future__ import annotations

import pytest
from brain.store import Store

from mind import residents


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as handle:
        yield handle


def _state(store):
    return residents.load_reflective(store)


def test_264_A_THE_SEED_LEAVES_THE_FIRE_ABSENT(store):
    """**THE ARM THAT FAILS ON PRE-FIX CODE**, where no fire key exists at
    all. The seed must move the refractory and nothing else."""
    residents.seed(store, {"belief": (900.0, 600.0)}, 1_700_000_000.0)

    state = _state(store)
    assert state[residents.run_key("belief")] == 1_700_000_000.0 - 900.0 + 600.0
    #: ABSENT, not None and not 0: the key's absence IS the published fact
    assert residents.fired_key("belief") not in state


def test_264_B_A_PASS_SETS_THE_FIRE(store):
    """`residents.stamp` is the one writer of a pass that HAPPENED, and all
    three production sites come through it."""
    residents.seed(store, {"belief": (900.0, 600.0)}, 1_700_000_000.0)
    residents.stamp(store, "belief", 1_700_009_999.0)

    state = _state(store)
    assert state[residents.fired_key("belief")] == 1_700_009_999.0
    #: and the refractory moved with it, on the same statement pair
    assert state[residents.run_key("belief")] == 1_700_009_999.0


def test_264_C_AN_ATTEMPT_IS_NOT_A_FIRE(store):
    """TASK 100 E.3's distinction, extended: a fire that reached the tier and
    got nothing did not happen, so it moves neither the refractory nor this.
    """
    residents.seed(store, {"belief": (900.0, 600.0)}, 1_700_000_000.0)
    residents.stamp_attempt(store, "belief", 1_700_005_000.0)

    state = _state(store)
    assert state[residents.attempt_key("belief")] == 1_700_005_000.0
    assert residents.fired_key("belief") not in state


def test_264_D_THE_HEALTH_BLOCK_SEPARATES_THE_TWO(store):
    """The reader this exists for. `last` carries the seeded faculty, `fired`
    does not, and the pair reading differently is the readable form of
    "seeded but never run"."""
    from brain.mind_loop.reflective import PHASES, ReflectiveJobs

    names = {k: v for k, v in PHASES.items()}
    residents.seed(store, names, 1_700_000_000.0)
    ran = sorted(names)[0]
    residents.stamp(store, ran, 1_700_009_999.0)

    state = _state(store)
    last = {k: state.get(residents.run_key(k)) for k in PHASES}
    fired = {k: state[residents.fired_key(k)]
             for k in PHASES if residents.fired_key(k) in state}

    assert set(last) == set(PHASES), "every seeded faculty carries a refractory"
    assert set(fired) == {ran}, fired
    #: the never-run faculties are ABSENT from `fired` while present in `last`
    assert set(last) - set(fired) == set(PHASES) - {ran}
    assert ReflectiveJobs is not None


def test_264_E_THE_BRIEFS_PERCEPTION_TWIN_OF_HEALTH_WRITES_DOES_NOT_EXIST():
    """**A BRIEF PREMISE CHECKED AGAINST THE FILE, AND IT IS FALSE.**

    264's step 2 asks that "`HEALTH_WRITES` in `brain/row_keys.py` and its
    perception twin follow". There is no twin: `perception/row_keys.py`
    contains the string `HEALTH` exactly once, inside a comment, and defines
    no `HEALTH_WRITES`. CLAUDE.md's "deliberate duplicates held equal" is
    about the names the two modules SHARE, not about every name in either.

    And `HEALTH_WRITES` needs no change regardless: it is an equality over
    TOP-LEVEL `/health` keys, `mind` is already one, and `fired` is nested
    three levels inside it. Asserted here rather than left as a sentence in
    results, so a later reader who goes looking for the twin finds the
    answer instead of the gap.
    """
    from brain import row_keys as bk
    from perception import row_keys as pk

    assert "mind" in bk.HEALTH_WRITES
    assert "fired" not in bk.HEALTH_WRITES, "nested keys are not declared here"
    assert not hasattr(pk, "HEALTH_WRITES"), (
        "a perception twin now exists; 264's results say it did not")


def test_264_F_THE_DEFECT_ITSELF_AND_IT_SURVIVES_THE_FIX(store):
    """**CHARACTERISATION, AND IT PASSES BEFORE AND AFTER.** Said so in the
    name because the other arms fail pre-fix with `AttributeError: module
    'mind.residents' has no attribute 'fired_key'`, and an attribute that
    does not exist is a weaker thing to show than the defect.

    This is the defect: after `seed` alone, with no pass ever run, the
    refractory stamp is a real timestamp and `last` publishes it. That was
    true before this task and is STILL true after — deliberately, because
    the scheduler needs it and `due()` reads it. What changed is that there
    is now a second field that disagrees, so the pair is readable.

    So the fix is not "stop publishing the seed"; it is "stop publishing
    ONLY the seed". Pinned here so nobody later removes `last` believing
    this task wanted it gone.
    """
    residents.seed(store, {"belief": (900.0, 600.0)}, 1_700_000_000.0)
    state = _state(store)

    seeded_stamp = state[residents.run_key("belief")]
    assert isinstance(seeded_stamp, float)
    assert seeded_stamp == 1_700_000_000.0 - 900.0 + 600.0
    #: a reader taking this as a fire time reports a faculty that has never
    #: run as having run 300 s before boot -- which is what gx10-1 read off
    #: `/health` for belief on 2026-10-24, dated 2026-09-07.
    assert seeded_stamp < 1_700_000_000.0

    #: and the discriminator the fix adds
    assert residents.fired_key("belief") not in state
