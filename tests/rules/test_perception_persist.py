"""Task 32 Part A.2: the anonymous ledger survives a restart, so the robot does
not greet a room it has already met.

`docs/tasks/32-names-to-faces.md` Part A.2: "The anonymous ledger persists: what
`state/persons.json` held in the old service (rules 13) lives in
`face_prototypes` and the person rows, loaded at tick start and saved on the
60 s consolidate pass and at stop. This is also task 31 Part E's first gate: a
perception restart no longer forgets the room, so it does not re-greet it. ...
measure one restart with a person present and show no second wake."

OFFLINE, MODEL-FREE, AND ON A REAL STORE. No ONNX, no GPU, no camera: the
embeddings are hand-built unit vectors, exactly as `test_perception_room.py`
does it. The STORE is real -- `brain.store.Store` on a `tmp_path` database with
migration 0011 applied -- because the three things that could break this slice
are all SQL: `embedding BLOB NOT NULL CHECK (length = 2048)`, the UNIQUE
(`person_key`, `prototype_index`) that makes the bank twelve slots instead of an
append log, and `Store.set`'s INSERT .. ON CONFLICT, which checks NOT NULL on
the insert attempt and therefore refuses a partial slot. One test also runs the
real `StoreServer` over a real unix socket with the real task 31 B.6 ACL,
because the bytes have to cross a JSON line and the ACL has to permit every
column this writes.

THE SEVEN THINGS THESE TESTS PIN:

  1. **Bit-identical prototypes.** `tobytes()` equality, not a cosine and not
     `allclose` -- a vector that comes back "close enough" is a vector whose
     store round trip is lossy, and every gate downstream is a cosine.
  2. **`wake_fired` survives**, because that is the field that stops the
     re-greet, and the monotonic clock it is stamped on does not survive
     anything: the save converts to wall time and the load converts back
     against a DIFFERENT monotonic base, which is what a reboot looks like.
  3. **The gate: a restart with a person present mints no second wake** -- and
     the negative control, that clearing `wake_fired` on the reloaded ledger
     puts the wake back, so the test is testing the field it names.
  4. **The 14-day drop happens at the read.** The store has no `delete`; the
     loader asks `face_prototypes` for `last_seen >= now - 14 days` and an
     expired person is never reconstructed. The rows stay, and a test says so
     rather than letting someone discover it.
  5. **The log fallback degrades safely.** `LogLedger` has `set` and no
     `query`, so nothing is persisted, nothing raises, and the reason is on the
     run's own record.
  6. **The whole slot, every time**, with all seven ACL-permitted columns named.
  7. **`quality` is measured** -- Laplacian variance on the aligned tile -- and
     travels to the row and back.
"""

from __future__ import annotations

import numpy as np
import pytest
from perception.align import Pose
from perception.detect_faces import Detection
from perception.faces_stage import Face, FrameFaces, tile_sharpness
from perception.gallery import NO_ENROLMENT, load_gallery
from perception.ingest_head import FrameSlot
from perception.people import PersonsStage
from perception.persons import (
    ABSENT_RESET_S,
    ANON_WAKE_DWELL_S,
    CONSOLIDATE_EVERY_S,
    K_PROTOTYPES,
    TTL_DAYS,
    AnonLedger,
    Person,
    Prototype,
)
from perception.persons_store import (
    EMBEDDING_BYTES,
    PERSONS_STATE_KEY,
    WRITER,
    LedgerStore,
    person_entity_key,
    vector_bytes,
    vector_from_bytes,
)
from perception.room import RoomStage
from perception.tick import LogLedger, StoreSocketLedger

TICK = 0.125            # 8 Hz, task 31 Part A's pull rate
DIM = 512

# ------------------------------------------------------------------ helpers


from tests.rules.wake_kinds import (  # noqa: E402
    arrivals,
    one_arrival_per_pid,
    speaking,
)


def unit(seed: int):
    """One deterministic L2-normalised 512-d float32 vector."""
    rng = np.random.default_rng(seed)
    v = rng.standard_normal(DIM).astype(np.float32)
    return (v / np.linalg.norm(v)).astype(np.float32)


PERSON_A = unit(1)
PERSON_B = unit(2)


def near(base, seed: int, spread: float = 0.05):
    """A vector of the same person: the base, nudged and renormalised.

    A bank of three UNRELATED vectors scores 1/3 against any one of them under
    rules 2's top-3 mean and names nobody -- which is the rule working, not a
    fixture to work around. One person's prototypes are near each other.
    """
    rng = np.random.default_rng(seed)
    v = base + spread * rng.standard_normal(DIM).astype(np.float32)
    return (v / np.linalg.norm(v)).astype(np.float32)


#: TASK 113 B.3: A PERSON MOVES AND A PHOTOGRAPH DOES NOT. Ryan ruled the mint
#: guard on 2026-09-28, so a face that never moves four pixels gets no pid, and a
#: fixture has to say which it means. Every person fixture in this tree used to
#: hold one bbox for a whole visit -- 39 tests failed the moment the guard landed,
#: all of them a person standing like a photograph, because nothing before this
#: cared whether a face moved.
MOVE_PX_PER_TICK = 3.0


