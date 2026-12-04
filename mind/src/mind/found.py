"""BRIEF 730 (1): FOUND. What it looked up itself reaches the agenda.

Design `docs/research/what-it-brings-up-design-2026-12-01.md` 3.3, row `found`.
The week's read: 19 of 32 research findings were never told; a question the
inner life resolved by search "feeds an interest" and was never offered;
research that answered the sleeves question was written as a detail and
became a question again.

ONE HARVESTER over the inner life's RESOLVE and DETAIL rows that carry a URL,
as the ledger records them (`inner_life.resolved`, `inner_life.detailed`,
source `route`; the words are on the curiosity row the ledger row names):

* a question it RESOLVED by search (a URL source) yields a telling of what it
  found: the newest detail on the row that carries a URL, else the question
  and where the answer is;
* a sourced DETAIL written by the pass that follows a conversation (the pass
  stamps its trigger, `conversation_ended`, and the talk's end on the ledger
  row) is offered AT ONCE, with no two-work bar (a topic waits for two pieces
  of work, `topics.agenda_items`), its grounds the URL and the turn of his that
  raised it, LINKED TO THAT TALK, fresh for hours and not days
  (`reach.FRESH_H_S["found_after_talk"]`, 2 h), so what it looked up in the
  moment is told at the next lapse. A DETAIL from any other pass stays a
  topic's work, as it was.

Each is an `entry` on this faculty's own row (`mind.found`), told ONCE: the
act site marks it told when it is spoken (`told`, through `reach.told`) and
the entry is never offered again. Its item is a `tell` (728's frame); its
value is design 3.4's (`reach.value`), nothing vetoed.
"""

from __future__ import annotations

import hashlib
import logging
from collections.abc import Mapping
from typing import Any

from . import agenda, reach
from . import subject as subj
from .common import DEFAULT_TZ, StoreLike, epoch, iso, read_state, truncate, write_state

log = logging.getLogger("mind.found")

ORIGIN = "found"
WRITER = "mind.found"
STATE = "mind.found"
#: The agenda item's `store_key`: `found.<entry id>` (`residents.note_for_key`
#: and `telling.grounds` resolve it here).
KEY_PREFIX = "found."
#: The ledger rows it harvests (`brain.mind_loop.inner_life`).
LEDGER_SOURCE = "route"
EVENT_RESOLVED = "inner_life.resolved"
EVENT_DETAILED = "inner_life.detailed"
#: The pass that follows a conversation (`inner_life.TRIGGER_ENDED`).
PASS_ENDED = "conversation_ended"
KIND_RESOLVED = "resolved"
KIND_AFTER_TALK = "after_talk"
#: The first collect looks back this far for rows to harvest; after it the
#: cursor (the newest ledger id taken) carries on.
FIRST_LOOKBACK_S = 86400.0
#: One collect takes at most this many ledger rows.
SCAN = 500
#: How long an entry is offered: a resolve for a week (its `fresh` is 7 d),
#: a lookup after a talk for a day (its `fresh` is 2 h).
SHELF_S: dict[str, float] = {KIND_RESOLVED: 7 * 86400.0, KIND_AFTER_TALK: 86400.0}
#: Entries kept after they are told or past their shelf (the row's bound).
KEPT = 200
#: The talk a lookup after it is linked to: his turns this long before the
#: talk's end, up to its end.
TALK_S = 1800.0
TEXT_CHARS = 500
NOTE_CHARS = 420


def _url(text: Any) -> str:
    from .telling import _URL

    found = _URL.search(str(text or ""))
    return found.group(0).rstrip(").,;") if found else ""


def entry_id(ledger_id: Any, key: str) -> str:
    return hashlib.sha1(f"{ledger_id}:{key}".encode()).hexdigest()[:12]


def _curiosity(store: StoreLike, key: str) -> dict[str, Any] | None:
    try:
        row = store.get("state", key)
    except Exception:  # noqa: BLE001
        return None
    payload = (row or {}).get("json")
    return dict(payload) if isinstance(payload, Mapping) else None


