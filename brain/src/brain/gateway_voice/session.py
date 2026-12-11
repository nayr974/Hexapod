"""One `/v1/realtime` socket: the whole protocol, on one object.

`docs/contracts/voice-protocol-v1.md` sections 2 to 7, plus the v1.1 addition
task 10 Part C.2 makes. The session holds one STT stream, one lazily opened
TTS path, the endpointer, and -- when it is driving turns -- one hub
subscription for the run engine's deltas.

**`drive` and `driven`, one letter apart and not the same thing.**
`drive` (contract 4.2's `?drive=1`) means *the gateway submits the turn*: this
socket's `final` becomes a `chat.send` and this socket speaks the reply.
`driven` (contract v1.1, a `tts` request with `driven: true` and no text)
means *the gateway speaks a run somebody else submitted*: the Pi submitted it
over `/robot`, and this socket is the reply's speech output. A driven socket
carries no microphone, sends no `final`, and never submits anything.
`driven.py` has the attachment; the rest of the difference is here, and it is
one rule: **a driven reply is one utterance on the wire.** Task 39 Part F.1
adds the second half of that rule: a driven SOCKET is a sequence of those
utterances, one per `tts` request, because body protocol v2's app keeps one
socket for its whole lifetime. `DRIVEN_REPLY_STATE` is what a socket forgets
between two of them.

**`?speak=0` splits the two halves of `drive`.** Submitting the turn and
speaking the reply arrived as one flag, and with the Pi attached as a driven
speaker that means the reply is synthesised twice on the same engine -- once
down the driving socket and once down the Pi's. `speak=0` (default `1`, so
nothing changes unless it is asked for) keeps the submit and drops the
speech: the socket still forwards `partial`, `final` and `error`, its
`turn_marks` row still carries end of speech, `final`, `submit` and
`first_delta`, and it sends no `audio.*` frame and no PCM at all. It is what
`bench/10/mic_feed.py --drive-speak 0` measures the deployed single-speaker
path with.

**The two sockets.** Contract 2.3: the server treats one WebSocket as one
session, and the Pi does not use it that way -- "it opens one long-lived
socket for STT and a separate socket for each TTS run, so each TTS socket is
its own server session". Nothing here needs to know which role a socket is
playing: a session that receives binary audio behaves as the STT socket, a
session that receives `tts` frames behaves as a TTS socket, and a session that
does both (the Part C smoke, and body protocol v2 later) works because the
roles do not overlap. That is exactly what the deployed relay did -- and the
shell is the case that does both on one socket, which is what made "one driven
reply per socket" a fault rather than a description (Part F.1).

**Where the turn goes.** Task 09 Part C.5: a `final` becomes a `chat.send`
into the run engine. The engine already takes a turn from a non-WebSocket
source -- `await engine.submit(Turn(...))` is what `body/server.py`'s
dispatcher calls -- so no new entry point was added; this module calls the
same method with `trigger="voice"`, `via="voice"` and `speaker` /
`speaker_epoch` null (no diarizer). Deltas come back through the hub as a
client of kind `"voice"`, which `Hub.broadcast` serves like any other and
`broadcast_web` skips, and whose overflow is drop-and-count rather than an
abort, because only a `"robot"` client may end a run that way
(`body/hub.py:137-143`).
"""

from __future__ import annotations

import asyncio
import concurrent.futures
import contextlib
import dataclasses
import logging
import secrets
import time
from collections.abc import Awaitable, Callable
from typing import Any

from mind.words import at_line_start_after, open_say_at, still_reply_head

from .. import speaking_state, speech_onset
from ..context import felt_mood
from ..context.emotion_tags import BRACKET_COUNTS, parse_delta
from ..context.history import head_labels
from ..mind_loop.speech_outcome import RECORDER
from ..row_keys import (
    BECAME_EMPTY,
    BECAME_WHY_NO_WORDS,
    MARKS_CLIP_PATH,
    MARKS_FIRST_PASS_LOST,
    MARKS_FIRST_TEXT,
    MARKS_SECOND_PASS_BOUND,
    MARKS_SECOND_PASS_CHARS,
    MARKS_SECOND_PASS_CLIP_S,
    MARKS_SECOND_PASS_FIRST_PARTIAL_S,
    MARKS_SECOND_PASS_LEAD_S,
    MARKS_SECOND_PASS_MODEL,
    MARKS_SECOND_PASS_MS,
    MARKS_SECOND_PASS_PRE_ROLL_S,
    MARKS_SECOND_PASS_REASON,
    MARKS_SECOND_PASS_RULE,
    MARKS_SECOND_PASS_STATUS,
    MARKS_SECOND_PASS_TRUNCATED,
    MARKS_SECOND_PASS_VAD_PEAK,
    MARKS_SECOND_TEXT,
    MARKS_STREAMING_CHARS,
    MARKS_STT_SOURCE,
    MARKS_TEXTS_DIFFER,
    MARKS_TURN_STARTED_UTC,
    SPEAKING_REASON_CANCELLED,
    SPEAKING_REASON_CLOSED,
    SPEAKING_REASON_DRAINED,
    SPEAKING_REASON_ENQUEUE,
)
from ..store.read_ahead import write_off_the_loop
from ..store.store import utcnow
from ..turn import rows as turn_rows
from ..turn import speculation as spec_causes
from ..turn import why  # noqa: F401
from ..turn.capture_fate import CAPTURES
from ..turn.clock import Clock
from ..turn.committed import COMMITS
from ..turn.heard import HEARD, Speaking
from ..turn.readings import READINGS
from . import clip_ring, head_ring, protocol, second_pass
from . import speculate as speculate_mod
from .anchors import ANCHORS
from .config import VoiceConfig
from .cushion import DryCushion, dry_cushion_enabled, first_chunk_enabled, trim_waits_enabled
from .cut import CUT_POLL_S, CUT_WAIT_S, CutTap, build_turn_cut_row
from .diarization import SpeakerWord, TurnSpeaker, frame_fields, reduce_words
from .driven import RunObserver
from .floor import FLOOR, ROLE_QUEUED, ROLE_SPEAKING, SPEECH_COUNTS
from .gates import (
    REASON_ECHO_SHORT,
    REASON_NOT_AUDIBLE,
    SHORT_ECHO_EVENT,
    SHORT_ECHO_WINDOW_S,
    TRIGGER_COMMIT,
    TRIGGER_ONSET,
    TRIGGER_PARTIAL,
    BargeInput,
    decide_barge,
)
from .handover import HandOver
from .head_ring import HEAD_RING_CLIP_MS
from .ingest import INGEST, build_mic_ingest_row
from .marks import (
    FIRST_AUDIBLE,
    FIRST_HEARD,
    FIRST_IN_ROOM,
    build_diarization_row,
    build_turn_marks_row,
)
from .marks import _iso as marks_iso
from .playback import PLAYBACK
from .speech_end_registry import SPEECH_ENDS
from .stt import (
    DIAR_ACCEPTED,
    DIAR_ASKED,
    DIAR_EMPTY,
    DIAR_REFUSED,
    STT_UPLOAD_LIMIT_BYTES,
    SttEngine,
    SttEvent,
    SttSessionClock,
    SttStream,
)
from .tier_b_yield import TIER_B_YIELD
from .tts import (
    EMIT_CLIENT,
    EMIT_END_OF_STREAM,
    EMIT_FLUSH,
    HANDOVER_BOUNDARY,
    HANDOVER_DRY,
    HANDOVER_HOLD,
    TTS_SAMPLE_RATE,
    ClauseCutter,
    ClauseSilenceTrim,
    TtsEngine,
    TtsError,
    TtsTrace,
    clause_trim_bed_enabled,
    clause_trim_enabled,
    clause_trim_head_all_enabled,
    clause_trim_head_enabled,
    current_trace,
    emit_reason_of,
    open_tag_at,
    pause_ms_for,
    safe_release,
    shape_text,
    strip_reasoning_tags,
    trace_enabled,
)
from .turn_end import (
    REASON_FIRST_PASS_LOST,
    VAD_THRESHOLD,
    EouVote,
    HallucinationFilter,
    TurnEndpointer,
)
from .vad import VadVote

log = logging.getLogger(__name__)

#: BRIEF 917b: how long a socket's close waits for its own rows on the
#: store's writer (`drain_store_writer_now`'s bound). A safety bound against
#: a wedged writer, not an ordering: the close awaits the rows' futures.
_CLOSE_WRITES_BOUND_S = 10.0

#: BRIEF 388: the marks a turn of HIS writes before its final -- the VAD's end
#: of speech, his first partial, the commit, the engine's final and the
#: endpointer's. `_finish_turn` leaves these for his own row when a barge from
#: his words ends a reply on this socket (`VoiceSession._keeping_his_turn`).
_HIS_TURN_MARKS = frozenset(("speech_end", "first_partial", "commit",
                             "stt_final", "final"))

__all__ = ["VoiceSession", "has_speech"]

SendJson = Callable[[dict[str, Any]], Awaitable[None]]
SendBytes = Callable[[bytes], Awaitable[None]]

#: **The per-reply state of a driven socket, and the whole of it.**
#:
#: TASK 39 PART F.1. A driven socket used to speak exactly one reply and then
#: ignore every later run, because the Pi opened a fresh socket per reply
#: (contract 2.3). Body protocol v2's shell opens ONE duplex socket for its
#: whole lifetime and sends one `{"type":"tts","driven":true}` per reply on it
#: (`body/src/body/shell/audio.py:2294`, `begin_speech`), so on 2026-09-15 four
#: replies landed as assistant turns and exactly one of them was spoken: the
#: rest were dropped at `on_run_text`'s first line, silently -- no TTS request,
#: no `error`, no row. **So the contract changed, not the shell** (voice
#: protocol v1.1 section 10.1): a driven socket speaks replies in sequence, and
#: what used to be the socket's terminal is now one reply's.
#:
#: Which makes every flag below per-REPLY, and this dict the one declaration of
#: that list. `_begin_reply` sets exactly these, by iterating this dict rather
#: than by a run of assignments somebody has to keep in step: **a reset that
#: forgets one flag is this project's recurring fault**, and forgetting one
#: here means the socket carries the last reply's ending into the next one.
#: `tests/rules/test_driven_socket_speaks_again.py` holds the other half of the
#: guarantee -- it diffs the socket's own scalar state at its first attach
#: against its state at a later one, so a per-reply field added later and left
#: out of this dict fails a test rather than shipping.
#:
#: **What is deliberately NOT here**, each for a reason:
#: `_utterance_open` (an open `audio.start` is not a thing an attach may
#: silently forget -- the attach is refused while one is open instead, see
#: `_reply_in_progress`), `_driven_unavailable` (a fact about the BUILD, not
#: about a reply -- see `attach_driven`), `_cancel_epoch` (monotonic by
#: design), `_tts_failures` (the consecutive count, which only means
#: anything across replies), `_sending_stopped_at`
#: and `_last_barge_at` (facts about the SESSION being audible, which outlive a
#: reply on purpose -- `playback.DRAIN_GUARD_S` reads the first), and
#: everything `_finish_turn` already takes with the row (`marks`, `_tts_text`,
#: `_pcm_bytes`, `_clause_index`, `_trace`, the barge arm).
DRIVEN_REPLY_STATE: dict[str, Any] = {
    #: This reply has sent its terminal (`audio.end` or `audio.cancelled`).
    "_driven_done": False,
    #: **This REPLY's synthesis failed**, not this socket's. TASK 39 PART F.2,
    #: contract ambiguity 8 resolved: the flag used to be sticky for the
    #: socket's life, which was harmless while the Pi opened one socket per
    #: reply and mutes the whole session on the shell's one. Planning's rule,
    #: on Ryan's authority: "a reply that failed is one row, not a mute robot".
    #: Set by `_open_tts` when the lazy connect fails; read by `on_tts` and
    #: `_speak_clause` to drop the REST OF THIS REPLY, and by `_speak` to pay
    #: the reply the `audio.end` its one `tts` request bought.
    "_tts_failed": False,
    #: Contract 4.3's in-flight discard, cleared by the next `audio.start`.
    "_drop": False,
    #: The word-boundary hold across `tts` frames (rules 7).
    "_hold": "",
    #: Task 32's split-tag carry.
    "_tag_carry": "",
    #: The `SAY:` prefix is stripped at the head of a reply only.
    "_at_head": True,
    #: BRIEF 792: nothing but blanks, brackets and the history's labels yet.
    "_reply_head": True,
    #: The run's terminal frame has been handled.
    "_run_done": False,
    #: How the LAST reply ended; `_finish_turn` consumes it and it must not
    #: reach the next reply's row.
    "_end_reason": None,
    #: The floor's queue state and the text held while waiting on it.
    "_queued": False,
    "_held_text": "",
    "_held_terminal": None,
    #: Ruling 1's two run bindings. `_finish_turn` keeps `_audio_run_id` past
    #: the row so a late cancel still names the reply that just ended; the next
    #: reply must not inherit it, or `_speech_run_id` answers with the previous
    #: run until the first delta arrives.
    "_turn_run_id": None,
    "_audio_run_id": None,
    #: Whether the "text arrived after this reply's terminal" line has been
    #: logged for this reply. One line per reply, not one per delta.
    "_late_text_logged": False,
    #: TASK 44. The reply's spoken text as the cutter was fed it, and how far
    #: into it the clauses already cut reach. Both are an AXIS, so both reset
    #: together or an offset from the next reply would be read against this
    #: one's clauses. `_pending_anchors` is emptied rather than replaced --
    #: see `_begin_reply`, which assigns these values.
    "_anchor_text": "",
    "_anchor_cursor": 0,
    #: BRIEF 662b: the last sample SENT of the last clause that made a sound,
    #: before its trailing pause. Where a tag standing after that clause's
    #: last spoken character is dated. `None` until a clause has spoken.
    "_clause_end_samples": None,
}


def has_speech(text: str) -> bool:
    """`audio_subprocess.py:3643-3655`, carried as the pre-gate.

    "a '...' final after a Scribe reconnect was sent to the brain and clobbered
    a turn" -- a final with no alphanumeric character is not a turn. The
    `final` frame is still sent, because the contract promises exactly one per
    turn and says it may be empty (5.2, ambiguity 3); only the `chat.send` is
    withheld.
    """
    return any(ch.isalnum() for ch in text or "")


def _speaker_block(speakers: TurnSpeaker | None) -> dict[str, Any] | None:
    """The turn's diarization, as the `turn_marks` row carries it.

    `None` when the turn had no tags, so nothing is added to the row and every
    reader of the 2,327 rows already written sees the shape it has always had.

    **This is where "the split is recorded in both cases" lives.** `speaker`
    says who bound; `split`, `majority`, `majority_fraction`, `words` and
    `talk_s` say what it was bound over -- or refused over. A contested turn
    that binds nobody leaves exactly the same evidence as one that binds, so
    the bars in `diarization` can be argued with from the rows rather than
    from memory.
    """
    if speakers is None or not speakers.tagged:
        return None
    return {
        "speaker": speakers.speaker,
        "split": speakers.split,
        "majority": speakers.majority,
        "majority_fraction": round(speakers.majority_fraction, 3),
        "words": {spk: count for spk, count in speakers.counts},
        "talk_s": {entry["spk"]: entry["talk_s"] for entry in speakers.speakers},
        "turn": list(speakers.turn) if speakers.turn else None,
    }


def _dropped(outcome: Any) -> bool:
    """Did `RunEngine.submit` drop this turn at the gate?

    `submit` returns `(run_id, Admission)`. The run id is None for both
    `DROPPED` and `COALESCED` (`brain/turn/states.py`), so the admission is
    read by NAME and never by "no run id": a coalesced turn is very much going
    to run, as part of the one it merged into. Anything that is not a
    recognisable `(run_id, admission)` pair -- a stub engine in a test whose
    `submit` returns None -- is not a drop.
    """
    if not isinstance(outcome, tuple) or len(outcome) != 2:
        return False
    return getattr(outcome[1], "name", None) == "DROPPED"


class _TtsItem:
    """One accepted `tts` clause on its way through the sequential queue."""

    __slots__ = ("text", "instruct", "pause_ms", "pause_applied_ms", "emit_reason",
                 "span_start", "span_end")

    def __init__(
        self,
        text: str,
        instruct: str | None,
        pause_ms: int,
        emit_reason: str = EMIT_CLIENT,
        span: tuple[int, int] = (0, 0),
    ) -> None:
        self.text = text
        self.instruct = instruct
        self.pause_ms = pause_ms
        #: TASK 74b. **What is actually appended after this clause**, once the
        #: trim has measured the silence the clause already ended in
        #: (`ClauseSilenceTrim.pause_after`). It rides the item because the
        #: measurement is taken where the trim is flushed and the zeros are
        #: appended several lines later, and the row reads it later again
        #: through `clause_end(trim=...)` -- one number, three readers, so it
        #: is written down once rather than recomputed. `None` means no pause
        #: was ever decided (nothing produced, or the backend failed), and the
        #: contract's `pause_ms` stands.
        self.pause_applied_ms: int | None = None
        #: TASK 44: where this clause sits on the reply's SPOKEN character
        #: axis -- the axis `body/emotion.py` reports a tag's offset on. It
        #: rides the queue for `emit_reason`'s reason and one of its own: the
        #: span is known where the clause is cut, and the sample counter that
        #: dates it is only correct where the clause is SPOKEN, which is
        #: several awaits and, under the floor, seconds later.
        self.span_start, self.span_end = span
        #: Task 31: which call of the cutter emitted this clause. It rides the
        #: queue because the queue is where the emit decision and the trace
        #: row are furthest apart: `_speak` opens the clause's trace entry,
        #: and by then the cut is several `await`s in the past.
        self.emit_reason = emit_reason


class _Anchor:
    """One `[EMOTION:x]` the tap handed over, waiting for its clause.

    `offset` is the character of the reply's SPOKEN text the tag stood before
    (`context/emotion_tags.parse_marks`); `emit` is the tap's own builder, so
    the socket decides only WHEN the frame goes out and never WHAT is in it.
    """

    __slots__ = ("run_id", "tag", "offset", "emit")

    def __init__(
        self, run_id: str, tag: str, offset: int, emit: Callable[[int | None], None]
    ) -> None:
        self.run_id = run_id
        self.tag = tag
        self.offset = offset
        self.emit = emit


#: TASK 44. How far past a clause's first spoken character a tag may sit and
#: still be called EXACTLY that clause's start.
#:
#: Two axes meet here and they are counted at different moments. The tap counts
#: the tag's offset over the whole accumulated reply, in one parse; this socket
#: counts the same axis one delta at a time. `parse_reply` collapses a run of
#: blanks left by a removed tag, and a run that straddles a delta boundary is
#: collapsed by one of those two readings and not the other -- so the two can
#: differ, by a character or two, and only around whitespace.
#:
#: Whitespace is also exactly where a clause boundary falls, and the cutter
#: STRIPS it (`ClauseCutter._cut`: `self.buffer[: index + 1].strip()`), so a
#: tag written between two clauses lands in the gap rather than at the second
#: clause's first character. Both cases want the same answer -- this tag
#: belongs to the clause that is about to be spoken, at its exact start -- so
#: they get one rule instead of two.
#:
#: Two characters is well under a word. A tag further into a clause than this
#: is genuinely mid-clause and is interpolated, which is the approximation this
#: work names.
ANCHOR_START_SLACK = 2

#: How many tags this socket will hold undated at once. Twice the tap's own
#: `MAX_FRAMES_PER_RUN` (16), so reaching it means something other than a
#: normal reply is happening; the offer is then declined and the tap emits at
#: once, which is a held list that cannot grow rather than a list that can.
MAX_PENDING_ANCHORS = 32

#: BRIEF 437: the longest a final that writes its row at once waits for its
#: clip's write. A bound to keep a wedged disk from holding the row, not a
#: latency budget: nothing is submitted from that branch.
CLIP_WRITE_WAIT_S = 2.0


