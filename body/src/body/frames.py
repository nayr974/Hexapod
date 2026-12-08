"""Body protocol v2, the body's half: `docs/contracts/body-protocol-v2.md`.

Task 37 Part A.3: "the contract test on both sides ... every frame in the
schema has a producer test and a consumer test." This module is the body's
half of both. It is the producer of the eleven body-to-brain frames and the
consumer of the fifteen brain-to-body ones, and it is pure: no socket, no
audio, no motion, no hardware. Part B puts a shell around it.

WHY PURE, AND WHY THAT IS THE POINT

  A consumer test has to assert an EFFECT, not that a parser did not raise.
  `BodyState` is that effect, made inspectable: the hold the body is under,
  the mute it converged to, the beeps gate, the run buffers it drops on a
  session boundary. Nothing here waits on anything, so no test of it can
  block -- which is the shape results 34 recorded a contract test blocking
  forever on.

  It also means this module can be read against the contract line by line
  without a Pi in the room, which is the only way Part A can be finished
  before Part B touches one.

WHAT IT REFUSES

  `apply()` returns False for the six frames contract section 8 keeps off the
  robot socket (`user_message`, `tool_call`, `speaker_relabel`, `wake`,
  `inner_voice`, `iv_proposal`). A body that received one is looking at a
  brain that broke the contract, and the honest answer is to ignore it and
  say so -- invariant 12 is "ignore unknown types", not "crash", and a body
  that crashed on a frame the console needs would be a worse bug than the one
  it caught.

DEPENDENCIES

  None. `body/pyproject.toml` declares no dependency and this module adds
  none: the workspace `.venv` is the LIVE brain's, so a dependency added here
  is installed into a running process's environment at its next start
  (the argument `perception/row_keys.py` already makes).
"""

from __future__ import annotations

import datetime as _dt
from dataclasses import dataclass, field
from typing import Any

Frame = dict[str, Any]

#: Contract 1 and 2.0. What `hello.protocol` must say.
PROTOCOL = "body/2"

#: Contract 2.4. v2's backoff, where v1's Pi used 1 s doubling to a 30 s cap.
BACKOFF_MIN_S = 0.25
BACKOFF_MAX_S = 5.0

#: Contract 2.4. A close this soon after the handshake is a refusal, not a
#: link failure, and must NOT reset the backoff. `/robot` accepts the socket
#: and then closes it 4401, so a body with the wrong token sees a successful
#: handshake and, without this rule, reconnects once a second for ever
#: (`bench/10/partB/00-token-carriers.md` section 4b).
AUTH_FAIL_WINDOW_S = 2.0
UNAUTHORIZED_CLOSE_CODE = 4401

#: Contract 3.2: the body's own abort causes, closed, one per real call site.
ABORT_REASONS: tuple[str, ...] = (
    "barge_in",
    "superseded",
    "superseded_merge",
    "stale_ack",
    "shutdown",
)

#: Contract 3.6 and 3.7.
TOUCH_SENSORS: tuple[str, ...] = ("head", "antenna_left", "antenna_right", "body")
IMU_EVENTS: tuple[str, ...] = ("bump", "tilt", "upright")

#: Contract 3.8.
PLAYBACK_STATES: tuple[str, ...] = ("start", "position", "end", "cancelled")

#: Contract 3.10. `unknown` first, because it is the value a body that has not
#: looked must report.
FAULT_STATES: tuple[str, ...] = ("unknown", "ok", "fault")

#: Contract 3.10, CHANGE-LOG 2026-09-14: the two keys `status.camera_detail`
#: must carry when it is present at all. Spelled once, here, and read by the
#: builder below, by the schema's `required`, and by the brain's parser --
#: never as three separate strings that have to agree.
CAMERA_DETAIL_REQUIRED: tuple[str, ...] = ("faults", "last_fault")

#: Contract 3.10, CHANGE-LOG 2026-09-14: the four keys `status.motion_detail`
#: must carry when it is present at all. FOUR where `camera_detail` needs two,
#: and the extra pair is the reason the field exists: the app this motion code
#: was lifted from reports a healthy send rate while nothing moves, because it
#: counts one number before the send and swallows the exception at debug
#: (`docs/rules/body-motion.md` 19.6 item 2). An object that says it is motion
#: health and carries no send counts is unreadable, so it would pass for ever.
#: Spelled once, here, and read by the builder below, by the schema's
#: `required`, and by the conformance test -- never as three strings that have
#: to agree.
MOTION_DETAIL_REQUIRED: tuple[str, ...] = (
    "faults",
    "last_fault",
    "sends_attempted",
    "sends_acknowledged",
)

#: Contract 3.10. Every 5 s and on change.
STATUS_PERIOD_S = 5.0

#: BRIEF 655 (contract 3.10, CHANGE-LOG 2026-11-26): the optional objects
#: that carry what only the Pi's `/status` showed. Each is ABSENT, never
#: empty, when the body has nothing to read it from (`camera_detail`'s rule),
#: and each is passed through as its producer built it. Spelled once, here,
#: and read by the builder, the status thread and the conformance test.
STATUS_DETAIL_OBJECTS: tuple[str, ...] = (
    "motor_detail",
    "touch_detail",
    "emotion_detail",
    "eyes_detail",
    "tone_detail",
)
#: BRIEF 655: the three objects added INSIDE `motion_detail`, optional there.
MOTION_DETAIL_OPTIONAL: tuple[str, ...] = ("head_follow", "send_limiter", "body_follow")

#: Contract 4.0: what this body acts on.
ROBOT_FRAMES: tuple[str, ...] = (
    "hello",
    "user_message_ack",
    "assistant_delta",
    "run_state",
    "mood",
    "mute",
    "beeps",
    "rest",
    "session_reset",
    "gaze",
    "look_at",
    "sfx",
    "emotion",
    "base_state",
    "volume",
    "conversation",
    "sfx_levels",
    "antennas",
)

