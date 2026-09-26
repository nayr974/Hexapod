"""Task 112 B.3: the mind domain routes, the object list, and the run derivations.

Three things the Organism View needs and the API has no route for.

**THE PRIVACY RULE GOVERNS THE MIND ROUTES ABSOLUTELY.** A preoccupation, a
curiosity, an opinion, an intention are *his words*. These routes carry
**lengths, stamps, labels and counts** and never the text — not truncated, not
a preview, not "the first forty characters". A view that shows how many
curiosities there are and how old they are is useful; one that shows what they
say is a transcript, and the console already has a Prompt view whose whole
design is about not being that.
"""

from __future__ import annotations

import datetime as _dt
import logging
import math
from collections.abc import Mapping
from typing import Any

log = logging.getLogger(__name__)

#: The mind state keys this module serves, and what each one's items are called
#: inside its payload. A key not here is not served -- the list is a whitelist
#: for the same reason `/api/series`' is.
MIND_DOMAINS: dict[str, dict[str, Any]] = {
    #: TASK 112 B.5 group 4. Every entry below is now the WRITER's own field
    #: name, checked in its source. Three were wrong and two domains are not
    #: pages at all; `goals` and `interests` are gone entirely.
    #:
    #: WAS `items: None`, which sends the reader down the singleton branch to
    #: `body["text"]` -- and `mind/preoccupation.py:169` writes `concerns`, a
    #: LIST. So this page reported `n: 0` for ever.
    "preoccupation": {"key": "mind.preoccupation", "items": "concerns",
                      "what": "what the robot keeps returning to"},
    #: `items` is not a key `mind.curiosity` has. Its row is
    #: `{top_question, top_salience, ts, resolved_refractory}` and the
    #: curiosities themselves are INDIVIDUAL state rows keyed `curiosity.<slug>`
    #: (~170 of them), so this is not a field rename: it needs a state-prefix
    #: scan returning a count and a distribution, never the keys, which are
    #: slugified from his conversation. `needs` says so on the response.
    "curiosity": {"key": "mind.curiosity", "items": "items",
                  "needs": "a state-prefix scan of `curiosity.%`: the "
                           "curiosities are one row each, not a list on this "
                           "row, and their keys are his words",
                  "what": "open questions it has not resolved"},
    #: The field name was right; the SHAPE was not. `becoming.py:1352` keeps
    #: `opinions` as a DICT keyed by id, and the reader accepted only a list.
    "opinions": {"key": "mind.opinions", "items": "opinions",
                 "what": "positions it has formed"},
    "intentions": {"key": "mind.intentions", "items": "intentions",
                   "what": "what it means to do"},
    #: `mind.reverie` HAS NO STATE ROW -- `mind/reverie.py` has a `WRITER` name
    #: and no `STATE` constant, and its output lives as `curiosity.reverie-<id>`
    #: rows. Same prefix-scan prerequisite as `curiosity`.
    "reverie": {"key": "mind.reverie", "items": "items",
                "needs": "a state-prefix scan of `curiosity.reverie-%`: there "
                         "is no `mind.reverie` row at all",
                "what": "what it thought about when idle"},
    #: WAS `items: "beliefs"`; `mind/belief.py:115` writes `conjectures`, and a
    #: DICT keyed by cell rather than a list.
    "belief": {"key": "mind.belief", "items": "conjectures",
               "what": "what it takes to be so"},
    #: `goals` and `interests` ARE GONE. Nothing in this store writes
    #: `mind.goals` or `mind.interests` -- checked against every writer, and
    #: `becoming.py:1445` says so in its own gap text ("no interests engine in
    #: this slice"). What exists is gap PROSE inside
    #: `state["mind.becoming"].gaps`, which is his words and not a list of
    #: items. A whitelisted name that can never fill is worse than a 404: the
    #: 404 names what exists, and the empty page implies a writer.
}
DOMAIN_NAMES = tuple(sorted(MIND_DOMAINS))

