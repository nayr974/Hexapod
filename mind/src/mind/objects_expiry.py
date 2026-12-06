"""The nightly leg that deletes the things it never knew again. BRIEF 831.

personality.md section 2.1 (the room model's objects), on Ryan's word: "unless
objects can be consistantly identified they should truely expire and be
deleted". On gx10-1 12-05, 377,069 object rows; 1,923 of them were ever seen
on a note day after the one they were made on (830's builder). Persons are
never deleted here: they are retired by `mind.people_expiry` (826).

THE RULE. An `entities` row is DELETED tonight when all of these hold:

  * its kind is `object` (`perception.objects.ENTITY_KIND`);
  * it was never seen on a note day after the day it was made: `ts` (made,
    the upsert never overwrites it) and `last_seen` fall in ONE note day
    (`mind.daynotes`, 04:00 to 04:00 local). A row seen again on a later day
    was consistently identified and is never touched, however old;
  * it was made more than `objects.unseen_expire_days` note days before the
    leg's day (a console knob, default 7, read live): its `ts` is before the
    start of the note day that many days back, so a row made on day D goes on
    the leg of day D + days + 1 and not before;
  * nothing refers to it (`referrers`).

WHAT CAN REFER TO AN OBJECT ROW, and how each is treated (the referrer kinds
are the keys of the plan's `referred` count):

  * `names` -- the name and alias history, `state.perception.objects.names`
    (`json.things{<key>: ...}`, perception's newest 1000 things with more than
    one name): a key in it is KEPT.
  * `room_now` -- `state.room_now`'s `objects[].key`, the things admitted now:
    KEPT.
  * `curiosity` / `agenda` / `page` / `taste` / `state` -- any other `state`
    row (curiosities, the agenda's items, pages, taste, every mind row) that
    names the key, or that CITES a `ledger` row (`{"table": "ledger", "id"}`,
    the subconscious's grounds of a wonder about a thing seen) whose own
    `key` is the object's: KEPT. Curiosities, agenda items, look records,
    pages and taste otherwise hold a thing by its LABEL (`sighting.THING_FIELD`,
    `RECORD_THING`), which no delete can leave dangling.
  * `perception` -- the newest `REHYDRATE_LIMIT` (1000) object rows by
    `last_seen`: what perception rehydrates at a restart and may hold in its
    model (830's `_in_place` finds a let-go thing under its old key), so a
    delete could not be written back by a sighting of a row it still holds:
    KEPT.
  * `merged_into` -- another object row forwarding to it: KEPT.
  * `ledger` -- `object.enter`, `object.leave`, `object.re_mint` and
    `object.rename` rows name the key. They are the day's append-only record
    (the daynote's Objects spans in `mind.becoming`, 736's churn read), not
    a dependent of the row: they are neither a reason to keep it nor deleted
    with it.

WHAT GOES WITH A DELETED ROW: its crops on disk, 765's instrument for 736,
`<PERCEPTION_THING_CROPS_DIR or ~/bench-archive/perception/things>/<UTC day>/
<crop_id>.jpg`, and its lines in that day's `crops.jsonl` sidecar. Only day
directories no later than the cutoff's UTC day are read (a deleted row's
sightings are all before the cutoff), which the writer, appending to today's
directory only, never touches; the collector's own two-day ring has usually
removed them already.

ONE LEDGER ROW A NIGHT (source `becoming`, event `objects.expired_unseen`, as
826's `people.expired_unnamed` is a `people` row): the counts by label, the
kept counts by reason and referrer, and the crops removed. `becoming` is not
one of the four sources the recall index takes (migration 0024's trigger:
`perception`, `integration`, `scheduler`, `memory`), so recall never surfaces
it. Each
delete is compare-and-delete against the row as read (`Store.delete_if`, the
store's only delete): a sighting that lands between the read and the delete
keeps the row. Idempotent: the second run finds nothing to delete.

THE FIRST RUN IS NOT THE NIGHT'S: about 375k rows, a bulk write to gx10-1's
NVMe, done once by hand with the engine down
(`tools/repair_831_object_expiry.py`). A night whose plan exceeds
`NIGHT_MAX` deletes nothing, logs a WARNING, and its ledger row says
`refused: "bulk"` (the console's Objects card draws the line).

A DELETED ROW NEVER MAKES ITS LABEL NEW. Before a row is deleted its label's
first and last sighting are folded into one kept record, the `state` row
`mind.objects.label_seen` (`LABEL_SEEN`: label -> `{first_ts, last_seen,
deleted}`); `residents.label_held_before` and `label_last_seen` read the later
of that record and `entities`, so the moment arms no "new to the room"
curiosity for a label whose rows are all gone. The names row has no place for
it: it is perception's, keyed by thing, rebuilt from its live model.
"""

