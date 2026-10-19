"""Social-autonomy A4: `person.attentive_flip`, one ledger row per TRANSITION of
a person's head-pose attention flag, with the prior state's length.

Driven through the room test's `Rig` -- the real `PersonsStage` (tracker,
anonymous ledger, people model) and the real `RoomStage` writing into a
`LogLedger` -- so the rows asserted on are the rows `RoomStage._ledger_event`
writes, not events read off the model. The face fixture is the one the gaze
test at `test_perception_room.py:691` uses (`moving_face(emb=A, yaw=...)`);
yaw ratio `0.1` is attentive and `0.8` is not (rules 3: `<= 0.35` to enter,
`> 0.47` to leave, median over 1.5 s).

The decisions under test, each at the input where a wrong emitter and a right
one disagree:
  * one row per transition, none while the state holds (a per-tick emitter
    passes every "a flip exists" assertion);
  * a person's FIRST reading is not a flip, whichever way it reads -- the
    discriminating case is arriving ATTENTIVE, because the tracker's own
    `attentive_flip` and the entity's published `attentive` both start at the
    dataclass default False and would report a flip out of nothing;
  * a departure emits none;
  * `prior_s` is the time since the previous transition (or the first reading).
"""

from __future__ import annotations

import pytest
from perception.people import ROOM_EVENT_TYPES
from perception.row_keys import (
    ATTENTIVE_FLIP_ATTENTIVE,
    ATTENTIVE_FLIP_DETAIL_KEYS,
    ATTENTIVE_FLIP_PRIOR_S,
    ATTENTIVE_FLIP_PRIOR_YAW_MEDIAN,
    ATTENTIVE_FLIP_PRIOR_YAW_N,
    ATTENTIVE_FLIP_SCHEMA,
    ATTENTIVE_FLIP_VERSION,
    ATTENTIVE_FLIP_YAW_MEDIAN,
    EVENT,
    LINTED_EVENTS,
    PERCEPTION_EVENTS,
    PERSON_ATTENTIVE_FLIP,
    PERSON_LEAVE,
    YAW_DIST_BUCKET_KEYS,
    YAW_DIST_KEYS,
    YAW_DIST_N,
)
from perception.track import (
    ATTENTION_AWAY_MIN_S,
    ATTENTION_WINDOW_S,
    ATTENTION_YAW_HYST,
    ATTENTION_YAW_MAX,
    YAW_BUCKET_NAMES,
)

from tests.rules.test_perception_room import A, Rig, moving_face

ATTENTIVE_YAW = 0.1
AWAY_YAW = 0.8

#: TASK 227 ACT TWO: an away run long enough for the episode to actually end.
#: The median is over `ATTENTION_WINDOW_S`, so the away reading takes up to a
#: window to cross the bar, and only then does `ATTENTION_AWAY_MIN_S` start;
#: two ticks of slack on top. Every away leg below that MUST produce a flip is
#: at least this long, and the legs that must NOT produce one are shorter than
#: `ATTENTION_AWAY_MIN_S` on purpose.
AWAY_PAST_DEBOUNCE_S = ATTENTION_WINDOW_S + ATTENTION_AWAY_MIN_S + 1.0


class _Drive:
    """The rig plus the tick clock of each tick and the first tick the person
    had a row, so `prior_s` is checked against the clock and not against
    itself."""

    def __init__(self) -> None:
        self.rig = Rig(entities=False)
        self.n = 0
        self.first_row_at: float | None = None

    def run(self, seconds: float, yaw: float | None) -> None:
        end = self.rig.mono[0] + seconds
        while self.rig.mono[0] < end:
            now = self.rig.mono[0]
            faces = [] if yaw is None else [moving_face(emb=A, yaw=yaw, tick_n=self.n)]
            self.rig.tick(faces)
            self.n += 1
            if self.first_row_at is None and self.rig.persons.people.entities:
                self.first_row_at = now

    def rows(self, event: str = PERSON_ATTENTIVE_FLIP) -> list[dict]:
        return [r for r in self.rig.store.rows if r.get(EVENT) == event]

    def model_events(self) -> list:
        return [e for e in self.rig.persons.people.events
                if e.type == PERSON_ATTENTIVE_FLIP]


