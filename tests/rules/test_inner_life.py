"""TASK 181: the inner life, driven trigger by trigger and effect by effect.

Ryan, RYAN-DECISIONS 71: *"I would like it to be analyzing what it's seeing,
events, looking up information, and coming up with ideas for future
conversation or that influence its own personality."*

The shape of this file is the brief's step 6, and the discipline behind it is
this repo's: **every fixture is built by calling the writer**, never by
hand-writing a dict shaped like the row. That is not ceremony here -- it
caught a real defect while this file was being written. `take_readings` first
asked for `scene["ended"]`, and `scene.scene_row` puts the conversation's
verdict at `scene["conversation"]["ended"]` with NO top-level key, so the
trigger would have read False for ever and the faculty would have been
green, registered, ticking and inert. A hand-written fixture would have
agreed with the reader's invention.
"""

from __future__ import annotations

import asyncio
import inspect
import json
import pathlib
import sys

import pytest
from brain.gateway import TextDelta
from brain.mind_loop import inner_life as il
from brain.mind_loop.loop import MindConfig, MindLoop
from brain.row_keys import HIS_TURN_SOURCES, TURN_ROLE_HIS
from brain.scheduler.jobs import JobSpec
from brain.scheduler.scheduler import Scheduler
from brain.social import scene as scene_mod
from brain.store import Store
from brain.turn import ManualClock, RunEngine
from mind.common import read_state, write_state

pytestmark = pytest.mark.asyncio

NOW = 1_788_000_000.0
TS = "2026-10-14T23:00:00Z"
#: The repo root, for the two arms that read source (202). Derived, never
#: spelled: the two boxes spell their checkouts differently.
SRC = pathlib.Path(__file__).resolve().parents[2]


@pytest.fixture
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as s:
        yield s


# --------------------------------------------------------------- the rows
#
# Each helper calls the module that OWNS the row. Where a writer takes a
# builder (`scene_row`, `conversation_block`) the builder is called; where the
# row is a plain state key the owning module's own writer is used.


def write_scene(store, *, ended: bool, ts: str = TS) -> None:
    row = scene_mod.scene_row(
        people=[],
        ts=ts,
        conversation=scene_mod.conversation_block(
            runs_in_flight=0 if ended else 1,
            speaking=False,
            onset_busy=False,
            #: `ENDED_QUIET_S` has passed, or it has not. The verdict is the
            #: builder's conjunction, never a literal written here.
            since_last_turn_end_s=600.0 if ended else 1.0,
            muted=False,
        ),
    )
    store.set("state", "social.scene", {"json": row}, writer="test")


def write_object_enter(store, key: str = "obj:kettle:1") -> int:
    store.append("ledger", {"source": "perception",
                            "json": {"event": "object.enter", "key": key}},
                 writer="test")
    row = store._conn.execute("SELECT MAX(id) FROM ledger").fetchone()
    return int(row[0])


def write_briefing(store, fetched_at: str) -> None:
    store.set("state", "briefing.summary",
              {"json": {"fetched_at": fetched_at, "items": 3}}, writer="test")


def write_restless(store, level: float) -> None:
    write_state(store, "mind.drives", {"levels": {"restless": level}}, writer="test")


def armed(store, now=NOW, cursor=None):
    """TASK 186: fold this tick's readings into the cursor, then choose.

    Two calls because the faculty does two things on every tick: it
    REMEMBERS the world's levels (so a flag that stays true cannot re-arm)
    and it picks what to think about. A test that only called the chooser
    would be testing a tick that never happens.
    """
    readings = il.take_readings(store, now)
    folded, _changed = il.arm(readings, dict(cursor or {}), now=now)
    return folded, il.choose_trigger(readings, folded, now=now)


def write_his_turn(store, *, source: str = "voice") -> str:
    """One turn through the real writer, and its OWN `ts` back.

    **`turns.ts` IS WRITTEN BY THE STORE, NOT THE CALLER** (`store.py:534`
    refuses it: "turns.ts is written by the store"), so this cannot plant a
    stamp and the test must read the one the store wrote. That is the better
    test anyway: the reader is asked about the column as production fills it.
    """
    store.append("turns", {"session_id": "reachy", "role": TURN_ROLE_HIS,
                           "text": "hello", "source": source},
                 writer="test")
    row = store._conn.execute("SELECT ts FROM turns ORDER BY id DESC LIMIT 1").fetchone()
    return str(row[0])


# ----------------------------------------------------------- the readings


def test_the_scene_reader_takes_ENDED_FROM_THE_CONVERSATION_BLOCK(store):
    """THE DEFECT THIS FILE FOUND. `ended` is nested; there is no top-level
    key, so a reader that asked for one would be False for ever."""
    write_scene(store, ended=True)
    row = json.loads(store.get("state", "social.scene")["json"]) if isinstance(
        store.get("state", "social.scene")["json"], str
    ) else store.get("state", "social.scene")["json"]
    assert "ended" not in row, "if this ever becomes top-level, the reader may simplify"
    assert row["conversation"]["ended"] is True

    readings = il.take_readings(store, NOW)
    assert readings.scene_ended is True
    assert readings.scene_ts == TS


def test_the_readings_are_empty_on_an_empty_store(store):
    """Every source absent reads as no trigger, not as a crash and not as a
    trigger: an empty store is the state a fresh box boots in."""
    readings = il.take_readings(store, NOW)
    assert readings == il.Readings(scene_ended=False, scene_ts="", newest_object_id=None,
                                   briefing_at="", restless=0.0, last_pass_at=None,
                                   since_his_turn_s=None)
    assert il.choose_trigger(readings, {}, now=NOW) is None


# ------------------------------------------------------------ the triggers


def test_THE_CONVERSATION_ENDING_ARMS_ONE_PASS_PER_FLIP_not_per_tick(store):
    """TASK 186's live defect, pinned.

    The scene rewrites its row every tick, so the FIRST version -- "the row
    is newer than my cursor and `ended` is true" -- was true on every tick
    for as long as the conversation stayed ended. Live on 2026-10-15 the
    faculty spent its whole hourly budget, six passes in five minutes, on
    ONE conversation ending. A level is armed on its TRANSITION.
    """
    write_scene(store, ended=True)
    cursor, trigger = armed(store)
    assert trigger is not None and trigger.kind == il.TRIGGER_ENDED

    #: TWENTY TICKS with the flag still true and the row rewritten each
    #: time: no second arming. This is the arm that would have caught it.
    for minute in range(20):
        write_scene(store, ended=True, ts=f"2026-10-15T01:{minute:02d}:00Z")
        cursor2, _ = il.arm(il.take_readings(store, NOW), cursor, now=NOW)
        assert cursor2["armed"].get(il.TRIGGER_ENDED), "still armed, not re-armed"
        cursor = cursor2
    #: once the pass takes it, it is disarmed and twenty more ticks of the
    #: same standing flag arm nothing.
    cursor = {**cursor, "armed": {}}
    for minute in range(20, 40):
        write_scene(store, ended=True, ts=f"2026-10-15T01:{minute:02d}:00Z")
        cursor, trigger = armed(store, cursor=cursor)
        assert trigger is None, f"re-armed on a standing flag at minute {minute}"

    #: A SECOND FLIP ARMS A SECOND. false then true.
    write_scene(store, ended=False, ts="2026-10-15T02:00:00Z")
    cursor, trigger = armed(store, cursor=cursor)
    assert trigger is None
    write_scene(store, ended=True, ts="2026-10-15T02:01:00Z")
    cursor, trigger = armed(store, cursor=cursor)
    assert trigger is not None and trigger.kind == il.TRIGGER_ENDED


def test_A_CONVERSATION_STILL_RUNNING_IS_NOT_A_TRIGGER(store):
    write_scene(store, ended=False)
    assert armed(store)[1] is None


def test_A_NEW_OBJECT_IS_NO_LONGER_A_TRIGGER(store):
    """**`scene_change` IS DISABLED** (RYAN-DECISIONS 75, 2026-10-15: "yes
    disable it"). This arm was `test_A_NEW_OBJECT_IS_A_TRIGGER_and_only_once`
    and it passed; it is flipped rather than deleted, because the thing worth
    pinning is that the row the faculty used to fire on is still ARRIVING and
    is now ignored.

    Twenty object arrivals under twenty distinct keys, which is the shape task
    151 measured as ordinary on this robot (78,967 durable `obj:` rows for 30
    labels, a fresh key minted on more than half of re-detections). Before the
    disabling that was twenty armings; now it is none, and no cursor is written
    for it either.
    """
    for n in range(20):
        write_object_enter(store, f"obj:kettle:{n}")
        cursor, trigger = armed(store)
        assert trigger is None, f"the scene trigger fired on arrival {n}"
        assert "object_id" not in cursor.get("seen", {}), (
            "the object cursor is still being written; nothing reads it, so it "
            "would be a stamp nobody can act on")


def test_THE_TRIGGER_SET_IS_THE_THREE_and_scene_change_is_not_in_it():
    """Brief 189 step 0: the trigger set EQUALS the three.

    Equality, not `scene_change not in TRIGGERS`: a containment check passes on
    a tuple that has lost `briefing` as readily as on the right one, and the
    priority order is itself the contract (what just happened in the room
    outranks what it read, which outranks having nothing to do).

    `TRIGGER_SCENE` is deliberately still a NAME -- the rows already written
    carry the spelling and a census of past passes needs it -- so this asserts
    the two things separately: the name exists, and it is not in the set.
    """
    assert il.TRIGGERS == (il.TRIGGER_ENDED, il.TRIGGER_BRIEFING, il.TRIGGER_QUIET)
    assert il.TRIGGER_SCENE == "scene_change", "the spelling is kept for the census"
    assert il.TRIGGER_SCENE not in il.TRIGGERS


def test_A_STALE_ARMED_SCENE_KEY_DOES_NOT_FIRE(store):
    """A cursor written BEFORE the disabling can still carry `armed[scene_change]`.

    The key is not swept -- sweeping it would lose the record of what the
    faculty was doing in the hour before 189 landed -- so the chooser is the
    thing that must refuse it. Without the removed branch in `choose_trigger`
    this is a pass that fires on a trigger nothing arms, which is the worst
    shape available: a disabled faculty that still acts, once, on a stamp from
    before it was disabled.
    """
    stale = {"seen": {"object_id": 41}, "armed": {il.TRIGGER_SCENE: 41}}
    assert il.choose_trigger(il.take_readings(store, NOW), stale, now=NOW) is None
    #: and the stale key survives the tick, unread -- the record is kept.
    folded, _changed = il.arm(il.take_readings(store, NOW), dict(stale), now=NOW)
    assert folded["armed"].get(il.TRIGGER_SCENE) == 41


