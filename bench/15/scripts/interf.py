"""bench/15/scripts/interf.py -- task 15's interference gate.

    uv run python bench/15/scripts/interf.py

Prints CLEAR if the last run on session `reachy` is older than 90 s and the
brain's /health answers, WAIT otherwise. Task 15's transfers were gated on this
so they never fired while another agent was mid-arm. Read-only: the store is
opened `mode=ro` through a URI and nothing is written.
"""
import sqlite3, os, time, sys, urllib.request, json
p = os.path.expanduser('~/.local/share/hexapod/hexapod.db')
c = sqlite3.connect('file:'+p+'?mode=ro', uri=True)
cols = [r[1] for r in c.execute('pragma table_info(runs)')]
tcol = 'started_at' if 'started_at' in cols else ('created_at' if 'created_at' in cols else cols[1])
rows = list(c.execute(f"select session_id, {tcol} from runs order by rowid desc limit 3"))
now = time.time()
print("runs cols:", cols)
print("last 3 runs:", rows)
recent = False
for sid, t in rows:
    if sid != 'reachy':
        continue
    try:
        ts = float(t)
    except (TypeError, ValueError):
        import datetime
        ts = datetime.datetime.fromisoformat(str(t).replace('Z','+00:00')).timestamp()
    age = now - ts
    print(f"  session={sid} age={age:.1f}s")
    if age < 90:
        recent = True
    break
try:
    t0 = time.perf_counter()
    with urllib.request.urlopen('http://127.0.0.1:18792/health', timeout=5) as r:
        body = r.read(200)
    print(f"/health {r.status} in {(time.perf_counter()-t0)*1000:.0f} ms")
    healthy = r.status == 200
except Exception as e:
    print("/health FAILED:", e); healthy = False
print("CLEAR" if (not recent and healthy) else "WAIT")
