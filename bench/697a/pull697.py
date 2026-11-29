"""BRIEF 697 A: the read-only pull the replay reads (gx10-1's store, mode=ro,
indexed reads only). Usage:
ssh ryan@192.168.88.1 'timeout 120 python3 -' < pull697.py > pull697.json.gz"""
import gzip
import json
import sqlite3
import sys

c = sqlite3.connect("file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro", uri=True)
W0 = "2026-11-15T02:46:00"
out = {}


def rng(lo, hi):
    return {k: {"json": json.loads(j), "ts": ts, "updated_at": u}
            for k, j, ts, u in c.execute(
                "select key,json,ts,updated_at from state where key>=? and key<?", (lo, hi))}


out["curiosity"] = rng("curiosity.", "curiosity/")
out["pages"] = rng("mind.page.", "mind.page/")
out["single"] = {k: v for k, v in rng("mind.", "mind/").items()
                 if k in ("mind.goals", "mind.agenda", "mind.people")}
out["lookup"] = [{"id": i, "ts": ts, "j": json.loads(j)} for i, ts, j in c.execute(
    "select id,ts,json from ledger where source='becoming' and "
    "json_extract(json,'$.event')='goals.lookup' and ts>=?", (W0,))]
sys.stdout.buffer.write(gzip.compress(json.dumps(out).encode()))
