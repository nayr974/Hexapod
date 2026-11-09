"""Task 36 Part H: a track that was known and lost its match does not become
a stranger.

THE CROPS ANSWERED THE DRIFT, AND IT IS A MAN'S HAND (results 36, "Before
anything else"). Task 35 Part D's mint crops went live at 20:52:18Z; three of
the first four are Ryan with his hand over the side of his face, headphones on,
in profile. A hand-occluded face embeds nowhere near his bank --
`anon:968b92`'s five prototypes score **0.267 to 0.330** best-single against his
canonical twelve, against `persons.ANON_THETA` 0.48 -- so the ledger does
exactly what it is told: it mints a new pid, four times in an hour. Then, eight
minutes after task 35 Part G landed::

    21:21:43.200Z  wake  kind "unknown:968b92:dwell"  pid 968b92  dwell_s 20.006

for a pid whose row says `status: identifying, label: None`, so G.2's labelled
check correctly did not apply. With the wake transport live, the robot greets
Ryan by name and then asks him who he is when he rests his chin on his hand for
twenty seconds.

AND NO THRESHOLD FIXES IT (results 36 Part F, measured). His own bank's internal
spread reaches down to **0.4215**, below the 0.48 mint bar, so two genuine views
of the same man already score under it; and at 0.40 fifteen of 68 phantom
prototypes would match him. Every bar is wrong in one direction or the other.
The rule that fixes it is not a number: a face on a track we were looking at a
tick ago is not a new arrival.

WHAT IS PINNED HERE, AND EVERY ASSERTION WAS RUN AGAINST CODE THAT MUST FAIL IT
-- BOTH WAYS, a mutant that disables the rule and a mutant that applies it too
widely (CLAUDE.md: "a check is seen to fail before it is trusted"; the seen-to-
fail output is in results 36 Part H):

  H.1  a track that was `known` and lost its match is `uncertain` -- not
       `identifying`, not `unknown_stable` -- and the word is in the row;
  H.1  the linger measures ABSENCE: on a continuously detected track it holds
       for as long as the track lives, and `IDENTITY_LINGER_S` 600 runs only
       from the moment the track is lost;
  H.2  the anonymous ledger mints nothing and banks nothing under a track in
       its linger, and the track keeps its pid;
  H.3  `due_wakes` withholds for a pid whose track is in its linger, beside
       task 35 G.2's labelled check;
  H.4  the three cases: the crops' own minute, the control, and twenty minutes
       of chin on fist followed by a stranger eleven minutes later;
  H.5  the re-greet rule measures absence too -- `identity_last_seen` is
       stamped while a track is being detected and carries an identity, lost
       match or not, so recovery after an occlusion of any length is silent
       and a real departure still greets.

Offline: no ONNX, no GPU, no camera, no store socket.
"""

from __future__ import annotations

import numpy as np
import pytest
from perception.align import Pose
from perception.detect_faces import Detection
from perception.faces_stage import Face, FrameFaces
from perception.gallery import MATCH_THRESHOLD, Gallery, Match
from perception.people import PersonsStage, may_mint_for
from perception.persons import (
    ANON_WAKE_DWELL_S,
    AnonLedger,
    Observation,
    Person,
    Prototype,
)
from perception.track import (
    GRAVEYARD_PURGE_S,
    IDENTITY_LINGER_S,
    STATUS_IDENTIFYING,
    STATUS_KNOWN,
    STATUS_UNCERTAIN,
    STATUS_UNKNOWN_STABLE,
    Track,
    cosine,
)

TICK = 0.125  # 8 Hz, the pull rate the unit runs at
DIM = 512


from tests.rules.wake_kinds import (  # noqa: E402
    one_arrival_per_pid,
    silent,
    speaking,
)


def axis(i: int) -> np.ndarray:
    v = np.zeros(DIM, dtype=np.float32)
    v[i] = 1.0
    return v


def mix(a: np.ndarray, b: np.ndarray, cos: float) -> np.ndarray:
    """A unit vector at exactly `cos` from `a`, in the plane of `a` and `b`."""
    v = cos * a + float(np.sqrt(1.0 - cos * cos)) * b
    return (v / np.linalg.norm(v)).astype(np.float32)


RYAN = axis(0)
#: THE MEASURED NUMBER, NOT AN INVENTED ONE: 0.30 is the middle of
#: `anon:968b92`'s 0.267-0.330 against Ryan's canonical twelve (results 36,
#: "the crops answered the drift"). It is below `gallery.MATCH_THRESHOLD` 0.4
#: so the gallery stops naming him, and below `persons.ANON_THETA` 0.48 so the
#: ledger stops matching him -- which is the whole defect, in one vector.
HAND = mix(RYAN, axis(1), 0.30)
STRANGER = axis(2)


