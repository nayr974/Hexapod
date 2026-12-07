"""Rest and sleep with its day ribbon, and the mute with its history and countdown.

BRIEF 649 SLICE 5, the plan's gap 7.5
(`docs/tasks/drafts/console-organism-refinement.md`). Two things the console
showed as a yes or a no: whether the robot is resting, and whether its
microphone is muted. One view function per card, each over one or two `state`
rows read by exact key and a few ledger events read through `ledger_views`'
bounded reads (the existing event index; no index and no migration here).

**EVERY NAME BELOW IS ITS WRITER'S, READ AT THE WRITER.** The plan's names
were leads, and four things it said or implied are not how the code has them:

* **`mind.rest_beats` DOES NOT SAY SINCE WHEN.** `mind/residents.py:rest_beats`
  rewrites the row on EVERY run of its ten-second job (`{resting, ts, at}`),
  so its `at` is when the job last LOOKED and never when the robot fell asleep
  or woke. `state.rest` carries no since-when either (`RestScalar.since` is on
  the gate's monotonic clock and is not in `snapshot()`). The wall time of a
  change is the stamp of the `body.rest` row that first shows it, and that is
  what `since_ts` is here.
* **A `body.rest` ROW DOES NOT CARRY WHAT CAUSED A CHANGE.** Its `reason` is
  why the ROW was written (`rest_watch.ROW_CADENCE`, `ROW_RESTING`,
  `ROW_QUIET`, `ROW_DEPTH`), and a brain that restarts mid-doze writes a
  `resting` row at boot with no change behind it. So a change is read from
  two consecutive rows disagreeing, never from `reason`. The CAUSE of a change
  of `resting` is on two other rows: `state.rest`'s `cause` (the last change
  only) and the rest beat, a `memory` moment whose text is the code's own
  `DOZE_TEXT` or `WAKE_TEXT` with the cause in brackets
  (`residents.rest_beats`). A beat is matched to the change it stands beside
  in time; a change with no beat near it has no cause here and says so.
* **THE MUTE HAS FIVE WRITERS OF HISTORY, NOT THREE.** The plan lists the
  three `body.mute_*` events. The console's own mute and unmute are
  `console` rows (`event: robot_action`, `action: mute|unmute`), and two
  knocks on the head is a `body.gesture` row carrying what the mute became.
  `state.mute` is the bare boolean and its `updated_at` is when it was set.
* **THE COUNTDOWN IS STORED NOWHERE AND IS NOT RE-DERIVED HERE.** The release
  is `mind_loop/presence.py:due_leave`'s decision, read from rows on the
  mind's ordinary tick. This module ASKS THAT FUNCTION, with no minimum age,
  whether a wait is running (the mute on, his last leave stamped at or after
  the mute was set, no return of his since) and reads how long he has been
  gone off its answer; the release is `MUTE_LEAVE_COOLDOWN_S` after his
  leave. The one line of arithmetic here is that subtraction.

Read-only. A SUMMARY CARD draws states, counts, labels and ages from these
answers. A `sentence` is built from a row's closed words and numbers only.
"""

from __future__ import annotations

import datetime as _dt
import logging
from collections.abc import Mapping, Sequence
from typing import Any

from . import ledger_views
from .domain_views import _epoch, _payload, scan_cap
from .social_views import (
    DAYS_DEFAULT,
    ROWS_DEFAULT,
    _age,
    _events,
    _label,
    _now,
    _num,
    _stamp,
    _states,
)

log = logging.getLogger(__name__)

# ---- the names, each held equal to its writer's by test ---------------------
#: `tests/contract/test_console_rest.py` holds every string below equal to the
#: constant of the module that writes it.

#: `turn/gates.py:REST_STATE_KEY`: the rest gate's own row (`RestScalar.snapshot`).
REST_STATE = "rest"
#: `mind/residents.py:REST_STATE`: the rest-beat job's own row (`{resting, ts, at}`).
BEATS_STATE = "mind.rest_beats"
#: `body/rest_watch.py:LEDGER_SOURCE` and `row_keys.BODY_REST_EVENT`.
REST_SOURCE = "gateway"
REST_EVENT = "body.rest"
#: The rest beat: `mind/residents.py:MEMORY_SOURCE`, `MOMENT_EVENT`, and the
#: `source` field `rest_beats` hands `admit_moment`.
BEAT_SOURCE = "memory"
BEAT_EVENT = "mark_moment"
BEAT_MARK = "rest"

