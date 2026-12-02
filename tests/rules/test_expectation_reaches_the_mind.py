"""TASK 311: expectation reaches the mind, and reaches it twice.

`docs/architecture/personality.md` 2.4, verbatim: rhythm's deviations and
prediction's surprise "**feed the agenda (6) and the inner life (4), never
speech directly**". Until this task both halves were true of the DESIGN and of
nothing else -- the audit row read "both tick; neither reaches a consumer",
which was already half stale (`moment._rhythm_candidates` reads the ripened
deviations at rung 3) and wholly stale about the inner life and the agenda.

**EVERY FIXTURE IS BUILT BY CALLING THE WRITER**, which is `tests/rules/
test_inner_life.py`'s discipline and its reason: a reader that invents the
row's shape is green against a hand-written dict that agrees with the
invention. So the ripened deviation here comes out of `rhythm.tick` over a
`rhythm.fold_day` baseline (the recipe `test_mind_rhythm.py` already drives),
and the fresh surprise comes out of `predict.consumable`. Neither row is typed
here.

**THE DAY IS DERIVED FROM THE ROW THAT IS SEEDED** (CLAUDE.md: a date literal
is a fuse). `at()` below is the only calendar in the file and the baseline is
folded over the days it produces, so the comparator's cell and the test's clock
cannot drift apart.
"""

from __future__ import annotations

import ast
import datetime as _dt
import pathlib
from zoneinfo import ZoneInfo

import pytest
from brain.mind_loop import inner_life as il
from brain.mind_loop.loop import MindConfig
from brain.store import Store
from mind.common import read_state, write_state
from mind.rhythm import DayCell

from mind import agenda, expectation, predict, rhythm

TZ_NAME = "America/Vancouver"
TZ = ZoneInfo(TZ_NAME)

REPO = pathlib.Path(__file__).resolve().parents[2]


def at(hour: int, minute: int = 0, *, day: int = 10) -> float:
    """2026-09-07 is a Monday; the baseline below is folded over 07-09."""
    return _dt.datetime(2026, 9, day, hour, minute, tzinfo=TZ).timestamp()


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as handle:
        yield handle


@pytest.fixture()
def blank(tmp_path):
    """A second, empty store: "nothing written" is a reading of its own."""
    with Store.open(tmp_path / "blank.db") as handle:
        yield handle


# ------------------------------------------------------------- the fixtures


def seed_ripe_deviation(store) -> float:
    """A RIPENED `presence_unexpected`, written by `rhythm.tick`. Returns `now`.

    The baseline says nobody is here at 09:00 on a weekday (three folded days,
    four observations each, zero present); somebody is. The first tick writes
    it raw, the second -- `DEV_PERSIST_S` later -- ripens it, which is rhythm's
    own confidence gate and the only reason `deviations` is ever non-empty.
    """
    baseline = rhythm.empty_baseline()
    for day in (7, 8, 9):
        rhythm.fold_day(baseline, f"2026-09-0{day}",
                        {"wkdy:9": DayCell(observations=4, present=0)})
    store.set("state", "mind.rhythm_baseline", {"json": baseline}, writer="test")

    first = at(9)
    rhythm.tick(store, first, inputs=rhythm.RhythmInputs(
        room={"camera_ok": True, "ts": _iso(first)}, identities_present=1), tz=TZ_NAME)
    later = first + rhythm.DEV_PERSIST_S + 1.0
    row = rhythm.tick(store, later, inputs=rhythm.RhythmInputs(
        room={"camera_ok": True, "ts": _iso(later)}, identities_present=1), tz=TZ_NAME)
    assert [d["kind"] for d in row["deviations"]] == ["presence_unexpected"], row
    #: THE KEY NAME IS CONFIRMED BY A SECOND READER IN THE TREE rather than
    #: asserted here: `candidates_from_row` is rhythm's own consumer of this
    #: list, so if the row ever moved, this would stop seeing it too.
    assert rhythm.candidates_from_row(read_state(store, rhythm.NOW_STATE))
    return later


