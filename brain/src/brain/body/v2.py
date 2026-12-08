"""Body protocol v2, the brain's half: `docs/contracts/body-protocol-v2.md`.

Task 37 Part A.3. Every frame in `body-protocol-v2.schema.json` needs a
producer test and a consumer test, and the producer of an outbound frame is
this module. It is the v2 twin of `frames.py`, written beside it rather than
into it for one reason: **`frames.py` is live**. The brain's unit runs
`uv run brain` from this working tree, so a restart publishes whatever is on
disk (CLAUDE.md, "A restart is a publish").

TASK 38 PART B WIRED IT IN, AND THAT CHANGES THE PARAGRAPH ABOVE. Part A's
header said "this module is imported by nothing", which was the argument for
Part A needing no restart. `brain/body/server.py` now imports it for `hello`
(contract 2.0) and `brain/body/look.py` for `look_at` (4.11), so Part B is a
publish and the brain must be restarted on a clean tree for any of it to
reach the robot.

WHAT IS HERE

  `build_*`      one builder per outbound frame, emitting exactly the fields
                 that frame's `x-emitter-required` list names.
  `parse`        the inbound dispatcher's pure half: one frame in, one
                 `Inbound` out, or `None` for a frame that is ignored. It is
                 pure so a consumer test can assert an effect without a
                 socket, an engine or a store.
  `reaches_robot_socket`
                 the deletion rule of contract section 8, as a function. Six
                 frames in the family are never delivered to a robot client.

WHAT IS DELIBERATELY NOT HERE

  No builder for `user_message`, `tool_call`, `speaker_relabel` or `wake`.
  Contract section 8 drops them from the robot socket on the evidence that
  nothing on the body has ever consumed them (and, for `wake`, that nothing
  in this brain produces one either). They still exist in `frames.py`,
  because the console reads them off the same broadcast; what `v2` refuses
  is putting them on a robot client's queue. That is what
  `reaches_robot_socket` is for, and it is the same refusal `frames.py`
  already makes for `inner_voice` and `iv_proposal` by having no builder.

WHY THE TIMESTAMP HAS ITS OWN FUNCTION

  Contract invariant 14: every v2 frame carries `ts`, ISO-8601 UTC with
  millisecond resolution and a literal `Z`. `datetime.isoformat()` gives six
  digits of fraction, or none at all on a whole second, so neither shape
  matches the schema's pattern. `iso_ms` is the one spelling, used by both
  sides, because a reader and a writer share the format as one function and
  not as two strftime strings.
"""

from __future__ import annotations

import datetime as _dt
import math
import pathlib
import re
from typing import Any, NamedTuple

from . import frames as _frames

Frame = dict[str, Any]

#: The frozen v2 document. `frames.SCHEMA_PATH` is v1's and stays v1's: the
#: socket carries both contracts through Phase 5 and a frame is checked
#: against the one it was built to.
SCHEMA_PATH = (
    pathlib.Path(__file__).resolve().parents[4]
    / "docs"
    / "contracts"
    / "body-protocol-v2.schema.json"
)

