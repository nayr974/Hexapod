"""One `ledger` row per turn: the marks the voice session already collects.

Task 10 Part A.2, and the instrument Parts C.3 and D measure with.

`bench/09/partD/SUMMARY.md`: "`VoiceSession.marks` collects `first_partial /
commit / final / submit / first_delta / first_clause / first_audio /
last_audio` on `time.monotonic()` and **nothing ever reads the dict**", so
task 09's chain table had to be reconstructed by hand from the GX10 journal
and the robot's journal, and "first audio *sent* is recorded nowhere". This
module is the read: the eight marks, plus the VAD's own end-of-speech anchor
when there is one, become one row per turn.

WHERE THE ROW GOES, and why not a new table. `docs/contracts/store.md` gives
`ledger` the two columns `source` and `json` and names `gateway` as one of the
five sources -- the same argument `brain/turn/engine.py:_record_stripped_cues`
makes for its row. So:

    select json from ledger where source='gateway'
      and json_extract(json,'$.event')='turn_marks'

is the whole query surface, no migration, and `bench/10/turn_chain.py` reads
it with nothing but stdlib `sqlite3`.

THE TIMEBASE. The marks are `time.monotonic()`, which means nothing outside
the process that took them, so the row stores each mark as **milliseconds
relative to the turn's anchor** and the anchor itself as one UTC wall-clock
timestamp. The anchor is the turn's end of speech, in this order:

1. `speech_end` -- the VAD's own `speech_end` event minus the silence it had
   to hear first (`turn_end.py:355-372` logs exactly this quantity). This is
   the true end of speech and it exists only when VAD is running.
2. `commit` -- the endpointer's decision to finalise, which is end of speech
   **plus** the VAD hold (`min_silence_s`). Task 09 subtracted that hold by
   hand to get its EOS column; a row anchored here says so in `anchor`, and
   every chain number is that much short.

   **THE HOLD IS NO LONGER 0.35 s (2026-09-24).** Ryan raised
   `BRAIN_VOICE_MIN_SILENCE_S` to 0.5 that day after the measurement that he
   was still speaking at the commit on at least 9.8 % of turns
   (`bench/83/gx10-1/in-flight.md:296-318`). As one measured reading with its
   stamp, not a distribution: `eos -> commit` = **511.977 ms** on the
   `turn_marks` row at **2026-09-24T05:57:48.708Z, n = 1** -- the VAD's
   512-sample window rounds 0.5 s up to 8,192 samples. So a row anchored at
   `commit` is short by ~512 ms after that instant and by ~352 ms before it,
   and which one applies is read off the row's own `ts`.
3. the earliest mark present, for a socket that never carried a turn (the
   Pi's per-reply TTS socket: `first_audio` and `last_audio` and nothing else).

Every duration in `chain` is milliseconds and is null when either end is
missing -- an aborted turn writes the row it has rather than no row at all.
"""

from __future__ import annotations

import contextlib
import datetime as _dt
import logging
from collections.abc import Callable, Mapping
from typing import Any

from ..row_keys import (
    DIARIZATION_EVENT,
    MARKS_BECAME,
    MARKS_BECAME_WHY,
    MARKS_CLIP_PATH,
    MARKS_FIRST_HEARD_ANCHOR,
    MARKS_FIRST_PASS_LOST,
    MARKS_FIRST_TEXT,
    MARKS_FROM_PARTIAL,
    MARKS_MIC,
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
    MARKS_SPEECH_END_KEY,
    MARKS_SPEECH_END_TO_FIRST_HEARD,
    MARKS_STREAMING_CHARS,
    MARKS_STT_SOURCE,
    MARKS_TEXTS_DIFFER,
    MARKS_TURN_STARTED_UTC,
    TURN_MARKS_EVENT,
)

log = logging.getLogger(__name__)

