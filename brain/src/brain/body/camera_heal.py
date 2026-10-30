"""TASK 140: the camera freeze self-heal, and the two signals it needs.

THE FAULT, MEASURED TWICE. The Pi's app keeps running while the capture
pipeline inside it dies, and `GET /camera/latest.jpg` goes on answering **200
with the last frame it ever got**, for as long as nobody looks. Nothing in the
app, the daemon or any log reads unhealthy.

  * **2026-10-03T23:02:20Z**, 22.5 h undetected. `libcamerasrc` stopped
    delivering (both tee branches 0 Hz, 80,983 empty pulls,
    `camera_pipeline.last_fault` "jpeg_sink: stalled"); the route kept serving
    the same 269,856-byte JPEG; perception's `camera_ok` read 0 for 1,347
    consecutive ticks and nothing watched it; the robot could not wake on
    Ryan's arrival. Fixed by hand at 21:35:11Z the next day with the daemon's
    two-call way back. Recorded at `docs/HANDOFF-PLANNING-SESSION.md:197` and
    `docs/tasks/140-camera-stall-self-heal.md:8-17`.
  * **2026-10-11T21:04:13.754Z**, 25.8 h undetected, found 2026-10-12.
    `X-Frame-Age-Ms: 93,048,378`, `X-Frame-Seq: 2807290`, four fetches across
    12 s returning ONE distinct frame (byte-identical, sha16
    `ae1451f8011bed25`, 243,222 B), `X-Body-Uptime-S: 280,065` (77.8 h -- the
    app never restarted). Frame luma mean 110.78 / stddev 62.02: **well lit,
    just stale**, which is why the complaint was "the camera looks dark".
    After the same two-call restart the age went 93,048,378 ms -> 18 ms and the
    sequence counter restarted and advanced.

================================================================ THE DESIGN

Ryan's decisions, 2026-10-12. Each number below is his; what is written out
here is the reason, so the next person to reach for one of them reads the
argument instead of rediscovering it.

1. TWO INDEPENDENT SIGNALS, BOTH REQUIRED. The trigger is `X-Frame-Age-Ms`
   over `FROZEN_BOUND_S`; the confirmation is two fetches whose bodies are
   byte-identical (sha256). A heal requires BOTH, and **neither is sufficient
   in either direction**:

     * **The age header alone is not enough.** It is the Pi's own claim about
       itself, produced by the same process whose capture has died. A freeze
       whose age field goes on reading fresh -- a cached-frame timestamp
       recomputed per request, a monotonic source that was reset, a clock
       stepped by NTP -- defeats a detector that trusts only the header, and
       that is precisely the failure mode this module exists for. Both
       measured stalls happened to report the age honestly; one sample each
       way is not a property of the firmware.
     * **Identical bytes alone are not enough.** A still, dark, unchanging
       scene can legitimately produce a repeated JPEG, and two fetches taken
       inside one capture interval ALWAYS do -- measured on this link
       2026-10-12T23:06Z on a HEALTHY feed: two fetches 22 ms apart on a
       33.671 ms interval returned the same `X-Frame-Seq: 8522` and the same
       sha16 `12efa309d23fb2d0`. A detector that healed on identical bytes
       would restart the robot's app for standing still, which is worse than
       the fault. `PAIR_GAP_S` is what gives the differing-sha escape its
       chance; the AND with the age trigger is what makes it safe.

   So: a lying-fresh age header means this watcher does not fire and the fault
   lasts (accepted, and named here so a later reader does not mistake it for
   an oversight); a lying-stale age header means it fires only if the bytes
   agree, which they will not on a live feed.

   A non-200, a transport error or an absent `X-Frame-Age-Ms` is NOT this
   watcher's fault to heal: both signals need a served frame, and the
   consecutive count resets. A camera answering 503 or refusing connections is
   perception's DARK path (`perception/ingest_head.py:CameraHealth`) and the
   one thing the retired `AppRestarter` was built for.

2. THE BOUND IS PRINTED, NOT IMPLIED -- see `FROZEN_BOUND_S`.

3. HYSTERESIS AND A CEILING -- `CONSECUTIVE_REQUIRED`, `MIN_HEAL_GAP_S`,
   `HEALS_PER_HOUR`. A self-heal that fires by itself is worse than the fault,
   and this project has the precedent: the head tap of 2026-09-28 "worked once
   then fired 33 times by itself".

   **THE INVARIANT BETWEEN TWO OF THEM IS ON `HEALS_PER_HOUR`.**
   `MIN_HEAL_GAP_S * HEALS_PER_HOUR` must stay STRICTLY under `HOUR_S`, or the
   ceiling can never fire; the first draft was 900 x 4 = 3600, dead equal, and
   the ceiling was unreachable. It is 900 x 3 = 2700 now. Read that comment
   before changing either number.

4. A ROW PER HEAL AND A ROW PER OUTCOME, AND THE `decided` ROW WRITES ON A
   CHANGE OF REASON, NEVER PER TICK -- see `_decided_row` and `_close_run` for
   the rule and `RUN_ROW_OPEN` for the two row shapes. MEASURED, 2026-10-13,
   with `scratchpad/rowrate.py` driving the watcher against the fake robot:
   the first draft wrote a `decided` row every `WATCH_PERIOD_S` tick for as
   long as a freeze lasted, including every refusal -- **118 rows/h** frozen
   and disarmed (all reason `disarmed`) and **123 rows/h** frozen and armed
   against a camera a restart does not fix. Against the real 25.8 h stall that
   is about **3,044 `decided` rows** saying the same sentence 3,044 times.
   Re-measured with the same probe after the rule landed, same three drives:

     frozen + disarmed, 1 h   118 decided  ->  1 decided  (118 rows/h -> 1)
     frozen + armed,    3 h   358 decided  -> 35 decided  (123 rows/h -> 15,
                              + 10 outcome  + 10 outcome   outcome rows in both)
     healthy + armed,   2 h     0          ->  0

   The disarmed 25.8 h stall therefore costs **2** rows -- one `open` and one
   `close` -- against about 3,044; the armed one about 387 against 3,122. The
   armed figure is larger because its reason really does change about 78 times
   in 25.8 h (a heal, then the floor, then the ceiling, then round again), and
   a row per change is the thing being asked for.

   NOTHING IS LOST, and that is checkable rather than asserted: every quantity
   the suppressed rows carried is live in `/health` -- in drive B
   `would_have_healed` still reads 118 against its 1 row -- and
   `suppressed_rows` counts exactly what was dropped, so the identity

       decided ticks  ==  (decided rows - close rows) + suppressed_rows

   holds and a reader can check the rule rather than take it. (`close rows`
   are the ones with `run_row == "close"`; they are the rule's own output and
   not a tick.)

   This project's most frequent
   instrument fault is the instrument reporting the ATTEMPT and not the RESULT
   -- six instances in one night, 2026-10-01 -- and the retired `AppRestarter`
   is that fault's monument: its entire operational history is one
   `app_restart_requested` row at 2026-09-14T17:59:54.085Z with
   `status: None, error: TimeoutError`, and whether the camera healed is not
   derivable from it (`perception/src/perception/ingest_head.py`'s `CameraHealth`: "A self-heal that
   cannot tell whether it healed is not a safety net"). So a DECIDED row says
   a heal was chosen or refused and why, and a separate OUTCOME row carries
   what it ACHIEVED: the age before and after, whether the sha changed, the
   sequence before and after, and the elapsed time. **A heal that ran and did
   not unfreeze the camera is distinguishable from one that worked in the rows
   alone** -- `healed: false` with a `restart_ok: true` beside it.

5. THE RESTART IS THE TWO-CALL FORM, NOT `restart-current-app`
   (`CLAUDE.md:1793-1831`, read 2026-10-12). `stop-current-app`; poll
   `current-app-status` until the app is neither the shell nor in error;
   `start-app/<the app that was running>`; confirm running; then confirm the
   camera by AGE. `brain/console/danger.py:restart_app` is that form, already
   built and already carrying the ERROR-held second stop (task 38 window 5)
   and the 400-is-state-unknown rule, so this module calls it rather than
   writing a third speller of the same sequence.

   THE APP NAME IS READ, NEVER HARDCODED. `danger.current_app` is asked first and
   the name it returns is the name started back. `danger.DEFAULT_APP` is `body`
   and today the Pi runs `body`, but the daemon's "current app" lives in
   `AppManager.current_app` in its own memory and nowhere else
   (`body/src/body/shell/wayback.py` header), so the only truthful source is
   the status call. A watcher that hardcoded `body` would, on the day a
   different app is running, stop that app and start a different one by
   itself.

   `restart-current-app` is refused for three recorded reasons: it answers 400
   for ever once an app is DONE (results 37 B.1.7), it reads the name off the
   process running right now so it cannot select anything else, and it is the
   call the retired restarter used.

   THE WEDGE IS FAILED INTO LOUDLY, NEVER RETRIED. A 400 from the daemon is
   "state unknown", never "nothing happened": on 2026-09-28 04:52:37Z
   `stop-current-app` answered 400, took effect, and left the daemon's field
   at "stopping" for good, with `start-app` saying "already running" and
   `stop-current-app` saying "no app" in the same second. The only lever then
   is the daemon PROCESS -- `sudo systemctl restart reachy-mini-daemon` -- and
   a worker cannot run it; Ryan must. So when `restart_app` returns the
   `repair` hint, this watcher sets `wedged`, writes the row, logs at CRITICAL
   with that command, and **stops healing**. Retrying into a wedged daemon
   cannot work and buries the one line that says what will.

6. `/health`, through `snapshot()`. Five readings told apart by the `reading`
   field, which is the whole of decision 6: `watching` (and healthy),
   `frozen` (watching, the count climbing, not yet healed), `healed` (and the
   camera came back), `not_healed` (a heal ran and the camera did not come
   back), `ceiling` (stopped healing). Plus `blind` for a camera that will not
   answer at all, `wedged` for the daemon state only Ryan can clear, and
   `disarmed` for a watcher whose POST is not armed.

ARMED OFF BY DEFAULT, AND THAT IS NOT A HALF-BUILD. `arm=False` runs the whole
detector and writes the DECIDED row saying "this is where a heal would have
fired", and posts nothing. It is the `AppRestarter`/`ARM_ENV` pattern and it is
kept for its reason: a dated row is evidence the Pi does not keep -- its daemon
journal reached back about a day and a half when that was measured, and both
of these stalls lasted longer than that.

ONE RESTART AT A TIME, ACROSS THE WHOLE PROCESS. Two interleaved stop/start
sequences against this daemon are how its field wedges at "stopping"
(`brain/console/api.py:2307-2311`, task 124). The console's app-restart route
holds `api.app_restart_lock` for exactly that reason, and `app.py`'s wiring
hands this watcher THE SAME OBJECT (`Brain._lifespan`), so the console's route
and this loop cannot both be mid-restart. The lock is taken around the
DECISION, never around the observation -- see `once()` for why.

A CONFLICT RECORDED 2026-10-12 AND RULED 2026-10-13. The repo's own brief
for this task -- `docs/tasks/140-camera-stall-self-heal.md`, written 2026-10-04
by the planning session -- asks for three different things (the shell rebuilds
its own stalled pipeline in-process; the camera route answers 503 rather than
200 on a stale frame; the brain's `/health` and the console show a blind
camera) and states: *"No new ledger row, no new counter beyond what exists
(Ryan, 2026-10-03, on excess instruments)."* That is Ryan's own constraint, not
a brief's preference, and THIS MODULE BREAKS IT: it adds two event names and a
`/health` block.

The rows are kept, because the outcome row is the whole reason this is not the
retired `AppRestarter` -- which recorded the request's failure and not the
action's outcome and therefore had to be re-verified every time it was trusted.
RULED 2026-10-13 (RYAN-DECISIONS 58, his words: "58: keep it"), so the two
rows STAND and are no longer contested; the ruling vindicates the paragraph
above and this note replaces the open question it carried.
The two designs are also complementary rather than rival: items
1 and 2 of that brief are body-side and need a deployed wheel, and a camera
route that answered 503 on a stale frame would make this watcher's `blind`
reading the one that fires instead of `frozen`.
"""

from __future__ import annotations

import asyncio
import contextlib
import datetime as _dt
import hashlib
import json
import logging
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass, replace
from typing import Any

from ..row_keys import (
    CAMERA_HEAL_DECIDED_EVENT,
    CAMERA_HEAL_OUTCOME_EVENT,
    DAEMON_STOPPED_APP_EVENT,
    EVENT,
)
from . import v2

log = logging.getLogger(__name__)

#: The shell's camera route, the same default perception carries
#: (`perception/src/perception/ingest_head.py`'s
#: `DEFAULT_CAMERA_URL`). One GET, one JPEG, the headers in
#: `body/src/body/shell/httpapi.py:17-27`.
DEFAULT_CAMERA_URL = "http://192.168.88.2:8765/camera/latest.jpg"

#: THE BOUND, AND WHERE IT COMES FROM.
#:
#: 120 s is derived from the MEASURED CAPTURE INTERVAL, which is the only
#: quantity that says what a legitimate gap looks like. `X-Frame-Interval-Ms`
#: is the Pi's own capture-to-capture figure: **107.988 ms** in the 2026-10-12
#: stall reading (9.3 fps) and **33.671 ms** measured on the live healthy feed
#: at 2026-10-12T23:06Z (29.7 fps). 120 s is therefore about **1,100 missed
#: frames** at the slower figure and about **3,560** at the faster one. No
#: scheduling hiccup, no WiFi retry, no decoder stall and no autoexposure
#: settle on this link is three orders of magnitude long; the link's own RTT
#: p50 is 21 ms with one 1.04 s outlier in 1,800 requests (results 15 E.2).
#: It is also the figure the original brief already chose for the same robot
#: and the same route (`perception/src/perception/ingest_head.py`'s `FROZEN_AFTER_S`,
#: `RESTART_AFTER_DARK_S = 120.0`), so the two detectors agree on what "long
#: enough to act on" means.
#:
#: IT IS NOT DERIVED FROM THE TWO STALLS, AND MUST NOT BE. 22.5 h and 25.8 h
#: are how long the faults LASTED UNDETECTED -- a property of nobody looking,
#: not of the camera. Sizing a detector on them would be sizing on the
#: evidence: the same number would come out of a fault that lasted a week and
#: out of one Ryan happened to catch in a minute, and it would encode the
#: observer into the threshold.
FROZEN_BOUND_S = 120.0

