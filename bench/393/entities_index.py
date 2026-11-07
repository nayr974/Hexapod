import sqlite3, time, os
src = os.path.expanduser("~/.local/share/hexapod/hexapod.db")
m = sqlite3.connect(":memory:")
m.execute(f"ATTACH DATABASE 'file:{src}?mode=ro' AS live")
sql = m.execute("select sql from live.sqlite_master where name='entities'").fetchone()[0]
m.execute(sql.replace('"entities"', "entities", 1))
m.execute("INSERT INTO main.entities SELECT * FROM live.entities")
m.execute("CREATE INDEX entities_kind ON entities (kind)")
print("rows", m.execute("select count(*) from main.entities").fetchone())
Q = "SELECT * FROM main.entities WHERE kind = ? ORDER BY last_seen DESC LIMIT ?"
def t(label):
    for kind, lim in (("person", 12), ("object", 64)):
        plan = m.execute("EXPLAIN QUERY PLAN " + Q, (kind, lim)).fetchall()
        t0 = time.perf_counter()
        for _ in range(5): m.execute(Q, (kind, lim)).fetchall()
        print(label, kind, f"{(time.perf_counter()-t0)/5*1000:.2f} ms", [p[3] for p in plan])
t("before")
t0 = time.perf_counter(); m.execute("CREATE INDEX entities_kind_last_seen ON entities (kind, last_seen)"); print(f"create index {1000*(time.perf_counter()-t0):.0f} ms")
t("after")
print("null last_seen", m.execute("select kind, count(*) from main.entities where last_seen is null group by 1").fetchall())
