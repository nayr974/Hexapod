"""`faces.json`: the path by which gaze reaches the body TODAY. Part B.5.

Against `docs/rules/perception.md` **section 12** and **caveats 11, 12 and 15**,
and verified against the client that is actually deployed on the robot
(`/venvs/apps_venv/lib/python3.12/site-packages/rrrobot/wide_face_client.py`,
read read-only over ssh on 2026-09-12; the numbers and quotes below are from
that file, not from the rules file's transcription of it).

WHAT THIS IS FOR. Body protocol v1 carries no gaze frame (rules 12: "sections 3
and 4 list `chat.send`, `chat.abort`, `chat.overheard`, `chat.bind` up and
twelve frames down, none carrying a face or a head target"). What exists is a
**pull**: the Pi's `WideFaceClient` polls `faces.json` at `FACE_WIDE_POLL_HZ`
(4.0) and hands `WideAttentionSelector` a normalised bbox, which becomes a 2 s
ROI hint for its own Coral tracker. `docs/contracts/proposals/gaze-frame-v2.md`
is what replaces that in Phase 5 and is NOT this slice's; this module keeps the
existing path alive with **no contract change at all**.

THE DOCUMENT IS EXACTLY FOUR KEYS AND EACH FACE EXACTLY SEVEN, BECAUSE THE
DEPLOYED CLIENT PARSES THEM. `parse_faces_json` reads `frame.w`, `frame.h`,
`ts`, and per face `bbox`, `landmarks`, `pid`, `track_id`, `label`, `status`.
Three consequences are load-bearing and each is pinned by a test:

  * **`ts` must be a NUMBER.** The client does `float(payload.get("ts") or 0.0)`
    at the top of the parse. An ISO string raises `ValueError` there, which
    `_poll_once` catches as "wide-face parse failed" and turns into
    `ok=False` -- so an ISO `ts` does not degrade the feed, it **kills** it.
    `state.room_now.ts` is ISO because `store.md` says so; this is a different
    document with a different reader, and it is epoch seconds.
  * **`frame.w`/`frame.h` must be > 0**, or the client returns `((), ts)` --
    an empty reading -- whatever the `faces` list holds. They are the
    **decoded** frame's size (1920x1080 on this box), which is the space
    `Detection.bbox` is already in (`detect_faces.Detection`: "One face, in
    decoded-frame pixels"). The client normalises by them, so serving 1920x1080
    where RRRobot served 2304x1296 is resolution-independent by construction --
    same sensor mode, same 98 degree HFOV, same FOV (rules 10, "Sensor mode").
  * **Nothing else is added.** `gaze-frame-v2.md`'s `frame_ts` and normalised
    `image` belong to the **pushed** frame; putting them here would mean the
    compatibility claim ("pointing the deployed Pi at us is a URL change and
    nothing else") could no longer be tested against the deployed parser.

`attentive` is served and the deployed `parse_faces_json` **drops it on the
floor** -- it is in rules 3's "Where it goes" row and in the old
`debug_http.py`'s document, and no consumer in `rrrobot/` reads it (checked:
`grep attentive` over the installed package finds only an unrelated comment).
It is served anyway, because the brief names the field and because a field the
document has always carried is not ours to retire in a compatibility shim.
Caveat 5 is the standing note that this flag has no prompt consumer either.

--------------------------------------------------------------------------
CAVEAT 8 AT THIS SEAM, AND WHY `ts` IS THE LAST FRESH FRAME'S CLOCK
--------------------------------------------------------------------------

This stage is called on every tick like every other (`tick.Stage`), including
the stale ones. What it must NOT do is either of the two obvious things:

  * **Rebuild the face list on a stale tick.** `tracker.detected()` is
    `misses == 0` (rules 12's own definition of the feed's source), and a stale
    tick runs `assign([])`, so every track picks up a miss and `detected()` is
    empty on the FIRST 304. At 8 Hz with a 5.5 Hz fresh rate that is about a
    third of ticks, so a rebuild-every-tick feed would flap between "one face"
    and "an empty room" at ~3 Hz and the Pi's selector would drop its target
    over and over. The document describes **the last frame that was actually
    looked at**, which is what `camera: "unchanged"` has always meant.
  * **Advance `ts` on a stale tick.** That is caveat 8 exactly -- "a camera
    that freezes on one frame keeps everyone present until the fetch errors" --
    transplanted into the gaze path, where it would hold the robot's head on a
    face that left the room minutes ago. `ts` is the wall clock of the last
    **fresh** frame the faces came from, so a frozen camera's document ages,
    and the serving route refuses it past `STALE_S`.

So: `camera` is what THIS tick saw (`new` | `unchanged` | `error`), `ts` is
when the faces in it were seen, and the two together are the whole freshness
story. A dark or errored camera clears the face list -- the old service's error
branch did `assign([])` then published -- and leaves `ts` where it was, so the
document goes stale on its own rather than asserting an empty room forever.

--------------------------------------------------------------------------
WHERE THE DOCUMENT GOES: A FILE, NOT A STORE ROW
--------------------------------------------------------------------------

The brief serves it "from the console API under the token rule", and the
console API is in the **brain's** process while this is in perception's, on a
different venv. Three transports were possible and two are wrong:

  * **A `state` row through the store socket** -- rejected. B.3 measured the
    `set` round trip at up to 25.4 ms and cut `state.room_now` to 0.23 Hz for
    exactly this reason: eight writes a second into the live brain's asyncio
    loop, each firing the markdown view hook, for a document nobody's decision
    depends on being in SQLite.
  * **Perception serving its own HTTP port**, as RRRobot's `debug_http.py` did
    on 18791 -- rejected by the brief ("served from the console API under the
    token rule") and by rules 14, which drops that server.
  * **A file, written atomically, read by the route** -- taken. It is RRRobot's
    own shape for every piece of published state ("Every write is an atomic
    tmp-then-rename", rules 13), it crosses the venv boundary with no shared
    dependency, and the default lives on **tmpfs** under `$XDG_RUNTIME_DIR`
    beside the store socket the brain's unit already creates, so an 8 Hz
    rewrite costs no disk.

The route (`brain/src/brain/console/api.py`, `GET /api/perception/faces.json`)
is the only reader, it requires the console token, and it refuses to serve a
document older than `STALE_S`.
"""