#: The gap between the two fetches of one observation. Measured reason, not a
#: round number: two fetches 22 ms apart on a healthy 33.671 ms feed came back
#: byte-identical (2026-10-12T23:06:17Z), because the route serves a CACHED
#: frame and nothing new had been captured in between. 1.0 s is ~30 capture
#: intervals at tonight's rate and ~9 at the stall reading's 107.988 ms, so a
#: live feed cannot repeat a frame across the pair, and the confirmation
#: signal is a real second witness rather than a restatement of the first.
PAIR_GAP_S = 1.0

#: HYSTERESIS. Three consecutive frozen observations, not one. One observation
#: is one pair of fetches and can be defeated by any single-shot oddity -- a
#: proxy answering from its own cache, a route restarted between the two
#: fetches, a clock step. Three of them spanning `2 * WATCH_PERIOD_S +
#: 2 * PAIR_GAP_S` (about 62 s at the default period) cannot be a transient,
#: and three is the smallest count that makes a single bad reading harmless
#: while costing only about a minute against a fault whose two instances ran
#: 22.5 and 25.8 HOURS. Two would heal on one bad reading plus one coincidence.
CONSECUTIVE_REQUIRED = 3

#: THE FLOOR BETWEEN HEALS. 15 minutes. The two-call way back itself costs
#: about a minute of robot (60 s without an app, 21:35:11Z to 21:36:11Z on
#: 2026-10-04), the shell's own camera takes ~29 s to reopen the device
#: (results 37 C.9), and the daemon SIGKILLs an app that will not stop inside
#: 20 s. 15 minutes is an order of magnitude past all of that, so a second
#: heal can never land on the first one's recovery and be read as a new fault.
#: The head tap that "worked once then fired 33 times by itself" had no floor.
MIN_HEAL_GAP_S = 900.0

#: THE CEILING. Three heals in a rolling hour, then STOP. The statement it
#: makes is that a camera still frozen after three restarts is NOT a camera a
#: restart fixes, and the right behaviour then is to say so loudly and leave
#: the robot alone: a self-heal that keeps restarting a robot it is not fixing
#: is an outage it is causing. Rolling, not per-clock-hour, so a fault at :58
#: cannot buy six heals in four minutes.
#:
#: THE INVARIANT, AND IT IS THE PRODUCT, NOT EITHER NUMBER ALONE:
#:
#:      MIN_HEAL_GAP_S * HEALS_PER_HOUR  <  HOUR_S     (900 x 3 = 2700 < 3600)
#:
#: STRICTLY under the window, or the cap is decorative. This was found the
#: hard way on 2026-10-12: the first draft of these constants was 900 x 4 =
#: 3600, dead equal, and that makes the ceiling UNREACHABLE. Heals taken as
#: early as the floor permits land at t = 0, 900, 1800, 2700; the fifth
#: decision cannot come before t = 3600, and by then the first has left the
#: rolling window (`now - t < HOUR_S` is false at exactly 3600), so the count
#: the gate reads tops out at THREE against a cap of four and the fifth heal
#: is allowed -- for ever. Simulated over twelve attempts: twelve heals, the
#: ceiling never fired once. The behaviour the ceiling exists to prevent --
#: restarting the robot's app every fifteen minutes on a camera a restart does
#: not fix -- was exactly what the pair produced.
#:
#: WHY THE FIX IS THE CAP AND NOT THE FLOOR (Ryan, 2026-10-12). The other
#: one-line fix was a floor of 870 s, which keeps four attempts an hour.
#: Rejected, with three reasons:
#:
#:   1. A cap of 3 makes the ceiling reachable WITH MARGIN rather than by a
#:      hair. Heals at 0, 900, 1800; the fourth decision at 2700 sees all
#:      three still inside the hour and refuses -- 900 s before the window's
#:      edge, not exactly on it.
#:   2. 870 is a number chosen to dodge an arithmetic coincidence, and that is
#:      the trap. It invites a later reader to ask "why 870?", find no reason
#:      in the physics, and round it back to the clean 900 -- reintroducing
#:      this exact bug with the best of intentions. A cap of 3 against a
#:      15-minute floor has no edge to round off. The constant that fails safe
#:      against a well-meaning future edit is the one to pick.
#:   3. Three attempts already decide the question. The ceiling is not there
#:      to maximise attempts; it is there to tell "transient, and a restart
#:      fixed it" from "a restart does not fix this, stop and say so loudly".
#:      Three restarts across 45 minutes answer that. The fourth buys nothing
#:      and costs another app outage.
#:
#: `tests/rules/test_camera_heal.py:test_the_floor_and_the_cap_leave_the_
#: ceiling_reachable` is the invariant as a guard: it asserts the product is
#: strictly under the window and spells the arithmetic out in its failure
#: message, so the next person to touch either constant gets a red that
#: explains itself. It was the degeneracy test; inverting it rather than
#: deleting it is the whole value of having found this.
HEALS_PER_HOUR = 3
HOUR_S = 3600.0

#: How often an observation is taken. 30 s against a 120 s bound means the
#: bound is crossed at most 30 s before it is seen, and the three-observation
#: hysteresis spans ~62 s, so the whole detection costs about 3 minutes
#: against a fault that has twice run for a day.
WATCH_PERIOD_S = 30.0

#: Per-request timeout. Perception's own figure for the same route and for its
#: reason (`perception/src/perception/ingest_head.py`'s
#: `DEFAULT_TIMEOUT_S`): RTT p50 21 ms, one 1.04 s
#: outlier in 1,800 requests, 3 s is far past the tail.
FETCH_TIMEOUT_S = 3.0

#: How long after the restart confirms `running` before the camera is probed
#: for the verdict. The shell's device reopen measured ~29 s (results 37 C.9),
#: so a probe taken immediately would record a `not_healed` for a camera that
#: was still opening. 45 s is past that with margin, and the verdict's
#: `elapsed_s` carries the real figure so the margin is auditable rather than
#: assumed.
AFTER_SETTLE_S = 45.0

#: BRIEF 322's `/status` URL, the shell's own status route on the same port as
#: the camera. The app's start stamp lives nowhere else: `camera/latest.jpg`'s
#: headers carry `X-Body-Uptime-S`, but a camera that never served has no
#: header to read it off, which is the whole fault.
DEFAULT_STATUS_URL = "http://192.168.88.2:8765/status"

#: BRIEF 322: HOW LONG A STARTED APP MAY SERVE NOTHING BEFORE IT IS A FAULT.
#: 15.0 s, and it is PERCEPTION'S OWN FIGURE for the same question on the same
#: route (`perception/src/perception/ingest_head.py`'s `DARK_AFTER_S`): the
#: interval past which a camera that answers nothing is `dark` rather than
#: between frames. It is mirrored here rather than imported because `brain`
#: must not import `perception`, and
#: `tests/rules/test_camera_heal.py::test_the_never_started_bound_is_
#: perceptions_own_dark_bound` holds the two equal.
#:
#: AND IT IS NOT THE WHOLE FLOOR, WHICH MATTERS BECAUSE THE DEVICE TAKES
#: LONGER THAN THIS TO OPEN. The shell's camera reopen measured ~29 s (results
#: 37 C.9, the figure `AFTER_SETTLE_S` is sized from), so a decision taken at
#: 15 s of uptime would be a decision taken on an app still opening its
#: camera. It cannot be: `consecutive_required` observations are required for
#: any decision, which at the shipped constants puts the earliest possible
#: `never_started` decision at `DARK_AFTER_S + 2 * (WATCH_PERIOD_S +
#: PAIR_GAP_S)` = 77 s of app uptime, comfortably past the open.
#: `test_the_never_started_floor_clears_the_cameras_own_device_open` is that
#: arithmetic as a guard, so neither constant can be lowered into the open
#: window without a red that explains itself.
DARK_AFTER_S = 15.0

#: The measured device open, here only so the guard above has its subject as a
#: number rather than as prose (results 37 C.9).
DEVICE_OPEN_S = 29.0

#: BRIEF 322: THE WINDOW A DAEMON-SIDE APP STOP IS MATCHED AGAINST OUR OWN
#: POSTS IN. The daemon writes `Stopping app <name>` at `manager.py:311`, which
#: is the statement immediately after the route accepts the POST, so the honest
#: gap is one HTTP round trip on this link -- RTT p50 21 ms, one 1.04 s outlier
#: in 1,800 requests (results 15 E.2).
#:
#: 30 s IS THEREFORE DELIBERATELY GENEROUS, AND THE ASYMMETRY IS THE REASON. A
#: window too tight files one of OUR stops as the daemon's, and that row's
#: whole purpose is to say "this outage was not ours" -- a false one is the
#: attribution error this row exists to prevent, pointed the other way. A
#: window too loose only ever misses a daemon stop that happened inside half a
#: minute of a stop of ours, which is the one case a reader can resolve from
#: the `outcome` row sitting beside it. 30 s is also past the daemon's own 20 s
#: `asyncio.wait_for` stop budget (`manager.py:329`), so a line written late in
#: a slow stop of ours is still ours.
POST_MATCH_S = 30.0

#: The unit whose journal carries those lines, and the lookback one scan reads.
#: `journalctl -u reachy-mini-daemon.service -o short-iso`, which is the
#: read-only form every bench measurement of the Pi has used
#: (`bench/10/pi_summary.py:35`, `bench/26/.../measure.md:7`).
DAEMON_UNIT = "reachy-mini-daemon.service"
#: How often the journal is read, and how far back one read looks. The period
#: is ten watch periods: an app stop is a once-in-weeks event and the row is
#: for the RECORD, not for an alarm, so it is read at a tenth of the camera's
#: pace. The lookback is six periods, so a scan that fails or a brain that
#: restarts cannot lose a stop between two reads; the dedup below is what makes
#: the overlap free.
DAEMON_LOG_PERIOD_S = 300.0
DAEMON_LOG_LOOKBACK_S = 1800.0

#: BRIEF 322's ROOT RUNG: THE TWO NAMES, WITH **NO CODE DEFAULT**. A key path
#: or a `user@host` comes from the environment with no code default (CLAUDE.md,
#: incident 162) so that a box without the grant cannot fire by inheriting one.
#: With either absent the rung is UNAVAILABLE, no argv is built, and the row
#: says which name was missing.
ROOT_SSH_KEY_ENV = "BRAIN_PI_SSH_KEY"
ROOT_SSH_TARGET_ENV = "BRAIN_PI_SSH_TARGET"
#: The one root command, spelled as CLAUDE.md spells it: "gx10-1's way back is
#: the app stop/start route, then ONE root command (`sudo -n systemctl restart
#: reachy-mini-daemon`) from its own Pi login; no other `sudo` by any route."
ROOT_SYSTEMCTL = "sudo -n systemctl restart reachy-mini-daemon"

#: `ledger.source`, the same `gateway` every other `body.*` row this process
#: writes wears; the argument is in `brain/row_keys.py` above
#: `BODY_POSE_EVENT`.
LEDGER_SOURCE = "gateway"
WRITER = "brain.body.camera_heal"

#: `snapshot()["reading"]`, decision 6's five states plus the three a reader
#: still has to be able to tell apart.
READING_DISARMED = "disarmed"
READING_WATCHING = "watching"
READING_FROZEN = "frozen"
READING_HEALED = "healed"
READING_NOT_HEALED = "not_healed"
READING_CEILING = "ceiling"
READING_WEDGED = "wedged"
READING_BLIND = "blind"
#: BRIEF 322's two new readings, and each is a fault the ladder CLIMBS rather
#: than a state it reports. `never_started` is a camera that has served no
#: frame since the app's own start -- 2026-10-30, body 0.8.11 running 193 s
#: with motion clean and `jpeg_sink`/`lores_sink` at 0 frames for the app's
#: whole life -- which the `frozen` detector cannot see, because freezing
#: requires a frame to freeze ON. `daemon_wedged` is the daemon's own lock
#: stuck with the two 400s contradicting each other; it outranks everything
#: for the reason `wedged` always did.
READING_NEVER_STARTED = "never_started"
READING_DAEMON_WEDGED = "daemon_wedged"

#: `decided.reason`. One query separates the heals from the refusals and the
#: refusals from each other.
REASON_FROZEN = "frozen"
REASON_DISARMED = "disarmed"
REASON_REFUSED_INTERVAL = "refused_min_interval"
REASON_REFUSED_CEILING = "refused_ceiling"
REASON_REFUSED_WEDGED = "refused_wedged"
#: BRIEF 322. `never_started` sits beside `frozen` as a FAULT reason -- the
#: reason a heal was chosen -- and `daemon_wedged` beside `refused_wedged` as a
#: refusal, told apart from it by its EVIDENCE (the two 400s against a status
#: stuck at "stopping"); both end at the same lever and a reader asking which
#: of the two the robot has seen needs them separable in one query.
REASON_NEVER_STARTED = "never_started"
REASON_DAEMON_WEDGED = "daemon_wedged"

#: THE FAULT KINDS THE LADDER CLIMBS FOR, as the field `Observation.fault`
#: carries. Closed: a `None` fault is "nothing to decide", and these two are
#: MUTUALLY EXCLUSIVE BY CONSTRUCTION -- `frozen` requires two served frames
#: to compare and `never_started` requires that none was served at all -- so no
#: observation can be both and no third value can arrive without this tuple
#: moving.
FAULT_FROZEN = "frozen"
FAULT_NEVER_STARTED = "never_started"
FAULTS: tuple[str, ...] = (FAULT_FROZEN, FAULT_NEVER_STARTED)

#: `decided.rung` / `outcome.rung`: WHICH LEVER THE DECISION REACHED FOR. The
#: app rungs are the two-call way back this module has always taken; the root
#: rung is the daemon PROCESS, the one lever past them, and it is the only one
#: that can clear a wedged daemon. A wedge goes STRAIGHT to the root rung
#: because the app rungs are the thing that is broken: `pi-daemon.md` 1.2
#: enumerates all four API calls and not one of them recovers it.
RUNG_APP = "app"
RUNG_ROOT = "root"

