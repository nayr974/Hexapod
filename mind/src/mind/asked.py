"""BRIEF 859: HE ASKED ME TO THINK IT OVER. A first-class kind of item.

`personality.md` 4 (the inner life: mulling, research on its own) and 3.4 (the
agenda). Ryan, 2026-12-06: "I've told the robot to think something over. Is is
actually capable of doing this? ... a passive long-tail task, not a immediate
request", and to the proposal (always kept, worked ahead of its idle
wondering, brought back to him marked as what he asked): "I think this should
be a first class thing yes".

Before it the nearest route was `note_curiosity`, which the reply may or may
not call, which put his ask among about a thousand of its own wonderings, and
which promised nothing back. On 12-06 from 19:29:09Z he asked it to think
over a new name for itself (turns 55029, 55038); two runs were offered 27
tools and made no call, and "I'll think about it" was said with nothing
behind it.

ONE ROW (`state.mind.asked`), its `items` each one ask of his:

* KEPT ALWAYS. The reply's tool (`think_over`, `brain.tools.memory`) writes
  it, citing the turn that asked; and a BACKSTOP reads his turns after their
  reply (`backstop`, from the mind loop's residents tick beside the intent
  extraction): a long-tail ask (`is_ask`) whose run wrote no item gets one
  then. A bare "just think it over" joins the open item of the same exchange
  rather than opening a second.
* WORKED, AHEAD OF IDLE WONDERING. An open item stands in the inner life's
  pick of what to work on at `ASKED_WEIGHT` times its standing, a weight and
  not a quota (`next_to_work`; the offer pressure still rotates it); its pass
  is a mulling pass whose budget is the reading pass's when the room is
  quiet, so it reasons or looks things up as it needs. What the pass keeps
  lands on the item (`note_pass`, `on_line`): its REFLECT and THOUGHT lines,
  its sourced DETAILs, and its RESOLVE, which is what it came to (or that it
  honestly ran out). It stays open across days until then.
* BACK TO HIM, MARKED. An item that came to something is ONE agenda item of
  origin `asked`, kept until told (`until_told`, no shelf), its line saying it
  is the thing he asked it to think over and what it came to (`note`); told
  once (`told`, through `reach.TOLD_ONCE`), it is closed.
* HE CAN ASK, AND DROP IT. Its state rides the first request by the warm
  route (`state_line`, `brain.context.warm_memory`'s `asked` kind); "never
  mind that" is the tool's `drop` (`drop`): retracted, nothing deleted.

The inner voice proposes no action: what it came to is kept on the item, and
the one social decider says it.
"""

from __future__ import annotations

import copy
import hashlib
import logging
import re
from collections.abc import Callable, Iterable, Mapping, Sequence
from typing import Any

from . import agenda, cooling
from .common import (
    DEFAULT_TZ,
    StoreLike,
    append_ledger,
    as_float,
    as_int,
    cas_update,
    epoch,
    iso,
    read_state,
    truncate,
)

log = logging.getLogger("mind.asked")

ORIGIN = "asked"
WRITER = "mind.asked"
STATE = "mind.asked"
ITEMS = "items"
#: The backstop's cursor: the newest of his turns it has judged.
CURSOR = "cursor"
#: An item's key, as the pass, the agenda and the warm route name it.
KEY_PREFIX = "asked."
LEDGER_SOURCE = "memory"

OPEN = "open"
HAS = "has_something"
TOLD = "told"
DROPPED = "dropped"
STATES: tuple[str, ...] = (OPEN, HAS, TOLD, DROPPED)

BY_TOOL = "think_over"
BY_BACKSTOP = "backstop"

EV_OPENED = "asked.opened"
EV_JOINED = "asked.joined"
EV_PASS = "asked.pass"
EV_CAME_TO = "asked.came_to"
EV_TOLD = "asked.told"
EV_DROPPED = "asked.dropped"
EV_SUBJECT = "asked.subject"
EV_ASK_WHICH = "asked.ask_which"
#: BRIEF 859b (3): his withdrawal named no single ask: `{turn, at, ids}` on
#: the row until his next turn has had its request.
ASK_WHICH = "ask_which"
ASK_WHICH_HEAD = "He may have taken back something he asked you to think over"
#: BRIEF 859b (2): one short line naming what he asked, beside his words.
SUBJECT_CHARS = 160

#: BRIEF 859b (1): AN OPEN ASK CAUSES ITS OWN WORK. Its want on the mull
#: (`held_wants`) grows the longer it has waited without a pass, toward
#: `ASK_WANT_MAX`, halving the distance every `ASK_GROW_HL_S`; a pass resets
#: the wait. WORKING VALUES: past the mull's floor (11) on its own about 50
#: minutes after his ask or its last pass. No schedule and no count.
ASK_WANT_MAX = 16.0
ASK_GROW_HL_S = 1800.0
#: The held-want key's head (`inner_life.held_wants`).
WANT_PREFIX = "asked:"
#: BRIEF 859c (b): a slip's own opening on its item, until a pass that thought.
SLIP_OPENING = "slip_opening"
OPENING_CHARS = 200

#: WORKING VALUES. An open item's standing (a fresh curiosity's top) and the
#: weight it is picked at against its own wonderings: equal standing, his ask
#: first. A weight, not a quota: the inner life's offer pressure
#: (`inner_life.offered_recently`) passes it over for a while after each pass.
STANDING = 0.9
ASKED_WEIGHT = 2.0
#: What an item that came to something is worth at the gate: his own ask,
#: between a ritual (9) and the robot's own promise (12).
VALUE = 10.0
#: A bare ask ("just think it over") joins the newest open item asked this
#: long before it, in the same session.
JOIN_S = 1800.0
#: An ask's words joining an open item's: containment of its content words.
JOIN_OVERLAP = 0.6
JOIN_MIN_SHARED = 2
#: The backstop waits for the run to end (its reply is written) up to this
#: long; past it the turn is judged whatever the run did.
RUN_WAIT_S = 300.0
#: The exchange before his ask kept beside it, so "think about it" says what.
CONTEXT_TURNS = 3
WHAT_CHARS = 300
WHY_CHARS = 300
CONTEXT_CHARS = 600
TEXT_CHARS = 500
NOTE_CHARS = 420
NOTES_KEPT = 12
SCAN = 200
#: The ledger's word for what it came to when it has honestly run out.
RAN_OUT = "ran out"