def moving_face(*args, tick_n: int = 0, **kw):
    """A person: the bbox advances `MOVE_PX_PER_TICK` per tick."""
    return still_face(*args, **{**kw, "x": kw.get("x", 860.0)
                                      + MOVE_PX_PER_TICK * tick_n})


def still_face(emb=None, *, x: float = 860.0, y: float = 440.0, s: float = 200.0,
         yaw: float = 0.1, quality: float | None = None) -> Face:
    det = Detection(
        bbox=(x, y, x + s, y + s), score=0.9,
        landmarks=np.zeros((5, 2), dtype=np.float32),
        pose=Pose(yaw_ratio=yaw, eye_roll_deg=0.0),
        admitted=True, identifiable=True,
    )
    return Face(detection=det, embedding=emb, quality=quality)


class StubFaces:
    """A `FaceStage` seen through the attributes B.2 and B.3 read."""

    def __init__(self) -> None:
        self.last = FrameFaces(fresh=False, camera="ok", age_s=float("inf"))
        self.frame = None

    def see(self, faces) -> None:
        self.last = FrameFaces(fresh=True, camera="ok", age_s=0.0,
                               faces=list(faces), frame_wh=(1920, 1080))


def slot() -> FrameSlot:
    return FrameSlot(frame=None, fresh=True, age_s=0.0, camera="ok",
                     camera_ok=True, dark_s=0.0, frozen_s=0.0)


class Wakes:
    """The wake sink, recording and delivering nothing (results 31 B.3.9)."""

    def __init__(self) -> None:
        self.wakes: list[dict] = []

    def deliver(self, wake: dict) -> bool:
        self.wakes.append(dict(wake))
        return False


class DirectSink:
    """A `brain.store.Store` in the shape `perception` writes through.

    The same four calls `StoreSocketLedger` speaks, without the socket: this is
    what lets a whole 25 s run be driven deterministically against real SQL.
    The socket itself is exercised by
    `test_the_bank_crosses_a_real_socket_and_the_acl_permits_every_column`.
    """

    def __init__(self, store) -> None:
        self.store = store
        self.rows: list[dict] = []

    def append(self, value: dict, *, writer: str = "perception.tick") -> None:
        self.rows.append(value)
        self.store.append("ledger", {"source": "perception", "json": value},
                          writer=writer)

    def set(self, table: str, key: str, value: dict, *, writer: str) -> None:
        self.store.set(table, key, value, writer=writer)

    def get(self, table: str, key: str):
        return self.store.get(table, key)

    def query(self, table: str, where=None, order=None, limit=None):
        return self.store.query(table, where, order, limit)


#: THE WALL BASE IS NOW MINUS A DAY, never a literal (task 112 C.7.3).
#:
#: It was `1_800_000_000.0` -- 2027-01-15T08:00Z, in the FUTURE -- and
#: `LedgerStore.load` is called below WITHOUT an injected wall, so it takes the
#: TTL cutoff from the real clock (`persons_store.py:394`, `wall_now =
#: self._wall()`) while the rows carry this base. The rig's own stages get
#: `wall=lambda: self.wall[0]` and are self-consistent; the loader is the one
#: party reading the process clock, which is what makes the pair drift apart.
#:
#: Fourteen days past this literal the banks stop being reconstructed, so these
#: tests were due to go red on 2027-01-29 with nothing on disk changed -- the
#: same fault `test_task35_repair.py` hit on 2026-09-27, four months earlier and
#: found by running the suite 180 days ahead instead of waiting for it. One day
#: back keeps every row comfortably inside the TTL at any real date.
def _wall_base() -> float:
    import datetime as _dt

    return _dt.datetime.now(_dt.UTC).timestamp() - 86_400.0


WALL0 = _wall_base()


