"""**Bytes of microphone audio that ARRIVED at the gateway.** Task 39 Part E.

WHY THIS EXISTS, AND WHAT COULD NOT BE MEASURED WITHOUT IT

`VoiceSession.on_binary` is where the body's PCM lands and, until this module,
**it counted nothing**. The two numbers on the `turn_marks` row that look like
they might be this are not: `pcm_bytes` and `pcm_seconds` are the SPEAKER side,
"what actually left through `send_bytes`" (`session.py:_audio_ms`), and
`SttSessionClock` counts only the bytes that reached the STT engine socket --
after three guards, after `_ensure_stt`, and not at all on a socket whose STT
open failed.

Because of that gap the only ingest measurement available on 2026-09-15 was the
KERNEL's socket counters (`ss -tni` on the voice socket: 28.3 kB/s sustained
with nobody speaking, 67 MB cumulative -- `bench/39/gx10-1/partA/
01-mic-ingest-rate.txt`). That measures a box, not a session, and it cannot be
read from a window without shelling into the host.

AND IT IS THE HALF OF THE MUTE CLAIM THE BODY CANNOT MAKE. Task 39 Part D's
mute test asserts that **the body does not call send** -- one send path, zero
sends, 50 counted drops. That is the body's half and it is honest about its
limit, in its own docstring: what it does not prove is that **nothing arrives**.
Ryan's privacy claim is the second one. This counter is the instrument that
makes "with mute set, no audio at all leaves the body" a measurement at the
receiving end rather than an inference from the sender's own bookkeeping.

WHERE IT IS COUNTED, AND WHY THAT IS THE FIRST STATEMENT OF `on_binary`

    async def on_binary(self, data: bytes) -> None:
        self.ingest.note(len(data))      # <- before every guard
        if self.closed or not data:
            return
        ...

The subject is **arrival on the wire**, not acceptance by a consumer. A frame
dropped because the session is closing, an empty keepalive frame, an odd
trailing byte: every one of them is audio that left the robot and reached this
process, and a counter that skipped them would answer "did the gateway like
this frame" while being read as "did anything arrive". `tests/rules/
test_mic_ingest.py` walks the real `on_binary` body with `ast` and asserts the
`note` call is the first statement, because a counter one guard lower is a
counter that reads zero for a muted body AND for a closing one.

The guards' own outcome is not lost: `note_dropped` records what a guard then
discarded, so `bytes` and `dropped_bytes` together say "this much arrived, this
much of it was not audio we used" without either number being a fiction.

**ZERO IS DISTINGUISHABLE FROM NOT MEASURED, AT THREE LEVELS.** CLAUDE.md's
rule is that a counter reading zero must say whether the zero is correct or
untested, and this is the third instrument in this repo to be built after that
rule rather than corrected by it.

  * `voice.mic_ingest` is `null` on `/health` when the gateway is not mounted
    at all (`BRAIN_VOICE_ENABLED=0`). Nothing was measured, and the field says
    so by being absent-valued rather than by reading 0.
  * `measured_s` is the total time counters on this process have been ARMED.
    A registry reading `{"bytes": 0, "measured_s": 0.0}` has never had a socket
    open; `{"bytes": 0, "measured_s": 812.4}` is thirteen minutes of measured
    silence, which is a finding.
  * per socket, `armed_s` against `bytes`. A socket armed 20 s ago that has
    received nothing reports `armed_s: 20.0, bytes: 0, silent_s: 20.0` -- and
    `silent_s` equals `armed_s` exactly when no byte has EVER arrived, which is
    the one case a "time since last frame" counter would otherwise report as a
    healthy small number by starting its clock at the first frame.

A WINDOW READS IT IN ONE CALL. `GET /health` -> `voice.mic_ingest` carries the
process totals, the live rate, and one row per open socket. No second endpoint,
no log scrape, no `ss`. The rate is over a bounded trailing window
(`RATE_WINDOW_S`) rather than since-arming, because "is audio flowing right
now" is the question a mute window asks, and a mean over a ten-minute socket
answers it a hundred times too slowly.

THE PI OPENS ONE SOCKET PER TTS REPLY (contract 2.3), and those sockets carry
no microphone audio at all. Their counters are real and read zero, which is
correct: `mic_sockets` counts the ones that have ever received a byte, so the
zeros are visible as zeros and not mistaken for a broken microphone.

**A ZERO IS NOT A ROLE, AND ONE READER OF THIS MODULE FORGOT THAT.** The two
kinds of socket are byte-identical at the handshake (contract 1: no hello, no
configuration message; the Pi builds both URLs with one `_realtime_url()`), so
"has it received a byte" is the only thing that ever separated them here -- and
it separates them only AFTER the microphone's first audio. Task 46 item 3 read
`open_mics()` as "a voice session is open" and got 0 for the first 70 minutes
of every session, which was exactly the window it existed to warm. The role is
now taken where `VoiceSession.start` has always taken it, from the first
payload, and as a negative: `MicIngest.note_tts` / `is_mic` / `IngestRegistry
.open_mics` carry the argument.
"""

