"""Task 241 step 3: the faces stage's own two instruments.

**WHY THIS FILE EXISTS, FROM THE RECORD AND NOT FROM A HUNCH.** Results 241
sections 3.2 and 4.1-4.3 measured a 300.4 s stretch on 2026-10-19 (and a
240.2 s one on 2026-10-20, with two more the same afternoon) in which the feed
decoded **new ETags at 8.79-9.61 frames a second** -- `frames_fresh` and
`frames_unchanged` flat against the pre-event baseline, `faults.dark 0`,
`faults.errors 0` -- while the published face list was 74-81 bytes, i.e. empty,
`persons.tracker.votes` frozen and the head in Explore with Ryan talking to it.
The record could not say WHY, because:

  * `FaceStage.counters()` computes six numbers every tick and
    `FaceStage.describe()` published no dict named `counters`, which is the one
    thing `tick.stage_counters()`' walk collects ("The one thing a stage must
    do to be visible here is put its counters in a dict called `counters`.
    That is the whole contract.", `tick.py`). So `faces_seen`,
    `faces_embedded`, `frames_detected`, `detect_errors`, `stale_ticks` and
    `gallery_reloads` reached **0 of 857,606** perception rows all-time
    (results 241 section 4.1, each zero against a 49,453-row positive control
    of the same query shape).
  * the only per-frame camera instrument, task 140's
    `brain/body/camera_heal.py`, writes a row **only** on a decided heal --
    three consecutive frozen observations at a 30 s period -- and has written
    0 rows of either of its two types all-time (results 241 section 3.1). Its
    frame age, seq and sha16 live on an instantaneous `/health` key and nowhere
    else.

So a zero-face tick on a fresh frame left **nothing** behind. These two rows
and the counters beside them are what step 5's publish read will name the next
look-away from, instead of reconstructing it two hours late.

**NO BEHAVIOUR CHANGE.** Nothing here reads a threshold the detector uses,
nothing here can refuse a frame, and every write is wrapped: a row never costs
a tick, which is the rule `perception/gist.py` and `perception/room.py` already
write their edge rows under. The one thing this file can do to the robot is
append rows to the ledger, and both rows are LATCHED (see below), so the rate
is bounded by the number of EPISODES and not by the frame rate.

**PRIVACY (brief 241, and `docs/architecture/personality.md` section 14).**
A face's bytes, its box, its landmarks, its bearing and its yaw are coordinates
about Ryan's home and appear on neither row. What is published is a COUNT, a
DURATION, the frame's AGE, the frame's IDENTITY (`etag`/`seq`, which is already
the basis of `FrameSlot.fresh`) and a `sha16` -- a sha256 prefix of the JPEG,
which identifies the bytes without carrying them. `Frame.as_dict()`
deliberately omits `payload` and still does; the sha is computed HERE, at the
row site, once per row, which is the whole reason it is affordable at all (a
sha256 of a ~235 KB frame costs about 0.3 ms, and a per-tick sha at 9.4 Hz
would be a cost the stall itself did not have).
"""

from __future__ import annotations

import hashlib
import logging
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from .row_keys import (
    EVENT,
    FACES_DIV_EMBEDDED_TICK,
    FACES_DIV_EMBEDDED_TOTAL,
    FACES_DIV_SEEN_TICK,
    FACES_DIV_SEEN_TOTAL,
    FACES_DIV_TICKS,
    FACES_DIV_UNEMBEDDED,
    FACES_DIV_WHY,
    FACES_DIV_WHY_EMBED_ERROR,
    FACES_DIV_WHY_NO_EMBEDDER,
    FACES_DIV_WHY_NO_FRAME,
    FACES_DIV_WHY_NOT_IDENTIFIABLE,
    FACES_EDGE,
    FACES_EDGE_CLOSE,
    FACES_EDGE_OPEN,
    FACES_EMBED_DIVERGENCE,
    FACES_EPISODE_S,
    FACES_ETAG,
    FACES_SEQ,
    FACES_WRITER,
    FACES_ZERO_AGE_S,
    FACES_ZERO_BYTES,
    FACES_ZERO_DETECT_ERRORS,
    FACES_ZERO_FACE,
    FACES_ZERO_FRAME_AGE_MS,
    FACES_ZERO_FRAMES,
    FACES_ZERO_SHA16,
    FACES_ZERO_STALE_TICKS,
    FACES_ZERO_THRESHOLD,
)