class Run:
    """One perception process: the deployed stages on a clock the test holds.

    `mono0` is this process's monotonic base. A restart gets a DIFFERENT one --
    that is what `time.monotonic()` does across a reboot -- while `wall` carries
    on, which is exactly the conversion `persons_store` has to get right.
    """

    def __init__(self, sink, *, mono0: float, wall0: float, persist: bool = True):
        self.mono = [float(mono0)]
        self.wall = [float(wall0)]
        self.sink = sink
        self.faces = StubFaces()
        self.persons = PersonsStage(self.faces, clock=lambda: self.mono[0])
        self.wakes = Wakes()
        self.room = RoomStage(self.persons, faces=self.faces, store=sink,
                              wall=lambda: self.wall[0], wakes=self.wakes)
        self.ledger_store = LedgerStore(sink, wall=lambda: self.wall[0])
        self.load_record = {}
        if persist:
            self.load_record = self.ledger_store.load(self.persons.ledger, self.mono[0])
            self.persons.ledger.on_consolidate = (
                lambda now: self.ledger_store.save(self.persons.ledger, now))

    def tick(self, faces=()) -> None:
        self.faces.see(faces)
        self.persons.assign_stage(None)
        self.persons.update_stage(None)
        self.room(slot())
        self.mono[0] += TICK
        self.wall[0] += TICK

    def run(self, seconds: float, faces=()) -> None:
        end = self.mono[0] + seconds
        _n = 0
        while self.mono[0] < end:
            #: `faces` may be a CALLABLE taking the tick number, which is what a
            #: moving person needs: the old form passed one built `Face` and
            #: re-used the object every tick, so the bbox never changed and
            #: `motion_validated` never fired (task 113 B.3).
            self.tick(faces(_n) if callable(faces) else faces)
            _n += 1

    def stop(self) -> dict:
        return self.ledger_store.save(self.persons.ledger, self.mono[0])

    @property
    def pids(self) -> list[str]:
        return sorted(self.persons.ledger.persons)


@pytest.fixture
def store(tmp_path):
    from brain.store.store import Store

    with Store.open(tmp_path / "hexapod.db") as opened:
        yield opened


def banked(vectors, *, now: float = 1000.0, wake_fired: bool = False) -> AnonLedger:
    """A ledger holding one person with a full hand-built bank."""
    ledger = AnonLedger(now=now)
    person = Person(pid="abc123", first_seen=now - 60.0, last_seen=now,
                    visit_start=now - 30.0, observations=42,
                    wake_fired=wake_fired,
                    wake_fired_at=(now - 10.0) if wake_fired else None)
    for i, vector in enumerate(vectors):
        person.prototypes.append(Prototype(bucket=(i % 3 - 1, i % 3, i % 3),
                                           vector=vector, ts=now - i,
                                           quality=12.5 + i))
    ledger.persons[person.pid] = person
    return ledger


# =====================================================================
# 1. THE VECTORS COME BACK BIT-IDENTICAL
# =====================================================================


def test_the_prototypes_round_trip_bit_identical(store):
    """Not a cosine and not `allclose`: the same 2048 bytes.

    Every gate downstream of the bank is a cosine against these numbers
    (rules 5's 0.48 assignment bar, 0.6 absorb, 0.6 consolidate), so "close
    enough" here is a silent change to all three.
    """
    sink = DirectSink(store)
    vectors = [unit(10 + i) for i in range(K_PROTOTYPES)]
    saved = LedgerStore(sink).save(banked(vectors), 1000.0)
    assert saved["saved"] is True
    assert saved["persons"] == 1 and saved["slots"] == K_PROTOTYPES

    fresh = AnonLedger()
    record = LedgerStore(sink).load(fresh, 5.0)     # a different monotonic base
    assert record["loaded"] is True
    assert record["persons"] == 1
    assert record["prototypes"] == K_PROTOTYPES

    person = fresh.persons["abc123"]
    assert len(person.prototypes) == K_PROTOTYPES
    for original, restored in zip(vectors, person.prototypes, strict=True):
        assert restored.vector.dtype == np.float32
        assert restored.vector.tobytes() == original.tobytes(), "not bit-identical"
        assert np.array_equal(restored.vector, original)
    # And the bank's own metadata, which decides which crop a new one replaces.
    assert [p.bucket for p in person.prototypes] == [(i % 3 - 1, i % 3, i % 3)
                                                     for i in range(K_PROTOTYPES)]
    assert [round(p.quality, 3) for p in person.prototypes] == [
        12.5 + i for i in range(K_PROTOTYPES)]


def test_the_row_is_two_thousand_and_forty_eight_bytes_and_the_check_would_refuse_less(store):
    """Migration 0011: `CHECK (length(embedding) = 2048)`. 512 float32."""
    assert EMBEDDING_BYTES == 2048
    blob = vector_bytes(unit(3))
    assert isinstance(blob, bytes) and len(blob) == 2048
    assert vector_bytes(np.ones(384, np.float32)) is None, "a 384-d text vector is refused here"
    assert np.array_equal(vector_from_bytes(blob), unit(3))

    LedgerStore(DirectSink(store)).save(banked([unit(3)]), 1000.0)
    row = store.get("face_prototypes", "anon:abc123#0")
    assert len(row["embedding"]) == 2048
    assert row["writer"] == WRITER == "perception.persons"


