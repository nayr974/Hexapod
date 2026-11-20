# 565: event census by (source, event) for the three chosen local days, 2026-11-17T08:00Z..2026-11-20T00:40Z. Read-only, streamed.
import sqlite3, json, datetime, collections
con = sqlite3.connect("file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro", uri=True)
print("now", datetime.datetime.now(datetime.timezone.utc).isoformat())
A, B = "2026-11-17T08:00:00Z", "2026-11-20T00:40:00Z"
cnt = collections.Counter()
for src, ev in con.execute("select source, json_extract(json,'$.event') from ledger where id >= (select min(id) from ledger where ts >= ?) and ts < ?", (A, B)):
    cnt[(src, ev)] += 1
for (s, e), v in sorted(cnt.items(), key=lambda kv: (kv[0][0], str(kv[0][1]))):
    print(s, e, v)
