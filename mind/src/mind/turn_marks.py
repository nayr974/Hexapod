"""BRIEF 879: A TURN THAT WAS NOT SAID TO THE ROBOT, BY ITS OWN ROW.

Decision 339: a line resting on something overheard must know it was
overheard, and his word outranks what the robot inferred. 12-06 03:35Z his
turns 54368-54370 ("You want me to write the three? Mm-hmm. They were still
gonna go down.") were said to someone out of the camera's frame; they came
back `source=voice`, speaker null, and resolved the Aeonglass question
(turn:54370), grounded a preoccupation that was told back to him ("you said
three things were still going to get written down") and a reverie. He said
"I didn't say that." (56002).

A `turns` row is never rewritten. What is known of it LATER -- his word that
it was said to someone else (`MARK_OVERHEARD`), or his denial of a line told
from it (`MARK_NOT_HIS`) -- is one `state` row per turn
(`mind.turn_mark.t<id>`) and one `turn.marked` ledger row. Nothing is deleted.

What reads a mark:

* the answer judgement and the inner life's RESOLVE: a marked turn resolves
  nothing (`resolves_nothing`), as a turn with `source='overheard'` resolves
  nothing;
* the residents' beats: a marked turn is shown marked (`overheard` on the
  beat), and an item is not formed from it without carrying the mark
  (`residents.arm`);
* the denial (`on_denial`): the item the line came from is withdrawn with a
  row naming his turn, its ground turns are marked not his, and every open
  item resting only on them is withdrawn (`withdraw_resting_on`), so nothing
  formed from them is told again.

Withdrawal is 408's retirement (`curiosity.retire`: archived `retracted`, a
closed row only stamped), whose `retracted_by` is this module's
`curiosity.withdrawn` ledger row; the agenda drops an item on a retracted
record (`agenda.closed_why`).
"""

from __future__ import annotations

import logging
import re
import time
from collections.abc import Iterable, Mapping, Sequence
from typing import Any

from .common import append_ledger, iso, truncate

log = logging.getLogger("mind.turn_marks")

WRITER = "mind.turn_marks"
LEDGER_SOURCE = "memory"
STATE_PREFIX = "mind.turn_mark.t"
EVENT_MARKED = "turn.marked"
EVENT_WITHDRAWN = "curiosity.withdrawn"
#: His word: said to someone else, not to the robot.
MARK_OVERHEARD = "overheard"
#: A line told from it he denied having said.
MARK_NOT_HIS = "not_his"
MARKS = (MARK_OVERHEARD, MARK_NOT_HIS)
#: `turns.source` of room speech not addressed to the robot.
OVERHEARD_SOURCE = "overheard"

_BEAT_TURN = re.compile(r"^t(\d+)$")
_SOURCE_TURN = re.compile(r"^\s*\[?turn[\s:#]*(\d+)\]?", re.IGNORECASE)


def key_of(turn_id: Any) -> str:
    return f"{STATE_PREFIX}{int(turn_id)}"


def mark_row(turn_id: Any, *, mark: str, why: str, by: str, at: float) -> dict[str, Any]:
    """The mark's own row, as written. Pure."""
    if mark not in MARKS:
        raise ValueError(f"mark is one of {MARKS}")
    return {"turn": int(turn_id), "mark": mark, "why": truncate(str(why or ""), 300),
            "by": truncate(str(by or ""), 200), "at": iso(at)}


def marked(store: Any, turn_id: Any) -> str:
    """The mark on this turn, or "". Never raises: unread is unmarked."""
    try:
        got = store.get("state", key_of(turn_id))
    except Exception:  # noqa: BLE001 - an unread mark is no mark
        return ""
    body = got.get("json") if isinstance(got, Mapping) else None
    mark = str(body.get("mark") or "") if isinstance(body, Mapping) else ""
    return mark if mark in MARKS else ""


def marks(store: Any, turn_ids: Iterable[Any]) -> dict[int, str]:
    """The marked turns among `turn_ids`, each with its mark."""
    out: dict[int, str] = {}
    for tid in turn_ids:
        try:
            ident = int(tid)
        except (TypeError, ValueError):
            continue
        got = marked(store, ident)
        if got:
            out[ident] = got
    return out


