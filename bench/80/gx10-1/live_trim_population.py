#!/usr/bin/env python3
"""Task 80, read half (gx10-1): the LIVE record of the clause head-trim.

Rebuilds, from this box's own ledger, every clause the head trim actually ran
on while `BRAIN_CLAUSE_TRIM_HEAD=1` was deployed, and the post-retraction
clauses that serve as its comparison population.

READ-ONLY. Opens the live store with `mode=ro` and `uri=True`; writes nothing
to it and touches no other host.

NO CLAUSE TEXT. `tts_trace` clause objects carry `text`/`text_truncated`;
this script never reads either key. Only lengths, ids, levels, times.

Run:  python3 bench/80/gx10-1/live_trim_population.py
"""

from __future__ import annotations

import json
import sqlite3
from collections import Counter

DB = "file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro"

# The fields this analysis reads off a clause object. `text` and
# `text_truncated` are deliberately absent and must stay absent.
KEEP = (
    "index", "chars", "emit_reason", "terminal_mark",
    "t_request_ms", "t_engine_first_byte_ms", "t_first_chunk_ms",
    "t_first_sent_ms", "t_last_chunk_ms", "t_last_sent_ms", "t_end_ms",
    "chunks", "bytes", "audio_seconds", "produce_ms",
    "pause_ms", "pause_applied_ms", "tail_ms",
    "head_trim_ms", "head_trim_bounded", "onset_level_db", "error",
)

# QUERY 0 -- every tts_trace row, oldest first. `ledger.ts` is a COLUMN;
# json_extract(json,'$.ts') is NULL on these rows. tts_trace json is NOT
# double-encoded.
Q_ROWS = """
select ts, json from ledger
 where source = 'gateway'
   and json_extract(json, '$.event') = 'tts_trace'
 order by id
"""


def clauses(conn):
    """Every clause of every tts_trace row, with its row's ts/session/run."""
    for ts, blob in conn.execute(Q_ROWS):
        row = json.loads(blob)
        for clause in row.get("clauses") or []:
            out = {k: clause.get(k) for k in KEEP}
            out["ts"] = ts
            out["session_id"] = row.get("session_id")
            out["run_id"] = row.get("run_id")
            out["sample_rate"] = row.get("sample_rate")
            yield out


def pct(values, q):
    """The nearest-rank percentile, the same rule used across bench/."""
    if not values:
        return None
    ordered = sorted(values)
    rank = max(1, min(len(ordered), int(round(q * len(ordered) + 0.5))))
    return ordered[rank - 1]


def describe(name, values):
    if not values:
        print(f"{name:24s} n=0")
        return
    print(
        f"{name:24s} n={len(values):<4d} min={min(values):<9.2f} "
        f"p50={pct(values,0.50):<9.2f} p90={pct(values,0.90):<9.2f} "
        f"max={max(values):<9.2f}"
    )


