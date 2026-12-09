"""BRIEF 898 (decision 380): speech not addressed to the robot weighs on its
speaking first.

His words (380): "the robot overheard a bunch of stuff this morning, which is
fine, but then it asked a question without asking if I was busy - does it
make a judgement on overheard talk to see if I'm interruptable?" Until this,
speech ruled overheard counted for nothing once it was ruled.

ONE READING, TWO USES, and neither is a rule:

(a) `damper`: a weight on the social gate's drive for a spoken line the robot
    STARTS (`Gate._dampers`, named `overheard` in `damper_why`), beside the
    his-turn damper. How much talk there was lately, each utterance's seconds
    decayed by its age with the half-life `social.overheard_half_life_s`
    (`weighted_seconds`), saturating at `W_OVERHEARD`. Pressure still
    outweighs it: it is subtracted from the drive like every other damper,
    and a want that has waited long enough clears it.
(b) `ground`: when talk in the room is recent, one more line of the busy
    frame beside the camera's (`perform.busy_ground`), as counts only: seconds
    of speech in the last minutes and the age of the last. L4 may answer
    `FIRST:` with the short check, `INSTEAD:` or `STAY_SILENT`, or go ahead.

No timer forbids, no count triggers, no quota. Talk heard BEFORE his newest
arrival is not counted by either (his arrival greeting is not weighed by talk
heard before he came into view). Every voice counts alike: the speaker label
is never read, so two people's talk and one person's weigh the same.

The seconds of an utterance are the gateway's own `turn_marks` row for it
(`reason = final`: `turn_started_utc` to `speech_end_key`), the newest whose
end is at or before the turn and inside `MARK_LAG_MAX_S`; without one, its
words at `WORDS_PER_S`; without words, `UTTERANCE_S`.
"""

from __future__ import annotations

import logging
import math
from bisect import bisect_right
from collections.abc import Mapping, Sequence
from typing import Any

log = logging.getLogger(__name__)

#: THE CONSOLE SETTING. Read from the store at each gate tick and each line it
#: starts, so a write is live with no applier.
#:
#: **WHY 60 s, FROM THE 7-DAY ROWS** (12-01 16:29Z to 12-08 16:30Z, 4,201
#: overheard turns, `bench/898/replay_overheard.py`): 95% of the gaps between
#: one overheard utterance and the next are 63 s or less (median 5 s, 90th
#: percentile 25 s). So with 60 s a conversation still going keeps its weight
#: (the next utterance comes before half of it has gone), and once the room
#: has stopped for five minutes 1/32 of it is left; an hour-old talk is
#: nothing. The replay's bar fixed the upper side: at 90 s two lines spoken
#: more than 120 s after any room talk (of the 86) would have been held,
#: at 60 s none is.
OVERHEARD_HALF_LIFE_KNOB = "social.overheard_half_life_s"
OVERHEARD_HALF_LIFE_S = 60.0
OVERHEARD_HALF_LIFE_MIN_S = 10.0
OVERHEARD_HALF_LIFE_MAX_S = 900.0
OVERHEARD_HALF_LIFE_DESCRIPTION = (
    "Seconds over which talk it overheard (speech not said to it) halves as a "
    "weight against its speaking first, and over which the busy frame counts "
    "that talk as recent. A weight, never a refusal: a want that has waited "
    "long enough still speaks. Read at the next gate tick.")

#: THE WEIGHT AT FULL SATURATION, and the decayed seconds of talk at which it
#: is 63% (`1 - 1/e`) of that. 12 is under `W_HIS_TURN` (22: he spoke to IT)
#: and over the unmute's 10: talk in the room is weaker evidence that he is
#: busy than his own turn to the robot. Ten minutes of steady talk (about 55
#: decayed seconds at 60 s) weighs about 7: a remark worth 9 with nothing
#: banked is held, the same remark with 10 of pressure banked goes.
W_OVERHEARD = 12.0
OVERHEARD_SCALE_S = 60.0

