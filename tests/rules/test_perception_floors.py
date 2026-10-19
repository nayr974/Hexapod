"""Task 35 Part B: the three floors, one number, and the one occupancy pass.

WHAT WENT WRONG, WHICH IS WHAT THESE TESTS ARE FOR (results 34). Between
07:17Z and 07:37Z on 2026-09-13, in a room Ryan had left, perception minted
**eleven anonymous persons**. Eight of them lived 42.1 to 42.3 s -- which is
`PERSON_TTL_S` 30 plus `PERSON_LEAVE_HOLD_S` 12 to the tenth of a second, the
exact lifetime of a face seen once and never again -- and every one of them sat
at an image bearing between 21 and 46 degrees. Asked what is over there, Ryan
said "no, there isn't", and then: "possibly actually, there are two small
pieces of art that have a face on the wall." `anon:cda8c2` lived 58.7 s, was
never seen again, and holds ten prototypes.

THREE FLOORS EXISTED AND DISAGREED, and the disagreement is the defect:

    the anon ledger mints a pid      8 consistent hits within 5.0 s
    the tracker admits to `entities` 3.0 s of ANY track, embedded or not
    a pid is banked                  nothing at all beyond the mint

So a face the embedder had never once been able to look at became a person in
the room after three seconds, and a face that cleared the mint during a single
head glance walked away with a durable, gallery-matchable bank.

WHAT THIS FILE PINS.

  1. A single-tick detection reaches NEITHER `entities` NOR a bank.
  2. A synthetic eleven-phantom day -- one detection every two minutes, at one
     bearing, which is the shape of the 07:17Z-07:37Z hour -- produces zero
     person rows and zero banks.
  3. A real entry still works: it mints, it banks AT THE DWELL and not before,
     and it wakes once. Twice over -- synthetically here, and against the
     recorded `34-c3-one-person` when its replay report is on the box.
  4. The published occupancy count and the published roster are ONE pass, at
     the precision the roster is published to, including at the millisecond
     where they used to come apart.

These run offline: no ONNX, no GPU, no camera, no store socket.
"""

from __future__ import annotations

import json
import pathlib

import numpy as np
import pytest
from perception.align import Pose
from perception.detect_faces import Detection
from perception.faces_stage import Face, FrameFaces
from perception.ingest_head import FrameSlot
from perception.people import AGE_PRECISION, PeopleModel, PersonsStage
from perception.persistence import IN_VIEW_GRACE_S, PERSON_TTL_S
from perception.persons import (
    ANON_WAKE_DWELL_S,
    MINT_FRAMES,
    MINT_WINDOW_S,
    PROV_TTL_S,
    Person,
    bank_gate_arms,
    bank_is_open,
)
from perception.pixel_scale import MIN_BBOX_MOTION_PX, MIN_BBOX_MOTION_SAMPLES
from perception.room import RoomStage
from perception.tick import LogLedger
from perception.track import (
    ATTENTION_AWAY_MIN_S,
    ATTENTION_WINDOW_S,
    ATTENTION_YAW_MAX,
    UNKNOWN_STABLE_SECONDS,
    TrackManager,
)

TICK = 0.125  # 8 Hz, the deployed pull rate


# ------------------------------------------------------------------ helpers


def unit(*values: float) -> np.ndarray:
    v = np.asarray(values, dtype=np.float32)
    return v / float(np.linalg.norm(v))


A = unit(1, 0, 0, 0, 0, 0, 0, 0)

#: The phantoms were all at ONE image bearing (21-46 degrees over twenty
#: minutes, which is a thing on a wall, not a person walking about). This is
#: that bearing: a fixed bbox, never moved between detections.
WALL_X = 1400.0


#: TASK 113 B.3: A PERSON MOVES AND A PHOTOGRAPH DOES NOT, and after Ryan's
#: ruling ("Yes.", 2026-09-28) that difference decides whether a pid is minted at
#: all. So the two are separate helpers with names that say which is which, and
#: no test has to know a default to read what it has.
#:
#: Every fixture in this tree used to hold its person at ONE bbox for a whole
#: visit -- 39 tests failed the moment the guard landed, all of them "a person"
#: standing like a photograph, because nothing before this cared whether a face
#: moved. That is the finding, not the breakage.
#:
#: The drift is `MOVE_PX_PER_TICK` a tick, chosen so a track clears
#: `MIN_BBOX_MOTION_PX` (4.167 px at this resolution) inside the mint window
#: rather than long after it: the guard should cost a real person a couple of
#: seconds, and a fixture that crept slower would be measuring the fixture.
MOVE_PX_PER_TICK = 3.0

#: Ticks of `MOVE_PX_PER_TICK` drift needed to clear `MIN_BBOX_MOTION_PX`, plus
#: the sample floor the tracker needs before it will look at the spread at all.
#: Derived from the two constants rather than counted by hand, so a change to
#: either moves this with it.
MINT_BBOX_TICKS = max(
    MIN_BBOX_MOTION_SAMPLES,
    int(MIN_BBOX_MOTION_PX / MOVE_PX_PER_TICK) + 1,
) + int(UNKNOWN_STABLE_SECONDS / TICK) + 1


def moving_face(x: float = 860.0, *, emb=None, yaw: float = 0.1,
                tick_n: int = 0) -> Face:
    """A person: the bbox advances `MOVE_PX_PER_TICK` per tick from `x`."""
    return still_face(x + MOVE_PX_PER_TICK * tick_n, emb=emb, yaw=yaw)


def still_face(x: float = 860.0, *, emb=None, yaw: float = 0.1) -> Face:
    """A photograph: one bbox, for ever. `motion_validated` never fires."""
    det = Detection(
        bbox=(x, 440.0, x + 200.0, 640.0), score=0.9,
        landmarks=np.zeros((5, 2), dtype=np.float32),
        pose=Pose(yaw_ratio=yaw, eye_roll_deg=0.0),
        admitted=True, identifiable=True,
    )
    return Face(detection=det, embedding=emb)


