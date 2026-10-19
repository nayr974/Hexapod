"""TASK 135 PART A: C1's openness and focus, C2's answering (rungs 0 and 1).

**THE FOCUS TESTS ARE SEQUENCES, NOT PREDICATES.** Design 3.1's numbers are
claims about what happens over time -- "a conversation that stops leaves follow
in about 15 s and reaches the room policy by about 40 s" -- so they are driven
as a clock advancing over a held state, not asserted on one call. A test per
predicate cannot see a fault in their composition (CLAUDE.md, task 46).

Fixtures are built by calling the writers: the scene's own row builders for the
scene the moment reads, `social.opening` rows through B1's `opening_row`, and the
rest factor driven through a real scalar-shaped object rather than a patched
return.
"""

from __future__ import annotations

import pytest
from brain.body.gaze_policy import Away, Explore, Follow
from brain.social import bid as bid_mod
from brain.social import moment as moment_mod
from brain.social import rows
from brain.social import scene as scene_mod
from brain.store import Store

BASE_WALL = 1_760_000_000.0


def iso(wall: float) -> str:
    import datetime as dt
    return (dt.datetime.fromtimestamp(wall, dt.UTC)
            .isoformat(timespec="milliseconds").replace("+00:00", "Z"))


#: TASK 171: the double is GONE and this is the REAL `RestScalar`, sunk to a
#: depth (`tests/conftest.py`, `rest_scalar_at`). Eleven files carried a
#: `class _Rest` with a bare `depth`; `RestScalar.asleep` arrived in 171, no
#: double had it, and three tests named for refusing an act while resting
#: went green over a `Moment` that read `asleep` as False.
def _Rest(depth: float = 0.0):  # noqa: N802 - the double's name, kept so the
    #: call sites do not all move in the same commit as the behaviour change.
    from tests.conftest import rest_scalar_at

    return rest_scalar_at(depth)


class _Relay:
    """`GazeRelay`'s seam: `set_policy(policy, now=)` -> bool (gaze_relay.py:636)."""

    def __init__(self) -> None:
        self.policies: list = []

    def set_policy(self, policy, *, now=None) -> bool:
        if self.policies and self.policies[-1] == policy:
            return False
        self.policies.append(policy)
        return True


class _Hub:
    """`Hub.broadcast_robot` -> (queued, dropped), the pair C2's `delivered` reads."""

    def __init__(self, clients: int = 1) -> None:
        self.clients = clients
        self.frames: list = []

    def broadcast_robot(self, session_id, frame):
        self.frames.append(frame)
        return (self.clients, 0)

    def robot_clients(self, session_id):
        return ["c"] * self.clients


@pytest.fixture()
def store(tmp_path):
    return Store.open(tmp_path / "hexapod.db")


def make(store, *, clock, rest=None, relay=None, wall=None):
    """`wall` MOVES WITH `clock` by default, as the two do on the box.

    The reload reads the row's own wall stamp to age every quantity on it, so a
    fixture that froze `wall` while advancing `clock` would ask the restarted
    process for a measurement it cannot make -- and would read a 600 s withdrawal
    as untouched after an hour. 131 B1.1's fixture learned the same thing.
    """
    return moment_mod.Moment(store, relay=relay, rest=rest, clock=clock,
                             wall=wall or (lambda: BASE_WALL + clock() - 1000.0))


# ------------------------------------------------------- the focus sequence


def test_a_conversation_leaves_FOLLOW_at_about_300s_and_EXPLORE_by_about_814s(store):
    """Design 3.1's own two numbers, as a sequence over one held state.

    **RE-DERIVED 2026-10-05 FROM RYAN'S OWN ASK (RYAN-DECISIONS 43, task 142 Part 1).** The
    half-life was 20 s and these two numbers were 15 s and 40 s; he asked for the head to
    keep following for about five minutes after a turn, so `FOCUS_HALF_LIFE_S` is now
    DERIVED as `300 / log2(1 / FOCUS_FOLLOW_F)` = 407.07 s, and the two timings that fall
    out are 300 s (the follow edge, by construction) and 814 s (the explore edge).

    This test still asserts the DESIGN and not the constant: if the half-life changes again,
    what fails is a statement about what the head does, not an arithmetic identity.
    """
    now = [1000.0]
    relay = _Relay()
    m = make(store, clock=lambda: now[0], relay=relay)
    m.note("id:Ryan", rows.FOCUS_RAISED_ADDRESSED)
    m.tick(present=["id:Ryan"])
    assert m.openness == rows.OPENNESS_ENGAGED
    assert isinstance(relay.policies[-1], Follow)

    now[0] += 290.0                                  # 290 s: still a conversation
    m.tick(present=["id:Ryan"])
    assert moment_mod.band(m.focus_of("id:Ryan")) == rows.FOCUS_BAND_HIGH
    assert m.openness == rows.OPENNESS_ENGAGED

    now[0] += 20.0                                   # 310 s: follow is gone
    m.tick(present=["id:Ryan"])
    assert moment_mod.band(m.focus_of("id:Ryan")) == rows.FOCUS_BAND_TRAILING
    assert m.openness == rows.OPENNESS_AVAILABLE

    now[0] += 510.0                                  # 820 s: the room policy
    m.tick(present=["id:Ryan"])
    assert moment_mod.band(m.focus_of("id:Ryan")) == rows.FOCUS_BAND_SILENT
    assert isinstance(relay.policies[-1], Explore)

    #: **AND THE HALF-LIFE IS THE DERIVATION, not a literal**: the crossing Ryan asked for
    #: is the number in the file, and a change to the band edge re-derives the decay rather
    #: than silently moving the behaviour.
    import math
    assert rows.FOCUS_HALF_LIFE_S == pytest.approx(
        rows.FOCUS_FOLLOW_CROSS_S / math.log2(1.0 / rows.FOCUS_FOLLOW_F))
    assert rows.FOCUS_FOLLOW_CROSS_S == 300.0
    assert rows.FOCUS_HALF_LIFE_S == pytest.approx(407.07, abs=0.01)


