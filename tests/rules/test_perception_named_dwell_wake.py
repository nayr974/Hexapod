"""Task 35 Part G.2: the unknown-dwell wake must not fire for a named person.

THE ROW THIS FILE EXISTS FOR (results 35, "The restart window, 2026-09-13",
W.4). Four seconds after the repaired perception unit came up, Ryan was named::

    20:52:21.067Z  person.enter              key anon:450ed9, pid 450ed9
    20:52:22.046Z  person.identity_resolved  key id:Ryan, pid 450ed9
    20:52:40.047Z  wake  kind "unknown:450ed9:dwell", pid 450ed9, dwell_s 20.099

`450ed9` is Ryan's CANONICAL bank -- the `face_person_id` on the row keyed
`id:Ryan`. `persons.AnonLedger.due_wakes` gated on `dwell_s >= 20` and `not
wake_fired` and asked nothing about whether the pid carried a label, and the
text that wake renders into begins "Someone whose face you have not registered
has been in the room" (`brain.mind_loop.presence.DWELL_PREFIX`). With Part F's
transport the robot greets Ryan by name and then, eighteen seconds later, asks
him who he is.

AND IT IS NOT A RESTART BUG. A restart is exceptional; a RE-MINT is an ordinary
day. Ryan's `face_id` drifts under him while he sits still -- three pids
resolved to him in the four hours before that window::

    sqlite> SELECT json_extract(json,'$.pid'), count(*) FROM ledger
            WHERE json_extract(json,'$.event') = 'person.identity_resolved'
            GROUP BY 1;
            450ed9|31   7e02e9|9   bc079e|1   d7c99f|1

-- and every drift mints a pid whose `wake_fired` is False and whose dwell
clock starts at zero. Part C.1's merge retires the re-mint, but the merge and
the wake are decided on the SAME tick, so it cannot un-ask the question.

WHAT IS PINNED, AND EACH ASSERTION WAS RUN AGAINST CODE THAT MUST FAIL IT
(CLAUDE.md: "a check is seen to fail before it is trusted"):

  1. the ledger's own gate: a pid in `labelled_pids` produces no wake, and the
     same ledger at the same dwell without it produces one;
  2. the gate does not consume the wake -- `wake_fired` stays False, because
     the pid is not owed an unknown greeting that has been used up, it is owed
     none at all;
  3. the shape from the box, through the real stage: a face the tracker's vote
     names, driven past `ANON_WAKE_DWELL_S`, produces no `unknown:<pid>:dwell`;
  4. the control at the same dwell on the same rig: an UNNAMED face still
     produces exactly one, so the gate cannot pass by suppressing everything
     (results 34's R2/R4 and task 34's `pcm_sec` are the family this avoids);
  5. W.4's own shape -- a re-mint merged onto the canonical pid -- is gated on
     the canonical pid too.

Offline: no ONNX, no GPU, no camera, no store socket.
"""

from __future__ import annotations

import numpy as np
from perception.align import Pose
from perception.detect_faces import Detection
from perception.faces_stage import Face, FrameFaces
from perception.gallery import Gallery, Match
from perception.people import PersonsStage
from perception.persons import (
    ANON_WAKE_DWELL_S,
    AnonLedger,
    Person,
    Prototype,
)
from perception.track import STATUS_KNOWN

TICK = 0.125  # 8 Hz, the pull rate the unit runs at
DIM = 512


def axis(i: int) -> np.ndarray:
    v = np.zeros(DIM, dtype=np.float32)
    v[i] = 1.0
    return v


RYAN = axis(0)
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
    return still_face(*args, **{**kw, "x": kw.get("x", 100.0)
                                      + MOVE_PX_PER_TICK * tick_n})