#: The three states a stretch of the day is in, and the fourth for a stretch
#: the rows do not cover (the brain was not running, or its rest watcher has
#: no ledger). `resting` is a row from before brief 637, which cannot tell a
#: doze from the night's sleep.
AWAKE, DOZING, ASLEEP, RESTING, UNREAD = "awake", "dozing", "asleep", "resting", "unread"
DOWN = (DOZING, ASLEEP, RESTING)

#: `body/mute.py:MUTE_STATE_KEY`.
MUTE_STATE = "mute"
#: `body/telemetry.py:LEDGER_SOURCE`, and `row_keys.BODY_MUTE_RELEASED_EVENT`,
#: `BODY_MUTE_BY_VOICE_EVENT`, `BODY_MUTE_TAKEN_BACK_EVENT`, `BODY_GESTURE_EVENT`.
MUTE_SOURCE = "gateway"
RELEASED_EVENT = "body.mute_released"
BY_VOICE_EVENT = "body.mute_by_voice"
TAKEN_BACK_EVENT = "body.mute_taken_back"
GESTURE_EVENT = "body.gesture"
MUTE_EVENTS = (RELEASED_EVENT, BY_VOICE_EVENT, TAKEN_BACK_EVENT, GESTURE_EVENT)
MUTE_COUNTED = (RELEASED_EVENT, BY_VOICE_EVENT, TAKEN_BACK_EVENT)
#: `console/api.py:LEDGER_SOURCE`, the event `_robot_action` hands `api.ledger`
#: and the two `action` words `MuteSwitch.set` writes on the line.
CONSOLE_SOURCE = "console"
CONSOLE_EVENT = "robot_action"
MUTE_ACTIONS = ("mute", "unmute")
#: `body/mute.py:SOURCE_CONSOLE`, `SOURCE_GESTURE`, `SOURCE_VOICE`, `SOURCE_LEAVE`.
BY_CONSOLE, BY_GESTURE, BY_VOICE, BY_LEAVE = "console", "gesture", "voice", "leave"
#: The job whose tick takes the mute off (`mind_loop/loop.py:RESIDENTS_JOB`,
#: `tick_residents` calls `_leave_release` first).
RELEASE_JOB = "mind_residents"

# ---- the bounds --------------------------------------------------------------

#: The day ribbon's width. Not a parameter: the card is "the last 24 hours".
RIBBON_HOURS = 24
#: The newest `body.rest` rows read for it. A day is 288 cadence rows
#: (`rest_watch.W_ROW_PERIOD_S`), a row a change, and one per 0.05 of depth on
#: the way down; past this many in a day the ribbon starts late and says so.
RIBBON_ROWS = 2000
#: The newest moments looked through for rest beats. A beat is one moment a
#: change; the rest of the moments are the robot's own and his.
BEAT_SCAN = 400
#: How far in time a beat may stand from the row that shows its change. The
#: watcher writes the row within `rest_watch.WATCH_PERIOD_S` (20 s) of the
#: change and the beat's job looks every ten seconds; the rest is slack.
BEAT_MATCH_S = 90.0
#: The need's points served, newest kept: the cadence rows of a day.
NEED_POINTS = 320
#: The newest `robot_action` rows of the console looked through for mutes. The
#: volume and the beeps share the event, and a dragged volume is many rows.
CONSOLE_SCAN = 400
#: The newest `body.gesture` rows looked through for the taps that FIRED: a
#: tap the warm-up or the cooldown suppressed is a row too, and moved nothing.
GESTURE_SCAN = 200
#: How far a history row's stamp may stand from `state.mute`'s `updated_at`
#: and still be called the write that set it (`MuteSwitch.set` writes the row,
#: then the frame, then the ledger line; the gesture's row follows its toggle).
SET_MATCH_S = 10.0


# ---- Feel: rest and sleep ----------------------------------------------------

