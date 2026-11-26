"""Why a turn produced no run, and why a run died.

Task 30 Part B. Results 28 found 91 of 214 `turn_marks` rows on 2026-09-11
carrying a null run id, 87 of them clean finals of a median four words, and
**no row anywhere saying which gate dropped them** -- "Hey Rich." (Ryan's "Hey
Reachy", mis-transcribed) among them. Results 29 item 7 found the same hole on
the other end: 193 runs have ended `ABORTED` since 2026-09-06 and the store
keeps only the *effect* -- `tts_cancel` on 55 of the `turn_marks` rows and
nothing at all on the other 136 -- because `RunEngine.abort`'s `reason` reaches
the `run_state` frame and stops there. `runs` has no column for it
(`schema.sql:75-95`) and never did.

Two rows, therefore, both `source='gateway'` (the existing value; the `ledger`
`source` CHECK is a closed set and a new one would need a table rebuild, which
is why the brief says "no migration"):

``turn_null_run``
    One per turn that ended without a run. `gate` is **the deciding gate's own
    name** in `GateStack`'s vocabulary -- `addressing:nobody-visible`, `rest:stir`,
    `floor:margin:ambient`, `floor:classifier:ambient` -- and `reason` is that
    gate's own reason string, not a paraphrase. A field that said "dropped"
    would be the bug this fixes.

``run_aborted``
    One per run that reached the `ABORTED` terminal, with `why` (the cause,
    from the closed vocabulary below), `reason` (the raw string it was
    classified from, kept so the classification is auditable), the run id, and
    `streamed` -- whether the run had begun streaming when it died. 107 of the
    193 had, which is why it is a required field and not a nicety.

THE JOIN. A `turn_null_run` row carries `turn_marks_id`, the `ledger.id` of
this turn's `turn_marks` row (`brain/gateway_voice/marks.py`), so "the turn
whose transcript was N words and whose end of speech was at T" and "the gate
that dropped it" are one query and not a correlation by timestamp. The id
exists only after the marks row is written, so **whoever ends the turn writes
the row**: a driving `VoiceSession` sets `Turn.records_null_run` and writes it
in `_finish_turn` with the id it just got back; every other submitter (the Pi
over `/robot`, which is the deployed path) leaves the flag False and
`GateStack` writes the row, resolving the id with `find_turn_marks_id` over the
rows the mic socket has already written. Never both.
"""

from __future__ import annotations

import dataclasses
import logging
from collections.abc import Mapping
from typing import Any

from ..row_keys import (
    MARKS_TRANSCRIPT_CHARS,
    MARKS_TRANSCRIPT_WORDS,
    PLAYED_MS_PI,
    TURN_MARKS_EVENT,
)
from .heard import NOTHING, Listening

log = logging.getLogger(__name__)

#: The `ledger.source` both rows are written under. Unchanged, deliberately.
LEDGER_SOURCE = "gateway"
#: The `json.event` discriminators, beside `turn_marks` and `decode_pacing`.
NULL_RUN_EVENT = "turn_null_run"
ABORTED_EVENT = "run_aborted"
#: Task 30 Part C. One per reply whose SPEECH was dropped: the one that was
#: speaking when a barge-in landed, each one that was waiting behind it, and
#: the one a third arrival displaced from the queue. It sits beside
#: `run_aborted` rather than inside it because the two are different events on
#: different objects -- `run_aborted` is the RUN's terminal, written once by
#: the engine, and most of these replies have no such row at all: at a barge
#: the run the Pi aborts is the one still decoding, while the reply that was
#: audible finished streaming seconds earlier and ends only here.
DROPPED_SPEECH_EVENT = "speech_dropped"

# ------------------------------------------------------------ why a run died

