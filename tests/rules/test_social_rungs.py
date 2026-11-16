"""TASK 139.4: which rungs anybody ASKS for, and that the gate never chooses another.

**THE TRAP THIS PINS.** `lowest_rung` is a floor in its name, in design 3.4's wording and in
`candidates.py`'s own docstring, and `moment.py`'s gate assigns `rung = int(
candidate.lowest_rung)` with nothing anywhere raising it -- so the rung PERFORMED is exactly
the rung ASKED FOR, at every drive. Three readers (the planning session, gx10-1 and this box)
all reasoned on 2026-10-03 as though the gate might perform higher when drive allowed, and
each was wrong in the same direction: there was no misleading line to find, only a word used
consistently by three descriptions and implemented by one assignment 1,200 lines away.

So this file asserts the two facts that catch the next reader's version of that mistake:

1. **the set of rungs any producer requests is exactly {2, 3, 4}** -- curiosity 2, rhythm 3,
   the agenda 4 (`RUNG_RAISE` and `RUNG_OBLIGATION` are both 4, so even an obligation asks
   for 4 and its value of 30 buys certainty there rather than a higher rung). Rung 5 is
   BUILT, priced, performable and requested by nothing, which is why "rung 5 never happens"
   is a fact about producers and not about affordability;
2. **`rung` is assigned exactly once in the decision path**, so an escalation path appearing
   -- `rung = min(rung + 1, 5)`, or a gate that picks by drive -- goes red here rather than
   changing behaviour silently.

**AFFORDABILITY IS COMMENTARY AND NOT ASSERTED** (ruled): the minimum own-value for pressure
to ever clear rung 5 is `14/(1+gain) - 8.656`, so 5.344 at gain 0 and 2.544 at a lone present
person's 0.25. Both are correct arithmetic about a comparison the gate never makes, because
the rung is never raised; they are printed, not pinned, so a cost change does not red a test
about requests.
"""

from __future__ import annotations

import ast
import inspect
import textwrap
from pathlib import Path

import pytest
from brain.social import moment as moment_mod
from brain.social import rows
from brain.social.moment import band
from brain.store import Store

from mind import agenda, curiosity, rhythm
from mind import candidates as cand

BASE_WALL = 1_760_000_000.0

#: Every producer of a `Candidate` in the tree, and the rung each asks for. Derived by
#: CALLING them below; this is the expectation, typed out.
REQUESTED = {"curiosity": 2, "rhythm": 3, "agenda": 4, "agenda-obligation": 4}


@pytest.fixture()
def store(tmp_path):
    return Store.open(tmp_path / "hexapod.db")


def test_the_rungs_PRODUCERS_REQUEST_are_exactly_2_3_and_4(store):
    """Driven through each producer, never read off a constant."""
    curiosity.add(store, "what the third light does", now=BASE_WALL)
    got = {
        "curiosity": curiosity.candidates(store, BASE_WALL, {"people": []})[0].lowest_rung,
        "rhythm": rhythm.candidate_for("presence_unexpected").lowest_rung,
        "agenda": agenda.to_candidate(
            agenda.Item(subject="a thing", origin="topic").as_row(now=BASE_WALL),
            now=BASE_WALL).lowest_rung,
        "agenda-obligation": agenda.to_candidate(
            agenda.Item(subject="a promise", origin="intention",
                        must_by=BASE_WALL + 600.0).as_row(now=BASE_WALL),
            now=BASE_WALL).lowest_rung,
    }
    assert got == REQUESTED
    assert set(got.values()) == {2, 3, 4}

    #: AND RUNG 5 IS BUILT BUT UNREQUESTED -- the two halves of the statement, together, so
    #: neither can drift: `BUILT_RUNGS` contains it and no producer names it.
    assert 5 in rows.BUILT_RUNGS
    assert 5 not in set(got.values())
    #: `RUNG_RAISE` and `RUNG_OBLIGATION` are the same rung, which is why 30 buys certainty
    #: at rung 4 rather than a louder act.
    assert agenda.RUNG_RAISE == agenda.RUNG_OBLIGATION == 4