def test_a_LOOK_RAISES_F_NOW_by_RYANS_WORD_and_the_vocabulary_is_still_CLOSED(store):
    """**DESIGN 3.1 SAID A LOOK DOES NOT RAISE `F`, AND RYAN OVERRULED IT.**

    3.1: "A look from him in silence is answered with a `glance`, which does not raise
    `F`; only an exchange does", and this test pinned it. RYAN-DECISIONS 43 (2026-10-05,
    unprompted, verbatim): "there should be 'attention pressure' that a conversation
    spikes, but other things also influence, such as noticing attention from a person
    (looking at the robot), hearing sound from a person, or it's own thoughts about a
    present person." His ruling is three days newer than the sentence, and CLAUDE.md's
    rule for two design statements that disagree is to check RYAN-DECISIONS before
    calling either open. **The glance half of 3.1 still stands** and is asserted below:
    a look is still ANSWERED with a glance.

    THE VOCABULARY IS STILL THE PIN AND IS STILL CLOSED. `glance` is still not a
    reason -- the design's distinction between the ACT that answers a look and the
    INPUT that is the look survives the change -- and the reason set is asserted EQUAL,
    so a sixth name and a deleted fifth both go red.

    AND ONE LOOK IS NOT AN EXCHANGE, which is what keeps his "also influence" from
    becoming "as much as". One look leaves the band SILENT; three reach follow; a turn
    reaches it alone.
    """
    now = [1000.0]
    m = make(store, clock=lambda: now[0])
    assert m.focus_of("id:Ryan") == 0.0

    #: The act that answers a look is still not an input, and an invented name is
    #: still refused.
    for not_a_reason in ("glance", "attentive", "stare"):
        with pytest.raises(ValueError):
            moment_mod.raise_to(0.0, not_a_reason)
    assert set(rows.FOCUS_RAISED_REASONS) == {
        "addressed", "reply", "answered_bid", "look", "own_thought"}

    #: **A LOOK HAS NO AMOUNT OF ITS OWN SINCE TASK 227** (RYAN-DECISIONS 93): it is
    #: `look_credit(held_s)` on the scene's hold, and `raise_to` REFUSES a look with no
    #: amount rather than defaulting one -- a caller that forgot to measure the hold
    #: would otherwise be indistinguishable from a glance that earned nothing.
    with pytest.raises(ValueError):
        moment_mod.raise_to(0.0, rows.FOCUS_RAISED_LOOK)

    #: ONE GLANCE: nothing at all, so the robot does not even begin to trail toward a
    #: passer-by who looked up. Before 227 this was `FOCUS_LOOK` 0.2, below the
    #: trailing edge; it is zero now, which is the same property held more tightly.
    glance = moment_mod.look_credit(1.0)
    assert glance == 0.0
    f = moment_mod.raise_to(0.0, rows.FOCUS_RAISED_LOOK, amount=glance)
    assert f == 0.0
    assert moment_mod.band(f) == rows.FOCUS_BAND_SILENT

    #: ONE HELD LOOK: the follow band, which is his "prolonged looking for 5-10
    #: seconds might strongly increase it's rate". `FOCUS_LOOK_REACHES` carried
    #: "three looks reach follow" and three HELD looks still do, a fortiori.
    full = moment_mod.look_credit(rows.FOCUS_LOOK_FULL_S)
    assert full == pytest.approx(rows.FOCUS_LOOK_FULL)
    f = moment_mod.raise_to(0.0, rows.FOCUS_RAISED_LOOK, amount=full)
    assert moment_mod.band(f) == rows.FOCUS_BAND_HIGH, f
    for _ in range(2):
        f = moment_mod.raise_to(f, rows.FOCUS_RAISED_LOOK, amount=full)
    assert moment_mod.band(f) == rows.FOCUS_BAND_HIGH and f <= 1.0

    #: AND THE RAMP IS MONOTONE AND CONVEX between the two, which is what
    #: "accelerate" means: every longer hold is worth at least as much, and the second
    #: half of the window is worth more than the first.
    ladder = [moment_mod.look_credit(h) for h in (0.0, 1.0, 2.0, 3.0, 4.0, 5.0, 60.0)]
    assert ladder == sorted(ladder), ladder
    assert ladder[:3] == [0.0, 0.0, 0.0], ladder
    assert ladder[-1] == ladder[-2] == pytest.approx(rows.FOCUS_LOOK_FULL)
    assert (ladder[5] - ladder[4]) > (ladder[3] - ladder[2]), ladder

    #: A THOUGHT IS THE SMALLEST INPUT and never reaches even the trailing band alone.
    t = moment_mod.raise_to(0.0, rows.FOCUS_RAISED_OWN_THOUGHT)
    assert t == pytest.approx(rows.FOCUS_OWN_THOUGHT)
    assert t < rows.FOCUS_TRAILING_F
    assert rows.FOCUS_OWN_THOUGHT < rows.FOCUS_LOOK_FULL

    #: AND A TURN STILL DOMINATES ALL OF THEM: it SETS, where they ADD.
    assert moment_mod.raise_to(0.0, rows.FOCUS_RAISED_ADDRESSED) == 1.0
    assert moment_mod.raise_to(
        0.9, rows.FOCUS_RAISED_LOOK, amount=full) == 1.0, "clamped at 1.0"


def test_an_answered_bid_ADDS_where_being_addressed_SETS(store):
    """The asymmetry is the design's: being spoken to is not a quantity that
    accumulates, while answered bids are nudges several of which should reach
    engagement."""
    assert moment_mod.raise_to(0.0, rows.FOCUS_RAISED_ADDRESSED) == 1.0
    assert moment_mod.raise_to(0.9, rows.FOCUS_RAISED_ADDRESSED) == 1.0
    assert moment_mod.raise_to(0.0, rows.FOCUS_RAISED_ANSWERED_BID) == pytest.approx(0.3)
    assert moment_mod.raise_to(0.5, rows.FOCUS_RAISED_ANSWERED_BID) == pytest.approx(0.8)
    assert moment_mod.raise_to(0.9, rows.FOCUS_RAISED_ANSWERED_BID) == 1.0