def beat_marks(store: Any, beat_ids: Iterable[Any]) -> dict[str, str]:
    """BRIEF 879 (b): the cited turn beats that carry a mark, by beat id:
    `MARK_OVERHEARD` for a turn overheard by its source or his word,
    `MARK_NOT_HIS` for one a denied line was told from. Never raises."""
    out: dict[str, str] = {}
    for tid in sorted(turn_ids_of(b for b in beat_ids if str(b or "").startswith("t"))):
        got = marked(store, tid)
        if not got:
            try:
                rows = store.query("turns", where={"id": int(tid)}, limit=1)
            except Exception:  # noqa: BLE001 - an unread turn is unmarked
                rows = []
            if rows and str(rows[0].get("source") or "") == OVERHEARD_SOURCE:
                got = MARK_OVERHEARD
        if got:
            out[f"t{tid}"] = got
    return out


def resolves_nothing(store: Any, row: Mapping[str, Any]) -> bool:
    """A `turns` row that is overheard by its source or marked by a row."""
    if str(row.get("source") or "") == OVERHEARD_SOURCE:
        return True
    ident = row.get("id")
    return ident is not None and bool(marked(store, ident))


def mark(store: Any, turn_id: Any, *, mark: str, why: str, by: str,
         now: float | None = None, writer: str = WRITER) -> bool:
    """Mark one turn, by its state row and a `turn.marked` ledger row. A turn
    already carrying this mark is left alone. Returns whether it wrote."""
    now = time.time() if now is None else now
    if marked(store, turn_id) == mark:
        return False
    row = mark_row(turn_id, mark=mark, why=why, by=by, at=now)
    store.set("state", key_of(turn_id), {"json": row}, writer=writer)
    append_ledger(store, LEDGER_SOURCE, {"event": EVENT_MARKED, **row}, writer=writer)
    return True


def turn_ids_of(values: Iterable[Any]) -> set[int]:
    """The turn ids a list names: a beat `t<id>`, or `turn:<id>`. Pure."""
    out: set[int] = set()
    for value in values or ():
        text = str(value or "").strip()
        got = _BEAT_TURN.match(text) or _SOURCE_TURN.match(text)
        if got:
            out.add(int(got.group(1)))
    return out


def grounds_of(row: Mapping[str, Any]) -> tuple[set[int], bool]:
    """An item's ground turns (its `beat_ids` and `cites` that name a turn),
    and whether it has any ground that is NOT a turn. Pure."""
    named = [*(row.get("beat_ids") or ()), *(row.get("cites") or ())]
    turns = turn_ids_of(named)
    other = any(not (_BEAT_TURN.match(str(v or "").strip())
                     or _SOURCE_TURN.match(str(v or "").strip())) for v in named)
    return turns, other


def rests_only_on(row: Mapping[str, Any], turn_ids: Iterable[int]) -> bool:
    """Is every ground of this item one of `turn_ids`? Pure."""
    turns, other = grounds_of(row)
    return bool(turns) and not other and turns <= set(int(t) for t in turn_ids)


def withdraw_row(key: str, *, by: str, why: str, at: float,
                 grounds: Sequence[int] = ()) -> dict[str, Any]:
    """The `curiosity.withdrawn` ledger row. Pure."""
    return {"event": EVENT_WITHDRAWN, "key": key, "by": truncate(str(by), 200),
            "why": truncate(str(why), 300), "grounds": [f"t{int(t)}" for t in grounds],
            "at": iso(at)}


