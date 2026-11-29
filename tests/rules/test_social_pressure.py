"""TASK 139.2: the pressure the gate was passed as the literal 0.0.

WHAT THIS FILE IS FOR. D1 built the candidates' pressure (route's 300 s half-life, the
0.05 floor, the 20.0 cap), design 3.4 says "pressure integrates: wants below threshold
accumulate rather than vanish", and `moment.py`'s one production call passed `0.0`, so the
mechanism reached no decision on any box and three of six agenda origins could never clear
rung 4 at any gain (results 139 s7c). This drives the integration through the REAL GATE
over a clock and compares the times against the table pre-registered in results 139 s7d
BEFORE this code existed.

THE PREDICTIONS ARE NOT COMPUTED HERE FROM THE IMPLEMENTATION'S OWN CONSTANTS. They are
the literal numbers from s7d, typed in, because an expectation routed through the code
under test is not an expectation (CLAUDE.md, task 130 s2.3). The continuous solution is
`t = -tau x ln(1 - need / (rate x tau))`; what the gate does is a discrete left-hand sum
over ticks, which is why s7d's tolerance is one tick interval or 10 %, whichever is larger.
"""

from __future__ import annotations

import math
import random

import pytest
from brain.social import moment as moment_mod
from brain.social import rows
from brain.store import Store
from mind.candidates import Candidate

from mind import candidates as cand
from mind import gate as gate_math

BASE_WALL = 1_760_000_000.0

#: The tick interval the sequences drive. Shorter than the shortest predicted time
#: (20.5 s) so every origin takes more than one tick, because a table whose every row
#: clears on the first tick measures the gain and not the integration (s7d's
#: degeneracy clause).
TICK_S = 10.0

#: **FROM RESULTS 139 s7d, TYPED IN.** origin -> (value, continuous t at gain 0,
#: continuous t at gain 0.25). `None` means "clears on the first offering".
#: These are the CONTINUOUS solution `t = -tau x ln(1 - need / (rate x tau))`, which is
#: what was pre-registered; `first_admitting_tick` below is the DISCRETE scheme the gate
#: really runs, and the difference between them is measured rather than smoothed over.
PREDICTED = {
    "becoming": (6.0, 113.7, 20.5),
    "loom": (5.0, 184.2, 76.4),
    "reverie": (4.0, 268.4, 140.5),
    "spool": (7.0, 53.1, None),
    "ritual": (9.0, None, None),
    "intention": (12.0, None, None),
}
OBLIGATION_VALUE = 30.0
#: **s7d WAS PRE-REGISTERED AT RUNG 4's 8.0** and rung 4 costs 5.0 since 696
#: (Ryan, 2026-11-29: "Let's go with 5."). The table is a measurement of the
#: pressure INTEGRAL, so it is still driven at the floor it was registered at:
#: through the real gate, at an availability penalty that puts that 8.0 on the
#: rung (`floor = cost x penalty`). At 5.0 itself most of these origins clear on
#: value alone and the table would measure the gain (s7d's degeneracy clause).
S7D_FLOOR = 8.0
S7D_PENALTY = S7D_FLOOR / moment_mod.RUNG_COST[4]


@pytest.fixture()
def store(tmp_path):
    return Store.open(tmp_path / "hexapod.db")


def build(store, *, clock, rest=None, seed: int | None = 7):
    def wall() -> float:
        #: The wall clock moves WITH the monotonic one, as on the box: the refractory
        #: ages act rows by their wall stamps and the moment row carries a wall `ts`.
        return BASE_WALL + clock() - 1000.0

    m = moment_mod.Moment(store, rest=rest, clock=clock, wall=wall)
    g = moment_mod.Gate(store, m, clock=clock, wall=wall,
                        rng=None if seed is None else random.Random(seed))
    return m, g


def agenda_candidate(*, value: float, who: str | None = None, why: str = "w",
                     obligation: bool = False) -> Candidate:
    """An agenda candidate at the rung the agenda asks for (4, speech)."""
    return Candidate(source="agenda", target=who, value=value, lowest_rung=4,
                     why=why, obligation=obligation)


def seconds_to_act(store, *, value: float, present: list[str], who: str | None,
                   limit_s: float = 900.0) -> float | None:
    """Offer one candidate every TICK_S until the gate acts; the elapsed seconds.

    THE MEASUREMENT IS THE GATE'S, not arithmetic: a fresh `Gate` and `Moment` per
    call, the candidate offered again on every tick exactly as `MomentTask._initiate`
    would, and the answer is the first tick whose decision says `act`.
    """
    now = [1000.0]
    _m, g = build(store, clock=lambda: now[0], seed=None)   # seed None: no epsilon rng
    started = now[0]
    c = agenda_candidate(value=value, who=who)
    while now[0] - started <= limit_s:
        d = g.decide(c, episode="e1", present=present,
                     availability_penalty=S7D_PENALTY)
        assert d["floor"] == pytest.approx(S7D_FLOOR), d
        if d["act"]:
            return now[0] - started
        assert d["why"] == "cost", f"refused for {d['why']}, not cost"
        now[0] += TICK_S
    return None


