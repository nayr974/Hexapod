"""Brief 721: the sampling table's rows that perception's two raw clients send.

`brain/src/brain/turn/sampling.py` holds THE table by kind of work, and every
Tier A and Tier B caller reads its row there. Perception is its own process
with no runtime dependency (`perception/pyproject.toml`) and may not import
`brain` (`perception/row_keys.py`, "WHY THERE ARE TWO MODULES AND NOT ONE"),
so the two rows its clients send -- DESCRIBING for the scene-event
description (`sev.TierAClient`) and JUDGING for the gist (`gist.TierBClient`,
a sentence plus three closed lines) -- are MIRRORED here by contract, and
`tests/rules/test_721_each_call_is_sampled_for_the_work_it_does.py` fails the
moment the two disagree, field or knob name.

THE CONSOLE'S SETTING REACHES THIS PROCESS by the same `knobs` rows the brain
installs from (`sampling.<group>.<field>`): `request_fields` reads them through
the store socket the stage already holds, on the client's own worker thread
(never an event loop), at each call. No row, a NULL row, a refused value or an
unreadable store is the table's default.
"""

from __future__ import annotations

import logging
import math
from typing import Any

log = logging.getLogger("perception.sampling")

DESCRIBING = "describing"
JUDGING = "judging"

#: The console's fields, in the brain's order (`brain.turn.sampling.CONSOLE_KNOBS`).
FIELDS: tuple[str, ...] = ("temperature", "top_p", "top_k", "presence_penalty")

#: MIRRORED from `brain.turn.sampling.TABLE`. A field absent is not sent.
TABLE: dict[str, dict[str, float | int]] = {
    DESCRIBING: {"temperature": 0.2},
    JUDGING: {"temperature": 0.2, "top_p": 0.8, "top_k": 20},
}

#: MIRRORED from `brain.turn.sampling.GROUP_KNOBS`.
GROUP_KNOBS: dict[str, dict[str, str]] = {
    group: {field: f"sampling.{group}.{field}" for field in FIELDS} for group in TABLE
}


def _value(field: str, raw: Any) -> float | int | None:
    if raw is None or isinstance(raw, bool) or not isinstance(raw, (int, float)):
        return None
    if not math.isfinite(float(raw)):
        return None
    return int(raw) if field == "top_k" else float(raw)


def request_fields(work: str, store: Any = None) -> dict[str, Any]:
    """The sampling fields a request for `work` carries: the table's row with
    the console's set fields over it, read from `store` when it can be."""
    out: dict[str, Any] = dict(TABLE[work])
    get = getattr(store, "get", None)
    if not callable(get):
        return out
    for field, name in GROUP_KNOBS[work].items():
        try:
            row = get("knobs", name)
        except Exception:  # noqa: BLE001 - an unread row is the table's default
            log.debug("perception.sampling: knobs.%s did not read", name, exc_info=True)
            continue
        value = _value(field, row.get("value") if isinstance(row, dict) else None)
        if value is not None:
            out[field] = value
    return out


__all__ = ["DESCRIBING", "FIELDS", "GROUP_KNOBS", "JUDGING", "TABLE", "request_fields"]
