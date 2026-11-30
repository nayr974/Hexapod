"""338: the growth need has something to read.

`docs/architecture/personality.md` 5.2 (needs), rule 103. The production call
handed `drives.levels` `growth_timestamps=()` with the comment "curiosities and
goals are task 15's faculties", so `competence_level` took its missing-ledger
branch on every tick the robot has ever run and "the most starved need colours
which candidates win" has never had a growth reading to colour with. Both
faculties are built: 6.1's goals stamp `last_progressed` on every real step and
a resolved curiosity stamps `resolved_at`.

EVERY ARM NAMES THE MUTATION IT REDS ON, and every one of them was seen to fail
on the pre-338 tree (a detached checkout of `411fb46d`, the commit this landed
on) before it was written green here. No worktree root is spelled: a path only
one tree holds is the literal `tests/test_no_worktree_root_is_spelled.py`
refuses, and it refused this docstring first.

`competence_level` ITSELF IS UNTOUCHED and so is its rule ("a MISSING growth
ledger must not fake a mid need"): `test_the_empty_read_is_byte_identical_to_the_pre_338_call`
is the arm that proves the rule survived, and it compares a serialised dict so
a 0.0 that became a 0.0000001 fails.
"""

from __future__ import annotations

import datetime as _dt
import json
from zoneinfo import ZoneInfo

import pytest
from brain.mind_loop import residents
from brain.mind_loop.loop import MindConfig, MindLoop
from brain.store import Store
from mind.common import epoch, iso, read_state

from mind import drives, goals, mood

TZ = ZoneInfo("America/Vancouver")


def at(hour: int, minute: int = 0, *, day: int = 7) -> float:
    return _dt.datetime(2026, 9, day, hour, minute, tzinfo=TZ).timestamp()


NOON = at(12)
DAY = 86400.0
#: Rule 103's ramp: `COMPETENCE_FULL_DAYS` days of no progress is the ceiling.
#: Derived from the constant rather than typed, so a retune moves the test with
#: the code instead of leaving a date literal behind as a fuse.
CEILING_DAYS = drives.COMPETENCE_FULL_DAYS


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as handle:
        yield handle


def _goal(progressed_at: float | None, *, status: str = goals.ACTIVE,
          title: str = "learn the kalimba") -> dict:
    """One goal row as `mind.goals` writes it: the stamp is ISO, not epoch."""
    row = {"id": goals.goal_id(title), "title": title, "status": status,
           "created": iso(NOON - 30 * DAY), "progress": 0.2}
    if progressed_at is not None:
        row["last_progressed"] = iso(progressed_at)
    return row


def _write_goals(store, *, items=(), archived=()) -> None:
    """`state.mind.goals` through the faculty's OWN writer.

    Not a hand-built dict: `goals.save` re-picks the focus and re-renders the
    line, and a row this file shaped itself would be a second spelling of the
    row the need reads in production.
    """
    state = goals.load(store)
    state["goals"] = list(items)
    state["archived"] = list(archived)
    goals.save(store, state, now=NOON)


def _resolve_curiosity(store, resolved_at: float, *, slug_: str = "why-crows") -> None:
    """One `curiosity.<slug>` state row with `resolved_at` as ISO.

    ISO because both live writers write `iso(now)` (`mind/curiosity.py:463`,
    `brain/mind_loop/inner_life.py:1324`); the one legacy float row on gx10-1 is
    covered by `test_a_float_resolved_at_is_read_as_well_as_an_ISO_one`.
    """
    store.set("state", f"curiosity.{slug_}",
              {"json": {"question": "why do crows gather at dusk?",
                        "status": "resolved", "resolved_at": iso(resolved_at)}},
              writer="test")


def _pre_338_levels(store, now: float) -> dict[str, float]:
    """`drives.tick`'s body as it stood at `411fb46d`, growth tuple and all.

    Spelled out here rather than imported, because the thing under test is that
    the production call stopped passing the empty tuple -- a helper in the
    source that still did it would be the same bug wearing a test's name.
    """
    mood_state = read_state(store, "mind.mood") or {}
    return drives.levels(
        now,
        samples=drives.read_presence_samples(store, now),
        last_exchange_ts=drives.read_last_exchange_ts(store),
        last_engaged_at=epoch(mood_state.get("last_engaged_at")),
        growth_timestamps=(),
    )


# ------------------------------------------------- the stamps reach the level


