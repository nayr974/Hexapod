"""`gaze` emitted: contract 4.10's three shapes, built where the pixels are.

TASK 38 PART E.1. The body half landed first and is the consumer this must
agree with: `body/motion/gaze.py` (`GazeConsumer`) and `body/frames.py`
(`_apply_gaze`). The contract is `docs/contracts/body-protocol-v2.md` 4.10,
frozen, and the schema is `docs/contracts/body-protocol-v2.schema.json`.

=========================================================================
THE ONE GAIN, AND WHERE IT LIVES. READ THIS BEFORE TOUCHING THE ANGLES.
=========================================================================

`TARGET_GAIN = 0.95` -- the old app's `tracking_scale`, "a deliberate stability
margin we must not spend" against this lens's +-5-10 % HFOV tolerance
(`docs/rules/body-motion.md` section 9) -- is applied **once, on the BODY
side**, in `body/motion/gaze.py:_head_xyzrpy`. Over v2 the pixel-to-angle
conversion happens HERE, in perception, which is why results 38 D.10 records it
as a cross-slice hazard in as many words: "Part E must not apply a second one:
the two compound and the head undershoots by 9.75 %, which will read as a
tracking fault and be 'fixed' by raising a gain somewhere else."

**This module applies no tracking scale of any kind.** `head_frame_target`
returns the geometrically exact centring angles and nothing multiplies them.
9.75 % is the safe direction (a gain above 1 rings; a gain below 1 only falls
short) and that is exactly what makes it dangerous: it does not oscillate, it
does not fault, it just never quite arrives, and the symptom is indistinguishable
from a tuning problem three files away.

MADE IMPOSSIBLE, NOT NAMED (the D.1 pattern). There is no gain constant in this
module to reach for, and
`tests/rules/test_perception_gaze.py::test_perception_applies_no_tracking_scale_of_its_own`
parses this file's AST for any multiplication of an angle by a float literal
and for the name `TARGET_GAIN`, then re-runs the conversion with the body's
0.95 applied a second time and shows the compounded 0.9025 -- the 9.75 %
undershoot -- as a failure rather than as a sentence.

=========================================================================
THE RATE. THE CONTRACT SAYS 10 TO 15 Hz AND THIS BOX CANNOT PRODUCE IT.
=========================================================================

Contract 4.10: "Sent by perception at 10 to 15 Hz while a target exists."
Measured on this box in window 2 of this slice (results 38 C.3, second window):
perception's pull rate is **in_hz 7.997** and its FRESH-frame rate is
**fresh_hz 5.531**, against an old-app encoder saturating near 6.8 fresh fps
whatever was asked of it (results 15 E.2), with `PERCEPTION_PULL_HZ` held at
`MAX_PULL_HZ` = 8 by that same measurement.

**BOTH HALVES OF THAT HAVE MOVED AND THIS PARAGRAPH IS THE OLD STATE OF THE
WORLD, KEPT BECAUSE IT IS WHAT THE DEVIATION WAS ARGUED AGAINST.** The old app's
encoder was replaced by the shell's, which sustains 14.70 Hz at 1080p (results
38 window 4), and task 40 Part A.1 raised `MAX_PULL_HZ` and the default pull
rate to **15.0** against that measurement. At an unchanged 8 Hz pull the shell's
encoder already took `fresh_hz` to **7.30** -- about 92 % of polls fresh -- so
the reachable emit rate is no longer 5.5 Hz and may now fall inside the
contract's range. `MEASURED_FRESH_HZ` below is still 5.531 **deliberately**: it
is a measurement, and it is re-measured in task 40 Part A.2 at the raised rate,
not edited to match an expectation. The ARGUMENT here does not depend on the
number -- one frame per new measurement, never a timer, whatever the rate.

So there are two ways to read the contract and only one of them is honest:

  * **Emit on a 12 Hz timer**, repeating the last measurement when no new frame
    has arrived. This reaches the contract's number and is a lie about the
    quantity. It would also corrupt E.3: the round trip is measured from a
    gaze `ts`, and a repeat carries a fresh `ts` over a stale measurement, so
    the latency would be reported as whatever the repeat interval happened to
    be. `ts - frame_ts` (contract 4.10.4's perception latency) would grow with
    the repeat rate and read as perception getting slower.
  * **Emit once per NEW MEASUREMENT** -- one frame per tick that produced a
    fresh detection -- plus the release and the hold, which are edges and go at
    once. About 5.5 Hz of targets on today's camera path. TAKEN.

`ttl_ms` is what makes that safe and it is why the contract has one: at
5.531 Hz the mean gap between targets is **181 ms**, and `TARGET_TTL_MS = 400`
covers 2.2 of them. A body that stops hearing from perception holds the last
target for 400 ms and then enters the WAITING decay (rules 7's three-phase
face-lost machine, carried into `body/motion/gaze.py`) -- it does not snap, and
4.10.5 is explicit that a gaze feed that stops "is never an error, never a
fault, and never a reconnect".

**This is a deviation from a frozen contract's stated rate and it is recorded
as one**, not quietly implemented. The contract's own sentence says why the
range is tolerable rather than required -- "The body's spring voices smooth and
lead the target (6.3), so the rate and the link's jitter are tolerated" -- and
the number to change if the camera path ever gets faster is `PERCEPTION_PULL_HZ`,
not anything here.

=========================================================================
`frame_ts`, AND WHOSE CLOCK IT IS ON
=========================================================================

The schema REQUIRES `frame_ts` on the target shape and 4.10.4 says what it is
for: "`ts - frame_ts` is perception's latency. `arrival - ts` is the link's."

The shell serves the capture instant three ways (`body/shell/httpapi.py`):
`X-Frame-Ts-Mono` (the PI's CLOCK_MONOTONIC), `X-Frame-Ts` (the Pi's WALL
clock, only when `X-Clock-Synced` is 1) and `X-Frame-Age-Ms` (a DURATION, both
ends on the Pi's one clock). The brief says to fill `frame_ts` from the header
and "trust the wall stamp only when the flag is set". **The wall stamp must not
be used even then, and this is a correction the window-2 lesson forces.**
`ts` is stamped by perception on gx10-1. If `frame_ts` carried the Pi's wall
clock, `ts - frame_ts` would be a subtraction across two hosts that agree only
to whatever NTP gives a WiFi Pi with no RTC -- "tens of milliseconds, which is
the same order as the whole quantity being measured", in the shell's own words.
It would read as measured and would be a measurement of the two clocks
disagreeing.

So `frame_ts` is built from the DURATION, on gx10-1's clock alone:

    frame_ts = (the wall instant this reply was in hand) - X-Frame-Age-Ms

and every term is read on gx10-1. What that is exactly: the age is the
staleness at the first byte (exact, per `httpapi.py`), and "headers built"
falls INSIDE the fetch, so this is the LATEST instant the capture can have
happened at. The true capture is earlier by somewhere between 0 and `fetch_ms`
(link round trip 12.871 ms p50, 14.237 p95 in window 2). Therefore
`ts - frame_ts` is perception's latency **minus** that residual: it UNDERSTATES
by up to one fetch and never overstates. Written here because a number that is
a bound rather than a value must say which way it leans.

With no header -- which is every frame the OLD app serves, and the old app is
what is on the robot outside a window -- there is no capture instant at all and
the arrival is used, with `frame_ts_source: "arrival"` counted separately.
Window 2 measured what that costs: staleness at serve was **80.226 ms p50** on
the Pi's clock, so an arrival-sourced `frame_ts` understates perception's
latency by about that. It is a counted, named degradation and not a silent one;
`targets_frame_ts_arrival` is on the tick summary beside `targets_sent`.

=========================================================================
WHERE THE FRAMES GO, AND THE HALF THAT DOES NOT EXIST
=========================================================================

**THERE IS NO RELAY FROM PERCEPTION TO THE `/robot` SOCKET, AND THIS MODULE
DOES NOT BUILD ONE.** Contract 4.10 puts `gaze` in section 4, "Frames, brain to
body": the brain owns the socket and pushes; perception is a separate process
that cannot. The three channels that exist between the two processes are the
store socket (request/reply, perception as client), a file on tmpfs, and
nothing else.

The store socket is **rejected for this feed and the measurement is on the
record**: Part B.3 measured a `set` round trip at up to **25.4 ms** on the live
brain and cut `state.room_now` to a 5 s heartbeat because of it
(`perception/faces_feed.py`, "WHERE THE DOCUMENT GOES"). Five to twelve writes
a second into the live brain's asyncio loop, each firing the markdown view
hook, is the thing that measurement exists to forbid.

So the sink is a file on tmpfs, which is `faces.json`'s shape for `faces.json`'s
reasons, and **its reader is a brain-side relay that is Part E's remaining
half**. What that relay must do is specified in `GazeDocument` below. Until it
exists this module has no consumer in the running system, which is precisely
the fault family CLAUDE.md names ("a writer publishing where nobody reads"), so
**the file sink is armed only by `PERCEPTION_GAZE_PATH` being set** -- there is
no default path, unlike `faces.json`. Unset, the stage runs, builds every
frame, counts everything and writes nothing, and `describe()["sink"]` says so
in words. Arming it is one line in `deploy/perception.env.example` and belongs
in the same step as the relay.

=========================================================================
HOW THE TWO HALVES WERE VERIFIED TO AGREE WITHOUT A ROBOT
=========================================================================

`tests/rules/test_perception_gaze.py`, the D.3 harness a third time. Real
detections through a real `TrackManager` and a real `PeopleModel`; the frames
built by THIS module's builders -- none typed by hand; each validated against
`body-protocol-v2.schema.json`; then fed through the BODY's real
`body.frames.apply` and a real `body.motion.gaze.GazeConsumer`, and the target
the consumer hands its voice compared with the angles this module computed.
Nothing is retyped in either direction and the body-side fields are read off
the body's own objects.
"""

