"""BRIEF 506: the robot's own unprompted line, carried for the turns that answer it.

Decision 191 (Ryan, 2026-11-16, on the first finding told live: "When I
replied yeah it should have counted as engaging and the subject continue").
THE HOOK STAYS: nothing here words a line or decides when one is spoken.

STEP 0 (gx10-1, read-only): at 20:12:05Z the robot said "Ryan, I just figured
out what's behind that "Original Master Recording" sticker on MoFi jackets."
(turn 28146); he said "Yeah." (28147) and the reply was "Fair. That song's
just a list of ways to be worn out." The reply's prompt (`turn_request` of
r0e255b8bf936: `history_row_ids` ... 28141-28146) ended on four OVERHEARD
lyric lines under his label, the `[spoke first, unprompted]` marker and the
hook, and held the finding NOWHERE: the tell's directive is that turn's own,
and 355's `Just now` line (`self_block._just_now`), which carries the want,
is 117 tokens alone and the Self block's 130-token cap (`blocks.
SELF_BUDGET_TOKENS`, whole lines from the end) drops it -- the user message
was 894 chars, where the line alone is ~500. So the model answered the song.

**ONE ROW, `state.social.own_line`**, written by `perform._words` when an
unprompted line is SPOKEN (`record`): the line, the spoken turn's id and
instant, and for a finding its whole substance (`goals.finding_substance`:
every word and every page). Each new unprompted line replaces it.

**IT IS GIVEN TO EVERY TURN OF HIS AFTER THE LINE** as its own tail slot just
above his words (`assembly.OWN_LINE_SLOT`, `render`), below the alignment
boundary, so the warmed prefix is never re-sealed for it -- **UNTIL HE
CHANGES THE SUBJECT OR THE CONVERSATION ENDS** (`carried`), with no timer:

* he changed the subject: a turn of his that carries a subject
  (`SUBJECT_TURN_WORDS` content words, `mind.subject.words`) which THE ONE
  MATCHER's turn mode (`subject.turn_on_words`, the store's lexicon; BRIEF
  508) does not join to the
  line's. "Yeah", "go on", "why?", "what?" carry none and continue;
* the conversation ended: BRIEF 509 (decisions 83, 187: no timers) -- the
  brain's OWN signal, the inner life's arming row on the scene's `ended`
  edge (`inner_life.ended_arming_row`: `mind.inner_life.armed`, trigger
  `conversation_ended`, the row 445's `WHEN_ENDS` opening reads), falling
  AFTER a turn of his that followed the line and before the turn being
  built (`ended_after`). The robot speaks up when no conversation is under
  way, so an edge between its line and his first answer is its own speech
  settling, not his conversation ending. Until 509 this was a 300 s gap
  (`addressing.AMBIENT_GAP_MIN_S`), which ended the line inside one
  conversation and held it across two.

Only a turn of HIS is read against it: the newest user row after the line
must be on his channels (`row_keys.HIS_TURN_SOURCES`), so the robot's own next
unprompted turn, an inner pass or overheard room speech is built without it.

**HIS FIRST TURN AFTER THE LINE, A SHORT ASSENT OR ON ITS SUBJECT, IS THE
LINE'S TAKE-UP** (`take_up_run`, from `last_bid.TakeUpWatch`): 477's line is
stamped answered (`reach_out.answered`, by the line's agenda ref), whatever
`state.social.last_bid` holds by then -- a glance answering his look replaces
that row, and the take-up was lost with it -- and one
`social.own_line.taken_up` row is written. 500's record is the conversation
itself (`mind.subject.lines_of`, where a short assent takes the line's subject
up, `subject.assents`).

Never raises: a store fault is a turn built without the line.
"""

from __future__ import annotations

import datetime as _dt
import logging
import re
import time
from collections.abc import Mapping, Sequence
from typing import Any

log = logging.getLogger("brain.social.own_line")

