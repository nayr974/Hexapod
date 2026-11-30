import sqlite3,json
c=sqlite3.connect("file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro", uri=True)
for r in c.execute("select id,ts,session_id,role,source,speech_outcome,run_id,substr(text,1,300) from turns where ts between '2026-11-30T19:30' and '2026-11-30T20:08' and source is not 'overheard' order by ts"):
    print(r)
print('---47402')
for r in c.execute("select id,ts,session_id,role,source,substr(text,1,400) from turns where id between 47395 and 47410"): print(r)
print('---ledger inner_life 20:00-20:08')
for r in c.execute("select id,ts,source,json from ledger where source='route' and ts between '2026-11-30T20:00' and '2026-11-30T20:08' and json_extract(json,'$.event')='mind.inner_life'"):
    print(r[0],r[1],r[3][:1500])