# ------------------------------------------------------------- his asking

#: A LONG-TAIL ASK: to think it over, mull, look into, work out or get back
#: to him -- addressed to the robot, not said of himself, not a question about
#: one already asked ("did you think about it?" is the warm route's).
_CUE = re.compile(
    r"\b(?:think(?:ing)?\s+(?:(?:it|that|this|them|things)\s+)?(?:over|through)"
    r"|think(?:ing)?\s+(?:about|on)\s+(?:it|that|this|whether|what|how|why|who|which|a|an"
    r"|the|some|my|your|names?|ideas?)\b"
    r"|mull(?:ing)?\s+(?:(?:it|that|this)\s+)?(?:over|on)|sleep\s+on\s+it"
    r"|chew\s+on\s+(?:it|that|this)|ponder|have\s+a\s+think|give\s+it\s+(?:some\s+)?thought"
    r"|look\s+into\s+(?:it|that|this|whether|why|how|what)"
    r"|(?:work|figure)\s+(?:it|that|this)\s+out|(?:work|figure)\s+out\s+(?:whether|why|how|what)"
    r"|get\s+back\s+to\s+me|come\s+back\s+to\s+me\s+(?:with|on|about)"
    r"|let\s+me\s+know\s+what\s+you\s+come\s+up\s+with)", re.I)
#: The words just before the cue that make it HIS own ("I'll think about it",
#: "I think about that") or a question now ("what do you think about it?",
#: "did you think it over?").
_OWN = re.compile(r"(?:^|\s)(?:i|i'll|i'm|i'd|i've|we|we'll|we're|let\s+me)(?:\s+\w+){0,2}\s*$",
                  re.I)
_NOW_QUESTION = re.compile(r"\b(?:do|did|have|has|don't|didn't|what|how)\s+you(?:\s+\w+)?\s*$",
                           re.I)
_NEGATED = re.compile(r"\b(?:don't|do\s+not|no\s+need\s+to|never)\s*(?:\w+\s+){0,1}$", re.I)
#: Words of an ask that name no subject of their own: "yeah, just think it
#: over" has nothing in it but the asking.
_ASKING_WORDS = frozenset(
    "think thinking over through about mull mulling sleep chew ponder have give thought "
    "look into work figure out get back come let know what you come up with just yeah yes "
    "okay sure please maybe might could would can wondering wonder was were really actually "
    "bit while little some time".split())


def is_ask(text: object) -> bool:
    """Is this turn of his a long-tail ask of the robot? Deterministic. PURE."""
    words = " ".join(str(text or "").split())
    for clause in re.split(r"[.;!?\n]+", words):
        for found in _CUE.finditer(clause):
            before = clause[:found.start()]
            if _OWN.search(before) or _NOW_QUESTION.search(before) or _NEGATED.search(before):
                continue
            return True
    return False


def _words(text: object) -> set[str]:
    from .curiosity import keywords

    return keywords(str(text or ""))


def bare(what: object) -> bool:
    """An ask with no subject of its own ("just think it over"). PURE."""
    return not (_words(what) - _ASKING_WORDS)


# ------------------------------------------------------------- the row


def load(store: StoreLike) -> dict[str, Any]:
    row = read_state(store, STATE) or {}
    return {ITEMS: [dict(i) for i in (row.get(ITEMS) or ()) if isinstance(i, Mapping)],
            **({CURSOR: row[CURSOR]} if row.get(CURSOR) is not None else {}),
            **({ASK_WHICH: dict(row[ASK_WHICH])} if isinstance(row.get(ASK_WHICH), Mapping)
               else {})}


def _shape(row: dict[str, Any] | None) -> dict[str, Any]:
    row = dict(row or {})
    row[ITEMS] = [i for i in (row.get(ITEMS) or ()) if isinstance(i, dict)]
    return row


def key_of(item: Mapping[str, Any]) -> str:
    return f"{KEY_PREFIX}{item.get('id')}"


def is_key(key: object) -> bool:
    return str(key or "").startswith(KEY_PREFIX)


def _ident(key: object) -> str:
    return str(key or "").strip().removeprefix(KEY_PREFIX)


def find(state: Mapping[str, Any], key: object) -> dict[str, Any] | None:
    ident = _ident(key)
    return next((i for i in state.get(ITEMS) or () if str(i.get("id")) == ident), None)


def by_key(store: StoreLike, key: object) -> dict[str, Any] | None:
    return find(load(store), key)


def items(store: StoreLike) -> list[dict[str, Any]]:
    return list(load(store)[ITEMS])


def _ledger(store: StoreLike, payload: Mapping[str, Any]) -> None:
    append_ledger(store, LEDGER_SOURCE, dict(payload), writer=WRITER)


def _new_id(turn: int | None, what: str, now: float) -> str:
    if turn:
        return f"t{int(turn)}"
    return "w" + hashlib.sha1(f"{what}|{now}".encode()).hexdigest()[:10]


# ------------------------------------------------------------- an ask kept


