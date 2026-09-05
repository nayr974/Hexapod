#!/usr/bin/env python3
"""Part B: fold the task 03 loadgen run directories into
bench/03/runs/COMPARISON.md.

Task 03 copy of bench/02/compare_runs.py. Four additions, no other behaviour
change (docs/tasks/03-layout-and-prefix-levers.md, Part A item 7):

  * a leading **one row per run** table -- r0..r7 side by side, with the
    columns Part B asks for.
  * uncached tokens p50 on the interactive turn (prompt - cached, from the
    record's `uncached_tokens` if the run wrote one, else recomputed, so
    task 02 runs fold in as well).
  * Tier B's in-flight fraction: the union of `[ts, ts+total_s)` over the
    `target: tier-b` records, clipped to the run window -- the method of
    `bench/02/part_d_addendum.py` section 1(a), so the numbers are
    comparable with task 02's.
  * the task 03 option values (routing, periods, reply caps, tail, align),
    read from `config` in summary.json. A task 02 summary, which has no such
    keys, reads `n/a` instead of failing.

bench/01/compare_runs.py still reads task 02's summary.json (the Tier A
metrics stay at the top level in task 01's shape), but it cannot see anything
the split adds: per-stream target, Tier B's TTFT and prefix cache, the 1 Hz
power percentiles, or a floor miss rate at a deadline other than the one the
run was given. This is that script, with the same "every number is copied
from summary.json / gpu.csv" rule, plus two things recomputed from
requests.jsonl and stated as such:

  * floor deadline miss rate at an arbitrary deadline (a floor fire misses
    deadline D if it produced no first content token within D seconds, i.e.
    ttft_s is null or ttft_s > D). At the run's own --floor-deadline this
    reproduces summary.json's floor_timeout_rate exactly.
  * the full floor TTFT / total distribution (p50/p90/p95/p99/max), which
    only exists on a run whose --floor-deadline did not truncate it.

    python3 bench/03/compare_runs.py \
        bench/03/runs/r0-control bench/03/runs/r1-floor-only-b \
        --floor-dist bench/03/runs/r0-control \
        > body.md

No dependencies beyond the standard library.
"""
from __future__ import annotations
import argparse, csv, json, os, statistics, sys
from datetime import datetime

DEADLINES = (1.0, 1.5, 2.0, 2.5, 3.0)
TARGET_LETTER = {"tier-a": "A", "tier-b": "B"}


def pct(vals, q):
    v = sorted(x for x in vals if x is not None)
    if not v:
        return None
    if len(v) == 1:
        return v[0]
    i = q * (len(v) - 1)
    lo, hi = int(i), min(int(i) + 1, len(v) - 1)
    return v[lo] + (v[hi] - v[lo]) * (i - lo)


def gpu_stats(path):
    o = {"rows": 0, "power_mean": None, "power_p50": None, "power_p90": None,
         "power_max": None, "temp_max": None, "sm_min": None, "sm_mean": None,
         "util_mean": None, "util_p90": None, "memavail_min_gib": None,
         "throttle": [], "interval_med": None, "first": None, "last": None}
    if not os.path.exists(path):
        return o
    pws, tps, sms, uts, mas, thr, ts = [], [], [], [], [], set(), []
    with open(path) as fh:
        for r in csv.DictReader(fh):
            o["rows"] += 1

            def num(k):
                v = (r.get(k) or "").strip()
                try:
                    return float(v)
                except ValueError:
                    return None
            for key, acc in (("gpu_power_w", pws), ("gpu_temp_c", tps),
                             ("gpu_sm_mhz", sms), ("gpu_util_pct", uts),
                             ("mem_available_kb", mas)):
                v = num(key)
                if v is not None:
                    acc.append(v)
            t = (r.get("throttle_reasons") or "").strip()
            if t:
                thr.add(t)
            ts.append((r.get("iso_timestamp") or "").strip())
    if pws:
        o["power_mean"] = statistics.mean(pws)
        o["power_p50"], o["power_p90"] = pct(pws, .50), pct(pws, .90)
        o["power_max"] = max(pws)
    if tps:
        o["temp_max"] = max(tps)
    if sms:
        o["sm_min"], o["sm_mean"] = min(sms), statistics.mean(sms)
    if uts:
        o["util_mean"], o["util_p90"] = statistics.mean(uts), pct(uts, .90)
    if mas:
        o["memavail_min_gib"] = min(mas) / 1048576.0
    o["throttle"] = sorted(thr)
    if len(ts) > 2:
        from datetime import datetime
        try:
            d = [datetime.fromisoformat(x) for x in ts if x]
            gaps = [(d[i + 1] - d[i]).total_seconds() for i in range(len(d) - 1)]
            o["interval_med"] = statistics.median(gaps)
            o["first"], o["last"] = ts[0], ts[-1]
        except ValueError:
            pass
    return o


