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
import time
from collections.abc import Callable, Iterable, Mapping, Sequence
from typing import Any

from . import agenda, cooling, robot_name
from .common import (
    DEFAULT_TZ,
    StoreLike,
    append_ledger,
    as_float,
    as_int,
    epoch,
    iso,
    read_state,
    truncate,
    write_state,
)
from .common import cas_update as _cas_update_whole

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
#: BRIEF 859d: an ask joined into the held ask on its subject (`merge`):
#: kept, never deleted, `merged_into` naming the one it joined.
MERGED = "merged"
#: BRIEF 971: HE ANSWERED IT HIMSELF. The ask is closed by his own answer (the
#: name ask, by the rename: decision 416), kept, never deleted, with his words
#: on it (`ANSWERED_WORDS`); not talked of, not worked (`workable`).
ANSWERED = "answered"
ANSWERED_AT = "answered_at"
ANSWERED_WORDS = "answered_words"
ANSWERED_BY = "answered_by"
STATES: tuple[str, ...] = (OPEN, HAS, TOLD, DROPPED, MERGED, ANSWERED)

BY_TOOL = "think_over"
BY_BACKSTOP = "backstop"

EV_OPENED = "asked.opened"
EV_JOINED = "asked.joined"
EV_PASS = "asked.pass"
EV_CAME_TO = "asked.came_to"
EV_TOLD = "asked.told"
EV_DROPPED = "asked.dropped"
EV_ANSWERED = "asked.answered"
EV_SUBJECT = "asked.subject"
EV_ASK_WHICH = "asked.ask_which"
#: BRIEF 859d: one ask merged into another (both ids), a held ask back to
#: open on his word, and a kept-notes window rebuilt by the repeat check.
EV_MERGED = "asked.merged"
EV_REOPENED = "asked.reopened"
EV_NOTES = "asked.notes_rebuilt"
MERGED_INTO = "merged_into"
#: BRIEF 859d (b): why the last pass is owed again: it spoke instead
#: (859b/c) or every line it kept repeated one already kept.
SLIP_KIND = "slip_kind"
SLIP_REPEATED = "repeated"
#: BRIEF 859d (A), planning's ruling: HIS OWN WORDS on an ask (his candidates,
#: "Could be EB.") are held on the item apart from its kept notes, never in
#: the twelve and never pushed out while the ask lives; every pass sees them.
HIS = "his"
#: BRIEF 926 (d): a word of his on `HIS` that is not on the ask's subject
#: ("Morning, robot."), marked so, kept, and read by nothing that works it.
OFF_SUBJECT = "off_subject"
#: BRIEF 969 (2): how his turn came onto an ask (`rides`, `talk_how`): by his
#: own line, or as a CARRY (his previous turn rode and the robot's reply
#: between is on the ask); and a robot line inside such a chain.
ON_HIS = "his"
ON_CARRY = "carry"
IN_CHAIN = "in_chain"
#: The talk's two sides as `turns.role` spells them.
ROLE_HIS = "user"
ROLE_ROBOT = "assistant"
#: The most lines of talk before his turn the chain reads (`talk_before`).
TALK_LINES = 24
#: BRIEF 969 (3): the names the ask's pass is weighing, plain strings, written
#: with its standing text (`write_standing`), from its `REFLECT CANDIDATES:`
#: line (`CANDIDATES_HEAD`, `candidates_from`).
CANDIDATES = "candidates"
CANDIDATES_HEAD = "CANDIDATES:"
CANDIDATES_MAX = 12
#: His turns kept beside a join: the run of the exchange just before it, back
#: to the first gap longer than this between two turns, at most this many.
EXCHANGE_GAP_S = 120.0
HIS_NOTES_MAX = 6
#: BRIEF 859e: WHERE ITS THINKING STANDS. ONE text on the item beside his
#: words and outside the twelve (`STANDING_TEXT`, with when and by which run
#: it was written): every pass is shown it after his words, and the console
#: card, the agenda item and the warm route read it as the ask's state. Not
#: `standing`, which is the item's pick weight. `LOST_SINCE` is the fact that
#: a kept note has left the twelve since the text was last written: a pass
#: then is asked, in the same call, to restate it as one `REFLECT STANDING:`
#: line (`STANDING_HEAD`), which replaces it; the old text stays in the ledger
#: on an `asked.standing` row. No count and no interval decides it.
STANDING_TEXT = "standing_text"
STANDING_AT = "standing_at"
STANDING_RUN = "standing_run"
LOST_SINCE = "lost_since_standing"
STANDING_HEAD = "STANDING:"
STANDING_CHARS = 900
EV_STANDING = "asked.standing"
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
#: BRIEF 890: HIS WORDS ON IT ARE PRESSURE ON ITS WANT. Each word of his
#: placed on the ask (`HIS`, 888's `place_talk` or a join) since its last pass
#: counts as `ASK_GROW_HL_S` of waiting more: it halves what is left to
#: `ASK_WANT_MAX`, so more words are more want and a pass follows the talk. No
#: timer and no count triggers it; a pass spends them with the wait.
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


def _cues(text: object) -> Iterable[tuple[str, re.Match[str]]]:
    """Each (clause, cue) of his that asks the robot (not his own, not a
    question now, not negated)."""
    words = " ".join(str(text or "").split())
    for clause in re.split(r"[.;!?\n]+", words):
        for found in _CUE.finditer(clause):
            before = clause[:found.start()]
            if _OWN.search(before) or _NOW_QUESTION.search(before) or _NEGATED.search(before):
                continue
            yield clause, found


def is_ask(text: object) -> bool:
    """Is this turn of his a long-tail ask of the robot? Deterministic. PURE."""
    return next(iter(_cues(text)), None) is not None


#: BRIEF 859d (A): HIS WORD TO KEEP AT IT. "Well, let's keep thinking it
#: over", "Let's think on that a bit more": an ask whose cue names nothing of
#: its own (it, that, over, on) with a word of going on. It is the held ask
#: of the exchange, never a new one.
_CONTINUE = re.compile(r"\b(?:keep|kept|still|continue|carry\s+on|more|again|further)\b", re.I)
_CUE_POINTS = frozenset("over through it that this them things on".split())


def continues(text: object) -> bool:
    """Does his ask tell it to go on with one already held? PURE."""
    for clause, found in _cues(text):
        last = found.group(0).split()[-1].lower()
        if last in _CUE_POINTS and _CONTINUE.search(clause):
            return True
    return False


def _words(text: object) -> set[str]:
    from .curiosity import keywords

    return keywords(str(text or ""))


def bare(what: object) -> bool:
    """An ask with no subject of its own ("just think it over"). PURE."""
    return not (_words(what) - _ASKING_WORDS)


# ------------------------------------------------------------- one ask per subject

#: BRIEF 859d (a): ONE ASK PER SUBJECT. A new ask is compared with every ask
#: that is open or has something by 854b's check (`curiosity.repeat_of`'s
#: rule: the whole lines AND the lines without a producer's head both at or
#: over `curiosity.LINE_REPEAT_BAR`, 707's embedder, made brain-side) on its
#: lines: his words (`what`) and, when there is one, its subject. Any line of
#: the new ask repeating any line of a held ask is a repeat: it joins that ask
#: and writes no twin.


def ask_lines(what: object, subject: object = "") -> list[str]:
    """An ask's lines for the repeat check: its words and its subject. PURE."""
    out: list[str] = []
    for text in (" ".join(str(what or "").split()), clean_subject(subject)):
        if text and text not in out:
            out.append(text)
    return out


def item_lines(item: Mapping[str, Any]) -> list[str]:
    return ask_lines(item.get("what"), item.get("subject"))


def embed_lines(lines: Iterable[str]) -> list[str]:
    """The texts the brain embeds for `lines`: each, and each without a
    producer's head (854b's second vector). PURE."""
    from .curiosity import question_of

    out: list[str] = []
    for line in lines:
        for text in (str(line or ""), question_of(str(line or ""))):
            if text.strip() and text not in out:
                out.append(text)
    return out


def repeat_score(a: str, b: str, vectors: Mapping[str, Sequence[float]] | None) -> float | None:
    """854b's check on two lines: the whole cosine when the whole lines AND
    the lines without their heads are at or over the bar; else None (and None
    with no vector for either). PURE."""
    from .curiosity import LINE_REPEAT_BAR, _line_cosine, question_of

    if not vectors:
        return None
    whole = _line_cosine(vectors, None, a, b)
    if whole is None or whole < LINE_REPEAT_BAR:
        return None
    qa, qb = question_of(a), question_of(b)
    if (qa, qb) != (a, b):
        headless = _line_cosine(vectors, None, qa, qb)
        if headless is None or headless < LINE_REPEAT_BAR:
            return None
    return whole


def same_ask(state: Mapping[str, Any], *, what: object, subject: object = "",
             vectors: Mapping[str, Sequence[float]] | None,
             exclude: Iterable[str] = ()) -> tuple[dict[str, Any], float] | None:
    """The held ask (open or with something) this ask repeats, and the best
    cosine, or None. PURE."""
    if not vectors:
        return None
    skip = {_ident(e) for e in exclude}
    mine = ask_lines(what, subject)
    best: tuple[dict[str, Any], float] | None = None
    for item in state.get(ITEMS) or ():
        if item.get("state") not in (OPEN, HAS) or str(item.get("id")) in skip:
            continue
        for line in mine:
            for theirs in item_lines(item):
                score = repeat_score(line, theirs, vectors)
                if score is not None and (best is None or score > best[1]):
                    best = (item, score)
    return best


def held_lines(store: StoreLike, *, what: object = "", subject: object = "") -> list[str]:
    """What the brain embeds before judging a new ask: its lines and every
    held ask's (`embed_lines`)."""
    lines = ask_lines(what, subject)
    #: BRIEF 943 (d): `think_over` is on the turn: the standing row.
    for item in load_standing(store)[ITEMS]:
        if item.get("state") in (OPEN, HAS):
            lines.extend(item_lines(item))
    return embed_lines(lines)


def _activity(item: Mapping[str, Any]) -> float:
    """When the ask was last asked or came to something."""
    came = item.get("came_to") or {}
    return max(as_float(item.get("last_asked_at", item.get("asked_at"))),
               as_float(came.get("at") if isinstance(came, Mapping) else None))


#: Words that carry nothing to work on: "Okay.", "Yeah."
_FILLER = frozenset(
    "okay ok yeah yes yep no nope hmm um uh ah oh sure right alright cool nice thanks thank "
    "you hi hello hey buddy robot well so and the a just".split()) | frozenset(
        robot_name.NAMES_LOWER)