log = logging.getLogger(__name__)

# =====================================================================
# N, AND THE WHOLE OF ITS DERIVATION
# =====================================================================
#
#: **N = 56 CONSECUTIVE ZERO-FACE FRESH FRAMES.** Frames, never seconds, and
#: the unit is the argument as much as the number is.
#:
#: THE RATE IT IS DERIVED AGAINST, measured (results 241 section 4.4): the
#: rate of frames `detect_stage` actually runs on is `tick_summary.fresh_hz`,
#: because the stage returns at `faces_stage.py`'s `not slot.fresh` guard on
#: every other tick. Conditioned on a live feed (`fresh_hz > 4.0`), 60 s
#: samples since 2026-10-19, n = 3,947: min 5.198, p1 8.214, **p50 9.406**,
#: mean 9.336, max 10.355. The 2026-10-19 event window's own mean was 9.192.
#:
#: SO 56 FRAMES IS 5.95 s at the median, 5.41 s at the max rate, 6.82 s at p1
#: and 10.77 s at the rare 5.198 Hz floor. It is placed between four bounds:
#:
#:   * ABOVE the room model's own tolerance. `in_view` is `age_s <= 4.0` since
#:     the last detection, so a gap under 4 s misleads nobody and there is
#:     nothing for a row to explain. 4.0 s is 41.4 frames at the max observed
#:     rate; 56 clears it by 1.35x at the worst (fastest) case.
#:   * UNDER the 8.1 s floor the 60 s `tick_summary` grid leaves on the
#:     2026-10-20 instance, which that grid can bound only between 8.1 s and
#:     60 s. At p1 (8.214 Hz) 56 frames is 6.82 s, so the row resolves what the
#:     sampler cannot.
#:   * ~35 s BEFORE the 42 s `person.leave` gate expires his roster row
#:     (`PERSON_TTL_S = 30.0` at `persistence.py:179` plus
#:     `PERSON_LEAVE_HOLD_S = 12.0` at `people.py:179`). The row therefore
#:     lands BEFORE the roster does and names the cause of the departure that
#:     follows it.
#:   * FAR under both measured events: 11.7x under the 80.0 s one at 22:59Z
#:     and 44x under the 302.7 s one at 23:06Z.
#:
#: WHY FRAMES AND NOT SECONDS, which is a correctness property and not a
#: preference: all 739 samples below 4.0 Hz read `frames_in = 0` with
#: `faults.dark = 0` -- the Pi delivering nothing at all. A counter that
#: advances only on a fresh frame **structurally cannot fire** on a dark or
#: absent feed, which is perception's dark path and task 140's subject, not
#: this row's. A seconds-based threshold would have fired on all 739.
N_ZERO_FACE_FRAMES = 56

#: The four words that can explain a detection that was never embedded. A
#: closed vocabulary, declared for the same reason
#: `row_keys.IDENTITY_EDGE_DIRECTIONS` is: a reader can check a value it did
#: not expect, and a producer cannot add a fifth word in silence.
DIVERGENCE_WHYS: tuple[str, ...] = (
    FACES_DIV_WHY_NOT_IDENTIFIABLE,
    FACES_DIV_WHY_NO_FRAME,
    FACES_DIV_WHY_EMBED_ERROR,
    FACES_DIV_WHY_NO_EMBEDDER,
)


