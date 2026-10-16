"""Task 31 Part B.3: the room model's writes, against `docs/rules/perception.md`
sections 1, 5, 6, 7 and 13, caveats 8 and 15, and `docs/contracts/store.md`.

OFFLINE AND MODEL-FREE like B.1's and B.2's -- no ONNX, no GPU, no camera. The
one test that opens a socket opens the BRAIN's own `StoreServer` over a
`tmp_path` database, because the only way to prove perception and the brain
agree on the wire is to run both ends.

THE SIX THINGS THESE TESTS EXIST TO PIN:

  1. **The brain reads what we write.** The payload is handed to the brain's
     OWN readers -- `brain.turn.gates.presence_decision`, `n_present_from`,
     `gaze_on_robot`, `brain.context.blocks.render_room`,
     `brain.mind_loop.residents.present_now`, `mind.vitals.read_room_sense` --
     and the assertions are on what they decide, not on the keys.
  2. **`ts` is the wall clock and never the frame clock** (rules 13's trap).
     The proof is behavioural: a camera that freezes for ten minutes must not
     make the floor gate fall back to the solo bypass.
  3. **`camera_ok` is false for a FROZEN camera too** (caveat 8), and
     `room_now` says which of ok/frozen/dark/error it is.
  4. Section 6's tri-state lands in `entities.confidence`, and `uncertain`
     reads as not-absent.
  5. The cadence: on change, and at least every 5 s, and NOT at 8 Hz.
  6. Lighting: two consecutive ticks to move the class, 45 s between events,
     and the event joins the same four-type five-in-sixty-seconds queue.
"""

from __future__ import annotations

import math

import numpy as np
import pytest
from perception.align import Pose
from perception.detect_faces import Detection
from perception.faces_stage import Face, FrameFaces
from perception.gallery import Match
from perception.ingest_head import FrameSlot
from perception.people import (
    IDENTITY_LINGER_S,
    ROOM_EVENT_MAX,
    ROOM_EVENT_TYPES,
    ROOM_EVENT_WINDOW_S,
    PersonsStage,
)
from perception.persistence import PERSON_TTL_S
from perception.persons import ANON_WAKE_DWELL_S, MINT_WINDOW_S
from perception.pixel_scale import DECODED_W
from perception.room import (
    ABSENT_CONFIDENCE,
    HEARTBEAT_S,
    IDENTITY_TF,
    LIGHT_BRIGHT,
    LIGHT_DIM,
    LIGHT_DIM_MAX,
    LIGHT_NORMAL,
    LIGHT_NORMAL_MAX,
    LIGHT_STABLE_TICKS,
    LIGHTING_EVENT_EVERY_S,
    ROOM_STATE_KEY,
    UNCERTAIN_CONFIDENCE,
    WRITER,
    LedgerWakeSink,
    Lighting,
    RoomStage,
    bearing_rad,
    frame_luma,
    luma_class,
)
from perception.tick import LogLedger, StoreSocketLedger
from perception.track import UNKNOWN_STABLE_SECONDS

TICK = 0.125  # 8 Hz, Part A's pull rate


# ------------------------------------------------------------------ helpers


from tests.rules.wake_kinds import (  # noqa: E402
    arrivals,
    one_arrival_per_pid,
    silent,
    speaking,
)


def unit(*values: float) -> np.ndarray:
    v = np.asarray(values, dtype=np.float32)
    return v / float(np.linalg.norm(v))


A = unit(1, 0, 0, 0, 0, 0, 0, 0)
B = unit(0, 1, 0, 0, 0, 0, 0, 0)


#: TASK 112 C.13: THE REAL `Match`, NOT A STAND-IN OF THE SAME NAME.
#:
#: Seven test files carried their own hand-written `_Match` with the five fields
#: the tracker happened to read. `Match` gained `gap` and two of the seven raised
#: `AttributeError` while five sat latent, breaking only once their path reached
#: the new attribute. That is the hand-written-fixture fault multiplied by seven
#: -- and the tempting repair, `getattr(det.match, "gap", None)` in the tracker,
#: would have let every future divergence pass in silence. Built from the real
#: class, a field added to `Match` is a field this fixture has.
def _match(label: str, score: float, *, gap: float | None = None) -> Match:
    return Match(label=label, key=label, score=score, best=score, n_compared=1,
                 gap=gap)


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


def still_face(x: float = 860.0, y: float = 440.0, s: float = 200.0, *,
         emb=None, label: str | None = None, cos: float = 0.0,
         yaw: float = 0.1) -> Face:
    det = Detection(
        bbox=(x, y, x + s, y + s), score=0.9,
        landmarks=np.zeros((5, 2), dtype=np.float32),
        pose=Pose(yaw_ratio=yaw, eye_roll_deg=0.0),
        admitted=True, identifiable=True,
    )
    return Face(detection=det, embedding=emb,
                match=_match(label, cos) if label else None)


class _StubFaces:
    """A `FaceStage` seen through the three attributes B.2 and B.3 read."""

    def __init__(self) -> None:
        self.last = FrameFaces(fresh=False, camera="ok", age_s=float("inf"))
        self.frame = None

    def see(self, faces, camera: str = "ok") -> None:
        self.last = FrameFaces(fresh=True, camera=camera, age_s=0.0,
                               faces=list(faces), frame_wh=(1920, 1080))

    def blind(self, camera: str, age: float) -> None:
        self.last = FrameFaces(fresh=False, camera=camera, age_s=age,
                               frame_wh=(1920, 1080))
        self.frame = None


def slot(camera: str = "ok", *, age: float = 0.0, dark: float = 0.0,
         frozen: float = 0.0) -> FrameSlot:
    return FrameSlot(frame=None, fresh=(camera == "ok"), age_s=age, camera=camera,
                     camera_ok=(camera == "ok"), dark_s=dark, frozen_s=frozen)