def _filler(text: object) -> bool:
    return not (set(re.findall(r"[a-z0-9']+", str(text or "").lower())) - _FILLER)


def _item_words(item: Mapping[str, Any]) -> set[str]:
    came = item.get("came_to") or {}
    texts = [str(item.get(k) or "") for k in ("subject", "what", "why", "context")]
    texts += [str(n.get("text") or "") for n in item.get("notes") or () if isinstance(n, Mapping)]
    texts.append(str(came.get("text") or "") if isinstance(came, Mapping) else "")
    return _words(" ".join(texts))


def adds_work(item: Mapping[str, Any], words: object) -> bool:
    """BRIEF 859d (a): do his words add something to work on? At least
    `JOIN_MIN_SHARED` content words the ask does not already hold (in its
    subject, words, reason, exchange, notes or what it came to). PURE."""
    fresh = _words(words) - _ASKING_WORDS - _FILLER - _item_words(item)
    return len(fresh) >= JOIN_MIN_SHARED


#: A question of his to the robot now ("What have you been doing?") is not
#: a word on the ask.
_QUESTION_NOW = re.compile(r"^\W*(?:and\s+|so\s+)?(?:what|how|why|when|where|who|which|do|does|did"
                           r"|are|is|have|has|can|will|would)\b.*\?\W*$", re.I)


def his_words(row: Mapping[str, Any]) -> dict[str, Any] | None:
    """BRIEF 859d (A): a turn of his as a word on an ask, `{turn, at, text}`,
    or None: his own channel, words that carry something (not "okay"), not a
    question to it now, not a withdrawal. PURE."""
    text = " ".join(str(row.get("text") or "").split())
    #: "Could be EB." names a candidate in words too short to be keywords; an
    #: ask with nothing of its own ("Yeah, just think it over.") says nothing.
    if (not _his(row) or not text or _filler(text) or (is_ask(text) and bare(text))
            or _QUESTION_NOW.match(text) or is_withdrawal(text)):
        return None
    return {"turn": as_int(row.get("id")), "at": round(as_float(epoch(row.get("ts"))), 3),
            "text": truncate(text, TEXT_CHARS)}


def talk_words(row: Mapping[str, Any]) -> dict[str, Any] | None:
    """BRIEF 926 (b): his turn in the talk on an ask as a word on it,
    `{turn, at, text}`, or None: his own channel, not filler ("Okay."), not a
    withdrawal. Unlike `his_words`, a question of his ("Is Runa the one
    that also means moon?") is a word on the subject: the talk is on it.
    PURE."""
    text = " ".join(str(row.get("text") or "").split())
    if not _his(row) or not text or _filler(text) or is_withdrawal(text):
        return None
    return {"turn": as_int(row.get("id")), "at": round(as_float(epoch(row.get("ts"))), 3),
            "text": truncate(text, TEXT_CHARS)}


def his_lines_from(rows_desc: Iterable[Mapping[str, Any]],
                   row: Mapping[str, Any]) -> list[dict[str, Any]]:
    """BRIEF 859d (A): his words in the exchange just before `row`
    (`rows_desc`: the session's earlier turns, newest first), back to the
    first gap longer than `EXCHANGE_GAP_S`; not asks themselves; oldest
    first. PURE."""
    out: list[dict[str, Any]] = []
    after = as_float(epoch(row.get("ts")))
    for r in rows_desc:
        at = as_float(epoch(r.get("ts")))
        if not at or after - at > EXCHANGE_GAP_S:
            break
        after = at
        got = None if is_ask(r.get("text")) else his_words(r)
        if got is not None:
            out.append(got)
        if len(out) >= HIS_NOTES_MAX:
            break
    return list(reversed(out))


def his_lines_before(store: StoreLike, row: Mapping[str, Any]) -> list[dict[str, Any]]:
    """`his_lines_from` over the store's turns before `row`. Never raises."""
    try:
        rows = store.query("turns", where={"session_id": str(row.get("session_id") or ""),
                                           "id": {"<": as_int(row.get("id"))}},
                           order="id desc", limit=HIS_NOTES_MAX * 4)
    except Exception:  # noqa: BLE001
        return []
    return his_lines_from(rows, row)


def add_his(item: dict[str, Any], words: Iterable[Mapping[str, Any]]) -> int:
    """His words onto the ask's own list (`HIS`), oldest first, a turn or a
    text already there not again. Never trimmed. The number added. PURE but
    for `item`."""
    have = [dict(h) for h in item.get(HIS) or () if isinstance(h, Mapping)]
    added = 0
    for w in words:
        text = truncate(" ".join(str(w.get("text") or "").split()), TEXT_CHARS)
        turn = as_int(w.get("turn"))
        if not text or any((turn and as_int(h.get("turn")) == turn) or h.get("text") == text
                           for h in have):
            continue
        have.append({"turn": turn, "at": round(as_float(w.get("at")), 3), "text": text})
        added += 1
    have.sort(key=lambda h: as_float(h.get("at")))
    item[HIS] = have
    return added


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


# ------------------------------------------------------- the standing row

#: BRIEF 943 (d) (decision 393, as 941 split the pages): THE TURN READS THE
#: ASKS BY THEIR STANDING ROW, NEVER WHOLE. The whole row keeps every ask it
#: ever held (dropped, merged: the archive) and stays the record, read off the
#: turn (`load`: the pass, the backstop, the merge, the console). The turn-side
#: readers (the warm memory's ask items, the `ask_which` and working blocks,
#: `think_over`'s held lines) read `mind.standing.asked`'s face: the asks still
#: talked about (`TALK_STATES`) and the `ask_which` hold. The row's one writer
#: (every change is `cas_update` below) writes it after the whole row lands.
STANDING_STATE = "mind.standing.asked"
#: The whole row's own stamp, put on by every landing write, so a standing
#: row from an EARLIER landing never overwrites a later one's.
WRITTEN_AT = "written_at"


def standing_row(state: Mapping[str, Any]) -> dict[str, Any]:
    """The standing row of a whole asks row: the asks still talked about and
    the `ask_which` hold, nothing dropped or merged. Pure."""
    row: dict[str, Any] = {ITEMS: [dict(i) for i in (state.get(ITEMS) or ())
                                   if isinstance(i, Mapping) and i.get("state") in TALK_STATES],
                           "row_ts": state.get(WRITTEN_AT)}
    if isinstance(state.get(ASK_WHICH), Mapping):
        row[ASK_WHICH] = dict(state[ASK_WHICH])
    return row


def _stamp(row: dict[str, Any]) -> None:
    row[WRITTEN_AT] = time.time()


def cas_update(store: StoreLike, name: str, ops: Sequence[Callable[[dict[str, Any]], Any]],
               *, writer: str,
               shape: Callable[[dict[str, Any] | None], dict[str, Any]] | None = None
               ) -> dict[str, Any] | None:
    """`common.cas_update` for this row, stamped, and the standing row
    written from the row as it landed (BRIEF 943 (d))."""
    wrote = _cas_update_whole(store, name, [*ops, _stamp], writer=writer, shape=shape)
    if wrote is not None and name == STATE:
        write_standing_row(store, wrote)
    return wrote


def _later(held: object, mine: object) -> bool:
    try:
        return float(held) > float(mine)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return False


def write_standing_row(store: StoreLike, state: Mapping[str, Any]) -> bool:
    """Write the standing row from the whole row as it landed; one from a
    LATER landing is kept. Never raises."""
    row = standing_row(state)
    held = read_state(store, STANDING_STATE)
    if isinstance(held, Mapping) and _later(held.get("row_ts"), row.get("row_ts")):
        return False
    return write_state(store, STANDING_STATE, row, writer=WRITER)


