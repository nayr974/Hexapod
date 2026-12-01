"""The sampling as a console setting: the voice reply's (Ryan, 2026-11-30) and,
since brief 721, the three groups of the sampling table by kind of work.

`GET /api/turn/sampling` shows the values IN USE, field by field, with where
each one comes from; `PUT /api/turn/sampling` sets or clears them. The values
are `knobs` rows (store contract rule 3: `knobs` is the one write path for
runtime tuning): the reply's are `brain.turn.sampling.CONSOLE_KNOBS`, each
group's `GROUP_KNOBS[group]`. A PUT writes the rows, reads them back off the
loop, and installs what they hold on the running process -- the reply's on the
engine (`RunEngine.console_sampling`, read at a run's first request), the
groups' on the table module (`sampling.install_groups`, read by every caller
at its request) -- so the next call carries it with no restart and no store
read on the loop. The console's mount installs the stored rows the same way,
so a setting outlives a restart. Perception reads the group rows itself
(`perception/sampling.py`), at its next call.

THE REPLY: the env knobs (`BRAIN_TURN_*`) stay the BOOT DEFAULT. A field the
console has set overrides its env value; `{"<field>": null}` clears it. It
applies to the turn engine's SPEAKING runs only (brief 721: the inner voice's
passes are THINKING).

THE GROUPS (brief 721): `{"thinking": {"temperature": 0.6}}`. A set field is
over the table's default (`sampling.TABLE`); `{"thinking": {"temperature":
null}}` clears it back. The same bounds and the same 400s as the reply.

Callers outside the reply and the three groups (the floor classifier's pinned
greedy, the enrolment extractions' measured 0.7, the calls on the card) are
shown READ-ONLY (`others`).
"""

from __future__ import annotations

import logging
import math
from collections.abc import Mapping
from typing import Any

from ..turn import sampling as smod
from .errors import ConsoleError

log = logging.getLogger("brain.console.turn_sampling")

#: The ledger event every change writes.
LEDGER_EVENT = "turn_sampling"

#: How a reader clears a field back to its default.
CLEAR_WITH = ('PUT /api/turn/sampling {"<field>": null} (the reply) or '
              '{"<group>": {"<field>": null}} (a group)')

#: WHERE THE REPLY'S SETTING APPLIES, in the page's words. BRIEF 721: the
#: reply's setting is SPEAKING alone; the inner voice's passes left it.
APPLIES_TO = ("applies to the spoken reply, its speculative start and the "
              "unprompted lines: the turn engine's SPEAKING runs, where "
              "BRAIN_TURN_* applies. The inner voice's passes are THINKING "
              "(below) and never take it. Takes effect on the next reply.")

#: Each group's reach, in the page's words.
GROUP_WORDS: dict[str, str] = {
    smod.THINKING: ("the inner voice's passes, the reflective faculties (loom, reverie, "
                    "preoccupation, predict, goal_propose, goal_step, relief, replay, "
                    "say), the subconscious, deep_think's salvage"),
    smod.JUDGING: ("judging and filing: the after-reply check, the appraisals, the "
                   "answer judgement, late_context, ask_worth, the intent extraction, "
                   "social.interpret, the taste verdict, the nightly's faculties, the "
                   "gist, the briefing summary, the history fold"),
    smod.DESCRIBING: "the look, the camera's detail, the scene-event description",
}


def knob_paths() -> dict[str, str]:
    """`{knob name: path}`: a reply field's path is the field, a group's is
    `<group>.<field>`. One spelling for the write, the ledger and the knob route."""
    out = {name: field for field, name in smod.CONSOLE_KNOBS.items()}
    for group, names in smod.GROUP_KNOBS.items():
        out.update({name: f"{group}.{field}" for field, name in names.items()})
    return out


def _knob_of(path: str) -> str:
    if "." in path:
        group, field = path.split(".", 1)
        return smod.GROUP_KNOBS[group][field]
    return smod.CONSOLE_KNOBS[path]