#: What caused a change, as a person says it. The keys are the rest gate's own
#: words (`gates.REST_CAUSE_DECAY`, `REST_CAUSE_RESTED`, the reasons its wakes
#: and stirs are called with, the `rest` tool's two variants). A word not here
#: is printed as it is.
REST_WORDS = {
    "decay": "its wakefulness ran down in the quiet",
    "rested": "the sleep need was spent, so it surfaced by itself",
    "name": "it heard its name",
    "voice": "a line it took as a turn",
    "web": "a typed message",
    "presence": "someone arrived",
    "timer": "a timer came due",
    "spoke": "it had just spoken",
    "speech": "speech it did not take stirred it",
    "overheard": "a line it overheard stirred it",
    "self-doze:doze": "it chose to doze (the rest tool)",
    "self-doze:drowsy": "it chose to get drowsy (the rest tool)",
    "boot": "the brain started",
}


def state_of(body: Mapping[str, Any]) -> str | None:
    """Awake, dozing or asleep, from one `state.rest` or `body.rest` payload.

    `resting` is the gate's one boolean; a doze against the night's sleep is
    the gate's own `deep` (`overview_views._rest_deep`: `sleep` at or past
    `gates.REST_DEEP_AT`), never a threshold of this module's. None: the
    payload carries no `resting`.
    """
    from .overview_views import _rest_deep

    resting = body.get("resting")
    if not isinstance(resting, bool):
        return None
    if not resting:
        return AWAKE
    deep = _rest_deep(body)
    return RESTING if deep is None else ASLEEP if deep else DOZING


def beat_of(body: Mapping[str, Any]) -> tuple[bool, str | None] | None:
    """`(resting became, the cause)` for a rest beat's moment, or None for any
    other moment. The text is `residents.DOZE_TEXT` or `WAKE_TEXT`, alone or
    followed by the cause in brackets, exactly as `rest_beats` builds it."""
    from mind import residents

    if body.get("source") != BEAT_MARK:
        return None
    text = body.get("moment")
    if not isinstance(text, str):
        return None
    for prose, resting in ((residents.DOZE_TEXT, True), (residents.WAKE_TEXT, False)):
        if text == prose:
            return resting, None
        if text.startswith(prose + " (") and text.endswith(")"):
            return resting, _label(text[len(prose) + 2:-1])
    return None


def rest_sentence(frm: str | None, to: str, cause: str | None, lasted_s: float | None) -> str:
    """One change of state as a sentence, from closed words and a duration."""
    if to == AWAKE:
        text = {DOZING: "Woke from a doze", ASLEEP: "Woke from sleep"}.get(frm or "", "Woke")
    elif frm in (None, AWAKE, UNREAD):
        text = {DOZING: "Fell into a doze", ASLEEP: "Fell asleep"}.get(to, "Began to rest")
    else:
        text = {ASLEEP: "Sank from a doze into sleep",
                DOZING: "Rose from sleep to a doze"}.get(to, "Went on resting")
    if lasted_s is not None and frm not in (None, UNREAD):
        text += f" after {_lasted(lasted_s)} {frm}"
    if cause:
        text += f": {REST_WORDS.get(cause, cause)}"
    return text


def _lasted(seconds: float) -> str:
    if seconds < 90:
        return f"{seconds:.0f} s"
    if seconds < 5400:
        return f"{seconds / 60:.0f} min"
    return f"{seconds / 3600:.1f} h"