#: Contract 4.16, brief 536 (body 0.8.20): the three filler-sound family
#: scales, their closed bounds (`shell/sfx.py:SfxBanks.set_scales`' clamp) and
#: the value a body plays at until a frame arrives (`DEFAULT_*_VOLUME`).
#: Written out here for `POSITION_SOURCES`' reason -- the body does not import
#: the brain -- and asserted equal to `brain.body.v2`'s by the conformance test.
SFX_LEVEL_FIELDS: tuple[str, ...] = ("beep", "chirp", "thinking")
SFX_LEVEL_MIN = 0.0
SFX_LEVEL_MAX = 4.0

#: Contract 4.14, added 2026-09-15. The closed bounds of `volume.level`, and
#: the value a body uses until a `volume` frame arrives. FULL SCALE is the
#: right default and not the knob's 70: this number is what the body plays at
#: before the brain has said anything, and a body that quietly attenuated its
#: own voice by 30 % on every boot would be a fault nobody could see. The
#: brain's converge push (2.1 step 5) replaces it within milliseconds of the
#: socket coming up, and `brain/body/v2.py:DEFAULT_VOLUME_LEVEL` (70) is the
#: value it pushes when the store has never been written.
VOLUME_MIN = 0
VOLUME_MAX = 100
DEFAULT_VOLUME_LEVEL = VOLUME_MAX

#: Contract 4.0 and section 8: in the family, never on this socket.
NON_ROBOT_FRAMES: tuple[str, ...] = (
    "user_message",
    "tool_call",
    "speaker_relabel",
    "wake",
    "inner_voice",
    "iv_proposal",
)


def iso_ms(when: _dt.datetime | None = None) -> str:
    """Contract invariant 14: ISO-8601 UTC, exactly 3 fractional digits, `Z`.

    The same spelling as `brain.body.v2.iso_ms`, and written out twice rather
    than imported for the reason `perception/row_keys.py` gives: the body must
    not import the brain. The conformance test asserts the two agree, which is
    what makes the duplication a contract and not a copy.
    """
    moment = when or _dt.datetime.now(_dt.UTC)
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=_dt.UTC)
    moment = moment.astimezone(_dt.UTC)
    return moment.strftime("%Y-%m-%dT%H:%M:%S.") + f"{moment.microsecond // 1000:03d}Z"


# ------------------------------------------------- body to brain: the producer


def chat_send(
    text: str,
    *,
    client_msg_id: str,
    speaker: str | None = None,
    speaker_epoch: str | None = None,
    system_context: str | None = None,
    supersedes_run_id: str | None = None,
    ts: str | None = None,
) -> Frame:
    """Contract 3.1. `client_msg_id` is required of a v2 body (6.7).

    A null-id ack then means "a turn you did not send" and is ignored rather
    than matched loosely -- which matters because the brain's own autonomous
    turns now carry real, namespaced ids (`presence:46130`,
    `brain/mind_loop/presence.py:469`, results 35 F.3).
    """
    frame: Frame = {
        "type": "chat.send",
        "ts": ts or iso_ms(),
        "text": text,
        "speaker": speaker,
        "speaker_epoch": speaker_epoch,
        "client_msg_id": client_msg_id,
    }
    if system_context is not None:
        frame["system_context"] = system_context
    if supersedes_run_id is not None:
        frame["supersedes_run_id"] = supersedes_run_id
    return frame


def chat_abort(run_id: str | None, reason: str, *, ts: str | None = None) -> Frame:
    """Contract 3.2. `reason` is required and closed.

    `brain/turn/why.py`'s `WHY_BODY_ABORT` is, verbatim, "The body sent
    `chat.abort` and did not say which of its reasons it was", and its
    docstring names the fix: "the fix is the Pi sending a reason." This is
    that. Raising on a reason outside the set is deliberate: the producer test
    is the last place a wrong one can be caught cheaply.
    """
    if reason not in ABORT_REASONS:
        raise ValueError(f"chat.abort reason must be one of {ABORT_REASONS}: {reason!r}")
    return {"type": "chat.abort", "ts": ts or iso_ms(), "run_id": run_id, "reason": reason}


def chat_overheard(
    text: str,
    *,
    speaker: str | None = None,
    speaker_epoch: str | None = None,
    ts: str | None = None,
) -> Frame:
    """Contract 3.3. No ack, no run, no reply."""
    return {
        "type": "chat.overheard",
        "ts": ts or iso_ms(),
        "text": text,
        "speaker": speaker,
        "speaker_epoch": speaker_epoch,
    }


def chat_bind(
    speaker: str,
    label: str,
    speaker_epoch: str,
    *,
    confidence: float = 1.0,
    session_id: str | None = None,
    ts: str | None = None,
) -> Frame:
    """Contract 3.4. `speaker_epoch` is required of a v2 body.

    The binding is keyed on the pair `<speaker_epoch>:<speaker_N>`; the ids
    are positional and session-local and the brain rotates its STT socket
    every 30 minutes, so the tag alone names a different person within the
    hour (task 34 Part C). A v2 body has the epoch in hand, so requiring it
    turns v1's silent-ignore into a schema failure the producer test catches.
    """
    if not speaker or not label or not speaker_epoch:
        raise ValueError("chat.bind needs a non-empty speaker, label and speaker_epoch")
    frame: Frame = {
        "type": "chat.bind",
        "ts": ts or iso_ms(),
        "speaker": speaker,
        "label": label,
        "speaker_epoch": speaker_epoch,
        "confidence": float(confidence),
    }
    if session_id is not None:
        frame["session_id"] = session_id
    return frame


def measured_pose(yaw_deg: float, pitch_deg: float, *, ts: str,
                  age_ms: float) -> dict[str, Any]:
    """Contract 3.5's `measured` (brief 639): where the head IS.

    `yaw_deg` / `pitch_deg` in the contract's head frame, from the daemon's
    forward kinematics of the joints (`get_current_head_pose()`); `ts` is
    when the body read it (this body's wall clock, invariant 14's spelling);
    `age_ms` is how old the reading already was then -- a DURATION, so the
    brain can place the measurement on its own clock without differencing
    two hosts' clocks (`perception/body_pose.py`'s clock rule).
    """
    return {
        "yaw_deg": float(yaw_deg),
        "pitch_deg": float(pitch_deg),
        "ts": ts,
        "age_ms": float(age_ms),
    }


