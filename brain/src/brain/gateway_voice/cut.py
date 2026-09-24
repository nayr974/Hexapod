"""**The cut, measured.** Task 47's instrument, and nothing else.

WHAT COULD NOT BE MEASURED, AND WHY IT MATTERS TONIGHT

`docs/results/47` established that the gateway commits while speech is still
present: 91 % of Ryan's turns end on the `silence:0.35` path, `eos -> commit`
is 352.0 ms -- the VAD window itself and not a millisecond more -- and across
356 turns **not one shows a second of trailing silence**. The STT is still
emitting words when the commit goes out.

**THE WINDOW IN THAT SENTENCE IS HISTORY (2026-09-24).** Ryan raised
`BRAIN_VOICE_MIN_SILENCE_S` from 0.35 to 0.5 on 2026-09-24 -- "yes .5 sounds
good, I was going to bring that up actually" -- after this instrument's own
reading that he was still speaking when the robot committed on **at least
9.8 % of turns (31 of 316, 26 of them still voiced at the last frame of the
window, so a floor)**, `bench/83/gx10-1/in-flight.md:296-318`. The live path
label is `silence:0.50` and the live window is **511.977 ms**, one measured
reading on the `turn_marks` row stamped **2026-09-24T05:57:48.708Z, n = 1**
(the VAD's 512-sample window rounds 0.5 s up to 8,192 samples). Results 47's
finding is unchanged in kind -- the commit still lands inside speech -- and
only the number it was measured at has moved.

But **the cut itself has never been measured.** Partials are retained nowhere:
`turn_end.py:313-330` keeps `latest_text` and a word high-water mark, and
`:527-541` clears both on every `_reset_turn`. So no row on disk says how many
words the commit threw away, and the size of the loss is unknown.

AND TWO CAUSES REMAIN INDISTINGUISHABLE. Either Silero is calling silence
early, or the SHELL is stopping voiced audio early -- and both produce a
trailing silence of ~0, which is every number results 47 has. **Only voiced
energy after the commit separates them:**

* Silero calling early  -> the microphone kept delivering voiced audio and the
  probability series stays high (or the RMS does) across the commit.
* the shell stopping early -> the RMS collapses at or before the commit and
  there is nothing there for Silero to have been wrong about.

That is why `CUT_RMS` exists and why the window deliberately runs **0.5 s past
a commit that has already gone out**. `CUT_PROB` alone cannot answer it: it is
Silero's own opinion, and Silero's opinion is the thing under suspicion.
Nothing may be tuned until this row exists, because every candidate lever
costs the latency task 46 just bought.

--------------------------------------------------------------------------
THE WHOLE RISK: THIS SITS ON THE LIVE VOICE PATH AND MUST NOT PERTURB IT
--------------------------------------------------------------------------

An instrument that costs what it measures is worthless, and one that changed
turn timing would invalidate results 46's numbers too. Four commitments, each
enforced by the shape of the code rather than by care:

1. **PER AUDIO FRAME: ONE `deque.append` AND ONE FLOAT COMPARE.** `note()` is
   the entire audio-path cost and it is called from inside `SileroVad.feed`'s
   window loop, on a frame the ONNX session has ALREADY been run on. The one
   number computed there that would not otherwise exist is the frame's RMS,
   which is `np.sqrt(np.mean(w*w))` over 512 float32 -- roughly a microsecond
   against the tens of microseconds `InferenceSession.run` costs on the same
   512 samples. No allocation beyond the tuple, no I/O, no lock, no await.

2. **PER COMMIT: FIVE ATTRIBUTE ASSIGNMENTS, AFTER THE COMMIT IS ALREADY
   SCHEDULED.** `mark_commit` copies nothing, slices nothing, counts no words
   and formats no string -- it stores the partial's text by reference and
   reads `self._frames[-1][0]`, an O(1) deque index. `session._request_commit`
   calls it AFTER `self._spawn(self._commit(), ...)`, so the commit task is on
   the loop's ready queue before this instrument runs at all. It cannot delay
   the commit, and everything downstream of the commit -- the final, the
   submit, the first token -- is downstream of that scheduling.

   The one exception, and it is once per TURN rather than once per frame: the
   frame that covers `commit + post_s` closes the window, which is `list()`
   over a deque of at most 50 tuples -- fifty pointer copies, about a
   microsecond, half a second after the commit, the final and the first token
   have all gone out. Every slice, rounding and word count stays in `take`.

3. **ALL THE REST OF THE WORK IS IN `take()`, OFF BOTH PATHS.** Slicing,
   rounding, word counting and row building happen once per turn, in
   `session._write_cut_row`, which runs after `_finish_turn` has already
   written the `turn_marks` row. That is not the audio path and not the turn
   path; it is the bookkeeping that follows both.

4. **THE BUFFER CANNOT GROW.** `collections.deque(maxlen=CAPACITY)`:
   `ceil(pre/frame) + ceil(post/frame) + 2` = 50 frames = 1.6 s, rolling, so a
   turn whose `_finish_turn` is minutes away holds 50 tuples and not one more,
   and at most two closed windows wait beside it. A socket with no VAD holds
   nothing at all.

WHY THE ROW IS ALLOWED TO WAIT, AND WHAT BOUNDS THE WAIT. On the DEPLOYED
topology the microphone socket is `drive=0`, and `_emit_final` ends such a
turn the moment the engine's final comes back ("nothing further happens on
this socket for this turn"). So `_finish_turn` runs a few hundred
milliseconds after the commit and a window taken there would carry ~0.1 s of
post-commit audio on every single turn -- it could never answer the question
it was built for. `session._write_cut_row` therefore waits, off both paths,
for the tap to close the window: at most `post_s` plus a small slack of wall
time, polling, and it stops early when the window closes, when the socket
closes, or when the deadline passes. It then writes what it has. **The turn,
the final and the reply are already finished before that task starts**, so
the wait costs the voice path nothing; it is a row that lands a moment later.

WHAT HAPPENS WHEN THE BUFFER IS SHORT OR THE TURN ENDS EARLY. The row records
what it has and **says so**: `pre_have_s` and `post_have_s` are the spans
actually covered, `complete` is the one-bit read, and `short` names which end
fell short (`"pre"`, `"post"`, `"vad"`). **Nothing is ever padded with zeros**
-- a zero in the RMS series reads as silence, which is the exact wrong answer
to the only question this row is asked. Four ways it happens, all recorded
rather than hidden:

* the socket stopped delivering audio, so the window never closed and the
  waiter's deadline passed -> `short: ["post"]`, which is ITSELF the shell
  answer and not a failure of the instrument;
* the socket closed under the waiter (a disconnect, a shutdown) ->
  `short: ["post"]`;
* the socket had not been open a full second when the commit went out ->
  `short: ["pre"]`;
* a second commit landed before the first window closed -- a barge-in during
  a reply -> the first window closes where it stands and the second counts the
  event in `recommits`.

THE TIMEBASE, AND WHY THE SERIES CARRY NO TIMESTAMPS. Every frame is stamped
on the VAD's own audio clock (`SileroVad._t / sample_rate`, seconds of PCM
consumed on this socket), which advances 512 samples at a time by
construction. So the two series are **aligned by construction**: index i of
`prob` and index i of `rms` are the same 512 samples, `frame_s` is the period,
`first_at_s` is index 0's position, and `commit_index` is the last frame the
VAD saw before the commit went out. Two parallel arrays, one period, one
index -- tens of values, not thousands, and no per-frame timestamp to pay for.

The commit's own position is taken as the tap's most recent frame rather than
from a clock, because `_finalize` is reached synchronously from `_on_vad` <-
`feed_audio` <- `on_binary`: the frame that decided the turn **is** the last
frame noted. On the two timer paths (`fallback_timer`, `partial_stall`) the
commit is raised from the event loop instead and the last frame is at most one
period (32 ms) old, which is the resolution the series has anyway.
"""

