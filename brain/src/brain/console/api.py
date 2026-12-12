"""Every route of `docs/contracts/console-api.md`, on the brain's listener.

One `APIRouter` under `/api`, mounted onto the app `brain.body.server.build_app`
already built, so `/robot`, `/v1/realtime`, `/health` and the console are one
process on one port -- which is what "both served by the brain" means.

THE FOUR RULES, and where each is honoured:

1. *"The API never blocks the turn path: every handler reads the store or an
   in-memory snapshot; the only calls into the turn engine are `robot` actions
   and `session/reset`, and those enqueue."* Every read route is a
   `Store.query`/`Store.get`. `robot` actions put a frame on the hub's queues
   (which never awaits a client) and `session/reset` calls `Store.day_boundary`
   and broadcasts; neither awaits the engine.
2. *"Knob writes are the only way to tune at runtime."* `PUT /api/knobs/{name}`
   is the only route that changes a running object, and it does it through
   `brain.console.knobs.APPLIERS` after the row is written, so the store is the
   record and the applier is the consequence -- never the other way round.
3. *"No engine endpoint is exposed through the console."* There is no proxy
   route to any engine. `GET /api/health` reports what the brain's own probe
   saw from loopback (`brain.console.health`).
4. *"Every write is a `ledger` row with `source: console` and the client's
   remote address."* `_ledger` is called by every write handler, and migration
   0006 is what lets the row exist.

AUTH. One bearer token, `CONSOLE_TOKEN`, compared with `hmac.compare_digest`,
exactly as `/robot` and the voice socket compare theirs. Two carriers: the
`Authorization: Bearer` header, and `?token=` -- the second because
`EventSource`, which is what a browser opens `GET /api/events` with, cannot set
a header, and the SSE stream is not optional. `brain.app.install_token_masking`
already scrubs both `token=<value>` and `Bearer <value>` out of every log line,
so the query carrier costs nothing in the log.

A brain with no `CONSOLE_TOKEN` mounts NO console at all (`mount_console`
returns `None` and logs one line). The contract says every request carries the
token; an unauthenticated console on `BRAIN_HOST=...,10.0.0.44` would be the
whole store and the knob writer on the LAN. Recorded as a difference: the
absent-token case is "no API", not "an open API".
"""

from __future__ import annotations

import asyncio
import contextlib
import hmac
import json
import logging
import os
import pathlib
import re
import time
from typing import Any

import httpx
from fastapi import APIRouter, Request, Response
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse, StreamingResponse

from ..heap_census import CensusBusy, HeapCensus
from ..store.errors import ColumnError, KnobBoundsError, TableKindError, UnknownTableError
from ..turn import word_bias as wbcore
from . import (
    blind_pairs,
    domain_views,
    gestures,
    ledger_views,
    mind_views,
    overview_views,
    pages_views,
    perception_views,
    rest_views,
    series_views,
    social_views,
    world_views,
    yardstick,
)
from . import knobs as knobmod
from . import prompt_views as promptmod
from . import soul as soulmod
from . import turn_sampling as sampmod
from . import voice as voicemod
from . import word_bias as wbmod
from .errors import ConsoleError
from .events import (
    HEARTBEAT_S,
    EventBus,
    parse_last_event_id,
    sse_stream,
    with_speaker_label,
)
from .health import HealthMonitor
from .pulls import FACES, OBJECT_BEARING, REFRESH_TARGET, PullCounters

log = logging.getLogger("brain.console")

WRITER = "brain.console"

#: The sampling rows, `knobs` name -> path (`turn/sampling.py`): the reply's
#: field, or `<group>.<field>` for a group of the table (brief 721).
SAMPLING_FIELDS: dict[str, str] = sampmod.knob_paths()

#: TASK 114 PART D: the longest message the chat panel may send. Ryan types
#: these; a sentence is under two hundred characters and a pasted page is not
#: what the panel is for. The bound is checked here, not trusted to the page.
MESSAGE_MAX_CHARS = 2000
#: `client_msg_id` is the page's own echo key, returned in the engine's
#: `user_message` frame so the panel can drop its own bubble's duplicate.
MESSAGE_ID_MAX_CHARS = 64
LEDGER_SOURCE = "console"

#: `GET /api/state/{table}` reaches every store table. `turns_fts` is
#: reachable too -- it is how a console searches the conversation -- but
#: `embeddings` is not: a 384-float blob per row is not a state view, and
#: `query` on it demands a neighbour vector the console has no way to hold.
#:
#: BRIEF 797: `ledger_fts`, the free-text search over every event, is gone with
#: the table (migration 0030; Ryan: "Drop the index."). The events are found by
#: the indexed filters only: `/api/ledger` (source, event, since) and
#: `/api/state/ledger` within `LEDGER_WHERE_KEYS` (`_ledger_where`).
READABLE_TABLES = (
    "turns",
    "runs",
    "tool_calls",
    "ledger",
    "speaker_bindings",
    "jobs",
    "state",
    "knobs",
    "entities",
    "turns_fts",
    "schema_migrations",
)

#: BRIEF 797: the `where` keys `/api/state/ledger` answers, each one an index
#: can serve: `id` (the rowid), `source` (every ledger index leads with it),
#: and `event` and `ts` only beside a `source` (`ledger_source_event_id`,
#: `ledger_source_ts`). Anything else -- a `like` over `json`, a `writer`, a
#: time with no source -- is a scan of the whole ledger (8.7 M rows on
#: gx10-1, 2026-12-04) and is refused as 400 before the store is read.
LEDGER_WHERE_KEYS = ("id", "source", "event", "ts")
LEDGER_NEEDS_SOURCE = ("event", "ts")
LEDGER_ORDERS = ("id", "id asc", "id desc")

#: A read's row cap, and the default when `limit` is absent. A console view
#: that wants more pages.
MAX_LIMIT = 1000
DEFAULT_LIMIT = 100

#: `GET /api/jobs` hides these key prefixes unless `?stamps=1` asks for them.
#:
#: The nightly window writes one `jobs` row per (faculty, target date) as its
#: completion stamp -- `nightly:<faculty>@<date>`, and since task 20's weekly
#: faculties `weekly:<faculty>@<sunday>` too (`mind.nightly.stamp_name`). They
#: are a resume guard, not a schedule: 22 faculties a night is 154 rows a week
#: against the 1,000-row cap below, so within about six weeks the stamps crowd
#: every real job out of the listing (task 20 D.4 did the arithmetic and left
#: it for this route's owner; task 21 Part D.3 is the filter).
STAMP_PREFIXES = ("nightly:", "weekly:")

#: How many `jobs` rows one store read takes while scanning past stamps, and
#: the hard stop on that scan. The cap has to count AFTER the filter -- a
#: filter applied to the first 1,000 rows would still show nothing but stamps
#: once there are 1,000 of them -- so the scan pages through the table in key
#: order and keeps only what survives. `key` is the primary key, the pages are
#: `WHERE key > <last>` in `key asc`, and the scan stops at the first short
#: page, at `MAX_LIMIT` kept rows, or at `JOBS_SCAN_MAX` rows read.
JOBS_SCAN_PAGE = 1000
JOBS_SCAN_MAX = 50_000

#: `POST /api/robot/{action}`: the contract's six, plus `restart`, which is the
#: other half of the voice-clone route's answer (a new voice needs the TTS unit
#: restarted), plus `beep` (task 39 Part F.2). `restart` adds no route -- the
#: action is a path parameter -- and both are recorded as additions in the
#: results.
#:
#: **`beep` exists to make the speaker path testable with no reply at all.**
#: Until Part F.2 the only way to find out whether the robot could make a
#: sound was to say something to it and wait for an LLM reply to come back
#: through TTS -- which is what cost an hour of diagnosis on 2026-09-15, with
#: four separate subsystems between the question and the answer. One button,
#: one frame, and `sfx.played` on the body's `/status` is the read that
#: confirms it. It authenticates exactly as the other robot actions do,
#: because it IS one of them: the route calls `api.authorize(request)` before
#: it looks at the action at all, so being in this tuple is the whole of the
#: wiring and there is no second auth path to get wrong.
ROBOT_ACTIONS = (
    "start", "stop", "restart", "deploy", "volume", "mute", "unmute", "beep",
    #: TASK 44. `beeps`/`unbeep` is the SETTING; `beep` above is the one-shot.
    #: The body has gated its thinking-filler on `beeps` since it was written
    #: and applies the frame live, and contract 2.1 makes `state.beeps` a row a
    #: reconnecting body converges to -- but nothing in `brain/src/brain` ever
    #: WROTE that row, so `frames.beeps` had one caller (the converge push)
    #: reading a value with no writer, and `robot.beeps` is outside `APPLIERS`
    #: on purpose, so the knob recorded an intent and sent nothing.
    "beeps", "unbeep",
    #: TASK 116: the robot app restart, the daemon's two-call way back.
    "app_restart",
)

#: Which units `start`/`stop`/`restart` may name: THIS box's `--user` units
#: (`health.UNITS`), by the short name the health object uses. TASK 118: this
#: named Tier A, Tier B, TTS and STT until 2026-09-30, three of which run on
#: gx10-2 and one of which (`tier-a-vllm.service`) is retired for the
#: `qwen38-flash` container, so `systemctl --user` here acted on units this box
#: does not run. `brain` stays so the refusal below can name it: this process
#: serves the console, so stopping it from the console would be a request that
#: can never answer.
UNIT_ALIASES = {
    "perception": "perception.service",
    "brain": "brain.service",
}
SELF_UNIT = "brain.service"

#: ---------------------------------------------------------------------------
#: `GET /api/perception/faces.json` -- task 31 Part B.5.
#:
#: THIS ROUTE IS A COMPATIBILITY SURFACE, NOT A NEW ONE. The robot's
#: `WideFaceClient` (`rrrobot/wide_face_client.py`, on the Pi) polls a document
#: with four keys at 4 Hz and turns each face into a 2 s ROI hint for its own
#: Coral tracker; `docs/rules/perception.md` section 12 is the transcription of
#: it. Perception writes that document to `faces_path` every tick and this
#: route serves it verbatim. The shape is built and documented in
#: `perception/src/perception/faces_feed.py`; nothing here knows the field
#: names, so the two ends cannot drift into two documents.
#:
#: CAVEAT 12 IS RESOLVED HERE, AND IT IS RESOLVED CLOSED.
#: `robot/docs/wide-face-integration.md:33` said `faces.json` was
#: unauthenticated; `debug_http.py:3-8` said it was bearer-gated with
#: `faces.json` on a grace list "until its next deploy". **This is the next
#: deploy.** The deployed client already carries the bearer
#: (`FACE_WIDE_SERVICE_TOKEN`, whose own comment reads "Empty -> no header;
#: faces.json stays in the service's open-paths grace list until this ships,
#: after which the service closes it"), so the grace window was designed to
#: end exactly here. It is closed: `api.authorize` runs first, like every other
#: route, because this API's contract has one auth rule and a face roster --
#: who is in the house, where, and under what name -- is not the exception to
#: it on a brain that binds the LAN addresses.
#:
#: STALENESS IS REFUSED RATHER THAN SERVED. A document whose `ts` is older than
#: `faces_stale_s` answers 503 and no body. That is caveat 8 at the last seam:
#: the client advances `received_at` only on a *successful* poll, so a 503
#: lets its snapshot go stale and its callers fall back to on-robot detection,
#: whereas a stale 200 would hold a dead face list alive forever at the exact
#: moment perception died. 1.5 s is the Pi's own window (rules 12, "Body poll":
#: "snapshot stale after 1.5 s") -- we never serve something it would itself
#: have thrown away.
FACES_STALE_S = 1.5
FACES_FILENAME = "faces.json"


def default_faces_path() -> pathlib.Path:
    """`$XDG_RUNTIME_DIR/hexapod/faces.json`, else the state directory.

    The same two-branch default `perception.faces_feed.default_faces_path`
    computes, deliberately duplicated in six lines rather than importing
    `perception` into the brain: the brain's venv is the one `brain.service`
    runs from and perception is a separate package on a separate venv
    (CLAUDE.md, "Never `uv sync --all-extras` on a box serving the brain").
    `PERCEPTION_FACES_PATH` in both env files is what actually pins it.
    """
    runtime = os.environ.get("XDG_RUNTIME_DIR")
    if runtime:
        return pathlib.Path(runtime) / "hexapod" / FACES_FILENAME
    return pathlib.Path("~/.local/state/hexapod/" + FACES_FILENAME).expanduser()


#: ---------------------------------------------------------------------------
#: `GET /api/perception/frame` -- task 33 Part C.3.
#:
#: "The camera's last frame as a thumbnail no larger than the faces feed's
#: frame size, bearer gated like everything else."
#:
#: WHERE THE FRAME COMES FROM, AND WHY IT IS A FILE. The brain has no camera
#: client and cannot get one: `perception/` is a separate package on a separate
#: venv, and the only socket between the two processes runs the other way --
#: perception writes into the brain's store server and the brain calls nothing
#: in perception. So the frame is put on disk by the producer and read here,
#: which is `faces.json`'s transport for `faces.json`'s reasons
#: (`perception/faces_feed.py`, "WHERE THE DOCUMENT GOES"). The writer is
#: `perception/frame_snapshot.py`; it is a tick stage and it ships OFF
#: (`PERCEPTION_FRAME_SNAPSHOT`), so on a box that has not turned it on this
#: route answers 503 with the env name in the detail rather than pretending.
#:
#: THE SIZE BOUND IS CHECKED HERE AND NOT ONLY AT THE PRODUCER. The producer
#: fits the longest edge to 640 px. This route re-reads the JPEG's own SOF
#: header (`jpeg_size` below -- twenty lines, no decoder, no dependency) and
#: REFUSES to serve an image whose pixels exceed the `frame{w,h}` the faces
#: document reports for the decoded frame. A bound only the writer checks is a
#: bound nobody checks: this end would serve whatever it was handed, including
#: a full 1920x1080 frame dropped there by something else. `FRAME_MAX_BYTES` is
#: the second half of the same argument, for a file that is not a JPEG at all.
#:
#: STALENESS IS REFUSED RATHER THAN SERVED, for `read_faces_feed`'s reason one
#: step further out: a console page captioned "the camera's last frame" showing
#: a picture from an hour ago, while perception is dead, is the fault of
#: 2026-09-11 rendered as a fact. The window is much wider than the faces
#: feed's 1.5 s because this document is written at 1 Hz for a human, not at
#: 8 Hz for a tracker, and because a console poll and a write need not line up.
FRAME_STALE_S = 30.0
FRAME_FILENAME = "frame.jpg"
FRAME_MAX_BYTES = 400_000
FRAME_MEDIA_TYPE = "image/jpeg"

#: The bound to apply when the faces document cannot be read. The decoded
#: frame's size on this box -- `perception/faces_feed.py`'s own note, "the
#: **decoded** frame's size (1920x1080 on this box)" -- named as a constant so
#: a missing faces feed narrows the check rather than disabling it. The
#: response always says which of the two bounds it used (`bound.from`).
FRAME_BOUND_FALLBACK = (1920, 1080)

#: The SOF markers that carry a frame's height and width. Every baseline and
#: progressive JPEG has exactly one; `C4` (Huffman tables), `C8` (JPG
#: extension) and `CC` (arithmetic conditioning) share the range and are not
#: SOF markers, which is the whole of why this is a set and not a range test.
_SOF_MARKERS = frozenset(
    {0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF}
)


def default_frame_path() -> pathlib.Path:
    """`$XDG_RUNTIME_DIR/hexapod/frame.jpg`, else the state directory.

    `default_faces_path`'s two branches, duplicated from
    `perception.frame_snapshot.default_frame_path` for `default_faces_path`'s
    reason: the brain never imports perception. `PERCEPTION_FRAME_PATH` in both
    env files is what actually pins it.
    """
    runtime = os.environ.get("XDG_RUNTIME_DIR")
    if runtime:
        return pathlib.Path(runtime) / "hexapod" / FRAME_FILENAME
    return pathlib.Path("~/.local/state/hexapod/" + FRAME_FILENAME).expanduser()


#: ---------------------------------------------------------------------------
#: `GET /api/perception/mint-crop` -- task 35 Part D.
#:
#: "The console person page shows the crop for anonymous rows, bearer gated
#: like the thumbnail."
#:
#: WHY THERE IS A PICTURE TO SERVE AT ALL. Perception keeps no frames, so the
#: eleven anonymous persons minted in an empty room on 2026-09-13 (results 34)
#: are bearings in a table, and the cause -- two small pieces of art on a wall,
#: a detector habit, a reflection -- is a reading nobody can check. Since Part D
#: perception writes the face crop and the reduced frame under
#: `<mint crops dir>/<pid>/` on every mint (`perception/mint_crops.py`), and
#: this route is the end a human looks through.
#:
#: A FILE, FOR `FRAME_FILENAME`'S REASONS, WHICH ARE NOT REPEATED HERE: the
#: brain has no camera, perception is a separate package on a separate venv,
#: and the only socket between the two runs the other way. One env name
#: (`PERCEPTION_MINT_CROPS_DIR`) is read by both sides, and both defaults
#: resolve to the same absolute path so the live env file needs no change.
#:
#: IT IS NOT ON TMPFS AND IT IS NOT STALENESS-CHECKED. The thumbnail is "the
#: camera's last frame" and a stale one is a lie about now, so that route
#: refuses anything older than `FRAME_STALE_S`. This is the opposite kind of
#: document: it is a picture of a moment that has already passed, dated by the
#: `mint.json` beside it, and its whole value is that it is still there
#: tomorrow morning when somebody asks what the robot saw at 07:17Z. The age
#: is served in a header and never used to refuse.
#:
#: THE NAMED-PERSON REFUSAL IS THE DROP RULE, ENFORCED AT THE SECOND END.
#: Perception deletes a pid's crops when an enrolment resolves that pid to a
#: person (`mint_crops.MintCrops.drop`). This route also refuses to serve a
#: crop whose pid is carried by an `entities` row with a **label** -- one store
#: read, no join -- so a delete that failed, or raced, or was written before
#: the rule existed cannot turn into the console handing out a photograph of a
#: named member of the household. Two ends check it, for
#: `frame_snapshot`'s stated reason: "a bound only the producer checks is a
#: bound nobody checks".
MINT_CROP_FILENAMES = {"face": "face.jpg", "frame": "frame.jpg"}
MINT_CROP_META = "mint.json"
MINT_CROP_MAX_BYTES = 400_000
MINT_CROP_MEDIA_TYPE = "image/jpeg"
#: TASK 116: the gallery lists at most this many anonymous people, newest
#: first; `unnamed_total` says how many there were.
GALLERY_UNNAMED_CAP = 60


def default_mint_crops_dir() -> pathlib.Path:
    """`~/bench-archive/perception/mints`, `perception.mint_crops.DEFAULT_DIR`.

    Duplicated rather than imported for `default_faces_path`'s reason: the
    brain never imports perception. `PERCEPTION_MINT_CROPS_DIR` pins it on both
    sides when it is set, and it is deliberately unset on gx10-1 -- the two
    defaults are the same path.
    """
    return pathlib.Path(
        os.environ.get("PERCEPTION_MINT_CROPS_DIR")
        or "~/bench-archive/perception/mints"
    ).expanduser()


def safe_pid(pid: str) -> bool:
    """Is this pid usable as one path segment? `mint_crops.safe_pid`.

    A pid is `secrets.token_hex(3)` on the writing side. Here it arrives in a
    query string from a browser, so it is checked before any path is built
    from it and `..` never reaches a `pathlib` join.
    """
    return bool(pid) and len(pid) <= 32 and all(
        c.isalnum() or c in "-_" for c in pid)


def jpeg_size(blob: bytes) -> tuple[int, int] | None:
    """`(width, height)` from a JPEG's SOF segment, or None if it is not one.

    Walks the marker chain rather than decoding: a console route must not pull
    an image library into the brain's venv to answer "how big is this", and it
    must not trust the producer's word for it either (see `FRAME_STALE_S`'s
    block above). Returns None for anything that is not a JPEG whose SOF says
    so, and the caller turns that into a 503 -- never into "assume it fits".
    """
    if len(blob) < 4 or blob[0] != 0xFF or blob[1] != 0xD8:
        return None
    i = 2
    n = len(blob)
    while i + 3 < n:
        if blob[i] != 0xFF:
            return None
        marker = blob[i + 1]
        if marker == 0xFF:          # fill byte; markers may be padded with them
            i += 1
            continue
        if marker in (0xD8, 0x01) or 0xD0 <= marker <= 0xD7:
            i += 2                  # standalone markers carry no length
            continue
        if marker == 0xD9:          # EOI before any SOF
            return None
        length = int.from_bytes(blob[i + 2:i + 4], "big")
        if length < 2:
            return None
        if marker in _SOF_MARKERS:
            if i + 9 > n:
                return None
            height = int.from_bytes(blob[i + 5:i + 7], "big")
            width = int.from_bytes(blob[i + 7:i + 9], "big")
            return (width, height) if width and height else None
        i += 2 + length
    return None


