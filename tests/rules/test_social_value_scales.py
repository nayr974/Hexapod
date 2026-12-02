"""TASK 139.1: every candidate source's value range beside the floor it must clear.

WHY THIS FILE EXISTS. Four phases built the gate, the acts and the words, each
green behind its own knob, and every one of them tested its own piece with values
IT chose. The first wired initiate path (139) put the real producers against the
real cost table for the first time and found that NO candidate at rungs 0-3 could
clear its cost: curiosity passed `effective_salience` (0 to 1) where design
section 7 prices curiosity 0 to 8, and rhythm passed a flat 1.0 against rung 3's
floor of 5.0 with no scale in the design at all. A MOMENT arming would have
measured a path that decides nothing, and read the silence as the gate's judgment.

SO THE TABLE IS A TEST, not a paragraph in a results file: it prints every
source's value range beside the floor it must clear, in the cost table's units,
and FAILS if a source cannot reach its own lowest rung. The next source to arrive
either appears in this table or breaks `test_every_candidate_source_in_the_code_is
_in_this_table`, which is the point -- a value range that nobody compared against
a cost is how four phases passed.

THE ARITHMETIC IS THE GATE'S OWN. `drive_net` and `act_probability` are imported
from `mind.gate` and the floor from `moment.RUNG_COST`, so this file cannot drift
from the decision it describes; re-implementing `(1 + gain) x value` here would be
the two-spellings fault in the instrument built to catch a value fault.

THE VALUES COME FROM THE PRODUCERS, not from this file's idea of them: curiosity's
through `curiosity.add` + `candidates`, rhythm's through `candidate_for`, the
agenda's through `Item.as_row` + `to_candidate`.
"""

from __future__ import annotations

import ast
import datetime as _dt
import inspect
import textwrap
import zoneinfo

import pytest
from brain.social import moment as moment_mod
from brain.store import Store
from mind.common import write_state

from mind import agenda, curiosity, drives, rhythm
from mind import candidates as cand_mod
from mind import gate as gate_math

BASE_WALL = 1_760_000_000.0

#: **A DAYTIME WALL, KEPT THOUGH TASK 201 TOOK AWAY ITS REASON.** Until 201
#: (2026-10-16) `restless_level` returned 0.0 inside quiet hours whatever the
#: anchor said, and `BASE_WALL` is 00:33 in the robot's own zone -- so the one
#: arm here that reaches that function rather than writing a `mind.drives` row
#: (`test_the_mull_falls_back_to_the_ramp_when_the_drives_row_is_absent`) read
#: 0.0 at it, and the need looked unreachable because the fixture was at night.
#: 201 removed that condition from the need and put NO damper in its place, so
#: the hour is no longer an input anywhere in this file. The wall stays at
#: 15:00 -- the hour the brief's own first arm names -- because a daytime
#: fixture is the honest setting for a table about what a source is worth, and
#: not because anything here still depends on it.
DAY_WALL = _dt.datetime(2026, 10, 16, 15, 0, 0,
                        tzinfo=zoneinfo.ZoneInfo(drives.DEFAULT_TZ)).timestamp()

#: The two gains the gate can apply (`moment.Gate._gain`): 0 for an untargeted
#: candidate or a person who is not present, 0.25 for a candidate about somebody in
#: the room. Resting zeroes the gain outright, so these are the whole range.
GAIN_ABSENT = 0.0
GAIN_PRESENT = 0.25

#: `floor = cost(rung) x availability_penalty`, and the penalty is 1 idle, 3 in
#: focus (design section 7). The table clears its floors AT 1: a focused person
#: triples every floor, which is the penalty working and not a scale fault.
PENALTY_IDLE = 1.0

#: **THE SOURCES THAT CANNOT ACT, AND WHY THIS IS NOW EMPTY.** When this table was
#: written (139.1) three agenda origins could never clear rung 4 at any gain -- becoming
#: 6.0, loom 5.0 and reverie 4.0 against a floor of 8.0 -- because the gate was passed
#: `pressure=0.0` as a literal and value alone had to meet cost. **139.2 wired D1's
#: pressure in, so every origin clears by asking** (results 139 s7d's table: 130 s for
#: becoming at gain 0, 200 s for loom, 290 s for reverie), and the pin is the empty set.
#:
#: It is asserted EQUAL rather than deleted, because an empty set is the one-line
#: statement that section 7c's finding is closed, and a FOURTH unreachable source -- a
#: new faculty priced under its own rung with no pressure to lift it -- goes red here.
VALUE_ALONE_UNREACHABLE: set[str] = set()