#: Utterances older than this many half-lives are not read at all (1/1024).
LOOKBACK_HALF_LIVES = 10.0
#: The busy ground's "last minutes": this many half-lives (5 min at 60 s).
GROUND_HALF_LIVES = 5.0

#: The seconds of an utterance with no usable mark: the 7-day median of the
#: marks' spans (1.41 s), and a speaking rate for one with words.
UTTERANCE_S = 1.5
WORDS_PER_S = 2.5
#: A mark is the turn's when its end is at or before the turn's row and this
#: close (95% of the week's turns are 9.4 s or less after their mark).
MARK_LAG_MAX_S = 30.0
#: A span outside (0, SPAN_MAX_S] is not a reading of one utterance.
SPAN_MAX_S = 60.0

#: The blame `Gate._dampers` writes in `damper_why`.
DAMPER_WHY = "overheard"
#: The turns source and the gateway's rows, as their writers spell them.
OVERHEARD_SOURCE = "overheard"
MARKS_SOURCE = "gateway"
MARKS_EVENT = "turn_marks"
MARKS_FINAL = "final"
#: Bounds on the two reads (the week's densest ten minutes held ~200 turns).
TURNS_LIMIT = 600
MARKS_LIMIT = 1200


def half_life_s(store: Any) -> float:
    """The setting now, from its `knobs` row inside its bounds; the default
    with no store, no row or an unreadable one. Never raises."""
    if store is None:
        return OVERHEARD_HALF_LIFE_S
    try:
        row = store.get("knobs", OVERHEARD_HALF_LIFE_KNOB)
        value = row.get("value") if isinstance(row, Mapping) else None
        if value is None:
            return OVERHEARD_HALF_LIFE_S
        number = float(value)
        if not math.isfinite(number):
            return OVERHEARD_HALF_LIFE_S
        return min(OVERHEARD_HALF_LIFE_MAX_S, max(OVERHEARD_HALF_LIFE_MIN_S, number))
    except Exception:  # noqa: BLE001 - a failed read weighs with the default
        log.warning("social: the overheard half-life could not be read", exc_info=True)
        return OVERHEARD_HALF_LIFE_S


def utterance_seconds(at: float, text: Any, marks: Sequence[tuple[float, float]]) -> float:
    """One overheard utterance's seconds of speech. `marks` is `(end, start)`
    epoch pairs sorted by end. Pure."""
    ends = [m[0] for m in marks]
    i = bisect_right(ends, float(at)) - 1
    if i >= 0 and float(at) - ends[i] <= MARK_LAG_MAX_S:
        span = marks[i][0] - marks[i][1]
        if 0.0 < span <= SPAN_MAX_S:
            return float(span)
    words = len(str(text or "").split())
    if words:
        return min(SPAN_MAX_S, max(0.5, words / WORDS_PER_S))
    return UTTERANCE_S


def spans_of(turns: Sequence[tuple[float, Any]],
             marks: Sequence[tuple[float, float]]) -> list[tuple[float, float]]:
    """`(at, seconds)` per overheard turn, oldest first. Pure."""
    ordered = sorted((float(e), float(s)) for e, s in marks)
    return sorted((float(at), utterance_seconds(float(at), text, ordered))
                  for at, text in turns)


def _counted(spans: Sequence[tuple[float, float]], *, now: float, window: float,
             since: float | None) -> list[tuple[float, float]]:
    floor = float(now) - float(window)
    if since is not None:
        floor = max(floor, float(since))
    return [(at, s) for at, s in spans if floor <= at <= float(now)]


def weighted_seconds(spans: Sequence[tuple[float, float]], *, now: float,
                     half_life: float, since: float | None = None) -> float:
    """How much talk there was lately: each utterance's seconds halved for
    every `half_life` of its age, summed; only talk at or after `since` (his
    arrival) counts. Pure."""
    hl = max(OVERHEARD_HALF_LIFE_MIN_S, float(half_life))
    return sum(s * 0.5 ** ((float(now) - at) / hl)
               for at, s in _counted(spans, now=now, window=LOOKBACK_HALF_LIVES * hl,
                                     since=since))


