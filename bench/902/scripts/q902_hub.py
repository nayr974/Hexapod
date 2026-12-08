"""902 part 4: gateway first token -> first_delta, per run. Numeric fields and opening CLASSES only
(the reply text is classified in-process and never written). Store mode=ro, ts-bounded."""
import sqlite3, json, sys, re
db = sqlite3.connect('file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro', uri=True)
T0, T1, OUT = sys.argv[1], sys.argv[2], sys.argv[3]
out = {"marks": {}, "gw": [], "asked": [], "spec": {}, "dp": {}, "open": {}, "turns_cols": None}
for ts, j in db.execute("select ts,json from ledger where source='gateway' and writer='brain.gateway_voice' and ts>=? and ts<? and json like '%\"turn_marks\"%'", (T0, T1)):
    d = json.loads(j)
    if d.get("event") != "turn_marks" or d.get("session_id") != "reachy" or not d.get("run_id"): continue
    m = d.get("marks_ms") or {}
    if m.get("first_delta") is None: continue
    out["marks"][d["run_id"]] = {"ts": ts, "anchor_ts": d.get("anchor_ts"), "m": {k: v for k, v in m.items() if isinstance(v, (int, float))}}
runs = set(out["marks"])
for ts, j in db.execute("select ts,json from ledger where source='model_gateway' and ts>=? and ts<?", (T0, T1)):
    d = json.loads(j)
    if isinstance(d, str): d = json.loads(d)
    t = d.get("tags") or {}
    if t.get("run_id") not in runs: continue
    out["gw"].append({"ts": ts, "run": t.get("run_id"), "tier": d.get("tier"), "ttft": d.get("ttft_ms"), "tot": d.get("total_ms"),
                      "err": d.get("error"), "cons": t.get("consumer"), "o": d.get("completion_tokens"), "ab_by": d.get("aborted_by"),
                      "rs": d.get("reasoning_tokens")})
for ts, w, j in db.execute("select ts,writer,json from ledger where source='gateway' and ts>=? and ts<? and (json like '%\"asked_again\"%' or json like '%\"commit_to_submit\"%' or json like '%\"decode_pacing\"%')", (T0, T1)):
    d = json.loads(j); ev = d.get("event"); r = d.get("run_id")
    if r not in runs: continue
    if ev == "asked_again":
        out["asked"].append({"ts": ts, "run": r, "outcome": d.get("outcome"), "check_ms": d.get("check_ms"),
                             **{k: v for k, v in d.items() if k.endswith("_ms") and isinstance(v, (int, float))}})
    elif ev == "commit_to_submit":
        s = d.get("speculation")
        out["spec"][r] = {k: v for k, v in s.items() if isinstance(v, (int, float, bool)) or (isinstance(v, str) and len(v) <= 24)} if isinstance(s, dict) else s
    elif ev == "decode_pacing":
        out["dp"][r] = {k: d.get(k) for k in ("mode", "requests", "one_request", "first_clause_cut_ms", "completion_tokens")}
cols = [r[1] for r in db.execute("pragma table_info(turns)")]; out["turns_cols"] = cols
def classify(txt):
    s = txt.lstrip()
    c = {"empty": not s}
    if s:
        c["lead_tag"] = s[0] in "<[*("
        c["say_prefix"] = s[:4].upper() == "SAY:"
        c["label_colon"] = bool(re.match(r"^[A-Za-z_][\w ]{0,20}:", s)) and not c["say_prefix"]
        first = re.split(r"(?<=[.!?])\s", re.sub(r"<[^>]*>|\[[^\]]*\]", "", s).strip(), maxsplit=1)[0]
        c["opens_question"] = first.rstrip().endswith("?")
        c["first_sentence_chars"] = len(first)
    return c
if "run_id" in cols and "role" in cols:
    tc = "text" if "text" in cols else ("content" if "content" in cols else None)
    tsc = "ts" if "ts" in cols else None
    if tc:
        q = f"select run_id,{tc} from turns where role='assistant'" + (f" and {tsc}>=? and {tsc}<?" if tsc else "")
        for r, txt in db.execute(q, (T0, T1) if tsc else ()):
            if r in runs and r not in out["open"]: out["open"][r] = classify(txt or "")
json.dump(out, open(OUT, "w"))
print({k: (len(v) if hasattr(v, "__len__") else v) for k, v in out.items() if k != "turns_cols"}, out["turns_cols"])