class _StubFaces:
    """A `FaceStage` seen through the three attributes the stages read."""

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
        self.events: list[str] = []
        self.wakes: list[dict] = []

    def tick(self, faces=(), *, dt: float = TICK) -> None:
        self.faces.see(faces)
        self.persons.assign_stage(None)
        self.persons.update_stage(None)
        # The wakes are read BEFORE the room stage runs: `RoomStage` drains
        # them with `take_wakes()`, which is what makes "one wake per person"
        # once, so a second reader after it always sees an empty list.
        self.wakes += list(self.persons.pending_wakes)
        self.room(_slot())
        self.events += [e.type for e in self.persons.last_events]
        self.mono[0] += dt
        self.wall[0] += dt

    def run(self, seconds: float, faces=(), *, dt: float = TICK) -> None:
        """`faces` is a list or a CALLABLE taking the tick number.

        A callable is what a moving person needs: the old form passed one built
        `Face` and re-used the object every tick, so the bbox never changed and
        `motion_validated` never fired. A list still works and still means a
        photograph -- which is now a thing a test can mean on purpose.
        """
        end = self.mono[0] + seconds
        n = 0
        while self.mono[0] < end:
            self.tick(faces(n) if callable(faces) else faces, dt=dt)
            n += 1

    @property
    def payload(self):
        return self.room.last_payload

    @property
    def ledger(self):
        return self.persons.ledger

    @property
    def entities(self):
        return self.persons.people.entities

    def banks(self) -> dict[str, int]:
        return {pid: len(p.prototypes) for p in self.ledger.persons.values()
                for pid in (p.pid,) if p.prototypes}


# =====================================================================
# 1. ONE FRAME IS NOT A PERSON
# =====================================================================


def test_a_single_tick_detection_reaches_neither_entities_nor_a_bank():
    """Task 35 Part B.1 and B.2, the smallest case of the whole part.

    Before this part, one frame opened an `entities` row that entered the room
    3.0 s later and took `PERSON_TTL_S` + `PERSON_LEAVE_HOLD_S` = 42 s to die,
    emitting a full `person.enter`/`person.leave` pair around a face nothing
    ever saw again -- the 42.1-42.3 s lifetimes in results 34.
    """
    rig = Rig()
    rig.tick([still_face(WALL_X, emb=A)])

    assert rig.entities == {}, "one frame opened an entities row"
    assert rig.ledger.persons == {}, "one frame minted a pid"
    assert rig.banks() == {}
    assert rig.payload["n_present"] == 0 and rig.payload["roster"] == []
    assert rig.persons.people.not_admitted == 1

    # And it stays nothing: no enter, no leave, for longer than the lifetime
    # the eight phantoms had.
    rig.run(PERSON_TTL_S + 20.0, [])
    assert rig.events == []
    assert rig.wakes == []
    assert rig.entities == {} and rig.ledger.persons == {}


def test_a_few_frames_short_of_the_mint_are_still_not_a_person():
    """The frame floor is `MINT_FRAMES` within `MINT_WINDOW_S`, not "more than
    one" -- and AFTER TASK 113 B.3 the frame floor is no longer sufficient.

    **THIS TEST'S SECOND HALF CHANGED WHEN RYAN RULED** ("Yes.", 2026-09-28). The
    eighth hit used to mint; now the cluster is full and the mint is WITHHELD,
    because this face is at `WALL_X` and has never moved, so its track never
    reaches `unknown_stable`. That is the whole ruling: eight frames of a
    photograph are still a photograph.

    The old assertion is kept as the contrast below, inverted, because the
    interesting fact is no longer "the eighth mints" but "the eighth would have".
    """
    rig = Rig()
    for _ in range(MINT_FRAMES - 1):
        rig.tick([still_face(WALL_X, emb=A)])
    assert rig.entities == {} and rig.ledger.persons == {}
    assert rig.ledger.provisional, "the evidence is gathering, in a cluster"

    rig.tick([still_face(WALL_X, emb=A)])              # the eighth
    assert rig.ledger.persons == {}, "a still face minted under the guard"
    #: The cluster IS full -- the guard refuses the mint, not the clustering, so
    #: the pid lands on the first tick the thing moves and not eight frames later.
    window = [c for c in rig.ledger.provisional.values() if len(c.vectors) >= MINT_FRAMES]
    assert window, "the guard refused the clustering too, which would delay a person"
    assert rig.ledger.describe()["counters"]["mint_withheld"] >= 1, (
        "the refusal is not counted, so nobody can price it")

    #: AND IT IS STILL IN THE ROOM, on the third rung of rules 5's ladder.
    #:
    #: My first draft of this test asserted `rig.entities == {}` and was WRONG:
    #: Ryan's ruling is explicit that presence does not move ("the robot knows
    #: someone is in the room at the same moment either way"), and admission
    #: counts DETECTIONS, so eight detections are a present thing whether or not
    #: a pid was minted. What must be true is the KEY: `id:<name>` else
    #: `anon:<pid>` else `tr:<track_id>`, and a face with no pid is the third
    #: rung. The first run of the guard published `anon:<provisional_id>` here --
    #: a phantom wearing an anonymous person's key with no ledger row behind it --
    #: which is the defect this assertion now holds shut.
    assert list(rig.entities), "presence moved: the guard is not supposed to"
    key = next(iter(rig.entities))
    assert key.startswith("tr:"), f"a face with no pid is keyed {key!r}"
    assert rig.entities[key].pid is None, "a provisional token became a pid"


def test_the_same_eight_frames_mint_the_moment_the_thing_moves():
    """The other side of the guard, and the reason its cost is 2.571 s and not
    2.571 s plus five more: the cluster survives the refusal, so the tick that
    validates motion mints immediately off evidence already gathered."""
    rig = Rig()
    for _ in range(MINT_FRAMES):
        rig.tick([still_face(WALL_X, emb=A)])
    assert rig.ledger.persons == {}, "precondition: withheld while still"

    #: Now it moves. Nothing else changes -- same embedding, same rig.
    for n in range(1, MINT_BBOX_TICKS + 1):
        rig.tick([moving_face(WALL_X, emb=A, tick_n=n)])
    assert list(rig.ledger.persons), (
        "a face that moved past the motion bar still did not mint")


# =====================================================================
# 2. THE ELEVEN-PHANTOM DAY
# =====================================================================


