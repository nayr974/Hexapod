"""The scene gist on Tier B, from the decoded frame already in memory.
Task 31 Part D.

WHAT THE BRIEF ASKS, AND THE ONE THING IN IT THAT IS NOT TRUE OF THIS REPO.
`docs/tasks/31-head-perception-slice-1.md`, Part D: "Scene gist on Tier B from
the decoded frame in memory (the brain's existing gist call, fed a frame instead
of a JPEG fetched over HTTP), at the cadence the rules file gives".

**There is no gist call in this brain.** `grep -w gist` over `brain/`, `mind/`
and `perception/` finds the word only in prose: `REWRITE-PLAN.md:938` ("Scene
gist and enrichment on Tier B, as today, but from the decoded frame in memory
rather than a JPEG fetched over HTTP" -- the plan item this file implements),
the scheduler's hold (`scheduler.py:138`, `171`: "the scene gist when perception
exists", "Registering a name that is not a job is not an error"), and
`brain/src/brain/tools/camera.py`'s own docstring explaining which tier the plan
gives the gist to. What exists is the **`camera` tool**: one frame fetched over
HTTP, downscaled to 640 px, described by Tier B, the description returned to the
model. That is the call the brief means and it is the call reproduced here,
field for field, with three differences, each of which is a decision:

1. **The frame is the tick's, not a fetch.** That is the whole point of Part D
   and the number it is measured on.
2. **Priority is 1, not 0.** `camera.py` sends `priority=0` with the comment
   "The turn that called this is already waiting on it": a person is waiting
   through a camera call. Nobody waits on a gist. `REWRITE-PLAN.md` 6.1 and
   `brain/src/brain/scheduler/hold.py` put "the appraiser, gist and enrichment"
   on the ambient side of the hold, and `gateway.AMBIENT_PRIORITY` is 1. A gist
   at priority 0 would be an ambient job impersonating a turn -- it would not be
   held while the brain streams, and task 14 Part F.6 measured what a priority-1
   call already costs an interactive TTFT. So: 1.
3. **It returns prose, not `one_liner` / `scene_words` / `notable_objects`.**
   Rules 9's "Gist fold" row folds three structured fields into the render.
   `camera.py`'s describe call returns two or three plain sentences and there is
   no JSON schema behind it. Inventing the three fields would be inventing a
   gist engine the brief did not ask for, so the prose is carried as one field,
   `text`, and the structured fold is named in the results as not done.

THE CADENCE IS THE RULES FILE'S, QUOTED. `docs/rules/perception.md` section 9,
"Rendering as a pure function; gist folded at publish", the "Gist fold" row --
the cadence is in that row's own reason column:

    "The gist engine runs every 60s when the room is active"

and the staleness rule is in the row itself: the fold is "withheld when
`last_good.ts` older than `180 s`" (`room_renderer.py:232-238`, `250-270`,
`345-397`, `482-513`, `597-610`), which caveat 14 names as
`SCENE_GIST_MAX_AGE_S 180`. Both are carried below. "When the room is active"
is carried as an option and is **off by default** for the same reason the
object detector's person gate is; see `ACTIVE_ONLY`.

IT DOES NOT RUN IN THE TICK, AND THAT IS NOT AN OPTIMISATION.
A Tier B describe call is seconds. The tick's budget is 97 ms. RRRobot ran the
gist in a worker off a single-slot `FrameSlot` (rules 10, "Decode": "published
to a single-slot `FrameSlot` for the object, pose, depth and enrichment
workers") and so does this: the stage hands a **reference** to the host BGR
array the face detector already built and returns. The tick pays the hand-off
and nothing else; the JPEG encode and the HTTP call are the worker's. **Both
costs are measured separately in the results and neither is folded into the
other** -- the tick's `gist` stage row is one window, the worker's own
`encode_ms` / `call_ms` are another, and they are not the same number.

WHY A REFERENCE IS SAFE. `faces_stage.as_bgr` allocates a NEW host array per
fresh tick (`_rgb_to_bgr`, or `cv2.imdecode`'s own buffer), and `FaceStage`
rebinds `_frame` rather than writing into it, so the worker's reference keeps
the frame it was given alive and unmodified for as long as it needs it. If that
ever becomes a copy-in-place, this is the line that breaks and the test
`test_the_worker_sees_the_frame_it_was_given` is what catches it.

NO NEW DEPENDENCY. `http.client` and `json` from the standard library, and
`cv2` for the resize and the encode -- which the deployed unit already supplies
in its overlay and which `detect_faces.preprocess` already requires. A box
without cv2 falls back to Pillow (`brain/pyproject.toml` carries it) and, with
neither, the stage records the reason and does nothing.

TASK 36 PART B: THE GIST YIELDS TO SPEECH, AND EVERY SLOT LEAVES A ROW.

Results 33 A.3.6 measured what this file costs the robot's mouth. Nine runs on
`bench19-speak`, `remote-idle`: the first byte is untouched (first chunk p50
586.4 ms against the 579 ms pre-gist baseline), but the stream **crosses below
real time** when a gist call sits six seconds or more inside it -- RTF p50
**0.9625** with an overlap >= 6 s against **1.2383** without, on the eight clean
runs. Below 1.0 the robot cannot keep its own mouth fed. The cause is not this
file's cost on gx10-1: the gist's Tier B (`192.168.200.2:8004`) and the TTS
engine (`192.168.200.2:8013`) are **the same box**, and for the 3.9 s p50 (8.2 s
max) of a call the TTS is sharing gx10-2 with it.

So the cadence slot now **yields**: no call starts while a run is speaking or
queued (`SpeechProbe`). A call already in flight is NOT cancelled -- the cost of
a yield is at most one call, which is the call that was already running when the
person started talking.

And results 33 A.3.5 found the other half: 869 calls in a day, zero failures,
median cadence 60.1 s -- **and not one ledger row**. All of that had to be
recovered by parsing `perception.log`, which rotates. Every slot now writes one
`ledger` row, `gist_call` or `gist_skipped`, so the cadence, its cost and its
yields are readable from the store.

WHAT IS NOT ON THAT ROW, AND WHY: `text`. See `_call_row`.
"""

