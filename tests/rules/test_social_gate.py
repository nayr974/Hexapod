"""TASK 136 D2: the moment's gate — the formula, the draws, the refusals.

The arithmetic under test is `mind/gate.py`'s and is tested there
(`test_mind_gate.py`, the fifteen blocks moved from route's suite unchanged).
What is tested HERE is the gate's own decisions: which refusal wins, when a draw
happens, and that the clamps hold at every gain.

Fixtures by calling the writers: candidates from `mind.candidates.Candidate`,
acts through `Answerer`/`initiate` so a refractory is read off rows the writer
really wrote, and the rest factor driven through a scalar-shaped object.
"""

from __future__ import annotations

import random

import pytest
from brain.social import bid as bid_mod
from brain.social import moment as moment_mod
from brain.social import rows
from brain.store import Store
from mind.candidates import Candidate

from mind import gate as gate_math

BASE_WALL = 1_760_000_000.0


#: TASK 171: the double is GONE and this is the REAL `RestScalar`, sunk to a
#: depth (`tests/conftest.py`, `rest_scalar_at`). Eleven files carried a
#: `class _Rest` with a bare `depth`; `RestScalar.asleep` arrived in 171, no
#: double had it, and three tests named for refusing an act while resting
#: went green over a `Moment` that read `asleep` as False.
def _Rest(depth: float = 0.0):  # noqa: N802 - the double's name, kept so the
    #: call sites do not all move in the same commit as the behaviour change.
    from tests.conftest import rest_scalar_at

    return rest_scalar_at(depth)


class _Hub:
    def __init__(self, clients: int = 1) -> None:
        self.clients = clients
        self.frames: list = []

    def broadcast_robot(self, session_id, frame):
        self.frames.append(frame)
        return (self.clients, 0)

    def robot_clients(self, session_id):
        return ["c"] * self.clients


class _Relay:
    def __init__(self) -> None:
        self.policies: list = []

    def set_policy(self, policy, *, now=None) -> bool:
        self.policies.append(policy)
        return True


@pytest.fixture()
def store(tmp_path):
    return Store.open(tmp_path / "hexapod.db")


def build(store, *, clock, rest=None, seed: int | None = 7):
    def wall() -> float:
        #: The wall clock MOVES WITH the monotonic one, as the two do on the box:
        #: the gate ages act rows by their wall stamps, so a frozen wall would ask
        #: the refractory for a measurement it cannot make (131 B1.1's fixture
        #: lesson, and 135's).
        return BASE_WALL + clock() - 1000.0

    m = moment_mod.Moment(store, relay=_Relay(), rest=rest, clock=clock, wall=wall)
    g = moment_mod.Gate(store, m, clock=clock, wall=wall,
                        rng=None if seed is None else random.Random(seed))
    return m, g


def candidate(*, value: float = 20.0, rung: int = rows.RUNG_COMPOSED,
              who: str | None = "id:Ryan", obligation: bool = False):
    return Candidate(source="curiosity", target=who, value=value,
                     lowest_rung=rung, why="q", obligation=obligation)


# --------------------------------------------------- the damper invariant


def test_a_DOMINATING_DAMPER_zeroes_the_drive_AT_EVERY_GAIN():
    """**THE INVARIANT, and the mutant the plan names is a gain applied first.**

    `drive = max(0, value + pressure - dampers)` with the max INSIDE, and the gain
    multiplying afterwards: so a damper larger than the value leaves nothing for
    any gain to rescue. If the gain were applied first, a large multiplier would
    carry a bid the dampers had already refused -- which is the difference between
    a damper and a discount.

    Driven across a gain sweep rather than at one gain, because "at every gain" is
    the claim.
    """
    for gain in (0.0, 0.25, 1.0, 4.0, 100.0):
        drive = gate_math.drive_net(bid_value=5.0, pressure=1.0, damper_total=50.0)
        assert drive == 0.0
        assert gate_math.act_probability(drive=drive, gains_total=gain,
                                         act_mult=1.0) == 0.0, gain
    #: And the converse, so the test is not passing because everything is zero:
    #: with the damper below the value the gain does multiply.
    live = gate_math.drive_net(bid_value=20.0, pressure=0.0, damper_total=5.0)
    assert live == 15.0
    assert gate_math.act_probability(drive=live, gains_total=1.0, act_mult=1.0) == 30.0


def test_the_MUTE_MULTIPLIER_zeroes_it_last_and_is_not_a_branch():
    """`act_mult` 0 while muted is a MULTIPLIER because muting is a state, and a
    branch would need its own refusal reason at every call site."""
    drive = gate_math.drive_net(bid_value=20.0, pressure=0.0, damper_total=0.0)
    assert gate_math.act_probability(drive=drive, gains_total=1.0, act_mult=0.0) == 0.0


# ------------------------------------------------ one draw per episode


def test_ONE_DRAW_per_person_rung_and_EPISODE(store):
    now = [1000.0]
    _m, g = build(store, clock=lambda: now[0])
    #: BRIEF 505 (2): an ordinary want (5.0 clears rung 2's 3.0 alone), and
    #: the second act of the episode is a PRICE now, not the
    #: `acted_this_episode` rule: refused `cost`, the term named in `held_by`.
    c = candidate(value=5.0)
    assert g.decide(c, episode="ep1", present=["id:Ryan"])["act"] is True
    second = g.decide(c, episode="ep1", present=["id:Ryan"])
    assert second["act"] is False and second["why"] == "cost", second
    assert second["held_by"] == moment_mod.EPISODE_HELD_BY, second
    #: and a strong want clears it (decisions 83, 187: no hard limits).
    assert g.decide(candidate(), episode="ep1", present=["id:Ryan"])["act"] is True
    #: A NEW EPISODE IS A NEW DRAW, and the key is the episode's identity rather
    #: than a time window -- a window would redraw whenever it rolled, which is
    #: the "one draw per episode" rule becoming "one draw per window".
    assert g.decide(c, episode="ep2", present=["id:Ryan"])["act"] is True
    #: AND A DIFFERENT RUNG IS A DIFFERENT DRAW in the same episode: the rule is
    #: per (person, rung, episode), so an escalation is not blocked by rung 0.
    assert g.decide(candidate(value=5.0, rung=rows.RUNG_VALENCE), episode="ep1",
                    present=["id:Ryan"])["act"] is True