#: The outbound frames that exist in v2 and NOT in v1's schema, so a caller
#: holding one frame knows which document to check it against. Transcribed
#: here and asserted equal to `set(v2 $defs) - set(v1 $defs)` restricted to
#: `ROBOT_FRAMES` by `tests/rules/test_body_v2_server.py`, which is the only
#: way the list can be wrong and stay quiet.
V2_ONLY_ROBOT_FRAMES: tuple[str, ...] = (
    "hello",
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

#: Contract 1 and 2.0. The value of `hello.protocol`.
PROTOCOL = "body/2"

#: Contract 4.0: the seventeen frames a robot client is ever sent, in the
#: schema's `outbound` order. Transcribed, not read from the schema -- the
#: conformance test proves the two are equal, which a test that read the
#: schema could not do. `volume` (4.14, CHANGE-LOG 2026-09-15),
#: `conversation` (4.15, task 363, body 0.8.14) and `sfx_levels` (4.16, brief
#: 536, body 0.8.20) are the three added since the freeze.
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

#: Contract 4.0 and section 8: in the family, never on a robot client's
#: queue. The first four are v1 robot frames v2 drops; the last two were
#: never on the socket (v1 4.13).
NON_ROBOT_FRAMES: tuple[str, ...] = (
    "user_message",
    "tool_call",
    "speaker_relabel",
    "wake",
    "inner_voice",
    "iv_proposal",
)

#: Contract 3: the eleven frames a body sends. Ten are the freeze's;
#: `speaker_report` is 3.11, added 2026-09-24 (body 0.8.3) -- the
#: first FRAME added since the freeze rather than a field, and additive in the
#: same sense every CHANGE-LOG entry is: body 0.8.2 is the rollback and never
#: sends it, so a brain that receives none must behave exactly as it did.
BODY_FRAMES: tuple[str, ...] = (
    "chat.send",
    "chat.abort",
    "chat.overheard",
    "chat.bind",
    "pose",
    "touch",
    "imu_event",
    "playback",
    "sensors",
    "status",
    "speaker_report",
)

#: Contract 3.11, added 2026-09-24 (body 0.8.3). Which branch of the body's drain
#: watcher ended the reply. Written out here rather than imported from
#: `body.frames` for `POSITION_SOURCES`' reason -- the brain does not import
#: the body -- and asserted equal to `body.frames.SPEAKER_END_REASONS` and the
#: schema's enum by the conformance test.
#: `refused` joined on 2026-11-07 (brief 388, body 0.8.17): a reply the body
#: held while another was speaking and then did not speak -- superseded,
#: barged, aborted -- reported once with zero counts and its `refused_why`.
SPEAKER_END_REASONS: tuple[str, ...] = ("drained", "deadline", "cancelled", "refused")

#: Contract 2.1: the converge push, in this order, after `hello`. The first
#: four are v1's and unchanged; `volume` is step 5, added 2026-09-15 (4.14),
#: and it is the one step a v1 connection does not get -- v1 has no such frame
#: and `tests/contract/test_body_protocol_v1.py` asserts the deployed app's
#: push unchanged. `brain/body/frames.py`'s CONVERGE_ORDER stays v1's four.
#: `sfx_levels` is step 6 (4.16, brief 536, body 0.8.20), v2 only for
#: `volume`'s reason: the balance of the beeps against speech that the console
#: set, so a body or brain restart keeps Ryan's levels.
#: `antennas` is step 7 (4.17, brief 894, body 0.8.34), v2 only for the same
#: reason: the console's `body.antennas_present`, so a body that restarts
#: learns at once whether its antennas are fitted.
CONVERGE_ORDER = ("mood", "mute", "beeps", "rest", "volume", "sfx_levels", "antennas")

#: Contract 4.14, and it is the console knob's default read twice on purpose:
#: `brain/console/knobs.py` declares `robot.volume` as an int 0-100 defaulting
#: to 70, and the converge push must have a definite level for a store that has
#: never been written -- the same rule `mute` and `beeps` follow. Asserted equal
#: to the knob catalogue's value by `tests/rules/test_body_volume.py`, so the
#: two cannot drift into a robot that boots at a level the console never shows.
DEFAULT_VOLUME_LEVEL = 70

#: Contract 4.14: the closed bounds, which are the knob's bounds.
VOLUME_MIN = 0
VOLUME_MAX = 100

#: Contract 4.16 (brief 536, body 0.8.20): the three family scales of the
#: body's filler sounds, in the frame's field order. `beep` scales every
#: filler sound, `chirp` the one-shot chirps (ack, tool, clobber, reject,
#: greeting, face lock, the mute cues), `thinking` the thinking blips and the
#: ambient loop -- `body/shell/sfx.py:SfxBanks._render`'s multiplication.
#: They are BALANCE against speech; `volume` (4.14) still scales everything.
SFX_LEVEL_FIELDS: tuple[str, ...] = ("beep", "chirp", "thinking")

#: Contract 4.16: the closed bounds, which are `SfxBanks.set_scales`' clamp
#: and the three console knobs' bounds, and the default, which is today's
#: level (`body/shell/sfx.py:DEFAULT_*_VOLUME`) so nothing changes until he
#: moves one. Asserted equal to the knob catalogue by the brief 536 test.
SFX_LEVEL_MIN = 0.0
SFX_LEVEL_MAX = 4.0
DEFAULT_SFX_LEVEL = 1.0

#: Contract 4.17, brief 894: the console knob `body.antennas_present`'s
#: default, pushed when the store has never been written. False at the 894
#: landing: the antennas are out while they are replaced. Asserted equal to
#: the knob catalogue's value by the brief's test.
DEFAULT_ANTENNAS_PRESENT = False

#: Contract 3.2. The body's own abort causes, closed. Each maps to a
#: `brain.turn.why` cause, which is the whole point: `why.WHY_BODY_ABORT`
#: exists because the deployed Pi sends none of these.
ABORT_REASONS: tuple[str, ...] = (
    "barge_in",
    "superseded",
    "superseded_merge",
    "stale_ack",
    "shutdown",
)

#: What a v1 body puts in the same field. Accepted for as long as the old app
#: is the way back (task 37's rules).
LEGACY_ABORT_REASONS: tuple[str, ...] = ("user", "superseded-merge")

#: Contract 3.2's compatibility row: the v1 spelling to the v2 member.
LEGACY_ABORT_ALIASES: dict[str, str] = {"superseded-merge": "superseded_merge"}

#: Contract 4.9. Which boundary a `session_reset` announces -- the v2 answer
#: to ambiguity 1, where v1 announced only the first.
RESET_REASONS: tuple[str, ...] = ("console", "daily")

#: Contract 3.10. Three-valued on purpose: a body that has not looked says
#: `unknown`, never `ok`.
FAULT_STATES: tuple[str, ...] = ("ok", "fault", "unknown")

#: Contract 3.8, CHANGE-LOG 2026-09-15: `playback.position_source`. Written out
#: here for the reason `CAMERA_DETAIL_REQUIRED` is -- the brain does not import
#: the body and the body does not import the brain -- and asserted equal to
#: `body.frames.POSITION_SOURCES`, `gateway_voice.playback`'s four and the
#: schema's enum by the conformance test. That is what makes the duplication a
#: contract and not a copy.
POSITION_SOURCES: tuple[str, ...] = ("device", "latency", "buffer", "unread")

#: Contract 3.10, CHANGE-LOG 2026-09-14: the two keys `status.camera_detail`
#: must carry when it is present at all. Written out here rather than imported
#: from `body.frames` for the reason `iso_ms` is written out twice -- the
#: brain does not import the body, and the body does not import the brain --
#: and the conformance test asserts this tuple, `body.frames`'s, and the
#: schema's `required` are the same three things. That is what makes the
#: duplication a contract and not a copy.
CAMERA_DETAIL_REQUIRED: tuple[str, ...] = ("faults", "last_fault")

#: Contract 3.10, CHANGE-LOG 2026-09-14: the four keys `status.motion_detail`
#: must carry when it is present at all. Written out here for the same reason
#: as the two above, and asserted equal to `body.frames`'s and the schema's by
#: the same conformance test. FOUR rather than two because the pair
#: `sends_attempted` / `sends_acknowledged` is what the object exists to say:
#: without it a brain can read that motion is unwell but not that the robot is
#: receiving commands it never acknowledges.
MOTION_DETAIL_REQUIRED: tuple[str, ...] = (
    "faults",
    "last_fault",
    "sends_attempted",
    "sends_acknowledged",
)

#: Contract 4.11. What the brain resolved. The contract deliberately does not
#: say what the body does with it (Pi-side item 14, a slice-2 decision).
LOOK_KINDS: tuple[str, ...] = ("person", "object", "place", "raw")

#: Contract 4.12. **The banks the shell actually renders**, sorted, which is
#: `body.shell.sfx.SfxBanks.names()` and what the body publishes on `/status`.
#:
#: The WIRE keeps its open set and the schema is untouched -- 4.12 is right
#: that the asset list is the body's, and a body with different assets is
#: still conformant. This tuple narrows the EMITTER, and only the emitter:
#: `build_sfx` refuses a name that is not here, so a typo is a `ValueError` in
#: the brain's own test run instead of a frame the body counts under
#: `sfx.dropped_unknown_bank` and an `INFO` line nobody reads on a Pi
#: (`body/shell/audio.py`, `_on_sfx`). Two string literals drifting apart is
#: precisely how a sound goes missing silently, and this task exists because a
#: sound was missing silently.
#:
#: `tests/rules/test_body_sfx.py` asserts this equals `SfxBanks().names()`, so
#: a bank added or renamed on the body side fails a test here rather than
#: leaving the brain able to name something that no longer exists.
#: `mute_off` and `mute_on` are body 0.8.6's, and they are the one pair in
#: this list the brain never sends: the BODY plays them itself when a `mute`
#: frame changes the state it holds (`body/shell/audio.py`'s `_on_mute_cue`,
#: Ryan's ruling that the double tap should make a sound). They belong here
#: anyway, because this tuple is the body's ASSET LIST transcribed and not a
#: list of what the brain emits -- a brain that cannot name an asset the body
#: has is a console that cannot audition it.
SFX_BANKS: tuple[str, ...] = (
    "ack",
    "ambient",
    "clobber",
    "face_lock",
    "greeting",
    "mute_off",
    "mute_on",
    "reject",
    "thinking",
    "thinking_intro",
    "tool",
)

#: The two of `SFX_BANKS` the body plays as a LOOP rather than as one clip
#: (`_on_sfx` dispatches on exactly this pair into `_start_thinking_loop`), and
#: therefore the only two a `stop: true` frame means anything for. Named here
#: so the brain's one caller does not have to re-derive the body's dispatch.
SFX_LOOP_BANKS: tuple[str, ...] = ("thinking", "ambient")


def reaches_robot_socket(frame_type: str) -> bool:
    """Contract section 8's deletion rule, as a predicate.

    True for the seventeen frames a robot client is sent, false for the six
    that exist in the family and never reach one, and false for anything
    else. It is deliberately a whitelist: a frame invented tomorrow does not
    reach the body until somebody adds it here and to the schema, which is
    the same argument `tests/rules/test_row_keys.py` makes about a reader
    naming a key no writer writes.
    """
    return frame_type in ROBOT_FRAMES


def iso_ms(when: _dt.datetime | None = None) -> str:
    """Contract invariant 14: ISO-8601 UTC, exactly 3 fractional digits, `Z`.

    `datetime.isoformat()` emits six digits, or none on a whole second, and
    `+00:00` rather than `Z`; none of those match the schema's pattern. One
    spelling, shared by both sides.
    """
    moment = when or _dt.datetime.now(_dt.UTC)
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=_dt.UTC)
    moment = moment.astimezone(_dt.UTC)
    return moment.strftime("%Y-%m-%dT%H:%M:%S.") + f"{moment.microsecond // 1000:03d}Z"


