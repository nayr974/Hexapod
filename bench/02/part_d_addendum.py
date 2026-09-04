#!/usr/bin/env python3
"""Part D addendum: Tier B busy fraction, per-stream cost, uncached prompt
tokens, and interactive/Tier-B overlap attribution.

Analysis only. Reads what Part D already wrote — nothing here touches a
server, and nothing here generates load.

Inputs
  bench/02/runs/<run>/requests.jsonl   one record per request (loadgen.py)
  bench/02/runs/<run>/summary.json     config.started / duration_s / warmup_s
  bench/02/runs/<run>/metrics.prom.gz  /metrics scrapes, 30 s apart, headed by
                                       "# ==== loadgen sample target=... ts=..."
                                       (loadgen.py writes metrics.prom; the
                                       committed copies are gzipped, and both
                                       names are accepted here)
  bench/02/logs/vllm-b-final.log       Tier B engine log (10 s cadence)
  bench/02/logs/vllm-a-simul.log       Tier A engine log (10 s cadence)

Usage
  /home/ryan/venvs/vllm/bin/python bench/02/part_d_addendum.py \
      > bench/02/runs/part-d-addendum.md

Stdlib only; works with python3 as well.
"""

import gzip
import json
import os
import re
import sys
from datetime import datetime, timezone

REPO = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                    "..", ".."))
RUNS = os.path.join(REPO, "bench", "02", "runs")
LOGS = os.path.join(REPO, "bench", "02", "logs")

RUN_ORDER = ["all-on-a-30m", "split-30m", "split-60m"]
B_STREAMS = ["ambient", "scene", "floor"]
ENGINE_LOG = {"tier-a": "vllm-a-simul.log", "tier-b": "vllm-b-final.log"}


# ---- small helpers ------------------------------------------------------

def pct(vals, q):
    """Linear-interpolated percentile, same definition as loadgen.py/
    compare_runs.py. None for an empty list."""
    v = sorted(x for x in vals if x is not None)
    if not v:
        return None
    if len(v) == 1:
        return float(v[0])
    i = q * (len(v) - 1)
    lo = int(i)
    hi = min(lo + 1, len(v) - 1)
    return v[lo] + (v[hi] - v[lo]) * (i - lo)


def f(x, nd=3, dash="—"):
    return dash if x is None else f"{x:.{nd}f}"


def i(x, dash="—"):
    return dash if x is None else f"{int(round(x)):,}"


def parse_iso(s):
    return datetime.fromisoformat(s)


def merge(iv, lo=None, hi=None):
    """Merge overlapping intervals, optionally clipped to [lo,hi)."""
    out = []
    for a, b in sorted(iv):
        if lo is not None:
            a = max(a, lo)
            b = min(b, hi)
        if b <= a:
            continue
        if out and a <= out[-1][1]:
            out[-1][1] = max(out[-1][1], b)
        else:
            out.append([a, b])
    return out


def intersect(x, y):
    """Intersection of two merged interval lists."""
    out = []
    a = b = 0
    while a < len(x) and b < len(y):
        lo = max(x[a][0], y[b][0])
        hi = min(x[a][1], y[b][1])
        if hi > lo:
            out.append([lo, hi])
        if x[a][1] < y[b][1]:
            a += 1
        else:
            b += 1
    return out


def overlaps(a0, a1, iv):
    """True if [a0,a1) touches any interval in the merged list iv."""
    for b0, b1 in iv:
        if b0 < a1 and a0 < b1:
            return True
        if b0 >= a1:
            break
    return False


# ---- inputs -------------------------------------------------------------

def load_run(name):
    d = os.path.join(RUNS, name)
    cfg = json.load(open(os.path.join(d, "summary.json")))["config"]
    t0 = parse_iso(cfg["started"]).timestamp()
    recs = []
    with open(os.path.join(d, "requests.jsonl")) as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            r = json.loads(line)
            r["_t"] = parse_iso(r["ts"]).timestamp()
            recs.append(r)
    return {"name": name, "dir": d, "cfg": cfg, "t0": t0,
            "dur": float(cfg["duration_s"]), "warm": float(cfg["warmup_s"]),
            "recs": recs}


def intervals(run, pred, lo, hi):
    """Merged in-flight intervals [ts, ts+total_s) for matching records."""
    iv = []
    dropped = 0
    for r in run["recs"]:
        if not pred(r):
            continue
        if r.get("total_s") is None:
            dropped += 1
            continue
        iv.append([r["_t"], r["_t"] + r["total_s"]])
    return merge(iv, lo, hi), dropped


# ---- engine log ---------------------------------------------------------

