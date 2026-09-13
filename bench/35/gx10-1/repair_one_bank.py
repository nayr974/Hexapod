#!/usr/bin/env python3
"""Task 35 Part C.2: the one-time repair. ARCHIVE FIRST, AND IT IS ENFORCED HERE.

WHAT IS WRONG WITH THE TABLE (gx10-1, read at 2026-09-13T10:40Z; every count
below carries the query that produced it, and `--dry-run` prints them all
again against whatever database it is pointed at).

    SELECT count(*) FROM entities WHERE kind='person';                      455
    SELECT count(*) FROM entities WHERE kind='person' AND key LIKE 'anon:%'; 390
    SELECT count(DISTINCT person_key), count(*) FROM face_prototypes;     17 107

against ONE enrolled human. `id:Ryan.face_person_id` is `450ed9`, and that is
the only bank the gallery will ever read for him. Four pids have resolved to
"Ryan":

    SELECT json_extract(json,'$.pid'), count(*) FROM ledger
     WHERE json_extract(json,'$.event') = 'person.identity_resolved' GROUP BY 1;
        450ed9|31   7e02e9|9   bc079e|1   d7c99f|1

so three of his four banks are orphans nothing will ever read, and the other
thirteen anonymous banks belong to pids that never resolved to anybody --
"every phantom bank is a standing chance to match a real person to a ghost"
(rules 5, and results 34's eleven).

WHAT THIS DOES, IN THE ORDER IT DOES IT.

  0. ARCHIVE. `VACUUM INTO` a copy under `~/bench-archive/35/` and record its
     sha256 BEFORE ANY WRITE. `--apply` refuses to run without `--archive` and
     `--sha256`, and re-computes the sha itself rather than trusting the
     argument. The archive is the undo for step 3, which is the only DELETE in
     this system.
  1. MERGE, by the Part C.1 rule and the same code path: for every pid that
     resolved to a labelled person and is not that person's canonical pid,
     `AnonLedger.merge_into` absorbs its prototypes into the canonical bank at
     cos >= `ABSORB_MIN_COS`, `K_PROTOTYPES` by bucket, and retires the pid.
     NO PROTOTYPE OF RYAN'S IS DELETED: every `face_prototypes` row of every
     pid that resolved to him is left exactly where it is -- the merge changes
     which twelve the LEDGER loads, not which rows the table holds -- and the
     surviving twelve are listed in the report.
  2. RETIRE the merged rows: `merged_into` -> the labelled key,
     `retired_reason` -> `merged_into_<key>`. An enrolment-kind write (the ACL
     keeps both columns off perception, so perception cannot clear them on its
     next tick).
  3. CLEAR THE PHANTOM BANKS: every anonymous bank whose pid never resolved to
     a person loses its `face_prototypes` rows and KEEPS its `entities` row,
     with `retired_reason = phantom_bank_2026-09-13`. The 390 anonymous person
     rows are left to the existing 14-day rule.
  4. PUBLISH the retirements into `state.perception.persons.merged`, which is
     what stops the next perception restart rebuilding every one of them --
     `persons_store.LedgerStore.load` reads that map and does not load a
     retired bank. Without step 4 this repair would be undone by the restart
     it lands with, which is exactly how task 34 Part C's merge came undone.

THE ONE DELETE IN THIS SYSTEM, SAID OUT LOUD. `persons_store`'s header records
the standing decision -- "the store's four methods are `get`, `set`, `append`,
`query` ... nobody reaps them; the loader does not load them" -- and
`grep -rn "DELETE FROM" brain/ mind/` returns nothing. Step 3 breaks that
once, deliberately, in a script that is not the store, after an archive whose
sha256 is recorded, because the brief asks for the prototypes REMOVED and not
merely unread: a bank left in the table is a bank a future loader, a future
console query or a hand-written `load_gallery` filter can still reach, and the
harm being removed is the matching surface itself. The `entities` rows are NOT
deleted, here or anywhere.

RUN IT:

    uv run python bench/35/gx10-1/repair_one_bank.py --db <path> --dry-run
    uv run python bench/35/gx10-1/repair_one_bank.py --db <path> \\
        --archive ~/bench-archive/35/hexapod-pre-35c.db --sha256 <sha> --apply

`--dry-run` is the default and opens the database READ-ONLY. It is what
produced the numbers in results 35.
"""

