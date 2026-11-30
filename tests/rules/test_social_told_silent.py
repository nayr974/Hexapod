"""TASK 139.3: "not now" reaches the initiate path, globally, from route's one stamp.

**THE FINDING THIS CLOSES** (results 139 s7d): `Gate._dampers` applied two of design section
7's six, and told_silent was not one of them. `TOLD_SILENT_RE` and the 26-unit damper lived
in the mind loop, and the gate the robot would initiate through had never read them -- so a
person who said "not now" damped nothing on the initiate path, and pressure did not need to
outlast told_silent because told_silent was not there. Worse than a damper pressure could
erode, and true of the path as built until this task.

**GLOBAL, AND THAT IS THE DESIGN RATHER THAN A SIMPLIFICATION.** `capture_told_silent` writes
a single `told_silent_at` with no person in it, and section 7 prices "told_silent 26 decaying
at 600 s" with no person either. The brief's person scope was withdrawn because the data
cannot carry it: a heard row's speaker is a DIARIZER TAG (`speaker_N`), `turns.speaker` keeps
the raw tag by contract (`binder.py:14-40`), and `speaker_bindings` is per-turn evidence
rather than a standing map, so scoping would need a three-hop join this project has already
measured as a trap (0 of 521 exact, 24 by suffix). Per-person is the named conditional.

**FIXTURES COME THROUGH THE WHOLE WRITER CHAIN**: real `turns` rows, `residents.mine_utterances`,
`heard_window`, `route_effects.capture_told_silent`, route's own state. So the text really
matches `TOLD_SILENT_RE`, the stamp really lands where the gate reads it, and nothing here is
a dict shaped like a row.
"""

from __future__ import annotations

import math

import pytest
from brain.mind_loop import residents as residents_mod
from brain.mind_loop import route_effects
from brain.social import moment as moment_mod
from brain.store import Store
from mind.candidates import Candidate

from mind import candidates as cand
from mind import gate as gate_math
from mind import route as route_engine


@pytest.fixture()
def store(tmp_path):
    return Store.open(tmp_path / "hexapod.db")


def base_wall(store) -> float:
    """**THE FIXTURE'S WALL BASE COMES FROM THE STORE'S OWN CLOCK, not a literal.**

    A `turns` row's `ts` is written by SQLite, so `heard_window`'s freshness test compares
    the caller's `now` against the STORE's clock domain. My first version used a literal
    `1_760_000_000.0` (a year in the past) and `capture_told_silent` passed anyway, because
    `now - ts` came out NEGATIVE and a negative age is inside any window -- it worked by the
    sign of a mistake, and a base a year in the FUTURE would have failed. The same crossing
    as 0019's `strftime('%s','now')` and 138's cap: a fixture is built in the clock domain
    its subject reads.
    """
    #: **`source='social'` AND NOT `'web'`, FROM 202.** This row exists to read
    #: the store's clock and to prime the mining cursor, and it is not Ryan
    #: speaking -- but `'web'` IS one of `row_keys.HIS_TURN_SOURCES`, so from
    #: the moment `W_HIS_TURN` existed (RYAN-DECISIONS 85) every gate in this
    #: file started life with a 22.0 damper from a probe, and four arms about
    #: told_silent went red for a reason that had nothing to do with
    #: told_silent. `'social'` is the robot's own lane (migration 0020), which
    #: is what a fixture's probe actually is, and the cursor primes at
    #: `MAX(id)` whatever the source says.
    row_id = store.append("turns", {"session_id": "clock-probe", "role": "user",
                                    "text": "probe", "source": "social"}, writer="test")
    rows = store.query("turns", where={"id": row_id}, limit=1)
    assert rows, "the probe row could not be read back"
    from brain.social.moment import _epoch
    stamp = _epoch(rows[0].get("ts"))
    assert stamp > 0.0, f"unreadable store stamp: {rows[0].get('ts')!r}"
    #: The cursor is primed here too: `mine_utterances` starts at `MAX(id)` on first
    #: sight, so a row appended before the first call is never mined (`RU:94-142`), and a
    #: test that skipped this would seed an utterance nothing could hear.
    residents_mod.mine_utterances(store, stamp)
    return stamp


