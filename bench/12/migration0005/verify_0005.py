"""Verify migration 0005 on real databases, not on a description of one.

Run from the repo root:

    uv run python bench/12/migration0005/verify_0005.py <workdir>

`<workdir>` must already hold `snap-base.sqlite`, a **copy** of
`bench/11/partF/runs/continuous/store-snapshot.sqlite`. The live store at
~/.local/share/hexapod/hexapod.db is never touched by this script.

Four checks:

1. fresh database  -> schema_version 5, the ten-value CHECK on `ledger.source`,
   a `memory` row accepted and a `bogus` row refused.
2. schema-4 snapshot -> migrated to 5 with the identical row count and ids,
   every column byte-identical, and `ledger_fts` answering the same MATCH
   queries with the same hit counts before and after.
3. the migration timed on that snapshot, twice: the whole `Store.open` and
   0005's own `executescript`.
4. after the migration, a `memory` insert is accepted, indexed by the
   recreated triggers, and a `bogus` insert is refused.
"""

from __future__ import annotations

import hashlib
import json
import shutil
import sqlite3
import sys
import time
from pathlib import Path

import sqlite_vec

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "brain" / "src"))

from brain.store import Store  # noqa: E402
from brain.store.migrate import MIGRATIONS_DIR, discover, render  # noqa: E402
from brain.store.store import utcnow  # noqa: E402

#: MATCH queries run before and after the rebuild. Terms are picked from the
#: snapshot's own json in `pick_terms` so this is not a fixed guess.
FALLBACK_TERMS = ["run", "turn", "error"]


def connect(path: Path) -> sqlite3.Connection:
    conn = sqlite3.connect(str(path), isolation_level=None)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.enable_load_extension(True)
    sqlite_vec.load(conn)
    conn.enable_load_extension(False)
    return conn


def ledger_ddl(conn: sqlite3.Connection) -> str:
    row = conn.execute(
        "SELECT sql FROM sqlite_master WHERE type='table' AND name='ledger'"
    ).fetchone()
    return "" if row is None else row["sql"]


def check_values(ddl: str) -> list[str]:
    body = ddl.split("CHECK (source IN (", 1)[1].split("))", 1)[0]
    return [part.strip().strip("'") for part in body.replace("\n", " ").split(",") if part.strip()]


def fingerprint(conn: sqlite3.Connection) -> dict[str, object]:
    rows = conn.execute("SELECT id, ts, writer, source, json FROM ledger ORDER BY id").fetchall()
    digest = hashlib.sha256()
    for row in rows:
        digest.update(repr(tuple(row)).encode("utf-8"))
    ids = [row["id"] for row in rows]
    by_source = dict(
        conn.execute("SELECT source, COUNT(*) FROM ledger GROUP BY source ORDER BY source")
    )
    return {
        "rows": len(rows),
        "min_id": ids[0] if ids else None,
        "max_id": ids[-1] if ids else None,
        "id_sha256": hashlib.sha256(repr(ids).encode()).hexdigest()[:16],
        "row_sha256": digest.hexdigest()[:16],
        "by_source": by_source,
    }


def pick_terms(conn: sqlite3.Connection, wanted: int = 6) -> list[str]:
    """Terms that actually occur in this snapshot's ledger json."""
    seen: dict[str, int] = {}
    for (payload,) in conn.execute("SELECT json FROM ledger LIMIT 4000"):
        try:
            obj = json.loads(payload)
        except Exception:  # noqa: BLE001
            continue
        for key, value in (obj.items() if isinstance(obj, dict) else []):
            for token in (str(key), str(value)):
                token = "".join(ch for ch in token.lower() if ch.isalnum())
                if len(token) >= 4 and not token.isdigit():
                    seen[token] = seen.get(token, 0) + 1
    ranked = sorted(seen.items(), key=lambda kv: -kv[1])
    terms = [term for term, _ in ranked[:wanted]]
    return terms or FALLBACK_TERMS


