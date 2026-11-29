"""BRIEF 694 (3): what moving the judgement's re-issue from clause 0's first
byte to its last chunk costs, on the 12 yielded late_context rows (reachy,
11-28 22:08Z on). usage: python3 fold.py dump.json mg.json runs.json"""
import json, sys, statistics as st, datetime as dt
d = json.load(open(sys.argv[1])); mg = json.load(open(sys.argv[2])); runs = json.load(open(sys.argv[3]))
P = lambda s: dt.datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp()
tr = {x["j"]["run_id"]: x["j"] for x in d["tts_trace"]}
calls = {}
for r in mg:
    j = json.loads(r["j"]) if isinstance(r["j"], str) else r["j"]
    calls.setdefault(j["tags"].get("for_run"), []).append((P(j["ts"]), j.get("total_ms"), j.get("error")))
L = [x["j"] for x in d["late_context"] if x["j"]["session_id"] == "reachy" and x["j"]["reissued"]]
shift = []; rows = []
for l in L:
    t = tr.get(l["run_id"]); c0 = t["clauses"][0] if t else None
    if not c0:
        print(l["run_id"], "no trace"); continue
    t0 = P(t["t0_ts"])
    fb = t0 + c0["t_engine_first_byte_ms"] / 1000; last = t0 + c0["t_last_chunk_ms"] / 1000
    final = P([s for s in runs[l["run_id"]] if s[1] == "FINAL"][0][0])
    cs = sorted(calls.get(l["run_id"], []))
    ok = [c for c in cs if not c[2]]
    dur = ok[-1][1] / 1000 if ok else None
    land_old = fb + dur if dur else None; land_new = last + dur if dur else None
    shift.append((last - fb) * 1000)
    rows.append((l["run_id"], round((last - fb) * 1000), None if dur is None else round(dur * 1000),
                 None if land_old is None else round((land_old - final) * 1000),
                 None if land_new is None else round((land_new - final) * 1000), l["folds"]))
print("run, c0 first byte->last chunk ms, reissued call ms, lands vs reply FINAL old ms, new ms, folds")
for r in rows: print(r)
print("n", len(shift), "shift median", round(st.median(shift)), "min", round(min(shift)), "max", round(max(shift)))
print("in time (before FINAL) old", sum(1 for r in rows if r[3] is not None and r[3] < 0),
      "new", sum(1 for r in rows if r[4] is not None and r[4] < 0), "of", sum(1 for r in rows if r[3] is not None))