from __future__ import annotations

import datetime as _dt
import threading
import time
from collections import deque
from typing import Any

from ..row_keys import MIC_INGEST_EVENT

__all__ = [
    "INGEST",
    "MIC_INGEST_EVENT",
    "MicIngest",
    "IngestRegistry",
    "QUIET_S",
    "RATE_WINDOW_S",
    "SAMPLE_RATE",
    "build_mic_ingest_row",
]

#: Contract 2.1: the body sends PCM16LE mono at 16 kHz. Two bytes a frame, so
#: `seconds = bytes / (2 * SAMPLE_RATE)`. Written out here rather than derived
#: from the TTS engine's rate, which is 24 kHz and is the OTHER direction --
#: the `turn_marks` row's `pcm_seconds` is at 24 kHz and this one is at 16, and
#: a reader that mixed them would be 1.5x wrong with nothing to show for it.
SAMPLE_RATE = 16000

#: The trailing window `rate_bps` is measured over, in seconds, and the bucket
#: width the events are folded into. Ten one-second buckets: bounded memory per
#: socket whatever the frame size, and long enough that a 64 ms frame cadence
#: is not visible as ringing in the number a window reads.
RATE_WINDOW_S = 10.0
BUCKET_S = 1.0

#: No byte for this long and the socket is reported `quiet`. Chosen against the
#: measurement this counter exists to replace: the deployed microphone streams
#: continuously and speech-independently at 28.3 kB/s (`bench/39/gx10-1/partA/
#: 01-mic-ingest-rate.txt`), so a full second with nothing is already three
#: orders of magnitude off the normal cadence and does not need a tolerance.
QUIET_S = 1.0

#: How many open sockets `IngestRegistry.snapshot` lists individually. The Pi
#: opens one socket per reply, so a busy minute can hold a dozen; the list is
#: bounded so `/health` cannot grow without limit, and `open` beside `listed`
#: is what makes the truncation visible rather than silent.
MAX_LISTED = 8


def _iso(epoch_s: float) -> str:
    """The store's timestamp format: UTC ISO 8601 with milliseconds."""
    stamp = _dt.datetime.fromtimestamp(epoch_s, _dt.UTC)
    return stamp.isoformat(timespec="milliseconds").replace("+00:00", "Z")