# ------------------------------------------------- the pre-registered table


def first_admitting_tick(value: float, gain: float) -> float | None:
    """THE SCHEME THE GATE RUNS, written out here rather than imported.

    Two properties of the implementation put it behind the continuous curve, both of
    them right and neither of them in s7d's arithmetic:

    1. **the first offering plants the stamp and accrues nothing**, because an integral
       needs an interval and the first refusal has no previous instant to measure from;
    2. **a refusal's accrual is first SEEN one offering later and decayed once**: the
       gate reads the pressure before it decides and writes it after, so what tick
       `n + 1` sees is tick `n`'s total carried across the interval.

    So `seen(n+1) = (seen(n) + rate x tick) x 0.5 ** (tick / halflife)`, with the add
    skipped at `n = 0`. Written from the published constants, NOT by calling the code
    under test (CLAUDE.md, task 130 s2.3: an expectation routed through the subject is
    poisoned by the subject's behaviour).
    """
    decay_per_tick = 0.5 ** (TICK_S / cand.PRESSURE_HALFLIFE_S)
    seen = 0.0
    for n in range(600):
        if (value + seen) * (1.0 + gain) > S7D_FLOOR:
            return n * TICK_S
        stored = seen + (cand.PRESSURE_RATE_PER_S * TICK_S if n >= 1 else 0.0)
        seen = stored * decay_per_tick
    return None


@pytest.mark.parametrize("origin", sorted(PREDICTED))
@pytest.mark.parametrize("gain_label", ["absent", "present"])
def test_the_PREREGISTERED_time_to_clear(store, origin, gain_label):
    """s7d's table, driven through the real gate.

    The assertion is EXACT against the discrete scheme above -- a tolerance band would
    have let a changed curve hide inside it -- and the distance from s7d's continuous
    number is asserted to be LATE BY ONE TO THREE TICKS, which is the discretisation and
    nothing else. A faster-than-continuous result or a lateness beyond three ticks is a
    different curve and fails here.
    """
    value, t0, t25 = PREDICTED[origin]
    gain = 0.25 if gain_label == "present" else 0.0
    who = "id:Ryan" if gain_label == "present" else None
    present = ["id:Ryan"] if gain_label == "present" else []
    continuous = t25 if gain_label == "present" else t0

    got = seconds_to_act(store, value=value, present=present, who=who)
    expected = first_admitting_tick(value, gain)
    assert got == expected, (
        f"{origin} at gain {gain}: measured {got}, the discrete scheme says {expected}")
    if continuous is None:
        assert got == 0.0, "this origin clears on its own value, with no pressure"
        return
    late = got - continuous
    assert TICK_S <= late <= 3 * TICK_S, (
        f"{origin} at gain {gain}: {late:+.1f}s against s7d's continuous {continuous}s, "
        f"outside the one-to-three-tick discretisation lag")


def test_the_DISTANCE_from_s7ds_continuous_table_is_discretisation_and_is_PRINTED(store,
                                                                                 capsys):
    """The table s7d will be corrected by, printed, with clause 1's verdict.

    **CLAUSE 1 OF s7d's READING RULE FAILS AS WRITTEN.** It allowed one tick or 10 %,
    and five of the seven timed cells are outside that -- all of them LATE, by one to
    three ticks, for the two reasons `first_admitting_tick` names. The pre-registration
    predicted a continuous integral and the gate runs a discrete one; that was my
    omission when writing it, and the band is NOT widened after the fact to cover it.
    What replaces it is stricter: an exact match against the discrete scheme.
    """
    lines = [f"{'origin':<10}{'gain':>5}{'s7d cont':>10}{'discrete':>10}"
             f"{'measured':>10}{'late':>8}  clause 1 as written"]
    outside = 0
    for origin in sorted(PREDICTED):
        value, t0, t25 = PREDICTED[origin]
        for gain, continuous in ((0.0, t0), (0.25, t25)):
            if continuous is None:
                continue
            who = "id:Ryan" if gain else None
            present = ["id:Ryan"] if gain else []
            got = seconds_to_act(store, value=value, present=present, who=who)
            model = first_admitting_tick(value, gain)
            tol = max(TICK_S, 0.10 * continuous)
            verdict = "within" if abs(got - continuous) <= tol else "OUTSIDE"
            outside += verdict == "OUTSIDE"
            lines.append(f"{origin:<10}{gain:>5.2f}{continuous:>10.1f}{model:>10.1f}"
                         f"{got:>10.1f}{got - continuous:>+8.1f}  {verdict}")
    with capsys.disabled():
        print("\n" + "\n".join(lines) + "\n")
    #: PINNED, so the correction cannot be quietly re-litigated: FIVE of the seven
    #: timed cells. I wrote "four" from a hand count of the same run and this
    #: assertion corrected it, which is the argument for the number living in a test.
    assert outside == 5, (
        f"{outside} cells outside s7d's pre-registered tolerance, not the five "
        "recorded in results 139 s7f")