#: `outcome.reason` for a root rung that did NOT run, and the two are told
#: apart because their cures are different people. `root_unavailable` is this
#: box lacking the grant -- one of the two environment names is absent, so no
#: argv was built and the cure is a line in the unit's env file.
#: `root_held` is the classifier refusing a command it is not allowed to issue:
#: the lever was REACHED, the argv exists, and the cure is the person who holds
#: it. CLAUDE.md: the one root command comes from gx10-1's own Pi login and no
#: other `sudo` by any route; a worker's own permission refusal is answered by
#: Ryan in that session.
ROOT_UNAVAILABLE = "root_unavailable"
ROOT_HELD = "root_held"
#: WHO HOLDS IT, on the row. Written out rather than left to a reader's
#: inference, because the whole point of rowing a refusal is that the record
#: shows the lever was reached and whose it is.
ROOT_HOLDER = "Ryan, in gx10-1's own session"

#: `decided.run_row`. THE CHANGE-OF-REASON RULE'S TWO ROW SHAPES, and the
#: reason there are two of them rather than one.
#:
#: A `decided` row is written when the REASON CHANGES, not on every tick. That
#: alone would make the ledger answer "the reason changed" and NOT "how long
#: the run lasted" -- and `/health` cannot answer it either, because a snapshot
#: is a snapshot: after a brain restart the run's extent is gone. This repo has
#: paid for that exact shape: `state.mute`, read once, became "muted since
#: 05:18Z" in seven messages through an unmute and a re-mute, because a STATE
#: row answers "what is it now" and never "how long has it been", and duration
#: questions belong in append-only rows (CLAUDE.md).
#:
#: So a run writes at most two rows and the SECOND one carries the extent:
#:
#:   `open`  -- the first decided tick of a run, written IMMEDIATELY. The
#:              suppression must never swallow the first row of a run: a
#:              reader needs the notice when it happens, and this row is the
#:              anchor whose own `ledger.ts` is the run's T1 in wall time.
#:   `close` -- written when the run ENDS, carrying `run_ticks`,
#:              `run_suppressed`, `run_first_ts`, `run_last_ts`, `run_s` and
#:              `run_closed_by`. One row answers "the camera was frozen and
#:              refused for N ticks from T1 to T2" with no join and no
#:              arithmetic, which is the whole requirement.
#:
#: AND THE CLOSE ROW IS WRITTEN ONLY IF SOMETHING WAS ACTUALLY SUPPRESSED
#: (`run_ticks > 1`). That one clause is what makes the rule MONOTONE: a run of
#: n decided ticks costs 1 row when n == 1 and 2 rows when n > 1, so
#: `rows <= n` for every n and NO sequence of reasons can make this rule write
#: more rows than the per-tick rule it replaces. It is the answer to the
#: oscillation trap -- a reason that flipped every tick under a bare
#: change-of-reason rule would write a row every tick again, and under an
#: unconditional open/close pair it would write TWO. (It cannot flip that fast
#: here anyway, and the structural reason is written out on `_decided_row`.)
RUN_ROW_OPEN = "open"
RUN_ROW_CLOSE = "close"
#: `run_row` on the dict `tick()` RETURNS for a tick whose row the rule
#: suppressed. It never reaches a row, because a suppressed tick writes none --
#: it is here so the return value has the same shape on every tick and a caller
#: or a debug print can tell a suppressed decision from a written one without
#: reading an absence.
RUN_ROW_SUPPRESSED = "suppressed"

#: `decided.run_closed_by` for the three ways a run ends that are not another
#: reason superseding it. The superseding `reason` itself is the fourth and
#: commonest value, so a reader can tell "the refusal changed" from "the
#: camera came back" from "the route stopped answering" from "the brain shut
#: down" without inferring any of them from an absence.
RUN_CLOSED_RECOVERED = "recovered"
RUN_CLOSED_BLIND = "blind"
RUN_CLOSED_HEALED = "healed"
RUN_CLOSED_STOPPED = "stopped"


def _iso(at: float) -> str:
    """Wall-clock ISO with milliseconds, spelled as the sibling modules spell it
    (`brain/body/gaze_policy.py:397`, `brain/body/v2.py:iso_ms`).

    THIS BOX'S OWN CLOCK, and a bare `Z` is only ever that (CLAUDE.md). It is
    here so a run's two ends are READABLE in the row; the run's LENGTH is never
    computed from these two stamps, because the wall clock is NTP-stepped --
    `run_s` comes from the monotonic `clock` instead.
    """
    return v2.iso_ms(_dt.datetime.fromtimestamp(float(at), _dt.UTC))


# ------------------------------------------------------------------ probing


@dataclass(frozen=True)
class Probe:
    """One GET of the camera route, with no pixels kept.

    PRIVACY, AND IT IS A RULE NOT A PREFERENCE. The JPEG is hashed and
    discarded inside `probe_camera`; this object carries a sha256 prefix, a
    byte count and the Pi's own header numbers and NOTHING derived from the
    image. No frame, thumbnail or pixel reaches a row, a log line or the disk.
    """

    at: float
    status: int | None
    age_ms: float | None = None
    seq: int | None = None
    sha16: str | None = None
    nbytes: int | None = None
    interval_ms: float | None = None
    error: str | None = None

    @property
    def served(self) -> bool:
        """A frame both signals can be read from: 200, a body, and an age."""
        return self.status == 200 and self.sha16 is not None and self.age_ms is not None

    def as_dict(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "age_ms": None if self.age_ms is None else round(self.age_ms, 3),
            "seq": self.seq,
            "sha16": self.sha16,
            "nbytes": self.nbytes,
            "error": self.error,
        }


def _header_number(headers: Any, name: str) -> float | None:
    try:
        raw = headers.get(name)
    except Exception:  # noqa: BLE001 -- a header mapping that raises is an absent header
        return None
    if raw is None:
        return None
    try:
        return float(str(raw).replace(",", ""))
    except ValueError:
        return None


def probe_camera(
    url: str = DEFAULT_CAMERA_URL,
    *,
    timeout_s: float = FETCH_TIMEOUT_S,
    clock: Callable[[], float] = time.monotonic,
    opener: Callable[..., Any] = urllib.request.urlopen,
) -> Probe:
    """One GET; sha256 of the body, and the three headers. Never raises.

    `X-Frame-Age-Ms` is a DURATION measured ON THE PI, both ends on the Pi's
    clock, which is the only reason it is usable at all: the Pi's wall clock is
    NTP on a WiFi Pi with no RTC and its monotonic has no shared epoch, so
    `X-Frame-Ts` and `X-Frame-Ts-Mono` must never be differenced against this
    box's clock (`body/src/body/shell/httpapi.py:34-53`). Nothing here does.
    """
    at = clock()
    request = urllib.request.Request(url, method="GET")  # noqa: S310 -- http to the robot
    try:
        with opener(request, timeout=timeout_s) as response:  # noqa: S310
            body = response.read()
            headers = response.headers
            status = response.status
    except urllib.error.HTTPError as exc:
        return Probe(at=at, status=exc.code, error=f"HTTPError {exc.code}")
    except Exception as exc:  # noqa: BLE001 -- an unreachable camera is a result
        return Probe(at=at, status=None, error=f"{type(exc).__name__}: {exc}")
    seq = _header_number(headers, "X-Frame-Seq")
    return Probe(
        at=at,
        status=status,
        age_ms=_header_number(headers, "X-Frame-Age-Ms"),
        seq=None if seq is None else int(seq),
        # The hash, and then the bytes go out of scope. Sixteen hex characters
        # is the notation the two stall readings are recorded in.
        sha16=hashlib.sha256(body).hexdigest()[:16],
        nbytes=len(body),
        interval_ms=_header_number(headers, "X-Frame-Interval-Ms"),
    )


@dataclass(frozen=True)
class AppStatus:
    """BRIEF 322: the shell's own `/status`, read for the APP's start stamp.

    THREE FIELDS AND A READING INSTANT, and every one of them is a quantity
    measured ON THE PI. `uptime_s` is the shell clock's own
    `max(0.0, mono() - started_mono)` -- "since the PROCESS started", contract
    3.10, `body/src/body/shell/clock.py:103-105` -- so it never crosses the two
    boxes' clocks, exactly as `X-Frame-Age-Ms` never does. `frames_seen` is the
    frame source's counter since the app constructed it
    (`body/src/body/shell/framesource.py:300,351`), so it answers "has this
    camera ever served, in THIS app's life" with no inference. `app` is
    `$.app`, read by the same rule `perception/camera_recovery.py:_shell_app`
    reads it by: None is ABSENT and nothing falls back to a name.

    SHAPE READ OFF THE LIVE ROBOT 2026-10-30 (GET
    `http://192.168.88.2:8765/status`, body 0.8.11): `app` "body", `clock`
    `{"uptime_s": 4609.358, "mono_s": 4640.375895, "wall_clock_synced": true,
    ...}`, `camera` `{"frames_seen": 69207, "seq": 69207, "age_ms": 48.929,
    ...}`.

    EVERY FIELD IS OPTIONAL AND `None` MEANS ABSENT. A `/status` that did not
    answer, or answered without a key, is a missing READING and never a zero --
    a `frames_seen` of 0 and a `frames_seen` that could not be read are
    opposite facts, and the first is the whole fault this reader exists for.
    """

    at: float
    status: int | None
    app: str | None = None
    uptime_s: float | None = None
    frames_seen: int | None = None
    error: str | None = None

    @property
    def answered(self) -> bool:
        """200, and the app's own start stamp readable off it."""
        return self.status == 200 and self.uptime_s is not None

    def as_dict(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "app": self.app,
            "uptime_s": None if self.uptime_s is None else round(self.uptime_s, 3),
            "frames_seen": self.frames_seen,
            "error": self.error,
        }


def _status_url_for(camera_url: str) -> str:
    """`/status` on the shell that serves this camera URL.

    DERIVED, NOT A SECOND CONSTANT. The camera route and the status route are
    the same server on the same port (`body/src/body/shell/httpapi.py`'s four
    routes, and the live `/status`'s own `http.routes` lists both), so the one
    URL a caller gives fixes the other. A watcher built against a fake robot on
    an ephemeral loopback port must not silently probe the real Pi's clock, and
    a default constant is exactly how it would.
    """
    base = camera_url.split("/camera/", 1)[0] if "/camera/" in camera_url else (
        camera_url.rstrip("/").rsplit("/", 1)[0])
    return base.rstrip("/") + "/status"


def _node_number(node: Any, key: str) -> float | None:
    if not isinstance(node, dict):
        return None
    raw = node.get(key)
    if raw is None or isinstance(raw, bool):
        return None
    try:
        return float(raw)
    except (TypeError, ValueError):
        return None


def probe_app_status(
    url: str = DEFAULT_STATUS_URL,
    *,
    timeout_s: float = FETCH_TIMEOUT_S,
    clock: Callable[[], float] = time.monotonic,
    opener: Callable[..., Any] = urllib.request.urlopen,
) -> AppStatus:
    """One GET of the shell's `/status`. Never raises.

    The same `urllib` path, timeout and never-raises contract as
    `probe_camera`: an unreachable shell is a RESULT, and the result is an
    `AppStatus` whose every field is None, which `answered` reports as false.
    """
    at = clock()
    request = urllib.request.Request(url, method="GET")  # noqa: S310 -- http to the robot
    try:
        with opener(request, timeout=timeout_s) as response:  # noqa: S310
            raw = response.read()
            status = response.status
    except urllib.error.HTTPError as exc:
        return AppStatus(at=at, status=exc.code, error=f"HTTPError {exc.code}")
    except Exception as exc:  # noqa: BLE001 -- an unreachable shell is a result
        return AppStatus(at=at, status=None, error=f"{type(exc).__name__}: {exc}")
    try:
        node = json.loads(raw.decode("utf-8", "replace"))
    except ValueError as exc:
        return AppStatus(at=at, status=status, error=f"not JSON: {exc}")
    if not isinstance(node, dict):
        return AppStatus(at=at, status=status, error="not a JSON object")
    app = node.get("app")
    frames = _node_number(node.get("camera"), "frames_seen")
    return AppStatus(
        at=at,
        status=status,
        app=(None if app is None or not str(app).strip() else str(app).strip()),
        uptime_s=_node_number(node.get("clock"), "uptime_s"),
        frames_seen=None if frames is None else int(frames),
    )


@dataclass(frozen=True)
class Observation:
    """One pair of fetches and the verdict of the two independent signals."""

    at: float
    first: Probe
    second: Probe
    #: `X-Frame-Age-Ms` over the bound, on the newest of the two fetches.
    trigger: bool
    #: The two bodies are byte-identical.
    confirmed: bool
    why: str
    #: BRIEF 322: WHICH FAULT THIS OBSERVATION IS, one of `FAULTS` or None for
    #: "nothing to decide". It is a FIELD and not a second property beside
    #: `frozen` because the ladder now climbs for two different faults and the
    #: decision has to carry which: a `decided` row whose reason is derived
    #: from a property would make the two indistinguishable in the one query
    #: that asks "what has this camera been doing".
    fault: str | None = None
    #: The `/status` reading the `never_started` verdict rests on, or None when
    #: `/status` was not consulted (a served frame answers the question).
    app: AppStatus | None = None

    @property
    def frozen(self) -> bool:
        """BOTH, and that conjunction is decision 1."""
        return self.trigger and self.confirmed

    @property
    def blind(self) -> bool:
        """Neither signal is readable: not frozen, and not this heal's fault."""
        return not (self.first.served and self.second.served)


def _with_fault(obs: Observation, fault: str | None, *,
               app: AppStatus | None = None, why: str | None = None
               ) -> Observation:
    """The same observation with its fault and its `/status` reading attached.

    `Observation` is frozen on purpose -- it is the record of one pair of
    fetches -- so the classification is a REPLACEMENT and not a mutation, which
    keeps "what was observed" and "what it was called" one object with one
    writer.
    """
    return replace(obs, fault=fault, app=app,
                   why=obs.why if why is None else why)


# ------------------------------------- the root rung, and the journal it reads


def under_test() -> bool:
    """Is this process a test run? Deliberately generous, deliberately unliftable.

    The same three signals, for the same reason, as
    `perception/src/perception/ingest_head.py:under_test`: `PYTEST_CURRENT_TEST`,
    `pytest` imported into this interpreter at all, or an argv[0] that is a
    pytest entry point. No environment variable turns it off.

    SPELLED HERE AND NOT IMPORTED because `brain` must not import `perception`.
    `tests/rules/test_camera_heal.py::test_the_two_under_test_gates_agree`
    drives both functions rather than comparing two bodies.
    """
    if os.environ.get("PYTEST_CURRENT_TEST"):
        return True
    if "pytest" in sys.modules:
        return True
    return os.path.basename(sys.argv[0] or "") in {
        "pytest", "py.test", "_jb_pytest_runner.py"}