def seed_surprise(store, now: float, *, age_s: float = 0.0) -> dict:
    """A scored surprise `age_s` old, published by `predict.consumable`."""
    write_state(store, predict.STATE, {
        "skill": {"n_scored": 200, "llm_brier": 0.1, "null_brier": 0.9},
        "surprises": [{"event": "music_start", "ts": now - age_s,
                       "at": _iso(now - age_s), "p": 0.04}],
    }, writer="test")
    return predict.consumable(store, now, knobs=predict.Knobs(consume=True), tz=TZ_NAME)


def _iso(epoch: float) -> str:
    return _dt.datetime.fromtimestamp(epoch, tz=TZ).isoformat()


def armed(store, now, cursor=None):
    """Fold this tick's readings into the cursor, then choose. 186's helper."""
    readings = il.take_readings(store, now)
    folded, _changed = il.arm(readings, dict(cursor or {}), now=now)
    return folded, il.choose_trigger(readings, folded, now=now), readings


# --------------------------------------------------- step 1: the inner life


def test_THE_READINGS_CARRY_THE_DEVIATION_AND_THE_SURPRISE(store, blank):
    """`Readings` gains the two fields, filled by `take_readings` BY KEY NAME.

    A field a reading never fills is a guard that can never fire, which is the
    shape of every blind instrument in this repo's record -- `since_his_turn_s`
    carries that warning in its own comment.
    """
    now = seed_ripe_deviation(store)
    seed_surprise(store, now)
    r = il.take_readings(store, now)

    assert r.rhythm_deviation is not None
    assert r.rhythm_deviation.kind == "presence_unexpected"
    assert r.rhythm_deviation.text == "here, and usually not at this hour"
    assert r.surprise is not None
    assert r.surprise.event == "music_start"
    assert r.surprise.p == pytest.approx(0.04)

    #: EMPTY IS None AND NOT A ZERO. An empty store reads as "no deviation",
    #: never as a deviation with no text.
    empty = il.take_readings(blank, now)
    assert empty.rhythm_deviation is None
    assert empty.surprise is None


def test_A_RIPENED_DEVIATION_FIRES_THE_TRIGGER_ONCE_AND_NOT_ON_THE_NEXT_TICK(store):
    """THE EDGE. One event triggers once, against the faculty's own cursor.

    The deviation is a LEVEL on `mind.rhythm_now`: `rhythm.tick` rewrites that
    row every minute and the entry's `first_seen` is carried forward by kind,
    so a reader that fired on "the row has a ripened deviation" would fire all
    morning -- which is the defect `arm`'s own docstring records the scene's
    `ended` paying live on 2026-10-15 (six passes in five minutes on one
    conversation ending).
    """
    now = seed_ripe_deviation(store)
    cursor, trigger, _ = armed(store, now)
    assert trigger is not None and trigger.kind == il.TRIGGER_EXPECTATION

    #: The same row, a tick later: still armed (not yet thought about), and
    #: NOT re-armed once the pass has spent it.
    spent = {**cursor, "armed": {}}
    for tick in range(1, 4):
        spent, again, _ = armed(store, now + 60.0 * tick, cursor=spent)
        assert again is None, f"re-fired on tick {tick} with no new deviation"


def test_A_FRESH_SURPRISE_FIRES_THE_TRIGGER_ONCE_AND_NOT_ON_THE_NEXT_TICK(store):
    """The surprise half of the same edge, with no deviation in the store."""
    now = at(9)
    seed_surprise(store, now)
    cursor, trigger, _ = armed(store, now)
    assert trigger is not None and trigger.kind == il.TRIGGER_EXPECTATION

    spent = {**cursor, "armed": {}}
    for tick in range(1, 4):
        spent, again, _ = armed(store, now + 60.0 * tick, cursor=spent)
        assert again is None, f"re-fired on tick {tick} with no new surprise"


