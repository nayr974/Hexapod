"""883 (3), run ON gx10-1 from ssh stdin, store mode=ro: the gateway's turn_marks row
for every kept clip whose name is on stdin's first line (JSON list of basenames).
Prints one JSON object: basename -> the row's second-pass fields and both texts.
Usage: ssh ryan@192.168.88.1 'python3 -I -' < (this file + names, see read_capped.py)"""
import json, sqlite3, sys
names = set(json.loads(NAMES))  # noqa: F821 - prepended by read_capped.py
c = sqlite3.connect("file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro", uri=True)
out = {}
for ts, js in c.execute("select ts, json from ledger where source='gateway' and "
                        "json_extract(json,'$.event')='turn_marks' and ts>='2026-12-06T02:00'"):
    j = json.loads(js)
    p = (j.get("clip_path") or "").rsplit("/", 1)[-1]
    if p in names:
        out[p] = {k: j.get(k) for k in (
            "stt_source", "second_pass_bound", "second_pass_vad_peak", "second_pass_clip_s",
            "second_pass_lead_s", "second_pass_truncated", "second_pass_model", "second_pass_rule",
            "first_text", "second_text", "reason")} | {"ts": ts}
json.dump(out, sys.stdout)