#: The ones that still cannot act ON VALUE ALONE, which is a different claim and the
#: one s7d's degeneracy clause rests on: if these ever clear without pressure, the
#: pressure table above is measuring the gain instead of the integration.
#:
#: **`agenda:inner_life` ARRIVED HERE 2026-10-17 (task 213 step 2b) WITHOUT ANY
#: BEHAVIOUR CHANGING, and that is the finding rather than the bookkeeping.** Its
#: items were already priced 4.0 -- `VALUE_BY_ORIGIN` had no entry for the origin, so
#: they took `DEFAULT_VALUE`, which is also 4.0 -- and so they have never been able to
#: clear rung 4 on value alone, exactly like `reverie`. This pin could not SEE them
#: because the origin was in no declared set, and this table is built from the
#: declared ones. Declaring it made an existing fact visible; the largest live agenda
#: bucket (6 of 15, gx10-1's census) had been in this set all along with nobody able
#: to read it.
#:
#: So the right reading of this line arriving is NOT "213 broke something" and NOT
#: "213 added a source" -- it is "an undeclared origin is invisible to every
#: instrument built over the declarations", which is the undeclared-origin fault one
#: level up from where 2b found it.
#: **`agenda:expectation` ARRIVES 2026-10-30 (task 311), AND IT ARRIVES AS A
#: FIFTH MEMBER RATHER THAN AS A SURPRISE.** The sixth agenda writer is priced
#: 5.0, level with `loom`, and every agenda origin at or below `ritual`'s 9.0
#: is in this set: rung 4's floor is what none of them clears on a first
#: offering. So expectation needing pressure is the table agreeing with its own
#: ordering, not a scale nobody checked -- and the thing this line pins is that
#: it needs pressure and is still REACHABLE (it is absent from
#: `VALUE_ALONE_UNREACHABLE`, which stays empty, so a deviation the robot keeps
#: being refused does eventually get raised rather than never).
#:
#: It is listed explicitly and not matched by a prefix, for 213's reason one
#: line up: a source that can only be seen because somebody declared it is a
#: source an instrument built over the declarations can read.
#: **`agenda:goal` ARRIVES 2026-10-30 (task 324) AS A SIXTH MEMBER, AND LEVEL
#: WITH `becoming` BY DECLARATION.** The seventh agenda writer is priced 6.0 --
#: equal to `becoming`'s, because 6.1's sense of what the robot is working
#: toward is the same register as 4.4's sense of what it is turning into -- so
#: it lands in this set for the same reason `becoming` is in it: rung 4's floor
#: is what no agenda origin at or below `ritual`'s 9.0 clears on a first
#: offering. It is REACHABLE (absent from `VALUE_ALONE_UNREACHABLE`, which
#: stays empty), so a goal the robot keeps being refused is eventually raised.
#:
#: Listed explicitly and not by prefix, for 213's reason above.
#: **`agenda:relief` ARRIVES 2026-10-31 (brief 354) AS A SEVENTH MEMBER**,
#: priced 4.0 by declaration (equal to `inner_life`'s): a bid the robot made
#: while restless -- what it wants to talk about, or a thing it made -- is its
#: own reflection reaching the agenda, so rung 4's floor is not cleared on a
#: first offering and the bid is raised on pressure, never on arrival. That is
#: decision 83 held by arithmetic: the inner voice does not speak by itself.
#: **`agenda:deliberation` ARRIVES 2026-11-05 (brief 364) AS AN EIGHTH
#: MEMBER**, priced 4.0 by declaration (equal to `relief`'s): what the robot
#: deliberated it wants to say to a person is still ITS want reaching the
#: agenda, so it is raised on pressure, never on arrival -- decision 83 by
#: arithmetic, as `relief` is.
#: **`agenda:topic` ARRIVES 2026-11-05 (brief 369) AS A NINTH MEMBER**, priced
#: 5.0 in the table -- the value of a topic at the raise bar (3.0 + 1.0 per
#: piece of work, two pieces) -- so at the bar it is raised on pressure, never
#: on arrival. Worked past the bar it names its own price up to 7.0, and at
#: 7.0 a TARGETED topic with its person present (gain 0.25, act_p 8.75) would
#: clear rung 4's 8.0 on value alone, as a ritual does; an untargeted one
#: (gain 0, every topic whose row names no person) still needs pressure.
#: **BRIEF 373: `agenda:inner_life`, `agenda:loom` AND `agenda:reverie` LEAVE**:
#: an item of a raw origin is never a candidate, so it bids at no rung.
#: **BRIEF 696: A REMARK COSTS 5.0** (Ryan, 2026-11-29: "Let's go with 5."), so
#: `becoming`, `expectation`, `goal` (6.0, 5.0, 6.0: act_p 7.5 and 6.25 with
#: him present) and `topic` (up to 7.0) now clear rung 4 on value alone and
#: LEAVE this set. `relief` and `deliberation` stay (4.0, act_p 5.0, not over
#: 5.0): decision 83 still holds by arithmetic, the inner voice does not speak
#: by itself. The s7d table measures the integral at its registered 8.0
#: (`test_social_pressure.S7D_FLOOR`), so it is not degenerate for this.
#: **BRIEF 686: `agenda:self` JOINS THEM**, 4.0 by declaration (reverie's):
#: what it may say of a sentence that entered or left its soul is raised
#: through the one decider on pressure, never on arrival.
NEEDS_PRESSURE = {"agenda:deliberation", "agenda:relief", "agenda:self"}