from __future__ import annotations

import argparse
import base64
import datetime as dt
import hashlib
import json
import pathlib
import sqlite3
import sys
from typing import Any

REPO = pathlib.Path(__file__).resolve().parents[3]
for sub in ("brain/src", "perception/src"):
    sys.path.insert(0, str(REPO / sub))

from perception.persons import (  # noqa: E402
    ABSORB_MIN_COS,
    K_PROTOTYPES,
    AnonLedger,
    Person,
    Prototype,
)
from perception.persons_store import (  # noqa: E402
    PERSONS_STATE_KEY,
    parse_bucket,
    parse_iso,
    person_entity_key,
    pid_from_entity_key,
    vector_bytes,
    vector_from_bytes,
)

#: The value written on an anonymous bank that never resolved to anybody.
#: Dated, because it records one run of one repair and not a standing class.
PHANTOM_REASON = "phantom_bank_2026-09-13"

#: `writer` on every row this script touches. Not `perception.persons` and not
#: `brain.tools.enrolment`: a reader asking "who wrote this" must land on the
#: repair, which is a thing that ran once, and not on a process that runs
#: every minute.
WRITER = "task35.repair_one_bank"

RESOLVED_EVENT = "person.identity_resolved"


# ---------------------------------------------------------------- reading


def read_rows(conn: sqlite3.Connection, sql: str, params: tuple = ()) -> list[dict]:
    conn.row_factory = sqlite3.Row
    return [dict(r) for r in conn.execute(sql, params).fetchall()]


def counts(conn: sqlite3.Connection) -> dict[str, Any]:
    """Every number this report quotes, with the query that produced it."""
    q = {
        "person_rows": "SELECT count(*) FROM entities WHERE kind = 'person'",
        "anon_rows": ("SELECT count(*) FROM entities WHERE kind = 'person' "
                      "AND key LIKE 'anon:%'"),
        "tr_rows": ("SELECT count(*) FROM entities WHERE kind = 'person' "
                    "AND key LIKE 'tr:%'"),
        "labelled_rows": ("SELECT count(*) FROM entities WHERE kind = 'person' "
                          "AND label IS NOT NULL AND label <> ''"),
        "banks": "SELECT count(DISTINCT person_key) FROM face_prototypes",
        "prototypes": "SELECT count(*) FROM face_prototypes",
    }
    # `retired_reason` arrives with migration 0015, which is applied when the
    # store is next OPENED by the brain -- so a --dry-run against a database
    # the new brain has not opened yet must not assume the column. Its absence
    # is reported rather than crashed on, because it is the one thing the
    # orchestrator has to sequence: the migration lands with the restart, and
    # `--apply` opens through `Store.open`, which applies it.
    has_reason = any(c["name"] == "retired_reason"
                     for c in read_rows(conn, "PRAGMA table_info(entities)"))
    if has_reason:
        q["retired_rows"] = ("SELECT count(*) FROM entities WHERE "
                             "COALESCE(merged_into, '') <> '' "
                             "OR COALESCE(retired_reason, '') <> ''")
    else:
        q["merged_rows"] = ("SELECT count(*) FROM entities "
                            "WHERE COALESCE(merged_into, '') <> ''")
    out = {name: {"value": conn.execute(sql).fetchone()[0], "query": sql}
           for name, sql in q.items()}
    out["has_retired_reason_column"] = {
        "value": has_reason,
        "query": "PRAGMA table_info(entities) -- migration 0015"}
    return out