def test_eleven_phantoms_two_minutes_apart_produce_no_rows_and_no_banks():
    """The 07:17Z-07:37Z hour, synthesised: one detection every two minutes at
    one bearing, eleven times.

    Nothing is minted, nothing enters the room, nothing is banked, and
    `n_present` -- which `brain/turn/gates.py:481` reads to decide whether the
    robot is alone -- never leaves zero.

    **THE CONCLUSION IS UNCHANGED AND THE REASON MOVED TWICE.** It used to be
    `PROV_TTL_S`: two minutes was far past the 10 s cluster horizon, so each
    detection was a fresh cluster of one hit, dropped before the next arrived.
    Task 113 B.4 took the hold to 300 s on Ryan's word, so the clusters now
    SURVIVE the two-minute gaps and accumulate -- and it makes no difference,
    because `MINT_FRAMES` counts hits inside `MINT_WINDOW_S` (5 s) and a
    detection every two minutes never puts more than one there. B.3 adds a third
    independent reason: a bearing that never moves is never minted at all.

    Three guards, any one of which is sufficient, which is why this hour produced
    nothing then and produces nothing now. The assertion below is on the FRAME
    window, since that is the one now doing the work.
    """
    rig = Rig()
    assert 120.0 > MINT_WINDOW_S, (
        "the premise: a detection every two minutes puts one hit in the mint "
        "window, whatever the cluster horizon is")
    for _ in range(11):
        rig.tick([still_face(WALL_X, emb=A)])          # one detection
        rig.run(120.0, [], dt=1.0)               # two minutes of an empty room

    assert rig.ledger.persons == {}, "a phantom minted a pid"
    assert rig.ledger.minted == 0
    assert rig.banks() == {}, "a phantom holds a bank"
    assert rig.entities == {}, "a phantom is standing in the room"
    assert rig.events == [], f"a phantom emitted room events: {set(rig.events)}"
    assert rig.wakes == [], "a phantom woke the robot"
    assert rig.persons.people.not_admitted == 11
    assert {r["n_present"] for r in [rig.payload]} == {0}


def test_a_face_that_clears_the_mint_in_one_glance_still_never_banks():
    """The harder half, and the reason B.2 exists as well as B.1.

    The eleven were MINTED, so they cleared 8-in-5 -- a picture on a wall
    carried across one head glance is eight frames at 8 Hz. The admission
    floor alone does not stop that; the banking gate does. The pid exists, the
    row exists, and the durable, gallery-matchable bank does not -- and ten
    seconds after the glance the pid cannot be matched by anything either,
    because the visit's evidence expires on the provisional cluster's own
    horizon.

    **AFTER TASK 113 B.3 (Ryan, 2026-09-28) THE WALL PICTURE IS NOT MINTED AT
    ALL**, so the banking question no longer arises for it and the paragraph above
    is the history of what the store holds rather than what the robot now does.
    The eleven in results 34 were minted; a twelfth would not be. Both halves are
    asserted below, because the banking rule is still a real rule for a real
    person and the two used to be one test.
    """
    rig = Rig()
    rig.run(1.5, [still_face(WALL_X, emb=A)])          # one glance, twelve frames
    assert rig.ledger.persons == {}, "the wall picture minted under the guard"
    assert rig.ledger.describe()["counters"]["mint_withheld"] >= 1

    #: The rule this test was written for, on a face that DID move: one glance is
    #: a pid and no bank. Ryan's ruling changed who gets a pid, not what a glance
    #: earns.
    #: PAST `UNKNOWN_STABLE_SECONDS`, and that is the guard's cost stated as a
    #: fixture: a glance of 1.5 s now mints NOTHING for anybody, because the
    #: status a mint needs is 3.0 s of age away. The old test ran 1.5 s and
    #: minted; the new one has to wait, which is the 2.571 s Ryan was quoted.
    moving = Rig()
    moving.run(UNKNOWN_STABLE_SECONDS + 1.5,
               lambda n: [moving_face(emb=A, tick_n=n)])
    pid = next(iter(moving.ledger.persons))
    person = moving.ledger.persons[pid]
    assert person.prototypes == [], "a head glance earned a bank"
    assert person.banked_at is None
    assert person.evidence, "and it must still be matchable during its visit"

    moving.run(PROV_TTL_S + 2.0, [])
    assert person.evidence == [], "the visit's evidence outlived the visit"
    assert person.best_cos(A) == 0.0, (
        "a pid that never earned a bank must not be matchable afterwards -- "
        "that is the 'match a real person to a ghost' harm")
    assert rig.banks() == {}


def test_the_bank_gate_is_the_dwell_constant_and_the_attention_rule():
    """`bank_is_open` as a function: one constant, and rules 3's flag."""
    p = Person(pid="x", visit_start=0.0)
    assert not bank_is_open(p, attentive=True, now=ANON_WAKE_DWELL_S - 0.001)
    assert not bank_is_open(p, attentive=False, now=ANON_WAKE_DWELL_S + 60.0)
    assert bank_is_open(p, attentive=True, now=ANON_WAKE_DWELL_S)


def test_a_person_who_never_looks_at_the_robot_dwells_but_does_not_bank():
    """rules 3's yaw ratio, as the second half of the gate. The track embeds
    (it is inside rules 4's 0.7 gate) and mints, so the robot knows somebody is
    there; it just does not learn a face that has never once faced it."""
    rig = Rig()
    away = 0.5
    assert ATTENTION_YAW_MAX < away < 0.7
    rig.run(ANON_WAKE_DWELL_S + 5.0, lambda n: [moving_face(emb=A, yaw=away, tick_n=n)])
    person = next(iter(rig.ledger.persons.values()))
    assert not person.prototypes and person.banked_at is None
    assert rig.ledger.bank_withheld > 0
    assert person.dwell_s(rig.mono[0]) > ANON_WAKE_DWELL_S


# =====================================================================
# 3. A REAL ENTRY STILL WORKS
# =====================================================================


def test_a_real_entry_mints_banks_at_the_dwell_and_wakes_once():
    """The floors must not cost a person who is actually there.

    This is the assertion the brief told the agent to stop on rather than
    lower the floor to satisfy: one human, present and attentive, mints, is
    admitted to `entities`, enters once, banks -- AT the dwell and not one
    tick before it -- and wakes once.
    """
    rig = Rig()
    rig.run(ANON_WAKE_DWELL_S + 10.0, lambda n: [moving_face(emb=A, tick_n=n)])

    assert len(rig.ledger.persons) == 1, "one human is one pid"
    person = next(iter(rig.ledger.persons.values()))
    assert list(rig.entities) == [f"anon:{person.pid}"]
    assert rig.events.count("person.enter") == 1
    assert rig.payload["n_present"] == 1

    # Banked, and banked at the dwell.
    assert person.prototypes, "a real entry did not bank"
    assert person.banked_at is not None
    banked_after = person.banked_at - person.visit_start
    assert banked_after == pytest.approx(ANON_WAKE_DWELL_S, abs=2 * TICK), (
        f"the bank opened {banked_after} s into the visit, not at "
        f"{ANON_WAKE_DWELL_S}")

    # Woken once, on the same floor.
    dwell = [w for w in rig.wakes if str(w.get("kind", "")).endswith(":dwell")]
    assert len(dwell) == 1 and dwell[0]["pid"] == person.pid
    assert dwell[0]["dwell_s"] >= ANON_WAKE_DWELL_S

    # The admission was the mint and nothing slower: the entity appeared
    # inside the mint window, not after a hold of its own.
    entity = next(iter(rig.entities.values()))
    assert (entity.first_seen - 1000.0) <= MINT_WINDOW_S


