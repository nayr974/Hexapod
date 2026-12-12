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

**BRIEF 738 (4): TAKEN UP MEANS TAKEN UP.** 737's audit: the take-up fired
for 13 lines he denied and 9 he never answered (22 of 53 flags). His first
turn after the line is now read for what it was (`outcome_of`):

* NO REPLY -- it came after the reply window (`mind.cooling.WINDOW_S`, the
  binding 725's reply check reads a raise's reply in), or it only wakes the
  robot ("Robot.", `only_wakes`): `social.own_line.unanswered`;
* A DENIAL -- his words refused, challenged or denied the line
  (`cooling.reading` REFUSED: 654's `declined`, 716's rebuke), or the answer
  judgement found he denied its premise (725/726's `denied`, by
  `denied_by_judgement`, before or after this read): `social.own_line.denied`,
  its own outcome, and it counts against the line's kind as a brush-off does
  (`worth.learn_denied_line`) when no curiosity names the line (a
  curiosity's raise is counted by its own reply check, 310/654/726);
* his hearing of a confession (`cooling.READ_TOLD`): no take-up, no count.

Only what is left is the take-up. What reads it: `reach_out.answered` (the
line's part of the gate's reach-out pressure falls faster), the console's
Social view (`taken_up_at`); nothing else in the code, `want_taste`
(`mind.spent`) included, which reads the agenda family's take-up.
"""

from __future__ import annotations

import datetime as _dt
import logging
import re
import time
from collections.abc import Mapping, Sequence
from typing import Any

from mind.cooling import ASKS_AGAIN, CLARIFY, asks_again, clarifies
from mind.robot_name import NAMES_LOWER

log = logging.getLogger("brain.social.own_line")

WRITER = "brain.social.own_line"
STATE_KEY = "social.own_line"
EVENT_TAKEN_UP = "social.own_line.taken_up"
#: BRIEF 738 (4): the two outcomes that are not a take-up.
EVENT_DENIED = "social.own_line.denied"
EVENT_UNANSWERED = "social.own_line.unanswered"
OUTCOME_TAKEN_UP = "taken_up"
OUTCOME_DENIED = "denied"
OUTCOME_UNANSWERED = "unanswered"
OUTCOME_TOLD = "told"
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
#: BRIEF 914 (c): a finished project's piece, offered by the line; his yes is
#: answered with these words, the real text from the work (decision 144).
FINISHED_WITH = ", with the piece itself"
FINISHED_LINE = ("What I finished, which my line offered him ({title}), exactly as I "
                 "wrote it; if he wants to hear it, these are its words and I make up "
                 "no others: {text}")
SOURCES_LINE = "Where I read it: {sources}"
MEANT_LINE = "What I meant to say with it: {want}"
#: BRIEF 790 (2): the key of its own question the line came from, so "remove
#: that" can be aimed (`forget_fact` takes it back by this key).
MEANT_KEY = " [{key}]"


#: BRIEF 733b / 767 (9): HE ASKS WHAT IT SAID. BRIEF 828: the one test lives
#: in `mind.cooling` (so `agenda.resolve_asked` reads it too) and is
#: re-exported here, unchanged: `ASKS_AGAIN`, `CLARIFY`, `asks_again`,
#: `clarifies`.

#: The block's words for when the line was said (BRIEF 733b: at 18:02:05Z it
#: said "I just asked you" of a line said 2 h 20 min before).
WHEN_LINE = "I said it {ago}."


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
           want: str = "", finding: Mapping[str, Any] | None = None,
           curiosity: str = "") -> dict[str, Any] | None:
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
           "taken_up_at": None, "taken_up_run": None,
           #: BRIEF 738 (4): the curiosity the line put to him, whose own reply
           #: check counts his answer for its kind.
           "curiosity": str(curiosity or "") if str(curiosity or "").startswith(
               "curiosity.") else ""}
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


def his_zone() -> Any:
    """767 (8): his zone, so "earlier today" and "yesterday" are his days, not
    UTC's (`mind.common.DEFAULT_TZ`, the zone the mind keeps his days in)."""
    from zoneinfo import ZoneInfo

    from mind.common import DEFAULT_TZ

    return ZoneInfo(DEFAULT_TZ)


def source_key(store: Any, row: Mapping[str, Any]) -> str:
    """BRIEF 790 (2): the `curiosity.*` key the line came from: its own
    `curiosity`, else its agenda item's `store_key`. "" when it came from
    none, or on a fault. Never raises."""
    own = str(row.get("curiosity") or "")
    if own.startswith("curiosity."):
        return own
    agenda_id = str(row.get("agenda_id") or "")
    if not agenda_id:
        return ""
    try:
        from mind import agenda

        items = agenda.load(store).get("items") or ()
    except Exception:  # noqa: BLE001 - unread is none
        return ""
    for item in items:
        if isinstance(item, Mapping) and str(item.get("id") or "") == agenda_id:
            key = str(item.get("store_key") or "")
            return key if key.startswith("curiosity.") else ""
    return ""


def render(row: Mapping[str, Any], *, now: float | None = None, key: str = "") -> str:
    """The tail section for a carried line. Pure: `now` (BRIEF 733b) adds
    when it was said, from the row's own `at`."""
    from mind import goals

    finding = row.get("finding") if isinstance(row.get("finding"), Mapping) else None
    lines = [HEADER, SAID_LINE.format(said=_one(row.get("said")))]
    at = _epoch(row.get("at"))
    if now is not None and at is not None:
        from ..context.stamps import when_words

        #: In bands (`when_words`), so the pause's and the commit's read agree.
        lines.append(WHEN_LINE.format(ago=when_words(at, float(now), his_zone())))
    finished = bool(finding and finding.get("finished"))
    lines.append(ANSWERS.format(finding=(FINISHED_WITH if finished else FINDING_WITH)
                                if finding else ""))
    if finished:
        lines.append(FINISHED_LINE.format(
            title=_one(finding.get("title")) or "a project",  # type: ignore[union-attr]
            text=" ".join(_one(t) for t in finding.get("texts") or () if t)))  # type: ignore[union-attr]
    elif finding:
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
        lines.append(MEANT_LINE.format(want=_one(row.get("want")))
                     + (MEANT_KEY.format(key=key) if key else ""))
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
        return render(row, now=time.time(), key=source_key(store, row)) if live else ""
    except Exception:  # noqa: BLE001 - a turn is never lost to the line
        log.warning("own_line: the line could not be read for the turn", exc_info=True)
        return ""


#: BRIEF 738 (4), planning's addition: words that only wake the robot or
#: greet it ("Robot.", "Hey robot.", "Good morning, robot.") answer no line.
#: Live 12-02: "Robot." (turn 50220), 2 h 20 min after the orange line
#: (48972, 15:42:27Z), was flagged taken up (ledger 8290784).
#: An assent ("okay", decision 191's "yeah") is not one: it is his take-up.
WAKE_WORDS = frozenset((*"""robot richie hey hi hello hiya yo morning good evening
afternoon night""".split(), *NAMES_LOWER))


#: 767 (7): a turn only wakes when it calls the robot or greets it; "Good."
#: and "Morning." alone are words of his, not a call.
CALL_WORDS = frozenset((*"robot richie hey hi hello hiya yo".split(), *NAMES_LOWER))
GREETING = re.compile(r"\bgood\s+(?:morning|evening|afternoon|night)\b")
#: 767 (7): "I don't know" answers the line; it does not refuse it.
DONT_KNOW = re.compile(r"^\W*(?:i\s+(?:don'?t|don\u2019t|do\s+not)\s+know|dunno)\W*$",
                       re.I)


def only_wakes(text: Any) -> bool:
    """Are his words only a wake word or a greeting? Pure."""
    low = str(text or "").lower()
    words = re.findall(r"[a-z']+", low)
    return (bool(words) and all(w in WAKE_WORDS for w in words)
            and (any(w in CALL_WORDS for w in words) or bool(GREETING.search(low))))


def outcome_of(row: Mapping[str, Any], turn: Mapping[str, Any]) -> str:
    """BRIEF 738 (4): what his first turn after the line made of it. Pure.

    `OUTCOME_UNANSWERED` past the reply window; `OUTCOME_DENIED` when the
    judgement already found the premise denied on this turn (`denied_turn`)
    or his words refuse it (`cooling.reading`); `OUTCOME_TOLD` for his
    hearing of a confession; else `OUTCOME_TAKEN_UP`."""
    from mind import cooling

    line_at = _epoch(row.get("at"))
    at = _epoch(turn.get("ts"))
    if line_at is not None and at is not None and at - line_at > cooling.WINDOW_S:
        return OUTCOME_UNANSWERED
    #: The turn that answers the line, not one that only wakes the robot.
    if only_wakes(turn.get("text")):
        return OUTCOME_UNANSWERED
    if row.get("denied_turn") is not None and row.get("denied_turn") == turn.get("id"):
        return OUTCOME_DENIED
    if DONT_KNOW.match(" ".join(str(turn.get("text") or "").split())):
        #: 767 (7): an answer, not a refusal.
        return OUTCOME_TAKEN_UP
    read = cooling.reading(turn.get("text"), row.get("said"), heard=False)
    if read == cooling.READ_REFUSED:
        return OUTCOME_DENIED
    if read == cooling.READ_TOLD:
        return OUTCOME_TOLD
    return OUTCOME_TAKEN_UP


def names_curiosity(store: Any, row: Mapping[str, Any]) -> bool:
    """BRIEF 738 (4): does a curiosity's reply check count his answer to this
    line? Its own `curiosity`, or a pending raise check of the line's run
    that names one (`cooling.note_raise`). Never raises: unread is no."""
    if str(row.get("curiosity") or "").startswith("curiosity."):
        return True
    run = str(row.get("run_id") or "")
    if not run:
        return False
    try:
        from mind import agenda, cooling

        pending = agenda.load(store).get(cooling.PENDING_KEY) or ()
    except Exception:  # noqa: BLE001
        return False
    return any(isinstance(c, Mapping) and str(c.get("run_id") or "") == run
               and str(c.get("curiosity") or "").startswith("curiosity.") for c in pending)


def _not_taken_up(store: Any, row: dict[str, Any], first: Mapping[str, Any], *,
                  outcome: str, run_id: str, by: str) -> None:
    """BRIEF 738 (4): his first turn was no take-up: the row keeps the
    outcome, its ledger row is written, a denial counts against the kind."""
    from mind import subject, worth

    from . import rows

    at = _epoch(first.get("ts"))
    row.update(outcome=outcome, outcome_turn=first.get("id"))
    store.set("state", STATE_KEY, {"json": row}, writer=WRITER)
    if outcome == OUTCOME_TOLD:
        return
    counted = False
    kind = worth.kind_of(row.get("said"), agenda_origin=str(row.get("origin") or ""))
    if outcome == OUTCOME_DENIED and not names_curiosity(store, row):
        counted = worth.learn_denied_line(store, kind, now=at or 0.0,
                                          turn=first.get("id"))
    if outcome == OUTCOME_DENIED and first.get("id") is not None:
        withdraw_denied(store, row, int(first["id"]), now=at)
    store.append("ledger", {"source": rows.SOURCE, "json": {
        "event": EVENT_DENIED if outcome == OUTCOME_DENIED else EVENT_UNANSWERED,
        "at": round(at, 3) if at is not None else None, "turn": first.get("id"),
        "run_id": str(run_id), "line_turn": row.get("turn_id"),
        "agenda": str(row.get("agenda_ref") or ""), "by": by, "kind": kind,
        "counted_against_kind": counted,
        "assent": subject.assents(first.get("text"))}}, writer=WRITER)
    if outcome == OUTCOME_UNANSWERED:
        #: BRIEF 848 (3): its own line he left unanswered is felt, as the
        #: mirror of an exchange he liked, under its own cause.
        from mind import mood

        who = str(row.get("who") or first.get("speaker") or "someone").strip().lower()
        try:
            mood.felt_row(store, at if at is not None else time.time(), *mood.UNANSWERED,
                          source=EVENT_UNANSWERED, cause=f"{who or 'someone'}:left it unanswered")
        except Exception:  # noqa: BLE001 - a feeling never costs the outcome
            log.warning("own_line: the unanswered line was not felt", exc_info=True)


def withdraw_denied(store: Any, row: Mapping[str, Any], turn_id: int, *,
                    now: float | None = None) -> dict[str, Any] | None:
    """BRIEF 879 (b): HE DENIED THE LINE TOLD FROM AN AGENDA ITEM. The
    `denied` outcome already ties his turn to the line, and the line to its
    item (`source_key`: its own `curiosity`, else its agenda item's
    `store_key`), so no phrase list is added here: the item is withdrawn with
    a row naming his turn (`mind.turn_marks.on_denial`); no ground turn is
    marked not his (planning's ruling (1): only a row on his stated word).
    None when the line came from no item. Never raises."""
    try:
        key = source_key(store, row)
        if not key:
            return None
        from mind import turn_marks

        return turn_marks.on_denial(store, key, turn_id=int(turn_id),
                                    now=time.time() if now is None else float(now))
    except Exception:  # noqa: BLE001 - a withdrawal never costs the outcome
        log.warning("own_line: the denied line's item was not withdrawn", exc_info=True)
        return None


def denied_by_judgement(store: Any, turn_id: int, *, now: float) -> bool:
    """BRIEF 738 (4): the answer judgement found his turn `turn_id` denied
    the premise of a row the line before it asked (725/726's `denied`). If
    that turn is his first after the kept line, the line was not taken up:
    a take-up already stamped is withdrawn (its `reach_out` stamp too) and
    the row is `denied`; one not read yet is marked so the take-up reads it
    as denied. The kind is counted by the curiosity's own check (726), not
    here. Returns whether the row changed. Never raises."""
    try:
        row = read(store)
        if not row or row.get("outcome") not in (None, OUTCOME_TAKEN_UP):
            return False
        if row.get("taken_up_turn") == int(turn_id) and row.get("taken_up_at") is not None:
            from mind import reach_out

            from . import rows

            was = float(row["taken_up_at"])
            row.update(taken_up_at=None, outcome=OUTCOME_DENIED, outcome_turn=int(turn_id),
                       withdrawn_take_up={"at": was, "run": row.get("taken_up_run")})
            store.set("state", STATE_KEY, {"json": row}, writer=WRITER)
            withdraw_denied(store, row, int(turn_id), now=float(now))
            unstamped = (reach_out.unanswered(store, ref=str(row["agenda_ref"]), at=was,
                                              now=float(now))
                         if row.get("agenda_ref") else False)
            store.append("ledger", {"source": rows.SOURCE, "json": {
                "event": EVENT_DENIED, "at": round(float(now), 3), "turn": int(turn_id),
                "line_turn": row.get("turn_id"), "agenda": str(row.get("agenda_ref") or ""),
                "by": "judgement", "withdrew_take_up": True,
                "said_unanswered": unstamped}}, writer=WRITER)
            return True
        if row.get("taken_up_at") is None and row.get("outcome") is None:
            row["denied_turn"] = int(turn_id)
            store.set("state", STATE_KEY, {"json": row}, writer=WRITER)
            return True
        return False
    except Exception:  # noqa: BLE001 - a denial unkept never costs the judgement
        log.warning("own_line: the judgement's denial was not kept", exc_info=True)
        return False


def take_up_run(store: Any, run_id: str, *, session_id: str) -> bool:
    """A reply is terminal: if its turn is his FIRST after the line and the
    line is still carried at it (a short assent, or a turn on its subject),
    the line is taken up. Returns whether it was. Never raises."""
    from .. import row_keys as rk

    try:
        row = read(store)
        if (not row or row.get("taken_up_at") is not None or not run_id
                or row.get("outcome") is not None
                or str(row.get("session_id") or "") != str(session_id or "")):
            return False
        turns = _after(store, row)
        his = [t for t in turns if t.get("role") == rk.TURN_ROLE_HIS
               and t.get("source") in rk.HIS_TURN_SOURCES]
        #: 767 (7): a bare "What?" before it is no reading of the line: his
        #: next turn is the first that answers it.
        while len(his) > 1 and clarifies(his[0].get("text")):
            his.pop(0)
        if not his or str(his[0].get("run_id") or "") != str(run_id):
            return False
        first = his[0]
        if clarifies(first.get("text")):
            return False
        #: BRIEF 738 (4): no reply, a denial or his hearing of a confession is
        #: not a take-up, whatever the subject reads.
        outcome = outcome_of(row, first)
        if outcome != OUTCOME_TAKEN_UP:
            _not_taken_up(store, row, first, outcome=outcome, run_id=str(run_id),
                          by="judgement" if row.get("denied_turn") is not None
                          and outcome == OUTCOME_DENIED else "words")
            return False
        upto = [t for t in turns if int(t.get("id") or 0) <= int(first.get("id") or 0)]
        from mind import subject

        live, _why = carried(row, upto, lexicon=subject.lexicon(store),
                             ended=ended_after(store, row))
        if not live:
            return False
        at = _epoch(first.get("ts"))
        if at is None:
            return False
        row.update(taken_up_at=round(at, 3), taken_up_run=str(run_id),
                   taken_up_turn=first.get("id"), outcome=OUTCOME_TAKEN_UP)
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


__all__ = ["ASKS_AGAIN", "CLARIFY", "ENDED_EVENT", "ENDED_SOURCE", "ENDED_TRIGGER", "EVENT_DENIED",
           "EVENT_TAKEN_UP", "EVENT_UNANSWERED", "HEADER", "OUTCOME_DENIED", "OUTCOME_TAKEN_UP",
           "OUTCOME_TOLD", "OUTCOME_UNANSWERED", "SCAN", "STATE_KEY", "SUBJECT_TURN_WORDS",
           "WHEN_LINE", "WRITER", "asks_again", "block", "carried", "clarifies",
           "denied_by_judgement", "ended_after", "finding_of", "names_curiosity", "only_wakes",
           "outcome_of", "read", "record", "render", "subject_words", "take_up_run", "with_pending",
           "withdraw_denied"]
