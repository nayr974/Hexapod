"""`rest`: the resident's self-doze actuator. Task 43 Part B.3.

Lifted from `RRRobot/brain/reachyd/tools/rest.py` with its name, its two
actions, its effect on `W` and its spoken acknowledgement. The old docstring
states what it is for and the catch it solves, and both still hold here:

    Lets the FAST resident put its BODY to sleep on request ("go take a nap"):
    it acknowledges briefly, then calls this, and the doze takes hold AFTER
    the reply lands. The catch it solves: a run that SPOKE triggers the LATE
    wake-reset in engine._finalize (W->1) -- which would snap the body awake
    the instant "okay, night night" finished. So the tool does NOT touch W
    directly; it ARMS a one-shot doze intent ... Normal wake rules stay: its
    NAME rouses it, room talk stirs (lightens) -- the tool sinks, it does NOT
    lock.

WHAT CHANGED IN THE PORT, and why each.

* **The handshake is an object, not a file.** The old app wrote
  `state/rest_intent.json` because the tool could be executed by a stateless
  MCP subprocess that shared nothing with the engine but the filesystem. This
  brain executes every tool in its own process (`brain/turn/engine.py`,
  `_execute_tool`), so the intent is armed on the same `RestScalar` the gate
  stack ticks -- `gates.RestScalar.request_doze`, consumed by
  `GateStack.on_terminal`. The 120 s TTL came across unchanged, because the
  fault it guards (a run that died between the arm and the terminal) is not a
  property of the transport.
* **It is not `read_only`.** The old app put it in `{openai, mcp}` and
  explicitly "NEVER mcp_ro" (`tools/rest.py:12-13`); `read_only=False` is the
  same statement in this registry's vocabulary, and it is the default, so the
  inner-voice proposer cannot put the robot to sleep.
* **It is wired where the scalar is.** `brain/tools/families.py` is the one
  wiring point for the five families that need only the store and the
  gateway; this one needs the gate stack, which `brain/app.py` builds after
  the registry. So `build` takes the scalar and `brain/app.py` registers the
  family at the line where that object first exists.

**THE ACKNOWLEDGEMENT IS THE MODEL'S, NOT THIS TOOL'S.** The `note` below is
the old app's text and it is a result field -- the thing the model reads back
after the call, not a line the robot speaks. The description tells the model
to acknowledge FIRST and then call, which is what makes the doze land after
the reply: the tool is deliberately not announced (`expected_s` 0.0, no
placeholder), because an armed attribute costs nothing and a placeholder
would put a second line in front of the one the model already said.
"""

from __future__ import annotations

import logging
from collections.abc import Callable, Mapping
from typing import Any

from .registry import Tool

log = logging.getLogger(__name__)

FAMILY = "rest"

#: `tools/rest.py:26-28`: anything else is an error result, not an exception.
ACTIONS = ("doze", "drowsy")

#: `tools/rest.py:40-42`, verbatim but for the dashes (this tree is ASCII).
NOTES = {
    "doze": ("drifting off right after this reply -- your name wakes you, "
             "nearby talk only stirs you"),
    "drowsy": ("easing into a drowse -- half-asleep, your name or activity "
               "brings you back"),
}
#: `tools/rest.py:43`. The robot is told when the doze will not visibly hold,
#: which on this box is `BRAIN_GATE_REST=off` -- and it matters, because the
#: model would otherwise narrate a nap that never happened.
DISABLED_NOTE = " (note: rest is currently disabled, so the doze won't visibly hold)"

#: `tools/rest.py:47-53`, the old description, which is the prompt for this
#: behaviour and is carried whole: it is what tells the model to acknowledge
#: before calling, and that calling it does not wake the robot back up.
#: BRIEF 718 (planning's ruling): and what it is FOR, said true -- his
#: telling it to sleep or his goodnight, never an arrival or mid-exchange
#: (the cut prompt's bench dozed it on 4 arrival wakes of 400); left alone,
#: `gates.RestScalar`'s W decays by itself with no tool.
DESCRIPTION = (
    "Put your BODY to sleep / doze off when asked to nap, rest, or sleep (a body state -- you "
    "keep hearing and thinking). action='doze' drifts you fully to sleep (eyes off, head sinks; "
    "your NAME wakes you, nearby talk only stirs you lighter); action='drowsy' just eases you "
    "half-asleep. Acknowledge briefly FIRST, then call this -- the doze takes hold right after "
    "your reply lands (calling it doesn't wake you back up). It is for when he tells you to sleep, "
    "nap or rest, or says goodnight. Never call it when someone arrives or in the middle of a "
    "conversation. Left alone, your body drowses on its own; this tool is not needed for that."
)