from __future__ import annotations

import collections
import math
from typing import Any

from ..row_keys import (
    CUT_CLIENT_MSG_ID,
    CUT_COMMIT_INDEX,
    CUT_COMPLETE,
    CUT_FIRST_AT_S,
    CUT_FRAME_S,
    CUT_FRAMES,
    CUT_PARTIAL,
    CUT_PARTIAL_CHARS,
    CUT_PARTIAL_WORDS,
    CUT_POST_HAVE_S,
    CUT_POST_S,
    CUT_PRE_HAVE_S,
    CUT_PRE_S,
    CUT_PROB,
    CUT_REASON,
    CUT_RECOMMITS,
    CUT_RMS,
    CUT_RMS_SCALE,
    CUT_RUN_ID,
    CUT_SAMPLE_RATE,
    CUT_SESSION_ID,
    CUT_SHORT,
    CUT_SOCKET_ID,
    CUT_TURN_MARKS_ID,
    CUT_VAD,
    CUT_VAD_THRESHOLD,
    CUT_WORD_END_S,
    CUT_WORD_START_S,
    EVENT,
    TURN_CUT_EVENT,
)
from .vad import WINDOW

__all__ = [
    "CAPACITY",
    "CUT_POLL_S",
    "CUT_WAIT_S",
    "CUT_POST_S_DEFAULT",
    "CUT_PRE_S_DEFAULT",
    "FRAME_S",
    "PROB_DIGITS",
    "RMS_DIGITS",
    "SAMPLE_RATE",
    "SHORT_POST",
    "SHORT_PRE",
    "SHORT_VAD",
    "TURN_CUT_EVENT",
    "CutTap",
    "build_turn_cut_row",
]

