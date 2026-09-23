#!/usr/bin/env python3
"""Task 69 Part B.1: the per-row load join (manifest s6) and the table's cells.

Analysis only, over evidence already on disk. Sends no request, changes no
timing. Run:

    python3 bench/69/gx10-1/analysis/load-join.py

The join, exactly as the manifest specifies it: for each row, take the host
samples whose utc falls in [row.utc, row.utc + total_ms] and emit the minimum
available memory, the peak memory pressure (`some avg10`) and the row's own
before.running / before.waiting.  CPU is NOT sampled by the harness and is
therefore absent here.  There is no "others in window" count: any concurrent
request excludes the row outright (run.py:120/136).
"""
import json, statistics, collections, datetime as dt, pathlib

B = pathlib.Path(__file__).resolve().parent.parent
rows = json.loads((B / "suite" / "rows.json").read_text())
load = json.loads((B / "suite" / "load.json").read_text())

P = dt.datetime.fromisoformat
for s in load:
    s["t"] = P(s["utc"])
    # /proc/pressure/memory line 1: "some avg10=X avg60=Y avg300=Z total=N"
    s["some10"] = float(s["psi"].split("\n")[0].split()[1].split("=")[1])
for r in rows:
    r["unc"] = r["prompt_tokens"] - r["cached_tokens"]


def join(rs):
    """The manifest s6 join over a group of rows."""
    mins, peaks, nosamp = [], [], 0
    for r in rs:
        a = P(r["utc"]); b = a + dt.timedelta(milliseconds=r["total_ms"])
        w = [s for s in load if a <= s["t"] <= b]
        if not w:
            nosamp += 1
            continue
        mins.append(min(s["available_kib"] for s in w))
        peaks.append(max(s["some10"] for s in w))
    return dict(
        min_avail_gib=round(min(mins) / 1048576, 2) if mins else None,
        peak_some_avg10=max(peaks) if peaks else None,
        rows_with_no_sample=nosamp,
        running=sorted({r["before"]["running"] for r in rs}),
        waiting=sorted({r["before"]["waiting"] for r in rs}),
    )


def cell(vals, attempted, worst="max", dp=1):
    """results 56's cell: p50 (worst; kept/attempted)."""
    if not vals:
        return f"- (-; 0/{attempted})"
    w = max(vals) if worst == "max" else min(vals)
    return f"{statistics.median(vals):,.{dp}f} ({w:,.{dp}f}; {len(vals)}/{attempted})"


def band(u):
    for lo, hi, name in ((1300, 1400, "1,375"), (2900, 3000, "2,975"), (9300, 9400, "9,375")):
        if lo <= u <= hi:
            return name


print("== the run ==")
print(f"rows {len(rows)}  first {rows[0]['utc']}  last {rows[-1]['utc']}")
print(f"suite span s {(P(rows[-1]['utc']) - P(rows[0]['utc'])).total_seconds():.3f}")

print("\n== the keep rule (manifest s3) ==")
k = sum(1 for r in rows if all(r["deltas"][x] == 1 for x in ("queue", "prefill", "inference", "success")))
print(f"rows with queue/prefill/inference/success deltas each exactly 1: {k}/{len(rows)}")
print("rows with a non-empty exclusions list:", sum(1 for r in rows if r["exclusions"]))
print("rows with non-zero before.running / before.waiting:",
      sum(1 for r in rows if r["before"]["running"] or r["before"]["waiting"]))
print("rows with non-zero after.running / after.waiting:",
      sum(1 for r in rows if r["after"]["running"] or r["after"]["waiting"]))
print("rows with a num_preemptions_total delta:", sum(1 for r in rows if r["deltas"]["preemptions"]))

print("\n== the host sampler ==")
span = (load[-1]["t"] - load[0]["t"]).total_seconds()
gaps = [(load[i + 1]["t"] - load[i]["t"]).total_seconds() for i in range(len(load) - 1)]
print(f"samples {len(load)} over {span:.3f} s -> mean gap {span/(len(load)-1):.4f} s "
      f"(min {min(gaps):.3f}, median {statistics.median(gaps):.3f}, max {max(gaps):.3f})")
print(f"MemAvailable GiB over the window: min {min(s['available_kib'] for s in load)/1048576:.2f} "
      f"max {max(s['available_kib'] for s in load)/1048576:.2f}")
print(f"MemFree GiB min {min(s['free_kib'] for s in load)/1048576:.2f}")
print("peak `some avg10` over every sample:", max(s["some10"] for s in load))
nos = [r["number"] for r in rows if not [s for s in load
       if P(r["utc"]) <= s["t"] <= P(r["utc"]) + dt.timedelta(milliseconds=r["total_ms"])]]
print(f"rows whose window contains no sample: {len(nos)} {nos}")