def test_A_STALE_SURPRISE_IS_NOT_A_TRIGGER(store):
    """Older than `SURPRISE_FRESH_S`, and the FRESHNESS IS RE-CHECKED HERE.

    `predict.consumable` gates on the same bound when it writes, but that row
    is a STATE row that persists until the next run: a surprise that was fresh
    when it was published is stale ten minutes later and the row still carries
    it. A reader that trusted the row's own gate would fire on an event the
    forecaster had already stopped offering.
    """
    now = at(9)
    published = seed_surprise(store, now, age_s=predict.SURPRISE_FRESH_S + 1.0)
    assert published["surprise"] is None, "the writer's own gate moved"
    assert il.take_readings(store, now).surprise is None
    assert armed(store, now)[1] is None

    #: AND THE ROW GOING STALE UNDER A READER. Published fresh, read late.
    fresh = seed_surprise(store, now)
    assert fresh["surprise"] is not None
    late = now + predict.SURPRISE_FRESH_S + 1.0
    assert il.take_readings(store, late).surprise is None
    assert armed(store, late)[1] is None


def test_THE_TRIGGER_SET_GAINS_EXPECTATION_AND_IT_RANKS_UNDER_THE_ROOM(store):
    """`TRIGGERS` is the priority order, and it is the room first (186's rule).

    What just happened in the room outranks what the robot read off its own
    tables, which outranks the briefing's outside world.
    """
    #: Brief 352 put `arrival` between the room's ended conversation and
    #: expectation; expectation's place relative to the rest is unchanged.
    #: Brief 380 returned `scene_change` third, after the arrival.
    #: Brief 457 put the subconscious's mull after expectation, before the
    #: briefing.
    assert il.TRIGGERS == (il.TRIGGER_ENDED, il.TRIGGER_ARRIVAL,
                           il.TRIGGER_SCENE, il.TRIGGER_EXPECTATION,
                           il.TRIGGER_SUBCONSCIOUS,
                           il.TRIGGER_BRIEFING, il.TRIGGER_QUIET)
    assert il.TRIGGER_EXPECTATION == "expectation"

    now = seed_ripe_deviation(store)
    write_scene_ended(store, _iso(now))
    store.set("state", "briefing.summary", {"json": {"fetched_at": _iso(now)}},
              writer="test")
    cursor, trigger, _ = armed(store, now)
    assert trigger.kind == il.TRIGGER_ENDED
    #: With the room's own event taken, expectation is next and the briefing
    #: waits behind it.
    taken = {**cursor, "armed": {k: v for k, v in cursor["armed"].items()
                                 if k != il.TRIGGER_ENDED}}
    assert il.choose_trigger(il.take_readings(store, now), taken,
                             now=now).kind == il.TRIGGER_EXPECTATION


def write_scene_ended(store, ts: str) -> None:
    from brain.social import scene as scene_mod

    store.set("state", "social.scene", {"json": scene_mod.scene_row(
        people=[], ts=ts, conversation=scene_mod.conversation_block(
            runs_in_flight=0, speaking=False, onset_busy=False,
            since_last_turn_end_s=600.0, muted=False))}, writer="test")


# ---------------------------------------------------- step 1: the frame line


def test_THE_FRAME_CARRIES_THE_LINE_WHEN_THE_READING_IS_SET_AND_NOT_WHEN_NONE():
    """The words the pass is given, and their absence.

    `frame()` with no readings is byte-identical to `FRAME`, so the default
    frame -- the one every other trigger and every quiet pass gets -- cannot
    drift because this task added a parameter.
    """
    assert il.frame() == il.FRAME
    assert il.frame(readings=il.Readings()) == il.FRAME

    dev = il.Readings(rhythm_deviation=il.Deviation(
        kind="absence_unexpected", text="usually here by now", first_seen=1.0))
    text = il.frame(readings=dev)
    assert "what you expected and did not get: usually here by now" in text
    assert "what surprised you" not in text
    assert text.startswith(il.FRAME), "the frame's own text is unchanged"

    sur = il.Readings(surprise=il.Surprise(
        event="music_start", ts=2.0, at="2026-09-10T09:00:00-07:00", p=0.04))
    text = il.frame(readings=sur)
    assert ("what surprised you: music_start at 2026-09-10T09:00:00-07:00, "
            "you gave it 0.04") in text
    assert "what you expected and did not get" not in text

    both = il.frame(readings=il.Readings(rhythm_deviation=dev.rhythm_deviation,
                                         surprise=sur.surprise))
    assert "what you expected and did not get" in both
    assert "what surprised you" in both


