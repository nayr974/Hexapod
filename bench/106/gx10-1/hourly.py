import sqlite3, collections
from datetime import datetime, timezone
DB="file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro"
db=sqlite3.connect(DB,uri=True)
T0,T1="2026-09-24T08:25:33","2026-09-25T06:06:00"
K=["described","events","emitted","filtered_non_event","filtered_camera_narration","filtered_static_onset","fires_motion","fires_lowmotion","skipped_speech","skipped_inflight","sev_held","sev_aborted","calls_failed","clips_dropped"]
sel=",".join(f"json_extract(json,'$.stage_counters.sev.{k}')" for k in K)
rows=[dict(zip(["ts"]+K,r)) for r in db.execute(
 f"""select ts,{sel} from ledger where writer='perception.tick'
   and json_extract(json,'$.event')='tick_summary' and ts>=? and ts<? order by ts""",(T0,T1))]
def T(s):
    for f in ("%Y-%m-%dT%H:%M:%S.%fZ","%Y-%m-%dT%H:%M:%SZ"):
        try: return datetime.strptime(s,f).replace(tzinfo=timezone.utc).timestamp()
        except ValueError: pass
H=collections.defaultdict(lambda: collections.Counter())
COV=collections.Counter()
for a,b in zip(rows,rows[1:]):
    if b["described"]<a["described"]: continue
    h=a["ts"][:13]
    for k in K: H[h][k]+=b[k]-a[k]
    COV[h]+=T(b["ts"])-T(a["ts"])
print(f"{'hour (UTC)':16} {'cov_s':>6} {'desc':>5} {'/h':>7} {'ev':>4} {'nonev':>6} {'nonev%':>7} {'emit':>5} {'held':>5} {'abort':>6} {'skipSp':>7}")
tot=collections.Counter(); cov=0
for h in sorted(H):
    c=H[h]; s=COV[h]; cov+=s
    for k in K: tot[k]+=c[k]
    print(f"{h:16} {s:6.0f} {c['described']:5d} {c['described']/max(1,s)*3600:7.1f} {c['events']:4d} {c['filtered_non_event']:6d} "
          f"{100*c['filtered_non_event']/max(1,c['described']):6.1f}% {c['emitted']:5d} {c['sev_held']:5d} {c['sev_aborted']:6d} {c['skipped_speech']:7d}")
print(f"{'TOTAL':16} {cov:6.0f} {tot['described']:5d} {tot['described']/cov*3600:7.1f} {tot['events']:4d} {tot['filtered_non_event']:6d} "
      f"{100*tot['filtered_non_event']/tot['described']:6.1f}% {tot['emitted']:5d} {tot['sev_held']:5d} {tot['sev_aborted']:6d} {tot['skipped_speech']:7d}")
print(f"\ncoverage {cov/3600:.3f} h of the {(T(T1+'Z')-T(T0+'Z'))/3600:.3f} h span")
