"""BRIEF 802 Part A: the guided gesture session, on the console's Yardstick page.

Ryan, 2026-12-04, on gestures: "the gestures make more sense against a pose
model I would think? are we recording them for that use as well?", and,
offered one landmark arm scored on gesture clips only: "yes, let's set it up".
Decision 348 stands: NO live pose or gesture event is built. This module is
the session, its script and its labels; the frames are perception's
(`perception/gestures_kept.py`), kept for a later bench (802 Part B).

THE SESSION. His button posts `start`; this writes the ONE control row
`state.yardstick.gestures` (`CONTROL_KEY`) by `set_if` (two presses cannot
both open one), which perception's capture reads off its tick and, for the
whole session, keeps every frame it receives under
`<gestures root>/<UTC day>/<session>/` (mode 700). `stop` ends it; a session
also ENDS BY ITSELF at the bound it was started with (`BOUND_DEFAULT_S`, 300 s,
at most `BOUND_MAX_S`): THE BOUND EXISTS SO A FORGOTTEN SESSION CANNOT FILL
THE DISK (`BOUND_WHY`, said on the page too). Perception enforces the same
end from the row without waiting for anyone; here the row is settled to it
the next time any gesture route is called. Each start and each end is a
`yardstick.gesture_session` ledger row (source console).

THE SCRIPT. The page shows one prompt at a time with a short countdown, a Next
and a Redo; the prompts (`PROMPTS`) are the brief's sixteen gestures and six
lookalikes, each once NEAR and once FAR (`script`), the page saying which
pass. A lookalike is labelled `none`. The labels come from the script; he
labels nothing afterwards.

THE LABELS. `mark` writes one `yardstick.gesture` ledger row per prompt:
session, prompt, gesture (the label), distance, t_start, t_end (epoch seconds
on THIS box's clock, which the page converts its own to from the offset the
start answered) and `redo_of` (the row it redoes, or null). A redo is a new
row that supersedes the one it names; nothing is ever deleted
(`marks` says which row superseded which). Every POST body is validated here
and a bad one is a 400 naming its field.

THE LIST. `view` lists the sessions from their start rows with what
perception wrote: frames (`frames.jsonl` lines), seconds (first to last frame
received), bytes, and the drops its `capture.json` counted.
"""

from __future__ import annotations

import datetime as dt
import json
import math
import os
import pathlib
import re
import time
from collections.abc import Mapping
from typing import Any

from .errors import ConsoleError

#: The control row perception's capture reads (`gestures_kept.CONTROL_KEY`).
CONTROL_KEY = "yardstick.gestures"
#: One ledger row per prompt marked.
GESTURE_EVENT = "yardstick.gesture"
#: One ledger row per start and per end.
SESSION_EVENT = "yardstick.gesture_session"
SOURCE = "console"

#: The same env name and default as `perception.gestures_kept` (duplicated, not
#: imported: the brain never imports perception).
DIR_ENV = "PERCEPTION_GESTURES_DIR"
DEFAULT_DIR = "~/bench-archive/perception/gestures"
FRAMES = "frames.jsonl"
RECORD = "capture.json"

BOUND_DEFAULT_S = 300
BOUND_MIN_S = 30
#: Perception's own ceiling (`gestures_kept.MAX_BOUND_S`).
BOUND_MAX_S = 900
BOUND_WHY = ("a session ends by itself at its bound so a forgotten session cannot "
             "fill the disk")
DISTANCES: tuple[str, ...] = ("near", "far")
#: The page's countdown before each prompt, seconds.
COUNTDOWN_S = 3
NONE = "none"

#: `(id, what the page says, the label)`: the brief's gestures, then the
#: lookalikes, each labelled `none`.
PROMPTS: tuple[dict[str, str], ...] = tuple(
    {"id": i, "words": w, "gesture": g} for i, w, g in (
        ("stop", "stop (open palm)", "stop"),
        ("shh", "shh (finger to lips)", "shh"),
        ("one_moment", "one moment (raised finger)", "one_moment"),
        ("phone_to_ear", "phone to ear", "phone_to_ear"),
        ("cupped_ear", "hand cupped to ear", "cupped_ear"),
        ("thumbs_up", "thumbs up", "thumbs_up"),
        ("thumbs_down", "thumbs down", "thumbs_down"),
        ("nod", "nod", "nod"),
        ("head_shake", "head shake", "head_shake"),
        ("shrug", "shrug", "shrug"),
        ("wave", "wave", "wave"),
        ("beckon", "beckon", "beckon"),
        ("point_object", "point at an object", "point_object"),
        ("point_robot", "point at the robot", "point_robot"),
        ("point_self", "point at yourself", "point_self"),
        ("peace", "peace sign", "peace"),
        ("scratch_head", "scratch your head", NONE),
        ("stretch", "stretch", NONE),
        ("drink_mug", "drink from a mug", NONE),
        ("chin_on_hand", "chin on hand", NONE),
        ("reach", "reach for something", NONE),
        ("phone_in_front", "hold the phone in front of you", NONE),
    ))