#: Items returned by a list route before it truncates.
ITEM_LIMIT = 200

#: `entities` rows a single object listing may scan.
OBJECT_SCAN = 5000

#: A run page's turns lookup is bounded by the page, not the table.
RUN_TURN_SCAN = 2000


def _epoch(value: Any) -> float | None:
    if isinstance(value, int | float):
        return float(value)
    if not isinstance(value, str) or not value:
        return None
    try:
        return _dt.datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None


def _age(ts: Any, now: float) -> float | None:
    at = _epoch(ts)
    return None if at is None else round(max(0.0, now - at), 1)


def _payload(row: Any) -> dict[str, Any]:
    body = (row or {}).get("json")
    return body if isinstance(body, dict) else {}


def _text_shape(value: Any, now: float, extra: Mapping[str, Any] | None = None
                ) -> dict[str, Any]:
    """What a text-bearing item is allowed to expose. NEVER the text.

    `chars` and `words` say how much there is; `label` and `kind` are the
    robot's own enumerations, not his prose; `age_s` says how stale. A reader
    can see that there are four curiosities, the oldest a day old and the
    longest 300 characters, and cannot read one.
    """
    body = value if isinstance(value, Mapping) else {}
    text = body.get("text") if isinstance(body.get("text"), str) else (
        value if isinstance(value, str) else "")
    out: dict[str, Any] = {
        "chars": len(text),
        "words": len(text.split()) if text else 0,
        "age_s": _age(body.get("ts") or (extra or {}).get("ts"), now),
    }
    #: Labels and enumerations are the robot's vocabulary, not his: a
    #: curiosity's `topic` is a word the mind chose. Carried when it is short
    #: enough to be a label rather than a sentence.
    for field in ("label", "kind", "topic", "state", "status"):
        got = body.get(field)
        if isinstance(got, str) and 0 < len(got) <= 40 and " " not in got.strip():
            out[field] = got
    if isinstance(body.get("id"), str | int):
        out["id"] = body["id"]
    return out


def mind_domain(store: Any, name: str, *, now: float | None = None,
                limit: int | None = None) -> dict[str, Any]:
    """One mind domain: how many, how old, how long. Never what they say."""
    spec = MIND_DOMAINS.get(name)
    if spec is None:
        raise KeyError(name)
    now = float(now if now is not None else _dt.datetime.now(_dt.UTC).timestamp())
    want = ITEM_LIMIT if limit is None else max(1, min(int(limit), ITEM_LIMIT))

    try:
        body = _payload(store.get("state", spec["key"]))
    except Exception:  # noqa: BLE001 - a domain shows what it can
        log.warning("console: %s could not be read", spec["key"], exc_info=True)
        body = {}

    absent: dict[str, str] = {}
    if not body:
        absent[name] = f"state {spec['key']} has no row yet"

    items: list[dict[str, Any]] = []
    truncated = None
    #: TASK 112 B.5: a domain that needs a capability this route does not have
    #: says so, instead of reporting an empty list as a measurement.
    if spec.get("needs"):
        absent[f"{name}.items"] = f"not served yet: needs {spec['needs']}"
    if spec["items"]:
        raw = body.get(spec["items"])
        #: A DICT KEYED BY ID IS A COLLECTION TOO. `mind.opinions`
        #: (`becoming.py:1352`) and `mind.belief`'s `conjectures`
        #: (`belief.py:115`) are both dicts, and a reader that accepted only a
        #: list recorded "carries no list" about a row that carried every item
        #: it asked for. The keys are ids and are not returned -- only the
        #: values are shaped -- so this adds no text of his to the response.
        if isinstance(raw, dict):
            raw = list(raw.values())
        if isinstance(raw, list):
            for item in raw[:want]:
                items.append(_text_shape(item, now, body))
            if len(raw) > want:
                truncated = "limit"
        elif body:
            absent[f"{name}.{spec['items']}"] = (
                f"state {spec['key']} carries no `{spec['items']}` list or dict")
    else:
        #: A singleton domain: the one item, or none. No domain uses this branch
        #: since `preoccupation` was re-pointed at its `concerns` LIST -- it is
        #: kept for one that needs it rather than deleted, and the fact that
        #: nothing exercises it is recorded here rather than left to be found.
        if body.get("text"):
            items.append(_text_shape(body, now))

    return {
        "domain": name,
        "what": spec["what"],
        "state_key": spec["key"],
        "n": len(items),
        "items": items,
        "truncated": truncated,
        "updated_age_s": _age(body.get("ts"), now),
        "absent": absent,
        #: Said on every response, so nobody has to infer it from the shape.
        "privacy": "lengths, stamps and labels only; this route never carries "
                   "the text, which is his",
    }