from __future__ import annotations

import contextlib
import datetime as dt
import json
import logging
import math
import os
import pathlib
import tempfile
import time
from collections.abc import Callable
from typing import Any, Protocol

from .pixel_scale import DECODED_H, DECODED_W, focal_px

log = logging.getLogger(__name__)

# =========================================================================
# the contract's numbers
# =========================================================================

#: Contract 4.10.1's example and this slice's value. See the module docstring,
#: "THE RATE": at the measured 5.531 Hz fresh-frame rate the mean gap between
#: targets is 181 ms and this covers 2.2 of them. It is a staleness horizon on
#: a MEASUREMENT -- contract 4.10.3's third load-bearing property is that a
#: hold's TTL is a different quantity with the same name.
TARGET_TTL_MS = 400

#: Contract 4.10.3's example, and the recorder's window. Task 31 C.3 could not
#: record a 60 s person sequence because the Pi's own tracker panned the head
#: through the take; 120 s is two of those takes.
HOLD_TTL_MS = 120_000

#: The frame rate this stage was built against, for the record and for the
#: deviation note above. Measured, results 38 C.3 second window -- at an 8 Hz
#: pull against the OLD app's encoder. Task 40 A.1 raised the pull ceiling to 15
#: against the shell's encoder and A.2 re-measures this at that rate; it is left
#: at the measured 5.531 until then, because a number here that no run produced
#: would be worse than one that is merely old.
MEASURED_FRESH_HZ = 5.531

