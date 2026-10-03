#!/usr/bin/env python3
"""TASK 137 E1: migration 0019's DRY RUN, against a COPY of a real store.

**A DRY RUN THAT DOES NOT REMOVE THE BOOKKEEPING ROW IS A DRY RUN OF NOTHING.**
Task 111 D.1: a pre-migration table was rebuilt and `state.schema_version` set
back, but `applied_version` reads `schema_migrations`, where the new version stood
recorded from the database's creation -- so the runner correctly did nothing and
the check reported success over the old table. This removes BOTH markers:
`schema_migrations`' row for 19 and `state.schema_version`.

It never touches the source database. The copy is taken with `VACUUM INTO`, never
sqlite3's `.backup`, which restarts whenever the source is written and the brain
writes constantly (a 266 MB-of-716 stall on 2026-10-01).

Usage:
    python3 bench/137/dry_run_0019.py <source.db> [--keep]

It prints, in order: the copy and its size, the three spool rows as they stand
(their ids, shapes and remaining TTLs -- never their text), the bookkeeping rows
removed, the migration's own report, and the agenda row it produced with each
item's remaining life beside the proposal's. The last line is the verdict.
"""

from __future__ import annotations

import json
import pathlib
import sqlite3
import sys
import time

REPO = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "brain" / "src"))

SPOOL_KEYS = ("mind.proposal.moment", "mind.proposal.reflective", "mind.proposal.ritual")


def spool_state(conn: sqlite3.Connection, now: float) -> list[dict]:
    """The spool as it stands. IDS, SHAPES AND SECONDS ONLY -- never the text.

    `proposal_text` and `observation` are the robot's words about Ryan's evening
    and `referent` is drawn from them, so this reports their LENGTH, which is the
    repo's rule for any log of a text-bearing field.
    """
    out = []
    for key in SPOOL_KEYS:
        row = conn.execute("SELECT json FROM state WHERE key = ?", (key,)).fetchone()
        if not row:
            out.append({"key": key, "present": False})
            continue
        payload = json.loads(row[0]) if row[0] else {}
        if not payload:
            out.append({"key": key, "present": True, "empty": True})
            continue
        expires = float(payload.get("expires_at") or 0.0)
        out.append({
            "key": key, "present": True, "empty": False,
            "id": payload.get("id"), "shape": payload.get("shape"),
            "text_chars": len(str(payload.get("proposal_text") or "")),
            "expires_in_s": round(expires - now, 1),
            "carries": bool(payload.get("proposal_text")) and expires > now,
        })
    return out


def main(argv: list[str]) -> int:
    if not argv:
        print(__doc__)
        return 2
    source = pathlib.Path(argv[0]).expanduser()
    if not source.exists():
        print(f"no such database: {source}")
        return 2
    copy = source.parent / f"{source.stem}-0019-dryrun.db"
    if copy.exists():
        copy.unlink()

    now = time.time()
    src = sqlite3.connect(f"file:{source}?mode=ro", uri=True)
    #: VACUUM INTO, one read transaction, four seconds on a 716 MB store.
    src.execute("VACUUM INTO ?", (str(copy),))
    src.close()
    print(f"copy: {copy} ({copy.stat().st_size / 1e6:.1f} MB)")

    conn = sqlite3.connect(str(copy))
    before = spool_state(conn, now)
    print("the spool, before:")
    for row in before:
        print(f"  {row}")
    carried = [r for r in before if r.get("carries")]

    #: BOTH MARKERS, which is the whole point of this script.
    version_row = conn.execute(
        "SELECT json FROM state WHERE key = 'schema_version'").fetchone()
    had = conn.execute(
        "SELECT version, applied_at FROM schema_migrations WHERE version = 19").fetchone()
    conn.execute("DELETE FROM schema_migrations WHERE version = 19")
    conn.execute("UPDATE state SET json = '18' WHERE key = 'schema_version'")
    conn.execute("DELETE FROM state WHERE key = 'mind.agenda'")
    conn.commit()
    print(f"bookkeeping removed: schema_migrations row {had!r}; "
          f"state.schema_version was {version_row[0] if version_row else None!r}, now 18")
    from brain.store import migrate as m
    reached = m.applied_version(conn)
    print(f"applied_version now reads {reached} (must be 18, or the dry run is of nothing)")
    if reached != 18:
        print("VERDICT: FAILED -- the bookkeeping was not actually rewound")
        return 1

    known = m.migrate(conn, now=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))
    print(f"migrate() reports it knows up to {known}")

    row = conn.execute("SELECT json FROM state WHERE key = 'mind.agenda'").fetchone()
    payload = json.loads(row[0]) if row and row[0] else None
    items = (payload or {}).get("items") or []
    print(f"agenda row: {'present' if row else 'ABSENT'}; items {len(items)}")
    ok = True
    for one in items:
        left = float(one["created_ts"]) + 1800.0 - now
        source_row = next((r for r in carried if r.get("id") == one["subject"]), None)
        want = source_row["expires_in_s"] if source_row else None
        agree = want is not None and abs(left - want) < 2.0
        ok = ok and agree
        print(f"  {one['id']} why={one['why']} expires in {left:.1f}s "
              f"(the proposal had {want}s) -> {'carried' if agree else 'EXTENDED'}")
        #: The copy must carry no words. Asserted on the row itself, not assumed.
        blob = json.dumps(one)
        if any(k in blob for k in ("proposal_text", "observation", "referent")):
            ok = False
            print("  FAILED: an item carries a text field")
    #: The spool is UNTOUCHED, which is this migration's whole claim.
    after = spool_state(conn, now)
    untouched = [a == b for a, b in zip(before, after, strict=True)]
    print(f"the spool after == before: {all(untouched)} {untouched}")
    ok = ok and all(untouched) and len(items) == len(carried)
    conn.close()
    if "--keep" not in argv:
        copy.unlink()
        print(f"copy removed: {copy}")
    print(f"VERDICT: {'PASSED' if ok else 'FAILED'} -- {len(carried)} carried, "
          f"{len(items)} item(s) written, spool untouched={all(untouched)}")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