def validate_out(frame: Frame) -> None:
    """Check a brain-to-body frame against the FROZEN V2 schema.

    `frames.validate_out` checks v1 and must keep checking v1: the deployed
    app is the way back from every Phase 5 slice. A `hello` put through the v1
    validator fails its root `oneOf` -- v1 has no such `$defs` entry -- and in
    `BRAIN_DEBUG_FRAMES` mode that raise happens inside `send_out`, where the
    pump catches `Exception` and stops. The frame is checked against the
    contract it was built to, which is this one.
    """
    _frames.validate(frame, direction="out", schema_path=SCHEMA_PATH)


def validate_in(frame: Frame) -> None:
    """Check a body-to-brain frame against the frozen v2 schema."""
    _frames.validate(frame, direction="in", schema_path=SCHEMA_PATH)


def schema_available() -> bool:
    """True when `validate_out` can actually check anything.

    `jsonschema` is in the **dev** dependency group, not `project.dependencies`
    (`pyproject.toml`). Measured 2026-09-14: the deployed `.venv` DOES have it,
    because `uv sync` installs the dev group into the workspace venv, so the
    gate is live on this brain today and `schema_available()` returns True.

    It is live BY ACCIDENT OF HOW THE VENV IS BUILT, not by declaration. A
    `uv sync --no-dev`, or running the unit from a built artefact rather than
    the tree (CLAUDE.md names that as its own brief item), would leave
    `validate_out` returning having looked at nothing -- a gate that passes
    everything, silently, at the robot. That is why the relay's own structural
    check runs FIRST and this one second, and why `schema` is reported on
    health: so a reader can see which gates actually ran rather than assuming
    both did.
    """
    return _frames.schema_available(SCHEMA_PATH)


# ------------------------------------------------------- brain to body


def build_hello(
    brain_id: str, instance_id: str, session_id: str, *, ts: str | None = None
) -> Frame:
    """Contract 2.0. The first frame on every connection.

    It exists because of the task 09 rollback: a stale `.env` re-homed the
    robot to another brain on this LAN for ~90 s and neither end asked for a
    credential (`docs/results/09-voice-gateway-and-robot-deploy.md`, finding
    15). The token task 10 added answers "may this body connect"; `brain_id`
    answers "which brain answered", which is the half the incident turned on
    -- the only thing that changed was the address.
    """
    return {
        "type": "hello",
        "ts": ts or iso_ms(),
        "protocol": PROTOCOL,
        "brain_id": brain_id,
        "instance_id": instance_id,
        "session_id": session_id,
    }


def build_user_message_ack(
    client_msg_id: str | None, run_id: str | None, *, ts: str | None = None
) -> Frame:
    """Contract 4.2. `run_id` is null exactly when a gate dropped the turn."""
    return {
        "type": "user_message_ack",
        "ts": ts or iso_ms(),
        "client_msg_id": client_msg_id,
        "run_id": run_id,
    }


def build_assistant_delta(
    run_id: str, seq: int, text: str, *, ts: str | None = None
) -> Frame:
    """Contract 4.3. The increment only, and in v2 the text is PLAIN.

    No `[EMOTION:x]`, no `SAY:`, no reasoning: 6.6 moves tag parsing to the
    GX10 and 5.1 gives it the `emotion` frame. It is also what ends the split
    tag: on run `rc6c907da4b13` an `[EMOTION:` split across two deltas
    matched neither strip and was spoken as prose, three times in one reply
    (`brain/gateway_voice/session.py:2002-2015`). A tag that never goes on
    the wire cannot be split by a delta boundary.
    """
    return {
        "type": "assistant_delta",
        "ts": ts or iso_ms(),
        "run_id": run_id,
        "seq": int(seq),
        "text": text,
    }


def build_run_state(
    run_id: str, state: str, reason: str = "", *, ts: str | None = None
) -> Frame:
    """Contract 4.4. The one terminal of a run.

    `reason` is NOT a closed set on this side and must not be: it carries the
    engine's own causes and, on `error`, the provider's error text. The closed
    set is the body's (`chat.abort`), and only that direction -- a reason
    string is a closed set on one side and free text on the other, and only
    the closed side can be trusted (`brain/turn/why.py`, `is_body_barge`).
    """
    return {
        "type": "run_state",
        "ts": ts or iso_ms(),
        "run_id": run_id,
        "state": state,
        "reason": reason,
    }


def build_mood(
    dominant: str | None,
    intensity: float,
    valence: float,
    arousal: float,
    *,
    ts: str | None = None,
) -> Frame:
    """Contract 4.5. The slow ambient floor, not this clause's expression."""
    return {
        "type": "mood",
        "ts": ts or iso_ms(),
        "dominant": dominant,
        "intensity": round(float(intensity), 3),
        "valence": round(float(valence), 3),
        "arousal": round(float(arousal), 3),
    }


def build_mute(muted: bool, *, ts: str | None = None) -> Frame:
    """Contract 4.6. Absolute state, re-pushed on every connect."""
    return {"type": "mute", "ts": ts or iso_ms(), "muted": bool(muted)}


def build_beeps(enabled: bool, *, ts: str | None = None) -> Frame:
    """Contract 4.7. Absolute state, and in v2 the gate on `sfx`."""
    return {"type": "beeps", "ts": ts or iso_ms(), "enabled": bool(enabled)}


def build_volume(level: int, *, ts: str | None = None) -> Frame:
    """Contract 4.14, added 2026-09-15. The first level control that works.

    RAISES on a level outside 0 to 100 rather than clamping, and that is the
    decision worth writing down. The console route already refuses one with
    422 (`knobs.validate` against the `robot.volume` bounds), so anything that
    reaches here is a caller that did not go through the route -- and a
    builder that silently clamped would turn "some code path computed 250"
    into a robot at full volume with nothing in the journal. `build_session_reset`
    refuses an unknown reason for the same reason and in the same shape.

    STRICTLY AN `int`, AND NOT `int(level)`. The schema says integer, because
    the level IS the console knob (an int knob, 0-100, default 70) on the wire.
    Coercing would be the quiet failure: `int(70.5)` is 70 and `int("70")` is
    70, so a caller that computed a float or read a string out of a store row
    would get a frame that validates, is one step off, and says nothing -- and
    the test that asserts the schema refuses `70.5` would then disagree with
    the builder that accepts it. `bool` is excluded for the same reason it is
    everywhere: `True` is an `int` and `volume(True)` is not a level.
    """
    if isinstance(level, bool) or not isinstance(level, int):
        raise ValueError(
            f"volume level must be an integer {VOLUME_MIN}-{VOLUME_MAX}, "
            f"not {level!r} ({type(level).__name__})"
        )
    if not VOLUME_MIN <= level <= VOLUME_MAX:
        raise ValueError(
            f"volume level must be {VOLUME_MIN}-{VOLUME_MAX}, not {level}"
        )
    return {"type": "volume", "ts": ts or iso_ms(), "level": level}


def build_sfx_levels(
    beep: float, chirp: float, thinking: float, *, ts: str | None = None
) -> Frame:
    """Contract 4.16, brief 536 (body 0.8.20). The three filler-sound scales.

    ONE frame for the three, absolute state like `volume`: a change to any one
    knob sends all three as the store holds them, so the body never has to
    merge a partial balance, and the converge push is the same frame.

    RAISES on a value outside 0 to 4 or not a number, `build_volume`'s rule:
    the console route refuses one with 400 before a frame exists, so anything
    reaching here bypassed it, and a silent clamp would hide that. A bool is
    refused (`True` is an `int`), and an int is carried as a float so the wire
    has one type.
    """
    out: Frame = {"type": "sfx_levels", "ts": ts or iso_ms()}
    for name, value in zip(SFX_LEVEL_FIELDS, (beep, chirp, thinking), strict=True):
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError(
                f"sfx_levels.{name} must be a number {SFX_LEVEL_MIN}-{SFX_LEVEL_MAX}, "
                f"not {value!r} ({type(value).__name__})"
            )
        number = float(value)
        if not math.isfinite(number) or not SFX_LEVEL_MIN <= number <= SFX_LEVEL_MAX:
            raise ValueError(
                f"sfx_levels.{name} must be {SFX_LEVEL_MIN}-{SFX_LEVEL_MAX}, not {value}"
            )
        out[name] = number
    return out