def test_A_BRIEFING_FILL_IS_A_TRIGGER_and_only_once(store):
    write_briefing(store, "2026-10-14T22:17:00Z")
    cursor, trigger = armed(store)
    assert trigger is not None and trigger.kind == il.TRIGGER_BRIEFING
    taken = {**cursor, "armed": {}}
    assert armed(store, cursor=taken)[1] is None
    write_briefing(store, "2026-10-15T01:17:00Z")
    assert armed(store, cursor=taken)[1] is not None


def test_QUIET_WITH_PRESSURE_IS_A_TRIGGER_and_both_terms_are_required(store):
    #: restless below the floor: nothing, however long it has been quiet
    write_restless(store, il.QUIET_FLOOR - 0.01)
    assert armed(store)[1] is None
    #: at the floor, with no pass ever: a trigger
    write_restless(store, il.QUIET_FLOOR)
    _cursor, trigger = armed(store)
    assert trigger is not None and trigger.kind == il.TRIGGER_QUIET
    #: **AND IT IS THE ONE LEVEL TRIGGER**, by brief 186 step 3: the thing it
    #: is an edge against is TIME, not a row, and its own spacing is what
    #: stops it repeating -- so it is not armed and not disarmed.
    readings = il.take_readings(store, NOW)
    recent = il.Readings(**{**readings.__dict__, "last_pass_at": NOW - 60.0})
    assert il.choose_trigger(recent, {}, now=NOW) is None
    older = il.Readings(**{**readings.__dict__,
                           "last_pass_at": NOW - il.QUIET_MIN_GAP_S - 1})
    assert il.choose_trigger(older, {}, now=NOW) is not None


def test_THE_TRIGGERS_HAVE_A_PRIORITY_AND_IT_IS_THE_ROOM_FIRST(store):
    """Two due at once: what happened in the room outranks what it read."""
    write_scene(store, ended=True)
    write_briefing(store, "2026-10-14T22:17:00Z")
    write_restless(store, 0.9)
    cursor, trigger = armed(store)
    assert trigger is not None and trigger.kind == il.TRIGGER_ENDED
    #: with the room's event thought about (disarmed), the next one down is
    #: taken -- and the briefing is still armed from the same tick, which is
    #: the point of arming rather than re-deriving.
    after = il.choose_trigger(il.take_readings(store, NOW),
                              {**cursor, "armed": {k: v for k, v in
                                                   cursor["armed"].items()
                                                   if k != il.TRIGGER_ENDED}},
                              now=NOW)
    assert after is not None and after.kind == il.TRIGGER_BRIEFING


# --------------------------------------------------------------- his turns


def test_HIS_TURN_IS_VOICE_OR_WEB_AND_NOT_THE_ROBOTS_OWN_ROW(store):
    """A `role='user'` row is not his turn: migration 0020 gave the social
    layer `role='user'` rows with `source='social'`, and the quiet gate read
    255 s of quiet on a 71-minute silence for exactly this."""
    robot_ts = write_his_turn(store, source="social")
    at = il._epoch(robot_ts) + 60.0
    assert il.since_his_turn_s(store, now=at) is None, "the robot's own row is not his"

    his_ts = write_his_turn(store, source="voice")
    assert il.since_his_turn_s(store, now=il._epoch(his_ts) + 30.0) == pytest.approx(
        30.0, abs=0.01)
    #: AND `overheard` is not his either: it is speech in the room that was
    #: not addressed to the robot, counted separately by name.
    write_his_turn(store, source="overheard")
    assert il.since_his_turn_s(store, now=il._epoch(his_ts) + 30.0) == pytest.approx(
        30.0, abs=0.01)


def test_his_sources_agree_with_the_quiet_gate():
    """THE PIN. `brain/` does not import `tools/`, so the pair is spelled
    twice; this is what keeps the two spellings one list -- the `row_keys`
    mirror rule pointed at a tool."""
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "tools"))
    import quiet_gate

    assert tuple(HIS_TURN_SOURCES) == tuple(quiet_gate.RYAN_SOURCES)
    assert TURN_ROLE_HIS == quiet_gate.RYAN_ROLE


# ---------------------------------------------------------- the grammar


GRAMMAR = "\n".join([
    "FEEL curious 0.7 the kettle",
    "NOTE he mentioned the kettle again",
    "REFLECT I notice I like the kitchen",
    "REMEMBER the kettle is the loud one",
    "WONDER why that kettle whistles so loudly",
    "IDEA ask him about the kettle | pause_after_speech",
    "GOAL g1 done",
])


def test_EVERY_GRAMMAR_LINE_LANDS_IN_THE_STORE_THAT_OWNS_IT(store):
    """One pass's output, and each effect asserted where it really went."""
    from mind.mood import STATE as MOOD_STATE
    from mind.mood import tick as mood_tick

    mood_tick(store, NOW)  # a mood state must exist for an episode to raise
    _r, effects, _p, _t = il.deliver.parse_output(GRAMMAR, effect_re=il.deliver.INNER_LIFE_RE)
    counts = il.apply_effects(store, effects, now=NOW, ideas_left=8)

    assert counts["FEEL"] == 1 and counts["NOTE"] == 1 and counts["REFLECT"] == 1
    assert counts["REMEMBER"] == 1 and counts["WONDER"] == 1 and counts["IDEA"] == 1
    assert counts["GOAL"] == 1 and counts["dropped"] == 0

    mood = read_state(store, MOOD_STATE) or {}
    episode = (mood.get("episodes") or {}).get("curious") or {}
    assert episode.get("source") == il.SOURCE
    assert float(episode.get("intensity") or 0) > 0

    from mind.agenda import load as load_agenda
    items = (load_agenda(store).get("items") or [])
    assert [i["origin"] for i in items] == [il.SOURCE]
    assert items[0]["best_moment"] == "pause_after_speech"
    assert items[0]["shelf_life_s"] == il.IDEA_SHELF_LIFE_S

    curiosities = [r for r in store.query("state", order="key asc")
                   if str(r["key"]).startswith("curiosity.")]
    assert len(curiosities) == 1

    #: THE MOMENT ROWS, by the event name the WRITER uses -- read from
    #: `mind.residents` rather than typed, because a reader that guesses an
    #: event name gets an empty list and an empty list passes nothing.
    from mind.residents import MOMENT_EVENT

    rows = [json.loads(r["json"]) if isinstance(r["json"], str) else r["json"]
            for r in store.query("ledger", order="id asc")]
    moments = [m for m in rows if m.get("event") == MOMENT_EVENT]
    assert len(moments) == 4, [m.get("source") for m in moments]
    #: NOTE, REFLECT, REMEMBER and GOAL, each tagged so becoming can tell the
    #: inner life's jottings from the lived ground (personality.md 7.3).
    assert {m["source"] for m in moments} == {
        il.SOURCE, f"{il.SOURCE}_reflect", f"{il.SOURCE}_remember", f"{il.SOURCE}_goal"}
    assert all(str(m["source"]).startswith(il.SOURCE) for m in moments)


def test_THE_FRAME_SHOWS_THE_MODEL_THE_MOMENTS_IT_MUST_CHOOSE_FROM():
    """A CLOSED SET THE MODEL HAS NOT BEEN SHOWN IS A SET IT CANNOT HIT.

    The first frame asked for `IDEA <subject> | <moment>` and named no
    moments, so every idea would have been dropped by the vocabulary check
    and the faculty would have produced feelings and notes and NO ideas --
    exactly the half of decision 71 Ryan named last. The frame reads the
    agenda's own tuple, so a sixth moment reaches the prompt the day it
    reaches the enum.
    """
    from mind.agenda import MOMENTS

    for moment in MOMENTS:
        assert moment in il.FRAME, moment


def test_A_FEEL_WITH_A_TAG_THE_MOOD_ENGINE_DOES_NOT_HAVE_IS_DROPPED(store):
    """The vocabulary is checked where it lives. `raise_episode` ignores an
    unknown tag SILENTLY, so a faculty that did not check would report a
    feeling it never had."""
    from mind.mood import tick as mood_tick

    mood_tick(store, NOW)
    _r, effects, _p, _t = il.deliver.parse_output(
        "FEEL ecstatic 0.9", effect_re=il.deliver.INNER_LIFE_RE)
    counts = il.apply_effects(store, effects, now=NOW, ideas_left=8)
    assert counts["FEEL"] == 0 and counts["dropped"] == 1


#: **THE THREE SHAPES OF AN IDEA LINE** (brief 189 step 1). Every fixture below
#: goes in as TEXT through `deliver.parse_output`, never as a hand-built effect
#: dict: the shape parser and the applier are two readers of one line and a
#: dict written here would agree with whichever of them I had in mind, which is
#: the reader-inventing-the-writer's-spelling fault this repo pays for in other
#: forms. `IDEA tap |` is in as a fourth, because an empty moment after a pipe
#: must take the same route as no pipe at all.
@pytest.mark.parametrize("line,moment,defaulted", [
    ("IDEA say hello | arrival", "arrival", False),
    ("IDEA say hello | any", "any", False),
    ("IDEA say hello | whenever he is free", "any", True),
    ("IDEA say hello | whenever", "any", True),
    ("IDEA say hello", "any", True),
    ("IDEA say hello |", "any", True),
])
def test_AN_IDEA_WITH_AN_UNKNOWN_MOMENT_IS_KEPT_UNDER_THE_DEFAULT(
        store, line, moment, defaulted):
    """**THE FLIP** (RYAN-DECISIONS-adjacent: the planning session's ruling on
    189, 2026-10-15). This arm was `..._IS_DROPPED` and it passed; what it
    pinned was a faculty throwing away the only output that reaches the person.

    186's first live hour wrote three IDEAs and refused all three for
    `idea_unknown_moment`, with the closed set ALREADY in the frame since 181.
    An idea's value is its subject; the moment is a routing hint, and the
    agenda has a default for exactly that (`MOMENT_ANY`, `agenda.py:166`).

    The two `defaulted=False` rows are the control: a model that names a real
    moment must still get that moment, or the fix would be "ignore the moment"
    rather than "default it", and the vocabulary would be dead rather than
    unwidened."""
    from mind.agenda import load as load_agenda

    _r, effects, _p, _t = il.deliver.parse_output(
        line, effect_re=il.deliver.INNER_LIFE_RE)
    assert len(effects) == 1, f"the shape parser refused {line!r}: {effects}"
    counts = il.apply_effects(store, effects, now=NOW, ideas_left=8)
    assert counts["IDEA"] == 1 and counts["dropped"] == 0, counts
    assert counts.get("idea_default_moment", 0) == (1 if defaulted else 0), counts
    items = load_agenda(store).get("items") or []
    assert len(items) == 1, items
    assert items[0]["best_moment"] == moment, items[0]
    assert items[0]["subject"] == "say hello", items[0]


