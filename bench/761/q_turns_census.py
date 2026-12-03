# 761: turns census since 12-01T11:27:00Z, read-only; and agenda origins by event.
import sqlite3, json, collections
c = sqlite3.connect("file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro", uri=True)
print("box now", c.execute("select strftime('%Y-%m-%dT%H:%M:%fZ','now')").fetchone()[0])
Q = """select session_id, role, source, speech_outcome, count(*) from turns
where ts >= '2026-12-01T11:27:00Z' group by 1,2,3,4 order by 5 desc"""
print(Q)
for r in c.execute(Q): print(r)
M = 8062067
cnt = collections.Counter()
for (j,) in c.execute("select json from ledger where id>=? and source in ('social','appraiser') and json like '%\"event\": \"agenda.%'", (M,)):
    d = json.loads(j)
    cnt[(d.get("event"), d.get("origin"))] += 1
for k, n in sorted(cnt.items(), key=str): print(n, k)
