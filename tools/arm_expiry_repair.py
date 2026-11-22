#!/usr/bin/env python3
"""Task 190: give the held loom and reverie arms the `expires_at` 178 would have.

Task 178 made every NEW loom and reverie arm carry `expires_at`, stamped at
arm time in `residents.arm_curiosity`. A row already in the store never
acquires one, so the arms holding both caps stay live until
`decay_curiosities` abandons them at `DURABLE_ABANDON_S` (30 days untouched)
-- four loom thoughts and three reverie thoughts per thirty days by
construction. This is the one-shot repair at the DATA, for the population
named.

THE POPULATION IS DECLARED, NEVER DEFAULT-ADMITTED. The faculties repaired
are the ones whose `Spec` carries an `arm_ttl_s` -- `loom.LOOM` and
`reverie.REVERIE`, read by import, never a literal here. "Every arm lacking
`expires_at`" is the wrong rule and is not used: `curiosity.*` holds 277 rows
on gx10-1 of which 190 are not arms at all, and any future faculty that
chooses to have no shelf life would be swept in by it.

THE BASIS IS `$.last_touched_ts`, NOT `updated_at`, AND THE BRIEF SAYS
`updated_at`. Measured on the live store 2026-10-15T20:08Z: all seven open
arms read `updated_at = 2026-10-15T20:04:03.566Z`, the same instant, because
`decay_curiosities` rewrites every open curiosity every 300 s and
`Store.set` stamps `updated_at` on every write. `updated_at + arm_ttl_s`
would therefore have stamped expiries five and two days in the FUTURE and
freed ZERO of the seven -- the exact opposite of the repair. `last_touched_ts`
is written by `arm_curiosity` from the same `now` that 178's
`expires_at = iso(now + expires_in_s)` uses -- `residents.py:473` and
`residents.py:479` in this worktree, re-read 2026-10-15 (the 435/442 this
docstring first cited was wrong twice over: 435/441 at base `a7b2c687`, and
both moved when 190 rewrote `read_curiosities`' docstring) -- and no decay
path writes it, so `last_touched_ts + spec.arm_ttl_s` is not an
approximation of what 178 would have written: it is that value.

A JSON `null` IS NOT AN ABSENT KEY, and only one spelling tells them apart.
`json_type(json, '$.last_touched_ts')` returns the *string* `'null'` for a
JSON null, which is not SQL NULL, so an `IS NOT NULL` guard ADMITS that row;
`json_extract` then yields NULL, `NULL + ttl` is NULL, and
`json_set(json, '$.expires_at', NULL)` writes a JSON null on which
`residents.epoch(None)` returns None and `live_arms` reads the arm as NEVER
EXPIRING -- the cap held forever by a row the script reported repaired. So
the population demands `IN ('integer', 'real')`, the refusal counter takes
the exact complement of that, and `apply` re-reads every key range after its
UPDATE and rolls back unless `$.expires_at` is `'text'`. That last assert
DID NOT FIRE on the live run of 2026-10-15T20:39:07Z: all seven stamped rows
read `text`, and a read-only census of the live store the same evening finds
nine `text` and no `null` across the two arm buckets.

Dry run is the DEFAULT. `--apply` is the only thing that writes, and it
writes once, in one transaction, after `VACUUM INTO` has taken a copy.

No key and no `$.question` ever enters this process: the `state` row keys
carry the subject text of Ryan's own curiosities. Rows are selected by key
RANGE in SQL, counted in SQL, and rewritten in SQL with `json_set`; what
crosses into Python is counts and timestamps.
"""

from __future__ import annotations

import argparse
import datetime as _dt
import hashlib
import sqlite3
import sys
import time
from pathlib import Path

