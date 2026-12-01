"""The voice reply's sampling as a console setting (Ryan, 2026-11-30).

`GET /api/turn/sampling` shows the values IN USE, field by field, with where
each one comes from; `PUT /api/turn/sampling` sets or clears them. The values
are the `knobs` rows `brain.turn.sampling.CONSOLE_KNOBS` names (store contract
rule 3: `knobs` is the one write path for runtime tuning). A PUT writes the
rows, reads them back off the loop, and installs what they hold on the running
engine (`RunEngine.console_sampling`), which the next reply's first request
reads (`RunEngine._sampling_for`): no restart. The console's mount installs
the stored rows the same way, so a setting outlives a restart.

The env knobs (`BRAIN_TURN_*`) stay the BOOT DEFAULT. A field the console has
set overrides its env value; `{"<field>": null}` clears it, and the env value
(or nothing, when the env sets none) is what the next reply sends.

It applies wherever `BRAIN_TURN_*` applied before it: every run of the turn
engine, which is the spoken reply AND the inner voice's passes (`APPLIES_TO`
says so on the page). Every other caller sends its own sampling and is shown
READ-ONLY (`others`).
"""

from __future__ import annotations

import importlib
import logging
import math
from collections.abc import Mapping
from typing import Any

from ..turn import sampling as smod
from .errors import ConsoleError

log = logging.getLogger("brain.console.turn_sampling")

#: The ledger event every change writes.
LEDGER_EVENT = "turn_sampling"

#: How a reader clears a field back to the env default.
CLEAR_WITH = 'PUT /api/turn/sampling {"<field>": null}'

#: WHERE THE SETTING APPLIES, in the page's words: every run of the turn
#: engine, which is where `BRAIN_TURN_*` applied before it.
APPLIES_TO = ("applies to the spoken reply AND the inner voice's passes (and the "
              "reply's speculative start and the unprompted lines): every run of "
              "the turn engine, which is where BRAIN_TURN_* applies. Takes "
              "effect on the next reply.")

#: THE OTHER CALLERS, read-only: `(name, tier, module, attribute, fallback,
#: note)`. A module constant is read off the module so the page cannot drift
#: from the code; a caller that writes a literal names its file, and `None`
#: is "sends no temperature: the checkpoint's generation_config (1.0)".
OTHER_CALLERS: tuple[tuple[str, str, str, str | None, float | None, str], ...] = (
    ("look", "a", "brain.mind_loop.look", "TEMPERATURE", None, ""),
    ("taste verdict", "a", "brain.mind_loop.taste_verdict", None, 0.0,
     "literal in taste_verdict.py"),
    ("mood appraiser", "a", "brain.mind_loop.appraise", "TEMPERATURE", None, ""),
    ("enrolment wake", "a", "brain.turn.enrolment_wake", "TEMPERATURE", None, ""),
    ("camera describe", "a", "brain.tools.camera", None, None, "sends none"),
    ("nightly jobs", "a", "brain.scheduler.nightly", None, None, "sends none"),
    ("deep_think", "a", "brain.tools.deep_think", None, None,
     "sends none; its second request thinks"),
    ("subconscious (minute gist)", "b", "brain.mind_loop.subconscious", "TEMPERATURE",
     None, ""),
    ("ask worth", "b", "brain.mind_loop.ask_worth", "TEMPERATURE", None, ""),
    ("curiosity answers", "b", "brain.mind_loop.curiosity_answers", "TEMPERATURE",
     None, ""),
    ("exchange appraisal", "b", "brain.mind_loop.exchange_appraisal", "TEMPERATURE",
     None, ""),
    ("afterthought", "b", "brain.turn.afterthought", "TEMPERATURE", None, ""),
    ("early lookup judgement", "b", "brain.turn.late_context", "TEMPERATURE", None, ""),
    ("floor classifier", "b", "brain.turn.gates", None, 0.0, "literal in gates.py"),
    ("reflective faculties", "b", "brain.mind_loop.reflective", None, 0.0,
     "literal in reflective.py"),
    ("social interpret", "b", "brain.social.l4", None, None, "sends none"),
)


def read_rows(store: Any) -> dict[str, Any]:
    """`{knob name: row or None}` for the four rows. Synchronous: a caller on
    the loop runs it on a worker thread."""
    return {name: store.get("knobs", name) for name in smod.CONSOLE_KNOBS.values()}


def install(engine: Any, rows: Mapping[str, Any]) -> dict[str, Any]:
    """Put the rows' set values on the running engine, whole. Returns them."""
    console = smod.console_from_rows(rows)
    if engine is not None:
        engine.console_sampling = dict(console)
    return console


