"""BRIEFS 520 AND 532: when the robot has spoken to him, his next line is his turn.

**532 (decision 196) WIDENED 520 FROM A QUESTION TO ANY SPOKEN LINE.** At
16:03:34Z on 2026-11-17 the robot spoke up on his arrival ("... the briefing
has three stories if you want them.", turn 29687): no "?", so 520's floor did
not apply, and the window it opened was aimed at nobody (the roster held only
the not-yet-resolved `anon:450ed9`), so both of his lines (turns 29688,
29689) were ruled `addressing:no_who` and stored overheard. The record read
here is the one every speaking route writes -- the robot's newest `spoken`
assistant row on his session, whether it was a reply, a remark or own line,
a briefing offer, a task told, an arrival greeting or the inner voice's
delivered line -- so no route can open the floor by one bookkeeping and
leave it shut by another. What differs is only how long "next" lasts:

* a QUESTION (a `?` in its words) holds the floor until one of the closes
  below, with no clock (520, decision 194);
* a line that asked nothing holds it for the reply window,
  `addressing.REPLY_WINDOW_S` from the line's end (845: its audio's end,
  `line_end.line_end`, not the row's `ts` plus its `spoken_ms`, which
  counted audio played before the row was written twice): 296's measured
  edge, inside which every turn of his was a
  reply and past which none was, and the window 271's `unanswered` close
  already shuts an open conversation on (decision 104 (b)). Past it the
  floor is `window` and the ordinary rules judge.

The closes below hold for both.

Decision 194 (Ryan, 2026-11-17: "the robot asked a question, but when I
answered the answer "She's my partner" was overheard and not responded to").
Step 0 (gx10-1, read-only): turn 29630 at 05:25:17.240Z was the robot's own
unprompted line, "Ryan, quick question ... Who's Allison? ...", whose window
opened with `who` null; his answer 16.4 s on (turn 29631) was ruled
`addressing:no_who` and stored overheard. Over his last 200 voice turns, 5 of
the 65 first lines after a spoken question of the robot's were overheard.

**THE ROBOT'S QUESTION IS READ FROM THE TURNS, NOT KEPT ON A CLOCK.** The
robot's newest spoken line in the session (`speech_outcome` `spoken`) is a
question when its words, tags stripped, carry a `?` -- inside a reply to him
or a line it raised unprompted alike. While it is pending, his next line is
his turn whatever the addressed score says (`addressing.step_voice`'s
`question`), until one of these, read in this order:

* the console mute is on, or his last turn before the question told it to be
  quiet (`addressing.dismissal_candidate_in`): his word holds (`muted`,
  `told_silent`);
* there is no such question (`no_question`);
* he has answered: a turn of his on his channels after it (`answered`);
* the line is bound to another speaker: a different diarizer tag in the same
  epoch as his last turn, with more than one person in the room -- a relabel
  in a room of one is still him, `turn.turn_route`'s inversion
  (`other_speaker`);
* the conversation ended: the brain's own signal (509's
  `own_line.ended_after`, `conversation_ended` arming rows) has fallen TWICE
  since the question. The first edge after a line the robot spoke is its own
  speech settling (`scene.conversation_ended` goes false while it speaks and
  true once it stops, his turn being past `ENDED_QUIET_S`): 509's reading
  that an edge between the robot's line and his first answer is not his
  conversation ending. A second needs something else to have happened in
  between and then gone quiet (`conversation`);
* he changed the subject: this line, or an earlier overheard line of his tag
  since the question, carries a subject (`own_line.SUBJECT_TURN_WORDS`
  content words) the one matcher does not join to the question's
  (`subject.turn_on_words`, 506's rule) (`subject`).

* **643 / decision 243: he left.** When the room empties (the addressing
  state's `absent_for` past `ABSENCE_HYSTERESIS_S`, the room row fresh, the
  camera working, nobody in view or held present), `left` marks the question
  and it holds the floor no longer (`left`); its words go back among the
  questions the robot keeps for him (625's curiosity rows, routed `asked`),
  to be put to him when he is there. An event, not a timer.

No clock of its own (decisions 83 and 187). The read is bounded by rows
(`SCAN`), never by time. `floor` is pure; `read` takes the store and never
raises -- a fault is no floor, and the ordinary rules judge the line.
"""

