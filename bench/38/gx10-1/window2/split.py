"""Task 38 C.2: the perception/link split, the assumption-free way.

    pi_side   = X-Frame-Age-Ms          (capture -> headers built, the PI's clock)
    fetch     = arrival - request_sent  (gx10-1's clock)
    transport = fetch - pi_side         (a difference of two DURATIONS)

Never differences X-Frame-Ts-Mono (the Pi's monotonic, no shared epoch) or
X-Frame-Ts (the Pi's wall, NTP on a WiFi Pi with no RTC) against gx10-1's clock.

Also records X-Frame-Interval-Ms, the Pi's true capture-to-capture interval,
which a consumer CANNOT compute: 304s and dropped polls hide frames.
"""
import json, statistics, sys, time, urllib.request

URL = "http://192.168.88.2:8765/camera/latest.jpg"
N = int(sys.argv[1]) if len(sys.argv) > 1 else 200
HZ = float(sys.argv[2]) if len(sys.argv) > 2 else 8.0

rows, errors, seen_seq = [], [], set()
period = 1.0 / HZ
t_end = time.monotonic()
for i in range(N):
    t_end += period
    sent = time.monotonic()
    try:
        with urllib.request.urlopen(URL, timeout=3.0) as r:
            body = r.read()
            arrival = time.monotonic()
            h = {k.lower(): v for k, v in r.headers.items()}
            rows.append({
                "status": r.status,
                "fetch_ms": (arrival - sent) * 1000.0,
                "age_ms": float(h["x-frame-age-ms"]) if "x-frame-age-ms" in h else None,
                "interval_ms": float(h["x-frame-interval-ms"]) if "x-frame-interval-ms" in h else None,
                "seq": h.get("x-frame-seq"), "etag": h.get("etag"),
                "synced": h.get("x-clock-synced"), "bytes": len(body),
                "headers": sorted(h),
            })
            if h.get("x-frame-seq"): seen_seq.add(h["x-frame-seq"])
    except Exception as exc:
        errors.append(f"{type(exc).__name__}: {exc}")
    sleep = t_end - time.monotonic()
    if sleep > 0: time.sleep(sleep)

def pct(v, p):
    v = sorted(v)
    return v[min(len(v) - 1, int(len(v) * p / 100))] if v else None

ok = [r for r in rows if r["status"] == 200 and r["age_ms"] is not None]
fetch = [r["fetch_ms"] for r in ok]
pi = [r["age_ms"] for r in ok]
transport = [r["fetch_ms"] - r["age_ms"] for r in ok]
interval = [r["interval_ms"] for r in ok if r["interval_ms"] is not None]

out = {
    "n_requested": N, "n_responses": len(rows), "n_200_with_age": len(ok),
    "n_errors": len(errors), "errors_sample": errors[:3],
    "distinct_seq": len(seen_seq),
    "statuses": {str(s): sum(1 for r in rows if r["status"] == s) for s in {r["status"] for r in rows}},
    "headers_seen": sorted({h for r in rows for h in r["headers"]}),
    "clock_synced": sorted({r["synced"] for r in ok}),
    "bytes": {"p50": pct([r["bytes"] for r in ok], 50), "min": min((r["bytes"] for r in ok), default=None),
              "max": max((r["bytes"] for r in ok), default=None)},
    "fetch_ms":     {"p50": pct(fetch, 50), "p95": pct(fetch, 95), "max": max(fetch, default=None)},
    "pi_side_ms":   {"p50": pct(pi, 50), "p95": pct(pi, 95), "max": max(pi, default=None)},
    "transport_ms": {"p50": pct(transport, 50), "p95": pct(transport, 95), "max": max(transport, default=None)},
    "interval_ms":  {"p50": pct(interval, 50), "p95": pct(interval, 95),
                     "mean": statistics.mean(interval) if interval else None, "n": len(interval)},
    "baseline_results_31_C5": {"fetch_p50": 18.837, "fetch_p95": 28.023, "fetch_max": 43.340,
                               "perception_p50_empty": 12.51, "perception_p50_person": 16.01},
}
print(json.dumps(out, indent=2))