def env_default(engine: Any) -> smod.TurnSampling:
    base = getattr(engine, "sampling", None)
    return base if isinstance(base, smod.TurnSampling) else smod.TurnSampling()


def fields_view(engine: Any, rows: Mapping[str, Any]) -> dict[str, Any]:
    """Each console field: the value in use, its source, both layers, bounds."""
    console = smod.console_from_rows(rows)
    env = env_default(engine)
    out: dict[str, Any] = {}
    for field, name in smod.CONSOLE_KNOBS.items():
        env_value = getattr(env, field)
        set_value = console.get(field)
        b = smod.CONSOLE_BOUNDS[field]
        out[field] = {
            "in_use": set_value if set_value is not None else env_value,
            "source": ("console" if set_value is not None
                       else "env" if env_value is not None else "unset"),
            "console": set_value,
            "env_default": env_value,
            "env_knob": smod.KNOBS[field],
            "knob": name,
            "type": b["type"],
            "min": b["min"],
            "max": b["max"],
            "min_exclusive": b["low_open"],
            "bounds": smod.bounds_words(field),
        }
    return out


def others() -> list[dict[str, Any]]:
    """The sampling this setting does NOT move, read-only."""
    rows: list[dict[str, Any]] = []
    for name, tier, path, attr, fallback, note in OTHER_CALLERS:
        value = fallback
        if attr is not None:
            try:
                value = getattr(importlib.import_module(path), attr)
            except Exception:  # noqa: BLE001 - a page never fails on one caller
                log.debug("turn sampling: %s.%s did not read", path, attr, exc_info=True)
                continue
        rows.append({
            "name": name, "tier": tier,
            "sampling": {} if value is None else {"temperature": value},
            "from": f"{path}.{attr}" if attr else f"{path} ({note})",
            "settable": False,
        })
    return rows


def describe(engine: Any, rows: Mapping[str, Any]) -> dict[str, Any]:
    in_use = smod.overlay(env_default(engine), smod.console_from_rows(rows))
    return {
        "reply": fields_view(engine, rows),
        "in_use": in_use.as_request_kwargs(),
        "live": engine is not None,
        "clear_with": CLEAR_WITH,
        "applies_to": APPLIES_TO,
        "others": others(),
    }


def parse_body(body: Mapping[str, Any]) -> dict[str, Any]:
    """`{field: typed value or None}`, or a 400 naming the field and bounds."""
    if not body:
        raise ConsoleError(400, "the body names no field",
                           {"fields": list(smod.CONSOLE_KNOBS)})
    unknown = sorted(set(body) - set(smod.CONSOLE_KNOBS))
    if unknown:
        raise ConsoleError(400, f"unknown sampling field(s): {', '.join(unknown)}",
                           {"fields": list(smod.CONSOLE_KNOBS)})
    out: dict[str, Any] = {}
    for field, value in body.items():
        try:
            out[field] = smod.check_console_value(field, value)
        except smod.SamplingValueError as exc:
            b = smod.CONSOLE_BOUNDS[field]
            raise ConsoleError(400, str(exc), {
                #: NaN and the infinities are not JSON: the 400 carries their repr.
                "field": field,
                "value": (repr(value) if isinstance(value, float)
                          and not math.isfinite(value) else value),
                "type": b["type"], "min": b["min"],
                "max": b["max"], "min_exclusive": b["low_open"],
                "bounds": smod.bounds_words(field)}) from None
    return out


def write(store: Any, rows: Mapping[str, Any], typed: Mapping[str, Any], *,
          writer: str) -> dict[str, dict[str, Any]]:
    """Write each field's row; `{field: {"old", "new"}}` for the ledger."""
    changes: dict[str, dict[str, Any]] = {}
    for field, value in typed.items():
        name = smod.CONSOLE_KNOBS[field]
        row = rows.get(name)
        old = None if row is None else row.get("value")
        b = smod.CONSOLE_BOUNDS[field]
        payload: dict[str, Any] = {"value": value}
        if row is None:
            #: The first write declares the row. `min`/`max` are the inclusive
            #: halves the store can check; top_p's open zero is the API's.
            payload.update({
                "type": b["type"], "min": b["min"], "max": b["max"],
                "description": (f"The voice reply's {field}; null is unset "
                                f"(the {smod.KNOBS[field]} env default)."),
                "restart_required": 0,
            })
        store.set("knobs", name, payload, writer=writer)
        changes[field] = {"old": old, "new": value}
    return changes


__all__ = [
    "CLEAR_WITH",
    "LEDGER_EVENT",
    "APPLIES_TO",
    "OTHER_CALLERS",
    "describe",
    "fields_view",
    "install",
    "others",
    "parse_body",
    "read_rows",
    "write",
]
