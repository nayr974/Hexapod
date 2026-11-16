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
shape. So the rule is the population every other reader of "a turn of his"
already uses (`row_keys.HIS_TURN_SOURCES` on the live session's `role='user'`
rows): the FIRST such turn whose arrival is inside the window takes the want
up, whoever the diarizer said spoke it. The robot's own remark (`source =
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
STATES: tuple[str, ...] = (STATE_WANT, STATE_CAUSE, STATE_NONE, STATE_ANSWER)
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
           said: str = "") -> dict[str, Any] | None:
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
    cause = act.get("cause") if isinstance(act.get("cause"), Mapping) else None
    #: BRIEF 396: NO ACT FROM NOTHING. A cause that is a null observation's
    #: curiosity is never kept; the earlier row stands.
    if not want and _null_cause(store, cause)[0]:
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
    }
    try:
        store.set("state", STATE_KEY, {"json": row}, writer=WRITER)
    except Exception:  # noqa: BLE001 - the line never costs the act
        log.warning("last_bid: the row was not written", exc_info=True)
        return None
    return row


def read(store: Any) -> dict[str, Any] | None:
    try:
        got = store.get("state", STATE_KEY)
    except Exception:  # noqa: BLE001 - an unreadable row is no row
        return None
    value = got.get("json") if isinstance(got, Mapping) else None
    return dict(value) if isinstance(value, Mapping) else None


def take_up_run(store: Any, run_id: str, *, session_id: str,
                window: float | None = None) -> bool:
    """A reply is terminal: if its turn was the first of his inside the window,
    the want is taken up. Returns whether it was. Never raises.

    The turn is found by its run id on the `turns` table and judged by
    `source IN HIS_TURN_SOURCES` on `session_id` -- never by `speaker`, which on
    the live shape is a diarizer tag (`speaker_1`) the bid's `who` cannot equal.
    """
    from .. import row_keys as rk

    row = read(store)
    if not row or row.get("taken_up") or row.get("delivered") is not True:
        return False
    #: BRIEF 367: a want-less line is taken up like a want's -- the first turn of
    #: his inside the window hears it once. A row with no state is a 355 row,
    #: which kept only wants.
    has_line = (str(row.get("want") or "").strip()
                or row.get("state") in (STATE_CAUSE, STATE_NONE, STATE_ANSWER))
    if not has_line or not run_id or not session_id:
        return False
    try:
        found = store.query("turns", where={"run_id": str(run_id),
                                            "role": rk.TURN_ROLE_HIS}, limit=1)
    except Exception:  # noqa: BLE001 - an unreadable turn takes nothing up
        log.warning("last_bid: the reply's turn could not be read", exc_info=True)
        return False
    turn = found[0] if found else None
    if not turn or turn.get("source") not in rk.HIS_TURN_SOURCES:
        return False
    if str(turn.get("session_id") or "") != str(session_id):
        return False
    bid_at = _epoch(row.get("at"))
    turn_at = _epoch(turn.get("ts"))
    span = window_s() if window is None else float(window)
    if bid_at is None or turn_at is None or not bid_at <= turn_at <= bid_at + span:
        return False
    row.update(taken_up=True, taken_up_at=round(turn_at, 3), taken_up_run=str(run_id))
    try:
        store.set("state", STATE_KEY, {"json": row}, writer=WRITER)
    except Exception:  # noqa: BLE001 - a lost stamp shows the line once more
        log.warning("last_bid: the take-up was not written", exc_info=True)
        return False
    #: BRIEF 368: A SPOKEN raise he answered is TAKEN UP on its family -- done
    #: for 14 days unless new work on the topic is named. A raise that was
    #: never spoken (a want-less glance whose window his turn fell inside) is
    #: NOT a take-up: the branch below only clears its line and spends its day.
    if row.get("rung") in SPOKEN_RUNGS and row.get("agenda_id"):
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


__all__ = ["CAUSE_HEALTH_FIELDS", "DEFAULT_WINDOW_S", "HEALTH_FIELDS", "SPOKEN_RUNGS",
           "STATES", "STATE_ANSWER", "STATE_CAUSE", "STATE_KEY", "STATE_NONE",
           "STATE_WANT", "TakeUpWatch", "WANTLESS_STATES", "WINDOW_ENV", "WRITER",
           "cause_health", "health", "read", "record", "state_of", "take_up_run",
           "window_s"]
