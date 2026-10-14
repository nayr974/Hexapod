#!/usr/bin/env python3
"""TASK 182 STEP 3: one briefing fill's per-source table, out of the ledger.

    uv run python tools/briefing_fill.py                    # the newest fill
    uv run python tools/briefing_fill.py --at 2026-10-14T16:17
    uv run python tools/briefing_fill.py --list             # the fills on file
    uv run python tools/briefing_fill.py --db /path/to/hexapod.db

WHY IT EXISTS. Before task 182 the `briefing_fetch` ledger row carried
aggregates only -- measured on the live store 2026-10-14, 263 rows, every one
`{ok, sources, items, weather_sources, weather_ok, unrecognised_sources}` with
`$.sources` a COUNT and not a list. `ok 15 of 18` was answerable and "WHICH
three feeds failed, and how" was not. Step 2 put a per-source list on the row;
this prints it.

WHAT IT MAY NOT PRINT, AND WHY THAT IS A RULE AND NOT A STYLE. The briefing is
Ryan's news feed. A headline, a link, a feed key, a query string or a line of
weather text is HIS, not a measurement, and a tool whose output lands in a
results file must not be the thing that copies them out of the store. So this
reads ONLY the declared per-source keys and the row's own counts, by name, and
`--list` is stamps and counts. It never touches `state.briefing.cache`, which
is where the titles actually live.

`mode=ro` AND NOT `immutable=1`. `immutable=1` tells SQLite the file cannot
change and lets it skip the WAL and the locking protocol; against a database a
live `brain.service` is writing, that is how a reader gets a torn or stale
page and reports it as a reading. `mode=ro` takes the ordinary read path and
simply refuses to write. (`?mode=ro` also requires `uri=True`, which is easy
to forget and silently creates a file named `file:...` instead -- so the path
is checked for existence first and a missing file is a refusal, never an empty
table.)

STDLIB ONLY, NO IMPORT FROM THE TREE, for the reason `tools/job_grid.py`
states for itself: these run under the system interpreter, before the gates,
with no `uv run` in the live tree. So the key names are MIRRORED in
`PER_SOURCE_KEYS` below and
`tests/rules/test_integrations_briefing_music.py::test_the_readers_mirrored_
keys_are_the_writers_own_constants` asserts the mirror equals
`brain.row_keys.BRIEFING_PER_SOURCE_KEYS` key for key. That is the same pin
pattern `job_grid.py`'s runtime table uses, and it is what keeps a reader from
naming a key the writer does not write.

EXIT CODES: 0 printed, 3 no such fill, 4 no database, 2 usage.
"""

from __future__ import annotations

import argparse
import json
import pathlib
import sqlite3
import sys

#: The default store, where the live brain keeps it.
#: THE STORE IS IN `share`, NOT `state`. `~/.local/state/hexapod/` exists on
#: this box and holds logs and scratch -- it has never held the database, so a
#: `state` default reads a path that is not there. `tools/rearm_read.py:63`
#: carries the same warning and `tools/quiet_gate.py:524` the same literal;
#: the brain's own `/health` reports `share` as its `store`.
DEFAULT_DB = pathlib.Path.home() / ".local" / "share" / "hexapod" / "hexapod.db"

#: THE LEDGER SELECTOR. `source` is a COLUMN; `job` is inside the JSON, and it
#: is the discriminator this task exists for: a census of the same rows by
#: `$.event` returns NULL for all 263 of them, because this writer never
#: writes an `event`. A reader keyed on `$.event` sees nothing and says so
#: with a clear conscience.
LEDGER_SOURCE = "integration"
JOB = "briefing_fetch"

#: MIRRORED from `brain.row_keys.BRIEFING_PER_SOURCE_KEYS` -- see the module
#: docstring for why it is a copy and what holds the copy equal.
PER_SOURCE = "per_source"
PER_SOURCE_KEYS: tuple[str, ...] = (
    "host", "kind", "ok", "status", "items", "waited_s", "retried", "elapsed_s",
)

#: The aggregates, in print order. Mirrored the same way and pinned by the
#: same test against the writer's own `_record` call.
AGGREGATE_KEYS: tuple[str, ...] = (
    "status", "ok", "sources", "items", "weather_sources", "weather_ok",
    "unrecognised_sources",
)

#: What an ABSENT key prints as. The writer OMITS a key rather than writing
#: `null` precisely so "did not apply" is distinguishable from "measured
#: zero", and a table that printed `0` for both would throw that away in the
#: last six inches.
ABSENT = "-"

#: Wide enough that every header has a space after it: a column narrower than
#: its own name runs two headers together and the table reads as one fewer
#: column than it has.
COLUMN_WIDTH = {"host": 34, "kind": 9, "ok": 5, "status": 18, "items": 7,
                "waited_s": 10, "retried": 9, "elapsed_s": 11}


class NoSuchFill(Exception):
    """No `briefing_fetch` row matches. A refusal, never an empty table."""


def connect(db: pathlib.Path) -> sqlite3.Connection:
    """Read-only, and a missing file is an error rather than a new one."""
    if not db.exists():
        raise FileNotFoundError(db)
    conn = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    return conn


