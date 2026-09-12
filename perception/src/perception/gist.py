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
"""

from __future__ import annotations

import base64
import json
import logging
import os
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from .ingest_head import FrameSlot, _split_url, utcnow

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


@dataclass
class GistResult:
    """One completed gist. `ts` is wall clock at the frame, not at the reply."""

    ts: str
    text: str
    ok: bool
    tier: str = "b"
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
                 active_only: bool = ACTIVE_ONLY, start: bool = True) -> None:
        self.faces = faces
        self.persons = persons
        self.client = client if client is not None else TierBClient()
        self._clock = clock
        self.every_s = float(every_s)
        self.max_age_s = float(max_age_s)
        self.active_only = active_only
        self.counters = GistCounters()
        self.last: GistResult | None = None          # the last completed call
        self.last_good: GistResult | None = None     # the last SUCCESSFUL one
        self.last_good_at: float | None = None       # monotonic
        self.last_handoff_at: float | None = None
        self._lock = threading.Lock()
        self._pending: tuple[Any, str, str | None] | None = None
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
        if self.last_handoff_at is not None and (now - self.last_handoff_at) < self.every_s:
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
        with self._lock:
            if self._pending is not None:
                self.counters.skipped_inflight += 1
                return
            # A REFERENCE, not a copy. See the module docstring.
            self._pending = (frame, utcnow(), getattr(last, "etag", None))
        self.last_handoff_at = now
        self.counters.handoffs += 1
        self._event.set()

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
            if job is None:
                continue
            self._do(job)

    def _do(self, job: tuple[Any, str, str | None]) -> None:
        frame, ts, etag = job
        h, w = (frame.shape[0], frame.shape[1]) if hasattr(frame, "shape") else (0, 0)
        result = GistResult(ts=ts, text="", ok=False, etag=etag, frame_wh=(w, h))
        try:
            t0 = time.perf_counter()
            jpeg = downscale_jpeg(frame)
            result.encode_ms = (time.perf_counter() - t0) * 1000.0
            result.jpeg_bytes = len(jpeg)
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
            "counters": {"ticks": c.ticks, "handoffs": c.handoffs, "ok": c.ok,
                         "failed": c.failed,
                         "skipped_cadence": c.skipped_cadence,
                         "skipped_stale": c.skipped_stale,
                         "skipped_inflight": c.skipped_inflight,
                         "skipped_idle": c.skipped_idle},
            "last": self.last.as_dict() if self.last is not None else None,
        }

    def close(self) -> None:
        self._stopping = True
        self._event.set()
        thread = self._thread
        if thread is not None and thread.is_alive():
            thread.join(timeout=2.0)


__all__ = [
    "ACTIVE_ONLY", "DEADLINE_S", "DESCRIBE_SYSTEM", "GIST_EVERY_S",
    "GIST_MAX_AGE_S", "JPEG_QUALITY", "MAX_PX", "MAX_TOKENS", "PRIORITY",
    "QUESTION", "GistCounters", "GistResult", "GistStage", "TierBClient",
    "describe_messages", "downscale_jpeg",
]
