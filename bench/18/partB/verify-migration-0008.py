#!/usr/bin/env python3
"""Verify migration 0008 on a COPY of a store, never on the live file.

Task 14 Part A, the shape task 12 used for 0005 and task 13 for 0006: take a
snapshot of the live database with the SQLite backup API over a **read-only**
connection, run `0008_ledger_mind_sources.sql` on the copy with `executescript`,
and compare every fact that must not change (row count, ids, per-source counts,
json bytes, the FTS row count and its MATCH hits, the index, the triggers,
`PRAGMA integrity_check`) plus the one that must (the CHECK). Then probe the
four new sources and one bogus one, and time the same migration on a ledger
grown to 50,000 rows so the cost is measured at a size the store will reach.

    python3 verify_0008.py <migration.sql> <source.db> [work_dir]
"""

from __future__ import annotations

import json
import os
import pathlib
import shutil
import sqlite3
import sys
import time

NEW_SOURCES = ("rituals", "episodic", "people", "intentions", "predict",
               "loom", "reverie", "replay", "preoccupation", "belief")
FALLBACK_TERMS = ["run", "turn", "error", "job"]


def facts(path: str, terms: list[str]) -> dict:
    conn = sqlite3.connect(path)
    try:
        return {
            "count": conn.execute("SELECT COUNT(*) FROM ledger").fetchone()[0],
            "max_id": conn.execute("SELECT MAX(id) FROM ledger").fetchone()[0],
            "min_id": conn.execute("SELECT MIN(id) FROM ledger").fetchone()[0],
            "sources": conn.execute(
                "SELECT source, COUNT(*) FROM ledger GROUP BY source ORDER BY 1"
            ).fetchall(),
            "digest": conn.execute(
                "SELECT COUNT(*), SUM(id), SUM(LENGTH(json)), SUM(LENGTH(writer)), SUM(LENGTH(ts))"
                " FROM ledger"
            ).fetchone(),
            "fts": conn.execute("SELECT COUNT(*) FROM ledger_fts").fetchone()[0],
            "fts_hits": {t: hits(conn, t) for t in terms},
            "fts_hits_recall": {
                t: hits(conn, t, ("perception", "integration", "scheduler", "memory")) for t in terms
            },
            "turns": conn.execute("SELECT COUNT(*) FROM turns").fetchone()[0],
            "ddl": " ".join(
                conn.execute(
                    "SELECT sql FROM sqlite_master WHERE type='table' AND name='ledger'"
                ).fetchone()[0].split()
            ),
            "indexes": [
                r[0] for r in conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='index' AND tbl_name='ledger'"
                    " AND name NOT LIKE 'sqlite_%' ORDER BY name"
                )
            ],
            "triggers": [
                r[0] for r in conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='trigger' ORDER BY name"
                )
            ],
            "integrity": conn.execute("PRAGMA integrity_check").fetchone()[0],
        }
    finally:
        conn.close()


def hits(conn: sqlite3.Connection, term: str, sources: tuple[str, ...] = ()) -> int:
    if sources:
        marks = ",".join("?" for _ in sources)
        return conn.execute(
            f"SELECT COUNT(*) FROM ledger_fts WHERE ledger_fts MATCH ? AND source IN ({marks})",
            [term, *sources],
        ).fetchone()[0]
    return conn.execute(
        "SELECT COUNT(*) FROM ledger_fts WHERE ledger_fts MATCH ?", (term,)
    ).fetchone()[0]


def pick_terms(path: str, wanted: int = 6) -> list[str]:
    conn = sqlite3.connect(path)
    seen: dict[str, int] = {}
    for (payload,) in conn.execute("SELECT json FROM ledger LIMIT 4000"):
        try:
            obj = json.loads(payload)
        except Exception:
            continue
        for key, value in (obj.items() if isinstance(obj, dict) else []):
            for token in (str(key), str(value)):
                token = "".join(ch for ch in token.lower() if ch.isalnum())
                if len(token) >= 4 and not token.isdigit():
                    seen[token] = seen.get(token, 0) + 1
    conn.close()
    ranked = sorted(seen.items(), key=lambda kv: -kv[1])
    return [t for t, _ in ranked[:wanted]] or FALLBACK_TERMS


def check_values(ddl: str) -> list[str]:
    body = ddl.split("CHECK (source IN (", 1)[1].split("))", 1)[0]
    return [p.strip().strip("'") for p in body.split(",") if p.strip()]


def probe(path: str) -> dict:
    conn = sqlite3.connect(path, isolation_level=None)
    out: dict = {"accepted": {}, "fts_finds": {}}
    for source in NEW_SOURCES:
        try:
            conn.execute(
                "INSERT INTO ledger (ts, writer, source, json) VALUES (?,?,?,?)",
                ("2026-09-06T00:00:00.000Z", f"mind.{source}", source,
                 json.dumps({"event": f"probe_{source}", "verify": "0008"})),
            )
            out["accepted"][source] = True
        except sqlite3.IntegrityError as exc:
            out["accepted"][source] = f"REFUSED ({exc})"
        out["fts_finds"][source] = conn.execute(
            "SELECT COUNT(*) FROM ledger_fts WHERE ledger_fts MATCH ? AND source = ?",
            (f"probe_{source}", source),
        ).fetchone()[0]
    try:
        conn.execute("INSERT INTO ledger (ts,writer,source,json) VALUES ('t','w','bogus','{}')")
        out["bogus_refused"] = False
    except sqlite3.IntegrityError:
        out["bogus_refused"] = True
    out["integrity_after_insert"] = conn.execute("PRAGMA integrity_check").fetchone()[0]
    out["fts_rows_after_insert"] = conn.execute("SELECT COUNT(*) FROM ledger_fts").fetchone()[0]
    conn.close()
    return out