def test_ONLY_THE_EXPECTATION_PASS_IS_HANDED_THE_LINE(store):
    """`_frame_for`'s existing rule, applied to the second trigger that has one.

    A quiet or briefing pass is not about what the robot expected and gets
    `FRAME` alone -- the same sentence `_frame_for` already writes about the
    conversation block.
    """
    now = seed_ripe_deviation(store)
    readings = il.take_readings(store, now)
    faculty = il.InnerLife(_Mind(store, now))

    expect = il.Trigger(il.TRIGGER_EXPECTATION, "why", "observation")
    assert "what you expected and did not get" in faculty._frame_for(
        expect, readings=readings)

    quiet = il.quiet_trigger(0.5)
    assert "what you expected and did not get" not in faculty._frame_for(
        quiet, readings=readings)


class _Mind:
    """The smallest `mind` `InnerLife` reads: a store, a clock and a config."""

    def __init__(self, store, now: float) -> None:
        self.store = store
        self.config = MindConfig()
        self.engine = None
        self._now = now

    def now(self) -> float:
        return self._now


# -------------------------------------------------------- step 2: the agenda


def test_THE_ORIGIN_IS_DECLARED_IN_BOTH_TABLES_AT_FIVE_AND_HALF_AN_HOUR():
    """The rule test over the origin tables, for the sixth writer.

    FIVE, between loom and becoming: the robot's own reading of the day sits
    above a drifting reverie and below a realisation about the lived record.
    1800 s, and it is DELIBERATELY NOT AN ARM'S TTL -- 310 gave loom and
    reverie their arm's life because they HAVE arms and the expiry was
    resetting the same-day rule under them. This faculty arms nothing: a
    deviation is a level `rhythm.tick` rewrites every minute and a surprise is
    fresh for `SURPRISE_FRESH_S`, so the bound here is "no longer current",
    which is a different quantity and is written as one.
    """
    assert expectation.ORIGIN == "expectation"
    assert agenda.VALUE_BY_ORIGIN["expectation"] == 5.0
    assert agenda.VALUE_BY_ORIGIN["reverie"] < 5.0 < agenda.VALUE_BY_ORIGIN["becoming"]
    assert agenda.SHELF_LIFE_S["expectation"] == 1800.0
    assert "expectation" in agenda.ORIGINS

    #: LONGER THAN THE SURPRISE IT CARRIES AND THAN THE COLLECT'S OWN CADENCE,
    #: or an item would be swept between the ticks that could raise it.
    assert agenda.SHELF_LIFE_S["expectation"] > predict.SURPRISE_FRESH_S
    #: AND NOT THE DEFAULT, so this entry keeps discriminating.
    assert agenda.SHELF_LIFE_S["expectation"] != agenda.DEFAULT_SHELF_LIFE_S