from __future__ import annotations

import logging
import re
from collections.abc import Mapping, Sequence
from typing import Any

log = logging.getLogger("brain.social.question_floor")

WHY_QUESTION = "question"
#: 532: a spoken line of the robot's that asked nothing, inside its window.
WHY_SPOKE = "spoke"
#: 532: that line's reply window has run out (a question has none).
WHY_WINDOW = "window"
#: No spoken line of the robot's in the rows read (520's word, kept).
WHY_NO_QUESTION = "no_question"
WHY_ANSWERED = "answered"
WHY_SUBJECT = "subject"
WHY_CONVERSATION = "conversation"
WHY_MUTED = "muted"
WHY_TOLD_SILENT = "told_silent"
WHY_OTHER_SPEAKER = "other_speaker"
WHY_UNREAD = "unread"
#: 643: the room emptied while the question waited (`left`).
WHY_LEFT = "left"
WHYS: frozenset[str] = frozenset({
    WHY_QUESTION, WHY_SPOKE, WHY_WINDOW, WHY_NO_QUESTION, WHY_ANSWERED, WHY_SUBJECT,
    WHY_CONVERSATION,
    WHY_MUTED, WHY_TOLD_SILENT, WHY_OTHER_SPEAKER, WHY_UNREAD, WHY_LEFT,
})
#: 643: the question the room emptied on -- `{turn_id, ts}`, one row,
#: overwritten by the next -- and the ledger event that records it.
WRITER = "brain.social.question_floor"
LEFT_STATE_KEY = "social.question_left"
EVENT_LEFT = "social.question_left"
#: How the question goes back among the ones kept for him: asked of him
#: (`pursuit.route_of` reads "ask ..."), and an ephemeral add, so a question
#: already kept is re-armed rather than written twice (`curiosity.add`).
LEFT_RESOLVE_VIA = "ask him"
LEFT_ORIGIN = "live"
#: Whether the question was the robot's reply to him or a line it raised.
KIND_REPLY = "reply"
KIND_UNPROMPTED = "unprompted"
#: The session rows one read takes, newest first; a question older than this
#: many rows is not pending.
SCAN = 60
#: How many conversation-end edges after the question shut the floor (the
#: first is the robot's own speech settling; see the module docstring).
ENDED_EDGES = 2
SPOKEN = "spoken"
#: The robot's own unprompted prompt row (`turns.source` of `social.submit`).
UNPROMPTED_SOURCE = "social"
_TAG = re.compile(r"\[[A-Z_]+(?::[^\]]*)?\]")


def asks(text: Any) -> bool:
    """Does the robot's line put a question? Its words, tags stripped. Pure."""
    return "?" in _TAG.sub("", str(text or ""))


def _robots_line(row: Mapping[str, Any]) -> bool:
    """A spoken line of the robot's that can hold the floor.

    **BRIEF 843 (a): NOT A CANNED FAULT LINE.** `LOST_LINE` ("Sorry, I lost
    that. Could you say it again?") carries a `?`, so on 12-06 it read as a
    question pending for his answer after each of its 244 sayings, and the
    next room line was his turn. A line that is not a reply to him is no
    evidence a conversation is under way (`addressing.not_a_reply_line`);
    the floor reads past it to the robot's line before."""
    from .addressing import not_a_reply_line

    return (row.get("role") == "assistant" and row.get("speech_outcome") == SPOKEN
            and not not_a_reply_line(row.get("text")))


def _his(row: Mapping[str, Any]) -> bool:
    from .. import row_keys as rk

    return row.get("role") == rk.TURN_ROLE_HIS and row.get("source") in rk.HIS_TURN_SOURCES


def _off_subject(text: Any, about: Any, lexicon: Any) -> bool:
    from mind import subject

    from .own_line import SUBJECT_TURN_WORDS

    mine = subject.words(text)
    return len(mine) >= SUBJECT_TURN_WORDS and not subject.turn_on_words(mine, about, lexicon)


