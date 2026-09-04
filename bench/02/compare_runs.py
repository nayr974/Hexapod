#!/usr/bin/env python3
"""Part D: fold the task 02 loadgen run directories into
bench/02/runs/COMPARISON.md.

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

    python3 bench/02/compare_runs.py \
        bench/02/runs/all-on-a-30m bench/02/runs/split-30m \
        --final bench/02/runs/split-60m \
        --floor-dist bench/02/runs/all-on-a-30m \
        > body.md

No dependencies beyond the standard library.
"""
from __future__ import annotations
import argparse, csv, json, os, statistics, sys

DEADLINES = (1.0, 1.5, 2.0, 2.5, 3.0)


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


def floor_records(d):
    """post-warmup floor records from requests.jsonl (loadgen scores
    `not warmup`)."""
    out = []
    p = os.path.join(d, "requests.jsonl")
    if not os.path.exists(p):
        return out
    with open(p) as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            r = json.loads(line)
            if r.get("stream") == "floor" and not r.get("warmup"):
                out.append(r)
    return out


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
    s["_floor"] = floor_records(d)
    snap = os.path.join(d, "snapshot-min30.txt")
    s["_snapshot"] = snap if os.path.exists(snap) else None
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

    rows = {
        "routing (interactive / ambient / scene / floor)":
            " / ".join(c["routing"][k] for k in
                       ("interactive", "ambient", "scene", "floor")),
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
