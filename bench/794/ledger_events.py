# ledger rows and payload bytes per (source, event) over the last 7 days (rowid range from the (source, ts) index)
c = connect()
g = guard(c)
since = c.execute("select strftime('%Y-%m-%dT%H:%M:%S', 'now', '-7 days')").fetchone()[0]
srcs = [r[0] for r in c.execute("select distinct source from ledger indexed by ledger_source_ts")]
first = min(x for x in (c.execute("select min(id) from ledger where source=? and ts>=?", (s, since)).fetchone()[0] for s in srcs) if x is not None)
sql = ("select source, json_extract(json,'$.event') ev, count(*), sum(length(cast(json as blob))) from ledger "
       "where id>=? group by source, ev")
rows, ms = limited(c, sql, (first,))
print(json.dumps({"guard": g, "since": since, "first_id": first, "sql": sql, "ms": round(ms), "rows": rows}))