def test_a_goal_progressed_an_hour_ago_reads_near_zero_where_the_empty_tuple_read_the_floor(store):
    """The brief's first arm, and the whole subject of 338.

    MUTATION IT REDS ON: restore `growth_timestamps=()` in `drives.tick` (the
    pre-338 line). The level then reads rule 103's missing-ledger 0.0 with a
    goal stepped an hour ago sitting in the store, which is the state the robot
    has been in since the goals faculty landed.

    The assertion is a PAIR and not one number: `competence` near zero is also
    what the empty tuple returns, so the arm would pass on the pre-338 code if
    it stopped at "near zero". What separates them is `newest_at` -- a reading
    against an absence -- so the level is asserted beside the trio that says
    the level was MEASURED.
    """
    _write_goals(store, items=[_goal(NOON - 3600)])

    growth = drives.read_growth(store)
    assert growth.goals == 1, growth
    assert growth.newest_at == pytest.approx(NOON - 3600, abs=1.0)

    out = drives.tick(store, NOON)
    #: An hour over a 1.5-day ramp: 0.0278, which is NEAR zero and not zero.
    assert out["competence"] == pytest.approx((3600 / DAY) / CEILING_DAYS, abs=1e-6)
    #: And the missing-ledger reading, so the two are told apart by a number
    #: and not by a story about them.
    assert _pre_338_levels(store, NOON)["competence"] == 0.0


def test_a_goal_progressed_four_days_ago_reads_the_ceiling(store):
    """The brief's second arm: past `COMPETENCE_FULL_DAYS`, the level clamps.

    MUTATION IT REDS ON: the same restored empty tuple -- four days of no
    progress reads 0.0, the identical number an hour of progress reads, which
    is the collapse 338 exists to undo. It also reds if `read_growth` returned
    the stamps as the ISO STRINGS the row holds: `competence_level` filters
    `None` and then takes `max`, so a string would raise on the subtraction and
    the swallowed exception would hand the level back its empty branch.
    """
    _write_goals(store, items=[_goal(NOON - 4 * DAY)])

    out = drives.tick(store, NOON)
    assert out["competence"] == 1.0
    assert _pre_338_levels(store, NOON)["competence"] == 0.0


def test_a_curiosity_resolved_yesterday_with_no_goals_counts(store):
    """The brief's third arm: the OTHER source, alone.

    MUTATION IT REDS ON: drop the curiosity half of `read_growth` and read only
    the goals row. A box with no goals yet -- which is gx10-1 on 2026-10-30,
    `state.mind.goals` holding `goals: []` after its 2026-10-29 pass minted
    none -- would then read the missing-ledger 0.0 while 46 resolved questions
    sat in the store.
    """
    _resolve_curiosity(store, NOON - DAY)

    growth = drives.read_growth(store)
    assert (growth.goals, growth.curiosities) == (0, 1), growth
    assert drives.tick(store, NOON)["competence"] == pytest.approx(1 / CEILING_DAYS)
    assert _pre_338_levels(store, NOON)["competence"] == 0.0


def test_a_float_resolved_at_is_read_as_well_as_an_ISO_one(store):
    """gx10-1's live store carries `resolved_at` as a float on ONE row of 46.

    Results 262's 7.2 part and `inner_life.py:1304`'s own comment: the type was
    unified on `iso(now)` and the single float row was left unrepaired on cost.
    So the reader has to take both, and `common.epoch` is the line it crosses.

    MUTATION IT REDS ON: read the stamp with `as_float` (which returns 0.0 for
    an ISO string) or with a bare `float()` (which raises on one). Either way
    the mixed store reads one of its two forms as nothing.
    """
    store.set("state", "curiosity.float-row",
              {"json": {"status": "resolved", "resolved_at": NOON - 2 * DAY}},
              writer="test")
    _resolve_curiosity(store, NOON - 5 * DAY, slug_="iso-row")

    growth = drives.read_growth(store)
    assert growth.curiosities == 2, growth
    #: The NEWEST of the two, which is the float one -- so a reader that
    #: dropped floats would read five days instead of two.
    assert growth.newest_at == pytest.approx(NOON - 2 * DAY, abs=1.0)


