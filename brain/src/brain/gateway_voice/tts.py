"""The TTS adapter: task 06's container, its streaming PCM, and the clause cut.

Decision 17: "TTS is Qwen3-TTS 1.7B on the faster-qwen3-tts runtime ... with
per-request instruction and a 4-frame first chunk". Task 06 Part B measured
it and `deploy/tts-qwen3-vc.service` runs it on `127.0.0.1:8013`, so this
module speaks that server's OpenAI-shaped endpoint:

    POST /v1/audio/speech
    {"model": "tts-1", "input": "...", "voice": "ref_voice",
     "response_format": "pcm", "instruct": "speak happily, warm and bright"}

and reads back one continuous **PCM16LE mono stream at 24 kHz** (the server's
`SAMPLE_RATE`; `bench/06/adapters/qwen3_tts_fq2.py` confirms it from the WAV
header at load). The clone is server-side configuration in
`deploy/tts-qwen3-vc/voices.json`, not a request field, and the seed is
per voice: nothing here sends either.

Three lessons from `bench/06/adapters/qwen3_tts_fq2.py` are carried verbatim
because each one is a bug if it is not:

1. **The odd byte.** `read1()` can split a 2-byte sample across two reads.
   "the harness drops a trailing odd byte, which would shift the rest of the
   utterance by one byte and turn it into full-scale noise. Carry it." The
   carry is in `_stream_one` here too, and the same rule appears on the other
   side of the wire: contract 2.1, the server drops the odd trailing byte of
   an *up-path* frame.
2. **Interleave, i.e. one request at a time.** "a new {tts} must NOT preempt
   the clause still synthesizing (that dropped every clause but the last)"
   (rules 7, "Sequential clause queue"). Clauses go through one queue and one
   worker; only `tts_cancel` drains it.
3. **`instruct` is a per-request natural-language direction**, and the tag
   table that produces it is the brain's one table
   (`brain/context/emotion_tags.py`, plan 6.1). Tags are stripped from the
   spoken text before it is sent: Qwen3-TTS has no inline tag vocabulary and
   "an `[super happy]` left in `input` is read out loud".

Text shaping carried from rules 7: the em-dash rewrite (one pass, merging the
gateway's and the adapter's two copies), the emoji strip, the word-boundary
hold when `flush` is false, the 200 ms sentence pause / 0 ms clause pause
keyed on the *original* trailing mark, 20 ms output frames, and "TTS error
terminates the utterance" -- a failure after `audio.start` sends `error` and
then `audio.end`, so the client's accounting stays balanced and the relay's
`speaking` flag is never stuck.
"""

from __future__ import annotations

import asyncio
import contextvars
import dataclasses
import datetime as _dt
import logging
import math
import os
import re
import time
from array import array
from collections.abc import Callable
from typing import Any, Protocol, runtime_checkable

from mind.words import strip_emphasis

from ..context.emotion_tags import spoken_len
from .protocol import TTS_FRAME_MS, TTS_SAMPLE_RATE

log = logging.getLogger(__name__)

__all__ = [
    "CLAUSE_MARKS",
    "CLAUSE_TRIM_ENV",
    "CLAUSE_TRIM_FIELDS",
    "CLAUSE_TRIM_FRAME_MS",
    "CLAUSE_TRIM_HEAD_ENV",
    "CLAUSE_TRIM_HEAD_ALL_ENV",
    "CLAUSE_TRIM_HEAD_MAX_MS",
    "CLAUSE_TRIM_LEVEL_DBFS",
    "CLAUSE_TRIM_MEASURE_DBFS",
    "CLAUSE_TRIM_PREROLL_MS",
    "CLAUSE_TRIM_TAIL_MAX_MS",
    "CLAUSE_TRIM_BED_ENV",
    "CLAUSE_TRIM_BED_HOLD_MS",
    "CLAUSE_TRIM_BED_MS",
    "CLAUSE_TRIM_BED_RISE_DB",
    "CLAUSE_TRIM_BED_STEADY_DB",
    "TRIM_DECISIONS",
    "EMIT_BOUNDARY",
    "EMIT_CLIENT",
    "EMIT_END_OF_STREAM",
    "EMIT_FLUSH",
    "EMIT_FORCED",
    "EMIT_HEAD_END",
    "EMIT_REASONS",
    "ENGINE_TRACE_FIELDS",
    "FIRST_CLAUSE_MARKS",
    "FIRST_CUT_MAX_CHARS",
    "FIRST_CUT_MIN_CHARS",
    "FIRST_CUT_MIN_WORDS",
    "HANDOVER_BOUNDARY",
    "HANDOVER_DRY",
    "HANDOVER_FIELDS",
    "HANDOVER_HOLD",
    "LATER_CUT_MAX_CHARS",
    "OPEN_TAG_MAX_CHARS",
    "PAUSE_CLAUSE_MS",
    "PAUSE_SENTENCE_MS",
    "CLAUSE_TEXT_MAX_CHARS",
    "SENTENCE_MARKS",
    "TERMINAL_MARK_CLAUSE",
    "TERMINAL_MARK_FIELD",
    "TERMINAL_MARK_NONE",
    "TERMINAL_MARK_SENTENCE",
    "TRACE_ENV",
    "TRACE_MAX_CHUNKS",
    "TRACE_MAX_CHUNKS_ENV",
    "TTS_TRACE_EVENT",
    "ChunkMark",
    "Clause",
    "ClauseCutter",
    "ClauseMark",
    "ClauseSilenceTrim",
    "Qwen3TtsEngine",
    "StubTtsEngine",
    "TtsChunk",
    "TtsEngine",
    "TtsError",
    "TtsTrace",
    "clause_trim_enabled",
    "clause_trim_head_all_enabled",
    "clause_trim_head_enabled",
    "current_trace",
    "emit_reason_of",
    "note_engine_first_byte",
    "note_engine_trace",
    "note_engine_request",
    "last_word_end",
    "open_tag_at",
    "shape_text",
    "strip_reasoning_tags",
    "terminal_mark_class",
    "trace_enabled",
    "trace_max_chunks",
]

#: Rules 7 / `streaming_tts.py:95-101`, carried: 200 ms after `. ! ? ...`,
#: 0 ms after `, ; :`, emitted as zero frames after the clause's audio.
PAUSE_SENTENCE_MS = 200
PAUSE_CLAUSE_MS = 0

SENTENCE_MARKS = ".!?…"
CLAUSE_MARKS = ",;:"
#: The marks a mid-stream cut may land on at the very END of the held text,
#: where there is no next character to test (`last_word_end`). Nothing follows
#: one of these into the middle of a word except a decimal, which that function
#: guards separately.
_CUT_END_MARKS = SENTENCE_MARKS + CLAUSE_MARKS

#: The three classes of clause boundary, as the cutter left them.
TERMINAL_MARK_SENTENCE = "sentence"
TERMINAL_MARK_CLAUSE = "clause"
TERMINAL_MARK_NONE = "none"
#: The key this class is written under, shared by the writer (`as_row`) and
#: every reader. ONE constant, because `pcm_sec`/`pcm_seconds` and
#: `present_duration_s`/`present_s` were both two literals that drifted.
TERMINAL_MARK_FIELD = "terminal_mark"

#: `clause_chunking.py:14,19,25` through `cortex_client.py:330-373`: the Pi's
#: own clause policy, which the gateway now performs. "cut at `. ! ?` only;
#: force a cut at 70 chars for the first frame or 200 chars thereafter,
#: falling back to comma, then word boundary". 6.1 adds the first-audio rule:
#: "the gateway cuts on the first clause boundary, not the first sentence".
#:
#: **THE FIRST-CUT CEILING BELOW IS A CODE DEFAULT AND IS NOT WHAT RUNS
#: (2026-09-24).** `BRAIN_VOICE_TTS_FIRST_CUT_CHARS` overrides it
#: (`gateway_voice/config.py:202-204`) and the live brain carries **120** in
#: its environ, read off the running process on 2026-09-24. So the live first
#: cut window is **120 chars**, not the 70 below. The knob is the thing to
#: read; this constant is only its fallback, and it is deliberately unchanged
#: so the two never quietly agree by accident.
#: `BRAIN_VOICE_TTS_LATER_CUT_CHARS` was unset on that same read, so the 200
#: below is live.
FIRST_CUT_MAX_CHARS = 70
LATER_CUT_MAX_CHARS = 200

#: **How far past an unmatched `[` the cutter keeps waiting for its `]`.**
#: Task 32, and it is the one bound on the hold-back that `ClauseCutter.
#: cuttable` performs -- see that method for what the hold-back is and run
#: `rc6c907da4b13` for why it exists.
#:
#: The hold-back's two release conditions are the tag's `]` and the end of the
#: stream. This is the third, and it is a deadlock guard, not a policy: text
#: held inside the cutter is *emitted* and not *spoken*, so it counts against
#: the run engine's release threshold while nothing but more text can release
#: it -- which is exactly `bench/10/runs/d-paced/BLOCK.md`, one layer in. An
#: unmatched `[` that the model never closes would hold the reply against a
#: `]` that is never coming, and `SpeechProgress.request_flush` would answer
#: "nothing to release" forever.
#:
#: 48 is chosen so that nothing the tag grammar can produce reaches it. The
#: longest thing `ACTION_TAG_RE` matches is `[FACE_TRACKING:` + one `\w+` +
#: `]` (15 + n + 1), the longest bare cue is `[face_tracking]` at 15, and the
#: unknown-bracket strip of brief 400 matches at most 48 with both brackets
#: (`emotion_tags.UNKNOWN_BRACKET_MAX_CHARS`), so all it can strip is held
#: whole. Past 48 characters an
#: unmatched `[` is prose, and prose is cut normally: item 2's mark scan
#: (`_forced`) is the second guard that still refuses to cut on punctuation
#: inside it.
OPEN_TAG_MAX_CHARS = 48

#: Task 10 Part C.2 as amended (`docs/tasks/10-...md:84-85`): the gateway cuts
#: "at the first clause boundary (comma, semicolon, colon, dash, or a sentence
#: end; minimum eight words)". The minimum qualifies the *clause* marks only --
#: a sentence end is always a legal place to stop, which is why a short reply
#: ("Sure, I can do that.") takes its first cut at the period rather than
#: waiting for eight words that never come. Without the minimum the cutter
#: handed TTS one word ("Sure,"), which synthesises in ~150 ms and then leaves
#: the speaker dry while the second clause is decoded and synthesised.
FIRST_CUT_MIN_WORDS = 8
#: Task 28: the same floor counted in *characters*, and it guards the sentence
#: marks the word floor deliberately does not. Turn 2 of run `r8a8a7a3760f4`
#: (2026-09-11T04:36Z) opened with the vocative "Ryan." and had a 1,338 ms audio
#: gap. The brain's per-chunk TTS trace decomposes it: transport was clear (max
#: send lag 2.51 ms over 90 chunks), synthesis is a flat ~560 ms floor on every
#: clause, and the single anomalous term was 815.6 ms of Tier A decode-wait
#: before clause 2 -- which matches the 815 ms of silence the audio budget
#: predicts, to 0.4 ms. The fault is in *where* the cut fell, not in what was
#: said: `_first_boundary` returned on the period in "Ryan." unconditionally, so
#: clauses 1 and 2 were 5 and 1 characters. Six characters buy 1,120 ms of audio
#: at 24 kHz/16-bit mono and cost 1,109 ms of synthesis, so the Pi begins
#: speaking with zero reserve and starves while Tier A decodes the next 85-char
#: clause. The vocative stays -- Ryan's ruling is that it is "fine if it's a
#: deliberate model choice" -- so this floor moves only the cut point and never
#: a character of the spoken text. 0 is today's behaviour, byte-identical, until
#: `BRAIN_VOICE_TTS_FIRST_CUT_MIN_CHARS` sets it.
#:
#: RESULTS 29 changes WHAT IS COUNTED and nothing else. The floor is a floor on
#: AUDIO, and `[EMOTION:thinking]` is eighteen characters of no audio at all:
#: run `r9823dacd9764` had the turn engine count a 78-character head that
#: reached the speaker as 15 characters, 63 of them tags and whitespace. So the
#: candidate head is measured with `spoken_len` -- `parse_tags` plus the same
#: whitespace strip `_cut` applies when it emits the clause -- and a tag buys
#: nothing. Both cutters that can decide an opening are this one object
#: (`pacing.cut_at_first_clause` builds one), so both floor on the same
#: quantity by construction.
FIRST_CUT_MIN_CHARS = 0
#: The first cut's clause marks: `CLAUSE_MARKS` plus the dashes the task names.
#: `shape_text` rewrites a spaced dash to ", " *after* the cut, so the mark is
#: still here when the cutter looks at it.
FIRST_CLAUSE_MARKS = CLAUSE_MARKS + "\u2014\u2013\u2015"

#: **WHICH CALL EMITTED THIS CLAUSE.** Task 31: the three layers of task 29's
#: table (raw model text, `parse_tags` output, what the speaker was handed)
#: could be read off the record, but *which* of the cutter's four exits
#: produced clause 0 could only be inferred -- and run `rc6c907da4b13` is what
#: inference costs: with a 37-character floor live the speaker got a
#: 15-character clause 0 against the engine's 63, and the shape was read as the
#: deadlock flush when it was in fact the forced ceiling. The reason is stamped
#: on every clause the cutter emits, rides the queue on `_TtsItem`, and lands
#: in the `tts_trace` row's clause list, so "which call" is a column.
#:
#: * `boundary` -- `_first_boundary` (clause 0) or `_first_mark` (later
#:   clauses) found a mark. Clause 0's is the FLOORED cut.
#: * `forced` -- no mark was found and `_cut` hit the ceiling
#:   (`first_max_chars` / `later_max_chars`), so `_forced` fell back to a
#:   comma and then to a word boundary. **The floor does not apply here**:
#:   the ceiling exists so a stream cannot hang.
#: * `flush` -- `VoiceSession._flush_cutter`, the engine's deadlock escape
#:   (`bench/10/runs/d-paced/BLOCK.md`), mid-stream.
#: * `end_of_stream` -- the run's terminal frame, `VoiceSession._on_terminal`.
#:   fd29951's rule: a short whole reply is never swallowed.
#: * `head_end` -- `ClauseCutter.head_end`, called when the TURN ENGINE's
#:   request 1 has ended and `first_clause_hold`'s hold is armed. See that
#:   method: it exists so first audio never waits out `hold_max_s` for the
#:   floor's sake.
#: * `client` -- not this cutter at all. A `tts` frame (contract 4.2) carries
#:   text the Pi already cut; the v1 per-clause socket takes that path and the
#:   session's cutter never sees it.
EMIT_BOUNDARY = "boundary"
EMIT_FORCED = "forced"
EMIT_FLUSH = "flush"
EMIT_END_OF_STREAM = "end_of_stream"
#: Task 32 item 3. A fifth emitter, and the only one whose trigger is outside
#: this process's speech path entirely: the run engine's request 1 completing.
EMIT_HEAD_END = "head_end"
EMIT_CLIENT = "client"
EMIT_REASONS = (
    EMIT_BOUNDARY,
    EMIT_FORCED,
    EMIT_FLUSH,
    EMIT_END_OF_STREAM,
    EMIT_HEAD_END,
    EMIT_CLIENT,
)


#: Rules 7 / `streaming_tts.py:269`, verbatim.
_END_OK = " \t\n\r.!?,;:—–)]}\"'"

#: Rules 7: em-dash, en-dash and horizontal bar with surrounding spaces become
#: ", " -- "the Qwen3-TTS voice renders '—' as an awkward stretched sound or
#: drops the beat". Unspaced en-dash (numeric ranges) is left alone.
_DASH_RE = re.compile(r"[ \t]*[—―][ \t]*|[ \t]+–[ \t]*|[ \t]*–[ \t]+")

#: Rules 7 / `streaming_tts.py:102-129`: "the model reads these aloud by NAME
#: ('rocket', 'robot face')".
_EMOJI_RE = re.compile(
    "[" 
    "\U0001f000-\U0001faff"
    "\U00002190-\U000021ff"
    "\U00002300-\U000023ff"
    "\U00002600-\U000027bf"
    "\U0000fe0f\U0000200d\U000020e3"
    "]+"
)


