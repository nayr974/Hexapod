"""Brief 496: the recall FTS legs and the moment's recent-act read, timed READ-ONLY.

Run on gx10-1 against the live store, opened `mode=ro` (one connection,
sequential statements, nothing written):

    scp bench/496/ledger_fts_bench.py ryan@192.168.88.1:/tmp/b496.py
    ssh ryan@192.168.88.1 'python3 /tmp/b496.py'
    ssh ryan@192.168.88.1 'python3 /tmp/b496.py --census'   # (with the 0024 .sql
                                                            #  scp'd beside it pre-landing)

It takes the 20 most recent of Ryan's turns (`source IN ('voice','web')`,
`role='user'`, the live session, >= 24 chars), builds each one's FTS query
exactly as `recall._match_query` does, and times, per query:

* `before`  -- the `_ledger_fts_leg` statement as `Store.query` built it
               before 496 (MATCH + `source IN (...)` + ORDER BY rank LIMIT 2);
* `after`   -- the statement 496's leg issues, when the store has it
               (`ledger_recall_fts`, migration 0024); skipped otherwise;
* `turns`   -- the `_turns_fts_leg` statement, for scale;
* matches   -- how many ledger rows the MATCH alone finds.

Then the moment's `_recent_act_term` read (source='social' ORDER BY id DESC
LIMIT 40), five times. Prints EXPLAIN QUERY PLAN for each statement first.

`--census` instead counts the ledger by source, the four recall sources by
event, and the rows and json bytes 0024's index would hold (what its fill
reads), each with its time. About 12 s of index scans on the live store.
"""

import os
import re
import sqlite3
import statistics
import sys
import time

DB = os.path.expanduser("~/.local/share/hexapod/hexapod.db")
LEDGER_SOURCES = ("perception", "integration", "scheduler", "memory")
N = 20


def match_query(text):
    words = [w for w in re.findall(r"[A-Za-z0-9_]+", text) if len(w) > 2]
    if not words:
        words = re.findall(r"[A-Za-z0-9_]+", text)
    return " OR ".join(f'"{w}"' for w in words[:32]) or '""'


def timed(conn, sql, params):
    t0 = time.perf_counter()
    rows = conn.execute(sql, params).fetchall()
    return (time.perf_counter() - t0) * 1e3, rows


def plan(conn, label, sql, params):
    print(f"-- plan {label}")
    for r in conn.execute("EXPLAIN QUERY PLAN " + sql, params).fetchall():
        print("   ", tuple(r))


def summary(label, ms):
    if not ms:
        return
    print(f"{label:>8}: n={len(ms)} p50={statistics.median(ms):.1f} ms "
          f"max={max(ms):.1f} ms min={min(ms):.1f} ms")


NEVER_SQL = "SELECT event FROM ledger_recall_never"


def census(conn):
    t0 = time.perf_counter()
    for r in conn.execute("SELECT source, count(*) FROM ledger GROUP BY source ORDER BY 2 DESC"):
        print("source", tuple(r))
    print(f"by source {(time.perf_counter() - t0) * 1e3:.0f} ms")
    marks = ",".join("?" * len(LEDGER_SOURCES))
    t0 = time.perf_counter()
    for r in conn.execute(
            "SELECT source, json_extract(json, '$.event'), count(*) FROM ledger "
            f"WHERE source IN ({marks}) GROUP BY 1, 2 ORDER BY 3 DESC", LEDGER_SOURCES):
        print("event", tuple(r))
    print(f"by event {(time.perf_counter() - t0) * 1e3:.0f} ms")
    names = {r[0] for r in conn.execute("SELECT name FROM sqlite_master")}
    if "ledger_recall_never" in names:
        never = [r[0] for r in conn.execute(NEVER_SQL)]
    else:
        #: Before the landing: the list from migration 0024's file, beside
        #: this script (scp it to /tmp too) or in the tree it sits in.
        here = os.path.dirname(os.path.abspath(__file__))
        name = "0024_ledger_recall_fts.sql"
        for path in (os.path.join(here, name), os.path.join(
                here, "..", "..", "brain", "src", "brain", "store", "migrations", name)):
            if os.path.exists(path):
                text = open(path, encoding="utf-8").read()
                body = text.split("INSERT INTO ledger_recall_never (event) VALUES", 1)[1]
                body = re.sub(r"--[^\n]*", "", body.split(";", 1)[0])
                never = re.findall(r"\('([^']+)'\)", body)
                break
        else:
            print("no ledger_recall_never and no", name, "beside this script")
            return
    print("never-wanted kinds", len(never))
    t0 = time.perf_counter()
    row = conn.execute(
        "SELECT count(*), sum(length(json)) FROM ledger "
        f"WHERE source IN ({marks}) AND COALESCE(json_extract(json, '$.event'), '') "
        f"NOT IN ({','.join('?' * len(never))})", (*LEDGER_SOURCES, *never)).fetchone()
    print(f"0024 rows {row[0]} json bytes {row[1]} "
          f"read {(time.perf_counter() - t0) * 1e3:.0f} ms")


