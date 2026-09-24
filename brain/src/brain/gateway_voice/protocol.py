"""Voice protocol v1 frames, built in one place, plus the schema check.

`docs/contracts/voice-protocol-v1.md` sections 4 and 5 and its schema. One
builder per JSON frame the gateway may send or receive, so no `type` string
is spelled twice, and `validate_out` / `validate_in` at the socket boundary
when the app is built with `debug_frames=True` -- the same arrangement
`brain/body/frames.py` uses for the body protocol.

Two things the contract says that shape this module:

* Every receiver on this wire reads fields with `.get` and a default, so the
  schema's `required` list is "the fields the emitter always writes"
  (schema description) rather than something a peer enforces. An outbound
  frame that fails the schema is therefore *our* bug and raises; an inbound
  one is the client's and is logged, matching `body/server.py`.
* Binary frames are audio and carry no JSON, in either direction (contract
  2.1, 2.2), so nothing here describes them.
"""

from __future__ import annotations

import functools
import json
import pathlib
from collections.abc import Mapping
from typing import Any

Frame = dict[str, Any]

#: The frozen schema, beside the contract it belongs to.
SCHEMA_PATH = (
    pathlib.Path(__file__).resolve().parents[4]
    / "docs"
    / "contracts"
    / "voice-protocol-v1.schema.json"
)

#: Contract 1: rejected before `accept()`. Ambiguity 2 records that a client
#: probably sees an HTTP 403 handshake failure instead of this code.
UNAUTHORIZED_CLOSE_CODE = 4401
#: Contract 1: after `accept()`, `engine_unavailable` then this close code.
ENGINE_UNAVAILABLE_CLOSE_CODE = 4502

#: Contract 5.8, "Codes seen in code". These four and no others.
ERROR_ENGINE_UNAVAILABLE = "engine_unavailable"
ERROR_TTS_UNAVAILABLE = "tts_unavailable"
ERROR_TTS_BACKEND = "tts_backend"
ERROR_STREAM_BEGIN_FAILED = "stream_begin_failed"
ERROR_CODES = (
    ERROR_ENGINE_UNAVAILABLE,
    ERROR_TTS_UNAVAILABLE,
    ERROR_TTS_BACKEND,
    ERROR_STREAM_BEGIN_FAILED,
)

#: Contract 2.2: the down-path rate the TTS engine announces, and the format
#: string the client resamples from. 24 kHz is the engine's native rate
#: (decision 17, task 06 Part B), so nothing resamples on this side.
TTS_SAMPLE_RATE = 24000
TTS_FORMAT = "pcm16"
#: Contract 2.2: 20 ms frames, "the last frame of an utterance may be shorter".
TTS_FRAME_MS = 20

#: TASK 83 PART B. **Seconds of audio the gateway may hand the socket beyond
#: realtime playback.** Here, beside `TTS_FRAME_MS`, because the two together
#: ARE the bound: the pacer in `session._send_frames` waits until the audio
#: already sent has this much left to play and then sends one more frame, so
#: what a cancel can ever be queued behind is `SEND_AHEAD_MAX_S +
#: TTS_FRAME_MS/1000` = **2.020 s**, whatever the engine's sample rate.
#:
#: **Why there has to be a number at all.** `_send_frames` had no pacing, no
#: sleep and no reference to the Pi's playback position, and the only other
#: byte budget in the gateway, `CLAUSE_BUFFER_MAX_S`, did not bind: it
#: budgeted task 71's audio hold, which `BRAIN_CLAUSE_LOOKAHEAD=0` never
#: built, and task 84 removed the hold and that constant with the lookahead.
#: The only bound was the transport -- a
#: 64 KiB asyncio write buffer, `wmem_max` on this box and the Pi's
#: `tcp_rmem`, ~388 KB = 8.1 s at 48,000 B/s, plus the Pi's 3.0 s speaker.
#: Measured over 465 `tts_trace` rows since 2026-09-17, per-reply peak
#: send-ahead was p50 2.71 s, p95 7.53 s, **max 10.86 s**. And the Pi's socket
#: reader parks inside `SpeakerBuffer.write()` on a full speaker, so a
#: `barge_in` frame cannot even be READ until that queue has drained at 1x
#: playback: every one of those seconds is barge lag.
#:
#: **Why 2.0 and not less.** Pacing the socket throttles the producer with it
#: -- the serial path reads the engine's HTTP body and sends from one
#: coroutine, and clause N+1's request only goes out after clause N's last
#: frame -- so this number is how long a production stall the Pi can ride out
#: without a hole in the speech. Against the same 465 traces: the engine's
#: first byte for a clause is p50 583 ms / p90 624 ms, and the gap between
#: consecutive chunks is p95 574 ms, **p99 1.003 s**. 2.0 s is 3.4x the
#: engine's first byte and clear of the p99 stall. Simulating this pacer over
#: those traces (the producer serialised behind the sender, as it really is),
#: the audio inserted into replies as dead air is:
#:
#:     bound   replies with added dead air   total added over 465 replies
#:     0.75 s            65 / 465                      149.5 s
#:     1.0  s            49 / 465                      100.3 s
#:     1.5  s            20 / 465                       41.4 s
#:     2.0  s            13 / 465                       16.8 s   <- here
#:     2.5  s             9 / 465                        6.6 s
#:     3.0  s             4 / 465                        2.7 s
#:
#: 1.5 s costs 2.5x the dead air of 2.0 s; 2.5 s buys back 10 s of dead air
#: across 465 replies (22 ms a reply) and pays 0.5 s onto every worst-case
#: barge. 2.0 s is the knee, and it is also the number that keeps the worst
#: in-flight cancel under two seconds, which is the thing Ryan can hear.
#:
#: `BRAIN_VOICE_SEND_AHEAD_MAX_S=0` turns the pacer off and restores the
#: unbounded sender exactly, which is the way back.
SEND_AHEAD_MAX_S = 2.0