def pose(yaw_deg: float, pitch_deg: float, moving: bool, *, ts: str | None = None,
         measured: dict[str, Any] | None = None) -> Frame:
    """Contract 3.5. 10 Hz AND on every commanded move's completion.

    The second half matters more than the rate: a 10 Hz sample can miss the
    end of a 120 ms move entirely, and the end of a move is the moment
    perception's camera-motion compensation needs. Until this frame exists,
    perception takes the head as fixed -- "There is no pose to compensate
    with" (`perception/track.py:409-412`).

    BRIEF 639: `yaw_deg` / `pitch_deg` are the pose SENT and `measured`
    (`measured_pose`) the pose the head is in. The key is ALWAYS present:
    null says this body could not read its head on this frame, which an
    absent key (a body older than 0.8.27) cannot say.
    """
    return {
        "type": "pose",
        "ts": ts or iso_ms(),
        "yaw_deg": float(yaw_deg),
        "pitch_deg": float(pitch_deg),
        "moving": bool(moving),
        "measured": measured,
    }


def touch(
    sensor: str, touched: bool, held_ms: int | None = None, *, ts: str | None = None
) -> Frame:
    """Contract 3.6. Edge-triggered, and the body judges NOTHING.

    6.6 keeps the touch shadow thresholds as rules implemented on the GX10,
    so the raw edge is all that goes on the wire; the gate on
    `base_state.moving` that stops walking vibration reading as a touch is
    the brain's.
    """
    if sensor not in TOUCH_SENSORS:
        raise ValueError(f"touch sensor must be one of {TOUCH_SENSORS}: {sensor!r}")
    return {
        "type": "touch",
        "ts": ts or iso_ms(),
        "sensor": sensor,
        "touched": bool(touched),
        "held_ms": held_ms,
    }


def imu_event(event: str, magnitude: float | None = None, *, ts: str | None = None) -> Frame:
    """Contract 3.7. Edge-triggered; the body does not stream IMU samples."""
    if event not in IMU_EVENTS:
        raise ValueError(f"imu_event must be one of {IMU_EVENTS}: {event!r}")
    return {"type": "imu_event", "ts": ts or iso_ms(), "event": event, "magnitude": magnitude}


#: Contract 3.8's `position_source`, added 2026-09-15 (CHANGE-LOG). The same
#: four `DevicePosition.source` publishes on the local status surface, spelled
#: here so the frame builder and the position class cannot drift.
POSITION_SOURCES: tuple[str, ...] = ("device", "latency", "buffer", "unread")


def playback(
    state: str,
    *,
    run_id: str | None,
    samples_played: int,
    sample_rate: int,
    position_source: str = "unread",
    clauses_played: int = 0,
    text_played: str = "",
    first_speech_sample: int | None = None,
    buffered_samples_at_start: int = 0,
    device_rate: int = 0,
    ts: str | None = None,
    first_in_room_ms: float | None = None,
) -> Frame:
    """Contract 3.8. The position the gateway's echo check compares against.

    Both counts are on the frame on purpose: the echo check needs samples,
    the model needs what was HEARD in words, and deriving either from the
    other needs synthesis timing the body does not have. Voice protocol v1
    records that the deployed Pi "reports no playback position", which is why
    the barge-in decision stayed on the Pi through Phase 2 (plan 5.2).

    `position_source` (task 39 Part E, contract CHANGE-LOG 2026-09-15) says
    WHICH of the body's three answers produced `samples_played`. It is on the
    wire because the two consumers of the position are on the other box: a
    gate threshold computed from `buffer` -- the deployed app's app-buffer
    depth, about 256 ms ahead of the sound -- is computed from a quarter second
    nobody has heard, and the symptoms are silent judgement errors rather than
    failures. The default is `unread`, not `device`, for the reason Part D's
    pre-flight changed `DevicePosition.source`'s default: a field whose default
    is the trusted value is a field nobody can trust.

    THE THREE NUMBERS ADDED 2026-09-18 (task 40), and the one thing to know
    about them: they are on the DEVICE's axis, `device_rate`, and NOT on
    `sample_rate`. `sample_rate` is the gateway's 24 kHz and describes
    `samples_played`; these describe the speaker, which is 16 kHz, and they
    would be silently wrong by 1.5x read against the wrong one.

      * `first_speech_sample` -- how much audio of ANY kind the device played
        between this reply's `audio.start` and its first actual SPEECH sample.
        `None` until the first speech sample is handed over, which is a
        reading: the reply has been received and not yet heard. With the
        filler flush working this is ~0; before it, it was whatever was queued
        ahead of the reply, up to the speaker's 3.0 s high-water mark. It is
        what lets the brain write turn-end -> first-heard, and until it
        existed the quantity the user complains about was not measurable
        anywhere.
      * `buffered_samples_at_start` -- what WAS queued when `audio.start`
        arrived, read before the flush. The complaint's own size.
      * `device_rate` -- the rate those two are in.

    All three are additive and optional: a brain that has never heard of them
    reads the frame exactly as it did before.

    `first_in_room_ms` (brief 662b, body 0.8.31): milliseconds from the DAC
    time of this reply's first speech sample to the microphone's first rise of
    10 dB over its level in the 200 ms before it, on PortAudio's stream clock.
    `None` until resolved and whenever no rise was seen -- the capture is the
    array's echo-cancelled signal, so the robot's own voice may never rise.
    """
    if state not in PLAYBACK_STATES:
        raise ValueError(f"playback state must be one of {PLAYBACK_STATES}: {state!r}")
    if position_source not in POSITION_SOURCES:
        raise ValueError(
            f"position_source must be one of {POSITION_SOURCES}: {position_source!r}"
        )
    return {
        "type": "playback",
        "ts": ts or iso_ms(),
        "run_id": run_id,
        "state": state,
        "samples_played": int(samples_played),
        "sample_rate": int(sample_rate),
        "position_source": position_source,
        "clauses_played": int(clauses_played),
        "text_played": text_played,
        "first_speech_sample": (
            None if first_speech_sample is None else int(first_speech_sample)
        ),
        "buffered_samples_at_start": int(buffered_samples_at_start),
        "device_rate": int(device_rate),
        "first_in_room_ms": (
            None if first_in_room_ms is None else float(first_in_room_ms)
        ),
    }


