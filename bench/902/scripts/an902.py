"""902 analysis (D from Q rows): parts 1-3. Inputs: q902_rows.json (q902_gather.py), q902_clipprob.json
(q902_clipvad.py). Prints numbers only."""
import json, sys, statistics as st, collections as C, datetime as dt, bisect
R = json.load(open(sys.argv[1])); P = json.load(open(sys.argv[2]))
def T(s): return dt.datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp()
def pct(a, q):
    a = sorted(a); return None if not a else a[min(len(a) - 1, int(q * len(a)))]
def fmt(a): return f"n {len(a)} p50 {pct(a,.5)} p90 {pct(a,.9)}" if a else "n 0"
TH, FR = 0.5, 0.032
ALIGN = float(sys.argv[3]) if len(sys.argv) > 3 else 0.05
M = [r for r in R["marks"] if r["reason"] == "final"]
cut = {c["turn_marks_id"]: c for c in R["cut"]}
print("## part 1: commit leg on his captures (turn_marks reason=final, session reachy) (Q)")
print("captures", len(M))
b = C.Counter()
for r in M:
    c = r["m"].get("commit")
    k = ("silence 512" if c and 500 < c < 525 else "fallback ~2512" if c and 2400 < c < 2600 else
         "commit-anchored (no VAD speech_end)" if r["anchor"] in ("commit", "first_partial") else f"other {r['anchor']}")
    b[k] += 1
for k, v in b.most_common(): print(f"  {k:40s} {v:5d} {100*v/len(M):5.1f}%")
sil = [r["m"]["commit"] for r in M if r["m"].get("commit") and 500 < r["m"]["commit"] < 525]
print("  speech_end->commit ms on silence path:", fmt([round(x, 1) for x in sil]), "min", min(sil), "max", max(sil))
# commit-anchored: did VAD open in the pre window?
ca = [cut.get(r["id"]) for r in M if r["anchor"] in ("commit", "first_partial")]
ca = [c for c in ca if c]
def opened(p):
    run = 0
    for x in p:
        run = run + 1 if x >= TH else 0
        if run >= 4: return True
    return False
print("  commit-anchored with turn_cut:", len(ca), "VAD-onset visible in 1.0 s pre window:", sum(opened(c["prob"][:32]) for c in ca),
      "max pre prob p50/p90:", pct([max(c["prob"][:32]) for c in ca], .5), pct([max(c["prob"][:32]) for c in ca], .9))
fp = [-r["m"]["first_partial"] for r in M if r["anchor"] == "commit" and "first_partial" in r["m"]]
print("  commit-anchored first_partial->commit ms:", fmt([round(x) for x in fp]))

print("\n## part 2: committed, then continued (7 days) (Q/D)")
sp = [r for r in M if r["m"].get("commit") and 500 < r["m"]["commit"] < 525]
print("silence-path captures", len(sp))
# 2a post window
post_any = post_on = n_full = 0; resume_ms = []
for r in sp:
    c = cut.get(r["id"])
    if not c or len(c["prob"]) < 48: continue
    n_full += 1; q = c["prob"][32:48]
    if any(x >= TH for x in q):
        post_any += 1
    run = 0
    for i, x in enumerate(q):
        run = run + 1 if x >= TH else 0
        if run >= 4: post_on += 1; resume_ms.append(round((i - 3) * 32)); break
print(f"  (a) turn_cut post window 512 ms after commit, n {n_full}: any frame>=0.5 {post_any} ({100*post_any/n_full:.1f}%); "
      f"VAD-onset run (4x>=0.5) {post_on} ({100*post_on/n_full:.1f}%); onset start ms after commit {fmt(resume_ms)}")
# 2b next capture's first words within 2 s of a commit (same socket). The next capture's onset is
# at or before its first partial, so "first partial wall - commit wall < x" is a floor on the count (D).
by = C.defaultdict(list)
for r in M:
    if r["anchor_ts"] is None or r["m"].get("commit") is None: continue
    a0 = T(r["anchor_ts"]); cw = a0 + r["m"]["commit"] / 1000
    ev = [a0 + r["m"][k] / 1000 for k in ("first_partial", "speech_end") if k in r["m"]]
    by[r["socket"]].append((cw, min(ev) if ev else None, r))
