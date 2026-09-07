#!/usr/bin/env python3
"""Task 21 A.2: the scheduler's job table, and the two new `weekly:` jobs.

The token is read IN PROCESS from ~/.config/hexapod/brain.env and is never
printed, logged or written to a file. Read-only: one GET on /api/jobs, plus a
`mode=ro` read of the store's own `jobs` table for the stamp keys.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import pathlib
import sqlite3
import sys
import urllib.request

REPO = pathlib.Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO / "mind/src"))
from mind.nightly import stamp_name, week_of  # noqa: E402

ENV = pathlib.Path.home() / ".config/hexapod/brain.env"
STORE = pathlib.Path.home() / ".local/share/hexapod/hexapod.db"


def token() -> str:
    for line in ENV.read_text(encoding="utf-8").splitlines():
        if line.startswith("CONSOLE_TOKEN="):
            return line.split("=", 1)[1].strip().strip('"').strip("'")
    return os.environ.get("CONSOLE_TOKEN", "")


def main() -> int:
    now = dt.datetime.now(dt.UTC)
    print(f"# task 21 A.2: the job table  {now.isoformat(timespec='seconds')}")
    tok = token()
    print(f"# CONSOLE_TOKEN read in process from {ENV} "
          f"({'present' if tok else 'ABSENT'}, {len(tok)} chars, never printed)")

    req = urllib.request.Request("http://127.0.0.1:18792/api/jobs",
                                 headers={"Authorization": f"Bearer {tok}"})
    with urllib.request.urlopen(req, timeout=10) as fh:
        body = json.load(fh)
    del tok
    rows = body.get("jobs") if isinstance(body, dict) else body
    rows = rows or []
    print(f"# GET /api/jobs -> {len(rows)} row(s)")

    stamps = [r for r in rows if str(r.get("key", "")).startswith(("nightly:", "weekly:"))]
    specs = [r for r in rows if r not in stamps]
    print()
    print("## the scheduler's specs (not stamps)")
    print("| job | schedule | last status | next fire |")
    print("|---|---|---|---|")
    for r in sorted(specs, key=lambda r: str(r.get("key"))):
        print("| `%s` | %s | %s | %s |" % (
            r.get("key"), r.get("schedule") or r.get("spec") or "-",
            r.get("last_status") or "-",
            r.get("next_fire") or "-"))

    print()
    print(f"## stamp rows in the listing: {len(stamps)}")
    weekly = [r for r in stamps if str(r.get("key")).startswith("weekly:")]
    nightly = [r for r in stamps if str(r.get("key")).startswith("nightly:")]
    print(f"  nightly: {len(nightly)}   weekly: {len(weekly)}")
    for r in weekly:
        print("  " + json.dumps(r, sort_keys=True))

    # --- the keys the two weekly faculties will stamp, from the store -------
    print()
    print("## the two `weekly:` faculties and the Sunday they key on")
    con = sqlite3.connect(f"file:{STORE}?mode=ro", uri=True)
    have = {k for (k,) in con.execute(
        "select key from jobs where key like 'weekly:%'")}
    n_nightly = con.execute(
        "select count(*) from jobs where key like 'nightly:%'").fetchone()[0]
    n_jobs = con.execute("select count(*) from jobs").fetchone()[0]
    con.close()
    print(f"jobs rows in the store: {n_jobs} total, {n_nightly} `nightly:`, "
          f"{len(have)} `weekly:`")
    print()
    print("| faculty | cadence | order | window's target date | `week_of` | "
          "stamp key | in the store now |")
    print("|---|---|---|---|---|---|---|")
    today = dt.date(2026, 9, 7)
    for target, label in ((dt.date(2026, 9, 6), "the window that ran (target 2026-09-06)"),
                          (dt.date(2026, 9, 7), "tonight's window (2026-09-08 01:45 local)"),
                          (dt.date(2026, 9, 13), "the first real Sunday (window 2026-09-14 01:45)")):
        for name, order in (("eras", 118), ("reflect", 120)):
            key = stamp_name(name, target, cadence="weekly")
            print("| `%s` | weekly | %d | %s -- %s | %s (%s) | `%s` | %s |" % (
                name, order, target, label, week_of(target),
                week_of(target).strftime("%A"), key,
                "yes" if key in have else "**no**"))
    print()
    print("next Sunday from %s: %s" % (today, today + dt.timedelta(
        days=(6 - today.weekday()) % 7 or 7)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