def records(d):
    """every record in requests.jsonl, in order."""
    out = []
    p = os.path.join(d, "requests.jsonl")
    if not os.path.exists(p):
        return out
    with open(p) as fh:
        for line in fh:
            line = line.strip()
            if line:
                out.append(json.loads(line))
    return out


def floor_records(recs):
    """post-warmup floor records (loadgen scores `not warmup`)."""
    return [r for r in recs
            if r.get("stream") == "floor" and not r.get("warmup")]


def uncached(r):
    """what this request had to prefill. Task 03 records carry it; task 02
    records have the two halves, so the difference is recomputed."""
    if r.get("uncached_tokens") is not None:
        return r["uncached_tokens"]
    if r.get("prompt_tokens") is not None and r.get("cached_tokens") is not None:
        return r["prompt_tokens"] - r["cached_tokens"]
    return None


def uncached_p50(recs, stream="interactive"):
    return pct([uncached(r) for r in recs
                if r.get("stream") == stream and not r.get("warmup")
                and not r.get("error")], .50)


def tier_b_inflight(s):
    """Tier B's in-flight fraction of the run window: the union of
    [ts, ts+total_s) over every record with target `tier-b`, clipped to
    [started, started + duration_s). This is the method of
    bench/02/part_d_addendum.py section 1(a) -- client-observed in-flight
    time, i.e. queue + prefill + decode + HTTP -- so a task 03 row can be
    read against task 02's 46.9 %. None when nothing went to Tier B, or when
    the records predate the `target` field."""
    c = s["config"]
    if not any(r.get("target") == "tier-b" for r in s["_recs"]):
        return None
    try:
        lo = datetime.fromisoformat(c["started"]).timestamp()
    except (KeyError, ValueError):
        return None
    hi = lo + float(c["duration_s"])
    iv = []
    for r in s["_recs"]:
        if r.get("target") != "tier-b" or r.get("total_s") is None:
            continue
        try:
            a = datetime.fromisoformat(r["ts"]).timestamp()
        except (KeyError, ValueError):
            continue
        iv.append([a, a + r["total_s"]])
    merged, busy = [], 0.0
    for a, b in sorted(iv):
        a, b = max(a, lo), min(b, hi)
        if b <= a:
            continue
        if merged and a <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], b)
        else:
            merged.append([a, b])
    busy = sum(b - a for a, b in merged)
    return busy / (hi - lo) if hi > lo else None


def opts(s):
    """The task 03 option values, from `config`. A task 02 summary has none
    of the new keys, so each falls back to `n/a`."""
    c = s["config"]
    rt = c.get("routing") or {}
    cad = c.get("cadence_s") or {}
    cap = c.get("max_tokens") or {}

    def j(d, keys, nd=0):
        vals = [d.get(k) for k in keys]
        if any(v is None for v in vals):
            return "n/a"
        return " / ".join(f"{v:.{nd}f}" if isinstance(v, float) else str(v)
                          for v in vals)

    align = c.get("align_prefix")
    if align:
        align = (f"{align} ({c.get('prefix_tokens_before')} -> "
                 f"{c.get('prefix_tokens_after')} tok)")
    return {
        "routing": "/".join(TARGET_LETTER.get(rt.get(k), "?") for k in
                            ("interactive", "ambient", "scene", "floor")),
        "periods": j(cad, ("ambient", "scene", "floor")),
        "caps": j(cap, ("ambient", "scene")),
        "tail": (str(c["interactive_tail_tokens"])
                 if c.get("interactive_tail_tokens") is not None else "n/a"),
        "align": align if align else ("off" if "align_prefix" in c else "n/a"),
    }