from __future__ import annotations

import contextlib
import json
import logging
import os
import pathlib
import tempfile
import time
from dataclasses import dataclass
from typing import Any

from .ingest_head import CAMERA_FROZEN, CAMERA_OK, FrameSlot

log = logging.getLogger(__name__)

#: The three words the `camera` field has ever carried (rules 12, "Fields").
#: They are NOT `ingest_head`'s four states: that vocabulary is `ok | frozen |
#: dark | error` and is the room model's, and this document's is the body's.
#: The mapping is in `camera_word` and it is deliberately lossy -- a frozen
#: camera reads as `unchanged` here, which is precisely what it looks like on
#: the wire, and what makes it detectable is `ts` not moving, not a new word
#: the deployed client has never seen.
CAMERA_NEW = "new"
CAMERA_UNCHANGED = "unchanged"
CAMERA_FEED_ERROR = "error"

#: The document's keys and each face's keys, in the order `debug_http.py:911-935`
#: built them (rules 12, "Fields"). Named as data so a test can assert the set
#: is exactly this and no more -- the compatibility claim is "the same fields",
#: and a claim nothing checks is a hope.
DOCUMENT_FIELDS = ("ts", "camera", "frame", "faces")
FACE_FIELDS = ("track_id", "status", "label", "pid", "attentive", "bbox", "landmarks")

#: How old the document may be before the serving route refuses it. The Pi's
#: own window, taken from the deployed client's caller rather than chosen here:
#: rules 12, "Body poll" -- "snapshot stale after 1.5 s". Serving something the
#: Pi would itself have thrown away is the only way this feed could mislead it.
STALE_S = 1.5

#: `FACE_WIDE_POLL_HZ`'s default on the robot, for the bench probe and the
#: results (`rrrobot/config.py:188`, read on the Pi 2026-09-12).
BODY_POLL_HZ = 4.0

#: The environment name both sides read. Perception writes it, the brain's
#: console route reads it; `deploy/perception.env.example` and
#: `deploy/brain.env.example` carry the same absolute path for the same reason
#: `PERCEPTION_STORE_SOCKET` and `BRAIN_STORE_SOCKET` do.
PATH_ENV = "PERCEPTION_FACES_PATH"