def damper(weighted: float) -> float:
    """The gate's weight for `weighted` seconds: `W_OVERHEARD` approached
    smoothly, never reached, and 0 at 0. Pure."""
    return W_OVERHEARD * (1.0 - math.exp(-max(0.0, float(weighted)) / OVERHEARD_SCALE_S))


def _ago(age: float) -> str:
    age = max(0.0, float(age))
    if age < 60.0:
        return f"{int(round(age))} s ago"
    minutes = int(age // 60)
    return "a minute ago" if minutes == 1 else f"{minutes} minutes ago"


def ground(spans: Sequence[tuple[float, float]], *, now: float, half_life: float,
           since: float | None = None) -> str:
    """BRIEF 898 (b): ONE GROUND for the busy frame, as counts only: seconds
    of overheard speech in the last `GROUND_HALF_LIVES` half-lives and the
    age of the last. "" when there was none in that window (or none since
    his arrival). Pure."""
    from mind import telling

    hl = max(OVERHEARD_HALF_LIFE_MIN_S, float(half_life))
    window = GROUND_HALF_LIVES * hl
    counted = _counted(spans, now=now, window=window, since=since)
    if not counted:
        return ""
    seconds = int(round(sum(s for _at, s in counted)))
    minutes = max(1, int(round(window / 60.0)))
    last = max(at for at, _s in counted)
    span = "minute" if minutes == 1 else f"{minutes} minutes"
    return (f"{telling.STANDING_WORDS[telling.OVERHEARD]}: talk in the room, "
            f"{max(1, seconds)} s of it in the last {span}, the last {_ago(float(now) - last)}")


# ------------------------------------------------------------------ the reads


def _overheard_turns(store: Any, session: str, limit: int) -> list[tuple[str, str]]:
    """The newest overheard turns of `session`, `(ts, text)`. `read_via`'s fn."""
    return [(str(ts), str(text or "")) for ts, text in store.read_sql(
        "SELECT ts, text FROM turns WHERE session_id = ? AND source = ? "
        "ORDER BY id DESC LIMIT ?", (session, OVERHEARD_SOURCE, int(limit)))]


def _final_marks(store: Any, limit: int) -> list[tuple[str, str]]:
    """The newest final `turn_marks`, `(speech_end_key, turn_started_utc)`."""
    return [(str(end), str(start)) for end, start in store.read_sql(
        "SELECT json_extract(json, '$.speech_end_key'), "
        "json_extract(json, '$.turn_started_utc') FROM ledger WHERE source = ? "
        "AND json_extract(json, '$.event') = ? AND json_extract(json, '$.reason') = ? "
        "ORDER BY id DESC LIMIT ?", (MARKS_SOURCE, MARKS_EVENT, MARKS_FINAL, int(limit)))
        if end and start]


def read_spans(store: Any, *, now: float, session: str,
               half_life: float) -> list[tuple[float, float]]:
    """`(at, seconds)` of the overheard turns inside the lookback, oldest
    first. [] when unread. Never raises."""
    from mind.common import epoch, read_via

    try:
        hl = max(OVERHEARD_HALF_LIFE_MIN_S, float(half_life))
        floor = float(now) - LOOKBACK_HALF_LIVES * hl
        turns = []
        for ts, text in read_via(store, _overheard_turns, str(session), TURNS_LIMIT,
                                 tables=("turns",)):
            at = epoch(ts)
            if at is None or at < floor:
                continue
            turns.append((float(at), text))
        if not turns:
            return []
        marks = []
        for end, start in read_via(store, _final_marks, MARKS_LIMIT, tables=("ledger",),
                                   sources=(MARKS_SOURCE,)):
            e, s = epoch(end), epoch(start)
            if e is None or s is None:
                continue
            if e < floor - MARK_LAG_MAX_S:
                break
            marks.append((float(e), float(s)))
        return spans_of(turns, marks)
    except Exception:  # noqa: BLE001 - a reading never costs a decision
        log.warning("social: the overheard talk could not be read", exc_info=True)
        return []


def arrival_at(store: Any) -> float | None:
    """His newest arrival (perception's `arrival:*` wake), epoch; None when
    there is none or it cannot be read. Never raises."""
    try:
        from mind.common import epoch

        from ..mind_loop.inner_life import _newest_arrival

        ts, _kind = _newest_arrival(store)
        return epoch(ts) if ts else None
    except Exception:  # noqa: BLE001
        log.warning("social: the newest arrival could not be read", exc_info=True)
        return None


def hold_ahead(store: Any, session: str) -> None:
    """BRIEF 898: hold this reading's store calls in the brain's read-ahead
    (`store.read_ahead.hold`), spelled as `reading` makes them, so the gate's
    tick is served them from the first tick (557's rule). Nothing on a plain
    store. Never raises."""
    try:
        from ..mind_loop.inner_life import ARRIVAL_WAKE_SOURCE, _arrival_wake
        from ..store.read_ahead import hold

        hold(store, "overheard.knob", "get", "knobs", OVERHEARD_HALF_LIFE_KNOB)
        hold(store, "overheard.turns", "read", _overheard_turns, str(session), TURNS_LIMIT,
             tables=("turns",))
        hold(store, "overheard.marks", "read", _final_marks, MARKS_LIMIT,
             tables=("ledger",), sources=(MARKS_SOURCE,))
        hold(store, "overheard.arrival", "read", _arrival_wake, tables=("ledger",),
             sources=(ARRIVAL_WAKE_SOURCE,))
    except Exception:  # noqa: BLE001 - the tick's own read will say
        log.warning("social: the overheard reads could not be held ahead", exc_info=True)


def reading(store: Any, *, now: float, session: str | None = None) -> dict[str, Any]:
    """The one reading both uses take: the spans, his arrival and the
    half-life, read once. Never raises."""
    if session is None:
        try:
            from mind.interests import live_session

            session = live_session()
        except Exception:  # noqa: BLE001
            session = "reachy"
    hl = half_life_s(store)
    return {"spans": read_spans(store, now=now, session=str(session), half_life=hl),
            "since": arrival_at(store), "half_life": hl}


def damper_now(store: Any, *, now: float, session: str | None = None) -> float:
    """(a) at `now`: the gate's weight. Never raises."""
    return damper_of(reading(store, now=now, session=session), now=now)


def damper_of(got: Mapping[str, Any], *, now: float) -> float:
    """BRIEF 910: (a) at `now` from a `reading` made earlier (the moment's
    worker, `Gate.ahead_of_tick`): the same weight, since a reading made at
    an earlier instant holds every span `weighted_seconds` counts at `now`
    (its floor is lower) and the count itself is re-floored at `now`. Pure."""
    return damper(weighted_seconds(got["spans"], now=now, half_life=got["half_life"],
                                   since=got["since"]))


def ground_now(store: Any, *, now: float, session: str | None = None) -> str:
    """(b) at `now`: the busy frame's line, or "". Never raises."""
    got = reading(store, now=now, session=session)
    return ground(got["spans"], now=now, half_life=got["half_life"], since=got["since"])


__all__ = [
    "DAMPER_WHY", "GROUND_HALF_LIVES", "LOOKBACK_HALF_LIVES", "OVERHEARD_HALF_LIFE_DESCRIPTION",
    "OVERHEARD_HALF_LIFE_KNOB", "OVERHEARD_HALF_LIFE_MAX_S", "OVERHEARD_HALF_LIFE_MIN_S",
    "OVERHEARD_HALF_LIFE_S", "OVERHEARD_SCALE_S", "UTTERANCE_S", "W_OVERHEARD",
    "arrival_at", "damper", "damper_now", "damper_of", "ground", "ground_now", "half_life_s",
    "hold_ahead",
    "read_spans", "reading", "spans_of", "utterance_seconds", "weighted_seconds",
]