class TtsError(RuntimeError):
    """A backend failure. `status` is set only for a non-200 reply.

    `retried` (brief 834) is True when the request was dropped before any
    response byte, sent again once on a fresh connection, and failed again --
    so the line that reports it can say the retry happened.
    """

    def __init__(
        self, message: str, status: int | None = None, *, retried: bool = False,
    ) -> None:
        super().__init__(message)
        self.status = status
        self.retried = retried


#: BRIEF 834. **The TTS server's idle keep-alive, as it runs.** The unit
#: (`tts-qwen3-vc.service`) starts `python3 /srv/run_server.py`, which ends in
#: upstream `openai_server.main()`; that calls `uvicorn.run(app, host=...,
#: port=...)` (image `faster-qwen3-tts-dgx-spark:local-u026`,
#: `/app/examples/openai_server.py:618`) with no `timeout_keep_alive`, so the
#: image's uvicorn 0.52.4 default applies: `timeout_keep_alive: int = 5`
#: (`uvicorn/config.py:229`). `deploy/tts-qwen3-vc/run_server.py` does not
#: override it.
TTS_SERVER_KEEPALIVE_S = 5.0

#: BRIEF 834. **The brain's pooled-connection expiry, set BELOW the server's.**
#: httpx's default is 5.0 s -- the same number as the server's -- and the two
#: clocks do not start together: the server's starts when it writes the last
#: byte of a response, the client's when it has read that byte and released
#: the connection, which is later. So a connection the client still thinks has
#: 0.1 s to live has already been closed by the server, and a request on it is
#: "Server disconnected without sending a response" (turn 53350, 12-06
#: 01:09:58, a reuse 5.08 s after the previous request). Two seconds of margin
#: covers the read of the tail plus an event-loop stall on a busy brain; a
#: reconnect on this path costs single-digit milliseconds (results 307).
TTS_CLIENT_KEEPALIVE_EXPIRY_S = 3.0


def _dropped_before_response(exc: BaseException) -> bool:
    """BRIEF 834: the failures that mean the request got no response at all.

    The server closed or reset the connection, or refused it, before a status
    line came back. Nothing has reached the speaker, so sending the request
    again cannot double anything. A timeout is NOT one of these: the server
    may be synthesising, and a second request would queue behind the first.
    """
    import httpx

    return isinstance(
        exc,
        (httpx.RemoteProtocolError, httpx.ConnectError, httpx.ReadError, httpx.WriteError),
    )


@dataclasses.dataclass
class TtsChunk:
    """One piece of PCM16LE at `sample_rate`, ready for a binary frame."""

    pcm: bytes
    sample_rate: int = TTS_SAMPLE_RATE


@runtime_checkable
class TtsEngine(Protocol):
    """What the session needs from a speech engine."""

    def stream(self, text: str, instruct: str | None = None) -> Any:
        """An async iterator of `bytes` of PCM16LE at `sample_rate`."""
        ...

    @property
    def sample_rate(self) -> int: ...

    async def aclose(self) -> None: ...


# --------------------------------------------------------------------------
# the per-chunk trace (task 19 Part B), off unless BRAIN_TTS_TRACE=1
# --------------------------------------------------------------------------
#
# Task 15 D.3.3: "The measurement that *would* separate them is a per-chunk
# arrival trace under a fixed synthetic reply, and this task did not take one."
# `behind_ms` on the Pi is the summed arrival deficit of a reply, and it moves
# with Tier A's decode rate, so it cannot say whether the gateway failed to
# PRODUCE audio at real time or the link failed to CARRY it. Telling those
# apart needs the same reply timestamped at three points, and two of the three
# are inside this process:
#
#   1. `t_engine_first_byte_ms` -- the first PCM byte of a clause as the
#      adapter reads it off the engine's response body (`Qwen3TtsEngine.stream`
#      calls `note_engine_first_byte`). Across the LAN this includes the hop;
#      `gx10-2`'s own standalone figure (556 ms, task 17 C.2) is the same
#      instant measured with no hop and no brain, so the difference is the
#      hop's share.
#   2. `t_chunk_received_ms` -- every chunk the adapter yields, at the moment
#      `VoiceSession._speak` receives it.
#   3. `t_sent_to_pi_ms` -- the same chunk after its 20 ms frames have been
#      handed to `send_bytes`, i.e. what the gateway gave the socket. The Pi's
#      `ws-speak summary` row for the same reply is the fourth point and it is
#      on the other side of the head link, so (3) minus the Pi's arrival is the
#      link's share and must be the same in every cell.
#
# WHY A CONTEXTVAR AND NOT AN ATTRIBUTE ON THE ENGINE. One `Qwen3TtsEngine` is
# shared by every socket in the process (`brain/app.py` builds one), so an
# attribute on it would interleave two sessions' clauses. `_speak` sets
# `current_trace` inside its own task before it iterates the stream; an async
# generator runs in the context of whoever resumes it, so the engine's hook
# reads the trace of the clause it is generating for and nothing else. Off, the
# whole cost is one `ContextVar.get()` per clause and per first byte.
#
# WHAT IS NOT TRACED. The trailing pause frames (`_silence`) are the gateway's
# own zeros, not engine output; they are counted on the clause as `pause_ms`
# and left out of the chunk list so the production rate is the engine's alone.

#: The knob. Default off: with it off nothing below allocates and no row is
#: written, which is what keeps the normal path unchanged.
TRACE_ENV = "BRAIN_TTS_TRACE"
#: The chunk-list cap, so one long reply cannot write an unbounded ledger row.
#: The size of a chunk is whatever the engine's HTTP body hands `aiter_bytes`,
#: which is not measured here, so the cap is set far above any reply this
#: gateway cuts rather than to a known duration; past it the count and the
#: totals stay exact and the per-chunk list stops growing (`truncated: true`).
TRACE_MAX_CHUNKS_ENV = "BRAIN_TTS_TRACE_MAX_CHUNKS"
TRACE_MAX_CHUNKS = 4000
#: The `json.event` discriminator of the row, beside `marks.TURN_MARKS_EVENT`
#: in the same `source='gateway'` ledger stream (`docs/contracts/store.md`).
TTS_TRACE_EVENT = "tts_trace"

#: **TASK 307: the HTTP phases of one clause, and who owns their names.**
#: `httpcore`'s `trace` extension calls back with `"<module>.<event>"` strings
#: (`httpcore/_trace.py`: `prefix_and_name = f"{self.prefix}.{name}"`, the
#: prefix being the last dotted part of the emitting logger -- `connection`
#: and `http11` on the only transport this client uses). Read off
#: httpcore 1.0.9 by `bench/307/connection_probe.py`, whose committed output
#: lists every event of a cold and of a reused request.
#:
#: ONE mapping, event name to the `ClauseMark` attribute it stamps, so the
#: writer (`TtsTrace.engine_trace`) and every reader and test name the keys
#: once. A name this version of httpcore does not emit would simply never
#: fire, which is why the test asserts the FIELDS and not the strings.
ENGINE_TRACE_FIELDS: dict[str, str] = {
    "connection.connect_tcp.started": "t_connect_start_ms",
    "connection.connect_tcp.complete": "t_connect_done_ms",
    "http11.send_request_headers.started": "t_send_headers_ms",
    "http11.receive_response_headers.complete": "t_response_headers_ms",
}

_TRUE = ("1", "true", "yes", "on")


def trace_enabled(env: Any = None) -> bool:
    """Is `BRAIN_TTS_TRACE` on? Read per session, so a socket is on or off."""
    value = (env if env is not None else os.environ).get(TRACE_ENV, "")
    return str(value).strip().lower() in _TRUE


def trace_max_chunks(env: Any = None) -> int:
    """`BRAIN_TTS_TRACE_MAX_CHUNKS`, else `TRACE_MAX_CHUNKS`. Never below 1."""
    raw = (env if env is not None else os.environ).get(TRACE_MAX_CHUNKS_ENV, "")
    try:
        value = int(str(raw).strip())
    except (TypeError, ValueError):
        return TRACE_MAX_CHUNKS
    return max(1, value)


def _iso(epoch_s: float) -> str:
    """The store's timestamp format, as `marks.py` writes it."""
    stamp = _dt.datetime.fromtimestamp(epoch_s, _dt.UTC)
    return stamp.isoformat(timespec="milliseconds").replace("+00:00", "Z")


@dataclasses.dataclass
class ChunkMark:
    """One chunk the adapter yielded, on the reply's own millisecond clock."""

    index: int
    bytes: int
    t_chunk_received_ms: float
    t_sent_to_pi_ms: float | None = None

    def as_row(self) -> list[Any]:
        """The row's compact form: the four fields of `CHUNK_FIELDS`."""
        return [self.index, self.bytes, self.t_chunk_received_ms, self.t_sent_to_pi_ms]


@dataclasses.dataclass
class ClauseMark:
    """One TTS request: one clause, one engine call, its own first byte."""

    index: int
    chars: int
    #: Task 32: the clause AS THE ENGINE WAS ASKED FOR IT, set beside `chars`
    #: from the same string. `as_row` bounds what is stored at
    #: `CLAUSE_TEXT_MAX_CHARS`; this field holds it whole for a caller in this
    #: process (the trace object outlives nothing but the reply).
    text: str = ""
    t_request_ms: float = 0.0
    #: Task 31: WHICH CALL emitted this clause -- one of `EMIT_REASONS`. It is
    #: on every clause, not only clause 0, because "the later clauses were all
    #: boundaries" is itself a reading of the row.
    emit_reason: str = EMIT_CLIENT
    #: The style (`instruct`) the voice model was asked to speak this clause
    #: in, whole; None when it was sent with none.
    style: str | None = None
    t_engine_first_byte_ms: float | None = None
    t_first_chunk_ms: float | None = None
    t_last_chunk_ms: float | None = None
    t_end_ms: float | None = None
    chunks: int = 0
    bytes: int = 0
    pause_ms: int = 0
    error: str | None = None
    #: TASK 74. Which boundary the cutter left on this clause, decided on the
    #: UNTRUNCATED text at `clause_start` (`terminal_mark_class`). Nothing else
    #: on the row can answer it: `text` is bounded at `CLAUSE_TEXT_MAX_CHARS`
    #: and `pause_ms` is 0 for both a clause mark and a ceiling cut.
    terminal_mark: str = TERMINAL_MARK_NONE
    #: TASK 74, the clause silence trim (`ClauseSilenceTrim`). `None` -- not 0
    #: -- on a clause no trim ran on, so "not trimmed" and "nothing to trim"
    #: stay different answers. Written by `clause_end(trim=...)`.
    head_trim_ms: float | None = None
    #: **The trailing silent run, MEASURED and not cut** -- see the tail's own
    #: note on `ClauseSilenceTrim`. `pause_applied_ms` is the gateway's own
    #: zeros actually appended after this clause, which is `pause_ms` less
    #: `tail_ms`: the contract's pause is what was ASKED for and stays on the
    #: row beside what was SPENT, so a reading of the boundary can tell the
    #: two apart. `None` on a clause whose pause was never decided -- a
    #: backend failure ends the clause without one.
    tail_ms: float | None = None
    pause_applied_ms: int | None = None
    onset_level_db: float | None = None
    #: **What the bound did**, and since TASK 80 that is a CUT: `True`
    #: means the head ran past `CLAUSE_TRIM_HEAD_MAX_MS` and the cut was
    #: limited to it. Before task 80 it meant the opposite -- that nothing
    #: was cut at all -- so a row older than that commit reads differently.
    #: It is `False` on every row in the store at the time of writing.
    head_trim_bounded: bool | None = None
    #: TASK 80. **Where the speech actually started**, in ms from the
    #: clause's first delivered byte, counting the bytes the head trim
    #: dropped. It is written WHETHER OR NOT the head hold is on, so the
    #: deployed path -- which holds nothing and cuts nothing -- records the
    #: position the hold would have cut to, and a live population can be
    #: gathered at no risk to a word. It is also what keeps `head_trim_ms`
    #: unambiguous on the bound path: `head_trim_ms` is what WAS cut and
    #: this is where the onset turned out to be. It is exact when the head
    #: hold found it; when the pass-through sniffed it instead -- which is
    #: every clause with the hold off, and the part of a bounded clause
    #: after the cut -- it is a reading to within one 10 ms frame either
    #: way, for the reason `_sniff_onset` gives.
    onset_ms: float | None = None
    #: TASK 80. **The loudest 10 ms frame among the bytes the head trim
    #: DROPPED**, in dBFS RMS, or `None` when nothing was dropped and when
    #: nothing dropped reached `CLAUSE_TRIM_MEASURE_DBFS`. This is the one
    #: field that can say whether a cut removed speech: a cut of 1,100 ms
    #: of true silence and a cut that took 800 ms of silence plus a 300 ms
    #: fricative at -55 dBFS wrote IDENTICAL rows before it existed.
    head_max_db: float | None = None
    #: TASK 307, **ARRIVING 2026-10-29** -- the four stamps that split the
    #: HTTP leg of `t_request_ms -> t_engine_first_byte_ms` into its phases.
    #: Before this commit no field on this row could tell a TCP connect apart
    #: from the service's own time, which is why results 299's 544.6 ms
    #: "outside the service" on one turn had to be attributed by argument.
    #: THE BASELINE IS THEIR ABSENCE: on every `tts_trace` row written before
    #: this commit the four keys are missing, not null -- 137 rows from
    #: 2026-10-25T23:15Z carried 24 clause keys and none of these
    #: (`bench/307/l3_split.py`'s second line) -- so any reading that spans
    #: the publish is cut at the first row that has them.
    #:
    #: `t_connect_start_ms` / `t_connect_done_ms` are `None` WHEN NO TCP
    #: CONNECT HAPPENED, i.e. the pooled connection was reused, and that is a
    #: reading and not a missing one ONLY because `t_send_headers_ms` is
    #: written on every request the hook saw: headers stamped with no connect
    #: stamp means REUSED, no headers stamp at all means the hook never ran
    #: (the trace knob was off, or the request failed before the wire).
    #: `t_response_headers_ms` is the service's response LINE, which arrives
    #: before its first PCM byte, so `t_engine_first_byte_ms` minus this one
    #: is read time inside this process and not the engine's work.
    t_connect_start_ms: float | None = None
    t_connect_done_ms: float | None = None
    t_send_headers_ms: float | None = None
    t_response_headers_ms: float | None = None
    #: BRIEF 675b (5): the dry cushion's events on this clause, one
    #: `[kind, t_ms, ms]` per hold (`hold`: when it started, how long) and
    #: per predicted dry (`dry`: when the Pi would run out, for how long
    #: before the next chunk), on the reply's clock. `None` on a clause no
    #: cushion saw; `[]` when it saw nothing to log. Absent on rows before
    #: 675b.
    cushion: list[list[Any]] | None = None
    #: BRIEF 679 (2): on clause 1 only, request 2's first delta and the first
    #: delta that put speakable text of the second sentence in the cutter, on
    #: the reply's clock. Between them is what the tag ahead of clause 1
    #: cost (`handover.HandOver`). `None` on every other clause.
    t_first_delta_ms: float | None = None
    t_first_word_ms: float | None = None

    def as_row(self, sample_rate: int) -> dict[str, Any]:
        audio_s = self.bytes / (2.0 * sample_rate) if sample_rate else None
        produce_ms = (
            None
            if self.t_last_chunk_ms is None
            else round(self.t_last_chunk_ms - self.t_request_ms, 3)
        )
        return {
            "index": self.index,
            "chars": self.chars,
            # The text, bounded. `chars` above is the full count either way,
            # so a truncated row still says how long the clause really was.
            "text": self.text[:CLAUSE_TEXT_MAX_CHARS],
            "text_truncated": len(self.text) > CLAUSE_TEXT_MAX_CHARS,
            "emit_reason": self.emit_reason,
            "style": self.style,
            "t_request_ms": self.t_request_ms,
            # TASK 307, ARRIVING. The attribute names ARE the key names, as
            # above; absent on every row written before that commit.
            "t_connect_start_ms": self.t_connect_start_ms,
            "t_connect_done_ms": self.t_connect_done_ms,
            "t_send_headers_ms": self.t_send_headers_ms,
            "t_response_headers_ms": self.t_response_headers_ms,
            "t_engine_first_byte_ms": self.t_engine_first_byte_ms,
            "t_first_chunk_ms": self.t_first_chunk_ms,
            "t_last_chunk_ms": self.t_last_chunk_ms,
            "t_end_ms": self.t_end_ms,
            "chunks": self.chunks,
            "bytes": self.bytes,
            "pause_ms": self.pause_ms,
            "audio_seconds": None if audio_s is None else round(audio_s, 4),
            "produce_ms": produce_ms,
            "error": self.error,
            # TASK 74, and TASK 80's two. The trim's numbers and the cutter's
            # boundary class,
            # written through the same constants the readers import so no
            # second spelling of a key can exist (`CLAUSE_TRIM_FIELDS`,
            # `TERMINAL_MARK_FIELD`); the attribute names ARE the key names.
            TERMINAL_MARK_FIELD: self.terminal_mark,
            **{name: getattr(self, name) for name in CLAUSE_TRIM_FIELDS},
            "cushion": self.cushion,
            "t_first_delta_ms": self.t_first_delta_ms,
            "t_first_word_ms": self.t_first_word_ms,
        }


