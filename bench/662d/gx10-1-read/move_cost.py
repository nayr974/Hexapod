#!/usr/bin/env python3
"""662d p6 part 3: if the commit-time late_context judgement started at clause-0 first byte instead of at commit:
when would it (and its memory lookups) land, against where they are consumed (the reply's stream for folds/tail;
the afterthought call at exchange_done for held memory)."""
import csv, datetime as dt, sys, json
D = sys.argv[1]
def iso(s): return dt.datetime.fromisoformat(s.replace("Z", "+00:00"))
def rd(n): return list(csv.DictReader(open(f"{D}/{n}.tsv"), delimiter="\t"))
def pct(xs, p):
    xs = sorted(xs); k = (len(xs)-1)*p; f = int(k); c = min(f+1, len(xs)-1)
    return xs[f] + (xs[c]-xs[f])*(k-f)
def s(xs): return f"n={len(xs)} p50={pct(xs,.5):.0f} p95={pct(xs,.95):.0f} min={min(xs):.0f}" if xs else "n=0"
tts = {r["run_id"]: r for r in rd("q1_tts")}; aud = {r["run_id"]: r for r in rd("q5_audio_end")}
calls = rd("q2_tierb"); late = {r["run_id"]: r for r in rd("q4_late_detail")}
def span(c):
    e = iso(c["end_ts"]); return e - dt.timedelta(milliseconds=float(c["total_ms"])), e
lc = {c["for_run"]: c for c in calls if c["consumer"] == "late_context"}
at = {c["for_run"]: c for c in calls if c["consumer"] == "afterthought"}
turn_end = {}
for c in calls: pass
slack_at, slack_audio, mem_land = [], [], []
for run, c in lc.items():
    if run not in tts or not tts[run]["fb_ms"]: continue
    t0 = iso(tts[run]["t0_ts"]); fb = t0 + dt.timedelta(milliseconds=float(tts[run]["fb_ms"]))
    st, en = span(c); dur = float(c["total_ms"])
    new_end = fb + dt.timedelta(milliseconds=dur)
    lk = [l for l in json.loads(late.get(run, {}).get("lookups") or "[]") if l.get("source") == "memory" and l.get("landed_ms") is not None]
    land = max([l["landed_ms"] for l in lk], default=0)
    if lk: mem_land.append(land)
    new_ready = new_end + dt.timedelta(milliseconds=land)
    audio_end = t0 + dt.timedelta(milliseconds=float(aud[run]["last_ms"]))
    slack_audio.append((audio_end - new_ready).total_seconds()*1000)
    if run in at:
        a_st, _ = span(at[run]); slack_at.append((a_st - new_ready).total_seconds()*1000)
print("memory lookup landed_ms (after judgement)", s(mem_land))
print("slack: reply audio end (last frame sent) - moved judgement+lookups ready", s(slack_audio), "negative:", sum(x<0 for x in slack_audio))
print("slack: afterthought call start - moved judgement+lookups ready", s(slack_at), "negative:", sum(x<0 for x in slack_at))
