# 761 / 718 (LIVE 2026-12-02T00:42:25Z): tool calls by name, rest calls, remember_fact a day, reply words before/after. Read-only.
import sqlite3, json, collections, statistics
c = sqlite3.connect("file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro", uri=True)
print("box now", c.execute("select strftime('%Y-%m-%dT%H:%M:%fZ','now')").fetchone()[0])
L = "2026-12-02T00:42:25Z"
Q1 = "select name, count(*) from tool_calls where ts >= '2026-11-29T00:42:25Z' group by name order by 2 desc"
print(Q1); print(c.execute(Q1).fetchall())
Q2 = "select id, ts, run_id, arguments, substr(result,1,300) from tool_calls where name like '%rest%' and ts >= '2026-11-29T00:00:00Z'"
print(Q2); [print(r) for r in c.execute(Q2)]
M0 = 7990000
Q3 = "ledger id >= 7990000, event remember_fact, by UTC day and session_id"
print(Q3)
cnt = collections.Counter(); firsts = []
for i, ts, j in c.execute("select id, ts, json from ledger where id>=? and source='memory' and json like '{\"event\": \"remember_fact\"%'", (M0,)):
    d = json.loads(j); cnt[(ts[:10], d.get("session_id"))] += 1
    if ts >= L and d.get("session_id") == "reachy" and len(firsts) < 3: firsts.append((i, ts, d.get("fact"), d.get("provenance"), d.get("standing"), d.get("run_id")))
print(c.execute("select min(ts) from ledger where id>=?", (M0,)).fetchone())
for k in sorted(cnt): print(k, cnt[k])
print("first remember_fact on reachy after 718:", firsts)
# reply words: assistant spoken turn on reachy whose previous reachy turn is his voice/web turn
Q4 = """select a.id, a.ts, a.text, u.source from turns a join turns u on u.id = (select max(id) from turns where session_id='reachy' and id < a.id)
where a.session_id='reachy' and a.role='assistant' and a.speech_outcome='spoken' and u.role='user' and u.source in ('voice','web')
and a.ts >= ? and a.ts < ?"""
print(Q4)
import re
for lo, hi in (("2026-11-29T00:42:25Z", L), (L, "2026-12-09T00:00:00Z")):
    w = [len(re.sub(r"\[[A-Z]+:[^\]]*\]", "", t or "").split()) for _, _, t, _ in c.execute(Q4, (lo, hi))]
    if w: print(lo, hi, "n", len(w), "median words", statistics.median(w), "mean", round(sum(w)/len(w), 1))