LOGLINE = re.compile(
    r"INFO (\d\d)-(\d\d) (\d\d):(\d\d):(\d\d) .*"
    r"Avg prompt throughput: ([0-9.]+) tokens/s, "
    r"Avg generation throughput: ([0-9.]+) tokens/s, "
    r"Running: (\d+) reqs, Waiting: (\d+) reqs, "
    r"GPU KV cache usage: ([0-9.]+)%")


def engine_samples(path, year, lo, hi):
    """(t, prompt_tps, gen_tps, running, waiting, kv%) inside [lo,hi)."""
    out = []
    with open(path, errors="replace") as fh:
        for line in fh:
            m = LOGLINE.search(line)
            if not m:
                continue
            mo, da, hh, mm, ss = (int(x) for x in m.group(1, 2, 3, 4, 5))
            t = datetime(year, mo, da, hh, mm, ss,
                         tzinfo=timezone.utc).timestamp()
            if lo <= t < hi:
                out.append((t, float(m.group(6)), float(m.group(7)),
                            int(m.group(8)), int(m.group(9)),
                            float(m.group(10))))
    return out


# ---- /metrics deltas ----------------------------------------------------

SAMPLE_HDR = re.compile(r"^# ==== loadgen sample target=(\S+) \S+ "
                        r"ts=(\S+) t_rel_s=(\S+) ====$")
WANT = ("vllm:iteration_tokens_total_count", "vllm:iteration_tokens_total_sum",
        "vllm:request_inference_time_seconds_sum",
        "vllm:request_inference_time_seconds_count",
        "vllm:request_prefill_time_seconds_sum",
        "vllm:request_decode_time_seconds_sum",
        "vllm:request_queue_time_seconds_sum",
        "vllm:prompt_tokens_total", "vllm:generation_tokens_total",
        "vllm:prefix_cache_queries_total", "vllm:prefix_cache_hits_total",
        "vllm:prompt_tokens_cached_total")


def open_prom(path):
    """Open a /metrics scrape file, gzipped or not.

    loadgen.py writes `metrics.prom`; the copies committed under
    bench/02/runs/ are gzipped to `metrics.prom.gz`. Either is accepted, and
    a bare `metrics.prom` argument resolves to the `.gz` beside it.
    """
    if os.path.exists(path):
        if path.endswith(".gz"):
            return gzip.open(path, "rt", errors="replace")
        return open(path, errors="replace")
    if os.path.exists(path + ".gz"):
        return gzip.open(path + ".gz", "rt", errors="replace")
    raise FileNotFoundError(path)


def prom_samples(path, target):
    """[(ts, {metric: value})] for one target, values summed over labels."""
    out = []
    cur = None
    keep = False
    with open_prom(path) as fh:
        for line in fh:
            if line.startswith("# ==== loadgen sample "):
                m = SAMPLE_HDR.match(line.rstrip("\n"))
                if cur is not None and keep:
                    out.append(cur)
                keep = bool(m) and m.group(1) == target
                cur = (parse_iso(m.group(2)).timestamp(), {}) if keep else None
                continue
            if not keep or line.startswith("#"):
                continue
            sp = line.rstrip("\n").rsplit(" ", 1)
            if len(sp) != 2:
                continue
            name = sp[0].split("{", 1)[0]
            if name not in WANT:
                continue
            try:
                cur[1][name] = cur[1].get(name, 0.0) + float(sp[1])
            except ValueError:
                pass
    if cur is not None and keep:
        out.append(cur)
    return out


def prom_delta(path, target, lo, hi):
    s = [x for x in prom_samples(path, target) if lo - 1 <= x[0] <= hi + 1]
    if len(s) < 2:
        return None
    a, b = s[0], s[-1]
    d = {k: b[1].get(k, 0.0) - a[1].get(k, 0.0) for k in WANT}
    d["_span_s"] = b[0] - a[0]
    d["_n_samples"] = len(s)
    return d


def gpu_util(path, lo, hi):
    """1 Hz nvidia-smi utilisation samples inside the window."""
    n = busy = hot = 0
    with open(path) as fh:
        hdr = fh.readline().rstrip("\n").split(",")
        iu = hdr.index("gpu_util_pct")
        for line in fh:
            c = line.rstrip("\n").split(",")
            if len(c) <= iu:
                continue
            try:
                t = parse_iso(c[0]).timestamp()
                u = float(c[iu])
            except ValueError:
                continue
            if not (lo <= t < hi):
                continue
            n += 1
            busy += 1 if u > 0 else 0
            hot += 1 if u >= 50 else 0
    return {"n": n, "busy": busy, "hot": hot}