def test_a_rate_test_over_a_SIMULATED_HOUR_catches_a_redraw_per_tick(store):
    """The plan's own instrument for the one-draw rule: a mutant that redraws per
    tick is invisible at one call and obvious over an hour. 360 ticks at 10 s with
    one episode must produce ONE draw, not 360.

    BRIEF 505 (2): the second act of an episode is a price (the episode's
    said-pressure, `EPISODE_W` halving every `EPISODE_HL_S`), so a want this
    strong (20.0 at rung 2) clears the first few at once and then acts again
    only once the acts before it have decayed: a handful in the hour, never
    one per tick."""
    now = [1000.0]
    _m, g = build(store, clock=lambda: now[0])
    c = candidate()
    acted_at = []
    for _ in range(360):
        now[0] += 10.0
        if g.decide(c, episode="the_one_episode", present=["id:Ryan"])["act"]:
            acted_at.append(now[0])
    #: 25.0 of drive clears 3.0, 9.0 and 15.0 at once and 21.0 only once the
    #: three have decayed: then one act per ~1000 s, never one per tick.
    assert 1 <= g.draws <= 8, f"{g.draws} draws in one episode over a simulated hour"
    assert all(b - a > 600.0 for a, b in zip(acted_at[2:], acted_at[3:], strict=False)), acted_at


# ------------------------------------------------------- the refusals


def test_RESTING_refuses_at_every_rung_and_the_gain_is_clamped(store):
    """RYAN-DECISIONS 26.2 and 33: the gain clamps to <= 0 while rest depth > 0,
    and there is NO deep-night gate -- night reaches the decision through the rest
    damper and A6's energy, so a robot awake at 3 a.m. is not refused for the
    hour's sake and a sleeping one initiates nothing without a clock rule."""
    now = [1000.0]
    _m, g = build(store, clock=lambda: now[0], rest=_Rest(0.5))
    for rung in (rows.RUNG_GLANCE, rows.RUNG_COMPOSED, rows.RUNG_VALENCE):
        d = g.decide(candidate(rung=rung), episode="e", present=["id:Ryan"])
        assert d["act"] is False and d["why"] == "resting", rung
        assert d["gain"] == 0.0, "the gain was not clamped at depth"


def test_MUTE_IS_NOT_A_VETO_at_rungs_0_to_3(store):
    """**RYAN-DECISIONS 27: mute means stop LISTENING only.** A muted robot may
    still glance, move its antennas and tick -- what mute blocks is rungs 4 and 5,
    which are speech and are phase E. A gate that refused every rung while muted
    would make the robot go blank when he muted the microphone, which is not what
    muting a microphone means."""
    now = [1000.0]
    _m, g = build(store, clock=lambda: now[0])
    d = g.decide(candidate(), episode="e", present=["id:Ryan"], muted=True)
    assert d["act"] is True, "mute vetoed a rung it does not block"
    assert d["damper_why"] == "muted", "and it is a damper, which the row records"
    assert d["dampers"] > 0.0


def test_the_POST_UNMUTE_damper_outlives_the_mute(store):
    """The unmute is not an invitation (design 7), and the quiet fades (695):
    halved every `POST_UNMUTE_HL_S`, so twenty half-lives on it is gone."""
    now = [1000.0]
    _m, g = build(store, clock=lambda: now[0])
    inside = g.decide(candidate(), episode="e1", present=["id:Ryan"],
                      unmuted_at=now[0] - 60.0)
    assert inside["damper_why"] == "post_unmute" and inside["dampers"] > 0.0
    outside = g.decide(candidate(), episode="e2", present=["id:Ryan"],
                       unmuted_at=now[0] - 20 * moment_mod.POST_UNMUTE_HL_S)
    assert outside["dampers"] == 0.0, "the damper did not fade"
    assert outside["damper_why"] == ""


def test_a_rung_THAT_IS_NOT_BUILT_is_refused_with_a_reason(store):
    """A candidate asking for a rung nobody has designed is refused with a REASON
    rather than silently dropped, so a census can see that something was wanted
    rather than that nothing happened.

    **TASK 138 WIDENED THE SET TO 0-5** (ruled 2026-10-03): rungs 4 and 5 are built
    and `social/l4.py`'s words job performs them, so this test now drives a rung
    OUTSIDE the design rather than a rung awaiting a phase. The set lives in one
    place (`rows.BUILT_RUNGS`) and this asserts against it rather than restating it.

    **AND THE UNBUILT RUNGS ARE NOW DERIVED FROM THAT SET, NOT TYPED.** They were
    the literals `(6, 9)`, and 202 built rung 6 (the mull), so this arm went red
    saying "rung 6 is not refused" about a rung that is supposed to work -- a
    correct red for a stale fixture, and exactly the restatement the docstring
    above says this file does not do. The two smallest rungs nobody has designed
    are computed, so the next rung to be built moves this arm by itself.
    """
    now = [1000.0]
    _m, g = build(store, clock=lambda: now[0])
    unbuilt = [r for r in range(max(rows.BUILT_RUNGS) + 4)
               if r not in rows.BUILT_RUNGS][:2]
    assert len(unbuilt) == 2, "every rung in range is built; widen the search"
    for rung in unbuilt:
        d = g.decide(candidate(rung=rung), episode=f"e{rung}", present=["id:Ryan"])
        assert d["act"] is False and d["why"] == "rung_not_built", rung
    #: A NEGATIVE rung never reaches the gate at all: `Candidate.__post_init__`
    #: refuses it at construction (D1's own guard). Two guards, and a test CAN see
    #: the difference -- one raises, the other returns a named refusal -- so this is
    #: defence in depth rather than the redundancy the discriminator removes.
    with pytest.raises(ValueError, match="lowest_rung below"):
        candidate(rung=-1)
    #: And every built rung gets PAST this refusal -- whatever the economics then say.
    for rung in rows.BUILT_RUNGS:
        d = g.decide(candidate(value=40.0, rung=rung), episode=f"b{rung}",
                     present=["id:Ryan"])
        assert d["why"] != "rung_not_built", rung


