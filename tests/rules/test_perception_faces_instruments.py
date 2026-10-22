"""Task 241 step 4: the two instruments brief 241 asked the faces stage for.

`docs/tasks/241-five-minutes-of-no-faces-from-a-healthy-feed.md` steps 3 and 4,
against the measurements in `docs/results/241-...md` sections 3.2, 4.1 and 4.4.

WHAT THE FAULT WAS, SO THESE TESTS ARE ABOUT THE RIGHT ABSENCE. On
2026-10-19T23:06Z perception's published face list went empty for 300.4 s while
the feed decoded new ETags at 8.79-9.61 a second with `faults.dark 0` and
`faults.errors 0`; `persons.tracker.votes` froze, the 42 s `person.leave` gate
expired Ryan's roster row, and the head held Explore for 302.7 s with two of
his turns inside it. It recurred on 2026-10-20 for 240.2 s, with two more
freezes the same afternoon. The record could not say why, because
`FaceStage.describe()` published no dict named `counters` -- the one thing
`tick.stage_counters()`' walk collects -- so the stage's six counters reached
**0 of 857,606** perception rows all-time, and the only per-frame camera
instrument in the tree has written 0 rows ever.

**EVERY FIXTURE HERE IS BUILT BY CALLING THE WRITER.** Not one row in this file
is a hand-written dict shaped like the row: the assertions run over the object
`ZeroFaceLatch` / `EmbedDivergence` actually appended, captured off a sink. A
reader's test whose fixture and whose code share an invented spelling is green
and inert, and this project has eleven recorded instances of exactly that.

**THE CASES ARE CHOSEN WHERE A WRONG IMPLEMENTATION AND A RIGHT ONE DISAGREE.**
Driving N consecutive zeros and asserting one row cannot see a latch that never
closes, a latch that closes on a streak that never opened, a counter that
resets on a stale tick, or a row written every N frames for ever. Each of those
has its own test below, and the N-1 / N / N+k / face-returns quartet is the
discriminating set.

OFFLINE AND MODEL-FREE, like `test_perception_faces.py`: a stub detector, a
stub embedder, `numpy` frames of a few hundred bytes, and a real
`brain.store.Store` in `tmp_path`. **No path any writer here can reach is a
default**: the store is `tmp_path / "hexapod.db"` passed in by the test, and
nothing in this file touches the live store, the live keyframe directory or the
running unit.
"""

from __future__ import annotations

import hashlib

import brain.row_keys as bk
import numpy as np
import perception.row_keys as pk
import pytest
from perception.faces_instruments import (
    DIVERGENCE_WHYS,
    N_ZERO_FACE_FRAMES,
    ZeroFaceLatch,
    dominant_why,
    sha16,
)
from perception.gallery import Gallery, load_gallery
from perception.ingest_head import Frame, FrameSlot

# =====================================================================
# the stubs, and one frame builder
# =====================================================================

#: A few hundred bytes, so 10,000 iterations cost nothing and `as_bgr` still
#: gets a real HWC BGR array.
_FRAME = np.zeros((8, 8, 3), np.uint8)


class _StubDetector:
    """A detector in the only sense `detect_stage` cares about."""

    def __init__(self) -> None:
        self.next: list = []
        self.calls = 0
        self.raises: Exception | None = None

    def detect(self, bgr, *, keep_rejected: bool = False):
        self.calls += 1
        if self.raises is not None:
            raise self.raises
        return list(self.next)

    def describe(self):
        return {"model": "stub"}

    def close(self):
        pass


class _StubEmbedder:
    """`embed_face` only -- no `embed_tile`, which is the venv-without-cv2 path."""

    def __init__(self, *, raises: Exception | None = None) -> None:
        self.calls = 0
        self.raises = raises

    def embed_face(self, frame, landmarks):
        self.calls += 1
        if self.raises is not None:
            raise self.raises
        vec = np.zeros(512, np.float32)
        vec[0] = 1.0
        return vec

    def describe(self):
        return {"model": "stub"}

    def close(self):
        pass


class CollectingSink:
    """The sink in the shape `perception` writes through, keeping the rows.

    `raises` is the other half of the instrument: a sink that refuses every
    append must leave the tick alive and say so on a counter, and a test that
    only ever drives a healthy sink cannot see that.
    """

    def __init__(self, *, raises: Exception | None = None) -> None:
        self.rows: list[dict] = []
        self.writers: list[str] = []
        self.raises = raises

    def append(self, value: dict, *, writer: str) -> None:
        if self.raises is not None:
            raise self.raises
        self.rows.append(value)
        self.writers.append(writer)

    def of(self, event: str) -> list[dict]:
        return [r for r in self.rows if r.get(pk.EVENT) == event]

    @property
    def zero(self) -> list[dict]:
        return self.of(pk.FACES_ZERO_FACE)

    @property
    def div(self) -> list[dict]:
        return self.of(pk.FACES_EMBED_DIVERGENCE)