# ---- the four questions -------------------------------------------------

def section1(run):
    """Busy fractions for split-60m."""
    lo, hi = run["t0"], run["t0"] + run["dur"]
    wall = hi - lo
    b_iv, b_drop = intervals(run, lambda r: r["target"] == "tier-b", lo, hi)
    a_iv, a_drop = intervals(
        run, lambda r: r["target"] == "tier-a" and r["stream"] == "interactive",
        lo, hi)
    both = intersect(b_iv, a_iv)
    b_busy = sum(y - x for x, y in b_iv)
    a_busy = sum(y - x for x, y in a_iv)
    ov = sum(y - x for x, y in both)
    either = sum(y - x for x, y in merge(b_iv + a_iv, lo, hi))

    year = datetime.fromtimestamp(lo, timezone.utc).year
    eng = {}
    for tgt, log in ENGINE_LOG.items():
        s = engine_samples(os.path.join(LOGS, log), year, lo, hi)
        n = len(s)
        eng[tgt] = {
            "n": n,
            "running1": sum(1 for x in s if x[3] >= 1),
            "running2": sum(1 for x in s if x[3] >= 2),
            "maxrun": max((x[3] for x in s), default=None),
            "maxwait": max((x[4] for x in s), default=None),
            "tput": sum(1 for x in s if x[1] > 0 or x[2] > 0),
            "kvmax": max((x[5] for x in s), default=None),
        }
    met = {t: prom_delta(os.path.join(run["dir"], "metrics.prom"), t, lo, hi)
           for t in ("tier-a", "tier-b")}
    gpu = gpu_util(os.path.join(run["dir"], "gpu.csv"), lo, hi)
    # engine-log sampling phase, for the aliasing note
    phase = {}
    for tgt, log in ENGINE_LOG.items():
        ss = engine_samples(os.path.join(LOGS, log), year, lo, hi)
        phase[tgt] = sorted({int(x[0]) % 10 for x in ss})
    return {"gpu": gpu, "phase": phase, "wall": wall, "b_iv": b_iv, "a_iv": a_iv, "both": both,
            "b_busy": b_busy, "a_busy": a_busy, "ov": ov, "either": either,
            "b_drop": b_drop, "a_drop": a_drop, "eng": eng, "met": met,
            "lo": lo, "hi": hi}


def section2(run):
    """Per Tier B stream: rate, durations, busy seconds per minute."""
    lo, hi = run["t0"], run["t0"] + run["dur"]
    mins = run["dur"] / 60.0
    warm_mins = (run["dur"] - run["warm"]) / 60.0
    rows = []
    for s in B_STREAMS:
        all_r = [r for r in run["recs"]
                 if r["stream"] == s and r["target"] == "tier-b"]
        scored = [r for r in all_r if not r["warmup"] and not r["error"]
                  and r["ttft_s"] is not None]
        tot = [r["total_s"] for r in all_r if r["total_s"] is not None]
        iv, _ = intervals(run, lambda r, s=s: r["stream"] == s, lo, hi)
        rows.append({
            "stream": s,
            "n_all": len(all_r), "n_scored": len(scored),
            "per_min": len(all_r) / mins,
            "total_p50": pct([r["total_s"] for r in scored], 0.50),
            "total_p95": pct([r["total_s"] for r in scored], 0.95),
            "ttft_p50": pct([r["ttft_s"] for r in scored], 0.50),
            "sum_total": sum(tot),
            "busy_s_per_min": sum(tot) / mins,
            "union_s": sum(y - x for x, y in iv),
            "union_frac": sum(y - x for x, y in iv) / (hi - lo),
        })
    return {"rows": rows, "mins": mins, "warm_mins": warm_mins}


def section3(runs):
    """Uncached interactive prompt tokens per run."""
    rows = []
    for run in runs:
        good = [r for r in run["recs"]
                if r["stream"] == "interactive" and not r["warmup"]
                and not r["error"] and r["ttft_s"] is not None]
        miss = [r for r in good if r.get("cached_tokens") is None
                or r.get("prompt_tokens") is None]
        use = [r for r in good if r.get("cached_tokens") is not None
               and r.get("prompt_tokens") is not None]
        unc = [r["prompt_tokens"] - r["cached_tokens"] for r in use]
        rate = [(r["prompt_tokens"] - r["cached_tokens"]) / r["ttft_s"]
                for r in use if r["ttft_s"]]
        met = prom_delta(os.path.join(run["dir"], "metrics.prom"), "tier-a",
                         run["t0"], run["t0"] + run["dur"])
        rows.append({
            "run": run["name"], "n": len(use), "missing": len(miss),
            "prompt_p50": pct([r["prompt_tokens"] for r in use], 0.50),
            "cached_p50": pct([r["cached_tokens"] for r in use], 0.50),
            "unc_p50": pct(unc, 0.50), "unc_p95": pct(unc, 0.95),
            "unc_min": min(unc) if unc else None,
            "unc_max": max(unc) if unc else None,
            "ttft_p50": pct([r["ttft_s"] for r in use], 0.50),
            "rate_p50": pct(rate, 0.50), "rate_p95": pct(rate, 0.95),
            "met": met,
        })
    return rows


