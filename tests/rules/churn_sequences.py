#!/usr/bin/env python3
"""Task 113 Part A.2: a synthetic sequence harness over the DEPLOYED stages.

Part A asked the live store what happened. This asks the code what it DOES, by
driving `track.TrackManager`, `persons.AnonLedger` and `people.PeopleModel`
through `people.PersonsStage` -- the same object `tick.build_stages` builds --
on scripted detections and embeddings, under the LIVE constants, with the
stage's own `clock=` seam and nothing else stubbed.

WHY A HARNESS RATHER THAN MORE QUERIES. The census can say that 486 pairs
exist and that 441 of them have no cosine to take. It cannot say WHICH
mechanism let the second key open, because the store keeps no row for the
frames in between. Here every tick is ours, so the answer to "at what value of
which constant does the second key appear" is a sweep rather than an inference.

WHAT IS REAL HERE AND WHAT IS NOT:

  * REAL: the tracker's IoU gating and miss counting, the ledger's theta,
    mint floor, provisional TTL, dwell/attention bank gate and consolidate, the
    room model's keying ladder and its enter/leave hysteresis, and every
    constant, imported from the modules and never retyped.
  * NOT REAL: the detector, the embedder and the camera. A scripted embedding
    is a unit vector we choose, which is the point -- drift is a parameter here
    and a mystery in the store.

**EVERY SWEEP'S FIRST ROW IS A CONTROL** that must produce exactly one key. A
sweep whose control splits is a harness that is wrong before it is trusted, and
the runner refuses to report the rest of that sweep's rows.


TASK 112 C.14: THIS FILE LIVES UNDER `tests/` BECAUSE A TEST IMPORTS IT.

It was `bench/113/gx10-2/sequences.py`, loaded by path from
`tests/rules/test_person_churn_sequences.py`, which made a bench file a LIVE
DEPENDENCY of the suite: `bench/` is the frozen record of a run and is excluded
from ruff for that reason, so this code was both unlinted and load-bearing. It
surfaced in task 112 C.13 -- adding one field to `gallery.Match` broke the
harness's hand-written stub and with it four tests, and the repair had to edit a
file whose whole premise is that it does not change.

The run's RECORD stays where it was: `bench/113/gx10-2/` keeps `sweeps.log` and
`phantom.log`, the tables those runs produced, and a note pointing here. The
code moved; the receipt did not.

Still runnable as the sweep driver it was:

    .venv/bin/python -m tests.rules.churn_sequences --sweep occlusion

`python_files = ["test_*.py"]` in `pyproject.toml`, so pytest does not collect
this module; it is imported by the test that asserts its findings.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field
from typing import Any

import numpy as np
from perception.align import Pose
from perception.detect_faces import Detection
from perception.faces_stage import Face, FrameFaces
from perception.gallery import Match
from perception.ingest_head import FrameSlot
from perception.people import PersonsStage
from perception.pixel_scale import DECODED_H, DECODED_W

from perception import persons as P
from perception import track as T

#: The pull rate Part A's tick runs at, and the step every sweep advances by.
TICK_S = 0.125

#: Read from the modules. Retyping one of these is how a harness measures a
#: number the deployed code does not use.
LIVE = {
    "ANON_THETA": P.ANON_THETA,
    "ANON_THETA_PRE": P.ANON_THETA_PRE,
    "MINT_FRAMES": P.MINT_FRAMES,
    "MINT_WINDOW_S": P.MINT_WINDOW_S,
    "PROV_TTL_S": P.PROV_TTL_S,
    "ANON_WAKE_DWELL_S": P.ANON_WAKE_DWELL_S,
    #: TASK 113 B.4: the two constants Ryan's ruling separated. The window is
    #: read from the module like the rest so a test cannot hard-code 1.5 and go
    #: on asserting it after the knob moves.
    "ANON_HYSTERESIS_WINDOW_S": P.ANON_HYSTERESIS_WINDOW_S,
    "ANON_HYSTERESIS_OFFSET": P.ANON_HYSTERESIS_OFFSET,
    "CONSOLIDATE_MIN_PAIRS": P.CONSOLIDATE_MIN_PAIRS,
    "IOU_MATCH": T.IOU_MATCH,
}


def unit(*values: float) -> np.ndarray:
    v = np.asarray(values, dtype=np.float32)
    return v / float(np.linalg.norm(v))


def drifted(base: np.ndarray, cos: float) -> np.ndarray:
    """A unit vector at exactly `cos` from `base`, in a fixed orthogonal plane.

    The sweeps move embeddings by COSINE, not by "a bit", because the constant
    under test (`ANON_THETA`) is a cosine and a sweep that cannot name its own
    x axis cannot name where the second key appears.
    """
    other = np.zeros_like(base)
    other[1 if base[0] else 0] = 1.0
    ortho = other - float(np.dot(other, base)) * base
    ortho = ortho / float(np.linalg.norm(ortho))
    return unit(*(cos * base + math.sqrt(max(0.0, 1.0 - cos * cos)) * ortho))


A = unit(1, 0, 0, 0, 0, 0, 0, 0)


#: TASK 112 C.13: the REAL `Match`, not a stand-in. This file is task 113's
#: frozen harness, and normally a bench file stays as it ran -- but
#: `tests/rules/test_person_churn_sequences.py` imports it by path, so it is a
#: LIVE dependency of the suite and not only a record. Its hand-written stub was
#: the eighth copy of the same shape (seven under `tests/`), and it broke the
#: moment `Match` gained `gap`. Updated rather than papered over with a
#: `getattr` in the tracker, which would have restored the silent divergence in
#: all eight places at once.
def _match(label: str, score: float, *, gap: float | None = None) -> Match:
    return Match(label=label, key=label, score=score, best=score, n_compared=1,
                 gap=gap)


def face(x: float, *, emb=None, label: str | None = None, cos: float = 0.0,
         y: float = 400.0, s: float = 200.0, yaw: float = 0.0) -> Face:
    """One detection. `yaw` 0.0 is looking at the robot, which is what
    `bank_is_open` wants beside the dwell -- rules 3's attention."""
    det = Detection(
        bbox=(x, y, x + s, y + s), score=0.9,
        landmarks=np.zeros((5, 2), dtype=np.float32),
        pose=Pose(yaw_ratio=yaw, eye_roll_deg=0.0),
        admitted=True, identifiable=True,
    )
    return Face(detection=det, embedding=emb,
                match=_match(label, cos) if label else None)