def test_the_SPEECH_RUNGS_are_reachable_and_MUTE_IS_NOT_A_VETO_on_them(store):
    """**The carry-over struck when the gate widened** (ruled 2026-10-03): the plan's
    "mute blocks rungs 4-5" does NOT come back with the widening. RYAN-DECISIONS 27
    makes mute a stop-LISTENING state and 137 kept it as the 1800 s post-unmute
    DAMPER, nothing more -- so a muted robot may remark, and this drives exactly that:
    a rung-4 candidate through the gate with `muted=True`.

    The damper is still real, which is why the value here clears it: mute makes the
    robot quieter, not silent, and the difference between a damper and a veto is
    whether enough drive can still get through.
    """
    now = [1000.0]
    _m, g = build(store, clock=lambda: now[0])
    muted = g.decide(candidate(value=40.0, rung=rows.RUNG_WORDS), episode="e",
                     present=["id:Ryan"], muted=True)
    assert muted["act"] is True, muted
    assert muted["rung"] == 4 and muted["damper_why"] == "muted"
    #: Rung 5 too, and the cost ladder is the only thing between them: 5 against 14.
    assert g.decide(candidate(value=40.0, rung=rows.RUNG_OPEN), episode="e5",
                    present=["id:Ryan"], muted=True)["act"] is True
    #: A rung-4 candidate that cannot afford 5 is refused on COST, not on mute --
    #: which is the assertion that tells a damper from a veto.
    poor = g.decide(candidate(value=4.0, rung=rows.RUNG_WORDS), episode="e6",
                    present=["id:Ryan"])
    assert poor["act"] is False and poor["why"] == "cost"


def test_BID_CANNOT_PERFORM_A_SPEECH_RUNG_so_the_words_job_is_the_only_one(store):
    """`compose` returns NO PARTS for 4 and 5, so `initiate` declines them
    structurally rather than by a check somebody could edit away. Pinned because the
    gate now CHOOSES those rungs: if `bid` ever grew parts for them there would be
    two performers of one rung and two act rows for one remark."""
    from brain.social import bid as bid_mod

    for rung in (rows.RUNG_WORDS, rows.RUNG_OPEN):
        assert bid_mod.compose(rung) == ([], None), rung


def test_the_RECENT_ACT_TERM_is_read_by_QUERY_over_the_act_rows(store):
    """BRIEF 481: the refractory was a 60 s timer that refused (decision 83
    rules a timer out); its spacing is now `RECENT_ACT_COST` on the rung's
    floor, fading to nothing. Still read by query over the act rows the real
    writer wrote, not a counter this process holds."""
    now = [1000.0]
    m, g = build(store, clock=lambda: now[0], seed=None)
    answerer = bid_mod.Answerer(store, m, hub=_Hub(1), relay=_Relay(),
                                session_id="reachy", clock=lambda: now[0],
                                wall=lambda: BASE_WALL + now[0] - 1000.0)
    m.tick(present=["id:Ryan"])
    answerer.initiate(rung=rows.RUNG_COMPOSED, who="id:Ryan", why="curiosity")

    #: AN AGENDA WANT, so the want-less price (367) is not what is read here.
    def want(value: float) -> Candidate:
        return Candidate(source="agenda", target="id:Ryan", value=value,
                         lowest_rung=rows.RUNG_COMPOSED, why="q")

    d = g.decide(want(20.0), episode="fresh", present=["id:Ryan"])
    assert d["act"] is True, d
    assert d["recent_added"] == pytest.approx(moment_mod.RECENT_ACT_COST, abs=0.1)
    assert d["floor"] == pytest.approx(moment_mod.RUNG_COST[rows.RUNG_COMPOSED]
                                       + d["recent_added"])
    weak = g.decide(want(5.0), episode="weak", present=["id:Ryan"])
    assert weak["act"] is False and weak["why"] == "cost"
    now[0] += moment_mod.RECENT_ACT_FADE_S[rows.RUNG_COMPOSED] + 1.0
    later = g.decide(want(5.0), episode="later", present=["id:Ryan"])
    assert later["recent_added"] == 0.0 and later["act"] is True


def test_the_RECENT_ACT_TERM_survives_a_restart_because_it_is_a_query(store):
    """The gate is rebuilt with no memory and the term still stands."""
    now = [1000.0]
    m, g = build(store, clock=lambda: now[0])
    answerer = bid_mod.Answerer(store, m, hub=_Hub(1), relay=_Relay(),
                                session_id="reachy", clock=lambda: now[0],
                                wall=lambda: BASE_WALL + now[0] - 1000.0)
    m.tick(present=["id:Ryan"])
    answerer.initiate(rung=rows.RUNG_COMPOSED, who="id:Ryan", why="curiosity")

    _m2, fresh_gate = build(store, clock=lambda: now[0])
    d = fresh_gate.decide(candidate(), episode="after_restart", present=["id:Ryan"])
    assert d["recent_added"] > 0.0, "a fresh process forgot the recent act"


# ------------------------------------------------------ the rung's cost