def test_AGENDA_ITEMS_YIELDS_ONE_PER_DEVIATION_AND_ONE_PER_SURPRISE(store):
    """Origin, value, shelf and moment as designed, and the counts are exact."""
    now = seed_ripe_deviation(store)
    seed_surprise(store, now)

    items = expectation.agenda_items(store, now=now, tz=TZ_NAME)
    assert len(items) == 2, [i.subject for i in items]
    assert {i.origin for i in items} == {"expectation"}
    assert {i.value for i in items} == {5.0}
    assert {i.shelf for i in items} == {1800.0}
    assert {i.target for i in items} == {None}, "expectation is untargeted"

    by_moment = {i.best_moment: i for i in items}
    #: `presence_unexpected`: somebody is here at an hour nobody usually is.
    #: BRIEF 376: `any`, not `arrival` -- no raiser asks the agenda at one.
    assert agenda.MOMENT_ANY in by_moment
    assert "here, and usually not at this hour" in by_moment[
        agenda.MOMENT_ANY].subject
    #: A surprise is the robot's own forecast being wrong, which needs somebody
    #: attending -- loom's reason for the same choice.
    assert agenda.MOMENT_ATTENTIVE in by_moment
    assert "music_start" in by_moment[agenda.MOMENT_ATTENTIVE].subject


def test_EVERY_DEVIATION_SUITS_ANY_OPENING_UNTIL_A_RAISER_ASKS_AT_ITS_OWN():
    """The moment per kind, over rhythm's four kinds and nothing else.

    `absence_unexpected` is "usually here by now": there is nobody in the room
    to pick an opening for, so the item takes any opening rather than naming
    one it could not get. Music starting where there usually is none, or
    stopping where there usually is some, IS an activity change.

    **THE FOUR KINDS COME FROM `rhythm.MINT_QUESTIONS`**, which is rhythm's own
    enumeration of what `compare` emits -- never typed here, so a fifth kind
    reaches this table the day it reaches the comparator.

    BRIEF 376: `arrival` and `activity_change` are openings no raiser asks the
    agenda at, so `presence_unexpected` and the two music kinds are `any`.
    """
    assert set(expectation.MOMENT_BY_KIND) == set(rhythm.MINT_QUESTIONS)
    assert expectation.MOMENT_BY_KIND["absence_unexpected"] == agenda.MOMENT_ANY
    assert expectation.MOMENT_BY_KIND["presence_unexpected"] == agenda.MOMENT_ANY
    assert expectation.MOMENT_BY_KIND["music_absent"] == agenda.MOMENT_ANY
    assert expectation.MOMENT_BY_KIND["music_unusual"] == agenda.MOMENT_ANY
    assert set(expectation.MOMENT_BY_KIND.values()) <= set(agenda.RAISE_MOMENTS)
    #: A kind this table has never heard of is not a crash and not a guess.
    assert expectation.moment_for("a_kind_from_a_later_task") == agenda.MOMENT_ANY


def test_ONE_DEVIATION_IS_ONE_ITEM_FOR_ITS_SHELF_LIFE(store):
    """The ident de-duplicates per kind and text, over repeated collects.

    `rhythm.tick` rewrites the row every minute and `agenda.collect` runs every
    ten; without this the same morning's deviation would be a new item on every
    pass, which is exactly the churn results 309 measured for loom.
    """
    now = seed_ripe_deviation(store)
    first = expectation.agenda_items(store, now=now, tz=TZ_NAME)
    again = expectation.agenda_items(store, now=now + 600.0, tz=TZ_NAME)
    assert [i.ident() for i in first] == [i.ident() for i in again]

    row = agenda.collect(store, now=now, writers=(expectation,), tz=TZ_NAME)
    assert row["added"] == 1
    second = agenda.collect(store, now=now + 600.0, writers=(expectation,), tz=TZ_NAME)
    assert second["items"] == 1, "the keyed upsert minted a second item"

    #: A DIFFERENT KIND IS A DIFFERENT ITEM, so the dedupe is on the pair and
    #: not on the origin.
    one = agenda.Item(subject="presence_unexpected here, and usually not at this hour",
                      origin=expectation.ORIGIN)
    two = agenda.Item(subject="absence_unexpected usually here by now",
                      origin=expectation.ORIGIN)
    assert one.ident() != two.ident()


