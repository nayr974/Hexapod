#!/usr/bin/env python3
"""Task 04 Part D analysis: one row per engine x arm, from the raw run dirs.

  python3 bench/04/runs/partD/analyze.py [engine ...]

Reads, per arm:
  load/summary.json     loadgen's own metrics (interactive/floor TTFT)
  gpu.csv               bench/04/gpu_sample.sh at 1 Hz
  times.txt             the ISO window of the arm
  with-stt/stt*/utterances.jsonl   the STT harness records, incremental

Percentiles use the same linear-interpolated pct() as loadgen.py and
stream_feed.py, so every number here is the same statistic as Part C's.
"""
import csv, json, math, os, sys
from datetime import datetime

REPO = "/home/ryan/Repos/Hexapod"
BASE = os.path.join(REPO, "bench/04/runs/partD")


def pct(vals, q):
    s = sorted(v for v in vals if v is not None)
    if not s:
        return None
    if len(s) == 1:
        return round(float(s[0]), 6)
    k = (len(s) - 1) * q
    f, c = math.floor(k), math.ceil(k)
    if f == c:
        return round(float(s[int(k)]), 6)
    return round(float(s[f]) * (c - k) + float(s[c]) * (k - f), 6)


def ts(x):
    return datetime.fromisoformat(x).timestamp()


def times(d):
    out = {}
    p = os.path.join(d, "times.txt")
    if os.path.exists(p):
        for line in open(p):
            if "=" in line:
                k, v = line.strip().split("=", 1)
                out[k] = v
    return out


def gpu(d, t0=None, t1=None):
    p = os.path.join(d, "gpu.csv")
    if not os.path.exists(p):
        return {}
    pw, ut, ma, n = [], [], [], 0
    for r in csv.DictReader(open(p)):
        try:
            t = ts(r["iso_timestamp"])
        except Exception:
            continue
        if t0 is not None and t < t0:
            continue
        if t1 is not None and t > t1:
            continue
        n += 1
        for col, sink in (("gpu_power_w", pw), ("gpu_util_pct", ut),
                          ("mem_available_kb", ma)):
            try:
                sink.append(float(r[col]))
            except (TypeError, ValueError):
                pass
    o = {"samples": n}
    if pw:
        o["power_mean"] = sum(pw) / len(pw)
        o["power_p90"] = pct(pw, 0.90)
        o["power_max"] = max(pw)
    if ut:
        o["util_mean"] = sum(ut) / len(ut)
        o["util_p90"] = pct(ut, 0.90)
    if ma:
        o["mem_start_gib"] = ma[0] / 1048576.0
        o["mem_min_gib"] = min(ma) / 1048576.0
        o["mem_end_gib"] = ma[-1] / 1048576.0
    return o


def load_metrics(d):
    p = os.path.join(d, "load", "summary.json")
    if not os.path.exists(p):
        return {}
    s = json.load(open(p))
    h = s["headline"]
    ps = s["per_stream"]
    return {
        "int_p50": h["interactive_ttft_p50"],
        "int_p95": h["interactive_ttft_p95"],
        "int_decode_p50": h.get("interactive_decode_tok_s_p50"),
        "amb_p50": h.get("ambient_ttft_p50"),
        "scene_p50": h.get("scene_ttft_p50"),
        "floor_p50": ps["floor"]["ttft_p50"],
        "floor_p95": ps["floor"]["ttft_p95"],
        "floor_timeouts": h.get("floor_timeouts"),
        "floor_requests": h.get("floor_requests"),
        "int_n": ps["interactive"]["requests"],
        "errors": sum(ps[k]["errors"] for k in ps),
        "started": s.get("started_iso") or s.get("started"),
        "ended": s.get("ended_iso") or s.get("ended"),
    }


