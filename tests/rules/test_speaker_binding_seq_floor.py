"""`speaker_bindings.seq_floor`: which turns a binding is allowed to speak for.

The rule is `docs/rules/mind-faculties.md` s8's, written down on 2026-07-02 and
hardened to fail closed on 2026-07-03: the mint's quote rides only if the source
turn resolves to Ryan, "direct `speaker == ryan` or the latest binding with
`seq_floor <= seq`". The second half of that sentence had **never run**. Task 34
Part C found it and recorded it rather than fixing it: `mind.intentions.
speaker_is_ryan` read `row["seq_floor"]` from a `speaker_bindings` row whose
columns are `name`, `face_id`, `confidence`, `bound_by` and nothing else, so the
field was always `None` and every binding claimed every turn, including the ones
spoken before the person had been identified at all.

WHY THE FLOOR IS A TURN SEQUENCE AND NOT A CLOCK. `turn_seq` is the per-session
counter the store already writes on every turn row and the body protocol already
echoes; `speaker_relabel.seq_floor` has carried the same quantity on the wire
since task 08 ("first store seq this binding applies to"), and the console has
derived one for the frame it broadcasts without ever storing it. Migration 0013
stores it, so the wire and the store agree for the first time.

THE ORDER THAT MATTERS. A binding written *during* a turn claims that turn --
that is `bind_speaker_to_face`, which runs in `_drive` before the turn row is
persisted, precisely so the name reaches the `user_message` frame. A binding
written *after* a turn does not reach back for it, which is this file.

WHAT PART C.2 DID TO THIS FILE, SAID PLAINLY. The key became
`<speaker_epoch>:<turn_seq>:<speaker_N>`, so a binding is reachable by exactly
one turn and `seq_floor` is that turn's own sequence. **The floor comparison is
therefore a tautology on every row a live writer produces**, and the tests below
say so rather than pretending otherwise. It is kept, and worth keeping, for
three reasons: it is the rule as s8 writes it; it still refuses a row that
arrives with no floor at all, which is the fail-closed half; and it is the one
check that would catch a writer whose key and floor disagreed. What now does
the work the floor used to do is the KEY -- a later turn cannot read an earlier
turn's binding because it cannot build its key.
"""

from __future__ import annotations

import json
import sqlite3
import time
from pathlib import Path

import pytest
from brain.store import Store
from brain.turn import ManualClock, RunEngine, Turn
from brain.turn import binder as binder_mod

from mind import intentions as mind_intentions

EPOCH = "f3484d44"
SESSION = "reachy"
MIGRATION = (Path(binder_mod.__file__).resolve().parents[1]
             / "store" / "migrations" / "0013_speaker_binding_seq_floor.sql")


@pytest.fixture
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as opened:
        yield opened


class Sink:
    def __init__(self) -> None:
        self.frames: list[tuple[str, dict]] = []

    def __call__(self, session_id: str, frame: dict) -> None:
        self.frames.append((session_id, dict(frame)))


def engine_for(store, feed=None):
    return RunEngine(
        store=store,
        gateway=None,
        broadcast=Sink(),
        clock=ManualClock(1_000.0),
        face_binder=None if feed is None else binder_mod.FaceSpeakerBinder(feed),
    )


def a_turn(store, seq: int, *, speaker: str = "speaker_1", epoch: str = EPOCH,
           text: str = "I'll water the plants") -> None:
    store.append("turns", {"session_id": SESSION, "turn_seq": seq, "role": "user",
                           "text": text, "speaker": speaker, "speaker_epoch": epoch,
                           "source": "voice"}, writer="test")


def turn_rows(store) -> list[dict]:
    return store.query("turns", where={"session_id": SESSION}, order="turn_seq asc")


def faces(tmp_path, *, pid="450ed9", label=""):
    path = tmp_path / "faces.json"
    path.write_text(json.dumps({
        "ts": time.time(),
        "faces": [{"track_id": 0, "status": "known" if label else "unknown",
                   "label": label, "pid": pid, "attentive": True,
                   "bbox": [1, 2, 3, 4], "landmarks": None}],
    }))
    return path


# --------------------------------------------------------------------------
# the rule
# --------------------------------------------------------------------------


