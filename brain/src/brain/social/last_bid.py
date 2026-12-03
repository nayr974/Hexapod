"""TASK 355: the bid's want, kept for the conversation that answers it.

Ryan, in his own session: "when I have followed up on a bid, and asked the
robot "What do you want?" it doesn't seem to have any context as to why it made
a bid or what it wants to talk about". A rung 0 to 3 bid is made FOR a want and
the act row kept only its length; the conversation's Self block had no line for
it. This module is the one place that keeps the want between the act and the
turn that answers it.

**ONE ROW, `state.social.last_bid`, AND THREE STATES.**

* NO LINE -- no row, a row whose act was not delivered, an empty `want`, a row
  older than the window, or a topic 310 has cooled. A bid the gate DECIDED and
  the act did not deliver (gated at the door, no client, cut) never reaches
  this row at all: `record` is called only from the two sites that know the act
  went out, and refuses `delivered` anything but True.
* A WANT NOT YET TAKEN UP -- the line renders on every turn inside the window.
* TAKEN UP -- the first turn of his inside the window renders it, and when that
  turn's reply is terminal the row is stamped `taken_up`; every later turn
  renders nothing.

**WHO COUNTS AS "HIS" IS THE CONVERSATION, NOT THE IDENTITY.** Measured live on
2026-11-01: a voice-opened conversation's addressing row read `who:
"speaker_1"` (a diarizer tag) while the arrival wake for the same moment said
`arrival:Ryan`, and the bid's own `who` is a roster key (`id:Ryan`). A rule that
compared the turn's speaker to the bid's `who` would never fire on the live
shape. So the rule is the one every reader of take-up goes through (BRIEF
571, `mind.cooling.is_reply`: his channels or room speech on the live
session, inside the window): the FIRST such turn takes the want up, whoever
the diarizer said spoke it. Room speech never does here (planning's (a): no
voice enrolment ties an overheard turn to him, so it answers only words, and
this row's act is a wordless bid). The robot's own remark (`source =
'social'`) is not such a turn and cannot take its own want up.

**TAKE-UP SPENDS THE ITEM'S DAY THROUGH `agenda.mark_raised`'S EXISTING PATH**
(`perform._mark_raised`), so the agenda does not offer the same want again
today; nothing new is written on the agenda row. It does NOT arm 310's response
check: that check asks "did he answer a raise", and the take-up IS his answer --
arming it after his turn would cool a topic he just engaged with unless he
spoke a second time inside three minutes. A spoken rung was already marked at
the speech (`perform._words`), so its take-up only clears the line.

Nothing here speaks, decides or schedules an act. The one knob is the window,
`BRAIN_SELF_LAST_BID_S` (decision 83: no doors).
"""

from __future__ import annotations

import datetime as _dt
import logging
import os
import textwrap
from collections.abc import Mapping
from typing import Any

from . import rows

log = logging.getLogger("brain.social.last_bid")

WRITER = "brain.social.last_bid"

#: The row. ONE constant for its writer (`record`, `take_up_run`) and its three
#: readers (`self_block._just_now`, `/health.social.last_bid`, `SELF.md`).
STATE_KEY = "social.last_bid"

#: The window, and the only knob (decision 83). Read at CALL time so
#: `/health` and the Self block report the running child's value.
WINDOW_ENV = "BRAIN_SELF_LAST_BID_S"
DEFAULT_WINDOW_S = 600.0

#: The spoken rungs. Their act IS the raise in words, already marked raised by
#: `perform._words` under `spoke`, so a take-up only clears their line.
SPOKEN_RUNGS: tuple[int, ...] = (rows.RUNG_WORDS, rows.RUNG_OPEN)

#: A spoken rung's sentence, cut on a word boundary: the line shares the Self
#: block's 130-token budget with the mood and the stance above it, and the want
#: (`residents.NOTE_CHARS`, 320) is the part that must survive.
SAID_CHARS = 200

#: `/health.social.last_bid`'s five fields, in the brief's order.
HEALTH_FIELDS: tuple[str, ...] = ("at", "rung", "who", "want_chars", "taken_up")