def place(state: dict[str, Any], *, what: str, why: str = "", turn: int | None = None,
          run_id: str = "", session: str = "", now: float, by: str,
          context: str = "", subject: str = "") -> tuple[str, dict[str, Any]]:
    """Where an ask goes on `state` (changed in place): `kept` (an item already
    cites this turn or run), `joined` (an open item of the same ask), or
    `opened`. PURE but for `state`."""
    rows = state.setdefault(ITEMS, [])
    for item in rows:
        if (turn and int(turn) in [as_int(t) for t in item.get("turns") or ()]) or (
                run_id and run_id in (item.get("runs") or ())):
            return "kept", item
    live = [i for i in rows if i.get("state") in (OPEN, HAS)]
    mine = _words(what) - _ASKING_WORDS
    target = None
    if mine:
        best = 0.0
        for item in live:
            theirs = _words(f"{item.get('what')} {item.get('why')} {item.get('context')}")
            shared = mine & theirs
            score = len(shared) / max(1, min(len(mine), len(theirs)))
            if len(shared) >= JOIN_MIN_SHARED and score >= JOIN_OVERLAP and score > best:
                best, target = score, item
    else:
        recent = [i for i in live if (not session or i.get("session") in ("", session))
                  and now - as_float(i.get("last_asked_at", i.get("asked_at"))) <= JOIN_S]
        target = max(recent, key=lambda i: as_float(i.get("last_asked_at", i.get("asked_at"))),
                     default=None)
    if target is not None:
        if turn and int(turn) not in [as_int(t) for t in target.get("turns") or ()]:
            target.setdefault("turns", []).append(int(turn))
        if run_id and run_id not in (target.get("runs") or ()):
            target.setdefault("runs", []).append(run_id)
        if why and not target.get("why"):
            target["why"] = truncate(why, WHY_CHARS)
        if subject and not target.get("subject"):
            target["subject"] = clean_subject(subject)
        target["last_asked_at"] = round(float(now), 3)
        return "joined", target
    item = {"id": _new_id(turn, what, now), "what": truncate(" ".join(what.split()), WHAT_CHARS),
            "why": truncate(" ".join(str(why or "").split()), WHY_CHARS),
            "context": truncate(" ".join(str(context or "").split()), CONTEXT_CHARS),
            "subject": clean_subject(subject),
            "turns": [int(turn)] if turn else [], "runs": [run_id] if run_id else [],
            "session": str(session or ""), "by": by, "asked_at": round(float(now), 3),
            "last_asked_at": round(float(now), 3), "state": OPEN, "standing": STANDING,
            "passes": 0, "last_pass_at": None, "notes": [], "sources": [],
            "came_to": None, "told_at": None, "dropped_at": None, "dropped_why": ""}
    if find(state, key_of(item)) is not None:
        item["id"] = _new_id(None, what, now)
    rows.append(item)
    return "opened", item


def _op_place(kw: Mapping[str, Any]) -> Callable[[dict[str, Any]], Any]:
    def op(state: dict[str, Any]) -> None:
        place(state, **kw)
    return op


def ask(store: StoreLike, *, what: str, why: str = "", turn: int | None = None,
        run_id: str = "", session: str = "", now: float, by: str = BY_TOOL,
        context: str = "", subject: str = "") -> tuple[str, dict[str, Any] | None]:
    """His ask, kept: `(outcome, item)`, outcome `opened`, `joined` or `kept`;
    `("failed", None)` when the row could not be written. One ledger row for
    an open or a join. Never raises."""
    kw = {"what": what, "why": why, "turn": turn, "run_id": run_id, "session": session,
          "now": now, "by": by, "context": context, "subject": subject}
    planned = load(store)
    outcome, item = place(planned, **kw)
    if outcome == "kept":
        return outcome, item
    wrote = cas_update(store, STATE, [_op_place(kw)], writer=WRITER, shape=_shape)
    if wrote is None:
        return "failed", None
    item = find(wrote, key_of(item)) or item
    _ledger(store, {"event": EV_OPENED if outcome == "opened" else EV_JOINED,
                    "id": item.get("id"), "by": by, "turn": turn, "run_id": run_id,
                    "turns": list(item.get("turns") or ())})
    return outcome, item


# ------------------------------------------------------------- the backstop


def _his(row: Mapping[str, Any]) -> bool:
    from .common import is_his_words

    return is_his_words(row)


def _run_done(store: StoreLike, row: Mapping[str, Any], now: float) -> bool:
    """Has the run that answered this turn written its reply (so a tool call it
    made has landed)? Past `RUN_WAIT_S` it is judged anyway."""
    if now - as_float(epoch(row.get("ts")), now) >= RUN_WAIT_S:
        return True
    run_id = str(row.get("run_id") or "")
    if not run_id:
        return True
    try:
        got = store.query("turns", where={"run_id": run_id, "role": "assistant"}, limit=1)
    except Exception:  # noqa: BLE001 - unread is not done
        return False
    return bool(got)


def exchange_before(store: StoreLike, row: Mapping[str, Any], *,
                    limit: int = CONTEXT_TURNS) -> str:
    """The exchange just before his ask: his words and the robot's replies (no
    instruction rows), oldest first, as `him: ... / me: ...`. Never raises."""
    try:
        rows = store.query("turns", where={"session_id": str(row.get("session_id") or ""),
                                           "id": {"<": as_int(row.get("id"))}},
                           order="id desc", limit=limit * 3)
    except Exception:  # noqa: BLE001
        return ""
    out: list[str] = []
    for r in rows:
        if r.get("role") == "assistant":
            text = re.sub(r"\[[A-Z]+:[^\]]*\]", "", str(r.get("text") or ""))
            out.append("me: " + " ".join(text.split()))
        elif _his(r):
            out.append("him: " + " ".join(str(r.get("text") or "").split()))
        if len(out) >= limit:
            break
    return truncate(" / ".join(reversed([o for o in out if len(o) > 4])), CONTEXT_CHARS)


def plan_turns(store: StoreLike, state: dict[str, Any], rows: Sequence[Mapping[str, Any]], *,
               now: float, by: str = BY_BACKSTOP) -> tuple[list[dict[str, Any]], int | None]:
    """His turns judged in order against `state` (changed in place): the asks
    no item holds, each placed. `(actions, last judged id)`; a turn whose run
    has not written its reply yet stops the walk (judged at the next tick)."""
    actions: list[dict[str, Any]] = []
    last: int | None = None
    for row in rows:
        ident = as_int(row.get("id"))
        if _his(row) and is_withdrawal(row.get("text")):
            #: BRIEF 859b (3): HIS WORD DROPS IT, when the run did not.
            if not _run_done(store, row, now):
                break
            at = as_float(epoch(row.get("ts")), now)
            target = withdrawal_target(state, str(row.get("text") or ""), now=at,
                                       session=str(row.get("session_id") or ""))
            if target is not None:
                target["state"] = DROPPED
                actions.append({"outcome": "dropped", "id": target.get("id"), "turn": ident,
                                "at": row.get("ts"), "what": target.get("what"),
                                "kw": {"ident": str(target.get("id")), "turn": ident,
                                       "now": at, "why": str(row.get("text") or "")}})
            else:
                #: BRIEF 859b (3): IT CANNOT TELL WHICH: nothing drops, and his
                #: next request carries the open asks by subject and the
                #: question which he means (`ask_which_block`).
                live = [i for i in state.get(ITEMS) or () if i.get("state") in (OPEN, HAS)]
                if live:
                    actions.append({"outcome": "ask_which", "id": "", "turn": ident,
                                    "at": row.get("ts"), "what": str(row.get("text") or ""),
                                    "kw": {"turn": ident, "now": at,
                                           "ids": [str(i.get("id")) for i in live]}})
            last = ident
            continue
        if _his(row) and state.get(ASK_WHICH):
            #: A later turn of his: the question has had its request.
            state.pop(ASK_WHICH, None)
            actions.append({"outcome": "asked_which", "id": "", "turn": ident,
                            "at": row.get("ts"), "what": "", "kw": {"turn": ident}})
        if _his(row) and is_ask(row.get("text")):
            if not _run_done(store, row, now):
                break
            kw = {"what": str(row.get("text") or ""), "turn": ident,
                  "run_id": str(row.get("run_id") or ""),
                  "session": str(row.get("session_id") or ""),
                  "now": as_float(epoch(row.get("ts")), now), "by": by,
                  "context": exchange_before(store, row)}
            outcome, item = place(state, **kw)
            if outcome != "kept":
                actions.append({"outcome": outcome, "id": item.get("id"), "turn": ident,
                                "at": row.get("ts"), "what": item.get("what"), "kw": kw})
        last = ident
    return actions, last


