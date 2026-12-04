# Appends per writer per hour (ledger, turns, runs, tool_calls; 7 days); the busiest hour's per-writer rate and its peak second.
import collections
c = connect()
g = guard(c)
since = c.execute("select strftime('%Y-%m-%dT%H:%M:%S','now','-7 days')").fetchone()[0]
srcs = [r[0] for r in c.execute("select distinct source from ledger indexed by ledger_source_ts")]
first = min(x for x in (c.execute("select min(id) from ledger where source=? and ts>=?", (s, since)).fetchone()[0] for s in srcs) if x is not None)
sql = "select substr(ts,1,13) h, writer, count(*) from ledger where id>=? group by h, writer"
rows, ms = limited(c, sql, (first,))
hours = collections.defaultdict(dict)
for h, w, n in rows: hours[h][w] = n
other = {}
for t in ["turns", "runs", "tool_calls"]:
    for h, w, n in c.execute(f"select substr(ts,1,13) h, writer, count(*) from {t} where ts>=? group by h, writer", (since,)):
        hours[h][f"{t}:{w}"] = n
tot = {h: sum(v.values()) for h, v in hours.items()}
busiest = max(tot, key=tot.get)
peak_sql = "select substr(ts,1,19) s, count(*) n from ledger where id>=? and ts>=? and ts<? group by s order by n desc limit 5"
lo = busiest + ":00:00"; hi = busiest + ":59:59.999"
r0 = c.execute("select min(id) from ledger where id>=? and ts>=?", (first, lo)).fetchone()[0]
peaks = c.execute(peak_sql, (r0, lo, hi + "Z")).fetchall()
per_day = collections.defaultdict(int)
for h, n in tot.items(): per_day[h[:10]] += n
print(json.dumps({"guard": g, "since": since, "sql": sql, "ms": round(ms), "busiest_hour": busiest, "busiest_total": tot[busiest],
  "busiest_by_writer": dict(sorted(hours[busiest].items(), key=lambda kv: -kv[1])), "busiest_peak_seconds": peaks,
  "per_day_all_tables": dict(sorted(per_day.items())), "hour_totals_top10": sorted(tot.items(), key=lambda kv: -kv[1])[:10]}))