#: BRIEF 367: THE FOUR STATES A DELIVERED ACT CAN BE IN, BECAUSE THERE ARE FOUR.
#: * `want`   -- it was FOR something to say (355's line, unchanged);
#: * `cause`  -- nothing to say, and a cause in its producer's own words (a
#:               curiosity's thing, a drive's feeling);
#: * `none`   -- nothing to say and no words for why (a producer that gave none
#:               or gave something unreadable); rare by construction;
#: * `answer` -- a `bid.answer` glance: it answered his look.
STATE_WANT = "want"
STATE_CAUSE = "cause"
STATE_NONE = "none"
STATE_ANSWER = "answer"
#: BRIEF 774 (step 3): `first` -- a spoken check line ("have you got a
#: moment?") asked for a want it did not yet say. The want is kept for his
#: reply: a yes opens the conversation with the want offered first; "not now",
#: a no or no reply holds it (`cooling.holds_off`, `cooling.settle`).
STATE_FIRST = "first"
STATES: tuple[str, ...] = (STATE_WANT, STATE_CAUSE, STATE_NONE, STATE_ANSWER,
                           STATE_FIRST)
#: The INITIATED acts with nothing to say: what `wantless` counts.
WANTLESS_STATES: tuple[str, ...] = (STATE_CAUSE, STATE_NONE)

#: `/health.social.last_bid_cause`: the cause beside 355's five fields. A
#: SEPARATE key because 355 pins `last_bid` to exactly its five.
CAUSE_HEALTH_FIELDS: tuple[str, ...] = ("state", "kind", "source", "why", "value",
                                        "cost", "pressure", "act_p", "empty_bid",
                                        "opening", "empty_bid_step", "retracted")


def _null_cause(store: Any, cause: Any) -> tuple[bool, int | None]:
    """BRIEF 396: is this cause a curiosity minted from a null observation?
    `(null, retracted_by)`: the second is the `seen_activity.retract` row's id
    once the retraction has archived it. Never raises."""
    if not isinstance(cause, Mapping) or cause.get("kind") != "curiosity":
        return False, None
    key = str(cause.get("source") or "")
    if not key:
        return False, None
    try:
        from mind.seen_activity import is_null_mint

        got = store.get("state", key)
        row = got.get("json") if isinstance(got, Mapping) else None
        if not isinstance(row, Mapping) or not is_null_mint(row):
            return False, None
        by = row.get("retracted_by")
        return True, (int(by) if isinstance(by, int) else None)
    except Exception:  # noqa: BLE001 - an unreadable cause is kept as it was
        return False, None


def state_of(act: Mapping[str, Any]) -> str | None:
    """Which of `STATES` an act row is in, or None for one nothing should keep.

    None is 355's keyed miss: an act with no want and no cause, or whose cause
    is the AGENDA -- an item that was meant to carry words and resolved none.
    Keeping that would replace a real want with an empty one, which 355 refuses
    ("an empty want keeps nothing: the earlier delivered want stands").
    """
    if str(act.get("want") or "").strip():
        return STATE_WANT
    cause = act.get("cause")
    if not isinstance(cause, Mapping):
        return None
    kind = str(cause.get("kind") or "")
    if kind == "answer":
        return STATE_ANSWER
    if not kind or kind == "agenda":
        return None
    why = cause.get("why")
    return STATE_CAUSE if isinstance(why, str) and why.strip() else STATE_NONE


def window_s(env: Mapping[str, str] | None = None) -> float:
    """`BRAIN_SELF_LAST_BID_S`, default 600 s. A bad or non-positive value is
    the default, so a typo cannot silently shut the line or hold it forever."""
    source = os.environ if env is None else env
    raw = str(source.get(WINDOW_ENV) or "").strip()
    if not raw:
        return DEFAULT_WINDOW_S
    try:
        value = float(raw)
    except ValueError:
        return DEFAULT_WINDOW_S
    return value if value > 0.0 else DEFAULT_WINDOW_S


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


def _topic_key(store: Any, agenda_id: str) -> str:
    """The cooling table's key for the bid's agenda item, by `agenda.key_for`
    (its one speller). "" for a bid with no agenda item, which 310 never cools."""
    if not agenda_id:
        return ""
    try:
        from mind import agenda

        state = agenda.load(store)
        row = next((r for r in (state.get("items") or ())
                    if str(r.get("id")) == agenda_id), None)
        item = agenda.from_row(row) if isinstance(row, Mapping) else None
        return agenda.key_for(item) if item is not None else ""
    except Exception:  # noqa: BLE001 - a missing key is an uncooled line
        log.warning("last_bid: the topic key could not be read", exc_info=True)
        return ""