def apply_plan(store: StoreLike, actions: Sequence[Mapping[str, Any]], *,
               cursor: int | None = None) -> dict[str, Any] | None:
    """The planned asks onto the row as it is now (each placed again, so a
    reply's tool call that landed meanwhile is kept, not doubled), the cursor
    with them, and one ledger row per open or join."""
    ops: list[Callable[[dict[str, Any]], Any]] = [
        _op_place(a["kw"]) for a in actions if a["outcome"] in ("opened", "joined")]
    for a in actions:
        if a["outcome"] == "ask_which":
            ops.append(_op_ask_which(a["kw"]))
        elif a["outcome"] == "asked_which":
            ops.append(_op_asked_which(int(a["kw"]["turn"])))
    if cursor is not None:
        def move(state: dict[str, Any]) -> None:
            state[CURSOR] = max(as_int(state.get(CURSOR), -1), int(cursor))
        ops.append(move)
    if not ops:
        return None
    wrote = cas_update(store, STATE, ops, writer=WRITER, shape=_shape)
    if wrote is None:
        return None
    for a in actions:
        kw = a["kw"]
        if a["outcome"] == "dropped":
            drop_id(store, kw["ident"], why=kw.get("why", ""), now=kw["now"],
                    turn=kw.get("turn"), by=BY_BACKSTOP)
            continue
        if a["outcome"] == "ask_which":
            _ledger(store, {"event": EV_ASK_WHICH, "turn": kw.get("turn"),
                            "open": len(kw.get("ids") or ())})
            continue
        if a["outcome"] == "asked_which":
            continue
        _ledger(store, {"event": EV_OPENED if a["outcome"] == "opened" else EV_JOINED,
                        "id": a.get("id"), "by": kw.get("by"), "turn": kw.get("turn"),
                        "run_id": kw.get("run_id")})
    return wrote


def backstop(store: StoreLike, *, now: float, session: str = "",
             limit: int = 50) -> dict[str, Any]:
    """THE BACKSTOP (the mind loop's residents tick): his turns since the cursor,
    after their reply; an ask the run kept no item for gets one now. First sight
    seeds the cursor at his newest turn and judges nothing (history is the
    catch-up's, `tools/catch_up_859_asks.py`). Never raises."""
    try:
        state = load(store)
        cursor = state.get(CURSOR)
        if cursor is None:
            rows = store.query("turns", where={"role": "user"}, order="id desc", limit=1)
            seed = as_int(rows[0].get("id")) if rows else 0
            apply_plan(store, [], cursor=seed)
            return {"seeded": seed, "opened": 0, "joined": 0}
        where: dict[str, Any] = {"role": "user", "id": {">": as_int(cursor)}}
        if session:
            where["session_id"] = session
        rows = store.query("turns", where=where, order="id asc", limit=limit)
        actions, last = plan_turns(store, state, rows, now=now)
        if last is not None or actions:
            apply_plan(store, actions, cursor=last)
        return {"opened": sum(1 for a in actions if a["outcome"] == "opened"),
                "joined": sum(1 for a in actions if a["outcome"] == "joined"),
                "judged": len(rows)}
    except Exception:  # noqa: BLE001 - a missed tick is judged at the next
        log.warning("asked: the backstop could not run", exc_info=True)
        return {"error": True}


# ------------------------------------------------------------- worked on


def next_to_work(store: StoreLike, now: float, *,
                 skip: Callable[[str, float], bool] | None = None) -> dict[str, Any] | None:
    """THE MULL'S PICK OF HIS ASKS: the open item with the highest weighted
    standing (`ASKED_WEIGHT` x its standing), oldest first on a tie, that
    `skip` does not pass over. The `{key, question, strength}` shape of
    `topics.next_to_work`, with `asked: True`. Never raises."""
    del now
    try:
        rows = [i for i in load(store)[ITEMS] if i.get("state") == OPEN]
    except Exception:  # noqa: BLE001
        return None
    rows.sort(key=lambda i: (-as_float(i.get("standing"), STANDING),
                             as_float(i.get("asked_at"))))
    for item in rows:
        strength = round(ASKED_WEIGHT * as_float(item.get("standing"), STANDING), 6)
        key = key_of(item)
        if skip is not None and skip(key, strength):
            continue
        return {"key": key, "question": display(item), "strength": strength,
                "asked": True}
    return None


def work_for(store: StoreLike, key: str) -> dict[str, Any] | None:
    """BRIEF 859b (1): the open ask a held want named, as the mull's work
    (`next_to_work`'s shape), with no offer pressure: the want was the
    pressure. None when it is not open. Never raises."""
    try:
        item = by_key(store, key)
    except Exception:  # noqa: BLE001
        return None
    if item is None or item.get("state") != OPEN:
        return None
    return {"key": key_of(item), "question": display(item),
            "strength": round(ASKED_WEIGHT * as_float(item.get("standing"), STANDING), 6),
            "asked": True}