def resolved_pids(conn: sqlite3.Connection) -> dict[str, str]:
    """`pid -> the label it resolved to`, from the ledger's own rows.

    This is the brief's "whose pid never resolved to a person", asked of the
    only thing that recorded it: `person.identity_resolved`, which
    `people.PeopleModel._bind` emits when a live track's key migrates up to
    `id:<name>`. A pid with no such row never resolved to anybody, whatever
    its bank looks like.

    A pid that is the `face_person_id` of a LABELLED row counts too, even with
    no event: that is the enrolment tool's own statement about whose bank it
    is, and it is what `gallery.load_gallery` joins on.

    WIDENED 2026-09-13T20:52Z, in the window, by the dry run against the live
    table -- and this is the one change that stops the repair breaking the
    brief's hardest rule. `anon:f1d0c1` holds 6 prototypes and has NO
    `person.identity_resolved` row, so the first plan classed it a phantom and
    would have DELETED it; but the ledger also holds
    `{"event": "person.leave", "key": "id:Ryan", "identity": "Ryan",
      "pid": "f1d0c1"}` at 2026-09-13T20:29:59.708Z. Part C's `_rekeyed` path
    changes the pid under a row that is ALREADY `id:<name>`, and a re-mint
    under a known row emits no fresh identity_resolved -- the name never
    "resolved" again because it was never lost. So the question is asked of
    every perception row that carries both a pid and an identity, not of one
    event name: "did this pid ever appear under a labelled identity", which is
    what the brief means by resolved and what identity_resolved only
    approximates.
    """
    sql = ("SELECT DISTINCT json_extract(json, '$.pid') AS pid, "
           "json_extract(json, '$.identity') AS identity FROM ledger "
           "WHERE source = 'perception' "
           "AND json_extract(json, '$.pid') IS NOT NULL "
           "AND json_extract(json, '$.identity') IS NOT NULL "
           "AND json_extract(json, '$.identity') <> ''")
    out: dict[str, str] = {}
    for row in read_rows(conn, sql):
        pid, identity = row.get("pid"), row.get("identity")
        if pid and identity:
            out[str(pid)] = str(identity)
    for row in read_rows(conn, "SELECT key, label, face_person_id FROM entities "
                               "WHERE kind = 'person' AND label IS NOT NULL "
                               "AND label <> ''"):
        pid = str(row.get("face_person_id") or "").strip()
        if pid:
            out.setdefault(pid, str(row["label"]))
    return out


def canonical_pids(conn: sqlite3.Connection) -> dict[str, tuple[str, str]]:
    """`label -> (entity key, canonical pid)` for every named, live row.

    The canonical pid is `entities.face_person_id` on the row that carries the
    name, because that is the only thing `gallery.load_gallery` will look at:
    migration 0012 fixed the bank at `anon:<pid>` for ever and moved the JOIN
    instead. A bank nothing reads is not a bank.
    """
    out: dict[str, tuple[str, str]] = {}
    for row in read_rows(conn, "SELECT key, label, face_person_id FROM entities "
                               "WHERE kind = 'person' AND label IS NOT NULL "
                               "AND label <> '' AND COALESCE(merged_into,'') = '' "
                               "ORDER BY key ASC"):
        pid = str(row.get("face_person_id") or "").strip()
        if pid:
            out.setdefault(str(row["label"]).strip().casefold(),
                           (str(row["key"]), pid))
    return out


def load_banks(conn: sqlite3.Connection) -> dict[str, list[Prototype]]:
    """Every bank in the table, as the ledger's own objects.

    No 14-day filter: the repair looks at what is THERE, not at what the next
    loader would read. A bank the loader already refuses is still a row that
    has to be accounted for in the before/after counts.
    """
    banks: dict[str, list[Prototype]] = {}
    for row in read_rows(conn, "SELECT person_key, prototype_index, embedding, "
                               "bucket, quality, first_seen, last_seen "
                               "FROM face_prototypes "
                               "ORDER BY person_key ASC, prototype_index ASC"):
        vector = vector_from_bytes(row["embedding"])
        if vector is None:
            continue
        ts = parse_iso(row.get("first_seen")) or 0.0
        quality = row.get("quality")
        banks.setdefault(str(row["person_key"]), []).append(Prototype(
            bucket=parse_bucket(row.get("bucket")), vector=vector, ts=ts,
            quality=None if quality is None else float(quality)))
    return banks


