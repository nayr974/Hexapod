"""BRIEF 750: the follower's note -- where the talk is, as the robot reads it.

The design is `docs/research/the-thread-note-design-2026-12-02.md` sections
3.1 to 3.3 and 3.5 (its T1 row). His words (2026-12-02): "something that
might reason about and hold the next step in a conversation", and "What about
the small model following the ongoing conversation".

ONE ROW, `state.social.thread` (`STATE_KEY`), rewritten by a Tier B pass at
each utterance STT finalises, addressed to the robot or overheard:

* `on`: the subject in hand, at most `ON_WORDS` words;
* `open`: at most `OPEN_MAX` things open between them, each a `kind`
  (`asked`: a question of the robot's he has not answered; `owed_by_him`: he
  said he would come back to it; `owed_by_me`: the robot said it would look
  or tell) with a CITE -- the id of a turn the pass was SHOWN, checked here in
  code against the turns it was shown and the role the kind needs (`asked` and
  `owed_by_me` the robot's, `owed_by_him` a person's); no cite, no item. The
  time of each item is its cited turn's stamp, set here, worded in 733b's
  bands (`stamps.when_words`);
* `speakers` (the labels heard in this talk, from STT's speaker labels),
  `to_me` (was the last utterance addressed to the robot: yes, no, unclear)
  and `role` (in the talk, or beside it).

WHO WRITES IT. For his addressed turn the note rides 725's after-exchange
judgement (`mind_loop.curiosity_answers.AnswerJudge`) where that call runs --
one call, its schema gaining `thread` (`Fold`) -- and when it does not run (no
curiosity close to the exchange) the follower's own call writes it at the same
point (`Follower.write`). An overheard utterance has no exchange: the follower
writes the note at its row (`Follower.overheard`, from `RunEngine.overheard`).
His onset aborts the follower's own call as it aborts the judgement (decision
216); either is asked again after, and the previous note stands meanwhile.

WHO READS IT. The reply: a block of at most `BLOCK_TOKENS` at the changing
tail of the prompt (`assembly.THREAD_SLOT`, above 506's own-line block, which
stays), worded as the robot's own read (`HEADER`). The note is FROZEN at his
speech onset (`freeze`): the speculation at his pause and the commit read the
same text (`block`), until that turn's reply has finished (`release`). An
overheard utterance moves `on` and `to_me` and is worded as heard, never as
told (741's rule: `OVERHEARD_ON`, `OVERHEARD_OWED`).

DROPPED AT THE TALK'S END: the brain's own conversation-ended edge (509's
arming row, `own_line.ended_after`) after the note was written drops it --
the block is "" and the next pass starts with no previous note.

BRIEF 755: THE NEXT MOVE AND WHAT A TALK LEAVES BEHIND (the design's T2 and
T3; his answers of 2026-12-02: "I would expect it's a task or immediate
action, depending on the context", "Not never").

* `move`: `rest` (the default, no reason needed), `follow` (on what he just
  said: 719's hand-back is this move, no second mechanism), `tell` (an agenda
  item on `on` that is due on its own price: `due_tell(on)`, else rest), `ask`
  (the open `asked` item again; none open, rest). `follow` and `ask` pay
  `move_cost`: `QUESTION_WEIGHT` for each of the robot's replies in a row
  that ended in a question, and `QUIET_WEIGHT` times how far the talk is from
  lively (`mind.engagement`); a move whose cost reaches `MOVE_BUDGET` rests.
  A quiet talk alone never reaches it (his "Not never"); three questions in
  a row do. The block says how many of its last replies ended in a question
  and offers the move as "If it fits"; the reply decides.
* `owed_by_me` carries a `route`: `web` or `memory` starts that lookup AT
  ONCE, off the voice path (`Follower.execute`, the registry's own tools),
  and what it finds is offered through 730's found (`found.add_owed`), linked
  to the talk and citing the robot's own turn; `none` becomes a goal at the
  talk's end (`goals.mint`, the cite in its motivation).
* `owed_by_him` at the talk's end is a follow-up candidate for 730's producer
  with his turn as its cite (`followups.add_talk_candidate`).

BRIEF 786: THE WORDING OF `ask`. `ask` is offered only once he has spoken
since the question and not answered it; while the robot's question is the
talk's last line (the note is written after the reply) he has not had his
turn, and the move is `rest`. On the live Tier B the old wording wrote `ask`
there 21 times in 24, this one 3 in 24 (`bench/786/pooled.txt`). Self-agreement
on `to_me`, `role` and `move` over the same 12 requests: 9.33 of 12 (old,
6 pairs) and 9.67 (this, 6 pairs) -- within the old wording's own pair-to-pair
spread (8 to 11). The sampling (JUDGING, no console override) and the field
order (`open` before the three) were not the lever; a `to_me` reworded to "the
last line a person spoke" read worse (7 of 12) and was not kept.

NOT BUILT HERE: `to_me` offered to the addressing gate, and the console's
conversation view of the note.
"""

from __future__ import annotations

