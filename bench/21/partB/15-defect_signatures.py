"""Task 21 B.6: the three defect signatures, read-only against the live store.

Signature 2 (no `cut` on a reply whose `tts_trace` reason is `audio_end`) and
signature 3 (no NULL rows) are decided here; signature 1 (a reply that drained
past the next ack marks its own turn) is decided by `11-attribution.py` beside
the brain log's driven-socket attach lines, and that part of
`65-defect-signatures-rerun.txt` was appended by hand from those two sources.

    uv run python bench/21/partB/15-defect_signatures.py
"""
import json, pathlib, sqlite3
STORE = pathlib.Path.home() / ".local/share/hexapod/hexapod.db"
SINCE, UNTIL = "2026-09-07T15:33:24", "2026-09-07T15:42:00"
con = sqlite3.connect(f"file:{STORE}?mode=ro", uri=True)
con.row_factory = sqlite3.Row
turns = [dict(r) for r in con.execute(
    "select id, ts, run_id, speech_outcome, spoken_ms, chunks from turns "
    "where session_id='reachy' and role='assistant' and ts>=? and ts<? order by id",
    (SINCE, UNTIL))]
trace = {}
for ts, j in con.execute(
        "select ts, json from ledger where source='gateway' and "
        "json_extract(json,'$.event')='tts_trace' and ts>=? and ts<? order by id",
        (SINCE, UNTIL)):
    d = json.loads(j); trace.setdefault(d.get("run_id"), []).append(d)
con.close()
print("# task 21 B.6: the three defect signatures checked directly (store mode=ro)")
print(f"# window {SINCE}Z .. {UNTIL}Z, session reachy, {len(turns)} assistant turn(s)")
print()
print("## signature 2 -- no `cut` on a reply whose tts_trace reason is audio_end")
bad = []
for t in turns:
    tr = (trace.get(t["run_id"]) or [{}])[-1]
    if tr.get("reason") == "audio_end" and t["speech_outcome"] == "cut":
        bad.append(t["run_id"])
reasons = {}
for t in turns:
    r = (trace.get(t["run_id"]) or [{}])[-1].get("reason")
    reasons[r] = reasons.get(r, 0) + 1
print("tts_trace reasons over the run: " + ", ".join(f"{k} {v}" for k, v in sorted(reasons.items(), key=lambda kv: str(kv[0]))))
print("rows marked `cut`: %d" % sum(1 for t in turns if t["speech_outcome"] == "cut"))
print("VERDICT: " + ("PASS -- no `cut` on any audio_end reply" if not bad else "FAIL: " + ", ".join(bad)))
print()
print("## signature 3 -- no NULL rows")
nulls = [t for t in turns if t["speech_outcome"] is None]
print("NULL `speech_outcome` rows: %d of %d" % (len(nulls), len(turns)))
for t in nulls:
    print("  turn %d  %s  run %s" % (t["id"], str(t["ts"])[11:23], t["run_id"]))
print("VERDICT: " + ("PASS" if not nulls else "FAIL -- %d NULL row(s)" % len(nulls)))
