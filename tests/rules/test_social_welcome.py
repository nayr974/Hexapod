"""TASK 141 commit 1: design 3.6's `welcome` term, which nothing had ever drawn.

**WHAT WAS THERE BEFORE.** `PRIOR_ALPHA = 4.0` / `PRIOR_BETA = 4.0`, reported in
`Gate.describe()` and read nowhere else; `_drawn`, which recorded ACTS under a name taken
from the design's draw; three comments naming `welcome` in prose; and a comparison
`act_p > cost x penalty` which is 3.6's `benefit > intrude` **only at a welcome of exactly
0.5**. `grep betavariate` over `brain/` and `mind/` was empty. So the term was the sixth
piece of this phase declared and unwired, after the words job, the social stack,
`pressure=0.0`, the availability penalty and told_silent.

**WHY IT IS SAFE ON AN ARMED ROBOT.** Beta(4, 4) has mean 0.5 and `benefit > intrude`
reduces at 0.5 to `act_p > floor`, so a gate with no rng decides exactly as it did before.
What the draw adds is VARIANCE, and (in commit 2) a per-person mean.

The tests below drive: the reduction at the mean, the draw's determinism per episode, the
two refusals the split now distinguishes, and the fix the rename exposed -- **epsilon used
to be able to override a damper-zeroed drive**, which is exploration speaking through a
"not now".
"""

from __future__ import annotations

import random

import pytest
from brain.social import moment as moment_mod
from brain.social import rows
from brain.store import Store
from mind.candidates import Candidate

BASE_WALL = 1_760_000_000.0


@pytest.fixture()
def store(tmp_path):
    return Store.open(tmp_path / "hexapod.db")


def build(store, *, now, rng=None):
    def wall() -> float:
        return BASE_WALL + now[0] - 1000.0

    m = moment_mod.Moment(store, clock=lambda: now[0], wall=wall)
    g = moment_mod.Gate(store, m, clock=lambda: now[0], wall=wall, rng=rng)
    return m, g


def candidate(*, value: float, rung: int = rows.RUNG_COMPOSED, who: str | None = "id:Ryan"):
    return Candidate(source="curiosity", target=who, value=value, lowest_rung=rung, why="q")


class _Welcome:
    """An rng whose welcome draw is fixed and whose epsilon never fires."""

    def __init__(self, welcome: float) -> None:
        self._welcome = welcome

    def betavariate(self, _a: float, _b: float) -> float:
        return self._welcome

    def random(self) -> float:
        return 1.0        # above epsilon: never explore


def test_AT_THE_PRIORS_MEAN_the_decision_is_exactly_the_old_one(store):
    """The property that makes this landable on a live robot, asserted both ways.

    At `welcome = 0.5`, `act_p x w > floor x (1 - w)` is `act_p > floor` -- so a candidate
    just above the floor acts and one just below is refused, which is what the gate did
    before the term existed.
    """
    now = [1000.0]
    _m, g = build(store, now=now, rng=_Welcome(0.5))
    floor = moment_mod.RUNG_COST[rows.RUNG_COMPOSED]      # 3.0, penalty 1 at idle

    #: `act_p` is `value x (1 + 0.25)` for a lone present person.
    just_above = g.decide(candidate(value=floor / 1.25 + 0.1), episode="e1",
                          present=["id:Ryan"])
    assert just_above["act"] is True
    assert just_above["welcome"] == pytest.approx(0.5)

    just_below = g.decide(candidate(value=floor / 1.25 - 0.1), episode="e2",
                          present=["id:Ryan"])
    assert just_below["act"] is False and just_below["why"] == "cost"


def test_WITHOUT_AN_RNG_the_mean_is_used_and_nothing_varies(store):
    """Every gate built `rng=None` -- which is most of this suite -- sees the mean.

    A draw would make those tests flaky by construction, and a gate that cannot explore
    should not be able to roll a welcome either: the two are the same rng.
    """
    now = [1000.0]
    _m, g = build(store, now=now, rng=None)
    seen = {g.decide(candidate(value=10.0), episode=f"e{i}",
                     present=["id:Ryan"])["welcome"] for i in range(5)}
    assert seen == {0.5}
    assert moment_mod.PRIOR_ALPHA / (moment_mod.PRIOR_ALPHA + moment_mod.PRIOR_BETA) == 0.5