def record(store: Any, act: Mapping[str, Any], *, at: float, agenda_id: str = "",
           said: str = "", first: bool = False, run_id: str = "") -> dict[str, Any] | None:
    """Keep a DELIVERED act's want for the conversation. Never raises.

    Called by the two sites that know an act went out: `Answerer.initiate`
    (rungs 0 to 3, `perform`'s direct path and `l4`'s INSTEAD and overlong
    glance), `Answerer.answer` (brief 367) and `perform._words` (a spoken rung,
    with the sentence). Returns the row written, or None when there is nothing
    to keep -- an undelivered act, or `state_of` None (355's empty want with no
    cause of its own) -- in which case the previous row stands.
    """
    if act.get("delivered") is not True:
        return None
    want = str(act.get("want") or "").strip()
    state = state_of(act)
    if state is None:
        return None
    if first:
        #: BRIEF 774: a check line keeps its want, and only a want.
        if state != STATE_WANT:
            return None
        state = STATE_FIRST
    cause = act.get("cause") if isinstance(act.get("cause"), Mapping) else None
    #: BRIEF 396: NO ACT FROM NOTHING. A cause that is a null observation's
    #: curiosity is never kept; the earlier row stands.
    if not want and _null_cause(store, cause)[0]:
        return None
    #: BRIEF 556: AN ANSWER TO HIS LOOK NEVER REPLACES A BID OF ITS OWN that
    #: his turn has not heard yet. Step 0: 2 of the 19 own-initiative acts his
    #: turn followed inside the reply window over seven days were replaced by
    #: a `bid.answer` glance, and the turn was told it had answered his look.
    if state == STATE_ANSWER and _live_initiated(read(store), at=float(at)):
        return None
    rung = act.get("rung")
    row = {
        "at": round(float(at), 3),
        "ts": str(act.get("ts") or ""),
        "rung": int(rung) if isinstance(rung, int) else None,
        "kind": str(act.get("kind") or ""),
        "who": act.get("who") if isinstance(act.get("who"), str) else None,
        "want": want,
        "said": (textwrap.shorten(str(said or ""), SAID_CHARS, placeholder=" …")
                 if rung in SPOKEN_RUNGS and str(said or "").strip() else ""),
        #: BRIEF 774: the run of a check line, for the talk's level
        #: (`mind.engagement`), which reads his answer to it as one miss.
        "run_id": str(run_id or "") if first else "",
        "origin": str(act.get("origin") or ""),
        "agenda_id": str(agenda_id or ""),
        "topic_key": _topic_key(store, str(agenda_id or "")),
        "delivered": True,
        "taken_up": False,
        "taken_up_at": None,
        "taken_up_run": None,
        #: BRIEF 367: which state, and the cause as the act row recorded it.
        "state": state,
        "cause": dict(cause) if cause is not None else None,
        #: BRIEF 556: what the body DID (`bid.compose`'s frame types), the
        #: act's own `why` token, and the cause in the robot's own words
        #: (`cause_words`), so the turn's line names the act he saw and a
        #: reason it can say.
        "parts": [str(p) for p in (act.get("parts") or ()) if isinstance(p, str)],
        "act_why": str(act.get("why") or ""),
        "words": cause_words(store, cause),
    }
    try:
        store.set("state", STATE_KEY, {"json": row}, writer=WRITER)
    except Exception:  # noqa: BLE001 - the line never costs the act
        log.warning("last_bid: the row was not written", exc_info=True)
        return None
    return row


#: BRIEF 556: the cause's words are cut here, on a word boundary.
WORDS_CHARS = 240


def cause_words(store: Any, cause: Any) -> str:
    """BRIEF 556: the cause in words the robot can give as its own reason.

    Step 0 (2026-11-18): a curiosity's `why` is `curiosity._why_text`, which
    takes the row's `topic` or `about` before its question -- so 7 of the 13
    curiosity causes his turn followed in seven days read "ryan" or
    "activity-typing-smartphone", a label and a slug. The curiosity's own
    `question` is what it was wondering, in its writer's words, so it is read
    from the row the cause names; any other cause keeps its producer's `why`.
    Never invented: "" when neither has words. Never raises."""
    if not isinstance(cause, Mapping):
        return ""
    why = " ".join(str(cause.get("why") or "").split())
    if cause.get("kind") == "curiosity" and str(cause.get("source") or ""):
        try:
            got = store.get("state", str(cause["source"]))
            row = got.get("json") if isinstance(got, Mapping) else None
            question = row.get("question") if isinstance(row, Mapping) else None
            if isinstance(question, str) and question.strip():
                why = " ".join(question.split())
        except Exception:  # noqa: BLE001 - an unread row keeps the act's own words
            log.warning("last_bid: the curiosity's question was not read", exc_info=True)
    return textwrap.shorten(why, WORDS_CHARS, placeholder=" …") if why else ""


