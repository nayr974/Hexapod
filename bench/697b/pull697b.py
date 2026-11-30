"""BRIEF 697 B: the read-only pull the B replays read (gx10-1's store,
mode=ro, indexed reads only: ledger by (source, ts), ledger and turns by id,
state by key). Usage:
ssh ryan@192.168.88.1 'timeout 120 python3 -' < pull697b.py > pull697b.json.gz"""
import gzip
import json
import sqlite3
import sys

c = sqlite3.connect("file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro", uri=True)
A, B = "2026-11-25T12:00:00", "2026-11-28T12:00:00"
LOOK = "2026-11-20T00:00:00"   # five days of lived beats before the first pass
out = {}


def ledger(source, lo, hi):
    return [{"id": i, "ts": ts, "source": source, "json": json.loads(j)}
            for i, ts, j in c.execute("select id,ts,json from ledger where source=? and ts>=? "
                                      "and ts<? order by id", (source, lo, hi))]


keep = ("event", "moment", "text", "beat", "source", "at")
out["memory"] = [{**r, "json": {k: r["json"].get(k) for k in keep if k in r["json"]}}
                 for r in ledger("memory", LOOK, B)]
out["passes"] = [r for s in ("loom", "reverie", "preoccupation") for r in ledger(s, A, B)
                 if r["json"].get("event") == "reflective_pass"]
out["turns"] = [dict(zip(("id", "ts", "session_id", "role", "source", "text", "superseded_by"), r))
                for r in c.execute("select id,ts,session_id,role,source,text,superseded_by from turns "
                                   "where session_id='reachy' and ts>=? and ts<? order by id",
                                   ("2026-11-22T00:00:00", B))]
thoughts = [r for r in ledger("appraiser", "2026-11-25T00:00:00", B)
            if r["json"].get("event") == "subconscious.thought"]
out["thoughts"] = thoughts
cited = set()
for r in thoughts:
    for ci in (r["json"].get("cites") or []):
        if ci.get("table") == "ledger":
            cited.add(int(ci["id"]))
out["cited"] = {}
for i in sorted(cited):
    row = c.execute("select id,ts,source,json from ledger where id=?", (i,)).fetchone()
    if row:
        out["cited"][str(i)] = {"id": row[0], "ts": row[1], "source": row[2],
                                "json": json.loads(row[3])}
out["state"] = {k: json.loads(j) for k, j in c.execute(
    "select key,json from state where key>=? and key<?", ("curiosity.", "curiosity/"))}
for k in ("mind.goals", "mind.intentions"):
    r = c.execute("select json from state where key=?", (k,)).fetchone()
    out["state"][k] = json.loads(r[0]) if r else None
sys.stdout.buffer.write(gzip.compress(json.dumps(out).encode()))