def withdraw(store: Any, key: str, *, by: str, why: str, now: float | None = None,
             grounds: Sequence[int] = ()) -> bool:
    """Withdraw one item: its `curiosity.withdrawn` row, then 408's
    retirement stamped with that row (an open row archived `retracted`, a
    closed one only stamped), and it leaves its pages. A row already
    retracted is left alone. Returns whether it acted."""
    from . import curiosity

    now = time.time() if now is None else now
    try:
        got = store.get("state", key)
    except Exception:  # noqa: BLE001 - unread is withdrawn next time
        return False
    row = got.get("json") if isinstance(got, Mapping) else None
    if not isinstance(row, Mapping) or row.get("retracted_by") is not None:
        return False
    ident = append_ledger(store, LEDGER_SOURCE,
                          withdraw_row(key, by=by, why=why, at=now, grounds=grounds),
                          writer=WRITER)
    done = curiosity.retire(store, key, now=now, by=int(ident or 0),
                            why=f"withdrawn: {why}")
    try:
        from . import pages

        pages.withdraw(store, key, now=now, why=f"withdrawn: {why}")
    except Exception:  # noqa: BLE001 - a page unfiled later is still unfiled
        log.warning("turn_marks: %s was not unfiled", key, exc_info=True)
    return bool(done)


def resting_on(store: Any, turn_ids: Iterable[int], *, open_only: bool = True
               ) -> list[str]:
    """The `curiosity.*` keys whose every ground is one of `turn_ids`."""
    from . import curiosity
    from .residents import read_curiosities

    wanted = {int(t) for t in turn_ids}
    out = []
    for key, row in read_curiosities(store):
        if not isinstance(row, Mapping) or row.get("retracted_by") is not None:
            continue
        if open_only and not curiosity.is_open(row):
            continue
        if rests_only_on(row, wanted):
            out.append(str(key))
    return sorted(out)


def withdraw_resting_on(store: Any, turn_ids: Iterable[int], *, by: str, why: str,
                        now: float | None = None) -> list[str]:
    """Withdraw every open item resting only on `turn_ids`."""
    turns = sorted({int(t) for t in turn_ids})
    out = []
    for key in resting_on(store, turns):
        if withdraw(store, key, by=by, why=why, now=now, grounds=turns):
            out.append(key)
    return out


DENIED_WHY = "he denied the line told from it"
NOT_HIS_WHY = "a line told from it he denied having said"


def on_denial(store: Any, key: str, *, turn_id: int, now: float | None = None
              ) -> dict[str, Any]:
    """BRIEF 879 (b): he denied the line the robot just told from item `key`
    (`social.own_line`'s `denied` outcome, which already ties his turn to
    the line's item). The item is withdrawn with a row naming his turn; its
    ground turns are marked not his; every open item resting only on them is
    withdrawn. Never raises. Returns what it did."""
    now = time.time() if now is None else now
    by = f"turn:{int(turn_id)}"
    out: dict[str, Any] = {"key": key, "withdrawn": [], "marked": []}
    try:
        got = store.get("state", key)
        row = got.get("json") if isinstance(got, Mapping) else None
        if not isinstance(row, Mapping):
            return out
        grounds, _other = grounds_of(row)
        grounds.discard(int(turn_id))
        if withdraw(store, key, by=by, why=DENIED_WHY, now=now, grounds=sorted(grounds)):
            out["withdrawn"].append(key)
        for tid in sorted(grounds):
            if marked(store, tid):
                continue
            if mark(store, tid, mark=MARK_NOT_HIS, why=NOT_HIS_WHY, by=by, now=now):
                out["marked"].append(tid)
        if grounds:
            out["withdrawn"] += withdraw_resting_on(store, grounds, by=by,
                                                    why=NOT_HIS_WHY, now=now)
    except Exception:  # noqa: BLE001 - a denial unkept never costs the turn
        log.warning("turn_marks: the denial of %s was not kept", key, exc_info=True)
    return out


__all__ = [
    "DENIED_WHY",
    "EVENT_MARKED",
    "EVENT_WITHDRAWN",
    "LEDGER_SOURCE",
    "MARKS",
    "MARK_NOT_HIS",
    "MARK_OVERHEARD",
    "NOT_HIS_WHY",
    "OVERHEARD_SOURCE",
    "STATE_PREFIX",
    "WRITER",
    "beat_marks",
    "grounds_of",
    "key_of",
    "mark",
    "mark_row",
    "marked",
    "marks",
    "on_denial",
    "resolves_nothing",
    "resting_on",
    "rests_only_on",
    "turn_ids_of",
    "withdraw",
    "withdraw_resting_on",
    "withdraw_row",
]
