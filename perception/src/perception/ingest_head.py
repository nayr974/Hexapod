"""Head-camera ingest: the JPEG pull off the Pi, and the fault line under it.

Task 31 Part A.1 (`docs/tasks/31-head-perception-slice-1.md`), built against
`docs/rules/perception.md` section 10 ("Ingest as it exists") and caveat 8.

WHAT THE ROBOT SERVES. One HTTP GET, `http://192.168.88.2:8765/camera/latest.jpg`,
off the Pi app's debug API: a hardware-encoded 1920x1080 JPEG at quality 65 from
the GStreamer tee's `v4l2video31jpegenc` branch (rules 10, "What the robot
serves"). There is no stream, no RTSP and no H.264; polling is the whole
interface.

THE PULL RATE AND ITS CEILING BELONG TO AN ENCODER, NOT TO A PREFERENCE.
`MAX_PULL_HZ` exists for one purpose: to refuse a rate **the thing on the other
end cannot serve**. Asking for frames faster than they are made buys 304s and
Pi CPU and nothing else. So the number is always a citation to a measurement of
a specific encoder, and when the encoder is replaced the number is wrong until
it is measured again. Twice now:

    8.0  (2026-09-11 -> 2026-09-16) -- measured against THE OLD APP'S ENCODER.
         `docs/results/15-head-link-direct.md` E.2: whatever the pull rate, the
         old app's JPEG branch saturated near **6.8 fresh fps** -- 15 requests a
         second returned 15.01 responses and only **6.76 distinct ETags** -- and
         pulling at 15 moved the Pi's own face inference 57.8 -> 62.8 ms per
         frame (+8.6 %), the only sign in that record that the pull was felt at
         all. 8 was "a little above what that encoder could serve, and no more".

    15.0 (from 2026-09-16, task 40 Part A.1) -- measured against THE SHELL'S
         encoder, which replaced the old app's.
         `docs/results/38-thin-body-app-slice-2.md` window 4: with the shell at
         `BODY_CAMERA_JPEG_FPS=15` its `jpeg_sink` **sustains 14.70 Hz at
         1920x1080, zero camera faults, about 3.45 MB/s** over this link; and at
         an unchanged 8 Hz pull perception's `fresh_hz` rose **5.531 -> 7.30**,
         a new frame on about **92 % of polls**. The old ceiling was by then
         holding the pull below an encoder serving nearly twice it. Results 15's
         6.8 fps saturation is a property of an encoder that no longer runs, and
         its +8.6 % inference drift was measured on a Pi that was also running
         the old app's own face pipeline, which the shell does not.

HOW A READER TELLS WHETHER 15.0 IS STILL RIGHT, WITHOUT RE-DERIVING ANY OF IT.
Read one `tick_summary` row and compare `fresh_hz` against `in_hz`:

  * `fresh_hz` close to `in_hz` -- the encoder is keeping up with everything
    asked of it and the CEILING is now the limit. Measure the sink itself (the
    shell's camera counters, `jpeg_sink`) and raise this number to what it says.
  * `fresh_hz` flattened well below `in_hz` -- the pull is already past what the
    encoder makes, and the ceiling is at or above the right number. Lowering it
    costs nothing but the poll.

At 8 Hz against the old encoder that ratio was 5.531/7.997 = **0.69**; at 8 Hz
against the shell at 15 fps it was 7.30/8.001 = **0.91**. The number here is
paired with `BODY_CAMERA_JPEG_FPS` on the robot: changing that without coming
back to this line leaves this file lying about what it was measured against.

`Config.from_env` **refuses** a value above the ceiling rather than clamping it
silently, so an env file cannot quietly lean on Ryan's robot; a raise is a code
change with a results citation behind it.

THE CONNECTION IS PER FRAME, AND IT WAS MEASURED, NOT ASSUMED.
`bench/31/gx10-1/http_persistence_probe.py` asked the endpoint for HTTP/1.1
keep-alive and read back the local TCP port of each request's socket:

    HTTP/1.0, Server: BaseHTTP/0.6 Python/3.12.12, will_close=true,
    request 1 local port 48602, request 2 local port 48604  -> two connections

(`bench/31/gx10-1/http-persistence.json`, 2026-09-11T23:16:57Z.) `http.client`
re-opens a closed connection transparently, so "the second request was served"
proves nothing; the port pair is what settles it. `HeadFetcher` therefore opens
one connection per frame, records that it measured this rather than assumed it
(`HeadFetcher.connection_evidence`), and **re-probes on the first response of
every run**: if a future Pi patch serves HTTP/1.1 the fetcher keeps the socket.

CONDITIONAL GET. The ETag is salted per boot and carries the encoder's capture
sequence, `"<salt>-j<seq>"` (rules 10, "Conditional GET"; RRRobot
`debug_api.py:227-241`). Every request after the first carries `If-None-Match`,
so a stale frame comes back 304 with no body and is never decoded twice. Same
probe, same minute: a 200 was 165,608 bytes in 13.2 ms, the 304 behind it was
0 bytes in 5.3 ms.

THE FAULT LINE IS THE POINT OF THIS MODULE. `docs/rules/perception.md` caveat 8:
"A 304 streak looks like presence." In the old service the unchanged branch
returned early -- tracks untouched, room model not ticked -- and `camera_ok`
counted only fetch *failures*, so a camera frozen on one frame kept everyone
present forever. On 2026-09-11 the camera was dark about fourteen hours while
the app reported `running, error: null`, and **the Pi writes no log**
(`journalctl _PID=<app>` has no entries), so nothing on the robot records when
frames stop. `CameraHealth` below is the only thing that will ever date the next
occurrence, and it distinguishes the two faults the old one merged:

    dark    -- HTTP 503 "no camera frame available": no frame at all.
    frozen  -- HTTP 200/304 underneath, but the encoder's sequence has not
               advanced for FROZEN_AFTER_S. A healthy socket serving one dead
               frame. This is caveat 8's fault and it had no name before.

Both are exported as a *state* on every tick (`FrameSlot.camera`), not merely as
a log row, because a frozen frame must age tracks exactly as no frame does --
which is the early return the old service took and the reason the freeze was
invisible. `tick.py` calls every stage on every tick; Part B's tracker reads
`FrameSlot.fresh` and `FrameSlot.age_s` and ages on both faults.

DECODE. `probe_decoders()` tries nvJPEG on the GPU first and falls back to the
CPU, and whichever it gets is recorded with its version and its measured cost
(`bench/31/gx10-1/decode_probe.py`, and the table in the results file). No
decoder is a hard dependency of this package: the brain's `uv` workspace venv is
live and shared, so the unit supplies them with `uv run --with` instead (see
`deploy/perception.service`). A box with neither binding still runs the loop,
the fetch and the fault line, and says so.

THE RESTART PATH, AND THE GATE ON IT. After `RESTART_AFTER_DARK_S` of continuous
503 **and** the robot idle, the tick asks the Reachy daemon to restart the app --
the same `POST :8000/api/apps/restart-current-app` that closed the fourteen-hour
hole by hand in 51 s (`docs/results/30-voice-gateway-morning-faults.md`, 23:02:42Z)
-- once, records it, and does not ask again for an hour. **A dev or test run
cannot issue that POST.** `restart_block_reason()` is checked immediately before
the request, and being under pytest blocks it unconditionally: no environment
variable lifts that, so a test cannot arm it even deliberately. Outside a test
the arming env var must be set, and it is set in the deployed unit's env file and
nowhere else. Pinned by
`tests/rules/test_perception_ingest.py::test_a_test_run_can_never_issue_the_restart_post`.
"""

from __future__ import annotations

import base64
import datetime as _dt
import http.client
import importlib
import logging
import math
import os
import sys
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, Protocol

# TASK 113. The only intra-package imports in this module, and they add no
# dependency: `swallow` and `row_keys` are stdlib-only, and `row_keys` imports
# nothing at all by its own contract. Kept to these two so the module stays as
# close to standalone as it has always been in practice.
from .row_keys import (
    FETCH_FAIL_REFUSED,
    FETCH_FAIL_UNREACHABLE,
    HEAD_FETCH_ATTEMPTS,
    HEAD_FETCH_CLASS,
    HEAD_FETCH_SECONDS,
    HEAD_FETCH_SINCE,
    HEAD_FETCH_SKIPPED,
    SWALLOWED_SITE_HEAD_FETCH,
    SWALLOWED_SITE_HEAD_IDLE_RUNS,
    SWALLOWED_SITE_HEAD_IDLE_TURNS,
    TICK_HEAD_ATTEMPTS,
    TICK_HEAD_BACKOFF_S,
    TICK_HEAD_FAIL_CLASS,
    TICK_HEAD_FAILURES,
    TICK_HEAD_OUTAGE_S,
    TICK_HEAD_OUTAGE_SINCE,
    TICK_HEAD_SKIPPED,
)
from .swallow import no_swallow_recorder

log = logging.getLogger(__name__)

# ----------------------------------------------------------------- constants

#: The head link. `docs/results/15-head-link-direct.md` D.1: gx10-1 is
#: 192.168.88.1/24 on `enP7s7`, the robot's eth1 is 192.168.88.2/24.
DEFAULT_CAMERA_URL = "http://192.168.88.2:8765/camera/latest.jpg"

#: The reachy-mini-daemon, on the same link. `body/deploy/daemon_api.py` uses
#: port 8000 and the same route family; this is the one route that acts.
DEFAULT_DAEMON_BASE = "http://192.168.88.2:8000"
RESTART_ROUTE = "/api/apps/restart-current-app"

#: Start at the rate the encoder was measured sustaining. Results 38 window 4:
#: the shell's `jpeg_sink` holds 14.70 Hz at 1920x1080 with zero faults, so 15
#: is "a little above what it serves, and no more" -- the same rule that put the
#: old number at 8 against the OLD app's encoder. The module docstring carries
#: both derivations and the test for whether this one is still right.
DEFAULT_PULL_HZ = 15.0
#: The ceiling a config may not cross without a measurement saying it may. It is
#: the same number for the same reason: it refuses a rate the encoder cannot
#: serve, and it is not an expression of taste. Raising it means measuring the
#: sink again (results 38's method), not editing an env file.
MAX_PULL_HZ = 15.0

#: Per-request timeout. Results 15 E.2 saw RTT p50 21 ms and one 1.04 s outlier
#: in 1,800 requests on this link; 3 s is RRRobot's own figure (rules 10,
#: "Fetch pipeline": "3 s per-request timeout") and is far past the tail.
DEFAULT_TIMEOUT_S = 3.0

#: How long without a NEW frame before the camera is called frozen. Re-derived,
#: not carried: RRRobot's `camera_ok` was `dark_s < 15` counting fetch FAILURES
#: only (rules 10, "Camera health"), which is exactly the blindness caveat 8
#: describes. The same 15 s horizon is applied here to "no new frame" rather
#: than "no response", so `camera_ok` means what its readers always assumed it
#: meant: a new frame within 15 s.
FROZEN_AFTER_S = 15.0

#: How long the camera may be dark before `camera_ok` goes false. Same horizon,
#: same reason.
DARK_AFTER_S = 15.0

#: The brief: "report it to the ledger every 10 s".
FAULT_REPORT_EVERY_S = 10.0

#: The brief: "After 120 s of continuous 503 AND the robot idle ... request the
#: daemon's restart once ... and do not request again for an hour."
RESTART_AFTER_DARK_S = 120.0
RESTART_COOLDOWN_S = 3600.0