DB = Path.home() / ".local/share/hexapod/hexapod.db"
#: `curiosity.py:576-591` / `curiosity.CLOSED_STATUSES` (`curiosity.py:98`,
#: re-read 2026-10-15) and the same three spelled inline in
#: `residents.live_arms` (`residents.py:394`) and `residents.expired_arms`
#: (`residents.py:424`). There is no `residents.CLOSED`: this comment cited a
#: name that has never existed in `mind/src/mind/residents.py`.
#:
#: THE REASON FOR THE DEFAULT EXCLUSION IS NOT `updated_at`. An earlier draft
#: of this comment said writing to a disposed-of arm "would destroy" its
#: frozen `updated_at`; it would not. This script writes by raw SQL
#: `UPDATE state SET json = ...`, never names the `updated_at` column, and
#: `state` carries no trigger (read-only on the live store 2026-10-15: zero
#: triggers on `state`; the only triggers in the schema are `ledger_fts_*` and
#: `turns_fts_*`). The true reason is simpler: a closed arm holds no cap, so
#: stamping it changes nothing and widens the write for no gain.
#: `--include-closed` is the brief's literal population; the default is the
#: one the repair is for.
CLOSED = ("archived", "abandoned", "resolved")
#: `mind.common.iso`: UTC ISO 8601 with milliseconds. `%f` is SS.SSS.
ISO_SQL = "strftime('%Y-%m-%dT%H:%M:%fZ', {expr}, 'unixepoch')"


def specs() -> list[tuple[str, str, float]]:
    """`(name, key prefix, arm_ttl_s)` for each faculty WITH a TTL. BRIEF 590:
    the arm cap it also carried is gone from the `Spec`.

    By import, from the faculty's own `Spec`. A faculty with no `Spec` (today
    that is `preoccupation`, which stamps its own `expires_at` at arm time and
    whose 34 live rows all carry one) is not in this list and is not touched.
    """
    from mind import loom, reverie

    out = []
    for spec in (loom.LOOM, reverie.REVERIE):
        ttl = getattr(spec, "arm_ttl_s", None)
        if ttl is None:
            continue
        from mind.residents import CURIOSITY_PREFIX

        #: an empty `Spec.prefix` -- one edit in `loom.py` away -- would make
        #: `key_range("curiosity.")` sweep EVERY curiosity row, preoccupation
        #: and OTHER included, which is the population this script refuses.
        assert spec.prefix, f"{spec.name}: empty Spec.prefix would sweep every curiosity row"
        out.append((spec.name, f"{CURIOSITY_PREFIX}{spec.prefix}", float(ttl)))
    if not out:
        raise SystemExit("no faculty spec carries arm_ttl_s: refusing to guess a population")
    return out


def key_range(prefix: str) -> tuple[str, str]:
    """`[prefix, prefix+1)`, so the UNIQUE index on `state.key` is used.

    `key LIKE 'curiosity.loom-%'` cannot use it: LIKE is case-insensitive by
    default and the column is not NOCASE, so SQLite plans a full scan. The
    range form is a genuine index seek and `--plan` asserts it.
    """
    return prefix, prefix[:-1] + chr(ord(prefix[-1]) + 1)


#: `IN ('integer', 'real')`, NOT `IS NOT NULL`: `json_type` returns the string
#: `'null'` for a JSON null, which an `IS NOT NULL` guard admits -- see the
#: module docstring. `WHERE` and `WHERE_NO_BASIS` below are ONE PAIR -- the
#: second is the exact complement of the first -- so change them together or
#: the refusal counter stops being exact and rows get dropped silently.
WHERE = (
    "key >= ? AND key < ? AND json_type(json, '$.expires_at') IS NULL"
    " AND json_type(json, '$.last_touched_ts') IN ('integer', 'real')"
)
#: the EXACT COMPLEMENT of the clause above within the same key range and the
#: same `$.expires_at IS NULL` scope: absent, JSON null, text, anything else.
#: A row it counts is a row the population drops, and dropping one silently is
#: what makes a held arm invisible, so this count STOPS the run.
WHERE_NO_BASIS = (
    "key >= ? AND key < ? AND json_type(json, '$.expires_at') IS NULL"
    " AND coalesce(json_type(json, '$.last_touched_ts'), 'absent')"
    " NOT IN ('integer', 'real')"
)
WHERE_OPEN = WHERE + " AND coalesce(json_extract(json, '$.status'), 'open') NOT IN (?, ?, ?)"


def predicate(prefix: str, include_closed: bool) -> tuple[str, list]:
    lo, hi = key_range(prefix)
    if include_closed:
        return WHERE, [lo, hi]
    return WHERE_OPEN, [lo, hi, *CLOSED]


