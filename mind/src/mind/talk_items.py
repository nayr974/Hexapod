"""BRIEF 887: AN AGENDA ITEM DOES NOT TELL A TALK WHAT THE TALK JUST SAID.

12-08 01:56-02:03Z (design 3.4; decision 331 answer 8: a subject he has
answered returns only with new material). Three `connect` items made from his
"No, I said Owlbot." / "What is it?" / "Yeah." against goal #128 were each
raised inside the talk they came from; "he asks what it is, waiting for the
name" (01:58:29) was met by the reply "Okay, out with it: Enya-B." (01:58:53)
and still drove the 02:01:13 opener "Hey -- got a second?"; and an item about
"the name I've been saving" carried no name. Three rules, no timer, count or
cool-down:

(a) IN THE TALK. An item whose only grounds are turns (his, the robot's or
    the room's) of THE TALK IN PROGRESS is not submitted while that talk is
    open: the reply already has those turns. The talk is the code's existing
    bound, `brain.social.thread_note.talk_started`: the turns after the
    newest `conversation_ended` arming row (509's edge, the inner life's
    `TRIGGER_ENDED`). Once a later edge ends that talk, its turns are no
    longer the talk in progress, and an item that also carries a ground no
    turn holds (a found row, a look's finding, a seen row, a thought) is
    never refused here.
(b) MET. An item bound to a turn of his (a connect's `event_id` `t<id>`) has
    that turn as its point, and the robot's own spoken reply after it met
    it: the item closes then (`agenda.fulfilled`), not at the end of its
    300 s. An item marked `fulfilled` closes the same way.
(c) WHAT IT POINTS AT. An item whose line refers to something it holds ("the
    name I've been saving", "a name I like") carries that thing with its
    grounds -- a ground of the robot's own record, not only his words -- or
    it is not submitted.

The grounds are read once per item at the agenda's first touch
(`agenda.load`, as `sighting.stamp` and `worth.stamp` are) and kept on the
row; the talk's start and the replies are read at every load, which runs off
the loop ahead of the moment's tick (809). Never raises.
"""

from __future__ import annotations

import logging
import re
from collections.abc import Mapping, Sequence
from typing import Any

from .common import append_ledger, as_float, epoch, iso

log = logging.getLogger(__name__)

#: 509's edge, spelled as `brain.social.own_line` spells it (`ENDED_SOURCE`,
#: `ENDED_EVENT`, `ENDED_TRIGGER`, `ENDED_SCAN`; held equal by test): `mind`
#: imports no brain.
ENDED_SOURCE = "route"
ENDED_EVENT = "mind.inner_life.armed"
ENDED_TRIGGER = "conversation_ended"
ENDED_SCAN = 200

#: On the LOADED state (recomputed at every load): when the talk in progress
#: began, or None when no edge is known (then nothing is refused by (a)).
TALK_BEGAN_KEY = "talk_began"
#: On each item row, stamped at first touch: its grounds' turns as
#: `[[turn id, at], ...]` and whether any ground is not a turn.
GROUNDED_FIELD = "grounded"
TURNS_KEY = "turns"
HELD_KEY = "held"
#: Stamped beside it: the held thing the item's line points at, or "".
POINTS_AT_FIELD = "points_at"
#: An item marked met: `{"by": "turn:<id>", "at": <epoch>}`.
FULFILLED_FIELD = "fulfilled"

#: The refusals `agenda.due_refusal` names.
DUE_IN_TALK = "in the talk"
DUE_UNCARRIED = "points at what it does not carry"
DUE_FULFILLED = "fulfilled"

#: The lifecycle row of an item its point met.
EVENT_FULFILLED = "agenda.fulfilled"

#: Outcomes of a reply line that reached the room.
SPOKEN = ("spoken", "cut")
#: How many of the robot's turns after the oldest bound turn one load reads.
REPLY_SCAN = 64

_TURN_REF = re.compile(r"^t(\d+)$")
#: A definite reference to a thing the speaker holds: "the name I've been
#: saving", "a name I like", "the one I picked".
_HELD = re.compile(
    r"\b(?:the|a|an|my|one|this|that)\s+(?:[a-z]+\s+){0,3}?"
    r"i(?:'ve|\s+ve|\s+have|'d|\s+d)?\s+(?:actually\s+|really\s+|finally\s+)?(?:been\s+)?"
    r"(?:saving|holding|keeping|sitting\s+on|chewing\s+on|working\s+on|picked|chosen|chose"
    r"|landed\s+on|got|found|like|love)\b")


def _plain(text: Any) -> str:
    low = str(text or "").lower().replace("’", "'").replace("-", " ")
    return " ".join(low.split())