# ----------------------------------------------------------------- task 229
# THE BACKOFF, AND IT IS A SKIPPED TICK AND NEVER A SLEEP.
#
# `HeadFetcher.fetch` wrote one `swallowed_exception` row per FAILED ATTEMPT
# with no backoff. Measured on the live store for the two phases of one
# episode: while the Pi's OS was up with the app down the failure is a
# `ConnectionRefusedError` returned INSTANTLY, so the loop ran at the pull rate
# and wrote 626 rows in 47.855 s (13.08 a second, 785 a minute); once it was
# powered off the failure is a `TimeoutError` after `timeout_s` and the timeout
# itself paced it, 52 rows in 132.430 s (24 a minute). 38,969 rows all-time at
# this one site. The class and the site are identical on every row, so the rows
# carry no information after the first.
#
# **WHY IT MUST BE A SKIPPED TICK.** `HeadIngest.poll()` is called from
# `PerceptionTick.tick()` INSIDE THE SINGLE-THREADED TICK, before the `for stage in
# self.stages` loop that runs pose, detect, identify, assign, update, objects,
# gist, sev, room, gaze, faces_feed and snapshot; and the loop already paces
# itself (`PerceptionTick.run()`: tick, resync when behind, an overrun counter
# with catch-up, then sleep to the deadline). So a backoff implemented as a
# sleep, a longer `timeout_s`, or anything that blocks inside `fetch()` stalls
# ELEVEN OTHER STAGES behind a dead camera -- and caveat 8's whole rule is that
# every stage is called on every tick whatever the camera is doing, because a
# stage that is not called cannot age a track.
#
# That is not hypothetical: it is what the absent phase already costs. Measured
# on the two `tick_summary` rows before the stop, `ticks` 19 over `window_s`
# 43.867 and 23 over 62.348 -- **0.43 and 0.37 ticks a second against a
# configured `pull_hz` of 14.0**, because each blocking 3.0 s timeout paced the
# entire tick. The eleven other stages ran 19 times in 44 seconds. So the
# backoff's second and larger prize is the tick rate, not the row count.
#
# The decision is therefore taken BEFORE the attempt and returns at once with
# `kind=SKIPPED`, so the tick's own pacer keeps the cadence and the stages run.

#: The first delay after a failure. Roughly three pull periods at the live
#: 14.0 Hz (71.4 ms), so a single refused fetch during an app restart costs
#: almost nothing and the schedule still starts below half a second.
HEAD_BACKOFF_FLOOR_S = 0.25

#: Doubling. Named rather than written as a literal `2` in the arithmetic, so
#: the schedule's shape is one thing a reader can change.
HEAD_BACKOFF_FACTOR = 2.0

#: The ceiling for a REFUSED head: something answered and said no, so the Pi's
#: OS is up, the attempt cost no timeout, and the app can be back in seconds.
#: 10 s is the low end of the brief's "tens of seconds" and the fastest of the
#: two, because this is the case where a fast return is both cheap to watch for
#: and likely.
HEAD_BACKOFF_CEILING_REFUSED_S = 10.0

#: The ceiling for an UNREACHABLE head: a timeout, no route, or a reset, every
#: one of which costs a full `timeout_s` 3.0 s of the TICK. A powered-off Pi
#: comes back in minutes, not seconds, and at 30 s the stall is 3 s in every 30
#: -- a tenth of the tick's time rather than all of it.
#:
#: BRIEF 229 AMENDED 2026-10-19 01:02Z to allow two ceilings where the worker
#: names the reason, against its first wording's "one schedule". The reason is
#: the 33x rate difference above and the asymmetry in what an attempt COSTS:
#: a refused attempt is free and a timeout is 3 s of twelve stages.
HEAD_BACKOFF_CEILING_UNREACHABLE_S = 30.0

#: `FetchResult.kind` for a tick the backoff declined to attempt. A FIFTH kind
#: and not a reuse of `ERROR`, because `ERROR` means "an attempt was made and
#: failed" to `CameraHealth._consecutive`, `WindowCounters.frames_errors` and
#: the `fetch` stage timing alike, and a non-attempt counted as a failure is a
#: counter changing meaning under its own name.
SKIPPED = "skipped"


def fetch_failure_class(exc: BaseException) -> str:
    """Which backoff schedule this failure earns. TOTAL, by construction.

    `ConnectionRefusedError` is the ONE separable case and the only one named:
    something answered and said no, so the host is up and the attempt cost
    nothing. Everything else -- `TimeoutError`, a bare `OSError` (no route),
    `ConnectionResetError`, and anything not yet seen -- is `unreachable`.
    Measured on the live store 2026-10-19, four types have reached this site
    all-time (37,072 refused, 1,516 timeout, 372 OSError, 9 reset) and EVERY
    ONE is an `OSError` subclass, read from the interpreter rather than from
    memory, so a map over the four would have no way to be sure it was complete
    and a fifth type would fall into a NULL bucket. One named type and a
    default has no bucket to fall into.
    """
    return FETCH_FAIL_REFUSED if isinstance(exc, ConnectionRefusedError) else (
        FETCH_FAIL_UNREACHABLE)


def head_backoff_ceiling(fail_class: str) -> float:
    """The ceiling for a class. Reads the pair above in one place so the two
    constants cannot be paired differently at two call sites."""
    return (HEAD_BACKOFF_CEILING_REFUSED_S if fail_class == FETCH_FAIL_REFUSED
            else HEAD_BACKOFF_CEILING_UNREACHABLE_S)


#: THE EXPONENT'S OWN CEILING, AND IT IS NOT COSMETIC. Derived, not written:
#: the smallest number of doublings that takes the floor to or past the LARGER
#: of the two ceilings. Past it the schedule is pinned anyway, so every further
#: step is arithmetic nobody reads -- and that arithmetic OVERFLOWS.
#:
#: FOUND BY THIS TASK'S OWN REVERSE-APPLY, before it shipped, and it would have
#: fired on the first night. `2.0 ** 1024` raises `OverflowError`, so a streak
#: of 1,025 failed attempts kills the expression: 1,024 attempts at the refused
#: ceiling is 2.84 HOURS of continuous outage, and at the unreachable ceiling
#: 8.53 hours -- which is exactly the shape of the episode this task exists
#: for, a Pi switched off for the night.
#:
#: AND IT WOULD NOT HAVE BEEN A CAMERA FAULT, IT WOULD HAVE BEEN A DEAD TICK.
#: `_note_failure` is called from inside `fetch()`'s `except`, whose whole
#: contract is that the caller never sees the failure; a raise there escapes
#: `fetch()` into `poll()` and into `PerceptionTick.tick()`, which sits OUTSIDE the `for
#: stage in self.stages` try/except, so it takes the loop down. Perception
#: would have stopped ticking overnight with the camera as the apparent cause.
#:
#: The repair is the ARITHMETIC being total rather than a `try` around it: a
#: guard here would swallow the next bug in this expression, and the reason a
#: raise is fatal is precisely that the handler above it swallows everything.
MAX_BACKOFF_STEPS = math.ceil(math.log(
    max(HEAD_BACKOFF_CEILING_REFUSED_S, HEAD_BACKOFF_CEILING_UNREACHABLE_S)
    / HEAD_BACKOFF_FLOOR_S, HEAD_BACKOFF_FACTOR))


def head_backoff_next(streak: int, fail_class: str) -> float:
    """The delay after `streak` consecutive failed attempts, bounded.

    `streak` is 1 on the first failure, so the first delay is the floor and
    nothing is held back before a failure has happened. Bounded at the class's
    ceiling, which is what makes the schedule's attempt count over any window
    a number a test can assert instead of an unbounded doubling.

    THE EXPONENT IS CLAMPED AND NOT ONLY THE RESULT. `min(floor * factor **
    (streak - 1), ceiling)` is correct for every streak it can evaluate and
    raises `OverflowError` on the ones it cannot; see `MAX_BACKOFF_STEPS`.
    """
    if streak < 1:
        return 0.0
    steps = min(streak - 1, MAX_BACKOFF_STEPS)
    delay = HEAD_BACKOFF_FLOOR_S * (HEAD_BACKOFF_FACTOR ** steps)
    return min(delay, head_backoff_ceiling(fail_class))

#: The env var that arms the restart POST outside a test. Off unless the
#: deployed unit's env file sets it; see `deploy/perception.service`.
ARM_ENV = "PERCEPTION_ALLOW_APP_RESTART"

#: `ledger.source`. Verified against the live schema, not assumed: the value is
#: in `brain/src/brain/store/schema.sql`'s CHECK since migration 0001 and is
#: re-declared by `brain/src/brain/store/migrations/0005_ledger_sources.sql:107`.
#: The column is CHECK-constrained, so a wrong value is an IntegrityError at the
#: insert and not a typo that survives in the store.
LEDGER_SOURCE = "perception"