def iso(ts: float) -> str:
    stamp = _dt.datetime.fromtimestamp(ts, _dt.UTC).isoformat(timespec="milliseconds")
    return stamp.replace("+00:00", "Z")


# ------------------------------------------------------------------ census


def census(conn: sqlite3.Connection, label: str) -> None:
    """Counts by prefix, split on whether `$.expires_at` is present.

    NEVER a key. The same query before and after, so the two are comparable
    line for line; the ABSENT bucket is printed first.
    """
    print(f"\n--- census: {label} ---")
    total = conn.execute("SELECT COUNT(*) FROM state").fetchone()[0]
    curio = conn.execute(
        "SELECT COUNT(*) FROM state WHERE key >= ? AND key < ?", key_range("curiosity.")
    ).fetchone()[0]
    print(f"  state rows: {total}   of which curiosity.*: {curio}")
    sql = """
    SELECT CASE
             WHEN key >= 'curiosity.loom-' AND key < 'curiosity.loom.'
               THEN 'curiosity.loom-'
             WHEN key >= 'curiosity.reverie-' AND key < 'curiosity.reverie.'
               THEN 'curiosity.reverie-'
             WHEN key >= 'curiosity.preoccupation-' AND key < 'curiosity.preoccupation.'
               THEN 'curiosity.preoccupation-'
             ELSE 'curiosity.OTHER' END AS bucket,
           CASE WHEN json_type(json, '$.expires_at') IS NULL
                THEN 'ABSENT' ELSE 'present' END AS ttl,
           COUNT(*),
           SUM(CASE WHEN coalesce(json_extract(json, '$.status'), 'open') IN (?, ?, ?)
                    THEN 0 ELSE 1 END),
           MIN(updated_at), MAX(updated_at)
    FROM state WHERE key >= ? AND key < ?
    GROUP BY 1, 2 ORDER BY (ttl != 'ABSENT'), 1
    """
    rows = conn.execute(sql, [*CLOSED, *key_range("curiosity.")]).fetchall()
    print(f"  {'bucket':26} {'expires_at':9} {'n':>4} {'/N':>5} {'open':>5}   "
          f"{'min updated_at':24} max updated_at")
    for bucket, ttl, n, nopen, mn, mx in rows:
        print(f"  {bucket:26} {ttl:9} {n:>4} {'/' + str(curio):>5} {nopen:>5}   {mn:24} {mx}")


# -------------------------------------------------------------------- plan


def plan(conn: sqlite3.Connection, include_closed: bool) -> list[dict]:
    """What the write would do, per faculty. Counts and timestamps only."""
    out = []
    for name, prefix, ttl in specs():
        where, params = predicate(prefix, include_closed)
        expr = ISO_SQL.format(expr=f"json_extract(json, '$.last_touched_ts') + {ttl!r}")
        row = conn.execute(
            f"SELECT COUNT(*), MIN({expr}), MAX({expr}), "  # noqa: S608 -- WHERE is a constant
            f"SUM(CASE WHEN json_extract(json, '$.last_touched_ts') + {ttl!r} <= ?"
            f" THEN 1 ELSE 0 END)"
            f" FROM state WHERE {where}",
            [time.time(), *params],
        ).fetchone()
        skipped = conn.execute(
            f"SELECT COUNT(*) FROM state WHERE {WHERE_NO_BASIS}",  # noqa: S608 -- a constant
            key_range(prefix),
        ).fetchone()[0]
        out.append({"faculty": name, "prefix": prefix, "ttl_s": ttl,
                    "n": row[0], "min_expires_at": row[1], "max_expires_at": row[2],
                    "expired_at_now": row[3] or 0, "no_last_touched_ts": skipped})
    return out


def show_plan(rows: list[dict]) -> None:
    print("\n--- plan ---")
    for r in rows:
        print(f"  {r['faculty']:9} prefix={r['prefix']:24} ttl={r['ttl_s']:>9.0f}s "
              f"({r['ttl_s'] / 86400:g} d)")
        print(f"            rows to stamp: {r['n']}"
              f"   of which already past their expiry at now: {r['expired_at_now']}")
        print(f"            resulting expires_at: {r['min_expires_at']} .. {r['max_expires_at']}")
        if r["no_last_touched_ts"]:
            print(f"            REFUSED, no $.last_touched_ts: {r['no_last_touched_ts']}")
    print(f"  TOTAL rows to stamp: {sum(r['n'] for r in rows)}")


