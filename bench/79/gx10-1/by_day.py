#!/usr/bin/env python3
"""TASK 79 -- is the lie's rate a property of the history or of today?

`count.py` gives one rate over 16 days. A rate that is not stable over time is
two populations read as one (CLAUDE.md, the grouping rule), and the question
the fix is judged on is TODAY's. Same reader, same joins, split by the day of
the run's terminal, live session only.
"""
from __future__ import annotations

import json
import sys
from collections import defaultdict

sys.path.insert(0, ".")
import sqlite3  # noqa: E402
import statistics

import count as C  # noqa: E402

conn = sqlite3.connect(C.DB, uri=True)
conn.row_factory = sqlite3.Row
terminals = {r["run_id"]: (r["ts"], r["state"]) for r in conn.execute(
    "SELECT run_id, state, min(ts) ts FROM runs WHERE state IN "
    "('FINAL','ABORTED','ERROR','SILENT') GROUP BY run_id")}
days = defaultdict(lambda: {"replies": 0, "lied": 0, "held_s": []})
for tr in conn.execute("SELECT ts, json FROM ledger WHERE source='gateway' "
                       "AND json LIKE '%\"tts_trace\"%' ORDER BY id"):
    d = json.loads(tr["json"])
    if d.get("event") != "tts_trace" or not d.get("driven"):
        continue
    if (d.get("session_id") or "") != C.LIVE_SESSION:
        continue
    run_id, t0 = d.get("run_id"), d.get("t0_ts")
    if not run_id or not t0 or run_id not in terminals:
        continue
    totals = d.get("totals") or {}
    first_ms, last_ms = totals.get("t_first_chunk_ms"), totals.get("t_last_sent_ms")
    if first_ms is None:
        continue
    terminal_ts = terminals[run_id][0]
    terminal = C.iso(terminal_ts).timestamp()
    t0s = C.iso(t0).timestamp()
    day = terminal_ts[:10]
    bucket = days[day]
    bucket["replies"] += 1
    if t0s + first_ms / 1000.0 > terminal:
        bucket["lied"] += 1
        if last_ms is not None:
            bucket["held_s"].append(round(t0s + last_ms / 1000.0 - terminal, 3))

print(f"{'day':12} {'driven':>7} {'lied':>5} {'share':>7} {'held p50':>9} {'held max':>9}")
for day in sorted(days):
    b = days[day]
    held = b["held_s"]
    print(f"{day:12} {b['replies']:7d} {b['lied']:5d} "
          f"{b['lied']/b['replies']:7.3f} "
          f"{(statistics.median(held) if held else 0):9.3f} "
          f"{(max(held) if held else 0):9.3f}")