def test_THE_RUNG_COST_IS_A_LADDER_and_a_FLOOR_not_a_discount(store):
    """**The simulated hour found the gate had no rung cost at all** and the rung
    distribution came out INVERTED -- 406 / 420 / 424 / 432 acts at rungs 0 to 3
    over 80 simulated hours, against requirement 5's pyramid, with the sign tests
    at p 0.76 to 0.95. Nothing was wrong with the pyramid prediction; the gate was
    simply offering every rung at the same price, so the only thing separating them
    was which rung the bench happened to draw.

    The costs are design 3.6's table (`costs 0/1/3/5/8/14` in section 7's starting
    values, the table's own 0/1/3/5/12/20 at rungs 0-5 for the two that differ) and
    they are a FLOOR ON `act_p`, never a subtraction from the value: subtracting
    would let a large gain BUY a rung the drive never earned, which is exactly the
    mistake the damper invariant forbids one level up.
    """
    now = [1000.0]
    _m, g = build(store, clock=lambda: now[0], seed=None)
    #: One value, every rung: the ladder is the only thing that can separate them.
    acted = {}
    for i, rung in enumerate((rows.RUNG_GLANCE, rows.RUNG_EMOTION,
                              rows.RUNG_COMPOSED, rows.RUNG_VALENCE)):
        d = g.decide(candidate(value=3.0, rung=rung), episode=f"e{i}",
                     present=["id:Ryan"])
        acted[rung] = d["act"]
    #: 3.0 of value at gain 0.25 is act_p 3.75: it clears rungs 0 (0.0) and 1 (1.0)
    #: and 2 (3.0), and cannot afford rung 3 (5.0).
    assert acted == {rows.RUNG_GLANCE: True, rows.RUNG_EMOTION: True,
                     rows.RUNG_COMPOSED: True, rows.RUNG_VALENCE: False}
    #: MONOTONE: whatever a rung costs, no rung costs less than one below it.
    costs = [moment_mod.RUNG_COST[r] for r in (0, 1, 2, 3, 4, 5)]
    assert costs == sorted(costs)
    #: **THE SPEECH RUNGS ARE RYAN'S RULING, NOT THE DESIGN TABLE'S** (corrected
    #: 2026-10-03). RYAN-DECISIONS 26.1: his word was "1. Warm.", actioned as
    #: "rungs 4-5 cost 8 and 14; it learns downward from 'not now'". Design 3.6's
    #: table still says 12 and 20 and is the stale half; this constant had taken
    #: it. Pinned here because task 138 builds those two rungs, and a ladder priced
    #: 50 % high would make the robot speak less than he asked for under a word
    #: that was specifically "Warm".
    #: **696: A REMARK COSTS 5** (Ryan, 2026-11-29: "Let's go with 5."), level
    #: with rung 3; the ladder is monotone, not strict.
    assert costs == [0.0, 1.0, 3.0, 5.0, 5.0, 14.0]
    #: An UNPRICED rung costs infinity, which refuses -- fail-closed, as a rung
    #: nobody has priced is not one to act on.
    assert g._cost(99) == float("inf")


def test_the_AVAILABILITY_PENALTY_multiplies_the_COST_not_the_VALUE(store):
    """**Design 3.6 puts the penalty on the INTRUDE side** (`intrude = cost(r) x
    availability_penalty(p) x (1 - welcome)`), and the bench's first version put it
    on the candidate's value instead. Both make a focused person bid less, so band
    3's DIRECTION could not tell them apart -- and they are different claims.

    On the cost side the penalty scales what a rung must be WORTH, so a **rung 0
    glance stays free however busy the person is** (its cost is 0 and 0 x 3 is 0).
    On the value side it would have charged a glance drive it never spends. A
    glance at a person who is concentrating is the cheapest thing this robot does
    and the one the design most wants it to keep doing.
    """
    now = [1000.0]
    _m, g = build(store, clock=lambda: now[0], seed=None)
    #: The free rung is free at the focused penalty.
    glance = g.decide(candidate(value=0.5, rung=rows.RUNG_GLANCE), episode="e1",
                      present=["id:Ryan"], availability_penalty=3.0)
    assert glance["act"] is True and glance["floor"] == 0.0

    #: A rung whose cost the drive clears when idle is refused when focused:
    #: 2.0 of value at gain 0.25 is act_p 2.5, against a floor of 1.0 x 1.0 idle
    #: and 1.0 x 3.0 focused.
    idle = g.decide(candidate(value=2.0, rung=rows.RUNG_EMOTION), episode="e2",
                    present=["id:Ryan"], availability_penalty=1.0)
    focused = g.decide(candidate(value=2.0, rung=rows.RUNG_EMOTION), episode="e3",
                       present=["id:Ryan"], availability_penalty=3.0)
    assert idle["act"] is True and idle["floor"] == 1.0
    assert focused["act"] is False and focused["why"] == "cost"
    assert focused["floor"] == 3.0 and focused["penalty"] == 3.0

    #: And the penalty does NOT touch the value, the drive or the gain: a penalty
    #: that moved those would be a damper, and the dampers are named ones.
    assert focused["value"] == idle["value"]
    assert focused["drive"] == idle["drive"]
    assert focused["act_p"] == idle["act_p"]

    #: The default is 1.0, so a caller that knows nothing about availability pays
    #: the table's price rather than a penalty nobody measured.
    plain = g.decide(candidate(value=2.0, rung=rows.RUNG_EMOTION), episode="e4",
                     present=["id:Ryan"])
    assert plain["penalty"] == 1.0 and plain["floor"] == 1.0


# --------------------------------------------------------- exploration