def dominant_why(counts: dict[str, int]) -> str | None:
    """The one word for a tick that failed several ways, or None for no failure.

    ONE WORD AND NOT A HISTOGRAM, deliberately: the row is an edge, the per-tick
    arithmetic beside it (`faces_seen_tick`, `faces_embedded_tick`,
    `unembedded`) already says HOW MANY failed, and a four-key sub-dict on a
    ledger row to say which of four would be four columns that are almost
    always three zeros.

    Ties break on `DIVERGENCE_WHYS`' own order, so the same input always gives
    the same word -- a reason chosen by dict iteration order would make two
    identical ticks report differently and nobody would ever see why.
    """
    if not counts:
        return None
    best = max(counts.values())
    for why in DIVERGENCE_WHYS:
        if counts.get(why, 0) == best:
            return why
    return None  # pragma: no cover -- every key is a DIVERGENCE_WHYS word


def sha16(payload: bytes | None) -> str | None:
    """The sha256 prefix of one JPEG, or None when the bytes are not here.

    The same 16 hex characters `brain/body/camera_heal.py:526` computes
    (`hashlib.sha256(body).hexdigest()[:16]`), deliberately the same spelling
    and the same width, so a row from here and a `/health.body.camera_heal`
    reading of the same frame are comparable without a conversion.

    **None is a reading, not a zero.** `Frame.payload` is `None` on any path
    that did not keep the bytes, and a row saying `sha16: null` says "the
    bytes were not available to hash", which is a different fact from a sha
    that happens to repeat.
    """
    if not payload:
        return None
    return hashlib.sha256(payload).hexdigest()[:16]


@dataclass
class _Counters:
    """What the instruments themselves report, for `stage_counters.faces`.

    `rows_lost` is here because of the rule that an instrument must have a
    state that would change its number: a `rows_written` with no `rows_lost`
    beside it reads identically whether the sink is healthy or refusing every
    append.
    """

    zero_face_streak: int = 0
    zero_face_episodes: int = 0
    zero_face_frames: int = 0
    embed_divergences: int = 0
    faces_unembedded: int = 0
    instrument_rows: int = 0
    instrument_rows_lost: int = 0

    def as_dict(self) -> dict[str, int]:
        return {
            "zero_face_streak": self.zero_face_streak,
            "zero_face_episodes": self.zero_face_episodes,
            "zero_face_frames": self.zero_face_frames,
            "embed_divergences": self.embed_divergences,
            "faces_unembedded": self.faces_unembedded,
            "instrument_rows": self.instrument_rows,
            "instrument_rows_lost": self.instrument_rows_lost,
        }


class _Writer:
    """The append leg both instruments share. A row never costs a tick."""

    def __init__(self, store: Any, counters: _Counters,
                 writer: str = FACES_WRITER) -> None:
        self._store = store
        self._writer = writer
        self._counters = counters

    def write(self, row: dict[str, Any]) -> dict[str, Any]:
        """Append the row and return it, whatever the sink did.

        THE ROW IS RETURNED EVEN WHEN THERE IS NO SINK, and that is what makes
        this testable by calling the writer rather than by hand-writing a dict
        shaped like the row: a fixture takes the real row object the live path
        would have appended. The caller's own `instrument_rows` /
        `instrument_rows_lost` say whether it reached the store.

        NO `at` FIELD. `ledger.ts` is stamped by the store at insert
        (`brain/store/store.py:284`) in the same tick as the event, and the
        episode's START is `ts` minus `episode_s`. A second clock on the row
        would be a second thing to disagree.
        """
        if self._store is None:
            return row
        try:
            self._store.append(row, writer=self._writer)
            self._counters.instrument_rows += 1
        except Exception:  # noqa: BLE001 -- a row never costs a tick
            self._counters.instrument_rows_lost += 1
            log.warning("perception.faces: instrument row append failed (%s)",
                        row.get(EVENT), exc_info=True)
        return row


@dataclass
class _ZeroEpisode:
    """One stretch of consecutive zero-face fresh frames, while it is open."""

    started: float
    frames: int = 0
    stale_ticks: int = 0
    detect_errors: int = 0
    latched: bool = False


