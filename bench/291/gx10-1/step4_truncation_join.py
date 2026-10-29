#!/usr/bin/env python3
"""Brief 291 step 4: was any turn in the BEFORE table on a truncated clip?

The exclusion applied to the after window keys on `second_pass_clip_s`, which
task 297 only started writing at 15:30:14.415Z -- ABSENT for every row in the
before window. `second_pass_truncated` is older, so the before table can be
tested for THAT, and the test is run here rather than asserted.

The STT `turn_marks` row carries no `run_id`: it is joined to a turn by the
stamp its own marks give the final (`anchor_ts` + `marks_ms.final`), matched to
the turn's `ts` within a tolerance, and the MATCHED COUNT is printed first so
an unmatched turn is visible instead of silently clean.
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import sqlite3


def epoch(s):
    if not s:
        return None
    return dt.datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--csv", required=True)
    ap.add_argument("--since", required=True)
    ap.add_argument("--until", required=True)
    ap.add_argument("--tol", type=float, default=1.5)
    ap.add_argument("--db", default="/home/ryan/.local/share/hexapod/hexapod.db")
    a = ap.parse_args()
    conn = sqlite3.connect(f"file:{a.db}?mode=ro", uri=True)
    stt = []
    for ts, j in conn.execute(
            "SELECT ts, json FROM ledger WHERE source='gateway'"
            " AND json_extract(json,'$.event')='turn_marks'"
            " AND json_extract(json,'$.run_id') IS NULL"
            " AND ts>=? AND ts<? ORDER BY ts", (a.since, a.until)):
        d = json.loads(j)
        anchor = epoch(d.get("anchor_ts"))
        fin = (d.get("marks_ms") or {}).get("final")
        if anchor is None or fin is None:
            continue
        stt.append((anchor + fin / 1000.0, ts, d))
    turns = list(csv.DictReader(open(a.csv)))
    print(f"# STT turn_marks rows (no run_id) in [{a.since}, {a.until}): {len(stt)}")
    print(f"# turns of his in the csv: {len(turns)}   tolerance {a.tol}s")
    matched = unmatched = 0
    flagged = []
    for r in turns:
        t = epoch(r["turn_ts"])
        best = None
        for fin_e, ts, d in stt:
            dd = abs(fin_e - t)
            if dd <= a.tol and (best is None or dd < best[0]):
                best = (dd, ts, d)
        if best is None:
            unmatched += 1
            print(f"#   UNMATCHED turn {r['turn_ts']} run={r['run_id']}")
            continue
        matched += 1
        _dd, ts, d = best
        trunc = d.get("second_pass_truncated")
        clip = d.get("second_pass_clip_s")
        lead = d.get("second_pass_lead_s")
        if trunc:
            flagged.append((r["turn_ts"], r["run_id"], ts, trunc, clip, lead))
    print(f"# MATCHED {matched} of {len(turns)}; UNMATCHED {unmatched}"
          " (an unmatched turn is untested, not clean)")
    print(f"# second_pass_clip_s present on any matched row: "
          f"{sum(1 for _f, ts, d in stt if d.get('second_pass_clip_s') is not None)}"
          f" of {len(stt)} STT rows in the window")
    print(f"# truncated=1 among the matched turns: {len(flagged)}")
    for row in flagged:
        print("#   ", row)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