def points_at(texts: Sequence[Any]) -> str:
    """The first phrase in `texts` that refers to a thing the speaker holds,
    or "". Pure."""
    for text in texts:
        found = _HELD.search(_plain(text))
        if found:
            return found.group(0)
    return ""


def line_texts(row: Mapping[str, Any]) -> list[str]:
    """What an item says: its bound words, its why, its subject. Pure."""
    return [str(row.get("event_text") or ""), str(row.get("why") or ""),
            str(row.get("subject") or "")]


def _decision(row: Mapping[str, Any]) -> dict[str, Any]:
    """The row as the frame reads its grounds (`telling.all_grounds`)."""
    return {"origin": str(row.get("origin") or ""), "store_key": str(row.get("store_key") or ""),
            "candidate_why": str(row.get("why") or ""),
            "event_id": str(row.get("event_id") or ""),
            "event_text": str(row.get("event_text") or ""),
            "agenda_id": str(row.get("id") or "")}


def _ground_turn(ref: Any) -> int | None:
    text = str(ref or "")
    if text.startswith("turn:") and text[5:].isdigit():
        return int(text[5:])
    return None


def ground_of(store: Any, row: Mapping[str, Any]) -> dict[str, Any]:
    """`{turns: [[id, at], ...], held: bool}`: the item's grounds as the frame
    reads them. Raises on a read that fails."""
    from . import telling

    turns: list[list[Any]] = []
    held = False
    for g in telling.all_grounds(store, _decision(row)):
        turn = _ground_turn(getattr(g, "ref", ""))
        if turn is None:
            held = held or bool(str(getattr(g, "text", "") or "").strip())
        elif all(t[0] != turn for t in turns):
            turns.append([turn, getattr(g, "at", None)])
    return {TURNS_KEY: turns, HELD_KEY: held}


#: BRIEF 906 (b): how many ids one batched read names (SQLite's bound on a
#: statement's variables is far above it on every build this runs on).
BATCH_IDS = 500
#: How many passes `OnePass` takes to learn what the items' grounds read
#: (the rows that name the turns, then the turns): past it a read is live.
LEARN_PASSES = 4


class OnePass:
    """BRIEF 906 (b): THE GROUNDS OF A LOAD ARE READ IN ONE PASS.

    Live 12-08 21:55:32Z the first touch of 887's stamp read `telling.his_turn`
    once per cited turn per item -- `_query` x5,548 in one load, 143.6 s -- and
    a goal's `goals.load` once per finding. This store stands in front of the
    real one for one `stamp`: every item's grounds are resolved against it in
    LEARNING passes, in which a turn by its id (`query("turns", where={"id":
    n}, limit=1)`, the shape every ground reader takes) and a keyed row
    (`get(table, key)`) not yet held answer empty and are noted; each pass
    reads what was noted in one batched read per table (`IN`); when a pass
    notes nothing, every answer is held and the last pass is the real one.
    Any other read is made once and kept for the load. So a load costs a few
    reads whatever its items times their grounds. Rows are shared between
    items: the ground readers only read them."""

    def __init__(self, store: Any) -> None:
        self._store = store
        self.learning = True
        self.reads = 0
        self._turns: dict[int, Mapping[str, Any] | None] = {}
        self._keyed: dict[tuple[str, str], Mapping[str, Any] | None] = {}
        self._other: dict[str, Any] = {}
        self._want_turns: set[int] = set()
        self._want_keyed: dict[str, set[str]] = {}
        #: Asked for and not in the batch: read live, one by one, in the last
        #: pass (a store whose batch answered nothing is still answered right).
        self._missed_turns: set[int] = set()
        self._missed_keyed: set[tuple[str, str]] = set()

    def __getattr__(self, name: str) -> Any:
        return getattr(self._store, name)

    @staticmethod
    def _turn_id(table: str, where: Any, order: Any, limit: Any) -> int | None:
        if table != "turns" or limit != 1 or order is not None \
                or not isinstance(where, Mapping) or set(where) != {"id"}:
            return None
        ident = where["id"]
        return ident if isinstance(ident, int) and not isinstance(ident, bool) else None

    def query(self, table: str, where: dict | None = None, order: str | None = None,
              limit: int | None = None) -> list[Any]:
        ident = self._turn_id(table, where, order, limit)
        if ident is not None:
            if ident in self._turns:
                row = self._turns[ident]
                return [row] if row is not None else []
            if self.learning:
                if ident not in self._missed_turns:
                    self._want_turns.add(ident)
                return []
            self.reads += 1
            got = list(self._store.query(table, where, limit=limit) or ())
            self._turns[ident] = got[0] if got else None
            return got
        memo = repr((table, where, order, limit))
        if memo not in self._other:
            self.reads += 1
            given = {k: v for k, v in (("order", order), ("limit", limit)) if v is not None}
            self._other[memo] = list(self._store.query(table, where, **given) or ())
        return list(self._other[memo])

    def get(self, table: str, key: str) -> Any:
        held = (str(table), str(key))
        if held in self._keyed:
            return self._keyed[held]
        if self.learning:
            if held not in self._missed_keyed:
                self._want_keyed.setdefault(held[0], set()).add(held[1])
            return None
        self.reads += 1
        self._keyed[held] = self._store.get(table, key)
        return self._keyed[held]

    def learn(self) -> bool:
        """Read what the last pass noted, batched. False when it noted
        nothing (every answer is held)."""
        turns = sorted(self._want_turns - set(self._turns) - self._missed_turns)
        keyed = {t: sorted(k for k in keys if (t, k) not in self._keyed
                           and (t, k) not in self._missed_keyed)
                 for t, keys in self._want_keyed.items()}
        self._want_turns, self._want_keyed = set(), {}
        if not turns and not any(keyed.values()):
            return False
        for i in range(0, len(turns), BATCH_IDS):
            chunk = turns[i:i + BATCH_IDS]
            self.reads += 1
            got = {int(r["id"]): r for r in self._store.query("turns", {"id": chunk}) or ()
                   if isinstance(r, Mapping) and r.get("id") is not None}
            for ident in chunk:
                if ident in got:
                    self._turns[ident] = got[ident]
                else:
                    self._missed_turns.add(ident)
        for table, keys in keyed.items():
            for i in range(0, len(keys), BATCH_IDS):
                chunk = keys[i:i + BATCH_IDS]
                self.reads += 1
                got = {str(r["key"]): r for r in self._store.query(table, {"key": chunk}) or ()
                       if isinstance(r, Mapping) and r.get("key") is not None}
                for key in chunk:
                    if key in got:
                        self._keyed[(table, key)] = got[key]
                    else:
                        self._missed_keyed.add((table, key))
        return True