class ConsoleAPI:
    """Everything the routes need, in one object the app builds once."""

    def __init__(
        self,
        *,
        store: Any,
        token: str | None,
        bus: EventBus | None = None,
        monitor: HealthMonitor | None = None,
        brain: Any = None,
        hub: Any = None,
        engine: Any = None,
        session_id: str = "reachy",
        proposer_session: str | None = None,
        systemctl: Any = None,
        voice_post: Any = None,
        console_dir: pathlib.Path | None = None,
        scheduler: Any = None,
        heartbeat_s: float = HEARTBEAT_S,
        faces_path: str | pathlib.Path | None = None,
        faces_stale_s: float = FACES_STALE_S,
        frame_path: str | pathlib.Path | None = None,
        frame_stale_s: float = FRAME_STALE_S,
        mint_crops_dir: str | pathlib.Path | None = None,
    ) -> None:
        self.store = store
        self.token = token or None
        self.faces_path = pathlib.Path(faces_path).expanduser() if faces_path \
            else default_faces_path()
        self.faces_stale_s = float(faces_stale_s)
        self.frame_path = pathlib.Path(frame_path).expanduser() if frame_path \
            else default_frame_path()
        self.frame_stale_s = float(frame_stale_s)
        #: Task 35 Part D: the tree perception writes a mint's crops into.
        self.mint_crops_dir = pathlib.Path(mint_crops_dir).expanduser() \
            if mint_crops_dir else default_mint_crops_dir()
        #: BRIEF 780: 781's scene collector's tree, which the sample is chosen
        #: from, and the yardstick's own tree its files are hard-linked into.
        self.scenes_dir = yardstick.default_scenes_dir()
        self.yardstick_dir = yardstick.default_yardstick_dir()
        #: BRIEF 802 Part A: the tree perception keeps a gesture session's frames in.
        self.gestures_dir = gestures.default_dir()
        self.bus = bus if bus is not None else EventBus()
        self.brain = brain
        self.hub = hub if hub is not None else getattr(brain, "hub", None)
        self.engine = engine if engine is not None else getattr(brain, "engine", None)
        #: `PUT /api/turn/sampling`'s write, bound by `build_router`, so the
        #: generic knob route hands the four sampling rows to it.
        self.turn_sampling_write: Any = None
        #: BRIEF 722: `PUT /api/turn/word_bias`'s write, bound by
        #: `build_router`, so the generic knob route hands `turn.word_bias` to it.
        self.word_bias_write: Any = None
        #: BRIEF 722: `encode(text) -> (ids, token strings)` for the word
        #: list's expansion; None is Tier A's `/tokenize` from the brain's
        #: config (`console/word_bias.tokenizer_for`). A test sets its own.
        self.word_bias_encode: Any = None
        #: BRIEF 722: the clock the word list stamps `added_at` with and reads
        #: its windows from; None is the wall clock (a test sets its own).
        self.word_bias_now: Any = None
        self.session_id = session_id
        #: TASK 191: the inner life's session, resolved from the MIND's own
        #: config by `brain.app._mount_console` and never typed here. `None`
        #: on a brain with no mind, and `_resolve_session` then reads
        #: `inner_life` as the conversation -- narrower, never wider.
        self.proposer_session = (proposer_session or "").strip() or None
        #: Task 119 Part D: how a clone reaches the speech box. `None` is the
        #: real HTTP post; a test hands in the speech server's own route.
        self.voice_post = voice_post
        self.console_dir = console_dir
        self._scheduler = scheduler
        self.heartbeat_s = float(heartbeat_s)
        from .health import run_systemctl

        self.systemctl = systemctl or run_systemctl
        # TASK 116: the danger ops' edges, each swappable by a test as `engine`
        # is. `danger_launch(argv) -> (rc, output)` starts the detached wipe;
        # `pi_call(base, path, method)` is one request to the Pi's daemon.
        from . import danger as _danger

        self.danger_launch = _launch_detached
        self.pi_call = _danger._call
        self.pi_sleep = time.sleep
        #: Task 124: the wipe launched from THIS process, if any (its unit), and
        #: the one app restart that may be in flight.
        self.wipe_launched: str | None = None
        self.app_restart_lock = asyncio.Lock()
        self.wipe_backup_dir = _danger.default_backup_dir()
        self.wipe_log = pathlib.Path(
            os.environ.get("CONSOLE_WIPE_LOG")
            or "~/.local/state/hexapod/log/console-wipe.log").expanduser()
        # The Pi's pulls, counted, because `access_log=False` counts nothing.
        # Hung on the API and handed to the monitor, so `GET /api/health` shows
        # the same object the `ledger` rows are sampled from.
        self.pulls = PullCounters(store)
        self.monitor = monitor or HealthMonitor(brain=brain, store=store, bus=self.bus)
        #: BRIEF 885 (3a): the heap census `GET /api/debug/heap` answers, and
        #: the previous call's counts it diffs against. Runs only when asked.
        self.heap = HeapCensus()

    @property
    def monitor(self) -> Any:
        return self._monitor

    @monitor.setter
    def monitor(self, value: Any) -> None:
        """Whoever the monitor is, it counts the same pulls.

        A setter and not an assignment because the monitor is replaced after
        `mount_console` in more than one place (the contract tests do it to
        inject a stub `systemctl` and prober), and a replacement that quietly
        lost the counters would leave `GET /api/health` reporting `pulls: null`
        on a brain that is serving the robot -- an instrument that reads
        "absent" while it is in fact running is worse than no instrument.
        """
        self._monitor = value
        if value is not None and getattr(value, "pulls", None) is None:
            value.pulls = self.pulls

    # ------------------------------------------------------------------ auth

    def authorize(self, request: Request) -> None:
        """`Authorization: Bearer`, then `?token=`. Constant-time either way."""
        if not self.token:  # `mount_console` refuses to mount without one
            raise ConsoleError(401, "the console API has no token configured", None)
        header = request.headers.get("authorization") or ""
        if header.startswith("Bearer ") and _equal(header[7:].strip(), self.token):
            return
        if _equal(request.query_params.get("token") or "", self.token):
            return
        raise ConsoleError(
            401,
            "a valid CONSOLE_TOKEN bearer token is required",
            {"carriers": ["Authorization: Bearer <token>", "?token=<token>"]},
        )

    # --------------------------------------------------------- the faces feed

    def read_faces_feed(self, *, now: float | None = None) -> tuple[dict[str, Any], float]:
        """The document perception wrote, and its age in seconds.

        Raises `ConsoleError` rather than returning a sentinel, because every
        failure here is a 503 with a different sentence and the route has
        nothing to add to any of them. Three shapes, kept apart the way
        `perception.ingest_head.CameraHealth` keeps its three faults apart:

          * **no file** -- perception has never run, or is not running now;
          * **an unreadable or malformed file** -- something else was written
            there. It cannot be a torn write: the producer renames.
          * **a stale document** -- perception is running and its `ts` has
            stopped moving, which is what a dead camera or a wedged tick looks
            like from here.

        A 503 is the right answer to all three *for this client*: the Pi's
        `WideFaceClient` advances `received_at` only on a successful poll, so a
        503 lets its snapshot age and its callers fall back to on-robot
        detection -- which is exactly what a broken wide-face service is
        supposed to produce. A 200 carrying stale faces would do the opposite,
        and would point the robot's head at a face that has left.
        """
        at = time.time() if now is None else float(now)
        path = self.faces_path
        try:
            raw = path.read_bytes()
        except FileNotFoundError:
            raise ConsoleError(
                503, "the faces feed has not been written",
                {"path": str(path), "why": "no perception tick has written it"},
            ) from None
        except OSError as exc:
            raise ConsoleError(
                503, "the faces feed could not be read",
                {"path": str(path), "error": str(exc)},
            ) from None
        try:
            document = json.loads(raw)
        except ValueError as exc:
            raise ConsoleError(
                503, "the faces feed is not JSON",
                {"path": str(path), "error": str(exc)},
            ) from None
        if not isinstance(document, dict) or isinstance(document.get("ts"), bool) \
                or not isinstance(document.get("ts"), (int, float)):
            raise ConsoleError(503, "the faces feed has no numeric ts", {"path": str(path)})
        age = max(0.0, at - float(document["ts"]))
        if age > self.faces_stale_s:
            raise ConsoleError(
                503, "the faces feed is stale",
                {"age_s": round(age, 3), "stale_s": self.faces_stale_s,
                 "camera": document.get("camera")},
            )
        return document, age

    # ---------------------------------------------------- the frame thumbnail

    def read_frame_snapshot(self, *, now: float | None = None) -> dict[str, Any]:
        """The thumbnail perception wrote, its age, and its measured size.

        Returns `{"jpeg", "age_s", "w", "h", "bytes", "bound"}` and raises
        `ConsoleError` for every reason it cannot -- the same four shapes
        `read_faces_feed` keeps apart, plus the two this document has that a
        JSON one does not:

          * **no file** -- `PERCEPTION_FRAME_SNAPSHOT` is off (the default) or
            perception is not running. The detail names the env, because "turn
            the switch on" is the answer nine times out of ten and a 503 that
            does not say so sends a reader to the wrong end.
          * **not a JPEG** -- `jpeg_size` could not find an SOF segment.
          * **too many bytes** -- over `FRAME_MAX_BYTES`, before it is read
            into a response.
          * **bigger than the faces feed's frame** -- the brief's bound, and it
            is checked against the `frame{w,h}` in the faces document itself
            rather than against a constant, so the two ends cannot drift. When
            the faces feed cannot be read at all, the bound falls back to
            `FRAME_BOUND_FALLBACK` and the response says which bound it used:
            a missing faces document must not silently disable the check.
          * **stale** -- older than `frame_stale_s`. See the module block.
        """
        at = time.time() if now is None else float(now)
        path = self.frame_path
        try:
            stat = path.stat()
        except FileNotFoundError:
            raise ConsoleError(
                503, "the camera thumbnail has not been written",
                {"path": str(path), "why": "no perception tick has written it",
                 "enable": "PERCEPTION_FRAME_SNAPSHOT=1 in the perception env "
                           "file (it ships off; see perception/frame_snapshot.py)"},
            ) from None
        except OSError as exc:
            raise ConsoleError(
                503, "the camera thumbnail could not be read",
                {"path": str(path), "error": str(exc)},
            ) from None
        if stat.st_size > FRAME_MAX_BYTES:
            raise ConsoleError(
                503, "the camera thumbnail is larger than the cap",
                {"path": str(path), "bytes": stat.st_size, "max_bytes": FRAME_MAX_BYTES},
            )
        age = max(0.0, at - stat.st_mtime)
        if age > self.frame_stale_s:
            raise ConsoleError(
                503, "the camera thumbnail is stale",
                {"age_s": round(age, 3), "stale_s": self.frame_stale_s,
                 "path": str(path)},
            )
        try:
            blob = path.read_bytes()
        except OSError as exc:
            raise ConsoleError(
                503, "the camera thumbnail could not be read",
                {"path": str(path), "error": str(exc)},
            ) from None
        size = jpeg_size(blob)
        if size is None:
            raise ConsoleError(
                503, "the camera thumbnail is not a JPEG",
                {"path": str(path), "bytes": len(blob)},
            )
        width, height = size
        bound, bound_from = self.frame_bound()
        if width > bound[0] or height > bound[1]:
            raise ConsoleError(
                503, "the camera thumbnail is larger than the faces feed's frame",
                {"w": width, "h": height, "bound_w": bound[0], "bound_h": bound[1],
                 "bound_from": bound_from},
            )
        return {"jpeg": blob, "age_s": age, "w": width, "h": height,
                "bytes": len(blob), "bound": {"w": bound[0], "h": bound[1],
                                              "from": bound_from}}

    # ------------------------------------------------- the mint crop (35 D)

    def read_mint_crop(self, pid: str, which: str = "face") -> dict[str, Any]:
        """One image from `<mint crops dir>/<pid>/`, with what is known about it.

        Returns `{"jpeg", "age_s", "w", "h", "bytes", "which", "meta"}` and
        raises `ConsoleError` for every reason it cannot. The shapes are
        `read_frame_snapshot`'s, minus staleness (see the module block) and
        plus the one this document has that a thumbnail does not:

          * **the pid belongs to a named person** -- 403, and it is not a
            permission error dressed up: the crop of a pid an enrolment has
            resolved is supposed to have been deleted by perception, so this
            says the drop did not happen rather than serving the picture.
        """
        if not safe_pid(pid):
            raise ConsoleError(422, "pid must be a short alphanumeric id",
                               {"pid": pid[:64]})
        if which not in MINT_CROP_FILENAMES:
            raise ConsoleError(422, "which must be face or frame",
                               {"which": which[:32],
                                "allowed": sorted(MINT_CROP_FILENAMES)})
        label = self._named_pid(pid)
        if label is not None:
            raise ConsoleError(
                403, "this pid belongs to a named person",
                {"pid": pid, "label": label,
                 "why": "perception drops a mint's crops when an enrolment "
                        "resolves the pid to a person (task 35 Part D); this "
                        "file should not exist and is not served"},
            )
        directory = self.mint_crops_dir / pid
        path = directory / MINT_CROP_FILENAMES[which]
        try:
            stat = path.stat()
        except FileNotFoundError:
            raise ConsoleError(
                404, "no crop was written for this pid",
                {"pid": pid, "which": which, "path": str(path),
                 "why": "the pid was minted before task 35 Part D, or its "
                        "crops were dropped (the pid resolved to a person or "
                        "its ledger row expired), or the archive's bound "
                        "evicted the oldest mints"},
            ) from None
        except OSError as exc:
            raise ConsoleError(503, "the crop could not be read",
                               {"path": str(path), "error": str(exc)}) from None
        if stat.st_size > MINT_CROP_MAX_BYTES:
            raise ConsoleError(
                503, "the crop is larger than the cap",
                {"path": str(path), "bytes": stat.st_size,
                 "max_bytes": MINT_CROP_MAX_BYTES})
        try:
            blob = path.read_bytes()
        except OSError as exc:
            raise ConsoleError(503, "the crop could not be read",
                               {"path": str(path), "error": str(exc)}) from None
        size = jpeg_size(blob)
        if size is None:
            raise ConsoleError(503, "the crop is not a JPEG",
                               {"path": str(path), "bytes": len(blob)})
        meta: dict[str, Any] = {}
        try:
            meta = json.loads((directory / MINT_CROP_META).read_text("utf-8"))
        except (OSError, ValueError):
            # `mint.json` is written last, so its absence means the mint was
            # still being written or the writer died between the two. The
            # picture is still a picture; the caption is what is missing.
            meta = {}
        return {"jpeg": blob, "which": which, "bytes": len(blob),
                "w": size[0], "h": size[1],
                "age_s": max(0.0, time.time() - stat.st_mtime),
                "meta": meta if isinstance(meta, dict) else {}}

    def _named_pid(self, pid: str) -> str | None:
        """The label of an `entities` row carrying this pid, or None.

        One read, no join, and a store that cannot answer is treated as "not
        named": the console must not go dark on every crop because the store is
        busy, and perception's own drop is the first of the two checks.
        """
        try:
            rows = self.store.query("entities", where={"face_person_id": pid},
                                    limit=10)
        except Exception:  # noqa: BLE001 -- an unreadable store is not a name
            return None
        for row in rows or ():
            label = str((row or {}).get("label") or "").strip()
            if label and not str((row or {}).get("merged_into") or "").strip():
                return label
        return None

    def frame_bound(self) -> tuple[tuple[int, int], str]:
        """The brief's "no larger than the faces feed's frame size", as numbers.

        Read out of the faces document when there is one, because that is what
        "the faces feed's frame size" means and it is the decoded frame both
        ends already agree on (1920x1080 on gx10-1). A document that is missing
        or stale leaves the bound at `FRAME_BOUND_FALLBACK` -- the same
        1920x1080, named as a constant -- and the response says which was used,
        so a check that fell back is visible rather than silently absent.
        """
        try:
            document, _age = self.read_faces_feed()
        except ConsoleError:
            return FRAME_BOUND_FALLBACK, "fallback"
        frame = document.get("frame")
        if isinstance(frame, dict):
            w, h = frame.get("w"), frame.get("h")
            if isinstance(w, int) and isinstance(h, int) and w > 0 and h > 0:
                return (w, h), "faces.json"
        return FRAME_BOUND_FALLBACK, "fallback"

    # ---------------------------------------------------------------- ledger

    def ledger(self, request: Request, event: str, payload: dict[str, Any]) -> int | None:
        """Rule 4: one `ledger` row per write, `source='console'`, with the peer.

        The remote address is `request.client.host` -- an address, never a
        header a caller controls, so nothing a client sends can be written into
        the store through this. A ledger write that fails is logged and does
        not fail the request: the effect has already happened, and losing the
        audit line is better than telling a caller a completed write failed.
        """
        client = getattr(request, "client", None)
        row = {
            "event": event,
            "remote": getattr(client, "host", None),
            "path": str(request.url.path),
            **payload,
        }
        try:
            return self.store.append(
                "ledger", {"source": LEDGER_SOURCE, "json": row}, writer=WRITER
            )
        except Exception:
            log.exception("console: the ledger row for %s could not be written", event)
            return None

    # ------------------------------------------------------------ broadcast

    def broadcast(self, frame: dict[str, Any], session_id: str | None = None) -> int:
        """One body-protocol frame to every client of the session. Never awaits.

        Returns the number of clients it was queued to, which is what the
        console shows as "the robot heard it": 0 means the Reachy is not
        connected and the frame went nowhere, and a route says so rather than
        reporting success.
        """
        session = session_id or self.session_id
        if self.hub is None:
            return 0
        clients = 0
        with contextlib.suppress(Exception):
            clients = len(self.hub.clients(session))
        with contextlib.suppress(Exception):
            self.hub.broadcast(session, frame)
        return clients

    @property
    def scheduler(self) -> Any:
        return self._scheduler if self._scheduler is not None else getattr(
            self.brain, "scheduler", None
        )


def _equal(a: str, b: str) -> bool:
    # Bytes, not str: `compare_digest` raises TypeError on a non-ASCII str, so
    # `?token=%C3%A9` answered 500 with a traceback instead of 401 (task 124).
    return hmac.compare_digest(a.encode("utf-8"), b.encode("utf-8"))


#: TASK 112 B.1. ONE composite read at a time, and a caller that finds the gate
#: shut is SHED with 503 rather than queued. The contract's rule is that the API
#: never blocks the turn path: a queue of overview reads from several open
#: browser tabs would do exactly that, and the store is the robot's own. One is
#: the right number because the route is a snapshot -- two concurrent reads of
#: the same four tables return the same badges a moment apart, so the second
#: buys nothing and costs the turn path.
OVERVIEW_CONCURRENCY = 1
_overview_gate = asyncio.Semaphore(OVERVIEW_CONCURRENCY)


def _limit(raw: str | None, default: int = DEFAULT_LIMIT) -> int:
    if raw is None or not str(raw).strip():
        return default
    try:
        value = int(raw)
    except (TypeError, ValueError):
        raise ConsoleError(422, f"limit must be an integer, got {raw!r}", None) from None
    if value < 1 or value > MAX_LIMIT:
        raise ConsoleError(422, f"limit must be 1..{MAX_LIMIT}", {"limit": value}) from None
    return value


def _flag(raw: str | None, *, name: str) -> bool:
    """A query-string boolean: absent or empty is False."""
    if raw is None or not str(raw).strip():
        return False
    value = str(raw).strip().lower()
    if value in ("1", "true", "yes", "on"):
        return True
    if value in ("0", "false", "no", "off"):
        return False
    raise ConsoleError(422, f"{name} must be 0 or 1, got {raw!r}", {name: raw})


#: TASK 188: THE SESSION A CONSOLE READ MEANS WHEN THE CALLER NAMES NONE.
#:
#: Every session-scoped read below was guarded by `if params.get("session")`,
#: whose ABSENCE meant no `WHERE` at all and therefore every session in the
#: store. Two tables carry a `session_id` (`turns` and `runs`) and each holds
#: 36 distinct sessions on gx10-1: the conversation, the inner life, and 34
#: bench and probe sessions. So the transcript, the run ledger and the prompt
#: picker each rendered all 36 by default, and the inner life's words landed in
#: Ryan's conversation view. It is `recall.py:319`'s shape, which task 185
#: fixed one caller of; this is the class.
#:
#: The replacement is a POSITIVE predicate: the ONLY value that widens a read
#: past one session is the literal `all`. Absent, empty, the word
#: `conversation` and an unknown spelling all name exactly ONE session, so a
#: parameter value nobody has thought of yet cannot widen the read either --
#: which is what `if params.get("session")` could not promise.
#:
#: `conversation` exists so the PAGE can say which session it means without
#: spelling the session's name. The name is the gateway's own
#: `ConsoleAPI.session_id` (`brain.app._mount_console` passes `cfg.session_id`),
#: and a literal `"reachy"` in the browser would be a second place to change
#: it. It is the pattern `/speakers/{id}/relabel` already used.
SESSION_ALL = "all"
SESSION_CONVERSATION = "conversation"
#: TASK 191. The second WORD, for the reason `conversation` is a word: the
#: inner life's session is `<BRAIN_SESSION_ID>-iv`
#: (`mind_loop/deliver.py:PROPOSER_SESSION`), and 188's rule is that the page
#: may not spell a session's NAME -- "the hidden session's name is three
#: characters away from the conversation's". So the conversation view asks for
#: `inner_life` and the brain resolves it from `ConsoleAPI.proposer_session`
#: (`brain.app._mount_console` passes the mind's own `config.proposer_session`).
#:
#: It resolves to the CONVERSATION on a brain with no mind, rather than to
#: nothing or to every session: an absent faculty must narrow a read, never
#: widen it. A session literally named `inner_life` is unreadable through this
#: vocabulary, which is the trade `conversation` already makes.
SESSION_INNER_LIFE = "inner_life"


def _resolve_session(raw: Any, default: str, inner: str | None) -> str:
    """One `session` value, as a session id or `SESSION_ALL`.

    The vocabulary in ONE place: empty and `conversation` are the default,
    `inner_life` is the proposer's session, `all` is the only widening value,
    and anything else names that session alone.
    """
    text = str(raw or "").strip()
    if not text or text == SESSION_CONVERSATION:
        return default
    if text == SESSION_INNER_LIFE:
        return inner or default
    return text


def _session_scope(params: Any, default: str, inner: str | None = None) -> str:
    """The session a read is scoped to: one session's id, or `SESSION_ALL`.

    Branches on key PRESENCE, not on a `get` default: absent and empty are
    different facts about the caller even where they resolve to the same
    session, and a default cannot report either of them.
    """
    if "session" not in params:
        return default
    return _resolve_session(params["session"], default, inner)


def _session_scopes(
    params: Any, default: str, inner: str | None = None
) -> frozenset[str] | None:
    """Every session a STREAM subscriber asked for; `None` for `all`.

    TASK 191 STEP 0. `/events` is the one console surface a client holds OPEN,
    and the conversation view needs two sessions at once -- his conversation
    and the inner life's passes -- so this is the PLURAL of `_session_scope`
    and not a second vocabulary. `?session=a&session=b` and `?session=a,b`
    both work; `all` anywhere in the list widens the whole stream, and is the
    only thing that does.

    188's positive predicate is kept: an absent key is the DEFAULT scope and
    not every session, so a client that says nothing gets his conversation and
    the events that belong to no session at all.
    """
    raws: list[str] = []
    getlist = getattr(params, "getlist", None)
    if callable(getlist):
        raws = [str(value) for value in getlist("session")]
    elif "session" in params:
        raws = [str(params["session"])]
    scopes: set[str] = set()
    for raw in raws:
        for part in raw.split(","):
            resolved = _resolve_session(part, default, inner)
            if resolved == SESSION_ALL:
                return None
            scopes.add(resolved)
    return frozenset(scopes) if scopes else frozenset({default})