def build(store, *, now, base: float):
    """A `Moment` and a `Gate` whose wall clock tracks the monotonic one."""
    def wall() -> float:
        return base + now[0] - 1000.0

    m = moment_mod.Moment(store, clock=lambda: now[0], wall=wall)
    g = moment_mod.Gate(store, m, clock=lambda: now[0], wall=wall, rng=None)
    return m, g


def say(store, text: str, *, wall: float) -> bool:
    """Ryan says something, through every writer between his mouth and route's state.

    `turns` row -> `mine_utterances` -> `heard_window` -> `capture_told_silent` -> route's
    state. The return is `capture_told_silent`'s own, so a test that seeds text the regex
    does not match fails HERE rather than later on a damper that never appeared.
    """
    #: BRIEF 695b: on the LIVE session, which is where his words are and the
    #: only session the gate's dampers count his turn in.
    from mind.interests import live_session

    store.append("turns", {"session_id": live_session(), "role": "user", "text": text,
                           "source": "voice"}, writer="test")
    residents_mod.mine_utterances(store, wall)
    return route_effects.capture_told_silent(store, wall)


def intention(who: str | None = "id:Ryan") -> Candidate:
    """An agenda intention: 12.0 at rung 4, which clears a floor of 8.0 unaided."""
    return Candidate(source="agenda", target=who, value=12.0, lowest_rung=4, why="promise")


# ------------------------------------------------- the sequence


def test_a_person_who_said_NOT_NOW_damps_EVERY_initiate_and_the_robot_recovers(store):
    """**The defect, reproduced as a sequence.** Reverse-apply 139.3's damper and the
    middle assertion goes green on the pre-139.3 gate: it bids anyway.

    The control comes FIRST: the same candidate, the same gate, no stamp -- and it acts. So
    the refusal below is told_silent's and not a fixture that cannot bid at all.
    """
    now = [1000.0]
    base = base_wall(store)
    _m, g = build(store, now=now, base=base)
    #: CONTROL: nobody has said anything.
    assert g.decide(intention(), episode="e0", present=["id:Ryan"])["act"] is True

    #: HE SAYS IT, through the real chain.
    assert say(store, "not now", wall=base + now[0] - 1000.0) is True

    #: AND THE SAME CANDIDATE IS REFUSED. 12.0 against a damper of 26.0 leaves no drive at
    #: all, so the refusal is **`no_drive`** -- the right reading: there was no wanting left
    #: to be priced, the robot was told to be quiet. (It was spelled `posterior` until 141
    #: commit 1, which is the rename's whole point: a damper is not a person's welcome, and
    #: epsilon no longer overrides this arm, so an exploration cannot speak through a
    #: "not now".)
    now[0] += 10.0
    decision = g.decide(intention(), episode="e1", present=["id:Ryan"])
    assert decision["act"] is False
    assert decision["why"] == "no_drive"
#: **AND HIS TURN'S RECENCY IS IN IT TOO, FROM 202 / RYAN-DECISIONS 85.** It
#: is not a fixture artefact and it cannot be factored out: told_silent is
#: CAPTURED FROM A TURN OF HIS, so the two dampers always co-occur in the real
#: world -- the moment he says "not now" is by construction a moment his turn
#: is 0 s old. At +10 s that is 22.0 x (1 - 10/120) = 20.167, and the arms
#: below carry it rather than hiding it, because a reader of this file is
#: reading what the gate really subtracts.
    his = moment_mod.W_HIS_TURN * (1.0 - 10.0 / moment_mod.HIS_TURN_FADE_S)
    assert decision["dampers"] == pytest.approx(
        gate_math.W_TOLD_SILENT * 0.5 ** (10.0 / gate_math.TOLD_SILENT_HL_S) + his,
        rel=1e-3)
    #: THE BLAME IS STILL TOLD_SILENT, which is the assertion that matters:
    #: 25.70 against his turn's 20.17, so a census is sent to the rule that
    #: dominates the arithmetic and not to the one that merely arrived with it.
    assert decision["damper_why"] == "told_silent"

    #: NOTHING IS BANKED WHILE HE IS BEING OBEYED. Pressure accrues on `cost` alone, so a
    #: want cannot spend a told_silent window building drive it would spend the moment the
    #: damper decayed -- which would make "not now" into "in ten minutes, louder".
    key = cand.pressure_key(intention())
    for _ in range(8):
        now[0] += 30.0
        g.decide(intention(), episode="e1", present=["id:Ryan"])
    assert _m_pressure(_m, key, now[0]) == 0.0

    #: AND IT RECOVERS BY DECAY, not by a reset: at 2,400 s the damper is 26 x 2**-4 = 1.63,
    #: so a 12.0 intention bids again. The robot stops being quiet because time passed.
    now[0] += 2400.0
    later = g.decide(intention(), episode="e2", present=["id:Ryan"])
    assert later["act"] is True
    assert 0.0 < later["dampers"] < 2.0