@pytest.fixture()
def store(tmp_path):
    return Store.open(tmp_path / "hexapod.db")


def _act_p(value: float, *, gain: float, pressure: float = 0.0) -> float:
    """The gate's own arithmetic, with no dampers.

    `pressure` defaults to 0, which is a candidate's FIRST offering -- the case the
    columns below are about. The reachability column uses the steady state instead,
    because a want that keeps being refused approaches it (139.2).
    """
    drive = gate_math.drive_net(bid_value=value, pressure=pressure, damper_total=0.0)
    return gate_math.act_probability(drive=drive, gains_total=gain, act_mult=1.0)


def _floor(rung: int) -> float:
    return moment_mod.RUNG_COST[rung] * PENALTY_IDLE


def _rows(store) -> list[tuple[str, int, float, float, str]]:
    """`(source, lowest_rung, lowest value, highest value, note)` from the PRODUCERS."""
    out: list[tuple[str, int, float, float, str]] = []

    #: CURIOSITY: THE RANGE'S ENDS ARE THE PRODUCER'S OWN ANSWERS, not
    #: `PRESSURE_FLOOR_VALUE x VALUE_PER_SALIENCE` arithmetic done here. The first
    #: version of this file computed them from the constant and the audit found the
    #: hole at once: the raw-salience bug (139's finding) left the table GREEN,
    #: because a range restated from the constant cannot see what the producer does
    #: with it. Three rows, just over the floor, armed, and maximal.
    keys = {}
    for question, salience in (("what the third light does", 1.0),
                               ("why the fan runs at night", curiosity.ARM_SALIENCE),
                               ("whether the hall light flickers",
                                curiosity.PRESSURE_FLOOR_VALUE + 0.001)):
        #: THE KEY COMES BACK FROM `add`, so the armed row is identified by the
        #: writer's own key rather than by this file's guess at its slug.
        keys[salience] = curiosity.add(
            store, question, now=BASE_WALL, salience=salience)["key"]
    got = curiosity.candidates(store, BASE_WALL, {"people": []})
    assert len(got) == 3, "curiosity's own writer should give three open rows"
    armed = [c for c in got if c.why == keys[curiosity.ARM_SALIENCE]]
    out.append((
        "curiosity", got[0].lowest_rung, min(c.value for c in got),
        max(c.value for c in got),
        f"armed at {armed[0].value:.2f} (salience {curiosity.ARM_SALIENCE})"
        if armed else "armed row not found by its slug"))

    #: RHYTHM, flat: the value is the same for every deviation kind, because a
    #: `Deviation` carries no magnitude.
    rhythm_c = rhythm.candidate_for("presence_unexpected")
    out.append(("rhythm", rhythm_c.lowest_rung, rhythm_c.value, rhythm_c.value,
                "flat; the 600 s ripening is the confidence gate"))

    #: THE AGENDA, every origin, through the row the store holds.
    for origin in sorted(agenda.VALUE_BY_ORIGIN):
        item = agenda.Item(subject="a thing", origin=origin)
        c = agenda.to_candidate(item.as_row(now=BASE_WALL), now=BASE_WALL)
        #: BRIEF 373: A RAW ORIGIN NEVER CROSSES. Loom, reverie and the inner
        #: life keep their table prices (an item of theirs may still sit in
        #: state, superseded) but no candidate is ever built from one, so they
        #: are not sources this table prices.
        if origin in agenda.RAW_ORIGINS:
            assert c is None, origin
            continue
        assert c is not None
        if origin == agenda.ASKED_ORIGIN:
            #: BRIEF 740 (3): A COLD ASK IS 5.0 x ITS CONSEQUENCE, a range from
            #: the camera alone (0.3) to a told line of his (1.0), by the
            #: ground stamped at first touch (`worth.GROUND_FIELD`).
            from mind import worth

            row = item.as_row(now=BASE_WALL)
            told = agenda.to_candidate({**row, worth.GROUND_FIELD: "told"}, now=BASE_WALL)
            seen = agenda.to_candidate({**row, worth.CAMERA_FIELD: True}, now=BASE_WALL)
            out.append((f"agenda:{origin}", c.lowest_rung, seen.value, told.value,
                        "a cold ask: 5.0 x consequence (740)"))
            continue
        out.append((f"agenda:{origin}", c.lowest_rung, c.value, c.value,
                    "by origin (design section 7: 4-12)"))
    #: An obligation is an item with a `must_by`, which is where the 30 comes from
    #: (`Item.obligation` is the property, never a flag a producer sets).
    obliged = agenda.Item(subject="a promise", origin="intention",
                          must_by=BASE_WALL + 600.0)
    c = agenda.to_candidate(obliged.as_row(now=BASE_WALL), now=BASE_WALL)
    assert c is not None
    out.append(("agenda:obligation", c.lowest_rung, c.value, c.value,
                "bypasses the queue; priced here, never by the producer"))

    #: **THE MULL (202), THROUGH `MomentTask._mull_candidates`** -- the producer,
    #: like every row above, and not `VALUE_PER_RESTLESS` arithmetic done here.
    #: The range's ends are the ramp's: just above the floor the producer itself
    #: applies (a level of 0 returns NO candidate, which is why the low end is
    #: the smallest level that still produces one) and fully starved.
    task = _mull_task(store)
    lows, highs = [], []
    for level in (0.01, 1.0):
        write_state(store, "mind.drives", {"ts": DAY_WALL, "levels": {"restless": level}},
                    writer="test")
        got = task._mull_candidates({"people": []}, 0.0)
        assert len(got) == 1, f"the mull producer gave {len(got)} at restless {level}"
        (lows if level == 0.01 else highs).append(got[0].value)
    crossing = moment_mod.RUNG_COST[moment_mod.rows.RUNG_MULL] / drives.VALUE_PER_RESTLESS
    out.append(("mull", moment_mod.rows.RUNG_MULL, lows[0], highs[0],
                f"x {drives.VALUE_PER_RESTLESS:g}; needs pressure under "
                f"restless {crossing:.4f}"))

    #: BRIEF 458: ATTENTION, through its producer (`mind.attention.candidates`):
    #: the floor's own level and the cap, each on a thing, so a look.
    from mind import attention
    vals = []
    for level in (attention.CANDIDATE_FLOOR, attention.CAP):
        attention.add(store, f"jar{level:g}", level, now=BASE_WALL, thought="a jar")
        got = attention.candidates(store, BASE_WALL, {"people": []})
        attention.spend(store, f"jar{level:g}", now=BASE_WALL)
        assert len(got) == 1, f"attention gave {len(got)} at level {level}"
        vals.append(got[0])
    out.append(("attention", vals[0].lowest_rung, vals[0].value, vals[1].value,
                "a look at a thing; a person's rung is the gate's arithmetic"))
    return out