def root_argv(env: Any = None) -> tuple[str, ...] | None:
    """The root rung's one command, or None when this box has no grant.

    `None` IS A READING AND NOT A FAILURE: neither name has a code default
    (CLAUDE.md, incident 162), so a box that was never granted the Pi login
    builds no argv and the rung reports `root_unavailable` with the missing
    name on the row. Nothing here falls back to a host, a user or a key.
    """
    env = os.environ if env is None else env
    key = (env.get(ROOT_SSH_KEY_ENV) or "").strip()
    target = (env.get(ROOT_SSH_TARGET_ENV) or "").strip()
    if not key or not target:
        return None
    return ("ssh", "-o", "BatchMode=yes", "-i", key, target, ROOT_SYSTEMCTL)


def hold_root_command(argv: tuple[str, ...] | None) -> dict[str, Any]:
    """THE DEFAULT CLASSIFIER FOR THE ROOT RUNG, AND IT REFUSES.

    THIS IS THE SHIPPED BEHAVIOUR, NOT A STUB. The root command is the one
    `sudo` CLAUDE.md permits on this robot and it is NOT the brain's to issue:
    *"gx10-1's way back is the app stop/start route, then ONE root command
    (`sudo -n systemctl restart reachy-mini-daemon`) from its own Pi login; no
    other `sudo` by any route"*, and a worker's own permission refusal is
    answered by Ryan in that session. It was answered that way on 2026-10-30:
    both this box's classifier and brief 319's agent refused the command, Ryan
    ran it himself at about 07:40Z, it returned *"Job for
    reachy-mini-daemon.service canceled"*, the Pi dropped off the network and
    he power-cycled it at 07:45Z.

    SO WHAT THE RUNG PRODUCES IS A ROW, AND THE ROW IS THE POINT. The refusal
    is written as the outcome row's `reason` with `holder` beside it, so the
    record shows the lever was REACHED and whose it is -- which is the one
    thing a CRITICAL log line left to be inferred, and the thing nobody could
    reconstruct this morning without reading two sessions.

    A caller with the grant and a decision to spend it injects its own `root`;
    this signature is what it must match.
    """
    return {
        "ok": False,
        "refused": True,
        "reason": ROOT_UNAVAILABLE if argv is None else ROOT_HELD,
        "holder": None if argv is None else ROOT_HOLDER,
        "why": (
            f"{ROOT_SSH_KEY_ENV} or {ROOT_SSH_TARGET_ENV} is absent, so no "
            "root command was built: this box has no Pi login to run it from"
            if argv is None else
            f"the root command ({ROOT_SYSTEMCTL}) is the one `sudo` this robot "
            f"permits and it is not the brain's to issue; it is {ROOT_HOLDER}'s"
        ),
    }


def run_root_command(argv: tuple[str, ...], timeout_s: float = 60.0
                     ) -> dict[str, Any]:
    """Run the root command. `(ok, returncode, text)` on a dict. Never raises.

    **A TEST CAN NEVER REACH THE REAL PI THROUGH THIS FUNCTION**, and the
    refusal is here rather than in `tests/conftest.py` because that file's
    outbound-socket guard says in its own text that it is this interpreter's
    only and does not reach a subprocess. Being under pytest blocks it
    unconditionally and no environment variable lifts it; a test that drives
    the root rung injects its own `root`.

    NOT WIRED AS THE DEFAULT. `hold_root_command` is, for the reason written on
    it. This exists so that the day Ryan grants the box the lever, what gets
    wired is a function that was written and read, and not one invented in the
    minute the robot is down.
    """
    if under_test():
        raise RuntimeError(
            "this is a test run (pytest); the root command is never spawned "
            "from one, and no environment variable lifts this. A test drives "
            "the root rung through an injected `root`.")
    try:
        #: A LIST, NEVER A SHELL, and `shell=` is not passed.
        done = subprocess.run(  # noqa: S603 -- an argv built from two env names
            list(argv), capture_output=True, text=True, timeout=timeout_s,
            check=False)
    except Exception as exc:  # noqa: BLE001 -- a spawn that failed is a result
        return {"ok": False, "refused": False, "reason": ROOT_HELD,
                "holder": ROOT_HOLDER, "why": f"{type(exc).__name__}: {exc}"}
    text = ((done.stdout or "") + (done.stderr or "")).strip()[:500]
    return {"ok": done.returncode == 0, "refused": False,
            "returncode": done.returncode, "why": text or None,
            "reason": None if done.returncode == 0 else ROOT_HELD,
            "holder": None if done.returncode == 0 else ROOT_HOLDER}


#: `journalctl -o short-iso`'s leading stamp, and then the daemon's own
#: sentence. THE STAMP IS PARSED, NEVER GREPPED AND NEVER TAKEN BY OFFSET: the
#: line's shape is `2026-10-30T06:52:25+0000 reachy-mini ...[pid]: Stopping app
#: body`, and a line whose leading field does not parse as a time is not a
#: dated event and is skipped rather than filed under the scan's own clock.
#:
#: `Stopping app <name>` IS THE DAEMON'S OWN LINE, at `manager.py:311` --
#: `docs/rules/pi-daemon.md` section 2 item 5 reads the same journal for the
#: same string. It is written on every stop, ours and the daemon's alike, which
#: is exactly why the discriminator is the JOIN against our POSTs and never a
#: word on the line itself.
_JOURNAL_LINE = re.compile(
    r"^(?P<ts>\S+)\s+.*?Stopping app\s+(?P<app>[^\s,;]+)", re.IGNORECASE)


def parse_daemon_stops(text: str) -> list[dict[str, Any]]:
    """Every `Stopping app <name>` line, as `{at: epoch, app, line}`.

    `at` IS AN EPOCH FLOAT from the line's own parsed stamp, so the window the
    caller matches against our POSTs is measured in the same units on both
    sides. A stamp with no timezone is read as UTC, which is what
    `-o short-iso` gives on a box whose journal is UTC; the Pi runs BST and
    `short-iso` carries `+0100` explicitly, so the offset is never assumed.
    """
    out: list[dict[str, Any]] = []
    for line in text.splitlines():
        match = _JOURNAL_LINE.match(line.strip())
        if match is None:
            continue
        raw = match.group("ts").replace("Z", "+00:00")
        try:
            when = _dt.datetime.fromisoformat(raw)
        except ValueError:
            continue
        if when.tzinfo is None:
            when = when.replace(tzinfo=_dt.UTC)
        out.append({"at": when.timestamp(), "app": match.group("app"),
                    "line": line.strip()[:300]})
    return out


def read_daemon_journal(since_epoch: float, *, env: Any = None,
                        timeout_s: float = 20.0) -> str:
    """The daemon's journal since `since_epoch`, read over the Pi login.

    READ-ONLY, and the same form every bench reading of this unit has used:
    `journalctl -u reachy-mini-daemon.service -o short-iso --no-pager
    --since @<epoch>`. No `sudo`, no write, no app call.

    Refused under pytest for the reason written on `run_root_command`, and
    returns `""` when the box has no Pi login -- an absent grant is an absent
    reading, and the caller reports it as the reason rather than as no stops.
    """
    if under_test():
        raise RuntimeError(
            "this is a test run (pytest); the Pi's journal is never read by "
            "spawning ssh from one. A test injects its own `journal`.")
    argv = root_argv(env)
    if argv is None:
        return ""
    ssh = list(argv[:-1]) + [
        f"journalctl -u {DAEMON_UNIT} -o short-iso --no-pager "
        f"--since @{int(since_epoch)}"]
    done = subprocess.run(  # noqa: S603 -- an argv built from two env names
        ssh, capture_output=True, text=True, timeout=timeout_s, check=False)
    return done.stdout or ""


# ------------------------------------------------------------------ the heal