#: The Pi cut the reply off for the user (`docs/rules/voice-gateway.md` 4).
WHY_BARGE_IN = "barge_in"
#: The body's link to this run failed: its hub client overflowed, or the
#: driving socket crashed.
WHY_DRIVE_SOCKET = "drive_socket"
#: A voice turn out-ranked the run and took the slot (`engine.py` PREEMPT).
WHY_VOICE_PREEMPT = "voice_preempt"
#: The stall timer fired.
WHY_WATCHDOG = "watchdog"
#: A cancel from the console.
WHY_CONSOLE_CANCEL = "console_cancel"
#: The merge path: the half-reply stub is deliberately not persisted.
WHY_SUPERSEDED = "superseded"
#: The turn aged out of the depth-1 queue slot; it never had a `Run`.
WHY_QUEUE_AGE_CAP = "queue_age_cap"
#: The engine is closing.
WHY_SHUTDOWN = "shutdown"
#: A session reset.
WHY_SESSION_RESET = "session_reset"
#: The body sent `chat.abort` and did not say which of its reasons it was.
#: RRRobot's `brain_bridge.abort` omits `reason` on every caller but the
#: supersede merge (`robot/src/rrrobot/brain_bridge.py:472-484`, read-only
#: citation), so the brain defaults it to `user` (contract
#: `body-protocol-v1.md`, `run_state.reason`) and the cause is genuinely not
#: on the wire. Recording this rather than guessing `barge_in` is the point:
#: the count of these rows is the finding, and the fix is the Pi sending a
#: reason.
WHY_BODY_ABORT = "body_abort"
#: BRIEF 650 (with 600's ruling 1): an inner-life pass a reply took -- held
#: for his reply, resubmitted (`engine.HELD_FOR_REPLY_REASON`), never lost.
WHY_HELD_FOR_REPLY = "held_for_reply"
#: Anything else. The raw `reason` is on the row beside it.
WHY_UNKNOWN = "unknown"

WHYS = (
    WHY_BARGE_IN,
    WHY_DRIVE_SOCKET,
    WHY_VOICE_PREEMPT,
    WHY_WATCHDOG,
    WHY_CONSOLE_CANCEL,
    WHY_SUPERSEDED,
    WHY_QUEUE_AGE_CAP,
    WHY_SHUTDOWN,
    WHY_SESSION_RESET,
    WHY_BODY_ABORT,
    WHY_HELD_FOR_REPLY,
    WHY_UNKNOWN,
)

# ------------------------------------------- why a reply was never spoken

#: A barge-in cleared the floor (`gateway_voice/floor.py`, task 30 Part C).
#: The word the brief uses, so a reader greps for what Ryan said.
DROP_BARGE = "barge"
#: The queue was full (two) and a third reply displaced this one.
DROP_QUEUE_REPLACED = "queue_replaced"
#: This reply's own run ended `aborted` or `error` while it waited its turn,
#: so there was never going to be anything to say.
DROP_RUN_TERMINAL = "run_terminal"
#: TASK 111 D.4, 2026-09-26. The TTS engine's `health()` raised at this reply's
#: lazy connect (`gateway_voice/session.py:_open_tts`), so there was never going
#: to be audio: one reply, dropped, and the socket asks again on the next one.
#:
#: WHY THE ROW EXISTS. `_tts_failed` and `_tts_failures` were in-memory
#: per-socket fields whose only readers were two log lines -- the docstring at
#: `_open_tts` says so in the source, "read by nothing that decides anything" --
#: and `VoiceSession` has no `health()` to put them on, because `/health`'s
#: `voice` block is built from module-level singletons and cannot reach a
#: per-socket object. A reply that cannot be spoken IS a dropped speech, so the
#: row that already carries every other way a reply goes unspoken carries this
#: one too, and the count rides on it as `tts_failures`.
#:
#: The word is `protocol.ERROR_TTS_UNAVAILABLE`'s, deliberately: the client was
#: told `tts_unavailable` in the same breath, and a reader comparing the frame
#: the shell got against the row the store kept should not have to translate.
DROP_TTS_UNAVAILABLE = "tts_unavailable"

DROPS = (DROP_BARGE, DROP_QUEUE_REPLACED, DROP_RUN_TERMINAL, DROP_TTS_UNAVAILABLE)

#: `role` on the row: was this the reply being spoken, or one waiting behind it?
ROLE_SPEAKING = "speaking"
ROLE_QUEUED = "queued"