class Rig:
    """One tick's worth of B.2 + B.3, with both clocks under the test's hand."""

    def __init__(self, *, store=None, entities: bool = True) -> None:
        self.mono = [1000.0]
        self.wall = [1_800_000_000.0]
        self.faces = _StubFaces()
        self.persons = PersonsStage(self.faces, clock=lambda: self.mono[0])
        self.store = store if store is not None else LogLedger("test")
        self.room = RoomStage(self.persons, faces=self.faces, store=self.store,
                              wall=lambda: self.wall[0], entities=entities)

    def tick(self, faces=(), *, camera: str = "ok", dt: float = TICK,
             luma: float | None = None, dark: float = 0.0,
             frozen: float = 0.0) -> None:
        if camera == "ok":
            self.faces.see(faces)
            self.faces.frame = None if luma is None else _grey(luma)
        else:
            self.faces.blind(camera, frozen or dark)
        self.persons.assign_stage(None)
        self.persons.update_stage(None)
        self.room(slot(camera, age=frozen or dark, dark=dark, frozen=frozen))
        self.mono[0] += dt
        self.wall[0] += dt

    def run(self, seconds: float, faces=(), **kw) -> None:
        end = self.mono[0] + seconds
        _n = 0
        while self.mono[0] < end:
            #: `faces` may be a CALLABLE taking the tick number, which is what a
            #: moving person needs: the old form passed one built `Face` and
            #: re-used the object every tick, so the bbox never changed and
            #: `motion_validated` never fired (task 113 B.3).
            self.tick(faces(_n) if callable(faces) else faces, **kw)
            _n += 1

    @property
    def payload(self):
        return self.room.last_payload


def _grey(value: float):
    return np.full((64, 64, 3), int(round(value * 255)), dtype=np.uint8)


def _writes(store: LogLedger, table: str) -> list:
    return [(k, v) for t, k, v in store.sets if t == table]


# =====================================================================
# 1. THE BRAIN READS WHAT WE WRITE
# =====================================================================


def test_the_row_is_the_shape_the_contract_froze_and_people_is_an_int():
    """`store.md`, `state.room_now`: seven keys, `people` an **integer**.

    Not a style point. `brain/src/brain/context/blocks.py:254-255` is
    `int(value) if isinstance(value, (int, float))` and returns **0** for a
    list -- so a roster written into `people` renders the room as empty while
    four people stand in it. The roster gets its own key.
    """
    rig = Rig()
    rig.run(MINT_WINDOW_S + 1.0, lambda n: [moving_face(emb=A, tick_n=n)])
    row = rig.payload
    for key in ("ts", "camera_ok", "people", "unknowns"):
        assert key in row, key
    assert isinstance(row["people"], int) and not isinstance(row["people"], bool)
    assert isinstance(row["unknowns"], int)
    assert row["people"] == 0 and row["unknowns"] == 1        # no gallery: a stranger
    assert row["n_present"] == row["people"] + row["unknowns"]
    assert isinstance(row["roster"], list) and len(row["roster"]) == 1
    assert row["writer"] == WRITER == "perception.room"
    # ISO 8601, UTC, milliseconds (`store.md`, "All timestamps are ...").
    assert row["ts"].endswith("Z") and row["ts"][10] == "T" and row["ts"][19] == "."


def test_the_brains_own_gate_reads_our_row_and_decides_present():
    """The whole point of the slice: `n_present` with a fresh timestamp.

    Read back through `brain.turn.gates`, which is the module that decides
    whether the robot answers -- not through a re-implementation of it.
    """
    from brain.turn import gates

    rig = Rig()
    rig.run(MINT_WINDOW_S + 1.0, lambda n: [moving_face(emb=A, tick_n=n)])
    row, wall = rig.payload, rig.wall[0]

    respond, why = gates.presence_decision(row, wall, fresh_s=60.0)
    assert (respond, why) == (True, "present")
    assert gates.n_present_from(row, wall, fresh_s=gates.FLOOR_N_PRESENT_FRESH_S) == 1
    # The empty room is the one state the gate is allowed to drop on.
    rig.run(PERSON_TTL_S + 20.0)
    assert gates.presence_decision(rig.payload, rig.wall[0], fresh_s=60.0) == (
        False, "nobody-visible")


def test_the_brains_room_block_renders_our_row_and_our_entities():
    """`brain.context.blocks.render_room` over the `state` row AND the
    `entities` rows, which is how the roster reaches the model
    (`store.md`: "the roster the `Room model` block renders comes from
    `entities`")."""
    from brain.context import blocks

    rig = Rig()
    rig.run(MINT_WINDOW_S + 1.0, lambda n: [moving_face(emb=A, tick_n=n)])
    rows = [{"key": k, **v} for k, v in _writes(rig.store, "entities")]
    text = blocks.render_room(rig.payload, rows, now=rig.wall[0])
    assert "Blind" not in text
    # Task 32 Part C.2 changed this sentence, on purpose: the head used to read
    # `1 person (0 known, 1 unidentified).` and that standing count is what made
    # the robot ask Ryan his name on every turn of 2026-09-12 02:37.
    assert "One person not yet introduced is here." in text
    assert any(r["key"].startswith("anon:") for r in rows)
    # No `x`/`y` is written, so the block renders no position rather than a
    # fabricated map-frame one.
    assert " m ahead" not in text and " m to the" not in text


def test_the_minds_presence_and_room_sense_read_the_same_row():
    """`brain/src/brain/mind_loop/residents.py:122-140` and
    `mind/src/mind/vitals.py:165-185`. `read_room_sense` is the reason `ts` is
    the wall clock: it calls a stale `ts` "the room daemon is dead"."""
    from brain.mind_loop import residents

    from mind import vitals

    rig = Rig()
    rig.run(MINT_WINDOW_S + 1.0, lambda n: [moving_face(emb=A, tick_n=n)])

    class _Store:
        def get(self, table, key):
            assert (table, key) == ("state", ROOM_STATE_KEY)
            return {"json": rig.payload}

    presence = residents.present_now(_Store(), rig.wall[0])
    assert presence.present is True and presence.unknowns == 1
    sense = vitals.read_room_sense(rig.payload, rig.wall[0], rig.wall[0])
    assert sense.status != "bad"
    sight = vitals.read_sight(rig.payload, rig.wall[0], effective_on=True,
                              anchor_ts=None, dark_since=None)
    assert sight.status == "ok"