def test_THE_DEFAULTED_MOMENT_IS_THE_AGENDAS_OWN_AND_TAKES_ANY_OPENING(store):
    """WHICH default, and why that one -- the brief asked for "when he is back
    and not busy, or its nearest named equivalent" and that phrase has a
    literal reading that is wrong.

    `arrival` is the literal equivalent and it would ASSERT A SPECIFIC
    OCCASION the model never claimed: an idea routed there waits for him to
    walk in and is raised at no other opening. `any` is the agenda's own
    default for an item that expresses no preference, and `suits()` reads it
    as taking every opening (`agenda.py:447-456`). The failure a wrong choice
    produces is silent -- the item sits in the agenda, correctly stored, and
    is simply never raised -- so the discriminator is driven here rather than
    reasoned about.
    """
    from mind.agenda import MOMENT_ANY, MOMENTS, OPENING_MOMENTS, moment_matches
    from mind.agenda import load as load_agenda

    _r, effects, _p, _t = il.deliver.parse_output(
        "IDEA the dripping tap | sometime soon",
        effect_re=il.deliver.INNER_LIFE_RE)
    il.apply_effects(store, effects, now=NOW, ideas_left=8)
    stored = (load_agenda(store).get("items") or [])[0]
    assert stored["best_moment"] == MOMENT_ANY

    #: IT TAKES EVERY OPENING. Driven against the real openings rather than
    #: asserted of the constant, because the property that matters is what
    #: `moment_matches` does with it and not what it is spelled.
    from mind.agenda import Item
    item = Item(subject="the dripping tap", origin="inner_life",
                best_moment=stored["best_moment"])
    assert [m for m in OPENING_MOMENTS if not moment_matches(item, m)] == []
    #: and the control, which is the whole reason `arrival` is the wrong
    #: default: an item routed there matches ONE opening of the five.
    narrow = Item(subject="the dripping tap", origin="inner_life",
                  best_moment="arrival")
    assert [m for m in OPENING_MOMENTS if moment_matches(narrow, m)] == ["arrival"]
    #: AND THE VOCABULARY IS NOT WIDENED: six names before 189 and six after.
    assert len(MOMENTS) == 6 and MOMENT_ANY in MOMENTS


def test_AN_IDEA_WITH_NO_SUBJECT_IS_REFUSED_AT_THE_SHAPE_and_the_applier_guards_it():
    """The one refusal the ruling leaves -- in BOTH places it can happen, and
    the two are different findings.

    At the SHAPE: `deliver._effect` returns None, so the line is malformed and
    never becomes an effect. That is the production path and it is what a live
    census will see.

    At the APPLIER: `idea_no_subject`. **Unreachable from the wire** (the
    shape parser refuses first), kept because the alternative is not a drop
    but a CRASH -- `Item.__post_init__` raises ValueError on an empty subject
    and nothing between `apply_effects` and `asyncio.to_thread` catches it, so
    one bad line would lose every other effect in the pass AND the row that
    would have said why. Recorded as untested-by-production rather than as
    implemented, which is why this test drives it directly.
    """
    for line in ("IDEA", "IDEA | arrival", "IDEA  |  "):
        _r, effects, _p, _t = il.deliver.parse_output(
            line, effect_re=il.deliver.INNER_LIFE_RE)
        assert effects == [], f"{line!r} produced {effects}"

    #: the applier's own guard, called directly because nothing else can
    #: reach it, with the ValueError it prevents named.
    counts = il.apply_effects(
        None, [{"kind": "IDEA", "subject": "   ", "best_moment": "arrival"}],
        now=NOW, ideas_left=8)
    assert counts["IDEA"] == 0 and counts["drops"] == {"idea_no_subject": 1}
    #: AND THE CRASH IT STANDS IN FRONT OF, so a later reader can see that the
    #: guard is not decoration. `store=None` above proves the guard returns
    #: before any store call; here is what happens past it.
    from mind.agenda import Item
    with pytest.raises(ValueError, match="no subject"):
        Item(subject="", origin="inner_life")


@pytest.mark.parametrize("line", [
    "RESOLVE curiosity.kettle",
    "RESOLVE curiosity.kettle |",
    "RESOLVE | https://example.invalid",
])
def test_A_RESOLVE_WITHOUT_A_SOURCE_IS_REFUSED_AT_THE_PARSER(line):
    """Brief 181 step 3: a resolution with no citation is the model marking
    its own homework."""
    _r, effects, _p, _t = il.deliver.parse_output(line, effect_re=il.deliver.INNER_LIFE_RE)
    assert effects == []


def test_A_RESOLVE_OF_A_CURIOSITY_NOBODY_ASKED_IS_REFUSED(store):
    """The model can name a key it never saw, exactly as it can name a tool
    it was never offered."""
    _r, effects, _p, _t = il.deliver.parse_output(
        "RESOLVE curiosity.nothing | https://example.invalid/x",
        effect_re=il.deliver.INNER_LIFE_RE)
    counts = il.apply_effects(store, effects, now=NOW, ideas_left=8)
    assert counts["RESOLVE"] == 0 and counts["dropped"] == 1


def test_A_RESOLVE_WITH_A_SOURCE_CLOSES_THE_CURIOSITY_IT_NAMES(store):
    from brain.mind_loop import route_effects

    key = route_effects.note_curiosity(store, "why does the kettle whistle", now=NOW)
    assert key is not None
    _r, effects, _p, _t = il.deliver.parse_output(
        f"RESOLVE {key} | https://example.invalid/kettles",
        effect_re=il.deliver.INNER_LIFE_RE)
    counts = il.apply_effects(store, effects, now=NOW, ideas_left=8)
    assert counts["RESOLVE"] == 1 and counts["dropped"] == 0
    row = il._state(store, key) or {}
    assert row.get("status") == "resolved"
    assert row.get("resolved_source") == "https://example.invalid/kettles"


def test_THE_IDEA_BUDGET_STOPS_AT_ITS_LIMIT_INSIDE_ONE_PASS(store):
    lines = "\n".join(f"IDEA subject {n} | pause_after_speech" for n in range(5))
    _r, effects, _p, _t = il.deliver.parse_output(lines, effect_re=il.deliver.INNER_LIFE_RE)
    counts = il.apply_effects(store, effects, now=NOW, ideas_left=2)
    assert counts["IDEA"] == 2 and counts["dropped"] == 3


# ====================================================================
# the registration, the guards, the budgets and one pass end to end
# ====================================================================


class SchedulerDouble:
    """`add_job` with the REAL signature, asserted below.

    A double of a registry mirrors the real signature or the test counts what
    the caller's `except` swallowed: task 136 D2's scheduler double was
    missing one keyword and nine registrations went into an except, so the job
    count came out wrong and nothing said why.
    """

    def __init__(self) -> None:
        self.jobs: list[JobSpec] = []
        self.handlers: dict[str, object] = {}
        self.armed: list[tuple[str, float]] = []

    def add_job(self, spec, handler=None, *, delay_s=None, now=None):
        self.jobs.append(spec)
        if handler is not None:
            self.handlers[spec.handler or spec.name] = handler
        if delay_s is not None:
            self.armed.append((spec.name, float(delay_s)))
        return spec

    def schedule_in(self, name, delay_s, *, now=None):
        self.armed.append((name, float(delay_s)))


def _shape(fn):
    """A signature's NAMES, KINDS and DEFAULTS -- not its annotations.

    The real `add_job` is annotated and a double need not be; what must match
    is what a CALLER can pass, which is these three.
    """
    return [(p.name, p.kind, p.default)
            for p in inspect.signature(fn).parameters.values()]


def test_THE_SCHEDULER_DOUBLE_MIRRORS_THE_REAL_add_job():
    assert _shape(SchedulerDouble.add_job) == _shape(Scheduler.add_job)


def make_loop(store, *, engine=None, asleep=None, **kw):
    return MindLoop(store=store, gateway=None, engine=engine,
                    config=MindConfig(enabled=True, **kw),
                    clock=lambda: NOW, asleep=asleep)


def test_THE_KNOB_OFF_REGISTERS_NOTHING_AND_THE_TRIGGERS_FIRE_NOTHING(store):
    """THE REVERSE-APPLY, which for a new faculty is its ABSENCE (brief step 6).

    All four trigger rows are written and the job is not registered, so
    nothing can read them. The arm matters because "the knob is off" and "the
    faculty is broken" must not look the same: with the knob off there is no
    handler at all, and that is asserted rather than inferred from a quiet
    log.
    """
    write_scene(store, ended=True)
    write_object_enter(store)
    write_briefing(store, "2026-10-14T22:17:00Z")
    write_restless(store, 0.9)

    scheduler = SchedulerDouble()
    loop = make_loop(store, inner_life=False)
    assert il.register_jobs(scheduler, loop) == []
    assert scheduler.jobs == [] and scheduler.handlers == {}
    assert getattr(loop, "inner_life", None) is None
    #: and the rows are still there, unread: no cursor was written either, so
    #: turning the knob on later finds the events waiting.
    assert read_state(store, il.STATE) is None


def test_THE_KNOB_ON_REGISTERS_ONE_QUIET_POLLING_JOB(store):
    scheduler = SchedulerDouble()
    loop = make_loop(store, inner_life=True)
    assert il.register_jobs(scheduler, loop) == [il.JOB]
    (spec,) = scheduler.jobs
    assert spec.name == il.JOB and spec.every_s == il.POLL_S
    assert spec.quiet is True, "it ticks every minute; the ledger is never pruned"
    assert spec.wall_cap_s > il.PASS_TIMEOUT_S, (
        "a cap under the pass's own deadline cancels the handler mid-pass and "
        "loses the whole row (scheduler.py:389)")
    assert il.JOB in scheduler.handlers


# ------------------------------------------------------------- the guards


async def test_NO_PASS_WHILE_A_RUN_IS_IN_FLIGHT(store):
    write_scene(store, ended=True)
    loop = make_loop(store, engine=object(), inner_life=True)
    #: `admission` is the probe the engine wires in production (`SpeechHold`'s
    #: fifth holder): a run ALIVE on his session, which `hold()` does not set.
    loop._hold.admission = lambda: True
    faculty = il.InnerLife(loop)
    got = await faculty.run()
    assert got["skipped"] == "a run is in flight"
    assert got["trigger"] == il.TRIGGER_ENDED
    #: **THE EVENT IS STILL ARMED**: it has not been thought about, so the
    #: next free tick finds it. Disarming on a block would make every busy
    #: minute silently eat a trigger.
    #:
    #: TASK 186: the LEVEL is written even on a blocked tick -- that is the
    #: fold that stops a standing flag re-arming -- so the state row exists
    #: and the assertion is about `armed`, not about the row's absence.
    saved = read_state(store, il.STATE) or {}
    assert saved["armed"].get(il.TRIGGER_ENDED)
    assert saved["levels"] == {"ended": True}