#: Contract 4.10's stated rate. Declared so the deviation is a comparison in
#: code and not only a paragraph. Nothing schedules on it.
CONTRACT_GAZE_HZ = (10.0, 15.0)

#: `PERCEPTION_GAZE_PATH`. NO DEFAULT, deliberately -- see the module
#: docstring: a writer with no reader is the fault, and the reader is the
#: brain-side relay that does not exist yet.
PATH_ENV = "PERCEPTION_GAZE_PATH"

#: `PERCEPTION_GAZE_JOURNAL`. E.3's capture 1, off unless it names a file.
#: See `gaze_roundtrip.GazeJournal`: an unbounded append at the emit rate, for
#: the duration of a window and no longer.
JOURNAL_ENV = "PERCEPTION_GAZE_JOURNAL"

#: How many frames the document keeps. A relay polls, and a poll slower than
#: the emit rate would otherwise drop the RELEASE and the HOLD -- which are
#: edges, not samples. Sixteen at 5.5 Hz is about 2.9 s of slack, and a relay
#: that falls further behind than that sees its cursor jump and can COUNT the
#: gap instead of never knowing. A target lost this way costs nothing
#: (invariant 18, and the next one is 181 ms away); a hold lost this way is
#: task 31 C.3's asterisk re-opening, which is why the window exists at all.
DOCUMENT_FRAMES = 16

#: The document's keys, named as data so a test can assert the set is exactly
#: this -- the same guard `faces_feed.DOCUMENT_FIELDS` puts on a document with
#: a deployed parser.
DOCUMENT_FIELDS = ("ts", "seq", "frames")

#: What `frame_ts` was built from, on every target frame's record. Not on the
#: wire: the wire field is one ISO string and the contract says so. These are
#: counters and a `describe()` field, so a run whose every frame_ts came from
#: an arrival cannot read as a run that measured capture.
FRAME_TS_HEADER = "header"
FRAME_TS_ARRIVAL = "arrival"


def iso_ms(epoch_s: float) -> str:
    """The schema's `ts`: ISO-8601 UTC, exactly three decimals, literal `Z`.

    Spelled here and matched against the schema's own pattern by a test rather
    than trusted: `$defs/ts` is
    `^\\d{4}-\\d{2}-\\d{2}T\\d{2}:\\d{2}:\\d{2}\\.\\d{3}Z$`, and
    `faces_feed.py` records the other half of this trap -- `faces.json`'s `ts`
    must be a NUMBER, because the deployed client does `float(payload["ts"])`
    and an ISO string there does not degrade the feed, it kills it. Two
    documents, two clocks' spellings, one module must not mix them up.
    """
    return (
        dt.datetime.fromtimestamp(float(epoch_s), dt.UTC)
        .isoformat(timespec="milliseconds")
        .replace("+00:00", "Z")
    )


# =========================================================================
# pixels to the head frame -- and no gain
# =========================================================================


def head_frame_target(
    *,
    centre_x: float,
    centre_y: float,
    head_yaw_deg: float,
    head_pitch_deg: float,
    frame_w: int = DECODED_W,
    frame_h: int = DECODED_H,
) -> tuple[float, float]:
    """Where the head must point to centre this pixel. Contract 4.10.1.

    "`target` is in the **head frame** (yaw positive left, pitch positive up,
    degrees), computed by perception from the image position through the camera
    intrinsics **and the head pose it last received** (3.5)."

    Keyword-only with no defaults on the four quantities that can be
    transposed, so a call that swaps x for y or yaw for pitch is a `TypeError`
    and not a silently mirrored robot.

    THE ARITHMETIC, AND EVERY SIGN IS A DECISION.

        bearing = atan((cx - W/2) / f_x)      positive RIGHT  (room.bearing_rad)
        elevation = atan((cy - H/2) / f_y)    positive DOWN   (image y grows down)

        yaw_deg   = head_yaw_deg   - degrees(bearing)
        pitch_deg = head_pitch_deg - degrees(elevation)

    Read the subtractions: contract 3.5's `yaw_deg` is positive LEFT, so a face
    to the RIGHT of the optical axis (bearing positive) needs the head's yaw to
    go DOWN. `pitch_deg` is positive UP and image `y` grows DOWN, so a face
    BELOW the axis (elevation positive) needs the pitch to go down too. Both
    subtract, and they subtract for two different reasons; a reader checking
    one and assuming the other is how one axis ends up mirrored.

    **THE RESULT IS AN ABSOLUTE HEAD ANGLE, NOT A CORRECTION.** This is the
    sentence that decides whether the whole loop works. The head frame is the
    head's own commanded space, measured from the body -- `body/motion/gaze.py`
    hands these straight to `headframe.to_channels` and the spring voices drive
    the yaw and pitch CHANNELS to them. So the pose must be added back in. An
    implementation that returned the bare bearing would be a delta, the body
    would drive to it as an absolute, and the head would stop at the bearing
    instead of at the face -- converging only when the head happened to be at
    zero, which is exactly where every desk test starts.

    **NO GAIN.** See the module docstring. The margin is the body's, applied
    once, in `body/motion/gaze.py:TARGET_GAIN`. `look_at_image` "returns the
    geometrically exact centring pose" (rules 7, quoted in the body's
    `edge_gain`), and so does this.

    `f_y = f_x`: square pixels, the same assumption
    `pixel_scale.assert_same_field_of_view` already guards at import.
    """
    f = focal_px(int(frame_w))
    bearing = math.atan((float(centre_x) - float(frame_w) / 2.0) / f)
    elevation = math.atan((float(centre_y) - float(frame_h) / 2.0) / f)
    return (
        float(head_yaw_deg) - math.degrees(bearing),
        float(head_pitch_deg) - math.degrees(elevation),
    )


