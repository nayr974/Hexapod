# 761: assorted bounded reads (733 phrase, 738 cites, 730 refs, 734 pages, 725 closes). Read-only.
import sqlite3, json
c = sqlite3.connect("file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro", uri=True)
print("box now", c.execute("select strftime('%Y-%m-%dT%H:%M:%fZ','now')").fetchone()[0])
M = 8062067
def q(sql, args=()):
    print("--", sql, args); return c.execute(sql, args).fetchall()
for r in q("select id, ts, source, role, speech_outcome, text from turns where session_id='reachy' and ts>='2026-12-01T11:27:00Z' and (text like '%light spire%' or text like '%lay the spire%' or text like '%Spire%')"): print("  ", r[:5], repr((r[5] or '')[:220]))
for r in q("select id, ts, json from ledger where id>=8341992 and source='memory' and json like '{\"event\": \"note_curiosity\"%' and json like '%\"cites\"%'"): print("  ", r[0], r[1], r[2][:900])
for ref in ("ed10f85f385c9a91", "cb478ec744bc7e6f"):
    for r in q("select id, ts, json from ledger where id>=8234220 and source in ('social','appraiser') and json like ?", ("%" + ref + "%",)): print("  ", r[0], r[1], r[2][:300])
for r in q("select id, ts, json from ledger where id>=8312528 and source='becoming' and json like '{\"event\": \"page.filed\"%' limit 2"): print("  ", r[0], r[1], r[2][:600])
for r in q("select id, ts, json from ledger where id>=8312528 and source in ('becoming','people') and (json like '%\"started\"%' or json like '%mint%' or json like '{\"event\": \"named\"%') limit 10"): print("  ", r[0], r[1], r[2][:500])
n = q("select count(*) from ledger where id>=8234220 and source='route' and (json like '{\"event\": \"inner_life.resolved\"%' or json like '{\"event\": \"inner_life.detailed\"%') and json like '%http%'")
print("   resolved/detailed carrying http since FOUND:", n)
for r in q("select id, ts, json from ledger where id>=? and source='memory' and json like '{\"event\": \"curiosity.answered\"%' limit 2", (M,)): print("  ", r[0], r[1], r[2][:700])
cur = c.execute("select json from state where key='mind.curiosity'").fetchone()[0]
i = cur.find("boom"); print("   mind.curiosity around 'boom':", cur[max(0, i-1500):i+300] if i >= 0 else None)