# ------------------------------------------------------------------- plans


def explain(conn: sqlite3.Connection) -> int:
    """Assert the repair's predicate SEEKS the key index, with a control."""
    ok = True
    prefix = specs()[0][1]
    where, params = predicate(prefix, False)
    good = "\n".join(
        r[3] for r in conn.execute(f"EXPLAIN QUERY PLAN SELECT COUNT(*) FROM state WHERE {where}",  # noqa: S608
                                   params)
    )
    ctrl = "\n".join(
        r[3] for r in conn.execute(
            "EXPLAIN QUERY PLAN SELECT COUNT(*) FROM state WHERE key LIKE ?", [prefix + "%"])
    )
    print("\n--- query plan ---")
    print(f"  repair predicate (key range): {good!r}")
    print(f"  control        (key LIKE %) : {ctrl!r}")
    for want, plan_text, who in (
        ("SEARCH", good, "repair"),
        ("key>? AND key<?", good, "repair"),
    ):
        hit = want in plan_text
        print(f"  {'PASS' if hit else 'FAIL'}  {who} plan contains {want!r}")
        ok &= hit
    for bad, plan_text, who in (("TEMP B-TREE", good, "repair"), ("SCAN", good, "repair")):
        hit = bad not in plan_text
        print(f"  {'PASS' if hit else 'FAIL'}  {who} plan does NOT contain {bad!r}")
        ok &= hit
    degraded = "SCAN" in ctrl
    print(f"  {'PASS' if degraded else 'FAIL'}  control degrades to a SCAN"
          f" (the assertion can fail)")
    ok &= degraded
    return 0 if ok else 1


# ------------------------------------------------------------------- write


def vacuum_into(src: Path, dest_dir: Path) -> Path:
    """`VACUUM INTO`, never `.backup`.

    `.backup` restarts its copy whenever the source is written and the brain
    writes constantly: it stalled at 266 MB of 716 for ten minutes on this box.
    `VACUUM INTO` takes one read transaction and finishes.
    """
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest = dest_dir / f"hexapod-pre190-{time.strftime('%Y%m%dT%H%M%SZ', time.gmtime())}.db"
    if dest.exists():
        raise SystemExit(f"copy already exists, refusing to overwrite: {dest}")
    t0 = time.time()
    conn = sqlite3.connect(f"file:{src}?mode=ro", uri=True)
    try:
        conn.execute("PRAGMA busy_timeout = 60000")
        conn.execute("VACUUM INTO ?", [str(dest)])
    finally:
        conn.close()
    h = hashlib.sha256()
    with dest.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    print(f"\n--- copy ---\n  path   {dest}\n  bytes  {dest.stat().st_size}"
          f"\n  sha256 {h.hexdigest()}\n  took   {time.time() - t0:.1f}s")
    return dest


