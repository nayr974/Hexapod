#!/usr/bin/env python3
"""Per-cell clause-arrival cadence from the TTS access log, with socket attribution.

NAMING CORRECTION 2026-09-19T21:20Z: this tool says "completions" in its output
labels and column headers. The Qwen3-TTS access log line it reads is stamped on
ARRIVAL, not on completion -- settled by gx10-1, because the completion reading
needs two different offsets from one clock while arrival gives a consistent -5
and -12 ms, and confirmed twice on this box against a driver send stamp AND the
same client port (-4.9 ms, -10.1 ms). Every interval and span this tool computes
is UNAFFECTED: inter-arrival equals inter-completion for back-to-back sequential
requests. Only the word is wrong. The labels are deliberately left alone so that
already-published output still matches this tool's output verbatim -- read
"completion" as "arrival" throughout.

Made an explicit deliverable for task 31 C.2 after task 28 Part E.2, where this
measurement matched gx10-1's own produce_wall_s stretch to about 10 ms -- a
figure neither box could produce alone -- but was noticed rather than planned.

What it measures, and the reason it is worth having beside a GPU trace: the
interval between clause completions stretches when the brain is slow to hand the
speaker its next clause.  Synthesis cost is near-constant per clause (575.4 ms
mean over 5-176 characters, results 28), so a change in cadence is a change
upstream of this box.  The GPU trace here is gx10-2's and cannot see the other
box's load at all; cadence can.

It also splits by CLIENT SOCKET, because that field is the only thing in this log
that separated Ryan's live turn from the harness at 2026-09-11T15:34:37Z, and the
only thing that revealed two speakers synthesising one reply concurrently at
20:00:51Z.  A cell whose clauses arrive on two sockets is not one stream.

Usage:
  cadence.py <tts-raw.txt> [--windows <tsv with cell,t_start_utc,t_end_utc>]

With no windows file it reports the whole capture and the gaps in it, and
asserts no cell boundaries -- an inter-clause pause and an inter-cell gap are the
same shape from this box and only the session that started the runs can tell them
apart (results 28, elicit-both-floors).
"""
import sys, csv, re, argparse, datetime, statistics as st
from collections import defaultdict

TS = re.compile(r'^(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{1,9})')
SOCK = re.compile(r'172\.17\.0\.1:(\d+)')

def load(path):
    out = []
    for line in open(path):
        if '/v1/audio/speech' not in line:
            continue
        m = TS.match(line.split()[0])
        s = SOCK.search(line)
        if not m:
            continue
        t = datetime.datetime.strptime(m.group(1)[:26].ljust(26, '0'), '%Y-%m-%dT%H:%M:%S.%f')
        out.append((t, s.group(1) if s else '?'))
    out.sort()
    return out

def cadence(ts):
    """Intervals between consecutive completions, and the span they cover."""
    d = [(b - a).total_seconds() for a, b in zip(ts, ts[1:])]
    return d, ((ts[-1] - ts[0]).total_seconds() if len(ts) > 1 else 0.0)