class Faces:
    """A `FaceStage` through the three attributes the stages read."""

    def __init__(self) -> None:
        self.last = FrameFaces(fresh=False, camera="ok", age_s=float("inf"))
        self.frame = None

    def see(self, faces: Iterable[Face], *, fresh: bool = True) -> None:
        if not fresh:
            self.last = FrameFaces(fresh=False, camera="ok", age_s=1.0)
            return
        self.last = FrameFaces(fresh=True, camera="ok", age_s=0.0,
                               faces=list(faces), frame_wh=(DECODED_W, DECODED_H))


def _slot(fresh: bool = True) -> FrameSlot:
    return FrameSlot(frame=None, fresh=fresh, age_s=0.0 if fresh else 1.0,
                     camera="ok", camera_ok=True, dark_s=0.0, frozen_s=0.0,
                     frame_age_ms=7.4, frame_arrived_at=1_800_000_000.0)


@dataclass
class Run:
    """What one scripted visit produced."""

    keys: list[str] = field(default_factory=list)
    events: list[tuple[str, str]] = field(default_factory=list)
    #: `(was_key, key)` for every event that names where a key came from. THE
    #: EDGES ARE THE WHOLE MEASUREMENT: counting distinct keys conflates a row
    #: MIGRATING up rules 5's ladder (`tr:` -> `anon:` -> `id:`, one person)
    #: with a second row OPENING (the churn). The control caught that -- every
    #: known-identity control "failed" with 2 keys, and it was the metric that
    #: was wrong, not the rig.
    edges: list[tuple[str, str]] = field(default_factory=list)
    pids: list[str] = field(default_factory=list)
    banked: dict[str, int] = field(default_factory=dict)
    withheld: int = 0
    minted: int = 0
    absorbs: int = 0
    evidence_expired: int = 0

    @property
    def n_keys(self) -> int:
        return len(self.keys)

    @property
    def n_people(self) -> int:
        """Connected components of keys under the recorded edges.

        This is the census's own arithmetic -- one person, N keys, joined by
        edges -- so a split here means what a pair means there: two keys for
        one human with nothing recorded between them.
        """
        parent: dict[str, str] = {k: k for k in self.keys}

        def find(k: str) -> str:
            parent.setdefault(k, k)
            while parent[k] != k:
                parent[k] = parent[parent[k]]
                k = parent[k]
            return k

        for was, key in self.edges:
            a, b = find(was), find(key)
            if a != b:
                parent[a] = b
        return len({find(k) for k in parent})

    def joined_by(self) -> str:
        """WHICH MECHANISM held the person together, in the writer's own words.

        Not a guess: each answer is the name of the thing that did it, and
        `none` means the visit ended as more than one key with no edge between
        them -- which is the churn Part A counted.
        """
        names = [e for _, e in self.events]
        if self.n_keys <= 1:
            return "one key: the tracker never let go"
        if self.n_people == 1:
            return ("one person, " + str(self.n_keys)
                    + " keys, every hop joined by an edge")
        if "person.identity_resolved" in names:
            return "person.identity_resolved (the gallery named them)"
        if "person.key_migrated" in names:
            return "person.key_migrated (a pid arrived on a live track)"
        return "none"


class Rig:
    """One visit. The deployed stages, our clock, nothing else stubbed."""

    def __init__(self) -> None:
        self.now = [1_000.0]
        self.faces = Faces()
        self.stage = PersonsStage(self.faces, clock=lambda: self.now[0])
        self.run = Run()

    def tick(self, faces: Sequence[Face] = (), *, fresh: bool = True,
             dt: float = TICK_S) -> None:
        self.now[0] += dt
        self.faces.see(faces, fresh=fresh)
        self.stage.assign_stage(_slot(fresh))
        self.stage.update_stage(_slot(fresh))
        for ev in self.stage.last_events:
            self.run.events.append((ev.key, ev.type))
            was = (ev.detail or {}).get("was_key") if hasattr(ev, "detail") else None
            if isinstance(was, str) and was:
                self.run.edges.append((was, ev.key))
                if was not in self.run.keys:
                    #: The `tr:` key a migration came FROM is popped from the
                    #: model in the same statement that renames it, so a
                    #: per-tick scan of `entities` can miss it entirely. The
                    #: edge is the only place it is ever named.
                    self.run.keys.append(was)
        for key in self.stage.people.entities:
            if key not in self.run.keys:
                self.run.keys.append(key)
        for pid in self.stage.ledger.persons:
            if pid not in self.run.pids:
                self.run.pids.append(pid)

    def finish(self) -> Run:
        led = self.stage.ledger
        self.run.banked = {pid: len(p.prototypes) for pid, p in led.persons.items()}
        self.run.withheld = led.bank_withheld
        self.run.minted = led.minted
        self.run.absorbs = led.absorbs
        self.run.evidence_expired = led.evidence_expired
        return self.run


# --------------------------------------------------------------- the sweeps
#
# Each sweep is a function from one parameter to a `Run`, plus the control
# value that MUST give exactly one key. `first_split` then reports the value at
# which the second key first appears -- the number Part B needs and the census
# could not give, because the store keeps no row for the frames in between.


class PannedMotion:
    """A `CameraMotion` that reports a pan the tracker can compensate for.

    The seam is `track.CameraMotion.shift(now) -> (dx, dy)` in pixels. This
    reports the shift a scripted pan applies, so a sweep can run the SAME
    detections with the tracker told and not told.
    """

    def __init__(self) -> None:
        self.dx = 0.0

    def shift(self, now: float) -> tuple[float, float]:  # noqa: ARG002
        dx, self.dx = self.dx, 0.0
        return (dx, 0.0)


