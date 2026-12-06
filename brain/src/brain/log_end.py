"""The engine container's log, read from the END (835, shared by 836).

ONE READER, TWO CALLERS. `brain/src/brain/engine_boot.py` imports it for the
boot verification; `tools/quiet_gate.py` loads THIS FILE BY PATH for its
serve-line reader. The gate imports nothing from the `brain` package (a
half-applied refactor leaves the package un-importable for about a minute,
and that is the minute a gate is wanted), so this module is held to the
standard that makes a by-path load safe: it imports the standard library and
nothing else, and `tests/rules/test_836_the_quiet_gate_reads_past_a_torn_log.py`
pins that. Never add an import of `brain` (or anything outside the stdlib)
here.

WHY FROM THE END. Since the 2026-12-06T00:43:39Z power cut the container
`qwen38-flash`'s json log holds a torn entry. docker's FORWARD reader -- every
`--since` read, and every `--tail` deeper than the newest file -- stops at it:
measured on gx10-1 2026-12-06, `--since` gave 0 lines and `--tail 5000`
collapsed to 372 lines ENDING at 00:43:12Z, while `--tail 4628` read from
00:51:47Z to the live end. A collapsed read is recognisable without knowing
where the tear is: a healthy `--tail` ends at the log's newest line, and a
collapsed one ends at the tear. So the walk doubles `--tail` from 1,000 until
the read reaches back to `begin`, and bisects a collapsed read against the
last healthy depth so it stops just short of the tear.

A line whose stamp-shaped prefix does not parse, or that carries bytes that
did not decode (callers read with `errors='replace'`), is SKIPPED AND COUNTED
by `end_window`, never fatal. An unstamped fragment is a continuation of the
line before it (288: the loader's progress bars write bare carriage returns).
"""
from __future__ import annotations

import datetime
import re
from collections.abc import Callable
from typing import Any

#: The `--tail` depths, doubling from 1,000. The engine logs ~35,000 lines a
#: day while serving, and far more while booting (~4,500 an hour on 12-06).
END_WALK_DEPTHS: tuple[int, ...] = (1_000, 2_000, 4_000, 8_000, 16_000,
                                    32_000, 64_000, 128_000, 200_000)
#: Reads spent finding the deepest healthy depth between a healthy one and a
#: collapsed one; six halvings take a 1,000-line gap to 16 lines.
END_WALK_BISECT_STEPS = 6

#: A `docker logs --timestamps` stamp, with docker's nanoseconds. Python's
#: `fromisoformat` takes at most 6 fractional digits, so the fraction is
#: TRIMMED rather than the stamp compared as text: a string compare is not a
#: time filter (CLAUDE.md), and two formats that differ by one digit compare
#: wrongly and silently.
_STAMP = re.compile(
    r"^(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2})(\.\d+)?(Z|[+-]\d{2}:?\d{2})")
_TORN_STAMP = re.compile(r"^\d{4}-\d{2}")


def stamp_of(text: str) -> datetime.datetime | None:
    """The line's own stamp, or None when the line carries none.

    None is not a time and is never treated as one: a line without a stamp is
    a continuation of the line before it, so a window filter inherits the
    previous verdict for it rather than guessing a time.
    """
    m = _STAMP.match(text)
    if not m:
        return None
    frac = (m.group(2) or "")[:7]
    zone = m.group(3)
    zone = "+00:00" if zone == "Z" else (
        zone if ":" in zone else zone[:3] + ":" + zone[3:])
    try:
        return datetime.datetime.fromisoformat(m.group(1) + frac + zone)
    except ValueError:
        return None


def is_torn(line: str) -> bool:
    """A line no window may keep: a stamp-shaped prefix that does not parse,
    or bytes that did not decode (U+FFFD from `errors='replace'`)."""
    return stamp_of(line) is None and ('�' in line or bool(_TORN_STAMP.match(line)))


def end_window(text: str, begin: datetime.datetime,
               until: datetime.datetime) -> tuple[str, int]:
    """The lines of `text` stamped inside [begin, until], with the torn-line
    rule: a torn line (`is_torn`) is dropped and counted. An unstamped
    fragment stays a continuation (288)."""
    keep: list[str] = []
    skipped = 0
    inside = False
    for line in text.split("\n"):
        if is_torn(line):
            skipped += 1
            continue
        at = stamp_of(line)
        if at is not None:
            inside = begin <= at <= until
        if inside:
            keep.append(line)
    return "\n".join(keep), skipped


def span(text: str) -> tuple[datetime.datetime | None, datetime.datetime | None]:
    """Oldest and newest stamp. stdout and stderr are two streams, so both
    are a min and a max, never the first and last line."""
    stamps = [at for at in map(stamp_of, text.split("\n")) if at is not None]
    return (min(stamps), max(stamps)) if stamps else (None, None)


def walk_end(command: Any, container: str, begin: datetime.datetime, *,
             enough: Callable[[str], bool] | None = None) -> dict[str, Any]:
    """835. The deepest HEALTHY `--tail` that reaches `begin`, or the deepest
    healthy one there is. Healthy: it ends at the log's newest line (no older
    than the shallowest read's newest) and after `begin`. A collapsed read
    ends at a tear, so it is bisected against the last healthy depth.

    `command(args) -> str` runs `docker <args>` and returns both streams; it
    RAISES on a failed read, which is counted in `errors` and skips that rung
    (a failed rung never takes the rungs after it down).

    836: `enough(text)`, when given, stops the walk at the first healthy rung
    whose text answers the caller -- the quiet gate stops at the first rung
    holding an in-window serve line. A healthy shallower read is a suffix of a
    deeper one, so the newest line a deeper read could add is already in it.
    """
    out: dict[str, Any] = dict(text=None, depth=None, reached=False,
                               torn=False, reads=0, errors=0)
    newest: datetime.datetime | None = None
    good_first: datetime.datetime | None = None
    lo, hi = 0, None

    def read(depth: int) -> tuple[str, datetime.datetime | None,
                                  datetime.datetime | None] | None:
        try:
            text = command(['logs', '--timestamps', '--tail', str(depth), container])
        except Exception:  # noqa: BLE001 - a failed read is a skipped rung
            out['errors'] += 1
            return None
        out['reads'] += 1
        return (text, *span(text))

    def healthy(first: Any, last: Any) -> bool:
        return last is not None and last >= begin and (newest is None or last >= newest)

    def take(depth: int, text: str, first: datetime.datetime) -> None:
        nonlocal good_first
        out.update(text=text, depth=depth, reached=first <= begin)
        good_first = first

    for depth in END_WALK_DEPTHS:
        got = read(depth)
        if got is None:
            continue
        text, first, last = got
        if out['reads'] == 1 and last is None:
            return out          # nothing stamped at the end: an empty log
        if not healthy(first, last):
            out['torn'] = True
            hi = depth
            break
        newest = newest or last
        if good_first is not None and first >= good_first:
            take(depth, text, first)
            break               # no older line exists: the whole log is read
        take(depth, text, first)
        lo = depth
        if out['reached'] or (enough is not None and enough(text)):
            return out
    if hi is not None:
        for _ in range(END_WALK_BISECT_STEPS):
            if hi - lo <= 1 or out['reached']:
                break
            mid = (lo + hi) // 2
            got = read(mid)
            if got is None:
                hi = mid
                continue
            text, first, last = got
            if healthy(first, last):
                newest = newest or last
                take(mid, text, first)
                lo = mid
                if enough is not None and enough(text):
                    break
            else:
                hi = mid
    return out