def test_ONE_DRAW_PER_PERSON_RUNG_EPISODE_and_a_new_episode_re_draws(store):
    """design 3.6's own words, and the reason: a draw per candidate would let a person's
    welcome be re-rolled until it said yes, which is the opposite of learning."""
    now = [1000.0]
    draws = iter([0.9, 0.05, 0.05, 0.05])

    class _Sequence:
        def betavariate(self, _a: float, _b: float) -> float:
            return next(draws)

        def random(self) -> float:
            return 1.0

    _m, g = build(store, now=now, rng=_Sequence())
    first = g.decide(candidate(value=4.0), episode="e1", present=["id:Ryan"])
    #: THE SAME EPISODE, A SECOND CANDIDATE: the cached draw, not a new one.
    again = g.decide(candidate(value=4.0, who="id:Ryan"), episode="e1",
                     present=["id:Ryan"])
    assert again["welcome"] == first["welcome"] == pytest.approx(0.9)

    #: A NEW EPISODE DRAWS AGAIN, and this one is shy.
    later = g.decide(candidate(value=4.0), episode="e2", present=["id:Ryan"])
    assert later["welcome"] == pytest.approx(0.05)

    #: AND THE RUNG IS PART OF THE KEY: a different rung in the same episode is its own
    #: question, because `welcome` is `P(p receives rung r well)`.
    other_rung = g.decide(candidate(value=4.0, rung=rows.RUNG_EMOTION), episode="e1",
                          present=["id:Ryan"])
    assert other_rung["welcome"] == pytest.approx(0.05)
    assert g.describe()["welcome_draws"] == 3


def test_A_SHY_DRAW_REFUSES_WITH_posterior_and_an_EXPENSIVE_RUNG_with_cost(store):
    """The split, which is what makes a census readable.

    Same candidate, same floor: a shy draw refuses what the drive could afford
    (`posterior`), and a drive under the floor is refused whatever the person thinks
    (`cost`). Before 141 both arms were one comparison and `posterior` meant no drive.
    """
    now = [1000.0]
    _m, shy = build(store, now=now, rng=_Welcome(0.02))
    #: Value 10 at rung 2: `act_p` 12.5 against a floor of 3.0 -- affordable at a neutral
    #: welcome, refused by this draw.
    d = shy.decide(candidate(value=10.0), episode="e1", present=["id:Ryan"])
    assert d["act"] is False and d["why"] == "posterior"
    assert d["benefit"] < d["intrude"]

    _m2, warm = build(store, now=now, rng=_Welcome(0.98))
    #: Value 1 at rung 3: `act_p` 1.25 against 5.0 -- unaffordable however welcome.
    cheap = warm.decide(candidate(value=1.0, rung=rows.RUNG_VALENCE), episode="e2",
                        present=["id:Ryan"])
    assert cheap["act"] is False and cheap["why"] == "cost"


def test_a_DAMPER_ZEROED_drive_is_no_drive_and_EPSILON_CANNOT_OVERRIDE_IT(store):
    """**THE FIX THE RENAME EXPOSED.** Until 141 the no-drive case was spelled `posterior`
    and sat in epsilon's override list, so an exploration could fire where the dampers had
    taken the whole drive -- including a told_silent, which is exploration speaking through
    a person's "not now". `resting`, `speaking`, `refractory`, `acted_this_episode` and
    `rung_not_built` were already excluded as RULES; a dominating damper is one too.
    """
    now = [1000.0]

    class _AlwaysExplore:
        def betavariate(self, _a: float, _b: float) -> float:
            return 0.5

        def random(self) -> float:
            return 0.0        # below epsilon: always fire

    _m, g = build(store, now=now, rng=_AlwaysExplore())
    #: MUTED adds the post-unmute damper of 10, so a value of 1 leaves no drive at all.
    d = g.decide(candidate(value=1.0), episode="e1", present=["id:Ryan"], muted=True)
    assert d["act"] is False
    assert d["why"] == "no_drive"
    assert d["epsilon"] is False

    #: AND EPSILON STILL FIRES ON THE TWO ECONOMIC ARMS, so the exclusion is narrow.
    affordable = g.decide(candidate(value=1.0, rung=rows.RUNG_VALENCE), episode="e2",
                          present=["id:Ryan"])
    assert affordable["why"] == "epsilon" and affordable["epsilon"] is True


def test_the_DRAW_VARIES_with_a_real_rng_and_stays_inside_zero_and_one(store):
    """A seeded Beta(4, 4): the mean is near 0.5, the draws differ, and none escapes [0, 1].

    The variance IS the change this commit makes to an armed robot, so it is measured rather
    than asserted: 200 episodes, the spread reported, and the bounds held.
    """
    now = [1000.0]
    _m, g = build(store, now=now, rng=random.Random(11))
    got = [g.decide(candidate(value=4.0), episode=f"e{i}", present=["id:Ryan"])["welcome"]
           for i in range(200)]
    assert all(0.0 <= w <= 1.0 for w in got)
    assert len(set(got)) > 150, "the draw is not varying"
    mean = sum(got) / len(got)
    assert 0.40 < mean < 0.60, mean