def build_antennas(present: Any, *, ts: str | None = None) -> Frame:
    """Contract 4.17, brief 894 (body 0.8.34). Whether the antennas are fitted.

    Absolute state, sent by the knob write and re-pushed on every v2 connect
    (2.1 step 7). RAISES on anything but a bool, `build_volume`'s rule: the
    console route refuses one with 400 before a frame exists.
    """
    if not isinstance(present, bool):
        raise ValueError(
            f"antennas.present must be true or false, not {present!r} "
            f"({type(present).__name__})"
        )
    return {"type": "antennas", "ts": ts or iso_ms(), "present": present}


def build_conversation(value: Any, *, ts: str | None = None) -> Frame:
    """Contract 4.15, task 363 (body 0.8.14). The conversation flag ALONE.

    The relay sends it when no gaze frame carries the flag -- a refused
    document (absent, unreadable, malformed, stale) or a fresh one with nothing
    new -- so the body's resting colour (decision 140) does not hang on gaze
    freshness. A frame of its own and NOT a target-less `gaze`: on the body
    `target: null` is 4.10.2's release, and a gaze frame with neither `target`
    nor `hold` fails the schema's `oneOf`. Exactly `true`, `false` or `null`
    on the wire; anything else is `null`, the body's UNKNOWN (356's rule).
    """
    if value is not True and value is not False:
        value = None
    return {"type": "conversation", "ts": ts or iso_ms(), "conversation": value}


def build_rest(
    depth: float,
    resting: bool,
    event: str | None = None,
    reason: str = "",
    *,
    ts: str | None = None,
) -> Frame:
    """Contract 4.8. `reason` stays free text (ambiguity 8).

    `rest` does NOT park a pose and does not suppress the body's local
    tracker; that is `gaze.hold` (`build_gaze_hold`), and task 31 C.3 is
    where the difference cost a session.
    """
    return {
        "type": "rest",
        "ts": ts or iso_ms(),
        "depth": round(float(depth), 2),
        "resting": bool(resting),
        "event": event,
        "reason": reason,
    }


def build_session_reset(reason: str, *, ts: str | None = None) -> Frame:
    """Contract 4.9, the v2 answer to ambiguity 1.

    Both boundary paths broadcast it now -- the console's
    `POST /api/session/reset` and the scheduler's 04:00 job, which in this
    brain are literally the same `Store.day_boundary` call with one caller
    announcing it -- and `reason` says which.
    """
    if reason not in RESET_REASONS:
        raise ValueError(f"session_reset reason must be one of {RESET_REASONS}: {reason!r}")
    return {"type": "session_reset", "ts": ts or iso_ms(), "reason": reason}


def build_gaze_target(
    *,
    yaw_deg: float,
    pitch_deg: float,
    frame_ts: str,
    ttl_ms: int,
    image: dict[str, float] | None = None,
    track_id: int | None = None,
    label: str | None = None,
    who: str | None = None,
    confidence: float | None = None,
    ts: str | None = None,
) -> Frame:
    """Contract 4.10.1. A live target, in the HEAD frame.

    `who` is the ROSTER KEY for this person (`id:<name>`, `anon:<pid>` or
    `tr:<track_id>`), or null. Mirrors `perception/gaze.py:build_target`,
    whose docstring carries the reason; the two are held to one key set by
    `tests/rules/test_perception_gaze.py`. It is not derived from `label`
    here either -- this builder's callers pass the key they already hold.

    `frame_ts` is required on this shape and is the whole of 4.10.4: it is
    the camera's clock, relayed, so `ts - frame_ts` is perception's latency
    and `arrival - ts` is the link's. Neither was measurable on the body
    before, because the Pi serves no frame timestamp and its ETag is a
    counter (results 31 C.5.2).

    `image` rides along so a body WITH a local tracker and a body WITHOUT one
    both work from one frame.
    """
    frame: Frame = {
        "type": "gaze",
        "ts": ts or iso_ms(),
        "frame_ts": frame_ts,
        "target": {"yaw_deg": float(yaw_deg), "pitch_deg": float(pitch_deg)},
        "ttl_ms": int(ttl_ms),
        "track_id": track_id,
        "label": label,
        "who": who,
        "confidence": confidence,
    }
    if image is not None:
        frame["image"] = image
    return frame


def build_gaze_release(*, ts: str | None = None) -> Frame:
    """Contract 4.10.2. The target stopped existing; release at once."""
    return {"type": "gaze", "ts": ts or iso_ms(), "target": None}


def build_gaze_hold(
    *, yaw_deg: float, pitch_deg: float, ttl_ms: int, ts: str | None = None
) -> Frame:
    """Contract 4.10.3. Hold a pose and IGNORE THE LOCAL TRACKER.

    The part that is easy to under-build. `rest` suppresses sound-seeking
    turns and idle glances but not face-following, and parks no pose -- so
    before this frame nothing in the brain could make the head hold still,
    and task 31 C.3 could not record a person sequence because the Pi's own
    face tracker panned the head across the room during the take. It
    overrides the local tracker EVEN IN COARSE FALLBACK MODE (6.3's flag),
    because a hold the fallback could override would not solve the problem it
    exists for. And its TTL is a deadline on a command, not a staleness
    horizon: a hold always ends (invariant 17), including one whose socket
    died.
    """
    return {
        "type": "gaze",
        "ts": ts or iso_ms(),
        "hold": {"yaw_deg": float(yaw_deg), "pitch_deg": float(pitch_deg)},
        "ttl_ms": int(ttl_ms),
    }


def build_gaze_hold_release(*, ts: str | None = None) -> Frame:
    """Contract 4.10.3. Release a standing hold without commanding a target."""
    return {"type": "gaze", "ts": ts or iso_ms(), "hold": None}


def build_look_at(
    *,
    yaw_deg: float,
    pitch_deg: float,
    kind: str,
    label: str | None = None,
    hold_ms: int = 0,
    ts: str | None = None,
) -> Frame:
    """Contract 4.11. A bearing the brain has ALREADY resolved.

    Deliberately under-specified. `[LOOK:ryan]` today resolves through the
    Pi's OWN fall-through to its wide-attention selector -- live and busy,
    142,262 `faces.json` pulls on 2026-09-13 -- so an answer from the brain
    *stops* a closed loop and replaces it with an open one (results 35, "Every
    ask this process has seen was for a person"; results 36 G.5 item 2).
    Whether a `person` answer should arm the body's selector instead is
    Pi-side item 14, a slice-2 decision. A body that treats every kind as
    `raw` is conformant.
    """
    if kind not in LOOK_KINDS:
        raise ValueError(f"look_at kind must be one of {LOOK_KINDS}: {kind!r}")
    return {
        "type": "look_at",
        "ts": ts or iso_ms(),
        "yaw_deg": float(yaw_deg),
        "pitch_deg": float(pitch_deg),
        "kind": kind,
        "label": label,
        "hold_ms": int(hold_ms),
    }