async def test_THE_120_S_DOOR_IS_GONE_AND_THE_DAMPER_HAS_IT(store):
    """**TASK 202 step 2, RYAN-DECISIONS 85.** This arm used to be
    `test_NO_PASS_INSIDE_120_S_OF_HIS_TURN` and asserted the door.

    The door's reason was good -- a turn of his landing inside a pass pays
    about +1,230 ms of TTFT (results 106) -- and a hard refusal was the wrong
    instrument for it under 83. So the faculty no longer refuses inside two
    minutes of his turn at all; `Gate._dampers` applies `W_HIS_TURN`, fading
    to nothing by `HIS_TURN_FADE_S`, to EVERY want instead of this faculty to
    its own, and `tests/rules/test_social_gate.py` drives the 30/90/150 s
    values the brief names.

    What is asserted here is the REMOVAL and that the reading survived it:
    one second inside the old bound the faculty gets all the way to the
    engine, and `since_his_turn_s` -- which the damper reads -- still answers.
    """
    write_scene(store, ended=True)
    his_ts = write_his_turn(store, source="voice")
    at = il._epoch(his_ts)
    assert not hasattr(il, "MIN_SINCE_HIS_TURN_S"), "the door is back"

    loop = MindLoop(store=store, gateway=None, engine=None,
                    config=MindConfig(enabled=True, inner_life=True),
                    clock=lambda: at + 1.0)
    got = await il.InnerLife(loop).run()
    assert got["skipped"] == "no engine", got
    #: THE READER STAYS, because the damper in the gate is its one caller now.
    assert il.since_his_turn_s(store, now=at + 1.0) == pytest.approx(1.0)
    #: AND NOTHING IN THE FACULTY BLOCKS ON IT ANY MORE, by AST over `_blocked`.
    import ast
    import inspect
    import textwrap
    src = textwrap.dedent(inspect.getsource(il.InnerLife._blocked))
    names = {n.id for n in ast.walk(ast.parse(src)) if isinstance(n, ast.Name)}
    assert "since_his_turn_s" not in names and "MIN_SINCE_HIS_TURN_S" not in names


async def test_NO_PASS_WHILE_RESTING_driven_by_the_production_rest_scalar(store):
    """TASK 171's lesson: the fixture reaches sleep by the production path.

    `rest_scalar_at(1.0)` solves `w` through the scalar's own formula and lets
    `_recompute` set `resting`, because a fixture that assigns the boundary
    lands on the one `w` where depth is 1.0 and `resting` is still False.
    """
    from tests.conftest import rest_scalar_at

    write_scene(store, ended=True)
    scalar = rest_scalar_at(1.0)
    assert scalar.resting is True, "the fixture must really be asleep"
    loop = make_loop(store, engine=object(), inner_life=True,
                     asleep=lambda: scalar.resting)
    assert (await il.InnerLife(loop).run())["skipped"] == "resting"
    assert (read_state(store, il.STATE) or {})["armed"].get(il.TRIGGER_ENDED)

    awake = rest_scalar_at(0.0)
    assert awake.resting is False
    loop_awake = make_loop(store, engine=None, inner_life=True,
                           asleep=lambda: awake.resting)
    assert (await il.InnerLife(loop_awake).run())["skipped"] == "no engine"


# ------------------------------------------------------------ the budgets


def _pass_rows(store, n: int, *, at: float, run_id: bool = True) -> None:
    """`n` rows this faculty would have written. TASK 186: a PASS carries a
    `run_id` -- that is the predicate the cap counts, and a row without one
    is a refusal or a block, which must not count."""
    for i in range(n):
        payload = {"event": il.LEDGER_EVENT, "at": at - i,
                   "trigger": il.TRIGGER_QUIET, "effects": {}}
        if run_id:
            payload["run_id"] = f"r{i:012d}"
        store.append("ledger", {"source": il.LEDGER_SOURCE, "json": payload},
                     writer="test")


async def test_THE_PASS_CAP_REFUSES_THE_NEXT_ONE_AND_WRITES_A_ROW(store):
    write_scene(store, ended=True)
    _pass_rows(store, il.PASSES_PER_HOUR, at=NOW - 10)
    assert il.passes_this_hour(store, now=NOW) == il.PASSES_PER_HOUR
    loop = make_loop(store, engine=object(), inner_life=True)
    got = await il.InnerLife(loop).run()
    assert got["skipped"] == "capped" and got["used"] == il.PASSES_PER_HOUR
    rows = [json.loads(r["json"]) if isinstance(r["json"], str) else r["json"]
            for r in store.query("ledger", order="id asc")]
    capped = [r for r in rows if r.get("capped")]
    assert len(capped) == 1 and capped[0]["capped"] == "passes"
    #: **THE EVENT STAYS ARMED ON A CAP** (task 186): the hour is full, so
    #: the thought happens when the window clears rather than being spent by
    #: an hour that could not take it.
    assert (read_state(store, il.STATE) or {})["armed"].get(il.TRIGGER_ENDED)


def test_THE_CAP_IS_A_WINDOW_not_a_total(store):
    _pass_rows(store, il.PASSES_PER_HOUR, at=NOW - il.PASS_WINDOW_S - 60)
    assert il.passes_this_hour(store, now=NOW) == 0


def test_THE_CAPS_FAIL_CLOSED_WHEN_THE_LEDGER_CANNOT_BE_READ():
    """An unreadable hour is not an empty one: returning 0 would uncap the
    faculty for as long as the ledger stayed unreadable."""
    class Broken:
        @property
        def _conn(self):
            raise RuntimeError("no store")

    assert il.passes_this_hour(Broken(), now=NOW) == il.PASSES_PER_HOUR
    assert il.ideas_today(Broken(), now=NOW) == il.IDEAS_PER_DAY


def test_THE_IDEA_CAP_IS_COUNTED_OFF_THE_ROWS_OWN_EFFECT_COUNTS(store):
    for n in (3, 4):
        store.append("ledger", {"source": il.LEDGER_SOURCE,
                                "json": {"event": il.LEDGER_EVENT, "at": NOW - 100,
                                         "trigger": il.TRIGGER_QUIET,
                                         "effects": {"IDEA": n, "NOTE": 1}}},
                     writer="test")
    assert il.ideas_today(store, now=NOW) == 7


# ------------------------------------------------------- one pass, for real


class ScriptedGateway:
    """`stream_turn` yields the deltas given for each successive request."""

    def __init__(self, *replies) -> None:
        self.replies = list(replies)
        self.requests: list[object] = []

    def stream_turn(self, req):
        self.requests.append(req)
        reply = self.replies.pop(0) if self.replies else ""
        return self._run(reply)

    async def _run(self, reply):
        if reply is None:
            await asyncio.Event().wait()
        if reply:
            yield TextDelta(text=reply)

    async def aclose(self) -> None:
        pass


def make_engine(store, gateway, **kw):
    kw.setdefault("merge_window_s", 0.0)
    return RunEngine(store=store, gateway=gateway, broadcast=lambda s, f: None,
                     clock=ManualClock(1000.0), **kw)


async def test_ONE_PASS_END_TO_END_lands_its_effects_and_writes_ONE_ROW(store):
    """The trigger, the turn, the grammar, the effects, the row -- in one go,
    through the real `RunEngine` with a scripted gateway. Nothing reaches the
    robot: the pass runs on `reachy-iv` and the sink is a lambda."""
    from mind.mood import tick as mood_tick

    mood_tick(store, NOW)
    write_scene(store, ended=True)
    gateway = ScriptedGateway(GRAMMAR.replace("| lull", "| pause_after_speech"))
    engine = make_engine(store, gateway)
    loop = make_loop(store, engine=engine, inner_life=True)
    got = await il.InnerLife(loop).run()

    assert got["trigger"] == il.TRIGGER_ENDED
    assert got["state"].value if hasattr(got["state"], "value") else got["state"]
    assert got["effects"]["NOTE"] == 1 and got["effects"]["IDEA"] == 1

    #: THE TURN: the robot's own session, read-only, ambient on the wire.
    (request,) = gateway.requests
    turn = il.InnerLife(loop).turn(il.Trigger("k", "w", "o"))
    assert turn.session_id == "reachy-iv" and turn.read_only is True
    assert turn.via is None and turn.wire_priority == 1

    #: ONE ROW, and it carries counts and NEVER a word of what was thought.
    rows = [json.loads(r["json"]) if isinstance(r["json"], str) else r["json"]
            for r in store.query("ledger", order="id asc")]
    passes = [r for r in rows if r.get("event") == il.LEDGER_EVENT]
    assert len(passes) == 1
    row = passes[0]
    assert row["trigger"] == il.TRIGGER_ENDED
    assert row["effects"]["NOTE"] == 1
    assert row["run_id"] and isinstance(row["ms"], int)
    for word in ("kettle", "kitchen", "whistle"):
        assert word not in json.dumps(row), f"the row carries the text: {word}"

    #: DISARMED, so the next tick does not think about the same ending again
    #: -- and the level is remembered, so the standing flag does not re-arm.
    saved = read_state(store, il.STATE) or {}
    assert not saved["armed"].get(il.TRIGGER_ENDED)
    assert saved["levels"] == {"ended": True}
    assert (await il.InnerLife(loop).run())["skipped"] == "no trigger"


async def test_A_PASS_WITH_NOTHING_TO_SAY_WRITES_ITS_ROW_AND_NO_EFFECTS(store):
    """Silence is an outcome, not an absence: the row says the pass happened
    and that it changed nothing. A faculty whose quiet passes left no row
    would read as a faculty that never ran."""
    write_scene(store, ended=True)
    engine = make_engine(store, ScriptedGateway("I have nothing to add."))
    loop = make_loop(store, engine=engine, inner_life=True)
    got = await il.InnerLife(loop).run()
    assert set(got["effects"].values()) == {0}, got["effects"]
    rows = [json.loads(r["json"]) if isinstance(r["json"], str) else r["json"]
            for r in store.query("ledger", order="id asc")]
    passes = [r for r in rows if r.get("event") == il.LEDGER_EVENT]
    #: THE ROW CARRIES ONLY WHAT HAPPENED: zeros are dropped, so `effects: {}`
    #: reads as "a pass that changed nothing" and a reader counting kinds
    #: never has to tell a 0 from an absence on this row.
    assert len(passes) == 1 and passes[0]["effects"] == {}


async def test_THE_PASS_YIELDS_WHILE_THE_ROBOT_IS_SPEAKING(store):
    """6.1's yield rule: an ambient consumer does not think through the end
    of the robot's own sentence. Two holds, both asked."""
    write_scene(store, ended=True)
    loop = make_loop(store, engine=object(), inner_life=True)
    loop._hold.hold("speaking", run_id="r1")
    assert loop.held() is True
    got = await il.InnerLife(loop).run()
    assert got["skipped"] == "held"
    assert (read_state(store, il.STATE) or {})["armed"].get(il.TRIGGER_ENDED)
    loop._hold.release("speaking")
    #: and with the hold released the same tick gets past the valve
    assert (await il.InnerLife(make_loop(store, engine=None, inner_life=True)).run()
            )["skipped"] == "no engine"