def _mull_task(store):
    """A `MomentTask` over `store`, clocked at 15:00 in the robot's own zone.

    THE HOUR WAS LOAD-BEARING AND IS NOT ANY MORE (task 201, 2026-10-16).
    `restless_level` used to return zero in quiet hours by design, so a mull
    producer driven at an arbitrary epoch measured the clock rather than the
    scale. 201 removed that condition and put NO damper in its place -- the
    older note here, "201 is the brief that damps that zero rather than zeroing
    it", predicted a damper that planning then WITHDREW, because a subtraction
    on a [0, 1] level is a cliff whose location is the subtraction and not a
    gradient. The wall is kept at 15:00 regardless: it costs nothing and a
    daytime fixture says what it means.
    """
    moment = moment_mod.Moment(store, clock=lambda: 0.0, wall=lambda: DAY_WALL)
    return moment_mod.MomentTask(store, moment)


def test_the_value_table_every_source_against_the_floor_it_must_clear(store, capsys):
    """THE TABLE, and the assertion that each source can act at all.

    A source whose best `act_p` cannot reach its own `lowest_rung`'s floor is a
    faculty that will be refused on `cost` every time, for ever, with nothing in
    the decision row to say the scale is wrong rather than the moment.
    """
    from mind.candidates import PRESSURE_STEADY_STATE
    lines = [f"{'source':<20} {'rung':>4} {'value':>13} {'act_p @0':>9} "
             f"{'act_p @.25':>10} {'floor':>7} {'now?':>5} {'ever?':>6}  note"]
    unreachable: set[str] = set()
    needs_pressure: set[str] = set()
    for source, rung, low, high, note in _rows(store):
        floor = _floor(rung)
        best = _act_p(high, gain=GAIN_PRESENT)
        #: EVER = with the pressure a want that keeps being refused approaches. The
        #: steady state is an asymptote, so the comparison is strict at both ends.
        ever = _act_p(high, gain=GAIN_PRESENT, pressure=PRESSURE_STEADY_STATE) > floor
        if not ever:
            unreachable.add(source)
        if not best > floor:
            needs_pressure.add(source)
        lines.append(
            f"{source:<20} {rung:>4} {low:>6.2f}-{high:<6.2f} "
            f"{_act_p(high, gain=GAIN_ABSENT):>9.2f} {best:>10.2f} {floor:>7.2f} "
            f"{('yes' if best > floor else 'no'):>5} "
            f"{('yes' if ever else 'NEVER'):>6}  {note}")
    with capsys.disabled():
        print("\n" + "\n".join(lines) + "\n")
    #: EQUAL, not a subset: with 139.2's pressure wired this is the EMPTY set, and a
    #: new source priced under its own rung with no pressure to lift it goes red here.
    assert unreachable == VALUE_ALONE_UNREACHABLE, (
        "the set of sources that can never clear their own lowest rung's cost has "
        f"changed: {sorted(unreachable)} against the pinned "
        f"{sorted(VALUE_ALONE_UNREACHABLE)}")
    #: AND THE SIX THAT NEED PRESSURE still do, which is what s7d's degeneracy clause
    #: rests on: if one of them starts clearing on value alone, its measured time in
    #: `test_social_pressure.py` is the gain's and not the integral's.
    assert needs_pressure == NEEDS_PRESSURE, (
        f"{sorted(needs_pressure)} need pressure, against the pinned "
        f"{sorted(NEEDS_PRESSURE)}")
    #: THE TWO 139.1 FIXED clear on their own value, with no pressure at all.
    assert not ({"curiosity", "rhythm"} & needs_pressure)


