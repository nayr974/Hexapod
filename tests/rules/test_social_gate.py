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


class _Rest:
    def __init__(self, depth: float = 0.0) -> None:
        self.depth = depth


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
    c = candidate()
    assert g.decide(c, episode="ep1", present=["id:Ryan"])["act"] is True
    second = g.decide(c, episode="ep1", present=["id:Ryan"])
    assert second["act"] is False and second["why"] == "drawn_this_episode"
    #: A NEW EPISODE IS A NEW DRAW, and the key is the episode's identity rather
    #: than a time window -- a window would redraw whenever it rolled, which is
    #: the "one draw per episode" rule becoming "one draw per window".
    assert g.decide(c, episode="ep2", present=["id:Ryan"])["act"] is True
    #: AND A DIFFERENT RUNG IS A DIFFERENT DRAW in the same episode: the rule is
    #: per (person, rung, episode), so an escalation is not blocked by rung 0.
    assert g.decide(candidate(rung=rows.RUNG_VALENCE), episode="ep1",
                    present=["id:Ryan"])["act"] is True


def test_a_rate_test_over_a_SIMULATED_HOUR_catches_a_redraw_per_tick(store):
    """The plan's own instrument for the one-draw rule: a mutant that redraws per
    tick is invisible at one call and obvious over an hour. 360 ticks at 10 s with
    one episode must produce ONE draw, not 360."""
    now = [1000.0]
    _m, g = build(store, clock=lambda: now[0])
    c = candidate()
    for _ in range(360):
        now[0] += 10.0
        g.decide(c, episode="the_one_episode", present=["id:Ryan"])
    assert g.draws == 1, f"{g.draws} draws in one episode over a simulated hour"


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
    """The unmute is not an invitation (design 7: post-unmute 10 for 1800 s)."""
    now = [1000.0]
    _m, g = build(store, clock=lambda: now[0])
    inside = g.decide(candidate(), episode="e1", present=["id:Ryan"],
                      unmuted_at=now[0] - 60.0)
    assert inside["damper_why"] == "post_unmute" and inside["dampers"] > 0.0
    outside = g.decide(candidate(), episode="e2", present=["id:Ryan"],
                       unmuted_at=now[0] - moment_mod.POST_UNMUTE_DAMPER_S - 1.0)
    assert outside["dampers"] == 0.0, "the damper outlived its window"


def test_a_rung_THAT_IS_NOT_BUILT_is_refused_with_a_reason(store):
    """Rungs 4 and 5 are speech and phase E. A candidate asking for one is refused
    with a REASON rather than silently dropped, so a census can see that phase E
    was wanted rather than that nothing happened."""
    now = [1000.0]
    _m, g = build(store, clock=lambda: now[0])
    d = g.decide(candidate(rung=4), episode="e", present=["id:Ryan"])
    assert d["act"] is False and d["why"] == "rung_not_built"


def test_the_REFRACTORY_is_read_by_QUERY_over_the_act_rows(store):
    """Not from a counter this process holds: a restart must not forget it, and a
    counter can drift from the rows a census reads. The act is written by the real
    writer, so the row the query finds is the row production writes."""
    now = [1000.0]
    m, g = build(store, clock=lambda: now[0])
    answerer = bid_mod.Answerer(store, m, hub=_Hub(1), relay=_Relay(),
                                session_id="reachy", clock=lambda: now[0],
                                wall=lambda: BASE_WALL + now[0] - 1000.0)
    m.tick(present=["id:Ryan"])
    answerer.initiate(rung=rows.RUNG_COMPOSED, who="id:Ryan", why="curiosity")

    d = g.decide(candidate(), episode="fresh", present=["id:Ryan"])
    assert d["act"] is False and d["why"] == "refractory"
    now[0] += moment_mod.REFRACTORY_S[rows.RUNG_COMPOSED] + 1.0
    assert g.decide(candidate(), episode="later", present=["id:Ryan"])["act"] is True