class MicIngest:
    """One socket's arrival counter. Armed when the socket opens, not at the
    first byte -- see the module docstring's third level of "measured".

    Every method is synchronous and takes no lock of its own beyond the
    registry's: `note` is called once per inbound frame on the event loop, and
    a counter that could block the microphone path would be a worse fault than
    the one it measures.
    """

    __slots__ = (
        "session_id", "socket_id", "armed_at", "armed_wall",
        "frames", "bytes_", "dropped_frames", "dropped_bytes",
        "tts_requests",
        "first_byte_at", "last_byte_at", "_buckets", "closed_at",
    )

    def __init__(
        self,
        session_id: str,
        socket_id: str,
        *,
        now: float | None = None,
        now_wall: float | None = None,
    ) -> None:
        self.session_id = session_id
        self.socket_id = socket_id
        #: `time.monotonic()` at arming. Every elapsed number here is measured
        #: from it, so "how long has this been listening" is answerable before
        #: a single byte has arrived -- which is the muted case.
        self.armed_at = time.monotonic() if now is None else float(now)
        #: The same instant on the wall clock, so a window can join this row to
        #: the robot's journal. Both are kept because neither alone can do it.
        self.armed_wall = time.time() if now_wall is None else float(now_wall)
        self.frames = 0
        self.bytes_ = 0
        self.dropped_frames = 0
        self.dropped_bytes = 0
        #: `tts` requests (contract 4.2) this socket has carried. **The only
        #: thing on the wire that names a socket's ROLE**, and the whole of
        #: `is_mic`'s negative -- see it and `IngestRegistry.open_mics`.
        self.tts_requests = 0
        self.first_byte_at: float | None = None
        self.last_byte_at: float | None = None
        self.closed_at: float | None = None
        #: `(bucket_index, bytes)` for the trailing window, newest last.
        self._buckets: deque[list[float]] = deque()

    # -- the two writes -----------------------------------------------------

    def note(self, n_bytes: int, *, now: float | None = None) -> None:
        """One binary frame ARRIVED, whatever happens to it next.

        Called as the first statement of `VoiceSession.on_binary`. A zero-length
        frame still counts as a frame: the Pi's keepalive behaviour is part of
        what this measures, and "28 frames a second carrying nothing" and
        "nothing at all" are different findings.
        """
        at = time.monotonic() if now is None else float(now)
        n = int(n_bytes)
        self.frames += 1
        self.bytes_ += n
        if n and self.first_byte_at is None:
            self.first_byte_at = at
        if n:
            self.last_byte_at = at
        self._fold(at, n)

    def note_dropped(self, n_bytes: int) -> None:
        """A guard in `on_binary` discarded this much of what had arrived.

        Never subtracted from `bytes_`: the subject of this counter is the
        wire, and audio that arrived and was discarded still left the robot.
        """
        self.dropped_frames += 1
        self.dropped_bytes += int(n_bytes)

    def note_tts(self) -> None:
        """A `tts` request ARRIVED on this socket. The first statement of
        `VoiceSession.on_tts`, for the same reason `note` is `on_binary`'s.

        **This is the role signal.** The Pi opens one socket per reply
        (contract 2.3) and that socket exists to carry a `tts`: `CortexTtsSession
        ._ensure_open` sends `{"type":"tts",...}` in the same `async with` block
        as the `websockets.connect` that opened it (`robot/src/rrrobot/voice/
        cortex_client.py:514-540`), so it arrives one loopback RTT after the
        handshake. The Pi's microphone socket never sends one at all.
        """
        self.tts_requests += 1

    def is_mic(self) -> bool:
        """Is this socket a MICROPHONE -- **including before its first byte**?

        Read `IngestRegistry.open_mics` for why this is presumption-then-
        falsification rather than a byte test. In one line: a socket is a
        microphone until it proves otherwise, and the only proof is a `tts`
        request on a socket that has never carried one audio frame.

        `frames`, not `bytes_`: a frame of 20 ms of keepalive zeros (contract
        2.1) is audio arriving on a microphone and adds nothing to `bytes_`.
        A socket that has ever carried one is a microphone whatever else it
        later does, which is what keeps a one-socket dev client -- Cortex's
        original topology, where STT and TTS shared a session -- counted.
        """
        return self.frames > 0 or self.tts_requests == 0

    def close(self, *, now: float | None = None) -> None:
        """The socket is gone. Freezes `armed_s` so a closed counter's row does
        not keep growing while it waits to be written."""
        if self.closed_at is None:
            self.closed_at = time.monotonic() if now is None else float(now)

    # -- the reads ----------------------------------------------------------

    def _fold(self, at: float, n: int) -> None:
        index = int((at - self.armed_at) // BUCKET_S)
        if self._buckets and self._buckets[-1][0] == index:
            self._buckets[-1][1] += n
        else:
            self._buckets.append([float(index), float(n)])
        self._trim(index)

    def _trim(self, index: float) -> None:
        oldest = index - (RATE_WINDOW_S / BUCKET_S)
        while self._buckets and self._buckets[0][0] < oldest:
            self._buckets.popleft()

    def armed_s(self, now: float | None = None) -> float:
        end = self.closed_at if self.closed_at is not None else (
            time.monotonic() if now is None else float(now))
        return max(0.0, end - self.armed_at)

    def rate_bps(self, now: float | None = None) -> float:
        """Bytes a second over the trailing `RATE_WINDOW_S`.

        The denominator is the window or the time since arming, whichever is
        SHORTER, so a socket two seconds old that has taken 56 kB reports
        28,000 B/s and not 5,600 -- a fresh socket must not read as five times
        quiet just because the window has not filled.
        """
        at = (self.closed_at if self.closed_at is not None
              else (time.monotonic() if now is None else float(now)))
        index = int((at - self.armed_at) // BUCKET_S)
        self._trim(index)
        total = sum(bucket[1] for bucket in self._buckets)
        if not self._buckets:
            return 0.0
        # THE DENOMINATOR IS THE SPAN THE RETAINED BUCKETS ACTUALLY COVER, from
        # the START of the oldest one to `at` -- not the nominal window.
        #
        # It was `min(RATE_WINDOW_S, ...)`, and that over-reported by about a
        # tenth. `_trim` drops buckets STRICTLY BELOW `index - 10`, so it keeps
        # eleven: ten whole ones and the partial current one. Eleven buckets'
        # bytes over a ten-second denominator reads high by up to 11/10, and by
        # ~10.5/10 on average.
        #
        # FOUND BY READING THE INSTRUMENT AGAINST ITSELF on 2026-09-15: against
        # the live microphone the cumulative figures said exactly real time
        # (2,424,832 B over 75.975 s = 31,916 B/s, and audio_s/armed_s 0.997)
        # while `rate_bps` on the same read said 35,020. Both cannot be true.
        # The cumulative pair was right; this was 9.7 % high.
        #
        # Computing the span from the buckets held makes the two agree however
        # many buckets `_trim` leaves, so the same fault cannot return through a
        # change to the trim.
        oldest_index = self._buckets[0][0]
        covered = (at - self.armed_at) - oldest_index * BUCKET_S
        # The floor stays: a socket 24 microseconds old that has taken one
        # frame must read as its frame over a bucket, not over 24 microseconds
        # (the 132,100,444 B/s of `test_the_mean_says_not_yet...`). Removing it
        # while fixing the numerator put that fault straight back, and that
        # test caught it in the same minute.
        span = max(BUCKET_S, min(covered, self.armed_s(at)))
        return round(total / span, 1) if span > 0 else 0.0

    def silent_s(self, now: float | None = None) -> float:
        """Seconds since the last byte -- or since ARMING when none has ever
        arrived, which is the reading that makes a muted socket unmistakable."""
        at = (self.closed_at if self.closed_at is not None
              else (time.monotonic() if now is None else float(now)))
        since = self.last_byte_at if self.last_byte_at is not None else self.armed_at
        return max(0.0, at - since)

    def seconds(self) -> float:
        """The arrived bytes as seconds of 16 kHz mono PCM16."""
        return round(self.bytes_ / (2.0 * SAMPLE_RATE), 3) if SAMPLE_RATE else 0.0

    def snapshot(self, now: float | None = None) -> dict[str, Any]:
        """One socket's row, for `/health`, the `turn_marks` row and the
        close row. One shape everywhere: three readers of one dict cannot
        disagree about a key the way three hand-built dicts can."""
        at = time.monotonic() if now is None else float(now)
        armed = self.armed_s(at)
        return {
            "session_id": self.session_id,
            "socket_id": self.socket_id,
            "armed_ts": _iso(self.armed_wall),
            "armed_s": round(armed, 3),
            "open": self.closed_at is None,
            "frames": self.frames,
            "bytes": self.bytes_,
            "seconds": self.seconds(),
            "rate_bps": self.rate_bps(at),
            # `None`, not a number, below one bucket of armed time. A mean over
            # 24 microseconds of socket is 132,100,444 B/s -- which is what
            # `/health` printed the first time this block was read for real
            # (2026-09-15 06:46Z) -- and a window comparing that against the
            # 28.3 kB/s the microphone actually streams would read four orders
            # of magnitude and act on it. `rate_bps` answers the same question
            # with a floored denominator; this one says "not yet" instead of
            # saying something false.
            "mean_bps": (round(self.bytes_ / armed, 1)
                         if armed >= BUCKET_S else None),
            "silent_s": round(self.silent_s(at), 3),
            "quiet": self.silent_s(at) >= QUIET_S,
            "dropped_frames": self.dropped_frames,
            "dropped_bytes": self.dropped_bytes,
            #: The role signal and the verdict it feeds, in the record. A
            #: `/health` read that says "no voice session" while a socket is
            #: open has to be able to say WHICH of the two this socket was;
            #: without these the reading is `bytes: 0` and a guess.
            "tts_requests": self.tts_requests,
            "mic": self.is_mic(),
        }


class IngestRegistry:
    """Every counter this process has armed, open and closed.

    **Closed sockets are not forgotten.** `app.state.voice_sessions` discards a
    session the moment its socket goes, so a health read built from that set
    alone would report zero for a process that had just taken 67 MB. The
    registry keeps the TOTALS of closed counters (not the objects), so
    `bytes` is cumulative for the life of the process and `measured_s` with it.

    Locked for the reason `heard.HeardRegistry` is: the writer is the voice
    gateway's task and the reader is an HTTP handler, they are on one loop
    today, and the type should not depend on that staying true.
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._open: list[MicIngest] = []
        self.armed = 0
        self.closed = 0
        self._closed_bytes = 0
        self._closed_frames = 0
        self._closed_dropped_bytes = 0
        self._closed_measured_s = 0.0
        self._closed_mic_sockets = 0

    def open(self, session_id: str, socket_id: str, **kw: Any) -> MicIngest:
        counter = MicIngest(session_id, socket_id, **kw)
        with self._lock:
            self.armed += 1
            self._open.append(counter)
        return counter

    def close(self, counter: MicIngest, *, now: float | None = None) -> None:
        counter.close(now=now)
        with self._lock:
            if counter in self._open:
                self._open.remove(counter)
            self.closed += 1
            self._closed_bytes += counter.bytes_
            self._closed_frames += counter.frames
            self._closed_dropped_bytes += counter.dropped_bytes
            self._closed_measured_s += counter.armed_s()
            if counter.bytes_:
                self._closed_mic_sockets += 1

    def open_mics(self) -> int:
        """Open MICROPHONE sockets, **byteless ones included**. The in-process
        "a voice session is open" signal.

        TASK 46 ITEM 3, for `context/warm_loop.py:PeriodicWarm.open_mics`. The
        periodic prefix warm may only fire while a voice session is open, and
        the authority for that is this registry rather than the `/health` dict
        rendered from it: the counter is armed in `VoiceSession.__init__` when
        the socket opens and closed in the session's teardown, so it cannot
        outlive a socket, and a reader inside the process has it without an
        HTTP round trip.

        **IT WAS `sum(1 for c in self._open if c.bytes_)`, AND THAT TEST WAS
        WRONG. DO NOT RESTORE IT.** `bytes_` is cumulative and never
        subtracted, so the test reads "this socket has received audio AT SOME
        POINT", and every socket is born failing it. Between the socket
        opening and its first audio this returned 0, the warm loop held on
        "no voice session", and the loop did nothing at all.

        **That is exactly the 70 minutes that ordered the warm.** The 2,813 ms
        first call of 2026-09-19T00:39:45Z came 70 minutes after the
        23:29:37Z restart; the counter armed at that restart had taken no
        audio, because Ryan's 00:39 utterance WAS its first audio -- so the
        byte test read 0 for all 70 minutes and the instrument built to
        prevent that call would not have fired once before it. Measured again
        on the build that shipped: brain up 01:14:03Z, the socket open at
        01:14:07, and at 01:17:42Z the loop stood at 44 ticks, **0 warms**,
        held "no voice session" x43 with `bytes 0, frames 0` on an open
        socket. A guard that holds in precisely the situation it was built
        for is not a guard.

        **Nor is it `len(self._open)`, and that is why this is not a revert.**
        The Pi opens one socket per REPLY as well as the microphone's
        (contract 2.3, `MAX_LISTED` above), and counting those would warm on
        the reply path. The byte test was a wrong ANSWER to a real question.

        **THERE IS NO ROLE SIGNAL AT OPEN TIME. Checked, not assumed.**
        Contract 1 has no session hello, no version negotiation and no
        configuration message -- "the first thing either side sends is
        payload" -- and the Pi builds BOTH sockets' URLs from the one
        `_realtime_url()` (`robot/src/rrrobot/voice/cortex_client.py:71-77`,
        called at `:123` for the microphone and `:301` for each reply), so the
        two are byte-identical at the handshake, headers and query alike.
        `drive`/`speak`/`driven_ok`/`vad` on the socket-open log line are the
        brain's own defaults on both. `VoiceSession.start` has carried the
        same finding since task 10 Part A.2 and defers the STT open to the
        first payload for it.

        **So the role is taken from the first payload, as a NEGATIVE.** A
        socket is presumed a microphone the instant it opens and is struck off
        only by proving itself a reply socket -- a `tts` request (contract
        4.2) on a socket that has never carried one audio frame
        (`MicIngest.is_mic`). The presumption is right for the whole of a
        quiet session, which is the case that matters here; a reply socket
        falsifies it one loopback RTT after connect, because `CortexTtsSession
        ._ensure_open` sends its `tts` in the same block as the `connect`
        (`cortex_client.py:514-540`). The residual is that RTT, during which a
        reply socket counts as a microphone -- and a reply socket is open
        because a reply is being produced, which is a voice session by any
        reading and which `runs_in_flight` guards immediately after this.

        Locked like every other read here: the writer is the gateway's task
        and this reader is the warm loop's.
        """
        with self._lock:
            return sum(1 for counter in self._open if counter.is_mic())

    def clear(self) -> None:
        """A test's reset. The process never calls it."""
        with self._lock:
            self._open.clear()
            self.armed = self.closed = 0
            self._closed_bytes = self._closed_frames = 0
            self._closed_dropped_bytes = 0
            self._closed_measured_s = 0.0
            self._closed_mic_sockets = 0

    def snapshot(self, now: float | None = None) -> dict[str, Any]:
        """**The one call a window makes.** Process totals, the live rate, and
        a bounded list of the open sockets."""
        at = time.monotonic() if now is None else float(now)
        with self._lock:
            live = list(self._open)
            armed, closed = self.armed, self.closed
            base_bytes = self._closed_bytes
            base_frames = self._closed_frames
            base_dropped = self._closed_dropped_bytes
            base_measured = self._closed_measured_s
            base_mics = self._closed_mic_sockets
        rows = [counter.snapshot(at) for counter in live]
        total_bytes = base_bytes + sum(r["bytes"] for r in rows)
        measured_s = base_measured + sum(r["armed_s"] for r in rows)
        mic_sockets = base_mics + sum(1 for r in rows if r["bytes"])
        return {
            #: Counters ever armed, and how many are open now. `armed: 0` is
            #: the "nothing was measured" reading that a bare `bytes: 0` is not.
            "armed": armed,
            "closed": closed,
            "open": len(rows),
            #: Sockets that have ever received a byte. The Pi's per-reply TTS
            #: sockets never do, so this separates "no microphone" from "several
            #: sockets, none of them the microphone".
            "mic_sockets": mic_sockets,
            #: **The number the periodic prefix warm's "a voice session is
            #: open" guard reads** (`open_mics`), on the open sockets only.
            #: It is NOT `mic_sockets`: that one is cumulative and needs a
            #: byte, this one is live and needs only a socket that has not
            #: identified itself as a reply. Both are here because a reader
            #: asking "why has the warm never fired" was left with `bytes: 0`
            #: and no way to tell a silent microphone from a TTS socket.
            "open_mics": sum(1 for r in rows if r["mic"]),
            "bytes": total_bytes,
            "frames": base_frames + sum(r["frames"] for r in rows),
            "seconds": round(total_bytes / (2.0 * SAMPLE_RATE), 3),
            "dropped_bytes": base_dropped + sum(r["dropped_bytes"] for r in rows),
            #: THE FIELD THAT MAKES A ZERO READABLE. Seconds of armed counter
            #: this process has accumulated. `bytes: 0` with `measured_s: 0.0`
            #: is untested; `bytes: 0` with `measured_s: 812.4` is a finding.
            "measured_s": round(measured_s, 3),
            "rate_bps": round(sum(r["rate_bps"] for r in rows), 1),
            "listed": min(len(rows), MAX_LISTED),
            "sessions": sorted(rows, key=lambda r: -r["bytes"])[:MAX_LISTED],
        }


#: One per process, the way `FLOOR` and `HEARD` are. The gateway's sockets are
#: built in a request handler and `/health` is served from another, so there is
#: no object both already hold.
INGEST = IngestRegistry()


def build_mic_ingest_row(
    counter: MicIngest,
    *,
    reason: str,
    now_wall: float | None = None,
) -> dict[str, Any]:
    """One `ledger` row per socket, written when the socket closes.

        select json from ledger where source='gateway'
          and json_extract(json,'$.event')='mic_ingest'

    Why a row and not only `/health`: `/health` is the live reading and dies
    with the process, and the question this counter exists to answer -- "was
    the robot muted, and did anything still arrive" -- is asked about a window
    that has already happened. `reason` is how the socket ended, taken from the
    same string the `turn_marks` row's `reason` carries.

    A socket that received nothing still writes a row. That is the whole point:
    the row IS the measured zero, and a writer that skipped it would leave the
    muted case indistinguishable from a socket that never opened.

    **WHO READS IT, AND WHAT DOES NOT.** `GET /api/ledger` serves any row in the
    table and the query above is the whole read surface; the mute window of
    task 39 Part F is the first consumer, and the results file is the second.
    **Nothing in the running brain decides anything on these rows**, and that is
    recorded here rather than implied -- the same sentence `body/telemetry.py`
    writes about `state.body_pose`, and for the same reason: a row written with
    no reader is a row nobody notices has stopped. The LIVE read is
    `/health`'s `voice.mic_ingest`, which is `IngestRegistry.snapshot` and not
    this row.
    """
    row = dict(counter.snapshot())
    row["event"] = MIC_INGEST_EVENT
    row["reason"] = str(reason or "")
    row["ts"] = _iso(time.time() if now_wall is None else float(now_wall))
    return row