def test_social_focus_is_written_on_a_BAND_EDGE_and_never_per_tick(store):
    now = [1000.0]
    m = make(store, clock=lambda: now[0])
    m.note("id:Ryan", rows.FOCUS_RAISED_ADDRESSED)
    for _ in range(5):
        now[0] += 1.0
        m.tick(present=["id:Ryan"])
    assert m.focus_rows == 0, "a row per tick makes the ledger a sampler"
    #: PAST THE FOLLOW CROSSING, which 142 Part 1 moved from 14.7 s to 300 s: the edge is
    #: what writes the row, so the fixture advances past the edge rather than by a literal
    #: tuned to the old half-life.
    now[0] += rows.FOCUS_FOLLOW_CROSS_S + 10.0
    m.tick(present=["id:Ryan"])
    assert m.focus_rows == 1
    found = store.query("ledger", where={"source": rows.SOURCE},
                        order="id desc", limit=5)
    row = next(r["json"] for r in found if r["json"]["event"] == rows.FOCUS_ROW)
    assert set(row) == rows.FOCUS_ROW_KEYS
    assert row["from_band"] == rows.FOCUS_BAND_HIGH
    assert row["band"] == rows.FOCUS_BAND_TRAILING


# ------------------------------------------------------- the openness table


@pytest.mark.parametrize(("kwargs", "expected"), [
    ({"resting": True, "withdrawn": True, "best_f": 1.0,
      "interruptible": 0.1, "present": True}, rows.OPENNESS_RESTING),
    ({"resting": False, "withdrawn": True, "best_f": 1.0,
      "interruptible": 0.9, "present": True}, rows.OPENNESS_WITHDRAWN),
    ({"resting": False, "withdrawn": False, "best_f": 0.7,
      "interruptible": 0.9, "present": True}, rows.OPENNESS_ENGAGED),
    #: AN `occupied` READING NO LONGER MOVES THE OPENNESS (ruled 2026-10-02,
    #: results 132 addendum A2): `interruptible` agreed with itself 3 times in 19
    #: on byte-identical frames, so it cannot drive a state. The expected value
    #: here CHANGED from `absorbed` to `available`, which is the whole of the
    #: ruling expressed as a test.
    ({"resting": False, "withdrawn": False, "best_f": 0.1,
      "interruptible": 0.1, "present": True}, rows.OPENNESS_AVAILABLE),
    ({"resting": False, "withdrawn": False, "best_f": 0.1,
      "interruptible": 0.9, "present": True}, rows.OPENNESS_AVAILABLE),
    ({"resting": False, "withdrawn": False, "best_f": 0.0,
      "interruptible": rows.UNKNOWN, "present": False}, rows.OPENNESS_AVAILABLE),
])
def test_the_openness_table_is_driven_in_its_own_PRECEDENCE_ORDER(kwargs, expected):
    """The order IS the table: rest outranks a withdrawal, a withdrawal outranks
    focus, and the activity reading can only make the robot LESS available. Each
    row above is driven with the higher-precedence conditions also true, so a
    reordering is caught rather than merely a wrong arm."""
    assert moment_mod.openness_for(**kwargs) == expected


def test_interruptible_DOES_NOT_MOVE_THE_OPENNESS_at_any_value():
    """**The ruling of 2026-10-02, as a test rather than a comment.**

    This test used to assert the opposite -- that an `occupied` reading makes the
    robot `absorbed` -- and the measurement that reversed it is a determinism
    check on byte-identical input: over 19 duplicated frames `interruptible`
    agreed with itself **3 times**, including 1.0 against 0.0 on the same image,
    where `activity` agreed 14 of 19 and `people_in_frame` 17 of 19 (results 132
    addendum A2). **CORRECTED 2026-10-04 (gx10-1): the 17 of 19 is the CAMERA ARM'S --
    `results/132:247` is the only line that says so -- and the GIST arm never measured a
    count, so the gist's `people_in_frame` parse rate is UNMEASURED.** A number whose
    variance is as wide as its range cannot drive a state: the openness would flip between
    ticks on an unchanged room.

    So the field is TELEMETRY -- it stays on the scene row and on the openness
    row as a reading -- and the openness is the same whatever it says. The
    `absorbed` STATE stays in the vocabulary; what was withdrawn is its input.
    """
    for value in (0.0, 0.1, 0.5, 0.9, 1.0, "low", "high", rows.UNKNOWN, None):
        assert moment_mod.openness_for(
            resting=False, withdrawn=False, best_f=0.3,
            interruptible=value, present=True) == rows.OPENNESS_AVAILABLE, value
    #: AND THE READING IS STILL COMPUTED, because the row carries it: a field
    #: nothing acts on is not a field nobody records.
    assert moment_mod.interruptible_reading(0.1) == rows.INTERRUPTIBLE_OCCUPIED


@pytest.mark.parametrize(("value", "expected"), [
    (0.9, rows.INTERRUPTIBLE_FREE), (1.0, rows.INTERRUPTIBLE_FREE),
    (0.1, rows.INTERRUPTIBLE_OCCUPIED), (0.0, rows.INTERRUPTIBLE_OCCUPIED),
    (0.5, rows.INTERRUPTIBLE_UNKNOWN),
    ("high", rows.INTERRUPTIBLE_FREE), ("LOW", rows.INTERRUPTIBLE_OCCUPIED),
    ("medium", rows.INTERRUPTIBLE_UNKNOWN),
    ("unknown", rows.INTERRUPTIBLE_UNKNOWN), (None, rows.INTERRUPTIBLE_UNKNOWN),
    (True, rows.INTERRUPTIBLE_UNKNOWN), ([], rows.INTERRUPTIBLE_UNKNOWN),
])
def test_interruptible_is_a_PASS_THROUGH_mapped_to_a_closed_vocabulary(value, expected):
    """DEVIATION 4 (brief 135, ruled from my own reading). Task 132 writes a
    number today and may be re-asked as a three-level WORD; a threshold at 0.5
    would compare a string with a float -- raising, or silently banding every word
    together. A value-to-word mapping with an explicit anything-else arm survives
    either, and `True` is not a reading even though a bool is an int."""
    assert moment_mod.interruptible_reading(value) == expected