# ---------------------------------------------------------------- planning


def _fingerprint(proto: Prototype) -> str:
    """A short, stable name for one prototype, for the report.

    It is the blake2b of the exact 2048 bytes the column holds, so "which
    twelve survived" can be checked against the archive without a cosine and
    without printing a vector. `first_seen` is carried beside it because that
    is what a human recognises the crop by.
    """
    blob = vector_bytes(proto.vector) or b""
    return hashlib.blake2b(blob, digest_size=6).hexdigest()


def plan(conn: sqlite3.Connection) -> dict[str, Any]:
    """What the repair would do, computed and returned without writing."""
    banks = load_banks(conn)
    resolved = resolved_pids(conn)
    canonical = canonical_pids(conn)

    ledger = AnonLedger()
    seen_wall = {}
    for row in read_rows(conn, "SELECT person_key, max(last_seen) AS last_seen "
                               "FROM face_prototypes GROUP BY person_key"):
        seen_wall[str(row["person_key"])] = parse_iso(row.get("last_seen")) or 0.0
    for key, protos in banks.items():
        pid = pid_from_entity_key(key)
        if pid is None:
            continue
        ledger.persons[pid] = Person(pid=pid, prototypes=list(protos),
                                     first_seen=min(p.ts for p in protos),
                                     last_seen=seen_wall.get(key, 0.0))

    before = {pid: [_fingerprint(p) for p in person.prototypes]
              for pid, person in ledger.persons.items()}
    #: Every prototype in the table by fingerprint, so a displaced one can be
    #: written out in full. See `displaced_vectors` below.
    by_fingerprint = {_fingerprint(p): p
                      for person in ledger.persons.values()
                      for p in person.prototypes}

    merges: list[dict[str, Any]] = []
    for pid in sorted(ledger.persons):
        label = resolved.get(pid)
        if not label:
            continue
        owner = canonical.get(label.strip().casefold())
        if owner is None:
            merges.append({"pid": pid, "into": None, "label": label,
                           "skipped": "no live labelled row carries a "
                                      "face_person_id for this name"})
            continue
        owner_key, keep_pid = owner
        if keep_pid == pid:
            continue
        record = ledger.merge_into(keep_pid, pid, now=0.0)
        if record is None:  # pragma: no cover - pid is in the ledger by construction
            continue
        record.update({"label": label, "owner_key": owner_key,
                       "retired_reason": f"merged_into_{owner_key}"})
        merges.append(record)

    # Everything still anonymous and unresolved after the merges: the phantoms.
    phantoms = []
    for pid in sorted(ledger.persons):
        if pid in resolved or pid in {m.get("into") for m in merges}:
            continue
        if pid in canonical_pid_set(canonical):
            continue
        phantoms.append({"pid": pid, "key": person_entity_key(pid),
                         "prototypes": len(ledger.persons[pid].prototypes),
                         "retired_reason": PHANTOM_REASON})

    kept: dict[str, list[dict[str, Any]]] = {}
    for m in merges:
        keep_pid = m.get("into")
        if not keep_pid or keep_pid not in ledger.persons:
            continue
        kept[keep_pid] = [
            {"fingerprint": _fingerprint(p), "bucket": list(p.bucket),
             "quality": p.quality,
             "first_seen": iso_or_none(p.ts),
             "was": "kept" if _fingerprint(p) in before.get(keep_pid, ())
                    else "absorbed"}
            for p in ledger.persons[keep_pid].prototypes]
    displaced = {
        keep: sorted(set(before.get(keep, ())) - {row["fingerprint"] for row in rows})
        for keep, rows in kept.items()}
    return {
        "before": counts(conn),
        "resolved_pids": resolved,
        "canonical": {k: list(v) for k, v in canonical.items()},
        "merges": merges,
        "phantom_banks": phantoms,
        "phantom_prototypes": sum(p["prototypes"] for p in phantoms),
        "surviving_banks": kept,
        "displaced": displaced,
        # THE BRIEF ASKS FOR TWO THINGS THAT CANNOT BOTH BE LITERALLY TRUE,
        # and this key is the answer to the half that would otherwise be lost.
        # "The bank keeps its best twelve by bucket" and "no prototype of
        # Ryan's is deleted" are the same sentence in Part C.2; a full bank
        # absorbing into a full bank replaces by bucket and evicts the most
        # redundant, by the absorb rule C.1 says to use, so some of the twelve
        # that were there are not among the twelve that remain. Nothing of
        # Ryan's is deleted from the TABLE -- every row of every pid that
        # resolved to him is left where it is -- but the `anon:450ed9` slots
        # are rewritten, so the displaced vectors are written out here IN FULL
        # (base64 of the exact 2048 bytes) and are recoverable from this
        # report alone, without the archive.
        "displaced_vectors": {
            keep: [{"fingerprint": f,
                    "bucket": list(by_fingerprint[f].bucket),
                    "quality": by_fingerprint[f].quality,
                    "first_seen": iso_or_none(by_fingerprint[f].ts),
                    "embedding_b64": base64.b64encode(
                        vector_bytes(by_fingerprint[f].vector) or b"").decode()}
                   for f in fingerprints if f in by_fingerprint]
            for keep, fingerprints in displaced.items()},
        "ledger": ledger,
    }