# =====================================================================
# 2. WHICH CLOCK STAMPS `ts` -- rules 13's trap
# =====================================================================


def test_ts_is_the_wall_clock_and_keeps_ticking_through_a_dead_camera():
    """rules 13: "`snapshot()["now"]` is the **frame** clock and freezes when
    the camera dies". That clock is NOT what stamps this row."""
    from brain.turn import gates

    rig = Rig()
    rig.run(MINT_WINDOW_S + 1.0, lambda n: [moving_face(emb=A, tick_n=n)])
    rig.run(600.0, camera="dark", dark=600.0)          # ten minutes blind

    row, wall = rig.payload, rig.wall[0]
    assert (wall - gates._epoch(row["ts"])) < 1.0      # fresh, not ten minutes old
    assert row["camera_ok"] is False
    assert row["camera_dark_s"] == pytest.approx(600.0, abs=1.0)
    # Fresh row + camera_ok false: the gate fails open naming the blindness,
    # which is the honest answer. A frozen `ts` would have said "daemon-stale".
    assert gates.presence_decision(row, wall, fresh_s=60.0) == (True, "camera-dark")


def test_a_frozen_ts_would_have_handed_the_floor_gate_the_solo_bypass():
    """Why the decision matters, stated as the failure it avoids.

    `gates.n_present_from` returns **1** -- the solo bypass, "respond to
    everything" -- for any row older than 90 s. With the frame clock on `ts`, a
    camera that dies with people in the room hands the floor gate a lie with
    the same shape as an empty house. With the wall clock it hands it the
    room's real, decaying occupancy instead.
    """
    from brain.turn import gates

    rig = Rig()
    #: TWO PEOPLE, BOTH MOVING (task 113 B.3). An earlier mechanical pass left
    #: `tick_n` on the wrong one of the pair; a still second person would be a
    #: photograph and never minted, which is not what "n_present == 2" means.
    rig.run(UNKNOWN_STABLE_SECONDS + MINT_WINDOW_S + 1.0,
            lambda n: [moving_face(emb=A, tick_n=n),
                       moving_face(x=200.0, emb=B, tick_n=n)])
    assert rig.payload["n_present"] == 2
    last_frame_ts = rig.payload["ts"]          # the last tick with a fresh frame

    rig.run(100.0, camera="frozen", frozen=100.0)
    wall = rig.wall[0]
    assert gates.FLOOR_N_PRESENT_FRESH_S == 90.0 < 100.0

    # What we write: a live row and an honest, decayed count.
    assert gates.n_present_from(rig.payload, wall,
                                fresh_s=gates.FLOOR_N_PRESENT_FRESH_S) == 0
    # What a frame-clocked `ts` would have written: the SAME room, stamped when
    # the camera last produced a frame -- past the window, so the gate stops
    # reading the row at all and takes the solo bypass instead.
    frame_clocked = {**rig.payload, "ts": last_frame_ts}
    assert gates.n_present_from(frame_clocked, wall,
                                fresh_s=gates.FLOOR_N_PRESENT_FRESH_S) == 1


# =====================================================================
# 3. CAVEAT 8: `camera_ok` IS FALSE FOR A FROZEN CAMERA TOO
# =====================================================================


@pytest.mark.parametrize("camera", ["frozen", "dark", "error"])
def test_camera_ok_is_false_for_every_blind_state_and_the_row_says_which(camera):
    """caveat 8: "a camera that freezes on one frame keeps everyone present
    until the fetch errors", because RRRobot's `camera_ok` counted fetch
    failures only. Here `camera_ok` is `CameraHealth.state == ok`, and
    `room_now.camera` names the fault so nobody has to infer it."""
    from brain.context import blocks

    rig = Rig()
    rig.run(MINT_WINDOW_S + 1.0, lambda n: [moving_face(emb=A, tick_n=n)])
    rig.tick(camera=camera, frozen=20.0)
    row = rig.payload
    assert row["camera_ok"] is False
    assert row["camera"] == camera
    assert "Blind: the camera is not ok" in blocks.render_room(row, [], now=rig.wall[0])


def test_a_frozen_camera_empties_the_room_in_the_row_as_a_dark_one_does():
    """The same assertion B.2 makes on the model, made on the WRITTEN row."""
    out = {}
    for camera in ("frozen", "dark"):
        rig = Rig()
        rig.run(MINT_WINDOW_S + 1.0, lambda n: [moving_face(emb=A, tick_n=n)])
        rig.run(PERSON_TTL_S + 20.0, camera=camera, frozen=60.0, dark=60.0)
        out[camera] = (rig.payload["n_present"], rig.payload["camera_ok"])
    assert out["frozen"] == out["dark"] == (0, False)


# =====================================================================
# 4. SECTION 6'S TRI-STATE IN `entities.confidence`
# =====================================================================


def test_a_present_person_writes_an_entity_row_with_last_seen_and_confidence():
    """The brief: "`entities` rows for people with `last_seen` and
    `confidence`". `kind` and `source` are the contract's enums."""
    rig = Rig()
    rig.run(MINT_WINDOW_S + 1.0, lambda n: [moving_face(emb=A, tick_n=n)])
    rows = dict(_writes(rig.store, "entities"))
    assert len(rows) == 1
    key, row = next(iter(rows.items()))
    assert key.startswith("anon:")                 # rules 5's keying
    assert row["kind"] == "person" and row["source"] == "head"
    # A stranger has no label, and the column is NOT WRITTEN rather than written
    # NULL (task 32 Part B): `Store.set` writes every column it is given, so an
    # unconditional `label: None` here erased the name `enrol_face` puts on this
    # very row within one 5 s heartbeat.
    assert "label" not in row
    assert row["last_seen"].endswith("Z")
    assert row["confidence"] > 0.6                 # seen this tick
    assert row["frame"] == IDENTITY_TF and "yaw" in row
    assert not {"x", "y", "z"} & set(row)          # no map-frame pose is invented