def still_face(x: float = 100.0, *, emb, label: str | None = None,
         cos: float = 0.62) -> Face:
    """One detected, identifiable face, matched by the gallery or not.

    `cos` clears rules 2's strict entry (mean cosine >= 0.40) so a labelled
    face reaches `known` through the REAL state machine; nothing here sets
    `Track.status` or `Track.label` by hand, which is the property that makes
    the stage-level tests below mean anything.
    """
    det = Detection(
        bbox=(x, 100.0, x + 200.0, 300.0), score=0.9,
        landmarks=np.zeros((5, 2), dtype=np.float32),
        pose=Pose(yaw_ratio=0.1, eye_roll_deg=0.0),
        admitted=True, identifiable=True,
    )
    return Face(detection=det, embedding=emb,
                match=_match(label, cos) if label else None)


class _StubFaces:
    """A `FaceStage` seen through the four attributes the stages read."""

    def __init__(self, gallery: Gallery | None = None) -> None:
        self.last = FrameFaces(fresh=False, camera="ok", age_s=float("inf"))
        self.frame = None
        self.gallery = gallery if gallery is not None else Gallery()

    def see(self, faces) -> None:
        self.last = FrameFaces(fresh=True, camera="ok", age_s=0.0,
                               faces=list(faces), frame_wh=(1920, 1080))


def _rig(gallery: Gallery | None = None):
    faces = _StubFaces(gallery)
    clock = [1000.0]
    return PersonsStage(faces, clock=lambda: clock[0]), faces, clock


def _run(stage, faces, clock, frames, seconds: float, *,
         from_tick: int = 0) -> int:
    """`frames` is a list, or a CALLABLE taking the tick number (task 113 B.3).

    A moving person needs the callable: the list form re-shows one `Face` object
    every tick, so the bbox never moves and the mint guard refuses the pid. The
    return value is the next tick, for a second `_run` on the same person.
    """
    end = clock[0] + seconds
    n = from_tick
    while clock[0] < end:
        faces.see(frames(n) if callable(frames) else frames)
        stage.assign_stage(None)
        stage.update_stage(None)
        clock[0] += TICK
        n += 1
    return n


def _dwell_kinds(stage) -> list[str]:
    return [w["kind"] for w in stage.pending_wakes
            if str(w.get("kind", "")).endswith(":dwell")]


# =====================================================================
# 1. the ledger's gate, on one person, both ways
# =====================================================================


def _one_person_at_dwell() -> tuple[AnonLedger, float]:
    """A ledger holding one live, banked pid that has just passed 20 s dwell."""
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


def test_a_pid_bound_to_a_labelled_person_produces_no_unknown_dwell_wake():
    """THE GATE. Same ledger, same dwell, same tick -- the only difference is
    whether the caller says this pid is bound to a name.

    The control is the whole value of the test: without it a gate that returned
    `[]` unconditionally would pass, which is exactly how results 34's replay
    rules R2 and R4 reported "all >= 3.0 s" over an empty list, twice.
    """
    ledger, now = _one_person_at_dwell()
    assert [w.kind for w in ledger.due_wakes(now)] == ["unknown:450ed9:dwell"], (
        "the control: an unbound pid at this dwell must still wake")

    ledger, now = _one_person_at_dwell()
    assert ledger.due_wakes(now, labelled_pids={"450ed9"}) == [], (
        "W.4's row: `450ed9` is the `face_person_id` on `id:Ryan` and the wake "
        "text is 'Someone whose face you have not registered'")
    assert ledger.wakes_withheld_labelled == 1

    # A DIFFERENT pid being labelled does not suppress this one.
    ledger, now = _one_person_at_dwell()
    assert [w.kind for w in ledger.due_wakes(now, labelled_pids={"7e02e9"})] == [
        "unknown:450ed9:dwell"]


def test_the_gate_withholds_the_wake_and_does_not_consume_it():
    """`wake_fired` is untouched: the pid is not owed an unknown greeting that
    has been used up, it is owed none at all. If the vote later loses the
    label -- the person turns out to be somebody else -- the dwell rule applies
    again from the same visit, which is the conservative answer.
    """
    ledger, now = _one_person_at_dwell()
    assert ledger.due_wakes(now, labelled_pids={"450ed9"}) == []
    assert ledger.persons["450ed9"].wake_fired is False
    assert ledger.persons["450ed9"].wake_fired_at is None
    # the label goes away; the wake is due again, once
    assert [w.kind for w in ledger.due_wakes(now)] == ["unknown:450ed9:dwell"]


