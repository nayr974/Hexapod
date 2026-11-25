"""Every frame of body protocol v1, built in one place, and the schema check.

`docs/contracts/body-protocol-v1.md` section 4 lists twelve frames the brain
sends and four the body sends. The builders below emit exactly the fields each
frame's `x-emitter-required` list in `body-protocol-v1.schema.json` names --
"the fields the brain always sets" -- so a frame that leaves this module is
already conformant before the validator sees it.

`inner_voice` and `iv_proposal` have no builder on purpose: contract 4.13,
"A reimplementation of the brain must keep them off the robot socket."

The validator is the second half. `validate_out` / `validate_in` check a frame
against the frozen schema and are wired at the socket boundary in debug mode
only (`BRAIN_DEBUG_FRAMES=1`), because `jsonschema` is a dev dependency, not a
runtime one: `schema_available()` says whether the check can run at all, and a
brain started in debug on a machine without it logs and carries on unchecked.
"""

from __future__ import annotations

import functools
import json
import logging
import pathlib
from typing import Any

log = logging.getLogger(__name__)

Frame = dict[str, Any]

#: The frozen schema, read from the contracts directory at first use.
SCHEMA_PATH = (
    pathlib.Path(__file__).resolve().parents[4]
    / "docs"
    / "contracts"
    / "body-protocol-v1.schema.json"
)

#: Contract 2.1: the connect-time converge push, in this order.
CONVERGE_ORDER = ("mood", "mute", "beeps", "rest")

#: `prosody.py:29`: `state/mood.json` older than this is not pushed.
MOOD_FRESH_S = 35 * 60


# --------------------------------------------------------------- brain to body


def user_message_ack(client_msg_id: str | None, run_id: str | None) -> Frame:
    """Contract 4.1. `run_id` is null exactly when a gate dropped the turn."""
    return {"type": "user_message_ack", "client_msg_id": client_msg_id, "run_id": run_id}


def user_message(
    *,
    run_id: str,
    text: str,
    speaker: str | None,
    label: str | None,
    seq: int | None,
    via: str | None,
    trigger: str,
    client_msg_id: str | None,
) -> Frame:
    """Contract 4.2. Sent only when the turn text is non-empty."""
    return {
        "type": "user_message",
        "run_id": run_id,
        "text": text,
        "speaker": speaker,
        "label": label,
        "seq": seq,
        "via": via,
        "trigger": trigger,
        "client_msg_id": client_msg_id,
    }


def assistant_delta(run_id: str, seq: int, text: str) -> Frame:
    """Contract 4.3. The increment only, never cumulative."""
    return {"type": "assistant_delta", "run_id": run_id, "seq": seq, "text": text}


def tool_call(run_id: str, name: str, args: str) -> Frame:
    """Contract 4.4. `args` is a one-line preview string, not JSON."""
    return {"type": "tool_call", "run_id": run_id, "name": name, "args": args}


def run_state(run_id: str, state: str, reason: str = "") -> Frame:
    """Contract 4.5. The one terminal frame of a run."""
    return {"type": "run_state", "run_id": run_id, "state": state, "reason": reason}


def mood(dominant: str | None, intensity: float, valence: float, arousal: float) -> Frame:
    """Contract 4.6. Three decimals, as `prosody.py:80-81` rounds them."""
    return {
        "type": "mood",
        "dominant": dominant,
        "intensity": round(float(intensity), 3),
        "valence": round(float(valence), 3),
        "arousal": round(float(arousal), 3),
    }


def mute(muted: bool) -> Frame:
    """Contract 4.7."""
    return {"type": "mute", "muted": bool(muted)}


def beeps(enabled: bool) -> Frame:
    """Contract 4.8."""
    return {"type": "beeps", "enabled": bool(enabled)}


def rest(depth: float, resting: bool, event: str | None = None, reason: str = "",
         *, sleep: float | None = None) -> Frame:
    """Contract 4.9. Two decimals (`rest.py:228`); `event` null on connect.

    BRIEF 637: `sleep`, how far under the resting line (`RestScalar.
    sleep_depth`, 0 when not resting), rides the scalar's frames so the body can show a doze
    rather than the full sleep pose, and rouse slowly from deep sleep. Absent
    when None (the connect push, a brain before 637): the body then shows the
    full pose, as it always did."""
    out: Frame = {
        "type": "rest",
        "depth": round(float(depth), 2),
        "resting": bool(resting),
        "event": event,
        "reason": reason,
    }
    if sleep is not None:
        out["sleep"] = round(max(0.0, min(1.0, float(sleep))), 2)
    return out