def _detail_for(row: Mapping[str, Any], source: str) -> dict[str, Any] | None:
    """The newest detail on the row with this source, else the newest with a URL."""
    details = [d for d in row.get("details") or () if isinstance(d, Mapping)
               and str(d.get("text") or "").strip()]
    same = [d for d in details if str(d.get("source") or "").strip() == source.strip()]
    if same:
        return dict(same[-1])
    sourced = [d for d in details if _url(d.get("source"))]
    return dict(sourced[-1]) if sourced else None


def raised_by(store: StoreLike, *, session: str, talk_end: float, text: str
              ) -> int | None:
    """The turn of his in the talk that ended at `talk_end` that the finding is
    on (716's matcher), else his last turn in it; None with no turn of his."""
    try:
        rows = store.read_sql(  # type: ignore[attr-defined]
            "SELECT id, ts, role, source, text, superseded_by FROM turns WHERE "
            "session_id = ? AND role = 'user' AND source IN ('voice','web') AND "
            "ts >= ? AND ts <= ? ORDER BY id", (session, iso(talk_end - TALK_S),
                                                iso(talk_end + 5.0)))
    except Exception:  # noqa: BLE001
        return None
    from .common import is_his_words

    turns = [dict(r) for r in rows if is_his_words(dict(r))]
    if not turns:
        return None
    for t in reversed(turns):
        if subj.turn_on(t.get("text"), text):
            return int(t["id"])
    return int(turns[-1]["id"])


def entry_from(store: StoreLike, ledger_id: int, ts: str, payload: Mapping[str, Any]
               ) -> dict[str, Any] | None:
    """One ledger row as an entry, or None when it is not one this harvester
    takes (no URL; a detail from a pass that did not follow a talk; a row the
    curiosity no longer holds). Reads the curiosity row it names."""
    from .recount import own_error

    event = str(payload.get("event") or "")
    key = str(payload.get("key") or "")
    source = str(payload.get("source") or "")
    url = _url(source)
    if not key or not url:
        return None
    if event == EVENT_RESOLVED:
        if str(payload.get("via") or "search") != "search":
            return None
        kind = KIND_RESOLVED
    elif event == EVENT_DETAILED:
        if str(payload.get("pass") or "") != PASS_ENDED:
            return None
        kind = KIND_AFTER_TALK
    else:
        return None
    row = _curiosity(store, key)
    if row is None:
        return None
    detail = _detail_for(row, source)
    text = str((detail or {}).get("text") or "").strip()
    if kind == KIND_AFTER_TALK and not text:
        return None
    if text and own_error(text):
        return None
    #: WHEN IT WAS FOUND: the resolve's own stamp, or the detail's, as the
    #: row says; the ledger row's stamp only when the row says neither.
    at = (epoch(row.get("resolved_at")) if kind == KIND_RESOLVED else None) \
        or epoch((detail or {}).get("ts")) or epoch(ts) or 0.0
    entry = {"id": entry_id(ledger_id, key), "kind": kind, "key": key,
             "question": truncate(str(row.get("question") or ""), 300),
             "text": truncate(" ".join(text.split()), TEXT_CHARS),
             "source": str((detail or {}).get("source") or source)[:500], "url": url,
             "at": round(at, 3), "ledger_id": int(ledger_id), "told_at": None}
    if kind == KIND_AFTER_TALK:
        talk_end = payload.get("talk_end")
        session = str(payload.get("session") or "") or None
        end = float(talk_end) if isinstance(talk_end, (int, float)) else at
        entry["talk"] = {"session": session or "", "ended_at": round(end, 3)}
        if session:
            entry["turn"] = raised_by(store, session=session, talk_end=end,
                                      text=f"{entry['text']} {entry['question']}")
    return entry


def _rows_after(store: StoreLike, cursor: int | None, *, now: float) -> list[Any]:
    events = (EVENT_RESOLVED, EVENT_DETAILED)
    if cursor is None:
        return list(store.read_sql(  # type: ignore[attr-defined]
            "SELECT id, ts, json FROM ledger WHERE source = ? AND "
            "json_extract(json, '$.event') IN (?, ?) AND ts >= ? ORDER BY id LIMIT ?",
            (LEDGER_SOURCE, *events, iso(now - FIRST_LOOKBACK_S), SCAN)))
    return list(store.read_sql(  # type: ignore[attr-defined]
        "SELECT id, ts, json FROM ledger WHERE source = ? AND "
        "json_extract(json, '$.event') IN (?, ?) AND id > ? ORDER BY id LIMIT ?",
        (LEDGER_SOURCE, *events, int(cursor), SCAN)))


