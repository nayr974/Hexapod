#!/usr/bin/env python3
"""675b (4): which Tier B calls were in flight while clauses 1+ were synthesised,
and each clause's real-time factor with and without. Reads two exports:
tts.jsonl (tts_trace rows since 07:58Z) and tierb.tsv (model_gateway rows)."""
import csv, datetime as dt, json, sys, statistics as st
tts_path, tb_path = sys.argv[1], sys.argv[2]
def iso(s): return dt.datetime.fromisoformat(s.replace("Z", "+00:00"))
rows = [json.loads(l) for l in open(tts_path) if l.strip()]
calls = []
for r in csv.DictReader(open(tb_path), delimiter="\t"):
    if r["tier"] != "b":
        continue
    e = iso(r["end_ts"]); s = e - dt.timedelta(milliseconds=float(r["total_ms"]))
    calls.append((s, e, r["consumer"] or "(none)", r["for_run"] or r["run_id"] or "", float(r["total_ms"])))
ms = lambda a, b: (b - a).total_seconds() * 1000.0
W, WO, BY, REL = [], [], {}, []
print("run_id        t0_ts                    idx chars audio_s rtf_req rtf_stream gap0_1_ms  tierB_in_flight(consumer:overlap_ms[for_run==this?])")
for r in rows:
    if r.get("session_id") != "reachy":
        continue
    t0 = iso(r["t0_ts"])
    cl = r["clauses"]
    chunks = r["chunks"]
    for c in cl:
        if c["index"] < 1 or c.get("t_last_chunk_ms") is None or not c.get("audio_seconds"):
            continue
        a = t0 + dt.timedelta(milliseconds=c["t_request_ms"])
        b = t0 + dt.timedelta(milliseconds=c["t_last_chunk_ms"])
        wall = ms(a, b) / 1000.0
        rtf_req = c["audio_seconds"] / wall if wall > 0 else None
        # streaming rate: audio after the first chunk over first->last chunk wall
        mine = [k for k in chunks if c["t_first_chunk_ms"] - 0.01 <= k[2] <= c["t_last_chunk_ms"] + 0.01]
        rtf_s = None
        if len(mine) >= 3 and c["t_last_chunk_ms"] > c["t_first_chunk_ms"]:
            rtf_s = (sum(k[1] for k in mine[1:]) / 48000.0) / ((c["t_last_chunk_ms"] - c["t_first_chunk_ms"]) / 1000.0)
        hit = []
        for s, e, con, fr, tot in calls:
            ov = ms(max(s, a), min(e, b))
            if ov > 0:
                hit.append(f"{con}:{ov:.0f}{'[this]' if fr == r['run_id'] else ''}")
        prev = cl[c["index"] - 1] if c["index"] - 1 < len(cl) else None
        gap = None
        if prev and prev.get("t_last_chunk_ms") is not None:
            gap = c["t_first_chunk_ms"] - prev["t_last_chunk_ms"]
        (W if hit else WO).append(rtf_req)
        BY.setdefault((c["index"] == 1, bool(hit)), []).append((rtf_req, rtf_s))
        first_gap = (mine[1][2] - mine[0][2]) if len(mine) >= 2 else None
        for s_, e_, con, fr, tot in calls:
            if ms(max(s_, a), min(e_, b)) > 0:
                REL.append((con, ms(a, s_), ms(a, e_), tot))
        print(f"{r['run_id']:13} {r['t0_ts']} {c['index']:3} {c['chars']:5} {c['audio_seconds']:7.2f} "
              f"{rtf_req:7.3f} {('%.3f' % rtf_s) if rtf_s else '   -  ':>10} {('%.0f' % gap) if gap is not None else '-':>9}  {', '.join(hit) or '-'}")
def summ(xs):
    xs = [x for x in xs if x]
    return f"n={len(xs)} median={st.median(xs):.3f} mean={st.mean(xs):.3f} min={min(xs):.3f} max={max(xs):.3f}" if xs else "n=0"
print("\nclause 1+ audio_s per wall_s from request (rtf_req; >1 = faster than real time)")
print("  Tier B in flight:", summ(W))
print("  none in flight:  ", summ(WO))

for (one, hit), v in sorted(BY.items()):
    print(f"  clause {'1' if one else '2+'}, Tier B {'in flight' if hit else 'none'}: rtf_req {summ([x for x,_ in v])} | rtf_stream {summ([y for _,y in v])}")
print("\nin-flight calls relative to the clause's request (ms): start, end, total")
for con, s_, e_, tot in REL:
    print(f"  {con:14} start {s_:+7.0f} end {e_:+7.0f} total {tot:6.0f}")

print("\nclause 1+ chunk-to-chunk: audio per wall over each inter-arrival, by whether a Tier B call was in flight across it")
G = {True: [0.0, 0.0, []], False: [0.0, 0.0, []]}
for r in rows:
    if r.get("session_id") != "reachy":
        continue
    t0 = iso(r["t0_ts"])
    for c in r["clauses"]:
        if c["index"] < 1 or c.get("t_last_chunk_ms") is None:
            continue
        mine = [k for k in r["chunks"] if c["t_first_chunk_ms"] - 0.01 <= k[2] <= c["t_last_chunk_ms"] + 0.01]
        for p, q in zip(mine, mine[1:]):
            gap = q[2] - p[2]
            if gap < 5.0:   # a split engine chunk, same arrival
                continue
            a = t0 + dt.timedelta(milliseconds=p[2]); b = t0 + dt.timedelta(milliseconds=q[2])
            hit = any(ms(max(s, a), min(e, b)) > 0.5 * gap for s, e, *_ in calls)
            g = G[hit]
            # audio arriving at q (everything up to the next gap) is credited to this gap
            g[0] += sum(k[1] for k in mine if q[2] - 0.01 <= k[2] <= q[2] + 5.0) / 48000.0
            g[1] += gap / 1000.0
            g[2].append(gap)
for hit, (aud, wall, gaps) in G.items():
    if gaps:
        print(f"  {'Tier B in flight' if hit else 'none in flight  '}: {len(gaps)} gaps, audio/wall {aud / wall:.3f}, "
              f"gap median {st.median(gaps):.0f} ms, max {max(gaps):.0f} ms")
