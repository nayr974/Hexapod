import sqlite3, json, datetime as dt
DB="file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro"
db=sqlite3.connect(DB,uri=True)
def iso(s): return dt.datetime.strptime(s,"%Y-%m-%dT%H:%M:%S.%fZ").replace(tzinfo=dt.timezone.utc).timestamp()
cases=[("2026-09-14T02:59:18.461Z","ra86f3bcc073c"),("2026-09-14T06:40:04.670Z","r218f83b7e048"),
 ("2026-09-14T08:10:27.224Z","r27c6c19315ac"),("2026-09-14T15:46:25.239Z","r2744f071bde9"),
 ("2026-09-16T03:24:16.147Z","rf0747dfd2bf2"),("2026-09-18T20:02:06.703Z","r6a6fd78a0a0d"),
 ("2026-09-20T20:46:30.895Z","r1165ecb351a6"),("2026-09-21T22:11:26.056Z","rb56a15040c46")]
print(f"{'run':15s} {'FINAL':14s} {'audio.start(est)':17s} {'gist_start':14s} {'start-FINAL':>12s} {'gist-FINAL':>11s} {'audio_started_before_FINAL':>27s}")
for s,run in cases:
    fin=db.execute("select ts from runs where run_id=? and state in ('FINAL','ABORTED','ERROR','SILENT') order by id limit 1",(run,)).fetchone()[0]
    j=db.execute("""select json from ledger where json_extract(json,'$.event')='tts_trace'
        and json_extract(json,'$.run_id')=? order by ts limit 1""",(run,)).fetchone()[0]
    d=json.loads(j); t0=iso(d["t0_ts"])
    c0=next(c for c in d["clauses"] if c["index"]==0)
    first_chunk=t0+c0["t_first_chunk_ms"]/1000.0
    f=iso(fin); g=iso(s)
    print(f"{run:15s} {fin[11:23]:14s} "
          f"{dt.datetime.fromtimestamp(first_chunk,dt.timezone.utc).strftime('%H:%M:%S.%f')[:-3]:17s} "
          f"{s[11:23]:14s} {first_chunk-f:+12.3f} {g-f:+11.3f} {str(first_chunk<f):>27s}")
