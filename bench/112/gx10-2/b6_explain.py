"""Task 112 B.6: can a series filter by EVENT before the cap, and what does it cost?

gx10-1 measured the shape (section 8g): the `gateway` source holds 416,077
`body.pose` rows against 10,237 `turn_marks` -- 94 percent of every scan is rows
no series uses -- and the whole store is 661,439 ledger rows / 518 MB.

So this builds a store of that SHAPE locally (gx10-2 has no brain store and must
never read the live one) and prints EXPLAIN QUERY PLAN for each candidate BESIDE
the current query's plan. The plan is the answer, not the argument: `ledger`
already carries `ledger_source_ts` on (source, ts), and a json predicate that
cannot use an index is a full scan wearing a filter.
"""
import os, pathlib, sqlite3, sys, tempfile, time

ROWS = 661_439
GATEWAY_POSE = 416_077
GATEWAY_MARKS = 10_237
SCAN = 8_000

SCHEMA = """
CREATE TABLE ledger (
    id     INTEGER PRIMARY KEY,
    ts     TEXT NOT NULL,
    writer TEXT NOT NULL,
    source TEXT NOT NULL,
    json   TEXT NOT NULL
);
CREATE INDEX ledger_source_ts ON ledger (source, ts);
"""


def build(path: str) -> None:
    db = sqlite3.connect(path)
    db.executescript(SCHEMA)
    other = ROWS - GATEWAY_POSE - GATEWAY_MARKS
    rows = []
    #: Interleaved in id order at the live ratio, so a backwards scan meets them
    #: in roughly the proportion the real table has. Not shuffled: the live table
    #: is append-ordered by time and that is what the planner walks.
    per_mark = max(1, GATEWAY_POSE // GATEWAY_MARKS)
    t0 = 1_788_000_000.0
    i = 0
    for n in range(GATEWAY_POSE + GATEWAY_MARKS):
        i += 1
        ts = time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(t0 + i * 0.2)) + ".000Z"
        if n % (per_mark + 1) == per_mark:
            rows.append((ts, "gateway_voice", "gateway",
                         '{"event":"turn_marks","anchor":"speech_end",'
                         '"chain":{"eos_to_first_heard_ms":2813.0}}'))
        else:
            rows.append((ts, "brain.body", "gateway",
                         '{"event":"body.pose","yaw_deg":1.5,"moving":true}'))
    #: The rest on `perception`, which is the live store's other big source and
    #: the one every production ledger reader queries (`mind/people.py`,
    #: `mind/episodic.py`). It was `mood` in a first draft, and the dry run's
    #: production-reader plan then read 0 rows -- a plan over an empty result,
    #: which is no measurement at all.
    for n in range(other):
        i += 1
        ts = time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(t0 + i * 0.2)) + ".000Z"
        rows.append((ts, "perception", "perception",
                     '{"event":"sev_call","ms":3170}' if n % 4 else
                     '{"event":"gist_call","ms":812}'))
    db.executemany("INSERT INTO ledger (ts, writer, source, json) VALUES (?,?,?,?)", rows)
    db.commit()
    db.execute("ANALYZE")
    db.commit()
    db.close()


def plan(db, label, sql, params):
    print(f"\n--- {label}")
    print(f"    {sql}")
    for row in db.execute("EXPLAIN QUERY PLAN " + sql, params):
        print(f"      {row[-1]}")
    t0 = time.perf_counter()
    n = len(db.execute(sql, params).fetchall())
    ms = (time.perf_counter() - t0) * 1000.0
    print(f"    -> {n} rows in {ms:.1f} ms")
    return n, ms


def main() -> int:
    d = tempfile.mkdtemp(prefix="b6-")
    path = os.path.join(d, "live-shaped.db")
    print(f"building {ROWS:,} ledger rows at the measured ratio "
          f"({GATEWAY_POSE:,} body.pose : {GATEWAY_MARKS:,} turn_marks) ...")
    t0 = time.perf_counter()
    build(path)
    size = pathlib.Path(path).stat().st_size
    print(f"built in {time.perf_counter() - t0:.1f} s, {size / 1e6:.0f} MB")

    db = sqlite3.connect(path)
    print(f"\n{'=' * 70}\nTHE CURRENT QUERY (the cap counts every gateway row)")
    plan(db, "today: source only",
         "SELECT id, ts, json FROM ledger WHERE source = ? ORDER BY id DESC LIMIT ?",
         ("gateway", SCAN + 1))

    print(f"\n{'=' * 70}\nCANDIDATE A: a json-path predicate, NO new index")
    plan(db, "A: json_extract in WHERE",
         "SELECT id, ts, json FROM ledger WHERE source = ? "
         "AND json_extract(json, '$.event') = ? ORDER BY id DESC LIMIT ?",
         ("gateway", "turn_marks", SCAN + 1))

    print(f"\n{'=' * 70}\nCANDIDATE B: the same predicate WITH an expression index")
    db.execute("CREATE INDEX ledger_source_event_id ON ledger "
               "(source, json_extract(json, '$.event'), id DESC)")
    db.execute("ANALYZE")
    after = pathlib.Path(path).stat().st_size
    print(f"    index built; file {size / 1e6:.0f} -> {after / 1e6:.0f} MB "
          f"(+{(after - size) / 1e6:.0f} MB)")
    plan(db, "B: json_extract in WHERE, expression index present",
         "SELECT id, ts, json FROM ledger WHERE source = ? "
         "AND json_extract(json, '$.event') = ? ORDER BY id DESC LIMIT ?",
         ("gateway", "turn_marks", SCAN + 1))

    print(f"\n{'=' * 70}\nAND THE CONTROL: does the index leave today's query alone?")
    plan(db, "today's query, index present",
         "SELECT id, ts, json FROM ledger WHERE source = ? ORDER BY id DESC LIMIT ?",
         ("gateway", SCAN + 1))
    db.close()
    for f in pathlib.Path(d).iterdir():
        f.unlink()
    os.rmdir(d)
    return 0


if __name__ == "__main__":
    sys.exit(main())
