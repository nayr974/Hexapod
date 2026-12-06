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
import threading
import time
from collections import deque
from collections.abc import Callable
from typing import Any, Protocol

from .body_pose import SOURCE_MEASURED, SOURCE_SENT, FramePose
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

#: `PERCEPTION_GAZE_PATH`. **IT HAS A DEFAULT NOW, AND THE DEFAULT IS HALF OF
#: THE FIX** (task 149 item 1). The sentence that stood here -- "NO DEFAULT,
#: deliberately: a writer with no reader is the fault, and the reader is the
#: brain-side relay that does not exist yet" -- was true until task 38 Part E
#: landed that relay, and `BRAIN_GAZE_RELAY` has shipped defaulting ON since.
#: The reader exists, it is live, and it resolves a path of its OWN
#: (`brain/body/gaze_relay.py:default_gaze_path`). A default on one side only
#: is the mismatch the finding warned about in as many words: the producer
#: writes wherever the env says, the consumer reads wherever its code says, and
#: **nothing in either process compares the two** -- so a mismatch is the same
#: outage as the deletion, wearing a new cause, and silent for the same reason.
#:
#: So both sides compute the SAME default by the same two-branch rule, and
#: `tests/rules/test_body_gaze_relay.py` asserts the two RESOLVED paths are
#: EQUAL -- not that each is separately plausible, which is what two correct
#: halves of a mismatch look like.
PATH_ENV = "PERCEPTION_GAZE_PATH"

#: **AND `PERCEPTION_GAZE_PATH=` (PRESENT, EMPTY) IS THE OFF SWITCH.** With a
#: default, "unset" can no longer carry "do not publish", so the two cases are
#: separated at the only place that can tell them apart: absent from the
#: environment means the default path, present and blank means `NullGazeSink`
#: -- frames built, counted, published nowhere. A bench or a replay that must
#: not write the live document sets it blank; `tick.build_stages` does not even
#: need that, because a run given a `faces_path` gets its gaze document beside
#: it (see `gaze_sink_path`).
PATH_OFF = ""

#: The document's filename, spelled once here and transcribed by the brain
#: (`gaze_relay.GAZE_FILENAME`), which cannot import this package. The test
#: file asserts the two are equal, as it already does for four other numbers.
GAZE_FILENAME = "gaze.json"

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

#: BRIEF 393: the key the LAST document carries, `true`, when this process
#: stops on purpose (`GazeDocument.stop`, from `GazeStage.close`, which
#: `close_all` runs on SIGTERM). The relay reads it as `stopped` -- INFO, no
#: `last_error` -- instead of letting the document age into `stale` at WARNING
#: while `tools/restart_ordered.py` has perception down and the outgoing brain
#: still polling. `brain.body.gaze_relay.DOCUMENT_STOPPED` is the same word,
#: held equal by `tests/rules/test_393_a_planned_stop_writes_no_stale_line.py`.
#: Only on the last document, so `DOCUMENT_FIELDS` stays every live one's keys.
DOCUMENT_STOPPED = "stopped"

#: What `frame_ts` was built from, on every target frame's record. Not on the
#: wire: the wire field is one ISO string and the contract says so. These are
#: counters and a `describe()` field, so a run whose every frame_ts came from
#: an arrival cannot read as a run that measured capture.
FRAME_TS_HEADER = "header"
FRAME_TS_ARRIVAL = "arrival"


def frame_instant(slot: Any, *, wall: Callable[[], float]) -> tuple[float, str]:
    """A camera frame's instant on gx10-1's clock, and how it was known.

    `slot.frame_arrived_at` (this process had the reply in hand, `time.time()`)
    less `slot.frame_age_ms` (the Pi's `X-Frame-Age-Ms`, a DURATION on the Pi's
    clock): `FRAME_TS_HEADER`. With no age, the arrival; with no arrival
    either, `wall()` -- both `FRAME_TS_ARRIVAL`, so a frame whose instant is a
    guess says so. `GazeStage.frame_instant` and, since BRIEF 837,
    `objects.ObjectsStage` (the head pose its boxes are placed through) read
    the frame's instant here, so the two cannot disagree about when one frame
    was taken."""
    arrived = getattr(slot, "frame_arrived_at", None)
    if arrived is None:
        arrived = wall()
    age_ms = getattr(slot, "frame_age_ms", None)
    if age_ms is None:
        return float(arrived), FRAME_TS_ARRIVAL
    return float(arrived) - float(age_ms) / 1000.0, FRAME_TS_HEADER