#: Who asked for the abort. The engine's own call sites are `engine`; a
#: `chat.abort` frame off the `/robot` socket is `body`; the console has no
#: cancel today (there is no `engine.abort` caller under `brain/console/`) and
#: the origin exists so that the one it grows is separable from a barge-in on
#: the day it is wired, rather than being back-filled from a reason string.
ORIGIN_ENGINE = "engine"
ORIGIN_BODY = "body"
ORIGIN_CONSOLE = "console"

#: `RunEngine.abort`'s `reason` -> the cause. Only strings that *name* a cause
#: are in here; `user` deliberately is not (see `WHY_BODY_ABORT`).
_REASON_WHY: dict[str, str] = {
    "barge": WHY_BARGE_IN,
    "barge_in": WHY_BARGE_IN,
    "barge-in": WHY_BARGE_IN,
    "robot-overflow": WHY_DRIVE_SOCKET,
    "drive-crash": WHY_DRIVE_SOCKET,
    "preempt": WHY_VOICE_PREEMPT,
    "stall-timeout": WHY_WATCHDOG,
    "console": WHY_CONSOLE_CANCEL,
    "console-cancel": WHY_CONSOLE_CANCEL,
    "superseded-merge": WHY_SUPERSEDED,
    "queue-age-cap": WHY_QUEUE_AGE_CAP,
    "shutdown": WHY_SHUTDOWN,
    "reset": WHY_SESSION_RESET,
    "daily-reset": WHY_SESSION_RESET,
    #: BRIEF 650: `engine.HELD_FOR_REPLY_REASON`, spelled here because this
    #: module imports nothing from the engine.
    "held_for_reply": WHY_HELD_FOR_REPLY,
}


def abort_why(reason: str | None, *, origin: str = ORIGIN_ENGINE) -> str:
    """The cause of one `ABORTED` terminal. Pure, and never raises.

    A reason that names a cause wins, whoever sent it -- the Pi's
    `superseded-merge` is a supersede from either end. Otherwise the origin
    decides, and `body` becomes `body_abort` rather than `barge_in`: recording
    the effect in place of the cause is the defect being fixed here, and
    "the body asked and did not say why" is a true statement where "the user
    barged in" would be a guess.
    """
    key = (reason or "").strip().lower()
    mapped = _REASON_WHY.get(key)
    if mapped is not None:
        return mapped
    if origin == ORIGIN_CONSOLE:
        return WHY_CONSOLE_CANCEL
    if origin == ORIGIN_BODY:
        return WHY_BODY_ABORT
    return WHY_UNKNOWN


def abort_cause(
    reason: str | None,
    *,
    origin: str = ORIGIN_ENGINE,
    by_trigger: str | None = None,
) -> str:
    """BRIEF 530: the cause as the `runs` ABORTED row's `error` carries it.

    `why`, then `:` and the causing turn's trigger when one is known --
    `superseded:voice` is his own next fragment, `barge_in` the Pi's barge.
    The join 529 made (`turns` to `runs.state`) then reads the cause without
    a LIKE over the ledger. Pure, and never raises.
    """
    cause = abort_why(reason, origin=origin)
    return f"{cause}:{by_trigger}" if by_trigger else cause


def is_body_barge(reason: str | None) -> bool:
    """Is this `aborted` terminal **the Pi's barge-in, as it delivers it today**?

    Task 30 Part C item 2, and the whole of the gateway's barge judgement. The
    Pi's rule (`docs/rules/voice-gateway.md` 4, "Final during TTS
    disposition") is: a user final during playback that its echo and
    speech-run gates admit becomes a turn *and a clobber* -- `chat.abort` then
    `chat.send` on `/robot`. The abort IS the Pi's decision, already made and
    already filtered; all the gateway has to do is recognise it, and it adds
    no test of its own about whether the speech was addressed to the robot.
    That question -- 143 of Ryan's 187 turns aborted on 2026-09-11 while the
    robot overheard a phone call -- is deferred until perception exists
    (`turn/heard.py`), and guessing at it here is exactly what was deferred.

    So: the reason names a barge, or it is the body's unlabelled abort
    (`WHY_BODY_ABORT`, which is what RRRobot sends: `brain_bridge.abort` omits
    `reason` on every caller but the supersede merge). The ENGINE's own aborts
    -- `preempt`, `stall-timeout`, `robot-overflow`, `queue-age-cap`,
    `shutdown`, `reset` -- name themselves and are not barges: nobody spoke.

    `origin` is not on the wire (`body/frames.run_state` carries `run_id`,
    `state` and `reason`), which is why this reads the reason with
    `ORIGIN_BODY` assumed and then *excludes* the reasons that name an engine
    cause. A reason string is a closed set on one side and free text on the
    other, and only the closed side can be trusted to mean what it says.
    """
    return abort_why(reason, origin=ORIGIN_BODY) in (WHY_BARGE_IN, WHY_BODY_ABORT)