class VoiceSession:
    """Everything one socket owns. One instance per connection."""

    def __init__(
        self,
        *,
        send_json: SendJson,
        send_bytes: SendBytes,
        config: VoiceConfig,
        stt_engine: SttEngine,
        tts_engine: TtsEngine,
        engine: Any = None,
        hub: Any = None,
        ledger: Any = None,
        observers: Any = None,
        session_id: str = "reachy",
        drive: bool | None = None,
        speak: bool | None = None,
        clock: Clock | None = None,
        vad: VadVote | None = None,
        eou: EouVote | None = None,
        hallucination_filter: HallucinationFilter | None = None,
        trace: bool | None = None,
        onset: Any = None,
        speaking: Any = None,
        live_session_id: str | None = None,
    ) -> None:
        self.config = config
        #: BRIEF 428: the session the server names live (`BRAIN_SESSION_ID`).
        #: Only a socket on it keeps clips; `None` (every test double and a
        #: hand-built socket) keeps none, and a bench `?session=` is not it.
        self.live_session_id = live_session_id
        self._send_json = send_json
        self._send_bytes = send_bytes
        self.stt_engine = stt_engine
        self.tts_engine = tts_engine
        self.engine = engine
        self.hub = hub
        #: `driven.RunObservers`, or None when this build cannot speak a run
        #: it did not submit (no hub, or `BRAIN_VOICE_DRIVEN` off).
        self.observers = observers
        #: Part A.2's sink: one callable taking the `turn_marks` row. `None`
        #: keeps the marks in memory and writes nothing, which is what every
        #: unit test that does not care about the record gets.
        self.ledger = ledger
        self.session_id = session_id
        #: This socket, in the record. The Pi opens one socket per TTS reply
        #: (contract 2.3), so the row needs it to tell those apart.
        self.socket_id = secrets.token_hex(4)
        #: TASK 39 PART E: the microphone-ingest counter, ARMED HERE -- when the
        #: socket exists, not at the first byte. A counter that started at the
        #: first frame could not tell "twenty seconds of silence" from "this
        #: socket opened a moment ago", which is the one distinction a mute
        #: test turns on. `ingest.py` has the whole argument.
        self.ingest = INGEST.open(session_id, self.socket_id)
        self.drive = config.drive_turns if drive is None else bool(drive)
        #: `?speak=0` (task 10): submit the turn, but leave the speech to the
        #: driven socket. Default `1`; only a driving socket can turn it off,
        #: because it is the only kind that would have spoken.
        self.speak = True if speak is None else bool(speak)

        self.stt: SttStream | None = None
        #: Task 30 Part A: this socket's STT session, on the clock the STT
        #: service actually caps -- cumulative audio, not turns and not wall
        #: time. `config.stt_max_session_s` 0.0 (the default, and the unset
        #: env) makes it inert: nothing is counted against a threshold,
        #: `due()` is never True, and one STT socket serves the session for
        #: its whole life exactly as it does today. `stt.SttSessionClock` has
        #: the arithmetic and why the reopen is the only reset that works.
        self._stt_clock = SttSessionClock(config.stt_max_session_s)
        self.endpointer = TurnEndpointer(
            send_commit=self._request_commit,
            emit_final=self._on_final,
            clock=clock,
            vad=vad,
            eou=eou,
            hallucination_filter=hallucination_filter,
            min_silence_s=config.min_silence_s,
            min_turn_s=config.min_turn_s,
            max_silence_s=config.max_silence_s,
            max_speech_s=config.max_speech_s,
            partial_stall_s=config.partial_stall_s,
            eou_grace_s=config.eou_grace_s,
            commit_timeout_s=config.commit_timeout_s,
        )
        #: TASK 47's instrument: the 1.0 s-before / 0.5 s-after window around
        #: the commit, per turn. `cut.py`'s header is the whole argument for
        #: why it cannot perturb the path it sits on; the two lines below are
        #: the only wiring it has on this socket, and the third is
        #: `_request_commit`.
        #:
        #: The VAD is the tap's source because the per-frame probability
        #: exists nowhere else and the RMS must be the SAME 512 samples it was
        #: computed from. A build with no VAD (`load_vad` returns None when
        #: the model or onnxruntime is missing) leaves `on_frame` unset, the
        #: series empty, and the row saying `vad: false` -- which is a
        #: measured absence and not an inferred one.
        self.cut = CutTap(threshold=VAD_THRESHOLD)
        if vad is not None and hasattr(vad, "on_frame"):
            #: TASK 303: TWO READERS ON ONE TAP, and the second is the clip's
            #: own speech measure. `on_frame` is a single slot, so the
            #: second-pass buffer's peak is taken by chaining here rather
            #: than by a second tap: the probability exists nowhere else in
            #: the process and must come from the SAME 512 samples the cut
            #: tap sees. The added cost is a counter and a compare
            #: (`UtteranceBuffer.note_vad`), which is the budget `cut.py`'s
            #: header argues for on this line.
            vad.on_frame = self._note_vad_frame
        #: TASK 54 PART B.1: THE SPEECH-ONSET PUBLISHER, wired exactly as the
        #: cut tap above and for the same reason -- the VAD is the only object
        #: that knows the instant, and off this line it is knowable nowhere
        #: else in the process, let alone in another one.
        #:
        #: The writer is the PROCESS's, not the socket's: `speech_onset` is
        #: one state for one brain, set here and cleared by the run engine.
        #: A build with no VAD leaves it unwired and the file simply never
        #: goes busy, which reads as today's behaviour.
        #:
        #: NO SESSION IS EXEMPT, and that is `gist.SpeechProbe`'s own rule
        #: carried over: a bench socket pushing audio sets the state like any
        #: other, and the state says which session it was. Results 33 A.3.6
        #: run 8 is what an exemption cost the last time one was written.
        self._onset = onset if onset is not None else speech_onset.writer()
        #: TASK 75 PART B.2: the other half of the same idea and the same
        #: injection. `speech_onset` says "the PERSON has begun to speak" and
        #: deliberately stops at the run's terminal; this says "the ROBOT still
        #: has audio to make", which is the window that starves the TTS when a
        #: 3.9 s Tier B call lands in it. Process-wide for the reason the onset
        #: writer is: the Pi opens one socket per reply, so a per-socket writer
        #: would race the next reply's rising edge against the last one's fall.
        self._speaking_state = (speaking if speaking is not None
                                else speaking_state.writer())
        if vad is not None and hasattr(vad, "on_onset"):
            vad.on_onset = self._note_onset

        # -- TTS state (contract 4.2, 4.3, 5.4-5.6)
        self._queue: asyncio.Queue[_TtsItem | None] = asyncio.Queue()
        self._worker: asyncio.Task[None] | None = None
        self._hold = ""  #: the word-boundary hold across `tts` frames
        self._speaking = False  #: `audio.start` seen and not yet terminated
        #: TASK 39 PART E. When `_speaking` last went False, on the monotonic
        #: clock. **It is not the end of playback** -- it is the instant the
        #: GATEWAY stopped sending, which task 39 Part D measured at up to 3 s
        #: before the listener stops hearing. It reaches a gate only through
        #: `BargeInput.sending_stopped_s`, where `playback.DRAIN_GUARD_S` holds
        #: the session audible for exactly that gap; no threshold is ever
        #: computed from it. See `playback.py`'s header.
        self._sending_stopped_at: float | None = None
        #: The reply text handed to the TTS engine for the utterance in flight,
        #: and when the last piece of it was handed over. The echo check's
        #: second vote (rules 4: "last TTS text addition is under
        #: `ECHO_FRESHNESS_S` old"). Cleared with the turn.
        self._tts_text = ""
        self._tts_text_at: float | None = None
        #: BRIEF 389: the same text clause by clause, `(monotonic, shaped)`, so
        #: "what the robot spoke in the last few seconds" can be read without a
        #: body position (`gates.SHORT_ECHO_WINDOW_S`). Cleared with the turn.
        self._tts_clauses: list[tuple[float, str]] = []
        #: When THIS SOCKET last barged, for the cooldown gate; None until it
        #: has. On the socket and not the session, which is a real limit and is
        #: written down rather than implied: on the deployed topology the
        #: microphone socket is one long-lived socket and every barge it makes
        #: is on it, so the cooldown holds; a session whose barges came from
        #: two different microphone sockets would not serve one. Nothing on
        #: this box opens two.
        self._last_barge_at: float | None = None
        #: The endpointer's audio clock at the onset that armed a barge, or
        #: None when none is armed. `_arm_barge` has the whole argument for why
        #: an arm exists at all instead of a decision at the onset.
        self._barge_armed_audio_s: float | None = None
        #: The last suppression reason logged for this arm, so a gate that
        #: holds on every 20 ms frame writes one line rather than fifty a
        #: second. Cleared when the arm clears.
        self._barge_logged = ""
        #: BRIEF 388: has a barge -- by onset or by his words -- already fired
        #: for the turn now being heard? One turn, one barge, "whichever is
        #: first". Cleared at that turn's final, so the NEXT turn starts able
        #: to barge even when no onset of its own ever arms (case (c)).
        self._turn_barged = False
        #: BRIEF 388: the word legs' suppression line, logged once per reason
        #: per turn for `_barge_logged`'s reason.
        self._words_logged = ""
        #: BRIEF 388: the commit leg's task, which `_emit_final` waits on
        #: before it writes his turn's own fields (see `_emit_final`).
        self._word_barge_task: asyncio.Task[Any] | None = None
        #: BRIEF 388: True while a barge from his words is ending a reply on
        #: THIS socket. Such a barge lands after his turn's marks exist (his
        #: partial, his commit), and on body protocol v2 this one socket is
        #: his microphone AND the reply's speaker, so the reply's
        #: `_finish_turn` would take his `speech_end`/`commit` marks, his word
        #: tags and his cut row with it -- and his own turn's row, written at
        #: his final, would lose the eos legs invariant 11 reads. While this is
        #: set `_finish_turn` leaves his half where it is (`_HIS_TURN_MARKS`).
        self._keeping_his_turn = False
        #: The last verdict `gates.decide_barge` returned on this socket, for
        #: the gate row and for a test. Public, because that is what it is for.
        self.barge_verdict: Any = None
        #: **TASK 93 PART C: THE BARGE'S TWO MISSING STAMPS.** Task 83 Part A
        #: asked for "the stamps in order, each named by the clock it is on:
        #: ... the brain's barge decision; the cancel frame sent", and results
        #: 83 section 8.2 records that neither existed, so its spans D and E
        #: are still n = 0. These are those two, and they are only ever set by
        #: the GATEWAY'S OWN barge (`_maybe_barge` -> `_barge_in`): a barge
        #: the Pi decided and delivered as `chat.abort` has no decision and no
        #: frame on this side, and a row that carried them anyway would be a
        #: stamp for an event that did not happen here.
        #:
        #: WHY NOT `speech_dropped.ts`, WHICH LOOKS LIKE THE DECISION AND IS
        #: NOT. That row is written by `floor.barge -> drop_speech`, which is
        #: reached AFTER `await self.send(protocol.barge_in())` returns; on one
        #: barge of 2026-09-24 the gap between the two was **1,087 ms**, which
        #: is most of the span being measured. `ts` is when the record was
        #: made; these are when the acts happened.
        #:
        #: UTC ISO with milliseconds, `store.utcnow()`, which is the spelling
        #: of `ledger.ts` itself -- so the join to the arrival of the Pi's
        #: `cancelled` `speaker_report` (`body.speaker`, whose `ts` COLUMN is
        #: this box's receive time by `telemetry.speaker_report`'s trap 1) is
        #: a subtraction of two stamps on ONE clock. The Pi's own `frame_ts`
        #: is never subtracted from either: trap 3, the two boxes are skewed
        #: by seconds and an hour of zone.
        self._barge_decided_ts: str | None = None
        self._barge_sent_ts: str | None = None
        #: The monotonic pair behind the two above, and the reason both exist.
        #: Decision-to-send is wholly inside this process, so it is COMPUTED on
        #: one monotonic clock and carried as a duration rather than left to be
        #: differenced out of two wall stamps -- `telemetry.speaker_report`'s
        #: trap 3 rule applied to the one span that does not need it.
        self._barge_decided_at: float | None = None
        self._barge_sent_at: float | None = None
        #: The newest STT observation on THIS socket -- not `heard.HEARD`'s,
        #: which is the session's and may be another socket's utterance. The
        #: echo check compares the robot's own reply against what THIS
        #: microphone heard, and a cross-socket read would compare it against
        #: somebody else's.
        self._heard_text = ""
        self._heard_final = False
        self._drop = False  #: discard in-flight PCM until the next audio.start
        self._current: asyncio.Task[None] | None = None
        #: Ambiguity 8, resolved by Part F.2: PER REPLY, and so declared in
        #: `DRIVEN_REPLY_STATE` rather than reset here. Assigned here as well
        #: because a v1 socket never calls `_begin_reply` at all.
        self._tts_failed = False
        #: **This BRAIN cannot speak a run it did not submit** -- no run
        #: watcher, or driven speech disabled in the build. Sticky, and
        #: deliberately NOT `_tts_failed`: it will be just as true on reply
        #: 200, so contract 10.4's "every later `tts` on that socket is
        #: dropped" is still right for it and wrong for a backend hiccup.
        #: Sharing one flag between the two facts is what made "the TTS unit
        #: was restarting" and "this brain will never speak" the same state.
        self._driven_unavailable = False
        #: Consecutive replies on this socket whose lazy TTS connect failed,
        #: back to 0 on the first one that opens. NOT a bound -- see
        #: `_open_tts` for why this socket keeps trying -- but the number an
        #: operator reads to tell one hiccup from an engine that is gone.
        #: TASK 111 D.4: and it leaves the process, on the `tts_failures` key of
        #: the `speech_dropped` row `_open_tts` writes when the connect fails.
        self._tts_failures = 0
        self._cancel_epoch = 0
        #: How the turn ended, when something other than the queue draining
        #: decided it. The queue worker and the cancelling caller both reach
        #: `_finish_turn` after a cancel, in scheduler order, and the row must
        #: say `tts_cancel` whichever of them gets there first.
        self._end_reason: str | None = None

        # -- driven-mode state (contract v1.1)
        #: True once a `tts` request with `driven: true` has been accepted.
        self.driven = False
        self._observer: RunObserver | None = None
        #: One `audio.start` is out and its `audio.end` is not: the whole
        #: reply, when driven; one clause otherwise.
        self._utterance_open = False
        #: TASK 108: the committed utterance's audio for the second pass, and
        #: the block its result puts on the marks row. Both stay empty and
        #: None with the flag off, so a restart that does not name the flag
        #: costs no memory and changes nothing.
        #: BRIEF 746 (1): the pre-roll is the console's setting, read from the
        #: store at each turn's onset (`second_pass.pre_roll_s`).
        self._second_pass_audio = second_pass.UtteranceBuffer(
            pre_roll=lambda: second_pass.pre_roll_s(
                getattr(self.engine, "store", None)))
        self._stt_source: dict[str, Any] | None = None
        #: BRIEF 800: a turn whose first listen was lost is HELD from the
        #: endpointer's emit until its `final` and `turn_end` are sent: while
        #: it is, a failing STT push sends no `stream_begin_failed` (the body
        #: drops its session on that code, and on 03:41:09Z 12-05 the drop
        #: closed this socket 13 ms after the second listen had his words).
        self._holding_lost_turn = False
        self._lost_hold_task: Any = None
        #: BRIEF 800: the endpointer's reason for the final `_emit_final` is
        #: settling, handed to `_maybe_second_pass`.
        self._first_lost = False
        #: BRIEF 800: the push failure already logged for the turn it held.
        self._push_failure_held = False
        #: BRIEF 672: the speculative start. The watch reads every scored VAD
        #: window; `_spec_gen` makes a pause's late second listen give way to a
        #: resume or a newer pause; `_spec_live` says THIS socket started the
        #: engine's speculation (the Pi's per-reply sockets never do).
        self._pause_watch = speculate_mod.PauseWatch(
            threshold=config.vad_threshold, pause_s=config.speculate_pause_s)
        self._spec_gen = 0
        self._spec_live = False
        #: BRIEF 437: the pending clip-ring write of the last capture.
        self._clip_write: asyncio.Task | None = None
        #: **This REPLY has reached its terminal**, not this socket. Set by
        #: the two paths that end a driven reply (`_end_audio`'s `audio.end`
        #: and `_cancel_tts`'s `audio.cancelled`) and cleared by the next
        #: driven `tts` request on the same socket (`_begin_reply`). Task 39
        #: Part F.1: the shell keeps one socket for its whole lifetime, so
        #: "the reply is over" and "the socket is finished" stopped being the
        #: same fact. Every reader of it asks the first question, and
        #: `_reply_in_progress` is the one place the pair is read together.
        self._driven_done = False
        #: One line per reply when a delta arrives after its terminal, rather
        #: than one per delta -- and rather than the silence that hid this
        #: task's fault for a day (`DRIVEN_REPLY_STATE`).
        self._late_text_logged = False
        #: **How many replies this socket has been attached for.** Cumulative,
        #: so it is NOT in `DRIVEN_REPLY_STATE`. It is in the attach log line
        #: because that line is the only place the live record can show the new
        #: contract working: before task 39 Part F.1 the brain log carried
        #: `attached as driven speech` with a DIFFERENT socket id every time
        #: and the shell's one socket appeared once (ba881995, 2026-09-15);
        #: after it, the same socket id appears with reply 1, 2, 3, 4.
        self._driven_replies = 0
        #: Part D's `SpeechProgress` (`brain/turn/pacing.py`). The object
        #: belongs to the *session* and is held by `driven.RunObserver`, so it
        #: outlives the per-reply sockets that feed it; only a build with no
        #: run watcher at all falls back to one this socket owns. `None` when
        #: no socket on the session will speak, which is how a text-only turn
        #: degrades to continuous decode.
        self._progress: Any = None
        #: True only for that fallback: this socket attached the hook itself
        #: and is therefore the one that detaches it.
        self._owns_progress = False

        # -- one voice at a time (task 30 Part C, `floor.py`)
        #: **This socket was admitted while another reply was speaking.** It is
        #: attached, it is being handed its run's text, and it is synthesising
        #: none of it: `_held_text` accumulates instead, and `take_floor`
        #: replays the whole of it through the ordinary delta path the moment
        #: the reply ahead sends its last audio. False on the socket that holds
        #: the floor, which is every socket on a session that is quiet.
        self._queued = False
        #: The reply's text, accumulated while queued. Replayed WHOLE, which is
        #: what `RunObserver.attach` already does with the unspoken tail -- "the
        #: first call may carry several deltas at once; the cutter does not
        #: care" -- so the cut this reply gets is the cut it would have got.
        self._held_text = ""
        #: The run's terminal, if it arrived while this socket waited. Applied
        #: after the text on promotion, so the reply ends where it would have.
        #: An `aborted`/`error` terminal never lands here: that reply leaves the
        #: queue at once (`on_run_end`), because there is nothing to say.
        self._held_terminal: str | None = None

        # -- drive-mode state
        self._hub_client: Any = None
        self._pump: asyncio.Task[None] | None = None
        self._client_msg_id: str | None = None
        self._run_id: str | None = None
        self._cutter = self._new_cutter(driven=False)
        self._span = felt_mood.reply_span()
        #: **Task 32: the reply text after an unmatched `[`, carried into the
        #: next delta so that `parse_tags` sees a tag WHOLE.** `_on_delta` runs
        #: the strip per delta and run `rc6c907da4b13` split `[EMOTION:focused]`
        #: across two of them, so the strip saw two halves, matched neither,
        #: and the robot said "EMOTION focused" out loud -- three times in one
        #: reply. This is at most `OPEN_TAG_MAX_CHARS` characters and is
        #: released the moment the `]` arrives or the run ends.
        self._tag_carry = ""
        #: True until the first non-blank delta of the run has been seen. The
        #: `SAY:` prefix is stripped only at the head of a reply.
        self._at_head = True
        #: BRIEF 792: the REPLY's head, where the history's labels are dropped.
        self._reply_head = True

        self._tasks: set[asyncio.Task[Any]] = set()
        self.closed = False
        #: Task 09 Part C.7 wants these on the record, so they are counted
        #: here rather than reconstructed from a log. Part A.2 reads them:
        #: one `ledger` row per turn, then the dict starts the next turn empty.
        self.marks: dict[str, float] = {}
        #: Task 19 Part B: `BRAIN_TTS_TRACE=1` adds a second row per reply, the
        #: per-chunk trace. Read once per socket, so a socket is tracing or it
        #: is not; `trace=` overrides it for a test. Off, `_trace` stays `None`
        #: and every line below that touches it is one `is not None`.
        self._trace_on = trace_enabled() if trace is None else bool(trace)
        self._trace: TtsTrace | None = None
        #: TASK 74: the clause silence trim, read once per socket like the
        #: trace's knob. ON unless `BRAIN_CLAUSE_TRIM` says otherwise -- it is
        #: the fix for the ~480 ms of engine silence at every clause head, not
        #: an experiment -- and the knob exists because this is the live
        #: speech path and a kill switch here must not need an edit.
        self._clause_trim_on = clause_trim_enabled()
        #: The HEAD HOLD, separately: ON, and for a reply's FIRST clause only
        #: (brief 662) -- see `CLAUSE_TRIM_HEAD_ENV` for the body readings
        #: that establish it safe and `_clause_trim` for the scope.
        self._clause_trim_head = clause_trim_head_enabled()
        #: BRIEF 675b (2): and on EVERY clause, by the same bed rule and bound
        #: (`CLAUSE_TRIM_HEAD_ALL_ENV`). ON; off is clause 0 only.
        self._clause_trim_head_all = clause_trim_head_all_enabled()
        #: BRIEF 675: a piece that would restart a DRY Pi is held until the
        #: audio in hand reaches the next chunk's arrival (`cushion.py`). ON
        #: unless `BRAIN_VOICE_DRY_CUSHION` says otherwise.
        self._dry_cushion_on = dry_cushion_enabled()
        #: BRIEF 675b (3): a clause's FIRST piece is held on a Pi that will be
        #: dry before the next chunk (`cushion.FIRST_CHUNK_ENV`). ON.
        self._cushion_first_chunk = first_chunk_enabled()
        #: BRIEF 694 (1): a head the trim cut waits for the next engine chunk
        #: (`cushion.TRIM_WAITS_ENV`). ON.
        self._trim_waits_next = trim_waits_enabled()
        #: BRIEF 662d: the onset is a rise out of the clip's own bed
        #: (`CLAUSE_TRIM_BED_ENV`), and clause 0's head as received goes to
        #: the head ring (`head_ring.HEAD_RING_ENV`). Both on by default.
        self._clause_trim_bed = clause_trim_bed_enabled()
        self._head_ring = head_ring.default_ring()
        #: BRIEF 662: where clip 0's onset sits in what was SENT, in ms --
        #: `ClauseSilenceTrim.sent_onset_ms` of the first clause that put
        #: PCM on the socket. `_heard_block` adds it to `first_heard` to make
        #: `first_audible`. `_first_clip_seen` separates "clip 0 had no onset"
        #: (None, seen) from "no clip yet". Both per reply, reset with `marks`.
        self._first_clip_onset_ms: float | None = None
        self._first_clip_seen = False
        #: BRIEF 662 PART 5: the run whose FIRST `[EMOTION:x]` this socket has
        #: already taken. A tag for any other run is that run's first.
        self._first_tag_run: str | None = None
        #: The row's own per-turn state, reset with `marks`.
        self._pcm_bytes = 0  #: bytes of PCM actually handed to `send_bytes`
        #: TASK 83 PART B. **This socket's send-ahead bound, in seconds**, and
        #: the virtual playback clock the pacer measures against. Read through
        #: `getattr` and not `self.config.send_ahead_max_s`: a `VoiceConfig`
        #: is built by hand in benches and in tests, and one from before this
        #: change must read as the unpaced sender rather than raise.
        self._send_ahead_max_s = max(
            0.0,
            float(
                getattr(config, "send_ahead_max_s", protocol.SEND_AHEAD_MAX_S)
                or 0.0
            ),
        )
        #: When the audio already handed to `send_bytes` finishes playing, on
        #: `time.monotonic()`. `None` until the first frame and reset by
        #: `_cancel_tts`, because a cancel makes the Pi drop its buffer and a
        #: clock still counting the dropped audio would delay the NEXT reply's
        #: first sound -- the one thing this must never do. It is NOT reset at
        #: the end of a reply: back-to-back replies really are queued behind
        #: one another at the Pi, and the bound is on the socket, not the
        #: reply.
        self._pace_deadline: float | None = None
        #: Set by `_cancel_tts` to break the pacer's wait at once. A barge
        #: must not spend even one frame waiting on a timer, and without this
        #: the speaking task sits in the sleep it entered a moment before the
        #: cancel and returns up to one frame late. Task 83 saw that through
        #: `_sending_clause`, task 71's field, which
        #: `test_no_per_reply_state_survives_into_the_next_reply`
        #: photographed; task 84 removed the field with the lookahead, and
        #: what is left of the guarantee is the order here -- the clock is
        #: cleared and the wait woken before anything is cancelled.
        self._pace_wake = asyncio.Event()
        #: Task 30 Part B.3's follow-up: which clause of this reply is in
        #: flight, counted here rather than on `TtsTrace` because the trace
        #: only exists with `BRAIN_TTS_TRACE=1` and the `run_aborted` row has
        #: to carry the index on every socket. -1 is "no clause has started".
        self._clause_index = -1
        #: TASK 44, the audio anchor. `_anchor_text` is the reply's spoken text
        #: exactly as the cutter was fed it, `_anchor_cursor` how far into it
        #: the clauses already cut reach, `_pending_anchors` the tags the
        #: emotion tap has handed over and this socket has not yet dated, and
        #: `_anchor_log` what it dated them AT, for the turn's row. All four
        #: are per REPLY and are taken or cleared with `marks`.
        self._anchor_text = ""
        self._anchor_cursor = 0
        self._pending_anchors: list[_Anchor] = []
        self._anchor_log: list[dict[str, Any]] = []
        #: Held frames that went nowhere because the reply they belonged to was
        #: cancelled. Per SOCKET, not per reply: it is a fault rate, and the
        #: only reading that separates "the anchor path is quiet" from "the
        #: anchor path keeps losing its frames to barges".
        self.anchors_dropped = 0
        #: TASK 44 (2026-09-18): frames handed back UNDATED at a run's
        #: terminal because this socket was never asked to speak that
        #: run. Not a loss and not an anchor -- the old immediate path,
        #: one run late, which is the price of holding an offer at all.
        self.anchors_released = 0
        #: BRIEF 662b: anchors that named a sample past the audio sent and
        #: were dated at its end instead. Per socket, like `anchors_dropped`.
        self.anchors_capped = 0
        self._clause_end_samples: int | None = None
        self._turn_text = ""  #: the transcript this turn submitted
        self._turn_run_id: str | None = None  #: kept because `_run_id` is cleared
        #: The run whose audio this socket opened, kept past `_finish_turn`
        #: (which clears `_turn_run_id`) so that a cancel arriving after the
        #: row is written still names the reply it ended. Task 21 Part B,
        #: ruling 1: `aclose` closes the record and THEN cancels.
        self._audio_run_id: str | None = None
        self._run_done = False  #: the run's terminal frame has been handled
        #: BRIEF 884: this capture's commit instant, the key it was noted
        #: under in `COMMITS` and the one the engine tells its fate by
        #: (`turn/capture_fate.py`); taken by `_finish_turn` with the row.
        self._capture_at: float | None = None
        #: BRIEF 884: `(became, why)` when the capture's fate is known at its
        #: own row (`empty`), else None; taken by `_finish_turn`.
        self._became: tuple[str, str | None] | None = None
        #: Task 30 Part B: the `why.GateOutcome` for a turn that ended with no
        #: run, held from the moment it is known until `_finish_turn` has the
        #: `turn_marks` row id to join it to. `None` on every turn that got a
        #: run, and on every turn this socket merely transcribed and forwarded
        #: (`drive=0`, the deployed microphone socket): that turn's run is the
        #: Pi's to submit over `/robot`, and the gate that sees it there writes
        #: its own row (`brain/turn/why.py`, "THE JOIN").
        self._null_run: Any = None
        #: Contract 3.1 moved: the STT session is opened by the first binary
        #: frame, so its failure has to reach the socket from `on_binary`.
        #: The server loop reads this and closes with it.
        self.close_code: int | None = None
        self._stt_failed = False
        #: Task 34 D.2: the per-word speaker tags of the turn's engine final,
        #: and the epoch of the socket that produced them. Set when the final
        #: arrives and consumed by the one `_emit_final` that follows it, so
        #: no turn can inherit the previous turn's tags.
        self._turn_words: tuple[SpeakerWord, ...] = ()
        self._turn_epoch: str | None = None
        #: BRIEF 683: the last final's diarizer tag and epoch on this socket,
        #: the pause's GUESS at its own (the tags ride the engine's final
        #: only, so a pause has none). A guess, never a binding: the
        #: speculation predicts a label from it and the commit's own label is
        #: compared, so a wrong guess is an abort and nothing else.
        self._spec_speaker_hint: tuple[str, str] | None = None
        #: The reduction for the turn being finished, kept from `_emit_final`
        #: to the `turn_marks` row so a split is on the record as a split.
        self._turn_speakers: TurnSpeaker | None = None
        #: BRIEF 803: the endpointer closed this turn from its latest partial
        #: (`turn_end.TurnEndpointer.last_from_partial`), taken at the final
        #: and onto the turn's `turn_marks` row (`MARKS_FROM_PARTIAL`).
        self._turn_from_partial = False
        #: What has already been written to the ledger for the current STT
        #: socket, so the three-state record is one row per state per socket
        #: rather than one per event: `(speaker_epoch, state)`.
        self._diar_written: tuple[str | None, str, int] | None = None
        #: BRIEF 917b: this socket's rows queued on the store's writer and
        #: not yet made. `aclose` waits for them, so a closed socket's rows
        #: (the final diarization record, `mic_ingest`) are in the ledger
        #: when its close returns, as they were when they were written inline.
        self._queued_writes: set[concurrent.futures.Future[Any]] = set()
        #: How many STT sockets this gateway socket has had. 0 is the first.
        self._stt_rotations = 0

    # ------------------------------------------------------------ lifecycle

    async def start(self) -> None:
        """Register with the hub. The STT session is opened by the first frame.

        **Task 10 Part A.2, the deviation from contract 3.1.** Cortex opened
        the recognizer at connect (`realtime.py:599-608`) and this module
        copied it, so the Pi's per-reply TTS socket -- which never sends one
        binary frame (contract 2.3) -- opened a NeMo-Speech session, sent it a
        `session.update`, and closed it again, once per reply. The recognizer
        is a real socket to `stt-nemo-speech.service` and a real server-side
        session; nothing here ever used it.

        There is **no role signal to pre-open on**. Contract 1: "There is no
        session hello, no version negotiation, no session configuration
        message... The first thing either side sends is payload", and the Pi
        builds both sockets' URLs with the same `_realtime_url()`
        (`robot/src/rrrobot/voice/cortex_client.py:67-74`), so the two are
        byte-identical at the handshake. The role is only knowable from the
        first payload, which is what this defers to.

        **What it costs the microphone: nothing measurable.** The Pi streams
        32 ms PortAudio blocks continuously from the moment the socket is up,
        and sends 20 ms of zeros as a keepalive when it has nothing else
        (contract 2.1), so the open happens on a frame of *silence* within
        ~32 ms of connect -- seconds to minutes before anyone speaks. The
        first partial is measured from speech, and the open has long since
        finished by then. The one case it could bite is a socket that connects
        mid-word, where the open (a loopback `websockets.connect` plus one
        `session.update`) delays the first frames' `push`; nothing is dropped,
        because the frame that triggered the open is pushed after it.

        The failure moves with it: an unreachable engine is still
        `engine_unavailable` + close 4502, now on the first audio frame rather
        than at accept, and a socket that only ever carries `tts` never learns
        the recognizer is down -- it does not need it.
        """
        if not self.drive:
            # TASK 44 (2026-09-18), THE REGISTRY HALF. A drive-false voice
            # socket is the one that becomes its session's driven speaker (the
            # Pi's; the harness's measurement socket is `drive=1&speak=0`,
            # `driven.py:371`), and it connects hours before the per-reply
            # `tts` request that registers the sink. From here the registry
            # HOLDS a tag offered for a run whose request has not arrived,
            # instead of answering "nobody is listening" -- which is what made
            # reply 1's offset-0 tag fire seconds early, every session, since
            # task 44 landed. The hold is bounded by one run: `run_terminal`
            # releases whatever is still held, undated.
            ANCHORS.open(self.session_id)
        if self.drive and self.hub is not None:
            self._hub_client = self.hub.register(self.session_id, "voice")
            self._pump = self._spawn(self._pump_brain(), "voice:pump")
        if self.observers is not None:
            # Contract v1.1: the run watcher is per *session* and starts with
            # the first socket of that session -- in service, the Pi's
            # long-lived microphone -- so a driven socket that opens on the
            # reply's first delta still gets the words before it.
            self._observer = self.observers.acquire(self.session_id)
            note = getattr(self._observer, "note_socket", None)
            if note is not None:
                # BRIEF 663: the observer asks its open sockets whether a
                # driven one will speak a run before it starts that run's
                # clause 0 ahead of the attach.
                note(self)
        if self._observer is not None or self._speaks:
            # Part D: the session's unspoken-buffer hook goes up with the
            # first socket that could lead to speech -- this one, if it
            # speaks, or the driven socket a run watcher promises -- and comes
            # down with the last of them. A run that starts between two
            # per-reply sockets is what `paced` has to be able to pace.
            self._session_progress()

    async def aclose(self) -> None:
        if self.closed:
            return
        self.closed = True
        self.endpointer.close()
        self._abandon_speculation(spec_causes.CAUSE_CLOSED)
        # Part A.2: the Pi's per-reply TTS socket ends its reply by closing
        # (`bench/09/partD/SUMMARY.md` used exactly that line as "last audio
        # sent"), so a close is the end of that socket's one record.
        self._finish_turn("closed")
        # Before the cancel, so no abort raised by the teardown below can ask
        # a socket that is going away how far into a reply it is. A stale
        # detach is a no-op, so this cannot unhook the socket that replaced
        # this one as the session's speaker.
        HEARD.detach_speaker(self.session_id, self._speaking_snapshot)
        # TASK 44, and `HEARD`'s rule above verbatim: a stale detach is a
        # no-op, so a socket going away cannot unhook the one that replaced it.
        # Before the cancel, so the cancel's own anchor drop is the last thing
        # this socket does with a held frame.
        ANCHORS.detach(self.session_id, self._offer_anchor)
        # Whatever this socket was holding for a run it never spoke goes out
        # undated now: the row above has already taken this reply's own, and
        # nothing after this point can date anything. Before `_cancel_tts`,
        # which drops the frames of the reply that was actually speaking.
        self._release_anchors()
        if not self.drive:
            ANCHORS.close(self.session_id)
        await self._cancel_tts(notify=False)
        if self._worker is not None:
            self._queue.put_nowait(None)
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await asyncio.wait_for(self._worker, timeout=2.0)
        if self._pump is not None:
            self._pump.cancel()
        if self._observer is not None and self._observer.speaker is self:
            # The unspoken text was this speaker's to say and it is going with
            # the socket; leaving the debt behind would hold the next paced
            # burst against speech nobody is going to produce.
            if self._progress is not None:
                self._progress.reset()
                self._progress.set_flush(None)
            self._observer.release(self)
        if self._progress is not None and self._owns_progress:
            from ..turn.pacing import PROGRESS

            PROGRESS.detach(self.session_id, self._progress)
        self._progress = None
        if self._observer is not None:
            self._observer.detach(self)
            forget = getattr(self._observer, "forget_socket", None)
            if forget is not None:
                forget(self)
            if self.observers is not None:
                await self.observers.release(self._observer)
            self._observer = None
        if self._hub_client is not None and self.hub is not None:
            self.hub.unregister(self._hub_client)
        for task in list(self._tasks):
            task.cancel()
        if self.stt is not None:
            # Task 34 D.2: the socket is over, so its acceptance record is
            # final. A session still waiting for an answer gets its row now.
            self._close_diarization_record(self.stt)
            await self.stt.aclose()
            self.stt = None
        self._close_ingest("closed")
        await self._drain_queued_writes()

    def _write_row(self, row: dict[str, Any]) -> None:
        """BRIEF 917 (2): one row on the store's writer, in its order; its
        future is kept until it is made, for `_drain_queued_writes`."""
        done = write_off_the_loop(self.ledger, row)
        if done is None:
            return  # made here (off the loop), or refused and said
        self._queued_writes.add(done)
        done.add_done_callback(self._queued_writes.discard)

    async def _drain_queued_writes(self) -> None:
        """BRIEF 917b: the close waits (yielding the loop) for this socket's
        own queued rows. Bounded only so a wedged writer cannot hold a close
        forever; that bound is said when it is hit."""
        pending = [asyncio.wrap_future(f) for f in list(self._queued_writes)]
        if not pending:
            return
        _done, late = await asyncio.wait(pending, timeout=_CLOSE_WRITES_BOUND_S)
        if late:
            log.warning("voice: %d row(s) still queued on the store's writer "
                        "%.0f s after the socket closed", len(late),
                        _CLOSE_WRITES_BOUND_S)

    def _close_ingest(self, reason: str) -> None:
        """TASK 39 PART E: one `mic_ingest` row, then the counter is closed.

        **A socket that received nothing still writes a row.** That row IS the
        measured zero the mute claim is made of: without it, "the robot was
        muted and nothing arrived" is indistinguishable from "no socket ever
        opened", which is the distinction CLAUDE.md's counter rule is about.

        Never raises: the record is a record (`_finish_turn`'s rule), and the
        counter is closed in the `finally` so a wedged ledger cannot leak it
        out of the registry and leave `/health` reporting an open socket for
        the life of the process.
        """
        try:
            if self.ledger is not None:
                #: BRIEF 917 (2): on the store's writer, behind the socket's
                #: diarization row (written there too), in their old order.
                self._write_row(build_mic_ingest_row(self.ingest, reason=reason))
        except Exception:  # noqa: BLE001 - the ledger never breaks a socket
            log.exception("voice: writing the mic_ingest row failed")
        finally:
            INGEST.close(self.ingest)

    @property
    def _speaks(self) -> bool:
        """Does this socket synthesise the reply itself?

        The two ways it can: it is the driven speaker (contract v1.1), or it
        drives turns and `?speak=0` was not asked for. A `drive=1&speak=0`
        socket submits the turn and speaks none of it.
        """
        return self.driven or (self.drive and self.speak)

    def _session_progress(self) -> Any:
        """Part D's speech accounting for this session (`brain/turn/pacing.py`).

        Imported inside the call for the same reason `Turn` is: `brain.turn`
        pulls in the run engine, which is this gateway's peer and not its
        dependency.

        The hook is the *session's*, held by `driven.RunObserver` for as long
        as any voice socket on the session is open, because the Pi opens one
        socket per reply (contract 2.3): a hook that lived on the speaking
        socket was attached after the run it should have paced had started and
        was gone again before the next turn, and `paced` never engaged. With
        no run watcher at all (no hub, or `BRAIN_VOICE_DRIVEN_SPEECH=0`) there are
        no per-reply sockets either, so this socket owns one and detaches it.
        """
        if self._progress is None:
            if self._observer is not None:
                self._progress = self._observer.progress
            else:
                from ..turn.pacing import PROGRESS, SpeechProgress

                self._progress = PROGRESS.attach(self.session_id, SpeechProgress())
                self._owns_progress = True
        return self._progress

    def _progress_if_speaker(self) -> Any:
        """The hook this socket feeds, or None when another socket speaks it.

        `note_emitted` and `note_spoken` are one accounting of one reply, so
        exactly one socket may feed them: the session's current speaker, or --
        when nothing has claimed it -- whichever socket is doing the speaking.
        A driven attach claims it, which is how the Pi takes it from a `drive=1`
        socket that was speaking too.
        """
        if self._progress is None or not self._speaks:
            return None
        speaker = self._observer.speaker if self._observer is not None else None
        if speaker is not None and speaker is not self:
            return None
        # Part D addendum: the engine's paced wait can ask the speaker to
        # release a clause it is still holding, and this is the one place that
        # knows the cutter and the hook are the same reply's. Registered on
        # every read rather than once, because "which socket is the speaker"
        # is exactly what this method decides and it can change mid-reply.
        self._progress.set_flush(self._flush_cutter)
        # Task 32 item 3, registered the same way and for the same reason: the
        # engine's request 1 ending is a fact about THIS reply, so the hook has
        # to belong to whichever socket is speaking it right now.
        self._progress.set_head_end(self._head_end)
        return self._progress

    def _note_audio(self, open_: bool, why: str) -> None:
        """Task 14 Part D: tell the observer whether PCM is going out.

        `REWRITE-PLAN.md` 6.1 holds the ambient jobs "until the last audio
        chunk is out", and this socket is the only thing that knows when that
        was. Same speaker election as `_progress_if_speaker` and for the same
        reason: one reply, one accounting, so a socket that is not the
        session's speaker does not close a hold the speaker still owns. That
        is what `hold=` carries, and it is ALL the gate protects now.

        Task 21 B.7. The gate used to return, and the recorder's note went
        with the hold: the Pi opens one socket per reply, so reply *n*'s socket
        stops being the speaker the moment reply *n+1*'s attaches
        (`attach_driven` -> `observer.claim`), and *n*'s own `audio.end` never
        reached the recorder at all -- turns 2940 and 2956 of B.6, `spoken`
        replies whose column came back NULL. A mark is keyed on the run its
        audio belongs to (ruling 1), not on who the session is speaking
        through now, so the speaker election has no say in whether it is
        written -- only in whether this socket also closes the session's hold.

        The election still decides both when this socket has no reply of its
        own: with neither `_turn_run_id` nor `_audio_run_id`, `_speech_run_id`
        falls back to the observer's *current* run, and a mark on that run
        would be about somebody else's reply. A socket with nothing of its own
        to report reports nothing, exactly as before.
        """
        if self._observer is None or not self._speaks:
            return
        speaker = self._observer.speaker
        speaking = speaker is None or speaker is self
        if not speaking and not (self._turn_run_id or self._audio_run_id):
            return
        self._observer.note_audio(
            open_,
            why,
            run_id=self._speech_run_id(),
            spoken_ms=self._audio_ms(),
            hold=speaking,
        )

    def _speech_run_id(self) -> str | None:
        """The run this socket's audio belongs to (task 21 Part B, ruling 1).

        The same binding task 19's `tts_trace` row uses and for the same
        reason, written out in `on_run_text`: the observer's `run_id` is the
        *session's current* run, and the Pi opens one socket per reply, so
        reply *n*'s socket is still draining when run *n+1* is acked. Keying a
        mark on the observer put three of twelve replies' outcomes on the wrong
        turn (`docs/results/21-live-verification-of-slice-3.md` B.1).

        `_turn_run_id` first: it is this socket's reply, and it is set at the
        ack, so an interrupt before any audio names the run being interrupted.
        Then `_audio_run_id`, which survives `_finish_turn` clearing the first,
        so `aclose`'s cancel names the reply that just ended rather than
        whatever the session is saying now. The observer's own run is the last
        resort -- a socket that attached after the run's terminal and speaks
        its tail has neither of the other two.
        """
        if self._turn_run_id:
            return self._turn_run_id
        if self._audio_run_id:
            return self._audio_run_id
        return self._observer.run_id if self._observer is not None else None

    def _audio_ms(self) -> int:
        """The PCM this socket has sent, as milliseconds of audio (ruling 4).

        `spoken_ms` is audio, not wall clock: "the PCM seconds sent to the Pi
        before `audio.end` or the cancel, at the sample rate, which is what the
        Pi could have played". `_pcm_bytes` is what actually left through
        `send_bytes` (16-bit mono, so two bytes a frame) and is the same count
        the `turn_marks` row's `pcm_seconds` is computed from, so the two
        records cannot disagree. What the Pi *played* is still not ours to
        know: protocol v1 carries no `behind` or `underruns` back.
        """
        rate = int(getattr(self.tts_engine, "sample_rate", 24000) or 24000)
        return int(self._pcm_bytes * 1000 // (rate * 2)) if rate else 0

    def _speaking_snapshot(self) -> Speaking:
        """"Is the robot audible right now, and how far into the reply?"

        Task 30 Part B.3's follow-up. Registered with `heard.HEARD` at the
        first PCM frame and called by `turn/engine.py` at an abort, so the
        numbers on the row are the ones that were true at the abort rather
        than the last ones anybody pushed. It reads four attributes and calls
        `time.monotonic()`; it takes no lock and awaits nothing, which is the
        rule for every hook the engine's own path invokes
        (`SpeechProgress.set_flush`).

        `first_audio` is the mark `_begin_audio` sets and `_finish_turn`
        clears with the rest, so `elapsed_ms` is measured from THIS reply's
        `audio.start` and is None between replies.
        """
        started = self.marks.get("first_audio")
        return Speaking(
            playing=bool(self._speaking),
            audio_ms=self._audio_ms(),
            elapsed_ms=None if started is None else int((time.monotonic() - started) * 1000),
            clause_index=None if self._clause_index < 0 else self._clause_index,
        )

    def _new_cutter(self, *, driven: bool) -> ClauseCutter:
        """A fresh cutter for a reply, and BRIEF 679's hand-over with it.

        The two are one reply's: the hand-over's instants (clause 0's cut,
        request 2's first delta, clause 1's first spoken character) are read
        off this cutter, so they are rebuilt together and neither can carry
        the last reply into this one. The three sites that build a cutter
        (construction, a turn, a driven attach) all come here.
        """
        self._handover = HandOver()
        return ClauseCutter(
            first_max_chars=self.config.tts_first_cut_chars,
            later_max_chars=self.config.tts_later_cut_chars,
            first_min_words=self.config.tts_first_min_words,
            first_min_chars=self._first_cut_min_chars(driven=driven),
        )

    def _first_cut_min_chars(self, *, driven: bool) -> int:
        """This socket's first-cut floor. **Which knob governs which path.**

        `BRAIN_VOICE_TTS_FIRST_CUT_MIN_CHARS` (fd29951, `VoiceConfig.
        tts_first_cut_min_chars`) is still the floor for every path this
        cutter decides an opening on by itself: **drive-mode sockets**, which
        sit between the model and the TTS with no engine-side cut in front of
        them, and **every decode mode that is not `first_clause_hold`**.

        On a **driven socket under `first_clause_hold`** -- the robot's live
        path -- the engine has already cut this reply's opening and, with the
        abort on, request 1 ENDED there, so the text this cutter is handed is
        that clause. Its floor is `BRAIN_FIRST_CLAUSE_MIN_S`, in seconds, and
        it now reaches here: `PacingConfig.first_cut_min_chars` is the one
        place the two are resolved (the larger wins), so setting either one by
        itself is enough and neither can be silently undone by the other.
        Run `rbca4b25d2703` is what a mismatched pair costs -- the engine cut
        51 characters, this cutter re-cut them to `"Ryan."`, 5 characters and
        a 351 ms dry gap before clause 1.

        The pacing config is read from the RUN ENGINE, not from the
        environment a second time: it is the same object the engine's own cut
        consulted, so the two cannot drift. A socket with no engine (a driven
        socket on a brain with no run watcher, a test stub) gets the default
        `PacingConfig` -- mode `off` -- and therefore fd29951's knob alone,
        which is the unchanged path.
        """
        from ..turn.pacing import PacingConfig

        pacing = getattr(self.engine, "pacing", None)
        if not isinstance(pacing, PacingConfig):
            pacing = PacingConfig()
        return pacing.first_cut_min_chars(self.config.tts_first_cut_min_chars, driven=driven)

    def _flush_cutter(self) -> bool:
        """`SpeechProgress.request_flush`: cut what the cutter is holding.

        The deadlock this exists for is `bench/10/runs/d-paced/BLOCK.md`: the
        engine holds the next burst until the unspoken buffer drains under 90
        characters, `ClauseCutter` holds a clause with no sentence mark in it
        until 200, and text in the cutter is emitted and not spoken. Neither
        side can move. The engine calls this when a whole poll interval has
        passed with the buffer not moving, and it is the same cut the run's
        terminal frame would have made -- `flush()`, the cutter's own -- only
        earlier.

        Synchronous and non-blocking: it returns whether there was anything to
        release and leaves the synthesis to a task, because the caller is the
        run engine's drive loop.

        **Task 31: mid-stream, the floor still applies.** `flush()` emits what
        is held whole, which is how fd29951's rule -- a short whole reply is
        never swallowed -- survives; run `rc6c907da4b13` is why that may not
        also be true in the MIDDLE of a stream, where more text is coming and
        the clause would have cleared the floor with it. So a flush of clause
        0 below the floor is refused, and refusing is already a thing this
        method does and the engine already handles: `False` is "there was
        nothing to release", and the engine's answer to it is to wait -- which
        is exactly right, because more text is what lifts the hold.

        Two exits keep the deadlock broken, both of them the cutter's own
        (`may_flush_mid_stream`): the ceiling at `first_max_chars`, and the
        end of the stream. `self._run_done` is that second one -- the run's
        terminal frame has been handled, so nothing more is coming and a
        clause below the floor is now the whole reply, not a short opening.
        """
        if self.closed or self._driven_done or not self._speaks:
            return False
        # Task 32: what a flush would emit is `cuttable` -- text held back
        # behind an unfinished tag is not something to release.
        if not self._cutter.cuttable.strip():
            return False
        if not self._run_done and not self._cutter.may_flush_mid_stream():
            return False
        # The cut-point rule (2026-09-11, `tts.last_word_end`): a flush emits
        # up to the last complete word, so when the held text ends mid-word and
        # is short of the ceiling there is nothing this flush may release yet.
        # `False` is exactly that answer and the engine already handles it by
        # waiting -- and more text is what makes the word complete.
        if not self._cutter.has_flush_point():
            return False
        self._spawn(self._flush_cutter_now(), "voice:flush")
        return True

    async def _flush_cutter_now(self) -> None:
        for clause in self._cutter.flush(EMIT_FLUSH):
            await self._speak_clause(clause)

    def _head_end(self) -> bool:
        """`SpeechProgress.note_head_end`: **request 1 is over, speak the head.**

        Task 32 item 3, and it exists to refuse a latency trade. The
        speaker-side gate in `bf44dda` holds a mid-stream flush of clause 0
        until the floor is met, which is right -- mid-stream there is more text
        coming that would carry the clause over it. But under
        `first_clause_hold` there ISN'T: request 1 ended at the clause, decode
        is held, and the only thing that can release the hold is the first
        audio frame that the held clause 0 would have produced. So a clause 0
        under the floor waited out `hold_max_s`, four seconds, before anyone
        spoke. **A 4 s first audio is not a price this pays for the floor.**

        The floor is not weakened to fix it; it is observed to be already met.
        The engine cut this head at `PacingConfig.first_clause_min_chars` --
        the same property, resolved through the same resolver, that this
        session's cutter floors on (`_first_cut_min_chars`) -- so the head IS
        at or above the floor by the engine's own count, and what this cutter
        holds is a prefix of that head with the rest still to come. There is
        nothing left to wait for.

        `ClauseCutter.head_end` is deliberately the one that decides whether
        anything is owed: it returns `[]` once clause 0 has gone out by any
        other route, so a boundary at or above the floor that came earlier
        makes this a no-op. Same shape as `_flush_cutter` -- synchronous,
        non-blocking, `False` for "nothing to release" -- because the caller is
        the run engine's hold, on the engine's own task.

        The held-back tag text is NOT released here: `head_end` goes through
        `flush`, which takes `cuttable` for every reason but `end_of_stream`.
        A cut path added later gets the hold-back by construction; this one is
        the proof of that.
        """
        if self.closed or self._driven_done or not self._speaks:
            return False
        if self._run_done or self._cutter.cuts > 0:
            return False
        if not self._cutter.cuttable.strip():
            return False
        # The cut-point rule again, and here it costs something: a head that
        # ends mid-word is held, and under `first_clause_hold` nothing more is
        # coming until the audio goes, so first audio waits out `hold_max_s`
        # for it. That is the pre-task-32 latency for the one shape that hits
        # it -- a head with no whitespace in it at all, since any whitespace
        # gives `last_word_end` somewhere to cut -- and it is the side to err
        # on: `'...Give me a moment, I'` -> `"'ll go get one fact"` is one of
        # the four splits Ryan heard, and it is this path.
        if not self._cutter.has_flush_point():
            return False
        self._spawn(self._head_end_now(), "voice:head-end")
        return True

    async def _head_end_now(self) -> None:
        for clause in self._cutter.head_end():
            await self._speak_clause(clause)

    def _spawn(self, coro, name: str) -> asyncio.Task[Any]:
        task = asyncio.get_running_loop().create_task(coro, name=name)
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)
        return task

    # ------------------------------------------------------------- sending

    async def send(self, frame: dict[str, Any]) -> None:
        if self.config.debug_frames:
            protocol.validate_out(frame)
        try:
            await self._send_json(frame)
        except Exception:  # noqa: BLE001 - a dead socket ends the session anyway
            log.debug("voice: send of a %s frame failed", frame.get("type"), exc_info=True)

    async def send_error(self, code: str, message: str, status: int | None = None) -> None:
        await self.send(protocol.error(code, message, status))

    # --------------------------------------------------------- the up-path

    async def _ensure_stt(self) -> bool:
        """Open the recognizer on the first binary frame. One try per socket.

        `start()`'s docstring has the why. A failure sends the contract's
        `engine_unavailable` and asks the server loop for close 4502, exactly
        as the connect-time open did, and is not retried on the next frame:
        the socket is over.
        """
        if self.stt is not None:
            return True
        if self._stt_failed:
            return False
        try:
            stream = await self.stt_engine.open()
        except Exception as exc:  # noqa: BLE001 - contract 3.1, one answer
            self._stt_failed = True
            log.warning("voice: STT engine not reachable: %s", exc)
            await self.send_error(
                protocol.ERROR_ENGINE_UNAVAILABLE, "STT engine not reachable"
            )
            self.close_code = protocol.ENGINE_UNAVAILABLE_CLOSE_CODE
            return False
        self.stt = stream
        # Part B: the engine's deltas arrive asynchronously on its own socket,
        # so partials reach the client the moment they land rather than on the
        # next up-path frame. The reader awaits this, so ordering is the
        # engine socket's own.
        self.stt.on_event = self._on_stt_event
        self._attach_diarization(stream)
        self._stt_clock.reset()
        return True

    async def _rotate_stt(self) -> None:
        """Task 30 Part A: replace this socket's STT session, during the quiet.

        **Closing and reopening is the only reset.** The cap counts the
        cumulative audio one realtime WebSocket has carried;
        `input_audio_buffer.clear` and `response.cancel` discard only the
        *buffered* audio, which is a different quantity, so sending either
        here would look like a fix and do nothing (results 30, the named
        trap). `stt.SttSessionClock` carries the arithmetic.

        **The new socket is opened before the old one is dropped**, and the
        caller is `server.py`'s single `while True: await websocket.receive()`
        loop, so the frames that arrive during the open wait in the transport
        and are pushed to the fresh session rather than lost. The old stream
        is closed afterwards, off the up-path, because `aclose` cancels a
        reader task and closes a socket and the microphone must not wait
        for that.

        **A failed reopen keeps the old socket.** The cap is minutes away,
        not seconds, so an engine that is briefly unreachable is far better
        served by the session that is already working than by
        `_ensure_stt`'s sticky `engine_unavailable` + close 4502; the clock
        backs off by `retry_after_s` of audio and tries again.
        """
        old = self.stt
        started = time.monotonic()
        try:
            stream = await self.stt_engine.open()
        except Exception as exc:  # noqa: BLE001 - the old socket still works
            self._stt_clock.note_failure()
            log.warning(
                "voice: STT session reopen failed at %.1f s of audio, "
                "keeping the current session: %s",
                self._stt_clock.audio_s,
                exc,
            )
            return
        open_ms = (time.monotonic() - started) * 1000.0
        stream.on_event = self._on_stt_event
        self.stt = stream
        # Task 34 D.2: a rotation is a NEW diarizer connection -- a new
        # `session.update` that had to ask again before its first frame, a new
        # `speaker_epoch`, and ids that renumber from the first voice to speak
        # on it (results 34 D.1c). So the acceptance record starts again here,
        # and so does the ledger row: 48 sockets a day, 48 answers.
        self._stt_rotations += 1
        self._attach_diarization(stream)
        was_bytes = self._stt_clock.audio_bytes
        fraction = self._stt_clock.fraction_of_cap
        was_s = self._stt_clock.reset()
        # The number, not the event. A line that says "reopened" asserts a
        # condition; this one demonstrates one -- 30,000 s says it fired far
        # too late, 1,800 s says the cadence is the configured one, and no
        # line at all says it never fired, which is the distinction task 28
        # turned on. `open_ms` is the socket-open cost on this box, so the
        # live check can read what one-socket-per-utterance would have cost
        # the first word without running a benchmark to find out.
        log.info(
            "voice: STT session reopened: audio clock reset from %.1f s "
            "(%d B, %.1f%% of the %d MiB cap), threshold %.1f s, open %.1f ms",
            was_s,
            was_bytes,
            fraction * 100.0,
            STT_UPLOAD_LIMIT_BYTES // (1024 * 1024),
            self._stt_clock.max_audio_s,
            open_ms,
        )
        if old is not None:
            # The rotating socket's record is final: settle it and write its
            # silence count BEFORE the callback is dropped, or a socket that
            # rotated while still pending would leave no row at all.
            self._close_diarization_record(old)
            old.on_event = None
            old.on_diarization = None
            self._spawn(old.aclose(), "voice:stt-rotate-close")

    async def on_binary(self, data: bytes) -> None:
        """Contract 2.1: PCM16LE 16 kHz mono; odd trailing byte dropped, empty
        frame ignored; then the three consumers in the contract's order.

        This is also where the socket declares itself a microphone: the first
        frame that survives the two guards opens the STT session (Part A.2).

        **TASK 39 PART E: THE FIRST STATEMENT IS THE COUNTER, BEFORE EVERY
        GUARD.** Until this part nothing here counted anything, and the only
        ingest measurement available was the kernel's socket counters
        (`ss -tni`: 28.3 kB/s, `bench/39/gx10-1/partA/01-mic-ingest-rate.txt`).
        The subject of the counter is ARRIVAL ON THE WIRE, not acceptance by a
        consumer: a frame dropped because the session is closing, or because it
        is empty, is still audio that left the robot and reached this process.
        A `note` one guard lower would read zero for a muted body AND for a
        closing one, which is the difference the mute test turns on, so
        `tests/rules/test_mic_ingest.py` walks this method with `ast` and fails
        if the `note` call is not its first statement.
        """
        self.ingest.note(len(data))
        if self.closed or not data:
            self.ingest.note_dropped(len(data))
            return
        if len(data) % 2:
            data = data[:-1]
            self.ingest.note_dropped(1)
            if not data:
                return
        if not await self._ensure_stt():
            return
        # TASK 108: the committed utterance, kept so a second model can
        # re-read it. Only when the flag is on -- with it off nothing is
        # buffered, so a restart that does not name the flag costs no memory
        # and changes nothing. Bounded, and it records when the cap dropped
        # audio (see `second_pass.UtteranceBuffer`).
        if self.config.second_pass:
            self._second_pass_audio.add(data)
        pushed = False
        if self.stt is not None:
            try:
                for event in await self.stt.push(data):
                    await self._on_stt_event(event)
                pushed = True
            except Exception as exc:  # noqa: BLE001
                if not self._holds_his_turn():
                    self._push_failure_held = False
                    log.exception("voice: STT push failed")
                    await self.send_error(
                        protocol.ERROR_STREAM_BEGIN_FAILED, f"STT stream failed: {exc}"
                    )
                    return
                # BRIEF 800: HIS TURN IS OPEN (the VAD is open, a partial or a
                # commit is in flight) or HELD for its second listen, so the
                # error waits for its final: the frame is already in the second
                # listen's buffer (above), and the VAD below still hears it, so
                # the turn reaches its speech end and its commit fails over to
                # the second listen. The first frame after the turn's final
                # that still fails sends the error, as before.
                if not self._push_failure_held:
                    self._push_failure_held = True
                    log.warning(
                        "voice: STT push failed during his turn (%s); the error "
                        "waits for the turn's final, the second listen keeps the "
                        "audio", exc)
        if pushed:
            # Task 30 Part A: the bytes that reached the engine socket, which
            # is the quantity its 512 MiB cap measures. Counted on EVERY
            # frame, silence included, because the Pi's keepalive zeros fill
            # the cap at 32,000 B/s whether or not anyone is speaking -- that
            # is the fault, and a counter that only advanced on speech would
            # miss it exactly the way a turn-keyed reset does.
            self._stt_clock.note(len(data))
        # BRIEF 612: the VAD's model call is awaited off the loop; a reply's
        # audio goes on being forwarded while it runs.
        events = await self.endpointer.feed_audio_awaited(data)
        for event in events:
            if event.kind == "speech_end":
                # The end-of-speech anchor of `marks.py`: this frame's arrival
                # less the silence the VAD had to hear before it would call the
                # speech over (`turn_end.py:355-372` logs the same quantity on
                # the audio clock). Without VAD there is no such anchor and the
                # row falls back to `commit`, which is EOS plus the hold.
                self.marks["speech_end"] = time.monotonic() - float(
                    getattr(event, "silence_s", 0.0) or 0.0
                )
                # TASK 95 B.5: hand this mark's identity to whichever socket
                # answers it. The stamp is derived on the SAME clock pair the
                # row's `anchor_ts` uses, so the reply's key and this row's
                # anchor_ts are equal as strings.
                _se = self.marks["speech_end"]
                SPEECH_ENDS.note(
                    self.session_id,
                    marks_iso(time.time() - (time.monotonic() - _se)))
                # The run this barge was armed on is over; a later frame must
                # not be able to complete it.
                self._disarm_barge()
            elif event.kind == "speech_start":
                # TASK 297: WHERE THE SECOND PASS'S CLIP BEGINS. The buffer
                # has been fed every mic frame since the previous final --
                # the robot's own reply through the microphone, an empty
                # room, up to the 60 s cap -- and until this line nothing
                # bounded it on the left, so Granite was handed up to a
                # minute of non-speech in front of his sentence and wrote
                # the most common opening of its training data there
                # (results 297 section 3: a phantom head on 20 of 22 capped
                # clips against 7 of 314 under the cap). This is the mark
                # the gateway already had: the same event `turn_end._on_vad`
                # sets `_speech_start_at` from, one synchronous frame
                # earlier, so the clip's left bound and the endpointer's
                # idea of where the turn began are the same instant.
                # `mark_onset` ignores a second onset before the final, for
                # the reason `_speech_start_at` survives a pause that does
                # not finalise: a clip starting at the LAST onset would cut
                # his sentence at the first breath.
                if self.config.second_pass:
                    self._second_pass_audio.mark_onset()
                if self.config.barge_in:
                    # TASK 39 PART E. The trigger was `speech_start and
                    # self._speaking`, and `_speaking` is cleared when the
                    # GATEWAY sends `audio.end` -- up to 3 s before the
                    # listener stops hearing (task 39 Part D). The onset now
                    # ARMS the barge and `gates.decide_barge` decides it;
                    # `_arm_barge` has why.
                    self._arm_barge()
            elif event.kind == "turn_timeout":
                self._disarm_barge()
        if self._barge_armed_audio_s is not None:
            # The run has grown by this frame's worth of audio, so the gates
            # are asked again. Six pure predicates over one frozen object; a
            # microphone frame does not notice it.
            await self._maybe_barge()
        # Task 30 Part A, last in the frame and after the VAD has had it: the
        # session is replaced when the clock says so AND no turn is open, so
        # the swap lands in the silence between utterances -- where the fault
        # lives, and where nothing is buffered on the old socket to lose. A
        # rotation mid-utterance would drop the audio the old socket holds
        # and the `final` the commit is waiting for.
        if self._stt_clock.due() and not self.endpointer.turn_in_progress:
            await self._rotate_stt()

    def _holds_his_turn(self) -> bool:
        """BRIEF 800: is a turn of his open on this socket, or held for its
        second listen after its first listen was lost?"""
        return bool(self._holding_lost_turn or self.endpointer.turn_in_progress)

    def _attach_diarization(self, stream: Any) -> None:
        """Watch one STT socket's diarization state, and record what it is.

        Called on the first open and on every rotation. The state may already
        be settled when this runs (a build that does not ask settles at
        construction), so the current value is recorded here AND the callback
        is left in place for the answer that arrives milliseconds later.
        """
        try:
            stream.on_diarization = self._on_diarization
        except Exception:  # noqa: BLE001 - a stream without the field is a stub
            log.debug("voice: STT stream carries no diarization state", exc_info=True)
            return
        self._record_diarization(stream)

    async def _on_diarization(self, stream: Any) -> None:
        """The stream resolved or changed its state. One row per change."""
        self._record_diarization(stream)

    def _record_diarization(self, stream: Any) -> None:
        """Task 34 D.2's positive check: one `ledger` row per STT session.

        **Four states, not two**, each written with the session id, the
        socket, the `speaker_epoch`, the REASON and the count of silent
        utterances: `accepted`, `refused`, `not_asked`, `empty`. A session
        that did not get diarization says so in the ledger, because the
        symptom of a lost field -- `turns.speaker` going NULL -- is
        byte-identical to the state this store has been in for all 2,327 of
        its voice turns, and a silence that looks like the last six days is
        not a signal.

        `asked` is pending and is never written as a state. It resolves at
        close: `empty` when the only thing that ever happened on the socket
        was silence, `refused` when nothing happened at all (task 34 Part C's
        third fix, and `stt.DIAR_EMPTY` carries the whole argument).

            select json from ledger where source='gateway'
              and json_extract(json,'$.event')='stt_diarization'

        The dedupe key carries the empty count as well as the state, so the
        closing call writes one more row exactly when the socket heard silence
        after its state settled -- "accepted, and then three people said
        nothing" -- and writes nothing at all when it did not.
        """
        state = getattr(stream, "diarization", None)
        if state is None:
            return
        epoch = getattr(stream, "speaker_epoch", None)
        reason = str(getattr(stream, "diarization_reason", "") or "")
        empty = int(getattr(stream, "diarization_empty", 0) or 0)
        if state == DIAR_ASKED:
            return  # pending: nothing has happened yet to record
        if self._diar_written == (epoch, state, empty):
            return
        self._diar_written = (epoch, state, empty)
        if state in (DIAR_ACCEPTED, DIAR_EMPTY):
            log.info(
                "voice: STT diarization %s on epoch %s (%s; %d silent utterance(s))",
                state, epoch, reason, empty,
            )
        else:
            log.warning(
                "voice: STT diarization %s on epoch %s (%s) -- this socket's turns "
                "will have no speaker",
                state,
                epoch,
                reason,
            )
        if self.ledger is None:
            return
        try:
            #: BRIEF 917 (2): on the store's writer. This runs INSIDE the STT
            #: stream's read (`stt._read` -> `_on_message` -> ... -> here):
            #: its append held the loop 204 ms at 14:54:11Z 12-09.
            self._write_row(
                build_diarization_row(
                    state=state,
                    reason=reason,
                    session_id=self.session_id,
                    socket_id=self.socket_id,
                    speaker_epoch=epoch,
                    rotation=self._stt_rotations,
                    engine=str(getattr(self.stt_engine, "version", "") or ""),
                    now_wall=time.time(),
                    empty=empty,
                )
            )
        except Exception:  # noqa: BLE001 - the ledger never breaks a turn
            log.exception("voice: writing the stt_diarization row failed")

    def _close_diarization_record(self, stream: Any) -> None:
        """The socket is over: settle a pending record and write the final count.

        A socket that ended still pending resolves here, and **which way it
        resolves is task 34 Part C's third fix**: `empty` when every completed
        event it saw carried no words -- nobody spoke on it, so there is no
        word evidence either way and `refused` was a false alarm -- and
        `refused`, exactly as D.2 wrote it, when nothing happened on it at
        all. A socket whose state had already settled is re-recorded only if
        it heard silence since, which the dedupe key in `_record_diarization`
        decides.
        """
        state = getattr(stream, "diarization", None)
        if state is None:
            return
        if state == DIAR_ASKED:
            empty = int(getattr(stream, "diarization_empty", 0) or 0)
            try:
                if empty:
                    stream.diarization = DIAR_EMPTY
                    stream.diarization_reason = (
                        f"the STT socket closed with no answer to session.update "
                        f"and {empty} completed event(s) carrying no words at all: "
                        "nobody spoke on it, so there is no evidence either way"
                    )
                else:
                    stream.diarization = DIAR_REFUSED
                    stream.diarization_reason = (
                        "the STT socket closed with no answer to session.update and no "
                        "tagged word: no evidence that diarization was ever on"
                    )
            except Exception:  # noqa: BLE001 - a stub may not carry the fields
                return
        self._record_diarization(stream)

    def _note_heard(self, event: SttEvent) -> None:
        """Task 30 Part B.3's follow-up: the microphone's side of an abort.

        Every partial and every final, on the socket that transcribed it, into
        the process-wide `heard.HEARD` -- because the abort that the utterance
        may have caused is recorded in `turn/engine.py`, in another object,
        for a run this socket may never have seen. The registry keeps only the
        newest, so the cost is one dataclass per STT event and no growth.

        It asks the registry whether the robot was audible AT THIS INSTANT and
        stores the answer on the mark. That is the field reading 3 is counted
        from, and it cannot be recovered later: by the time the abort lands
        the gateway's own barge-in may already have cancelled the audio.
        """
        if event.kind not in ("partial", "final"):
            return
        self._heard_text = event.text or ""
        self._heard_final = event.kind == "final"
        HEARD.note_heard(
            self.session_id,
            text=event.text or "",
            final=event.kind == "final",
            socket_id=self.socket_id,
        )

    async def _on_stt_event(self, event: SttEvent) -> None:
        self._note_heard(event)
        if event.kind == "partial":
            if not self.endpointer.committing:
                self.marks.setdefault("first_partial", time.monotonic())
                #: BRIEF 746 (2): where the clip may reach back to when the
                #: VAD opens late on words this partial already carries.
                self._second_pass_audio.note_partial()
            self.endpointer.note_partial(event.text)
            await self.send(protocol.partial(event.text))
            # BRIEF 751: the stable partial may start his turn's lookups.
            heard = getattr(self.engine, "partial_heard", None)
            if callable(heard) and not self.endpointer.committing:
                heard(self.session_id, event.text or "")
            # Rules 4's partial leg: "a partial with content is Scribe saying
            # 'I recognised a word' ... ~300-400 ms sooner" than the final, and
            # the trust-word gate is the one that needs the words. Asking here
            # as well as on the audio frame is what lets a 3+-word partial skip
            # the speech-run gate, which is rules 4's own rule.
            if self._barge_armed_audio_s is not None:
                await self._maybe_barge()
            # BRIEF 388, THE PARTIAL LEG: his words, on a turn no onset has
            # barged for -- never armed (case a), armed against a silent robot
            # and spent (case b), or spent on the turn before (case c).
            if not self._turn_barged:
                await self._maybe_barge_on_words(
                    TRIGGER_PARTIAL, event.text or "", final=False)
        elif event.kind == "final":
            self._note_engine_final(event)

    def _note_engine_final(self, event: SttEvent) -> None:
        """The engine's final, and the only place the turn's tags are taken.

        Task 34 D.2: the speaker ids live on the words of this one event and
        nowhere else. They are held until the endpointer emits ITS final --
        one per turn, immediately after -- and consumed there, so a turn that
        ends on the watchdog with no engine final carries no tags rather than
        the previous turn's.
        """
        # TASK 95 PART C: the ENGINE's final, which is where the words land
        # and is earlier than the endpointer's `final`. `setdefault`, because
        # an engine may emit more than one final in a turn and the leg starts
        # at the first.
        self.marks.setdefault("stt_final", time.monotonic())
        self._turn_words = tuple(event.words or ())
        self._turn_epoch = event.speaker_epoch
        self.endpointer.note_engine_final(event.text)

    # ------------------------------------------------------ client control

    async def on_json(self, frame: Any) -> None:
        """Contract 4: dispatch on `type`; anything else is ignored silently."""
        if self.closed or not isinstance(frame, dict):
            return
        kind = frame.get("type")
        if kind == "commit":
            self.endpointer.client_commit()
        elif kind == "tts":
            await self.on_tts(frame)
        elif kind == "tts_cancel":
            await self._cancel_tts(notify=True)
            self._finish_turn("tts_cancel")
        # `configure` and `cancel` (contract 4.4) are accepted and dropped:
        # the relay forwarded them to the STT engine and no engine in the repo
        # handled them; this runtime has no such control channel at all.

    async def on_tts(self, frame: dict[str, Any]) -> None:
        """Contract 4.2, plus the word-boundary hold of rules 7.

        Contract v1.1: `driven: true` is not a clause, it is an attachment.

        **The `note_tts` is first, and that ordering is `on_binary`'s.** It is
        the only thing on the wire that says what this socket IS: the Pi's
        per-reply socket carries a `tts` and no audio, its microphone carries
        audio and no `tts`, and the two are identical at the handshake. The
        periodic prefix warm's "a voice session is open" guard is the reader
        (`IngestRegistry.open_mics`), and a `note_tts` one guard lower would
        leave a refused or malformed request looking like a microphone.
        """
        self.ingest.note_tts()
        # **The driven branch is FIRST, and that ordering is Part F.2.**
        # `driven: true` is not a clause, it is the start of a new reply, so a
        # flag that belongs to the LAST reply must not answer for it. Before
        # this, `_tts_failed` was tested here at the very first line, above the
        # dispatch: one failed lazy connect dropped every later driven request
        # on the socket before it was even looked at -- no `error`, no row, no
        # log -- and on the shell's one lifetime socket that is the rest of the
        # conversation. Clearing the flag in `_begin_reply` alone would not
        # have been enough: `_begin_reply` runs inside `attach_driven`, which
        # this line returned above.
        if frame.get("driven"):
            await self.attach_driven()
            return
        if self._driven_unavailable:
            # Contract 10.4's last row, kept WHOLE: "every later `tts` on that
            # socket is dropped" -- the clause frames of a client that fell
            # back to v1 chunking included. Part F.2 narrows ambiguity 8 to the
            # TTS backend and deliberately narrows nothing else: this brain
            # answered `tts_unavailable` once, and re-deciding what a socket it
            # already refused may do is a second change with its own client to
            # think about. `tests/contract/test_voice_protocol_v1.py:
            # test_a_driven_request_with_no_run_watcher_is_tts_unavailable`
            # passes unchanged, which is the proof that it stayed still.
            return
        if self._tts_failed:
            # The REST OF THIS REPLY, dropped: the engine that refused the
            # first clause will refuse the second, and the client is owed one
            # `error` per reply rather than one per clause. A v1 socket is one
            # reply (contract 2.3), so for it this reads exactly as ambiguity 8
            # always did.
            return
        text = str(frame.get("text") or "")
        flush = bool(frame.get("flush", False))
        instruct = frame.get("instructions") or None
        # Task 26: strip the reasoning parser's leaked `</think>` on the
        # ACCUMULATED buffer and BEFORE the cut -- a split tag is only whole
        # here, and a tag left in perturbs the first cut's word count.
        release, self._hold = safe_release(
            strip_reasoning_tags(self._hold + text), flush
        )
        if not release.strip():
            return
        # Contract 4.2: the Pi cut this one, not us -- `client` (task 31).
        await self._enqueue(release, instruct, EMIT_CLIENT)

    async def _enqueue(
        self,
        text: str,
        instruct: str | None,
        emit_reason: str = EMIT_CLIENT,
        span: tuple[int, int] = (0, 0),
    ) -> None:
        pause = pause_ms_for(text)
        shaped = shape_text(text)
        if not shaped:
            # Contract ambiguity 10: a clause that synthesises to nothing
            # emits no `audio.*` at all.
            return
        # TASK 39 PART E, the echo check's second vote. Rules 4: the Pi's check
        # asked whether the heard text was a substring of "the normalized
        # current TTS text" and whether "last TTS text addition is under
        # `ECHO_FRESHNESS_S` old". This is that text and that instant, taken
        # where the clause is handed over -- the last point at which the
        # gateway knows what it is about to say. SHAPED, not raw: the shaped
        # form is what the engine speaks, so it is what the microphone can
        # hear coming back.
        self._tts_text = f"{self._tts_text} {shaped}".strip()
        self._tts_text_at = time.monotonic()
        # BRIEF 389: and clause by clause, for the short echo's window.
        self._tts_clauses.append((self._tts_text_at, shaped))
        self._tts_clauses = [
            c for c in self._tts_clauses
            if self._tts_text_at - c[0] <= SHORT_ECHO_WINDOW_S]
        if self._worker is None:
            if not await self._open_tts():
                return
            self._start_worker()
        self._queue.put_nowait(_TtsItem(shaped, instruct, pause, emit_reason, span))
        # TASK 75 PART B.2: the rising edge of `_speech_pending`, taken here
        # because this is the ONE place text enters the queue -- before the
        # first engine request, so the gist yields for the whole synthesis and
        # not merely for the part of it that has already made a sound.
        self._note_speaking(True, SPEAKING_REASON_ENQUEUE)

    async def speak_fixed(self, text: str) -> bool:
        """BRIEF 423: one fixed line, outside any reply. True if it went out.

        `audio.start`, the PCM in 20 ms frames, `audio.end`, and nothing of
        the reply's bookkeeping: no queue, no floor, no outcome, no marks, no
        `SpeechProgress` -- the line is not a turn and is in no history. The
        echo text is the one thing kept, so the microphone does not take the
        robot's own words for his. Refused while a reply is in progress.
        """
        if self.closed or self._reply_in_progress() or self._utterance_open:
            return False
        shaped = shape_text(text)
        if not shaped:
            return False
        self._tts_text = f"{self._tts_text} {shaped}".strip()
        self._tts_text_at = time.monotonic()
        self._tts_clauses.append((self._tts_text_at, shaped))
        rate = int(getattr(self.tts_engine, "sample_rate", 0) or protocol.TTS_SAMPLE_RATE)
        size = rate * 2 * protocol.TTS_FRAME_MS // 1000
        started = False
        try:
            async for pcm in self.tts_engine.stream(shaped, None):
                if self.closed:
                    return False
                if not started:
                    started = True
                    await self.send(protocol.audio_start(rate))
                for start in range(0, len(pcm), size):
                    await self._send_bytes(pcm[start : start + size])
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # noqa: BLE001 - the line is best effort
            log.warning("voice: the fixed line was not spoken (%s)", exc)
        if started:
            await self.send(protocol.audio_end())
        return started

    # ------------------------------------------------------ driven speech

    async def attach_driven(self) -> None:
        """Contract v1.1: this socket becomes the run's speech output.

        **One reply at a time, not one reply per socket** (task 39 Part F.1,
        contract 10.1 as amended 2026-09-15). A driven request that arrives
        while this socket's reply is still in progress is ignored, exactly as
        before -- a repeat would replay the unspoken text it is already
        speaking, and `ClauseCutter` reset mid-reply would drop what it holds.
        A driven request that arrives after the reply's terminal attaches the
        socket to the NEXT run: every per-reply flag is cleared together
        (`_begin_reply`), the floor is asked again, and the observer hands over
        the new run's unspoken text.

        That second case is body protocol v2's shell, which keeps one duplex
        socket for its whole lifetime and sends one driven `tts` per reply
        (`begin_speech`, on the first `assistant_delta` of a run). The Pi's
        old per-reply socket is the special case of it that stops after one --
        it attaches once and closes, and nothing on that path changed.

        The failure is the contract's, not a new code: a brain with no run
        watcher cannot speak a run it did not submit, which is the same thing
        to the client as a TTS path that will never produce audio, so it is
        `tts_unavailable` and it is sticky -- under `_driven_unavailable`,
        which is its own flag as of Part F.2. **The TTS BACKEND failing is not
        that and no longer shares its flag**: the engine is a systemd unit on
        this box that the console can restart mid-conversation, so a reply that
        could not be synthesised is one reply, and the next one asks again.
        """
        if self._driven_unavailable:
            # Contract 10.4, unchanged: one `tts_unavailable` and every later
            # driven request on this socket refused, silently. The fact is the
            # build's and cannot become true again between two replies, so
            # re-answering it per reply would be noise with no new information
            # in it. Part F.2 moved this OFF `_tts_failed`, which now means
            # only "the reply that just ended could not be synthesised".
            return
        if self.driven and self._reply_in_progress():
            return
        # **The last reply's row is already written when we get here**, and
        # nothing here writes it. `_maybe_finish_turn` writes it at `audio.end`
        # and every cancel path writes it at `audio.cancelled`, both BEFORE the
        # terminal that lets this guard through. The one ordering that could
        # arrive in between is `_end_audio` awaiting `_leave_floor` between
        # setting the terminal and `_finish_turn` -- and that await only
        # suspends when another socket is queued behind this one, which is the
        # multi-socket topology, where the socket that just finished is closing
        # rather than attaching again. Writing the row defensively here is what
        # NOT to do: on body protocol v2 this socket is the microphone as well,
        # so `marks` between replies holds the user's turn, and a row written
        # here would be that turn's marks under the last reply's name.

        if self._observer is None:
            self._driven_unavailable = True
            log.warning("voice: a driven `tts` arrived but this brain has no run watcher")
            await self.send_error(
                protocol.ERROR_TTS_UNAVAILABLE, "driven speech is not enabled on this brain"
            )
            return
        if not await self._open_tts():
            return
        self.driven = True
        # Before the admission, which is what sets `_queued` for this reply.
        self._begin_reply()
        # **Task 30 Part C item 1: admission.** This is the path the brain
        # speaks on, and it is the only place a reply's speech can begin, so
        # it is the only place the question "is another reply speaking on this
        # session?" has to be asked. Before this, it was never asked: both
        # sockets attached, both claimed their own TTS connection and clause
        # queue, and both streamed into the one engine until they starved --
        # twice on 2026-09-11 the same reply went out in full from two sockets
        # ~4 s apart (results 28 Part G, class 2).
        admission = FLOOR.admit(self.session_id, self)
        if admission.promoted is not None and admission.promoted is not self:
            # The previous holder had died without releasing. Its queue moves
            # up before this socket takes its own place behind it.
            await admission.promoted.take_floor()
        if admission.evicted is not None:
            # The bound: two wait, and a third replaces the second.
            await admission.evicted.drop_speech(
                why.DROP_QUEUE_REPLACED, role=ROLE_QUEUED, queue_depth=admission.depth
            )
        self._queued = admission.queued
        now = time.monotonic()
        progress = self._session_progress()
        if not self._queued:
            if self._observer is not None:
                # Part D: last speaker wins. This socket is the reply's audio,
                # so it is the one whose emitted-minus-spoken the decode paces
                # on. A QUEUED socket takes neither: the reply being heard is
                # the one whose pace matters, and resetting the session's
                # buffer under it would credit its spoken characters to a reply
                # nobody has heard a word of.
                self._observer.claim(self)
            if progress is not None:
                progress.reset()
            self.marks.setdefault("floor", now)
        else:
            self.marks.setdefault("queued", now)
            log.info(
                "voice: socket %s waits behind the reply speaking on %s (%d queued)",
                self.socket_id, self.session_id, admission.depth,
            )
        self.marks.setdefault("attach", now)
        # TASK 44: from here this socket can date a tag against its own audio,
        # so the emotion tap has somewhere to hand one. Registered at the
        # ATTACH and not at the first PCM: the tap sees a delta before this
        # socket does (`anchors.py`, "ordering"), and the reply's very first
        # tag is often at offset 0.
        # The run this socket is about to speak is the session's current one
        # (`_turn_run_id` is bound at its first text, which has not arrived
        # yet), so the registry hands over everything it held for it: the tags
        # offered BEFORE this request existed, which on 2026-09-18 was every
        # tag of reply 1 and the offset-0 tag of every reply after it.
        ANCHORS.attach(
            self.session_id,
            self._offer_anchor,
            run_id=self._observer.run_id if self._observer is not None else None,
            release=self._release_anchors,
        )
        if self._worker is None:
            self._start_worker()
        log.info(
            "voice: socket %s attached as driven speech (reply %d on this socket)",
            self.socket_id, self._driven_replies,
        )
        # The observer hands over the run's unspoken text, and its terminal
        # when the run already finished, before this returns.
        await self._observer.attach(self)

    def _begin_reply(self) -> None:
        """**A new reply starts on this driven socket.** The one reset.

        Task 39 Part F.1. Every flag in `DRIVEN_REPLY_STATE` goes back to its
        opening value here and nowhere else, by iterating that dict rather than
        by a run of assignments: the failure this exists to make impossible is
        a reset that forgets one of them, which is how a socket carries the
        last reply's ending into the next one and speaks nothing.

        The cutter and the emotion span are rebuilt rather than cleared,
        because a cutter is configured (`_first_cut_min_chars(driven=True)`,
        which a `drive=1` socket resolves differently) and a fresh one is the
        only way to be sure it holds nothing.

        Called on EVERY accepted driven attach, the first included, so the
        first reply and the fourth start from the same state by construction.
        """
        for name, value in DRIVEN_REPLY_STATE.items():
            setattr(self, name, value)
        self._driven_replies += 1
        # BRIEF 663: `presynth.reply_cutter` builds the pre-attach clause 0's
        # cutter from these same four values, through this class's resolver,
        # so a socket that attaches late cuts where that clause was cut.
        self._cutter = self._new_cutter(driven=True)
        self._span = felt_mood.reply_span()

    def _reply_in_progress(self) -> bool:
        """**Is a reply still in flight on this socket?** One predicate.

        The floor's liveness probe and the attach guard ask the same question
        and must not drift -- a socket that looks forever busy wedges the floor,
        one that looks free while it is speaking breaks the queue, and a second
        driven request accepted mid-reply would reset the cutter under it. So
        they read one method.

        A reply is in flight until its terminal has gone out, and an open
        `audio.start` overrides the flag: `_driven_done` with an utterance
        still open is a state no path produces (`_end_audio` closes the
        utterance first), and if one ever does, the reply that is making a
        sound is the one that counts.

        Reads two attributes and returns. `holds_floor` calls it with the
        floor's lock held, so it must not block and must not await -- the rule
        every probe in this gateway keeps.
        """
        return not (self._driven_done and not self._utterance_open)

    def _note_late_text(self, text: str) -> None:
        """Text for a reply that has already ended. **Say so, once.**

        This is the line that was missing on 2026-09-15: `on_run_text` returned
        on `_driven_done` with no log, no `error` frame and no row, so three
        replies were discarded and the only trace was `decode_pacing` waiting
        out its 4 s cap for an `audio_sent` that could never come. After Part
        F.1 the ordinary path re-attaches instead, and anything still reaching
        here is a real fault -- so it is loud, and once per reply rather than
        once per delta.
        """
        if self._late_text_logged:
            return
        self._late_text_logged = True
        log.warning(
            "voice: socket %s was handed %d chars after its reply ended; "
            "they are not spoken (run %s)",
            self.socket_id, len(text or ""), self._speech_run_id() or "?",
        )

    async def on_run_text(self, text: str) -> None:
        """`driven.SpeechSink`: more of the reply. Same path as drive mode.

        **The run id is taken once, from the first text this socket speaks,
        and never again** (task 10 Part D addendum). It used to be re-read
        from the observer on every delta, and the observer's run id is the
        *session's current* run: the Pi opens one socket per reply and the
        socket for reply *n* is still draining its audio when run *n+1* is
        acked, so both `turn_marks` rows ended up stamped with run *n+1* and
        the join from a row to its run was lost
        (`bench/10/runs/c3-continuous/NOTES.md`, the split utterance;
        `r4f5cf208b192` and `r6e7fe784f159`). A driven socket speaks one reply
        AT A TIME (task 39 Part F.1), so text belonging to any other run is not
        this socket's to speak on this attachment; the next driven request
        starts the next reply and takes its run id then.
        """
        if self._driven_done:
            # The reply is over and this socket has not been attached to
            # another. Normally unreachable -- every terminal path detaches the
            # socket from the observer -- so it is logged rather than dropped
            # in silence (task 39 Part F.1, and the whole of the fault).
            self._note_late_text(text)
            return
        run_id = self._observer.run_id if self._observer else None
        if self._turn_run_id is None:
            self._turn_run_id = run_id
        elif run_id != self._turn_run_id:
            return
        # BRIEF 662: the ENGINE's first delta, as the observer saw it come
        # off the hub -- the run's STREAMING instant -- and not this call,
        # which is the attach for every delta that arrived before the Pi's
        # driven request did (245-445 ms on 2026-11-27's eight turns). The
        # attach has its own mark.
        seen = getattr(self._observer, "first_delta_at", None)
        self.marks.setdefault(
            "first_delta", seen if isinstance(seen, float) else time.monotonic()
        )
        if self._queued:
            # Part C item 1: "its text accumulates". Not cut, not synthesised,
            # not counted as emitted -- the session's `SpeechProgress` belongs
            # to the reply that is being heard until this one takes the floor.
            self._held_text += text or ""
            return
        await self._on_delta(text)

    async def on_run_end(self, state: str) -> None:
        """`driven.SpeechSink`: the run's one terminal frame.

        The terminal of a *different* run does not end this socket's reply,
        for the same reason its deltas are not spoken here: this socket is
        speaking the run it took, and its own terminal has either arrived
        already or is still coming.
        """
        if self._driven_done:
            return
        run_id = self._observer.run_id if self._observer else None
        if self._turn_run_id is not None and run_id != self._turn_run_id:
            return
        if self._queued:
            if state in ("aborted", "error"):
                # Waiting for a floor to say something this run is never going
                # to produce. It leaves the queue now rather than taking the
                # floor in order to end on it, which would make the reply
                # behind it wait on a reply that does not exist.
                await self._drop_queued(why.DROP_RUN_TERMINAL)
            else:
                self._held_terminal = state
            return
        await self._on_terminal(state)

    # ------------------------------------------------- one voice at a time

    def holds_floor(self) -> bool:
        """`floor.Speaker`: is this socket still a reply in progress?

        The brief's own test, verbatim: "a socket attached and not yet at its
        terminal, or a `speech_outcome` unwritten". Those are two readings of
        one fact and this is the first, taken where it is knowable without a
        lookup: `_driven_done` is set by the two paths that terminate a driven
        reply (`_end_audio`'s `audio.end` and `_cancel_tts`'s
        `audio.cancelled`), which are the same two paths that write the
        outcome, so "not yet at its terminal" and "the outcome is unwritten"
        cannot disagree.

        **Task 39 Part F.1: "its terminal" is the REPLY's, not the socket's.**
        The four states a socket now passes through, and the answer to each:
        attached with nothing said yet -> True (it is about to speak, and the
        floor is its); speaking -> True; between two replies on one socket ->
        **False**, and that is the point -- it released the floor at
        `audio.end` and takes it again at the next attach, so a socket sitting
        idle between replies can neither mute the session nor be taken for a
        speaker; closed -> False. The expression is unchanged; what changed is
        that a socket may leave the third state and come back.

        Reads three attributes and returns. It is called with the floor's lock
        held, so it must not block and must not await -- the rule every probe
        in this gateway keeps (`heard.HeardRegistry`, `SpeechProgress.set_flush`).
        """
        if self.closed or not self.driven:
            return False
        return self._reply_in_progress()

    async def take_floor(self) -> None:
        """`floor.Speaker`: **the reply ahead has sent its last audio.**

        Part C item 1's "it starts when the current run's last audio is sent".
        The held text goes through `_on_delta` WHOLE, which is the same call
        `RunObserver.attach` makes with a run's unspoken tail, so this reply is
        cut exactly as it would have been had it never waited; then its
        terminal, if it arrived while it waited.
        """
        if self.closed or self._driven_done or not self._queued:
            return
        self._queued = False
        self.marks.setdefault("floor", time.monotonic())
        if self._observer is not None:
            self._observer.claim(self)
        progress = self._progress_if_speaker()
        if progress is not None:
            # One turn, one buffer (Part D). The reply that just finished owns
            # the counters until here; from here they are this reply's.
            progress.reset()
        log.info("voice: socket %s takes the floor on %s", self.socket_id, self.session_id)
        text, self._held_text = self._held_text, ""
        if text:
            await self._on_delta(text)
        state, self._held_terminal = self._held_terminal, None
        if state is not None:
            await self._on_terminal(state)

    async def drop_speech(
        self,
        why_: str,
        *,
        role: str = ROLE_QUEUED,
        barge_run_id: str | None = None,
        queue_depth: int = 0,
        gate: dict[str, Any] | None = None,
    ) -> None:
        """`floor.Speaker`: **this reply will not be spoken.** Part C item 2.

        Two shapes, because the two replies are in different states and the
        record has to say so.

        `ROLE_SPEAKING` is the reply a barge-in interrupted: it goes out
        through **the existing cancel path** -- `_cancel_tts`, `audio.cancelled`,
        the clause in flight cancelled, the queue drained -- and the recorder
        classifies it exactly as it classifies every other interrupted reply.
        It is `cancelled` when nothing of it had been heard and `cut` when some
        of it had, which is the distinction task 21 Part B put there and which
        this task does not touch.

        `ROLE_QUEUED` is a reply that never made a sound: it is marked
        `cancelled` outright (`RECORDER.note_cancelled`, and not the
        classifier, which reads the session's shared counters), it is handed
        the one `audio.end` the Pi's single `tts` request bought -- without it
        the Pi waits out its 3 s idle backstop before it will speak again
        (`cortex_client.py:535-542`) -- and it detaches.

        Both write one `speech_dropped` ledger row naming the cause --
        `barge` for item 2's, `queue_replaced` for the bound's.
        """
        if not self._reply_in_progress():
            return  # this reply already terminated; a drop is not a second ending
        run_id = self._speech_run_id()
        # Taken BEFORE the cancel, which clears the holds the cutter is keeping.
        unspoken = len(self._held_text) + len(self._cutter.buffer)
        spoke = self._pcm_bytes > 0
        queued_at = self.marks.get("queued")
        speaking = role == ROLE_SPEAKING
        if not speaking:
            # First, so that the owed `audio.end` below cannot be classified as
            # a reply that finished (ruling 2: the mark stands once written).
            RECORDER.note_cancelled(self._observer, run_id=run_id, why=why_)
        self._write_dropped(
            why_,
            role=role,
            run_id=run_id,
            barge_run_id=barge_run_id,
            queue_depth=queue_depth,
            queued_ms=None if queued_at is None else (time.monotonic() - queued_at) * 1000.0,
            unspoken_chars=unspoken,
            spoke=spoke,
            # TASK 39 PART E: the gate rows task 30 already writes now carry
            # the new reasons. `gate` is the deciding gate, whether the barge
            # fired, which signal said the robot was audible, and every gate
            # that also voted to suppress -- so "was this barge deliberate",
            # which these rows exist to answer, can be answered from the rule
            # that made it rather than inferred from the twelve `listening`
            # fields beside it. None when the barge came from the body's own
            # `chat.abort`, which is how the deployed Pi delivers one.
            gate=gate,
        )
        self._queued = False
        self._held_text = ""
        self._held_terminal = None
        if speaking:
            await self._cancel_tts(notify=True, reason=why_)
            self._finish_turn(why_)
            return
        await self._end_audio(force=True)
        if self._observer is not None:
            self._observer.detach(self)
        self._finish_turn(why_)

    async def _drop_queued(self, why_: str) -> None:
        """Leave the queue on this socket's own account, and record it."""
        FLOOR.drop(self.session_id, self)
        await self.drop_speech(why_, role=ROLE_QUEUED, queue_depth=FLOOR.depth(self.session_id))

    async def _leave_floor(self) -> None:
        """Give the floor up and start whatever was waiting behind it.

        Called from the two ends of a driven reply -- `_end_audio`, after the
        last PCM frame and the frame that says so, and `_cancel_tts`, which is
        every other way a reply stops -- so "the current run's last audio is
        sent" is measured where it happens and nowhere else.
        """
        if not self.driven:
            # Only the driven attach is an admission (Part C item 1), so only a
            # driven socket can be holding the floor. A `drive=1` socket sends
            # `audio.end` once per CLAUSE and must not release anything.
            return
        nxt = FLOOR.release(self.session_id, self)
        if nxt is not None:
            await nxt.take_floor()

    def _barge_stamps(self) -> dict[str, Any]:
        """TASK 93 PART C: the two stamps and the span between them, or `{}`.

        Empty on every row this gateway did not decide -- an uninterrupted
        reply, a queue-replaced drop, and above all the Pi's own barge, which
        arrives as `chat.abort` and whose decision was taken on the other box.
        Absent rather than null: a null would read as "the gateway decided and
        did not say when", which is a different and untrue claim.

        `barge_decide_to_sent_ms` is measured, not differenced. See the fields.
        """
        if self._barge_decided_ts is None and self._barge_sent_ts is None:
            return {}
        gap = None
        if self._barge_decided_at is not None and self._barge_sent_at is not None:
            gap = round((self._barge_sent_at - self._barge_decided_at) * 1000.0, 3)
        return {
            "barge_decided_ts": self._barge_decided_ts,
            "barge_sent_ts": self._barge_sent_ts,
            "barge_decide_to_sent_ms": gap,
        }

    def _write_dropped(
        self,
        why_: str,
        *,
        role: str,
        run_id: str | None,
        barge_run_id: str | None,
        queue_depth: int,
        queued_ms: float | None,
        unspoken_chars: int,
        spoke: bool,
        gate: dict[str, Any] | None = None,
        tts_failures: int | None = None,
    ) -> None:
        """One `speech_dropped` row. Never raises: the ledger never breaks a turn.

        **THE `run_id` GUARD, STATED RATHER THAN PAPERED OVER (task 111 D.4).**
        A row with no run on it is unjoinable -- every reader of
        `speech_dropped` reaches `runs`, `tts_trace` and `turns` on that column
        -- so this returns instead of writing a null. `_speech_run_id()` is the
        resolver every caller uses and its LAST resort is the observer's own
        run (its last line), so the guard bites only on a socket that has no run
        bound anywhere and no run watcher either: a v1 client sending clause
        text outside any run. The shell is not that client, and the driven path
        cannot be (`attach_driven` refuses without an observer before it ever
        reaches here). When it does bite it says so in the log rather than
        counting silently, because a row that silently did not happen is the
        fault this part exists to fix.
        """
        if self.ledger is None:
            return
        if not run_id:
            log.warning(
                "voice: a %s drop on socket %s had no run bound; no row written",
                why_, self.socket_id,
            )
            return
        try:
            self.ledger(
                why.build_dropped_speech_row(
                    why=why_,
                    role=role,
                    run_id=run_id,
                    session_id=self.session_id,
                    socket_id=self.socket_id,
                    client_msg_id=self._client_msg_id,
                    barge_run_id=barge_run_id,
                    queue_depth=queue_depth,
                    queued_ms=queued_ms,
                    unspoken_chars=unspoken_chars,
                    spoke=spoke,
                    # The same twelve fields `run_aborted` carries, so the two
                    # rows answer "was this barge deliberate" in one query.
                    listening=HEARD.snapshot(self.session_id),
                    gate=gate,
                    # TASK 111 D.4: present only on a `tts_unavailable` drop.
                    tts_failures=tts_failures,
                    # TASK 93 PART C. Beside `gate`, for the reason `gate` is
                    # beside `why`: `why` says what happened to the speech,
                    # `gate` says what decided it, and these say WHEN -- on
                    # this box's clock, so the span to the Pi's `cancelled`
                    # `speaker_report` row is computable from the store.
                    stamps=self._barge_stamps(),
                )
            )
        except Exception:  # noqa: BLE001 - the ledger never breaks a turn
            log.exception("voice: writing the speech_dropped row failed")

    async def _open_tts(self) -> bool:
        """The lazy first use. **One failure ends one reply** (Part F.2).

        Contract ambiguity 8 said this failure was sticky for the socket's
        life. That was true of the code and harmless in service, because the
        client of the day opened a socket per reply: a muted socket was a muted
        reply. The shell keeps one socket for its whole lifetime, so the same
        stickiness mutes the session until the app restarts -- and the thing it
        mutes over is `tts-qwen3-vc.service`, a unit an operator restarts from
        the console (`ROBOT_ACTIONS`) in the middle of a conversation. The flag
        would have outlived the outage that set it.

        **AND THERE IS DELIBERATELY NO CONSECUTIVE-FAILURE BOUND.** A bound of
        N is this same fault at N instead of 1: the robot goes silent for good
        on the N+1th reply and only an app restart brings it back, which is
        exactly what Part F.2 exists to stop. What makes that safe to leave
        unbounded is that this is not a retry loop -- nothing here re-tries
        anything. One health check is made per REPLY, and a reply exists only
        because a person spoke, so the rate is the conversation's and the work
        is one request against a service on this same box. `_tts_failures` is
        the count, kept so the log can tell one hiccup from an engine that is
        gone. It decides nothing -- and since task 111 D.4 it is no longer
        read by log lines alone: it rides the `speech_dropped` row this method
        writes on the way out, which is the durable sink it did not have.
        """
        health = getattr(self.tts_engine, "health", None)
        if health is None:
            return True
        try:
            await health()
        except Exception as exc:  # noqa: BLE001
            self._tts_failed = True
            self._tts_failures += 1
            # BRIEF 834: `health()` already sent a request dropped before any
            # response byte again once on a fresh connection; when it did, the
            # line says so. The prefix up to "(" is unchanged, so a grep for
            # "TTS engine not reachable (" still counts both forms.
            log.warning(
                "voice: TTS engine not reachable (%s)%s; this reply is not spoken "
                "(consecutive failures on socket %s: %d)",
                exc,
                " after one retry on a fresh connection"
                if getattr(exc, "retried", False) else "",
                self.socket_id, self._tts_failures,
            )
            await self.send_error(protocol.ERROR_TTS_UNAVAILABLE, "TTS engine not reachable")
            # TASK 111 D.4: **THE DURABLE HALF.** Until this line the whole
            # record of a reply that could not be spoken was `_tts_failed` and
            # `_tts_failures` -- per-socket fields read by the two log lines in
            # this method and by nothing else, on an object `/health` cannot
            # reach -- so "how often has the robot been unable to speak" was not
            # a query. The client is served first (the `error` frame above), then
            # the row. After the send and not before, like every other row this
            # class writes.
            #
            # `role` is `ROLE_SPEAKING`: this is the reply itself, not one
            # waiting behind another. `spoke` is False because the connect
            # failed before a byte of THIS reply could be synthesised -- not an
            # inference from `_pcm_bytes`, which on the driven path still holds
            # the previous reply's count until `_begin_reply` runs, three lines
            # after this returns. `queued_ms` is None for the same reason it is
            # None on the speaking role: this reply never waited its turn.
            self._write_dropped(
                why.DROP_TTS_UNAVAILABLE,
                role=ROLE_SPEAKING,
                run_id=self._speech_run_id(),
                barge_run_id=None,
                queue_depth=FLOOR.depth(self.session_id),
                queued_ms=None,
                unspoken_chars=len(self._held_text) + len(self._cutter.buffer),
                spoke=False,
                tts_failures=self._tts_failures,
            )
            # BRIEF 511: and the reply that will not be spoken is told to the
            # gate (`SpeakingWriter.note_unspoken` -> `Brain._bind_speech_edges`),
            # so a "mute yourself" whose acknowledgement this was still mutes.
            writer = getattr(self, "_speaking_state", None)
            if writer is not None and hasattr(writer, "note_unspoken"):
                writer.note_unspoken(why.DROP_TTS_UNAVAILABLE,
                                     session_id=self.session_id,
                                     run_id=self._speech_run_id())
            return False
        if self._tts_failures:
            log.info(
                "voice: TTS engine reachable again on socket %s after %d failed repl%s",
                self.socket_id, self._tts_failures,
                "y" if self._tts_failures == 1 else "ies",
            )
            self._tts_failures = 0
        return True

    # ----------------------------------------------------------- the queue

    def _start_worker(self) -> None:
        """Spawn this socket's speech worker. One worker, taken once.

        Both spawn sites (`_enqueue` and `attach_driven`) guard on `_worker is
        None` before calling, and this guards again: the two can race on a
        socket that is attached while its first clause is being cut.

        TASK 84 removed the branch that used to stand here. Task 71 put a
        second pipeline behind it -- a producer running a clause ahead of a
        sender, chosen by `BRAIN_CLAUSE_LOOKAHEAD` -- and results 78 Part C
        closed it: the speech engine holds one graph set per process, so a
        second synthesis cannot overlap the first and running ahead buys
        nothing. `_run_queue` is what was always underneath, and is now the
        only thing here.
        """
        if self._worker is not None:
            return
        self._worker = self._spawn(self._run_queue(), "voice:tts")

    def _note_speaking(self, busy: bool, reason: str) -> None:
        """Publish `_speech_pending`'s value for the other process. Task 75 B.2.

        Called at the three edges the session already owns -- the clause handed
        to the worker, the reply drained, the reply cancelled -- and nowhere
        else. It does NOT recompute the predicate: a second reading of "is the
        robot speaking" is the two-spellings fault CLAUDE.md names, and the
        falling edge is taken where `_maybe_finish_turn` has already decided
        the reply is over.

        Never raises and never awaits: `SpeakingWriter.note` swallows, and the
        store write under it is synchronous, the same bargain `body/telemetry`
        makes from this loop on every pose frame.
        """
        writer = getattr(self, "_speaking_state", None)
        if writer is None:
            return
        try:
            writer.note(busy, reason, session_id=self.session_id,
                        run_id=self._speech_run_id())
        except Exception:  # noqa: BLE001 - the record never breaks a reply
            log.exception("voice: noting the speaking state failed")

    def _speech_pending(self) -> bool:
        """Is any of this reply's speech still anywhere in the pipeline?

        **One predicate, one reader and one writer.** `_maybe_finish_turn`
        asks it and so does every drain helper in `tests/`, and each of those
        used to spell it out as `_current is None and _queue.empty()`. Task 71
        added audio that outlived the task that made it, so the spelled-out
        version read half the state and passed for ever (CLAUDE.md, task 34's
        `pcm_sec`); task 84 removed that audio again and the two terms are the
        whole pipeline once more. The question stays a method, because a
        predicate with nine callers is the one thing that must not be spelled
        two ways the next time the pipeline grows a part.
        """
        return self._current is not None or not self._queue.empty()

    async def _run_queue(self) -> None:
        """One clause at a time, in order. Only `tts_cancel` drains it.

        **The speech pipeline**, and results 70's invariant 8b (574.5 ms per
        clause boundary) is a measurement of this loop. Task 71 put a second
        pipeline beside it for one night and task 84 removed that; this loop
        was never edited for it, and task 91 edits exactly one thing in it.

        **TASK 91: TWO CANCELLATIONS ARRIVE HERE AND THEY ARE NOT THE SAME.**
        Until 2026-09-24 the `await self._current` below sat inside a
        `contextlib.suppress(asyncio.CancelledError)`. That suppress is for
        THE CLAUSE: `tts_cancel` cancels `self._current`, awaiting a cancelled
        task re-raises its `CancelledError` here, and the loop must swallow it
        and go on serving -- that is every barge-in the robot has ever taken,
        and a loop that died on it would leave the socket mute for the reply
        the person barged FOR. But a `CancelledError` delivered to THIS TASK
        while it waits there is the same exception class, so the same
        statement swallowed it too: the loop cleared `_current`, ran
        `_maybe_finish_turn` and went back to `await self._queue.get()`. A
        `_worker` cancelled from anywhere other than `aclose` -- which queues
        the `None` sentinel first and only cancels as a backstop -- was a task
        that could not be killed. It wedged a whole-tree run for eight
        minutes, and `tests/rules/test_driven_socket_speaks_again.py`'s
        `shell_socket` had already written the symptom down as twenty minutes
        lost. It is pre-task-71 code; task 84 Part B found it and left it
        standing, because editing this hunk would have broken the
        byte-identity that commit's archive-diff receipt existed to certify.

        **The discriminator is `asyncio.Task.cancelling()`** (3.11+; the unit
        runs CPython 3.12.14 and `pyproject.toml` pins `>=3.12,<3.13`, so it
        is simply available). `Task.cancel()` increments that counter on the
        task it is called on and nothing else does, so a count taken before
        the await and read again in the handler answers "was *I* cancelled?"
        exactly. The clause's own cancellation never touches this task's
        counter, so it still falls through to the `continue` behaviour the
        suppress gave it.

        `uncancel()` is deliberately NOT called on either arm. On the clause
        arm there is nothing to undo -- this task's counter never moved -- and
        calling it there would decrement a count that belongs to an outer
        `TaskGroup` or `asyncio.timeout`, which is how a swallowed
        cancellation becomes an outer scope that never fires. On our own arm
        we re-raise, which is what the counter is for.

        **Not a flag.** The alternative is a `self._worker_closing = True`
        that the canceller sets, and it fails on the definition of the bug:
        the cancellers are not all in this file and not all ours. `aclose`'s
        `asyncio.wait_for(self._worker, 2.0)` cancels through the stdlib's
        timeout machinery, its `for task in list(self._tasks)` sweep cancels
        this task without naming it, a future task group would cancel it
        without knowing it exists, and the loop's own shutdown sweep cancels
        everything. A flag fixes the sites that remember to set it; the
        counter is read at the callee and covers every caller, including the
        ones not written yet.

        `self._current` is cancelled on the way out, because the clause task
        outlives the loop that spawned it otherwise, and it is deliberately
        NOT cleared: `_speech_pending` must not read "nothing in flight" while
        that clause is still unwinding. `aclose`'s `_tasks` sweep collects it.
        """
        while not self.closed:
            item = await self._queue.get()
            if item is None:
                return
            self._current = self._spawn(self._speak(item), "voice:clause")
            # Taken between two awaits, so nothing can be cancelled into this
            # task between the reading and the await it guards.
            mine = asyncio.current_task()
            requested = mine.cancelling() if mine is not None else 0
            try:
                await self._current
            except asyncio.CancelledError:
                if mine is not None and mine.cancelling() > requested:
                    # Ours. The clause goes with us and the loop ends here;
                    # `_maybe_finish_turn` does not run, because this reply is
                    # not over, it is abandoned.
                    self._current.cancel()
                    raise
                # The clause's, from `tts_cancel`. Exactly as before.
            self._current = None
            await self._maybe_finish_turn("audio_end")

    async def _speak(self, item: _TtsItem) -> None:
        started = False
        epoch = self._cancel_epoch
        # The queue is sequential and this is its only consumer, so the
        # counter is the clause ordinal within the reply. It advances before
        # the first byte, because "clause 2 was in flight and produced no
        # audio" is a thing the abort row has to be able to say.
        self._clause_index += 1
        # TASK 44, and the exact half of the restoration. Nothing else on this
        # socket writes PCM -- the queue is sequential and this coroutine is
        # its only consumer -- so `_pcm_bytes` here is byte-for-byte what it
        # will be at this clause's first `send_bytes`, and `// 2` is therefore
        # this clause's sample offset from the reply's one `audio.start`.
        # Taken and spent BEFORE the first await, so the held frames go out
        # ahead of the audio they mark rather than beside it.
        base = self._pcm_bytes // 2
        self._resolve_anchors_at_start(item, base)
        # Task 19 Part B. `trace` is `None` unless `BRAIN_TTS_TRACE=1`, and the
        # `current_trace` token scopes it to THIS clause's task: the engine's
        # async generator runs in the context of whoever resumes it, which is
        # this coroutine, so a second session's clause cannot land in this row.
        trace = self._trace_clause_start(item)
        token = current_trace.set(trace) if trace is not None else None
        if self._observer is not None:
            #: A heard line is not called unheard: this run's audio is being
            #: produced, from the clause's request (its first PCM may be seconds
            #: away) to its `finally` below (`l4._follow` sets no deadline
            #: meanwhile).
            RECORDER.note_producing(self._observer, True, run_id=self._speech_run_id())
        index = self._clause_index
        if index == 1 and trace is not None:
            # BRIEF 679 (2): request 2's first delta and clause 1's first
            # spoken character on the trace's clock; between them is the tag.
            mark = trace.clauses[-1]
            for name, at in self._handover.times().items():
                setattr(mark, f"t_{name}_ms",
                        None if at is None else round((at - trace.t0) * 1000.0, 3))
        failure: str | None = None
        # TASK 74: the clause silence trim, between the engine and the socket.
        trim = self._clause_trim(first=self._clause_index == 0)
        cushion = self._clause_cushion()

        async def emit(piece: bytes) -> None:
            # BRIEF 675: through the dry cushion first. A Pi that is still
            # playing gets the piece at once; a dry one gets it when what is in
            # hand reaches the next chunk's arrival.
            for out in cushion.offer(piece, now=time.monotonic(),
                                     pi_left_s=self._pi_left_s()):
                await release(out)

        async def release_held() -> None:
            # The stream ended (or failed): nothing held is kept back.
            if self._cancel_epoch != epoch or self.closed:
                cushion.drop()
                return
            for out in cushion.flush(time.monotonic()):
                await release(out)

        async def release(piece: bytes) -> None:
            # BRIEF 662: `audio.start` goes with the first piece the trim
            # RELEASES, not with the engine's first chunk. On a clause the
            # head hold is not holding the two are the same instant, which is
            # every clause after the first. On clause 0 the head is held until
            # its onset, and nothing -- not this frame either -- may reach the
            # Pi before it: the body flushes its filler and rebases its
            # playback origin on `audio.start` (`CLAUSE_TRIM_HEAD_ENV`).
            nonlocal started
            first_piece = not started
            if not started:
                started = True
                await self._begin_audio()
            self._note_handover(trace, index, first_piece, cushion)
            await self._send_trimmed(piece, trace)

        adopted = None
        try:
            stream, adopted = self._clause_stream(item, trace)
            async for pcm in stream:
                if self._cancel_epoch != epoch or self.closed:
                    return
                if not started and pcm:
                    # BRIEF 662: the decode pacing's `audio_sent` release keeps
                    # the instant it always had -- the engine's first chunk --
                    # though `audio.start` now waits for the onset. Moving it
                    # with `audio.start` delayed request 2 by the whole head
                    # hold (`test_the_filler_is_heard_whole_at_the_live_state`
                    # read 0.457 s against 0.25 s), a cost on the gap after
                    # clip 0 for nothing the listener hears. Idempotent.
                    self._note_engine_audio()
                cushion.arrived(len(pcm), time.monotonic())
                holding = trim.head_holding
                pieces = trim.feed(pcm)
                if holding and pieces and trim.head_trim_ms > 0.0:
                    # BRIEF 694 (1): the trim has just CUT this clause's head;
                    # what it lets out waits for the next chunk, by rule.
                    cushion.hold_for_next()
                for piece in pieces:
                    await emit(piece)
            if self._run_done and self._queue.empty():
                #: 675b part 4: the reply's last chunk is in; its exchange's
                #: Tier B consumers may start (`tier_b_yield.after_voice`).
                TIER_B_YIELD.voice_done(self._speech_run_id())
            # The head, if this clause was short enough to still be inside
            # it, and the tail's MEASUREMENT. BEFORE the anchors below and
            # before the trailing pause, because both of those read
            # `_pcm_bytes` as the clause's final count, and because the pause
            # is now decided by what the measurement found.
            await self._flush_trim(trim, emit, epoch)
            await release_held()
            if started and not self._first_clip_seen:
                # BRIEF 662: clip 0 is the first clause that put audio on the
                # socket, and `first_heard` is its first sample.
                self._first_clip_seen = True
                self._first_clip_onset_ms = trim.sent_onset_ms
            # TASK 44: the clause's own bytes are final HERE -- the stream is
            # exhausted and the trailing pause has not been sent -- so this is
            # where a mid-clause tag can be interpolated. See
            # `_resolve_anchors_in_clause`: it is the one approximate step.
            self._resolve_anchors_in_clause(item, base, self._pcm_bytes // 2)
            if started:
                # BRIEF 662b: this clause's last sample sent, before its pause.
                self._clause_end_samples = self._pcm_bytes // 2
            # TASK 74b: `pause_ms` less the silence the clause already ended
            # in. The trim never touches these zeros -- they are the gateway's
            # own and the boundary the Pi hears is still the contract's -- but
            # there is no reason to play 200 ms of silence after a clause that
            # just played 165 ms of it, and paying for the tail HERE is what
            # lets every byte of the clause itself go out unheld.
            pause = self._pause_after(trim, item)
            if pause and started and self._cancel_epoch == epoch:
                await self._send_frames(self._silence(pause))
        except asyncio.CancelledError:
            raise
        except TtsError as exc:
            failure = str(exc)
            # TASK 74: flushed BEFORE the error frame and before the `started`
            # test below, so the wire order is unchanged (audio.start, the
            # clause's bytes, then the error) and a clause that produced audio
            # is still owed its `audio.end`.
            await self._flush_trim(trim, emit, epoch)
            await release_held()
            await self.send_error(protocol.ERROR_TTS_BACKEND, str(exc), exc.status)
            if not started:
                # The backend refused the clause before any PCM: no
                # `audio.start` was sent, so no `audio.end` is owed.
                return
        except Exception as exc:  # noqa: BLE001
            failure = f"TTS failed: {exc}"
            await self._flush_trim(trim, emit, epoch)
            await release_held()
            await self.send_error(protocol.ERROR_TTS_BACKEND, f"TTS failed: {exc}")
            if not started:
                return
        finally:
            cushion.close()
            if self._observer is not None:
                RECORDER.note_producing(self._observer, False,
                                        run_id=self._speech_run_id())
            if adopted is not None:
                # BRIEF 663: however this clause ended -- spoken, barged,
                # failed -- the pre-attach synthesis it adopted stops with it.
                adopted.release()
            self.marks["last_audio"] = time.monotonic()
            if trace is not None:
                trace.clause_end(pause_ms=item.pause_ms, error=failure, trim=trim,
                                 cushion=cushion)
            if trim.kept and self._head_ring is not None:
                # BRIEF 662d: a bounded put_nowait; the ring's own thread
                # writes, so the audio path never waits on the disk.
                self._head_ring.offer(
                    run_id=self._speech_run_id(),
                    pcm=bytes(trim.kept),
                    sample_rate=int(getattr(self.tts_engine, "sample_rate", 0) or TTS_SAMPLE_RATE),
                    trim=trim,
                )
            if token is not None:
                current_trace.reset(token)
        # Part D (`brain/turn/pacing.py`): this is the one place that knows
        # how much of the reply has actually been handed to the speaker, and
        # the clause's frames have now gone to `send_bytes`.
        progress = self._progress_if_speaker()
        if progress is not None:
            progress.note_spoken(item.text)
        # Task 20 Part A: `chunks` on the turn. This is the only place a clause
        # boundary is visible -- everything else in the gateway counts
        # characters -- so the count cannot be derived later and is taken here.
        # Ruling 1 again, and this is where the wrong key showed as a wrong
        # NUMBER: a reply still draining after the next ack credited its last
        # clauses to the next run, so one turn's `chunks` came out short and the
        # next one's inflated (task 21 B.1).
        if self._observer is not None:
            RECORDER.note_chunk(self._observer, run_id=self._speech_run_id())
            #: BRIEF 693 (b): and the audio sent so far, for its expected end.
            RECORDER.note_audio_ms(self._observer, self._audio_ms(),
                                   run_id=self._speech_run_id())
        if started and self._cancel_epoch == epoch and not self.driven:
            # Rules 7: a TTS error must still emit `audio.end`, "without an
            # audio.end the relay's `speaking` flag stays stuck True".
            await self._end_audio()
        elif self.driven and self._tts_failed and self._utterance_open:
            # A driven reply is one utterance, so a backend failure inside it
            # ends the whole reply: the Pi ends its audio stream on the `error`
            # frame anyway (`cortex_client.py:545-547`), and it is owed the one
            # `audio.end` its single `tts` request bought.
            await self._end_audio()

    def _clause_stream(self, item: _TtsItem, trace: TtsTrace | None) -> tuple[Any, Any]:
        """The engine stream for this clause, and the pre-attach clause it
        adopted (or None). BRIEF 663.

        Clause 0 of a reply may already be on its way: the observer started
        it at the cut, before this socket attached (`presynth.py`). If it is
        THIS clause -- same run, same words, same style -- its PCM so far and
        the rest of it are this clause's stream, and everything downstream of
        the engine (662's head hold, `audio.start`, the anchors, the marks)
        reads it as it reads any engine. Otherwise the engine is asked now,
        exactly as before.

        `voice_request` is the instant clause 0's request left for the voice
        model, on either path, so the two can be compared on one row.
        """
        if self._clause_index == 0 and self._observer is not None:
            first = None
            take = getattr(self._observer, "take_first_clause", None)
            if take is not None:
                try:
                    first = take(self._turn_run_id, item.text, item.instruct, trace)
                except Exception:  # noqa: BLE001 - synthesise it here instead
                    log.exception("voice: taking the pre-attach clause 0 failed")
                    first = None
            if first is not None:
                at = first.request_at if first.request_at is not None else first.cut_at
                self.marks.setdefault("voice_request", at or time.monotonic())
                return first.adopt(trace), first
        if self._clause_index == 0:
            self.marks.setdefault("voice_request", time.monotonic())
            #: BRIEF 673: Tier B yields to this request until its first byte.
            return TIER_B_YIELD.around(self.tts_engine.stream(item.text, item.instruct),
                                       run_id=self._turn_run_id), None
        return self.tts_engine.stream(item.text, item.instruct), None

    def _note_engine_audio(self) -> None:
        """The pacing's first-audio mark, on the engine's first chunk."""
        progress = self._progress_if_speaker()
        if progress is not None:
            progress.note_first_audio_sent()

    def _trace_clause_start(self, item: _TtsItem) -> TtsTrace | None:
        """The reply's trace, opened on its first clause. `None` with the knob
        off, which is every socket unless `BRAIN_TTS_TRACE=1` is in the
        environment the brain was started with."""
        if not self._trace_on:
            return None
        if self._trace is None:
            self._trace = TtsTrace(
                sample_rate=int(getattr(self.tts_engine, "sample_rate", 24000) or 24000)
            )
        self._trace.clause_start(item.text, item.emit_reason, style=item.instruct)
        return self._trace

    async def _begin_audio(self) -> None:
        """`audio.start`: once per clause on v1, once per **reply** when driven.

        The decision and its reason, from the Pi's own accounting
        (`robot/src/rrrobot/voice/cortex_client.py:311-314, 387-411, 535-542`):
        the client ends the run when `_ends_seen >= _frames_sent` and
        `send_end()` has been called, counting one `audio.end` per `tts`
        request it sent. A driven socket sends exactly **one** `tts` request,
        so one `audio.start`/`audio.end` pair for the whole reply balances its
        counters exactly -- and a pair per clause would end the reply after the
        first clause, which is the truncation this mode exists to avoid. It
        also means the client builds its resampler once
        (`cortex_client.py:531-534`), so the reply is phase-continuous instead
        of reset at every clause boundary.
        """
        if self._utterance_open:
            return
        self._utterance_open = True
        self._speaking = True
        self._drop = False
        # Ruling 1: the run this audio belongs to, taken once, at the instant
        # PCM starts going out and while `_turn_run_id` still names it.
        self._audio_run_id = self._speech_run_id()
        self.marks.setdefault("first_audio", time.monotonic())
        # Task 30 Part B.3's follow-up: from here until this socket closes,
        # "was the robot speaking?" is a question this socket can answer. The
        # newest registration wins, which is right -- the Pi opens one socket
        # per reply (contract 2.3), so the last to start speaking is the one
        # that is speaking.
        HEARD.attach_speaker(self.session_id, self._speaking_snapshot)
        # Task 14 Part D: PCM is going out (6.1's hold runs until the last
        # chunk is). Idempotent -- the first token of this reply normally took
        # the hold already.
        self._note_audio(True, "audio.start")
        # Part D addendum: `paced_first_clause` holds burst 2 on exactly this
        # -- the reply is audible, so the rest of it can be decoded now.
        progress = self._progress_if_speaker()
        if progress is not None:
            progress.note_first_audio_sent()
        await self.send(protocol.audio_start(self.tts_engine.sample_rate))

    async def _end_audio(self, *, force: bool = False) -> None:
        """The `audio.end` that closes the open `audio.start`.

        `force` is contract v1.1's *owed* end: a driven reply that produced no
        audio at all -- an empty reply, or one that was all emoji -- still
        terminates, because the client counts one `audio.end` per `tts` request
        it sent and each driven request buys exactly one. A bare
        `audio.end` is enough: the client's reader counts it without a
        preceding `audio.start` (`cortex_client.py:535-542`). Without it the
        Pi waits out its 3 s idle backstop before it will speak again.
        """
        if not self._reply_in_progress():
            # This reply already terminated -- `audio.cancelled` went out and
            # the end its `tts` request bought is spent. The queue worker and
            # `_cancel_tts` both wake on the same cancelled clause task, in
            # scheduler order, so this guard is what keeps a forced end from
            # following a cancel. It is per reply: the socket's NEXT driven
            # request clears it and buys another end.
            return
        if not self._utterance_open and not force:
            return
        self._utterance_open = False
        self._stop_sending()
        if self.driven:
            self._driven_done = True
        # Task 14 Part D: 6.1's "the last audio chunk is out". This is after
        # the last `_send_frames` of the reply and before the frame that tells
        # the Pi so, which is the closest instant this process has to it.
        self._note_audio(False, "audio.end")
        await self.send(protocol.audio_end())
        # Task 30 Part C: **"it starts when the current run's last audio is
        # sent"**, and this is that instant. After the recorder has been told
        # and after the Pi has, so the reply that takes the floor next cannot
        # reset the session's counters out from under this one's outcome.
        await self._leave_floor()

    async def _send_frames(self, pcm: bytes) -> None:
        """Contract 2.2: 20 ms frames; the last one may be shorter.

        TASK 83 PART B: **and paced, to `SEND_AHEAD_MAX_S` of audio beyond
        realtime.** This loop used to hand every frame of every chunk to
        `send_bytes` as fast as the transport would take it, which was
        ~388 KB of socket buffers = 8.1 s plus the Pi's 3.0 s speaker;
        measured peak send-ahead over 465 replies was 10.86 s. The Pi reads
        that socket on ONE thread and parks unbounded inside
        `SpeakerBuffer.write()` when the speaker is full, so it cannot READ a
        `barge_in` frame until every queued PCM byte ahead of it has played at
        1x. Every second in the link is therefore a second of barge lag, and
        the `ahead` gate below is what bounds it.

        TASK 84: there used to be a per-frame cancel-epoch check here as
        well. It was task 71's, and it was needed because a producer running
        ahead made bytes that outlived the reply that asked for them --
        `_begin_audio` clears `_drop` for the NEXT reply, so `_drop` alone
        would have let a held frame of the cancelled one out behind it. With
        one coroutine making and sending the audio again, `_drop`, which
        `_cancel_tts` sets synchronously, cannot be stale by the time a frame
        reaches this loop, which is what it was before task 71.
        """
        if self._drop or not pcm:
            return
        rate = int(getattr(self.tts_engine, "sample_rate", 0) or protocol.TTS_SAMPLE_RATE)
        size = rate * 2 * protocol.TTS_FRAME_MS // 1000
        bound = self._send_ahead_max_s
        for start in range(0, len(pcm), size):
            if self._drop or self.closed:
                return
            frame = pcm[start : start + size]
            if bound > 0.0:
                now = time.monotonic()
                # The Pi's buffer, as this process can know it: when the audio
                # already handed over finishes playing, less now. `max(now,
                # ...)` is the buffer having run DRY -- a clock in the past
                # means the speaker has been waiting, and a reply that stalled
                # must not be owed a burst for the time it was silent, which
                # is exactly how an unclamped `audio_sent - wall_elapsed`
                # would put ten seconds back in the link after one hole.
                if self._pace_deadline is None or self._pace_deadline < now:
                    self._pace_deadline = now
                ahead = self._pace_deadline - now
                if ahead > bound:
                    # **The first frames of a reply are never delayed by
                    # this.** `ahead` is audio SENT and not yet played, so it
                    # can only exceed the bound once `bound` seconds of this
                    # socket's audio are already out -- the first sound of a
                    # reply, and everything up to the bound behind it, goes
                    # out at exactly the speed it did before task 83.
                    # **Interruptible, and the `clear()` is safe exactly
                    # here.** There is no await between this loop's `_drop`
                    # and epoch checks above and this line, so on one thread a
                    # cancel is either already caught by those checks or lands
                    # after the clear and is caught by the wait. A plain
                    # `sleep` would leave the sender parked for up to a frame
                    # past `audio.cancelled` -- a barge waiting on a timer,
                    # which is the shape of bug this whole task is about.
                    self._pace_wake.clear()
                    with contextlib.suppress(TimeoutError):
                        await asyncio.wait_for(self._pace_wake.wait(), ahead - bound)
                    if self._drop or self.closed:
                        return
            try:
                await self._send_bytes(frame)
            except Exception:  # noqa: BLE001
                return
            # Part A.2: what actually left for the Pi, trailing pause frames
            # included -- the row's `pcm_bytes` and its seconds at 24 kHz.
            self._pcm_bytes += len(frame)
            if bound > 0.0 and rate and self._pace_deadline is not None:
                # After the handover, so a frame that never left is not
                # counted as audio the Pi has to play. The last frame of an
                # utterance may be shorter (contract 2.2), so this is the
                # frame's own seconds and not `TTS_FRAME_MS`.
                self._pace_deadline += len(frame) / float(rate * 2)

    def _silence(self, ms: int) -> bytes:
        return b"\x00\x00" * int(self.tts_engine.sample_rate * ms / 1000)

    def _note_handover(self, trace: TtsTrace | None, index: int, first_piece: bool,
                       cushion: DryCushion) -> None:
        """BRIEF 679 (3): the hand-over as it is SENT, with both clause indexes.

        Called as each piece of clause `index` is about to leave. The Pi's
        audio in hand is the pacer's clock (`_pace_deadline`: every frame
        actually handed to the socket, pauses included, at real time); if it
        is in the past, the Pi has been out since then. At a clause's FIRST
        piece that is the boundary row `[index-1, index, "boundary", t, ms]`,
        written at every boundary with `ms` 0 when the Pi still had audio, so
        a reader counts boundaries and their pauses from the same rows; later
        in the clause only a real dry is written, as its own kind,
        `[index, index, "dry", ...]` -- a mid-word dropout, never the pause
        between sentences. A first piece the cushion held adds
        `[index-1, index, "hold", t, ms]` (`tts.HANDOVER_FIELDS`).

        675b's `cushion` events could not say this: a cushion `dry` is a
        PREDICTION made when a piece is offered, against the next chunk of the
        same clause, so it is written whether or not a hold then averted it,
        and a dry that had already happened before the next clause's first
        piece arrived (the hand-over itself, `pi_left` 0) is never an event at
        all; and each clause row carries only its own events, with no index
        of the boundary they fell on.
        """
        if trace is None or self._send_ahead_max_s <= 0.0:
            return
        now = time.monotonic()
        deadline = self._pace_deadline
        dry = 0.0 if deadline is None or deadline >= now else now - deadline
        if first_piece and index >= 1:
            trace.handover(index - 1, index, HANDOVER_BOUNDARY,
                           deadline if deadline is not None else now, dry)
            hold = cushion.last_hold
            if hold is not None:
                trace.handover(index - 1, index, HANDOVER_HOLD, hold[0], hold[1])
        elif dry > 0.0 and not first_piece and deadline is not None:
            trace.handover(index, index, HANDOVER_DRY, deadline, dry)

    def _clause_cushion(self) -> DryCushion:
        """BRIEF 675: one dry cushion per clause, at this engine's rate.

        Off when the send-ahead pacer is off: the Pi's buffer is modelled only
        by `_pace_deadline`, and without the model there is no "dry" to see.
        """
        rate = int(getattr(self.tts_engine, "sample_rate", 0) or TTS_SAMPLE_RATE)
        return DryCushion(
            bytes_per_s=float(rate * 2),
            enabled=self._dry_cushion_on and self._send_ahead_max_s > 0.0,
            first_chunk=self._cushion_first_chunk,
            wait_next=self._trim_waits_next,
        )

    def _pi_left_s(self) -> float:
        """Seconds of audio the Pi still has to play, by the pacer's model."""
        if self._pace_deadline is None:
            return 0.0
        return max(0.0, self._pace_deadline - time.monotonic())

    def _clause_trim(self, *, first: bool = False) -> ClauseSilenceTrim:
        """TASK 74: one trim per clause, at this engine's rate.

        Per clause and never shared, because it carries that clause's onset,
        its held head and its four recorded numbers, and a shared one would
        carry the previous clause's into this one's row.

        BRIEF 662: the head is HELD only on the reply's first clause. BRIEF
        675b: on EVERY clause, by the same bed rule, refusals and bound
        (`CLAUSE_TRIM_HEAD_ALL_ENV`), because a later clause's 400-560 ms of
        engine silence was not a pause the listener needed but the start of a
        dry. Only clause 0 is kept for the head ring.
        """
        rate = int(getattr(self.tts_engine, "sample_rate", 0) or TTS_SAMPLE_RATE)
        return ClauseSilenceTrim(
            sample_rate=rate,
            enabled=self._clause_trim_on,
            head=self._clause_trim_head and (first or self._clause_trim_head_all),
            bed=self._clause_trim_bed,
            keep_ms=HEAD_RING_CLIP_MS if first and self._head_ring is not None else 0,
        )

    async def _flush_trim(
        self,
        trim: ClauseSilenceTrim,
        emit: Callable[[bytes], Awaitable[None]],
        epoch: int,
    ) -> None:
        """What the trim still holds, to the socket. Serial path.

        Only ever the HEAD: the tail is measured at `flush()` and never held,
        so on a clause with a body this sends nothing and merely takes the
        reading. `flush()` is idempotent, so the three call sites -- the
        stream ending, and each of the two ways it can fail -- cannot
        double-count, and the reading is taken once.
        """
        if self._cancel_epoch != epoch or self.closed:
            return
        for piece in trim.flush():
            await emit(piece)

    def _pause_after(self, trim: ClauseSilenceTrim, item: _TtsItem) -> int:
        """The pause this clause is still owed, recorded on the item.

        One call site's worth of arithmetic in one place, because the number
        is written here, spent by `_speak` a few lines later, and read again
        off the clause row through `clause_end(trim=...)`. `trim.pause_after`
        holds the rule; this is only where the item learns it.
        """
        applied = trim.pause_after(item.pause_ms)
        item.pause_applied_ms = applied
        return applied

    async def _send_trimmed(self, piece: bytes, trace: TtsTrace | None) -> None:
        """One trimmed piece to the socket on the serial path.

        The trace's chunk is the piece the trim LET OUT, so `bytes` on the row
        stays what the socket was given (`test_the_bytes_traced_are_the_bytes_
        the_socket_was_given`), and the engine's own chunk boundaries survive
        the hold, so the per-chunk record is still the engine's chunking.
        """
        mark = trace.chunk_received(len(piece)) if trace is not None else None
        await self._send_frames(piece)
        if trace is not None:
            # After the piece's 20 ms frames have gone to `send_bytes`: what
            # the gateway handed the socket, which is the point the Pi's own
            # arrival is measured against.
            trace.chunk_sent(mark)

    async def _cancel_tts(self, *, notify: bool, reason: str = "tts_cancel") -> None:
        """Contract 4.3: drop in-flight PCM, drain the queue, cancel the clause.

        **WHOSE DROP IS WHOSE (named 2026-09-24).** The line above is the
        BRAIN's half and used to be read as though it were the Pi's, which is
        how the bytes between the two came to have no owner at all.

        * **The brain drops what it has not yet written to the socket.** The
          clause in flight is cancelled, `_drop` gates every frame still to be
          sent until the next `audio.start` (`:523`), and the queued clauses
          are drained. None of that can reach a byte already on the wire.
        * **The Pi drops what the device has not yet played.**
          `body/src/body/shell/audio.py` `_cancel_run` -> `speaker.clear()`.
        * **Between the two sit the bytes in flight, and until body 0.8.4 they
          were PLAYED** (task 83 A.4, `bench/83/gx10-1/in-flight.md`). Before
          that version `_on_pcm` wrote to the speaker with no `timeout`, so the
          one thread that reads this FIFO socket parked above the high-water
          mark and could not reach the `barge_in` frame that would have
          released it; it woke as the device drained, read the next PCM message
          -- still ahead of the cancel -- played it, and repeated at 1x until
          the audio queued ahead of the cancel ran out. That is the 3-5 s Ryan
          heard, established on the live socket's `rwnd_limited:90816ms(85.8%)`
          and two barges that each cleared 48,071 samples against a
          48,000-sample cap. 0.8.4 bounds the handoff; a Pi older than 0.8.4
          on the other end still plays them.

        `audio.cancelled` goes out only if the interrupted clause had already
        sent `audio.start`; queued clauses vanish with no message (ambiguity 9).
        """
        self._cancel_epoch += 1
        self._drop = True
        cancel_first = getattr(self._observer, "cancel_first_clause", None)
        if not self.closed and cancel_first is not None:
            # BRIEF 663: the cancel epoch reaches back over the span before
            # the attach. A clause 0 the session started for a run no socket
            # has attached to yet is dropped by any cancel on the session --
            # the Pi's `tts_cancel`, a barge -- so it can never be heard and
            # never be handed to the next run. A socket going away is not a
            # cancel of the session's next reply, hence `closed`.
            cancel_first(reason)
        # TASK 83 PART B: the Pi drops its speaker buffer on the cancel
        # (`body/src/body/shell/audio.py` `_cancel_run` -> `speaker.clear()`),
        # so the audio the pacer's clock is still counting is never going to
        # be played. Left standing, the clock sits at exactly the bound and
        # the NEXT reply is paced at 1x from its second frame -- it gets no
        # cushion at all, on the reply the person barged FOR.
        self._pace_deadline = None
        self._pace_wake.set()
        self._hold = ""
        self._tag_carry = ""
        self._end_reason = reason
        # TASK 44: the audio these expressions were waiting for is not going to
        # be played. See `_flush_anchors`, "the barge case is the trap".
        self._flush_anchors("drop")
        if self._queued:
            # Task 30 Part C: a socket that was still waiting its turn has sent
            # no PCM at all, so its outcome is `cancelled` and is NOT taken from
            # `classify` -- the `SpeechProgress` counters that classifier reads
            # are the SESSION's and belong to whichever reply held the floor,
            # which would make this one `cut` on the strength of speech nobody
            # heard a word of. Written first, so `_note_audio` below is the
            # no-op ruling 2 makes it.
            RECORDER.note_cancelled(
                self._observer, run_id=self._speech_run_id(), why=reason
            )
            self._queued = False
            self._held_text = ""
            self._held_terminal = None
        while not self._queue.empty():
            with contextlib.suppress(asyncio.QueueEmpty):
                self._queue.get_nowait()
        was_speaking = self._speaking
        self._stop_sending()
        self._utterance_open = False
        # Task 14 Part D: a barge-in or an aborted run ends the reply with
        # `audio.cancelled` and no `audio.end`, so this is where those two
        # release 6.1's hold.
        self._note_audio(False, reason)
        if self.driven:
            # The reply this socket was speaking is over: `audio.cancelled` is
            # its terminal. The socket is NOT finished -- task 39 Part F.1: it
            # detaches from the run, and the next driven `tts` on it starts the
            # next reply (the Pi's per-reply socket simply closes instead,
            # which is the same thing with one reply in it). A barge-in must
            # leave the socket able to speak what the person's new turn
            # produces; before Part F.1 it silenced the socket for good.
            self._driven_done = True
            if self._observer is not None:
                self._observer.detach(self)
        current = self._current
        if current is not None and not current.done():
            current.cancel()
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await current
        # `_run_queue` clears `_current` when its await returns, but that is a
        # later step of the loop and `_speech_pending` is asked before it --
        # by `_note_speaking` below and by `driven.py` on the same tick. A
        # finished task left in the field would read as a clause in flight.
        if self._current is not None and self._current.done():
            self._current = None
        notified = bool(notify and was_speaking)
        if notified:
            await self.send(protocol.audio_cancelled())
        # TASK 48 PART B, INSTRUMENT 1. **`audio.cancelled` WAS A WIRE FRAME
        # ONLY** -- sent only when audio had already started, recorded
        # nowhere. Results 48 Part A had to assemble the barge census out of
        # `run_aborted` (n=12, all `why=barge_in`) plus `speech_dropped`
        # (n=25, every one `role=speaking, queue_depth=0`, not one
        # `role=queued`), and a barge on an empty floor, a suppressed barge
        # and a `speech_dropped` with a falsy `run_id` still wrote nothing at
        # all. The row goes out on EVERY cancel, and `notified` is the field
        # that says whether the frame did -- so a cancel of a reply whose
        # audio never started stops being invisible.
        if self.ledger is not None:
            try:
                self.ledger(turn_rows.build_speech_cancelled_row(
                    session_id=self.session_id,
                    run_id=self._speech_run_id(),
                    socket_id=self.socket_id,
                    reason=reason,
                    driven=bool(self.driven),
                    was_speaking=bool(was_speaking),
                    notified=notified,
                    queue_depth=FLOOR.depth(self.session_id),
                    unspoken_chars=len(self._held_text or ""),
                    # TASK 93 PART C, AND THIS ROW AND NOT ONLY THE OTHER ONE.
                    # Results 83 section 7.6: of Ryan's two interruptions of
                    # 2026-09-24 only ONE wrote a `speech_dropped` row -- the
                    # second reached a floor the brain had already closed and
                    # is a `speech_cancelled reason='barge_in'` and nothing
                    # else. Stamps on the dropped row alone would be missing
                    # from half the real barges of the day they were built for.
                    stamps=self._barge_stamps(),
                ))
            except Exception:  # noqa: BLE001 - the ledger never breaks a cancel
                log.exception("voice: writing the speech_cancelled row failed")
        # Task 30 Part C: every other way a driven reply ends -- a barge, an
        # aborted run, the socket closing -- reaches the floor here, so the
        # reply waiting behind it starts rather than waiting for a speaker that
        # has gone. `aclose` calls this unconditionally, which is what keeps a
        # dropped socket from muting the session.
        await self._leave_floor()
        # TASK 75 PART B.2: a cancelled reply makes no more audio, and its
        # `_finish_turn` may be a whole run terminal away. Taken after the
        # drain so the row cannot say quiet while a lane is still sending.
        #
        # BRIEF 327 LOOKED HERE FIRST AND THE EDGE IS NOT HERE. `aclose` calls
        # `_finish_turn` BEFORE this method, `_finish_turn` takes the falling
        # edge, and `SpeakingWriter.note`'s change test swallows the second
        # write -- so the word a closing socket's reply actually gets is
        # `_finish_turn`'s, and that is where `socket_closed` is written. The
        # reason this cancel carries is unchanged.
        self._note_speaking(False, SPEAKING_REASON_CANCELLED)

    def _stop_sending(self) -> None:
        """The gateway stopped sending PCM. **Not the end of playback.**

        `_speaking` goes False here and `_sending_stopped_at` is stamped, and
        the pair is the only thing a gate may learn from the send side: task 39
        Part D measured the gateway's `audio.end` at up to 3 s before the
        listener stops hearing, so `playback.DRAIN_GUARD_S` holds the session
        audible for that long unless a `playback` frame says otherwise. Named
        for what it is, so that a later reader reaching for "when did the
        speech end" does not find this and take it.
        """
        if self._speaking:
            self._sending_stopped_at = time.monotonic()
        self._speaking = False

    def _barge_input(self) -> BargeInput:
        """Assemble the six gates' one frozen input (`gates.BargeInput`).

        The playback window comes from the process-wide `PLAYBACK` registry,
        which the `/robot` socket writes: the `playback` frame is on that
        socket and this gate is on the voice socket (body protocol v2,
        1198-1200), so there is no object the two already share.

        `speech_run_s` is the VAD's own continuous-speech measure since onset,
        taken off the endpointer's audio clock rather than the wall clock --
        rules 4 says "`0.4` s of continuous VAD speech", and audio seconds are
        what "continuous VAD speech" counts in. A gateway running ahead of real
        time would otherwise pass the gate early.
        """
        now = time.monotonic()
        armed = self._barge_armed_audio_s
        stopped = self._sending_stopped_at
        return BargeInput(
            playback=PLAYBACK.window(self.session_id, now=now),
            gateway_sending=self._speaking,
            sending_stopped_s=None if stopped is None else now - stopped,
            heard_text=self._heard_text,
            heard_is_final=self._heard_final,
            speech_run_s=0.0 if armed is None else max(
                0.0, self.endpointer.audio_s - armed),
            tts_text=self._tts_text,
            tts_text_age_s=(None if self._tts_text_at is None
                            else now - self._tts_text_at),
            tts_recent_text=self._recent_own_text(now),
            since_last_barge_s=(None if self._last_barge_at is None
                                else now - self._last_barge_at),
        )

    def _note_onset(self, first_voiced_wall: float, open_wall: float) -> None:
        """`SileroVad`'s `on_onset`, straight on to the process's one writer.

        Two stamps, both wall clock, both taken inside `SileroVad.feed`
        microseconds before `speech_start` is queued. `OnsetWriter` swallows
        its own failures, so nothing here can raise into the VAD's window
        loop.
        """
        self._onset.note_onset(first_voiced_wall=first_voiced_wall,
                               open_wall=open_wall,
                               session_id=self.session_id)

    def _arm_barge(self) -> None:
        """Silero called speech onset. **The onset arms the barge; the gates
        decide it.**

        This is the one structural change the move makes and it is forced by
        the numbers. The gateway's trigger was bare onset, and rules 4's
        `MIN_BARGE_IN_SPEECH_RUN_S` is "0.4 s of continuous VAD speech" --
        but Silero calls `speech_start` after `VAD_MIN_SPEECH_S`, which is
        0.10 s (rules 3). A gate evaluated at the instant of the trigger would
        therefore fail on every barge that ever happened, for ever, with a
        plausible-looking reason on every row: the "check that measures
        nothing" fault, with the robot's interruptibility as the cost.

        So the onset sets the arm and the table is asked again on every audio
        frame and every partial while it is set -- the run grows, a partial
        arrives with words, and the barge fires on the first frame where the
        gates are satisfied. `speech_end` and the turn's end disarm it.
        """
        self._barge_armed_audio_s = self.endpointer.audio_s
        # A NEW UTTERANCE HAS NO TRANSCRIPT YET. `_heard_text` holds the last
        # STT observation on this socket and would otherwise still be the
        # PREVIOUS turn's at the moment of the onset -- so the echo check would
        # be asked whether the words somebody said a minute ago are in the
        # reply the robot is speaking now, which is a question with an answer
        # and no meaning. Cleared here, refilled by the first partial.
        self._heard_text = ""
        self._heard_final = False
        self._barge_logged = ""

    def _disarm_barge(self) -> None:
        self._barge_armed_audio_s = None

    def recent_spoken_text(self, now: float | None = None) -> str:
        """BRIEF 389: the text this socket handed the TTS in the last
        `gates.SHORT_ECHO_WINDOW_S`, oldest first. Never raises."""
        at = time.monotonic() if now is None else now
        return " ".join(text for handed, text in self._tts_clauses
                        if at - handed <= SHORT_ECHO_WINDOW_S)

    def _recent_own_text(self, now: float) -> str:
        """BRIEF 389: what the robot spoke a moment ago, as this gateway knows it.

        This socket's own clauses; and when it has handed none, the floor
        holder's -- on a topology where the reply is spoken on another socket
        the holder is the one that knows. A holder that cannot be asked gives
        nothing. Never raises.
        """
        own = self.recent_spoken_text(now)
        if own:
            return own
        holder = FLOOR.holder(self.session_id)
        probe = getattr(holder, "recent_spoken_text", None)
        if holder is self or not callable(probe):
            return ""
        try:
            return str(probe(now) or "")
        except Exception:  # noqa: BLE001 - an unreadable holder gives nothing
            return ""

    def _note_short_echo(self, inp: BargeInput, verdict: Any) -> None:
        """BRIEF 389: a short echo refused a barge -- counted, and one row.

        The row carries the MATCHED WORDS, which are the robot's own, and where
        the text they matched came from. Never raises: the ledger never breaks
        a turn.
        """
        SPEECH_COUNTS.note_echo_refused()
        echo = next((v for v in verdict.votes if v.gate == "echo"), None)
        from .gates import short_echo

        found = short_echo(inp)
        log.info("voice: a %d-word final is the robot's own voice (%s); no barge",
                 len(inp.heard_text.split()), echo.detail if echo else "")
        if self.ledger is None:
            return
        try:
            self.ledger({
                "event": SHORT_ECHO_EVENT,
                "session_id": self.session_id,
                "socket_id": self.socket_id,
                "run_id": self._turn_run_id or inp.playback.run_id,
                "trigger": inp.trigger,
                "matched": "" if found is None else found.matched,
                "matched_from": "" if found is None else found.matched_from,
                "words": len(inp.heard_text.split()),
                "position_source": inp.playback.source,
                "barge_gate": verdict.reason,
                "ts": marks_iso(time.time()),
            })
        except Exception:  # noqa: BLE001 - the ledger never breaks a turn
            log.exception("voice: writing the short-echo row failed")

    def speaking_a_run(self) -> bool:
        """BRIEF 388: has this socket been handed text of a run? Never raises.

        The floor's holder may be a driven socket that attached BEFORE any run
        -- waiting for the reply to the very turn now being committed -- and a
        holder like that is not a reply his words could be talking over.
        """
        return self._turn_run_id is not None

    def _floor_held_by_a_reply(self) -> bool:
        """BRIEF 388: "the floor has a holder", read as a REPLY holding it.

        A holder that cannot be asked (a double, another implementation of
        `floor.Speaker`) counts as holding: the floor's own rule is that a
        holder is believed until its probe says otherwise.
        """
        holder = FLOOR.holder(self.session_id)
        if holder is None:
            return False
        probe = getattr(holder, "speaking_a_run", None)
        if not callable(probe):
            return True
        try:
            return bool(probe())
        except Exception:  # noqa: BLE001 - an unreadable holder is believed
            return True

    async def _maybe_barge_on_words(self, trigger: str, text: str, *,
                                    final: bool) -> None:
        """BRIEF 388: **his words barge a reply his onset never did.**

        Asked at every partial of a turn that has not barged yet, and once at
        that turn's final (the commit's answer) -- whichever fires first. The
        same table, the same `_barge_in`, the same `floor.barge`, the same row;
        `gates.TRIGGERS` says which gates each leg answers to and why, and the
        row carries the leg as `barge_trigger`.

        The commit leg is not marked on `_turn_barged`: it is asked at the
        final, which is the turn's end, and the flag it would set belongs to
        the NEXT turn.
        """
        if not self.config.barge_in or self.closed or not has_speech(text):
            return
        inp = dataclasses.replace(
            self._barge_input(), trigger=trigger, heard_text=text,
            heard_is_final=final,
            floor_held=self._floor_held_by_a_reply(),
        )
        verdict = decide_barge(inp)
        self.barge_verdict = verdict
        if not verdict.fire and verdict.reason == REASON_ECHO_SHORT:
            # BRIEF 389: his "turn" was the robot's own short echo. Once per
            # turn: only a final is tested, and the commit leg asks once.
            self._note_short_echo(inp, verdict)
        if not verdict.fire:
            if verdict.reason != self._words_logged:
                self._words_logged = verdict.reason
                # A silent robot with an empty floor is EVERY ordinary turn of
                # his, so that one reason is DEBUG; every other hold is a
                # reply his words did not cut, and is said.
                level = (logging.DEBUG if verdict.reason == REASON_NOT_AUDIBLE
                         else logging.INFO)
                log.log(level, "voice: barge on his %s held by %s (audible via %s)",
                        trigger, verdict.reason, verdict.audible.source)
            return
        self._barge_decided_at = time.monotonic()
        self._barge_decided_ts = utcnow()
        log.info("voice: barge-in fired on his %s (audible via %s, floor %s)",
                 trigger, verdict.audible.source,
                 "held" if inp.floor_held else "free")
        self._last_barge_at = self._barge_decided_at
        if trigger != TRIGGER_COMMIT:
            self._turn_barged = True
        self._disarm_barge()
        self._barge_logged = ""
        self._words_logged = ""
        await self._barge_in(trigger)

    async def _maybe_barge(self) -> None:
        """Ask the table, and say what it said. Called while the arm is set.

        EVERY DECISION IS LOGGED, FIRED OR SUPPRESSED, WITH THE GATE THAT MADE
        IT -- but a suppression is logged at most once per reason per arm, or a
        gate that suppresses on every 20 ms frame would write fifty lines a
        second. `docs/rules/body-audio.md`'s note on the deployed diagnostic
        line is that it is "the row that makes a gate table testable on a
        fixture day"; the Pi's was gated behind `DIAG_TRANSCRIPT` and this one
        is not, because a suppression that leaves no trace is the fault this
        whole slice keeps finding.
        """
        if self._barge_armed_audio_s is None:
            return
        verdict = decide_barge(self._barge_input())
        self.barge_verdict = verdict
        if not verdict.fire:
            if verdict.reason != self._barge_logged:
                self._barge_logged = verdict.reason
                log.info(
                    "voice: barge held by %s (audible via %s)",
                    verdict.reason, verdict.audible.source,
                )
            return
        # TASK 93 PART C: **THE DECISION**, stamped here and not in
        # `_barge_in`, because this is the line where the verdict became a
        # barge. `_barge_in` is one await later and is where the FRAME is; the
        # whole point of two stamps is that the gap between them is a number.
        self._barge_decided_at = time.monotonic()
        self._barge_decided_ts = utcnow()
        log.info("voice: barge-in fired (audible via %s)", verdict.audible.source)
        self._last_barge_at = self._barge_decided_at
        self._turn_barged = True  # BRIEF 388: the word legs stand down
        self._disarm_barge()
        self._barge_logged = ""
        await self._barge_in()

    async def _barge_in(self, trigger: str = TRIGGER_ONSET) -> None:
        """Contract 5.7 / rules 4: Silero onset during playback, gated.

        **A BARGE CLEARS THE QUEUE**, as results 30 Part C ruled ("a new reply
        admitted while the robot is speaking waits ...; a barge-in cancels the
        speaking reply and clears the queue", Ryan, 2026-09-11 16:10Z). Before
        this part the gateway's own barge cancelled only THIS socket's TTS, and
        the queue clearing happened solely on the path where the Pi's
        transcript-driven barge arrived as a `chat.abort` and the run reached
        its terminal (`floor.barge`). With the decision moving here, the
        gateway's barge has to do what the Pi's did, or a barge would silence
        the reply that was speaking and let the next queued one start talking
        over the person who interrupted.

        `floor.barge` is awaited FIRST so that the reply waiting behind this
        one is dropped before this socket's own cancel releases the floor to
        it -- `_cancel_tts` ends in `_leave_floor`, which promotes the head of
        the queue, and a queue cleared after that promotion would have already
        started speaking.
        """
        from .floor import barge as clear_floor

        log.info("voice: barge-in on his %s during playback", trigger)
        SPEECH_COUNTS.note_barge(trigger)
        # BRIEF 388: a barge from his words keeps his turn's half of the
        # socket's state (`_keeping_his_turn`); the onset barge is unchanged.
        keep = trigger != TRIGGER_ONSET
        if keep:
            self._keeping_his_turn = True
        try:
            await self._barge_in_inner(clear_floor)
        finally:
            if keep:
                self._keeping_his_turn = False

    async def _barge_in_inner(self, clear_floor: Any) -> None:
        await self.send(protocol.barge_in())
        # TASK 93 PART C: **THE CANCEL FRAME IS ON THE SOCKET.** After the
        # await, so it is the handover and not the intention. Everything below
        # this line -- `floor.barge`, `drop_speech`, `_cancel_tts` and the two
        # rows they write -- happens after the Pi has been told, which is the
        # 1,087 ms that made `speech_dropped.ts` the wrong stamp to read.
        self._barge_sent_at = time.monotonic()
        self._barge_sent_ts = utcnow()
        verdict = self.barge_verdict
        # TASK 93 PART C: **THE STAMPS TRAVEL WITH THE BARGE, ON THE CHANNEL
        # THE GATE ROW ALREADY TRAVELS ON**, and that is forced by the
        # deployed topology rather than chosen. `Speaker.drop_speech`'s own
        # docstring says why `gate` is passed and not looked up: "the socket
        # that decided and the socket that is silenced are different sockets
        # on the deployed topology -- the Pi opens one per reply". This socket
        # is the microphone's (`drive=False`, no run of its own), and the row
        # that carries the barged `run_id` -- the one a reader joins to the
        # Pi's `cancelled` `speaker_report` -- is written by the DRIVEN socket
        # inside `drop_speech`, which has no stamps of its own because it
        # decided nothing. Stamps left on this object would land only on a row
        # whose `run_id` is None, and the join the whole part exists for would
        # not exist.
        #
        # They are merged into `gate` rather than added as a second parameter
        # because `Speaker` is a Protocol with doubles in the tree that already
        # do not take every keyword, and a third payload for one barge is a
        # protocol change for no new capability. The keys are in `barge_*`,
        # the same family `as_row` writes, and `as_row` has none of these three.
        gate = None if verdict is None else verdict.as_row()
        stamps = self._barge_stamps()
        if stamps:
            gate = {**(gate or {}), **stamps}
        await clear_floor(
            self.session_id, run_id=self._speech_run_id(), gate=gate,
        )
        await self._cancel_tts(notify=True, reason="barge_in")
        self._finish_turn("barge_in")

    # -------------------------------------------------------- the turn end

    def _request_commit(self) -> None:
        """The endpointer's `send_commit`. Async underneath, so a failure comes
        back through `commit_failed` and a hang through the watchdog."""
        self.marks["commit"] = time.monotonic()
        self._spawn(self._commit(), "voice:commit")
        # TASK 47, AND IT IS THE LAST STATEMENT ON PURPOSE. The commit
        # coroutine is already on the loop's ready queue by the line above, so
        # nothing this instrument does can delay the commit, the final, or the
        # first token. `mark_commit` itself copies nothing and counts nothing:
        # it stores the partial by reference and reads one deque index. This
        # is the only place `TurnEndpointer.latest_text` is still intact --
        # `_reset_turn` clears it inside `_emit`, before `emit_final` runs --
        # so the last partial the commit CUT is captured here or nowhere.
        self.cut.mark_commit(self.endpointer.latest_text)

    async def _commit(self) -> None:
        if self.stt is None:
            self.endpointer.commit_failed(RuntimeError("no STT stream"))
            return
        try:
            events = await self.stt.commit()
        except Exception as exc:  # noqa: BLE001 - rules 1, degraded path
            self.endpointer.commit_failed(exc)
            return
        for event in events:
            # The commit's own events are STT events like any other and are
            # very often the LAST thing heard before a barge: the final that
            # closes a turn arrives here, not through `_on_stt_event`.
            self._note_heard(event)
            if event.kind == "partial":
                await self.send(protocol.partial(event.text))
            else:
                self._note_engine_final(event)

    def _note_vad_frame(self, at_s: float, prob: float, rms: float) -> None:
        """TASK 303: one scored VAD window, to the cut tap and to the clip.

        The cut tap is called FIRST and unconditionally, because it was here
        first and its window has a seal to close; the buffer's note cannot
        raise (a counter and a compare) and is not guarded, for the reason
        `cut.note`'s own docstring gives -- a guard here would hide the one
        thing that would tell us the measure had stopped being taken.
        """
        self.cut.note(at_s, prob, rms)
        self._second_pass_audio.note_vad(prob)
        self._watch_pause(prob)

    # --------------------------------------------- BRIEF 672: the pause

    def _speculates(self) -> bool:
        return bool(self.config.speculate) and callable(
            getattr(self.engine, "speculate", None))

    def _watch_pause(self, prob: float) -> None:
        """One scored window to the pause watch; a pause starts the speculative
        start, his voice going on aborts it. Never raises into the VAD tap."""
        if not self._speculates():
            return
        try:
            ep = self.endpointer
            kind = self._pause_watch.feed(
                prob, open_=ep._speech_start_at is not None and not ep.committing)
            if kind == speculate_mod.PAUSE:
                self._spec_gen += 1
                self._spawn(self._speculate(self._spec_gen), "voice:speculate")
            elif kind == speculate_mod.RESUME:
                self._spec_gen += 1
                self._abandon_speculation(spec_causes.CAUSE_MORE_SPEECH)
        except Exception:  # noqa: BLE001 - the speculation is never the turn
            log.debug("voice: the pause watch failed", exc_info=True)

    def _abandon_speculation(self, cause: str) -> None:
        if not self._spec_live:
            return
        self._spec_live = False
        abandon = getattr(self.engine, "abandon_speculation", None)
        if callable(abandon):
            with contextlib.suppress(Exception):
                abandon(self.session_id, cause)

    async def _speculate(self, gen: int) -> None:
        """His words so far, as the commit would make them: the second listen
        on the clip up to the pause (`UtteranceBuffer.peek`, nothing taken),
        then the name fix-up, then the engine's `speculate`. A resume or a
        newer pause during the second listen drops this one."""
        from ..turn import Turn, fixups

        try:
            partial = self.endpointer.latest_text
            if not has_speech(partial):
                return
            text = partial
            if self.config.second_pass:
                buf = self._second_pass_audio
                clip = buf.peek()
                result = await second_pass.transcribe(
                    clip, partial,
                    url=self.config.second_pass_url,
                    api_key=self.config.second_pass_key or None,
                    deadline_ms=self.config.second_pass_deadline_ms,
                    model=self.config.second_pass_model,
                    post=second_pass.post_for(self.config.second_pass_language),
                    peak_prob=buf.peak_prob,
                    vad_threshold=self.config.vad_threshold,
                    first_partial_s=buf.first_partial_s(len(clip)),
                    #: BRIEF 782: the commit's rule, on the span the VAD
                    #: holds at this pause, so a brief turn speculates on
                    #: the text its commit will carry.
                    voiced_s=getattr(self.endpointer, "_voiced_s", 0.0) or None,
                    first_stands_under_s=second_pass.first_stands_under_s(
                        getattr(self.engine, "store", None)),
                )
                if result.committed_nothing:
                    return
                text = result.text
            if gen != self._spec_gen or self.closed or not has_speech(text):
                return
            fields = frame_fields(reduce_words(tuple(self._turn_words)), self._turn_epoch)
            if not fields and self._spec_speaker_hint is not None:
                #: BRIEF 683: no tags yet (they come with the final): the
                #: socket's last ones, as the guess the commit checks.
                fields = {"speaker": self._spec_speaker_hint[0],
                          "speaker_epoch": self._spec_speaker_hint[1]}
            turn = Turn(text=text, session_id=self.session_id,
                        speaker=fields.get("speaker"),
                        speaker_epoch=fields.get("speaker_epoch"),
                        trigger="voice", via="voice")
            fixups.fix_turn(turn)
            if await self.engine.speculate(turn):
                self._spec_live = True
        except Exception:  # noqa: BLE001 - the speculation is never the turn
            log.debug("voice: the speculative start failed", exc_info=True)

    def _speculation_final(self, text: str, rejected: bool) -> None:
        """The final is known: a speculation on other words, or on a final
        that will not be a turn, is aborted before the Pi's round trip."""
        if not self._spec_live:
            return
        if rejected or not has_speech(text):
            self._abandon_speculation(spec_causes.CAUSE_REFUSED)
            return
        self._spec_live = False
        check = getattr(self.engine, "speculation_final", None)
        if callable(check):
            with contextlib.suppress(Exception):
                check(self.session_id, text)

    def _take_stt_source(self) -> dict[str, Any] | None:
        """The second-pass block, and this session no longer has it.

        TASK 108 B.7. **Taken, not read**, and the difference is the whole
        defect: the block is set on the turn that ran a second pass, and if a
        later row merely READS it, a turn that never called the second pass
        publishes the previous turn's numbers under its own timestamp. gx10-1
        found exactly that -- `stt_source='second_pass'` and
        `second_pass_ms=113.9` identical on a 16:48Z voice turn and on
        wake-triggered turns at 17:20Z and 17:24Z that had no speech at all.

        Same family as the `_audio_run_id` fallback results 95 removed: a
        value that survives its turn ON PURPOSE, consulted by a turn it does
        not belong to. The fix is the same one -- take it with the turn, so
        the next turn can only find `None`.
        """
        block, self._stt_source = self._stt_source, None
        return block

    async def _maybe_second_pass(self, text: str) -> str:
        """Re-read the committed utterance, or return `text` unchanged.

        The row records the SOURCE, the latency, both char counts, whether
        they differ and, since 2026-12-03 (decision 107), both texts.

        BRIEF 800: `_first_lost` (set by `_emit_final`, taken here) -- the
        first listen's socket ended or its commit failed after speech was
        heard; the second listen is the turn's reading
        (`second_pass.RULE_FIRST_LOST`) and the row's `first_pass_lost` says
        how it settled.
        """
        first_lost, self._first_lost = self._first_lost, False
        # TASK 297: READ BEFORE THE TAKE. All three describe the clip being
        # taken, and `take` resets the buffer, so a read after it would
        # report the NEXT clip's zeros under this turn's timestamp -- the
        # `_take_stt_source` fault one method above, in miniature.
        # TASK 303: SEAL FIRST. The no-onset bound drops bytes off the head,
        # so it moves `lead_s` and `seconds` -- it has to run above the read
        # for the same reason the read runs above the take. `seal` names which
        # of the three left bounds applied and that name goes on the row.
        bound = self._second_pass_audio.seal()
        peak_prob = self._second_pass_audio.peak_prob
        lead_s = self._second_pass_audio.lead_s
        clip_s = self._second_pass_audio.seconds
        #: BRIEF 437: the arrival of the clip's first frame, read above the
        #: take like `seconds` -- the clip ring's `<turn_started_utc>` and the
        #: row's. 428's take-time-minus-length stamp is gone.
        clip_started_wall = self._second_pass_audio.started_wall
        #: BRIEF 746: the first partial's arrival from the clip's start, and
        #: the pre-roll the onset used -- read above the take, like the rest.
        first_partial_s = self._second_pass_audio.first_partial_s()
        pre_roll_used = self._second_pass_audio.pre_roll_used
        #: BRIEF 782: the utterance's voiced span as the VAD held it, kept by
        #: the endpointer past its reset (`None`: none measured), read before
        #: the first await like the rest.
        voiced_s = getattr(self.endpointer, "last_voiced_s", None)
        pcm = self._second_pass_audio.take()
        truncated = self._second_pass_audio.truncated
        self._second_pass_audio.truncated = False
        if not self.config.second_pass:
            return text
        result = await second_pass.transcribe(
            pcm, text,
            url=self.config.second_pass_url,
            api_key=self.config.second_pass_key or None,
            deadline_ms=self.config.second_pass_deadline_ms,
            model=self.config.second_pass_model,
            #: BRIEF 883: the switch; `_post` itself while it is unset.
            post=second_pass.post_for(self.config.second_pass_language),
            #: TASK 303: the clip's own speech measure, and the threshold the
            #: VAD scored it against -- from the CONFIG, which is where the
            #: live value is, and not from the module default.
            peak_prob=peak_prob,
            vad_threshold=self.config.vad_threshold,
            first_partial_s=first_partial_s,
            #: BRIEF 782: on a brief utterance the first listen stands; the
            #: console's setting read once, here.
            voiced_s=voiced_s,
            first_stands_under_s=second_pass.first_stands_under_s(
                getattr(self.engine, "store", None)),
            first_lost=first_lost,
        )
        self._stt_source = {
            MARKS_STT_SOURCE: result.source,
            MARKS_SECOND_PASS_MS: result.latency_ms,
            MARKS_STREAMING_CHARS: result.streaming_chars,
            MARKS_SECOND_PASS_CHARS: result.second_pass_chars,
            MARKS_TEXTS_DIFFER: result.differs,
            #: The second pass saw less audio than the streaming model did,
            #: so a difference between them is not evidence about the models.
            MARKS_SECOND_PASS_TRUNCATED: bool(truncated),
            #: TASK 297: the clip's own length and the head the onset trim
            #: dropped in front of it. PRESENT AND ZERO rather than absent
            #: when nothing was dropped: 0.0 says the onset was marked and
            #: found nothing before it, which is a different fact from no
            #: clip at all.
            MARKS_SECOND_PASS_CLIP_S: round(clip_s, 3),
            MARKS_SECOND_PASS_LEAD_S: round(lead_s, 3),
            #: TASK 303: why nothing was committed, `None` on every source
            #: that committed something.
            MARKS_SECOND_PASS_REASON: result.reason,
            #: TASK 303: the clip's highest VAD probability. **`None` is not
            #: `0.0`**: `None` says the VAD scored no frame over this clip
            #: and 0.0 says it scored frames and heard nothing. The refusal
            #: above fires only on the second.
            MARKS_SECOND_PASS_VAD_PEAK: (
                None if peak_prob is None else round(float(peak_prob), 4)),
            #: TASK 303: which of the three left bounds this clip got, so a
            #: `second_pass_lead_s` of 0.0 is no longer two facts under one
            #: value.
            MARKS_SECOND_PASS_BOUND: bound,
            #: A 401 here is a wrong key, not a slow engine.
            MARKS_SECOND_PASS_STATUS: result.http_status,
            #: TASK 285: which engine this turn was sent to, taken from the
            #: RESULT rather than the config, so the row names what the
            #: request carried and not what the config says it would carry.
            MARKS_SECOND_PASS_MODEL: result.model,
            #: BRIEF 428: filled by the clip ring's write when it lands;
            #: `None` until then and whenever nothing is written.
            MARKS_CLIP_PATH: None,
            #: BRIEF 437: when his turn began, the instant the clip is named.
            MARKS_TURN_STARTED_UTC: clip_ring.iso_utc(clip_started_wall),
            #: BRIEF 746: which rule made the text (`None` off the second
            #: listen's own source), the first partial's arrival from the
            #: clip's start (negative: the clip began after it), and the
            #: pre-roll the onset used (`None` with no onset).
            MARKS_SECOND_PASS_RULE: result.rule,
            MARKS_SECOND_PASS_FIRST_PARTIAL_S: (
                None if first_partial_s is None else round(first_partial_s, 3)),
            MARKS_SECOND_PASS_PRE_ROLL_S: pre_roll_used,
            #: Planning 2026-12-03 (decision 107): both listens' texts. The
            #: first is the streaming final this call was handed; the second
            #: is what the second listen returned, `None` when it returned
            #: nothing.
            MARKS_FIRST_TEXT: text,
            MARKS_SECOND_TEXT: result.second_text,
            #: BRIEF 800: `None` unless the first listen was lost.
            MARKS_FIRST_PASS_LOST: (
                second_pass.lost_settle(result) if first_lost else None),
        }
        #: BRIEF 428: AFTER the request, and off the turn's path.
        self._keep_clip(pcm, clip_started_wall, self._stt_source,
                        no_speech=result.committed_nothing)
        if result.committed_nothing:
            # TASK 303: the capture ends here with one countable row and no
            # turn. `text` is the streaming final, which is empty -- that is
            # the condition the refusal fired on -- so `_emit_final`'s
            # `has_speech` guard, which this call has always run ABOVE, now
            # has an empty string to judge instead of the engine's invention.
            log.info("voice: no turn from this capture (%s)", result.reason)
        #: BRIEF 779: the reading the stood text beat, for his turn's tail;
        #: `note` keeps one only when both listens have words and they differ
        #: in them, so a capture that committed nothing (an empty first
        #: listen) keeps none. No branch here: 302's fuse counts them.
        READINGS.note(self.session_id, result.text, text, result.second_text)
        if result.refused_script:
            #: BRIEF 710: counted at the commit, once per turn; the row's
            #: `stt_source` and reason above are the ledger half.
            second_pass.REFUSALS.note()
        if result.used_second_pass and result.differs and result.text != text:
            log.info("voice: second pass replaced the final (%d -> %d chars, "
                     "%.0f ms)", result.streaming_chars,
                     result.second_pass_chars or 0, result.latency_ms or 0.0)
        if first_lost:
            log.info("voice: the first listen was lost; the turn settled %s "
                     "(%d chars)", second_pass.lost_settle(result),
                     len(result.text or ""))
        return result.text

    def _keep_clip(self, pcm: bytes, started_wall: float | None,
                   block: dict[str, Any], *, no_speech: bool = False) -> None:
        """BRIEF 428: the clip the second pass was sent, kept in the ring.

        Called once `transcribe` has returned, so the request has been sent
        before any byte is written. The write runs in a thread on a spawned
        task and the turn does not wait for it; its path goes into `block`
        (this turn's `_stt_source`) when it lands, which is before the row is
        built on any turn that is answered. The knob off or a non-live session
        costs one comparison and spawns nothing. `ClipRing.keep` never raises.

        BRIEF 437: the task is held in `_clip_write` so a final that writes its
        row at once -- a no-speech capture, a rejected final, every final on a
        `drive=0` socket -- waits for it first (`_await_clip_write`), and no
        row says `None` beside a file that exists.
        """
        self._clip_write = None
        cfg = self.config
        if (not cfg.clip_dir or not pcm or started_wall is None
                or not self.live_session_id
                or self.session_id != self.live_session_id):
            return

        async def write() -> None:
            path = await asyncio.to_thread(
                clip_ring.CLIP_RING.keep, pcm, clip_dir=cfg.clip_dir,
                session_id=self.session_id, source=clip_ring.SOURCE_VOICE,
                live_session_id=self.live_session_id, started_wall=started_wall,
                max_n=cfg.clip_max_n, max_mb=cfg.clip_max_mb,
                no_speech=no_speech)
            if path is not None:
                block[MARKS_CLIP_PATH] = path

        self._clip_write = self._spawn(write(), "voice:clip-ring")

    async def _await_clip_write(self) -> None:
        """BRIEF 437: this capture's clip write, landed, before its row.

        Only on a final that submits nothing from this socket, so the turn's
        reply waits on nothing; bounded so a wedged disk cannot hold the row.
        """
        task, self._clip_write = self._clip_write, None
        if task is None or task.done():
            return
        with contextlib.suppress(Exception):
            await asyncio.wait_for(asyncio.shield(task), CLIP_WRITE_WAIT_S)

    def _on_final(self, text: str, reason: str, rejected: bool) -> None:
        """The endpointer's single `emit_final`, once per turn."""
        self.marks["final"] = time.monotonic()
        self._turn_from_partial = bool(getattr(self.endpointer, "last_from_partial", False))
        # BRIEF 388, THE COMMIT LEG: the commit's own answer, ~41 ms after the
        # commit request (invariant 11), and the first moment the turn's words
        # are known when no partial carried enough of them -- "Excuse me." is
        # two words, which rules 4 makes wait for the final. Not on a rejected
        # final: that is no turn of his. Spawned BEFORE `_emit_final`, so the
        # `barge_in` frame is ahead of this turn's `final` on the socket and
        # the body has cancelled the first reply before it submits the turn
        # whose reply must be spoken.
        if not rejected and not self._turn_barged and has_speech(text):
            self._word_barge_task = self._spawn(
                self._maybe_barge_on_words(TRIGGER_COMMIT, text, final=True),
                "voice:barge-words")
        # The next turn starts able to barge, onset or none (case (c)).
        self._turn_barged = False
        self._words_logged = ""
        task = self._spawn(self._emit_final(text, reason, rejected), "voice:final")
        if reason == REASON_FIRST_PASS_LOST:
            #: BRIEF 800: held until `_emit_final` has sent its final (it
            #: clears the hold there); the task's end clears it whatever
            #: raised, and only if no later turn has taken the hold since.
            self._holding_lost_turn = True
            self._lost_hold_task = task

            def _release(done: Any) -> None:
                if self._lost_hold_task is done:
                    self._holding_lost_turn = False
                    self._lost_hold_task = None

            task.add_done_callback(_release)

    async def _emit_final(self, text: str, reason: str, rejected: bool) -> None:
        log.info("voice: turn ended (%s): %r", reason, text)
        # TASK 108: THE SECOND PASS, AND IT ONLY EVER REPLACES THE FINAL.
        # The partials path above is untouched -- onset, barge and the first
        # clause still run off the streaming partials, because they have to
        # happen before this could possibly answer. Fails open in every
        # branch: `transcribe` returns `text` unchanged on a timeout, an
        # error, an empty transcript or no audio.
        # BRIEF 800: on a lost first listen the second listen IS the reading.
        self._first_lost = reason == REASON_FIRST_PASS_LOST
        text = await self._maybe_second_pass(text)
        #: BRIEF 672: the final against the speculation, before anything waits.
        self._spec_gen += 1
        self._pause_watch.reset()
        self._speculation_final(text, rejected)
        # BRIEF 388: the commit leg's barge ends the FIRST reply's row before
        # this turn writes its own fields -- `_turn_text` is the reply's
        # transcript until the line below, and a barge that finished after it
        # would write this turn's words under the barged reply. AFTER the
        # second pass, so the two overlap rather than add; on a turn that did
        # not barge there is nothing to wait for and this costs nothing. On a
        # barged turn it costs the barge's own local work (one frame, the
        # floor, the cancel), which `barge_decide_to_sent_ms` measures.
        task, self._word_barge_task = self._word_barge_task, None
        if task is not None and not task.done():
            with contextlib.suppress(Exception):
                await asyncio.shield(task)
        self._turn_text = text
        # Task 34 D.2. The turn's word tags, reduced once, here, and consumed:
        # the next turn starts with none. `fields` is the contract's four,
        # together or empty -- `protocol.final` refuses a partial set.
        words, self._turn_words = self._turn_words, ()
        epoch, self._turn_epoch = self._turn_epoch, None
        speakers = reduce_words(words)
        fields = frame_fields(speakers, epoch)
        if fields.get("speaker") and fields.get("speaker_epoch"):
            self._spec_speaker_hint = (fields["speaker"], fields["speaker_epoch"])
        self._turn_speakers = speakers if speakers.tagged else None
        if speakers.tagged and not fields:
            # Tagged but unreportable: the words carried no timings, and
            # `speakers[].talk_s` and `turn` are seconds. A partial set is
            # invalid (dependentRequired), so the turn goes out untagged and
            # the reason is on the record rather than in nobody's head.
            log.warning(
                "voice: %d tagged words on epoch %s carried no timings, so the "
                "final cannot carry the diarization set (it is all four or none)",
                len(words),
                epoch,
            )
        elif speakers.split:
            # Part C.2: a contested turn may now bind its majority. The line
            # says which way it went and over what, because the counts are the
            # whole of the argument either way.
            log.info(
                "voice: contested turn on epoch %s (%s, majority %s at %.2f): %s",
                epoch,
                ", ".join(f"{spk}x{count}" for spk, count in speakers.counts),
                speakers.majority,
                speakers.majority_fraction,
                (f"bound to {speakers.speaker}" if speakers.speaker
                 else "it binds nobody"),
            )
        # TASK 48 PART B, INSTRUMENT 3. The commit time, handed across the
        # submit boundary. On the DEPLOYED topology this socket is `drive=0`:
        # it runs the endpointer and emits the `final`, and the **Pi** then
        # submits that transcript back as `chat.send` over `/robot` -- so the
        # commit time is known in this process and the object that reaches the
        # engine is not this one. `turn/committed.py` is where the two are
        # joined, and it is the same shape `heard.HEARD` already uses for the
        # same problem. Results 48 Part A: a turn row's `ts` is its ADMISSION
        # time and 31 of 147 user rows sit >150 ms from any final, so the
        # sequences this task is about cannot be ordered from turn rows.
        commit_mark = self.marks.get("commit")
        if commit_mark is not None:
            #: BRIEF 390: with the words committed, so the submission these
            #: words come back as is keyed by its own commit (`key_for`).
            at = time.time() - (time.monotonic() - commit_mark)
            #: BRIEF 884: the same instant keys this capture's row.
            self._capture_at = at
            COMMITS.note(self.session_id, at, text=text)
        await self.send(protocol.final(text, fields))
        await self.send(protocol.turn_end(fields))
        if not self.drive and not rejected and has_speech(text):
            #: BRIEF 893: the Pi submits these words over `/robot`; their run
            #: may be acked after this socket has closed, and the watcher has
            #: to stay for the socket that replaces it.
            note_final = getattr(self._observer, "note_final_out", None)
            if note_final is not None:
                note_final()
        #: BRIEF 800: the final is out; a failing push may now say so.
        self._holding_lost_turn = False
        if not self.drive or rejected or not has_speech(text):
            # Nothing further happens on this socket for this turn: on the
            # deployed topology (contract 2.3) the reply comes back over
            # `/robot` and is spoken on another socket, so the transcript half
            # of the chain is the whole row.
            #
            # Task 30 Part B.1: two of the three ways in are ends of the turn,
            # and they end it BEFORE any gate sees the text -- so they are
            # named in `GateStack`'s own `name:verdict` shape with `gateway`
            # as the name, and they carry the endpointer's own reason string.
            #
            # But only on a socket that WOULD have submitted. `has_speech` and
            # the endpointer's rejection govern this gateway's `chat.send` and
            # nothing else: the `final` frame has already gone out above, and
            # on a `drive=0` socket -- the deployed microphone, 131 of
            # 2026-09-11's 146 null-run marks rows -- it is the Pi that decides
            # whether that transcript becomes a turn, over `/robot`. Writing
            # "this turn produced no run" from here would be asserting a cause
            # this socket cannot know, which is the exact defect being fixed.
            # A turn the Pi does submit and a gate then drops is recorded by
            # the gate, where the decision actually is.
            if not self.drive:
                pass
            elif rejected:
                self._null_run = why.GateOutcome(
                    gate="gateway:rejected",
                    reason=f"the endpointer rejected the final ({reason})",
                    room=why.RoomSeen(),
                )
            elif not has_speech(text):
                self._null_run = why.GateOutcome(
                    gate="gateway:no-speech",
                    reason=f"no alphanumeric character in the final ({reason})",
                    room=why.RoomSeen(),
                )
            if not has_speech(text):
                #: BRIEF 884: closed with no words: no submission will come
                #: back for it, so the row says so as written, and why.
                block = self._stt_source if isinstance(self._stt_source, dict) else {}
                self._became = (BECAME_EMPTY,
                                block.get(MARKS_SECOND_PASS_REASON)
                                or BECAME_WHY_NO_WORDS)
            #: BRIEF 437: the row is written here, at once, so the clip's
            #: write lands first and the row names the file it kept.
            await self._await_clip_write()
            self._finish_turn("final" if not rejected else "rejected")
            return
        await self.submit_turn(text, speaker=fields.get("speaker"),
                               speaker_epoch=fields.get("speaker_epoch"))

    async def submit_turn(
        self, text: str, *, speaker: str | None = None, speaker_epoch: str | None = None
    ) -> None:
        """Task 09 Part C.5: the `final` as a `chat.send` on the bound session.

        **Task 34 D.2 fixes the second stop.** These two arguments were
        hardcoded `None` here, so a `drive=1` socket wrote `turns.speaker`
        NULL on every turn no matter what the diarizer said -- invisible
        today, because the deployed microphone is `drive=0` and its turn
        reaches the brain as the Pi's `chat.send` instead, but it would have
        made the tag arrive on the wire and die at the store on the very path
        that is meant to replace that one.

        `speaker` is the reduction's answer: one id, or None for a split turn
        (which binds nobody) and for a turn with no tags. `speaker_epoch` goes
        with it and is meaningless without it: the ids are positional and
        session-local, so `(speaker_epoch, speaker)` is the pair that
        identifies a voice, and the epoch is minted per STT socket.
        """
        if self.engine is None:
            return
        from ..turn import Turn, fixups

        self._client_msg_id = secrets.token_hex(16)
        self._cutter = self._new_cutter(driven=False)
        self._span = felt_mood.reply_span()
        self._tag_carry = ""
        self._at_head = True
        self._reply_head = True
        self._turn_text = text
        self._turn_run_id = None
        self._run_done = False
        progress = self._progress_if_speaker()
        if progress is not None:
            progress.reset()
        self.marks["submit"] = time.monotonic()
        turn = Turn(
            text=text,
            session_id=self.session_id,
            speaker=speaker,
            speaker_epoch=speaker_epoch,
            client_msg_id=self._client_msg_id,
            trigger="voice",
            via="voice",
            # Task 30 Part B: this socket owns the turn's end, so it owns the
            # `turn_null_run` row -- it is the only submitter that will have
            # the `turn_marks` row id to join it to.
            records_null_run=True,
            # This submitter is in the same object as the endpointer, so it
            # does not need the registry: it hands the commit time over on the
            # turn and `commit_source` reads `body`.
            committed_at=COMMITS.take(self.session_id),
        )
        # TASK 45: the other voice submitter. `body/server.py`'s `chat.send`
        # is the deployed path today (the microphone is `drive=0`), but this
        # socket is the one meant to replace it, so the name fixup is applied
        # on both -- once each, never twice on one turn, because a turn takes
        # exactly one of the two routes. `self._turn_text` above keeps the
        # pre-fixup words on purpose: it is what the gateway's own marks and
        # the barge-in record were measured against.
        fixups.fix_turn(turn)
        # TASK 95 PART C: the turn object is assembled and fixed up; nothing
        # has been sent.
        self.marks["turn_built"] = time.monotonic()
        outcome = await self.engine.submit(turn)
        # TASK 95 PART C: the submit call has returned. This is not the byte
        # leaving the socket -- it includes whatever the engine does before it
        # acks -- and the mark's comment in `marks.py` says so.
        self.marks["request_sent"] = time.monotonic()
        if _dropped(outcome):
            # A gate said no. The engine acked with `run_id: null` and there
            # will be no terminal frame, so nothing else would ever close this
            # turn's record -- before this the marks sat in the dict and bled
            # into the next turn's row, and the drop itself was invisible.
            # `GateStack` stamped the turn with the deciding gate's own name
            # and reason on its way out.
            self._null_run = turn.gate_outcome
            self._finish_turn("gate_drop")

    # ----------------------------------------------------- the brain's side

    async def _pump_brain(self) -> None:
        """Read this session's broadcast frames and turn deltas into speech."""
        client = self._hub_client
        while not self.closed:
            frame = await client.get()
            if not isinstance(frame, dict):
                return  # the hub's close sentinel
            try:
                await self._on_brain_frame(frame)
            except Exception:  # noqa: BLE001
                log.exception("voice: handling a %s frame failed", frame.get("type"))

    async def _on_brain_frame(self, frame: dict[str, Any]) -> None:
        kind = frame.get("type")
        if kind == "user_message_ack":
            if frame.get("client_msg_id") == self._client_msg_id:
                self._run_id = frame.get("run_id")
                self._turn_run_id = self._run_id
            return
        if frame.get("run_id") != self._run_id or self._run_id is None:
            return
        if kind == "assistant_delta":
            self.marks.setdefault("first_delta", time.monotonic())
            await self._on_delta(str(frame.get("text") or ""))
        elif kind == "run_state":
            await self._on_terminal(str(frame.get("state") or ""))

    async def _on_delta(self, text: str) -> None:
        """One delta, with a **split tag re-joined before the strip sees it**.

        `head` is the reply's head, not the delta's: it survives until the
        first delta with anything in it, because a `SAY:` prefix on a reply
        that opens with whitespace is still a prefix. Since brief 788 it is
        "this chunk starts a line" (`at_line_start_after`), and a line-start
        `SAY:` still arriving is carried like a split tag (`open_say_at`).

        **Task 32.** A split `[EMOTION:x]` WAS the same limitation and is no
        longer, because Ryan can hear it. `parse_tags` runs per delta, so on
        run `rc6c907da4b13` it was handed `"Ryan. [E"` and then `"MOTION:foc"`
        and matched neither; the tag stayed in the text as prose and the
        speaker said it -- clauses 6, 9 and 10 of that reply each OPEN with a
        literal `[EMOTION:...]`, and clause 0 was the string
        `'Ryan. [EMOTION:'` because the forced cut then fell on the colon
        inside it.

        So the text after the last unmatched `[` (`open_tag_at`, one
        definition, shared with `ClauseCutter.cuttable`) is carried into the
        next delta instead of being parsed, and the tag reaches `parse_tags`
        whole -- stripped as normal, and its `[EMOTION:x]` arms the span it was
        always meant to arm. Nothing is lost if the `]` never comes:
        `_flush_tag_carry` speaks the carry as ordinary text at the end of the
        run, because `[` is a character a reply may simply contain.

        **Brief 400.** The same carry is what holds a split `[whi` + `sper]`
        until it closes, so `parse_delta` strips the unknown bracket whole and
        counts it (`BRACKET_COUNTS`, `/health.voice.unknown_tags`).
        """
        # BRIEF 679 (2): request 2's first delta, raw (tags included).
        self._handover.decoded(len(text or ""))
        text = self._tag_carry + (text or "")
        self._tag_carry = ""
        start = open_tag_at(text)
        if start is None:
            #: BRIEF 788: a line-start `SAY:` still arriving (`\nSA` + `Y:`)
            #: is held the same way, so the owner sees the cue whole.
            #: BRIEF 792: and a history label still arriving at the reply's
            #: head (`Ry` + `an: ...`).
            start = open_say_at(text, self._at_head, self._head_labels())
        if start is not None:
            self._tag_carry, text = text[start:], text[:start]
        await self._consume_delta(text)

    def _head_labels(self) -> Any:
        """BRIEF 792: the history's labels (`history.head_labels`, its one
        owner) while the reply is still at its head, else None."""
        return head_labels(self.session_id) if self._reply_head else None

    async def _flush_tag_carry(self) -> None:
        """The run ended with an unmatched `[`: it was prose, so speak it.

        The carry's second release condition, and the reason a literal `[` is
        never swallowed. Called from `_on_terminal`, before the cutter's own
        terminal flush, so the text is in the cutter when that flush runs.
        """
        carry, self._tag_carry = self._tag_carry, ""
        if carry:
            await self._consume_delta(carry)

    async def _consume_delta(self, text: str) -> None:
        """Strip the tags and the cues, arm the emotion span, cut, and speak.

        `_on_delta` minus the tag carry, so the carry's own release
        (`_flush_tag_carry`) takes exactly the same path and there is one copy
        of what a delta does.
        """
        labels = self._head_labels()
        speech, tags, brackets = parse_delta(text, head=self._at_head, labels=labels)
        #: BRIEF 792: a reply that opens with a history label drops it -- a
        #: reply of nothing else says nothing.
        self._reply_head = still_reply_head(text, self._reply_head, labels)
        if self._speaks and (brackets or tags):
            # BRIEF 400: counted where it is kept from the speaker, once per
            # reply (a `speak=0` socket parses the same text and says none of
            # it). `/health.voice.unknown_tags` and `unknown_args`.
            BRACKET_COUNTS.note(brackets, tags)
        progress = self._progress_if_speaker()
        if progress is not None:
            # Part D: the buffer is the speakable text, so the tag and cue
            # strip happens first -- `[EMOTION:curious]` is never spoken.
            progress.note_emitted(speech)
        #: BRIEF 788: `head` is "this chunk starts a line": the reply's head,
        #: and every chunk after a line break, so a `SAY:` on any line is
        #: dropped by the owner (`mind.words.words_for_him`).
        self._at_head = at_line_start_after(text, self._at_head)
        for tag in tags:
            if tag.is_emotion:
                self._span.arm(tag.param)
        if not self._speaks:
            # `?speak=0`: this socket submitted the turn and has already
            # forwarded the transcript half of it. The reply is the driven
            # socket's to speak, so nothing is cut and no `audio.*` is owed --
            # the row simply ends with `first_delta` and no `first_clause`.
            return
        # TASK 44: the anchor axis. This is the text the cutter is fed, and it
        # is the SAME text `body/emotion.py` measured the tag's offset against
        # (`parse_marks`, same strip, same collapse, same `head`). Appended
        # before the feed so a clause cut out of this very delta can be located
        # in it. Per reply, and cleared with everything else in `_finish_turn`.
        self._anchor_text += speech
        for clause in self._cutter.feed(speech):
            await self._speak_clause(clause)
        if self._cutter.cuts >= 1 and self._cutter.buffer.strip():
            # BRIEF 679 (2): the second sentence's first spoken character is
            # in the cutter (tags never reach it). Once per reply.
            self._handover.spoke()

    async def _on_terminal(self, state: str) -> None:
        """The run's one terminal frame ends the TTS stream (Part C.5).

        Task 32: the tag carry goes in FIRST. An unmatched `[` that the model
        never closed is prose, and the end of the stream is where the cutter's
        hold-back releases too, so both halves of the hold-back end here in the
        same flush and nothing a reply contained is dropped.
        """
        await self._flush_tag_carry()
        for clause in self._cutter.flush(EMIT_END_OF_STREAM):
            await self._speak_clause(clause)
        self._run_id = None
        self._run_done = True
        if state in ("aborted", "error"):
            await self._cancel_tts(notify=True, reason=state)
            self._finish_turn(state)
            return
        # The reply is complete; the row waits for the queue to drain, or is
        # written here when there was nothing to speak.
        await self._maybe_finish_turn("audio_end")

    async def _speak_clause(self, clause: str) -> None:
        """One clause from this session's cutter, on its way to the queue.

        `clause` is a `tts.Clause` -- a `str` that also knows which call cut
        it -- so the emitter's name reaches `_TtsItem` and then the trace row
        without a second argument at either of the three call sites.
        """
        if self._tts_failed or self._driven_done:
            return
        if self._cutter.cuts == 1:
            # BRIEF 679 (2): clause 0 has left the cutter; request 2's first
            # delta is the next one (a no-op for every later clause).
            self._handover.clause0_cut()
        span = self._clause_span(clause)
        instruct = self._span.instruct()
        self._span.advance(clause)
        self.marks.setdefault("first_clause", time.monotonic())
        await self._enqueue(clause, instruct, emit_reason_of(clause), span)

    # ------------------------------------------------------- the audio anchor

    def _clause_span(self, clause: str) -> tuple[int, int]:
        """Where this clause sits on the reply's spoken-character axis.

        TASK 44. Every clause the cutter emits is a CONTIGUOUS slice of the
        text it was fed -- `_cut` takes `buffer[: index + 1].strip()` and
        `flush` takes `buffer.strip()`, and a strip removes ends and nothing
        else -- so the clause can simply be found in `_anchor_text`, searching
        forward from the end of the clause before it. The forward cursor is
        what makes a reply that says the same three words twice map each
        occurrence to its own clause.

        `find` returning -1 cannot happen for a clause this session cut, and
        the fall-back is the cursor rather than an exception for the reason
        every other line on this path has one: **a reply is never lost over an
        expression.** A span that is merely adjacent anchors the tag to the
        next clause, which is a timing error of one clause; a raise here would
        be silence.
        """
        text = str(clause)
        start = self._anchor_text.find(text, self._anchor_cursor)
        if start < 0:
            start = self._anchor_cursor
        end = start + len(text)
        self._anchor_cursor = end
        return start, end

    def _offer_anchor(
        self,
        run_id: str,
        tag: str,
        spoken_offset: int,
        emit: Callable[[int | None], None],
    ) -> bool:
        """`anchors.AnchorSink`: take one tag's position, or decline it.

        Declining is not a failure -- the tap emits the frame at once with no
        `anchor_samples`, which is the behaviour of every build before task 44
        (`anchors.py`, "the handoff is an offer, never a command"). This
        declines when there is nothing to anchor TO: a socket that is closing,
        one that speaks nothing, one whose reply has already terminated or
        failed, and a tag for a run that is not the one this socket is
        speaking.

        The run check matters because the tap watches the whole session
        broadcast and this socket speaks one reply of it. It accepts **this
        socket's current reply OR the observer's current run**, and nothing
        else: the offer for run *n+1* arrives while reply *n* is still
        draining, which is the whole point.

        **WHAT STOPPED GUARDING HERE, 2026-09-18, AND WHY.** `_driven_done`
        and `_tts_failed` are PER-REPLY state, reset by `_begin_reply` -- and
        `_begin_reply` runs inside the next reply's driven `tts` request,
        which arrives AFTER the tap has already offered that reply's first
        tag. So at run *n+1*'s offset-0 tag they still held reply *n*'s
        ending, and the offer was declined for a reply that had not begun.
        The same shape sank `_speech_run_id` here: it falls back to
        `_audio_run_id`, which is set at audio start and deliberately never
        cleared at a terminal (`:187`, `:904`), so `mine` was still run *n*.
        Three live replies on one socket, `anchored 0, immediate 3`.

        The rule now: **the anchor for the session's current run is accepted
        before the reply's request arrives**, and what the reply's own end
        does with a held anchor is the business of `_flush_anchors` and
        `_release_anchors`, not of the offer.

        `_speaks` still guards, and is NOT one of the three: a socket that
        synthesises nothing has no sample counter to date against, so taking
        an offer there would hold a frame that can never be dated. In service
        it is never the decliner -- the sink is only registered from a driven
        attach, where `driven` is already True (`:793-799`).
        """
        if self.closed:
            return self._decline("closed", run_id, None, tag)
        if not self._speaks:
            return self._decline("not_speaks", run_id, None, tag)
        mine = self._speech_run_id()
        if not self._anchor_run_ok(run_id):
            return self._decline("run_mismatch", run_id, mine, tag)
        if len(self._pending_anchors) >= MAX_PENDING_ANCHORS:
            # The tap's own `MAX_FRAMES_PER_RUN` is 16 and this is twice it, so
            # reaching this is the tap's bound having been raised or a second
            # run's tags arriving on this socket. Declining hands the frame
            # back to the immediate path rather than growing a list.
            return self._decline("cap", run_id, mine, tag)
        anchor = _Anchor(str(run_id or ""), str(tag), int(spoken_offset), emit)
        if anchor.run_id != self._first_tag_run:
            # BRIEF 662 PART 5, on Ryan's word: "Only the first one would get
            # pulled to the front." The reply's FIRST tag is never held to its
            # character offset: known before the reply's first sample has gone
            # out it fires AT that sample (anchor 0); known after, it fires at
            # once. Every later tag is dated where it stands, as before.
            # Nothing here waits on anything, so speech never waits on a tag.
            self._first_tag_run = anchor.run_id
            if self._first_audio_out(anchor.run_id):
                self._fire_on_arrival(anchor)
                return True
            anchor.offset = 0
            if self._anchor_is_this_reply(anchor) and self._clause_index >= 0:
                # Clause 0 of this reply has already passed its start, so the
                # start path will not see offset 0 again: date it at the
                # reply's first sample now. The body holds it until its device
                # position leaves zero, which is that sample being heard.
                self._emit_anchor(anchor, 0, "first")
                return True
        self._pending_anchors.append(anchor)
        return True

    def _first_audio_out(self, run_id: str) -> bool:
        """Has this run's first PCM already gone to the socket?"""
        return (
            "first_audio" in self.marks
            and self._audio_run_id is not None
            and str(self._audio_run_id) == run_id
        )

    def _fire_on_arrival(self, anchor: _Anchor) -> None:
        """BRIEF 662: the reply's first tag, arriving after first audio. It
        goes now, unanchored -- the body applies it on receipt."""
        try:
            anchor.emit(None)
        except Exception:  # noqa: BLE001 - an expression never breaks a reply
            log.exception("voice: emitting [EMOTION:%s] on arrival failed", anchor.tag)
            return
        self._anchor_log.append({
            "tag": anchor.tag,
            "run_id": anchor.run_id,
            "char_offset": anchor.offset,
            "clause": self._clause_index,
            "anchor_samples": None,
            "how": "first_on_arrival",
            "sent_at": time.monotonic(),
        })

    def _anchor_run_ok(self, run_id: str | None) -> bool:
        """Is this tag's run one this socket can still date?

        Two runs qualify and they are not the same one: the reply this socket
        took (`_turn_run_id`, bound at its first text) and the run the session
        is having now (`_observer.run_id`, bound at the ack). The second is the
        one that makes the reply-1 and the reply-*n+1* cases work -- the tag is
        offered before this socket has been asked to speak the run it belongs
        to, so there is nothing but the observer to recognise it by.

        **`_audio_run_id` is deliberately not consulted.** It survives a
        terminal on purpose so a late cancel can name the reply that just
        ended, and reading it here is exactly what declined replies 2 and 3.
        """
        if not run_id:
            return True
        if self._turn_run_id and str(run_id) == str(self._turn_run_id):
            return True
        current = self._observer.run_id if self._observer is not None else None
        if current and str(run_id) == str(current):
            return True
        # Neither binding exists: a socket with no reply and no observer has
        # nothing to contradict the offer with, and declining would be a guess.
        return not (self._turn_run_id or current)

    def _decline(
        self, reason: str, run_id: str | None, mine: str | None, tag: str
    ) -> bool:
        """Count the guard that declined, name it in the journal, answer False.

        **One line, and it carries every field the answer needs**, because the
        night of 2026-09-18 spent four separate reads deciding between "no
        socket was listening" and "the socket said no" -- and the answer was
        both, at two different levels. The counter is on `/health`
        (`anchors.declines`); this is its journal half, so the next decline is
        answerable from one line.
        """
        ANCHORS.note_decline(reason)
        log.info(
            "voice: socket %s declined [EMOTION:%s] for run %s -- %s "
            "(mine=%s driven=%s drive=%s speak=%s pending=%d)",
            self.socket_id, tag, run_id or "?", reason, mine or "-",
            self.driven, self.drive, self.speak, len(self._pending_anchors),
        )
        return False

    def _release_anchors(self, run_id: str | None = None) -> None:
        """A run ended and this socket is not speaking it: give its tags back.

        TASK 44, the terminal half of the ruled fix. An anchor taken for a run
        whose driven `tts` request never arrived -- a reply that failed, a
        cancel, a barge that ended the run before the shell asked for it -- has
        no audio coming to be dated against. It goes out UNDATED here, at the
        instant that becomes known, which is the fall-back the tap would have
        taken at the offer moved to the moment the answer is real. Nothing is
        lost and nothing hangs.

        The run this socket IS speaking is not touched: its held tags belong to
        `_flush_anchors`, which dates them at the end of its audio. `run_id`
        of None means "every run that is not this socket's own".
        """
        keep: list[_Anchor] = []
        release: list[_Anchor] = []
        speaking = str(self._turn_run_id or "")
        for anchor in self._pending_anchors:
            ends = run_id is None or anchor.run_id == str(run_id)
            if ends and (not speaking or anchor.run_id != speaking):
                release.append(anchor)
            else:
                keep.append(anchor)
        self._pending_anchors = keep
        if not release:
            return
        self.anchors_released += len(release)
        for anchor in release:
            try:
                anchor.emit(None)
            except Exception:  # noqa: BLE001 - an expression never breaks a reply
                log.exception("voice: releasing [EMOTION:%s] undated failed",
                              anchor.tag)
        log.info(
            "voice: socket %s released %d emotion frame(s) undated -- run %s "
            "ended without this socket speaking it",
            self.socket_id, len(release), run_id or "?",
        )

    def _emit_anchor(self, anchor: _Anchor, samples: int, how: str) -> None:
        """Send one held `emotion` frame, dated, and record what it was dated at.

        Never raises: the tap's `emit` goes to the body broadcast, and a body
        socket that is gone must not end the clause that was speaking when it
        went.
        """
        at = max(0, int(samples))
        sent = self._pcm_bytes // 2
        if at > sent:
            # BRIEF 662b: never past the audio actually sent -- the body can
            # only reach a sample it was given.
            self.anchors_capped += 1
            at = sent
        try:
            anchor.emit(at)
        except Exception:  # noqa: BLE001 - an expression never breaks a reply
            log.exception("voice: emitting [EMOTION:%s] at %d samples failed",
                          anchor.tag, at)
            return
        self._anchor_log.append({
            "tag": anchor.tag,
            "run_id": anchor.run_id,
            #: The tag's position in the spoken text, and the clause it fell
            #: in. Results 44: "one actionable field on the wire; clause index
            #: and char offset go on the brain's ledger row."
            "char_offset": anchor.offset,
            "clause": self._clause_index,
            "anchor_samples": at,
            #: `start` is exact, `interpolated` is the approximation, `flush`
            #: is a tag past the last clause dated at the end of the reply;
            #: `first` is brief 662's first tag dated at the reply's first
            #: sample (`first_on_arrival`, its unanchored twin, is written by
            #: `_fire_on_arrival`).
            "how": how,
            "sent_at": time.monotonic(),
        })

    def _resolve_anchors_at_start(self, item: _TtsItem, base: int) -> None:
        """Every tag at or before this clause's first spoken character.

        **This is the exact half of the restoration.** `base` is
        `_pcm_bytes // 2` at the instant this clause's first PCM goes out, and
        in driven mode there is exactly one `audio.start` per reply
        (`_begin_audio`), so it IS the clause's sample offset from
        `audio.start` -- inter-clause pause silence included, because
        `_silence` goes through `_send_frames` and the same counter.

        `<=` and not `==`: see `ANCHOR_START_SLACK`. It also sweeps up a tag
        left behind by a clause that synthesised to nothing (contract
        ambiguity 10), which bought no audio and so moved no anchor.
        """
        limit = item.span_start + ANCHOR_START_SLACK
        keep: list[_Anchor] = []
        for anchor in self._pending_anchors:
            if not self._anchor_is_this_reply(anchor):
                # A tag for the NEXT run, taken before its request arrived.
                # This reply's clause offsets are a different axis; it waits
                # for `_begin_reply` to make its run the one being spoken.
                keep.append(anchor)
            elif (anchor.offset < item.span_start
                  and self._clause_end_samples is not None):
                # BRIEF 662b: a tag in the gap BEFORE this clause's first
                # character -- after the last one of the clause before, a
                # blank line included -- belongs to that clause's end: its
                # last sample sent, not this clause's start after the pause.
                self._emit_anchor(anchor, self._clause_end_samples, "clause_end")
            elif anchor.offset <= limit:
                self._emit_anchor(anchor, base, "start")
            else:
                keep.append(anchor)
        self._pending_anchors = keep

    def _resolve_anchors_in_clause(
        self, item: _TtsItem, base: int, end_samples: int
    ) -> None:
        """Every tag INSIDE this clause, interpolated. **The approximation.**

        THIS IS THE ONE INEXACT PART OF THE WHOLE CHANGE, and it is named here
        rather than discovered later. A clause is one TTS request: the gateway
        learns how many samples it produced only when it has produced them, so
        a tag standing between two of its words cannot be dated exactly by
        anything short of splitting the clause and synthesising each half --
        which the old app considered and rejected, in writing, because it
        changes the prosody and adds a synthesis boundary at every tag
        (`RRRobot/robot/src/rrrobot/audio_subprocess.py:557-565`).

        So the tag is placed by CHARACTERS: `base + clause_samples *
        chars_before / chars_total`. Characters are not uniform in duration --
        a comma's pause and a long vowel are both one character -- so the
        placement is wrong by however much this clause's speech deviates from
        an even rate across it. The error is bounded by the clause: at
        `LATER_CUT_MAX_CHARS` and ordinary speech a whole clause is a couple of
        seconds, and a realistic worst case for a tag in the middle of one is
        in the low hundreds of milliseconds -- against the SECONDS the
        text-timed frame is out by today.

        It is emitted at clause END, because that is when `clause_samples` is
        final. The frame therefore still goes out ahead of the sound it marks,
        for the same reason every other frame does: the gateway synthesises
        faster than the robot plays, so by the time clause *k* has finished
        sending, the speaker is still inside an earlier one.

        `end_samples` is taken BEFORE the clause's trailing `pause_ms`
        silence: the pause is not this clause's text and interpolating a
        character position across it would push every mid-clause tag late.
        The pause is still counted in the NEXT clause's `base`, which is the
        `start` path's business and is exact there.
        """
        if not self._pending_anchors:
            return
        total = item.span_end - item.span_start
        span = max(0, end_samples - base)
        keep: list[_Anchor] = []
        for anchor in self._pending_anchors:
            if not self._anchor_is_this_reply(anchor):
                keep.append(anchor)
            elif anchor.offset < item.span_end and total > 0:
                before = max(0, anchor.offset - item.span_start)
                self._emit_anchor(
                    anchor, base + round(span * before / total), "interpolated"
                )
            else:
                keep.append(anchor)
        self._pending_anchors = keep

    def _anchor_is_this_reply(self, anchor: _Anchor) -> bool:
        """Is this held tag part of the reply this socket is speaking now?

        TASK 44 (2026-09-18): held anchors are keyed by `run_id` and OUTLIVE
        `_begin_reply`, because the offer for run *n+1* lands while reply *n*
        is still draining. Only the run being spoken may be dated against this
        reply's clause offsets and flushed at its end; the next run's tags wait
        for the attach that begins it, and `_release_anchors` catches them if
        that attach never comes.
        """
        run = self._turn_run_id
        return not anchor.run_id or not run or anchor.run_id == str(run)

    def _flush_anchors(self, how: str) -> None:
        """Date whatever is left at the reply's own end, or drop it.

        Two callers and they are not the same event. `_maybe_finish_turn` runs
        when the queue has drained and the run is done: a tag that stood after
        the last clause's text belongs at the end of the audio, which is
        `_pcm_bytes // 2` right now. `_cancel_tts` runs when the audio those
        tags were waiting for is never going to be played -- a barge, an abort,
        a socket closing -- and then the frames are DROPPED, because the shell
        applies an anchor against a device position that stops advancing on a
        cancel, so a frame sent then would either hang for ever or fire against
        the next reply's audio (results 44, "the barge case is the trap").
        """
        pending = [a for a in self._pending_anchors
                   if self._anchor_is_this_reply(a)]
        self._pending_anchors = [a for a in self._pending_anchors
                                 if not self._anchor_is_this_reply(a)]
        if not pending:
            return
        if how == "drop":
            self.anchors_dropped += len(pending)
            log.info("voice: %d held emotion frame(s) dropped with the reply",
                     len(pending))
            return
        # BRIEF 662b: a tag after the reply's last spoken character is dated
        # at the last clause's last sample SENT, before the trailing pause --
        # never at, or past, a sample the body cannot reach before it drains.
        at = self._pcm_bytes // 2
        if self._clause_end_samples is not None:
            at = min(at, self._clause_end_samples)
        for anchor in pending:
            self._emit_anchor(anchor, at, how)

    # -------------------------------------------------------- the record

    async def _maybe_finish_turn(self, reason: str) -> None:
        """End the utterance and write the row once the audio has ended.

        Both ends of the drive path call this and either may be last: the run's
        terminal frame arrives while the queue still has clauses in it, or the
        queue drains while the run is still streaming. The row is written when
        the run is done AND nothing is queued AND no clause is in flight. A
        socket that is not driving turns (the Pi's per-reply TTS socket) never
        sets `_run_done`, and its row is written by `aclose`.

        "No clause is in flight" is `_speech_pending()` and not `_current`
        alone, and it stays a method call after task 84: nine other readers
        ask the same question, and the next part the pipeline grows must be
        added in one place rather than in ten.
        """
        if not self._run_done or self._speech_pending():
            return
        # TASK 44: the run is done, the queue is drained and no clause is in
        # flight, so `_pcm_bytes` is this reply's whole audio -- which is where
        # a tag that stood after the last clause's text belongs. Before
        # `_end_audio`, so the frame is on the socket ahead of the `audio.end`
        # that follows the sound it marks.
        self._flush_anchors("flush")
        if self.driven:
            # Contract v1.1: the reply's one `audio.end`, after the run's
            # terminal and after the last clause's PCM -- and owed even when
            # there was no PCM at all.
            await self._end_audio(force=True)
            if self._observer is not None:
                self._observer.detach(self)
        self._finish_turn(reason)

    def _heard_block(self, run_id: str | None) -> dict[str, Any] | None:
        """**Turn end to first sound, and the tag-to-sound error.** Task 44.

        The gateway has always known when it SENT the first chunk
        (`first_audio`) and never when the listener HEARD anything -- results
        44: "turn end -> first *audible* speech has no stamp anywhere", and the
        `playback` frame that carries the answer "is read by the brain, but
        only for the barge gate and the echo check; no ledger row is written."
        This is the row.

        Two things go on it:

        * **`first_heard`**, added to `marks`, so the existing chain gives
          `eos_to_first_heard_ms` -- the number Ryan described as "2 to 4
          seconds" -- and `first_audio_to_first_heard_ms`, which is everything
          downstream of `send_bytes` and is the segment nobody could see.
        * **`lead_ms` per anchored `emotion` frame**: how far ahead of the
          sound it marks the frame was put on the socket, from this reply's own
          `anchor_samples` and the first-sound stamp. Positive is the claim
          this work relies on -- the gateway runs faster than realtime, so the
          shell holds every frame before its anchor arrives. **A negative one
          refutes it for that reply**, and `lead_ms_min` is where a reader
          looks.

        Returns `None` when the body reported no position at all: the deployed
        app, a `?speak=0` socket, every test double. Absent, never zero.

        **Degrades rather than crashes.** The shell's `first_speech_sample` is
        read if it is there and a position past zero is used if it is not;
        `source` on the block says which, so the two are never confused and a
        missing field is a labelled reading rather than an exception. Never
        raises: the registry is a live gate and a record is never worth a turn.
        """
        try:
            first = PLAYBACK.first_sound(self.session_id, run_id)
        except Exception:  # noqa: BLE001 - the record never breaks a turn
            log.exception("voice: reading the first-sound stamp failed")
            return None
        anchors = list(self._anchor_log)
        if first is None:
            # No evidence of sound. The anchors still go on the row -- what was
            # sent and when it was aimed at is a record in its own right -- but
            # nothing can be said about when it was heard.
            if not anchors:
                return None
            return {
                "source": None,
                "anchors": [
                    {k: v for k, v in a.items() if k != "sent_at"} for a in anchors
                ],
                "anchored": len(anchors),
                "lead_ms_min": None,
                #: BRIEF 662b: the drops and caps go on this row too.
                "dropped": self.anchors_dropped,
                "capped": self.anchors_capped,
            }
        self.marks.setdefault(FIRST_HEARD, first.at)
        if self._first_clip_onset_ms is not None:
            # BRIEF 662: the first AUDIBLE sample. `first_heard` is the first
            # sample the device was handed after the prefill, and on clip 0
            # that is the clause's first SENT sample, which sits this far
            # ahead of its onset (the pre-roll when trimmed, the whole head
            # when not). Derived, on the same clock, never measured twice.
            self.marks.setdefault(
                FIRST_AUDIBLE, first.at + self._first_clip_onset_ms / 1000.0
            )
        # BRIEF 662b: the first sound the ROBOT'S MIC heard, as the body
        # measured it against the same first sample. Absent when it saw none.
        room_ms = PLAYBACK.first_in_room_ms(self.session_id, run_id)
        if room_ms is not None:
            self.marks.setdefault(FIRST_IN_ROOM, first.at + room_ms / 1000.0)
        rate = first.sample_rate or int(
            getattr(self.tts_engine, "sample_rate", 24000) or 24000
        )
        rows: list[dict[str, Any]] = []
        leads: list[float] = []
        for entry in anchors:
            row = {k: v for k, v in entry.items() if k != "sent_at"}
            if rate > 0 and entry["anchor_samples"] is not None:
                # When the anchor becomes audible, on the brain's own clock:
                # the first sample was heard at `first.at`, and the anchor is
                # that many samples further into the same stream.
                audible_at = first.at + entry["anchor_samples"] / float(rate)
                lead = round((audible_at - entry["sent_at"]) * 1000.0, 3)
                row["lead_ms"] = lead
                leads.append(lead)
            rows.append(row)
        return {
            #: `body_stamp` is the shell's own `first_speech_sample` saying
            #: speech reached the device; `brain_arrival` is the same event as
            #: seen from here, from a position past zero and nothing else.
            "source": first.source,
            "sample_rate": rate,
            "samples_at_stamp": first.samples_played,
            #: **THE COMPLAINT'S OWN SIZE.** How much audio of any kind the
            #: device played between `audio.start` and the first word -- the
            #: thinking filler queued ahead of the reply. `None` from a body
            #: that does not send it. On the DEVICE's rate, which is why the
            #: brain converts to ms here rather than carrying raw samples that
            #: a reader would divide by the wrong one (`playback.DEVICE_RATE`).
            "filler_ahead_ms": first.filler_ahead_ms,
            "buffered_at_start_ms": first.buffered_at_start_ms,
            "device_rate": first.device_rate or None,
            "anchors": rows,
            "anchored": len(rows),
            #: The worst lead of the reply. Negative means a frame reached the
            #: shell after its own anchor had already played.
            "lead_ms_min": min(leads) if leads else None,
            "dropped": self.anchors_dropped,
            "capped": self.anchors_capped,
            #: BRIEF 662b: the body's own reading behind `first_in_room`.
            "first_in_room_ms": room_ms,
        }

    def _run_acked_since(self, before: str | None) -> str | None:
        """**The run this turn's final produced, when the socket that took the
        final never gets to name it.** Task 47's null `run_id`.

        On the DEPLOYED microphone `drive=0`: `_emit_final` sends the `final`
        frame and ends the turn on the spot ("nothing further happens on this
        socket for this turn"), and it is the Pi that turns that transcript
        into a turn over `/robot`. So `_turn_run_id` is None at `_finish_turn`
        -- the run does not exist yet -- and the `turn_cut` row (and the
        `turn_marks` row beside it) went out with `run_id: null` on **exactly
        the rows that carry a partial**, which are the rows the cut is
        measured from. A reader joining those rows to `turns` by `run_id`
        matched nothing and read every final as empty.

        The run does exist by the time the row is WRITTEN: `_write_cut_row`
        waits `post_s` plus slack for the window to close, and the ack for
        this final comes back through the hub in a few milliseconds (live,
        2026-09-19: marks row at 05:12:24.292Z, the run at 05:12:24.297Z, the
        cut row at 05:12:24.761Z). `RunObserver.run_id` is the SESSION's
        current run and is set on `user_message_ack`, so it is read twice --
        once at `_finish_turn`, once here -- and only a CHANGE is taken. That
        is what keeps the previous reply's run off this row: the observer's
        run id on its own is the hazard `bench/10/runs/c3-continuous/NOTES.md`
        recorded, where reply *n*'s socket stamped `turn_marks` with run
        *n+1*. Unchanged means no turn came of this final (the Pi did not
        submit it, or a gate dropped it) and the row stays null rather than
        naming somebody else's run -- a miss the reader can see, never a join
        that silently lands on the wrong turn.

        **WHAT IS STILL ASSUMED, AND ITS SIZE.** Any run acked on THIS session
        inside the row's wait (`CUT_WAIT_S`, 0.75 s) would be taken as this
        final's. On the deployed session that window holds the Pi's own
        submission of this very final and nothing else -- an ambient turn on
        another session (`reachy-iv`) has its own observer and cannot reach
        this one -- but a second run raised on `reachy` from elsewhere in that
        three-quarters of a second would be named here. The reader's check is
        the one the row already carries: `turns.text` joined this way must be
        a superset of the partial, and `turn_marks_id` is the per-row identity
        when two rows share a run.
        """
        now = self._observer.run_id if self._observer is not None else None
        if not now or now == before:
            return None
        return str(now)

    async def _write_cut_row(
        self,
        *,
        run_id: str | None,
        acked_before: str | None,
        client_msg_id: str | None,
        reason: str,
        turn_marks_id: int | None,
        word_span: tuple[float, float] | None,
    ) -> None:
        """TASK 47: the `turn_cut` sibling row, written once the window the
        measurement is made of actually exists.

        **The whole of the instrument's work is here**, on a task that starts
        after `_finish_turn` has already written the marks row: the wait, the
        slice, the rounding, the word count and the row. Nothing about it is
        on the audio path and nothing about it is on the turn path.

        THE WAIT IS BOUNDED THREE WAYS and takes the row whichever comes
        first: the tap closes the window (the ordinary case, and the earliest
        instant the measurement exists); the socket closes under it; or
        `CUT_WAIT_S` of wall time passes, which is `post_s` plus a quarter of
        a second of slack for a socket whose audio is late. A window that is
        still short is written short, saying which end fell short -- **it is
        never padded with zeros, because a zero in the RMS series is a claim
        that the microphone went silent, which is the very thing being
        measured.**
        """
        deadline = time.monotonic() + CUT_WAIT_S
        while (
            not self.cut.ready
            and self.cut.pending
            and not self.closed
            and time.monotonic() < deadline
        ):
            await asyncio.sleep(CUT_POLL_S)
        self._emit_cut_row(
            run_id=run_id,
            acked_before=acked_before,
            client_msg_id=client_msg_id,
            reason=reason,
            turn_marks_id=turn_marks_id,
            word_span=word_span,
        )

    def _emit_cut_row(
        self,
        *,
        run_id: str | None,
        acked_before: str | None,
        client_msg_id: str | None,
        reason: str,
        turn_marks_id: int | None,
        word_span: tuple[float, float] | None,
    ) -> None:
        """Take the window and write the row. The synchronous half, so a
        socket that is closing writes its last turn's row inline rather than
        losing it to `aclose`'s cancel of every spawned task."""
        cut = self.cut.take()
        if cut is None or self.ledger is None:
            return
        try:
            self.ledger(
                build_turn_cut_row(
                    cut,
                    session_id=self.session_id,
                    socket_id=self.socket_id,
                    run_id=run_id or self._run_acked_since(acked_before),
                    client_msg_id=client_msg_id,
                    reason=reason,
                    turn_marks_id=turn_marks_id,
                    word_span=word_span,
                )
            )
        except Exception:  # noqa: BLE001 - the ledger never breaks a turn
            log.exception("voice: writing the turn_cut row failed")

    def _finish_turn(self, reason: str) -> None:
        """One `ledger` row, `source='gateway'`, event `turn_marks`, then reset
        -- and, with `BRAIN_TTS_TRACE=1`, a second one, event `tts_trace`.

        Never raises: the record is a record, and a store that is missing or
        wedged must not take the voice path down with it. An empty `marks`
        means nothing happened on this socket, and nothing is written.
        """
        reason, self._end_reason = self._end_reason or reason, None
        # TASK 75 PART B.2: the falling edge. Here and not in
        # `_maybe_finish_turn`, because `aclose` and the undriven path reach
        # the end of a reply through this method and not through that one.
        #
        # BRIEF 327 CLAUSE 2: **AND BECAUSE `aclose` REACHES IT HERE, THIS IS
        # WHERE `socket_closed` BELONGS.** `row_keys.SPEAKING_REASON_CLOSED` is
        # one of the four closed words of the speaking row's `reason` and had NO
        # WRITER until this brief, so a reply whose socket went away mid-speech
        # fell under `reply_drained` -- "the reply finished" -- and 326's
        # consumer OPENED a four-second outcome window on speech nobody heard
        # the end of. `_cancel_tts`'s `reply_cancelled` never got the chance to
        # correct it: it runs after this line and `note`'s change test swallows
        # the second write.
        #
        # **THE DISCRIMINATOR IS `self.closed`, WHICH `aclose` SETS BEFORE IT
        # GETS HERE**, and not a new parameter threaded down from one call site:
        # a parameter would be a second spelling of the same fact for the eight
        # other callers to keep in step with, and `closed` IS the fact. It is
        # also the honest subject -- whatever reason brought the turn to an end,
        # if this socket has gone away then the reply ended because the socket
        # ended, which is `mind_loop/speech_outcome.py`'s own "the same thing
        # from the other side".
        self._note_speaking(
            False,
            SPEAKING_REASON_CLOSED if self.closed else SPEAKING_REASON_DRAINED)
        # TASK 44. Read BEFORE `marks` is taken, because it adds one.
        # TASK 95 (2026-09-25): `self._turn_run_id` ONLY. The fallback to
        # `_audio_run_id` that stood here dated this turn's first sound
        # against the reply that had ALREADY ENDED -- `_audio_run_id` survives
        # a terminal on purpose, and `_can_date_tag`'s docstring (:3529) calls
        # reading it for dating "exactly what declined replies 2 and 3". When
        # this socket has no current reply there is no run to date against,
        # and `_heard_block` returns None for a run it cannot name. Absent,
        # never wrong.
        # BRIEF 662b: NOTHING of this reply survives its end uncounted. A tag
        # still held here was on a path that never flushed -- the reply was
        # cut short -- so it is dropped and counted, never silently cleared,
        # and before the row so the row's `dropped` says so.
        self._flush_anchors("drop")
        heard = self._heard_block(self._turn_run_id)
        # BRIEF 388: a barge from HIS WORDS ends the reply while his own turn
        # is open on this socket, so his half of `marks` stays for his row
        # (`_keeping_his_turn`'s note). Every other caller takes all of it.
        keeping = self._keeping_his_turn
        if keeping:
            marks = {k: v for k, v in self.marks.items()
                     if k not in _HIS_TURN_MARKS}
            self.marks = {k: v for k, v in self.marks.items()
                          if k in _HIS_TURN_MARKS}
        else:
            marks, self.marks = self.marks, {}
        pcm_bytes, self._pcm_bytes = self._pcm_bytes, 0
        self._clause_index = -1
        self._first_clip_onset_ms = None
        self._first_clip_seen = False
        # TASK 44: the anchor axis and its ledger are per REPLY, taken here
        # with everything else. A held anchor at this point has already been
        # flushed or dropped (`_maybe_finish_turn`, `_cancel_tts`); clearing
        # the list is the belt to those braces, so an offset from the reply
        # that just ended can never be dated against the next one's audio.
        self._anchor_log = []
        # TASK 44 (2026-09-18): NOT emptied. A tag for the run the shell has
        # not asked for yet was offered while this reply drained, and this
        # reply's end is not its end -- it is keyed by `run_id` and survives
        # into the next `_begin_reply`. Only this reply's own are gone, taken
        # by `_flush_anchors` above.
        self._pending_anchors = [
            a for a in self._pending_anchors if not self._anchor_is_this_reply(a)
        ]
        self._anchor_text = ""
        self._anchor_cursor = 0
        self._clause_end_samples = None
        text, self._turn_text = self._turn_text, ""
        # TASK 39 PART E: the reply's text and the barge arm are per-turn, so
        # they are taken and cleared here with everything else. A reply's text
        # surviving into the next turn would let the echo check match what the
        # robot said a minute ago.
        self._tts_text = ""
        self._tts_text_at = None
        self._tts_clauses = []
        self._disarm_barge()
        self._barge_logged = ""
        # TASK 93 PART C: taken with everything else that is per REPLY. A
        # barge's stamps surviving into the next reply would put a decision on
        # a row for a barge that never happened -- the same fault `_tts_text`
        # is cleared here to avoid. `_finish_turn` runs AFTER the two rows are
        # written on every barge path (`drop_speech` and `_barge_in` both end
        # in it), so clearing here cannot empty a row that still needs them.
        self._barge_decided_ts = None
        self._barge_sent_ts = None
        self._barge_decided_at = None
        self._barge_sent_at = None
        run_id, self._turn_run_id = self._turn_run_id, None
        # Ruling 1: the record is closed, but this socket can still be
        # cancelled afterwards -- `aclose` writes the row and THEN calls
        # `_cancel_tts` -- and that cancel names this reply, never the run the
        # session has moved on to.
        self._audio_run_id = self._audio_run_id or run_id
        #: 675b part 4: however the reply ended, its exchange may start now.
        TIER_B_YIELD.voice_done(run_id or self._audio_run_id)
        # Task 19 Part B: the trace is per REPLY, so it is taken and cleared
        # here with everything else. `None` unless the knob is on.
        trace, self._trace = self._trace, None
        # Task 30 Part B: taken with everything else, so a turn that ended
        # with no run records that once and the next turn starts clean.
        null_run, self._null_run = self._null_run, None
        # Task 34 D.2: taken with everything else, so the split is recorded on
        # the turn it belongs to and the next turn starts with none.
        speakers, self._turn_speakers = self._turn_speakers, None
        from_partial, self._turn_from_partial = self._turn_from_partial, False
        #: BRIEF 884: the capture's key and any fate known now, taken with
        #: his half of the turn (a word barge leaves them for his row).
        capture_at: float | None = None
        became: tuple[str, str | None] | None = None
        if not keeping:
            capture_at, self._capture_at = self._capture_at, None
            became, self._became = self._became, None
        if not keeping:
            # His word tags belong to his turn's final (task 34 D.2); a word
            # barge leaves them for it.
            self._turn_words = ()
            self._turn_epoch = None
        self._run_done = False
        if self.ledger is None or (not marks and trace is None and null_run is None):
            return
        marks_id: int | None = None
        if marks:
            try:
                row = build_turn_marks_row(
                    marks,
                    session_id=self.session_id,
                    socket_id=self.socket_id,
                    run_id=run_id,
                    client_msg_id=self._client_msg_id,
                    reason=reason,
                    drive=self.drive,
                    driven=self.driven,
                    transcript=text,
                    pcm_bytes=pcm_bytes,
                    sample_rate=int(getattr(self.tts_engine, "sample_rate", 24000) or 24000),
                    now_monotonic=time.monotonic(),
                    now_wall=time.time(),
                    # TASK 95 B.5: this socket's OWN speech_end when it has
                    # one (it is then the anchor row and the key is its own
                    # stamp); otherwise the stamp handed over by the socket
                    # that heard the turn, so the reply names the mark it
                    # answers instead of being paired to it by time.
                    speech_end_key=(
                        marks.get("speech_end")
                        if "speech_end" in marks
                        # BRIEF 388: under a word barge the session's newest
                        # speech_end is HIS NEW turn's, not the one the
                        # barged reply answered; absent beats wrong.
                        else None if keeping
                        else SPEECH_ENDS.peek(self.session_id)
                    ),
                    speaker=_speaker_block(speakers),
                    #: TASK 108 B.7: TAKEN, so it cannot bleed into the next
                    #: row. This line read the field until B.7 and the comment
                    #: above it claimed the property it did not implement --
                    #: which is how a wake turn came to publish a voice turn's
                    #: second-pass numbers.
                    stt_source=None if keeping else self._take_stt_source(),
                    #: BRIEF 803: the watchdog closed the turn from a partial.
                    from_partial=False if keeping else from_partial,
                    #: BRIEF 884: `empty` is known here; every other fate
                    #: comes from the engine, onto this row (below).
                    became=None if became is None else became[0],
                    became_why=None if became is None else became[1],
                    #: TASK 44: what the LISTENER got. `None` on every socket
                    #: and every reply the body reported no position for, which
                    #: is the deployed app and every test double -- absent, not
                    #: zero.
                    heard=heard,
                    # TASK 39 PART E: the OTHER direction, on the same row.
                    # `pcm_bytes` above is what this socket SENT at 24 kHz;
                    # this is what arrived from the microphone at 16 kHz.
                    mic=self.ingest.snapshot(),
                    # TASK 135 PART B's `played_ms_pi` WAS READ HERE AND IS
                    # GONE (2026-10-03). The read was correct and the instant
                    # was not: the Pi's `speaker_report` lands 1.5-2.0 s AFTER
                    # this row is written, because the body reports once the
                    # device has drained and this row is written when the
                    # gateway stops sending. Measured on the live store:
                    # `r97fd202e8351` row 11:10:07.288Z against frame
                    # 11:10:08.821Z, `r844afa20cea4` row 11:13:58.256Z against
                    # frame 11:14:00.211Z; `played_ms_pi` was non-null on 0 of
                    # 12 `turn_marks` rows since the 04:42:22Z restart. So
                    # `PLAYED.peek(run_id)` here answered `None` on EVERY
                    # reply, not on an exceptional one, and the field was a
                    # column that could never be filled. What reached the room
                    # is read off the `body.speaker` row instead -- written
                    # after the drain, keyed by `run_id`, 12 of 12 complete
                    # over the same window -- and the console joins the two by
                    # `run_id` (`console/mind_views.py:_played_by_run`).
                )
                written = self.ledger(row)
                # `marks.store_marks_sink` hands back `ledger.id`; a test's
                # list `append` hands back None, and then the join is simply
                # absent rather than wrong.
                marks_id = written if isinstance(written, int) else None
            except Exception:  # noqa: BLE001 - the ledger never breaks a turn
                log.exception("voice: writing the turn_marks row failed")
            if became is None and capture_at is not None:
                #: BRIEF 884: the engine tells this capture's fate by the
                #: same key; whichever is second writes `run_id` and
                #: `became` onto this row (off the loop, `capture_fate.py`).
                CAPTURES.row(self.session_id, capture_at, marks_id,
                             getattr(self.ledger, "became", None))
        if trace is not None and trace.clauses:
            # A SECOND row, same `source='gateway'`, event `tts_trace`, joined
            # to the first by `run_id` + `socket_id` and to the Pi's `ws-speak
            # summary` line by `run_id`. Written after the marks row so a
            # failure here cannot cost the turn its chain.
            try:
                self.ledger(
                    trace.row(
                        session_id=self.session_id,
                        socket_id=self.socket_id,
                        run_id=run_id,
                        client_msg_id=self._client_msg_id,
                        reason=reason,
                        drive=self.drive,
                        driven=self.driven,
                        now_monotonic=time.monotonic(),
                        now_wall=time.time(),
                    )
                )
            except Exception:  # noqa: BLE001 - the ledger never breaks a turn
                log.exception("voice: writing the tts_trace row failed")
        if marks and not keeping and (self.cut.ready or self.cut.pending):
            # TASK 47's SIBLING ROW. Written after the marks row so the
            # `turn_marks_id` on it is this turn's and not the previous
            # turn's -- `why.build_null_run_row` below joins the same way and
            # for the same reason. It is a sibling and not four more fields on
            # `turn_marks` because the payload is two ~48-element series plus
            # a partial's text (about a kilobyte a turn) and none of
            # `bench/10/turn_chain.py`, `bench/19/partC`, `bench/21/partB` or
            # `turn/why.py` wants it. `marks` keeps it to turns: a socket with
            # no marks writes no `turn_marks` row either.
            #
            # **IT IS SPAWNED AND NOT AWAITED**, because on the deployed
            # `drive=0` microphone this function runs a few hundred ms after
            # the commit -- `_emit_final` ends such a turn as soon as the
            # engine's final comes back -- and the 0.5 s of post-commit audio
            # the measurement is made of has not arrived yet. The turn, the
            # final and the reply are all over by here, so the wait costs the
            # voice path nothing; `cut.py`'s header has the whole argument and
            # `_write_cut_row` has the deadline.
            fields = {
                "run_id": run_id,
                #: The session's run as it stands BEFORE this final can have
                #: produced one -- the baseline `_run_acked_since` compares
                #: against. Read here, at the turn's end, and never later.
                "acked_before": (
                    self._observer.run_id if self._observer is not None else None
                ),
                "client_msg_id": self._client_msg_id,
                "reason": reason,
                "turn_marks_id": marks_id,
                #: The STT's own word-end stamp, beside the commit.
                #: `speakers.turn` is `[first start, last end]` and is already
                #: on the marks row as `speaker.turn`; it is repeated on the
                #: cut row so the reader comparing the engine's last word
                #: against the commit needs no join.
                "word_span": None if speakers is None else speakers.turn,
            }
            if self.cut.ready or self.closed:
                # The window has already closed, or the socket is going away
                # and `aclose` is about to cancel every spawned task (`:776`)
                # -- so the last turn of a socket writes its row HERE, short
                # and saying so, rather than losing it to the cancel.
                self._emit_cut_row(**fields)
            else:
                self._spawn(self._write_cut_row(**fields), "voice:turn-cut")
        if null_run is not None:
            # Task 30 Part B.1: the turn ended and no run came of it. One row,
            # written LAST, so the `turn_marks` row it names already exists and
            # the id on it is this turn's and not the previous turn's.
            try:
                self.ledger(
                    why.build_null_run_row(
                        null_run,
                        session_id=self.session_id,
                        trigger="voice",
                        via="voice",
                        client_msg_id=self._client_msg_id,
                        transcript=text,
                        turn_marks_id=marks_id,
                    )
                )
            except Exception:  # noqa: BLE001 - the ledger never breaks a turn
                log.exception("voice: writing the turn_null_run row failed")