def _session_where(scope: str) -> dict[str, Any]:
    """The `where` fragment for a scope: a filter, or nothing for `all`."""
    if scope == SESSION_ALL:
        return {}
    return {"session_id": scope}


def _is_stamp(key: Any) -> bool:
    return isinstance(key, str) and key.startswith(STAMP_PREFIXES)


def _job_rows(api: ConsoleAPI, *, stamps: bool) -> tuple[list[dict], int]:
    """`jobs` rows in key order, at most `MAX_LIMIT` of them, and how many
    nightly/weekly stamps were skipped to get them.

    With `stamps=True` this is the read the route always did. Without it, the
    table is paged through in key order and the stamps are dropped as they go,
    so the cap counts real jobs -- see `STAMP_PREFIXES` and `JOBS_SCAN_PAGE`.
    """
    if stamps:
        return _query(api, "jobs", {}, "key asc", MAX_LIMIT), 0
    kept: list[dict] = []
    hidden = 0
    scanned = 0
    cursor: str | None = None
    while len(kept) < MAX_LIMIT and scanned < JOBS_SCAN_MAX:
        where: dict[str, Any] = {} if cursor is None else {"key": {">": cursor}}
        page = _query(api, "jobs", where, "key asc", JOBS_SCAN_PAGE)
        if not page:
            break
        scanned += len(page)
        cursor = page[-1].get("key")
        for row in page:
            if _is_stamp(row.get("key")):
                hidden += 1
            else:
                kept.append(row)
        if len(page) < JOBS_SCAN_PAGE or not isinstance(cursor, str):
            break
    return kept[:MAX_LIMIT], hidden


def _where(raw: str | None) -> dict[str, Any]:
    """`?where=` is "a JSON object in the query string" (the contract's table)."""
    if raw is None or not raw.strip():
        return {}
    try:
        parsed = json.loads(raw)
    except ValueError as exc:
        raise ConsoleError(422, f"where must be a JSON object: {exc}", {"where": raw}) from None
    if not isinstance(parsed, dict):
        raise ConsoleError(422, "where must be a JSON object", {"where": raw})
    return parsed


async def _json_body(request: Request) -> dict[str, Any]:
    raw = await request.body()
    if not raw:
        return {}
    try:
        parsed = json.loads(raw)
    except ValueError as exc:
        raise ConsoleError(400, f"the body must be JSON: {exc}", None) from None
    if not isinstance(parsed, dict):
        raise ConsoleError(400, "the body must be a JSON object", None)
    return parsed


async def _json_body_any(request: Request) -> Any:
    """BRIEF 802: the body parsed, whatever JSON it is (the route's own
    validator refuses a non-object as a 400 naming `body`)."""
    raw = await request.body()
    if not raw:
        return {}
    try:
        return json.loads(raw)
    except ValueError as exc:
        raise ConsoleError(400, f"the body must be JSON: {exc}", None) from None


def _int_param(raw: str | None, default: int, low: int, high: int) -> int:
    """A bounded integer from the query string. Out of range is a 422, not a
    silent clamp: a caller asking for 900 days should be told, not quietly
    given 365."""
    if raw in (None, ""):
        return default
    try:
        value = int(raw)
    except (TypeError, ValueError):
        raise ConsoleError(422, f"{raw!r} is not an integer", {"min": low, "max": high}) from None
    if not low <= value <= high:
        raise ConsoleError(422, f"{value} is out of range", {"min": low, "max": high})
    return value


def _ledger_where(where: dict[str, Any], order: str | None) -> None:
    """BRIEF 797: refuse a `/api/state/ledger` read no index can answer (400).

    The free-text search over events went with `ledger_fts`; this keeps the
    generic route from becoming its replacement as a full scan of `ledger`."""
    unknown = sorted(k for k in where if k not in LEDGER_WHERE_KEYS)
    if unknown:
        raise ConsoleError(400, "the ledger is read by its indexed filters only: "
                           + ", ".join(LEDGER_WHERE_KEYS),
                           {"refused": unknown, "keys": list(LEDGER_WHERE_KEYS)})
    lonely = sorted(k for k in LEDGER_NEEDS_SOURCE if k in where and "source" not in where)
    if lonely:
        raise ConsoleError(400, "event and ts filter the ledger only beside a source",
                           {"refused": lonely})
    for key, value in where.items():
        if isinstance(value, dict) and any(str(op).lower() in ("like", "match")
                                           for op in value):
            raise ConsoleError(400, "no free-text match over the ledger (brief 797)",
                               {"refused": key})
    if order is not None and " ".join(order.lower().split()) not in LEDGER_ORDERS:
        raise ConsoleError(400, "the ledger is ordered by id only",
                           {"order": order, "orders": list(LEDGER_ORDERS)})


def _query(api: ConsoleAPI, table: str, where: dict, order: str | None, limit: int) -> list[dict]:
    try:
        return api.store.query(table, where=where or None, order=order, limit=limit)
    except (UnknownTableError, TableKindError) as exc:
        raise ConsoleError(404, str(exc), {"table": table}) from None
    except ColumnError as exc:
        raise ConsoleError(422, str(exc), {"table": table, "where": where}) from None



#: BRIEF 269 STEP 4: THE PAGED-SQL ROUTES ANSWER `returned` AND AN UNKNOWN
#: `total`. These page `store.query` with a LIMIT, and the store has no
#: COUNT, so the population is not available without an unbounded scan a
#: read route has no business running. The ruling's own provision covers
#: this: `total` is `null` when the route cannot know it, and the card then
#: says "of an unknown total" instead of printing the page as if it were the
#: population. `count` is KEPT and is the page, unchanged in meaning, so no
#: existing reader moves; `returned` is the same number under the name every
#: list route now uses.
TOTAL_UNKNOWN = (
    "the store has no COUNT and this route pages a LIMITed query, so the "
    "population behind the page is not known here; `returned` is this page "
    "and `limit` is the bound that produced it"
)


def _page(page: list, limit: int, **rest: object) -> dict:
    """The list-route envelope: the page, its bound, and an honest total.

    The page is positional and everything else is the route's own, so a
    route whose list is called `rows` can still pass it by name.
    """
    return {"count": len(page), "returned": len(page), "total": None,
            "total_unknown": TOTAL_UNKNOWN, "limit": limit, **rest}