def canonical_pid_set(canonical: dict[str, tuple[str, str]]) -> set[str]:
    return {pid for _key, pid in canonical.values()}


def iso_or_none(epoch: float) -> str | None:
    if not epoch:
        return None
    return (dt.datetime.fromtimestamp(epoch, dt.UTC)
            .isoformat(timespec="milliseconds").replace("+00:00", "Z"))


# ---------------------------------------------------------------- applying


def apply(db: pathlib.Path, result: dict[str, Any]) -> dict[str, Any]:
    """Write the plan. Only reached once the archive has been verified."""
    from brain.store import Store

    ledger: AnonLedger = result["ledger"]
    done: dict[str, Any] = {"slots_written": 0, "prototypes_deleted": 0,
                            "rows_retired": 0}
    with Store.open(db) as store:
        conn = store._conn  # noqa: SLF001 -- the one DELETE; see the header
        now_iso = dt.datetime.now(dt.UTC).isoformat(
            timespec="milliseconds").replace("+00:00", "Z")

        # 1 + 2. the surviving banks, then the tombstones on what fed them.
        for keep_pid, rows in result["surviving_banks"].items():
            person = ledger.persons[keep_pid]
            key = person_entity_key(keep_pid)
            for index, proto in enumerate(person.prototypes[:K_PROTOTYPES]):
                blob = vector_bytes(proto.vector)
                if blob is None:  # pragma: no cover - the table's own CHECK
                    continue
                store.set("face_prototypes", f"{key}#{index}", {
                    "person_key": key, "prototype_index": index,
                    "embedding": blob,
                    "bucket": ",".join(str(int(v)) for v in proto.bucket),
                    "quality": proto.quality,
                    "first_seen": iso_or_none(proto.ts) or now_iso,
                    "last_seen": now_iso,
                }, writer=WRITER)
                done["slots_written"] += 1
            # A shorter surviving bank than the row count would leave the tail
            # of the old bank behind under the same key. There is no delete in
            # the store, so the tail is removed the same way step 3 removes a
            # phantom's rows -- and it is the SAME PERSON's key, so nothing of
            # anyone else's is touched.
            conn.execute("DELETE FROM face_prototypes WHERE person_key = ? "
                         "AND prototype_index >= ?", (key, len(rows)))

        for merge in result["merges"]:
            if merge.get("skipped") or not merge.get("into"):
                continue
            store.set("entities", person_entity_key(merge["pid"]), {
                "kind": "person",
                "merged_into": merge["owner_key"],
                "retired_reason": merge["retired_reason"],
            }, writer=WRITER)
            done["rows_retired"] += 1

        # 3. the phantom banks: prototypes removed, the row kept.
        for phantom in result["phantom_banks"]:
            cur = conn.execute("DELETE FROM face_prototypes WHERE person_key = ?",
                               (phantom["key"],))
            done["prototypes_deleted"] += cur.rowcount or 0
            store.set("entities", phantom["key"], {
                "kind": "person", "retired_reason": PHANTOM_REASON,
            }, writer=WRITER)
            done["rows_retired"] += 1

        # 4. publish, so the restart does not undo all of the above.
        row = store.get("state", PERSONS_STATE_KEY) or {}
        payload = dict(row.get("json") or {}) if isinstance(row, dict) else {}
        merged = dict(payload.get("merged") or {})
        for merge in result["merges"]:
            if merge.get("skipped") or not merge.get("into"):
                continue
            merged[merge["pid"]] = {"pid": merge["pid"], "into": merge["into"],
                                    "absorbed": merge["absorbed"],
                                    "refused": merge["refused"],
                                    "by": WRITER}
        for phantom in result["phantom_banks"]:
            merged[phantom["pid"]] = {"pid": phantom["pid"], "into": None,
                                      "retired_reason": PHANTOM_REASON,
                                      "by": WRITER}
        payload["merged"] = merged
        payload.setdefault("version", 1)
        payload["ts"] = now_iso
        store.set("state", PERSONS_STATE_KEY, {"json": payload}, writer=WRITER)

        done["after"] = counts(conn)
    return done