def test_one_row_per_transition_with_the_prior_states_length():
    d = _Drive()
    d.run(6.0, AWAY_YAW)                      # admitted, not attentive
    assert d.first_row_at is not None, "the fixture never produced a person"
    assert d.rows() == [], "a first reading is not a transition"

    turned_at = d.rig.mono[0]
    d.run(4.0, ATTENTIVE_YAW)                 # turns to the robot
    rows = d.rows()
    assert len(rows) == 1, rows
    first = rows[0]
    assert first[ATTENTIVE_FLIP_ATTENTIVE] is True
    #: The median over 1.5 s crosses within the window of the turn.
    events = d.model_events()
    assert len(events) == 1
    flip_at = events[0].at
    assert turned_at <= flip_at <= turned_at + 1.5
    #: Measured from the first reading, which is at or after the row's birth.
    assert first[ATTENTIVE_FLIP_PRIOR_S] == pytest.approx(
        flip_at - d.first_row_at, abs=0.5)
    assert first[ATTENTIVE_FLIP_PRIOR_S] <= flip_at - d.first_row_at + 1e-6
    assert first["key"] == d.rig.payload["roster"][0]["key"]
    assert {"key", "identity", "pid", ATTENTIVE_FLIP_ATTENTIVE,
            ATTENTIVE_FLIP_PRIOR_S} <= set(first)

    d.run(8.0, ATTENTIVE_YAW)                 # holds: sixty-odd ticks, no row
    assert len(d.rows()) == 1, d.rows()

    looked_away_at = d.rig.mono[0]
    #: TASK 227 ACT TWO: this leg was 4.0 s and asserted a flip within 1.5 s.
    #: A new minimum away-time holds the episode open through anything shorter
    #: than `ATTENTION_AWAY_MIN_S`, so the leg runs past it. The property this
    #: test is about -- one row per transition, `prior_s` flip to flip -- is
    #: unchanged; what moved is how long away counts as away.
    d.run(AWAY_PAST_DEBOUNCE_S, AWAY_YAW)     # looks away again, and stays away
    rows = d.rows()
    assert len(rows) == 2, rows
    second = rows[1]
    assert second[ATTENTIVE_FLIP_ATTENTIVE] is False
    second_at = d.model_events()[1].at
    assert looked_away_at + ATTENTION_AWAY_MIN_S <= second_at <= (
        looked_away_at + AWAY_PAST_DEBOUNCE_S)
    #: The attentive episode's length, flip to flip -- which act two inflates
    #: by the debounce it held the flag open for, and this is the arithmetic
    #: `ATTENTIVE_FLIP_SCHEMA` exists to warn a reader about.
    assert second[ATTENTIVE_FLIP_PRIOR_S] == pytest.approx(second_at - flip_at, abs=1e-3)
    assert second["key"] == first["key"]


def test_arriving_attentive_is_not_a_flip():
    """THE DISCRIMINATING FIXTURE. The published flag and the tracker's flag
    both begin at False, so an emitter measured against either reports this
    person turning to the robot the moment they arrive."""
    d = _Drive()
    d.run(10.0, ATTENTIVE_YAW)
    assert d.first_row_at is not None
    assert d.rig.payload["roster"][0]["attentive"] is True
    assert d.rows() == []
    assert d.model_events() == []


def test_arriving_not_attentive_is_not_a_flip_either():
    d = _Drive()
    d.run(10.0, AWAY_YAW)
    assert d.first_row_at is not None
    assert d.rig.payload["roster"][0]["attentive"] is False
    assert d.rows() == []


