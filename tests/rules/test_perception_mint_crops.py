"""Task 35 Part D: the crop that shows what was minted.

WHAT THIS FILE IS FOR, AND IT IS ONE NIGHT'S FAULT. Between 07:17Z and 07:37Z
on 2026-09-13, eleven anonymous persons were minted in a room Ryan had left,
eight of them living 42.1-42.3 s, all at image bearings between 21 and 46
degrees (results 34). Asked what was there, Ryan said "no, there isn't"
anything face-like in the room and, a minute later, "possibly actually, there
are two small pieces of art that have a face on the wall." **Neither answer can
be checked against anything**, because perception keeps no frames and the only
trace the eleven left is a bearing in a table.

So the brief asks for three things and this file pins them:

    a mint writes, a resolve drops, the bound holds

and four more the building of it turned up:

    a MERGE does not drop -- the load-bearing exception (`test_a_merge_...`)
    the room's 42 s expiry does not drop -- the ledger's 14-day sweep does
    the tick pays less than a millisecond -- the brief's own stop condition
    a pid is never trusted as a path

SEEN TO FAIL FIRST (CLAUDE.md: "a check is seen to fail before it is trusted",
after task 35's replay rules R2 and R4 asserted nothing for weeks by reading
`present_duration_s` where the writer publishes `present_s`). Every assertion
here was run once against a tree that must fail it and the output is in
`bench/35/gx10-1/35d-tests-seen-to-fail.txt`: first against HEAD
(`afd4700`, which has no `perception.mint_crops` at all), then -- because a
collection error is a weak failure -- against three deliberate mutations of the
landed code, one per line of the brief:

  * the capture removed from `update_stage`  -> "a mint wrote nothing"
  * the resolve branch left without its drop -> "the crops outlived the resolve"
  * `enforce_bound` turned into a no-op      -> "the bound did not hold"

RE-SEEN TO FAIL 2026-09-24 (task 97 Part C), because the RIG of
`test_the_crop_costs_the_tick_less_than_a_millisecond` changed under those
mutations and a rig change that quietly makes an old mutation survivable is
exactly the risk. All three were re-applied to this tree and produced the same
red, test for test, as on 2026-09-13. A fourth was added, because none of the
three touches the timing assertion and its only prior seen-to-fail was the
collection error above, which this file itself calls the weak kind: with
`reduce_frame`'s fallback area-averaging instead of decimating it reads 31.362
ms p95 and goes red. A fifth found a hole the old rig had too -- a `capture`
that refuses every call would have made that timing PASS, faster than ever, on
a loop that captured nothing -- and the `captured == 60` assertion that closes
it was driven red with the writer disabled. Receipts:
`bench/97/gx10-1/97c-tests-seen-to-fail.txt`.

NO PID LITERAL IS EVER ASSERTED. `persons.py` mints with
`secrets.token_hex(3)`, so the string is not reproducible between runs (task 35
Part A's finding); what is asserted is its shape and where it went.

These run offline: no ONNX, no camera, no store socket, and nothing is written
outside `tmp_path`. One line reads the GPU -- `_box_conditions` shells out to
`nvidia-smi` for the utilisation, which is the quantity task 97 Part C found
behind the crop budget's intermittency -- and it is a READ with no CUDA
context, no GPU work, and a string saying so on every way it can fail.
"""

from __future__ import annotations

import json
import os
import resource
import subprocess
import time
from pathlib import Path
from typing import Any

import numpy as np
import pytest
from perception.align import Pose
from perception.detect_faces import Detection
from perception.faces_stage import Face, FrameFaces
from perception.gallery import Gallery, Match
from perception.people import PersonsStage
from perception.persons import TTL_S, Person, Prototype
from perception.track import UNKNOWN_STABLE_SECONDS, WINDOW_SECONDS

from perception import mint_crops as mc

TICK = 0.125
DIM = 512

#: The decoded frame's size on gx10-1 (`faces_feed.py`: "the **decoded**
#: frame's size (1920x1080 on this box)"). The small tests use a small frame
#: for speed; the cost test uses this one, because the millisecond the brief
#: puts a ceiling on is a millisecond spent on a 1920x1080 array.
DECODED = (1080, 1920)


def axis(i: int) -> np.ndarray:
    v = np.zeros(DIM, dtype=np.float32)
    v[i] = 1.0
    return v


STRANGER = axis(1)
RYAN = axis(0)


def at_cos(base: np.ndarray, target: float, *, other: int = 400) -> np.ndarray:
    """A unit vector at exactly `target` cosine from `base`
    (`test_perception_one_bank.py`'s helper, same reason)."""
    perp = axis(other)
    perp = perp - float(np.dot(perp, base)) * base
    perp /= float(np.linalg.norm(perp))
    v = target * base + float(np.sqrt(max(0.0, 1.0 - target * target))) * perp
    return (v / float(np.linalg.norm(v))).astype(np.float32)


#: Under `ANON_THETA` 0.48 against Ryan's bank, which is why it re-mints, and
#: under `ABSORB_MIN_COS` 0.6, which is why nothing is learned from it. The
#: live shape of the 06:25Z-07:45Z drift (results 34).
RYAN_DRIFTED = at_cos(RYAN, 0.42)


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
    det = Detection(
        bbox=(x, 60.0, x + 120.0, 200.0), score=0.9,
        landmarks=np.zeros((5, 2), dtype=np.float32),
        pose=Pose(yaw_ratio=0.1, eye_roll_deg=0.0),
        admitted=True, identifiable=True,
    )
    return Face(detection=det, embedding=emb,
                match=_match(label, cos) if label else None)


def a_frame(shape: tuple[int, int] = (360, 640)) -> np.ndarray:
    """A frame with structure in it, so a JPEG of it is a picture and not a
    flat grey rectangle that would compress to nothing and prove nothing."""
    rng = np.random.default_rng(35)
    frame = rng.integers(40, 210, (*shape, 3), dtype=np.uint8)
    frame[60:200, 100:220] = rng.integers(0, 255, (140, 120, 3), dtype=np.uint8)
    return frame