def test_EPSILON_fires_where_the_POSTERIOR_refused_and_only_there(store):
    """epsilon = 0.05 per person per day, so a person the robot has learned to
    leave alone is re-tested rather than written off for ever.

    IT FIRES WHERE THE POSTERIOR REFUSED AND NOWHERE ELSE: an exploration that
    overrode a refractory or the rest clamp would be exploring the robot's own
    rules rather than the person's welcome.
    """
    now = [1000.0]

    class _AlwaysExplore:
        def random(self) -> float:
            return 0.0            # below epsilon: always fire

    class _ShyAndExploring:
        """A welcome draw near zero, and an epsilon that always fires."""

        def random(self) -> float:
            return 0.0            # below epsilon: always fire

        def betavariate(self, _a: float, _b: float) -> float:
            return 0.02           # the person's welcome says no

    _m, g = build(store, clock=lambda: now[0], seed=None)
    g._rng = _ShyAndExploring()
    #: **A `posterior` REFUSAL IS NOW A REAL ONE** (141 commit 1): a candidate whose drive
    #: would clear the floor at a neutral welcome, refused because the DRAW came up shy.
    #: That is the judgement exploration exists to re-test, and epsilon overrides it.
    d = g.decide(candidate(value=20.0), episode="e", present=["id:Ryan"])
    assert d["why"] == "epsilon" and d["epsilon"] is True and d["act"] is True

    #: **AND EPSILON NO LONGER OVERRIDES A DAMPER-ZEROED DRIVE, which is a FIX.** Until
    #: 141 the no-drive case was spelled `posterior` and sat in epsilon's override list, so
    #: an exploration could fire where the dampers had taken the whole drive -- including a
    #: told_silent, which is exploration speaking through "not now". It is `no_drive` now
    #: and is excluded: `resting`, `speaking`, `refractory`, `acted_this_episode` and
    #: `rung_not_built` are RULES, and so is a dominating damper.
    _m_zero, zero_gate = build(store, clock=lambda: now[0], seed=None)
    zero_gate._rng = _ShyAndExploring()
    zeroed = zero_gate.decide(candidate(value=0.0), episode="e0", present=["id:Ryan"])
    assert zeroed["act"] is False and zeroed["why"] == "no_drive"
    assert zeroed["epsilon"] is False

    _m_cost, cost_gate = build(store, clock=lambda: now[0], seed=None)
    #: 1.0 of value at rung 3 (cost 5) has drive and cannot afford the rung.
    plain = cost_gate.decide(candidate(value=1.0, rung=rows.RUNG_VALENCE),
                             episode="e", present=["id:Ryan"])
    assert plain["act"] is False and plain["why"] == "cost"
    cost_gate._rng = _AlwaysExplore()
    explored = cost_gate.decide(candidate(value=1.0, rung=rows.RUNG_VALENCE),
                                episode="e2", present=["id:Ryan"])
    assert explored["act"] is True and explored["why"] == "epsilon"

    #: But NOT over the rest clamp, which is a rule rather than a judgement.
    _m3, asleep = build(store, clock=lambda: now[0], rest=_Rest(1.0), seed=None)
    asleep._rng = _AlwaysExplore()
    a = asleep.decide(candidate(value=0.0), episode="e", present=["id:Ryan"])
    assert a["act"] is False and a["why"] == "resting", "epsilon overrode the clamp"


def test_EPSILON_IS_A_BUDGET_of_one_per_person_per_DAY(store):
    """**The simulated hour caught this and a unit test could not.** The first
    version drew `random() < 0.05` on every posterior refusal, which is a
    probability per CALL and not a rate: over 80 simulated hours it produced 9.3
    epsilon bids per person-day against a pre-registered band of "above 0 and under
    1". A rate is not a probability per call divided by a cadence nobody wrote down.

    So it is a budget: at most one exploration DECISION per person per rolling day,
    spent whether or not the coin comes up -- otherwise a person whose coin keeps
    coming up tails is re-drawn on every refusal for the rest of the day, which is
    the per-decision rate again wearing a budget's name.
    """
    now = [1000.0]

    class _AlwaysExplore:
        def random(self) -> float:
            return 0.0

    _m, g = build(store, clock=lambda: now[0], seed=None)
    g._rng = _AlwaysExplore()
    #: A COST refusal, not a zero-drive one: since 141 a damper-zeroed drive is `no_drive`
    #: and epsilon does not override it, so a budget test built on `value=0.0` would be
    #: measuring the exclusion rather than the budget.
    first = g.decide(candidate(value=1.0, rung=rows.RUNG_VALENCE), episode="e1",
                     present=["id:Ryan"])
    assert first["epsilon"] is True
    #: Every later refusal that day gets no draw at all.
    for i in range(50):
        later = g.decide(candidate(value=1.0, rung=rows.RUNG_VALENCE),
                         episode=f"e{i + 2}",
                         present=["id:Ryan"])
        assert later["epsilon"] is False, i
    #: Tomorrow it is available again -- on a COST refusal, for the same reason as above.
    now[0] += 86400.0
    assert g.decide(candidate(value=1.0, rung=rows.RUNG_VALENCE), episode="tomorrow",
                    present=["id:Ryan"])["epsilon"] is True
    #: And the budget is PER PERSON, not global.
    assert g.decide(candidate(value=1.0, rung=rows.RUNG_VALENCE, who="id:Sam"),
                    episode="tomorrow", present=["id:Sam"])["epsilon"] is True


def test_without_an_rng_epsilon_is_DETERMINISTICALLY_off(store):
    """A bench that drew randomly could not be compared against a pre-registered
    band, so the default is False rather than random."""
    now = [1000.0]
    _m, g = build(store, clock=lambda: now[0], seed=None)
    assert g._epsilon("id:Ryan") is False


def test_a_STRANGER_sits_on_the_SHARED_PRIOR_at_every_rung(store):
    """RYAN-DECISIONS 26.3: strangers may start conversations. So there is no
    per-class prior and no rung at which being unknown is itself a refusal --
    asserted as the absence of a difference between a named key and an anonymous
    one."""
    now = [1000.0]
    _m, g = build(store, clock=lambda: now[0])
    named = g.decide(candidate(who="id:Ryan"), episode="e1", present=["id:Ryan"])
    _m2, g2 = build(store, clock=lambda: now[0])
    stranger = g2.decide(candidate(who="tr:6c1d52"), episode="e1",
                         present=["tr:6c1d52"])
    assert named["act"] == stranger["act"] is True
    assert named["drive"] == stranger["drive"]
    assert moment_mod.PRIOR_ALPHA == moment_mod.PRIOR_BETA == 4.0


def test_there_is_NO_DAILY_CAP(store):
    """RYAN-DECISIONS 26.5. Thirty episodes in an hour all draw; what limits the
    rate is the refractory and the dampers, not a counter that stops the robot
    dead at an arbitrary number."""
    now = [1000.0]
    _m, g = build(store, clock=lambda: now[0])
    for i in range(30):
        now[0] += 120.0
        d = g.decide(candidate(who=f"id:P{i}"), episode=f"e{i}",
                     present=[f"id:P{i}"])
        assert d["act"] is True, (i, d["why"])
    assert g.draws == 30


# ----------------------------------------------- the whole sequence


