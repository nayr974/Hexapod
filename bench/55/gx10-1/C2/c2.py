"""Task 55 C.2 -- Ryan's own turns, old engine vs new EXL3 engine.

Reads only. Two surfaces, named per figure:
  (A) gateway / turn_marks   -- single-JSON-encoded. The chain legs.
      stitched speech_end-anchored (mic socket) <-> attach-anchored (driven
      TTS socket) by wall clock, exactly as bench/54/.../chain.py does it.
  (B) model_gateway          -- DOUBLE-JSON-encoded; every read goes through
      json_extract(json_extract(json,'$'),'$.x'). ttft_ms, prompt_tokens,
      cached_tokens, completion_tokens, total_ms.
      Its `ts` is the END of the call: start = ts - total_ms.  Proven by
      final->send arithmetic below.
"""
import sqlite3, json, datetime as dt, sys

DB = "/home/ryan/.local/share/hexapod/hexapod.db"
con = sqlite3.connect("file:%s?mode=ro" % DB, uri=True)

NEW_A = "2026-09-20T23:38:47.149Z"        # Application startup complete, EXL3
OLD_STOP = "2026-09-20T22:15:07.196Z"     # old container stopped

def ts(s): return dt.datetime.fromisoformat(s.replace("Z", "+00:00"))
def ms(a, b): return (b - a).total_seconds() * 1000.0

def pct(v, p):
    v = sorted(v)
    if not v: return None
    if len(v) == 1: return v[0]
    k = (len(v) - 1) * p; f = int(k); c = min(f + 1, len(v) - 1)
    return v[f] + (v[c] - v[f]) * (k - f)

# ---------- surface B: model_gateway stream_turn, consumer=turn ----------
GQ = """select ts,
        json_extract(json_extract(json,'$'),'$.ttft_ms'),
        json_extract(json_extract(json,'$'),'$.total_ms'),
        json_extract(json_extract(json,'$'),'$.prompt_tokens'),
        json_extract(json_extract(json,'$'),'$.cached_tokens'),
        json_extract(json_extract(json,'$'),'$.completion_tokens'),
        json_extract(json_extract(json,'$'),'$.tags'),
        json_extract(json_extract(json,'$'),'$.error')
        from ledger where source='model_gateway'
        and json_extract(json_extract(json,'$'),'$.method')='stream_turn'
        and ts>=? and ts<? order by ts"""

def gw(a, b, session=None, consumer="turn"):
    out = []
    for r in con.execute(GQ, (a, b)):
        tags = json.loads(r[6]) if r[6] else {}
        if tags.get("consumer") != consumer: continue
        if session is not None and tags.get("session") != session: continue
        out.append(dict(ts_end=r[0], ttft=r[1], total=r[2], pt=r[3], ct=r[4],
                        cpl=r[5], run_id=tags.get("run_id"),
                        burst=tags.get("burst"), err=r[7],
                        t_end=ts(r[0]),
                        t_start=ts(r[0]) - dt.timedelta(milliseconds=r[2] or 0)))
    return out

# ---------- surface A: gateway turn_marks ----------
TQ = """select json from ledger where source='gateway'
        and json_extract(json,'$.event')='turn_marks'
        and json_extract(json,'$.session_id')=?
        and json_extract(json,'$.anchor_ts')>=?
        and json_extract(json,'$.anchor_ts')<? order by json_extract(json,'$.anchor_ts')"""

def marks(a, b, session="reachy"):
    return [json.loads(j) for (j,) in con.execute(TQ, (session, a, b))]

def stitch(rs, calls):
    # DROP empty-transcript eos anchors: 20:46:11.011Z carries 0 words, no
    # speaker, and stitches onto its neighbour's run (final->send = -641 ms,
    # i.e. the call started BEFORE this "final"). It is a spurious eos, not a
    # turn of Ryan's, and counting it would double-count one turn.
    stt = [r for r in rs if r.get("anchor") == "speech_end" and "final" in r["marks_ms"]
           and (r.get("transcript_words") or 0) > 0]
    drv = [r for r in rs if r.get("anchor") == "attach"]
    turns = []
    for s in stt:
        t_eos = ts(s["anchor_ts"])
        m = s["marks_ms"]
        t_final = t_eos + dt.timedelta(milliseconds=m["final"])
        cand = [d for d in drv if 0 <= (ts(d["anchor_ts"]) - t_final).total_seconds() <= 30]
        d = cand[0] if cand else None
        t = {"eos": s["anchor_ts"], "words": s.get("transcript_words"),
             "eos_to_final": m["final"], "eos_to_commit": m.get("commit"),
             "speaker": (s.get("speaker") or {}).get("speaker")}
        if d:
            ta = ts(d["anchor_ts"]); ch = d["chain"]; dm = d["marks_ms"]
            t["run_id"] = d.get("run_id")
            t["attach"] = d["anchor_ts"]
            t["tok_to_clause"] = ch.get("attach_to_first_clause_ms")
            t["clause_to_audio"] = ch.get("first_clause_to_first_audio_ms")
            if dm.get("first_heard") is not None:
                t["eos_to_heard"] = ms(t_eos, ta + dt.timedelta(milliseconds=dm["first_heard"]))
            # gateway calls for this run
            cs = sorted([c for c in calls if c["run_id"] == t["run_id"]], key=lambda c: c["t_start"])
            t["calls"] = cs
            if cs:
                c0 = cs[0]
                t["ttft"] = c0["ttft"]
                t["pt"] = c0["pt"]; t["ct"] = c0["ct"]
                if c0["ttft"] is not None:
                    t["final_to_tok"] = ms(t_final, c0["t_start"] + dt.timedelta(milliseconds=c0["ttft"]))
                    t["final_to_send"] = ms(t_final, c0["t_start"])
                # decode tok/s across all bursts of the run:
                # sum(completion_tokens) / sum(total_ms - ttft_ms)
                dt_ms = sum((c["total"] or 0) - (c["ttft"] or 0) for c in cs
                            if c["ttft"] is not None and c["cpl"])
                ntok = sum(c["cpl"] or 0 for c in cs if c["ttft"] is not None and c["cpl"])
                t["dec_tps"] = (ntok / dt_ms * 1000.0) if dt_ms > 0 else None
                t["dec_tok"] = ntok
                # prefill tok/s on the first call: prompt_tokens / ttft.  An
                # UPPER BOUND on work done per second -- when the engine hits
                # its prefix cache the cached part costs far less, so this is
                # "prompt tokens admitted per second of wait", not a kernel rate.
                if c0["ttft"]: t["prefill_tps"] = c0["pt"] / (c0["ttft"] / 1000.0)
        turns.append(t)
    return turns

