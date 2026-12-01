"""The standing set of object names, rebuilt once a day. BRIEF 702b (3)(4).

HIS WORDS (2026-11-30): "A stable set of the most common objects, refreshed
every 24 hours". Perception's detector looks for three tiers of names
(`perception/vocabulary.py`); this is the slowest one's only writer, and the
ONLY place it changes.

THE RULE, from the day's evidence perception writes on
`state.perception.objects.vocabulary` (`day`: each name with a confirmed hour
in the last 24 hours, its count of such hours and its tier):

  * a name ENTERS the standing set when the detector confirmed it in at least
    `STANDING_ENTER_HOURS` = 3 distinct hours of the day;
  * a name already standing is KEPT at `STANDING_KEEP_HOURS` = 1 hour, a lower
    bar than entry, so a name at the edge does not flicker in and out from one
    night to the next;
  * at most `STANDING_SHARE` = 96 names (the tier's slot share), the most
    confirmed hours first, kept names ahead of new ones at a tie;
  * BRIEF 702e: IT JOINS NOTHING. 702b applied every pair perception held
    for the night (two standing names the detector "flipped" between on one
    box) unconditionally, and that made "microphone arm" an alias of "model
    rocket". A join is now a fact about words, made by perception alone
    (`vocabulary.py`); a pre-702e row's `pending_joins` is not read, and
    `joins` is written empty for the readers that expect the key.

A night with no evidence row at all writes nothing: a dark day is not a day
on which the room emptied. The numbers are perception's
(`vocabulary.STANDING_ENTER_HOURS`, `STANDING_KEEP_HOURS`, `SLOT_SHARES`) and
are spelled again here because `mind` imports no perception module;
`tests/rules/test_702b_*` holds them equal.
"""

from __future__ import annotations

import time
from datetime import date
from typing import Any

from .common import StoreLike, iso, write_state

#: `perception/row_keys.py:VOCAB_STATE_KEY`, perception's row (read whole).
VOCAB_STATE_KEY = "perception.objects.vocabulary"
#: Written through `write_state`, so the row is `state.mind.objects.standing`
#: (`row_keys.STANDING_STATE_KEY`).
STANDING_NAME = "objects.standing"
WRITER = "mind.standing_objects"
STANDING_ENTER_HOURS = 3
STANDING_KEEP_HOURS = 1
STANDING_SHARE = 96


def rebuild(vocab: dict[str, Any]) -> dict[str, Any]:
    """The new standing set from one evidence row. Pure."""
    day = vocab.get("day") or {}
    tiers = vocab.get("tiers") or {}
    standing_now = set((tiers.get("standing") or {}).keys())
    scored: list[tuple[int, int, str]] = []
    for name, ev in day.items():
        if not isinstance(ev, dict):
            continue
        hours = int(ev.get("hours") or 0)
        bar = STANDING_KEEP_HOURS if name in standing_now else STANDING_ENTER_HOURS
        if hours >= bar:
            scored.append((hours, 1 if name in standing_now else 0, name))
    scored.sort(key=lambda t: (-t[0], -t[1], t[2]))
    names = [n for _h, _k, n in scored[:STANDING_SHARE]]
    return {"names": names,
            "entered": sorted(set(names) - standing_now),
            "left": sorted(standing_now - set(names)),
            "joins": [],
            "rule": {"enter_hours": STANDING_ENTER_HOURS, "keep_hours": STANDING_KEEP_HOURS,
                     "share": STANDING_SHARE}}


def nightly(store: StoreLike, digest: Any, day: date) -> dict[str, Any]:
    try:
        row = store.get("state", VOCAB_STATE_KEY)
    except Exception:  # noqa: BLE001 - no evidence is no rebuild
        row = None
    vocab = row.get("json") if isinstance(row, dict) else None
    if not isinstance(vocab, dict) or not vocab.get("day"):
        return {"ok": True, "rebuilt": False, "why": "no evidence row"}
    out = rebuild(vocab)
    out.update(at=iso(time.time()), built_for=day.isoformat())
    landed = write_state(store, STANDING_NAME, out, writer=WRITER)
    return {"ok": bool(landed), "rebuilt": True, "names": len(out["names"]),
            "entered": len(out["entered"]), "left": len(out["left"]), "joins": len(out["joins"])}


def register_faculties() -> None:
    from .nightly import Faculty, register

    #: Deterministic, no model call; one row read and one written.
    register(Faculty(name="standing_objects", run=nightly, timeout_s=60.0))


__all__ = ["STANDING_ENTER_HOURS", "STANDING_KEEP_HOURS", "STANDING_SHARE", "nightly",
           "rebuild", "register_faculties"]
