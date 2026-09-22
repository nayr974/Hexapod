"""Read-only three-clause gate. No inference, state writes, or robot requests."""
import datetime
import json
import re
import sqlite3
import urllib.request
from pathlib import Path

SERVE = '2026-09-21T19:24:20.363257851Z'
DB = 'file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro'
CURRENT = '''WITH latest AS (SELECT run_id,max(id) AS id FROM runs GROUP BY run_id)
SELECT r.id,r.state FROM runs r JOIN latest l ON r.id=l.id
WHERE r.state IN ('PENDING','STREAMING')'''
ERRORS = "SELECT error FROM runs WHERE state='ERROR' AND ts>=?"

def engine_error(error):
    return bool(error and not error.startswith('AmbientAborted') and re.search(
        r'TierUnavailable|ConnectError|ConnectTimeout|RemoteProtocolError|ConnectionError|HTTP[^\n]{0,25}\b5\d\d\b|\b5\d\d (?:Server|Internal|Bad|Service|Gateway)', error))

def check():
    with sqlite3.connect(DB, uri=True, timeout=1) as db:
        current = db.execute(CURRENT).fetchall()
        errors = sum(engine_error(row[0]) for row in db.execute(ERRORS, (SERVE,)))
        latest_id = db.execute('SELECT coalesce(max(id),0) FROM runs').fetchone()[0]
    with urllib.request.urlopen('http://127.0.0.1:18300/v1/models', timeout=2) as r:
        status, models = r.status, json.load(r)
    return dict(at=datetime.datetime.now(datetime.UTC).isoformat(), current_count=len(current),
                engine_errors_since_serve=errors, models_status=status, models=models,
                latest_run_row=latest_id, serve=SERVE, current_query=CURRENT,
                errors_query=ERRORS, errors_parameters=[SERVE],
                passed=not current and not errors and status == 200)

def controls():
    # A historical PENDING followed by FINAL must open; a current PENDING closes.
    with sqlite3.connect(':memory:') as db:
        db.execute('CREATE TABLE runs(id integer,run_id text,state text)')
        db.executemany('INSERT INTO runs VALUES(?,?,?)', [(1,'a','PENDING'),(2,'a','FINAL')])
        assert not db.execute(CURRENT).fetchall()
        db.execute("INSERT INTO runs VALUES(3,'b','PENDING')")
        assert len(db.execute(CURRENT).fetchall()) == 1
    assert engine_error('TierUnavailable: tier a dropped the connection')
    assert engine_error('HTTP 503 Service Unavailable')
    assert not engine_error('AmbientAborted tier a aborted_for_voice')
    assert not engine_error(None)

if __name__ == '__main__':
    controls()
    result=check()
    result['controls']='passed'
    Path(__file__).with_name('A3-gate-initial.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(result,indent=2))