#: TASK 149 ITEM 2: THE HEARTBEAT'S PERIOD, DERIVED AND NOT TYPED.
#:
#: WHICH HORIZON IT IS PINNED AGAINST, DECIDED RATHER THAN DISCOVERED. The
#: brain-side relay calls a document stale on
#: `age_ms > min(target_ttl_ms(frames) or DEFAULT_TARGET_TTL_MS, MAX_HORIZON_MS)`
#: (`gaze_relay.py:822`), and the two branches of that `or` are **different
#: quantities wearing one name**: `age_ms` is the DOCUMENT's age, while
#: `target_ttl_ms` (`gaze_relay.py:614-629`) returns the newest TARGET frame's
#: own `ttl_ms` and deliberately skips HOLDs. So a heartbeat whose window holds
#: no target frame is judged against the relay's 400 ms default, and one whose
#: window still holds a target is judged against THAT FRAME's TTL. Two
#: heartbeats, identical in every way that matters, judged against two
#: different numbers.
#:
#: **THE DECISION: the period is pinned against the FLOOR of both branches, so
#: which branch applies cannot change the reading.** Every `ttl_ms` this module
#: can put on a target is `GazeStage.target_ttl_ms`, defaulting to
#: `TARGET_TTL_MS` = 400; the relay's no-target default is that same 400
#: retyped and held equal by a test; and `MAX_HORIZON_MS` = 1500 only CAPS a
#: larger value and can never lower one. 400 ms is therefore the tightest
#: horizon the relay can ever apply to anything this module writes, and this
#: period divides it by `HEARTBEAT_DIVISOR`: **three consecutive heartbeats can
#: be missed** -- an overrun tick, a failed write, a GC pause -- and the
#: document still reads fresh. The margin is named so it can be argued with.
#:
#: NOT derived from the relay's `POLL_HZ` (30.0), and the brief offered both:
#: the poll rate says how often the reading is TAKEN, the horizon says when the
#: reading goes bad, and it is the second that decides how often this side must
#: write. At 100 ms against a 33 ms poll the relay sees every heartbeat about
#: three times over, which is slack in the right direction rather than the
#: thing being chosen.
#:
#: AND IT COSTS NOTHING THE TICK CANNOT PAY: perception's tick ceiling is
#: `ingest_head.MAX_PULL_HZ` = 15 Hz (66 ms), so a 100 ms period is one write
#: every one or two ticks, of a document the stale-tick path was already
#: holding in memory.
#:
#: *BRIEF 391, 2026-11-07: THE LAST PARAGRAPH WAS FALSE ON THE LIVE BOX, and
#: the period was never the problem.* "One write every one or two ticks"
#: assumed the tick keeps its slot. It does not: the `pose` stage is a
#: synchronous `get` over the store socket, which the brain answers on its
#: event loop (that thread read about 38% of a core with the room empty, 3:41
#: of CPU in 576 s), and on gx10-1 it read p50 0.39 ms
#: and p95 **180 to 189 ms in every one of 61 minutes** (13:35Z to 14:35Z,
#: max 647 ms; `tick_summary.stages.pose`), with `room` and `publish` (the
#: other two socket legs) at about 200 ms max each. The document was written
#: only from inside the tick, so its interval was the tick's: p50 153, p99 382,
#: max 470 ms over 645 writes in 120 s (14:32Z, gaze.json's mtime), 6 of them
#: past the relay's horizon, and the relay counted 82 stale polls in its first
#: 8,205. That is 390's "455 ms old against a 400 ms horizon". The period
#: stays; WHAT WRITES IT MOVED (`BEAT_POLL_S`, `GazeStage.beat_once`).
HEARTBEAT_DIVISOR = 4
HEARTBEAT_PERIOD_MS = TARGET_TTL_MS // HEARTBEAT_DIVISOR
HEARTBEAT_PERIOD_S = HEARTBEAT_PERIOD_MS / 1000.0
HEARTBEAT_HZ = 1000.0 / HEARTBEAT_PERIOD_MS

#: BRIEF 391: HOW OFTEN THE BEAT THREAD ASKS WHETHER A HEARTBEAT IS DUE. The
#: document's envelope is rewritten from a thread of its own, so its cadence
#: no longer waits on whatever the tick is waiting on. A quarter period, so
#: the longest interval the beat itself allows is one period plus one poll,
#: 125 ms, against a 300 ms target and the 400 ms horizon. It costs 40 wakeups
#: a second that each read one clock and, ten times a second, write about
#: 40 bytes to tmpfs.
BEAT_POLL_S = HEARTBEAT_PERIOD_S / 4.0

#: BRIEF 391: HOW LONG THE TICK MAY GO WITHOUT REACHING THIS STAGE BEFORE THE
#: BEAT STOPS. This is what keeps `stale` at the relay meaning "the writer
#: stopped" (task 149's reading): a beat that ran whatever the tick did would
#: keep a dead tick's document fresh for ever. 2.0 s is
#: `StoreSocketLedger`'s request bound -- the longest one store call may hold
#: the tick by design -- so a tick that is slow on the socket is still a
#: writer, and a tick that is stuck past any bound it has is called stale at
#: the relay 2.4 s after its last pass. Live, the slowest pass in the hour read
#: was 1,053 ms (`tick_summary.stages.total.max_ms`, 14:20:40Z).
BEAT_TICK_ALIVE_S = 2.0