#: TASK 112 C.13: THE REAL `Match`, NOT A STAND-IN OF THE SAME NAME.
#:
#: Seven test files carried their own hand-written `_Match` with the five fields
#: the tracker happened to read. `Match` gained `gap` and two of the seven raised
#: `AttributeError` while five sat latent, breaking only once their path reached
#: the new attribute. That is the hand-written-fixture fault multiplied by seven
#: -- and the tempting repair, `getattr(det.match, "gap", None)` in the tracker,
#: would have let every future divergence pass in silence. Built from the real
#: class, a field added to `Match` is a field this fixture has.
#: TASK 113 B.3: AN OBSERVATION AS `PeopleModel.tick` BUILDS ONE.
#:
#: `may_mint` is derived from a track STATUS through the product's own
#: `may_mint_for`, never written as a literal here. A fixture that said
#: `may_mint=True` would be asserting a fact about a track it does not have, and
#: would go on asserting it after the product's rule changed -- the eight
#: hand-written `Match` stubs of task 112 C.13, in a predicate instead of a type.
#:
#: The default status is `unknown_stable`: these tests drive the ledger's mint
#: ARITHMETIC (eight hits in five seconds, the clustering, the hysteresis bar),
#: and their subject is a face that has already been seen to move. A phantom case
#: passes `status=STATUS_IDENTIFYING` and says so.
def obs(key: str, embedding, *, status: str = STATUS_UNKNOWN_STABLE, **kw):
    return Observation(key, embedding, may_mint=may_mint_for(status), **kw)


def _match(label: str, score: float, *, gap: float | None = None) -> Match:
    return Match(label=label, key=label, score=score, best=score, n_compared=1,
                 gap=gap)


def _gallery_answer(emb: np.ndarray) -> Match | None:
    """The gallery's rule, applied rather than assumed.

    Nothing in these tests hand-sets a label or a status: a face is named if
    and only if it clears `gallery.MATCH_THRESHOLD` against Ryan's enrolled
    vector, exactly as `faces_stage.identify_stage` would have it, and the
    tracker's own state machine decides what that makes the track.
    """
    cos = float(cosine(emb, RYAN))
    return _match("Ryan", cos) if cos >= MATCH_THRESHOLD else None


#: TASK 113 B.3: A PERSON MOVES. The guard refuses a pid to a bbox that never
#: moved, so a fixture that means a person calls this and one that means a
#: photograph calls `face` directly and says so.
MOVE_PX_PER_TICK = 3.0


def moving_face(*args, tick_n: int = 0, **kw):
    return face(*args, **{**kw, "x": kw.get("x", 100.0) + MOVE_PX_PER_TICK * tick_n})


def face(x: float = 100.0, *, emb) -> Face:
    """One detected, identifiable face at a fixed bbox -- a man sitting still.

    The bbox never moves, so `motion_validated` never sets and rules 2's motion
    guard is live throughout. That is deliberate: it is the state the guard
    would demote to `identifying`, and H.1 has to win over it.
    """
    det = Detection(
        bbox=(x, 100.0, x + 200.0, 300.0), score=0.9,
        landmarks=np.zeros((5, 2), dtype=np.float32),
        pose=Pose(yaw_ratio=0.1, eye_roll_deg=0.0),
        admitted=True, identifiable=True,
    )
    return Face(detection=det, embedding=emb, match=_gallery_answer(emb))


class _StubFaces:
    """A `FaceStage` seen through the four attributes the stages read."""

    def __init__(self, gallery: Gallery | None = None) -> None:
        self.last = FrameFaces(fresh=False, camera="ok", age_s=float("inf"))
        self.frame = None
        self.gallery = gallery if gallery is not None else Gallery()

    def see(self, faces) -> None:
        self.last = FrameFaces(fresh=True, camera="ok", age_s=0.0,
                               faces=list(faces), frame_wh=(1920, 1080))


def _rig():
    faces = _StubFaces(Gallery(people={"id:Ryan": [RYAN]}, labels={"id:Ryan": "Ryan"}))
    clock = [1000.0]
    return PersonsStage(faces, clock=lambda: clock[0]), faces, clock


def _run(stage, faces, clock, frames, seconds: float, tick: float = TICK,
         *, from_tick: int = 0) -> set:
    """Drive the two stages for `seconds`. Returns every pid the live tracks
    carried over the run, so "one pid throughout" is a set with one element in
    it and not a reading taken at the end."""
    pids: set = set()
    end = clock[0] + seconds
    _n = from_tick
    while clock[0] < end:
        faces.see(frames(_n) if callable(frames) else frames)
        stage.assign_stage(None)
        stage.update_stage(None)
        pids |= {t.pid for t in stage.tracker.live() if t.pid}
        clock[0] += tick
        _n += 1
    return pids


def _dwell_kinds(stage) -> list[str]:
    return [w["kind"] for w in stage.pending_wakes
            if str(w.get("kind", "")).endswith(":dwell")]


