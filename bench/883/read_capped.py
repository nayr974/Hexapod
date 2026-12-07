"""883 (3): the capped (10.0 s, no-onset bound) clips the candidate left empty, against
the ones it read. Per clip, from the WAV alone (no audio leaves this script): the
head's energy (the first 100 ms: a cut mid-word is loud there), the silence at the
head (time to the first 20 ms frame above -45 dBFS), the voiced share, the loudest
frame; joined to the live turn_marks row (gx10-1, mode=ro, marks_capped.py) for
the live listens' texts. Usage: python3 -I read_capped.py <run-dir> <clips> <out.json>"""
import json, math, os, subprocess, sys, wave
import statistics as S
RUN, CL, OUT = sys.argv[1:4]
HERE = os.path.dirname(os.path.abspath(__file__))
rows = [json.loads(l) for l in open(os.path.join(RUN, "out.jsonl"))]
def frames(f):
    with wave.open(os.path.join(CL, f)) as w:
        n = w.getnframes(); raw = w.readframes(n)
    import array
    a = array.array("h"); a.frombytes(raw)
    step = 320  # 20 ms
    out = []
    for i in range(0, len(a) - step + 1, step):
        seg = a[i:i + step]
        rms = math.sqrt(sum(x * x for x in seg) / step) / 32768.0
        out.append(20 * math.log10(max(rms, 1e-7)))
    return n / 16000.0, out
cap = []
for r in rows:
    d, fr = frames(r["file"]) if True else (0, [])
    if d < 9.99:
        continue
    pk = max(fr)
    #: "loud" is RELATIVE: a frame within 20 dB of the clip's own loudest. An
    #: absolute floor counts the room (music, fans) as voice.
    on = [i for i, x in enumerate(fr) if x > pk - 20.0]
    cap.append({"file": r["file"], "empty": not r["text"].strip(), "b_text": r["text"],
                "head100_dbfs": round(max(fr[:5]), 1), "head_below_peak_db": round(pk - max(fr[:5]), 1),
                "lead_to_loud_s": round(on[0] * 0.02, 2), "loud_share": round(len(on) / len(fr), 3),
                "loud_span_s": round((on[-1] - on[0] + 1) * 0.02, 2), "peak_dbfs": round(pk, 1),
                "tail_below_peak_db": round(pk - max(fr[-5:]), 1)})
names = [c["file"] for c in cap]
src = "NAMES = " + repr(json.dumps(names)) + "\n" + open(os.path.join(HERE, "marks_capped.py")).read()
live = json.loads(subprocess.run(["ssh", "ryan@192.168.88.1", "python3 -I -"], input=src,
                                 capture_output=True, text=True, check=True).stdout)
for c in cap:
    c["live"] = live.get(c["file"])
json.dump(cap, open(OUT, "w"), indent=1, ensure_ascii=False)
def summ(g, name):
    m = lambda key: S.median([c[key] for c in g])
    vp = [c["live"]["second_pass_vad_peak"] for c in g if c["live"] and c["live"]["second_pass_vad_peak"] is not None]
    fw = [len((c["live"]["first_text"] or "").split()) for c in g if c["live"]]
    print(f"{name} n={len(g)} | head within 10 dB of peak (cut mid-sound): {sum(c['head_below_peak_db'] <= 10 for c in g)}"
          f" | lead to first loud frame median {m('lead_to_loud_s')} s, >=2 s: {sum(c['lead_to_loud_s'] >= 2 for c in g)}"
          f" | loud share median {m('loud_share')} | loud span median {m('loud_span_s')} s"
          f" | peak median {m('peak_dbfs')} dBFS | VAD peak median {S.median(vp):.3f}, >=0.5: {sum(v >= 0.5 for v in vp)}"
          f" | first-listen words median {S.median(fw)}, <=2 words: {sum(w <= 2 for w in fw)}")
e = [c for c in cap if c["empty"]]; t = [c for c in cap if not c["empty"]]
summ(e, "empty"); summ(t, "read ")
for g, name in ((e, "empty"), (t, "read ")):
    lv = [c["live"] for c in g if c["live"]]
    print(name, "joined", len(lv), "bound", dict(__import__("collections").Counter(x["second_pass_bound"] for x in lv)),
          "stt_source", dict(__import__("collections").Counter(x["stt_source"] for x in lv)),
          "live second text empty", sum(not (x["second_text"] or "").strip() for x in lv),
          "first text empty", sum(not (x["first_text"] or "").strip() for x in lv))
for c in e:
    l = c["live"] or {}
    print(f"  {c['file'][:20]} head-pk {c['head_below_peak_db']:5.1f} lead {c['lead_to_loud_s']:5.2f} loud {c['loud_share']:.2f} "
          f"peak {c['peak_dbfs']:6.1f} vadpk {l.get('second_pass_vad_peak')} | first {l.get('first_text')!r:.45} | live2nd {l.get('second_text')!r:.45}")