#: The up-path's rate, contract 2.1. `vad.WINDOW` is the model's fixed 512.
SAMPLE_RATE = 16000
#: The frame period the two series are sampled at: 0.032 s. It is the VAD's
#: window and not a choice -- "512 samples @ 16 kHz (fixed by the model)".
FRAME_S = WINDOW / SAMPLE_RATE

#: The window the brief asks for, straddling the commit.
CUT_PRE_S_DEFAULT = 1.0
CUT_POST_S_DEFAULT = 0.5

#: The ring's size, in frames, and the hard cap on what one socket can hold.
#: `ceil(pre/frame) + ceil(post/frame) + 2` = 50 frames = 1.6 s: enough for
#: the widest window a frame-aligned slice can produce (32 pre + 16 post =
#: 48) with a frame of slack at each end, and never one more.
CAPACITY = (int(math.ceil(CUT_PRE_S_DEFAULT / FRAME_S))
            + int(math.ceil(CUT_POST_S_DEFAULT / FRAME_S)) + 2)

#: Silero emits a probability in [0, 1]; four digits is 0.1 % of full scale
#: and about 6 bytes of JSON. RMS is in [0, 1] full scale and spends its life
#: near 1e-4 to 3e-1, so it gets two more.
PROB_DIGITS = 4
RMS_DIGITS = 6

#: What `CUT_RMS` is in. The PCM16 sample divided by 32768, so 1.0 is full
#: scale -- the same units `SileroVad.feed` already converts to, which is why
#: no second conversion (and no second copy of the audio) happens anywhere.
RMS_SCALE = "unit"

#: How long `session._write_cut_row` may wait for the window to close, and how
#: often it looks. `post_s` plus a quarter of a second: the window closes on
#: the frame covering `commit + 0.5 s`, and the slack is for a socket whose
#: audio is a little late. It is wall time on a task that starts after the
#: turn is over, so it delays nothing -- and when it expires the row is
#: written short and says so, which on this socket is itself the answer.
CUT_WAIT_S = CUT_POST_S_DEFAULT + 0.25
CUT_POLL_S = 0.02