def _statuses(stage) -> list[str]:
    return [t.status for t in stage.tracker.live()]


def _roster_row(stage) -> dict:
    """The row a reader sees. `room.RoomStage._person_row` publishes
    `entity.status` into `state.room_now.roster[]` verbatim, and
    `PeopleModel.snapshot()['people']` is the same entity saying the same
    thing -- so this is the writer, read."""
    people = stage.people.snapshot(stage.now)["people"]
    assert len(people) == 1, people
    return people[0]


# =====================================================================
# H.1 -- the state, and the row it is visible in
# =====================================================================


def test_a_track_that_was_known_and_lost_its_match_is_uncertain_in_the_row():
    """The state machine, through the real stage: named, then occluded.

    Not `unknown_stable` and not `identifying` -- both of which say "we have no
    idea who this is", which is what the ledger and the dwell wake then act on.
    """
    stage, faces, clock = _rig()
    _run(stage, faces, clock, [face(emb=RYAN)], 10.0)
    assert _statuses(stage) == [STATUS_KNOWN]
    assert _roster_row(stage)["identity"] == "Ryan"

    # the hand goes up: the gallery stops naming him (0.30 < MATCH_THRESHOLD)
    _run(stage, faces, clock, [face(emb=HAND)], 20.0)

    track = stage.tracker.live()[0]
    assert track.status == STATUS_UNCERTAIN, (
        f"a man with his chin on his fist is not a stranger: {track.status}")
    assert track.status not in (STATUS_IDENTIFYING, STATUS_UNKNOWN_STABLE)
    assert track.label is None, (
        "uncertain is not a claim that Ryan is in the room -- `entity_key` and "
        "the roster read `label`, and the votes do not support it")
    assert track.was_known_as == "Ryan"
    assert track.motion_validated is False, (
        "the guard on the guard: this track is exactly the one rules 2's motion "
        "guard would force to `identifying`, so uncertain had to win over it")

    row = _roster_row(stage)
    assert row["status"] == STATUS_UNCERTAIN
    assert row["was_known_as"] == "Ryan"
    assert row["identity"] is None
    assert track.as_dict(stage.now)["status"] == STATUS_UNCERTAIN


def test_the_linger_holds_while_the_track_lives_and_runs_only_from_its_loss():
    """H.1's clause, at the level it is decidable at.

    THE LINGER MEASURES ABSENCE, NOT UNRECOGNISABILITY. A track being detected
    right now is not absent from anything, so no clock runs on it at all; the
    600 s starts when rules 4's Phase 4 gives up on the track.
    """
    t = Track(track_id="a", bbox=(0, 0, 10, 10), first_seen=0.0, last_seen=0.0)
    assert t.in_identity_linger(0.0) is False, "never known, nothing to linger"

    t.was_known_as = "Ryan"
    assert t.in_identity_linger(0.0) is False, (
        "was known and IS known is not a linger: `identity_lost_at` is the "
        "stamp, and a person being recognised right now takes the ordinary "
        "path through the ledger -- match, absorb, bank")

    t.identity_lost_at = 0.0
    assert t.in_identity_linger(1_000_000.0) is True, (
        "alive: it holds for as long as the track lives, at any age")

    t.dead_at = 1000.0
    assert t.in_identity_linger(1000.0 + IDENTITY_LINGER_S - 1.0) is True
    assert t.in_identity_linger(1000.0 + IDENTITY_LINGER_S + 1.0) is False

    # AND WHAT THE 600 s CAN ACTUALLY REACH, PINNED SO NOBODY READS MORE INTO
    # IT: the graveyard purges a dead track at 300 s, so no rule can ask this
    # question of a track that died longer ago than that. The dead branch
    # governs 0..300 s; past it the object is gone and a fresh face is a
    # stranger by rules 4, not by this clock.
    assert GRAVEYARD_PURGE_S < IDENTITY_LINGER_S


# =====================================================================
# H.4.1 -- the crops' own case
# =====================================================================