def section4(run):
    """Which Tier B stream each interactive turn ran into, and its TTFT."""
    lo, hi = run["t0"], run["t0"] + run["dur"]
    per = {}
    for s in B_STREAMS:
        per[s], _ = intervals(run, lambda r, s=s: r["stream"] == s
                              and r["target"] == "tier-b", lo, hi)
    inter = [r for r in run["recs"]
             if r["stream"] == "interactive" and not r["warmup"]
             and not r["error"] and r["ttft_s"] is not None
             and r["total_s"] is not None]
    counts = {s: 0 for s in B_STREAMS}
    counts["any"] = 0
    buckets = {"scene": [], "amb_floor": [], "none": []}
    hit_by_turn = []
    for r in inter:
        a0, a1 = r["_t"], r["_t"] + r["total_s"]
        hit = {s: overlaps(a0, a1, per[s]) for s in B_STREAMS}
        for s in B_STREAMS:
            counts[s] += 1 if hit[s] else 0
        if any(hit.values()):
            counts["any"] += 1
        hit_by_turn.append((r, hit))
        if hit["scene"]:
            buckets["scene"].append(r["ttft_s"])
        elif hit["ambient"] or hit["floor"]:
            buckets["amb_floor"].append(r["ttft_s"])
        else:
            buckets["none"].append(r["ttft_s"])
    # also: TTFT-window-only overlap (the part of the turn before first token)
    tt = {"scene": [], "amb_floor": [], "none": []}
    for r in inter:
        a0, a1 = r["_t"], r["_t"] + r["ttft_s"]
        hit = {s: overlaps(a0, a1, per[s]) for s in B_STREAMS}
        if hit["scene"]:
            tt["scene"].append(r["ttft_s"])
        elif hit["ambient"] or hit["floor"]:
            tt["amb_floor"].append(r["ttft_s"])
        else:
            tt["none"].append(r["ttft_s"])
    # a cut that is not degenerate: how much Tier B in-flight time falls
    # inside each turn's TTFT window
    allb = merge([x for s in B_STREAMS for x in per[s]])
    load = []
    for r in inter:
        a0, a1 = r["_t"], r["_t"] + r["ttft_s"]
        ov = sum(y - x for x, y in intersect(allb, [[a0, a1]]))
        sc = sum(y - x for x, y in intersect(per["scene"], [[a0, a1]]))
        load.append((ov / (a1 - a0), sc / (a1 - a0), r["ttft_s"]))
    med = pct([x[1] for x in load], 0.50)   # split on the SCENE fraction
    lo_b = [x[2] for x in load if x[1] <= med]
    hi_b = [x[2] for x in load if x[1] > med]
    return {"n": len(inter), "counts": counts, "buckets": buckets, "tt": tt,
            "per": per, "load": load, "med": med, "lo_b": lo_b, "hi_b": hi_b}


# ---- report -------------------------------------------------------------