#: TASK 113 B.3: THE SWEEPS' PERSON MOVES, and before the guard it did not.
#:
#: Every sweep below dwells a face and then does something to it -- an occlusion,
#: a displacement, a drift, a pan -- and the question is whether one person
#: becomes two keys. The dwell held ONE bbox for forty ticks, which after Ryan's
#: ruling ("Yes.", 2026-09-28) is a photograph: no pid is minted, every key is
#: `tr:<track>`, and every sweep would report one person for the trivial reason
#: that nothing was ever identified. The sweeps would have gone green and meant
#: nothing.
#:
#: 0.6 px a tick is `guard_price`'s own figure for a person "moving slowly",
#: which clears `MIN_BBOX_MOTION_PX` 4.167 in seven ticks -- inside the mint
#: window, so the mint is delayed by the status floor and not by the drift.
DWELL_MOVE_PX_PER_TICK = 0.6


def _dwell(rig: Rig, ticks: int, x: float = 1200.0, emb=A,
           label: str | None = None, *, still: bool = False,
           from_tick: int = 0) -> int:
    """Dwell a face for `ticks`. It MOVES unless the caller wants a photograph.

    Returns the next tick number. A sweep that dwells, waits, and dwells AGAIN
    passes it back as `from_tick` so the face resumes where it left off: the
    second dwell is the same person returning to the same place, and a fixture
    that jumped the bbox back to `x` would be testing a displacement it did not
    mean to introduce. (It did, for one run: the evidence-lifetime sweep read two
    keys at every TTL because the post-gap face had leapt 24 px backwards.)
    """
    for i in range(from_tick, from_tick + ticks):
        here = x if still else x + DWELL_MOVE_PX_PER_TICK * i
        rig.tick([face(here, emb=emb, label=label, cos=0.9 if label else 0.0)])
    return from_tick + ticks


def sweep_occlusion(gap_s: float, *, label: str | None = None) -> Run:
    """Gone for `gap_s`, back at the same place with the same face."""
    rig = Rig()
    _dwell(rig, 40, label=label)
    steps = max(0, int(round(gap_s / TICK_S)))
    for _ in range(steps):
        rig.tick([])
    _dwell(rig, 40, label=label)
    return rig.finish()


def sweep_displacement(dx_px: float, *, label: str | None = None) -> Run:
    """A 5 s absence, then back `dx_px` to the right of where they were."""
    rig = Rig()
    _dwell(rig, 40, label=label)
    for _ in range(int(round(5.0 / TICK_S))):
        rig.tick([])
    _dwell(rig, 40, x=1200.0 + dx_px, label=label)
    return rig.finish()


def sweep_drift(cos: float, *, label: str | None = None) -> Run:
    """The track NEVER breaks; the embedding moves to `cos` from where it was.

    This is the one sweep where the tracker cannot be the thing that fails: a
    single unbroken track holds one entity by construction (rules 5's "token
    churn on one live track migrates the entity"), so a second key here would
    be the LEDGER minting under a live track.
    """
    rig = Rig()
    _dwell(rig, 40, label=label)
    _dwell(rig, 40, emb=drifted(A, cos), label=label)
    return rig.finish()


def sweep_pan(dx_px: float, *, compensated: bool = False,
              label: str | None = None) -> Run:
    """A camera pan of `dx_px`, with the tracker told or not told."""
    motion = PannedMotion() if compensated else T.NoCameraMotion()
    rig = Rig()
    rig.stage.tracker = T.TrackManager(motion=motion)
    _dwell(rig, 40, label=label)
    if compensated:
        motion.dx = dx_px
    _dwell(rig, 40, x=1200.0 + dx_px, label=label)
    return rig.finish()


def sweep_frame_gap(stale_s: float, *, label: str | None = None) -> Run:
    """The camera goes stale for `stale_s` while the person never leaves.

    CAVEAT 8's seam: on a stale tick the face list is empty and `assign([])`
    ages every track, so a frozen camera empties the room at the rate a dark
    one does. That is the mechanism this sweep measures.
    """
    rig = Rig()
    _dwell(rig, 40, label=label)
    for _ in range(max(0, int(round(stale_s / TICK_S)))):
        rig.tick([], fresh=False)
    _dwell(rig, 40, label=label)
    return rig.finish()


def sweep_dwell_then_gap(dwell_s: float, *, label: str | None = None) -> Run:
    """THE SWEEP PART A'S FINDING ASKS FOR.

    `bank_is_open` needs `ANON_WAKE_DWELL_S` of presence AND attention before a
    pid may learn a prototype, so a visit shorter than that is unmatchable by
    anything, for ever. This sweeps the dwell BEFORE a fixed 6 s occlusion and
    reports whether a bank opened -- which is what decides whether the ledger
    has any surface to re-identify on when they come back.
    """
    rig = Rig()
    _dwell(rig, max(1, int(round(dwell_s / TICK_S))), label=label)
    for _ in range(int(round(6.0 / TICK_S))):
        rig.tick([])
    _dwell(rig, 40, label=label)
    return rig.finish()