G = C.Counter(); npair = 0; gaps = []
for s_, L in by.items():
    L.sort(key=lambda x: x[0])
    for (c1, _, r1), (c2, e2, r2) in zip(L, L[1:]):
        if not (r1["m"].get("commit") and 500 < r1["m"]["commit"] < 525) or e2 is None: continue
        npair += 1; g = e2 - c1; gaps.append(g)
        for lim in (0.5, 1.0, 2.0):
            if g < lim: G[lim] += 1
print(f"  (b) silence-path commit -> next capture's first partial (or speech_end), same socket, pairs n {npair}:",
      {f"<{k}s": f"{G[k]} ({100*G[k]/npair:.1f}%)" for k in (0.5, 1.0, 2.0)}, "gap p10/p25/p50 s",
      round(pct(gaps, .1), 2), round(pct(gaps, .25), 2), round(pct(gaps, .5), 2))
# 2c merges, coalesces
mg = R["merged"]
print(f"  (c) turn_merged rows {len(mg)} (continuation folded into in-flight run); inflight_age_s {fmt([round(x['inflight_age_s'],2) for x in mg if x.get('inflight_age_s') is not None])}; audible {C.Counter(x.get('audible') for x in mg)}")
print(f"      turn_coalesced rows {len(R['coalesced'])}; queued_age_s {fmt([round(x['queued_age_s'],2) for x in R['coalesced'] if x.get('queued_age_s') is not None])}")
# 2d reply cut by his continuing: barge aborts/cancels, time from the answered capture's commit
cw_by_run = {}
for r in M:
    if r["run_id"] and r["anchor_ts"] and r["m"].get("commit") is not None:
        cw_by_run[r["run_id"]] = T(r["anchor_ts"]) + r["m"]["commit"] / 1000
ab = [a for a in R["aborted"] if a.get("reason") in ("barge_in", "onset-cancelled-continuation", "superseded-merge")]
for reason in ("barge_in", "onset-cancelled-continuation", "superseded-merge"):
    xs = [T(a["ts"]) - cw_by_run[a["run_id"]] for a in ab if a["reason"] == reason and a.get("run_id") in cw_by_run]
    hw = [a for a in ab if a["reason"] == reason]
    print(f"      run_aborted {reason}: {len(hw)}; joined to capture {len(xs)}; s after commit {fmt([round(x,2) for x in xs])}; <2s {sum(x<2 for x in xs)}; heard_while_speaking {sum(bool(a.get('heard_while_speaking')) for a in hw)}")
ca2 = [c for c in R["cancelled"] if c.get("reason") in ("barge", "barge_in")]
xs = [T(c["ts"]) - cw_by_run[c["run_id"]] for c in ca2 if c.get("run_id") in cw_by_run]
print(f"      speech_cancelled barge/barge_in {len(ca2)} (was_speaking {sum(bool(c.get('was_speaking')) for c in ca2)}); joined {len(xs)}; s after commit {fmt([round(x,2) for x in xs])}; <2s {sum(x<2 for x in xs)} <4s {sum(x<4 for x in xs)}")

print("\n## part 3: replay on kept clips (Silero, repo code, fresh state per clip) (D)")
byclip = {r["clip_name"]: r for r in M if r.get("clip_name")}
def replay(p, nsil, min_turn=0.45, fb=2.0, weak=63, ons=4):
    """First commit index and why, on the live rules (vad.py decide + turn_end._on_pause)."""
    trig = False; srun = vrun = wrun = 0; start_t = None; fb_at = None; pauses = []
    for i, x in enumerate(p):
        t = (i + 1) * FR
        if fb_at is not None and t >= fb_at: return i, "fallback", pauses
        if x >= TH:
            srun = 0; vrun += 1
            if not trig and vrun >= ons:
                trig = True; wrun = 0; start_t = t; fb_at = None
        else:
            if trig and srun > 0 and False: pass
            vrun = 0
            if trig:
                srun += 1
                if srun >= nsil:
                    trig = False; span = t - start_t
                    if span >= min_turn: return i, "silence", pauses
                    fb_at = t + fb; srun = 0
        if trig:
            wrun = 0 if x >= 0.7 else wrun + 1
            if wrun >= weak: return i, "max_silence", pauses
    return None, None, pauses