def test_the_crops_case_a_minute_behind_a_hand_is_one_pid_no_wake_no_bank():
    """Case 1: a known track whose embeddings fall to 0.3 for a minute and
    recover. One pid throughout, no wake, no new bank.

    Sixty seconds is four times the twenty the dwell wake fires at, so the
    wake is due on every tick of the occlusion and is refused on every tick of
    it -- which is the defect, driven.
    """
    stage, faces, clock = _rig()
    #: HE MOVES WHILE HE IS BEING RECOGNISED, and is still behind the hand after
    #: (task 113 B.3): the mint has to happen for the linger to have a pid to
    #: linger on, and a motionless first ten seconds no longer mints.
    pids = _run(stage, faces, clock, [face(emb=RYAN)], 10.0)
    assert len(pids) == 1, pids
    pid = pids.pop()
    minted_before = stage.ledger.minted
    bank_before = len(stage.ledger.persons[pid].prototypes)

    occluded = _run(stage, faces, clock, [face(emb=HAND)], 60.0)

    assert occluded == {pid}, (
        f"the re-mint this part exists to stop: {occluded} against {pid}")
    assert stage.ledger.minted == minted_before, (
        "the ledger minted a second pid for a man who never left his chair")
    assert len(stage.tracker.live()) == 1
    assert stage.ledger.identity_pid_kept > 0, (
        "the guard on the guard: if the keep-the-pid branch never ran, this "
        "test would be passing on the ordinary match path")

    # banks nothing: not one prototype of the hand, and the bank did not grow
    # while the hand was up.
    person = stage.ledger.persons[pid]
    assert len(person.prototypes) == bank_before
    assert all(cosine(HAND, p.vector) < 0.9 for p in person.prototypes)
    assert all(cosine(HAND, p.vector) < 0.9 for p in person.evidence)

    # no wake. The dwell is past the floor, so this is a refusal and not an
    # absence of opportunity.
    assert person.dwell_s(stage.now) >= ANON_WAKE_DWELL_S
    assert _dwell_kinds(stage) == [], _dwell_kinds(stage)
    assert stage.ledger.wakes_withheld_lingering > 0
    assert person.wake_fired is False, (
        "withheld, not consumed: if the linger ends and he is still a stranger, "
        "the dwell rule applies again from the same visit")

    # and he recovers onto the SAME pid, named again.
    absorbs_before = stage.ledger.absorbs
    back = _run(stage, faces, clock, [face(emb=RYAN)], 10.0)
    assert back == {pid}
    assert _statuses(stage) == [STATUS_KNOWN]
    assert _roster_row(stage)["identity"] == "Ryan"
    assert _dwell_kinds(stage) == []

    # AND THE BANK STILL LEARNS WHEN HE IS RECOGNISED AGAIN -- the "applies too
    # widely" direction, as a standing check rather than only as a mutant. He
    # is past `ANON_WAKE_DWELL_S` of dwell, attentive, and matching himself at
    # cos ~1.0, so task 35 B.2's gate is open and rules 5's absorb bar is
    # cleared. A keep-the-pid clause placed before the match search instead of
    # after it would short-circuit every observation of a named person and end
    # all banking; this is the assertion that fails on it.
    assert stage.ledger.absorbs > absorbs_before, (
        "the linger must not swallow the ordinary path: a recognised person "
        "still learns")
    assert any(cosine(RYAN, p.vector) > 0.99
               for p in stage.ledger.persons[pid].prototypes)


# =====================================================================
# H.4.2 -- the control
# =====================================================================


def test_the_control_a_genuinely_new_track_still_mints_and_wakes_once():
    """Case 2, and it is the half that makes case 1 mean anything.

    A gate that refused everything would pass every assertion above -- which is
    exactly how results 34's replay rules R2 and R4 printed "all >= 3.0 s" over
    an empty list and were reported as a pass twice.
    """
    stage, faces, clock = _rig()
    #: THE STRANGER MOVES (task 113 B.3). This test is the file's control -- "a
    #: gate that refused everything would pass every assertion above" -- so it
    #: has to produce a real mint, and after Ryan's ruling a motionless face
    #: cannot. The rest of this file is deliberately a man sitting still, which
    #: is why only this fixture changed.
    pids = _run(stage, faces, clock,
                lambda n: [moving_face(emb=STRANGER, tick_n=n)],
                ANON_WAKE_DWELL_S + 4.0)

    assert len(pids) == 1, pids
    pid = pids.pop()
    assert stage.ledger.minted == 1
    assert _statuses(stage) != [STATUS_UNCERTAIN], (
        "a face that was never known can never be uncertain about anything")
    assert stage.tracker.live()[0].was_known_as is None
    assert _dwell_kinds(stage) == [f"unknown:{pid}:dwell"]
    assert stage.ledger.persons[pid].wake_fired is True
    assert stage.ledger.wakes_withheld_lingering == 0
    assert stage.ledger.identity_pid_kept == 0
    assert stage.ledger.linger_unassigned == 0

    # and not twice while they stand there
    stage.pending_wakes.clear()
    _run(stage, faces, clock, [face(emb=STRANGER)], 10.0)
    assert _dwell_kinds(stage) == []


# =====================================================================
# H.4.3 -- the long occlusion, and the stranger after it
# =====================================================================