def read_rows(store: Any) -> dict[str, Any]:
    """`{knob name: row or None}` for the reply's rows and every group's.
    Synchronous: a caller on the loop runs it on a worker thread."""
    return {name: store.get("knobs", name) for name in knob_paths()}


def install(engine: Any, rows: Mapping[str, Any]) -> dict[str, Any]:
    """Put the rows' set values on the running process, whole: the reply's on
    the engine, the groups' on the table module. Returns the reply's."""
    console = smod.console_from_rows(rows)
    if engine is not None:
        engine.console_sampling = dict(console)
    smod.install_groups(smod.groups_from_rows(rows))
    return console


def env_default(engine: Any) -> smod.TurnSampling:
    base = getattr(engine, "sampling", None)
    return base if isinstance(base, smod.TurnSampling) else smod.TurnSampling()


def _bounds(field: str) -> dict[str, Any]:
    b = smod.CONSOLE_BOUNDS[field]
    return {"type": b["type"], "min": b["min"], "max": b["max"],
            "min_exclusive": b["low_open"], "bounds": smod.bounds_words(field)}


def fields_view(engine: Any, rows: Mapping[str, Any]) -> dict[str, Any]:
    """Each reply field: the value in use, its source, both layers, bounds."""
    console = smod.console_from_rows(rows)
    env = env_default(engine)
    out: dict[str, Any] = {}
    for field, name in smod.CONSOLE_KNOBS.items():
        env_value = getattr(env, field)
        set_value = console.get(field)
        out[field] = {
            "in_use": set_value if set_value is not None else env_value,
            "source": ("console" if set_value is not None
                       else "env" if env_value is not None else "unset"),
            "console": set_value,
            "env_default": env_value,
            "env_knob": smod.KNOBS[field],
            "knob": name,
            **_bounds(field),
        }
    return out


def callers_view() -> list[dict[str, Any]]:
    """Every request site and its kind of work (`sampling.CALLERS`)."""
    return [{"name": c.name, "tier": c.tier, "work": c.work,
             "from": f"{c.module}.{c.function}", "why": c.why}
            for c in smod.CALLERS]


def groups_view(rows: Mapping[str, Any]) -> dict[str, Any]:
    """Each group: its fields (in use, source, default, knob, bounds), what it
    sends, which callers read it, and its reach in words."""
    stored = smod.groups_from_rows(rows)
    out: dict[str, Any] = {}
    for group in smod.GROUPS:
        table = smod.TABLE[group]
        fields: dict[str, Any] = {}
        for field, name in smod.GROUP_KNOBS[group].items():
            set_value = stored.get(group, {}).get(field)
            default = table.get(field)
            fields[field] = {
                "in_use": set_value if set_value is not None else default,
                "source": ("console" if set_value is not None
                           else "table" if default is not None else "unset"),
                "console": set_value,
                "default": default,
                "knob": name,
                **_bounds(field),
            }
        in_use = dict(table)
        in_use.update(stored.get(group, {}))
        out[group] = {
            "fields": fields,
            "in_use": in_use,
            "applies_to": GROUP_WORDS[group],
            "callers": [c.name for c in smod.CALLERS if c.work == group],
        }
    return out


def others() -> list[dict[str, Any]]:
    """The callers neither the reply's setting nor a group moves, read-only:
    PINNED, VALIDATED (measured, kept) and ON_CARD."""
    return [{"name": c.name, "tier": c.tier, "work": c.work,
             "sampling": dict(smod.TABLE[c.work]),
             "from": f"{c.module}.{c.function}", "why": c.why, "settable": False}
            for c in smod.CALLERS
            if c.work in (smod.PINNED, smod.VALIDATED, smod.ON_CARD)]


def describe(engine: Any, rows: Mapping[str, Any]) -> dict[str, Any]:
    in_use = smod.overlay(env_default(engine), smod.console_from_rows(rows))
    return {
        "reply": fields_view(engine, rows),
        "in_use": in_use.as_request_kwargs(),
        "groups": groups_view(rows),
        "live": engine is not None,
        "clear_with": CLEAR_WITH,
        "applies_to": APPLIES_TO,
        "others": others(),
        "callers": callers_view(),
    }