def apply(conn: sqlite3.Connection, planned: list[dict], include_closed: bool) -> int:
    """One transaction. The live count is re-asserted against the plan INSIDE
    it, before the first UPDATE, and a difference is a stop.

    `BEGIN IMMEDIATE` is what makes that assertion mean something: the count
    and the UPDATE share one write transaction, so a row the brain arms,
    archives or decays between them cannot slip in or out. The computed value
    is immune to the concurrency that remains -- it is derived from
    `$.last_touched_ts`, which no decay path writes, so unlike the brief's
    `updated_at` basis it cannot move under the script at all.
    """
    conn.execute("PRAGMA busy_timeout = 60000")
    conn.execute("BEGIN IMMEDIATE")
    staged: list[tuple[str, int]] = []
    try:
        for r in planned:
            where, params = predicate(r["prefix"], include_closed)
            live = conn.execute(
                f"SELECT COUNT(*) FROM state WHERE {where}", params  # noqa: S608
            ).fetchone()[0]
            if live != r["n"]:
                conn.execute("ROLLBACK")
                print(f"STOP: {r['faculty']} live count {live} != planned {r['n']};"
                      f" nothing written")
                return 2
            if r["no_last_touched_ts"]:
                conn.execute("ROLLBACK")
                print(f"STOP: {r['faculty']} has {r['no_last_touched_ts']} rows whose "
                      f"$.last_touched_ts is absent or not a number (a JSON null counts); "
                      f"there is no basis for their expiry. Nothing written")
                return 2
        for r in planned:
            where, params = predicate(r["prefix"], include_closed)
            expr = ISO_SQL.format(
                expr=f"json_extract(json, '$.last_touched_ts') + {r['ttl_s']!r}")
            cur = conn.execute(
                f"UPDATE state SET json = json_set(json, '$.expires_at', {expr})"  # noqa: S608
                f" WHERE {where}",
                params,
            )
            if cur.rowcount != r["n"]:
                conn.execute("ROLLBACK")
                print(f"STOP: {r['faculty']} UPDATE touched {cur.rowcount} != planned {r['n']};"
                      f" rolled back, nothing written")
                return 2
            #: WHAT WAS WRITTEN, not what was computed. `json_set(.., NULL)`
            #: writes a JSON null silently, and a null `$.expires_at` reads as
            #: NEVER EXPIRING. Re-read the range inside the transaction and
            #: refuse anything that is not a string.
            bad = conn.execute(
                "SELECT COUNT(*) FROM state WHERE key >= ? AND key < ?"
                " AND json_type(json, '$.expires_at') IS NOT NULL"
                " AND json_type(json, '$.expires_at') != 'text'",
                key_range(r["prefix"]),
            ).fetchone()[0]
            if bad:
                conn.execute("ROLLBACK")
                print(f"STOP: {r['faculty']} has {bad} rows whose $.expires_at is not a"
                      f" string after the UPDATE; rolled back, nothing written")
                return 2
            staged.append((r["faculty"], cur.rowcount))
        conn.execute("COMMIT")
    except BaseException:
        conn.execute("ROLLBACK")
        raise
    #: AFTER THE COMMIT. Printed inside the transaction this said
    #: "loom: 4 rows stamped" for four rows a later rollback undid -- the
    #: attempt reported as the result, which this repo has paid for before.
    for faculty, n in staged:
        print(f"  {faculty}: {n} rows stamped (COMMITTED)")
    return 0


# -------------------------------------------------------------------- main


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--db", type=Path, default=DB)
    ap.add_argument("--apply", action="store_true",
                    help="WRITE. Without it this is a dry run and the file is opened read-only.")
    ap.add_argument("--copy-dir", type=Path, default=Path.home() / "bench-archive/190",
                    help="where VACUUM INTO puts the pre-write copy (never under bench/)")
    ap.add_argument("--include-closed", action="store_true",
                    help="the brief's literal population: archived/abandoned/resolved arms too")
    ap.add_argument("--plan-only", action="store_true", help="assert the query plan and exit")
    args = ap.parse_args(argv)

    if not args.db.exists():
        print(f"no such store: {args.db}")
        return 1

    ro = sqlite3.connect(f"file:{args.db}?mode=ro", uri=True)
    ro.execute("PRAGMA busy_timeout = 60000")
    try:
        if args.plan_only:
            return explain(ro)
        print(f"store   {args.db}\nnow     {iso(time.time())}"
              f"\nmode    {'APPLY (will write)' if args.apply else 'DRY RUN (read-only)'}"
              f"\nclosed  {'included' if args.include_closed else 'excluded'}")
        rc = explain(ro)
        if rc:
            print("STOP: the repair's query plan degraded; nothing written")
            return rc
        census(ro, "before")
        planned = plan(ro, args.include_closed)
        show_plan(planned)
        if not args.apply:
            print("\nDRY RUN: nothing written. Re-run with --apply to write.")
            return 0
    finally:
        ro.close()

    vacuum_into(args.db, args.copy_dir)
    rw = sqlite3.connect(str(args.db))
    try:
        print("\n--- write ---")
        rc = apply(rw, planned, args.include_closed)
        if rc:
            return rc
        census(rw, "after")
    finally:
        rw.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
