"""BRIEF 720's bench dump, run ON gx10-1 read-only (`ssh ryan@192.168.88.1 'timeout 120
python3 -' < tests/bench720/dump.py`): every spoken reply on `reachy` since T0 with what
its prompt was shown that 720 changes -- the turn_request's noticed line (and its thought
row's stamp and cites), the emitted scene events of the 180 s before it, his turn, and the
eight rows before it -- plus the gists of perception.log. A harness, not a test."""
import datetime as dt
import gzip
import json
import os
import sqlite3

T0 = "2026-11-18T03:40"
c = sqlite3.connect("file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro", uri=True)
def ep(t): return dt.datetime.fromisoformat(t.replace("Z", "+00:00")).timestamp()
turns = list(c.execute("select id,ts,role,source,run_id,speech_outcome,text from turns "
                       "where session_id='reachy' and ts>=? order by id", (T0,)))
lo = c.execute("select min(id) from ledger where id>6500000 and ts>=?", (T0,)).fetchone()[0]
reqs = {}
for i, _ts, js in c.execute("select id,ts,json from ledger where source='gateway' and "
                           "json_extract(json,'$.event')='turn_request' and id>=?", (lo,)):
    d = json.loads(js)
    if d.get("session_id") == "reachy" and d.get("request_index") == 1:
        reqs[d.get("run_id")] = {"id": i, "noticed": d.get("noticed"), "room": d.get("room_block")}
sev = []
for i, _ts, js in c.execute("select id,ts,json from ledger where source='perception' and "
                           "json_extract(json,'$.event')='sev_event' and id>=?", (lo,)):
    d = json.loads(js)
    if d.get("emitted"):
        keys = ("event", "ts", "text", "doing", "salience", "novelty", "vl_score",
                "emitted", "confirmed")
        sev.append({"id": i, "json": {k: d.get(k) for k in keys}})
gists = []
d0 = os.path.expanduser("~/.local/state/hexapod/log/")
for f in tuple(f"perception.log.{n}.gz" for n in range(13, 1, -1)) + (
        "perception.log.1", "perception.log"):
    op = gzip.open if f.endswith(".gz") else open
    with op(d0 + f, "rt", errors="replace") as h:
        for line in h:
            if "perception.gist: {" in line:
                try:
                    j = json.loads(line[line.index("{"):])
                except Exception:
                    continue
                if j.get("text"):
                    gists.append([j.get("ts"), j["text"]])
items = []
for k, (tid, ts, role, _src, run, out, text) in enumerate(turns):
    if role != "assistant" or out != "spoken" or not run or run not in reqs:
        continue
    req = reqs[run]
    n = req.get("noticed") or None
    if n and n.get("ledger_id"):
        r = c.execute("select ts,json from ledger where id=?", (n["ledger_id"],)).fetchone()
        if r:
            tj = json.loads(r[1])
            n = {**n, "thought_ts": r[0], "cites": tj.get("cites")}
    t = ep(ts)
    near = [e for e in sev if 0 <= t - ep(e["json"]["ts"]) <= 200]
    gist = [g for g in gists if 0 <= t - ep(g[0]) <= 180][-1:] or [None]
    hist = [{"role": r[2], "source": r[3], "text": (r[6] or "")[:700]}
            for r in turns[max(0, k - 9):k]]
    his = next((h for h in reversed(hist) if h["role"] == "user"), None)
    items.append({"turn": tid, "ts": ts, "run": run, "reply": text, "noticed": n,
                  "room": req.get("room"), "events": near, "gist": gist[0],
                  "his": his, "history": hist})
print(json.dumps({"read_at": c.execute("select strftime('%Y-%m-%dT%H:%M:%fZ','now')").fetchone()[0],
                  "since": T0, "items": items}))