def mind_domains(store: Any, *, now: float | None = None) -> dict[str, Any]:
    """The catalogue: every domain, its count and its age. No items."""
    now = float(now if now is not None else _dt.datetime.now(_dt.UTC).timestamp())
    out = []
    for name in DOMAIN_NAMES:
        one = mind_domain(store, name, now=now, limit=1)
        out.append({"domain": name, "what": one["what"],
                    "state_key": one["state_key"],
                    "n": one["n"], "updated_age_s": one["updated_age_s"],
                    "present": not one["absent"]})
    return {"domains": out, "privacy": "counts and ages only"}


def objects(store: Any, *, now: float | None = None,
            limit: int | None = None) -> dict[str, Any]:
    """Located objects with what the store knows of their bearing.

    **THE ROBOT-RELATIVE BEARING IS NOT DERIVABLE HERE, and this route says so
    rather than computing something that looks like one.** `state.body_pose`
    carries `yaw_deg` and `pitch_deg` and **no position** (`row_keys.py:
    BODY_POSE_WRITES`), and nothing else in the store records where the robot
    is. A bearing from the robot to an object needs both poses; with only the
    object's, the honest answer is `null` with the reason, and
    `/api/perception/object_bearing` -- which asks the Pi, the one party that
    knows its own pose -- is where a real bearing comes from.

    What IS derivable and is carried: the object's map-frame position, its
    direction and distance **from the map origin**, and the body's current yaw,
    so a page can draw the map and label the heading without pretending the two
    have been combined.
    """
    now = float(now if now is not None else _dt.datetime.now(_dt.UTC).timestamp())
    want = ITEM_LIMIT if limit is None else max(1, min(int(limit), ITEM_LIMIT))
    try:
        rows = list(store.query("entities", where={"kind": "object"},
                                limit=OBJECT_SCAN))
    except Exception:  # noqa: BLE001
        log.warning("console: entities could not be read for objects", exc_info=True)
        rows = []
    try:
        pose = _payload(store.get("state", "body_pose"))
    except Exception:  # noqa: BLE001
        pose = {}

    out = []
    without_xy = 0
    for row in rows[:want]:
        x, y = row.get("x"), row.get("y")
        has_xy = isinstance(x, int | float) and isinstance(y, int | float)
        #: TASK 112 B.5: count the rows that CANNOT give a map bearing, so the
        #: two derived fields get a reason instead of a silent null on every one.
        if not has_xy:
            without_xy += 1
        out.append({
            "key": row.get("key"),
            "label": row.get("label"),
            "frame": row.get("frame"),
            "x": x, "y": y, "z": row.get("z"), "yaw": row.get("yaw"),
            "confidence": row.get("confidence"),
            "source": row.get("source"),
            "last_seen_age_s": _age(row.get("last_seen"), now),
            #: From the MAP ORIGIN, and named that way. Not a bearing from the
            #: robot, which the store cannot give.
            "map_bearing_deg": round(math.degrees(math.atan2(y, x)), 2)
            if has_xy else None,
            "map_range_m": round(math.hypot(x, y), 3) if has_xy else None,
            #: Always null, always with its reason in `absent`.
            "robot_bearing_deg": None,
        })

    absent_objects: dict[str, str] = {}
    if without_xy:
        #: TASK 112 B.5: `map_bearing_deg` and `map_range_m` are derived from `x`
        #: and `y`, and `perception`'s object rows carry neither on this store --
        #: `IDENTITY_TF` means the bearing is the camera's and `x`/`y`/`z` are
        #: "never written" (`console/perception_views.py:1007`). So both fields
        #: were null on every row with no reason beside them, which is the one
        #: thing this surface's `absent` exists to prevent.
        absent_objects["objects[].map_bearing_deg"] = (
            f"{without_xy} of {len(out)} rows carry no `x`/`y`: the object rows "
            "are written in the camera frame (`IDENTITY_TF`) and their x/y/z are "
            "never written, so a map bearing is not derivable for them")
        absent_objects["objects[].map_range_m"] = (
            absent_objects["objects[].map_bearing_deg"])

    return {
        "n": len(out),
        "objects": out,
        "truncated": "limit" if len(rows) > want else None,
        "body_yaw_deg": pose.get("yaw_deg"),
        "body_pose_age_s": _age(pose.get("ts"), now),
        "absent": {
            **absent_objects,
            "objects[].robot_bearing_deg":
                "state.body_pose carries yaw_deg and pitch_deg and NO position, "
                "and nothing else in the store records where the robot is, so a "
                "robot-relative bearing is not derivable here. "
                "GET /api/perception/object_bearing asks the Pi, which knows "
                "its own pose.",
        },
    }