def normalised_bbox(
    bbox: tuple[float, float, float, float],
    *,
    frame_w: int = DECODED_W,
    frame_h: int = DECODED_H,
) -> dict[str, float]:
    """Contract 4.10.1's `image`: the same target as a fraction of the frame.

    "so a body with a local tracker and a body without one both work from one
    frame". The body reads it two ways and both are live: `frames._apply_gaze`
    stores it, and `gaze.edge_gain_from_image` turns its CENTRE into rules 7's
    edge boost. So the numbers here become a WEIGHT on the body's springs as
    well as an ROI hint, and an `image` that disagreed with `target` would
    boost the wrong way.

    Clamped into the schema's `[0, 1]` with `w`/`h` strictly positive, because
    a detection can sit partly off-frame and the schema's `exclusiveMinimum` on
    the width would reject the frame -- losing a TARGET to a bbox that touched
    the edge, which is where the edge gain matters most.
    """
    x1, y1, x2, y2 = (float(v) for v in bbox)
    w, h = float(frame_w), float(frame_h)
    left = min(max(x1 / w, 0.0), 1.0)
    top = min(max(y1 / h, 0.0), 1.0)
    right = min(max(x2 / w, 0.0), 1.0)
    bottom = min(max(y2 / h, 0.0), 1.0)
    return {
        "x": round(left, 4),
        "y": round(top, 4),
        "w": round(max(right - left, 1e-4), 4),
        "h": round(max(bottom - top, 1e-4), 4),
    }


# =========================================================================
# the three shapes
# =========================================================================


def build_target(
    *,
    yaw_deg: float,
    pitch_deg: float,
    frame_ts: str,
    ttl_ms: int = TARGET_TTL_MS,
    image: dict[str, float] | None = None,
    track_id: int | None = None,
    label: str | None = None,
    confidence: float | None = None,
    ts: str,
) -> dict[str, Any]:
    """Contract 4.10.1. Every argument keyword-only; `ts` and `frame_ts` have
    no defaults, so a frame cannot be built without saying which clock stamped
    it and when the pixels were taken.

    Why this exists beside `brain/body/v2.py:build_gaze_target`, which builds
    the same frame: `perception` may take no dependency on `brain`
    (`brain/row_keys.py`'s header: "there is no package both may import", and
    `perception/pyproject.toml` keeps the workspace venv the live brain's). The
    two builders are duplication by contract, the same bargain the two
    `row_keys` modules make, and `tests/rules/test_perception_gaze.py` asserts
    that a frame from here and a frame from the brain's builder have the same
    key set and validate against the same schema -- which is the only way to
    keep the duplication from drifting.
    """
    frame: dict[str, Any] = {
        "type": "gaze",
        "ts": ts,
        "frame_ts": frame_ts,
        "target": {"yaw_deg": float(yaw_deg), "pitch_deg": float(pitch_deg)},
        "ttl_ms": int(ttl_ms),
        "track_id": track_id,
        "label": label,
        "confidence": confidence,
    }
    if image is not None:
        frame["image"] = image
    return frame


def build_release(*, ts: str) -> dict[str, Any]:
    """Contract 4.10.2. Sent ONCE when the target stops existing.

    "Releases at once, without waiting for a TTL" -- and the body's reading of
    that sentence is the one thing about this frame worth knowing before
    sending it: `body/motion/gaze.py:release_target` enters the WAITING DECAY,
    it does not step the weight to zero. D.9 found the gap by test: without the
    release the head snapped home in one tick.
    """
    return {"type": "gaze", "ts": ts, "target": None}


def build_hold(
    *, yaw_deg: float, pitch_deg: float, ttl_ms: int = HOLD_TTL_MS, ts: str
) -> dict[str, Any]:
    """Contract 4.10.3. Hold a pose and suppress the body's local tracker.

    The four load-bearing properties are the BODY's to honour and each is a
    test in `tests/body/motion/test_gaze_consumer.py`. The one this side must
    not get wrong is the TTL: it is a deadline on a COMMAND measured from this
    frame's `ts`, so a producer that re-sent a hold every tick would refresh
    `hold.since` on the body and pin the head for ever. **This module sends a
    hold ONCE, on the edge**, and `holds_sent` counts edges, not ticks.
    """
    return {
        "type": "gaze",
        "ts": ts,
        "hold": {"yaw_deg": float(yaw_deg), "pitch_deg": float(pitch_deg)},
        "ttl_ms": int(ttl_ms),
    }


def build_hold_release(*, ts: str) -> dict[str, Any]:
    """Contract 4.10.3's fourth shape: release the hold, command no target."""
    return {"type": "gaze", "ts": ts, "hold": None}


# =========================================================================
# the sink
# =========================================================================


class GazeSink(Protocol):
    """Where a built frame goes. `send(frame) -> bool`, False is not an error.

    Invariant 18's shape: `gaze` is lossy by declaration and 4.10.5 says a
    frame that does not arrive costs nothing -- "no frame, no change".
    """

    def send(self, frame: dict[str, Any]) -> bool: ...