def test_a_departure_emits_no_flip():
    d = _Drive()
    d.run(6.0, ATTENTIVE_YAW)
    d.run(60.0, None)                         # gone: TTL 30 s + 12 s hold
    assert len(d.rows(PERSON_LEAVE)) == 1, "the fixture must reach the leave"
    assert d.rows() == []


def test_a_new_track_taking_over_a_live_row_is_not_a_reading_until_it_has_one():
    """Gone past `TRACK_TTL_S` (4 s) but inside `PERSON_TTL_S`, so a NEW track
    with the same pid reaches the SAME row. On its first tick it holds one yaw
    and its flag is the dataclass default False; the published roster copies
    that False (unchanged behaviour), and the emitter must not: a person who
    comes back still facing the robot has not looked away and back."""
    d = _Drive()
    d.run(8.0, ATTENTIVE_YAW)
    key = d.rig.payload["roster"][0]["key"]
    track_before = d.rig.persons.people.entities[key].track_id
    d.run(8.0, None)
    d.run(4.0, ATTENTIVE_YAW)
    assert d.rig.persons.people.entities[key].track_id != track_before, (
        "the fixture must hand the row to a new track")
    assert d.rows() == []

    #: And a return LOOKING AWAY is one real transition, which lands. The
    #: leg is `AWAY_PAST_DEBOUNCE_S` rather than 4.0 s for act two's reason
    #: (see `AWAY_PAST_DEBOUNCE_S`).
    d.run(8.0, None)
    d.run(AWAY_PAST_DEBOUNCE_S, AWAY_YAW)
    rows = d.rows()
    assert [r[ATTENTIVE_FLIP_ATTENTIVE] for r in rows] == [False], rows
    assert rows[0]["key"] == key
    assert len(d.model_events()) == len(rows)


def test_the_name_is_registered_and_kept_out_of_room_md():
    assert PERSON_ATTENTIVE_FLIP == "person.attentive_flip"
    assert PERSON_ATTENTIVE_FLIP in PERCEPTION_EVENTS
    assert PERSON_ATTENTIVE_FLIP in LINTED_EVENTS
    #: rules 3: ROOM.md omits the flag because it flips several times a minute
    #: on a static person; five of those would push every enter out of the
    #: five-in-sixty-seconds queue.
    assert PERSON_ATTENTIVE_FLIP not in ROOM_EVENT_TYPES


# =====================================================================
# TASK 227 STEP 3 ACT ONE: the yaw ratio reaches two surfaces
#
# WHAT MAKES EACH TEST BELOW FAIL, read before what makes it pass:
#   * the row test fails if any of the four new fields is absent from the
#     detail, if `prior_yaw_median` covers a different interval from
#     `prior_s`, or if the version is not on the row;
#   * the ABSENT test fails if a reader cannot tell "nothing measured" from a
#     frontal 0.0 -- it drives both and asserts they differ in BOTH fields;
#   * the distribution test fails if the counters do not reach
#     `tick_summary.stage_counters['persons']` through the real
#     `PerceptionTick.stage_counters` walk (a value read off a bare stage
#     cannot say which block of `describe()` it came from, which is the
#     2026-10-16 `arrival_wakes_*` gap);
#   * the declaration tests fail if the writer and `row_keys` disagree in
#     either direction.
#
# EVERY ONE WAS RUN AGAINST THE UNMODIFIED TREE FIRST: with act one reverse-
# applied the five below are 5 anchored FAILED, with the ratio absent from
# both surfaces, which is recorded in results 227.
# =====================================================================