def test_every_status_counts_and_both_members_of_the_row_are_read(store):
    """"active, paused AND done alike, because progress is progress".

    MUTATION IT REDS ON: filter `read_growth` to `goals.OPEN_STATUSES`, or read
    `ITEMS_MEMBER` without `ARCHIVE_MEMBER`. `goals.archive_closed` moves every
    done and abandoned goal out of `goals[]` into `archived[]`, so a reader of
    the first member alone loses the whole history of finished work -- and a
    goal that was finished was still worked on.
    """
    _write_goals(
        store,
        items=[_goal(NOON - 10 * DAY, title="a"),
               _goal(NOON - 9 * DAY, status=goals.PAUSED, title="b")],
        archived=[_goal(NOON - 2 * DAY, status=goals.DONE, title="c"),
                  _goal(NOON - 8 * DAY, status=goals.ABANDONED, title="d")],
    )

    growth = drives.read_growth(store)
    assert growth.goals == 4, growth
    #: The DONE goal in the archive is the newest, so it is the one the level
    #: is computed from -- the arm the status filter would have dropped.
    assert growth.newest_at == pytest.approx(NOON - 2 * DAY, abs=1.0)


def test_a_goal_with_no_progress_stamp_contributes_nothing_and_says_so(store):
    """A minted goal nobody has worked on is not progress.

    MUTATION IT REDS ON: fall back to `created` when `last_progressed` is
    absent, which is what `goals.days_stale` does for its own question
    (`goals.py:398`) and which here would make MINTING a goal read as working
    on it -- a need that discharges itself by naming a want.

    AND the count reds too, which is the point of counting stamps rather than
    rows: `goals: 1` beside `newest_at: None` would be a denominator claiming a
    reading it does not have.
    """
    _write_goals(store, items=[_goal(None)])

    growth = drives.read_growth(store)
    assert (growth.goals, growth.newest_at) == (0, None), growth
    assert drives.tick(store, NOON)["competence"] == 0.0


# --------------------------------------- the missing-ledger rule, still intact


def test_the_empty_read_is_byte_identical_to_the_pre_338_call(store):
    """**THE ARM THAT PROVES RULE 103 SURVIVED 338.**

    "a MISSING growth ledger must not fake a mid need": with no goals and no
    resolved curiosity the robot must read EXACTLY what it read before 338.
    Compared as serialised JSON, so a 0.0 that became 1e-9 fails and a key that
    appeared fails too.

    THE OTHER TWO LEVELS ARE SEEDED NON-ZERO ON PURPOSE. Against a cold store
    all three levels are 0.0 and the comparison would be three zeros agreeing
    with three zeros -- a green that means nothing. A presence sample and a
    `last_engaged_at` make `social` and `restless` real numbers, so the
    identity is asserted over a vector that is actually moving.

    MUTATION IT REDS ON: have `read_growth` hand back `now` (or a goal's
    `created`, or a 0.0) when it finds nothing. The level then reads 0.0 or the
    ceiling for a reason that was never measured, which is the fake mid need
    rule 103 names.
    """
    #: 10:00 local, OUTSIDE `quiet_hours`' 23..8 window: inside it the
    #: interval is dropped and `social` reads 0.0, which would make the
    #: control below assert nothing. Asserted, not assumed, by the `> 0`.
    store.append("ledger", {"source": "perception",
                            #: BRIEF 705: the sample carries its event, the read's key.
                            "json": {"event": drives.PRESENCE_SAMPLE_EVENT,
                                     "ts": NOON - 2 * 3600, "present": False}},
                 writer="test")
    mood.tick(store, NOON - 4 * 3600, inputs=mood.MoodInputs(present=()))

    growth = drives.read_growth(store)
    assert growth == drives.GrowthSources(), growth

    pre = _pre_338_levels(store, NOON)
    out = drives.tick(store, NOON)
    #: The control: the vector is not three zeros, so the identity below is
    #: over quantities that move.
    assert pre["social"] > 0 and pre["restless"] > 0, pre
    assert json.dumps(out, sort_keys=True) == json.dumps(pre, sort_keys=True)


def test_competence_level_itself_is_unchanged(store):
    """338 moved the CALLER, not the function. Rule 103's three readings.

    MUTATION IT REDS ON: any edit to `competence_level` -- the 0.5 the port's
    spec 03 line 94 recorded as the fix, or dropping the `None` filter.
    """
    assert drives.competence_level([], NOON) == 0.0
    assert drives.competence_level([None], NOON) == 0.0
    assert drives.competence_level([NOON - CEILING_DAYS * DAY], NOON) == 1.0


# ------------------------------------------------- the trio on the two rows


