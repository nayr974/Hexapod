#!/usr/bin/env python3
"""Part F: derive the night's health series from the 30 s /health samples.

Input  ~/bench-archive/18/20260907-partF-health.jsonl (5.4 MB raw, over the bench limit)
Output 31-health-series.csv  one row per sample, the columns Part F reports
       32-health-events.txt  the transitions and the in-flight ambient calls
Read-only.
"""
import csv
import json
import pathlib
from collections import Counter

HERE = pathlib.Path(__file__).resolve().parent
SRC = HERE / "night" / "health.jsonl"
if not SRC.exists():  # the raw capture is over the 5 MB bench limit and lives on the box
    SRC = pathlib.Path.home() / "bench-archive" / "18" / "20260907-partF-health.jsonl"
COLS = ["ts", "status", "nightly_enabled", "nightly_target_date", "nightly_armed",
        "nightly_next_window", "n_faculties", "fac_done", "fac_other",
        "last_window_target", "last_window_digest",
        "hist_session", "hist_blocks", "hist_reseeds", "hist_summaries",
        "hist_summary_deferred", "hist_deferred_silence", "hist_backstop_folds",
        "hist_summary_failures", "hist_at_ceiling", "hist_in_flight",
        "mind_ticks", "mind_state", "mind_held_now", "mind_held_count",
        "mind_aborted_for_voice", "mind_unreachable",
        "ambient_in_flight", "ambient_in_flight_consumers",
        "ambient_aborts_total", "ambient_exempted_total",
        "warm_deferred", "warm_dropped", "warm_resumed"]

rows, events = [], []
prev = {}
for line in SRC.open():
    line = line.strip()
    if not line:
        continue
    rec = json.loads(line)
    ts, h = rec["ts"], rec["health"]
    n = h.get("nightly") or {}
    fac = n.get("faculties") or []
    st = Counter(f.get("state") for f in fac)
    hist = h.get("history") or {}
    mind = h.get("mind") or {}
    hold = mind.get("hold") or {}
    cnt = mind.get("counters") or {}
    amb = h.get("ambient") or {}
    infl = amb.get("in_flight") or []
    wd = h.get("prefix_warm_deferrals") or {}
    last = n.get("last") or {}
    r = {
        "ts": ts, "status": h.get("status"),
        "nightly_enabled": n.get("enabled"), "nightly_target_date": n.get("target_date"),
        "nightly_armed": n.get("armed"), "nightly_next_window": n.get("next_window"),
        "n_faculties": len(fac), "fac_done": st.get("done", 0),
        "fac_other": sum(v for k, v in st.items() if k != "done"),
        "last_window_target": last.get("target_date"), "last_window_digest": last.get("digest"),
        "hist_session": hist.get("session"), "hist_blocks": hist.get("blocks"),
        "hist_reseeds": hist.get("reseeds"), "hist_summaries": hist.get("summaries"),
        "hist_summary_deferred": hist.get("summary_deferred"),
        "hist_deferred_silence": hist.get("deferred_silence"),
        "hist_backstop_folds": hist.get("backstop_folds"),
        "hist_summary_failures": hist.get("summary_failures"),
        "hist_at_ceiling": hist.get("at_ceiling"),
        "hist_in_flight": hist.get("summary_in_flight"),
        "mind_ticks": cnt.get("ticks"), "mind_state": (mind.get("last_tick") or {}).get("state"),
        "mind_held_now": hold.get("held"), "mind_held_count": hold.get("held_count"),
        "mind_aborted_for_voice": cnt.get("aborted_for_voice"),
        "mind_unreachable": cnt.get("unreachable"),
        "ambient_in_flight": len(infl),
        "ambient_in_flight_consumers": "|".join(
            sorted(str(e.get("consumer") or e.get("tag") or e) for e in infl)) if infl else "",
        "ambient_aborts_total": sum((amb.get("aborts") or {}).values()),
        "ambient_exempted_total": sum((amb.get("exempted") or {}).values()),
        "warm_deferred": wd.get("deferred"), "warm_dropped": wd.get("dropped"),
        "warm_resumed": wd.get("resumed"),
    }
    rows.append(r)
    for k in ("nightly_target_date", "last_window_target", "hist_reseeds", "hist_summaries",
              "hist_deferred_silence", "hist_backstop_folds", "mind_held_count",
              "ambient_aborts_total", "ambient_exempted_total", "hist_summary_failures",
              "fac_done", "n_faculties", "hist_session", "status", "nightly_armed"):
        if prev and prev.get(k) != r[k]:
            events.append(f"{ts}  {k}: {prev.get(k)!r} -> {r[k]!r}")
    if infl:
        events.append(f"{ts}  ambient in_flight: {json.dumps(infl)}")
    prev = r

out = HERE / "31-health-series.csv"

with out.open("w", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=COLS)
    w.writeheader()
    w.writerows(rows)

ev = HERE / "32-health-events.txt"
with ev.open("w") as fh:
    fh.write(f"# {len(rows)} samples, {rows[0]['ts']} .. {rows[-1]['ts']}, every 30 s\n")
    fh.write(f"# derived from night/health.jsonl by {pathlib.Path(__file__).name}\n\n")
    fh.write("\n".join(events) + "\n")
print(f"{len(rows)} samples -> {out.name}, {len(events)} events -> {ev.name}")
print(f"span {rows[0]['ts']} .. {rows[-1]['ts']}")