def held_wants(store: StoreLike, now: float) -> list[tuple[str, float]]:
    """BRIEF 859b (1): each open ask's want on the mull, `asked:<id>`: it grows
    the longer the ask has waited since it was asked or last passed on, toward
    `ASK_WANT_MAX`, and a pass resets it. BRIEF 859c (b): a slip resets it too
    (`note_pass`); an empty or errored reply is no pass and resets nothing.
    Never raises."""
    try:
        rows = [i for i in load(store)[ITEMS] if i.get("state") == OPEN]
    except Exception:  # noqa: BLE001
        return []
    out: list[tuple[str, float]] = []
    for item in rows:
        since = as_float(item.get("last_pass_at") or item.get("asked_at"), now)
        waited = max(0.0, float(now) - since)
        value = ASK_WANT_MAX * (1.0 - 0.5 ** (waited / ASK_GROW_HL_S))
        out.append((f"{WANT_PREFIX}{item.get('id')}", round(value, 4)))
    return out


def _age_words(at: Any, now: float) -> str:
    seconds = max(0.0, now - as_float(at, now))
    if seconds < 3600:
        return "within the hour"
    if seconds < 86400:
        return f"about {int(seconds // 3600)} h ago"
    return f"{int(seconds // 86400)} day(s) ago"


def pass_observation(store: StoreLike, key: str, *, now: float) -> str:
    """The observation a pass on his ask starts from: what he asked, when, the
    exchange it came in, what it has so far, and the lines its work is kept
    by. "" when the item is not open."""
    item = by_key(store, key)
    if item is None or item.get("state") != OPEN:
        return ""
    why = f" (his reason: {item['why']})" if item.get("why") else ""
    where = f" It came up in this exchange: {item['context']}." if item.get("context") else ""
    notes = [truncate(str(n.get("text") or ""), 200) for n in (item.get("notes") or ())[-4:]
             if isinstance(n, Mapping)]
    have = ("What you have on it so far: " + "; ".join(notes) + "."
            if notes else "You have nothing on it yet.")
    named = (f" (what he means: {item['subject']})" if item.get("subject") else "")
    slip = str(item.get(SLIP_OPENING) or "")
    #: BRIEF 859c (b): 859b's slip rule with teeth, in the prompt: the last
    #: pass on this ask said what it would do and did not; it is shown its own
    #: words, and the doing is this pass.
    owed = (f" Your last pass on this opened \"{slip}\" and then did not do it. That "
            "checking is this pass: do it now with your tools, or keep a REFLECT line "
            "on what blocks it." if slip else "")
    return (f"He asked you to think this over: \"{item.get('what')}\"{named}{why}, "
            f"{_age_words(item.get('asked_at'), now)}.{where} {have}{owed} "
            "Think it through now, on your own; nobody is waiting on an answer. "
            "Never say you will look something up: call the tool, or write your lines -- "
            "a sentence about what you are going to do is lost. Write a "
            "REFLECT line on where your thinking stands now, even unfinished. "
            "Keep what you come to as REFLECT lines. If facts would help, look them up "
            f"with your tools and keep each as DETAIL {key} | what you found | its source. "
            f"When you have something worth telling him, write RESOLVE {key} | what you "
            "came to, in a sentence or two. If you have honestly run out of anything to "
            f"bring him, write RESOLVE {key} | {RAN_OUT}: why. Otherwise leave it open; "
            "you will come back to it.")


def opening(text: object) -> str:
    """BRIEF 859c (b): a pass's opening as it is shown back: its first line
    with words, its speaking tags taken off, one sentence at most. PURE."""
    for line in str(text or "").splitlines():
        words = " ".join(re.sub(r"\[[A-Z]+:[^\]]*\]", "", line).split())
        if words:
            first = re.split(r"(?<=[.!?])\s", words, maxsplit=1)[0]
            return truncate(first, OPENING_CHARS)
    return ""


def work_line(key: str, what: str) -> str:
    """The second line an armed pass carries when his ask is the work."""
    return (f"Something he asked you to think over and you have not finished: \"{what}\" "
            f"({key}). If you come to anything on it, write it as DETAIL {key} | ... | "
            f"its source, or RESOLVE {key} | what you came to.")


def _note(item: dict[str, Any], *, kind: str, text: str, now: float, run_id: str = "",
          source: str = "") -> None:
    text = truncate(" ".join(str(text or "").split()), TEXT_CHARS)
    if not text:
        return
    notes = [n for n in item.get("notes") or () if isinstance(n, dict)]
    if any(str(n.get("text")) == text for n in notes):
        return
    notes.append({"at": round(float(now), 3), "kind": kind, "text": text,
                  **({"source": truncate(source, 300)} if source else {}),
                  **({"run_id": run_id} if run_id else {})})
    item["notes"] = notes[-NOTES_KEPT:]
    if source and source not in (item.get("sources") or ()):
        item["sources"] = [*(item.get("sources") or ()), truncate(source, 300)][-NOTES_KEPT:]


def note_pass(store: StoreLike, key: str, *, run_id: str = "", noted: Iterable[str] = (),
              gist: str = "", now: float, slipped: bool = False, opening: str = "") -> bool:
    """A pass on the item ran: its pressure spent, counted, and what it kept
    (its REFLECT and other kept lines, its closing THOUGHT) is on the item.
    Never raises."""
    ident = _ident(key)
    kept = [str(t) for t in noted if str(t or "").strip()]

    def op(state: dict[str, Any]) -> None:
        item = find(state, ident)
        if item is None or item.get("state") not in (OPEN, HAS):
            return
        #: BRIEF 859c (b): A PASS SPENDS THE ASK'S PRESSURE, kept note or slip
        #: alike: its want is back at nothing and the next pass comes when it
        #: has regrown (`held_wants`). No cap and no count decides it.
        item["last_pass_at"] = round(float(now), 3)
        if slipped:
            #: BRIEF 859b: A PASS THAT SPOKE INSTEAD IS NO PASS (465): counted
            #: as a slip and its work is still owed. BRIEF 859c (b): its own
            #: opening is kept, so the next pass is shown it (`pass_observation`).
            item["slips"] = as_int(item.get("slips")) + 1
            item[SLIP_OPENING] = truncate(clean_subject(opening), OPENING_CHARS)
            return
        item.pop(SLIP_OPENING, None)
        item["passes"] = as_int(item.get("passes")) + 1
        for text in kept:
            _note(item, kind="reflect", text=text, now=now, run_id=run_id)
        if gist:
            _note(item, kind="thought", text=gist, now=now, run_id=run_id)

    try:
        if find(load(store), ident) is None:
            return False
        wrote = cas_update(store, STATE, [op], writer=WRITER, shape=_shape)
        item = find(wrote or {}, ident)
        _ledger(store, {"event": EV_PASS, "id": ident, "run_id": run_id,
                        "slipped": bool(slipped),
                        "kept": 0 if slipped else len(kept) + (1 if gist else 0),
                        "passes": as_int((item or {}).get("passes"))})
        return wrote is not None
    except Exception:  # noqa: BLE001 - accounting never costs the pass
        log.warning("asked: a pass on %s was not recorded", ident, exc_info=True)
        return False