def build_sfx(
    bank: str,
    *,
    cue: str | None = None,
    run_id: str | None = None,
    stop: bool = False,
    ts: str | None = None,
) -> Frame:
    """Contract 4.12. Which filler bank, and when -- the brain's call now.

    `bank` is an OPEN set ON THE WIRE: it is the body's asset list, not the
    wire's, and a body drops a bank it does not have. **This emitter is
    closed anyway** (`SFX_BANKS`, task 39 Part F.2). The open wire is what lets
    a differently-equipped body be conformant; it is not a licence for the
    brain to guess a name, and the cost of guessing is invisible -- the shell
    counts the drop under `sfx.dropped_unknown_bank` and logs at INFO, which
    on the robot is nothing at all.
    """
    if bank not in SFX_BANKS:
        raise ValueError(f"sfx bank must be one of {SFX_BANKS}: {bank!r}")
    return {
        "type": "sfx",
        "ts": ts or iso_ms(),
        "bank": bank,
        "cue": cue,
        "run_id": run_id,
        "stop": bool(stop),
    }


#: TASK 156 (b). THE KEY'S NAME IN ONE PLACE, because it is the WIRE and gx10-1's
#: body is the consumer: a rename is this line and nothing else.
EMOTION_FACING_KEY = "facing"


def build_emotion(
    tag: str | None,
    intensity: float,
    *,
    run_id: str | None = None,
    ts: str | None = None,
    anchor_samples: int | None = None,
    facing: bool = True,
) -> Frame:
    """Contract 4.12. What `[EMOTION:x]` in the delta text used to be.

    `anchor_samples` (task 44, contract 4.12 as amended 2026-09-18) is **when
    in this run's audio the tag stood**: samples of this `run_id`'s stream from
    `audio.start`, the identical axis `playback.samples_played` reports (3.8).
    `None` is omitted from the frame entirely rather than sent as null, because
    absent and null mean the same thing on the wire -- "apply immediately" --
    and the shorter of two spellings of today's behaviour is the one that
    cannot be read as a decision.

    Negative is not a position. A caller that computes one has a bug, and
    clamping it to 0 here would hide it; it is refused the same way
    `build_sfx` refuses an unknown member.
    """
    frame: Frame = {
        "type": "emotion",
        "ts": ts or iso_ms(),
        "tag": tag,
        "intensity": round(float(intensity), 3),
        "run_id": run_id,
    }
    #: TASK 156 (b): `facing: false` means THIS ANIMATION MAY NOT MOVE WHERE THE HEAD
    #: POINTS -- the antennas, eyes, body and non-facing head channels still play.
    #: Ryan, 2026-10-12 23:1xZ: "the emotion animations were never an issue before
    #: the social gazes, when the robot was just tracking the face. The lurching was
    #: introduced by other conflicting logic."
    #:
    #: ABSENT IS TODAY'S BEHAVIOUR and the omission is deliberate, exactly as
    #: `anchor_samples` is omitted rather than sent null: contract 4.12 makes
    #: `$defs/emotion` `additionalProperties: true` so "a new body receiving no
    #: field behaves exactly as it does today, and an old body receiving one ignores
    #: it. Neither half waits for the other." So this half alone changes NOTHING a
    #: watcher can see -- the sway stops when the body honours the field, not when
    #: this lands, and a step line saying "156 (b) landed" must not be read as the
    #: head having stopped lurching.
    #:
    #: A BOOLEAN AND NOT A CHANNEL LIST, deliberately: a list would put the body's
    #: channel vocabulary on the wire and make the brain a second speller of it,
    #: which is the fault both boxes paid for twice on 2026-10-09. This says one
    #: thing and leaves the body to decide which of its channels it means.
    if not facing:
        frame[EMOTION_FACING_KEY] = False
    if anchor_samples is not None:
        anchor = int(anchor_samples)
        if anchor < 0:
            raise ValueError(f"anchor_samples must be >= 0: {anchor_samples!r}")
        frame["anchor_samples"] = anchor
    return frame


def build_base_state(
    moving: bool, heading_deg: float | None = None, *, ts: str | None = None
) -> Frame:
    """Contract 4.13. The only thing the head knows about the base."""
    return {
        "type": "base_state",
        "ts": ts or iso_ms(),
        "moving": bool(moving),
        "heading_deg": heading_deg,
    }


# ------------------------------------------------------- body to brain


class Inbound(NamedTuple):
    """One parsed body-to-brain frame: what it is, and what it says.

    `kind` is the frame's `type`; `data` is the fields the brain acts on,
    with the per-frame defaults already applied. It is a NamedTuple and the
    parse is pure so a consumer test can assert an effect without a socket,
    an engine or a store -- the thing that made the v1 contract test block
    forever on a `receive_json` (results 34).
    """

    kind: str
    data: dict[str, Any]


def normalise_abort_reason(reason: Any) -> str | None:
    """Contract 3.2. The v2 member, or None when there is no usable cause.

    A v2 body sends one of `ABORT_REASONS`. A v1 body sends
    `superseded-merge` or nothing at all, and the brain keeps accepting both
    for as long as the old app is the way back. `user` and an absent reason
    both return None, which is `why.WHY_BODY_ABORT` -- "the body asked and did
    not say why" -- and counting those rows is how a v1 body is counted.
    """
    if reason is None:
        return None
    key = str(reason).strip()
    if not key:
        return None
    key = LEGACY_ABORT_ALIASES.get(key, key)
    if key in ABORT_REASONS:
        return key
    return None