def run_derivations(store: Any, runs: list[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Add `trigger` and `was_silent` to a page of runs, from existing rows.

    `trigger` is the user turn's `source` (`voice`, `web`, `overheard`) joined
    on `run_id`; `was_silent` is the run reaching `SILENT`, or its turn's
    `speech_outcome` saying so. Both already exist; neither had a column.

    **One query for the whole page**, not one per run: the run ids go in as an
    `IN`. A per-row join here would make `/api/runs` slower in proportion to
    the page it is serving.
    """
    ids = [r.get("run_id") for r in runs if r.get("run_id")]
    by_run: dict[str, dict[str, Any]] = {}
    if ids:
        try:
            for row in store.query("turns", where={"run_id": ids},
                                   limit=RUN_TURN_SCAN):
                rid = row.get("run_id")
                if not rid:
                    continue
                slot = by_run.setdefault(rid, {})
                if row.get("role") == "user" and row.get("source"):
                    slot["trigger"] = row["source"]
                if row.get("speech_outcome"):
                    slot["speech_outcome"] = row["speech_outcome"]
        except Exception:  # noqa: BLE001
            log.warning("console: turns could not be read for run derivations",
                        exc_info=True)

    out = []
    for run in runs:
        got = by_run.get(run.get("run_id") or "", {})
        outcome = got.get("speech_outcome")
        out.append({
            **run,
            #: `null`, not "unknown": no user turn carries a source for this
            #: run, which is a different fact from a run triggered by nothing.
            "trigger": got.get("trigger"),
            "was_silent": (run.get("state") == "SILENT") or (outcome == "silent"),
        })
    return out


# --------------------------------------------------------------- the rhythm


#: TASK 112 C.5. `mind/rhythm.py` is the writer and the writer is what this was
#: read off, not a row census: `cell_key` (`rhythm.py:116-119`) is
#: `f"{'wknd' if weekday >= 5 else 'wkdy'}:{hour}"`, so the grid is **two
#: classes by twenty-four hours, 48 cells** -- NOT the 7x48 of RRRobot's
#: heatmap, which was day-of-week by half-hours. The brief's note carried
#: RRRobot's shape across; this route carries the one the robot actually keeps.
RHYTHM_BASELINE_KEY = "mind.rhythm_baseline"
RHYTHM_NOW_KEY = "mind.rhythm_now"
RHYTHM_CLASSES = ("wkdy", "wknd")
RHYTHM_HOURS = 24

#: Every field `fold_day` writes on a coarse cell (`rhythm.py:228-250`), with
#: the count beside each probability. **The count is not decoration**: an
#: unvisited hour and an hour seen once at p=0 are the same colour and are not
#: the same fact, and `n` is the only thing that tells them apart.
RHYTHM_CELL_FIELDS = (
    ("presence_p", "n"),
    ("music_p", "music_n"),
    ("heard_per_hr", "heard_n"),
)


def mind_rhythm(store: Any, *, now: float | None = None) -> dict[str, Any]:
    """The rhythm baseline as a grid, and where the robot is in it.

    Counts and probabilities. No text: a deviation carries its `kind` and its
    cell, which are labels, and this route serves neither the brief's words nor
    anybody else's.
    """
    now = float(now if now is not None else _dt.datetime.now(_dt.UTC).timestamp())
    absent: dict[str, str] = {}
    baseline = _state_body(store, RHYTHM_BASELINE_KEY, absent)
    current = _state_body(store, RHYTHM_NOW_KEY, absent)

    coarse = baseline.get("cells_coarse")
    coarse = coarse if isinstance(coarse, Mapping) else {}
    if not coarse:
        absent["cells"] = (
            f"state {RHYTHM_BASELINE_KEY} carries no `cells_coarse` yet; the "
            "baseline is folded by the nightly rhythm faculty, one day at a time"
        )

    cells: list[dict[str, Any]] = []
    for klass in RHYTHM_CLASSES:
        for hour in range(RHYTHM_HOURS):
            key = f"{klass}:{hour}"
            row = coarse.get(key)
            row = row if isinstance(row, Mapping) else {}
            cell: dict[str, Any] = {"cell": key, "class": klass, "hour": hour}
            for value_field, count_field in RHYTHM_CELL_FIELDS:
                count = _int_or_none(row.get(count_field))
                cell[count_field] = 0 if count is None else count
                #: **NULL, not 0.0, for a cell never folded.** A probability of
                #: zero is a reading -- "this hour has been seen and he was not
                #: here" -- and an unfolded hour is not that. The count beside
                #: it is 0 either way, so the value is the only place the
                #: difference can live.
                cell[value_field] = (
                    _float_or_none(row.get(value_field)) if cell[count_field] else None
                )
            cells.append(cell)

    here = current.get("cell") if isinstance(current.get("cell"), str) else None
    if here is None:
        absent["now.cell"] = f"state {RHYTHM_NOW_KEY} has no `cell` yet"
    deviations = current.get("deviations")
    deviations = deviations if isinstance(deviations, list) else []
    folded = baseline.get("days_folded")
    folded = folded if isinstance(folded, list) else []

    return {
        "view": "rhythm",
        "shape": {"classes": list(RHYTHM_CLASSES), "hours": RHYTHM_HOURS,
                  "cells": len(cells)},
        "cells": cells,
        "now": {
            "cell": here,
            "confidence": current.get("confidence")
            if isinstance(current.get("confidence"), str) else None,
            "deviations": len(deviations),
            "kinds": sorted({str(d.get("kind")) for d in deviations
                             if isinstance(d, Mapping) and d.get("kind")}),
        },
        "days_folded": len(folded),
        "updated_age_s": _age(baseline.get("updated"), now),
        "absent": absent,
        "privacy": "counts and probabilities only; a deviation carries its kind "
                   "and its cell, never any words",
    }


def _state_body(store: Any, key: str, absent: dict[str, str]) -> Mapping[str, Any]:
    row = None
    try:
        row = store.get("state", key)
    except Exception:  # noqa: BLE001 - a console read never costs a turn
        absent[key] = f"the `state` read for {key} failed"
        return {}
    if not row:
        absent[key] = f"state {key} has no row yet"
        return {}
    body = row.get("json")
    return body if isinstance(body, Mapping) else {}


def _int_or_none(value: Any) -> int | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return int(value)


def _float_or_none(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return round(float(value), 4)
