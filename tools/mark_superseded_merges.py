#!/usr/bin/env python3
"""Brief 687: mark the last fourteen days' lines he talked past, FROM THE LEDGER.

Migration 0029 gave `turns` its `superseded_by` column and the engine writes
it from the landing on (`RunEngine._mark_superseded`): when the merge folds
his first fragment into the next run, the next run's row replaces the first.
Rows written before the landing carry no mark, so every reader of his words
still reads them twice. This is the one-shot repair, run once at landing by
the worker after the restart that applied 0029.

THE POPULATION IS THE `turn_merged` LEDGER, NEVER TEXT CONTAINMENT. Each
`turn_merged` row (`source='gateway'`, written by `_merge_locked`) names the
run it folded (`supersedes_run_id`), and that run's `role='user'` row is the
superseded one. Its replacement is the merged run's row: the first
`turn_admitted` row (same session) after the `turn_merged` row whose
`merged_fragments` equals the merge's `fragment_seq`, inside
`REPLACE_WINDOW_S` -- `_merge_locked` writes `turn_merged`, the abort runs,
and the joined turn's `_persist_user_turn` writes its row and then
`turn_admitted`, in that order. A row he said twice on purpose (two runs, each
answered) has no `turn_merged` row and is never touched, however alike the
words are; `containment_unmarked` counts those pairs as a cross-check only.

Counted, idempotent (a marked row is never re-marked: `superseded_by IS
NULL` in the UPDATE, and the count of rows already marked is printed), one
transaction, `--dry-run` writes nothing, and nothing is ever deleted.

USAGE
    tools/mark_superseded_merges.py [--db PATH] [--days 14] [--dry-run]
"""

from __future__ import annotations

import argparse
import datetime as _dt
import json
import sqlite3
import sys
from collections import Counter
from pathlib import Path

DB = Path.home() / ".local/share/hexapod/hexapod.db"
DAYS = 14
#: The merge's `run_id`-less ledger row is joined to its run's `turn_admitted`
#: row by order and fragment count; this bounds the search (a joined turn that
#: was queued behind a third one is admitted after that one's reply).
REPLACE_WINDOW_S = 60.0
#: `brain.row_keys`: the column, the ledger source and events, his channels.
COLUMN = "superseded_by"
SOURCE = "gateway"
MERGED = "turn_merged"
ADMITTED = "turn_admitted"
HIS_SOURCES = ("voice", "web")


def _iso(at: _dt.datetime) -> str:
    return at.strftime("%Y-%m-%dT%H:%M:%S.") + f"{at.microsecond // 1000:03d}Z"


def _epoch(ts: str) -> float:
    return _dt.datetime.strptime(ts, "%Y-%m-%dT%H:%M:%S.%fZ").replace(
        tzinfo=_dt.UTC).timestamp()


def has_column(conn: sqlite3.Connection) -> bool:
    return COLUMN in {r[1] for r in conn.execute("PRAGMA table_info(turns)")}


def _events(conn: sqlite3.Connection, event: str, since: str) -> list[tuple[int, str, dict]]:
    rows = conn.execute(
        "SELECT id, ts, json FROM ledger WHERE source = ? AND ts >= ? "
        "AND json_extract(json, '$.event') = ? ORDER BY id",
        (SOURCE, since, event)).fetchall()
    return [(int(i), str(ts), json.loads(j)) for i, ts, j in rows]