def test_a_binding_cannot_claim_a_turn_earlier_than_its_own_floor(store):
    """THE ONE THAT MATTERS, driven through the writer the robot really uses.

    A turn is spoken at sequence N by a voice nobody has named. Some time
    later -- the Pi's ASD binder votes, the camera finally locks the face, or
    Ryan relabels the speaker in the console -- a binding says that voice is
    Ryan. It is Ryan *from now on*. The turn at N was spoken by a person the
    robot had not identified, and the mint must not render it as "Ryan said",
    because what the fired ask puts in front of him is his own words in quotes.

    Nothing here asserts on the helper: the binding is written by
    `RunEngine.bind_speaker` -- the `chat.bind` path -- and the two turns are
    read back out of the `turns` table, so the sequence the gate compares is
    the one the store actually holds.
    """
    a_turn(store, 3548, text="What do you mean?")
    engine = engine_for(store)
    # Part C.2: the vote is about the newest turn carrying this tag, so it is
    # 3548's binding and it is written with 3548 in the key.
    assert engine.bind_speaker(SESSION, "speaker_1", "Ryan", speaker_epoch=EPOCH)
    a_turn(store, 3549, text="I'll water the plants tonight")

    earlier, later = turn_rows(store)
    assert earlier["turn_seq"] == 3548 and later["turn_seq"] == 3549
    assert mind_intentions.speaker_is_ryan(store, earlier) is True, (
        "the vote is about the turn he had just spoken, and that turn is his")
    assert mind_intentions.speaker_is_ryan(store, later) is False, (
        "and it does NOT reach forward either: 3549 has its own key, and "
        "whoever the diarizer numbers 1 on it gets no name from this row")

    row = store.get("speaker_bindings", f"{EPOCH}:3548:speaker_1")
    assert row["seq_floor"] == 3548, (
        "the floor is the turn in the key: one number, not two")


def test_the_floor_admits_the_turn_the_binding_was_made_on(store, tmp_path):
    """The face binder binds mid-drive, and that turn is the person's own.

    `_drive` calls `bind_speaker_to_face` before `_persist_user_turn` so the
    name can reach the `user_message` frame of the very turn being spoken. The
    floor must therefore admit that turn -- a guard that refused it would make
    the robot disown the sentence it is answering.
    """
    a_turn(store, 10, text="earlier, before anybody was bound")
    engine = engine_for(store, feed=faces(tmp_path, label="Ryan"))
    turn = Turn(text="I'll water the plants", session_id=SESSION,
                speaker="speaker_1", speaker_epoch=EPOCH, via="voice")
    decision = engine.bind_speaker_to_face(turn)
    assert decision is not None and decision.bound
    key, = [r["key"] for r in store.query("speaker_bindings")]
    floor = store.get("speaker_bindings", key)["seq_floor"]
    assert floor is not None

    # The turn is persisted after the bind, exactly as `_drive` does it. Part
    # C.2: `_drive` mints the sequence first and `_persist_user_turn` reuses
    # it, so a run that already carries one keeps it -- and a run that does
    # not takes the same number the binder peeked.
    seq, _ = engine._persist_user_turn(
        type("R", (), {"session_id": SESSION, "turn": turn, "run_id": "r000000000001",
                       "user_seq": 0})())
    assert floor == seq, "the turn being spoken is the binding's own"
    assert binder_mod.turn_seq_of_key(key) == seq, (
        "and it is the turn in the key, so nothing else can read this row")
    assert mind_intentions.speaker_is_ryan(
        store, {"speaker": "speaker_1", "speaker_epoch": EPOCH, "turn_seq": seq}) is True
    assert mind_intentions.speaker_is_ryan(
        store, {"speaker": "speaker_1", "speaker_epoch": EPOCH, "turn_seq": 10}) is False


def test_no_writer_of_a_binding_leaves_the_floor_null(store, tmp_path):
    """A column that is NULL half the time is the same inert guard in a costume.

    Three writers reach `speaker_bindings`: `bind_speaker` (the `chat.bind`
    vote and the named half of the face binder), the face binder's *unnamed*
    branch, which writes the pid with no name and deliberately broadcasts
    nothing, and the console's relabel route. The first two are here; the
    console's is in `tests/contract/test_console_api.py`, where its rig lives.
    """
    engine = engine_for(store)
    engine.bind_speaker(SESSION, "speaker_1", "Ryan", speaker_epoch=EPOCH,
                        turn_seq=4)
    assert store.get("speaker_bindings", f"{EPOCH}:4:speaker_1")["seq_floor"] == 4

    unnamed = engine_for(store, feed=faces(tmp_path))          # no label: pid only
    unnamed.bind_speaker_to_face(Turn(text="hm", session_id=SESSION, speaker="speaker_7",
                                      speaker_epoch=EPOCH, via="voice"), turn_seq=5)
    row = store.get("speaker_bindings", f"{EPOCH}:5:speaker_7")
    assert row["name"] is None and row["face_id"] == "450ed9", (
        "the unnamed branch writes the pid and leaves the name alone")
    assert row["seq_floor"] is not None, (
        "and it still has to say which turns it speaks for: the name arrives "
        "later, on this same row, and would inherit an empty floor")

    assert {r["seq_floor"] for r in store.query("speaker_bindings")} != {None}