def test_the_table_is_NOT_passing_by_degeneracy(store):
    """s7d's clause 4: at least three origins must actually NEED pressure.

    A run in which everything clears on the first tick would pass every row above
    while measuring the gain rather than the integration -- 138's lesson, where a
    17-of-20 agreement rule was cleared by `unclear` on both sides.
    """
    needed = [o for o, (_v, t0, _t25) in PREDICTED.items() if t0]
    assert len(needed) >= 3, "fewer than three origins need pressure at gain 0"
    #: AND THEY NEED IT FOR REAL, at the gain their prediction is for: value alone must
    #: be refused there, or the row is measuring the gain rather than the integration.
    for origin in needed:
        value, t0, t25 = PREDICTED[origin]
        for gain, predicted in ((0.0, t0), (0.25, t25)):
            if not predicted:
                continue
            act_p = gate_math.act_probability(
                drive=gate_math.drive_net(bid_value=value, pressure=0.0,
                                          damper_total=0.0),
                gains_total=gain, act_mult=1.0)
            assert act_p <= S7D_FLOOR, (
                f"{origin} at gain {gain} clears s7d's 8.0 on value alone; that cell is "
                "not a pressure case and its time is the gain's, not the integral's")


def test_an_OBLIGATION_is_admitted_at_once_and_banks_NOTHING(store):
    """s7d: an obligation is unaffected by pressure, at every gain.

    30.0 clears rung 4's 5.0 on the first offering, so it never takes the `cost`
    refusal and never accrues -- which is the right shape: a promise is not a want
    that has to earn its way up.
    """
    now = [1000.0]
    m, g = build(store, clock=lambda: now[0], seed=None)
    c = agenda_candidate(value=OBLIGATION_VALUE, who="id:Ryan", obligation=True)
    for present in ([], ["id:Ryan"]):
        d = g.decide(c, episode=f"e-{len(present)}", present=present)
        assert d["act"] and d["pressure"] == 0.0
    assert m.pressure_of(cand.pressure_key(c)) == 0.0


# ------------------------------------------------- what accrues, and what does not


@pytest.mark.parametrize(("why", "kwargs", "rest_depth"), [
    ("resting", {}, 0.5),
    ("speaking", {"speaking": True}, 0.0),
    ("rung_not_built", {}, 0.0),
])
def test_only_a_COST_refusal_accrues(store, why, kwargs, rest_depth):
    """Design 3.4 is about wants BELOW THRESHOLD, not wants a rule has blocked.

    A want that accumulated through `resting` or `speaking` would be integrating the
    robot's constraints rather than its own wanting, and would come out of a night's
    sleep at the cap.
    """
    now = [1000.0]

    #: TASK 171: the real scalar at that depth, not a class with one attribute.
    from tests.conftest import rest_scalar_at

    m, g = build(store, clock=lambda: now[0],
                 rest=rest_scalar_at(rest_depth), seed=None)
    c = agenda_candidate(value=4.0, who="id:Ryan", why="w")
    if why == "rung_not_built":
        c = Candidate(source="agenda", target="id:Ryan", value=4.0, lowest_rung=9,
                      why="w")
    key = cand.pressure_key(c)
    for _ in range(5):
        d = g.decide(c, episode="e1", present=["id:Ryan"], **kwargs)
        assert d["why"] == why, f"expected {why}, got {d['why']}"
        now[0] += 60.0
    assert m.pressure_of(key, now=now[0]) == 0.0, f"{why} banked pressure"