def test_curiosity_converts_salience_into_the_gates_units(store):
    """x 8, because design section 7 prices curiosity 0-8 and salience is 0-1.

    The pinned numbers are the threshold the scale exists for: a freshly armed
    question clears rung 2 and one decayed below salience 0.3 does not.
    """
    assert curiosity.VALUE_PER_SALIENCE == 8.0
    armed = curiosity.add(store, "what the third light does", now=BASE_WALL) and None
    assert armed is None
    c = curiosity.candidates(store, BASE_WALL, {"people": []})[0]
    assert c.value == pytest.approx(curiosity.ARM_SALIENCE * 8.0)

    #: AT THE ARMED VALUE IT CAN ASK, at gain 0 and at a lone person's 0.25.
    floor = _floor(c.lowest_rung)
    assert _act_p(c.value, gain=GAIN_ABSENT) > floor
    assert _act_p(c.value, gain=GAIN_PRESENT) > floor
    #: AND A STALE QUESTION CANNOT, which is the whole point of the scale.
    assert _act_p(0.3 * 8.0, gain=GAIN_PRESENT) <= floor

    #: THE RAW SALIENCE, the bug 139 found, could not clear rung 2 at any gain.
    assert _act_p(1.0, gain=GAIN_PRESENT) <= floor


def test_rhythms_value_clears_rung_3_and_can_NEVER_buy_speech():
    """6.0, ruled 2026-10-03, and the three facts that number was chosen against."""
    assert rhythm.RHYTHM_VALUE == 6.0
    c = rhythm.candidate_for("presence_unexpected")
    assert c.lowest_rung == 3

    #: CLEARS RUNG 3 (5.0) at gain 0 and at a lone present person's 0.25.
    assert _act_p(c.value, gain=GAIN_ABSENT) == pytest.approx(6.0)
    assert _act_p(c.value, gain=GAIN_PRESENT) == pytest.approx(7.5)
    assert _act_p(c.value, gain=GAIN_ABSENT) > _floor(3)
    #: IT ASKS FOR NO SPEECH: "the room is quieter than usual" is a feeling about
    #: the day, not news. That was ALSO held by price (7.5 under rung 4's 8.0);
    #: since 696 a remark costs 5.0 and 7.5 would clear it, so the rung it asks
    #: for (3, above) is now the only thing between a deviation and speech.
    assert _act_p(c.value, gain=GAIN_PRESENT) > _floor(4)

    #: FLAT ACROSS EVERY KIND, because a `Deviation` carries no magnitude. If the
    #: arming shows rhythm never or always acting, design section 7 names the
    #: per-kind strength to build; until then one value for all of them.
    #: The four kinds `compare` can emit (rhythm.py:488-495).
    kinds = {rhythm.candidate_for(k).value for k in
             ("presence_unexpected", "absence_unexpected", "music_absent",
              "music_unusual")}
    assert kinds == {6.0}