class _Clock:
    """A monotonic clock the test advances, so `episode_s` is a known number.

    MULTIPLIED, NEVER ACCUMULATED. `self.t += dt` ten thousand times drifts by
    about a tenth of a second against `n * dt`, so an exact assertion on
    `episode_s` would have had to be loosened to a tolerance -- and the
    tolerance, not the duration, would then be what the test pinned. The
    interval is the measured p50 fresh-frame interval (9.406 Hz, results 241
    section 4.4).
    """

    dt = 1.0 / 9.406

    def __init__(self) -> None:
        self.base = 1000.0
        self.n = 0

    def __call__(self) -> float:
        return self.base + self.n * self.dt

    def tick(self, ticks: int = 1) -> None:
        self.n += ticks

    def seconds(self, ticks: int) -> float:
        """What `episode_s` must read for an episode that spanned `ticks`."""
        return round(ticks * self.dt, 3)


def _detection(*, identifiable: bool = True):
    from perception.align import head_pose
    from perception.detect_faces import Detection

    pts = [[440, 350], [520, 350], [480, 400], [450, 440], [510, 440]]
    return Detection(
        bbox=(400.0, 300.0, 560.0, 480.0), score=0.9,
        landmarks=np.array(pts, np.float32), pose=head_pose(pts),
        admitted=True, identifiable=identifiable,
    )


def _slot(*, fresh: bool = True, seq: int = 1, age_ms: float | None = 48.0,
          payload: bytes | None = b"jpeg-bytes", age_s: float = 0.106,
          image=_FRAME) -> FrameSlot:
    """A `FrameSlot` the way `ingest_head` builds one, carrying the payload.

    `payload` is the field the sha is computed from and the field
    `Frame.as_dict()` deliberately omits; `age_ms` is the Pi's own
    `X-Frame-Age-Ms`, `None` against an app that serves no such header.
    """
    frame = Frame(
        etag=f'"salt-{seq}"', seq=seq, salt="salt",
        recv_ts="2026-10-22T09:00:00.000Z", recv_monotonic=0.0,
        fetch_ms=1.0, decode_ms=2.0, bytes_len=235_000, image=image,
        decoder="stub", frame_age_ms=age_ms, payload=payload,
    )
    return FrameSlot(frame=frame, fresh=fresh, age_s=age_s, camera="ok",
                     camera_ok=True, dark_s=0.0, frozen_s=0.0,
                     frame_age_ms=age_ms)


def _stage(sink=None, *, clock=None, embedder=None, n=N_ZERO_FACE_FRAMES):
    """A `FaceStage` with the instruments wired, and nothing else live.

    EVERY PATH THIS OBJECT CAN WRITE TO IS A PARAMETER: `store` is the sink the
    test owns, and there is no default-path fallback to fall into. (`_stage()`
    in `test_perception_part_d_sev.py` once left twelve one-byte files in the
    RUNNING unit's keyframe directory during a receipt.)
    """
    from perception.faces_stage import FaceStage

    detector = _StubDetector()
    stage = FaceStage(detector=detector, embedder=embedder,
                      embed=embedder is not None, gallery=load_gallery(None),
                      store=sink, clock=clock, zero_face_n=n)
    stage.detector = detector
    return stage, detector


def _fresh_zero(stage, detector, clock, count, *, seq_from=1):
    """`count` fresh frames on which the detector returns an empty list."""
    detector.next = []
    for i in range(count):
        clock.tick()
        stage.detect_stage(_slot(seq=seq_from + i))
    return seq_from + count


# =====================================================================
# 1. N, and what pins it
# =====================================================================


def test_n_is_fifty_six_consecutive_zero_face_frames():
    """THE CONSTANT, PINNED, so a later edit of it is a decision and not a drift.

    56 frames, in a named module constant, whose comment carries the whole
    derivation (results 241 section 4.4).
    """
    assert N_ZERO_FACE_FRAMES == 56


@pytest.mark.parametrize("hz,seconds", [
    (10.355, 5.408),   # the max observed fresh_hz
    (9.406, 5.954),    # p50, the figure N was chosen on
    (9.192, 6.092),    # the 2026-10-19 event window's own mean
    (8.214, 6.818),    # p1
    (5.198, 10.773),   # the rare floor
])
def test_the_four_bounds_n_was_derived_against_still_hold(hz, seconds):
    """N IS A FRAME COUNT AND ITS SECONDS ARE A CONSEQUENCE, so the bounds are
    re-derived here rather than restated.

    Measured on the live store, 60 s samples since 2026-10-19 conditioned on a
    live feed (`fresh_hz > 4.0`), n = 3,947. The four bounds:

      * ABOVE the room model's own 4.0 s `in_view` tolerance at EVERY observed
        rate, so nothing fires while the roster still legitimately holds him;
      * UNDER the 8.1 s floor the 60 s sampler leaves on the 2026-10-20
        instance, at p1 and above -- which is the resolution the brief's
        amendment asks for;
      * UNDER the 42 s `person.leave` gate at every observed rate, including
        the 5.198 Hz floor, so the row lands BEFORE the roster expires;
      * far under both measured events (80.0 s and 302.7 s).
    """
    got = N_ZERO_FACE_FRAMES / hz
    assert round(got, 3) == seconds
    assert got > 4.0, "must clear the room model's own in_view tolerance"
    assert got < 42.0, "must land before the person.leave gate expires him"
    if hz >= 8.214:
        assert got < 8.1, "at p1 and above it must beat the 60 s sampler's floor"


