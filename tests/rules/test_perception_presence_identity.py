"""Task 35 Part C's correction to Part B: presence and identity are two facts.

WHAT PART B GOT WRONG, WHICH IS WHAT THIS FILE IS FOR. Part B.1 aligned the
tracker's admission floor to the anonymous ledger's mint floor and wrote it as

    if track.status == STATUS_KNOWN and track.label: return True
    return bool(track.pid) and bool(track.pid_minted)

with the docstring "Nothing about a face the embedder has never once been able
to look at is evidence that a human is in the room."

A pid is minted from eight EMBEDDING-derived observations, and
`faces_stage.identify_stage` skips the embedder entirely for a detection whose
`identifiable` is False -- which is what rules 4's `MAX_YAW_RATIO` 0.7 makes a
**person in profile**. So under Part B's rule a real person, detected on every
frame, turned towards a screen or talking to somebody else in the room, was
never admitted to `entities` and never counted in `n_present`, for as long as
they stood there. Not someone facing away: SCRFD does not detect those at all
and there is no track to admit.

And `brain/turn/gates.py` decides the sign of the error. `presence_decision`
returns `(False, "nobody-visible")` -- the robot says nothing -- unless
`people > 0 or unknowns > 0`, while `n_present_from` in the same file returns
**1** when perception is blind, because "fail-open means SOLO means respond".
An over-count makes the robot answer an empty room; an under-count makes it go
silent on a person standing in front of it, which is the failure the gate
exists to prevent.

THE BUILD: presence from tracked-and-stable DETECTIONS, identity from
EMBEDDINGS, with ONE constant -- `persons.MINT_FRAMES` consistent observations
within `persons.MINT_WINDOW_S` -- applied to each. Two counters, one number,
two questions.

WHAT THIS FILE PINS.

  1. A person in profile (yaw past `MAX_YAW_RATIO`, never embedded, no pid) is
     counted PRESENT, and is still NOT recognised -- no label, no pid, no bank.
  2. The gate that would have muted the robot admits the turn for them.
  3. The floor is the same number on both sides, and neither counter is the
     other: seven detections are not a person, eight are; a track with a
     minted pid is admitted (the identity side is strictly stronger).
  4. The presence counter is a WINDOW, not a lifetime total -- a face seen
     once every two minutes never reaches it (the eleven-phantom shape).
  5. The costs, asserted rather than hoped for: the first-second gap, and the
     phantom residual.

These run offline: no ONNX, no GPU, no camera, no store socket.
"""

from __future__ import annotations

import numpy as np
import pytest
from brain.turn.gates import n_present_from, presence_decision
from perception.align import MAX_YAW_RATIO, Pose
from perception.detect_faces import Detection
from perception.faces_stage import Face, FrameFaces
from perception.ingest_head import FrameSlot
from perception.people import PeopleModel, PersonsStage
from perception.persistence import PERSON_TTL_S
from perception.persons import MINT_FRAMES, MINT_WINDOW_S
from perception.room import RoomStage
from perception.tick import LogLedger
from perception.track import UNKNOWN_STABLE_SECONDS, TrackManager

TICK = 0.125  # 8 Hz, the deployed pull rate


def unit(*values: float) -> np.ndarray:
    v = np.asarray(values, dtype=np.float32)
    return v / float(np.linalg.norm(v))


A = unit(1, 0, 0, 0, 0, 0, 0, 0)

#: A yaw ratio past rules 4's gate: a head in profile. `detect_faces` sets
#: `identifiable=False` at exactly this point and `faces_stage.identify_stage`
#: then never calls the embedder, which is the whole shape of the defect.
PROFILE_YAW = 0.8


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


def still_face(x: float = 860.0, *, emb=None, yaw: float = 0.1) -> Face:
    """One detection. `emb=None` is a face the embedder never looked at."""
    det = Detection(
        bbox=(x, 440.0, x + 200.0, 640.0), score=0.9,
        landmarks=np.zeros((5, 2), dtype=np.float32),
        pose=Pose(yaw_ratio=yaw, eye_roll_deg=0.0),
        admitted=True, identifiable=yaw <= MAX_YAW_RATIO,
    )
    return Face(detection=det, embedding=emb)