#: name -> (function, control value, the swept values, what the x axis IS).
SWEEPS: dict[str, tuple[Callable[..., Run], Any, list[Any], str]] = {
    "occlusion": (sweep_occlusion, 0.0,
                  [0.0, 0.5, 1.0, 2.0, 3.0, 4.0, 5.0, 8.0, 12.0, 20.0, 30.0],
                  "seconds with no detection"),
    "displacement": (sweep_displacement, 0.0,
                     [0.0, 50.0, 100.0, 150.0, 200.0, 300.0, 500.0, 900.0],
                     "pixels moved during a 5 s absence"),
    "drift": (sweep_drift, 1.0,
              [1.0, 0.95, 0.9, 0.8, 0.7, 0.6, 0.5, 0.48, 0.45, 0.4, 0.3, 0.0],
              "cosine between the old embedding and the new"),
    "pan_uncompensated": (sweep_pan, 0.0,
                          [0.0, 100.0, 200.0, 300.0, 500.0, 900.0],
                          "pixels of pan, tracker NOT told"),
    "pan_compensated": (lambda dx, **kw: sweep_pan(dx, compensated=True, **kw), 0.0,
                        [0.0, 100.0, 200.0, 300.0, 500.0, 900.0],
                        "pixels of pan, tracker told"),
    "frame_gap": (sweep_frame_gap, 0.0,
                  [0.0, 0.5, 1.0, 2.0, 3.0, 5.0, 8.0, 12.0],
                  "seconds of stale camera, person never leaves"),
    "dwell_then_gap": (sweep_dwell_then_gap, 40 * TICK_S,
                       [5.0, 10.0, 15.0, 19.0, 20.0, 21.0, 25.0, 40.0],
                       "seconds of attentive dwell before a 6 s occlusion"),
}


def run_sweep(name: str, *, known: bool = False) -> dict[str, Any]:
    """One sweep, control first. Returns the rows and where it first split.

    **The control is checked before anything else is reported.** A sweep whose
    control produces more than one key is a harness that is wrong before it is
    trusted, and this refuses to publish the rest of its rows rather than
    letting a broken rig produce a number somebody quotes.
    """
    fn, control, values, axis = SWEEPS[name]
    label = "ryan" if known else None
    ctrl = fn(control, label=label)
    if ctrl.n_people != 1:
        return {"sweep": name, "known": known, "axis": axis,
                "control": control, "control_keys": ctrl.n_keys,
                "control_people": ctrl.n_people,
                "ok": False,
                "why": f"the control produced {ctrl.n_people} PEOPLE "
                       f"({ctrl.n_keys} keys), not 1; "
                       "this harness is wrong and its other rows are not reported",
                "rows": []}
    rows = []
    first_split = None
    for value in values:
        run = fn(value, label=label)
        rows.append({
            "value": value, "people": run.n_people, "keys": run.n_keys,
            "key_list": run.keys, "edges": run.edges,
            "events": sorted({e for _, e in run.events}),
            "joined_by": run.joined_by(),
            "banked": sum(run.banked.values()), "withheld": run.withheld,
            "minted": run.minted, "absorbs": run.absorbs,
            "evidence_expired": run.evidence_expired,
        })
        if first_split is None and run.n_people > 1:
            first_split = value
    return {"sweep": name, "known": known, "axis": axis, "control": control,
            "control_keys": ctrl.n_keys, "control_people": ctrl.n_people,
            "ok": True, "first_split": first_split, "rows": rows}


