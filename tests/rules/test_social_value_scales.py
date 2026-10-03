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

import pytest
from brain.social import moment as moment_mod
from brain.store import Store

from mind import agenda, curiosity, rhythm
from mind import gate as gate_math

BASE_WALL = 1_760_000_000.0

#: The two gains the gate can apply (`moment.Gate._gain`): 0 for an untargeted
#: candidate or a person who is not present, 0.25 for a candidate about somebody in
#: the room. Resting zeroes the gain outright, so these are the whole range.
GAIN_ABSENT = 0.0
GAIN_PRESENT = 0.25

#: `floor = cost(rung) x availability_penalty`, and the penalty is 1 idle, 3 in
#: focus (design section 7). The table clears its floors AT 1: a focused person
#: triples every floor, which is the penalty working and not a scale fault.
PENALTY_IDLE = 1.0

#: **THE SOURCES THAT CANNOT ACT TODAY, AND WHY THE TABLE PINS THEM INSTEAD OF
#: FAILING.** Found by this table on 2026-10-03, after it had done its job on
#: curiosity and rhythm: three agenda origins ask for `RUNG_RAISE` 4 (speech, cost
#: 8.0) with values design section 7 prices BELOW it -- becoming 6.0 (act_p 7.50 at
#: a lone present person's gain), loom 5.0 (6.25) and reverie 4.0 (5.00) -- so an
#: item from any of the three is refused on `cost` every time, exactly as curiosity
#: was. The gate passes `pressure=0.0` (moment.py:1234), so nothing accumulates to
#: lift them: value alone decides, and 4 to 6 cost units can never buy an 8.
#:
#: It is PINNED rather than fixed because the fix is somebody else's call and there
#: are three different ones (raise the three origins' values; give a cheap item a
#: lower `lowest_rung`, which means a non-speech way to raise an agenda item and
#: there is none; or wire D1's pressure into the gate, which the design has and the
#: code does not). 139.1's ruling was explicit that COSTS ARE UNTOUCHED and said
#: nothing about these values, so the table records the state and refuses to let it
#: change in silence: the set is asserted EQUAL, so a FOURTH unreachable source
#: goes red here, and so does a fix, which is how the pin gets removed.
VALUE_ALONE_UNREACHABLE = {"agenda:becoming", "agenda:loom", "agenda:reverie"}


@pytest.fixture()
def store(tmp_path):
    return Store.open(tmp_path / "hexapod.db")


def _act_p(value: float, *, gain: float) -> float:
    """The gate's own arithmetic, with no pressure and no dampers.

    Pressure only ever ADDS, and a damper only ever subtracts, so a source that
    cannot clear its floor here cannot clear it on a quiet candidate's first
    offering -- which is the case the arming measures.
    """
    drive = gate_math.drive_net(bid_value=value, pressure=0.0, damper_total=0.0)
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
        assert c is not None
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
    return out


def test_the_value_table_every_source_against_the_floor_it_must_clear(store, capsys):
    """THE TABLE, and the assertion that each source can act at all.

    A source whose best `act_p` cannot reach its own `lowest_rung`'s floor is a
    faculty that will be refused on `cost` every time, for ever, with nothing in
    the decision row to say the scale is wrong rather than the moment.
    """
    lines = [f"{'source':<20} {'rung':>4} {'value':>13} {'act_p @0':>9} "
             f"{'act_p @.25':>10} {'floor':>7} {'acts?':>6}  note"]
    unreachable: set[str] = set()
    for source, rung, low, high, note in _rows(store):
        floor = _floor(rung)
        best = _act_p(high, gain=GAIN_PRESENT)
        acts = best > floor
        if not acts:
            unreachable.add(source)
        lines.append(
            f"{source:<20} {rung:>4} {low:>6.2f}-{high:<6.2f} "
            f"{_act_p(high, gain=GAIN_ABSENT):>9.2f} {best:>10.2f} {floor:>7.2f} "
            f"{('yes' if acts else 'NEVER'):>6}  {note}")
    with capsys.disabled():
        print("\n" + "\n".join(lines) + "\n")
    #: EQUAL, not a subset: a new source that cannot act goes red here, and so does
    #: a fix to one that is pinned, which is what makes the pin temporary.
    assert unreachable == VALUE_ALONE_UNREACHABLE, (
        "the set of sources that can never clear their own lowest rung's cost has "
        f"changed: {sorted(unreachable)} against the pinned "
        f"{sorted(VALUE_ALONE_UNREACHABLE)}")
    #: THE TWO THIS TASK FIXED ARE NOT IN IT, which is the assertion 139.1 exists for.
    assert not ({"curiosity", "rhythm"} & unreachable)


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
    #: AND STAYS UNDER RUNG 4 (8.0) at that gain, so a rhythm deviation alone can
    #: never buy SPEECH: "the room is quieter than usual" is a feeling about the
    #: day, not news. The candidate asks for rung 3 and this is what would happen
    #: if a later opening offered it 4.
    assert _act_p(c.value, gain=GAIN_PRESENT) <= _floor(4)

    #: FLAT ACROSS EVERY KIND, because a `Deviation` carries no magnitude. If the
    #: arming shows rhythm never or always acting, design section 7 names the
    #: per-kind strength to build; until then one value for all of them.
    #: The four kinds `compare` can emit (rhythm.py:488-495).
    kinds = {rhythm.candidate_for(k).value for k in
             ("presence_unexpected", "absence_unexpected", "music_absent",
              "music_unusual")}
    assert kinds == {6.0}


