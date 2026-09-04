#!/usr/bin/env python3
"""Part E: fold the loadgen run directories into bench/01/runs/COMPARISON.md.

Reads, per run directory, `summary.json` (written by loadgen.py) and `gpu.csv`
(written by gpu_sample.sh) and prints one markdown document: the three priority
runs side by side, then the 60-minute acceptance run.

    python3 bench/01/compare_runs.py bench/01/runs/prio-send-30m \
        bench/01/runs/prio-omit-30m bench/01/runs/prio-off-30m \
        --final bench/01/runs/final-60m > bench/01/runs/COMPARISON.md

No dependencies beyond the standard library. Every number here is copied from
those two files; nothing is recomputed from requests.jsonl except where noted.
"""
from __future__ import annotations
import argparse, csv, json, os, statistics, sys


def gpu_stats(path):
    o = {"rows": 0, "power_mean": None, "power_max": None, "temp_max": None,
         "sm_min": None, "sm_mean": None, "util_mean": None,
         "memavail_min_gib": None, "throttle": []}
    if not os.path.exists(path):
        return o
    pws, tps, sms, uts, mas, thr = [], [], [], [], [], set()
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
    if pws:
        o["power_mean"], o["power_max"] = statistics.mean(pws), max(pws)
    if tps:
        o["temp_max"] = max(tps)
    if sms:
        o["sm_min"], o["sm_mean"] = min(sms), statistics.mean(sms)
    if uts:
        o["util_mean"] = statistics.mean(uts)
    if mas:
        o["memavail_min_gib"] = min(mas) / 1048576.0
    o["throttle"] = sorted(thr)
    return o


def load(d):
    s = json.load(open(os.path.join(d, "summary.json")))
    s["_gpu"] = gpu_stats(os.path.join(d, "gpu.csv"))
    s["_dir"] = d
    s["_name"] = os.path.basename(os.path.normpath(d))
    snap = os.path.join(d, "snapshot-min30.txt")
    s["_snapshot"] = snap if os.path.exists(snap) else None
    return s


def n(v, nd=3, unit=""):
    if v is None:
        return "n/a"
    if isinstance(v, float):
        return f"{v:.{nd}f}{unit}"
    return f"{v}{unit}"


def rows_for(s):
    h, ps, m, g = s["headline"], s["per_stream"], s["vllm_metrics"], s["_gpu"]
    t = s["totals"]
    fl = ps["floor"]
    return {
        "interactive TTFT p50 (s)": n(h["interactive_ttft_p50"]),
        "interactive TTFT p95 (s)": n(h["interactive_ttft_p95"]),
        "interactive TTFT warm p50 (s)": n(h["interactive_ttft_warm_p50"]),
        "interactive TTFT warm p95 (s)": n(h["interactive_ttft_warm_p95"]),
        "interactive decode p50 (tok/s)": n(h["interactive_decode_tok_s_p50"], 2),
        "interactive total p50 (s)": n(ps["interactive"]["total_p50"]),
        "ambient TTFT p50 (s)": n(h["ambient_ttft_p50"]),
        "scene TTFT p50 (s)": n(h["scene_ttft_p50"]),
        "floor timeouts (count / of / rate)":
            f"{h['floor_timeouts']} / {h['floor_requests']} / "
            f"{h['floor_timeout_rate'] * 100:.1f} %",
        "requests (total / scored)": f"{t['requests']} / {t['requests_scored']}",
        "errors (non-timeout)": str(t["errors"]),
        "timeouts": str(t["timeouts"]),
        "interactive prompt_tokens p50": n(ps["interactive"]["prompt_tokens_p50"], 0),
        "interactive cached_tokens p50": n(ps["interactive"]["cached_tokens_p50"], 0),
        "prefix cache hit rate (metrics delta)":
            f"{m['prefix_cache_hit_rate']:.4f}" if m.get("prefix_cache_hit_rate")
            is not None else "n/a",
        "prefix cache hits / queries":
            f"{int(m['prefix_cache_hits_delta'])} / {int(m['prefix_cache_queries_delta'])}"
            if m.get("prefix_cache_queries_delta") is not None else "n/a",
        "MTP acceptance rate":
            f"{m['spec_decode_acceptance_rate']:.4f}"
            if m.get("spec_decode_acceptance_rate") is not None else "n/a",
        "MTP accepted / drafted":
            f"{int(m['spec_decode_accepted_delta'])} / {int(m['spec_decode_draft_delta'])}"
            if m.get("spec_decode_draft_delta") is not None else "n/a",
        "preemptions": n(m.get("preemptions_delta"), 0),
        "GPU power mean / max (W)":
            f"{n(g['power_mean'], 1)} / {n(g['power_max'], 1)}",
        "GPU temp max (C)": n(g["temp_max"], 0),
        "SM clock min / mean (MHz)":
            f"{n(g['sm_min'], 0)} / {n(g['sm_mean'], 0)}",
        "GPU util mean (%)": n(g["util_mean"], 1),
        "throttle reasons seen": ", ".join(g["throttle"]) or "n/a",
        "MemAvailable min (GiB)": n(g["memavail_min_gib"], 1),
        "gpu.csv samples": str(g["rows"]),
    }


def table(runs, headers):
    body = [rows_for(s) for s in runs]
    keys = list(body[0].keys())
    out = ["| metric | " + " | ".join(headers) + " |",
           "|---|" + "---|" * len(headers)]
    for k in keys:
        out.append("| " + k + " | " + " | ".join(b[k] for b in body) + " |")
    return "\n".join(out)


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("runs", nargs="+")
    p.add_argument("--final", default=None)
    p.add_argument("--headers", default=None,
                   help="comma-separated column headers for the side-by-side")
    a = p.parse_args(argv)
    runs = [load(d) for d in a.runs]
    heads = (a.headers.split(",") if a.headers else [r["_name"] for r in runs])
    print("| | |\n|---|---|")
    for r in runs:
        c = r["config"]
        print(f"| `{r['_name']}` | {c['started']} -> {c['ended']}, "
              f"priority-mode `{c['priority_mode']}`, {c['elapsed_s']} s |")
    print()
    print(table(runs, heads))
    if a.final:
        f = load(a.final)
        print()
        print(f"### {f['_name']}")
        print()
        print(table([f], [f["_name"]]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
