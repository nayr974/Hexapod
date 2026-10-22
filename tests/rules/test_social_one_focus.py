"""TASK 242: one man, one focus, and the decision's own numbers on its row.

**THE FAULT, MEASURED (gx10-1, 2026-10-20; results 241 carries the queries).**
In an exchange of fifteen of Ryan's turns the head never left Follow and was
aimed at SOMEONE ELSE for a quarter of it: `who` was `id:Ryan` for 237.4 s of
337.5 (70.3 percent), Follow on another key for 86.2 s (`tr:257cc2` 41.9 s,
`tr:5de475` 25.8 s), and the contiguous absence from `id:Ryan` was 63.2 s with
two of his turns inside it. Frames were flowing, built for the wrong `who`.

Two causes, one per half of this file:

  * **the raise.** `focus_keys`' arm 3 raised EVERY present key to 1.0, so his
    `id:`, his `anon:` and an unembedded `tr:` track of his own face all held a
    level, and whichever duplicate handle was raised last was worth most now.
  * **the decision.** `best_focus` was `max` over `F` alone, so a duplicate
    handle with a fresher raise took the head off the named man.

**AND THE DECIDER'S OWN NUMBERS WERE ON NONE OF ITS ROWS**: `best_f` goes to
`openness_for` and to `render` and appeared on 0 of 16,582 `social.gaze_policy`
rows; `present`'s size on no row at all; `social.openness.why` was the literal
`focus` for every non-rest case, collapsing "nobody is here" and "somebody is
here and under the edge" into one word; and the four refusal counters behind an
absent look-aside were boot-wide with no row, so no past window had a delta.

**WHY THE ARMS COMPARE A BAND AND NOT A FLOAT.** The brief asks for the highest
rung "among tied keys", and exact ties are not the case: `focus_of` decays the
stored level from its own raise instant, so two keys raised by one turn never
sit at 1.0 together -- the live reading was `anon:450ed9` at 0.3268 against
`id:Ryan` at 0.3086, raise instants 33 s apart. The fixtures here therefore put
the duplicate handle's level STRICTLY ABOVE the named key's inside one band,
which is where a right rule and the pre-242 one part; a fixture with equal
levels would pass on the old code half the time (its `>` keeps the first key in
`present`'s order) and is the where-a-wrong-rule-and-a-right-one-agree fault.

Fixtures reach their state through production: levels by `Moment.note`, the
decision by `Moment.tick` with a recording relay, the rows by calling
`Brain._gaze_policy_row` / `_gaze_aside_row` themselves, and the aside window
through the real `GazeRelay.poll`.
"""

from __future__ import annotations

import random

import pytest
from brain.body.gaze_policy import (
    FOLLOW_ANY,
    Explore,
    Follow,
    GazePolicyDriver,
)
from brain.social import moment as moment_mod
from brain.social import rows
from brain.store import Store

from brain import row_keys

ID = "id:Ryan"
ANON = "anon:450ed9"
TRACK = "tr:257cc2"
#: His three handles in the order the live map held them. One man.
HANDLES = (ID, ANON, TRACK)
SEED = 7


class _Relay:
    """Records what `Moment.tick` pushed. `set_policy`'s real contract: True
    when it CHANGED, which is what the moment counts a `policy_set` on."""

    def __init__(self) -> None:
        self.pushed: list[object] = []

    def set_policy(self, policy, *, now=None):  # noqa: ANN001, ARG002
        changed = not self.pushed or self.pushed[-1] != policy
        self.pushed.append(policy)
        return changed


class _Store:
    """A store that takes rows and answers nothing, for the arms that are about
    the DECISION rather than the row. The row arms use a real `Store`."""

    def __init__(self) -> None:
        self.rows: list[dict] = []

    def get(self, *a, **k):  # noqa: ANN001, ANN002, ANN003, ARG002
        return None

    def set(self, *a, **k) -> None:  # noqa: ANN001, ANN002, ANN003, ARG002
        return None

    def append(self, _table, payload, **k):  # noqa: ANN001, ANN003, ARG002
        self.rows.append(dict(payload))
        return len(self.rows)


@pytest.fixture()
def clock():
    return [1000.0]


@pytest.fixture()
def moment(clock):
    relay = _Relay()
    m = moment_mod.Moment(_Store(), relay=relay,
                          clock=lambda: clock[0], wall=lambda: clock[0])
    m.relay = relay           # the arms read what was pushed
    return m


