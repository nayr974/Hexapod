import json, sqlite3, sys, time, os
sys.path.insert(0, "/home/ryan/Repos/Hexapod/brain/src")
from brain.context.assembly import LiveBlockSource
from brain.context.blocks import render_now, render_tail, TailBlock, fit_tail

DB = "file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro"

class RO:
    def __init__(self): self.c = sqlite3.connect(DB, uri=True)
    def get(self, table, key):
        r = self.c.execute(f"select json from {table} where key=?", (key,)).fetchone()
        return None if r is None else {"json": json.loads(r[0]) if r[0] else None}
    def query(self, table, where=None, order=None, limit=None):
        w = ""; args = []
        if where:
            w = " where " + " and ".join(f"{k}=?" for k in where); args = list(where.values())
        o = f" order by {order}" if order else ""
        l = f" limit {int(limit)}" if limit else ""
        cur = self.c.execute(f"select * from {table}{w}{o}{l}", args)
        cols = [d[0] for d in cur.description]
        out = []
        for row in cur.fetchall():
            d = dict(zip(cols, row))
            if isinstance(d.get("json"), str):
                try: d["json"] = json.loads(d["json"])
                except Exception: pass
            out.append(d)
        return out

live = LiveBlockSource(RO())
now = time.time()
blocks = {"now": render_now(now), "room": live.room(now), "self": live.self_block(now)}
blocks["user_warm"] = "Say ok."
print(json.dumps({"t": now, **blocks}))