# ------------------------------------------------- what the gate could see


@dataclasses.dataclass(frozen=True, slots=True)
class RoomSeen:
    """`n_present` and its freshness, **as the gate read them**.

    `n_present` is `gates.n_present_from`'s answer, which is 1 when the room
    is unreadable -- the solo bypass, "fail-open means SOLO means respond".

    **CITATION RE-POINTED, TASK 228:** the sentence quoted is RRRobot's
    `_floor_gate`, not a line in this tree's `engine.py` -- that file's
    532-533 are a function signature's defaults, and the citation was
    re-emitted from memory in three code comments and twice in brief 228
    before anyone opened it (brief 228's 12:07Z amendment (d)).
    `gates.n_present_from`'s own docstring, which carries the rule and lives
    beside the `return 1`.

    **AND THE BYPASS NO LONGER DECIDES A VOICE TURN.** Task 228's addressing
    gate runs after the floor gate and is the authority for `voice`, so a 1
    from this fallback reaches a state machine that treats an unreadable
    roster as "cannot tell" and admits with the roster's own word on the row.
    The reading below is unchanged and is now telemetry rather than a verdict.

    A 1 that came from that fallback and a 1 that came
    from a fresh snapshot of one person are the same integer and not the same
    fact, so `fresh` says which, and `age_s` says by how much the snapshot
    missed the window when it did.
    """

    n_present: int = 1
    fresh_s: float = 0.0
    fresh: bool = False
    age_s: float | None = None

    def as_json(self) -> dict[str, Any]:
        return {
            "n_present": int(self.n_present),
            "n_present_fresh_s": round(float(self.fresh_s), 3),
            "n_present_fresh": bool(self.fresh),
            "room_age_s": None if self.age_s is None else round(float(self.age_s), 3),
        }


@dataclasses.dataclass(frozen=True, slots=True)
class GateOutcome:
    """One dropped turn, as the gate that dropped it saw it.

    Stamped on the `Turn` by `GateStack.decide` so the submitter that owns the
    turn's end can write the row with the `turn_marks` id in it. `gate` and
    `reason` are copied off the `GateDecision` unchanged -- `GateStack`'s own
    vocabulary, not a translation of it.
    """

    gate: str
    reason: str
    room: RoomSeen
    trace: tuple[str, ...] = ()
    ms: float = 0.0


def build_null_run_row(
    outcome: GateOutcome,
    *,
    session_id: str,
    speaker: str | None = None,
    trigger: str = "voice",
    via: str | None = None,
    client_msg_id: str | None = None,
    transcript: str = "",
    turn_marks_id: int | None = None,
) -> dict[str, Any]:
    """The `json` payload of one `turn_null_run` row. Pure, so the test is cheap.

    The transcript's **characters and words**, not the transcript: the text is
    already on the `turn_marks` row this joins to, and a second copy of every
    dropped utterance in the ledger is a corpus nobody asked for.
    """
    text = transcript or ""
    row: dict[str, Any] = {
        "event": NULL_RUN_EVENT,
        "session_id": session_id,
        "speaker": speaker,
        "trigger": trigger,
        "via": via,
        "client_msg_id": client_msg_id,
        "gate": outcome.gate,
        "reason": outcome.reason,
        "transcript_chars": len(text),
        "transcript_words": len(text.split()),
        "turn_marks_id": None if turn_marks_id is None else int(turn_marks_id),
        "trace": list(outcome.trace),
        "ms": round(float(outcome.ms), 1),
    }
    row.update(outcome.room.as_json())
    return row