#: Contract 2.1: the up-path is PCM16LE mono at this rate, undeclared on the
#: wire. Nothing on this socket says so; the VAD and the STT engine assume it.
STT_SAMPLE_RATE = 16000

#: Contract 4: the client frames the dispatcher acts on. Anything else is
#: ignored with no reply (`realtime.py:498-519`).
CLIENT_TYPES = ("commit", "tts", "tts_cancel", "configure", "cancel")


# --------------------------------------------------------------- server to client


def partial(text: str) -> Frame:
    """Contract 5.1. `text` is cumulative, the whole turn so far."""
    return {"type": "partial", "text": text}


#: Contract 5.2's `dependentRequired` set: the diarization fields are present
#: together or not at all, so they are carried as one dict and never as four
#: parameters that a caller could fill in three of.
DIARIZATION_FIELDS = ("speaker", "speakers", "turn", "speaker_epoch")


def final(text: str, diarization: Mapping[str, Any] | None = None) -> Frame:
    """Contract 5.2, with the four diarization fields together or absent.

    Task 09 Part C.1 shipped this with the fields always absent because no
    diarizer was wired. **Task 34 D.2 wires one**: the STT service tags every
    word when asked (results 34 D.1b, live on gx10-2), the gateway reduces the
    word tags to one turn speaker (`diarization.reduce_words`) and mints the
    `speaker_epoch` itself, because the engine has no such field.

    The shape rule has not changed and is enforced here rather than trusted:
    the schema's `dependentRequired` makes any partial set invalid and a
    `null` `speaker_epoch` fails its own `type: string`, so `diarization` is
    either empty -- the turn had no tags, or had no timings to report them
    against -- or carries **all four** keys. `speaker` may still be `null`
    inside a complete set: that is the contract's "the diarizer ranked no
    speaker", and it is what a split turn sends, since a split binds nobody.
    """
    frame: Frame = {"type": "final", "text": text}
    if diarization:
        frame.update(_diarization(diarization, DIARIZATION_FIELDS))
    return frame


def turn_end(diarization: Mapping[str, Any] | None = None) -> Frame:
    """Contract 5.3: immediately after every `final`, same code path.

    Contract 5.3 also says this frame "carries the same speaker and
    speaker_epoch as that final when the diarizer produced a result", and its
    schema pairs exactly those two (not the other pair, which is on `final`
    alone). The Pi ignores the frame either way (`cortex_client.py:261-263`).
    """
    frame: Frame = {"type": "turn_end"}
    if diarization:
        frame.update(_diarization(diarization, ("speaker", "speaker_epoch")))
    return frame