_BY_ID = {p["id"]: p for p in PROMPTS}

SESSION_RE = re.compile(r"^g-\d{8}T\d{6}Z$")
START_FIELDS = frozenset({"bound_s", "passes"})
STOP_FIELDS = frozenset({"session"})
MARK_FIELDS = frozenset({"session", "prompt", "distance", "t_start", "t_end", "redo_of"})
#: One prompt's span at most, and the slack a page's converted clock may carry.
MARK_MAX_S = 60.0
SLACK_S = 2.0
ROWS_CAP = 5_000
SESSIONS_SHOWN = 20


def clock() -> float:
    """This box's wall clock (a seam the tests move)."""
    return time.time()


def default_dir() -> pathlib.Path:
    return pathlib.Path(os.environ.get(DIR_ENV) or DEFAULT_DIR).expanduser()


def _iso(at: float) -> str:
    return dt.datetime.fromtimestamp(at, dt.UTC).isoformat(
        timespec="milliseconds").replace("+00:00", "Z")


def _bad(field: str, why: str, got: Any = None) -> ConsoleError:
    shown = got if isinstance(got, int | float | bool) or got is None else str(got)[:64]
    return ConsoleError(400, f"{field}: {why}", {"field": field, "got": shown})


def _fields(body: Any, allowed: frozenset[str]) -> Mapping[str, Any]:
    if not isinstance(body, Mapping):
        raise _bad("body", "must be a JSON object")
    extra = sorted(set(body) - allowed)
    if extra:
        raise _bad(extra[0], "is not a field here")
    return body


def _number(body: Mapping[str, Any], field: str) -> float:
    v = body.get(field)
    if not isinstance(v, int | float) or isinstance(v, bool) or not math.isfinite(v):
        raise _bad(field, "must be a number of epoch seconds", v)
    return float(v)


def script(passes: tuple[str, ...] | list[str] = DISTANCES) -> list[dict[str, str]]:
    """Every prompt once per pass, the NEAR pass first."""
    return [{**p, "distance": d} for d in DISTANCES if d in passes for p in PROMPTS]


# ------------------------------------------------------------- the row

def control(store: Any) -> dict[str, Any] | None:
    row = store.get("state", CONTROL_KEY)
    body = (row or {}).get("json")
    return body if isinstance(body, dict) else None


def end_of(row: Mapping[str, Any]) -> float:
    end = float(row["started_at"]) + float(row["bound_s"])
    stopped = row.get("stopped_at")
    return min(end, float(stopped)) if stopped is not None else end


def is_open(row: Mapping[str, Any] | None, now: float) -> bool:
    return row is not None and row.get("stopped_at") is None and now < end_of(row)


def _session_row(store: Any, action: str, body: dict[str, Any], *, writer: str,
                 remote: str | None) -> None:
    store.append("ledger", {"source": SOURCE, "json": {
        "event": SESSION_EVENT, "action": action, "remote": remote, **body}}, writer=writer)


def settle(store: Any, now: float, *, writer: str) -> dict[str, Any] | None:
    """The control row, with a session past its bound ended BY the bound."""
    row = control(store)
    if row is None or row.get("stopped_at") is not None or now < end_of(row):
        return row
    ended = dict(row, stopped_at=end_of(row), ended_by="bound")
    if store.set_if("state", CONTROL_KEY, {"json": ended}, expect={"json": row},
                    writer=writer):
        _session_row(store, "end", {"session": row["session"], "ended_by": "bound",
                                    "stopped_at": ended["stopped_at"]},
                     writer=writer, remote=None)
        return ended
    return control(store)


def _current(row: dict[str, Any] | None, now: float) -> dict[str, Any] | None:
    if row is None:
        return None
    left = max(0.0, end_of(row) - now) if is_open(row, now) else 0.0
    return {"row": row, "open": is_open(row, now), "seconds_left": round(left, 1)}


