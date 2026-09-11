#!/usr/bin/env python3
"""Task 30 Part B.3: what the gates dropped, what killed the aborted runs, and
the short turns that were answered beside the long ones that were not.

READ-ONLY, and structurally so: the database is opened `file:...?mode=ro` and
the connection is never handed a statement that is not a SELECT. It is meant to
be run against the live store while the brain is serving Ryan's robot, which is
why it touches nothing -- SQLite WAL makes a reader safe, and this reader
cannot write even by accident (`deploy/brain.service`: "WAL means a reader is
fine").

Stdlib only, so it runs on the box's `python3` as well as under `uv run`.

WHAT IT PRINTS, and why each is a list and not a number:

1. **Null-run turns by gate and reason.** Every turn that ended without a run,
   grouped by the deciding gate's own name and its own reason string, and then
   the rows themselves -- timestamp, session, the transcript's characters and
   words, `n_present` and whether it was fresh, and the `turn_marks` row it
   joins to. A count is not evidence; the list is.
2. **Aborted runs by `why`.** The same shape over `run_aborted`, split by
   whether the run had already begun streaming, because "the reply died before
   it started" and "the reply died mid-sentence" are different faults with the
   same terminal.
3. **The ten shortest transcripts that WERE answered, against the ten longest
   that were NOT.** The answered side comes from the `turns` table and carries
   its text. The dropped side carries only its length: a dropped turn persists
   no `turns` row -- "no run, nothing persisted" (`engine.py:239`) -- so the
   words themselves were never stored anywhere and the comparison is by
   length, which is the comparison the question is about.

It also reports **coverage**: `turn_marks` rows in the window with a null run
id and no `turn_null_run` row naming them. Rows written before this task
existed are all of them, which is the expected answer until the live day; a
non-zero count afterwards is a path that still ends a turn in silence.

USAGE

    python3 bench/30/gx10-1/null_run_report.py --self-check
    python3 bench/30/gx10-1/null_run_report.py --day 2026-09-12
    python3 bench/30/gx10-1/null_run_report.py --since 2026-09-06 --until 2026-09-12
    python3 bench/30/gx10-1/null_run_report.py --day 2026-09-12 --format json

`--self-check` proves the store is readable, names the schema and the row
counts this report will read, and prints nothing that could be mistaken for a
result. Use it before the live day; use the report itself only on the day's own
data, and record the command with the output (CLAUDE.md).
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import sqlite3
import sys
from collections import Counter, defaultdict
from typing import Any

DEFAULT_DB = "~/.local/share/hexapod/hexapod.db"

#: `docs/contracts/store.md`: the `ledger` source both rows are written under.
SOURCE = "gateway"
NULL_RUN_EVENT = "turn_null_run"
ABORTED_EVENT = "run_aborted"
MARKS_EVENT = "turn_marks"

WIDTH = 78


# --------------------------------------------------------------- the reader


def connect(path: str) -> sqlite3.Connection:
    """Open the store read-only. A missing file is an error, not an empty report."""
    full = os.path.abspath(os.path.expanduser(path))
    if not os.path.exists(full):
        raise SystemExit(f"no store at {full}")
    conn = sqlite3.connect(f"file:{full}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    return conn


def window(args: argparse.Namespace) -> tuple[str, str]:
    """The half-open UTC window as two ISO prefixes, inclusive of both days."""
    if args.day:
        return args.day, args.day
    since = args.since or "0000-00-00"
    until = args.until or dt.datetime.now(dt.UTC).date().isoformat()
    return since, until


def ledger_rows(conn: sqlite3.Connection, event: str, since: str, until: str) -> list[dict]:
    sql = (
        "SELECT id, ts, json FROM ledger "
        "WHERE source = ? AND json_extract(json, '$.event') = ? "
        "AND substr(ts, 1, 10) BETWEEN ? AND ? "
        "ORDER BY id ASC"
    )
    out = []
    for row in conn.execute(sql, (SOURCE, event, since, until)):
        try:
            payload = json.loads(row["json"])
        except (TypeError, ValueError):
            continue
        if isinstance(payload, dict):
            payload["_id"] = row["id"]
            payload["_ts"] = row["ts"]
            out.append(payload)
    return out


def answered_turns(conn: sqlite3.Connection, since: str, until: str) -> list[dict]:
    """The user turns of the window that DID become a run, with their text."""
    sql = (
        "SELECT id, ts, session_id, run_id, text FROM turns "
        "WHERE role = 'user' AND run_id IS NOT NULL AND text IS NOT NULL "
        "AND substr(ts, 1, 10) BETWEEN ? AND ? "
        "ORDER BY id ASC"
    )
    return [dict(r) for r in conn.execute(sql, (since, until))]


# --------------------------------------------------------------- formatting


def rule(title: str) -> str:
    return f"\n{title}\n{'-' * min(WIDTH, len(title))}"


def short(value: Any, n: int = 46) -> str:
    text = " ".join(str(value or "").split())
    return text if len(text) <= n else text[: n - 1] + "…"


def median(values) -> float:
    """The median of the values that are numbers, or 0. Results 28 reported the
    dropped turns' median at four words, and this is the column that answers
    whether that is still true."""
    nums = sorted(float(v) for v in values if isinstance(v, (int, float)))
    if not nums:
        return 0.0
    mid = len(nums) // 2
    return nums[mid] if len(nums) % 2 else (nums[mid - 1] + nums[mid]) / 2.0


def freshness(row: dict) -> str:
    """`n_present` is only half a fact without whether it was read or guessed."""
    n = row.get("n_present")
    if row.get("n_present_fresh"):
        age = row.get("room_age_s")
        return f"{n} (fresh{'' if age is None else f', {age:.0f}s old'})"
    return f"{n} (blind fallback)"


def breakdown(rows: list[dict], *keys: str) -> list[tuple[tuple, int]]:
    """Counts by the FULL values, never a truncated key.

    Truncating the key would merge two different reasons into one line, which
    is the same class of mistake as recording the effect instead of the cause.
    The floor gate's reason carries its own arithmetic (`A=... theta=...
    margin=...`) and is therefore near-unique per turn -- that is a true fact
    about that gate and the reason the by-gate roll-up above it exists.
    """
    counts: Counter = Counter(tuple(str(r.get(k) or "") for k in keys) for r in rows)
    return counts.most_common()


# ----------------------------------------------------------------- sections


def section_null_runs(rows: list[dict], limit: int) -> list[str]:
    out = [rule("1. TURNS THAT PRODUCED NO RUN, BY GATE AND REASON")]
    if not rows:
        out.append("  (none in the window)")
        return out
    out.append(f"  {len(rows)} turn(s) ended without a run.\n")
    out.append("  by gate:")
    out.append(f"  {'count':>5}  {'gate':<34}  {'chars p50':>9}  {'words p50':>9}")
    per_gate: dict[str, list[dict]] = defaultdict(list)
    for row in rows:
        per_gate[str(row.get("gate") or "?")].append(row)
    for gate in sorted(per_gate, key=lambda g: -len(per_gate[g])):
        group = per_gate[gate]
        out.append(
            f"  {len(group):>5}  {gate:<34}  "
            f"{median(r.get('transcript_chars') for r in group):>9}  "
            f"{median(r.get('transcript_words') for r in group):>9}"
        )

    out.append("\n  by gate and reason (the gate's own reason string, in full):")
    for (gate, reason), count in breakdown(rows, "gate", "reason"):
        out.append(f"  {count:>5}  {gate}")
        out.append(f"         {reason}")

    out.append("\n  the rows themselves (a count is not evidence; the list is):")
    out.append(
        f"  {'ledger':>7}  {'when':<24}  {'gate':<30}  {'chars':>5} {'words':>5}  "
        f"{'n_present':<22}  marks"
    )
    for row in rows[:limit]:
        out.append(
            f"  {row['_id']:>7}  {short(row['_ts'], 24):<24}  {short(row.get('gate'), 30):<30}  "
            f"{row.get('transcript_chars', 0):>5} {row.get('transcript_words', 0):>5}  "
            f"{freshness(row):<22}  {row.get('turn_marks_id')}"
        )
    if len(rows) > limit:
        out.append(f"  ... {len(rows) - limit} more (raise --rows)")
    return out


def section_aborts(rows: list[dict], limit: int) -> list[str]:
    out = [rule("2. ABORTED RUNS, BY WHY")]
    if not rows:
        out.append("  (none in the window)")
        return out
    streamed = sum(1 for r in rows if r.get("streamed"))
    out.append(
        f"  {len(rows)} aborted run(s); {streamed} had begun streaming, "
        f"{len(rows) - streamed} had not.\n"
    )
    per: dict[str, list[dict]] = defaultdict(list)
    for row in rows:
        per[str(row.get("why"))].append(row)
    out.append(f"  {'count':>5}  {'why':<18}  {'streamed':>8}  reasons seen")
    for reason_key in sorted(per, key=lambda k: -len(per[k])):
        group = per[reason_key]
        seen = sorted({str(r.get("reason") or "") for r in group})
        out.append(
            f"  {len(group):>5}  {reason_key:<18}  "
            f"{sum(1 for r in group if r.get('streamed')):>8}  {short(', '.join(seen), 32)}"
        )

    out.append("\n  the rows themselves:")
    out.append(
        f"  {'when':<24}  {'run':<14}  {'why':<16}  {'reason':<18}  "
        f"{'streamed':<8} {'deltas':>6} {'chars':>6}"
    )
    for row in rows[:limit]:
        out.append(
            f"  {short(row['_ts'], 24):<24}  {short(row.get('run_id'), 14):<14}  "
            f"{short(row.get('why'), 16):<16}  {short(row.get('reason'), 18):<18}  "
            f"{str(bool(row.get('streamed'))):<8} {row.get('deltas', 0):>6} "
            f"{row.get('chars', 0):>6}"
        )
    if len(rows) > limit:
        out.append(f"  ... {len(rows) - limit} more (raise --rows)")
    return out


def section_lengths(answered: list[dict], dropped: list[dict], top: int) -> list[str]:
    out = [rule(f"3. THE {top} SHORTEST ANSWERED, AGAINST THE {top} LONGEST NOT ANSWERED")]
    shortest = sorted(answered, key=lambda r: (len(r["text"] or ""), r["id"]))[:top]
    longest = sorted(
        dropped, key=lambda r: (-int(r.get("transcript_chars") or 0), r["_id"])
    )[:top]

    out.append("\n  answered (the `turns` row, so the words survive):")
    if not shortest:
        out.append("    (none in the window)")
    else:
        out.append(f"    {'chars':>5} {'words':>5}  {'when':<24}  transcript")
        for row in shortest:
            text = row["text"] or ""
            out.append(
                f"    {len(text):>5} {len(text.split()):>5}  {short(row['ts'], 24):<24}  "
                f"{short(text, 40)}"
            )

    out.append("\n  not answered (no `turns` row exists, so only the length survives):")
    if not longest:
        out.append("    (none in the window)")
    else:
        out.append(
            f"    {'chars':>5} {'words':>5}  {'when':<24}  {'gate':<28}  reason"
        )
        for row in longest:
            out.append(
                f"    {row.get('transcript_chars', 0):>5} "
                f"{row.get('transcript_words', 0):>5}  {short(row['_ts'], 24):<24}  "
                f"{short(row.get('gate'), 28):<28}  {short(row.get('reason'), 30)}"
            )

    if shortest and longest:
        out.append(
            f"\n  shortest answered: {len(shortest[0]['text'] or '')} chars; "
            f"longest not answered: {longest[0].get('transcript_chars')} chars."
        )
    return out


def section_coverage(marks: list[dict], nulls: list[dict]) -> list[str]:
    """Null-run `turn_marks` rows nothing explains. The hole, measured."""
    named = {r.get("turn_marks_id") for r in nulls if r.get("turn_marks_id") is not None}
    orphan = [
        m for m in marks
        if m.get("run_id") is None and m.get("drive") and m["_id"] not in named
    ]
    unexplained = [m for m in marks if m.get("run_id") is None and m["_id"] not in named]
    out = [rule("4. COVERAGE")]
    out.append(f"  {len(marks)} turn_marks row(s) in the window.")
    out.append(f"  {sum(1 for m in marks if m.get('run_id') is None)} carry a null run id.")
    out.append(f"  {len(named)} of those are named by a turn_null_run row.")
    out.append(
        f"  {len(unexplained)} are not -- but a `drive=0` socket's row carries a null run id "
        "because the run is the Pi's, over /robot, not because the turn was dropped."
    )
    out.append(f"  {len(orphan)} of the unexplained are `drive=1` rows, which is the real hole.")
    return out


# --------------------------------------------------------------- self-check


def self_check(conn: sqlite3.Connection, path: str) -> int:
    """Prove the store is readable and name what this report would read.

    Deliberately NOT the report: the brief keeps the numbers for the live day,
    and a self-check that prints a breakdown is a result by another name.
    """
    print(f"store        {os.path.abspath(os.path.expanduser(path))}")
    mode = conn.execute("PRAGMA query_only").fetchone()
    journal = conn.execute("PRAGMA journal_mode").fetchone()
    # `PRAGMA query_only` reports the *pragma*, which `mode=ro` does not set;
    # the authority on read-only is the URI flag, and the write probe below is
    # the proof. Both are printed so the record shows which is which.
    print(f"query_only   {mode[0] if mode else '?'}   (pragma; mode=ro is the flag that binds)")
    print(f"journal_mode {journal[0] if journal else '?'}")

    tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    for needed in ("ledger", "turns", "runs"):
        print(f"table        {needed:<8} {'present' if needed in tables else 'MISSING'}")

    print("\nrows this report reads, by event (whole store, not a window):")
    for event in (NULL_RUN_EVENT, ABORTED_EVENT, MARKS_EVENT):
        n = conn.execute(
            "SELECT count(*) FROM ledger WHERE source = ? "
            "AND json_extract(json, '$.event') = ?",
            (SOURCE, event),
        ).fetchone()[0]
        print(f"  ledger json.event = {event:<14} {n:>7}")
    runs = conn.execute("SELECT count(*) FROM runs WHERE state = 'ABORTED'").fetchone()[0]
    turns = conn.execute(
        "SELECT count(*) FROM turns WHERE role = 'user' AND run_id IS NOT NULL"
    ).fetchone()[0]
    print(f"  runs state = ABORTED             {runs:>7}")
    print(f"  turns role = user, with a run    {turns:>7}")

    try:
        conn.execute("CREATE TABLE _write_probe (x)")
    except sqlite3.OperationalError as exc:
        print(f"\nwrite probe  refused, as it must: {exc}")
    else:  # pragma: no cover - would mean the ro flag did not take
        raise SystemExit("FAIL: the connection accepted a write")

    print("\nself-check ok. No report was produced and nothing was written.")
    return 0


# ------------------------------------------------------------------- main


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Task 30 Part B.3: null-run turns, aborted runs, and the length comparison.",
    )
    parser.add_argument("--db", default=DEFAULT_DB, help=f"store path (default {DEFAULT_DB})")
    parser.add_argument("--day", help="one UTC day, YYYY-MM-DD")
    parser.add_argument("--since", help="first UTC day, YYYY-MM-DD")
    parser.add_argument("--until", help="last UTC day, YYYY-MM-DD (default today)")
    parser.add_argument("--top", type=int, default=10, help="the N of section 3 (default 10)")
    parser.add_argument("--rows", type=int, default=200, help="rows listed per section")
    parser.add_argument("--format", choices=("text", "json"), default="text")
    parser.add_argument(
        "--self-check", action="store_true",
        help="prove the store is readable and name the rows; print no report",
    )
    parser.add_argument(
        "--dry-run", action="store_true", dest="self_check",
        help="alias for --self-check",
    )
    args = parser.parse_args(argv)

    conn = connect(args.db)
    try:
        if args.self_check:
            return self_check(conn, args.db)

        since, until = window(args)
        nulls = ledger_rows(conn, NULL_RUN_EVENT, since, until)
        aborts = ledger_rows(conn, ABORTED_EVENT, since, until)
        marks = ledger_rows(conn, MARKS_EVENT, since, until)
        answered = answered_turns(conn, since, until)

        if args.format == "json":
            json.dump(
                {
                    "window": {"since": since, "until": until},
                    "null_runs": nulls,
                    "aborted": aborts,
                    "answered": answered,
                },
                sys.stdout,
                indent=2,
                default=str,
            )
            print()
            return 0

        print(f"task 30 Part B.3 -- {os.path.abspath(os.path.expanduser(args.db))}")
        print(f"window {since} .. {until} (UTC days, inclusive)")
        for section in (
            section_null_runs(nulls, args.rows),
            section_aborts(aborts, args.rows),
            section_lengths(answered, nulls, args.top),
            section_coverage(marks, nulls),
        ):
            print("\n".join(section))
        return 0
    finally:
        conn.close()


if __name__ == "__main__":
    raise SystemExit(main())