def load_standing(store: StoreLike) -> dict[str, Any]:
    """THE TURN-SIDE READ: the standing row in `load`'s shape. A store whose
    standing row was never written (before 943 (d)'s catch-up) is read whole
    once and cut to the standing face. Never raises."""
    row = read_state(store, STANDING_STATE)
    if not isinstance(row, Mapping):
        whole = read_state(store, STATE)
        row = standing_row(whole) if isinstance(whole, Mapping) else {}
    return {ITEMS: [dict(i) for i in (row.get(ITEMS) or ()) if isinstance(i, Mapping)],
            **({ASK_WHICH: dict(row[ASK_WHICH])} if isinstance(row.get(ASK_WHICH), Mapping)
               else {})}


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
          context: str = "", subject: str = "", said: str = "",
          vectors: Mapping[str, Sequence[float]] | None = None,
          his_notes: Sequence[Mapping[str, Any]] = (), on: str = "",
          at: float | None = None, how: str = ON_HIS,
          lexicon: Any = None) -> tuple[str, dict[str, Any]]:
    """Where an ask goes on `state` (changed in place): `kept` (an item already
    cites this turn or run), `joined` or `reopened` (a held ask of the same
    subject; `reopened` when it had something and his words give it more to
    work on), or `opened`. BRIEF 859d: a held ask is found, in this order, by
    the repeat check (`same_ask`, when the brain gave `vectors`), by his word
    to keep at it (`continues`: the held ask of this session most lately
    asked or come to), by shared words, or, for a bare ask, as the newest of
    this exchange. `said` is his turn's own words when `what` is the reply's
    (the tool's). BRIEF 888 (a): with `on` (an ask's key) it is his turn in
    the talk on that ask, not an ask: `placed`, his words (`said`) held
    apart from the twelve (`add_his`) and when (`TALK_AT`); nothing else of
    the ask moves (`missing` when it is not one still talked of). BRIEF 969
    (d): and his words on it re-sorted by its subject (`resort_his`, `how`:
    whether his line came on by itself or as a carry). PURE but for
    `state`."""
    rows = state.setdefault(ITEMS, [])
    if on:
        held = find(state, on)
        if held is None or held.get("state") not in TALK_STATES:
            return "missing", {}
        when = float(now if at is None else at)
        own = talk_words({"id": turn, "ts": iso(when), "role": "user", "source": "voice",
                          "text": said}) if said else None
        add_his(held, [own] if own is not None else [])
        if own is not None:
            #: BRIEF 969 (2): placed on the ask by the chain (his line, or a
            #: carry), so said: the re-sort judges the rest.
            for h in held.get(HIS) or ():
                if isinstance(h, dict) and h.get("text") == own["text"] and not h.get(ON_BY):
                    h[ON_BY] = how or ON_HIS
        resort_his(held, now=float(now), lexicon=lexicon)
        held[TALK_AT] = round(when, 3)
        return "placed", held
    for item in rows:
        if (turn and int(turn) in [as_int(t) for t in item.get("turns") or ()]) or (
                run_id and run_id in (item.get("runs") or ())):
            return "kept", item
    live = [i for i in rows if i.get("state") in (OPEN, HAS)]
    heard = str(said or what)
    target, how = None, ""
    hit = same_ask(state, what=what, subject=subject, vectors=vectors)
    if hit is not None:
        target, how = hit[0], "repeat"
    if target is None and continues(heard):
        mine_live = [i for i in live if not session or i.get("session") in ("", session)]
        target = max(mine_live, key=_activity, default=None)
        how = "continued"
    mine = _words(what) - _ASKING_WORDS
    #: BRIEF 859d (a): with the brain's vectors the repeat check is the judge
    #: of two worded asks ("a new name for it" against "a new name for the
    #: shelf" share two words of three); shared words judge only without them.
    if target is None and mine and not vectors:
        best = 0.0
        for item in live:
            theirs = _words(f"{item.get('what')} {item.get('why')} {item.get('context')}")
            shared = mine & theirs
            score = len(shared) / max(1, min(len(mine), len(theirs)))
            if len(shared) >= JOIN_MIN_SHARED and score >= JOIN_OVERLAP and score > best:
                best, target = score, item
    elif target is None and not mine:
        recent = [i for i in live if (not session or i.get("session") in ("", session))
                  and now - as_float(i.get("last_asked_at", i.get("asked_at"))) <= JOIN_S]
        target = max(recent, key=lambda i: as_float(i.get("last_asked_at", i.get("asked_at"))),
                     default=None)
    if target is not None:
        since = _activity(target)
        if turn and int(turn) not in [as_int(t) for t in target.get("turns") or ()]:
            target.setdefault("turns", []).append(int(turn))
        if run_id and run_id not in (target.get("runs") or ()):
            target.setdefault("runs", []).append(run_id)
        if why and not target.get("why"):
            target["why"] = truncate(why, WHY_CHARS)
        if subject and not target.get("subject"):
            target["subject"] = clean_subject(subject)
        #: BRIEF 859d (a): HIS ASKING AGAIN RAISES IT AS A FRESH ASK WOULD: its
        #: standing back at a fresh ask's, and (open again) its want measured
        #: from its last pass, never less than a fresh ask's.
        target["standing"] = STANDING
        #: BRIEF 859d (A): his own words in the exchange since the ask was
        #: last asked or came to something are kept on it, marked as his.
        #: Only his word to keep at it brings the exchange before it: there his
        #: candidates are what the asking points at.
        fresh = [n for n in his_notes if how == "continued" and as_float(n.get("at")) > since
                 and as_int(n.get("turn")) != as_int(turn) and str(n.get("text") or "").strip()]
        #: And the words of the asking turn itself, when they carry more than
        #: the asking ("... but calling you energy just doesn't sound like a
        #: name").
        own = his_words({"id": turn, "ts": iso(now), "role": "user", "source": "voice",
                         "text": heard}) if turn else None
        fresh += [own] if own is not None else []
        reopened = False
        if target.get("state") == HAS and (how == "continued" or fresh
                                            or adds_work(target, heard)):
            _reopen(target, now)
            reopened = True
        add_his(target, fresh)
        target["last_asked_at"] = round(float(now), 3)
        return ("reopened" if reopened else "joined"), target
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


def _came_note(item: Mapping[str, Any]) -> dict[str, Any] | None:
    came = item.get("came_to")
    if not isinstance(came, Mapping) or not came.get("text"):
        return None
    return {"at": round(as_float(came.get("at")), 3), "kind": "came_to",
            "text": truncate(" ".join(str(came.get("text")).split()), TEXT_CHARS),
            **({"run_id": str(came["run_id"])} if came.get("run_id") else {})}


def _reopen(item: dict[str, Any], now: float, *, note: bool = True) -> None:
    """BRIEF 859d (a): a held ask back to open: what it came to stays on it
    as a note of its own (`note`; a merge rebuilds the window with it) and in
    `came_before`, and it is worked again."""
    came = item.get("came_to")
    if isinstance(came, Mapping) and came.get("text"):
        made = _came_note(item)
        if note and made is not None:
            _note(item, kind="came_to", text=made["text"], now=made["at"],
                  run_id=str(made.get("run_id") or ""))
        item["came_before"] = [*(item.get("came_before") or ()), dict(came)][-NOTES_KEPT:]
    item["came_to"] = None
    item["state"] = OPEN
    item["reopened_at"] = round(float(now), 3)


def _op_place(kw: Mapping[str, Any]) -> Callable[[dict[str, Any]], Any]:
    def op(state: dict[str, Any]) -> None:
        place(state, **kw)
    return op


def ask(store: StoreLike, *, what: str, why: str = "", turn: int | None = None,
        run_id: str = "", session: str = "", now: float, by: str = BY_TOOL,
        context: str = "", subject: str = "", said: str = "",
        vectors: Mapping[str, Sequence[float]] | None = None,
        his_notes: Sequence[Mapping[str, Any]] = ()) -> tuple[str, dict[str, Any] | None]:
    """His ask, kept: `(outcome, item)`, outcome `opened`, `joined`,
    `reopened` or `kept`; `("failed", None)` when the row could not be
    written. One ledger row for an open or a join (and one more for a
    reopen). Never raises."""
    kw = {"what": what, "why": why, "turn": turn, "run_id": run_id, "session": session,
          "now": now, "by": by, "context": context, "subject": subject, "said": said,
          "vectors": vectors, "his_notes": list(his_notes)}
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
    if outcome == "reopened":
        _reopened(store, str(item.get("id")), turn=turn, by=by, now=now)
    return outcome, item


def _reopened(store: StoreLike, ident: str, *, turn: Any, by: str, now: float) -> None:
    _ledger(store, {"event": EV_REOPENED, "id": ident, "turn": turn, "by": by})
    _take_off_agenda(store, ident, now=now)


def _take_off_agenda(store: StoreLike, ident: str, *, now: float) -> None:
    """The agenda item an ask that came to something stood as, taken off
    (it was dropped, merged, or is open again). Never raises."""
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
               now: float, by: str = BY_BACKSTOP,
               vectors: Mapping[str, Sequence[float]] | None = None
               ) -> tuple[list[dict[str, Any]], int | None]:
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
                  "context": exchange_before(store, row),
                  #: BRIEF 859d: the repeat check's vectors (the brain's) and
                  #: his words in the exchange before it.
                  "vectors": vectors, "his_notes": his_lines_before(store, row)}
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
        _op_place(a["kw"]) for a in actions
        if a["outcome"] in ("opened", "joined", "reopened")]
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
        if a["outcome"] == "reopened":
            _reopened(store, str(a.get("id")), turn=kw.get("turn"), by=str(kw.get("by")),
                      now=float(kw.get("now") or 0.0))
    return wrote


def backstop(store: StoreLike, *, now: float, session: str = "", limit: int = 50,
             vectors: Mapping[str, Sequence[float]] | None = None) -> dict[str, Any]:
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
        actions, last = plan_turns(store, state, rows, now=now, vectors=vectors)
        if last is not None or actions:
            apply_plan(store, actions, cursor=last)
        return {"opened": sum(1 for a in actions if a["outcome"] == "opened"),
                "joined": sum(1 for a in actions if a["outcome"] in ("joined", "reopened")),
                "judged": len(rows)}
    except Exception:  # noqa: BLE001 - a missed tick is judged at the next
        log.warning("asked: the backstop could not run", exc_info=True)
        return {"error": True}


def backstop_lines(store: StoreLike, *, session: str = "", limit: int = 50) -> list[str]:
    """BRIEF 859d (a): what the brain embeds before a backstop tick: the lines
    of his asks waiting past the cursor and of every held ask; [] when none of
    his turns waiting is an ask (nothing embedded). Never raises."""
    try:
        cursor = load(store).get(CURSOR)
        if cursor is None:
            return []
        where: dict[str, Any] = {"role": "user", "id": {">": as_int(cursor)}}
        if session:
            where["session_id"] = session
        rows = store.query("turns", where=where, order="id asc", limit=limit)
        asks = [str(r.get("text") or "") for r in rows if _his(r) and is_ask(r.get("text"))]
        if not asks:
            return []
        lines = held_lines(store)
        return embed_lines([*lines, *(a for t in asks for a in ask_lines(t))])
    except Exception:  # noqa: BLE001 - nothing embedded is no repeat judged
        log.warning("asked: the backstop's lines were not read", exc_info=True)
        return []


# ------------------------------------------------------------- worked on


def next_to_work(store: StoreLike, now: float, *,
                 skip: Callable[[str, float], bool] | None = None) -> dict[str, Any] | None:
    """THE MULL'S PICK OF HIS ASKS: the open item with the highest weighted
    standing (`ASKED_WEIGHT` x its standing), oldest first on a tie, that
    `skip` does not pass over. The `{key, question, strength}` shape of
    `topics.next_to_work`, with `asked: True`. BRIEF 926 (c): a told ask he
    has talked on since is open to it too (`workable`). Never raises."""
    del now
    try:
        rows = [i for i in load(store)[ITEMS] if workable(i)]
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
    if item is None or not workable(item):
        return None
    return {"key": key_of(item), "question": display(item),
            "strength": round(ASKED_WEIGHT * as_float(item.get("standing"), STANDING), 6),
            "asked": True}


def his_on(item: Mapping[str, Any]) -> list[dict[str, Any]]:
    """BRIEF 926 (d): his words held on the ask (`HIS`) less those marked not
    on its subject (`OFF_SUBJECT`, kept on the row, never deleted). PURE."""
    return [dict(h) for h in item.get(HIS) or ()
            if isinstance(h, Mapping) and not h.get(OFF_SUBJECT)]


#: BRIEF 969 (d): a word of his placed on the ask by the chain (`ON_BY`:
#: `ON_HIS`, or `ON_CARRY`, on it though its own words are not); the mark, the
#: ledger event and the marker of a word the re-sort took off it.
ON_BY = "on_by"
EV_OFF_SUBJECT = "asked.off_subject"
MARKED_BY = "marked_by"
MARKED_AT = "marked_at"
BY_SUBJECT = "subject_969"


def resort_his(item: dict[str, Any], *, now: float, lexicon: Any = None) -> list[dict[str, Any]]:
    """BRIEF 969 (d): "What he has said on it" holds only his words on the ask
    by its subject (`on_subject`, or placed by the subject rule, `ON_BY`):
    each other word on `HIS` not yet marked is marked `OFF_SUBJECT`
    (`MARKED_BY` `BY_SUBJECT`, `MARKED_AT` `now`) and stays on the row;
    nothing is deleted. The words marked now. PURE but for `item`."""
    marked: list[dict[str, Any]] = []
    for h in item.get(HIS) or ():
        if not isinstance(h, dict) or h.get(OFF_SUBJECT):
            continue
        if h.get(ON_BY) or on_subject(item, h.get("text"), lexicon=lexicon):
            continue
        h[OFF_SUBJECT] = True
        h[MARKED_BY] = BY_SUBJECT
        h[MARKED_AT] = round(float(now), 3)
        marked.append(dict(h))
    return marked