def build_router(api: ConsoleAPI) -> APIRouter:
    """The whole contract, in the contract's own order."""
    router = APIRouter(prefix="/api", tags=["console"])

    # ------------------------------------------------------------ read paths

    @router.get("/state/{table}", summary="rows of one store table")
    async def state_table(table: str, request: Request) -> dict[str, Any]:
        api.authorize(request)
        if table not in READABLE_TABLES:
            raise ConsoleError(
                404, f"{table!r} is not a readable store table", {"tables": list(READABLE_TABLES)}
            )
        params = request.query_params
        limit = _limit(params.get("limit"))
        where = _where(params.get("where"))
        if table == "ledger":
            _ledger_where(where, params.get("order"))
        rows = await asyncio.to_thread(
            _query, api, table, where, params.get("order"), limit)
        return _page(rows, limit, table=table, rows=rows)

    @router.get("/state/{table}/{key}", summary="one keyed row")
    async def state_row(table: str, key: str, request: Request) -> dict[str, Any]:
        api.authorize(request)
        if table not in READABLE_TABLES:
            raise ConsoleError(
                404, f"{table!r} is not a readable store table", {"tables": list(READABLE_TABLES)}
            )
        try:
            row = await asyncio.to_thread(api.store.get, table, key)
        except (UnknownTableError, TableKindError) as exc:
            raise ConsoleError(404, str(exc), {"table": table, "key": key}) from None
        if row is None:
            raise ConsoleError(404, f"{table}.{key} does not exist", {"table": table, "key": key})
        #: TASK 244: the knobs row is rendered with the RUNNING config overlaid
        #: where there is one, the same as `/knobs` below, so the two routes
        #: cannot disagree about one knob.
        if table == "knobs":
            return {"table": table, "key": key,
                    "row": knobmod.public(row, live=knobmod.live_values(api.brain),
                                          body=knobmod.body_levels(api.brain))}
        return {"table": table, "key": key, "row": row}

    # ----------------------------------------------- the overview (task 112 B.1)

    @router.get("/overview", summary="one composite poll, one key per domain")
    async def overview(request: Request) -> dict[str, Any]:
        """The Organism View's badges in one call, instead of seven.

        **THE SEMAPHORE SHEDS RATHER THAN QUEUES, and that is the contract's
        rule, not a nicety.** This route reads seven tables; a page left open in
        a browser tab polls it forever, and several tabs poll it at once. A
        queue would put that behind the robot's own work — the API must never
        block the turn path — so a caller that finds the gate shut is told 503
        NOW and polls again, which is the honest answer to "the store is busy".

        `Retry-After: 1` because the poll's own period is seconds; a page that
        obeys it loses one frame of badges, not a session.

        BRIEF 649 SLICE 2 (the plan's 7.1). The read is told the two sessions
        by the names this API was mounted with, so `act.last_run_state` is the
        conversation's newest run and a pass on the inner life's session is
        `think.last_pass_state` (an errored pass used to turn Act red). The
        body's last status frame is held in memory and in no store row, so it
        is copied here, on the loop, and handed to the read: three dict reads,
        no store call, nothing awaited. It takes no parameter of its own.
        """
        api.authorize(request)
        if _overview_gate.locked():
            raise ConsoleError(
                503,
                "the overview is already being read; this route sheds rather "
                "than queues so it can never block the turn path",
                {"why": "a composite read is in flight",
                 "retry_after_s": 1,
                 "concurrency": OVERVIEW_CONCURRENCY},
            )
        async with _overview_gate:
            body = overview_views.body_status(api.brain)
            return await asyncio.to_thread(
                overview_views.overview, api.store,
                conversation=api.session_id or None,
                inner=api.proposer_session, body=body)

    @router.get("/mind/domains", summary="every mind domain, its count and age")
    async def mind_domains(request: Request) -> dict[str, Any]:
        """Counts and ages only. No items, no text."""
        api.authorize(request)
        return await asyncio.to_thread(domain_views.mind_domains, api.store)

    @router.get("/mind/rhythm", summary="the rhythm baseline as a grid")
    async def mind_rhythm(request: Request) -> dict[str, Any]:
        """Counts and probabilities. No words.

        Bounded by construction rather than by a cap: the grid is exactly
        `2 x 24` cells because `rhythm.cell_key` makes exactly that many, so
        there is no limit to get wrong and no scan to shed. Two `state` reads.
        """
        api.authorize(request)
        return await asyncio.to_thread(domain_views.mind_rhythm, api.store)

    @router.get("/mind/domain/{name}", summary="one mind domain: how many, how old")
    async def mind_domain(name: str, request: Request) -> dict[str, Any]:
        """One domain: how many, how old, how long, **and what it says.**

        **262 REVERSED THIS AND THE ROUTE'S OWN DOCSTRING WAS LEFT BEHIND.**
        It read "Lengths, stamps and labels. Never the words", and had read
        it since task 112, while `items[]` under it carried the text and
        `domain_views.mind_domain`'s docstring had already been corrected
        for 262. Ryan, 2026-10-23: *"the console may list my curiosities and
        the other items"*. A docstring that states the opposite of its own
        payload is the fault this file keeps naming elsewhere (a comment
        asserting a behaviour is checked against the line), so it is fixed
        here where a reader of the route meets it.

        `returned` is the page and `total` the population, with the bound
        that stopped the page disclosed on `cap` by name and value.

        BRIEF 649 SLICE 6 (the plan's 7.9): eleven more names, each with a
        `summary` its card draws and its items' own fields
        (`brain/console/faculty_views.py`). The whitelist is still the only
        door: a name with no writer is not on it (`eras`) and is this 404.
        Each is one `state` row by exact key, or the bounded prefix scan
        `reverie` has always been (`loom`); nothing is written.
        """
        api.authorize(request)
        if name not in domain_views.MIND_DOMAINS:
            raise ConsoleError(
                404, f"no mind domain named {name!r}",
                {"why": "the domain list is a whitelist",
                 "domains": list(domain_views.DOMAIN_NAMES)},
            )
        return await asyncio.to_thread(
            domain_views.mind_domain, api.store, name,
            limit=_int_param(request.query_params.get("limit"),
                             domain_views.ITEM_LIMIT, 1, domain_views.ITEM_LIMIT),
        )

    @router.get("/mind/curiosities", summary="the curiosity prefix census: counts, never a key")
    async def mind_curiosities(request: Request) -> dict[str, Any]:
        """**Counts and ages by PREFIX over `state`. Never a key.**

        A curiosity is one `state` row keyed `curiosity.<slug>`, and the slug is
        made from his own words, so this route counts them by prefix and returns
        no key, no question and no payload value. It answers what the domain
        page cannot: how many there are, the newest and oldest ages, how many
        were touched in the last day, and which prefixes nothing writes.

        One bounded `state` scan plus two keyed reads. A prefix with no writer
        in source answers `n: null` with the reason beside it, because a badge
        reading 0 because nobody writes the number is worse than one reading
        nothing -- 0 is a reading.
        """
        api.authorize(request)
        return await asyncio.to_thread(domain_views.mind_curiosities, api.store)

    @router.get("/mind/curiosities/items",
                summary="the curiosities themselves, newest first, bounded")
    async def mind_curiosity_items(request: Request) -> dict[str, Any]:
        """**262: the rows, not the counts.** Ryan, 2026-10-23: *"the console
        may list my curiosities and the other items. This is a personal hobby
        project for myself and only I have access to the console"*.

        The census route beside this one counts by prefix and returns no key.
        This one returns the curiosities: the slug, the text as the writer
        stored it, the bucket, the writer, both ages, and every other payload
        key by name and type. Newest first by the row's own `updated_at`
        column; an undated row sorts last, because an unknown age is not a
        fresh one.

        Behind the console token like every other route, and the token is
        checked BEFORE the store is touched.

        `limit` (default 50, max 500) and `offset` are refused out of range
        rather than clamped. **422 and not the brief's 400**, because
        `_int_param` is the one spelling this API already refuses bounded
        integers with and its docstring argues the case; a second status for
        a sibling route would be a second convention.
        """
        api.authorize(request)
        return await asyncio.to_thread(
            domain_views.curiosity_items, api.store,
            limit=_int_param(request.query_params.get("limit"),
                             domain_views.CURIOSITY_ITEMS_DEFAULT, 1,
                             domain_views.CURIOSITY_ITEMS_MAX),
            #: NO UPPER BOUND FROM THE CAP: an offset past the end is an empty
            #: page and not an error, which is what a "more" control walking
            #: off the end of a list that shrank under it produces.
            offset=_int_param(request.query_params.get("offset"), 0, 0,
                              domain_views.CURIOSITY_SCAN),
        )

    @router.get("/perception/objects", summary="located objects and what is known of their bearing")
    async def perception_objects(request: Request) -> dict[str, Any]:
        """The map's objects, with the bearing question answered honestly.

        A robot-relative bearing is NOT derivable from the store --
        `state.body_pose` has yaw and pitch and no position -- so it is `null`
        with its reason, and `/api/perception/object_bearing` (which asks the
        Pi) is where a real one comes from.
        """
        api.authorize(request)
        return await asyncio.to_thread(
            domain_views.objects, api.store,
            limit=_int_param(request.query_params.get("limit"),
                             domain_views.ITEM_LIMIT, 1, domain_views.ITEM_LIMIT),
        )

    @router.get("/series", summary="the series catalogue: names, units, scan caps")
    async def series_catalogue(request: Request) -> dict[str, Any]:
        """So a page does not hard-code the list, and the caps have one source."""
        api.authorize(request)
        return series_views.catalogue()

    @router.get("/series/{name}", summary="one bounded, whitelisted time series")
    async def series_one(name: str, request: Request) -> dict[str, Any]:
        """`?since=` ISO, `?limit=` rows. Newest last, bounded by rows AND bytes.

        **The name is a whitelist key, not a query.** An arbitrary
        `?table=&column=` would be a query builder pointed at the robot's own
        store; an unknown name is a 404 naming what does exist.

        Same gate as `/api/overview`: it sheds with 503 rather than queueing,
        because the API must never block the turn path.

        BRIEF 649 SLICE 6 (the plan's 7.7). A `since` that is not a time is a
        **400** before the gate and the store (`series_views.window_floor`);
        it was dropped silently and the whole window served. The read is told
        the conversation's session by the name this API was mounted with, as
        `/api/overview`'s is, so the two series over `turns` count the
        conversation's replies and not a bench session's; it takes no
        parameter for it.
        """
        api.authorize(request)
        if name not in series_views.SERIES:
            raise ConsoleError(
                404, f"no series named {name!r}",
                {"why": "the series list is a whitelist, not a query",
                 "series": list(series_views.NAMES)},
            )
        params = request.query_params
        series_views.window_floor(params.get("since"))
        limit = _int_param(params.get("limit"), series_views.DEFAULT_LIMIT,
                           1, series_views.MAX_LIMIT)
        if _overview_gate.locked():
            raise ConsoleError(
                503,
                "a composite read is already in flight; this route sheds "
                "rather than queues so it can never block the turn path",
                {"why": "a composite read is in flight", "retry_after_s": 1,
                 "concurrency": OVERVIEW_CONCURRENCY},
            )
        async with _overview_gate:
            return await asyncio.to_thread(
                series_views.series, api.store, name,
                since=params.get("since"), limit=limit,
                session=api.session_id or None,
            )

    @router.get("/runs", summary="the run ledger with gate decisions and timings")
    async def runs(request: Request) -> dict[str, Any]:
        api.authorize(request)
        params = request.query_params
        scope = _session_scope(params, api.session_id, api.proposer_session)
        where: dict[str, Any] = _session_where(scope)
        if params.get("since"):
            where["ts"] = {">=": params["since"]}
        if params.get("run_id"):
            where["run_id"] = params["run_id"]
        limit = _limit(params.get("limit"))
        order = params.get("order") or "id desc"
        #: TASK 112 B.3: `trigger` and `was_silent`, derived from the turns
        #: rows that already carry them. ONE query for the whole page.
        #: BRIEF 490 (1): both reads off the loop, like every `/mind/*` route
        #: (a lambda and not a nested def, so task 188's pin still sees the
        #: `runs` read inside the handler that resolved its scope).
        rows = await asyncio.to_thread(lambda: domain_views.run_derivations(
            api.store, _query(api, "runs", where, order, limit)))
        return _page(rows, limit, session=scope, runs=rows)

    @router.get("/turns", summary="the transcript")
    async def turns(request: Request) -> dict[str, Any]:
        """One session's transcript: the conversational one unless asked.

        `?session=all` is the only way to read every session (`SESSION_ALL`),
        and the answer always carries the `session` it read, so the page can
        show which transcript it is showing rather than assume.
        """
        api.authorize(request)
        params = request.query_params
        scope = _session_scope(params, api.session_id, api.proposer_session)
        where: dict[str, Any] = _session_where(scope)
        if params.get("since"):
            where["ts"] = {">=": params["since"]}
        limit = _limit(params.get("limit"))
        order = params.get("order") or "id desc"
        #: TASK 303: EVERY USER ROW CARRIES THE BOUND NAME. The chat panel
        #: rendered `turns.speaker` -- the raw diarizer tag -- and fell back
        #: to "you" on a NULL, so a turn the brain had NAMED showed as
        #: `speaker_1` and a turn nobody spoke showed as him (results 301).
        #: The resolution is `binder.label_for`, the same one the model's
        #: user line uses, applied here and in the live `turn` event through
        #: one function.
        #: BRIEF 490 (1): the page and its labels are read off the loop (a
        #: lambda for the reason `/runs` gives).
        rows = await asyncio.to_thread(lambda: [
            with_speaker_label(api.store, row)
            for row in _query(api, "turns", where, order, limit)])
        return _page(rows, limit, session=scope, turns=rows)

    @router.get("/jobs", summary="jobs with schedule, last run, after-guard state")
    async def jobs(request: Request) -> dict[str, Any]:
        """`?stamps=1` includes the nightly/weekly completion stamps.

        They are hidden by default: 22 faculties a night write one `jobs` row
        each per target date, and they would fill the whole listing (task 20
        D.4, task 21 Part D.3). `stamps_hidden` says how many this read
        skipped, so the console can offer the toggle with a number on it.
        """
        api.authorize(request)
        stamps = _flag(request.query_params.get("stamps"), name="stamps")
        #: BRIEF 490 (1): the paged scan is read off the loop; the scheduler's
        #: live view below is in-memory and stays on it.
        rows, stamps_hidden = await asyncio.to_thread(_job_rows, api, stamps=stamps)
        scheduler = api.scheduler
        specs: dict[str, Any] = {}
        if scheduler is not None:
            with contextlib.suppress(Exception):
                specs = {spec["name"]: spec for spec in scheduler.health().get("jobs", [])}
        merged = []
        for row in rows:
            spec = specs.get(row.get("key")) or {}
            merged.append(
                {
                    **row,
                    # `after_guards` is the store's json column; `after` is the
                    # scheduler's live view of the same guard list.
                    "after": spec.get("after"),
                    "next_fire": spec.get("next_fire"),
                    "triggers": spec.get("triggers"),
                    "quiet": spec.get("quiet"),
                    "running": bool(row.get("running_pid")),
                }
            )
        for name, spec in specs.items():  # armed but never run: no row yet
            if not any(row.get("key") == name for row in rows):
                merged.append({"key": name, **spec, "last_status": spec.get("last_status")})
        return {
            "count": len(merged),
            #: 269 STEP 4: the job list is the whole merged set, bounded by
            #: `MAX_LIMIT`, so the population is knowable and equals the
            #: page. Found by the derived pin over `CONTRACT_ROUTES` rather
            #: than by reading the route list, which is the point of
            #: deriving it.
            "returned": len(merged),
            "total": len(merged),
            "cap": domain_views.scan_cap("MAX_LIMIT", MAX_LIMIT, len(merged)),
            "limit": MAX_LIMIT,
            "stamps": stamps,
            "stamps_hidden": stamps_hidden,
            "jobs": merged,
            "scheduler": scheduler.health() if scheduler is not None else None,
        }

    @router.get("/ledger", summary="any ledger source, by event or kind, with a count per day")
    async def ledger(request: Request) -> dict[str, Any]:
        """`?source=&since=&limit=`, and since BRIEF 649 SLICE 3 (the plan's
        7.2) `?event=`, `?kind=` and `?days=`.

        The route read the newest rows of a whole SOURCE, and gate decisions
        share `gateway` with all the body's telemetry, so the console's gate
        trace picked its rows out of whatever the body had left of the newest
        forty. `event` (up to eight names) and `kind` (the rows that carry no
        event: a gate decision is `{"kind": "gate"}`) are read through the
        store's existing event index, and `days` adds a count per UTC day of
        each named event. `brain/console/ledger_views.py` has the queries and
        their bounds; this handler is the boundary and the gate.

        **A bad parameter is a 400 before the store is touched**: a source the
        schema does not have, a name that is not an event's shape or is over
        long, too many names, a day count outside 1..31, `event` without one
        source. An unknown source used to answer an empty page, which read as
        "nothing happened".

        **The count sheds; the page does not.** `days` walks up to 5,000 rows
        an event, so it goes through the gate `/api/overview` and
        `/api/series` share and answers 503 rather than queue behind them.
        Without `days` this is one bounded indexed read, as it always was.
        Every read is off the loop (brief 490).
        """
        api.authorize(request)
        params = request.query_params
        ask = ledger_views.parse(params)
        limit = _limit(params.get("limit"))
        if not ask.filtered:
            where: dict[str, Any] = {}
            if ask.sources:
                where["source"] = (list(ask.sources) if len(ask.sources) > 1
                                   else ask.sources[0])
            if params.get("since"):
                where["ts"] = {">=": params["since"]}
            rows = await asyncio.to_thread(
                _query, api, "ledger", where, params.get("order") or "id desc", limit)
            return _page(rows, limit, ledger=rows)
        if ask.days is None:
            found = await asyncio.to_thread(ledger_views.read, api.store, ask, limit=limit)
        else:
            if _overview_gate.locked():
                raise ConsoleError(
                    503,
                    "a composite read is already in flight; a count sheds "
                    "rather than queues so it can never block the turn path",
                    {"why": "a composite read is in flight", "retry_after_s": 1,
                     "concurrency": OVERVIEW_CONCURRENCY},
                )
            async with _overview_gate:
                found = await asyncio.to_thread(
                    ledger_views.read, api.store, ask, limit=limit)
        rows = found.pop("rows")
        return _page(rows, limit, ledger=rows, **found)

    # ------------------- the agenda, speaking up, addressing, the questions
    #
    # BRIEF 649 SLICE 4 (the plan's 7.3, 7.4 and 7.10). Four views over a few
    # `state` rows and the `social` ledger, one per card of the Organism:
    # `brain/console/social_views.py` has the reads, their bounds and the
    # writer each name was read from. Each counts some events per day and
    # one scans the curiosity rows, so each goes through the gate the overview,
    # the series and the ledger's count share, and sheds with 503 rather than
    # queue behind them. `limit` and `days` are refused out of range as 400
    # before the store is touched. Read-only, and every read off the loop.

    async def _social_view(request: Request, view: Any) -> dict[str, Any]:
        api.authorize(request)
        ask = social_views.parse(request.query_params)
        if _overview_gate.locked():
            raise ConsoleError(
                503,
                "a composite read is already in flight; this route sheds "
                "rather than queues so it can never block the turn path",
                {"why": "a composite read is in flight", "retry_after_s": 1,
                 "concurrency": OVERVIEW_CONCURRENCY},
            )
        async with _overview_gate:
            return await asyncio.to_thread(view, api.store, limit=ask.limit, days=ask.days)

    @router.get("/mind/agenda", summary="what it means to bring up, in the decider's order")
    async def mind_agenda(request: Request) -> dict[str, Any]:
        """`?limit=&days=`. `state.mind.agenda`'s items priced and ordered by
        the agenda's own functions (each with what holds it down, if anything),
        the families and topics that are cooling, the `agenda.*` and `mind.say`
        rows, and a count per UTC day."""
        return await _social_view(request, social_views.agenda)

    @router.get("/social/speaking_up",
                summary="what it did unprompted, and what it held or declined")
    async def social_speaking_up(request: Request) -> dict[str, Any]:
        """`?limit=&days=`. The one decider's state (`social.moment`,
        `social.declines`, `social.last_bid`, `social.own_line`) and its rows
        (`social.act`, `social.outcome`, `social.submit`, `social.initiate`),
        each as a sentence built from the row's own closed words; the small
        decision model's rows; changes of openness; a count per ROBOT day
        (04:00 to 04:00 local), the day its declines are counted on."""
        return await _social_view(request, social_views.speaking_up)

    @router.get("/social/addressing", summary="was that for me, in full")
    async def social_addressing(request: Request) -> dict[str, Any]:
        """`?limit=&days=`. `state.social.addressing` with the wall time its
        state was entered, each gate decision as a sentence (the nobody-in-view
        rule's refusals marked), today's lines taken and left, the dismissals,
        and the question the room last emptied on. The seconds left in the
        reply window are the running process's and stay on `/api/health`."""
        return await _social_view(request, social_views.addressing)

    @router.get("/mind/questions",
                summary="the questions kept for him, and what it has worked out")
    async def mind_questions(request: Request) -> dict[str, Any]:
        """`?limit=&days=`. The open curiosities by how each will be settled,
        the ones to be asked of him (loudest first, each with whether it is
        held while he cannot be asked and when it was last put to him), the
        realizations, the questions he answered, and each judgement of his
        words (`curiosity.answered`) with a count per UTC day. The curiosity
        rows are read through brief 648's status index, never the prefix."""
        return await _social_view(request, social_views.questions)

    # ----------- rest and the mute; the scene, faces, comings, music, tools
    #
    # BRIEF 649 SLICE 5 (the plan's 7.5, 7.6 and 7.8). Seven views, one per
    # card of the Organism: `brain/console/rest_views.py` and
    # `brain/console/world_views.py` have the reads, their bounds and the
    # writer each name was read from. Each takes `limit` and `days` as the
    # four above do (refused out of range as 400 before the store is touched)
    # and each walks some events per day or a day of rows, so each goes
    # through the same gate and sheds with 503. Read-only, off the loop.

    @router.get("/body/rest", summary="awake, dozing or asleep, and the last day as a ribbon")
    async def body_rest(request: Request) -> dict[str, Any]:
        """`?limit=`. `state.rest` (the state, the sleep need, the cause of the
        last change), the last 24 hours as stretches of awake, dozing and
        asleep read off the `body.rest` rows, each change with the cause its
        rest beat names, and the need over the day. Since-when is the stamp
        of the row that first shows the state; no state row holds it."""
        return await _social_view(request, rest_views.rest)

    @router.get("/body/mute", summary="the mute: who set it, since when, and its release")
    async def body_mute(request: Request) -> dict[str, Any]:
        """`?limit=&days=`. `state.mute` and when it was set, the row that set
        it (the console, two knocks on the head, his voice, his leaving), each
        mute and release as a sentence, and the countdown to the release when
        one is running: `mind_loop/presence.py:due_leave`'s own derivation
        from his last `person.leave`, never a second copy of it."""
        return await _social_view(request, rest_views.mute)

    @router.get("/perception/scene", summary="the scene description and the scene events")
    async def perception_scene(request: Request) -> dict[str, Any]:
        """`?limit=&days=`. `state.room_now`'s `gist` and `doing`, the newest
        `sev_event` rows, and a count per UTC day of scene events, describes
        and descriptions."""
        return await _social_view(request, world_views.scene)

    @router.get("/perception/identities",
                summary="face ids created, recognised and re-keyed")
    async def perception_identities(request: Request) -> dict[str, Any]:
        """`?limit=&days=`. Faces in view from the room's roster, and the
        `person.minted`, `person.identity_resolved` and `person.key_migrated`
        rows, each as a sentence, with a count per UTC day."""
        return await _social_view(request, world_views.identities)

    @router.get("/perception/comings", summary="arrivals and departures, and who was in view when")
    async def perception_comings(request: Request) -> dict[str, Any]:
        """`?limit=&days=`. The `person.enter`, `person.leave` and
        `person.reappear` rows as sentences with a count per UTC day, and the
        last 24 hours as one strip a person, from each leave's own
        `present_s` and the room's roster."""
        return await _social_view(request, world_views.comings)

    @router.get("/perception/vocabulary",
                summary="what the object detector looks for: three tiers of names")
    async def perception_vocabulary(request: Request) -> dict[str, Any]:
        """`?limit=&days=`. BRIEF 702b (5): `state.perception.objects.vocabulary`,
        each tier's names (standing, recent, trial) with each name's evidence
        and source, the aliases, the list's size and its changes in the last
        hour, and the nightly's standing rebuild."""
        return await _social_view(request, world_views.vocabulary)

    @router.get("/mind/music", summary="what it heard playing: now, today, last night")
    async def mind_music(request: Request) -> dict[str, Any]:
        """`?limit=&days=`. `state.mind.music` through the scrobbler's own
        reader, the robot's day of scrobbles through `mind.music.played`, the
        last night's summary, the music service's state and a count per UTC
        day."""
        return await _social_view(request, world_views.music)

    @router.get("/tools/usage", summary="calls and failures per tool and day; the outside services")
    async def tools_usage(request: Request) -> dict[str, Any]:
        """`?limit=&days=`. One bounded aggregate over `tool_calls` (the
        newest rows by id, grouped by tool and UTC day; no argument or result
        is read) and each `state.integration.<name>` row."""
        return await _social_view(request, world_views.tools)

    # ------------------------------------------------- the mind's history views
    #
    # Task 23 Part A. `REWRITE-PLAN.md` section 7's Phase 3 gate has two halves:
    # a week of clean nights, and "mood and route behaviour is judged by Ryan
    # from the console's history views". Task 13 built the console and marked
    # these "Not yet". These four are those views.
    #
    # Every one is READ-ONLY and reads only what the store already holds -- no
    # migration, no new writer. Each does its aggregation HERE rather than in
    # the browser, because the alternative is shipping thirty days of ledger
    # rows to the client to draw one point per day.
    #
    # BRIEF 488 (3): OFF THE LOOP, like every other `/mind/*` route. Each is a
    # synchronous store read, and the loop watch's first live boot (gx10-1,
    # 2026-11-15) caught `/mind/speech`'s poll holding the brain's event loop
    # 2376 ms at 06:49:12Z and 1560 ms at 06:51:11Z in `store.query`.

    @router.get("/mind/affect", summary="mood, soma and drives over time")
    async def mind_affect(request: Request) -> dict[str, Any]:
        api.authorize(request)
        days = _int_param(request.query_params.get("days"), 30, 1, 365)
        return await asyncio.to_thread(mind_views.affect, api.store, days=days)

    @router.get("/mind/route", summary="what the robot decided to do, and why")
    async def mind_route(request: Request) -> dict[str, Any]:
        api.authorize(request)
        params = request.query_params
        return await asyncio.to_thread(
            mind_views.route,
            api.store, since=params.get("since"), limit=_limit(params.get("limit"))
        )

    @router.get("/mind/night", summary="one night: the window, the digest, the day")
    async def mind_night(request: Request) -> dict[str, Any]:
        api.authorize(request)
        return await asyncio.to_thread(
            mind_views.night, api.store, date=request.query_params.get("date"))

    #: TOPIC PAGES (topics-design-draft 3.8, ruling 4): the review page. TWO
    #: GET ROUTES AND NO OTHER METHOD: nothing on it files, unfiles, merges,
    #: splits, renames or rules on a link. `test_console_pages.py` holds that.
    @router.get("/mind/pages", summary="every topic page: kind, strength, state, rows by kind")
    async def mind_pages_list(request: Request) -> dict[str, Any]:
        api.authorize(request)
        return await asyncio.to_thread(pages_views.pages, api.store)

    @router.get("/mind/pages/{page_id}",
                summary="one topic page: its rows and why each is there")
    async def mind_page(request: Request, page_id: str) -> dict[str, Any]:
        api.authorize(request)
        from mind import pages as mind_pages

        #: The id is the one new input here: validated at the boundary, and a
        #: shape that is not a page id is a 400 before the store is touched.
        if not mind_pages.is_page_id(page_id):
            raise ConsoleError(400, "not a page id (lowercase words joined by hyphens)",
                               {"page_id": page_id[:80]})
        found = await asyncio.to_thread(pages_views.page, api.store, page_id)
        if found is None:
            raise ConsoleError(404, "no such page", {"page_id": page_id})
        return found

    @router.get("/mind/speech", summary="a day's replies and what became of their audio")
    async def mind_speech(request: Request) -> dict[str, Any]:
        api.authorize(request)
        params = request.query_params
        scope = _session_scope(params, api.session_id, api.proposer_session)
        out = await asyncio.to_thread(
            mind_views.speech, api.store, date=params.get("date"),
            session=None if scope == SESSION_ALL else scope)
        #: The scope is THIS layer's vocabulary, so this layer names it:
        #: `mind_views` never spells `all` and takes `None` for it.
        out["session"] = scope
        return out

    @router.get("/mind/inner_life", summary="the inner life's passes, collapsed")
    async def mind_inner_life(request: Request) -> dict[str, Any]:
        """TASK 191, RYAN-DECISIONS 75: the inner voice in the chat, minimised.

        One entry per pass, newest first, each with its collapsed line, the
        `mind.inner_life` row's counts, and the pass's two turns for the
        expansion. `?session=` is `/api/turns`'s vocabulary, and `inner_life`
        -- the default here, because this route is only ever about the inner
        life -- resolves to the mind's own `proposer_session`.

        **`all` IS REFUSED ON THIS ROUTE, and that is the one place the
        vocabulary is narrower than `/api/turns`'s.** A widened read here
        would group the conversation's own turns by `run_id` and label each as
        a pass of the inner life, which is the 188 fault pointing the other
        way: his words rendered as the robot's. There is no view that wants
        it, so there is no way to ask for it.
        """
        api.authorize(request)
        params = request.query_params
        scope = _session_scope(
            params, api.proposer_session or api.session_id, api.proposer_session)
        if scope == SESSION_ALL:
            raise ConsoleError(
                422, "this route reads one session and `all` is not one",
                {"session": SESSION_ALL,
                 "allowed": [SESSION_INNER_LIFE, SESSION_CONVERSATION, "<a session id>"]},
            )
        return await asyncio.to_thread(
            mind_views.inner_life, api.store, session=scope,
            #: BRIEF 593: the chips are the CONVERSATION's period's, the log
            #: they are drawn into.
            conversation=api.session_id,
            #: The view's own default, not `DEFAULT_LIMIT`: the unit here is a
            #: TURN of the inner life and the chat merges about forty of his,
            #: so a hundred would be two and a half times as much of the
            #: robot's own thinking as of the conversation it sits beside.
            limit=_limit(params.get("limit"),
                         default=mind_views.INNER_LIFE_LIMIT))

    # ----------------------------------------------- the prompt (task 98)
    #
    # Read-only over ONE IN-MEMORY RING (`ContextAssembler.prompts`). No store
    # read, no ledger row -- not even on the way out: a `source: console` row
    # for a prompt read would put the prompt's id and session beside a
    # timestamp in the one place this task must not write, and the contract's
    # rule 4 is about WRITES. Nothing here logs the prompt text.

    def _prompt_ring() -> Any:
        found = promptmod.ring(api)
        if found is None:
            raise ConsoleError(
                503,
                "this brain has no context assembler, so no prompt has been assembled",
                {"why": "the console was mounted without a brain, or the brain "
                        "builds no prompts (BRAIN_TIER_A is off)"},
            )
        return found

    @router.get("/prompt", summary="the last assembled contexts, newest first")
    async def prompt_list(request: Request) -> dict[str, Any]:
        api.authorize(request)
        params = request.query_params
        scope = _session_scope(params, api.session_id, api.proposer_session)
        out = promptmod.listing(
            _prompt_ring(), session=None if scope == SESSION_ALL else scope,
            limit=_limit(params.get("limit"), promptmod.DEFAULT_LIST_LIMIT),
            now=time.time())
        #: As above: `prompt_views` never spells `all`.
        out["session"] = scope
        return out

    @router.get("/prompt/latest", summary="the context the robot was fed most recently")
    async def prompt_latest(request: Request) -> dict[str, Any]:
        api.authorize(request)
        ring = _prompt_ring()
        scope = _session_scope(request.query_params, api.session_id,
                               api.proposer_session)
        #: No `session` key on the answer: `payload` already carries the
        #: entry's own `session_id`, which IS which session this is.
        entry = ring.latest(None if scope == SESSION_ALL else scope)
        if entry is None:
            raise ConsoleError(
                404, "no prompt has been assembled yet",
                {"session": scope, "ring": ring.health()})
        return promptmod.payload(entry, api=api, now=time.time())

    @router.get("/prompt/{prompt_id}", summary="one assembled context, whole")
    async def prompt_one(prompt_id: str, request: Request) -> dict[str, Any]:
        api.authorize(request)
        ring = _prompt_ring()
        try:
            wanted = int(prompt_id)
        except (TypeError, ValueError):
            raise ConsoleError(
                422, "a prompt id is the ring's own integer id",
                {"id": prompt_id}) from None
        entry = ring.get(wanted)
        if entry is None:
            raise ConsoleError(
                404, "that prompt is not in the ring: it has been evicted, or "
                     "the brain has restarted since it was assembled",
                {"id": wanted, "ring": ring.health()})
        return promptmod.payload(entry, api=api, now=time.time())

    @router.get("/health", summary="brain, engines, store, integrations, prefix")
    async def health(request: Request) -> Response:
        api.authorize(request)
        force = request.query_params.get("force") in ("1", "true", "yes")
        obj = await api.monitor.health(force=force)
        #: BRIEF 798b (2): serialised off the loop, from the copy taken on it.
        return await asyncio.to_thread(lambda: JSONResponse(jsonable_encoder(obj)))

    @router.get("/debug/heap", summary="the heap by type, and what grew since the last call")
    async def debug_heap(request: Request) -> dict[str, Any]:
        """BRIEF 885 (3a): `brain.heap_census`. Read-only, and run only when
        called, on a worker thread: the walk holds the GIL for `gil_ms`, never
        the loop's own turn. A second call while one runs is a 503."""
        api.authorize(request)
        try:
            return await asyncio.to_thread(api.heap.take)
        except CensusBusy:
            raise ConsoleError(
                503, "a heap census is already running",
                {"why": "one census at a time", "retry_after_s": 1}) from None

    # ----------------------------------------------------------- write paths

    @router.get("/knobs", summary="every declared knob with its bounds")
    async def knob_list(request: Request) -> dict[str, Any]:
        api.authorize(request)
        rows = await asyncio.to_thread(_query, api, "knobs", {}, "key asc", MAX_LIMIT)
        #: TASK 244: READ ONCE FOR THE WHOLE LIST, so every row in one answer
        #: is overlaid from the same reading of the running config -- two
        #: reads could straddle an applier and publish two gate modes from
        #: different instants.
        live = knobmod.live_values(api.brain)
        #: BRIEF 536: the body's own filler-sound levels, read once too.
        body_report = knobmod.body_levels(api.brain)
        #: 269 STEP 4: the knob list is the whole declared set, bounded by
        #: `MAX_LIMIT`, so the population IS knowable here and `total` says
        #: so -- with the bound disclosed by name and value, because a
        #: population read off a bounded query is that query's.
        return {"count": len(rows), "returned": len(rows), "total": len(rows),
                "cap": domain_views.scan_cap("MAX_LIMIT", MAX_LIMIT, len(rows)),
                "knobs": [knobmod.public(row, live=live, body=body_report)
                          for row in rows],
                #: Named on the envelope so a reader who sees `source:
                #: stored` on every row can tell "this brain has no gate
                #: stack" from "none of these knobs mirrors the config".
                "live_source": "gates.config" if live else None}

    @router.put("/knobs/{name}", summary="write one knob, validated against its bounds")
    async def knob_write(name: str, request: Request) -> Any:
        api.authorize(request)
        body = await _json_body(request)
        if "value" not in body:
            raise ConsoleError(422, "the body must be {\"value\": ...}", {"name": name})
        row = await asyncio.to_thread(api.store.get, "knobs", name)
        if row is None:
            raise ConsoleError(
                404,
                f"there is no knob {name!r}; the console declares its knobs at start",
                {"name": name, "known": sorted(knobmod.CATALOGUE_BY_NAME)},
            )
        if name in knobmod.SFX_LEVEL_KNOBS:
            return await _sfx_level_write(api, request, name, row, body)
        if name == knobmod.ANTENNAS_KNOB:
            return await _antennas_write(api, request, name, row, body)
        if name == wbcore.KNOB:
            #: BRIEF 722: the word list has one writer and one validation.
            raw = body["value"]
            if isinstance(raw, str):
                try:
                    raw = json.loads(raw)
                except ValueError:
                    raise ConsoleError(400, "turn.word_bias is a JSON {\"entries\": [...]}",
                                       {"name": name}) from None
            if not isinstance(raw, dict):
                raise ConsoleError(400, "turn.word_bias is {\"entries\": [...]}", {"name": name})
            done = await api.word_bias_write(request, raw)
            return {"name": name, "value": wbcore.dump({"entries": done["entries"]}),
                    "previous": done["old"], "restart_required": False,
                    "applied": "console", "error": None,
                    "note": "in use on the next reply"}
        if name in SAMPLING_FIELDS:
            path = SAMPLING_FIELDS[name]
            group, _, field = path.rpartition(".")
            sent = {group: {field: body["value"]}} if group else {field: body["value"]}
            done = await api.turn_sampling_write(request, sent)
            view = sampmod.path_view(done, path)
            return {"name": name, "value": done["changes"][path]["new"],
                    "previous": done["changes"][path]["old"], "restart_required": False,
                    "applied": view["source"], "error": None,
                    "note": f"in use on the next call: {path}="
                            f"{view['in_use']} ({view['source']})"}
        raw = body["value"]
        if name == knobmod.WAKE_NAMES_KNOB:
            #: BRIEF 971 addendum: a list of names, validated here (400).
            raw = ",".join(knobmod.wake_names_value(raw))
        try:
            value = knobmod.validate(name, row, raw)
        except ConsoleError as exc:
            #: BRIEF 782: a knob new at the boundary is refused as 400.
            if name in knobmod.REFUSED_AS_400:
                raise ConsoleError(400, exc.message, exc.detail) from None
            raise
        try:
            api.store.set("knobs", name, {"value": value}, writer=WRITER)
        except KnobBoundsError as exc:  # pragma: no cover - `validate` got there first
            raise ConsoleError(422, str(exc), knobmod.row_bounds(row)) from None
        restart_required = bool(row.get("restart_required"))
        applier = knobmod.APPLIERS.get(name)
        applied: str | None = None
        error: str | None = None
        if applier is not None and not restart_required:
            try:
                applied = applier(api.brain, value)
            except ConsoleError as exc:
                error = exc.message
            except Exception as exc:  # pragma: no cover - an applier bug
                log.exception("console: applying knob %s failed", name)
                error = f"{type(exc).__name__}: {exc}"
        api.ledger(
            request,
            "knob_write",
            {
                "name": name,
                "value": value,
                "previous": row.get("value"),
                "applied": applied,
                "restart_required": restart_required,
                "error": error,
            },
        )
        payload = {
            "name": name,
            "value": value,
            "previous": row.get("value"),
            **knobmod.row_bounds(row),
            "restart_required": restart_required,
            "applied": applied,
            "error": error,
            "note": (
                f"stored; {name} is read from the environment at start, so this "
                "takes effect on the next brain restart"
                if restart_required
                else applied or (f"stored; {name} is read at the mind's next tick"
                                 if name in knobmod.READ_BY_THE_MIND else
                                 f"stored; {name} is read at the next night's run"
                                 if name in knobmod.READ_BY_THE_NIGHT else
                                 f"stored; {name} is read at his next turn's start"
                                 if name in knobmod.READ_BY_THE_GATEWAY else
                                 f"stored; {name} is read at his next line the gate weighs"
                                 if name in knobmod.READ_BY_THE_GATE else "stored")
            ),
        }
        # Contract: "`restart_required` knobs return 202 and a note".
        return JSONResponse(payload, status_code=202 if restart_required else 200)

    #: ======================================================= TASK 257, SOUL.md
    #: Ryan: "I'd like to see and be able to edit the soul.md file through
    #: the console". Two routes, behind the same bearer token as everything
    #: else, writing OUTSIDE the worktree -- the live tree takes commits by
    #: `git pull` alone, so a write into `prompts/` would dirty it.

    def _soul_roots() -> tuple[Any, Any]:
        """The assembler's prompts root, and its loaded files.

        Read from the ASSEMBLER rather than from a config, because the
        question the page asks is "what is this brain running", and the
        assembler is the thing that ran it. A brain with no assembler
        answers from the tree alone, which is the honest answer for a
        process that has not built a prefix.
        """
        assembler = getattr(getattr(api, "brain", None), "assembler", None)
        return (getattr(assembler, "prompts_root", "prompts"),
                getattr(assembler, "files", ()) or ())

    @router.get("/soul", summary="SOUL.md as the running brain loaded it")
    async def soul_get(request: Request, source: str = "") -> dict[str, Any]:
        api.authorize(request)
        root, loaded = _soul_roots()
        if source == "tree":
            #: THE WAY BACK, and it is a READ rather than a delete: no route
            #: removes an override, so reverting is a PUT of this text and
            #: leaves the same audit trail as any other edit.
            return {"name": soulmod.NAME, "source": "tree",
                    "text": soulmod.tree_text(root)}
        if source:
            raise ConsoleError(422, "source may only be 'tree'", {"source": source})
        return soulmod.describe(loaded, root)

    @router.put("/soul", summary="write Ryan's SOUL.md override (restart required)")
    async def soul_put(request: Request) -> Any:
        api.authorize(request)
        body = await _json_body(request)
        if not isinstance(body.get("text"), str):
            raise ConsoleError(422, 'the body must be {"text": "..."}', {})
        try:
            result = soulmod.write_override(body["text"])
        except soulmod.SoulWriteError as exc:
            raise ConsoleError(exc.status, exc.message, exc.detail) from None

        api.ledger(request, soulmod.EVENT, {
            #: THE BYTES, THE SHA8 AND WHETHER A COPY WAS KEPT. **Never the
            #: text**: this file is Ryan's account of what the robot is, and
            #: a ledger row is read by the console, by a results file and by
            #: the other box.
            "bytes": result["bytes"], "sha8": result["sha256"][:8],
            "written": result["written"], "kept": bool(result["kept"]),
        })
        #: BRIEF 686 (6): HIS SENTENCES ARE HIS. The self-ledger is told, so
        #: the robot never changes or drops a sentence he wrote.
        if result["written"] and getattr(api, "store", None) is not None:
            await asyncio.to_thread(soulmod.note_put, api.store, body["text"])
        root, loaded = _soul_roots()
        payload = {**result, "name": soulmod.NAME,
                   **{k: v for k, v in soulmod.describe(loaded, root).items()
                      if k in ("source", "restart_required", "override", "tree")}}
        #: 202 AND THE KNOBS' OWN NOTE when something was written: the
        #: bootstrap is read once at boot, so this is the same "stored, takes
        #: effect on the next restart" the knobs contract already names. A
        #: no-op is 200, because nothing is pending.
        return JSONResponse(payload, status_code=202 if result["written"] else 200)

    #: ======================================== BRIEF 686, the living soul
    #: The soul as it reads, each sentence with whose it is and its strength,
    #: and beneath each what it stands on; the proposals held for his reading
    #: (THE STOP: the first three are applied only on his approval here); the
    #: freeze; a restore of any version.

    def _soul_store() -> Any:
        if getattr(api, "store", None) is None:
            raise ConsoleError(503, "the brain has no store", {})
        return api.store

    @router.get("/soul/self", summary="the soul as a view over what it noticed of itself")
    async def soul_self(request: Request) -> dict[str, Any]:
        api.authorize(request)
        from mind import selfhood

        return await asyncio.to_thread(selfhood.describe, _soul_store(), now=time.time())

    @router.post("/soul/proposals/{n}/approve", summary="approve a held change of the soul")
    async def soul_approve(n: str, request: Request) -> Any:
        return await _soul_decide(n, "approve", request)

    @router.post("/soul/proposals/{n}/decline", summary="decline a held change of the soul")
    async def soul_decline(n: str, request: Request) -> Any:
        return await _soul_decide(n, "decline", request)

    async def _soul_decide(n: str, verdict: str, request: Request) -> Any:
        api.authorize(request)
        from mind import selfhood

        if not n.isdigit():
            raise ConsoleError(400, "a proposal is a number", {"n": n})
        out = await asyncio.to_thread(selfhood.decide, _soul_store(), int(n),
                                      approve=verdict == "approve", now=time.time())
        api.ledger(request, "console.soul_decide", {"n": int(n), "verdict": verdict,
                                                    "ok": bool(out.get("ok"))})
        if not out.get("ok"):
            raise ConsoleError(int(out.get("status") or 409), str(out.get("why")), out)
        return out

    @router.post("/soul/freeze", summary="freeze or thaw the whole soul file")
    async def soul_freeze(request: Request) -> Any:
        api.authorize(request)
        from mind import selfhood

        body = await _json_body(request)
        if not isinstance(body.get("frozen"), bool):
            raise ConsoleError(400, 'the body must be {"frozen": true|false}', {})
        out = await asyncio.to_thread(selfhood.set_frozen, _soul_store(), body["frozen"],
                                      now=time.time())
        api.ledger(request, "console.soul_freeze", {"frozen": body["frozen"]})
        return out

    @router.post("/soul/restore", summary="put a kept version of the soul back (restart or 04:00)")
    async def soul_restore(request: Request) -> Any:
        api.authorize(request)
        body = await _json_body(request)
        n = body.get("version")
        if not isinstance(n, int) or isinstance(n, bool) or n < 1:
            raise ConsoleError(400, 'the body must be {"version": <n>}', {})
        try:
            out = await asyncio.to_thread(soulmod.restore, _soul_store(), n)
        except soulmod.SoulWriteError as exc:
            raise ConsoleError(exc.status, exc.message, exc.detail) from None
        api.ledger(request, "console.soul_restore", {"version": n,
                                                     "ok": bool(out.get("noted"))})
        if not out.get("noted"):
            raise ConsoleError(404, str(out.get("why")), out)
        return JSONResponse(out, status_code=202)

    @router.post("/robot/{action}", summary="a body-protocol frame or a systemd action")
    async def robot(action: str, request: Request) -> Any:
        api.authorize(request)
        if action not in ROBOT_ACTIONS:
            raise ConsoleError(
                404, f"{action!r} is not a robot action", {"actions": list(ROBOT_ACTIONS)}
            )
        body = await _json_body(request)
        return await _robot_action(api, request, action, body)

    @router.post("/voice/clone", summary="register a reference clip as a TTS voice")
    async def voice_clone(request: Request) -> Any:
        api.authorize(request)
        length = request.headers.get("content-length")
        if length and length.isdigit() and int(length) > voicemod.MAX_UPLOAD_BYTES:
            raise ConsoleError(
                413,
                f"the body is {length} bytes; the cap is {voicemod.MAX_UPLOAD_BYTES}",
                {"max_bytes": voicemod.MAX_UPLOAD_BYTES},
            )
        parts = voicemod.parse_multipart(request.headers.get("content-type"), await request.body())
        missing = [f for f in ("audio", "ref_text", "name") if f not in parts]
        if missing:
            raise ConsoleError(
                422, f"the multipart body is missing {', '.join(missing)}", {"missing": missing}
            )
        base_url, key = voicemod.tts_target(api.brain)
        result = await voicemod.forward(
            base_url=base_url,
            key=key,
            name=parts["name"].text,
            ref_text=parts["ref_text"].text,
            audio=parts["audio"].data,
            replace=request.query_params.get("replace") in ("1", "true", "yes"),
            post=api.voice_post,
        )
        # Bytes and characters, never the clip or its words.
        api.ledger(
            request,
            "voice_clone",
            {
                "voice": result["voice"],
                "audio_bytes": len(parts["audio"].data),
                "ref_text_chars": result.get("ref_text_chars"),
                "forwarded_to": result["forwarded_to"],
                "replaced": result.get("replaced"),
                "speakable_now": bool(result.get("speakable_now")),
            },
        )
        return result

    @router.put("/voice/settings", summary="speed, volume and the engine's options, as knobs")
    async def voice_settings(request: Request) -> dict[str, Any]:
        api.authorize(request)
        body = await _json_body(request)
        unknown = sorted(set(body) - set(voicemod.SETTINGS_KNOBS))
        if unknown:
            raise ConsoleError(
                422,
                f"unknown voice settings: {', '.join(unknown)}",
                {"settings": sorted(voicemod.SETTINGS_KNOBS)},
            )
        written: dict[str, Any] = {}
        for field, value in body.items():
            name = voicemod.SETTINGS_KNOBS[field]
            row = await asyncio.to_thread(api.store.get, "knobs", name)
            if row is None:
                raise ConsoleError(404, f"there is no knob {name!r}", {"name": name})
            typed = knobmod.validate(name, row, value)
            api.store.set("knobs", name, {"value": typed}, writer=WRITER)
            applier = knobmod.APPLIERS.get(name)
            if applier is not None and not row.get("restart_required"):
                with contextlib.suppress(ConsoleError, Exception):
                    applier(api.brain, typed)
            written[field] = {"knob": name, "value": typed,
                              "restart_required": bool(row.get("restart_required"))}
        api.ledger(request, "voice_settings", {"settings": written})
        return {"settings": written}

    @router.get("/turn/sampling", summary="the reply's sampling and the table's groups in use")
    async def turn_sampling_get(request: Request) -> dict[str, Any]:
        """The reply's temperature, top_p, top_k and presence penalty IN USE,
        each with its source (console, env, unset), and the inner-voice
        passes' and Tier B's sampling, read-only (`console/turn_sampling.py`)."""
        api.authorize(request)
        rows = await asyncio.to_thread(sampmod.read_rows, api.store)
        return sampmod.describe(api.engine, rows)

    @router.put("/turn/sampling", summary="set or clear (null) the reply's or a group's sampling")
    async def turn_sampling_put(request: Request) -> dict[str, Any]:
        api.authorize(request)
        return await _turn_sampling_write(request, await _json_body(request))

    async def _turn_sampling_write(request: Request, body: dict[str, Any]) -> dict[str, Any]:
        """400 outside the bounds; else the rows, a read-back, the install on
        the running engine, and ONE ledger row with every field's old and new."""
        typed = sampmod.parse_body(body)
        rows = await asyncio.to_thread(sampmod.read_rows, api.store)
        changes = sampmod.write(api.store, rows, typed, writer=WRITER)
        rows = await asyncio.to_thread(sampmod.read_rows, api.store)
        sampmod.install(api.engine, rows)
        view = sampmod.describe(api.engine, rows)
        api.ledger(request, sampmod.LEDGER_EVENT, {
            "changes": changes, "in_use": view["in_use"],
            #: Brief 721: what each group of the table sends after this write.
            "groups_in_use": {g: v["in_use"] for g, v in view["groups"].items()},
            "env_default": sampmod.env_default(api.engine).as_request_kwargs(),
            "applied": api.engine is not None,
        })
        return {"changes": changes, **view}

    #: The generic knob route hands these four names to the route above, so
    #: Settings > Knobs and the sampling card share one validation (400) and
    #: one ledger row, and a write there reaches the running engine too.
    api.turn_sampling_write = _turn_sampling_write

    # ------------------------------------------------------------------
    # BRIEF 722: words it reaches for too often can be turned down.

    def _word_bias_read(now: Any) -> tuple[Any, dict[str, Any]]:
        """The row and the corpus the views need. Synchronous: a worker
        thread runs it, never the loop."""
        row = wbmod.read_row(api.store)
        since = now - wbmod._dt.timedelta(days=max(wbcore.COMMON_DAYS,
                                                    wbmod.RATE_DAYS * 2, wbmod.HELPER_DAYS))
        try:
            corpus = wbmod.read_corpus(api.store, api.session_id or "reachy", since)
        except Exception:
            log.exception("the word list's corpus read failed")
            corpus = {"its": [], "his": []}
        return row, corpus

    def _word_bias_check(raw: Any) -> list[dict[str, Any]]:
        """The typed list, or a 400 naming the entry and field."""
        try:
            entries = wbmod.check_entries(raw)
        except wbmod.WordBiasError as exc:
            raise ConsoleError(400, str(exc), {"index": exc.index, "field": exc.field,
                                               "value": exc.value,
                                               "strengths": list(wbcore.STRENGTH_ORDER),
                                               "max_entries": wbcore.MAX_ENTRIES}) from None
        return entries

    async def _word_bias_expanded(raw: Any) -> dict[str, Any]:
        """Validate (400), read and expand on worker threads. 503 when no
        tokenizer answers: nothing is saved half-expanded."""
        entries = _word_bias_check(raw)
        now = wbmod._now(api)
        row, corpus = await asyncio.to_thread(_word_bias_read, now)
        if not entries:
            #: An empty list turns nothing down and needs no tokenizer.
            return {"entries": [], "warnings": [], "row": row, "corpus": corpus,
                    "now": now, "common_words": 0}
        encode = wbmod.tokenizer_for(api)
        if encode is None:
            raise ConsoleError(503, "no tokenizer: Tier A's URL is not configured", {})
        common = wbmod.common_from(corpus)
        try:
            expanded = await asyncio.to_thread(wbmod.expand_all, entries, encode, common)
        except (httpx.HTTPError, KeyError, RuntimeError, ValueError) as exc:
            raise ConsoleError(503, f"Tier A's /tokenize did not answer: {exc}", {}) from None
        for e, typed in zip(expanded, entries, strict=True):
            e["acknowledged"] = typed["acknowledged"]
        return {"entries": expanded, "warnings": wbcore.warnings(expanded), "row": row,
                "corpus": corpus, "now": now, "common_words": len(common)}

    @router.get("/turn/word_bias", summary="the words it reaches for, turned down")
    async def word_bias_get(request: Request) -> dict[str, Any]:
        api.authorize(request)
        now = wbmod._now(api)
        row, corpus = await asyncio.to_thread(_word_bias_read, now)
        return wbmod.describe(api.engine, row, corpus, now)

    @router.post("/turn/word_bias/preview", summary="expand a word list without saving it")
    async def word_bias_preview(request: Request) -> dict[str, Any]:
        api.authorize(request)
        body = await _json_body(request)
        done = await _word_bias_expanded(body.get("entries"))
        return {"entries": done["entries"], "warnings": done["warnings"],
                "compiled": wbcore.compile_groups(done["entries"]),
                "common_words": done["common_words"],
                "expansion_rule": wbmod.EXPANSION_RULE, "common_rule": wbmod.COMMON_RULE}

    @router.put("/turn/word_bias", summary="replace the word list")
    async def word_bias_put(request: Request) -> dict[str, Any]:
        api.authorize(request)
        return await _word_bias_write(request, await _json_body(request))

    async def _word_bias_write(request: Request, body: dict[str, Any]) -> dict[str, Any]:
        """400 for a refused list; 409 while a shared first token is not
        acknowledged (the warning, nothing written); else the row, a
        read-back, the install on the running engine, ONE ledger row."""
        if set(body) - {"entries"}:
            raise ConsoleError(400, "the body is {\"entries\": [...]}",
                               {"unknown": sorted(set(body) - {"entries"})})
        done = await _word_bias_expanded(body.get("entries"))
        unacked = [w for w in done["warnings"]
                   if not done["entries"][w["index"]].get("acknowledged")]
        if unacked:
            raise ConsoleError(409, "a first token is shared: acknowledge each warning "
                               "before saving", {"warnings": unacked,
                                                 "entries": done["entries"]})
        old = wbmod.stored(done["row"])["entries"]
        before = {e["text"].lower(): e for e in old}
        stamp = wbmod._iso(done["now"])
        new: list[dict[str, Any]] = []
        for entry in done["entries"]:
            prior = before.get(entry["text"].lower())
            kept = {k: v for k, v in entry.items() if k != "acknowledged"}
            kept["added_at"] = (prior or {}).get("added_at") or stamp
            new.append(kept)
        wbmod.write(api.store, done["row"], new, writer=WRITER)
        row = await asyncio.to_thread(wbmod.read_row, api.store)
        groups = wbmod.install(api.engine, row)
        api.ledger(request, wbmod.LEDGER_EVENT, {
            "old": wbcore.summary(old), "new": wbcore.summary(new),
            "in_use": {g: {"logit_bias": v["logit_bias"], "bad_words": v["bad_words"]}
                       for g, v in groups.items()},
            "applied": api.engine is not None,
        })
        return {"old": wbcore.summary(old),
                **wbmod.describe(api.engine, row, done["corpus"], done["now"])}

    api.word_bias_write = _word_bias_write

    @router.get("/turn/word_bias/helper",
                summary="the words and phrases its replies used most, against his rate")
    async def word_bias_helper(request: Request) -> dict[str, Any]:
        api.authorize(request)
        now = wbmod._now(api)
        row, corpus = await asyncio.to_thread(_word_bias_read, now)
        return await asyncio.to_thread(
            wbmod.helper, corpus, now, wbmod.stored(row)["entries"])

    @router.get("/stt/substitutions", summary="the hearing fixes: built-in and console")
    async def stt_substitutions_get(request: Request) -> dict[str, Any]:
        """TASK 116: what the brain rewrites in a transcript before anyone reads it.

        `builtin` is `brain.turn.fixups.FIXUPS` (task 45, Ryan's ruled table,
        edited only in code). `console` is the table this route's PUT installs.
        `stored` is what `state.stt_substitutions` holds, which differs from
        `console` only when a stored table was refused at boot.
        """
        api.authorize(request)
        from ..turn import fixups

        row = await asyncio.to_thread(api.store.get, "state", "stt_substitutions")
        stored = ((row or {}).get("json") or {}).get("rules") if row else None
        return {
            "builtin": [[h, w] for h, w in fixups.FIXUPS.items()],
            "wake_names": list(fixups.WAKE_NAMES),
            "console": [list(r) for r in fixups.console_rules()],
            "stored": stored,
            "max_rules": fixups.CONSOLE_RULES_MAX,
            "semantics": ("whole words, any case, the replacement wearing the case it was "
                          "heard in; applied once at voice ingest, built-ins first; a typed "
                          "console message is never rewritten"),
        }

    @router.put("/stt/substitutions", summary="replace the console's substitution table")
    async def stt_substitutions(request: Request) -> dict[str, Any]:
        """TASK 116: validated by `fixups.compile_console_rules`, stored, and LIVE.

        Until task 116 this stored a table nothing read. Now the table is
        validated first (a 422 installs and stores nothing), stored in
        `state.stt_substitutions`, and installed in this process, so the next
        voice turn is read through it. The ledger row carries the COUNT, never
        the words: a rule can be a guest's name.
        """
        api.authorize(request)
        body = await _json_body(request)
        table = body.get("substitutions", body.get("table"))
        if table is None:
            raise ConsoleError(
                422, 'the body must be {"substitutions": [[heard, written], ...]}', None
            )
        from ..turn import fixups

        rules = _substitutions(table)
        try:
            fixups.compile_console_rules(rules)
        except ValueError as exc:
            raise ConsoleError(422, str(exc), None) from None
        api.store.set(
            "state", "stt_substitutions", {"json": {"rules": rules}}, writer=WRITER
        )
        live = fixups.set_console_rules(rules)
        api.ledger(request, "stt_substitutions", {"count": len(rules)})
        return {
            "count": len(rules),
            #: 269 STEP 4: the whole substitution table.
            "returned": len(rules),
            "total": len(rules),
            "substitutions": [list(r) for r in live],
            "applied": True,
            "note": ("live now: the next voice turn is read through these, after the "
                     "built-in rules"),
        }

    @router.post("/speakers/{speaker_id}/relabel", summary="rename a speaker and tell the robot")
    async def speaker_relabel(speaker_id: str, request: Request) -> dict[str, Any]:
        """Task 34 Part C.2: the row is keyed `<speaker_epoch>:<turn_seq>:<speaker_N>`.

        The path segment may be the whole key --
        `f3484d44:3633:speaker_1`, which is what the console renders from a
        turn row -- and it is then used verbatim. A bare tag needs an epoch
        AND a turn, taken from `{"epoch": ..., "turn_seq": ...}` in the body
        if they are there and otherwise from the newest turn of this session
        carrying that tag, which is the same resolution
        `RunEngine.bind_speaker` does for `chat.bind`.

        A bare tag that cannot be resolved to both is **422 and no write**,
        and so is a half key (`<epoch>:<speaker_N>`, the shape before C.2). It
        is the one refusal worth making loudly: a row keyed short of the turn
        is a **standing map**, and the next lone speaker inherits it. That is
        not hypothetical here -- `dfa06817:speaker_1 -> Ryan` was exactly such
        a row and was cleared by hand before it could greet a stranger by his
        name.
        """
        api.authorize(request)
        body = await _json_body(request)
        label = str(body.get("name") or body.get("label") or "").strip()
        if not label:
            raise ConsoleError(422, 'the body must be {"name": "..."}', {"speaker": speaker_id})
        confidence = body.get("confidence", 1.0)
        try:
            confidence = float(confidence)
        except (TypeError, ValueError):
            confidence = 1.0
        session = body.get("session") or api.session_id
        seq_floor = 0
        with contextlib.suppress(Exception):
            rows = await asyncio.to_thread(
                api.store.query,
                "turns", where={"session_id": session}, order="turn_seq desc", limit=1
            )
            seq_floor = int((rows[0].get("turn_seq") if rows else 0) or 0)

        from ..turn import binder as _binder

        epoch = str(body.get("epoch") or body.get("speaker_epoch") or "").strip()
        bound_seq: Any = body.get("turn_seq")
        if _binder.SPEAKER_KEY_SEP not in speaker_id and (not epoch or bound_seq is None):
            # One query for both halves, so they can never come from two
            # different turns. The relabel is about the utterance the console
            # is looking at, which is the newest one carrying this tag.
            with contextlib.suppress(Exception):
                seen = await asyncio.to_thread(
                    api.store.query,
                    "turns",
                    where={"session_id": session, "speaker": speaker_id},
                    order="turn_seq desc",
                    limit=1,
                )
                row = seen[0] if seen else {}
                epoch = epoch or str(row.get("speaker_epoch") or "").strip()
                if bound_seq is None:
                    bound_seq = row.get("turn_seq")
        key = _binder.binding_key(speaker_id, epoch, bound_seq)
        if key is None:
            raise ConsoleError(
                422,
                "a diarizer tag is not a binding key, and neither is a tag plus an "
                "epoch: a key short of the turn is a standing map that the next "
                "lone speaker inherits. The row is keyed "
                "'<speaker_epoch>:<turn_seq>:<speaker_N>'. Send the whole key in "
                'the path, or an {"epoch": "...", "turn_seq": N} in the body. No '
                f"turn of this session carries the tag {speaker_id!r}.",
                {"speaker": speaker_id, "session": session},
            )
        tag = _binder.speaker_of_key(key)
        # Part C.2: the floor is the turn in the key, and the SAME integer
        # goes into the row and into the frame below. The console used to
        # derive it as the session's newest turn; that is the same number when
        # the relabel is about the newest turn and the honest one when it is
        # not -- a row that speaks for turn N must not claim to speak from
        # turn N+5.
        seq_floor = int(_binder.turn_seq_of_key(key) or seq_floor)
        api.store.set(
            "speaker_bindings",
            key,
            # Migration 0013: the floor is STORED, not only broadcast. The same
            # integer goes into the row and into the frame below, so the wire
            # and the store say the same thing about which turns this binding
            # speaks for -- which is what `mind.intentions.speaker_is_ryan`
            # reads. Zero is the honest value on a session with no turns yet (it
            # claims every turn there will be, and there are none behind it);
            # the query cannot fail its way to a silent zero, because a store
            # that refuses the read above refuses this write too.
            {"name": label, "confidence": confidence, "bound_by": "console",
             "seq_floor": seq_floor},
            writer=WRITER,
        )
        from ..body import frames

        # Contract 4.10: the frame carries "the raw tag that was bound". The
        # epoch is the store's key, never the wire's.
        frame = frames.speaker_relabel(tag, label, seq_floor)
        clients = api.broadcast(frame, session)
        api.ledger(
            request,
            "speaker_relabel",
            {"speaker": tag, "key": key, "label": label, "session": session,
             "clients": clients},
        )
        return {
            "speaker": tag,
            "key": key,
            "speaker_epoch": _binder.epoch_of_key(key),
            "turn_seq": _binder.turn_seq_of_key(key),
            "name": label,
            "confidence": confidence,
            "seq_floor": seq_floor,
            "frame": frame,
            "clients": clients,
        }

    @router.post("/session/reset", summary="the 04:00 boundary, on demand")
    async def session_reset(request: Request) -> dict[str, Any]:
        api.authorize(request)
        body = await _json_body(request)
        # `session_id` is optional and usually absent: `Store.day_boundary`
        # mints the service day's own id when it is not named
        # (`store.boundary.default_session_id`), which is what the 04:00
        # boundary does. Naming one is for a person who wants a labelled
        # session, and it is the only way this route can keep the old id.
        session_id = body.get("session_id") or None
        previous = None
        with contextlib.suppress(Exception):
            previous = await asyncio.to_thread(api.store.current_session_id)
        try:
            result = api.store.day_boundary(writer=WRITER, session_id=session_id)
        except Exception as exc:
            raise ConsoleError(500, f"the day boundary failed: {exc}", None) from None
        from ..body import frames

        # The frame goes to the robot on the socket's session, which is the
        # brain's configured one and not the store's new day id.
        clients = api.broadcast(frames.session_reset())
        api.ledger(
            request,
            "session_reset",
            {"previous": previous, "session_id": session_id, "clients": clients},
        )
        return {"previous": previous, "session": result, "clients": clients}

    @router.get("/danger/wipe", summary="the last memory wipe's verdict, from its own log")
    async def danger_wipe_status(request: Request) -> dict[str, Any]:
        api.authorize(request)
        from . import danger

        return {"log": str(api.wipe_log), **danger.read_verdict(api.wipe_log)}

    @router.post("/danger/wipe", summary="erase conversation, mind, faces and names")
    async def danger_wipe(request: Request) -> Any:
        """TASK 116, RYAN-DECISIONS 23. `{"dry_run": true}` or `{"confirm": "wipe N"}`.

        The dry run is the plan: every count erased and kept. The confirmation
        is the plan's own `confirm_phrase`, which carries the total, so a store
        that changed between the two answers 409 with the new plan instead of
        erasing a different set than the one Ryan read. A matching
        confirmation starts `brain.console.danger wipe` as a transient systemd
        service and answers 202: that process stops perception and this brain
        first (`danger.py`'s header says why it cannot be done in here),
        recounts and refuses on a difference, backs up, erases, and starts both.
        """
        api.authorize(request)
        body = await _json_body(request)
        from . import danger

        #: BRIEF 490 (1): a COUNT(*) over every table, `ledger` included.
        #: BRIEF 491: on a read connection, so the scan holds nothing the
        #: writer needs.
        current = await asyncio.to_thread(_wipe_plan, api.store, api.mint_crops_dir)
        if body.get("dry_run") is True:
            return {"dry_run": True, **current,
                    "backup_dir": str(api.wipe_backup_dir),
                    "stops_then_starts": [danger.PERCEPTION_UNIT, danger.BRAIN_UNIT]}
        phrase = body.get("confirm")
        if not isinstance(phrase, str) or not phrase:
            raise ConsoleError(422, 'wipe takes {"dry_run": true} or {"confirm": "wipe N"}', None)
        if phrase.strip() != current["confirm_phrase"]:
            raise ConsoleError(409, "the confirmation does not match the store as it is now",
                               {"plan": current, "got": phrase[:40]})
        # TASK 124: ONE wipe per brain process. The unit name is per-second, so
        # two confirms a few seconds apart launched two wipes into one log. The
        # first stops this brain; until the replacement serves, a second is 409.
        if api.wipe_launched is not None:
            raise ConsoleError(409, "a wipe was already launched from this brain; it stops "
                                    "and restarts the brain, so wait for that",
                               {"launched": api.wipe_launched})
        unit = "hexapod-wipe-" + time.strftime("%Y%m%dT%H%M%S", time.gmtime())
        await asyncio.to_thread(danger.note_launch, api.wipe_log, unit)
        argv = danger.launch_argv(db=api.store.path, mint_dir=api.mint_crops_dir,
                                  backup_dir=api.wipe_backup_dir,
                                  expected_total=current["total"], log_path=api.wipe_log,
                                  unit=unit)
        rc, output = await asyncio.to_thread(api.danger_launch, argv)
        api.ledger(request, "wipe_launch", {"total": current["total"], "unit": unit,
                                            "rc": rc, "erase": current["erase"]})
        if rc != 0:
            raise ConsoleError(502, "the wipe process could not be started",
                               {"rc": rc, "output": output, "argv": argv})
        api.wipe_launched = unit
        return JSONResponse(
            {"started": True, "unit": unit, "total": current["total"],
             "log": str(api.wipe_log), "backup_dir": str(api.wipe_backup_dir),
             "note": ("perception and this brain stop now and start again when the wipe "
                      "is done; the console reconnects, then reads GET /api/danger/wipe")},
            status_code=202)

    @router.post("/message", summary="a typed message into the robot's conversation")
    async def message(request: Request) -> dict[str, Any]:
        """TASK 114 PART D: the chat panel's send. Ryan, 2026-09-29: "the same
        "chat" side panel" -- RRRobot's, which sent (`/web/message`).

        The turn is submitted exactly as the robot's own `chat.send` submits
        one (`body/server.py`), with `trigger="web"` and `via="web"`: the
        priority table has carried `web` beside `voice` at 100 since task 11
        (`turn/states.py`), and the gate stack treats the two alike
        (`turn/gates.py`). So a typed message is a turn of his like a spoken
        one: the gates may drop it, the engine may queue or coalesce it, and
        the robot answers it aloud on the session it serves.

        **The ledger row carries the length, never the words** (CLAUDE.md: a
        log records the LENGTH of the text it handled). The words go where
        every turn's words go, the `turns` row the engine writes, and nowhere
        else.
        """
        api.authorize(request)
        body = await _json_body(request)
        text = body.get("text")
        if not isinstance(text, str) or not text.strip():
            raise ConsoleError(422, 'message takes {"text": "..."}, not empty', None)
        text = text.strip()
        if len(text) > MESSAGE_MAX_CHARS:
            raise ConsoleError(422, f"a message is at most {MESSAGE_MAX_CHARS} characters",
                               {"chars": len(text), "max_chars": MESSAGE_MAX_CHARS})
        msg_id = body.get("client_msg_id")
        if msg_id is not None and (not isinstance(msg_id, str) or not msg_id
                                   or len(msg_id) > MESSAGE_ID_MAX_CHARS):
            raise ConsoleError(422, f"client_msg_id is a string of 1..{MESSAGE_ID_MAX_CHARS}",
                               None)
        engine = api.engine
        if engine is None:
            raise ConsoleError(503, "this brain has no turn engine, so nothing can take a message",
                               {"why": "the console was mounted without a brain"})
        from ..turn.turns import Turn

        turn = Turn(text=text, session_id=api.session_id, client_msg_id=msg_id,
                    trigger="web", via="web")
        run_id, admission = await engine.submit(turn)
        admitted = getattr(admission, "value", str(admission))
        api.ledger(request, "message",
                   {"chars": len(text), "run_id": run_id, "admission": admitted,
                    "client_msg_id": msg_id, "session": api.session_id})
        return {"run_id": run_id, "admission": admitted, "session": api.session_id,
                "chars": len(text), "client_msg_id": msg_id}

    # ---------------------------------------------------- perception proxies

    @router.get("/perception/frame",
                summary="the camera's last frame as a thumbnail (task 33 Part C.3)")
    async def perception_frame(request: Request) -> Response:
        """The head camera's last frame, downscaled, bearer gated. `FRAME_STALE_S`.

        TWO DIFFERENCES FROM THE CONTRACT'S ORIGINAL SENTENCE, both recorded in
        `docs/contracts/console-api.md`:

          * **the detections are not drawn on it.** The contract said "the
            latest JPEG with detections drawn"; drawing them means an image
            library in the brain's venv and a second copy of the tracker's idea
            of where the boxes are. The boxes are already served, in pixels of
            this same decoded frame, by `GET /api/perception/faces.json`, and
            the console draws them over the thumbnail itself -- which is one
            source of truth for the geometry instead of two.
          * **`source=body` is still 503.** There is one camera on this robot's
            head link and `ingest_head` pulls one URL. A body source would be a
            second ingest, not a second route.

        `Content-Type: image/jpeg`, the bytes as written, and three headers a
        console reads without a second request: the age, the measured pixel
        size, and which bound that size was checked against.
        """
        api.authorize(request)
        source = request.query_params.get("source", "head")
        if source not in ("head", "body"):
            raise ConsoleError(422, "source must be head or body", {"source": source})
        if source == "body":
            raise _perception_unavailable(
                "frame",
                {"source": source,
                 "why": "there is one camera, on the head link; ingest_head "
                        "pulls one URL (docs/rules/perception.md section 10)"},
            )
        shot = api.read_frame_snapshot()
        return Response(
            content=shot["jpeg"],
            media_type=FRAME_MEDIA_TYPE,
            headers={
                "Cache-Control": "no-store",
                "X-Frame-Age-S": f"{shot['age_s']:.3f}",
                "X-Frame-Size": f"{shot['w']}x{shot['h']}",
                "X-Frame-Bound": f"{shot['bound']['w']}x{shot['bound']['h']}"
                                 f" ({shot['bound']['from']})",
            },
        )

    @router.get("/perception/mint-crop",
                summary="the crop perception wrote when a pid was minted (task 35 D)")
    async def perception_mint_crop(request: Request) -> Response:
        """What the camera saw at the moment this pid came into existence.

        `?pid=<pid>&which=face|frame`. Bearer gated exactly like
        `GET /api/perception/frame`, and for the harder reason: that route
        serves a room, this one serves a face. `api.authorize` runs **before
        the path is built and before any file is touched**, which is task 33
        Part C's shape and is why an unauthorised request cannot even probe
        whether a pid has a crop.

        Three answers other than the picture, each with its own status:
        **422** for a pid that is not a pid or a `which` that is not one of the
        two names; **404** when nothing was written or the crops have been
        dropped, with the four reasons in the detail; **403** when the pid
        belongs to a named person, because then the file should have been
        deleted and serving it would be the console handing out a photograph of
        somebody it can name.
        """
        api.authorize(request)
        pid = (request.query_params.get("pid") or "").strip()
        which = (request.query_params.get("which") or "face").strip()
        #: BRIEF 490 (1): `_named_pid` is an `entities` query; the files too.
        crop = await asyncio.to_thread(api.read_mint_crop, pid, which)
        meta = crop["meta"]
        headers = {
            "Cache-Control": "no-store",
            "X-Crop-Which": crop["which"],
            "X-Crop-Size": f"{crop['w']}x{crop['h']}",
            "X-Crop-Age-S": f"{crop['age_s']:.3f}",
        }
        # The caption, from `mint.json`, so the page can say when and where
        # without a second request. Absent keys are simply absent headers.
        if isinstance(meta.get("at"), (int, float)):
            headers["X-Crop-Minted-At"] = f"{float(meta['at']):.3f}"
        if isinstance(meta.get("bearing_deg"), (int, float)):
            headers["X-Crop-Bearing-Deg"] = f"{float(meta['bearing_deg']):.2f}"
        return Response(content=crop["jpeg"], media_type=MINT_CROP_MEDIA_TYPE,
                        headers=headers)

    # ------------------------------------------------- BRIEF 780: the yardstick

    def _gallery_names() -> list[str]:
        return [str(r["name"]) for r in perception_views.people(api.store) if r.get("name")]

    def _answers() -> dict[str, Any]:
        return {"people": list(yardstick.PEOPLE_ANSWERS),
                "who": sorted(set(_gallery_names())) + [yardstick.SOMEONE_ELSE],
                "doing": list(yardstick.DOING_ANSWERS),
                "interruptible": list(yardstick.INTERRUPTIBLE_ANSWERS),
                "description": list(yardstick.DESCRIPTION_ANSWERS)}

    @router.get("/yardstick", summary="the vision sample: what is held, or the frozen set")
    async def yardstick_sample(request: Request) -> dict[str, Any]:
        """BRIEF 780: before his freeze, what 781's collector holds so far
        (items, hours with him present, the strata table with its empty
        cells); after it, the frozen sample, its progress and the answers."""
        api.authorize(request)

        def read() -> dict[str, Any]:
            sample = yardstick.frozen(api.store)
            if sample is None:
                return yardstick.collected(api.store, api.scenes_dir, now=time.time())
            latest = yardstick.labels(api.store)
            return {"frozen": True, "sample": sample,
                    "progress": yardstick.progress(sample, latest),
                    "labels": {k: v for k, v in latest.items() if k in sample["clips"]},
                    "answers": _answers()}

        return await asyncio.to_thread(read)

    @router.post("/yardstick/freeze", summary="his button: freeze the sample, once")
    async def yardstick_freeze(request: Request) -> dict[str, Any]:
        """Choose the sample, hard-link its files into the yardstick's own tree
        and write the one row by set_if. A second press changes nothing and
        answers the sample that stands (`made: false`)."""
        api.authorize(request)
        body = await _json_body(request)
        if body:
            raise ConsoleError(400, f"{sorted(body)[0]}: the freeze takes no field",
                               {"field": sorted(body)[0]})

        def write() -> dict[str, Any]:
            got = yardstick.freeze(api.store, api.scenes_dir, api.yardstick_dir,
                                   now=time.time(), writer=WRITER)
            return {**got, "progress": yardstick.progress(got["sample"],
                                                          yardstick.labels(api.store))}

        got = await asyncio.to_thread(write)
        if got["made"]:
            api.ledger(request, "yardstick.freeze",
                       {"clips": len(got["sample"].get("clip_ids") or ())})
        return got

    @router.get("/yardstick/frame", summary="one frame of a frozen yardstick clip")
    async def yardstick_frame(request: Request) -> Response:
        """`?clip=&n=`: frame `n` of a frozen clip, from the yardstick's own
        hard links on this box, sent to the console only. 400 for a clip not in
        the sample or a frame number it does not have."""
        api.authorize(request)
        clip = request.query_params.get("clip")
        n = request.query_params.get("n")

        def read() -> bytes:
            path = yardstick.frame_path(yardstick.frozen(api.store), api.yardstick_dir,
                                        clip, n)
            try:
                size = path.stat().st_size
            except FileNotFoundError:
                raise ConsoleError(404, "the yardstick holds no such frame",
                                   {"clip": clip, "n": n}) from None
            if size > yardstick.FRAME_MAX_BYTES:
                raise ConsoleError(503, "the frame is larger than the cap",
                                   {"bytes": size, "max_bytes": yardstick.FRAME_MAX_BYTES})
            blob = path.read_bytes()
            if jpeg_size(blob) is None:
                raise ConsoleError(503, "the frame is not a JPEG", {"bytes": len(blob)})
            return blob

        blob = await asyncio.to_thread(read)
        return Response(content=blob, media_type=FRAME_MEDIA_TYPE,
                        headers={"Cache-Control": "no-store"})

    @router.post("/yardstick/label", summary="his answer for one yardstick clip")
    async def yardstick_label(request: Request) -> dict[str, Any]:
        """One `yardstick.label` ledger row (source console), never deleted; a
        relabel is a new row. Every field is validated and a bad one is a 400
        that names it."""
        api.authorize(request)
        body = await _json_body(request)

        def write() -> dict[str, Any]:
            sample = yardstick.frozen(api.store)
            row = yardstick.validate_label(body, sample, _gallery_names())
            rid = api.store.append("ledger", {"source": yardstick.LABEL_SOURCE, "json": row},
                                   writer=WRITER)
            return {"row": rid, "label": row,
                    "progress": yardstick.progress(sample, yardstick.labels(api.store))}

        return await asyncio.to_thread(write)

    # ------------------------------------------ BRIEF 833: the blind pairs

    def _pair_frames(loaded: dict[str, Any]) -> dict[str, int]:
        clips = (yardstick.frozen(api.store) or {}).get("clips") or {}
        return {p["clip"]: len((clips.get(p["clip"]) or {}).get("files") or ())
                for p in loaded.get("pairs") or ()}

    @router.get("/yardstick/pairs", summary="787's blind description pairs, one clip each")
    async def yardstick_pairs(request: Request) -> dict[str, Any]:
        """BRIEF 833: the served pairs (the two texts differ), left and right
        flipped per pair server-side, with his newest answer to each; never an
        arm name or the key. `?tally=1` asks for the tally by arm, which is
        also answered once every pair is answered. Any other parameter, or
        another value of `tally`, is a 400."""
        api.authorize(request)
        params = request.query_params
        extra = sorted(k for k in params if k != "tally")
        if extra:
            raise ConsoleError(400, f"{extra[0]}: is not a parameter of the pairs",
                               {"field": extra[0]})
        raw = params.get("tally")
        if raw is not None and raw not in ("0", "1"):
            raise ConsoleError(400, "tally: must be 0 or 1", {"field": "tally", "got": raw[:16]})

        def read() -> dict[str, Any]:
            loaded = blind_pairs.load(api.yardstick_dir)
            latest = blind_pairs.answers(api.store) if loaded.get("available") else {}
            return blind_pairs.public(loaded, latest, _pair_frames(loaded),
                                      want_tally=raw == "1")

        return await asyncio.to_thread(read)

    @router.post("/yardstick/pairs/answer", summary="his answer for one blind pair")
    async def yardstick_pairs_answer(request: Request) -> dict[str, Any]:
        """`{"pair", "answer": left|right|same|both_wrong, "note"?}`: one
        `yardstick.pair` ledger row (source console), the arms resolved here
        from the key and never sent back; a re-answer is a new row. A bad
        field, an unknown pair or one whose texts are the same is a 400."""
        api.authorize(request)
        body = await _json_body_any(request)

        def write() -> dict[str, Any]:
            loaded = blind_pairs.load(api.yardstick_dir)
            row = blind_pairs.validate_answer(body, loaded)
            rid = api.store.append("ledger", {"source": blind_pairs.PAIR_SOURCE, "json": row},
                                   writer=WRITER)
            return {"row": rid, "pair": row["pair"], "answer": row["answer"],
                    "note": row["note"],
                    "progress": blind_pairs.progress(loaded, blind_pairs.answers(api.store))}

        return await asyncio.to_thread(write)

    # ---------------------------------- BRIEF 802 Part A: the gesture session

    def _remote(request: Request) -> str | None:
        return getattr(getattr(request, "client", None), "host", None)

    @router.get("/yardstick/gestures", summary="the gesture session, its script and the sessions")
    async def yardstick_gestures(request: Request) -> dict[str, Any]:
        """The current session (open or not, the seconds left), the script,
        its marks (each with the row that superseded it), and the sessions with
        the frames, seconds and bytes perception wrote. A session past its
        bound is ended BY the bound here (it exists so a forgotten session
        cannot fill the disk)."""
        api.authorize(request)

        def read() -> dict[str, Any]:
            return gestures.view(api.store, api.gestures_dir, now=gestures.clock(),
                                 writer=WRITER)

        return await asyncio.to_thread(read)

    @router.post("/yardstick/gestures/start", summary="his button: start a gesture session")
    async def yardstick_gestures_start(request: Request) -> dict[str, Any]:
        """`{"bound_s"?: 30..900 (default 300), "passes"?: ["near", "far"]}`:
        writes the control row perception's capture reads. 400 for a bad body,
        409 while a session is open."""
        api.authorize(request)
        body = await _json_body_any(request)
        remote = _remote(request)

        def write() -> dict[str, Any]:
            gestures.start(api.store, body, now=gestures.clock(), writer=WRITER,
                           remote=remote)
            return gestures.view(api.store, api.gestures_dir, now=gestures.clock(),
                                 writer=WRITER)

        return await asyncio.to_thread(write)

    @router.post("/yardstick/gestures/mark", summary="one prompt's span, from the script")
    async def yardstick_gestures_mark(request: Request) -> dict[str, Any]:
        """One `yardstick.gesture` ledger row (source console): session,
        prompt, gesture, distance, t_start, t_end, redo_of. A redo is a new row
        that supersedes; nothing is deleted. A bad field is a 400 naming it."""
        api.authorize(request)
        body = await _json_body_any(request)

        def write() -> dict[str, Any]:
            got = gestures.mark(api.store, body, now=gestures.clock(), writer=WRITER)
            return {**got, "marks": gestures.marks(api.store, got["mark"]["session"])}

        return await asyncio.to_thread(write)

    @router.post("/yardstick/gestures/stop", summary="end the gesture session")
    async def yardstick_gestures_stop(request: Request) -> dict[str, Any]:
        """`{"session"}`: ends it; a session already ended (by a stop or its
        bound) answers as it stands. 400 for a bad body or another session."""
        api.authorize(request)
        body = await _json_body_any(request)
        remote = _remote(request)

        def write() -> dict[str, Any]:
            gestures.stop(api.store, body, now=gestures.clock(), writer=WRITER,
                          remote=remote)
            return gestures.view(api.store, api.gestures_dir, now=gestures.clock(),
                                 writer=WRITER)

        return await asyncio.to_thread(write)

    @router.get("/perception/room", summary="the room now (task 33 Part C.1)")
    async def perception_room(request: Request) -> dict[str, Any]:
        """Who is here, what is here, and whether the eye is open.

        Task 33 Part C.1, and the first perception route on this API that
        answers with something. It is **read-only over the store** -- `state.
        room_now`, `entities`, `face_prototypes`, `state.enrolment.provisional`
        and perception's `ledger` rows -- and it calls nothing in perception:
        the brain cannot (`perception_views.py`'s header). The aggregation is
        here rather than in the browser for `mind_views`' reason: the join is
        four tables and the page is one table.
        """
        api.authorize(request)
        params = request.query_params
        return await asyncio.to_thread(
            perception_views.room, api.store,
            hours=_int_param(params.get("hours"), perception_views.DEFAULT_HOURS,
                             1, perception_views.MAX_HOURS),
        )

    @router.get("/perception/person",
                summary="one person, or the index (task 33 Part C.1)")
    async def perception_person(request: Request) -> dict[str, Any]:
        """`?key=` is one person's page; no `key` is the index it is reached from.

        One route and not two, for the reason `GET /api/state/{table}` is one
        route: the index and the row are the same read at two widths, and a
        second path would be a second thing to keep in the contract.

        A key the store has never seen is **200 with `exists: false`**, not
        404. The page's job is to say what is known about a person, and "I have
        never seen this person" is an answer; a 404 would make the console show
        an error box where the honest empty page belongs, which is exactly what
        the brief's "renders on an empty store" is guarding against. A
        malformed request -- a key that is not a string -- is still a 422.
        """
        api.authorize(request)
        params = request.query_params
        key = (params.get("key") or "").strip()
        hours = params.get("hours")
        if not key:
            rows = await asyncio.to_thread(perception_views.people, api.store)
            #: 269 STEP 4: this index is unbounded -- `perception_views.
            #: people` returns every row -- so the page IS the population
            #: and `total` equals `returned` rather than being unknown.
            return {"view": "people", "count": len(rows),
                    "returned": len(rows), "total": len(rows), "people": rows}
        return await asyncio.to_thread(
            perception_views.person, api.store, key,
            hours=None if hours in (None, "") else _int_param(
                hours, perception_views.DEFAULT_HOURS, 1, perception_views.MAX_HOURS),
        )

    @router.get("/perception/faults",
                summary="the camera fault line over the last day (task 33 Part C.1)")
    async def perception_faults(request: Request) -> dict[str, Any]:
        """Dark, frozen and transport, bucketed by hour, with the self-heals.

        `?hours=` defaults to 24 -- the brief's "over the last day" -- and is
        bounded 1..336. Out of range is a 422 and not a silent clamp, which is
        `GET /api/mind/affect?days=`'s rule and this file's everywhere.

        THE THIRD FAULT'S NAME. The brief says "transport"; the store's word is
        `error` (`ingest_head.CAMERA_ERROR`). The response counts it under
        `transport` and carries `fault_states` -- the map from the page's word
        to the ledger's -- so a reader who greps for what the page showed finds
        the rows.
        """
        api.authorize(request)
        return await asyncio.to_thread(
            perception_views.faults, api.store,
            hours=_int_param(request.query_params.get("hours"),
                             perception_views.DEFAULT_HOURS, 1,
                             perception_views.MAX_HOURS),
        )

    @router.get("/perception/gallery", summary="who the robot knows, and who it cannot name")
    async def perception_gallery(request: Request) -> dict[str, Any]:
        """TASK 116: the gallery, built on the one picture rule this system has.

        Task 33 Part C left this a stub because "no face crop is stored
        anywhere". That stopped being true at task 35 Part D: perception writes
        a crop when it MINTS a pid (`perception/mint_crops.py`), and DELETES it
        when an enrolment names that pid, and `GET /api/perception/mint-crop`
        refuses a named pid's crop with a 403 as the second end of that rule.
        So the gallery has two halves and only one of them has pictures:

          * `named`: the people it knows by name, with who named them and how
            many prototypes are banked. **No picture, by rule** -- a named
            member of the household is exactly who the drop exists for.
          * `unnamed`: anonymous people it has seen, newest first, each with
            `crop` true when a mint crop is on disk. The page shows the crop so
            Ryan can say who it is (`POST /api/perception/enroll`).

        Built from `perception_views.people`, the person index the person page
        already reads, so a row here and a row there are the same row.
        """
        api.authorize(request)
        rows = await asyncio.to_thread(perception_views.people, api.store)
        named, unnamed = [], []
        for row in rows:
            if row.get("name"):
                named.append(row)
            elif row.get("pid") and not row.get("retired_reason"):
                pid = str(row["pid"])
                row["crop"] = safe_pid(pid) and (
                    api.mint_crops_dir / pid / MINT_CROP_FILENAMES["face"]).is_file()
                unnamed.append(row)
        return {
            "named": named,
            "unnamed": unnamed[:GALLERY_UNNAMED_CAP],
            "unnamed_total": len(unnamed),
            "rule": ("a picture is kept only of someone the robot cannot name; naming "
                     "them drops it (task 35 Part D)"),
        }

    @router.post("/perception/enroll", summary="name a person the robot has seen")
    async def perception_enroll(request: Request) -> dict[str, Any]:
        """TASK 116: console enrolment, `entities.enrolled_by = 'console'`.

        Task 33 Part C refused this for two reasons, and both are answered:

          * "the brain cannot call perception" -- it does not need to. The
            conversation's enrolment writes `entities` through the store and
            perception picks the name up on its next gallery pass
            (`perception/gallery.py:load_gallery`); this does the same.
          * "a second writer of the same column, built without the tool's
            name validation and provisional rule" -- this writes through the
            TOOL'S OWN `write_enrolment` (moved to module level for it) and
            runs the tool's own name validation (`_name`: the shape rule and
            the always-refused words). The provisional step is not skipped by
            accident: it exists because a name HEARD once may be misheard, and
            here the name is TYPED by the person deciding, which is what
            migration 0011 defined `console` for.

        Body: `{"pid": "<hex>", "name": "...", "insist": false}`. The pid must
        be an anonymous person row (`anon:<pid>`) that is not already named or
        merged. A robot-name refusal ("Reachy", "Reggie") is the insistable
        kind in the tool, and here too: 409 unless `insist` is true.
        """
        api.authorize(request)
        body = await _json_body(request)
        from ..tools import enrolment as enrolmod
        from ..tools import reserved_names

        pid = str(body.get("pid") or "").strip()
        if not safe_pid(pid):
            raise ConsoleError(422, "pid must be a short alphanumeric id", {"pid": pid[:64]})
        try:
            name = enrolmod._name({"name": body.get("name")})
        except enrolmod.RefusedName as exc:
            raise ConsoleError(422, str(exc), {"rule": exc.refusal.rule,
                                               "insistable": False}) from None
        except enrolmod.SchemaError as exc:
            raise ConsoleError(422, str(exc), None) from None
        insist = body.get("insist") is True
        refusal = reserved_names.refusal_for(name)
        if refusal is not None and not insist:
            raise ConsoleError(409, f"{name!r} is refused because {refusal.because}",
                               {"rule": refusal.rule, "insistable": True,
                                "insist_with": {"insist": True}})
        anon = enrolmod.entity_key(pid)
        row = await asyncio.to_thread(api.store.get, "entities", anon)
        if row is None or row.get("kind") != "person":
            raise ConsoleError(404, "no anonymous person has this pid", {"key": anon})
        if str(row.get("label") or "").strip() or str(row.get("merged_into") or "").strip():
            raise ConsoleError(409, "this person is already named or merged",
                               {"key": anon, "label": row.get("label"),
                                "merged_into": row.get("merged_into")})
        # TASK 124. A retired row (task 35's phantom repair) is not somebody a
        # name can be given to; results 116 said this was refused and it was not.
        if str(row.get("retired_reason") or "").strip():
            raise ConsoleError(409, "this row was retired and is not a person to name",
                               {"key": anon, "retired_reason": row.get("retired_reason")})
        # TASK 124. A name that already belongs to ANOTHER face: `write_enrolment`
        # sets `id:<name>.face_person_id` to the new pid, and perception links a
        # name to one pid, so the known person's bank would be orphaned by one
        # click. Refused; renaming a known person is not this route's job.
        # Compared WITHOUT CASE across every named person: `named_key` keeps the
        # case, so "ryan" beside "Ryan" would be a second row and a second face
        # under one name, which is the same fault by another spelling.
        wanted = name.casefold()
        people = await asyncio.to_thread(
            api.store.query, "entities", where={"kind": "person"}, limit=5000)
        for other in people:
            label = str(other.get("label") or "").strip()
            held = str(other.get("face_person_id") or "").strip()
            if label and label.casefold() == wanted and held and held != pid:
                raise ConsoleError(
                    409, f"{name!r} is already the name of someone the robot knows",
                    {"key": other.get("key"), "label": label, "face_person_id": held})
        key = enrolmod.write_enrolment(api.store, name=name, pid=pid, anon=anon,
                                       enrolled_by="console", writer=WRITER)
        api.ledger(request, "enroll", {"pid": pid, "entity_key": key,
                                       "merged_from": anon if anon != key else None,
                                       "insisted": bool(refusal is not None and insist)})
        return {
            "entity_key": key, "name": name, "pid": pid,
            "merged_from": anon if anon != key else None,
            "enrolled_by": "console",
            "note": ("perception reads the name on its next gallery pass, within about a "
                     "minute, and then drops this pid's crop"),
        }

    @router.get("/perception/faces.json",
                summary="the faces document the robot polls at 4 Hz (task 31 B.5)")
    async def perception_faces(request: Request) -> JSONResponse:
        """`faces.json`, verbatim, with the token. See `FACES_STALE_S` above.

        The path ends in `faces.json` on purpose and not for decoration: the
        robot derives the reverse channel's two addresses by stripping a
        trailing `/faces.json` from `FACE_WIDE_SERVICE_URL`. **Task 34 Part A
        serves both**, immediately below, so the base this path leaves behind
        (`/api/perception`) is now a real prefix and not a 404.

        Task 31 B.5's note here called them "the two `/attention/*` routes",
        after `docs/rules/perception.md` section 12. Only one of them is under
        `/attention`; the Pi's own source says `base + "/object_bearing"` and
        `base + "/attention/refresh_target"`. See `perception_views.py`'s
        section 4 header.

        `Cache-Control: no-store` because this document is only ever correct
        for about 125 ms and there is an `httpx` client, a Wi-Fi link and a
        router between us and its reader.
        """
        api.authorize(request)
        #: TASK 114 PART D: the console's camera strip reads this document too,
        #: and `pulls` is "the robot's own fetches" -- read first because a zero
        #: here means the robot is not pointed at this brain at all. A console
        #: poll counted beside the Pi's would make that zero impossible to see.
        #: So the console marks its reads `?from=console` and they are not
        #: counted. The Pi never sends the parameter (its client builds the
        #: bare path), so every unmarked read is still the robot's.
        robot = request.query_params.get("from") != "console"
        try:
            document, age = api.read_faces_feed()
        except ConsoleError:
            # Counted before it is raised: the 503s are the half of this feed's
            # traffic that says perception stopped, and they are exactly as
            # invisible as the 200s under `access_log=False`.
            if robot:
                api.pulls.record(FACES, found=False)
            raise
        if robot:
            api.pulls.record(FACES, found=True)
        return JSONResponse(
            document,
            headers={"Cache-Control": "no-store", "X-Faces-Age-S": f"{age:.3f}"},
        )

    # ------------------------------------------------- the reverse channel

    @router.get("/perception/object_bearing",
                summary="one bearing for [LOOK:<object>] (task 34 Part A)")
    async def perception_object_bearing(request: Request) -> dict[str, Any]:
        """`?ref=<label|key>` -> one trusted bearing the robot can turn to.

        **The path has no `/attention` prefix and that is not a typo.** The Pi
        builds this address as `base + "/object_bearing"`
        (`rrrobot/tools/core_tools.py:273`, read off the deployed venv) while it
        builds the idle glance's as `base + "/attention/refresh_target"`
        (`rrrobot/audio_coordinator.py:627`). The old debug server dispatched
        them the same asymmetric way (`debug_http.py:170-173`).
        `docs/rules/perception.md` section 12 writes `/attention/object_bearing`
        for both and is wrong; serving that would have 404ed every
        `[LOOK:<object>]` into a `logger.debug` on a box that writes no log.

        A missing `?ref=` is **400 with the old service's own words**
        (`debug_http.py:453-456`), not this API's 422, because the consumer of
        that answer is a robot whose error path is `except Exception -> None`
        and the shape it was written against is the one worth keeping.

        Not found is **200 with `found: false`**, not 404: "there is no located
        object of that class" is an answer to the question, and
        `_try_object_look` reads `found` and falls through to the person-look
        path on it (`core_tools.py:300-301`).

        **Task 35 Part H: `?ref=` may name a person, and usually does.** The
        model's commonest `[LOOK:<x>]` is the person it is speaking to -- 491
        tags over the store's life, nearly all `[LOOK:ryan]`, every one of them
        answered "no located object of that class" until this part. A ref that
        matches no located object is looked up in `state.room_now`'s roster by
        identity or by pid (the dwell wake asks for `[LOOK:<pid>]`), and the
        answer comes back in the same shape, so the Pi's parser and its 60 deg
        envelope are untouched. `kind` says which branch answered. An object
        wins a collision; `perception_views.object_bearing` argues why.

        **It ships OFF** -- `PERCEPTION_OBJECT_BEARING_PERSONS`, default false,
        read into `perception_views.OBJECT_BEARING_PERSONS` from the BRAIN's
        environment (`~/.config/hexapod/brain.env`, not `perception.env`). Off,
        this route serves task 34's document unchanged, `kind` included, so the
        robot's `[LOOK:ryan]` still falls through to the wide-attention selector
        that holds his face today. Flipping it trades that closed-loop tracker
        for one open-loop 3 s yaw until the Pi arms the selector on a
        `kind: "person"` answer instead (Pi-side item 14). The constant carries
        the evidence.
        """
        api.authorize(request)
        ref = request.query_params.get("ref")
        if not (ref or "").strip():
            # Not counted as a pull: a request with no `ref` is not the robot
            # asking about an object, and `_try_object_look` never sends one.
            raise ConsoleError(400, "missing ?ref=<object>", None)
        answer = await asyncio.to_thread(perception_views.object_bearing, api.store, ref)
        api.pulls.record(OBJECT_BEARING, found=bool(answer.get("found")), ref=ref)
        return answer

    @router.get("/perception/attention/refresh_target",
                summary="the idle worldview glance (task 34 Part A)")
    async def perception_refresh_target(request: Request) -> dict[str, Any]:
        """`?long=<0|1>` -> what to glance at to keep the world model fresh.

        `long=1` is the robot's IDLE-LONG: it drops the 60 deg fast-return
        envelope and widens the `yaw_deg` clamp to the explore fan's 120 deg
        (`debug_http.py:470-478`). The Pi **omits the parameter entirely** when
        it is not long -- `params=({"long": "1"} if long_ else None)`,
        `audio_coordinator.py:628` -- so absent must mean short, and it does.

        Anything the old service accepted is accepted: `1`, `true`, `yes`,
        case-insensitively (`debug_http.py:469`). This route does **not** use
        `_flag`, which is this API's strict two-value parser and would answer
        422 to `?long=yes`.

        Always `found: true` -- there is an explore sector to fall back on when
        nothing is overdue, so the document has no empty answer.
        """
        api.authorize(request)
        raw = (request.query_params.get("long") or "0").strip().lower()
        answer = await asyncio.to_thread(
            perception_views.refresh_target, api.store, long_=raw in ("1", "true", "yes"))
        # `found` is always true here, so `mode` is what distinguishes an idle
        # glance that had something overdue from one that swept a cold sector.
        api.pulls.record(REFRESH_TARGET, found=bool(answer.get("found")),
                         ref=answer.get("ref"), mode=answer.get("mode"))
        return answer

    # ------------------------------------------------------------ the stream

    @router.get("/events", summary="the SSE stream: replay, live, heartbeat")
    async def events(request: Request) -> StreamingResponse:
        """One SSE stream, SCOPED BY SESSION on this side of the wire.

        **TASK 191 STEP 0, AND IT IS A PRIVACY FIX AND NOT A FEATURE.** Before
        it, `store_tap` published the newest `turns` row whole -- its
        `session_id` and its `text` -- and this route handed every event to
        every authorised client, which dropped the ones it did not want in
        JavaScript (`console/index.html`'s `keeps()`). A console scoped to the
        inner life therefore RECEIVED Ryan's conversation text; 188 scoped the
        browser and not the server.

        `?session=` is `/api/turns`'s vocabulary in the plural
        (`_session_scopes`): absent is his conversation, `inner_life` is the
        mind's proposer session, `all` is every session and has to be asked
        for. An event that belongs to no session -- `job`, `knob`, `health`,
        `integration`, and `hello`/`heartbeat`, which are the stream itself --
        reaches every subscriber whatever its scope, because it is about the
        brain and not about a conversation.
        """
        api.authorize(request)
        last = parse_last_event_id(
            request.headers.get("last-event-id") or request.query_params.get("last_event_id")
        )
        stream = sse_stream(
            api.bus,
            last_event_id=last,
            heartbeat_s=api.heartbeat_s,
            is_disconnected=request.is_disconnected,
            sessions=_session_scopes(
                request.query_params, api.session_id, api.proposer_session),
        )
        return StreamingResponse(
            stream,
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache, no-transform",
                "Connection": "keep-alive",
                # nginx and any other buffering proxy in front of the brain.
                "X-Accel-Buffering": "no",
            },
        )

    return router