def test_a_NO_DRIVE_refusal_accrues_nothing_either(store):
    """`no_drive` means the dampers took everything, which is not a want held back.

    **RENAMED BY 141 commit 1**: this refusal was spelled `posterior` and was never about a
    posterior -- it is the dominating-damper case. `posterior` now means the person's
    welcome draw refused an act the drive could have afforded.

    The discriminating case is a damper larger than the value, where `drive_net`'s own
    max zeroes the drive: the gate says `posterior`, not `cost`, and nothing banks.
    """
    now = [1000.0]
    m, g = build(store, clock=lambda: now[0], seed=None)
    #: Speaking adds W_CONVERSING 20 -- but `speaking` is refused before the economics,
    #: so the shape that reaches `posterior` is the muted damper against a small value.
    c = agenda_candidate(value=1.0, who="id:Ryan")
    for _ in range(3):
        d = g.decide(c, episode="e1", present=["id:Ryan"], muted=True)
        assert d["why"] == "no_drive", d["why"]
        now[0] += 60.0
    assert m.pressure_of(cand.pressure_key(c), now=now[0]) == 0.0


def test_an_EPSILON_exploration_does_not_also_bank_pressure(store):
    """Epsilon overrides a `cost` refusal; the accrual reads `decision["why"]`.

    If it read the raw refusal instead, an explored want would both act AND bank, so
    its next offering would come up with pressure it never waited for.
    """
    now = [1000.0]
    #: **SEED 6**, found by driving seeds until one explores inside six offerings: epsilon
    #: is 0.05 per person-day, so most seeds never fire and a test that assumed one would
    #: pass for the wrong reason. It was seed 31 until 141 commit 1 added the welcome draw,
    #: which consumes the same rng and shifts every later call -- a seeded fixture is a
    #: fixture of the whole call sequence, not of one consumer, so adding a draw anywhere
    #: re-rolls it. The seed is named because it is a fixture.
    m, g = build(store, clock=lambda: now[0], seed=6)
    c = agenda_candidate(value=4.0, who="id:Ryan")
    seen = []
    for i in range(6):
        seen.append(g.decide(c, episode=f"e{i}", present=["id:Ryan"])["why"])
        now[0] += TICK_S
    #: **THE REFUSALS ARE NOW `cost` OR `posterior` DEPENDING ON THE DRAW** (141): a seeded
    #: rng draws a welcome per episode, so the same candidate can be refused for the rung's
    #: price at one episode and for the person's welcome at the next. What this test is
    #: about is unchanged -- an explored tick banks no pressure -- so it asserts that
    #: epsilon fired at all rather than pinning which arm each refusal took.
    assert "epsilon" in seen, f"seed 31 no longer explores: {seen}"
    #: THE EXPLORED TICK BANKED NOTHING. Five `cost` refusals follow it, of which the
    #: first plants the stamp, so four intervals accrued: anything more means the
    #: epsilon tick banked too.
    banked = m.pressure_of(cand.pressure_key(c), now=now[0])
    #: At most one interval per NON-epsilon tick, and strictly fewer than six intervals'
    #: worth: the explored ticks banked nothing.
    cost_ticks = sum(1 for why in seen if why == "cost")
    assert banked <= cost_ticks * cand.PRESSURE_RATE_PER_S * TICK_S + 1e-9, (banked, seen)
    assert banked > 0.0, "nothing accrued at all, so this is not watching the accrual"


# ------------------------------------------------- the bounds


def test_ONE_refusal_cannot_be_credited_for_an_HOUR_away(store):
    """`PRESSURE_GAP_CAP_S`: the decay handles an absence, the ADD must not.

    A want offered, gone for an hour and offered again would otherwise add 72 units in
    one step (an hour x the rate, before the cap) and clear everything at once.
    """
    now = [1000.0]
    m, _g = build(store, clock=lambda: now[0], seed=None)
    m.press("agenda:-:w", now=now[0])
    now[0] += 3600.0
    after = m.press("agenda:-:w", now=now[0])
    assert after == pytest.approx(cand.PRESSURE_RATE_PER_S * cand.PRESSURE_GAP_CAP_S)


def test_a_FORGOTTEN_want_falls_off_at_the_floor(store):
    """Route's 0.05 floor, through the moment: "no entry" and "a tiny entry" are one
    state for a reader, so a want nobody has offered for long enough disappears."""
    now = [1000.0]
    m, _g = build(store, clock=lambda: now[0], seed=None)
    for _ in range(10):
        now[0] += 60.0
        m.press("agenda:-:w", now=now[0])
    assert m.pressure_of("agenda:-:w", now=now[0]) > cand.PRESSURE_FLOOR
    #: Far enough out that the entry falls under the floor.
    now[0] += 4000.0
    assert m.pressure_of("agenda:-:w", now=now[0]) == 0.0