class NullGazeSink:
    """Counts and writes nothing. **The default, and it is a decision.**

    `PERCEPTION_GAZE_PATH` is unset until the brain-side relay exists, and a
    writer with no reader is the fault family CLAUDE.md names. This sink makes
    the stage's arithmetic, its counters and its two-sided test all real while
    nothing is published.
    """

    name = "null"

    def __init__(self, why: str) -> None:
        self.why = why
        self.frames = 0

    def send(self, frame: dict[str, Any]) -> bool:  # noqa: ARG002
        self.frames += 1
        return False

    def describe(self) -> dict[str, Any]:
        return {"sink": self.name, "why": self.why, "counters": {"held": self.frames}}


class GazeDocument:
    """The tmpfs document, and the contract the brain-side relay must keep.

    WHAT IS IN IT

        {"ts": 1789..., "seq": 412, "frames": [{"seq": 411, "frame": {...}},
                                               {"seq": 412, "frame": {...}}]}

    `ts` is epoch seconds on gx10-1 -- a NUMBER, like `faces.json`'s and unlike
    the ISO `ts` inside each frame, and the difference is not an inconsistency:
    the frames are wire objects governed by the frozen schema and the envelope
    is a local file. `seq` is monotonic within this process and is the newest
    frame's.

    WHAT THE RELAY MUST DO, in five lines, so that whoever writes it does not
    have to infer any of it:

      1. Poll at or above the emit rate; read, parse, and keep a cursor on
         `seq`.
      2. Push every frame with `seq > cursor`, IN ORDER, to the robot clients,
         then set the cursor to the document's `seq`.
      3. If the oldest `seq` in `frames` is already past `cursor + 1`, frames
         were missed: count the gap. A missed TARGET costs nothing; a missed
         HOLD or RELEASE is a behaviour change and must be visible.
      4. Refuse a document older than the body's own tolerance. There is no
         staleness field to add: `ts` is the envelope's and the relay owns the
         threshold, exactly as `GET /api/perception/faces.json` owns
         `faces_feed.STALE_S`.
      5. Validate against the v2 schema before pushing, the way
         `brain/body/server.py:_validate_out` already does for every v2 frame.
         A frame this module builds wrong must not reach a robot because a
         relay trusted it.

    THE WRITE IS tmp-then-rename, which is rules 13's shape for every published
    file and is what makes a reader's parse atomic rather than lucky.
    """

    name = "file"

    def __init__(self, path: str, *, keep: int = DOCUMENT_FRAMES,
                 clock: Callable[[], float] = time.time) -> None:
        self.path = str(path)
        self.keep = int(keep)
        self._clock = clock
        self._frames: list[dict[str, Any]] = []
        self._seq = 0
        self.writes = 0
        self.errors = 0
        self.last_error: str | None = None

    def send(self, frame: dict[str, Any]) -> bool:
        self._seq += 1
        self._frames.append({"seq": self._seq, "frame": frame})
        if len(self._frames) > self.keep:
            del self._frames[: len(self._frames) - self.keep]
        return self._write()

    def document(self) -> dict[str, Any]:
        return {"ts": round(self._clock(), 3), "seq": self._seq,
                "frames": list(self._frames)}

    def _write(self) -> bool:
        target = pathlib.Path(self.path)
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            fd, tmp = tempfile.mkstemp(dir=str(target.parent), prefix=".gaze-")
            try:
                with os.fdopen(fd, "w", encoding="utf-8") as fh:
                    json.dump(self.document(), fh, separators=(",", ":"))
                os.replace(tmp, target)
            except BaseException:
                with contextlib.suppress(OSError):
                    os.unlink(tmp)
                raise
        except OSError as exc:
            self.errors += 1
            self.last_error = f"{type(exc).__name__}: {exc}"
            return False
        self.writes += 1
        return True

    def describe(self) -> dict[str, Any]:
        return {
            "sink": self.name,
            "path": self.path,
            "keep": self.keep,
            "last_error": self.last_error,
            "counters": {"writes": self.writes, "errors": self.errors,
                         "seq": self._seq},
        }


def open_sink(path: str | None = None, *, env: Any = None,
              clock: Callable[[], float] = time.time) -> Any:
    """The file sink if `PERCEPTION_GAZE_PATH` is set, the null sink if not.

    **No default path.** `faces_feed.default_faces_path()` has one because its
    reader shipped in the same task; this one's reader has not, and a document
    written at the tick rate that nobody opens is the thing to avoid, not a
    tidy default. `describe()` carries the reason in words either way, so a
    reader of the tick summary can tell "not armed" from "arming failed".
    """
    e = os.environ if env is None else env
    p = path or e.get(PATH_ENV)
    if not p:
        sink: Any = NullGazeSink(
            f"{PATH_ENV} is unset: gaze frames are built and counted and go "
            "nowhere. The reader is the brain-side relay from this document "
            "onto the /robot socket (task 38 Part E), which does not exist "
            "yet; arming this before it does would be a writer with no reader"
        )
    else:
        sink = GazeDocument(p, clock=clock)
    journal = e.get(JOURNAL_ENV)
    if journal:
        # E.3's CAPTURE 1, and the ONLY way the gaze side of the round trip is
        # recorded: the document keeps sixteen frames and the relay does not
        # log. Off unless the env names a file, because it is an unbounded
        # append at the emit rate -- a window instrument, not a feature. It
        # wraps whichever sink is above, the null one included, so the journal
        # can be taken before the relay exists.
        from .gaze_roundtrip import GazeJournal

        sink = GazeJournal(sink, journal, clock=clock)
    return sink