def start(store: Any, body: Any, *, now: float, writer: str, remote: str | None
          ) -> dict[str, Any]:
    """His button. 400 for a bad body, 409 while a session is open."""
    body = _fields(body, START_FIELDS)
    bound = body.get("bound_s", BOUND_DEFAULT_S)
    if not isinstance(bound, int) or isinstance(bound, bool) \
            or not BOUND_MIN_S <= bound <= BOUND_MAX_S:
        raise _bad("bound_s", f"must be whole seconds, {BOUND_MIN_S} to {BOUND_MAX_S}", bound)
    passes = body.get("passes", list(DISTANCES))
    if not isinstance(passes, list) or not passes or len(set(map(str, passes))) != len(passes) \
            or any(p not in DISTANCES for p in passes):
        raise _bad("passes", f"must be a list of {list(DISTANCES)}, each once", passes)
    prior = settle(store, now, writer=writer)
    if is_open(prior, now):
        raise ConsoleError(409, "a gesture session is already open",
                           {"session": prior["session"]})
    stamp = dt.datetime.fromtimestamp(now, dt.UTC)
    sid = "g-" + stamp.strftime("%Y%m%dT%H%M%SZ")
    if prior is not None and prior.get("session") == sid:
        raise ConsoleError(409, "a session started this second; press again", {"session": sid})
    passes = [d for d in DISTANCES if d in passes]
    row = {"session": sid, "day": stamp.strftime("%Y-%m-%d"), "started_at": now,
           "started_ts": _iso(now), "bound_s": bound, "passes": passes,
           "stopped_at": None, "ended_by": None}
    if not store.set_if("state", CONTROL_KEY, {"json": row},
                        expect=None if prior is None else {"json": prior}, writer=writer):
        raise ConsoleError(409, "another start won the race", None)
    _session_row(store, "start", {"session": sid, "day": row["day"], "started_at": now,
                                  "bound_s": bound, "passes": passes},
                 writer=writer, remote=remote)
    return row


def stop(store: Any, body: Any, *, now: float, writer: str, remote: str | None
         ) -> dict[str, Any]:
    """End the session it names. A session already ended answers as it stands."""
    body = _fields(body, STOP_FIELDS)
    sid = body.get("session")
    if not isinstance(sid, str) or not SESSION_RE.match(sid):
        raise _bad("session", "must be a session id", sid)
    row = settle(store, now, writer=writer)
    if row is None or row.get("session") != sid:
        raise _bad("session", "is not the current session", sid)
    if row.get("stopped_at") is not None:
        return row
    ended = dict(row, stopped_at=now, ended_by="stop")
    if not store.set_if("state", CONTROL_KEY, {"json": ended}, expect={"json": row},
                        writer=writer):
        return control(store) or ended
    _session_row(store, "end", {"session": sid, "ended_by": "stop", "stopped_at": now},
                 writer=writer, remote=remote)
    return ended


# ------------------------------------------------------------- the marks

def _gesture_rows(store: Any, session: str | None = None) -> list[dict[str, Any]]:
    rows = store.query("ledger", where={"source": SOURCE, "event": GESTURE_EVENT},
                       order="id", limit=ROWS_CAP) or ()
    out = []
    for r in rows:
        body = r.get("json")
        if isinstance(body, Mapping) and (session is None or body.get("session") == session):
            out.append({**body, "row": int(r["id"]), "ts": r.get("ts")})
    return out


def validate_mark(store: Any, body: Any, row: Mapping[str, Any] | None, *, now: float
                  ) -> dict[str, Any]:
    """The `yardstick.gesture` row's json from a request body, or a 400."""
    body = _fields(body, MARK_FIELDS)
    sid = body.get("session")
    if not isinstance(sid, str) or not SESSION_RE.match(sid):
        raise _bad("session", "must be a session id", sid)
    if row is None or row.get("session") != sid:
        raise _bad("session", "is not the current session", sid)
    prompt = body.get("prompt")
    if not isinstance(prompt, str) or prompt not in _BY_ID:
        raise _bad("prompt", "must be one of the script's prompts", prompt)
    distance = body.get("distance")
    if not isinstance(distance, str) or distance not in (row.get("passes") or DISTANCES):
        raise _bad("distance", f"must be one of {list(row.get('passes') or DISTANCES)}",
                   distance)
    t_start, t_end = _number(body, "t_start"), _number(body, "t_end")
    started, end = float(row["started_at"]), end_of(row)
    if not started - SLACK_S <= t_start < end:
        raise _bad("t_start", "must fall inside the session", t_start)
    if not t_start < t_end <= min(t_start + MARK_MAX_S, now + SLACK_S):
        raise _bad("t_end", f"must follow t_start by at most {MARK_MAX_S:.0f} s and not "
                   "be in the future", t_end)
    redo = body.get("redo_of")
    if redo is not None:
        if not isinstance(redo, int) or isinstance(redo, bool):
            raise _bad("redo_of", "must be the row id it redoes, or null", redo)
        same = [m for m in _gesture_rows(store, sid) if m["row"] == redo]
        if not same or same[0].get("prompt") != prompt or same[0].get("distance") != distance:
            raise _bad("redo_of", "is not a mark of this prompt and pass in this session",
                       redo)
    return {"event": GESTURE_EVENT, "session": sid, "prompt": prompt,
            "gesture": _BY_ID[prompt]["gesture"], "distance": distance,
            "t_start": t_start, "t_end": t_end, "redo_of": redo}