#: Contract 3.11, added 2026-09-24 (body 0.8.3). Which branch of the drain
#: watcher ended the reply, and therefore whether `behind_ms` is a measurement
#: or a lower bound. Closed, and the builder refuses anything else, for
#: `PLAYBACK_STATES`' reason: a vocabulary that is open is a vocabulary the
#: consumer has to guess at.
#:
#: `cancelled` JOINED IN body 0.8.4 (task 83), AND THE BRAIN HAS NOT TAKEN IT
#: YET. Until 0.8.4 the frame was emitted from exactly one place --
#: `_tick_playback`'s end branch, reached only after `run.ended` -- and a
#: cancelled run returns nineteen lines earlier, so **0 of the 121 barges on
#: the live robot had a `speaker_report`** (`bench/83/gx10-1/census.md`): the
#: one outcome the record was built to explain was the one it could never
#: describe. `_cancel_run` now emits it too, and the third member is what says
#: so: on a `cancelled` row `behind_ms` is neither a measurement nor a bound on
#: the drain -- the audio was thrown away, not played -- and `cleared_samples`
#: is the quantity that matters.
#:
#: TWO DECLARATIONS OUTSIDE THIS PACKAGE STILL READ `("drained", "deadline")`
#: and are OWED, reported rather than made because another session held
#: `brain/` while this was written:
#:
#:   * `brain/src/brain/body/v2.py:147` -- its parser maps an unknown reason to
#:     `None` (`v2.py:868`), so a 0.8.4 body against today's brain lands the
#:     ROW with every delta intact and a null `end_reason`. Nothing is lost but
#:     the label, and nothing raises.
#:   * `docs/contracts/body-protocol-v2.schema.json`, the `end_reason` enum.
#:     The body socket is not schema-validated inbound at runtime
#:     (`brain/body/server.py` validates only `_validate_out`), so this too
#:     costs the label and not the row.
#: `refused` JOINED IN body 0.8.17 (brief 388): a reply this body HELD behind
#: another one and then did not speak. One report, every count 0, and
#: `refused_why` saying which of `audio.REFUSED_WHYS` it was -- so a reply the
#: brain wrote and the room never heard is a row, never silence.
SPEAKER_END_REASONS: tuple[str, ...] = ("drained", "deadline", "cancelled", "refused")


def speaker_report(
    *,
    run_id: str | None,
    buffered_max: int,
    buffered_end: int,
    underruns: int,
    underruns_speech: int,
    underruns_filler: int,
    filler_dropped_samples: int,
    cleared_samples: int,
    clears: int,
    behind_ms: float,
    device_rate: int,
    end_reason: str,
    samples_out: int = 0,
    ts: str | None = None,
    refused_why: str | None = None,
    first_in_room_ms: float | None = None,
) -> Frame:
    """Contract 3.11. ONE record per reply, at the end of its audio.

    WHAT IT IS FOR. `playback` is lossy by declaration (contract 2.6,
    invariant 18) and arrives several times a second; it is a live gate's
    input and the brain drops it. `status.audio_detail` carries the speaker's
    counters but they are LIFETIME totals with no `run_id` and no time on
    them, so "did the speaker starve while this reply was playing" is
    unanswerable for any reply that has finished. This frame is the record:
    one per reply, keyed by `run_id`, and the brain writes it to the ledger so
    it joins `runs` and `tts_trace` on the column those tables already have.

    EVERY COUNT IS A DELTA over this reply, never a lifetime total. That is
    the whole point and it is stated on the frame builder as well as at the
    emitter, because a future reader of the row has only one of the two.

    ADDITIVE, AND THE ROLLBACK DEPENDS ON THAT. body 0.8.2 is the way back and
    does not send this frame at all. The brain must therefore treat its
    absence as ordinary -- no row, no warning, no gap in anything it derives
    -- exactly as it treated `position_source`'s absence before 2026-09-15.
    `additionalProperties` is true on this socket and invariant 12 is "ignore
    unknown types", so a 0.8.3 body against an older brain is also safe: the
    frame falls through the dispatcher and nothing breaks.

    THE FIELDS.

      `buffered_max`   the receive buffer's high-water mark during this reply,
      `buffered_end`   and its depth when the device finished. Device axis,
                       `device_rate`, NOT the gateway's 24 kHz -- the same
                       trap `playback.first_speech_sample` carries, which is
                       why `device_rate` is on this frame too.
      `underruns`      partial fills during this reply. A zero fill is a
                       silent callback and is not one (`io.py:412-418`), and
                       since body 0.8.21 (brief 591) neither is the reply's
                       LAST block: a partial fill counts only once the same
                       utterance's audio follows it.
      `underruns_speech` / `underruns_filler`  the SAME partial fills, split
                       by what the device was being handed when it ran short.
                       body 0.8.4, and the reason is that the undivided number
                       cannot answer the question the frame exists for. The
                       thinking loop, the sfx banks and the tool cue all run
                       through the same buffer, and a stop or a flush of
                       theirs ends on a partial fill exactly as a starved
                       reply does -- so a reply whose own audio never once ran
                       short can carry `underruns: 3`. `underruns_speech` is
                       the one that means "the listener heard a gap in the
                       REPLY"; the two always sum to `underruns`.
      `filler_dropped_samples`  samples the run-start filler flush threw away.
                       Never speech: `drop_filler` cannot reach a speech chunk.
      `cleared_samples` / `clears`  what `clear()` threw away and how often it
                       fired. THIS is the drop that can take speech -- a barge
                       or a failed write -- and the pair is on the frame
                       because the count without the size cannot tell a barge
                       at the first word from one at the last.
      `behind_ms`      wall milliseconds between the gateway finishing SENDING
                       and the device finishing PLAYING: the backlog the
                       speaker still had when the stream stopped. Measured on
                       ONE box's monotonic clock, so the Pi/gx10-1 skew and
                       the BST/UTC hour do not enter it.
      `end_reason`     `drained` (the speaker really emptied; `behind_ms` is a
                       measurement) or `deadline` (the drain deadline fired on
                       a device that stopped consuming; `behind_ms` is a lower
                       bound).
      `samples_out` / `played_s`  **TASK 134 ITEM 3, body 0.8.7, and the field
                       the row existed without for three weeks.** Samples this
                       reply handed the DEVICE, as a delta, and the same number
                       in seconds at `device_rate`. Results 118 8.5a: the
                       question "did the robot finish saying it" was answered
                       from `cleared_samples` -- a DISCARD counter -- subtracted
                       from the synthesis length, and published as 0.32 s
                       "reached the room" for a reply that had played in full.
                       A discard counter is not a playback counter and
                       `buffered_max` is a high-water mark, not a total; this is
                       the only field on the row that measures what the device
                       was given. It is present on EVERY speech row including an
                       aborted one, because an abort after the audio finished
                       and an abort at the first word are the two cases the row
                       has to tell apart, and `cleared_samples` reads 0 for both.
    """
    if end_reason not in SPEAKER_END_REASONS:
        raise ValueError(
            f"end_reason must be one of {SPEAKER_END_REASONS}: {end_reason!r}"
        )
    extra: dict = {}
    if refused_why is not None:
        #: Brief 388. ABSENT, not null, on every report that is not a refusal.
        extra["refused_why"] = str(refused_why)
    return {
        **extra,
        "type": "speaker_report",
        "ts": ts or iso_ms(),
        "run_id": run_id,
        "buffered_max": int(buffered_max),
        "buffered_end": int(buffered_end),
        "underruns": int(underruns),
        "underruns_speech": int(underruns_speech),
        "underruns_filler": int(underruns_filler),
        "filler_dropped_samples": int(filler_dropped_samples),
        "cleared_samples": int(cleared_samples),
        "clears": int(clears),
        "behind_ms": round(float(behind_ms), 1),
        "device_rate": int(device_rate),
        "end_reason": end_reason,
        "samples_out": int(samples_out),
        #: DERIVED HERE, not by the reader, so one definition exists: the device
        #: axis is `device_rate` and not the gateway's 24 kHz, which is the trap
        #: `playback.first_speech_sample` carries and the reason `device_rate` is
        #: on this frame at all. A rate of 0 would be a broken device rather than
        #: a reason to divide by zero.
        "played_s": round(int(samples_out) / float(device_rate), 3)
                    if int(device_rate) > 0 else 0.0,
        #: BRIEF 662b, body 0.8.31: the reply's `first_in_room` -- see
        #: `playback`. `None` when no rise was seen, never a guess.
        "first_in_room_ms": (
            None if first_in_room_ms is None else float(first_in_room_ms)
        ),
    }