def build_aborted_row(
    *,
    run_id: str,
    session_id: str,
    reason: str,
    origin: str = ORIGIN_ENGINE,
    streamed: bool,
    deltas: int = 0,
    chars: int = 0,
    ttft_ms: int | None = None,
    total_ms: int | None = None,
    trigger: str | None = None,
    via: str | None = None,
    client_msg_id: str | None = None,
    gate: str | None = None,
    listening: Listening | None = None,
    played_ms_pi: float | None = None,
    by_trigger: str | None = None,
    by_run_id: str | None = None,
) -> dict[str, Any]:
    """The `json` payload of one `run_aborted` row. Pure.

    BRIEF 530: `by_trigger` and `by_run_id` name the turn that caused the
    abort when the engine knows it -- a merge's fragment, a preempting turn --
    so `superseded` says by what, and "his own next fragment" is read off the
    row instead of inferred from the turn after it. `None` where no turn is
    the cause (a body barge, the watchdog, a shutdown).

    `streamed` is the required field results 29 asked for: 107 of the 193
    aborted runs had already begun streaming, and "the reply died before it
    started" and "the reply died mid-sentence" are different faults with the
    same terminal. `deltas` and `chars` are the evidence behind it -- how many
    `assistant_delta` frames had left and how much text the run held -- so the
    boolean can be checked rather than trusted.

    `listening` is Part B.3's follow-up and carries twelve more fields, on
    EVERY aborted row and null where unknown (`heard.Listening.as_json`). It
    is here rather than in a second row because the question it answers --
    was this barge deliberate, was it the room, or was it the robot's own
    voice -- has to be answerable in the same `select` as `why`, and a second
    row would make it a join against a table with no key but a timestamp.

    The three readings, from one query over these rows:

        select json_extract(json,'$.heard_while_speaking') as self_audible,
               json_extract(json,'$.heard_kind')           as kind,
               count(*)                                    as aborts,
               json_extract(json,'$.heard_text')           as text
          from ledger
         where source='gateway'
           and json_extract(json,'$.event')='run_aborted'
         group by self_audible, kind

    `self_audible = 1` is reading 3, the robot hearing itself, counted and not
    inferred. `self_audible = 0` splits between readings 1 and 2 on the text,
    which is on the row: a directed barge ("stop", "hey reachy", a fresh
    question) against room conversation. `self_audible IS NULL` is an abort
    with no utterance behind it at all, which is neither of the three and was
    invisible before.

    ------------------------------------------------------------------
    `played_ms_pi` -- TASK 135 PART B, results 118 8.5
    ------------------------------------------------------------------

    **THE DEFECT.** This row's answer to "did the robot finish saying it" was
    read off `speaking_audio_ms`, and results 118 8.5 found it reading `0`
    while **0.32 s was audible**: 0.64 s synthesised, `cleared_samples: 5120`
    at 16 kHz discarded, and the published figure built by subtracting a
    DISCARD counter from the synthesis length. A discard counter is not a
    playback counter, and `buffered_max` is a high-water mark rather than a
    total, so neither number the row carried could answer the question. The
    witness who could was in the room: Ryan heard the speech.

    **THE FIX IS A DIFFERENT SOURCE, NOT A DIFFERENT SUM.** `played_ms_pi` is
    the Pi's own `played_s` for this run (`samples_out / device_rate`, body
    0.8.7, `body/src/body/frames.py:543`), and the name says so, because this
    row now carries three true quantities that a hurried reader will mistake
    for each other:

      * `speaking_audio_ms` -- PCM this process handed the speaking socket,
        "what the Pi COULD have played" (`heard.Speaking`, ruling 4), and
        `None` when the socket was not playing at the abort's instant.
      * `speaking_elapsed_ms` -- wall clock since `audio.start`.
      * `played_ms_pi` -- what the DEVICE was given, measured on the Pi
        against its own rate.

    `speaking_audio_ms` KEEPS ITS MEANING AND ITS SPELLING. It is not
    repaired, renamed or removed: every row written before today means the
    gateway's count by it, `bench/83/gx10-1/in-flight.md` derives the
    in-flight lead from `speaking_audio_ms - speaking_elapsed_ms`, and a
    field that quietly changes source under one name is the "instrument
    arriving" fault CLAUDE.md names three times. What changes is which field
    answers the question.

    **`None`, NEVER `0`.** An abort with no `speaker_report` for its run has
    not been measured, and a `0` would say nothing reached the room -- three
    zeros meaning "not measured" is a recorded fault of this repo and this is
    the row it was recorded on. `brain/turn/played.py` names the cases that
    legitimately read `None`, of which one is common at a barge: `chat.abort`
    and the cancelled `speaker_report` are two frames, and `_record_aborted`
    runs inside `_finalize` before the second can land. **THE UNTIDY CASE IS
    THE ONE THIS FIELD EXISTS FOR** -- an abort AFTER the audio finished,
    where `cleared_samples` reads 0 exactly as it does for an abort at the
    first word (`body/src/body/frames.py:513-517` says so at the emitter) and
    `played_ms_pi` reads the full length.

    **THIS ROW IS THE ONLY CARRIER, AND THE PATH IS UNMEASURED (2026-10-03).**
    Task 135 Part B put the field on `turn_marks` as well. That half was
    removed: `turn_marks` is written when the gateway stops sending and the
    `speaker_report` lands 1.5 to 2.0 s later, so the key was non-null on 0 of
    12 rows since the 04:42:22Z restart and structurally could not be
    otherwise. The ordering HERE is genuinely different -- the untidy case has
    its report already in hand -- but that is an argument from the writers and
    **not a measurement: 0 `run_aborted` rows carry the key, all-time**,
    because no run has aborted since it landed. The first abort is the
    measurement. Until one happens, a reader of this field must treat its
    absence over a window as "no abort was recorded with it", not as evidence
    about playback, and nothing here claims the path works.
    `tests/rules/test_played_ms_pi.py::
    test_the_abort_row_is_the_only_carrier_and_the_path_is_unmeasured` is where
    that stands written as a check rather than a comment.
    """
    row: dict[str, Any] = {
        "event": ABORTED_EVENT,
        "run_id": run_id,
        "session_id": session_id,
        "why": abort_why(reason, origin=origin),
        "reason": reason or "",
        "origin": origin,
        "streamed": bool(streamed),
        "deltas": int(deltas),
        "chars": int(chars),
        "ttft_ms": None if ttft_ms is None else int(ttft_ms),
        "total_ms": None if total_ms is None else int(total_ms),
        "trigger": trigger,
        "via": via,
        "client_msg_id": client_msg_id,
        "gate": gate or None,
        #: TASK 135 PART B. Present on EVERY aborted row, `None` when the
        #: body reported no playback for this run. Written here rather than
        #: inside `Listening` because its source is the BODY socket's
        #: `speaker_report`, not the speaking socket's probe, and a field's
        #: home is its writer.
        PLAYED_MS_PI: None if played_ms_pi is None else round(float(played_ms_pi), 1),
        #: BRIEF 530: the cause's turn, beside `why`.
        "by_trigger": by_trigger or None,
        "by_run_id": by_run_id or None,
    }
    # Beside `why`, never inside it: `why` and every field above keep the
    # exact shape and meaning they had this morning, and a reader of the
    # 143 rows from 2026-09-11 can put them next to tomorrow's.
    row.update((listening or NOTHING).as_json())
    return row