def stretches(rows: Sequence[Mapping[str, Any]], *, start: float, now: float,
              gap_s: float) -> list[dict[str, Any]]:
    """The window `[start, now]` as contiguous stretches of one state each.

    `rows` are `body.rest` rows, any order. A stretch runs from the row that
    first shows its state to the row that first shows another; a silence
    between two rows longer than `gap_s` is a stretch of `unread`, because
    nothing says what the robot was then. The row just before `start`, if it
    was read, says what the window opened in. Each stretch carries the id of
    the row that opened it, so a cause can be put beside it.
    """
    points: list[tuple[float, str, Any]] = []
    for row in rows:
        at = _epoch(row.get("ts"))
        state = state_of(_payload(row))
        if at is not None and state is not None and at <= now:
            points.append((at, state, row.get("id")))
    points.sort(key=lambda point: point[0])
    #: The newest row before the window, kept as its opening state.
    before = [point for point in points if point[0] < start]
    inside = [point for point in points if point[0] >= start]
    if before and (not inside or inside[0][0] - before[-1][0] <= gap_s) \
            and start - before[-1][0] <= gap_s:
        inside.insert(0, (start, before[-1][1], before[-1][2]))
    out: list[dict[str, Any]] = []

    def close(state: str, frm: float, to: float, row_id: Any, *, opened: bool) -> None:
        if to > frm:
            out.append({"state": state, "from": frm, "to": to, "row_id": row_id,
                        #: False for a stretch the window cut the start off.
                        "opened": opened})

    if not inside:
        return out
    if inside[0][0] > start:
        close(UNREAD, start, inside[0][0], None, opened=False)
    begun, state, row_id = inside[0]
    opened = inside[0][0] > start
    last = begun
    for at, new, new_id in inside[1:]:
        if at - last > gap_s:
            close(state, begun, last, row_id, opened=opened)
            close(UNREAD, last, at, None, opened=True)
            begun, state, row_id, opened = at, new, new_id, True
        elif new != state:
            close(state, begun, at, row_id, opened=opened)
            begun, state, row_id, opened = at, new, new_id, True
        last = at
    if now - last > gap_s:
        close(state, begun, last, row_id, opened=opened)
        close(UNREAD, last, now, None, opened=True)
    else:
        close(state, begun, now, row_id, opened=opened)
        out[-1]["open"] = True
    return out


def _beats(store: Any, start: float,
           absent: dict[str, str]) -> tuple[list[dict[str, Any]], dict[str, object]]:
    """The rest beats since `start`, oldest first, and the bound they were
    found under: the newest `BEAT_SCAN` moments, the beats picked out."""
    rows = _events(store, (BEAT_EVENT,), BEAT_SCAN, absent, "beats", source=BEAT_SOURCE)
    scan = scan_cap("BEAT_SCAN", BEAT_SCAN, len(rows or ()))
    found = []
    for row in rows or ():
        at = _epoch(row.get("ts"))
        got = beat_of(_payload(row))
        if got is None or at is None or at < start - BEAT_MATCH_S:
            continue
        found.append({"at": at, "resting": got[0], "cause": got[1]})
    found.sort(key=lambda beat: beat["at"])
    #: The scan was full and its oldest moment is still inside the window: a
    #: beat older than that was not reached.
    if rows and scan["capped"]:
        oldest = _epoch(rows[-1].get("ts"))
        scan["capped"] = oldest is not None and oldest > start
    return found, scan


def _cause_for(change_at: float, resting: bool, beats: Sequence[Mapping[str, Any]]) -> str | None:
    """The cause on the beat nearest `change_at` that went the same way."""
    near = [beat for beat in beats if beat["resting"] is resting
            and abs(beat["at"] - change_at) <= BEAT_MATCH_S]
    if not near:
        return None
    return min(near, key=lambda beat: abs(beat["at"] - change_at))["cause"]