def stamp(store: Any, state: dict[str, Any]) -> int:
    """FIRST TOUCH: every item row not stamped yet gets its grounds (`ground_of`)
    and what its line points at. Returns how many it stamped. BRIEF 906 (b):
    the unstamped items' grounds are read together (`OnePass`), never one
    store read per ground per item; a stamped item is never read again. Never
    raises: an unread ground leaves the row unstamped, read again next load."""
    rows = [dict(r) for r in (state.get("items") or ()) if isinstance(r, Mapping)]
    todo = [row for row in rows if GROUNDED_FIELD not in row]
    if not todo:
        return 0
    reader = OnePass(store)
    try:
        for _ in range(LEARN_PASSES):
            for row in todo:
                ground_of(reader, row)
            if not reader.learn():
                break
    except Exception:  # noqa: BLE001 - what is not learned is read live below
        log.warning("talk_items: the grounds could not be read together", exc_info=True)
    reader.learning = False
    stamped = 0
    for row in todo:
        try:
            row[GROUNDED_FIELD] = ground_of(reader, row)
        except Exception:  # noqa: BLE001 - an unread ground is read next load
            log.warning("talk_items: the grounds of an item were not read", exc_info=True)
            continue
        row[POINTS_AT_FIELD] = points_at(line_texts(row))
        stamped += 1
    if stamped:
        state["items"] = rows
    return stamped


def talk_began(store: Any, now: float) -> float | None:
    """The newest conversation-ended edge at or before `now`: the talk in
    progress began after it (`thread_note.talk_started`'s read). None when
    none is known. Never raises."""
    try:
        got = store.query("ledger", where={"source": ENDED_SOURCE, "event": ENDED_EVENT},
                          order="id desc", limit=ENDED_SCAN)
    except Exception:  # noqa: BLE001 - no edge read is no talk bound
        return None
    for entry in got or ():
        body = entry.get("json") if isinstance(entry, Mapping) else None
        if not isinstance(body, Mapping) or body.get("trigger") != ENDED_TRIGGER:
            continue
        at = epoch(body.get("at")) or epoch(entry.get("ts"))
        if at is not None and at <= now:
            return at
    return None


def wants_talk(state: Mapping[str, Any]) -> bool:
    """Does any item rest on turns alone, so the talk's start is needed? A load
    with none reads no ledger (811: a tick's read of its own write reads
    nothing more). Pure."""
    for row in state.get("items") or ():
        grounded = row.get(GROUNDED_FIELD) if isinstance(row, Mapping) else None
        if isinstance(grounded, Mapping) and grounded.get(TURNS_KEY) \
                and not grounded.get(HELD_KEY):
            return True
    return False