def fts_hits(conn: sqlite3.Connection, terms: list[str]) -> dict[str, int]:
    out: dict[str, int] = {}
    for term in terms:
        out[term] = conn.execute(
            "SELECT COUNT(*) FROM ledger_fts WHERE ledger_fts MATCH ?", (term,)
        ).fetchone()[0]
    return out


def fts_hits_filtered(conn: sqlite3.Connection, term: str, sources: list[str]) -> int:
    marks = ",".join("?" for _ in sources)
    return conn.execute(
        f"SELECT COUNT(*) FROM ledger_fts WHERE ledger_fts MATCH ? AND source IN ({marks})",
        [term, *sources],
    ).fetchone()[0]


def schema_version(conn: sqlite3.Connection) -> int | None:
    row = conn.execute("SELECT json FROM state WHERE key = 'schema_version'").fetchone()
    return None if row is None else int(json.loads(row["json"]))


def applied(conn: sqlite3.Connection) -> list[int]:
    return [r[0] for r in conn.execute("SELECT version FROM schema_migrations ORDER BY version")]


def insert_probe(conn: sqlite3.Connection, source: str) -> str:
    try:
        conn.execute(
            "INSERT INTO ledger (ts, writer, source, json) VALUES (?, ?, ?, ?)",
            (utcnow(), "verify_0005", source, json.dumps({"probe": source})),
        )
    except sqlite3.IntegrityError as exc:
        return f"REFUSED ({exc})"
    return "ACCEPTED"