def test_NO_OTHER_PRODUCER_asks_for_a_rung_without_this_test_knowing(store):
    """A new faculty's first commit either appears here or goes red.

    The three calls above cannot see a fourth producer, so this scans `mind/` for every
    `lowest_rung=` keyword in a `Candidate(...)` construction and asserts the literal set.
    `from_row` is excluded by shape: it rebuilds a candidate from a stored row and carries
    whatever that row held, so it is a reader rather than a producer.
    """
    root = Path(cand.__file__).resolve().parents[1]
    found: dict[str, set[object]] = {}
    for path in sorted(root.rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf8", errors="replace"))
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            func = node.func
            name = func.attr if isinstance(func, ast.Attribute) else getattr(func, "id", "")
            if name != "Candidate":
                continue
            for kw in node.keywords:
                if kw.arg != "lowest_rung":
                    continue
                if isinstance(kw.value, ast.Constant):
                    found.setdefault(path.name, set()).add(kw.value.value)
                else:
                    #: A non-literal (the agenda's conditional) is recorded as such: the
                    #: call above is what pins its value.
                    found.setdefault(path.name, set()).add("expression")
    assert found == {
        "curiosity.py": {2},
        "rhythm.py": {3},
        "agenda.py": {"expression"},      # RUNG_OBLIGATION if obligation else RUNG_RAISE
        "candidates.py": {"expression"},   # from_row, a reader of stored rows
        #: BRIEF 458: a look at a thing, a person's rung by the gate's arithmetic
        "attention.py": {"expression"},
    }, found


def test_the_GATE_ASSIGNS_rung_EXACTLY_ONCE_so_there_is_no_escalation():
    """The structural half. An escalation path is the thing this catches.

    Driven over the AST of the decision path rather than by a grep, so `rung = min(rung + 1,
    5)` or a second assignment in a branch is found wherever it sits in the method.
    """
    #: `textwrap.dedent`, not `inspect.cleandoc`: cleandoc dedents from the SECOND line, so
    #: a method's source comes back with its `def` at column 0 and its body still indented,
    #: and `ast.parse` raises IndentationError. The first version of this test did exactly
    #: that and the failure read like a finding about the gate.
    #: BRIEF 505: the decision is made in `Gate.price` (`decide` is `price`
    #: and then the commit, which reads the rung off the decision it is given).
    src = textwrap.dedent(inspect.getsource(moment_mod.Gate.price))
    tree = ast.parse(src)
    assigns = [n for n in ast.walk(tree)
               if isinstance(n, ast.Assign)
               for t in n.targets if isinstance(t, ast.Name) and t.id == "rung"]
    assert len(assigns) == 1, f"{len(assigns)} assignments to `rung` in Gate.price"
    #: AND IT IS THE CANDIDATE'S OWN FIELD, not a computation over it.
    (one,) = assigns
    call = one.value
    assert isinstance(call, ast.Call), ast.dump(one.value)
    assert getattr(call.func, "id", "") == "int"
    inner = call.args[0]
    assert isinstance(inner, ast.Call) and getattr(inner.func, "id", "") == "getattr"
    assert [a.value for a in inner.args if isinstance(a, ast.Constant)] == ["lowest_rung", 0]

    #: NO AUGMENTED ASSIGNMENT either (`rung += 1`), which an `ast.Assign` scan misses.
    augs = [n for n in ast.walk(tree)
            if isinstance(n, ast.AugAssign) and isinstance(n.target, ast.Name)
            and n.target.id == "rung"]
    assert not augs


def test_the_AFFORDABILITY_of_rung_5_is_PRINTED_and_not_asserted(capsys):
    """Commentary, by ruling: correct arithmetic about a comparison nobody makes.

    If a producer ever asks for rung 5, these are the numbers that decide whether pressure
    can carry it -- and the only assertion here is the one that cannot rot: that the
    threshold is above what pressure alone provides at gain 0.
    """
    ss = cand.PRESSURE_STEADY_STATE
    lines = [f"rung 5 costs {moment_mod.RUNG_COST[5]}, pressure's ceiling is {ss:.3f}"]
    for gain in (0.0, 0.25):
        need = moment_mod.RUNG_COST[5] / (1.0 + gain) - ss
        lines.append(f"  at gain {gain:>4}: a rung-5 candidate needs own-value >= {need:.3f} "
                     f"for pressure to ever clear it")
    with capsys.disabled():
        print("\n" + "\n".join(lines))
    #: The one durable fact: pressure alone (own-value 0) can never buy rung 5.
    assert ss < moment_mod.RUNG_COST[5]


def test_RUNG_MAX_BUILT_IS_GONE_and_mind_keeps_no_copy_of_the_built_set():
    """Deleted 2026-10-03: it read 3 against `BUILT_RUNGS`' max of 5, its comment described
    a refusal 138 E3 removed, its only use was a no-op `min()`, and it was exported.

    The rule it broke is the one the two `row_keys` modules exist to warn about: if `mind`
    needs the built set it is HANDED it, never keeps a copy. So this asserts both that the
    name is gone and that nothing in `mind/` has restated the set under another name.
    """
    assert not hasattr(cand, "RUNG_MAX_BUILT")
    assert "RUNG_MAX_BUILT" not in cand.__all__

    root = Path(cand.__file__).resolve().parents[1]
    built = set(rows.BUILT_RUNGS)
    for path in sorted(root.rglob("*.py")):
        text = path.read_text(encoding="utf8", errors="replace")
        tree = ast.parse(text)
        #: THE NAME IS GONE AS CODE, not as prose. `candidates.py`'s comment and
        #: `curiosity.py`'s both NAME the deleted constant on purpose, so a string search
        #: would red on the very documentation the deletion needed -- the citation-versus-
        #: dependency distinction, in a test rather than in a push gate.
        for node in ast.walk(tree):
            if isinstance(node, ast.Assign):
                for t in node.targets:
                    assert not (isinstance(t, ast.Name) and t.id == "RUNG_MAX_BUILT"), path
            if isinstance(node, ast.ImportFrom):
                assert "RUNG_MAX_BUILT" not in [a.name for a in node.names], path
            if isinstance(node, ast.Name) and node.id == "RUNG_MAX_BUILT":
                raise AssertionError(f"{path}:{node.lineno} still reads RUNG_MAX_BUILT")
        for node in tree.body:
            if not isinstance(node, ast.Assign):
                continue
            for target in node.targets:
                if not isinstance(target, ast.Name) or not target.id.isupper():
                    continue
                value = node.value
                if isinstance(value, (ast.Tuple, ast.List, ast.Set)):
                    members = {e.value for e in value.elts if isinstance(e, ast.Constant)}
                    assert members != built, (
                        f"{path.name}:{node.lineno} restates the built rung set as "
                        f"{target.id}; the mind is handed it, it does not keep a copy")


# ------------------------------------------------- 139.5: the focus term

def test_UNDER_FOCUS_a_full_curiosity_affords_RUNG_2_and_NOT_RUNG_3(store):
    """**RYAN-DECISIONS 38, "looser" (ruled 2026-10-03), driven through the gate.**

    A full-strength curiosity is 8.0 after 139.1, and at a lone present person's gain of
    0.25 that is `act_p` 10.0. The floor is `cost(rung) x availability_penalty`, and at
    design section 7's focused penalty of 3: rung 2's floor is 9.0 (afforded, 10.0 > 9.0)
    and rung 3's is 15.0 (refused, 10.0 <= 15.0). So his ruling falls out of the design's
    own figure, which is why 139.5 adds no tuning constant and changes no cost.

    The admissible band for the penalty is `2.0 <= p < 3.333` — asserted here, so a future
    change to the penalty that breaks his ruling reds this test rather than the behaviour.
    """
    gain, value = 0.25, 8.0
    act_p = (value) * (1.0 + gain)
    assert act_p == pytest.approx(10.0)

    floor_2 = moment_mod.RUNG_COST[2] * rows.AVAILABILITY_FOCUSED
    floor_3 = moment_mod.RUNG_COST[3] * rows.AVAILABILITY_FOCUSED
    assert act_p > floor_2, "a focused person's full curiosity cannot afford rung 2"
    assert act_p <= floor_3, "a focused person's full curiosity affords rung 3"

    #: THE BAND, so his ruling survives a penalty change rather than silently inverting.
    low = moment_mod.RUNG_COST[2] * 0.0 + act_p / moment_mod.RUNG_COST[3]
    high = act_p / moment_mod.RUNG_COST[2]
    assert low <= rows.AVAILABILITY_FOCUSED < high, (low, high)
    assert (low, high) == (pytest.approx(2.0), pytest.approx(10.0 / 3.0))


def test_the_PENALTY_IS_THE_PERSONS_FOCUS_and_an_untargeted_want_is_never_focused(store):
    """139.5's wiring, through `MomentTask._penalty_for` rather than the arithmetic.

    `Gate.decide` has taken `availability_penalty` since 136 and **nothing ever passed
    one**, so every floor was `cost x 1.0` and the focused state cost a want nothing. This
    drives the three cases that matter: a targeted want at a person in the HIGH band pays 3,
    the same want at an unfocused person pays 1, and an untargeted want pays 1 because there
    is nobody to interrupt.
    """
    now = [1000.0]

    def wall() -> float:
        return BASE_WALL + now[0] - 1000.0

    moment = moment_mod.Moment(store, clock=lambda: now[0], wall=wall)
    task = moment_mod.MomentTask(store, moment, clock=lambda: now[0])

    targeted = cand.Candidate(source="curiosity", target="id:Ryan", value=8.0,
                              lowest_rung=2, why="q")
    untargeted = cand.Candidate(source="rhythm", target=None, value=6.0,
                                lowest_rung=3, why="presence_unexpected")

    #: NOBODY IS FOCUSED YET: everything is idle.
    assert task._penalty_for(targeted) == rows.AVAILABILITY_IDLE
    assert task._penalty_for(untargeted) == rows.AVAILABILITY_IDLE

    #: RAISE HIS FOCUS THROUGH THE MOMENT'S OWN WRITER, so the band is the moment's.
    #: `note(who, reason)` is the moment's own raiser -- design 3.1's three reasons, and
    #: `raise_to` refuses anything else, which is what makes "a glance raises F" a mutant
    #: the vocabulary rejects rather than a number to get wrong.
    moment.note("id:Ryan", rows.FOCUS_RAISED_ADDRESSED)
    assert band(moment.focus_of("id:Ryan")) == rows.FOCUS_BAND_HIGH
    assert task._penalty_for(targeted) == rows.AVAILABILITY_FOCUSED
    #: AND THE UNTARGETED WANT IS STILL IDLE: there is no person to be busy.
    assert task._penalty_for(untargeted) == rows.AVAILABILITY_IDLE

    #: SOMEBODY ELSE'S FOCUS IS NOT HIS.
    other = cand.Candidate(source="curiosity", target="id:Sam", value=8.0,
                           lowest_rung=2, why="q")
    assert task._penalty_for(other) == rows.AVAILABILITY_IDLE


def test_a_TRAILING_person_is_NOT_in_focus(store):
    """The band, not the number — and the fixture is the discriminating one.

    The audit found `band(f) == FOCUS_BAND_HIGH` -> `f > 0.0` alive, because every fixture
    above has a person at either f = 0 (nobody noted) or f = 1 (just addressed), and those
    two readings agree at both ends. A TRAILING person is where they part: design 3.1's
    middle band is `0.25 <= f < 0.6`, which is somebody the conversation is leaving, and a
    want aimed at them pays the IDLE penalty because there is no live exchange to intrude on.
    """
    now = [1000.0]

    def wall() -> float:
        return BASE_WALL + now[0] - 1000.0

    moment = moment_mod.Moment(store, clock=lambda: now[0], wall=wall)
    task = moment_mod.MomentTask(store, moment, clock=lambda: now[0])
    targeted = cand.Candidate(source="curiosity", target="id:Ryan", value=8.0,
                              lowest_rung=2, why="q")

    moment.note("id:Ryan", rows.FOCUS_RAISED_ADDRESSED)
    assert task._penalty_for(targeted) == rows.AVAILABILITY_FOCUSED

    #: LET IT DECAY INTO THE TRAILING BAND, through the moment's own half-life rather than
    #: by writing a number: one half-life takes 1.0 to 0.5 (still high), two to 0.25.
    now[0] += 2 * rows.FOCUS_HALF_LIFE_S
    f = moment.focus_of("id:Ryan")
    assert rows.FOCUS_TRAILING_F <= f < rows.FOCUS_FOLLOW_F, f
    assert band(f) == rows.FOCUS_BAND_TRAILING
    assert task._penalty_for(targeted) == rows.AVAILABILITY_IDLE, (
        "a trailing person read as focused: the test is on the BAND, not on f > 0")


def test_the_PENALTY_REACHES_THE_DECISION_through_the_task(store):
    """The wiring end to end, which `_penalty_for`'s own tests cannot see.

    The audit found `availability_penalty=self._penalty_for(candidate)` ->
    `availability_penalty=1.0` alive at the CALL SITE, because every other test here drives
    `_penalty_for` directly. So this one drives a real decision and reads the floor off it:
    with the person focused, rung 2's floor must be 9.0 rather than 3.0.
    """
    now = [1000.0]

    def wall() -> float:
        return BASE_WALL + now[0] - 1000.0

    moment = moment_mod.Moment(store, clock=lambda: now[0], wall=wall)
    gate = moment_mod.Gate(store, moment, clock=lambda: now[0], wall=wall, rng=None)
    task = moment_mod.MomentTask(store, moment, clock=lambda: now[0], gate=gate)
    targeted = cand.Candidate(source="curiosity", target="id:Ryan", value=8.0,
                              lowest_rung=2, why="q")

    moment.note("id:Ryan", rows.FOCUS_RAISED_ADDRESSED)
    decision = task._decide(targeted, episode="e1", present=["id:Ryan"],
                            opening=None, speaking=False)
    assert decision is not None
    assert decision["penalty"] == pytest.approx(rows.AVAILABILITY_FOCUSED), (
        "the penalty never reached the gate: the call site is passing a default")
    assert decision["floor"] == pytest.approx(
        moment_mod.RUNG_COST[2] * rows.AVAILABILITY_FOCUSED)
    #: AND HIS RULING HOLDS THROUGH THE REAL PATH: afforded at rung 2.
    assert decision["act"] is True and decision["act_p"] == pytest.approx(10.0)
