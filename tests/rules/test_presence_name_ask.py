"""TASK 133 PART B: the one fail-closed rule on the name-ask.

`brain/mind_loop/presence.name_ask_allowed`, and the one place it is actioned
(`MindLoop.tick_presence`, the branch before `engine.submit`).

THE FAULT, in Ryan's words on 2026-10-04 21:46Z: "The robot just asked for my
name, but I'm the only person in view", and "I'm fairly sure it was a phantom
second person. This has continued to occur since my last report." What spoke
was the naming (dwell) wake -- `wake` rows `unknown:450ed9:dwell` at
21:40:32.838Z and `unknown:496fdf:dwell` at 21:43:40.061Z -- about his OWN face,
re-entering view under a fresh anon key, 48 s and 5.3 s before the key migrated
to `id:Ryan`.

**EVERY ROW HERE COMES FROM A WRITER.** The room row is
`perception.room.RoomStage.payload` over a real `PeopleModel`; the gist fold is
`perception.gist.GistStage.fold` over a `GistResult` whose fields come from
`perception.gist.parse_answer` of a raw answer string; the wake row is
`perception.people.PersonsStage._wake_row` of a `perception.persons.Wake`,
appended through `perception.room.LedgerWakeSink`. Nothing below hand-writes a
dict shaped like a row: a reader's test that invents the shape passes for the
reader's own spelling and for nobody else's.

**Nothing here speaks.** The engine is a stub that records what it was handed;
the store is a SQLite file in `tmp_path`; no model is reached.

THE KNOB IS ALWAYS PASSED EXPLICITLY. `make_loop` takes `confirm` as a required
keyword, so no test here can be exercising a pipeline the dataclass default
chose for it -- on 2026-09-24 twenty test files exercised a branch the robot was
not running.
"""

from __future__ import annotations

import datetime as dt
import time
from typing import Any

import pytest
from brain.mind_loop import presence
from brain.mind_loop.loop import MindConfig, MindLoop
from brain.mind_loop.presence import WRITER
from brain.row_keys import (
    GIST_PEOPLE_IN_FRAME,
    GIST_TS,
    ROOM_GIST,
    ROOM_STATE_KEY,
    ROSTER_STATUS_UNKNOWN_STABLE,
)
from brain.store import Store
from perception.ingest_head import FrameSlot
from perception.people import PeopleModel, PersonEntity, PersonsStage
from perception.room import RoomStage

from perception import gist as gist_mod
from perception import persons as persons_mod
from perception import room as room_mod
from perception import track as track_mod

#: The wall clock, for the same reason `test_mind_presence_wakes` takes it: a
#: wake's age is measured against the `ledger` row's own `ts`, which the store
#: stamps at the insert, so a frozen `now` would make every wake years old.
NOW = time.time()

#: One monotonic reading, the way the tick takes one (`PeopleModel.now`).
MONO = 5000.0

#: The pid on the 2026-10-04 rows, carried through so the fixtures and the
#: incident are the same sequence rather than two.
PID = "450ed9"


