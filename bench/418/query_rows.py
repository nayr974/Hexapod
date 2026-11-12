# Brief 418: read-only join of the frozen clip set to gx10-1's store.
# Run as: ssh ryan@192.168.88.1 'python3 -I -' < bench/418/query_rows.py  (NAMES filled in below)
# Join: clip basename == basename(turn_marks.clip_path) (ledger, writer brain.gateway_voice);
#       turn_cut.turn_marks_id == turn_marks.id (the streaming partial at commit);
#       turns row: same session, role 'user', ts within 250 ms of the turn_marks ledger ts, nearest.
import json, os, sqlite3, datetime as dt
NAMES = __NAMES__
c = sqlite3.connect("file:" + os.path.expanduser("~/.local/share/hexapod/hexapod.db") + "?mode=ro", uri=True)
def ep(s):
    return dt.datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp()
marks = {}
for mid, ts, js in c.execute(
        "select id, ts, json from ledger where writer='brain.gateway_voice' and "
        "json_extract(json,'$.event')='turn_marks' and json_extract(json,'$.clip_path') is not null "
        "and ts >= '2026-11-12T00:00' and ts < '2026-11-13T00:00'"):
    d = json.loads(js)
    marks.setdefault(os.path.basename(d["clip_path"]), []).append((mid, ts, d))
cuts = {}
for cid, ts, js in c.execute(
        "select id, ts, json from ledger where json_extract(json,'$.event')='turn_cut' "
        "and ts >= '2026-11-12T00:00' and ts < '2026-11-13T00:00'"):
    d = json.loads(js)
    cuts[d.get("turn_marks_id")] = (cid, d.get("partial"), d.get("reason"))
turns = [(i, ts, ep(ts), sid, src, txt, so) for i, ts, sid, src, txt, so in c.execute(
    "select id, ts, session_id, source, text, speech_outcome from turns where role='user' "
    "and ts >= '2026-11-12T00:00' and ts < '2026-11-13T00:00'")]
now = c.execute("select strftime('%Y-%m-%dT%H:%M:%fZ','now')").fetchone()[0]
print(json.dumps({"_query_clock_utc": now, "n_names": len(NAMES), "n_marks_named": sum(len(v) for v in marks.values())}))
for name in NAMES:
    m = marks.get(name, [])
    out = {"clip": name, "n_marks": len(m)}
    if len(m) == 1:
        mid, mts, d = m[0]
        t0 = ep(mts)
        cand = [t for t in turns if t[3] == d.get("session_id") and abs(t[2] - t0) <= 0.25]
        cand.sort(key=lambda t: abs(t[2] - t0))
        cut = cuts.get(mid)
        out.update({
            "marks_id": mid, "marks_ts": mts, "session_id": d.get("session_id"),
            "turn_started_utc": d.get("turn_started_utc"), "stt_source": d.get("stt_source"),
            "second_pass_model": d.get("second_pass_model"), "second_pass_ms": d.get("second_pass_ms"),
            "streaming_chars": d.get("streaming_chars"), "second_pass_chars": d.get("second_pass_chars"),
            "texts_differ": d.get("texts_differ"), "transcript_chars": d.get("transcript_chars"),
            "second_pass_clip_s": d.get("second_pass_clip_s"), "second_pass_lead_s": d.get("second_pass_lead_s"),
            "second_pass_truncated": d.get("second_pass_truncated"), "second_pass_bound": d.get("second_pass_bound"),
            "reason": d.get("reason"), "anchor": d.get("anchor"), "anchor_ts": d.get("anchor_ts"),
            "marks_ms": d.get("marks_ms"), "chain_eos_to_final_ms": (d.get("chain") or {}).get("eos_to_final_ms"),
            "cut_id": cut[0] if cut else None, "cut_partial": cut[1] if cut else None,
            "n_turn_candidates": len(cand),
        })
        if cand:
            t = cand[0]
            out.update({"turn_id": t[0], "turn_ts": t[1], "turn_dt_ms": round((t[2] - t0) * 1000, 1),
                        "turn_source": t[4], "turn_text": t[5], "speech_outcome": t[6]})
    print(json.dumps(out, ensure_ascii=False))
