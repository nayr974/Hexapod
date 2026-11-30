#!/usr/bin/env python3
"""Brief 706: retire the false rhythm baseline and relearn his last 28 days, ONCE.

Run by the worker at landing, after the restart that publishes 705 and 706.
`--dry-run` IS THE DEFAULT: it reads the store read-only, prints every count,
and writes nothing; `--apply` writes. Idempotent, one transaction, and nothing
is ever deleted.

WHY. `state.mind.rhythm_baseline` was last written 2026-10-12T20:29:58Z. It
folded three days (2026-09-11, 10-09, 10-10), each from perception rows that
were not presence samples, so every cell learned presence 0.0, and from
10-19 to 11-28 it raised 245 `presence_unexpected` deviations
(bench/705/09, bench/706/12). 705 fixed the fold's reader; this repairs the
data the old reader wrote.

(1) THE RETIRE. The live row is copied, byte for byte with its own `ts`,
`updated_at` and `writer`, to `mind.rhythm_baseline.retired-<YYYYMMDD>` (the
UTC date of its `updated_at`), and the live row starts EMPTY
(`days_folded` []), carrying `MARK` so a second run knows it is done. A
baseline under `rhythm.MIN_CLASS_DAYS` folded days of a class raises no
deviation for that class, so the empty one is silent until it has learned.

(2) THE CATCH-UP, after the retire, in the same transaction: his presence
REBUILT from perception's person rows, folded day by day over the last
`DAYS` local days (rule 149's cells, rule 150's fold, `mind.rhythm`'s own
functions), IF the rebuild agrees with the evidence:

  THE RULE (`presence_spans`). Walk perception's `person.enter`,
  `person.reappear`, `person.leave`, `tick_started` and `tick_stopped` rows in
  time order. An enter or reappear OPENS its `key` (an enter carrying
  `retired_from` hands that key's opening on to the new one); a leave CLOSES
  its key; a perception restart (`tick_started`/`tick_stopped`) closes every
  key; a key with no row of its own for `MAX_SILENT_S` has closed, AT ITS LAST
  ROW (planning, on 706's review: a silence is not presence; `MAX_SILENT_S` is
  only the gap that decides the key is gone). He is PRESENT at t when any key is open at t (the
  brain's own verdict, `residents.present_now`, is "anyone in the room").
  One sample per perception minute heartbeat (`tick_summary`, at its `to`),
  `camera_ok` its own, so a minute perception was not publishing is no sample
  and a dark camera's is not counted (rule 149).

  WHY THE SILENCE CLOSE. Perception's `tr:` tracks enter far more often than
  they leave (2026-11-03: 85 enters, 9 leaves), so a rule that waits for a
  leave holds phantom keys open for days (80.8 h from 2026-11-01 21:22 local
  in this store). `MAX_SILENT_S` is above the longest silence any CONFIRMED
  leave ended: 3,473 s over 1,510 leaves, 2026-11-01 to 11-28 (bench/706/08).

  THE CHECK (`check`). Minute by minute against what else saw the room: the
  presence samples (705's `presence_sample` rows, when any exist), and the
  gate's room read (`gateway` `kind=gate`, `detail.addressing.room`, written
  since 2026-11-26: `present` vs `nobody-visible`). A minute whose own reads
  disagree among themselves is not counted.

  THE BOUND. `DISAGREE_BOUND` 0.10 of checked minutes, per source, judged only
  on `MIN_CHECK_MINUTES` or more. 0.10 sits under the nearer deviation edge
  (`PRESENCE_UNEXPECTED_BELOW` 0.15, `1 - ABSENCE_UNEXPECTED_ABOVE` 0.15): a
  day mis-read on up to a tenth of its minutes cannot carry an hour he is
  never in past 0.15, nor one he is always in under 0.85. 100 minutes so one
  minute moves the rate by at most a tenth of the bound. BEYOND THE BOUND, OR
  WITH NO SOURCE TO JUDGE BY, NOTHING IS FOLDED: the retire stands and the
  baseline learns from the presence samples, night by night.

A day that already has presence samples is left to the nightly (real
evidence beats a rebuild); a day already folded is never folded twice (rule
152).

USAGE
    tools/rhythm_relearn.py [--db PATH] [--days 28] [--apply] [--now EPOCH]
"""

