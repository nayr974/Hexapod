"""TASK 211: every stamp a model reads, rendered in the ROBOT'S zone, once.

**THE OBSERVATION.** Ryan, 2026-10-16 23:0xZ: the inner life spent a pass
reasoning about a clock gap. Its `## Now` line read 3:49 PM PDT and the
recalled events beside it read about 10 PM — the same instants, seven hours
apart, because one renderer converted to the robot's zone and the other did
not. The model did what any reader would: it treated the gap as a fact about
the world and thought about it.

**THE SITE.** `recall._short_ts` took the stored UTC `ts`, swapped the `T`
for a space and truncated to sixteen characters, under a comment reading
*"minute granularity, like `## Now`"*. It was like `## Now` in its
granularity and unlike it in its ZONE, which is the dimension that mattered;
`blocks.render_now` has always rendered in `ZoneInfo(tz)` and named the zone.
A comment asserting a likeness is checked in the dimension the reader will
use it in.

**WHY A MODULE AND NOT A HELPER IN EITHER FILE.** Two renderers that must
agree are the shape this project has paid for repeatedly — a reader and a
writer each spelling a contract for themselves (`brain/row_keys.py` exists
for it; `pcm_sec` against `pcm_seconds`; `present_duration_s` against
`present_s`). The fix is not "convert in recall too", because that leaves two
conversions to keep in step. It is one function both modules import, taking
the zone as a `tzinfo` and never as a NAME — task 110 B.5 passed a zone name
into a component declaring `tzinfo | None`, two modules agreeing on the word
`tz` and disagreeing on its type, and every one of Ryan's turns errored for
six minutes after the unmute.

**WHAT THIS MODULE DOES NOT DO.** It does not touch the history region's
line stamps (`history.line_stamp`, `line_day`, `day_label`): those already
take a real `tzinfo` and the live assembler passes `ZoneInfo(self.tz)`,
checked at the construction site rather than assumed (results 211's census).
Nor the `## Now` line itself, which was always right and is the reference the
others are made to agree with.
"""

from __future__ import annotations

import datetime as _dt

__all__ = ["MINUTE_FMT", "render_stamp", "when_words"]

#: Minute granularity, the same resolution `## Now` reads at. Seconds would
#: be noise in a recalled line and would move bytes inside the aligned region
#: for no reader's benefit.
MINUTE_FMT = "%Y-%m-%d %H:%M"


def render_stamp(ts: str | float | None, tz: _dt.tzinfo | None) -> str:
    """A stored stamp as the robot's own wall clock reads it. Never raises.

    `ts` is either the store's ISO text (`2026-10-16T05:30:00.123Z`, which is
    UTC — `docs/contracts/store.md`) or an epoch float. `tz` is a **tzinfo**,
    never a zone name: a name here is the 110 B.5 fault, and `None` means the
    caller has no zone, in which case the stamp is rendered in UTC rather
    than in the BOX's zone. That choice is deliberate and is the conservative
    one: a box whose zone happens to match the robot's would hide the bug on
    the box that found it, and `.astimezone()` reads the box (see results
    211's note on `store.boundary.service_day`, which does exactly that and is
    right on gx10-2 only by coincidence).

    An unparseable stamp returns `""` rather than raising, because a recalled
    line losing its date is a smaller harm than a turn losing its context
    block — the same bargain `render_now` makes with a bad zone name.
    """
    at = _parse(ts)
    if at is None:
        return ""
    return at.astimezone(tz or _dt.UTC).strftime(MINUTE_FMT)


def _parse(ts: str | float | None) -> _dt.datetime | None:
    """The store's ISO text or an epoch, as an AWARE datetime, or None.

    A stamp with no zone marker is read as UTC, because that is what the
    store writes (`_iso()` everywhere stamps `...Z`); reading it as local
    would be the same class of error this module exists to remove.
    """
    if ts is None or isinstance(ts, bool):
        return None
    if isinstance(ts, (int, float)):
        try:
            return _dt.datetime.fromtimestamp(float(ts), _dt.UTC)
        except (OverflowError, OSError, ValueError):
            return None
    text = str(ts).strip()
    if not text:
        return None
    try:
        at = _dt.datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None
    return at if at.tzinfo is not None else at.replace(tzinfo=_dt.UTC)


#: BRIEF 733b: "WHEN" IN COARSE BANDS (planning's ruling). The own-line block
#: and a recalled time within the day say how long ago in these words, so a
#: speculation built at his pause and the commit after it read the same text
#: except at a band edge: that invariant matters more than the minute.
JUST_NOW_S = 120.0
FEW_MINUTES_S = 600.0
TENS_MINUTES_S = 3000.0
AN_HOUR_S = 5400.0
HOURS_S = 19800.0


def when_words(at: str | float | None, now: float, tz: _dt.tzinfo | None = None) -> str:
    """How long ago `at` was, at `now`, in the bands: "just now" under two
    minutes; "a few minutes ago" to ten; "about N minutes ago" in tens to
    fifty; "about an hour ago"; "about N hours ago" (under five and a half);
    "earlier today"; "yesterday"; then "on <date>" in `tz` (UTC when None).
    "" for an unreadable stamp. PURE."""
    when = _parse(at)
    if when is None:
        return ""
    ago = max(0.0, float(now) - when.timestamp())
    if ago < JUST_NOW_S:
        return "just now"
    if ago <= FEW_MINUTES_S:
        return "a few minutes ago"
    if ago <= TENS_MINUTES_S:
        return f"about {int(ago / 600.0 + 0.5) * 10} minutes ago"
    if ago < AN_HOUR_S:
        return "about an hour ago"
    if ago < HOURS_S:
        return f"about {int(ago / 3600.0 + 0.5)} hours ago"
    zone = tz or _dt.UTC
    day = when.astimezone(zone).date()
    today = _dt.datetime.fromtimestamp(float(now), zone).date()
    if day == today:
        return "earlier today"
    if day == today - _dt.timedelta(days=1):
        return "yesterday"
    return f"on {day.isoformat()}"