def miss_rate(recs, deadline):
    if not recs:
        return None, 0, 0
    miss = sum(1 for r in recs
               if r.get("ttft_s") is None or r["ttft_s"] > deadline)
    return miss / len(recs), miss, len(recs)


def load(d):
    s = json.load(open(os.path.join(d, "summary.json")))
    s["_gpu"] = gpu_stats(os.path.join(d, "gpu.csv"))
    s["_dir"] = d
    s["_name"] = os.path.basename(os.path.normpath(d))
    s["_recs"] = records(d)
    s["_floor"] = floor_records(s["_recs"])
    # The task 03 drivers name the snapshot after the minute it was taken at:
    # snapshot-min29.txt for a 30-minute run and snapshot-min9.txt for a
    # 10-minute one. task 02's snapshot-min30.txt is kept first in the list so
    # task 02's run directories still fold in. The value is stored and never
    # read, so this changes no number in the output; fixed after task 03's last
    # run. See task 03 results, Part B "Defects found while running Part B".
    s["_snapshot"] = next(
        (os.path.join(d, f) for f in ("snapshot-min30.txt",
                                      "snapshot-min29.txt",
                                      "snapshot-min9.txt")
         if os.path.exists(os.path.join(d, f))), None)
    return s


def n(v, nd=3, unit=""):
    if v is None:
        return "n/a"
    if isinstance(v, float):
        return f"{v:.{nd}f}{unit}"
    return f"{v}{unit}"


def srv(s, target, key):
    sv = ((s.get("vllm_metrics") or {}).get("servers") or {}).get(target)
    if not sv or not sv.get("available"):
        return None
    return sv.get(key)


def rows_for(s):
    h, ps, m, g = s["headline"], s["per_stream"], s["vllm_metrics"], s["_gpu"]
    t, c = s["totals"], s["config"]
    r1, m1, n1 = miss_rate(s["_floor"], 1.0)

    def cache(target):
        hr, hi, q = (srv(s, target, "prefix_cache_hit_rate"),
                     srv(s, target, "prefix_cache_hits_delta"),
                     srv(s, target, "prefix_cache_queries_delta"))
        if hr is None:
            return "n/a"
        return f"{hr:.4f} ({int(hi)} / {int(q)})"

    o = opts(s)
    tb = tier_b_inflight(s)
    rows = {
        "routing (interactive / ambient / scene / floor)":
            " / ".join(c["routing"][k] for k in
                       ("interactive", "ambient", "scene", "floor")),
        "routing, short": o["routing"],
        "periods, ambient / scene / floor (s)": o["periods"],
        "reply caps, ambient / scene (tok)": o["caps"],
        "interactive tail (tok)": o["tail"],
        "--align-prefix": o["align"],
        "floor deadline used by the client (s)": n(c["floor_deadline_s"], 1),
        "interactive TTFT p50 (s)": n(h["interactive_ttft_p50"]),
        "interactive TTFT p95 (s)": n(h["interactive_ttft_p95"]),
        "interactive TTFT warm p50 (s)": n(h["interactive_ttft_warm_p50"]),
        "interactive TTFT warm p95 (s)": n(h["interactive_ttft_warm_p95"]),
        "interactive decode p50 (tok/s)": n(h["interactive_decode_tok_s_p50"], 2),
        "interactive total p50 (s)": n(ps["interactive"]["total_p50"]),
        "ambient TTFT p50 (s) [target]":
            f"{n(h['ambient_ttft_p50'])} [{ps['ambient']['target']}]",
        "scene TTFT p50 (s) [target]":
            f"{n(h['scene_ttft_p50'])} [{ps['scene']['target']}]",
        "floor TTFT p50 (s) [target]":
            f"{n(ps['floor']['ttft_p50'])} [{ps['floor']['target']}]",
        "floor TTFT p95 (s)": n(ps["floor"]["ttft_p95"]),
        "floor timeouts at the run's own deadline (count / of / rate)":
            f"{h['floor_timeouts']} / {h['floor_requests']} / "
            f"{h['floor_timeout_rate'] * 100:.1f} %"
            if h.get("floor_timeout_rate") is not None else "n/a",
        "floor misses at 1.0 s (recomputed from requests.jsonl)":
            f"{m1} / {n1} / {r1 * 100:.1f} %" if r1 is not None else "n/a",
        "requests (total / scored)": f"{t['requests']} / {t['requests_scored']}",
        "errors (non-timeout)": str(t["errors"]),
        "timeouts": str(t["timeouts"]),
        "interactive prompt_tokens p50": n(ps["interactive"]["prompt_tokens_p50"], 0),
        "interactive cached_tokens p50": n(ps["interactive"]["cached_tokens_p50"], 0),
        "interactive uncached_tokens p50": n(uncached_p50(s["_recs"]), 0),
        "Tier B in-flight fraction of the run window (%)":
            n(tb * 100, 1) if tb is not None else "n/a",
        "prefix cache hit rate, Tier A (hits / queries)": cache("tier-a"),
        "prefix cache hit rate, Tier B (hits / queries)": cache("tier-b"),
        "MTP acceptance rate on Tier A":
            f"{m['spec_decode_acceptance_rate']:.4f}"
            if m.get("spec_decode_acceptance_rate") is not None else "n/a",
        "MTP accepted / drafted on Tier A":
            f"{int(m['spec_decode_accepted_delta'])} / {int(m['spec_decode_draft_delta'])}"
            if m.get("spec_decode_draft_delta") is not None else "n/a",
        "preemptions (Tier A / Tier B)":
            f"{n(srv(s, 'tier-a', 'preemptions_delta'), 0)} / "
            f"{n(srv(s, 'tier-b', 'preemptions_delta'), 0)}",
        "GPU power mean / p50 / p90 / max (W), 1 Hz":
            " / ".join(n(g[k], 1) for k in
                       ("power_mean", "power_p50", "power_p90", "power_max")),
        "GPU util mean / p90 (%)": f"{n(g['util_mean'], 1)} / {n(g['util_p90'], 0)}",
        "GPU temp max (C)": n(g["temp_max"], 0),
        "SM clock min / mean (MHz)": f"{n(g['sm_min'], 0)} / {n(g['sm_mean'], 0)}",
        "throttle reasons seen": ", ".join(g["throttle"]) or "n/a",
        "MemAvailable min (GiB)": n(g["memavail_min_gib"], 1),
        "gpu.csv rows / median sample interval (s)":
            f"{g['rows']} / {n(g['interval_med'], 2)}",
    }
    return rows