from __future__ import annotations

import argparse
import bisect
import datetime as _dt
import json
import sqlite3
import sys
import time
from collections import defaultdict
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parents[1]
if str(REPO / "mind" / "src") not in sys.path:
    sys.path.insert(0, str(REPO / "mind" / "src"))

from mind.common import DEFAULT_TZ, epoch, iso, local_date  # noqa: E402

from mind import rhythm  # noqa: E402

DB = Path.home() / ".local/share/hexapod/hexapod.db"
DAYS = 28
#: See the docstring: above the longest silence a confirmed leave ended.
MAX_SILENT_S = 3600.0
DISAGREE_BOUND = 0.10
MIN_CHECK_MINUTES = 100
#: The live baseline's mark that the retire is done (and what the catch-up did).
MARK = "relearn_706"
WRITER = "tools.rhythm_relearn"
RETIRED_INFIX = ".retired-"
#: `perception/room.py` and `people.py`'s event names; the heartbeat; the gate's.
OPENS = ("person.enter", "person.reappear")
CLOSES = ("person.leave",)
RESTARTS = ("tick_started", "tick_stopped")
HEARTBEAT = "tick_summary"
GATE_ROOM = {"present": True, "nobody-visible": False}


# ------------------------------------------------------------ the rule


def presence_spans(rows: list[tuple[float, dict]], *, end: float,
                   close_after: float = 0.0) -> list[tuple[float, float]]:
    """THE RULE (module docstring), over `(at, payload)` rows: merged spans.

    A key silent for more than `MAX_SILENT_S` closes at its last row plus
    `close_after`: 0, the rule. `MAX_SILENT_S` is the first build's choice,
    kept only so bench/706/19 can give the agreement both ways. A key still
    inside `MAX_SILENT_S` of `end` is open at `end`."""
    open_: dict[str, tuple[float, float]] = {}
    spans: list[tuple[float, float]] = []

    def close(key: str, at: float) -> None:
        start, _ = open_.pop(key)
        if at > start:
            spans.append((start, at))

    for at, row in sorted(rows, key=lambda r: r[0]):
        for key, (_start, last) in list(open_.items()):
            if at - last > MAX_SILENT_S:
                close(key, last + close_after)
        event, key = row.get("event"), row.get("key")
        if event in RESTARTS:
            for k in list(open_):
                close(k, at)
        elif event in OPENS and key:
            was = row.get("retired_from")
            if was and was in open_ and key not in open_:
                start, _ = open_.pop(was)
                open_[key] = (start, at)
            elif key in open_:
                open_[key] = (open_[key][0], at)
            else:
                open_[key] = (at, at)
            if was and was in open_ and was != key:
                close(was, at)
        elif event in CLOSES and key in open_:
            close(key, at)
    for key, (_start, last) in list(open_.items()):
        close(key, last + close_after if end - last > MAX_SILENT_S else end)
    merged: list[list[float]] = []
    for start, stop in sorted(spans):
        if merged and start <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], stop)
        else:
            merged.append([start, stop])
    return [(a, b) for a, b in merged]


class Presence:
    """`at(t)`: inside a span, ends included."""

    def __init__(self, spans: list[tuple[float, float]]) -> None:
        self.spans = spans
        self.starts = [s for s, _ in spans]

    def at(self, t: float) -> bool:
        k = bisect.bisect_right(self.starts, t) - 1
        return k >= 0 and t <= self.spans[k][1]


# ------------------------------------------------------------ the reads


