#!/usr/bin/env python3
"""bench/71/gx10-1/margin_by_cause.py -- the per-pair speech margin, split by CAUSE.

WHAT THIS PRODUCES (results 71 sections 6-9, invariant 8b):
  1. the boundary/text-stall split over consecutive in-reply clause pairs
  2. the per-clause first-byte distribution measured on THIS box
  3. the accrual fitted from our own stamps (gap = c + k*audio)
  4. the break-even/exposure table, computed BOTH ways and labelled

    uv run python bench/71/gx10-1/margin_by_cause.py

WHY IT EXISTS. The read was first taken inline and published without a script,
which CLAUDE.md forbids ("a count is reported with the query that produced
it"). Written afterwards so every figure in results 71 is re-runnable. It
sends nothing and opens the store read-only.

THE CAUSE RULE, stated before the numbers and never by value: a pair is a
TEXT STALL when the NEXT clause's `t_request_ms` delta exceeds the PREVIOUS
clause's `audio_seconds` -- the text was late and the service was never asked.
Everything else is a BOUNDARY pair. Population cleaned by value is the fault
task 70 B.1 paid for; this splits by the field that names the cause.

ON THE SERIAL PATH `t_first_chunk_ms` IS THE SEND STAMP (nothing is held, so
arrival is send), which is why the whole population can be read and not only
the 7.5% of clauses carrying a `t_first_sent_ms` -- that pair is populated
only while the lookahead is on.
"""
import sqlite3, json, sys

DB = "file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro"
SESSION = "reachy"           # Ryan's own session. Bench sessions are NOT his traffic.
TRACES = 200

def pairs(db):
    q = """SELECT ts, json FROM ledger
           WHERE json_extract(json,'$.event')='tts_trace'
             AND json_extract(json,'$.reason')='audio_end'
             AND json_extract(json,'$.session_id')=?
           ORDER BY ts DESC LIMIT ?"""
    boundary, stalls, fb, clauses = [], [], [], []
    for ts, j in db.execute(q, (SESSION, TRACES)):
        d = json.loads(j)
        cl = sorted(d.get("clauses", []), key=lambda c: c["index"])
        for c in cl:
            if c.get("t_first_chunk_ms") is not None and c.get("t_request_ms") is not None:
                fb.append((c["t_first_chunk_ms"] - c["t_request_ms"]) / 1000.0)
            if c.get("audio_seconds") is not None:
                clauses.append((c["audio_seconds"], (c.get("pause_ms") or 0) / 1000.0))
        for a, b in zip(cl, cl[1:]):
            if b["index"] != a["index"] + 1: continue
            if a.get("t_first_chunk_ms") is None or b.get("t_first_chunk_ms") is None: continue
            cover = a["audio_seconds"] + (a.get("pause_ms") or 0) / 1000.0
            gap = (b["t_first_chunk_ms"] - a["t_first_chunk_ms"]) / 1000.0
            rd = (b.get("t_request_ms", 0) - a.get("t_request_ms", 0)) / 1000.0
            rec = (cover - gap, cover, gap, rd, ts, a["audio_seconds"])
            (stalls if rd > a["audio_seconds"] else boundary).append(rec)
    return boundary, stalls, fb, clauses

def pct(v, p):
    v = sorted(v); return v[min(len(v) - 1, int(len(v) * p))]

def main():
    db = sqlite3.connect(DB, uri=True)
    b, s, fb, clauses = pairs(db)
    # CONTROL: a reader that returns zero must be shown a window it must find rows in.
    total = db.execute("SELECT count(*) FROM ledger WHERE json_extract(json,'$.event')='tts_trace'").fetchone()[0]
    print(f"control: tts_trace rows all-time = {total} (a zero below would be a real zero)")
    print(f"\npopulation: {TRACES} newest audio_end traces on session {SESSION!r}; "
          f"{len(b)+len(s)} consecutive in-reply pairs\n")
    for name, P in (("BOUNDARY  (service first-byte cost)", b), ("TEXT STALL (model starved the pipe)", s)):
        m = [x[0] for x in P]
        le0 = sum(1 for x in m if x <= 0)
        print(f"{name}: n={len(P):4d}  min {min(m):+.2f}  p10 {pct(m,.10):+.2f}  "
              f"p50 {pct(m,.50):+.2f}  max {max(m):+.2f}   at-or-below-zero {le0}/{len(P)} = {100*le0/len(P):.1f}%")
    print(f"\nper-clause FIRST BYTE on this box (n={len(fb)}): "
          f"p10 {pct(fb,.10):.3f}  p50 {pct(fb,.50):.3f}  p90 {pct(fb,.90):.3f}   (gx10-2's own clock: 0.586)")
    # the accrual, fitted from OUR stamps rather than imported
    xs = [x[5] for x in b]; ys = [x[2] for x in b]
    mx, my = sum(xs)/len(xs), sum(ys)/len(ys)
    k = sum((x-mx)*(y-my) for x, y in zip(xs, ys)) / sum((x-mx)**2 for x in xs)
    c = my - k*mx
    print(f"\nFITTED from our own stamps: gap = {c:.3f} + {k:.3f} x audio_seconds  -> accrual {1-k:.3f}")
    print(f"  ITEM: the intercept {c:.3f}s disagrees with the measured first byte {pct(fb,.50):.3f}s.")
    print( "  If gap were production + first byte they would agree. No mechanism is stated here.")
    print(f"\nBREAK-EVEN / EXPOSURE -- computed BOTH ways, because the constant matters:")
    print(f"  clauses with a pause: {sum(1 for _,p in clauses if p>0)}/{len(clauses)}")
    for acc, lab in ((0.31, "imported 0.31 (the table as first published)"), (1-k, f"fitted {1-k:.3f} (this box)")):
        for first, cs in ((0.5856, 8), (0.3609, 4)):
            be_nop, be_p = first/acc, (first-0.200)/acc
            u_nop = sum(1 for d,_ in clauses if d < be_nop)
            u_p   = sum(1 for d,p in clauses if acc*d + p < first)
            print(f"   accrual {acc:.3f} chunk {cs}: break-even {be_nop:.2f}s no pause / {be_p:.2f}s with"
                  f"   exposure {u_nop}/{len(clauses)} -> {u_p}/{len(clauses)} = {100*u_p/len(clauses):.1f}%   [{lab}]")
    print("\nTHE EXPOSURE IS AGAINST MEDIANS AND IS NOT A RATE. The measured rate is the")
    print(f"at-or-below-zero column above: {sum(1 for x in b if x[0]<=0)}/{len(b)} boundary pairs.")

main()