WIDE = [
    ("run", lambda s: f"`{s['_name']}`"),
    ("routing<br>i/a/s/f", lambda s: opts(s)["routing"]),
    ("periods<br>a/s/f (s)", lambda s: opts(s)["periods"]),
    ("caps<br>a/s", lambda s: opts(s)["caps"]),
    ("tail", lambda s: opts(s)["tail"]),
    ("align", lambda s: opts(s)["align"]),
    ("inter TTFT<br>p50 (s)", lambda s: n(s["headline"]["interactive_ttft_p50"])),
    ("inter TTFT<br>p95 (s)", lambda s: n(s["headline"]["interactive_ttft_p95"])),
    ("inter decode<br>p50 (tok/s)",
     lambda s: n(s["headline"]["interactive_decode_tok_s_p50"], 2)),
    ("uncached<br>p50 (tok)", lambda s: n(uncached_p50(s["_recs"]), 0)),
    ("floor TTFT<br>p95 (s)", lambda s: n(s["per_stream"]["floor"]["ttft_p95"])),
    ("floor miss<br>at 1.0 s",
     lambda s: (lambda r, m, t: "n/a" if r is None
                else f"{m} / {t} ({r * 100:.1f} %)")(*miss_rate(s["_floor"], 1.0))),
    ("ambient TTFT<br>p50 (s)",
     lambda s: f"{n(s['headline']['ambient_ttft_p50'])} "
               f"[{s['per_stream']['ambient']['target']}]"),
    ("scene TTFT<br>p50 (s)",
     lambda s: f"{n(s['headline']['scene_ttft_p50'])} "
               f"[{s['per_stream']['scene']['target']}]"),
    ("Tier B<br>in flight (%)",
     lambda s: (lambda v: "n/a" if v is None else n(v * 100, 1))(
         tier_b_inflight(s))),
    ("GPU power<br>mean / p90 (W)",
     lambda s: f"{n(s['_gpu']['power_mean'], 1)} / "
               f"{n(s['_gpu']['power_p90'], 1)}"),
    ("MemAvail<br>min (GiB)", lambda s: n(s["_gpu"]["memavail_min_gib"], 1)),
]