def test_a_300_WANT_ROTATION_ALL_CLIMB_and_none_is_starved(store):
    """**139.2b's ruling, and the test 139.2's bound would have failed.**

    A count bound drops somebody on every press, and in a rotation larger than the bound
    the somebody is always whoever is about to be offered next: 139.2's stamp cap made
    NOTHING accrue for ANY want, and its 32-key value cap left about 85 % of gx10-1's 207
    open curiosities structurally unreachable -- trimmed to nothing each pass, re-adding
    ~0.2, tied at the bottom for ever, with rows identical to a want that was merely slow.

    So this drives 300 wants, nearly fifty times the old bound, and asserts that EVERY one
    of them reaches `first_admitting_tick`'s clearing time for its value -- the same
    discrete scheme s7f's table is checked against. The rotation's pass is the tick: each
    want is offered once per pass, so the gap per want is the pass's length.
    """
    wants = 300
    value = 6.0                          # becoming's, clearing at gain 0 by s7f's table
    now = [1000.0]
    m, _g = build(store, clock=lambda: now[0], seed=None)
    keys = [f"curiosity:-:q{i}" for i in range(wants)]
    per_pass = TICK_S
    #: s7f's discrete scheme, in passes: the same arithmetic the table is read with.
    need_ticks = int(first_admitting_tick(value, 0.0) / TICK_S)

    for _pass in range(need_ticks + 1):
        for key in keys:
            m.press(key, now=now[0])
        now[0] += per_pass
    #: EVERY want, not the loudest: the assertion that a count bound cannot pass.
    cleared = [k for k in keys
               if (value + m.pressure_of(k, now=now[0])) > S7D_FLOOR]
    assert len(cleared) == wants, (
        f"{wants - len(cleared)} of {wants} wants were starved by the bound; "
        "139.2's 32-key cap would have starved about 268 of them")
    assert len(m._pressure) == wants, "the dict is not holding the whole rotation"


def test_a_want_UNOFFERED_FOR_THE_TTL_is_forgotten(store):
    """The age bound's other half: memory is bounded by the wants of the last 40 minutes.

    Eight half-lives, so a value carried from then would be 1/256 of the 20.0 cap -- an
    order of magnitude under the 0.05 floor -- and cannot contribute to any decision.
    """
    now = [1000.0]
    m, _g = build(store, clock=lambda: now[0], seed=None)
    for _ in range(6):
        now[0] += 30.0
        m.press("agenda:-:kept", now=now[0])
    assert m.pressure_of("agenda:-:kept", now=now[0]) > 0.0

    #: Past the TTL, and the pruning happens on the NEXT press of anything.
    now[0] += cand.PRESSURE_STAMP_TTL_S + 1.0
    m.press("agenda:-:other", now=now[0])
    assert "agenda:-:kept" not in m._pressure, "a want unoffered for the TTL was kept"
    assert "agenda:-:kept" not in m._pressure_at


def test_THE_CEILING_IS_SEEN_TO_LOG_and_drops_the_OLDEST(store, caplog):
    """A safety net that acts silently is the 32-cap's fault in a larger size.

    So reaching `PRESSURE_KEYS_CEILING` writes a `social.pressure_ceiling` row carrying the
    dict's size, its oldest age and what was dropped -- counts and ages, never the keys,
    which would turn a warning into a census of what the robot wants -- and a WARNING line
    for a reader of `brain.log`. The drop is of the OLDEST, not the smallest: dropping the
    smallest is what starved the rotation above.
    """
    import logging

    now = [1000.0]
    m, _g = build(store, clock=lambda: now[0], seed=None)
    #: Every stamp fresh, so the age prune cannot reach them and the ceiling is what fires.
    #: **AGE AND VALUE RUN OPPOSITE WAYS ON PURPOSE**: the OLDEST keys carry the LARGEST
    #: pressure. The first version of this fixture made them run together, so "drop the
    #: oldest" and "drop the smallest" removed the same keys and the audit found the
    #: smallest-first mutant alive -- a fixture sitting exactly where a wrong rule and a
    #: right one agree, which is where the tidiest input usually sits (CLAUDE.md, 112
    #: group 5).
    total = cand.PRESSURE_KEYS_CEILING + 5
    for i in range(total):
        m._pressure[f"curiosity:-:q{i}"] = float(total - i)      # q0 the largest
        m._pressure_at[f"curiosity:-:q{i}"] = now[0] + i         # q0 the oldest

    now[0] += cand.PRESSURE_KEYS_CEILING + 10
    with caplog.at_level(logging.WARNING):
        m.press("curiosity:-:fresh", now=now[0])
    assert len(m._pressure) <= cand.PRESSURE_KEYS_CEILING

    rows_written = [r for r in store.query("ledger", where={"source": rows.SOURCE},
                                           order="id desc", limit=20)
                    if (r.get("json") or {}).get("event") == rows.PRESSURE_CEILING]
    assert rows_written, "the ceiling fired and wrote no row"
    row = rows_written[0]["json"]
    assert set(row) == rows.PRESSURE_CEILING_KEYS
    assert row["dropped"] >= 1 and row["size"] > cand.PRESSURE_KEYS_CEILING
    assert row["oldest_age_s"] > 0.0
    assert any("pressure ceiling" in r.message for r in caplog.records), \
        "no WARNING line for a reader of brain.log"
    #: THE OLDEST WENT, and it was the LARGEST, which is what makes this discriminating:
    #: a smallest-first rule would have kept q0 and dropped the newest keys instead.
    assert "curiosity:-:q0" not in m._pressure, "the oldest want survived the ceiling"
    newest = f"curiosity:-:q{cand.PRESSURE_KEYS_CEILING + 4}"
    assert newest in m._pressure, "the ceiling dropped the newest instead of the oldest"
    assert m._pressure.get(newest) == pytest.approx(1.0), \
        "the surviving newest key is also the smallest, so value played no part"