def test_every_candidate_source_in_the_code_is_in_this_table(store):
    """A new source is in the table or this fails.

    The four phases' fault was a value nobody compared against a cost; the guard
    against its return is that the set of sources is PINNED here, so a fifth
    faculty's first commit either prices itself against the floor or goes red.
    """
    in_table = {row[0].split(":")[0] for row in _rows(store)}
    assert in_table == {"curiosity", "rhythm", "agenda"}
    #: CONNECTION (design section 7, "connection level 0-10") HAS NO PRODUCER: no
    #: module builds a `Candidate(source="connection", ...)` today, so the level
    #: feeds the dampers and nothing bids on it. Recorded here rather than left to
    #: be discovered at the arming, as the two scales above were.


def test_the_gate_passes_NO_pressure_so_value_alone_has_to_clear_the_floor():
    """Why the table's arithmetic uses `pressure=0.0`, and a finding beside it.

    D1 built the candidates' pressure (route's 300 s half-life, the 0.05 floor, the
    20.0 cap) and `drive_net` takes it, and the ONE production caller passes the
    literal 0.0 (`moment.py:1234`): no accumulated pressure reaches any decision, so
    a candidate's value alone meets its cost on every tick, for ever. That is why
    the three pinned agenda origins are unreachable rather than slow -- with
    pressure wired, a quiet faculty would eventually clear its floor, which is what
    the mechanism is for.

    This test pins the literal so the day it becomes a real quantity, the table
    above is re-derived with it rather than silently measuring the wrong thing.
    """
    import inspect

    src = inspect.getsource(moment_mod.Gate)
    assert "pressure=0.0" in src, (
        "the gate now passes a real pressure: this file's `_act_p` and the pinned "
        "unreachable set are both computed at pressure 0 and must be re-derived")


def test_the_pressure_FLOOR_is_tested_on_the_SALIENCE_and_not_on_the_converted_value(store):
    """The conversion must not move the pressure ledger's own floor by eight.

    `PRESSURE_FLOOR_VALUE` is 0.05 **in salience units** -- "a candidate and a
    pressure entry disappear together" -- so testing it on `salience x 8` would admit
    rows eight times quieter than the ledger keeps, and a question the pressure
    ledger has forgotten would go on bidding. The fixture is the discriminating one:
    a salience of 0.02 is under the floor (dropped) and 0.16 after conversion is over
    it (kept), so the two readings give opposite answers rather than agreeing.
    """
    curiosity.add(store, "something barely wondered", now=BASE_WALL, salience=0.02)
    assert curiosity.candidates(store, BASE_WALL, {"people": []}) == []
    #: AND ONE JUST OVER THE FLOOR IS KEPT, so the test above is not passing because
    #: nothing is ever a candidate.
    curiosity.add(store, "something wondered a little", now=BASE_WALL, salience=0.2)
    kept = curiosity.candidates(store, BASE_WALL, {"people": []})
    assert [round(c.value, 4) for c in kept] == [pytest.approx(1.6)]
