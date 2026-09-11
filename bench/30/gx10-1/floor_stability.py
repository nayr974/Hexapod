"""Which population and which bound can the floor be sized on? READ-ONLY.

Planning's question: the clause-0 p5 at n=158 is SET by its two lowest points,
so size the floor on a population or a bound that a couple of rows cannot move.
This bootstraps the whole pipeline -- resample, refit a and b, take the bound,
compute the floor -- so the reported spread is the spread of the thing we ship,
not of an intermediate.
"""
import json, math, random, sqlite3

DAY, MIN_S, B = "2026-09-11", 2.0, 2000
random.seed(20260911)  # stated so the numbers below are reproducible


def load():
    db = sqlite3.connect("file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro", uri=True)
    pts = []
    for ts, j in db.execute("select ts,json from ledger where json like '%\"tts_trace\"%'"):
        if ts[:10] != DAY:
            continue
        d = json.loads(j)
        if d.get("event") != "tts_trace":
            continue
        sr = d.get("sample_rate") or 24000
        for c in d.get("clauses") or []:
            ch, by = c.get("chars") or 0, c.get("bytes") or 0
            # the three exclusions: no text, no audio (cancelled), truncated
            if ch <= 0 or by <= 0 or c.get("t_end_ms") is None:
                continue
            pts.append((c.get("index"), ch, by / (2.0 * sr) * 1000.0))
    return pts


def percentile(v, q):
    n = len(v)
    pos = q * (n - 1)
    lo = int(math.floor(pos)); hi = min(lo + 1, n - 1); f = pos - lo
    return v[lo] * (1 - f) + v[hi] * f


def floor_of(sample, bound):
    n = len(sample)
    sx = sum(c for c, _ in sample); sy = sum(a for _, a in sample)
    sxx = sum(c * c for c, _ in sample); sxy = sum(c * a for c, a in sample)
    den = n * sxx - sx * sx
    if den == 0:
        return None
    b = (n * sxy - sx * sy) / den
    a = (sy - b * sx) / n
    res = sorted(au - (a + b * c) for c, au in sample)
    if bound == "p5":
        r = percentile(res, 0.05)
    elif bound == "p5_trim":          # drop the 2 most extreme each end first
        r = percentile(res[2:-2], 0.05)
    elif bound == "p10":
        r = percentile(res, 0.10)
    if b <= 0:
        return None
    return max(0, math.ceil((MIN_S * 1000.0 - (a + r)) / b))


def main():
    pts = load()
    pops = {"clause 0": [(c, a) for i, c, a in pts if i == 0],
            "all clauses": [(c, a) for _, c, a in pts]}
    print(f"frame {DAY}, exclusions: chars>0, audio>0, t_end_ms set; {B} bootstrap resamples\n")
    print(f"{'population':13} {'bound':9} {'n':>5} {'point':>6} {'boot p5':>8} {'boot p95':>9} {'spread':>7}")
    for name, pop in pops.items():
        for bound in ("p5", "p5_trim", "p10"):
            point = floor_of(pop, bound)
            draws = sorted(f for _ in range(B)
                           if (f := floor_of([random.choice(pop) for _ in pop], bound)) is not None)
            lo, hi = draws[int(0.05 * len(draws))], draws[int(0.95 * len(draws))]
            print(f"{name:13} {bound:9} {len(pop):5} {point:6} {lo:8} {hi:9} {hi - lo:7}")


main()