def test_the_drives_row_carries_growth_sources_with_the_counts(store):
    """`state.mind.drives`, which `residents.drives_tick` writes.

    MUTATION IT REDS ON: drop `"growth_sources": growth.as_row()` from the row
    literal. The level is then on the row with nothing saying whether it was
    measured, which is the state every `mind.drives` row the robot has written
    is in.
    """
    _write_goals(store, items=[_goal(NOON - 3600)])
    _resolve_curiosity(store, NOON - 2 * DAY)

    row = residents.drives_tick(store, NOON)
    assert row["growth_sources"] == {"goals": 1, "curiosities": 1,
                                     "newest_at": iso(NOON - 3600)}
    #: The row's own level, from the same read -- the pair is one reading.
    assert row["levels"]["competence"] == pytest.approx(
        (3600 / DAY) / CEILING_DAYS, abs=1e-6)
    assert read_state(store, residents.DRIVES_STATE)["growth_sources"] \
        == row["growth_sources"]


def test_an_empty_ledger_is_a_MEASURED_zero_on_the_row(store):
    """The distinction the trio exists for, asserted as the two different rows.

    MUTATION IT REDS ON: publish `{}` or `None` for an empty read instead of
    the counts. "Nothing to read" and "read, and there was nothing" would then
    print the same, which is exactly the collapse at the level that 338 is
    repairing one layer down.
    """
    row = residents.drives_tick(store, NOON)
    assert row["growth_sources"] == {"goals": 0, "curiosities": 0,
                                     "newest_at": None}
    assert row["levels"]["competence"] == 0.0


def test_the_mood_history_row_carries_growth_sources_read_through_the_drives_row(store):
    """The append-only series, because a `state` row keeps no history.

    `circadian_mult`'s own rule (task 212): the trio is READ THROUGH from
    `state.mind.drives` rather than recomputed at the mood tick's clock, so the
    number on a history row is the denominator those levels grew under.

    MUTATION IT REDS ON: drop the key from `mood.history_row`, or drop
    `growth_sources=` from `read_inputs`' `MoodInputs` constructor. The second
    is 192 step 0a's fault exactly -- a declared field with no producer, which
    left `$.drives` empty on 3,103 of 3,103 rows -- and it reds here with the
    row carrying `None` while the drives row beside it carries the counts.
    """
    _write_goals(store, items=[_goal(NOON - 3600)])
    residents.drives_tick(store, NOON)

    mood.tick(store, NOON, inputs=mood.read_inputs(store, NOON))
    payload = [r["json"] for r in store.query("ledger", where={"source": "mood"})][-1]
    assert payload["event"] == "mood_history"
    assert payload["growth_sources"] == {"goals": 1, "curiosities": 0,
                                         "newest_at": iso(NOON - 3600)}


def test_a_history_row_with_no_drives_row_behind_it_reads_None_and_not_zeros(store):
    """`None` IS A READING: this row predates 338, or no drives tick has run.

    MUTATION IT REDS ON: default the field to `{}` or to `{"goals": 0, ...}` in
    `mood.empty_state` or in `_sources_or_none`. A tick with no drives row
    behind it would then publish a measured-looking empty ledger -- the
    three-zeros fault, a zero meaning "not measured" beside zeros that were.
    """
    mood.tick(store, NOON, inputs=mood.MoodInputs(present=()))
    payload = [r["json"] for r in store.query("ledger", where={"source": "mood"})][-1]
    assert payload["growth_sources"] is None


# --------------------------------------------------------------- /health


def _loop(store):
    return MindLoop(store=store, gateway=None,
                    config=MindConfig(enabled=True, prompts_root="prompts"),
                    clock=lambda: NOON)


def test_health_mind_drives_carries_the_three_and_names_its_whole_key_set(store):
    """`/health.mind.drives`, off the row and not recomputed.

    THE KEY SET IS CLOSED AND COUNTED, so a rename or a deletion fails saying
    WHICH of the three went rather than with whichever KeyError comes first.

    MUTATION IT REDS ON: drop the `"drives"` entry from `MindLoop.health`, or
    have `_drives_health` call `drives.read_growth` itself -- the second reds
    the arm below, where the row says one thing and a fresh read would say
    another.

    NOTE ON THE BRIEF: it asks for "the social health test's key sets" to gain
    the key. Those sets (`tests/test_health_social_block.py:174, :224`) are
    over `health["social"]`, and NOTHING in the tree asserts a closed key set
    over `/health.mind` -- `tests/rules/test_mind_loop.py:898` is a superset
    check. So the closed set lives here, where the new key is.
    """
    _write_goals(store, items=[_goal(NOON - 3600)])
    _resolve_curiosity(store, NOON - 2 * DAY)
    residents.drives_tick(store, NOON)

    block = _loop(store).health()["drives"]
    assert set(block) == {"goals", "curiosities", "newest_at"}, set(block)
    assert block == {"goals": 1, "curiosities": 1, "newest_at": iso(NOON - 3600)}


