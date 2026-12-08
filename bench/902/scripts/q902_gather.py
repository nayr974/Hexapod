"""902 gather: numeric fields only (no text) from turn_marks, turn_cut, turn_merged,
turn_coalesced, speech_cancelled, queued_run_dropped, run_aborted. Store mode=ro, ts-bounded."""
import sqlite3, json, sys
db = sqlite3.connect('file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro', uri=True)
T0, T1 = sys.argv[1], sys.argv[2]
out = {k: [] for k in ("marks", "cut", "merged", "coalesced", "cancelled", "qdropped", "aborted")}
EV = {"turn_marks": "marks", "turn_cut": "cut", "turn_merged": "merged", "turn_coalesced": "coalesced",
      "speech_cancelled": "cancelled", "queued_run_dropped": "qdropped", "run_aborted": "aborted"}
TEXTY = {"partial", "text", "first_text", "second_text", "words", "transcript", "fragment", "joined"}
for ev, key in EV.items():
    for rid, ts, src, j in db.execute("select id,ts,source,json from ledger where ts>=? and ts<? and json like ?",
                                      (T0, T1, '%"' + ev + '"%')):
        d = json.loads(j)
        if d.get("event") != ev: continue
        if key == "marks":
            if d.get("session_id") != "reachy": continue
            m = d.get("marks_ms") or {}
            out[key].append({"id": rid, "ts": ts, "anchor_ts": d.get("anchor_ts"), "anchor": d.get("anchor"),
                "run_id": d.get("run_id"), "reason": d.get("reason"), "pcm_s": d.get("pcm_seconds"),
                "words": d.get("transcript_words"), "became": d.get("became"), "became_why": d.get("became_why"),
                "clip": bool(d.get("clip_path")), "started": d.get("turn_started_utc"),
                "sek": d.get("speech_end_key"), "from_partial": d.get("from_partial"),
                "m": {k: v for k, v in m.items() if isinstance(v, (int, float))}, "socket": d.get("socket_id"),
                "fp_rule": d.get("second_pass_rule"), "pre_roll": d.get("second_pass_pre_roll_s"),
                "clip_s": d.get("second_pass_clip_s"), "clip_name": (d.get("clip_path") or "").rsplit("/", 1)[-1] or None})
        elif key == "cut":
            r = {k: v for k, v in d.items() if k not in TEXTY and not isinstance(v, str) or k in ("reason", "run_id", "socket_id", "session_id")}
            r["ts"] = ts; out[key].append(r)
        else:
            r = {k: v for k, v in d.items() if k not in TEXTY and (not isinstance(v, str) or k in ("reason", "run_id", "session_id", "trigger", "via", "speaker", "veto", "dropped_run_id", "barge_run_id", "supersedes_run_id", "was_speaking", "source"))}
            r["ts"] = ts; r["src"] = src; out[key].append(r)
json.dump(out, open(sys.argv[3], "w"))
print({k: len(v) for k, v in out.items()})