def test_the_flip_row_carries_the_median_the_threshold_acted_on():
    """ACT ONE on `person.attentive_flip`.

    `yaw_median` is the decision-window median THIS flip's comparison acted
    on, and `prior_yaw_median` is the median over the state interval that just
    ENDED -- the per-episode figure Ryan's threshold table is to be cut on.
    The two intervals are pinned against `prior_s`, which measures the same
    interval, so the pair on the row cannot describe different spans.
    """
    d = _Drive()
    d.run(6.0, AWAY_YAW)
    d.run(6.0, ATTENTIVE_YAW)                 # turns to the robot: row 1
    d.run(AWAY_PAST_DEBOUNCE_S, AWAY_YAW)     # and away again: row 2
    rows = d.rows()
    assert len(rows) == 2, rows

    for row in rows:
        assert ATTENTIVE_FLIP_DETAIL_KEYS <= set(row), (
            f"the declared detail keys are not all on the row: {sorted(row)}")
        assert row[ATTENTIVE_FLIP_VERSION] == ATTENTIVE_FLIP_SCHEMA

    turned, away = rows
    #: The flip TO attentive: the comparison that fired was `median <= 0.35`,
    #: so the published median is at or under the enter bar, and the interval
    #: that ended was the NOT-attentive one, whose medians are all up at
    #: `AWAY_YAW`.
    assert turned[ATTENTIVE_FLIP_ATTENTIVE] is True
    assert turned[ATTENTIVE_FLIP_YAW_MEDIAN] <= ATTENTION_YAW_MAX
    assert turned[ATTENTIVE_FLIP_PRIOR_YAW_MEDIAN] > ATTENTION_YAW_MAX

    #: The flip AWAY: the comparison that fired was `median > 0.47`, and the
    #: interval that ended was the attentive EPISODE, whose medians sit at
    #: `ATTENTIVE_YAW` for most of it and climb through the debounce.
    assert away[ATTENTIVE_FLIP_ATTENTIVE] is False
    assert away[ATTENTIVE_FLIP_YAW_MEDIAN] > ATTENTION_YAW_MAX + ATTENTION_YAW_HYST
    assert away[ATTENTIVE_FLIP_PRIOR_YAW_MEDIAN] == pytest.approx(
        ATTENTIVE_YAW, abs=0.05), (
        "the episode's own median is the look, not the away readings that "
        f"ended it: {away[ATTENTIVE_FLIP_PRIOR_YAW_MEDIAN]}")

    #: THE DENOMINATOR, AND THE INTERVAL IT COVERS. One median per tick that
    #: computed one AND agreed with the published state, so `prior_yaw_n` is
    #: at most the interval `prior_s` measures divided by the tick -- and on a
    #: flip AWAY it is short by exactly the ticks act two's hold ignored,
    #: which is why the denominator is on the row.
    tick = 0.125
    for row in rows:
        n = row[ATTENTIVE_FLIP_PRIOR_YAW_N]
        assert n > 0
        assert n <= row[ATTENTIVE_FLIP_PRIOR_S] / tick + 1, (
            f"n={n} exceeds the interval prior_s={row[ATTENTIVE_FLIP_PRIOR_S]}")
    #: The away GAP has no hold in it, so there its two are the same interval.
    assert turned[ATTENTIVE_FLIP_PRIOR_YAW_N] == pytest.approx(
        turned[ATTENTIVE_FLIP_PRIOR_S] / tick, abs=2.0)
    #: The EPISODE is short by the hold, and by about that much: the hold ran
    #: from the median crossing the bar to the flip, which is bounded below by
    #: `ATTENTION_AWAY_MIN_S`.
    episode_ticks = away[ATTENTIVE_FLIP_PRIOR_S] / tick
    assert away[ATTENTIVE_FLIP_PRIOR_YAW_N] <= (
        episode_ticks - ATTENTION_AWAY_MIN_S / tick + 2), (
        "the episode's tally must exclude the debounce's away readings: "
        f"n={away[ATTENTIVE_FLIP_PRIOR_YAW_N]} of {episode_ticks:.0f} ticks")