import asyncio
import contextvars
import datetime as _dt
import logging
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from mind.common import row_writer

log = logging.getLogger("brain.social.thread_note")

WRITER = "brain.social.thread_note"
STATE_KEY = "social.thread"
#: The gateway's consumer tag and deferrable scope of the follower's own call.
CONSUMER = "thread_note"
TIER = "b"
PRIORITY = 1
DEADLINE_S = 8.0
#: About 45 output tokens (the design's 3.2); the bound keeps the reply whole.
MAX_TOKENS = 160
#: What the fold adds to 725's call's budget.
FOLD_TOKENS = 120

ON_WORDS = 6
OPEN_MAX = 2
WHAT_WORDS = 12
SPEAKERS_MAX = 4
#: The talk's turns one pass is shown, oldest first (append-only: only the
#: newest utterance is uncached).
TALK_TURNS = 24
LINE_CHARS = 280
#: The reply's block, at most (the design's 3.3).
BLOCK_TOKENS = 60

ASKED = "asked"
OWED_BY_HIM = "owed_by_him"
OWED_BY_ME = "owed_by_me"
KINDS = (ASKED, OWED_BY_HIM, OWED_BY_ME)
#: The role a kind's cited turn must have.
KIND_ROLE = {ASKED: "assistant", OWED_BY_ME: "assistant", OWED_BY_HIM: "user"}
TO_ME = ("yes", "no", "unclear")
ROLES = ("in", "beside")
OVERHEARD = "overheard"
#: BRIEF 755: the moves, and their price.
REST, FOLLOW, TELL, ASK = "rest", "follow", "tell", "ask"
MOVES = (REST, FOLLOW, TELL, ASK)
ROUTES = ("none", "web", "memory")
QUESTION_WEIGHT = 0.34
QUIET_WEIGHT = 0.6
MOVE_BUDGET = 1.0
ENGAGEMENT_STATE = "mind.engagement"
BY_JUDGEMENT = "judgement"
BY_FOLLOWER = "follower"

HEADER = "## Where we are, as I read it"
ON_LINE = "On: {on}."
OVERHEARD_ON = "Overheard, not said to me: they are on {on}."
ASKED_LINE = "Open: I asked him “{what}” {when}; he has not answered."
OWED_HIM_LINE = "Open: he said he would come back to {what} ({when})."
OVERHEARD_OWED = "Overheard, not said to me: he would come back to {what} ({when})."
OWED_ME_LINE = "Open: I said I would {what} ({when})."
QUESTIONS_LINE = "My last {n} replies ended in a question."
QUESTION_LINE = "My last reply ended in a question."
MOVE_LINES = {FOLLOW: "If it fits: go on from what he just said.",
              TELL: "If it fits: tell him {tell}.",
              ASK: "If it fits: ask again what I asked."}

SYSTEM = (
    "You follow a conversation a small robot on a desk is in or beside, and keep "
    "a short note of where it stands. You are shown the talk so far, oldest first, "
    "each line with its turn number and who spoke (the robot, or a person by the "
    "label speech recognition gave them; a line marked (not to the robot) was "
    "overheard), and the robot's previous note.\n"
    "Write the note:\n"
    "- on: the subject in hand, in a few words, the person's own where he "
    "named it;\n"
    "- open: the one or two things still open between them, each with its kind and "
    "the NUMBER of the turn it comes from: \"asked\" (a question the robot asked "
    "that he has not answered; cite the robot's turn), \"owed_by_him\" (he said "
    "he would come back to something; cite his turn), \"owed_by_me\" (the robot "
    "said it would look something up or tell him something; cite the robot's "
    "turn); \"what\" is a few words saying what it is. Nothing open is an empty "
    "list; never an item without its turn number;\n"
    "- speakers: the speaker labels heard in this talk;\n"
    "- to_me: was the LAST line addressed to the robot: yes, no or unclear;\n"
    "- role: \"in\" when the robot is in the talk, \"beside\" when people are "
    "talking near it and not with it;\n"
    "- move: what the robot might do next if it fits: \"rest\" (the default), "
    "\"follow\" (go on from what he just said), \"tell\" (bring up something it "
    "has to tell on this subject), \"ask\" (ask its open question again, only when "
    "he has spoken since it was asked and his words did not answer it; while the "
    "robot's question is the last line he has not had his turn, and the move is "
    "\"rest\").\n"
    "For an owed_by_me item, \"route\": \"web\" or \"memory\" when keeping it is "
    "a lookup (and \"query\": a few search words), else \"none\".\n"
    "An overheard line can place the talk; it is never something told to the robot.")


