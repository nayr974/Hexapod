import sqlite3, os, json
from datetime import datetime, timezone
DB=os.path.expanduser("~/.local/share/hexapod/hexapod.db")
c=sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
def ep(s): return datetime.strptime(s,"%Y-%m-%dT%H:%M:%S.%fZ").replace(tzinfo=timezone.utc).timestamp()
print("=== A: instrument birth of first_heard (whole store) ===")
print(c.execute("""SELECT MIN(ts), COUNT(*) FROM ledger WHERE source='gateway'
 AND json_extract(json,'$.event')='turn_marks'
 AND json_extract(json,'$.chain.first_audio_to_first_heard_ms') IS NOT NULL""").fetchone())
print(" all turn_marks rows:", c.execute("""SELECT MIN(ts),COUNT(*) FROM ledger WHERE source='gateway'
 AND json_extract(json,'$.event')='turn_marks'""").fetchone())
print()
print("=== B: the 6 wakes with no opener - does a person.enter with that pid exist at all? ===")
for wid in (50177,69084,350884,419109,486573,596812):
    key=c.execute("SELECT json_extract(json,'$.key') FROM ledger WHERE id=?",(wid,)).fetchone()[0]
    anc=c.execute("""SELECT id,ts,json_extract(json,'$.pid') FROM ledger WHERE source='perception'
      AND json_extract(json,'$.event')='person.identity_resolved' AND json_extract(json,'$.key')=?
      AND id<? ORDER BY id DESC LIMIT 1""",(key,wid)).fetchone()
    pid=anc[2]
    n=c.execute("""SELECT COUNT(*) FROM ledger WHERE source='perception'
      AND json_extract(json,'$.pid')=? AND json_extract(json,'$.event') IN ('person.enter','person.reappear')""",(pid,)).fetchone()[0]
    reh=c.execute("""SELECT COUNT(*) FROM ledger WHERE source='perception'
      AND json_extract(json,'$.event')='objects.rehydrated' AND id<? AND id>?""",(wid,wid-3000)).fetchone()[0]
    print(f"  wake {wid}: enters/reappears ever for this pid = {n}; objects.rehydrated in the 3000 ids before = {reh}")
print()
print("=== C: the 2 spoke=1 runs with no turn_marks but a FINAL run ===")
for run in ('rd8a6fa671368','r72cae98d6845'):
    print(" ",run, c.execute("SELECT session_id, role, speech_outcome, spoken_ms, chunks FROM turns WHERE run_id=?",(run,)).fetchall())
print()
print("=== D: the 2 undelivered wakes on 2026-09-13 ===")
for wid in (46130,46389):
    ts=c.execute("SELECT ts FROM ledger WHERE id=?",(wid,)).fetchone()[0]
    prev=c.execute("""SELECT id,ts FROM ledger WHERE source='perception'
      AND json_extract(json,'$.event')='wake_delivered' AND id<? ORDER BY id DESC LIMIT 1""",(wid,)).fetchone()
    nxt=c.execute("""SELECT id,ts,json_extract(json,'$.wake_id') FROM ledger WHERE source='perception'
      AND json_extract(json,'$.event')='wake_delivered' AND id>? ORDER BY id LIMIT 1""",(wid,)).fetchone()
    print(f"  wake {wid} at {ts}: prev wake_delivered {prev}, next {nxt}")
print("  brain_started rows on 09-13:", c.execute("""SELECT COUNT(*) FROM ledger WHERE source='gateway'
  AND json_extract(json,'$.event')='brain_started' AND ts LIKE '2026-09-13%'""").fetchone()[0])
print("  mind.presence_wakes state:", c.execute("SELECT key, updated_at FROM state WHERE key='mind.presence_wakes'").fetchall())