print("\n== pending->first token, one-token warm rows (completion_tokens==1) ==")
warm = [r for r in rows if r["kind"] == "warm"]
for name in ("1,375", "2,975", "9,375"):
    g = [r for r in warm if band(r["unc"]) == name]
    print(f"  {name:>6} uncached  {cell([r['first_any_ms'] for r in g], len(g))}"
          f"  uncached seen {sorted({r['unc'] for r in g})}  load {join(g)}")
for r in rows:
    if r["cached_tokens"] == 0:
        print(f"  {r['unc']:>6} uncached  row {r['number']} ({r['case']}) "
              f"{r['first_any_ms']:,.1f} ms (1/1)  load {join([r])}")

print("\n== a single completion's TTFT, by row kind ==")
for k2 in ("quality", "budget", "warm_probe", "generated"):
    g = [r for r in rows if r["kind"] == k2]
    print(f"  {k2:<11} {cell([r['first_any_ms'] for r in g], len(g))}"
          f"  uncached {min(r['unc'] for r in g)}-{max(r['unc'] for r in g)}  load {join(g)}")

print("\n== first token -> first clause (the substitute leg) ==")
cl = [r for r in rows if r.get("first_clause_ms") is not None]
d = [r["first_clause_ms"] - r["first_any_ms"] for r in cl]
print(f"  {cell(d, len(rows))}   load {join(cl)}")
for r in cl:
    print(f"   row {r['number']:>3} {r['kind']:<11} {r['case']:<10} objective_pass={r['objective_pass']} "
          f"completion_tokens={r['completion_tokens']} first_any={r['first_any_ms']:,.1f} "
          f"first_clause={r['first_clause_ms']:,.1f}")

print("\n== decode tok/s (decode_tokens_per_second_estimate, completions >= 8 tokens) ==")
g = [r for r in rows if r["completion_tokens"] >= 8]
print(f"  all kinds  {cell([r['decode_tokens_per_second_estimate'] for r in g], len(g), worst='min', dp=2)}")
for k2 in ("quality", "budget", "warm_probe", "generated"):
    h = [r for r in g if r["kind"] == k2]
    print(f"  {k2:<11}{cell([r['decode_tokens_per_second_estimate'] for r in h], len(h), worst='min', dp=2)}")

print("\n== total_ms, whole request ==")
for k2 in ("quality", "budget", "warm_probe", "generated"):
    h = [r for r in rows if r["kind"] == k2]
    print(f"  {k2:<11}{cell([r['total_ms'] for r in h], len(h))}")

print("\n== the prefill rate, from the three one-token bands' medians ==")
pts = []
for name in ("1,375", "2,975", "9,375"):
    g = [r for r in warm if band(r["unc"]) == name]
    pts.append((statistics.median(r["unc"] for r in g),
                statistics.median(r["first_any_ms"] for r in g)))
for i in range(len(pts) - 1):
    du, dtm = pts[i + 1][0] - pts[i][0], pts[i + 1][1] - pts[i][1]
    print(f"  {pts[i][0]:.0f} -> {pts[i+1][0]:.0f}: +{du:.0f} tokens in +{dtm:.1f} ms = "
          f"{du/dtm*1000:,.0f} tok/s  ({du/1600:.3f} blocks of 1,600)")
n = len(pts); sx = sum(p[0] for p in pts); sy = sum(p[1] for p in pts)
b_ = (n * sum(p[0]*p[1] for p in pts) - sx*sy) / (n * sum(p[0]**2 for p in pts) - sx*sx)
a_ = (sy - b_*sx) / n
print(f"  least squares over those three medians: TTFT_ms = {a_:.1f} + {b_:.5f} x uncached"
      f"  ({1000/b_:,.0f} tok/s, fixed cost {a_:.1f} ms)")
print("  held out of the fit, predicted vs actual:")
for r in rows:
    if r["cached_tokens"] == 0:
        p = a_ + b_*r["unc"]
        print(f"    row {r['number']} uncached {r['unc']:,}: actual {r['first_any_ms']:,.1f} ms, "
              f"predicted {p:,.1f} ms, ratio {r['first_any_ms']/p:.3f}")

print("\n== block 1,600, corroborated by the rows themselves ==")
c = sorted({r["cached_tokens"] for r in rows})
print("  distinct cached_tokens:", c)
print("  every value a whole multiple of 1,600:", all(v % 1600 == 0 for v in c),
      "->", [v // 1600 for v in c], "blocks")

print("\n== objective_pass ==")
print(" ", collections.Counter((r["kind"], r["objective_pass"]) for r in rows))
print("  rows failing objective_pass that are not one-token probes:",
      [(r["number"], r["kind"], r["case"]) for r in rows
       if r["objective_pass"] is False and not r.get("expected_probe_cap")])
