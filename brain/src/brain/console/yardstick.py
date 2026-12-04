"""BRIEF 780 (revised): the vision yardstick -- a frozen set from his room that he labels.

Ryan, 2026-12-04: "The yardstick is a good idea, then bakeoff on what's possible
with this hardware"; he will mark about a hundred readings right or wrong on a
console page. This module is the sample, the freeze and the labels, and nothing
else (no model, no arm, no bake-off).

THE MATERIAL IS 781's (`perception/scenes_kept.py`): what the vision readers
were shown and what they answered, under `<scenes root>/<UTC day>/`, one
`scenes.jsonl` line per ITEM. A CLIP here is one item: a scene event's source
frames (`kind: clip`), or one gist frame (`kind: gist`). An item any of whose
files is missing is left out. Its FIRST CANDIDATE is the reading on its own
sidecar line (no join by time): the description and whether his speech stopped
it for a clip; count, activity, interruptible and the sentence for a gist; the
names the room row held, when the tick had one.

THE STRATA the sidecar cannot carry are joined: people in view (0, 1, 2+) from
the `person.enter`/`person.leave` rows by time; every sighting he corrected
(720: a scene event a `turn_request` row's `sightings.closed.ids` names) and
the confirmed scene events, both by the clip's `event_id` against the
`sev_event` row's own `id`. The sidecar's own: the kind, the trigger (a gist
frame is the quiet stratum), the gist's activity, and daylight against lamp
(the sun's height at the robot's zone's city).

THE FREEZE IS HIS BUTTON. Until he presses it, `collected` says what is held so
far (items, hours with him present, the strata table with its empty cells).
`freeze` chooses about `SAMPLE_N` items by strata, HARD-LINKS their files into
`<yardstick root>/<day>/` (mode 700; the same filesystem, so no bytes are
written, and 781's ring spares a file with a second link), then writes ONE
`state` row, `SAMPLE_KEY`, by `set_if(expect=None)`: once, never rebuilt. A
second press returns the row that stands. The page serves the frames from the
yardstick directory, through the console's token, and nothing is copied off
the box.

THE LABELS. One `ledger` row per answer, `source: console`, event
`LABEL_EVENT`, writer the console's; never deleted, and a relabel is a new row
(a clip's newest row is its label). `validate_label` refuses every bad field
with a 400 naming it; "the description right, partly, wrong" is a question on
a scene-event item only.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import logging
import math
import os
import pathlib
import re
from collections.abc import Iterable, Mapping
from typing import Any

from .errors import ConsoleError

log = logging.getLogger(__name__)

#: The `state` row the sample is frozen in.
SAMPLE_KEY = "yardstick.sample"
#: The `ledger` event of one answer (`source: console`).
LABEL_EVENT = "yardstick.label"
LABEL_SOURCE = "console"
SAMPLE_VERSION = 2
#: "about 120 clips".
SAMPLE_N = 120

#: 781's collector: the same env name and default as `perception.scenes_kept`
#: (duplicated, not imported: the brain never imports perception).
SCENES_DIR_ENV = "PERCEPTION_SCENES_KEPT_DIR"
SCENES_DEFAULT_DIR = "~/bench-archive/perception/scenes"
SIDECAR = "scenes.jsonl"
KIND_CLIP, KIND_GIST = "clip", "gist"
#: Where the freeze links the sample's files: beside 781's directory, so on
#: the same filesystem (a hard link cannot cross one).
YARDSTICK_DIR_ENV = "BRAIN_YARDSTICK_DIR"
YARDSTICK_DEFAULT_DIR = "~/bench-archive/perception/yardstick"
_DAY = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_FILE = re.compile(r"^[A-Za-z0-9_.-]{1,96}\.jpg$")
#: The Pi's frame is ~235 KB at q65; a gist frame encoded at q90 is larger.
FRAME_MAX_BYTES = 2_000_000

#: Bounds on the reads (two days of rows at most).
ROWS_CAP = 20_000

#: The gist's closed vocabulary, mirrored from `perception.gist.ACTIVITIES`
#: (held equal by test_780). `unknown` is the gist's own no-reading word.
GIST_ACTIVITIES: tuple[str, ...] = (
    "idle", "desk", "eating", "talking", "moving", "resting", "unknown")

#: The page's answers, one closed set per question.
PEOPLE_ANSWERS: tuple[str, ...] = ("0", "1", "2+")
SOMEONE_ELSE = "someone else"
DOING_OTHER = "other"
DOING_ANSWERS: tuple[str, ...] = tuple(a for a in GIST_ACTIVITIES if a != "unknown") + (
    DOING_OTHER,)
INTERRUPTIBLE_ANSWERS: tuple[str, ...] = ("free", "partly", "occupied")
DESCRIPTION_ANSWERS: tuple[str, ...] = ("right", "partly", "wrong")
NOTE_MAX = 280
WHO_MAX = 8
CLIP_ID_MAX = 96
LABEL_FIELDS = frozenset({"clip", "skip", "people", "who", "doing", "interruptible",
                          "description", "note"})

#: Daylight against lamp: the sun's height at the robot's zone's city,
#: `context.blocks.DEFAULT_TZ` (America/Vancouver). Above the horizon is
#: daylight; below it the room is lit by a lamp if at all.
SUN_LAT_DEG = 49.2827
SUN_LON_DEG = -123.1207

#: Every stratum and every value it can take, so an empty cell is shown as
#: empty rather than missing.
STRATA: dict[str, tuple[str, ...]] = {
    "kind": (KIND_CLIP, KIND_GIST),
    "people": ("0", "1", "2+"),
    "activity": GIST_ACTIVITIES,
    "light": ("daylight", "lamp"),
    "trigger": ("motion", "lowmotion", "quiet"),
    "corrected": ("true", "false"),
    "confirmed": ("true", "false"),
}


# --------------------------------------------------------------- the items

def default_scenes_dir() -> pathlib.Path:
    return pathlib.Path(os.environ.get(SCENES_DIR_ENV) or SCENES_DEFAULT_DIR).expanduser()


def default_yardstick_dir() -> pathlib.Path:
    return pathlib.Path(os.environ.get(YARDSTICK_DIR_ENV)
                        or YARDSTICK_DEFAULT_DIR).expanduser()


def _epoch(value: Any) -> float | None:
    from mind.common import epoch

    return epoch(value)


def _iso(at: float) -> str:
    return dt.datetime.fromtimestamp(at, dt.UTC).isoformat(
        timespec="milliseconds").replace("+00:00", "Z")


def read_items(root: pathlib.Path) -> tuple[list[dict[str, Any]], int]:
    """`(complete items oldest first, items left out for a missing file)`."""
    items: list[dict[str, Any]] = []
    missing = 0
    try:
        days = sorted(p for p in root.iterdir() if p.is_dir() and _DAY.match(p.name))
    except OSError:
        return [], 0
    for day in days:
        try:
            lines = (day / SIDECAR).read_text("utf-8").splitlines()
        except OSError:
            continue
        for line in lines:
            try:
                meta = json.loads(line)
            except ValueError:
                continue
            if not isinstance(meta, dict):
                continue
            item_id, kind, files = meta.get("id"), meta.get("kind"), meta.get("files")
            at = _epoch(meta.get("ts"))
            if not (isinstance(item_id, str) and kind in (KIND_CLIP, KIND_GIST)
                    and isinstance(files, list) and files and at is not None
                    and all(isinstance(f, str) and _FILE.match(f) for f in files)):
                continue
            if not all((day / f).is_file() for f in files):
                missing += 1
                continue
            reading = meta.get("reading") if isinstance(meta.get("reading"), dict) else {}
            items.append({"clip": item_id, "kind": kind, "day": day.name, "ts": meta["ts"],
                          "at": at, "files": list(files), "event_id": meta.get("event_id"),
                          "trigger": meta.get("trigger"), "names": meta.get("names"),
                          "reading": reading})
    items.sort(key=lambda c: (c["at"], c["clip"]))
    return items, missing


# ------------------------------------------------------------ the presence

def _ledger(store: Any, source: str, event: str, since: str) -> list[dict[str, Any]]:
    rows = store.query("ledger", where={"source": source, "event": event,
                                        "ts": {">=": since}},
                       order="id", limit=ROWS_CAP) or ()
    return [r for r in rows if isinstance(r.get("json"), Mapping)]


def _row_at(row: Mapping[str, Any]) -> float | None:
    body = row.get("json") or {}
    return _epoch(body.get("at")) or _epoch(row.get("ts"))


def _name_of(store: Any, payload: Mapping[str, Any], cache: dict[str, str | None]) -> str | None:
    key = str(payload.get("key") or "")
    if payload.get("identity"):
        return str(payload["identity"])
    if key not in cache:
        try:
            from mind import people as mind_people

            found = mind_people.record_key_for(store, key or None)
        except Exception:  # noqa: BLE001 -- an unreadable key is unnamed
            found = None
        cache[key] = str(found) if found else None
    return cache[key]


def room_intervals(store: Any, *, start: float, end: float) -> list[dict[str, Any]]:
    """`[{key, name, from, to}]`: who the room's enter and leave rows had in
    view up to `end`, one interval per enter (closed by that key's next leave,
    else open to `end`). A day before `start` is read so an arrival before
    the first item is counted."""
    since = _iso(start - 86400.0)
    rows = [(r, "enter") for r in _ledger(store, "perception", "person.enter", since)]
    rows += [(r, "leave") for r in _ledger(store, "perception", "person.leave", since)]
    rows.sort(key=lambda p: int(p[0].get("id") or 0))
    cache: dict[str, str | None] = {}
    open_: dict[str, dict[str, Any]] = {}
    out: list[dict[str, Any]] = []
    for row, kind in rows:
        body = row["json"]
        key = str(body.get("key") or "")
        at = _row_at(row)
        if not key or at is None or at > end:
            continue
        if kind == "enter":
            if key not in open_:
                open_[key] = {"key": key, "name": _name_of(store, body, cache), "from": at}
        elif key in open_:
            span = open_.pop(key)
            span["to"] = at
            out.append(span)
    for span in open_.values():
        span["to"] = end
        out.append(span)
    return out


def his_presence_s(intervals: Iterable[Mapping[str, Any]], *, start: float, end: float) -> float:
    """Seconds inside `[start, end]` some interval naming HIM covers (once)."""
    from mind import people as mind_people

    spans = sorted((max(start, float(i["from"])), min(end, float(i["to"])))
                   for i in intervals
                   if str(i.get("name") or "").strip().lower() == mind_people.PRIMARY)
    total, reach = 0.0, start
    for begin, hi in spans:
        lo = max(begin, reach)
        if hi > lo:
            total += hi - lo
            reach = hi
    return total


# --------------------------------------------------------------- the strata

def sun_elevation_deg(at: float, lat: float = SUN_LAT_DEG, lon: float = SUN_LON_DEG) -> float:
    """The sun's height above the horizon (NOAA's general solar position)."""
    t = dt.datetime.fromtimestamp(at, dt.UTC)
    n = t.timetuple().tm_yday
    hour = t.hour + t.minute / 60.0 + t.second / 3600.0
    g = 2.0 * math.pi / 365.0 * (n - 1 + (hour - 12.0) / 24.0)
    eqtime = 229.18 * (0.000075 + 0.001868 * math.cos(g) - 0.032077 * math.sin(g)
                       - 0.014615 * math.cos(2 * g) - 0.040849 * math.sin(2 * g))
    decl = (0.006918 - 0.399912 * math.cos(g) + 0.070257 * math.sin(g)
            - 0.006758 * math.cos(2 * g) + 0.000907 * math.sin(2 * g)
            - 0.002697 * math.cos(3 * g) + 0.00148 * math.sin(3 * g))
    true_min = hour * 60.0 + eqtime + 4.0 * lon
    ha = math.radians(true_min / 4.0 - 180.0)
    la = math.radians(lat)
    cos_z = math.sin(la) * math.sin(decl) + math.cos(la) * math.cos(decl) * math.cos(ha)
    return 90.0 - math.degrees(math.acos(max(-1.0, min(1.0, cos_z))))


def _scene_ids(store: Any, since: str) -> tuple[set[str], set[str]]:
    """`(corrected, confirmed)` scene-event ids (the `sev_event` row's own `id`):
    those his corrections closed (720, from `turn_request` rows' ledger ids)
    and those confirmed."""
    closed: set[int] = set()
    for row in _ledger(store, "gateway", "turn_request", since):
        found = ((row["json"].get("sightings") or {}).get("closed") or {})
        closed |= {i for i in found.get("ids") or ()
                   if isinstance(i, int) and not isinstance(i, bool)}
    corrected: set[str] = set()
    confirmed: set[str] = set()
    for row in _ledger(store, "perception", "sev_event", since):
        sid = row["json"].get("id")
        if not isinstance(sid, str):
            continue
        if int(row["id"]) in closed:
            corrected.add(sid)
        if row["json"].get("confirmed") is True:
            confirmed.add(sid)
    return corrected, confirmed


def _candidate(item: Mapping[str, Any]) -> dict[str, Any]:
    """The first candidate: the item's own sidecar reading, nothing joined."""
    r = item.get("reading") or {}
    names = item.get("names")
    out: dict[str, Any] = {"names": list(names) if isinstance(names, list) else None}
    if item["kind"] == KIND_CLIP:
        out.update({"description": r.get("description"),
                    "speech_stopped": r.get("speech_stopped")})
    else:
        out.update({"count": r.get("count"), "activity": r.get("activity"),
                    "interruptible": r.get("interruptible"), "text": r.get("text")})
    return out


def annotate(store: Any, items: list[dict[str, Any]], intervals: list[dict[str, Any]]) -> None:
    """Put each item's first candidate and its strata on it."""
    if not items:
        return
    corrected, confirmed = _scene_ids(store, _iso(items[0]["at"] - 600.0))
    for item in items:
        at = item["at"]
        in_view = sum(1 for i in intervals if i["from"] <= at <= i["to"])
        activity = (item["reading"] or {}).get("activity")
        event_id = item.get("event_id")
        item["candidate"] = _candidate(item)
        item["strata"] = {
            "kind": item["kind"],
            "people": "0" if in_view == 0 else "1" if in_view == 1 else "2+",
            "activity": activity if item["kind"] == KIND_GIST
            and activity in GIST_ACTIVITIES else "unread",
            "light": "daylight" if sun_elevation_deg(at) > 0.0 else "lamp",
            "trigger": "quiet" if item["kind"] == KIND_GIST
            else item.get("trigger") if item.get("trigger") in ("motion", "lowmotion")
            else "unread",
            "corrected": "true" if event_id in corrected else "false",
            "confirmed": "true" if event_id in confirmed else "false",
        }


def _spread(clip_id: str) -> str:
    """A fixed, even order inside a stratum (no clock, no random state)."""
    return hashlib.sha1(clip_id.encode("utf-8")).hexdigest()


def choose(items: list[dict[str, Any]], n: int = SAMPLE_N) -> list[str]:
    """About `n` item ids by strata: every corrected sighting's item first,
    then one item per stratum value in turn until `n`, then the rest in a
    fixed order."""
    order = sorted(items, key=lambda c: _spread(c["clip"]))
    chosen: list[str] = [c["clip"] for c in order if c["strata"]["corrected"] == "true"]
    taken = set(chosen)
    buckets: list[list[str]] = []
    for dim in ("kind", "people", "activity", "light", "trigger", "confirmed"):
        values: dict[str, list[str]] = {}
        for c in order:
            v = c["strata"][dim]
            if v in ("unread", "false"):
                continue
            values.setdefault(v, []).append(c["clip"])
        buckets += [values[v] for v in sorted(values)]
    while len(chosen) < n and any(any(i not in taken for i in b) for b in buckets):
        for b in buckets:
            if len(chosen) >= n:
                break
            for i in b:
                if i not in taken:
                    chosen.append(i)
                    taken.add(i)
                    break
    for c in order:
        if len(chosen) >= n:
            break
        if c["clip"] not in taken:
            chosen.append(c["clip"])
            taken.add(c["clip"])
    return chosen


def strata_table(items: list[dict[str, Any]], chosen: Iterable[str] = ()) -> dict[str, Any]:
    """`{dim: {value: {"held": n, "chosen": n}}}`, every value of every
    stratum present, an empty one at 0."""
    picked = set(chosen)
    table = {d: {v: {"held": 0, "chosen": 0} for v in values} for d, values in STRATA.items()}
    for c in items:
        for d in STRATA:
            cell = table[d].setdefault(str(c["strata"][d]), {"held": 0, "chosen": 0})
            cell["held"] += 1
            cell["chosen"] += c["clip"] in picked
    return table


# ------------------------------------------------------------- the reads

def frozen(store: Any) -> dict[str, Any] | None:
    row = store.get("state", SAMPLE_KEY)
    body = (row or {}).get("json")
    return body if isinstance(body, dict) else None


def _held(store: Any, root: pathlib.Path, now: float
          ) -> tuple[list[dict[str, Any]], int, float]:
    items, missing = read_items(root)
    if not items:
        return [], missing, 0.0
    start, end = items[0]["at"], max(items[-1]["at"], now)
    intervals = room_intervals(store, start=start, end=end)
    annotate(store, items, intervals)
    return items, missing, his_presence_s(intervals, start=start, end=end)


def collected(store: Any, root: pathlib.Path, *, now: float) -> dict[str, Any]:
    """What is held so far, before he presses freeze."""
    items, missing, present = _held(store, root, now)
    return {"frozen": False, "items": len(items), "missing_files": missing,
            "present_s": round(present, 1),
            "span": ({"from": items[0]["ts"], "to": items[-1]["ts"]} if items else None),
            "strata": strata_table(items)}


def _link(src: pathlib.Path, dst: pathlib.Path) -> bool:
    """Hard-link `src` to `dst`; True when this call made the link."""
    try:
        os.link(src, dst)
        return True
    except FileExistsError:
        if os.path.samefile(src, dst):
            return False
        raise


def _private(path: pathlib.Path) -> pathlib.Path:
    path.mkdir(parents=True, exist_ok=True, mode=0o700)
    os.chmod(path, 0o700)
    return path


def freeze(store: Any, root: pathlib.Path, linked: pathlib.Path, *, now: float, writer: str
           ) -> dict[str, Any]:
    """HIS BUTTON: choose, hard-link the files into `linked`, write the row once.

    Returns `{"frozen": True, "sample", "made": bool}`; `made` is False when a
    sample already stood (nothing is chosen, linked or written then). Raises a
    409 when nothing is held."""
    held = frozen(store)
    if held is not None:
        return {"frozen": True, "sample": held, "made": False}
    items, missing, present = _held(store, root, now)
    if not items:
        raise ConsoleError(409, "the scene collector holds no complete item yet",
                           {"root": str(root), "missing_files": missing})
    ids = choose(items)
    by_id = {c["clip"]: c for c in items}
    made: list[pathlib.Path] = []
    base = _private(linked)
    for i in ids:
        c = by_id[i]
        day = _private(base / c["day"])
        for f in c["files"]:
            if _link(root / c["day"] / f, day / f):
                made.append(day / f)
    sample = {
        "version": SAMPLE_VERSION,
        "frozen_at": _iso(now),
        "present_s": round(present, 1),
        "span": {"from": items[0]["ts"], "to": items[-1]["ts"]},
        "held": len(items),
        "missing_files": missing,
        "clip_ids": ids,
        "clips": {i: {k: by_id[i][k] for k in ("kind", "day", "ts", "files", "event_id",
                                                 "trigger", "candidate", "strata")}
                  for i in ids},
        "strata": strata_table(items, ids),
    }
    if not store.set_if("state", SAMPLE_KEY, {"json": sample}, expect=None, writer=writer):
        stood = frozen(store) or {}
        keep = {base / c["day"] / f for c in (stood.get("clips") or {}).values()
                for f in c.get("files") or ()}
        for path in made:
            if path not in keep:
                path.unlink(missing_ok=True)
        return {"frozen": True, "sample": stood, "made": False}
    log.info("yardstick: froze %d items of %d held, %d files linked (%.1f h with him present)",
             len(ids), len(items), len(made), present / 3600.0)
    return {"frozen": True, "sample": sample, "made": True}


# ------------------------------------------------------------- the labels

def _bad(field: str, why: str, got: Any = None) -> ConsoleError:
    shown = got if isinstance(got, int | float | bool) or got is None else str(got)[:64]
    return ConsoleError(400, f"{field}: {why}", {"field": field, "got": shown})


def _choice(body: Mapping[str, Any], field: str, allowed: tuple[str, ...]) -> str:
    value = body.get(field)
    if not isinstance(value, str) or value not in allowed:
        raise _bad(field, f"must be one of {list(allowed)}", value)
    return value


def validate_label(body: Any, sample: Mapping[str, Any] | None, names: Iterable[str]
                   ) -> dict[str, Any]:
    """The `yardstick.label` row's json from a request body, or a 400 that
    names the field. `names` are the gallery's named people."""
    if not isinstance(body, Mapping):
        raise _bad("body", "must be a JSON object")
    extra = sorted(set(body) - LABEL_FIELDS)
    if extra:
        raise _bad(extra[0], "is not a field of a label")
    if sample is None:
        raise ConsoleError(409, "the sample is not frozen yet", {"field": "clip"})
    clip = body.get("clip")
    if not isinstance(clip, str) or not clip or len(clip) > CLIP_ID_MAX:
        raise _bad("clip", "must be a clip id", clip)
    held = (sample.get("clips") or {}).get(clip)
    if held is None:
        raise _bad("clip", "is not in the frozen sample", clip)
    skip = body.get("skip", False)
    if not isinstance(skip, bool):
        raise _bad("skip", "must be true or false", skip)
    if skip:
        given = sorted(f for f in LABEL_FIELDS - {"clip", "skip"} if body.get(f) is not None)
        if given:
            raise _bad(given[0], "a skip carries no answer")
        return {"event": LABEL_EVENT, "clip": clip, "skip": True}
    people = _choice(body, "people", PEOPLE_ANSWERS)
    who = body.get("who")
    allowed = {str(n) for n in names if isinstance(n, str) and n.strip()} | {SOMEONE_ELSE}
    if not isinstance(who, list) or len(who) > WHO_MAX:
        raise _bad("who", f"must be a list of at most {WHO_MAX} names", who)
    for name in who:
        if not isinstance(name, str) or name not in allowed:
            raise _bad("who", "names someone not in the gallery", name)
    if len(set(who)) != len(who):
        raise _bad("who", "names someone twice")
    if people == "0" and who:
        raise _bad("who", "names someone where he counted nobody")
    doing = _choice(body, "doing", DOING_ANSWERS)
    interruptible = _choice(body, "interruptible", INTERRUPTIBLE_ANSWERS)
    if held.get("kind") == KIND_CLIP:
        description = _choice(body, "description", DESCRIPTION_ANSWERS)
    elif body.get("description") is not None:
        raise _bad("description", "is asked of a scene event only", body.get("description"))
    else:
        description = None
    note = body.get("note")
    if note is not None:
        if not isinstance(note, str) or len(note) > NOTE_MAX or "\x00" in note:
            raise _bad("note", f"must be text of at most {NOTE_MAX} characters", note)
        note = note.strip() or None
    return {"event": LABEL_EVENT, "clip": clip, "skip": False, "people": people,
            "who": sorted(who), "doing": doing, "interruptible": interruptible,
            "description": description, "note": note}


def labels(store: Any) -> dict[str, dict[str, Any]]:
    """Each clip's newest label row (a relabel is a newer row)."""
    rows = store.query("ledger", where={"source": LABEL_SOURCE, "event": LABEL_EVENT},
                       order="id", limit=ROWS_CAP) or ()
    out: dict[str, dict[str, Any]] = {}
    for row in rows:
        body = row.get("json") or {}
        if isinstance(body, Mapping) and isinstance(body.get("clip"), str):
            out[body["clip"]] = {**body, "row": int(row["id"]), "ts": row.get("ts")}
    return out


def progress(sample: Mapping[str, Any] | None, latest: Mapping[str, Mapping[str, Any]]
             ) -> dict[str, int]:
    ids = list((sample or {}).get("clip_ids") or ())
    done = sum(1 for i in ids if i in latest and not latest[i].get("skip"))
    skipped = sum(1 for i in ids if i in latest and latest[i].get("skip"))
    return {"total": len(ids), "done": done, "skipped": skipped,
            "left": len(ids) - done - skipped}


def frame_path(sample: Mapping[str, Any] | None, linked: pathlib.Path, clip: Any, n: Any
               ) -> pathlib.Path:
    """The yardstick's own link to frame `n` of a frozen clip, or a 400."""
    if sample is None:
        raise ConsoleError(409, "the sample is not frozen yet", {"field": "clip"})
    if not isinstance(clip, str) or not clip or clip not in (sample.get("clips") or {}):
        raise _bad("clip", "is not in the frozen sample", clip)
    held = sample["clips"][clip]
    files = held.get("files") or []
    try:
        index = int(n)
    except (TypeError, ValueError):
        raise _bad("n", "must be a frame number", n) from None
    if str(index) != str(n).strip() or not 0 <= index < len(files):
        raise _bad("n", f"must be 0 to {len(files) - 1}", n)
    return linked / str(held["day"]) / pathlib.PurePath(str(files[index])).name


__all__ = [
    "DESCRIPTION_ANSWERS", "DOING_ANSWERS", "GIST_ACTIVITIES", "INTERRUPTIBLE_ANSWERS",
    "LABEL_EVENT", "PEOPLE_ANSWERS", "SAMPLE_KEY", "SAMPLE_N", "SOMEONE_ELSE", "STRATA",
    "choose", "collected", "default_scenes_dir", "default_yardstick_dir", "frame_path",
    "freeze", "frozen", "labels", "progress", "read_items", "strata_table",
    "validate_label",
]