from __future__ import annotations

import base64
import json
import logging
import os
import threading
import time
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from .ingest_head import FrameSlot, _iso, _split_url, utcnow

log = logging.getLogger(__name__)

#: rules 9, "Gist fold", reason column: "The gist engine runs every 60s when
#: the room is active". CARRY.
GIST_EVERY_S = 60.0

#: rules 9, same row: the fold is "withheld when `last_good.ts` older than
#: `180 s`"; caveat 14: `SCENE_GIST_MAX_AGE_S 180`. CARRY.
GIST_MAX_AGE_S = 180.0

#: rules 9, same reason: "when the room is active". Carried as a knob and OFF
#: by default this slice -- a gist of an empty room is exactly what tells the
#: model the room is empty, and Part D's measurement must not depend on
#: somebody standing in the frame. `GistStage(active_only=True)` carries it.
ACTIVE_ONLY = False

#: `brain/src/brain/tools/config.py`: `DEFAULT_CAMERA_MAX_PX` 640,
#: `DEFAULT_CAMERA_JPEG_QUALITY` 85, `DEFAULT_CAMERA_MAX_TOKENS` 220,
#: `DEFAULT_CAMERA_DEADLINE_S` 25.0. The same four values, so this is the same
#: call with a different frame source.
MAX_PX = 640
JPEG_QUALITY = 85
MAX_TOKENS = 220
DEADLINE_S = 25.0

#: `gateway.AMBIENT_PRIORITY`. See the module docstring, difference 2.
PRIORITY = 1

# ------------------------------------------- TASK 36 PART B.1: the yield

#: `docs/contracts/store.md`, `runs`: "the 6.1 machine". The two non-terminal
#: states are the whole of "speaking or queued"; the other four close a run.
#: Named as ONE constant each because the writer and the reader must not be two
#: strings (CLAUDE.md, "a reader and a writer share the key as one constant").
RUN_QUEUED = "PENDING"
RUN_STREAMING_STATE = "STREAMING"
RUN_LIVE = frozenset({RUN_QUEUED, RUN_STREAMING_STATE})
RUN_TERMINAL = frozenset({"FINAL", "SILENT", "ABORTED", "ERROR"})

#: WHY A LOOKBACK AT ALL, AND WHY THIS NUMBER. `runs` is **append-only, one row
#: per state transition** (`schema.sql:74`), so "the state of a run" is the
#: state on its NEWEST row and never a row selected by state. The probe reads a
#: window of rows, keeps the newest row per `run_id`, and asks about that.
#: 900 s is `bench/19/partB/speak_trace.py`'s
#: `DEFAULT_CONTAMINATION_LOOKBACK_S`, chosen there for the same question with
#: the same reasoning -- "above the longest turn this store has ever held
#: (753.6 s)". The two numbers are deliberately the same: the instrument's
#: "was a turn live inside this window" and the gist's "is a turn live now" are
#: one question asked at two times, and they must not disagree.
RUN_LOOKBACK_S = 900.0

#: How many `runs` rows the probe reads. Ordered `id desc`, so a truncation can
#: only drop OLD rows -- every run whose newest row is inside the window is
#: still in the result, which is the only thing the probe reads. A busy hour is
#: about 3 rows per turn and a turn every twenty seconds; 400 is an hour of that.
RUN_ROWS_LIMIT = 400

#: THE AUDIO TAIL AFTER THE RUN ENDS, AND IT IS NOT SECONDS. A run reaches
#: FINAL when *generation* stops; the reply is still being spoken after that.
#: `turns.speech_outcome` is NULL until the gateway sees the end of the audio
#: (migration 0009), so an assistant turn with no outcome is a reply whose audio
#: has not finished -- and the tail is long. Measured on this box, 2026-09-13,
#: 826 traces:
#:
#:     audio end (tts_trace.t0_ts + totals.t_last_sent_ms) minus the run's
#:     terminal `runs.ts`:  p50 9.29 s, p95 30.44 s, max 123.14 s
#:
#: which is why this is 120 s and not the "seconds, not minutes" that
#: `StoreIdleProbe.UNSPOKEN_GRACE_S`'s docstring asserts from task 21. The
#: number is the same 120 s that probe already uses; only the justification is
#: now a measurement. The cost of it being too LONG is bounded and visible: a
#: turn whose outcome never arrives (1516 assistant rows in this store have
#: NULL forever -- `SELECT COUNT(*) FROM turns WHERE role='assistant' AND
#: speech_outcome IS NULL` -> 1516) suppresses at most two 60 s slots, each of
#: which writes its own `gist_skipped` row naming the turn.
UNSPOKEN_GRACE_S = 120.0

#: Assistant turns read per check. The window is `UNSPOKEN_GRACE_S` wide; the
#: busiest minute this store has ever had is nowhere near twenty replies.
TURN_ROWS_LIMIT = 20

#: The skip reasons, one constant each. These are the `reason` on the
#: `gist_skipped` ledger row AND the suffix of the counter on the tick_summary
#: row, so a reader grepping for one finds the other.
REASON_QUEUED = "run_queued"
REASON_STREAMING = "run_streaming"
REASON_UNSPOKEN = "reply_unspoken"
REASON_UNREADABLE = "store_unreadable"
SKIP_REASONS = (REASON_QUEUED, REASON_STREAMING, REASON_UNSPOKEN, REASON_UNREADABLE)

