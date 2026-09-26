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
    bank_is_open,
)
from perception.room import RoomStage
from perception.tick import LogLedger
from perception.track import ATTENTION_YAW_MAX, TrackManager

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


def face(x: float = 860.0, *, emb=None, yaw: float = 0.1) -> Face:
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
        end = self.mono[0] + seconds
        while self.mono[0] < end:
            self.tick(faces, dt=dt)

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
    rig.tick([face(WALL_X, emb=A)])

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
    """The floor is `MINT_FRAMES` within `MINT_WINDOW_S`, not "more than one"."""
    rig = Rig()
    for _ in range(MINT_FRAMES - 1):
        rig.tick([face(WALL_X, emb=A)])
    assert rig.entities == {} and rig.ledger.persons == {}
    assert rig.ledger.provisional, "the evidence is gathering, in a cluster"

    rig.tick([face(WALL_X, emb=A)])              # the eighth
    assert list(rig.ledger.persons), "the eighth hit inside the window mints"
    assert list(rig.entities) == [f"anon:{next(iter(rig.ledger.persons))}"]


# =====================================================================
# 2. THE ELEVEN-PHANTOM DAY
# =====================================================================


def test_eleven_phantoms_two_minutes_apart_produce_no_rows_and_no_banks():
    """The 07:17Z-07:37Z hour, synthesised: one detection every two minutes at
    one bearing, eleven times.

    Two minutes is far past `PROV_TTL_S` (10 s), so every detection is a fresh
    provisional cluster of ONE hit that is dropped before the next arrives.
    Nothing ever reaches `MINT_FRAMES` within `MINT_WINDOW_S`, so nothing is
    minted, nothing enters the room, and nothing is banked -- and `n_present`,
    which `brain/turn/gates.py:481` reads to decide whether the robot is
    alone, never leaves zero.
    """
    rig = Rig()
    assert 120.0 > PROV_TTL_S
    for _ in range(11):
        rig.tick([face(WALL_X, emb=A)])          # one detection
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
    """
    rig = Rig()
    rig.run(1.5, [face(WALL_X, emb=A)])          # one glance, twelve frames
    pid = next(iter(rig.ledger.persons))
    person = rig.ledger.persons[pid]
    assert person.prototypes == [], "a head glance earned a bank"
    assert person.banked_at is None
    assert person.evidence, "and it must still be matchable during its visit"

    rig.run(PROV_TTL_S + 2.0, [])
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
    rig.run(ANON_WAKE_DWELL_S + 5.0, [face(emb=A, yaw=away)])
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
    rig.run(ANON_WAKE_DWELL_S + 10.0, [face(emb=A)])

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
    rig.run(MINT_WINDOW_S + 1.0, [face(emb=A)])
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
    result = mgr.assign([face(100.0, emb=A), face(900.0, emb=A)], 1000.0)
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
    rig.run(ANON_WAKE_DWELL_S - 2.0, [face(emb=A)])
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
    rig.run(10.0, [face(emb=A)])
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
    rig.run(ANON_WAKE_DWELL_S + 10.0, [face(emb=A, yaw=away)])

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
    rig.run(ANON_WAKE_DWELL_S + 10.0, [face(emb=A)])
    described = rig.persons.describe()["ledger"]
    assert "absorbs" not in described and "bank_withheld" not in described
    assert {"absorbs", "bank_withheld"} <= set(described["counters"])