def profile_face(x: float = 860.0) -> Face:
    """A person in profile: detected, tracked, and never embedded."""
    f = still_face(x, emb=None, yaw=PROFILE_YAW)
    assert not f.detection.identifiable, "the fixture must be past the yaw gate"
    assert f.embedding is None, "a profile is never embedded (faces_stage)"
    return f


class _StubFaces:
    def __init__(self) -> None:
        self.last = FrameFaces(fresh=False, camera="ok", age_s=float("inf"))
        self.frame = None

    def see(self, faces) -> None:
        self.last = FrameFaces(fresh=True, camera="ok", age_s=0.0,
                               faces=list(faces), frame_wh=(1920, 1080))


def _slot() -> FrameSlot:
    return FrameSlot(frame=None, fresh=True, age_s=0.0, camera="ok",
                     camera_ok=True, dark_s=0.0, frozen_s=0.0)


class Rig:
    """The deployed stages -- `assign`, `update`, `room` -- on a hand clock."""

    def __init__(self) -> None:
        self.mono = [1000.0]
        self.wall = [1_800_000_000.0]
        self.faces = _StubFaces()
        self.store = LogLedger("test")
        self.persons = PersonsStage(self.faces, clock=lambda: self.mono[0])
        self.room = RoomStage(self.persons, faces=self.faces, store=self.store,
                              wall=lambda: self.wall[0], entities=False)

    def tick(self, faces=(), *, dt: float = TICK) -> None:
        self.faces.see(faces)
        self.persons.assign_stage(None)
        self.persons.update_stage(None)
        self.room(_slot())
        self.mono[0] += dt
        self.wall[0] += dt

    def run(self, seconds: float, faces=(), *, dt: float = TICK) -> None:
        end = self.mono[0] + seconds
        _n = 0
        while self.mono[0] < end:
            #: `faces` may be a CALLABLE taking the tick number, which is what a
            #: moving person needs: the old form passed one built `Face` and
            #: re-used the object every tick, so the bbox never changed and
            #: `motion_validated` never fired (task 113 B.3).
            self.tick(faces(_n) if callable(faces) else faces, dt=dt)
            _n += 1

    @property
    def payload(self):
        return self.room.last_payload

    @property
    def entities(self):
        return self.persons.people.entities


# =====================================================================
# 1. THE PERSON IN PROFILE
# =====================================================================


def test_a_person_in_profile_is_counted_present_and_never_recognised():
    """THE CORRECTION, IN ONE TEST, AND BOTH HALVES MATTER EQUALLY.

    A real person, detected on every frame, whose head never turns far enough
    towards the camera for rules 4 to let the embedder look at them. Under
    Part B.1 this room held nobody for as long as they stood in it.

    The second half is not a consolation prize: presence is not identity, and
    the robot must not invent a name, a pid or a bank out of a profile. "A
    person in profile is counted present and never recognised -- that is the
    truth of the room."
    """
    rig = Rig()
    rig.run(MINT_WINDOW_S * 2, [profile_face()])

    # PRESENT.
    assert rig.payload["n_present"] == 1, (
        "a person standing in front of the robot in profile is not counted "
        "present -- gates.py would return nobody-visible and the robot would "
        "say nothing to them")
    assert rig.payload["unknowns"] == 1 and rig.payload["people"] == 0
    assert len(rig.entities) == 1
    entity = next(iter(rig.entities.values()))
    assert entity.entered is True

    # AND NOT RECOGNISED.
    assert entity.identity is None, "a profile was given a name"
    assert entity.pid is None, "a profile was given a pid"
    assert rig.persons.ledger.persons == {}, "a profile minted a person"
    assert rig.persons.ledger.provisional == {}, "a profile reached the ledger"
    assert rig.payload["names"] == []
    # The key is the bottom of rules 5's ladder: no name, no pid, a track id.
    assert entity.key.startswith("tr:"), entity.key