# ------------------------------------------------- the restart


def test_the_pressure_SURVIVES_A_RESTART_aged_by_the_rows_own_stamp(store):
    """A 300 s half-life across a restart, aged by the WALL gap like `focus`'s `f`.

    135's three restart faults were all a level aged against something other than the
    row that carried it; this is the same shape, so it is driven the same way: write
    the row, build a second `Moment` whose wall clock is 300 s later, and read half.
    """
    now = [1000.0]
    m, _g = build(store, clock=lambda: now[0], seed=None)
    for _ in range(20):
        now[0] += 60.0
        m.press("agenda:-:loom", now=now[0])
    #: TIME PASSES BETWEEN THE LAST PRESS AND THE WRITE, so the row has to DECAY the
    #: value rather than store the stored one: the audit caught the undecayed mutant as a
    #: hole because every earlier version of this test wrote the row in the same instant
    #: as its last press, where the two are identical.
    now[0] += 240.0
    before = m.pressure_of("agenda:-:loom", now=now[0])
    assert before > 1.0
    m.tick(present=[])
    stored = (store.get("state", rows.MOMENT_STATE) or {}).get("json") or {}
    assert stored.get("pressure", {}).get("agenda:-:loom") == pytest.approx(
        before, rel=1e-3), "the row did not carry the pressure DECAYED to its own ts"

    #: A FRESH PROCESS, 300 s of wall later: one half-life.
    gap = 300.0
    later = moment_mod.Moment(
        store, clock=lambda: 50.0,
        wall=lambda: BASE_WALL + now[0] - 1000.0 + gap)
    assert later.loaded
    assert later.pressure_of("agenda:-:loom", now=50.0) == pytest.approx(
        before * 0.5, rel=0.02)


def test_a_PRE_139_2_ROW_RELOADS_INTACT_and_an_unknown_key_is_refused(store):
    """The loader tolerates a row written before `pressure` existed (ruled 2026-10-03).

    The old test was `set(payload) != MOMENT_KEYS`, so adding one key would have made
    the first boot after the landing DISCARD the live row -- openness, the held queue
    and the episodes with it. A row from a FUTURE build is still refused: taking up
    the parts this build recognises would be guessing at the rest.
    """
    #: BUILT BY CALLING THE WRITER and then removing the one key, so every other
    #: field is the writer's own shape rather than this test's idea of it.
    row = moment_mod.moment_row(
        ts="2026-10-03T12:00:00.000Z", openness=rows.OPENNESS_WITHDRAWN,
        openness_since_s=12.0, focus=[], policy=None,
        withdrawn={"id:Ryan": 600.0}, episodes={"id:Ryan": "e1"},
        cooldowns={}, boredom_s=None,
        held=[{"source": "agenda", "target": None, "value": 5.0, "lowest_rung": 4,
               "shelf_life_s": 900.0, "obligation": False, "why": "w",
               "held_at": 0.0}])
    old = {k: v for k, v in row.items() if k != "pressure"}
    assert set(old) == rows.MOMENT_KEYS - {"pressure"}
    store.set("state", rows.MOMENT_STATE, {"json": old}, writer="test")

    m = moment_mod.Moment(store, clock=lambda: 10.0,
                          wall=lambda: BASE_WALL)
    assert m.loaded, "a pre-139.2 row was discarded"
    assert m.openness == rows.OPENNESS_WITHDRAWN
    assert m._episodes == {"id:Ryan": "e1"}
    assert len(m._held) == 1
    assert m.pressure_of("agenda:-:w", now=10.0) == 0.0, "absent pressure reads 0"

    #: A ROW FROM A LATER BUILD: refused, not partially taken up.
    store.set("state", rows.MOMENT_STATE,
              {"json": row | {"something_new": 1}}, writer="test")
    assert not moment_mod.Moment(store, clock=lambda: 10.0,
                                 wall=lambda: BASE_WALL).loaded