@pytest.mark.parametrize("name", ["34-c3-one-person", "34-c3-enter-dwell-leave"])
def test_the_recorded_sequences_replay_report_says_the_same(name):
    """The same three claims, against Ryan's own recorded frames.

    A replay needs the GPU stack (TensorRT, nvimgcodec) and the recording
    under `~/bench-archive/31/`, neither of which the workspace venv pytest
    runs in has -- Part E is what puts the replay itself into `make test`. So
    what is asserted here is the REPORT the deployed
    `perception-tick --replay ... --assert-rules` wrote under `bench/35/`,
    which is a record of a real run on real frames, and the test SKIPS WITH A
    REASON rather than passing when that file is absent.
    """
    report = (pathlib.Path(__file__).resolve().parents[2]
              / "bench" / "35" / "gx10-1" / f"35b-replay-{name}.json")
    if not report.exists():
        pytest.skip(f"no replay report at {report}; run "
                    f"`perception-tick --replay ~/bench-archive/31/{name} "
                    f"--assert-rules --report {report}` on the box")
    data = json.loads(report.read_text(encoding="utf-8"))

    # TASK 35 PART C: A REPORT FROM BEFORE THE CORRECTION IS AS GOOD AS ABSENT,
    # AND IS SKIPPED FOR THE SAME REASON. Part C moved the admission floor from
    # the ledger's EMBEDDINGS to the track's DETECTIONS -- so `n_present`, the
    # roster, the `person.enter` keys and `sightings_not_admitted` in these
    # reports were all produced by a rule this tree no longer runs. Asserting
    # against them would be asserting that the OLD code passed, which it did.
    # `admission.counted_over` is the field the corrected build writes; its
    # absence dates the file. Re-run the replay and this test measures again.
    if "counted_over" not in (data.get("persons", {}).get("admission") or {}):
        pytest.skip(
            f"{report.name} predates task 35 Part C's presence correction "
            "(no `persons.admission.counted_over`): re-run "
            f"`perception-tick --replay ~/bench-archive/31/{name} "
            f"--assert-rules --report {report}` on the box before Part E")

    checks = {c["name"].split(":")[0].split(" ")[0]: c for c in data["checks"]}
    assert checks["R2"]["status"] == "pass", checks["R2"]["detail"]
    assert checks["R3"]["status"] == "pass", checks["R3"]["detail"]
    assert checks["R4"]["status"] == "pass", checks["R4"]["detail"]

    rows = data["timeline"]
    minted = next((r for r in rows if r["minted"]), None)
    banked = next((r for r in rows if r["banked"]), None)
    assert minted is not None, "the real entry did not mint"
    assert banked is not None, "the real entry did not bank"
    # Banked at the dwell, not at the mint. The mint lands about a second into
    # the sequence (eight frames at 8 Hz) and the bank opens nineteen seconds
    # later, when the person has been present for `ANON_WAKE_DWELL_S` -- which
    # the roster row at that very tick states in its own `present_s`. The gap
    # between the two is the whole of Part B.2, in real recorded time.
    assert banked["t"] > minted["t"] + MINT_WINDOW_S
    present = [r["present_s"] for r in banked["roster"] if r["present_s"]]
    assert present and max(present) >= ANON_WAKE_DWELL_S
    assert len([w for w in data["wakes"]
                if str(w.get("kind", "")).endswith(":dwell")]) == 1
    assert data["persons"]["ledger"]["bank_gate"]["dwell_s"] == ANON_WAKE_DWELL_S
    assert data["persons"]["admission"]["floor"] == (
        f"{MINT_FRAMES} consistent hits within {MINT_WINDOW_S} s")


# =====================================================================
# 4. ONE OCCUPANCY PASS
# =====================================================================


def test_the_count_and_the_roster_agree_at_the_millisecond_they_came_apart():
    """TASK 35 PART B.3, reproduced as a unit.

    `34-c3-enter-dwell-leave`, tick 157, t 19.626 s: the published `n_present`
    read 1 while the roster held two rows whose published ages -- 0.0 s and
    4.0 s -- both sit inside rules 1's 4.0 s in-view grace. One entity's true
    age was 4.0000-and-a-bit seconds. The count decided from the raw float and
    said "gone"; the roster published `round(age, 3)` and said "here".
    `gates.py:481` reads that count to decide whether the robot is alone.

    The fix is that the age is measured ONCE, at the precision it is
    published at, and the count, the roster flag and the age all come from one
    pass over `entities`.
    """
    rig = Rig()
    rig.run(MINT_WINDOW_S + 1.0, lambda n: [moving_face(emb=A, tick_n=n)])
    entity = next(iter(rig.entities.values()))

    # Stand the entity exactly where tick 157 stood it: an age that is over
    # the grace as a float and exactly the grace once published.
    entity.last_seen = rig.mono[0] - (IN_VIEW_GRACE_S + 1e-4)
    assert (rig.mono[0] - entity.last_seen) > IN_VIEW_GRACE_S
    assert entity.age_s(rig.mono[0]) == round(IN_VIEW_GRACE_S, AGE_PRECISION)

    rig.tick([])                                  # publish, seeing nobody
    row = rig.payload
    roster = row["roster"]
    in_view = [r for r in roster if r["last_seen_age_s"] <= IN_VIEW_GRACE_S]
    named = len({r["identity"] for r in in_view if r["identity"]})
    unknowns = sum(1 for r in in_view if not r["identity"])

    assert row["n_present"] == row["people"] + row["unknowns"]
    assert [row["people"], row["unknowns"]] == [named, unknowns], (
        f"the published count and the published roster disagree: "
        f"{row['people']}/{row['unknowns']} against {named}/{unknowns}")
    # And the row's own flag says the same thing as its own age.
    for r in roster:
        assert bool(r["in_view"]) == (r["last_seen_age_s"] <= IN_VIEW_GRACE_S)


