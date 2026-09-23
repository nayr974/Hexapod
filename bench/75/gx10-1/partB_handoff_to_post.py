import sqlite3, json, datetime as dt
DB="file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro"
db=sqlite3.connect(DB,uri=True)
def iso(s): return dt.datetime.strptime(s,"%Y-%m-%dT%H:%M:%S.%fZ").replace(tzinfo=dt.timezone.utc).timestamp()
cases=["2026-09-14T02:59:18.461Z","2026-09-14T06:40:04.670Z","2026-09-14T08:10:27.224Z",
 "2026-09-14T15:46:25.239Z","2026-09-16T03:24:16.147Z","2026-09-18T20:02:06.703Z",
 "2026-09-20T20:46:30.895Z","2026-09-21T22:11:26.056Z"]
print(f"{'started_at':26s} {'json.ts (handoff)':26s} {'started-handoff s':>18s}")
for s in cases:
    for (j,) in db.execute("""select json from ledger where writer='perception.gist'
        and json_extract(json,'$.started_at')=?""",(s,)):
        d=json.loads(j)
        print(f"{d['started_at']:26s} {d['ts']:26s} {iso(d['started_at'])-iso(d['ts']):18.3f}")
# and the whole population: distribution of started_at - ts
gaps=[]
for (j,) in db.execute("""select json from ledger where writer='perception.gist'
      and json_extract(json,'$.event')='gist_call'"""):
    d=json.loads(j)
    if d.get("ts") and d.get("started_at"): gaps.append(iso(d["started_at"])-iso(d["ts"]))
gaps.sort()
import statistics as st
print(f"\nALL {len(gaps)} gist_call rows: started_at - handoff_ts  p50 {st.median(gaps):.3f}s "
      f"p95 {gaps[int(.95*len(gaps))]:.3f}s max {gaps[-1]:.3f}s  >1s: {sum(1 for g in gaps if g>1)}")