def sensors(
    *,
    doa_deg: float | None = None,
    doa_confidence: float | None = None,
    battery_pct: float | None = None,
    battery_charging: bool | None = None,
    ts: str | None = None,
) -> Frame:
    """Contract 3.9. `doa_deg` is null until the array is measured to expose
    one (slice 3, Pi-side item 10). A null is the honest value; a zero would
    be a bearing.
    """
    return {
        "type": "sensors",
        "ts": ts or iso_ms(),
        "doa_deg": doa_deg,
        "doa_confidence": doa_confidence,
        "battery_pct": battery_pct,
        "battery_charging": battery_charging,
    }


def status(
    *,
    app_version: str,
    uptime_s: float,
    brain_reachable: bool = True,
    camera: str = "unknown",
    audio: str = "unknown",
    motion: str = "unknown",
    reconnects: int = 0,
    camera_detail: dict[str, Any] | None = None,
    motion_detail: dict[str, Any] | None = None,
    sfx_levels: dict[str, float] | None = None,
    ts: str | None = None,
    **details: dict[str, Any] | None,
) -> Frame:
    """Contract 3.10. Every 5 s and on change.

    `details` are brief 655's `STATUS_DETAIL_OBJECTS`, each added when it is
    an object and absent when None; any other name is refused here.

    The three fault fields default to `unknown`, never `ok`: a checker that
    has not run must not report health. That is CLAUDE.md's rule about a run
    that could not do its work, on the wire, and it is why the enum is
    three-valued instead of a boolean.

    `camera_detail` is the optional object added to 3.10 on 2026-09-14, and
    the shape of its optionality is the point: it is ABSENT from the frame
    when this body has no camera, not present-and-empty. A body with no
    camera has no fault count, and a zero would read as "looked, found
    nothing wrong". `camera` -- the three-valued flag -- stays the health
    field and is spelled once; this object is what that one enum cannot say.

    `motion_detail` is the same shape of thing for the motion system, added
    the same day (task 38 D.1), absent for the same reason, and required to
    carry two keys more: `sends_attempted` and `sends_acknowledged`. Those
    two are the field's whole purpose -- a healthy send rate over a robot
    that does not move is what the code this body lifted cannot report.

    `motion_detail.head_speed` is the head-speed budget's refusals, optional
    inside that object since 2026-10-06 (task 145, CHANGE-LOG). Nothing is
    added here for it: `motion_detail` is passed through as the producer
    built it, and the four REQUIRED keys are unchanged -- a budget is not
    required of a body, and `head_speed` is absent rather than zeroed when
    there is none, for `camera_detail`'s reason.
    """
    for name, value in (("camera", camera), ("audio", audio), ("motion", motion)):
        if value not in FAULT_STATES:
            raise ValueError(f"status {name} must be one of {FAULT_STATES}: {value!r}")
    frame: Frame = {
        "type": "status",
        "ts": ts or iso_ms(),
        "app_version": app_version,
        "uptime_s": float(uptime_s),
        "brain_reachable": bool(brain_reachable),
        "camera": camera,
        "audio": audio,
        "motion": motion,
        "reconnects": int(reconnects),
    }
    if camera_detail is not None:
        missing = [k for k in CAMERA_DETAIL_REQUIRED if k not in camera_detail]
        if missing:
            # Refused here rather than on the wire: an object that says it is
            # camera health and carries no fault count is the shape of thing
            # that passes for ever because nobody reads it.
            raise ValueError(
                f"status camera_detail must carry {CAMERA_DETAIL_REQUIRED}: "
                f"missing {missing}"
            )
        frame["camera_detail"] = dict(camera_detail)
    if motion_detail is not None:
        missing = [k for k in MOTION_DETAIL_REQUIRED if k not in motion_detail]
        if missing:
            # Refused here rather than on the wire, for `camera_detail`'s
            # reason and one more: the pair this object exists for is the
            # pair a careless producer would drop first, since both are zero
            # on a body that has never sent anything.
            raise ValueError(
                f"status motion_detail must carry {MOTION_DETAIL_REQUIRED}: "
                f"missing {missing}"
            )
        frame["motion_detail"] = dict(motion_detail)
    if sfx_levels is not None:
        # Brief 536 (body 0.8.20): the scales the banks HOLD, absent -- not
        # defaulted -- when there is no audio service, `camera_detail`'s rule.
        frame["sfx_levels"] = {name: float(sfx_levels[name]) for name in SFX_LEVEL_FIELDS}
    for name, value in details.items():
        if name not in STATUS_DETAIL_OBJECTS:
            raise TypeError(f"status has no field {name!r}")
        if value is None:
            continue
        if not isinstance(value, dict):
            raise ValueError(f"status {name} must be an object: {type(value).__name__}")
        frame[name] = dict(value)
    return frame


