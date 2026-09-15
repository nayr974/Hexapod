"""Window 3's split: does it NEST? Every stamp names its clock.

    intake = X-Frame-Intake-Ms        (the Pi's clock, both ends)
    dwell  = X-Frame-Age-Ms - intake  (the Pi's clock, both ends)
    fetch  = arrival - request_sent   (gx10-1's clock alone)

Checklist item 2: intake >= 0 and dwell >= 0 on EVERY row; violations must
be exactly 0. Item 5: dwell split by first delivery vs repeat poll (ETag).
"""
import json, statistics, sys, time, urllib.request
URL = "http://192.168.88.2:8765/camera/latest.jpg"
N = int(sys.argv[1]) if len(sys.argv) > 1 else 200
rows, seen_etags = [], set()
period = 1.0 / 8.0
t_end = time.monotonic()
for _ in range(N):
    t_end += period
    sent = time.monotonic()
    try:
        with urllib.request.urlopen(URL, timeout=3.0) as r:
            body = r.read(); arrival = time.monotonic()
            h = {k.lower(): v for k, v in r.headers.items()}
            etag = h.get("etag")
            first = etag not in seen_etags
            seen_etags.add(etag)
            rows.append({"status": r.status, "fetch_ms": (arrival-sent)*1000.0,
                "age": float(h["x-frame-age-ms"]) if "x-frame-age-ms" in h else None,
                "intake": float(h["x-frame-intake-ms"]) if "x-frame-intake-ms" in h else None,
                "interval": float(h["x-frame-interval-ms"]) if "x-frame-interval-ms" in h else None,
                "etag": etag, "first": first, "bytes": len(body),
                "headers": sorted(h)})
    except Exception as exc:
        rows.append({"status": 0, "error": f"{type(exc).__name__}: {exc}"})
    s = t_end - time.monotonic()
    if s > 0: time.sleep(s)

ok = [r for r in rows if r.get("age") is not None and r.get("intake") is not None]
def pct(v, p):
    v = sorted(v); return round(v[min(len(v)-1, int(len(v)*p/100))], 3) if v else None
dwell = [r["age"] - r["intake"] for r in ok]
neg_intake = [r for r in ok if r["intake"] < 0]
neg_dwell = [r for r in ok if (r["age"] - r["intake"]) < 0]
d_first = [r["age"]-r["intake"] for r in ok if r["first"]]
d_rep = [r["age"]-r["intake"] for r in ok if not r["first"]]
out = {
 "n": len(rows), "n_with_headers": len(ok),
 "statuses": {str(s): sum(1 for r in rows if r.get("status")==s) for s in {r.get("status") for r in rows}},
 "SIGN_VIOLATIONS": {"intake_lt_0": len(neg_intake), "dwell_lt_0": len(neg_dwell)},
 "intake_ms": {"p50": pct([r["intake"] for r in ok],50), "p95": pct([r["intake"] for r in ok],95), "max": round(max((r["intake"] for r in ok), default=0),3)},
 "dwell_ms": {"p50": pct(dwell,50), "p95": pct(dwell,95), "max": round(max(dwell, default=0),3)},
 "dwell_first_delivery_ms": {"n": len(d_first), "p50": pct(d_first,50), "p95": pct(d_first,95)},
 "dwell_repeat_poll_ms": {"n": len(d_rep), "p50": pct(d_rep,50), "p95": pct(d_rep,95)},
 "fetch_ms": {"p50": pct([r["fetch_ms"] for r in ok],50), "p95": pct([r["fetch_ms"] for r in ok],95)},
 "interval_ms": {"p50": pct([r["interval"] for r in ok if r.get("interval")],50),
                 "mean": round(statistics.mean([r["interval"] for r in ok if r.get("interval")]),3) if ok else None},
 "distinct_frames": len(seen_etags), "bytes_p50": pct([r["bytes"] for r in ok],50),
 "headers_seen": sorted({h for r in ok for h in r["headers"]}),
 "window2_baseline": {"fetch_p50": 12.871, "age_p50": 80.226, "transport_p50_WRONG": -65.618},
}
print(json.dumps(out, indent=2))