def speaker_relabel(speaker: str, label: str, seq_floor: int) -> Frame:
    """Contract 4.10, broadcast after a `chat.bind` vote is persisted."""
    return {
        "type": "speaker_relabel",
        "speaker": speaker,
        "label": label,
        "seq_floor": int(seq_floor),
    }


def session_reset() -> Frame:
    """Contract 4.11. Not sent by the 04:00 boundary (ambiguity 1)."""
    return {"type": "session_reset"}


def wake(kind: str = "proactive", source: str = "") -> Frame:
    """Contract 4.12."""
    return {"type": "wake", "kind": kind, "source": source}


# --------------------------------------------------------------- the validator


@functools.lru_cache(maxsize=1)
def _schema(schema_path: pathlib.Path = SCHEMA_PATH) -> dict[str, Any] | None:
    try:
        return json.loads(schema_path.read_text(encoding="utf-8"))
    except OSError:
        log.warning("body protocol schema not found at %s; frame checking is off", schema_path)
        return None


@functools.lru_cache(maxsize=4)
def _validators(schema_path: pathlib.Path = SCHEMA_PATH) -> tuple[Any, Any] | None:
    """(root validator, per-type $defs) or None when checking is impossible.

    TASK 38 PART B: the path is a parameter and the cache is per path. The
    socket carries two contracts at once during Phase 5 -- the v1 frames the
    deployed app still reads and the v2 frames `brain/body/v2.py` builds
    (`hello`, `look_at`) -- and a `hello` checked against the v1 schema fails
    its root `oneOf`, which in debug mode would raise inside `send_out` and
    stop the client's pump. One checker, two frozen documents, chosen by the
    caller: `brain/body/v2.py` passes the v2 path, everything else takes the
    default and behaves exactly as it did before.
    """
    schema = _schema(schema_path)
    if schema is None:
        return None
    try:
        import jsonschema
    except ImportError:
        log.warning(
            "BRAIN_DEBUG_FRAMES is on but jsonschema is not installed "
            "(it is a dev dependency); frames go out unchecked"
        )
        return None
    return jsonschema.Draft202012Validator(schema), schema.get("$defs", {})


def schema_available(schema_path: pathlib.Path = SCHEMA_PATH) -> bool:
    """True when `validate_out` can actually check anything."""
    return _validators(schema_path) is not None


class FrameSchemaError(ValueError):
    """A frame that does not match `body-protocol-v1.schema.json`."""


def validate(
    frame: Frame, *, direction: str, schema_path: pathlib.Path = SCHEMA_PATH
) -> None:
    """Check one frame against `schema_path`. Raises `FrameSchemaError`.

    The public entry point `brain/body/v2.py` uses for the v2 document; the
    two thin wrappers below keep v1's call sites unchanged.
    """
    pair = _validators(schema_path)
    if pair is None:
        return
    import jsonschema

    root, defs = pair
    errors = sorted(root.iter_errors(frame), key=lambda e: list(e.absolute_path))
    if errors:
        raise FrameSchemaError(
            f"{direction} frame {frame.get('type')!r} fails the protocol schema: "
            f"{errors[0].message}"
        )
    # The root `oneOf` only proves the frame matched *a* branch. The per-type
    # `$defs` entry is the strong statement, and the emitter list is stronger
    # still: "the fields the brain always sets" (schema description).
    per_type = defs.get(str(frame.get("type")))
    if per_type is None:
        return
    # `$defs` travels with the per-type document so the `$ref`s inside it
    # (`#/$defs/run_id`, `#/$defs/mood_tag`) still resolve.
    jsonschema.Draft202012Validator({**per_type, "$defs": defs}).validate(frame)
    if direction == "out":
        missing = [f for f in per_type.get("x-emitter-required", ()) if f not in frame]
        if missing:
            raise FrameSchemaError(
                f"out frame {frame.get('type')!r} is missing emitter-required "
                f"field(s) {missing}"
            )


def validate_out(frame: Frame) -> None:
    """Check a brain-to-body frame against v1. Raises `FrameSchemaError`."""
    validate(frame, direction="out")


def validate_in(frame: Frame) -> None:
    """Check a body-to-brain frame against v1. Raises `FrameSchemaError`."""
    validate(frame, direction="in")