def test_the_SEQUENCE_the_plan_names_opening_rung0_positive_rung1_none_cooldown(store):
    """"opening, rung 0, positive, rung 1, none, cool down" — driven end to end
    through the real writers, because a test per predicate cannot see a fault in
    their composition (task 46)."""
    now = [1000.0]
    m, g = build(store, clock=lambda: now[0])
    hub = _Hub(1)
    answerer = bid_mod.Answerer(store, m, hub=hub, relay=_Relay(),
                                session_id="reachy", clock=lambda: now[0],
                                wall=lambda: BASE_WALL + now[0] - 1000.0)
    m.tick(present=["id:Ryan"])

    #: the opening, answered at rung 0
    from brain.social import scene as scene_mod
    opening = scene_mod.opening_row(kind=rows.OPENING_ATTENTIVE, strength=1.0,
                                    detector="d", window_s=5.0, who="id:Ryan",
                                    ts="2026-10-02T21:00:00.000Z")
    act0 = answerer.answer(opening)
    assert act0["rung"] == rows.RUNG_GLANCE and act0["delivered"] is True

    #: positive, on the LEVEL after the window
    now[0] += rows.OUTCOME_WINDOW_S + 0.1
    scored = answerer.score(attentive={"id:Ryan": True})
    assert scored and scored[0]["verdict"] == rows.OUTCOME_POSITIVE

    #: rung 1 next, as an escalation the gate allows in the same episode
    now[0] += rows.ACT_COOLDOWN_S + 1.0
    act1 = answerer.answer(opening, episode_s=3.0)
    assert act1["rung"] == rows.RUNG_EMOTION

    #: THEN NONE for a want too weak to pay for the act just made: the
    #: answerer wrote a rung-1 act seconds ago, so the gate reads that ROW and
    #: the rung's bar carries `RECENT_ACT_COST` (BRIEF 481: what was the 60 s
    #: refractory is a price, decision 83) -- refused as `cost`.
    d = g.decide(candidate(rung=rows.RUNG_EMOTION, value=3.0), episode="ep",
                 present=["id:Ryan"])
    assert d["act"] is False and d["why"] == "cost" and d["recent_added"] > 0.0

    #: past the fade the draw happens, and the SECOND one in that episode
    #: pays the episode's own pressure (BRIEF 505 (2): was the per-episode
    #: rule) -- so the two prices are driven in the order the robot would
    #: meet them, and a want too weak for both is refused `cost`.
    now[0] += moment_mod.RECENT_ACT_FADE_S[rows.RUNG_EMOTION] + 1.0
    first = g.decide(candidate(rung=rows.RUNG_EMOTION, value=3.0), episode="ep",
                     present=["id:Ryan"])
    assert first["act"] is True, first["why"]
    again = g.decide(candidate(rung=rows.RUNG_EMOTION, value=3.0), episode="ep",
                     present=["id:Ryan"])
    assert again["act"] is False and again["why"] == "cost", again
    assert again["held_by"] == moment_mod.EPISODE_HELD_BY, again

    #: and the cool-down is visible as refusals with their own names, which is
    #: what makes a rate that looks wrong diagnosable rather than mysterious
    assert "acted_this_episode" not in g.describe()["refused"]
    assert g.describe()["refused"]["cost"] >= 2
    assert "refractory" not in g.describe()["refused"]


def test_an_act_row_with_an_UNREADABLE_STAMP_is_priced_as_fresh(store):
    """The fail-closed direction, and the audit found it untested.

    **THIS IS THE ONE FIXTURE IN THE FILE NOT BUILT BY CALLING THE WRITER, and
    that is the point.** `Answerer` always writes a good `ts`, so the state this
    guard exists for -- a row whose stamp cannot be read, from an older shape or a
    damaged write -- cannot be produced by the writer at all. A fixture rule that
    forbade this row would forbid testing the guard, so the row is written by hand
    and labelled as representing what no current writer produces.

    The guard treats such a row as FRESH, which refuses: an act whose age is
    unknown must not be assumed old enough to act again on, because the cost of
    the two mistakes is not symmetric -- a refused act is a quiet robot for 60 s,
    and an unrefused one is two acts the person experiences as a stutter.
    """
    now = [1000.0]
    _m, g = build(store, clock=lambda: now[0], seed=None)
    store.append("ledger", {"source": rows.SOURCE, "json": {
        "event": rows.ACT, "ts": "not a stamp", "kind": rows.ACT_COMPOSED,
        "rung": rows.RUNG_COMPOSED, "who": "id:Ryan", "why": "x",
        "opening": None, "delivered": True, "clients": 1,
        "openness": rows.OPENNESS_AVAILABLE, "f": None,
        "parts": ["glance"], "render": None,
    }}, writer="a.damaged.or.older.writer")
    d = g.decide(candidate(), episode="e", present=["id:Ryan"])
    assert d["recent_added"] == moment_mod.RECENT_ACT_COST, \
        "an act of unknown age was treated as old enough to act again on"
    weak = g.decide(candidate(value=5.0), episode="w", present=["id:Ryan"])
    assert weak["act"] is False and weak["why"] == "cost"


# ------------------- his turn's recency, as a fading damper (202 / decision 85)


def _his_turn(store, *, source: str = "voice") -> float:
    """One turn of his through the real writer; its own epoch stamp back.

    **`turns.ts` IS WRITTEN BY THE STORE** (`store.py:534` refuses a caller's),
    so a fixture cannot plant a stamp and must read the one production writes.
    That is the better fixture anyway: the reader is asked about the column as
    the robot fills it.
    """
    from brain.mind_loop.inner_life import _epoch
    from brain.row_keys import TURN_ROLE_HIS

    store.append("turns", {"session_id": "reachy", "role": TURN_ROLE_HIS,
                           "text": "hello", "source": source}, writer="test")
    row = store._conn.execute(
        "SELECT ts FROM turns ORDER BY id DESC LIMIT 1").fetchone()
    stamp = _epoch(str(row[0]))
    assert stamp is not None, "the store wrote a stamp this reader cannot parse"
    return stamp


def _mull(value: float = 16.0):
    return Candidate(source="mull", target=None, value=value,
                     lowest_rung=rows.RUNG_MULL, why="the stimulation need")


