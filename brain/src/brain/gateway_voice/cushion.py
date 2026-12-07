"""Brief 675 (2) and (3): after a dry, playback restarts on a real cushion.

THE FAULT. The gateway hands the socket each piece of a clause the moment the
engine (and the trim) let it out. When the Pi has already run dry -- a short
clause 0 played out before clause 1 arrived, or a trimmed clause 0 whose first
chunk kept 190 ms of speech -- that piece restarts playback on whatever it
holds, and the next chunk is not there when it runs out: 11-28's replies show
mid-word dropouts of 49-302 ms after a 0.7-1.7 s dry (36b759, 1c01c1, 4f54e6,
5c6193, ed2f15, 4160cf) and a 272 ms dry under a 450 ms trim (95a55a).

THE RULE, ONE FOR BOTH. When the Pi is dry (the gateway's own model of its
buffer, `VoiceSession._pace_deadline`, is in the past), a piece is HELD, and
what is held is released together once the audio in hand reaches the next
chunk's arrival at the rate THIS clause's chunks are actually arriving:

    in_hand  = Pi's remaining audio (0 when dry) + held audio
    interval = mean gap between this clause's engine chunks so far
    release  when  in_hand >= (last arrival + interval) - now

At an arrival that is `in_hand >= interval`. Nothing is padded: a clause whose
chunks arrive faster than they play (the usual 1.2-1.5x) releases its first
chunk at once, because one 640 ms chunk already reaches a ~0.46 s arrival.
A trimmed clause 0 holding 190 ms waits for chunk 1 (3). A clause arriving
slower than it plays holds until the cushion covers the next gap (2).

BEFORE A CLAUSE HAS TWO ARRIVALS its own rate is unknown, so the interval is
the most recent rate this process measured (`_LAST_INTERVAL`, the previous
clause's mean gap: the Pi opens one socket per reply, so a per-socket prior
would always be empty at clause 0), and with none at all, the chunk's own
audio -- the real-time rate every untrimmed first chunk was already relying on.

Only a dry Pi holds. A Pi still playing is never held from: withholding a
piece there makes the coming gap earlier and longer, never shorter. A stream
that ends releases what is held (`flush`), so nothing is ever kept.
`BRAIN_VOICE_DRY_CUSHION=0` is the way back (decision 220: on).

BRIEF 675b (3): A CLAUSE'S FIRST CHUNK, TOO, WHEN THE PI WILL BE DRY. The
sentence above holds for a piece in the MIDDLE of a clause, where a gap is a
dropout inside a word. At a clause's FIRST piece it is the other way round:
the replies since 08:05Z on 11-28 show the Pi dry at the c0->c1 hand-over on
8 of 10 and dry again mid-c1 on 8 of 10, because the first 640 ms chunk was
released at once onto a Pi with little or nothing in hand and then ran out
before chunk 1 (the cushion held c1 for <= 30 ms). So a clause's first piece
is held when the Pi is dry OR WILL BE before the next chunk can arrive --
`pi_left + piece < need`, at the previous clause's arrival rate, since this
clause has only the one arrival -- and released when what is in hand reaches
the next arrival. The gap that cannot be avoided then lands between the two
sentences, where a pause belongs, and not inside clause 1's first word. A Pi
with enough in hand (`pi_left + piece >= need`) is never held from.
`BRAIN_VOICE_CUSHION_FIRST_CHUNK=0` is 675's rule exactly (decision 220: on).

BRIEF 675b (5): EVERY HOLD AND EVERY PREDICTED DRY IS LOGGED, per event, on
`events`: `(kind, at, seconds)` on the monotonic clock, `kind` one of
`CUSHION_EVENT_KINDS`. A `hold` is when the cushion started holding and for
how long; a `dry` is a piece that, sent now, leaves the Pi out of audio at
`at` for `seconds` before the next chunk is expected -- predicted whether or
not a hold followed. The trace writes them on the clause row (`cushion`).

BRIEF 694 (1): A TRIMMED FIRST PIECE IS RELEASED WITH THE NEXT. 11-28 22:08Z
on, 91 in-clause dries in 63 of 99 replies, 43 of them between chunk 0 and 1:
the head trim (median 320 ms) left chunk 0 a median 0.28 s and chunk 1 came
~540 ms later. So when the trim has CUT a clause's head, what it let out is
held (`hold_for_next`) until the NEXT engine chunk is in hand, or the clause
has ended (`flush`): never before, by rule, whatever the Pi has. With that
chunk in hand it goes with it, unless the Pi is dry and the two still do not
reach the chunk after at (2)'s interval -- then the cushion's own rule holds
on (on the stored replies that check took the modelled dries from 35 to 17).
An untrimmed first piece goes at once (`wait_next`): 675b (3)'s estimate on
the first piece is the way back, `BRAIN_VOICE_TRIM_WAITS_NEXT=0` (220: on).

BRIEF 694 (2): THE INTERVAL IS THE REAL WAIT. 675's mean gap was pulled to
~275 ms by bursts (two chunks a few ms apart) against a real ~540 ms, so it
released after a median 0.17 ms. The interval is now the SLOWEST of the
clause's last `RECENT_GAPS` non-burst gaps -- a burst being a gap under
`BURST_FRACTION` of the arriving chunk's own audio, which no engine makes at
1.38x -- else the previous clause's figure, else the chunk's own audio. A
stall counts at its full length: on the stored replies a bound at 2x or 3x
the chunk's audio left more dry (21-27 dries, 6.1-9.2 s) than none (17, 6.0 s).

BRIEF 704b STEP 2: A SHORT FIRST PIECE. The voice may make a clause's first
chunks short and growing (`TTS_CHUNK_SCHEDULE` 3,5,8 on the speech box: 240,
400, then 640 ms of audio), where every rule above was derived on chunks all
640 ms long. Three assumptions of that, each now read from the chunks' own
audio:
  (a) the interval was one figure per chunk, whatever the chunk: it is now
      the wait for the chunk EXPECTED NEXT. A gap is kept with the audio of
      the chunk it brought; a gap from a chunk as long as any yet seen is
      scaled to the expected chunk's audio (the engine's time is per frame),
      a shorter one (a clause's last, partial chunk) counts as measured. The
      chunk expected next is the previous clause's chunk at the same place
      (`_LAST_SHAPE`, its chunks but its last), never shorter than the one
      just arrived. The prior carries the audio it was measured on
      (`_LAST_PER_S`). With every chunk the same length every figure is the
      one 694 computed.
  (b) "an untrimmed first piece goes at once" held because one 640 ms chunk
      outlasts the ~0.46 s wait for the next. A first chunk SHORTER than the
      one expected next (`short_head`) goes at once only if it does reach the
      next arrival; otherwise 675b (3)'s first-piece rule holds it until what
      is in hand does.
  (c) "a cut head waits for the next chunk, by rule" held because the trim
      left ~0.28 s of a 640 ms chunk against a ~0.54 s wait. When the chunk it
      cut is shorter than the one expected next, what the trim let out is
      judged the same way as (b) instead: at once if it reaches the next
      arrival, else held until what is in hand does.
A process's first clause has no previous clause, so it is judged as before.
"""