def load(store: StoreLike) -> dict[str, Any]:
    row = read_state(store, STATE) or {}
    return {"cursor": row.get("cursor"), "entries": [dict(e) for e in row.get("entries") or ()
                                                     if isinstance(e, Mapping)]}


def harvest(store: StoreLike, *, now: float) -> dict[str, Any]:
    """Take the new RESOLVE and DETAIL rows into entries; save the row.
    Returns the state. Never raises."""
    import json

    state = load(store)
    try:
        rows = _rows_after(store, state["cursor"], now=now)
    except Exception:  # noqa: BLE001
        log.warning("found: the ledger could not be read", exc_info=True)
        return state
    have = {e.get("id") for e in state["entries"]}
    cursor = state["cursor"]
    for raw in rows:
        r = dict(raw)
        cursor = max(int(cursor or 0), int(r["id"]))
        try:
            payload = json.loads(r["json"]) if isinstance(r["json"], str) else r["json"]
            entry = entry_from(store, int(r["id"]), str(r["ts"]), payload)
        except Exception:  # noqa: BLE001 - one unreadable row is skipped
            log.warning("found: ledger row %s was not taken", r.get("id"), exc_info=True)
            continue
        if entry is not None and entry["id"] not in have:
            state["entries"].append(entry)
            have.add(entry["id"])
    if cursor is None:
        #: Nothing in the look-back: start from the ledger's end.
        try:
            got = store.read_sql("SELECT MAX(id) FROM ledger")  # type: ignore[attr-defined]
            cursor = int(got[0][0] or 0) if got else 0
        except Exception:  # noqa: BLE001
            cursor = 0
    state["cursor"] = cursor
    state["entries"] = state["entries"][-KEPT:]
    write_state(store, STATE, state, writer=WRITER)
    return state


def offerable(entry: Mapping[str, Any], *, now: float) -> bool:
    if entry.get("told_at"):
        return False
    at = float(entry.get("at") or 0.0)
    return now - at < SHELF_S.get(str(entry.get("kind")), 86400.0)


def note(store: StoreLike, key: str) -> str:
    """What the item says it found, the finding first (`residents.note_for_key`)."""
    entry = by_key(store, key)
    return note_of(entry) if entry else ""


def note_of(entry: Mapping[str, Any]) -> str:
    text = str(entry.get("text") or "").strip()
    question = str(entry.get("question") or "").strip().rstrip("?")
    if entry.get("kind") == KIND_AFTER_TALK:
        return truncate(f"What I looked up after we talked: {text}", NOTE_CHARS)
    if text:
        return truncate(f"What I found when I looked it up: {text}", NOTE_CHARS)
    return truncate(f"I looked it up and found the answer to {question} at "
                    f"{entry.get('url')}", NOTE_CHARS)


def by_key(store: StoreLike, key: str) -> dict[str, Any] | None:
    ident = str(key or "").removeprefix(KEY_PREFIX)
    if not ident or not str(key).startswith(KEY_PREFIX):
        return None
    return next((e for e in load(store)["entries"] if e.get("id") == ident), None)


def grounds(store: StoreLike, key: str) -> list[Any]:
    """The URL and what it read there; and, for a lookup after a talk, the
    turn of his that raised it (`telling.grounds`)."""
    from .telling import FOUND, Ground, his_turn, own_turn

    entry = by_key(store, key)
    if not entry:
        return []
    url = str(entry.get("url") or "")
    out = [Ground(standing=FOUND, text=str(entry.get("text") or entry.get("question") or ""),
                  at=entry.get("at"), source=url, ref=f"url:{url}")]
    if entry.get("turn") is not None:
        #: BRIEF 755 (b): an owed lookup cites the robot's own promise.
        g = (own_turn if entry.get("owed") else his_turn)(store, entry["turn"])
        if g is not None:
            out.append(g)
    return out


