#!/usr/bin/env python3
"""Independent refit of audio_ms ~ a + b*chars, written without reading gx10-1's
refit_truncation.py, so the two are a genuine cross-check rather than one
implementation run twice.

Every frame decision is stated here and printed at run time, because the day's
lesson is that a fit is reproducible only when every step to the reported number
is written down -- not when the data and the estimator match.

  frame      : ts[:10] == --day (default 2026-09-11)
  truncation : `complete` column, 1 = clause ended normally
  zero audio : rows with audio_ms == 0 are cancellations (tts_cancel / closed),
               never synthesised, and are dropped -- keeping them shifts `a`
  p5         : REPORTED UNDER SIX CONVENTIONS, because the floor is a ceil() of
               a quantity that depends on which one is used, and on this data
               they differ by two characters on clause 0.
"""
import csv, math, statistics as st, argparse

def ols(rows):
    n = len(rows)
    sx = sum(r['chars'] for r in rows);  sy = sum(r['audio_ms'] for r in rows)
    sxx = sum(r['chars']**2 for r in rows); sxy = sum(r['chars']*r['audio_ms'] for r in rows)
    b = (n*sxy - sx*sy) / (n*sxx - sx*sx)
    a = (sy - b*sx) / n
    res = sorted(r['audio_ms'] - (a + b*r['chars']) for r in rows)
    return n, a, b, res, st.pstdev(res)

def p5_all(res):
    n = len(res); k = 0.05*(n-1); lo = int(k)
    return {
        "linear interp (n-1)":      res[lo] + (res[lo+1]-res[lo])*(k-lo),
        "nearest-rank ceil(.05n)-1": res[math.ceil(0.05*n)-1],
        "int(.05n)":                res[int(0.05*n)],
        "int(.05n)-1":              res[int(0.05*n)-1],
        "quantiles n=20 exclusive": st.quantiles(res, n=20, method='exclusive')[0],
        "quantiles n=20 inclusive": st.quantiles(res, n=20, method='inclusive')[0],
    }

def floor(a, b, p5, target=2000.0):
    return math.ceil((target - (a + p5)) / b)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("tsv"); ap.add_argument("--day", default="2026-09-11")
    ap.add_argument("--target-ms", type=float, default=2000.0)
    args = ap.parse_args()

    R = [r for r in csv.DictReader(open(args.tsv), delimiter='\t') if r['ts'][:10] == args.day]
    for r in R:
        r['chars'] = int(r['chars']); r['audio_ms'] = float(r['audio_ms'])
        r['clause_index'] = int(r['clause_index'])

    print(f"frame: day={args.day}  rows={len(R)}  target={args.target_ms:.0f} ms")
    dropped = [r for r in R if r['audio_ms'] == 0]
    print(f"dropped {len(dropped)} zero-audio rows (reasons: "
          f"{sorted(set(r['reason'] for r in dropped))}) -- queued, never synthesised")
    R = [r for r in R if r['audio_ms'] > 0]

    for pop, rows in (("clause 0", [r for r in R if r['clause_index'] == 0]), ("all", R)):
        for lab, sel in (("baseline", rows),
                         ("truncated excluded", [r for r in rows if r['complete'] == '1'])):
            n, a, b, res, sd = ols(sel)
            ps = p5_all(res)
            fl = {k: floor(a, b, v, args.target_ms) for k, v in ps.items()}
            print(f"\n{pop:<9} {lab:<19} n={n:<4} a={a:8.1f}  b={b:7.3f}  sd={sd:7.1f}")
            for k in ps:
                print(f"    p5 {k:<26} {ps[k]:9.1f}   floor {fl[k]:>3}")
            if len(set(fl.values())) > 1:
                print(f"    *** the floor depends on the p5 convention: "
                      f"{min(fl.values())}-{max(fl.values())} characters ***")

if __name__ == "__main__":
    main()