def report(label, rows):
    ts = [t for t, _ in rows]
    socks = defaultdict(list)
    for t, p in rows:
        socks[p].append(t)
    d, span = cadence(ts)
    print(f"  {label:<24} n={len(rows):<4} span {span:7.2f}s", end='')
    if d:
        print(f"  intervals median {st.median(d):6.3f}s  min {min(d):6.3f}  max {max(d):6.3f}")
    else:
        print()
    if len(socks) > 1:
        print(f"    *** {len(socks)} CLIENT SOCKETS in this window -- not one stream ***")
    for p, pts in sorted(socks.items(), key=lambda kv: kv[1][0]):
        print(f"      :{p:<6} n={len(pts):<4} "
              f"{pts[0].strftime('%H:%M:%S.%f')[:-3]}Z .. {pts[-1].strftime('%H:%M:%S.%f')[:-3]}Z")
    # overlapping sockets are the concurrent-speaker signature
    spans = sorted((min(v), max(v), k) for k, v in socks.items())
    for i in range(len(spans) - 1):
        if spans[i + 1][0] < spans[i][1]:
            ov = (min(spans[i][1], spans[i + 1][1]) - spans[i + 1][0]).total_seconds()
            print(f"      OVERLAP :{spans[i][2]} and :{spans[i+1][2]} for {ov:.0f}s")
    return d

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("raw"); ap.add_argument("--windows")
    a = ap.parse_args()
    rows = load(a.raw)
    if not rows:
        print("  no speech POSTs in this capture"); return
    print(f"  {len(rows)} completions, {rows[0][0].strftime('%H:%M:%S.%f')[:-3]}Z .. "
          f"{rows[-1][0].strftime('%H:%M:%S.%f')[:-3]}Z")
    if not a.windows:
        report("whole capture", rows)
        ts = [t for t, _ in rows]
        big = [(x.strftime('%H:%M:%S'), round((y - x).total_seconds(), 1))
               for x, y in zip(ts, ts[1:]) if (y - x).total_seconds() > 12]
        print(f"  gaps >12 s: {big}")
        print("  cell boundaries NOT asserted: an inter-clause pause and an inter-cell gap")
        print("  are the same shape here. Pass --windows from the session that drove the runs.")
        return
    W = list(csv.DictReader(open(a.windows), delimiter='\t'))
    ks = next(c for c in W[0] if 'start' in c); ke = next(c for c in W[0] if 'end' in c)
    kc = next((c for c in W[0] if c in ('cell', 'arm', 'label')), list(W[0])[0])
    def T(s): return datetime.datetime.strptime(s.replace('Z', '')[:26], '%Y-%m-%dT%H:%M:%S.%f')
    seen = 0
    # A windows file has one row per RUN; several runs share a cell. Pool by cell,
    # and keep each run's span separately -- the span from first to last clause
    # completion is the quantity that tracked gx10-1's produce_wall_s to ~10 ms in
    # Part E.2, and a median of pooled intervals hides it.
    per_iv = defaultdict(list)
    per_span = defaultdict(list)
    order = []
    for i, w in enumerate(W, 1):
        sel = [(t, p) for t, p in rows if T(w[ks]) <= t <= T(w[ke])]
        seen += len(sel)
        cell = w[kc]
        if cell not in order:
            order.append(cell)
        if sel:
            d = report(f"{cell} run{i}", sel)
            per_iv[cell] += d
            if len(sel) > 1:
                per_span[cell].append((sel[-1][0] - sel[0][0]).total_seconds())
        else:
            print(f"  {cell+' run'+str(i):<24} n=0    -- no completions in this window")
    print(f"  {seen} of {len(rows)} completions fall inside a declared window")
    if len(order) > 1:
        print("\n  PER-CELL CADENCE -- the deliverable. Span is first-to-last clause")
        print("  completion, pooled intervals beside it; both vs the first cell.")
        print(f"    {'cell':<24}{'runs':>5}{'median span':>13}{'vs 1st':>9}{'median iv':>11}{'vs 1st':>9}")
        b_sp = b_iv = None
        for c in order:
            if not per_span[c]: continue
            sp = st.median(per_span[c]); iv = st.median(per_iv[c])
            if b_sp is None: b_sp, b_iv = sp, iv
            print(f"    {c:<24}{len(per_span[c]):>5}{sp:>12.2f}s{sp-b_sp:>+8.2f}s{iv:>10.3f}s{iv-b_iv:>+8.3f}s")
        print("  A span that stretches while synthesis cost is constant (575.4 ms mean over")
        print("  5-176 chars, results 28) is a change UPSTREAM of this box -- which is the one")
        print("  thing gx10-2's GPU trace cannot see.")

if __name__ == "__main__":
    main()
