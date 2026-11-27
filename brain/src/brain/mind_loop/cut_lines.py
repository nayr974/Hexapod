"""BRIEF 654: what a cut-off thought and a denial already left in the store.

Two faults reached him on 2026-11-26 and both left records behind:

1. A TRUNCATED LINE BECAME A QUESTION. Inner-life pass r574dbf1f152d's output
   ended at its token bound inside `WONDER Whether the recall tool's`, and the
   half line was minted as `curiosity.whether-the-recall-tool-s`. The pass no
   longer applies the line its output ended inside (`deliver.was_cut`,
   `InnerLife._pass`); this finds the curiosity records already minted from
   such a line and RETRACTS them by the curiosity's own retirement
   (`curiosity.retire`: stamped `retracted_by` this pass's ledger row, an open
   one archived as `retracted`; never deleted), which takes their findings out
   of recall and their agenda items off the agenda (`agenda.load`).

   HOW A CUT IS KNOWN, here as in the pass: a `reachy-iv` run whose terminal
   `completion_tokens` is at or over the engine's `max_tokens` stopped on its
   bound, and the line its output ended inside is the last non-blank line of
   its assistant turn. A record was MINTED from that line when it is the
   curiosity that line's words key to (`tools.memory.curiosity_key`, the key
   the pass writes a WONDER or a new IDEA topic under), its question is that
   line's words, and it was first seen no later than the run's end and not
   before its start's hour (a row born earlier was re-armed, not minted).
   A cut DETAIL, NOTE, REFLECT or REMEMBER left a finding or a moment, not a
   record; there is no route that retracts one alone, so they are counted on
   this pass's row and left.

2. HIS DENIAL WAS STORED AS HIS ANSWER. "I don't know what you're talking
   about" resolved the curiosity as answered and wrote a `fact.*` row as his
   words. Each curiosity resolved by his turn (`resolve_via: asked`, its
   source `turn:<id>`) whose answer is a denial (`cooling.declined`) is
   re-closed as not his to answer (`curiosity.decline`), and the one fact
   that resolve wrote for it (`people.told_fact`'s key, its `curiosity` and
   `told_in` checked) is withdrawn by the single-fact route
   (`tools.memory._withdraw`, `forget_fact`'s own: marked `retracted`, its
   person's copy archived, unfiled from its pages; decision 205).

ONCE, AT THE BRAIN'S START (`BrainApp` beside 638's sweep), on a worker
thread; `STATE`'s `done` stops it for good. Decision 220: no switch.
"""

from __future__ import annotations

import asyncio
import contextvars
import logging
import time
from collections.abc import Mapping
from typing import Any

from mind.common import append_ledger, epoch, iso, read_state, write_state

from . import deliver

log = logging.getLogger("brain.mind_loop.cut_lines")

WRITER = "brain.mind_loop"
STATE = "mind.cut_lines"
LEDGER_SOURCE = "memory"
EVENT = "inner_life.cut_retracted"
SWEEP_EVENT = "inner_life.cut_sweep"
RETRACT_WHY = "minted from a line its pass's output was cut off inside"
DENIAL_WHY = "his denial was stored as his answer (brief 654)"
SESSION = deliver.PROPOSER_SESSION
#: A minted row is first seen inside its run: no earlier than this before
#: the run's first row (a pass waits out a reply before it is admitted).
BORN_BEFORE_S = 3600.0
BORN_AFTER_S = 60.0
#: The kinds whose cut line writes a curiosity record.
RECORD_KINDS = ("WONDER", "IDEA")


def _turn_text(store: Any, run_id: str) -> str:
    rows = store.query("turns", where={"run_id": run_id, "role": "assistant"},
                       order="id desc", limit=1)
    return str((rows[0] if rows else {}).get("text") or "")


def _first_ts(store: Any, run_id: str) -> float | None:
    rows = store.query("runs", where={"run_id": run_id}, order="id asc", limit=1)
    return epoch((rows[0] if rows else {}).get("ts"))


def cut_lines(store: Any, *, bound: int) -> list[dict[str, Any]]:
    """Every `reachy-iv` run its token bound stopped, with the line its output
    ended inside: `{run_id, start, end, line, kind, effect}` (`effect` the
    parsed line, or None for a line of no kind). Read-only."""
    rows = store.query("runs", where={"session_id": SESSION, "state": "FINAL",
                                      "completion_tokens": {">=": int(bound)}},
                       order="id asc")
    out = []
    for run in rows:
        run_id = str(run.get("run_id") or "")
        if not run_id or not deliver.was_cut(run.get("completion_tokens"), bound):
            continue
        line = deliver.cut_line(_turn_text(store, run_id))
        if not line:
            continue
        m = deliver.INNER_LIFE_RE.match(line)
        kind = m.group(1) if m else ""
        effect = deliver.parse_self_effect(kind, m.group(2).strip()) if m else None
        out.append({"run_id": run_id, "start": _first_ts(store, run_id),
                    "end": epoch(run.get("ts")), "line": line, "kind": kind,
                    "effect": effect})
    return out


def minted(store: Any, cut: Mapping[str, Any]) -> str:
    """The curiosity record a cut WONDER or IDEA line minted, or ""."""
    from ..tools.memory import curiosity_key

    effect = cut.get("effect")
    if cut.get("kind") not in RECORD_KINDS or not isinstance(effect, Mapping):
        return ""
    words = str(effect.get("text") or "")[:500].strip()
    if not words:
        return ""
    key = curiosity_key(words)
    got = store.get("state", key)
    row = got.get("json") if isinstance(got, Mapping) else None
    if not isinstance(row, Mapping) or str(row.get("question") or "").strip() != words:
        return ""
    born = epoch(row.get("first_seen"))
    start, end = cut.get("start"), cut.get("end")
    if born is None or start is None or end is None:
        return ""
    if not (float(start) - BORN_BEFORE_S <= born <= float(end) + BORN_AFTER_S):
        return ""
    return key