def test_twenty_minutes_of_chin_on_fist_then_a_stranger_eleven_minutes_later():
    """Case 3, in two halves that pull in opposite directions.

    FIRST HALF -- twenty minutes on ONE continuously detected track: one pid,
    no wake, no bank. Sixty times `ANON_WAKE_DWELL_S`, and the linger holds for
    all of it, because a man at his desk is not absent.

    SECOND HALF -- the track is then LOST, and a fresh face eleven minutes
    later is a stranger: a new pid, and the dwell wake it is owed. That is the
    inheritance behaving as designed (rules 4: "a DIFFERENT person standing
    where a known track died must NOT inherit its identity history"), and it is
    why the linger lives on the track and dies with it.

    The empty room is ticked at 1 s rather than 8 Hz. Every rule crossed here
    is written in seconds -- `TRACK_TTL_S` 4, `GRAVEYARD_PURGE_S` 300,
    `IDENTITY_LINGER_S` 600 -- which is the property task 31 carried them as
    seconds for; ticking 5280 times to cross eleven minutes measures nothing
    this test does not measure at 660.
    """
    stage, faces, clock = _rig()
    pids = _run(stage, faces, clock, [face(emb=RYAN)], 10.0)
    pid = pids.pop()

    occluded = _run(stage, faces, clock, [face(emb=HAND)], 20 * 60.0)
    assert occluded == {pid}
    assert stage.ledger.minted == 1, "one mint, for the visit, twenty minutes ago"
    assert stage.tracker.live()[0].status == STATUS_UNCERTAIN
    assert _dwell_kinds(stage) == []
    assert all(cosine(HAND, p.vector) < 0.9
               for p in stage.ledger.persons[pid].prototypes)
    withheld = stage.ledger.wakes_withheld_lingering
    assert withheld > 0

    # he leaves. The track ages out (TRACK_TTL_S), then the graveyard purges it.
    _run(stage, faces, clock, [], 11 * 60.0, tick=1.0)
    assert stage.tracker.live() == []
    assert stage.tracker.graveyard == {}, (
        "the carrier of the linger is gone -- GRAVEYARD_PURGE_S 300 gets there "
        "before IDENTITY_LINGER_S 600 ever could")

    # a fresh face, the same occluded one, eleven minutes later: a stranger.
    stage.pending_wakes.clear()
    #: THE STRANGER MOVES (task 113 B.3). Everything else in this file is a man
    #: sitting still on purpose -- the state H.1 has to win over -- but this line
    #: is a NEW PERSON arriving, and after Ryan's ruling a new person who never
    #: moves is never minted: the rule working, not the fixture failing. The
    #: occluding hand above stays still.
    fresh = _run(stage, faces, clock,
                 lambda n: [moving_face(emb=HAND, tick_n=n)],
                 ANON_WAKE_DWELL_S + 4.0)
    assert len(fresh) == 1
    new_pid = fresh.pop()
    assert new_pid != pid, "the linger must not be a permanent amnesty"
    assert stage.ledger.minted == 2
    assert _dwell_kinds(stage) == [f"unknown:{new_pid}:dwell"], (
        "eleven minutes later the robot genuinely does not know him, and asking "
        "is the right answer")
    assert stage.ledger.wakes_withheld_lingering == withheld, (
        "the refusal did not follow him across the gap")


# =====================================================================
# H.3 -- the ledger's gate, directly, beside G.2's
# =====================================================================


def _one_person_at_dwell() -> tuple[AnonLedger, float]:
    """A ledger holding one live, banked pid that has just passed 20 s dwell.
    The same fixture task 35 Part G.2's tests use, so the two gates are
    compared on one shape."""
    ledger = AnonLedger(now=0.0)
    now = 100.0
    ledger.persons["450ed9"] = Person(
        pid="450ed9",
        prototypes=[Prototype(bucket=(0, 0, 0), vector=RYAN, ts=now, quality=None)],
        first_seen=now - 30.0, last_seen=now,
        visit_start=now - (ANON_WAKE_DWELL_S + 0.1),
        observations=200, wake_fired=False,
    )
    ledger._live_tokens = {"450ed9"}
    return ledger, now


def test_due_wakes_withholds_for_a_lingering_pid_and_does_not_consume_it():
    ledger, now = _one_person_at_dwell()
    assert [w.kind for w in ledger.due_wakes(now)] == ["unknown:450ed9:dwell"], (
        "the control: an unbound pid at this dwell must still wake")

    ledger, now = _one_person_at_dwell()
    assert ledger.due_wakes(now, lingering_pids={"450ed9"}) == [], (
        "21:21:43.200Z's row: the pid is not labelled -- G.2 does not apply -- "
        "but its track was Ryan a second ago")
    assert ledger.wakes_withheld_lingering == 1
    assert ledger.wakes_withheld_labelled == 0, "the two rules are counted apart"
    assert ledger.persons["450ed9"].wake_fired is False
    assert ledger.persons["450ed9"].wake_fired_at is None

    # a DIFFERENT pid lingering does not suppress this one
    ledger, now = _one_person_at_dwell()
    assert [w.kind for w in ledger.due_wakes(now, lingering_pids={"968b92"})] == [
        "unknown:450ed9:dwell"]


