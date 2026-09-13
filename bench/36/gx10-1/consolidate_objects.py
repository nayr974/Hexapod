#!/usr/bin/env python3
"""Task 36 Part C.3: the one-time object consolidation. ARCHIVE FIRST, AND IT
IS ENFORCED HERE (`bench/35/gx10-1/repair_one_bank.py` is the precedent, and
two of its rules are copied verbatim: `--apply` re-computes the archive's
sha256 itself rather than trusting the argument, and `--dry-run` prints every
count with the query that produced it).

WHAT IS WRONG WITH THE TABLE (gx10-1, read 2026-09-13T21:56Z read-only):

    SELECT COUNT(*), COUNT(DISTINCT label) FROM entities WHERE kind='object';
        662 rows, 26 labels

for a room with ONE shelf and ONE armchair (`context/blocks.py:475-498`, the
00:52Z roster). `object_bearing` answered `found: true, ambiguous: true` with
`n_matches` 23 for `shelf`, 14 for `bottle` and 12 for `armchair` (results 35,
"The route answers today"). The rows are not objects; they are sightings:

  * `ObjectModel._mint` counts from 1 in each PROCESS and the model started
    empty at every start, so each restart minted the room again -- `obj:shelf:1`
    means a different shelf in each process's life;
  * the 4x4 grid cell that matched a re-sighting is a pan tolerance with hard
    edges, so one object that drifted across a boundary forked.

Task 36 C.1 fixes both going forward (a measured bearing-and-size tolerance,
and the model is rehydrated from `entities` at startup). This script is the
history.

WHAT IT DOES, AND WHAT IT REFUSES TO DO.

  0. ARCHIVE. `VACUUM INTO` a copy under `~/bench-archive/36/` and record its
     sha256 BEFORE ANY WRITE, re-computed here.
  1. CLUSTER, per label, by the SAME tolerance the live association now uses
     (`perception.persistence.OBJECT_MATCH_BEARING_RAD`, 1.236 deg, derived in
     `bench/36/gx10-1/tolerance.json` from the detector's own box jitter).
     Greedy from the most salient row outward -- `(confidence, last_seen)`
     descending, RRRobot's own ranking and the route's -- and NOT single-link,
     because single-link chains: at 8 deg of single-link every shelf row on
     this table joins one cluster spanning 91 deg of a 98 deg field, which is
     not one shelf, it is the whole wall.
  2. RETIRE the rest of each cluster into its survivor: `merged_into` -> the
     survivor's key, `retired_reason` -> `object_consolidated_<date>`. **No
     row is deleted** -- "the `entities` rows are NOT deleted, here or
     anywhere" (task 35's repair) -- and no column of a surviving row is
     touched, so the bearing the route answers with is still the bearing
     perception last wrote.
  3. NOTHING ELSE. The size clause of the live rule cannot be applied here:
     the ACL admits no box column, so the table has no size to compare. That
     makes this script's tolerance strictly LOOSER than the live one, which
     is the safe direction for a merge only because the bearing clause is the
     narrow one -- and it is why every proposed merge is printed with the
     bearings and ages behind it, for a human to read before `--apply`.

READ THE DRY RUN BEFORE BELIEVING IT. Task 35's repair was correct in the
abstract and would have deleted six prototypes of Ryan's; what caught it was
running the dry run against the live table and looking hard at the proposal.

RUN IT:

    uv run --no-sync python bench/36/gx10-1/consolidate_objects.py \\
        --db <path> --dry-run --report <path>
    uv run --no-sync python bench/36/gx10-1/consolidate_objects.py \\
        --db <path> --take-archive ~/bench-archive/36/hexapod-pre-36c.db
    uv run --no-sync python bench/36/gx10-1/consolidate_objects.py \\
        --db <path> --archive ~/bench-archive/36/hexapod-pre-36c.db \\
        --sha256 <sha> --apply --report <path>

`--dry-run` is the default and opens the database READ-ONLY.
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import math
import pathlib
import sqlite3
import sys

REPO = pathlib.Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO / "perception" / "src"))

from perception.persistence import (  # noqa: E402
    OBJECT_FORGET_TH,
    OBJECT_MATCH_BEARING_DEG,
    OBJECT_MATCH_BEARING_RAD,
    OBJECT_TTL_S,
)

#: Dated, because it records one run of one consolidation and not a class.
RETIRED_REASON = "object_consolidated_2026-09-13"

#: The writer on the retirement rows. Not `perception.objects`: perception
#: cannot write these two columns at all (the ACL keeps `merged_into` and
#: `retired_reason` off the PERCEPTION grant precisely so a tick cannot undo a
#: retirement), and a row should say which hand wrote it.
WRITER = "task36.consolidate_objects"

COUNT_QUERIES = {
    "object_rows": "SELECT COUNT(*) FROM entities WHERE kind = 'object'",
    "object_labels": ("SELECT COUNT(DISTINCT label) FROM entities "
                      "WHERE kind = 'object'"),
    "live_object_rows": ("SELECT COUNT(*) FROM entities WHERE kind = 'object' "
                         "AND (merged_into IS NULL OR merged_into = '')"),
    "retired_object_rows": ("SELECT COUNT(*) FROM entities WHERE kind = 'object' "
                            "AND merged_into IS NOT NULL AND merged_into <> ''"),
    "object_rows_with_a_bearing": ("SELECT COUNT(*) FROM entities "
                                   "WHERE kind = 'object' AND yaw IS NOT NULL"),
    "shelf_rows": ("SELECT COUNT(*) FROM entities WHERE kind = 'object' "
                   "AND label = 'shelf' AND (merged_into IS NULL OR merged_into = '')"),
    "bottle_rows": ("SELECT COUNT(*) FROM entities WHERE kind = 'object' "
                    "AND label = 'bottle' AND (merged_into IS NULL OR merged_into = '')"),
    "armchair_rows": ("SELECT COUNT(*) FROM entities WHERE kind = 'object' "
                      "AND label = 'armchair' AND (merged_into IS NULL OR merged_into = '')"),
}


def counts(conn: sqlite3.Connection) -> dict[str, dict[str, object]]:
    """Every number this report quotes, with the query that produced it."""
    return {name: {"query": sql, "value": conn.execute(sql).fetchone()[0]}
            for name, sql in COUNT_QUERIES.items()}


def parse_iso(value) -> float | None:
    if not isinstance(value, str) or not value:
        return None
    try:
        return dt.datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None


def persistence_now(confidence, last_seen, now: float) -> float:
    """The reader's forget rule, the same arithmetic
    `console/perception_views._persistence_now` applies."""
    value = float(confidence) if isinstance(confidence, (int, float)) else 0.0
    seen = parse_iso(last_seen)
    if seen is None:
        return max(0.0, min(1.0, value))
    age = max(0.0, now - seen)
    return max(0.0, min(1.0, value) - age / OBJECT_TTL_S)


ROW_SQL = ("SELECT key, label, yaw, confidence, last_seen, ts, merged_into, "
           "retired_reason FROM entities WHERE kind = 'object'")


def plan(conn: sqlite3.Connection, *, now: float,
         tol_rad: float = OBJECT_MATCH_BEARING_RAD,
         seed_order: str = "freshest") -> dict:
    """The clusters and the merges they imply. Reads only."""
    rows = []
    for key, label, yaw, conf, last_seen, ts, merged, retired in conn.execute(ROW_SQL):
        rows.append({"key": key, "label": label, "yaw": yaw, "confidence": conf,
                     "last_seen": last_seen, "ts": ts, "merged_into": merged,
                     "retired_reason": retired,
                     "persistence_now": persistence_now(conf, last_seen, now),
                     "bearing_deg": None if yaw is None else math.degrees(yaw)})

    skipped = {
        "already_retired": [r["key"] for r in rows
                            if (r["merged_into"] or "").strip()],
        "no_bearing": [r["key"] for r in rows
                       if not (r["merged_into"] or "").strip() and r["yaw"] is None],
        "no_label": [r["key"] for r in rows
                     if not (r["merged_into"] or "").strip() and r["yaw"] is not None
                     and not (r["label"] or "").strip()],
    }
    live = [r for r in rows
            if not (r["merged_into"] or "").strip() and r["yaw"] is not None
            and (r["label"] or "").strip()]

    by_label: dict[str, list[dict]] = {}
    for row in live:
        by_label.setdefault(row["label"], []).append(row)

    clusters: list[dict] = []
    for label in sorted(by_label):
        # FRESHEST FIRST, and this is the one thing the dry run against the
        # live table changed. The obvious seed order is the route's own
        # ranking, `(confidence, last_seen)` descending -- and run that way
        # this script proposed 48 merges in which the ABSORBED row was newer
        # than the row it was being retired into, because `confidence` is
        # frozen at whatever a dead process last wrote (a row left at 1.0 by a
        # restart outranks a row perception is keeping up at 0.96 right now).
        # `obj:bottle:14`, last seen 15 seconds before the dry run and
        # currently on the roster, would have been retired into
        # `obj:bottle:1019`, last seen an hour and a half earlier -- and a
        # retired row is invisible to the route and the roster, so a bottle
        # the robot could see would have vanished until the next restart.
        # That is task 35's six prototypes in another table.
        #
        # `(last_seen, confidence)` descending makes the survivor the row the
        # live process is keeping up, which is the row that will go on being
        # written; the invariant below holds it to that.
        if seed_order == "salient":
            # The rejected order, kept runnable so the refusal below can be
            # SEEN to fire rather than believed: `--seed-order salient`.
            key = lambda r: ((r["confidence"] or 0.0),  # noqa: E731
                             parse_iso(r["last_seen"]) or 0.0)
        else:
            key = lambda r: (parse_iso(r["last_seen"]) or 0.0,  # noqa: E731
                             (r["confidence"] or 0.0))
        pool = sorted(by_label[label], key=key, reverse=True)
        while pool:
            seed = pool.pop(0)
            members, rest = [], []
            for other in pool:
                if abs(other["yaw"] - seed["yaw"]) <= tol_rad:
                    members.append(other)
                else:
                    rest.append(other)
            pool = rest
            clusters.append({
                "label": label,
                "survivor": seed,
                "absorbed": members,
                "span_deg": (round(max(abs(m["bearing_deg"] - seed["bearing_deg"])
                                       for m in members), 4) if members else 0.0),
            })

    merges = [{"survivor": c["survivor"]["key"],
               "survivor_bearing_deg": round(c["survivor"]["bearing_deg"], 3),
               "survivor_confidence": c["survivor"]["confidence"],
               "survivor_last_seen": c["survivor"]["last_seen"],
               "label": c["label"],
               "span_deg": c["span_deg"],
               "absorbed": [{"key": m["key"],
                             "bearing_deg": round(m["bearing_deg"], 3),
                             "d_deg": round(m["bearing_deg"]
                                            - c["survivor"]["bearing_deg"], 3),
                             "confidence": m["confidence"],
                             "persistence_now": round(m["persistence_now"], 4),
                             "last_seen": m["last_seen"]}
                            for m in c["absorbed"]]}
              for c in clusters if c["absorbed"]]

    # THE INVARIANT, checked and reported rather than assumed: nothing is
    # retired into a row older than itself. See the seed order above.
    newer_than_survivor = [
        {"absorbed": row["key"], "absorbed_last_seen": row["last_seen"],
         "survivor": merge["survivor"],
         "survivor_last_seen": merge["survivor_last_seen"]}
        for merge in merges for row in merge["absorbed"]
        if (parse_iso(row["last_seen"]) or 0.0)
        > (parse_iso(merge["survivor_last_seen"]) or 0.0)]
    if newer_than_survivor:
        raise SystemExit(
            "refusing to propose a merge that retires a row into an older one: "
            + json.dumps(newer_than_survivor[:5], indent=2))

    located = [r for r in live if r["persistence_now"] >= OBJECT_FORGET_TH]
    located_after = [c for c in clusters
                     if c["survivor"]["persistence_now"] >= OBJECT_FORGET_TH]
    return {
        "tolerance_deg": OBJECT_MATCH_BEARING_DEG,
        "tolerance_rad": tol_rad,
        "rows_read": len(rows),
        "rows_considered": len(live),
        "skipped": {k: {"n": len(v), "keys": v[:20]} for k, v in skipped.items()},
        "clusters": len(clusters),
        "clusters_per_label": {label: sum(1 for c in clusters if c["label"] == label)
                               for label in sorted(by_label)},
        "rows_per_label_before": {label: len(v) for label, v in sorted(by_label.items())},
        "merges": merges,
        "rows_to_retire": sum(len(m["absorbed"]) for m in merges),
        "retired_newer_than_survivor": len(newer_than_survivor),
        "located_rows_before": len(located),
        "located_instances_after": len(located_after),
        "n_matches_before": {label: sum(1 for r in located if r["label"] == label)
                             for label in sorted(by_label)},
        "n_matches_after": {label: sum(1 for c in located_after if c["label"] == label)
                            for label in sorted(by_label)},
    }


def apply_plan(conn: sqlite3.Connection, proposal: dict) -> int:
    """Write `merged_into` and `retired_reason`. No deletes, no other column."""
    stamp = dt.datetime.now(dt.UTC).isoformat(timespec="milliseconds").replace(
        "+00:00", "Z")
    n = 0
    for merge in proposal["merges"]:
        for row in merge["absorbed"]:
            conn.execute(
                "UPDATE entities SET merged_into = ?, retired_reason = ?, "
                "updated_at = ?, writer = ? WHERE key = ?",
                (merge["survivor"], RETIRED_REASON, stamp, WRITER, row["key"]))
            n += conn.total_changes and 1
    conn.commit()
    return n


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
    ap.add_argument("--seed-order", choices=("freshest", "salient"),
                    default="freshest",
                    help="which row of a cluster survives. `salient` is the "
                         "rejected order kept so the invariant can be seen to "
                         "fail; it refuses to produce a plan.")
    ap.add_argument("--now", type=float, default=None,
                    help="epoch seconds to age the rows against (default: now)")
    args = ap.parse_args(argv)

    db = args.db.expanduser()
    if args.take_archive is not None:
        print(json.dumps(archive(db, args.take_archive.expanduser()), indent=2))
        return 0

    # THE GATE, copied from task 35's repair: read-only unless the archive
    # exists AND its sha256 matches the one the caller recorded -- re-computed
    # here, never trusted.
    archive_record = None
    if args.apply:
        if args.archive is None or args.sha256 is None:
            raise SystemExit("--apply needs --archive and --sha256: the archive "
                             "is the undo, and an undo nobody took is not one")
        path = args.archive.expanduser()
        if not path.is_file():
            raise SystemExit(f"no archive at {path}")
        actual = sha256(path)
        if actual != args.sha256:
            raise SystemExit(f"archive sha256 mismatch: {path} is {actual}, "
                             f"--sha256 says {args.sha256}")
        archive_record = {"path": str(path), "sha256": actual,
                          "bytes": str(path.stat().st_size)}

    uri = f"file:{db}" + ("" if args.apply else "?mode=ro")
    conn = sqlite3.connect(uri, uri=True)
    now = args.now if args.now is not None else dt.datetime.now(dt.UTC).timestamp()
    try:
        before = counts(conn)
        proposal = plan(conn, now=now, seed_order=args.seed_order)
        after = None
        if args.apply:
            apply_plan(conn, proposal)
            after = counts(conn)
    finally:
        conn.close()

    report = {
        "at": dt.datetime.now(dt.UTC).isoformat(timespec="milliseconds").replace(
            "+00:00", "Z"),
        "db": str(db),
        "mode": "apply" if args.apply else "dry-run",
        "archive": archive_record,
        "retired_reason": RETIRED_REASON,
        "writer": WRITER,
        "counts_before": before,
        "counts_after": after,
        "plan": proposal,
    }
    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(json.dumps(report, indent=2), encoding="utf-8")

    print(f"# {report['mode']} against {db}")
    print(f"# tolerance {proposal['tolerance_deg']} deg "
          f"({proposal['tolerance_rad']} rad), from bench/36/gx10-1/tolerance.json")
    for name, row in before.items():
        print(f"before  {name:26s} {row['value']:>6}   {row['query']}")
    if after:
        for name, row in after.items():
            print(f"after   {name:26s} {row['value']:>6}   {row['query']}")
    print(f"\nrows considered {proposal['rows_considered']}, clusters "
          f"{proposal['clusters']}, rows to retire {proposal['rows_to_retire']}")
    for kind, entry in proposal["skipped"].items():
        print(f"skipped {kind}: {entry['n']}")
    print("\nlabel                rows -> instances   located rows -> located instances")
    for label, n in proposal["rows_per_label_before"].items():
        print(f"  {label:20s} {n:4d} -> {proposal['clusters_per_label'][label]:3d}"
              f"          {proposal['n_matches_before'][label]:3d} -> "
              f"{proposal['n_matches_after'][label]:3d}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