def pause_runs(p):
    """Sub-threshold runs while open that ended in resumed voice (internal pauses), and the final run."""
    trig = False; srun = vrun = 0; runs = []; cur = []
    for i, x in enumerate(p):
        if x >= TH:
            if trig and srun: runs.append((srun, max(cur), i))
            srun = 0; cur = []; vrun += 1
            if not trig and vrun >= 4: trig = True
        else:
            vrun = 0
            if trig: srun += 1; cur.append(x)
            if trig and srun >= 16: trig = False; srun = 0; cur = []
    return runs
rows = []; agree = C.Counter(); bestd = []
for name, v in P.items():
    r = byclip.get(name)
    if not r or "p" not in v: continue
    c = r["m"].get("commit")
    if not (c and 500 < c < 525): continue
    cc = cut.get(r["id"])
    if not cc or len(cc["prob"]) < 48: agree["no full turn_cut"] += 1; continue
    p = v["p"]; rec = cc["prob"]; best = None
    for off in range(-40, 41):
        e = len(p) - 1 + off
        pairs = [(p[e - 31 + i], rec[i]) for i in range(32) if 0 <= e - 31 + i < len(p)]
        if len(pairs) < 24: continue
        d_ = st.mean(abs(x - y) for x, y in pairs)
        if best is None or d_ < best[0]: best = (d_, e)
    if best is None or best[0] >= ALIGN: agree[f"clip does not align to recorded probs (mean |diff| >= {ALIGN})"] += 1; continue
    bestd.append(best[0]); e = best[1]
    seq = p[:max(0, e - 31)] + rec[:32]          # clip probs, then the RECORDED 32 pre-commit frames
    last = len(seq) - 1
    i16, why16, _ = replay(seq, 16)
    if i16 != last: agree[f"live rule does not reproduce the commit ({why16})"] += 1; continue
    agree["reproduced"] += 1
    res = {"last": last, "seq": seq}
    for N in (13, 10): res[N] = replay(seq, N)[:2]
    rows.append(res)
print("clips scored", len(P), "joined to silence-path captures", sum(agree.values()), dict(agree))
print(f"aligned clips: clip-vs-recorded mean |diff| p50 {pct(bestd,.5):.3f} p90 {pct(bestd,.9):.3f}")
n = len(rows)
print("validated turns (live 16-frame rule commits exactly at the recorded commit):", n)
def runmax(seq, i, N): return max(seq[i - N + 1:i + 1])
for N, ms in ((13, 416), (10, 320)):
    pre = [x for x in rows if x[N][0] is not None and x[N][0] < x["last"] - (16 - N)]
    why = C.Counter(x[N][1] for x in pre)
    ok = n - len(pre)
    print(f"  wait {ms} ms ({N} x 32 ms frames): premature (commit inside a pause he resumed from) {len(pre)} ({100*len(pre)/n:.1f}%) {dict(why)}; "
          f"on time {ok}, each {(16-N)*32} ms sooner; mean saved per turn {ok*(16-N)*32/n:.0f} ms")
    # proxy 'sure': max VAD prob inside the N-frame run at the candidate commit
    fin = [runmax(x["seq"], x["last"] - (16 - N), N) for x in rows]
    prm = [runmax(x["seq"], x[N][0], N) for x in pre]
    print(f"    run max prob at candidate commit: final pauses {fmt([round(v,2) for v in fin])}; premature {fmt([round(v,2) for v in prm])}")
    for gate in (0.02, 0.05, 0.1, 0.2):
        g_ok = sum(1 for v in fin if v < gate); g_pre = sum(1 for v in prm if v < gate)
        print(f"    gate 'commit at {ms} only if run max < {gate}': premature {g_pre} ({100*g_pre/n:.1f}%), sooner on {g_ok} ({100*g_ok/n:.1f}%), mean saved {g_ok*(16-N)*32/n:.0f} ms/turn")