def test_a_binding_with_no_floor_does_not_verify(store):
    """Fail closed, which is what the rule says in its own words.

    "the latest binding with `seq_floor <= seq`" is not satisfied by a row that
    has no floor -- it cannot be compared, so it has not been met. The
    permissive reading (`floor is None` means "claims everything") was the
    compromise the port made when there was no column to read; with a column,
    every row written by this brain carries one, and a row that does not is
    either older than migration 0013 -- which backfills them -- or a fixture.
    """
    store.set("speaker_bindings", f"{EPOCH}:9:speaker_1",
              {"name": "ryan", "confidence": 0.9, "bound_by": "robot"}, writer="t")
    turn = {"speaker": "speaker_1", "speaker_epoch": EPOCH, "turn_seq": 9}
    assert mind_intentions.speaker_is_ryan(store, turn) is False
    store.set("speaker_bindings", f"{EPOCH}:9:speaker_1", {"seq_floor": 9}, writer="t")
    assert mind_intentions.speaker_is_ryan(store, turn) is True
    assert mind_intentions.speaker_is_ryan(store, {"speaker": "ryan"}) is True, (
        "the direct half never touched the table and is unchanged")


# --------------------------------------------------------------------------
# the one row that already exists
# --------------------------------------------------------------------------


def test_migration_0013_gives_an_existing_row_the_floor_it_had_when_it_was_written(
    tmp_path,
):
    """gx10-1 holds exactly one binding, and this is what happens to it.

        key speaker_1  ts 2026-09-13T00:38:34.711Z  name Ryan  face_id 450ed9
        bound_by face  writer brain.turn

    A bare tag, from before Part C. It is reachable only by a turn that carries
    a tag and no epoch, because that is the only turn that still builds a
    bare-tag key -- and there is exactly one such turn on this robot, seq 3548
    at 02:34:39Z, spoken **after** the binding was written. The binding really
    does speak for it, and the backfill has to say so rather than mechanically
    disowning the row: the floor it is given is the sequence it would have been
    given at the moment it was written, `MAX(turn_seq) + 1` over the turns that
    existed then.

    The database is rolled back to the pre-0013 shape and the migration file is
    run against it, so what is tested is the SQL that will run on the robot.
    """
    path = tmp_path / "hexapod.db"
    with Store.open(path) as store:
        for seq, ts in ((3512, "2026-09-13T00:30:00.000Z"),
                        (3513, "2026-09-13T00:38:00.000Z")):
            store.append("turns", {"session_id": SESSION, "turn_seq": seq,
                                   "role": "user", "text": "before"}, writer="t")
            # `ts` is the store's to write, so the backdating is done in SQL.
            store._conn.execute("UPDATE turns SET ts = ? WHERE turn_seq = ?", (ts, seq))
        store.set("speaker_bindings", "speaker_1",
                  {"name": "Ryan", "face_id": "450ed9", "confidence": 0.868,
                   "bound_by": "face", "seq_floor": 1}, writer="brain.turn")
        store._conn.execute(
            "UPDATE speaker_bindings SET ts = ? WHERE key = 'speaker_1'",
            ("2026-09-13T00:38:34.711Z",))

    conn = sqlite3.connect(str(path))
    try:
        conn.execute("ALTER TABLE speaker_bindings DROP COLUMN seq_floor")
        conn.execute("DELETE FROM schema_migrations WHERE version = 13")
        conn.commit()
        columns = {r[1] for r in conn.execute("PRAGMA table_info(speaker_bindings)")}
        assert "seq_floor" not in columns, "the shape every database on the robot has"
        conn.executescript(MIGRATION.read_text())
        conn.commit()
        # strict=True states an invariant that already holds: a cursor's
        # description has exactly one entry per column and fetchone() returns
        # exactly one value per column, so this can never raise. It is not a
        # behaviour change -- strict=False would assert the opposite.
        row = dict(zip(
            [c[0] for c in conn.execute("SELECT * FROM speaker_bindings").description],
            conn.execute("SELECT * FROM speaker_bindings").fetchone(),
            strict=True,
        ))
    finally:
        conn.close()

    assert row["key"] == "speaker_1" and row["name"] == "Ryan"
    assert row["face_id"] == "450ed9" and row["bound_by"] == "face"
    assert row["seq_floor"] == 3514, (
        "3513 turns existed when it was written, so the first turn it speaks "
        "for is 3514 -- and the one no-epoch turn that can still read it, seq "
        "3548, is after that and is his")

    # AND WHAT PART C.2 THEN DID TO THAT SAME ROW, on the next line of the
    # same story. The gate no longer falls back to a bare tag, so this row is
    # unreachable by any turn at all -- and migration 0014 clears its `name`
    # for the same reason Ryan cleared it by hand: a key short of the turn is
    # a standing map. 0013's backfill is still the right number, and it is
    # still the one the row carries; it is simply no longer read.
    with Store.open(path) as store:
        assert mind_intentions.speaker_is_ryan(
            store, {"speaker": "speaker_1", "turn_seq": 3548}) is False
        assert mind_intentions.speaker_is_ryan(
            store, {"speaker": "speaker_1", "turn_seq": 3513}) is False