def archive(db: pathlib.Path, into: pathlib.Path) -> dict[str, str]:
    """`VACUUM INTO` a copy and hash it. Nothing is written to `db`."""
    into.parent.mkdir(parents=True, exist_ok=True)
    if into.exists():
        raise SystemExit(f"refusing to overwrite an existing archive: {into}")
    src = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    try:
        src.execute("VACUUM INTO ?", (str(into),))
    finally:
        src.close()
    return {"path": str(into), "sha256": sha256(into),
            "bytes": str(into.stat().st_size)}


def sha256(path: pathlib.Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


# ---------------------------------------------------------------- the CLI


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--db", required=True, type=pathlib.Path)
    ap.add_argument("--apply", action="store_true",
                    help="write. Requires --archive and --sha256.")
    ap.add_argument("--dry-run", action="store_true", default=None)
    ap.add_argument("--archive", type=pathlib.Path,
                    help="an existing VACUUM INTO copy, already taken")
    ap.add_argument("--take-archive", type=pathlib.Path,
                    help="take the archive now, print its sha256, and stop")
    ap.add_argument("--sha256", help="the archive's sha256, as recorded")
    ap.add_argument("--report", type=pathlib.Path)
    args = ap.parse_args(argv)

    db = args.db.expanduser()
    if args.take_archive is not None:
        print(json.dumps(archive(db, args.take_archive.expanduser()), indent=2))
        return 0

    # THE GATE. Read-only unless the archive exists AND its sha256 matches the
    # one the caller recorded -- re-computed here, never trusted.
    if args.apply:
        if args.archive is None or args.sha256 is None:
            raise SystemExit("--apply needs --archive and --sha256: the archive "
                             "precedes every write to the table (task 35 rules)")
        arc = args.archive.expanduser()
        if not arc.exists():
            raise SystemExit(f"no archive at {arc}")
        actual = sha256(arc)
        if actual != args.sha256:
            raise SystemExit(f"archive sha256 is {actual}, not {args.sha256}")

    uri = f"file:{db}?mode=ro" if not args.apply else f"file:{db}"
    conn = sqlite3.connect(uri, uri=True)
    try:
        result = plan(conn)
    finally:
        conn.close()

    report = {
        "at": dt.datetime.now(dt.UTC).isoformat(timespec="milliseconds")
              .replace("+00:00", "Z"),
        "db": str(db),
        "applied": bool(args.apply),
        "absorb_min_cos": ABSORB_MIN_COS,
        "k_prototypes": K_PROTOTYPES,
        **{k: v for k, v in result.items() if k != "ledger"},
    }
    if args.apply:
        report["archive"] = {"path": str(args.archive), "sha256": args.sha256}
        report["applied_result"] = apply(db, result)

    text = json.dumps(report, indent=2, default=str)
    if args.report:
        args.report.expanduser().write_text(text + "\n", encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