# ------------------------------------------------------------- the firewall


def test_THE_INNER_LIFES_MOMENTS_ARE_REFLECTIVE_AND_NOT_LIVED():
    """personality.md section 8's first firewall: "reflective is not lived".

    A thought the robot had about a conversation is not a thing that happened
    in the room. Without this the nightly pass treats its own jottings as
    evidence about the world, which is emergence feeding on itself.
    """
    from mind.residents import INNER_LIFE_SOURCES, REFLECTIVE_SOURCES

    assert set(il.MOMENT_SOURCES) == set(INNER_LIFE_SOURCES)
    assert INNER_LIFE_SOURCES <= REFLECTIVE_SOURCES


def test_EVERY_SOURCE_THE_FACULTY_WRITES_IS_DECLARED(store):
    """The writer against the declaration, so a fifth tag cannot appear in a
    row without appearing in the firewall -- the `row_keys` shape."""
    from mind.mood import tick as mood_tick
    from mind.residents import INNER_LIFE_SOURCES, MOMENT_EVENT

    mood_tick(store, NOW)
    _r, effects, _p, _t = il.deliver.parse_output(
        GRAMMAR.replace("| lull", "| pause_after_speech"),
        effect_re=il.deliver.INNER_LIFE_RE)
    il.apply_effects(store, effects, now=NOW, ideas_left=8)
    rows = [json.loads(r["json"]) if isinstance(r["json"], str) else r["json"]
            for r in store.query("ledger", order="id asc")]
    written = {r["source"] for r in rows if r.get("event") == MOMENT_EVENT}
    assert written and written <= INNER_LIFE_SOURCES, written


#: **TASK 183 MOVED THIS FILE'S TWO-COPY ARM OUT.** It asserted the two
#: definitions equal; the set now has ONE owner and the pin lives in
#: `tests/rules/test_reflective_sources_owner.py` with BOTH bounds -- one
#: definition AND at least two production importers, because an upper bound
#: alone is satisfied by a constant nobody uses (gx10-1's find: before 183
#: the tree held two definitions and ZERO production imports). What stays
#: here is the assertion that is about THIS faculty: its moment sources are
#: reflective.


def test_THE_PASS_RUNS_ON_A_SESSION_RECALL_DOES_NOT_READ():
    """`reachy-iv` stays out of recall (brief step 5). Asserted against
    recall's own declared sources and the session the turn carries."""
    from brain.context.recall import LEDGER_SOURCES
    from brain.mind_loop.deliver import PROPOSER_SESSION

    assert PROPOSER_SESSION == "reachy-iv"
    #: recall reads the LEDGER by source, and this faculty's rows are not in
    #: that list: its bookkeeping is not handed back to the model as memory.
    assert il.LEDGER_SOURCE not in LEDGER_SOURCES


# ======================================================================
# TASK 186: the cap counted its own refusals, and the trigger fired on a level
# ======================================================================
#
# The first live read, gx10-1, 2026-10-15: six passes 06:01-06:06Z, then 50
# consecutive refused ticks with `used` climbing 6, 7, 8 ... 55, one a
# minute, every row `capped='passes'`. Two defects compounding -- the cap
# counted the rows its own refusals wrote, and the trigger re-fired on a
# standing flag -- and both are in code I wrote a warning comment above.


def test_THE_CAP_COUNTS_PASSES_AND_NOT_ITS_OWN_REFUSALS(store):
    """THE LIVE DEFECT, pinned. Six passes and sixty refusals leave used at 6."""
    _pass_rows(store, il.PASSES_PER_HOUR, at=NOW - 600)
    assert il.passes_this_hour(store, now=NOW) == 6

    #: sixty refused ticks, as the field wrote them: a row with `capped` and
    #: NO `run_id`.
    for i in range(60):
        store.append("ledger", {"source": il.LEDGER_SOURCE,
                                "json": {"event": il.LEDGER_EVENT, "at": NOW - 60 + i,
                                         "trigger": il.TRIGGER_ENDED,
                                         "capped": "passes", "used": 6 + i}},
                     writer="test")
    assert il.passes_this_hour(store, now=NOW) == 6, (
        "the cap counted its own refusals: an instrument that counts itself")


def test_SIX_HUNDRED_REFUSAL_ROWS_DO_NOT_HIDE_SIX_PASSES(store):
    """**Brief 189 step 2, and the number is chosen to break the old code.**

    `_rows_since` takes the 500 newest rows and, until 189, applied the window
    bound and the `run_id` predicate in PYTHON afterwards -- so the LIMIT cut
    the population before either filter could see it. 600 refusal rows
    (`capped` ticks, no `run_id`) newer than six real passes therefore fill
    the whole limit, the six passes never reach Python, and the cap reads
    ZERO while it is fully spent.

    That is not a margin error. Post-186 this faculty writes a row on every
    refused tick, so the condition is "a per-tick row type exists", which is
    now permanently true. A cap that reads zero when it is spent is not a cap.

    600 and not 501 because the arm should fail on the mechanism rather than
    on an off-by-one, and because the refusals are the NEWER rows: `ORDER BY
    id DESC` is what makes the limit bite on exactly the wrong end.
    """
    #: the six real passes FIRST, so they are the OLDEST rows and the limit
    #: reaches them last. This ordering is the arm.
    _pass_rows(store, il.PASSES_PER_HOUR, at=NOW - 300)
    #: then 600 refused ticks, all inside the window, none carrying a run_id.
    for i in range(600):
        store.append("ledger", {"source": il.LEDGER_SOURCE, "json": {
            "event": il.LEDGER_EVENT, "at": NOW - 200 + i * 0.1,
            "trigger": il.TRIGGER_QUIET, "capped": "passes", "effects": {}}},
            writer="test")

    assert il.passes_this_hour(store, now=NOW) == il.PASSES_PER_HOUR, (
        "the six spent passes are invisible behind 600 newer refusals")

    #: THE CONTROL, so the 6 above cannot be a number the reader produced by
    #: accident: with the six passes removed and the same 600 refusals in
    #: place, the answer is 0 and not 6.
    store._conn.execute(
        "DELETE FROM ledger WHERE json_extract(json, '$.run_id') IS NOT NULL")
    assert il.passes_this_hour(store, now=NOW) == 0


def test_THE_WINDOW_BOUND_IS_IN_THE_SQL_and_a_string_at_cannot_pass_it(store):
    """The bound moved into the `WHERE`, so its TYPE handling moved with it.

    `json_extract` returns whatever the payload carries, and in SQLite ANY
    TEXT COMPARES GREATER THAN ANY INTEGER -- so a bare `json_extract(...) >=
    ?` would admit a row whose `at` is a string FOR EVER, however old, which
    is the epoch-against-text trap in its most dangerous direction (too many,
    silently). `CAST(... AS REAL)` is what makes the SQL agree with `_float`
    on every shape, and the arm drives the three shapes a payload can carry.

    No writer produces a string `at` today (`_row` passes a float); this is
    the guard for the day one does, driven rather than asserted in a comment.
    """
    shapes = [
        ("a float, inside", NOW - 10, True),
        ("a float, outside", NOW - il.PASS_WINDOW_S - 60, False),
        ("a numeric string, outside -- the trap", str(NOW - il.PASS_WINDOW_S - 60), False),
        ("a numeric string, inside", str(NOW - 10), True),
        ("not a number at all", "whenever", False),
        ("missing", None, False),
    ]
    for why, at, inside in shapes:
        store._conn.execute("DELETE FROM ledger")
        payload = {"event": il.LEDGER_EVENT, "trigger": il.TRIGGER_QUIET,
                   "run_id": "r000000000001", "effects": {}}
        if at is not None:
            payload["at"] = at
        store.append("ledger", {"source": il.LEDGER_SOURCE, "json": payload},
                     writer="test")
        got = il.passes_this_hour(store, now=NOW)
        assert got == (1 if inside else 0), f"{why}: {at!r} read {got}"


def test_THE_QUERY_PLAN_STILL_USES_THE_EVENT_INDEX(store):
    """Migration 0016 indexes `(source, json_extract(json,'$.event'), id DESC)`,
    and 189 added two clauses to this WHERE. A plan pin rather than a timing:
    the 16,000x `json LIKE` finding (2026-10-14) returned the RIGHT VALUE the
    whole time and was wrong only in the plan, so the value proves nothing
    here either.

    Asserted through the application's own SQL with bound parameters -- a
    shorter hand-written select reads `SCAN` where the application gets
    `SEARCH ... USING INDEX`, which is the dry-run-simplifies-the-query fault.
    """
    _pass_rows(store, 2, at=NOW - 10)
    sql, params = il._rows_since_sql(NOW - il.PASS_WINDOW_S, limit=500,
                                     needs_run_id=True)
    plan = "\n".join(
        str(row[-1]) for row in
        store._conn.execute(f"EXPLAIN QUERY PLAN {sql}", params).fetchall())
    #: PRINTED, not only asserted: a plan pin whose plan nobody can read is
    #: one more verdict with no denominator beside it.
    print(f"\nEXPLAIN QUERY PLAN:\n  {sql}\n  {plan}")
    assert plan.strip(), "EXPLAIN returned nothing -- the pin is vacuous"
    assert "ledger" in plan, plan
    assert "SEARCH" in plan and "USING INDEX" in plan, plan
    #: **THE DISCRIMINATOR IS THE KEY LIST, NOT THE INDEX NAME.** The first
    #: version of this line asserted `"event" in plan`, which the control
    #: below showed is satisfied by the string `ledger_source_event_id` --
    #: the index is NAMED for the expression whether or not the expression is
    #: being used. Both plans mention it; only one searches on it:
    #:
    #:   used:    SEARCH ledger USING INDEX ledger_source_event_id (source=? AND <expr>=?)
    #:   unused:  SEARCH ledger USING INDEX ledger_source_event_id (source=?)
    #:            USE TEMP B-TREE FOR ORDER BY
    #:
    #: `AND <expr>=?` is what SQLite prints for an indexed expression term.
    assert "AND <expr>=?" in plan, plan
    assert "TEMP B-TREE" not in plan, plan
    #: THE CONTROL, driven so the assertion above is known to be able to
    #: fail: the same query with the indexed expression replaced by a `LIKE`
    #: over the whole json -- the exact 16,000x shape -- must NOT plan this
    #: way.
    like = sql.replace("json_extract(json, '$.event') = ?", "json LIKE ?")
    like_plan = "\n".join(
        str(row[-1]) for row in
        store._conn.execute(f"EXPLAIN QUERY PLAN {like}",
                            (params[0], "%mind.inner_life%", *params[2:])
                            ).fetchall())
    print(f"  control (json LIKE): {like_plan}")
    assert "AND <expr>=?" not in like_plan, like_plan
    assert "TEMP B-TREE" in like_plan, (
        "the control did not degrade, so the pin above proves nothing: "
        + like_plan)