def test_a_lingering_track_with_no_pid_is_not_minted_a_new_one():
    """H.2's other half. There is no pid to keep, and clustering the face would
    mint the very pid the rule refuses -- so the ledger says nothing about it.
    Presence is unaffected: `PeopleModel.admitted` counts DETECTIONS (task 35
    Part C), so nobody vanishes from the room for being unreadable."""

    ledger = AnonLedger(now=0.0)
    for i in range(20):
        ledger.assign_tick([obs(key="t1", embedding=HAND,
                                        identity_linger=True, identity_pid=None)],
                           100.0 + i * TICK)
    assert ledger.minted == 0
    assert ledger.persons == {}
    assert ledger.provisional == {}
    assert ledger.linger_unassigned == 20

    # the control on the same face: without the linger it mints, as it always did
    fresh = AnonLedger(now=0.0)
    for i in range(20):
        fresh.assign_tick([obs(key="t1", embedding=HAND)], 100.0 + i * TICK)
    assert fresh.minted == 1


# =====================================================================
# Part I -- the counters are where a reader can find them
# =====================================================================


def test_the_ledgers_counters_are_under_counters_where_the_tick_row_looks():
    """Task 36 Part I: `tick.stage_counters` collects every dict called
    `counters`, by the path it was found at, and nothing else. Part G's
    `wakes_withheld_labelled` reached the replay report only because it sat at
    the top level of this dict; H's would have been the third such count.

    Task B.0.1 added `absorbs` and `bank_withheld` to the set, which is the
    fourth and fifth: they sat at the top level from task 35 B.2 until
    2026-09-26 and reached 0 ledger rows all-time (results 113 A.3). The set is
    asserted EXACTLY, so a counter that goes back to the top level fails here.

    Task 113 B.0.3 adds the three arms of `bank_withheld` -- the dwell, the
    attention, and the one "no" closed by both -- for the same reason and in the
    same dict. `bank_withheld` stays the TOTAL, so this set grows by three and
    nothing already on it changes meaning; the disjointness of the three is
    asserted where they are driven, in
    `tests/rules/test_perception_floors.py` section 7.
    """
    ledger, _now = _one_person_at_dwell()
    described = ledger.describe()
    counters = described["counters"]
    assert set(counters) == {
        "expirations", "wakes_withheld_labelled",
        "identity_pid_kept", "linger_unassigned", "wakes_withheld_lingering",
        "absorbs", "bank_withheld",
        "bank_withheld_dwell", "bank_withheld_attention", "bank_withheld_both",
        #: TASK 113 B.3 (Ryan, 2026-09-28): mints refused for a track that had
        #: not moved and was not recognised. Asserted in this EXACT set on
        #: purpose -- the set is what stops a counter drifting back to
        #: `describe()`'s top level, where a reader would find it stale for ever.
        "mint_withheld",
        #: TASK 237: of the gate openings `absorbs` counts, how many APPENDED
        #: A NEW SLOT. The pair is the point: `_absorb_into` replaces an
        #: existing bucket's slot in place, so a fixture run measured 60 gate
        #: openings against ONE append, and the DIFFERENCE between the two is
        #: every in-place replacement -- the "slots turned over completely"
        #: reading results 231 section 4 could only guess at, for one integer
        #: and no ledger rows. Written down here because this set reds until
        #: somebody does, which is what it is for.
        "bank_appends",
        #: BRIEF 414 (2): would-be anon ids refused because every person in
        #: frame was already identified (candidates, once per cluster), and the
        #: ticks they were refused on. The record with `by_key` is
        #: `describe()["anon_suppressed"]`, a dict and so not here.
        "anon_suppressed", "anon_suppressed_ticks",
    }
    assert all(isinstance(v, int) for v in counters.values()), (
        "Part I takes scalars only; a dict under `counters` is dropped")
    # the counters that moved are not left behind at the old path, where a
    # reader would find them stale for ever
    assert "wakes_withheld_labelled" not in described
    assert "expirations" not in described
    assert "absorbs" not in described
    assert "bank_withheld" not in described
    assert "mint_withheld" not in described
    assert not {"bank_withheld_dwell", "bank_withheld_attention",
                "bank_withheld_both"} & set(described)