# =========================================================================
# the stage
# =========================================================================


class GazeStage:
    """One `tick.Stage`, named `gaze`. Contract 4.10, from this tick's people.

    Built on `PersonsStage` (for the room's people and the tracker's live
    boxes) and a `PoseReader` (for the head pose the head-frame target is
    computed through). It is a `Stage`, so it is called on EVERY tick including
    the stale ones -- caveat 8's rule -- and what it must not do on a stale
    tick is the same thing `faces_feed` must not do: invent a measurement.

    WHAT A STALE TICK DOES: nothing is sent. Not a repeat, not a release. A
    repeat would be a fresh `ts` over stale pixels (see the module docstring's
    rate section); a release would tell the body the person left because one
    HTTP 304 arrived, at about a third of ticks. The body already has the right
    behaviour for silence: the target keeps its TTL and then decays. So a stale
    tick is silence, deliberately, and `ticks_stale` counts them.

    WHERE THE TARGET COMES FROM -- rules 12's selection order, re-derived.
    RRRobot's order is "active `[LOOK:<label|track_id|pid>]` (TTL 2.0 s) >
    sticky current track > largest bbox" (`wide_attention.py:35-41`,
    `149-235`). Over v2 the first of those is gone from perception: a
    `[LOOK:<ref>]` is resolved by the BRAIN into a `look_at` frame (contract
    4.11, `brain/body/look.py`) and never reaches this process. What is left is
    the other two, plus the one signal this stack has that RRRobot's selector
    did not read at all:

      1. **The attentive person**, `roster[].attentive` -- rules 3's yaw-ratio
         flag, median yaw ratio <= 0.35 with 0.12 of hysteresis
         (`track.ATTENTION_YAW_MAX`). The brief names this first: "the
         attentive person, else the roster's rule". Caveat 5 records that the
         flag has no prompt consumer and caveat 15 that it is the weaker of two
         definitions of attention -- and neither objection applies here, which
         is why it is used here and not in `room._gaze`: looking at whoever is
         looking at you is a head movement, and a head movement that is
         occasionally wrong costs a glance. A wrong entry in the floor gate's
         `gaze` map costs a turn the robot should not have taken.
      2. **Sticky**: the track this stage is already locked to, while it is
         still live and in view. Rules 8's own reason, carried: sticky "keeps
         the robot from swapping people mid-sentence".
      3. **The largest bbox**, which is RRRobot's last resort and is a proxy
         for nearest.

    A `track_id` CHANGE IS WHAT DROPS THE BODY'S LOCK (4.10.1), so the sticky
    rule is not a nicety here: without it two people at similar distance would
    swap the `track_id` on alternate ticks and the body would drop its lock at
    5 Hz.

    THE `track_id` ON THE WIRE IS AN INTEGER AND THE TRACKER'S IS 6 HEX
    (`track._new_id`). They are mapped through a per-process table
    (`_wire_track_id`) rather than parsed as hex, because the contract's field
    is `["integer", "null"]` and `int(hex, 16)` would be a 24-bit number that
    changes on every re-fork -- and because the property the body needs is
    only "stable while the person is tracked, different when it changes",
    which a counter gives exactly.
    """

    name = "gaze"

    def __init__(
        self,
        persons: Any,
        *,
        pose: Any,
        sink: Any = None,
        clock: Callable[[], float] = time.monotonic,
        wall: Callable[[], float] = time.time,
        frame_w: int = DECODED_W,
        frame_h: int = DECODED_H,
        target_ttl_ms: int = TARGET_TTL_MS,
    ) -> None:
        self.persons = persons
        #: `body_pose.PoseReader`. Required and keyword-only: a gaze stage
        #: without a pose reader would emit camera-frame angles labelled as
        #: head-frame ones, which is the one wrong answer that looks right.
        self.pose = pose
        self.sink = sink if sink is not None else open_sink(clock=wall)
        self._clock = clock
        self._wall = wall
        self.frame_w = int(frame_w)
        self.frame_h = int(frame_h)
        self.target_ttl_ms = int(target_ttl_ms)

        self._locked: str | None = None
        self._wire_ids: dict[str, int] = {}
        self._next_wire_id = 1
        self._held: tuple[float, float] | None = None
        self.last_frame: dict[str, Any] | None = None
        self.last_target_angles: tuple[float, float] | None = None

        self.ticks = 0
        self.ticks_stale = 0
        self.targets_built = 0
        self.targets_sent = 0
        self.targets_dropped = 0
        self.targets_no_pose = 0
        self.targets_frame_ts_arrival = 0
        self.releases_sent = 0
        self.holds_sent = 0
        self.hold_releases_sent = 0
        self.lock_changes = 0

    # -- the tick -----------------------------------------------------------

    def __call__(self, slot: Any) -> None:
        """One tick. `tick.Stage`'s whole protocol."""
        self.ticks += 1
        if not getattr(slot, "fresh", False):
            self.ticks_stale += 1
            return
        entity = self.select(self._clock())
        if entity is None:
            self.release()
            return
        self.emit_target(entity, slot)

    # -- selection ----------------------------------------------------------

    def select(self, now: float) -> Any:
        """rules 12's order, over this tick's people. See the class docstring.

        Only people with a `bbox` are candidates: the bbox is where the last
        sighting was, and an entity that has never had one has no pixel to aim
        at. `PersonEntity.bbox` outlives the track by `PERSON_LEAVE_HOLD_S`,
        which is why `in_view` is checked as well -- aiming at the last box of
        someone who left twelve seconds ago is precisely the stale-target
        behaviour the release exists to prevent.
        """
        people = getattr(getattr(self.persons, "people", None), "entities", None)
        if not people:
            return None
        # THE CANDIDATE SET IS rules 12's, VERBATIM: "live tracks
        # (`misses == 0`)". `TrackManager.detected()` is that set and it is
        # what `faces.json` has always been built from, so the pushed frame and
        # the pulled document describe the same people.
        #
        # NOT `in_view`, AND THE DIFFERENCE IS FOUR SECONDS OF AIMING AT AN
        # EMPTY CHAIR. rules 1's in-view grace is 4.0 s and it answers "is this
        # person in the room"; a gaze target answers "where do I point right
        # now". Selecting on the grace would keep sending targets at the last
        # box for four seconds after someone walked out, and then the body
        # would add its own five-second WAITING decay (rules 7) on top -- nine
        # seconds of a head held on nobody, from two mechanisms each of which
        # is correct alone. The body owns the decay; this owns the measurement.
        detected = getattr(getattr(self.persons, "tracker", None), "detected", None)
        if not callable(detected):
            return None
        ids = {t.track_id for t in detected()}
        live = [e for e in people.values()
                if getattr(e, "bbox", None) is not None and e.track_id in ids]
        if not live:
            return None
        attentive = [e for e in live if getattr(e, "attentive", False)]
        pool = attentive or live
        if self._locked is not None:
            for e in pool:
                if e.track_id == self._locked:
                    return e
        return max(pool, key=lambda e: _bbox_area(e.bbox))

    # -- the three shapes, as behaviour -------------------------------------

    def emit_target(self, entity: Any, slot: Any) -> dict[str, Any] | None:
        """Contract 4.10.1, from one person and this tick's frame."""
        pose = self.pose.latest()
        if pose is None:
            # NO POSE, NO TARGET. The alternative -- send the camera-frame
            # bearing and call it head-frame -- is the one failure that looks
            # like success: the body would drive its yaw channel to a bearing
            # measured from wherever the head already was, so the head would
            # converge only from zero and would sit at a fixed offset from
            # everyone otherwise. Silence costs the body its TTL and then the
            # WAITING decay, which is 4.10.5's designed behaviour.
            self.targets_no_pose += 1
            return None
        x1, y1, x2, y2 = entity.bbox
        yaw_deg, pitch_deg = head_frame_target(
            centre_x=(x1 + x2) / 2.0,
            centre_y=(y1 + y2) / 2.0,
            head_yaw_deg=pose.yaw_deg,
            head_pitch_deg=pose.pitch_deg,
            frame_w=self.frame_w,
            frame_h=self.frame_h,
        )
        frame_ts, source = self.frame_ts(slot)
        if source == FRAME_TS_ARRIVAL:
            self.targets_frame_ts_arrival += 1
        if entity.track_id != self._locked:
            self.lock_changes += 1
            self._locked = entity.track_id
        frame = build_target(
            yaw_deg=yaw_deg,
            pitch_deg=pitch_deg,
            frame_ts=frame_ts,
            ttl_ms=self.target_ttl_ms,
            image=normalised_bbox(entity.bbox, frame_w=self.frame_w,
                                  frame_h=self.frame_h),
            track_id=self._wire_track_id(entity.track_id),
            label=entity.identity,
            confidence=_confidence(entity),
            ts=iso_ms(self._wall()),
        )
        self.targets_built += 1
        self.last_target_angles = (yaw_deg, pitch_deg)
        self._send(frame)
        return frame

    def release(self) -> dict[str, Any] | None:
        """Contract 4.10.2, ONCE, on the edge. `None` when nothing was held.

        The edge is what makes this a release and not a heartbeat: a release
        every tick with no target would be five frames a second saying the same
        nothing, and `body/motion/gaze.py:note_frame` would count every one of
        them as a release on a status page.
        """
        if self._locked is None:
            return None
        self._locked = None
        self.last_target_angles = None
        frame = build_release(ts=iso_ms(self._wall()))
        self.releases_sent += 1
        self._send(frame)
        return frame

    def hold(self, *, yaw_deg: float, pitch_deg: float,
             ttl_ms: int = HOLD_TTL_MS) -> dict[str, Any]:
        """Contract 4.10.3, for the recorder. Task 31 C.3's asterisk.

        "a person sequence with the head held is now recordable" -- the brief's
        words. This is the call a recorder makes before a take and
        `release_hold` is the one it makes after. Keyword-only with no default
        on the angles, because a hold at an unintended `(0, 0)` would park the
        head straight ahead in the middle of someone's sentence and read as the
        robot losing interest.

        SENT ONCE. Re-sending refreshes `hold.since` on the body and a producer
        that re-sent on a timer could pin the head past its TTL for ever --
        contract 4.10.3's fourth property, read from the producer's side.
        """
        self._held = (float(yaw_deg), float(pitch_deg))
        frame = build_hold(yaw_deg=yaw_deg, pitch_deg=pitch_deg,
                           ttl_ms=ttl_ms, ts=iso_ms(self._wall()))
        self.holds_sent += 1
        self._send(frame)
        return frame

    def release_hold(self) -> dict[str, Any] | None:
        """Contract 4.10.3's `hold: null`. `None` when no hold was asked for.

        The body ends a hold on its TTL, on a target, on this frame, or when
        the socket dies -- four conditions, of which this producer owns one.
        Nothing here tracks whether the body's hold is still standing, and that
        is correct: a hold expires on the BODY's clock from the frame's own
        `ts` (invariant 17), and a producer that kept its own copy of the
        deadline would be a second source of truth for one fact.
        """
        if self._held is None:
            return None
        self._held = None
        frame = build_hold_release(ts=iso_ms(self._wall()))
        self.hold_releases_sent += 1
        self._send(frame)
        return frame

    # -- internals ----------------------------------------------------------

    def frame_ts(self, slot: Any) -> tuple[str, str]:
        """Contract 4.10.1's `frame_ts`, on gx10-1's clock. See the docstring.

        `slot.frame_age_ms` is the Pi's `X-Frame-Age-Ms`, a DURATION with both
        ends on the Pi's own clock, and `slot.frame_arrived_at` is when this
        process had the reply in hand (`time.time()`, gx10-1). Subtracting a
        duration from an instant on one host is the only construction here that
        is a quantity; see `body/shell/httpapi.py` for the long form, and
        window 2's p50 of -65.6 ms for what the other construction produced.
        """
        arrived = getattr(slot, "frame_arrived_at", None)
        if arrived is None:
            arrived = self._wall()
        age_ms = getattr(slot, "frame_age_ms", None)
        if age_ms is None:
            return iso_ms(float(arrived)), FRAME_TS_ARRIVAL
        return iso_ms(float(arrived) - float(age_ms) / 1000.0), FRAME_TS_HEADER

    def _wire_track_id(self, track_id: str | None) -> int | None:
        if track_id is None:
            return None
        wire = self._wire_ids.get(track_id)
        if wire is None:
            wire = self._next_wire_id
            self._next_wire_id += 1
            # Bounded: the tracker churns hard (rules 5: "589 track births/day,
            # 77 % die identifying"), and an unbounded map is a slow leak in a
            # process that runs for days. The oldest half goes when it fills;
            # a re-fork then gets a NEW wire id, which is the safe direction --
            # the body drops its local lock, which is what a genuinely new
            # track should do anyway.
            if len(self._wire_ids) >= 512:
                for key in list(self._wire_ids)[:256]:
                    del self._wire_ids[key]
            self._wire_ids[track_id] = wire
        return wire

    def _send(self, frame: dict[str, Any]) -> None:
        self.last_frame = frame
        try:
            ok = bool(self.sink.send(frame))
        except Exception:  # noqa: BLE001 -- a sink is not an app exit
            ok = False
            log.debug("gaze sink raised", exc_info=True)
        if frame.get("target") is not None:
            if ok:
                self.targets_sent += 1
            else:
                self.targets_dropped += 1

    def describe(self) -> dict[str, Any]:
        sink = getattr(self.sink, "describe", None)
        return {
            "target_ttl_ms": self.target_ttl_ms,
            "contract_hz": list(CONTRACT_GAZE_HZ),
            "measured_fresh_hz": MEASURED_FRESH_HZ,
            "rate_note": (
                "one frame per NEW measurement, not a timer: the fresh-frame "
                "rate measured on this box is 5.531 Hz (results 38 C.3, second "
                "window) and a repeat would carry a fresh ts over stale pixels, "
                "which is the quantity E.3 measures"
            ),
            "locked_track": self._locked,
            "hold": None if self._held is None else list(self._held),
            "sink_detail": sink() if callable(sink) else {"sink": "unknown"},
            "counters": {
                "ticks": self.ticks,
                "ticks_stale": self.ticks_stale,
                "targets_built": self.targets_built,
                "targets_sent": self.targets_sent,
                "targets_dropped": self.targets_dropped,
                "targets_no_pose": self.targets_no_pose,
                "targets_frame_ts_arrival": self.targets_frame_ts_arrival,
                "releases_sent": self.releases_sent,
                "holds_sent": self.holds_sent,
                "hold_releases_sent": self.hold_releases_sent,
                "lock_changes": self.lock_changes,
            },
        }