def floor(turns: Sequence[Mapping[str, Any]], *, text: str, speaker: str | None,
          speaker_epoch: str | None, n_present: int, muted: bool | None = False,
          ended: Sequence[float] = (), about: Any = None,
          lexicon: Any = None, age_s: float | None = None,
          window_s: float | None = None,
          left_turn: Any = None) -> tuple[bool, str, dict[str, Any]]:
    """`(open, why, detail)` for his line `text`. `turns` are the session's
    rows oldest first, ending before this line; `ended` the conversation-end
    instants after the robot's line; `age_s` seconds since that line ended
    (None: not known, no bound); `left_turn` the turn id the room last
    emptied on (643). Pure: the caller reads the clock."""
    from mind import subject

    from .addressing import dismissal_candidate_in

    detail: dict[str, Any] = {}
    if muted:
        return False, WHY_MUTED, detail
    at = next((i for i in range(len(turns) - 1, -1, -1)
               if _robots_line(turns[i])), None)
    if at is None:
        return False, WHY_NO_QUESTION, detail
    asked = turns[at]
    question = asks(asked.get("text"))
    before, after = turns[:at], turns[at + 1:]
    prompt = next((t for t in reversed(before) if t.get("role") == "user"
                   and t.get("run_id") and t.get("run_id") == asked.get("run_id")), None)
    detail = {"question_turn": asked.get("id"),
              "kind": (KIND_UNPROMPTED if prompt is not None
                       and prompt.get("source") == UNPROMPTED_SOURCE else KIND_REPLY),
              "asked": question,
              "route": (prompt.get("source") if prompt is not None else None)}
    last = next((t for t in reversed(before) if _his(t)), None)
    if last is not None and dismissal_candidate_in(str(last.get("text") or "")) is not None:
        return False, WHY_TOLD_SILENT, detail
    if any(_his(t) for t in after):
        return False, WHY_ANSWERED, detail
    if left_turn is not None and left_turn == asked.get("id"):
        return False, WHY_LEFT, detail
    if not question and age_s is not None:
        from .addressing import REPLY_WINDOW_S

        if age_s >= (REPLY_WINDOW_S if window_s is None else window_s):
            return False, WHY_WINDOW, detail
    if (last is not None and speaker and last.get("speaker") and n_present > 1
            and speaker_epoch and last.get("speaker_epoch") == speaker_epoch
            and last.get("speaker") != speaker):
        return False, WHY_OTHER_SPEAKER, detail
    if len(ended) >= ENDED_EDGES:
        return False, WHY_CONVERSATION, detail
    about = about if about is not None else subject.words(asked.get("text"))
    heard = [t for t in after if t.get("role") == "user" and speaker
             and t.get("speaker") == speaker and not _his(t)]
    if any(_off_subject(t.get("text"), about, lexicon) for t in (*heard, {"text": text})):
        return False, WHY_SUBJECT, detail
    return True, (WHY_QUESTION if question else WHY_SPOKE), detail


def _age(asked: Mapping[str, Any], wall: float | None,
         store: Any = None) -> float | None:
    """Seconds from the robot's line's end to `wall`; an unreadable stamp is
    past any window (fail closed for a statement).

    **845: THE END IS THE AUDIO'S** (`line_end.line_end`: the Pi's drain
    report for the run, else the gateway's `speech_outcome_set`). It was the
    row's `ts + spoken_ms`, and the row is written when the TEXT ends, after
    part of a streamed reply's audio had already played: 296's music reply
    read as ending 14.8 s after the room drained. With no audio record for
    the run (or no `store`) the row's own sum is the figure left."""
    from .line_end import line_end

    if wall is None:
        return None
    end, _source = line_end(store, asked)
    if end is None:
        return float("inf")
    return wall - end