def would_retract(store: Any, *, bound: int) -> dict[str, Any]:
    """The sweep's reading, written nowhere: the records it would retract
    and the cut lines it counts and leaves, by kind."""
    keys: list[str] = []
    left: dict[str, int] = {}
    for cut in cut_lines(store, bound=bound):
        key = minted(store, cut)
        if key:
            got = store.get("state", key)
            row = got.get("json") if isinstance(got, Mapping) else {}
            if key not in keys and (row or {}).get("retracted_by") is None:
                keys.append(key)
        elif cut.get("kind"):
            left[str(cut["kind"])] = left.get(str(cut["kind"]), 0) + 1
    return {"retract": keys, "left": left}


def denials(store: Any) -> list[tuple[str, dict[str, Any]]]:
    """Curiosities resolved by his turn whose answer was a denial. Read-only."""
    from mind.residents import read_resolved_curiosities

    from mind import cooling, curiosity

    out = []
    for key, row in read_resolved_curiosities(store):
        if not isinstance(row, Mapping) or curiosity.declined_by_him(row):
            continue
        if str(row.get("resolve_via") or "") != curiosity.ROUTE_ASKED:
            continue
        source = str(row.get("resolved_source") or "")
        if not source.startswith(curiosity.TOLD_SOURCE_PREFIX):
            continue
        if cooling.declined(row.get("answer")):
            out.append((str(key), dict(row)))
    return out


def told_key(row: Mapping[str, Any]) -> str:
    """The `fact.*` key `people.told_fact` wrote for this row's answer."""
    from mind.common import truncate

    from mind import people

    words = truncate(" ".join(str(row.get("answer") or "").split()), 400)
    question = truncate(" ".join(str(row.get("question") or "").split()), 200)
    text = f'Asked "{question}", he said: "{words}"' if question else words
    return people.fact_key(people.told_about(row), people.TOLD_KIND, text)


def repair_denial(store: Any, key: str, row: Mapping[str, Any], *, now: float) -> str:
    """Re-close one and withdraw its told fact. Returns the fact withdrawn, or ""."""
    from mind.people import FACT_WITHDRAWN

    from mind import curiosity

    from ..tools.memory import FACT_RETRACTED, FACT_RETRACTED_EVENT, FAMILY, _withdraw

    source = str(row.get("resolved_source") or "")
    turn = int(source[len(curiosity.TOLD_SOURCE_PREFIX):] or 0) \
        if source[len(curiosity.TOLD_SOURCE_PREFIX):].isdigit() else 0
    curiosity.decline(store, key, turn_id=turn, now=now)
    fact = told_key(row)
    got = store.get("state", fact)
    body = got.get("json") if isinstance(got, Mapping) else None
    if not isinstance(body, Mapping) or str(body.get("curiosity") or "") != key \
            or str(body.get("told_in") or "") != source \
            or str(body.get("status") or "") in FACT_WITHDRAWN:
        return ""
    _withdraw(store, FAMILY, fact, {"event": FACT_RETRACTED_EVENT, "family": FAMILY,
                                    "run_id": None, "session_id": None},
              status=FACT_RETRACTED, why=DENIAL_WHY)
    return fact


def sweep(store: Any, *, bound: int, now: float | None = None) -> dict[str, Any]:
    """The one pass. Does nothing once `done`. Never raises."""
    from mind import curiosity

    now = time.time() if now is None else now
    try:
        state = read_state(store, STATE) or {}
        if state.get("done"):
            return dict(state)
        fixed = []
        for key, row in denials(store):
            fact = repair_denial(store, key, row, now=now)
            fixed.append({"key": key, "fact": fact})
        seen = would_retract(store, bound=bound)
        retracted = []
        for key in seen["retract"]:
            ledger_id = append_ledger(store, LEDGER_SOURCE, {
                "event": EVENT, "key": key, "why": RETRACT_WHY, "at": iso(now)},
                writer=WRITER)
            if ledger_id is not None and curiosity.retire(
                    store, key, now=now, by=int(ledger_id), why=RETRACT_WHY):
                retracted.append(key)
        out = {"done": True, "finished": iso(now), "bound": int(bound),
               "retracted": retracted, "left": seen["left"], "denials": fixed}
        write_state(store, STATE, out, writer=WRITER)
        append_ledger(store, LEDGER_SOURCE, {
            "event": SWEEP_EVENT, "at": iso(now), "retracted": len(retracted),
            "left": seen["left"], "denials": len(fixed),
            "facts_withdrawn": sum(1 for f in fixed if f["fact"])}, writer=WRITER)
        log.info("cut_lines: retracted %d record(s) minted from a cut-off line; "
                 "re-closed %d denial(s) stored as answers", len(retracted), len(fixed))
        return out
    except Exception:  # noqa: BLE001 - a pass that failed runs at the next boot
        log.exception("cut_lines: the one-time pass failed")
        return {}


def start(store: Any, *, bound: int) -> asyncio.Task[Any] | None:
    """The pass, on a worker thread, in a fresh context. Never raises."""
    try:
        loop = asyncio.get_running_loop()
        return loop.create_task(asyncio.to_thread(sweep, store, bound=int(bound)),
                                context=contextvars.Context())
    except Exception:  # noqa: BLE001 - a pass not started is a pass at the next boot
        log.exception("cut_lines: the one-time pass could not start")
        return None


__all__ = ["EVENT", "STATE", "cut_lines", "denials", "minted", "repair_denial", "start",
           "sweep", "told_key", "would_retract"]