def _m_pressure(moment, key: str, now: float) -> float:
    return moment.pressure_of(key, now=now)


def test_the_STAMP_IS_AGED_AGAINST_THE_WALL_CLOCK_and_a_monotonic_read_would_be_silent(store):
    """**The clock-domain crossing, driven.** The stamp is epoch seconds
    (`loop.py:292`'s `clock or time.time` reaching `capture_told_silent`); the gate's
    `_clock` is monotonic.

    The fixture is the discriminating one: a stamp **600 s old in WALL time** while the
    monotonic clock reads 1,600. Aged against the wall it is one half-life, so the damper is
    13.0. Aged against the monotonic clock the age would be `1600 - 1.76e9`, hugely negative,
    clamped to 0, and the damper would read the FULL 26 -- and on a long-running process the
    same mistake runs the other way, underflowing the scale so the damper **silently does not
    exist**. 13.0 is a number neither mistake can produce.
    """
    now = [1000.0]
    base = base_wall(store)
    _m, g = build(store, now=now, base=base)
    assert say(store, "be quiet", wall=base + now[0] - 1000.0) is True
    now[0] += 600.0

    damper, why = g._dampers(now=now[0], muted=False, unmuted_at=None, speaking=False)
    assert why == "told_silent"
    assert damper == pytest.approx(gate_math.W_TOLD_SILENT * 0.5, rel=1e-6), (
        "the damper is not one half-life old: the stamp is being aged against the wrong "
        "clock, which reads either 26.0 (negative age, clamped) or ~0 (decades, underflowed)"
    )


def test_TOLD_SILENT_TAKES_THE_BLAME_even_beside_another_damper(store):
    """`damper_why` exists so a census can read WHY the robot stayed quiet.

    The discriminating fixture is told_silent BESIDE another damper: with the microphone
    muted as well, a `why or "told_silent"` would blame `muted` (10) while told_silent (26)
    dominated the arithmetic, and a reader would be sent to the wrong rule. The audit found
    exactly that mutant alive against the sequence test, where no other damper is present.
    """
    now = [1000.0]
    base = base_wall(store)
    _m, g = build(store, now=now, base=base)
    assert say(store, "not now", wall=base + now[0] - 1000.0) is True
    now[0] += 10.0

    total, why = g._dampers(now=now[0], muted=True, unmuted_at=None, speaking=True)
    #: ALL THREE ARE IN THE TOTAL -- the dampers add, they do not choose.
    assert total == pytest.approx(
        moment_mod.POST_UNMUTE_DAMPER + gate_math.W_CONVERSING
        + gate_math.W_TOLD_SILENT * 0.5 ** (10.0 / gate_math.TOLD_SILENT_HL_S)
        #: FOUR NOW, NOT THREE (202): his turn is 10 s old because `say` wrote
        #: it, and that is the real world -- told_silent is captured from a
        #: turn of his.
        + moment_mod.W_HIS_TURN * (1.0 - 10.0 / moment_mod.HIS_TURN_FADE_S),
        rel=1e-3)
    #: AND THE BLAME IS THE LARGEST, which is told_silent.
    assert why == "told_silent"