def _live_initiated(row: Mapping[str, Any] | None, *, at: float) -> bool:
    """A kept WORDLESS act of the robot's OWN (a want, a cause, or none) that
    no turn of his has taken up and whose window is still open at `at`. A
    spoken rung is not one: 506's own-line slot carries its line whatever
    this row holds."""
    if not row or row.get("delivered") is not True or row.get("taken_up"):
        return False
    if row.get("rung") not in SLOT_RUNGS:
        return False
    state = row.get("state") or (STATE_WANT if str(row.get("want") or "").strip() else None)
    if state not in (STATE_WANT, STATE_CAUSE, STATE_NONE):
        return False
    kept_at = _epoch(row.get("at"))
    return kept_at is not None and 0.0 <= at - kept_at <= window_s()


def read(store: Any) -> dict[str, Any] | None:
    try:
        got = store.get("state", STATE_KEY)
    except Exception:  # noqa: BLE001 - an unreadable row is no row
        return None
    value = got.get("json") if isinstance(got, Mapping) else None
    return dict(value) if isinstance(value, Mapping) else None


def take_up_run(store: Any, run_id: str, *, session_id: str,
                window: float | None = None) -> bool:
    """A reply is terminal: if its turn was his reply inside the window, the
    want is taken up. Returns whether it was. Never raises.

    The turn is found by its run id on the `turns` table and judged by
    `mind.cooling.is_reply` on `session_id` (BRIEF 571) -- never by `speaker`,
    which on the live shape is a diarizer tag (`speaker_1`) the bid's `who`
    cannot equal.
    """
    from .. import row_keys as rk

    if not run_id:
        return False
    try:
        found = store.query("turns", where={"run_id": str(run_id),
                                            "role": rk.TURN_ROLE_HIS}, limit=1)
    except Exception:  # noqa: BLE001 - an unreadable turn takes nothing up
        log.warning("last_bid: the reply's turn could not be read", exc_info=True)
        return False
    return _take_up(store, found[0] if found else None, run_id=str(run_id),
                    session_id=session_id, window=window)


def _take_up(store: Any, turn: Mapping[str, Any] | None, *, run_id: str,
             session_id: str, window: float | None) -> bool:
    """The take-up, once his turn is in hand: `mind.cooling.is_reply` decides
    whether it replied to the kept act, inside the act's window. Never by
    room speech (BRIEF 571, planning's (a)): the kept act is a wordless bid,
    or a spoken rung whose own reply window is the settle's, not this one."""
    from mind import cooling

    row = read(store)
    if not row or row.get("taken_up") or row.get("delivered") is not True:
        return False
    #: BRIEF 367: a want-less line is taken up like a want's -- the first turn of
    #: his inside the window hears it once. A row with no state is a 355 row,
    #: which kept only wants.
    has_line = (str(row.get("want") or "").strip()
                or row.get("state") in (STATE_CAUSE, STATE_NONE, STATE_ANSWER))
    if not has_line or not turn or not session_id:
        return False
    bid_at = _epoch(row.get("at"))
    turn_at = _epoch(turn.get("ts"))
    span = window_s() if window is None else float(window)
    if row.get("state") == STATE_FIRST:
        span = first_window_s() if window is None else float(window)
    if bid_at is None or turn_at is None:
        return False
    if not cooling.is_reply(turn, start=bid_at, end=bid_at + span, spoken=False,
                            session=str(session_id)):
        return False
    row.update(taken_up=True, taken_up_at=round(turn_at, 3), taken_up_run=run_id)
    try:
        store.set("state", STATE_KEY, {"json": row}, writer=WRITER)
    except Exception:  # noqa: BLE001 - a lost stamp shows the line once more
        log.warning("last_bid: the take-up was not written", exc_info=True)
        return False
    if row.get("state") == STATE_FIRST:
        #: BRIEF 774: HIS ANSWER TO THE CHECK. A yes opened the talk and this
        #: reply offered the want first, so its day is spent as a take-up of a
        #: kept want is (no response check: his turn is the answer). "Not
        #: now" or a no spends nothing: the want is held, and the check line's
        #: response check cools it once (`cooling.settle`, `holds_off`).
        if row.get("agenda_id") and not cooling.holds_off(turn.get("text")):
            from .perform import _mark_raised

            _mark_raised(store, {"agenda_id": row["agenda_id"],
                                 "origin": row.get("origin") or ""},
                         at=turn_at, session_id=str(session_id), arm_check=False)
        return True
    #: BRIEF 368: A SPOKEN raise he answered is TAKEN UP on its family -- done
    #: for 14 days unless new work on the topic is named. A raise that was
    #: never spoken (a want-less glance whose window his turn fell inside) is
    #: NOT a take-up: the branch below only clears its line and spends its day.
    #: BRIEF 654 (3): a reply that did not recognise the subject or would not
    #: take it ("I don't know what you're talking about") takes nothing up:
    #: the raise's settle cools its family as a rebuff (`agenda.apply_settled`).
    if row.get("rung") in SPOKEN_RUNGS and row.get("agenda_id") \
            and not cooling.declined(turn.get("text")):
        from mind import agenda, reach_out

        from .perform import _agenda_ref

        agenda.take_up(store, str(row["agenda_id"]), at=turn_at)
        #: BRIEF 477: and the line's pressure in the gate falls faster from
        #: here: a welcomed line costs little, an ignored one more.
        reach_out.answered(store, ref=_agenda_ref(str(row["agenda_id"])), at=turn_at)
    if row.get("rung") not in SPOKEN_RUNGS and row.get("agenda_id"):
        from .perform import _mark_raised

        _mark_raised(store, {"agenda_id": row["agenda_id"],
                             "origin": row.get("origin") or ""},
                     at=turn_at, session_id=str(session_id), arm_check=False)
    return True