def _gate_at(store, *, since: float | None, stamp: float | None = None):
    """A gate whose wall clock is exactly `since` seconds after his turn."""
    base = stamp if stamp is not None else BASE_WALL
    wall = base + (since or 0.0)
    now = [1000.0]
    m = moment_mod.Moment(store, relay=_Relay(), rest=_Rest(0.0),
                          clock=lambda: now[0], wall=lambda: wall)
    return moment_mod.Gate(store, m, clock=lambda: now[0], wall=lambda: wall,
                           rng=None)


@pytest.mark.parametrize("since,acts,why", [
    (0.0, False, "no_drive"),
    (30.0, False, "no_drive"),
    (60.0, False, "cost"),
    (90.0, False, "cost"),
    (150.0, True, "act"),
])
def test_HIS_TURNS_RECENCY_IS_A_FADING_DAMPER_AND_NOT_A_DOOR(store, since, acts, why):
    """**RYAN-DECISIONS 85, and the three values the brief names.**

    The inner life's `MIN_SINCE_HIS_TURN_S = 120.0` was a hard door: under two
    minutes, no pass, whatever the robot wanted. 83 forbids hard doors on the
    inner life, so it becomes a WEIGHT -- full the instant he stops, gone by
    `HIS_TURN_FADE_S`. The brief's own arm is 30 s held, 90 s held, 150 s
    clear; 60 s is here too because the brief's other clause is that nothing
    clears inside the first minute.

    **AND THE REFUSAL'S NAME IS PART OF THE ASSERTION.** At 30 s the damper
    dominates and the refusal is `no_drive`, which accrues NOTHING -- "no
    drive at all is not a want held back, it is no want". At 90 s it is
    `cost`, which DOES accrue, so a want refused through the fade is louder
    when the fade ends. A door could not tell those two apart; that difference
    is the whole of what 85 bought.
    """
    stamp = _his_turn(store)
    d = _gate_at(store, since=since, stamp=stamp).decide(
        _mull(), episode="e1", present=[])
    assert d["act"] is acts and d["why"] == why, d
    if since < moment_mod.HIS_TURN_FADE_S:
        assert d["damper_why"] == "his_turn"


def test_THE_DAMPER_FADES_LINEARLY_AND_REACHES_EXACTLY_ZERO(store):
    """Linear, because 85 says "gone by about 120 s" and a half-life never is.

    A half-life would leave a small permanent damper on every want for ever
    and bring the floor-underflow question `_told_silent_damper` has to carry
    (`TOLD_SILENT_FLOOR`) into a term that does not need it.
    """
    stamp = _his_turn(store)
    seen = []
    for since in (0.0, 30.0, 60.0, 90.0, 120.0, 1000.0):
        g = _gate_at(store, since=since, stamp=stamp)
        seen.append(round(g._his_turn_damper(1000.0), 6))
    assert seen == [22.0, 16.5, 11.0, 5.5, 0.0, 0.0], seen
    assert moment_mod.W_HIS_TURN == 22.0
    assert moment_mod.HIS_TURN_FADE_S == 120.0
    #: STRICTLY DECREASING over the fade, so no mutant that flips the sign or
    #: drops the subtraction passes by landing on the same endpoints.
    assert seen[:5] == sorted(seen[:5], reverse=True)


def test_A_FULL_OBLIGATION_STILL_ACTS_THE_INSTANT_HE_STOPS(store):
    """**The weight is a BAND and this is its upper bound.**

    Design section 7 prices an obligation at "value enough to clear any
    availability short of a hard refusal", so a damper that silenced one for
    two minutes after every turn of his would be the door 83 removed wearing a
    damper's clothes. 22.0 was chosen to sit under that: a full obligation at
    a present person reaches `act_p` 10.0 against rung 4's floor of 8.0 with
    the damper at FULL strength.
    """
    stamp = _his_turn(store)
    g = _gate_at(store, since=0.0, stamp=stamp)
    d = g.decide(Candidate(source="agenda", target="id:Ryan", value=30.0,
                           lowest_rung=4, why="intention"),
                 episode="o1", present=["id:Ryan"])
    assert d["dampers"] == pytest.approx(moment_mod.W_HIS_TURN)
    assert d["act"] is True and d["act_p"] == pytest.approx(10.0)
    assert d["act_p"] > d["floor"]


def test_THE_ROBOTS_OWN_TURN_IS_NOT_HIS_AND_DAMPS_NOTHING(store):
    """`role='user'` IS NOT HIS TURN, which is the one thing this must not get
    wrong.

    The social layer writes `role='user'` rows with `source='social'`
    (migration 0020), so a reader that took them for his would let the robot's
    own remark damp its own next want -- and the quiet gate paid exactly that
    on 2026-10-13, reading his quiet as 255 s when his last voice turn was 71
    minutes old. The reader is the inner life's `since_his_turn_s`, whose
    sources come from `row_keys.HIS_TURN_SOURCES` and are not typed anywhere.
    """
    from brain.row_keys import HIS_TURN_SOURCES, TURN_ROLE_HIS

    assert "social" not in HIS_TURN_SOURCES
    store.append("turns", {"session_id": "reachy", "role": TURN_ROLE_HIS,
                           "text": "a remark", "source": "social"}, writer="test")
    g = _gate_at(store, since=0.0)
    assert g._his_turn_damper(1000.0) == 0.0
    assert g.decide(_mull(), episode="e1", present=[])["act"] is True


def test_AN_UNREADABLE_TURNS_TABLE_DAMPS_NOTHING_AND_DOES_NOT_CRASH(store):
    """`None` is NO CONSTRAINT, not "he has never spoken".

    The permissive direction, matching the source function's own choice and a
    gate with no such term at all: an unreadable `turns` table must not damp
    every want for ever. The restrictive reading would silence the robot on a
    store hiccup, which is the failure this tree calls worse.
    """
    g = _gate_at(store, since=0.0)
    #: HE HAS NEVER SPOKEN: no rows at all.
    assert g._his_turn_damper(1000.0) == 0.0
    #: AND THE READ ITSELF FAILING is the same answer, not an exception.
    g2 = _gate_at(store, since=0.0)
    g2._store = object()
    assert g2._his_turn_damper(1000.0) == 0.0


