#!/usr/bin/env python3
"""Brief 831: the first run of the object expiry, once, by hand, engine down.

personality.md 2.1, on Ryan's word: "unless objects can be consistantly
identified they should truely expire and be deleted". The nightly leg
`objects_expiry` (`mind/objects_expiry.py`) deletes an object row that was
seen on no note day after the one it was made on, made more than
`objects.unseen_expire_days` (7) note days before, and referred to by nothing.
Its backlog on gx10-1 is about 375k rows, a bulk write to the NVMe, so it is
not the night's (`objects_expiry.NIGHT_MAX` refuses it): it is this tool's,
once, in an engine-down window, and the leg takes over after it.

THE RULE IS THE LEG'S, SPELLED AGAIN: this file is STDLIB ONLY so its dry run
can be piped to gx10-1 before the code lands there
(`ssh ryan@192.168.88.1 'python3 - --json' < tools/repair_831_object_expiry.py`).
`tests/rules/test_831_*` holds its plan equal to the leg's on one store.
Person rows are never read for deletion: every read and every delete names
`kind = 'object'`.

DRY RUN IS THE DEFAULT and opens the store read-only (`mode=ro`). It reads
`state` whole (a few thousand rows), the ledger rows those cite by id, the
newest 1000 object rows by `last_seen` (an index range), then the object rows
in rowid chunks (`kind = ? AND rowid BETWEEN ? AND ?`, a SEARCH of
`entities_kind`). It prints the delete and keep counts by label (the top 20
and the total), the kept counts by reason and by referrer kind, the crop
files and bytes that would go (counted, never read), and the page count.

`--apply --expect N` re-plans on the writable store and refuses unless the
live count equals N; then deletes in chunks of `CHUNK` rows, each its own
`BEGIN IMMEDIATE` and each row compared with what was read (`ts`,
`last_seen`, `kind`), yielding `YIELD_S` between chunks; removes the crops;
writes one ledger row (source `becoming`, event `objects.expired_unseen`,
`first_run`: not a source the recall index takes); and prints `page_count`
before and after. NO VACUUM. BEFORE the first delete it folds every planned
row's label into the kept record `state.mind.objects.label_seen` (the leg's
`fold`), so no label reads as new once its rows are gone.

USAGE
    tools/repair_831_object_expiry.py [--db PATH] [--crops-dir DIR] [--day YYYY-MM-DD]
                                      [--days N] [--json] [--apply --expect N]
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import pathlib
import re
import sqlite3
import sys
import time
from collections import Counter
from zoneinfo import ZoneInfo

DB = pathlib.Path.home() / ".local/share/hexapod/hexapod.db"
WRITER = "tools.repair_831_object_expiry"
LEDGER_SOURCE = "becoming"
LABEL_SEEN_KEY = "mind.objects.label_seen"
LEDGER_EVENT = "objects.expired_unseen"
TZ = "America/Vancouver"
NOTE_DAY_START_HOUR = 4
KIND = "object"
KNOB = "objects.unseen_expire_days"
EXPIRE_DAYS, EXPIRE_DAYS_MIN, EXPIRE_DAYS_MAX = 7, 3, 365
REHYDRATE_LIMIT = 1000
NAMES_STATE_KEY = "perception.objects.names"
ROOM_STATE_KEY = "room_now"
CROPS_DIR_ENV = "PERCEPTION_THING_CROPS_DIR"
CROPS_DEFAULT_DIR = "~/bench-archive/perception/things"
CROPS_SIDECAR = "crops.jsonl"
READ_CHUNK = 20_000
CHUNK = 2_000
YIELD_S = 0.05
TOP = 20
_DAY = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_KEY = re.compile(r"^obj:.+:\d+$")


def epoch(value):
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return float(value)
    if isinstance(value, str) and value:
        try:
            parsed = dt.datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
        except ValueError:
            return None
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=dt.UTC)
        return parsed.timestamp()
    return None


def iso(ts: float) -> str:
    return dt.datetime.fromtimestamp(ts, dt.UTC).isoformat(
        timespec="milliseconds").replace("+00:00", "Z")


def note_day_of(ts: float, tz: str = TZ) -> dt.date:
    local = dt.datetime.fromtimestamp(ts, ZoneInfo(tz))
    return (local - dt.timedelta(hours=NOTE_DAY_START_HOUR)).date()


def cutoff_for(day: dt.date, days: int, tz: str = TZ) -> float:
    d = day - dt.timedelta(days=int(days))
    start = dt.datetime(d.year, d.month, d.day, tzinfo=ZoneInfo(tz)) \
        + dt.timedelta(hours=NOTE_DAY_START_HOUR)
    return start.timestamp()


def referrer_kind(state_key: str) -> str:
    if state_key == NAMES_STATE_KEY:
        return "names"
    if state_key == ROOM_STATE_KEY:
        return "room_now"
    if state_key.startswith("curiosity."):
        return "curiosity"
    for word in ("agenda", "page", "taste"):
        if any(part.startswith(word) for part in state_key.split(".")):
            return word
    return "state"


def _walk(value, keys: set, cites: set) -> None:
    if isinstance(value, str):
        if _KEY.match(value):
            keys.add(value)
        return
    if isinstance(value, dict):
        if value.get("table") == "ledger":
            cid = value.get("id")
            if isinstance(cid, int) and not isinstance(cid, bool):
                cites.add(cid)
        for name, inner in value.items():
            if isinstance(name, str) and _KEY.match(name):
                keys.add(name)
            _walk(inner, keys, cites)
        return
    if isinstance(value, list):
        for inner in value:
            _walk(inner, keys, cites)


def _loads(text):
    try:
        return json.loads(text) if isinstance(text, str) else None
    except ValueError:
        return None


def expire_days(conn: sqlite3.Connection) -> int:
    row = conn.execute("SELECT value FROM knobs WHERE key = ?", (KNOB,)).fetchone()
    value = None if row is None else row[0]
    if value is None or isinstance(value, bool):
        return EXPIRE_DAYS
    try:
        number = float(value)
    except (TypeError, ValueError):
        return EXPIRE_DAYS
    if number != number or number in (float("inf"), float("-inf")):
        return EXPIRE_DAYS
    return int(min(EXPIRE_DAYS_MAX, max(EXPIRE_DAYS_MIN, round(number))))


def referrers(conn: sqlite3.Connection) -> dict[str, str]:
    """The leg's `referrers`, read with SQL."""
    out: dict[str, str] = {}
    cited: dict[int, str] = {}
    for key, body in conn.execute("SELECT key, json FROM state"):
        kind = referrer_kind(str(key))
        keys: set = set()
        cites: set = set()
        _walk(_loads(body), keys, cites)
        for k in keys:
            out.setdefault(k, kind)
        for c in cites:
            cited.setdefault(c, kind)
    ids = sorted(cited)
    for at in range(0, len(ids), 500):
        part = ids[at:at + 500]
        sql = f"SELECT id, json FROM ledger WHERE id IN ({','.join('?' * len(part))})"
        for rid, body in conn.execute(sql, part):
            keys = set()
            _walk(_loads(body), keys, set())
            for k in keys:
                out.setdefault(k, cited[int(rid)])
    for (key,) in conn.execute(
            "SELECT key FROM entities WHERE kind = ? ORDER BY last_seen DESC LIMIT ?",
            (KIND, REHYDRATE_LIMIT)):
        out.setdefault(str(key), "perception")
    return out