def rest(store: Any, *, limit: int = ROWS_DEFAULT, days: int = DAYS_DEFAULT,
         now: float | None = None) -> dict[str, Any]:
    """Awake, dozing or asleep now and since when; the last day as one ribbon
    of stretches, each change with what caused it; the sleep need over the
    day. The plan's 7.5. (`days` is taken and unused: the ribbon is a day.)"""
    from ..body import rest_watch

    now = _now(now)
    start = now - RIBBON_HOURS * 3600.0
    #: Two cadence rows missed and a tick: nothing wrote, so nothing is known.
    gap_s = 2 * rest_watch.W_ROW_PERIOD_S + rest_watch.WATCH_PERIOD_S
    absent: dict[str, str] = {}
    states = _states(store, (REST_STATE, BEATS_STATE), absent)

    rows = _events(store, (REST_EVENT,), RIBBON_ROWS, absent, "ribbon", source=REST_SOURCE)
    scan = scan_cap("RIBBON_ROWS", RIBBON_ROWS, len(rows or ()))
    if rows and scan["capped"]:
        oldest = _epoch(rows[-1].get("ts"))
        scan["capped"] = oldest is not None and oldest > start
        if scan["capped"]:
            absent["ribbon.scan"] = (
                f"more than {RIBBON_ROWS} `body.rest` rows were written in the last "
                f"{RIBBON_HOURS} hours: the ribbon starts at the oldest of those read")
    beats, beat_scan = _beats(store, start, absent)

    row = states.get(REST_STATE)
    body = _payload(row) if row else {}
    state_now = state_of(body) if row else None
    if not row:
        absent["now"] = absent.get("_table.state", (
            "state rest has no row yet: the rest gate has not saved its state in "
            "this store"))

    cuts = stretches(rows or (), start=start, now=now, gap_s=gap_s)
    if rows is not None and not cuts:
        absent["ribbon"] = (
            f"no `body.rest` row in the last {RIBBON_HOURS} hours: the rest watcher "
            "writes one every five minutes while the brain runs")
    ribbon: list[dict[str, Any]] = []
    changes: list[dict[str, Any]] = []
    previous: dict[str, Any] | None = None
    for cut in cuts:
        state = cut["state"]
        cause: str | None = None
        cause_from: str | None = None
        flipped = (previous is not None and previous["state"] != UNREAD and state != UNREAD
                   and (previous["state"] in DOWN) != (state in DOWN))
        if flipped:
            cause = _cause_for(cut["from"], state in DOWN, beats)
            cause_from = "rest beat" if cause else None
            #: The newest change's cause is also on the rest gate's own row.
            if cause is None and cut.get("open") and _label(body.get("cause")):
                cause, cause_from = _label(body.get("cause")), "state.rest"
        entry = {
            "state": state, "from_ts": _stamp(cut["from"]), "to_ts": _stamp(cut["to"]),
            "s": round(cut["to"] - cut["from"], 1), "open": bool(cut.get("open")),
            #: False where the window cut the stretch's start off.
            "opened": cut["opened"], "cause": cause, "cause_from": cause_from,
        }
        ribbon.append(entry)
        if previous is not None and cut["opened"] and UNREAD not in (state, previous["state"]):
            changes.append({
                "ts": entry["from_ts"], "from": previous["state"], "to": state,
                "cause": cause, "cause_from": cause_from,
                "after_s": previous["s"] if previous["opened"] else None,
                "sentence": rest_sentence(previous["state"], state, cause,
                                          previous["s"] if previous["opened"] else None),
            })
        previous = entry
    changes.reverse()

    #: SINCE WHEN: the start of the stretch the ribbon ends in, when the row
    #: that opened it was read and it agrees with the rest gate's own row.
    since: dict[str, Any] = {"ts": None, "age_s": None, "at_least": None}
    last = ribbon[-1] if ribbon else None
    if last and last["open"] and last["opened"] and last["state"] == state_now:
        since = {"ts": last["from_ts"], "age_s": _age(last["from_ts"], now),
                 #: True where the stretch opens on a silence and not on a
                 #: change: it has been in this state AT LEAST that long.
                 "at_least": len(ribbon) > 1 and ribbon[-2]["state"] == UNREAD}
    elif row:
        absent["now.since_ts"] = (
            f"the state it is in began before the {RIBBON_HOURS} hours read, or no "
            "`body.rest` row shows the change (`state.rest` holds no since-when, and "
            "`mind.rest_beats` is rewritten every ten seconds)")

    totals = dict.fromkeys((AWAKE, DOZING, ASLEEP, RESTING, UNREAD), 0.0)
    for entry in ribbon:
        totals[entry["state"]] += entry["s"]
    need = []
    for found in reversed(rows or ()):
        at = _epoch(found.get("ts"))
        payload = _payload(found)
        if at is None or at < start or _num(payload.get("need")) is None:
            continue
        #: The cadence rows and the changes: a point every five minutes.
        if payload.get("reason") in (rest_watch.ROW_CADENCE, rest_watch.ROW_RESTING):
            need.append({"ts": found.get("ts"), "v": _num(payload.get("need"))})
    beat_row = states.get(BEATS_STATE)
    if not beat_row:
        absent["beats"] = absent.get("_table.state", (
            "state mind.rest_beats has no row yet: the rest-beat job has not run in "
            "this store (BRAIN_MIND_REST_BEATS), so no change here names its cause "
            "but the newest"))
    return {
        "ts": _stamp(now),
        "now": None if not row else {
            "state": state_now,
            "resting": body.get("resting") if isinstance(body.get("resting"), bool) else None,
            "depth": _num(body.get("depth")), "sleep": _num(body.get("sleep")),
            "need": _num(body.get("need")), "w": _num(body.get("w")),
            "quiet": body.get("quiet") if isinstance(body.get("quiet"), bool) else None,
            #: What caused the last change of `resting` (the gate's word).
            "cause": _label(body.get("cause")),
            "cause_words": REST_WORDS.get(str(body.get("cause") or "")),
            #: The gate's last reset: `boot` after every restart until a wake.
            "last_reset": _label(body.get("reason")),
            "row_age_s": _age(body.get("ts") or row.get("updated_at"), now),
            "since_ts": since["ts"], "since_age_s": since["age_s"],
            "since_at_least": since["at_least"],
        },
        "beats": None if not beat_row else {
            #: When the job last LOOKED, which is all its row says.
            "looked_age_s": _age(_payload(beat_row).get("at"), now),
            "found": len(beats), "scan": beat_scan, "match_s": BEAT_MATCH_S,
        },
        "ribbon": {
            "hours": RIBBON_HOURS, "from_ts": _stamp(start), "to_ts": _stamp(now),
            "stretches": ribbon, "rows": len(rows or ()), "scan": scan, "gap_s": gap_s,
            "totals_s": {name: round(value, 1) for name, value in totals.items()},
        },
        "changes": changes[:limit],
        "changes_n": len(changes),
        "need": {"points": need[-NEED_POINTS:], "unit": "ratio_0_1"},
        "limit": limit,
        "absent": absent,
    }


