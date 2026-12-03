# 761 / 726: the note_curiosity row behind the 20:06Z boom-mic line, read-only (ledger id >= 8062067).
import sqlite3
c = sqlite3.connect("file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro", uri=True)
print("box now", c.execute("select strftime('%Y-%m-%dT%H:%M:%fZ','now')").fetchone()[0])
for r in c.execute("select id, ts, json from ledger where id>=8062067 and source='memory' and json like '%is-the-boom-mic-giving-you-trouble-agai-8f76aabd%' order by id limit 3"): print(r[0], r[1], r[2][:1200])