def test_a_frame_counter_cannot_fire_on_a_feed_that_delivers_nothing():
    """WHY FRAMES AND NOT SECONDS, and it is a correctness property.

    All 739 samples below 4.0 Hz read `frames_in = 0` with `faults.dark = 0` --
    the Pi delivering nothing at all. A seconds threshold would have fired on
    every one of them; a frame counter cannot advance at all. Ten thousand
    stale ticks, no row, streak still zero.
    """
    sink = CollectingSink()
    clock = _Clock()
    stage, _ = _stage(sink, clock=clock)
    for _ in range(10_000):
        clock.tick()
        stage.detect_stage(_slot(fresh=False, payload=None, image=None))
    assert sink.rows == []
    assert stage.counters()["zero_face_streak"] == 0
    assert stage.counters()["stale_ticks"] == 10_000


# =====================================================================
# 2. the latch: the four cases where a wrong implementation agrees
# =====================================================================


def test_the_n_minus_first_frame_writes_nothing_and_the_nth_writes_exactly_one():
    """THE DISCRIMINATING PAIR. An off-by-one fires at 55 or at 57 and a
    fixture of "about sixty frames" cannot tell any of the three apart."""
    sink = CollectingSink()
    clock = _Clock()
    stage, detector = _stage(sink, clock=clock)

    _fresh_zero(stage, detector, clock, N_ZERO_FACE_FRAMES - 1)
    assert sink.zero == [], "the 55th frame is not an episode"
    assert stage.counters()["zero_face_streak"] == N_ZERO_FACE_FRAMES - 1

    _fresh_zero(stage, detector, clock, 1, seq_from=N_ZERO_FACE_FRAMES)
    assert len(sink.zero) == 1
    row = sink.zero[0]
    assert row[pk.FACES_EDGE] == pk.FACES_EDGE_OPEN
    assert row[pk.FACES_ZERO_FRAMES] == N_ZERO_FACE_FRAMES
    assert row[pk.FACES_ZERO_THRESHOLD] == N_ZERO_FACE_FRAMES
    assert sink.writers == [pk.FACES_WRITER]


def test_the_latch_is_shut_for_the_next_frames_and_writes_no_second_row():
    """UNLATCHED THIS IS ~14,500 ROWS A DAY in an empty room (9.41 / 56 =
    0.168 rows a second). 200 further zero-face frames, still one row."""
    sink = CollectingSink()
    clock = _Clock()
    stage, detector = _stage(sink, clock=clock)

    _fresh_zero(stage, detector, clock, N_ZERO_FACE_FRAMES + 200)
    assert len(sink.zero) == 1
    assert sink.zero[0][pk.FACES_EDGE] == pk.FACES_EDGE_OPEN
    assert stage.counters()["zero_face_streak"] == N_ZERO_FACE_FRAMES + 200
    assert stage.counters()["zero_face_episodes"] == 1


def test_the_return_of_a_face_closes_the_episode_with_its_final_count():
    """THE CLOSING ROW IS WHAT RESOLVES THE DURATION, which is the brief's
    amendment in as many words: the 60 s `tick_summary` grid bounds the
    2026-10-20 instance only between 8.1 s and 60 s.

    An arm that only drives N consecutive zeros cannot see a latch that never
    closes, which is why this test exists separately from the one above.
    """
    sink = CollectingSink()
    clock = _Clock()
    stage, detector = _stage(sink, clock=clock)

    frames = N_ZERO_FACE_FRAMES + 137
    _fresh_zero(stage, detector, clock, frames)
    detector.next = [_detection()]
    clock.tick()
    stage.detect_stage(_slot(seq=9_000))

    assert [r[pk.FACES_EDGE] for r in sink.zero] == [pk.FACES_EDGE_OPEN,
                                                     pk.FACES_EDGE_CLOSE]
    close = sink.zero[1]
    assert close[pk.FACES_ZERO_FRAMES] == frames, "the episode's FINAL count"
    assert close[pk.FACES_ZERO_THRESHOLD] == N_ZERO_FACE_FRAMES
    # THE DURATION, TO THE FRAME, AND THE OFF-BY-ONE IS DERIVED AND NOT
    # NUDGED. `episode_s` is how long the episode had been running WHEN THE
    # ROW WAS WRITTEN, and the closing row is written on the frame that ended
    # it: the episode's first zero-face frame through that frame is
    # `frames + 1` observations, so `frames` intervals. The opening row, by
    # the same arithmetic, is at the N-th observation and so at N-1 intervals.
    # (A first cut of this test asserted `frames - 1` on both and was wrong by
    # exactly one tick on the close -- 0.107 s, which is small enough to have
    # been written off as float drift.)
    assert close[pk.FACES_EPISODE_S] == clock.seconds(frames)
    assert sink.zero[0][pk.FACES_EPISODE_S] == clock.seconds(
        N_ZERO_FACE_FRAMES - 1)
    assert stage.counters()["zero_face_streak"] == 0