def on_line(store: StoreLike, key: str, *, kind: str, text: str = "", source: str = "",
            run_id: str = "", now: float) -> bool:
    """A pass's DETAIL or RESOLVE naming his ask, applied to it: a DETAIL is a
    note with its source; a RESOLVE is what it came to (`RAN_OUT` when it has
    honestly run out), and the item then has something and goes on the agenda
    at once. False when no open item answers. Never raises."""
    ident = _ident(key)
    result: dict[str, bool] = {"hit": False}

    def op(state: dict[str, Any]) -> None:
        item = find(state, ident)
        if item is None or item.get("state") not in (OPEN, HAS):
            return
        result["hit"] = True
        if kind == "DETAIL":
            _note(item, kind="detail", text=text, now=now, run_id=run_id, source=source)
            return
        said = " ".join(str(source or text or "").split())
        ran_out = said.lower().startswith(RAN_OUT)
        if ran_out:
            said = said[len(RAN_OUT):].lstrip(" :-,")
        item["came_to"] = {"at": round(float(now), 3), "text": truncate(said, TEXT_CHARS),
                           "ran_out": ran_out, **({"run_id": run_id} if run_id else {})}
        item["state"] = HAS

    try:
        wrote = cas_update(store, STATE, [op], writer=WRITER, shape=_shape)
    except Exception:  # noqa: BLE001
        log.warning("asked: a line on %s was not kept", ident, exc_info=True)
        return False
    if wrote is None or not result["hit"]:
        return False
    if kind != "DETAIL":
        item = find(wrote, ident) or {}
        _ledger(store, {"event": EV_CAME_TO, "id": ident, "run_id": run_id,
                        "ran_out": bool((item.get("came_to") or {}).get("ran_out"))})
        try:
            made = item_for(item)
            if made is not None:
                agenda.offer(store, made, now=now)
        except Exception:  # noqa: BLE001 - the collect offers it then
            log.warning("asked: %s was not offered at once", ident, exc_info=True)
    return True


# ------------------------------------------------------------- back to him


def item_for(item: Mapping[str, Any]) -> agenda.Item | None:
    """The ONE agenda item an ask that came to something is: origin `asked`,
    any opening, kept until told (no shelf), its words by `store_key`
    (`note`). None for any other state. PURE."""
    if item.get("state") != HAS or not item.get("came_to"):
        return None
    key = key_of(item)
    what = display(item)
    return agenda.Item(subject=f"{item.get('id')} {what}"[:120], origin=ORIGIN,
                       best_moment=agenda.MOMENT_ANY, value_asked=VALUE,
                       until_told=key, store_key=key,
                       why=truncate("he asked you to think this over and you came to "
                                    "something; tell him it is the thing he asked", 240),
                       topic_key=cooling.topic_key(what))


def agenda_items(store: StoreLike, *, now: float, tz: str = DEFAULT_TZ) -> list[agenda.Item]:
    """THE AGENDA WRITER: one item per ask that came to something, untold."""
    del now, tz
    out: list[agenda.Item] = []
    for item in load(store)[ITEMS]:
        made = item_for(item)
        if made is not None:
            out.append(made)
    return out


def note(store: StoreLike, key: str) -> str:
    """The words its item is raised with: that he asked it to think this over,
    and what it came to (`residents.note_for_key`)."""
    item = by_key(store, key)
    if item is None:
        return ""
    came = item.get("came_to") or {}
    what = display(item)
    if came.get("ran_out"):
        return truncate(f"You asked me to think over \"{what}\". I've honestly run out: "
                        f"{came.get('text') or 'nothing more came to me'}", NOTE_CHARS)
    return truncate(f"You asked me to think over \"{what}\". What I came to: "
                    f"{came.get('text') or ''}", NOTE_CHARS)


def grounds(store: StoreLike, key: str) -> list[Any]:
    """His turns that asked it, and what it came to (its own thought)."""
    from .telling import THOUGHT, Ground, his_turn

    item = by_key(store, key)
    if item is None:
        return []
    out = [g for g in (his_turn(store, t) for t in (item.get("turns") or ())[:2])
           if g is not None]
    came = item.get("came_to") or {}
    if came.get("text"):
        out.append(Ground(standing=THOUGHT, text=str(came["text"])))
    return out


def told(store: StoreLike, key: str, *, now: float) -> bool:
    """Its item was spoken: the ask is told and closed. Never raises."""
    ident = _ident(key)
    hit = {"n": False}

    def op(state: dict[str, Any]) -> None:
        item = find(state, ident)
        if item is not None and item.get("state") == HAS:
            item["state"] = TOLD
            item["told_at"] = round(float(now), 3)
            hit["n"] = True

    wrote = cas_update(store, STATE, [op], writer=WRITER, shape=_shape)
    if wrote is None or not hit["n"]:
        return False
    _ledger(store, {"event": EV_TOLD, "id": ident})
    return True


def drop(store: StoreLike, *, what: str = "", why: str = "", now: float,
         turn: int | None = None) -> dict[str, Any] | None:
    """HE DROPPED ONE ("never mind that"): the open item his words are about
    (the one whose words share most with `what`; with no words, or only one
    open, the newest) is retracted -- `dropped`, nothing deleted -- and its
    agenda item, if any, taken off. The item, or None. Never raises."""
    try:
        state = load(store)
    except Exception:  # noqa: BLE001
        return None
    live = [i for i in state[ITEMS] if i.get("state") in (OPEN, HAS)]
    if not live:
        return None
    mine = _words(what) - _ASKING_WORDS
    target = None
    if mine:
        scored = [(len(mine & _words(f"{i.get('what')} {i.get('why')} {i.get('context')}")), i)
                  for i in live]
        top = max(scored, key=lambda s: (s[0], as_float(s[1].get("asked_at"))))
        target = top[1] if top[0] > 0 else None
    if target is None and (not mine or len(live) == 1):
        target = max(live, key=lambda i: as_float(i.get("last_asked_at", i.get("asked_at"))))
    if target is None:
        return None
    return drop_id(store, str(target.get("id")), why=why, now=now, turn=turn)


