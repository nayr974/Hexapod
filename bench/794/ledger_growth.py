# ledger rows and payload bytes per source (all time) and per source per day for the last 30 days;
# plus row counts per plain table. Payload bytes = sum(length(CAST(json AS BLOB))), the row's own text, not page overhead.
c = connect()
g = guard(c)
out = {"guard": g}
sql_all = "select source, count(*), sum(length(cast(json as blob))), min(ts), max(ts) from ledger group by source"
rows, ms = limited(c, sql_all)
out["per_source"] = {"sql": sql_all, "ms": round(ms), "rows": rows}
since = c.execute("select strftime('%Y-%m-%dT00:00:00', 'now', '-30 days')").fetchone()[0]
srcs = [r[0] for r in rows]
# first id on/after the boundary: min over sources of the (source, ts) index's first id
ids = []
for s in srcs:
    r = c.execute("select min(id) from ledger where source=? and ts>=?", (s, since)).fetchone()[0]
    if r is not None: ids.append(r)
first = min(ids)
sql_day = ("select source, substr(ts,1,10) d, count(*), sum(length(cast(json as blob))) from ledger "
           "where id>=? group by source, d")
rows, ms = limited(c, sql_day, (first,))
out["per_day"] = {"sql": sql_day, "since": since, "first_id": first, "ms": round(ms), "rows": rows}
counts = {}
for t in ["turns","runs","tool_calls","state","entities","jobs","knobs","face_prototypes","speaker_bindings","schema_migrations","ledger_recall_never"]:
    counts[t] = c.execute(f"select count(*) from {t}").fetchone()[0]
out["table_rows"] = counts
out["max_id"] = c.execute("select max(id) from ledger").fetchone()[0]
print(json.dumps(out))
