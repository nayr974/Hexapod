"""BRIEF 780: the vision yardstick -- a frozen test set from his own room that he labels.

Ryan, 2026-12-04: "The yardstick is a good idea, then bakeoff on what's possible
with this hardware"; he will mark about a hundred readings right or wrong on a
console page. This module is the three things the brief builds and nothing else
(no model, no arm, no bake-off):

THE SAMPLE. 765's collector (`perception/thing_crops.py`, 736's instrument)
writes crops of things under `<root>/<UTC day>/`, one sidecar line per crop,
the crops of one frame sharing a `frame_id`. A CLIP here is one such frame: its
id is the `frame_id`, its frames are its crops as stored. A clip any of whose
crops is missing on disk is left out. Once the collector holds at least
`PRESENT_MIN_S` (twelve hours) of HIS presence (`person.enter`/`person.leave`
rows naming `mind.people.PRIMARY`, inside the span the collector's clips
cover), `ensure_sample` chooses about `SAMPLE_N` clips by strata and freezes
them as ONE `state` row, `SAMPLE_KEY`, written by `set_if(expect=None)`: it is
written once and never rebuilt, so every later arm reads the same set. The
strata: people in view (0, 1, 2+, from the gist's count), each gist activity,
daylight against lamp (the sun's height at the robot's zone's city), a motion
trigger against quiet (a `sev_event` with `trigger: motion` near it), every
sighting he corrected (720: a scene event a `turn_request` row's
`sightings.closed.ids` names) and the clips behind confirmed scene events.
Each clip carries the readings made at the time as the first candidate: the
gist's count, activity and interruptible, the names the room's enter and leave
rows had in view, and the scene event's description.

THE LABELS. One `ledger` row per answer, `source: console`, event
`LABEL_EVENT`, writer the console's; never deleted, and a relabel is a new row
(the newest row of a clip is its label). `validate_label` refuses every bad
field with a 400 naming it.

THE FRAMES are read from the collector's own directory on this box and served
through the console's authenticated API (`GET /api/yardstick/frame`): nothing
is copied anywhere.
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
SAMPLE_VERSION = 1
#: "about 120 clips".
SAMPLE_N = 120
#: "once 736's collector holds at least twelve hours with him present".
PRESENT_MIN_S = 12 * 3600.0

#: 765's collector: the same env name and default as `perception.thing_crops`
#: (duplicated, not imported: the brain never imports perception).
CROPS_DIR_ENV = "PERCEPTION_THING_CROPS_DIR"
CROPS_DEFAULT_DIR = "~/bench-archive/perception/things"
SIDECAR = "crops.jsonl"
_DAY = re.compile(r"^\d{4}-\d{2}-\d{2}$")
#: A crop is at most 512 px on its longest side at JPEG 90; a file over this
#: is not one of the collector's and is not served.
FRAME_MAX_BYTES = 400_000

#: The gist runs once a minute, so the nearest call within 90 s is the one
#: that read this moment; a scene event is matched within two minutes.
GIST_NEAR_S = 90.0
SEV_NEAR_S = 120.0
#: Bounds on the reads the freeze makes (two days of rows at most).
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
CLIP_ID_MAX = 64
LABEL_FIELDS = frozenset({"clip", "skip", "people", "who", "doing", "interruptible",
                          "description", "note"})

#: Daylight against lamp. The crops' sidecar has `light: null` (the collector
#: does not know), so the stratum is the sun's height at the robot's zone's
#: city, `context.blocks.DEFAULT_TZ` (America/Vancouver): above the horizon is
#: daylight, below it the room is lit by a lamp if at all.
SUN_LAT_DEG = 49.2827
SUN_LON_DEG = -123.1207

STRATA_DIMS: tuple[str, ...] = ("people", "activity", "light", "trigger",
                                "corrected", "confirmed")


# --------------------------------------------------------------- the clips

def default_crops_dir() -> pathlib.Path:
    return pathlib.Path(os.environ.get(CROPS_DIR_ENV) or CROPS_DEFAULT_DIR).expanduser()


def _epoch(value: Any) -> float | None:
    from mind.common import epoch

    return epoch(value)


def _iso(at: float) -> str:
    return dt.datetime.fromtimestamp(at, dt.UTC).isoformat(
        timespec="milliseconds").replace("+00:00", "Z")


def read_clips(root: pathlib.Path) -> tuple[list[dict[str, Any]], int]:
    """`(complete clips oldest first, clips left out for missing frames)`.

    One clip per `frame_id` of the collector's sidecars; its crops in sidecar
    order. A clip is complete when every crop the sidecar names is on disk.
    """
    clips: dict[str, dict[str, Any]] = {}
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
            frame_id, crop_id = meta.get("frame_id"), meta.get("crop_id")
            name, file = meta.get("name"), meta.get("file")
            at = _epoch(meta.get("ts"))
            if not (isinstance(frame_id, str) and isinstance(crop_id, str)
                    and isinstance(file, str) and at is not None):
                continue
            clip = clips.setdefault(frame_id, {"clip": frame_id, "day": day.name,
                                               "ts": meta.get("ts"), "at": at,
                                               "crops": [], "complete": True})
            clip["crops"].append({"crop": crop_id, "file": file, "name": name,
                                  "role": meta.get("role")})
            if not (day / file).is_file():
                clip["complete"] = False
    complete = [c for c in clips.values() if c["complete"]]
    missing = len(clips) - len(complete)
    for c in complete:
        del c["complete"]
    complete.sort(key=lambda c: (c["at"], c["clip"]))
    return complete, missing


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
    view between `start` and `end`, one interval per enter (closed by that
    key's next leave, else open to `end`). A day before `start` is read so an
    arrival before the collector's first clip is counted."""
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
    """Seconds inside `[start, end]` that some interval naming HIM covers
    (overlapping intervals counted once)."""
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