#: **How much of a clause's TEXT the row carries.** Task 32, and the reason is
#: that without it the row cannot answer the question it was written for: the
#: 446 `tts_trace` rows this box has stored between 2026-09-07 and now record
#: `chars` and no text, and `"Ryan. Eighteen."` and `"Ryan. [EMOTION:"` are
#: both exactly fifteen characters. Every reading of a recorded `15` -- this
#: repo's included -- has been a REPLAY through the cutter scored against
#: itself, not a record of what the speaker received.
#:
#: Bounded because a later clause runs to `LATER_CUT_MAX_CHARS` = 200 and a
#: reply is a dozen of them; 120 characters is over the first cut's own ceiling
#: (70), so clause 0 -- the one every floor question is about -- is always
#: whole, and `text_truncated` says when a later one is not. `chars` stays the
#: FULL count and is taken from the same string, so the two cannot disagree.
CLAUSE_TEXT_MAX_CHARS = 120

#: The four fields of every entry in the row's `chunks` list, in order. The
#: list-of-lists form is deliberate: a 20 s reply is a few hundred chunks and
#: a dict per chunk would triple the row for nothing a reader needs.
CHUNK_FIELDS = ("index", "bytes", "t_chunk_received_ms", "t_sent_to_pi_ms")

#: BRIEF 679 (3): the fields of every entry in the row's `handovers` list,
#: three kinds, each with both clause indexes:
#:
#: * `boundary` -- `[k-1, k, "boundary", t, ms]`, written at EVERY clause
#:   boundary as clause k's first piece leaves: `t` is when the Pi ran out of
#:   everything sent before it (clause k-1 and its pause), `ms` how long it
#:   then waited -- 0 when it still had audio in hand. The pause between two
#:   sentences.
#: * `dry` -- `[k, k, "dry", t, ms]`, a dry INSIDE clause k: a later piece of
#:   the clause left after the Pi had run out. A mid-word dropout, and never
#:   the same kind as the boundary.
#: * `hold` -- `[k-1, k, "hold", t, ms]`, the cushion held clause k's first
#:   piece from `t` for `ms`.
#:
#: Measured at the send on the pacer's clock (`VoiceSession._pace_deadline`:
#: every frame actually handed to the socket, at real time), not predicted
#: and not reconstructed from chunk times later.
HANDOVER_FIELDS = ("from", "to", "kind", "t_ms", "ms")
HANDOVER_BOUNDARY = "boundary"
HANDOVER_DRY = "dry"
HANDOVER_HOLD = "hold"
#: A reply is a dozen clauses; this only bounds a pathological one.
HANDOVER_MAX_ROWS = 128


class TtsTrace:
    """One reply's per-chunk trace. Built only when the knob is on.

    Every timestamp is milliseconds since `t0`, which is the first clause's
    request. `row()` also carries `t0_ts`, the same instant on the wall clock,
    so the row joins to the Pi's journal exactly as a `turn_marks` row does.
    """

    def __init__(
        self,
        *,
        clock: Callable[[], float] = time.monotonic,
        max_chunks: int | None = None,
        sample_rate: int = TTS_SAMPLE_RATE,
    ) -> None:
        self._clock = clock
        self.t0 = clock()
        self.max_chunks = trace_max_chunks() if max_chunks is None else max(1, int(max_chunks))
        self.sample_rate = int(sample_rate or TTS_SAMPLE_RATE)
        self.clauses: list[ClauseMark] = []
        self.chunks: list[ChunkMark] = []
        self.chunk_count = 0
        self.byte_count = 0
        self.truncated = False
        self.t_last_sent_ms: float | None = None
        self._clause: ClauseMark | None = None
        #: BRIEF 679 (3): `HANDOVER_FIELDS` rows, on this reply's clock.
        self.handovers: list[list[Any]] = []

    # -- the clock

    def ms(self) -> float:
        return round((self._clock() - self.t0) * 1000.0, 3)

    # -- what the session and the engine report

    def clause_start(self, text: str, emit_reason: str = EMIT_CLIENT, *,
                     style: str | None = None) -> ClauseMark:
        """A `tts` request is about to be made for this clause.

        `emit_reason` is which call of the cutter produced it (task 31); the
        default is the one path where no cutter of ours did, the `tts` frame.
        """
        said = str(text or "")
        clause = ClauseMark(
            index=len(self.clauses),
            # Task 32: ONE string, counted and recorded, so `chars` and `text`
            # cannot tell two different stories about the same clause.
            chars=len(said),
            text=said,
            emit_reason=str(emit_reason or EMIT_CLIENT),
            style=style or None,
            t_request_ms=self.ms(),
            # TASK 74: on the SAME string `chars` was counted from and before
            # `as_row` bounds `text` at `CLAUSE_TEXT_MAX_CHARS`, which is the
            # only moment the whole clause is in hand.
            terminal_mark=terminal_mark_class(said),
        )
        self.clauses.append(clause)
        self._clause = clause
        return clause

    def _open(self) -> ClauseMark | None:
        """The clause being made, or `None` between clauses.

        One line, and it stays a method: task 71 put a ContextVar in front of
        `_clause` here so two overlapping syntheses could write their own
        rows, and task 84 took the overlap away again. The four callers ask
        through one accessor so that the next thing to change the cursor
        changes it once.
        """
        return self._clause

    def engine_request(self) -> None:
        """The adapter has the request on the wire. `clause_start` already
        stamped this instant; the engine's own call re-stamps it so the number
        is the adapter's HTTP call and not the queue hand-off before it."""
        clause = self._open()
        if clause is not None:
            clause.t_request_ms = self.ms()

    def engine_first_byte(self, nbytes: int = 0) -> None:
        """The engine's first PCM byte of the open clause, as the adapter sees
        it. Later calls in the same clause are ignored, so this is the first
        byte and not the last one."""
        clause = self._open()
        if clause is not None and clause.t_engine_first_byte_ms is None:
            clause.t_engine_first_byte_ms = self.ms()

    def engine_trace(self, name: str) -> None:
        """TASK 307. One `httpcore` trace event for the open clause.

        First one wins, like `engine_first_byte`, so a retry inside one clause
        cannot overwrite the connect this clause actually paid for. An event
        not in `ENGINE_TRACE_FIELDS` is ignored: the hook sees about a dozen
        per request and only four of them are phases we read.
        """
        field = ENGINE_TRACE_FIELDS.get(name)
        if field is None:
            return
        clause = self._open()
        if clause is not None and getattr(clause, field) is None:
            setattr(clause, field, self.ms())

    def chunk_received(self, nbytes: int) -> ChunkMark | None:
        """A chunk the adapter yielded. `None` past the cap: the counts and the
        clause totals stay exact, only the per-chunk list stops."""
        now = self.ms()
        index = self.chunk_count
        self.chunk_count += 1
        self.byte_count += int(nbytes)
        clause = self._open()
        if clause is not None:
            if clause.t_first_chunk_ms is None:
                clause.t_first_chunk_ms = now
            clause.t_last_chunk_ms = now
            clause.chunks += 1
            clause.bytes += int(nbytes)
        if len(self.chunks) >= self.max_chunks:
            self.truncated = True
            return None
        mark = ChunkMark(index=index, bytes=int(nbytes), t_chunk_received_ms=now)
        self.chunks.append(mark)
        return mark

    def chunk_sent(self, mark: ChunkMark | None) -> None:
        """That chunk's frames have been handed to `send_bytes`. `mark` is
        `None` past the cap; the reply's last send is still recorded."""
        now = self.ms()
        self.t_last_sent_ms = now
        if mark is not None:
            mark.t_sent_to_pi_ms = now

    def clause_end(
        self,
        *,
        pause_ms: int = 0,
        error: str | None = None,
        trim: ClauseSilenceTrim | None = None,
        cushion: Any = None,
    ) -> None:
        clause = self._open()
        if clause is not None:
            clause.t_end_ms = self.ms()
            clause.pause_ms = int(pause_ms or 0)
            clause.error = error
            if cushion is not None:
                # BRIEF 675b (5): every hold and predicted dry of the clause,
                # on this reply's clock (`cushion.CUSHION_FIELDS`).
                clause.cushion = cushion.rows(self.t0)
            if trim is not None:
                # TASK 74. Copied field by field through the one tuple of
                # names, so the trim, the mark and the row cannot spell any of
                # them differently. A clause with no trim keeps its `None`s.
                for name in CLAUSE_TRIM_FIELDS:
                    setattr(clause, name, getattr(trim, name))
        self._clause = None

    def handover(self, src: int, dst: int, kind: str, at: float, seconds: float) -> None:
        """BRIEF 679 (3): one `HANDOVER_FIELDS` row; `at` monotonic."""
        if len(self.handovers) < HANDOVER_MAX_ROWS:
            self.handovers.append([int(src), int(dst), str(kind),
                                   round((at - self.t0) * 1000.0, 3),
                                   round(max(0.0, seconds) * 1000.0, 3)])

    # -- the record

    def totals(self) -> dict[str, Any]:
        """The four numbers the cells table is built from, plus the counts.

        `audio_s_per_wall_s` is the brief's real-time factor: audio seconds
        produced per wall second, so **above 1.0 is faster than real time**.
        `wall_s_per_audio_s` is its reciprocal, which is the sense task 05,
        task 06 and task 17 C.2 report RTF in (0.734 on `gx10-2` standalone);
        both are written so neither reader has to invert the other's.
        """
        first = self.clauses[0] if self.clauses else None
        last_chunk = max(
            (c.t_last_chunk_ms for c in self.clauses if c.t_last_chunk_ms is not None),
            default=None,
        )
        audio_s = self.byte_count / (2.0 * self.sample_rate) if self.sample_rate else 0.0
        produce_ms = (
            None if (first is None or last_chunk is None) else last_chunk - first.t_request_ms
        )
        per_wall = (
            None
            if not produce_ms or produce_ms <= 0
            else round(audio_s / (produce_ms / 1000.0), 4)
        )
        return {
            "clauses": len(self.clauses),
            "chunks": self.chunk_count,
            "chunks_recorded": len(self.chunks),
            "truncated": self.truncated,
            "bytes": self.byte_count,
            "audio_seconds": round(audio_s, 4),
            "t_first_request_ms": None if first is None else first.t_request_ms,
            "t_engine_first_byte_ms": None if first is None else first.t_engine_first_byte_ms,
            "t_first_chunk_ms": None if first is None else first.t_first_chunk_ms,
            "t_last_chunk_ms": last_chunk,
            "t_last_sent_ms": self.t_last_sent_ms,
            "produce_ms": None if produce_ms is None else round(produce_ms, 3),
            "audio_s_per_wall_s": per_wall,
            "wall_s_per_audio_s": (
                None if not per_wall else round(1.0 / per_wall, 4)
            ),
        }

    def row(
        self,
        *,
        session_id: str,
        socket_id: str,
        run_id: str | None = None,
        client_msg_id: str | None = None,
        reason: str = "audio_end",
        drive: bool = False,
        driven: bool = False,
        now_monotonic: float,
        now_wall: float,
    ) -> dict[str, Any]:
        """The `json` payload of one `tts_trace` ledger row. Pure."""
        return {
            "event": TTS_TRACE_EVENT,
            "run_id": run_id,
            "session_id": session_id,
            "socket_id": socket_id,
            "client_msg_id": client_msg_id,
            "reason": reason,
            "drive": bool(drive),
            "driven": bool(driven),
            "sample_rate": self.sample_rate,
            "t0_ts": _iso(now_wall - (now_monotonic - self.t0)),
            "totals": self.totals(),
            "clauses": [clause.as_row(self.sample_rate) for clause in self.clauses],
            "chunk_fields": list(CHUNK_FIELDS),
            "chunks": [chunk.as_row() for chunk in self.chunks],
            "handover_fields": list(HANDOVER_FIELDS),
            "handovers": [list(r) for r in self.handovers],
        }


#: The clause being synthesised in THIS task, or `None`. `VoiceSession._speak`
#: sets it; the engine reads it. Never set by the engine itself.
current_trace: contextvars.ContextVar[TtsTrace | None] = contextvars.ContextVar(
    "brain_tts_current_trace", default=None
)


def note_engine_request() -> None:
    """The adapter is about to ask the engine for this clause."""
    trace = current_trace.get()
    if trace is not None:
        trace.engine_request()


def note_engine_first_byte(nbytes: int = 0) -> None:
    """The engine's first byte of this clause, from inside the adapter."""
    trace = current_trace.get()
    if trace is not None:
        trace.engine_first_byte(nbytes)


async def note_engine_trace(name: str, info: Any = None) -> None:
    """TASK 307. The `trace` extension's callback, as httpcore calls it.

    It has to be a coroutine function: httpcore's async path raises TypeError
    on a plain function (`httpcore/_trace.py`, `atrace`). `info` is accepted
    and ignored -- it carries the connection object and the return value, and
    nothing in it is stamped. Installed only while a trace is open, so the
    deployed path with `BRAIN_TTS_TRACE` off never passes the extension at
    all.
    """
    trace = current_trace.get()
    if trace is not None:
        trace.engine_trace(name)


# --------------------------------------------------------------------------
# text shaping
# --------------------------------------------------------------------------


#: Task 26: the DeepSeek V4 Flash image runs `--reasoning-parser deepseek_v4`
#: and leaks a bare closing `</think>` into `content` even with
#: `chat_template_kwargs {"thinking": false}` -- measured in task 25 Part E.4,
#: where a 100k answer came back as `48273.</think>The calibration constant...`.
#: Nothing else in the brain strips angle-bracket markup: the `[TAG]` grammar
#: only removes bracketed action tags and `shape_text` only rewrites dashes and
#: emoji. Left in, the tag is SPOKEN, and under `first_clause_hold` it lands in
#: the first audio chunk -- the one task 26 Part D times.
#:
#: Applied to the accumulated hold buffer BEFORE the clause cut, not inside
#: `shape_text`, for two reasons: the cut runs first (`session.py` `on_tts`
#: calls `safe_release` before `_enqueue`), so a tag left in still perturbs
#: `FIRST_CUT_MIN_WORDS`; and a streamed tag can arrive split across frames, so
#: it is only whole once the buffer holds both halves.
_THINK_TAG_RE = re.compile(r"</?think\s*>", re.IGNORECASE)


def strip_reasoning_tags(text: str) -> str:
    """Remove bare `<think>` / `</think>` markers the reasoning parser leaks."""
    if not text:
        return text
    return _THINK_TAG_RE.sub("", text)


def shape_text(text: str) -> str:
    """The em-dash rewrite and the emoji strip, in one pass (rules 7).

    BRIEF 921 RIDER: and paired emphasis marks (`*Title*` -> `Title`,
    `mind.words.strip_emphasis`). Here because this is the one filter every
    clause passes on its way to the engine -- the session's `_enqueue` and
    `speak_fixed`, the presynth's clause 0 -- and a clause holds a pair whole
    where a streamed delta can split it.
    """
    out = _DASH_RE.sub(", ", strip_emphasis(text or ""))
    out = _EMOJI_RE.sub("", out)
    return re.sub(r"[ \t]{2,}", " ", out).strip()


def pause_ms_for(text: str) -> int:
    """Rules 7: "keyed on the ORIGINAL trailing mark (before em-dash rewrite)"."""
    tail = (text or "").rstrip()
    if not tail:
        return 0
    if tail[-1] in SENTENCE_MARKS:
        return PAUSE_SENTENCE_MS
    if tail[-1] in CLAUSE_MARKS:
        return PAUSE_CLAUSE_MS
    return 0


