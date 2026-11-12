# Brief 418: score the three arms and the latencies. Stdlib only.
# Run as: python3 -I bench/418/score.py bench/418/raw > bench/418/raw/score.txt
import json, os, re, statistics, sys
raw = sys.argv[1]
S = json.load(open(os.path.join(raw, "set60.json")))
R = {}
for l in open(os.path.join(raw, "r2t2_runs.jsonl")):
    o = json.loads(l)
    if o.get("event") == "clip":
        R[(o["clip"], o["U"])] = o
# The live name fixups (brain/src/brain/turn/fixups.py FIXUPS), applied to every hypothesis the
# same way the brain applies them to a turn's text; the reference (turns.text) already carries them.
FIX = {"richie": "reachy", "ritchie": "reachy", "reachie": "reachy", "rachine": "reachy",
       "ricci": "reachy", "sydney": "sidney", "reggie": "reachy", "richia": "reachy"}
# Spelling / contraction equivalences applied to reference and hypothesis alike, so a scorer
# difference is a word difference and not a house style (favourite/favorite, gonna/going to).
EQ = {"favourite": "favorite", "gonna": "going to", "wanna": "want to", "cause": "because",
      "'cause": "because", "ok": "okay"}
def norm(t, fix=True):
    t = (t or "").lower().replace("-", " ")
    t = re.sub(r"[^\w' ]+", " ", t)
    w = []
    for x in t.split():
        x = x.strip("'")
        if x:
            w.extend(EQ.get(x, x).split())
    return [FIX.get(x, x) for x in w] if fix else w
def edits(r, h):
    d = list(range(len(h) + 1))
    for i in range(1, len(r) + 1):
        p, d[0] = d[0], i
        for j in range(1, len(h) + 1):
            p, d[j] = d[j], min(d[j] + 1, d[j - 1] + 1, p + (r[i - 1] != h[j - 1]))
    return d[len(h)]
def wer(pairs, fix=True):
    e = n = 0
    for ref, hyp in pairs:
        rr, hh = norm(ref, True), norm(hyp, fix)
        e += edits(rr, hh); n += len(rr)
    return e, n, round(100.0 * e / n, 2) if n else None
def pct(xs, q):
    xs = sorted(xs); k = (len(xs) - 1) * q; f = int(k); c = min(f + 1, len(xs) - 1)
    return round(xs[f] + (xs[c] - xs[f]) * (k - f), 1)
def summ(xs):
    return {"n": len(xs), "p50": pct(xs, .5), "p90": pct(xs, .9), "max": round(max(xs), 1), "mean": round(statistics.mean(xs), 1)}
CORR = {k: v for k, v in json.load(open(os.path.join(raw, "reference_corrections.json"))).items() if not k.startswith("_")}
for s_ in S:
    s_["reference_verbatim"] = s_["reference"]
    if s_["clip"] in CORR:
        assert CORR[s_["clip"]]["from"] == s_["reference"], s_["clip"]
        s_["reference_corrected"] = CORR[s_["clip"]]["to"]
    else:
        s_["reference_corrected"] = s_["reference"]
print("n clips", len(S), "R2T2 runs", len(R), "reference corrections", len(CORR))
rec = [s for s in S if s["arm1_first_pass"] is not None]
print("arm 1 recoverable", len(rec), "of", len(S), {h: sum(1 for s in S if s["arm1_how"] == h) for h in sorted({s["arm1_how"] for s in S})})
for refkey in ("reference_verbatim", "reference_corrected"):
  for s_ in S:
    s_["reference"] = s_[refkey]
  print("\n== WER %% vs %s, corpus-level: (edits, ref words, WER) ==" % refkey)
  for label, subset in (("all 60", S), ("arm-1-recoverable %d" % len(rec), rec)):
    print("--", label)
    if subset is rec:
        print("  arm 1 live first pass        ", wer([(s["reference"], s["arm1_first_pass"]) for s in subset]),
              " no-fixup:", wer([(s["reference"], s["arm1_first_pass"]) for s in subset], False))
    print("  arm 2 live second pass       ", wer([(s["reference"], s["arm2_second_pass"]) for s in subset]))
    for U in (1, 0):
        pr = [(s["reference"], R[(s["clip"], U)]["final"]) for s in subset]
        print(f"  arm 3 R2T2 160 ms U={U}         ", wer(pr), " no-fixup:", wer(pr, False))
for s_ in S:
    s_["reference"] = s_["reference_verbatim"]
# Cross-agreement where the reference is not involved (the scale of model disagreement).
print("\n== agreement between hypotheses (WER of B against A as reference), recoverable subset ==")
print("  first pass vs second pass    ", wer([(s["arm2_second_pass"], s["arm1_first_pass"]) for s in rec]))
for U in (1, 0):
    print(f"  R2T2 U={U} vs first pass       ", wer([(s["arm1_first_pass"], R[(s['clip'], U)]["final"]) for s in rec]))