def _sources_in_the_code() -> set[str]:
    """The origin names `MomentTask._drain` actually iterates, BY AST.

    **THE OLD VERSION OF THE TEST BELOW COULD NOT FAIL FOR THE REASON IT NAMED**
    (found 2026-10-16 while adding 202's fourth source): it derived `in_table`
    from `_rows()` -- this file's own table -- and compared it with a literal in
    this file, so it asserted the table against itself and a new producer in
    `moment.py` passed it untouched. A test named "every candidate source IN THE
    CODE" that reads the test is the mutation-harness fault in a pin: it reports
    coverage of a population it never looked at.

    Sites by AST, values by import (181's rule): the loop's iterable is a tuple
    of `(name, producer)` pairs, so the names are read from the parse tree. A
    producer added any other way -- appended after the loop, say -- is NOT seen
    here, so the count is asserted against the loop's own pair count too.
    """
    tree = ast.parse(textwrap.dedent(inspect.getsource(moment_mod.MomentTask._drain)))
    names: set[str] = set()
    pairs = 0
    for node in ast.walk(tree):
        if not isinstance(node, ast.For) or not isinstance(node.iter, ast.Tuple):
            continue
        for elt in node.iter.elts:
            if not isinstance(elt, ast.Tuple) or not elt.elts:
                continue
            first = elt.elts[0]
            if isinstance(first, ast.Constant) and isinstance(first.value, str):
                names.add(first.value)
                pairs += 1
    assert pairs and pairs == len(names), (
        f"_drain's loop yielded {pairs} pairs and {len(names)} distinct names; "
        "the shape this reader assumes has changed")
    return names


def test_every_candidate_source_in_the_code_is_in_this_table(store):
    """A new source is in the table or this fails.

    The four phases' fault was a value nobody compared against a cost; the guard
    against its return is that the set of sources is read FROM `moment.py` and
    compared with the table, so a fifth faculty's first commit either prices
    itself against the floor or goes red.
    """
    in_table = {row[0].split(":")[0] for row in _rows(store)}
    in_code = _sources_in_the_code()
    #: BRIEF 458 added the fifth, `attention`.
    assert in_table == {"curiosity", "rhythm", "agenda", "mull", "attention"}
    assert in_code == in_table, (
        f"`MomentTask._drain` drains {sorted(in_code)} and this table prices "
        f"{sorted(in_table)}")
    #: CONNECTION (design section 7, "connection level 0-10") HAS NO PRODUCER: no
    #: module builds a `Candidate(source="connection", ...)` today, so the level
    #: feeds the dampers and nothing bids on it. Recorded here rather than left to
    #: be discovered at the arming, as the two scales above were.


def test_the_mull_converts_the_need_into_the_gates_units(store):
    """x 16, because the gate prices a mull at 11.0 and the need is 0 to 1.

    The pinned numbers are the threshold the scale exists for, and they are the
    same shape as curiosity's: a fully starved need can think on its own, a
    half-starved one has to have been asking.
    """
    assert drives.VALUE_PER_RESTLESS == 16.0
    floor = _floor(moment_mod.rows.RUNG_MULL)
    assert floor == 11.0, "rung 6's price moved; this scale is read against it"
    task = _mull_task(store)

    def value_at(level: float):
        write_state(store, "mind.drives", {"ts": DAY_WALL, "levels": {"restless": level}},
                    writer="test")
        got = task._mull_candidates({"people": []}, 0.0)
        return got[0].value if got else None

    #: FULLY STARVED: 16.0, and it clears rung 6 with no pressure and no gain.
    #: A mull is UNTARGETED, so `Gate._gain` is 0 for it by construction -- the
    #: 0.25 column exists for the table's shape and no mull can ever earn it.
    assert value_at(1.0) == pytest.approx(16.0)
    assert _act_p(16.0, gain=GAIN_ABSENT) > floor

    #: HALF STARVED: 8.0, which does not -- it must accumulate.
    assert value_at(0.5) == pytest.approx(8.0)
    assert _act_p(8.0, gain=GAIN_ABSENT) <= floor
    #: AND IT GETS THERE BY ASKING, which is RYAN-DECISIONS 83's mechanism.
    assert _act_p(8.0, gain=GAIN_ABSENT,
                  pressure=cand_mod.PRESSURE_STEADY_STATE) > floor

    #: THE CROSSING, stated as a level so a reader can convert it to minutes on
    #: the ramp: 11/16 = 0.6875, which is 167.8 minutes of quiet.
    crossing = floor / drives.VALUE_PER_RESTLESS
    assert crossing == pytest.approx(0.6875)
    minutes = (drives.RESTLESS_AFTER_MIN
               + crossing * (drives.RESTLESS_FULL_MIN - drives.RESTLESS_AFTER_MIN))
    assert minutes == pytest.approx(167.8125)
    assert _act_p(value_at(crossing + 0.01), gain=GAIN_ABSENT) > floor
    assert _act_p(value_at(crossing - 0.01), gain=GAIN_ABSENT) <= floor

    #: THE RAW LEVEL, the 139.1 bug in this source's clothing, could not clear
    #: rung 6 at any gain this candidate can reach.
    assert _act_p(1.0, gain=GAIN_PRESENT) <= floor

    #: A FLAT NEED IS NO CANDIDATE AT ALL, which is not a door: a want with no
    #: value is not a want held back (the same reasoning that excludes
    #: `posterior` from the pressure accrual).
    assert value_at(0.0) is None