def test_the_tracker_publishes_the_linger_gauge_at_the_ticks_own_clock():
    stage, faces, clock = _rig()
    _run(stage, faces, clock, [face(emb=RYAN)], 10.0)
    #: TASK 149 added `identity_let_go` to this dict, which is why this
    #: assertion is EQUALITY and not containment: a counter arriving in this
    #: block is a change a reader of the tick row must be told about, so the
    #: pin reds until somebody writes it down. It is a TOTAL beside two
    #: GAUGES, and it reads 0 here because the vote has not let go yet --
    #: which is the only moment the two shapes agree.
    #: TASK 237 adds the vote census to this dict, so the equality is written
    #: as the three task-149 names plus `row_keys.VOTE_CENSUS_KEYS` rather
    #: than seven more literals -- the declaration is the thing a reader of
    #: the tick row consults, and spelling it again here is the two-constants
    #: fault `row_keys` exists to prevent. The equality itself is untouched:
    #: a counter arriving in this block still reds until it is declared.
    from perception.row_keys import VOTE_CENSUS_KEYS

    counters = stage.describe()["tracker"]["counters"]
    assert set(counters) == {
        "identity_lingering_live", "identity_lingering_dead",
        "identity_let_go"} | set(VOTE_CENSUS_KEYS)
    assert all(counters[k] == 0 for k in (
        "identity_lingering_live", "identity_lingering_dead",
        "identity_let_go"))
    #: THE VOTES THAT HAVE RUN HERE WERE ALL NAMED (`_run` shows the bank's
    #: own face for the whole 10 s), so the census is an all-hit table and not
    #: an empty one -- the denominator is asserted non-zero first, because
    #: every band below reads 0 whether the gallery named everybody or nobody
    #: ever looked at the camera.
    #:
    #: NOT A LITERAL. This was first written `== 1` from a guess about how
    #: many ticks `_run` drives; it drives eighty. The invariant is what the
    #: arm is about, and a literal here would pin the rig's tick count in a
    #: test that is not about the rig's tick count.
    assert counters["votes"] > 0, "no vote ran; the bands below mean nothing"
    assert counters["votes"] == counters["votes_cleared"]
    assert counters["votes_lost"] == 0
    assert all(counters[k] == 0 for k in VOTE_CENSUS_KEYS
               if k.startswith("votes_lost"))

    _run(stage, faces, clock, [face(emb=HAND)], 20.0)
    assert stage.describe()["tracker"]["counters"]["identity_lingering_live"] == 1


# =====================================================================
# H.5 -- the re-greet rule measures absence, and he is not absent
# =====================================================================


def test_twenty_minutes_behind_a_hand_and_he_is_not_greeted_on_the_way_back():
    """H.5's case, and it is the other half of H.1's sentence.

    Probed on this rig before the fix (results 36 Part H): one minute of hand
    over the face and recovery was already silent, because 60 s < 300 s; TWENTY
    minutes and recovery fired `arrival:Ryan` -- the robot greeting a man who
    never left, for the same reason H.1 had it asking him who he was. The
    re-greet clause is `now - identity_last_seen[name] >= REGREET_AFTER_SECONDS`
    and the stamp stopped the moment the vote let go.
    """
    stage, faces, clock = _rig()
    _run(stage, faces, clock, [face(emb=RYAN)], 10.0)
    stamped_when_known = stage.people.identity_last_seen["Ryan"]

    _run(stage, faces, clock, [face(emb=HAND)], 20 * 60.0)
    assert stage.tracker.live()[0].status == STATUS_UNCERTAIN
    lingering_stamp = stage.people.identity_last_seen["Ryan"]
    assert lingering_stamp - stamped_when_known > 19 * 60.0, (
        "the guard on the guard: the clock has to have RUN for this test to be "
        "about anything -- before H.5 it froze where the vote let go")
    assert lingering_stamp == pytest.approx(stage.now, abs=2 * TICK), (
        "and it is stamped from the sighting, not from some other clock")

    stage.pending_wakes.clear()
    _run(stage, faces, clock, [face(emb=RYAN)], 10.0)
    assert _statuses(stage) == [STATUS_KNOWN]
    assert [w["kind"] for w in stage.pending_wakes] == [], (
        "he never left: `arrival:Ryan` after twenty minutes of chin on fist is "
        "the greeting half of the same defect")


def test_a_real_departure_still_greets_exactly_once_on_his_return():
    """THE CONTROL, and the whole reason H.5 is safe.

    A departure KILLS the track: `TRACK_TTL_S` 4 s of misses moves it to the
    graveyard, the sighting loop never runs for it again, and the stamp stops
    with it. The absence is then measured from his last real sighting, exactly
    as before this part.

    THE ABSENCE HERE IS 700 s, NOT 301, AND THAT IS A FINDING RATHER THAN A
    CHOICE OF ROUND NUMBER. `REGREET_AFTER_SECONDS` is 300, but a row that
    departed under `id:<name>` comes back through `_maybe_enter`'s re-enter
    branch for `PERSON_ENTER_REFRACTORY_S` 600 s, and that branch emits
    `person.reappear` and RETURNS -- it never reaches the arrival check. So the
    effective floor for a greeting is `max(300, 600)` = 600 s. Pinned in the
    test below rather than left as a surprise.
    """
    stage, faces, clock = _rig()
    _run(stage, faces, clock, [face(emb=RYAN)], 30.0)
    last_seen_stamp = stage.people.identity_last_seen["Ryan"]

    _run(stage, faces, clock, [], 700.0, tick=1.0)
    assert stage.tracker.live() == []
    assert stage.people.identity_last_seen["Ryan"] == last_seen_stamp, (
        "THE PROPERTY THE GREETING STANDS ON: no sighting, no stamp")
    assert any(e.type == "person.leave" for e in stage.people.events)

    stage.pending_wakes.clear()
    _run(stage, faces, clock, [face(emb=RYAN)], 10.0)
    # TASK 210: ONE SPEECH ACT. TASK 358: AND ONE WAKE. His return used to
    # mint a silent `arrival:anon:<pid>` at the mint and then the greeting
    # when the gallery named him, the same pid twice (the live store, 2026-10-31
    # 22:53Z and 2026-11-01 01:15Z). The unnamed arrival is now held for the
    # identity grace and the naming inside it takes it over, so the greeting is
    # the only wake. PINNED as zero rather than filtered away.
    assert [w["kind"] for w in speaking(stage.pending_wakes)] == ["arrival:Ryan"]
    assert len(silent(stage.pending_wakes)) == 0, (
        "a silent arrival for a pid the grace saw named")
    one_arrival_per_pid(stage.pending_wakes)

    # and not twice for one return -- neither the greeting nor the wake
    stage.pending_wakes.clear()
    _run(stage, faces, clock, [face(emb=RYAN)], 10.0)
    assert stage.pending_wakes == []