__all__ = [
    "DIARIZATION_EVENT",
    "LEDGER_SOURCE",
    "MARK_NAMES",
    "FIRST_AUDIBLE",
    "FIRST_IN_ROOM",
    "FIRST_HEARD",
    "TURN_MARKS_EVENT",
    "WRITER",
    "build_diarization_row",
    "build_turn_marks_row",
    "store_marks_sink",
]

#: The `ledger` table's `source` for these rows (`docs/contracts/store.md`).
LEDGER_SOURCE = "gateway"
#: The `json.event` discriminator inside that source, and task 34 D.2's second
#: event on the same source (one row per STT session saying whether it got
#: speaker diarization, and why).
#:
#: TASK 36 PART J: BOTH NOW COME FROM `brain/row_keys.py` AND ARE RE-EXPORTED
#: HERE, because `brain/turn/why.py:find_turn_marks_id` spelled `"turn_marks"`
#: as a literal while this module had the constant -- a reader and a writer
#: with two strings for one key, in the module that writes the row.

#: The store's `writer` column: the module, as the contract's API asks.
WRITER = "brain.gateway_voice"

#: TASK 44, and CLAUDE.md's rule: "a reader and a writer share the key as one
#: constant, never as two strings". The mark is WRITTEN in
#: `gateway_voice/session.py:_heard_block` and READ here, in `MARK_NAMES` and
#: in `_CHAIN`'s two spans; it was three string literals in two files.
FIRST_HEARD = "first_heard"
#: BRIEF 662: the first AUDIBLE sample, derived and never measured: `first_heard`
#: plus clip 0's onset offset as SENT (`ClauseSilenceTrim.sent_onset_ms`).
#: `first_heard` is the first sample the device was handed after the prefill,
#: which is silence whenever the clip still carries a head. Written in
#: `session.py:_heard_block` beside `first_heard`; absent when clip 0 had no
#: onset the trim could see, or no first_heard.
FIRST_AUDIBLE = "first_audible"
#: BRIEF 662b: when the reply was first HEARD IN THE ROOM by the robot's own
#: microphone -- `first_heard` plus the body's `first_in_room_ms` (the mic's
#: first 10 dB rise over its pre-speech level, ADC against DAC clock). Absent
#: when the body saw no rise, which on an echo-cancelled capture is the
#: honest answer; never a guess.
FIRST_IN_ROOM = "first_in_room"

#: TASK 95 B.5: the reply row's name for the `speech_end` mark it answers.
#: FROM `row_keys.py` AND RE-EXPORTED, like the two event discriminators above
#: and for the same reason that file gives: a reader and a writer with two
#: strings for one key is a fault this tree has already had.
SPEECH_END_KEY = MARKS_SPEECH_END_KEY

#: The marks, in the order the turn produces them. `speech_end` is the VAD
#: anchor of the docstring; the other eight are `VoiceSession.marks` verbatim.
#: `attach` is contract v1.1's: the moment a driven socket took the reply.
#: `queued` and `floor` are task 30 Part C's: when a reply was made to wait
#: because another was speaking, and when it started. Exactly one of them is
#: on a driven row -- `floor` alone when the session was quiet, both when it
#: was not -- so `floor - queued` is the wait and `attach == floor` is proof
#: there was none. They are what makes "zero overlap" a number rather than an
#: inference from two rows' timestamps.
MARK_NAMES = (
    "speech_end",
    "first_partial",
    "commit",
    #: TASK 95 PART C (2026-09-25): the three marks inside the ~690 ms between
    #: the STT's final and the request leaving the brain, which no span
    #: claimed. `final` below is the ENDPOINTER's final, one per turn;
    #: `stt_final` is the ENGINE's, which arrives first and is where the words
    #: and speaker tags actually land. None of the three carries text.
    "stt_final",
    "final",
    "submit",
    #: The turn object exists, fixups applied, nothing sent yet.
    "turn_built",
    #: `engine.submit` has returned. NOTE the honest limit: this is the call
    #: returning, not the byte leaving the socket, so it includes whatever the
    #: engine does before it acks. It is the closest point available without
    #: reaching into the engine, and it bounds the leg from the right side.
    "request_sent",
    "attach",
    "queued",
    "floor",
    "first_delta",
    "first_clause",
    #: BRIEF 663: the instant clause 0's request left for the voice model.
    #: Before 663 it could not precede `attach`; with the pre-attach clause 0
    #: (`presynth.py`) it is the observer's cut, and on an attach-first reply
    #: it is the socket's, so `attach` and this mark say which path it took.
    "voice_request",
    "first_audio",
    "last_audio",
    #: TASK 44. **The first sound the LISTENER actually got**, as the body's
    #: `playback` frame reports it -- not the first chunk this gateway sent,
    #: which is `first_audio` and is what every number before today measured.
    #: Ryan, 2026-09-18: "each utterance seems to take 2-4 seconds to start
    #: first audio", and `docs/results/44-speech-latency.md` had to answer
    #: "turn end -> first *audible* speech has no stamp anywhere". This is the
    #: stamp. On the BRAIN's monotonic clock in both cases -- see the `heard`
    #: block's `source` for whose evidence produced it, and its `first_sound_ts`
    #: for the body's own wall clock, which is a different host's and is
    #: carried rather than converted.
    FIRST_HEARD,
    FIRST_AUDIBLE,
    FIRST_IN_ROOM,
)