# =====================================================================
# 2. the shape from the box, through the real stage
# =====================================================================


def test_a_named_face_dwelling_past_twenty_seconds_is_never_asked_who_it_is():
    """THE LIVE SHAPE, end to end: `PersonsStage` with the real `TrackManager`
    and the real `AnonLedger`, driven for longer than `ANON_WAKE_DWELL_S`.

    The gallery here carries NO `face_person_id` for Ryan, which is deliberate:
    it is the case `Gallery.pid_for` cannot answer -- a re-mint, or a box whose
    store row has not caught up -- and the binding the gate reads is the
    tracker's vote on this tick, not the store's row from a minute ago.
    """
    gallery = Gallery(people={"id:Ryan": [RYAN]}, labels={"id:Ryan": "Ryan"})
    stage, faces, clock = _rig(gallery)
    _run(stage, faces, clock, lambda n: [moving_face(emb=RYAN, label="Ryan", tick_n=n)],
         ANON_WAKE_DWELL_S + 4.0)

    live = stage.tracker.live()
    assert [t.status for t in live] == [STATUS_KNOWN]
    assert [t.label for t in live] == ["Ryan"]
    pid = live[0].pid
    assert pid, "the ledger must have minted a pid, or nothing could have woken"
    assert stage.ledger.persons[pid].dwell_s(stage.now) >= ANON_WAKE_DWELL_S, (
        "the guard on the guard: if the dwell never reached the floor this "
        "test would pass on a wake that was never due")

    assert _dwell_kinds(stage) == [], (
        f"the robot would ask Ryan who he is: {_dwell_kinds(stage)}")
    assert stage.ledger.wakes_withheld_labelled >= 1


def test_an_unnamed_face_at_the_same_dwell_still_wakes_exactly_once():
    """THE CONTROL, on the same rig for the same time: rules 5's "one wake per
    person" is untouched for the people it is for."""
    stage, faces, clock = _rig()
    _run(stage, faces, clock, 
             lambda n: [moving_face(emb=STRANGER, tick_n=n)], ANON_WAKE_DWELL_S + 4.0)

    live = stage.tracker.live()
    assert [t.label for t in live] == [None]
    pid = live[0].pid
    assert _dwell_kinds(stage) == [f"unknown:{pid}:dwell"]
    assert stage.ledger.persons[pid].wake_fired is True
    assert stage.ledger.wakes_withheld_labelled == 0

    # and it does not fire a second time while they stand there
    stage.pending_wakes.clear()
    _run(stage, faces, clock, lambda n: [moving_face(emb=STRANGER, tick_n=n)], 10.0)
    assert _dwell_kinds(stage) == []


def test_the_restart_window_shape_a_re_mint_folded_onto_the_canonical_pid():
    """W.4 ITSELF: the row was born `anon:450ed9` on a pid the store calls
    Ryan's bank. Part C.1 re-points the track at the canonical pid in step 2b
    of the same tick the wake is decided in step 4, so the gate has to read the
    binding AFTER that -- which is why it is read in the caller and not inside
    `due_wakes`' own loop over a set the ledger built in step 2.
    """
    gallery = Gallery(people={"id:Ryan": [RYAN]}, labels={"id:Ryan": "Ryan"},
                      pids={"id:Ryan": "450ed9"})
    stage, faces, clock = _rig(gallery)
    _run(stage, faces, clock, lambda n: [moving_face(emb=RYAN, label="Ryan", tick_n=n)],
         ANON_WAKE_DWELL_S + 4.0)

    assert stage.tracker.live()[0].pid == "450ed9", (
        "Part C.1 re-points the track at the canonical pid")
    assert "450ed9" in stage.ledger.persons
    assert _dwell_kinds(stage) == []