# ---- Act: the mute -------------------------------------------------------------

#: How the acknowledgement of a "mute yourself" ended (`row_keys`' note on
#: `BODY_MUTE_TAKEN_BACK_EVENT`: `heard`, `cut`, `failed`, `unspoken`, `owed`).
ACK_WORDS = {
    "heard": "its acknowledgement was heard out",
    "cut": "its acknowledgement was cut off",
    "failed": "its acknowledgement failed to play",
    "unspoken": "it made no acknowledgement",
    "owed": "its acknowledgement had not played yet",
}
#: Who set the mute, as the page says it (`body/mute.py:MUTE_SOURCES`).
BY_WORDS = {
    BY_CONSOLE: "the console", BY_GESTURE: "two knocks on its head",
    BY_VOICE: "his voice (“mute yourself”)", BY_LEAVE: "his leaving",
}


def mute_entry(row: Mapping[str, Any]) -> dict[str, Any] | None:
    """One history row shaped: who, what the mute became, and a sentence built
    from the row's closed words. None for a row that is not about the mute (a
    volume or beeps `robot_action`, a double tap that was suppressed)."""
    body = _payload(row)
    event = body.get("event")
    cause = body.get("cause") if isinstance(body.get("cause"), Mapping) else {}
    muted = body.get("muted") if isinstance(body.get("muted"), bool) else None
    clients = body.get("clients") if isinstance(body.get("clients"), int) else None
    unheard = "; no body was connected to take it" if clients == 0 else ""
    extra: dict[str, Any] = {}
    if event == CONSOLE_EVENT:
        if body.get("action") not in MUTE_ACTIONS or muted is None:
            return None
        by, action = BY_CONSOLE, str(body.get("action"))
        sentence = ("Muted" if muted else "Unmuted") + " from the console" + unheard
    elif event == GESTURE_EVENT:
        if body.get("fired") is not True:
            return None
        by, action = BY_GESTURE, "toggle"
        sentence = ("Two knocks on its head: the mute did not move (the switch refused)"
                    if muted is None else
                    ("Muted" if muted else "Unmuted") + " by two knocks on its head")
    elif event == BY_VOICE_EVENT:
        by, action = BY_VOICE, "mute"
        ack = _label(cause.get("ack"))
        sentence = "Muted by voice: he said to mute itself" + (
            f" ({ACK_WORDS.get(ack, ack)})" if ack else "") + unheard
        extra = {"ack": ack, "ack_end": _label(cause.get("ack_end")),
                 "run_id": _label(cause.get("run_id"), 64),
                 #: BRIEF 882: which route asked -- `phrase` or `tool`.
                 "route": _label(cause.get("route"))}
    elif event == RELEASED_EVENT:
        by, action = BY_LEAVE, "unmute"
        gone = _num(cause.get("gone_s"))
        sentence = "Unmuted by his leaving" + (
            f": he had been out of view {_lasted(gone)}" if gone is not None else "") + unheard
        extra = {"gone_s": gone, "leave_row": cause.get("row_id")
                 if isinstance(cause.get("row_id"), int) else None,
                 "who": _label(cause.get("key"))}
    elif event == TAKEN_BACK_EVENT:
        by, action = BY_VOICE, "taken_back"
        ack = _label(cause.get("ack"))
        sentence = "A “mute yourself” was taken back by what he said next" + (
            f" ({ACK_WORDS.get(ack, ack)})" if ack else "") + (
            "" if muted is None else "; the mute stayed " + ("on" if muted else "off"))
        extra = {"ack": ack}
    else:
        return None
    return {"id": row.get("id"), "ts": row.get("ts"), "event": event, "by": by,
            "action": action, "muted": muted,
            #: Whether this row is one that SET the mute (a taking back sets
            #: nothing, and a tap the switch refused moved nothing).
            "set": action != "taken_back" and muted is not None,
            "clients": clients, "sentence": sentence, **extra}