def schema(cites: Sequence[int] = ()) -> dict[str, Any]:
    """The note's JSON schema; `cites` (the turns shown) bound the numbers."""
    cite: dict[str, Any] = {"type": "integer"}
    if cites:
        cite = {"type": "integer", "minimum": min(cites), "maximum": max(cites)}
    return {
        "type": "object", "additionalProperties": False,
        "required": ["on", "open", "speakers", "to_me", "role", "move"],
        "properties": {
            "on": {"type": "string", "maxLength": 80},
            "open": {"type": "array", "maxItems": OPEN_MAX, "items": {
                "type": "object", "additionalProperties": False,
                "required": ["kind", "cite", "what"],
                "properties": {"kind": {"type": "string", "enum": list(KINDS)},
                               "cite": cite,
                               "what": {"type": "string", "maxLength": 120},
                               "route": {"type": "string", "enum": list(ROUTES)},
                               "query": {"type": "string", "maxLength": 120}}}},
            "speakers": {"type": "array", "maxItems": SPEAKERS_MAX,
                         "items": {"type": "string", "maxLength": 40}},
            "to_me": {"type": "string", "enum": list(TO_ME)},
            "role": {"type": "string", "enum": list(ROLES)},
            "move": {"type": "string", "enum": list(MOVES)},
        },
    }


def _one(text: Any) -> str:
    return " ".join(str(text or "").split())


def _words(text: Any, n: int) -> str:
    return " ".join(_one(text).split()[:n]).strip(" .,;:")


