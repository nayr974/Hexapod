#!/usr/bin/env python3
"""Task 21 B.8: watch a session's `turns` rows appear, read-only, at 20 Hz.

Ruling 3 says a mark that arrives before the assistant row exists is *held* and
applied by `_persist_assistant_turn`. The brain's log is at INFO and the
recorder's "held ... until its turn is written" line is `log.debug`, so the
ordering has to be shown from the outside: this polls the store (`mode=ro`, a
fresh connection per poll so WAL commits are seen) and prints, with a wall
clock, the instant each new assistant row FIRST becomes visible and what its
`speech_outcome` / `spoken_ms` / `chunks` were AT THAT INSTANT, then every later
change to those three columns.

  row appears already carrying the outcome  -> the persist applied a held mark
  row appears NULL and is marked later      -> no race; the recorder found the row

    uv run python bench/21/partB/80-race_probe.py --session t21b8 --seconds 90
"""
from __future__ import annotations

import argparse
import pathlib
import sqlite3
import time
from datetime import UTC, datetime

STORE = pathlib.Path.home() / ".local/share/hexapod/hexapod.db"
COLS = ("speech_outcome", "spoken_ms", "chunks")


def now() -> str:
    return datetime.now(UTC).strftime("%H:%M:%S.%f")[:-3]


def rows(session: str, after: int) -> list[dict]:
    con = sqlite3.connect(f"file:{STORE}?mode=ro", uri=True, timeout=5.0)
    con.row_factory = sqlite3.Row
    try:
        return [dict(r) for r in con.execute(
            "select id, ts, role, run_id, speech_outcome, spoken_ms, chunks "
            "from turns where session_id=? and id>? order by id", (session, after))]
    finally:
        con.close()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--session", default="t21b8")
    ap.add_argument("--seconds", type=float, default=90.0)
    ap.add_argument("--after", type=int, default=None,
                    help="baseline turn id; default is the session's current max")
    ap.add_argument("--interval", type=float, default=0.05)
    args = ap.parse_args()

    after = args.after
    if after is None:
        con = sqlite3.connect(f"file:{STORE}?mode=ro", uri=True)
        after = con.execute("select coalesce(max(id),0) from turns where session_id=?",
                            (args.session,)).fetchone()[0]
        con.close()
    print(f"# task 21 B.8 race probe: session {args.session}, ids > {after}, "
          f"{args.seconds:.0f} s at {1 / args.interval:.0f} Hz, store mode=ro")
    print(f"# started {datetime.now(UTC).isoformat(timespec='milliseconds')}")

    seen: dict[int, tuple] = {}
    deadline = time.monotonic() + args.seconds
    while time.monotonic() < deadline:
        try:
            current = rows(args.session, after)
        except sqlite3.Error as exc:  # a busy store is not a failure of the probe
            print(f"{now()}  store busy: {exc}")
            time.sleep(args.interval)
            continue
        for r in current:
            key = tuple(r[c] for c in COLS)
            if r["id"] not in seen:
                seen[r["id"]] = key
                print(f"{now()}  APPEARS  turn {r['id']} {r['role']:<9} "
                      f"run {r['run_id']}  ts={r['ts']}  "
                      f"outcome={r['speech_outcome']!r} spoken_ms={r['spoken_ms']!r} "
                      f"chunks={r['chunks']!r}")
            elif seen[r["id"]] != key:
                was = seen[r["id"]]
                seen[r["id"]] = key
                print(f"{now()}  CHANGES  turn {r['id']}  "
                      f"{dict(zip(COLS, was, strict=True))} -> "
                      f"{dict(zip(COLS, key, strict=True))}")
        time.sleep(args.interval)
    print(f"# ended {datetime.now(UTC).isoformat(timespec='milliseconds')}; "
          f"{len(seen)} row(s) seen")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