def main(argv: list[str]) -> int:
    migration = pathlib.Path(argv[1]).read_text(encoding="utf-8")
    source = argv[2]
    work_dir = pathlib.Path(argv[3] if len(argv) > 3 else ".")
    work_dir.mkdir(parents=True, exist_ok=True)

    snapshot = work_dir / "snapshot.sqlite"
    for suffix in ("", "-wal", "-shm"):
        pathlib.Path(str(snapshot) + suffix).unlink(missing_ok=True)
    src = sqlite3.connect(f"file:{source}?mode=ro", uri=True)
    dst = sqlite3.connect(str(snapshot))
    src.backup(dst)
    dst.close()
    src.close()

    work = work_dir / "after-0008.sqlite"
    shutil.copy(snapshot, work)
    terms = pick_terms(str(work))

    before = facts(str(work), terms)
    conn = sqlite3.connect(str(work), isolation_level=None)
    started = time.perf_counter()
    conn.executescript(migration)
    elapsed = time.perf_counter() - started
    conn.close()
    after = facts(str(work), terms)

    report = {
        "source": source,
        "snapshot_bytes": os.path.getsize(snapshot),
        "terms": terms,
        "elapsed_s": round(elapsed, 4),
        "unchanged": {k: before[k] == after[k] for k in before if k != "ddl"},
        "check_before": check_values(before["ddl"]),
        "check_after": check_values(after["ddl"]),
        "ledger_rows": after["count"],
        "id_range": [after["min_id"], after["max_id"]],
        "sources": after["sources"],
        "fts_rows": after["fts"],
        "fts_hits": after["fts_hits"],
        "fts_hits_recall_sources": after["fts_hits_recall"],
        "turns_rows": after["turns"],
        "triggers": after["triggers"],
        "indexes": after["indexes"],
        "integrity": after["integrity"],
    }
    report["probe"] = probe(str(work))

    # Scale: the same migration on a ledger grown to 50,000 rows.
    scale = work_dir / "scale-0008.sqlite"
    for suffix in ("", "-wal", "-shm"):
        pathlib.Path(str(scale) + suffix).unlink(missing_ok=True)
    shutil.copy(snapshot, scale)
    conn = sqlite3.connect(str(scale), isolation_level=None)
    target = 50_000
    while conn.execute("SELECT COUNT(*) FROM ledger").fetchone()[0] < target:
        conn.execute(
            "INSERT INTO ledger (ts, writer, source, json) "
            "SELECT ts, writer, source, json FROM ledger LIMIT ?", (target,)
        )
    scale_rows = conn.execute("SELECT COUNT(*) FROM ledger").fetchone()[0]
    scale_hits_before = {t: hits(conn, t) for t in terms}
    started = time.perf_counter()
    conn.executescript(migration)
    scale_elapsed = time.perf_counter() - started
    scale_hits_after = {t: hits(conn, t) for t in terms}
    scale_integrity = conn.execute("PRAGMA integrity_check").fetchone()[0]
    conn.close()
    report["scale"] = {
        "rows": scale_rows,
        "file_mb": round(os.path.getsize(scale) / 1e6, 1),
        "elapsed_s": round(scale_elapsed, 4),
        "fts_hits_before": scale_hits_before,
        "fts_hits_after": scale_hits_after,
        "integrity": scale_integrity,
    }

    # A fresh database: 0008 must be correct where 0001 already made the shape.
    fresh = work_dir / "fresh-0008.sqlite"
    for suffix in ("", "-wal", "-shm"):
        pathlib.Path(str(fresh) + suffix).unlink(missing_ok=True)
    conn = sqlite3.connect(str(fresh), isolation_level=None)
    conn.executescript(
        "CREATE TABLE ledger (id INTEGER PRIMARY KEY, ts TEXT NOT NULL, writer TEXT NOT NULL,"
        " source TEXT NOT NULL CHECK (source IN ('model_gateway','scheduler','perception',"
        "'gateway','integration','memory','mood','soma','appraiser','becoming','console',"
        "'taste','rhythm','intent','route')), json TEXT NOT NULL);"
        "CREATE INDEX ledger_source_ts ON ledger (source, ts);"
        "CREATE VIRTUAL TABLE ledger_fts USING fts5 (json, source UNINDEXED, content='ledger',"
        " content_rowid='id');"
    )
    started = time.perf_counter()
    conn.executescript(migration)
    fresh_elapsed = time.perf_counter() - started
    fresh_ok = conn.execute("PRAGMA integrity_check").fetchone()[0]
    conn.close()
    report["fresh"] = {"elapsed_s": round(fresh_elapsed, 4), "integrity": fresh_ok}

    print(json.dumps(report, indent=2, default=str))
    # The CHECK must end at twenty. It may start at fifteen (a schema-7
    # database being widened) or already be twenty (this file re-run against a
    # store the brain has already migrated) -- 0008 is idempotent by design and
    # both are a pass; `check_before` says which case this run was.
    ok = (
        all(report["unchanged"].values())
        and len(report["check_after"]) == 25
        and len(report["check_before"]) in (15, 25)
        and report["integrity"] == "ok"
        and report["probe"]["bogus_refused"] is True
        and all(v is True for v in report["probe"]["accepted"].values())
        and all(v == 1 for v in report["probe"]["fts_finds"].values())
        and report["scale"]["integrity"] == "ok"
        and report["scale"]["fts_hits_before"] == report["scale"]["fts_hits_after"]
        and report["fresh"]["integrity"] == "ok"
    )
    print("VERDICT:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