print("  R2T2 U=0 vs R2T2 U=1         ", wer([(R[(s['clip'], 1)]["final"], R[(s['clip'], 0)]["final"]) for s in S]))
print("\n== R2T2 latency on the chunk clock (real-time feed simulated: chunk k is ready at its audio end;")
print("   emit_k = max(audio_end_k, emit_{k-1}) + compute_k; finish after the last chunk) ==")
for U in (1, 0):
    ftw, ftw_on, ttf, chunk_ms, rtf, viol, nofirst = [], [], [], [], [], 0, 0
    for s in S:
        o = R[(s["clip"], U)]; emit = 0.0; first = None; prev = []
        for c in o["calls"]:
            emit = max(c["audio_end_s"], emit) + c["ms"] / 1000.0
            chunk_ms.append(c["ms"])
            w = norm(c["fixed"], False)
            if first is None and w:
                first = emit
            # a committed word changed: every earlier word but the last must stay; the last
            # committed word may only grow (a token boundary inside a word is not a revision)
            # an empty return is "no decode this call" (fixed_text starts as "" and a sub-chunk
            # tail is only buffered), not a revision
            if prev and w and (w[:len(prev) - 1] != prev[:-1] or len(w) < len(prev)
                         or not w[len(prev) - 1].startswith(prev[-1])):
                viol += 1
            if len(w) >= len(prev):
                prev = w
        fin = max(o["dur_s"], emit) + o["finish_ms"] / 1000.0
        if first is None:
            nofirst += 1; first = fin
        ftw.append(first * 1000); ftw_on.append((first - 0.5) * 1000)
        ttf.append((fin - o["dur_s"]) * 1000)
        rtf.append((sum(c["ms"] for c in o["calls"]) + o["finish_ms"]) / 1000.0 / o["dur_s"])
    print(f"-- U={U}")
    print("  first committed word, ms from clip start      ", summ(ftw), "(no word before finish:", nofirst, ")")
    print("  first committed word, ms from VAD open (-500)  ", summ(ftw_on))
    print("  time to final, ms after the clip's last sample ", summ(ttf))
    print("  per-call compute ms                            ", summ(chunk_ms))
    print("  compute / audio (RTF)                          ", {k: round(v / 1000, 3) if k != "n" else v for k, v in summ([x * 1000 for x in rtf]).items()})
    print("  committed-prefix violations (a committed word later changed):", viol)
print("\n== live arms, time to final from the turn_marks row (ms) ==")
# rows whose anchor is the VAD speech_end carry marks_ms.speech_end == 0.0; timer-path rows do not
C = [s for s in S if "commit" in s["marks_ms"]]
E = [s for s in S if "speech_end" in s["marks_ms"]]
EC = [s for s in E if "commit" in s["marks_ms"]]
print("  rows with a commit mark", len(C), "; anchored on speech_end", len(E))
fp_c = [s["marks_ms"]["stt_final"] - s["marks_ms"]["commit"] for s in C]
fp_e = [s["marks_ms"]["stt_final"] for s in E]
sp_c = [s["marks_ms"]["final"] - s["marks_ms"]["commit"] + s["second_pass_ms"] for s in C]
sp_e = [s["marks_ms"]["final"] + s["second_pass_ms"] for s in E]
import datetime as dt
ep = lambda x: dt.datetime.fromisoformat(x.replace("Z", "+00:00")).timestamp()
row = [(ep(s["turn_ts"]) - ep(s["anchor_ts"])) * 1000 for s in E]
print("  arm 1 first pass: stt_final - commit          ", summ(fp_c))
print("  arm 1 first pass: stt_final - speech_end      ", summ(fp_e))
print("  arm 2 second pass: final - commit + second_pass_ms ", summ(sp_c))
print("  arm 2 second pass: final - speech_end + second_pass_ms", summ(sp_e))
print("  turns.ts - turn_marks.anchor_ts (speech_end)  ", summ(row))
FP = [s for s in E if "first_partial" in s["marks_ms"]]
rows_ = {json.loads(l).get("clip"): json.loads(l) for l in open(os.path.join(raw, "rows.jsonl"))}
fpw = [(ep(s["anchor_ts"]) + s["marks_ms"]["first_partial"] / 1000 - ep(rows_[s["clip"]]["turn_started_utc"])) * 1000 for s in FP]
print("  live first partial (revisable), ms from clip start", summ(fpw))
print("  commit - speech_end (the endpointer's wait)    ", summ([s["marks_ms"]["commit"] for s in EC]))
print("  second_pass_ms (row)                           ", summ([s["second_pass_ms"] for s in S]))
print("  clip seconds                                   ", summ([s["clip_s"] for s in S]))
# Per-clip table for the ear.
out = open(os.path.join(raw, "per_clip.tsv"), "w")
out.write("clip\tref_words\tarm1_how\tarm1_edits\tU1_edits\tU0_edits\treference\tarm1\tU1\tU0\n")
for s in S:
    r = norm(s["reference"]); a1 = s["arm1_first_pass"]
    u1, u0 = R[(s["clip"], 1)]["final"], R[(s["clip"], 0)]["final"]
    out.write("\t".join(map(str, [s["clip"], len(r), s["arm1_how"], "" if a1 is None else edits(r, norm(a1)),
              edits(r, norm(u1)), edits(r, norm(u0)), s["reference"], a1 or "", u1, u0])) + "\n")