def test_a_slot_is_written_whole_because_a_partial_write_is_an_integrity_error(store):
    """Migration 0011's trap, from the writing side.

    `Store.set` is INSERT .. ON CONFLICT and SQLite checks NOT NULL on the
    insert attempt, before the conflict resolves, so `set(..., {"last_seen":
    now})` raises on `person_key`. `tests/contract/test_store.py` pins the
    raise; this pins that `LedgerStore` never makes that call -- every write it
    makes names all seven columns the ACL permits.
    """
    calls: list[tuple[str, str, dict]] = []

    class Recording(DirectSink):
        def set(self, table, key, value, *, writer):
            calls.append((table, key, dict(value)))
            super().set(table, key, value, writer=writer)

    LedgerStore(Recording(store)).save(banked([unit(4), unit(5)]), 1000.0)
    slots = [v for t, _k, v in calls if t == "face_prototypes"]
    assert len(slots) == 2
    for value in slots:
        assert set(value) == {"person_key", "prototype_index", "embedding",
                              "bucket", "quality", "first_seen", "last_seen"}
    # The person row carries the pid and nothing the room model owns.
    entities = [v for t, _k, v in calls if t == "entities"]
    assert entities == [{"kind": "person", "face_person_id": "abc123"}]
    assert [k for t, k, _v in calls if t == "state"] == [PERSONS_STATE_KEY]


def test_the_bank_is_twelve_slots_and_not_an_append_log(store):
    """The UNIQUE (person_key, prototype_index) read from the other side: two
    saves of a changed bank leave twelve rows, not twenty-four."""
    sink = DirectSink(store)
    first = banked([unit(20 + i) for i in range(K_PROTOTYPES)])
    LedgerStore(sink).save(first, 1000.0)
    # The same person, every slot replaced (what `absorb` does over a minute).
    for i, proto in enumerate(first.persons["abc123"].prototypes):
        proto.vector = unit(50 + i)
        proto.ts = 1001.0 + i
    LedgerStore(sink).save(first, 1060.0)
    rows = store.query("face_prototypes", where={"person_key": "anon:abc123"},
                       order="prototype_index asc")
    assert len(rows) == K_PROTOTYPES
    assert rows[0]["embedding"] == unit(50).tobytes()


# =====================================================================
# 2. THE FIELD THAT STOPS THE RE-GREET
# =====================================================================


def test_wake_fired_survives_a_restart_on_a_different_monotonic_base(store):
    """rules 5, "One wake per person", across a process boundary.

    Nothing in `AnonLedger` is on a clock that survives a restart:
    `time.monotonic()` is the box's uptime. So the save converts to wall time
    and the load converts back against THIS process's base -- here 5.0, where
    the saver's was 1000.0, which is what a reboot does to the number.

    BRIEF 851 (a load flake: red in a land, green alone 3 of 3): the save and
    the load read THE TEST'S wall clock, a cell only the test moves. Both
    `LedgerStore`s took `time.time` and the asserts allowed 2 ms, so whatever
    real time passed between the save and the load -- milliseconds under a
    land's shards -- came off every restored stamp. The restart's wall gap is
    now the test's own `restart_gap_s`, stepped between the two calls, and
    each restored stamp is exactly that much further back on the new base.
    """
    sink = DirectSink(store)
    #: whole milliseconds: the ISO stamp the save writes keeps three places
    wall = [round(WALL0, 3)]
    restart_gap_s = 3.0
    LedgerStore(sink, wall=lambda: wall[0]).save(
        banked([unit(6)], now=1000.0, wake_fired=True), 1000.0)

    wall[0] += restart_gap_s                     # the restart, on the test's clock
    fresh = AnonLedger()
    LedgerStore(sink, wall=lambda: wall[0]).load(fresh, 5.0)
    person = fresh.persons["abc123"]
    assert person.wake_fired is True
    assert person.wake_fired_at is not None
    # 10 s before the save, on the NEW base, the restart's gap further back.
    back = 5.0 - restart_gap_s
    assert person.wake_fired_at == pytest.approx(back - 10.0, abs=1e-6)
    assert person.last_seen == pytest.approx(back, abs=1e-6)
    assert person.visit_start == pytest.approx(back - 30.0, abs=1e-6)
    assert person.first_seen == pytest.approx(back - 60.0, abs=1e-6)
    assert person.observations == 42


def test_an_hour_away_still_clears_the_wake_after_a_restart(store):
    """The other half of rules 5: `> 3600 s` absent clears `wake_fired`, "so a
    returning stranger re-greets next week". The restart must not break the
    rule in either direction -- and it cannot, because the restored `last_seen`
    is on the wall clock's elapsed time, not on the new process's uptime."""
    sink = DirectSink(store)
    wall = [WALL0]
    LedgerStore(sink, wall=lambda: wall[0]).save(
        banked([unit(7)], now=1000.0, wake_fired=True), 1000.0)

    wall[0] += ABSENT_RESET_S + 60.0            # an hour and a minute later
    fresh = AnonLedger()
    LedgerStore(sink, wall=lambda: wall[0]).load(fresh, 5.0)
    person = fresh.persons["abc123"]
    assert person.wake_fired is True, "still fired until they are seen again"
    person.touch(5.0)                            # the next sighting
    assert person.wake_fired is False
    assert person.wake_fired_at is None


# =====================================================================
# 3. THE GATE: A RESTART WITH A PERSON PRESENT MINTS NO SECOND WAKE
# =====================================================================