def test_THE_CAP_COUNTS_BY_RUN_ID_so_a_BLOCKED_or_REFUSED_row_is_not_a_pass(store):
    """The predicate is POSITIVE -- a row that reached the model -- so a row
    shape added later is excluded by default rather than admitted."""
    _pass_rows(store, 3, at=NOW - 100, run_id=False)
    assert il.passes_this_hour(store, now=NOW) == 0
    _pass_rows(store, 3, at=NOW - 100, run_id=True)
    assert il.passes_this_hour(store, now=NOW) == 3


async def test_A_REFUSAL_EPISODE_IS_ONE_ROW_AND_ITS_CLOSE_SAYS_HOW_LONG(store):
    """Brief 186 step 2. Sixty refused ticks wrote sixty rows in the field;
    a census then has to subtract its own instrument's noise."""
    write_scene(store, ended=True)
    _pass_rows(store, il.PASSES_PER_HOUR, at=NOW - 600)
    loop = make_loop(store, engine=object(), inner_life=True)
    faculty = il.InnerLife(loop)

    for tick in range(10):
        got = await faculty.run()
        assert got["skipped"] == "capped"
        assert got["capped_ticks"] == tick + 1

    rows = [json.loads(r["json"]) if isinstance(r["json"], str) else r["json"]
            for r in store.query("ledger", order="id asc")]
    capped = [r for r in rows if r.get("capped") == "passes"]
    assert len(capped) == 1, f"{len(capped)} rows for one refusal episode"
    assert capped[0]["used"] == il.PASSES_PER_HOUR

    #: AND THE CLOSE IS ONE ROW SAYING HOW LONG, which is the fact the sixty
    #: rows could not state: "refused for N ticks" rather than N rows.
    faculty._cap_cleared(NOW + 600)
    rows = [json.loads(r["json"]) if isinstance(r["json"], str) else r["json"]
            for r in store.query("ledger", order="id asc")]
    cleared = [r for r in rows if r.get("capped") == "cleared"]
    assert len(cleared) == 1
    assert cleared[0]["ticks"] == 10 and cleared[0]["for_s"] == 600.0


async def test_THE_SEVENTH_PASS_RUNS_WHEN_THE_WINDOW_CLEARS(store):
    """The other half of step 1: the event stays armed through the cap, so
    the thought happens late rather than never."""
    write_scene(store, ended=True)
    _pass_rows(store, il.PASSES_PER_HOUR, at=NOW - 600)
    gateway = ScriptedGateway("NOTE a thought that waited")
    engine = make_engine(store, gateway)
    loop = make_loop(store, engine=engine, inner_life=True)
    faculty = il.InnerLife(loop)
    assert (await faculty.run())["skipped"] == "capped"

    #: the window moves past the six passes; nothing else changes.
    later = NOW + il.PASS_WINDOW_S + 1
    loop.now = lambda: later
    faculty.now = lambda: later
    got = await faculty.run()
    assert got.get("run_id"), got
    assert got["effects"]["NOTE"] == 1


def test_THE_DROPS_ARE_COUNTED_BY_REASON_not_as_a_bare_number(store):
    """Brief 186 step 4's instrument. The sixth live pass dropped one line
    and the row could only say `1`; a hallucinated mood tag, an invented
    moment and a resolution with no curiosity are three different repairs."""
    from mind.mood import tick as mood_tick

    mood_tick(store, NOW)
    text = "\n".join([
        "FEEL ecstatic 0.9",
        "IDEA something | whenever",
        "RESOLVE curiosity.nothing | https://example.invalid/x",
        "NOTE a real one",
    ])
    _r, effects, _p, _t = il.deliver.parse_output(text, effect_re=il.deliver.INNER_LIFE_RE)
    counts = il.apply_effects(store, effects, now=NOW, ideas_left=8)
    #: **TWO DROPS, NOT THREE, SINCE 189**: the IDEA with the invented moment
    #: is KEPT under the default and counted as its own outcome. This arm is
    #: left pointed at the same four lines on purpose -- the instrument 186
    #: built to tell three repairs apart now has to tell a DROP from a KEPT
    #: LINE THAT NEEDED HELP, which is the distinction the row exists for.
    assert counts["dropped"] == 2
    assert counts["drops"] == {
        "feel_unknown_tag": 1,
        "resolve_no_such_curiosity": 1,
    }
    assert counts["NOTE"] == 1
    assert counts["IDEA"] == 1 and counts["idea_default_moment"] == 1
    #: AND `idea_unknown_moment` IS GONE AS A REASON. Asserted by absence from
    #: the drops dict rather than by a zero, because a zero is what a reason
    #: that was never counted also reads as.
    assert "idea_unknown_moment" not in counts["drops"]


def test_A_LINE_THE_PARSER_REFUSES_IS_COUNTED_so_the_row_can_say_IT_TRIED():
    """A malformed line never reaches the applier, so `effects` and `dropped`
    both miss it: "the model wrote no IDEA" and "it wrote one the parser
    refused" were the same row. They are different findings about the model."""
    #: **`IDEA no pipe at all` IS NO LONGER MALFORMED** (189 step 1): the
    #: moment is optional, so that line is a kept idea with a defaulted
    #: moment. The arm keeps its subject -- a line that NAMES a kind and does
    #: not parse -- and uses a RESOLVE and a FEEL for it, because those two
    #: still refuse at the shape and the finding this test exists for ("the
    #: model wrote no X" against "it wrote one the parser refused") is about
    #: the distinction, not about the IDEA line.
    text = ("IDEA no pipe at all\nRESOLVE a key with no source\n"
            "FEEL calm not-a-number\nNOTE fine")
    _r, effects, _p, _t = il.deliver.parse_output(text, effect_re=il.deliver.INNER_LIFE_RE)
    assert [e["kind"] for e in effects] == ["IDEA", "NOTE"]
    assert il.deliver.malformed_effects(text, effect_re=il.deliver.INNER_LIFE_RE) == 2
    #: and a well-formed output counts zero, so the number is a reading and
    #: not a constant
    assert il.deliver.malformed_effects(
        "IDEA a thing | lull\nNOTE fine", effect_re=il.deliver.INNER_LIFE_RE) == 0


def test_THE_FRAME_ASKS_FOR_AN_IDEA_in_the_words_of_decision_71():
    """Six live passes produced feelings, notes and reflections and ZERO
    ideas. The frame listed IDEA among seven options and the trigger's line
    said only "think about what was said", so nothing ever asked for one."""
    assert "IDEA" in il.FRAME
    assert "worth returning to" in il.FRAME
    #: and the trigger that fired all six times asks for it too
    trigger = il.choose_trigger(
        il.Readings(scene_ended=True, scene_ts=TS), {"armed": {il.TRIGGER_ENDED: TS}},
        now=NOW)
    assert trigger is not None and "worth returning to later" in trigger.observation


# ------------------------------------------- 192 step 0: `last_pass_at`


def test_A_REFUSAL_AFTER_A_PASS_DOES_NOT_MOVE_THE_LAST_PASS_STAMP(store):
    """**Brief 192 step 0.** The fault 189 found and routed rather than fixed.

    `last_pass_at` passed no predicate, so post-186 -- when every refused tick
    writes its own `capped` row -- it answered with the newest row of ANY
    kind. The stamp it returned was the REFUSAL's, so `QUIET_MIN_GAP_S` was
    measured from the moment the faculty was turned away instead of from the
    last time it actually ran.

    The direction matters and it is the bad one: a refusal is written while
    the faculty is idle, so the reading suppresses the quiet trigger exactly
    when the robot has been doing nothing. The sibling `passes_this_hour`
    fails in the same shape toward capping itself harder; this one fails
    toward never getting started.
    """
    _pass_rows(store, 1, at=NOW - 900.0)
    #: a refused tick 60 s ago: newer than the pass, carrying no `run_id`,
    #: which is exactly what `_row` writes on a cap.
    store.append("ledger", {"source": il.LEDGER_SOURCE, "json": {
        "event": il.LEDGER_EVENT, "at": NOW - 60.0,
        "trigger": il.TRIGGER_QUIET, "capped": "passes", "effects": {}}},
        writer="test")

    got = il.last_pass_at(store, now=NOW)
    assert got == NOW - 900.0, (
        f"the last PASS is 900 s old; a refusal 60 s old is not a pass (got {got})")

    #: THE CONTROL, so the 900 cannot be a number produced by the reader
    #: ignoring the refusal row for some other reason: with the pass deleted
    #: and the same refusal in place, there is no last pass at all.
    store._conn.execute(
        "DELETE FROM ledger WHERE json_extract(json, '$.run_id') IS NOT NULL")
    assert il.last_pass_at(store, now=NOW) is None


def test_THE_QUIET_TRIGGER_IS_GATED_FROM_THE_PASS_and_not_from_the_refusal(store):
    """The consumer that motivated the fix, driven -- not just the helper.

    A unit test beside a fix agrees with the fix; this is the arm that can
    disagree, because `QUIET_MIN_GAP_S` is the only thing `last_pass_at`
    exists for. The pass is 1800 s old (exactly the gap, so the trigger is
    due) and the refusal is 60 s old (well inside it, so a reader that takes
    the refusal's stamp withholds the trigger).
    """
    write_restless(store, 0.9)
    _pass_rows(store, 1, at=NOW - il.QUIET_MIN_GAP_S)
    store.append("ledger", {"source": il.LEDGER_SOURCE, "json": {
        "event": il.LEDGER_EVENT, "at": NOW - 60.0,
        "trigger": il.TRIGGER_QUIET, "capped": "passes", "effects": {}}},
        writer="test")

    readings = il.take_readings(store, NOW)
    assert readings.last_pass_at == NOW - il.QUIET_MIN_GAP_S
    trigger = il.choose_trigger(readings, {}, now=NOW)
    assert trigger is not None and trigger.kind == il.TRIGGER_QUIET, (
        "the gap is measured from the last PASS, which is due; "
        "reading the refusal's stamp instead withholds the trigger")


def test_A_FALSY_RUN_ID_DOES_NOT_ERASE_THE_LAST_PASS(store):
    """**Why this step is not the one keyword the brief asked for.**

    `needs_run_id=True` left beside the old `limit=1` swaps a mild fault for
    a worse one. The SQL predicate is deliberately CONSERVATIVE
    (`IS NOT NULL`) and the Python filter is EXACT (`bool()`), so they
    disagree on a `run_id` of `""` or `0`; under `limit=1` the single row SQL
    returns is then dropped by Python and the function answers None.

    None is not "no recent pass" -- it is "never", and `_quiet_trigger` reads
    it as a free pass past the gap check. So one degenerate row would un-gate
    the trigger completely, which is strictly worse than the stale stamp this
    step set out to remove.

    No writer produces this row today (`_row` omits `run_id` on a refusal and
    `:1003` is the only site that sets it), so this is a guard against the
    writer changing rather than a bug being fixed -- which is why the arm
    seeds the row by hand and says so.
    """
    _pass_rows(store, 1, at=NOW - 900.0)
    for falsy in ("", 0):
        store.append("ledger", {"source": il.LEDGER_SOURCE, "json": {
            "event": il.LEDGER_EVENT, "at": NOW - 30.0,
            "trigger": il.TRIGGER_QUIET, "run_id": falsy, "effects": {}}},
            writer="test")

    got = il.last_pass_at(store, now=NOW)
    assert got == NOW - 900.0, (
        f"a falsy-but-present run_id must not erase the real pass (got {got!r}); "
        "None here would un-gate the quiet trigger entirely")