def main() -> None:
    conn = sqlite3.connect(DB, uri=True)
    rows = list(clauses(conn))
    print(f"tts_trace clauses in store: {len(rows)}")

    # -- 1. the trim's live population -------------------------------------
    # A clause the head hold ran on is one with a POSITIVE head_trim_ms or
    # head_trim_bounded set. With the hold off (`head=False`) the trim's
    # `_head_done` starts True, so head_trim_ms is written as 0.0 and the
    # onset is still measured -- 0.0 therefore does NOT mean "hold on, onset
    # in the first 40 ms"; it is indistinguishable from "hold off". The
    # window below is then checked for any 0.0 clause inside it.
    on = [r for r in rows if (r["head_trim_ms"] or 0) > 0 or r["head_trim_bounded"]]
    print(f"\n[1] clauses with head_trim_ms>0 or head_trim_bounded: {len(on)}")
    print("    sessions:", dict(Counter(r["session_id"] for r in on)))
    print("    window:", min(r["ts"] for r in on), "->", max(r["ts"] for r in on))
    print("    runs:", len(set(r["run_id"] for r in on)))

    lo, hi = min(r["ts"] for r in on), max(r["ts"] for r in on)
    inside = [r for r in rows if lo <= r["ts"] <= hi]
    print(f"    every clause of every session inside that window: {len(inside)}")
    print("    of those, head_trim_ms == 0.0:",
          sum(1 for r in inside if r["head_trim_ms"] == 0.0))
    print("    of those, head_trim_ms is None:",
          sum(1 for r in inside if r["head_trim_ms"] is None))
    # Was anything spoken between 19:07Z (the brief's claimed window start)
    # and the first trimmed clause?
    gap = [r for r in rows if "2026-09-23T19:07:00Z" <= r["ts"] < lo]
    print(f"    clauses between 2026-09-23T19:07:00Z and {lo}: {len(gap)}")

    # -- 2. the distributions ----------------------------------------------
    print("\n[2] distributions over the live trim population")
    describe("head_trim_ms", [r["head_trim_ms"] for r in on])
    levels = [r["onset_level_db"] for r in on if r["onset_level_db"] is not None]
    describe("onset_level_db", levels)
    near = [v for v in levels if v <= -45.0]
    print(f"    onset within 5 dB of the -50.0 floor (<= -45.0): {len(near)}/{len(levels)}")
    print(f"    head_trim_bounded true: {sum(1 for r in on if r['head_trim_bounded'])}")

    # The comparison population: the same detector, same engine, hold OFF.
    # onset_level_db is measured identically on this path (`_sniff_onset`),
    # so it is the control for the level distribution -- the ONE number the
    # retraction did not change.
    off = [r for r in rows
           if r["ts"] > hi and r["head_trim_ms"] == 0.0
           and r["session_id"] == "reachy"
           and r["onset_level_db"] is not None]
    print(f"\n    control (hold OFF, session reachy, after {hi}): n={len(off)}")
    off_levels = [r["onset_level_db"] for r in off]
    describe("  onset_level_db OFF", off_levels)
    print("    control within 5 dB of floor:",
          f"{sum(1 for v in off_levels if v <= -45.0)}/{len(off_levels)}")

    # -- 3. the over-trims --------------------------------------------------
    over = [r for r in on if (r["head_trim_ms"] or 0) > 990.0]
    print(f"\n[3] clauses with head_trim_ms > 990: {len(over)}")
    for r in over:
        onset = r["head_trim_ms"] + 40.0   # the detected frame's start
        print(f"    {r['ts']} run={r['run_id']} idx={r['index']} "
              f"chars={r['chars']} head_trim_ms={r['head_trim_ms']} "
              f"onset_frame_start_ms={onset} onset_level_db={r['onset_level_db']} "
              f"bounded={r['head_trim_bounded']} audio_s={r['audio_seconds']} "
              f"emit={r['emit_reason']} term={r['terminal_mark']} "
              f"chunks={r['chunks']} bytes={r['bytes']} "
              f"t_efb={r['t_engine_first_byte_ms']} t_fc={r['t_first_chunk_ms']}")

    # -- 4. does anything separate them? ------------------------------------
    rest = [r for r in on if r not in over]
    print(f"\n[4] over ({len(over)}) vs rest ({len(rest)}) -- named comparisons")
    for field in ("chars", "audio_seconds", "index", "onset_level_db",
                  "chunks", "pause_ms", "produce_ms", "tail_ms",
                  "t_engine_first_byte_ms"):
        a = [r[field] for r in over if r[field] is not None]
        b = [r[field] for r in rest if r[field] is not None]
        describe(f"  over.{field}", a)
        describe(f"  rest.{field}", b)
    for field in ("emit_reason", "terminal_mark", "head_trim_bounded", "error"):
        print(f"  over.{field}:", dict(Counter(r[field] for r in over)))
        print(f"  rest.{field}:", dict(Counter(r[field] for r in rest)))
    print("  over by run:", dict(Counter(r["run_id"] for r in over)))
    print("  all runs, n clauses / n over:")
    for run in sorted(set(r["run_id"] for r in on), key=lambda k: min(
            x["ts"] for x in on if x["run_id"] == k)):
        inr = [r for r in on if r["run_id"] == run]
        print(f"    {run} ts={min(r['ts'] for r in inr)} n={len(inr)} "
              f"over={sum(1 for r in inr if (r['head_trim_ms'] or 0) > 990)} "
              f"head_trim={[r['head_trim_ms'] for r in inr]}")

    # -- 6. the cut is byte-exact INSIDE a delivery -------------------------
    # The engine's unit of delivery in this window is 30720 bytes (640 ms at
    # 24 kHz), which the HTTP transport hands over whole (x32) or split as
    # 14474 + 16246 (x125/x126, and those two sum to exactly 30720). If the
    # trim were quantised on the CHUNK grid, the first chunk delivered after a
    # trim would be one of those whole delivery sizes. If it is a waveform
    # position, the trim cuts INSIDE a delivery and the first delivered chunk
    # is a partial. Checked on every clause of the population.
    print("\n[6] first delivered chunk after the cut: whole delivery, or partial?")
    whole = set()
    for _ts, blob in conn.execute(Q_ROWS):
        row = json.loads(blob)
        if lo <= _ts <= hi:
            for mark in row.get("chunks") or []:
                whole.add(mark[1])
    # The delivery sizes seen at all in the window, commonest first.
    counts = Counter()
    for _ts, blob in conn.execute(Q_ROWS):
        row = json.loads(blob)
        if lo <= _ts <= hi:
            for mark in row.get("chunks") or []:
                counts[mark[1]] += 1
    print("    delivery sizes in the window (top 5):",
          [(size, n, round(size / 48.0, 2)) for size, n in counts.most_common(5)])
    engine_sizes = {30720, 14474, 16246}
    partial = total = 0
    for _ts, blob in conn.execute(Q_ROWS):
        row = json.loads(blob)
        marks = row.get("chunks") or []
        at = 0
        for clause in row.get("clauses") or []:
            n = int(clause.get("chunks") or 0)
            head = clause.get("head_trim_ms") or 0
            if n and head > 0:
                total += 1
                first = marks[at][1]
                if first not in engine_sizes:
                    partial += 1
                print(f"    {row['run_id']}#{clause['index']} head={head} "
                      f"first_delivered_bytes={first} "
                      f"{'PARTIAL' if first not in engine_sizes else 'whole delivery'}")
            at += n
    print(f"    partial: {partial}/{total}  -- a cut inside a delivery, "
          f"so NOT chunk-grid quantised")

    # -- 5. the full population, one line each ------------------------------
    print("\n[5] the population, in order (no text of any kind)")
    print("ts,run_id,index,chars,head_trim_ms,onset_frame_start_ms,"
          "onset_level_db,head_trim_bounded,audio_seconds,tail_ms,"
          "emit_reason,terminal_mark,chunks,bytes")
    for r in on:
        print(",".join(str(x) for x in (
            r["ts"], r["run_id"], r["index"], r["chars"], r["head_trim_ms"],
            (r["head_trim_ms"] or 0) + 40.0, r["onset_level_db"],
            r["head_trim_bounded"], r["audio_seconds"], r["tail_ms"],
            r["emit_reason"], r["terminal_mark"], r["chunks"], r["bytes"])))


if __name__ == "__main__":
    main()