def test_a_restart_with_a_person_present_mints_no_second_wake(store):
    """Task 32 Part A.2's own gate, and task 31 Part E's first.

    One person dwells past 20 s and is greeted once. The ledger is saved at
    stop. A SECOND process comes up on a different monotonic base, loads the
    ledger before its first tick, and the same person is still standing there:
    they are matched to the same pid, and no second wake is minted.

    This is the deterministic form of the brief's "measure one restart with a
    person present and show no second wake". What it does NOT do is run the
    detector and the embedder over recorded pixels -- see the module header of
    `perception/replay.py` and the results file: the replay harness forces the
    store sink OFF in code, so a replay cannot persist anything, and the models
    are not importable in this venv by design.
    """
    sink = DirectSink(store)
    first = Run(sink, mono0=1000.0, wall0=WALL0)
    first.run(ANON_WAKE_DWELL_S + 5.0, lambda n: [moving_face(PERSON_A, tick_n=n)])
    # TASK 210: ONE SPEECH ACT, counted on the speakers. The visit also mints
    # a silent `arrival:anon:<pid>`; "one wake of any kind per visit" was
    # withdrawn by the planning session when it ruled on this test.
    assert len(speaking(first.wakes.wakes)) == 1, "the first greeting"
    assert speaking(first.wakes.wakes)[0]["kind"].startswith("unknown:")
    one_arrival_per_pid(first.wakes.wakes)
    pid = speaking(first.wakes.wakes)[0]["pid"]
    saved = first.stop()
    assert saved["saved"] is True and saved["persons"] == 1

    # The restart: a new process, a new monotonic base, 3 s of wall clock gone.
    second = Run(sink, mono0=5.0, wall0=first.wall[0] + 3.0)
    assert second.load_record["persons"] == 1
    assert second.load_record["wake_fired"] == 1
    assert second.pids == [pid], "the same face is the same person"

    second.run(ANON_WAKE_DWELL_S + 10.0, lambda n: [moving_face(PERSON_A, tick_n=n)])
    assert second.pids == [pid], "no second pid was minted for the same face"
    assert speaking(second.wakes.wakes) == [], "THE GATE: no second greeting"
    # TASK 210, AND IT IS THE RULED BEHAVIOUR RATHER THAN A CONCESSION: a
    # person standing in front of the robot when the process comes back gets
    # a WAKE and not SPEECH. The robot opens its eyes on a reload and does not
    # greet a man it has already greeted. At most one per pid per process.
    one_arrival_per_pid(second.wakes.wakes)
    assert len(arrivals(second.wakes.wakes)) <= 1
    assert second.persons.ledger.persons[pid].wake_fired is True

    # THE NEGATIVE CONTROL. The same run with `wake_fired` cleared DOES greet,
    # so this test is pinned to the field it names and not to some other
    # accident of the reload (a pid that failed to match would also produce no
    # wake -- for twenty seconds).
    third = Run(sink, mono0=77.0, wall0=second.wall[0] + 3.0)
    third.persons.ledger.persons[pid].wake_fired = False
    third.run(ANON_WAKE_DWELL_S + 10.0, lambda n: [moving_face(PERSON_A, tick_n=n)])
    # TASK 210: the control clears the SPEAKER's latch only, so the speech
    # comes back and the arrival latch is untouched -- which is the pair's
    # separation (planning's ruling (b)) exercised by a fixture that was not
    # written for it. Counted on the speakers, like every other arm here.
    assert [w["pid"] for w in speaking(third.wakes.wakes)] == [pid]
    one_arrival_per_pid(third.wakes.wakes)


def test_without_the_persistence_the_same_restart_greets_again(store):
    """The fault, reproduced: the control that says the gate is not vacuous.

    The identical second run with `persist=False` -- which is exactly what
    every perception process did before this part -- mints a NEW pid for the
    same face and greets the same person a second time.
    """
    sink = DirectSink(store)
    first = Run(sink, mono0=1000.0, wall0=WALL0)
    first.run(ANON_WAKE_DWELL_S + 5.0, lambda n: [moving_face(PERSON_A, tick_n=n)])
    first.stop()
    assert len(speaking(first.wakes.wakes)) == 1

    forgetful = Run(sink, mono0=5.0, wall0=first.wall[0] + 3.0, persist=False)
    forgetful.run(ANON_WAKE_DWELL_S + 10.0, lambda n: [moving_face(PERSON_A, tick_n=n)])
    assert len(speaking(forgetful.wakes.wakes)) == 1, (
        "the re-greet this part exists to stop")
    assert forgetful.pids != first.pids, "and a second pid for one human being"