# ---- the raise: focus_keys ---------------------------------------------------


def test_A_TURN_RAISES_THE_id_KEY_AND_NOT_HIS_DUPLICATE_HANDLES() -> None:
    """Arm 2a. Every present-key ORDER gives the same one key, because the live
    fault was decided by order."""
    for present in ([ID, ANON, TRACK], [TRACK, ANON, ID], [ANON, ID, TRACK]):
        assert moment_mod.focus_keys(resolved=(), present=present) == [ID], present


def test_A_LONE_UNRESOLVED_TRACK_IS_STILL_RAISED_AND_SO_IS_A_ROOM_OF_STRANGERS() -> None:
    """224's case and the brief's own clause: with no `id:` key present, arm 3
    carries every present key exactly as before 242."""
    assert moment_mod.focus_keys(resolved=(), present=[TRACK]) == [TRACK]
    assert moment_mod.focus_keys(
        resolved=(), present=[TRACK, ANON]) == [TRACK, ANON]


def test_THE_RESOLVED_ARM_AND_THE_ONE_PERSON_ARM_ARE_UNTOUCHED() -> None:
    """Arms 1 and 2 come first and 2a must not have reached past them: the
    roster's own resolution still wins, and one present person is still that
    person whatever rung they are on."""
    assert moment_mod.focus_keys(resolved=(TRACK,), present=[ID, TRACK]) == [TRACK]
    assert moment_mod.focus_keys(resolved=(), present=[TRACK]) == [TRACK]


# ---- the decision: best_focus ------------------------------------------------


def _raise_in_order(moment, clock, order, *, gap_s=33.0, then_s=400.0):
    """Raise each key `gap_s` apart in `order`, then let them all decay.

    The gap is the live reading's own (two raises 33 s apart) and `then_s`
    leaves every level inside ONE band, which is the discriminating state: the
    last-raised key holds the highest `F`.
    """
    for who in order:
        moment.note(who, rows.FOCUS_RAISED_ADDRESSED)
        clock[0] += gap_s
    clock[0] += then_s


@pytest.mark.parametrize("order", [
    (ID, ANON, TRACK), (TRACK, ANON, ID), (ANON, TRACK, ID),
    (TRACK, ID, ANON), (ANON, ID, TRACK), (ID, TRACK, ANON),
])
def test_THE_DECISION_FOLLOWS_THE_id_KEY_IN_EVERY_RAISE_ORDER(moment, clock, order) -> None:
    """**THE HEADLINE ARM.** All six orders of his three handles, and the one
    the robot attends to is always the named man.

    The fixture asserts the state it is about before it asserts the outcome: all
    three levels in one band, and the LAST raised strictly the highest -- so a
    rule that read `F` alone would answer `order[-1]` and only a rung
    preference answers `id:`.
    """
    _raise_in_order(moment, clock, order)
    levels = {who: moment.focus_of(who) for who in HANDLES}
    bands = {moment_mod.band(f) for f in levels.values()}
    assert len(bands) == 1, (levels, bands, "the fixture left the one band")
    assert max(levels, key=lambda w: levels[w]) == order[-1], levels
    assert moment.best_focus(list(HANDLES))[0] == ID, levels
    #: and in every PRESENT order too, because the pre-242 `>` kept the first
    #: key in `present`'s order on an exact tie and a reader could mistake
    #: this arm for one about that.
    assert moment.best_focus(list(reversed(HANDLES)))[0] == ID, levels


def test_AN_ENGAGED_STRANGER_STILL_OUTRANKS_A_FORGOTTEN_NAMED_KEY(moment, clock) -> None:
    """**BAND BEFORE RUNG, AND THIS IS WHY THAT ORDER IS NOT A DETAIL.** A
    rung-dominant rule would pin the head on a named person the robot had not
    spoken to in twenty minutes while somebody else was talking to it -- the
    same fault with the sign flipped. The bands are what a consumer acts on, so
    they come first and the rung decides inside one."""
    moment.note(ID, rows.FOCUS_RAISED_ADDRESSED)
    clock[0] += 900.0                      # his level decays out of trailing
    moment.note(ANON, rows.FOCUS_RAISED_ADDRESSED)
    assert moment_mod.band(moment.focus_of(ID)) == rows.FOCUS_BAND_SILENT
    assert moment_mod.band(moment.focus_of(ANON)) == rows.FOCUS_BAND_HIGH
    assert moment.best_focus([ID, ANON])[0] == ANON