# ------------------------------- 197: the rows mean what they say


def test_A_CAP_CLEAR_ROW_CARRIES_ITS_OWN_NAME_not_the_quiet_triggers(store):
    """**197 step 1. The name collision gx10-1 measured.**

    `_cap_cleared` filed its row as `Trigger(TRIGGER_QUIET, 'the cap cleared')`,
    so the trigger-by-why cross-tab was 1:1 over all 33 rows --
    `quiet_pressure` <-> `'the cap cleared'` -- while the REAL quiet why
    (`restless %.2f and quiet`) had ZERO rows. Every count that read those 33
    as the quiet trigger firing was counting cap bookkeeping, and the trigger
    that has never fired looked like the second busiest.

    `cap_cleared` is deliberately NOT in `TRIGGERS`: it is not something that
    can fire, it is the record of an episode ending, and a name in the trigger
    table would be the same confusion one layer up.
    """
    loop = make_loop(store, engine=object(), inner_life=True)
    task = il.InnerLife(loop)
    task._capped_since = NOW - 300.0
    task._capped_ticks = 5
    task._cap_cleared(NOW)

    rows = [json.loads(r["json"]) if isinstance(r["json"], str) else r["json"]
            for r in store.query("ledger", order="id asc")]
    closes = [r for r in rows if r.get("capped") == "cleared"]
    assert len(closes) == 1, closes
    assert closes[0]["trigger"] == il.TRIGGER_CAP_CLEARED == "cap_cleared"
    assert closes[0]["trigger"] != il.TRIGGER_QUIET
    assert il.TRIGGER_CAP_CLEARED not in il.TRIGGERS
    #: the episode's own facts survive the rename
    assert closes[0]["ticks"] == 5 and closes[0]["for_s"] == 300.0


@pytest.mark.parametrize("reason,kind", [
    ("no engine", "no_engine"),
    ("resting", "resting"),
    ("a run is in flight", "in_flight"),
    ("held", "held"),
    ("47s since his last turn", "recent_turn"),
    ("something nobody declared", "other"),
])
def test_A_BLOCKING_REASON_IS_FOLDED_TO_A_KIND(reason, kind):
    """One reason embeds a NUMBER (`f"{since:.0f}s since his last turn"`), so a
    row carrying it verbatim would make the elapsed seconds part of the series
    key and split one reason into as many rows as there are values -- 195's
    `over the ephemeral budget (10)` fault in another writer."""
    assert il.InnerLife.block_kind(reason) == kind


async def test_A_BLOCKED_FIRING_LEAVES_A_ROW(store):
    """**197 step 2.** Until now a block wrote nothing, so the ledger could not
    tell "the trigger never fired" from "it fired and was blocked" -- an
    absence that read as the faculty being idle when it was being held.
    """
    write_scene(store, ended=True)
    loop = make_loop(store, engine=object(), inner_life=True)
    #: blocked by the engine being absent, the first clause of `_blocked`
    loop.engine = None
    got = await il.InnerLife(loop).run()
    assert got["skipped"] == "no engine"

    rows = [json.loads(r["json"]) if isinstance(r["json"], str) else r["json"]
            for r in store.query("ledger", order="id asc")]
    blocked = [r for r in rows if r.get("blocked")]
    assert len(blocked) == 1, blocked
    assert blocked[0]["blocked"] == "no_engine"
    assert blocked[0]["trigger"] == il.TRIGGER_ENDED
    #: counts and kinds only: no reason string travels
    assert "no engine" not in json.dumps(blocked[0])


# ------------------------------------------- the mull, the gate's own pass (202)
#
# RYAN-DECISIONS 83: "There should be no hard gate on inner life. ... No hard
# counters or timers, only triggers and pressure up or down on needs." So the
# pass is AFFORDED by the one gate every other want is priced by, and
# `InnerLife.mull` is what `social/perform.py` reaches at rung 6.


def _mood_anchor(store) -> float | None:
    from mind.common import as_float
    return as_float((read_state(store, "mind.mood") or {}).get("last_engaged_at"))


def _seed_mood(store, *, engaged_at: float):
    """A REAL mood state, built by its own tick and then aged.

    `mood.tick` writes the row; this moves the one field the ramp reads, which
    is what an hour of quiet would have done. A hand-written mood row would be
    fifteen invented fields, and `discharge_engagement` writes the whole row
    back.
    """
    from mind.common import write_state as _write
    from mind.mood import STATE as MOOD_STATE
    from mind.mood import tick as mood_tick

    mood_tick(store, NOW)
    state = read_state(store, MOOD_STATE) or {}
    state["last_engaged_at"] = engaged_at
    _write(store, MOOD_STATE, state, writer="test")
    assert _mood_anchor(store) == engaged_at


async def test_A_MULL_TAKES_THE_PASS_AND_DISCHARGES_THE_NEED(store):
    """202 steps 1 and 3, end to end through the real engine.

    **THE DISCHARGE IS THE POINT.** `mood.mark_engaged` is rule 41's op and it
    has had NO production caller since the port -- its own docstring names the
    fault it was written against ("boredom ... would never be relieved by the
    quiet self-directed work it triggers"), and before this a robot that had
    just spent two minutes thinking was exactly as restless afterwards. The
    anchor the restless ramp reads moves to the pass's own `now`, so the want
    that bought the pass is smaller the moment it lands -- with no counter.
    """
    _seed_mood(store, engaged_at=NOW - 4 * 3600.0)
    write_scene(store, ended=True)
    engine = make_engine(store, ScriptedGateway(
        GRAMMAR.replace("| lull", "| pause_after_speech")))
    loop = make_loop(store, engine=engine, inner_life=True)

    got = await il.InnerLife(loop).mull("act")
    assert got["run_id"] and got["discharged"] is True
    assert _mood_anchor(store) == NOW, "the engagement anchor did not move"

    #: AND THE ROW SAYS SO, because "did this pass discharge" is the question
    #: the first day's census asks and an absence cannot answer it.
    rows = [json.loads(r["json"]) if isinstance(r["json"], str) else r["json"]
            for r in store.query("ledger", order="id asc")]
    passes = [r for r in rows if r.get("event") == il.LEDGER_EVENT]
    assert len(passes) == 1 and passes[0]["discharged"] is True


async def test_A_REFUSED_ENGINE_CALL_DISCHARGES_NOTHING(store):
    """198's class, and the one distinction step 3 rests on.

    The faculty answered and the engine did not, so the need is exactly where
    it was and the want bids again. Discharging here would make an engine
    outage look, to the ramp, like an evening of thinking -- which is what
    results 198 measured from the other side: four receipt windows consumed
    all six of the inner life's hourly passes on connection refusals and the
    record said the outages cost nothing.
    """
    class ErroringEngine:
        """The run is ADMITTED and dies: 198's shape, not a refused submit.

        `TierUnavailable` reaches the faculty as a terminal `ERROR` row, which
        is why `DISCHARGING_STATES` is read off the OUTCOME and not off the
        run id -- `run_id` is truthy on every one of these.
        """

        def __init__(self):
            self.run_id = "iv-err"

        async def submit(self, turn):
            from brain.turn.states import Admission
            for st in ("PENDING", "ERROR"):
                store.append("runs", {"run_id": self.run_id,
                                      "session_id": "reachy-iv", "state": st},
                             writer="brain.turn.engine")
            return self.run_id, Admission.RUN_NOW

    _seed_mood(store, engaged_at=NOW - 4 * 3600.0)
    write_scene(store, ended=True)
    loop = make_loop(store, engine=ErroringEngine(), inner_life=True)

    got = await il.InnerLife(loop).mull("act")
    assert got["run_id"] == "iv-err" and got["state"] == "ERROR"
    assert got["discharged"] is False
    assert _mood_anchor(store) == NOW - 4 * 3600.0, "a dead engine discharged"
    rows = [json.loads(r["json"]) if isinstance(r["json"], str) else r["json"]
            for r in store.query("ledger", order="id asc")]
    passes = [r for r in rows if r.get("event") == il.LEDGER_EVENT]
    assert len(passes) == 1 and passes[0]["discharged"] is False

    #: **AND A SUBMIT THE ENGINE NEVER ADMITTED, the other half of the class.**
    class RefusingEngine:
        async def submit(self, turn):
            from brain.turn.states import Admission
            return None, Admission.DROPPED

    loop2 = make_loop(store, engine=RefusingEngine(), inner_life=True)
    write_scene(store, ended=False)
    write_scene(store, ended=True)
    again = await il.InnerLife(loop2).mull("act")
    assert "run_id" not in again and again["discharged"] is False
    assert _mood_anchor(store) == NOW - 4 * 3600.0


async def test_A_MULL_WITH_NOTHING_ARMED_IS_THE_QUIET_PASS(store):
    """No event pending: the pass is the quiet one, and that is not a default.

    `QUIET_FLOOR` and `QUIET_MIN_GAP_S` used to decide whether a quiet pass
    was worth taking. The VALUE term and `W_RECENCY` decide that now, before
    `perform` ever reaches here -- so by the time this runs the question has
    been answered and the only thing left to choose is what the pass is ABOUT.
    """
    _seed_mood(store, engaged_at=NOW - 4 * 3600.0)
    write_scene(store, ended=False)
    engine = make_engine(store, ScriptedGateway("I have nothing to add."))
    loop = make_loop(store, engine=engine, inner_life=True)
    assert il.choose_trigger(il.take_readings(store, NOW),
                             read_state(store, il.STATE) or {}, now=NOW) is None

    got = await il.InnerLife(loop).mull("act")
    assert got["trigger"] == il.TRIGGER_QUIET
    #: THE OBSERVATION IS THE ONE CONSTANT BOTH CALLERS USE, never a second
    #: spelling of the robot's own prompt.
    turn = il.InnerLife(loop).turn(il.quiet_trigger(0.9))
    assert turn.text == il.QUIET_OBSERVATION