def test_an_absent_ratio_is_distinguishable_from_a_frontal_zero():
    """THE DISCRIMINATING PAIR. A perfectly frontal head publishes 0.0, which
    is a measurement; nothing measured publishes `None`. A reader that
    defaults a missing field reads the two identically, which is the
    getattr-default fault, so both fields are written UNCONDITIONALLY and
    `prior_yaw_n` is the independent witness: it is 0 exactly when the median
    is `None`.

    The fixture drives the 0.0 case through the real writer, with a frontal
    yaw ratio of exactly 0.0, and asserts the row carries 0.0 and not `None`
    -- which a writer that wrote the median only when truthy would fail.
    """
    d = _Drive()
    d.run(6.0, AWAY_YAW)
    d.run(6.0, 0.0)                           # dead frontal: ratio exactly 0.0
    d.run(AWAY_PAST_DEBOUNCE_S, AWAY_YAW)
    rows = d.rows()
    assert len(rows) == 2, rows
    turned, away = rows

    assert turned[ATTENTIVE_FLIP_YAW_MEDIAN] == 0.0, (
        "a frontal head's 0.0 must be on the row as 0.0")
    assert turned[ATTENTIVE_FLIP_YAW_MEDIAN] is not None
    assert away[ATTENTIVE_FLIP_PRIOR_YAW_MEDIAN] == 0.0, (
        "the frontal episode's own median is 0.0, not absent")
    assert away[ATTENTIVE_FLIP_PRIOR_YAW_N] > 0

    #: AND THE THREE STATES A READER MUST TELL APART, named as the predicates
    #: a reader would write. A measured 0.0 satisfies the middle one and not
    #: the other two, so no `.get(key, 0.0)` can collapse them.
    row = away
    key_absent = ATTENTIVE_FLIP_PRIOR_YAW_MEDIAN not in row
    measured = (row.get(ATTENTIVE_FLIP_PRIOR_YAW_MEDIAN) is not None
                and row[ATTENTIVE_FLIP_PRIOR_YAW_N] > 0)
    nothing_measured = (ATTENTIVE_FLIP_PRIOR_YAW_MEDIAN in row
                        and row[ATTENTIVE_FLIP_PRIOR_YAW_MEDIAN] is None
                        and row[ATTENTIVE_FLIP_PRIOR_YAW_N] == 0)
    assert (key_absent, measured, nothing_measured) == (False, True, False)

    #: And the pre-227 state is the third: no `version` key at all, which is
    #: how a reader tells a row of the old meaning from one of the new.
    assert ATTENTIVE_FLIP_VERSION in row


def test_the_yaw_distribution_reaches_the_tick_summary_row():
    """ACT ONE on `tick_summary`, THROUGH THE REAL WALK.

    Not read off `PersonsStage.describe()` directly: a value read off a bare
    stage cannot say WHICH block of the dict it came from, and
    `tick.PerceptionTick.stage_counters` collects SCALARS ONLY from a dict
    called `counters` and drops (counting and logging) any nested dict. This
    drives the real walk and asserts the keys land at
    `stage_counters['persons']` on the row a reader already has.
    """
    from perception.tick import PerceptionTick

    d = _Drive()
    d.run(6.0, ATTENTIVE_YAW)

    tick = PerceptionTick(stages=list(d.rig.persons.stages()),
                          ledger=d.rig.store)
    counters = tick.stage_counters()
    assert "persons" in counters, counters
    persons = counters["persons"]

    assert YAW_DIST_KEYS <= set(persons), (
        f"the declared distribution keys are not on the row: {sorted(persons)}")
    assert "dropped" not in counters, (
        "a nested dict under `counters` would be dropped and counted here")
    assert all(isinstance(persons[k], int) for k in YAW_DIST_KEYS), (
        "the walk takes scalars only; a float band count would still pass but "
        "a count is an integer and says so")

    #: THE VALUES, BY DRIVING THE CALL, not merely the keys' presence: a key
    #: present and a key carrying its quantity are different claims.
    assert persons[YAW_DIST_N] > 0, (
        "six seconds of a face in frame must have tallied medians")
    assert sum(persons[k] for k in YAW_DIST_BUCKET_KEYS) == persons[YAW_DIST_N]
    #: `ATTENTIVE_YAW` 0.1 lands in the lowest band, so the distribution says
    #: where he was looking and is not a row of zeros.
    assert persons[YAW_DIST_BUCKET_KEYS[0]] == persons[YAW_DIST_N]

    #: And it is on the SUMMARY ROW, not only in the method.
    row = tick.summary_row()
    assert row["stage_counters"]["persons"][YAW_DIST_N] == persons[YAW_DIST_N]