class CameraHealWatcher:
    """Watches the camera's two signals and takes the two-call way back.

    Everything that talks to the robot is injected, so a test drives a fake
    daemon and a fake camera endpoint and the real Pi is never addressed:
    `fetch` (one `Probe`), `call` (`(base, path, method) -> (status, body)`,
    `danger._call`'s signature) and `restart` (`danger.restart_app`'s).
    """

    def __init__(
        self,
        *,
        fetch: Callable[[], Probe] | None = None,
        status_fetch: Callable[[], AppStatus] | None = None,
        call: Callable[..., tuple[int | None, Any]] | None = None,
        restart: Callable[..., dict[str, Any]] | None = None,
        root: Callable[[tuple[str, ...] | None], dict[str, Any]] | None = None,
        journal: Callable[[float], str] | None = None,
        env: Any = None,
        camera_url: str = DEFAULT_CAMERA_URL,
        status_url: str | None = None,
        daemon_base: str | None = None,
        arm: bool = False,
        ledger: Callable[[dict[str, Any]], Any] | None = None,
        clock: Callable[[], float] = time.monotonic,
        wall: Callable[[], float] = time.time,
        sleep: Callable[[float], None] = time.sleep,
        lock: Any = None,
        bound_s: float = FROZEN_BOUND_S,
        dark_after_s: float = DARK_AFTER_S,
        pair_gap_s: float = PAIR_GAP_S,
        consecutive_required: int = CONSECUTIVE_REQUIRED,
        min_heal_gap_s: float = MIN_HEAL_GAP_S,
        heals_per_hour: int = HEALS_PER_HOUR,
        period_s: float = WATCH_PERIOD_S,
        after_settle_s: float = AFTER_SETTLE_S,
        daemon_log_period_s: float = DAEMON_LOG_PERIOD_S,
        session_id: str = "",
    ) -> None:
        from ..console import danger  # local: the console package pulls fastapi

        self.camera_url = camera_url
        self.daemon_base = (daemon_base or danger.daemon_base()).rstrip("/")
        self._call = call if call is not None else danger._call
        self._restart = restart if restart is not None else danger.restart_app
        #: ONE SPELLER FOR THE DAEMON SURFACE. The app-name read goes through
        #: `console/danger.py`, which owns every other call to this daemon, so
        #: `current-app-status`'s shape -- `info.name`, the bare `null`, the
        #: 400 that means "state unknown" -- is parsed in one place and not
        #: here as well. The fake daemon in the tests reaches it through the
        #: injected `call`, so the real parser is what the tests exercise.
        self._current_app = danger.current_app
        self._fetch = fetch if fetch is not None else (
            lambda: probe_camera(self.camera_url, clock=clock))
        #: BRIEF 322. `/status` DEFAULTS OFF THE CAMERA URL, not off a second
        #: constant: they are the same port on the same shell, and a watcher
        #: built against a fake robot (or a second robot) would otherwise probe
        #: one box's camera and another's app clock. The explicit `status_url`
        #: overrides it.
        self.status_url = status_url or _status_url_for(camera_url)
        self._status_fetch = status_fetch if status_fetch is not None else (
            lambda: probe_app_status(self.status_url, clock=clock))
        #: THE ROOT RUNG'S EXECUTOR, AND THE DEFAULT REFUSES. See
        #: `hold_root_command`: the refusal is the shipped behaviour and what
        #: it produces is the row.
        self._root = root if root is not None else hold_root_command
        #: The daemon's journal reader. `None` here does NOT mean "read it with
        #: the default": it means this watcher reads no journal at all unless a
        #: caller hands it one, because the read spawns ssh and the arming
        #: decision belongs to the wiring and not to a constructor default.
        self._journal = journal
        #: The environment the root rung's grant is read from, INJECTED so a
        #: test can grant or withhold it without touching this process's own.
        #: Read at DECISION time, never at construction, for
        #: `recovery_arm_reason`'s stated reason: a long-running process must
        #: not carry an arming decision taken hours earlier.
        self._env = os.environ if env is None else env
        self.arm = bool(arm)
        self.ledger = ledger
        self.clock = clock
        #: TWO CLOCKS, AND THEY DO DIFFERENT JOBS. `clock` is monotonic and is
        #: what every bound, floor, ceiling and duration in this module is
        #: measured against. `wall` exists only so a run's two ends are
        #: READABLE in a row (`run_first_ts`, `run_last_ts`) -- a monotonic
        #: value means nothing to a reader and nothing across a restart. A
        #: duration is never differenced out of the two wall stamps.
        self.wall = wall
        self.sleep = sleep
        self.lock = lock
        self.bound_s = float(bound_s)
        self.dark_after_s = float(dark_after_s)
        self.pair_gap_s = float(pair_gap_s)
        self.consecutive_required = int(consecutive_required)
        self.min_heal_gap_s = float(min_heal_gap_s)
        self.heals_per_hour = int(heals_per_hour)
        self.period_s = max(1.0, float(period_s))
        self.after_settle_s = float(after_settle_s)
        self.daemon_log_period_s = max(1.0, float(daemon_log_period_s))
        self.session_id = session_id
        self.wedge_repair = danger.WEDGE_REPAIR
        #: `danger`'s own word for brief 322's wedge, bound here for the same
        #: reason `wedge_repair` and `current_app` are: the daemon surface has
        #: ONE speller and this module is not a second one.
        self.wedge_two_400s = danger.WEDGE_TWO_400S
        self.wedge_stopping = danger.WEDGE_STOPPING

        #: `/health`.
        self.observations = 0
        self.consecutive = 0
        self.heals = 0
        #: THE THREE FAILURES ARE THREE COUNTERS, not one. A restart the daemon
        #: refused, a restart that ran and left the camera frozen, and a heal
        #: that never issued because the daemon named no app are different
        #: faults with different fixes, and a single `heals_failed` would be
        #: the attempt-not-the-result fault wearing a counter.
        self.restarts_failed = 0
        self.heals_not_healed = 0
        self.refused_ceiling = 0
        self.refused_interval = 0
        self.would_have_healed = 0
        self.blind_observations = 0
        self.errors = 0
        self.last_error: str | None = None
        self.wedged = False
        #: WHICH WEDGE, and it is a separate field from `wedged` because the
        #: two have the same lever and different evidence
        #: (`danger.WEDGE_STOPPING` / `danger.WEDGE_TWO_400S`). `None` while
        #: `wedged` is false.
        self.wedge_kind: str | None = None
        #: BRIEF 322's THREE READINGS, AS THREE COUNTERS, for the reason the
        #: three failures are three counters above: a `never_started` camera, a
        #: wedged daemon and a stop the daemon took by itself are different
        #: faults with different fixes and different owners, and one number
        #: over all three would be the attempt-not-the-result fault wearing a
        #: counter. They are what `/health.body.camera_heal.readings` carries.
        #:
        #: `never_started_observations` IS NOT A PARTITION WITH
        #: `blind_observations` AND THAT IS DELIBERATE: a `never_started`
        #: observation really did fail to read a frame, so it counts in both,
        #: and `never_started_observations <= blind_observations` holds for
        #: every run. Subtracting them gives "blind for some other reason",
        #: which is the quantity a reader actually wants.
        self.never_started_observations = 0
        self.daemon_wedged_seen = 0
        self.daemon_stopped_app_rows = 0
        #: The root rung's own two counters: reached, and refused. A rung
        #: reached and refused is the state the record has to show, so the
        #: refusal has a number of its own and not an absence.
        self.root_rungs = 0
        self.root_refusals = 0
        self.last_root: dict[str, Any] | None = None
        self.last_app_status: AppStatus | None = None
        #: The monotonic instant the last SERVED frame was seen, and `None` for
        #: "this process has never seen one". It is the fallback discriminator
        #: for `never_started` when `/status` carries no `frames_seen`; the
        #: Pi's own counter is preferred because it reaches back to the APP's
        #: start and this field only reaches back to the brain's.
        self._served_at: float | None = None
        #: The fault kind of the run of consecutive observations in progress,
        #: so a change of fault restarts the hysteresis instead of continuing
        #: another fault's count.
        self._fault_kind: str | None = None
        #: WALL stamps of the app-route POSTs this process has issued, pruned
        #: to `DAEMON_LOG_LOOKBACK_S`. The join behind `daemon_stopped_app`.
        self._our_posts: list[float] = []
        #: `(iso, app)` of every daemon-side stop already rowed, so an
        #: overlapping scan costs nothing and no stop is rowed twice.
        self._stops_rowed: set[tuple[str, str]] = set()
        self._last_log_scan: float | None = None
        self.daemon_log_reason: str | None = None
        self.last_probe: Probe | None = None
        self.last_observation: Observation | None = None
        self.last_outcome: dict[str, Any] | None = None
        #: The outcome of a heal taken during the CURRENT frozen episode, and
        #: None once the feed recovers. `last_outcome` answers "what did the
        #: last heal achieve" for ever; this answers "has a heal already been
        #: tried against the freeze happening RIGHT NOW", which is the only
        #: thing that separates `frozen` from `not_healed` in `reading()`.
        self._episode_outcome: dict[str, Any] | None = None
        self.rows = 0
        #: THE CHANGE-OF-REASON RULE'S OWN COUNTER, and it is in `/health` for
        #: the same reason every other counter here is: the rule's whole
        #: defence is "nothing is lost, the quantities are live", and a reader
        #: cannot check that without knowing how many rows were NOT written.
        #: A `decided` row count that disagrees with `observations` is then a
        #: fact about the rule and not a missing writer.
        self.suppressed_rows = 0
        #: THE OPEN RUN. One maximal stretch of consecutive decided ticks that
        #: all gave the SAME reason. `None` reason means no run is open, which
        #: is the state between episodes -- and it is reset at every episode
        #: boundary (`_close_run`) precisely so the first decided tick of the
        #: NEXT episode cannot be read as a continuation and suppressed.
        self._run_reason: str | None = None
        self._run_seq = 0
        self._run_ticks = 0
        #: COUNTED, not derived as `ticks - 1`, because a run can have ticks
        #: that were WRITTEN past its first: a row whose `healing` is true is
        #: never suppressed (see `_decided_row`). `run_suppressed > 0` is also
        #: the close row's own condition, so it has to be the real count.
        self._run_suppressed = 0
        self._run_first: float | None = None
        self._run_first_wall: float | None = None
        self._run_last: float | None = None
        self._run_last_wall: float | None = None
        #: The open row's payload, kept so the close row carries every field
        #: the open row had and a reader's query cannot trip on a key that is
        #: present on one shape and absent on the other.
        self._run_payload: dict[str, Any] | None = None
        #: The readings of the run's LAST DECIDED tick -- not of the
        #: observation that ENDED the run, which is a different (and usually
        #: healthy) frame. The close row's job is to describe the run.
        self._run_last_readings: dict[str, Any] | None = None
        self._heal_times: list[float] = []
        self._task: Any = None

    # -- one observation ---------------------------------------------------

    def observe(self) -> Observation:
        """Two fetches `pair_gap_s` apart, and the two signals read off them.

        The ORDER is deliberate: the age trigger is read off the SECOND fetch,
        the newest of the two, so a frame that arrived between the two fetches
        clears the trigger rather than being averaged into it.
        """
        first = self._fetch()
        self.sleep(self.pair_gap_s)
        second = self._fetch()
        self.last_probe = second
        self.observations += 1

        if not (first.served and second.served):
            why = (f"no readable frame (status {first.status}/{second.status}"
                   f"{', ' + str(second.error) if second.error else ''})")
            self.blind_observations += 1
            obs = Observation(at=second.at, first=first, second=second,
                              trigger=False, confirmed=False, why=why)
        else:
            trigger = (second.age_ms or 0.0) >= self.bound_s * 1000.0
            confirmed = first.sha16 == second.sha16
            if trigger and confirmed:
                why = (f"age {second.age_ms:.0f} ms over the {self.bound_s:.0f} s bound "
                       f"AND two fetches byte-identical ({second.sha16})")
            elif trigger:
                # THE ARM THAT STOPS A LYING HEADER CAUSING A RESTART.
                why = (f"age {second.age_ms:.0f} ms over the bound but the two fetches "
                       f"differ ({first.sha16} -> {second.sha16}); the feed is live")
            elif confirmed:
                why = (f"two fetches byte-identical ({second.sha16}) but age "
                       f"{second.age_ms:.0f} ms is inside the bound; a still scene "
                       f"is not a frozen one")
            else:
                why = f"age {second.age_ms:.0f} ms, frames differing"
            obs = Observation(at=second.at, first=first, second=second,
                              trigger=trigger, confirmed=confirmed, why=why)

        if first.served or second.served:
            # THE ONE WRITER OF `_served_at`, and it is the OBSERVATION half:
            # a served frame is the only evidence that this camera has ever
            # worked, and it is recorded whichever of the pair carried it.
            self._served_at = obs.at
        obs = self._classify(obs)

        if obs.fault is not None:
            if obs.fault != self._fault_kind:
                # A DIFFERENT FAULT IS A DIFFERENT EPISODE, so the hysteresis
                # starts again rather than inheriting a count earned by the
                # other one. The two faults are mutually exclusive per
                # observation (`FAULTS`), and a transition between them means
                # the camera's behaviour changed under the watcher -- which is
                # the one thing three consecutive observations exist to be
                # sure of.
                self._close_run(RUN_CLOSED_RECOVERED)
                self.consecutive = 0
                self._episode_outcome = None
                self._fault_kind = obs.fault
            self.consecutive += 1
        else:
            self.consecutive = 0
            self._fault_kind = None
            self._episode_outcome = None
            # THE EPISODE ENDED, SO THE RUN ENDED. This is the one place the
            # consecutive count resets on an observation, so it is the honest
            # site for the close: anything else would leave `_run_reason` set
            # across the gap and the first decided tick of the NEXT freeze
            # would read as a continuation of the last one and be suppressed.
            # `blind` and `recovered` are told apart rather than collapsed,
            # because a route that stopped answering and a camera that came
            # back are opposite facts (decision 1: the first is perception's
            # DARK path, not this watcher's).
            self._close_run(
                RUN_CLOSED_BLIND if obs.blind else RUN_CLOSED_RECOVERED)
        self.last_observation = obs
        return obs

    def _classify(self, obs: Observation) -> Observation:
        """BRIEF 322: WHICH FAULT, IF ANY -- the one place `fault` is decided.

        `frozen` IS UNCHANGED and is still decision 1's conjunction. The new
        branch is the one the 2026-10-30 outage walked through untouched:

        A CAMERA THAT HAS SERVED NO FRAME SINCE THE APP'S OWN START. Body
        0.8.11 ran 193 s from 06:49:14Z with motion clean -- 0 faults, 8,462 of
        8,462 sends acknowledged, 0 clamped -- and produced NO frame from its
        first 10 s window: libcamera registered, both branches configured,
        `jpeg_sink` and `lores_sink` at 0 frames per window for the app's whole
        life. Perception wrote 20 `camera_fault` rows in that window and this
        watcher read `heals: 0, armed: false`, because every detector pointed
        at the camera needed a frame to compare against: `frozen` needs two
        served frames to find identical, and `blind` is a route that will not
        answer, which this watcher owns as explicitly NOT its fault (decision
        1, perception's DARK path). A camera that never serves falls between
        them, and fell between them for the length of the outage.

        SO THE DISCRIMINATOR IS THE APP'S OWN CLOCK, AND IT IS READ ONLY WHEN
        THERE IS A QUESTION. `/status` is consulted on an observation that read
        no frame and never on one that did -- a served frame answers "has this
        camera started" with no second call -- so a healthy robot pays nothing
        for this branch.

        THE THREE THINGS THAT MUST ALL HOLD, and each `None` is ABSENT:

          1. `/status` ANSWERED with the app's own `uptime_s`. A shell that
             did not answer is not evidence about its camera: that is `blind`,
             and `blind` is what this returns.
          2. The app has been up at least `dark_after_s`. Under it, a camera
             with no frame yet is a camera opening its device.
          3. NO FRAME SINCE THAT START. Preferred reading: the Pi's own
             `camera.frames_seen` is 0 -- the frame source's counter since the
             app constructed it, so it is literally "in this app's life".
             Fallback, when `/status` carries no counter: this process has seen
             no served frame since the instant the app started, computed as
             `status.at - uptime_s` on THIS box's monotonic. The fallback is
             second because it reaches back only to the brain's own start,
             which is why a `frames_seen` of 69,207 beats it: a brain restarted
             mid-outage would otherwise read a camera that served for hours as
             one that never started.
        """
        if obs.frozen:
            return _with_fault(obs, FAULT_FROZEN)
        if obs.first.served or obs.second.served:
            return obs
        status = self._read_app_status()
        if status is None or not status.answered:
            return _with_fault(obs, None, app=status)
        uptime = float(status.uptime_s or 0.0)
        if uptime < self.dark_after_s:
            return _with_fault(obs, None, app=status)
        if status.frames_seen is not None:
            if status.frames_seen > 0:
                return _with_fault(obs, None, app=status)
        elif not (self._served_at is None
                  or self._served_at < (status.at - uptime)):
            return _with_fault(obs, None, app=status)
        self.never_started_observations += 1
        served = ("the Pi's own frames_seen is 0"
                  if status.frames_seen is not None else
                  "this process has seen no served frame since the app started")
        why = (f"the app {status.app!r} has been up {uptime:.1f} s, past the "
               f"{self.dark_after_s:.0f} s bound, and has served NO frame: "
               f"{served} (status {obs.second.status}/{obs.first.status})")
        return _with_fault(obs, FAULT_NEVER_STARTED, app=status, why=why)

    def _read_app_status(self) -> AppStatus | None:
        """One `/status`, never raising, remembered for `/health`."""
        try:
            status = self._status_fetch()
        except Exception as exc:  # noqa: BLE001 -- an unreadable status is a result
            self._fault("status", exc)
            return None
        self.last_app_status = status
        return status

    # -- one tick ----------------------------------------------------------

    def observe_step(self) -> Observation | None:
        """One observation, and whether it has EARNED a decision.

        `None` means "nothing to decide": the feed is healthy, blind, or frozen
        but not yet for `consecutive_required` observations. Never raises.

        THE TICK IS IN TWO HALVES SO THE LOCK CAN HOLD ONE OF THEM, and they
        are two METHODS rather than two code paths: `tick()` below composes
        them for a synchronous caller and `once()` composes them under the
        lock for the loop, so the decision sequence has one speller.
        """
        try:
            obs = self.observe()
        except Exception as exc:  # noqa: BLE001 -- the loop outlives any one probe
            self._fault("observe", exc)
            return None
        if obs.fault is None or self.consecutive < self.consecutive_required:
            return None
        return obs

    def decide_step(self, obs: Observation) -> dict[str, Any] | None:
        """The gates, and the heal if they all open. Never raises."""
        try:
            return self._decide(obs)
        except Exception as exc:  # noqa: BLE001
            self._fault("decide", exc)
            return None

    def tick(self) -> dict[str, Any] | None:
        """Observe, and heal if every gate opens. Returns the decision or None.

        The synchronous composition, for a caller with no loop under it. The
        loop uses `once()`, which is this with the lock around the second half.
        """
        obs = self.observe_step()
        return None if obs is None else self.decide_step(obs)

    def _decide(self, obs: Observation) -> dict[str, Any]:
        """The gates, in the order that makes the FIRST refusal the recorded one.

        Wedge, then the floor, then the ceiling, then the arm -- the arm last
        and deliberately, so a disarmed box still writes the dated row saying
        "this is where a heal would have fired", which is evidence the Pi's own
        journal does not keep.
        """
        now = self.clock()
        self._heal_times = [t for t in self._heal_times if now - t < HOUR_S]
        #: THE FAULT NAMES THE REASON, AND THE FLOOR AND THE CEILING DO NOT
        #: CARE WHICH IT IS. Brief 322: `never_started` climbs the SAME ladder
        #: as `frozen` -- the wedge gate, then the floor, then the ceiling,
        #: then the arm, in that order -- because the lever is the same lever
        #: (an app restart), the cost of pulling it is the same cost, and a
        #: second rate budget would be two budgets spending one robot.
        fault = obs.fault or FAULT_FROZEN
        decided: dict[str, Any] = {
            EVENT: CAMERA_HEAL_DECIDED_EVENT,
            "session_id": self.session_id,
            "reason": (REASON_NEVER_STARTED if fault == FAULT_NEVER_STARTED
                       else REASON_FROZEN),
            "fault": fault,
            "why": obs.why,
            "bound_s": self.bound_s,
            "consecutive": self.consecutive,
            "consecutive_required": self.consecutive_required,
            "age_ms": round(obs.second.age_ms or 0.0, 3),
            "seq": obs.second.seq,
            "sha16": obs.second.sha16,
            "nbytes": obs.second.nbytes,
            "heals_in_hour": len(self._heal_times),
            "heals_per_hour": self.heals_per_hour,
            "armed": self.arm,
            "healing": False,
            "rung": RUNG_APP,
        }
        if fault == FAULT_NEVER_STARTED:
            # THE READING RIDES ON ITS OWN DECIDED ROW. `age_ms`, `seq` and
            # `sha16` are all None on this fault by construction -- there was
            # no frame -- so a row that carried only those would say nothing
            # about why a heal was chosen. These four fields are the evidence.
            status = obs.app
            decided["dark_after_s"] = self.dark_after_s
            decided["app"] = None if status is None else status.app
            decided["app_uptime_s"] = (
                None if status is None or status.uptime_s is None
                else round(status.uptime_s, 3))
            decided["frames_seen"] = None if status is None else status.frames_seen
            decided["served_since_app_start"] = False

        if self.wedged:
            #: BRIEF 322: A WEDGE GOES STRAIGHT TO THE ROOT RUNG, and it is the
            #: gate order that makes that true rather than a second branch: the
            #: wedge is read FIRST, so the floor, the ceiling and the arm are
            #: never consulted and NO APP RUNG IS ATTEMPTED. `pi-daemon.md` 1.2
            #: enumerates every call in the daemon's API and not one of them
            #: recovers this state, so trying one is an outage we would be
            #: causing on a robot that is already down.
            decided["reason"] = (
                REASON_DAEMON_WEDGED if self.wedge_kind == self.wedge_two_400s
                else REASON_REFUSED_WEDGED)
            decided["wedge"] = self.wedge_kind
            decided["repair"] = self.wedge_repair
            decided["rung"] = RUNG_ROOT
            self.daemon_wedged_seen += 1
            log.critical(
                "camera heal: the camera has a %s fault (%s) and the daemon is WEDGED "
                "(%s); the app rungs cannot help, so the ladder is at its root rung. "
                "The only lever is the daemon process: %s",
                fault, obs.why, self.wedge_kind, self.wedge_repair)
            self._decided_row(decided)
            decided["outcome"] = self._root_rung(obs, now, fault=fault)
            return decided

        last = self._heal_times[-1] if self._heal_times else None
        if last is not None and (now - last) < self.min_heal_gap_s:
            self.refused_interval += 1
            decided["reason"] = REASON_REFUSED_INTERVAL
            decided["next_allowed_in_s"] = round(self.min_heal_gap_s - (now - last), 3)
            log.warning("camera heal: %s, but the last heal was %.0f s ago and the "
                        "floor is %.0f s; not healing", fault, now - last,
                        self.min_heal_gap_s)
            self._decided_row(decided)
            return decided

        if len(self._heal_times) >= self.heals_per_hour:
            self.refused_ceiling += 1
            decided["reason"] = REASON_REFUSED_CEILING
            # LOUDLY, because this is the state in which the robot is blind AND
            # nothing further will be attempted automatically.
            #
            # EVERY NUMBER IN THIS SENTENCE COMES FROM A VARIABLE, AND THE TWO
            # THAT MUST AGREE COME FROM THE SAME ONE. The first draft read "a
            # camera that FOUR app restarts did not fix" beside `%d heals in
            # the last hour` from `len(self._heal_times)`, against a
            # `HEALS_PER_HOUR` of 3 -- a leftover of the refuted 900x4 pair,
            # contradicting its own `%d` in the same breath. An unasserted
            # operator string is how a wrong number reaches a person, so the
            # word is gone: `taken` is substituted at both places the count
            # appears, which makes disagreement impossible rather than
            # unlikely, and the cap is printed from the constant beside it.
            # `tests/rules/test_camera_heal.py::test_the_ceiling_line_names_
            # the_real_cap_and_spells_no_number_in_words` is the assertion that
            # would have caught it.
            taken = len(self._heal_times)
            log.critical(
                "camera heal: CEILING HIT -- the camera is STILL faulted (%s) after %d app "
                "restarts inside the last hour, at a ceiling of %d an hour. Healing has "
                "STOPPED: a camera that %d app restarts did not fix is not a camera a "
                "restart fixes. This needs a person.",
                obs.why, taken, self.heals_per_hour, taken)
            self._decided_row(decided)
            return decided

        if not self.arm:
            self.would_have_healed += 1
            decided["reason"] = REASON_DISARMED
            log.warning("camera heal: this is where a heal would have fired (%s); "
                        "the POST is not armed", obs.why)
            self._decided_row(decided)
            return decided

        decided["healing"] = True
        self._decided_row(decided)
        self._heal_times.append(now)
        outcome = self._heal(obs, now)
        decided["outcome"] = outcome
        return decided

    # -- the two-call way back, and what it achieved -----------------------

    def _heal(self, obs: Observation, started: float) -> dict[str, Any]:
        """Restart the app that was running, then read the camera back.

        THE ROW THIS WRITES IS THE RESULT, NOT THE ATTEMPT (decision 4).
        `restart_ok` is what the daemon said; `healed` is what the CAMERA said
        afterwards, and the two are independent fields precisely so that "the
        restart worked and the camera is still frozen" has a row of its own.
        """
        before = obs.second
        app, state = self._current_app(base=self.daemon_base, call=self._call)
        row: dict[str, Any] = {
            EVENT: CAMERA_HEAL_OUTCOME_EVENT,
            "session_id": self.session_id,
            "app": app,
            "app_state_before": state,
            "age_before_ms": round(before.age_ms or 0.0, 3),
            "sha16_before": before.sha16,
            "seq_before": before.seq,
            "restart_ok": False,
            "healed": False,
            "sha_changed": None,
            "seq_advanced": None,
            "age_after_ms": None,
            "sha16_after": None,
            "seq_after": None,
            "elapsed_s": None,
            "why": None,
            "repair": None,
        }
        if app is None:
            # NOT A HEAL. The name is the one thing that cannot be guessed, and
            # starting `body` back on a robot that was running something else
            # would be this watcher choosing the app by itself.
            self.restarts_failed += 1
            row["why"] = (f"the daemon named no current app (state {state!r}); "
                          "nothing was stopped, because the app to start back is unknown")
            row["elapsed_s"] = round(self.clock() - started, 3)
            log.error("camera heal: %s", row["why"])
            self._row(row)
            self.last_outcome = self._episode_outcome = row
            return row

        # BRIEF 322: OUR OWN POST, ON THE RECORD BEFORE IT IS ISSUED. The
        # `daemon_stopped_app` join rests on "every stop this brain took is one
        # of ours", and a stamp written after the call would miss a POST that
        # the process died inside -- which is exactly the stop a reader would
        # then file against the daemon.
        self._note_post(app)
        result = self._restart(app=app, base=self.daemon_base,
                               call=self._call, sleep=self.sleep)
        row["restart_ok"] = bool(result.get("ok"))
        row["why"] = result.get("why")
        row["steps"] = len(result.get("steps") or ())
        row["rung"] = RUNG_APP
        repair = result.get("repair")
        if repair:
            # THE WEDGE. Fail loudly into it; never retry into it.
            self.wedged = True
            #: WHICH WEDGE, from `restart_app`'s own field. `stopping` is task
            #: 111's; `daemon_wedged` is brief 322's two contradicting 400s,
            #: and this morning's outage was the second with the first's
            #: detector pointed at it -- the state never read `stopping`, so
            #: `repair` never came back and nothing recorded a wedge at all.
            self.wedge_kind = result.get("wedge") or self.wedge_stopping
            if self.wedge_kind == self.wedge_two_400s:
                self.daemon_wedged_seen += 1
            row["repair"] = repair
            row["wedge"] = self.wedge_kind
            log.critical(
                "camera heal: the daemon's own state is wedged (%s: %s). Healing has "
                "STOPPED. The only lever is the daemon PROCESS and it is sudo on the "
                "Pi: %s", self.wedge_kind, result.get("why"), repair)

        if not row["restart_ok"]:
            self.restarts_failed += 1
            row["elapsed_s"] = round(self.clock() - started, 3)
            log.error("camera heal: the two-call restart of %r failed: %s", app, row["why"])
            self._row(row)
            self.last_outcome = self._episode_outcome = row
            if repair:
                # THE LADDER DOES NOT STOP AT A FAILED APP RUNG WHEN THE
                # FAILURE IS THE WEDGE: the app route is exhausted the moment
                # the two 400s contradict, so the root rung is reached in the
                # SAME decision rather than on the next tick. On 2026-10-30 the
                # next tick is where the robot spent 53 minutes.
                #
                # AFTER the app rung's row, so the ledger reads app-then-root
                # and a reader walking it forwards sees the ladder climb. ONE
                # ROW PER RUNG ATTEMPTED, which is `camera_recovery`'s shape
                # for the same question.
                row["root"] = self._root_rung(obs, started,
                                              fault=obs.fault or FAULT_FROZEN)
            return row

        self.heals += 1
        self.sleep(self.after_settle_s)
        after = self._fetch()
        self.last_probe = after
        row["age_after_ms"] = None if after.age_ms is None else round(after.age_ms, 3)
        row["sha16_after"] = after.sha16
        row["seq_after"] = after.seq
        row["elapsed_s"] = round(self.clock() - started, 3)
        row["sha_changed"] = (None if (after.sha16 is None or before.sha16 is None)
                              else after.sha16 != before.sha16)
        row["seq_advanced"] = (None if (after.seq is None or before.seq is None)
                               else after.seq != before.seq)
        # THE VERDICT. Age back inside the bound AND the frame actually moved.
        # The sequence counter RESTARTS across an app restart (measured
        # 2026-10-12: 2807290 -> a fresh counter that then advanced), so
        # `seq_advanced` is "not equal", never "greater than", and the sha is
        # what carries the claim.
        row["healed"] = bool(
            after.served
            and (after.age_ms or 0.0) < self.bound_s * 1000.0
            and row["sha_changed"] is True
        )
        if not row["healed"]:
            self.heals_not_healed += 1
            log.error(
                "camera heal: %r was restarted and the camera did NOT come back -- "
                "age %s ms, sha %s -> %s, seq %s -> %s after %.1f s. A restart is not "
                "the fix for this one.",
                app, row["age_after_ms"], before.sha16, after.sha16,
                before.seq, after.seq, row["elapsed_s"] or 0.0)
        else:
            # The count is reset only by a heal that WORKED, so a failed heal
            # leaves the detector armed for the next observation instead of
            # hiding the fault behind its own attempt.
            self.consecutive = 0
            # THE SECOND PLACE AN EPISODE ENDS, and the run has to end with it
            # for the reason written in `observe()`: a `frozen` run left open
            # here would make the first decided tick of the next freeze read as
            # a continuation and be suppressed. A `frozen` run is one tick long
            # by construction, so this writes nothing -- it clears.
            self._close_run(RUN_CLOSED_HEALED)
            log.warning(
                "camera heal: %r restarted and the camera came back -- age %s ms "
                "(was %s), sha %s -> %s, seq %s -> %s, %.1f s",
                app, row["age_after_ms"], row["age_before_ms"], before.sha16,
                after.sha16, before.seq, after.seq, row["elapsed_s"] or 0.0)
        self._row(row)
        self.last_outcome = row
        # The EPISODE outcome is kept only while the freeze it was aimed at is
        # still happening. A heal that worked ends the episode, so it is
        # cleared here rather than recorded -- otherwise `reading()` would
        # answer `not_healed` for the life of the process after one success.
        self._episode_outcome = None if row["healed"] else row
        return row

    def _root_rung(self, obs: Observation, started: float, *, fault: str
                   ) -> dict[str, Any]:
        """THE ROOT RUNG: the one lever past the app route, and its own row.

        WHAT IT IS. `sudo -n systemctl restart reachy-mini-daemon`, run from
        gx10-1's own Pi login. It is the only thing that clears a wedged app
        manager: `docs/rules/pi-daemon.md` 1.2 enumerates all four routes the
        daemon's API has -- the second stop, the start, `restart-current-app`
        and `POST /api/daemon/restart` -- and the first three answer 400 by the
        same `is_app_running()` while the fourth answers 200 and *"does not fix
        it"*, because it restarts the backend in-process and leaves
        `AppManager.current_app` untouched.

        AND THE REFUSAL IS THE ROW, WHICH IS THE WHOLE POINT. The default
        executor REFUSES (`hold_root_command`), because this command is not the
        brain's to issue, and the refusal is written as THIS ROW'S `reason`
        with `holder` beside it. On 2026-10-30 both this box's classifier and
        brief 319's agent refused it and Ryan ran it in his own session; the
        ledger held nothing at all about that, so reconstructing who held the
        lever meant reading two sessions. One row now answers it: the rung was
        reached, the command exists, and here is whose it is.

        IT ACTUATES NOTHING BY DEFAULT AND COSTS NOTHING TO REACH. No POST, no
        spawn, no sleep -- one call to the injected classifier.
        """
        argv = root_argv(self._env)
        result = self._root(argv)
        self.root_rungs += 1
        refused = bool(result.get("refused")) or not result.get("ok")
        if refused:
            self.root_refusals += 1
        row: dict[str, Any] = {
            EVENT: CAMERA_HEAL_OUTCOME_EVENT,
            "session_id": self.session_id,
            "rung": RUNG_ROOT,
            "fault": fault,
            "app": None if obs.app is None else obs.app.app,
            "wedge": self.wedge_kind,
            #: THE REFUSAL, AS THE REASON. Not a log line, not an absence.
            "reason": result.get("reason"),
            "holder": result.get("holder"),
            "why": result.get("why"),
            "root_ok": bool(result.get("ok")),
            "root_refused": refused,
            "root_available": argv is not None,
            #: THE COMMAND, AND NOT THE ARGV. The argv carries the key path and
            #: the `user@host` this box was granted; the row carries the one
            #: command and the names the grant comes from, which is everything
            #: a reader needs and nothing a row should not hold.
            "root_command": ROOT_SYSTEMCTL,
            "root_grant": [ROOT_SSH_KEY_ENV, ROOT_SSH_TARGET_ENV],
            "repair": self.wedge_repair,
            "elapsed_s": round(self.clock() - started, 3),
        }
        log.critical(
            "camera heal: the ladder is at its ROOT RUNG for a %s fault and the "
            "command was %s -- %s. The lever is held by: %s",
            fault, "refused" if refused else "run",
            result.get("why"), result.get("holder") or ROOT_HOLDER)
        self._row(row)
        self.last_root = row
        return row

    # -- brief 322: the stop that was not ours -----------------------------

    def _note_post(self, app: str) -> None:
        """Record that THIS process is about to POST at the daemon's app route.

        WALL TIME, because the thing it is joined against is a journal stamp,
        and the journal's stamps are wall time on the Pi. The monotonic clock
        every bound in this module uses has no shared epoch with it.
        """
        self._our_posts.append(self.wall())
        cutoff = self.wall() - DAEMON_LOG_LOOKBACK_S - POST_MATCH_S
        self._our_posts = [t for t in self._our_posts if t >= cutoff]
        log.info("camera heal: posting the two-call way back for %r", app)

    def scan_daemon_stops(self) -> list[dict[str, Any]]:
        """BRIEF 322's THIRD READING: an app stop with no POST of ours.

        THE FAULT THIS MAKES COUNTABLE. At 06:52:25Z on 2026-10-30 the daemon's
        app manager stopped the body app with no HTTP POST logged against it --
        the app had run 193 s with motion clean -- its teardown abandoned
        motion and camera on their 3 s bounds, and its lock wedged. The robot
        was down for 53 minutes and the outage was very nearly attributed to
        whichever landing was in the air: brief 319's body 0.8.11 had gone on
        the Pi that morning and was the obvious suspect, and it was innocent.

        THE DISCRIMINATOR IS A JOIN, NOT A WORD ON THE LINE. `Stopping app
        <name>` is written on EVERY stop (`manager.py:311`), ours included, so
        nothing on the line itself says whose it was. What separates them is
        that every stop this brain takes is one of its own POSTs and every one
        of those is on the record -- so a line with no POST of ours inside
        `POST_MATCH_S` is the daemon's by elimination. `our_posts_in_window`
        rides on the row because the claim rests on a ZERO, and a zero an
        instrument never prints cannot be told from an instrument that looked
        in the wrong place.

        NOTHING IS READ UNLESS A JOURNAL READER WAS HANDED IN. The read spawns
        ssh at the Pi's own login; with no reader this returns `[]`, sets a
        reason a `/health` reader can see, and the counter stays 0 -- an ABSENT
        reading, named as absent.

        DEDUPED BY `(stamp, app)`, so the lookback can overlap the period
        freely and no stop is rowed twice.
        """
        if self._journal is None:
            self.daemon_log_reason = (
                "no journal reader was wired; the Pi's daemon log is not read "
                "from this process")
            return []
        now_wall = self.wall()
        since = now_wall - DAEMON_LOG_LOOKBACK_S
        try:
            text = self._journal(since)
        except Exception as exc:  # noqa: BLE001 -- the loop outlives one read
            self._fault("journal", exc)
            self.daemon_log_reason = f"{type(exc).__name__}: {exc}"
            return []
        self._last_log_scan = self.clock()
        self.daemon_log_reason = None
        written: list[dict[str, Any]] = []
        for stop in parse_daemon_stops(text):
            at = float(stop["at"])
            if at < since:
                continue
            key = (_iso(at), str(stop["app"]))
            if key in self._stops_rowed:
                continue
            ours = [t for t in self._our_posts if abs(t - at) <= POST_MATCH_S]
            self._stops_rowed.add(key)
            if ours:
                continue
            row = {
                EVENT: DAEMON_STOPPED_APP_EVENT,
                "session_id": self.session_id,
                "app": str(stop["app"]),
                "at": _iso(at),
                "line": stop["line"],
                "our_posts_in_window": 0,
                "match_window_s": POST_MATCH_S,
                "unit": DAEMON_UNIT,
                "why": ("the daemon's journal carries this app stop and no POST "
                        "of ours is within the window, so the stop was the "
                        "daemon's own"),
            }
            self.daemon_stopped_app_rows += 1
            log.warning(
                "camera heal: the Pi daemon stopped app %r at %s with no POST of "
                "ours against it (window %.0f s); this outage is not a landing of "
                "ours", row["app"], row["at"], POST_MATCH_S)
            self._row(row)
            written.append(row)
        return written

    # -- the record: the change-of-reason rule ------------------------------

    def _decided_row(self, row: dict[str, Any]) -> None:
        """Write a `decided` row when the REASON CHANGES, never per tick.

        MEASURED BEFORE AND AFTER, not reasoned about: the per-tick rule this
        replaces wrote 118 `decided` rows an hour frozen-and-disarmed and 123
        frozen-and-armed, about 3,044 against the real 25.8 h stall, every one
        of them the same sentence. `scratchpad/rowrate.py` drives all three
        states and the figures are in the module docstring's decision 4.

        THE TRAP THIS DOES NOT WALK INTO. A row written only on a change says
        THAT the reason changed and not HOW LONG the run lasted, and `/health`
        cannot supply the difference because it is a snapshot -- after a brain
        restart the extent is gone. So the run's extent rides on the CLOSE row
        (`_close_run`), and the open row is written immediately so the
        suppression can never swallow the first row of a run.

        AND OSCILLATION CANNOT DEFEAT IT, in two independent ways.

        First, structurally, it cannot happen at the shipped constants. Of the
        five reasons, two are ABSORBING: `self.wedged` is set only in `_heal`
        and never cleared, and `self.arm` is assigned once in `__init__` and
        never again -- so a disarmed watcher takes no heal, `_heal_times` stays
        empty, the floor and the ceiling can never fire, and every decided tick
        of a whole stall gives `disarmed`. One run, two rows. Of the other
        three, `frozen` appends `now` to `_heal_times` before it heals, so the
        NEXT tick is inside the floor by construction and a `frozen` run is
        exactly one tick long; `refused_min_interval` then holds for at least
        `ceil(min_heal_gap_s / period_s)` ticks (30 at the defaults) because
        the floor gate is read before the ceiling gate; and `refused_ceiling`
        gives way only when a heal ages out of the rolling hour, which leads to
        `frozen` and not back to itself. The shortest reachable cycle is
        therefore 31 ticks, not 1 or 2.

        Second -- and this is the clause that matters, because a caller CAN
        build this watcher with `min_heal_gap_s` under `period_s` (the tests
        do, at 1.0 s) and make the reason flip every tick -- the close row is
        written ONLY when `run_ticks > 1`. A run of n decided ticks therefore
        costs 1 row at n == 1 and 2 rows at n > 1, so `rows <= n` for every n
        and no sequence of reasons can make this rule write more rows than the
        rule it replaces. It degrades to the old behaviour instead of doubling
        it, which an unconditional open/close pair would do.

        THE COUNTERS STILL MOVE EVERY TICK. `refused_interval`,
        `refused_ceiling` and `would_have_healed` are incremented by `_decide`
        before this is reached, and that is the whole justification for
        suppressing the rows: the quantities are live in `/health` and only the
        repetition is dropped. `suppressed_rows` counts what was dropped, so
        the claim is checkable rather than asserted.
        """
        reason = str(row["reason"])
        now = self.clock()
        now_wall = self.wall()
        same_run = reason == self._run_reason
        # A ROW THAT PRECEDES AN ACTION IS NOT A REPETITION, AND IS NEVER
        # SUPPRESSED. `healing: true` is the record that a restart was ISSUED,
        # and the module's own reading "a `decided` row with `healing: true`
        # and no matching `outcome` row means the process died mid-heal" is
        # only true while the two are one-for-one. At the shipped constants a
        # `frozen` run is exactly one tick long so the question never arises;
        # under a floor shorter than the period (the tests build one, and so
        # could an operator) it would, and one `decided` row against thirty
        # outcome rows would quietly destroy that correspondence.
        write = (not same_run) or bool(row.get("healing"))
        if same_run:
            self._run_ticks += 1
            self._run_last, self._run_last_wall = now, now_wall
            if not write:
                self._run_suppressed += 1
                self.suppressed_rows += 1
        else:
            # Close the OLD run first, so the ledger reads close-then-open and
            # a reader walking it forwards never sees two runs open at once.
            self._close_run(reason, at=now)
            self._run_seq += 1
            self._run_reason = reason
            self._run_ticks = 1
            self._run_suppressed = 0
            self._run_first = self._run_last = now
            self._run_first_wall = self._run_last_wall = now_wall
        # The run's readings are taken from THIS tick, every tick, so the close
        # row describes the run's last decided tick and not the observation
        # that ended it.
        self._run_last_readings = {k: row.get(k) for k in
                                   ("age_ms", "seq", "sha16", "nbytes", "why")}
        # The decision itself is unchanged every tick and so is what `tick()`
        # returns: the run fields go on the returned dict whether or not it is
        # written, so a caller reading the return value sees the same shape on
        # a suppressed tick as on a written one.
        row.update(self._run_fields())
        row["run_row"] = RUN_ROW_OPEN if write else RUN_ROW_SUPPRESSED
        if write:
            if not same_run:
                self._run_payload = {
                    k: v for k, v in row.items() if not k.startswith("run_")}
            self._row(row)

    def _run_fields(self) -> dict[str, Any]:
        """The run block as it stands right now. `run_suppressed` is written
        out rather than left to be derived, because it is the number this rule
        is judged on and because it is NOT `run_ticks - 1` on a run whose
        healing rows were all written."""
        first_wall = self._run_first_wall
        return {
            "run_seq": self._run_seq,
            "run_ticks": self._run_ticks,
            "run_suppressed": self._run_suppressed,
            "run_first_ts": None if first_wall is None else _iso(first_wall),
        }

    def _close_run(self, closed_by: str, *, at: float | None = None) -> None:
        """End the open run, and write the row that carries its EXTENT.

        ONE ROW ANSWERS THE DURATION QUESTION. "The camera was frozen and
        refused for N ticks from T1 to T2" is `run_ticks`, `run_first_ts` and
        `run_last_ts` on this row, with `run_s` as the measurement -- no join
        against the open row, no arithmetic, and nothing that stops working
        because the brain restarted in between.

        `run_s` IS THE MONOTONIC DELTA, never the difference of the two wall
        stamps. The wall stamps are there to be read; the wall clock is NTP on
        this box and a step through a long run would show up in a subtraction.

        WRITTEN ONLY IF A TICK WAS SUPPRESSED (`run_suppressed > 0`). A run
        whose every row was written has nothing to account for -- each of those
        rows carries its own `run_ticks` -- and skipping the close row there is
        what keeps the rule MONOTONE. The arithmetic, in full: a run of n
        decided ticks of which s were suppressed writes `(n - s) + (1 if s else
        0)` rows, which is n when s == 0 and at most n when s >= 1. So
        `rows <= n` for every run and no sequence of reasons, however it
        oscillates, can make this rule write more rows than the per-tick rule
        it replaces.

        THE READINGS ARE REFRESHED, NOT ECHOED. `age_ms`, `seq`, `sha16`,
        `nbytes` and `why` come from the run's LAST observation, not from the
        open row's: a row stamped at close time carrying open-time readings is
        a stale reading wearing a fresh stamp, which this project has paid for
        (a snapshot named for when it was WRITTEN carrying a body 7.4 min
        older). On a frozen run the age has climbed by the run's whole length
        and that climb is the evidence the freeze never broke.

        It ALWAYS clears the run bookkeeping, written or not, so the next
        episode's first decided tick cannot be read as a continuation.

        AND IT IS CALLED FROM THE OBSERVATION HALF, OUTSIDE THE SHARED LOCK,
        which is correct and not an oversight: the lock exists so the console's
        route and this loop cannot both be mid-RESTART, and a ledger write is
        not a restart. Holding `app_restart_lock` across an observation is the
        thing that would answer 409 to Ryan's console button on about 7 percent
        of presses for ever.
        """
        reason, ticks = self._run_reason, self._run_ticks
        suppressed, payload = self._run_suppressed, self._run_payload
        readings, first = self._run_last_readings, self._run_first
        last, last_wall = self._run_last, self._run_last_wall
        first_wall = self._run_first_wall
        # Cleared FIRST, so a raise anywhere below cannot leave a half-open run
        # that the next tick would read as a continuation.
        self._run_reason = None
        self._run_ticks = 0
        self._run_suppressed = 0
        self._run_first = self._run_last = None
        self._run_first_wall = self._run_last_wall = None
        self._run_payload = None
        self._run_last_readings = None
        if reason is None or suppressed <= 0:
            return
        now = self.clock() if at is None else at
        row = dict(payload or {})
        row[EVENT] = CAMERA_HEAL_DECIDED_EVENT
        row["reason"] = reason
        row["healing"] = False
        row["run_row"] = RUN_ROW_CLOSE
        row["run_seq"] = self._run_seq
        row["run_ticks"] = ticks
        row["run_suppressed"] = suppressed
        row["run_first_ts"] = None if first_wall is None else _iso(first_wall)
        row["run_last_ts"] = None if last_wall is None else _iso(last_wall)
        row["run_s"] = (None if (first is None or last is None)
                        else round(last - first, 3))
        row["run_closed_s_ago"] = None if last is None else round(now - last, 3)
        row["run_closed_by"] = closed_by
        row.update(readings or {})
        row["consecutive"] = self.consecutive
        self._row(row)

    # -- the record --------------------------------------------------------

    def _row(self, row: dict[str, Any]) -> None:
        if self.ledger is None:
            return
        try:
            self.ledger(dict(row))
            self.rows += 1
        except Exception as exc:  # noqa: BLE001 -- the instrument never stops the robot
            self._fault("row", exc)

    def _fault(self, where: str, exc: BaseException) -> None:
        self.errors += 1
        self.last_error = f"{where}: {type(exc).__name__}: {exc}"
        log.exception("camera heal: the %s step raised; the loop continues", where)

    # -- the loop ----------------------------------------------------------

    async def once(self) -> dict[str, Any] | None:
        """One loop turn: observe, and decide under the lock if one is due.

        BOTH HALVES GO ON A WORKER THREAD, because both block: the observation
        is two HTTP GETs with a `PAIR_GAP_S` sleep between them, and a decision
        that heals runs `danger.restart_app`'s polled stop/start, which can
        take a minute. `asyncio.to_thread` is how the console's own restart
        route does it (`brain/console/api.py:2312`), so nothing here can stall
        the brain's event loop or a run in flight.

        THE LOCK HOLDS THE DECISION AND NOT THE OBSERVATION, and the scope is
        the point. `app.py` hands this watcher the console's own
        `app_restart_lock`, and the console's route answers **409 "an app
        restart is already in progress"** the moment it finds that lock held
        (`api.py:2309-2310`). An observation is ~2 s of fetches every 30 s, on
        a perfectly healthy robot, for ever; holding the shared lock across it
        would make the console's button fail roughly 7 percent of the time for
        no reason at all. Held across the decision, the 409 means what it says:
        a restart really is in flight.
        """
        obs = await asyncio.to_thread(self.observe_step)
        if obs is None:
            return None
        if self.lock is None:
            return await asyncio.to_thread(self.decide_step, obs)
        async with self.lock:
            return await asyncio.to_thread(self.decide_step, obs)

    async def run(self) -> None:
        """Observe for ever. Cancellation is the only way out."""
        while True:
            try:
                await self.once()
            except asyncio.CancelledError:
                raise
            except Exception as exc:  # noqa: BLE001 -- both halves already swallow
                self._fault("loop", exc)
            try:
                await self.scan_step()
            except asyncio.CancelledError:
                raise
            except Exception as exc:  # noqa: BLE001
                self._fault("scan", exc)
            await asyncio.sleep(self.period_s)

    async def scan_step(self) -> list[dict[str, Any]]:
        """The journal scan, at its own period and on a worker thread.

        ON A THREAD because the read spawns ssh, and OUTSIDE THE LOCK because
        it is a read: the lock exists so the console's route and this loop
        cannot both be mid-RESTART, and nothing here restarts anything.

        ITS OWN PERIOD, read against the monotonic clock every other bound here
        uses. An app stop is a once-in-weeks event and this row is for the
        RECORD, not for an alarm, so it is read at a tenth of the camera's
        pace; `DAEMON_LOG_LOOKBACK_S` is six periods, so a failed scan or a
        brain restart cannot drop a stop between two reads.
        """
        if self._journal is None:
            return []
        now = self.clock()
        if (self._last_log_scan is not None
                and (now - self._last_log_scan) < self.daemon_log_period_s):
            return []
        return await asyncio.to_thread(self.scan_daemon_stops)

    def start(self) -> Any:
        """Create the watch task on the running loop. Idempotent."""
        if self._task is None or self._task.done():
            self._task = asyncio.get_running_loop().create_task(
                self.run(), name="camera-heal")
            log.info("camera heal: watching %s every %.0f s; bound %.0f s, %d consecutive, "
                     "floor %.0f s, ceiling %d/h, armed=%s",
                     self.camera_url, self.period_s, self.bound_s,
                     self.consecutive_required, self.min_heal_gap_s,
                     self.heals_per_hour, self.arm)
        return self._task

    async def stop(self) -> None:
        """Cancel the watch task and join it. Always returns.

        THE OPEN RUN IS FLUSHED FIRST, because a shutdown is the one run-ending
        event the next tick cannot report: without this, a stall in progress at
        a brain restart leaves an open row whose extent nothing ever states,
        and the extent is exactly what `/health` cannot carry across the
        restart. `_row` swallows, so a store already closing costs a counted
        error and never a failed teardown.
        """
        self._close_run(RUN_CLOSED_STOPPED)
        task, self._task = self._task, None
        if task is None or task.done():
            return
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError, Exception):
            await task

    # -- what a reader sees ------------------------------------------------

    def reading(self) -> str:
        """Decision 6's five states, told apart in one field.

        The order is the order a reader needs them in, and each branch is one
        of the five Ryan named:

          `wedged`      the daemon's own state is stuck and nothing automatic
                        can clear it. Terminal, and it outranks everything
                        because the robot may be blind AND no further heal
                        will be tried.
          `ceiling`     "stopped healing, ceiling hit".
          `disarmed`    frozen for long enough to heal, and the POST is not
                        armed. Reported as its own reading rather than as
                        `frozen`, because "nobody is going to fix this" is a
                        different operational fact from "it is about to be
                        fixed".
          `not_healed`  "healed and it did not": a heal ran against THIS
                        freeze and the feed is still frozen.
          `frozen`      "watching and frozen": the count is climbing.
          `blind`       the camera will not answer at all. Not a freeze and
                        not this watcher's heal (decision 1); perception's
                        DARK path owns it, and it is here so a reader does
                        not mistake a dead route for a healthy feed.
          `healed`      "healed and it worked": the last heal unfroze the
                        camera and the feed is fine now.
          `watching`    "watching and healthy".

        A heal that failed and a camera that then recovered by some other
        route reads `watching`, NOT `not_healed`: the freeze it failed against
        is over. `last_heal.healed` stays false on the surface either way, so
        the failure is not lost -- it is simply not the CURRENT state.
        """
        if self.wedged:
            #: BRIEF 322: WHICH WEDGE, because the evidence differs and the two
            #: are not one state. `daemon_wedged` is the two contradicting 400s
            #: and is what this morning's outage really was; `wedged` stays the
            #: word for a status stuck at "stopping". Both are terminal and
            #: both end at the root rung.
            return (READING_DAEMON_WEDGED
                    if self.wedge_kind == self.wedge_two_400s else READING_WEDGED)
        now = self.clock()
        if len([t for t in self._heal_times if now - t < HOUR_S]) >= self.heals_per_hour:
            return READING_CEILING
        if self.consecutive > 0:
            if self._episode_outcome is not None:
                return READING_NOT_HEALED
            if not self.arm and self.consecutive >= self.consecutive_required:
                return READING_DISARMED
            return (READING_NEVER_STARTED
                    if self._fault_kind == FAULT_NEVER_STARTED else READING_FROZEN)
        if self.last_observation is not None and self.last_observation.blind:
            return READING_BLIND
        if self.last_outcome is not None and self.last_outcome.get("healed"):
            return READING_HEALED
        return READING_WATCHING

    def snapshot(self) -> dict[str, Any]:
        """`/health.body.camera_heal`.

        Every number the decision rests on is here beside the counters, so a
        reader can tell "watching and healthy" from "watching and frozen" from
        "healed and it worked" from "healed and it did not" from "stopped
        healing, ceiling hit" WITHOUT a log dive or a second query.
        """
        now = self.clock()
        heals_in_hour = len([t for t in self._heal_times if now - t < HOUR_S])
        last = self._heal_times[-1] if self._heal_times else None
        probe = self.last_probe
        return {
            "reading": self.reading(),
            "running": self._task is not None and not self._task.done(),
            "armed": self.arm,
            #: TASK 140 ITEM 5. Whether this watcher shares the console's
            #: `app_restart_lock`. `false` means nothing stops the console's
            #: route and this loop being mid-restart at the same time, which is
            #: how the daemon's field wedges at "stopping" (task 124) -- so it
            #: is a reading, not a detail. It is `false` when the console is
            #: not mounted (`BRAIN_CONSOLE=0`), where there is no second asker
            #: and the single loop task is its own exclusion.
            "restart_lock_shared": self.lock is not None,
            "camera_url": self.camera_url,
            "daemon_base": self.daemon_base,
            "status_url": self.status_url,
            # the bound, printed
            "bound_s": self.bound_s,
            "dark_after_s": self.dark_after_s,
            "pair_gap_s": self.pair_gap_s,
            "period_s": self.period_s,
            # the hysteresis and the ceiling, printed beside what they hold
            "consecutive": self.consecutive,
            "consecutive_required": self.consecutive_required,
            "min_heal_gap_s": self.min_heal_gap_s,
            "heals_per_hour": self.heals_per_hour,
            "heals_in_hour": heals_in_hour,
            "since_last_heal_s": None if last is None else round(now - last, 3),
            # what has happened
            "observations": self.observations,
            "blind_observations": self.blind_observations,
            "never_started_observations": self.never_started_observations,
            "heals": self.heals,
            "restarts_failed": self.restarts_failed,
            "heals_not_healed": self.heals_not_healed,
            "would_have_healed": self.would_have_healed,
            "refused_ceiling": self.refused_ceiling,
            "refused_interval": self.refused_interval,
            "wedged": self.wedged,
            "wedge": self.wedge_kind,
            "repair": self.wedge_repair if self.wedged else None,
            #: BRIEF 322 ITEM 4: THE THREE READINGS' COUNTS, in one block so a
            #: reader asking "has this robot had any of these three faults"
            #: gets three numbers and not a scan of twenty keys. Each is a
            #: COUNT and not a flag, because "it happened once" and "it has
            #: happened nine times since the restart" are the difference
            #: between a transient and a pattern, and a boolean cannot carry
            #: it. `daemon_stopped_app` next to `daemon_log` is the pair that
            #: matters: a 0 beside a `reason` means NOT MEASURED.
            #:
            #: **TASK 324 CORRECTS THE OTHER HALF OF THIS CLAIM, which was 322's
            #: own note against itself.** It read "a 0 beside `reason: null`
            #: means measured and none", and that is NOT what null means on its
            #: own: `daemon_log_reason` is initialised to `None` in `__init__`
            #: and is only ever written by `scan_daemon_stops`, so before the
            #: first scan -- and on a process where no journal reader was wired
            #: at all, which is every brain child on this box today -- the
            #: block reads `reason: null` with `daemon_stopped_app: 0` and
            #: NOTHING HAS BEEN MEASURED. The discriminator is the two fields
            #: beside it: `wired` false means no reader exists, and
            #: `last_scan_s_ago` null means no scan has run yet. Only `wired`
            #: true AND a non-null `last_scan_s_ago` AND `reason: null` is
            #: measured-and-none. A zero that means "not measured" reading as
            #: a measurement is the family this file's own comments name twice
            #: above.
            "readings": {
                "never_started": self.never_started_observations,
                "daemon_wedged": self.daemon_wedged_seen,
                "daemon_stopped_app": self.daemon_stopped_app_rows,
            },
            "daemon_log": {
                "wired": self._journal is not None,
                "reason": self.daemon_log_reason,
                "unit": DAEMON_UNIT,
                "period_s": self.daemon_log_period_s,
                "lookback_s": DAEMON_LOG_LOOKBACK_S,
                "match_window_s": POST_MATCH_S,
                "our_posts": len(self._our_posts),
                "stops_seen": len(self._stops_rowed),
                "last_scan_s_ago": (None if self._last_log_scan is None
                                    else round(now - self._last_log_scan, 3)),
            },
            #: THE ROOT RUNG, AND ITS REFUSALS. `root_available` is read from
            #: the environment at READ time, never from a construction-time
            #: decision, so a grant added to the unit's env file shows up
            #: without a code change being claimed for it.
            "root": {
                "rungs": self.root_rungs,
                "refusals": self.root_refusals,
                "available": root_argv(self._env) is not None,
                "command": ROOT_SYSTEMCTL,
                "grant": [ROOT_SSH_KEY_ENV, ROOT_SSH_TARGET_ENV],
                "holder": ROOT_HOLDER,
                "last": self.last_root,
            },
            # the last reading, and the last OUTCOME rather than the last attempt
            "last_frame_age_ms": None if probe is None or probe.age_ms is None
            else round(probe.age_ms, 3),
            "last_frame_seq": None if probe is None else probe.seq,
            "last_frame_sha16": None if probe is None else probe.sha16,
            "last_observation_why": (None if self.last_observation is None
                                     else self.last_observation.why),
            "last_fault": (None if self.last_observation is None
                           else self.last_observation.fault),
            "last_app_status": (None if self.last_app_status is None
                                else self.last_app_status.as_dict()),
            "last_heal": self.last_outcome,
            "rows": self.rows,
            # THE CHANGE-OF-REASON RULE, READABLE. `rows` alone no longer says
            # how many decisions were taken, so the open run and the suppressed
            # count are here beside it: `run_reason` with `run_ticks` answers
            # "what has it been refusing, and for how many ticks" RIGHT NOW,
            # which is what a snapshot can honestly answer, and the ledger's
            # close row answers it for runs that are over. `run_reason` is
            # `null` when no run is open, which is the healthy state.
            "run_seq": self._run_seq,
            "run_reason": self._run_reason,
            "run_ticks": self._run_ticks,
            "run_suppressed": self._run_suppressed,
            "run_first_ts": (None if self._run_first_wall is None
                             else _iso(self._run_first_wall)),
            "suppressed_rows": self.suppressed_rows,
            "errors": self.errors,
            "last_error": self.last_error,
        }


