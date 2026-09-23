"""memory: the model's three writes into the store.

Task 12 Part C.3, `REWRITE-PLAN.md:697` ("Model-facing writes
(`remember_fact`, `mark_moment`, `note_curiosity`) are brain tools calling the
same functions") and `docs/rules/tools.md` section 6 (port notes:
**re-derive** for `remember_fact` and `mark_moment`) and T5.

**`note_curiosity` is designed here, not ported.** `docs/rules/tools.md` T5:
"`note_curiosity` **does not exist** in RRRobot at `fae7481`, under that or
any name ... The nearest thing is `workspace-engines/scripts/curiosity.py`, an
engine with its own CLI, no registered tool." Its schema, its state key and
its payload below are this part's design; everything they can copy from
`remember_fact` they do copy, so the mind's curiosity engine reads one grammar
and not two.

`remember_fact`'s schema is carried whole, because it is the one RRRobot
schema `docs/rules/tools.md` calls "the best one in the file -- typed,
enumerated, no free text into argv": `who` and `fact` required, `kind` from
six values, `provenance` defaulting to `"stated"`, `pin`, and a `valid_until`
of `YYYY-MM-DD`. `mark_moment` carries its two (`moment`, `significance` from
`normal|high`, default `high`).

What each tool writes
---------------------

**Every call appends one `ledger` row.** Payload: `{"event": <tool name>,
"family": "memory", "run_id", "session_id", ...the arguments}`. The row is
picked up by the `ledger_fts` triggers on insert
(`brain/store/schema.sql:262-264`), so what the robot was just told is
findable by recall in the same session -- which is a real improvement on
RRRobot, where `memory_write` appended markdown that was "searchable after the
nightly re-index" (`memory_tools.py:157-159`).

**`remember_fact` and `note_curiosity` also `set` one keyed `state` row.**
`mark_moment` does not: a marked moment is an event, not a fact with a key,
and episodic L1-L3 (`REWRITE-PLAN.md:685`) reads the ledger for exactly that
kind of thing. This is the "a `state` row per fact key" of the brief, applied
where a key exists.

The key grammar, frozen here so 6.4 reads what this writes:

    fact.<who>.<kind>.<slug>          e.g. fact.ryan.pref.likes-his-coffee-black
    curiosity.<slug>                  e.g. curiosity.why-the-hall-light-flickers

`<who>` and `<slug>` are `slug()`: lowercased, every run of non-alphanumerics
becomes one hyphen, trimmed, and -- when the slug would run past 48 characters
-- truncated at a hyphen and given an 8-hex digest of the full text, so two
long facts that share their opening words do not overwrite each other. Two
calls with the *same* text produce the same key on purpose: restating a fact
updates it (`last_seen`, `times`) rather than growing a second row. `ts` is
the row's creation time and `first_seen` in the payload preserves it across
those updates.

`source='memory'`, since migration 0005
---------------------------------------

The brief asked for `source='memory'` and Part C could not write it:
`ledger.source` was CHECK-constrained to five values, `memory` was not one,
and SQLite rejected the row, so the rows went in as `gateway` carrying
`"family": "memory"` -- difference C1 in `docs/results/12-brain-slice-3.md`
Part C. `brain/store/migrations/0005_ledger_sources.sql` rebuilt `ledger` with
a ten-value CHECK (`memory` plus the four 6.4 will need), and
`BRAIN_MEMORY_LEDGER_SOURCE` now defaults to `memory` -- which was the whole
of the change, as recorded. The knob is still the way back for a brain running
against a store that has not yet been migrated.

The label is what makes the row findable: `brain/context/recall.py`'s
`LEDGER_SOURCES` reads `memory` and has never read `gateway`, which is this
process talking to itself. The sentence above about recall finding what the
robot was just told is true from 0005 on, and was not before it.

Threading
---------

Every store call runs on a worker thread. RRRobot's reason, `engine.py:1214-
1218`: "the store write is a synchronous sqlite commit (an fsync) under a
lock, so run it OFF the event loop". `brain.store.Store` is built for it
(`check_same_thread=False` and its own `RLock`).
"""

from __future__ import annotations

import asyncio
import datetime as _dt
import hashlib
import logging
import re
from collections.abc import Mapping, Sequence
from typing import Any