def test_the_occupancy_pass_counts_one_human_once_and_returns_its_keys():
    """`Occupancy` is the one pass; `names`, `unknowns`, `n_present`, the
    tri-state and every roster row's flag are read off it."""
    model = PeopleModel()
    mgr = TrackManager()
    result = mgr.assign([still_face(100.0, emb=A), still_face(900.0, emb=A)], 1000.0)
    mgr.update(1000.0, result)
    known, stranger = mgr.live()
    known.pid, known.pid_minted = "aaa111", True
    known.status, known.label = "known", "ryan"
    stranger.pid, stranger.pid_minted = "bbb222", True
    # Task 35 Part C: presence is counted over DETECTIONS, so the stranger
    # needs the window's worth of them. `mgr.assign` was called once here;
    # the rest are filled in as the camera would have delivered them. The
    # `known` track does not need them (section 2's strict entry is the
    # longer hold), and that asymmetry is the point of the two counters.
    for i in range(MINT_FRAMES):
        stranger.seen_at.appendleft(1000.0 - i * TICK)
    model.tick([known, stranger], 1000.0)

    occ = model.occupancy(1000.0)
    assert occ.names == ("ryan",) and occ.unknowns == 1
    assert occ.people == 1 and occ.n_present == 2
    assert occ.in_view == frozenset(model.entities)
    assert model.names(1000.0) == list(occ.names)
    assert model.unknowns(1000.0) == occ.unknowns
    assert model.snapshot(1000.0)["n_present"] == occ.n_present
    assert sorted(model.snapshot(1000.0)["in_view"]) == sorted(occ.in_view)


# =====================================================================
# 5. ONE CONSTANT, NAMED ONCE
# =====================================================================


def test_there_is_no_second_admission_constant_in_people():
    """Task 35 Part B.1's actual requirement, as a test.

    Not "the two numbers are equal" -- two numbers that happen to agree is the
    state this part removed. `people.py` owns no admission threshold at all;
    the floor is `persons.MINT_FRAMES` within `persons.MINT_WINDOW_S`, named
    once, where the evidence is gathered.
    """
    from perception import people as people_mod

    assert not hasattr(people_mod, "PERSON_ENTER_STABLE_S")
    assert not any(n.startswith("PERSON_ADMIT") for n in dir(people_mod))
    assert (MINT_FRAMES, MINT_WINDOW_S) == (8, 5.0)      # rules 5, `Mint`

    rig = Rig()
    described = rig.persons.describe()
    assert described["admission"]["floor"] == (
        f"{MINT_FRAMES} consistent hits within {MINT_WINDOW_S} s")
    assert described["ledger"]["bank_gate"]["dwell_s"] == ANON_WAKE_DWELL_S


# =====================================================================
# 6. TASK B.0.1 -- BOTH ARMS OF THE BANK GATE, ON THE ROW A READER HAS
# =====================================================================
#
# `absorbs` and `bank_withheld` are the gate saying yes and the same gate
# saying no. Task 35 B.2 put them in `AnonLedger.describe()` at the TOP level,
# which `tick.stage_counters` does not walk, so from 2026-09-13 to 2026-09-26
# they reached the replay report and nothing else. Results 113 A.3 census A.3-2
# read `json LIKE '%absorbs%'` 0 and `'%bank_withheld%'` 0 over the whole store,
# against 17,701 rows for `wakes_withheld_labelled`, which sits one level down
# in `counters` and is therefore on the row.
#
# The question they answer could not be answered any other way. The gate is a
# conjunction and its `attentive` half is published only to `faces.json`, a
# `RuntimeDirectory` file rewritten every tick with no history -- A.3 read
# `json_type(json,'$.attentive')` NULL on all 3,720 presence rows -- so "how
# often did the gate say yes and how often no" was a reconstruction from the
# presence timeline and nothing better.
#
# SO THESE TESTS DRIVE THE GATE TO BOTH ARMS AND THEN THROUGH THE WRITER. A
# test that only ever opens the gate proves one counter of two, and a fixture
# hand-written as a dict shaped like the row proves neither: the row here is
# built by `PerceptionTick.summary_row`, the real writer, over
# `PersonsStage.describe()`, walked by the real `stage_counters`.


def _summary_counters(rig: Rig) -> dict:
    """`tick_summary.stage_counters['persons.ledger']`, off the real writer.

    The stages are the deployed bound methods (`PersonsStage.stages()` returns
    `[assign_stage, update_stage]`), because that pair is what defeated the
    first cut of `stage_counters` -- two methods of one owner, neither carrying
    a `describe`. Nothing here runs a stage: the row is built from `describe()`.
    """
    from perception.tick import PerceptionTick

    tick = PerceptionTick(stages=list(rig.persons.stages()),
                          ledger=LogLedger("test"))
    row = tick.summary_row()
    return row["stage_counters"]["persons.ledger"]


def test_the_bank_gate_saying_yes_arrives_on_the_tick_summary_row():
    """The `absorbs` arm, and the dwell arm of the withholding beside it.

    One rig, read twice, because the same person supplies both answers in
    order: for the first `ANON_WAKE_DWELL_S` he is attentive and under the
    dwell, so every absorb-bar observation is WITHHELD, and past the dwell the
    same observations bank. The withheld count here is withheld for a named
    reason -- the dwell, with `attentive` true throughout -- and it is asserted
    against `person.banked_at`, which is when the gate opened.
    """
    rig = Rig()

    # 1. Before the dwell: the gate is shut on its dwell arm alone.
    rig.run(ANON_WAKE_DWELL_S - 2.0, lambda n: [moving_face(emb=A, tick_n=n)])
    person = next(iter(rig.ledger.persons.values()))
    assert person.banked_at is None, "banked before the dwell"
    assert person.dwell_s(rig.mono[0]) < ANON_WAKE_DWELL_S
    before = _summary_counters(rig)
    assert before["absorbs"] == 0, "the gate said yes under the dwell"
    assert before["bank_withheld"] > 0, (
        f"{ANON_WAKE_DWELL_S - 2.0} s of an attentive face at the absorb bar "
        "withheld nothing, so the counter is not counting the shut gate")
    assert (before["absorbs"], before["bank_withheld"]) == (
        rig.ledger.absorbs, rig.ledger.bank_withheld), (
        "the row's values are not the gate's own")

    # 2. Past the dwell: the same face, the same bar, and now it banks.
    rig.run(10.0, lambda n: [moving_face(emb=A, tick_n=n)])
    assert person.banked_at is not None and person.prototypes
    after = _summary_counters(rig)
    assert after["absorbs"] > 0, (
        "the bank opened and the yes arm did not move -- `absorbs` is on the "
        "row but is not the gate's answer")
    assert after["bank_withheld"] >= before["bank_withheld"], (
        "a cumulative counter went backwards")
    assert (after["absorbs"], after["bank_withheld"]) == (
        rig.ledger.absorbs, rig.ledger.bank_withheld)

    # The two arms PARTITION one population -- the observations that matched a
    # person and cleared `ABSORB_MIN_COS` -- so their sum is bounded by the
    # assignments and neither arm alone is that number. A counter wired to the
    # wrong branch, or double-counted, breaks this without breaking either
    # inequality above.
    assert 0 < after["absorbs"] + after["bank_withheld"] <= rig.ledger.assignments, (
        "the two arms do not partition the assignments that cleared the "
        "absorb bar")