def test_AN_EMPTY_ROSTER_AND_A_ROSTER_WITH_NO_LEVELS_BOTH_READ_None(moment) -> None:
    """`describe()`'s `best_who` block names None as the reading that says the
    ROSTER was empty rather than the levels, so the new comparison must not have
    made every present key a candidate: a seed below zero would have."""
    assert moment.best_focus([]) == (None, 0.0)
    assert moment.best_focus([TRACK, ID]) == (None, 0.0)


def test_AN_UNRECOGNISED_KEY_LOSES_A_BAND_TO_A_RECOGNISED_ONE(moment, clock) -> None:
    """`key_rung` returns -1 rather than raising, and -1 is weaker than every
    real rung: a key this ladder cannot read must not win by being unreadable."""
    moment.note("speaker_1", rows.FOCUS_RAISED_ADDRESSED)
    clock[0] += 33.0
    moment.note(ID, rows.FOCUS_RAISED_ADDRESSED)
    clock[0] += 400.0
    assert moment_mod.band(moment.focus_of("speaker_1")) == moment_mod.band(
        moment.focus_of(ID))
    assert moment.best_focus(["speaker_1", ID])[0] == ID


# ---- the reverse-apply: the live defect, on the pre-242 code -----------------


def test_THE_PRE_242_DECISION_FOLLOWS_THE_LAST_RAISED_HANDLE(moment, clock, monkeypatch) -> None:
    """**THE DEFECT REPRODUCED, not a mutant of the fix.** The pre-242
    `best_focus` body, restored verbatim: `max` over `F` with a strict `>`.
    On the SAME fixture the three arms above pass on, it follows `anon:450ed9`
    -- Ryan's own face under a duplicate handle -- which is the 25.5 percent of
    an exchange gx10-1 measured the head aimed elsewhere.
    """
    def pre_242(self, present, now=None):            # noqa: ANN001, ANN202
        best = (None, 0.0)
        for who in present:
            f = self.focus_of(who, now)
            if f > best[1]:
                best = (who, f)
        return best

    _raise_in_order(moment, clock, (ID, TRACK, ANON))
    monkeypatch.setattr(moment_mod.Moment, "best_focus", pre_242)
    assert moment.best_focus(list(HANDLES))[0] == ANON, "the defect did not reproduce"


# ---- the prune ---------------------------------------------------------------


def test_THE_PRUNE_FORGETS_A_KEY_THAT_IS_GONE_AND_SPENT(moment, clock) -> None:
    """A map that only ever grew is why 124 keys stood for one man. The bound is
    a LEVEL (`FOCUS_TRAILING_F`, the lowest any consumer acts on), which from a
    1.0 raise is 814.1 s -- two half-lives, so the brief's "longer than the
    focus half-life" is met without a second constant."""
    moment.note(TRACK, rows.FOCUS_RAISED_ADDRESSED)
    clock[0] += moment_mod.hold_window_s(1.0) + 1.0
    assert moment.focus_of(TRACK) < rows.FOCUS_TRAILING_F
    assert moment.prune_focus([]) == 1
    assert TRACK not in moment._focus
    assert TRACK not in moment._bands
    assert moment.focus_pruned == 1


def test_THE_PRUNE_KEEPS_A_PRESENT_PERSON_WHATEVER_THEIR_LEVEL(moment, clock) -> None:
    """"Gone AND spent" is a conjunction and neither half is redundant: a person
    standing in the room is allowed to decay to silence and come back on their
    next word, and dropping them would cost them their history mid-room."""
    moment.note(ID, rows.FOCUS_RAISED_ADDRESSED)
    clock[0] += moment_mod.hold_window_s(1.0) + 1.0
    assert moment.focus_of(ID) < rows.FOCUS_TRAILING_F
    assert moment.prune_focus([ID]) == 0
    assert ID in moment._focus


def test_THE_PRUNE_KEEPS_AN_ABSENT_KEY_THAT_IS_STILL_WORTH_SOMETHING(moment, clock) -> None:
    """The other half of the conjunction. A key that left the roster a minute
    ago still holds a level `render` would act on, and a person who steps out of
    frame for a breath has not been forgotten."""
    moment.note(ANON, rows.FOCUS_RAISED_ADDRESSED)
    clock[0] += 60.0
    assert moment.focus_of(ANON) >= rows.FOCUS_TRAILING_F
    assert moment.prune_focus([]) == 0
    assert ANON in moment._focus