def _bbox_area(bbox: tuple[float, float, float, float]) -> float:
    x1, y1, x2, y2 = bbox
    return max(0.0, x2 - x1) * max(0.0, y2 - y1)


def _confidence(entity: Any) -> float | None:
    """The schema's `confidence` is `[0, 1]` or null, so it is clamped.

    `PersonEntity.confidence` is rules 6's tri-state carried into
    `entities.confidence` and is already in range; the clamp is here because a
    value outside it would fail the schema at the relay and cost a TARGET, and
    losing a frame to a rounding error at the boundary is not a trade worth
    making.
    """
    value = getattr(entity, "confidence", None)
    if value is None:
        return None
    try:
        return round(min(1.0, max(0.0, float(value))), 4)
    except (TypeError, ValueError):
        return None


__all__ = [
    "CONTRACT_GAZE_HZ",
    "DOCUMENT_FIELDS",
    "DOCUMENT_FRAMES",
    "FRAME_TS_ARRIVAL",
    "FRAME_TS_HEADER",
    "HOLD_TTL_MS",
    "MEASURED_FRESH_HZ",
    "JOURNAL_ENV",
    "PATH_ENV",
    "TARGET_TTL_MS",
    "GazeDocument",
    "GazeSink",
    "GazeStage",
    "NullGazeSink",
    "build_hold",
    "build_hold_release",
    "build_release",
    "build_target",
    "head_frame_target",
    "iso_ms",
    "normalised_bbox",
    "open_sink",
]