def main(argv: Sequence[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--json", action="store_true", help="machine-readable")
    ap.add_argument("--only", default=None, help="one sweep by name")
    a = ap.parse_args(argv)

    names = [a.only] if a.only else list(SWEEPS)
    out = [run_sweep(n, known=k) for n in names for k in (False, True)]
    if a.json:
        print(json.dumps({"constants": LIVE, "sweeps": out}, indent=1))
        return 0

    print("task 113 Part A.2: synthetic sequences over the deployed stages")
    print("constants, read from the modules:")
    for k, v in LIVE.items():
        print(f"  {k:24s} {v}")
    bad = 0
    for s in out:
        who = "known identity" if s["known"] else "stranger"
        print(f"\n=== {s['sweep']} ({who}) -- x is {s['axis']}")
        if not s["ok"]:
            print(f"  CONTROL FAILED: {s['why']}")
            bad += 1
            continue
        print(f"  {'value':>8}  {'ppl':>4}  {'keys':>4}  {'bank':>4}  {'held':>4}  "
              f"{'mint':>4}  joined by / events")
        for r in s["rows"]:
            evs = ",".join(e.replace("person.", "") for e in r["events"])
            print(f"  {r['value']:>8}  {r['people']:>4}  {r['keys']:>4}  {r['banked']:>4}  "
                  f"{r['withheld']:>4}  {r['minted']:>4}  "
                  f"{r['joined_by'].split(' (')[0]:<34s} {evs}")
        split = s["first_split"]
        print(f"  FIRST SPLIT at {split!r}" if split is not None
              else "  never split: one key at every value swept")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())


# ------------------------------------------------------------- the phantom
#
# RYAN'S OWN WORDS (task 113): most of the robot's face ids have been false
# positives, "either my face in different lighting or a hallucination of
# background detail or a picture on the wall. Only a few were genuinely
# another person." So the ids at fault are the ones the ledger MINTS, not the
# gallery's labels -- and a picture on the wall is a face that never moves.
#
# THE CLAIM TO VERIFY, and it is a claim about what does NOT happen:
# `Track.motion_validated` is set from bbox centres (`track.py:765-777`) and
# gates exactly one thing, the `unknown_stable` transition (`:835`). Nothing in
# `people.py` or `persons.py` reads it. So `PeopleModel.admitted` -- eight
# detections in five seconds -- and `AnonLedger`'s mint -- eight embeddings
# above `ANON_THETA_PRE` in five seconds -- should both admit and mint a face
# that has never moved. This sequence is what says whether that is so.


@dataclass
class Phantom:
    """What a still face got, and at which tick."""

    ticks: int = 0
    minted_at: int | None = None
    admitted_at: int | None = None
    entered_at: int | None = None
    motion_validated: bool = False
    status: str | None = None
    pids: list[str] = field(default_factory=list)
    keys: list[str] = field(default_factory=list)
    banked: int = 0
    withheld: int = 0
    #: TASK 113 B.3: mints the guard refused. On a wall picture this rises every
    #: tick of its life and `minted_at` stays None; on a person it is a tick or
    #: two and then the mint happens.
    mint_withheld: int = 0


def phantom(ticks: int = 400, *, pan_px_per_tick: float = 0.0,
            compensated: bool = False, x: float = 1200.0) -> Phantom:
    """A face at one fixed bbox with one stable embedding: a picture on a wall.

    `pan_px_per_tick` moves every bbox together in IMAGE coordinates, which is
    what a head pan does to a thing that never moved in the world.
    `compensated` tells the tracker about the pan through its own
    `CameraMotion` seam, which is the question Part B's guard turns on: can a
    phantom guard rest on the existing motion check, or does it need the
    head-yaw-corrected bearing?
    """
    motion = PannedMotion() if compensated else T.NoCameraMotion()
    rig = Rig()
    rig.stage.tracker = T.TrackManager(motion=motion)
    out = Phantom()
    here = x
    for i in range(1, ticks + 1):
        #: THE SHIFT AND THE MOVE ARE THE SAME EVENT, so they are applied in
        #: the same step. The first version of this loop reported the pan a
        #: tick BEFORE the bbox moved, which left one tick of uncompensated
        #: residual in the window and made a 0.5 px/tick pan validate even when
        #: the tracker was told about it -- a "finding" that was my own phase
        #: error. A harness whose two halves disagree about when `now` is
        #: measures its own seam.
        if i > 1:
            here += pan_px_per_tick
            if compensated:
                motion.dx = pan_px_per_tick
        rig.tick([face(here, emb=A)])
        out.ticks = i
        if out.minted_at is None and rig.stage.ledger.persons:
            out.minted_at = i
        if out.admitted_at is None and rig.stage.people.entities:
            out.admitted_at = i
        if out.entered_at is None and any(
                e.type == "person.enter" for e in rig.stage.last_events):
            out.entered_at = i
    live = rig.stage.tracker.live()
    if live:
        out.motion_validated = bool(live[0].motion_validated)
        out.status = str(live[0].status)
    run = rig.finish()
    out.pids, out.keys = run.pids, run.keys
    out.banked = sum(run.banked.values())

    out.mint_withheld = int(

        rig.stage.ledger.describe()["counters"]["mint_withheld"])
    out.withheld = run.withheld
    return out


# ---------------------------------------------- the two levers Ryan chooses
#
# Part A named the cause: a matching-SURFACE failure. `bank_is_open`
# (`persons.py:186`) wants `ANON_WAKE_DWELL_S` of dwell AND attention before a
# pid may learn a prototype, and `Person.evidence` -- the only other surface --
# is dropped `PROV_TTL_S` after the visit and never persisted. These two sweeps
# put a measured effect beside each lever.
#
# **READ THE BANK FLOOR KNOWING WHAT ELSE IT BANKS.** The phantom sequence
# above mints at tick 8 and banks a prototype under today's 20 s floor;
# lowering the floor banks phantoms sooner and in greater number. The floor is
# not a re-identification knob with a privacy cost, it is a re-identification
# knob with a PHANTOM cost, and Part B's order follows from that.


def sweep_bank_floor(dwell_s: float, *, attentive: bool = True) -> dict[str, Any]:
    """Does a visit of `dwell_s` leave a durable prototype behind?

    The floor is read at `persons.bank_is_open`, so this drives the real gate
    rather than re-implementing it: the sweep is over how long the visit is,
    and the constant stays where the deployed code reads it.

    `attentive=False` looks away (a yaw ratio outside rules 3's band), which is
    the clause the sweep exists to separate -- dwell alone and dwell-plus-
    attention are different floors and Ryan is choosing between them.
    """
    rig = Rig()
    ticks = max(1, int(round(dwell_s / TICK_S)))
    #: THE SUBJECT IS A PERSON, SO IT MOVES (task 113 B.3). Held at one bbox this
    #: sweep would measure a photograph, which after Ryan's ruling banks nothing
    #: for a reason that has nothing to do with the dwell floor it is sweeping.
    for i in range(ticks):
        rig.tick([face(1200.0 + DWELL_MOVE_PX_PER_TICK * i, emb=A,
                       yaw=0.0 if attentive else 0.9)])
    run = rig.finish()
    return {"dwell_s": dwell_s, "attentive": attentive,
            "banked": sum(run.banked.values()), "withheld": run.withheld,
            "pids": len(run.pids),
            "surface": "durable" if sum(run.banked.values()) else "none"}


def sweep_evidence_lifetime(ttl_s: float, gap_s: float = 20.0) -> dict[str, Any]:
    """Would a longer-lived `Person.evidence` have held this visit together?

    `PROV_TTL_S` is a module constant the ledger reads directly, so this sweep
    sets it for the run and puts it back -- the only place in this harness
    where a live constant is moved, and it is moved because the whole question
    is what a different value would do. The value under test is reported beside
    every row so no reader takes a swept row for a measurement of today.
    """
    original = P.PROV_TTL_S
    try:
        P.PROV_TTL_S = ttl_s
        rig = Rig()
        n = _dwell(rig, 40)
        for _ in range(max(0, int(round(gap_s / TICK_S)))):
            rig.tick([])
        n = _dwell(rig, 40, from_tick=n)
        run = rig.finish()
    finally:
        P.PROV_TTL_S = original
    return {"prov_ttl_s": ttl_s, "gap_s": gap_s, "people": run.n_people,
            "keys": run.n_keys, "pids": len(run.pids),
            "joined_by": run.joined_by(), "today": ttl_s == original}


# ------------------------------------------- B.1, priced before it is built
#
# gx10-1's read: `HeadPoseMotion.shift` advances its reference UNCONDITIONALLY
# (`body_pose.py:536-572`), so the pose delta is consumed whether or not it is
# used, and `track.py:955` discards it when `|dx| + |dy| < VIEWPOINT_SHIFT_PX`.
# **The residual is lost, not accumulated.** Through the writer's own
# `pose_shift_px` that makes any pan slower than 0.80 deg/s never compensated,
# while `MIN_BBOX_MOTION_PX` is exactly five sub-threshold ticks -- so a
# picture validates in 0.357 s under a slow scan.
#
# B.1 is "carry the sub-threshold residual across ticks". **Nothing of it is
# built in perception here.** It is priced entirely inside a `CameraMotion`,
# which is the seam `TrackManager` already takes, so this harness can answer
# "what would it do" without anybody committing to it.


def px_per_tick(deg_per_s: float, dt: float = TICK_S) -> float:
    """Degrees of pan per second, as decoded pixels per tick.

    Through `body_pose.pose_shift_px`, the WRITER's own geometry: a harness
    that re-derived the pixels-per-degree would be pricing its own arithmetic.

    **`dt` is not a detail.** `VIEWPOINT_SHIFT_PX` is a per-TICK threshold, so
    the angular rate it corresponds to depends on the pull rate: 0.4577 deg/s
    at 8 Hz, 0.8009 deg/s at the deployed 14 Hz. **The blind band widens as the
    robot looks faster.** gx10-1 computed 0.80 deg/s from the store side and
    this reaches the same number from the code side once the rate is named,
    which is the two derivations agreeing rather than one being adjusted.
    """
    from perception.body_pose import pose_shift_px

    dx, _ = pose_shift_px(d_yaw_deg=deg_per_s * dt, d_pitch_deg=0.0)
    return abs(dx)


class ResidualMotion:
    """B.1: the sub-threshold residual CARRIED rather than dropped.

    Today's behaviour is `PannedMotion` -- report the delta, and `track.py`
    discards it below `VIEWPOINT_SHIFT_PX`, which loses it because the pose
    reference has already advanced. This holds what would be discarded and adds
    it to the next tick, so a slow pan accumulates into one shift that IS
    applied instead of into nothing.

    The threshold is imported, not retyped: if the gate moves, this moves.
    """

    def __init__(self) -> None:
        from perception.persistence import VIEWPOINT_SHIFT_PX

        self.gate = VIEWPOINT_SHIFT_PX
        self.pending = 0.0
        self.dx = 0.0
        self.applied = 0
        self.held = 0

    def shift(self, now: float) -> tuple[float, float]:  # noqa: ARG002
        self.pending += self.dx
        self.dx = 0.0
        if abs(self.pending) >= self.gate:
            out, self.pending = self.pending, 0.0
            self.applied += 1
            return (out, 0.0)
        self.held += 1
        return (0.0, 0.0)


class _RealMotion:
    """`body_pose.HeadPoseMotion`, driven by a real pose row.

    The rows are built by the BRAIN's own writer (`body_pose_row`), so the
    field names are the deployed ones and a reader with the wrong key fails
    here rather than agreeing with itself. The yaw advances by whatever
    `advance` is told, which is how a scripted pan reaches the real module.
    """

    def __init__(self, wall: float = 1_800_000_000.0) -> None:
        from brain.body.telemetry import body_pose_row
        from perception.body_pose import HeadPoseMotion, PoseReader

        self.yaw = 0.0
        self.seq = 0
        self.wall = wall
        self._row = body_pose_row

        def get(table: str, key: str):  # noqa: ARG001
            self.seq += 1
            # BRIEF 639d: the head follows -- measured with the sent pose --
            # since `HeadPoseMotion` reads the measured head.
            return {"json": self._row(
                yaw_deg=self.yaw, pitch_deg=0.0, moving=True,
                ts="2026-09-26T11:00:00.000Z", received_at=self.wall,
                seq=self.seq, measured_yaw_deg=self.yaw, measured_pitch_deg=0.0,
                measured_ts="2026-09-26T11:00:00.000Z", measured_age_ms=0.0)}

        self.reader = PoseReader(get, clock=lambda: self.wall)
        self.motion = HeadPoseMotion(self.reader)

    def advance(self, d_yaw_deg: float) -> None:
        self.yaw += d_yaw_deg

    def shift(self, now: float) -> tuple[float, float]:
        #: The reader is a stage: `latest()` returns what it last READ, and
        #: `tick.py` runs it ahead of everything that asks. Ticking it here is
        #: what makes this the deployed path and not a mock of it.
        self.reader(_slot(True))
        return self.motion.shift(now)

    @property
    def applied(self) -> int:
        return self.motion.shifts - self.motion.held

    @property
    def held(self) -> int:
        return self.motion.held


def _real_motion(deg_per_s: float, dt: float) -> _RealMotion:  # noqa: ARG001
    return _RealMotion()


def phantom_panned(deg_per_s: float, *, mode: str = "today",
                   ticks: int = 400, moving: bool = False,
                   dt: float = TICK_S) -> dict[str, Any]:
    """A picture on the wall (or a real person) under a pan of `deg_per_s`.

    `mode` is `"today"` (report each tick's delta, the gate drops it) or
    `"residual"` (B.1: carry what the gate would drop). `moving=True` gives the
    face its own motion in the WORLD -- a real person walking -- on top of the
    pan, which is the half of the price that matters: a guard that stops
    validating pictures and also stops validating people is not a guard.
    """
    per_tick = px_per_tick(deg_per_s, dt)
    #: `"real"` drives `body_pose.HeadPoseMotion` ITSELF, through a PoseReader
    #: over a real `state.body_pose` row built by the brain's own writer -- so
    #: the pricing is re-measured against the module that will ship rather
    #: than against this harness's stand-in. `"residual"` is the stand-in that
    #: priced it before it existed, kept so the two can be compared.
    if mode == "real":
        motion = _real_motion(deg_per_s, dt)
    elif mode == "residual":
        motion = ResidualMotion()
    else:
        motion = PannedMotion()
    rig = Rig()
    rig.stage.tracker = T.TrackManager(motion=motion)
    here = 1200.0
    #: A real person's own movement in the world, in decoded pixels per tick.
    #: Deliberately SMALL -- a person shifting in a chair, not crossing the
    #: room -- because a guard that only passes people who stride about is
    #: priced too cheaply.
    own = 0.6 if moving else 0.0
    validated_at = None
    for i in range(1, ticks + 1):
        if i > 1:
            here += per_tick + own
            if mode == "real":
                motion.advance(deg_per_s * dt)
            else:
                motion.dx = per_tick
        rig.tick([face(here, emb=A)], dt=dt)
        if validated_at is None:
            live = rig.stage.tracker.live()
            if live and live[0].motion_validated:
                validated_at = i
    live = rig.stage.tracker.live()
    return {
        "deg_per_s": deg_per_s, "px_per_tick": round(per_tick, 4), "mode": mode,
        "moving": moving, "hz": round(1.0 / dt, 1),
        "validated": bool(live and live[0].motion_validated),
        "validated_at_tick": validated_at,
        "validated_after_s": None if validated_at is None
                             else round(validated_at * dt, 3),
        "status": str(live[0].status) if live else None,
        "shifts_applied": getattr(motion, "applied", None),
        "shifts_held": getattr(motion, "held", None),
    }


# ------------------------------------- the fork, the drift, and the guard's price


def fork(overlap_px: float = 260.0, *, ticks: int = 60,
         same_face: bool = True) -> dict[str, Any]:
    """A SECOND detection appears while the old track is still alive under it.

    A.3's largest class: the ledger held a face LIVE and minted another pid
    anyway. Here the second box is `overlap_px` to the right of the first, so
    the sweep is over how far apart two detections have to be before the
    tracker calls them two people -- and `same_face` decides whether the
    embedder agrees they are one.

    `IOU_MATCH` is the tracker's own bar, so the interesting region is around
    the box width: two boxes that overlap enough are one track.
    """
    rig = Rig()
    first = 1200.0
    #: BOTH SUBJECTS MOVE (task 113 B.3): this sweep asks whether GEOMETRY alone
    #: mints a second pid, and a still pair would answer "no" because neither is
    #: minted at all -- the fixture's own stillness rather than the question.
    for i in range(ticks // 2):
        rig.tick([face(first + DWELL_MOVE_PX_PER_TICK * i, emb=A)])
    for i in range(ticks // 2, ticks):
        drift = DWELL_MOVE_PX_PER_TICK * i
        rig.tick([face(first + drift, emb=A),
                  face(first + overlap_px + drift,
                       emb=A if same_face else drifted(A, 0.0))])
    run = rig.finish()
    live = rig.stage.tracker.live()
    return {"overlap_px": overlap_px, "same_face": same_face,
            "tracks": len(live), "pids": len(run.pids), "keys": run.n_keys,
            "people": run.n_people, "joined_by": run.joined_by()}


def drift_split(cos: float) -> dict[str, Any]:
    """Does a live pid's own face get refused at `cos`, and a new pid minted?

    The DENSE sweep: `ANON_THETA` is 0.48 but the face is matched against the
    visit's `evidence` as well as the bank, so the cosine at which a person
    stops being themselves is not the constant -- it is where the evidence
    stops carrying them, and that is what this measures rather than assumes.
    """
    rig = Rig()
    _dwell(rig, 40)
    _dwell(rig, 40, emb=drifted(A, cos))
    run = rig.finish()
    return {"cos": cos, "pids": len(run.pids), "people": run.n_people,
            "keys": run.n_keys, "joined_by": run.joined_by()}


def guard_price(*, moving: bool = False, ticks: int = 600,
                dt: float = TICK_S) -> dict[str, Any]:
    """What "mint only at `unknown_stable` or `known`" COSTS -- now measured on the
    guard itself.

    **THE GUARD IS BUILT** (task 113 B.3, Ryan 2026-09-28: "Yes."), so this no
    longer simulates it. `minted_at_s` is the mint the ledger actually performed
    with the guard in force, and `guard_would_mint_at_s` is the track first
    reaching an admitting status -- kept because the two agreeing is the check
    that the guard fires where the status says and not a tick early or late.
    A picture reaches no admitting status and is never minted; `never_minted` now
    reports the fact rather than the prediction.

    The PRE-GUARD figures are history and live in results 113: a picture minted at
    0.571 s, a slowly-moving person at 0.571 s too, and the rule's predicted cost
    was 2.571 s. What this returns is what happens now.

    `presence` is reported throughout because it must not move: admission is
    counted over detections and has nothing to do with the mint, so a guard on
    the mint must leave the room's occupancy exactly as it was.
    """
    rig = Rig()
    minted_at = guarded_at = entered_at = None
    present_every_tick = True
    here = 1200.0
    own = 0.6 if moving else 0.0
    for i in range(1, ticks + 1):
        here += own
        rig.tick([face(here, emb=A)], dt=dt)
        live = rig.stage.tracker.live()
        if minted_at is None and rig.stage.ledger.persons:
            minted_at = i
        if entered_at is None and rig.stage.people.entities:
            entered_at = i
        if guarded_at is None and live and str(live[0].status) in (
                "unknown_stable", "known"):
            guarded_at = i
        if entered_at is not None and not rig.stage.people.entities:
            present_every_tick = False
    return {
        "moving": moving,
        "minted_at_s": None if minted_at is None else round(minted_at * dt, 3),
        "guard_would_mint_at_s": None if guarded_at is None
                                 else round(guarded_at * dt, 3),
        #: The delay the guard imposes, measured against the frame floor the
        #: mint would otherwise have landed on (`MINT_FRAMES` at `dt`), because
        #: the pre-guard mint is no longer observable from inside this process.
        "delay_s": None if minted_at is None
                   else round((minted_at - P.MINT_FRAMES) * dt, 3),
        #: WHAT THE LEDGER DID, not what a rule would do: with the guard built,
        #: a face that never reaches an admitting status is never minted, and
        #: `minted_at` is None. The status-derived answer is kept beside it so a
        #: disagreement between them is visible rather than assumed away.
        "never_minted": minted_at is None,
        "never_reached_minting_status": guarded_at is None,
        "guard_fired_where_the_status_says": (minted_at is None) == (guarded_at is None),
        "entered_at_s": None if entered_at is None else round(entered_at * dt, 3),
        "presence_unchanged": present_every_tick,
    }


# ------------------------------- the pair: the hold AND the hysteresis window
#
# gx10-1 placed A.2's measured 0.43: it is rules 5's HYSTERESIS BAR,
# `theta - ANON_HYSTERESIS_OFFSET if recent else theta` (`persons.py:793`), and
# `recent` is `ANON_HYSTERESIS_WINDOW_S` **1.5 s** -- not `PROV_TTL_S`. The
# drift sweep above keeps the face in frame every tick, so `recent` is always
# true and the bar is always the lowered one, which is why 0.43 is what it
# measured.
#
# **A face returning after more than 1.5 s is judged at 0.48**, so extending the
# hold alone moves the bar not at all: `PROV_TTL_S` decides whether there is
# anything left to match against and `ANON_HYSTERESIS_WINDOW_S` decides which
# bar it is matched at. Option 2 is a PAIR of constants, and this is the sweep
# that prices them together.


# ------------------- B.4: THE LOOK-ALIKE STRANGER, which sizes the window
#
# RYAN'S TENSION, VERBATIM (2026-09-28): "hold face evidence longer yes, but
# there is a tension with responsive action when somebody who was not present
# approaches the robot."
#
# `PROV_TTL_S` decides whether a returning face has anything to match against;
# `ANON_HYSTERESIS_WINDOW_S` decides WHICH BAR it is matched at (`theta - 0.05`
# inside the window, the full `theta` outside it). A long hold with a long window
# is generous to a returning face AND to a stranger who happens to look like one
# -- and a stranger wrongly joined is not minted, not greeted, and fires no
# arrival wake. That is the responsiveness he means.
#
# So the window is NOT set to match the hold. It is sized from this table: the
# longest window at which no look-alike stranger is joined, at any distance
# inside the hold.


def stranger_joined(cos: float, away_s: float, *, window_s: float,
                    prov_ttl_s: float = 300.0) -> dict[str, Any]:
    """A DIFFERENT face arrives `away_s` after one left. Is it wrongly joined?

    The departed person dwells and goes; after `away_s` a stranger arrives whose
    embedding sits at `cos` against theirs. Correct behaviour is a SECOND pid --
    a new person, minted, with their own arrival. Wrongly joined means the
    stranger inherited the departed pid: no mint, no greeting, no arrival wake,
    which is exactly the responsiveness cost in Ryan's tension.

    Both constants are moved for the run and put back, and every row says which
    values it ran at.
    """
    old_ttl, old_window = P.PROV_TTL_S, P.ANON_HYSTERESIS_WINDOW_S
    try:
        P.PROV_TTL_S = prov_ttl_s
        P.ANON_HYSTERESIS_WINDOW_S = window_s
        rig = Rig()
        n = _dwell(rig, 40)
        for _ in range(max(0, int(round(away_s / TICK_S)))):
            rig.tick([])
            n += 1
        #: The stranger MOVES like anybody else (B.3) and is a different face.
        n = _dwell(rig, 40, emb=drifted(A, cos), from_tick=n)
        run = rig.finish()
        pids = len(run.pids)
        enters = [k for k, t in run.events if t == "person.enter"]
    finally:
        P.PROV_TTL_S, P.ANON_HYSTERESIS_WINDOW_S = old_ttl, old_window
    return {
        "cos": cos, "away_s": away_s, "hysteresis_window_s": window_s,
        "prov_ttl_s": prov_ttl_s,
        "pids": pids,
        #: ONE pid across a departure and a different face is the stranger
        #: wearing the departed person's identity.
        "stranger_joined": pids < 2,
        "enters": len(enters),
    }


def stranger_table(*, cosines=(0.43, 0.45, 0.47),
                   aways=(5.0, 30.0, 120.0, 290.0),
                   windows=(1.5, 10.0, 30.0, 60.0, 300.0),
                   prov_ttl_s: float = 300.0) -> dict[str, Any]:
    """The whole grid, and the longest window that never joins a stranger.

    The recommendation is DERIVED from the rows, not chosen beside them: the
    default is the largest window with zero joins anywhere in the table, so a
    reader can see the row that would have stopped a longer one.
    """
    rows = [stranger_joined(c, a, window_s=w, prov_ttl_s=prov_ttl_s)
            for w in windows for a in aways for c in cosines]
    clean = [w for w in windows
             if not any(r["stranger_joined"] for r in rows
                        if r["hysteresis_window_s"] == w)]
    return {
        "rows": rows,
        "windows_with_no_join": clean,
        "longest_clean_window_s": max(clean) if clean else None,
        "prov_ttl_s": prov_ttl_s,
    }


def rejoin_cos(away_s: float, *, prov_ttl_s: float | None = None,
               window_s: float | None = None, lo: float = 0.20,
               hi: float = 0.80, step: float = 0.005) -> dict[str, Any]:
    """The cosine at which a face returning after `away_s` rejoins its own pid.

    Both constants are read from the module and put back, and every row says
    which values it ran at, so no reader takes a swept row for a measurement of
    today. The search walks DOWN from `hi`: the rejoin threshold is the lowest
    cosine that still gives one pid, and stepping down finds the boundary
    rather than assuming which side of it a guess lands on.
    """
    old_ttl, old_window = P.PROV_TTL_S, P.ANON_HYSTERESIS_WINDOW_S
    ttl = old_ttl if prov_ttl_s is None else prov_ttl_s
    window = old_window if window_s is None else window_s
    found = None
    try:
        P.PROV_TTL_S = ttl
        P.ANON_HYSTERESIS_WINDOW_S = window
        cos = hi
        while cos >= lo:
            rig = Rig()
            _dwell(rig, 40)
            for _ in range(max(0, int(round(away_s / TICK_S)))):
                rig.tick([])
            _dwell(rig, 40, emb=drifted(A, cos))
            if len(rig.finish().pids) == 1:
                found = round(cos, 4)
                cos = round(cos - step, 4)
                continue
            break
    finally:
        P.PROV_TTL_S, P.ANON_HYSTERESIS_WINDOW_S = old_ttl, old_window
    return {"away_s": away_s, "prov_ttl_s": ttl, "hysteresis_window_s": window,
            "today": (ttl == old_ttl and window == old_window),
            "rejoin_at_cos": found,
            "never_rejoins": found is None}