def test_a_streak_that_never_reached_n_produces_no_row_at_either_edge():
    """THE CASE A CLOSE-ALWAYS IMPLEMENTATION GETS WRONG, and it is the
    ordinary case: results 241 section 4.2 measured `faces_feed.bytes_last` at
    75 -- an empty list at the sampled tick -- during a healthy stretch where
    `votes` advanced by 278 and 300 in the same two minutes. An empty single
    tick is unremarkable and must leave nothing behind.
    """
    sink = CollectingSink()
    clock = _Clock()
    stage, detector = _stage(sink, clock=clock)

    for _ in range(40):
        _fresh_zero(stage, detector, clock, N_ZERO_FACE_FRAMES - 1)
        detector.next = [_detection()]
        clock.tick()
        stage.detect_stage(_slot(seq=7))
    assert sink.rows == []
    assert stage.counters()["zero_face_episodes"] == 0
    # ...and the frames were still counted, so the absence above is not the
    # absence of an instrument: 40 x 55 zero-face frames were observed.
    assert stage.counters()["zero_face_frames"] == 40 * (N_ZERO_FACE_FRAMES - 1)


def test_a_second_episode_opens_and_closes_on_its_own_count():
    """The latch RESETS. One pair per episode, not one pair per process."""
    sink = CollectingSink()
    clock = _Clock()
    stage, detector = _stage(sink, clock=clock)

    for extra in (0, 11):
        _fresh_zero(stage, detector, clock, N_ZERO_FACE_FRAMES + extra)
        detector.next = [_detection()]
        clock.tick()
        stage.detect_stage(_slot(seq=5_000 + extra))

    assert [r[pk.FACES_EDGE] for r in sink.zero] == [
        pk.FACES_EDGE_OPEN, pk.FACES_EDGE_CLOSE,
        pk.FACES_EDGE_OPEN, pk.FACES_EDGE_CLOSE]
    assert [r[pk.FACES_ZERO_FRAMES] for r in sink.zero] == [
        N_ZERO_FACE_FRAMES, N_ZERO_FACE_FRAMES,
        N_ZERO_FACE_FRAMES, N_ZERO_FACE_FRAMES + 11]
    assert stage.counters()["zero_face_episodes"] == 2


def test_a_stale_tick_and_a_failed_detect_neither_advance_nor_reset_the_streak():
    """NEITHER IS AN OBSERVATION OF ZERO FACES ON A LIVE FRAME.

    If a stale tick advanced the counter, a dead feed would read as this fault
    -- and 739 samples on this box would have fired it. If either RESET the
    counter, a 300 s stall with one hiccup in it would read as two short ones.
    Both are counted on the row instead, so a reader can tell a stall under a
    9.4 Hz feed from one where the feed went away in the middle.
    """
    sink = CollectingSink()
    clock = _Clock()
    stage, detector = _stage(sink, clock=clock)

    for i in range(N_ZERO_FACE_FRAMES - 1):
        _fresh_zero(stage, detector, clock, 1, seq_from=i + 1)
        clock.tick()
        stage.detect_stage(_slot(fresh=False, payload=None, image=None))
        if i % 10 == 0:
            detector.raises = RuntimeError("detector blew up")
            clock.tick()
            stage.detect_stage(_slot(seq=500 + i))
            detector.raises = None
    assert sink.zero == [], "55 zero-face frames, whatever happened between them"

    _fresh_zero(stage, detector, clock, 1, seq_from=999)
    assert len(sink.zero) == 1
    row = sink.zero[0]
    assert row[pk.FACES_ZERO_FRAMES] == N_ZERO_FACE_FRAMES
    assert row[pk.FACES_ZERO_STALE_TICKS] == N_ZERO_FACE_FRAMES - 1
    assert row[pk.FACES_ZERO_DETECT_ERRORS] == 6
    assert stage.counters()["detect_errors"] == 6


def test_the_counter_runs_past_ten_thousand_frames_and_nothing_overflows():
    """229's `OverflowError` PAST 1,024 CONSECUTIVE FAILURES is on this record
    because a retry schedule was driven only to its first few steps.

    An empty room runs this counter to ~813,000 in a day. Driven to 10,500:
    still one opening row, the count exact, the duration a subtraction, and
    the closing row carrying the whole of it. Nothing here raises the count to
    a power, multiplies by it or indexes with it, and this is the test that
    would notice if someone did.
    """
    sink = CollectingSink()
    clock = _Clock()
    stage, detector = _stage(sink, clock=clock)

    _fresh_zero(stage, detector, clock, 10_500)
    assert len(sink.zero) == 1
    assert stage.counters()["zero_face_streak"] == 10_500
    assert stage.counters()["zero_face_frames"] == 10_500

    detector.next = [_detection()]
    clock.tick()
    stage.detect_stage(_slot(seq=20_000))
    close = sink.zero[1]
    assert close[pk.FACES_ZERO_FRAMES] == 10_500
    assert isinstance(close[pk.FACES_ZERO_FRAMES], int)
    assert close[pk.FACES_EPISODE_S] == clock.seconds(10_500)
    assert close[pk.FACES_EPISODE_S] < 1_200.0