def default_faces_path() -> str:
    """`$XDG_RUNTIME_DIR/hexapod/faces.json`, else under the state directory.

    tmpfs first, on purpose: this file is rewritten at the tick rate and holds
    nothing that should survive a reboot. `$XDG_RUNTIME_DIR/hexapod` is the
    directory `deploy/brain.service`'s `RuntimeDirectory=hexapod` already
    creates for the store socket, and both units run as the same user. With no
    runtime directory (a bare shell, a test) it falls back to the same state
    directory every other Hexapod file uses, so nothing has to special-case it.

    **AND THE CONDITION UNDER WHICH THAT IS SAFE, WHICH USED NOT TO BE WRITTEN
    HERE** (task 111 D.7). Living in another unit's `RuntimeDirectory` means
    that unit's stop DELETES this file: `RuntimeDirectoryPreserve` defaults to
    `no`. It is safe here for two reasons together, and neither alone is enough:
    this writer rewrites the file every tick, so the loss is bounded by one
    tick; and an absent file makes the console show no faces, which is the
    truthful answer for a perception that has not published yet.

    `sev.default_pause_path` met NEITHER condition and that is the defect D.7
    fixed: the pause file is written ONCE and read for ever, and an absent
    pause file reads as RUNNING -- so a brain stop silently resumed SEV and left
    no row. A file that goes in this directory is written continuously AND has a
    harmless absent-value; anything else belongs under perception's own name.
    """
    runtime = os.environ.get("XDG_RUNTIME_DIR")
    if runtime:
        return str(pathlib.Path(runtime) / "hexapod" / "faces.json")
    return str(pathlib.Path("~/.local/state/hexapod/faces.json").expanduser())


def faces_path_from_env(env: Any = None) -> str:
    env = os.environ if env is None else env
    return env.get(PATH_ENV) or default_faces_path()


def camera_word(slot: FrameSlot) -> str:
    """`ingest_head`'s four states -> the body's three words.

    `ok` + a fresh frame is `new`; `ok`/`frozen` without one is `unchanged`;
    `dark` and `error` are `error`. The frozen case is the interesting one and
    it is not a lie: on the wire a frozen camera IS an unchanged frame, which
    is why caveat 8 was invisible for fourteen hours. What makes it visible
    here is that `ts` stops moving, and the serving route refuses a document
    older than `STALE_S` -- a mechanism the deployed client needs no change to
    benefit from.
    """
    if slot.camera == CAMERA_OK and slot.fresh:
        return CAMERA_NEW
    if slot.camera_ok or slot.camera == CAMERA_FROZEN:
        return CAMERA_UNCHANGED
    return CAMERA_FEED_ERROR


def _landmarks(value: Any) -> list[list[float]] | None:
    if value is None:
        return None
    try:
        return [[round(float(x), 2), round(float(y), 2)] for x, y in value]
    except (TypeError, ValueError):  # a malformed landmark costs the field, not the face
        return None


def face_row(track: Any) -> dict[str, Any]:
    """One `faces[]` entry: `FACE_FIELDS`, in pixels of the decoded frame.

    `bbox` is `[x, y, w, h]` because that is what the deployed client unpacks
    (`x, y, w, h = (float(v) for v in bbox)`), while `Track.bbox` is
    `(x1, y1, x2, y2)` -- the conversion is here and nowhere else. `label` is
    the identity or `None`; `pid` is the anonymous-person id (rules 5) or
    `None`, and the client coerces it to `str` so a `[LOOK:<pid>]` tag matches.
    """
    x1, y1, x2, y2 = track.bbox
    return {
        "track_id": track.track_id,
        "status": track.status,
        "label": track.label,
        "pid": track.pid,
        "attentive": bool(track.attentive),
        "bbox": [round(float(x1), 2), round(float(y1), 2),
                 round(float(x2 - x1), 2), round(float(y2 - y1), 2)],
        "landmarks": _landmarks(track.landmarks),
    }


def faces_document(tracks: Any, *, frame_wh: tuple[int, int] | None,
                   camera: str, ts: float) -> dict[str, Any]:
    """The whole document. **Pure**: no clock, no disk, no tracker state.

    `ts` and `camera` are passed in rather than read, so the same function
    renders a live tick and a replayed one, and every test that asserts the
    compatibility claim asserts it on a value it chose.
    """
    w, h = frame_wh if frame_wh else (0, 0)
    return {
        "ts": round(float(ts), 3),
        "camera": camera,
        "frame": {"w": int(w), "h": int(h)},
        "faces": [face_row(t) for t in tracks],
    }