from __future__ import annotations

import datetime as _dt
import json
import logging
import math
import os
import pathlib
import re
from collections import Counter
from collections.abc import Iterable, Mapping
from typing import Any
from zoneinfo import ZoneInfo

from .common import DEFAULT_TZ, StoreLike, append_ledger, epoch, iso, state_key
from .daynotes import NOTE_DAY_START_HOUR, note_day_bounds

log = logging.getLogger("mind.objects_expiry")

LEG = "objects_expiry"
WRITER = "mind.objects_expiry"
LEDGER_SOURCE = "becoming"
LEDGER_EVENT = "objects.expired_unseen"

#: `perception.objects.ENTITY_KIND` and `KEY_PREFIX`, spelled again because
#: `mind` imports no perception module (held equal by the 831 test).
KIND = "object"
KEY_PREFIX = "obj"
#: `perception.objects.OBJECT_REHYDRATE_LIMIT`: the rows perception may hold.
REHYDRATE_LIMIT = 1000
#: `row_keys.OBJECT_NAMES_STATE_KEY` and `row_keys.ROOM_STATE_KEY`.
NAMES_STATE_KEY = "perception.objects.names"
ROOM_STATE_KEY = "room_now"

EXPIRE_DAYS_KNOB = "objects.unseen_expire_days"
EXPIRE_DAYS = 7
#: Above `thing_crops.KEEP_DAYS` (2), so the writer never appends to a day
#: directory the leg rewrites.
EXPIRE_DAYS_MIN = 3
EXPIRE_DAYS_MAX = 365
EXPIRE_DAYS_DESCRIPTION = (
    "Days after it was made that an object row seen on no later day, and "
    "referred to by nothing, is DELETED by the nightly with its crops. A thing "
    "seen again on another day is never deleted. 7 as first set. Read at the "
    "next night.")

#: The kept per-label record (`state.mind.objects.label_seen`).
LABEL_SEEN = "objects.label_seen"
#: Compare-and-set attempts on it.
LABEL_SEEN_ATTEMPTS = 4

#: Deletes per transaction.
CHUNK = 500
#: A night that would delete more than this deletes nothing: that is the
#: first run's backlog, the hand-run tool's, never the leg's.
NIGHT_MAX = 25_000
#: The writer's ledger rows that cite a row (`subconscious.Event.cite`).
CITE_TABLE = "ledger"

#: `perception.thing_crops.DIR_ENV`, `DEFAULT_DIR`, `SIDECAR`.
CROPS_DIR_ENV = "PERCEPTION_THING_CROPS_DIR"
CROPS_DEFAULT_DIR = "~/bench-archive/perception/things"
CROPS_SIDECAR = "crops.jsonl"
_DAY = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_KEY = re.compile(r"^obj:.+:\d+$")


def expire_days(store: StoreLike | None) -> int:
    """The setting, live: the knob row's value inside its bounds, else 7."""
    if store is None:
        return EXPIRE_DAYS
    try:
        row = store.get("knobs", EXPIRE_DAYS_KNOB)
        value = row.get("value") if isinstance(row, Mapping) else None
        if value is None or isinstance(value, bool):
            return EXPIRE_DAYS
        number = float(value)
        if not math.isfinite(number):
            return EXPIRE_DAYS
        return int(min(EXPIRE_DAYS_MAX, max(EXPIRE_DAYS_MIN, round(number))))
    except Exception:  # noqa: BLE001 - a failed read runs on the default
        log.warning("objects_expiry: the setting could not be read", exc_info=True)
        return EXPIRE_DAYS