def health(store: Any) -> dict[str, Any]:
    """`/health.social.last_bid`: the five fields, None each when no row."""
    row = read(store) or {}
    want = str(row.get("want") or "")
    return {"at": row.get("ts") or None, "rung": row.get("rung"),
            "who": row.get("who"), "want_chars": len(want) if row else None,
            "taken_up": bool(row.get("taken_up")) if row else None}


def cause_health(store: Any) -> dict[str, Any]:
    """`/health.social.last_bid_cause`: the last kept act's state and cause."""
    row = read(store) or {}
    cause = row.get("cause") if isinstance(row.get("cause"), Mapping) else {}
    state = row.get("state") or (STATE_WANT if str(row.get("want") or "") else None)
    #: BRIEF 396: a cause the seen-activity retraction superseded is not
    #: named: every field None and `retracted` the retraction's ledger id.
    null, by = _null_cause(store, cause) if cause and not row.get("want") else (False, None)
    if null:
        return {**dict.fromkeys(CAUSE_HEALTH_FIELDS), "retracted": by}
    out: dict[str, Any] = {"state": state if row else None}
    for name in CAUSE_HEALTH_FIELDS[1:-1]:
        out[name] = cause.get(name) if cause else None
    out["retracted"] = None
    return out


# ------------------------------------------------ BRIEF 556: the turn's line
#
# Decision 204 (Ryan, 2026-11-18): "The robot still doesn't seem to ever have a
# reason for a bid when I ask it. Most recent example, it flashed it's eyes. I
# asked "What's up?" It answered "Not much, I'm just sitting here."" STEP 0
# (gx10-1, read-only): the act was `social.act` 6676588, a rung 2 composed bid
# (glance, `curious` eyes, the tick) on an arrival opening, 3.4 s before his
# turn, caused by a curiosity; the row was kept and his run took it up. The
# Self block's `Just now:` line then told the model it "looked over with a
# little gesture toward the person here" because a third-person, cut-off
# sentence "caught your attention", and that it "had nothing in mind to tell
# the person here, and if asked you may say exactly that" -- which it did. The
# line was 93 of the Self block's 130 tokens, so a longer mood cut it too.
#
# So the line for an act of the robot's OWN (rungs 0 to 3, a want, a cause or
# none) is its own protected tail slot (`assembly.BID_CAUSE_SLOT`), just above
# his words, paid for by widening the budget (506's rule): the act as he saw
# it, the reason in the robot's own words, and that this IS the answer to
# "what's up?". Spent once by 355's take-up. An answer to his look and a
# spoken rung keep the Self block's line (`self_block._just_now`).