def test_THE_TICK_PRUNES_AND_THE_DECISION_IS_UNCHANGED_BY_IT(moment, clock) -> None:
    """The prune runs inside the real `tick`, and it cannot change a decision:
    every key it drops is absent from `present` and under every edge."""
    for who in HANDLES:
        moment.note(who, rows.FOCUS_RAISED_ADDRESSED)
    clock[0] += moment_mod.hold_window_s(1.0) + 1.0
    moment.note(ID, rows.FOCUS_RAISED_ADDRESSED)
    moment.tick(present=[ID])
    assert set(moment._focus) == {ID}, "the two spent handles survived the tick"
    assert moment.focus_pruned == 2
    assert moment.best_focus([ID])[0] == ID


# ---- the openness row's `why` ------------------------------------------------


def _why_rows(store):
    return [r["json"]["why"] for r in store.rows
            if r["json"].get("event") == rows.OPENNESS_ROW]


def test_NOBODY_PRESENT_AND_BELOW_THE_EDGE_ARE_TWO_WORDS(moment, clock) -> None:
    """They were one word on every non-rest row, and they are the two readings
    somebody asking why the robot was not engaged actually needs told apart: an
    empty room, and a man in the room it is not attending to."""
    moment.note(ID, rows.FOCUS_RAISED_ADDRESSED)
    moment.tick(present=[ID])                      # -> engaged, why focus
    assert _why_rows(moment._store)[-1] == rows.OPENNESS_WHY_FOCUS
    clock[0] += 900.0                              # he is here and spent
    moment.tick(present=[ID])
    assert _why_rows(moment._store)[-1] == rows.OPENNESS_WHY_BELOW_EDGE
    moment.note(ID, rows.FOCUS_RAISED_ADDRESSED)
    moment.tick(present=[ID])                      # engaged again
    clock[0] += 900.0
    moment.tick(present=[])                        # the room empties
    assert _why_rows(moment._store)[-1] == rows.OPENNESS_WHY_NOBODY_PRESENT


def test_EVERY_WHY_THE_TICK_CAN_WRITE_IS_IN_THE_DECLARED_VOCABULARY(moment, clock) -> None:
    """`MIGRATION_DIRECTIONS`' rule: a producer cannot add a sixth word in
    silence. Driven over the states a tick can reach rather than asserted from
    the constant, so the declaration answers for the writer."""
    seen = set()
    moment.note(ID, rows.FOCUS_RAISED_ADDRESSED)
    for present in ([ID], [], [ID], []):
        moment.tick(present=present)
        clock[0] += 900.0
        moment.tick(present=present)
        seen.update(_why_rows(moment._store))
    assert seen, "no openness row was written"
    assert seen <= rows.OPENNESS_WHYS, seen - rows.OPENNESS_WHYS


# ---- the decision's numbers on the gaze rows --------------------------------


def _owner(store, moment=None):
    """`test_social_gaze_policy.py:453`'s stub owner, plus the real
    `_gaze_decision` BOUND to it -- so the arm drives `Brain`'s own method and
    not a double of it, which is where the invented-shape fault lives."""
    from brain.app import Brain

    class _Owner:
        pass

    owner = _Owner()
    owner.store = store
    owner.social_moment = moment
    owner._gaze_decision = lambda: Brain._gaze_decision(owner)
    return owner