def test_THE_WRITER_IS_IN_THE_LOOPS_TUPLE_AT_ITS_OWN_POSITION():
    """`loop.tick_agenda` hands the collect its writers, by AST and not by grep.

    The tuple is what makes this faculty's items exist at all: a module with an
    `agenda_items` nobody passes to `collect` is the declared-and-unwired shape
    CLAUDE.md names, and it is how `Gate.decide` went a fortnight with no
    production caller.

    **THE POPULATION IS THE WHOLE TUPLE AND IT IS ASSERTED EQUAL**, which is
    why task 324 moved this arm's name off the word "sixth": `goals` became the
    seventh writer, and an arm named for a COUNT reads as "a writer was lost"
    when a writer arrives. The count is still pinned, one statement down, as a
    count -- what is not pinned in the name is which ordinal this faculty holds,
    because that is the thing another landing legitimately changes.
    """
    source = (REPO / "brain/src/brain/mind_loop/loop.py").read_text(encoding="utf-8")
    tree = ast.parse(source)
    literals = [n.value for n in ast.walk(tree)
                if isinstance(n, (ast.Assign, ast.AnnAssign))
                and isinstance(n.value, ast.Tuple)
                and any(getattr(t, "id", "") == "writers"
                        for t in ([n.target] if isinstance(n, ast.AnnAssign)
                                  else n.targets))]
    assert len(literals) == 1, f"{len(literals)} `writers` tuples in the mind loop"
    names = [e.id for e in literals[0].elts if isinstance(e, ast.Name)]
    #: BRIEF 369: `topics` REPLACED `loom` AND `reverie` (decision 142: an arm
    #: is a topic with no work on it, and only a worked topic is raised).
    #: BRIEF 449: `pursuit` (the asked-route curiosity's item) joins.
    #: BRIEF 456: `correspond`, the night's note, is the eighth.
    #: BRIEF 730 (1): `found`, what it looked up itself, is the ninth; (2)
    #: `feed`, a story near his subject or its interest, the tenth.
    assert names == ["rituals", "intentions", "becoming", "topics",
                     "expectation", "goals", "pursuit", "correspond", "found",
                     "followups", "feed"], names
    #: THE COUNT, SEPARATELY: the list above would read a writer replaced as a
    #: writer renamed, and this says how many there are.
    assert len(names) == 11, names
    #: AND THIS FACULTY IS IN IT, by name, which is the claim the arm is about.
    assert "expectation" in names
    #: BRIEF 373: AND NO RAW ORIGIN IS A WRITER. Loom, reverie and the inner
    #: life raise nothing from one pass (369); a module of a raw origin in the
    #: tuple, or a writer in it that offers a raw-origin item, reopens the path
    #: that left three reverie items to be spent after 369 went live.
    from mind import agenda

    assert not set(names) & set(agenda.RAW_ORIGINS), names
    assert "inner_life" not in source.split("writers: tuple[Any, ...] = (")[1].split(")")[0]


# ------------------------------------------- step 3: never speech directly


