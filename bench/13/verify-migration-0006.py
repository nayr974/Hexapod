#!/usr/bin/env python3
"""Verify migration 0006 on a COPY of a store, never on the live file.

Task 13 Part A, the same shape as task 12's verifier for 0005: take a snapshot
of a real database with the SQLite backup API over a read-only connection, run
`0006_ledger_console.sql` on the copy with `executescript`, and compare every
fact that must not change (row count, ids, sources, json lengths, the index,
the triggers, `PRAGMA integrity_check`) plus the one that must (the CHECK).

    python3 bench/13/verify-migration-0006.py <source.db> [work_dir]
"""

from __future__ import annotations

import json
import os
import pathlib
import shutil
import sqlite3
import sys
import time

MIGRATION = (
    pathlib.Path(__file__).resolve().parents[2]
    / "brain/src/brain/store/migrations/0006_ledger_console.sql"
)


def facts(path: str) -> dict:
    conn = sqlite3.connect(path)
    try:
        return {
            "count": conn.execute("SELECT COUNT(*) FROM ledger").fetchone()[0],
            "max_id": conn.execute("SELECT MAX(id) FROM ledger").fetchone()[0],
            "sources": conn.execute(
                "SELECT source, COUNT(*) FROM ledger GROUP BY source ORDER BY 1"
            ).fetchall(),
            "digest": conn.execute(
                "SELECT COUNT(*), SUM(id), SUM(LENGTH(json)) FROM ledger"
            ).fetchone(),
            "fts": conn.execute("SELECT COUNT(*) FROM ledger_fts").fetchone()[0],
            "ddl": " ".join(
                conn.execute(
                    "SELECT sql FROM sqlite_master WHERE type='table' AND name='ledger'"
                ).fetchone()[0].split()
            ),
            "indexes": [
                r[0]
                for r in conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='index' "
                    "AND tbl_name='ledger' AND name NOT LIKE 'sqlite_%' ORDER BY name"
                )
            ],
            "triggers": [
                r[0]
                for r in conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='trigger' ORDER BY name"
                )
            ],
            "integrity": conn.execute("PRAGMA integrity_check").fetchone()[0],
        }
    finally:
        conn.close()


def main(argv: list[str]) -> int:
    source = argv[1]
    work_dir = pathlib.Path(argv[2] if len(argv) > 2 else ".")
    work_dir.mkdir(parents=True, exist_ok=True)
    snapshot = work_dir / "snapshot.sqlite"
    if snapshot.exists():
        snapshot.unlink()
    src = sqlite3.connect(f"file:{source}?mode=ro", uri=True)
    dst = sqlite3.connect(str(snapshot))
    src.backup(dst)
    dst.close()
    src.close()
    work = work_dir / "after-0006.sqlite"
    shutil.copy(snapshot, work)

    before = facts(str(work))
    conn = sqlite3.connect(str(work), isolation_level=None)
    started = time.perf_counter()
    conn.executescript(MIGRATION.read_text(encoding="utf-8"))
    elapsed = time.perf_counter() - started
    conn.close()
    after = facts(str(work))

    report = {
        "source": source,
        "snapshot_bytes": os.path.getsize(snapshot),
        "elapsed_s": round(elapsed, 4),
        "unchanged": {k: before[k] == after[k] for k in before if k != "ddl"},
        "ddl_before": before["ddl"],
        "ddl_after": after["ddl"],
        "ledger_rows": after["count"],
        "sources": after["sources"],
        "fts_rows": after["fts"],
        "integrity": after["integrity"],
    }

    conn = sqlite3.connect(str(work), isolation_level=None)
    conn.execute(
        "INSERT INTO ledger (ts, writer, source, json) VALUES (?,?,?,?)",
        ("2026-09-06T00:00:00.000Z", "brain.console", "console",
         json.dumps({"event": "knob_write", "name": "gate.floor"})),
    )
    report["console_accepted"] = True
    try:
        conn.execute("INSERT INTO ledger (ts,writer,source,json) VALUES ('t','w','bogus','{}')")
        report["bogus_refused"] = False
    except sqlite3.IntegrityError:
        report["bogus_refused"] = True
    report["fts_finds_the_new_row"] = conn.execute(
        "SELECT COUNT(*) FROM ledger_fts WHERE ledger_fts MATCH 'knob_write'"
    ).fetchone()[0]
    report["fts_rows_after_insert"] = conn.execute(
        "SELECT COUNT(*) FROM ledger_fts"
    ).fetchone()[0]
    report["integrity_after_insert"] = conn.execute("PRAGMA integrity_check").fetchone()[0]
    conn.close()

    print(json.dumps(report, indent=2))
    ok = all(report["unchanged"].values()) and report["bogus_refused"]
    ok = ok and report["ddl_before"] != report["ddl_after"] and report["integrity"] == "ok"
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