def build_dropped_speech_row(
    *,
    why: str,
    role: str,
    run_id: str,
    session_id: str,
    socket_id: str = "",
    client_msg_id: str | None = None,
    barge_run_id: str | None = None,
    queue_depth: int = 0,
    queued_ms: float | None = None,
    unspoken_chars: int = 0,
    spoke: bool = False,
    listening: Listening | None = None,
    gate: dict[str, Any] | None = None,
    stamps: dict[str, Any] | None = None,
    tts_failures: int | None = None,
) -> dict[str, Any]:
    """The `json` payload of one `speech_dropped` row. Pure, so the test is cheap.

    Task 30 Part C item 2. **It does not carry the outcome.** What became of a
    reply's audio has one home -- `turns.speech_outcome`, migration 0009, which
    the recorder writes -- and a second copy in the ledger is a number that can
    disagree with it. This row says *why the speech stopped*, which is the half
    that had nowhere to live: a queued reply the floor dropped never reaches
    `RunObserver`'s terminal branch (the session's audio is open, so
    `note_run_end` is not its business) and never reaches `run_aborted`
    (its run may be perfectly `final`), so without this row the reason is
    nowhere.

    `spoke` is `streamed`'s counterpart on `run_aborted` and is why both are
    required rather than nice: "the reply died before it made a sound" and "the
    reply was cut off mid-sentence" are different faults and, at a barge, the
    first is the queue's normal case and the second is the speaker's.

    `listening` is `heard.Listening`, the same twelve fields `run_aborted`
    carries and for the same reason: whether a barge was deliberate, the room,
    or the robot's own voice has to be answerable in the same `select`. The
    cause of the barge is NOT judged here -- Ryan deferred that until
    perception exists; these rows are what will answer it.
    """
    row: dict[str, Any] = {
        "event": DROPPED_SPEECH_EVENT,
        "why": why,
        "role": role,
        "run_id": run_id,
        "session_id": session_id,
        "socket_id": socket_id or None,
        "client_msg_id": client_msg_id,
        # The run the floor was cleared for, when there was one: the join from
        # a silenced reply to the turn that silenced it.
        "barge_run_id": barge_run_id,
        # How many replies were waiting when this one was dropped, and how long
        # this one had waited. `queued_ms` is null for the reply that was
        # speaking, which never waited.
        "queue_depth": int(queue_depth),
        "queued_ms": None if queued_ms is None else round(float(queued_ms), 1),
        # Characters of this reply that were accumulated and never spoken.
        "unspoken_chars": int(unspoken_chars),
        "spoke": bool(spoke),
    }
    row.update((listening or NOTHING).as_json())
    if gate:
        # TASK 39 PART E. The barge-in decision moved to the gateway as a
        # table of rules (`gateway_voice/gates.py`), and these are its four
        # fields: the deciding gate's reason, whether it fired, WHICH SIGNAL
        # said the robot was audible (`playback` from the body's own device
        # position, or `gateway_send` -- the degraded fallback held for
        # `DRAIN_GUARD_S`), and every gate that also voted to suppress.
        #
        # Added rather than merged into `why`: `why` is the floor's closed set
        # (`barge` | `queue_replaced` | `run_terminal`) and says what happened
        # to the SPEECH; these say what decided. Absent on every row whose
        # barge came from somewhere else, which is the deployed Pi's
        # `chat.abort` path -- and absent, not null, so a row from before this
        # part and a row whose barge had no gate read the same way.
        row.update(dict(gate))
    if stamps:
        # TASK 93 PART C: `barge_decided_ts`, `barge_sent_ts` and the measured
        # `barge_decide_to_sent_ms` between them. Added the same way `gate` was
        # and for the same reason -- they are a third subject, WHEN, beside
        # what happened and what decided -- and ABSENT rather than null on
        # every row whose barge this gateway did not decide, which is the
        # deployed Pi's `chat.abort` path and every non-barge drop. A null
        # would claim a gateway decision with no time on it; an absent key is
        # the truth, and reads the same as every row written before this part.
        #
        # `speech_dropped.ts` is NOT either of these. It is when this row was
        # written, which is after `floor.barge` -> `drop_speech`, which is
        # after the frame went out: 1,087 ms after it on one barge of
        # 2026-09-24. Results 83 section 8.2 is the reason the pair exists.
        row.update(dict(stamps))
    if tts_failures is not None:
        # TASK 111 D.4: consecutive replies on this socket whose lazy TTS
        # connect failed, this one included. Added the way `gate` and `stamps`
        # were and for the same reason -- ABSENT rather than null on every row
        # whose drop had nothing to do with the TTS engine, so a row written
        # before this part and a barge row read the same way.
        row["tts_failures"] = int(tts_failures)
    return row