def utcnow() -> str:
    """The store contract's timestamp: UTC ISO 8601 with milliseconds."""
    return _dt.datetime.now(_dt.UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def _iso(epoch: float | None) -> str | None:
    if epoch is None:
        return None
    return (
        _dt.datetime.fromtimestamp(epoch, _dt.UTC)
        .isoformat(timespec="milliseconds")
        .replace("+00:00", "Z")
    )


def _env_flag(name: str, default: bool = False) -> bool:
    raw = os.environ.get(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


# ------------------------------------------------------------------- config


@dataclass(frozen=True)
class Config:
    """Everything tunable, from the environment, with the brief's defaults."""

    camera_url: str = DEFAULT_CAMERA_URL
    daemon_base: str = DEFAULT_DAEMON_BASE
    pull_hz: float = DEFAULT_PULL_HZ
    timeout_s: float = DEFAULT_TIMEOUT_S
    frozen_after_s: float = FROZEN_AFTER_S
    dark_after_s: float = DARK_AFTER_S
    fault_report_every_s: float = FAULT_REPORT_EVERY_S
    restart_after_dark_s: float = RESTART_AFTER_DARK_S
    restart_cooldown_s: float = RESTART_COOLDOWN_S
    decoder: str = "auto"

    @property
    def period_s(self) -> float:
        return 1.0 / self.pull_hz

    @classmethod
    def from_env(cls, env: dict[str, str] | None = None) -> Config:
        e = os.environ if env is None else env

        def f(name: str, default: float) -> float:
            raw = e.get(name)
            return default if raw is None or not raw.strip() else float(raw)

        hz = f("PERCEPTION_PULL_HZ", DEFAULT_PULL_HZ)
        if hz > MAX_PULL_HZ:
            raise ValueError(
                f"PERCEPTION_PULL_HZ={hz} exceeds MAX_PULL_HZ={MAX_PULL_HZ}. "
                "The ceiling is the rate the encoder on the robot was MEASURED "
                "sustaining, not a preference: docs/results/38-thin-body-app-slice-2.md "
                "window 4 has the shell's jpeg_sink at 14.70 Hz at 1920x1080, zero "
                "faults. Asking for more buys 304s and Pi CPU and no more frames. "
                "Raise MAX_PULL_HZ only with a new measurement of the sink."
            )
        if hz <= 0:
            raise ValueError(f"PERCEPTION_PULL_HZ={hz} must be positive")
        return cls(
            camera_url=e.get("PERCEPTION_CAMERA_URL", DEFAULT_CAMERA_URL),
            daemon_base=e.get("PERCEPTION_DAEMON_BASE", DEFAULT_DAEMON_BASE),
            pull_hz=hz,
            timeout_s=f("PERCEPTION_HTTP_TIMEOUT_S", DEFAULT_TIMEOUT_S),
            frozen_after_s=f("PERCEPTION_FROZEN_AFTER_S", FROZEN_AFTER_S),
            dark_after_s=f("PERCEPTION_DARK_AFTER_S", DARK_AFTER_S),
            fault_report_every_s=f("PERCEPTION_FAULT_REPORT_EVERY_S", FAULT_REPORT_EVERY_S),
            restart_after_dark_s=f("PERCEPTION_RESTART_AFTER_DARK_S", RESTART_AFTER_DARK_S),
            restart_cooldown_s=f("PERCEPTION_RESTART_COOLDOWN_S", RESTART_COOLDOWN_S),
            decoder=e.get("PERCEPTION_DECODER", "auto"),
        )


# ------------------------------------------------------------------- decode


@dataclass(frozen=True)
class DecoderInfo:
    """Which decode path built, and what it is. Recorded, never guessed."""

    name: str           # "nvimgcodec" | "torchvision" | "cv2" | "pillow" | "none"
    device: str         # "gpu" | "cpu" | "-"
    version: str
    detail: str = ""

    def as_dict(self) -> dict[str, Any]:
        return {"name": self.name, "device": self.device, "version": self.version,
                "detail": self.detail}


class Decoder(Protocol):
    info: DecoderInfo

    def decode(self, payload: bytes) -> Any:
        """Return a decoded image handle. Shape is the backend's own."""


class _NvImgCodecDecoder:
    """nvJPEG through NVIDIA's own binding. The decoded frame stays on device.

    `nvidia.nvimgcodec` (pip `nvidia-nvimgcodec-cu13`) is the official nvJPEG
    wrapper; `Decoder.decode` returns an image whose `buffer_kind` is
    `STRIDED_DEVICE`, so Part B's detector gets a CUDA buffer with no host round
    trip. The nvJPEG2000 and nvTIFF extension warnings it prints on import are
    for codecs this path never uses (baseline JPEG only) and are harmless.
    """

    def __init__(self) -> None:
        mod = importlib.import_module("nvidia.nvimgcodec")
        self._dec = mod.Decoder()
        self.info = DecoderInfo(
            name="nvimgcodec",
            device="gpu",
            version=getattr(mod, "__version__", "?"),
            detail="nvJPEG; decoded buffer stays on the device (STRIDED_DEVICE)",
        )

    def decode(self, payload: bytes) -> Any:
        return self._dec.decode(payload)


class _TorchvisionDecoder:
    """nvJPEG through torchvision's `decode_jpeg(device="cuda")`.

    The second GPU binding tried, because torchvision is a much heavier
    dependency than nvimgcodec for the same nvJPEG call.
    """

    def __init__(self) -> None:
        torch = importlib.import_module("torch")
        tvio = importlib.import_module("torchvision.io")
        if not torch.cuda.is_available():
            raise RuntimeError("torch.cuda.is_available() is False")
        self._torch = torch
        self._decode = tvio.decode_jpeg
        tv = importlib.import_module("torchvision")
        self.info = DecoderInfo(
            name="torchvision",
            device="gpu",
            version=f"torchvision {tv.__version__} / torch {torch.__version__}",
            detail="nvJPEG via torchvision.io.decode_jpeg(device='cuda')",
        )

    def decode(self, payload: bytes) -> Any:
        buf = self._torch.frombuffer(bytearray(payload), dtype=self._torch.uint8)
        return self._decode(buf, device="cuda")


class _Cv2Decoder:
    """The recorded CPU fallback the brief names: `cv2.imdecode`.

    NOTE FOR THE MEASUREMENTS. OpenCV takes every core it is given
    (`cv2.getNumThreads()` is 20 on this box), and this loop runs beside Tier A
    and the TTS engine. `PERCEPTION_CV2_THREADS` caps it; the cost of both
    settings is in the results file.
    """

    def __init__(self) -> None:
        cv2 = importlib.import_module("cv2")
        np = importlib.import_module("numpy")
        threads = os.environ.get("PERCEPTION_CV2_THREADS", "").strip()
        if threads:
            cv2.setNumThreads(int(threads))
        self._cv2 = cv2
        self._np = np
        self.info = DecoderInfo(
            name="cv2",
            device="cpu",
            version=cv2.__version__,
            detail=f"cv2.imdecode, {cv2.getNumThreads()} threads",
        )

    def decode(self, payload: bytes) -> Any:
        buf = self._np.frombuffer(payload, dtype=self._np.uint8)
        return self._cv2.imdecode(buf, self._cv2.IMREAD_COLOR)


class _PillowDecoder:
    """Last resort, and the one binding this repo already depends on.

    `brain/pyproject.toml` carries `pillow>=11.0` for the camera tool's
    downscale, so a box with neither nvimgcodec nor OpenCV still decodes.
    Results 15 E.2 measured this path at 3.9-5.2 ms p50 on the same frames.
    """

    def __init__(self) -> None:
        PIL = importlib.import_module("PIL")
        self._Image = importlib.import_module("PIL.Image")
        self._io = importlib.import_module("io")
        self.info = DecoderInfo(
            name="pillow",
            device="cpu",
            version=getattr(PIL, "__version__", "?"),
            detail="PIL.Image.open + load",
        )

    def decode(self, payload: bytes) -> Any:
        img = self._Image.open(self._io.BytesIO(payload))
        img.load()
        return img


#: A 16x16 baseline JPEG, 630 bytes, used once at start to pay the decoder's
#: first-call cost outside the loop. The GPU path's first `decode()` creates the
#: CUDA context: measured 547.6 ms on gx10-1 on 2026-09-11, against a 4.0 ms p50
#: for every call after it. Without this warm-up that half-second lands on the
#: first tick, and it lands in Part C's p95 and max columns.
WARMUP_JPEG = base64.b64decode(
    "/9j/4AAQSkZJRgABAQAAAQABAAD/2wBDABALDA4MChAODQ4SERATGCgaGBYWGDEjJR0oOjM9PDkz"
    "ODdASFxOQERXRTc4UG1RV19iZ2hnPk1xeXBkeFxlZ2P/2wBDARESEhgVGC8aGi9jQjhCY2NjY2Nj"
    "Y2NjY2NjY2NjY2NjY2NjY2NjY2NjY2NjY2NjY2NjY2NjY2NjY2NjY2NjY2P/wAARCAAQABADASIA"
    "AhEBAxEB/8QAHwAAAQUBAQEBAQEAAAAAAAAAAAECAwQFBgcICQoL/8QAtRAAAgEDAwIEAwUFBAQA"
    "AAF9AQIDAAQRBRIhMUEGE1FhByJxFDKBkaEII0KxwRVS0fAkM2JyggkKFhcYGRolJicoKSo0NTY3"
    "ODk6Q0RFRkdISUpTVFVWV1hZWmNkZWZnaGlqc3R1dnd4eXqDhIWGh4iJipKTlJWWl5iZmqKjpKWm"
    "p6ipqrKztLW2t7i5usLDxMXGx8jJytLT1NXW19jZ2uHi4+Tl5ufo6erx8vP09fb3+Pn6/8QAHwEA"
    "AwEBAQEBAQEBAQAAAAAAAAECAwQFBgcICQoL/8QAtREAAgECBAQDBAcFBAQAAQJ3AAECAxEEBSEx"
    "BhJBUQdhcRMiMoEIFEKRobHBCSMzUvAVYnLRChYkNOEl8RcYGRomJygpKjU2Nzg5OkNERUZHSElK"
    "U1RVVldYWVpjZGVmZ2hpanN0dXZ3eHl6goOEhYaHiImKkpOUlZaXmJmaoqOkpaanqKmqsrO0tba3"
    "uLm6wsPExcbHyMnK0tPU1dbX2Nna4uPk5ebn6Onq8vP09fb3+Pn6/9oADAMBAAIRAxEAPwDg6KKK"
    "AP/Z"
)


class _NullDecoder:
    """No binding built. The loop, the fetch and the fault line still run.

    This is a recorded outcome, not a silent one: `DecoderInfo.detail` carries
    every binding that was tried and why each failed, and `tick.py` puts it on
    the minute summary.
    """

    def __init__(self, tried: list[str]) -> None:
        self.info = DecoderInfo(
            name="none", device="-", version="-",
            detail="no decode binding built: " + "; ".join(tried),
        )

    def decode(self, payload: bytes) -> Any:
        return None


#: Tried in this order: GPU first, then the CPU fallback the brief names, then
#: the binding the repo already has. `PERCEPTION_DECODER` forces one.
DECODER_ORDER: tuple[tuple[str, Callable[[], Any]], ...] = (
    ("nvimgcodec", _NvImgCodecDecoder),
    ("torchvision", _TorchvisionDecoder),
    ("cv2", _Cv2Decoder),
    ("pillow", _PillowDecoder),
)


def probe_decoders(prefer: str = "auto") -> tuple[Decoder, list[str]]:
    """Build the first decoder that imports. Returns it and the attempt log.

    Every failure is kept with its exception text, because "no GPU binding
    built" is a result the brief asks to be recorded with what was tried.
    """
    tried: list[str] = []
    for name, factory in DECODER_ORDER:
        if prefer not in ("auto", name):
            continue
        try:
            dec = factory()
        except Exception as exc:  # noqa: BLE001 -- a binding that will not build IS the record
            tried.append(f"{name}: {type(exc).__name__}: {exc}")
            continue
        tried.append(f"{name}: ok ({dec.info.version})")
        return dec, tried
    if prefer not in ("auto", "none"):
        tried.append(f"PERCEPTION_DECODER={prefer} did not build")
    return _NullDecoder(tried), tried


# -------------------------------------------------------------------- fetch


#: The four things one request can be. `dark` is HTTP 503 ("no camera frame
#: available"), which is a fault and not silence; `error` is the transport
#: (the link, a timeout), which results 15 keeps as its own row and never
#: merges with a 503.
FRESH, UNCHANGED, DARK, ERROR = "fresh", "unchanged", "dark", "error"


@dataclass
class FetchResult:
    kind: str
    status: int | None = None
    etag: str | None = None
    seq: int | None = None
    salt: str | None = None
    payload: bytes | None = None
    fetch_ms: float = 0.0
    recv_ts: str = ""
    recv_monotonic: float = 0.0
    error: str | None = None
    http_version: str | None = None
    connection_reused: bool = False
    #: TASK 38 PART E.1. The shell's frame-timestamp headers
    #: (`body/shell/httpapi.py`), which the OLD app does not serve -- both are
    #: None against it and `gaze.py` counts the degradation rather than
    #: guessing. `frame_age_ms` is `X-Frame-Age-Ms`, a DURATION with both ends
    #: on the PI's clock; `frame_intake_ms` is `X-Frame-Intake-Ms`, the
    #: boundary that makes the age split into two intervals that nest.
    #: `frame_ts_mono` and `frame_ts_wall` are INSTANTS on the Pi and are
    #: carried for the shell's own journal and for nothing else: differencing
    #: either against a gx10-1 clock is the subtraction that produced window
    #: 2's p50 of -65.6 ms (results 38 C.3, second window).
    frame_age_ms: float | None = None
    frame_intake_ms: float | None = None
    frame_ts_mono: float | None = None
    frame_ts_wall: str | None = None
    clock_synced: bool | None = None
    #: When THIS process had the reply in hand, `time.time()` on gx10-1. The
    #: only instant on this object that may be combined with the durations
    #: above, and the one `gaze.frame_ts` builds the wire field from.
    arrived_at: float = 0.0


#: TASK 38 PART E.1. The shell's frame-timestamp headers, spelled ONCE, here,
#: against `body/shell/httpapi.py`'s docstring which is the producer's own
#: list. Two ends of a header name is the `pcm_sec`/`pcm_seconds` fault with an
#: HTTP hop in the middle, and it fails silently: an unknown header is simply
#: absent, and absent means "the old app" to every reader below.
#:
#: WHAT IS TAKEN AND WHAT IS DELIBERATELY NOT. `X-Frame-Age-Ms` and
#: `X-Frame-Intake-Ms` are DURATIONS measured entirely on the Pi and are the
#: only stamps that may be combined with anything gx10-1 measures.
#: `X-Frame-Ts-Mono` and `X-Frame-Ts` are INSTANTS on the Pi; they are read so
#: a run can quote them beside the shell's journal, and `perception/gaze.py`
#: builds `frame_ts` from the AGE and never from either of them. The shell's
#: own words: differencing them against gx10-1's clock "would read as measured
#: and would be a measurement of the two clocks' disagreement".
FRAME_AGE_HEADER = "X-Frame-Age-Ms"
FRAME_INTAKE_HEADER = "X-Frame-Intake-Ms"
FRAME_TS_MONO_HEADER = "X-Frame-Ts-Mono"
FRAME_TS_WALL_HEADER = "X-Frame-Ts"
CLOCK_SYNCED_HEADER = "X-Clock-Synced"


def read_frame_headers(headers: Any, result: FetchResult) -> FetchResult:
    """Copy the shell's frame stamps onto the result. Absent is the old app.

    A header that is present and unparseable is treated exactly as an absent
    one -- `None`, and the frame is counted as arrival-stamped downstream --
    rather than raising: a malformed stamp must cost the split, never the
    frame.
    """
    def number(name: str) -> float | None:
        raw = headers.get(name) if headers is not None else None
        if raw is None:
            return None
        try:
            return float(str(raw).strip())
        except (TypeError, ValueError):
            return None

    result.frame_age_ms = number(FRAME_AGE_HEADER)
    result.frame_intake_ms = number(FRAME_INTAKE_HEADER)
    result.frame_ts_mono = number(FRAME_TS_MONO_HEADER)
    synced = headers.get(CLOCK_SYNCED_HEADER) if headers is not None else None
    result.clock_synced = None if synced is None else str(synced).strip() == "1"
    result.frame_ts_wall = (headers.get(FRAME_TS_WALL_HEADER)
                            if headers is not None else None)
    return result


def parse_etag(etag: str | None) -> tuple[str | None, int | None]:
    """`"<salt>-j<seq>"` -> (salt, seq). Rules 10, "Conditional GET".

    The salt is per boot of the Pi app, so a salt change is the app having
    restarted underneath us; the sequence is the hardware encoder's capture
    counter and is what makes a *frozen* camera detectable at all.
    """
    if not etag:
        return None, None
    raw = etag.strip().strip('"')
    if "-j" not in raw:
        return raw or None, None
    salt, _, tail = raw.rpartition("-j")
    try:
        return (salt or None), int(tail)
    except ValueError:
        return (salt or None), None


class HeadFetcher:
    """One conditional GET per tick, on the connection mode the Pi allows.

    The mode is re-probed on the first response of every run rather than
    hard-coded, so this keeps working if the Pi's `BaseHTTPServer` is ever
    replaced with something that speaks HTTP/1.1.
    """

    def __init__(self, config: Config, *,
                 swallowed: Callable[[str, BaseException], None] | None = None,
                 clock: Callable[[], float] = time.monotonic,
                 wall: Callable[[], float] = time.time,
                 ) -> None:
        #: TASK 113. The fetch handler returns an ERROR FetchResult, which the
        #: stage counts -- but the counter says "a fetch failed", not what it
        #: failed with, and a camera that has changed its failure mode reads the
        #: same as one that has not.
        self._swallowed = swallowed or no_swallow_recorder
        self._cfg = config
        host, port, path = _split_url(config.camera_url)
        self._host, self._port, self._path = host, port, path
        self._conn: http.client.HTTPConnection | None = None
        self._last_etag: str | None = None
        self._persistent: bool | None = None
        self._evidence: dict[str, Any] = {"probed": False}
        # ------------------------------------------------------- task 229
        #: THE SAME CLOCK `CameraHealth` TAKES, threaded from `HeadIngest` so
        #: the health window and the backoff are one domain. Same keyword, same
        #: `time.monotonic` default. A damper aged against the wrong clock is
        #: silently inert (CLAUDE.md, `told_silent`), and these two are read
        #: within one tick of each other.
        self._clock = clock
        #: TASK 229: THE WALL CLOCK IS INJECTABLE FOR ONE REASON -- so a test
        #: can prove `outage_since` was stamped when the outage OPENED and not
        #: when somebody read the row. With `time.time()` called directly there
        #: is no way to tell the two apart in a test: a fake monotonic clock
        #: can race ahead ninety seconds while the real wall clock barely
        #: moves, so an open-stamp and a read-stamp land within a millisecond
        #: of each other and no assertion separates them. `tick.py` already
        #: injects `wall=` into `RoomStage` and `ReplayClock` carries a
        #: `.wall()`, so this is the module family's own convention.
        self._wall = wall
        #: Consecutive FAILED ATTEMPTS, never incremented by a skipped tick.
        #: The schedule's exponent.
        self._fail_streak = 0
        #: The class the current outage is in, or None when there is no outage.
        self._fail_class: str | None = None
        #: The delay now in force, a gauge for the row. 0.0 outside an outage.
        self._backoff_s = 0.0
        #: The clock reading the next attempt is allowed at, or None.
        self._next_attempt_at: float | None = None
        #: The first failed attempt of the current outage, in `_clock`'s
        #: domain (for the LENGTH, which must grow) and as a wall ISO instant
        #: (for the ROW, which must not move).
        #:
        #: BOTH ARE STORED AT THE OPEN, AND THE SECOND ONE WENT AWAY AND CAME
        #: BACK -- the round trip is the lesson, so it is written down rather
        #: than quietly settled.
        #:
        #: It was first stamped here at the open. I removed it and derived the
        #: ISO at READ time (`_iso(time.time() - (now - since))`) to close a
        #: two-clock-domain complaint -- that a wall stamp beside a monotonic
        #: length made `since + seconds` a wrong instant under an injected
        #: clock. That derivation introduced a worse fault: `summary_row()` is
        #: read more than once and a derived instant cannot agree with itself,
        #: so `outage_since` differed by ONE MILLISECOND between two reads of
        #: one row. Caught by `test_the_counter_survives_a_summary_row_being_
        #: read_twice` under `make test-clock` at +400 days, where the epoch's
        #: larger float magnitude stopped the millisecond rounding landing the
        #: same way twice; at +0 both reads happened to round together and the
        #: tree was green.
        #:
        #: `CameraHealth` HAD THE ANSWER AND I TOOK HALF OF IT. Its
        #: `_fault_since_ts` uses the same expression, but `_recompute`
        #: computes it ONCE AT THE OUTAGE'S START AND STORES IT -- it returns
        #: early on `state == self._state`, and since brief 274 a change of
        #: fault KIND leaves it alone -- and `due_report()` returns the stored
        #: string.
        #: I copied the derivation and not the lifetime. It does not have this
        #: defect; nothing else in this module derives a published instant at
        #: read time (checked).
        #:
        #: AND `since + seconds` IS NOT AN INVARIANT OF THE ROW, which is the
        #: claim that pushed the first fix the wrong way. `since` is a wall
        #: instant and `seconds` a monotonic duration; they describe the same
        #: span and agree in production, where both clocks advance together,
        #: and they may disagree under an injected monotonic clock, which is a
        #: property of a test harness and not of the robot. No reader adds
        #: them -- the row's own `ts` is what says when it was written.
        self._outage_since: float | None = None
        self._outage_since_ts: str | None = None
        #: Attempts made and ticks declined during the current outage.
        self._outage_attempts = 0
        self._outage_skipped = 0
        #: Window counters, reset by `reset_window_counts()` when the summary
        #: row is written -- the same caller, the same instant and the same
        #: lifetime as `tick.WindowCounters`, which is what makes
        #: `attempts + skipped == ticks` true rather than nearly true.
        self._w_attempts = 0
        self._w_skipped = 0
        self._w_failures = 0
        #: The closing record, set on the first success after failures and
        #: TAKEN by the tick (swapped to None), never read: a per-event value
        #: that survives its event is consulted by an event it does not belong
        #: to (CLAUDE.md, the `_audio_run_id` rule).
        self._recovery: dict[str, Any] | None = None

    # ---- what the endpoint turned out to allow -----------------------------

    @property
    def connection_mode(self) -> str:
        """`persistent`, `per-frame`, or `unprobed` before the first response."""
        if self._persistent is None:
            return "unprobed"
        return "persistent" if self._persistent else "per-frame"

    @property
    def connection_evidence(self) -> dict[str, Any]:
        return dict(self._evidence)

    @property
    def last_etag(self) -> str | None:
        return self._last_etag

    # ---- the request -------------------------------------------------------

    # ---- task 229: the backoff's own reading ------------------------------

    def backoff_snapshot(self) -> dict[str, Any]:
        """The four GAUGES for `tick_summary.head_fetch`, read at write time.

        Separate from `window_counts()` because these are state and those are
        totals; `row_keys`' declaration says which is which, and mixing them
        silently on one object is the thing that note exists to prevent.
        """
        since = self._outage_since
        return {
            TICK_HEAD_BACKOFF_S: round(self._backoff_s, 3),
            TICK_HEAD_FAIL_CLASS: self._fail_class,
            #: THE STORED STAMP, NOT A DERIVATION. `summary_row()` is read
            #: more than once and a published instant that moves between two
            #: reads of one row is a lying row; `outage_s` beside it is an AGE
            #: and is derived, because an age is supposed to grow.
            TICK_HEAD_OUTAGE_SINCE: self._outage_since_ts,
            TICK_HEAD_OUTAGE_S: (None if since is None
                                 else round(max(0.0, self._clock() - since), 3)),
        }

    def window_counts(self) -> dict[str, Any]:
        """The three WINDOW counters. A PURE READ -- it resets nothing.

        IT WAS A TAKE AND THAT WAS A DEFECT, caught by 229's own replay arm
        against a tree whose unit arms were all green. `summary_row()` is a
        pure read of `WindowCounters` and has TWO callers --
        `write_summary()` and the replay's report assembly
        (`tick.py`'s `_replay`) -- and `run()`'s `finally` calls the first before the
        second. So a take inside `summary_row()` meant the replay's published
        report row read `attempts: 0, skipped: 0` over a run that attempted on
        every one of 370 and 682 ticks: the row lying about the replay in
        exactly the way this block's own note says it must not.
        
        The reset now lives in `reset_window_counts()`, called from
        `write_summary()` at the same instant and by the same caller that
        replaces `WindowCounters` -- which is where every other window counter
        on that row has always been reset. `summary_row()` is therefore
        idempotent for these three, like it is for `ticks` and `frames_*`, and
        `attempts + skipped == ticks` holds because one caller resets both at
        one instant.
        """
        return {
            TICK_HEAD_ATTEMPTS: self._w_attempts,
            TICK_HEAD_SKIPPED: self._w_skipped,
            TICK_HEAD_FAILURES: self._w_failures,
        }

    def reset_window_counts(self) -> None:
        """Start a new summary window. Called from `write_summary()` beside the
        `WindowCounters` replacement, never from a read."""
        self._w_attempts = self._w_skipped = self._w_failures = 0

    def take_recovery(self) -> dict[str, Any] | None:
        """The closing record, once, or None. Swapped to None on the way out.

        THIS ONE IS A TAKE AND STAYS ONE, and the difference from
        `window_counts` above is the lifetime, not a preference. A recovery is
        a ONE-SHOT EVENT with exactly one consumer -- `_publish`, called once
        per tick -- and a per-event value that survives its event is consulted
        by an event it does not belong to. The window counters are a STATE read
        by whoever asks, as often as they ask.
        """
        out, self._recovery = self._recovery, None
        return out

    @property
    def backoff_s(self) -> float:
        """The delay now in force. 0.0 when nothing is held back."""
        return self._backoff_s

    def _skipped_result(self, t0: float, recv_mono: float) -> FetchResult:
        """What a declined tick returns: a result, not an exception and not a
        frame. `error` names the class being held so a reader of the result
        knows WHY nothing was attempted, and `fetch_ms` is the real (near-zero)
        cost of deciding, because that is what the tick's `fetch` timing
        measured."""
        return FetchResult(
            kind=SKIPPED,
            error=self._fail_class,
            fetch_ms=(time.perf_counter() - t0) * 1000.0,
            recv_ts=utcnow(),
            recv_monotonic=recv_mono,
            connection_reused=False,
            arrived_at=time.time(),
        )

    def _note_failure(self, exc: BaseException) -> bool:
        """Record a failed attempt and arm the next one. Returns True if this
        is a TRANSITION worth a `swallowed_exception` row.

        Two transitions earn a row and nothing else does: the FIRST failure of
        an outage, and a failure whose CLASS differs from the one the outage
        has been in -- which is the sequence the live episode actually took
        (refused while the app was down, then unreachable once the Pi was
        powered off, with one reset at the hand-off). Without the second
        clause the 2026-10-19 episode would have written one row saying
        `refused` and nothing at all about the three minutes of unreachable
        that followed.
        """
        now = self._clock()
        fail_class = fetch_failure_class(exc)
        first = self._outage_since is None
        if first:
            self._outage_since = now
            #: STAMPED ONCE, HERE, AT THE OPEN. The pair is set together and a
            #: test asserts they are both set or both clear, because an
            #: `_outage_since` without its stamp would publish `outage_since`
            #: None through a live outage and read as "no outage".
            self._outage_since_ts = _iso(self._wall())
            self._outage_attempts = 0
            self._outage_skipped = 0
        changed = fail_class != self._fail_class
        if changed and not first:
            #: A CLASS CHANGE RESTARTS THE RAMP. The exponent was derived under
            #: the other class and the other ceiling, so carrying it forward
            #: mixes two schedules: on the live episode it would have taken a
            #: streak of 10 refused failures straight to the unreachable
            #: ceiling, 30 s, with no quick attempts at all -- and in the other
            #: direction (a powered-off Pi coming back with its app still down)
            #: it would hold a 30 s wait over a head that is answering again.
            #: The class change is itself new information; it costs a handful
            #: of cheap attempts and buys each class its own ramp.
            self._fail_streak = 0
        self._fail_class = fail_class
        self._fail_streak += 1
        self._outage_attempts += 1
        self._backoff_s = head_backoff_next(self._fail_streak, fail_class)
        self._next_attempt_at = now + self._backoff_s
        return first or changed

    def _note_success(self) -> None:
        """Clear the backoff and, if an outage was running, leave its record.

        The record is LEFT rather than written: this object holds no ledger,
        and `tick.py:_publish` is where every other transition row in this
        module is written (`camera_fault`, `camera_recovered`), so the closing
        row goes out from the same place and in the same order as its sibling.
        """
        if self._outage_since is not None:
            self._recovery = {
                HEAD_FETCH_CLASS: self._fail_class,
                HEAD_FETCH_SINCE: self._outage_since_ts,
                HEAD_FETCH_SECONDS: round(
                    max(0.0, self._clock() - self._outage_since), 3),
                HEAD_FETCH_ATTEMPTS: self._outage_attempts,
                HEAD_FETCH_SKIPPED: self._outage_skipped,
            }
        self._fail_streak = 0
        self._fail_class = None
        self._backoff_s = 0.0
        self._next_attempt_at = None
        self._outage_since = None
        self._outage_since_ts = None
        self._outage_attempts = 0
        self._outage_skipped = 0

    # ---- the request -------------------------------------------------------

    def fetch(self) -> FetchResult:
        t0 = time.perf_counter()
        recv_mono = time.monotonic()
        # TASK 229: THE DECISION IS TAKEN BEFORE THE ATTEMPT, and returns at
        # once. Never a sleep: `poll()` runs inside the single-threaded tick
        # ahead of eleven other stages (see the backoff constants' note).
        if self._next_attempt_at is not None and self._clock() < self._next_attempt_at:
            self._w_skipped += 1
            self._outage_skipped += 1
            return self._skipped_result(t0, recv_mono)
        self._w_attempts += 1
        reused = self._conn is not None
        try:
            if self._conn is None:
                self._conn = http.client.HTTPConnection(
                    self._host, self._port, timeout=self._cfg.timeout_s
                )
            headers = {"Accept": "image/jpeg", "Connection": "keep-alive"}
            if self._last_etag:
                headers["If-None-Match"] = self._last_etag
            self._conn.request("GET", self._path, headers=headers)
            local_port = self._conn.sock.getsockname()[1] if self._conn.sock else None
            resp = self._conn.getresponse()
            body = resp.read()
        except Exception as exc:  # noqa: BLE001 -- a failed pull is a result
            self._w_failures += 1
            # TASK 229: ONE ROW PER TRANSITION, never one per attempt. 38,969
            # rows at this site all-time said the same thing; this says it on
            # the edge and leaves the rest to the counter.
            if self._note_failure(exc):
                self._swallowed(SWALLOWED_SITE_HEAD_FETCH, exc)
            self._drop()
            return FetchResult(
                kind=ERROR,
                error=f"{type(exc).__name__}: {exc}",
                fetch_ms=(time.perf_counter() - t0) * 1000.0,
                recv_ts=utcnow(),
                recv_monotonic=recv_mono,
                connection_reused=reused,
                arrived_at=time.time(),
            )

        # TASK 229: THE ATTEMPT COMPLETED, so the backoff is cleared and an
        # outage that was running leaves its closing record. "Completed" and
        # not "carried a frame": a 503 and a 304 are the app ANSWERING, which
        # is what the fetch's backoff is about -- a camera with no frame is
        # `CameraHealth`'s business and has its own rows.
        self._note_success()
        self._note_connection(resp, local_port)
        if resp.will_close or not self._persistent:
            self._drop()

        version = f"HTTP/{resp.version // 10}.{resp.version % 10}"
        ms = (time.perf_counter() - t0) * 1000.0
        result = FetchResult(
            status=resp.status,
            fetch_ms=ms,
            recv_ts=utcnow(),
            recv_monotonic=recv_mono,
            http_version=version,
            connection_reused=reused and self._persistent is True,
            kind=ERROR,
            arrived_at=time.time(),
        )
        read_frame_headers(resp.headers, result)

        if resp.status == 304:
            result.kind = UNCHANGED
            result.etag = self._last_etag
            result.salt, result.seq = parse_etag(self._last_etag)
            return result
        if resp.status == 503:
            # "no camera frame available" -- the app is up, the pipeline is not.
            result.kind = DARK
            return result
        if resp.status != 200:
            result.error = f"HTTP {resp.status}"
            return result

        etag = resp.headers.get("ETag")
        result.etag = etag
        result.salt, result.seq = parse_etag(etag)
        result.payload = body
        # A byte-identical repeat with no ETag change is unchanged, the same
        # bargain RRRobot made (rules 10, "Fetch pipeline"). With an ETag the
        # comparison is the ETag's, which is cheaper and is the encoder's own
        # opinion about whether this is a new capture.
        if etag and etag == self._last_etag:
            result.kind = UNCHANGED
        else:
            result.kind = FRESH
            self._last_etag = etag or self._last_etag
        return result

    def close(self) -> None:
        self._drop()

    # ---- internals ---------------------------------------------------------

    def _note_connection(self, resp: http.client.HTTPResponse, local_port: int | None) -> None:
        if self._evidence.get("probed"):
            if local_port is not None:
                seen = self._evidence.setdefault("local_ports", [])
                if len(seen) < 8 and local_port not in seen:
                    seen.append(local_port)
            return
        persistent = resp.version >= 11 and not resp.will_close
        self._persistent = persistent
        self._evidence = {
            "probed": True,
            "at": utcnow(),
            "http_version": f"HTTP/{resp.version // 10}.{resp.version % 10}",
            "server": resp.headers.get("Server"),
            "will_close": bool(resp.will_close),
            "connection_header": resp.headers.get("Connection"),
            "mode": "persistent" if persistent else "per-frame",
            "local_ports": [local_port] if local_port is not None else [],
            "note": (
                "asked for HTTP/1.1 keep-alive; the endpoint's own response decides. "
                "See bench/31/gx10-1/http-persistence.json for the standalone probe."
            ),
        }
        log.info(
            "head camera: %s connection (%s, Server: %s, will_close=%s)",
            self._evidence["mode"], self._evidence["http_version"],
            self._evidence["server"], self._evidence["will_close"],
        )

    def _drop(self) -> None:
        if self._conn is not None:
            try:
                self._conn.close()
            except Exception:  # noqa: BLE001
                pass
            self._conn = None


def _split_url(url: str) -> tuple[str, int, str]:
    from urllib.parse import urlsplit

    parts = urlsplit(url)
    if parts.scheme != "http":
        raise ValueError(f"only http is supported for the camera pull, got {parts.scheme!r}")
    path = parts.path or "/"
    if parts.query:
        path += "?" + parts.query
    return parts.hostname or "", parts.port or 80, path


# -------------------------------------------------------------------- frames


@dataclass
class Frame:
    """One decoded frame. The brief: the Pi's ETag, the receive and decode time."""

    etag: str | None
    seq: int | None
    salt: str | None
    recv_ts: str                 # UTC ISO 8601 ms, when the body finished arriving
    recv_monotonic: float        # the same instant on the monotonic clock
    fetch_ms: float
    decode_ms: float
    bytes_len: int
    image: Any = None
    decoder: str = "none"
    #: TASK 38 PART E.1. `X-Frame-Age-Ms` from the shell (`body/shell/httpapi.py`),
    #: a DURATION with both ends on the Pi's clock, and the gx10-1 `time.time()`
    #: instant this reply was in hand. Together they give contract 4.10.1's
    #: `frame_ts` WITHOUT crossing a clock domain: `arrived_at - age/1000` is a
    #: subtraction inside one host. `None` against the old app, which serves no
    #: such header (results 31 C.5.2: six headers, none a clock).
    frame_age_ms: float | None = None
    arrived_at: float = 0.0
    #: TASK 42 PART B, AND IT IS THE ONE SEAM THE SEV DETECTOR NEEDED.
    #: The JPEG exactly as the shell served it. Until now this object kept the
    #: DECODED frame and threw the bytes away -- `bytes_len` was all that
    #: survived of `FetchResult.payload` -- so "the last N seconds of frames"
    #: was unanswerable inside this process (results 42 A.2; the old app's
    #: dossier asked the same question of its own daemon and also answered
    #: **no**). Keeping them costs ONE frame's worth of bytes here, about
    #: 235 KB (results 38 window 4, quoted at the top of this file), because
    #: there is exactly one `_last_frame`; the rolling window and its 2 Hz
    #: decimation belong to `sev.ClipBuffer`, which is the consumer that knows
    #: how long it needs them for. Holding the DECODED frame for the same
    #: window would be 697 MiB, which is the arithmetic that made this the
    #: field rather than a second decode buffer.
    #:
    #: NOT ON `as_dict()`: that goes into a log line and onto rows.
    payload: bytes | None = None

    def as_dict(self) -> dict[str, Any]:
        return {
            "etag": self.etag, "seq": self.seq, "recv_ts": self.recv_ts,
            "fetch_ms": round(self.fetch_ms, 3), "decode_ms": round(self.decode_ms, 3),
            "bytes": self.bytes_len, "decoder": self.decoder,
            "frame_age_ms": (None if self.frame_age_ms is None
                             else round(self.frame_age_ms, 3)),
        }


#: The camera's four states, in the order of how bad they are.
CAMERA_OK, CAMERA_FROZEN, CAMERA_DARK, CAMERA_ERROR = "ok", "frozen", "dark", "error"


@dataclass
class FrameSlot:
    """What the tick hands every stage, every tick, fault or no fault.

    THIS IS CAVEAT 8'S FIX AND IT IS A STATE, NOT A LOG ROW. The old service
    early-returned on 304 and never aged a track, so a camera frozen on one
    frame kept everyone present. Here every stage is called on every tick with
    `fresh=False` and a real `age_s`, so Part B's tracker ages a frozen camera
    exactly as it ages a dark one.
    """

    frame: Frame | None          # the last DECODED frame, fresh or not
    fresh: bool                  # a new ETag arrived and was decoded THIS tick
    age_s: float                 # seconds since the last fresh frame; inf if never
    camera: str                  # ok | frozen | dark | error
    camera_ok: bool
    dark_s: float
    frozen_s: float
    #: TASK 38 PART E.1, and they are the LAST FRESH FRAME's, not this tick's.
    #: `perception/gaze.py` builds contract 4.10.1's `frame_ts` from them and
    #: only ever on a fresh tick, so a stale tick carrying the previous frame's
    #: stamps cannot mint a timestamp for a frame that did not arrive. `None`
    #: for `frame_age_ms` means the server served no `X-Frame-Age-Ms` -- the
    #: old app, every time -- and `gaze.py` counts those frames separately
    #: rather than pretending the arrival was the capture.
    frame_age_ms: float | None = None
    frame_arrived_at: float | None = None


# --------------------------------------------------------------- the fault line


@dataclass
class Fault:
    """A fault the tick should report. `state` is the ledger row's `state`."""

    state: str
    since: float                 # monotonic
    since_ts: str                # UTC ISO 8601
    seconds: float
    detail: dict[str, Any] = field(default_factory=dict)


class CameraHealth:
    """Dark, frozen, or fine -- and the ledger cadence for saying so.

    Two fault lines, never merged, because they have different causes and
    different fixes:

      * **dark** -- HTTP 503. The app is answering and has no frame. This is
        the fourteen-hour fault of 2026-09-11, and it is what the daemon's
        `restart-current-app` fixes.
      * **frozen** -- 200/304 with the encoder's sequence standing still for
        `frozen_after_s`. Caveat 8's fault: a healthy socket serving one dead
        frame. A restart is NOT automatically the fix here and this class does
        not ask for one.

    `error` (the transport: the link, a timeout) is a third row and is never
    merged with a 503 -- `docs/tasks/31-head-perception-slice-1.md`: "exit 28,
    the link; a 503 is the camera; two rows, never merged".
    """

    def __init__(self, config: Config, *, clock: Callable[[], float] = time.monotonic) -> None:
        self._cfg = config
        self._clock = clock
        self.last_fresh_mono: float | None = None
        self.last_fresh_ts: str | None = None
        self.last_fresh_etag: str | None = None
        self.last_fresh_seq: int | None = None
        self._dark_since: float | None = None
        self._error_since: float | None = None
        self._state: str = CAMERA_OK
        self._fault_since: float | None = None
        self._fault_since_ts: str | None = None
        self._last_report: float | None = None
        self._consecutive = 0
        self._last_status: int | None = None
        self._last_error: str | None = None

    # ---- reading -----------------------------------------------------------

    @property
    def state(self) -> str:
        return self._state

    @property
    def dark_s(self) -> float:
        if self._dark_since is None:
            return 0.0
        return max(0.0, self._clock() - self._dark_since)

    @property
    def frozen_s(self) -> float:
        """Seconds since the last NEW frame. 0 before the first frame ever."""
        if self.last_fresh_mono is None:
            return 0.0
        return max(0.0, self._clock() - self.last_fresh_mono)

    @property
    def age_s(self) -> float:
        if self.last_fresh_mono is None:
            return float("inf")
        return max(0.0, self._clock() - self.last_fresh_mono)

    @property
    def fault_s(self) -> float:
        """How long the STANDING OUTAGE has run, and 0.0 while the camera is ok.

        BRIEF 275 NEEDED THIS AND IT IS THE SAME QUANTITY THE FAULT ROW
        ALREADY CARRIES. `due_report` publishes `max(0.0, now - since)` as
        `camera_fault.$.seconds` off this same `_fault_since` (`seconds=` in
        `due_report`, forty lines below), and 275's bound was measured against
        exactly that quantity -- `camera_recovered.$.at` minus
        `camera_fault.$.since` over the 47 outages. So the ladder reads the
        outage's age HERE rather than re-deriving it, and `due_report` is left
        untouched: one `_fault_since`, two readers, no second formula.

        IT IS NOT `age_s` AND THE DIFFERENCE IS `dark_after_s`. `age_s` is
        seconds since the last NEW frame and starts moving immediately;
        `_fault_since` is where `_recompute` decided a fault had begun, which
        is 15 s of evidence later and is the `$.since` every row in the census
        is grouped by. A ladder armed on `age_s` would fire 15 s early against
        a bound measured on this one.
        """
        if self._fault_since is None:
            return 0.0
        return max(0.0, self._clock() - self._fault_since)

    @property
    def fault_since_ts(self) -> str | None:
        """The standing outage's `$.since`, the store-contract stamp, or None.

        The same string `due_report` puts on `camera_fault.$.since` and
        `tick.py:_publish` keeps in `_fault_started_ts` across kind changes
        (brief 274 step 1's other half). None means no outage is open -- never
        a stamp standing in for one.
        """
        return self._fault_since_ts

    @property
    def camera_ok(self) -> bool:
        """`state.room_now.camera_ok`, and it means what its readers assumed.

        Rules 13: the brain's gate reads `camera_ok` off `state.room_now`.
        RRRobot computed it as `dark_s < 15` over fetch failures alone, which
        is caveat 8's blindness. Here it is false for a dark camera AND for a
        frozen one, on the same 15 s horizon: a new frame within 15 s.
        """
        return self._state == CAMERA_OK

    # ---- writing -----------------------------------------------------------

    def observe(self, result: FetchResult) -> None:
        now = self._clock()
        if result.kind == FRESH:
            self.last_fresh_mono = now
            self.last_fresh_ts = result.recv_ts
            self.last_fresh_etag = result.etag
            self.last_fresh_seq = result.seq
            self._dark_since = None
            self._error_since = None
            self._consecutive = 0
        elif result.kind == DARK:
            if self._dark_since is None:
                self._dark_since = now
            self._error_since = None
            self._consecutive += 1
            self._last_status = result.status
        elif result.kind == ERROR:
            if self._error_since is None:
                self._error_since = now
            self._dark_since = None
            self._consecutive += 1
            self._last_error = result.error
            self._last_status = result.status
        elif result.kind == SKIPPED:
            # TASK 229, AND THIS BRANCH IS LOAD-BEARING. A tick the backoff
            # declined is NOT an observation: nothing was asked, so nothing
            # was learned. Every field is left exactly as it was and
            # `_recompute` is still called below, so the state goes on ageing
            # toward `CAMERA_ERROR` on the clock while we stop probing --
            # which is the truth: the camera IS in error, we are simply not
            # asking it again this tick. `fresh=False` below holds the standing
            # fault, so a declined tick cannot end an outage either.
            #
            # WITHOUT THIS BRANCH A DEAD CAMERA READS HEALTHY. `SKIPPED` would
            # fall to the `else` below, which is UNCHANGED's branch: it clears
            # `_error_since`, zeroes `_consecutive`, and `_recompute` then
            # finds no fault and publishes `camera_ok` true with the head
            # switched off. The free zero, manufactured by the fix.
            #
            # And `_consecutive` is deliberately NOT incremented: it reaches a
            # reader as `camera_fault.detail.consecutive`, where it means
            # consecutive FAILURES, and counting non-attempts there is a
            # counter changing meaning under its own name.
            pass
        else:  # UNCHANGED: the socket is healthy; only the encoder is silent.
            self._dark_since = None
            self._error_since = None
            self._consecutive = 0
        self._recompute(now, fresh=result.kind == FRESH)

    def _recompute(self, now: float, *, fresh: bool) -> None:
        """Pick the state. Dark beats error beats frozen; anything else is ok.

        Each fault needs its own window to have elapsed: a single 503 between
        good frames is a hiccup, not a dark camera, and the same 15 s horizon
        RRRobot used for `camera_ok` is the grace for all three.

        **Frozen requires that nothing else is wrong.** A camera going dark
        also stops producing new frames, so without this a dark camera would
        be called frozen for the one tick between the two windows elapsing --
        a fault row naming the wrong fault, which is exactly the confusion this
        class exists to end. Frozen means a healthy 200/304 underneath and
        only the encoder standing still.

        **AND `CAMERA_OK` IS REACHED ONLY BY A FRESH FRAME, WHICH IS BRIEF
        274 STEP 1.** The three windows above are what makes a fault, and
        `CAMERA_OK` at the top is the initialiser for "no window has elapsed".
        That initialiser is the right answer on the way INTO a fault and the
        wrong one on the way out: a transition between two failure KINDS
        starts the new kind's window at `now` and clears the old kind's, so
        for the 15 s until the new window elapses all three branches are
        unavailable and the state fell through to `CAMERA_OK` -- which
        `tick.py:_publish` reads as "the camera came back" and writes a
        `camera_recovered` row carrying the FROZEN frame's `etag` and `seq`,
        because `last_fresh_etag`/`last_fresh_seq` are only ever assigned in
        `observe`'s FRESH branch. Re-derived on the live store 2026-10-25 06:59Z over
        all 39 closed outages, each `camera_recovered` row joined to the last
        `camera_fault` row of its own `since` and the row's `$.etag` compared
        with that row's `$.last_etag` -- a frozen identity, or both ABSENT with
        `$.last_fresh_ts` ABSENT too, means no FRESH observation happened
        between `since` and `at`: **26 false, 13 real, 0 undetermined**,
        `error` 18/13, `frozen` 4/0, `dark` 4/0, 39 of 39 joined. So a fault,
        once entered, is HELD until a
        FRESH frame is observed, and `fresh` is the one thing only the caller
        knows. It has no default: a new caller must say which it is, because a
        wrong `False` holds a fault for ever and a wrong `True` re-opens this
        defect.
        """
        state, since = CAMERA_OK, None
        if self._dark_since is not None and (now - self._dark_since) >= self._cfg.dark_after_s:
            state, since = CAMERA_DARK, self._dark_since
        elif self._error_since is not None and (now - self._error_since) >= self._cfg.dark_after_s:
            state, since = CAMERA_ERROR, self._error_since
        elif (
            self.last_fresh_mono is not None
            and self._dark_since is None
            and self._error_since is None
            and (now - self.last_fresh_mono) >= self._cfg.frozen_after_s
        ):
            # A 304 streak with a healthy 200 underneath is a FROZEN camera and
            # is not the same fault as a dark one (caveat 8).
            state, since = CAMERA_FROZEN, self.last_fresh_mono
        if state == CAMERA_OK and self._state != CAMERA_OK and not fresh:
            # The standing fault is held, with its own `_fault_since` and its
            # own report cadence, until a frame actually arrives. The camera's
            # KIND of fault may be wrong for these 15 s -- an `error` row while
            # the app has started answering 503 -- and that is the lesser of
            # the two, because the alternative is a row saying the camera is
            # well while no frame has arrived since `since`.
            return
        if state == self._state:
            return
        was, self._state = self._state, state
        #: AND `since` ADVANCES ONLY ON LEAVING `ok`, WHICH IS THE OTHER HALF
        #: OF STEP 1. `$.since` is the writer's own grouping key for an outage
        #: -- `tick.py:_publish` keeps `_fault_started_ts` across kind changes
        #: and `camera_recovered` closes exactly one `since` -- so a kind
        #: change that re-anchored it would leave the second `since` with no
        #: closing row for ever, and the console's join would read a WELL
        #: camera as open and then stale. Before step 1 the false recovery hid
        #: this by closing each kind separately. `mind/soma` already keeps this
        #: rule for the same reason (rule 87, "the ok re-anchor happens only on
        #: leaving ok"); the per-kind clocks stay available on the row as
        #: `dark_s` and `frozen_s`, so nothing that wanted the current kind's
        #: age has to read `since` for it.
        if was == CAMERA_OK:
            self._fault_since = since
            self._fault_since_ts = (None if since is None
                                    else _iso(time.time() - (now - since)))
        elif state == CAMERA_OK:
            self._fault_since = None
            self._fault_since_ts = None
        self._last_report = None

    # ---- the ledger cadence ------------------------------------------------

    def due_report(self) -> Fault | None:
        """The fault to report now, or None. Every `fault_report_every_s`.

        Returns a row the first time a fault is seen and then once per cadence
        while it lasts; nothing at all while the camera is fine.
        """
        if self._state == CAMERA_OK:
            return None
        now = self._clock()
        if self._last_report is not None and (now - self._last_report) < (
            self._cfg.fault_report_every_s
        ):
            return None
        self._last_report = now
        since = self._fault_since if self._fault_since is not None else now
        return Fault(
            state=self._state,
            since=since,
            since_ts=self._fault_since_ts or utcnow(),
            seconds=max(0.0, now - since),
            detail={
                "dark_s": round(self.dark_s, 3),
                "frozen_s": round(self.frozen_s, 3),
                "last_fresh_ts": self.last_fresh_ts,
                "last_etag": self.last_fresh_etag,
                "last_seq": self.last_fresh_seq,
                "consecutive": self._consecutive,
                "http_status": self._last_status,
                "error": self._last_error,
            },
        )


# --------------------------------------------------- the restart, and its gate


class RestartBlocked(RuntimeError):
    """The dev/test gate refused the POST. Never caught and never bypassed."""


def under_test() -> bool:
    """Is this process a test run? Deliberately generous, deliberately unlift-able.

    Three independent signals, any of which is enough:
      * `PYTEST_CURRENT_TEST` -- set by pytest around every test it runs;
      * `pytest` imported into this interpreter at all;
      * argv[0] is a pytest entry point.

    No environment variable turns this off. That is the point: the brief asks
    that a dev or test run *cannot* issue the restart POST, and a gate a test
    can arm is not that gate.
    """
    if os.environ.get("PYTEST_CURRENT_TEST"):
        return True
    if "pytest" in sys.modules:
        return True
    argv0 = os.path.basename(sys.argv[0] or "")
    return argv0 in {"pytest", "py.test", "_jb_pytest_runner.py"}


def restart_block_reason() -> str | None:
    """Why the restart POST must not be issued now, or None if it may be.

    Checked immediately before the request, not at construction: a long-running
    process must not carry an arming decision taken minutes earlier.
    """
    if under_test():
        return (
            "this is a test run (pytest); the restart POST is never issued from one, "
            "and no environment variable lifts this"
        )
    if not _env_flag(ARM_ENV):
        raw = os.environ.get(ARM_ENV)
        how = "is not set" if raw is None else f"is set to {raw.strip()!r}, which is not a yes"
        return (
            f"{ARM_ENV} {how}; the restart POST is armed only by the deployed "
            "unit's env file (deploy/perception.service)"
        )
    return None


class IdleProbe(Protocol):
    def idle(self) -> tuple[bool, str]:
        """(is the robot idle, why)."""


class NeverIdle:
    """The default when nothing can answer: the robot is never assumed idle.

    A restart that cannot be proved safe is not issued. The brief's condition is
    "no run in flight, nothing speaking"; with no store socket there is no way
    to know either, and guessing would interrupt Ryan mid-sentence.
    """

    def idle(self) -> tuple[bool, str]:
        return False, "no idle probe: the robot cannot be shown to be idle"


# ---------------------------------- the run-state facts, shared with gist.py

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


class StoreIdleProbe:
    """Idle from the store: no run in flight, and no reply still unspoken.

    Reads only. `runs.state` is `REWRITE-PLAN.md` 6.1's machine, whose
    non-terminal states are PENDING and STREAMING (`docs/contracts/store.md`);
    a `turns` row whose `speech_outcome` is still null is a reply whose audio
    has not ended (migration 0009, `set_speech_outcome`), which is the closest
    the store gets to "nothing speaking".

    Takes a `query(table, where=..., order=..., limit=...)` callable so the
    socket client, an in-process `Store` and a test stub all fit.
    """

    #: A reply that has been unspoken for longer than this is a lost
    #: annotation, not a robot still talking. Task 21 Part B: `audio.end`
    #: arrives seconds after the row lands, not minutes.
    UNSPOKEN_GRACE_S = 120.0

    def __init__(self, query: Callable[..., list[dict]], *,
                 now: Callable[[], float] = time.time,
                 swallowed: Callable[[str, BaseException], None] | None = None,
                 ) -> None:
        #: TASK 113: injected; this probe holds no store of its own.
        self._swallowed = swallowed or no_swallow_recorder
        self._query = query
        self._now = now

    def idle(self) -> tuple[bool, str]:
        # TASK 36 PART L: THE STATE OF A RUN IS THE STATE ON ITS NEWEST ROW.
        #
        # This asked `where={"state": ["PENDING", "STREAMING"]}, order="id
        # desc", limit=1` -- the newest row that is PENDING or STREAMING, which
        # in an APPEND-ONLY table (`schema.sql`, one row per transition) is the
        # newest such row EVER WRITTEN. On this box that is `r4e0bc08f7c53` at
        # 2026-09-13T21:40:25.483Z, a run that reached FINAL 462 ms later; the
        # probe answered "a run is in flight" for it, and would have for ever.
        #
        # Measured before the fix, 2026-09-13: over **2503 runs, ZERO have a
        # non-terminal newest row** (`WITH newest AS (SELECT run_id, state,
        # ROW_NUMBER() OVER (PARTITION BY run_id ORDER BY id DESC) rn FROM runs)
        # SELECT COUNT(*), SUM(state IN ('PENDING','STREAMING')) FROM newest
        # WHERE rn=1`), and yet the old query returned a row. So this has
        # answered "not idle" since the first run of its life, and
        # `AppRestarter`'s idle gate -- one of the four conditions on the
        # camera self-heal -- HAS NEVER PASSED. Found by task 36 Part B while
        # building the gist's own speaking-or-queued check, which does not copy
        # the shape (`gist.SpeechProbe.busy`, and its docstring says why).
        #
        # The window, the row limit and the two state sets are the constants
        # above, which `gist.py` imports from here: one question, one spelling.
        try:
            rows = self._query("runs",
                               where={"ts": {">=": _iso(self._now() - RUN_LOOKBACK_S)}},
                               order="id desc", limit=RUN_ROWS_LIMIT) or []
        except Exception as exc:  # noqa: BLE001 -- unknown is not idle
            # TASK 113: "not assumed idle" is the SAFE answer and a silent one.
            # A store that has been raising for an hour looks exactly like a
            # robot that has been busy for an hour.
            self._swallowed(SWALLOWED_SITE_HEAD_IDLE_RUNS, exc)
            return False, f"runs query failed ({type(exc).__name__}); not assumed idle"
        seen: set[Any] = set()
        for row in rows:                    # newest first, so the first row per
            run_id = row.get("run_id")      # run_id IS that run's newest row
            if run_id in seen:
                continue
            seen.add(run_id)
            if row.get("state") in RUN_LIVE:
                return False, f"a run is in flight ({run_id})"
        try:
            recent = self._query(
                "turns", where={"role": "assistant"}, order="id desc", limit=5
            )
        except Exception as exc:  # noqa: BLE001
            self._swallowed(SWALLOWED_SITE_HEAD_IDLE_TURNS, exc)
            return False, f"turns query failed ({type(exc).__name__}); not assumed idle"
        for row in recent:
            if row.get("speech_outcome") is not None:
                continue
            age = _age_s(row.get("ts"), self._now())
            if age is not None and age <= self.UNSPOKEN_GRACE_S:
                return False, "a reply is still speaking (turn has no speech_outcome)"
        return True, "no run in flight, nothing speaking"


def _age_s(ts: str | None, now: float) -> float | None:
    if not ts:
        return None
    try:
        when = _dt.datetime.fromisoformat(ts.replace("Z", "+00:00"))
    except ValueError:
        return None
    return now - when.timestamp()


@dataclass
class RestartOutcome:
    requested: bool
    why: str
    at: str
    status: int | None = None
    error: str | None = None
    next_allowed_at: str | None = None

    def as_dict(self) -> dict[str, Any]:
        return {
            "requested": self.requested, "why": self.why, "at": self.at,
            "status": self.status, "error": self.error,
            "next_allowed_at": self.next_allowed_at,
        }


class AppRestarter:
    """One `POST /api/apps/restart-current-app`, at most, per cooldown.

    The same command that closed the fourteen-hour hole by hand in 51 s on
    2026-09-11 at 23:02:42Z (`docs/results/30-voice-gateway-morning-faults.md`).
    Four conditions, all required, checked in this order so the *first* thing
    that stops it is what gets recorded:

      1. the camera has been dark (503, not a transport error) continuously for
         `restart_after_dark_s`;
      2. the robot is idle -- no run in flight, nothing speaking;
      3. the cooldown has expired (`restart_cooldown_s`, one hour);
      4. `restart_block_reason()` is None -- the dev/test gate.

    (4) is deliberately last, so a blocked dev run still records "this is where
    a restart would have fired", which dates the fault the Pi's absent log
    cannot.

    RETIRED AS AN ACTION FOR THE THIN SHELL -- task 40 C.1, decided
    2026-09-17. The POST is not to be armed against the shell again without a
    new decision, and these are the three reasons, recorded here because this
    is where someone stands when they are about to turn it on:

      * **The shell reports its own camera fault** (task 38) on `/status`, so
        an outside observer is no longer the only witness that the camera is
        dark.
      * **`restart-current-app` answers 400 for ever once an app is DONE**
        (results 37 B.1.7), so this POST can act only while the shell is
        alive -- which is precisely the case the shell can already report on
        itself. It cannot reach the failure it would be most wanted for.
      * **The one time it fired, the instrument recorded the request's
        failure and not the action's outcome.** Its entire operational
        history is `app_restart_requested` at 2026-09-14T17:59:54.085Z, with
        `status: None` and `error: TimeoutError: timed out`. The camera went
        healthy 46.9 s later, which is consistent with results 37 C.9's ~29 s
        device reopen and is not evidence of it; the Pi's own journal would
        settle it and does not reach back that far. **A self-heal that cannot
        tell whether it healed is not a safety net -- it is a thing that has
        to be re-verified every time it is trusted.**

    WHAT IS KEPT, AND IT IS THE HALF THAT HAS ALWAYS WORKED: the detection.
    `CameraHealth` still goes DARK, `camera_fault` rows are still written
    every `FAULT_REPORT_EVERY_S`, and the state still reaches `/health` and
    the console. Retiring the actuator does not retire the alarm.

    `consider()` also still runs, and it records its suppressions FOR A DARK
    CAMERA ONLY, which is deliberate and not an oversight: a row saying "this
    is where a restart would have fired" is dated evidence, and it is evidence
    the Pi does not keep -- when this was written the daemon journal's oldest
    entry was 2026-09-15T17:23:01+01:00, about a day and a half.

    **AND THE SENTENCE USED TO SAY MORE THAN THE METHOD DOES** (brief 280's
    amendment of 2026-10-25 11:02Z; corrected here). It read "still records its
    suppressions" with no scope word, which reads as "on any fault". The first
    thing `consider()` does is `if health.state != CAMERA_DARK: return None` --
    before any suppression is recorded -- so a FROZEN or ERROR fault produces no
    row from this class at all, and a reader who went looking for dated evidence
    of a frozen camera here found nothing and had no way to tell that from
    "nothing happened". The frozen and error paths are brief 275's camera ladder
    (`camera_recovery.py`), which fills that hole; this class is the dark one.

    NOTHING IN THE CODE PATH CHANGES for this decision, because the POST has
    never been on by default: `ARM_ENV` must say yes, `under_test()` refuses
    it outright, and `tests/deploy/test_perception_unit.py` binds the deployed
    env to `PERCEPTION_ALLOW_APP_RESTART=0`. Retirement is the reason being
    written down next to the switch, so that the next person to reach for it
    reads why it was left alone rather than rediscovering the timeout.
    """

    def __init__(
        self,
        config: Config,
        idle: IdleProbe | None = None,
        *,
        clock: Callable[[], float] = time.monotonic,
        opener: Callable[[str, float], tuple[int | None, str | None]] | None = None,
    ) -> None:
        self._cfg = config
        self._idle = idle or NeverIdle()
        self._clock = clock
        self._opener = opener or _post
        self._last_request: float | None = None

    @property
    def url(self) -> str:
        return self._cfg.daemon_base.rstrip("/") + RESTART_ROUTE

    def consider(self, health: CameraHealth) -> RestartOutcome | None:
        """Decide, and act if every condition holds. None means "not yet".

        Returns a non-None outcome whenever the *dark* condition is met, so a
        refusal is recorded as well as a request.
        """
        if health.state != CAMERA_DARK:
            return None
        if health.dark_s < self._cfg.restart_after_dark_s:
            return None
        now = self._clock()
        if self._last_request is not None and (
            now - self._last_request
        ) < self._cfg.restart_cooldown_s:
            left = self._cfg.restart_cooldown_s - (now - self._last_request)
            return RestartOutcome(
                requested=False,
                why=f"cooldown: {left:.0f} s left of {self._cfg.restart_cooldown_s:.0f} s",
                at=utcnow(),
            )
        is_idle, why_idle = self._idle.idle()
        if not is_idle:
            return RestartOutcome(requested=False, why=f"robot not idle: {why_idle}", at=utcnow())
        blocked = restart_block_reason()
        if blocked is not None:
            return RestartOutcome(requested=False, why=f"blocked: {blocked}", at=utcnow())
        return self._issue(now, why_idle)

    def _issue(self, now: float, why_idle: str) -> RestartOutcome:
        # Re-checked here, one statement before the socket is opened, because
        # this is the only line in the module that changes the robot.
        blocked = restart_block_reason()
        if blocked is not None:
            raise RestartBlocked(blocked)
        self._last_request = now
        status, error = self._opener(self.url, self._cfg.timeout_s)
        log.warning(
            "head camera dark %.0f s and the robot is idle: requested %s -> %s%s",
            self._cfg.restart_after_dark_s, self.url, status, f" ({error})" if error else "",
        )
        return RestartOutcome(
            requested=True,
            why=f"camera dark >= {self._cfg.restart_after_dark_s:.0f} s; {why_idle}",
            at=utcnow(),
            status=status,
            error=error,
            next_allowed_at=_iso(time.time() + self._cfg.restart_cooldown_s),
        )


def _post(url: str, timeout: float) -> tuple[int | None, str | None]:
    """The one request in this package that is not a GET."""
    req = urllib.request.Request(url, data=b"", method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            resp.read()
            return resp.status, None
    except urllib.error.HTTPError as exc:
        return exc.code, f"HTTPError: {exc.reason}"
    except (TimeoutError, urllib.error.URLError, OSError) as exc:
        return None, f"{type(exc).__name__}: {exc}"


# ------------------------------------------------------------------- ingest


class HeadIngest:
    """Fetch, decode, and the camera's health -- one `poll()` per tick.

    Holds no loop and no clock of its own beyond the health window; `tick.py`
    owns the cadence. `poll()` always returns a `FrameSlot`, fault or no fault,
    because a stage that is not called cannot age a track (caveat 8).
    """

    def __init__(
        self,
        config: Config | None = None,
        *,
        fetcher: HeadFetcher | None = None,
        decoder: Decoder | None = None,
        clock: Callable[[], float] = time.monotonic,
        wall: Callable[[], float] = time.time,
        swallowed: Callable[[str, BaseException], None] | None = None,
    ) -> None:
        self._cfg = config or Config.from_env()
        #: TASK 113: threaded to the fetcher this builds, so the one recorder
        #: the process holds reaches the handler that drops a frame.
        #: TASK 229: `clock` goes to the fetcher too, so the backoff and the
        #: health window are one domain. A caller that supplies its own
        #: `fetcher` owns its clock, which is what every test that builds a
        #: `HeadFetcher` directly already does.
        self._fetcher = fetcher or HeadFetcher(
            self._cfg, swallowed=swallowed, clock=clock, wall=wall)
        if decoder is None:
            decoder, tried = probe_decoders(self._cfg.decoder)
            self.decoder_attempts = tried
        else:
            self.decoder_attempts = [f"{decoder.info.name}: supplied by the caller"]
        self._decoder = decoder
        #: TASK 229: THE FETCHER IS CHECKED FOR THE COUNTER CONTRACT HERE, AND
        #: REFUSED WITH ONE LINE, rather than guarded at every read.
        #:
        #: `head_fetch_snapshot()` asks the fetcher for these three and
        #: `tick.py:summary_row` puts the answer on every `tick_summary`, so a
        #: fetcher without them raises `AttributeError` inside the summary --
        #: and `--replay` installs a DIFFERENT fetcher (`replay.ReplayFetcher`),
        #: which is how this was found before the replay arm ran.
        #:
        #: A `getattr(..., None)` fallback here would be worse than a refusal:
        #: it would publish zeros, and a zero counter and a fetcher that cannot
        #: answer read identically on the row (CLAUDE.md -- a getattr default
        #: cannot report ABSENT). Checked at CONSTRUCTION and not at the read,
        #: because a long-running process must not carry a decision it cannot
        #: act on, and the three tracked injection sites all satisfy it.
        missing = [name for name in
                   ("window_counts", "reset_window_counts", "backoff_snapshot",
                    "take_recovery")
                   if not callable(getattr(self._fetcher, name, None))]
        if missing:
            raise TypeError(
                f"{type(self._fetcher).__name__} is missing "
                f"{', '.join(missing)}: a fetcher must answer the head-fetch "
                f"counter contract, because tick_summary carries it on every "
                f"row (task 229). `HeadFetcher` and `replay.ReplayFetcher` "
                f"both implement it.")
        self.health = CameraHealth(self._cfg, clock=clock)
        self._clock = clock
        self._last_frame: Frame | None = None
        self.last_fetch: FetchResult | None = None
        self.warmup_ms: float | None = None
        self.warmup()

    def warmup(self) -> None:
        """Pay the decoder's first-call cost before the loop starts.

        On the GPU path the first `decode()` creates the CUDA context and cost
        547.6 ms when measured on gx10-1 on 2026-09-11, against 4.0 ms p50
        afterwards. Left unpaid it lands on the first tick and in every p95 and
        max column a short measurement window reports.
        """
        t0 = time.perf_counter()
        try:
            self._decoder.decode(WARMUP_JPEG)
        except Exception as exc:  # noqa: BLE001 -- a warm-up failure is not fatal
            log.warning("head camera: decoder warm-up failed (%s): %s",
                        self._decoder.info.name, exc)
            return
        self.warmup_ms = (time.perf_counter() - t0) * 1000.0
        log.info("head camera: %s warmed in %.1f ms",
                 self._decoder.info.name, self.warmup_ms)

    @property
    def config(self) -> Config:
        return self._cfg

    @property
    def decoder_info(self) -> DecoderInfo:
        return self._decoder.info

    @property
    def connection_mode(self) -> str:
        return self._fetcher.connection_mode

    @property
    def connection_evidence(self) -> dict[str, Any]:
        return self._fetcher.connection_evidence

    # ---- task 229: the head fetch's row and counter ------------------------

    def head_fetch_snapshot(self) -> dict[str, Any]:
        """`tick_summary.head_fetch`: this window's three counters and the four
        gauges, in one dict. A PURE READ, callable as often as a reader likes
        -- see `HeadFetcher.window_counts` for the defect that taught that."""
        row = self._fetcher.window_counts()
        row.update(self._fetcher.backoff_snapshot())
        return row

    def reset_head_fetch_window(self) -> None:
        """Start a new summary window for the head-fetch counters. Called from
        `tick.write_summary()` beside the `WindowCounters` replacement."""
        self._fetcher.reset_window_counts()

    def take_head_fetch_recovery(self) -> dict[str, Any] | None:
        """The closing `head_fetch_recovered` record, once, or None."""
        return self._fetcher.take_recovery()

    def poll(self) -> tuple[FrameSlot, FetchResult]:
        result = self._fetcher.fetch()
        self.last_fetch = result
        decode_ms = 0.0
        fresh = False
        if result.kind == FRESH and result.payload is not None:
            t0 = time.perf_counter()
            try:
                image = self._decoder.decode(result.payload)
            except Exception as exc:  # noqa: BLE001 -- a decode failure is a fetch error
                decode_ms = (time.perf_counter() - t0) * 1000.0
                log.warning("head camera: decode failed (%s): %s", self._decoder.info.name, exc)
                result = FetchResult(
                    kind=ERROR, status=result.status, etag=result.etag,
                    fetch_ms=result.fetch_ms, recv_ts=result.recv_ts,
                    recv_monotonic=result.recv_monotonic,
                    error=f"decode {type(exc).__name__}: {exc}",
                )
            else:
                decode_ms = (time.perf_counter() - t0) * 1000.0
                fresh = True
                self._last_frame = Frame(
                    etag=result.etag, seq=result.seq, salt=result.salt,
                    recv_ts=result.recv_ts, recv_monotonic=result.recv_monotonic,
                    fetch_ms=result.fetch_ms, decode_ms=decode_ms,
                    bytes_len=len(result.payload), image=image,
                    payload=result.payload,
                    decoder=self._decoder.info.name,
                    frame_age_ms=result.frame_age_ms,
                    arrived_at=result.arrived_at,
                )
        self.health.observe(result)
        return (
            FrameSlot(
                frame=self._last_frame,
                fresh=fresh,
                age_s=self.health.age_s,
                camera=self.health.state,
                camera_ok=self.health.camera_ok,
                dark_s=self.health.dark_s,
                frozen_s=self.health.frozen_s,
                frame_age_ms=(None if self._last_frame is None
                              else self._last_frame.frame_age_ms),
                frame_arrived_at=(None if self._last_frame is None
                                  else self._last_frame.arrived_at),
            ),
            result,
        )

    def close(self) -> None:
        self._fetcher.close()


def describe(ingest: HeadIngest) -> dict[str, Any]:
    """What a run should record about itself, once, at start."""
    cfg = ingest.config
    return {
        "camera_url": cfg.camera_url,
        "pull_hz": cfg.pull_hz,
        "max_pull_hz": MAX_PULL_HZ,
        "connection_mode": ingest.connection_mode,
        "connection_evidence": ingest.connection_evidence,
        "decoder": ingest.decoder_info.as_dict(),
        "decoder_attempts": ingest.decoder_attempts,
        "frozen_after_s": cfg.frozen_after_s,
        "dark_after_s": cfg.dark_after_s,
        "restart_after_dark_s": cfg.restart_after_dark_s,
        "restart_armed": restart_block_reason() is None,
        "restart_block_reason": restart_block_reason(),
        "decoder_warmup_ms": (
            None if ingest.warmup_ms is None else round(ingest.warmup_ms, 3)
        ),
    }


__all__ = [
    "ARM_ENV", "CAMERA_DARK", "CAMERA_ERROR", "CAMERA_FROZEN", "CAMERA_OK",
    "DARK", "DEFAULT_CAMERA_URL", "DEFAULT_DAEMON_BASE", "DEFAULT_PULL_HZ",
    "ERROR", "FRESH", "HEAD_BACKOFF_CEILING_REFUSED_S",
    "HEAD_BACKOFF_CEILING_UNREACHABLE_S", "HEAD_BACKOFF_FACTOR",
    "HEAD_BACKOFF_FLOOR_S",
    "LEDGER_SOURCE", "MAX_PULL_HZ", "RESTART_ROUTE", "SKIPPED", "UNCHANGED",
    "AppRestarter", "CameraHealth", "Config", "Decoder", "DecoderInfo", "Fault",
    "FetchResult", "Frame", "FrameSlot", "HeadFetcher", "HeadIngest", "IdleProbe",
    "NeverIdle", "RestartBlocked", "RestartOutcome", "StoreIdleProbe",
    "describe", "fetch_failure_class", "head_backoff_ceiling",
    "head_backoff_next", "parse_etag", "probe_decoders",
    "restart_block_reason", "under_test", "utcnow",
]