# --------------------------------------------------- rest scales, then silences


def test_rest_SCALES_the_glance_cadence_and_then_SILENCES_the_policy(store):
    """DEVIATION 2 (s2.3, RYAN-DECISIONS 33), and both halves matter. On the way
    down the cadence stretches; at depth 1 nothing is pushed AT ALL -- not an
    Explore with a long period, which would still be a moving head."""
    now = [1000.0]
    rest = _Rest(0.0)
    relay = _Relay()
    m = make(store, clock=lambda: now[0], rest=rest, relay=relay)
    m.note("id:Ryan", rows.FOCUS_RAISED_ADDRESSED)
    m.tick(present=["id:Ryan"])
    assert isinstance(relay.policies[-1], Follow)

    awake = moment_mod.glance_aside_period_s(f=1.0, robot_speaking=False)
    sinking = moment_mod.glance_aside_period_s(f=1.0, robot_speaking=False,
                                               rest_factor=0.5)
    assert sinking[0] > awake[0] and sinking[1] > awake[1], "the cadence did not stretch"

    from tests.conftest import rest_sink_to

    rest_sink_to(rest, 1.0)
    pushed = len(relay.policies)
    row = m.tick(present=["id:Ryan"])
    assert row["openness"] == rows.OPENNESS_RESTING
    assert len(relay.policies) == pushed, "a policy was pushed at rest"
    assert moment_mod.render(openness=rows.OPENNESS_RESTING, who="id:Ryan",
                             best_f=1.0, robot_speaking=False, rest_factor=0.0) is None


def test_the_rest_factor_comes_from_the_SCALAR_and_an_absent_one_reads_AWAKE(store):
    """Never the `body.rest` row: one reader, and the row is a record. An absent
    scalar reads awake, because the robot's default is to be available and an
    absent instrument must not silence a robot nobody put to bed."""
    now = [1000.0]
    assert make(store, clock=lambda: now[0]).rest_factor() == 1.0
    assert make(store, clock=lambda: now[0], rest=_Rest(0.25)).rest_factor() == 0.75


def test_a_withdrawal_renders_AWAY_and_survives_a_RESTART_with_its_expiry(store):
    """The plan's own test. A fresh process must not greet someone it has just
    turned away from, so the REMAINING seconds come back -- a monotonic deadline
    from a dead process means nothing (131 B1.1's lesson in C1's field)."""
    now = [1000.0]
    relay = _Relay()
    m = make(store, clock=lambda: now[0], relay=relay)
    m.withdraw("id:Ryan", for_s=600.0)
    row = m.tick(present=["id:Ryan"])
    assert row["openness"] == rows.OPENNESS_WITHDRAWN
    assert isinstance(relay.policies[-1], Away)
    assert row["withdrawn"]["id:Ryan"] == pytest.approx(600.0, abs=1.0)

    now[0] += 60.0                                   # the restart, a minute later
    second = make(store, clock=lambda: now[0], relay=_Relay())
    assert second.loaded is True
    assert second.withdrawn_from("id:Ryan") is True, "the withdrawal was forgotten"
    #: THE RESTARTED TICK WRITES NOTHING, and that is the right answer rather
    #: than a missing one: the openness and the withdrawal are exactly what the
    #: stored row already says, so there is no change to record. The state is
    #: asserted on the OBJECT and on the row at rest, not on the tick's return.
    assert second.tick(present=["id:Ryan"]) is None
    assert second.openness == rows.OPENNESS_WITHDRAWN
    assert isinstance(_Relay().policies, list)       # the double's own shape
    left = store.get("state", rows.MOMENT_STATE)["json"]["withdrawn"]["id:Ryan"]
    assert left == pytest.approx(600.0, abs=1.0), "the stored row is the pre-restart one"
    #: And the remaining time really did shrink by the minute the box was away:
    #: read off the reloaded object, which is where the corrected deadline lives.
    assert second._withdrawn["id:Ryan"] - now[0] == pytest.approx(540.0, abs=2.0), \
        "the expiry restarted instead of continuing"


def test_a_restart_continues_the_DECAY_rather_than_restarting_it(store):
    now = [1000.0]
    m = make(store, clock=lambda: now[0])
    m.note("id:Ryan", rows.FOCUS_RAISED_ADDRESSED)
    m.tick(present=["id:Ryan"])
    now[0] += rows.FOCUS_HALF_LIFE_S                 # one half-life
    m.tick(present=["id:Ryan"])                      # the row says f = 0.5

    #: THE GAP BETWEEN THE WRITE AND THE RESTART IS THE WHOLE TEST. My first
    #: version restarted at the same instant as the last write, so the reload's
    #: wall gap was zero and a reload that forgot to age the level at all passed
    #: -- the audit scored it a HOLE. A box that was away for a half-life is what
    #: discriminates: the level must come back at 0.25, not 0.5.
    now[0] += rows.FOCUS_HALF_LIFE_S                 # away for one half-life
    second = make(store, clock=lambda: now[0])
    assert second.loaded is True
    assert second.focus_of("id:Ryan") == pytest.approx(0.25, abs=0.02), \
        "the level came back un-aged, or was decayed twice"
    #: A THIRD HALF-LIFE, as the constant and not as 20.0 -- the literal was the old
    #: half-life and would have asserted 0.125 after 5 % of one.
    now[0] += rows.FOCUS_HALF_LIFE_S
    assert second.focus_of("id:Ryan") == pytest.approx(0.125, abs=0.02)