class ZeroFaceLatch:
    """ONE ROW at the N-th consecutive zero-face fresh frame, ONE at the close.

    **WHY IT IS LATCHED, ARITHMETICALLY.** Unlatched -- a row every N frames --
    an empty room writes `9.41 / 56 = 0.168` rows a second, which is **~14,500
    rows a day** for a house with nobody in it. Latched, the episode count
    measured on the live store since 2026-10-20 is 84 episode starts over
    2.371 days at 60 s granularity, so order tens a day at 6 s granularity
    (results 241 section 4.4 note 1).

    **AND WHY THERE IS A CLOSING ROW.** The opening row says "this started";
    only the closing row says how long it lasted, and resolving the duration
    finer than the 60 s `tick_summary` grid is what brief 241's amendment
    asks for in as many words -- that grid bounds the 2026-10-20 instance
    between 8.1 s and 60 s and cannot do better. The closing row carries the
    episode's FINAL consecutive frame count and its duration.

    **WHAT ADVANCES THE COUNTER, AND WHAT DOES NOT.** Only
    `observe_fresh(..., faces=0)` -- a fresh frame the detector ran on and
    returned an empty list for. A stale tick (`observe_stale`) and a failed or
    imageless detect (`observe_error`) advance NOTHING and reset NOTHING:
    neither is an observation of zero faces on a live frame, and treating
    either as one would make a dead feed look like this fault. They are
    COUNTED instead, on both rows (`stale_ticks`, `detect_errors`), so a reader
    can tell a 300 s stall under a 9.4 Hz feed from one where the feed went
    away in the middle -- which, on the 2026-10-19 instance, is exactly the
    question results 241 had to answer from a different instrument.

    **THE COUNTER HAS NO CEILING TO HIT.** It is a Python `int` incremented by
    one and read back; nothing here raises it to a power, multiplies by it or
    indexes with it, which is the shape task 229's `OverflowError` past 1,024
    consecutive failures had. An empty room runs it to ~813,000 in a day and
    the only consequences are a larger `frames` on one close row and a larger
    `episode_s`.
    """

    def __init__(self, *, store: Any = None, counters: _Counters | None = None,
                 clock: Callable[[], float] = time.monotonic,
                 n: int = N_ZERO_FACE_FRAMES,
                 writer: str = FACES_WRITER) -> None:
        if n < 1:
            raise ValueError(f"N must be at least one frame, not {n!r}")
        self.n = int(n)
        self.counters = counters if counters is not None else _Counters()
        self._clock = clock
        self._out = _Writer(store, self.counters, writer)
        self._episode: _ZeroEpisode | None = None

    # ---- the three kinds of tick -------------------------------------------

    def observe_fresh(self, *, faces: int, slot: Any) -> dict[str, Any] | None:
        """A fresh frame the detector ran on. Returns the row it wrote, or None."""
        if faces > 0:
            return self._close(slot)
        episode = self._episode
        if episode is None:
            episode = self._episode = _ZeroEpisode(started=self._clock())
        episode.frames += 1
        self.counters.zero_face_streak = episode.frames
        self.counters.zero_face_frames += 1
        if episode.latched or episode.frames < self.n:
            return None
        episode.latched = True
        self.counters.zero_face_episodes += 1
        return self._out.write(self._row(FACES_EDGE_OPEN, episode, slot))

    def observe_stale(self) -> None:
        """A tick with no new frame. Counted inside the episode, never an advance."""
        if self._episode is not None:
            self._episode.stale_ticks += 1

    def observe_error(self) -> None:
        """A detect that threw, or a decoder that produced no image."""
        if self._episode is not None:
            self._episode.detect_errors += 1

    # ---- the rows -----------------------------------------------------------

    def _close(self, slot: Any) -> dict[str, Any] | None:
        episode, self._episode = self._episode, None
        self.counters.zero_face_streak = 0
        if episode is None or not episode.latched:
            # A streak that never reached N is not an episode and gets no pair
            # of rows: it is the ordinary case (results 241 section 4.2 --
            # `bytes_last` read 75 at 22:57 and 22:58 with votes advancing by
            # 278 and 300, so an empty single tick is unremarkable).
            return None
        return self._out.write(self._row(FACES_EDGE_CLOSE, episode, slot))

    def _row(self, edge: str, episode: _ZeroEpisode,
             slot: Any) -> dict[str, Any]:
        frame = getattr(slot, "frame", None)
        age_ms = getattr(slot, "frame_age_ms", None)
        age_s = getattr(slot, "age_s", None)
        return {
            EVENT: FACES_ZERO_FACE,
            FACES_EDGE: edge,
            FACES_ZERO_FRAMES: episode.frames,
            FACES_ZERO_THRESHOLD: self.n,
            FACES_EPISODE_S: round(self._clock() - episode.started, 3),
            FACES_ZERO_STALE_TICKS: episode.stale_ticks,
            FACES_ZERO_DETECT_ERRORS: episode.detect_errors,
            # THE FRAME'S AGE AND IDENTITY, which is the pair brief 241 asks
            # for. `frame_age_ms` is the Pi's own `X-Frame-Age-Ms` and is
            # **None against an app that serves no such header** (results 31
            # C.5.2: six headers, none a clock) -- null on the row, never 0,
            # because 0 ms would read as a frame captured this instant.
            FACES_ZERO_FRAME_AGE_MS: (None if age_ms is None
                                      else round(float(age_ms), 3)),
            FACES_ZERO_AGE_S: (None if age_s is None else round(float(age_s), 3)),
            FACES_ETAG: getattr(frame, "etag", None),
            FACES_SEQ: getattr(frame, "seq", None),
            FACES_ZERO_SHA16: sha16(getattr(frame, "payload", None)),
            FACES_ZERO_BYTES: getattr(frame, "bytes_len", None),
        }