def test_the_stamp_stops_the_tick_the_sightings_do():
    """The fact the control rests on, on its own, at tick resolution.

    This is the "applies too widely" direction for H.5: a stamp taken for every
    LIVE track rather than every DETECTED one would run on for `TRACK_TTL_S`
    after he walked out, and one taken for a dead track would run for ever.
    The loop's own `misses == 0` guard is what prevents both, so this asserts
    on the guard rather than on the rule.
    """
    stage, faces, clock = _rig()
    _run(stage, faces, clock, [face(emb=RYAN)], 10.0)
    stamped = stage.people.identity_last_seen["Ryan"]
    assert stamped == pytest.approx(stage.now, abs=2 * TICK)

    # three seconds of empty frames: the track is still ALIVE (TRACK_TTL_S is
    # 4.0 s) and is no longer detected.
    _run(stage, faces, clock, [], 3.0)
    assert stage.tracker.live(), "still alive -- this is the window that matters"
    assert stage.tracker.live()[0].misses > 0
    assert stage.people.identity_last_seen["Ryan"] == stamped, (
        "a track coasting on its TTL is not a sighting (caveat 8: a frozen "
        "camera must not hold everybody present for ever)")

    # and past the TTL, with the track dead, it still does not move
    _run(stage, faces, clock, [], 30.0)
    assert stage.tracker.live() == []
    assert stage.people.identity_last_seen["Ryan"] == stamped


def test_a_return_inside_the_enter_refractory_is_a_reappear_not_a_greeting():
    """PRE-EXISTING, PINNED HERE BECAUSE H.5 IS THE PART THAT MAKES IT VISIBLE.

    301 s away -- past `REGREET_AFTER_SECONDS` 300, inside
    `PERSON_ENTER_REFRACTORY_S` 600 -- produces `person.reappear` and NO
    greeting, today and before task 36. Task 35 Part A fixed the arithmetic of
    the re-greet clause; this is a second gate in front of it that the two live
    `arrival:Ryan` rows (20:52:22Z and 21:13:57Z, both minutes after a process
    start, with an empty `_departed` map) could not have exposed.

    Recorded rather than changed: the refractory is rules 5's and moving it is
    not this part's to do.
    """
    stage, faces, clock = _rig()
    _run(stage, faces, clock, [face(emb=RYAN)], 30.0)
    _run(stage, faces, clock, [], 301.0, tick=1.0)
    stage.pending_wakes.clear()
    _run(stage, faces, clock, [face(emb=RYAN)], 10.0)

    # TASK 210: NO GREETING, which is this test's subject and is unchanged --
    # the refractory is a second gate in front of the re-greet clause and
    # task 36 built it that way.
    assert speaking(stage.pending_wakes) == []

    # THE RECORDED LIMIT, and it is a limit rather than a pass. He returns
    # inside the refractory under a NEW pid, because a re-mint is a new pid
    # and the only thing that re-unifies pids is `consolidate` -- every 60 s,
    # needing >= 3 prototype pairs at cos >= 0.6, which accrue only after the
    # 20 s dwell. The arrival wake fires at ~3 s, before any of that can have
    # happened, so no per-pid latch can know he is a returner at that instant.
    # The planning session ruled this a LIMIT to record and not a third
    # mechanism to build: the cost is a WAKE and never SPEECH, and gx10-1
    # reads its live rate from the store beside step 4 (its census: 26 percent
    # of returns are inside 300 s, 1.5 percent of those carry a fresh pid --
    # 12 events in fifteen days).
    assert len(silent(stage.pending_wakes)) <= 1
    one_arrival_per_pid(stage.pending_wakes)
    assert [e.type for e in stage.people.events][-1] == "person.reappear"