def test_the_bank_gate_saying_no_arrives_with_the_dwell_already_satisfied():
    """The `bank_withheld` arm on its OWN reason, which is the attention half.

    The discriminating case, not the tidy one. A face that is simply new is
    withheld for the dwell, and a test built on that cannot tell the
    conjunction's two arms apart. Here the dwell is DEMONSTRABLY satisfied --
    asserted, past `ANON_WAKE_DWELL_S` -- and the yaw is outside rules 3's
    attention gate, so the only thing holding the bank shut is `attentive`, and
    `absorbs` must be exactly 0 for the life of the run.
    """
    rig = Rig()
    away = 0.5
    assert ATTENTION_YAW_MAX < away < 0.7, (
        "the yaw must be outside the attention gate and inside rules 4's 0.7 "
        "embed gate, or this run is not testing the attention arm")
    rig.run(ANON_WAKE_DWELL_S + 10.0, lambda n: [moving_face(emb=A, yaw=away, tick_n=n)])

    person = next(iter(rig.ledger.persons.values()))
    assert person.dwell_s(rig.mono[0]) > ANON_WAKE_DWELL_S, (
        "the dwell arm is not satisfied, so a withheld count here says nothing "
        "about attention")
    assert person.banked_at is None and not person.prototypes

    counters = _summary_counters(rig)
    assert counters["bank_withheld"] > 0, (
        "a man who dwelt past the floor without ever facing the robot withheld "
        "nothing")
    assert counters["absorbs"] == 0, (
        "the gate banked for an inattentive track, or `absorbs` is not the "
        "gate's yes arm")
    assert (counters["absorbs"], counters["bank_withheld"]) == (
        rig.ledger.absorbs, rig.ledger.bank_withheld)


def test_the_two_counters_are_not_left_behind_at_the_top_level():
    """A key at both paths is a key a reader finds stale at one of them.

    The same assertion task 36 Part I made for `expirations` and
    `wakes_withheld_labelled` when they moved. `tick.stage_counters` walks for a
    dict called `counters` and takes nothing else, so a copy at the top level is
    invisible to the row AND visible in the replay report, which is the worst
    of the two.
    """
    rig = Rig()
    rig.run(ANON_WAKE_DWELL_S + 10.0, lambda n: [moving_face(emb=A, tick_n=n)])
    described = rig.persons.describe()["ledger"]
    assert "absorbs" not in described and "bank_withheld" not in described
    assert {"absorbs", "bank_withheld"} <= set(described["counters"])


# =====================================================================
# 7. TASK 113 B.0.3 -- WHICH ARM OF THE CONJUNCTION SAID NO
# =====================================================================
#
# B.0.1 got `bank_withheld` onto the row and had to write into the row's own
# comment that "which of the two is not recorded here". That is the number Part
# B is about to put in front of Ryan, and the two arms are not one cost:
#
#   the DWELL arm       the face has not been here `ANON_WAKE_DWELL_S` yet. A
#                       person who stays is banked in a moment; this is the
#                       guard's DELAY, and every real visit pays some of it.
#   the ATTENTION arm   the face is past the dwell and rules 3 says the head
#                       has not faced the robot inside `ATTENTION_WINDOW_S`.
#                       Waiting longer fixes nothing; this is the guard's
#                       REFUSAL, the identity cost of a person who is there and
#                       does not look. results 113 A.3 could not measure it at
#                       all -- `attentive` is durable nowhere, so
#                       `bench/113/gx10-1/bank_floors.log`'s bankability table
#                       has a column reading UNMEASURABLE instead of a number.
#
# `bank_withheld` STAYS THE TOTAL, so nothing that already reads it changes
# meaning, and the three sub-counters are DISJOINT: a "no" closed by both arms
# is named (`bank_withheld_both`), never counted twice, because two increments
# would inflate exactly the figure the other two are read against.
#
# THE INVARIANT IS THE TEST. `_arms_partition` below asserts
#
#     bank_withheld_dwell + bank_withheld_attention + bank_withheld_both
#         == bank_withheld
#
# at every scrape in this section. One assertion catches a double count, a
# missing case AND a counter wired to the wrong branch; three separate per-arm
# tests catch none of those, because each would build the state its own arm
# wants and agree with itself (CLAUDE.md: "agreement among tests that each
# build their own favourable state is not coverage").
#
# EACH ARM IS DRIVEN WITH THE OTHER CONDITION'S STATE ASSERTED, so no case can
# pass for the wrong reason: the dwell case asserts the track attentive, the
# attention case asserts the dwell past the floor, and the both case asserts
# both. The yaw that shuts attention is 0.5, B.0.1's discriminator -- outside
# `ATTENTION_YAW_MAX` and inside rules 4's 0.7 embed gate, so the face still
# embeds and still mints and the only thing missing is the attention.


#: The `still_face()` default, named because these tests assert it is INSIDE the
#: attention gate -- an arm that is satisfied by accident is an arm that can
#: stop being satisfied without any test going red.
LOOKING = 0.1
#: B.0.1's discriminating yaw for the attention arm. See the section header.
AWAY = 0.5


def _arms_partition(counters: dict, *, where: str) -> None:
    """The three arms are disjoint and they sum to the total. Asserted, not
    assumed, at every scrape: it is the one arithmetic the four numbers must
    satisfy, and every individual figure still looks plausible when it fails."""
    arms = (counters["bank_withheld_dwell"], counters["bank_withheld_attention"],
            counters["bank_withheld_both"])
    assert sum(arms) == counters["bank_withheld"], (
        f"{where}: dwell+attention+both {arms} sums to {sum(arms)} against a "
        f"total of {counters['bank_withheld']} -- either a 'no' was counted "
        "twice (the `both` case added to an arm as well), a case is missing, or "
        "an arm is wired to the wrong branch")