# ------------------------------------------------------------- the join

#: How many of the newest `source='gateway'` rows `find_turn_marks_id` reads
#: before giving up. A drop is rare and the marks row it wants was written
#: seconds earlier by the socket that transcribed the utterance; this bounds
#: the read so a wedged or busy ledger can never make the lookup expensive.
MARKS_LOOKBACK = 64


def find_turn_marks_id(
    store: Any,
    *,
    session_id: str,
    transcript: str = "",
    lookback: int = MARKS_LOOKBACK,
) -> int | None:
    """The `ledger.id` of the `turn_marks` row this dropped turn belongs to.

    For the deployed topology only, and it is read-only. The microphone socket
    runs with `drive=0` (`VoiceConfig.drive_turns` default False): it writes its
    `turn_marks` row at the `final`, forwards the transcript to the Pi, and the
    Pi submits the turn over `/robot` a moment later -- so by the time a gate
    drops it, the row exists and is one of the newest on the session.

    The match is **session and transcript shape**, newest first, never bare
    recency: a row whose `transcript_chars` and `transcript_words` differ is
    some other turn, and a wrong join is worse than none. Returns None rather
    than guessing, and never raises -- a record is never worth a turn.
    """
    want_chars = len(transcript or "")
    want_words = len((transcript or "").split())
    try:
        rows = store.query(
            "ledger", where={"source": LEDGER_SOURCE}, order="id desc", limit=int(lookback)
        )
    except Exception:  # noqa: BLE001 - the lookup is a convenience, not a duty
        log.debug("turn_marks lookup failed", exc_info=True)
        return None
    for row in rows:
        payload = row.get("json")
        if not isinstance(payload, Mapping):
            continue
        if payload.get("event") != TURN_MARKS_EVENT:
            continue
        if payload.get("session_id") != session_id:
            continue
        if payload.get("run_id") is not None:
            continue  # that turn got a run; it is not this one
        if payload.get(MARKS_TRANSCRIPT_CHARS) != want_chars:
            continue
        if payload.get(MARKS_TRANSCRIPT_WORDS) != want_words:
            continue
        ident = row.get("id")
        return int(ident) if isinstance(ident, int) else None
    return None