def test_two_people_keep_their_own_pids_and_their_own_wakes_across_the_restart(store):
    sink = DirectSink(store)
    first = Run(sink, mono0=1000.0, wall0=WALL0)
    #: BOTH PEOPLE MOVE (task 113 B.3): two photographs would never be minted,
    #: so neither would wake and the restart would have no pids to keep.
    pair = lambda n: [moving_face(PERSON_A, x=200.0, tick_n=n),      # noqa: E731
                      moving_face(PERSON_B, x=1200.0, tick_n=n)]
    first.run(ANON_WAKE_DWELL_S + 5.0, pair)
    assert len(speaking(first.wakes.wakes)) == 2
    first.stop()

    second = Run(sink, mono0=5.0, wall0=first.wall[0] + 2.0)
    assert second.load_record["persons"] == 2
    assert second.pids == first.pids
    second.run(ANON_WAKE_DWELL_S + 5.0, pair)
    assert speaking(second.wakes.wakes) == []
    one_arrival_per_pid(second.wakes.wakes)
    assert second.pids == first.pids


def test_the_save_happens_on_the_sixty_second_pass_and_not_on_the_first_tick(store):
    """rules 5's consolidate pass is where the bank becomes durable, and
    `_last_consolidate` is seeded so it is not also tick 1.

    `AnonLedger._last_consolidate` defaults to 0.0 while `now` is
    `time.monotonic()` -- a number in the thousands -- so an unseeded ledger
    consolidates on its first tick. `PersonsStage` seeds it. A save on tick 1
    would write the ledger it has just loaded back over itself before the run
    had seen a face.
    """
    sink = DirectSink(store)
    run = Run(sink, mono0=1000.0, wall0=WALL0)
    assert run.persons.ledger.consolidates == 0
    run.run(10.0, lambda n: [moving_face(PERSON_A, tick_n=n)])
    assert run.persons.ledger.consolidates == 0, "not on tick 1, and not at 10 s"
    assert run.ledger_store.saves == 0
    assert store.get("state", PERSONS_STATE_KEY) is None

    run.run(CONSOLIDATE_EVERY_S, lambda n: [moving_face(PERSON_A, tick_n=n)])
    assert run.persons.ledger.consolidates == 1
    assert run.ledger_store.saves == 1, "saved on the 60 s pass, by the pass itself"
    assert store.get("state", PERSONS_STATE_KEY) is not None
    rows = store.query("face_prototypes")
    assert rows and all(r["person_key"].startswith("anon:") for r in rows)


def test_a_save_that_raises_costs_a_counter_and_not_a_tick(store):
    """Part A's rule, carried: "a write must cost a row and never a tick"."""
    class Angry(DirectSink):
        def set(self, table, key, value, *, writer):
            raise OSError("the store is unhappy")

    run = Run(Angry(store), mono0=1000.0, wall0=WALL0)
    run.run(CONSOLIDATE_EVERY_S + 5.0, lambda n: [moving_face(PERSON_A, tick_n=n)])
    assert run.ledger_store.failures > 0
    assert run.persons.ticks > 400
    assert run.persons.ledger.persons, "the model is unharmed"


# =====================================================================
# 4. THE FOURTEEN-DAY DROP, AT THE READ
# =====================================================================


def test_the_fourteen_day_drop_is_enforced_by_the_loader_and_the_rows_stay(store):
    """The decision migration 0011 left open, and its cost, both pinned.

    The store has four methods and no `delete` (`grep -rn "DELETE FROM"` over
    `brain/` and `mind/` returns nothing at all, and `Store.day_boundary` is
    documented "Deletes nothing"), and `acl.ClientAcl.check` refuses a fifth
    method rather than passing it through. So the drop is a WHERE clause on the
    one column `face_prototypes_last_seen` indexes, and the expired rows stay
    in the table unread.
    """
    sink = DirectSink(store)
    wall = [WALL0]
    LedgerStore(sink, wall=lambda: wall[0]).save(banked([unit(8)], wake_fired=True), 1000.0)
    assert len(store.query("face_prototypes")) == 1

    wall[0] += TTL_DAYS * 86400.0 - 3600.0       # thirteen days and change
    fresh = AnonLedger()
    record = LedgerStore(sink, wall=lambda: wall[0]).load(fresh, 5.0)
    assert record["persons"] == 1, "inside the fortnight, still known"

    wall[0] += 7200.0                            # now just past fourteen days
    forgotten = AnonLedger()
    record = LedgerStore(sink, wall=lambda: wall[0]).load(forgotten, 5.0)
    assert record["persons"] == 0
    assert forgotten.persons == {}
    # THE COST, WRITTEN DOWN: the row is not loaded and is not gone.
    assert len(store.query("face_prototypes")) == 1


# =====================================================================
# 5. THE LOG FALLBACK, AND THE RUN'S OWN RECORD
# =====================================================================


def test_the_log_fallback_persists_nothing_raises_nothing_and_says_why():
    """`tick.LogLedger` has `append` and `set` and no `query`, so the bank
    could be written and never read back -- which is worse than not writing it.
    `available` is False, both calls are no-ops, and the reason is on the
    record that reaches the `tick_started` row."""
    sink = LogLedger("no socket in this test")
    persist = LedgerStore(sink)
    assert persist.available is False
    assert "no set, query, get" in persist.why or "query" in persist.why

    ledger = banked([unit(9)])
    assert persist.save(ledger, 1000.0) == {"saved": False, "why": persist.why}
    fresh = AnonLedger()
    record = persist.load(fresh, 5.0)
    assert record["loaded"] is False and record["persons"] == 0
    assert fresh.persons == {}
    assert sink.sets == [], "nothing was written"
    assert persist.describe()["available"] is False