def test_A_POLICY_ROW_CARRIES_THE_NUMBERS_THAT_DECIDED_IT(tmp_path, clock) -> None:
    """Built by calling the writer, with a REAL `Moment` behind it, because the
    fields come from the decider and a hand-made dict would be the invented-shape
    fault in the arm written to stop it."""
    from brain.app import Brain

    with Store.open(tmp_path / "hexapod.db") as store:
        m = moment_mod.Moment(_Store(), relay=_Relay(),
                              clock=lambda: clock[0], wall=lambda: clock[0])
        m.note(ID, rows.FOCUS_RAISED_ADDRESSED)
        m.tick(present=[ID, TRACK])
        owner = _owner(store, m)
        Brain._gaze_policy_row(owner, Follow(ID), Explore(), clock[0])
        Brain._gaze_aside_row(owner, 1.2, -17.5, clock[0])
        written = [r["json"] for r in store.query(
            "ledger", where={"source": rows.SOURCE}, order="id")]

    assert [r["policy"] for r in written] == ["follow", "aside"]
    for row in written:
        assert row[rows.GAZE_POLICY_BEST_WHO] == ID
        assert row[rows.GAZE_POLICY_BEST_F] == pytest.approx(1.0)
        assert row[rows.GAZE_POLICY_BEST_BAND] == rows.FOCUS_BAND_HIGH
        #: THE SIZE, and it is 2: his key and the duplicate handle beside it.
        #: This is the denominator the 124-key reading needed.
        assert row[rows.GAZE_POLICY_PRESENT_N] == 2
        assert set(row) <= rows.GAZE_POLICY_KEYS, set(row) - rows.GAZE_POLICY_KEYS


def test_THE_ASIDE_ROWS_bearing_deg_IS_DECLARED_AND_THE_ARM_DRIVES_THAT_WRITER(tmp_path) -> None:
    """**`bearing_deg` SAT UNDECLARED FROM TASK 226 UNTIL 242.** The round-trip
    arm in `test_social_gaze_policy.py` is a CONTAINMENT and drives only
    `_gaze_policy_row`, so an undeclared key on a row kind it never produces was
    invisible in both directions. This is the arm that drives the aside writer.
    """
    from brain.app import Brain

    with Store.open(tmp_path / "hexapod.db") as store:
        Brain._gaze_aside_row(_owner(store), 1.2, -17.5, 0.0)
        row = store.query("ledger", where={"source": rows.SOURCE},
                          order="id")[0]["json"]
    assert row["bearing_deg"] == -17.5
    assert set(row) <= rows.GAZE_POLICY_KEYS, set(row) - rows.GAZE_POLICY_KEYS


def test_A_ROW_WRITTEN_WITH_NO_DECIDER_CARRIES_NO_FIELDS_RATHER_THAN_ZEROS(tmp_path) -> None:
    """The 2026-10-14 `rest_factor` lesson: a safe default can never report
    ABSENT, and `best_f: 0.0` beside `policy: follow` would read as a decision
    taken at zero focus rather than as a row written with no decider in the
    process. With `BRAIN_SOCIAL_MOMENT=0` there is none."""
    from brain.app import Brain

    with Store.open(tmp_path / "hexapod.db") as store:
        Brain._gaze_policy_row(_owner(store, None), Explore(), FOLLOW_ANY, 0.0)
        row = store.query("ledger", where={"source": rows.SOURCE},
                          order="id")[0]["json"]
    assert rows.GAZE_POLICY_BEST_F not in row
    assert rows.GAZE_POLICY_PRESENT_N not in row


# ---- the aside counters' window ----------------------------------------------


def test_THE_ASIDE_WINDOW_ROW_CARRIES_EVERY_DECLARED_KEY_AND_NO_OTHER() -> None:
    """EQUALITY against `GAZE_ASIDES_WRITES`, which is what
    `GAZE_POLICY_KEYS` could not be: a writer that drops one fails here too."""
    from brain.body.gaze_relay import AsideWindow

    w = AsideWindow(rows.ASIDE_WINDOW_S)
    counts = dict.fromkeys(row_keys.GAZE_ASIDES_FIELDS, 0)
    assert w.tick(0.0, counts) is None, "the first poll is the baseline"
    counts[row_keys.GAZE_ASIDES_TAKEN] = 3
    counts[row_keys.GAZE_ASIDES_NO_BAND] = 7
    assert w.tick(10.0, counts) is None, "the window closed early"
    row = w.tick(rows.ASIDE_WINDOW_S + 1.0, counts)
    assert row is not None
    assert set(row) == row_keys.GAZE_ASIDES_WRITES, (
        set(row) ^ row_keys.GAZE_ASIDES_WRITES)
    assert row[row_keys.GAZE_ASIDES_TAKEN] == 3
    assert row[row_keys.GAZE_ASIDES_NO_BAND] == 7
    assert row[row_keys.GAZE_ASIDES_TOTAL] == 3
    assert row[row_keys.GAZE_ASIDES_WINDOWS] == 1
    #: THE MEASURED LENGTH, not the nominal one: a relay whose poll loop
    #: stalled closes a long window and a reader who assumed the nominal would
    #: divide by the wrong number.
    assert row[row_keys.GAZE_ASIDES_FOR_S] == pytest.approx(rows.ASIDE_WINDOW_S + 1.0)
    assert row[row_keys.GAZE_ASIDES_WINDOW_S] == pytest.approx(rows.ASIDE_WINDOW_S)