def test_the_row_is_written_when_pressure_crosses_a_WHOLE_UNIT_not_every_tick(store):
    """`_same_moment` compares pressure at whole cost units -- `band(f)`'s rule.

    The raw number would write a `state` row every tick and make it the sampler it
    exists not to be; comparing nothing would leave a want's pressure persisted only
    when something else happened to change.
    """
    now = [1000.0]
    m, _g = build(store, clock=lambda: now[0], seed=None)
    m.tick(present=[])
    writes = m.writes
    #: ~50 s of asking is one unit at 0.02/s, so ten 10 s ticks cross about two.
    for _ in range(10):
        now[0] += TICK_S
        m.press("agenda:-:loom", now=now[0])
        m.tick(present=[])
    crossed = m.writes - writes
    assert 1 <= crossed <= 4, f"{crossed} rows for ~2 unit crossings over 10 ticks"


# ------------------------------------------------- clause 3, as a test


def test_EVERY_DAMPER_the_gate_applies_STARTS_ABOVE_the_steady_state(store, capsys):
    """Results 139 s7d clause 3, as a test rather than a paragraph (7b's lesson),
    and what is TRUE of it since 695.

    `drive = max(0, value + pressure - dampers)` lets pressure OFFSET a damper, so a
    damper under the steady state is one a patient want could erode. Each damper the
    social gate applies is above it AT ITS FULL WEIGHT: conversing for as long as it
    stands, the mute's 10 while muted. Two FADE under it by design: told_silent
    (its own file drives the 952 s crossing) and, since brief 695 ("Make it fade.",
    Ryan, 2026-11-29), the post-unmute damper, which is above the steady state AT
    the unmute and for `HL x log2(10 / 8.656)` = 25.0 s after it, then below. So
    "pressure never outlasts the applied dampers" no longer holds for those two, and
    this test says what does. The four section 7 dampers it does NOT apply are
    listed with what covers them, and `rest` is the one pressure could outlast (22 x
    depth is 6.6 at depth 0.3) with three hard gates behind it.
    """
    ss = cand.PRESSURE_STEADY_STATE
    #: **TOLD_SILENT JOINED THE SET IN 139.3** and it is the largest of the three, so the
    #: table gains a row rather than being re-derived: 26 > 20 > 10, all above the steady
    #: state. Its own file drives the sequence and the 952 s crossing; what matters here is
    #: that the SET is pinned, so a fourth damper cannot arrive without this going red.
    applied = {"post_unmute/muted": moment_mod.POST_UNMUTE_DAMPER,
               "conversing": gate_math.W_CONVERSING,
               "told_silent": gate_math.W_TOLD_SILENT}
    lines = [f"steady state {ss:.3f} (asymptote, never reached)"]
    for name, mag in sorted(applied.items()):
        lines.append(f"  APPLIED  {name:<20} {mag:6.2f}  "
                     f"{'above' if mag > ss else 'BELOW'} the steady state")
    with capsys.disabled():
        print("\n" + "\n".join(lines))
    for name, mag in applied.items():
        assert mag > ss, f"{name} ({mag}) is under the steady state {ss:.3f}"

    #: BRIEF 695: the post-unmute damper crosses under the steady state 25.0 s
    #: after the unmute, and fades on (a want can out-wait it, by design).
    crossing = moment_mod.POST_UNMUTE_HL_S * math.log2(moment_mod.POST_UNMUTE_DAMPER / ss)
    assert crossing == pytest.approx(25.0, abs=0.05)
    assert moment_mod.post_unmute_damper(0.0) > ss
    assert moment_mod.post_unmute_damper(crossing - 0.1) > ss
    assert moment_mod.post_unmute_damper(crossing + 0.1) < ss
    with capsys.disabled():
        print(f"  post_unmute fades under the steady state {crossing:.1f} s after the unmute")

    #: THE SET IS PINNED, so wiring a new damper in without re-deriving s7d's table
    #: goes red here. 139.3 will add told_silent and this set changes with it.
    now = [1000.0]
    m, g = build(store, clock=lambda: now[0], seed=None)
    assert g._dampers(now=1000.0, muted=False, unmuted_at=None,
                      speaking=False) == (0.0, "")
    assert g._dampers(now=1000.0, muted=True, unmuted_at=None,
                      speaking=False) == (moment_mod.POST_UNMUTE_DAMPER, "muted")
    assert g._dampers(now=1000.0, muted=False, unmuted_at=None,
                      speaking=True) == (gate_math.W_CONVERSING, "speaking")
    #: TOLD_SILENT IS ABSENT ON THIS FRESH STORE, which is why the three readings above are
    #: the dampers alone: `test_social_told_silent.py` drives it present.
    assert g._told_silent_damper(1000.0) == 0.0
    assert m is not None