WRITER = "brain.social.own_line"
STATE_KEY = "social.own_line"
EVENT_TAKEN_UP = "social.own_line.taken_up"
#: A turn of his carries a subject when it has this many content words
#: (`goals.TURN_SUBJECT_WORDS`' figure): "yeah", "go on", "is that right"
#: carry none, and continue the line.
SUBJECT_TURN_WORDS = 3
#: How many turns after the line one read takes; a conversation on the line
#: that runs longer is read by its newest turns.
SCAN = 60
#: `turns.source` of room speech not addressed to it (`turn.turn_route`).
OVERHEARD = "overheard"
#: The tail section's words, in the robot's own voice like the rest of it.
#: BRIEF 733b: not "just": the line may be hours old (`WHEN_LINE` says when).
HEADER = "## What I said to him, unprompted"
SAID_LINE = "I spoke first, without being asked, and said: “{said}”"
ANSWERS = ("His turn below answers that line unless he has moved on. A short reply "
           "(\"yeah\", \"go on\", \"why?\", \"what?\") is him taking it up: I go on "
           "from my line{finding}, and do not change the subject.")
FINDING_WITH = ", with what I found"
FINDING_LINE = "What I found, which my line was about ({title}): {text}"
SOURCES_LINE = "Where I read it: {sources}"
MEANT_LINE = "What I meant to say with it: {want}"


#: BRIEF 733b: HE ASKS WHAT IT SAID. Live 12-02 18:02:17Z "Had your volume
#: down. I didn't hear you if you asked it what orange is. What did you say?"
#: carried three content words the matcher did not join to the line, and the
#: reply was built without the line it was asked to repeat. A turn of his that
#: asks for the line again continues it, whatever its words.
ASKS_AGAIN = re.compile(
    r"\b(?:what\s+did\s+you\s+(?:just\s+)?(?:say|ask|mean)"
    r"|what\s+was\s+(?:that|it)\b(?!\s+(?:about|for))"
    r"|did(?:n'?t|n\u2019t|\s+not)\s+(?:hear|catch)"
    r"|(?:say|ask)\s+(?:that|it)\s+again|come\s+again|repeat\s+(?:that|it|yourself)"
    r"|missed\s+(?:that|what\s+you\s+said)|what\s+were\s+you\s+saying)", re.I)
#: The block's words for when the line was said (BRIEF 733b: at 18:02:05Z it
#: said "I just asked you" of a line said 2 h 20 min before).
WHEN_LINE = "I said it {ago}."


def asks_again(text: Any) -> bool:
    """BRIEF 733b: does his turn ask the robot to say its line again? Pure."""
    return bool(ASKS_AGAIN.search(_one(text)))