def drop_id(store: StoreLike, ident: str, *, why: str = "", now: float,
            turn: int | None = None, by: str = BY_TOOL) -> dict[str, Any] | None:
    """Retract the ask `ident` (open or with something): `dropped`, nothing
    deleted, its agenda item taken off. The item, or None. Never raises."""

    def op(rows: dict[str, Any]) -> None:
        item = find(rows, ident)
        if item is not None and item.get("state") in (OPEN, HAS):
            item["state"] = DROPPED
            item["dropped_at"] = round(float(now), 3)
            item["dropped_why"] = truncate(" ".join(str(why or "").split()), WHY_CHARS)
            if turn:
                item["dropped_turn"] = int(turn)

    wrote = cas_update(store, STATE, [op], writer=WRITER, shape=_shape)
    if wrote is None:
        return None
    _ledger(store, {"event": EV_DROPPED, "id": ident, "turn": turn, "by": by})
    try:
        board = agenda.load(store, now=now)
        gone = [str(r.get("id")) for r in board.get("items") or ()
                if agenda.kept_until_told(r) == f"{KEY_PREFIX}{ident}"]
        if gone:
            for ref in gone:
                agenda.drop(board, ref)
            agenda.save(store, board)
    except Exception:  # noqa: BLE001 - the collect offers nothing for it now
        log.warning("asked: %s's agenda item was not taken off", ident, exc_info=True)
    return find(wrote, ident)


# ------------------------------------------------------------- what he means


def clean_subject(text: object) -> str:
    """One short line, no line breaks, no quotes around it. PURE."""
    line = " ".join(str(text or "").split()).strip(" \"'")
    return truncate(line, SUBJECT_CHARS)


def display(item: Mapping[str, Any]) -> str:
    """BRIEF 859b (2): how an ask reads: its subject, else his words."""
    return str(item.get("subject") or item.get("what") or "")


def needs_subject(store: StoreLike, *, ids: Sequence[str] = ()) -> list[dict[str, Any]]:
    """The asks that want a subject derived: open or with something and none
    yet; or, named by `ids`, those again (a re-derivation)."""
    want = {_ident(i) for i in ids}
    rows = load(store)[ITEMS]
    if want:
        return [i for i in rows if str(i.get("id")) in want]
    return [i for i in rows if i.get("state") in (OPEN, HAS) and not i.get("subject")]


def exchange_around(store: StoreLike, item: Mapping[str, Any], *, before: int = 4,
                    after: int = 5) -> str:
    """The exchange his first ask came in: a few turns before and after it, his
    words and the robot's replies (no instruction rows), as `him:`/`me:`
    lines. Falls back to the item's kept context. Never raises."""
    turns = [as_int(t) for t in item.get("turns") or () if as_int(t)]
    if not turns:
        return str(item.get("context") or "")
    first = min(turns)
    try:
        row = store.query("turns", where={"id": first}, limit=1)
        session = str((row[0] if row else {}).get("session_id") or item.get("session") or "")
        rows = list(reversed(store.query(
            "turns", where={"session_id": session, "id": {"<": first}},
            order="id desc", limit=before * 3)))
        rows += store.query("turns", where={"session_id": session, "id": {">=": first}},
                            order="id asc", limit=after * 3)
    except Exception:  # noqa: BLE001
        return str(item.get("context") or "")
    out: list[str] = []
    for r in rows:
        if r.get("role") == "assistant":
            text = re.sub(r"\[[A-Z]+:[^\]]*\]", "", str(r.get("text") or ""))
            out.append("me: " + " ".join(text.split()))
        elif _his(r):
            out.append("him: " + " ".join(str(r.get("text") or "").split()))
    return truncate("\n".join(o for o in out if len(o) > 4), 2000)


def set_subject(store: StoreLike, ident: str, subject: str, *, now: float,
                by: str = BY_BACKSTOP) -> bool:
    """Write an ask's subject (his words stay as they are). Never raises."""
    line = clean_subject(subject)
    if not line:
        return False
    ident = _ident(ident)

    def op(state: dict[str, Any]) -> None:
        item = find(state, ident)
        if item is not None:
            item["subject"] = line
            item["subject_at"] = round(float(now), 3)

    try:
        wrote = cas_update(store, STATE, [op], writer=WRITER, shape=_shape)
    except Exception:  # noqa: BLE001
        return False
    if wrote is None or find(wrote, ident) is None:
        return False
    _ledger(store, {"event": EV_SUBJECT, "id": ident, "by": by, "chars": len(line)})
    return True


# ------------------------------------------------------------- his word drops it

#: BRIEF 859b (3): HIS WITHDRAWAL of an ask: "never mind that", "forget the
#: name thing", "you don't need to think about that".
_WITHDRAW = re.compile(
    r"\b(?:never\s*mind|forget\s+(?:about\s+)?(?:it|that|this|the)\b"
    r"|(?:you\s+)?(?:don't|do\s+not)\s+(?:need|have)\s+to\s+(?:think|worry)\s+about"
    r"|no\s+need\s+to\s+think\s+about|don't\s+worry\s+about\s+(?:it|that|the)"
    r"|scratch\s+that|drop\s+(?:it|that|the))", re.I)
#: The withdrawals that name nothing and may mean the one ask just made.
_BARE_WITHDRAW = re.compile(
    r"^\W*(?:oh,?\s*|ah,?\s*|actually,?\s*)?(?:never\s*mind(?:\s+(?:that|it))?"
    r"|(?:you\s+)?(?:don't|do\s+not)\s+(?:need|have)\s+to\s+think\s+about\s+(?:it|that)"
    r"|don't\s+worry\s+about\s+(?:it|that))\W*$", re.I)
_WITHDRAW_WORDS = frozenset(
    "never mind forget about don't need have think worry scratch drop that this it the "
    "thing stuff whole idea anymore any more actually okay yeah".split())


def is_withdrawal(text: object) -> bool:
    """Does this turn of his take an ask back? PURE."""
    return bool(_WITHDRAW.search(" ".join(str(text or "").split())))