def test_A_RAISING_READ_IS_NO_DAMPER_rather_than_a_full_one(store, monkeypatch):
    """"A reading never costs a decision" has to mean the SAFE direction, driven THROUGH
    the handler -- and finding the route to it turned up something about the handler itself.

    **A BROKEN STORE CANNOT REACH IT.** `mind.common.read_state` swallows its own read
    error and returns None ("Failing open is the rule the whole mind is written to"), so
    `route.load` then returns a `cold_start` and the gate's `try` never raises. My first
    version of this test replaced `store.get` with a raiser and passed in BOTH directions,
    which is why the audit found the full-damper mutant alive: the test was not exercising
    the handler at all, it was exercising a path that cannot fail.

    So the raise is injected at `route.load`, the one call in the block that could ever grow
    one, and the handler is asserted to choose 0.0. The declaration that goes with it: today
    nothing under that `try` raises, so the handler is defence against a future `load` rather
    than a live path -- and the mutant for it is pointed HERE, not at the missing-stamp test.
    """
    now = [1000.0]
    base = base_wall(store)
    _m, g = build(store, now=now, base=base)
    assert say(store, "not now", wall=base + now[0] - 1000.0) is True
    #: The damper is really there before the raise, so the 0.0 below is the handler's.
    now[0] += 10.0
    assert g._told_silent_damper(now[0]) > 0.0

    def boom(_store, _now):
        raise RuntimeError("route state unavailable")

    monkeypatch.setattr(route_engine, "load", boom)
    now[0] += 1.0                                  # a new tick, so the memo is not served
    assert g._told_silent_damper(now[0]) == 0.0
    #: **THE TOTAL IS HIS TURN'S AND NOTHING ELSE** (202). It was `(0.0, "")`
    #: until 85's damper existed; `say` wrote a real turn of his 11 s ago, so
    #: the honest assertion is that told_silent contributes ZERO and the
    #: remainder is exactly the other term -- which is a stronger arm than the
    #: old one, because a total of 0.0 could also mean the gate had stopped
    #: summing.
    #: **THE EXPECTATION COMES FROM THE READING THE GATE MAKES, not from the
    #: literal 11.0 this fixture advanced its monotonic clock by.** The first
    #: version computed `W_HIS_TURN * (1 - 11.0/120)` and asserted it at
    #: `rel=1e-6` -- +-2e-5 on a value of 19.98 -- and `since_his_turn_s`
    #: measures against the WALL, from a `turns.ts` the STORE wrote at its own
    #: instant. The millisecond between that write and this fixture's clock
    #: base makes the true elapsed 11.001 s, so the arm read 19.983516 against
    #: an expected 19.983333 and went red. It passed locally and failed in
    #: gates205, which is the signature of a tolerance finer than the clock
    #: the quantity is derived from.
    #:
    #: Asking the gate's own reader for `since` makes this an assertion about
    #: the FORMULA -- a linear fade of `W_HIS_TURN` over `HIS_TURN_FADE_S` --
    #: which is what the arm is for. The jitter is then on both sides and
    #: cancels, and the tolerance can stay tight without being a flake.
    #: **AND THE JITTER IS NEGATIVE, WHICH IS THE MECHANISM AND NOT A SIGN TO
    #: GUESS AT.** My first bound was `11.0 <= since < 11.1` and gates205b read
    #: 10.999: `base_wall` writes the CLOCK PROBE first and `say()` writes HIS
    #: turn a few milliseconds later, and `since_his_turn_s` reads the latter.
    #: So the elapsed is 11.0 MINUS the gap between those two writes, never
    #: plus. Two reds on one arm, the first from a tolerance finer than the
    #: clock and the second from assuming the clock could only run one way;
    #: both were me reasoning about a stamp instead of reading which row it
    #: comes from.
    from brain.mind_loop.inner_life import since_his_turn_s
    since = since_his_turn_s(store, now=base + now[0] - 1000.0)
    assert since is not None, "his turn is not readable, so there is no damper"
    #: Direction-agnostic and loose enough for the write gap, tight enough that
    #: a clock-domain crossing (which moves this by an hour or a decade, not a
    #: millisecond) still fails it.
    assert abs(since - 11.0) < 0.1, since
    his = moment_mod.W_HIS_TURN * (1.0 - since / moment_mod.HIS_TURN_FADE_S)
    total, why = g._dampers(now=now[0], muted=False, unmuted_at=None, speaking=False)
    assert total == pytest.approx(his, rel=1e-6) and why == "his_turn"