#: The two ledger events. Exported so a test, a console view and a query all
#: spell them the same way.
ROW_CALL = "gist_call"
ROW_SKIPPED = "gist_skipped"

#: `docs/contracts/store.md`: "`writer` is the process or module name". The
#: tick's rows are `perception.tick`, the room's `perception.room`, the object
#: worker's `perception.objects`; the gist is its own worker and its own name.
GIST_WRITER = "perception.gist"

#: The hand-off queue between the gist worker and the tick thread. THE WORKER
#: NEVER TOUCHES THE STORE: `StoreSocketLedger` is one socket with no lock and
#: a strict request/reply pairing, so a second thread writing to it would
#: interleave two JSON lines and hand each caller the other's reply. The worker
#: queues its row and the next tick (125 ms at 8 Hz) appends it, which keeps
#: every store call on the one thread that already makes them. Bounded because
#: a store that is refusing rows must not grow the heap; an overflow drops the
#: OLDEST row and counts it in `rows_lost`.
ROWS_MAX = 64

#: `brain/src/brain/tools/camera.py`, `DESCRIBE_SYSTEM` and `DEFAULT_QUESTION`,
#: verbatim -- this is "the brain's existing gist call", so its prompt is not
#: rewritten here. A different prompt would be a different call and the
#: comparison the brief asks for would not be one.
DESCRIBE_SYSTEM = (
    "You are the robot's eyes. Describe what is in the frame in two or three "
    "plain sentences: the people and what they are doing, the objects, the "
    "setting and the light. Report only what is visible. No preamble, no "
    "speculation, no commentary about the image or the camera."
)
QUESTION = "What is in front of you right now?"


def _env(*names: str, default: str = "") -> str:
    for name in names:
        value = os.environ.get(name)
        if value and value.strip():
            return value.strip()
    return default


class SpeechProbe:
    """"Is a run speaking or queued?", answered from the store's own rows.

    READ ONLY, AND OVER THE SAME SOCKET THE LEDGER ROWS GO OUT ON. It takes a
    `query(table, where=, order=, limit=)` callable, so the socket client, an
    in-process `Store` and a test stub all fit -- the same seam
    `StoreIdleProbe` uses.

    WHAT "SPEAKING OR QUEUED" IS, IN ROWS THAT ACTUALLY EXIST. Three, in the
    order they become true:

      1. **queued** -- a run whose newest `runs` row is `PENDING`. The model
         has not started generating. It is included because the first chunk of
         audio is 586 ms behind it (results 33 A.3.6) and a gist call is 3.9 s
         at p50: a call started at PENDING lands *entirely* inside the reply.
         Yielding only at STREAMING would yield too late to matter.
      2. **generating** -- newest row `STREAMING`. Audio is being produced
         clause by clause; this is the window A.3.6 measured the collapse in.
      3. **still being spoken** -- the run has reached a terminal state but its
         assistant `turns` row still has `speech_outcome` NULL and is younger
         than `UNSPOKEN_GRACE_S`. FINAL is the end of *generation*; the audio
         runs on for a measured p50 of 9.3 s and a p95 of 30.4 s after it.

    THE BUG THIS DOES NOT COPY. `StoreIdleProbe.idle()` asks the same question
    as `query("runs", where={"state": ["PENDING", "STREAMING"]}, order="id
    desc", limit=1)`. `runs` is append-only -- one row per transition -- so that
    query returns the newest PENDING/STREAMING row **ever written**, which on
    this box is `r4e0bc08f7c53` at 2026-09-13T21:40:25.483Z, a run that reached
    FINAL 462 ms later. It has been "not idle" since the first run of its life
    and will be for ever. The state of a run is the state on its newest row.

    NO SESSION IS EXEMPT. The TTS engine is one engine on one box; a bench
    session's reply contends with a gist exactly as the robot's does, and
    results 33 A.3.6 run 8 is what an exemption costs -- a whitelist is how a
    live turn got read as the effect under study. The probe reads every session
    and names the one it found on the row.

    A READ RAISES (`docs/contracts/store.md`, "Shutdown, and what a client may
    assume"; `tick.StoreSocketLedger.query`) and the raise is the answer:
    **unknown is not quiet**. The gist yields, the row says
    `store_unreadable`, and the counter says how often. The direction is chosen
    deliberately: a store that cannot be read is usually a brain that is not
    running, so the yield costs a gist and no speech; the other direction costs
    the robot's mouth, which is the fault this part exists to fix.
    """

    def __init__(self, query: Callable[..., list[dict]], *,
                 now: Callable[[], float] = time.time,
                 lookback_s: float = RUN_LOOKBACK_S,
                 grace_s: float = UNSPOKEN_GRACE_S) -> None:
        self._query = query
        self._now = now
        self.lookback_s = float(lookback_s)
        self.grace_s = float(grace_s)
        self.reads = 0
        self.read_errors = 0

    def busy(self) -> tuple[bool, str, dict[str, Any]]:
        """`(busy, reason, detail)`. `reason` is "" exactly when not busy."""
        self.reads += 1
        now = self._now()
        try:
            rows = self._query("runs",
                               where={"ts": {">=": _iso(now - self.lookback_s)}},
                               order="id desc", limit=RUN_ROWS_LIMIT) or []
        except Exception as exc:  # noqa: BLE001 -- a read raises on purpose
            self.read_errors += 1
            return True, REASON_UNREADABLE, {"table": "runs",
                                             "error": f"{type(exc).__name__}: {exc}"}
        seen: set[Any] = set()
        for row in rows:                      # newest first: the first row per
            run_id = row.get("run_id")        # run_id IS that run's newest row
            if run_id in seen:
                continue
            seen.add(run_id)
            state = row.get("state")
            if state in RUN_LIVE:
                reason = REASON_QUEUED if state == RUN_QUEUED else REASON_STREAMING
                return True, reason, {"run_id": run_id, "state": state,
                                      "session_id": row.get("session_id"),
                                      "ts": row.get("ts")}
        try:
            turns = self._query("turns",
                                where={"role": "assistant",
                                       "ts": {">=": _iso(now - self.grace_s)}},
                                order="id desc", limit=TURN_ROWS_LIMIT) or []
        except Exception as exc:  # noqa: BLE001
            self.read_errors += 1
            return True, REASON_UNREADABLE, {"table": "turns",
                                             "error": f"{type(exc).__name__}: {exc}"}
        for row in turns:
            if row.get("speech_outcome") is None:
                return True, REASON_UNSPOKEN, {"turn_id": row.get("id"),
                                               "run_id": row.get("run_id"),
                                               "session_id": row.get("session_id"),
                                               "ts": row.get("ts")}
        return False, "", {}

    def describe(self) -> dict[str, Any]:
        return {"enabled": True, "lookback_s": self.lookback_s,
                "grace_s": self.grace_s,
                "rule": ("no gist call starts while a run's newest `runs` row is "
                         "PENDING or STREAMING, or an assistant `turns` row has "
                         "no `speech_outcome` and is younger than grace_s; every "
                         "session, no exemption"),
                "reads": self.reads, "read_errors": self.read_errors}