def note_day_of(ts: float, tz: str = DEFAULT_TZ) -> _dt.date:
    """The note day (04:00 to 04:00 local) the epoch falls in."""
    local = _dt.datetime.fromtimestamp(ts, ZoneInfo(tz))
    return (local - _dt.timedelta(hours=NOTE_DAY_START_HOUR)).date()


def cutoff_for(day: _dt.date, days: int, tz: str = DEFAULT_TZ) -> float:
    """The epoch a row must be made before to go on `day`'s night."""
    return note_day_bounds(day - _dt.timedelta(days=int(days)), tz)[0]


def one_day(row: Mapping[str, Any], tz: str = DEFAULT_TZ) -> bool | None:
    """Was the row seen only on the note day it was made? None when it cannot
    be told (no `ts` or no `last_seen`): such a row is never deleted."""
    made, last = epoch(row.get("ts")), epoch(row.get("last_seen"))
    if made is None or last is None:
        return None
    return last <= made or note_day_of(last, tz) == note_day_of(made, tz)


def referrer_kind(state_key: str) -> str:
    """The referrer a `state` row is counted under."""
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


def _walk(value: Any, keys: set[str], cites: set[int]) -> None:
    if isinstance(value, str):
        if _KEY.match(value):
            keys.add(value)
        return
    if isinstance(value, Mapping):
        if value.get("table") == CITE_TABLE:
            cid = value.get("id")
            if isinstance(cid, int) and not isinstance(cid, bool):
                cites.add(cid)
        for name, inner in value.items():
            if isinstance(name, str) and _KEY.match(name):
                keys.add(name)
            _walk(inner, keys, cites)
        return
    if isinstance(value, (list, tuple)):
        for inner in value:
            _walk(inner, keys, cites)


def _body(row: Mapping[str, Any]) -> Any:
    body = row.get("json")
    if isinstance(body, str):
        try:
            return json.loads(body)
        except ValueError:
            return None
    return body


def referrers(store: StoreLike) -> dict[str, str]:
    """Every object key something refers to, with the first referrer kind
    that does. One read of `state` (a few thousand rows), the cited ledger
    rows by id, and the newest object rows by `last_seen` (an index range).
    A failed read raises: the leg deletes nothing it could not check."""
    out: dict[str, str] = {}
    cited: dict[int, str] = {}
    for row in store.query("state"):
        kind = referrer_kind(str(row.get("key") or ""))
        keys: set[str] = set()
        cites: set[int] = set()
        _walk(_body(row), keys, cites)
        for key in keys:
            out.setdefault(key, kind)
        for cid in cites:
            cited.setdefault(cid, kind)
    ids = sorted(cited)
    for at in range(0, len(ids), CHUNK):
        for row in store.query("ledger", where={"id": ids[at:at + CHUNK]}):
            body = _body(row)
            keys = set()
            _walk(body, keys, set())
            for key in keys:
                out.setdefault(key, cited[int(row["id"])])
    for row in store.query("entities", where={"kind": KIND}, order="last_seen desc",
                           limit=REHYDRATE_LIMIT):
        out.setdefault(str(row.get("key")), "perception")
    #: An object row forwarding to another (`merged_into`; one on gx10-1 12-06).
    for row in store.query("entities", where={"kind": KIND, "merged_into": {">": ""}}):
        out.setdefault(str(row.get("merged_into")), "merged_into")
    return out


def judge(row: Mapping[str, Any], cutoff: float, referred: Mapping[str, str],
          tz: str = DEFAULT_TZ) -> str:
    """`delete`, or why the row stays: `young`, `seen_later`, `unknown`, or
    `referred:<kind>`. PURE."""
    made = epoch(row.get("ts"))
    if made is None or made >= cutoff:
        return "young"
    once = one_day(row, tz)
    if once is None:
        return "unknown"
    if not once:
        return "seen_later"
    kind = referred.get(str(row.get("key")))
    if kind is not None:
        return f"referred:{kind}"
    return "delete"