def test_the_voice_gate_admits_a_turn_for_the_person_in_profile():
    """The consequence the floor exists for, read through the gate itself.

    `presence_decision` is the function that decides whether the robot speaks,
    and it is imported here rather than re-implemented: an assertion about
    `n_present` that does not end at this call is an assertion about a number,
    not about the robot going quiet on somebody.
    """
    rig = Rig()
    rig.run(MINT_WINDOW_S * 2, [profile_face()])
    room = dict(rig.payload)
    now = room["ts"] if isinstance(room.get("ts"), (int, float)) else 0.0
    # The payload's `ts` is wall-clock ISO in the deployed row; the gate parses
    # whatever it is given, so the freshness is handed to it directly.
    respond, why = presence_decision(room, now=now, fresh_s=1e9)
    assert (respond, why) == (True, "present"), (
        "the robot would have stayed silent on a person standing in front of "
        "it in profile")
    assert n_present_from(room, now=now, fresh_s=1e9) == 1


def test_a_profile_that_turns_to_the_camera_is_recognised_without_re_entering():
    """Presence does not have to be re-earned when identity arrives.

    The person was already a row; the embedder finally gets a look, the ledger
    mints a pid, and the row MIGRATES (rules 5, "token churn on one live track
    migrates the entity") rather than a second person appearing in the room.
    """
    rig = Rig()
    rig.run(MINT_WINDOW_S * 2, [profile_face()])
    assert rig.payload["n_present"] == 1
    before = next(iter(rig.entities.values()))
    first_seen = before.first_seen

    rig.run(MINT_WINDOW_S * 2, lambda n: [moving_face(emb=A, tick_n=n)])          # they turn round
    assert rig.payload["n_present"] == 1, "one human became two rows"
    assert len(rig.entities) == 1
    after = next(iter(rig.entities.values()))
    assert after.pid is not None and after.key.startswith("anon:")
    assert after.first_seen == first_seen, (
        "the migrated row lost the time the person had already been present")
    assert len(rig.persons.ledger.persons) == 1


# =====================================================================
# 2. ONE CONSTANT, TWO COUNTERS
# =====================================================================


def test_seven_detections_are_not_a_person_and_the_eighth_is():
    """The presence counter IS `MINT_FRAMES` within `MINT_WINDOW_S`, counted
    over detections. Not "more than one", and not a second number."""
    rig = Rig()
    for _ in range(MINT_FRAMES - 1):
        rig.tick([profile_face()])
    assert rig.entities == {}, f"{MINT_FRAMES - 1} detections opened a row"
    assert rig.payload["n_present"] == 0
    assert rig.persons.people.not_admitted == MINT_FRAMES - 1

    rig.tick([profile_face()])
    assert len(rig.entities) == 1, "the eighth detection did not admit"
    assert rig.payload["n_present"] == 1


def test_the_presence_counter_is_a_window_not_a_lifetime_total():
    """The eleven-phantom shape, against the DETECTION counter.

    One detection every two minutes, eleven times -- far past the 10 s history
    `Track._prune` keeps and past `TRACK_TTL_S` -- never reaches eight inside
    five seconds. A counter that simply added up `sightings` would call this a
    person on the eighth glance of the day.
    """
    rig = Rig()
    for _ in range(11):
        rig.tick([profile_face(1400.0)])
        rig.run(120.0, [], dt=1.0)
    assert rig.entities == {}, "a phantom is standing in the room"
    assert rig.payload["n_present"] == 0
    assert rig.persons.people.not_admitted == 11