def mark(store: Any, body: Any, *, now: float, writer: str) -> dict[str, Any]:
    row = settle(store, now, writer=writer)
    mark_row = validate_mark(store, body, row, now=now)
    rid = store.append("ledger", {"source": SOURCE, "json": mark_row}, writer=writer)
    return {"row": rid, "mark": mark_row}


def marks(store: Any, session: str) -> list[dict[str, Any]]:
    """Every mark of a session, oldest first, each with the row that
    superseded it (a redo naming it), or null: nothing is deleted."""
    rows = _gesture_rows(store, session)
    by = {m["redo_of"]: m["row"] for m in rows if isinstance(m.get("redo_of"), int)}
    return [{**m, "superseded_by": by.get(m["row"])} for m in rows]


# ------------------------------------------------------------- the list

def session_stats(root: pathlib.Path, day: str, session: str) -> dict[str, Any]:
    """What perception wrote for a session: frames, seconds, bytes, drops."""
    where = root / day / session
    frames = nbytes = 0
    first = last = None
    try:
        with open(where / FRAMES, encoding="utf-8") as handle:
            for line in handle:
                try:
                    d = json.loads(line)
                except ValueError:
                    continue
                at = d.get("received_at")
                frames += 1
                nbytes += int(d.get("bytes") or 0)
                if isinstance(at, int | float):
                    first = at if first is None else min(first, at)
                    last = at if last is None else max(last, at)
    except OSError:
        pass
    record: dict[str, Any] = {}
    try:
        got = json.loads((where / RECORD).read_text("utf-8"))
        record = got if isinstance(got, dict) else {}
    except (OSError, ValueError):
        pass
    return {"frames": frames, "bytes": nbytes,
            "seconds": round(last - first, 3) if first is not None and last is not None
            else 0.0,
            "dropped": record.get("dropped"), "captured": bool(record),
            "capture_open": record.get("open"), "opened_late_s": record.get("opened_late_s"),
            "dir": str(where)}


def view(store: Any, root: pathlib.Path, *, now: float, writer: str) -> dict[str, Any]:
    row = settle(store, now, writer=writer)
    rows = store.query("ledger", where={"source": SOURCE, "event": SESSION_EVENT},
                       order="id", limit=ROWS_CAP) or ()
    starts: list[dict[str, Any]] = []
    ends: dict[str, dict[str, Any]] = {}
    for r in rows:
        body = r.get("json")
        if not isinstance(body, Mapping) or not isinstance(body.get("session"), str) \
                or not SESSION_RE.match(body["session"]):
            continue
        if body.get("action") == "start" and isinstance(body.get("day"), str):
            starts.append(dict(body))
        elif body.get("action") == "end":
            ends[body["session"]] = dict(body)
    shown = []
    for s in reversed(starts[-SESSIONS_SHOWN:]):
        sid = s["session"]
        end = ends.get(sid) or {}
        live = sum(1 for m in marks(store, sid) if m["superseded_by"] is None)
        shown.append({"session": sid, "day": s["day"], "started_at": s.get("started_at"),
                      "bound_s": s.get("bound_s"), "passes": s.get("passes"),
                      "ended_by": end.get("ended_by"), "stopped_at": end.get("stopped_at"),
                      "marks": live, **session_stats(root, s["day"], sid)})
    return {"now": now, "current": _current(row, now),
            "script": script((row or {}).get("passes") or DISTANCES) if row else script(),
            "prompts": list(PROMPTS), "countdown_s": COUNTDOWN_S,
            "bound_default_s": BOUND_DEFAULT_S, "bound_min_s": BOUND_MIN_S,
            "bound_max_s": BOUND_MAX_S, "bound_why": BOUND_WHY,
            "marks": marks(store, row["session"]) if row else [],
            "sessions": shown, "returned": len(shown), "total": len(starts)}


__all__ = ["BOUND_DEFAULT_S", "BOUND_MAX_S", "BOUND_WHY", "CONTROL_KEY", "DISTANCES",
           "GESTURE_EVENT", "PROMPTS", "SESSION_EVENT", "clock", "default_dir", "mark",
           "marks", "script", "session_stats", "settle", "start", "stop", "view"]