def test_uncertain_is_not_absent_and_sits_below_the_unsure_bar():
    """rules 6: `uncertain` = "confirmed within 600 s AND some unresolved track
    is in frame"; "Consumers ... must treat `uncertain` as not-absent"."""
    rig = Rig()
    # A known person, then only a stranger in frame: the name lingers.
    rig.run(3.0, lambda n: [moving_face(emb=A, label="ryan", cos=0.8, tick_n=n)])
    for track in rig.persons.tracker.live():
        track.status, track.label, track.confidence = "known", "ryan", 0.8
    rig.tick([still_face(emb=A, label="ryan", cos=0.8)])
    rig.run(10.0,
        lambda n: [moving_face(x=200, emb=B, tick_n=n)])            # a different, unnamed face

    states = rig.payload["identity_states"]
    assert states.get("ryan") == "uncertain"
    rows = dict(_writes(rig.store, "entities"))
    row = rows["id:ryan"]
    assert row["confidence"] == UNCERTAIN_CONFIDENCE == 0.5
    assert 0.0 < row["confidence"] < 0.6           # not absent, and flagged unsure
    assert UNCERTAIN_CONFIDENCE > ABSENT_CONFIDENCE


def test_a_departure_writes_the_row_once_more_at_zero():
    """`entities` is keyed and the contract has no delete, so "gone" is said in
    the columns that exist: confidence 0.0 on the last `last_seen`."""
    rig = Rig()
    rig.run(MINT_WINDOW_S + 1.0, lambda n: [moving_face(emb=A, tick_n=n)])
    key = next(iter(dict(_writes(rig.store, "entities"))))
    rig.run(PERSON_TTL_S + 20.0)
    final = [v for k, v in _writes(rig.store, "entities") if k == key][-1]
    assert final["confidence"] == ABSENT_CONFIDENCE == 0.0
    assert final["last_seen"].endswith("Z")


def test_identity_linger_is_six_hundred_seconds_and_bounds_the_uncertain_row():
    assert IDENTITY_LINGER_S == 600.0


# =====================================================================
# 5. THE CADENCE
# =====================================================================


def test_a_change_is_written_at_once_and_an_unchanged_room_every_five_seconds():
    """The brief: "every tick that changes it and at least every 5 s
    regardless" -- and NOT at the 8 Hz pull rate, which would be 8 writes a
    second into the live brain plus a markdown re-render twice a second."""
    assert HEARTBEAT_S == 5.0
    rig = Rig(entities=False)
    rig.tick([still_face(emb=A)])
    assert rig.room.counters.state_writes == 1          # the first tick writes

    # Settle: the enter hold, the status entry and the 60 s event window all
    # move the row on their own, and each of them SHOULD.
    rig.run(70.0, lambda n: [moving_face(emb=A, tick_n=n)])
    ticks, writes = rig.room.counters.ticks, rig.room.counters.state_writes
    assert writes < ticks / 20                          # nowhere near 8 Hz

    # step to the tick just after a write, so the heartbeat's phase is known
    mark = rig.room.counters.state_writes
    while rig.room.counters.state_writes == mark:
        rig.tick([still_face(emb=A)])

    before = rig.room.counters.state_writes
    rig.run(HEARTBEAT_S - 2 * TICK,
        lambda n: [moving_face(emb=A, tick_n=n)])      # nothing decision-bearing moves
    assert rig.room.counters.state_writes == before     # ... so nothing is written
    assert rig.room.counters.state_skipped > 20

    rig.run(3 * TICK, lambda n: [moving_face(emb=A, tick_n=n)])
    assert rig.room.counters.state_writes == before + 1
    assert rig.room.counters.heartbeats >= 1


def test_an_event_in_the_window_does_not_make_the_row_flicker_at_eight_hertz():
    """The event list is part of the write signature, and an event stays in the
    row for 60 s. Its `at` is stamped ONCE: re-deriving the wall-clock ISO from
    the monotonic stamp every tick would flip its last millisecond on clock
    drift and write `room_now` at the full pull rate for a whole minute."""
    rig = Rig(entities=False)
    rig.run(MINT_WINDOW_S + 1.0,
        lambda n: [moving_face(emb=A, tick_n=n)])          # emits person.enter
    assert rig.payload["events"] and rig.payload["events"][0]["at"].endswith("Z")
    stamp = rig.payload["events"][0]["at"]

    mark = rig.room.counters.state_writes
    while rig.room.counters.state_writes == mark:
        rig.tick([still_face(emb=A)])
    before = rig.room.counters.state_writes
    rig.run(HEARTBEAT_S - 2 * TICK, lambda n: [moving_face(emb=A, tick_n=n)])
    assert rig.room.counters.state_writes == before
    assert rig.payload["events"][0]["at"] == stamp
    assert len(rig.room._event_ts) == len(rig.payload["events"])   # pruned, not grown


def test_an_occupancy_change_does_not_wait_for_the_heartbeat():
    rig = Rig(entities=False)
    rig.run(MINT_WINDOW_S + 1.0, lambda n: [moving_face(emb=A, tick_n=n)])
    before = rig.room.counters.state_writes
    at = rig.mono[0]
    # TASK 35 PART B.1 MOVED WHERE THIS TEST STARTS COUNTING, not what it
    # asserts. A second person's arrival is no longer an occupancy change on
    # the tick their first frame lands: they are not in `entities` until the
    # ledger has minted them, which takes MINT_FRAMES frames. The row is still
    # written on the change and NOT on the heartbeat, which is the rule -- so
    # the mint is run through and the write is asserted to have happened well
    # inside HEARTBEAT_S of the second face first appearing.
    while rig.room.counters.state_writes == before:
        rig.tick([still_face(emb=A), still_face(x=200, emb=B)])     # a second person arrives
        assert (rig.mono[0] - at) < HEARTBEAT_S, "no write before the heartbeat"
    assert rig.room.counters.state_writes == before + 1
    assert rig.payload["n_present"] == 2
    assert (rig.mono[0] - at) < HEARTBEAT_S


