# 761: every unprompted line spoken (social.act with an origin, outcome spoken) since 12-01T11:27:00Z
# (ledger id >= 8062067), its spoken turn, his next voice/web turn on reachy, and own_line rows. Read-only.
import sqlite3, json, datetime as dt
c = sqlite3.connect("file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro", uri=True)
print("box now", c.execute("select strftime('%Y-%m-%dT%H:%M:%fZ','now')").fetchone()[0])
M = 8062067
def sh(ts, s):
    t = dt.datetime.strptime(ts[:19], "%Y-%m-%dT%H:%M:%S") + dt.timedelta(seconds=s)
    return t.strftime("%Y-%m-%dT%H:%M:%S")
own = {}
for i, ts, j in c.execute("select id, ts, json from ledger where id>=? and source='social' and json like '{\"event\": \"social.own_line.%'", (M,)):
    d = json.loads(j); own.setdefault(d.get("line_turn"), []).append((i, ts, d.get("event"), d.get("turn"), d.get("assent"), d.get("finding")))
for i, ts, j in c.execute("select id, ts, json from ledger where id>=? and source='social' and json like '{\"event\": \"social.act\"%'", (M,)):
    d = json.loads(j)
    if not d.get("origin") or d.get("outcome") != "spoken": continue
    a = c.execute("select id, ts, text from turns where session_id='reachy' and role='assistant' and speech_outcome='spoken' and ts >= ? and ts <= ? order by ts limit 1", (sh(ts, -20), sh(ts, 90))).fetchone()
    print("=" * 8, "act", i, ts, d["origin"], "| want:", (d.get("want") or "")[:200])
    if not a: print("   no spoken turn found"); continue
    print("   LINE turn", a[0], a[1], repr(a[2]))
    nx = c.execute("select id, ts, source, text from turns where session_id='reachy' and role='user' and source in ('voice','web') and id > ? order by id limit 2", (a[0],)).fetchall()
    for n in nx: print("   HIS NEXT", n[0], n[1], n[2], repr((n[3] or "")[:300]))
    rep = c.execute("select id, ts, text from turns where session_id='reachy' and role='assistant' and id > ? order by id limit 1", (nx[0][0] if nx else a[0],)).fetchone()
    if rep: print("   ROBOT AFTER", rep[0], rep[1], repr((rep[2] or "")[:200]))
    print("   own_line rows:", own.get(a[0]))