def test_A_PENDING_EVENT_RAISES_THE_SAME_WANT_AND_ACCUMULATES(store):
    """**202 step 1's other half: "the pressure each event adds".**

    Before 202 a conversation ending FIRED a pass outright behind five doors.
    Under RYAN-DECISIONS 83 it raises the want instead, and it keeps raising
    it for as long as it stays unthought-about -- the inner life's cursor
    holds an event ARMED until a pass considers it, so the term accumulates
    by construction and not by a counter.

    The numbers are the point: an ending ALONE is held and has to ask, an
    ending plus half a need clears at once, and two pending events clear with
    no need at all.
    """
    from brain.mind_loop import inner_life as il

    floor = _floor(moment_mod.rows.RUNG_MULL)
    task = _mull_task(store)

    def value_with(restless: float, armed: list[str]) -> float:
        write_state(store, "mind.drives", {"ts": DAY_WALL, "levels": {"restless": restless}},
                    writer="test")
        write_state(store, il.STATE, {"armed": {k: True for k in armed}}, writer="test")
        got = task._mull_candidates({"people": []}, 0.0)
        return got[0].value if got else 0.0

    assert drives.VALUE_PER_EVENT == 8.0
    #: AN ENDING ALONE, with the need fully discharged: held, and it accrues.
    assert value_with(0.0, [il.TRIGGER_ENDED]) == pytest.approx(8.0)
    assert _act_p(8.0, gain=GAIN_ABSENT) <= floor
    #: PLUS HALF A NEED: clears at once.
    assert value_with(0.5, [il.TRIGGER_ENDED]) == pytest.approx(16.0)
    assert _act_p(16.0, gain=GAIN_ABSENT) > floor
    #: TWO PENDING EVENTS, no need at all: clears at once.
    assert value_with(0.0, [il.TRIGGER_ENDED, il.TRIGGER_BRIEFING]) == pytest.approx(16.0)
    #: AND NOTHING PENDING with no need is NO WANT, not a want held back.
    assert value_with(0.0, []) == 0.0


def test_A_RETIRED_TRIGGERS_STALE_ARMED_KEY_RAISES_NOTHING(store):
    """`scene_change` was armed by nothing (RYAN-DECISIONS 75) and a cursor
    written before it was disabled still CARRIES the key, as an object id --
    it is not swept, because sweeping it would lose the record of what the
    faculty was doing.

    BRIEF 380 returned the trigger on SEV novelty, and an SEV arming is a
    mapping with its ledger id; the old integer is still refused, by the
    chooser and by the value term, through ONE reader (`inner_life.live_armed`),
    or a stale key from the retired arming raises this want for ever.
    """
    from brain.mind_loop import inner_life as il

    assert il.TRIGGER_SCENE in il.TRIGGERS
    task = _mull_task(store)
    write_state(store, "mind.drives", {"ts": DAY_WALL, "levels": {"restless": 0.0}},
                writer="test")
    write_state(store, il.STATE, {"armed": {il.TRIGGER_SCENE: 12345}}, writer="test")
    assert task._mull_candidates({"people": []}, 0.0) == []
    #: AND A LIVE TRIGGER IN THE SAME CURSOR STILL COUNTS, so the filter is
    #: selective rather than a reader that found nothing.
    write_state(store, il.STATE,
                {"armed": {il.TRIGGER_SCENE: 12345, il.TRIGGER_ENDED: True}},
                writer="test")
    got = task._mull_candidates({"people": []}, 0.0)
    assert [c.value for c in got] == [pytest.approx(drives.VALUE_PER_EVENT)]


def test_the_mull_falls_back_to_the_ramp_when_the_drives_row_is_absent(store):
    """The drives tick has not run; the need is still read, from the anchor.

    **AND THE ANCHOR IS `state.mind.mood`'s `last_engaged_at`.** The first cut
    read `mind.engagement`, which is the invented key CLAUDE.md records by name;
    `read_state` fails open, so that fallback would have returned `None` for
    ever and nothing would have failed. This arm drives it: with NO drives row
    and a mood anchor three and a half hours old the producer gives a candidate,
    and with the anchor one hour old it gives none.
    """
    task = _mull_task(store)
    assert task._mull_candidates({"people": []}, 0.0) == [], \
        "with no rows at all there is no need to read"
    write_state(store, "mind.mood", {"last_engaged_at": DAY_WALL - 60 * 60},
                writer="test")
    assert task._mull_candidates({"people": []}, 0.0) == [], \
        "one hour of quiet is below the ramp's 75-minute start"
    write_state(store, "mind.mood", {"last_engaged_at": DAY_WALL - 210 * 60},
                writer="test")
    got = task._mull_candidates({"people": []}, 0.0)
    assert [c.value for c in got] == [pytest.approx(16.0)]
    assert got[0].lowest_rung == moment_mod.rows.RUNG_MULL
    assert got[0].target is None
    #: THE `why` IS NOT A WORD OF HIS. It names the need, like rhythm's kind and
    #: unlike curiosity's, whose `why` is a slug of his question.
    assert got[0].why == "the stimulation need"