# ----------------------------------------------- brain to body: the consumer


class IdentityRefused(Exception):
    """`hello` did not match. Contract 2.0: close, send nothing, back off."""


@dataclass
class Hold:
    """A standing `gaze.hold`. Contract 4.10.3."""

    yaw_deg: float
    pitch_deg: float
    ttl_ms: int
    #: `ts` of the frame that commanded it; the TTL runs from here.
    since: str


@dataclass
class Target:
    """A live `gaze.target`. Contract 4.10.1."""

    yaw_deg: float
    pitch_deg: float
    ttl_ms: int
    ts: str
    frame_ts: str
    track_id: int | None = None
    label: str | None = None
    image: dict[str, float] | None = None


@dataclass
class BodyState:
    """Everything a brain-to-body frame can change, in one inspectable object.

    This is what a consumer test asserts on. Each field names the contract
    section that puts it here.
    """

    #: 2.0
    brain_id: str | None = None
    instance_id: str | None = None
    session_id: str | None = None
    #: 2.1, absolute state
    muted: bool = False
    beeps_enabled: bool = True
    #: 2.1 step 5 / 4.14, added 2026-09-15. The speaker level 0-100, absolute
    #: state like the two above. `DEFAULT_VOLUME_LEVEL` is full scale; see the
    #: constant for why that and not the console knob's 70.
    volume: int = DEFAULT_VOLUME_LEVEL
    #: 2.1 step 6 / 4.16, brief 536 (body 0.8.20). The filler-sound scales the
    #: brain last sent, `{"beep", "chirp", "thinking"}`, or None before any
    #: frame -- the banks keep their own construction defaults then. Only the
    #: valid fields of a frame are recorded; the audio service applies them.
    sfx_levels: dict[str, float] | None = None
    #: 2.1 step 7 / 4.17, brief 894. The console's `body.antennas_present` as
    #: the brain last sent it, or None before any frame -- the shell's
    #: `BODY_ANTENNAS_PRESENT` holds until then.
    antennas_present: bool | None = None
    mood: tuple[str | None, float] | None = None
    rest: tuple[float, bool, str | None, str] | None = None
    #: 4.10
    target: Target | None = None
    hold: Hold | None = None
    #: True while a hold is in force. The local tracker is suppressed then,
    #: and ONLY then -- `rest` does not do this (4.8).
    local_tracker_suppressed: bool = False
    #: 4.3 / 4.4: per-run cumulative reply text, dropped at the terminal and
    #: at a session boundary.
    run_text: dict[str, str] = field(default_factory=dict)
    #: 4.2: sends waiting on an ack, keyed by `client_msg_id`.
    pending: dict[str, str | None] = field(default_factory=dict)
    #: 4.11, 4.12, 4.13
    last_look_at: dict[str, Any] | None = None
    sfx_playing: set[str] = field(default_factory=set)
    emotion: tuple[str | None, float] | None = None
    base_moving: bool = False
    base_heading_deg: float | None = None
    #: 4.9: how many boundaries this process has been told about.
    resets: int = 0
    #: frames that reached this body but must not have (section 8).
    refused: list[str] = field(default_factory=list)

    def expect(self, brain_id: str) -> None:
        """Pin the identity this body will accept. Contract 2.0."""
        self._expected_brain_id = brain_id

    _expected_brain_id: str | None = None