@dataclass
class GistResult:
    """One completed gist. `ts` is wall clock at the frame, not at the reply."""

    ts: str
    text: str
    ok: bool
    tier: str = "b"
    #: When the HTTP call began, as opposed to `ts` (the frame) and the row's
    #: `at` (when it ended). Task 36 Part B.2; see `GistStage._call_row`.
    started_at: str | None = None
    etag: str | None = None
    encode_ms: float = 0.0
    call_ms: float = 0.0
    jpeg_bytes: int = 0
    frame_wh: tuple[int, int] | None = None
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    error: str | None = None

    def as_dict(self) -> dict[str, Any]:
        return {
            "ts": self.ts, "ok": self.ok, "tier": self.tier, "etag": self.etag,
            "started_at": self.started_at,
            "text": self.text, "error": self.error,
            "encode_ms": round(self.encode_ms, 3),
            "call_ms": round(self.call_ms, 3),
            "jpeg_bytes": self.jpeg_bytes,
            "frame": (list(self.frame_wh) if self.frame_wh else None),
            "prompt_tokens": self.prompt_tokens,
            "completion_tokens": self.completion_tokens,
        }


@dataclass
class GistCounters:
    ticks: int = 0
    handoffs: int = 0
    skipped_cadence: int = 0
    skipped_stale: int = 0
    skipped_inflight: int = 0
    skipped_idle: int = 0
    ok: int = 0
    failed: int = 0
    # TASK 36 PART B.3. These are the ones that must reach the minute row:
    # `skipped_cadence` counts every tick inside a 60 s window (about 480 of
    # them) and says nothing, while ONE of these says the gist is yielding
    # constantly. `by_reason` is a dict and therefore deliberately NOT under
    # `describe()["counters"]`, which `tick.stage_counters` takes scalars from;
    # `describe()` flattens it to `skipped_<reason>` keys, pre-seeded at 0 so a
    # reason that has not fired is a zero on the row rather than a missing key.
    skipped_speech: int = 0
    yield_checks: int = 0
    yield_errors: int = 0
    rows_written: int = 0
    rows_lost: int = 0
    by_reason: dict[str, int] = field(
        default_factory=lambda: dict.fromkeys(SKIP_REASONS, 0))
    encode_ms: list[float] = field(default_factory=list)
    call_ms: list[float] = field(default_factory=list)


def downscale_jpeg(bgr, *, max_px: int = MAX_PX, quality: int = JPEG_QUALITY) -> bytes:
    """The same downscale `camera.downscale` does, on a BGR array.

    `camera.py` decodes the fetched JPEG with Pillow, fits the longest edge to
    640 and re-encodes at quality 85. Here the decode has already happened --
    that is the saving -- so this is the fit and the re-encode only.
    """
    try:
        import cv2
    except ImportError:
        return _downscale_jpeg_pillow(bgr, max_px=max_px, quality=quality)
    h, w = bgr.shape[:2]
    longest = max(h, w)
    if longest > max_px:
        scale = max_px / float(longest)
        bgr = cv2.resize(bgr, (max(1, round(w * scale)), max(1, round(h * scale))),
                         interpolation=cv2.INTER_AREA)
    ok, buf = cv2.imencode(".jpg", bgr, [int(cv2.IMWRITE_JPEG_QUALITY), int(quality)])
    if not ok:
        raise RuntimeError("cv2.imencode refused the frame")
    return bytes(buf)


def _downscale_jpeg_pillow(bgr, *, max_px: int, quality: int) -> bytes:
    import io

    from PIL import Image

    image = Image.fromarray(bgr[:, :, ::-1])          # BGR -> RGB
    longest = max(image.width, image.height)
    if longest > max_px:
        scale = max_px / float(longest)
        image = image.resize((max(1, round(image.width * scale)),
                              max(1, round(image.height * scale))), Image.LANCZOS)
    buffer = io.BytesIO()
    image.save(buffer, format="JPEG", quality=quality, optimize=True)
    return buffer.getvalue()


def describe_messages(jpeg: bytes) -> list[dict[str, Any]]:
    """`camera.describe_messages`, verbatim in shape."""
    url = "data:image/jpeg;base64," + base64.b64encode(jpeg).decode("ascii")
    return [
        {"role": "system", "content": DESCRIBE_SYSTEM},
        {"role": "user", "content": [
            {"type": "text", "text": QUESTION},
            {"type": "image_url", "image_url": {"url": url}},
        ]},
    ]