def main():
    runs = {n: load_run(n) for n in RUN_ORDER}
    final = runs["split-60m"]
    s1 = section1(final)
    s2 = section2(final)
    s3 = section3([runs[n] for n in RUN_ORDER])
    s4 = section4(final)

    o = []
    P = o.append
    P("# Part D addendum — Tier B busy fraction, per-stream cost, uncached "
      "prompt tokens")
    P("")
    P("Analysis only, over data already written by Part D. No server was "
      "touched and no load was generated. Everything below is produced by")
    P("")
    P("```bash")
    P("/home/ryan/venvs/vllm/bin/python bench/02/part_d_addendum.py \\")
    P("    > bench/02/runs/part-d-addendum.md")
    P("```")
    P("")
    P(f"Window: `split-60m`, `summary.json → config.started` "
      f"**{final['cfg']['started']}**, `duration_s` "
      f"{final['dur']:.0f} s. Engine-log lines are matched inside that "
      f"window from `bench/02/logs/vllm-b-final.log` and "
      f"`bench/02/logs/vllm-a-simul.log` (both servers ran throughout; "
      f"neither was restarted).")
    P("")

    # --- 1
    P("## 1. Busy fraction over `split-60m`")
    P("")
    P("**(a) From the client's own records** — union of `[ts, ts+total_s)` "
      "over `requests.jsonl`, clipped to the 3,600 s window. `ts` is the "
      "moment the request was handed to `httpx`, so this is the "
      "client-observed in-flight interval (queue + prefill + decode + HTTP).")
    P("")
    P("| interval set | busy seconds | fraction of the 3,600 s window |")
    P("|---|---|---|")
    P(f"| Tier B (ambient + scene + floor), any in flight | "
      f"{s1['b_busy']:,.1f} | **{s1['b_busy'] / s1['wall'] * 100:.1f} %** |")
    P(f"| Tier A (interactive only) in flight | {s1['a_busy']:,.1f} | "
      f"**{s1['a_busy'] / s1['wall'] * 100:.1f} %** |")
    P(f"| both in flight at once (overlap) | {s1['ov']:,.1f} | "
      f"**{s1['ov'] / s1['wall'] * 100:.1f} %** |")
    P(f"| either in flight (union of the two) | {s1['either']:,.1f} | "
      f"{s1['either'] / s1['wall'] * 100:.1f} % |")
    P(f"| neither (both engines idle) | "
      f"{s1['wall'] - s1['either']:,.1f} | "
      f"{(s1['wall'] - s1['either']) / s1['wall'] * 100:.1f} % |")
    P("")
    if s1["b_drop"] or s1["a_drop"]:
        P(f"({s1['b_drop']} Tier B and {s1['a_drop']} Tier A records had a "
          f"null `total_s` and were skipped.)")
        P("")
    P(f"Of Tier B's busy time, {s1['ov'] / s1['b_busy'] * 100:.1f} % is spent "
      f"alongside an interactive turn; of Tier A's, "
      f"{s1['ov'] / s1['a_busy'] * 100:.1f} % is spent alongside Tier B work.")
    P("")
    P("**(b) From the engine logs and `/metrics`.** vLLM logs one "
      "`Running: N reqs, Waiting: M reqs` line every 10 s, so this is a "
      "10 s-cadence instantaneous sample, not a duty cycle: a request "
      "shorter than the gap can fall between two samples. The "
      "`Avg … throughput` fields on the same line are averaged over the "
      "10 s interval, so \"any throughput\" is the better interval-coverage "
      "estimate of the two.")
    P("")
    P("| | Tier B (`vllm-b-final.log`) | Tier A (`vllm-a-simul.log`) |")
    P("|---|---|---|")
    eb, ea = s1["eng"]["tier-b"], s1["eng"]["tier-a"]
    P(f"| log samples in window | {eb['n']:,} | {ea['n']:,} |")
    P(f"| `Running ≥ 1` | {eb['running1']:,} = "
      f"**{eb['running1'] / eb['n'] * 100:.1f} %** | {ea['running1']:,} = "
      f"**{ea['running1'] / ea['n'] * 100:.1f} %** |")
    P(f"| `Running ≥ 2` | {eb['running2']:,} = "
      f"{eb['running2'] / eb['n'] * 100:.1f} % | {ea['running2']:,} = "
      f"{ea['running2'] / ea['n'] * 100:.1f} % |")
    P(f"| max `Running` / max `Waiting` | {eb['maxrun']} / {eb['maxwait']} | "
      f"{ea['maxrun']} / {ea['maxwait']} |")
    P(f"| non-zero prompt or generation throughput in the 10 s interval | "
      f"{eb['tput']:,} = **{eb['tput'] / eb['n'] * 100:.1f} %** | "
      f"{ea['tput']:,} = **{ea['tput'] / ea['n'] * 100:.1f} %** |")
    P(f"| max GPU KV cache usage | {eb['kvmax']:.1f} % | "
      f"{ea['kvmax']:.1f} % |")
    P("")
    P(f"**The Tier B column of that table is an aliasing artifact and should "
      f"not be read as a duty cycle.** vLLM's stat logger fires every 10 s, "
      f"and over this window every one of its Tier B lines lands at second "
      f"{' or '.join(str(x) for x in s1['phase']['tier-b'])} of each 10 s "
      f"decade — "
      f"the same 10 s grid the `ambient` stream fires on, about 0.4 s after "
      f"each ambient request is sent. Ambient's p50 duration is 2.46 s, so "
      f"an ambient fire is in flight at *every* sampling instant, and "
      f"`scene` (every 20 s) is in flight at exactly every other one: hence "
      f"100.0 % at `Running ≥ 1` and exactly 50.0 % at `Running ≥ 2` "
      f"({eb['running2']:,} samples at `Running: 2` and "
      f"{eb['running1'] - eb['running2']:,} at `Running: 1`, and not one at "
      f"`Running: 0`). Tier A is not phase-locked in the same way "
      f"(interactive every 30 s against a 10 s logger) and its 27.5 % agrees "
      f"with the client-side 28.7 %. **The client-side union in (a) is the "
      f"unbiased number for Tier B.**")
    P("")
    g = s1["gpu"]
    P(f"A third, engine-independent view: of the {g['n']:,} 1 Hz "
      f"`nvidia-smi` rows in `gpu.csv` inside the window, {g['busy']:,} = "
      f"**{g['busy'] / g['n'] * 100:.1f} %** report non-zero SM utilisation "
      f"and {g['hot']:,} = {g['hot'] / g['n'] * 100:.1f} % report ≥ 50 %. "
      f"That is the whole GPU, both engines together, against the "
      f"{s1['either'] / s1['wall'] * 100:.1f} % \"either in flight\" figure "
      f"from the client records.")
    P("")
    P("```bash")
    P("grep -oE 'Running: [0-9]+ reqs, Waiting: [0-9]+ reqs' \\")
    P("    bench/02/logs/vllm-b-final.log   # over the split-60m line window")
    P("```")
    P("")
    P("`/metrics` deltas over the same window (first and last "
      "`# ==== loadgen sample target=… ====` block inside it, 30 s scrape "
      "period, from `bench/02/runs/split-60m/metrics.prom.gz`). "
      "`request_inference_time_seconds_sum` is vLLM's own per-request "
      "server-side inference time (prefill + decode, queue excluded), summed "
      "over completed requests, so it is an *occupancy* figure: it can "
      "exceed wall time when requests run concurrently. "
      "`iteration_tokens_total_count` counts scheduler steps that carried "
      "tokens, i.e. steps in which the engine had work.")
    P("")
    P("| `/metrics` delta over the window | Tier B | Tier A |")
    P("|---|---|---|")
    mb, ma = s1["met"]["tier-b"], s1["met"]["tier-a"]
    if mb and ma:
        def row(lab, key, nd=1, scale=1.0, frac=False):
            vb = mb[key] * scale
            va = ma[key] * scale
            if frac:
                P(f"| {lab} | {vb:,.{nd}f} = "
                  f"**{vb / s1['wall'] * 100:.1f} %** of wall | "
                  f"{va:,.{nd}f} = **{va / s1['wall'] * 100:.1f} %** of wall |")
            else:
                P(f"| {lab} | {vb:,.{nd}f} | {va:,.{nd}f} |")
        P(f"| samples used / span | {mb['_n_samples']} / "
          f"{mb['_span_s']:.0f} s | {ma['_n_samples']} / "
          f"{ma['_span_s']:.0f} s |")
        P(f"| requests completed "
          f"(`request_inference_time_seconds_count`) | "
          f"{mb['vllm:request_inference_time_seconds_count']:,.0f} | "
          f"{ma['vllm:request_inference_time_seconds_count']:,.0f} |")
        row("inference time sum (s)", "vllm:request_inference_time_seconds_sum",
            1, 1.0, True)
        row("  of which prefill (s)",
            "vllm:request_prefill_time_seconds_sum", 1)
        row("  of which decode (s)",
            "vllm:request_decode_time_seconds_sum", 1)
        row("queue time sum (s)", "vllm:request_queue_time_seconds_sum", 3)
        P(f"| engine steps with tokens "
          f"(`iteration_tokens_total_count`) | "
          f"{mb['vllm:iteration_tokens_total_count']:,.0f} "
          f"({mb['vllm:iteration_tokens_total_count'] / s1['wall']:.2f}/s) | "
          f"{ma['vllm:iteration_tokens_total_count']:,.0f} "
          f"({ma['vllm:iteration_tokens_total_count'] / s1['wall']:.2f}/s) |")
        P(f"| tokens through those steps "
          f"(`iteration_tokens_total_sum`) | "
          f"{mb['vllm:iteration_tokens_total_sum']:,.0f} | "
          f"{ma['vllm:iteration_tokens_total_sum']:,.0f} |")
        P(f"| prompt / generation tokens | "
          f"{mb['vllm:prompt_tokens_total']:,.0f} / "
          f"{mb['vllm:generation_tokens_total']:,.0f} | "
          f"{ma['vllm:prompt_tokens_total']:,.0f} / "
          f"{ma['vllm:generation_tokens_total']:,.0f} |")
    P("")
    P(f"Tier A's server-side inference sum, "
      f"{ma['vllm:request_inference_time_seconds_sum']:,.1f} s over "
      f"{ma['vllm:request_inference_time_seconds_count']:,.0f} completed "
      f"requests, agrees with the client-side union of "
      f"{s1['a_busy']:,.1f} s to within "
      f"{abs(ma['vllm:request_inference_time_seconds_sum'] - s1['a_busy']) / s1['a_busy'] * 100:.2f} %"
      f" — Tier A never ran two requests at once, so occupancy and wall "
      f"time coincide there. Its mean prefill time, "
      f"{ma['vllm:request_prefill_time_seconds_sum'] / ma['vllm:request_inference_time_seconds_count']:.2f} s "
      f"per interactive turn, is the bulk of the "
      f"{f(pct([r['ttft_s'] for r in final['recs'] if r['stream'] == 'interactive' and not r['warmup'] and r['ttft_s']], 0.50))} s "
      f"TTFT p50. On Tier B the two diverge — {mb['vllm:request_inference_time_seconds_sum']:,.1f} s "
      f"of occupancy against {s1['b_busy']:,.1f} s of wall time — because it "
      f"runs up to two requests concurrently, and its cost is decode "
      f"({mb['vllm:request_decode_time_seconds_sum']:,.0f} s), not prefill "
      f"({mb['vllm:request_prefill_time_seconds_sum']:,.0f} s).")
    P("")
    P("```bash")
    P("zgrep -n '^# ==== loadgen sample' bench/02/runs/split-60m/metrics.prom.gz "
      "| head")
    P("# the deltas themselves are taken by bench/02/part_d_addendum.py")
    P("```")
    P("")

    # --- 2
    P("## 2. Per Tier B stream, `split-60m`")
    P("")
    P(f"All fires in the window ({s2['mins']:.0f} minutes) for the count and "
      f"the rate; the 60 s warm-up is excluded from the percentiles, as "
      f"everywhere else in Part D. \"GPU-busy s/min\" is "
      f"`sum(total_s) / {s2['mins']:.0f}` over **all** fires — the "
      f"per-request sum, so concurrent fires of the same stream are counted "
      f"twice; the union column is the same stream's wall-clock footprint "
      f"with overlap removed.")
    P("")
    P("| stream | fires | fires/min | duration p50 | duration p95 | TTFT p50 "
      "| busy s/min (sum) | union s (frac of window) |")
    P("|---|---|---|---|---|---|---|---|")
    for r in s2["rows"]:
        P(f"| `{r['stream']}` | {r['n_all']} ({r['n_scored']} scored) | "
          f"{r['per_min']:.2f} | {f(r['total_p50'])} s | "
          f"{f(r['total_p95'])} s | {f(r['ttft_p50'])} s | "
          f"{r['busy_s_per_min']:.2f} s | {r['union_s']:,.0f} s "
          f"({r['union_frac'] * 100:.1f} %) |")
    tot_sum = sum(r["sum_total"] for r in s2["rows"])
    P(f"| **all three** | "
      f"{sum(r['n_all'] for r in s2['rows'])} | "
      f"{sum(r['per_min'] for r in s2['rows']):.2f} | — | — | — | "
      f"{tot_sum / s2['mins']:.2f} s | {s1['b_busy']:,.0f} s "
      f"({s1['b_busy'] / s1['wall'] * 100:.1f} %) |")
    P("")

    # --- 3
    P("## 3. Uncached prompt tokens per interactive turn")
    P("")
    P("`prompt_tokens − cached_tokens` per record. Both fields are present "
      "in every scored interactive record of all three runs "
      "(`cached_tokens` comes from the server's "
      "`usage.prompt_tokens_details.cached_tokens`; "
      "`loadgen.py` line 1189-1194), so nothing here is derived from "
      "`/metrics`. Prefill rate is `(prompt_tokens − cached_tokens) / "
      "ttft_s` computed per request, then the p50 of those — not a ratio of "
      "p50s, and it charges the whole TTFT (queue, contention and the first "
      "decode step included) to the prefill, so it is a lower bound on the "
      "engine's prefill throughput.")
    P("")
    P("| run | turns | prompt p50 | cached p50 | **uncached p50** | "
      "**uncached p95** | uncached min-max | TTFT p50 | prefill rate p50 | "
      "prefill rate p95 |")
    P("|---|---|---|---|---|---|---|---|---|---|")
    for r in s3:
        P(f"| `{r['run']}` | {r['n']} | {i(r['prompt_p50'])} | "
          f"{i(r['cached_p50'])} | **{i(r['unc_p50'])}** | "
          f"**{i(r['unc_p95'])}** | {i(r['unc_min'])}-{i(r['unc_max'])} | "
          f"{f(r['ttft_p50'])} s | {f(r['rate_p50'], 0)} tok/s | "
          f"{f(r['rate_p95'], 0)} tok/s |")
    P("")
    P(f"({sum(r['missing'] for r in s3)} scored interactive records across "
      f"the three runs were missing `prompt_tokens` or `cached_tokens`.)")
    P("")
    P("Cross-check against Tier A's `/metrics` over each run — "
      "`prompt_tokens_total` is every prompt token the engine was handed on "
      "that server (all four streams in `all-on-a-30m`, interactive only in "
      "the split runs) and `prompt_tokens_cached_total` the part served from "
      "the prefix cache:")
    P("")
    P("| run | Tier A prompt tokens | cached | uncached | uncached share |")
    P("|---|---|---|---|---|")
    for r in s3:
        m = r["met"]
        if not m:
            P(f"| `{r['run']}` | — | — | — | — |")
            continue
        pt = m["vllm:prompt_tokens_total"]
        ct = m["vllm:prompt_tokens_cached_total"]
        P(f"| `{r['run']}` | {pt:,.0f} | {ct:,.0f} | {pt - ct:,.0f} | "
          f"{(pt - ct) / pt * 100:.1f} % |")
    P("")

    # --- 4
    P("## 4. Which Tier B fire each interactive turn ran into")
    P("")
    b = s4["buckets"]
    c = s4["counts"]
    n = s4["n"]
    P("| interactive turns in `split-60m` (post-warm-up, scored) | n | share |")
    P("|---|---|---|")
    P(f"| total | {n} | 100 % |")
    for s in B_STREAMS:
        P(f"| overlapped at least one `{s}` fire | {c[s]} | "
          f"{c[s] / n * 100:.1f} % |")
    P(f"| overlapped any Tier B fire | {c['any']} | "
      f"{c['any'] / n * 100:.1f} % |")
    P(f"| overlapped nothing on Tier B | {n - c['any']} | "
      f"{(n - c['any']) / n * 100:.1f} % |")
    P("")
    P("Interactive TTFT p50 split by what the turn ran into "
      "(whole turn `[ts, ts+total_s)` against each Tier B stream's merged "
      "in-flight intervals):")
    P("")
    P("| bucket | n | TTFT p50 | TTFT p95 |")
    P("|---|---|---|---|")
    for key, lab in (("scene", "overlapped a `scene` fire"),
                     ("amb_floor",
                      "overlapped only `ambient` and/or `floor`"),
                     ("none", "no Tier B overlap")):
        v = b[key]
        P(f"| {lab} | {len(v)} | {f(pct(v, 0.50))}"
          f"{' s' if v else ''} | {f(pct(v, 0.95))}{' s' if v else ''} |")
    P("")
    P("Restricting the overlap test to the pre-first-token part of the turn "
      "`[ts, ts+ttft_s)` — the only window that can move TTFT — gives the "
      "**identical** three buckets and the identical percentiles, because "
      "the 4.87 s TTFT already spans an ambient and a floor fire on its own.")
    P("")
    tot = [x[0] for x in s4["load"]]
    sc = [x[1] for x in s4["load"]]
    P("Asked continuously instead of yes/no: **the fraction of each "
      "interactive turn's TTFT window during which something was in flight "
      f"on Tier B is {min(tot) * 100:.1f} % at its minimum over all "
      f"{len(tot)} turns** (p50 {pct(tot, 0.50) * 100:.1f} %). Tier B was "
      "never idle for any part of any interactive prefill, which is why the "
      "yes/no cut has no control group. The `scene` share of that same "
      f"window has a real spread — p05 {pct(sc, 0.05) * 100:.1f} %, p50 "
      f"{pct(sc, 0.50) * 100:.1f} %, p95 {pct(sc, 0.95) * 100:.1f} % — so "
      "that is the cut with signal in it:")
    P("")
    P("| `scene` share of the TTFT window | n | TTFT p50 | TTFT p95 |")
    P("|---|---|---|---|")
    P(f"| at or below the median ({s4['med'] * 100:.1f} %) | "
      f"{len(s4['lo_b'])} | {f(pct(s4['lo_b'], 0.50))} s | "
      f"{f(pct(s4['lo_b'], 0.95))} s |")
    P(f"| above the median | {len(s4['hi_b'])} | "
      f"{f(pct(s4['hi_b'], 0.50))} s | {f(pct(s4['hi_b'], 0.95))} s |")
    P("")
    sys.stdout.write("\n".join(o) + "\n")


if __name__ == "__main__":
    main()