def told(store: StoreLike, key: str, *, now: float) -> bool:
    """The entry behind `key` was spoken: never offered again."""
    state = load(store)
    ident = str(key or "").removeprefix(KEY_PREFIX)
    hit = False
    for e in state["entries"]:
        if e.get("id") == ident and not e.get("told_at"):
            e["told_at"] = round(float(now), 3)
            hit = True
    return hit and write_state(store, STATE, state, writer=WRITER)


def item_for(entry: Mapping[str, Any], ctx: reach.Context, *, now: float) -> agenda.Item:
    """The agenda item an entry is, priced by design 3.4. Pure but for `ctx`."""
    after = entry.get("kind") == KIND_AFTER_TALK
    note_text = note_of(entry)
    about = (str(entry.get("question") or ""), str(entry.get("text") or ""))
    x = max(reach.his_of(ctx, *about), reach.mine_of(ctx, *about))
    v, terms = reach.value(ORIGIN, x=x, age_s=now - float(entry.get("at") or now), ctx=ctx,
                           note=note_text, grounded="found",
                           fresh_key="found_after_talk" if after else ORIGIN,
                           link_texts=about)
    talk = entry.get("talk") or {}
    why = (f"looked up after the talk that ended {iso(float(talk.get('ended_at') or 0))}"
           if after else "a question it resolved by search")
    return agenda.Item(
        subject=f"{entry['id']} {entry.get('text') or entry.get('question') or ''}",
        origin=ORIGIN, best_moment=agenda.MOMENT_ANY, value_asked=max(v, 0.01),
        shelf_life_s=max(60.0, SHELF_S[str(entry["kind"])] - (now - float(entry["at"]))),
        why=truncate(f"{why}; {reach.terms_words(terms)}", 240),
        store_key=f"{KEY_PREFIX}{entry['id']}", family=str(entry.get("key") or ""))


def agenda_items(store: StoreLike, *, now: float, tz: str = DEFAULT_TZ) -> list[agenda.Item]:
    """The agenda writer: harvest, then one item per untold entry on its shelf."""
    del tz
    state = harvest(store, now=now)
    live = [e for e in state["entries"] if offerable(e, now=now)]
    if not live:
        return []
    ctx = reach.context(store, now=now)
    out = []
    for e in live:
        try:
            out.append(item_for(e, ctx, now=now))
        except Exception:  # noqa: BLE001 - one entry never costs the others
            log.warning("found: entry %s made no item", e.get("id"), exc_info=True)
    return out


__all__ = ["KEY_PREFIX", "ORIGIN", "STATE", "agenda_items", "by_key", "entry_from",
           "grounds", "harvest", "item_for", "note", "note_of", "raised_by", "told"]


#: BRIEF 755 (b): a lookup the robot said it would make in a talk, made at
#: once and offered as a found item linked to that talk.
OWED_PREFIX = "owed"


def add_owed(store: StoreLike, *, what: str, text: str, source: str, cite: int,
             session: str, now: float) -> dict[str, Any] | None:
    """BRIEF 755 (b): what an `owed_by_me` lookup found, as an entry offered
    at the next opening, linked to the talk (`KIND_AFTER_TALK`'s shelf), its
    grounds the robot's own turn that promised it (`cite`). None when it found
    nothing or the entry is there already. Never raises."""
    body = " ".join(str(text or "").split())
    if not body:
        return None
    ident = entry_id(f"{OWED_PREFIX}{int(cite)}", str(what))
    state = load(store)
    if any(e.get("id") == ident for e in state["entries"]):
        return None
    url = _url(source)
    entry = {"id": ident, "kind": KIND_AFTER_TALK, "key": "", "owed": True,
             "question": truncate(str(what or ""), 300),
             "text": truncate(body, TEXT_CHARS), "source": str(source or "")[:500],
             "url": url, "at": round(float(now), 3), "ledger_id": None, "told_at": None,
             "talk": {"session": str(session or ""), "ended_at": round(float(now), 3)},
             "turn": int(cite)}
    state["entries"] = [*state["entries"], entry][-KEPT:]
    return entry if write_state(store, STATE, state, writer=WRITER) else None