#: The anchor's preference order (see the docstring).
_ANCHOR_ORDER = (
    "speech_end",
    "commit",
    "final",
    "submit",
    "attach",
    "first_clause",
    "first_audio",
)

#: `(name, start, end)` for every span the chain reports. `eos` is the anchor.
_CHAIN = (
    ("eos_to_first_partial_ms", "eos", "first_partial"),
    # TASK 95 PART C: the unclaimed leg, split three ways. gx10-1's read left
    # ~690 ms between the STT final and the request leaving the brain with no
    # span over it; these say which third it is in.
    ("stt_final_to_final_ms", "stt_final", "final"),
    ("final_to_turn_built_ms", "final", "turn_built"),
    ("turn_built_to_request_sent_ms", "turn_built", "request_sent"),
    ("stt_final_to_request_sent_ms", "stt_final", "request_sent"),
    ("eos_to_commit_ms", "eos", "commit"),
    ("eos_to_final_ms", "eos", "final"),
    ("final_to_send_ms", "final", "submit"),
    ("send_to_first_delta_ms", "submit", "first_delta"),
    # Contract v1.1: the driven socket's own anchor -- when the Pi handed the
    # reply to the gateway, and how long it then waited for sound.
    # Task 30 Part C: how long this reply waited for the one before it.
    ("queued_to_floor_ms", "queued", "floor"),
    ("attach_to_first_clause_ms", "attach", "first_clause"),
    ("attach_to_first_audio_ms", "attach", "first_audio"),
    ("first_delta_to_first_clause_ms", "first_delta", "first_clause"),
    ("eos_to_first_clause_ms", "eos", "first_clause"),
    ("first_clause_to_first_audio_ms", "first_clause", "first_audio"),
    # BRIEF 663: how long clause 0 waited to be asked for, and what it then
    # cost; the first is near zero once it no longer waits for the attach.
    ("first_delta_to_voice_request_ms", "first_delta", "voice_request"),
    ("voice_request_to_first_audio_ms", "voice_request", "first_audio"),
    ("eos_to_first_audio_ms", "eos", "first_audio"),
    # TASK 44, and the span the whole of results 44 is about: turn end to the
    # first sound in the room. `first_audio_to_first_heard_ms` is the half
    # nobody could see -- everything downstream of `send_bytes`, which is the
    # body's queue, the unflushed filler ahead of it and the ALSA buffer.
    ("eos_to_first_heard_ms", "eos", FIRST_HEARD),
    ("first_audio_to_first_heard_ms", "first_audio", FIRST_HEARD),
    # BRIEF 662: text to voice. `first_delta` is the engine's first delta and
    # `first_audible` the first sound in the room, so this is the span the
    # console's latency view and `bench/291/legs.py` read as text-to-voice.
    ("first_delta_to_first_audible_ms", "first_delta", FIRST_AUDIBLE),
    ("eos_to_first_audible_ms", "eos", FIRST_AUDIBLE),
    ("audio_ms", "first_audio", "last_audio"),
)



