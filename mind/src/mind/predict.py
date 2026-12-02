"""Predict: RETIRED 2026-12-02 (brief 739). Its rows and its state stay.

Ryan, 2026-12-02, put to him as "I'd stop predictions, since they cost model
calls and feed nothing. I'd keep beliefs but give them the observations
they're missing; they use no model. Do you agree?": "Agree".

What it was: every five minutes while someone was here, a Tier B forecast of
the next fifteen minutes, scored nightly against the rhythm null. What the 737
audit found: 757 forecasts, Brier 0.341 against the null's 0.339 (no skill),
none consumed (`predict_consume` eligible 0 of 1892).

What is gone: the `mind_predict` job (`brain/mind_loop/reflective.py`), its
Tier B call, the nightly `predict` faculty (`mind/faculties.py`), and the two
readers of its consumable's surprise (`mind/expectation.py`'s agenda item and
`brain/mind_loop/inner_life.py`'s expectation trigger). What stays: the
`state.mind.predict` row and every `ledger` row under `source = 'predict'`,
read by the console's retired page (`brain/console/faculty_views.py`).

The vocabulary it forecast is belief's now (`belief.EVENTS`), with each event
read off the row perception writes for it (`belief.truth`).
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from .belief import EVENTS

WRITER = "mind.predict"
STATE = "mind.predict"
#: Migration 0008's `ledger.source` for this faculty; its rows stay.
LEDGER_SOURCE = "predict"
FAMILY = "predict"

#: The day it stopped (brief 739) and why, as the console says it.
RETIRED_ON = "2026-12-02"
RETIRED_WHY = ("its forecasts scored no better than the usual day (Brier 0.341 against "
               "0.339 over 728 scored) and nothing used them; each cost a Tier B call")

#: The horizon its stored forecasts were made over, for reading them back.
HORIZON_S = 900.0


def last_score(row: Mapping[str, Any] | None) -> dict[str, Any]:
    """The skill it last wrote on its row: `n_scored`, `llm_brier`,
    `null_brier`, each None when the row never carried it. PURE."""
    skill = (row or {}).get("skill") if isinstance(row, Mapping) else None
    skill = skill if isinstance(skill, Mapping) else {}
    return {k: skill.get(k) for k in ("n_scored", "llm_brier", "null_brier")}


__all__ = [
    "EVENTS",
    "FAMILY",
    "HORIZON_S",
    "LEDGER_SOURCE",
    "RETIRED_ON",
    "RETIRED_WHY",
    "STATE",
    "WRITER",
    "last_score",
]