def _epoch(value: Any) -> float | None:
    if isinstance(value, int | float) and not isinstance(value, bool):
        return float(value)
    if not value:
        return None
    try:
        return _dt.datetime.fromisoformat(str(value).replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None


# -- the talk, as the pass is shown it ------------------------------------

def talk_started(store: Any, now: float) -> float | None:
    """The newest conversation-ended edge at or before `now` (509's arming
    row), or None: the talk began after it. Never raises."""
    from . import own_line

    try:
        got = store.query("ledger", where={"source": own_line.ENDED_SOURCE,
                                           "event": own_line.ENDED_EVENT},
                          order="id desc", limit=own_line.ENDED_SCAN)
    except Exception:  # noqa: BLE001 - no edge read is a talk from the turns
        return None
    for entry in got:
        body = entry.get("json")
        if not isinstance(body, Mapping) or body.get("trigger") != own_line.ENDED_TRIGGER:
            continue
        at = _epoch(body.get("at")) or _epoch(entry.get("ts"))
        if at is not None and at <= now:
            return at
    return None


def talk(store: Any, session_id: str, *, now: float, upto: int | None = None
         ) -> list[dict[str, Any]]:
    """The talk's turns, oldest first: this session's since the last
    conversation-ended edge, at most `TALK_TURNS`, a line he talked past left
    out (687). Never raises."""
    from .. import row_keys as rk

    where: dict[str, Any] = {"session_id": str(session_id)}
    if upto is not None:
        where["id"] = {"<=": int(upto)}
    try:
        rows = store.query("turns", where=where, order="id desc", limit=TALK_TURNS)
    except Exception:  # noqa: BLE001 - no talk read is no pass
        log.warning("thread: the talk was not read", exc_info=True)
        return []
    began = talk_started(store, now)
    out = []
    for row in reversed(rows):
        if rk.is_superseded(row) or not _one(row.get("text")):
            continue
        at = _epoch(row.get("ts"))
        if began is not None and at is not None and at <= began:
            continue
        out.append(dict(row))
    return out


def label(row: Mapping[str, Any]) -> str:
    if row.get("role") == "assistant":
        return "robot"
    return _one(row.get("speaker")) or "someone"


def transcript(rows: Sequence[Mapping[str, Any]]) -> str:
    """One line a turn: `[id] who: words`, an overheard one marked."""
    lines = []
    for row in rows:
        text = _one(row.get("text"))
        if len(text) > LINE_CHARS:
            text = text[:LINE_CHARS - 1] + "…"
        mark = " (not to the robot)" if row.get("source") == OVERHEARD else ""
        lines.append(f"[{int(row['id'])}] {label(row)}{mark}: {text}")
    return "\n".join(lines)


def user_message(rows: Sequence[Mapping[str, Any]], previous: Mapping[str, Any] | None) -> str:
    out = ["The talk so far:", transcript(rows), ""]
    if previous:
        items = "; ".join(f"{i.get('kind')} [{i.get('cite')}] {i.get('what')}"
                          for i in previous.get("open") or ())
        out.append(f"Your previous note: on: {previous.get('on') or ''}; "
                   f"open: {items or 'nothing'}; to_me: {previous.get('to_me') or ''}; "
                   f"role: {previous.get('role') or ''}.")
    else:
        out.append("Your previous note: none (the talk is new).")
    return "\n".join(out)


# -- the note -------------------------------------------------------------

def questions_in_a_row(rows: Sequence[Mapping[str, Any]]) -> int:
    """BRIEF 755: how many of the robot's replies, newest first, ended in a
    question before one that did not. Pure."""
    n = 0
    for row in reversed(rows):
        if row.get("role") != "assistant":
            continue
        if not _one(row.get("text")).rstrip("\"'”’ ").endswith("?"):
            break
        n += 1
    return n


def move_cost(questions: int, lively: float) -> float:
    """BRIEF 755: what a `follow` or an `ask` costs. Pure."""
    quiet = 1.0 - max(0.0, min(1.0, float(lively)))
    return round(QUESTION_WEIGHT * max(0, int(questions)) + QUIET_WEIGHT * quiet, 4)


def liveliness(store: Any) -> float:
    """`mind.engagement`'s level against its lively mark, 0 to 1. Never raises."""
    from mind.common import read_state

    from mind import engagement

    row = read_state(store, ENGAGEMENT_STATE) or {}
    try:
        return max(0.0, min(1.0, float(row.get("level") or 0.0) / engagement.LIVELY_AT))
    except (TypeError, ValueError, ZeroDivisionError):
        return 0.0


def choose_move(reply: Mapping[str, Any], items: Sequence[Mapping[str, Any]], on: str, *,
                questions: int, lively: float,
                due_tell: Callable[[str], Any] | None) -> tuple[str, float, str]:
    """`(move, its cost, what to tell)`: the pass's move, held to what stands
    and priced. Pure but for `due_tell`."""
    move = reply.get("move") if reply.get("move") in MOVES else REST
    cost = move_cost(questions, lively) if move in (FOLLOW, ASK) else 0.0
    tell = ""
    if move == ASK and not any(i.get("kind") == ASKED for i in items):
        move = REST
    if move == TELL:
        tell = _one(due_tell(on) if (due_tell is not None and on) else "")
        if not tell:
            move = REST
    if move in (FOLLOW, ASK) and cost >= MOVE_BUDGET:
        move = REST
    return move, cost, tell


def validate(reply: Any, rows: Sequence[Mapping[str, Any]], *, session_id: str,
             now: float, by: str, lively: float = 1.0,
             due_tell: Callable[[str], Any] | None = None) -> dict[str, Any] | None:
    """The note to write, or None for a reply that is not a note. An open item
    whose cite is not a turn shown, or not of the role its kind needs, is
    dropped: no cite, no item. Pure."""
    if not isinstance(reply, Mapping):
        return None
    on = reply.get("on")
    if not isinstance(on, str):
        return None
    shown = {int(r["id"]): r for r in rows}
    items = []
    for item in reply.get("open") or ():
        if not isinstance(item, Mapping) or len(items) >= OPEN_MAX:
            continue
        kind, cite = item.get("kind"), item.get("cite")
        if kind not in KINDS or isinstance(cite, bool) or not isinstance(cite, int):
            continue
        turn = shown.get(cite)
        if turn is None or turn.get("role") != KIND_ROLE[kind]:
            continue
        what = _words(item.get("what"), WHAT_WORDS)
        if not what:
            continue
        entry = {"kind": kind, "cite": cite, "what": what, "at": _epoch(turn.get("ts")),
                 "overheard": turn.get("source") == OVERHEARD}
        if kind == OWED_BY_ME:
            #: BRIEF 755 (b): how keeping it goes.
            route = item.get("route") if item.get("route") in ROUTES else "none"
            entry.update(route=route, query=_words(item.get("query") or what, WHAT_WORDS))
        items.append(entry)
    labels = {label(r) for r in rows}
    speakers = [s for s in (_one(x) for x in reply.get("speakers") or ()
                            if isinstance(x, str)) if s in labels][:SPEAKERS_MAX]
    last = rows[-1] if rows else {}
    to_me = reply.get("to_me") if reply.get("to_me") in TO_ME else "unclear"
    if last.get("source") == OVERHEARD:
        #: STT's gate already ruled it not addressed; the pass never makes an
        #: overheard line told.
        to_me = "no"
    return {"session_id": str(session_id), "at": round(float(now), 3),
            "on": _words(on, ON_WORDS), "open": items, "speakers": speakers,
            "to_me": to_me, "role": reply.get("role") if reply.get("role") in ROLES else "in",
            "since": int(rows[0]["id"]) if rows else None,
            "upto": int(last["id"]) if last else None,
            "overheard": last.get("source") == OVERHEARD, "by": by,
            **_moved(reply, items, _words(on, ON_WORDS), rows, lively, due_tell)}


def _moved(reply: Mapping[str, Any], items: Sequence[Mapping[str, Any]], on: str,
           rows: Sequence[Mapping[str, Any]], lively: float,
           due_tell: Callable[[str], Any] | None) -> dict[str, Any]:
    questions = questions_in_a_row(rows)
    move, cost, tell = choose_move(reply, items, on, questions=questions, lively=lively,
                                   due_tell=due_tell)
    return {"move": move, "move_cost": cost, "tell": tell, "questions_in_a_row": questions,
            "lively": round(float(lively), 3)}


def read(store: Any) -> dict[str, Any] | None:
    try:
        got = store.get("state", STATE_KEY)
    except Exception:  # noqa: BLE001 - an unreadable note is no note
        return None
    value = got.get("json") if isinstance(got, Mapping) else None
    return dict(value) if isinstance(value, Mapping) and value.get("at") else None


#: 750 (planning's fix 1): the standing note, carried in memory from its
#: write, so his onset reads nothing on the loop. `known` is False until this
#: process has written or dropped one (a restart: the row is read off the
#: loop, at the reply's read-ahead).
_STANDING: dict[str, Any] = {"known": False, "note": None}


def reset() -> None:
    """Forget the in-memory note and every freeze (a test, a new store)."""
    _STANDING.update(known=False, note=None)
    _FROZEN.clear()


def write(store: Any, note: Mapping[str, Any]) -> bool:
    try:
        store.set("state", STATE_KEY, {"json": dict(note)}, writer=WRITER)
        _STANDING.update(known=True, note=dict(note))
        return True
    except Exception:  # noqa: BLE001 - a note never costs the talk
        log.warning("thread: the note was not written", exc_info=True)
        return False


def drop(store: Any) -> bool:
    """The talk ended: the note goes (an empty row)."""
    try:
        store.set("state", STATE_KEY, {"json": {}}, writer=WRITER)
        _STANDING.update(known=True, note=None)
        return True
    except Exception:  # noqa: BLE001
        return False


def ended(store: Any, note: Mapping[str, Any]) -> bool:
    """Did the conversation end after the note was written? Never raises."""
    from . import own_line

    try:
        return bool(own_line.ended_after(store, {"at": note.get("at")}))
    except Exception:  # noqa: BLE001 - unread is not ended
        return False


def current(store: Any, session_id: str) -> dict[str, Any] | None:
    """The standing note of `session_id`'s talk, or None. A note the talk's
    end has passed is dropped here. Never raises."""
    note = read(store)
    if not note or str(note.get("session_id") or "") != str(session_id or ""):
        return None
    if ended(store, note):
        end_talk(store, note)
        return None
    return note


def _turn_row(store: Any, ident: int) -> dict[str, Any] | None:
    try:
        got = store.query("turns", where={"id": int(ident)}, limit=1)
    except Exception:  # noqa: BLE001
        return None
    return dict(got[0]) if got else None


def end_talk(store: Any, note: Mapping[str, Any], *, now: float | None = None) -> dict[str, int]:
    """BRIEF 755 (b, c): the talk is over. What he owes is a follow-up
    candidate citing his turn; what the robot owes that was no lookup becomes
    a goal citing its own turn. Then the note goes. Never raises."""
    from mind import followups, fragment, hearing

    at = time.time() if now is None else float(now)
    out = {"followups": 0, "goals": 0}
    try:
        owed: list[tuple[str, str]] = []
        for item in note.get("open") or ():
            row = _turn_row(store, int(item.get("cite") or 0))
            if row is None:
                continue
            #: BRIEF 825: an item that is a doubt about what was heard, or that
            #: rests on an overheard turn alone, ends with the talk it arose
            #: in: the repair was the talk's to make (`fragment.refused`).
            if item.get("kind") in (OWED_BY_HIM, OWED_BY_ME) and hearing.refused_on(
                    store, site=fragment.SITE_THREAD_NOTE, text=str(item.get("what") or ""),
                    refs=[row], now=at, writer=WRITER) is not None:
                out["hearing"] = out.get("hearing", 0) + 1
                continue
            if item.get("kind") == OWED_BY_HIM and not item.get("overheard"):
                #: BRIEF 803: what he owes on a turn of his that was cut off is
                #: not carried past the talk: a fragment is clarified in its
                #: exchange or never (the refusal on `fragment.refused`).
                if fragment.refused_on(store, site=fragment.SITE_THREAD_NOTE, refs=[row],
                                       now=at, writer=WRITER) is not None:
                    out["fragments"] = out.get("fragments", 0) + 1
                    continue
                if followups.add_talk_candidate(store, about=str(item.get("what") or ""),
                                                cite=row, now=at):
                    out["followups"] += 1
            elif item.get("kind") == OWED_BY_ME and item.get("route", "none") == "none":
                owed.append((str(item.get("what") or ""),
                             f"I said I would, in our talk (turn {int(item['cite'])}): "
                             f"{_one(row.get('text'))[:160]}"))
        if owed:
            out["goals"] = owed_goals(store, owed, now=at)
    except Exception:  # noqa: BLE001 - the hand-off never costs the talk's end
        log.warning("thread: the talk's end was not handed on", exc_info=True)
    drop(store)
    return out


@row_writer
def owed_goals(store: Any, owed: Sequence[tuple[str, str]], *, now: float) -> int:
    """BRIEF 755 (b): each `(title, motivation)` a goal; one guarded run
    (552): a read, the mints, the save, no side effect between."""
    from mind import goals

    state = goals.load(store)
    made = sum(1 for title, why in owed
               if goals.mint(state, title=title, now=now, motivation=why) is not None)
    if made:
        goals.save(store, state, now=now)
    return made



def render(note: Mapping[str, Any], *, now: float, count: Callable[[str], int] | None = None
           ) -> str:
    """The reply's block, at most `BLOCK_TOKENS`: items go from the last, then
    the subject is cut. "" for a note with nothing to say. Pure."""
    from ..context.blocks import approx_tokens
    from ..context.stamps import when_words
    from .own_line import his_zone

    count = count or approx_tokens
    on = _one(note.get("on"))
    head = (OVERHEARD_ON if note.get("overheard") else ON_LINE).format(on=on) if on else ""
    items = []
    for item in note.get("open") or ():
        when = (when_words(item.get("at"), now, his_zone())
                if item.get("at") is not None else "")
        what = _one(item.get("what"))
        kind = item.get("kind")
        if kind == ASKED:
            items.append(ASKED_LINE.format(what=what, when=when).replace(" ;", ";"))
        elif kind == OWED_BY_HIM:
            line = OVERHEARD_OWED if item.get("overheard") else OWED_HIM_LINE
            items.append(line.format(what=what, when=when).replace(" ()", ""))
        elif kind == OWED_BY_ME:
            items.append(OWED_ME_LINE.format(what=what, when=when).replace(" ()", ""))
    #: BRIEF 755: how many of its replies ended in a question, and the move.
    n = int(note.get("questions_in_a_row") or 0)
    asked_line = (QUESTIONS_LINE.format(n=n) if n > 1 else QUESTION_LINE) if n else ""
    move = note.get("move")
    move_line = (MOVE_LINES[move].format(tell=_one(note.get("tell")))
                 if move in MOVE_LINES else "")
    while True:
        body = [x for x in (head, *items, asked_line, move_line) if x]
        if not body:
            return ""
        text = "\n".join([HEADER, *body])
        if count(text) <= BLOCK_TOKENS:
            return text
        if move_line:
            move_line = ""
        elif items:
            items.pop()
        elif head:
            words = head.split()
            if len(words) <= 3:
                return ""
            head = " ".join(words[:-1])


# -- frozen at his onset ----------------------------------------------------

#: session -> the block as it stood at his onset. Process memory: one brain.
_FROZEN: dict[str, dict[str, Any]] = {}


def freeze(store: Any, session_id: str, *, now: float | None = None) -> None:
    """His speech onset: the note his reply will read, taken NOW and READ
    NOTHING (the onset is the voice path; planning's fix 1): the in-memory
    note and the instant. The first build that reads it (`block`, from the
    read-ahead off the loop) checks the talk's end and renders it once, and
    the speculation at his pause and the commit read that same text."""
    note = _STANDING["note"] if _STANDING["known"] else None
    if note is not None and str(note.get("session_id") or "") != str(session_id):
        note = None
    _FROZEN[str(session_id)] = {"known": bool(_STANDING["known"]), "note": note,
                                "now": time.time() if now is None else float(now),
                                "text": None}


def subject(session_id: str) -> tuple[bool, str]:
    """BRIEF 799: `(known, on)` -- the subject of `session_id`'s talk, from
    memory and READING NOTHING (the memory legs ask it on his partial): the
    note frozen at his onset, else the standing one. `known` is False when
    this process has not written or dropped a note yet (a restart; the
    caller reads the row off the loop). `on` is "" for no subject."""
    session = str(session_id or "")
    frozen = _FROZEN.get(session)
    known, note = ((frozen["known"], frozen["note"]) if frozen is not None
                   else (bool(_STANDING["known"]), _STANDING["note"]))
    if not known:
        return False, ""
    if not note or str(note.get("session_id") or "") != session:
        return True, ""
    return True, _one(note.get("on"))


def release(session_id: str) -> None:
    """That turn's reply is done (or the utterance was overheard): the next
    build reads the note live until the next onset."""
    _FROZEN.pop(str(session_id), None)


def block(store: Any, session_id: str, *, now: float | None = None) -> str:
    """The reply's block for `session_id`: the frozen text while a turn of his
    is in hand, else the standing note rendered now. Never raises."""
    session = str(session_id or "")
    frozen = _FROZEN.get(session)
    if frozen is not None:
        if frozen["text"] is None:
            try:
                note = frozen["note"]
                if not frozen["known"]:
                    note = current(store, session)
                elif note is not None and ended(store, note):
                    note = None
                frozen["text"] = render(note, now=frozen["now"]) if note else ""
            except Exception:  # noqa: BLE001 - a turn is never lost to the note
                log.warning("thread: the frozen note was not rendered", exc_info=True)
                frozen["text"] = ""
        return str(frozen["text"])
    try:
        note = current(store, session)
        return render(note, now=time.time() if now is None else now) if note else ""
    except Exception:  # noqa: BLE001 - a turn is never lost to the note
        log.warning("thread: the note could not be read for the turn", exc_info=True)
        return ""


# -- the writer ---------------------------------------------------------------

@dataclass
class Fold:
    """What the note adds to one call: the talk it was shown, the previous
    note, and the words and schema it adds."""

    session_id: str
    rows: list[dict[str, Any]]
    previous: dict[str, Any] | None
    system: str = SYSTEM
    tokens: int = FOLD_TOKENS
    applied: dict[str, Any] | None = field(default=None)

    @property
    def cites(self) -> list[int]:
        return [int(r["id"]) for r in self.rows]

    def schema(self) -> dict[str, Any]:
        return schema(self.cites)

    def user(self) -> str:
        return user_message(self.rows, self.previous)


class Follower:
    """The note's writer: the follower's own call, and the fold for 725's."""

    def __init__(self, store: Any, gateway: Any, *, hold: Callable[[], Any] | None = None,
                 now: Callable[[], float] = time.time, session_id: str = "reachy",
                 due_tell: Callable[[str], Any] | None = None,
                 execute: Callable[[str, str], Any] | None = None) -> None:
        self.store = store
        #: BRIEF 755: the agenda item on a subject that is due (`tell`), and
        #: the registry's tools for an `owed_by_me` lookup.
        self.due_tell = due_tell
        self.execute = execute
        self.owed_tasks: list[asyncio.Task[Any]] = []
        self._owed_started: set[int] = set()
        self.gateway = gateway
        self._hold = hold or (lambda: getattr(gateway, "ambient_hold", None))
        self.now = now
        self.session_id = session_id
        self.task: asyncio.Task[Any] | None = None
        self.pending: list[tuple[str, int | None]] = []
        self.scopes: list[Any] = []
        self._loop: asyncio.AbstractEventLoop | None = None
        self.counters: dict[str, int] = {
            "written": 0, "folded": 0, "own_calls": 0, "failed": 0, "dropped_items": 0,
            "aborted_onset": 0, "overheard": 0, "ended": 0}

    # -- what one pass is shown -------------------------------------------

    def prepare(self, session_id: str, *, upto: int | None = None) -> Fold | None:
        """On a worker thread: the talk and the previous note. None with no
        talk."""
        now = self.now()
        previous = read(self.store)
        if previous and (str(previous.get("session_id") or "") != str(session_id)
                         or ended(self.store, previous)):
            if str(previous.get("session_id") or "") == str(session_id):
                end_talk(self.store, previous, now=now)
            else:
                drop(self.store)
            self.counters["ended"] += 1
            previous = None
        rows = talk(self.store, session_id, now=now, upto=upto)
        if not rows:
            return None
        return Fold(session_id=str(session_id), rows=rows, previous=previous)

    def apply(self, fold: Fold, reply: Any, *, by: str) -> dict[str, Any] | None:
        """The pass's reply, checked and written; None when it was not a note
        (the previous note stands)."""
        note = validate(reply, fold.rows, session_id=fold.session_id, now=self.now(), by=by,
                        lively=liveliness(self.store), due_tell=self.due_tell)
        if note is None:
            self.counters["failed"] += 1
            return None
        offered = len((reply or {}).get("open") or ()) if isinstance(reply, Mapping) else 0
        self.counters["dropped_items"] += max(0, offered - len(note["open"]))
        if write(self.store, note):
            self.counters["written"] += 1
            if by == BY_JUDGEMENT:
                self.counters["folded"] += 1
            fold.applied = note
            self._owed(note)
            return note
        return None

    # -- BRIEF 755 (b): what the robot said it would look up, at once --------

    def _owed(self, note: Mapping[str, Any]) -> None:
        if self.execute is None:
            return
        for item in note.get("open") or ():
            cite = int(item.get("cite") or 0)
            if (item.get("kind") != OWED_BY_ME or item.get("route") not in ("web", "memory")
                    or cite in self._owed_started):
                continue
            self._owed_started.add(cite)
            try:
                loop = asyncio.get_running_loop()
            except RuntimeError:
                #: Called from a worker thread: the loop is the follower's.
                loop = self._loop
            if loop is None:
                continue
            loop.call_soon_threadsafe(self._start_owed, dict(item),
                                      str(note.get("session_id") or ""))

    def _start_owed(self, item: dict[str, Any], session_id: str) -> None:
        self.owed_tasks.append(asyncio.get_running_loop().create_task(
            self.look_up(item, session_id), context=contextvars.Context()))

    async def look_up(self, item: Mapping[str, Any], session_id: str) -> dict[str, Any] | None:
        """One owed lookup, off the voice path; what it found is a found item
        linked to the talk, citing the robot's turn. Never raises."""
        import json as _json

        from mind import found

        tool = "web_search" if item.get("route") == "web" else "recall_memory"
        query = str(item.get("query") or item.get("what") or "")
        try:
            result = await self.execute(tool, _json.dumps({"query": query}))
            body = getattr(result, "result", result)
            if not isinstance(body, Mapping) or not body.get("ok"):
                return None
            if tool == "web_search":
                from ..tools.web import guard_search_text

                text = guard_search_text(query, str(body.get("text") or "")) \
                    if body.get("count") else ""
                raw = str(body.get("text") or "")
            else:
                raw = text = str(body.get("block") or body.get("text") or "")
            if not text.strip():
                return None
            return await asyncio.to_thread(
                found.add_owed, self.store, what=str(item.get("what") or ""), text=raw,
                source=raw, cite=int(item.get("cite") or 0), session=session_id,
                now=self.now())
        except Exception:  # noqa: BLE001 - a lookup never costs the talk
            log.warning("thread: an owed lookup failed", exc_info=True)
            return None

    # -- the entries ----------------------------------------------------------

    def overheard(self, *, session_id: str, turn_id: int | None = None) -> bool:
        """An overheard utterance's row is written: the note follows it. Never
        raises; True when taken."""
        try:
            if str(session_id) != self.session_id:
                return False
            #: The freeze stands: an overheard line while he speaks does not
            #: change what his reply reads (his next onset takes a new one).
            self.counters["overheard"] += 1
            self._enqueue(str(session_id), turn_id)
            return True
        except Exception:  # noqa: BLE001 - cross-talk never costs a turn
            log.exception("thread: the overheard utterance was not taken")
            return False

    def exchange_done(self, session_id: str) -> None:
        """His turn's reply is done: the freeze for it is spent."""
        release(session_id)

    def on_onset(self) -> bool:
        """Decision 216: his onset aborts the follower's own call (asked again
        after), and the note is frozen for his turn."""
        stopped = False
        for scope in list(self.scopes):
            for call in list(getattr(scope, "calls", ()) or ()):
                try:
                    if call.abort("speech onset", force=True):
                        scope.lost.append("speech onset")
                        stopped = True
                except Exception:  # noqa: BLE001
                    continue
        if stopped:
            self.counters["aborted_onset"] += 1
        freeze(self.store, self.session_id, now=self.now())
        return stopped

    def _enqueue(self, session_id: str, turn_id: int | None) -> None:
        self.pending.append((session_id, turn_id))
        if self.task is None or self.task.done():
            loop = asyncio.get_running_loop()
            self.task = loop.create_task(self._drain(), context=contextvars.Context())

    async def _drain(self) -> None:
        while self.pending:
            session_id, turn_id = self.pending.pop(0)
            #: A later utterance's pass reads this one too: only the newest goes.
            if self.pending and self.pending[-1][0] == session_id:
                continue
            await self.write(session_id, upto=turn_id)

    async def write(self, session_id: str, *, upto: int | None = None) -> dict[str, Any] | None:
        """The follower's own call: asked again until no onset took it."""
        from ..gateway import AmbientAborted, deferrable
        from ..scheduler.hold import wait_to_start

        self._loop = asyncio.get_running_loop()
        while True:
            await wait_to_start(self._hold(), tier_b=True)
            fold = await asyncio.to_thread(self.prepare, session_id, upto=upto)
            if fold is None:
                return None
            with deferrable.deferrable(CONSUMER, nested=True) as scope:
                self.scopes.append(scope)
                try:
                    reply = await self._call(fold)
                except (AmbientAborted, asyncio.CancelledError):
                    if not scope.lost:
                        raise
                    reply = None
                except Exception as exc:  # noqa: BLE001 - a failed pass keeps the note
                    log.info("thread: the follower's call failed (%s)", exc)
                    reply = None
                finally:
                    self.scopes.remove(scope)
            if scope.lost:
                continue
            self.counters["own_calls"] += 1
            if reply is None:
                self.counters["failed"] += 1
                return None
            return await asyncio.to_thread(self.apply, fold, reply, by=BY_FOLLOWER)

    async def _call(self, fold: Fold) -> Any:
        from ..gateway import JsonRequest
        from ..turn import sampling as _sampling

        if self.gateway is None:
            raise RuntimeError("no gateway")
        req = JsonRequest(
            tier=TIER, priority=PRIORITY, deadline_s=DEADLINE_S,
            messages=[{"role": "system", "content": SYSTEM},
                      {"role": "user", "content": fold.user()}],
            schema=fold.schema(), schema_name="thread_note", max_tokens=MAX_TOKENS,
            **_sampling.request_kwargs(_sampling.JUDGING), tags={"consumer": CONSUMER})
        return await asyncio.wait_for(self.gateway.complete_json(req), DEADLINE_S + 1.0)

    def health(self) -> dict[str, Any]:
        return dict(self.counters)



#: BRIEF 755 (a): an agenda item is due for `tell` when its want against its
#: raise pressure (`agenda.item_want`) is at least its origin's own value.
DUE_WANT = 1.0


def agenda_due_on(store: Any, on: str, *, now: float | None = None) -> str:
    """The subject of an agenda item on `on` (a shared content word) that is
    due on its own price, not raised today, or "". Never raises."""
    from mind.recount import content

    from mind import agenda

    try:
        at = time.time() if now is None else float(now)
        words = content(on)
        if not words:
            return ""
        state = agenda.load(store, now=at)
        for row in state.get("items") or ():
            item = agenda.from_row(row)
            if item is None or agenda.was_raised(state, str(row.get("id") or "")):
                continue
            if not (content(item.subject) & words):
                continue
            if agenda.item_want(state, row, now=at) >= DUE_WANT:
                return _words(item.subject, WHAT_WORDS)
    except Exception:  # noqa: BLE001 - no read is no tell
        log.debug("thread: the agenda was not read for tell", exc_info=True)
    return ""