def _track_attentive(rig: Rig) -> list[bool]:
    """rules 3's flag as the TRACK holds it, which is the input the gate reads
    (`people.py`'s `Observation.attentive`). Read from the writer rather than
    re-derived from the yaw here, because re-deriving it would be a second
    answer to the question the gate asks."""
    return [t.attentive for t in rig.persons.tracker.detected()]


def test_the_bank_gate_reports_both_arms_and_cannot_disagree_with_itself():
    """`bank_gate_arms` through all four corners, with `bank_is_open` beside it.

    The one-decider property, as a test. `bank_is_open` is now
    `bank_gate_arms(...).is_open` and computes nothing of its own, so the two
    can never give different answers about one (dwell, attentive) pair -- which
    is the failure mode the alternative had, re-evaluating the arms at the
    counter's call site beside a gate that evaluates them again.
    """
    p = Person(pid="x", visit_start=0.0)
    for attentive in (True, False):
        for now in (ANON_WAKE_DWELL_S + 1.0, ANON_WAKE_DWELL_S - 0.001):
            arms = bank_gate_arms(p, attentive=attentive, now=now)
            assert arms.dwell_ok is (now >= ANON_WAKE_DWELL_S)
            assert arms.attentive_ok is attentive
            assert arms.is_open is (attentive and now >= ANON_WAKE_DWELL_S)
            # the bool the rest of the tree reads, and the record's own
            # truthiness, are the same answer -- a record whose truthiness is
            # not its verdict is a trap that reads correctly
            assert bank_is_open(p, attentive=attentive, now=now) is arms.is_open
            assert bool(arms) is arms.is_open
    # exactly one corner opens the gate
    assert sum(1 for a in (True, False) for n in (ANON_WAKE_DWELL_S + 1.0,
                                                  ANON_WAKE_DWELL_S - 0.001)
               if bank_gate_arms(p, attentive=a, now=n).is_open) == 1


def test_withheld_on_the_dwell_arm_alone_with_the_attention_satisfied():
    """ARM 1: the delay. Attentive throughout, under the dwell.

    The other condition is ASSERTED, twice over: the yaw is inside
    `ATTENTION_YAW_MAX`, and the track's own flag -- the thing the gate reads --
    is True. So the only arm shut is the dwell, and a count landing anywhere but
    `bank_withheld_dwell` is a counter on the wrong branch.
    """
    rig = Rig()
    assert LOOKING <= ATTENTION_YAW_MAX, (
        "the yaw must be inside the attention gate or this run is not testing "
        "the dwell arm alone")
    rig.run(ANON_WAKE_DWELL_S - 2.0, lambda n: [moving_face(emb=A, yaw=LOOKING, tick_n=n)])

    person = next(iter(rig.ledger.persons.values()))
    assert _track_attentive(rig) == [True], (
        "the attention arm is not satisfied, so a withheld count here says "
        "nothing about the dwell")
    assert person.dwell_s(rig.mono[0]) < ANON_WAKE_DWELL_S, (
        "the dwell arm is satisfied, so nothing here is withheld for it")
    assert person.banked_at is None and not person.prototypes

    c = _summary_counters(rig)
    _arms_partition(c, where="the dwell arm alone")
    assert c["bank_withheld_dwell"] > 0, (
        "an attentive face at the absorb bar, held under the dwell for "
        f"{ANON_WAKE_DWELL_S - 2.0} s, withheld nothing on the dwell arm")
    assert c["bank_withheld_attention"] == 0, (
        "the attention arm counted a withholding while the track was attentive")
    assert c["bank_withheld_both"] == 0, (
        "`both` counted a withholding while one arm was demonstrably open")
    assert c["bank_withheld_dwell"] == c["bank_withheld"], (
        "one arm shut, so every 'no' in this run belongs to it")
    assert c["absorbs"] == 0
    assert (c["bank_withheld_dwell"], c["bank_withheld_attention"],
            c["bank_withheld_both"]) == (
        rig.ledger.bank_withheld_dwell, rig.ledger.bank_withheld_attention,
        rig.ledger.bank_withheld_both), "the row's values are not the gate's own"


def test_withheld_on_the_attention_arm_alone_past_the_dwell():
    """ARM 2: the refusal, read as a DELTA between two scrapes of one process.

    Two scrapes, not one, and for the reason the counters' own comment gives: a
    face that walks in is under the dwell AND not yet attentive, so a single
    cumulative read past the dwell contains the arrival's `both` counts as well
    (measured: 16 of them, the 2.0 s between an 18 s scrape and the floor). The
    base scrape is taken once the dwell is ALREADY satisfied, so every "no" in
    the delta can only be the attention arm.
    """
    rig = Rig()
    assert ATTENTION_YAW_MAX < AWAY < 0.7, (
        "the yaw must be outside the attention gate and inside rules 4's 0.7 "
        "embed gate, or this run is not testing the attention arm")
    rig.run(ANON_WAKE_DWELL_S + 2.0, lambda n: [moving_face(emb=A, yaw=AWAY, tick_n=n)])
    person = next(iter(rig.ledger.persons.values()))
    assert person.dwell_s(rig.mono[0]) > ANON_WAKE_DWELL_S, (
        "the dwell arm is not satisfied at the base scrape, so the delta below "
        "cannot be attributed to attention")
    assert _track_attentive(rig) == [False], (
        "the track is attentive, so nothing after this is withheld for rules 3")
    base = _summary_counters(rig)
    _arms_partition(base, where="the attention arm, base scrape")

    rig.run(10.0, lambda n: [moving_face(emb=A, yaw=AWAY, tick_n=n)])
    assert person.dwell_s(rig.mono[0]) > ANON_WAKE_DWELL_S
    assert _track_attentive(rig) == [False]
    after = _summary_counters(rig)
    _arms_partition(after, where="the attention arm, second scrape")

    delta = {k: after[k] - base[k] for k in after}
    assert delta["bank_withheld_attention"] > 0, (
        "ten seconds of a face past the dwell that never faced the robot "
        "withheld nothing on the attention arm")
    assert delta["bank_withheld_dwell"] == 0, (
        "the dwell arm counted a withholding past the dwell floor")
    assert delta["bank_withheld_both"] == 0, (
        "`both` counted a withholding with the dwell demonstrably satisfied")
    assert delta["bank_withheld_attention"] == delta["bank_withheld"], (
        "one arm shut across this window, so it owns every 'no' in it")
    assert after["absorbs"] == 0, (
        "the gate banked for a track that never faced the robot")
    assert after["bank_withheld_dwell"] == 0, (
        "attention was never satisfied in this process, so no 'no' in it can "
        "belong to the dwell arm alone")