#: The three ways a window can fall short, as `CUT_SHORT` spells them.
SHORT_PRE = "pre"
SHORT_POST = "post"
SHORT_VAD = "vad"


class CutTap:
    """The ring, the commit mark, and the one read. One per voice socket.

    Not thread-safe and not async: `note` is called from inside the VAD's
    window loop, which runs inside `Session.on_binary`, which is the only
    writer. `mark_commit`, `ready`, `pending` and `take` are called from the
    same event loop and the same task chain.

    `__slots__` because this object is on the hot path and an instance dict is
    an allocation and a lookup nobody needs.
    """

    __slots__ = (
        "_armed", "_commit_at", "_done", "_frames", "_partial", "_post_s",
        "_pre_s", "_recommits", "_seal_at", "frame_s", "threshold",
    )

    def __init__(
        self,
        *,
        pre_s: float = CUT_PRE_S_DEFAULT,
        post_s: float = CUT_POST_S_DEFAULT,
        frame_s: float = FRAME_S,
        capacity: int | None = None,
        threshold: float = 0.5,
    ) -> None:
        self._pre_s = float(pre_s)
        self._post_s = float(post_s)
        self.frame_s = float(frame_s)
        #: Recorded on the row so "the probability stayed above the threshold
        #: after the commit" is a comparison the reader can make from the row
        #: alone, without knowing which `.env` the gateway was started with.
        self.threshold = float(threshold)
        size = capacity if capacity is not None else (
            int(math.ceil(self._pre_s / self.frame_s))
            + int(math.ceil(self._post_s / self.frame_s)) + 2
        )
        self._frames: collections.deque[tuple[float, float, float]] = (
            collections.deque(maxlen=max(2, int(size)))
        )
        self._commit_at: float | None = None
        self._seal_at: float | None = None
        #: A commit is marked and its window is still open. Separate from
        #: `_commit_at`, which is None on a socket with NO VAD -- there
        #: the partial is still the measurement and the row must still be
        #: written, saying `vad: false`.
        self._armed = False
        self._partial = ""
        self._recommits = 0
        #: Closed windows waiting to be written, at most two. A window is
        #: closed by the frame that covers `commit + post_s`, which is the
        #: earliest instant the measurement EXISTS -- and on the deployed
        #: `drive=0` microphone that is later than `_finish_turn`, because
        #: `_emit_final` ends such a turn as soon as the engine's final comes
        #: back (`session.py:_emit_final`, "nothing further happens on this
        #: socket for this turn"). That is the whole reason the write is
        #: allowed to wait: a row taken at `_finish_turn` on the deployed
        #: topology would carry ~0.1 s of post-commit audio on EVERY turn and
        #: could never answer the question it was built for.
        self._done: list[
            tuple[list[tuple[float, float, float]], float | None, str, int]
        ] = []

    # ------------------------------------------------------- the audio path

    def note(self, at_s: float, prob: float, rms: float) -> None:
        """**The entire audio-path cost.** One append and one compare.

        `at_s` is the VAD's audio clock at the END of this 512-sample frame,
        `prob` is what the ONNX session just returned for it, and `rms` is that
        same window's root-mean-square in full-scale units. Nothing is
        computed here and nothing can raise: a bad value lands in the ring and
        is rounded at read time.

        ONCE PER TURN it does one more thing -- the frame that covers
        `commit + post_s` closes the window, which is `list()` over a deque of
        at most `CAPACITY` tuples: a pointer copy of fifty pointers, about a
        microsecond, on a frame half a second AFTER the commit, the final and
        the first token have all gone out. Every slice, every rounding and the
        partial's word count stay in `take`. The ring goes on rolling either
        way, so the next turn's pre-window is already filling and a second
        commit never finds an empty one.
        """
        self._frames.append((at_s, prob, rms))
        end = self._seal_at
        if end is not None and at_s >= end:
            self._close()

    # ------------------------------------------------------ the commit path

    def mark_commit(self, partial: str = "") -> None:
        """**The entire commit-path cost.** Five assignments, no work.

        Called from `session._request_commit` -- the endpointer's
        `send_commit` -- AFTER the commit coroutine has been spawned, so the
        send is already on the loop's ready queue. `partial` is stored by
        reference; its words and characters are counted in `take`, off the
        path.

        The commit's position is the tap's most recent frame: on the five VAD
        paths that frame is literally the one that decided the turn, and on
        the two timer paths it is at most one period old. `None` when no frame
        has ever been noted, which is a socket with no VAD (`load_vad` returns
        None when the model or onnxruntime is missing) -- recorded as
        `vad: false` rather than inferred from an empty series.

        A commit while a window is still open -- a barge-in during a reply --
        closes that one short rather than losing it, and the new window counts
        the event in `recommits`.
        """
        if self._armed:
            self._close(recommit=True)
        self._partial = partial or ""
        at = self._frames[-1][0] if self._frames else None
        self._armed = True
        self._commit_at = at
        self._seal_at = None if at is None else at + self._post_s

    def _close(self, *, recommit: bool = False) -> None:
        """Move the open window's evidence aside. One list copy, nothing else."""
        if not self._armed:
            return
        self._done.append(
            (list(self._frames), self._commit_at, self._partial, self._recommits)
        )
        if len(self._done) > 2:
            self._done.pop(0)
        self._armed = False
        self._commit_at = None
        self._seal_at = None
        self._partial = ""
        self._recommits = 1 if recommit else 0

    # ------------------------------------------------------------- the read

    @property
    def ready(self) -> bool:
        """A window has closed and the measurement exists. `_finish_turn`
        writes immediately when this is true."""
        return bool(self._done)

    @property
    def pending(self) -> bool:
        """A commit is marked and its post-commit span is still filling. This
        is the deployed microphone's ordinary case at `_finish_turn`, and what
        `session._write_cut_row` waits a bounded moment for."""
        return self._armed

    def take(self) -> dict[str, Any] | None:
        """The window, drained. **All of the work is here**, off the audio
        path: the slice, the rounding, the word count and the shortfall.

        A closed window first; failing that the open one, taken short and
        saying so. `None` when this socket never committed -- a driven TTS
        socket, a socket that carried no turn -- and then no `turn_cut` row is
        written at all, which is not the same as a row of nulls.
        """
        if self._done:
            frames, commit_at, partial, recommits = self._done.pop(0)
            return self._window(frames, commit_at, partial, recommits)
        if not self._armed:
            return None
        frames = list(self._frames)
        commit_at, partial = self._commit_at, self._partial
        recommits = self._recommits
        self._armed = False
        self._commit_at = None
        self._seal_at = None
        self._partial = ""
        self._recommits = 0
        return self._window(frames, commit_at, partial, recommits)

    def reset(self) -> None:
        """Everything, including the ring. Only for a socket that is done."""
        self._frames.clear()
        self._done.clear()
        self._armed = False
        self._commit_at = None
        self._seal_at = None
        self._partial = ""
        self._recommits = 0

    # --------------------------------------------------------------- pure

    def _window(
        self,
        frames: list[tuple[float, float, float]],
        commit_at: float | None,
        partial: str,
        recommits: int,
    ) -> dict[str, Any]:
        eps = 1e-9
        kept: list[tuple[float, float, float]] = []
        commit_index = -1
        if commit_at is not None:
            #: A frame covers `[at_s - frame_s, at_s]`, so a frame is in the
            #: window when ANY of it is: its end is after the window's start,
            #: and its start is before the window's end. That is how a window
            #: asked for 1.0 s comes back with 1.024 -- whole frames, never a
            #: fraction of one, and never less than what was asked for.
            lo, hi = commit_at - self._pre_s, commit_at + self._post_s
            kept = [
                f for f in frames
                if f[0] > lo + eps and f[0] - self.frame_s < hi - eps
            ]
            for i, frame in enumerate(kept):
                if frame[0] <= commit_at + eps:
                    commit_index = i
        n = len(kept)
        #: Spans in WHOLE FRAMES, which is the only honest unit: each entry is
        #: 512 samples, so "how much before the commit" is a count times the
        #: period and never a float subtraction that drifts. The commit frame
        #: itself is entirely before the commit instant, so it counts as pre.
        pre_have = round((commit_index + 1) * self.frame_s, 4) if commit_index >= 0 else 0.0
        post_have = (
            round((n - 1 - commit_index) * self.frame_s, 4)
            if n and commit_index >= 0 else 0.0
        )
        short: list[str] = []
        if not frames and commit_at is None:
            short.append(SHORT_VAD)
        if pre_have < self._pre_s - eps:
            short.append(SHORT_PRE)
        if post_have < self._post_s - eps:
            short.append(SHORT_POST)
        return {
            CUT_PARTIAL: partial,
            CUT_PARTIAL_WORDS: len(partial.split()),
            CUT_PARTIAL_CHARS: len(partial),
            CUT_FRAME_S: round(self.frame_s, 6),
            CUT_SAMPLE_RATE: SAMPLE_RATE,
            CUT_PRE_S: self._pre_s,
            CUT_POST_S: self._post_s,
            CUT_PRE_HAVE_S: pre_have,
            CUT_POST_HAVE_S: post_have,
            CUT_COMPLETE: not short,
            CUT_SHORT: short,
            CUT_PROB: [round(f[1], PROB_DIGITS) for f in kept],
            CUT_RMS: [round(f[2], RMS_DIGITS) for f in kept],
            CUT_RMS_SCALE: RMS_SCALE,
            CUT_FRAMES: n,
            CUT_COMMIT_INDEX: commit_index if n else None,
            CUT_FIRST_AT_S: round(kept[0][0], 4) if n else None,
            CUT_VAD: bool(frames),
            CUT_VAD_THRESHOLD: self.threshold,
            CUT_RECOMMITS: recommits,
        }