# =====================================================================
# 3. the row: its declared shape, its age-and-identity pair, its privacy
# =====================================================================


def test_the_episode_rows_keys_are_exactly_what_both_modules_declare():
    """THE ROUND TRIP, ON A ROW THE WRITER BUILT. Equality, not containment,
    and in both directions: a key added, renamed or dropped in the writer
    fails here, and so does one declared and never written.
    """
    sink = CollectingSink()
    clock = _Clock()
    stage, detector = _stage(sink, clock=clock)
    _fresh_zero(stage, detector, clock, N_ZERO_FACE_FRAMES)
    detector.next = [_detection()]
    clock.tick()
    stage.detect_stage(_slot(seq=3))

    assert len(sink.zero) == 2
    for row in sink.zero:
        assert set(row) == set(pk.FACES_ZERO_WRITES)
    assert pk.FACES_ZERO_WRITES == bk.FACES_ZERO_WRITES
    assert pk.FACES_ZERO_FACE == bk.FACES_ZERO_FACE
    assert pk.FACES_ZERO_FACE in pk.PERCEPTION_EVENTS
    assert pk.FACES_ZERO_FACE in pk.LINTED_EVENTS


def test_the_row_carries_the_frames_age_identity_and_sha_from_that_frame():
    """THE AGE-AND-IDENTITY PAIR brief 241 asks for, plus the sha, computed at
    the row site from `Frame.payload` (which `Frame.as_dict()` still omits)."""
    sink = CollectingSink()
    clock = _Clock()
    stage, detector = _stage(sink, clock=clock)
    payload = b"\xff\xd8\xff-the-nth-frames-bytes"
    detector.next = []
    for i in range(N_ZERO_FACE_FRAMES):
        clock.tick()
        stage.detect_stage(_slot(seq=100 + i, age_ms=48.5 + i,
                                 payload=payload if i == N_ZERO_FACE_FRAMES - 1
                                 else b"other"))

    row = sink.zero[0]
    assert row[pk.FACES_ETAG] == f'"salt-{100 + N_ZERO_FACE_FRAMES - 1}"'
    assert row[pk.FACES_SEQ] == 100 + N_ZERO_FACE_FRAMES - 1
    assert row[pk.FACES_ZERO_FRAME_AGE_MS] == round(48.5 + N_ZERO_FACE_FRAMES - 1, 3)
    assert row[pk.FACES_ZERO_AGE_S] == 0.106
    assert row[pk.FACES_ZERO_BYTES] == 235_000
    # the sha, re-derived here from the bytes rather than from the helper
    assert row[pk.FACES_ZERO_SHA16] == hashlib.sha256(payload).hexdigest()[:16]
    assert len(row[pk.FACES_ZERO_SHA16]) == 16
    # and the same spelling and width `camera_heal` publishes, so the two
    # instruments' readings of one frame compare without a conversion
    assert sha16(payload) == row[pk.FACES_ZERO_SHA16]


def test_an_absent_frame_age_header_is_null_on_the_row_and_never_zero():
    """0 ms WOULD READ AS A FRAME CAPTURED THIS INSTANT, which is the opposite
    of the fault the row is for. The old app serves no `X-Frame-Age-Ms` at all
    (results 31 C.5.2: six headers, none a clock), so `None` must survive to
    the row as null.
    """
    sink = CollectingSink()
    clock = _Clock()
    stage, detector = _stage(sink, clock=clock)
    detector.next = []
    for i in range(N_ZERO_FACE_FRAMES):
        clock.tick()
        stage.detect_stage(_slot(seq=i, age_ms=None, payload=None))

    row = sink.zero[0]
    assert row[pk.FACES_ZERO_FRAME_AGE_MS] is None
    assert row[pk.FACES_ZERO_FRAME_AGE_MS] != 0
    # and the same distinction for the sha: no bytes to hash is null, not a
    # sha that happens to repeat. e3b0c442... is sha256 of nothing and must
    # never appear here.
    assert row[pk.FACES_ZERO_SHA16] is None
    assert sha16(b"") is None
    assert sha16(None) is None


def test_no_coordinate_and_no_name_reaches_either_row():
    """BRIEF 241'S PRIVACY CONSTRAINT AND SECTION 14'S RULE, asserted as a
    CLOSED SET and not as a shape to watch for: the row's keys are exactly the
    declared set, and these are the names a future edit would most plausibly
    add. A bbox, a landmark, a bearing or a yaw is a coordinate about Ryan's
    home; the frame's bytes and a per-person cosine are the other two things
    that must never be here.
    """
    sink = CollectingSink()
    clock = _Clock()
    stage, detector = _stage(sink, clock=clock, embedder=_StubEmbedder())
    detector.next = [_detection(identifiable=False)]
    clock.tick()
    stage.detect_stage(_slot(seq=1))
    stage.identify_stage(_slot(seq=1))
    _fresh_zero(stage, detector, clock, N_ZERO_FACE_FRAMES, seq_from=2)

    forbidden = {
        "bbox", "box", "x", "y", "w", "h", "landmarks", "landmark", "pose",
        "bearing_deg", "yaw_deg", "pitch_deg", "roll_deg", "cos", "cosine",
        "score", "embedding", "payload", "image", "identity", "name", "pid",
        "key", "label", "quality", "crop",
    }
    assert sink.rows, "the arm must have produced rows to inspect"
    for row in sink.rows:
        assert not set(row) & forbidden, row
        assert set(row) <= set(pk.FACES_ZERO_WRITES) | set(pk.FACES_DIV_WRITES)
        for value in row.values():
            assert not isinstance(value, (bytes, bytearray)), row