#: TASK 95 (2026-09-25): the floor under `eos_to_first_heard_ms`, in ms.
#: Nothing in the chain -- the STT final, the model's first token, the TTS,
#: the link and ALSA -- delivers sound in under 300 ms, so a smaller reading
#: is an instrument fault and not a fast turn. gx10-1's true p50 is
#: 3,134.6 ms, an order of magnitude clear of it.
FIRST_HEARD_FLOOR_MS = 300.0


def first_heard_ms(row: Mapping[str, Any]) -> float | None:
    """The end-to-end first-sound span, or `None` when the row cannot support it.

    **The row records what it saw; this decides what may be READ as the number
    Ryan feels.** Two refusals, in order:

    1. **The anchor must be `speech_end`.** `eos` in the chain is an alias for
       whichever anchor won, so a row anchored on `commit` or `final` still
       fills `eos_to_first_heard_ms` -- with a shorter, different quantity
       wearing the same field name. gx10-1's Part A read found those mixed
       into one column, and requiring the anchor is what left zero usable
       readings out of the ones that looked populated.
    2. **The span must clear `FIRST_HEARD_FLOOR_MS`**, which also excludes the
       self-anchored zeros from any row written before this change.

    Negative values fail the floor and need no separate rule.
    """
    if row.get("anchor") != "speech_end":
        return None
    chain = row.get("chain") or {}
    value = chain.get("eos_to_first_heard_ms")
    if value is None:
        return None
    value = float(value)
    return value if value >= FIRST_HEARD_FLOOR_MS else None


def join_speech_end(
    reply: Mapping[str, Any],
    candidates: list[Mapping[str, Any]] | tuple[Mapping[str, Any], ...],
    *,
    allow_key: bool = True,
) -> tuple[Mapping[str, Any] | None, str]:
    """Pair a reply's row with the `speech_end` row it answers.

    Returns `(row, how)` where `how` is **`key`**, **`time`** or **`none`**, so
    every reading can say which join produced it. That label is the point: a
    time join is not wrong often, it is wrong SILENTLY, and a column mixing
    the two is unreadable without it.

    `key` is exact: the reply carries the stamp of the mark it consumed and it
    is matched against the anchor row's own `anchor_ts`. It crosses a socket
    rotation, and it reaches past an utterance that was never answered.

    `time` is the fallback for rows written before B.5 or by a path with no
    commit to hand over: the nearest `speech_end`-anchored row on the same
    session at or before the reply's anchor. **It takes the wrong row whenever
    a slow reply is overtaken by a later utterance**, which is exactly what
    the key exists to fix, and it never crosses sessions.
    """
    session = reply.get("session_id")
    pool = [r for r in candidates
            if r.get("session_id") == session and r.get("anchor") == "speech_end"]
    if not pool:
        return None, "none"
    if allow_key:
        key = reply.get(SPEECH_END_KEY)
        if key:
            for r in pool:
                if r.get("anchor_ts") == key:
                    return r, "key"
    at = reply.get("anchor_ts")
    if not at:
        return None, "none"
    earlier = [r for r in pool if (r.get("anchor_ts") or "") <= at]
    if not earlier:
        return None, "none"
    return max(earlier, key=lambda r: r.get("anchor_ts") or ""), "time"

def _ms(start: float | None, end: float | None) -> float | None:
    if start is None or end is None:
        return None
    return round((end - start) * 1000.0, 3)


def _epoch(stamp: str) -> float:
    """The inverse of `_iso`, for the one span that is measured across rows.

    Task 95 B.6. `speech_end_key` arrives as the stamp the OTHER row carries,
    so the true first-sound leg needs it back as a number. Both stamps are
    written by `_iso` from the same clock pair, so this is exact rather than a
    parse of someone else's format.
    """
    return _dt.datetime.fromisoformat(stamp.replace("Z", "+00:00")).timestamp()