def test_the_deployed_stage_builder_reports_what_it_loaded(monkeypatch, store):
    """`build_stages` carries the load record onto `tick_started`, so "did this
    process come up knowing anybody" is answered by the run's own first row."""
    from perception import tick as tick_mod

    sink = DirectSink(store)
    LedgerStore(sink).save(banked([unit(11)], wake_fired=True), 1000.0)

    built = {}

    class StubFaceStage:
        def __init__(self, **kw):
            built.update(kw)
            self.last = FrameFaces(fresh=False, camera="ok", age_s=float("inf"))
            self.frame = None

        def stages(self):
            return []

        def describe(self):
            return {}

        def close(self):
            pass

    monkeypatch.setattr("perception.faces_stage.FaceStage", StubFaceStage)
    _stages, info, close_all, _save = tick_mod.build_stages(sink)
    # Closed before the `store` fixture closes: where the detector builds
    # (gx10-1) this build starts the vocabulary reader, which otherwise polled
    # the closed store once a minute into every later test (the 731+732 derive).
    try:
        assert built["query"] == sink.query, "the gallery is handed the store's read leg"
        record = info["persons_store"]["load"]
        assert record["loaded"] is True and record["persons"] == 1
        assert record["wake_fired"] == 1
        assert info["persons_store"]["available"] is True
    finally:
        close_all()


# =====================================================================
# 6. THE SOCKET AND THE ACL
# =====================================================================


@pytest.mark.asyncio
async def test_the_bank_crosses_a_real_socket_and_the_acl_permits_every_column(tmp_path):
    """Both ends, for real: 2048 raw bytes over a JSON line, through the ACL.

    Two things could only be found here. `json.dumps` refuses `bytes` outright,
    so `StoreSocketLedger` had to learn `brain/store/server.py`'s `{"$b64": ...}`
    form in both directions (task 32 Part A.2) -- before that the keyed leg
    could carry every column of `face_prototypes` except the only one that
    matters. And the task 31 B.6 ACL is a column ALLOW-LIST: a column it does
    not name is refused at the socket, counted, and logged, so the ceiling has
    to be checked from a client, not read from the literal.
    """
    import asyncio

    from brain.store.server import StoreServer
    from brain.store.store import Store

    sock = tmp_path / "store.sock"
    vectors = [unit(30 + i) for i in range(3)]
    with Store.open(tmp_path / "hexapod.db") as opened:
        server = StoreServer(opened, sock)
        await server.start()
        try:
            sink = StoreSocketLedger(str(sock))
            persist = LedgerStore(sink)
            saved = await asyncio.to_thread(
                persist.save, banked(vectors, wake_fired=True), 1000.0)
            fresh = AnonLedger()
            record = await asyncio.to_thread(persist.load, fresh, 5.0)
        finally:
            # A client that never closes hangs `StoreServer.stop()`: asyncio's
            # `wait_closed()` waits for every live handler.
            sink.close()
            await server.stop()

    assert saved["saved"] is True and saved["slots"] == 3
    assert sink.failures == 0, "no write was refused or lost"
    assert server.refused == 0, "every column this writes is inside the ACL"
    assert persist.failures == 0
    assert record["loaded"] is True and record["persons"] == 1

    person = fresh.persons["abc123"]
    assert person.wake_fired is True
    for original, restored in zip(vectors, person.prototypes, strict=True):
        assert restored.vector.tobytes() == original.tobytes(), "not bit-identical"


@pytest.mark.asyncio
async def test_the_acl_still_refuses_the_column_that_claims_a_person_was_named(tmp_path):
    """The other side of the same ceiling (task 32 Part A.1): perception may
    write the face and never the name. A camera cannot decide that someone is
    called Ryan."""
    import asyncio

    from brain.store.server import StoreServer
    from brain.store.store import Store

    sock = tmp_path / "store.sock"
    with Store.open(tmp_path / "hexapod.db") as opened:
        server = StoreServer(opened, sock)
        await server.start()
        try:
            sink = StoreSocketLedger(str(sock))
            await asyncio.to_thread(
                lambda: sink.set(
                    "entities", "anon:abc123",
                    {"kind": "person", "label": "Ryan",
                     "enrolled_by": "conversation"},
                    writer="perception.persons"))
            rows = await asyncio.to_thread(sink.query, "entities", None, None, 10)
        finally:
            sink.close()
            await server.stop()
    # TWICE, and that is the client's documented behaviour, not a bug:
    # `StoreSocketLedger._write_call` retries a write once on `OSError`, and an
    # ACL refusal arrives as one -- the wire gives the client an error type it
    # cannot tell from a socket that went away. So a refused write costs two
    # calls, two WARNING lines server-side, and one counted failure client-side.
    assert server.refused == 2
    assert sink.failures == 1, "refused, counted and logged -- never a silent drop"
    assert rows == []