def plan(store: StoreLike, day: _dt.date, *, days: int | None = None,
         tz: str = DEFAULT_TZ) -> dict[str, Any]:
    """What the leg would do tonight, and does not do. Reads only: the
    object rows last seen before the cutoff (`entities_kind_last_seen`, a
    range read; a row that qualifies was last seen before it)."""
    days = expire_days(store) if days is None else int(days)
    cutoff = cutoff_for(day, days, tz)
    referred = referrers(store)
    delete: list[dict[str, Any]] = []
    kept: Counter[str] = Counter()
    rows = store.query("entities", where={"kind": KIND, "last_seen": {"<": iso(cutoff)}})
    for row in rows:
        verdict = judge(row, cutoff, referred, tz)
        if verdict == "delete":
            delete.append(dict(row))
        else:
            kept[verdict] += 1
    by_label = Counter(str(r.get("label") or "") for r in delete)
    return {"day": day.isoformat(), "expire_days": days, "cutoff": iso(cutoff),
            "delete": delete, "would_delete": len(delete),
            "by_label": dict(by_label.most_common()), "kept": dict(sorted(kept.items()))}


def crops_root(env: Mapping[str, str] | None = None) -> pathlib.Path:
    env = os.environ if env is None else env
    return pathlib.Path(env.get(CROPS_DIR_ENV) or CROPS_DEFAULT_DIR).expanduser()


def drop_crops(root: pathlib.Path, keys: Iterable[str], cutoff: float, *,
               apply: bool = True) -> dict[str, int]:
    """The crops of `keys` in the day directories no later than the cutoff's
    UTC day: each `<day>/<file>` unlinked and the sidecar rewritten without
    its lines (a new file renamed over it). With `apply=False`, counts only.
    Returns `{files, bytes, days}`."""
    wanted = set(keys)
    out = {"files": 0, "bytes": 0, "days": 0}
    if not wanted or not root.is_dir():
        return out
    last = _dt.datetime.fromtimestamp(cutoff, _dt.UTC).date().isoformat()
    for day in sorted(p for p in root.iterdir() if p.is_dir() and _DAY.match(p.name)):
        if day.name > last:
            continue
        sidecar = day / CROPS_SIDECAR
        if not sidecar.is_file():
            continue
        keep: list[str] = []
        hit = 0
        with open(sidecar, encoding="utf-8") as handle:
            for line in handle:
                try:
                    meta = json.loads(line)
                except ValueError:
                    keep.append(line)
                    continue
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
                os.replace(fresh, sidecar)
    return out


def fold(record: Mapping[str, Any] | None, rows: Iterable[Mapping[str, Any]],
         deleted: Mapping[str, int] | None = None) -> dict[str, Any]:
    """`record` with each row's label's first (`ts`) and last (`last_seen`)
    sighting folded in, and `deleted` added to its labels' counts. PURE."""
    labels: dict[str, dict[str, Any]] = {}
    old = (record or {}).get("labels") if isinstance(record, Mapping) else None
    for label, rec in (old or {}).items():
        if isinstance(rec, Mapping):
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


def label_seen(store: StoreLike) -> dict[str, Any] | None:
    """The kept record's payload, or None. Raises when unreadable."""
    row = store.get("state", state_key(LABEL_SEEN))
    body = _body(row) if isinstance(row, Mapping) else None
    return body if isinstance(body, dict) else None


def label_span(record: Mapping[str, Any] | None, label: str
               ) -> tuple[float | None, float | None]:
    """`(first, last)` epochs of a label in the kept record, else `(None, None)`."""
    labels = record.get("labels") if isinstance(record, Mapping) else None
    rec = labels.get(label) if isinstance(labels, Mapping) else None
    if not isinstance(rec, Mapping):
        return None, None
    return epoch(rec.get("first_ts")), epoch(rec.get("last_seen"))


def _fold_into(store: StoreLike, rows: list[dict[str, Any]],
               deleted: Mapping[str, int] | None = None) -> None:
    """Fold into the kept record by compare-and-set; raises if it never lands,
    so nothing is deleted whose label was not kept."""
    key = state_key(LABEL_SEEN)
    for _ in range(LABEL_SEEN_ATTEMPTS):
        row = store.get("state", key)
        before = _body(row) if isinstance(row, Mapping) else None
        after = fold(before if isinstance(before, Mapping) else None, rows, deleted)
        set_if = getattr(store, "set_if", None)
        if not callable(set_if):
            store.set("state", key, {"json": after}, writer=WRITER)
            return
        expect = None if row is None else {"json": row.get("json")}
        if set_if("state", key, {"json": after}, expect=expect, writer=WRITER):
            return
    raise RuntimeError(f"{key} moved {LABEL_SEEN_ATTEMPTS} times: nothing was deleted")


