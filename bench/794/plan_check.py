# Plan check on an EMPTY in-memory copy of the ledger/turns definitions (no rows, no stats, as live): does a
# proposed index take the reads that sort today? Run anywhere: python3 plan_check.py
import sqlite3
c = sqlite3.connect(":memory:")
c.executescript("""
CREATE TABLE ledger (id INTEGER PRIMARY KEY, ts TEXT NOT NULL, writer TEXT NOT NULL, source TEXT NOT NULL, json TEXT NOT NULL);
CREATE INDEX ledger_source_ts ON ledger (source, ts);
CREATE INDEX ledger_source_event_id ON ledger (source, json_extract(json, '$.event'), id DESC);
CREATE TABLE turns (id INTEGER PRIMARY KEY, ts TEXT NOT NULL, session_id TEXT NOT NULL, turn_seq INTEGER, role TEXT, source TEXT, text TEXT);
CREATE INDEX turns_session_seq ON turns (session_id, turn_seq);
CREATE INDEX turns_ts ON turns (ts);
""")
Q = [("ledger", "SELECT * FROM ledger WHERE source=? AND id>? ORDER BY id ASC LIMIT 50", ("perception", 1)),
     ("ledger", "SELECT * FROM ledger WHERE source=? ORDER BY id DESC LIMIT 40", ("social",)),
     ("turns", "SELECT * FROM turns WHERE session_id=? AND id<? ORDER BY id DESC LIMIT 6", ("reachy", 9)),
     ("turns", "SELECT * FROM turns WHERE session_id=? ORDER BY id DESC LIMIT 400", ("reachy",))]
def show(tag):
    print("--", tag)
    for _, sql, p in Q:
        print("  ", sql[:70], "=>", [r[3] for r in c.execute("EXPLAIN QUERY PLAN " + sql, p)])
show("as live")
c.executescript("CREATE INDEX ledger_source_id ON ledger (source, id); CREATE INDEX turns_session_id ON turns (session_id, id);")
show("with ledger(source, id) and turns(session_id, id)")
