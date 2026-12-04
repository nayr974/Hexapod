# Aggregates of brain.log* "loop watch: the event loop was held" and "read-ahead:" lines, last 7 days.
# Output: per day counts; holds whose sampled stack names store.py, grouped by the store frame and the first caller frame.
import gzip, re, os, collections, json, datetime as dt
D = "/home/ryan/.local/state/hexapod/log"
cut = (dt.datetime.now(dt.timezone.utc).replace(tzinfo=None) - dt.timedelta(days=7)).strftime("%Y-%m-%d %H:%M:%S")
files = ["brain.log", "brain.log.1"] + [f"brain.log.{i}.gz" for i in range(2, 9)]
pat = re.compile(r"^(\S+ \S+),\d+ (\w+) brain\.loop_watch: loop watch: the event loop was held (\d+) ms \(task ([^)]*)\) in (.*?); stack: (.*?)(?:; a gen (\d) garbage collection held (\d+) ms of it)?(?: \((\d+) more since the last line\))?$")
ra = re.compile(r"^(\S+ \S+),\d+ \w+ brain\.store\.read_ahead: read-ahead: (.*?)(?:; stack: (.*))?$")
holds = []; ra_rows = collections.Counter(); ra_day = collections.Counter(); locked = 0
for f in files:
    p = os.path.join(D, f)
    if not os.path.exists(p): continue
    op = gzip.open if f.endswith(".gz") else open
    with op(p, "rt", errors="replace") as fh:
        for line in fh:
            if "database is locked" in line: locked += 1
            if "loop watch: the event loop was held" in line:
                m = pat.match(line.rstrip("\n"))
                if m and m.group(1) >= cut:
                    holds.append(m.groups())
            elif "brain.store.read_ahead: read-ahead:" in line:
                m = ra.match(line.rstrip("\n"))
                if m and m.group(1) >= cut:
                    what = re.sub(r"\d+", "N", m.group(2))[:90]
                    first = (m.group(3) or "").split(" <- ")[:3]
                    ra_rows[(what, " <- ".join(first))] += 1
                    ra_day[m.group(1)[:10]] += 1
by_day = collections.defaultdict(lambda: [0, 0, 0])
store = collections.defaultdict(list)
for ts, lvl, ms, task, callee, stack, gcg, gcms, more in holds:
    ms = int(ms); d = ts[:10]
    by_day[d][0] += 1; by_day[d][1] += int(more or 0)
    fr = stack.split(" <- ")
    sf = [x for x in fr if x.startswith(("store.py", "read_ahead.py"))]
    if sf:
        by_day[d][2] += 1
        callers = [x for x in fr if not x.startswith(("store.py", "read_ahead.py"))][:2]
        store[(sf[0], " <- ".join(callers))].append(ms)
def q(v, p):
    v = sorted(v); return v[min(len(v) - 1, int(p * len(v)))]
out = {"cut": cut, "database_is_locked_lines": locked, "lines_total": len(holds),
       "by_day_lines_suppressed_storeframe": dict(sorted(by_day.items())),
       "store_holds": sorted([{"frame": k[0], "callers": k[1], "n": len(v), "median_ms": q(v, .5), "max_ms": max(v), "sum_ms": sum(v)} for k, v in store.items()], key=lambda r: -r["sum_ms"]),
       "all_holds_ms": {"n": len(holds), "median": q([int(h[2]) for h in holds], .5) if holds else None, "p90": q([int(h[2]) for h in holds], .9) if holds else None, "max": max([int(h[2]) for h in holds]) if holds else None,
                        "with_gc_line": sum(1 for h in holds if h[7])},
       "gc_by_day": {d: {"n": sum(1 for h in holds if h[0][:10]==d), "ms": sum(int(h[2]) for h in holds if h[0][:10]==d), "gc_ms": sum(int(h[7] or 0) for h in holds if h[0][:10]==d), "gc_half": sum(1 for h in holds if h[0][:10]==d and int(h[7] or 0)*2>=int(h[2]))} for d in sorted(by_day)},
       "top_callees": [{"callee": k, "n": n} for k, n in collections.Counter(h[4] for h in holds).most_common(15)],
       "read_ahead_by_day": dict(sorted(ra_day.items())),
       "read_ahead_top": [{"what": k[0], "stack3": k[1], "n": n} for k, n in ra_rows.most_common(25)]}
print(json.dumps(out))