def _iso(epoch_s: float) -> str:
    """The store's timestamp format: UTC ISO 8601 with milliseconds."""
    stamp = _dt.datetime.fromtimestamp(epoch_s, _dt.UTC)
    return stamp.isoformat(timespec="milliseconds").replace("+00:00", "Z")


def build_turn_marks_row(
    marks: Mapping[str, float],
    *,
    session_id: str,
    socket_id: str,
    run_id: str | None = None,
    client_msg_id: str | None = None,
    reason: str = "audio_end",
    drive: bool = False,
    driven: bool = False,
    transcript: str = "",
    pcm_bytes: int = 0,
    sample_rate: int = 24000,
    now_monotonic: float,
    now_wall: float,
    speaker: Mapping[str, Any] | None = None,
    mic: Mapping[str, Any] | None = None,
    heard: Mapping[str, Any] | None = None,
    speech_end_key: float | str | None = None,
    stt_source: Mapping[str, Any] | None = None,
    from_partial: bool = False,
    became: str | None = None,
    became_why: str | None = None,
) -> dict[str, Any]:
    """The `json` payload of one `turn_marks` row. Pure, so the test is cheap.

    `now_monotonic` and `now_wall` are the same instant on the two clocks; they
    are what turns a monotonic mark into the wall-clock `anchor_ts` that joins
    this row to the robot's journal.

    `played_ms_pi` IS NOT ON THIS ROW, AND THE REASON IS AN ORDERING
    (2026-10-03). Task 135 Part B put it here, beside `pcm_seconds`, because
    sent-against-played on one row is the pair results 118 8.5 could not make.
    It never once carried a figure: this row is written when the gateway stops
    sending, and the Pi's `speaker_report` -- the only measurement of what the
    device was given -- lands **1.5 to 2.0 s later**, after the device has
    drained. `PLAYED.peek(run_id)` at this instant therefore answered `None`
    on every reply rather than on an exceptional one (non-null on 0 of 12 rows
    since the 04:42:22Z restart; `r97fd202e8351` row 11:10:07.288Z against
    frame 11:10:08.821Z). The field is kept only on `run_aborted`, where the
    ordering genuinely differs, and the pair is made by JOINING this row's
    `pcm_seconds` to the `body.speaker` row's `played_s` on `run_id` -- which
    is what `console/mind_views.py:_played_by_run` does.
    """
    present = {name: float(marks[name]) for name in MARK_NAMES if name in marks}
    # TASK 95 (2026-09-25): `first_heard` IS NEVER AN ANCHOR, INCLUDING THE
    # FALLBACK. It is not in `_ANCHOR_ORDER`, so a row carrying it and nothing
    # ordered fell through to `min(present)` and `first_heard` became its own
    # anchor -- making `eos_to_first_heard_ms` exactly 0. gx10-1 counted 15 of
    # those. Zero is the one value this span can never legitimately take: it
    # says the first sound reached the room at the instant the speaker stopped.
    # Excluding it from candidacy is what the brief's "behind speech_end"
    # needs to mean, because ordering it last still lets it win when it is
    # alone.
    # BRIEF 662: nor is `first_audible`, which is `first_heard` plus an offset.
    candidates = {n: v for n, v in present.items()
                  if n not in (FIRST_HEARD, FIRST_AUDIBLE, FIRST_IN_ROOM)}
    anchor_name = next((name for name in _ANCHOR_ORDER if name in candidates), None)
    if anchor_name is None and candidates:
        anchor_name = min(candidates, key=lambda name: candidates[name])
    anchor = present.get(anchor_name) if anchor_name else None
    at: dict[str, float | None] = dict(present)
    if anchor is not None:
        at["eos"] = anchor
    row: dict[str, Any] = {
        "event": TURN_MARKS_EVENT,
        "run_id": run_id,
        "session_id": session_id,
        "socket_id": socket_id,
        "client_msg_id": client_msg_id,
        "reason": reason,
        "drive": bool(drive),
        "driven": bool(driven),
        "anchor": anchor_name,
        # TASK 95 B.5: the identity of the `speech_end` mark THIS REPLY
        # answers, as the wall-clock stamp that the microphone socket's own
        # row carries in `anchor_ts`. One socket writes many rows (24 over 20
        # minutes on one socket, gx10-1's read), and only the reply's row
        # knows the run, so the two halves have to be paired. Pairing them on
        # socket and time fails SILENTLY and cumulatively: an utterance that
        # is never answered is handed to the next reply, and every later
        # pairing on that socket is shifted. `None` when the gateway had no
        # commit to hand over, and the reader then says it fell back to time.
        SPEECH_END_KEY: (
            None if speech_end_key is None
            #: A str is already the stamp (the registry hands one over); a
            #: float is this socket's own monotonic mark and is converted on
            #: the same clock pair as `anchor_ts`, so the two are comparable
            #: by string equality and never by arithmetic.
            else speech_end_key if isinstance(speech_end_key, str)
            else _iso(now_wall - (now_monotonic - float(speech_end_key)))
        ),
        "anchor_ts": _iso(now_wall - (now_monotonic - anchor)) if anchor is not None else None,
        "transcript_chars": len(transcript or ""),
        "transcript_words": len((transcript or "").split()),
        "pcm_bytes": int(pcm_bytes),
        "pcm_seconds": round(pcm_bytes / (2.0 * sample_rate), 3) if sample_rate else None,
        "sample_rate": int(sample_rate),
        # TASK 39 PART E: THE OTHER DIRECTION, ON THE SAME ROW. The three keys
        # above are the SPEAKER -- "the PCM seconds sent to the Pi ... which is
        # what the Pi could have played" (ruling 4) -- at the TTS engine's
        # 24 kHz. `mic` is what ARRIVED from the microphone on this socket, at
        # 16 kHz, from `gateway_voice/ingest.py`. Before this part the row
        # carried only the speaker side and `Session.on_binary` counted
        # nothing, so "with mute set, no audio at all leaves the body" could be
        # measured only with `ss -tni` against the kernel's socket counters.
        # `None` means this socket has no counter (a test double), which is not
        # the same as a counter reading zero -- the counter's own `armed_s`
        # says which, and that is the whole reason it is an object and not an
        # int.
        MARKS_MIC: None if mic is None else dict(mic),
        # TASK 108: which transcriber the brain acted on, and what the other
        # one said about it -- counts, and since 2026-12-03 both texts
        # (decision 107: rows may carry his words). ALWAYS PRESENT, `None` when the flag is off,
        # for `mic`'s reason above and because the row's shape is a contract
        # that `test_the_turn_marks_row_is_unchanged_by_the_instrument`
        # holds: a key that appears and disappears makes every reader write
        # a branch. `stt_source is None` is "the flag was off"; a source of
        # `second_pass_timeout` or `second_pass_error` is the flag on and the
        # pass declining, and the two are different facts.
        **{k: (None if stt_source is None else dict(stt_source).get(k))
           for k in (MARKS_STT_SOURCE, MARKS_SECOND_PASS_MS,
                     MARKS_STREAMING_CHARS, MARKS_SECOND_PASS_CHARS,
                     MARKS_TEXTS_DIFFER, MARKS_SECOND_PASS_TRUNCATED,
                     MARKS_SECOND_PASS_STATUS, MARKS_SECOND_PASS_MODEL,
                     #: TASK 297: the clip's own length and the head the
                     #: onset trim dropped, so no reader has to difference
                     #: `mic.seconds` across two rows to get either.
                     MARKS_SECOND_PASS_CLIP_S, MARKS_SECOND_PASS_LEAD_S,
                     #: TASK 303: why nothing was committed (`None` on every
                     #: source that committed something), the VAD peak the
                     #: refusal was taken on (`None` when the VAD scored no
                     #: frame, which is NOT 0.0), and which of the three left
                     #: bounds this clip got.
                     MARKS_SECOND_PASS_REASON, MARKS_SECOND_PASS_VAD_PEAK,
                     MARKS_SECOND_PASS_BOUND,
                     #: BRIEF 428: the kept clip's file, `None` when none.
                     MARKS_CLIP_PATH,
                     #: BRIEF 437: the clip's first frame, his turn's start.
                     MARKS_TURN_STARTED_UTC,
                     #: BRIEF 746: the rule that made the text, the first
                     #: partial from the clip's start, the pre-roll used.
                     MARKS_SECOND_PASS_RULE, MARKS_SECOND_PASS_FIRST_PARTIAL_S,
                     MARKS_SECOND_PASS_PRE_ROLL_S,
                     #: Planning 2026-12-03 (decision 107): both listens'
                     #: texts, the second's own even when a rule kept the
                     #: first's.
                     MARKS_FIRST_TEXT, MARKS_SECOND_TEXT,
                     #: BRIEF 800: a lost first listen and how it settled.
                     MARKS_FIRST_PASS_LOST)},
        "marks_ms": {
            name: _ms(anchor, value) for name, value in present.items() if anchor is not None
        },
        "chain": {name: _ms(at.get(a), at.get(b)) for name, a, b in _CHAIN},
        #: BRIEF 803: closed from the latest partial by the commit watchdog.
        MARKS_FROM_PARTIAL: bool(from_partial),
        #: BRIEF 884: what the capture became, when known as the row is
        #: built (`empty`); else `None` until `Store.set_turn_marks_became`
        #: writes the engine's answer onto this row.
        MARKS_BECAME: became,
        MARKS_BECAME_WHY: became_why,
    }
    # TASK 95 B.6: THE TRUE LEG, computed here because everything it needs is
    # already on this row. `speech_end_key` is a wall-clock stamp on the same
    # clock pair as `anchor_ts`, and `first_heard`'s offset from the anchor is
    # in `marks_ms` -- so the span from the OTHER row's speech_end to this
    # row's first sound is arithmetic, not a join, and no reader has to hold
    # two rows to get the number Ryan feels.
    fh_anchor: str | None = None
    fh_true: float | None = None
    if FIRST_HEARD in present:
        if anchor_name == "speech_end":
            #: This row carries both marks, so its own chain value already IS
            #: the true leg. Said explicitly rather than routed through the
            #: key, which is absent on the mic socket's own row.
            fh_anchor = "speech_end"
            fh_true = row["chain"].get("eos_to_first_heard_ms")
        else:
            key = row.get(SPEECH_END_KEY)
            fh_anchor = anchor_name
            if key and row.get("anchor_ts"):
                with contextlib.suppress(Exception):
                    fh_true = round(
                        (_epoch(row["anchor_ts"]) + (row["marks_ms"][FIRST_HEARD] / 1000.0)
                         - _epoch(str(key))) * 1000.0, 3)
                    fh_anchor = "speech_end"
    row[MARKS_SPEECH_END_TO_FIRST_HEARD] = fh_true
    row[MARKS_FIRST_HEARD_ANCHOR] = fh_anchor
    if heard is not None:
        # TASK 44: what the LISTENER got, on the row that already exists per
        # turn. `first_heard` above is the instant; this is the evidence behind
        # it and the tag-to-sound reading that goes with it -- for each
        # `emotion` frame this reply anchored, how far AHEAD of the sound it
        # marks the frame was put on the socket. A negative `lead_ms` is the
        # only reading that says the restoration cannot work on this hardware:
        # the frame arrived after its own anchor had already been played.
        row["heard"] = dict(heard)
    if speaker is not None:
        # Task 34 D.2: the turn's speaker as the gateway resolved it, on the
        # row that already exists per turn. A SPLIT turn is recorded here and
        # nowhere else -- it binds nobody, so `turns.speaker` stays NULL and
        # without this row there would be no way to tell "two people talked
        # over each other" from "the diarizer said nothing".
        row["speaker"] = dict(speaker)
    return row


