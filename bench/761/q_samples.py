# 761: one sample (the first since 12-01T11:27:00Z) of each event of interest, read-only.
import sqlite3, json
c = sqlite3.connect("file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro", uri=True)
M = 8062067  # min ledger id at 2026-12-01T11:27:00Z (q_census.py)
EV = ["agenda.created","agenda.raised","agenda.told","social.act","social.outcome","agenda.answered","agenda.source_closed",
"curiosity.finding","feed_item","feed_story","mind.inner_life.held","subconscious.paused","mind.inner_life.mull","belief.held",
"belief.broken","page.repair_734","social.own_line.taken_up","asked_again","body.rest","remember_fact","speech.refused_directive",
"ask_worth.joined","agenda.taken_up","agenda.expired","social.l4","social.question_left","social.own_line.repair_738","reflective_pass",
"inner_life.resolved","inner_life.detailed","mind.inner_life","agenda.reopened","agenda.not_his","told_fact"]
seen = {}
for i, ts, src, j in c.execute("select id, ts, source, json from ledger where id>=?", (M,)):
    if len(seen) == len(EV): break
    try: d = json.loads(j)
    except Exception: continue
    if not isinstance(d, dict): continue
    e = d.get("event")
    if e in EV and e not in seen:
        seen[e] = (i, ts, src, j[:900])
for e in EV:
    print("==", e, seen.get(e))