def test_withheld_with_both_arms_shut_is_one_no_counted_once():
    """ARM 3: both, NAMED and not double-counted.

    A fresh face at a yaw that never faces the robot is under the dwell AND not
    attentive -- both arms shut, asserted -- which is the ordinary shape of an
    arrival's first seconds and the reason the case is named rather than folded
    into one of the arms.

    The assertion that matters is the LAST one: `bank_withheld_both` equals the
    total. An implementation that incremented the dwell arm and the attention
    arm for this one shut conjunction would leave every other assertion in this
    file standing and double the number Part B hands Ryan.
    """
    rig = Rig()
    rig.run(ANON_WAKE_DWELL_S - 2.0, lambda n: [moving_face(emb=A, yaw=AWAY, tick_n=n)])

    person = next(iter(rig.ledger.persons.values()))
    assert person.dwell_s(rig.mono[0]) < ANON_WAKE_DWELL_S, "the dwell arm is open"
    assert _track_attentive(rig) == [False], "the attention arm is open"
    assert person.banked_at is None and not person.prototypes

    c = _summary_counters(rig)
    _arms_partition(c, where="both arms shut")
    assert c["bank_withheld_both"] > 0, (
        "both arms were shut for the whole run and `both` never moved")
    assert (c["bank_withheld_dwell"], c["bank_withheld_attention"]) == (0, 0), (
        "a 'no' closed by both arms was ALSO counted against a single arm, "
        "which is the double count that inflates the total")
    assert c["bank_withheld_both"] == c["bank_withheld"], (
        "one shut conjunction is one 'no': the named `both` count must be the "
        f"whole total here, got {c['bank_withheld_both']} of "
        f"{c['bank_withheld']}")
    assert c["absorbs"] == 0


def test_the_three_arms_partition_one_process_with_all_three_nonzero():
    """The invariant where it can actually fail: all three arms non-zero.

    Every test above satisfies the sum identity with two of the three terms at
    zero, and two zeros make a partition easy to get right by accident. This
    drives ONE visit through all three states and an open gate, in order --

        0-10 s   a face at `AWAY`, fresh          both arms shut
        10-18 s  the same face turns to `LOOKING` the dwell arm alone
        18-22 s  still looking, past the dwell    the gate OPENS (`absorbs`)
        22-34 s  turns away again, past the dwell the attention arm alone

    -- so the identity is asserted over a process in which each term is a
    different, non-zero number, and the sum is checked against `assignments`,
    the population the four counters partition (every observation that matched a
    person; the withheld and absorbed ones are those that also cleared
    `ABSORB_MIN_COS`).

    TASK 227 ACT TWO LENGTHENED THE LAST PHASE, and the reason is a real
    change to this gate's second arm rather than a fixture detail. The
    attention flag is now held through an away period shorter than
    `ATTENTION_AWAY_MIN_S` (a drop and a return inside it is one episode, not
    two), so `bank_is_open`'s attention arm stays OPEN for up to that long
    after he looks away. Six seconds of `AWAY` no longer shuts it and the
    attention arm could never fire alone; twelve does. The widening is the
    safe direction for this gate -- its other arm is a 20 s dwell -- and it is
    stated here because this is the consumer that feels it.
    """
    rig = Rig()
    rig.run(10.0, lambda n: [moving_face(emb=A, yaw=AWAY, tick_n=n)])
    rig.run(8.0, lambda n: [moving_face(emb=A, yaw=LOOKING, tick_n=n)])
    person = next(iter(rig.ledger.persons.values()))
    assert person.dwell_s(rig.mono[0]) < ANON_WAKE_DWELL_S, (
        "the middle phase must still be under the dwell or the dwell arm never "
        "fires alone")
    rig.run(4.0, lambda n: [moving_face(emb=A, yaw=LOOKING, tick_n=n)])
    assert person.banked_at is not None, "the gate never opened in this run"
    #: Past `ATTENTION_AWAY_MIN_S` plus the median window, or the flag is
    #: still attentive and the third arm never fires -- derived from the
    #: constants rather than written as a number, so a change to either moves
    #: this fixture with it.
    rig.run(ATTENTION_AWAY_MIN_S + ATTENTION_WINDOW_S + 0.5,
            lambda n: [moving_face(emb=A, yaw=AWAY, tick_n=n)])
    assert _track_attentive(rig) == [False], (
        "the away phase must actually end the episode, or the attention arm "
        "never fires alone and the third term is zero")
    assert person.dwell_s(rig.mono[0]) > ANON_WAKE_DWELL_S

    # ONE person, so nothing here is a sum over two visits
    assert len(rig.ledger.persons) == 1

    c = _summary_counters(rig)
    _arms_partition(c, where="all three arms in one process")
    arms = (c["bank_withheld_dwell"], c["bank_withheld_attention"],
            c["bank_withheld_both"])
    assert all(a > 0 for a in arms), (
        f"an arm never fired, so the identity above holds trivially: {arms}")
    assert c["absorbs"] > 0, "the gate never said yes, so `absorbs` is untested here"
    assert (arms, c["bank_withheld"], c["absorbs"]) == (
        (rig.ledger.bank_withheld_dwell, rig.ledger.bank_withheld_attention,
         rig.ledger.bank_withheld_both),
        rig.ledger.bank_withheld, rig.ledger.absorbs), (
        "the row's values are not the gate's own")
    assert 0 < c["absorbs"] + c["bank_withheld"] <= rig.ledger.assignments, (
        "the yes arm and the three no arms do not partition the assignments "
        "that cleared the absorb bar")


def test_the_three_arms_are_under_counters_where_the_tick_row_looks():
    """The B.0.1 fault, checked for the three names it did not have yet: a
    counter outside `counters` reaches the replay report and no ledger row ever
    written (`json LIKE '%absorbs%'` 0 all-time, results 113 A.3)."""
    rig = Rig()
    rig.run(ANON_WAKE_DWELL_S + 10.0, lambda n: [moving_face(emb=A, yaw=AWAY, tick_n=n)])
    described = rig.persons.describe()["ledger"]
    names = {"bank_withheld_dwell", "bank_withheld_attention",
             "bank_withheld_both"}
    assert names <= set(described["counters"])
    assert not (names & set(described)), (
        "a key at both paths is a key a reader finds stale at one of them")
    assert names <= set(_summary_counters(rig)), (
        "the names are in `counters` and still not on the row the reader has")