def write_row(store: Any, row: Mapping[str, Any], *, writer: str) -> int | None:
    """Append one of these rows. Never raises: a record is never worth a turn."""
    if store is None:
        return None
    try:
        return int(store.append("ledger", {"source": LEDGER_SOURCE, "json": dict(row)},
                                writer=writer))
    except Exception:  # noqa: BLE001 - every other `source='gateway'` writer does this
        log.debug("the %s ledger row was not stored", row.get("event"), exc_info=True)
        return None


__all__ = [
    "ABORTED_EVENT",
    "DROPPED_SPEECH_EVENT",
    "DROPS",
    "DROP_BARGE",
    "DROP_QUEUE_REPLACED",
    "DROP_RUN_TERMINAL",
    "DROP_TTS_UNAVAILABLE",
    "LEDGER_SOURCE",
    "MARKS_LOOKBACK",
    "NULL_RUN_EVENT",
    "ORIGIN_BODY",
    "ORIGIN_CONSOLE",
    "ORIGIN_ENGINE",
    "ROLE_QUEUED",
    "ROLE_SPEAKING",
    "WHYS",
    "WHY_BARGE_IN",
    "WHY_BODY_ABORT",
    "WHY_CONSOLE_CANCEL",
    "WHY_DRIVE_SOCKET",
    "WHY_HELD_FOR_REPLY",
    "WHY_QUEUE_AGE_CAP",
    "WHY_SESSION_RESET",
    "WHY_SHUTDOWN",
    "WHY_SUPERSEDED",
    "WHY_UNKNOWN",
    "WHY_VOICE_PREEMPT",
    "WHY_WATCHDOG",
    "GateOutcome",
    "RoomSeen",
    "abort_cause",
    "abort_why",
    "build_aborted_row",
    "build_dropped_speech_row",
    "build_null_run_row",
    "find_turn_marks_id",
    "is_body_barge",
    "write_row",
]