PARAMETERS: dict[str, Any] = {
    "type": "object",
    "properties": {"action": {"type": "string", "enum": list(ACTIONS)}},
    "additionalProperties": False,
}


#: BRIEF 718, PLANNING'S RULING (i): what the refusal says, so the reply goes
#: on with the reason in hand (an error result is a result the loop reads).
REFUSED_ARRIVAL = ("not called: someone has just arrived; greet them and stay awake "
                   "(rest is for when he tells you to sleep or says goodnight)")
REFUSED_MID_EXCHANGE = ("not called: you are in the middle of a conversation and he has "
                        "not told you to sleep; answer him and stay awake")


def refused_because(ctx: Any) -> str:
    """Why `rest` may not arm on this call, or "" when it may.

    BRIEF 718, planning's ruling (i), after the cut prompt's bench put the
    robot to sleep on 4 arrival wakes of 400 and its bisect named no line:

    * an arrival or presence wake (`turn_source` `presence`) never arms it;
    * his turn (`HIS_TURN_SOURCES`) while a conversation is open
      (`social.scene.in_conversation`, the one reader of the scene row) arms
      it only when his words are a goodnight -- `afterthought.is_farewell`,
      the existing reading of one (no new phrase list);
    * every other caller is as before. No context (a direct call, a test) is
      as before.
    """
    if ctx is None:
        return ""
    source = getattr(ctx, "turn_source", None)
    if source == "presence":
        return REFUSED_ARRIVAL
    from ..row_keys import HIS_TURN_SOURCES

    if source not in HIS_TURN_SOURCES:
        return ""
    from ..social import scene as social_scene
    from ..turn.afterthought import is_farewell

    store = getattr(ctx, "store", None)
    if store is None or not social_scene.in_conversation(store):
        return ""
    if is_farewell(getattr(ctx, "turn_text", "") or ""):
        return ""
    return REFUSED_MID_EXCHANGE


def build(rest: Any | Callable[[], Any]) -> list[Tool]:
    """The `rest` family: one tool, over the live `RestScalar`.

    `rest` is either the scalar or a callable returning it, so a caller whose
    scalar is built after its registry (which is `brain/app.py`'s order) can
    pass a late binding rather than reordering start-up.
    """

    def scalar() -> Any:
        return rest() if callable(rest) else rest

    async def _rest(arguments: Mapping[str, Any], ctx: Any) -> dict[str, Any]:
        action = str((arguments or {}).get("action", "doze")).strip().lower()
        if action not in ACTIONS:
            return {"ok": False, "error": f"unknown action {action!r} (use 'doze' or 'drowsy')"}
        why = refused_because(ctx)
        if why:
            log.info("rest tool: refused on run %s (%s)", getattr(ctx, "run_id", "?"), why)
            return {"ok": False, "refused": True, "armed": False, "error": why}
        target = scalar()
        if target is None:
            return {"ok": False, "error": "rest unavailable (no rest scalar)"}
        try:
            variant = target.request_doze(action)
        except Exception as exc:  # noqa: BLE001 - fail-soft, `camera.py:1-11`
            log.warning("rest tool could not arm doze: %s", exc)
            return {"ok": False, "error": f"could not arm doze: {exc}"}
        enabled = bool(getattr(target, "enabled", True))
        note = NOTES[variant] + ("" if enabled else DISABLED_NOTE)
        log.info("rest tool: %s armed by run %s", variant, getattr(ctx, "run_id", "?"))
        return {"ok": True, "action": variant, "armed": True,
                "rest_enabled": enabled, "note": note}

    return [
        Tool(
            name="rest",
            description=DESCRIPTION,
            parameters=PARAMETERS,
            executor=_rest,
            family=FAMILY,
        )
    ]


__all__ = ["ACTIONS", "DESCRIPTION", "DISABLED_NOTE", "FAMILY", "NOTES", "PARAMETERS",
           "REFUSED_ARRIVAL", "REFUSED_MID_EXCHANGE", "build", "refused_because"]