def test_A_QUIET_WINDOW_WRITES_A_ROW_OF_ZEROS_AND_AN_ABSENT_ROW_IS_A_DEAD_WRITER() -> None:
    """**PERIODIC AND UNCONDITIONAL, the opposite rule to `body.gaze_drop`'s.**
    Five zeros and NO row must not read alike: an on-change rule here would make
    "the head had no reason to look away" and "the instrument stopped" the same
    silence, which is the free zero this project keeps paying for."""
    from brain.body.gaze_relay import AsideWindow

    w = AsideWindow(rows.ASIDE_WINDOW_S)
    counts = dict.fromkeys(row_keys.GAZE_ASIDES_FIELDS, 0)
    w.tick(0.0, counts)
    row = w.tick(rows.ASIDE_WINDOW_S, counts)
    assert row is not None, "a quiet window wrote nothing"
    assert all(row[f] == 0 for f in row_keys.GAZE_ASIDES_FIELDS)


def test_A_COUNTER_THAT_RESET_RE_BASELINES_AND_IS_COUNTED() -> None:
    """`GazeRelay.policy` can be replaced wholesale, which starts a fresh
    `DriverCounts` at zero; a watcher that did not notice would read every delta
    negative for the rest of the process. `DropWatch`'s own case."""
    from brain.body.gaze_relay import AsideWindow

    w = AsideWindow(rows.ASIDE_WINDOW_S)
    counts = dict.fromkeys(row_keys.GAZE_ASIDES_FIELDS, 0)
    counts[row_keys.GAZE_ASIDES_TAKEN] = 9
    w.tick(0.0, counts)
    counts[row_keys.GAZE_ASIDES_TAKEN] = 0            # the driver was replaced
    assert w.tick(rows.ASIDE_WINDOW_S + 1.0, counts) is None
    assert w.resets == 1
    assert w.windows == 0, "a reset is not a window"


def test_THE_RELAY_WRITES_THE_WINDOW_ROW_THROUGH_ITS_OWN_POLL(tmp_path) -> None:
    """Driven through the real `poll`, because the window's cadence is the
    poll's and a class driven alone says nothing about whether anything ticks
    it -- `box_census.sh`'s tested-instrument-with-no-caller shape."""
    from brain.body.gaze_relay import GazeRelay

    written: list[dict] = []
    clock = [100.0]
    relay = GazeRelay(None, path=tmp_path / "gaze.json",
                      clock=lambda: clock[0], ledger=written.append,
                      aside_window_s=rows.ASIDE_WINDOW_S,
                      policy=GazePolicyDriver(FOLLOW_ANY, rng=random.Random(SEED)))
    relay.poll()
    relay.policy.counts.asides += 2
    relay.policy.counts.asides_deferred += 5
    clock[0] += rows.ASIDE_WINDOW_S + 1.0
    relay.poll()
    asides = [r for r in written
              if r["event"] == row_keys.BODY_GAZE_ASIDES_EVENT]
    assert len(asides) == 1, written
    assert asides[0][row_keys.GAZE_ASIDES_TAKEN] == 2
    assert asides[0][row_keys.GAZE_ASIDES_DEFERRED] == 5
    assert relay.asides.rows == 1


def test_A_RELAY_WITH_NO_WINDOW_LENGTH_IS_INERT_AND_SAYS_SO(tmp_path) -> None:
    """None means no window and no row, so a brain built without the social
    layer behaves exactly as it did before 242 -- `self.ledger`'s own
    arrangement. And `/health` reads `null`, which says INERT rather than
    quiet."""
    from brain.body.gaze_relay import GazeRelay

    written: list[dict] = []
    relay = GazeRelay(None, path=tmp_path / "gaze.json", clock=lambda: 0.0,
                      ledger=written.append,
                      policy=GazePolicyDriver(FOLLOW_ANY, rng=random.Random(SEED)))
    assert relay.asides is None
    relay.poll()
    assert not [r for r in written
                if r["event"] == row_keys.BODY_GAZE_ASIDES_EVENT]
    assert relay.snapshot(now=0.0)["reaching"]["asides"] is None