class TierBClient:
    """One `POST /v1/chat/completions`, stdlib only.

    The body is `gateway._body`'s, for a non-streaming completion: `model`,
    `messages`, `priority`, `chat_template_kwargs.enable_thinking`,
    `max_tokens`. Nothing else, because nothing else is sent on that path.
    """

    def __init__(self, url: str = "", key: str = "", model: str = "",
                 *, timeout_s: float = DEADLINE_S) -> None:
        self.url = url or _env("PERCEPTION_GIST_URL", "BRAIN_TIER_B_URL")
        self.key = key or _env("PERCEPTION_GIST_KEY", "BRAIN_TIER_B_KEY")
        self.model = model or _env("PERCEPTION_GIST_MODEL", "BRAIN_TIER_B_MODEL",
                                   default="tier-b")
        self.timeout_s = timeout_s

    def complete(self, messages: list[dict[str, Any]]) -> tuple[str, dict[str, Any]]:
        import http.client

        host, port, _ = _split_url(self.url)
        body = json.dumps({
            "model": self.model,
            "messages": messages,
            "priority": PRIORITY,
            "chat_template_kwargs": {"enable_thinking": False},
            "max_tokens": MAX_TOKENS,
        }).encode("utf-8")
        headers = {"Content-Type": "application/json", "Accept": "application/json"}
        if self.key:
            headers["Authorization"] = f"Bearer {self.key}"
        conn = http.client.HTTPConnection(host, port, timeout=self.timeout_s)
        try:
            conn.request("POST", "/v1/chat/completions", body=body, headers=headers)
            response = conn.getresponse()
            payload = response.read()
            if response.status != 200:
                raise RuntimeError(f"tier b returned HTTP {response.status}: "
                                   f"{payload[:200].decode('utf-8', 'replace')}")
        finally:
            conn.close()
        data = json.loads(payload)
        text = (data["choices"][0]["message"].get("content") or "").strip()
        return text, dict(data.get("usage") or {})

    def describe(self) -> dict[str, Any]:
        return {"url": self.url, "model": self.model, "keyed": bool(self.key),
                "priority": PRIORITY, "max_tokens": MAX_TOKENS,
                "timeout_s": self.timeout_s}