def _people_stratum(count: Any) -> str:
    if isinstance(count, bool) or not isinstance(count, int) or count < 0:
        return "unread"
    return "0" if count == 0 else "1" if count == 1 else "2+"


def _nearest(rows: list[tuple[float, dict[str, Any]]], at: float, near: float
             ) -> tuple[float, dict[str, Any]] | None:
    best = None
    for when, row in rows:
        gap = abs(when - at)
        if gap <= near and (best is None or gap < best[0]):
            best = (gap, row)
    return best


def _corrected_ids(store: Any, since: str) -> set[int]:
    """The scene events his corrections closed (720), from the robot's own
    `turn_request` rows."""
    ids: set[int] = set()
    for row in _ledger(store, "gateway", "turn_request", since):
        closed = ((row["json"].get("sightings") or {}).get("closed") or {})
        for i in closed.get("ids") or ():
            if isinstance(i, int) and not isinstance(i, bool):
                ids.add(i)
    return ids


def annotate(store: Any, clips: list[dict[str, Any]], intervals: list[dict[str, Any]]
             ) -> None:
    """Put each clip's readings (the first candidate) and strata on it."""
    if not clips:
        return
    since = _iso(clips[0]["at"] - 600.0)
    gists = [(at, r) for r in _ledger(store, "perception", "gist_call", since)
             if r["json"].get("ok") is True and (at := _row_at(r)) is not None]
    sevs = [(at, r) for r in _ledger(store, "perception", "sev_event", since)
            if (at := _row_at(r)) is not None]
    described = [(at, r) for at, r in sevs if str(r["json"].get("text") or "").strip()]
    corrected = _corrected_ids(store, since)
    for clip in clips:
        at = clip["at"]
        gist = _nearest(gists, at, GIST_NEAR_S)
        g = gist[1]["json"] if gist else {}
        sev = _nearest(described, at, SEV_NEAR_S)
        s = sev[1]["json"] if sev else {}
        in_view = sorted({str(i["name"]) if i.get("name") else SOMEONE_ELSE
                          for i in intervals if i["from"] <= at <= i["to"]})
        interruptible = g.get("interruptible")
        clip["readings"] = {
            "count": g.get("people_in_frame") if gist else None,
            "names": in_view,
            "activity": g.get("activity") if gist else None,
            "interruptible": interruptible if isinstance(interruptible, int | float)
            and not isinstance(interruptible, bool) else None,
            "description": str(s.get("text")) if sev else None,
            "gist_row": int(gist[1]["id"]) if gist else None,
            "sev_row": int(sev[1]["id"]) if sev else None,
        }
        near = [r for when, r in sevs if abs(when - at) <= SEV_NEAR_S]
        activity = g.get("activity") if gist else None
        clip["strata"] = {
            "people": _people_stratum(g.get("people_in_frame")) if gist else "unread",
            "activity": activity if activity in GIST_ACTIVITIES else "unread",
            "light": "daylight" if sun_elevation_deg(at) > 0.0 else "lamp",
            "trigger": "motion" if any(r["json"].get("trigger") == "motion" for r in near)
            else "quiet",
            "corrected": any(int(r["id"]) in corrected for r in near),
            "confirmed": any(r["json"].get("confirmed") is True for r in near),
        }


def _spread(clip_id: str) -> str:
    """A fixed, even order inside a stratum (no clock, no random state)."""
    return hashlib.sha1(clip_id.encode("utf-8")).hexdigest()


def choose(clips: list[dict[str, Any]], n: int = SAMPLE_N) -> list[str]:
    """About `n` clip ids by strata: every corrected sighting's clip first,
    then one clip per stratum value in turn (people, activity, light,
    trigger, confirmed) until `n`, then the rest in a fixed order."""
    order = sorted(clips, key=lambda c: _spread(c["clip"]))
    chosen: list[str] = [c["clip"] for c in order if c["strata"]["corrected"]]
    taken = set(chosen)
    buckets: list[list[str]] = []
    for dim in ("people", "activity", "light", "trigger", "confirmed"):
        values: dict[Any, list[str]] = {}
        for c in order:
            v = c["strata"][dim]
            if v == "unread" or v is False:
                continue
            values.setdefault(v, []).append(c["clip"])
        buckets += [values[v] for v in sorted(values, key=str)]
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