def test_a_store_that_refuses_costs_a_row_and_never_a_tick():
    """Part A's rule, kept: "A socket that is absent or has gone away never
    costs the loop a tick"."""
    class _Angry:
        def set(self, *a, **k):
            raise OSError("gone")

        def append(self, value):
            raise OSError("gone")

    rig = Rig(store=_Angry())
    rig.run(MINT_WINDOW_S + 1.0, lambda n: [moving_face(emb=A, tick_n=n)])
    assert rig.room.counters.ticks > 20
    assert rig.room.counters.write_failures > 0
    assert rig.payload["n_present"] == 1                # the model is unharmed


# =====================================================================
# 6. THE WAKES -- recorded, and recorded as undelivered
# =====================================================================


def test_one_speech_act_per_anonymous_person_at_twenty_seconds_reaches_the_sink():
    """rules 5, "One wake per person": `dwell_s >= 20 s` and `not
    wake_fired`. B.2 decides it; B.3 drains `take_wakes()` exactly once.

    **TASK 210 CHANGED THE SPELLING AND NOT THE RULE.** Until 2026-10-16 every
    wake spoke, so `len(wakes) == 1` WAS "one speech act per person per visit".
    210 adds a wake that deliberately says nothing -- `arrival:anon:<pid>`
    ends sleep so a stranger walking in is looked at -- and the planning
    session withdrew "one wake of any kind per visit" explicitly, ruling that
    the property these tests protect is ONE SPEECH ACT. So the count moves to
    the speakers, and the new signal is PINNED here rather than filtered out
    and ignored: a test that only stopped counting it would stop noticing it.

    The discrimination is imported from the module that decides it
    (`tests/rules/wake_kinds.py` over `brain.mind_loop.presence`), never
    respelled as `startswith("unknown:")` in five files.
    """
    assert ANON_WAKE_DWELL_S == 20.0
    rig = Rig(entities=False)
    rig.run(ANON_WAKE_DWELL_S + 5.0, lambda n: [moving_face(emb=A, tick_n=n)])
    wakes = [r for r in rig.store.rows if r.get("event") == "wake"]

    spoke = speaking(wakes)
    assert len(spoke) == 1, [w["kind"] for w in wakes]
    assert spoke[0]["kind"].endswith(":dwell") and spoke[0]["kind"].startswith("unknown:")
    assert spoke[0]["dwell_s"] >= ANON_WAKE_DWELL_S

    # THE NEW SIGNAL, pinned: this visit mints exactly one arrival wake, it is
    # the silent kind, and the latch holds it to one per pid.
    assert len(arrivals(wakes)) == 1, [w["kind"] for w in wakes]
    assert len(silent(wakes)) == 1
    one_arrival_per_pid(wakes)

    assert rig.room.counters.wakes == len(wakes)
    # and the speech stays at one for the rest of the visit
    rig.run(30.0, lambda n: [moving_face(emb=A, tick_n=n)])
    after = [r for r in rig.store.rows if r.get("event") == "wake"]
    assert len(speaking(after)) == 1
    one_arrival_per_pid(after)


def test_a_wake_is_recorded_undelivered_and_the_socket_gains_no_wake_method():
    """Renamed 2026-09-12: the transport now EXISTS, on the ledger (task 31 B.6,
    `mind_loop/presence.py`), so the old name -- "because there is no transport"
    -- became false the moment B.6 landed while this assertion stayed true.

    What it still pins is the part that must not change: perception mints the
    row as `delivered: false` and takes NO fifth socket method to deliver it.
    The store socket's `METHODS` stay get/set/append/query; the wake travels as
    a ledger row the brain reads, which is why the writer ACL can bound it."""
    from brain.store.server import METHODS

    assert set(METHODS) == {"get", "set", "append", "query"}
    rig = Rig(entities=False)
    rig.run(ANON_WAKE_DWELL_S + 5.0, lambda n: [moving_face(emb=A, tick_n=n)])
    row = next(r for r in rig.store.rows if r.get("event") == "wake")
    assert row["delivered"] is False and row["why_not"]
    assert rig.room.counters.wakes_delivered == 0
    assert isinstance(rig.room.wakes, LedgerWakeSink)


# =====================================================================
# 7. LIGHTING (rules 1, last row)
# =====================================================================


def test_the_three_classes_are_the_rules_files_boundaries():
    assert (LIGHT_DIM_MAX, LIGHT_NORMAL_MAX) == (0.30, 0.65)
    assert luma_class(0.29) == LIGHT_DIM
    assert luma_class(0.30) == LIGHT_NORMAL and luma_class(0.64) == LIGHT_NORMAL
    assert luma_class(0.65) == LIGHT_BRIGHT
    assert frame_luma(None) is None
    assert frame_luma(_grey(0.5)) == pytest.approx(0.5, abs=0.01)


def test_a_class_change_needs_two_consecutive_ticks():
    """rules 1: "class changes after 2 consecutive ticks" -- "kills the
    dim<->normal flicker spam"."""
    assert LIGHT_STABLE_TICKS == 2
    light = Lighting()
    assert light.observe(0.5, 0.0) is None and light.klass == LIGHT_NORMAL
    assert light.observe(0.1, 1.0) is None                  # one dim tick: not yet
    assert light.observe(0.5, 2.0) is None and light.klass == LIGHT_NORMAL
    assert light.observe(0.1, 3.0) is None
    assert light.observe(0.1, 4.0) == (LIGHT_NORMAL, LIGHT_DIM)
    assert light.klass == LIGHT_DIM