# =====================================================================
# 4. the second instrument: the counters key, and the divergence row
# =====================================================================


def test_describe_now_publishes_a_dict_named_counters_and_the_walk_collects_it():
    """THE WHOLE OF WHY SIX NUMBERS REACHED 0 OF 857,606 ROWS.

    `tick.stage_counters()`' contract: "The one thing a stage must do to be
    visible here is put its counters in a dict called `counters`. That is the
    whole contract." `FaceStage.describe()` returned four keys and none was
    that dict. This drives the REAL walk, not a re-implementation of it.
    """
    import perception.tick as tick_mod

    stage, _ = _stage()
    described = stage.describe()
    assert isinstance(described.get("counters"), dict)

    tick = tick_mod.PerceptionTick(stages=list(stage.stages()),
                                   ledger=tick_mod.LogLedger("test"))
    collected = tick.stage_counters()
    assert pk.FACES_STAGE_PATH in collected, collected
    assert "." not in pk.FACES_STAGE_PATH, (
        "a dotted stage path is unreachable by json_extract for ever")
    assert set(collected[pk.FACES_STAGE_PATH]) == set(pk.FACES_COUNTER_KEYS)
    assert pk.FACES_COUNTER_KEYS == bk.FACES_COUNTER_KEYS


def test_the_six_counters_are_still_the_same_six_names_and_the_same_quantities():
    """NOT RENAMED AND NOT RE-SCOPED. `stale_ticks` is the faces stage's own
    and is NOT `gaze.ticks_stale` (results 241 section 2.4 corrects four names
    the brief attributed to this stage). The seven new ones are additions.
    """
    stage, detector = _stage()
    six = {"frames_detected", "detect_errors", "faces_seen", "faces_embedded",
           "stale_ticks", "gallery_reloads"}
    counters = stage.counters()
    assert six <= set(counters)
    assert "ticks_stale" not in counters, "that spelling is the gaze stage's"
    assert set(counters) - six == {
        "zero_face_streak", "zero_face_episodes", "zero_face_frames",
        "embed_divergences", "faces_unembedded",
        "instrument_rows", "instrument_rows_lost"}

    clock = _Clock()
    stage, detector = _stage(clock=clock)
    detector.next = [_detection(), _detection()]
    clock.tick()
    stage.detect_stage(_slot(seq=1))
    assert stage.counters()["frames_detected"] == 1
    assert stage.counters()["faces_seen"] == 2
    clock.tick()
    stage.detect_stage(_slot(fresh=False, payload=None, image=None))
    assert stage.counters()["stale_ticks"] == 1


def test_a_face_detected_and_never_embedded_writes_one_transition_row():
    """THE BRIEF'S "FACES COUNTED AND FACES EMBEDDED DIVERGING", and the shape
    of the 01:26Z instance: two pid-less `tr:` tracks on the roster with
    `votes` up 1 in 60 s against `targets_built` up 119.

    One row on the opening edge, SILENCE while it persists, one row when it
    resolves. `track.py:1715`'s `else` for a detection with no embedding is a
    comment with no statement under it, so this row is the first record there
    has ever been of which way it failed.
    """
    sink = CollectingSink()
    clock = _Clock()
    stage, detector = _stage(sink, clock=clock, embedder=_StubEmbedder())

    detector.next = [_detection(identifiable=False)]
    for i in range(30):
        clock.tick()
        stage.detect_stage(_slot(seq=i))
        stage.identify_stage(_slot(seq=i))
    assert len(sink.div) == 1, "latched: one row for thirty diverging ticks"
    open_row = sink.div[0]
    assert open_row[pk.FACES_EDGE] == pk.FACES_EDGE_OPEN
    assert open_row[pk.FACES_DIV_WHY] == pk.FACES_DIV_WHY_NOT_IDENTIFIABLE
    assert open_row[pk.FACES_DIV_SEEN_TICK] == 1
    assert open_row[pk.FACES_DIV_EMBEDDED_TICK] == 0
    assert open_row[pk.FACES_DIV_UNEMBEDDED] == 1
    assert open_row[pk.FACES_DIV_TICKS] == 1

    detector.next = [_detection()]
    clock.tick()
    stage.detect_stage(_slot(seq=99))
    stage.identify_stage(_slot(seq=99))
    assert len(sink.div) == 2
    close = sink.div[1]
    assert close[pk.FACES_EDGE] == pk.FACES_EDGE_CLOSE
    assert close[pk.FACES_DIV_WHY] is None
    assert close[pk.FACES_DIV_UNEMBEDDED] == 0
    assert close[pk.FACES_DIV_TICKS] == 31
    assert close[pk.FACES_DIV_EMBEDDED_TICK] == 1
    # the cumulative pair, which is the same quantity as the two counters
    assert close[pk.FACES_DIV_SEEN_TOTAL] == stage.counters()["faces_seen"] == 31
    assert close[pk.FACES_DIV_EMBEDDED_TOTAL] == stage.counters()["faces_embedded"] == 1
    assert stage.counters()["faces_unembedded"] == 30
    assert stage.counters()["embed_divergences"] == 1