from __future__ import annotations

import os
from typing import Any

DRY_CUSHION_ENV = "BRAIN_VOICE_DRY_CUSHION"
#: BRIEF 675b (3): the first piece of a clause is held on a Pi that WILL be
#: dry, not only one that is. On (decision 220).
FIRST_CHUNK_ENV = "BRAIN_VOICE_CUSHION_FIRST_CHUNK"
_FALSE = ("0", "false", "no", "off")
#: BRIEF 675b (5): what `DryCushion.events` holds, and the row's field order.
CUSHION_HOLD = "hold"
CUSHION_DRY = "dry"
CUSHION_EVENT_KINDS = (CUSHION_HOLD, CUSHION_DRY)
CUSHION_FIELDS = ("kind", "t_ms", "ms")
#: BRIEF 694 (1): a head the trim cut waits for the next chunk. On (220).
TRIM_WAITS_ENV = "BRAIN_VOICE_TRIM_WAITS_NEXT"
#: BRIEF 694 (2): a gap shorter than this share of the arriving chunk's own
#: audio is a burst (the engine alone runs 1.38x real time, so a chunk made in
#: under half its length was buffered, not made), and is never the interval.
#: BRIEF 704b: 0.5 -> 0.2. int8 (748) makes a 640 ms chunk in ~216 ms (0.34
#: of its audio) and the ramp's 400 ms chunk in ~160 ms (0.4): at 0.5 every
#: gap was a burst and a clause measured nothing. A buffered pair is a few ms
#: apart (694's read), far under 0.2 of any chunk.
BURST_FRACTION = 0.2
#: The non-burst gaps the interval is the slowest of: the clause's latest.
RECENT_GAPS = 4
#: Events kept per clause. A clause is a few dozen pieces; this only stops a
#: pathological engine from growing a trace row without bound.
CUSHION_MAX_EVENTS = 64