def test_the_moment_row_is_written_on_change_and_its_clocks_do_not_count(store):
    """`ts`, `openness_since_s` and each person's `since_s` move every tick by
    construction, so comparing them would write a row per tick -- the thing
    `state` rows exist not to be."""
    now = [1000.0]
    m = make(store, clock=lambda: now[0])
    m.note("id:Ryan", rows.FOCUS_RAISED_ADDRESSED)
    assert m.tick(present=["id:Ryan"]) is not None
    now[0] += 1.0
    assert m.tick(present=["id:Ryan"]) is None, "an unchanged moment wrote again"
    assert m.writes == 1
    row = store.get("state", rows.MOMENT_STATE)["json"]
    assert set(row) == rows.MOMENT_KEYS
    assert set(row["focus"][0]) == rows.MOMENT_FOCUS_KEYS


# ------------------------------------------------------- the drive loop


def _scene_row(store, *, who="id:Ryan", attentive=True, interruptible=0.9,
               speaking=False, ts=None, held_s=0.5):
    """`state.social.scene` as B1's own builders write it.

    **`held_s` IS A GLANCE BY DEFAULT SINCE TASK 227, AND IT IS A PRECONDITION OF THE
    SEQUENCES BELOW RATHER THAN A DETAIL.** `attentive_since` is what the look input is
    worth now (`moment.look_credit`), and a hold at or past `FOCUS_LOOK_FULL_S` puts the
    target in the FOLLOW band -- where task 139.5's `_penalty_for` prices every want
    about him at `AVAILABILITY_FOCUSED` (3x, design 3.6) and the gate refuses the rungs
    these sequences drive. This fixture carried 6.0 s, which before 227 was worth a flat
    `FOCUS_LOOK` 0.2 and left him in the SILENT band, so the precondition was INHERITED
    rather than stated; it is stated now. An arm that wants a HELD look passes `held_s`,
    and the ramp's own pins live in `tests/rules/test_social_focus_inputs.py`.
    """
    person = scene_mod.scene_person(
        who=who, identity=rows.IDENTITY_NAMED, since_s=40.0, bearing_deg=-5.0,
        attentive=attentive, attentive_since_s=held_s, absence_before_s=None)
    conversation = scene_mod.conversation_block(
        runs_in_flight=0, speaking=speaking, onset_busy=False,
        since_last_turn_end_s=None, muted=False)
    row = scene_mod.scene_row(people=[person], conversation=conversation,
                              ts=ts or iso(BASE_WALL),
                              activity="desk", interruptible=interruptible)
    store.set("state", rows.SCENE_STATE, {"json": row}, writer="brain.social.scene")
    return row


def test_the_task_is_registered_on_state_and_a_LEDGER_append_does_not_fire_it(store):
    now = [1000.0]
    m = make(store, clock=lambda: now[0])
    task = moment_mod.MomentTask(store, m, clock=lambda: now[0])
    moment_mod.register(store, task)
    store.append("ledger", {"source": rows.SOURCE, "json": {"event": "x"}},
                 writer="t")
    assert task.notified == 0 and task.skipped == 0, "a ledger append fired it"
    store.set("state", "something.else", {"json": {}}, writer="t")
    assert task.skipped == 1 and task.notified == 0
    _scene_row(store)
    assert task.notified == 1


def test_the_task_reads_the_SCENE_and_ticks_the_moment(store):
    now = [1000.0]
    m = make(store, clock=lambda: now[0])
    task = moment_mod.MomentTask(store, m, clock=lambda: now[0])
    _scene_row(store, interruptible=0.1)             # an `occupied` reading
    row = task.tick()
    assert task.ticks == 1
    #: The task reads the scene and the moment ticks; the `occupied` reading
    #: reaches the ROW and not the state (the 2026-10-02 ruling), so what this
    #: asserts is that the tick happened and the openness is unmoved by it.
    assert row is not None and row["openness"] == rows.OPENNESS_AVAILABLE
    #: TASK 139: `tick` returns the moment row PLUS `decisions`, the initiate path's
    #: output, because `tick` is synchronous and performing is async -- `run()` awaits
    #: each decision. Asserted as the EXACT set rather than a subset, so a stray key is
    #: still caught; and the STORED row stays pure, which is what matters, because
    #: `_load` refuses a row whose key set is not exactly `MOMENT_KEYS` and a polluted
    #: row would make the next boot's reload fail silently.
    assert set(row) == rows.MOMENT_KEYS | {"decisions"}
    assert row["decisions"] == [], "no gate wired here: nothing decided"
    stored = (store.get("state", rows.MOMENT_STATE) or {}).get("json")
    assert set(stored) == rows.MOMENT_KEYS, "the stored row must stay pure"
    #: WHERE THE READING IS RECORDED: the `social.openness` row carries it, which
    #: is written on a CHANGE -- here the openness moved from its boot value, so
    #: there is one, and it holds the reading nothing acts on.
    found = store.query("ledger", where={"source": rows.SOURCE},
                        order="id desc", limit=5)
    openness_rows = [r["json"] for r in found
                     if r["json"]["event"] == rows.OPENNESS_ROW]
    if openness_rows:
        assert openness_rows[0]["interruptible"] == rows.INTERRUPTIBLE_OCCUPIED


def test_the_task_answers_each_OPENING_exactly_once(store):
    now = [1000.0]
    m = make(store, clock=lambda: now[0])
    answerer = bid_mod.Answerer(store, m, hub=_Hub(1), relay=_Relay(),
                                session_id="reachy", clock=lambda: now[0],
                                wall=lambda: BASE_WALL)
    task = moment_mod.MomentTask(store, m, answerer=answerer, clock=lambda: now[0])
    _scene_row(store)
    task.tick()                                      # no openings yet
    assert task.answered == 0
    store.append("ledger", {"source": rows.SOURCE, "json": scene_mod.opening_row(
        kind=rows.OPENING_ATTENTIVE, strength=1.0, detector="d", window_s=5.0,
        who="id:Ryan", ts=iso(BASE_WALL))}, writer="brain.social.scene")
    _scene_row(store)
    task.tick()
    assert task.answered == 1
    #: THE SAME ROW IS NOT ANSWERED TWICE: the id watermark, not a time cutoff,
    #: because a timestamp cutoff on rows this module did not write is a race
    #: with the writer's clock.
    now[0] += rows.ACT_COOLDOWN_S + 1.0
    _scene_row(store)
    task.tick()
    assert task.answered == 1