def test_the_READ_IS_MEMOISED_PER_TICK_not_per_candidate(store):
    """207 candidates in one tick is 207 state reads unless the read is memoised.

    Driven by counting the store's own reads through a wrapper, because "it is cached" is a
    claim about behaviour and a comment asserting it is not a check.
    """
    now = [1000.0]
    base = base_wall(store)
    _m, g = build(store, now=now, base=base)
    assert say(store, "shut up", wall=base + now[0] - 1000.0) is True

    reads = {"n": 0}
    real_get = store.get

    def counting_get(table, key, *args, **kwargs):
        if table == "state" and key == route_engine.STATE:
            reads["n"] += 1
        return real_get(table, key, *args, **kwargs)

    store.get = counting_get                      # type: ignore[method-assign]
    try:
        for i in range(20):
            g.decide(intention(f"id:P{i}"), episode="e1", present=[f"id:P{i}"])
        assert reads["n"] == 1, f"{reads['n']} state reads for 20 candidates in one tick"
        #: A NEW TICK READS AGAIN, so the memo cannot serve a stale answer.
        now[0] += 5.0
        g.decide(intention("id:Q"), episode="e1", present=["id:Q"])
        assert reads["n"] == 2
    finally:
        store.get = real_get                      # type: ignore[method-assign]


def test_a_MISSING_or_UNREADABLE_stamp_is_no_damper_rather_than_a_crash(store):
    """Route's state may not exist at all on a fresh store, and a reading never costs a
    decision: the damper is 0.0 and the candidate is judged on its own merits."""
    now = [1000.0]
    base = base_wall(store)
    _m, g = build(store, now=now, base=base)
    assert g._dampers(now=now[0], muted=False, unmuted_at=None, speaking=False) == (0.0, "")
    assert g.decide(intention(), episode="e1", present=["id:Ryan"])["act"] is True


def test_the_FLOOR_drops_the_damper_rather_than_leaving_a_crumb(store):
    """Route's own 0.1 floor: "quiet because he said so" and "quiet for no reason" are
    different states, so a damper under the floor is GONE rather than small."""
    now = [1000.0]
    base = base_wall(store)
    _m, g = build(store, now=now, base=base)
    assert say(store, "not now", wall=base + now[0] - 1000.0) is True
    #: 26 x 2**-n < 0.1 at n = 8.02 half-lives, so 5,000 s is well past it.
    now[0] += 5000.0
    damper, why = g._dampers(now=now[0], muted=False, unmuted_at=None, speaking=False)
    assert damper == 0.0 and why == ""


# ------------------------------------------------- clause 3, measured


def test_CLAUSE_3_IS_THE_952_SECOND_CROSSING_not_a_slogan(store):
    """s7d's clause 3, re-derived for the damper that now exists.

    "Pressure alone never outlasts told_silent" is false as a flat claim, because the damper
    DECAYS by design: 26 falls under pressure's 8.66 steady state after
    `600 x log2(26 / 8.656) = 952 s`. So the clause is the crossing, asserted here: inside
    that window no accumulated pressure can buy an act, and after it the damper has decayed
    rather than been defeated.
    """
    crossing = gate_math.TOLD_SILENT_HL_S * math.log2(
        gate_math.W_TOLD_SILENT / cand.PRESSURE_STEADY_STATE)
    assert crossing == pytest.approx(952.0, abs=1.0)

    #: AT THE CROSSING the damper equals the steady state, so the strongest a want can ever
    #: become exactly cancels it -- which is the definition of the crossing and the reason
    #: the test asserts the equality rather than a verdict about it.
    at_crossing = gate_math.W_TOLD_SILENT * 0.5 ** (crossing / gate_math.TOLD_SILENT_HL_S)
    assert at_crossing == pytest.approx(cand.PRESSURE_STEADY_STATE, rel=1e-6)

    #: INSIDE THE WINDOW, a want at the steady state still cannot act at rung 4.
    inside = gate_math.W_TOLD_SILENT * 0.5 ** (300.0 / gate_math.TOLD_SILENT_HL_S)
    drive = gate_math.drive_net(bid_value=4.0, pressure=cand.PRESSURE_STEADY_STATE,
                                damper_total=inside)
    assert gate_math.act_probability(drive=drive, gains_total=0.25,
                                     act_mult=1.0) <= moment_mod.RUNG_COST[4]