def test_a_tick_with_no_detections_does_not_flap_the_divergence_latch():
    """THE 14,500-ROWS-A-DAY FAILURE IN ITS SECOND FORM. A tick with zero
    detections is not evidence either way about embedding; if it closed the
    episode, an empty room with one profile in it would write a pair of rows
    every time a face appeared and vanished at the frame rate.
    """
    sink = CollectingSink()
    clock = _Clock()
    stage, detector = _stage(sink, clock=clock, embedder=_StubEmbedder())

    for _ in range(6):
        detector.next = [_detection(identifiable=False)]
        clock.tick()
        stage.detect_stage(_slot(seq=1))
        stage.identify_stage(_slot(seq=1))
        detector.next = []
        for i in range(40):
            clock.tick()
            stage.detect_stage(_slot(seq=200 + i))
            stage.identify_stage(_slot(seq=200 + i))
    assert len(sink.div) == 1, [r[pk.FACES_EDGE] for r in sink.div]
    assert stage.counters()["embed_divergences"] == 1


def test_the_divergence_rows_keys_are_exactly_what_both_modules_declare():
    sink = CollectingSink()
    clock = _Clock()
    stage, detector = _stage(sink, clock=clock, embedder=_StubEmbedder())
    detector.next = [_detection(identifiable=False)]
    clock.tick()
    stage.detect_stage(_slot(seq=1))
    stage.identify_stage(_slot(seq=1))
    detector.next = [_detection()]
    clock.tick()
    stage.detect_stage(_slot(seq=2))
    stage.identify_stage(_slot(seq=2))

    assert len(sink.div) == 2
    for row in sink.div:
        assert set(row) == set(pk.FACES_DIV_WRITES)
    assert pk.FACES_DIV_WRITES == bk.FACES_DIV_WRITES
    assert pk.FACES_EMBED_DIVERGENCE == bk.FACES_EMBED_DIVERGENCE
    assert pk.FACES_EMBED_DIVERGENCE in pk.LINTED_EVENTS


def test_an_embed_that_raises_is_published_as_its_own_word():
    """The stage swallows an embed failure per tick, deliberately. Before this
    row it swallowed the FACT as well."""
    sink = CollectingSink()
    clock = _Clock()
    stage, detector = _stage(sink, clock=clock,
                             embedder=_StubEmbedder(raises=RuntimeError("onnx")))
    detector.next = [_detection()]
    clock.tick()
    stage.detect_stage(_slot(seq=1))
    stage.identify_stage(_slot(seq=1))
    assert len(sink.div) == 1
    assert sink.div[0][pk.FACES_DIV_WHY] == pk.FACES_DIV_WHY_EMBED_ERROR
    assert stage.counters()["faces_embedded"] == 0


def test_a_stage_built_with_no_embedder_says_so_rather_than_looking_healthy():
    """A RUN THAT CANNOT EMBED MUST NOT LOOK LIKE A RUN THAT CHOSE NOT TO.
    `embed=False` is a build, not a fault, and it is published as its own word
    -- which is also why the early return for it had to be split out.
    """
    sink = CollectingSink()
    clock = _Clock()
    stage, detector = _stage(sink, clock=clock, embedder=None)
    assert stage.embedder is None
    detector.next = [_detection()]
    clock.tick()
    stage.detect_stage(_slot(seq=1))
    stage.identify_stage(_slot(seq=1))
    assert len(sink.div) == 1
    assert sink.div[0][pk.FACES_DIV_WHY] == pk.FACES_DIV_WHY_NO_EMBEDDER


def test_dominant_why_is_a_closed_set_and_breaks_ties_in_the_declared_order():
    """A reason chosen by dict iteration order would make two identical ticks
    report differently and nobody would ever see why."""
    assert dominant_why({}) is None
    assert set(DIVERGENCE_WHYS) == set(pk.FACES_DIV_WHYS) == set(bk.FACES_DIV_WHYS)
    assert len(DIVERGENCE_WHYS) == 4
    assert dominant_why({pk.FACES_DIV_WHY_EMBED_ERROR: 1,
                         pk.FACES_DIV_WHY_NOT_IDENTIFIABLE: 1}) == (
        pk.FACES_DIV_WHY_NOT_IDENTIFIABLE), "ties break on the declared order"
    assert dominant_why({pk.FACES_DIV_WHY_NOT_IDENTIFIABLE: 1,
                         pk.FACES_DIV_WHY_EMBED_ERROR: 3}) == (
        pk.FACES_DIV_WHY_EMBED_ERROR)
    for why in DIVERGENCE_WHYS:
        assert dominant_why({why: 1}) == why