# ------------------------------------- task 152: the key the decider publishes


def test_policy_who_NEVER_RENDERS_A_MISSING_ATTRIBUTE_AS_THE_PERMISSIVE_VALUE():
    """**THE ONE WRONG ANSWER HERE READS AS HEALTHY, which is why this is explicit.**

    `gaze_policy`'s frame test is `passes = policy.who is None or who ==
    policy.who`, so `None` means MATCH EVERYTHING. A bare
    `getattr(policy, "who", None)` would therefore turn a renamed or misspelled
    attribute into "follow anybody" rather than into an error, silently -- the
    denylist-knob failure mode (a typo leaves it ON) in an attribute lookup.

    So the union is spelled out: an UNKEYED kind returns None because it has no
    key, a keyed kind with `who=None` returns None because that is the real boot
    policy, and a keyed kind whose `who` cannot be read returns a visibly wrong
    string that no roster key can equal.
    """
    from brain.body.gaze_policy import Away, Explore, Follow, Glance, Orient

    assert moment_mod.policy_who(Follow(who="id:Ryan")) == "id:Ryan"
    assert moment_mod.policy_who(Glance(who="id:Ryan", dwell_s=1.5)) == "id:Ryan"
    assert moment_mod.policy_who(Away(who="id:Ryan")) == "id:Ryan"
    #: The boot policy: keyed KIND, no key. A real state, and it reads None.
    assert moment_mod.policy_who(Follow(who=None)) is None
    #: Genuinely unkeyed kinds.
    assert moment_mod.policy_who(Explore()) is None
    assert moment_mod.policy_who(Orient(yaw_deg=0.0)) is None

    class Renamed:
        """A keyed kind whose `who` attribute was renamed or misspelled."""
        kind = "follow"

    got = moment_mod.policy_who(Renamed())
    assert got == moment_mod.POLICY_WHO_UNREADABLE, got
    assert got is not None, (
        "a keyed policy with no readable `who` rendered as None, which is the "
        "value that means MATCH EVERYTHING")
    #: And the sentinel cannot be mistaken for a roster key.
    assert not got.startswith("id:")


def test_the_MOMENT_PUBLISHES_THE_KEY_IT_PUSHED_not_only_the_kind(store):
    """**`policy: 'follow'` CANNOT TELL `Follow(None)` FROM `Follow(id:Ryan)`.**

    One passes every frame and tests nothing; the other is the keyed follow the
    `frame_who` roster-key fix exists to make work, and the pair
    (`passed` climbing, `policy_dropped` 0) only means anything under the second.
    `Follow` carries both fields, so the key was in hand at the push and
    `tick` kept only `.kind` -- the decider discarding what it decided. Driven
    through a real tick with a real relay seam, both states, from `describe()`.
    """
    now = [1000.0]
    relay = _Relay()
    m = make(store, clock=lambda: now[0], relay=relay)

    #: Nothing pushed yet: no kind and no key, told apart from an unkeyed push
    #: by the kind beside it.
    assert m.describe()["policy"] is None
    assert m.describe()["policy_who"] is None

    #: An empty room renders Explore -- a genuinely unkeyed policy.
    _scene_row(store, who="id:Ryan", attentive=False)
    m.tick(present=[])
    assert relay.policies, "nothing was pushed"
    assert m.describe()["policy"] == "explore"
    assert m.describe()["policy_who"] is None, "explore has no key to publish"

    #: An engaged person renders Follow(who) -- the keyed case. Focus is raised
    #: through `note`, this file's own writer idiom, not by reaching inside.
    _scene_row(store, who="id:Ryan", attentive=True)
    now[0] += 1.0
    m.note("id:Ryan", rows.FOCUS_RAISED_ADDRESSED)
    m.tick(present=["id:Ryan"])
    got = m.describe()
    #: ASSERTED UNCONDITIONALLY, not behind `if policy == "follow"`. A conditional
    #: here would pass vacuously on the day the render stops producing a keyed
    #: policy at all, which is the one regression this test exists to catch --
    #: a test that can skip its own subject is the `if` that cannot fail.
    assert got["policy"] in moment_mod.KEYED_POLICY_KINDS, (
        f"an engaged, attentive person rendered {got['policy']!r}, which carries "
        "no key, so policy_who has nothing to publish")
    assert got["policy_who"] == "id:Ryan", (
        f"a keyed policy published policy_who={got['policy_who']!r}; null here is "
        "indistinguishable from the boot policy passing every frame")
    assert relay.policies[-1].who == "id:Ryan", "the relay got a different key"


def test_a_RELOAD_publishes_no_key_rather_than_inventing_one(store):
    """The moment ROW carries the policy kind and never the key, by its own
    "no names beyond the roster keys" rule. So a reload restores the kind and
    must report NO key until the next tick pushes one -- publishing a key nothing
    pushed would be the invented-shape fault on the read side."""
    now = [1000.0]
    m = make(store, clock=lambda: now[0], relay=_Relay())
    _scene_row(store, who="id:Ryan", attentive=True)
    m.note("id:Ryan", rows.FOCUS_RAISED_ADDRESSED)
    m.tick(present=["id:Ryan"])
    assert m.describe()["policy_who"] == "id:Ryan", "precondition: a key was pushed"

    second = make(store, clock=lambda: now[0], relay=_Relay())
    assert second._load() is True, "the row this test depends on was not written"
    assert second.describe()["policy"] is not None, "the KIND should restore"
    got = second.describe()
    assert got["policy_who"] is None, (
        f"a reload published policy_who={got['policy_who']!r}, which no push produced")


