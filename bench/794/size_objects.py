# usage: python -I - [names...]; with no names, lists every btree's name in sqlite_master
c = connect()
g = guard(c)
names = sys.argv[1:]
if not names:
    print(json.dumps([r[0] for r in c.execute("select name from sqlite_master where rootpage>0 order by name")]))
    raise SystemExit(0)
out = {"guard": g, "objects": []}
for n in names:
    rows, ms = limited(c, "select name, sum(pgsize), sum(ncell), sum(payload), count(*) from dbstat where name=? and aggregate=1", (n,))
    r = rows[0]
    out["objects"].append({"name": n, "bytes": r[1], "cells": r[2], "payload": r[3], "ms": round(ms)})
print(json.dumps(out))
