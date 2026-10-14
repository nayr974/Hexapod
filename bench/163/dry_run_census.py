#!/usr/bin/env python3
"""Drive every statement in `census.sql` against a SYNTHETIC store.

Task 169 taught this the expensive way: a query file handed to gx10-1 unrun
cost three round trips through its terminal for faults a synthetic store finds
in one second. gx10-2 has no `hexapod.db` and must not have one, so this checks
that the SQL PARSES AND RUNS -- not any figure, and not a column name against
the live schema (the census's own `typeof` grouping is what guards the shape).
"""
from __future__ import annotations

import pathlib
import re
import sqlite3
import subprocess
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
SQL = HERE / "census.sql"
#: sqlite3's OWN prefixes, anchored. Never a bare `grep -i error`: in 169 that
#: matched the column name `unstreamed_error` the same edit had just added.
ERROR_RE = re.compile(r"^(Runtime error|Parse error|Error)", re.M)


def build(path: pathlib.Path) -> None:
    conn = sqlite3.connect(path)
    conn.executescript("""
        CREATE TABLE turns(id INTEGER PRIMARY KEY, ts TEXT, role TEXT,
          source TEXT, run_id TEXT, speaker TEXT, text TEXT);
        CREATE TABLE ledger(id INTEGER PRIMARY KEY, ts TEXT, source TEXT, json TEXT);
    """)
    #: Every arm driven NON-ZERO, including an empty-string source beside a
    #: NULL one -- the pair the `typeof` grouping exists to tell apart, and the
    #: one a `IS NULL` filter would silently miss.
    rows = [("2026-10-13T20:00:00Z", "user", "voice", "r1", "Ryan", "hello"),
            ("2026-10-13T20:01:00Z", "user", None, "r2", None, "internal"),
            ("2026-10-13T20:02:00Z", "user", "", "r3", None, "empty-string"),
            ("2026-10-13T20:03:00Z", "user", "social", "r4", None, "remark"),
            ("2026-10-13T20:04:00Z", "user", "presence", "r5", None, "wake"),
            ("2026-10-13T20:05:00Z", "user", "iv_proposal", "r6", None, "impulse"),
            ("2026-10-13T20:06:00Z", "user", "iv_proposal_deliver", "r7", None, "voiced"),
            ("2026-10-13T20:07:00Z", "assistant", None, "r8", None, "reply")]
    conn.executemany("INSERT INTO turns(ts,role,source,run_id,speaker,text) "
                     "VALUES(?,?,?,?,?,?)", rows)
    for trigger in ("voice", "proactive", "presence", "iv_proposal",
                    "iv_proposal_deliver"):
        conn.execute("INSERT INTO ledger(ts,source,json) VALUES(?,?,?)",
                     ("2026-10-13T20:00:00Z", "turn",
                      '{"event":"turn_admitted","trigger":"%s"}' % trigger))
    conn.commit()
    conn.close()


def main() -> int:
    if not SQL.exists():
        print(f"DRY RUN: cannot look -- {SQL} is not here", file=sys.stderr)
        return 2
    statements = sum(1 for line in SQL.read_text().splitlines()
                     if line.rstrip().endswith(";"))
    with tempfile.TemporaryDirectory() as tmp:
        path = pathlib.Path(tmp) / "synthetic.db"
        build(path)
        done = subprocess.run(["sqlite3", str(path)], stdin=SQL.open(),
                              capture_output=True, text=True)
    out = done.stdout + done.stderr
    found = ERROR_RE.findall(out)
    print(f"DRY RUN: {statements} statement-terminating lines; "
          f"{len(out.splitlines())} output lines; sqlite3 exit {done.returncode}")
    if statements < 5:
        print(f"DRY RUN FAILED: only {statements} statements -- wrong file")
        return 2
    if found:
        print(f"DRY RUN FAILED: {len(found)} sqlite3 error(s)")
        for line in out.splitlines():
            if ERROR_RE.match(line):
                print(f"    {line}")
        return 1
    #: The `typeof` grouping must actually SEPARATE the NULL row from the
    #: empty-string row, or the census cannot do the one job it claims.
    if "(NULL)" not in out or "text" not in out:
        print("DRY RUN FAILED: the census did not distinguish NULL from ''")
        return 1
    print("DRY RUN CLEAN: every statement ran, and NULL and '' came back apart")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