#: The last clause's measured interval (BRIEF 694: its slowest recent
#: non-burst gap), seconds. Process wide, one TTS engine; written at a
#: clause's end and read as a prior.
_LAST_INTERVAL: float | None = None
#: BRIEF 704b (a): the audio, seconds, of the chunks `_LAST_INTERVAL` was
#: measured on; `None` when unknown (it is then used as it is).
_LAST_PER_S: float | None = None
#: BRIEF 704b (a): the last clause's chunks' audio in seconds, in order, its
#: last (possibly partial) chunk left out: the shape the next clause expects.
_LAST_SHAPE: tuple[float, ...] = ()


def dry_cushion_enabled(env: Any = None) -> bool:
    """`BRAIN_VOICE_DRY_CUSHION`. **On** unless told otherwise."""
    value = (env if env is not None else os.environ).get(DRY_CUSHION_ENV, "")
    return str(value).strip().lower() not in _FALSE


def first_chunk_enabled(env: Any = None) -> bool:
    """`BRAIN_VOICE_CUSHION_FIRST_CHUNK`. **On** unless told otherwise."""
    value = (env if env is not None else os.environ).get(FIRST_CHUNK_ENV, "")
    return str(value).strip().lower() not in _FALSE


def trim_waits_enabled(env: Any = None) -> bool:
    """`BRAIN_VOICE_TRIM_WAITS_NEXT`. **On** unless told otherwise (694)."""
    value = (env if env is not None else os.environ).get(TRIM_WAITS_ENV, "")
    return str(value).strip().lower() not in _FALSE


def last_interval() -> float | None:
    return _LAST_INTERVAL


def last_shape() -> tuple[float, ...]:
    return _LAST_SHAPE


def set_last_interval(value: float | None, *, per_s: float | None = None,
                      shape: tuple[float, ...] = ()) -> None:
    """Tests only, and `DryCushion.close`. Without `per_s` the interval is
    used unscaled, as before 704b; `None` clears the prior and its shape."""
    global _LAST_INTERVAL, _LAST_PER_S, _LAST_SHAPE
    _LAST_INTERVAL = value
    _LAST_PER_S = per_s if value is not None else None
    _LAST_SHAPE = tuple(shape) if value is not None else ()


def _scaled(gap: float, raw_s: float, largest_s: float, to_s: float) -> float:
    """BRIEF 704b (a): a gap brought by a chunk as long as any seen, scaled to
    `to_s` of audio; a shorter chunk's gap (a clause's partial last) as is."""
    if raw_s <= 0.0 or raw_s + 1e-9 < largest_s:
        return gap
    return gap * (to_s / raw_s)