def test_a_REFRACTORY_survives_a_restart_because_it_is_a_query(store):
    """The gate is rebuilt with no memory and the refusal still holds."""
    now = [1000.0]
    m, g = build(store, clock=lambda: now[0])
    answerer = bid_mod.Answerer(store, m, hub=_Hub(1), relay=_Relay(),
                                session_id="reachy", clock=lambda: now[0],
                                wall=lambda: BASE_WALL + now[0] - 1000.0)
    m.tick(present=["id:Ryan"])
    answerer.initiate(rung=rows.RUNG_COMPOSED, who="id:Ryan", why="curiosity")

    _m2, fresh_gate = build(store, clock=lambda: now[0])
    d = fresh_gate.decide(candidate(), episode="after_restart", present=["id:Ryan"])
    assert d["why"] == "refractory", "a fresh process forgot the refractory"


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

    _m, g = build(store, clock=lambda: now[0], seed=None)
    g._rng = _AlwaysExplore()
    #: A zero-value candidate is refused by the posterior arm (`act_p` 0).
    d = g.decide(candidate(value=0.0), episode="e", present=["id:Ryan"])
    assert d["act"] is True and d["why"] == "epsilon" and d["epsilon"] is True

    #: But not over the rest clamp.
    _m2, resting = build(store, clock=lambda: now[0], seed=None)
    resting._rng = _AlwaysExplore()
    r = resting.decide(candidate(value=0.0), episode="e",
                       present=["id:Ryan"])
    assert r["act"] is True        # no rest here; the clamp case is below
    _m3, asleep = build(store, clock=lambda: now[0], rest=_Rest(1.0), seed=None)
    asleep._rng = _AlwaysExplore()
    a = asleep.decide(candidate(value=0.0), episode="e", present=["id:Ryan"])
    assert a["act"] is False and a["why"] == "resting", "epsilon overrode the clamp"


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

    #: THEN NONE -- and the refusal is the REFRACTORY, not the per-episode rule,
    #: which I had assumed and the sequence corrected. The answerer wrote a rung-1
    #: act seconds ago, so the gate reads that ROW and refuses the same rung for
    #: 60 s. Both rules are live; the refractory simply outranks the draw here,
    #: and asserting the one I expected would have been asserting my model of the
    #: composition rather than the composition.
    d = g.decide(candidate(rung=rows.RUNG_EMOTION), episode="ep", present=["id:Ryan"])
    assert d["act"] is False and d["why"] == "refractory"

    #: past the refractory the draw happens, and the SECOND one in that episode
    #: is refused by the per-episode rule -- so the two refusals are driven in the
    #: order the robot would meet them.
    now[0] += moment_mod.REFRACTORY_S[rows.RUNG_EMOTION] + 1.0
    first = g.decide(candidate(rung=rows.RUNG_EMOTION), episode="ep",
                     present=["id:Ryan"])
    assert first["act"] is True, first["why"]
    again = g.decide(candidate(rung=rows.RUNG_EMOTION), episode="ep",
                     present=["id:Ryan"])
    assert again["act"] is False and again["why"] == "drawn_this_episode"

    #: and the cool-down is visible as refusals with their own names, which is
    #: what makes a rate that looks wrong diagnosable rather than mysterious
    assert g.describe()["refused"]["drawn_this_episode"] >= 1
    assert g.describe()["refused"]["refractory"] >= 1


def test_an_act_row_with_an_UNREADABLE_STAMP_refuses_rather_than_acts(store):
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
    _m, g = build(store, clock=lambda: now[0])
    store.append("ledger", {"source": rows.SOURCE, "json": {
        "event": rows.ACT, "ts": "not a stamp", "kind": rows.ACT_COMPOSED,
        "rung": rows.RUNG_COMPOSED, "who": "id:Ryan", "why": "x",
        "opening": None, "delivered": True, "clients": 1,
        "openness": rows.OPENNESS_AVAILABLE, "f": None,
        "parts": ["glance"], "render": None,
    }}, writer="a.damaged.or.older.writer")
    d = g.decide(candidate(), episode="e", present=["id:Ryan"])
    assert d["act"] is False and d["why"] == "refractory", \
        "an act of unknown age was treated as old enough to act again on"