# ------------------------------------------------------------------ helpers


def _perception_unavailable(what: str, detail: dict[str, Any] | None) -> ConsoleError:
    """The one "unavailable" shape every perception route answers with.

    503, because it is a dependency that is not there rather than a request
    that is wrong, and `detail.phase` says when it will be: `perception/` holds
    one empty `__init__.py` and `REWRITE-PLAN.md` puts the perception stack in
    Phase 4. A console view reads `error.detail.available` and shows "not yet".
    """
    return ConsoleError(
        503,
        f"perception is not running: {what} is Phase 4",
        {"available": False, "phase": 4, "what": what, **(detail or {})},
    )


def _wipe_plan(store: Any, mint_dir: Any) -> dict[str, Any]:
    """`danger.plan` on one of the store's read connections (brief 491)."""
    from . import danger

    with store.reading() as conn:
        return danger.plan(conn, mint_dir)


def _runs_in_flight(store: Any, window_s: int,
                    session_id: str | None = None) -> list[str]:
    """Run ids whose LATEST state in the window is not terminal.

    `runs` holds one row per state transition, so a finished run leaves PENDING
    and STREAMING rows behind for ever; only the latest row per run says where
    it is (CLAUDE.md, the quiet gate's first clause, task 71).

    **`session_id` NARROWS IT TO ONE CONVERSATION, and `None` keeps every one**
    (task 220). The console's own question is "is anything running on this
    robot", which is every session; the social scene's is "is the conversation
    I model in flight", which is `reachy` alone. Until this parameter existed
    the scene counted the inner life's own hidden pass on `reachy-iv` as a run
    in its conversation, so each pass drove `conversation.ended` false and the
    pass finishing drove it true again -- a false-to-true edge the faculty arms
    the NEXT pass on, which is the self-feed gx10-1 measured three deep on
    2026-10-17, reached through this clause as well as through the quiet one.
    The inner clause is the subquery's: it is bounded per `run_id`, so the
    narrowing goes in the OUTER where and a run whose states span the bound
    still resolves to its true latest state.
    """
    cutoff = time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(time.time() - window_s))
    sql = ("SELECT run_id, state FROM runs r WHERE ts >= ? AND id = "
           "(SELECT MAX(id) FROM runs WHERE run_id = r.run_id)")
    params: list[Any] = [cutoff]
    if session_id is not None:
        sql += " AND r.session_id = ?"
        params.append(session_id)
    rows = store.read_sql(sql, params)
    terminal = {"final", "silent", "aborted", "error"}
    return [str(r[0]) for r in rows if str(r[1]).lower() not in terminal]