#: The body's parts in plain words, by `bid.compose`'s frame types. An
#: emotion frame is the eyes' colour and the antennas (`body.shell.eyes`).
PART_WORDS: dict[str, str] = {
    "glance": "looked over",
    "emotion": "flashed my eyes",
    "sfx": "made a little sound",
}
#: A row with no parts (one kept before 556) is named by its rung.
RUNG_WORDS: dict[int, str] = {
    rows.RUNG_GLANCE: "looked over",
    rows.RUNG_EMOTION: "flashed my eyes",
    rows.RUNG_COMPOSED: "looked over and flashed my eyes",
    rows.RUNG_VALENCE: "flashed my eyes",
}
#: The rungs whose line is the slot's (the wordless ones).
SLOT_RUNGS: frozenset[int] = frozenset(RUNG_WORDS)
#: The states whose line is the slot's: the robot's own acts.
SLOT_STATES: tuple[str, ...] = (STATE_WANT, STATE_CAUSE, STATE_NONE)

#: A cause by its producer's kind, in the robot's voice; `{words}` is
#: `cause_words`. A kind this table does not hold is named as itself.
#: BRIEF 730 (carried from 728's ruling 2): first person, him in the third.
CAUSE_REASONS: dict[str, str] = {
    "curiosity": "this was on my mind: “{words}”",
    "rhythm": "the room felt out of its usual rhythm: {words}",
    "mull": "I wanted something to think about ({words})",
    "attention": "of what I had just noticed: “{words}”",
    "event": "of what I had just seen: “{words}”",
}
#: A track start's cause is the track (`Answerer.music_start`).
MUSIC_REASON = "a new track had come on: {words}"
#: A producer that gave no words still has a true kind of cause, said plainly.
PLAIN_REASONS: dict[str, str] = {
    "rhythm": "the room felt out of its usual rhythm",
    "mull": "I wanted something to think about",
}
#: The opening the act was made at, as plain fact (`rows.OPENING_KINDS`).
#: `{who}` is the person's name, or "someone".
OPENING_WORDS: dict[str, str] = {
    rows.OPENING_ATTENTIVE: "{who} looked my way",
    rows.OPENING_ARRIVAL: "{who} came into view",
    rows.OPENING_PAUSE_AFTER_SPEECH: "{who} paused after speaking",
    rows.OPENING_AMBIENT_GATE: "I heard talk in the room",
    rows.OPENING_ACTIVITY_CHANGE: "{who} changed what they were doing",
    rows.OPENING_QUIET_SETTLED: "{who} went quiet",
    rows.OPENING_NOTICED: "something caught my notice",
}
#: Nothing recorded behind it at all: the truth is that there was nothing.
IDLE_REASON = "on an idle impulse, with nothing behind it"
#: Said after every line: a fact the model may use, never a script.
#: BRIEF 730: every line is first person now; `TRUE_ANSWER` is kept as the
#: one spelling, worded as the want line's.
TRUE_ANSWER = "If he asks what's up or why, that is my true answer."
#: BRIEF 728: the want line's closing sentence, in the first person.
TRUE_ANSWER_MINE = "If he asks what's up or why, that is my true answer."
NOTHING_MORE = "I had nothing more to tell him than that."


def _name(who: Any) -> str:
    text = str(who or "").strip()
    return text[3:].strip() if text.startswith("id:") and text[3:].strip() else ""


def _act_words(row: Mapping[str, Any]) -> str:
    """What the body did, as he saw it, with the person it was aimed at."""
    said = [PART_WORDS[p] for p in (row.get("parts") or ()) if p in PART_WORDS]
    if not said:
        said = [RUNG_WORDS.get(row.get("rung"), "moved")]
    who = row.get("who")
    name = _name(who)
    at = f" at {name}" if name else (" at the person here" if isinstance(who, str)
                                     and who.strip() else "")
    said[0] += at
    if len(said) == 1:
        return said[0]
    return ", ".join(said[:-1]) + " and " + said[-1]