def withdrawal_target(state: Mapping[str, Any], text: str, *, now: float,
                      session: str = "") -> dict[str, Any] | None:
    """The one open ask his withdrawal means, or None when it cannot tell: the
    ask whose subject (and words) share most with his, one alone at the top;
    with nothing named, the one ask open, if he asked it in this exchange
    (`JOIN_S`). PURE."""
    live = [i for i in state.get(ITEMS) or () if i.get("state") in (OPEN, HAS)
            and (not session or i.get("session") in ("", session))]
    if not live:
        return None
    mine = _words(text) - _WITHDRAW_WORDS - _ASKING_WORDS
    if mine:
        scored = sorted(((len(mine & _words(f"{i.get('subject')} {i.get('what')} "
                                                f"{i.get('why')}")), i) for i in live),
                        key=lambda s: -s[0])
        if scored[0][0] > 0 and (len(scored) == 1 or scored[1][0] < scored[0][0]):
            return scored[0][1]
        return None
    if _BARE_WITHDRAW.match(text) and len(live) == 1 and now - as_float(
            live[0].get("last_asked_at", live[0].get("asked_at"))) <= JOIN_S:
        return live[0]
    return None


def _op_ask_which(kw: Mapping[str, Any]) -> Callable[[dict[str, Any]], Any]:
    def op(state: dict[str, Any]) -> None:
        state[ASK_WHICH] = {"turn": int(kw["turn"]), "at": round(float(kw["now"]), 3),
                            "ids": list(kw.get("ids") or ())}
    return op


def _op_asked_which(turn: int) -> Callable[[dict[str, Any]], Any]:
    def op(state: dict[str, Any]) -> None:
        held = state.get(ASK_WHICH)
        if isinstance(held, Mapping) and as_int(held.get("turn")) < int(turn):
            state.pop(ASK_WHICH, None)
    return op


def ask_which_block(store: StoreLike) -> str:
    """BRIEF 859b (3): the line his next request carries when his withdrawal
    named no single ask: the open asks by subject, and to ask him which he
    means; nothing was dropped. "" otherwise. Never raises."""
    try:
        state = load(store)
    except Exception:  # noqa: BLE001
        return ""
    held = state.get(ASK_WHICH)
    if not isinstance(held, Mapping):
        return ""
    ids = {str(i) for i in held.get("ids") or ()}
    live = [i for i in state[ITEMS] if i.get("state") in (OPEN, HAS)
            and (not ids or str(i.get("id")) in ids)]
    if not live:
        return ""
    names = "; ".join(f"\"{truncate(display(i), 120)}\"" for i in live)
    return (f"{ASK_WHICH_HEAD}, and you could not tell which. Nothing was dropped. "
            f"Still open: {names}. Ask him which he meant; when he says, call "
            "think_over with drop and that one in `what`.")


# ------------------------------------------------------------- his asking about it


def state_words(item: Mapping[str, Any]) -> str:
    """Where an ask stands, in words. PURE."""
    st = item.get("state")
    passes = as_int(item.get("passes"))
    came = item.get("came_to") or {}
    if st == DROPPED:
        return "he dropped it"
    if st == TOLD:
        return f"told him what I came to: {came.get('text') or ''}".strip()
    if st == HAS:
        return (f"I have run out on it: {came.get('text') or ''}" if came.get("ran_out")
                else f"I came to something, not told him yet: {came.get('text') or ''}")
    if not passes:
        return "open; I have not got to it yet"
    notes = [str(n.get("text") or "") for n in (item.get("notes") or ())
             if isinstance(n, Mapping)][-2:]
    so_far = "; ".join(truncate(n, 160) for n in notes if n)
    return (f"open; {passes} pass{'es' if passes != 1 else ''} on it so far"
            + (f", what I have: {so_far}" if so_far else ", nothing worth telling yet"))


def state_line(item: Mapping[str, Any]) -> str:
    """The line his reply carries when he asks about it (the warm route) and the
    console's sentence: when he asked, what, and where it stands. PURE."""
    when = iso(as_float(item.get("asked_at")))[:10] if item.get("asked_at") else ""
    return truncate(" · ".join(p for p in (
        when, f"he asked me to think over: {display(item)}", state_words(item))
        if p), NOTE_CHARS)


def warm_words(item: Mapping[str, Any]) -> str:
    """The words its warm vector is made of: what, why and the exchange."""
    return " ".join(str(item.get(k) or "")
                    for k in ("subject", "what", "why", "context")).strip()


def console_detail(_key: str, item: Mapping[str, Any], now: float) -> dict[str, Any]:
    """What one item shows beside its sentence on the console."""
    came = item.get("came_to") or {}
    return {"state": item.get("state"), "passes": as_int(item.get("passes")),
            "subject": str(item.get("subject") or ""), "slips": as_int(item.get("slips")),
            "asked_age_s": (round(max(0.0, now - as_float(item.get("asked_at"))), 1)
                            if item.get("asked_at") else None),
            "turns": list(item.get("turns") or ()), "by": item.get("by"),
            "has": came.get("text") or "", "ran_out": bool(came.get("ran_out"))}


def counts(store: StoreLike) -> dict[str, int]:
    """How many asks stand in each state."""
    out = {s: 0 for s in STATES}
    for item in load(store)[ITEMS]:
        if item.get("state") in out:
            out[str(item["state"])] += 1
    return out


def copy_state(store: StoreLike) -> dict[str, Any]:
    """A planning copy of the row (the catch-up's dry run)."""
    return copy.deepcopy(load(store))


__all__ = ["ASK_WHICH", "ask_which_block", "OPENING_CHARS", "SLIP_OPENING", "opening",
           "ASK_WANT_MAX", "WANT_PREFIX", "clean_subject",
           "display", "drop_id",
           "exchange_around", "held_wants", "is_withdrawal", "needs_subject", "set_subject",
           "withdrawal_target", "work_for", "ASKED_WEIGHT", "BY_BACKSTOP", "BY_TOOL",
           "DROPPED", "HAS", "ITEMS", "KEY_PREFIX",
           "OPEN", "ORIGIN", "STATE", "STATES", "TOLD", "agenda_items", "apply_plan", "ask",
           "backstop", "bare", "by_key", "console_detail", "copy_state", "counts", "drop",
           "exchange_before", "grounds", "is_ask", "is_key", "item_for", "items", "key_of",
           "load", "next_to_work", "note", "note_pass", "on_line", "pass_observation",
           "place", "plan_turns", "state_line", "state_words", "told", "warm_words",
           "work_line"]