def his_since(item: Mapping[str, Any], since: float) -> list[dict[str, Any]]:
    """BRIEF 890: his words on the ask (`HIS`, `his_on`) placed after `since`.
    PURE."""
    return [h for h in his_on(item) if as_float(h.get("at")) > float(since)]


def told_since(item: Mapping[str, Any]) -> float:
    """BRIEF 926 (c): from when a told ask counts his words as new: its last
    pass or its telling, whichever is later. PURE."""
    return max(as_float(item.get("last_pass_at")), as_float(item.get("told_at")))


def workable(item: Mapping[str, Any]) -> bool:
    """BRIEF 926 (c): is the ask the mull's to work? An open one; and a told
    one he has talked on since it was told or last passed on (`told_since`):
    it keeps thinking after it is told. PURE."""
    state = item.get("state")
    return state == OPEN or (state == TOLD and bool(his_since(item, told_since(item))))


def his_unseen(item: Mapping[str, Any]) -> list[dict[str, Any]]:
    """BRIEF 890: his words on the ask placed since its standing text was last
    written (`STANDING_AT`; all of them when it has none): the pass shown them
    restates it, and then they count as seen. PURE."""
    return his_since(item, as_float(item.get(STANDING_AT)))


def held_wants(store: StoreLike, now: float) -> list[tuple[str, float]]:
    """BRIEF 859b (1): each open ask's want on the mull, `asked:<id>`: it grows
    the longer the ask has waited since it was asked or last passed on, toward
    `ASK_WANT_MAX`, and a pass resets it. BRIEF 859c (b): a slip resets it too
    (`note_pass`); an empty or errored reply is no pass and resets nothing.
    BRIEF 890: each word of his placed on it since then raises it as
    `ASK_GROW_HL_S` more of waiting would. BRIEF 926 (c): a told ask he has
    talked on since (`workable`) wants from his first word after it was told
    or last passed on, with each word one more half. Never raises."""
    try:
        rows = [i for i in load(store)[ITEMS] if workable(i)]
    except Exception:  # noqa: BLE001
        return []
    out: list[tuple[str, float]] = []
    for item in rows:
        since = as_float(item.get("last_pass_at") or item.get("asked_at"), now)
        if item.get("state") == TOLD:
            since = told_since(item)
            fresh = his_since(item, since)
            since = min(as_float(h.get("at"), now) for h in fresh)
            words = len(fresh)
        else:
            #: BRIEF 890: his words placed on it since then, each one more half.
            words = len(his_since(item, since))
        waited = max(0.0, float(now) - since)
        value = ASK_WANT_MAX * (1.0 - 0.5 ** (waited / ASK_GROW_HL_S + words))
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
    if item is None or not workable(item):
        return ""
    why = f" (his reason: {item['why']})" if item.get("why") else ""
    where = f" It came up in this exchange: {item['context']}." if item.get("context") else ""
    notes = [truncate(str(n.get("text") or ""), 200) for n in (item.get("notes") or ())[-4:]
             if isinstance(n, Mapping)]
    have = ("What you have on it so far: " + "; ".join(notes) + "."
            if notes else "You have nothing on it yet.")
    #: BRIEF 859d (A): his own words on it, every one, as his.
    his = [f"\"{truncate(str(h.get('text') or ''), 200)}\"" for h in his_on(item)]
    if his:
        have += " What he has said on it since he asked (his words, not yours): " \
            + "; ".join(his) + "."
    #: BRIEF 859e: where its thinking stands, after his words, every pass.
    if item.get(STANDING_TEXT):
        have += (" Where your thinking on it stands, as you last wrote it down: \""
                 f"{item[STANDING_TEXT]}\".")
    restate = ""
    if standing_owed(item):
        lost = (" Some of what you kept on this has dropped out of what you are shown."
                if item.get(LOST_SINCE) else "")
        #: BRIEF 890: his words since it was last written down are owed it too.
        said = (" He has said more on it since you last wrote down where it stands "
                "(his words above)." if his_unseen(item) else "")
        restate = (f"{lost}{said} "
                   f"In this same reply, write one line REFLECT {STANDING_HEAD} and then "
                   "two or three sentences on where it stands now: the candidates still "
                   "live, with the reason for each; what you have ruled out; what you "
                   "lean to. It replaces the note of where it stands. Then one line "
                   f"REFLECT {CANDIDATES_HEAD} and the names you are still weighing, "
                   "plain, comma-separated (none if there are none).")
    named = (f" (what he means: {item['subject']})" if item.get("subject") else "")
    #: BRIEF 926 (c): a told ask he has talked on since: what it told him is
    #: common ground, and his words since are what this pass works on.
    came = item.get("came_to") if isinstance(item.get("came_to"), Mapping) else {}
    if item.get("state") == TOLD:
        have += (f" You told him what you came to (\"{truncate(str(came.get('text') or ''), 200)}"
                 f"\") {_age_words(item.get('told_at'), now)}, and he has talked on it since: "
                 "think again with his words; what you told him he has heard.")
    slip = str(item.get(SLIP_OPENING) or "")
    #: BRIEF 859c (b): 859b's slip rule with teeth, in the prompt: the last
    #: pass on this ask said what it would do and did not; it is shown its own
    #: words, and the doing is this pass.
    owed = (f" Your last pass on this opened \"{slip}\" and then did not do it. That "
            "checking is this pass: do it now with your tools, or keep a REFLECT line "
            "on what blocks it." if slip else "")
    if slip and item.get(SLIP_KIND) == SLIP_REPEATED:
        #: BRIEF 859d (b): every line it kept repeated one already kept.
        owed = (f" Your last pass on this opened \"{slip}\" and every line it kept "
                "repeated one you already had. Do not write those again: take it "
                "further with your tools, or keep a REFLECT line on what blocks it.")
    return (f"He asked you to think this over: \"{item.get('what')}\"{named}{why}, "
            f"{_age_words(item.get('asked_at'), now)}.{where} {have}{owed}{restate} "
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


def _repeats_kept(notes: Sequence[Mapping[str, Any]], text: str,
                  vectors: Mapping[str, Sequence[float]] | None) -> bool:
    """BRIEF 859d (b): does `text` repeat a kept note, by 854b's check (the
    same words always do)? PURE."""
    for n in notes:
        kept = str(n.get("text") or "")
        if kept == text or repeat_score(text, kept, vectors) is not None:
            return True
    return False


def _note(item: dict[str, Any], *, kind: str, text: str, now: float, run_id: str = "",
          source: str = "", turn: int | None = None,
          vectors: Mapping[str, Sequence[float]] | None = None) -> int:
    """One note onto the item's kept notes, unless it repeats one kept (859d
    (b): a repeat displaces nothing). 1 when it entered, else 0."""
    text = truncate(" ".join(str(text or "").split()), TEXT_CHARS)
    if not text:
        return 0
    notes = [n for n in item.get("notes") or () if isinstance(n, dict)]
    if _repeats_kept(notes, text, vectors):
        return 0
    notes.append({"at": round(float(now), 3), "kind": kind, "text": text,
                  **({"source": truncate(source, 300)} if source else {}),
                  **({"run_id": run_id} if run_id else {}),
                  **({"turn": int(turn)} if turn else {})})
    if len(notes) > NOTES_KEPT:
        #: BRIEF 859e: a note has left the twelve since the standing text.
        item[LOST_SINCE] = True
    item["notes"] = notes[-NOTES_KEPT:]
    if source and source not in (item.get("sources") or ()):
        item["sources"] = [*(item.get("sources") or ()), truncate(source, 300)][-NOTES_KEPT:]
    return 1


def standing_owed(item: Mapping[str, Any]) -> bool:
    """BRIEF 859e: is this pass asked to restate where the ask stands? When a
    kept note has left the twelve since the standing text was last written
    (`LOST_SINCE`, a fact on the item). BRIEF 890: or when words of his were
    placed on it since then (`his_unseen`), with nothing lost. BRIEF 968
    (rider): or when an ask still talked of (`TALK_STATES`) has no
    `CANDIDATES` field at all (one from before 969): the next pass restates
    and writes the list. An EMPTY list is written: [] owes nothing. PURE."""
    return (bool(item.get(LOST_SINCE)) or bool(his_unseen(item))
            or (item.get("state") in TALK_STATES and CANDIDATES not in item))


_REFLECT_HEAD = re.compile(r"^\s*REFLECT\s+", re.I)


def _standing_body(text: object) -> str | None:
    """A line's restatement words ("" when it has none), or None when it is not
    a restatement. Takes the kept text (`STANDING: ...`) or the raw reply line
    (`REFLECT STANDING: ...`). PURE."""
    line = _REFLECT_HEAD.sub("", " ".join(str(text or "").split()))
    if not line.upper().startswith(STANDING_HEAD):
        return None
    return line[len(STANDING_HEAD):].strip(" :-")


def is_standing_line(text: object) -> bool:
    """A kept line that is a restatement (`REFLECT STANDING: ...`). PURE."""
    return _standing_body(text) is not None


def standing_from(lines: Iterable[object]) -> str:
    """BRIEF 859e: the restatement among a pass's kept lines, its head taken
    off: the last `STANDING:` line with words. "" when there is none. PURE."""
    got = ""
    for line in lines:
        got = _standing_body(line) or got
    return truncate(got, STANDING_CHARS)


def _candidates_body(text: object) -> str | None:
    line = _REFLECT_HEAD.sub("", " ".join(str(text or "").split()))
    if not line.upper().startswith(CANDIDATES_HEAD):
        return None
    return line[len(CANDIDATES_HEAD):].strip(" :-")


def is_candidates_line(text: object) -> bool:
    """BRIEF 969 (3): a kept line that names the candidates
    (`REFLECT CANDIDATES: ...`). PURE."""
    return _candidates_body(text) is not None


def candidates_from(lines: Iterable[object]) -> list[str] | None:
    """BRIEF 969 (3): the names on a pass's last `CANDIDATES:` line, split on
    commas, semicolons and "and" between names, each trimmed of quotes and
    end punctuation, at most `CANDIDATES_MAX`; [] for a line naming none
    ("CANDIDATES: none"); None when the pass wrote no such line. PURE."""
    got: str | None = None
    for line in lines:
        body = _candidates_body(line)
        got = body if body is not None else got
    if got is None:
        return None
    names = [n.strip(" \"'“”.!?()[]") for n in re.split(r"[,;]|\band\b", got)]
    names = [n for n in names if n and n.lower() not in ("none", "no one", "nothing")]
    return list(dict.fromkeys(names))[:CANDIDATES_MAX]


def write_standing(item: dict[str, Any], text: str, *, now: float,
                   run_id: str = "",
                   candidates: Sequence[str] | None = None) -> dict[str, Any] | None:
    """BRIEF 859e: `text` becomes the item's standing text and the window's
    loss is spent. The `asked.standing` ledger row for it (the OLD text in
    full, and the new), or None when `text` is empty. BRIEF 969 (3): and the
    names it is weighing (`candidates`, `CANDIDATES` on the item, on the
    ledger row with the old list); None keeps the list it had. PURE but for
    `item`."""
    text = truncate(" ".join(str(text or "").split()), STANDING_CHARS)
    if not text:
        return None
    row = {"event": EV_STANDING, "id": str(item.get("id")), "run_id": run_id,
           "old": str(item.get(STANDING_TEXT) or ""), "old_at": item.get(STANDING_AT),
           "text": text}
    if candidates is not None:
        row["old_candidates"] = candidates_of(item)
        item[CANDIDATES] = [n for n in dict.fromkeys(
            " ".join(str(x or "").split()) for x in candidates) if n][:CANDIDATES_MAX]
        row["candidates"] = list(item[CANDIDATES])
    item[STANDING_TEXT] = text
    item[STANDING_AT] = round(float(now), 3)
    item[STANDING_RUN] = run_id
    item.pop(LOST_SINCE, None)
    return row


def note_lines(store: StoreLike, key: str, *, noted: Iterable[str] = (),
               gist: str = "") -> list[str]:
    """BRIEF 859d (b): what the brain embeds before `note_pass`: the item's
    kept notes and the pass's lines (`embed_lines`); [] when it kept nothing."""
    new = [truncate(" ".join(str(t or "").split()), TEXT_CHARS) for t in (*noted, gist)]
    new = [t for t in new if t]
    item = by_key(store, key)
    if item is None or not new:
        return []
    kept = [str(n.get("text") or "") for n in item.get("notes") or () if isinstance(n, Mapping)]
    return embed_lines([*kept, *new])


def note_pass(store: StoreLike, key: str, *, run_id: str = "", noted: Iterable[str] = (),
              gist: str = "", now: float, slipped: bool = False, opening: str = "",
              vectors: Mapping[str, Sequence[float]] | None = None) -> bool:
    """A pass on the item ran: its pressure spent, counted, and what it kept
    (its REFLECT and other kept lines, its closing THOUGHT) is on the item.
    BRIEF 859d (b): a line that repeats a kept note (854b's check, `vectors`
    the brain's) does not enter and displaces nothing; a pass whose every line
    repeats is a slip, shown its own opening next time. Never raises."""
    ident = _ident(key)
    all_kept = [str(t) for t in noted if str(t or "").strip()]
    #: BRIEF 859e: a restatement is the standing text's, never a kept note.
    #: BRIEF 969 (3): nor its candidates line, written with it.
    kept = [t for t in all_kept if not is_standing_line(t) and not is_candidates_line(t)]
    restated = standing_from(all_kept)
    named = candidates_from(all_kept)
    result: dict[str, Any] = {"took": 0, "repeats": 0, "slipped": bool(slipped),
                              "standing": None}

    def stand(item: dict[str, Any]) -> None:
        #: BRIEF 859e: ONLY A PASS THAT WAS ASKED replaces it, and only with
        #: words: an empty or intent-only reply (859c's slip) leaves it.
        if not slipped and restated and standing_owed(item):
            result["standing"] = write_standing(item, restated, now=now, run_id=run_id,
                                                candidates=named)

    def op(state: dict[str, Any]) -> None:
        result.update(took=0, repeats=0, slipped=bool(slipped), standing=None)
        item = find(state, ident)
        #: BRIEF 926 (c): a pass on a told ask he talked on is recorded too.
        if item is None or item.get("state") not in (OPEN, HAS, TOLD):
            return
        #: BRIEF 859c (b): A PASS SPENDS THE ASK'S PRESSURE, kept note or slip
        #: alike: its want is back at nothing and the next pass comes when it
        #: has regrown (`held_wants`). No cap and no count decides it.
        item["last_pass_at"] = round(float(now), 3)
        if not slipped:
            lines = [("reflect", t) for t in kept] + ([("thought", gist)] if gist else [])
            probe = copy.deepcopy(item)
            for kind, text in lines:
                took = _note(probe, kind=kind, text=text, now=now, run_id=run_id,
                             vectors=vectors)
                result["took"] += took
                result["repeats"] += 1 - took
            if lines and not result["took"]:
                #: BRIEF 859d (b): EVERY LINE A REPEAT IS A SLIP: nothing new
                #: came of it, and the next pass is shown what it opened with.
                result["slipped"] = True
                item["slips"] = as_int(item.get("slips")) + 1
                item[SLIP_OPENING] = truncate(clean_subject(opening or lines[0][1]),
                                              OPENING_CHARS)
                item[SLIP_KIND] = SLIP_REPEATED
                stand(item)
                return
            item["notes"] = probe.get("notes") or []
            item["sources"] = probe.get("sources") or []
            if probe.get(LOST_SINCE):
                item[LOST_SINCE] = True
            item.pop(SLIP_OPENING, None)
            item.pop(SLIP_KIND, None)
            item["passes"] = as_int(item.get("passes")) + 1
            stand(item)
            return
        #: BRIEF 859b: A PASS THAT SPOKE INSTEAD IS NO PASS (465): counted
        #: as a slip and its work is still owed. BRIEF 859c (b): its own
        #: opening is kept, so the next pass is shown it (`pass_observation`).
        item["slips"] = as_int(item.get("slips")) + 1
        item[SLIP_OPENING] = truncate(clean_subject(opening), OPENING_CHARS)
        item.pop(SLIP_KIND, None)

    try:
        if find(load(store), ident) is None:
            return False
        wrote = cas_update(store, STATE, [op], writer=WRITER, shape=_shape)
        item = find(wrote or {}, ident)
        _ledger(store, {"event": EV_PASS, "id": ident, "run_id": run_id,
                        "slipped": bool(result["slipped"]),
                        "kept": 0 if slipped else result["took"],
                        "repeats": result["repeats"],
                        "passes": as_int((item or {}).get("passes"))})
        if wrote is not None and result["standing"]:
            _ledger(store, result["standing"])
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
        if item is None or item.get("state") not in (OPEN, HAS, TOLD):
            return
        result["hit"] = True
        if kind == "DETAIL":
            _note(item, kind="detail", text=text, now=now, run_id=run_id, source=source)
            return
        said = " ".join(str(source or text or "").split())
        ran_out = said.lower().startswith(RAN_OUT)
        if ran_out:
            said = said[len(RAN_OUT):].lstrip(" :-,")
        if item.get("state") == TOLD and isinstance(item.get("came_to"), Mapping):
            #: BRIEF 926 (c): what it told him before stays on it.
            item["came_before"] = [*(item.get("came_before") or ()),
                                   dict(item["came_to"])][-NOTES_KEPT:]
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


# ------------------------------------------------------------- one ask, merged


def merge_plan(state: dict[str, Any], src: str, dst: str, *, now: float,
               vectors: Mapping[str, Sequence[float]] | None = None,
               his_notes: Iterable[Mapping[str, Any]] = (),
               notes: Iterable[Mapping[str, Any]] | None = None) -> dict[str, Any] | None:
    """BRIEF 859d: ask `src` joins held ask `dst` on `state` (changed in
    place), as a repeat found after both were kept (his second ask, his word
    to keep at it, or a subject derived later): `dst` cites `src`'s turns and
    runs, takes his words on it (`src`'s and `his_notes`, apart from the
    twelve), its sources, and its notes through `rebuild_notes`, and is open
    again if `src` was still being worked; `src` stays, `merged`, naming
    `dst`. `notes`, when given, are the notes offered in place of `src`'s
    (a catch-up pooling several asks' notes into one rebuild). Nothing is
    deleted. None when either is not held. PURE but for `state`."""
    a, b = find(state, src), find(state, dst)
    if a is None or b is None or a is b or a.get("state") not in (OPEN, HAS) \
            or b.get("state") not in (OPEN, HAS):
        return None
    for t in a.get("turns") or ():
        if as_int(t) not in [as_int(x) for x in b.get("turns") or ()]:
            b.setdefault("turns", []).append(as_int(t))
    b["turns"] = sorted(as_int(t) for t in b.get("turns") or ())
    for r in a.get("runs") or ():
        if r not in (b.get("runs") or ()):
            b.setdefault("runs", []).append(r)
    for src_ in a.get("sources") or ():
        if src_ not in (b.get("sources") or ()):
            b["sources"] = [*(b.get("sources") or ()), src_][-NOTES_KEPT:]
    his = add_his(b, [*(a.get(HIS) or ()), *his_notes])
    more = [n for n in (a.get("notes") or () if notes is None else notes)
            if isinstance(n, Mapping)]
    reopened = b.get("state") == HAS and a.get("state") == OPEN
    if reopened:
        came = _came_note(b)
        _reopen(b, now, note=False)
        more += [came] if came is not None else []
    got = rebuild_notes(b, more, vectors=vectors)
    b["last_asked_at"] = round(max(as_float(b.get("last_asked_at")),
                                   as_float(a.get("last_asked_at"))), 3)
    b["standing"] = STANDING
    b["merged"] = [*(b.get("merged") or ()), str(a.get("id"))]
    a["state"] = MERGED
    a[MERGED_INTO] = str(b.get("id"))
    a["merged_at"] = round(float(now), 3)
    return {"id": str(a.get("id")), "into": str(b.get("id")), "notes_taken": got["entered"],
            "his_added": his, "left": got["left"], "reopened": reopened,
            "turns": list(b.get("turns") or ())}


def rebuild_notes(item: dict[str, Any], more: Iterable[Mapping[str, Any]], *,
                  vectors: Mapping[str, Sequence[float]] | None = None) -> dict[str, Any]:
    """BRIEF 859d (b), planning's ruling: the kept-notes window made again
    from the item's notes and `more`. Repeats leave first: oldest first, a
    note that repeats one already in (854b's check) does not enter; then the
    NEWEST `NOTES_KEPT` distinct notes stay. `{entered: the number of `more`
    in the window, left: [{why: "repeat" | "older", at, run_id, text}]}`,
    every note that is not in the window. PURE but for `item`."""
    have = [dict(n) for n in item.get("notes") or () if isinstance(n, Mapping)]
    extra = [dict(n) for n in more]
    marked = [(n, False) for n in have] + [(n, True) for n in extra]
    marked.sort(key=lambda p: as_float(p[0].get("at")))
    kept: list[tuple[dict[str, Any], bool]] = []
    left: list[dict[str, Any]] = []
    for note, is_more in marked:
        text = str(note.get("text") or "")
        if not text:
            continue
        if _repeats_kept([k for k, _m in kept], text, vectors):
            left.append({"why": "repeat", "at": note.get("at"),
                         "run_id": note.get("run_id", ""), "text": text})
            continue
        kept.append((note, is_more))
    window = kept[-NOTES_KEPT:]
    left += [{"why": "older", "at": k.get("at"), "run_id": k.get("run_id", ""),
              "text": str(k.get("text"))} for k, _m in kept[:-NOTES_KEPT]]
    if kept[:-NOTES_KEPT]:
        item[LOST_SINCE] = True
    item["notes"] = [k for k, _m in window]
    return {"entered": sum(1 for _k, m in window if m), "left": left}


def merge(store: StoreLike, src: str, dst: str, *, now: float, by: str = BY_BACKSTOP,
          vectors: Mapping[str, Sequence[float]] | None = None) -> dict[str, Any] | None:
    """`merge_plan` on the row, one ledger row naming both ids (and a reopen's
    row), `src`'s agenda item taken off. The plan, or None. Never raises."""
    src, dst = _ident(src), _ident(dst)
    got: dict[str, Any] = {}

    def op(state: dict[str, Any]) -> None:
        got.clear()
        plan = merge_plan(state, src, dst, now=now, vectors=vectors)
        if plan is not None:
            got.update(plan)

    try:
        wrote = cas_update(store, STATE, [op], writer=WRITER, shape=_shape)
    except Exception:  # noqa: BLE001
        log.warning("asked: %s was not merged into %s", src, dst, exc_info=True)
        return None
    if wrote is None or not got:
        return None
    _ledger(store, merged_row(got, by=by))
    _take_off_agenda(store, src, now=now)
    if got["reopened"]:
        _reopened(store, dst, turn=None, by=by, now=now)
    return got


def merged_row(got: Mapping[str, Any], *, by: str) -> dict[str, Any]:
    """The `asked.merged` ledger row: both ids, and every note that left the
    window by the merge, in full (planning: every note stays in the ledger)."""
    return {"event": EV_MERGED, "id": got["id"], "into": got["into"], "by": by,
            "turns": got["turns"], "notes_taken": got["notes_taken"],
            "his_added": got.get("his_added", 0), "reopened": got["reopened"],
            "left": list(got.get("left") or ())}


def repeat_pairs(state: Mapping[str, Any],
                 vectors: Mapping[str, Sequence[float]] | None) -> list[tuple[str, str, float]]:
    """BRIEF 859d: each held ask that repeats an older held ask, as
    `(newer, older, cosine)`: the newer joins the older (`merge`). PURE."""
    held = sorted((i for i in state.get(ITEMS) or () if i.get("state") in (OPEN, HAS)),
                  key=lambda i: as_float(i.get("asked_at")))
    out: list[tuple[str, str, float]] = []
    gone: set[str] = set()
    for k, newer in enumerate(held):
        for older in held[:k]:
            if str(older.get("id")) in gone:
                continue
            best = None
            for line in item_lines(newer):
                for theirs in item_lines(older):
                    score = repeat_score(line, theirs, vectors)
                    if score is not None and (best is None or score > best):
                        best = score
            if best is not None:
                out.append((str(newer.get("id")), str(older.get("id")), best))
                gone.add(str(newer.get("id")))
                break
    return out


# ------------------------------------------------------------- back to him


def item_for(item: Mapping[str, Any]) -> agenda.Item | None:
    """The ONE agenda item an ask that came to something is: origin `asked`,
    any opening, kept until told (no shelf), its words by `store_key`
    (`note`). None for any other state. PURE."""
    if item.get("state") != HAS or not item.get("came_to"):
        return None
    key = key_of(item)
    what = display(item)
    #: BRIEF 859e: where its thinking stood, beside what it came to.
    stands = (f"; where your thinking stood: {item[STANDING_TEXT]}"
              if item.get(STANDING_TEXT) else "")
    return agenda.Item(subject=f"{item.get('id')} {what}"[:120], origin=ORIGIN,
                       best_moment=agenda.MOMENT_ANY, value_asked=VALUE,
                       until_told=key, store_key=key,
                       why=truncate("he asked you to think this over and you came to "
                                    "something; tell him it is the thing he asked"
                                    + stands, 240 + STANDING_CHARS),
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
    _take_off_agenda(store, ident, now=now)
    return find(wrote, ident)


def answer(store: StoreLike, ident: str, *, words: str, now: float,
           by: str) -> dict[str, Any] | None:
    """BRIEF 971: the ask `ident` (open, with something, or told) is closed as
    ANSWERED by him, his `words` on it, nothing deleted, its agenda item taken
    off, one `asked.answered` row. The item, or None when no such ask is in
    one of those states. Never raises past the store."""
    hit = {"n": False}
    said = truncate(" ".join(str(words or "").split()), TEXT_CHARS)

    def op(rows: dict[str, Any]) -> None:
        item = find(rows, ident)
        if item is not None and item.get("state") in (OPEN, HAS, TOLD) and said:
            item["answered_from"] = item.get("state")
            item["state"] = ANSWERED
            item[ANSWERED_AT] = round(float(now), 3)
            item[ANSWERED_WORDS] = said
            item[ANSWERED_BY] = str(by)
            hit["n"] = True

    wrote = cas_update(store, STATE, [op], writer=WRITER, shape=_shape)
    if wrote is None or not hit["n"]:
        return None
    _ledger(store, {"event": EV_ANSWERED, "id": ident, "by": str(by), "words": said})
    _take_off_agenda(store, ident, now=now)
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
    means; nothing was dropped. "" otherwise. Never raises. BRIEF 943 (d):
    off the standing row."""
    try:
        state = load_standing(store)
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
    if st == ANSWERED:
        return f"he answered it: {item.get(ANSWERED_WORDS) or ''}".strip()
    if st == TOLD:
        return f"told him what I came to: {came.get('text') or ''}".strip()
    if st == HAS:
        return (f"I have run out on it: {came.get('text') or ''}" if came.get("ran_out")
                else f"I came to something, not told him yet: {came.get('text') or ''}")
    if not passes and not item.get(STANDING_TEXT):
        return "open; I have not got to it yet"
    #: BRIEF 859e: where its thinking stands is its state, when it has one.
    if item.get(STANDING_TEXT):
        return (f"open; {passes} pass{'es' if passes != 1 else ''} on it so far; where it "
                f"stands: {item[STANDING_TEXT]}")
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
    """The words its warm vector is made of. BRIEF 969 (e1): its subject and
    what he asked, from the row (the texts `on_subject`'s terms come from),
    never the exchange it was asked in (`context`) or its reason."""
    return " ".join(" ".join(str(item.get(k) or "").split())
                    for k in ("subject", "what") if str(item.get(k) or "").strip())


def console_detail(_key: str, item: Mapping[str, Any], now: float) -> dict[str, Any]:
    """What one item shows beside its sentence on the console."""
    came = item.get("came_to") or {}
    return {"state": item.get("state"), "passes": as_int(item.get("passes")),
            "subject": str(item.get("subject") or ""), "slips": as_int(item.get("slips")),
            "asked_age_s": (round(max(0.0, now - as_float(item.get("asked_at"))), 1)
                            if item.get("asked_at") else None),
            "turns": list(item.get("turns") or ()), "by": item.get("by"),
            "has": came.get("text") or "", "ran_out": bool(came.get("ran_out")),
            "standing": str(item.get(STANDING_TEXT) or ""),
            "standing_at": item.get(STANDING_AT)}


# ------------------------------------------------------------- BRIEF 888: the talk on it

#: **BRIEF 888 (personality.md 4, 859d/859e): WHAT HE SAYS IN THE TALK REACHES
#: THE ASK, AND WHAT IT HAS WORKED OUT REACHES THE REPLY.** 12-07: t55029's
#: notes and standing text ("... Rune is dead") rode no prompt and nothing he
#: said in the talk reached the ask, so it offered Rune after he scrapped it
#: and Enya-B, his own, as new (56445).
#:
#: * ON THE SUBJECT (`talk_on`): his turn, with the turns just before it (back
#:   to the first gap over `EXCHANGE_GAP_S`, at most `HIS_NOTES_MAX`), is on
#:   an ask when THE ONE MATCHER's turn mode (`mind.subject.turn_on`, the
#:   store's lexicon) joins the exchange (his turn, the line before it, the
#:   reply) to the ask's subject, his asking words, one of his own words on
#:   it, its standing text or one of its kept notes, each alone. CODE ONLY,
#:   NO MODEL CALL: planning's final ruling (12-08) dropped the per-candidate
#:   list after two dry runs showed the call could not tell a candidate from
#:   a word. An ask still talked of is one he has not dropped and that is not
#:   merged away (`TALK_STATES`): a told ask's subject is still talked about.
#: * PLACED (`place_talk`, `place(on=)`): his turn's words onto the ask's own
#:   list (`HIS`, 859d), outside the twelve notes, by the exchange pass's
#:   code after its call (`brain.mind_loop.curiosity_answers`).
#: * THE REPLY'S WORKING (`working_block`): when his turn is on an ask, its
#:   standing text, its kept notes and his newest placed words ride the
#:   reply's tail whole, with `WORKING_RULE`.
TALK_STATES = (OPEN, HAS, TOLD)
#: When his turn was last placed on it.
TALK_AT = "talk_at"
EV_TALK = "asked.talk"
WORKING_HEAD = "What I have worked out on something he asked me to think over (my own working)"
WORKING_RULE = ("What my notes show as already put forward to him is not presented "
                "as new. If what he just said is not about this, I do not bring it up.")
#: His newest words on it that ride the reply.
WORKING_HIS = HIS_NOTES_MAX
#: BRIEF 926 (a): WHAT IT HAS ALREADY SAID TO HIM ON IT. Its own lines that
#: reached the room (921's rule: told means heard): the turns row's
#: `speech_outcome` spoken, or cut after some of it was heard.
HEARD_OUTCOMES: tuple[str, ...] = ("spoken", "cut")
#: PLANNING'S RULINGS (12-10, on his word): what it has said is common
#: ground, never suppressed; the fault is the reveal. The block ENDS with the
#: fact, stated in code: when it told him where it stood (how often, since
#: when), at most `KNOWS_NAMING` content words naming what it offered (the
#: line's overlap with its standing text and notes, never a sentence of its
#: own, so there is nothing of its own to copy), and HIS answer verbatim;
#: for the newest `KNOWS_MAX`. Then `KNOWS_RULE`, in general terms.
KNOWS_HEAD = "I already told him where I stood on this at "
KNOWS_RULE = ("I speak from there: whether I still hold it, what he said about it, and "
              "anything new since; I do not give it again as if it were news.")
KNOWS_MAX = 2
KNOWS_NAMING = 3
HEARD_CHARS = 300
#: The session's turns one working read looks back over.
HEARD_SCAN = 400


def _noise_words() -> frozenset[str]:
    from . import subject as _subject

    return frozenset(_subject.words(" ".join(sorted(_ASKING_WORDS | _FILLER))))


def candidates_of(item: Mapping[str, Any]) -> list[str]:
    """BRIEF 969 (3): the names the ask's pass is weighing (`CANDIDATES`,
    plain strings, written with its standing text). PURE."""
    got = item.get(CANDIDATES)
    if not isinstance(got, (list, tuple)):
        return []
    return [n for n in dict.fromkeys(" ".join(str(x or "").split()) for x in got) if n]


def _own_words(item: Mapping[str, Any]) -> frozenset[str]:
    """PLANNING'S FIX (926, 12-10): the content words of the ask's OWN
    subject (`subject.words`), less asking words and filler ("think", "robot",
    "Reachy"). BRIEF 969 (a): THE ASK'S SUBJECT TERMS, from its own row's
    `subject` field and nothing else: never what he asked (`what`: "I
    actually don't have one picked out" names no subject), its standing text
    or its notes, so the match does not loosen as notes accumulate; never a
    contraction. Its candidates match apart, as whole words
    (`candidate_hits`). PURE."""
    from . import subject as _subject

    own = _subject.words(str(item.get("subject") or ""))
    return frozenset(w for w in own - _noise_words() if "'" not in w)


def candidate_hits(item: Mapping[str, Any], text: object) -> list[str]:
    """BRIEF 969 (3): the ask's candidates `text` names, each as a WHOLE WORD
    (any case: "Runa" and "runa", never "Runaway"). PURE."""
    line = str(text or "")
    return [n for n in candidates_of(item)
            if re.search(rf"(?<![A-Za-z0-9]){re.escape(n)}(?![A-Za-z0-9])", line, re.I)]


def subject_hits(item: Mapping[str, Any], text: object, *, lexicon: Any = None) -> list[str]:
    """BRIEF 969 (a): what puts ONE line on the ask: the subject terms it
    shares (`_own_words`; or THE ONE MATCHER's turn mode against them,
    `mind.subject.turn_on_words` with the store's `lexicon`: an alias or
    initials), the line's own asking words and filler out; and the
    candidates it names (`candidate_hits`). [] when it is not on it. PURE."""
    from . import subject as _subject

    hits = candidate_hits(item, text)
    own = _own_words(item)
    said = frozenset(_subject.words(str(text or ""))) - _noise_words()
    if own and said:
        shared = sorted(said & own)
        if not shared:
            shared = list(_subject.turn_on_words(said, own, lexicon).words)
        hits += shared
    return hits


def on_subject(item: Mapping[str, Any], text: object, *, lexicon: Any = None) -> bool:
    """BRIEF 969 (a): is ONE line, his or the robot's, on the ask?
    (`subject_hits`). PURE."""
    return bool(subject_hits(item, text, lexicon=lexicon))


def _talk_line(n: int, line: object) -> dict[str, Any]:
    if isinstance(line, Mapping):
        return {"role": str(line.get("role") or ""), "text": str(line.get("text") or ""),
                "at": line.get("at")}
    #: A bare text: his turn when it is the first, else a line of no known side.
    return {"role": ROLE_HIS if n == 0 else "", "text": str(line or ""), "at": None}


def rides(item: Mapping[str, Any], lines_asc: Sequence[Mapping[str, Any]], *,
          lexicon: Any = None) -> list[str]:
    """BRIEF 969 (2): THE CHAIN, over the talk oldest first (`{role, text,
    at}`: `ROLE_HIS` his, `ROLE_ROBOT` the robot's). A robot line NEVER
    starts one. His line rides when it is on the ask itself (`ON_HIS`), or as
    a CARRY (`ON_CARRY`): his previous turn rode and every robot line between
    (at least one) is on the ask. A gap over `EXCHANGE_GAP_S` (when both
    lines carry `at`), an off robot line or an off line of his that is no
    carry ends it. Per line: `ON_HIS` / `ON_CARRY` for his that ride,
    `IN_CHAIN` for a robot line inside one, else "". PURE."""
    out: list[str] = []
    chain, robot_since, last_at = False, False, None
    for line in lines_asc:
        role, text = line.get("role"), str(line.get("text") or "")
        at = as_float(line.get("at")) or None
        if at is not None and last_at is not None and at - last_at > EXCHANGE_GAP_S:
            chain = False
        last_at = at or last_at
        if role == ROLE_HIS:
            if on_subject(item, text, lexicon=lexicon):
                got = ON_HIS
            elif chain and robot_since:
                got = ON_CARRY
            else:
                got = ""
            chain, robot_since = bool(got), False
            out.append(got)
        elif role == ROLE_ROBOT:
            chain = chain and on_subject(item, text, lexicon=lexicon)
            robot_since = True
            out.append(IN_CHAIN if chain else "")
        else:
            chain = False
            out.append("")
    return out


def talk_how(item: Mapping[str, Any], lines: Sequence[object], *,
             lexicon: Any = None) -> str:
    """BRIEF 969 (2): how his turn (`lines[0]`; the talk before it newest
    first after it, `talk_texts`) is on the ask: `ON_HIS`, `ON_CARRY`, or ""
    (`rides`). PURE."""
    got = [_talk_line(n, x) for n, x in enumerate(lines)]
    got = [x for x in got if x["text"].strip()]
    if not got or got[0]["role"] != ROLE_HIS or item.get("state") not in TALK_STATES:
        return ""
    return rides(item, list(reversed(got)), lexicon=lexicon)[-1]


def talk_on(state: Mapping[str, Any], lines: Sequence[object], *,
            lexicon: Any = None) -> list[dict[str, Any]]:
    """BRIEF 888: the asks his turn is on. `lines`: his turn first, then the
    talk just before it, newest first (`talk_texts`: `{role, text, at}`).
    Asks in `TALK_STATES` only. BRIEF 969: by THE CHAIN (`talk_how`,
    `rides`): his line on the ask by its subject terms or candidates, or a
    carry from his previous turn through an on-subject reply; never by the
    standing text's, the notes' or his placed words' general words, and a
    robot line never brings it in by itself. PURE."""
    return [item for item in state.get(ITEMS) or ()
            if talk_how(item, lines, lexicon=lexicon)]


def _speech_of(row: Mapping[str, Any]) -> str:
    text = re.sub(r"\[[A-Z]+:[^\]]*\]", "", str(row.get("text") or ""))
    return " ".join(text.split())


def talk_before(rows_desc: Iterable[Mapping[str, Any]], *,
                after: float | None) -> list[dict[str, Any]]:
    """BRIEF 888: the talk just before his turn (`rows_desc`: the session's
    earlier turns, newest first): his words and the robot's lines back to
    the first gap over `EXCHANGE_GAP_S` from his turn (`after`; None for a
    turn not written yet, whose line before it is always taken), at most
    `TALK_LINES`. Newest first, BRIEF 969: each `{role, text, at}` (`role`
    `ROLE_HIS` or `ROLE_ROBOT`), so the chain reads who said it. PURE."""
    out: list[dict[str, Any]] = []
    for r in rows_desc:
        robot = r.get("role") == "assistant"
        if not (robot or _his(r)):
            continue
        at = as_float(epoch(r.get("ts")))
        if after is not None and (not at or after - at > EXCHANGE_GAP_S):
            break
        after = at or after
        text = _speech_of(r)
        if text:
            out.append({"role": ROLE_ROBOT if robot else ROLE_HIS, "text": text,
                        "at": round(at, 3) if at else None})
        if len(out) >= TALK_LINES:
            break
    return out


def talk_texts(store: StoreLike, *, session: str, turn: int | None = None,
               pending: str = "") -> tuple[list[dict[str, Any]], dict[str, Any] | None]:
    """BRIEF 888: his turn's words and the talk just before it, his first, as
    `{role, text, at}` (BRIEF 969); and his turn's row (None for a turn not
    written yet, `pending`). Never raises."""
    row: dict[str, Any] | None = None
    try:
        where: dict[str, Any] = {"session_id": str(session or "")}
        if turn:
            got = store.query("turns", where={"id": int(turn)}, limit=1)
            row = dict(got[0]) if got else None
            where["id"] = {"<": int(turn)}
        rows = store.query("turns", where=where, order="id desc", limit=TALK_LINES * 2)
    except Exception:  # noqa: BLE001 - an unread talk is no talk on it
        return [], row
    rows = [dict(r) for r in rows]
    mine = str((row or {}).get("text") or pending or "")
    if row is None and rows and _his(rows[0]) and " ".join(
            str(rows[0].get("text") or "").split()) == " ".join(mine.split()):
        #: His turn already written ahead of the build.
        row = rows.pop(0)
    #: BRIEF 926 (b): a turn not written yet is said now, so the line before
    #: it is the exchange only within `EXCHANGE_GAP_S` of now: the robot's
    #: line of an hour ago does not carry a "Hey robot." onto its subject.
    after = as_float(epoch((row or {}).get("ts"))) or (time.time() if mine else None)
    his = {"role": ROLE_HIS, "text": " ".join(mine.split()),
           "at": round(after, 3) if after else None}
    return [x for x in [his, *talk_before(rows, after=after)] if x["text"]], row


def place_talk(store: StoreLike, key: str, *, turn: int | None, said: str, at: float,
               now: float, run_id: str = "", how: str = ON_HIS,
               lexicon: Any = None) -> tuple[str, dict[str, Any] | None]:
    """BRIEF 888 (a): his turn on the ask `key`, placed by `place` (`on=`):
    his words held apart from the twelve. One `asked.talk` ledger row. No
    model call. BRIEF 969 (d): `how` (`talk_how`) and the store's `lexicon`;
    each of his words the re-sort took off the subject (`resort_his`) gets
    one `asked.off_subject` ledger row. Never raises."""
    kw = {"what": "", "turn": turn, "said": said, "now": now, "by": "talk",
          "on": key, "at": at, "how": how, "lexicon": lexicon}
    try:
        wrote = cas_update(store, STATE, [_op_place(kw)], writer=WRITER, shape=_shape)
    except Exception:  # noqa: BLE001
        log.warning("asked: the talk on %s was not placed", key, exc_info=True)
        return "failed", None
    if wrote is None:
        return "failed", None
    item = find(wrote, key)
    if item is None or as_float(item.get(TALK_AT)) != round(float(at), 3):
        return "missing", None
    _ledger(store, {"event": EV_TALK, "id": item.get("id"), "turn": turn, "run_id": run_id})
    for h in item.get(HIS) or ():
        if (isinstance(h, Mapping) and h.get(MARKED_BY) == BY_SUBJECT
                and as_float(h.get(MARKED_AT)) == round(float(now), 3)):
            _ledger(store, {"event": EV_OFF_SUBJECT, "id": item.get("id"),
                            "turn": as_int(h.get("turn")), "text": h.get("text"),
                            "by": BY_SUBJECT, "run_id": run_id})
    return "placed", item


def _when(at: float) -> str:
    return time.strftime("%Y-%m-%d %H:%MZ", time.gmtime(at))


def naming(text: object, item: Mapping[str, Any]) -> list[str]:
    """PLANNING'S RULING (926): the few content words (`KNOWS_NAMING` at most,
    as the line spelt them, first seen first) of a line of its own that its
    standing text or notes also hold: what it offered, never its sentence.
    PURE."""
    from . import subject as _subject

    held = _subject.words(" ".join([str(item.get(STANDING_TEXT) or ""), *(
        str(n.get("text") or "") for n in item.get("notes") or () if isinstance(n, Mapping))]))
    held -= _subject.words(" ".join(sorted(_ASKING_WORDS | _FILLER)))
    out: list[str] = []
    for raw in re.findall(r"[A-Za-z][A-Za-z'-]+", str(text or "")):
        got = _subject.words(raw)
        if got and got <= held and raw not in out:
            out.append(raw)
        if len(out) >= KNOWS_NAMING:
            break
    return out


def knows_lines(item: Mapping[str, Any], heard: Sequence[Mapping[str, Any]]) -> list[str]:
    """PLANNING'S RULINGS (926): what he already knows, as the block's last
    lines: for the newest `KNOWS_MAX` heard lines (`heard_on`, newest first),
    when it told him where it stood (the newest with how often since the
    first), the words naming what it offered (`naming`), and his answer
    verbatim; then `KNOWS_RULE`. [] when it has told him nothing. PURE."""
    if not heard:
        return []
    first = _when(min(as_float(h.get("at")) for h in heard))
    out: list[str] = []
    for n, h in enumerate(heard[:KNOWS_MAX]):
        count = ""
        if n == 0:
            count = " (once)" if len(heard) == 1 else f" ({len(heard)} times since {first})"
        named = naming(h.get("text"), item)
        offered = f", naming {', '.join(named)}" if named else ""
        back = (f"he answered: \u00ab{h['his']}\u00bb." if h.get("his")
                else "he said nothing back.")
        out.append(f"{KNOWS_HEAD}{_when(as_float(h.get('at')))}{count}{offered}; {back}")
    return [*out, KNOWS_RULE]


def heard_on(item: Mapping[str, Any], rows_asc: Sequence[Mapping[str, Any]], *,
             lexicon: Any = None) -> list[dict[str, Any]]:
    """BRIEF 926 (a): what the robot has already said to him on the ask: its
    own lines in `rows_asc` (the session's turns, oldest first) since he
    asked, HEARD (`speech_outcome` in `HEARD_OUTCOMES`, 921's rule: told
    means heard; a silent, cancelled or unmarked line never counts). BRIEF
    969 (c): on the ask by its subject terms or candidates alone
    (`on_subject`), never by the standing text's or the notes' words; each
    with his reply to it ONLY INSIDE A CHAIN (969 (2), `rides`: the line
    carries on from a turn of his that rode): his turn DIRECTLY after it (the
    next row of either side is his), within `EXCHANGE_GAP_S`. Newest first,
    every one in `rows_asc`. PURE."""
    since = as_float(item.get("asked_at"))
    out: list[dict[str, Any]] = []
    rows = [r for r in rows_asc if r.get("role") == "assistant" or _his(r)]
    chain = rides(item, [{"role": ROLE_ROBOT if r.get("role") == "assistant" else ROLE_HIS,
                          "text": _speech_of(r), "at": as_float(epoch(r.get("ts"))) or None}
                         for r in rows], lexicon=lexicon)
    for n, r in enumerate(rows):
        if r.get("role") != "assistant" or str(r.get("speech_outcome") or "") \
                not in HEARD_OUTCOMES:
            continue
        at = as_float(epoch(r.get("ts")))
        text = _speech_of(r)
        if not text or at < since:
            continue
        if not on_subject(item, text, lexicon=lexicon):
            continue
        back = ""
        later = rows[n + 1] if n + 1 < len(rows) and chain[n] == IN_CHAIN else None
        if later is not None and _his(later) and \
                as_float(epoch(later.get("ts"))) - at <= EXCHANGE_GAP_S:
            back = " ".join(str(later.get("text") or "").split())
        out.append({"turn": as_int(r.get("id")), "at": round(at, 3),
                    "text": truncate(text, HEARD_CHARS), "his": truncate(back, HEARD_CHARS)})
    return list(reversed(out))


def working_text(item: Mapping[str, Any], heard: Sequence[Mapping[str, Any]] = ()) -> str:
    """BRIEF 888 (b): one ask's working as the reply reads it: what he asked,
    where its thinking stands, its kept notes, his newest words on it, and
    `WORKING_RULE`. "" when it holds none of the three. BRIEF 926 (a): and
    what it has already said to him on it (`heard`, `heard_on`), newest
    first, with his reply beside each: common ground. PURE."""
    standing = str(item.get(STANDING_TEXT) or "")
    notes = [str(n.get("text") or "") for n in item.get("notes") or ()
             if isinstance(n, Mapping) and str(n.get("text") or "").strip()]
    his = [h for h in his_on(item) if h.get("text")]
    his = his[-WORKING_HIS:]
    heard = [h for h in heard if isinstance(h, Mapping) and h.get("text")]
    if not (standing or notes or his or heard):
        return ""
    lines = [f"{WORKING_HEAD}: {display(item)}"]
    if standing:
        lines.append(f"Where my thinking stands: {standing}")
    if notes:
        lines.append("My notes on it, oldest first:")
        lines += [f"- {n}" for n in notes]
    if his:
        lines.append("What he has said on it (his words, not mine):")
        lines += [f"- \"{h['text']}\"" + (f" (turn {as_int(h['turn'])})" if h.get("turn")
                                          else "") for h in his]
    lines.append(WORKING_RULE)
    #: PLANNING'S RULINGS (926): what he already knows, LAST.
    lines += knows_lines(item, heard)
    return "\n".join(lines)


def working_block(store: StoreLike, *, session: str, pending: str = "",
                  lexicon: Any = None) -> str:
    """BRIEF 888 (b): the reply's working when his turn (`pending`) is on an
    ask: each such ask's `working_text`, and only theirs. "" otherwise.
    Never raises."""
    try:
        if not str(pending or "").strip():
            return ""
        texts, _row = talk_texts(store, session=session, pending=pending)
        if not texts:
            return ""
        #: BRIEF 943 (d): the request's block, off the standing row.
        on = talk_on(load_standing(store), texts, lexicon=lexicon)
        if not on:
            return ""
        #: BRIEF 926 (a): ONE read of the session's talk for every ask on it.
        rows = list(reversed([dict(r) for r in store.query(
            "turns", where={"session_id": str(session or "")}, order="id desc",
            limit=HEARD_SCAN)]))
        return "\n\n".join(t for t in (
            working_text(i, heard_on(i, rows, lexicon=lexicon)) for i in on) if t)
    except Exception:  # noqa: BLE001 - a read that failed rides nothing
        log.warning("asked: the working block was not read", exc_info=True)
        return ""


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


__all__ = ["BY_SUBJECT", "CANDIDATES", "CANDIDATES_HEAD", "EV_OFF_SUBJECT", "IN_CHAIN",
           "MARKED_AT", "MARKED_BY", "ON_BY", "ON_CARRY", "ON_HIS", "ROLE_HIS", "ROLE_ROBOT",
           "TALK_LINES", "candidate_hits", "candidates_from", "candidates_of",
           "is_candidates_line", "on_subject", "resort_his", "rides", "subject_hits",
           "talk_how",
           "KNOWS_HEAD", "KNOWS_RULE", "knows_lines", "naming",
           "HEARD_OUTCOMES", "OFF_SUBJECT", "heard_on", "his_on",
           "talk_words", "told_since", "workable",
           "his_since", "his_unseen",
           "EV_TALK", "TALK_AT", "TALK_STATES", "WORKING_RULE", "place_talk", "talk_before",
           "talk_on", "talk_texts", "working_block", "working_text",
           "EV_STANDING", "LOST_SINCE", "STANDING_AT", "STANDING_HEAD", "STANDING_RUN",
           "STANDING_TEXT", "is_standing_line", "standing_from", "standing_owed",
           "write_standing", "EV_MERGED", "EV_REOPENED", "HIS", "MERGED", "MERGED_INTO",
           "SLIP_KIND",
           "SLIP_REPEATED", "adds_work", "ask_lines", "backstop_lines", "continues",
           "embed_lines", "held_lines", "his_lines_before", "his_lines_from", "his_words",
           "add_his", "merged_row", "item_lines", "merge", "merge_plan",
           "note_lines", "rebuild_notes", "repeat_pairs", "repeat_score", "same_ask",
           "ASK_WHICH", "ask_which_block", "OPENING_CHARS", "SLIP_OPENING", "opening",
           "ASK_WANT_MAX", "WANT_PREFIX", "clean_subject",
           "display", "drop_id", "ANSWERED", "ANSWERED_AT", "ANSWERED_BY", "ANSWERED_WORDS",
           "EV_ANSWERED", "answer",
           "exchange_around", "held_wants", "is_withdrawal", "needs_subject", "set_subject",
           "withdrawal_target", "work_for", "ASKED_WEIGHT", "BY_BACKSTOP", "BY_TOOL",
           "DROPPED", "HAS", "ITEMS", "KEY_PREFIX",
           "OPEN", "ORIGIN", "STATE", "STATES", "TOLD", "agenda_items", "apply_plan", "ask",
           "backstop", "bare", "by_key", "console_detail", "copy_state", "counts", "drop",
           "exchange_before", "grounds", "is_ask", "is_key", "item_for", "items", "key_of",
           "load", "next_to_work", "note", "note_pass", "on_line", "pass_observation",
           "place", "plan_turns", "state_line", "state_words", "told", "warm_words",
           "work_line"]