def parse(frame: Any) -> Inbound | None:
    """One inbound frame to an `Inbound`, or None when it is ignored.

    Contract 2.2, unchanged from v1: `type` is required for dispatch, every
    other field is read with `.get` and takes the per-frame default, unknown
    types fall through with no effect and no reply, and unknown fields are
    ignored. Contract 6.4 adds the v2 half: a message that is not a JSON
    object is ignored too, and the connection stays up -- a body that can send
    a malformed frame can send an unknown one, and dropping the socket for one
    while ignoring the other loops the body through reconnect and re-send.
    """
    if not isinstance(frame, dict):
        return None  # 6.4: ignored, connection stays up.
    kind = frame.get("type")
    if kind == "chat.send":
        return Inbound(
            kind,
            {
                "text": frame.get("text") or "",
                "speaker": frame.get("speaker"),
                "speaker_epoch": frame.get("speaker_epoch"),
                "client_msg_id": frame.get("client_msg_id"),
                "system_context": frame.get("system_context"),
                "supersedes_run_id": frame.get("supersedes_run_id"),
            },
        )
    if kind == "chat.abort":
        return Inbound(
            kind,
            {
                "run_id": frame.get("run_id"),
                "reason": normalise_abort_reason(frame.get("reason")),
                "raw_reason": frame.get("reason"),
            },
        )
    if kind == "chat.overheard":
        return Inbound(
            kind,
            {
                "text": frame.get("text") or "",
                "speaker": frame.get("speaker"),
                "speaker_epoch": frame.get("speaker_epoch"),
            },
        )
    if kind == "chat.bind":
        speaker = str(frame.get("speaker") or "")
        label = str(frame.get("label") or "")
        epoch = str(frame.get("speaker_epoch") or "")
        # Contract 3.4: v2 REQUIRES the epoch. The binding is keyed on the
        # pair, the diarizer's ids are positional, and the brain rotates its
        # STT socket every 30 minutes -- so a bare tag names a different
        # person within the hour (task 34 Part C). v1's optional-then-resolve
        # path stays in `brain/body/server.py` for the old app.
        if not speaker or not label or not epoch:
            return None
        try:
            confidence = float(frame.get("confidence", 1.0))
        except (TypeError, ValueError):
            confidence = 1.0
        return Inbound(
            kind,
            {
                "speaker": speaker,
                "label": label,
                "speaker_epoch": epoch,
                "confidence": confidence,
                "session_id": frame.get("session_id"),
            },
        )
    if kind == "pose":
        measured, refused = parse_measured(frame.get("measured"))
        return Inbound(
            kind,
            {
                "yaw_deg": _float_or(frame.get("yaw_deg"), 0.0),
                "pitch_deg": _float_or(frame.get("pitch_deg"), 0.0),
                "moving": bool(frame.get("moving")),
                "ts": frame.get("ts"),
                # BRIEF 639: where the head IS, or None; refused when malformed.
                "measured": measured,
                "measured_refused": refused,
            },
        )
    if kind == "touch":
        return Inbound(
            kind,
            {
                "sensor": frame.get("sensor"),
                "touched": bool(frame.get("touched")),
                "held_ms": frame.get("held_ms"),
            },
        )
    if kind == "imu_event":
        return Inbound(
            kind,
            {"event": frame.get("event"), "magnitude": frame.get("magnitude")},
        )
    if kind == "playback":
        return Inbound(
            kind,
            {
                "run_id": frame.get("run_id"),
                "state": frame.get("state"),
                "samples_played": int(frame.get("samples_played") or 0),
                "sample_rate": int(frame.get("sample_rate") or 0),
                # Contract 3.8, added 2026-09-15. ABSENT IS `unread`, NEVER
                # `device`: a body older than this change says nothing about
                # where its position came from, and reading that silence as the
                # trusted source is exactly the "absent answer read as the
                # good one" fault. A value outside the closed four is also
                # `unread`, for the reason `_fault` falls to `unknown`.
                "position_source": (
                    frame.get("position_source")
                    if frame.get("position_source") in POSITION_SOURCES
                    else "unread"
                ),
                "clauses_played": int(frame.get("clauses_played") or 0),
                "text_played": frame.get("text_played") or "",
                # BRIEF 331. Task 40's three fields (contract 3.8, on the
                # wire since 2026-09-18), parsed here at last. They were read
                # by the gateway off the RAW frame -- `body/server.py` hands
                # `_note_playback` the frame and not `parsed.data`, which is
                # why `eos_to_first_heard_ms` has worked all along -- and
                # dropped by this branch, so a reader of `/health.body` could
                # not see the device-side figures those marks were computed
                # from. 321 declared all three OWED.
                #
                # `_count_or_none` AND NEVER `int(... or 0)`, which is the
                # spelling every field above uses: a body before task 40
                # sends none of the three, and a zero is an ANSWER to each of
                # the questions they ask -- "no filler played before the
                # first word", "nothing was queued at `audio.start`", "the
                # device runs at 0 Hz". `_number_or_none`'s docstring is this
                # rule in full, and three zeros meaning "not measured" is a
                # recorded fault of this repo.
                #
                # THEY ARE ON THE DEVICE'S AXIS (`device_rate`, 16 kHz on
                # this robot) and NOT on `sample_rate` (the gateway's 24
                # kHz): read against the wrong one they are wrong by 1.5x
                # and silently so. `body/frames.py:348-366` says it at the
                # writer and `gateway_voice/playback.py:DEVICE_RATE` here.
                "first_speech_sample": _count_or_none(
                    frame.get("first_speech_sample")
                ),
                "buffered_samples_at_start": _count_or_none(
                    frame.get("buffered_samples_at_start")
                ),
                "device_rate": _count_or_none(frame.get("device_rate")),
                # BRIEF 662b (body 0.8.31): None until resolved, never zero.
                "first_in_room_ms": _number_or_none(frame.get("first_in_room_ms")),
            },
        )
    if kind == "speaker_report":
        # Contract 3.11, added 2026-09-24. EVERY NUMBER IS COERCED WITH A ZERO
        # DEFAULT AND NOTHING IS REQUIRED, which is the same shape `playback`
        # takes and is what keeps a malformed record from killing the socket:
        # a frame with a string where an integer belongs, or with half its
        # fields missing, parses to zeros and writes one honest row. The one
        # field that is NOT defaulted into a value is `end_reason`: outside the
        # closed two it becomes `None`, for `position_source`'s reason -- an
        # unreadable answer must not be read as the good one, and a row that
        # claims `drained` when the body said something else would make
        # `behind_ms` look like a measurement when it is not.
        reason = frame.get("end_reason")
        return Inbound(
            kind,
            {
                "run_id": frame.get("run_id"),
                "buffered_max": _int_or(frame.get("buffered_max")),
                "buffered_end": _int_or(frame.get("buffered_end")),
                "underruns": _int_or(frame.get("underruns")),
                # Body 0.8.4 splits the lifetime-compatible `underruns` by what
                # the device was playing. A 0.8.3 body sends neither, and
                # `_int_or(None)` is 0 -- which reads as "no underrun of that
                # kind", not as "unknown". That is the right default only
                # because `underruns` itself is still carried whole beside
                # them: the pair is a decomposition, never the total.
                "underruns_speech": _int_or(frame.get("underruns_speech")),
                "underruns_filler": _int_or(frame.get("underruns_filler")),
                "filler_dropped_samples": _int_or(
                    frame.get("filler_dropped_samples")
                ),
                "cleared_samples": _int_or(frame.get("cleared_samples")),
                "clears": _int_or(frame.get("clears")),
                "behind_ms": _float_or(frame.get("behind_ms"), 0.0),
                "device_rate": _int_or(frame.get("device_rate")),
                "end_reason": reason if reason in SPEAKER_END_REASONS else None,
                # BRIEF 388: why a `refused` reply was not spoken, as the body
                # spelled it; None on every other report.
                "refused_why": (
                    str(frame.get("refused_why"))
                    if reason == "refused" and frame.get("refused_why") else None
                ),
                # TASK 135 PART B. body 0.8.7's two fields (task 134 item 3),
                # and the ONLY two on this frame that are NOT coerced to zero:
                # `_number_or_none`, never `_int_or`/`_float_or`, because these
                # answer "what reached the room" and a zero is an answer to
                # that question. An older body sends neither and the brain
                # must read `None` -- results 118 8.5 published 0 against
                # 0.32 s of speech Ryan had heard, and `samples_out` is the
                # one field on the row that measures what the DEVICE was
                # given (`body/src/body/frames.py:502-517`).
                #
                # `played_s` is taken as the body computed it and not
                # re-derived from `samples_out / device_rate`: the division is
                # done once, on the frame, against the device's own rate
                # (`frames.py:543`), and a second definition here is how the
                # gateway's 24 kHz gets into a figure about a 16 kHz device.
                "samples_out": _count_or_none(frame.get("samples_out")),
                "played_s": _number_or_none(frame.get("played_s")),
                # BRIEF 662b (body 0.8.31): one per reply; None = no rise seen.
                "first_in_room_ms": _number_or_none(frame.get("first_in_room_ms")),
            },
        )
    if kind == "sensors":
        return Inbound(
            kind,
            {
                "doa_deg": frame.get("doa_deg"),
                "doa_confidence": frame.get("doa_confidence"),
                "battery_pct": frame.get("battery_pct"),
                "battery_charging": frame.get("battery_charging"),
            },
        )
    if kind == "status":
        # Contract 3.10: `unknown` is the default, never `ok`. A body that has
        # not looked must not be read as healthy -- CLAUDE.md's rule about a
        # run that could not do its work, on the wire.
        data = {
            "app_version": frame.get("app_version") or "",
            "uptime_s": _float_or(frame.get("uptime_s"), 0.0),
            "brain_reachable": bool(frame.get("brain_reachable")),
            "camera": _fault(frame.get("camera")),
            "audio": _fault(frame.get("audio")),
            "motion": _fault(frame.get("motion")),
            "reconnects": int(frame.get("reconnects") or 0),
            # 3.10, added 2026-09-14. `None` means the body sent no object at
            # all, which is what a body with no camera does. It is kept
            # distinct from an object reporting zero faults, because those are
            # different statements: "I have no camera" and "my camera is fine".
            "camera_detail": _camera_detail(frame.get("camera_detail")),
            # 3.10, added 2026-09-14 (task 38 D.1). Same shape and same
            # `None`-not-zero rule as `camera_detail`: "I have no motion
            # system" and "my motion system is fine" are different statements.
            "motion_detail": _motion_detail(frame.get("motion_detail")),
            # 3.10, added by brief 536 (body 0.8.20): the three filler-sound
            # scales the body HOLDS (`SfxBanks.scales()`), so the console shows
            # what is true and not what was sent. `None` when absent (a body
            # that predates the field, or one with no audio) or malformed --
            # never defaults, which would read as "the body took 1.0".
            "sfx_levels": _sfx_levels(frame.get("sfx_levels")),
            # BRIEF 655 (body 0.8.30): what only the Pi's `/status` showed.
            # Each None when absent (an older body, or nothing to read it
            # from) or malformed; never defaulted.
            "motor_detail": _motor_detail(frame.get("motor_detail")),
            **{name: _plain_object(frame.get(name)) for name in STATUS_PLAIN_OBJECTS},
        }
        return Inbound(kind, data)
    return None  # 2.2: unknown type, no effect, no reply.