def wide_table(runs):
    """One row per run: the table docs/results/03 asks for."""
    out = ["| " + " | ".join(h for h, _ in WIDE) + " |",
           "|" + "---|" * len(WIDE)]
    for s in runs:
        out.append("| " + " | ".join(f(s) for _, f in WIDE) + " |")
    return "\n".join(out)


def table(runs, headers):
    body = [rows_for(s) for s in runs]
    keys = list(body[0].keys())
    out = ["| metric | " + " | ".join(headers) + " |",
           "|---|" + "---|" * len(headers)]
    for k in keys:
        out.append("| " + k + " | " + " | ".join(b[k] for b in body) + " |")
    return "\n".join(out)


def floor_dist(s):
    recs = s["_floor"]
    ttft = [r["ttft_s"] for r in recs if r.get("ttft_s") is not None]
    tot = [r["total_s"] for r in recs if r.get("total_s") is not None
           and not r.get("error")]
    out = [f"Floor stream, post-warm-up records from "
           f"`{s['_dir']}/requests.jsonl` "
           f"({len(recs)} fires, {len(ttft)} with a first content token, "
           f"client deadline {s['config']['floor_deadline_s']:g} s).",
           "",
           "| statistic | floor TTFT (s) | floor total (s) |",
           "|---|---|---|"]
    for lab, q in (("p50", .50), ("p90", .90), ("p95", .95), ("p99", .99)):
        out.append(f"| {lab} | {n(pct(ttft, q))} | {n(pct(tot, q))} |")
    out.append(f"| max | {n(max(ttft) if ttft else None)} | "
               f"{n(max(tot) if tot else None)} |")
    out.append(f"| min | {n(min(ttft) if ttft else None)} | "
               f"{n(min(tot) if tot else None)} |")
    out.append(f"| mean | {n(statistics.mean(ttft) if ttft else None)} | "
               f"{n(statistics.mean(tot) if tot else None)} |")
    out += ["", "| deadline (s) | misses | of | miss rate | passes at 95 % |",
            "|---|---|---|---|---|"]
    for d in DEADLINES:
        r, mi, tt = miss_rate(recs, d)
        out.append(f"| {d:.1f} | {mi} | {tt} | {r * 100:.1f} % | "
                   f"{'yes' if r <= 0.05 else 'no'} |")
    p95 = pct(ttft, .95)
    if p95 is not None and len(ttft) == len(recs):
        out += ["", f"Smallest deadline this run would have passed at 95 %: "
                    f"**{p95:.3f} s** (the p95 of floor TTFT; at that deadline "
                    f"5 % of fires miss by definition)."]
    return "\n".join(out)


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("runs", nargs="+")
    p.add_argument("--final", default=None)
    p.add_argument("--floor-dist", default=None,
                   help="run directory to print the full floor distribution for")
    p.add_argument("--headers", default=None)
    a = p.parse_args(argv)
    runs = [load(d) for d in a.runs]
    if a.final:
        runs.append(load(a.final))
    heads = (a.headers.split(",") if a.headers else [r["_name"] for r in runs])

    print("| run | started -> ended (ISO, box clock = UTC) | client |")
    print("|---|---|---|")
    for r in runs:
        c = r["config"]
        tb = (f", --tier-b-base-url {c['tier_b_base_url']} --tier-b-model "
              f"{c['tier_b_model']}" if c.get("tier_b_base_url") else
              " (no tier-b flags)")
        print(f"| `{r['_name']}` | {c['started']} -> {c['ended']} "
              f"({c['elapsed_s']:g} s) | `--priority-mode {c['priority_mode']} "
              f"--duration {c['duration_s']:g} --floor-deadline "
              f"{c['floor_deadline_s']:g}`{tb} |")
    print()
    print("### One row per run")
    print()
    print(wide_table(runs))
    print()
    print("### Every metric, one run per column")
    print()
    print(table(runs, heads))
    if a.floor_dist:
        print()
        print(f"### Floor distribution — `"
              f"{os.path.basename(os.path.normpath(a.floor_dist))}`")
        print()
        print(floor_dist(load(a.floor_dist)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