def read(store: Any, *, session_id: str, text: str, speaker: str | None,
         speaker_epoch: str | None, n_present: int,
         wall: float | None = None) -> tuple[bool, str, dict[str, Any]]:
    """`floor` over the store: the session's newest rows, the mute, the
    line's subject (506's own line when it is that line), the
    conversation-end edges after it and, for a line that asked nothing, its
    age at `wall`. Never raises."""
    try:
        from mind import common, subject

        from ..body.mute import MUTE_STATE_KEY, MUTE_STATE_TABLE, muted_from_row
        from . import own_line

        muted = muted_from_row(store.get(MUTE_STATE_TABLE, MUTE_STATE_KEY))
        got = store.query("turns", where={"session_id": session_id}, order="id desc",
                          limit=SCAN)
        turns = [dict(r) for r in reversed(got)]
        asked = next((t for t in reversed(turns) if _robots_line(t)), None)
        ended: list[float] = []
        about = None
        lexicon = None
        age_s = _age(asked, wall, store) if asked is not None else None
        if not muted and asked is not None:
            stamp = common.epoch(asked.get("ts"))
            if stamp is not None:
                ended = own_line.ended_after(store, {"at": stamp})
            line = own_line.read(store)
            if line and line.get("turn_id") == asked.get("id"):
                about = own_line.subject_words(line)
            lexicon = subject.lexicon(store)
        return floor(turns, text=text, speaker=speaker, speaker_epoch=speaker_epoch,
                     n_present=n_present, muted=muted, ended=ended, about=about,
                     lexicon=lexicon, age_s=age_s, left_turn=_left_turn(store))
    except Exception:  # noqa: BLE001 - a fault is no floor; the ordinary rules judge
        log.warning("question_floor: the robot's line was not read", exc_info=True)
        return False, WHY_UNREAD, {}


def _left_turn(store: Any) -> Any:
    row = store.get("state", LEFT_STATE_KEY)
    payload = (row or {}).get("json")
    return payload.get("turn_id") if isinstance(payload, Mapping) else None


_SENTENCE = re.compile(r"(?<=[.!?])\s+")


def question_words(text: Any) -> str:
    """The sentences of the robot's line that ask, tags stripped: what goes
    back among the questions kept for him. The whole line when none does."""
    words = " ".join(_TAG.sub("", str(text or "")).split())
    asked = [part for part in _SENTENCE.split(words) if "?" in part]
    return " ".join(asked) if asked else words


def left(store: Any, *, session_id: str, wall: float) -> dict[str, Any] | None:
    """643: the room has emptied. A question of the robot's still waiting
    for his answer (`read` says `question`) stops holding the floor, and its
    words go back among the questions kept for him (`curiosity.add`, asked
    of him), to be put to him when he is there. Returns what it did, None
    when nothing was waiting. Store work: call it off the loop. Never raises.
    """
    try:
        from mind.common import iso

        from mind import curiosity

        from . import rows

        waiting, why, detail = read(store, session_id=session_id, text="", speaker=None,
                                    speaker_epoch=None, n_present=1, wall=wall)
        if not waiting or why != WHY_QUESTION:
            return None
        turn_id = detail.get("question_turn")
        got = store.query("turns", where={"id": turn_id}, limit=1) if turn_id else []
        if not got:
            return None
        store.set("state", LEFT_STATE_KEY, {"json": {"turn_id": turn_id, "ts": iso(wall)}},
                  writer=WRITER)
        #: At a spike's strength: what `add` gives a near-duplicate it
        #: re-arms, so a question he left mid-air is wanted as one kept is.
        kept = curiosity.add(store, question_words(got[0].get("text")), now=wall,
                             resolve_via=LEFT_RESOLVE_VIA, ephemeral=True,
                             origin=LEFT_ORIGIN, salience=curiosity.SPIKE_SALIENCE)
        done = {"event": EVENT_LEFT, "question_turn": turn_id,
                "kind": detail.get("kind"), "curiosity": kept.get("key") or None,
                "action": kept.get("action"), "why": kept.get("why")}
        store.append("ledger", {"source": rows.SOURCE, "json": done}, writer=WRITER)
        return done
    except Exception:  # noqa: BLE001 - a missed return costs one question, not the tick
        log.warning("question_floor: the question he left was not kept", exc_info=True)
        return None


__all__ = ["ENDED_EDGES", "EVENT_LEFT", "KIND_REPLY", "LEFT_STATE_KEY", "WHY_LEFT",
           "WRITER", "left", "question_words", "KIND_UNPROMPTED", "SCAN", "WHYS", "WHY_ANSWERED",
           "WHY_CONVERSATION", "WHY_MUTED", "WHY_NO_QUESTION", "WHY_OTHER_SPEAKER",
           "WHY_QUESTION", "WHY_SPOKE", "WHY_SUBJECT", "WHY_TOLD_SILENT", "WHY_UNREAD",
           "WHY_WINDOW", "asks",
           "floor", "read"]