#: BRIEF 639: the bounds a `pose` frame's `measured` is held to at this
#: boundary. Wider than any head can reach (yaw within the body's 160 deg
#: plus the IK's 65, pitch within a hemisphere): they refuse garbage, not a
#: pose. `age_ms` is a duration the body states; a minute is no measurement.
MEASURED_KEYS = frozenset({"yaw_deg", "pitch_deg", "ts", "age_ms"})
MEASURED_MAX_ABS_YAW_DEG = 360.0
MEASURED_MAX_ABS_PITCH_DEG = 180.0
MEASURED_MAX_AGE_MS = 60_000.0
#: Invariant 14's spelling, the schema's `$defs.ts` pattern.
MEASURED_TS_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{3}Z$")


def _finite_number(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    out = float(value)
    return out if math.isfinite(out) else None


def parse_measured(value: Any) -> tuple[dict[str, Any] | None, bool]:
    """Contract 3.5's `measured` (brief 639): `(measured, refused)`.

    THE NEW INPUT'S BOUNDARY. The frame arrives over the body's websocket,
    where there is no status code to answer with, so a refusal is the field
    itself: `None`, and `refused` True for the telemetry to count -- the rest
    of the frame (the sent pose) still lands. Absent or null is no
    measurement and is not a refusal. Refused: anything but an object with
    exactly the four keys; a yaw or pitch that is not a finite number (a
    bool is not one) or is beyond `MEASURED_MAX_ABS_*`; an `age_ms` that is
    not a finite number in [0, `MEASURED_MAX_AGE_MS`]; a `ts` that is not a
    string in invariant 14's spelling (`MEASURED_TS_RE`) or null. The schema
    (`$defs.measured_pose`) refuses the same shapes.
    """
    if value is None:
        return None, False
    if not isinstance(value, dict) or set(value) != MEASURED_KEYS:
        return None, True
    yaw = _finite_number(value.get("yaw_deg"))
    pitch = _finite_number(value.get("pitch_deg"))
    age = _finite_number(value.get("age_ms"))
    ts = value.get("ts")
    if (yaw is None or pitch is None or age is None
            or abs(yaw) > MEASURED_MAX_ABS_YAW_DEG
            or abs(pitch) > MEASURED_MAX_ABS_PITCH_DEG
            or not 0.0 <= age <= MEASURED_MAX_AGE_MS
            or not (ts is None or (isinstance(ts, str) and MEASURED_TS_RE.match(ts)))):
        return None, True
    return {"yaw_deg": yaw, "pitch_deg": pitch, "ts": ts, "age_ms": age}, False


def _float_or(value: Any, default: float) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _int_or(value: Any, default: int = 0) -> int:
    """Contract 3.11's counts. Zero for anything that is not a number.

    `int(frame.get(k) or 0)` -- the spelling the `playback` branch above uses
    -- raises `ValueError` on a non-numeric string and `TypeError` on a list
    or a dict, and a body (or a proxy) that put one there would then take the
    receive loop's exception path instead of writing a row with a zero in it.
    A record is never worth the socket.
    """
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _number_or_none(value: Any) -> float | None:
    """A finite, non-negative number, or `None`. **NEVER a zero default.**

    TASK 135 PART B. `_int_or` and `_float_or` above are right for contract
    3.11's COUNTS, where a missing field and a zero mean the same thing ("no
    underrun of that kind"). They are wrong for the two fields body 0.8.7
    added, because `played_s` answers "what reached the room": `0.0` says
    nothing was audible, which is a measurement, and a body before 0.8.7 (or
    the 0.8.2 rollback) sends no such field at all, which is not. Results 118
    8.5 is the fault in full -- a figure of 0 published beside speech Ryan had
    heard -- and three zeros meaning "not measured" is a recorded fault of
    this repo in its own right.

    A bool is refused because a bool is an `int` in Python and is not a count
    of samples; a negative is refused because the body sends these as deltas
    against the reply's `start_mark` and a negative delta is a broken counter
    rather than a duration; a NaN or an infinity is refused for the same
    reason `_int_or` refuses a list -- a record is never worth the socket, and
    an unreadable answer must not be read as the good one.
    """
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    out = float(value)
    if not math.isfinite(out) or out < 0.0:
        return None
    return out


def _count_or_none(value: Any) -> int | None:
    """`_number_or_none` for a SAMPLE COUNT: an `int`, or `None`.

    Separate from `_number_or_none` only so the row carries `8192` and not
    `8192.0` for a count of samples -- the type a reader of the column will
    aggregate. The refusals are the same and live in one place.
    """
    out = _number_or_none(value)
    return None if out is None else int(out)


def _fault(value: Any) -> str:
    return value if value in FAULT_STATES else "unknown"


def _sfx_levels(value: Any) -> dict[str, float] | None:
    """Contract 3.10's optional `sfx_levels` object, or None. All or nothing:
    a missing, non-numeric or out-of-range scale drops the whole reading,
    because half a balance read as the body's would be a guess."""
    if not isinstance(value, dict):
        return None
    out: dict[str, float] = {}
    for name in SFX_LEVEL_FIELDS:
        got = value.get(name)
        if isinstance(got, bool) or not isinstance(got, (int, float)):
            return None
        number = float(got)
        if not math.isfinite(number) or not SFX_LEVEL_MIN <= number <= SFX_LEVEL_MAX:
            return None
        out[name] = number
    return out


#: BRIEF 655: the status objects passed through as objects (contract 3.10):
#: counts, a switch, the last emotion tag, the eyes' state and colour, the
#: last tone. Nothing is derived from them here; a reader that wants a field
#: types it where it reads it.
STATUS_PLAIN_OBJECTS: tuple[str, ...] = (
    "touch_detail", "emotion_detail", "eyes_detail", "tone_detail")
#: Bounds on a hostile frame: a status object is a few dozen keys at most.
STATUS_OBJECT_MAX_KEYS = 64
#: `body/motion/motors.py:LINE_RE`'s motor names are the daemon's
#: (`hardware_config.yaml`): nine motors on this robot.
MOTOR_MAX = 32
MOTOR_FLAGS_MAX = 8


def _plain_object(value: Any) -> dict[str, Any] | None:
    """An object of at most `STATUS_OBJECT_MAX_KEYS` string keys, or None."""
    if not isinstance(value, dict) or len(value) > STATUS_OBJECT_MAX_KEYS:
        return None
    if not all(isinstance(key, str) for key in value):
        return None
    return dict(value)


def _motor_detail(value: Any) -> dict[str, Any] | None:
    """BRIEF 655: `status.motor_detail`, the daemon's per-motor error flags.

    VALIDATED, not passed through, because soma reads it: `connected` a
    boolean (False means the flags are UNREAD, never "none"), `errors` an
    object of motor name to a list of flag strings. Anything else is None.
    """
    if not isinstance(value, dict):
        return None
    connected = value.get("connected")
    errors = value.get("errors")
    if not isinstance(connected, bool) or not isinstance(errors, dict):
        return None
    if len(errors) > MOTOR_MAX:
        return None
    clean: dict[str, list[str]] = {}
    for motor, flags in errors.items():
        if not isinstance(motor, str) or not motor or not isinstance(flags, list):
            return None
        if len(flags) > MOTOR_FLAGS_MAX or not all(isinstance(f, str) for f in flags):
            return None
        clean[motor[:64]] = [f[:64] for f in flags]
    out: dict[str, Any] = {"connected": connected, "errors": clean}
    for key in ("source", "reports", "lines", "connects", "stream_errors",
                "last_stream_error"):
        if key in value:
            out[key] = value[key]
    return out


def _camera_detail(value: Any) -> dict[str, Any] | None:
    """Contract 3.10's optional camera object, or None.

    A malformed object is read as None rather than as zero faults, for the
    same reason `_fault` falls to `unknown`: the brain must not be able to
    conclude "the camera is fine" from a frame that did not say so. Health
    itself is never derived here -- `camera` is the flag.
    """
    if not isinstance(value, dict):
        return None
    if not all(key in value for key in CAMERA_DETAIL_REQUIRED):
        return None
    faults = value.get("faults")
    if not isinstance(faults, int) or isinstance(faults, bool) or faults < 0:
        return None
    last = value.get("last_fault")
    if last is not None and not isinstance(last, str):
        return None
    out: dict[str, Any] = {"faults": faults, "last_fault": last}
    for key in (
        "branches",
        "unavailable",
        # BRIEF 331. `dead` is "the pipeline would not reach PLAYING, or its
        # bus posted an ERROR" (`body/shell/camera.py:CameraHealth.dead`),
        # which is fatal for the life of the body process. The body has put
        # it on the wire since contract 3.10 and `_motion_detail` keeps its
        # own `dead` two functions down; this loop did not, and 321 declared
        # that an ASYMMETRY rather than a decision. Passed through
        # unvalidated like its two neighbours: `camera` is the health flag
        # and nothing is derived here. ABSENT on a healthy camera, because
        # `CameraHealth.detail` omits the key until something sets it -- a
        # `"dead": None` on every frame would make the field unreadable for
        # the one thing it says.
        "dead",
    ):
        if key in value:
            out[key] = value[key]
    return out


def _motion_detail(value: Any) -> dict[str, Any] | None:
    """Contract 3.10's optional motion object, or None.

    Malformed reads as None, never as zero, for `_camera_detail`'s reason:
    the brain must not be able to conclude "the robot is moving" from a frame
    that did not say so. `motion` is the health flag; nothing is derived here.

    The two send counts are validated as well as required, because the ONE
    thing a reader will do with this object is compare them. An
    `acknowledged` greater than `attempted` is not a healthy robot with an
    odd number in it -- it is a producer that has miscounted, and reading it
    would produce a confident wrong answer about the one question the field
    exists to answer.
    """
    if not isinstance(value, dict):
        return None
    if not all(key in value for key in MOTION_DETAIL_REQUIRED):
        return None
    faults = value.get("faults")
    if not isinstance(faults, int) or isinstance(faults, bool) or faults < 0:
        return None
    last = value.get("last_fault")
    if last is not None and not isinstance(last, str):
        return None
    counts: dict[str, int] = {}
    for key in ("sends_attempted", "sends_acknowledged"):
        count = value.get(key)
        if not isinstance(count, int) or isinstance(count, bool) or count < 0:
            return None
        counts[key] = count
    if counts["sends_acknowledged"] > counts["sends_attempted"]:
        return None
    out: dict[str, Any] = {"faults": faults, "last_fault": last, **counts}
    for key in (
        "poses_committed", "ticks", "tick_hz", "send_hz",
        "slow_sends", "max_send_ms", "stalled", "rt", "dead",
        # CHANGE-LOG 2026-10-06, task 145: the head's angular-speed budget.
        # Optional, and ABSENT rather than zeroed on a body with no budget
        # -- a zero refusal count would read as "looked, found nothing
        # wrong". Magnitudes and reasons only: no commanded goal and no
        # bearing, for the reason `gaze_policy.describe()`'s docstring
        # gives ("a second copy in the ledger is a second place to wipe").
        # Passed through unvalidated like its six neighbours above: `motion`
        # is the health flag and a reader derives nothing from this object.
        "head_speed",
        # BRIEF 655 (body 0.8.30): the frozen-head watch, the send limiter's
        # episodes per kind and body-follow's counters, optional inside this
        # object and passed through as objects for `head_speed`'s reason.
        "head_follow", "send_limiter", "body_follow",
    ):
        if key in value:
            out[key] = value[key]
    for key in ("head_follow", "send_limiter", "body_follow"):
        if key in out and _plain_object(out[key]) is None:
            del out[key]
    return out


__all__ = [
    "ABORT_REASONS",
    "BODY_FRAMES",
    "CONVERGE_ORDER",
    "CAMERA_DETAIL_REQUIRED",
    "DEFAULT_ANTENNAS_PRESENT",
    "DEFAULT_SFX_LEVEL",
    "DEFAULT_VOLUME_LEVEL",
    "FAULT_STATES",
    "Frame",
    "Inbound",
    "LEGACY_ABORT_ALIASES",
    "LEGACY_ABORT_REASONS",
    "LOOK_KINDS",
    "SFX_BANKS",
    "SFX_LEVEL_FIELDS",
    "SFX_LEVEL_MAX",
    "SFX_LEVEL_MIN",
    "SFX_LOOP_BANKS",
    "MOTION_DETAIL_REQUIRED",
    "NON_ROBOT_FRAMES",
    "POSITION_SOURCES",
    "PROTOCOL",
    "RESET_REASONS",
    "ROBOT_FRAMES",
    "SCHEMA_PATH",
    "SPEAKER_END_REASONS",
    "V2_ONLY_ROBOT_FRAMES",
    "VOLUME_MAX",
    "VOLUME_MIN",
    "build_assistant_delta",
    "build_base_state",
    "build_beeps",
    "build_conversation",
    "build_emotion",
    "build_gaze_hold",
    "build_gaze_hold_release",
    "build_gaze_release",
    "build_gaze_target",
    "build_hello",
    "build_look_at",
    "build_mood",
    "build_mute",
    "build_rest",
    "build_run_state",
    "build_session_reset",
    "build_sfx",
    "build_antennas",
    "build_sfx_levels",
    "build_user_message_ack",
    "build_volume",
    "iso_ms",
    "normalise_abort_reason",
    "parse",
    "reaches_robot_socket",
    "schema_available",
    "validate_in",
    "validate_out",
]