__all__ = [
    "AFTER_SETTLE_S",
    "CONSECUTIVE_REQUIRED",
    "DAEMON_LOG_LOOKBACK_S",
    "DAEMON_LOG_PERIOD_S",
    "DAEMON_UNIT",
    "DARK_AFTER_S",
    "DEFAULT_CAMERA_URL",
    "DEFAULT_STATUS_URL",
    "DEVICE_OPEN_S",
    "FAULTS",
    "FAULT_FROZEN",
    "FAULT_NEVER_STARTED",
    "FETCH_TIMEOUT_S",
    "FROZEN_BOUND_S",
    "HEALS_PER_HOUR",
    "HOUR_S",
    "LEDGER_SOURCE",
    "MIN_HEAL_GAP_S",
    "PAIR_GAP_S",
    "POST_MATCH_S",
    "READING_BLIND",
    "READING_CEILING",
    "READING_DAEMON_WEDGED",
    "READING_DISARMED",
    "READING_FROZEN",
    "READING_HEALED",
    "READING_NEVER_STARTED",
    "READING_NOT_HEALED",
    "READING_WATCHING",
    "READING_WEDGED",
    "REASON_DAEMON_WEDGED",
    "REASON_DISARMED",
    "REASON_FROZEN",
    "REASON_NEVER_STARTED",
    "REASON_REFUSED_CEILING",
    "REASON_REFUSED_INTERVAL",
    "REASON_REFUSED_WEDGED",
    "RUN_CLOSED_BLIND",
    "RUN_CLOSED_HEALED",
    "RUN_CLOSED_RECOVERED",
    "RUN_CLOSED_STOPPED",
    "ROOT_HELD",
    "ROOT_HOLDER",
    "ROOT_SSH_KEY_ENV",
    "ROOT_SSH_TARGET_ENV",
    "ROOT_SYSTEMCTL",
    "ROOT_UNAVAILABLE",
    "RUNG_APP",
    "RUNG_ROOT",
    "RUN_ROW_CLOSE",
    "RUN_ROW_OPEN",
    "RUN_ROW_SUPPRESSED",
    "WATCH_PERIOD_S",
    "WRITER",
    "AppStatus",
    "CameraHealWatcher",
    "Observation",
    "Probe",
    "hold_root_command",
    "parse_daemon_stops",
    "probe_app_status",
    "probe_camera",
    "read_daemon_journal",
    "root_argv",
    "run_root_command",
    "under_test",
]