def _launch_detached(argv: list[str]) -> tuple[int, str]:
    """Run `systemd-run ...` and return its exit code and output.

    `systemd-run` itself returns as soon as the transient unit is started; the
    wipe then runs in that unit's own cgroup, outside this process's.
    """
    import subprocess

    done = subprocess.run(argv, capture_output=True, text=True, check=False, timeout=30)
    return done.returncode, (done.stdout + done.stderr).strip()[:2000]


def _substitutions(raw: Any) -> list[list[str]]:
    """"validated as a list of `[pattern, replacement]`" -- and nothing else."""
    if not isinstance(raw, list):
        raise ConsoleError(422, "substitutions must be a list", {"got": type(raw).__name__})
    out: list[list[str]] = []
    for index, raw_entry in enumerate(raw):
        entry = ([raw_entry["from"], raw_entry["to"]]
                 if isinstance(raw_entry, dict)
                 and "from" in raw_entry and "to" in raw_entry
                 else raw_entry)
        if (
            not isinstance(entry, (list, tuple))
            or len(entry) != 2
            or not all(isinstance(part, str) and part for part in entry[:1])
            or not isinstance(entry[1], str)
        ):
            raise ConsoleError(
                422,
                f"substitution {index} is not a [pattern, replacement] pair",
                {"index": index, "entry": entry},
            )
        out.append([str(entry[0]), str(entry[1])])
    return out