def build_diarization_row(
    *,
    state: str,
    reason: str,
    session_id: str,
    socket_id: str,
    speaker_epoch: str | None,
    rotation: int,
    engine: str,
    now_wall: float,
    empty: int = 0,
) -> dict[str, Any]:
    """One row per STT session: did it get diarization, and why (task 34 D.2).

    Four states -- `accepted`, `refused`, `not_asked`, `empty` -- each written
    positively, with the reason and the `speaker_epoch` the session minted. It
    is a separate event from `turn_marks` because its subject is the STT
    socket, not the turn: one row covers the up-to-30-minute session and every
    turn inside it, and a rotation writes another.

        select json from ledger where source='gateway'
          and json_extract(json,'$.event')='stt_diarization'

    `empty` is task 34 Part C's third fix and is a COUNT, not a transition:
    how many completed events on this socket carried no words at all. A
    silent utterance is nobody speaking, not a diarizer refusing, so it never
    moves `state` -- an accepted socket that then heard three silences is
    `{"state": "accepted", "empty": 3}`. The whole argument is in
    `stt.DIAR_EMPTY`. To count the sessions that really lost diarization:

        select json_extract(json,'$.state'), count(*) from ledger
          where source='gateway'
            and json_extract(json,'$.event')='stt_diarization'
          group by 1
    """
    return {
        "event": DIARIZATION_EVENT,
        "state": str(state),
        "reason": str(reason or ""),
        "session_id": session_id,
        "socket_id": socket_id,
        "speaker_epoch": speaker_epoch,
        #: 0 is the socket's first STT session; n is its nth rotation.
        "rotation": int(rotation),
        "engine": engine,
        #: Silent utterances on this socket. See the docstring.
        "empty": int(empty),
        "ts": _iso(now_wall),
    }