def plan(conn: sqlite3.Connection, since: str) -> tuple[list[dict], Counter]:
    """Every (superseded row, replacement row) the ledger names since `since`,
    and the counts. Reads only."""
    marked = has_column(conn)
    counts: Counter = Counter()
    admitted = _events(conn, ADMITTED, since)
    out: list[dict] = []
    for ledger_id, ts, merged in _events(conn, MERGED, since):
        counts["merged_rows"] += 1
        session = merged.get("session_id")
        run = merged.get("supersedes_run_id")
        cols = "id, session_id, source" + (f", {COLUMN}" if marked else ", NULL")
        first = conn.execute(
            f"SELECT {cols} FROM turns WHERE run_id = ? AND role = 'user' "
            "ORDER BY id LIMIT 1", (str(run),)).fetchone() if run else None
        if first is None or first[1] != session:
            counts["no_first_row"] += 1
            continue
        seq = int(merged.get("fragment_seq") or 0)
        at = _epoch(ts)
        repl = next((a for a in admitted
                     if a[0] > ledger_id and a[2].get("session_id") == session
                     and int(a[2].get("merged_fragments") or 0) == seq
                     and _epoch(a[1]) - at <= REPLACE_WINDOW_S), None)
        by = int(repl[2].get("turn_id") or 0) if repl else 0
        ok = by and conn.execute(
            "SELECT 1 FROM turns WHERE id = ? AND role = 'user' AND session_id = ?",
            (by, session)).fetchone()
        if not ok or by <= int(first[0]):
            counts["no_replacement"] += 1
            continue
        his = str(first[2] or "") in HIS_SOURCES
        if first[3] is not None:
            counts["already_marked"] += 1
            continue
        counts["planned"] += 1
        counts[f"planned_session:{session}"] += 1
        counts["planned_his"] += int(his)
        out.append({"id": int(first[0]), "by": by, "ledger_id": ledger_id,
                    "session_id": session, "his": his})
    counts["containment_unmarked"] = containment_unmarked(conn, since, {p["id"] for p in out})
    return out, counts


def containment_unmarked(conn: sqlite3.Connection, since: str, planned: set[int]) -> int:
    """THE CROSS-CHECK, NEVER A SOURCE OF MARKS: consecutive pairs of his rows
    (same session) where the second contains the first and the first is
    NOT planned and NOT already marked -- the shape a merge leaves, here
    said on purpose (each run answered). These are what a containment rule
    would have struck wrongly."""
    marked = has_column(conn)
    rows = conn.execute(
        "SELECT id, session_id, text" + (f", {COLUMN}" if marked else ", NULL")
        + " FROM turns WHERE role = 'user' AND source IN (?, ?) AND ts >= ? ORDER BY id",
        (*HIS_SOURCES, since)).fetchall()
    n = 0
    for (a_id, a_s, a_raw, a_m), (_b_id, b_s, b_raw, _b_m) in zip(rows, rows[1:], strict=False):
        a_t, b_t = (a_raw or "").strip(), (b_raw or "").strip()
        if a_s == b_s and a_t and a_t in b_t and a_id not in planned and a_m is None:
            n += 1
    return n


def apply(conn: sqlite3.Connection, items: list[dict]) -> int:
    """Write the marks in one transaction; returns rows changed. Never a
    DELETE; a row already marked keeps its mark."""
    changed = 0
    conn.execute("BEGIN IMMEDIATE")
    try:
        for item in items:
            cur = conn.execute(
                f"UPDATE turns SET {COLUMN} = ? WHERE id = ? AND {COLUMN} IS NULL",
                (item["by"], item["id"]))
            changed += cur.rowcount
        conn.execute("COMMIT")
    except BaseException:
        conn.execute("ROLLBACK")
        raise
    return changed


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--db", type=Path, default=DB)
    ap.add_argument("--days", type=float, default=DAYS)
    ap.add_argument("--dry-run", action="store_true", help="count, write nothing")
    args = ap.parse_args(argv)
    if not args.db.exists():
        print(f"no store at {args.db}", file=sys.stderr)
        return 2
    now = _dt.datetime.now(_dt.UTC)
    since = _iso(now - _dt.timedelta(days=args.days))
    uri = f"file:{args.db}" + ("?mode=ro" if args.dry_run else "")
    conn = sqlite3.connect(uri, uri=True, isolation_level=None)
    conn.execute("PRAGMA busy_timeout = 10000")
    if not args.dry_run and not has_column(conn):
        print("turns has no superseded_by: migration 0029 is not applied; "
              "run this after the restart that applies it", file=sys.stderr)
        return 2
    items, counts = plan(conn, since)
    print(f"now: {_iso(now)}  since: {since}  db: {args.db}"
          f"  column: {'present' if has_column(conn) else 'ABSENT (dry run only)'}")
    for key in sorted(counts):
        print(f"{key}: {counts[key]}")
    if args.dry_run:
        print("dry run: nothing written")
        return 0
    written = apply(conn, items)
    print(f"written: {written}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