#: BRIEF 536: the `state` row the three filler-sound knobs are converged from
#: (`brain/body/server.py:ConvergeState.sfx_levels_frame`).
SFX_LEVELS_STATE_KEY = "sfx_levels"


async def _sfx_level_write(
    api: ConsoleAPI, request: Request, name: str, row: dict[str, Any], body: dict[str, Any]
) -> Any:
    """BRIEF 536 (decision 199): one filler-sound knob, validated, stored, sent.

    REFUSED AS 400 outside the row's bounds (0-4) or not a number: a new input
    type at the API boundary (CLAUDE.md), and nothing is stored or sent. Then
    the `volume` route's order and for its reason: the `state.sfx_levels` row
    first (a body reconnecting a millisecond later converges to it), the knob
    mirror, then ONE `sfx_levels` frame carrying all three as stored. Whether
    the body took it is the body's to say: its next `status` carries the
    levels it holds, and with a body that predates the frame the answer says
    "not applied" now rather than leave a stored number to read as the robot's.
    """
    from ..body import v2 as v2mod

    try:
        value = knobmod.validate(name, row, body["value"])
    except ConsoleError as exc:
        raise ConsoleError(400, exc.message, exc.detail) from None
    field = knobmod.SFX_LEVEL_KNOBS[name]
    held_row = await asyncio.to_thread(api.store.get, "state", SFX_LEVELS_STATE_KEY)
    held = held_row.get("json") if held_row else None
    levels = {f: v2mod.DEFAULT_SFX_LEVEL for f in v2mod.SFX_LEVEL_FIELDS}
    if isinstance(held, dict):
        for f in v2mod.SFX_LEVEL_FIELDS:
            got = held.get(f)
            if (isinstance(got, (int, float)) and not isinstance(got, bool)
                    and v2mod.SFX_LEVEL_MIN <= got <= v2mod.SFX_LEVEL_MAX):
                levels[f] = float(got)
    levels[field] = float(value)
    frame = v2mod.build_sfx_levels(*(levels[f] for f in v2mod.SFX_LEVEL_FIELDS))
    api.store.set("state", SFX_LEVELS_STATE_KEY, {"json": levels}, writer=WRITER)
    with contextlib.suppress(Exception):
        api.store.set("knobs", name, {"value": float(value)}, writer=WRITER)
    clients = api.broadcast(frame, body.get("session"))
    report = knobmod.body_levels(api.brain)
    if report is not None and report.get("levels") is None and report.get("why") != "no_status":
        note = knobmod.not_applied_note(report)
        applied_now = False
    else:
        note = (f"stored as knobs.{name} and state.sfx_levels and sent as the body v2 "
                f"`sfx_levels` frame to {clients} bod{'y' if clients == 1 else 'ies'}; "
                "the knob shows the level the body reports holding on its next status")
        applied_now = None
    api.ledger(request, "knob_write", {"name": name, "value": float(value),
                                       "previous": row.get("value"), "levels": levels,
                                       "clients": clients, "applied": applied_now})
    return JSONResponse({
        "name": name,
        "value": float(value),
        "previous": row.get("value"),
        **knobmod.row_bounds(row),
        "restart_required": False,
        "applied": applied_now,
        "error": None,
        "frame": frame,
        "clients": clients,
        "body": report,
        "note": note,
    }, status_code=200)