def _refuse(path: str, field: str, value: Any, exc: Exception) -> ConsoleError:
    return ConsoleError(400, str(exc), {
        #: NaN and the infinities are not JSON: the 400 carries their repr.
        "field": path,
        "value": (repr(value) if isinstance(value, float)
                  and not math.isfinite(value) else value),
        **_bounds(field)})


def parse_body(body: Mapping[str, Any]) -> dict[str, Any]:
    """`{path: typed value or None}`, or a 400 naming the field and bounds.
    A reply field's path is the field; a group's is `<group>.<field>`."""
    allowed = {"fields": list(smod.CONSOLE_KNOBS), "groups": list(smod.GROUPS)}
    if not body:
        raise ConsoleError(400, "the body names no field", allowed)
    unknown = sorted(set(body) - set(smod.CONSOLE_KNOBS) - set(smod.GROUPS))
    if unknown:
        raise ConsoleError(400, f"unknown sampling field(s): {', '.join(unknown)}",
                           allowed)
    out: dict[str, Any] = {}
    for key, value in body.items():
        if key in smod.GROUPS:
            if not isinstance(value, Mapping) or not value:
                raise ConsoleError(400, f"{key}: a group takes an object of fields",
                                   allowed)
            bad = sorted(set(value) - set(smod.CONSOLE_KNOBS))
            if bad:
                raise ConsoleError(400, f"unknown {key} field(s): {', '.join(bad)}",
                                   allowed)
            for field, v in value.items():
                try:
                    out[f"{key}.{field}"] = smod.check_console_value(field, v)
                except smod.SamplingValueError as exc:
                    raise _refuse(f"{key}.{field}", field, v, exc) from None
            continue
        try:
            out[key] = smod.check_console_value(key, value)
        except smod.SamplingValueError as exc:
            raise _refuse(key, key, value, exc) from None
    return out


def write(store: Any, rows: Mapping[str, Any], typed: Mapping[str, Any], *,
          writer: str) -> dict[str, dict[str, Any]]:
    """Write each path's row; `{path: {"old", "new"}}` for the ledger."""
    changes: dict[str, dict[str, Any]] = {}
    for path, value in typed.items():
        name = _knob_of(path)
        field = path.split(".", 1)[-1]
        row = rows.get(name)
        old = None if row is None else row.get("value")
        b = smod.CONSOLE_BOUNDS[field]
        payload: dict[str, Any] = {"value": value}
        if row is None:
            #: The first write declares the row. `min`/`max` are the inclusive
            #: halves the store can check; top_p's open zero is the API's.
            if "." in path:
                group = path.split(".", 1)[0]
                default = smod.TABLE[group].get(field)
                description = (f"The {group} group's {field} (brief 721); null is "
                               f"the sampling table's default ({default}).")
            else:
                description = (f"The voice reply's {field}; null is unset "
                               f"(the {smod.KNOBS[field]} env default).")
            payload.update({
                "type": b["type"], "min": b["min"], "max": b["max"],
                "description": description, "restart_required": 0,
            })
        store.set("knobs", name, payload, writer=writer)
        changes[path] = {"old": old, "new": value}
    return changes


def path_view(view: Mapping[str, Any], path: str) -> dict[str, Any]:
    """One path's field view out of `describe`'s result."""
    if "." in path:
        group, field = path.split(".", 1)
        return view["groups"][group]["fields"][field]
    return view["reply"][path]


__all__ = [
    "APPLIES_TO",
    "CLEAR_WITH",
    "GROUP_WORDS",
    "LEDGER_EVENT",
    "callers_view",
    "describe",
    "fields_view",
    "groups_view",
    "install",
    "knob_paths",
    "others",
    "parse_body",
    "path_view",
    "read_rows",
    "write",
]