def test_the_lighting_event_is_throttled_to_one_per_forty_five_seconds():
    """rules 1: "`scene.lighting_change` emitted at most every 45 s". The class
    still moves -- only the event is withheld."""
    assert LIGHTING_EVENT_EVERY_S == 45.0
    light = Lighting()
    light.observe(0.5, 0.0)
    for i in range(2):
        light.observe(0.1, 1.0 + i)
    assert light.klass == LIGHT_DIM and light.events == 1
    for i in range(2):
        assert light.observe(0.9, 10.0 + i) is None          # inside the 45 s
    assert light.klass == LIGHT_BRIGHT and light.changes == 2 and light.events == 1
    for i in range(2):
        out = light.observe(0.5, 60.0 + i)
    assert out == (LIGHT_BRIGHT, LIGHT_NORMAL) and light.events == 2


def test_the_lighting_event_joins_the_four_type_queue_with_its_cap():
    """rules 7: the four ROOM.md types, at most 5, within 60 s.
    `scene.lighting_change` is one of the four and shares the one queue."""
    assert set(ROOM_EVENT_TYPES) == {
        "person.enter", "person.leave", "person.identity_resolved",
        "scene.lighting_change"}
    rig = Rig(entities=False)
    rig.run(1.0, [still_face(emb=A)], luma=0.5)
    rig.run(1.0, [still_face(emb=A)], luma=0.1)
    types = [e["type"] for e in rig.payload["events"]]
    assert "scene.lighting_change" in types
    assert len(rig.payload["events"]) <= ROOM_EVENT_MAX == 5
    assert ROOM_EVENT_WINDOW_S == 60.0
    assert all(t in ROOM_EVENT_TYPES for t in types)


def test_a_frozen_camera_does_not_re_assert_its_one_frames_brightness():
    """caveat 8 at the lighting seam: a stale tick measures nothing."""
    rig = Rig(entities=False)
    rig.run(1.0, [still_face(emb=A)], luma=0.5)
    rig.run(60.0, camera="frozen", frozen=60.0)
    assert rig.room.lighting.klass == LIGHT_NORMAL
    assert rig.room.lighting.changes == 0


# =====================================================================
# 8. THE BEARING IS IN THE FRAME, BECAUSE THERE IS NO HEAD POSE
# =====================================================================


def test_the_bearing_is_zero_on_the_optical_axis_and_signed_right_positive():
    assert bearing_rad(DECODED_W / 2.0) == pytest.approx(0.0)
    assert bearing_rad(DECODED_W - 1) > 0.4
    assert bearing_rad(1.0) < -0.4
    # the documented 98 degree HFOV: the frame edge is half of it.
    assert math.degrees(bearing_rad(DECODED_W)) == pytest.approx(49.0, abs=0.1)


def test_every_roster_entry_names_the_frame_its_bearing_is_in():
    """The brief: "bearing in the identity TF -- we have no head pose, so the
    identity TF is the frame itself; say so". The row says so per person, and
    once for the roster."""
    rig = Rig(entities=False)
    rig.run(MINT_WINDOW_S + 1.0, lambda n: [moving_face(x=1600, emb=A, tick_n=n)])
    person = rig.payload["roster"][0]
    assert person["frame"] == IDENTITY_TF == "head_camera"
    assert rig.payload["roster_frame"] == IDENTITY_TF
    assert person["bearing_rad"] > 0                       # right of centre
    assert person["bearing_deg"] == pytest.approx(
        math.degrees(person["bearing_rad"]), abs=0.01)
    assert {"key", "attentive", "last_seen"} <= set(person)


# =====================================================================
# 9. THE GAZE MAP IS EMPTY, AND THAT IS CAVEAT 15
# =====================================================================


def test_the_gaze_map_is_empty_so_the_live_floor_gate_is_unchanged():
    """caveat 15: two "attentive" definitions coexist, and the floor gate's
    `gaze` is the POSE one (`present_set.json.gaze`, `at_robot`), which this
    slice has no pose worker for. Promoting rules 3's yaw-ratio flag into the
    key would change what the live gate decides off a signal caveat 5 records
    as flipping several times a minute; task 31 puts gate changes out of scope.
    The flag rides in the roster instead."""
    from brain.turn import gates

    rig = Rig(entities=False)
    rig.run(MINT_WINDOW_S + 1.0, lambda n: [moving_face(emb=A, yaw=0.0, tick_n=n)])
    assert rig.payload["gaze"] == {}
    assert gates.gaze_on_robot(rig.payload, None, rig.wall[0]) is False
    assert "attentive" in rig.payload["roster"][0]


# =====================================================================
# 10. THE SOCKET: BOTH ENDS, ONE WIRE
# =====================================================================


@pytest.mark.asyncio
async def test_the_room_writes_land_in_a_real_store_over_the_real_socket(tmp_path):
    """`store.md`: "Perception and any other process write through the brain
    over a unix socket carrying the same API." `set` is the leg B.3 added;
    this runs the brain's own `StoreServer` against perception's own client and
    then reads the rows back with the brain's own `Store`."""
    import asyncio

    from brain.store.server import StoreServer
    from brain.store.store import Store

    sock = tmp_path / "store.sock"
    with Store.open(tmp_path / "hexapod.db") as store:
        server = StoreServer(store, sock)
        await server.start()
        sink = StoreSocketLedger(str(sock))
        try:
            rig = Rig(store=sink)
            #: A PERSON, SO IT MOVES AND IT RUNS PAST THE STATUS FLOOR (B.3):
            #: an `entities` row for a face with no pid is keyed `tr:` and this
            #: test asserts one row for one present person.
            await asyncio.to_thread(
                rig.run, UNKNOWN_STABLE_SECONDS + MINT_WINDOW_S + 1.0,
                lambda n: [moving_face(emb=A, tick_n=n)])
            row = await asyncio.to_thread(sink.get, "state", ROOM_STATE_KEY)
            entities = await asyncio.to_thread(sink.query, "entities", None, None, 10)
        finally:
            sink.close()
            await server.stop()

        assert sink.failures == 0
        assert row["writer"] == "perception.room"
        payload = row["json"]
        assert payload["n_present"] == 1 and payload["camera_ok"] is True
        assert isinstance(payload["people"], int)
        assert len(entities) == 1
        assert entities[0]["kind"] == "person" and entities[0]["source"] == "head"
        assert entities[0]["writer"] == "perception.room"
        assert entities[0]["x"] is None and entities[0]["frame"] == IDENTITY_TF

        # and the brain's reader, on the row the brain itself stored
        from brain.turn import gates
        assert gates.read_room(store)["n_present"] == 1