def _iso(wall: float) -> str:
    return dt.datetime.fromtimestamp(wall, dt.UTC).strftime(
        "%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


@pytest.fixture
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as opened:
        yield opened


class StubEngine:
    """`submit`, recorded. Returns a run id and an admission, like the real one."""

    def __init__(self) -> None:
        self.turns: list = []

    async def submit(self, turn):
        self.turns.append(turn)
        return "rdeadbeef0001", "run_now"


class Sink:
    """Perception's two store legs onto a real `Store`.

    The two lines `tick.StoreSocket.append` and `.set` write and nothing else,
    so the rows below are perception's rows on the brain's store exactly as the
    deployed socket puts them there.
    """

    def __init__(self, store: Store) -> None:
        self.store = store

    def append(self, value: dict[str, Any], *, writer: str = room_mod.WRITER) -> None:
        self.store.append("ledger", {"source": "perception", "json": value},
                          writer=writer)

    def set(self, table: str, key: str, value: dict, *, writer: str) -> None:
        self.store.set(table, key, value, writer=writer)


def make_loop(store, *, engine=None, confirm: bool, now: float = NOW) -> MindLoop:
    """The mind loop with presence delivery armed and `confirm` as GIVEN."""
    return MindLoop(
        store=store,
        gateway=None,
        engine=engine,
        config=MindConfig(enabled=True, presence_wakes=True, intent_enabled=False,
                          presence_confirm=confirm),
        clock=lambda: now,
    )


# ======================================================================
# the writers
# ======================================================================


def gist_stage(count_line: str | None, *, frame_wall: float, mono: float = MONO,
               fold_age_s: float = 0.0):
    """A `GistStage` holding one real gist, built through `parse_answer`.

    `count_line` is what the model answered on the closed line -- None for an
    answer that carried no such line at all. `fold_age_s` ages `last_good_at`
    (the stage's own monotonic bookkeeping) WITHOUT moving the frame's `ts`,
    which is how the two can be made to disagree on purpose.
    """
    raw = "A man sits at a desk." + (f"\n{count_line}" if count_line else "")
    answer = gist_mod.parse_answer(raw)
    result = gist_mod.GistResult(
        ts=_iso(frame_wall), text=answer.text, ok=True, tier="b",
        activity=answer.activity, interruptible=answer.interruptible,
        activity_raw=answer.activity_raw, people_in_frame=answer.people_in_frame,
    )
    stage = gist_mod.GistStage(None, clock=lambda: mono, start=False,
                               yield_to_speech=False, onset_enabled=False)
    stage.last_good, stage.last_good_at = result, mono - fold_age_s
    return stage


def people_model(*, anon_status: str = ROSTER_STATUS_UNKNOWN_STABLE,
                 ryan_in_view: bool = False, ryan_at_all: bool = True,
                 anon_at_all: bool = True) -> PeopleModel:
    """The room model of the 2026-10-04 asks: his own face under a fresh anon
    key, and `id:Ryan` identified within the last two minutes.

    `identity_last_seen` is set because it is the model's own memory of when a
    NAME was last seen (`PeopleModel.sight` fills it on the deployed tick), and
    it is what `identity_states` reads to call a name `uncertain` -- "confirmed
    within `IDENTITY_LINGER_S` and some unresolved track is in frame".
    """
    people = PeopleModel()
    if anon_at_all:
        people.entities[f"anon:{PID}"] = PersonEntity(
            key=f"anon:{PID}", track_id="t1", first_seen=MONO - 25.0,
            last_seen=MONO, pid=PID, status=anon_status, confidence=0.9,
            bbox=(100.0, 100.0, 300.0, 400.0))
    if ryan_at_all:
        seen = MONO if ryan_in_view else MONO - 120.0
        people.entities["id:Ryan"] = PersonEntity(
            key="id:Ryan", track_id="t0", first_seen=MONO - 600.0, last_seen=seen,
            identity="Ryan", pid="d03af7", status=track_mod.STATUS_KNOWN,
            bbox=(600.0, 100.0, 800.0, 400.0))
        people.identity_last_seen["Ryan"] = seen
    return people


def write_room(store, people: PeopleModel, gist: Any, *, wall: float = NOW) -> dict:
    """`state.room_now`, from `RoomStage.payload`, through perception's own set."""
    stage = RoomStage(PersonsStage(faces=None, people=people), store=Sink(store),
                      entities=False, gist=gist, wall=lambda: wall)
    slot = FrameSlot(frame=None, fresh=True, age_s=0.1, camera="ok", camera_ok=True,
                     dark_s=0.0, frozen_s=0.0)
    row = stage.payload(slot, people.snapshot(MONO), mono=MONO, wall=wall)
    store.set("state", ROOM_STATE_KEY, {"json": row}, writer=room_mod.WRITER)
    return row


def write_dwell_wake(store, *, pid: str = PID, dwell_s: float = 20.1) -> None:
    """One `unknown:<pid>:dwell` row: perception's payload through its own sink."""
    wake = persons_mod.Wake(pid=pid, dwell_s=dwell_s, at=MONO)
    room_mod.LedgerWakeSink(Sink(store)).deliver(PersonsStage._wake_row(wake))


def write_arrival_wake(store, *, name: str = "Ryan") -> None:
    """The arrival wake, which this rule must never touch. The row is the one
    perception writes (`docs/results/31`'s id 46130 shape), through the same
    sink, with `kind` built from the identity exactly as `people.py` builds it.
    """
    room_mod.LedgerWakeSink(Sink(store)).deliver(
        {"kind": f"arrival:{name}", "identity": name, "key": f"id:{name}",
         "away_s": 900.0, "at": MONO, "source": "perception"})


async def deliver(store, *, confirm: bool, engine: StubEngine | None = None):
    """Run one delivery tick over the rows already written. (engine, loop, result).

    THE CURSOR IS PLACED BEHIND THE ROWS through the consumer's own writer, and
    not by running an initialising tick first: that tick adopts
    `presence.newest_id`, so a tick taken after the wake row was written skips
    the very row the test wrote (`scanned: 0`, which looks exactly like a
    refusal and is not one).
    """
    engine = engine or StubEngine()
    loop = make_loop(store, engine=engine, confirm=confirm)
    presence.save_cursor(store, now=NOW, last=0, enabled=True)
    return engine, loop, await loop.tick_presence()


def wake_rows(store) -> list[dict]:
    """The consumer's own `wake_delivered` rows, oldest first.

    `source` is `perception` and `writer` is `brain.mind_loop` -- the row is
    about what the robot saw and reads as one story beside the wake it answers
    (`presence.record`'s own docstring), so it is NOT found by source alone.
    """
    rows = store.query("ledger", where={"writer": WRITER}, order="id asc")
    return [r["json"] for r in rows if (r["json"] or {}).get("event") == "wake_delivered"]


# ======================================================================
# SEQUENCE 1: he left view, his own face came back as a fresh anon key
# ======================================================================


@pytest.mark.asyncio
async def test_sequence_1_one_in_frame_with_ryan_identified_is_NO_ASK(store):
    """THE 2026-10-04 ASKS, AS A SEQUENCE. One person in frame, one identified
    within the last ten minutes: that one person IS the identified one, whatever
    the key says, so nobody is asked their name."""
    people = people_model(ryan_in_view=False)
    row = write_room(store, people, gist_stage("people_in_frame: 1", frame_wall=NOW - 5.0))
    #: The room model really is in the state the incident was in: one unresolved
    #: track in frame, the name NOT in view but confirmed inside the linger.
    assert row["identity_states"] == {"Ryan": "uncertain"}
    assert row[ROOM_GIST][GIST_PEOPLE_IN_FRAME] == 1
    write_dwell_wake(store)

    engine, _loop, result = await deliver(store, confirm=True)

    assert engine.turns == []
    assert result["consumed"] == 1
    assert result["woke"] is None
    rows = wake_rows(store)
    assert len(rows) == 1
    assert rows[0]["spoke"] is False
    assert rows[0]["why"] == "unconfirmed: 1 in frame, 1 identified"


@pytest.mark.asyncio
async def test_sequence_1_the_later_migration_is_unaffected(store):
    """The refusal consumes the wake and touches nothing else: the
    `person.key_migrated` row that lands 5-48 s later is perception's, is not a
    wake, and is read past rather than consumed as one."""
    write_room(store, people_model(), gist_stage("people_in_frame: 1", frame_wall=NOW - 5.0))
    write_dwell_wake(store)
    engine, loop, _first = await deliver(store, confirm=True)

    #: perception's own row, written after the refusal, through the same sink.
    Sink(store).append({"event": "person.key_migrated", "key": "id:Ryan",
                        "retired_from": f"anon:{PID}", "was_key": "tr:d03af7",
                        "pid": PID}, writer=room_mod.WRITER)
    second = await loop.tick_presence()

    assert engine.turns == []
    assert second["consumed"] == 0          # not a wake, so not consumed
    migrated = [r["json"] for r in store.query("ledger", where={"source": "perception"},
                                               order="id asc")
                if (r["json"] or {}).get("event") == "person.key_migrated"]
    assert len(migrated) == 1 and migrated[0]["key"] == "id:Ryan"


# ======================================================================
# SEQUENCE 2: a real second person
# ======================================================================


@pytest.mark.asyncio
async def test_sequence_2_two_in_frame_one_identified_DOES_ask(store):
    """The rule is not a mute button. Two people in frame and one of them
    identified is a stranger beside somebody known, which is the one case the
    dwell wake exists for."""
    row = write_room(store, people_model(ryan_in_view=True),
                     gist_stage("people_in_frame: 2", frame_wall=NOW - 5.0))
    assert row["identity_states"] == {"Ryan": "present"}
    write_dwell_wake(store)

    engine, _loop, result = await deliver(store, confirm=True)

    assert len(engine.turns) == 1
    assert f"[LOOK:{PID}]" in engine.turns[0].text
    assert result["woke"]["wake"] == f"unknown:{PID}:dwell"
    assert wake_rows(store)[0]["spoke"] is True


# ======================================================================
# SEQUENCE 3: a phantom key beside a person who IS in view
# ======================================================================


@pytest.mark.asyncio
async def test_sequence_3_a_phantom_key_with_one_in_frame_is_NO_ASK(store):
    """Results 133 A.4's case, and the reason the roster cannot be the
    confirmation: the detector tracked a face that is not a person, so the
    roster holds TWO keys while the frame holds one human."""
    row = write_room(store, people_model(ryan_in_view=True),
                     gist_stage("people_in_frame: 1", frame_wall=NOW - 5.0))
    assert len(row["roster"]) == 2 and row["n_present"] == 2
    write_dwell_wake(store)

    engine, _loop, _result = await deliver(store, confirm=True)

    assert engine.turns == []
    assert wake_rows(store)[0]["why"] == "unconfirmed: 1 in frame, 1 identified"


# ======================================================================
# SEQUENCE 4: a stale frame
# ======================================================================


@pytest.mark.asyncio
async def test_sequence_4_a_stale_frame_is_NO_ASK(store):
    """TWO people in frame -- the count that would otherwise ask -- off a frame
    400 s old. A count is only as good as the frame's age, and the age is read."""
    row = write_room(store, people_model(ryan_in_view=True),
                     gist_stage("people_in_frame: 2", frame_wall=NOW - 400.0))
    assert row[ROOM_GIST][GIST_PEOPLE_IN_FRAME] == 2
    write_dwell_wake(store)

    engine, _loop, _result = await deliver(store, confirm=True)

    assert engine.turns == []
    assert wake_rows(store)[0]["why"] == "unconfirmed: frame 400s old"


@pytest.mark.asyncio
async def test_the_age_is_the_frames_own_ts_and_not_the_folds_age_s(store):
    """THE TRAP THIS CLOSES, and the fold below really is built this way: the
    stage's `age_s` is perception's age AT PUBLISH, so a fold can carry
    `age_s: 0.0` beside a `ts` from four hundred seconds ago. `social/scene.py`
    states the same rule for the same fold; both re-derive from `ts`."""
    row = write_room(store, people_model(ryan_in_view=True),
                     gist_stage("people_in_frame: 2", frame_wall=NOW - 400.0,
                                fold_age_s=0.0))
    assert row[ROOM_GIST]["age_s"] == 0.0
    verdict = presence.name_ask_allowed(row, pid=PID, now_wall=NOW)
    assert verdict.allow is False
    assert verdict.frame_age_s is not None and verdict.frame_age_s > 399.0


@pytest.mark.asyncio
async def test_a_frame_stamped_ahead_of_the_clock_is_NO_ASK(store):
    """An age computed against a clock that is not this one is not an age."""
    row = write_room(store, people_model(ryan_in_view=True),
                     gist_stage("people_in_frame: 2", frame_wall=NOW + 300.0))
    verdict = presence.name_ask_allowed(row, pid=PID, now_wall=NOW)
    assert verdict.allow is False
    assert "ahead of the clock" in verdict.why


# ======================================================================
# SEQUENCE 5 and 6: no frame, and an answer that did not answer
# ======================================================================


@pytest.mark.asyncio
async def test_sequence_5_no_gist_fold_at_all_is_NO_ASK(store):
    """Perception withholds the fold past 180 s (rules 9), and every
    `state.room_now` row written before this task carries no count either. Both
    are the same fact -- there is no frame -- and both refuse."""
    stale = gist_stage("people_in_frame: 2", frame_wall=NOW - 5.0, fold_age_s=400.0)
    row = write_room(store, people_model(ryan_in_view=True), stale)
    assert row[ROOM_GIST] is None
    write_dwell_wake(store)

    engine, _loop, _result = await deliver(store, confirm=True)

    assert engine.turns == []
    assert wake_rows(store)[0]["why"] == "unconfirmed: no gist fold"


@pytest.mark.parametrize(("answered", "why"), [
    ("people_in_frame: several", "a word where an integer was asked for"),
    ("people_in_frame:", "the key with no value -- the ceiling cut"),
    ("people_in_fra", "the key half-written -- the ceiling cut earlier"),
    ("people_in_frame: 1.5", "not a whole number of people"),
    ("people_in_frame: two", "the number spelled as a word"),
])
@pytest.mark.asyncio
async def test_sequence_6_a_parse_failure_is_NO_ASK(store, answered, why):
    """Results 132 A4 measured this field unparseable on 2 of 40 answers, both
    misses parse failures and never a different count -- so it is unreliable PER
    READING and the rule may never guess. `None` is NO READING: not zero, not
    one."""
    row = write_room(store, people_model(ryan_in_view=True),
                     gist_stage(answered, frame_wall=NOW - 5.0))
    assert row[ROOM_GIST][GIST_PEOPLE_IN_FRAME] is None, why
    #: and the unparseable line never reaches the model inside the sentence
    assert "people_in_frame" not in row[ROOM_GIST]["text"]
    write_dwell_wake(store)

    engine, _loop, _result = await deliver(store, confirm=True)

    assert engine.turns == []
    assert wake_rows(store)[0]["why"] == "unconfirmed: no people_in_frame reading"


# ======================================================================
# the arrival greeting is untouched
# ======================================================================


@pytest.mark.asyncio
async def test_the_arrival_wake_still_greets_with_the_rule_armed(store):
    """`arrival:<name>` is not a name-ask: greeting somebody already identified
    needs no evidence that somebody is there. The room below is the one that
    refuses every dwell wake, and the greeting goes out of it."""
    write_room(store, people_model(), gist_stage("people_in_frame: 1", frame_wall=NOW - 5.0))
    write_arrival_wake(store)

    engine, _loop, result = await deliver(store, confirm=True)

    assert len(engine.turns) == 1
    assert result["woke"]["wake"] == "arrival:Ryan"


# ======================================================================
# the knob
# ======================================================================


@pytest.mark.asyncio
async def test_with_the_knob_OFF_the_wake_asks_exactly_as_it_did_before(store):
    """THE DEFAULT IS THE WAY BACK, and this is what it goes back to: the robot
    Ryan heard on 2026-10-04. One env line, not a revert."""
    write_room(store, people_model(), gist_stage("people_in_frame: 1", frame_wall=NOW - 5.0))
    write_dwell_wake(store)

    engine, _loop, _result = await deliver(store, confirm=False)

    assert len(engine.turns) == 1
    assert f"[LOOK:{PID}]" in engine.turns[0].text


def test_the_knob_is_off_in_the_dataclass_and_in_an_empty_environment():
    assert MindConfig().presence_confirm is False
    assert MindConfig.from_env({}).presence_confirm is False


@pytest.mark.parametrize("raw", ["1", "true", "TRUE", "yes", "on", " on "])
def test_the_knob_is_an_allowlist_ON(raw):
    assert MindConfig.from_env({"BRAIN_PRESENCE_CONFIRM": raw}).presence_confirm is True


@pytest.mark.parametrize("raw", ["0", "off", "false", "no", "", "maybe", "ON ;", "2"])
def test_the_knob_is_an_allowlist_OFF(raw):
    """A DENYLIST WOULD BE ON FOR EVERY ONE OF THESE BUT TWO. `app._flag` is a
    denylist and is deliberately not used for this knob."""
    assert MindConfig.from_env({"BRAIN_PRESENCE_CONFIRM": raw}).presence_confirm is False


@pytest.mark.asyncio
async def test_health_says_whether_the_rule_is_armed(store):
    loop = make_loop(store, confirm=True)
    assert loop.health()["presence_wakes"]["confirm"] is True
    assert make_loop(store, confirm=False).health()["presence_wakes"]["confirm"] is False


# ======================================================================
# the second half of the rule: the key must not still be resolving
# ======================================================================


@pytest.mark.asyncio
async def test_a_key_still_identifying_is_NO_ASK_even_with_two_in_frame(store):
    """`identifying` is the bank still being consulted -- a migration pending --
    and it is the status Ryan's re-entering face wears while the embedder
    accumulates. Two in frame and one identified would otherwise ask."""
    people = people_model(anon_status=track_mod.STATUS_IDENTIFYING, ryan_in_view=True)
    row = write_room(store, people, gist_stage("people_in_frame: 2", frame_wall=NOW - 5.0))
    write_dwell_wake(store)

    engine, _loop, _result = await deliver(store, confirm=True)

    assert engine.turns == []
    assert wake_rows(store)[0]["why"] == "unconfirmed: the key is still resolving"
    assert row["roster"][0]["status"] == track_mod.STATUS_IDENTIFYING


@pytest.mark.asyncio
async def test_a_key_that_already_has_an_identity_is_NO_ASK(store):
    """The migration has landed and the wake is still in the queue: there is
    nobody left to ask."""
    people = people_model(anon_at_all=False, ryan_in_view=True)
    people.entities["id:Ryan"].pid = PID
    row = write_room(store, people, gist_stage("people_in_frame: 2", frame_wall=NOW - 5.0))
    assert row["roster"][0]["pid"] == PID
    verdict = presence.name_ask_allowed(row, pid=PID, now_wall=NOW)
    assert verdict.allow is False
    assert verdict.why == "the key already has an identity"


@pytest.mark.asyncio
async def test_no_roster_entry_for_the_wakes_pid_is_NO_ASK(store):
    """The room model is not publishing the key the wake is about, so nothing
    can be known about it and nothing is asked."""
    row = write_room(store, people_model(anon_at_all=False, ryan_in_view=True),
                     gist_stage("people_in_frame: 2", frame_wall=NOW - 5.0))
    verdict = presence.name_ask_allowed(row, pid=PID, now_wall=NOW)
    assert verdict.allow is False
    assert verdict.why == "no roster entry for the key"


# ======================================================================
# the arithmetic, and the shapes that must not raise
# ======================================================================


@pytest.mark.parametrize(("count", "identified", "allow"), [
    (0, 0, False),   # an empty frame asks nobody anything
    (1, 0, True),    # one person in frame and nobody identified: a stranger
    (1, 1, False),   # Ryan's fault
    (2, 1, True),    # a real second person
    (2, 2, False),
    (3, 2, True),
])
def test_the_comparison_is_EXCEEDS_and_not_at_least(count, identified, allow):
    """`>` and never `>=`. With `>=`, one person in frame and one identified --
    the 2026-10-04 asks exactly -- would pass."""
    room = _room_like(count=count, identified=identified)
    assert presence.name_ask_allowed(room, pid=PID, now_wall=NOW).allow is allow


def _room_like(*, count: int, identified: int) -> dict:
    """A room row built by the writers, with `identified` names in view.

    The only hand-made thing here is how many ENTITIES the model holds; every
    key of the row still comes out of `RoomStage.payload`.
    """
    people = PeopleModel()
    people.entities[f"anon:{PID}"] = PersonEntity(
        key=f"anon:{PID}", track_id="t1", first_seen=MONO - 25.0, last_seen=MONO,
        pid=PID, status=ROSTER_STATUS_UNKNOWN_STABLE, bbox=(10.0, 10.0, 30.0, 40.0))
    for i in range(identified):
        name = f"Person{i}"
        people.entities[f"id:{name}"] = PersonEntity(
            key=f"id:{name}", track_id=f"t{i + 2}", first_seen=MONO - 600.0,
            last_seen=MONO, identity=name, pid=f"p{i}",
            status=track_mod.STATUS_KNOWN, bbox=(50.0, 10.0, 70.0, 40.0))
        people.identity_last_seen[name] = MONO
    stage = RoomStage(PersonsStage(faces=None, people=people), store=None,
                      entities=False,
                      gist=gist_stage(f"people_in_frame: {count}", frame_wall=NOW - 5.0))
    slot = FrameSlot(frame=None, fresh=True, age_s=0.1, camera="ok", camera_ok=True,
                     dark_s=0.0, frozen_s=0.0)
    return stage.payload(slot, people.snapshot(MONO), mono=MONO, wall=NOW)


@pytest.mark.parametrize("room", [
    None, {}, "a string", 7, {ROOM_GIST: None}, {ROOM_GIST: "text"},
    {ROOM_GIST: {}}, {ROOM_GIST: {GIST_TS: "not a time"}},
    {ROOM_GIST: {GIST_TS: None, GIST_PEOPLE_IN_FRAME: 9}},
])
def test_no_shape_raises_and_every_unknown_refuses(room):
    """A reader that can raise on a shape it did not expect is a reader that
    fails OPEN the first time perception writes something new."""
    verdict = presence.name_ask_allowed(room, pid=PID, now_wall=NOW)
    assert verdict.allow is False
    assert verdict.why


def test_a_true_count_is_not_a_count():
    """`isinstance(True, int)` is True in Python, and `True > 0` is True, so a
    boolean on this key would read as one person in frame."""
    room = {ROOM_GIST: {GIST_TS: _iso(NOW), GIST_PEOPLE_IN_FRAME: True},
            "identity_states": {}}
    assert presence.name_ask_allowed(room, pid=PID, now_wall=NOW).allow is False


def test_a_missing_identity_census_refuses_rather_than_counting_zero(store):
    """With no census the denominator is unknown, and an unknown denominator is
    not zero -- which is the direction that would ask."""
    row = write_room(store, people_model(ryan_in_view=True),
                     gist_stage("people_in_frame: 1", frame_wall=NOW - 5.0))
    row.pop("identity_states")
    verdict = presence.name_ask_allowed(row, pid=PID, now_wall=NOW)
    assert verdict.allow is False
    assert verdict.why == "no identity census"


def test_the_verdict_carries_counts_and_never_a_name(store):
    """The `why` goes on a `wake_delivered` row and is read out of the store."""
    row = write_room(store, people_model(), gist_stage("people_in_frame: 1",
                                                       frame_wall=NOW - 5.0))
    verdict = presence.name_ask_allowed(row, pid=PID, now_wall=NOW)
    assert "Ryan" not in verdict.why
    assert PID not in verdict.why
    assert row[ROOM_GIST]["text"] not in verdict.why
    assert verdict.people_in_frame == 1 and verdict.identified == 1


# ======================================================================
# which wake is a name-ask
# ======================================================================


@pytest.mark.parametrize(("kind", "pid"), [
    (f"unknown:{PID}:dwell", PID),
    ("unknown:15b0c1:dwell", "15b0c1"),
    ("arrival:Ryan", None),
    ("arrival:unknown:x:dwell", None),
    ("unknown::dwell", None),
    ("unknown:450ed9:dwell:extra", None),
    ("unknown:450ed9", None),
    ("unknown:a b:dwell", None),
    ("", None),
    (None, None),
])
def test_only_the_dwell_kind_is_a_name_ask(kind, pid):
    """ONE DECLARATION: `vocabulary` writes the sentence off the same reading,
    so a kind cannot be a name-ask to one and not to the other."""
    assert presence.dwell_kind_pid(kind) == pid


def test_the_vocabulary_and_the_gate_recognise_the_same_kinds():
    """Every kind that `vocabulary` turns into the dwell SENTENCE is a kind the
    gate recognises as a name-ask, and no other kind is."""
    for kind in (f"unknown:{PID}:dwell", "unknown:15b0c1:dwell", "arrival:Ryan",
                 "unknown::dwell", "nonsense", "unknown:a b:dwell"):
        said = presence.vocabulary(kind, {})
        asks = said is not None and said[0].startswith(presence.DWELL_PREFIX)
        assert asks is (presence.dwell_kind_pid(kind) is not None), kind


# ======================================================================
# the bounds, stated
# ======================================================================


def test_the_freshness_bound_is_the_wakes_own_staleness_bound():
    """One number, not two: a frame older than the oldest wake this consumer
    would speak cannot be evidence about that wake."""
    assert presence.CONFIRM_MAX_FRAME_AGE_S == presence.MAX_AGE_S == 120.0


def test_the_freshness_bound_is_tighter_than_the_folds_own():
    """Perception withholds the fold past 180 s; this refuses it at 120 s. The
    two can never disagree about which direction is safe."""
    from brain.context.blocks import GIST_MAX_AGE_S

    assert presence.CONFIRM_MAX_FRAME_AGE_S < GIST_MAX_AGE_S


def test_the_askable_status_is_an_allowlist_of_one_and_is_the_writers_word():
    assert presence.CONFIRM_ASKABLE_STATUS == track_mod.STATUS_UNKNOWN_STABLE
    assert presence.CONFIRM_ASKABLE_STATUS == ROSTER_STATUS_UNKNOWN_STABLE
    #: every other status perception can write is a refusal, by construction
    for status in (track_mod.STATUS_IDENTIFYING, track_mod.STATUS_KNOWN,
                   track_mod.STATUS_UNCERTAIN):
        assert status != presence.CONFIRM_ASKABLE_STATUS


def test_the_dwell_floor_is_perceptions_and_is_not_tuned_here():
    """`ANON_WAKE_DWELL_S` is not touched by this task: the wake still fires
    when it fired, and what changed is whether it speaks."""
    assert persons_mod.ANON_WAKE_DWELL_S == 20.0
    assert track_mod.IDENTITY_LINGER_S == 600.0