def terminal_mark_class(text: str) -> str:
    """Which kind of boundary this clause ended on, from its ORIGINAL text.

    TASK 74. `pause_ms` cannot answer this: `PAUSE_CLAUSE_MS` is 0, so a clause
    that ended on `,` and a clause the 200-character ceiling cut mid-phrase
    record the same `pause_ms: 0` and are indistinguishable on the row. Nor can
    the recorded `text`: `CLAUSE_TEXT_MAX_CHARS` bounds it at 120 characters, so
    a clause longer than that has no trailing mark left to read. This is taken
    from the UNTRUNCATED string, at `clause_start`, which is the one moment the
    whole clause is in hand -- and it is what makes the trim's effect on Ryan's
    own replies measurable by boundary kind.

    Keyed exactly as `pause_ms_for` keys its pause, on the trailing mark before
    the em-dash rewrite, so the two cannot tell different stories.
    """
    tail = (text or "").rstrip()
    if not tail:
        return TERMINAL_MARK_NONE
    if tail[-1] in SENTENCE_MARKS:
        return TERMINAL_MARK_SENTENCE
    if tail[-1] in CLAUSE_MARKS:
        return TERMINAL_MARK_CLAUSE
    return TERMINAL_MARK_NONE


# --------------------------------------------------------------------------
# the clause silence trim
# --------------------------------------------------------------------------
#
# TASK 74, implementing gx10-2's B.7/B.7b/B.7c/B.7d measurement of stored PCM.
#
# WHAT WAS MEASURED. Over ten bench clauses of 17-191 characters the engine put
# 450-900 ms of leading silence in front of the speech (median 490, mean 546,
# sd 133) at r = -0.455 against character count -- the 17-character clause
# carried a 680 ms head. The tail ran about 165 ms. Two independent fits agree
# on the fixed per-clause overhead to ten milliseconds: gx10-2's ten bench
# clauses give `0.951 + 0.0501 x chars` (r 0.991) and our own 1,091 live
# clauses `0.961 + 0.0573 x chars`, so ~0.95 s is fixed per clause, of which
# ~655 ms is MEASURED silence and the rest is low-level audio at the edges.
#
# WHY IT MATTERS TO THE PERSON IN THE ROOM. The head is not proportional, so it
# cannot be a synthesis cost that scales -- and when the cutter splits a long
# sentence it lands MID-SENTENCE, which is the "about 500 ms, mid-sentence"
# Ryan reported. The same head delays the first audible word of every reply.
#
# THE THREE THINGS THAT DECIDE THE DESIGN.
#
#   1. **Never subtract a constant.** The spread is 450-900 ms and leading text
#      moves it (plain 480 ms, "Hey, Ryan." 600, "Ryan," 540, "So," 500, an
#      "Okay, --" filler 990; n=1 per variant at a pinned seed, which
#      establishes that leading text moves the head and not by how much). So
#      the head is DETECTED per clause.
#   2. **The quiet head is not digitally silent.** The filler's head had 3,672
#      of its first 14,400 samples exactly zero against the plain clause's
#      9,938. A trim keyed on exact zeros therefore behaves differently on a
#      first clause than on a later one. This one is keyed on LEVEL.
#   3. **Every onset is ramped.** The first frame above -40 dBFS sat at -21 to
#      -39 dBFS and reached working level 20-40 ms later (four frames on a
#      169-character clause). A cut AT the crossing clips the first phoneme's
#      attack, so `CLAUSE_TRIM_PREROLL_MS` before it is kept.
#
# WHAT IS NOT CUT, AND WHAT PAYS FOR THE TAIL INSTEAD. The engine's bytes are
# cut only at the HEAD. The contract's deliberate inter-clause pause
# (`pause_ms`) is the gateway's own zeros, appended by `_send_frames` AFTER
# this object has seen the last of the engine's bytes, and it never passes
# through here -- but it is now SHORTENED by what this object measured, which
# is the whole of the tail's fix: silence is silence, so a clause that already
# ended in 165 ms of it is owed 35 ms of pause and not 200. Nothing is held
# for and nothing is cut, so no byte of speech is ever delayed to buy it.
# And a clause in which no frame ever crosses the threshold is passed through
# whole with a tail of zero -- no onset means no speech, and so no trailing
# run to trail anything. That is what keeps `StubTtsEngine`, which synthesises
# pure silence, byte for byte and pause for pause what it was for every
# offline test that speaks.

#: The analysis frame. 10 ms is gx10-2's own frame in B.7.
CLAUSE_TRIM_FRAME_MS = 10
#: **The threshold, in dBFS RMS.** Below the -40 dBFS at which gx10-2 found the
#: first ramped frame (-21 to -39 dBFS), so the whole ramp is on the audio side
#: of it, and well above the filler head's quiet.
CLAUSE_TRIM_LEVEL_DBFS = -50.0
#: **The MEASUREMENT floor, and it is NOT the threshold.** TASK 80.
#: `head_max_db` has to read the frames the threshold REJECTED -- that is
#: its whole point, since a phoneme the head trim cut is by construction
#: under -50 dBFS -- and `_frame_dbfs` returns `None` for every one of
#: them when it is handed the threshold's own peak floor. So the dropped
#: head is measured against this instead. Twenty decibels under the
#: threshold: a 10 ms frame whose RMS is below -70 dBFS is about ten
#: counts of a 16-bit sample, which is dither and not a phoneme, and the
#: peak rejection at this floor keeps a digitally silent head costing
#: exactly what it cost before (0.37 ms per 1.2 s of head, measured on
#: gx10-1; a head that is quiet rather than silent throughout pays the
#: per-sample square on every frame of it and costs 1.36 ms).
CLAUSE_TRIM_MEASURE_DBFS = -70.0
#: **Where the head CUT is taken from: the RISE, not the -50 onset. Brief
#: 662c.** The cut is `CLAUSE_TRIM_PREROLL_MS` before the first 10 ms frame
#: louder than THIS, and the -50 dBFS crossing (`CLAUSE_TRIM_LEVEL_DBFS`) is
#: still what `onset_ms` and `onset_level_db` record. It is the measurement
#: floor's own number and for the floor's own reason -- a frame under -70
#: dBFS RMS is about ten counts of a 16-bit sample, dither and not a phoneme
#: -- so no new level is introduced.
#:
#: WHY THE -50 CROSSING WAS THE WRONG PLACE TO CUT FROM. On 103 stored clips
#: of this engine and voice (62 clauses, `bench-archive/80` and `/72`, the
#: chunk-size re-renders of `/92`, `/78`; task 78's stand-in, the same model,
#: voice reference, seed and `chunk_size` 8 as the live unit) a soft start
#: climbs out of the digital floor (-95 to -105 dBFS) through -70 and sits at
#: -52 to -60 for up to 120 ms before it crosses -50. Cut at that crossing
#: less 40 ms, 9 of 103 clips lost a frame within 40 dB of the clip's own
#: peak (the loudest dropped, -53.1 dBFS on a -13.9 peak) and 15 lost one
#: within 50 dB -- the soft "f" of "fair" was cut 30 ms short. That is the
#: September report of clipped-sounding words, on this engine's own PCM.
#: Cut from the -70 rise instead, 0 of 103 drop a frame within 50 dB of
#: their peak (the loudest dropped frame anywhere is -83.8 dBFS, 72 dB under
#: its peak), the median cut moves from 480 to 450 ms, and a head that is
#: quiet rather than silent -- the "Okay, --" filler's -60 to -75 dBFS bed --
#: is KEPT rather than cut through (max cut 1,070 -> 830 ms).
CLAUSE_TRIM_RISE_DBFS = CLAUSE_TRIM_MEASURE_DBFS
#: **Kept BEFORE the rise.** Brief 662c re-derived it on the stored clips: it
#: is no longer the -40 attack of B.7b (the cut is now ahead of the whole
#: attack) but the part of the rise that is still under -70 -- the frames
#: between the digital floor (-90) and the -70 frame. That run is 0-30 ms on
#: 102 of 103 clips (p50 10); 40 ms is that plus the one frame the 10 ms grid
#: can straddle. The one longer run is a slow -84 to -71 lead-in (50 ms, whose
#: one dropped frame of it is -84 dBFS, 72 dB under its peak). Ahead of the
#: -50 onset a clip therefore keeps 40 ms plus its rise: p50 50, p90 130, and
#: on a quiet-not-silent head the whole bed (up to 1,090).
#: `bench/662c/gx10-2/onset_rule.py` is the derivation and its output.
CLAUSE_TRIM_PREROLL_MS = 40
#: **The head bound: a bound on the HOLD, and since brief 662 never a cut.**
#: The longest head measured was 990 ms. Up to this the cut is the onset's
#: own position less the pre-roll; past it with no onset the scan STOPS and
#: the clause is released WHOLE. Task 80 had cut such a clause to the bound
#: less the pre-roll; brief 662 put it back to whole, because a head with no
#: frame over the threshold in 1.2 s is the one place a word quieter than the
#: threshold can be hiding. The scan still stops at the bound (task 80's
#: other half), so the answer is the same however the engine delivered the
#: clause -- the chunking invariance the live record rests on.
CLAUSE_TRIM_HEAD_MAX_MS = 1200
#: **The bound on the MEASURED tail**, and no longer a bound on anything held:
#: the trailing run is read off what the socket already has and subtracted
#: from the pause that follows, so this caps how much of a pause a clause can
#: be credited with having already played. The measured tail ran ~165 ms; a
#: run four times that is more likely to be a detector fault than a tail, and
#: past it the pause is shortened by 400 ms and no more.
#:
#: **There is no post-roll any more.** One existed to keep 40 ms of the
#: release ramp when the tail was CUT; nothing is cut now, so nothing has to
#: be protected from the cut, and a constant that no arithmetic applies is a
#: label rather than a number.
CLAUSE_TRIM_TAIL_MAX_MS = 400
#: **BRIEF 662d: THE ONSET IS A RISE OUT OF THE CLIP'S OWN BED.** 662c's rise
#: was a fixed -70 dBFS, and on the live voice a quiet bed above -70 starts
#: within the first 40 ms of some clips (tts_trace 2026-11-28 04:12-04:13Z:
#: two of five clause-0 cuts were 0, shipping 800 and 1,232 ms of bed). So the
#: bed is MEASURED on the clip's own opening -- its first
#: `CLAUSE_TRIM_BED_MS` -- and the onset is the first frame more than
#: `CLAUSE_TRIM_BED_RISE_DB` over the loudest frame of that opening, HELD for
#: `CLAUSE_TRIM_BED_HOLD_MS`. The threshold never falls under 662c's -70
#: (`CLAUSE_TRIM_RISE_DBFS`): a digitally silent opening reads as a bed AT the
#: floor and its cut is 662c's. Where the bed raised the threshold, the cut is
#: walked back from the onset over the frames that had already left the bed
#: (louder than its loudest opening frame), and the pre-roll is kept ahead of
#: THAT, so a soft start that climbs slowly out of the bed keeps its climb.
#:
#: **DECLINED, AND SENT WHOLE**, when the opening is not a steady bed: its
#: loudest frame more than `CLAUSE_TRIM_BED_STEADY_DB` over its median
#: (`whole_unsteady` -- something is already happening in it), or louder than
#: `CLAUSE_TRIM_LEVEL_DBFS` (`whole_loud_opening` -- a clip that opens on
#: speech). Frame levels in the opening are clamped at
#: `CLAUSE_TRIM_RISE_DBFS - CLAUSE_TRIM_BED_RISE_DB`, so digital silence and
#: dither read as one steady floor.
#:
#: Derived on the stand-in set with beds added (`bench/662d/gx10-2/bed_rule.py`,
#: its output `bed-rule.txt`): 103 clips, each as stored and with a Gaussian
#: and a REAL bed (the stand-in's own -62..-85 quiet head, looped) added at
#: -70..-54 dBFS. At these numbers no clip's cut is ahead of its speech's
#: start, every clip as stored is cut (662c cut 102), and near-silence
#: shipped ahead of the -50 onset is p50 40-50 / p90 70-120 ms, under 120 ms
#: on 88-99 % of clips by bed -- the rest are soft starts whose -70 to -50
#: climb is the near-silence. The steadiness test is the number that moved:
#: at 6 dB a real bed is declined on 9-13 % of clips (p90 near-silence
#: 480 ms); at 10, on 0-5 %. Re-derived from the head ring by re-running the
#: same script with `--ring`.
CLAUSE_TRIM_BED_MS = 100
CLAUSE_TRIM_BED_STEADY_DB = 10.0
CLAUSE_TRIM_BED_RISE_DB = 6.0
CLAUSE_TRIM_BED_HOLD_MS = 30
#: The bed rule's own switch. ON (decision 220); off is 662c's rule exactly.
CLAUSE_TRIM_BED_ENV = "BRAIN_CLAUSE_TRIM_BED"
#: The trim's decision on clause 0's head, for the head ring.
TRIM_DECISIONS = (
    "cut",
    "whole_unsteady",
    "whole_loud_opening",
    "whole_bounded",
    "whole_no_onset",
    "head_off",
    "trim_off",
)
#: The seven numbers the trim writes on the clause row. Shared by the writer and
#: every reader as ONE tuple, and the attribute names on `ClauseSilenceTrim`
#: and `ClauseMark` are these same strings, so no third spelling exists.
#: The last two are TASK 80's, appended rather than inserted so a reader
#: that indexes the tuple reads the same five it always did.
CLAUSE_TRIM_FIELDS = (
    "head_trim_ms",
    "tail_ms",
    "pause_applied_ms",
    "onset_level_db",
    "head_trim_bounded",
    "onset_ms",
    "head_max_db",
)
#: The kill switch, for the same reason the trace has one: this is the live
#: speech path. Default ON -- the trim is the fix, not an experiment.
CLAUSE_TRIM_ENV = "BRAIN_CLAUSE_TRIM"
#: **The HEAD HOLD's own switch. ON, for the reply's FIRST clause only (brief
#: 662).** The tail costs nothing -- it is measured off what has already gone,
#: never held for (see `ClauseSilenceTrim`) -- but the head trim can only work
#: by HOLDING the clause's first chunks until the onset is found. It was off
#: from task 74 to brief 662 because its safety against the body client was
#: unestablished; brief 662 established it by test, and the three readings
#: are these (`body/src/body/shell/audio.py`, body 0.8.21):
#:
#:   * **Nothing reaches the Pi during the hold, `audio.start` included.**
#:     `VoiceSession._speak` sends `audio.start` with the first piece the trim
#:     RELEASES, not on the engine's first chunk. So the body's
#:     `_on_audio_start` -- which rebases `origin_sample`, arms the
#:     first-speech stamp and flushes the filler -- runs at the onset. The
#:     FILLER keeps playing through the hold instead of being dropped onto an
#:     empty device, and no gap opens between the flush and the first PCM.
#:     This is also what keeps anchors right on the body: `played_stream_
#:     samples` counts device samples from `origin_sample`, so a gap between
#:     `audio.start` and the first PCM would have been counted as played and
#:     fired every anchor of the reply that much EARLY.
#:   * **`SpeakerBuffer`'s prefill is untouched.** The flush at `audio.start`
#:     empties the buffer and `drop_filler` re-arms `_priming`, so `pull`
#:     plays zeros until `PREFILL_MS` (80 ms) of the reply is queued -- the
#:     same cushion as before the hold, now built from the pre-roll and the
#:     onset instead of from the engine's silence. A zero-fill there is a
#:     SILENT CALLBACK, never an underrun, exactly as before.
#:   * **The timers never see the hold.** `END_IDLE_GRACE_S` (10 s) counts
#:     from `audio.start`, which now comes after it; `UNSTARTED_RUN_DEADLINE_S`
#:     (15 s) bounds attach to `audio.start`, and the hold is at most
#:     `CLAUSE_TRIM_HEAD_MAX_MS` of audio, about 0.8 s of wall clock at the
#:     engine's 1.49x.
#:
#: A barge during the hold cancels the clause with nothing on the wire (the
#: held head goes with the trim). The decode pacing's `audio_sent` release
#: does NOT move: it is still taken on the engine's first chunk, so request 2
#: is asked for exactly when it was before the hold.
#: `tests/rules/test_first_clip_onset.py` holds all of it.
#:
#: **LATER CLAUSES WERE NOT HELD until brief 675b.** Their leading silence
#: was taken for the inter-clause pause the listener hears. On the replies
#: since 08:05Z on 11-28 it is not a pause but a cost: every untrimmed clause
#: 1+ carried ~400-560 ms of engine silence on a hand-over where the Pi was
#: already dry on 8 of 10. So with `CLAUSE_TRIM_HEAD_ALL_ENV` on (the
#: default) EVERY clause's head is trimmed by the same rule -- 662d's bed
#: rule, its two refusals (`whole_unsteady`, `whole_loud_opening`) and the
#: `CLAUSE_TRIM_HEAD_MAX_MS` bound -- and the pause between two clauses is
#: the contract's `pause_ms` less the measured tail, as it already was. The
#: September heads over 990 ms (tts_trace 560695 clauses 2, 5, 6 at
#: 1,000-1,010 ms; 569489 clause 1 at 1,100) were all on later clauses and
#: all under the bound, so the hold on them is bounded at 1.2 s of audio and
#: a head past it is sent whole. Only clause 0 goes to the head ring.
CLAUSE_TRIM_HEAD_ENV = "BRAIN_CLAUSE_TRIM_HEAD"
#: BRIEF 675b: the head hold on EVERY clause, not clause 0 only. ON (decision
#: 220); off is 662's clause-0-only hold exactly. Under `CLAUSE_TRIM_HEAD_ENV`:
#: with the head hold off, no clause is held.
CLAUSE_TRIM_HEAD_ALL_ENV = "BRAIN_CLAUSE_TRIM_HEAD_ALL"
_FALSE = ("0", "false", "no", "off")