def test_the_two_counters_are_the_same_number_asked_of_different_evidence():
    """`MINT_FRAMES` / `MINT_WINDOW_S` is named once and read by both sides.

    The identity counter is strictly the stronger of the two: every embedded
    observation is a detection, so a track the ledger has minted has always
    cleared the detection floor as well. Asserted, because it is what makes
    the detection floor safe to be the presence floor -- it can never take
    presence away from somebody the ledger has already recognised.
    """
    from perception import people as people_mod

    assert not hasattr(people_mod, "PERSON_ENTER_STABLE_S")
    assert not any(n.startswith("PERSON_ADMIT") for n in dir(people_mod))
    assert (MINT_FRAMES, MINT_WINDOW_S) == (8, 5.0)      # rules 5, `Mint`

    rig = Rig()
    rig.run(MINT_WINDOW_S * 2, lambda n: [moving_face(emb=A, tick_n=n)])            # a frontal face
    track = next(iter(rig.persons.tracker.tracks.values()))
    now = rig.persons.now
    assert track.pid_minted, "the identity counter did not mint"
    assert track.detections_in(now, MINT_WINDOW_S) >= MINT_FRAMES, (
        "a minted pid must imply the detection floor was cleared")
    assert PeopleModel.admitted(track, now)

    described = rig.persons.describe()["admission"]
    assert described["floor"] == (
        f"{MINT_FRAMES} consistent hits within {MINT_WINDOW_S} s")
    assert described["presence_from"] == "detections"
    assert described["identity_from"] == "embeddings"


def test_a_known_track_is_admitted_outright():
    """Section 2's strict entry is a longer and stricter hold than either
    counter, so a `known` track never waits on a detection count."""
    model = PeopleModel()
    mgr = TrackManager()
    result = mgr.assign([still_face(emb=A)], 1000.0)
    mgr.update(1000.0, result)
    track = next(iter(mgr.tracks.values()))
    track.status, track.label = "known", "Ryan"
    assert track.detections_in(1000.0, MINT_WINDOW_S) < MINT_FRAMES
    assert PeopleModel.admitted(track, 1000.0)
    model.tick([track], 1000.0)
    assert model.names(1000.0) == ["Ryan"]


# =====================================================================
# 3. THE TWO COSTS, ASSERTED
# =====================================================================


def test_the_first_second_gap_is_taken_and_measured():
    """Eight detections at 8 Hz is 0.875 s, so `n_present` reads 0 across the
    first seven eighths of a second of a new face and `gates.py`'s `solo`
    stays true over it. Accepted, on the side the gate already chose, and
    still shorter than the 3.0 s hold this floor replaced."""
    rig = Rig()
    t0 = rig.mono[0]
    gap = None
    for _ in range(16):
        rig.tick([profile_face()])
        if rig.payload["n_present"] == 1 and gap is None:
            gap = rig.mono[0] - TICK - t0
    assert gap == pytest.approx((MINT_FRAMES - 1) * TICK, abs=1e-9), gap
    assert gap < 3.0, "the new gap is longer than the hold it replaced"


def test_the_phantom_residual_is_taken_knowingly():
    """A face caught in one head glance is eight detections in one second, so
    it is counted present and lives out `PERSON_TTL_S` + `PERSON_LEAVE_HOLD_S`.

    THIS TEST ASSERTS THE COST, not a fix. It is here so the next reader
    cannot mistake the residual for an oversight: what the eleven phantoms of
    results 34 actually cost was a durable, gallery-matchable BANK, and Part
    B.2's dwell gate -- untouched by this correction -- is what stops that.
    """
    rig = Rig()
    #: PAST THE STATUS FLOOR (task 113 B.3): 1.5 s mints nothing for anybody now,
    #: so a test about the pid a glance leaves behind has to outlast
    #: `UNKNOWN_STABLE_SECONDS`. It is still a glance -- far short of the 20 s
    #: bank floor, which is what this test is about.
    rig.run(UNKNOWN_STABLE_SECONDS + 1.5,
            lambda n: [moving_face(emb=A, tick_n=n)])
    assert rig.payload["n_present"] == 1, "the glance is counted present"
    pid = next(iter(rig.persons.ledger.persons))
    assert rig.persons.ledger.persons[pid].prototypes == [], (
        "the glance earned a durable bank -- B.2's gate is not holding")

    rig.run(PERSON_TTL_S + 20.0, [])
    assert rig.payload["n_present"] == 0, "the residual outlived the TTL"