def strata_table(clips: list[dict[str, Any]], chosen: Iterable[str]) -> dict[str, Any]:
    """`{dim: {value: {"held": n, "chosen": n}}}` over the complete clips."""
    picked = set(chosen)
    table: dict[str, dict[str, dict[str, int]]] = {d: {} for d in STRATA_DIMS}
    for c in clips:
        for d in STRATA_DIMS:
            cell = table[d].setdefault(str(c["strata"][d]).lower(), {"held": 0, "chosen": 0})
            cell["held"] += 1
            cell["chosen"] += c["clip"] in picked
    return table


# ------------------------------------------------------------- the freeze

def frozen(store: Any) -> dict[str, Any] | None:
    row = store.get("state", SAMPLE_KEY)
    body = (row or {}).get("json")
    return body if isinstance(body, dict) else None


def ensure_sample(store: Any, root: pathlib.Path, *, now: float, writer: str
                  ) -> dict[str, Any]:
    """The frozen sample, freezing it first when the collector is ready.

    Returns `{"frozen": True, "sample": ...}` once frozen (the stored row and
    no other, ever), else `{"frozen": False, ...}` with what it is waiting for.
    """
    held = frozen(store)
    if held is not None:
        return {"frozen": True, "sample": held}
    clips, missing = read_clips(root)
    if not clips:
        return {"frozen": False, "why": "the collector holds no complete clip",
                "root": str(root), "clips": 0, "missing_frames": missing,
                "present_s": 0.0, "need_s": PRESENT_MIN_S}
    start, end = clips[0]["at"], max(clips[-1]["at"], min(now, clips[-1]["at"] + 600.0))
    intervals = room_intervals(store, start=start, end=end)
    present = his_presence_s(intervals, start=start, end=end)
    if present < PRESENT_MIN_S:
        return {"frozen": False, "why": "the collector holds under twelve hours with him present",
                "root": str(root), "clips": len(clips), "missing_frames": missing,
                "present_s": round(present, 1), "need_s": PRESENT_MIN_S,
                "span": {"from": clips[0]["ts"], "to": clips[-1]["ts"]}}
    annotate(store, clips, intervals)
    ids = choose(clips)
    by_id = {c["clip"]: c for c in clips}
    sample = {
        "version": SAMPLE_VERSION,
        "frozen_at": _iso(now),
        "present_s": round(present, 1),
        "span": {"from": clips[0]["ts"], "to": clips[-1]["ts"]},
        "held": len(clips),
        "missing_frames": missing,
        "clip_ids": ids,
        "clips": {i: {k: by_id[i][k] for k in ("day", "ts", "crops", "readings", "strata")}
                  for i in ids},
        "strata": strata_table(clips, ids),
    }
    if not store.set_if("state", SAMPLE_KEY, {"json": sample}, expect=None, writer=writer):
        held = frozen(store)
        return {"frozen": True, "sample": held}
    log.info("yardstick: froze %d clips of %d held (%.1f h with him present)",
             len(ids), len(clips), present / 3600.0)
    return {"frozen": True, "sample": sample}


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
    if clip not in (sample.get("clips") or {}):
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
    description = _choice(body, "description", DESCRIPTION_ANSWERS)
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


def frame_path(sample: Mapping[str, Any] | None, root: pathlib.Path, clip: Any, crop: Any
               ) -> pathlib.Path:
    """The stored file of one crop of a frozen clip, or a 400 naming the field."""
    if sample is None:
        raise ConsoleError(409, "the sample is not frozen yet", {"field": "clip"})
    if not isinstance(clip, str) or not clip or clip not in (sample.get("clips") or {}):
        raise _bad("clip", "is not in the frozen sample", clip)
    held = sample["clips"][clip]
    for c in held.get("crops") or ():
        if c.get("crop") == crop:
            return root / str(held["day"]) / pathlib.PurePath(str(c["file"])).name
    raise _bad("crop", "is not a crop of this clip", crop)


__all__ = [
    "DESCRIPTION_ANSWERS", "DOING_ANSWERS", "GIST_ACTIVITIES", "INTERRUPTIBLE_ANSWERS",
    "LABEL_EVENT", "PEOPLE_ANSWERS", "PRESENT_MIN_S", "SAMPLE_KEY", "SAMPLE_N",
    "SOMEONE_ELSE", "choose", "default_crops_dir", "ensure_sample", "frame_path",
    "frozen", "labels", "progress", "read_clips", "strata_table", "validate_label",
]