class DryCushion:
    """One clause's arrivals, and the pieces held while the Pi is dry."""

    __slots__ = ("_arrivals", "_await_after", "_bytes_per_s", "_gaps", "_held", "_raws",
                 "_held_bytes", "_hold_started", "_last_raw_s", "_offered", "enabled",
                 "events", "first_chunk", "held_s", "holds", "last_hold", "wait_next")

    def __init__(self, *, bytes_per_s: float, enabled: bool = True,
                 first_chunk: bool = True, wait_next: bool = True) -> None:
        self.enabled = bool(enabled) and bytes_per_s > 0
        #: BRIEF 675b (3): hold this clause's first piece on a Pi that will
        #: run dry before the next chunk, not only on one that already has.
        #: Since 694 only with `wait_next` off (its rule replaces the estimate).
        self.first_chunk = bool(first_chunk)
        #: BRIEF 694 (1): a cut head waits for the next chunk, and an uncut
        #: first piece goes at once. Works with the cushion off as well: it
        #: is a rule on the engine's chunks, not a reading of the Pi.
        self.wait_next = bool(wait_next) and bytes_per_s > 0
        self._bytes_per_s = float(bytes_per_s)
        self._arrivals: list[float] = []
        #: BRIEF 694 (2): this clause's non-burst gaps, seconds, in order;
        #: 704b (a): each with the audio, seconds, of the chunk it brought.
        self._gaps: list[tuple[float, float]] = []
        #: BRIEF 704b (a): every arrived chunk's audio, seconds, in order.
        self._raws: list[float] = []
        #: BRIEF 694 (1): the arrival count the held head waits to pass;
        #: `None` when nothing waits.
        self._await_after: int | None = None
        self._last_raw_s = 0.0
        self._held: list[bytes] = []
        self._held_bytes = 0
        self._hold_started: float | None = None
        #: Has any piece of this clause been offered yet?
        self._offered = False
        #: How many times this clause started holding, and for how long in
        #: total (wall seconds), for the record.
        self.holds = 0
        self.held_s = 0.0
        #: BRIEF 675b (5): `(kind, at, seconds)` per hold and per predicted
        #: dry, monotonic clock. See the module's note.
        self.events: list[tuple[str, float, float]] = []
        #: BRIEF 679 (3): `(started, seconds)` of the hold the pieces just
        #: returned by `offer`/`flush` were released from; `None` when they
        #: were not held. The session reads it as it sends them.
        self.last_hold: tuple[float, float] | None = None

    # -- the engine side --------------------------------------------------

    def arrived(self, raw_bytes: int, now: float) -> None:
        """An engine chunk arrived (before the trim): its time and size."""
        if raw_bytes <= 0 or self._bytes_per_s <= 0:
            return
        raw_s = raw_bytes / self._bytes_per_s
        if self._arrivals:
            gap = float(now) - self._arrivals[-1]
            if gap + 1e-9 >= BURST_FRACTION * raw_s:
                self._gaps.append((gap, raw_s))
        self._arrivals.append(float(now))
        self._raws.append(raw_s)
        self._last_raw_s = raw_s

    def next_chunk_s(self) -> float:
        """BRIEF 704b (a): the audio, seconds, of the chunk expected next: the
        previous clause's chunk at that place (or its longest, past its end),
        never shorter than the chunk just arrived."""
        k = len(self._raws)
        expected = 0.0
        if _LAST_SHAPE:
            expected = _LAST_SHAPE[k] if k < len(_LAST_SHAPE) else max(_LAST_SHAPE)
        return max(expected, self._last_raw_s)

    @property
    def short_head(self) -> bool:
        """BRIEF 704b (b)/(c): the chunk just arrived is shorter than the one
        expected next -- a ramped first piece, not the 640 ms 694 assumed."""
        return bool(self._raws) and self._last_raw_s + 1e-9 < self.next_chunk_s()

    def interval(self) -> float:
        """BRIEF 694 (2): the time the voice model takes to make one chunk on
        this clause -- the slowest of its last `RECENT_GAPS` non-burst gaps;
        with none yet, the previous clause's figure; else the chunk's own
        audio. Never a mean, which bursts pull down.

        BRIEF 704b (a): the wait for the chunk EXPECTED NEXT
        (`next_chunk_s`): gaps and the prior scaled to its audio."""
        to_s = self.next_chunk_s()
        if self._gaps:
            largest = max(self._raws)
            return max(_scaled(g, r, largest, to_s) for g, r in self._gaps[-RECENT_GAPS:])
        if _LAST_INTERVAL is not None:
            if _LAST_PER_S:
                return _LAST_INTERVAL * (to_s / _LAST_PER_S)
            return _LAST_INTERVAL
        return to_s

    def hold_for_next(self) -> None:
        """BRIEF 694 (1): the head trim CUT this clause's head and is about to
        let the rest out. What it lets out is held until the next engine
        chunk is in hand (or the clause ends), and goes with that chunk
        unless a dry Pi would still run out before the one after.

        BRIEF 704b (c): not when the chunk it cut is shorter than the one
        expected next; then what it lets out is judged as a first piece."""
        if self.wait_next and not self.short_head:
            self._await_after = len(self._arrivals)

    def need_s(self, now: float) -> float:
        """Seconds of audio that reach the next chunk's expected arrival."""
        if not self._arrivals:
            return 0.0
        return max(0.0, self._arrivals[-1] + self.interval() - now)

    # -- the socket side --------------------------------------------------

    def offer(self, piece: bytes, *, now: float, pi_left_s: float) -> list[bytes]:
        """The pieces to send now, in order: `[]` while holding."""
        self.last_hold = None
        first = not self._offered
        self._offered = True
        pi_left = max(0.0, pi_left_s)
        if self._await_after is not None:
            # BRIEF 694 (1): a cut head, by rule. Held until the next chunk
            # has ARRIVED; then it and everything held go together.
            if not self._held:
                if self.enabled:
                    in_hand = pi_left + len(piece) / self._bytes_per_s
                    need = self.need_s(now)
                    if in_hand + 1e-9 < need:
                        self._note(CUSHION_DRY, now + in_hand, need - in_hand)
                self.holds += 1
                self._hold_started = now
            self._held.append(piece)
            self._held_bytes += len(piece)
            if len(self._arrivals) > self._await_after:
                self._await_after = None
                # A Pi still playing is never held from (675); a dry one is
                # held on until what is in hand reaches the chunk after.
                if not self.enabled or pi_left > 0.0 or (
                        self._held_bytes / self._bytes_per_s + 1e-9 >= self.need_s(now)):
                    return self._release(now)
            return []
        if not self.enabled:
            return self._release(now) + [piece] if self._held else [piece]
        if first and self.wait_next and not self._held and not self.short_head:
            # BRIEF 694 (1): an untrimmed first piece goes at once. 704b (b):
            # a short one is judged by 675b (3)'s rule below.
            return [piece]
        if not self._held:
            in_hand = pi_left + len(piece) / self._bytes_per_s
            need = self.need_s(now)
            short = in_hand + 1e-9 < need
            if short:
                # Sent now, the Pi runs out at `now + in_hand` and waits for
                # the next chunk: the predicted dry, logged held or not.
                self._note(CUSHION_DRY, now + in_hand, need - in_hand)
            if not short:
                return [piece]
            if pi_left > 0.0 and not (first and self.first_chunk):
                # Mid-clause on a Pi still playing: never held from.
                return [piece]
            self.holds += 1
            self._hold_started = now
            self._held.append(piece)
            self._held_bytes += len(piece)
            return []
        self._held.append(piece)
        self._held_bytes += len(piece)
        in_hand = pi_left + self._held_bytes / self._bytes_per_s
        if in_hand + 1e-9 >= self.need_s(now):
            return self._release(now)
        return []

    def flush(self, now: float | None = None) -> list[bytes]:
        """The stream ended: whatever is held goes, nothing is kept."""
        self.last_hold = None
        self._await_after = None
        return self._release(now)

    def drop(self) -> None:
        """A cancel: what is held was never the Pi's."""
        self._held.clear()
        self._held_bytes = 0
        self._await_after = None

    def close(self) -> None:
        """The clause is over: its measured interval becomes the next prior.
        A clause with no non-burst gap measured nothing and leaves it.

        BRIEF 704b (a): the figure is for the clause's longest chunk, which it
        carries, and the clause's chunks but its last become the shape."""
        if self._gaps:
            largest = max(self._raws)
            value = max(_scaled(g, r, largest, largest) for g, r in self._gaps[-RECENT_GAPS:])
            set_last_interval(value, per_s=largest, shape=tuple(self._raws[:-1]))

    @property
    def holding(self) -> bool:
        return bool(self._held)

    def rows(self, t0: float) -> list[list[Any]]:
        """`events` as the trace writes them: `CUSHION_FIELDS`, milliseconds
        on the reply's own clock (`t0`, monotonic)."""
        return [[kind, round((at - t0) * 1000.0, 3), round(seconds * 1000.0, 3)]
                for kind, at, seconds in self.events]

    def _note(self, kind: str, at: float, seconds: float) -> None:
        if len(self.events) < CUSHION_MAX_EVENTS:
            self.events.append((kind, float(at), max(0.0, float(seconds))))

    def _release(self, now: float | None) -> list[bytes]:
        out, self._held, self._held_bytes = self._held, [], 0
        if out and now is not None:
            started = self._hold_started if self._hold_started is not None else now
            self.held_s += max(0.0, now - started)
            self._note(CUSHION_HOLD, started, now - started)
            self.last_hold = (started, max(0.0, now - started))
        self._hold_started = None
        return out