def clause_trim_enabled(env: Any = None) -> bool:
    """`BRAIN_CLAUSE_TRIM`, read per session. On unless told otherwise."""
    value = (env if env is not None else os.environ).get(CLAUSE_TRIM_ENV, "")
    return str(value).strip().lower() not in _FALSE


def clause_trim_head_enabled(env: Any = None) -> bool:
    """`BRAIN_CLAUSE_TRIM_HEAD`. **On** unless told otherwise (brief 662); it
    applies to a reply's first clause only, see above."""
    value = (env if env is not None else os.environ).get(CLAUSE_TRIM_HEAD_ENV, "")
    return str(value).strip().lower() not in _FALSE


def clause_trim_head_all_enabled(env: Any = None) -> bool:
    """`BRAIN_CLAUSE_TRIM_HEAD_ALL`. **On** unless told otherwise (brief 675b):
    the head hold applies to every clause of a reply."""
    value = (env if env is not None else os.environ).get(CLAUSE_TRIM_HEAD_ALL_ENV, "")
    return str(value).strip().lower() not in _FALSE


def clause_trim_bed_enabled(env: Any = None) -> bool:
    """`BRAIN_CLAUSE_TRIM_BED`. **On** unless told otherwise (brief 662d)."""
    value = (env if env is not None else os.environ).get(CLAUSE_TRIM_BED_ENV, "")
    return str(value).strip().lower() not in _FALSE


def _frame_dbfs(frame: bytes, floor_peak: int) -> float | None:
    """The frame's RMS in dBFS, or `None` when it is certainly below.

    **The peak is the fast path and it is exact as a rejection.** RMS never
    exceeds peak, so a frame whose peak is at or under `floor_peak` -- the
    sample value the threshold corresponds to -- cannot be over the threshold,
    and `max`/`min` on an `array` are one C loop each. The per-sample square is
    paid only by the handful of frames that survive that test, which is why
    this costs about a millisecond a clause on the path between the engine
    and the socket: the head is scanned only until the onset or
    `CLAUSE_TRIM_HEAD_MAX_MS`, whichever comes first, the middle of the
    clause is never scanned at all, and the trailing run is scanned once, at
    the end, over the last `CLAUSE_TRIM_TAIL_MAX_MS` and no more.

    **The floor is the caller's**, and the head scan passes
    `CLAUSE_TRIM_MEASURE_DBFS`'s rather than the threshold's, because a
    frame the head trim DROPS is under the threshold by construction and
    the fast path would report `None` for every one of them. Measured on
    gx10-1 over 120 frames -- a whole bounded head -- that costs 0.37 ms
    when the head is digitally silent (the peak test still rejects every
    frame) and 1.36 ms when it is quiet rather than silent throughout.
    """
    samples = array("h")
    samples.frombytes(frame)
    if not samples:
        return None
    peak = max(max(samples), -min(samples))
    if peak <= floor_peak:
        return None
    total = 0
    for sample in samples:
        total += sample * sample
    rms = math.sqrt(total / len(samples))
    if rms <= 0.0:
        return None
    return 20.0 * math.log10(rms / 32768.0)