def main():
    conn = sqlite3.connect("file:" + DB + "?mode=ro", uri=True)
    conn.execute("PRAGMA query_only = ON")
    print("python", sys.version.split()[0], "sqlite", sqlite3.sqlite_version)
    print("db bytes", os.path.getsize(DB), "wal bytes",
          os.path.getsize(DB + "-wal") if os.path.exists(DB + "-wal") else 0)
    print("utc", time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))
    if "--census" in sys.argv:
        census(conn)
        conn.close()
        return
    print("ledger max id", conn.execute("SELECT max(id) FROM ledger").fetchone()[0])
    names = {r[0] for r in conn.execute("SELECT name FROM sqlite_master")}
    print("sqlite_stat1", "sqlite_stat1" in names,
          "ledger_recall_fts", "ledger_recall_fts" in names)
    print("schema_version", conn.execute(
        "SELECT json FROM state WHERE key='schema_version'").fetchone())
    #: The live session is the one his latest voice/web turn carries ("reachy");
    #: `state.session_id` is the day boundary's id, not the conversation's.
    sid = conn.execute("SELECT session_id FROM turns WHERE source IN ('voice','web') "
                       "ORDER BY id DESC LIMIT 1").fetchone()
    sid = sid[0] if sid else "reachy"
    texts = [r[0] for r in conn.execute(
        "SELECT text FROM turns WHERE session_id = ? AND role = 'user' "
        "AND source IN ('voice','web') ORDER BY id DESC LIMIT 200", (sid,))
        if r[0] and len(r[0].strip()) >= 24][:N]
    print("session", sid, "texts", len(texts))
    marks = ",".join("?" * len(LEDGER_SOURCES))
    before = ('SELECT rowid AS "id", "json", "source", "rank" FROM "ledger_fts" '
              f'WHERE "ledger_fts" MATCH ? AND "source" IN ({marks}) '
              'ORDER BY "rank" ASC LIMIT ?')
    after = ('SELECT rowid AS "id", "json", "source", "rank" FROM "ledger_recall_fts" '
             'WHERE "ledger_recall_fts" MATCH ? ORDER BY "rank" ASC LIMIT ?')
    turns = ('SELECT rowid AS "id", "text", "rank" FROM "turns_fts" '
             'WHERE "turns_fts" MATCH ? ORDER BY "rank" ASC LIMIT ?')
    count = 'SELECT count(*) FROM "ledger_fts" WHERE "ledger_fts" MATCH ?'
    have_after = "ledger_recall_fts" in names
    q0 = match_query(texts[0]) if texts else '"hello"'
    plan(conn, "before", before, (q0, *LEDGER_SOURCES, 2))
    if have_after:
        plan(conn, "after", after, (q0, 2))
    plan(conn, "turns", turns, (q0, 2))
    act = 'SELECT * FROM "ledger" WHERE "source" = ? ORDER BY "id" DESC LIMIT ?'
    plan(conn, "recent_act", act, ("social", 40))
    res = {"before": [], "after": [], "turns": []}
    for i, text in enumerate(texts):
        q = match_query(text)
        ms_b, rows_b = timed(conn, before, (q, *LEDGER_SOURCES, 2))
        res["before"].append(ms_b)
        line = f"q{i:02d} words={q.count(' OR ') + 1} before={ms_b:.1f}ms ids={[r[0] for r in rows_b]}"
        if have_after:
            ms_a, rows_a = timed(conn, after, (q, 2))
            res["after"].append(ms_a)
            line += f" after={ms_a:.1f}ms ids={[r[0] for r in rows_a]}"
        ms_t, _ = timed(conn, turns, (q, 2))
        res["turns"].append(ms_t)
        n = conn.execute(count, (q,)).fetchone()[0]
        print(line + f" turns={ms_t:.1f}ms matches={n}")
    for k, v in res.items():
        summary(k, v)
    act_ms = [timed(conn, act, ("social", 40))[0] for _ in range(5)]
    summary("act", act_ms)
    conn.close()


if __name__ == "__main__":
    main()
