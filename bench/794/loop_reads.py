# EVERY STORE READ STILL MADE ON THE EVENT LOOP, by its caller: (a) loop-watch lines in brain.log* whose sampled
# stack names the store (7 days), (b) read-ahead "on the loop" warnings (7 days), (c) loop.reply_hold rows whose
# stack names the store, with the run's speaker, and 793's read/read_site/read_ms where present (since 7e876709).
# Key = the first two frames outside store.py / read_ahead.py / read_clock.py / mind common.py's read wrappers.
import gzip, re, os, collections
D = "/home/ryan/.local/state/hexapod/log"
STORE = ("store.py", "read_ahead.py", "read_clock.py", "migrate.py")
def kind_of(frames):
    for f in frames:
        m = re.match(r"(?:store|read_ahead|migrate)\.py:\d+ (\w+)", f)
        if m and m.group(1) not in ("reading", "__enter__", "_fire_view_hooks"): return m.group(1).lstrip("_")
    return "?"
def key_of(frames):
    out = [f for f in frames if not f.startswith(STORE) and not re.match(r"common\.py:\d+ (read_state|write_state)", f)]
    return kind_of(frames) + " | " + " <- ".join(out[:2])
c = connect(); g = guard(c)
cut = c.execute("select strftime('%Y-%m-%d %H:%M:%S','now','-7 days')").fetchone()[0]
boot = "2026-12-04 22:34:43"
pat = re.compile(r"^(\S+ \S+),\d+ \w+ brain\.loop_watch: loop watch: the event loop was held (\d+) ms \(task [^)]*\) in (.*?); stack: (.*?)(?:; a gen \d garbage collection held (\d+) ms of it)?(?: \((\d+) more since the last line\))?$")
ra = re.compile(r"^(\S+ \S+),\d+ \w+ brain\.store\.read_ahead: read-ahead: (\w+ \w+) on the loop (inside|outside) serving\(\)[^;]*; (?:[^;]*; )?stack: (.*)$")
A = collections.defaultdict(list); Ab = collections.Counter(); B = collections.Counter(); Bb = collections.Counter(); Bwhat = {}
for f in ["brain.log", "brain.log.1"] + [f"brain.log.{i}.gz" for i in range(2, 9)]:
    p = os.path.join(D, f)
    if not os.path.exists(p): continue
    with (gzip.open if f.endswith(".gz") else open)(p, "rt", errors="replace") as fh:
        for line in fh:
            if "loop watch: the event loop was held" in line:
                m = pat.match(line.rstrip("\n"))
                if not m or m.group(1) < cut: continue
                fr = m.group(4).split(" <- ")
                if not any(x.startswith(STORE) for x in fr): continue
                k = key_of(fr); A[k].append(int(m.group(2)))
                if m.group(1) >= boot: Ab[k] += 1
            elif "on the loop" in line and "read_ahead" in line:
                m = ra.match(line.rstrip("\n"))
                if not m or m.group(1) < cut: continue
                k = key_of(m.group(4).split(" <- ")); B[k] += 1; Bwhat[k] = m.group(2) + " / " + m.group(3)
                if m.group(1) >= boot: Bb[k] += 1
sql = ("select json from ledger where source='scheduler' and json_extract(json,'$.event')='loop.reply_hold' "
       "and id >= (select min(id) from ledger where source='scheduler' and ts >= strftime('%Y-%m-%dT%H:%M:%S','now','-7 days'))")
rows, ms = limited(c, sql)
his_runs = {r[0] for r in c.execute("select run_id from turns where session_id='reachy' and role='user' and source in ('voice','web') "
                                    "and ts >= strftime('%Y-%m-%dT%H:%M:%S','now','-7 days') and run_id is not null")}
C = collections.defaultdict(list); Cruns = collections.defaultdict(set); Cread = collections.defaultdict(list)
for (j,) in rows:
    r = json.loads(j); st = list(r.get("stack") or [])
    if r.get("read_site"):
        k = r["read_site"]; Cread[k].append(r.get("read_ms"))
    if not any(x.startswith(STORE) for x in st): continue
    k = key_of(st[::-1] if st and not st[0].startswith(STORE) else st)
    C[k].append(int(r.get("ms") or 0))
    for rid in r.get("run_ids") or []:
        if rid in his_runs: Cruns[k].add(rid)
def q(v, p):
    v = sorted(x for x in v if x is not None); return v[min(len(v)-1, int(p*len(v)))] if v else None
keys = set(A) | set(B) | set(C)
out = []
for k in keys:
    out.append({"site": k, "log_holds_7d": len(A[k]), "log_med_ms": q(A[k], .5), "log_max_ms": max(A[k]) if A[k] else None,
                "log_since_793": Ab[k], "read_ahead_on_loop_7d": B[k], "read_ahead_kind": Bwhat.get(k), "read_ahead_since_793": Bb[k],
                "reply_holds_7d": len(C[k]), "reply_med_ms": q(C[k], .5), "reply_max_ms": max(C[k]) if C[k] else None,
                "his_runs_7d": len(Cruns[k])})
out.sort(key=lambda r: -(r["log_holds_7d"] + r["reply_holds_7d"] + r["read_ahead_on_loop_7d"]))
print(json.dumps({"guard": g, "his_runs_7d": len(his_runs), "reply_hold_rows": len(rows),
                  "read_site_rows": {k: [len(v), q(v, .5), max(x for x in v if x is not None) if any(x is not None for x in v) else None] for k, v in Cread.items()},
                  "sites": out}))