class _StubFaces:
    """A `FaceStage` seen through the five attributes the stages read."""

    def __init__(self, gallery: Gallery | None = None,
                 frame: np.ndarray | None = None) -> None:
        self.last = FrameFaces(fresh=False, camera="ok", age_s=float("inf"))
        self.frame = frame
        self.gallery = gallery if gallery is not None else Gallery()

    def see(self, faces) -> None:
        wh = None if self.frame is None else (int(self.frame.shape[1]),
                                             int(self.frame.shape[0]))
        self.last = FrameFaces(fresh=True, camera="ok", age_s=0.0,
                               faces=list(faces), frame_wh=wh or (1920, 1080))


def _rig(tmp_path: Path, *, gallery: Gallery | None = None,
         frame: np.ndarray | None = None, **crop_kwargs: Any):
    """A `PersonsStage` writing its crops into `tmp_path`."""
    crops = mc.MintCrops(tmp_path / "mints", **crop_kwargs)
    faces = _StubFaces(gallery, a_frame() if frame is None else frame)
    clock = [1000.0]
    stage = PersonsStage(faces, clock=lambda: clock[0], crops=crops)
    return stage, faces, clock, crops


#: TASK 113 B.3: LONG ENOUGH TO BE MINTED. The guard admits a mint only at
#: `unknown_stable` or `known`, and `unknown_stable` is `UNKNOWN_STABLE_SECONDS`
#: 3.0 s of track age away -- so the 2.0 s these fixtures used to run mints
#: nothing at all now, for anybody. Derived from the constant, not typed, so a
#: change to the floor moves these fixtures with it.
MINT_SECONDS = UNKNOWN_STABLE_SECONDS + 1.0

#: LONG ENOUGH FOR THE NAME TO WIN THE WHOLE VOTE WINDOW, which the guard made
#: longer. A `known` track is section 2's strict entry: 70 % of the votes in the
#: `WINDOW_SECONDS` window agreeing on one label. The anonymous votes from the
#: mint phase are still in that window, and the mint phase used to be 2.0 s
#: against 6.0 s of name -- 75 %, which passed. With the guard the mint phase is
#: `MINT_SECONDS`, so 6.0 s of name is only 60 % and the resolve never happened:
#: `test_a_resolve_drops_the_crops` failed on arithmetic, not on a defect.
#:
#: Past the whole window there are no anonymous votes left to outvote, which is
#: the one length that cannot be wrong the next time a floor moves.
KNOWN_SECONDS = WINDOW_SECONDS + 1.0