def _events(conn: sqlite3.Connection, source: str, events: tuple[str, ...],
            since: str, until: str) -> list[tuple[float, dict]]:
    """`(at, payload)` by the event index; `at` is the payload's own instant."""
    out: list[tuple[float, dict]] = []
    for event in events:
        rows = conn.execute(
            "SELECT ts, json FROM ledger INDEXED BY ledger_source_event_id "
            "WHERE source = ? AND json_extract(json, '$.event') = ? AND ts >= ? AND ts < ?",
            (source, event, since, until)).fetchall()
        for ts, raw in rows:
            payload = json.loads(raw)
            when = epoch(payload.get("to") if event == HEARTBEAT
                         else payload.get("at") or payload.get("ts")) or epoch(ts)
            if when is not None:
                out.append((when, payload))
    return out


def _gate_reads(conn: sqlite3.Connection, since: str, until: str) -> list[tuple[float, bool]]:
    rows = conn.execute(
        "SELECT ts, json_extract(json, '$.detail.addressing.room') FROM ledger "
        "WHERE source = 'gateway' AND ts >= ? AND ts < ? "
        "AND json_extract(json, '$.kind') = 'gate'", (since, until)).fetchall()
    return [(epoch(ts), GATE_ROOM[room]) for ts, room in rows
            if room in GATE_ROOM and epoch(ts) is not None]


def _sample_reads(rows: list[tuple[float, dict]]) -> list[tuple[float, bool]]:
    from mind.drives import PRESENCE_SAMPLE_PRESENT

    return [(at, bool(p[PRESENCE_SAMPLE_PRESENT])) for at, p in rows
            if isinstance(p.get(PRESENCE_SAMPLE_PRESENT), bool) and p.get("camera_ok") is not False]