def judge(row: dict, cutoff: float, referred: dict, tz: str = TZ) -> str:
    """The leg's `judge`."""
    made = epoch(row.get("ts"))
    if made is None or made >= cutoff:
        return "young"
    last = epoch(row.get("last_seen"))
    if last is None:
        return "unknown"
    if not (last <= made or note_day_of(last, tz) == note_day_of(made, tz)):
        return "seen_later"
    kind = referred.get(str(row.get("key")))
    if kind is not None:
        return f"referred:{kind}"
    return "delete"


def plan(conn: sqlite3.Connection, day: dt.date, days: int | None = None,
         tz: str = TZ) -> dict:
    days = expire_days(conn) if days is None else int(days)
    cutoff = cutoff_for(day, days, tz)
    referred = referrers(conn)
    lo, hi = conn.execute("SELECT min(rowid), max(rowid) FROM entities WHERE kind = ?",
                          (KIND,)).fetchone()
    rows: list[dict] = []
    merged: set[str] = set()
    if lo is not None:
        for start in range(int(lo), int(hi) + 1, READ_CHUNK):
            for rid, key, label, ts, last, into in conn.execute(
                    "SELECT rowid, key, label, ts, last_seen, merged_into FROM entities "
                    "WHERE kind = ? AND rowid BETWEEN ? AND ?",
                    (KIND, start, start + READ_CHUNK - 1)):
                rows.append({"rowid": rid, "key": key, "label": label, "ts": ts,
                             "last_seen": last})
                if into:
                    merged.add(str(into))
    for key in merged:
        referred.setdefault(key, "merged_into")
    delete: list[dict] = []
    keep_by_label: Counter = Counter()
    kept: Counter = Counter()
    for row in rows:
        verdict = judge(row, cutoff, referred, tz)
        if verdict == "delete":
            delete.append(row)
        else:
            kept[verdict] += 1
            keep_by_label[str(row.get("label") or "")] += 1
    return {"day": day.isoformat(), "expire_days": days, "cutoff": iso(cutoff),
            "objects": len(rows), "delete": delete, "would_delete": len(delete),
            "delete_by_label": Counter(str(r.get("label") or "") for r in delete),
            "keep_by_label": keep_by_label, "kept": kept,
            "referred": Counter(v.split(":", 1)[1] for v in kept.elements()
                                if v.startswith("referred:"))}