def release(store: Any, now: float) -> dict[str, Any] | None:
    """The wait that is running, or None when none is.

    THE DERIVATION IS `presence.due_leave`'s. It is asked with no minimum age
    (`after_s=0`), so its answer is "the mute is on, his last leave is stamped
    at or after the mute was set, and no return of his has been written
    since", with how long he has been gone; the release falls
    `MUTE_LEAVE_COOLDOWN_S` after that leave, which is the age the mind's own
    tick asks the same function for.
    """
    from ..body.mute import MUTE_LEAVE_COOLDOWN_S
    from ..mind_loop import presence

    due = presence.due_leave(store, now=now, after_s=0.0)
    if due is None:
        return None
    leave, gone_s = due
    after_s = float(MUTE_LEAVE_COOLDOWN_S)
    left_s = after_s - float(gone_s)
    return {
        "leave_ts": _stamp(float(leave.at)), "leave_row": int(leave.row_id),
        "who": _label((leave.payload or {}).get("key")),
        "gone_s": round(float(gone_s), 1), "after_s": after_s,
        #: Never negative: past the wait it is due, and comes off at the
        #: mind's next tick (`RELEASE_JOB`).
        "left_s": round(max(0.0, left_s), 1), "due": left_s <= 0.0,
        "release_ts": _stamp(float(leave.at) + after_s),
        "released_by": RELEASE_JOB,
    }