#: BRIEF 391: THE WRITE INTERVAL THE DOCUMENT IS HELD TO, and the window its
#: max is read over. 300 ms is the brief's p99 target, 100 ms inside the
#: horizon; the window is the minute `tick_summary` is written on, so the max
#: on each row is that row's minute.
WRITE_INTERVAL_TARGET_MS = 300
WRITE_INTERVAL_WINDOW_S = 60.0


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
    who: str | None = None,
    confidence: float | None = None,
    ts: str,
) -> dict[str, Any]:
    """Contract 4.10.1. Every argument keyword-only; `ts` and `frame_ts` have
    no defaults, so a frame cannot be built without saying which clock stamped
    it and when the pixels were taken.

    `who` IS THE ROSTER KEY AND IS NOT DERIVED FROM `label` (task 224). The
    caller passes `PersonEntity.key`, which `people.entity_key` produced for
    this person at the tick the row was bound (`people.py:860-861`, stored at
    `:1170` and moved at `:1098`); it is `id:<name>`, `anon:<pid>` or
    `tr:<track_id>`, or None where the stage has no entity. It exists because
    `label` and `track_id` cannot spell the middle rung between them: an
    unrecognised person is `anon:<pid>` in every roster the social layer
    renders a `Follow` from, while the frame could only say `track:<int>`, so
    `brain/body/gaze_policy.py`'s `frame_who` answered in a namespace no
    `Follow` was ever named in and dropped every frame of a person the robot
    was talking to. Writing the entity's OWN key rather than re-deriving it
    from the track is the point: the frame and the room row then carry one
    object, not two agreeing derivations taken at different instants.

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
        "who": who,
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
        self.heartbeats = 0

    def send(self, frame: dict[str, Any]) -> bool:  # noqa: ARG002
        self.frames += 1
        return False

    def heartbeat(self) -> bool:
        """Counted, and it writes nothing, like everything else here.

        It exists so the stage's heartbeat has one call shape whatever the
        sink is: a `hasattr` at the call site would make "the sink cannot
        heartbeat" and "the heartbeat did not write" the same reading.
        """
        self.heartbeats += 1
        return False

    def describe(self) -> dict[str, Any]:
        return {"sink": self.name, "why": self.why,
                "counters": {"held": self.frames, "heartbeats": self.heartbeats}}


class GazeDocument:
    """The tmpfs document, and the contract the brain-side relay must keep.

    WHAT IS IN IT

        {"ts": 1789..., "seq": 412, "frames": [{"seq": 411, "frame": {...}},
                                               {"seq": 412, "frame": {...}}]}

    BRIEF 393: the LAST document a process writes on a clean stop also
    carries `"stopped": true` (`DOCUMENT_STOPPED`, `stop`), and a relay reads
    it as the producer stopping on purpose, never as `stale`.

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

    BRIEF 391: TWO THREADS WRITE IT NOW -- the tick (`send`, and its own
    heartbeat) and `GazeStage`'s beat thread (`heartbeat`) -- so the frame list
    and the write are under one lock. And the document times ITS OWN WRITES on
    the monotonic clock: `interval_max_ms_60s` on `describe()["counters"]` is
    the longest gap between two landed writes in the last minute, which is the
    quantity the relay's horizon judges, measured where it is made.
    """

    name = "file"

    def __init__(self, path: str, *, keep: int = DOCUMENT_FRAMES,
                 clock: Callable[[], float] = time.time,
                 mono: Callable[[], float] = time.monotonic) -> None:
        self.path = str(path)
        self.keep = int(keep)
        self._clock = clock
        self._mono = mono
        self._lock = threading.Lock()
        #: BRIEF 391: (monotonic end, interval ms) for every landed write in
        #: the last `WRITE_INTERVAL_WINDOW_S`, and the stamp of the last one.
        self._intervals: deque[tuple[float, float]] = deque()
        self._last_landed: float | None = None
        #: Lifetime counts beside the window, so a reader differencing two
        #: rows can size how often the target and the horizon were crossed.
        self.intervals = 0
        self.intervals_over_target = 0
        self.intervals_over_horizon = 0
        self.interval_max_ms = 0.0
        self._frames: list[dict[str, Any]] = []
        self._seq = 0
        self.writes = 0
        #: The subset of `writes` that advanced no `seq`, so `writes -
        #: heartbeats` is the number of PUBLISHED frames and neither number
        #: has to be inferred from the other.
        self.heartbeats = 0
        self.errors = 0
        self.last_error: str | None = None
        #: BRIEF 393: set by `stop`; nothing is written after it.
        self.stopped = False

    def send(self, frame: dict[str, Any]) -> bool:
        with self._lock:
            if self.stopped:
                return False
            self._seq += 1
            self._frames.append({"seq": self._seq, "frame": frame})
            if len(self._frames) > self.keep:
                del self._frames[: len(self._frames) - self.keep]
            return self._write()

    def heartbeat(self) -> bool:
        """Rewrite the document with an UNCHANGED `seq` and a moving `ts`.

        **TASK 149 ITEM 2.** The envelope's `ts` is "when this file was
        written" -- see the class docstring, where it is a NUMBER and local to
        this box, as against the ISO `ts` inside each frame, which is a wire
        field governed by the frozen schema. So a heartbeat moves the one
        quantity it is honest about and invents nothing: **no frame is
        appended, `seq` does not advance, and no `ts` inside any frame is
        touched.** The module docstring's rejected option -- "emit on a 12 Hz
        timer, repeating the last measurement" -- is a lie about a MEASUREMENT
        and would corrupt E.3's round trip; this is a statement about a FILE.

        The relay's cursor is on `seq` (spec line 2, in the class docstring
        above), so a poll that reads a heartbeat finds nothing past the cursor,
        counts `unchanged` and pushes nothing at the robot. That is the whole
        contract: **the document stops being absent without becoming new.**

        WHAT IT BUYS, which is the half the finding called the worse one:
        `absent` at the relay stops meaning four things and starts meaning two
        -- the writer is not running, or the two sides resolved different paths
        -- and `stale` starts meaning "the writer stopped", which is a fault
        with a name. Before this, a brain restart with nobody in frame left no
        document at all until the next person walked in, because `GazeStage`
        wrote only on a `send()` and `release()` returns at once with nothing
        locked. Twelve minutes of that was measured on 2026-10-09 with 0 ERROR
        and 0 WARNING at either end.
        """
        with self._lock:
            if self.stopped:
                return False
            ok = self._write()
            if ok:
                self.heartbeats += 1
            return ok

    def stop(self) -> bool:
        """BRIEF 393: write the last document, marked `stopped`. Idempotent.

        The same frames and `seq` -- nothing new is published, so a relay's
        cursor has nothing to push -- and a fresh `ts`, with `DOCUMENT_STOPPED`
        set. After it, `send` and `heartbeat` write nothing, so a tick or a
        beat that is still finishing cannot overwrite the statement with a
        document that will age into `stale`.
        """
        with self._lock:
            if self.stopped:
                return False
            self.stopped = True
            return self._write()

    def document(self) -> dict[str, Any]:
        with self._lock:
            return self._document()

    def _document(self) -> dict[str, Any]:
        doc = {"ts": round(self._clock(), 3), "seq": self._seq,
               "frames": list(self._frames)}
        if self.stopped:
            doc[DOCUMENT_STOPPED] = True
        return doc

    def _write(self) -> bool:
        target = pathlib.Path(self.path)
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            fd, tmp = tempfile.mkstemp(dir=str(target.parent), prefix=".gaze-")
            try:
                with os.fdopen(fd, "w", encoding="utf-8") as fh:
                    json.dump(self._document(), fh, separators=(",", ":"))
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
        self._landed(self._mono())
        return True

    def _landed(self, at: float) -> None:
        """BRIEF 391: one landed write, timed against the one before it."""
        last, self._last_landed = self._last_landed, at
        if last is None:
            return
        ms = max(0.0, (at - last) * 1000.0)
        self.intervals += 1
        self.interval_max_ms = max(self.interval_max_ms, ms)
        if ms > WRITE_INTERVAL_TARGET_MS:
            self.intervals_over_target += 1
        if ms > TARGET_TTL_MS:
            self.intervals_over_horizon += 1
        self._intervals.append((at, ms))
        self._roll(at)

    def _roll(self, at: float) -> None:
        while self._intervals and at - self._intervals[0][0] > WRITE_INTERVAL_WINDOW_S:
            self._intervals.popleft()

    def describe(self) -> dict[str, Any]:
        with self._lock:
            self._roll(self._mono())
            counters: dict[str, Any] = {
                "writes": self.writes, "heartbeats": self.heartbeats,
                "frames": self.writes - self.heartbeats,
                "errors": self.errors, "seq": self._seq,
                "intervals": self.intervals,
                "intervals_over_target": self.intervals_over_target,
                "intervals_over_horizon": self.intervals_over_horizon,
                "interval_max_ms": round(self.interval_max_ms, 1),
                "intervals_60s": len(self._intervals),
            }
            #: ABSENT, NOT ZERO, when no two writes landed in the window: a
            #: max of nothing is not a 0 ms interval (CLAUDE.md's false zero),
            #: and `intervals_60s` 0 beside the missing key says which it is.
            if self._intervals:
                counters["interval_max_ms_60s"] = round(
                    max(ms for _at, ms in self._intervals), 1)
            return {
                "sink": self.name,
                "path": self.path,
                "keep": self.keep,
                "last_error": self.last_error,
                "interval_target_ms": WRITE_INTERVAL_TARGET_MS,
                "interval_window_s": WRITE_INTERVAL_WINDOW_S,
                "counters": counters,
            }


def default_gaze_path() -> str:
    """`$XDG_RUNTIME_DIR/hexapod-perception/gaze.json`, else the state dir.

    **TASK 149 ITEM 1, AND THE SUBDIRECTORY IS THE WHOLE OF IT:
    `hexapod-perception`, NOT `hexapod`.** `$XDG_RUNTIME_DIR/hexapod` is the
    BRAIN's `RuntimeDirectory` (`deploy/brain.service:234`, mode 0700), and
    `RuntimeDirectoryPreserve` is not written in that unit at all -- it takes
    systemd's default of `no`, which `systemctl --user show brain.service`
    confirms on the running unit. So **every brain STOP deletes that directory
    and everything in it.**

    `faces.json` lives there and is safe, and `faces_feed.default_faces_path`'s
    docstring states the two conditions it meets: its writer rewrites it every
    tick, so the loss is bounded by one tick, AND an absent one truthfully
    means "perception has not published yet". `gaze.json` met **neither**
    before this change. Its writer was edge-driven -- `GazeStage` wrote only on
    a `send()`, `select()` returns `None` with no detected track, and
    `release()` returns at once when nothing is locked, "ONCE, on the edge" by
    its own docstring -- so with nobody in frame at the moment of a restart the
    document was never written again until the next person walked in. Measured
    2026-10-09: a restart at 15:37:50Z, and twelve minutes later `faces.json`
    and `frame.jpg` were current to the second while this file was absent, with
    perception logging 0 ERROR and 0 WARNING.

    `hexapod-perception` IS NOT A NEW CONVENTION. Task 111 D.7 moved
    `sev.default_keyframe_dir` into exactly this subdirectory for exactly this
    reason, and `deploy/perception.service`'s own note records why it needs no
    unit line: "a plain subdirectory of $XDG_RUNTIME_DIR needs no
    `RuntimeDirectory=` line -- the directory is the user's and the writer
    creates it". The constant is imported from `sev` rather than retyped, late
    so that this light module does not pull that heavy one at import time.

    **TMPFS, AND NOT `~/.local/state/hexapod` WHERE THE PAUSE FILE WENT. The
    asymmetry is deliberate and it is a measurement, not a taste.** A pause is
    a window an operator asked for and must outlive a reboot; a gaze document
    is a measurement that is worthless 400 ms after it is written, and item 2
    now rewrites it at `HEARTBEAT_HZ` for as long as perception runs. On gx10-1
    the state directory is the ENGINE's NVMe -- `sev.default_keyframe_dir`'s
    docstring names that device by the page cache it holds and declines to put
    even a JPEG trickle on it -- and a permanent 10 Hz rewrite there would be a
    far larger stream than the one that argument already refused. The state
    directory stays as the fallback for a shell with no `$XDG_RUNTIME_DIR` (a
    test), where the process is short-lived and the stream is not.
    """
    runtime = os.environ.get("XDG_RUNTIME_DIR")
    if runtime:
        from .sev import PERCEPTION_RUNTIME_SUBDIR

        return str(pathlib.Path(runtime) / PERCEPTION_RUNTIME_SUBDIR / GAZE_FILENAME)
    return str(pathlib.Path("~/.local/state/hexapod/" + GAZE_FILENAME).expanduser())


def gaze_path_from_env(env: Any = None) -> str:
    """The env, then the default -- and `PATH_OFF` is NOT the env being unset.

    `brain/body/gaze_relay.py:gaze_path_from_env`'s shape, with the one
    distinction this side needs and that side does not: a reader with no
    document is cheap and counted, so the brain can collapse "unset" and
    "blank" into its default, while a WRITER needs a way to be told not to
    publish. `os.environ.get` returns `None` for absent and `""` for blank, and
    those are the two cases.
    """
    e = os.environ if env is None else env
    raw = e.get(PATH_ENV)
    if raw is None:
        return default_gaze_path()
    return raw.strip() or PATH_OFF


def open_sink(path: str | None = None, *, env: Any = None,
              clock: Callable[[], float] = time.time) -> Any:
    """The file sink at the resolved path; the null sink only if told to.

    **THE DEFAULT IS ON** (task 149 item 1). It was off, and the docstring here
    said why: "`faces_feed.default_faces_path()` has one because its reader
    shipped in the same task; this one's reader has not". That reader shipped
    in task 38 Part E, `BRAIN_GAZE_RELAY` defaults on, and the relay computes
    its own default -- so an unset env no longer meant "nothing is published",
    it meant "the two sides are free to disagree". `describe()` still carries
    the reason in words either way, so a reader of the tick summary can tell
    "not armed" from "arming failed".
    """
    e = os.environ if env is None else env
    p = path if path is not None else gaze_path_from_env(e)
    if not p:
        sink: Any = NullGazeSink(
            f"{PATH_ENV} is set and empty: gaze frames are built and counted "
            "and go nowhere. That is the OFF switch and not the default -- "
            "with the env absent this stage writes "
            f"{default_gaze_path()}, which is the path the brain-side relay "
            "resolves by the same rule (task 149 item 1)"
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
        heartbeat_period_s: float = HEARTBEAT_PERIOD_S,
        beat: bool = False,
        beat_poll_s: float = BEAT_POLL_S,
        tick_alive_s: float = BEAT_TICK_ALIVE_S,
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
        #: TASK 149 ITEM 2. See `HEARTBEAT_PERIOD_MS` for which of the relay's
        #: two horizons this is pinned against and why that was a choice.
        self.heartbeat_period_s = float(heartbeat_period_s)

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
        #: BRIEF 639: what each target was built from. `targets_from_measured`
        #: and `targets_from_sent` partition the targets computed this run;
        #: `targets_held` were the last good target sent again while the head
        #: did not follow, and `targets_held_no_good` the frames that had
        #: nothing good to hold and sent nothing.
        self.targets_from_measured = 0
        self.targets_from_sent = 0
        self.targets_held = 0
        self.targets_held_no_good = 0
        self._last_good: tuple[float, float] | None = None
        self._last_source: str | None = None
        #: The newest target's marking: `{"source", "held", "age_ms"}`.
        self.pose_source: dict[str, Any] | None = None
        self.targets_frame_ts_arrival = 0
        self.releases_sent = 0
        self.holds_sent = 0
        self.hold_releases_sent = 0
        self.lock_changes = 0
        self.heartbeats = 0
        #: Heartbeats whose write FAILED. Separate from `heartbeats` because a
        #: heartbeat that was attempted and a heartbeat that landed are the
        #: thing this whole item is about: an instrument downstream of the
        #: event it judges cannot fail, and "I called the sink" is not "the
        #: file exists".
        self.heartbeats_failed = 0
        #: When this process last caused the document to be written, on the
        #: MONOTONIC clock -- a period, so never the wall one. `None` means
        #: "never", which makes the first tick of a fresh process write at
        #: once rather than one period late: after a restart the document is
        #: back within a tick, not within a tick plus 100 ms.
        self._last_write_at: float | None = None

        #: BRIEF 391: THE BEAT, the heartbeat taken off the tick. `beat` is
        #: False by default so every rig that drives this stage by hand keeps
        #: the one-thread shape; `tick.build_stages` turns it on for the
        #: deployed path. The thread starts at the FIRST tick, never before it,
        #: so a process still loading its models has no document and the
        #: relay's `absent` keeps meaning "not running yet".
        self.beat = bool(beat)
        self.beat_poll_s = float(beat_poll_s)
        self.tick_alive_s = float(tick_alive_s)
        #: The tick's last arrival at this stage, monotonic. The beat writes
        #: only while this is younger than `tick_alive_s`.
        self._tick_at: float | None = None
        #: One lock over the two writers of `_last_write_at` and the sink:
        #: the tick's `_send` and heartbeat, and the beat's heartbeat.
        self._write_lock = threading.RLock()
        self._beat_stop = threading.Event()
        self._beat_thread: threading.Thread | None = None
        #: Heartbeats the BEAT wrote (a subset of `heartbeats`): how often the
        #: document would have waited on the tick without it.
        self.beats_off_tick = 0
        #: Beat polls that wrote nothing because the tick had not reached this
        #: stage for longer than `tick_alive_s`. Counted per POLL (40 a
        #: second), so a stall's length is this over `1 / beat_poll_s`.
        self.beat_polls_withheld = 0

    # -- the tick -----------------------------------------------------------

    def __call__(self, slot: Any) -> None:
        """One tick. `tick.Stage`'s whole protocol.

        TASK 149 ITEM 2: the heartbeat is ONE call at the END of every path,
        the stale tick included, and it is a no-op whenever the tick has just
        written the document itself. One call site rather than three, because
        the condition it covers is "nothing wrote the document recently" and a
        copy of that test per branch is a copy that can be forgotten on the
        branch that matters -- which is precisely the branch this item exists
        for: `select()` returned `None` and `release()` had nothing to release.
        """
        self.ticks += 1
        self._tick_at = self._clock()
        if self.beat and self._beat_thread is None:
            self.start_beat()
        if getattr(slot, "fresh", False):
            entity = self.select(self._clock())
            if entity is None:
                self.release()
            else:
                self.emit_target(entity, slot)
        else:
            self.ticks_stale += 1
        self.heartbeat()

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
        """Contract 4.10.1, from one person and this tick's frame.

        BRIEF 639: THE DIRECTION IS BUILT FROM WHERE THE HEAD IS. The camera
        sees from the head's MEASURED pose, so the pixel's bearing is added to
        that pose, interpolated to this frame's instant
        (`PoseReader.frame_pose`). Built from the pose SENT -- every target
        before 639 -- the gap between sent and actual is added into the target
        on every frame, the body drives the sent pose to it, and with a frozen
        head the target walks to the limits (11-25: yaw -24 to 91.7 deg). So:

          * no target is ever built from this stage's previous target or the
            pose it commanded: the measured head and this frame's pixel, and
            nothing else, when a fresh measurement exists;
          * with none, the sent pose, and the target is MARKED (`pose_source`
            on `describe`, `targets_from_sent`, one log line per change);
          * while sent and measured stay apart past 629c's frozen-head bound
            (`PoseReader.follow.held`), the LAST GOOD target -- the newest one
            built while they were within the bound -- is sent again instead of
            a new one, without an `image` hint (the hint is this frame's
            pixel, not the held aim); targets resume when they agree.
        """
        when, _ = self.frame_instant(slot)
        frame_pose = self._frame_pose(when)
        if frame_pose is None:
            # NO POSE, NO TARGET. The alternative -- send the camera-frame
            # bearing and call it head-frame -- is the one failure that looks
            # like success: the body would drive its yaw channel to a bearing
            # measured from wherever the head already was, so the head would
            # converge only from zero and would sit at a fixed offset from
            # everyone otherwise. Silence costs the body its TTL and then the
            # WAITING decay, which is 4.10.5's designed behaviour.
            self.targets_no_pose += 1
            return None
        measured = frame_pose.source == SOURCE_MEASURED
        follow = getattr(self.pose, "follow", None)
        held = bool(measured and follow is not None and follow.held)
        image: dict[str, float] | None = normalised_bbox(
            entity.bbox, frame_w=self.frame_w, frame_h=self.frame_h)
        if held:
            if self._last_good is None:
                # Nothing good to hold: silence, and the body's TTL and decay.
                self.targets_held_no_good += 1
                self._note_source(frame_pose, held=True)
                return None
            yaw_deg, pitch_deg = self._last_good
            image = None
            self.targets_held += 1
        else:
            x1, y1, x2, y2 = entity.bbox
            yaw_deg, pitch_deg = head_frame_target(
                centre_x=(x1 + x2) / 2.0,
                centre_y=(y1 + y2) / 2.0,
                head_yaw_deg=frame_pose.yaw_deg,
                head_pitch_deg=frame_pose.pitch_deg,
                frame_w=self.frame_w,
                frame_h=self.frame_h,
            )
            if measured:
                self.targets_from_measured += 1
                if follow is None or not follow.over:
                    self._last_good = (yaw_deg, pitch_deg)
            else:
                self.targets_from_sent += 1
        self._note_source(frame_pose, held=held)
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
            image=image,
            track_id=self._wire_track_id(entity.track_id),
            label=entity.identity,
            #: TASK 224. The entity's OWN key, never `entity_key(track, now)`
            #: re-derived here: `select` returns a row out of
            #: `persons.people.entities`, so this is the key that row is filed
            #: under, taken at the instant `_bind` set it. A second derivation
            #: would be a second ladder, which is the drift the two `row_keys`
            #: modules and the builders' key-set test exist to refuse.
            #:
            #: Read as a plain attribute like `bbox`, `track_id` and
            #: `identity` three lines up, NOT `getattr(entity, "key", None)`:
            #: a safe default over a duck-typed argument can never report
            #: absent, so a stage handed the wrong object would publish a
            #: null `who` for ever and read exactly like an unkeyed person.
            who=entity.key,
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
        # BRIEF 639: a held aim is this person's; nobody in view, nothing held.
        self._last_good = None
        self.last_target_angles = None
        frame = build_release(ts=iso_ms(self._wall()))
        self.releases_sent += 1
        self._send(frame)
        return frame

    def heartbeat(self, *, now: float | None = None) -> bool:
        """Rewrite the document if nothing has written it for a period.

        **TASK 149 ITEM 2, AND THIS IS THE WHOLE OF THE FIX.** It is not a
        frame and it is not a repeat: `GazeDocument.heartbeat` moves the
        envelope's `ts` and leaves `seq` and every frame alone, so the relay's
        cursor sees nothing new and the robot is sent nothing. What changes is
        only that **the file exists**, which is what `release()`'s "ONCE, on
        the edge" rule could never promise and was never meant to.

        The period is the stage's, not the sink's: the sink knows how to write
        and the stage owns the clock and the contract numbers. `None` for
        `_last_write_at` means never, so the first tick after a start writes.
        A failed write still advances `_last_write_at`, so a sink that cannot
        write is retried once a period and not once a tick.
        """
        with self._write_lock:
            return self._heartbeat(self._clock() if now is None else float(now))

    def _heartbeat(self, at: float) -> bool:
        if self._last_write_at is not None and \
                at - self._last_write_at < self.heartbeat_period_s:
            return False
        beat = getattr(self.sink, "heartbeat", None)
        if not callable(beat):
            # A sink with no heartbeat is not a fault and is not silently
            # tolerated either: it is counted as a failed one, because the
            # document it was meant to keep alive is not being kept alive.
            self._last_write_at = at
            self.heartbeats_failed += 1
            return False
        try:
            ok = bool(beat())
        except Exception:  # noqa: BLE001 -- a sink is not an app exit
            ok = False
            log.debug("gaze sink raised on a heartbeat", exc_info=True)
        self._last_write_at = at
        if ok:
            self.heartbeats += 1
        else:
            self.heartbeats_failed += 1
        return ok

    # -- the beat, BRIEF 391 ------------------------------------------------

    def beat_once(self, *, now: float | None = None) -> bool:
        """One poll of the beat: a heartbeat if one is due and the tick lives.

        **BRIEF 391, AND THIS IS THE FIX.** The document used to be written
        only from inside the tick, so every wait the tick made was a gap in
        the file: live, the `pose` stage's store-socket `get` waited 180 ms on
        about one tick in five (the brain answers it on its event loop), and
        the document's interval ran to p99 382 ms and
        max 470 ms against the relay's 400 ms horizon. Here the same
        `heartbeat()` is asked from a thread of its own, so the tick's waits
        stop being the document's. It moves the envelope's `ts` only -- no
        frame, no `seq` -- exactly as task 149's heartbeat does, and a target
        still goes out only from the tick, on a new measurement.

        THE GATE IS WHAT KEEPS `stale` HONEST. A tick that has not reached this
        stage for `tick_alive_s` is not a writer any more, whatever this thread
        is doing, so the beat stops and the relay calls the document stale
        `tick_alive_s` plus one horizon after the last pass. Before the first
        tick there is nothing to keep alive.
        """
        at = self._clock() if now is None else float(now)
        tick_at = self._tick_at
        if tick_at is None:
            return False
        if at - tick_at > self.tick_alive_s:
            self.beat_polls_withheld += 1
            return False
        wrote = self.heartbeat(now=at)
        if wrote:
            self.beats_off_tick += 1
        return wrote

    def start_beat(self) -> None:
        """Start the beat thread, once. A daemon: it holds nothing to flush."""
        if self._beat_thread is not None:
            return
        self._beat_stop.clear()
        self._beat_thread = threading.Thread(
            target=self._beat_loop, name="gaze-beat", daemon=True)
        self._beat_thread.start()

    def _beat_loop(self) -> None:
        while not self._beat_stop.wait(self.beat_poll_s):
            try:
                self.beat_once()
            except Exception:  # noqa: BLE001 -- a beat that raised is a missed beat
                log.debug("gaze beat raised", exc_info=True)

    def close(self) -> None:
        """Stop the beat, then say so in the document. BRIEF 393.

        Until 393 the document then aged like any stopped writer's, and a relay
        reading it 400 ms later wrote `stale` at WARNING for a stop that was
        planned. The sink's `stop` (the file sink has one; the null sink does
        not) writes the last document marked `stopped`, AFTER the beat thread
        has been joined so the beat cannot write a plain heartbeat over it.
        """
        self._beat_stop.set()
        thread, self._beat_thread = self._beat_thread, None
        if thread is not None:
            thread.join(timeout=1.0)
        stop = getattr(self.sink, "stop", None)
        if callable(stop):
            try:
                stop()
            except Exception:          # noqa: BLE001 -- a close never fails a stop
                log.exception("perception: the gaze document's stop failed")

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

    def _frame_pose(self, when: float) -> FramePose | None:
        """`PoseReader.frame_pose`, or -- for a reader without it -- its
        newest pose, which is the SENT pose and is marked so."""
        reader = getattr(self.pose, "frame_pose", None)
        if callable(reader):
            return reader(when)
        sent = self.pose.latest()
        if sent is None:
            return None
        return FramePose(yaw_deg=sent.yaw_deg, pitch_deg=sent.pitch_deg,
                         source=SOURCE_SENT, age_s=0.0)

    def _note_source(self, frame_pose: FramePose, *, held: bool) -> None:
        """BRIEF 639: what the newest target was built from, and one log line
        when that changes (a fallback to the sent pose is a fact on the log,
        not only a counter)."""
        source = frame_pose.source
        if source != self._last_source and self._last_source is not None:
            if source == SOURCE_SENT:
                log.warning("gaze: no fresh measured head pose; targets are built "
                            "from the SENT pose (marked `sent`) until one returns")
            else:
                log.info("gaze: targets are built from the measured head pose again")
        self._last_source = source
        self.pose_source = {"source": source, "held": held,
                            "age_ms": round(frame_pose.age_s * 1000.0, 1)}

    def frame_instant(self, slot: Any) -> tuple[float, str]:
        """The frame's instant on gx10-1's clock, and how it was known.

        `frame_ts` below is this instant in the wire's spelling. See there.
        The rule is the module's `frame_instant` (BRIEF 837: one rule, which
        the objects stage reads too)."""
        return frame_instant(slot, wall=self._wall)

    def frame_ts(self, slot: Any) -> tuple[str, str]:
        """Contract 4.10.1's `frame_ts`, on gx10-1's clock. See the docstring.

        `slot.frame_age_ms` is the Pi's `X-Frame-Age-Ms`, a DURATION with both
        ends on the Pi's own clock, and `slot.frame_arrived_at` is when this
        process had the reply in hand (`time.time()`, gx10-1). Subtracting a
        duration from an instant on one host is the only construction here that
        is a quantity; see `body/shell/httpapi.py` for the long form, and
        window 2's p50 of -65.6 ms for what the other construction produced.
        """
        when, source = self.frame_instant(slot)
        return iso_ms(when), source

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
        with self._write_lock:
            self._send_locked(frame)

    def _send_locked(self, frame: dict[str, Any]) -> None:
        self.last_frame = frame
        # TASK 149 ITEM 2: a send IS a write of the document, so it resets the
        # heartbeat's clock. Recorded before the call and whatever the sink
        # answers: the question the period asks is "did anything try to write
        # recently", and retrying at the tick rate behind a sink that is
        # failing is the behaviour the period exists to bound.
        self._last_write_at = self._clock()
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
        sink_detail = sink() if callable(sink) else {"sink": "unknown"}
        age = getattr(self.pose, "read_age_ms_max_60s", None)
        if callable(age) and isinstance(sink_detail.get("counters"), dict):
            # BRIEF 393 (2): how old the pose was when a tick took it, beside
            # the document's own write intervals -- a target is built from
            # that pose, so its age is part of how late the target is.
            sink_detail["counters"]["pose_read_age_ms_max_60s"] = age()
            sink_detail["counters"]["pose_reads_taken"] = int(
                getattr(self.pose, "reads_taken", 0) or 0)
        return {
            "target_ttl_ms": self.target_ttl_ms,
            #: TASK 149 ITEM 2, on the tick summary where `target_ttl_ms`
            #: already is: the period, and the horizon it was derived from, so
            #: the derivation can be read off a run rather than inferred.
            "heartbeat_period_ms": round(self.heartbeat_period_s * 1000.0, 3),
            "heartbeat_horizon_ms": TARGET_TTL_MS,
            "contract_hz": list(CONTRACT_GAZE_HZ),
            "measured_fresh_hz": MEASURED_FRESH_HZ,
            "rate_note": (
                "one frame per NEW measurement, not a timer: the fresh-frame "
                "rate measured on this box is 5.531 Hz (results 38 C.3, second "
                "window) and a repeat would carry a fresh ts over stale pixels, "
                "which is the quantity E.3 measures"
            ),
            "locked_track": self._locked,
            #: BRIEF 639: what the newest target was built from (`measured` or
            #: `sent`, the fallback), whether it was a held one, and how far
            #: the pose used was from the frame's instant.
            "pose_source": self.pose_source,
            "hold": None if self._held is None else list(self._held),
            #: BRIEF 391: whether the heartbeat runs off the tick, and its gate.
            "beat": {
                "on": self.beat,
                "running": self._beat_thread is not None,
                "poll_ms": round(self.beat_poll_s * 1000.0, 3),
                "tick_alive_s": self.tick_alive_s,
            },
            "sink_detail": sink_detail,
            "counters": {
                "ticks": self.ticks,
                "ticks_stale": self.ticks_stale,
                "targets_built": self.targets_built,
                "targets_sent": self.targets_sent,
                "targets_dropped": self.targets_dropped,
                "targets_no_pose": self.targets_no_pose,
                "targets_from_measured": self.targets_from_measured,
                "targets_from_sent": self.targets_from_sent,
                "targets_held": self.targets_held,
                "targets_held_no_good": self.targets_held_no_good,
                "targets_frame_ts_arrival": self.targets_frame_ts_arrival,
                "releases_sent": self.releases_sent,
                "holds_sent": self.holds_sent,
                "hold_releases_sent": self.hold_releases_sent,
                "lock_changes": self.lock_changes,
                "heartbeats": self.heartbeats,
                "heartbeats_failed": self.heartbeats_failed,
                "beats_off_tick": self.beats_off_tick,
                "beat_polls_withheld": self.beat_polls_withheld,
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
    "DOCUMENT_STOPPED",
    "DOCUMENT_FRAMES",
    "FRAME_TS_ARRIVAL",
    "FRAME_TS_HEADER",
    "frame_instant",
    "GAZE_FILENAME",
    "HEARTBEAT_DIVISOR",
    "HEARTBEAT_HZ",
    "HEARTBEAT_PERIOD_MS",
    "HEARTBEAT_PERIOD_S",
    "BEAT_POLL_S",
    "BEAT_TICK_ALIVE_S",
    "WRITE_INTERVAL_TARGET_MS",
    "WRITE_INTERVAL_WINDOW_S",
    "HOLD_TTL_MS",
    "MEASURED_FRESH_HZ",
    "JOURNAL_ENV",
    "PATH_ENV",
    "PATH_OFF",
    "TARGET_TTL_MS",
    "default_gaze_path",
    "gaze_path_from_env",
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