class GistStage:
    """One `Stage`, named `gist`. Hands a frame to a worker every 60 s."""

    name = "gist"

    def __init__(self, faces: Any, *, client: TierBClient | None = None,
                 persons: Any = None, clock: Callable[[], float] = time.monotonic,
                 every_s: float = GIST_EVERY_S, max_age_s: float = GIST_MAX_AGE_S,
                 active_only: bool = ACTIVE_ONLY, start: bool = True,
                 store: Any = None, wall: Callable[[], float] = time.time,
                 speech: Any = None, yield_to_speech: bool = True) -> None:
        self.faces = faces
        self.persons = persons
        self.client = client if client is not None else TierBClient()
        self._clock = clock
        self._wall = wall
        self.every_s = float(every_s)
        self.max_age_s = float(max_age_s)
        self.active_only = active_only
        self.counters = GistCounters()
        self.last: GistResult | None = None          # the last completed call
        self.last_good: GistResult | None = None     # the last SUCCESSFUL one
        self.last_good_at: float | None = None       # monotonic
        self.last_handoff_at: float | None = None
        self.last_skip: dict[str, Any] | None = None  # the last `gist_skipped` row
        # TASK 36 PART B. The store is BOTH legs: `query` for the yield and
        # `append` for the row. A sink with no `query` -- `LogLedger`, the box
        # with no store socket -- gets no probe and never yields, which is the
        # right degradation: a box with no store is a box with no brain on it,
        # and there is nothing there for the gist to take the mouth from. The
        # reason is on `describe()`, never inferred.
        self.store = store
        self._yield_off_why = ""
        if not yield_to_speech:
            self.speech, self._yield_off_why = None, "yield_to_speech=False"
        elif speech is not None:
            self.speech = speech
        else:
            query = getattr(store, "query", None)
            if callable(query):
                self.speech = SpeechProbe(query, now=wall)
            else:
                self.speech = None
                self._yield_off_why = ("the ledger sink has no `query` leg "
                                       "(no store socket)")
        #: The cadence is a DEADLINE, not an interval since the last call, so a
        #: skipped slot advances the grid by exactly one period instead of
        #: deferring it: the gist keeps its 60 s rhythm and the count of skipped
        #: slots is directly comparable with the count of calls. None means the
        #: first slot is due now, which is what `last_handoff_at is None` meant.
        self._next_slot_at: float | None = None
        self._lock = threading.Lock()
        self._pending: tuple[Any, str, str | None] | None = None
        self._in_flight = False
        self._rows: deque[dict[str, Any]] = deque()
        self._rows_lock = threading.Lock()
        self._event = threading.Event()
        self._stopping = False
        self._thread: threading.Thread | None = None
        if start:
            self._thread = threading.Thread(target=self._run, name="perception-gist",
                                            daemon=True)
            self._thread.start()

    # ---- the stage ---------------------------------------------------

    def __call__(self, slot: FrameSlot) -> None:
        """The tick side, and it is deliberately almost nothing."""
        self.counters.ticks += 1
        now = self._clock()
        # The worker's finished rows, appended on the thread that owns the
        # socket. At most one row per 60 s slot, so this is a no-op on 479 of
        # every 480 ticks and it is inside the `gist` stage's own ring window
        # on the 480th, which is where a store write belongs: visible.
        self._drain_rows()
        if self._next_slot_at is not None and now < self._next_slot_at:
            self.counters.skipped_cadence += 1
            return
        last = getattr(self.faces, "last", None)
        frame = getattr(self.faces, "_frame", None)
        if frame is None or not getattr(last, "fresh", False):
            self.counters.skipped_stale += 1
            return
        if self.active_only and not self._room_active():
            self.counters.skipped_idle += 1
            return
        # TASK 36 PART B.1: THE YIELD, LAST OF THE FREE CHECKS AND FIRST OF THE
        # COSTLY ONES. It is here and not at the top because it is the only
        # check that costs a store round trip: at this line the slot is due and
        # the frame is one the worker would actually send, so the probe runs
        # once per slot and not eight times a second.
        if self.speech is not None:
            busy, reason, detail = self._speech_busy()
            if busy:
                self._skip_slot(now, reason, detail)
                return
        with self._lock:
            # `_in_flight` as well as `_pending`: between the worker taking the
            # job and finishing the call, `_pending` is None but a call IS
            # running, and "the cost of a yield is at most one call" is only
            # true if a slot that lands there is skipped rather than queued.
            if self._pending is not None or self._in_flight:
                self.counters.skipped_inflight += 1
                return
            # A REFERENCE, not a copy. See the module docstring.
            self._pending = (frame, utcnow(), getattr(last, "etag", None))
        self.last_handoff_at = now
        self._next_slot_at = now + self.every_s
        self.counters.handoffs += 1
        self._event.set()

    # ---- the yield and the skipped slot --------------------------------

    def _speech_busy(self) -> tuple[bool, str, dict[str, Any]]:
        c = self.counters
        c.yield_checks += 1
        try:
            busy, reason, detail = self.speech.busy()
        except Exception as exc:  # noqa: BLE001 -- a probe never kills a tick
            c.yield_errors += 1
            return True, REASON_UNREADABLE, {"error": f"{type(exc).__name__}: {exc}"}
        if reason == REASON_UNREADABLE:
            c.yield_errors += 1
        return busy, reason, detail

    def _skip_slot(self, now: float, reason: str, detail: dict[str, Any]) -> None:
        """This slot is not taken, and the fact of it is a row.

        A skip that leaves no trace is the same fault as the missing ledger row
        that results 33 A.3.5 found: 869 calls readable only from a log file.
        One row per SKIPPED SLOT -- not one per tick, which would be eight a
        second, and not one per conversation, which would make a three-minute
        conversation indistinguishable from a three-second one.

        The slot is skipped, not deferred: the deadline advances by exactly one
        period. So a long conversation writes one row a minute for as long as it
        lasts, the fold ages out at 180 s the way rules 9 says it should, and
        the gist does NOT fire the instant the person stops talking -- which is
        right, because nothing is waiting on a gist and the mouth has just been
        busy. There is deliberately no starvation floor: "run it anyway after N
        skips" would put a 3.9 s Tier B call inside the exact stream this part
        exists to protect.
        """
        c = self.counters
        c.skipped_speech += 1
        c.by_reason[reason] = c.by_reason.get(reason, 0) + 1
        base = self._next_slot_at if self._next_slot_at is not None else now
        nxt = base + self.every_s
        self._next_slot_at = nxt if nxt > now else now + self.every_s
        row = {
            "event": ROW_SKIPPED,
            "reason": reason,
            "detail": detail,
            "every_s": self.every_s,
            "skipped_slots": c.skipped_speech,
            "since_last_call_s": (None if self.last_handoff_at is None
                                  else round(now - self.last_handoff_at, 3)),
            "last_good_age_s": (None if self.last_good_at is None
                                else round(now - self.last_good_at, 3)),
        }
        row = self._stamp(row)
        self.last_skip = row
        # Appended NOW, not queued: this decision was made on the tick thread,
        # which is the thread that owns the socket. Only the worker's row has
        # to wait for a tick.
        self._append_row(row)

    # ---- the ledger rows -----------------------------------------------

    def _stamp(self, row: dict[str, Any]) -> dict[str, Any]:
        """`at` is stamped on the thread that made the DECISION, never at drain.

        Stamping at drain time would date a worker's row by the tick that
        happened to pick it up, which is exactly the kind of quarter-second lie
        that makes an overlap analysis unreadable.
        """
        return {**row, "at": _iso(self._wall())}

    def _queue_row(self, row: dict[str, Any]) -> None:
        """The WORKER's leg: stamp now, append on the next tick."""
        if self.store is None:
            return
        row = self._stamp(row)
        with self._rows_lock:
            while len(self._rows) >= ROWS_MAX:
                self._rows.popleft()
                self.counters.rows_lost += 1
            self._rows.append(row)

    def _append_row(self, row: dict[str, Any]) -> None:
        if self.store is None:
            return
        try:
            self.store.append(row, writer=GIST_WRITER)
            self.counters.rows_written += 1
        except Exception:  # noqa: BLE001 -- a row never costs a tick
            self.counters.rows_lost += 1
            log.warning("perception.gist: ledger append failed: %s",
                        json.dumps(row, default=str), exc_info=True)

    def _drain_rows(self) -> None:
        if self.store is None:
            return
        while True:
            with self._rows_lock:
                if not self._rows:
                    return
                row = self._rows.popleft()
            self._append_row(row)

    def _call_row(self, result: GistResult) -> dict[str, Any]:
        """One row per completed call, ok or not -- and **not** `text`.

        WHAT IS ON IT is what results 33 A.3.5 had to parse a log file to get:
        the cadence (`ts`, `started_at`, `at`) and the cost (`call_ms`,
        `encode_ms`, `jpeg_bytes`, the two token counts), plus `ok`/`error` so a
        failure is a row and not an absence, and `etag` so the row names the
        frame it describes.

        THREE TIMESTAMPS, BECAUSE TWO WERE AMBIGUOUS. `ts` is the frame's, at
        hand-off; `started_at` is when the HTTP call began; `at` is when it
        ended. Results 33 A.3.6 intersected the gist's call windows with a
        speech run's window "(`ts` is the call's end, `call_ms` its duration)" --
        `ts` is the call's START, and a window placed from it as if it were the
        end sits `call_ms` (3.9 s at p50) too early. With all three on the row
        an overlap query cannot be written the wrong way round.

        WHAT IS NOT ON IT: `text`, and the argument is not about size.

          1. **The ledger is for ever.** `docs/contracts/store.md` rule 2 never
             prunes `ledger`. `perception.log` rotates. Moving the prose from
             one to the other does not copy a record, it converts a rotating
             observation into a permanent one, 1440 times a day.
          2. **It is not an operational field, it is a description of a person.**
             The live rows on this box read: *"A shirtless man with headphones
             sits before a microphone ... holding a coffee mug"*; *"A shirtless
             man with glasses, a green beard, and large headphones sits at a
             desk"*. That is Ryan, in his own house, minuted.
          3. **A `perception` ledger row is recall's corpus.**
             `brain/src/brain/context/recall.py`: `LEDGER_SOURCES = ("perception",
             "integration", "scheduler", "memory")`, and `ledger_fts` indexes the
             row's whole `json`. A gist row carrying prose would be MATCHable and
             would be rendered into the model's context as a retrieved memory --
             a thousand a day of them, competing with the turns that are
             actually memories. Nobody decided that the room's minute-by-minute
             description should be memory; it would simply become it.
          4. **It serves neither thing the row is for.** B.2 is "so the cadence
             and its cost are readable from the store". `text` is neither.

        AND IT IS NOT LOST. The current gist is on `state.room_now` through
        `fold()`, which is the copy anything actually reads; the day's prose is
        in `perception.log` for as long as that log keeps it. What is dropped is
        the *permanent, searchable* copy. `chars` and `completion_tokens` are on
        the row instead, so "did this call produce a description, and how long a
        one" is answerable without the description.

        WHAT WOULD CHANGE THIS: if the mind is ever meant to remember what the
        room looked like, that is a deliberate path with a retention and a
        consent behind it -- not a side effect of an instrumentation row.
        """
        return {
            "event": ROW_CALL,
            "ok": result.ok,
            "tier": result.tier,
            "ts": result.ts,
            "started_at": result.started_at,
            "call_ms": round(result.call_ms, 3),
            "encode_ms": round(result.encode_ms, 3),
            "jpeg_bytes": result.jpeg_bytes,
            "frame": (list(result.frame_wh) if result.frame_wh else None),
            "etag": result.etag,
            "prompt_tokens": result.prompt_tokens,
            "completion_tokens": result.completion_tokens,
            # The LENGTH of the description, never the description.
            "chars": len(result.text),
            "error": result.error,
            "every_s": self.every_s,
        }

    def _room_active(self) -> bool:
        if self.persons is None:
            return True
        try:
            return int(self.persons.snapshot(self._clock()).get("n_present") or 0) > 0
        except Exception:  # noqa: BLE001
            return True

    # ---- the worker --------------------------------------------------

    def _run(self) -> None:
        while not self._stopping:
            self._event.wait(timeout=0.5)
            self._event.clear()
            with self._lock:
                job, self._pending = self._pending, None
                self._in_flight = job is not None
            if job is None:
                continue
            try:
                self._do(job)
            finally:
                with self._lock:
                    self._in_flight = False

    def _do(self, job: tuple[Any, str, str | None]) -> None:
        frame, ts, etag = job
        h, w = (frame.shape[0], frame.shape[1]) if hasattr(frame, "shape") else (0, 0)
        result = GistResult(ts=ts, text="", ok=False, etag=etag, frame_wh=(w, h))
        try:
            t0 = time.perf_counter()
            jpeg = downscale_jpeg(frame)
            result.encode_ms = (time.perf_counter() - t0) * 1000.0
            result.jpeg_bytes = len(jpeg)
            result.started_at = _iso(self._wall())
            t1 = time.perf_counter()
            text, usage = self.client.complete(describe_messages(jpeg))
            result.call_ms = (time.perf_counter() - t1) * 1000.0
            result.text = text
            result.prompt_tokens = usage.get("prompt_tokens")
            result.completion_tokens = usage.get("completion_tokens")
            result.ok = bool(text)
            if not text:
                result.error = "tier b returned an empty description"
        except Exception as exc:  # noqa: BLE001 -- a blind gist is a fact, never a crash
            result.error = f"{type(exc).__name__}: {exc}"
            log.warning("perception.gist: %s", result.error)
        self.counters.encode_ms.append(result.encode_ms)
        if result.call_ms:
            self.counters.call_ms.append(result.call_ms)
        self.last = result
        if result.ok:
            self.counters.ok += 1
            self.last_good = result
            self.last_good_at = self._clock()
        else:
            self.counters.failed += 1
        # THE WHOLE ROW, NOT A PREFIX. The first Part D cell logged this
        # `[:600]` and two of its three gists were cut mid-string, so
        # `encode_ms` and `call_ms` -- the two numbers the cell exists to
        # report -- were not in the record and the run had to be re-taken.
        # A truncated instrument reads as a missing measurement.
        log.info("perception.gist: %s", json.dumps(result.as_dict()))
        # TASK 36 PART B.2: and the same call, without the prose, on a row the
        # store keeps. Queued, not appended -- see `ROWS_MAX`.
        self._queue_row(self._call_row(result))

    # ---- what the publisher folds ------------------------------------

    def fold(self) -> dict[str, Any] | None:
        """rules 9: the gist, or nothing when `last_good` is older than 180 s.

        Returned rather than written, because rules 9's first row is that the
        render is a pure function and the disk I/O belongs to the publisher.
        `RoomStage` calls this and puts the result on `state.room_now`.
        """
        if self.last_good is None or self.last_good_at is None:
            return None
        age = self._clock() - self.last_good_at
        if age > self.max_age_s:
            return None
        return {"text": self.last_good.text, "ts": self.last_good.ts,
                "age_s": round(age, 3), "tier": self.last_good.tier,
                "etag": self.last_good.etag}

    # ---- the record --------------------------------------------------

    def describe(self) -> dict[str, Any]:
        c = self.counters
        return {
            "every_s": self.every_s,
            "max_age_s": self.max_age_s,
            "active_only": self.active_only,
            "cadence_rules_row": ('docs/rules/perception.md section 9, "Gist fold": '
                                  '"The gist engine runs every 60s when the room is '
                                  'active"; withheld past SCENE_GIST_MAX_AGE_S 180 s'),
            "call": ("brain/src/brain/tools/camera.py describe call (DESCRIBE_SYSTEM, "
                     "640 px, q85, max_tokens 220), fed the tick's decoded frame; "
                     "priority 1 (ambient), not the tool's 0"),
            "client": self.client.describe(),
            "yield": self.yield_describe(),
            "ledger": {"writer": GIST_WRITER, "events": [ROW_CALL, ROW_SKIPPED],
                       "text_on_the_row": False,
                       "why": "see GistStage._call_row"},
            # SCALARS ONLY. `tick.stage_counters` (task 36 Part I) walks every
            # `describe()` for a dict called `counters`, takes the numbers under
            # it and puts them on the `tick_summary` row keyed `gist`; anything
            # that is not a number is dropped and logged. `by_reason` is
            # therefore flattened here rather than nested, pre-seeded at zero so
            # "the gist has not yielded once" and "the key is missing" cannot be
            # confused -- which is task 34's `pcm_sec`/`pcm_seconds` fault.
            "counters": {"ticks": c.ticks, "handoffs": c.handoffs, "ok": c.ok,
                         "failed": c.failed,
                         "skipped_cadence": c.skipped_cadence,
                         "skipped_stale": c.skipped_stale,
                         "skipped_inflight": c.skipped_inflight,
                         "skipped_idle": c.skipped_idle,
                         "skipped_speech": c.skipped_speech,
                         **{f"skipped_{reason}": c.by_reason.get(reason, 0)
                            for reason in SKIP_REASONS},
                         "yield_checks": c.yield_checks,
                         "yield_errors": c.yield_errors,
                         "rows_written": c.rows_written,
                         "rows_lost": c.rows_lost},
            # THE TWO THINGS THE CONSOLE'S CAMERA-HEALTH LINE NEEDS (task 36
            # Part B.2, deferred to the session holding
            # `brain/src/brain/console/perception_views.py`): the last call and
            # the last skip. Both are also `ledger` rows, which is where that
            # view should read them from -- `describe()` is this process's own
            # and the console is another process.
            #
            # `last` IS `_call_row`, not `GistResult.as_dict()`, and for the
            # same reason the ledger row is: `describe()` goes onto the
            # `tick_started` ledger row through `build_stages`' `stages_info`,
            # and today that is safe only because `last` is None at build time.
            # One future caller putting a live `describe()` on a row is all it
            # would take, so the prose is not in here either. It is on
            # `state.room_now` through `fold()`, which is where a reader wants
            # the CURRENT description, and in `perception.log` for the day.
            "last": self._call_row(self.last) if self.last is not None else None,
            "last_skip": self.last_skip,
        }

    def yield_describe(self) -> dict[str, Any]:
        """Whether the yield is on, and when it is off, WHY -- never inferred."""
        if self.speech is None:
            return {"enabled": False, "why": self._yield_off_why or "no probe"}
        describe = getattr(self.speech, "describe", None)
        if callable(describe):
            return describe()
        return {"enabled": True, "why": "a probe with no describe()"}

    def close(self) -> None:
        self._stopping = True
        self._event.set()
        thread = self._thread
        if thread is not None and thread.is_alive():
            thread.join(timeout=2.0)
        # The last call's row, which the worker finished after the last tick.
        # Without this the row for the most interesting call there is -- the one
        # in flight when the unit was told to stop -- is the one that is missing,
        # which is the reason `MintCrops.close` drains its queue too.
        #
        # BEST EFFORT, and the ordering is why: `main()` calls `close_stages()`
        # in its own `finally`, which is AFTER `PerceptionTick.run` has written
        # `tick_stopped` and closed the ledger sink. `StoreSocketLedger`
        # reconnects on a write to a closed socket, so the row lands while the
        # brain is still up and is counted in `rows_lost` when it is not. At 8 Hz
        # the only row that can reach here at all is one the worker finished in
        # the last 125 ms; everything before it went out on a tick.
        self._drain_rows()


__all__ = [
    "ACTIVE_ONLY", "DEADLINE_S", "DESCRIBE_SYSTEM", "GIST_EVERY_S",
    "GIST_MAX_AGE_S", "GIST_WRITER", "JPEG_QUALITY", "MAX_PX", "MAX_TOKENS",
    "PRIORITY", "QUESTION", "REASON_QUEUED", "REASON_STREAMING",
    "REASON_UNREADABLE", "REASON_UNSPOKEN", "ROWS_MAX", "ROW_CALL",
    "ROW_SKIPPED", "RUN_LIVE", "RUN_LOOKBACK_S", "RUN_TERMINAL",
    "SKIP_REASONS", "TURN_ROWS_LIMIT", "UNSPOKEN_GRACE_S",
    "GistCounters", "GistResult", "GistStage", "SpeechProbe", "TierBClient",
    "describe_messages", "downscale_jpeg",
]