# =====================================================================
# 7. QUALITY
# =====================================================================


def test_quality_is_laplacian_variance_on_the_tile_and_a_blur_scores_lower():
    """The measure is the old service's (`presence.py:866-868`); the floor is
    not carried, because 40 was measured on a different crop on a different
    camera."""
    rng = np.random.default_rng(4)
    sharp = rng.integers(0, 256, (112, 112, 3), dtype=np.uint8)
    flat = np.full((112, 112, 3), 128, np.uint8)
    # A cheap blur: average 4x4 blocks back up to 112x112.
    blurred = sharp.reshape(28, 4, 28, 4, 3).mean(axis=(1, 3)).repeat(4, 0).repeat(4, 1)
    blurred = blurred.astype(np.uint8)

    assert tile_sharpness(None) is None
    assert tile_sharpness(np.zeros((2, 2, 3), np.uint8)) is None
    assert tile_sharpness(flat) == pytest.approx(0.0)
    assert tile_sharpness(sharp) > tile_sharpness(blurred) > 0.0


def test_quality_travels_from_the_crop_to_the_row_and_back(store):
    """`Face.quality` -> `Observation.quality` -> `Prototype.quality` ->
    `face_prototypes.quality` -> back. Nothing gates on it; it is written so
    the distribution on THIS box can be read off the rows before Part B picks
    a floor (0011 put no CHECK on the column for the same reason)."""
    sink = DirectSink(store)
    run = Run(sink, mono0=1000.0, wall0=WALL0)
    # TASK 35 PART B.2 MADE THIS RUN LONGER, and nothing else about the test.
    # A pid learns prototypes only past `ANON_WAKE_DWELL_S` of dwell while
    # attentive, so the six seconds this used to run banked nothing -- which
    # is the point of the part, not a fault in it. `yaw` 0.1 keeps the track
    # inside rules 3's attention gate throughout.
    run.run(ANON_WAKE_DWELL_S + 4.0,
        lambda n: [moving_face(PERSON_A, quality=137.5, yaw=0.1, tick_n=n)])
    person = next(iter(run.persons.ledger.persons.values()))
    assert person.banked_at is not None
    assert person.prototypes and all(p.quality == 137.5 for p in person.prototypes)
    run.stop()
    rows = store.query("face_prototypes")
    assert rows and all(r["quality"] == 137.5 for r in rows)

    fresh = AnonLedger()
    LedgerStore(sink).load(fresh, 5.0)
    assert all(p.quality == 137.5
               for p in next(iter(fresh.persons.values())).prototypes)


# =====================================================================
# 8. THE GALLERY READS THE BANK -- BUT ONLY FOR A NAMED PERSON
# =====================================================================


def test_an_anonymous_bank_is_not_a_gallery_entry(store):
    """The safety property of the load path threaded in by this part.

    A `Gallery` match sets `Track.label` and `status = known` (rules 2), and
    the label would be the key: the robot would greet people as `anon:5f3a1c`.
    Naming is Part B's tool and Phase 7's console, never perception's own act.
    """
    sink = DirectSink(store)
    LedgerStore(sink).save(banked([unit(12)] * 3), 1000.0)
    gallery = load_gallery(sink.query)
    assert gallery.is_empty
    assert gallery.match(unit(12)) is None
    described = gallery.describe()
    assert described["queried"] is True
    #: BRIEF 824: the gallery reads the named and the retired person rows
    #: only, so a live stranger's row is not read at all (it was read and
    #: skipped: `person_rows` 1).
    assert described["person_rows"] == 0 and described["named_rows"] == 0
    assert described["reason"] == NO_ENROLMENT


def test_a_named_person_brings_their_bank_into_the_gallery(store):
    """And the other half: the day Part B writes a label, the vectors this part
    banked are what identifies them -- which is why `NO_ENROLMENT`'s old first
    sentence ("`entities` has no embedding column") had to be rewritten."""
    sink = DirectSink(store)
    base = unit(13)
    vectors = [near(base, 13), near(base, 14), near(base, 15)]
    LedgerStore(sink).save(banked(vectors), 1000.0)
    # What the ENROLMENT ACL kind is allowed to write, and nothing else.
    store.set("entities", person_entity_key("abc123"),
              {"kind": "person", "label": "Ryan", "enrolled_by": "conversation"},
              writer="brain.enrol_face")

    gallery = load_gallery(sink.query)
    assert not gallery.is_empty
    assert gallery.describe()["named_rows"] == 1
    assert gallery.describe()["vectors"] == 3
    match = gallery.match(base)
    assert match is not None and match.label == "Ryan"
    assert match.key == "anon:abc123"
    assert gallery.match(unit(99)) is None, "a stranger is still a stranger"