def _knows_held(row: Mapping[str, Any]) -> bool:
    """A look's finding on the row (742's `knows`) that is not his words."""
    from . import telling

    return any(str(k.get("standing") or "") not in (telling.TOLD, telling.OVERHEARD,
                                                     telling.SAID)
               and str(k.get("text") or "").strip()
               for k in row.get(telling.KNOWS_FIELD) or () if isinstance(k, Mapping))


def refusal(state: Mapping[str, Any], row: Mapping[str, Any]) -> str:
    """Why (a), (b) or (c) holds this row back, or "". Pure: reads the row's
    stamps and the loaded state's `TALK_BEGAN_KEY`."""
    if row.get(FULFILLED_FIELD):
        return DUE_FULFILLED
    grounded = row.get(GROUNDED_FIELD)
    if not isinstance(grounded, Mapping):
        return ""
    held = bool(grounded.get(HELD_KEY)) or _knows_held(row)
    if row.get(POINTS_AT_FIELD) and not held:
        return DUE_UNCARRIED
    turns = [t for t in grounded.get(TURNS_KEY) or () if isinstance(t, Sequence)]
    began = state.get(TALK_BEGAN_KEY)
    if held or not turns or not isinstance(began, (int, float)) or isinstance(began, bool):
        return ""
    ats = [epoch(t[1]) if len(t) > 1 else None for t in turns]
    if all(at is not None and at > float(began) for at in ats):
        return DUE_IN_TALK
    return ""


def bound_turn(row: Mapping[str, Any]) -> int | None:
    """The turn of his an item is bound to (`event_id` `t<id>`), or None."""
    m = _TURN_REF.match(str(row.get("event_id") or ""))
    return int(m.group(1)) if m else None


def close_met(store: Any, state: dict[str, Any], *, now: float) -> int:
    """(b): take off the agenda every item marked fulfilled, and every item
    bound to a turn of his that a spoken reply of the robot's has followed,
    with one `agenda.fulfilled` row each naming the reply. Returns how many
    left. Never raises: an unread turn keeps its item."""
    rows = [r for r in (state.get("items") or ()) if isinstance(r, Mapping)]
    bound = {str(r.get("id") or ""): bound_turn(r) for r in rows}
    bound = {k: v for k, v in bound.items() if v is not None}
    replies: list[int] = []
    if bound:
        try:
            got = store.query("turns", where={"role": "assistant",
                                              "id": {">": min(bound.values())}},
                              order="id asc", limit=REPLY_SCAN)
            replies = [int(t["id"]) for t in got or ()
                       if isinstance(t, Mapping) and t.get("speech_outcome") in SPOKEN
                       and not t.get("superseded_by")]
        except Exception:  # noqa: BLE001 - an unread reply keeps the item
            log.warning("talk_items: the replies were not read", exc_info=True)
    kept, gone = [], []
    for r in rows:
        mark = r.get(FULFILLED_FIELD)
        by = str(mark.get("by") or "") if isinstance(mark, Mapping) else ""
        turn = bound.get(str(r.get("id") or ""))
        if not mark and turn is not None:
            after = next((t for t in replies if t > turn), None)
            by = f"turn:{after}" if after is not None else ""
        (gone if (mark or by) else kept).append((r, by))
    if not gone:
        return 0
    state["items"] = [r for r, _by in kept]
    from .candidates import ref_for

    for r, by in gone:
        try:
            append_ledger(store, "social", {
                "event": EVENT_FULFILLED, "agenda_ref": ref_for(str(r.get("id") or "")),
                "origin": str(r.get("origin") or ""), "by": by,
                "lived_s": round(max(0.0, float(now) - as_float(r.get("created_ts"), now)), 3),
                "at": round(float(now), 3), "ts": iso(now)}, writer="mind.agenda")
        except Exception:  # noqa: BLE001 - the record never costs the close
            log.warning("talk_items: the fulfilled row was not written", exc_info=True)
    return len(gone)


__all__ = [
    "DUE_FULFILLED", "DUE_IN_TALK", "DUE_UNCARRIED", "ENDED_EVENT", "ENDED_SCAN",
    "ENDED_SOURCE", "ENDED_TRIGGER", "EVENT_FULFILLED", "FULFILLED_FIELD", "GROUNDED_FIELD",
    "POINTS_AT_FIELD", "TALK_BEGAN_KEY", "bound_turn", "close_met", "ground_of",
    "points_at", "refusal", "stamp", "talk_began", "wants_talk",
]