def crops(root: pathlib.Path, keys, cutoff: float, *, apply: bool) -> dict:
    """The leg's `drop_crops`."""
    wanted = set(keys)
    out = {"files": 0, "bytes": 0, "days": 0}
    if not wanted or not root.is_dir():
        return out
    last = dt.datetime.fromtimestamp(cutoff, dt.UTC).date().isoformat()
    for day in sorted(p for p in root.iterdir() if p.is_dir() and _DAY.match(p.name)):
        if day.name > last or not (day / CROPS_SIDECAR).is_file():
            continue
        keep, hit = [], 0
        with open(day / CROPS_SIDECAR, encoding="utf-8") as handle:
            for line in handle:
                meta = _loads(line)
                if not isinstance(meta, dict) or meta.get("thing_key") not in wanted:
                    keep.append(line)
                    continue
                hit += 1
                name = str(meta.get("file") or "")
                path = day / name
                if not name or "/" in name or not path.is_file():
                    continue
                out["files"] += 1
                out["bytes"] += path.stat().st_size
                if apply:
                    path.unlink()
        if hit:
            out["days"] += 1
            if apply:
                fresh = day / (CROPS_SIDECAR + ".831")
                with open(fresh, "w", encoding="utf-8") as handle:
                    handle.writelines(keep)
                os.chmod(fresh, 0o600)
                os.replace(fresh, day / CROPS_SIDECAR)
    return out


def fold(record, rows, deleted=None) -> dict:
    """The leg's `fold`."""
    labels: dict = {}
    old = record.get("labels") if isinstance(record, dict) else None
    for label, rec in (old or {}).items():
        if isinstance(rec, dict):
            labels[str(label)] = dict(rec)
    for row in rows:
        label = str(row.get("label") or "")
        if not label:
            continue
        rec = labels.setdefault(label, {"first_ts": None, "last_seen": None, "deleted": 0})
        first, last = epoch(row.get("ts")), epoch(row.get("last_seen"))
        have_first, have_last = epoch(rec.get("first_ts")), epoch(rec.get("last_seen"))
        if first is not None and (have_first is None or first < have_first):
            rec["first_ts"] = iso(first)
        last = last if last is not None else first
        if last is not None and (have_last is None or last > have_last):
            rec["last_seen"] = iso(last)
    for label, n in (deleted or {}).items():
        if label in labels:
            labels[label]["deleted"] = int(labels[label].get("deleted") or 0) + int(n)
    return {"labels": dict(sorted(labels.items()))}


def fold_into(conn: sqlite3.Connection, rows, deleted=None) -> dict:
    """Read, fold and write the kept record in one transaction."""
    conn.execute("BEGIN IMMEDIATE")
    try:
        got = conn.execute("SELECT json FROM state WHERE key = ?", (LABEL_SEEN_KEY,)).fetchone()
        after = fold(_loads(got[0]) if got else None, rows, deleted)
        now = iso(time.time())
        conn.execute(
            "INSERT INTO state (key, ts, updated_at, writer, json) VALUES (?, ?, ?, ?, ?) "
            "ON CONFLICT(key) DO UPDATE SET updated_at = excluded.updated_at, "
            "writer = excluded.writer, json = excluded.json",
            (LABEL_SEEN_KEY, now, now, WRITER, json.dumps(after)))
        conn.execute("COMMIT")
    except BaseException:
        if conn.in_transaction:
            conn.execute("ROLLBACK")
        raise
    return after


def pages(conn: sqlite3.Connection) -> dict:
    return {"page_count": conn.execute("PRAGMA page_count").fetchone()[0],
            "freelist_count": conn.execute("PRAGMA freelist_count").fetchone()[0],
            "page_size": conn.execute("PRAGMA page_size").fetchone()[0]}