def test_the_gate_passes_A_REAL_PRESSURE_now(store):
    """139.1 pinned the `pressure=0.0` literal here so that wiring it would go red.

    It did, on 139.2's first run, which is what the pin was for. What replaces it is the
    live assertion: a cost refusal RAISES this want's pressure, so the table above is
    read with the integration in mind rather than at a frozen zero.
    """
    #: **BY AST, NOT BY SUBSTRING, and the substring version failed on its own prose.**
    #: 141's `_welcome_for` docstring lists the earlier unwired terms by name -- "the social
    #: stack, `pressure=0.0`, the availability penalty and told_silent" -- and a grep for
    #: `pressure=0.0` matched that CITATION and read the gate as reverted. The same
    #: citation-versus-dependency distinction `tools/union_check.py` exists for, inside a
    #: test I wrote; the fix is the same one, so this asks the parser for a keyword argument
    #: whose value is the literal 0.0 rather than asking the text for a phrase.
    import ast
    import inspect
    import textwrap

    from mind.candidates import pressure_key

    tree = ast.parse(textwrap.dedent(inspect.getsource(moment_mod.Gate)))
    literal_zero = [
        kw for node in ast.walk(tree) if isinstance(node, ast.Call)
        for kw in node.keywords
        if kw.arg == "pressure" and isinstance(kw.value, ast.Constant)
        and kw.value.value == 0.0
    ]
    assert not literal_zero, "the gate passes pressure=0.0 as a literal again"
    passes_the_quantity = [
        kw for node in ast.walk(tree) if isinstance(node, ast.Call)
        for kw in node.keywords
        if kw.arg == "pressure" and isinstance(kw.value, ast.Name)
    ]
    assert passes_the_quantity, "the gate no longer passes a pressure variable at all"

    now = [1000.0]
    moment = moment_mod.Moment(store, clock=lambda: now[0],
                               wall=lambda: 1_760_000_000.0 + now[0])
    gate = moment_mod.Gate(store, moment, clock=lambda: now[0],
                           wall=lambda: 1_760_000_000.0 + now[0], rng=None)
    c = cand_mod.Candidate(source="agenda", target=None, value=4.0, lowest_rung=4,
                           why="w")
    key = pressure_key(c)
    assert gate.decide(c, episode="e1", present=[])["why"] == "cost"
    now[0] += 60.0
    assert gate.decide(c, episode="e1", present=[])["why"] == "cost"
    assert moment.pressure_of(key, now=now[0]) > 0.0, \
        "a cost refusal banked nothing, so the gate is not integrating"


def test_367_a_spent_curiosity_and_a_run_of_empty_bids_against_rung_2(store):
    """BRIEF 367 EXTENDS THIS TABLE rather than routing around it: the two new
    terms are priced in the gate's own units, beside the floor they move.

    * (3a) a curiosity acted on is worth `x BRAIN_SOCIAL_CURIOSITY_HABITUATION`
      (0.5) through `candidates` itself, and an armed one so spent cannot clear
      rung 2 at a lone person's gain -- it can ask again only as it recovers;
    * (3b) the empty-bid term is 1.0 per want-less act just delivered, so the
      armed question clears rung 2 after one (3 + 1 < 5) and not after three
      in quick succession (3 + 3 > 5): a first glance is as cheap as before.
    """
    from brain.social import empty_bid

    key = curiosity.add(store, "what the third light does", now=BASE_WALL)["key"]
    fresh = curiosity.candidates(store, BASE_WALL, {"people": []})[0]
    floor = _floor(fresh.lowest_rung)
    assert _act_p(fresh.value, gain=GAIN_PRESENT) > floor

    assert curiosity.habituate(store, key, now=BASE_WALL) == curiosity.DEFAULT_HABITUATION
    spent = curiosity.candidates(store, BASE_WALL, {"people": []})[0]
    assert spent.value == pytest.approx(fresh.value * curiosity.DEFAULT_HABITUATION)
    assert _act_p(spent.value, gain=GAIN_PRESENT) <= floor

    assert empty_bid.DEFAULT_COST == 1.0 and empty_bid.DEFAULT_HALF_LIFE_S == 1200.0
    assert _act_p(fresh.value, gain=GAIN_PRESENT) > floor + 1 * empty_bid.DEFAULT_COST
    assert _act_p(fresh.value, gain=GAIN_PRESENT) <= floor + 3 * empty_bid.DEFAULT_COST