def _ago(age: float) -> str:
    minutes = int(max(0.0, age) // 60)
    if minutes < 1:
        return "a moment ago"
    return f"{minutes} min ago"


def _opening(row: Mapping[str, Any], cause: Mapping[str, Any]) -> str:
    kind = str(cause.get("opening") or "")
    frame = OPENING_WORDS.get(kind)
    return frame.format(who=_name(row.get("who")) or "someone") if frame else ""


def reason(row: Mapping[str, Any]) -> str:
    """BRIEF 556: the reason the kept act was made, in plain words, for a
    state in `SLOT_STATES`; "" for any other. NEVER INVENTED: a want quotes
    it, a cause gives its producer's words (`cause_words`) and the opening it
    was made at, and an act with nothing recorded behind it says exactly
    that. Pure."""
    state = row.get("state") or (STATE_WANT if str(row.get("want") or "").strip() else "")
    cause = row.get("cause") if isinstance(row.get("cause"), Mapping) else {}
    if state == STATE_WANT:
        want = " ".join(str(row.get("want") or "").split())
        #: BRIEF 728 (planning's ruling 2): first person, him in the third
        #: (it was "because you have been meaning to say"); `line` words the
        #: whole want line so.
        return f"with a note of my own for him: “{want}”." if want else ""
    if state not in (STATE_CAUSE, STATE_NONE):
        return ""
    kind = str(cause.get("kind") or "")
    words = str(row.get("words") or "").strip() or " ".join(
        str(cause.get("why") or "").split())
    moment = _opening(row, cause)
    if words:
        frame = (MUSIC_REASON if row.get("act_why") == rows.WHY_MUSIC_START
                 else CAUSE_REASONS.get(kind, kind.replace("_", " ") + ": {words}"
                                        if kind else "{words}"))
        text = "because " + frame.format(words=words) + "."
        if moment:
            text += f" It happened just as {moment}."
        return text + " " + NOTHING_MORE
    plain = PLAIN_REASONS.get(kind)
    if plain:
        return f"because {plain}." + (f" It happened just as {moment}." if moment
                                       else "") + " " + NOTHING_MORE
    if moment:
        return f"because {moment}; there was nothing more behind it."
    return IDLE_REASON + "."


def line(row: Mapping[str, Any] | None, *, now: float, window: float | None = None,
         agenda: Mapping[str, Any] | None = None) -> str:
    """BRIEF 556: the one plain line for the turn, or "". Pure.

    Rendered for a DELIVERED wordless act of the robot's own (`SLOT_RUNGS`,
    `SLOT_STATES`) inside the take-up window and not yet taken up, so the
    first turn of his after it carries it and the take-up spends it. A topic
    310 has cooled (`agenda`, the agenda row) is not carried, as 355's line
    was not."""
    if not row or row.get("delivered") is not True or row.get("taken_up"):
        return ""
    topic = str(row.get("topic_key") or "")
    if topic and isinstance(agenda, Mapping):
        from mind import cooling

        if cooling.factor(agenda, topic, now=now) < 1.0:
            return ""
    if row.get("state") == STATE_FIRST:
        return first_line(row, now=now)
    if row.get("rung") not in SLOT_RUNGS:
        return ""
    at = _epoch(row.get("at"))
    span = window_s() if window is None else float(window)
    if at is None or not 0.0 <= now - at <= span:
        return ""
    because = reason(row)
    if not because:
        return ""
    if (row.get("state") or STATE_WANT) == STATE_WANT:
        #: BRIEF 728: a want's line is the robot's own, first person.
        return f"I {_act_words(row)} {_ago(now - at)}, {because} {TRUE_ANSWER_MINE}"
    #: BRIEF 730: the cause line and the line for an act with nothing behind
    #: it are first person too, him in the third (they read "You ...").
    return f"I {_act_words(row)} {_ago(now - at)} {because} {TRUE_ANSWER}"


def first_window_s() -> float:
    """BRIEF 774: how long a check line waits on his answer: the response
    check's own window (`mind.cooling.WINDOW_S`), so the line offered and
    the want held are judged on one span."""
    from mind import cooling

    return float(cooling.WINDOW_S)


#: BRIEF 774 (step 3): the turn's line after a check. It states what was
#: asked and for what; it gives no wording and no rule beyond his answer.
FIRST_LINE = (
    "I asked him {ago} whether he had a moment (“{said}”), because I have a note "
    "of my own for him: “{want}”. If his answer is yes, that is the first thing I "
    "bring up now; if it is no or not now, I leave it for later and say nothing "
    "of it.")


def first_line(row: Mapping[str, Any], *, now: float) -> str:
    """BRIEF 774: a `first` row's line for his reply inside the check's
    window, or "". Pure."""
    at = _epoch(row.get("at"))
    want = " ".join(str(row.get("want") or "").split())
    if at is None or not want or not 0.0 <= now - at <= first_window_s():
        return ""
    said = " ".join(str(row.get("said") or "").split())
    return FIRST_LINE.format(ago=_ago(now - at), said=said, want=want)


def block(store: Any, *, now: float) -> tuple[str, dict[str, Any] | None]:
    """BRIEF 556: the slot's text and what `turn_request` records of it
    (`at`, `state`, `text`), or `("", None)`. Never raises."""
    return block_from(block_reads(store), now=now)


def block_reads(store: Any) -> tuple[dict[str, Any] | None, Any] | None:
    """BRIEF 618: `block`'s store reads, `(row, agenda)` -- the row, and the
    agenda's when the row names a topic -- or None when they raised. No clock:
    the assembler takes them on a worker thread before a turn is built.
    Never raises."""
    try:
        row = read(store)
        held = None
        if row is not None and str(row.get("topic_key") or ""):
            from mind import agenda

            held = agenda.load(store)
        return row, held
    except Exception:  # noqa: BLE001 - a turn is never lost to the line
        log.warning("last_bid: the line could not be read for the turn", exc_info=True)
        return None


def block_from(reads: tuple[dict[str, Any] | None, Any] | None, *, now: float
               ) -> tuple[str, dict[str, Any] | None]:
    """`block` from its reads (`block_reads`). Reads nothing. Never raises."""
    if reads is None:
        return "", None
    row, held = reads
    try:
        if row is None:
            return "", None
        text = line(row, now=now, agenda=held)
        if not text:
            return "", None
        return text, {"at": row.get("ts") or None, "state": row.get("state"),
                      "text": text}
    except Exception:  # noqa: BLE001 - a turn is never lost to the line
        log.warning("last_bid: the line could not be read for the turn", exc_info=True)
        return "", None


class TakeUpWatch:
    """The `turns` view hook that notices a terminal reply. Never raises.

    `RunEngine._finalize` appends the assistant `turns` row at every terminal,
    silence included, and the store fires view hooks after the commit -- the
    same edge `_arm_per_turn_seal` uses, for its stated reason: it is the write
    itself. The hook does one indexed read and hands the run id to the loop,
    so no store write happens inside another write's hook.
    """

    HOOK_NAME = "social-last-bid"

    def __init__(self, store: Any, *, session_id: str) -> None:
        self._store = store
        self._session_id = str(session_id or "")
        self._loop: Any = None
        self.taken_up = 0

    def bind_loop(self, loop: Any) -> None:
        self._loop = loop

    def register(self) -> None:
        self._store.register_view_hook(self.HOOK_NAME, self.hook, tables=("turns",))

    def hook(self, table: str, key: Any = None) -> None:
        if self._loop is None or not self._session_id:
            return
        try:
            found = self._store.query("turns", order="id desc", limit=1)
        except Exception:  # noqa: BLE001 - a store hiccup is not a lost turn
            return
        row = found[0] if found else None
        if not row or row.get("role") != "assistant":
            return
        if str(row.get("session_id") or "") != self._session_id:
            return
        run_id = str(row.get("run_id") or "")
        if not run_id:
            return
        try:
            self._loop.call_soon_threadsafe(self.take_up, run_id)
        except RuntimeError:  # pragma: no cover - the loop closed under us
            return

    def take_up(self, run_id: str) -> bool:
        try:
            done = take_up_run(self._store, run_id, session_id=self._session_id)
        except Exception:  # noqa: BLE001 - never costs the turn
            log.warning("last_bid: take-up failed", exc_info=True)
            return False
        if done:
            self.taken_up += 1
        #: BRIEF 506 (2): the robot's own unprompted line is taken up by his
        #: first turn after it whatever this row holds by then.
        from . import own_line

        own_line.take_up_run(self._store, run_id, session_id=self._session_id)
        return done


__all__ = ["CAUSE_HEALTH_FIELDS", "CAUSE_REASONS", "DEFAULT_WINDOW_S", "HEALTH_FIELDS",
           "IDLE_REASON", "OPENING_WORDS", "PART_WORDS", "SLOT_RUNGS", "SLOT_STATES",
           "FIRST_LINE", "STATE_FIRST", "first_line", "first_window_s",
           "SPOKEN_RUNGS", "TRUE_ANSWER", "block", "cause_words", "line", "reason",
           "STATES", "STATE_ANSWER", "STATE_CAUSE", "STATE_KEY", "STATE_NONE",
           "STATE_WANT", "TakeUpWatch", "WANTLESS_STATES", "WINDOW_ENV", "WORDS_CHARS", "WRITER",
           "cause_health", "health", "read", "record", "state_of", "take_up_run",
           "window_s"]