class _StoreMarksSink:
    """`store_marks_sink`'s callable: the row's append, and BRIEF 884's
    `became`, the one update of a row this sink wrote."""

    def __init__(self, store: Any, writer: str) -> None:
        self._store = store
        self._writer = writer

    def __call__(self, row: Mapping[str, Any]) -> int:
        return self._store.append(
            "ledger", {"source": LEDGER_SOURCE, "json": dict(row)}, writer=self._writer
        )

    def became(self, row_id: int, *, run_id: str | None, became: str,
               why: str | None) -> bool:
        """BRIEF 884: what the capture of row `row_id` became, written onto
        that row by the store's update. Blocking: called off the loop
        (`turn/capture_fate.py`)."""
        update = getattr(self._store, "set_turn_marks_became", None)
        if not callable(update):
            return False
        return bool(update(int(row_id), run_id=run_id, became=became, why=why,
                           writer=self._writer))


def store_marks_sink(store: Any, *, writer: str = WRITER) -> Callable[[Mapping[str, Any]], int]:
    """Adapt a store to the one call this module makes, without importing it.

    `store` needs the contract's ``append(table, value, *, writer) -> int``.
    The store owns the `ledger.json` encoding in both directions
    (`brain/store/store.py`, `_JSON_COLUMNS`), so the payload is handed over as
    a dict and never pre-serialised -- that is what keeps `json_extract`
    working in `bench/10/turn_chain.py`.

    Task 30 Part B: **the row's id comes back**. `Store.append` has always
    returned it and this sink has always thrown it away; the `turn_null_run`
    row of `brain/turn/why.py` joins on it, so a turn that ends with no run can
    be read beside the transcript and the chain that produced it. Every caller
    that ignores the return is unaffected, and a sink that returns None (every
    test double that is a list's `append`) is handled at the call site.

    BRIEF 884: the sink also carries `became` (`_StoreMarksSink`), so the
    row's writer is the one that later writes its run id onto it.
    """
    return _StoreMarksSink(store, writer)