def check(reads: list[tuple[float, bool]], present: Presence) -> dict[str, Any]:
    """Minutes where `reads` and the rebuild disagree, of the minutes counted."""
    minutes: dict[int, list[tuple[bool, bool]]] = defaultdict(list)
    for at, said in reads:
        minutes[int(at // 60)].append((said, present.at(at)))
    counted = disagree = mixed = 0
    for pairs in minutes.values():
        if len({said for said, _ in pairs}) > 1:
            mixed += 1
            continue
        counted += 1
        disagree += int(any(said != rebuilt for said, rebuilt in pairs))
    return {"minutes": counted, "disagree": disagree, "mixed": mixed,
            "rate": round(disagree / counted, 4) if counted else None,
            "judged": counted >= MIN_CHECK_MINUTES}


def refusal(checks: dict[str, dict[str, Any]]) -> str | None:
    judged = {name: c for name, c in checks.items() if c["judged"]}
    if not judged:
        seen = ", ".join(f"{n} {c['minutes']}" for n, c in checks.items())
        return f"no source with {MIN_CHECK_MINUTES} checked minutes ({seen})"
    over = [f"{n} {c['disagree']}/{c['minutes']} = {c['rate']}" for n, c in judged.items()
            if c["rate"] > DISAGREE_BOUND]
    return f"disagrees beyond {DISAGREE_BOUND}: " + "; ".join(over) if over else None


# ------------------------------------------------------------ the plan


def _day_start(day: _dt.date, tz: str) -> float:
    from zoneinfo import ZoneInfo

    return _dt.datetime.combine(day, _dt.time(0), ZoneInfo(tz)).timestamp()


def retired_key(updated_at: str) -> str:
    return f"{rhythm.BASELINE_STATE}{RETIRED_INFIX}{str(updated_at)[:10].replace('-', '')}"


def plan(conn: sqlite3.Connection, *, now: float, days: int = DAYS,
         tz: str = DEFAULT_TZ, close_after: float = 0.0) -> dict[str, Any]:
    """Everything the run would do, read-only."""
    row = conn.execute("SELECT key, ts, updated_at, writer, json FROM state WHERE key = ?",
                       (rhythm.BASELINE_STATE,)).fetchone()
    retire: dict[str, Any]
    if row is None:
        baseline = rhythm.empty_baseline()
        retire = {"action": "no live baseline", "to": None}
    else:
        live = json.loads(row[4])
        if isinstance(live, dict) and MARK in live:
            baseline = live
            retire = {"action": "already retired", "to": live[MARK].get("retired_to")}
        else:
            key = retired_key(row[2])
            held = conn.execute("SELECT json FROM state WHERE key = ?", (key,)).fetchone()
            if held is not None and held[0] != row[4]:
                raise SystemExit(f"refused: {key} already holds a different row")
            baseline = rhythm.empty_baseline()
            retire = {"action": "retire", "to": key, "row": row,
                      "days_folded": list((live or {}).get("days_folded") or []),
                      "cells": len((live or {}).get("cells_coarse") or {})}
    baseline.setdefault(MARK, {"by": "brief 706", "retired_to": retire["to"],
                               "rebuilt_days": []})

    today = _dt.date.fromisoformat(local_date(now, tz))
    window = [(today - _dt.timedelta(days=back)) for back in range(days, 0, -1)]
    first = _day_start(window[0], tz)
    since, until = iso(first - 86400.0), iso(now)
    person = _events(conn, "perception", OPENS + CLOSES + RESTARTS, since, until)
    beats = _events(conn, "perception", (HEARTBEAT,), iso(first), until)
    from mind.drives import PRESENCE_SAMPLE_EVENT

    samples_rows = _events(conn, "perception", (PRESENCE_SAMPLE_EVENT,), iso(first), until)
    present = Presence(presence_spans(person, end=now, close_after=close_after))
    checks = {"samples": check(_sample_reads(samples_rows), present),
              "gate": check(_gate_reads(conn, iso(first), until), present)}
    refused = refusal(checks)

    by_day: dict[str, list[rhythm.Sample]] = defaultdict(list)
    for at, beat in beats:
        ok = beat.get("camera_ok")
        by_day[local_date(at, tz)].append(rhythm.Sample(
            ts=at, present=present.at(at), camera_ok=ok if isinstance(ok, bool) else None))
    sampled_days = {local_date(at, tz) for at, _ in samples_rows}
    days_out: list[dict[str, Any]] = []
    folded: list[str] = []
    for day in (d.isoformat() for d in window):
        got = sorted(by_day.get(day, []), key=lambda s: s.ts)
        seen = [s for s in got if s.camera_ok is not False]
        entry = {"day": day, "heartbeats": len(got),
                 "present_minutes": sum(1 for s in seen if s.present)}
        if day in (baseline.get("days_folded") or []):
            entry["skip"] = "already folded"
        elif day in sampled_days:
            entry["skip"] = "has presence samples: the nightly folds it"
        elif not got:
            entry["skip"] = "no heartbeat: perception was not publishing"
        elif refused:
            entry["skip"] = "refused"
        else:
            cells = rhythm.day_cells(got, tz=tz)
            if not cells:
                entry["skip"] = "no cell"
            else:
                baseline = rhythm.fold_day(baseline, day, cells, now=now)
                baseline["samples_by_day"] = {**(baseline.get("samples_by_day") or {}),
                                              day: len(got)}
                folded.append(day)
        days_out.append(entry)
    if folded:
        mark = dict(baseline[MARK])
        mark["rebuilt_days"] = sorted({*mark.get("rebuilt_days", []), *folded})
        mark["check"] = checks
        baseline[MARK] = mark
    return {"retire": retire, "baseline": baseline,
            "catch_up": {"refused": refused, "check": checks, "folded": folded,
                         "days": days_out, "window": [window[0].isoformat(),
                                                      window[-1].isoformat()],
                         "person_rows": len(person), "spans": len(present.spans)}}


def _utcnow() -> str:
    return iso(time.time())


def write(conn: sqlite3.Connection, planned: dict[str, Any], *, now: float) -> dict[str, int]:
    """One transaction. Inserts the retired row, rewrites the live one, and
    appends one ledger row saying so. Never a DELETE."""
    retire, catch = planned["retire"], planned["catch_up"]
    if retire["action"] != "retire" and not catch["folded"]:
        return {"retired": 0, "live": 0, "ledger": 0}
    stamp = _utcnow()
    counts = {"retired": 0, "live": 0, "ledger": 0}
    conn.execute("BEGIN IMMEDIATE")
    try:
        if retire["action"] == "retire":
            key, ts, updated_at, writer, raw = retire["to"], *retire["row"][1:]
            if conn.execute("SELECT 1 FROM state WHERE key = ?", (key,)).fetchone() is None:
                conn.execute("INSERT INTO state (key, ts, updated_at, writer, json) "
                             "VALUES (?, ?, ?, ?, ?)", (key, ts, updated_at, writer, raw))
                counts["retired"] = 1
        body = json.dumps(planned["baseline"])
        cur = conn.execute("UPDATE state SET json = ?, updated_at = ?, writer = ? WHERE key = ?",
                           (body, stamp, WRITER, rhythm.BASELINE_STATE))
        if cur.rowcount == 0:
            conn.execute("INSERT INTO state (key, ts, updated_at, writer, json) "
                         "VALUES (?, ?, ?, ?, ?)", (rhythm.BASELINE_STATE, stamp, stamp,
                                                    WRITER, body))
        counts["live"] = 1
        conn.execute("INSERT INTO ledger (ts, writer, source, json) VALUES (?, ?, ?, ?)", (
            stamp, WRITER, rhythm.LEDGER_SOURCE, json.dumps({
                "event": "baseline_relearned", "at": now, "retire": retire["action"],
                "retired_to": retire["to"], "folded": catch["folded"],
                "refused": catch["refused"], "check": catch["check"]})))
        counts["ledger"] = 1
        conn.execute("COMMIT")
    except BaseException:
        conn.execute("ROLLBACK")
        raise
    return counts


def run(db: Path, *, apply: bool = False, now: float | None = None, days: int = DAYS,
        tz: str = DEFAULT_TZ) -> dict[str, Any]:
    now = time.time() if now is None else float(now)
    uri = f"file:{db}" + ("" if apply else "?mode=ro")
    conn = sqlite3.connect(uri, uri=True, isolation_level=None)
    try:
        conn.execute("PRAGMA busy_timeout = 10000")
        planned = plan(conn, now=now, days=days, tz=tz)
        planned["written"] = write(conn, planned, now=now) if apply else None
    finally:
        conn.close()
    return planned


def _print(report: dict[str, Any], *, db: Path, now: float, dry: bool) -> None:
    retire, catch = report["retire"], report["catch_up"]
    print(f"now: {iso(now)}  db: {db}  mode: {'DRY RUN (nothing written)' if dry else 'APPLY'}")
    print(f"retire: {retire['action']}  to: {retire['to']}"
          + (f"  old days_folded: {retire['days_folded']}  old cells: {retire['cells']}"
             if retire["action"] == "retire" else ""))
    print(f"rule: MAX_SILENT_S {MAX_SILENT_S}  bound: {DISAGREE_BOUND} of minutes, judged on "
          f">= {MIN_CHECK_MINUTES}  window: {catch['window']}  person rows: "
          f"{catch['person_rows']}  presence spans: {catch['spans']}")
    for name, c in catch["check"].items():
        print(f"check {name}: {json.dumps(c)}")
    print(f"refused: {catch['refused']}")
    for entry in catch["days"]:
        print("day: " + json.dumps(entry))
    print(f"folded: {len(catch['folded'])} {catch['folded']}")
    base = report["baseline"]
    print(f"live baseline after: days_folded {len(base.get('days_folded') or [])}  cells "
          f"{len(base.get('cells_coarse') or {})}  class days "
          f"wkdy {rhythm.class_days(base, 'wkdy')} wknd {rhythm.class_days(base, 'wknd')}")
    if report.get("written") is not None:
        print(f"written: {json.dumps(report['written'])}")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--db", type=Path, default=DB)
    ap.add_argument("--days", type=int, default=DAYS)
    ap.add_argument("--now", type=float, default=None, help="epoch; default the clock")
    ap.add_argument("--apply", action="store_true", help="write (default: a dry run)")
    args = ap.parse_args(argv)
    if not args.db.exists():
        print(f"no store at {args.db}", file=sys.stderr)
        return 2
    now = time.time() if args.now is None else args.now
    report = run(args.db, apply=args.apply, now=now, days=args.days)
    _print(report, db=args.db, now=now, dry=not args.apply)
    return 0


if __name__ == "__main__":
    sys.exit(main())