async def _antennas_write(
    api: ConsoleAPI, request: Request, name: str, row: dict[str, Any], body: dict[str, Any]
) -> Any:
    """BRIEF 894: `body.antennas_present`, validated, stored, sent.

    `_sfx_level_write`'s order: the `state.antennas_present` row first (a
    body reconnecting converges to it), the knob mirror, then ONE `antennas`
    frame to every connected body. A non-bool is refused as 400.
    """
    from ..body import v2 as v2mod

    try:
        value = knobmod.validate(name, row, body["value"])
    except ConsoleError as exc:
        raise ConsoleError(400, exc.message, exc.detail) from None
    if not isinstance(value, bool):
        raise ConsoleError(400, f"{name} is true or false", {"name": name})
    frame = v2mod.build_antennas(value)
    api.store.set("state", knobmod.ANTENNAS_STATE_KEY, {"json": value}, writer=WRITER)
    with contextlib.suppress(Exception):
        api.store.set("knobs", name, {"value": value}, writer=WRITER)
    clients = api.broadcast(frame, body.get("session"))
    note = (f"stored as knobs.{name} and state.{knobmod.ANTENNAS_STATE_KEY} and sent "
            f"as the body v2 `antennas` frame to {clients} "
            f"bod{'y' if clients == 1 else 'ies'}; re-sent at every connect")
    api.ledger(request, "knob_write", {"name": name, "value": value,
                                       "previous": row.get("value"), "clients": clients})
    return JSONResponse({
        "name": name,
        "value": value,
        "previous": row.get("value"),
        "restart_required": False,
        "applied": None,
        "error": None,
        "frame": frame,
        "clients": clients,
        "note": note,
    }, status_code=200)


async def _robot_action(
    api: ConsoleAPI, request: Request, action: str, body: dict[str, Any]
) -> Any:
    from ..body import mute as mutemod

    if action == "app_restart":
        # TASK 116, RYAN-DECISIONS 23: "Restart the robot app". The daemon's
        # two-call way back (`danger.restart_app`), and refused while a run is
        # in flight: a restart with a run in flight leaves the shell holding a
        # reply it can never finish (CLAUDE.md, task 39 F.1). The in-flight
        # read is the LATEST state per run_id in the window, never a count of
        # PENDING rows, which every finished run leaves behind (task 71).
        from . import danger

        if body.get("force") is not True:
            live = await asyncio.to_thread(_runs_in_flight, api.store, 900)
            if live:
                raise ConsoleError(409, "a run is in flight; wait, or send force",
                                   {"runs": live[:10], "force_with": {"force": True}})
        app = str(body.get("app") or danger.DEFAULT_APP)
        if not re.fullmatch(r"[a-z][a-z0-9_-]{0,31}", app):
            raise ConsoleError(422, "app must be a short app name", {"app": app[:40]})
        # TASK 124: ONE at a time. Two interleaved stop/start sequences against
        # the daemon are how its field wedges at "stopping" (CLAUDE.md, task 111).
        if api.app_restart_lock.locked():
            raise ConsoleError(409, "an app restart is already in progress", None)
        async with api.app_restart_lock:
            result = await asyncio.to_thread(danger.restart_app, app=app, call=api.pi_call,
                                             sleep=api.pi_sleep)
        api.ledger(request, "app_restart", {"app": app, "ok": result["ok"],
                                            "steps": len(result["steps"]),
                                            "why": result.get("why")})
        if not result["ok"]:
            raise ConsoleError(502, result.get("why") or "the app restart failed", result)
        return result

    if action in ("mute", "unmute"):
        # TASK 39 PART E: ONE MUTE, AND THIS IS NO LONGER ITS ONLY ASKER.
        # Ryan's decision of 2026-09-15 05:57Z gives the robot's double tap the
        # same switch ("the mute action can trigger the console's mute it does
        # not need a separate mute mechanism"), so the four statements that
        # used to live here -- the `state.mute` row, the `knobs` mirror, the
        # broadcast and the ledger line -- moved to `brain/body/mute.py` whole.
        # Two callers repeating four statements is three chances to write one
        # and not the others, and the failure would be silent in the worst way:
        # the robot goes quiet and the console's button still reads "unmuted".
        # `tests/rules/test_one_mute.py` asserts there is exactly one writer.
        return mutemod.MuteSwitch(
            api.store,
            broadcast=api.broadcast,
            writer=WRITER,
            ledger=lambda act, payload: api.ledger(request, "robot_action", payload),
        ).set(action == "mute", source=mutemod.SOURCE_CONSOLE,
              session=body.get("session"))

    if action in ("beeps", "unbeep"):
        # TASK 44: THE FILLER, REACHABLE. Mirrors `mute`/`unmute` above in
        # shape and in what the answer MEANS -- the store row is written
        # first, the frame goes out second, and `clients` is the console
        # broadcast's own count -- so "the robot heard it" is the same claim
        # from either switch.
        #
        # THE ORDER IS `MuteSwitch.set`'s AND FOR ITS REASON: a body that
        # reconnects a millisecond later converges (2.1 step 5) to the row, so
        # a frame sent before the row is written would be undone by the next
        # reconnect with nothing to see. The knob mirror sits between them and
        # is suppressed: `knobs.robot.beeps` is the console's view of the
        # state and not the state, and it is outside `APPLIERS`
        # (`console/knobs.py:277-286`) because the ROUTE sends the frame.
        #
        # Not a `MuteSwitch`-style module: that module exists because the mute
        # has TWO askers (the button and the robot's double tap) and four
        # statements that must happen together. This has one asker, and a
        # second one would be the moment to lift it out.
        from ..body import frames as body_frames

        enabled = action == "beeps"
        api.store.set("state", "beeps", {"json": enabled}, writer=WRITER)
        with contextlib.suppress(Exception):
            api.store.set(
                "knobs", "robot.beeps", {"value": 1 if enabled else 0}, writer=WRITER
            )
        frame = body_frames.beeps(enabled)
        clients = api.broadcast(frame, body.get("session"))
        api.ledger(
            request,
            "robot_action",
            {"action": action, "enabled": enabled, "clients": clients},
        )
        log.info("beeps: %s by console (%d client%s took the frame)",
                 "on" if enabled else "off", clients, "" if clients == 1 else "s")
        return {
            "action": action,
            "enabled": enabled,
            "frame": frame,
            "clients": clients,
            "note": (
                "stored as state.beeps and knobs.robot.beeps and sent as the "
                "body `beeps` frame (contract 4.8). The body applies it live "
                "to the thinking-filler and converges to the stored row on "
                "every reconnect; `clients` is how many bodies took this frame"
            ),
        }

    if action == "volume":
        # TASK 39 PART D.9: THIS ROUTE NOW SENDS A FRAME. Ryan, 2026-09-15:
        # "the console doesn't change the volume of the robot." Until this part
        # it could not: the route validated a level and stored it, body protocol
        # v1 declared no `volume` frame and v2 (frozen from v1) kept it that way,
        # so nothing read the knob. v2 4.14 is the frame, added with its schema,
        # its CHANGE-LOG line and its two-sided conformance test, and the body
        # applies it as a software gain in the output callback -- which is the
        # only level control this robot has that is not decorative
        # (`docs/rules/body-audio.md`: the USB card's ALSA mixer is, and the
        # daemon's PipeWire volume acts on an empty graph).
        #
        # THE ORDER IS `MuteSwitch.set`'s AND FOR ITS REASON: the `state` row is
        # written BEFORE the frame goes out, so a body that reconnects a
        # millisecond later converges (2.1 step 5) to the new level and not the
        # old one. The knob mirror sits between them and is suppressed, because
        # it is the console's view and not the state.
        from ..body import v2 as v2mod

        if "level" not in body:
            raise ConsoleError(422, 'volume takes {"level": 0..100}', {"action": action})
        row = await asyncio.to_thread(api.store.get, "knobs", "robot.volume") or {
            "type": "int", "min": 0, "max": 100, "key": "robot.volume"
        }
        level = knobmod.validate("robot.volume", row, body["level"])
        api.store.set("state", "volume", {"json": level}, writer=WRITER)
        with contextlib.suppress(Exception):
            api.store.set("knobs", "robot.volume", {"value": level}, writer=WRITER)
        frame = v2mod.build_volume(level)
        clients = api.broadcast(frame, body.get("session"))
        api.ledger(
            request,
            "robot_action",
            {"action": action, "level": level, "clients": clients},
        )
        return {
            "action": action,
            "level": level,
            "frame": frame,
            "clients": clients,
            "note": (
                "stored as knobs.robot.volume and state.volume and sent as the "
                "body v2 `volume` frame; the body applies it as a software gain "
                "in its output callback, so it takes effect on the next device "
                "block rather than after the audio already buffered"
            ),
        }

    if action == "beep":
        # TASK 39 PART F.2: THE SPEAKER PATH, TESTABLE WITH NO REPLY AT ALL.
        #
        # The shape is `volume`'s deliberately -- validate, build with the v2
        # emitter, broadcast, ledger, and answer with the frame and the client
        # count -- with ONE difference, which is that nothing is stored. A beep
        # is an event and not a setting: there is no state for a reconnecting
        # body to converge to (contract 2.1), and writing one would mean a
        # robot that beeps every time it reconnects.
        #
        # There is no `beeps_enabled` check here, and that is the contract, not
        # an omission: 4.7 puts the gate ON THE BODY, at the play site, for the
        # reason `_on_sfx` quotes -- "a body that reconnected to a brain that
        # forgot still cannot make a noise it was told not to". A brain-side
        # copy of the predicate would be a second opinion about a fact the body
        # owns, and the first time the two disagreed the console would report a
        # sound that nothing made. With beeps off the body counts the frame
        # under `sfx.dropped_beeps_off` instead of `sfx.played`, which is
        # exactly the diagnosis this route exists to give.
        from ..body import v2 as v2mod

        bank = str(body.get("bank") or v2mod.SFX_BANKS[0])
        if bank not in v2mod.SFX_BANKS:
            raise ConsoleError(
                422,
                f"{bank!r} is not a bank the body renders",
                {"banks": list(v2mod.SFX_BANKS)},
            )
        stop = bool(body.get("stop", False))
        if stop and bank not in v2mod.SFX_LOOP_BANKS:
            raise ConsoleError(
                422,
                f"{bank!r} is a one-shot clip; only a loop bank can be stopped",
                {"loop_banks": list(v2mod.SFX_LOOP_BANKS)},
            )
        frame = v2mod.build_sfx(bank, stop=stop)
        clients = api.broadcast(frame, body.get("session"))
        api.ledger(
            request,
            "robot_action",
            {"action": action, "bank": bank, "stop": stop, "clients": clients},
        )
        return {
            "action": action,
            "bank": bank,
            "stop": stop,
            "frame": frame,
            "clients": clients,
            "note": (
                "sent as the body v2 `sfx` frame and not stored -- a beep is an "
                "event, not a setting a reconnecting body converges to. The body "
                "gates it on its own `beeps` flag (contract 4.7), so read "
                "`sfx.played` on the body's status to confirm it sounded, and "
                "`sfx.dropped_beeps_off` / `sfx.dropped_unknown_bank` if it did not"
            ),
        }

    if action == "deploy":
        # **THE `use:` LINE BELOW NAMES THE WRONG TARGET (2026-09-24).**
        # `make robot-deploy` deploys RRRobot's app, not the body:
        # `body/deploy/robot_deploy.py` line 1, wheel glob `rrrobot-*.whl` at
        # :144, with its own side effects (EOU model upload, motor PID patch,
        # CAP_SYS_NICE, camera override, Coral runtime, daemon restart, a
        # version bump). `make robot-build-wheel` is wrong the same way -- its
        # comment says "the Pi wheel" and its target builds RRRobot's wheel
        # from `~/Repos/RRRobot/robot` (`robot_deploy.py:166-188`).
        # The body's route, the one every body version has taken (results
        # 37/38/39) and the one CLAUDE.md was corrected to on 2026-09-24
        # (`CLAUDE.md:1085-1104`): `uv build body --wheel -o body/env/wheels`,
        # the wheel copied to the Pi, `/venvs/apps_venv/bin/pip install
        # --force-reinstall --no-deps body-<ver>-py3-none-any.whl` (`--no-deps`
        # is load-bearing on a 91 % full disk), the app stopped and started by
        # the daemon's two-call way back, `pip show body` as the check.
        raise ConsoleError(
            501,
            "deploy is not driven from the console on this box",
            {
                "why": (
                    "the robot deploy is a build-and-install over ssh against "
                    "the Pi, minutes long and interactive"
                ),
                # CORRECTED 2026-09-24. This said `make robot-deploy`, which
                # deploys RRROBOT's app, not the body package -- with its own
                # side effects (EOU model upload, motor PID patch,
                # CAP_SYS_NICE, camera override, Coral runtime, daemon
                # restart, a version bump). `make robot-build-wheel` is wrong
                # the same way: it builds RRRobot's wheel from
                # ~/Repos/RRRobot/robot. An operator following this payload
                # would have put the wrong app on the robot, which is why this
                # is corrected as a hazard and not left as prose. The route is
                # CLAUDE.md's, and results 40:1607-1614 had recorded the
                # Makefile's comments as misleading before it reached there.
                "use": (
                    "uv build body --wheel -o body/env/wheels, copy the wheel "
                    "to the Pi, /venvs/apps_venv/bin/pip install "
                    "--force-reinstall --no-deps body-<ver>-py3-none-any.whl "
                    "(--no-deps is load-bearing on a full SD card), then the "
                    "daemon's two-call way back: stop-current-app, poll "
                    "current-app-status until it is stopped, start-app/body, "
                    "confirm running, then pip show body and the camera's 200"
                ),
            },
        )

    # start / stop / restart: systemd, on the box's own user manager.
    alias = str(body.get("unit") or "").strip()
    if not alias:
        raise ConsoleError(
            422,
            f'{action} takes {{"unit": "..."}}',
            {"units": sorted(set(UNIT_ALIASES))},
        )
    unit = UNIT_ALIASES.get(alias) or (alias if alias.endswith(".service") else None)
    if unit not in set(UNIT_ALIASES.values()):
        raise ConsoleError(
            422, f"{alias!r} is not one of this box's units", {"units": sorted(set(UNIT_ALIASES))}
        )
    if unit == SELF_UNIT and action in ("stop", "restart"):
        raise ConsoleError(
            409,
            f"the console is served by {SELF_UNIT}; {action} it from a shell, not from itself",
            {"unit": unit, "action": action},
        )
    started = time.perf_counter()
    # TASK 124: `--no-block`. The action went through the status reads' 2 s
    # timeout, so a perception restart that took longer answered 502 (rc 124)
    # while systemd carried on. The job is queued; the unit's state is read
    # below and on the next poll, and the answer says queued, never done.
    rc, out, err = await api.systemctl([action, "--no-block", unit])
    ms = round((time.perf_counter() - started) * 1000, 1)
    api.ledger(
        request,
        "unit_action",
        {"action": action, "unit": unit, "rc": rc, "ms": ms, "stderr": err.strip()[:500]},
    )
    state: dict[str, Any] | None = None
    with contextlib.suppress(Exception):
        units = await api.monitor.units_health(force=True)
        state = next((u for u in units if u["unit"] == unit), None)
    payload = {
        "action": action,
        "unit": unit,
        "queued": rc == 0,
        "rc": rc,
        "ms": ms,
        "stdout": out.strip()[:2000],
        "stderr": err.strip()[:2000],
        "state": state,
    }
    if rc != 0:
        raise ConsoleError(502, f"systemctl --user {action} {unit} exited {rc}", payload)
    return payload


__all__ = [
    "DEFAULT_LIMIT",
    "LEDGER_SOURCE",
    "MAX_LIMIT",
    "READABLE_TABLES",
    "ROBOT_ACTIONS",
    "UNIT_ALIASES",
    "WRITER",
    "ConsoleAPI",
    "build_router",
]