def test_THE_WRITER_READS_AND_NEVER_WRITES(store):
    """`mind/expectation.py` makes no write call at all, by AST.

    2.4's "never speech directly" starts here: this module turns two state rows
    into items and has no other effect, so there is no path from it to a turn,
    a proposal or a row of its own. Asserted over the SOURCE because a test
    that merely observed no rows on one fixture would be green against a write
    on a branch it did not drive.
    """
    tree = ast.parse((REPO / "mind/src/mind/expectation.py").read_text(encoding="utf-8"))
    #: BY THE CALL AND NOT BY THE BARE NAME. `out.append(item)` on a local list
    #: is not a write to anything, and a set of names alone reads it as one --
    #: the `origin=` lesson from `test_agenda_origins_declared`, which is that
    #: the discriminator is WHICH constructor (here, which receiver) the name
    #: belongs to. So a store method is a method ON THE STORE, and the two
    #: module-level writers are matched by their own names.
    STORE_METHODS = {"append", "set", "delete"}
    MODULE_WRITERS = {"write_state", "append_ledger", "save", "execute",
                      "executemany"}
    called = set()
    reads = set()
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        if isinstance(func, ast.Attribute):
            receiver = getattr(func.value, "id", "")
            if func.attr in STORE_METHODS and receiver in ("store", "self"):
                called.add(f"store.{func.attr} at line {node.lineno}")
            if func.attr in MODULE_WRITERS:
                called.add(f"{func.attr} at line {node.lineno}")
            if func.attr == "read_state":
                reads.add(node.lineno)
        elif isinstance(func, ast.Name):
            if func.id in MODULE_WRITERS:
                called.add(f"{func.id} at line {node.lineno}")
            if func.id == "read_state":
                reads.add(node.lineno)
    assert called == set(), called
    #: **AND THE MODULE IS NOT EMPTY**, or this arm is a clean bill of health
    #: over a file with nothing in it -- the no-output fault five instruments
    #: on these boxes reported in one night. It READS, through the mind's own
    #: `read_state`, and it offers items.
    assert reads, "no `read_state` call: this walk is certifying an empty module"
    assert callable(expectation.agenda_items)

    #: THE PLANTED CALLS, so a walk that matched nothing cannot read as a clean
    #: module -- one of each shape, and the local-list call that must NOT match.
    def _hits(src: str) -> set[str]:
        found = set()
        for n in ast.walk(ast.parse(src)):
            if not isinstance(n, ast.Call):
                continue
            f = n.func
            if isinstance(f, ast.Attribute):
                if f.attr in STORE_METHODS and getattr(f.value, "id", "") in (
                        "store", "self"):
                    found.add(f"store.{f.attr}")
                if f.attr in MODULE_WRITERS:
                    found.add(f.attr)
            elif isinstance(f, ast.Name) and f.id in MODULE_WRITERS:
                found.add(f.id)
        return found

    assert _hits("store.append('ledger', {})\n") == {"store.append"}
    assert _hits("write_state(store, 'k', {}, writer='w')\n") == {"write_state"}
    assert _hits("out.append(item)\n") == set()


def test_AN_EXPECTATION_ITEM_ENTERS_THROUGH_COLLECT_AND_TOUCHES_NO_TURN(store):
    """The whole path, driven: two rows in, one agenda state row out.

    Nothing reaches `turns`, nothing reaches the proposal spool, and nothing
    reaches a `social` row. The item sits on the agenda, which is the one list
    and the only path from wanting to speech (3.4) -- and the moment is the one
    thing that spends it.
    """
    now = seed_ripe_deviation(store)
    seed_surprise(store, now)
    before_turns = len(store.query("turns", where={}))

    agenda.collect(store, now=now, writers=(expectation,), tz=TZ_NAME)

    items = (read_state(store, agenda.STATE) or {}).get("items") or []
    assert sorted(r["origin"] for r in items) == ["expectation", "expectation"]
    assert len(store.query("turns", where={})) == before_turns
    from brain.mind_loop import deliver

    assert deliver.read_spool(store, now) == {}

    #: THE ONLY ROWS THE PATH WROTE ARE THE AGENDA'S OWN LIFECYCLE, by the
    #: agenda's own writer. Not "no social rows at all": `collect` has written
    #: a creation row per item and one count row since task 213, and a test
    #: that demanded silence here would be asserting the agenda stopped
    #: accounting. What it asserts is that NOTHING ELSE wrote -- no proposal,
    #: no initiate occasion, no remark.
    social = store.query("ledger", where={"source": "social"})
    assert {(r["writer"], (r["json"] or {}).get("event")) for r in social} == {
        ("mind.agenda", agenda.EVENT_CREATED),
        ("mind.agenda", "agenda_collect"),
    }, social
    assert store.query("ledger", where={"source": "route"}) == [], (
        "the inner life's own ledger source carries a row from an agenda write")


# --------------------------------------------------------- step 5: the knob