class ClauseSilenceTrim:
    """One clause's silence trim, fed the engine's chunks in order.

    `feed()` returns the pieces to send NOW -- a list, because the engine's
    chunk boundaries are preserved through the hold and the trace records them
    as the engine's own. `flush()` returns what the HEAD still holds and must
    be called exactly once when the stream ends; it is also where the trailing
    run is measured. `pause_after()` then says how much of the contract's
    pause is still owed.

    **THE HEAD IS HELD.** It can reach 990 ms and one chunk of the engine's
    body at `chunk_size 8` is 640 ms of audio, so the head can span two chunks:
    releasing the first chunk before the onset is known would send silence that
    can no longer be taken back. So the first chunks are HELD until the onset
    is found or the bound is reached. The hold costs nothing audible -- what is
    held is the silence being removed -- and it moves the first audible sample
    of the clause earlier by the whole length of the head.

    **THE TAIL IS NOT HELD, AND THIS IS THE CORRECTION OF 173c4b4e.** The tail
    began as a rolling window of the last 440 ms, released at `flush()`, and
    the note above it said it delayed nothing because the clause's last byte
    left at the same instant it always had. That was true of the LAST byte and
    false of every other one: a rolling window delays each byte by the whole
    window, so the first SOUND of a clause arrived 440 ms of audio late --
    295 ms of wall clock at the engine's 1.4925x, and 258 ms measured end to
    end on `tests/rules/test_tool_turn_lookahead.py`'s sequence harness (first
    audible PCM at the socket, 0.714 s with the trim on against 0.456 s with
    it off) -- to buy back ~165 ms of silence nobody was waiting on. A cost at
    the start of every clause for a saving at the end of one.

    **WHICH byte it delayed depended on the head hold**, which is why the
    window could look free. With the hold off the clause's own leading silence
    goes straight out and fills the window on its way past, so the FIRST byte
    left on time and only the onset was late; with the hold on, the head is
    dropped and the window then fills with speech, so the first byte was the
    late one. Either way the person in the room waits the same 295 ms for the
    first sound, which is the reading that matters and the one the test above
    takes.

    So silence is SWAPPED FOR THE PAUSE instead of held for. Every byte goes
    out the instant it arrives; the last `CLAUSE_TRIM_TAIL_MAX_MS` of what has
    ALREADY BEEN SENT are mirrored (a copy of bytes the socket has, not a hold
    on bytes it has not); at `flush()` the trailing silent run in that mirror
    is measured as `tail_ms`; and the gateway then appends `pause_ms -
    tail_ms` of its own zeros rather than `pause_ms`. A sentence boundary
    (pause 200) with the median 130 ms tail appends 70 ms and the total
    silence at the boundary is what it always was.

    **A CEILING CUT KEEPS ITS TAIL.** `PAUSE_CLAUSE_MS` is 0 and a ceiling cut
    asks for no pause at all, so there is nothing to subtract from and the
    clause's own 165 ms stays on the wire. That is the price of not holding,
    it is paid at a boundary that is mid-sentence rather than between
    sentences, and it is deliberate: 165 ms of silence heard once at a cut is
    cheaper than 295 ms of delay heard at the start of every clause.
    """

    __slots__ = (
        "enabled",
        "head",
        "head_trim_ms",
        "tail_ms",
        "pause_applied_ms",
        "onset_level_db",
        "head_trim_bounded",
        "onset_ms",
        "head_max_db",
        "_level",
        "_rise",
        "_floor_peak",
        "_frame",
        "_bytes_per_ms",
        "_preroll",
        "_head_max",
        "_tail_max",
        "_onset",
        "_head_done",
        "_flushed",
        "_head_chunks",
        "_head_buf",
        "_scanned",
        "_mirror",
        "_mirror_keep",
        "_measure_peak",
        "_head_max_level",
        "_head_levels",
        "_sniff_base",
        "decision",
        "bed_db",
        "threshold_db",
        "kept",
        "_keep_left",
        "_bed",
        "_bed_done",
        "_bed_frames",
        "_bed_peak",
        "_bed_clamp",
        "_hold",
        "_thresh",
    )

    def __init__(
        self,
        *,
        sample_rate: int = TTS_SAMPLE_RATE,
        enabled: bool = True,
        head: bool = True,
        level_dbfs: float = CLAUSE_TRIM_LEVEL_DBFS,
        bed: bool = True,
        keep_ms: int = 0,
    ) -> None:
        rate = int(sample_rate or TTS_SAMPLE_RATE)
        self.enabled = bool(enabled)
        #: BRIEF 662d. The trim's decision on the head, one of
        #: `TRIM_DECISIONS`; `None` until it is made.
        self.decision: str | None = None
        if not self.enabled:
            self.decision = "trim_off"
        elif not head:
            self.decision = "head_off"
        #: The opening's bed (its loudest frame, clamped) and the threshold
        #: the onset had to clear, in dBFS. `None` until measured.
        self.bed_db: float | None = None
        self.threshold_db: float | None = None
        #: BRIEF 662d: the first `keep_ms` of the clause AS RECEIVED from the
        #: voice model, a copy for the head ring. Empty unless asked for,
        #: which is clause 0 only (`VoiceSession._clause_trim`).
        self.kept = bytearray()
        self._keep_left = max(0, int(rate * 2 * int(keep_ms or 0) / 1000)) & ~1
        #: The bed rule on? Off is 662c's fixed -70 rise, unheld, exactly.
        self._bed = bool(bed)
        self._bed_done = not self._bed
        self._thresh = float(CLAUSE_TRIM_RISE_DBFS)
        #: Hold the first chunks until the onset? With this off the clause is
        #: never withheld: the frames are still measured, so `onset_level_db`
        #: and the tail trim are exactly what they would be, and the head is
        #: simply let through. `CLAUSE_TRIM_HEAD_ENV` says when it is on: a
        #: reply's first clause, and no other (brief 662).
        self.head = bool(head)
        self.head_trim_ms = 0.0
        #: **The trailing silent run, measured at `flush()` off bytes already
        #: sent.** `None` until it has been measured, which is not the same
        #: answer as 0.0: a clause the trim never ran on, or one cancelled
        #: before its stream ended, has no reading, while a clause that ended
        #: on speech has a reading of nothing.
        self.tail_ms: float | None = None
        #: What `pause_after()` last decided, for the clause row. `None` until
        #: a pause is decided at all -- a backend failure ends the clause
        #: without one.
        self.pause_applied_ms: int | None = None
        self.onset_level_db: float | None = None
        #: The head ran past `CLAUSE_TRIM_HEAD_MAX_MS` with no onset in it,
        #: and so -- since brief 662 -- the clause went out WHOLE (task 80
        #: had cut it to the bound; the brief keeps the hold's bound as a
        #: bound on the HOLD and never on a word).
        self.head_trim_bounded = False
        #: TASK 80. The onset's position in this clause's own stream, in
        #: ms, counting the dropped bytes -- so the cut is exactly
        #: `max(0, min(onset, CLAUSE_TRIM_HEAD_MAX_MS) - preroll)` for the
        #: onset as the SCAN reads it, on its flat 10 ms grid. When the
        #: field is filled in by the sniff instead (the hold off, or the
        #: part of a bounded clause after the cut) it is that same onset
        #: read on the pieces' own grid, to within one frame either way,
        #: so the arithmetic above can be a few ms out against it;
        #: `_sniff_onset` says why, with the measurements. **Written with
        #: the head hold OFF as well**, where nothing is held and nothing
        #: is cut. `None` until a frame crosses the threshold, and on a
        #: clause where none ever does.
        self.onset_ms: float | None = None
        #: TASK 80. The loudest 10 ms frame among the bytes actually
        #: DROPPED, in dBFS RMS. `None` when nothing was dropped, and when
        #: no dropped frame reached `CLAUSE_TRIM_MEASURE_DBFS`.
        self.head_max_db: float | None = None
        self._level = float(level_dbfs)
        #: Brief 662c: the level the head CUT is taken from (the rise out of
        #: the floor), distinct from `_level`, the onset the row records and
        #: the tail is measured against -- the tail is untouched by 662c.
        self._rise = float(CLAUSE_TRIM_RISE_DBFS)
        # The sample value the threshold is: peak at or under this cannot be
        # RMS over it. `int()` truncates downward, so the rejection stays safe.
        self._floor_peak = int(32768.0 * (10.0 ** (self._level / 20.0)))
        # The same arithmetic at the MEASUREMENT floor. It is below
        # `_floor_peak` by construction, which is why one measurement at
        # this floor can serve the onset test too: a frame this rejects
        # would have been rejected by the threshold's floor as well.
        self._measure_peak = int(
            32768.0 * (10.0 ** (CLAUSE_TRIM_MEASURE_DBFS / 20.0))
        )
        self._bytes_per_ms = rate * 2 / 1000.0
        self._frame = max(2, (rate * 2 * CLAUSE_TRIM_FRAME_MS // 1000) & ~1)
        self._preroll = self._frame * (CLAUSE_TRIM_PREROLL_MS // CLAUSE_TRIM_FRAME_MS)
        self._bed_frames = CLAUSE_TRIM_BED_MS // CLAUSE_TRIM_FRAME_MS
        self._hold = (
            max(1, CLAUSE_TRIM_BED_HOLD_MS // CLAUSE_TRIM_FRAME_MS) if self._bed else 1
        )
        self._bed_clamp = float(CLAUSE_TRIM_RISE_DBFS) - CLAUSE_TRIM_BED_RISE_DB
        self._bed_peak = int(32768.0 * (10.0 ** (self._bed_clamp / 20.0)))
        self._head_max = self._frame * (CLAUSE_TRIM_HEAD_MAX_MS // CLAUSE_TRIM_FRAME_MS)
        self._tail_max = self._frame * (CLAUSE_TRIM_TAIL_MAX_MS // CLAUSE_TRIM_FRAME_MS)
        #: The mirror is one frame longer than the longest measurable run, so
        #: a run AT the bound still has the frame of speech before it inside
        #: the window to be bounded against.
        self._mirror_keep = self._tail_max + self._frame
        self._onset = False
        self._head_done = not (self.enabled and self.head)
        self._flushed = False
        self._head_chunks: list[bytes] = []
        self._head_buf = bytearray()
        self._scanned = 0
        #: The running maximum of the scanned head, and every frame that
        #: SET one, as `(byte offset, dBFS)`. Only the maxima are kept --
        #: one entry for a head of constant noise -- and that is enough to
        #: report the maximum over the DROPPED region exactly once the cut
        #: is known; see `_dropped_max_db`.
        self._head_max_level: float | None = None
        self._head_levels: list[tuple[int, float]] = []
        #: Where the next sniffed piece begins in the clause's own stream,
        #: so `onset_ms` off the pass-through path is an absolute position.
        #: Starts at the cut, because the dropped bytes are still counted.
        self._sniff_base = 0
        #: **A copy of the last bytes already SENT**, never a hold on bytes
        #: not yet sent. Bounded at `_mirror_keep` -- about 20 kB at 24 kHz --
        #: and read once, at `flush()`.
        self._mirror = bytearray()

    # -- the wire

    def feed(self, pcm: bytes) -> list[bytes]:
        """The pieces of `pcm` to send now; `[]` only while the HEAD is held.

        Past the head this returns the chunk it was given, every time and
        whole. Nothing here withholds a byte for the tail's sake.
        """
        if not pcm:
            return []
        if self._keep_left:
            # A copy, bounded; nothing here waits on the ring.
            take = pcm[: self._keep_left]
            self.kept += take
            self._keep_left -= len(take)
        if not self.enabled:
            return [pcm]
        if not self._head_done:
            self._head_chunks.append(pcm)
            self._head_buf += pcm
            released = self._scan_head(final=False)
            return [] if released is None else self._pass(released)
        return self._pass([pcm])

    def flush(self) -> list[bytes]:
        """What the HEAD still holds, and the tail's measurement.

        Idempotent, and it must be CALLED: the head hold must never be able to
        lose audio, so every path out of the clause flushes -- including the
        backend-failure path, where the engine raised with the head still
        held. Guarded rather than merely documented, because a second call
        would otherwise re-measure an emptied mirror and reset `tail_ms` to
        zero on a clause that had a tail.

        **Nothing is released here for the tail's sake**, because nothing was
        held for it: what this returns is the head, on the two paths that can
        still be holding one (a clause shorter than its own head, and a clause
        whose engine raised inside it).
        """
        if not self.enabled or self._flushed:
            return []
        self._flushed = True
        out: list[bytes] = []
        if not self._head_done:
            released = self._scan_head(final=True)
            if released:
                out.extend(self._pass(released))
        # No frame of this clause ever crossed the threshold: no speech, so no
        # trailing run to trail anything, and a reading of zero rather than of
        # the whole clause. This is what keeps a synthetic silent clause --
        # `StubTtsEngine`'s whole output -- owed its whole pause.
        self.tail_ms = self._measure_tail() if self._onset else 0.0
        self._mirror = bytearray()
        return [piece for piece in out if piece]

    def pause_after(self, pause_ms: int) -> int:
        """**The gateway's own zeros still owed after this clause, in ms.**

        `max(0, pause_ms - tail_ms)`: the clause has already played `tail_ms`
        of silence, so that much of the contract's pause is spent. A tail
        longer than the pause takes it to zero and no further -- the audio is
        on the wire and cannot be shortened from here, which is the ceiling
        cut's case and the deliberate cost of not holding.

        With no measurement (the trim off, or a clause cancelled before its
        stream ended) the pause is returned untouched: a reading that was
        never taken shortens nothing.
        """
        pause = int(pause_ms or 0)
        tail = self.tail_ms
        applied = pause if tail is None else max(0, pause - int(round(tail)))
        self.pause_applied_ms = applied
        return applied

    # -- the head

    def _scan_head(self, *, final: bool) -> list[bytes] | None:
        """Scan the held head for the onset. `None` means keep holding.

        **The scan stops at the bound and so does the cut.** Scanning past
        it made the cut a fact about the TRANSPORT: everything already
        buffered was scanned before the bound was tested, so the same
        clause was cut at its onset wherever that was when the engine
        delivered it in one write, and not cut at all when it arrived in
        pieces. `head_trim_ms` is a position in the clause's own waveform
        and must not also be a reading of how it was handed over.
        """
        if not self._bed_done:
            # BRIEF 662d: the bed is read off the opening before any frame is
            # tested against it, so nothing is decided until the opening is
            # whole (or the stream ends inside it).
            if len(self._head_buf) < self._bed_frames * self._frame and not final:
                return None
            if not self._measure_bed():
                return self._release_head(0)
        avail = len(self._head_buf) // self._frame
        frames = min(len(self._head_buf), self._head_max) // self._frame
        while self._scanned < frames:
            start = self._scanned * self._frame
            # Measured at the MEASUREMENT floor, not the threshold's: the
            # threshold's peak rejection returns `None` for every frame
            # this scan is about to DROP, which is exactly the set
            # `head_max_db` has to describe. The onset decision is
            # untouched by the lower floor -- a frame the threshold's peak
            # test rejects has an RMS at or under the threshold and so
            # cannot be an onset either way.
            level = self._level_at(self._scanned, self._measure_peak)
            if level is not None and level > self._thresh:
                # BRIEF 662d: the rise must be HELD. Its next frames may not
                # have arrived yet; then the head keeps holding, so the answer
                # is the same however the engine delivered the clause.
                end = self._scanned + self._hold
                if end > avail and not final:
                    return None
                if all(
                    (lv := self._level_at(j, self._measure_peak)) is not None
                    and lv > self._thresh
                    for j in range(self._scanned + 1, min(end, avail))
                ):
                    rise = self._walk_back(self._scanned) * self._frame
                    # BRIEF 662c: the cut is taken from the RISE, and the -50
                    # onset is still what the row records. It is read here
                    # off the same flat buffer when the held bytes already
                    # reach it, so on the hold path it stays exact;
                    # otherwise the sniff finds it on the way out.
                    self._find_onset_in_held(rise)
                    self.decision = "cut"
                    return self._release_head(max(0, rise - self._preroll))
            if level is not None and (
                self._head_max_level is None or level > self._head_max_level
            ):
                self._head_max_level = level
                self._head_levels.append((start, level))
            self._scanned += 1
        if self._scanned * self._frame >= self._head_max:
            # **The bound, and past it the clause goes out WHOLE** (brief
            # 662, reverting task 80's cut-to-the-bound). No frame inside
            # `CLAUSE_TRIM_HEAD_MAX_MS` crossed the threshold, so whatever is
            # there is not an onset this detector can see -- and the one
            # thing a head trim must never do is eat a word quieter than its
            # threshold. So the hold ends, nothing is dropped, and the row
            # says the bound was reached. The scan still stops here, so the
            # answer is the same however the engine delivered the clause.
            self.head_trim_bounded = True
            self.decision = "whole_bounded"
            return self._release_head(0)
        if final:
            # The stream ENDED with no onset in it at all: no speech, so
            # nothing to trim to and the clause goes out whole. This is
            # what keeps a synthetic silent clause byte for byte, and it is
            # reachable only for a clause shorter than the bound -- a
            # longer one is bounded above before it can end.
            self.decision = "whole_no_onset"
            return self._release_head(0)
        return None

    def _level_at(self, index: int, floor_peak: int) -> float | None:
        """Frame `index` of the held head, in dBFS RMS (see `_frame_dbfs`)."""
        start = index * self._frame
        return _frame_dbfs(bytes(self._head_buf[start : start + self._frame]), floor_peak)

    def _bed_level_at(self, index: int) -> float:
        """Frame `index`, clamped at the bed floor so that digital silence
        and dither read as one steady level."""
        level = self._level_at(index, self._bed_peak)
        return self._bed_clamp if level is None else max(self._bed_clamp, level)

    def _measure_bed(self) -> bool:
        """BRIEF 662d: read the bed off the opening. False means DECLINE.

        The bed is the opening's loudest frame; it is steady when that is no
        more than `CLAUSE_TRIM_BED_STEADY_DB` over the opening's median, and
        a bed at all only while under `CLAUSE_TRIM_LEVEL_DBFS`.
        """
        self._bed_done = True
        count = min(self._bed_frames, len(self._head_buf) // self._frame)
        if count <= 0:
            self.decision = "whole_no_onset"
            return False
        opening = sorted(self._bed_level_at(i) for i in range(count))
        bed, median = opening[-1], opening[len(opening) // 2]
        self.bed_db = round(bed, 2)
        if bed > CLAUSE_TRIM_LEVEL_DBFS:
            self.decision = "whole_loud_opening"
            return False
        if bed - median > CLAUSE_TRIM_BED_STEADY_DB:
            self.decision = "whole_unsteady"
            return False
        self._thresh = max(float(CLAUSE_TRIM_RISE_DBFS), bed + CLAUSE_TRIM_BED_RISE_DB)
        self.threshold_db = round(self._thresh, 2)
        return True

    def _walk_back(self, onset: int) -> int:
        """Where the held rise at frame `onset` left the bed, in frames.

        Only when the BED set the threshold: back over the frames louder than
        the opening's loudest, not into the opening. On a floor-level opening
        the threshold is 662c's -70 and its pre-roll already covers the
        sub-floor lead-in, so the rise frame itself is returned.
        """
        if self.bed_db is None or self._thresh <= float(CLAUSE_TRIM_RISE_DBFS):
            return onset
        bed = float(self.bed_db)
        index = onset
        while index - 1 >= self._bed_frames and self._bed_level_at(index - 1) > bed:
            index -= 1
        return index

    def _find_onset_in_held(self, rise: int) -> None:
        """The -50 onset, read off the HELD buffer from the rise frame on.

        Brief 662c moved the cut to the rise; the row's `onset_ms` and
        `onset_level_db` keep meaning the first frame over
        `CLAUSE_TRIM_LEVEL_DBFS`. On the flat held buffer that reading is
        exact, as it was when the two were the same frame. When the held
        bytes end before the onset, nothing is set here and `_sniff_onset`
        finds it in the released pieces, to within one frame (see there).
        """
        start = rise
        end = len(self._head_buf) - self._frame
        while start <= end:
            frame = bytes(self._head_buf[start : start + self._frame])
            level = _frame_dbfs(frame, self._floor_peak)
            if level is not None and level > self._level:
                self._onset = True
                self.onset_level_db = round(level, 2)
                self.onset_ms = round(start / self._bytes_per_ms, 3)
                return
            start += self._frame

    @property
    def head_holding(self) -> bool:
        """BRIEF 694: is the head still held (its onset not yet found)? The
        piece `feed` returns on the call that ends the hold is the head's."""
        return not self._head_done

    @property
    def sent_onset_ms(self) -> float | None:
        """**Where the onset sits in what was SENT**, in ms. Brief 662.

        `onset_ms` counts the dropped bytes; this does not: it is how far into
        the clause's audio, as the Pi received it, the first frame over the
        threshold lies -- on a trimmed clause the pre-roll (40 ms) plus the
        rise from -70 to -50 (brief 662c: 0-120 ms on the stored clips), the whole
        head on an untrimmed one, 0.0 on a clause that opens on its first
        sample. `None` when no onset was found. `first_audible` is
        `first_heard` plus this, for clip 0.
        """
        if self.onset_ms is None:
            return None
        return round(max(0.0, self.onset_ms - self.head_trim_ms), 3)

    def _release_head(self, drop: int) -> list[bytes]:
        """Let the held chunks go, less `drop` bytes off the front.

        The chunks keep their own boundaries: only the first surviving one is
        short, so the trace still records the engine's chunking.

        **The one place `head_trim_ms` is written**, so it says what was
        cut on every path out of the scan -- the onset's, the bound's and
        the no-onset one -- and cannot read 0.0 for a cut that happened.
        """
        self._head_done = True
        self.head_trim_ms = round(drop / self._bytes_per_ms, 3)
        self.head_max_db = self._dropped_max_db(drop)
        # What is still to be sniffed begins AFTER the cut, and `onset_ms`
        # counts the dropped bytes, so the cursor starts at the cut.
        self._sniff_base = drop
        out: list[bytes] = []
        remaining = drop
        for chunk in self._head_chunks:
            if remaining >= len(chunk):
                remaining -= len(chunk)
                continue
            kept = chunk
            if remaining:
                kept = chunk[remaining:]
                remaining = 0
            out.append(kept)
        self._head_chunks = []
        self._head_buf = bytearray()
        return out

    def _dropped_max_db(self, drop: int) -> float | None:
        """The loudest 10 ms frame among the bytes this cut DROPS, in dBFS.

        `None` when nothing was dropped, and when no dropped frame reached
        `CLAUSE_TRIM_MEASURE_DBFS`: a head of true digital silence reads
        `None`, a head with a -55 dBFS phoneme buried in it reads -55, and
        before this field those two clauses wrote identical rows.

        `_head_levels` holds only the frames that SET a running maximum, so
        the last entry lying wholly inside the dropped region is the
        maximum over that region exactly: a frame that set no new maximum
        was at or under one set by an EARLIER frame, and an earlier frame
        is inside the dropped region whenever a later one is. So the
        frames the PRE-ROLL keeps are excluded without keeping a level per
        frame, and a head of constant noise keeps one entry.

        **A COUNT of dropped frames over some reference was considered
        and not carried.** A count would separate a click from a phoneme,
        which the maximum alone cannot; but it needs a second reference
        level, and the only non-arbitrary choice for one is
        `CLAUSE_TRIM_MEASURE_DBFS` -- the floor this maximum is already
        reported against -- so the count would say how many frames were
        over the floor the maximum is over, a weaker reading of the same
        fact and a third number on the row. The click-or-phoneme question
        is answered better, and at no risk to a word, by `onset_ms`
        gathered with the head hold OFF: every onset's position on the
        live engine with nothing cut is a larger and more direct sample
        than a count taken on the few clauses the hold happens to trim.
        """
        best: float | None = None
        for start, level in self._head_levels:
            if start + self._frame <= drop:
                best = level
        self._head_levels = []
        return None if best is None else round(best, 2)

    # -- the tail: measured, never held

    def _pass(self, pieces: list[bytes]) -> list[bytes]:
        """Pieces the head is done with: measured on the way past, and PASSED.

        The two readings taken here cost nothing to the wire. The onset is
        sniffed one frame at a time until it is found, which is the only thing
        the head hold's switch does not change -- with the hold off the onset
        is still MEASURED, so `onset_level_db` and the tail read exactly what
        they would read with it on. And every byte is mirrored, so that the
        trailing run can be measured at the end off bytes the socket already
        has rather than off bytes withheld from it.
        """
        for piece in pieces:
            if not self._onset:
                self._sniff_onset(piece)
                # Absolute, so `onset_ms` is a position in the clause and
                # not in the piece the engine happened to send it in.
                self._sniff_base += len(piece)
            self._mirror_add(piece)
        return pieces

    def _sniff_onset(self, piece: bytes) -> None:
        """Set `_onset` if any whole frame of `piece` crosses the threshold.

        **`onset_ms` is written here too, and that is the half of the
        record which survives the head hold being OFF.** With the hold off
        nothing is held and nothing is cut, and the position the hold
        would have cut to is recorded anyway -- so a live population of
        onsets can be gathered on the deployed path, on the engine the
        robot actually speaks with, at no risk to a word.

        The grid here is the PIECE's and not the clause's: `len(piece) //
        frame` whole frames from the piece's own first byte, so a piece
        that is not a whole number of frames leaves its last partial frame
        unexamined and restarts the grid on the next one. That is this
        method as it has always been, and `onset_level_db`'s whole live
        distribution was measured on it, so task 80 leaves it exactly
        alone. The consequence for the new field is that on THIS path
        `onset_ms` is a reading to within ONE FRAME either way when the
        engine's pieces are ragged -- the live transport splits 30,720 into
        14,474 + 16,246, neither a multiple of 480. Late, when the frame
        that straddles a piece boundary is the one that would have crossed
        and is never examined; EARLY, when a frame on the shifted grid
        straddles the onset and averages enough of the speech to cross.
        Measured on gx10-1 over 7,001-byte pieces: a clause whose onset is
        at 480 ms on the clean grid read 477.562, and one at 1,200 read
        1,196.833. So on the bound path `onset_ms` can come back a few
        milliseconds UNDER `head_trim_ms + CLAUSE_TRIM_PREROLL_MS`; the
        cut's own guarantee is taken on the scan's grid, which is flat, and
        is not weakened by the sniff's reading of the same onset. On the
        head-hold path the field is exact: there the scan runs over one
        flat buffer.
        """
        for index in range(len(piece) // self._frame):
            start = index * self._frame
            level = _frame_dbfs(piece[start : start + self._frame], self._floor_peak)
            if level is not None and level > self._level:
                self._onset = True
                if self.onset_level_db is None:
                    self.onset_level_db = round(level, 2)
                if self.onset_ms is None:
                    self.onset_ms = round(
                        (self._sniff_base + start) / self._bytes_per_ms, 3
                    )
                return

    def _mirror_add(self, piece: bytes) -> None:
        """Keep a copy of the last `_mirror_keep` bytes SENT. Never a hold.

        Trimmed in whole frames only, so the mirror's first byte stays on the
        frame grid this clause's stream started on and `_measure_tail` below
        counts the same frames the head scan did. A frame grid that shifted
        with the mirror would quantise the tail differently on every clause.
        """
        self._mirror += piece
        excess = len(self._mirror) - self._mirror_keep
        if excess >= self._frame:
            del self._mirror[: (excess // self._frame) * self._frame]

    def _measure_tail(self) -> float:
        """The trailing silent run of what was already sent, in ms.

        Forward over the mirror on the stream's own frame grid, remembering
        where the last frame with anything in it ENDED; the run is everything
        after that. Forward rather than backwards from the end (which is what
        the cutting version did) because the grid then belongs to the clause
        instead of to wherever the clause happened to stop: a 165 ms run after
        a body that ends on a frame boundary reads as 165 and not as 160 plus
        a straddling frame's worth of rounding. The last frame may be short --
        it is measured as it is, since a partial frame of silence is silence.

        Bounded at `CLAUSE_TRIM_TAIL_MAX_MS`, which is also the reason the
        mirror is only that long: a run past the bound is reported at the
        bound whether or not the rest of it is still in the window.
        """
        buf = bytes(self._mirror)
        last_loud = 0
        for start in range(0, len(buf), self._frame):
            frame = buf[start : start + self._frame]
            # `array('h')` needs whole samples; an odd-length final piece
            # would otherwise raise on the one frame it lands in.
            usable = len(frame) & ~1
            level = _frame_dbfs(frame[:usable], self._floor_peak) if usable else None
            if level is not None and level > self._level:
                last_loud = start + len(frame)
        run = min(len(buf) - last_loud, self._tail_max)
        return round(run / self._bytes_per_ms, 3)


def safe_release(buffer: str, flush: bool) -> tuple[str, str]:
    """Rules 7's word-boundary hold: (release, hold).

    "never send a clause ending mid-word; hold the trailing partial word until
    whitespace, punctuation, or `flush`" -- "the model voiced the 't' as a
    letter and the word split ('tee, one')".
    """
    if flush or not buffer:
        return buffer, ""
    for i in range(len(buffer) - 1, -1, -1):
        if buffer[i] in _END_OK:
            return buffer[: i + 1], buffer[i + 1 :]
    return "", buffer


class Clause(str):
    """One clause, and the name of the call that emitted it.

    **A `str` subclass on purpose.** `feed()` and `flush()` have returned
    `list[str]` since task 10 and are read by the session, by
    `turn/pacing.py`'s `cut_at_first_clause`, by four scripts under `bench/`
    and by a hundred assertions in the suite; a tuple or a dataclass would
    have rewritten every one of them for a field only the trace reads. This
    way `clause == "Ryan."`, `len(clause)`, `"".join(clauses)` and
    `shape_text(clause)` all mean exactly what they meant before, and the
    reason is one attribute beside them. `str` is variable-length, so no
    `__slots__`: the attribute lives in the instance dict.
    """

    reason: str

    def __new__(cls, text: str, reason: str) -> Clause:
        clause = super().__new__(cls, text)
        clause.reason = reason
        return clause

    def __repr__(self) -> str:
        return f"Clause({str.__repr__(self)}, {self.reason!r})"


def emit_reason_of(clause: str, default: str = EMIT_CLIENT) -> str:
    """The emitter's name, for a clause that may be a plain `str`.

    A plain string did not come out of a `ClauseCutter`, so the default is
    `client`: on the paths that hand the session a bare string -- the `tts`
    frame of contract 4.2 -- the Pi did the cutting.
    """
    return str(getattr(clause, "reason", default))


def open_tag_at(text: str, max_chars: int = OPEN_TAG_MAX_CHARS) -> int | None:
    """Index of the **last unmatched `[`** in `text`, or None. **Task 32.**

    One definition, two users, because they are the same question asked at two
    depths and a second spelling of it is a second answer waiting to drift:

    * `VoiceSession._on_delta` carries the text from here into the next delta
      so that `parse_tags` sees a tag WHOLE -- run `rc6c907da4b13` spoke three
      complete `[EMOTION:...]` tags aloud because the per-delta strip only ever
      saw halves of them;
    * `ClauseCutter.cuttable` holds the same text back from every cut, so no
      cut can land inside a tag -- which is what put the literal text
      `'Ryan. [EMOTION:'` through the TTS on the same run.

    The last `[` is the only one that can be unmatched: if a `]` follows it then
    every earlier `[` has that `]` after it too. So this is one `rfind` and one
    `in`, not a bracket parser.

    `max_chars` bounds how long a `[` stays a candidate tag; past it the text is
    prose and is released. `OPEN_TAG_MAX_CHARS` has the reason -- it is a
    deadlock guard, not part of the rule.
    """
    start = text.rfind("[")
    if start < 0 or "]" in text[start:]:
        return None
    if max_chars >= 0 and len(text) - start > max_chars:
        return None
    return start


def last_word_end(text: str) -> int | None:
    """**The last index a mid-stream clause may end at.** None means "hold".

    Ryan heard a gap inside the word "THAT'S" on 2026-09-11 21:20:14Z, run
    `rd7b7413aa25b`: `'wood, that'` and `"'s the actual answer, and the number
    people like is about 700 pounds..."` were two clauses, so two TTS requests
    with a pause between them, and he heard the seam. Four instances that
    evening, all the same shape and none of them what the standing hypothesis
    said -- the cut lands AFTER a complete word and the apostrophe opens the
    next clause, so `_END_OK` accepting an apostrophe is not the mechanism:

        'wood, that'                 -> "'s the actual answer..."   flush
        'Camera'                     -> "'s been dark thirteen..."  flush
        'they'                       -> "'re coming down, and..."   flush
        '...Give me a moment, I'     -> "'ll go get one fact..."    head_end

    Over all 413 clauses since 19:59:58Z, **38 clause pairs continue the same
    word or phrase**, by the emitter of the clause before the break: flush 24,
    forced 12, head_end 2, `boundary` never. `boundary` never, because it is
    the only cut that already required the mark it lands on to be followed by
    whitespace (`_first_mark`, "1.5" and "e.g."). This function is that same
    requirement, generalised and given to the other three.

    **The rule: a mid-stream cut may land only where the next character is
    whitespace.** That is "at the end of a complete word", stated in the one
    form that needs no dictionary and no list of suffixes: an apostrophe (`'`
    or `\u2019`) with a letter after it is inside a word and so is every other
    intra-word character, a sentence or clause mark followed by a space is a
    legal end, `o'clock` cannot be split anywhere, and a genuine closing quote
    -- `...is what she said."` -- is a legal end because a space follows it.
    It also retires `"at 3:"` + `"30 pm"`, which `_forced`'s mark fallback
    could produce and nobody had noticed.

    Whitespace at the very end of the held text is what makes the last word
    complete: with more text still arriving, a buffer ending in a letter may
    be a word the model is still writing, which is the whole defect.

    **The second legal position is the end of the held text when a sentence or
    clause mark is the last character** -- "the position before a space, *or
    after a sentence/clause mark*". A mark cannot be continued into a word, so
    `"Ryan. Eighteen."` goes out whole rather than being reduced to `"Ryan."`,
    which is the fragment the character floor exists to prevent and would have
    been a worse defect than the one being fixed. The one shape that can be
    continued is a decimal -- `"3."` then `"5"`, `"1"` then `":30"` -- so a
    mark preceded by a digit is not a cut point, which is `_first_mark`'s
    `"1.5"` guard arriving at the other end of the buffer.
    """
    if text and text[-1] in _CUT_END_MARKS and not (len(text) > 1 and text[-2].isdigit()):
        return len(text) - 1
    for i in range(len(text) - 2, -1, -1):
        if text[i + 1].isspace() and not text[i].isspace():
            return i
    return None


class ClauseCutter:
    """Cut a token stream into clauses: the first one short, then sentences.

    `REWRITE-PLAN.md` 6.1: "The reply template opens with a short clause the
    gateway can hand to TTS at once, and the gateway cuts on the first clause
    boundary, not the first sentence." Task 10 Part C.2 adds the floor: the
    first clause mark counts only after `FIRST_CUT_MIN_WORDS` words, and a
    sentence end always counts -- except below `first_min_chars`, task 28's
    character floor, where a sentence end is skipped in favour of a later mark
    because turn 2's "Ryan." cut bought six characters of audio and left the
    speaker dry for 815 ms; `FIRST_CUT_MIN_CHARS` carries that trace. The floor
    changes where the first cut falls, never what is spoken, and it cannot hang
    a stream: the forced cut at `first_max_chars` in `_cut` still fires.

    After the first, the Pi's own policy applies: sentence marks, with a forced
    cut at `LATER_CUT_MAX_CHARS` falling back to a comma and then a word
    boundary.

    **No cut of any kind may land inside a tag that has not finished arriving**
    (task 32, run `rc6c907da4b13`, which spoke `'Ryan. [EMOTION:'` aloud).
    Everything after the last unmatched `[` is held back from every cut, and
    `cuttable` -- not any one cut path -- is where that is done; read it for the
    rule and its two release conditions, and `OPEN_TAG_MAX_CHARS` for the bound
    that keeps a `[` the model never closes from becoming a hang.
    """

    def __init__(
        self,
        *,
        first_max_chars: int = FIRST_CUT_MAX_CHARS,
        later_max_chars: int = LATER_CUT_MAX_CHARS,
        first_min_words: int = FIRST_CUT_MIN_WORDS,
        first_min_chars: int = FIRST_CUT_MIN_CHARS,
        open_tag_max_chars: int = OPEN_TAG_MAX_CHARS,
    ) -> None:
        self.first_max_chars = first_max_chars
        self.later_max_chars = later_max_chars
        self.first_min_words = first_min_words
        self.first_min_chars = first_min_chars
        #: How far past an unmatched `[` `cuttable` keeps waiting for the `]`.
        #: `OPEN_TAG_MAX_CHARS` has the reason; a test sets it to prove the
        #: bound, and nothing in the brain passes it.
        self.open_tag_max_chars = open_tag_max_chars
        self.buffer = ""
        self.cuts = 0

    def feed(self, text: str) -> list[Clause]:
        """Append a delta; return whatever clauses are now complete.

        Every element is a `Clause`, which IS a `str` -- the return type is
        `list[str]` to every caller that does not ask for `.reason`.
        """
        self.buffer += text or ""
        out: list[Clause] = []
        while True:
            clause = self._cut()
            if clause is None:
                return out
            out.append(clause)

    # ---------------------------------------------------------------------
    # the hold-back: no cut may land inside a tag that has not finished
    # arriving (task 32 item 1)
    # ---------------------------------------------------------------------

    @property
    def cuttable(self) -> str:
        """The prefix of the buffer that a cut may land in. **The hold-back.**

        Run `rc6c907da4b13` spoke the literal text `'Ryan. [EMOTION:'` aloud.
        The chain (results 31): `[EMOTION:focused]` arrived split across
        deltas, so `_on_delta`'s per-delta `parse_tags` never saw it whole and
        never stripped it; it sat here as ordinary text; no boundary cleared
        the floor inside `first_max_chars`; `_cut` forced a cut and `_forced`'s
        mark fallback took the last `,;:` in the window -- the colon INSIDE the
        tag. Clauses 6, 9 and 10 of the same run each begin with a literal
        `[EMOTION:...]` for the same reason. Ryan can hear all of it.

        So: everything after the last unmatched `[` is held back from EVERY
        cut, and this property -- not any one cut path -- is what holds it.
        `_cut` (boundary and forced), `flush` (the mid-stream deadlock escape)
        and `head_end` all scan and slice this and never `self.buffer`, so a
        cut path added later gets the hold-back by using the cutter at all, and
        a path that reached around it would have to name `self.buffer`
        explicitly to do so.

        Two things release the held text, and only two:

        * **its `]` arrives** -- the bracket is matched, `parse_tags` will have
          stripped it if it is a tag, and whatever is left is ordinary text;
        * **the stream ends** -- `flush(EMIT_END_OF_STREAM)`, the one caller
          that reads `self.buffer` whole. An unmatched `[` that never became a
          tag is prose ("[" is a character a reply may simply contain), so it
          is spoken as written. A literal `[` must never be swallowed.

        and, as a bound rather than a rule, `open_tag_max_chars`.
        """
        start = open_tag_at(self.buffer, self.open_tag_max_chars)
        return self.buffer if start is None else self.buffer[:start]

    def flush(self, reason: str = EMIT_END_OF_STREAM) -> list[Clause]:
        """Everything left, as one clause, with **no floor and no ceiling**.

        `reason` names the call that asked, because three of them now do and
        they are not the same event: the run's terminal frame
        (`end_of_stream`, the default, and fd29951's rule that a short whole
        reply is never swallowed), the engine's mid-stream deadlock escape
        (`flush`, `VoiceSession._flush_cutter`) and the end of the engine's
        request 1 (`head_end`, through `head_end()` below). This method does
        not decide whether a mid-stream flush is allowed to go below the floor
        -- `may_flush_mid_stream` answers that, and the speaker asks it.

        **`end_of_stream` is the only reason that empties the buffer whole**,
        because "the stream ends" is the hold-back's second release condition
        and this is the call that is it. Every other reason is mid-stream and
        takes `cuttable`, so a flush cannot speak half a tag either.
        """
        if reason == EMIT_END_OF_STREAM:
            rest, self.buffer = self.buffer.strip(), ""
        else:
            # The cut-point rule (`last_word_end`): a mid-stream flush emits up
            # to the last complete word and leaves the rest in the buffer,
            # because more text is coming and the tail may be half a word --
            # which is how `'wood, that'` and `"'s the actual answer"` became
            # two TTS requests with a pause between them.
            text = self.cuttable
            index = self._mid_stream_cut(text)
            if index is None:
                return []
            # The whitespace after the cut is the separator, not the head of
            # the next clause, so it goes with this one -- which is also what
            # taking `cuttable` whole used to do.
            end = index + 1
            while end < len(self.buffer) and self.buffer[end].isspace():
                end += 1
            rest, self.buffer = text[: index + 1].strip(), self.buffer[end:]
        if not rest:
            return []
        self.cuts += 1
        return [Clause(rest, reason)]

    def head_end(self) -> list[Clause]:
        """**The engine's request 1 has ended: speak the head now.** Task 32.

        The speaker-side gate committed in `bf44dda` (`may_flush_mid_stream`)
        holds a mid-stream flush of clause 0 until the floor is met. That is
        right -- run `rc6c907da4b13`'s opening was short because it was cut
        early, and mid-stream there is more text coming -- but it bought a new
        way for first audio to be slow: under `first_clause_hold` the text the
        session is holding is ALL the text there is until the hold releases, so
        a held clause 0 waits out `hold_max_s`, 4 s. **A 4 s first audio is not
        an acceptable price for the floor.**

        The way out is not to weaken the floor but to notice that it is already
        satisfied. When the turn engine's request 1 completes, the head is done
        and, by the ENGINE's own count (`cut_at_first_clause` at
        `PacingConfig.first_clause_min_chars`, the same floor resolved through
        the same property), that head is at or above the floor. The session's
        cutter is holding a prefix of it. So there is nothing left to wait for:
        emit what is held, name the emitter `head_end`, and let the hold
        release on the audio it was always waiting for.

        `[]` once clause 0 has gone out by any other route -- a boundary at or
        above the floor, the ceiling, a flush. This method only ever rescues
        the opening; the later clauses have no floor and are never held.
        """
        if self.cuts > 0:
            return []
        return self.flush(EMIT_HEAD_END)

    def may_flush_mid_stream(self) -> bool:
        """May the deadlock flush emit what is held **right now**? (Task 31.)

        The flush exists to break `bench/10/runs/d-paced/BLOCK.md` and it goes
        around the floor by construction -- `flush()` emits the buffer whole.
        That is right at the end of a stream and wrong in the middle of one:
        an opening below the floor is exactly the starve task 28 measured, and
        mid-stream there is more text coming that would have carried the clause
        over the floor.

        So a mid-stream flush of **clause 0** is allowed only when:

        * there is no floor (`first_min_chars <= 0`) -- today's behaviour,
          byte for byte, which is every deployment that has not set a knob; or
        * the floor is already met by what is held, counted the way
          `_first_boundary` counts it (`spoken_len`, results 29); or
        * the **ceiling has arrived** (`first_max_chars`), which is the same
          escape `_cut` has: at the ceiling the cutter is out of patience and
          the flush may not be more patient than the cutter.

        Later clauses have no floor and are never held. Nothing can hang on
        this: text that keeps arriving reaches the ceiling, and the caller's
        own end of stream (`_on_terminal`) flushes unconditionally.
        """
        if self.cuts > 0 or self.first_min_chars <= 0:
            return True
        # Task 32: what a flush would emit is `cuttable`, not the whole buffer,
        # so that is what is weighed against the floor and against the ceiling.
        # Held-back tag text is not audio and is not a reason to release.
        text = self.cuttable
        held = text.strip()
        if not held:
            return True  # nothing is being withheld; `flush()` emits nothing
        if len(text) >= self.first_max_chars:
            return True
        return spoken_len(held, head=True) >= self.first_min_chars

    def _mid_stream_cut(self, text: str) -> int | None:
        """Where a mid-stream `flush` or `head_end` may cut. None means hold.

        `last_word_end` has the rule and the evidence. The second line is the
        **deadlock guarantee**, and it is why this is a method and not just a
        call to that function: `bench/10/runs/d-paced/BLOCK.md` is a real hang
        -- text inside the cutter counts as *emitted* and never *spoken*, so
        the engine waited for the cutter and the cutter waited for the engine
        -- and the flush is what breaks it. A rule that could refuse forever
        would put the hang back.

        It cannot. Held text with any whitespace in it has a cut point, so the
        only text this refuses is a single unbroken token; and when even that
        reaches the ceiling the cutter is out of patience with (`_cut`'s own
        escape, `first_max_chars` / `later_max_chars`), it goes out whole. So
        the flush still always releases before the buffer can grow past the
        ceiling, which is the property the deadlock escape needs.
        """
        if not text.strip():
            return None
        index = last_word_end(text)
        if index is not None:
            return index
        limit = self.first_max_chars if self.cuts == 0 else self.later_max_chars
        return len(text) - 1 if len(text) >= limit else None

    def has_flush_point(self) -> bool:
        """Would a mid-stream flush emit anything **right now**?

        `VoiceSession._flush_cutter` and `._head_end` ask before they spawn,
        because both report back to the run engine's wait and `False` there
        means "there was nothing to release; waiting longer is all you can do".
        Answering `True` and then emitting nothing is what would turn the
        cut-point rule into a stall, so the two answers are taken from one
        computation.
        """
        return self._mid_stream_cut(self.cuttable) is not None

    def _cut(self) -> Clause | None:
        """One clause, or None. **Both of its exits scan `cuttable`.**

        Task 32: the boundary scan, the ceiling test and the forced fallback
        all look at the part of the buffer a cut may land in, so neither exit
        can put a cut inside a tag that has not finished arriving. The ceiling
        is tested on the same text for the same reason -- held-back characters
        are not characters the cutter is out of patience with.
        """
        text = self.cuttable
        first = self.cuts == 0
        limit = self.first_max_chars if first else self.later_max_chars
        reason = EMIT_BOUNDARY
        index = (
            self._first_boundary(text)
            if first
            else self._first_mark(text, SENTENCE_MARKS)
        )
        if index is None and len(text) >= limit:
            index = self._forced(text, limit)
            reason = EMIT_FORCED
        if index is None:
            return None
        clause, self.buffer = text[: index + 1].strip(), self.buffer[index + 1 :]
        if not clause:
            return None
        self.cuts += 1
        return Clause(clause, reason)

    def _spoken_head_len(self, text: str, index: int) -> int:
        """How many characters of the candidate head `text[: index + 1]` the
        speaker will actually say -- results 29, and the quantity the character
        floor is compared against.

        With no floor set (`first_min_chars <= 0`) the comparison is `>= 0` and
        cannot fail, so the raw length is returned and `spoken_len` is never
        called: the default path does not even do the work, which is half of
        why it is byte-identical.
        """
        if self.first_min_chars <= 0:
            return index + 1
        return spoken_len(text[: index + 1], head=True)

    def _first_boundary(self, text: str) -> int | None:
        """The first cut: a sentence end after `first_min_chars` SPOKEN
        characters, a clause mark after eight words. `FIRST_CUT_MIN_WORDS` has
        the reason for the word floor; `FIRST_CUT_MIN_CHARS` has turn 2's trace
        for the character floor and results 29's for why it counts what the
        speaker gets rather than what the model wrote -- below the floor the
        mark is skipped and the scan takes a later one. Nothing can hang on
        that: when no boundary is found at all, `_cut` forces a cut at
        `first_max_chars` exactly as before."""
        for i, ch in enumerate(text):
            if ch not in SENTENCE_MARKS and ch not in FIRST_CLAUSE_MARKS:
                continue
            if i + 1 < len(text) and not text[i + 1].isspace():
                continue  # "1.5", "e.g." -- the same guard as `_first_mark`
            if ch in SENTENCE_MARKS:
                if self._spoken_head_len(text, i) >= self.first_min_chars:
                    return i
                continue  # too little audio to cover the next decode; keep scanning
            if len(text[:i].split()) >= self.first_min_words:
                return i
        return None

    @staticmethod
    def _first_mark(text: str, marks: str) -> int | None:
        for i, ch in enumerate(text):
            if ch in marks:
                # "1.5" and "e.g." would cut mid-number/abbreviation; require
                # the mark to be followed by space or end, as the Pi's own
                # sentence step does (`tts_instructions.py:62-87`).
                if i + 1 >= len(text) or text[i + 1].isspace():
                    return i
        return None

    @staticmethod
    def _bracketed(text: str) -> list[bool]:
        """Per character: is it inside a `[...]`? An unmatched `[` runs to the
        end of `text`, which is the case that matters -- a tag whose `]` has
        not arrived yet.
        """
        mask = [False] * len(text)
        depth = 0
        for i, ch in enumerate(text):
            if ch == "[":
                depth += 1
            if depth:
                mask[i] = True
            if ch == "]" and depth:
                depth -= 1
        return mask

    @classmethod
    def _forced(cls, text: str, limit: int) -> int | None:
        """The ceiling's fallback: the last `,;:` in the window, else the last
        space. **Neither may be inside brackets** (task 32 item 2).

        This is the second, independent guard on run `rc6c907da4b13`'s defect,
        and it is deliberately redundant with `cuttable`: that hold-back should
        already mean an unfinished tag is not in this window at all, and this
        has to hold even if it does not. It is what actually took the colon in
        `[EMOTION:focused]` and handed `'Ryan. [EMOTION:'` to the TTS, so it is
        where the belt goes next to the braces.

        It covers the closed brackets too, which the hold-back by definition
        does not: a closed bracket the strip does not take (one opening on a
        digit, or past `UNKNOWN_BRACKET_MAX_CHARS`; brief 400 strips the rest)
        reaches the cutter whole, and a forced cut inside one splits it.

        **And the mark must be followed by whitespace** (`last_word_end`'s
        rule, 2026-09-11). The space fallback already ends at a complete word
        by construction -- that is what a space is -- but the mark fallback did
        not check, so `"at 3:"` + `"30 pm"` was available to it. `_first_mark`
        has required this since the beginning, for `"1.5"` and `"e.g."`; this
        is the same requirement, in the other exit.
        """
        window = text[:limit]
        inside = cls._bracketed(window)
        comma = max(
            (
                i
                for i, ch in enumerate(window)
                if ch in CLAUSE_MARKS
                and not inside[i]
                and i + 1 < len(text)
                and text[i + 1].isspace()
            ),
            default=-1,
        )
        if comma > 0:
            return comma
        space = max(
            (i for i, ch in enumerate(window) if ch == " " and not inside[i]),
            default=-1,
        )
        return space if space > 0 else None


# --------------------------------------------------------------------------
# the engine
# --------------------------------------------------------------------------


@dataclasses.dataclass
class _Attempt:
    """BRIEF 834: whether one request got as far as a response (a status
    line). Until it does, a transport failure lost nothing and may be retried."""

    responded: bool = False


class Qwen3TtsEngine:
    """`POST /v1/audio/speech` with `response_format: "pcm"`, streamed.

    One `httpx.AsyncClient` for the process. `stream()` yields PCM bytes and
    is cancellable: cancelling the iterator closes the HTTP response, which
    is what `tts_cancel` needs (contract 4.3, "cancel the clause being
    synthesised").
    """

    def __init__(
        self,
        *,
        url: str = "http://127.0.0.1:8013",
        voice: str = "ref_voice",
        model: str = "tts-1",
        sample_rate: int = TTS_SAMPLE_RATE,
        timeout: float = 300.0,
        connect_timeout: float = 5.0,
        api_key: str = "",
    ) -> None:
        self.url = url.rstrip("/")
        #: Task 22. Empty means send no header at all, so a keyless engine --
        #: the local arm, and this box until Part D's cutover -- is unchanged.
        self.api_key = str(api_key or "")
        self.voice = voice
        self.model = model
        self._sample_rate = sample_rate
        self.timeout = timeout
        self.connect_timeout = connect_timeout
        self._client: Any = None

    @property
    def sample_rate(self) -> int:
        return self._sample_rate

    def _http(self):
        if self._client is None:
            self._client = self._new_client(pooled=True)
        return self._client

    def _new_client(self, *, pooled: bool):
        """The one constructor for this engine's HTTP clients.

        Task 22: the key rides on the client, so every route this engine calls
        carries it -- including `/health`, which the wrapper leaves open anyway.

        BRIEF 834: the pooled client expires an idle connection at
        `TTS_CLIENT_KEEPALIVE_EXPIRY_S`, below the server's own keep-alive, so
        a connection the server is about to close is not reused. The unpooled
        client (`pooled=False`) is the retry's: it keeps nothing alive, so the
        connection it opens is necessarily a fresh one and is closed after.
        """
        import httpx

        limits = (
            httpx.Limits(keepalive_expiry=TTS_CLIENT_KEEPALIVE_EXPIRY_S)
            if pooled
            else httpx.Limits(max_keepalive_connections=0, keepalive_expiry=0.0)
        )
        return httpx.AsyncClient(
            timeout=httpx.Timeout(self.timeout, connect=self.connect_timeout),
            headers=self.auth_headers(),
            limits=limits,
        )

    def auth_headers(self) -> dict[str, str]:
        """`Authorization: Bearer <key>`, or nothing when there is no key.

        The form task 22 Part A found in the TTS wrapper's own `_require_bearer`
        and in vLLM's `AuthenticationMiddleware` -- all three engines refuse
        alike, so one shape serves all of them.
        """
        return {"Authorization": f"Bearer {self.api_key}"} if self.api_key else {}

    def body(self, text: str, instruct: str | None) -> dict[str, Any]:
        body: dict[str, Any] = {
            "model": self.model,
            "input": text,
            "voice": self.voice,
            "response_format": "pcm",
        }
        if instruct:
            body["instruct"] = instruct
        return body

    async def health(self) -> dict[str, Any]:
        """`GET /health`. Raises on anything but a 200, which is what makes
        the lazy open fail loudly enough to become `tts_unavailable`.

        BRIEF 834: this is the request that lost turn 53350. It gates every
        reply (`VoiceSession._open_tts`), so a pooled connection the server had
        just closed made the whole reply unspoken. A GET dropped before any
        response byte is sent again once, at once, on a fresh connection; only
        that second failure raises, as a `TtsError` with `retried=True` whose
        text is the second failure's own (so the log line still names it).
        """
        import httpx

        try:
            response = await self._http().get(f"{self.url}/health")
        except httpx.HTTPError as exc:
            if not _dropped_before_response(exc):
                raise
            first: BaseException = exc
        else:
            response.raise_for_status()
            return response.json()
        log.info(
            "voice: TTS /health dropped before any response byte (%s); "
            "retrying once on a fresh connection", first)
        try:
            async with self._new_client(pooled=False) as client:
                response = await client.get(f"{self.url}/health")
        except httpx.HTTPError as exc:
            # The second failure's own text, bare: `_open_tts` adds that it
            # was retried, and the first attempt is the INFO line above.
            raise TtsError(str(exc), retried=True) from exc
        response.raise_for_status()
        return response.json()

    async def stream(self, text: str, instruct: str | None = None):
        """Yield PCM16LE bytes. Raises `TtsError` on a backend failure.

        BRIEF 834: a request dropped before any response byte -- the server
        closed, reset or refused the connection before a status line -- is
        sent again once, at once, on a fresh connection. Nothing has reached
        the speaker, so nothing can double. A failure after the response began
        (headers or any audio byte) is never retried: those bytes may already
        be on their way to the speaker.
        """
        import httpx

        # Task 19 Part B: the two points of the trace that only the adapter can
        # see. Both are no-ops with `BRAIN_TTS_TRACE` off (one ContextVar read).
        note_engine_request()
        # TASK 307: the connect/send/response-headers split, and ONLY while a
        # trace is open. With `BRAIN_TTS_TRACE` off `extensions` stays `None`
        # and this call is byte for byte the call it was before, which is what
        # keeps the instrument off the deployed hot path when it is not wanted.
        extensions = None if current_trace.get() is None else {"trace": note_engine_trace}
        state = _Attempt()
        try:
            async for pcm in self._stream_once(self._http(), text, instruct, extensions, state):
                yield pcm
            return
        except httpx.HTTPError as exc:
            if state.responded or not _dropped_before_response(exc):
                raise TtsError(f"TTS backend unreachable: {exc}") from exc
            first: BaseException = exc
        log.info(
            "voice: TTS request dropped before any response byte (%s); "
            "retrying once on a fresh connection", first)
        try:
            async with self._new_client(pooled=False) as client:
                async for pcm in self._stream_once(
                        client, text, instruct, extensions, _Attempt()):
                    yield pcm
        except httpx.HTTPError as exc:
            raise TtsError(
                f"TTS backend unreachable after one retry on a fresh connection: "
                f"{exc} (first attempt: {first})",
                retried=True,
            ) from exc

    async def _stream_once(
        self, client: Any, text: str, instruct: str | None,
        extensions: dict[str, Any] | None, state: _Attempt,
    ):
        """One `POST /v1/audio/speech` on `client`, yielding PCM16LE bytes.

        Raises the transport's own `httpx.HTTPError`; `stream()` decides from
        `state.responded` whether it may be retried.
        """
        carry = b""
        seen_first_byte = False
        async with client.stream(
            "POST",
            f"{self.url}/v1/audio/speech",
            json=self.body(text, instruct),
            extensions=extensions,
        ) as response:
            state.responded = True
            if response.status_code != 200:
                detail = (await response.aread())[:2000].decode("utf-8", "replace")
                raise TtsError(
                    f"TTS backend returned {response.status_code}: {detail}",
                    status=response.status_code,
                )
            async for chunk in response.aiter_bytes():
                if not chunk:
                    continue
                if not seen_first_byte:
                    # The engine's FIRST BYTE, before the odd-byte carry
                    # holds anything back: this is the instant the box on
                    # the other end started answering, which is what
                    # `gx10-2`'s standalone 556 ms (task 17 C.2) is
                    # comparable to.
                    seen_first_byte = True
                    note_engine_first_byte(len(chunk))
                pcm = chunk
                if carry:
                    pcm, carry = carry + pcm, b""
                if len(pcm) % 2:
                    pcm, carry = pcm[:-1], pcm[-1:]
                if pcm:
                    yield pcm

    async def aclose(self) -> None:
        if self._client is not None:
            await self._client.aclose()
            self._client = None


class StubTtsEngine:
    """A `TtsEngine` that synthesises silence, for the contract tests."""

    def __init__(
        self,
        *,
        sample_rate: int = TTS_SAMPLE_RATE,
        ms_per_char: float = 60.0,
        fail: TtsError | None = None,
        fail_after_first: TtsError | None = None,
        open_fail: Exception | None = None,
        delay_s: float = 0.0,
    ) -> None:
        self._sample_rate = sample_rate
        self.ms_per_char = ms_per_char
        self.fail = fail
        self.fail_after_first = fail_after_first
        self.open_fail = open_fail
        self.delay_s = delay_s
        self.requests: list[tuple[str, str | None]] = []
        self.closed = False

    @property
    def sample_rate(self) -> int:
        return self._sample_rate

    async def health(self) -> dict[str, Any]:
        if self.open_fail is not None:
            raise self.open_fail
        return {"status": "ok"}

    async def stream(self, text: str, instruct: str | None = None):
        self.requests.append((text, instruct))
        note_engine_request()
        if self.fail is not None:
            raise self.fail
        total = int(self._sample_rate * len(text) * self.ms_per_char / 1000.0)
        frame = max(1, self._sample_rate * TTS_FRAME_MS // 1000)
        sent = 0
        first = True
        while sent < total:
            n = min(frame, total - sent)
            if self.delay_s:
                await asyncio.sleep(self.delay_s)
            if first:
                # The real engine reports its first byte from inside the HTTP
                # read; the stub reports it here so the trace's wiring is
                # exercised by the offline tests (task 19 Part B).
                note_engine_first_byte(2 * n)
            yield b"\x00\x00" * n
            sent += n
            if first and self.fail_after_first is not None:
                raise self.fail_after_first
            first = False

    async def aclose(self) -> None:
        self.closed = True