def test_REST_is_the_damper_pressure_could_outlast_and_THREE_hard_gates_cover_it(store):
    """22 x depth is 6.6 at depth 0.3, under the 8.66 steady state.

    The social gate does not apply the rest damper at all -- what stops a rested-out
    want is `_refuse` returning `resting` at ANY depth > 0, D2's gain clamp, and
    `MomentTask._initiate` returning `[]` while the rest factor is spent. Driven, not
    asserted from the constant.
    """
    assert gate_math.W_RESTING * 0.3 < cand.PRESSURE_STEADY_STATE

    from tests.conftest import rest_scalar_at

    now = [1000.0]
    m, g = build(store, clock=lambda: now[0], rest=rest_scalar_at(0.3), seed=None)
    #: A want with pressure well past what the damper would have been.
    key = "agenda:id:Ryan:w"
    for _ in range(30):
        now[0] += 60.0
        m.press(key, now=now[0])
    assert m.pressure_of(key, now=now[0]) > gate_math.W_RESTING * 0.3

    d = g.decide(agenda_candidate(value=12.0, who="id:Ryan", why="w"),
                 episode="e1", present=["id:Ryan"])
    assert d["why"] == "resting" and not d["act"]
    assert d["gain"] == 0.0, "D2's clamp: no gain at depth > 0"


def test_a_want_whose_pressure_the_FLOOR_DROPPED_keeps_its_stamp(store):
    """The sub-floor drop must not take the stamp with it.

    This is the mutant the audit found alive: a `_decayed` that pops a key whose decayed
    value falls under route's floor would also pop its stamp, and the next offering would
    then have no interval to integrate -- gap 0, nothing accrued, for ever. The real code
    drops the VALUE in `press` and keeps the stamp, so a want that comes back resumes.
    """
    now = [1000.0]
    m, _g = build(store, clock=lambda: now[0], seed=None)
    key = "agenda:-:w"
    for _ in range(6):
        now[0] += 30.0
        m.press(key, now=now[0])
    assert m.pressure_of(key, now=now[0]) > cand.PRESSURE_FLOOR

    #: Far enough that the floor drops the value.
    now[0] += 3000.0
    assert m.pressure_of(key, now=now[0]) == 0.0
    assert key in m._pressure_at, "the floor drop took the stamp with it"

    #: AND THE NEXT OFFERING ACCRUES AGAIN, capped at one offering's worth -- the gap is
    #: measured from the stamp, which is now 3030 s old, so the CAP is what it gets.
    now[0] += 30.0
    after = m.press(key, now=now[0])
    assert after == pytest.approx(
        cand.PRESSURE_RATE_PER_S * cand.PRESSURE_GAP_CAP_S)


def test_TWO_PEOPLES_wants_do_not_share_one_pressure(store):
    """The key carries the TARGET (`agenda.Item.ident`'s rule, for its reason).

    Without it, a want about Ryan and the same want about somebody else are one key, so
    asking one person repeatedly would buy the bid for the other -- the fault `ident()`
    was given a target to fix, where one greeting overwrote another.
    """
    now = [1000.0]
    m, g = build(store, clock=lambda: now[0], seed=None)
    mine = agenda_candidate(value=4.0, who="id:Ryan", why="greet")
    theirs = agenda_candidate(value=4.0, who="id:Sam", why="greet")
    assert cand.pressure_key(mine) != cand.pressure_key(theirs)

    #: Offered until it clears -- the point is whose pressure moved, not how long it
    #: took (that is the table's job), so the loop stops at the act rather than
    #: asserting `cost` past the tick where the integration pays off.
    for _ in range(8):
        if g.decide(mine, episode="e1", present=["id:Ryan"])["act"]:
            break
        now[0] += 30.0
    assert m.pressure_of(cand.pressure_key(mine), now=now[0]) > 0.0
    assert m.pressure_of(cand.pressure_key(theirs), now=now[0]) == 0.0, \
        "one person's asking bought another person's bid"
    #: AND THE OTHER PERSON'S FIRST OFFERING IS STILL A FIRST OFFERING.
    d = g.decide(theirs, episode="e2", present=["id:Sam"])
    assert d["why"] == "cost" and d["pressure"] == 0.0
