"""Brief 704 (3): his last 50 replies' clause texts, RENDERED on the bench copy per
arm (first chunk 2/3/4 frames then 8, or 8 as live), replayed through the
brain's own sender rules: the clause trim (`ClauseSilenceTrim`, head on every
clause, bed rule, all as live) and the dry cushion (`DryCushion`, 694's rules),
in the order `VoiceSession._clause_stream` applies them. MODELLED sending,
MEASURED engine: each piece arrives at the bench's own measured time and holds
the bench's own PCM.

The model (as 694's, with the engine measured instead of rebuilt):
- clause k's request leaves when clause k-1's last engine chunk arrived (one
  engine, its lock); clause 0's at t=0. Text is assumed ready (it is the
  engine's speed under test, not the LLM's).
- the Pi plays at 1x from the first piece sent; its buffer is the pacer's
  `end = max(end, now) + piece`; a clause's owed pause (`pause_after` of the
  stored pause_ms) is sent as zeros at its last chunk.
- a DRY is a gap > 10 ms ended by a piece that is not its clause's first (694).
- first audible = clause 0's first piece sent + the trim's `sent_onset_ms`.

usage: PYTHONPATH=brain/src python3 replay.py clauses.json <scratch>/out <tag> [<tag> ...]
"""
import json
import os
import statistics as st
import sys

from brain.gateway_voice import cushion as cz
from brain.gateway_voice.tts import ClauseSilenceTrim

R = 48000.0
clauses_path, outdir, tags = sys.argv[1], sys.argv[2], sys.argv[3:]
replies = json.load(open(clauses_path))


def load(tag):
    # arms.py output: 70_<tag> (all 155), with 71_<tag> (the renders that had
    # Tier B busy beside them, re-rendered in the quiet window) taking their place;
    # 72_/73_<tag> for the arms rendered whole in the quiet window.
    rows = {}
    for prefix in ("70", "71", "72", "73"):
        f = f"{outdir}/res/{prefix}_{tag}.json"
        if not os.path.exists(f):
            continue
        for r in json.load(open(f))["rows"]:
            rows[r["id"]] = r
    return rows


def run(tag):
    rows = load(tag)
    cz.set_last_interval(None)
    per = []
    for rep in replies:
        t_req = 0.0
        sends = []
        end = None
        first_send = None
        first_aud = None
        fb0 = None
        for cl in rep["clauses"]:
            cid = f"{rep['id']}-{cl['index']}"
            r = rows.get(cid)
            if r is None or not r["chunks"]:
                continue
            pcm = open(f"{outdir}/pcm/{tag}/{cid}.pcm", "rb").read()
            trim = ClauseSilenceTrim(sample_rate=24000, enabled=True, head=True, bed=True)
            gate = cz.DryCushion(bytes_per_s=R)
            off = 0
            arrivals = []
            for c in r["chunks"]:
                arrivals.append((t_req + c["t_ms"] / 1000.0, pcm[off:off + c["bytes"]]))
                off += c["bytes"]
            if cl["index"] == 0:
                fb0 = arrivals[0][0]
            piece_no = [0]

            def send(now, b, j):
                nonlocal end, first_send
                if first_send is None:
                    first_send = now
                sends.append((now, b / R, cl["index"], j))
                end = max(end if end is not None else now, now) + b / R

            def emit(piece, now):
                left = 0.0 if end is None else max(0.0, end - now)
                for o in gate.offer(piece, now=now, pi_left_s=left):
                    send(now, len(o), piece_no[0])
                    piece_no[0] += 1

            for now, chunk in arrivals:
                gate.arrived(len(chunk), now)
                holding = trim.head_holding
                pieces = trim.feed(chunk)
                if holding and pieces and trim.head_trim_ms > 0.0:
                    gate.hold_for_next()
                for p in pieces:
                    emit(p, now)
            tend = arrivals[-1][0]
            for p in trim.flush():
                emit(p, tend)
            for o in gate.flush(tend):
                send(tend, len(o), piece_no[0])
                piece_no[0] += 1
            gate.close()
            if cl["index"] == 0 and first_aud is None and first_send is not None and trim.sent_onset_ms is not None:
                first_aud = first_send + trim.sent_onset_ms / 1000.0
            pa = trim.pause_after(cl.get("pause_ms") or 0)
            if pa:
                sends.append((tend, pa / 1000.0, cl["index"], "pause"))
                end = max(end if end is not None else tend, tend) + pa / 1000.0
            t_req = tend
        sends.sort(key=lambda s: s[0])
        e = None
        dries = []
        for now, a, ci, j in sends:
            if e is not None and now > e + 0.010 and j not in (0, "pause"):
                dries.append(now - e)
            e = (max(e, now) if e is not None else now) + a
        per.append({"id": rep["id"], "dries": dries, "first_byte": fb0, "first_audible": first_aud})
    nd = sum(len(p["dries"]) for p in per)
    nr = sum(1 for p in per if p["dries"])
    allD = [d for p in per for d in p["dries"]]
    fa = [p["first_audible"] for p in per if p["first_audible"] is not None]
    fb = [p["first_byte"] for p in per if p["first_byte"] is not None]
    print(f"{tag:12s} replies={len(per)} dries={nd} replies_with={nr} total_dry_s={sum(allD):.2f} "
          f"median_dry_ms={(st.median(allD) * 1000 if allD else 0):.0f} "
          f"clause0 first_byte p50={st.median(fb) * 1000:.0f} ms, first_audible p50={st.median(fa) * 1000:.0f} ms "
          f"p90={sorted(fa)[int(0.9 * len(fa))] * 1000:.0f} (n={len(fa)})")
    return per


out = {t: run(t) for t in tags}
json.dump(out, open(f"{outdir}/replay.json", "w"))