# =====================================================================
# 5. the sink: the real store, and a sink that refuses
# =====================================================================


def test_the_rows_land_in_a_real_store_as_perception_rows(tmp_path):
    """THROUGH THE REAL `brain.store.Store`, IN `tmp_path`, so the `ledger`
    table's own `source` CHECK and the writer spelling are exercised rather
    than assumed. Nothing here touches the live store.
    """
    import json

    from brain.store.store import Store

    class DirectSink:
        def __init__(self, store):
            self.store = store

        def append(self, value: dict, *, writer: str) -> None:
            self.store.append("ledger", {"source": "perception", "json": value},
                              writer=writer)

    with Store.open(tmp_path / "hexapod.db") as store:
        clock = _Clock()
        stage, detector = _stage(DirectSink(store), clock=clock)
        _fresh_zero(stage, detector, clock, N_ZERO_FACE_FRAMES)
        detector.next = [_detection()]
        clock.tick()
        stage.detect_stage(_slot(seq=4_242))

        rows = store.query("ledger", limit=100)
    payloads = [json.loads(r["json"]) if isinstance(r["json"], str) else r["json"]
                for r in rows]
    events = [p.get(pk.EVENT) for p in payloads]
    assert events.count(pk.FACES_ZERO_FACE) == 2, events
    assert {r["source"] for r in rows} == {"perception"}
    assert {r["writer"] for r in rows} == {pk.FACES_WRITER}
    assert pk.FACES_WRITER == bk.FACES_WRITER == "perception.faces"
    assert stage.counters()["instrument_rows"] == 2
    assert stage.counters()["instrument_rows_lost"] == 0


def test_a_sink_that_refuses_every_append_never_costs_the_tick_and_is_counted():
    """`instrument_rows` WITH NO `instrument_rows_lost` BESIDE IT reads
    identically whether the sink is healthy or refusing everything. A row never
    costs a tick, which is the rule `gist.py` and `room.py` already write
    their edge rows under -- and the detector must go on detecting.
    """
    sink = CollectingSink(raises=OSError("store socket gone"))
    clock = _Clock()
    stage, detector = _stage(sink, clock=clock)

    _fresh_zero(stage, detector, clock, N_ZERO_FACE_FRAMES + 5)
    detector.next = [_detection()]
    clock.tick()
    stage.detect_stage(_slot(seq=8))

    assert sink.rows == []
    assert stage.counters()["instrument_rows"] == 0
    assert stage.counters()["instrument_rows_lost"] == 2
    assert stage.counters()["frames_detected"] == N_ZERO_FACE_FRAMES + 6
    assert len(stage.last.faces) == 1, "the stage kept working"


def test_a_stage_with_no_store_is_the_old_stage_with_counters(tmp_path):
    """THE DEFAULT IS INERT, which is what keeps the four bench scripts and the
    eight bare `FaceStage(...)` call sites in this tree unchanged. No store,
    no row, no exception, and the counters still move.
    """
    clock = _Clock()
    stage, detector = _stage(None, clock=clock)
    _fresh_zero(stage, detector, clock, N_ZERO_FACE_FRAMES + 3)
    detector.next = [_detection()]
    clock.tick()
    stage.detect_stage(_slot(seq=1))
    assert stage.counters()["zero_face_episodes"] == 1
    assert stage.counters()["instrument_rows"] == 0
    assert stage.counters()["instrument_rows_lost"] == 0
    assert not any(tmp_path.iterdir()), "nothing was written anywhere"


def test_the_latch_refuses_a_threshold_below_one_frame():
    with pytest.raises(ValueError):
        ZeroFaceLatch(n=0)
    with pytest.raises(ValueError):
        ZeroFaceLatch(n=-5)


def test_the_two_event_names_are_declared_in_both_modules_and_mirror_exactly():
    """THE PRICE OF TWO KEY MODULES, PAID FOR THIS ROW PAIR. `brain` must not
    import `perception`, so the declaration is written twice;
    `tests/rules/test_row_keys.py::test_the_two_keys_modules_agree`
    parametrizes over every uppercase name in perception's module, and this
    asserts the sets this file's writer actually uses.
    """
    for name in sorted(n for n in vars(pk) if n.startswith("FACES_")):
        assert hasattr(bk, name), f"brain.row_keys is missing {name}"
        assert getattr(bk, name) == getattr(pk, name), name
    assert pk.PERCEPTION_EVENTS == bk.PERCEPTION_EVENTS
    assert {pk.FACES_ZERO_FACE, pk.FACES_EMBED_DIVERGENCE} <= pk.LINTED_EVENTS


def test_the_gallery_stub_is_not_what_is_being_tested():
    """A guard on this file's own fixtures: `load_gallery(None)` is empty and
    says why, so no assertion above can be passing because a face was named.
    """
    gallery = load_gallery(None)
    assert gallery.is_empty
    assert gallery.describe()["queried"] is False
    assert Gallery().is_empty