def apply(state: BodyState, frame: Any) -> bool:
    """Act on one brain-to-body frame. True when it was acted on.

    False means ignored, and there are three ways to get there, all of them
    the contract's:

    * invariant 12, an unknown `type`;
    * contract 6.4, a message that is not a JSON object;
    * contract section 8, one of the six frames that must never reach a robot
      client -- recorded in `state.refused` so a test can see the refusal
      rather than infer it from silence.

    Raises `IdentityRefused` only on a `hello` that does not match, because
    that one is not an ignore: the body closes the socket and backs off (2.0).
    """
    if not isinstance(frame, dict):
        return False
    kind = frame.get("type")
    if kind in NON_ROBOT_FRAMES:
        state.refused.append(str(kind))
        return False
    if kind == "hello":
        expected = state._expected_brain_id
        if frame.get("protocol") != PROTOCOL:
            raise IdentityRefused(
                f"protocol {frame.get('protocol')!r}, expected {PROTOCOL!r}"
            )
        if expected is not None and frame.get("brain_id") != expected:
            # The task 09 rollback, in one branch: the address changed and
            # nothing asked who answered.
            raise IdentityRefused(
                f"brain_id {frame.get('brain_id')!r}, expected {expected!r}"
            )
        if state.instance_id is not None and frame.get("instance_id") != state.instance_id:
            # A new process: everything keyed on a run id belongs to a brain
            # that is gone.
            _drop_run_state(state)
        state.brain_id = frame.get("brain_id")
        state.instance_id = frame.get("instance_id")
        state.session_id = frame.get("session_id")
        return True
    if kind == "user_message_ack":
        msg_id = frame.get("client_msg_id")
        # 6.7: an ack with a null id, or one this body has no pending send
        # for, is IGNORED. It is not an error and it clears nothing -- the
        # brain's own turns carry real ids like `presence:46130`.
        if msg_id is None or msg_id not in state.pending:
            return True
        state.pending[msg_id] = frame.get("run_id")
        return True
    if kind == "assistant_delta":
        run_id = str(frame.get("run_id") or "")
        state.run_text[run_id] = state.run_text.get(run_id, "") + (frame.get("text") or "")
        return True
    if kind == "run_state":
        # Invariant 13 and ambiguity 10: a terminal may name a run this body
        # has never seen (a queued turn dropped by the age cap). Handled
        # without error, deliberately.
        state.run_text.pop(str(frame.get("run_id") or ""), None)
        return True
    if kind == "mood":
        state.mood = (frame.get("dominant"), float(frame.get("intensity") or 0.0))
        return True
    if kind == "mute":
        state.muted = bool(frame.get("muted"))
        return True
    if kind == "beeps":
        # v1's fail-open default is kept: a malformed frame with `enabled`
        # absent leaves beeps ON, because only an explicit false silences.
        state.beeps_enabled = bool(frame.get("enabled", True))
        return True
    if kind == "volume":
        # 4.14. FAIL-LOUD, WHICH IS THE OPPOSITE OF `beeps` ABOVE, and the
        # asymmetry is deliberate. `beeps` fails open because the only thing a
        # malformed frame could do is silence a robot that was told nothing;
        # here a malformed frame could set the level to 0 and take the robot's
        # voice away with `/status` still reporting audio `ok`. So a level that
        # is not an integer in range LEAVES THE LEVEL ALONE -- the last good
        # value stands, the frame is still "acted on" (invariant 12 is about
        # unknown TYPES, and the brain's own builder refuses these before they
        # can be sent), and the body keeps the voice it had.
        level = frame.get("level")
        if isinstance(level, bool) or not isinstance(level, int):
            return True
        state.volume = min(VOLUME_MAX, max(VOLUME_MIN, level))
        return True
    if kind == "sfx_levels":
        # 4.16, brief 536. FAIL-LOUD PER FIELD, `volume`'s rule: a field that
        # is not a finite number in 0-4 leaves THAT family where it was, so a
        # malformed frame can neither silence a family nor turn a tick into a
        # clipped square wave. Valid fields are recorded; the shell's audio
        # service hands them to `SfxBanks.set_scales`.
        held = dict(state.sfx_levels or {})
        for name in SFX_LEVEL_FIELDS:
            value = frame.get(name)
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                continue
            number = float(value)
            if number != number or not SFX_LEVEL_MIN <= number <= SFX_LEVEL_MAX:
                continue
            held[name] = number
        state.sfx_levels = held
        return True
    if kind == "antennas":
        # 4.17, brief 894. Exactly a boolean or nothing changes: a malformed
        # frame must not turn absent antennas back on (or the reverse).
        present = frame.get("present")
        if isinstance(present, bool):
            state.antennas_present = present
        return True
    if kind == "rest":
        depth = frame.get("depth")
        try:
            depth = min(1.0, max(0.0, float(depth)))
        except (TypeError, ValueError):
            depth = 0.0  # fail-awake: the body lifts rather than pinning asleep
        event = frame.get("event")
        state.rest = (
            depth,
            bool(frame.get("resting")),
            event or None,
            str(frame.get("reason") or ""),
        )
        return True
    if kind == "session_reset":
        # 4.9: the one moment at which every run_id this body holds is dead.
        _drop_run_state(state)
        state.resets += 1
        return True
    if kind == "gaze":
        return _apply_gaze(state, frame)
    if kind == CONVERSATION_TYPE:
        # 4.15, task 363: the conversation flag ALONE. Acted on (so the shell
        # takes the note) and NOTHING in `BodyState` moves: no target, no
        # hold, no tracker suppression -- it is not a gaze frame and must not
        # read as 4.10.2's release.
        return True
    if kind == "look_at":
        # 4.11: recorded, and what the body DOES with `kind` is slice 2's.
        # A body that treats every kind as `raw` is conformant here.
        state.last_look_at = {
            "yaw_deg": frame.get("yaw_deg"),
            "pitch_deg": frame.get("pitch_deg"),
            "kind": frame.get("kind"),
            "label": frame.get("label"),
            "hold_ms": frame.get("hold_ms"),
        }
        return True
    if kind == "sfx":
        # 4.7: gated on the body's own last `beeps`. A body that reconnected
        # to a brain that forgot still cannot make a noise it was told not to.
        if not state.beeps_enabled:
            return True
        bank = str(frame.get("bank") or "")
        if frame.get("stop"):
            state.sfx_playing.discard(bank)
        elif bank:
            state.sfx_playing.add(bank)
        return True
    if kind == "emotion":
        state.emotion = (frame.get("tag"), float(frame.get("intensity") or 0.0))
        return True
    if kind == "base_state":
        state.base_moving = bool(frame.get("moving"))
        state.base_heading_deg = frame.get("heading_deg")
        return True
    return False  # invariant 12


#: TASK 356: the one field on `gaze` (contract 4.10, any of its three shapes)
#: that says whether the brain's conversation is open -- the addressing state
#: OPEN or OPENING is `true`, CLOSED is `false`, and `null` is "the brain cannot
#: say" (its addressing gate is not enforcing). Stamped by the brain's gaze
#: relay on every frame it pushes.
CONVERSATION_FIELD = "conversation"

#: TASK 363 (body 0.8.14): contract 4.15's frame, the flag with no gaze. The
#: brain's relay sends it while a resting robot's gaze document is refused,
#: so the mode reaches the eyes whatever the gaze's age.
CONVERSATION_TYPE = "conversation"


def conversation_value(frame: Any) -> tuple[str, bool | None]:
    """`(verdict, value)` for one inbound frame's conversation field.

    THE BODY'S API BOUNDARY for the field. `absent` -- not a `gaze` frame, or
    no field -- changes nothing. `ok` carries `True`, `False` or `None`, and
    only an exact JSON boolean is a boolean: `0`, `1`, `"false"` and the rest
    are `refused`, which the shell reads as UNKNOWN, the fail-open direction
    (unknown lights `curious`, as before 356). TASK 363: a `conversation`
    frame (4.15) carries the same field and nothing else; without it, it is
    `refused`.
    """
    if not isinstance(frame, dict):
        return "absent", None
    kind = frame.get("type")
    if kind == CONVERSATION_TYPE:
        # 4.15: the field IS the frame, so a missing one is malformed.
        if CONVERSATION_FIELD not in frame:
            return "refused", None
    elif kind != "gaze" or CONVERSATION_FIELD not in frame:
        return "absent", None
    value = frame[CONVERSATION_FIELD]
    if value is None or value is True or value is False:
        return "ok", value
    return "refused", None