@dataclass
class _DivergenceEpisode:
    """One stretch of ticks in which a detected face was not embedded."""

    started: float
    ticks: int = 0


class EmbedDivergence:
    """ONE ROW PER TRANSITION of "faces counted" against "faces embedded".

    Brief 241's second instrument, and its second half: the counters go on
    `tick_summary` (the `counters` key `FaceStage.describe()` now publishes),
    and this is the row per transition. The brief's own name for the fault is
    "faces DETECTED AND TRACKED BUT NOT EMBEDDED", measured on the 01:26Z
    instance as two pid-less `tr:` tracks on the roster with `votes` up by 1 in
    60 s against `targets_built` up by 119.

    **WHY THE ROW IS NECESSARY AT ALL AND NOT JUST THE COUNTERS.** The whole
    vote census (`votes_seen`, `votes_cleared`, `votes_lost`, the three bands,
    `votes_lost_no_candidate`) sits inside `if det.embedding is not None:` at
    `track.py:1676-1714`, and the `else` for the other case is a COMMENT with
    no statement under it (`track.py:1715`). So a detection that arrives at the
    tracker with no embedding increments nothing, anywhere, and the sibling
    `continue` for a non-identifiable face at `faces_stage.py`'s
    `identify_stage` increments nothing either. Two cumulative counters a
    minute apart can say that a divergence happened somewhere in that minute;
    only an edge row says when it started and when it stopped.

    **THE STATE IS ONLY RE-READ ON A TICK THAT DETECTED A FACE.** A tick with
    zero detections is not evidence either way about embedding, so it leaves
    the state alone. Without that rule an empty room would flap the latch at
    the frame rate between "no faces, so no divergence" and "a face, and it
    diverged", which is the 14,500-rows-a-day failure in its second form.
    """

    def __init__(self, *, store: Any = None, counters: _Counters | None = None,
                 clock: Callable[[], float] = time.monotonic,
                 writer: str = FACES_WRITER) -> None:
        self.counters = counters if counters is not None else _Counters()
        self._clock = clock
        self._out = _Writer(store, self.counters, writer)
        self._episode: _DivergenceEpisode | None = None

    def observe(self, *, seen: int, embedded: int, why: str | None,
                seen_total: int, embedded_total: int,
                slot: Any = None) -> dict[str, Any] | None:
        """One tick's detections against one tick's embeddings.

        `seen == 0` is not an observation and returns None without touching
        the latch. `why` is the dominant reason from `DIVERGENCE_WHYS`, or
        None when nothing diverged.
        """
        if seen <= 0:
            return None
        unembedded = seen - embedded
        if unembedded > 0:
            self.counters.faces_unembedded += unembedded
            episode = self._episode
            if episode is None:
                episode = self._episode = _DivergenceEpisode(started=self._clock())
                episode.ticks = 1
                self.counters.embed_divergences += 1
                return self._out.write(self._row(
                    FACES_EDGE_OPEN, episode, seen=seen, embedded=embedded,
                    unembedded=unembedded, why=why, seen_total=seen_total,
                    embedded_total=embedded_total, slot=slot))
            episode.ticks += 1
            return None
        episode, self._episode = self._episode, None
        if episode is None:
            return None
        episode.ticks += 1
        return self._out.write(self._row(
            FACES_EDGE_CLOSE, episode, seen=seen, embedded=embedded,
            unembedded=0, why=None, seen_total=seen_total,
            embedded_total=embedded_total, slot=slot))

    def _row(self, edge: str, episode: _DivergenceEpisode, *, seen: int,
             embedded: int, unembedded: int, why: str | None,
             seen_total: int, embedded_total: int,
             slot: Any) -> dict[str, Any]:
        frame = getattr(slot, "frame", None)
        return {
            EVENT: FACES_EMBED_DIVERGENCE,
            FACES_EDGE: edge,
            FACES_DIV_TICKS: episode.ticks,
            FACES_DIV_SEEN_TICK: seen,
            FACES_DIV_EMBEDDED_TICK: embedded,
            FACES_DIV_UNEMBEDDED: unembedded,
            FACES_DIV_WHY: why,
            # The cumulative pair, which is the SAME quantity as the
            # `faces_seen` / `faces_embedded` counters on
            # `stage_counters.faces` -- one spelling for one number, so a
            # reader joining the row to the minute sampler is comparing the
            # same thing and not two near relatives.
            FACES_DIV_SEEN_TOTAL: seen_total,
            FACES_DIV_EMBEDDED_TOTAL: embedded_total,
            FACES_EPISODE_S: round(self._clock() - episode.started, 3),
            # Identity only, for the join to a `faces.zero_face` row from the
            # same frame. No age and no sha: this row is about the detections,
            # and the frame instrument is the other one.
            FACES_ETAG: getattr(frame, "etag", None),
            FACES_SEQ: getattr(frame, "seq", None),
        }


class FacesInstruments:
    """Both instruments and the counters they share, for one `FaceStage`.

    One object so there is one `_Counters` and one writer, and so
    `FaceStage.__init__` gains one attribute rather than three.
    """

    def __init__(self, *, store: Any = None,
                 clock: Callable[[], float] = time.monotonic,
                 n: int = N_ZERO_FACE_FRAMES,
                 writer: str = FACES_WRITER) -> None:
        self.counters = _Counters()
        self.zero_face = ZeroFaceLatch(store=store, counters=self.counters,
                                       clock=clock, n=n, writer=writer)
        self.divergence = EmbedDivergence(store=store, counters=self.counters,
                                          clock=clock, writer=writer)

    def as_dict(self) -> dict[str, int]:
        return self.counters.as_dict()


__all__ = [
    "DIVERGENCE_WHYS",
    "EmbedDivergence",
    "FacesInstruments",
    "N_ZERO_FACE_FRAMES",
    "ZeroFaceLatch",
    "dominant_why",
    "sha16",
]