def test_a_process_that_computed_no_median_publishes_absent_not_zero():
    """The distribution's own ABSENT. `yaw_n` 0 with every band 0 is a process
    that has computed no median -- nobody in frame, or every track below
    `ATTENTION_MIN_SAMPLES` -- and it is distinguishable from a frontal head's
    reading, which puts `yaw_n` at 1 or more with the count in the lowest
    band. The pair is the instrument; neither half alone can tell them apart.
    """
    from perception.tick import PerceptionTick

    empty = _Drive()                          # no faces at all
    empty.run(4.0, None)
    tick = PerceptionTick(stages=list(empty.rig.persons.stages()),
                          ledger=empty.rig.store)
    persons = tick.stage_counters()["persons"]
    assert persons[YAW_DIST_N] == 0
    assert all(persons[k] == 0 for k in YAW_DIST_BUCKET_KEYS)

    frontal = _Drive()
    frontal.run(4.0, 0.0)
    tick2 = PerceptionTick(stages=list(frontal.rig.persons.stages()),
                           ledger=frontal.rig.store)
    persons2 = tick2.stage_counters()["persons"]
    assert persons2[YAW_DIST_N] > 0
    assert persons2[YAW_DIST_BUCKET_KEYS[0]] == persons2[YAW_DIST_N]
    assert (persons[YAW_DIST_N], persons[YAW_DIST_BUCKET_KEYS[0]]) != (
        persons2[YAW_DIST_N], persons2[YAW_DIST_BUCKET_KEYS[0]])


def test_the_declared_keys_are_the_writers_own_in_both_directions():
    """The reader-and-writer-share-the-constant rule, for both new surfaces,
    asserted as EQUALITY so a key added, renamed or dropped in either place
    fails -- the `*_WRITES` round trip's shape for two surfaces that have no
    `Surface` entry of their own (the flip row is not in `SURFACES`, and the
    distribution lives one level down inside `stage_counters`).
    """
    import inspect

    from perception.people import PersonsStage, _yaw_dist_counters

    #: The flip row's detail, from the writer's real row.
    d = _Drive()
    d.run(6.0, AWAY_YAW)
    d.run(6.0, ATTENTIVE_YAW)
    event = d.model_events()[0]
    assert set(event.detail) == set(ATTENTIVE_FLIP_DETAIL_KEYS), (
        f"writer {sorted(event.detail)} against declared "
        f"{sorted(ATTENTIVE_FLIP_DETAIL_KEYS)}")

    #: The distribution's keys, from the writer's real helper.
    assert set(_yaw_dist_counters(d.rig.persons.tracker)) == set(YAW_DIST_KEYS)

    #: And the two spellings of a BAND agree, positionally. The bands are
    #: defined in `track.py` where the medians are born and declared in
    #: `row_keys.py` where the row is declared, which is the only form of the
    #: shared-constant rule an import boundary with no third module permits.
    assert len(YAW_BUCKET_NAMES) == len(YAW_DIST_BUCKET_KEYS)
    for name, key in zip(YAW_BUCKET_NAMES, YAW_DIST_BUCKET_KEYS, strict=True):
        assert key == f"yaw_{name}", (name, key)

    #: In the `counters` BLOCK, which is the part that travels to
    #: `stage_counters` -- not merely somewhere in `describe()`.
    src = inspect.getsource(PersonsStage.describe)
    block = src.split('"counters": {', 1)
    assert len(block) == 2, "describe() no longer has a counters block"
    assert "_yaw_dist_counters(self.tracker)" in block[1].split("},", 1)[0]