def test_THE_DAMPER_IS_READ_ONCE_A_TICK_AND_NOT_ONCE_A_CANDIDATE(store, monkeypatch):
    """`_told_silent_damper`'s memo, for its reason: a tick decides every
    candidate the drain produced -- 207 on gx10-1's store -- and this is a
    store query each time. Keyed on the monotonic instant rather than timed
    out, so it cannot serve a stale answer into a later tick.

    **COUNTED AT THE READER AND NOT AT THE CONNECTION**: the damper's whole
    point is that it goes through `since_his_turn_s` rather than a query
    typed in the gate, so the reader is the right thing to count -- and a
    count at `sqlite3.Connection.execute` is not available anyway (the
    attribute is read-only).
    """
    from brain.mind_loop import inner_life as il_mod

    stamp = _his_turn(store)
    g = _gate_at(store, since=0.0, stamp=stamp)
    reads = [0]
    real = il_mod.since_his_turn_s

    def counting(*a, **kw):
        reads[0] += 1
        return real(*a, **kw)

    monkeypatch.setattr(il_mod, "since_his_turn_s", counting)
    for i in range(5):
        g.decide(_mull(), episode=f"e{i}", present=[])
    assert reads[0] == 1, f"{reads[0]} reads for one tick's candidates"
    #: AND A LATER TICK RE-READS, so the memo is not a cache with a lifetime.
    g._clock = lambda: 2000.0
    g.decide(_mull(), episode="later", present=[])
    assert reads[0] == 2


# -------------------------- the night, as the gate actually decides it (202 2a)


def test_THE_NIGHT_HOLD_ON_A_MULL_IS_RESTING_AND_NOT_A_QUIET_DAMPER(store):
    """**A BRIEF PREMISE CORRECTED, and the ruling that followed it.**

    Brief 202 said every door the inner life carried "has a term waiting in
    the gate the social layer already runs", and named `W_QUIET` as the one
    that holds a mull at 03:00. Measured, that is not this gate: `W_QUIET`,
    `W_RECENCY` and `W_RESTING` live in `mind.gate.dampers`, whose ONE caller
    is `mind/route.py:254` -- the mind router. `Gate._dampers` applies
    `W_CONVERSING` and `W_TOLD_SILENT` and, from 202, `W_HIS_TURN`. There is
    no quiet-hours term here and no clock rule of any kind.

    **RULED 2026-10-16 (the planning session, on Ryan's 26.2): none is added.**
    "Night is energy, not a gate" -- "I'd rather this be a system that gives
    the robot less energy / makes it fall asleep faster at night" -- and this
    gate's own docstring is implementing exactly that: "night reaches the
    decision through A6's energy and the rest damper, so a sleeping robot
    initiates nothing without a clock rule anywhere in it -- and a robot awake
    at 3 a.m. is not refused for the hour's sake."

    So the arm asserts what the gate DOES, not what the brief described.
    """
    assert not hasattr(moment_mod, "W_QUIET")
    used = {n for n in dir(gate_math) if n.startswith("W_")}
    assert {"W_QUIET", "W_RECENCY", "W_RESTING"} <= used, "the router's weights moved"

    import ast
    import inspect
    import textwrap
    src = (textwrap.dedent(inspect.getsource(moment_mod.Gate._dampers))
           + textwrap.dedent(inspect.getsource(moment_mod.Gate._told_silent_damper))
           + textwrap.dedent(inspect.getsource(moment_mod.Gate._his_turn_damper)))
    #: BOTH SPELLINGS, because `W_CONVERSING` is `gate_math.W_CONVERSING` (an
    #: Attribute) and `W_HIS_TURN` is this module's own (a Name). A census
    #: that walked only one would print a clean wrong number -- the
    #: denominator-beside-the-verdict rule, in the instrument.
    applied = {n.attr for n in ast.walk(ast.parse(src))
               if isinstance(n, ast.Attribute) and n.attr.startswith("W_")}
    applied |= {n.id for n in ast.walk(ast.parse(src))
                if isinstance(n, ast.Name) and n.id.startswith("W_")}
    assert applied == {"W_CONVERSING", "W_TOLD_SILENT", "W_HIS_TURN"}, applied


def test_A_STARVED_MULL_IS_REFUSED_RESTING_AND_ACTS_AWAKE_AT_THREE(store):
    """The two readings the night turns on, driven side by side.

    After 201 the need no longer zeroes at night, so a fully starved mull is
    worth 16.0 against a floor of 11.0 at 03:00. Asleep, `resting` refuses it
    BEFORE any arithmetic -- which is 81's "not while sleeping" and decision
    67 -- and the dampers are 0.0, so the refusal is a rule and not a sum that
    nearly cleared. Awake, it acts, and the discharge resets the need: that is
    the design under 83 and 26.2 and not an oversight.
    """
    import datetime
    import zoneinfo

    from mind.drives import DEFAULT_TZ, VALUE_PER_RESTLESS

    night = datetime.datetime(2026, 10, 17, 3, 0, 0,
                              tzinfo=zoneinfo.ZoneInfo(DEFAULT_TZ)).timestamp()
    def decide_at(depth: float, label: str):
        clock = (1000.0).__float__
        m = moment_mod.Moment(store, relay=_Relay(), rest=_Rest(depth),
                              clock=clock, wall=lambda: night)
        g = moment_mod.Gate(store, m, clock=clock, wall=lambda: night, rng=None)
        return g.decide(_mull(VALUE_PER_RESTLESS), episode=label, present=[])

    seen = {label: decide_at(depth, label)
            for label, depth in (("asleep", 1.0), ("awake", 0.0))}

    assert seen["asleep"]["act"] is False and seen["asleep"]["why"] == "resting"
    assert seen["asleep"]["dampers"] == 0.0, "resting is a refusal, not a damper here"
    assert seen["awake"]["act"] is True and seen["awake"]["why"] == "act"
    assert seen["awake"]["drive"] == pytest.approx(16.0)
    assert seen["awake"]["floor"] == pytest.approx(11.0)