def fills(conn: sqlite3.Connection) -> list[dict[str, object]]:
    """Every `briefing_fetch` row, newest first, parsed.

    THE CENSUS PRINTS ITS NULL BUCKET. `json_extract(json, '$.job')` is NULL
    for 938 of the 1,009 `source='integration'` rows, so the count of rows
    this reader does NOT classify is part of the answer: a census by one key
    is not a census, which is the whole reason task 182 exists.
    """
    rows = conn.execute(
        "SELECT id, ts, json FROM ledger "
        " WHERE source = ? AND json_extract(json, '$.job') = ? "
        " ORDER BY id DESC",
        (LEDGER_SOURCE, JOB),
    ).fetchall()
    out: list[dict[str, object]] = []
    for row in rows:
        try:
            payload = json.loads(row["json"])
        except (TypeError, ValueError):
            #: A torn row is reported as unreadable, not skipped.
            payload = {"status": "(unreadable json)"}
        out.append({"id": row["id"], "ts": row["ts"], "payload": payload})
    return out


def census(conn: sqlite3.Connection) -> list[tuple[str, int]]:
    """`source='integration'` by `$.job`, NULL bucket included and first."""
    rows = conn.execute(
        "SELECT json_extract(json, '$.job') AS job, count(*) AS n "
        "  FROM ledger WHERE source = ? GROUP BY job ORDER BY n DESC",
        (LEDGER_SOURCE,),
    ).fetchall()
    return [(("(null -- not classified)" if r["job"] is None else str(r["job"])), r["n"])
            for r in rows]


def pick(rows: list[dict[str, object]], at: str | None) -> dict[str, object]:
    """The newest fill, or the newest whose `fetched_at` starts with `at`."""
    if not rows:
        raise NoSuchFill("no briefing_fetch rows in this store")
    if at is None:
        return rows[0]
    for row in rows:
        stamp = str((row["payload"] or {}).get("fetched_at") or "")  # type: ignore[union-attr]
        if stamp.startswith(at):
            return row
    raise NoSuchFill(f"no briefing_fetch row whose fetched_at starts with {at!r}")


def cell(entry: dict[str, object], key: str) -> str:
    """One cell. ABSENT for a key that is not there -- never a zero."""
    if key not in entry:
        return ABSENT
    value = entry[key]
    if isinstance(value, bool):
        return "yes" if value else "NO"
    return str(value)


def render(row: dict[str, object], *, buckets: list[tuple[str, int]]) -> list[str]:
    """The table, the aggregates and the census, as lines."""
    payload: dict[str, object] = dict(row["payload"] or {})  # type: ignore[arg-type]
    lines = [
        f"briefing fill  ledger id {row['id']}  row ts {row['ts']}",
        f"  fetched_at   {payload.get('fetched_at', ABSENT)}",
        "",
    ]
    entries = payload.get(PER_SOURCE)
    if not isinstance(entries, list):
        #: A ROW WRITTEN BEFORE TASK 182 HAS NO LIST, and that is ABSENT, not
        #: "no sources answered". 263 such rows exist; saying so is the point.
        lines.append("  per_source: ABSENT -- this row predates task 182 "
                     "(aggregates only)")
        entries = []
    header = "  " + "".join(k.ljust(COLUMN_WIDTH[k]) for k in PER_SOURCE_KEYS)
    if entries:
        lines += [header, "  " + "-" * (len(header) - 2)]
    undeclared: set[str] = set()
    for entry in entries:
        if not isinstance(entry, dict):
            lines.append(f"  (entry is not an object: {type(entry).__name__})")
            continue
        undeclared |= set(entry) - set(PER_SOURCE_KEYS)
        lines.append("  " + "".join(
            cell(entry, k).ljust(COLUMN_WIDTH[k]) for k in PER_SOURCE_KEYS))
    if undeclared:
        #: LOUD, because an undeclared key is either a writer that grew a
        #: field nobody reviewed or a row from another writer entirely -- and
        #: it is the shape that could carry a title.
        lines.append(f"  !! UNDECLARED KEYS ON THE ROW: {sorted(undeclared)}")
    lines.append("")
    lines.append("  aggregates:  " + "  ".join(
        f"{k}={payload[k]}" if k in payload else f"{k}={ABSENT}"
        for k in AGGREGATE_KEYS))
    lines.append("")
    lines.append(f"  census of source='{LEDGER_SOURCE}' by $.job "
                 "(the NULL bucket is part of the answer):")
    for name, count in buckets:
        lines.append(f"    {count:>6}  {name}")
    return lines


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="one briefing fill's per-source table, out of the ledger")
    parser.add_argument("--db", type=pathlib.Path, default=DEFAULT_DB,
                        help=f"the store (default {DEFAULT_DB})")
    parser.add_argument("--at", default=None,
                        help="fetched_at prefix, e.g. 2026-10-14T16:17")
    parser.add_argument("--list", action="store_true",
                        help="the fills on file: stamp and counts, no table")
    args = parser.parse_args(argv)

    try:
        conn = connect(args.db)
    except FileNotFoundError as exc:
        print(f"no store at {exc}", file=sys.stderr)
        return 4
    try:
        rows = fills(conn)
        buckets = census(conn)
        if args.list:
            print(f"{len(rows)} briefing_fetch row(s) in {args.db}")
            for row in rows:
                payload: dict[str, object] = dict(row["payload"] or {})  # type: ignore[arg-type]
                has = isinstance(payload.get(PER_SOURCE), list)
                print(f"  id {row['id']:>7}  {payload.get('fetched_at', ABSENT)}"
                      f"  ok={payload.get('ok', ABSENT)}"
                      f"/{payload.get('sources', ABSENT)}"
                      f"  per_source={'yes' if has else 'ABSENT'}")
            for name, count in buckets:
                print(f"  census  {count:>6}  {name}")
            return 0
        try:
            row = pick(rows, args.at)
        except NoSuchFill as exc:
            print(str(exc), file=sys.stderr)
            return 3
        for line in render(row, buckets=buckets):
            print(line)
    finally:
        conn.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