def test_health_mind_drives_reads_the_ROW_and_not_a_fresh_store_read(store):
    """The surface says what the level beside it was computed from.

    The row is written with one goal; the store then gains a second. `/health`
    must still say ONE, because the number it publishes is the denominator of
    the level on that row -- not of a level nobody has computed.

    MUTATION IT REDS ON: `_drives_health` calling `drives.read_growth(self.store)`.
    """
    _write_goals(store, items=[_goal(NOON - 3600, title="a")])
    residents.drives_tick(store, NOON)
    _write_goals(store, items=[_goal(NOON - 3600, title="a"),
                               _goal(NOON - 1800, title="b")])

    assert _loop(store).health()["drives"]["goals"] == 1


def test_health_mind_drives_is_ABSENT_and_not_zero_before_the_first_tick(store):
    """No drives row at all: three `None`s, which is ABSENT.

    MUTATION IT REDS ON: return `{"goals": 0, "curiosities": 0}` for a missing
    row. A box ten seconds into a boot would then publish a measured empty
    ledger, and the one question this surface exists to answer -- has the
    growth need ever had anything to read -- would be unanswerable on exactly
    the boxes where it matters.
    """
    assert read_state(store, residents.DRIVES_STATE) is None
    assert _loop(store).health()["drives"] == {"goals": None,
                                               "curiosities": None,
                                               "newest_at": None}


def test_the_lane_map_and_the_three_drives_are_untouched():
    """"Nothing else moves: no value, cost or lane changes; `LANE_OF_DRIVE` stands."

    MUTATION IT REDS ON: any edit to the lane map or the drive tuple while
    wiring the growth need up.
    """
    assert drives.DRIVES == ("social", "restless", "competence")
    assert drives.LANE_OF_DRIVE == {"social": "connection",
                                    "restless": "stimulation",
                                    "competence": "growth"}
    assert drives.VALUE_PER_RESTLESS == 16.0
    assert drives.VALUE_PER_EVENT == 8.0
    assert drives.COMPETENCE_FULL_DAYS == 1.5


def test_an_unreadable_goals_row_reads_as_an_empty_ledger_and_never_raises(store):
    """A malformed row costs the growth reading, never the tick.

    `read_growth` carries NO `try` of its own. The first cut did, and 338's
    mutation sweep found no mutation that entered either clause: `goals.load`
    coerces both members to lists and is documented "Never raises",
    `residents.read_curiosities` swallows its own query failure, and
    `common.epoch` returns `None` for anything it cannot parse. Dead guards
    were deleted rather than armed; this arm pins the composite behaviour they
    were pretending to provide.

    MUTATION IT REDS ON: read the stamps with `float()` instead of
    `common.epoch` -- `float({"nested": 1})` raises `TypeError`, the drives job
    dies on one bad row and all THREE levels stop being written, a need taking
    the other two down with it. (It also reds on `as_float`, which returns 0.0
    for a dict and so dates the newest progress to 1970.)
    """
    store.set("state", "mind.goals", {"json": {"goals": "not a list"}}, writer="test")
    store.set("state", "curiosity.bad", {"json": {"resolved_at": {"nested": 1}}},
              writer="test")

    assert drives.read_growth(store) == drives.GrowthSources()
    assert residents.drives_tick(store, NOON)["growth_sources"] == {
        "goals": 0, "curiosities": 0, "newest_at": None}


def test_the_growth_ledger_is_read_EXACTLY_ONCE_PER_TICK(store, monkeypatch):
    """"the production caller gathers the growth timestamps ONCE A TICK".

    `drives.tick` reads the ledger itself when nothing is handed to it, so
    dropping `growth=growth` from the call in `drives_tick` leaves a tree where
    every test still passes and the store is read TWICE a tick -- at two
    instants, with the counts on the row belonging to the first read and the
    level to the second. Counted, because nothing else can see it: over a
    static store the two reads agree and every value-level arm stays green.

    MUTATION IT REDS ON: drop `growth=growth` from `drive_engine.tick(...)` in
    `residents.drives_tick` (2 calls), or drop the `growth is None` branch from
    `drives.tick` (0 calls from a bare `drives.tick`).
    """
    calls: list[int] = []
    real = drives.read_growth

    def counted(st):
        calls.append(1)
        return real(st)

    monkeypatch.setattr(drives, "read_growth", counted)
    residents.drives_tick(store, NOON)
    assert len(calls) == 1, f"{len(calls)} growth reads in one drives tick"