def main() -> int:
    work = Path(sys.argv[1]).resolve()
    base = work / "snap-base.sqlite"
    if not base.exists():
        print(f"missing {base}")
        return 2

    print("=" * 72)
    print("1. FRESH DATABASE")
    print("=" * 72)
    fresh = work / "fresh.sqlite"
    for suffix in ("", "-wal", "-shm"):
        Path(str(fresh) + suffix).unlink(missing_ok=True)
    t0 = time.perf_counter()
    with Store.open(fresh) as store:
        fresh_open_ms = (time.perf_counter() - t0) * 1000
        print(f"Store.open on an empty file: {fresh_open_ms:.1f} ms")
        print(f"schema_version = {store.schema_version}")
    conn = connect(fresh)
    print(f"schema_migrations = {applied(conn)}")
    values = check_values(ledger_ddl(conn))
    print(f"ledger.source CHECK ({len(values)}): {values}")
    print(f"  insert source='memory': {insert_probe(conn, 'memory')}")
    print(f"  insert source='mood':   {insert_probe(conn, 'mood')}")
    print(f"  insert source='bogus':  {insert_probe(conn, 'bogus')}")
    indexed = conn.execute(
        "SELECT COUNT(*) FROM ledger_fts WHERE ledger_fts MATCH 'memory'"
    ).fetchone()[0]
    print(f"  ledger_fts MATCH 'memory' after those inserts: {indexed} row(s)")
    conn.close()

    print()
    print("=" * 72)
    print("2. THE TASK 11 PART F SNAPSHOT (schema 4), BEFORE")
    print("=" * 72)
    work_db = work / "snap-work.sqlite"
    for suffix in ("", "-wal", "-shm"):
        Path(str(work_db) + suffix).unlink(missing_ok=True)
    shutil.copy2(base, work_db)
    conn = connect(work_db)
    before_version = schema_version(conn)
    before_applied = applied(conn)
    before_fp = fingerprint(conn)
    before_ddl = ledger_ddl(conn)
    terms = pick_terms(conn)
    before_hits = fts_hits(conn, terms)
    # Two filters: the sources recall reads, and the sources this snapshot
    # actually holds -- the first is 0 rows here (a fixture run wrote no
    # perception or integration rows) and would hide a broken filter, so the
    # second is what proves `source` still filters after the rebuild.
    recall_sources = ["perception", "integration", "scheduler"]
    present_sources = ["gateway", "scheduler"]
    before_filtered = {t: fts_hits_filtered(conn, t, recall_sources) for t in terms}
    before_present = {t: fts_hits_filtered(conn, t, present_sources) for t in terms}
    turns_before = conn.execute("SELECT COUNT(*) FROM turns").fetchone()[0]
    print(f"state.schema_version = {before_version}; schema_migrations = {before_applied}")
    print(f"ledger.source CHECK ({len(check_values(before_ddl))}): {check_values(before_ddl)}")
    print(f"ledger fingerprint = {before_fp}")
    print(f"turns rows = {turns_before}")
    print(f"MATCH terms = {terms}")
    print(f"ledger_fts hits          = {before_hits}")
    print(f"ledger_fts hits (recall sources)  = {before_filtered}")
    print(f"ledger_fts hits (present sources) = {before_present}")
    print(f"insert source='memory' at schema 4: {insert_probe(conn, 'memory')}")
    conn.close()

    print()
    print("=" * 72)
    print("3. MIGRATE, TIMED")
    print("=" * 72)
    t0 = time.perf_counter()
    with Store.open(work_db) as store:
        open_ms = (time.perf_counter() - t0) * 1000
        after_version = store.schema_version
    print(f"Store.open (connect + PRAGMAs + sqlite-vec + 0005 + views): {open_ms:.1f} ms")

    # 0005 alone, on a second pristine copy rewound by hand: the file is copied
    # again and only this migration's SQL is executed, timed.
    solo = work / "snap-solo.sqlite"
    for suffix in ("", "-wal", "-shm"):
        Path(str(solo) + suffix).unlink(missing_ok=True)
    shutil.copy2(base, solo)
    path_0005 = next(p for v, _, p in discover(MIGRATIONS_DIR) if v == 5)
    sql = render(path_0005)
    conn = connect(solo)
    t0 = time.perf_counter()
    conn.executescript(sql)
    solo_ms = (time.perf_counter() - t0) * 1000
    print(f"0005 executescript alone on the same snapshot: {solo_ms:.1f} ms")
    conn.close()

    print()
    print("=" * 72)
    print("4. THE SNAPSHOT, AFTER")
    print("=" * 72)
    conn = connect(work_db)
    after_applied = applied(conn)
    after_fp = fingerprint(conn)
    after_ddl = ledger_ddl(conn)
    after_hits = fts_hits(conn, terms)
    after_filtered = {t: fts_hits_filtered(conn, t, recall_sources) for t in terms}
    after_present = {t: fts_hits_filtered(conn, t, present_sources) for t in terms}
    turns_after = conn.execute("SELECT COUNT(*) FROM turns").fetchone()[0]
    print(f"state.schema_version = {after_version}; schema_migrations = {after_applied}")
    print(f"ledger.source CHECK ({len(check_values(after_ddl))}): {check_values(after_ddl)}")
    print(f"ledger fingerprint = {after_fp}")
    print(f"turns rows = {turns_after}")
    print(f"ledger_fts hits          = {after_hits}")
    print(f"ledger_fts hits (recall sources)  = {after_filtered}")
    print(f"ledger_fts hits (present sources) = {after_present}")
    print(f"insert source='memory' at schema 5: {insert_probe(conn, 'memory')}")
    print(f"insert source='bogus' at schema 5:  {insert_probe(conn, 'bogus')}")
    new_hits = conn.execute(
        "SELECT COUNT(*) FROM ledger_fts WHERE ledger_fts MATCH 'probe' AND source = 'memory'"
    ).fetchone()[0]
    print(f"the new row is indexed by the recreated trigger: {new_hits} hit(s) for 'probe'")
    integrity = conn.execute("PRAGMA integrity_check").fetchone()[0]
    print(f"PRAGMA integrity_check = {integrity}")
    fts_integrity = "ok"
    try:
        conn.execute("INSERT INTO ledger_fts (ledger_fts, rank) VALUES ('integrity-check', 1)")
    except sqlite3.DatabaseError as exc:  # pragma: no cover - a failure is the result
        fts_integrity = f"FAILED: {exc}"
    print(f"ledger_fts 'integrity-check' = {fts_integrity}")
    conn.close()

    print()
    print("=" * 72)
    print("5. SCALE: the same migration on a ledger 100x the snapshot's")
    print("=" * 72)
    # The snapshot is a 20-minute fixture run. The live store grows, and the
    # migration blocks `brain.service` starting, so the cost is measured at a
    # size the store will actually reach rather than extrapolated from 439 rows.
    scale_db = work / "snap-scale.sqlite"
    for suffix in ("", "-wal", "-shm"):
        Path(str(scale_db) + suffix).unlink(missing_ok=True)
    shutil.copy2(base, scale_db)
    conn = connect(scale_db)
    target = 50_000
    while conn.execute("SELECT COUNT(*) FROM ledger").fetchone()[0] < target:
        conn.execute(
            "INSERT INTO ledger (ts, writer, source, json) "
            "SELECT ts, writer, source, json FROM ledger LIMIT ?",
            (target,),
        )
    scale_rows = conn.execute("SELECT COUNT(*) FROM ledger").fetchone()[0]
    scale_before = fts_hits(conn, terms)
    conn.close()
    conn = connect(scale_db)
    t0 = time.perf_counter()
    conn.executescript(sql)
    scale_ms = (time.perf_counter() - t0) * 1000
    scale_after = fts_hits(conn, terms)
    scale_check = len(check_values(ledger_ddl(conn)))
    scale_integrity = conn.execute("PRAGMA integrity_check").fetchone()[0]
    conn.close()
    size_mb = scale_db.stat().st_size / 1e6
    print(f"ledger rows = {scale_rows}, file = {size_mb:.1f} MB")
    print(f"0005 executescript: {scale_ms:.1f} ms")
    print(f"ledger_fts hits before = {scale_before}")
    print(f"ledger_fts hits after  = {scale_after}")
    print(f"CHECK values = {scale_check}; integrity_check = {scale_integrity}")

    print()
    print("=" * 72)
    print("VERDICT")
    print("=" * 72)
    ok = True

    def check(name: str, passed: bool, detail: str = "") -> None:
        nonlocal ok
        ok = ok and passed
        print(f"[{'PASS' if passed else 'FAIL'}] {name}{(' -- ' + detail) if detail else ''}")

    check("schema 4 -> 5", before_version == 4 and after_version == 5)
    check("0005 recorded", after_applied == [*before_applied, 5], str(after_applied))
    check(
        "ledger rows identical (count, ids, every column)",
        (
            before_fp["rows"] == after_fp["rows"]
            and before_fp["id_sha256"] == after_fp["id_sha256"]
            and before_fp["row_sha256"] == after_fp["row_sha256"]
            and before_fp["by_source"] == after_fp["by_source"]
        ),
        f"{before_fp['rows']} rows, ids {before_fp['min_id']}..{before_fp['max_id']}",
    )
    check("turns untouched", turns_before == turns_after, f"{turns_before} rows")
    check("ledger_fts hit counts identical", before_hits == after_hits)
    check("ledger_fts source filter identical", before_filtered == after_filtered)
    check(
        "ledger_fts source filter still selects (non-empty)",
        before_present == after_present and any(after_present.values()),
        str(after_present),
    )
    check("CHECK widened to ten", len(check_values(after_ddl)) == 10)
    check("integrity_check ok", integrity == "ok")
    check("ledger_fts integrity ok", fts_integrity == "ok")
    check(
        f"scale: {scale_rows} ledger rows migrate with identical FTS hits",
        scale_before == scale_after and scale_check == 10 and scale_integrity == "ok",
        f"{scale_ms:.1f} ms",
    )
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
