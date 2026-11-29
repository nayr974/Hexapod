"""BRIEF 694 replay model: stored tts_trace rows (11-28 22:08Z on, session
reachy) through a sender's rules. MODELLED, not measured.
usage: python3 model.py dump.json {old|new|notrim} [RECENT_GAPS]"""
import importlib.util, json, os, statistics as st, sys
R = 48000.0  # bytes per second, 24 kHz s16
arm = sys.argv[2]
def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m); return m
cz = load(os.environ["OLD_CUSHION"] if arm == "old" else
          "brain/src/brain/gateway_voice/cushion.py", "cz")
if len(sys.argv) > 4:
    cz.STALL_FACTOR = float(sys.argv[4])
if len(sys.argv) > 3 and hasattr(cz, "RECENT_GAPS"):
    cz.RECENT_GAPS = int(sys.argv[3])
d = json.load(open(sys.argv[1]))
tr = sorted((x for x in d["tts_trace"] if x["j"]["session_id"] == "reachy"), key=lambda x: x["id"])
marks = {x["j"]["run_id"]: x["j"] for x in d["turn_marks"] if x["j"].get("session_id") == "reachy"}

def recon(cl, chs):
    """Engine arrivals per sent piece: pieces sent within 5 ms are one release;
    a release that ended a cushion hold started at the hold's start, so its
    first piece arrived then and the rest are spread to the release."""
    holds = [(e[1], e[1] + e[2]) for e in (cl.get("cushion") or []) if e[0] == "hold"]
    groups = []
    for i, b, rcv, snt in chs:
        if groups and rcv - groups[-1][0] <= 5.0:
            groups[-1][1].append(b)
        else:
            groups.append([rcv, [b]])
    out = []
    for gi, (g, bs) in enumerate(groups):
        h = next((s for s, e in holds if abs(e - g) <= 5.0), None)
        if h is None and gi == 0 and len(bs) > 1 and cl.get("t_engine_first_byte_ms"):
            h = min(g, cl["t_engine_first_byte_ms"])
        n = len(bs)
        for k, b in enumerate(bs):
            a = g if h is None or n == 1 and h is None else (h + (g - h) * (k / (n - 1)) if n > 1 else h)
            out.append((a, b, gi == 0))
    return out

POS=[]
def run():
    cz.set_last_interval(None)
    replies = []
    for x in tr:
        t = x["j"]; ch = t["chunks"]; k = 0
        end = None; sends = []; first_send = None; first_audible = None; old_first = None
        old_aud = None
        for cl in t["clauses"]:
            n = cl["chunks"]; chs = ch[k:k + n]; k += n
            if not chs:
                continue
            arr = recon(cl, chs)
            trim = (cl.get("head_trim_ms") or 0.0)
            gate = cz.DryCushion(bytes_per_s=R)
            def send(now, b, ci=cl["index"], j=None):
                nonlocal end
                sends.append((now, b / R, ci, j))
                end = max(end if end is not None else now, now) + b / R
            def pi_left(now):
                return 0.0 if end is None else max(0.0, end - now) / 1000.0 * 1000.0
            piece_no = 0
            for pi_, (a, b, head) in enumerate(arr):
                now = a / 1000.0
                tb = int(round(trim * R / 1000.0)) // 2 * 2 if pi_ == 0 else 0
                raw = b + tb
                gate.arrived(raw, now)
                sent = raw if arm == "notrim" else b
                if arm == "new" and pi_ == 0 and trim > 0:
                    gate.hold_for_next()
                left = 0.0 if end is None else max(0.0, end - now)
                for o in gate.offer(b"\0" * sent, now=now, pi_left_s=left):
                    if first_send is None and cl["index"] == 0:
                        first_send = now
                    send(now, len(o), j=piece_no)
                    piece_no += 1
            tend = max(a for a, _, _ in arr) / 1000.0
            for o in gate.flush(tend):
                if first_send is None and cl["index"] == 0:
                    first_send = tend
                send(tend, len(o), j=piece_no); piece_no += 1
            gate.close()
            if cl["index"] == 0:
                old_first = chs[0][3] / 1000.0 if chs[0][3] is not None else chs[0][2] / 1000.0
                on = cl.get("onset_ms")
                if on is not None:
                    sent_on = max(0.0, on - trim) / 1000.0
                    old_aud = old_first + sent_on
                    if arm == "notrim":
                        fb = (cl.get("t_engine_first_byte_ms") or arr[0][0]) / 1000.0
                        first_audible = max(fb, arr[0][0] / 1000.0 if arr else fb) + on / 1000.0
                    else:
                        first_audible = first_send + sent_on
            pa = cl.get("pause_applied_ms") if arm != "notrim" else cl.get("pause_ms")
            if pa:
                send(tend, pa / 1000.0 * R, j="pause")
        # dries: a gap ended by a piece that is not its clause's first
        sends.sort(key=lambda s: s[0])
        e = None; dries = []
        for now, a, ci, j in sends:
            if e is not None and now > e + 0.010 and j not in (0, "pause"):
                dries.append(now - e); POS.append(j)
            e = (max(e, now) if e is not None else now) + a
        m = marks.get(t["run_id"], {}).get("chain", {}).get("first_delta_to_first_audible_ms")
        fv = None
        if m is not None and old_aud is not None and first_audible is not None:
            fv = m + (first_audible - old_aud) * 1000.0
        replies.append((t["run_id"], dries, m, fv))
    return replies

rep = run()
nd = sum(len(r[1]) for r in rep); nr = sum(1 for r in rep if r[1])
allD = [x for r in rep for x in r[1]]
print(f"arm={arm} RECENT={getattr(cz,'RECENT_GAPS',None)} replies={len(rep)} dries={nd} "
      f"per_reply={nd/len(rep):.2f} replies_with={nr} ({100*nr/len(rep):.0f}%) "
      f"median_dry_ms={(st.median(allD)*1000 if allD else 0):.0f} total_dry_s={sum(allD):.1f}")
base = [r[2] for r in rep if r[2] is not None]; fv = [r[3] for r in rep if r[3] is not None]
print(f"  first_delta_to_first_audible: as stored median {st.median(base):.0f} (n={len(base)}); "
      f"this arm median {st.median(fv):.0f} (n={len(fv)})")
from collections import Counter
print("  dry ended by piece:", sorted(Counter(min(p,3) for p in POS).items()))
json.dump({r[0]: [r[3], len(r[1])] for r in rep}, open(f"bench/694/fv_{arm}.json", "w"))