def _diarization(fields: Mapping[str, Any], keys: tuple[str, ...]) -> Frame:
    """The named keys, or a raised `ValueError`. Never a partial set.

    Ours to get right: an outbound frame that fails the schema is our bug
    (module docstring), and `debug_frames` is off in service, so a partial set
    would otherwise reach the Pi unchecked.
    """
    missing = [key for key in keys if key not in fields]
    if missing:
        raise ValueError(
            f"the diarization fields are dependentRequired on each other; {missing} missing"
        )
    return {key: fields[key] for key in keys}


def audio_start(sample_rate: int = TTS_SAMPLE_RATE, fmt: str = TTS_FORMAT) -> Frame:
    """Contract 5.4: binary frames follow until `audio.end`/`audio.cancelled`."""
    return {"type": "audio.start", "sample_rate": int(sample_rate), "format": fmt}


def audio_end() -> Frame:
    """Contract 5.5: one per clause that started, including after a failure."""
    return {"type": "audio.end"}


def audio_cancelled() -> Frame:
    """Contract 5.6: only for a clause that had already sent `audio.start`."""
    return {"type": "audio.cancelled"}


def barge_in() -> Frame:
    """Contract 5.7. Emitted only when this session both hears an onset and
    is speaking, which the Pi's two-socket topology makes impossible
    (contract 2.3, ambiguity 11). Built here because the wire has it."""
    return {"type": "barge_in"}


def error(code: str, message: str, status: int | None = None) -> Frame:
    """Contract 5.8. `status` only on a `tts_backend` from a non-200 reply."""
    frame: Frame = {"type": "error", "error": code, "message": message}
    if status is not None:
        frame["status"] = int(status)
    return frame


# --------------------------------------------------------------- client to server


def commit() -> Frame:
    """Contract 4.1. The Pi never sends it; the schema and the tests do."""
    return {"type": "commit"}


def tts(text: str, flush: bool = True, instructions: str | None = None) -> Frame:
    """Contract 4.2, as the Pi emits it: one clause, `flush: true`, and
    `instructions` present only when non-empty."""
    frame: Frame = {"type": "tts", "text": text, "flush": bool(flush)}
    if instructions:
        frame["instructions"] = instructions
    return frame


def tts_driven() -> Frame:
    """Contract v1.1: the whole request. No `text`, no `flush`.

    The Pi sends exactly one of these per reply and then plays what comes
    back, which is why the gateway answers a driven socket with **one**
    `audio.start` ... `audio.end` pair for the whole reply rather than one per
    clause: the client counts one `audio.end` per `tts` it sent
    (`cortex_client.py:535-542`).
    """
    return {"type": "tts", "driven": True}


def tts_cancel() -> Frame:
    """Contract 4.3."""
    return {"type": "tts_cancel"}


# ------------------------------------------------------------------- validation


class FrameSchemaError(ValueError):
    """A frame that does not match `voice-protocol-v1.schema.json`."""


@functools.lru_cache(maxsize=1)
def _schema() -> dict[str, Any] | None:
    try:
        return json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    except OSError:
        return None


@functools.lru_cache(maxsize=1)
def _validators() -> tuple[Any, Any, Any] | None:
    """(root, clientToServer, serverToClient), or None when unavailable.

    `jsonschema` is a dev dependency: the brain does not import it at run
    time unless `debug_frames` is on, and a missing library degrades to no
    checking rather than refusing to serve.
    """
    schema = _schema()
    if schema is None:
        return None
    try:
        import jsonschema
    except ImportError:
        return None
    defs = {"$defs": schema["$defs"]}
    return (
        jsonschema.Draft202012Validator(schema),
        jsonschema.Draft202012Validator({**schema["$defs"]["clientToServer"], **defs}),
        jsonschema.Draft202012Validator({**schema["$defs"]["serverToClient"], **defs}),
    )


def schema_available() -> bool:
    return _validators() is not None


def _validate(frame: Frame, *, direction: str) -> None:
    validators = _validators()
    if validators is None:
        return
    root, to_server, to_client = validators
    validator = to_client if direction == "out" else to_server
    try:
        root.validate(frame)
        validator.validate(frame)
    except Exception as exc:  # jsonschema.ValidationError, kept off the import path
        raise FrameSchemaError(f"{direction} frame {frame!r}: {exc}") from exc


def validate_out(frame: Frame) -> None:
    """Raise on a frame the gateway is about to send. Ours to get right."""
    _validate(frame, direction="out")


def validate_in(frame: Frame) -> None:
    """Raise on a frame the client sent. The caller logs and carries on."""
    _validate(frame, direction="in")