def _apply_gaze(state: BodyState, frame: Frame) -> bool:
    """Contract 4.10's three shapes, and the one rule that makes a hold a hold.

    `target` and `hold` are mutually exclusive (invariant 16). A hold
    suppresses the body's LOCAL tracker, which nothing else in the protocol
    does, and it yields to a real target.
    """
    has_target = "target" in frame
    has_hold = "hold" in frame
    if has_target and has_hold:
        # Invariant 16. A frame carrying both is a brain bug; ignoring it is
        # safer than guessing which half was meant.
        return False
    if has_hold:
        hold = frame.get("hold")
        if hold is None:
            state.hold = None
            state.local_tracker_suppressed = False
            return True
        state.hold = Hold(
            yaw_deg=float(hold.get("yaw_deg", 0.0)),
            pitch_deg=float(hold.get("pitch_deg", 0.0)),
            ttl_ms=int(frame.get("ttl_ms") or 0),
            since=str(frame.get("ts") or ""),
        )
        state.local_tracker_suppressed = True
        state.target = None
        return True
    if has_target:
        target = frame.get("target")
        if target is None:
            state.target = None
            return True
        # A real target releases a standing hold (4.10.3, release rule 2).
        state.hold = None
        state.local_tracker_suppressed = False
        state.target = Target(
            yaw_deg=float(target.get("yaw_deg", 0.0)),
            pitch_deg=float(target.get("pitch_deg", 0.0)),
            ttl_ms=int(frame.get("ttl_ms") or 0),
            ts=str(frame.get("ts") or ""),
            frame_ts=str(frame.get("frame_ts") or ""),
            track_id=frame.get("track_id"),
            label=frame.get("label"),
            image=frame.get("image"),
        )
        return True
    return False


def _drop_run_state(state: BodyState) -> None:
    state.run_text.clear()
    state.pending.clear()
    state.hold = None
    state.target = None
    state.local_tracker_suppressed = False
    state.sfx_playing.clear()


def hold_expired(hold: Hold, now: str) -> bool:
    """Contract invariant 17: a hold ALWAYS ends.

    Pure, and it reads the two ISO timestamps rather than a monotonic clock,
    because the only thing that can extend a hold is a new hold frame -- not
    a socket that stayed up. A hold whose connection died still ends here.
    """
    return _ms_between(hold.since, now) >= hold.ttl_ms


def target_expired(target: Target, now: str) -> bool:
    """Contract 4.10.1: the body holds the target `ttl_ms` past `ts`."""
    return _ms_between(target.ts, now) >= target.ttl_ms


def perception_latency_ms(target: Target) -> float:
    """Contract 4.10.4: `ts - frame_ts`, perception's half of the round trip."""
    return _ms_between(target.frame_ts, target.ts)


def link_latency_ms(target: Target, arrival: str) -> float:
    """Contract 4.10.4: `arrival - ts`, the link's half."""
    return _ms_between(target.ts, arrival)


def _ms_between(start: str, end: str) -> float:
    return (_parse(end) - _parse(start)).total_seconds() * 1000.0


def _parse(value: str) -> _dt.datetime:
    return _dt.datetime.strptime(value, "%Y-%m-%dT%H:%M:%S.%fZ").replace(tzinfo=_dt.UTC)


def next_backoff_s(previous_s: float | None, *, refused: bool = False) -> float:
    """Contract 2.4: 250 ms doubling to a 5 s cap.

    `refused` is the hazard `bench/10/partB/00-token-carriers.md` section 4b
    measured: `/robot` accepts the socket and THEN closes it 4401, so a body
    with the wrong token sees a successful handshake, resets its backoff and
    reconnects once a second for ever. A refusal therefore does not reset --
    it keeps doubling, so a mis-tokened body settles at 5 s instead of
    hammering the brain.
    """
    if previous_s is None:
        return BACKOFF_MIN_S
    return min(previous_s * 2.0, BACKOFF_MAX_S)


def is_refusal(close_code: int | None, seconds_since_handshake: float) -> bool:
    """Contract 2.4: was that close a refusal rather than a link failure?"""
    if close_code == UNAUTHORIZED_CLOSE_CODE:
        return True
    return seconds_since_handshake <= AUTH_FAIL_WINDOW_S


__all__ = [
    "ABORT_REASONS",
    "CAMERA_DETAIL_REQUIRED",
    "CONVERSATION_FIELD",
    "MOTION_DETAIL_OPTIONAL",
    "MOTION_DETAIL_REQUIRED",
    "AUTH_FAIL_WINDOW_S",
    "BACKOFF_MAX_S",
    "BACKOFF_MIN_S",
    "BodyState",
    "FAULT_STATES",
    "Frame",
    "Hold",
    "IMU_EVENTS",
    "IdentityRefused",
    "DEFAULT_VOLUME_LEVEL",
    "NON_ROBOT_FRAMES",
    "PLAYBACK_STATES",
    "POSITION_SOURCES",
    "PROTOCOL",
    "ROBOT_FRAMES",
    "SFX_LEVEL_FIELDS",
    "SFX_LEVEL_MAX",
    "SFX_LEVEL_MIN",
    "SPEAKER_END_REASONS",
    "VOLUME_MAX",
    "VOLUME_MIN",
    "STATUS_DETAIL_OBJECTS",
    "STATUS_PERIOD_S",
    "TOUCH_SENSORS",
    "Target",
    "UNAUTHORIZED_CLOSE_CODE",
    "apply",
    "chat_abort",
    "chat_bind",
    "chat_overheard",
    "chat_send",
    "conversation_value",
    "CONVERSATION_TYPE",
    "hold_expired",
    "imu_event",
    "is_refusal",
    "iso_ms",
    "link_latency_ms",
    "next_backoff_s",
    "perception_latency_ms",
    "playback",
    "pose",
    "sensors",
    "speaker_report",
    "status",
    "target_expired",
    "touch",
]
