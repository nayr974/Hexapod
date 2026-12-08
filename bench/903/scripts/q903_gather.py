"""903 gather: numeric fields only (no text, no speaker labels) from turn_marks, turn_cut,
turn_merged, turn_coalesced, speech_cancelled, run_aborted. Store mode=ro, ts-bounded.
Speaker labels are replaced by an anonymous per-run integer (0 = none) so 'same speaker'
can be compared off the box without any label leaving it."""
import sqlite3, json, sys, collections as C
db = sqlite3.connect('file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro', uri=True)
T0, T1 = sys.argv[1], sys.argv[2]
SPK = {}
def spk(v):
    if isinstance(v, dict): v = v.get("speaker") or v.get("majority")
    if not v: return 0
    return SPK.setdefault(str(v), len(SPK) + 1)
out = {k: [] for k in ("marks", "reply_runs", "cut", "merged", "coalesced", "cancelled", "aborted")}
reasons = C.Counter()
EV = {"turn_marks": "marks", "turn_cut": "cut", "turn_merged": "merged", "turn_coalesced": "coalesced",
      "speech_cancelled": "cancelled", "run_aborted": "aborted"}
KEEP = ("reason", "run_id", "session_id", "trigger", "via", "supersedes_run_id", "queued_run_id",
        "active_run_id", "was_speaking", "source", "barge_run_id")
TEXTY = {"partial", "text", "first_text", "second_text", "words", "transcript", "fragment", "joined", "speaker", "bound_name"}
for ev, key in EV.items():
    for rid, ts, src, j in db.execute("select id,ts,source,json from ledger where ts>=? and ts<? and json like ?",
                                      (T0, T1, '%"' + ev + '"%')):
        d = json.loads(j)
        if d.get("event") != ev: continue
        if key == "marks":
            if d.get("session_id") != "reachy": continue
            reasons[d.get("reason")] += 1
            if d.get("reason") != "final":
                if d.get("run_id"): out["reply_runs"].append([d.get("run_id"), d.get("reason"), ts])
                continue
            m = d.get("marks_ms") or {}
            out[key].append({"id": rid, "ts": ts, "anchor_ts": d.get("anchor_ts"), "anchor": d.get("anchor"),
                "run_id": d.get("run_id"), "became": d.get("became"), "became_why": d.get("became_why"),
                "started": d.get("turn_started_utc"), "sek": d.get("speech_end_key"),
                "pcm_s": d.get("pcm_seconds"), "sr": d.get("sample_rate"), "stt": d.get("stt_source"),
                "bound": d.get("second_pass_bound"), "pre_roll": d.get("second_pass_pre_roll_s"),
                "from_partial": d.get("from_partial"), "words": d.get("transcript_words"),
                "m": {k: v for k, v in m.items() if isinstance(v, (int, float))}, "socket": d.get("socket_id"),
                "spk": spk(d.get("speaker")),
                "clip_name": (d.get("clip_path") or "").rsplit("/", 1)[-1] or None})
        elif key == "cut":
            r = {k: v for k, v in d.items() if k not in TEXTY and (not isinstance(v, str) or k in KEEP)}
            r["ts"] = ts; out[key].append(r)
        else:
            r = {k: v for k, v in d.items() if k not in TEXTY and (not isinstance(v, str) or k in KEEP)}
            r["spk"] = spk(d.get("speaker")); r["ts"] = ts; r["src"] = src; out[key].append(r)
json.dump(out, open(sys.argv[3], "w"))
print({k: len(v) for k, v in out.items()}, "marks reasons", dict(reasons), "distinct speakers", len(SPK))