LEGS = [("eos_to_final", "eos>STT final"), ("final_to_tok", "final>first token"),
        ("ttft", "TTFT (gateway)"), ("tok_to_clause", "first tok>first clause"),
        ("clause_to_audio", "first clause>first audio"), ("eos_to_heard", "eos>first heard"),
        ("dec_tps", "decode tok/s"), ("prefill_tps", "prompt tok/s of wait")]

def table(name, turns):
    print("=== %s ===" % name)
    print("  n turns with an eos anchor: %d" % len(turns))
    print("  %-26s %3s %10s %10s %10s" % ("leg (ms unless noted)", "n", "p50", "p95", "max"))
    for k, lbl in LEGS:
        v = [t[k] for t in turns if t.get(k) is not None]
        if not v:
            print("  %-26s %3d %10s %10s %10s" % (lbl, 0, "-", "-", "-")); continue
        print("  %-26s %3d %10.1f %10.1f %10.1f" % (lbl, len(v), pct(v, .5), pct(v, .95), max(v)))
    print()

def perturn(name, turns, cold_before=None):
    print("--- %s : per turn ---" % name)
    hdr = ("eos(UTC)", "spk", "wd", "eos>fin", "fin>tok", "TTFT", "tok>cls",
           "cls>aud", "eos>heard", "dec t/s", "prompt", "cached", "uncached", "prefix")
    print("  %-12s %-9s %2s %8s %8s %9s %8s %8s %10s %8s %7s %7s %8s %s" % hdr)
    for t in turns:
        f = lambda x, w=8, d=0: ("%*.*f" % (w, d, x)) if x is not None else "%*s" % (w, "-")
        ct = t.get("ct"); pt = t.get("pt")
        unc = (pt - ct) if (pt is not None and ct is not None) else None
        if ct is None:   prefix = "UNREPORTED"
        elif ct == 0:    prefix = "COLD"
        else:            prefix = "warm"
        print("  %-12s %-9s %2s %8s %8s %9s %8s %8s %10s %8s %7s %7s %8s %s" % (
            t["eos"][11:23], t.get("speaker") or "-", t.get("words"),
            f(t.get("eos_to_final")), f(t.get("final_to_tok")), f(t.get("ttft"), 9),
            f(t.get("tok_to_clause")), f(t.get("clause_to_audio")),
            f(t.get("eos_to_heard"), 10), f(t.get("dec_tps"), 8, 1),
            "%7s" % (pt if pt is not None else "-"),
            "%7s" % (ct if ct is not None else "null"),
            "%8s" % (unc if unc is not None else "-"), prefix))
    print()

# ---------------- windows ----------------
NOW = con.execute("select max(ts) from ledger").fetchone()[0]

WINDOWS = [
  ("NEW ENGINE (EXL3)  %s .. %s" % (NEW_A[11:23], NOW[11:23]), NEW_A, NOW),
  ("OLD ENGINE  20:45:00 .. 21:05:00Z (his last conversation on the old build)",
   "2026-09-20T20:45:00Z", "2026-09-20T21:05:00Z"),
]
for name, a, b in WINDOWS:
    calls = gw(a, b, session="reachy")
    t = stitch(marks(a, b, "reachy"), calls)
    table(name, t); perturn(name, t)

# ---- proof that model_gateway ts is the END of the call ----
print("--- control: final->send derived from (row ts - total_ms), should be small +ve ---")
for name, a, b in WINDOWS:
    calls = gw(a, b, session="reachy")
    for t in stitch(marks(a, b, "reachy"), calls):
        if t.get("final_to_send") is not None:
            print("   %s %s final->send = %.1f ms" % (name[:11], t["eos"][11:23], t["final_to_send"]))