def mute(store: Any, *, limit: int = ROWS_DEFAULT, days: int = DAYS_DEFAULT,
         now: float | None = None) -> dict[str, Any]:
    """Muted or not, who set it and since when, the countdown to its release
    when one is running, and each mute and release as a sentence. The plan's
    7.5."""
    from ..body.mute import MUTE_LEAVE_COOLDOWN_S, muted_from_row

    now = _now(now)
    absent: dict[str, str] = {}
    row = _states(store, (MUTE_STATE,), absent).get(MUTE_STATE)
    #: The mute's json is the bare boolean: the writer's own reader.
    muted = muted_from_row(row) if row else None
    set_at = _epoch(row.get("updated_at") or row.get("ts")) if row else None
    if row is None:
        absent["muted"] = absent.get("_table.state", (
            "state mute has no row yet: nothing has set the mute in this store, "
            "which the robot reads as hearing"))

    history: list[dict[str, Any]] | None = None
    #: Three reads, because two of the five kinds of row share their event
    #: with rows that are not about the mute: each is looked through under
    #: its own scan, so a page of `limit` is never short for their company.
    body_rows = _events(store, MUTE_COUNTED, limit, absent, "history", source=MUTE_SOURCE)
    tap_rows = _events(store, (GESTURE_EVENT,), GESTURE_SCAN, absent, "history.gesture",
                       source=MUTE_SOURCE)
    console_rows = _events(store, (CONSOLE_EVENT,), CONSOLE_SCAN, absent, "history.console",
                           source=CONSOLE_SOURCE)
    scan = scan_cap("CONSOLE_SCAN", CONSOLE_SCAN, len(console_rows or ()))
    tap_scan = scan_cap("GESTURE_SCAN", GESTURE_SCAN, len(tap_rows or ()))
    if not (body_rows is None and tap_rows is None and console_rows is None):
        shaped = [mute_entry(found)
                  for found in (*(body_rows or ()), *(tap_rows or ()), *(console_rows or ()))]
        #: One table, one id sequence: newest first across both sources.
        history = sorted((entry for entry in shaped if entry is not None),
                         key=lambda entry: int(entry["id"] or 0), reverse=True)

    #: WHO SET IT: the newest row that set the mute to what it is now, when
    #: that row stands beside the state row's own last write.
    set_by: dict[str, Any] | None = None
    if muted is not None and history:
        for entry in history:
            if not entry["set"] or entry["muted"] is not muted:
                continue
            at = _epoch(entry["ts"])
            if set_at is None or (at is not None and abs(at - set_at) <= SET_MATCH_S):
                set_by = {"by": entry["by"], "words": BY_WORDS.get(entry["by"]),
                          "ts": entry["ts"], "event": entry["event"], "id": entry["id"]}
            break
    if muted is not None and set_by is None:
        absent["set_by"] = (
            "no history row stands beside the mute's last write: it was set before "
            "the rows read here, or by a writer that leaves no row")

    running: dict[str, Any] | None = None
    try:
        running = release(store, now)
    except Exception:  # noqa: BLE001 - the countdown failing leaves the rest
        log.warning("console: the mute's release could not be read", exc_info=True)
        absent["release"] = "the release could not be read"
    else:
        if running is None:
            absent["release"] = (
                "the mute is off, so there is nothing to release" if muted is False
                else "state mute has no row yet" if muted is None
                else "no countdown is running: he has not left since the mute was "
                     "set, or he has come back since he last left (the mute comes "
                     f"off after {MUTE_LEAVE_COOLDOWN_S:g} s out of view without a break)")
    counts = ledger_views.counts(store, MUTE_SOURCE, MUTE_COUNTED, days, now=now)
    today = _dt.datetime.fromtimestamp(now, _dt.UTC).date().isoformat()
    mine = [entry for entry in (history or []) if str(entry["ts"] or "")[:10] == today]
    return {
        "ts": _stamp(now),
        "muted": muted,
        "since_ts": _stamp(set_at) if set_at is not None else None,
        "since_age_s": None if set_at is None else round(max(0.0, now - set_at), 1),
        "set_by": set_by,
        "release": running,
        "cooldown_s": float(MUTE_LEAVE_COOLDOWN_S),
        "summary": {
            #: Among the rows read (the page's `limit`, the console's scan).
            "mutes_today": None if history is None else sum(
                1 for entry in mine if entry["set"] and entry["muted"] is True),
            "unmutes_today": None if history is None else sum(
                1 for entry in mine if entry["set"] and entry["muted"] is False),
            "last_change_age_s": _age(history[0]["ts"], now) if history else None,
        },
        "history": None if history is None else history[:limit],
        "scan": {"console": scan, "gesture": tap_scan},
        "counts": counts,
        "limit": limit,
        "absent": absent,
    }


__all__ = [
    "ACK_WORDS", "ASLEEP", "AWAKE", "BEATS_STATE", "BEAT_EVENT", "BEAT_MARK", "BEAT_MATCH_S",
    "BEAT_SCAN", "BEAT_SOURCE", "BY_CONSOLE", "BY_GESTURE", "BY_LEAVE", "BY_VOICE",
    "BY_VOICE_EVENT", "BY_WORDS", "CONSOLE_EVENT", "CONSOLE_SCAN", "CONSOLE_SOURCE", "DOZING",
    "GESTURE_EVENT", "GESTURE_SCAN", "MUTE_ACTIONS", "MUTE_COUNTED", "MUTE_EVENTS", "MUTE_SOURCE",
    "MUTE_STATE", "NEED_POINTS", "RELEASED_EVENT", "RELEASE_JOB", "REST_EVENT",
    "REST_SOURCE", "REST_STATE", "REST_WORDS", "RESTING", "RIBBON_HOURS", "RIBBON_ROWS",
    "SET_MATCH_S", "TAKEN_BACK_EVENT", "UNREAD", "beat_of", "mute", "mute_entry", "release",
    "rest", "rest_sentence", "state_of", "stretches",
]