def _run(stage, faces, clock, frames, seconds: float, *,
         from_tick: int = 0) -> int:
    """`frames` is a list of faces, or a CALLABLE taking the tick number.

    A callable is what a moving person needs (task 113 B.3): the list form
    re-shows the same `Face` object every tick, so the bbox never changes,
    `motion_validated` never fires, and after Ryan's ruling no pid is minted --
    which is correct for a photograph and wrong for every fixture here that
    means a person about to be minted and photographed.

    RETURNS THE NEXT TICK NUMBER, and a second `_run` on the same person passes it
    back as `from_tick`. Without it the drift restarts at zero, the bbox LEAPS
    BACKWARDS between the two phases, and the tracker sees a different person --
    which is how `test_a_resolve_drops_the_crops` failed once the guard landed:
    the name attached to a new track and the original pid was never resolved.
    The same fault as the double `_dwell` in `churn_sequences.py`, in a second
    rig, which is why both helpers now thread the number instead of documenting
    the hazard.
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


def _mints(root: Path) -> list[Path]:
    return sorted(p for p in root.iterdir() if p.is_dir()) if root.exists() else []


def _flush(crops: mc.MintCrops) -> None:
    assert crops.flush(), "the crop writer did not drain inside its timeout"


# =====================================================================
# 1. A MINT WRITES
# =====================================================================


def test_a_mint_writes_the_face_crop_and_the_frame_beside_it(tmp_path: Path) -> None:
    """THE BRIEF'S FIRST LINE: "a mint writes".

    One stranger, eight embedded frames inside five seconds -- rules 5's mint
    floor -- and afterwards there is a directory named for the pid holding two
    JPEGs and the JSON that dates them. This is the whole of what the eleven
    phantoms of 2026-09-13 did not leave behind.
    """
    stage, faces, clock, crops = _rig(tmp_path)
    _n = _run(stage, faces, clock, lambda n: [moving_face(emb=STRANGER, tick_n=n)], MINT_SECONDS)
    _flush(crops)

    (pid,) = list(stage.ledger.persons)
    assert len(pid) == 6, "a pid is secrets.token_hex(3); nothing else is asserted"
    (written,) = _mints(tmp_path / "mints")
    assert written.name == pid, "the directory is the pid, which is what the path uses"
    for name in (mc.FACE_NAME, mc.FRAME_NAME, mc.META_NAME):
        assert (written / name).exists(), f"{name} was not written for {pid}"
    for name in (mc.FACE_NAME, mc.FRAME_NAME):
        blob = (written / name).read_bytes()
        assert blob[:2] == b"\xff\xd8", f"{name} is not a JPEG"
        assert 0 < len(blob) <= mc.MAX_FILE_BYTES
    assert crops.counters.written == 1 and crops.counters.captured == 1
    crops.close()


def test_the_frame_written_is_no_larger_than_the_faces_feeds_frame(tmp_path: Path) -> None:
    """The brief: "the full frame at reduced size (no larger than the faces
    feed's `frame{w,h}`)".

    The faces feed publishes the DECODED frame's size, so that bound alone is
    satisfied by any frame at all -- it is the same sentence task 33 Part C.3
    used for the console thumbnail, where the real number was
    `frame_snapshot.MAX_PX` 640. This asserts BOTH: the reduced frame is no
    larger than the feed's `frame{w,h}` AND its longest edge is at most 640,
    which is the bound that actually bites. The face crop is checked against
    its own cap and, more importantly, against being the whole frame: a "crop"
    the size of the picture shows nothing the picture does not.
    """
    frame = a_frame(DECODED)
    stage, faces, clock, crops = _rig(tmp_path, frame=frame)
    _n = _run(stage, faces, clock, lambda n: [moving_face(emb=STRANGER, tick_n=n)], MINT_SECONDS)
    _flush(crops)
    (written,) = _mints(tmp_path / "mints")

    feed_w, feed_h = faces.last.frame_wh
    assert (feed_w, feed_h) == (1920, 1080)
    fw, fh = _jpeg_size((written / mc.FRAME_NAME).read_bytes())
    assert fw <= feed_w and fh <= feed_h, "the archived frame is larger than the feed's"
    assert max(fw, fh) <= mc.MAX_PX, f"{fw}x{fh} is over the {mc.MAX_PX} px edge"
    cw, ch = _jpeg_size((written / mc.FACE_NAME).read_bytes())
    assert max(cw, ch) <= mc.FACE_MAX_PX
    assert cw < fw and ch < fh, "the face crop is the whole frame"
    crops.close()


def test_mint_json_carries_what_tells_a_photograph_from_a_person(tmp_path: Path) -> None:
    """The caption, and why these fields and not others.

    A picture on a wall and a person standing still look identical to this
    slice (task 35's own "Out of scope": "until Phase 5 perception cannot tell
    a picture from a person standing still and does not pretend to"). What
    `mint.json` can do is carry the numbers someone comparing crops across
    mints would otherwise have to join by hand -- the bearing that put all
    eleven phantoms between 21 and 46 degrees, the detector's confidence, the
    yaw ratio that never moves for a face on a wall, and the track the faces
    feed knew it by.
    """
    stage, faces, clock, crops = _rig(tmp_path, frame=a_frame(DECODED))
    _n = _run(stage, faces, clock, lambda n: [moving_face(emb=STRANGER, tick_n=n)], MINT_SECONDS)
    _flush(crops)
    (written,) = _mints(tmp_path / "mints")
    meta = json.loads((written / mc.META_NAME).read_text())

    (pid,) = list(stage.ledger.persons)
    assert meta["pid"] == pid
    assert meta["frame_wh"] == [1920, 1080]
    #: THE BBOX IS THE ONE AT THE MINT TICK, not the one the visit started at.
    #: It used to be asserted as a literal `[100, 60, 220, 200]`, which was the
    #: starting box because the fixture never moved; after task 113 B.3 the face
    #: has to move to be minted at all, so the literal was asserting that the
    #: guard had not fired. The SHAPE is what this test is about -- the row
    #: carries the box the crop came from -- so the shape is what it asserts, and
    #: the position is asserted to have advanced rather than to be a number.
    x0, y0, x1, y1 = meta["bbox"]
    assert [x1 - x0, y1 - y0] == [120.0, 140.0], meta["bbox"]
    assert [y0, y1] == [60.0, 200.0], "the box drifted in y, which nothing does"
    assert x0 > 100.0, "the minted face never moved, so the guard could not have"
    # The crop box is the detector's box padded by `FACE_PAD` and clamped.
    assert meta["crop_box"][0] < meta["bbox"][0] and meta["crop_box"][2] > meta["bbox"][2]
    # The bearing of a box centred at x=160 in a 1920-wide frame is well to the
    # left of the optical axis; the eleven phantoms were all between 21 and 46
    # degrees, which is the number this field exists to make comparable.
    assert meta["bearing_deg"] < 0
    assert meta["track_id"] and isinstance(meta["track_id"], str)
    assert meta["score"] == pytest.approx(0.9)
    assert meta["yaw_ratio"] == pytest.approx(0.1)
    assert meta["status"] and meta["label"] is None
    assert meta["detections_in_window"] >= 8, "the mint floor's own evidence"
    assert meta["at"] > 0 and meta["bytes"] > 0
    crops.close()


def test_a_pid_that_is_not_a_path_segment_never_becomes_a_path(tmp_path: Path) -> None:
    """The pid is the only caller-supplied part of the path and this module
    deletes directories. `safe_pid` is checked before any join, in both the
    writer and the console route."""
    assert mc.safe_pid("cda8c2") and mc.safe_pid("450ed9")
    for bad in ("../../etc", "a/b", "", "." * 40, "a b", None, 7):
        assert not mc.safe_pid(bad), f"{bad!r} was accepted as a path segment"
    crops = mc.MintCrops(tmp_path / "mints")
    assert crops.capture("../escape", a_frame(), (10, 10, 50, 50)) is False
    assert crops.drop("../escape", "resolved") is False
    assert not (tmp_path / "mints").exists()
    assert crops.counters.skipped_bad_pid == 2
    crops.close()


# =====================================================================
# 2. A RESOLVE DROPS -- AND A MERGE DOES NOT
# =====================================================================


def test_a_resolve_drops_the_crops(tmp_path: Path) -> None:
    """THE BRIEF'S SECOND LINE: "a resolve drops".

    The sequence is the deployed one and not a contrivance: a stranger is
    minted anonymously (and gets a crop), somebody then enrols them -- which is
    the only way `entities.face_person_id` comes to sit on a row that carries a
    LABEL, since perception writes the pid only on `anon:<pid>`
    (`persons_store.py:497`) and a label only on `id:<name>` (`room.py:833`) --
    and on the next tick the tick sees the gallery naming this pid's track and
    deletes the pictures. We know who it was; a face photograph of a named
    member of the household does not sit in an archive for nothing.
    """
    stage, faces, clock, crops = _rig(tmp_path)
    _n = _run(stage, faces, clock, lambda n: [moving_face(emb=RYAN, tick_n=n)], MINT_SECONDS)
    _flush(crops)
    (pid,) = list(stage.ledger.persons)
    assert _mints(tmp_path / "mints"), "nothing was written to be dropped"

    # The enrolment: the store now says `id:Ryan.face_person_id` is this pid,
    # and the vote names the track. This is `gallery.pid_for("Ryan") == pid`.
    faces.gallery = Gallery(people={"id:Ryan": [RYAN]}, labels={"id:Ryan": "Ryan"},
                            pids={"id:Ryan": pid})
    # Six seconds, because a `known` track is section 2's strict entry -- 2.0 s
    # of 70 %-agreeing votes at mean cosine >= 0.40 -- and the anonymous votes
    # from the mint above are still inside the vote window for the first few
    # seconds after the name arrives. Nothing about the crop is allowed to
    # happen before the tracker is sure who this is.
    _n = _run(stage, faces, clock,
              lambda n: [moving_face(emb=RYAN, label="Ryan", tick_n=n)],
              KNOWN_SECONDS, from_tick=_n)
    _flush(crops)

    assert _mints(tmp_path / "mints") == [], "the crops outlived the resolve"
    assert crops.counters.dropped_resolved >= 1
    assert crops.counters.dropped_expired == 0
    crops.close()


def test_a_merge_does_not_drop_the_crops(tmp_path: Path) -> None:
    """THE LOAD-BEARING EXCEPTION, and the reason Part D is not simply "drop
    when the pid stops being anonymous".

    Part C retires a re-minted pid into a labelled person's canonical bank on
    every tick, and the trigger is the gallery's vote: `MATCH_THRESHOLD` 0.4 on
    a top-3 mean. That vote can be wrong about a picture on a wall -- Part C
    found `bc079e` and `d7c99f` had each "resolved to Ryan" while clearing
    nothing at the absorb bar (best 0.499 and 0.468) and called them borderline
    ghost-matches. If a merge dropped the crops, a ghost-match would delete the
    only picture of the thing it was wrong about, in exactly the case Part D
    exists to catch. So the merge retires the pid, absorbs or refuses its
    prototypes, and LEAVES THE PICTURES, which the ring reclaims later.
    """
    gallery = Gallery(people={"id:Ryan": [RYAN]}, labels={"id:Ryan": "Ryan"},
                      pids={"id:Ryan": "450ed9"})
    stage, faces, clock, crops = _rig(tmp_path, gallery=gallery)
    # Ryan's canonical bank, already in the ledger under the pid the store
    # points at -- so the re-mint below is a SECOND bank for one face.
    stage.ledger.persons["450ed9"] = Person(
        pid="450ed9", prototypes=[Prototype(bucket=(0, 0, 0), vector=RYAN, ts=0.0)],
        first_seen=900.0, last_seen=900.0, visit_start=900.0, observations=50,
        wake_fired=True, banked_at=900.0)

    _run(stage, faces, clock, 
        lambda n: [moving_face(emb=RYAN_DRIFTED, label="Ryan", tick_n=n)], 4.0)
    _flush(crops)

    assert list(stage.ledger.persons) == ["450ed9"], "Part C's merge did not run"
    (retired,) = list(stage.ledger.merged)
    assert retired != "450ed9" and len(retired) == 6
    kept = _mints(tmp_path / "mints")
    assert [p.name for p in kept] == [retired], (
        "the merge deleted the crops of the pid it retired; a ghost-match would "
        "then delete the only picture of the thing it was wrong about")
    assert crops.counters.kept_merged >= 1
    # The drop that DID fire is the other half of the same rule, and naming it
    # is the point: after the merge the track carries the canonical pid, which
    # a labelled row's `face_person_id` points at, so the tick asks for THAT
    # pid's crops to go. It has none. The retired pid's are untouched.
    assert crops.dropped_pids == ["450ed9"]
    assert crops.counters.dropped_resolved == 1, (
        "the drop is asked for on every tick a named person is in frame and "
        "must be idempotent, or eight rmtree jobs a second push a real mint's "
        "crop out of the queue")
    crops.close()


def test_the_rooms_42_second_expiry_does_not_drop_the_crops(tmp_path: Path) -> None:
    """"Dropped ... when its row expires" is the LEDGER's row, not the roster's.

    The eleven phantoms died at `PERSON_TTL_S` 30 + `PERSON_LEAVE_HOLD_S` 12 =
    42 s, which is the room model's presence expiry. A crop deleted 42 s after
    it was taken would have been gone hours before anyone was awake to look at
    it -- which would leave Part D writing files nobody can ever see, the exact
    failure it exists to end. The picture outlives the visit.
    """
    stage, faces, clock, crops = _rig(tmp_path)
    _n = _run(stage, faces, clock, lambda n: [moving_face(emb=STRANGER, tick_n=n)], MINT_SECONDS)
    _flush(crops)
    (before,) = _mints(tmp_path / "mints")

    # Ninety seconds of an empty room: past the 42 s the phantoms lived, past
    # the leave hold, and the roster is empty.
    _run(stage, faces, clock, [], 90.0)
    _flush(crops)
    assert stage.people.entities == {}, "the room model did not let the person go"
    assert _mints(tmp_path / "mints") == [before], (
        "the room's 42 s presence expiry deleted the crop")
    assert crops.counters.dropped == 0
    crops.close()


def test_an_expired_ledger_row_drops_its_crops(tmp_path: Path) -> None:
    """The third event: `AnonLedger.consolidate`'s 14-day sweep (rules 5,
    "Consolidate and decay": "drop persons unseen 14 days").

    When the row is gone nothing can ever name the crop again -- `Person`'s own
    docstring says the row "survives for the 14-day sweep and for Part D's
    crop", and this is the other end of that sentence.
    """
    stage, faces, clock, crops = _rig(tmp_path)
    _n = _run(stage, faces, clock, lambda n: [moving_face(emb=STRANGER, tick_n=n)], MINT_SECONDS)
    _flush(crops)
    (pid,) = list(stage.ledger.persons)
    assert _mints(tmp_path / "mints")

    # Fourteen days and a minute later, on the next consolidate pass.
    clock[0] += TTL_S + 60.0
    faces.see([])
    stage.assign_stage(None)
    stage.update_stage(None)
    _flush(crops)

    assert pid not in stage.ledger.persons, "the 14-day sweep did not run"
    assert stage.ledger.expirations == 1
    assert _mints(tmp_path / "mints") == [], "the row went and the pictures stayed"
    assert crops.counters.dropped_expired == 1
    assert crops.counters.dropped_resolved == 0
    crops.close()


# =====================================================================
# 3. THE BOUND HOLDS
# =====================================================================


def _tree(root: Path, n: int, *, size: int = 1000) -> list[str]:
    """`n` mint directories, oldest first, one second apart."""
    names = []
    for i in range(n):
        pid = f"{i:06x}"
        (root / pid).mkdir(parents=True)
        (root / pid / mc.FACE_NAME).write_bytes(b"x" * size)
        stamp = 1_000_000 + i
        os.utime(root / pid, (stamp, stamp))
        names.append(pid)
    return names


def test_the_bound_holds_on_the_count_and_the_oldest_is_what_goes(tmp_path: Path) -> None:
    """THE BRIEF'S THIRD LINE: "the bound holds", and WHICH WAY it fails.

    The failure mode is chosen, not discovered: at the bound the OLDEST mint
    directory is deleted, oldest first, until the bound holds again -- a ring.
    The alternative, refusing to write once the tree is full, fails silently in
    exactly the case this part was built for (a mint storm is when the archive
    fills AND when there is most to look at), which is the fault of 2026-09-11
    in a new place. What the ring costs is asserted here too: the oldest
    evidence is gone, and it is gone in order.
    """
    root = tmp_path / "mints"
    names = _tree(root, 12)
    evicted = mc.enforce_bound(root, max_mints=5, max_total_bytes=10**9)

    assert sorted(evicted) == sorted(names[:7]), "the ring did not evict oldest-first"
    survivors = [p.name for p in _mints(root)]
    assert survivors == names[7:], "the bound did not hold"
    assert len(survivors) == 5


def test_the_bound_holds_on_the_bytes(tmp_path: Path) -> None:
    """The second bound, and it is not decoration: 256 mints of a pathological
    frame would be 100 MB, so the count alone does not bound the disk. Both are
    checked on every write and either one evicts."""
    root = tmp_path / "mints"
    _tree(root, 10, size=1000)
    mc.enforce_bound(root, max_mints=10_000, max_total_bytes=4_500)
    survivors = _mints(root)
    assert len(survivors) == 4, [p.name for p in survivors]
    assert sum(mc.dir_bytes(p) for p in survivors) <= 4_500


def test_the_writer_holds_its_own_bound_over_real_mints(tmp_path: Path) -> None:
    """The same bound through the writer, because `enforce_bound` being right
    and being CALLED are two different facts (task 34's `pcm_sec`: a checker
    that reads a key the writer does not use passes for ever)."""
    crops = mc.MintCrops(tmp_path / "mints", max_mints=3)
    frame = a_frame()
    for i in range(6):
        assert crops.capture(f"{i:06x}", frame, (100, 60, 220, 200))
        _flush(crops)
    kept = [p.name for p in _mints(tmp_path / "mints")]
    assert kept == ["000003", "000004", "000005"], kept
    assert crops.counters.written == 6
    assert crops.counters.evicted == 3
    assert crops.describe()["bound"]["at_the_bound"].startswith(
        "the oldest mint directory is deleted")
    crops.close()


def test_a_full_queue_drops_the_crop_and_never_blocks_the_tick(tmp_path: Path) -> None:
    """The third bound: a mint storm must not grow memory and must not stall a
    tick on a disk. A full queue drops the crop and counts it.

    Driven with a writer whose worker is not running, which is the shape of a
    wedged disk from the tick's side: the queue fills, and the ninth capture
    returns False in microseconds rather than waiting.
    """
    crops = mc.MintCrops(tmp_path / "mints", queue_max=2)
    crops._closed = True                      # the worker will never start
    crops._closed = False                     # ...but `capture` may still queue
    crops._ensure_thread = lambda: None       # type: ignore[method-assign]
    frame = a_frame()
    assert crops.capture("000001", frame, (100, 60, 220, 200))
    assert crops.capture("000002", frame, (100, 60, 220, 200))
    t0 = time.perf_counter()
    assert crops.capture("000003", frame, (100, 60, 220, 200)) is False
    assert (time.perf_counter() - t0) < 0.05, "a full queue blocked the caller"
    assert crops.counters.queue_full == 1
    assert crops.counters.captured == 2


# =====================================================================
# 4. WHAT IT COSTS THE TICK
# =====================================================================


def _memcpy_gbps(mb: int = 16, reps: int = 3) -> float:
    """DRAM bandwidth from PRE-FAULTED buffers, in GB/s. About 2 ms, stdlib
    only, and it touches no GPU.

    Two `bytearray`s are allocated (which faults every page in, since
    `bytearray(n)` zeroes) and copied once to warm the path, so the timed
    copies measure DRAM traffic and NOT the kernel zeroing fresh anonymous
    pages -- the two are different quantities and this instrument exists to
    separate them. Measured on gx10-1 2026-09-24 (task 97 Part C): 28 to 41
    GB/s with the engine quiet, 5 to 15 GB/s while it decodes hard.
    """
    n = int(mb) << 20
    src, dst = bytearray(n), bytearray(n)
    view_src, view_dst = memoryview(src), memoryview(dst)
    view_dst[:] = view_src                            # warm, outside the clock
    t0 = time.perf_counter()
    for _ in range(int(reps)):
        view_dst[:] = view_src
    dt = time.perf_counter() - t0
    return (reps * n) / dt / 1e9 if dt > 0 else float("nan")


def _gpu_utilisation() -> str:
    """`nvidia-smi utilization.gpu` and the power draw, as a string.

    A READ, not a load: no CUDA context, no GPU work, nothing imported. The
    tests run offline by contract (this file's header), so every way this can
    fail -- no driver, no binary, a hung query -- returns a string that says
    so and the reading carries that instead.

    THE POWER DRAW IS HERE BECAUSE `utilization.gpu` ALONE DOES NOT
    DISCRIMINATE. Measured 2026-09-24: it read 91 to 96 percent both while the
    engine decoded hard (50 to 58 W, memcpy 7 to 12 GB/s) and while it
    coasted (18 to 21 W, memcpy 28 to 41 GB/s), and it is the bandwidth the
    crop's tail follows. `utilization.gpu` is "some kernel was resident", not
    "the memory system is busy".
    """
    try:
        done = subprocess.run(
            ["nvidia-smi", "--query-gpu=utilization.gpu,power.draw",
             "--format=csv,noheader,nounits"],
            capture_output=True, text=True, timeout=5, check=True)
    except (OSError, subprocess.SubprocessError):     # no driver, no binary
        return "gpu unavailable"
    try:
        util, power = (v.strip() for v in done.stdout.strip().split(",", 1))
    except ValueError:                                # pragma: no cover
        return f"gpu {done.stdout.strip()!r}"
    return f"gpu {util} % / {power} W"


def _box_conditions() -> str:
    """What the box was doing, for the reading below to carry.

    A wall-clock budget is a measurement of the code AND of the machine, so the
    machine goes in the record beside the number rather than in prose about it
    (CLAUDE.md: the condition under which a number holds goes into the data
    beside it, where a reader of one row can see it).

    REBUILT 2026-09-24 (task 97 Part C) BECAUSE THE FIRST VERSION RECORDED THE
    TWO QUANTITIES THAT READ CLEAN THROUGH EVERY FAILURE. gx10-1 is one
    121 GiB unified pool with no separate VRAM, so the engine's decode takes
    the DRAM bandwidth from the CPU: CPU work touching fresh anonymous memory
    runs up to 3x slower while the GPU decodes. `/proc/pressure/cpu`, the load
    average, `/proc/pressure/memory` and `/proc/pressure/io` all read unchanged
    through it -- the memory and io files sit at 0.00 with every reclaim
    counter at zero, so they are not the better instrument either. So:

      * `memcpy` is the instrument that MOVES. 28 to 41 GB/s quiet, 5 to 15
        GB/s under decode. On the OLD retained rig, fired inside the engine's
        own decode bursts, this budget was crossed 5 times in 10; on the
        drained rig below, 0 times in 50 windows chosen for low bandwidth,
        worst p95 1.963 ms (`bench/97/gx10-1/97c-measurements.txt`).
      * `gpu` is the cause, read straight from the driver -- with its power
        draw, because the utilisation percentage alone does not discriminate
        (see `_gpu_utilisation`).
      * `psi` and `load` STAY, as a DECLARED NEGATIVE CONTROL. They are
        evidence precisely because they do not move: a failing reading that
        shows them clean is what rules load out, and ruling load out is why
        the xfail below was reversed and stays reversed. They are kept as the
        control, never read as the better instrument.

    None of the four is asserted on. See the note at the assertion for why a
    threshold on any of them -- load, pressure, bandwidth or GPU -- retires
    the signal the same way.
    """
    try:
        with open("/proc/pressure/cpu") as fh:
            psi = fh.readline().strip()
    except OSError:                                   # not Linux, or no PSI
        psi = "pressure unavailable"
    try:
        load = " ".join(f"{v:.2f}" for v in os.getloadavg())
    except OSError:                                   # pragma: no cover
        load = "load unavailable"
    return (f"[{psi}; load {load}; memcpy {_memcpy_gbps():.1f} GB/s; "
            f"{_gpu_utilisation()}]")


def test_the_crop_costs_the_tick_less_than_a_millisecond(tmp_path: Path) -> None:
    """THE BRIEF'S STOP CONDITION, as an assertion: "if writing a crop costs
    the tick more than a millisecond at p95, say so and stop".

    The tick's budget is 97 ms p50 for eight stages and Part D is the cheapest
    thing in it to drop, so the encode (~0.6 ms for a 640x360 JPEG) and the
    write (to a disk that is 94 % full) happen on a worker thread and the TICK
    pays two array copies on a 1920x1080 frame. This measures exactly what the
    tick pays -- `MintCrops.capture` up to the `put` -- at p95 over 60 mints.

    THE RIG DRAINS, BECAUSE THE ROBOT DRAINS (2026-09-24, task 97 Part C).
    The worker thread is stubbed out so nothing touches a disk inside the
    clock, and until today the jobs it never collected stayed on the queue:
    all 60 crops alive at once, so every iteration faulted brand-new
    anonymous pages and the KERNEL ZEROING THEM was what the clock measured.
    Measured both ways on this box 2026-09-24: **279 minor faults per capture
    retained against 4.4 drained**, p95 0.93-0.96 ms against 0.57-0.65 ms with
    the engine quiet, and -- fired inside the engine's own decode bursts --
    5 crossings of this ceiling in 10 retained against 0 in 50 drained
    (`bench/97/gx10-1/97c-measurements.txt`). In production `_run` pops each
    job and the arrays are freed, so the allocator hands the same buffers back
    on the next mint and no page is fresh. The `get_nowait()` below is OUTSIDE
    the timed region and is the whole of the difference: it makes this measure
    `capture` on the robot's heap instead of on a heap no tick ever has.

    IT IS NOT A TOLERANCE. The ceiling did not move, and the claim that a
    `reduce_frame` regression still fails this was DRIVEN rather than
    asserted: with the no-cv2 fallback area-averaging instead of decimating
    (the "better downscale" `reduce_frame`'s own docstring declined to pay
    for) this read p95 31.362 ms and went red, receipt in
    `bench/97/gx10-1/97c-tests-seen-to-fail.txt` as mutation 97C-4. The
    sensitivity that buys is about 3.5x on the numpy path (0.57 ms measured
    against a 2.0 ms ceiling) and it is a BUDGET guard, not a correctness one:
    the same file records `reduce_frame` returning `bgr.copy()` -- the frame
    not reduced at all -- reading FOUR TIMES FASTER, because a contiguous
    6.2 MB memcpy beats a strided gather of a ninth the bytes. What catches
    that one is `test_the_frame_written_is_no_larger_than_the_faces_feeds_frame`.
    """
    box = _box_conditions()
    crops = mc.MintCrops(tmp_path / "mints", queue_max=10**6)
    crops._ensure_thread = lambda: None       # type: ignore[method-assign]
    frame = a_frame(DECODED)
    samples = []
    usage_before = resource.getrusage(resource.RUSAGE_SELF)
    for i in range(60):
        t0 = time.perf_counter()
        queued = crops.capture(f"{i:06x}", frame, (820, 380, 1020, 640))
        samples.append((time.perf_counter() - t0) * 1000.0)
        if queued:                            # the drain, off the clock
            crops._queue.get_nowait()
    usage_after = resource.getrusage(resource.RUSAGE_SELF)
    # AND THE LOOP DID THE WORK. `capture` counts every refusal and raises
    # nothing, so a regression that made it refuse (a bad box, a pid it will
    # not take, `PERCEPTION_MINT_CROPS=0`) would leave this timing 60 early returns
    # at a few microseconds each and PASS -- faster than ever, on a rig that
    # captured nothing. The old retained rig had the same hole. The drain is
    # conditional above so that this line, and not a bare `queue.Empty` from
    # inside the loop, is what a reader sees.
    assert crops.counters.captured == 60, (
        f"only {crops.counters.captured} of 60 captures were queued, so the "
        f"timing above measured refusals, not crops: {crops.counters}")
    user_ms = (usage_after.ru_utime - usage_before.ru_utime) * 1000.0 / 60.0
    sys_ms = (usage_after.ru_stime - usage_before.ru_stime) * 1000.0 / 60.0
    faults = (usage_after.ru_minflt - usage_before.ru_minflt) / 60.0
    samples.sort()
    p95 = samples[int(0.95 * len(samples))]
    p50 = samples[len(samples) // 2]
    # TWO CEILINGS, BECAUSE THERE ARE TWO PATHS AND ONLY ONE OF THEM IS THE
    # ROBOT'S. The deployed unit runs with `opencv-python-headless` in its
    # overlay (`deploy/perception.service`), where the frame is reduced by
    # `cv2.resize` and the whole capture measures 0.326 ms p50 / 0.363 ms p95
    # on a 1920x1080 frame (`bench/35/gx10-1/35d-crop-cost.json`). The venv the
    # tests run in has no cv2 -- it is the brain's, and CLAUDE.md forbids
    # `uv sync --all-extras` on a box serving the brain -- so here the numpy
    # stride fallback runs instead, at 0.88 / 1.02 ms. Asserting the deployed
    # ceiling against the fallback would fail for a reason that is not about
    # the robot; asserting the fallback's ceiling everywhere would let the
    # deployed path regress by a factor of five unnoticed. So each path is
    # asserted against its own number and the branch says which ran.
    try:
        import cv2  # noqa: F401
        deployed = True
    except ImportError:
        deployed = False
    ceiling = 1.0 if deployed else 2.0
    # 2026-09-24: RECORDED ON EVERY RUN, PASS OR FAIL, AND THE CAUSE IS NOW
    # ESTABLISHED (task 97 Part C). This test failed three times in fifteen
    # minutes on 2026-09-24 (01:17, 01:22, 01:30Z) with clean whole-tree runs
    # either side, and the suite was never involved: run SOLO it failed 14 of
    # 14 while the GPU decoded at 96 percent, and the six earlier solo greens
    # that read as "it passes alone" had been taken on an idle GPU.
    #
    # THE MECHANISM. gx10-1 is one 121 GiB unified pool with no separate VRAM,
    # so `VLLM::Worker` decoding starves CPU memory traffic. Under the old
    # retained rig `capture` took 279 minor page faults; the 6.2 MB frame
    # stays in cache, so the copies are not the bandwidth-bound part -- what
    # is, is the KERNEL ZEROING about 1.1 MB of fresh anonymous pages per
    # capture, pure DRAM write traffic, and it lands in SYSTEM time. Measured
    # here: retained 0.25-0.90 ms/capture of system time, drained 0.00-0.05.
    # The Part C investigation's wider sweep put crop p95 over this ceiling
    # 0 times in 98 windows above 25 GB/s of CPU bandwidth and 22 times in 70
    # below 22 GB/s. `/proc/pressure/{cpu,memory,io}`, the load average and
    # `free` read clean through every one of them -- which is why they are
    # still printed above, as the negative control.
    #
    # WHAT DID NOT HAPPEN: the assertion was not weakened. The xfail above a
    # load threshold was ruled and then REVERSED, and it stays reversed. Load
    # is now positively measured NOT to be the driver, so a load threshold
    # would be the qualifier-that-cannot-fail; and a bandwidth or GPU
    # threshold, now that the driver IS known, would retire the signal exactly
    # the same way -- it would excuse the failure on the ground that the box
    # was busy, which is the reading, not the licence. What changed is the
    # RIG (see the docstring): it now drains as production drains, so what is
    # timed is what the tick pays on the robot's heap. The margin under the
    # ceiling is measured, not chosen: with the engine quiet, p50 0.551-0.616
    # and p95 0.567-0.653 ms over 20 consecutive runs; through pytest with the
    # GPU at 94 percent and the memcpy at 10-12 GB/s, p95 0.617-0.686 ms.
    # IT IS NOT FLAT, and this is the number to watch: in the tightest
    # bandwidth windows found (memcpy 7-11 GB/s) the drained rig's p95 reached
    # 1.963 ms, 98 percent of the ceiling, with single captures over 3 ms. It
    # did not cross in 50 such windows, but a future failure here is more
    # likely to be that tail than a regression, and the reading now prints the
    # bandwidth that tells them apart.
    reading = (f"crop cost: p95 {p95:.3f} ms, p50 {p50:.3f} ms, "
               f"{'cv2' if deployed else 'numpy'} path, ceiling {ceiling} ms; "
               f"per capture {user_ms:.3f} ms user / {sys_ms:.3f} ms sys / "
               f"{faults:.1f} minor faults; "
               f"box at start {box}, at end {_box_conditions()}")
    print(reading)
    assert p95 < ceiling, (
        f"the tick pays {p95:.3f} ms p95 for a crop ({'cv2' if deployed else 'numpy'} "
        f"path, ceiling {ceiling} ms, the brief's stop condition is 1 ms on the "
        f"deployed path); p50 {p50:.3f} ms. {reading}")
    # And the deployed path is the cv2 one by construction, not by luck: this
    # is the line that would have to change if `reduce_frame` ever stopped
    # preferring it.
    assert "cv2" in mc.reduce_frame.__doc__


def test_the_writer_is_off_when_the_env_says_so() -> None:
    """One env name, read the way `frame_snapshot` reads its own, and ON by
    default -- the difference from the thumbnail is deliberate and is in
    `mint_crops.ENABLE_ENV`'s own note."""
    assert mc.enabled_from_env({}) is True
    assert mc.enabled_from_env({"PERCEPTION_MINT_CROPS": "0"}) is False
    assert mc.enabled_from_env({"PERCEPTION_MINT_CROPS": "off"}) is False
    assert mc.crops_dir_from_env({}).endswith("bench-archive/perception/mints")
    assert "bench/" not in mc.crops_dir_from_env({}), (
        "CLAUDE.md: nothing like this goes under bench/")
    assert mc.crops_dir_from_env({"PERCEPTION_MINT_CROPS_DIR": "/tmp/x"}) == "/tmp/x"


def test_a_stage_with_no_crop_writer_writes_nothing(tmp_path: Path) -> None:
    """Every existing caller passes no `crops` -- a replay (forced off in
    `build_stages`), a test, a smoke run -- and must behave exactly as it did
    before Part D."""
    faces = _StubFaces(None, a_frame())
    clock = [1000.0]
    stage = PersonsStage(faces, clock=lambda: clock[0])
    _run(stage, faces, clock, lambda n: [moving_face(emb=STRANGER, tick_n=n)], MINT_SECONDS)
    assert len(stage.ledger.persons) == 1
    assert list(tmp_path.iterdir()) == []
    assert stage.describe()["mint_crops"]["enabled"] is False


# =====================================================================
# 5. THE CONSOLE END: bearer gated like the thumbnail
# =====================================================================


def _jpeg_size(blob: bytes) -> tuple[int, int]:
    from brain.console.api import jpeg_size

    size = jpeg_size(blob)
    assert size is not None, "not a JPEG"
    return size


TOKEN = "console-token-for-the-tests"


@pytest.fixture
def crop_client(tmp_path: Path):
    """The brain's console mounted over a real store, pointed at `tmp_path`."""
    from brain.console import mount_console
    from brain.store import Store
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    app = FastAPI()
    with Store.open(tmp_path / "hexapod.db") as store:
        store.day_boundary(writer="test", session_id="reachy")
        api = mount_console(app, store=store, token=TOKEN,
                            mint_crops_dir=tmp_path / "mints",
                            serve_static=False, seed_knobs=False)
        assert api is not None
        app.state.console = api
        with TestClient(app) as client:
            yield client, store, tmp_path / "mints"


def _write_a_crop(root: Path, pid: str) -> None:
    crops = mc.MintCrops(root)
    # `meta` is what `PersonsStage._mint_meta` builds on the tick; the two
    # fields the route turns into headers are here so the caption is asserted.
    assert crops.capture(pid, a_frame(DECODED), (820, 380, 1020, 640),
                         meta={"bearing_deg": 21.4, "track_id": "t1"})
    assert crops.flush()
    crops.close()


def auth() -> dict[str, str]:
    return {"Authorization": f"Bearer {TOKEN}"}


def test_the_crop_route_authorises_before_it_touches_the_file(crop_client) -> None:
    """"Bearer gated like the thumbnail" (task 33 Part C: `api.authorize`
    before the file is touched).

    The assertion is not only that an unauthorised request is refused, but that
    it is refused IDENTICALLY for a pid that has a crop and one that does not:
    a 404-versus-401 difference would let anyone without the token probe which
    pids the robot has pictures of.
    """
    client, _store, root = crop_client
    _write_a_crop(root, "cda8c2")
    exists = client.get("/api/perception/mint-crop?pid=cda8c2")
    missing = client.get("/api/perception/mint-crop?pid=ffffff")
    assert exists.status_code == 401 and missing.status_code == 401
    assert exists.json() == missing.json()
    assert "CONSOLE_TOKEN" in exists.json()["error"]["message"]


def test_the_crop_is_served_with_its_caption(crop_client) -> None:
    client, _store, root = crop_client
    _write_a_crop(root, "cda8c2")
    r = client.get("/api/perception/mint-crop?pid=cda8c2", headers=auth())
    assert r.status_code == 200, r.text
    assert r.headers["content-type"] == "image/jpeg"
    assert r.content[:2] == b"\xff\xd8"
    assert r.headers["X-Crop-Which"] == "face"
    assert float(r.headers["X-Crop-Minted-At"]) > 0
    assert float(r.headers["X-Crop-Bearing-Deg"]) > 0    # right of the axis
    w, h = (int(v) for v in r.headers["X-Crop-Size"].split("x"))
    assert max(w, h) <= mc.FACE_MAX_PX

    whole = client.get("/api/perception/mint-crop?pid=cda8c2&which=frame",
                       headers=auth())
    assert whole.status_code == 200
    fw, fh = (int(v) for v in whole.headers["X-Crop-Size"].split("x"))
    assert max(fw, fh) <= mc.MAX_PX and fw > w


def test_a_pid_with_no_crop_is_404_and_says_the_four_reasons(crop_client) -> None:
    client, _store, _root = crop_client
    r = client.get("/api/perception/mint-crop?pid=ffffff", headers=auth())
    assert r.status_code == 404
    why = r.json()["error"]["detail"]["why"]
    assert "resolved" in why and "expired" in why and "evicted" in why


def test_a_pid_that_is_not_a_pid_is_422_and_never_a_path(crop_client) -> None:
    client, _store, _root = crop_client
    for pid in ("../../etc/passwd", "a b", ""):
        r = client.get("/api/perception/mint-crop", params={"pid": pid},
                       headers=auth())
        assert r.status_code == 422, (pid, r.text)
    assert client.get("/api/perception/mint-crop?pid=cda8c2&which=iris",
                      headers=auth()).status_code == 422


def test_a_named_persons_pid_is_refused_even_if_the_file_is_there(crop_client) -> None:
    """The drop rule, checked at the reading end as well as the writing one.

    Perception deletes a pid's crops when an enrolment resolves it. If that
    delete failed, raced, or the file predates the rule, this route must not
    hand out a photograph of somebody the store can name -- `frame_snapshot`'s
    own argument: "a bound only the producer checks is a bound nobody checks".
    """
    client, store, root = crop_client
    _write_a_crop(root, "450ed9")
    assert client.get("/api/perception/mint-crop?pid=450ed9",
                      headers=auth()).status_code == 200
    store.set("entities", "id:Ryan",
              {"kind": "person", "label": "Ryan", "face_person_id": "450ed9",
               "enrolled_by": "conversation"}, writer="test")
    r = client.get("/api/perception/mint-crop?pid=450ed9", headers=auth())
    assert r.status_code == 403, r.text
    assert r.json()["error"]["detail"]["label"] == "Ryan"
    # And the anonymous row for the same pid does not by itself name anybody:
    # every minted pid has one of those (`persons_store.py:497`).
    store.set("entities", "anon:cda8c2",
              {"kind": "person", "face_person_id": "cda8c2"}, writer="test")
    _write_a_crop(root, "cda8c2")
    assert client.get("/api/perception/mint-crop?pid=cda8c2",
                      headers=auth()).status_code == 200
