"""Refit the affine audio model with truncated clauses excluded. READ-ONLY.

Reports (a, b, p5 residual, sd, n) and the floor each implies, for the
baseline and the truncation-excluded population, over an IDENTICAL frame --
which is the only comparison worth making. The published coefficients in
results 29 came from an earlier snapshot whose selection cannot be
reproduced from the ledger (see the .md beside this file), so they are shown
for reference and are NOT the baseline.
"""
import json, math, sqlite3, sys

DAY = "2026-09-11"
MIN_S = 2.0  # BRAIN_FIRST_CLAUSE_MIN_S as deployed for the arm


def load():
    db = sqlite3.connect("file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro", uri=True)
    out = []
    for ts, j in db.execute("select ts,json from ledger where json like '%\"tts_trace\"%'"):
        if ts[:10] != DAY:
            continue
        d = json.loads(j)
        if d.get("event") != "tts_trace":
            continue
        sr = d.get("sample_rate") or 24000
        for c in d.get("clauses") or []:
            b, ch = c.get("bytes") or 0, c.get("chars") or 0
            if b <= 0 or ch <= 0:
                continue  # no audio or no text: not a point on this curve
            out.append({
                "index": c.get("index"),
                "chars": ch,
                "audio_ms": b / (2.0 * sr) * 1000.0,
                "complete": c.get("t_end_ms") is not None,
                "reason": d.get("reason"),
            })
    return out


def fit(pts):
    n = len(pts)
    if n < 3:
        return None
    sx = sum(p["chars"] for p in pts)
    sy = sum(p["audio_ms"] for p in pts)
    sxx = sum(p["chars"] ** 2 for p in pts)
    sxy = sum(p["chars"] * p["audio_ms"] for p in pts)
    den = n * sxx - sx * sx
    if den == 0:
        return None
    b = (n * sxy - sx * sy) / den
    a = (sy - b * sx) / n
    res = sorted(p["audio_ms"] - (a + b * p["chars"]) for p in pts)
    mean = sum(res) / n
    sd = math.sqrt(sum((r - mean) ** 2 for r in res) / n)
    p5 = res[max(0, int(0.05 * n) - 1)]
    floor_ms = a + p5
    chars = max(0, math.ceil((MIN_S * 1000.0 - floor_ms) / b)) if b > 0 else None
    return {"n": n, "a": a, "b": b, "p5": p5, "sd": sd, "floor_chars": chars,
            "lo": min(p["chars"] for p in pts), "hi": max(p["chars"] for p in pts)}


def main():
    pts = load()
    pops = {
        "clause 0 only": lambda p: p["index"] == 0,
        "clauses 1+ only": lambda p: p["index"] != 0,
        "all clauses": lambda p: True,
    }
    print(f"frame: {DAY}, bytes>0 and chars>0, snapshot at run time")
    print(f"{'population':18} {'filter':22} {'n':>5} {'a (ms)':>9} {'b':>8} {'p5':>9} {'sd':>8} {'chars':>8} {'floor':>6}")
    for name, sel in pops.items():
        base = [p for p in pts if sel(p)]
        clean = [p for p in base if p["complete"]]
        for label, group in (("baseline (all)", base), ("truncated excluded", clean)):
            f = fit(group)
            if not f:
                print(f"{name:18} {label:22} -- too few points")
                continue
            print(f"{name:18} {label:22} {f['n']:5} {f['a']:9.1f} {f['b']:8.3f} "
                  f"{f['p5']:9.1f} {f['sd']:8.1f} {f['lo']:3}-{f['hi']:<4} {f['floor_chars']:6}")
    drop = [p for p in pts if not p["complete"]]
    print(f"\nexcluded by the truncation filter: {len(drop)} of {len(pts)}")
    if drop:
        print("  by reason:", {r: sum(1 for p in drop if p['reason'] == r) for r in {p['reason'] for p in drop}})
        print("  chars:", sorted(p['chars'] for p in drop))


if __name__ == "__main__":
    sys.exit(main())