def build_turn_cut_row(
    cut: dict[str, Any],
    *,
    session_id: str,
    socket_id: str,
    run_id: str | None = None,
    client_msg_id: str | None = None,
    reason: str = "",
    turn_marks_id: int | None = None,
    word_span: tuple[float, float] | None = None,
) -> dict[str, Any]:
    """One `ledger` row, `source='gateway'`, event `turn_cut`. Pure.

        select json from ledger where source='gateway'
          and json_extract(json,'$.event')='turn_cut'

    `word_span` is `TurnSpeaker.turn` -- the STT's own `[first word start,
    last word end]` for this turn, which `marks.py` already puts on the
    sibling row as `speaker.turn`. It is repeated here so a reader comparing
    the engine's last word against the commit finds both on one row. It is in
    the ENGINE's utterance timebase, not the VAD's audio clock, so the two are
    compared as spans and never as instants; `None` when the engine tagged no
    word with timings, which is every turn on a socket whose diarization was
    refused.
    """
    row = dict(cut)
    row[EVENT] = TURN_CUT_EVENT
    row[CUT_RUN_ID] = run_id
    row[CUT_SESSION_ID] = session_id
    row[CUT_SOCKET_ID] = socket_id
    row[CUT_CLIENT_MSG_ID] = client_msg_id
    row[CUT_REASON] = reason
    row[CUT_TURN_MARKS_ID] = turn_marks_id
    row[CUT_WORD_START_S] = None if word_span is None else float(word_span[0])
    row[CUT_WORD_END_S] = None if word_span is None else float(word_span[1])
    return row