def write_document(path: str | os.PathLike[str], document: dict[str, Any]) -> int:
    """Atomic tmp-then-rename, rules 13's shape. Returns the bytes written."""
    target = pathlib.Path(path).expanduser()
    target.parent.mkdir(parents=True, exist_ok=True)
    blob = json.dumps(document, separators=(",", ":")).encode()
    fd, tmp = tempfile.mkstemp(dir=str(target.parent), prefix=f".{target.name}.",
                               suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(blob)
        os.replace(tmp, target)
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(tmp)
        raise
    return len(blob)


@dataclass
class FeedCounters:
    ticks: int = 0
    rebuilds: int = 0          # ticks that took a new face list from the tracker
    holds: int = 0             # stale ticks that kept the previous one
    errors: int = 0            # ticks with a dark/errored camera
    writes: int = 0
    write_failures: int = 0
    bytes_last: int = 0
    max_faces: int = 0

    def as_dict(self) -> dict[str, int]:
        return dict(self.__dict__)


class FacesFeed:
    """The `faces.json` document, rebuilt per tick, as one `tick.Stage`.

    Named `faces_feed` so the ring's stage table reads
    `fetch, decode, detect, identify, assign, update, room, faces_feed, publish`
    and the write's cost is its own column rather than hiding inside `room`.

    It is attached AFTER `PersonsStage`, because `tracker.detected()` is only
    `misses == 0` for this tick once `assign_stage` has run.
    """

    name = "faces_feed"

    def __init__(self, persons: Any, faces: Any = None, *,
                 path: str | os.PathLike[str] | None = None,
                 wall: Any = time.time,
                 write: bool = True) -> None:
        self.persons = persons
        self.faces = faces
        self.path = str(path) if path is not None else faces_path_from_env()
        self._wall = wall
        self.write = write
        self.counters = FeedCounters()
        self._frame_wh: tuple[int, int] | None = None
        self._rows: list[dict[str, Any]] = []
        self._fresh_ts: float = 0.0
        self.document: dict[str, Any] = faces_document(
            (), frame_wh=None, camera=CAMERA_FEED_ERROR, ts=0.0)

    # ---- the stage ---------------------------------------------------

    def __call__(self, slot: FrameSlot) -> None:
        self.counters.ticks += 1
        camera = camera_word(slot)

        if camera == CAMERA_NEW:
            wh = getattr(getattr(self.faces, "last", None), "frame_wh", None)
            if wh:
                self._frame_wh = (int(wh[0]), int(wh[1]))
            # rules 12, "Feed": "rebuilt per tick from live tracks
            # (`misses == 0`)". `TrackManager.detected()` is that set and its
            # docstring cites this row.
            self._rows = [face_row(t) for t in self.persons.tracker.detected()]
            self._fresh_ts = float(self._wall())
            self.counters.rebuilds += 1
            self.counters.max_faces = max(self.counters.max_faces, len(self._rows))
        elif camera == CAMERA_UNCHANGED:
            self.counters.holds += 1
        else:
            # Dark or errored: the old service's error branch aged the tracks
            # and published. There is nothing to point a head at, and `ts` is
            # left where it was so the document ages out instead of asserting
            # an empty room as a fresh fact.
            self._rows = []
            self.counters.errors += 1

        self.document = {
            "ts": round(self._fresh_ts, 3),
            "camera": camera,
            "frame": {"w": (self._frame_wh or (0, 0))[0],
                      "h": (self._frame_wh or (0, 0))[1]},
            "faces": list(self._rows),
        }
        if self.write:
            self._write()

    def _write(self) -> None:
        try:
            self.counters.bytes_last = write_document(self.path, self.document)
            self.counters.writes += 1
        except Exception:  # noqa: BLE001 -- a feed write costs a frame, never the tick
            self.counters.write_failures += 1
            log.warning("perception.faces_feed: write to %s failed", self.path,
                        exc_info=True)

    # ---- what a run records ------------------------------------------

    def age_s(self, now: float | None = None) -> float:
        """Seconds between the faces in the document and `now`. **This is the
        freshness the brief asks to be recorded**, measured at the producer;
        the consumer's is `now - ts` at the far end and is the bench probe's."""
        at = self._wall() if now is None else now
        if not self._fresh_ts:
            return float("inf")
        return max(0.0, float(at) - self._fresh_ts)

    def describe(self) -> dict[str, Any]:
        return {
            "path": self.path,
            "writing": self.write,
            "stale_s": STALE_S,
            "body_poll_hz": BODY_POLL_HZ,
            "fields": list(DOCUMENT_FIELDS),
            "face_fields": list(FACE_FIELDS),
            "counters": self.counters.as_dict(),
        }


__all__ = [
    "BODY_POLL_HZ", "CAMERA_FEED_ERROR", "CAMERA_NEW", "CAMERA_UNCHANGED",
    "DOCUMENT_FIELDS", "FACE_FIELDS", "PATH_ENV", "STALE_S", "FacesFeed",
    "FeedCounters", "camera_word", "default_faces_path", "face_row",
    "faces_document", "faces_path_from_env", "write_document",
]