from .config import ToolsConfig
from .registry import Tool

log = logging.getLogger(__name__)

FAMILY = "memory"

WRITER = "brain.tools.memory"

#: `wrappers.py:105-118`, carried whole.
FACT_KINDS = ("life", "trait", "pref", "relation", "state", "event")
DEFAULT_PROVENANCE = "stated"

#: `wrappers.py:120-125`, carried. The default of `high` carries no recorded
#: reason (`docs/rules/tools.md` section 6, last line) and is carried anyway.
SIGNIFICANCES = ("normal", "high")
DEFAULT_SIGNIFICANCE = "high"

#: Designed here. A curiosity is a question the robot wants answered; the
#: three states are the ones `workspace-engines/scripts/curiosity.py` uses.
CURIOSITY_STATUS_OPEN = "open"

#: Long enough to read, short enough to type. Past it the digest keeps two
#: long facts with the same opening words apart.
MAX_SLUG = 48

#: `memory_write` clips its text at 2,000 characters (`memory_tools.py:167`,
#: reason not recorded); carried as the cap on every free-text field here, so
#: a model that pastes a transcript into `fact` cannot fill the store with it.
MAX_TEXT = 2_000

_NOT_SLUG = re.compile(r"[^a-z0-9]+")
_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


class SchemaError(Exception):
    """A validation failure. Always becomes a result, never an exception."""


def slug(text: str, *, limit: int = MAX_SLUG) -> str:
    """Lowercase, hyphenated, bounded, and stable for the same input."""
    flat = _NOT_SLUG.sub("-", (text or "").strip().lower()).strip("-")
    if not flat:
        return "x"
    if len(flat) <= limit:
        return flat
    digest = hashlib.sha256(flat.encode("utf-8")).hexdigest()[:8]
    head = flat[: limit - 9].rstrip("-")
    return f"{head}-{digest}"


def fact_key(who: str, kind: str, fact: str) -> str:
    """`fact.<who>.<kind>.<slug>`. The grammar 6.4 will read."""
    return f"fact.{slug(who, limit=24)}.{kind}.{slug(fact)}"


def curiosity_key(question: str) -> str:
    """`curiosity.<slug>`."""
    return f"curiosity.{slug(question)}"