def test_best_f_AND_best_who_ARE_PUBLISHED_AND_THE_EMPTY_ROSTER_IS_READABLE(store):
    """**THE NUMBER EVERY GAZE DECISION READS, WHICH NO INSTRUMENT COULD SEE.**

    `tick` calls `best_focus(present)` and hands the pair to `openness_for` and
    `render`. Until this commit neither value was stored, written to
    `moment_row` or published anywhere, so RYAN-DECISIONS 59 -- "the head stops
    following him with his face on the wire" -- cost gx10-1 a sampler, a source
    read and an INFERENCE to reach a quantity that was a local variable.

    The reading this test pins is the 59 SHAPE itself: an empty roster beside a
    persisted focus that is still high. `best_who` None with `focus['id:Ryan']`
    above the follow edge says the ROSTER was empty, not that the levels
    decayed -- which is precisely the discrimination the inference had to make
    without data.
    """
    now = [1000.0]
    relay = _Relay()
    m = make(store, clock=lambda: now[0], relay=relay)

    #: Published before any tick, so a reader never has to tell "no value yet"
    #: from "key absent". Asserted by membership, not by truthiness: 0.0 is the
    #: real floor and `in` is the only check a falsy value survives.
    got = m.describe()
    assert "best_who" in got and "best_f" in got
    assert got["best_who"] is None and got["best_f"] == 0.0

    #: An engaged person: the pair names him and carries his level.
    _scene_row(store, who="id:Ryan", attentive=True)
    m.note("id:Ryan", rows.FOCUS_RAISED_ADDRESSED)
    m.tick(present=["id:Ryan"])
    got = m.describe()
    assert got["best_who"] == "id:Ryan"
    assert got["best_f"] == pytest.approx(got["focus"]["id:Ryan"], abs=1e-4)
    assert got["best_f"] >= rows.FOCUS_FOLLOW_F, got["best_f"]
    assert got["policy"] == "follow"

    #: **THE 59 ROW.** The roster drops him; his persisted focus does not move.
    #: `best_who` None and `best_f` 0.0 BESIDE a focus map still above the
    #: follow edge is the whole reading, and it is only a reading because both
    #: halves are published: either alone is a decay or a dropout indifferently.
    now[0] += 1.0
    _scene_row(store, who="id:Ryan", attentive=False)
    m.tick(present=[])
    got = m.describe()
    assert got["best_who"] is None, "an empty roster must say so, not go absent"
    assert got["best_f"] == 0.0
    assert got["focus"]["id:Ryan"] >= rows.FOCUS_FOLLOW_F, (
        "the fixture must hold his level up, or this pins nothing")
    assert got["policy"] == "explore"


def test_A_RELOAD_PUBLISHES_NO_best_f_THAT_NO_TICK_COMPUTED(store):
    """Same rule as `policy_who`'s, one key over: the moment row carries no
    focus LEVEL, so a reloaded moment that published one would be publishing a
    measurement this process never made -- the stale-stamp fault in a new place.
    """
    now = [1000.0]
    first = make(store, clock=lambda: now[0], relay=_Relay())
    _scene_row(store, who="id:Ryan", attentive=True)
    first.note("id:Ryan", rows.FOCUS_RAISED_ADDRESSED)
    first.tick(present=["id:Ryan"])
    assert first.describe()["best_who"] == "id:Ryan", "precondition"

    second = make(store, clock=lambda: now[0], relay=_Relay())
    assert second._load() is True, "the row this test depends on was not written"
    got = second.describe()
    assert got["best_who"] is None, (
        f"a reload published best_who={got['best_who']!r}, which no tick computed")
    assert got["best_f"] == 0.0


# ---------- task 156 (b): a conversation forbids the act's facing channel


def test_the_conversation_states_REACHABLE_BY_THE_WRITER_are_exactly_three():
    """**`CONVERSATION_TO_ROOM` IS IN THE CLOSED SET AND HAS NO WRITER.**

    `scene.conversation_block` can only ever return `speaking`, `to_robot` or
    `idle`, so a reader branching on `to_room` is dead today. The state stays in
    the vocabulary deliberately, and `CONVERSATION_ACTIVE_STATES` is DERIVED as
    "everything but idle", so the day `to_room` gains a writer it becomes active
    with nobody having decided whether a conversation in the ROOM -- not with the
    robot -- should flatten its facing channel. This pin reds then and makes it a
    decision. Driven through the writer rather than asserted from the constants.
    """
    reachable = set()
    for speaking in (True, False):
        for runs in (0, 1):
            for onset in (True, False):
                reachable.add(scene_mod.conversation_block(
                    runs_in_flight=runs, speaking=speaking, onset_busy=onset,
                    since_last_turn_end_s=None, muted=False)["state"])
    assert reachable == {rows.CONVERSATION_SPEAKING, rows.CONVERSATION_TO_ROBOT,
                         rows.CONVERSATION_IDLE}, sorted(reachable)
    assert rows.CONVERSATION_TO_ROOM not in reachable
    #: And the active set is the vocabulary minus idle, not a typed triple.
    assert rows.CONVERSATION_ACTIVE_STATES == (
        frozenset(rows.CONVERSATION_STATES) - {rows.CONVERSATION_IDLE})


def _emotion_frames(hub):
    return [f for f in hub.frames if isinstance(f, dict) and f.get("type") == "emotion"]