async def test_A_MULL_WITH_AN_ARMED_EVENT_USES_IT_AND_DISARMS_IT(store):
    """An armed event is the OBSERVATION the pass starts from, and is spent."""
    _seed_mood(store, engaged_at=NOW - 4 * 3600.0)
    write_scene(store, ended=True)
    engine = make_engine(store, ScriptedGateway("I have nothing to add.", ""))
    loop = make_loop(store, engine=engine, inner_life=True)

    first = await il.InnerLife(loop).mull("act")
    assert first["trigger"] == il.TRIGGER_ENDED
    assert not (read_state(store, il.STATE) or {})["armed"].get(il.TRIGGER_ENDED)
    #: THE NEXT MULL IS THE QUIET ONE: the ending has been thought about, and
    #: the standing flag does not re-arm it.
    second = await il.InnerLife(loop).mull("act")
    assert second["trigger"] == il.TRIGGER_QUIET


async def test_A_MULL_ASKS_NO_DOOR_THE_GATE_ALREADY_OWNS(store):
    """**The whole of RYAN-DECISIONS 83 in one arm.**

    The robot is speaking and a run is in flight -- both of which make
    `run()`'s own `_blocked` refuse -- and the mull goes through, because by
    the time `perform` calls this the gate has ALREADY priced those states:
    speaking is its `speaking` refusal and `W_CONVERSING`, resting is its
    `depth > 0`. A second opinion here would be a second decider, which is
    exactly what `perform`'s own docstring refuses for speech.

    Driven against `run()` on the same store in the same breath, so the
    difference is the assertion and not a claim about one path.
    """
    _seed_mood(store, engaged_at=NOW - 4 * 3600.0)
    write_scene(store, ended=True)
    engine = make_engine(store, ScriptedGateway("I have nothing to add."))
    loop = make_loop(store, engine=engine, inner_life=True)
    loop._hold.hold("speaking", run_id="r1")
    assert loop.held() is True

    assert (await il.InnerLife(loop).run())["skipped"] == "held"
    got = await il.InnerLife(loop).mull("act")
    assert got.get("run_id"), "the mull asked a door the gate already owns"


async def test_A_MULL_WITH_NO_ENGINE_IS_A_NAMED_SKIP_AND_NOT_A_CRASH(store):
    """The engine check is not a door: there is nothing to submit to.

    An exception here would land in `perform`'s `except` and be recorded as
    `mull_failed`, which says the wiring is broken when the box simply has no
    engine.
    """
    _seed_mood(store, engaged_at=NOW - 4 * 3600.0)
    write_scene(store, ended=True)
    loop = make_loop(store, engine=None, inner_life=True)
    got = await il.InnerLife(loop).mull("act")
    assert got == {"skipped": "no engine", "discharged": False}
    assert _mood_anchor(store) == NOW - 4 * 3600.0
    #: **AND THE EVENT IS ARMED, because the arming happens BEFORE the engine
    #: is asked about.** An outage must not cost the faculty the events that
    #: happened during it: the level goes false again when the next scene row
    #: lands, and an edge nobody recorded is an edge lost.
    assert (read_state(store, il.STATE) or {})["armed"].get(il.TRIGGER_ENDED)


def test_THE_DISCHARGE_IS_FALSE_WITH_NO_MOOD_ROW_AND_INVENTS_NOTHING(store):
    """A box whose mood has never ticked has no anchor to move.

    Building a mood state here would have this faculty inventing the mood's
    whole row -- fifteen fields it knows nothing about -- as a side effect of
    thinking, which is the invented-shape fault with a writer's authority.
    """
    from mind.mood import STATE as MOOD_STATE
    from mind.mood import discharge_engagement

    assert read_state(store, MOOD_STATE) is None
    assert discharge_engagement(store, NOW) is False
    assert read_state(store, MOOD_STATE) is None


def test_MARK_ENGAGED_HAS_A_PRODUCTION_CALLER_AT_LAST(store):
    """Rule 41's op was declared and unwired since the port.

    By AST over `mind/` and `brain/`, because a substring would match this
    file's own prose and the docstrings that discuss it -- the same
    citation-versus-dependency distinction `tools/union_check.py` exists for.
    """
    import ast

    roots = [SRC / "mind/src/mind", SRC / "brain/src/brain"]
    callers = []
    for root in roots:
        for path in root.rglob("*.py"):
            tree = ast.parse(path.read_text())
            for node in ast.walk(tree):
                if (isinstance(node, ast.Call)
                        and isinstance(node.func, ast.Name)
                        and node.func.id == "mark_engaged"):
                    callers.append(f"{path.name}:{node.lineno}")
    assert callers, "`mark_engaged` has no production caller again"
    assert any(c.startswith("mood.py") for c in callers), callers


# ----------------------------- the block episode (gx10-1's find, 2026-10-16)


async def test_A_LONG_BLOCK_WRITES_ONE_ROW_AND_NOT_ONE_A_MINUTE(store):
    """**197's blocked row had no dedupe and the cap branch beside it did.**

    gx10-1 found it and verified both halves at the writer: `_row` has none of
    any kind, and the cap's guard really is per-episode. It is latent only
    because the quiet trigger has never fired (0 of 223 rows); 201 damps the
    night zero and makes it fire, and gx10-1's night arithmetic puts a 23:00
    anchor above `QUIET_FLOOR` from 01:36 and at 1.00 from 02:30 -- 384 of the
    night's 540 minutes, every one a `POLL_S` tick with `_asleep()` blocking.
    **~384 rows a night where there are zero now**, which would make the
    blocked rows outnumber every other kind in the table within a week and
    turn "it fired and was blocked" into a count of POLLS.

    Sixty blocked ticks, one row, and the count is on the return value where a
    census does not have to subtract it.
    """
    write_scene(store, ended=True)
    loop = make_loop(store, engine=object(), inner_life=True)
    loop._hold.hold("speaking", run_id="r1")
    faculty = il.InnerLife(loop)

    for _ in range(60):
        got = await faculty.run()
        assert got["skipped"] == "held"
    assert got["blocked_ticks"] == 60

    rows = [json.loads(r["json"]) if isinstance(r["json"], str) else r["json"]
            for r in store.query("ledger", order="id asc")]
    blocked = [r for r in rows if r.get("blocked")]
    assert len(blocked) == 1, f"{len(blocked)} rows for one block episode"
    assert blocked[0]["blocked"] == "held"
    #: AND THE EVENT IS STILL ARMED, which is what the episode is about.
    assert (read_state(store, il.STATE) or {})["armed"].get(il.TRIGGER_ENDED)


async def test_THE_BLOCK_EPISODE_CLOSES_WITH_ITS_LENGTH(store):
    """"Held for 54 minutes" is one fact, not fifty-four -- `_cap_cleared`'s
    own sentence, applied to the row that needed it."""
    write_scene(store, ended=True)
    engine = make_engine(store, ScriptedGateway("I have nothing to add."))
    loop = make_loop(store, engine=engine, inner_life=True)
    faculty = il.InnerLife(loop)
    loop._hold.hold("speaking", run_id="r1")
    for _ in range(3):
        assert (await faculty.run())["skipped"] == "held"
    #: TEN MINUTES OF BLOCK, so `for_s` is a length and not a rounding.
    faculty._blocked_since = NOW - 600.0

    #: THE BLOCK LIFTS and the pass it was holding happens, which is the path
    #: that closes the episode.
    loop._hold.release("speaking")
    assert (await faculty.run())["run_id"]

    rows = [json.loads(r["json"]) if isinstance(r["json"], str) else r["json"]
            for r in store.query("ledger", order="id asc")]
    cleared = [r for r in rows if r.get("blocked") == "cleared"]
    assert len(cleared) == 1
    assert cleared[0]["trigger"] == il.TRIGGER_BLOCK_CLEARED
    assert cleared[0]["block_kind"] == "held"
    assert cleared[0]["for_s"] == 600.0 and cleared[0]["ticks"] == 3
    #: **THE CLOSING ROW IS NOT FILED UNDER A TRIGGER'S NAME**, which is the
    #: fault 197 fixed for the cap: `_cap_cleared` had filed its row as
    #: `TRIGGER_QUIET` and made the trigger-by-why cross-tab 1:1 over all 33
    #: rows while the real quiet why had none.
    assert il.TRIGGER_BLOCK_CLEARED not in il.TRIGGERS


async def test_A_CHANGE_OF_REASON_IS_A_NEW_EPISODE_AND_NOT_A_LONGER_ONE(store):
    """`resting` then `held` is two facts about two reasons.

    Folding them would attribute the whole duration to whichever reason
    happened to be first, which is the same loss as a value getting into a
    series key -- 195's `over the ephemeral budget (10)`, from the other side.
    """
    write_scene(store, ended=True)
    loop = make_loop(store, engine=object(), inner_life=True, )
    faculty = il.InnerLife(loop)
    loop._hold.hold("speaking", run_id="r1")
    assert (await faculty.run())["skipped"] == "held"
    assert (await faculty.run())["skipped"] == "held"
    loop._hold.release("speaking")
    loop.engine = None
    assert (await faculty.run())["skipped"] == "no engine"

    rows = [json.loads(r["json"]) if isinstance(r["json"], str) else r["json"]
            for r in store.query("ledger", order="id asc")]
    opened = [r["blocked"] for r in rows if r.get("blocked")]
    assert opened == ["held", "cleared", "no_engine"], opened
    #: THE FIRST EPISODE'S TICK COUNT IS ITS OWN, not carried into the second.
    cleared = [r for r in rows if r.get("blocked") == "cleared"][0]
    assert cleared["ticks"] == 2 and cleared["block_kind"] == "held"


def test_EVERY_ROW_THIS_FACULTY_WRITES_IS_DEDUPED_OR_IS_A_PASS(store):
    """**THE PIN, by AST over every `self._row` call site.**

    gx10-1's find was one branch having a guard its neighbour did not, and
    nothing in the tree said the neighbour needed one. A sixth shape added
    without a guard fails here rather than arriving as a row a minute on his
    store -- which is `test_is_pass_is_a_positive_predicate_over_every_row_
    shape_task_191`'s denominator discipline pointed at the volume question
    instead of the content one.
    """
    import ast
    import inspect
    import textwrap

    src = textwrap.dedent(inspect.getsource(il.InnerLife))
    tree = ast.parse(src)
    sites = [n.lineno for n in ast.walk(tree)
             if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
             and n.func.attr == "_row"]
    #: Six: the block's open and its close, the cap's open and its close, the
    #: admission, and the pass itself. The first four are guarded by a
    #: per-episode `is None` test; the admission and the pass both end a tick
    #: that made a MODEL CALL, which is its own rate limit.
    assert len(sites) == 6, f"a row shape arrived without a decision: {sites}"
    guards = [n for n in ast.walk(tree) if isinstance(n, ast.Compare)
              and isinstance(n.ops[0], ast.Is)
              and ast.unparse(n).endswith("is None")]
    episode_guards = {ast.unparse(g.left) for g in guards}
    assert {"self._blocked_since", "self._capped_since"} <= episode_guards