def _now() -> str:
    """The store's timestamp shape: UTC ISO 8601 with milliseconds."""
    return _dt.datetime.now(_dt.UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def _text(arguments: Mapping[str, Any], name: str, *, required: bool = True) -> str:
    value = arguments.get(name)
    if value is None:
        if required:
            raise SchemaError(f"{name} is required")
        return ""
    if not isinstance(value, str):
        raise SchemaError(f"{name} must be a string, not {type(value).__name__}")
    stripped = value.strip()
    if required and not stripped:
        raise SchemaError(f"{name} is required")
    return stripped[:MAX_TEXT]


def _enum(arguments: Mapping[str, Any], name: str, choices: Sequence[str], default: str) -> str:
    value = arguments.get(name)
    if value is None or value == "":
        return default
    if not isinstance(value, str) or value not in choices:
        raise SchemaError(f"{name} must be one of {', '.join(choices)}")
    return value


def _bool(arguments: Mapping[str, Any], name: str, default: bool = False) -> bool:
    value = arguments.get(name)
    if value is None:
        return default
    if not isinstance(value, bool):
        raise SchemaError(f"{name} must be true or false")
    return value


def _date(arguments: Mapping[str, Any], name: str) -> str | None:
    value = arguments.get(name)
    if value is None or value == "":
        return None
    if not isinstance(value, str) or not _DATE.match(value):
        raise SchemaError(f"{name} must be a date as YYYY-MM-DD")
    try:
        _dt.date.fromisoformat(value)
    except ValueError as exc:
        raise SchemaError(f"{name} is not a real date ({exc})") from exc
    return value


def _unknown(arguments: Mapping[str, Any], allowed: Sequence[str]) -> None:
    """`additionalProperties: false`, enforced rather than merely declared.

    vLLM's tool-call parser does not validate arguments against the schema
    (`bench/12/partB/02-finish-reason-tool-calls-probe.txt` is the extreme
    case: it reported a call to a tool that was never offered), so a field the
    schema forbids arrives here as a plain dict key. Telling the model which
    key it invented is the fastest way for it to fix the call.
    """
    extra = sorted(set(arguments) - set(allowed))
    if extra:
        raise SchemaError(f"unknown field(s): {', '.join(extra)}; allowed: {', '.join(allowed)}")


# --------------------------------------------------------------------------
# the store writes
# --------------------------------------------------------------------------


def _append_ledger(store: Any, source: str, payload: Mapping[str, Any]) -> int:
    return int(store.append("ledger", {"source": source, "json": dict(payload)}, writer=WRITER))


def _upsert_state(store: Any, key: str, payload: dict[str, Any]) -> dict[str, Any]:
    """Write `state[key]`, preserving `first_seen` and counting restatements."""
    existing: Mapping[str, Any] = {}
    try:
        row = store.get("state", key)
    except Exception:  # noqa: BLE001 - a read that fails must not lose the write
        log.warning("state %s could not be read before the write", key, exc_info=True)
        row = None
    if row is not None and isinstance(row.get("json"), Mapping):
        existing = row["json"]
    payload["first_seen"] = existing.get("first_seen") or payload["last_seen"]
    payload["times"] = int(existing.get("times") or 0) + 1
    store.set("state", key, {"json": payload}, writer=WRITER)
    return payload


# --------------------------------------------------------------------------
# the three tools
# --------------------------------------------------------------------------

REMEMBER_DESCRIPTION = (
    "Remember one durable fact about a person -- who they are, what they like, "
    "how they are related to someone, something true of them that will still "
    "be true tomorrow. One fact per call, stated plainly. Not for passing "
    "events (use mark_moment) and not for things you want to find out (use "
    "note_curiosity). It is stored immediately and you can recall it later in "
    "this conversation."
)

REMEMBER_PARAMETERS: Mapping[str, Any] = {
    "type": "object",
    "properties": {
        "who": {"type": "string", "description": "The person the fact is about, e.g. 'ryan'."},
        "fact": {"type": "string", "description": "The fact, one sentence, in your own words."},
        "kind": {
            "type": "string",
            "enum": list(FACT_KINDS),
            "description": (
                "life: biography. trait: how they are. pref: what they like. "
                "relation: who they are to someone. state: true for now. "
                "event: something that happened to them."
            ),
        },
        "provenance": {
            "type": "string",
            "description": "How you know: 'stated' (they said so), 'observed', 'inferred'.",
        },
        "pin": {"type": "boolean", "description": "Keep this one in front of you."},
        "valid_until": {
            "type": "string",
            "description": "YYYY-MM-DD, when the fact stops being true. Omit if it does not.",
        },
    },
    "required": ["who", "fact"],
    "additionalProperties": False,
}

MARK_DESCRIPTION = (
    "Mark this moment as one worth remembering -- something happened that you "
    "want to be able to look back on. One line saying what it was, in your own "
    "words. Not for facts about people (use remember_fact)."
)

MARK_PARAMETERS: Mapping[str, Any] = {
    "type": "object",
    "properties": {
        "moment": {"type": "string", "description": "What happened, one line."},
        "significance": {
            "type": "string",
            "enum": list(SIGNIFICANCES),
            "description": "high for something you would bring up again; normal otherwise.",
        },
    },
    "required": ["moment"],
    "additionalProperties": False,
}

CURIOSITY_DESCRIPTION = (
    "Note a question you actually want the answer to and cannot answer now -- "
    "something you would chase up later, not a rhetorical one. It is kept as "
    "an open question you can come back to."
)

CURIOSITY_PARAMETERS: Mapping[str, Any] = {
    "type": "object",
    "properties": {
        "question": {"type": "string", "description": "The question, as you would ask it."},
        "topic": {
            "type": "string",
            "description": "One or two words for what it is about, e.g. 'roon', 'the hall light'.",
        },
        "why": {"type": "string", "description": "Why you want to know. One line."},
    },
    "required": ["question"],
    "additionalProperties": False,
}


#: TASK 77 PART C. What a memory tool answers a session that is not the
#: robot's own. It is a refusal, not a silent drop: the model called the tool
#: and must be told the call did not land, the same way `enrol_face`'s refusals
#: are told (`brain/turn/engine.py`, "a refused write is a fact").
NOT_MY_SESSION = ("this session is a test harness, not my life -- "
                  "nothing written here becomes a memory")


def build(config: ToolsConfig) -> list[Tool]:
    """The memory family: `remember_fact`, `mark_moment`, `note_curiosity`.

    **TASK 77 PART C: a memory write is scoped to the robot's own sessions.**
    `config.memory_sessions` is the allow-list -- the live conversation and its
    inner voice -- and a call from anything else is REFUSED rather than tagged.

    *Refused, not tagged, and the reason is what tagging would have to
    promise.* A tag is only worth writing if every reader filters on it, and
    these rows have five readers: `ledger_fts` recall
    (`brain/context/recall.py`), `mind/people.py`, `mind/curiosity.py`,
    `mind/residents.py` (which has already re-written two of the bench
    curiosity rows under its own name, so the bench provenance is gone from
    the `state` row entirely) and `mind/episodic.py`. Getting a tag right in
    all five, forever, is five chances to leak; not writing the row is none.
    Nothing legitimate is lost: a bench session exercises the tool's schema,
    its timing and its refusals, and a refusal exercises all three. The
    thirteen rows already in the store stay -- deleting memory is Ryan's call.
    """
    source = config.memory_ledger_source
    #: Empty is "no scope configured": every session may write, which is what
    #: every caller got before this task and what a test that does not care
    #: about sessions wants.
    sessions = tuple(config.memory_sessions or ())

    def _mine(ctx: Any) -> bool:
        return not sessions or str(getattr(ctx, "session_id", "") or "") in sessions

    def _base(ctx: Any, event: str) -> dict[str, Any]:
        return {
            "event": event,
            "family": FAMILY,
            "run_id": ctx.run_id,
            "session_id": ctx.session_id,
        }

    async def remember_fact(arguments: Mapping[str, Any], ctx: Any) -> dict[str, Any]:
        if ctx.store is None:
            return {"ok": False, "error": "memory unavailable (no store)"}
        if not _mine(ctx):
            log.info("remember_fact: refused, session %r is not the robot's "
                     "(task 77 Part C)", getattr(ctx, "session_id", None))
            return {"ok": False, "status": "refused", "error": NOT_MY_SESSION}
        try:
            _unknown(arguments, REMEMBER_PARAMETERS["properties"])
            who = _text(arguments, "who")
            fact = _text(arguments, "fact")
            kind = _enum(arguments, "kind", FACT_KINDS, "state")
            provenance = _text(arguments, "provenance", required=False) or DEFAULT_PROVENANCE
            pin = _bool(arguments, "pin")
            valid_until = _date(arguments, "valid_until")
        except SchemaError as exc:
            return {"ok": False, "error": str(exc)}

        key = fact_key(who, kind, fact)
        now = _now()
        payload = {
            "who": who,
            "fact": fact,
            "kind": kind,
            "provenance": provenance,
            "pin": pin,
            "valid_until": valid_until,
            "run_id": ctx.run_id,
            "session_id": ctx.session_id,
            "last_seen": now,
        }
        entry = dict(_base(ctx, "remember_fact"))
        entry.update({"key": key, **{k: v for k, v in payload.items() if k != "last_seen"}})

        def write() -> dict[str, Any]:
            stored = _upsert_state(ctx.store, key, dict(payload))
            _append_ledger(ctx.store, source, entry)
            return stored

        try:
            stored = await asyncio.to_thread(write)
        except Exception as exc:  # noqa: BLE001 - a refused write is a fact
            log.warning("remember_fact could not write %s", key, exc_info=True)
            return {"ok": False, "error": f"could not remember that: {type(exc).__name__}: {exc}"}
        return {
            "ok": True,
            "key": key,
            "times": stored["times"],
            "note": "stored; you can recall it from here on.",
        }

    async def mark_moment(arguments: Mapping[str, Any], ctx: Any) -> dict[str, Any]:
        if ctx.store is None:
            return {"ok": False, "error": "memory unavailable (no store)"}
        if not _mine(ctx):
            log.info("mark_moment: refused, session %r is not the robot's "
                     "(task 77 Part C)", getattr(ctx, "session_id", None))
            return {"ok": False, "status": "refused", "error": NOT_MY_SESSION}
        try:
            _unknown(arguments, MARK_PARAMETERS["properties"])
            moment = _text(arguments, "moment")
            significance = _enum(
                arguments, "significance", SIGNIFICANCES, DEFAULT_SIGNIFICANCE
            )
        except SchemaError as exc:
            return {"ok": False, "error": str(exc)}

        entry = dict(_base(ctx, "mark_moment"))
        entry.update({"moment": moment, "significance": significance, "at": _now()})
        try:
            row_id = await asyncio.to_thread(_append_ledger, ctx.store, source, entry)
        except Exception as exc:  # noqa: BLE001
            log.warning("mark_moment could not write", exc_info=True)
            return {"ok": False, "error": f"could not mark that: {type(exc).__name__}: {exc}"}
        return {"ok": True, "ledger_id": row_id, "significance": significance, "note": "marked."}

    async def note_curiosity(arguments: Mapping[str, Any], ctx: Any) -> dict[str, Any]:
        if ctx.store is None:
            return {"ok": False, "error": "memory unavailable (no store)"}
        if not _mine(ctx):
            log.info("note_curiosity: refused, session %r is not the robot's "
                     "(task 77 Part C)", getattr(ctx, "session_id", None))
            return {"ok": False, "status": "refused", "error": NOT_MY_SESSION}
        try:
            _unknown(arguments, CURIOSITY_PARAMETERS["properties"])
            question = _text(arguments, "question")
            topic = _text(arguments, "topic", required=False)
            why = _text(arguments, "why", required=False)
        except SchemaError as exc:
            return {"ok": False, "error": str(exc)}

        key = curiosity_key(question)
        now = _now()
        payload = {
            "question": question,
            "topic": topic,
            "why": why,
            "status": CURIOSITY_STATUS_OPEN,
            "run_id": ctx.run_id,
            "session_id": ctx.session_id,
            "last_seen": now,
        }
        entry = dict(_base(ctx, "note_curiosity"))
        entry.update({"key": key, **{k: v for k, v in payload.items() if k != "last_seen"}})

        def write() -> dict[str, Any]:
            stored = _upsert_state(ctx.store, key, dict(payload))
            _append_ledger(ctx.store, source, entry)
            return stored

        try:
            stored = await asyncio.to_thread(write)
        except Exception as exc:  # noqa: BLE001
            log.warning("note_curiosity could not write %s", key, exc_info=True)
            return {"ok": False, "error": f"could not note that: {type(exc).__name__}: {exc}"}
        return {
            "ok": True,
            "key": key,
            "status": CURIOSITY_STATUS_OPEN,
            "times": stored["times"],
            "note": "noted as an open question.",
        }

    # 5 s each: a keyed `set` plus an `append` is two single-statement commits
    # on local NVMe. The budget is a backstop against a locked database, not a
    # working allowance.
    #
    # **And `expected_s` stays at its 0.0 default, so none of the three is
    # announced** (task 12, closing addition 3). `prompts/TOOLS.md` says so in
    # the same words -- "Skip it for the instant ones (`remember_fact`,
    # `mark_moment`, `note_curiosity`)" -- and it is the whole reason the
    # announce rule is a threshold on a measured cost rather than "every tool
    # gets a line": a robot that says "one moment" before filing a fact the
    # person just told it is narrating its own bookkeeping.
    return [
        Tool(
            name="remember_fact",
            description=REMEMBER_DESCRIPTION,
            parameters=REMEMBER_PARAMETERS,
            executor=remember_fact,
            timeout_s=5.0,
            family=FAMILY,
            read_only=False,
        ),
        Tool(
            name="mark_moment",
            description=MARK_DESCRIPTION,
            parameters=MARK_PARAMETERS,
            executor=mark_moment,
            timeout_s=5.0,
            family=FAMILY,
            read_only=False,
        ),
        Tool(
            name="note_curiosity",
            description=CURIOSITY_DESCRIPTION,
            parameters=CURIOSITY_PARAMETERS,
            executor=note_curiosity,
            timeout_s=5.0,
            family=FAMILY,
            read_only=False,
        ),
    ]
