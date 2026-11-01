#!/usr/bin/env python3
"""First-minute WARNING/ERROR counts in the brain's log, bounded by a PARSED timestamp.

WHAT IT READS: `~/.local/state/hexapod/log/brain.log` on the box it runs on (gx10-1:
the brain's own log; `--log FILE` reads another), and nothing else. It writes nothing.
WHAT IT TAKES: one or more UTC-qualified ISO boot stamps (`2026-10-31T01:14:56Z`); each
window is `[stamp, stamp + 60 s)`. WHERE IT IS RUN: `docs/ops/gx10-1-route.md` section 2.

THE SOURCE: this file. Moved into the repo by task 358 from gx10-1's
`/home/ryan/.local/bin/hexapod-bootcount.py` (sha256 f875d1fb7e27...), which stays in
place as an installed copy; the counting rule below is that file's, unchanged.

Never a string compare over the whole line: `awk '$0 >= "..."'` orders
untimestamped uvicorn lines ("ERROR:    Cancel ...") against a date and is an
instrument that has produced artefacts here. Each line's leading
`YYYY-MM-DD HH:MM:SS,mmm` is parsed (as UTC); a line without one INHERITS the last
parsed stamp, which is what makes uvicorn's two-line shutdown pair land in the
same window as the logger line beside it. Lines before the first stamp are skipped.
"""
from __future__ import annotations

import argparse
import datetime as dt
import os
import re
import sys
from collections.abc import Iterable

LOG = os.path.join(os.path.expanduser("~"), ".local", "state", "hexapod", "log", "brain.log")
STAMP = re.compile(r"^(\d{4}-\d{2}-\d{2}) (\d{2}:\d{2}:\d{2}),(\d{3})")
LEVEL = re.compile(r"(?:^|\s)(WARNING|ERROR)(?::|\s)")
WINDOW = dt.timedelta(seconds=60)


def parse(line: str) -> dt.datetime | None:
    """A log line's own leading stamp, as an aware UTC instant, or None."""
    m = STAMP.match(line)
    if not m:
        return None
    return dt.datetime.fromisoformat(f"{m.group(1)}T{m.group(2)}.{m.group(3)}000+00:00")


def boot_stamp(arg: str) -> dt.datetime:
    """An argv boot stamp. MUST be UTC-qualified: a naive one is refused here
    rather than raising `TypeError` at the first comparison (route manual §2)."""
    when = dt.datetime.fromisoformat(arg)
    if when.tzinfo is None:
        raise ValueError(f"{arg!r} is not UTC-qualified; write it as {arg}Z")
    return when


def count(lines: Iterable[str], windows: dict[str, dt.datetime]
          ) -> tuple[dict[str, int], dict[str, dict[str, list[str]]]]:
    """THE ONE FUNCTION: per window, the lines in it and its WARNING/ERROR lines.

    Returns `(seen, hits)`: `seen[name]` the count of lines whose (own or
    inherited) stamp is in `[start, start + 60 s)`, `hits[name]["WARNING"|"ERROR"]`
    those lines, right-stripped and cut at 150 characters.
    """
    hits = {k: {"WARNING": [], "ERROR": []} for k in windows}
    seen = {k: 0 for k in windows}
    last: dt.datetime | None = None
    for line in lines:
        ts = parse(line)
        if ts is not None:
            last = ts
        if last is None:
            continue
        for name, start in windows.items():
            if start <= last < start + WINDOW:
                seen[name] += 1
                m = LEVEL.search(line)
                if m:
                    hits[name][m.group(1)].append(line.rstrip()[:150])
    return seen, hits


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="hexapod-bootcount.py",
                                 description="First-minute WARNING/ERROR counts per boot stamp.")
    ap.add_argument("stamps", nargs="+", help="UTC-qualified ISO boot stamps")
    ap.add_argument("--log", default=LOG, help=f"the log to read (default: {LOG})")
    args = ap.parse_args(argv)
    try:
        windows = {a: boot_stamp(a) for a in args.stamps}
    except ValueError as exc:
        print(f"usage: {exc}", file=sys.stderr)
        return 2
    with open(args.log, errors="replace") as fh:
        seen, hits = count(fh, windows)
    for name in windows:
        w, e = hits[name]["WARNING"], hits[name]["ERROR"]
        print(f"{name}: window [{windows[name].time()}, +60s)  lines in window {seen[name]}  "
              f"WARNING {len(w)}  ERROR {len(e)}")
        for line in e + w:
            print("   ", line)
    return 0


if __name__ == "__main__":
    sys.exit(main())