def _stored(rig) -> list[dict]:
    """The `entities` rows as the STORE hands them back: `key` is the primary
    key column, so `entity_rows()`'s dict values do not carry it and the store's
    read does. `blocks._entity_line` falls back to `key` when `label` is null --
    which is every person on this slice, the gallery being empty (B.1.7) -- so a
    test that passed the bare values would render "someone" and prove nothing.
    """
    rows = rig.room.entity_rows(rig.persons.snapshot(rig.mono[0]),
                                mono=rig.mono[0], wall=rig.wall[0])
    return [{"key": key, **row} for key, row in rows.items()]


# =====================================================================
# 11. PART B.4: THE RENDER IS THE BRAIN'S, AND THERE IS NOT A SECOND ONE
#
# The brief: "If `blocks.render_room` already is the render, say so and do not
# build a second one." It is, and the two tests below are the "say so" in the
# only form that survives a refactor -- they run the brain's own renderers over
# the row this module writes and assert on the text.
#
# `docs/rules/perception.md` section 9 describes ONE renderer with two callers:
# `render(snapshot, gist, sev) -> str` is pure, and the publisher folds the VLM
# gist in while "the enrichment worker renders WITHOUT the fold so Qwen output
# never feeds back into a Qwen prompt as ground truth". The rewrite already has
# that shape, split across the store rather than across two call sites:
#
#   * `brain.context.blocks.render_room(room, entities, *, now)` is the text
#     the brain's context reads (`brain/src/brain/context/assembly.py:200`,
#     the `## Room model (live)` block). Pure: a Mapping, a Sequence and a
#     float in, a string out, no clock of its own and no disk.
#   * `brain.context.views.render_room_view` is section 13's "a rendered view,
#     never read back" -- the successor to ROOM.md, written by the store's view
#     hook, whose banner says so in as many words.
#
# So perception's half of section 9 is to write the row those two read, which
# is B.3, and B.4's work is the finding plus the gap list in the results file.
# =====================================================================


def test_the_brains_two_renderers_are_pure_functions_of_what_we_write():
    """No second renderer: section 9's purity is a property of the brain's.

    Asserted on the signatures and on behaviour, not on a comment: called
    twice with the same arguments they return the same string, and the only
    time either of them can see is the `now` the caller passes -- which is what
    makes the gist fold (Part D) a decision of the *publisher* and never of the
    render. `state.room_now` is where a `scene_gist` would ride; an enrichment
    worker that renders for a VLM prompt renders from the snapshot instead and
    therefore cannot be fed its own previous output.
    """
    import inspect

    from brain.context import blocks, views

    rig = Rig()
    rig.run(MINT_WINDOW_S + 1.0, lambda n: [moving_face(emb=A, tick_n=n)])
    row, now = rig.payload, rig.wall[0]
    entities = _stored(rig)

    for fn in (blocks.render_room, views.render_room_view):
        assert "now" in inspect.signature(fn).parameters, fn.__name__
        first = fn(row, entities, now=now)
        assert isinstance(first, str) and first
        assert fn(row, entities, now=now) == first, f"{fn.__name__} is not pure"

    # And the two halves of section 9's shape, each in its own renderer.
    assert "Room model (live)" in blocks.render_room(row, entities, now=now)
    assert "Never read back" in views.render_room_view(row, entities, now=now)


def test_the_section_nine_gaps_are_gaps_in_the_render_and_not_in_our_row():
    """What the brain's block does NOT render, pinned so the results file's
    gap list cannot quietly stop being true.

    Section 9's person line is ``**name** (conf, present Ns)``; the block's is
    ``- <label> (person), seen Ns ago[, unsure (c)]``. Section 9 also carries
    the four ROOM.md event types (at most 5 in 60 s) and an "off-camera recall"
    line from stored azimuth. Our row carries the data for all three --
    `roster[].present_s`, `events`, `roster[].bearing_rad` and
    `entities.yaw` -- and the block reads none of them, because
    `blocks._entity_line` reads `label`, `kind`, `x`/`y`, `last_seen` and
    `confidence`, and `blocks._pose_phrase` needs `x` AND `y` in **metres in
    the map frame**, which this slice has no way to produce (B.3.4/B.3.5).

    Closing any of the three is a change to the brain's prompt for every turn
    and a brain restart; it is recorded in the results as the planning
    session's call, not made here.
    """
    from brain.context import blocks

    rig = Rig()
    rig.run(ANON_WAKE_DWELL_S + 1.0, lambda n: [moving_face(emb=A, tick_n=n)])
    row = rig.payload
    entities = _stored(rig)
    text = blocks.render_room(row, entities, now=rig.wall[0])

    # the data is on the row ...
    assert row["roster"][0]["present_s"] > ANON_WAKE_DWELL_S
    assert [e["type"] for e in row["events"]] == ["person.enter"]
    assert row["roster"][0]["bearing_rad"] is not None
    assert entities[0]["yaw"] is not None

    # ... and none of the three reaches the text the model is shown.
    assert "present" not in text, "section 9's `present Ns` has no slot in the block"
    assert "person.enter" not in text, "the four event types are not rendered"
    assert " m " not in text, "no map-frame position: `_pose_phrase` needs x and y"
    # What DOES reach it: who is here, the key, the age, and the tri-state.
    # Task 32 Part C.2: who, not how many. The count this line used to assert
    # -- `1 person (0 known, 1 unidentified).` -- is the one that read as an
    # instruction to ask, and it is gone.
    assert "One person not yet introduced is here." in text
    assert "unidentified" not in text
    assert row["roster"][0]["key"] in text and "(person)" in text


# ------------------- task 113 B.2: the pose half on a PERSON entity row