def test_THE_KNOB_IS_ALLOWLIST_FORM_AND_DEFAULTS_ON():
    """`BRAIN_MIND_EXPECTATION`, read the way every sibling is read.

    The allowlist (1/true/yes/on) and never `app._flag`, which is a DENYLIST
    where a typo turns a knob on -- `rest_circadian`'s own comment states the
    rule and the reason.
    """
    assert MindConfig().expectation is True
    assert MindConfig.from_env({}).expectation is True
    for raw in ("1", "true", "YES", "on"):
        assert MindConfig.from_env({"BRAIN_MIND_EXPECTATION": raw}).expectation is True
    for raw in ("0", "no", "off", "maybe", " "):
        assert MindConfig.from_env({"BRAIN_MIND_EXPECTATION": raw}).expectation is False


def test_THE_KNOB_OFF_LEAVES_THE_READINGS_EMPTY_AND_NOTHING_ARMED(store):
    """OFF IS THE WAY BACK, and it is one gate rather than two.

    Both consumers hang off the two readings, so `take_readings` is where the
    knob is spent: with it off the deviation and the surprise read None, the
    trigger cannot arm, and the frame has no line to carry. A second gate in
    `choose_trigger` would be a second thing to keep in step.
    """
    now = seed_ripe_deviation(store)
    seed_surprise(store, now)
    off = il.take_readings(store, now, expectation=False)
    assert off.rhythm_deviation is None and off.surprise is None
    folded, _ = il.arm(off, {}, now=now)
    assert il.choose_trigger(off, folded, now=now) is None
    assert il.frame(readings=off) == il.FRAME


def test_THE_KNOB_IS_ON_THE_HEALTH_SURFACE(store):
    """Read from the running child, never from a brief or a default.

    CLAUDE.md's evidence rule: "a knob's state is read from the running child
    (`/health`, environ), never a brief or a default". A knob that cannot be
    read off the surface is a knob whose live value is established by rerunning
    `from_env` by hand, which is what task 100 D was written against.
    """
    from brain.mind_loop.loop import MindLoop

    off = MindLoop(store=store, gateway=None, engine=None,
                   config=MindConfig.from_env({"BRAIN_MIND_EXPECTATION": "0"}))
    assert off.health()["expectation"] == {"enabled": False}
    on = MindLoop(store=store, gateway=None, engine=None,
                  config=MindConfig.from_env({}))
    assert on.health()["expectation"] == {"enabled": True}


@pytest.mark.asyncio
async def test_THE_KNOB_OFF_DROPS_THE_WRITER_FROM_THE_COLLECT(store):
    """DRIVEN, through `tick_agenda`, because the AST arm above reads a literal.

    The literal names six and the knob SUBTRACTS one, so the two arms answer
    different questions: "is the faculty wired" and "does the knob actually
    unwire it". A guard that was deleted would leave the AST arm green, which
    is the declared-and-unwired fault with the check facing the wrong way.

    OFF IS THE PRE-311 AGENDA EXACTLY: the writer is never called, rather than
    called and returning nothing -- "a faculty with no items" and "a faculty
    that is off" are different facts and `agenda_collect`'s own counts cannot
    tell them apart.
    """
    from brain.mind_loop.loop import MindLoop

    now = seed_ripe_deviation(store)
    seed_surprise(store, now)

    off = MindLoop(store=store, gateway=None, engine=None, clock=lambda: now,
                   config=MindConfig.from_env({"BRAIN_MIND_EXPECTATION": "0"}))
    await off.tick_agenda()
    origins = {r["origin"] for r in (read_state(store, agenda.STATE) or {}).get("items") or []}
    assert expectation.ORIGIN not in origins, origins

    on = MindLoop(store=store, gateway=None, engine=None, clock=lambda: now,
                  config=MindConfig.from_env({}))
    await on.tick_agenda()
    items = (read_state(store, agenda.STATE) or {}).get("items") or []
    assert sorted(r["origin"] for r in items if r["origin"] == expectation.ORIGIN) == [
        expectation.ORIGIN, expectation.ORIGIN], items