def apply_plan(conn: sqlite3.Connection, found: dict, *, sleep=time.sleep) -> list[str]:
    """Compare-and-delete in chunks, each its own transaction."""
    gone: list[str] = []
    rows = found["delete"]
    for at in range(0, len(rows), CHUNK):
        conn.execute("BEGIN IMMEDIATE")
        try:
            for row in rows[at:at + CHUNK]:
                cur = conn.execute(
                    "DELETE FROM entities WHERE key = ? AND kind = ? AND ts IS ? "
                    "AND last_seen IS ?", (row["key"], KIND, row["ts"], row["last_seen"]))
                if cur.rowcount == 1:
                    gone.append(str(row["key"]))
            conn.execute("COMMIT")
        except BaseException:
            if conn.in_transaction:
                conn.execute("ROLLBACK")
            raise
        sleep(YIELD_S)
    return gone


def summary(found: dict, crop: dict) -> dict:
    return {
        "day": found["day"], "expire_days": found["expire_days"],
        "cutoff": found["cutoff"], "objects": found["objects"],
        "would_delete": found["would_delete"],
        "would_keep": found["objects"] - found["would_delete"],
        "delete_by_label_top": dict(found["delete_by_label"].most_common(TOP)),
        "delete_labels": len(found["delete_by_label"]),
        "keep_by_label_top": dict(found["keep_by_label"].most_common(TOP)),
        "keep_labels": len(found["keep_by_label"]),
        "kept_by_reason": dict(sorted(found["kept"].items())),
        "referred_by_kind": dict(sorted(found["referred"].items())),
        "referred_total": sum(found["referred"].values()),
        "crops": crop,
    }


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--db", type=pathlib.Path, default=DB)
    ap.add_argument("--crops-dir", type=pathlib.Path,
                    default=pathlib.Path(os.environ.get(CROPS_DIR_ENV) or CROPS_DEFAULT_DIR)
                    .expanduser())
    ap.add_argument("--day", help="the leg's note day (default: the note day now)")
    ap.add_argument("--days", type=int, help="the setting (default: the knob row)")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--expect", type=int)
    a = ap.parse_args(argv)
    now = time.time()
    day = dt.date.fromisoformat(a.day) if a.day else note_day_of(now)
    if a.apply and a.expect is None:
        print("--apply needs --expect N (the dry run's would_delete)", file=sys.stderr)
        return 2
    if not a.apply:
        conn = sqlite3.connect(f"file:{a.db}?mode=ro", uri=True)
        try:
            found = plan(conn, day, a.days)
            crop = crops(a.crops_dir, (r["key"] for r in found["delete"]),
                         epoch(found["cutoff"]) or 0.0, apply=False)
            out = {"mode": "dry-run", "read_at": iso(now), **summary(found, crop),
                   **pages(conn)}
        finally:
            conn.close()
        print(json.dumps(out, indent=None if a.json else 1))
        return 0
    conn = sqlite3.connect(str(a.db), isolation_level=None)
    try:
        conn.execute("PRAGMA busy_timeout = 30000")
        before = pages(conn)
        found = plan(conn, day, a.days)
        if found["would_delete"] != a.expect:
            print(f"REFUSED: the live count is {found['would_delete']}, the dry run was "
                  f"{a.expect}; nothing was deleted", file=sys.stderr)
            return 3
        fold_into(conn, found["delete"])
        gone = apply_plan(conn, found)
        crop = crops(a.crops_dir, gone, epoch(found["cutoff"]) or 0.0, apply=True)
        labels = Counter(str(r.get("label") or "") for r in found["delete"]
                         if str(r["key"]) in set(gone))
        kept_labels = fold_into(conn, [], dict(labels))
        row = {"event": LEDGER_EVENT, "first_run": True, "brief": "831", "ok": True,
               "day": found["day"], "expire_days": found["expire_days"],
               "cutoff": found["cutoff"], "deleted": len(gone),
               "by_label": dict(labels.most_common()), "kept": dict(found["kept"]),
               "moved": found["would_delete"] - len(gone), "crops": crop}
        conn.execute("INSERT INTO ledger (ts, writer, source, json) VALUES (?, ?, ?, ?)",
                     (iso(time.time()), WRITER, LEDGER_SOURCE, json.dumps(row)))
        after = pages(conn)
        print(json.dumps({"mode": "apply", "deleted": len(gone),
                          "labels_kept": len(kept_labels["labels"]),
                          "moved": row["moved"], "crops": crop,
                          "before": before, "after": after}, indent=1))
    finally:
        conn.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
