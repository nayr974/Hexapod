# loop.reply_hold ledger rows (source 'scheduler', 7 days): count, ms, gc share, and those whose frame/stack names the store
import collections
c = connect()
g = guard(c)
sql = ("select ts, json from ledger where source='scheduler' and json_extract(json,'$.event')='loop.reply_hold' "
       "and id >= (select min(id) from ledger where source='scheduler' and ts >= strftime('%Y-%m-%dT%H:%M:%S','now','-7 days'))")
rows, ms = limited(c, sql)
pl = plan(c, sql)
day = collections.defaultdict(lambda: {"n": 0, "ms": 0, "gc_ms": 0, "store": 0, "store_ms": 0, "over_200": 0})
store = collections.defaultdict(list); frames = collections.Counter(); runs = set(); store_runs = set()
for ts, j in rows:
    r = json.loads(j); d = day[ts[:10]]; m = int(r.get("ms") or 0)
    d["n"] += 1; d["ms"] += m; d["gc_ms"] += int(r.get("gc_ms") or 0); d["over_200"] += m >= 200
    for rid in r.get("run_ids") or []: runs.add(rid)
    st = r.get("stack") or []
    sf = [x for x in st if x.startswith(("store.py", "read_ahead.py"))]
    frames[r.get("frame")] += 1
    if sf:
        d["store"] += 1; d["store_ms"] += m
        callers = [x for x in st if not x.startswith(("store.py", "read_ahead.py"))]
        store[(sf[-1] if st and st[-1].startswith("store") else sf[0], " <- ".join(callers[-2:][::-1]) if callers else "")].append(m)
        for rid in r.get("run_ids") or []: store_runs.add(rid)
def q(v, p):
    v = sorted(v); return v[min(len(v)-1, int(p*len(v)))]
print(json.dumps({"guard": g, "sql": sql, "plan": pl, "ms": round(ms), "rows": len(rows), "runs_with_hold": len(runs), "runs_with_store_hold": len(store_runs),
  "by_day": dict(sorted(day.items())), "top_frames": frames.most_common(12),
  "store": sorted([{"frame": k[0], "callers": k[1], "n": len(v), "median_ms": q(v,.5), "p90_ms": q(v,.9), "max_ms": max(v)} for k, v in store.items()], key=lambda x: -x["n"])[:25]}))