def ago_words(seconds: float) -> str:
    """`2 hours 19 minutes ago`, `4 minutes ago`, `a moment ago`. Pure."""
    s = max(0, int(seconds))
    if s < 60:
        return "a moment ago"
    hours, minutes = divmod(s // 60, 60)
    parts = []
    if hours:
        parts.append(f"{hours} hour{'s' if hours != 1 else ''}")
    if minutes:
        parts.append(f"{minutes} minute{'s' if minutes != 1 else ''}")
    return " ".join(parts) + " ago"


def _epoch(value: Any) -> float | None:
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return float(value)
    text = str(value or "").strip()
    if not text:
        return None
    try:
        return _dt.datetime.fromisoformat(text.replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None


def _one(text: Any) -> str:
    return " ".join(str(text or "").split())


def finding_of(store: Any, store_key: Any) -> dict[str, Any] | None:
    """The finding a decision's `store_key` names, whole, or None. Read
    BEFORE `goals.told` so the older untold ones it carries are in it."""
    if not str(store_key or ""):
        return None
    try:
        from mind import goals

        return goals.finding_substance(store, store_key)
    except Exception:  # noqa: BLE001 - a finding unread is a line carried alone
        log.warning("own_line: the finding could not be read", exc_info=True)
        return None


def _spoken(store: Any, run_id: str) -> tuple[int | None, float | None]:
    """The spoken assistant turn's id and instant (`perform._spoken_turn_id`'s read)."""
    if not run_id:
        return None, None
    try:
        got = store.query("turns", where={"run_id": run_id, "role": "assistant"},
                          order="id desc", limit=1)
    except Exception:  # noqa: BLE001 - an unnamed turn is bounded by the clock
        return None, None
    if not got:
        return None, None
    ident = got[0].get("id")
    return (int(ident) if isinstance(ident, int) and not isinstance(ident, bool) else None,
            _epoch(got[0].get("ts")))


def record(store: Any, *, at: float, said: str, session_id: str, run_id: str = "",
           origin: str = "", agenda_id: str = "", agenda_ref: str = "",
           want: str = "", finding: Mapping[str, Any] | None = None) -> dict[str, Any] | None:
    """An unprompted line was SPOKEN: keep it for the turns that answer it.
    Returns the row written, or None (nothing said, no session, a store
    fault). Never raises."""
    line = _one(said)
    if not line or not str(session_id or ""):
        return None
    turn_id, spoken_at = _spoken(store, str(run_id or ""))
    row = {"at": round(float(spoken_at if spoken_at is not None else at), 3),
           "said": line, "session_id": str(session_id), "run_id": str(run_id or ""),
           "turn_id": turn_id, "origin": str(origin or ""),
           "agenda_id": str(agenda_id or ""), "agenda_ref": str(agenda_ref or ""),
           "want": _one(want), "finding": dict(finding) if finding else None,
           "taken_up_at": None, "taken_up_run": None}
    try:
        store.set("state", STATE_KEY, {"json": row}, writer=WRITER)
    except Exception:  # noqa: BLE001 - the line never costs the act
        log.warning("own_line: the row was not written", exc_info=True)
        return None
    return row


def read(store: Any) -> dict[str, Any] | None:
    try:
        got = store.get("state", STATE_KEY)
    except Exception:  # noqa: BLE001 - an unreadable row is no row
        return None
    value = got.get("json") if isinstance(got, Mapping) else None
    return dict(value) if isinstance(value, Mapping) and value.get("said") else None


def subject_words(row: Mapping[str, Any]) -> frozenset[str]:
    """What the line is about: its words, the finding's, and the goal's title."""
    from mind import subject

    finding = row.get("finding") if isinstance(row.get("finding"), Mapping) else {}
    texts = [row.get("said"), row.get("want"), finding.get("title"),
             *(finding.get("texts") or ())]
    return subject.union(*(subject.words(t) for t in texts))


def carried(row: Mapping[str, Any] | None, turns: Sequence[Mapping[str, Any]], *,
            lexicon: Any = None, ended: Sequence[float] = ()) -> tuple[bool, str]:
    """`(carried, why)`: is the line given to the turn being built? `turns`
    are the session's rows after the line, oldest first (`role`, `source`,
    `text`, `ts`); `ended` the instants of the conversation-end signal after
    the line (`ended_after`). Pure, and no clock.

    Not carried: no line; no turn of his after it, or the newest user row not
    his (`his_turn`); a conversation end between his first turn after the
    line and the turn being built (`conversation`); a turn of his with a
    subject the matcher does not join to the line's (`subject`)."""
    from mind import subject

    from .. import row_keys as rk

    if not row or not _one(row.get("said")):
        return False, "no_line"
    #: The turn being built is the newest user row that is not room speech.
    users = [t for t in turns if t.get("role") == rk.TURN_ROLE_HIS
             and t.get("source") != OVERHEARD]
    if not users or users[-1].get("source") not in rk.HIS_TURN_SOURCES:
        return False, "his_turn"
    his_at = [a for a in (_epoch(t.get("ts")) for t in users
                          if t.get("source") in rk.HIS_TURN_SOURCES) if a is not None]
    if len(his_at) >= 2 and any(his_at[0] < float(e) < his_at[-1] for e in ended):
        return False, "conversation"
    about = subject_words(row)
    for turn in turns:
        if turn.get("source") not in (*rk.HIS_TURN_SOURCES, None, ""):
            continue
        if turn.get("role") != rk.TURN_ROLE_HIS:
            continue
        #: BRIEF 733b: asking for the line again is on the line.
        if asks_again(turn.get("text")):
            continue
        mine = subject.words(turn.get("text"))
        #: BRIEF 508: the matcher's turn mode, his turn against the line.
        if len(mine) >= SUBJECT_TURN_WORDS and not subject.turn_on_words(mine, about, lexicon):
            return False, "subject"
    return True, ""


def render(row: Mapping[str, Any], *, now: float | None = None) -> str:
    """The tail section for a carried line. Pure: `now` (BRIEF 733b) adds
    when it was said, from the row's own `at`."""
    from mind import goals

    finding = row.get("finding") if isinstance(row.get("finding"), Mapping) else None
    lines = [HEADER, SAID_LINE.format(said=_one(row.get("said")))]
    at = _epoch(row.get("at"))
    if now is not None and at is not None:
        lines.append(WHEN_LINE.format(ago=ago_words(float(now) - at)))
    lines.append(ANSWERS.format(finding=FINDING_WITH if finding else ""))
    if finding:
        texts = "; and before that: ".join(_one(t) for t in finding.get("texts") or () if t)
        lines.append(FINDING_LINE.format(title=_one(finding.get("title")) or "a goal",
                                         text=texts))
        #: A page the finding's words already name (`_finding_text`'s
        #: "(source: ...)") is not named twice; a cut one is.
        pages = [p for p in goals.split_sources(finding.get("sources") or ())
                 if p not in texts]
        if pages:
            lines.append(SOURCES_LINE.format(sources=", ".join(pages)))
    elif _one(row.get("want")):
        lines.append(MEANT_LINE.format(want=_one(row.get("want"))))
    return "\n".join(lines)


def _after(store: Any, row: Mapping[str, Any]) -> list[dict[str, Any]]:
    """The session's turns after the line, oldest first. Raises on a fault."""
    session = str(row.get("session_id") or "")
    turn_id = row.get("turn_id")
    if isinstance(turn_id, int) and not isinstance(turn_id, bool):
        got = store.query("turns", where={"session_id": session, "id": {">": turn_id}},
                          order="id desc", limit=SCAN)
    else:
        since = _dt.datetime.fromtimestamp(float(row.get("at") or 0.0), _dt.UTC)
        stamp = since.isoformat(timespec="milliseconds").replace("+00:00", "Z")
        got = store.query("turns", where={"session_id": session, "ts": {">": stamp}},
                          order="id desc", limit=SCAN)
    return [dict(r) for r in reversed(got)]


#: BRIEF 509: the conversation-end signal's row, spelled as its writer
#: spells it (`inner_life.LEDGER_SOURCE`, `ARMED_EVENT`, `TRIGGER_ENDED`;
#: `mind.intentions` reads the same row as `WHEN_ENDS`).
ENDED_SOURCE = "route"
ENDED_EVENT = "mind.inner_life.armed"
ENDED_TRIGGER = "conversation_ended"
#: Arming rows one read takes (the event is shared by the other triggers).
ENDED_SCAN = 200


def ended_after(store: Any, row: Mapping[str, Any]) -> list[float]:
    """The instants the conversation ended after the line, oldest first.
    Raises on a fault."""
    since = _dt.datetime.fromtimestamp(float(row.get("at") or 0.0), _dt.UTC)
    stamp = since.isoformat(timespec="milliseconds").replace("+00:00", "Z")
    got = store.query("ledger", where={"source": ENDED_SOURCE, "event": ENDED_EVENT,
                                       "ts": {">": stamp}},
                      order="id asc", limit=ENDED_SCAN)
    out: list[float] = []
    for entry in got:
        body = entry.get("json")
        if not isinstance(body, Mapping) or body.get("trigger") != ENDED_TRIGGER:
            continue
        at = _epoch(body.get("at"))
        if at is None:
            at = _epoch(entry.get("ts"))
        if at is not None:
            out.append(at)
    return out


def with_pending(turns: Sequence[Mapping[str, Any]], pending: str) -> list[dict[str, Any]]:
    """BRIEF 733 (B): `turns` with the turn being built at their end when its
    row is not written yet. The speculation reads ahead at his pause, before
    his row exists (live 12-02 15:11:36Z: the reply was the speculation's
    build and `carried` found no turn of his, `his_turn`), so the words it was
    handed stand in for the row; a newest turn of his already holding them is
    that row. Pure."""
    from .. import row_keys as rk

    out = [dict(t) for t in turns]
    words = _one(pending)
    if not words:
        return out
    his = [t for t in out if t.get("role") == rk.TURN_ROLE_HIS
           and t.get("source") in rk.HIS_TURN_SOURCES]
    if his and _one(his[-1].get("text")) == words:
        return out
    out.append({"role": rk.TURN_ROLE_HIS, "source": rk.HIS_TURN_SOURCES[0],
                "text": words, "ts": None})
    return out


def block(store: Any, *, session_id: str, pending: str = "") -> str:
    """The tail section for the turn being built in `session_id`, or "".
    `pending` is that turn's words (BRIEF 733: read ahead before its row is
    written, `with_pending`). Never raises."""
    try:
        row = read(store)
        if not row or str(row.get("session_id") or "") != str(session_id or ""):
            return ""
        from mind import subject

        live, _why = carried(row, with_pending(_after(store, row), pending),
                             lexicon=subject.lexicon(store),
                             ended=ended_after(store, row))
        return render(row, now=time.time()) if live else ""
    except Exception:  # noqa: BLE001 - a turn is never lost to the line
        log.warning("own_line: the line could not be read for the turn", exc_info=True)
        return ""


def take_up_run(store: Any, run_id: str, *, session_id: str) -> bool:
    """A reply is terminal: if its turn is his FIRST after the line and the
    line is still carried at it (a short assent, or a turn on its subject),
    the line is taken up. Returns whether it was. Never raises."""
    from .. import row_keys as rk

    try:
        row = read(store)
        if (not row or row.get("taken_up_at") is not None or not run_id
                or str(row.get("session_id") or "") != str(session_id or "")):
            return False
        turns = _after(store, row)
        his = [t for t in turns if t.get("role") == rk.TURN_ROLE_HIS
               and t.get("source") in rk.HIS_TURN_SOURCES]
        if not his or str(his[0].get("run_id") or "") != str(run_id):
            return False
        first = his[0]
        upto = [t for t in turns if int(t.get("id") or 0) <= int(first.get("id") or 0)]
        from mind import subject

        live, _why = carried(row, upto, lexicon=subject.lexicon(store),
                             ended=ended_after(store, row))
        if not live:
            return False
        at = _epoch(first.get("ts"))
        if at is None:
            return False
        row.update(taken_up_at=round(at, 3), taken_up_run=str(run_id))
        store.set("state", STATE_KEY, {"json": row}, writer=WRITER)
        answered = False
        if row.get("agenda_ref"):
            from mind import reach_out

            answered = reach_out.answered(store, ref=str(row["agenda_ref"]), at=at)
        from . import rows

        store.append("ledger", {"source": rows.SOURCE, "json": {
            "event": EVENT_TAKEN_UP, "at": round(at, 3), "turn": first.get("id"),
            "run_id": str(run_id), "line_turn": row.get("turn_id"),
            "agenda": str(row.get("agenda_ref") or ""),
            "assent": subject.assents(first.get("text")),
            "finding": bool(row.get("finding")), "said_answered": answered}},
            writer=WRITER)
        return True
    except Exception:  # noqa: BLE001 - the take-up never costs the turn
        log.warning("own_line: the take-up was not written", exc_info=True)
        return False


__all__ = ["ASKS_AGAIN", "ENDED_EVENT", "ENDED_SOURCE", "ENDED_TRIGGER", "EVENT_TAKEN_UP",
           "HEADER", "SCAN", "STATE_KEY", "SUBJECT_TURN_WORDS", "WHEN_LINE", "WRITER",
           "ago_words", "asks_again", "block", "carried",
           "ended_after", "finding_of", "read", "record", "render", "subject_words",
           "take_up_run", "with_pending"]
