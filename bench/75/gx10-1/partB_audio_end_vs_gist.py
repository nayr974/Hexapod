import sqlite3, json, datetime as dt
DB="file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro"
db=sqlite3.connect(DB,uri=True)
def iso(s): return dt.datetime.strptime(s,"%Y-%m-%dT%H:%M:%S.%fZ").replace(tzinfo=dt.timezone.utc).timestamp()
cases=[("2026-09-14T02:59:18.461Z","ra86f3bcc073c"),("2026-09-14T06:40:04.670Z","r218f83b7e048"),
 ("2026-09-14T08:10:27.224Z","r27c6c19315ac"),("2026-09-14T15:46:25.239Z","r2744f071bde9"),
 ("2026-09-16T03:24:16.147Z","rf0747dfd2bf2"),("2026-09-18T20:02:06.703Z","r6a6fd78a0a0d"),
 ("2026-09-20T20:46:30.895Z","r1165ecb351a6"),("2026-09-21T22:11:26.056Z","rb56a15040c46")]
print(f"{'gist_start':26s} {'run':15s} {'reason':10s} {'t0_ts':26s} {'audio_end':26s} {'gist-t0':>9s} {'end-gist':>9s} {'clauses':>7s} {'driven':>6s} {'ledger.ts':26s}")
for s,run in cases:
    t=iso(s)
    got=False
    for ts,j in db.execute("""select ts,json from ledger where json_extract(json,'$.event')='tts_trace'
         and json_extract(json,'$.run_id')=? order by ts""",(run,)):
        d=json.loads(j); tot=d.get("totals") or {}
        t0=iso(d["t0_ts"]); end=tot.get("t_last_sent_ms") or tot.get("t_last_chunk_ms")
        ae=None if end is None else t0+end/1000.0
        print(f"{s:26s} {run:15s} {d.get('reason'):10s} {d['t0_ts']:26s} "
              f"{(dt.datetime.fromtimestamp(ae,dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%S.%f')[:-3]+'Z') if ae else 'n/a':26s} "
              f"{t-t0:9.3f} {(ae-t) if ae else float('nan'):9.3f} {tot.get('clauses'):7} {str(d.get('driven')):>6s} {ts:26s}")
        got=True
    if not got: print(f"{s:26s} {run:15s} NO tts_trace row")