def stt_metrics(w, t0, t1):
    """final latency over the utterances whose feed started inside [t0,t1]."""
    recs, passes = [], []
    for name in sorted(os.listdir(w)):
        if not (name == "stt" or name.startswith("stt-")):
            continue
        p = os.path.join(w, name, "utterances.jsonl")
        if not os.path.exists(p):
            continue
        n = 0
        for line in open(p):
            line = line.strip()
            if not line:
                continue
            try:
                r = json.loads(line)
            except Exception:
                continue
            recs.append(r)
            n += 1
        passes.append((name, n))
    inwin = []
    for r in recs:
        try:
            t = ts(r["started_iso"])
        except Exception:
            continue
        if t0 <= t <= t1:
            inwin.append(r)
    fl = [r.get("final_latency_s") for r in inwin
          if r.get("final_latency_s") is not None and not r.get("error")]
    pl, cl = [], []
    for r in inwin:
        for v in (r.get("partial_latency_s") or []):
            if v is not None:
                pl.append(v)
        c = r.get("chunk_late_s") or {}
        if c.get("p95") is not None:
            cl.append(c["p95"])
    return {
        "passes": passes,
        "n_total": len(recs),
        "n_window": len(inwin),
        "n_final": len(fl),
        "final_p50": pct(fl, 0.50),
        "final_p95": pct(fl, 0.95),
        "final_max": max(fl) if fl else None,
        "errors": sum(1 for r in inwin if r.get("error")),
        "timeouts": sum(1 for r in inwin if r.get("timed_out")),
        "partial_p50": pct(pl, 0.50) if pl else None,
        "partial_p95": pct(pl, 0.95) if pl else None,
        "feed_chunk_late_p95_of_utt_p95": pct(cl, 0.95) if cl else None,
        "feed_overrun_p95": pct([r.get("feed_overrun_s") for r in inwin], 0.95),
    }


def f(v, n=3):
    return "n/a" if v is None else ("%.*f" % (n, v))


def main(engines):
    out = {}
    for e in engines:
        d = os.path.join(BASE, e)
        out[e] = {}
        for arm in ("with-stt", "no-stt"):
            a = os.path.join(d, arm)
            if not os.path.isdir(a):
                continue
            tt = times(a)
            row = {"times": tt}
            row["load"] = load_metrics(a)
            lt0 = lt1 = None
            if tt.get("load_started"):
                lt0, lt1 = ts(tt["load_started"]), ts(tt["load_ended"])
            row["gpu_load_window"] = gpu(a, lt0, lt1)
            row["gpu_arm"] = gpu(a)
            if arm == "with-stt" and lt0:
                row["stt"] = stt_metrics(a, lt0, lt1)
            out[e][arm] = row
    print(json.dumps(out, indent=2, default=str))

    print("\n" + "=" * 118)
    print("%-20s %-9s %8s %8s %8s %8s %8s %9s %9s %9s" %
          ("engine", "arm", "intP50", "intP95", "flrP50", "flrP95",
           "decP50", "pwr_mean", "pwr_p90", "memMin"))
    print("=" * 118)
    for e in engines:
        for arm in ("with-stt", "no-stt"):
            r = out.get(e, {}).get(arm)
            if not r:
                continue
            L, G = r["load"], r["gpu_load_window"]
            print("%-20s %-9s %8s %8s %8s %8s %8s %9s %9s %9s" %
                  (e, arm, f(L.get("int_p50")), f(L.get("int_p95")),
                   f(L.get("floor_p50")), f(L.get("floor_p95")),
                   f(L.get("int_decode_p50"), 2), f(G.get("power_mean"), 1),
                   f(G.get("power_p90"), 1), f(G.get("mem_min_gib"), 1)))
        r = out.get(e, {}).get("with-stt", {})
        s = r.get("stt")
        if s:
            print("%-20s %-9s stt final p50 %s p95 %s  (n=%d in window, "
                  "%d total, passes %s, err %d)" %
                  (e, "stt", f(s["final_p50"]), f(s["final_p95"]),
                   s["n_final"], s["n_total"], s["passes"], s["errors"]))
    print("=" * 118)


if __name__ == "__main__":
    main(sys.argv[1:] or ["parakeet_stream", "nemo_speech_stream"])