def _posed_rig(head_yaw_deg, *, reporting=True):
    """A `Rig` whose room stage has a real `PoseReader` over a real
    `state.body_pose` row, built by the BRAIN's own writer.

    Hand-writing the pose payload would agree with a reader that had the field
    names wrong, which is the fault this whole task keeps finding.
    """
    from brain.body.telemetry import body_pose_row
    from perception.body_pose import PoseReader

    rig = Rig()
    seq = [0]

    def get(table, key):  # noqa: ARG001
        if not reporting:
            return None
        seq[0] += 1
        return {"json": body_pose_row(
            yaw_deg=head_yaw_deg, pitch_deg=0.0, moving=False,
            ts="2026-09-26T11:00:00.000Z", received_at=rig.wall[0], seq=seq[0])}

    reader = PoseReader(get, clock=lambda: rig.wall[0])
    rig.room.pose = reader
    rig.pose = reader
    return rig


def _seen(rig, seconds=UNKNOWN_STABLE_SECONDS + MINT_WINDOW_S + 1.0):
    """Drive a person into the room model until the ledger mints them a pid,
    ticking the POSE reader too.

    Long enough for the MINT, because `entity_rows` deliberately skips a row
    with neither an identity nor a pid -- a `tr:` key "is a tombstone the
    minute it is written". Six ticks is not a person; it is a track.

    `PoseReader` is a stage -- `latest()` returns what it last READ -- so a rig
    that built one and never ran it would exercise the no-pose path while
    believing it exercised the other.

    TASK 113 B.3 MADE IT LONGER AND MADE IT MOVE. The guard admits a mint only
    at `unknown_stable` or `known`, so a still face is never minted however long
    it is shown, and `entity_rows` would only ever see the `tr:` key this
    docstring calls a tombstone. `MINT_WINDOW_S + 1.0` was enough when eight
    frames were the whole floor; the status floor is `UNKNOWN_STABLE_SECONDS`
    further on.
    """
    end = rig.mono[0] + seconds
    n = 0
    while rig.mono[0] < end:
        rig.pose(slot("ok"))
        rig.tick([moving_face(x=1600.0, emb=A, tick_n=n)])
        n += 1


@pytest.mark.parametrize("head_yaw", [0.0, 30.0, -30.0])
def test_a_person_row_carries_the_bearing_through_the_head_pose(head_yaw):
    """TASK 113 B.2. The four columns task 111 D.1 put on an OBJECT row, on a
    person row, by the same arithmetic.

    A person row and an object row are read by one function (`_bearing_of`), so
    one carrying the compensated angle and the other not is how a reader ends
    up compensating one and not the other. At head yaw 0 the two frames agree,
    which is why 0 is tested and is not enough on its own; +30 and -30 catch
    the arithmetic and a mirrored axis.
    """
    rig = _posed_rig(head_yaw)
    _seen(rig)
    rows = _stored(rig)
    person = next(r for r in rows if r["key"].startswith(("id:", "anon:")))
    assert person["yaw"] is not None
    assert person["yaw_frame"] == "body"
    assert person["head_yaw_deg"] == pytest.approx(head_yaw)
    assert person["pose_age_s"] is not None
    assert person["body_yaw_deg"] == pytest.approx(
        head_yaw - math.degrees(person["yaw"]), abs=0.01)


def test_with_no_pose_a_person_row_says_the_camera_frame():
    """The common case -- a body that is not reporting. The four are null and
    `yaw_frame` names the camera, which is what tells a consumer "nobody told
    me where the head was" apart from "the head was at zero"."""
    rig = _posed_rig(0.0, reporting=False)
    _seen(rig)
    person = next(r for r in _stored(rig) if r["key"].startswith(("id:", "anon:")))
    assert person["yaw"] is not None
    assert person["body_yaw_deg"] is None
    assert person["head_yaw_deg"] is None
    assert person["pose_age_s"] is None
    assert person["yaw_frame"] == IDENTITY_TF


def test_the_person_row_and_the_roster_agree_on_one_angle():
    """The roster has carried these four since task 38 E.2 and the entity row
    now does too. Two publishers of one geometry, compared on one tick rather
    than each trusted against its own arithmetic."""
    rig = _posed_rig(-18.0)
    _seen(rig)
    person = next(r for r in _stored(rig) if r["key"].startswith(("id:", "anon:")))
    roster = rig.room.last_payload["roster"][0]
    assert roster["yaw_frame"] == person["yaw_frame"] == "body"
    assert roster["yaw_deg"] == pytest.approx(person["body_yaw_deg"], abs=0.01)
    assert roster["head_yaw_deg"] == pytest.approx(person["head_yaw_deg"])


def test_the_two_angles_on_a_person_row_are_from_one_tick():
    """`Store.set` writes only the columns it is given, so a column not named
    is a column not cleared. The compensated angle is written WITH `yaw` and
    never without it, or a row would carry two bearings from two moments."""
    import ast
    import inspect
    import textwrap

    from perception.room import RoomStage

    src = textwrap.dedent(inspect.getsource(RoomStage.entity_rows))
    tree = ast.parse(src)

    def columns_in(node) -> set[str]:
        out = set()
        for inner in ast.walk(node):
            if (isinstance(inner, ast.Subscript)
                    and isinstance(inner.slice, ast.Constant)
                    and isinstance(inner.slice.value, str)):
                out.add(inner.slice.value)
        return out

    #: Found through the AST and not by splitting the text at the `if`. A
    #: textual "appears after the branch" cannot tell a statement INSIDE the
    #: branch from one dedented out of it -- a mutant that moved the block out
    #: passed the first version of this test for exactly that reason.
    bbox_branch = None
    for node in ast.walk(tree):
        if isinstance(node, ast.If) and "bbox" in ast.dump(node.test):
            bbox_branch = node
            break
    assert bbox_branch is not None, "the bbox branch is gone"
    inside = columns_in(bbox_branch)
    for column in ("yaw", "body_yaw_deg", "yaw_frame", "head_yaw_deg", "pose_age_s"):
        assert column in inside, f"{column} is not written inside the bbox branch"
