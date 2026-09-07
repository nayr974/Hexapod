#!/usr/bin/env python3
"""Every table task 14 Part F's idle hour asks for, off the files the hour wrote
plus a read-only pass over the live store.

    uv run python bench/14/partF/hour_tables.py bench/14/partF/hour \\
        --since <iso> --until <iso>

What it prints, in the brief's order:

  * appraisals per hour: ran / deduped / absent / unreachable / timed out, from
    `/health.mind.counters` deltas and cross-checked against `source='appraiser'`
    ledger rows;
  * held ambient fires, from `/health.mind.hold` (`held_by`), which is the only
    record of one -- every ambient job is `quiet` and writes no ledger row;
  * proposals made / delivered / consumed, the spool `state` rows, the delivery
    `runs` rows at admission priority 15, and whether the robot spoke them
    (a driven `turn_marks` row with PCM for that run id);
  * the mood trajectory: one row per `source='mood'` ledger row (`mood_history`),
    with a coarse valence sparkline;
  * soma beats, drives, the need lane;
  * history summaries and reseals in the window;
  * GPU power p50/p90/max and W-h over the hour, and `/metrics` running/waiting;
  * any turn in the window (there should be none idle) and whether the loop
    delayed one.

Read-only throughout: the store is opened `mode=ro` through a URI.
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import pathlib
import sqlite3

STORE = pathlib.Path.home() / ".local/share/hexapod/hexapod.db"


def jload(raw):
    """`ledger.json` is a JSON object for most writers and a JSON *string*
    holding one for `model_gateway` (the gateway serialises its row twice).
    One helper so every reader here is right on both shapes."""
    d = json.loads(raw)
    if isinstance(d, str):
        d = json.loads(d)
    return d


def con_ro() -> sqlite3.Connection:
    return sqlite3.connect(f"file:{STORE}?mode=ro", uri=True)


def pct(values: list[float], p: float) -> float | None:
    if not values:
        return None
    s = sorted(values)
    k = max(1, int(round(p / 100.0 * len(s))))
    return s[min(k, len(s)) - 1]


def fmt(x, nd=2):
    return "—" if x is None else f"{x:.{nd}f}"


def load_health(path: pathlib.Path) -> list[dict]:
    out = []
    if not path.exists():
        return out
    for line in path.read_text().splitlines():
        line = line.strip()
        if line:
            try:
                out.append(json.loads(line))
            except Exception:
                pass
    return out


SPARK = "▁▂▃▄▅▆▇█"


def spark(v: float, lo: float, hi: float) -> str:
    if hi <= lo:
        return SPARK[0]
    i = int(round((v - lo) / (hi - lo) * (len(SPARK) - 1)))
    return SPARK[max(0, min(len(SPARK) - 1, i))]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("hour_dir")
    ap.add_argument("--since", required=True)
    ap.add_argument("--until", required=True)
    a = ap.parse_args()
    d = pathlib.Path(a.hour_dir)
    t0 = dt.datetime.fromisoformat(a.since.replace("Z", "+00:00"))
    t1 = dt.datetime.fromisoformat(a.until.replace("Z", "+00:00"))
    hours = (t1 - t0).total_seconds() / 3600.0

    before = json.loads((d / "01-health-before.json").read_text())
    after = json.loads((d / "03-health-after.json").read_text())
    samples = load_health(d / "health.jsonl")
    con = con_ro()

    print(f"# Part F, the idle hour: {a.since} .. {a.until} ({hours:.3f} h)")
    print()

    # ---------------------------------------------------------- appraisals
    cb = before.get("mind", {}).get("counters", {}) or {}
    ca = after.get("mind", {}).get("counters", {}) or {}
    print("## Appraisals")
    print()
    print("| counter | before | after | delta | per hour |")
    print("|---|---|---|---|---|")
    for k in ("ticks", "absent", "held", "deduped", "appraised", "unreachable",
              "contract_failures", "acts"):
        b, x = cb.get(k, 0), ca.get(k, 0)
        print(f"| `{k}` | {b} | {x} | **{x - b}** | {(x - b) / hours:.1f} |")
    rows = list(con.execute(
        "SELECT ts, json FROM ledger WHERE source='appraiser' AND ts >= ? AND ts <= ? ORDER BY id",
        (a.since, a.until)))
    ok = sum(1 for _, j in rows if jload(j).get("ok"))
    lat = [jload(j).get("latency_ms") or 0 for _, j in rows if jload(j).get("ok")]
    errs: dict[str, int] = {}
    for _, j in rows:
        r = jload(j)
        if not r.get("ok"):
            errs[str(r.get("error") or r.get("why") or "unknown")] = \
                errs.get(str(r.get("error") or r.get("why") or "unknown"), 0) + 1
    print()
    print(f"- `source='appraiser'` ledger rows in the window: **{len(rows)}** "
          f"({len(rows) / hours:.1f}/h), ok **{ok}**, not ok **{len(rows) - ok}** {errs or ''}")
    if lat:
        print(f"- appraiser latency ms: p50 **{fmt(pct(lat, 50), 0)}**, "
              f"p90 {fmt(pct(lat, 90), 0)}, max {max(lat):.0f}")
    gw = list(con.execute(
        "SELECT json FROM ledger WHERE source='model_gateway' AND ts >= ? AND ts <= ?",
        (a.since, a.until)))
    by_consumer: dict[str, list[dict]] = {}
    for (j,) in gw:
        r = jload(j)
        c = str((r.get("tags") or {}).get("consumer", "?"))
        by_consumer.setdefault(c, []).append(r)
    print()
    print("| model call consumer | calls | tier | prio | errors | wall ms p50 | max |")
    print("|---|---|---|---|---|---|---|")
    for c, rs in sorted(by_consumer.items(), key=lambda kv: -len(kv[1])):
        walls = [r.get("total_ms") or 0 for r in rs]
        nerr = sum(1 for r in rs if r.get("error"))
        print(f"| `{c}` | {len(rs)} | {rs[0].get('tier')} | {rs[0].get('priority')} | "
              f"{nerr} | {fmt(pct(walls, 50), 0)} | {max(walls):.0f} |")

    # --------------------------------------------------------------- hold
    hb = before.get("mind", {}).get("hold", {}) or {}
    ha = after.get("mind", {}).get("hold", {}) or {}
    print()
    print("## The speech hold, over the hour")
    print()
    print("| key | before | after |")
    print("|---|---|---|")
    for k in ("enabled", "active", "held_count", "held_by", "holds", "releases",
              "expiries", "total_hold_s", "last_release"):
        print(f"| `{k}` | {json.dumps(hb.get(k))} | {json.dumps(ha.get(k))} |")

    # ---------------------------------------------------------- proposals
    pb = before.get("mind", {}).get("proposals", {}) or {}
    pa = after.get("mind", {}).get("proposals", {}) or {}
    print()
    print("## Proposals")
    print()
    print("| key | before | after |")
    print("|---|---|---|")
    for k in ("made", "delivered", "consumed", "declined", "pending"):
        print(f"| `{k}` | {json.dumps(pb.get(k))} | {json.dumps(pa.get(k))} |")
    spool = list(con.execute(
        "SELECT key, ts, writer, json FROM state WHERE key LIKE 'mind.proposal.%' ORDER BY key"))
    print()
    print("| spool row | ts | payload (first 300 chars) |")
    print("|---|---|---|")
    for k, ts, _w, j in spool:
        print(f"| `{k}` | {ts} | `{j[:300]}` |")
    dr = list(con.execute(
        "SELECT run_id, ts, state, admission_priority, ttft_ms, total_ms, error "
        "FROM runs WHERE ts >= ? AND ts <= ? AND admission_priority IS NOT NULL "
        "AND admission_priority < 100 ORDER BY id", (a.since, a.until)))
    print()
    print(f"- runs in the window at admission priority < 100 (the delivery/proposal lanes): "
          f"**{len(dr)}**")
    for r in dr:
        print(f"  - `{r[0]}` {r[1]} {r[2]} prio {r[3]} ttft {r[4]} total {r[5]} {r[6] or ''}")
    # did the robot speak? a driven turn_marks row with PCM for that run
    spoken = []
    for r in dr:
        for (j,) in con.execute(
            "SELECT json FROM ledger WHERE source='gateway' AND json LIKE ? AND json LIKE ?",
            (f"%{r[0]}%", "%turn_marks%")):
            row = jload(j)
            if row.get("driven") and (row.get("pcm_bytes") or 0) > 0:
                spoken.append((r[0], row.get("pcm_seconds"), row.get("pcm_bytes")))
    print(f"- delivery/proposal runs the Pi actually spoke (driven `turn_marks` with PCM): "
          f"**{len(spoken)}** {spoken}")

    # -------------------------------------------------------------- mood
    print()
    print("## The mood trajectory, from the ledger")
    print()
    mrows = [(ts, jload(j)) for ts, j in con.execute(
        "SELECT ts, json FROM ledger WHERE source='mood' AND ts >= ? AND ts <= ? ORDER BY id",
        (a.since, a.until))]
    if not mrows:
        print("_No `source='mood'` ledger row in the window._")
    else:
        vs = [r.get("v", 0.0) for _, r in mrows]
        as_ = [r.get("a", 0.0) for _, r in mrows]
        vlo, vhi = min(vs), max(vs)
        alo, ahi = min(as_), max(as_)
        print("| at (UTC) | label | valence | arousal | bored | frustration | v | a |")
        print("|---|---|---|---|---|---|---|---|")
        for ts, r in mrows:
            print(f"| {ts[11:19]} | {r.get('label')} | {r.get('v'):+.4f} | {r.get('a'):.4f} | "
                  f"{r.get('bored', 0):.3f} | {r.get('r', 0):.4f} | "
                  f"{spark(r.get('v', 0), vlo, vhi)} | {spark(r.get('a', 0), alo, ahi)} |")
        print()
        print(f"- valence over the hour: {vs[0]:+.4f} → {vs[-1]:+.4f} "
              f"(range {vlo:+.4f}..{vhi:+.4f}), sparkline "
              f"`{''.join(spark(v, vlo, vhi) for v in vs)}`")
        print(f"- arousal over the hour: {as_[0]:.4f} → {as_[-1]:.4f} "
              f"(range {alo:.4f}..{ahi:.4f}), sparkline "
              f"`{''.join(spark(v, alo, ahi) for v in as_)}`")
        print(f"- rows: **{len(mrows)}** (`mind_mood` fires every 900 s)")

    # --------------------------------------------------- soma, route, rest
    print()
    print("## Soma beats, route decisions, drives, the need lane")
    print()
    for src in ("soma", "route", "taste", "rhythm", "intent"):
        n = con.execute(
            "SELECT COUNT(*) FROM ledger WHERE source=? AND ts >= ? AND ts <= ?",
            (src, a.since, a.until)).fetchone()[0]
        print(f"- `source='{src}'` rows in the window: **{n}**")
    beats = list(con.execute(
        "SELECT ts, json FROM ledger WHERE source='soma' AND ts >= ? AND ts <= ? ORDER BY id",
        (a.since, a.until)))
    for ts, j in beats:
        r = jload(j)
        print(f"  - {ts[11:19]} `{r.get('vital')}` {r.get('kind')} admitted={r.get('admitted')}: "
              f"{r.get('text')}")
    rdec = [jload(j) for (j,) in con.execute(
        "SELECT json FROM ledger WHERE source='route' AND ts >= ? AND ts <= ? ORDER BY id",
        (a.since, a.until))]
    if rdec:
        tiers: dict[str, int] = {}
        for r in rdec:
            tiers[str(r.get("tier"))] = tiers.get(str(r.get("tier")), 0) + 1
        print(f"- route verdicts: {tiers}")
        press = [r.get("act_pressure") or 0.0 for r in rdec]
        print(f"- act pressure: first {press[0]:.3f}, last {press[-1]:.3f}, "
              f"p50 {fmt(pct(press, 50), 3)}, max {max(press):.3f}")
    print()
    for key in ("mind.drives", "mind.need_lane", "mind.mood", "mind.soma", "mind.loop",
                "mind.appraisal", "rest"):
        row = con.execute("SELECT ts, json FROM state WHERE key=?", (key,)).fetchone()
        if row:
            print(f"- `state.{key}` @ {row[0]}: `{row[1][:400]}`")

    # ------------------------------------------------------------ history
    print()
    print("## History: summaries and reseals in the window")
    print()
    hs = [jload(j) for (j,) in con.execute(
        "SELECT json FROM ledger WHERE source='gateway' AND ts >= ? AND ts <= ? "
        "AND json LIKE '%history_summary%' ORDER BY id", (a.since, a.until))]
    hr = [jload(j) for (j,) in con.execute(
        "SELECT json FROM ledger WHERE source='gateway' AND ts >= ? AND ts <= ? "
        "AND json LIKE '%history_reseed%' ORDER BY id", (a.since, a.until))]
    print(f"- `history_summary` events: **{len(hs)}** {[ (h.get('ok'), h.get('ms')) for h in hs ]}")
    print(f"- `history_reseed` events: **{len(hr)}** "
          f"{[(h.get('reason'), h.get('blocks_before'), h.get('blocks_after')) for h in hr]}")
    for k in ("blocks", "turns", "tokens", "summaries", "summarised", "summary_failures",
              "summary_deferred", "summary_upto", "reseeds"):
        print(f"- `/health.history.{k}`: {before.get('history', {}).get(k)} → "
              f"{after.get('history', {}).get(k)}")

    # -------------------------------------------------------------- turns
    print()
    print("## Turns in the window, and anything the loop delayed")
    print()
    trows = list(con.execute(
        "SELECT id, ts, role, run_id, substr(replace(text, char(10), ' / '), 1, 160) "
        "FROM turns WHERE ts >= ? AND ts <= ? ORDER BY id", (a.since, a.until)))
    print(f"- `turns` rows in the window: **{len(trows)}**")
    for r in trows:
        print(f"  - {r[0]} {r[1][11:19]} {r[2]} `{r[3]}` {r[4]}")
    allruns = list(con.execute(
        "SELECT run_id, ts, state, admission_priority, gate, ttft_ms, total_ms "
        "FROM runs WHERE ts >= ? AND ts <= ? AND state NOT IN ('PENDING','STREAMING') ORDER BY id",
        (a.since, a.until)))
    print(f"- terminal `runs` rows in the window: **{len(allruns)}**")
    for r in allruns:
        print(f"  - `{r[0]}` {r[1][11:19]} {r[2]} prio {r[3]} gate `{r[4]}` "
              f"ttft {r[5]} total {r[6]}")

    # ---------------------------------------------------------------- GPU
    print()
    print("## GPU at 1 Hz, and Tier A's queue")
    print()
    watts, temps, utils = [], [], []
    gpath = d / "gpu.csv"
    if gpath.exists():
        with gpath.open() as fh:
            for row in csv.DictReader(fh):
                ts = row.get("iso_timestamp", "")
                try:
                    when = dt.datetime.fromisoformat(ts)
                except Exception:
                    continue
                if not (t0 <= when <= t1):
                    continue
                try:
                    watts.append(float(row["gpu_power_w"]))
                except Exception:
                    pass
                try:
                    temps.append(float(row["gpu_temp_c"]))
                except Exception:
                    pass
                try:
                    utils.append(float(row["gpu_util_pct"]))
                except Exception:
                    pass
    if watts:
        wh = sum(watts) / 3600.0  # 1 Hz => each sample is one watt-second
        print(f"- samples: **{len(watts)}** over {hours * 3600:.0f} s")
        print(f"- power W: p50 **{fmt(pct(watts, 50))}**, p90 **{fmt(pct(watts, 90))}**, "
              f"p99 {fmt(pct(watts, 99))}, max {max(watts):.2f}, min {min(watts):.2f}")
        print(f"- **energy: {wh:.2f} W·h** over the window "
              f"(mean {sum(watts) / len(watts):.2f} W)")
        print(f"- temp C: p50 {fmt(pct(temps, 50), 0)}, max {max(temps):.0f}")
        print(f"- util %: p50 {fmt(pct(utils, 50), 0)}, p90 {fmt(pct(utils, 90), 0)}, "
              f"max {max(utils):.0f}")
    mpath = d / "vllm-metrics.csv"
    run_max = wait_max = 0.0
    nm = 0
    if mpath.exists():
        with mpath.open() as fh:
            for row in csv.DictReader(fh):
                try:
                    when = dt.datetime.fromisoformat(row["iso_timestamp"].replace("Z", "+00:00"))
                except Exception:
                    continue
                if not (t0 <= when <= t1):
                    continue
                nm += 1
                try:
                    run_max = max(run_max, float(row["running"]))
                    wait_max = max(wait_max, float(row["waiting"]))
                except Exception:
                    pass
    print(f"- `/metrics` samples {nm}: running max **{run_max:.0f}**, "
          f"waiting max **{wait_max:.0f}**")

    # -------------------------------------------- the 30 s /health timeline
    print()
    print("## The 30 s `/health` timeline (the loop, tick by tick)")
    print()
    print("| sample (UTC) | tick state | appraised | deduped | absent | held fires | "
          "holds | proposals made/deliv/cons | history blocks |")
    print("|---|---|---|---|---|---|---|---|---|")
    prev = None
    for s in samples:
        m = s.get("mind", {}) or {}
        c = m.get("counters", {}) or {}
        h = m.get("hold", {}) or {}
        pr = m.get("proposals", {}) or {}
        hi = s.get("history", {}) or {}
        line = (str(m.get("last_tick", {}).get("state")), c.get("appraised"), c.get("deduped"),
                c.get("absent"), h.get("held_count"), h.get("holds"),
                f"{pr.get('made')}/{pr.get('delivered')}/{pr.get('consumed')}", hi.get("blocks"))
        if line != prev:
            cells = " | ".join(str(x) for x in line)
            print(f"| {str(s.get('sample_ts'))[11:19]} | {cells} |")
            prev = line
    print()
    print(f"- `/health` samples: **{len(samples)}** at 30 s "
          "(rows collapse where nothing changed)")
    con.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
