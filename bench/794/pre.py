# preamble sent ahead of each bench/794 script over ssh stdin (run on gx10-1 by the live venv's python -I -)
import json, sqlite3, sys, time, statistics, datetime as dt
DB = "file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro"
QUIET_S = 600
LAST_TURN_SQL = ("select max(ts), (julianday('now')-julianday(max(ts)))*86400 from turns "
                 "where session_id='reachy' and role='user' and source in ('voice','web')")
STMT_LIMIT_S = 100.0

def connect(vec=False):
    c = sqlite3.connect(DB, uri=True, isolation_level=None)
    c.execute("PRAGMA busy_timeout = 5000")
    c.execute("PRAGMA query_only = ON")
    if vec:
        import sqlite_vec
        c.enable_load_extension(True); sqlite_vec.load(c); c.enable_load_extension(False)
    return c

class Refused(SystemExit):
    pass

def guard(c):
    ts, age = c.execute(LAST_TURN_SQL).fetchone()
    now = c.execute("select strftime('%Y-%m-%dT%H:%M:%fZ','now')").fetchone()[0]
    if age is None or age < QUIET_S:
        print(json.dumps({"refused": True, "last_turn": ts, "age_s": age, "now": now}))
        raise Refused(3)
    return {"last_turn": ts, "age_s": round(age, 1), "now": now}

def limited(c, sql, params=(), limit=STMT_LIMIT_S):
    deadline = time.monotonic() + limit
    c.set_progress_handler(lambda: 1 if time.monotonic() > deadline else 0, 10000)
    try:
        t0 = time.perf_counter()
        rows = c.execute(sql, params).fetchall()
        return rows, (time.perf_counter() - t0) * 1000.0
    finally:
        c.set_progress_handler(None, 0)

def plan(c, sql, params=()):
    return [r[3] for r in c.execute("EXPLAIN QUERY PLAN " + sql, params).fetchall()]
