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
  `addressing.REPLY_WINDOW_S` from the line's end (the row's `ts` plus its
  `spoken_ms`): 296's measured edge, inside which every turn of his was a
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
WHYS: frozenset[str] = frozenset({
    WHY_QUESTION, WHY_SPOKE, WHY_WINDOW, WHY_NO_QUESTION, WHY_ANSWERED, WHY_SUBJECT,
    WHY_CONVERSATION,
    WHY_MUTED, WHY_TOLD_SILENT, WHY_OTHER_SPEAKER, WHY_UNREAD,
})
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
          window_s: float | None = None) -> tuple[bool, str, dict[str, Any]]:
    """`(open, why, detail)` for his line `text`. `turns` are the session's
    rows oldest first, ending before this line; `ended` the conversation-end
    instants after the robot's line; `age_s` seconds since that line ended
    (None: not known, no bound). Pure: the caller reads the clock."""
    from mind import subject

    from .addressing import dismissal_candidate_in

    detail: dict[str, Any] = {}
    if muted:
        return False, WHY_MUTED, detail
    at = next((i for i in range(len(turns) - 1, -1, -1)
               if turns[i].get("role") == "assistant"
               and turns[i].get("speech_outcome") == SPOKEN), None)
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


def _age(asked: Mapping[str, Any], wall: float | None) -> float | None:
    """Seconds from the robot's line's end (`ts` + `spoken_ms`) to `wall`;
    an unreadable stamp is past any window (fail closed for a statement)."""
    from mind import common

    if wall is None:
        return None
    stamp = common.epoch(asked.get("ts"))
    if stamp is None:
        return float("inf")
    try:
        spoken = max(0.0, float(asked.get("spoken_ms") or 0) / 1000.0)
    except (TypeError, ValueError):
        spoken = 0.0
    return wall - (stamp + spoken)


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
        asked = next((t for t in reversed(turns) if t.get("role") == "assistant"
                      and t.get("speech_outcome") == SPOKEN), None)
        ended: list[float] = []
        about = None
        lexicon = None
        age_s = _age(asked, wall) if asked is not None else None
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
                     lexicon=lexicon, age_s=age_s)
    except Exception:  # noqa: BLE001 - a fault is no floor; the ordinary rules judge
        log.warning("question_floor: the robot's line was not read", exc_info=True)
        return False, WHY_UNREAD, {}


__all__ = ["ENDED_EDGES", "KIND_REPLY", "KIND_UNPROMPTED", "SCAN", "WHYS", "WHY_ANSWERED",
           "WHY_CONVERSATION", "WHY_MUTED", "WHY_NO_QUESTION", "WHY_OTHER_SPEAKER",
           "WHY_QUESTION", "WHY_SPOKE", "WHY_SUBJECT", "WHY_TOLD_SILENT", "WHY_UNREAD",
           "WHY_WINDOW", "asks",
           "floor", "read"]
