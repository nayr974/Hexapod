"""BRIEF 849: two things the robot lives through and recorded nowhere.

* `engine.down` / `engine.up`: one ledger row when the model gateway opens a
  down spell for a tier (842's `ModelGateway._note_unreachable`), with the
  tier and the reason, and one when that tier's next response closes it, with
  the spell's length. Told by the gateway's `spells` observer, which this
  module builds (`spell_writer`) and `app.py` wires; the gateway imports
  neither the store nor the mind.
* `reply.lost`: one row at a run's terminal when a reply of its own did not
  reach him for a reason that is not his barge-in -- `fault` (the TTS or the
  engine failed: a lost line, an error; never inside a down spell, whose
  notice and acks are the spell's own, 849b) or `withheld` (its line checks
  refused the line, never the length bound or a dropped afterthought) --
  with the run id. Once per run, whichever
  site sees it first (the engine's terminal, or the voice session's TTS drop).

Each opening spell and each lost reply is a push of the mood's fast layer for
a cause of its own (`mood.ENGINE_DOWN`, `mood.REPLY_LOST`), so a repeat meets
231's momentum, on a `mood.move` row (`mood.felt_row`). Nothing is
special-cased for our own work: a spell inside a receipt's window is a spell.
Never raises: a record or a feeling never costs a call or a turn.
"""

from __future__ import annotations

import logging
import time
from collections.abc import Callable, Mapping
from typing import Any

from mind import mood

log = logging.getLogger(__name__)

#: The rows' ledger source: the turn gateway's event rows (`turn.why`), beside
#: `turn_recovery`; never `model_gateway`, whose rows are one per call.
LEDGER_SOURCE = "gateway"
WRITER = "brain.felt_faults"
#: The runs already recorded lost, newest last, bounded by count (never a
#: clock), so the engine's terminal and the TTS drop write one row per run.
LOST_KEPT = 256
_LOST: dict[str, str] = {}


def _append(store: Any, row: Mapping[str, Any]) -> None:
    store.append("ledger", {"source": LEDGER_SOURCE, "json": dict(row)}, writer=WRITER)


def _feel(store: Any, now: float, push: tuple[float, float], *, source: str,
          cause: str) -> None:
    try:
        mood.felt_row(store, now, *push, source=source, cause=cause)
    except Exception:  # noqa: BLE001 - a feeling never costs the record
        log.warning("felt_faults: the %s was not felt", source, exc_info=True)


def engine_spell(store: Any, event: Mapping[str, Any], *, now: float | None = None) -> None:
    """One `engine.down` or `engine.up` row from the gateway's spell event;
    an opening spell is felt. Never raises."""
    if store is None:
        return
    at = time.time() if now is None else float(now)
    kind = str(event.get("event") or "")
    try:
        _append(store, {**event, "at": round(at, 3)})
    except Exception:  # noqa: BLE001
        log.warning("felt_faults: the %s row was not stored", kind, exc_info=True)
    if kind == mood.ENGINE_DOWN_EVENT:
        _feel(store, at, mood.ENGINE_DOWN, source=mood.ENGINE_DOWN_EVENT,
              cause=mood.engine_down_cause(str(event.get("tier") or "a")))


def spell_writer(store: Any) -> Callable[[Mapping[str, Any]], None]:
    """The gateway's `spells` observer for this store."""
    def observe(event: Mapping[str, Any]) -> None:
        engine_spell(store, event)
    return observe


def reply_lost(store: Any, run_id: Any, reason: str, *, cause: str = "",
               trigger: str | None = None, session_id: str | None = None,
               now: float | None = None) -> bool:
    """One `reply.lost` row for `run_id` (once per run) and its push.
    `reason` is `mood.LOST_FAULT` or `mood.LOST_WITHHELD`; `cause` says which
    fault or which check. Returns whether a row was written. Never raises."""
    key = str(run_id or "")
    if store is None or not key or key in _LOST or reason not in mood.REPLY_LOST_CAUSE:
        return False
    _LOST[key] = reason
    while len(_LOST) > LOST_KEPT:
        _LOST.pop(next(iter(_LOST)))
    at = time.time() if now is None else float(now)
    try:
        _append(store, {"event": mood.REPLY_LOST_EVENT, "run_id": key, "reason": reason,
                        "cause": str(cause or "")[:300], "trigger": trigger,
                        "session_id": session_id, "at": round(at, 3)})
    except Exception:  # noqa: BLE001
        log.warning("felt_faults: the reply.lost row was not stored", exc_info=True)
    _feel(store, at, mood.REPLY_LOST, source=mood.REPLY_LOST_EVENT,
          cause=mood.REPLY_LOST_CAUSE[reason])
    return True


__all__ = ["LEDGER_SOURCE", "WRITER", "engine_spell", "reply_lost", "spell_writer"]