def _delete(store: StoreLike, rows: list[dict[str, Any]]) -> list[str]:
    """Compare-and-delete in chunks: `ts` and `last_seen` as read."""
    delete_if = getattr(store, "delete_if", None)
    if not callable(delete_if):
        raise RuntimeError("the store has no delete_if: nothing was deleted")
    gone: list[str] = []
    for at in range(0, len(rows), CHUNK):
        chunk = rows[at:at + CHUNK]
        expect = {str(r["key"]): {"kind": KIND, "ts": r.get("ts"),
                                  "last_seen": r.get("last_seen")} for r in chunk}
        gone.extend(delete_if("entities", expect))
    return gone


def _logged_for(store: StoreLike, day: _dt.date) -> bool:
    try:
        rows = store.query("ledger", where={"source": LEDGER_SOURCE, "event": LEDGER_EVENT},
                           order="id desc", limit=1)
    except Exception:  # noqa: BLE001 - unread is not written
        return False
    for row in rows or ():
        body = _body(row)
        if isinstance(body, Mapping) and body.get("day") == day.isoformat():
            return True
    return False


def nightly(store: StoreLike, digest: Any, day: _dt.date, *,
            env: Mapping[str, str] | None = None) -> dict[str, Any]:
    """The leg: delete tonight's expired things and their crops, one ledger row."""
    del digest
    found = plan(store, day)
    out: dict[str, Any] = {
        "ok": True, "day": found["day"], "expire_days": found["expire_days"],
        "cutoff": found["cutoff"], "deleted": 0, "by_label": {}, "kept": found["kept"],
        "moved": 0, "crops": {"files": 0, "bytes": 0, "days": 0}}
    if found["would_delete"] > NIGHT_MAX:
        out["refused"] = "bulk"
        out["would_delete"] = found["would_delete"]
        out["night_max"] = NIGHT_MAX
        out["why"] = ("more than the night's bound: the backlog is "
                      "tools/repair_831_object_expiry.py's, by hand, engine down")
        log.warning("objects_expiry: %d rows past the setting are more than the "
                    "night's bound of %d; nothing was deleted (the backlog is "
                    "tools/repair_831_object_expiry.py's)", found["would_delete"], NIGHT_MAX)
    elif found["delete"]:
        #: The labels are kept BEFORE any row goes.
        _fold_into(store, found["delete"])
        gone = set(_delete(store, found["delete"]))
        labels = Counter(str(r.get("label") or "") for r in found["delete"]
                         if str(r["key"]) in gone)
        _fold_into(store, [], dict(labels))
        out["deleted"] = len(gone)
        out["by_label"] = dict(labels.most_common())
        out["moved"] = found["would_delete"] - len(gone)
        if gone:
            try:
                out["crops"] = drop_crops(crops_root(env), gone, epoch(found["cutoff"]) or 0.0)
            except Exception as exc:  # noqa: BLE001 - the rows are gone; say so
                out["crops_error"] = f"{type(exc).__name__}: {exc}"
                log.warning("objects_expiry: the crops were not removed", exc_info=True)
    if out["deleted"] or out.get("refused") or not _logged_for(store, day):
        append_ledger(store, LEDGER_SOURCE, {"event": LEDGER_EVENT, **out}, writer=WRITER)
    return out


def register_faculties() -> None:
    from .nightly import Faculty, register

    #: Deterministic, no model call: one read of `state`, one range read of
    #: the old object rows, a delete per chunk, one ledger row.
    register(Faculty(name=LEG, run=nightly, timeout_s=120.0))


__all__ = ["CHUNK", "EXPIRE_DAYS", "EXPIRE_DAYS_DESCRIPTION", "EXPIRE_DAYS_KNOB",
           "EXPIRE_DAYS_MAX", "EXPIRE_DAYS_MIN", "KIND", "LEDGER_EVENT", "LEG",
           "LABEL_SEEN", "NIGHT_MAX", "cutoff_for", "drop_crops", "expire_days", "fold",
           "judge", "label_seen", "label_span", "nightly", "note_day_of", "plan",
           "referrers", "register_faculties"]