def test_A_LEDGER_THAT_RAISES_NEVER_STOPS_THE_POLL(tmp_path) -> None:
    """`_drop_watch`'s rule verbatim: an instrument that could stop the relay
    would be a worse fault than the one it records, and the failure is a number
    a census can read rather than a line below ERROR."""
    from brain.body.gaze_relay import GazeRelay

    def boom(_row):  # noqa: ANN001, ANN202
        raise RuntimeError("no")

    clock = [0.0]
    relay = GazeRelay(None, path=tmp_path / "gaze.json",
                      clock=lambda: clock[0], ledger=boom,
                      aside_window_s=rows.ASIDE_WINDOW_S,
                      policy=GazePolicyDriver(FOLLOW_ANY, rng=random.Random(SEED)))
    relay.poll()
    clock[0] += rows.ASIDE_WINDOW_S + 1.0
    relay.poll()                               # must not raise
    assert relay.asides.errors == 1
    assert relay.asides.rows == 0
    assert "RuntimeError" in (relay.asides.last_error or "")


# ---- the window's own length -------------------------------------------------


def test_THE_WINDOW_IS_DERIVED_FROM_THE_ASIDE_BAND_AND_NEVER_TYPED() -> None:
    """Deviation 1's rule: the aside bands are Ryan's and are not restated, so
    moving them moves the window with them. And the window must be long enough
    that a zero MEANS something -- several asides due at the slow end of the
    engaged band."""
    assert rows.ASIDE_WINDOW_S == rows.GLANCE_ASIDE_HIGH_S[1] * rows.ASIDE_WINDOW_PERIODS
    assert rows.ASIDE_WINDOW_PERIODS >= 4.0, "a zero in this window says little"


# ---- the caller, end to end --------------------------------------------------


def test_HIS_TURN_THROUGH_THE_REAL_RAISE_PATH_RENDERS_FOLLOW_ON_HIS_KEY(clock) -> None:
    """**THE CALLER, NOT THE HELPER.** `focus_keys` is a pure function and the
    arms above drive it directly; this drives `MomentTask._raise_focus`, which
    is the one production caller, with its own `resolved=()`, followed by the
    real `Moment.tick`. A fix's test drives the consumer that motivated the fix
    (2026-10-13's agenda_ref lesson): the helper's own round trip agreed with
    the helper before 242 as readily as after.

    The conversation block is `to_robot` -- the state `_raise_focus` raises on
    -- and `present` holds his three handles, which is the live roster of the
    exchange gx10-1 measured.
    """
    relay = _Relay()
    moment = moment_mod.Moment(_Store(), relay=relay,
                               clock=lambda: clock[0], wall=lambda: clock[0])
    task = moment_mod.MomentTask(_Store(), moment, clock=lambda: clock[0])
    conversation = {"state": rows.CONVERSATION_TO_ROBOT,
                    "since_last_turn_end_s": 0.0}
    raised = task._raise_focus(conversation, list(HANDLES))
    assert raised == 1, (raised, "the raise reached more than the named key")
    assert moment.focus_of(ID) == 1.0
    assert moment.focus_of(ANON) == 0.0, "a duplicate handle took a level"
    assert moment.focus_of(TRACK) == 0.0, "a duplicate handle took a level"
    moment.tick(present=list(HANDLES))
    assert relay.pushed[-1] == Follow(who=ID), relay.pushed
    assert moment.openness == rows.OPENNESS_ENGAGED


def test_A_ROOM_WITH_NO_NAMED_PERSON_STILL_RAISES_EVERY_KEY_THROUGH_THE_CALLER(clock) -> None:
    """224's case through the same caller: no `id:` key present, so arm 3
    carries both strangers exactly as before 242 and neither is guessed at."""
    moment = moment_mod.Moment(_Store(), relay=_Relay(),
                               clock=lambda: clock[0], wall=lambda: clock[0])
    task = moment_mod.MomentTask(_Store(), moment, clock=lambda: clock[0])
    raised = task._raise_focus({"state": rows.CONVERSATION_TO_ROBOT,
                                "since_last_turn_end_s": 0.0}, [ANON, TRACK])
    assert raised == 2
    assert moment.focus_of(ANON) == 1.0
    assert moment.focus_of(TRACK) == 1.0