def test_AN_ACT_DURING_A_CONVERSATION_CARRIES_NO_FACING_CHANNEL(store):
    """**RYAN'S BUG, AS A SEQUENCE, BOTH ARMS.** 2026-10-12 23:1xZ: "the emotion
    animations were never an issue before the social gazes, when the robot was
    just tracking the face. The lurching was introduced by other conflicting
    logic." And 23:2xZ: "the animations have been working perfectly previously...
    My comment was correlating the animations to the lurching to help trace the
    bug, not suggesting that the emotion animations were the cause."

    So the act's emission is the cause and the emotion specs are not. While a
    conversation is in progress the act's animation may not move where the head
    points; AT IDLE IT KEEPS EVERYTHING, which is the arm that stops this from
    being a second blanket flattening under a new name.

    This asserts the WIRE, which is all the brain can assert: `facing: false` on
    the emotion frame. The PULL is a body-side quantity and its test is gx10-1's
    156 (a). So this test passing is NOT "the head stopped lurching".
    """
    now = [1000.0]
    hub = _Hub(1)
    m = make(store, clock=lambda: now[0], relay=_Relay())
    answerer = bid_mod.Answerer(store, m, hub=hub, relay=_Relay(),
                                session_id="reachy", clock=lambda: now[0],
                                wall=lambda: BASE_WALL)

    #: ARM 1 -- a conversation in progress. `speaking=True` is what
    #: `conversation_block` turns into state `speaking`.
    opening = scene_mod.opening_row(
        kind=rows.OPENING_ATTENTIVE, strength=1.0, detector="d", window_s=5.0,
        who="id:Ryan", ts=iso(BASE_WALL))
    #: `episode_s` >= EPISODE_RUNG1_S is what selects RUNG_EMOTION (`rung_for`):
    #: an answer only ANIMATES once the attentive episode has lasted, so a fixture
    #: without it produces a bare glance and emits no emotion frame to inspect.
    assert answerer.answer(opening, episode_s=rows.EPISODE_RUNG1_S + 0.5,
                           in_conversation=True) is not None, \
        "the fixture produced no act to inspect"
    during = _emotion_frames(hub)
    assert during, "the act emitted no emotion frame at all"
    assert during[-1]["facing"] is False, (
        f"an act during a conversation emitted {during[-1]!r} -- with no "
        "`facing: false` the body applies the full 49 deg curious sway while the "
        "robot is answering him, which is the lurch")

    #: ARM 2 -- the SAME act at idle keeps its facing channel, i.e. the field is
    #: ABSENT (today's behaviour, contract 4.12's independent halves).
    hub.frames.clear()
    now[0] += rows.ACT_COOLDOWN_S + 1.0
    second = scene_mod.opening_row(
        kind=rows.OPENING_ATTENTIVE, strength=1.0, detector="d", window_s=5.0,
        who="id:Ryan", ts=iso(BASE_WALL + 1))
    assert answerer.answer(second, episode_s=rows.EPISODE_RUNG1_S + 0.5,
                           in_conversation=False) is not None
    idle = _emotion_frames(hub)
    assert idle, "the idle act emitted no emotion frame"
    assert "facing" not in idle[-1], (
        f"the idle act carried {idle[-1].get('facing')!r}; at idle the animation "
        "keeps every channel its spec names, and an absent field is how the "
        "contract spells today's behaviour")


def test_THE_DEFAULT_IS_UNBOUNDED_so_a_missing_reading_never_flattens(store):
    """**THE PERMISSIVE DEFAULT IS THE RIGHT WAY ROUND HERE, deliberately.**

    Ryan asked for the full ranges BACK. So a caller that does not pass the
    conversation reading, or a scene row whose `state` is absent or unreadable,
    must get the UNBOUNDED animation -- never a silently flattened one. The usual
    instinct is to fail closed; here failing closed reintroduces the complaint.
    """
    now = [1000.0]
    hub = _Hub(1)
    m = make(store, clock=lambda: now[0], relay=_Relay())
    answerer = bid_mod.Answerer(store, m, hub=hub, relay=_Relay(),
                                session_id="reachy", clock=lambda: now[0],
                                wall=lambda: BASE_WALL)
    opening = scene_mod.opening_row(
        kind=rows.OPENING_ATTENTIVE, strength=1.0, detector="d", window_s=5.0,
        who="id:Ryan", ts=iso(BASE_WALL))
    #: No `in_conversation` at all.
    assert answerer.answer(opening, episode_s=rows.EPISODE_RUNG1_S + 0.5) is not None
    frames = _emotion_frames(hub)
    assert frames and "facing" not in frames[-1], (
        "a caller that passed no conversation reading got a flattened animation")


def test_THE_WIRE_CARRIES_A_GENUINE_JSON_false_because_the_BODY_TYPE_CHECKS_IT():
    """**THE CROSS-BOX CONTRACT DEPENDS ON THE TYPE, so it is pinned here.**

    gx10-1's body half (c76153af) parses `facing` as an ALLOWLIST that fails
    toward the full ranges: absent, null or true keeps every animation channel,
    and ONLY a JSON `false` disables the facing channels -- tested on the BOOL
    TYPE, with a falsy non-bool keeping the animation and incrementing
    `facing_bad`. So `facing=0` or `"false"` from this side would be silently
    ignored and counted as malformed, and the sway would continue with both
    halves "landed".

    That failure is invisible from the brain: nothing here would change, the act
    would still be emitted, and the only trace would be a counter on the Pi's
    `:8765/status` under `motion.emotion`. So the assertion belongs at the
    producer, on the serialised bytes, not on the Python object alone.
    """
    import json

    from brain.body.v2 import EMOTION_FACING_KEY, build_emotion

    off = build_emotion("curious", 0.6, facing=False)
    assert off[EMOTION_FACING_KEY] is False, "not the singleton False"
    assert type(off[EMOTION_FACING_KEY]) is bool, (  # noqa: E721
        f"{type(off[EMOTION_FACING_KEY]).__name__}, not bool -- the body's parser "
        "would keep the animation and increment facing_bad")
    #: On the BYTES, because the wire is what the body reads.
    assert f'"{EMOTION_FACING_KEY}": false' in json.dumps(off), json.dumps(off)

    #: And kept means ABSENT, never `true`: both are honoured by that allowlist,
    #: and absent is how contract 4.12 spells "today's behaviour".
    on = build_emotion("curious", 0.6)
    assert EMOTION_FACING_KEY not in json.loads(json.dumps(on))
