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
import logging
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from ..row_keys import CAMERA_HEAL_DECIDED_EVENT, CAMERA_HEAL_OUTCOME_EVENT, EVENT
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

#: `decided.reason`. One query separates the heals from the refusals and the
#: refusals from each other.
REASON_FROZEN = "frozen"
REASON_DISARMED = "disarmed"
REASON_REFUSED_INTERVAL = "refused_min_interval"
REASON_REFUSED_CEILING = "refused_ceiling"
REASON_REFUSED_WEDGED = "refused_wedged"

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

    @property
    def frozen(self) -> bool:
        """BOTH, and that conjunction is decision 1."""
        return self.trigger and self.confirmed

    @property
    def blind(self) -> bool:
        """Neither signal is readable: not frozen, and not this heal's fault."""
        return not (self.first.served and self.second.served)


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
        call: Callable[..., tuple[int | None, Any]] | None = None,
        restart: Callable[..., dict[str, Any]] | None = None,
        camera_url: str = DEFAULT_CAMERA_URL,
        daemon_base: str | None = None,
        arm: bool = False,
        ledger: Callable[[dict[str, Any]], Any] | None = None,
        clock: Callable[[], float] = time.monotonic,
        wall: Callable[[], float] = time.time,
        sleep: Callable[[float], None] = time.sleep,
        lock: Any = None,
        bound_s: float = FROZEN_BOUND_S,
        pair_gap_s: float = PAIR_GAP_S,
        consecutive_required: int = CONSECUTIVE_REQUIRED,
        min_heal_gap_s: float = MIN_HEAL_GAP_S,
        heals_per_hour: int = HEALS_PER_HOUR,
        period_s: float = WATCH_PERIOD_S,
        after_settle_s: float = AFTER_SETTLE_S,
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
        self.pair_gap_s = float(pair_gap_s)
        self.consecutive_required = int(consecutive_required)
        self.min_heal_gap_s = float(min_heal_gap_s)
        self.heals_per_hour = int(heals_per_hour)
        self.period_s = max(1.0, float(period_s))
        self.after_settle_s = float(after_settle_s)
        self.session_id = session_id
        self.wedge_repair = danger.WEDGE_REPAIR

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

        if obs.frozen:
            self.consecutive += 1
        else:
            self.consecutive = 0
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
        if not obs.frozen or self.consecutive < self.consecutive_required:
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
        decided: dict[str, Any] = {
            EVENT: CAMERA_HEAL_DECIDED_EVENT,
            "session_id": self.session_id,
            "reason": REASON_FROZEN,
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
        }

        if self.wedged:
            decided["reason"] = REASON_REFUSED_WEDGED
            decided["repair"] = self.wedge_repair
            log.critical(
                "camera heal: the camera is frozen (%s) and the daemon is WEDGED; "
                "healing has stopped. The only lever is the daemon process: %s",
                obs.why, self.wedge_repair)
            self._decided_row(decided)
            return decided

        last = self._heal_times[-1] if self._heal_times else None
        if last is not None and (now - last) < self.min_heal_gap_s:
            self.refused_interval += 1
            decided["reason"] = REASON_REFUSED_INTERVAL
            decided["next_allowed_in_s"] = round(self.min_heal_gap_s - (now - last), 3)
            log.warning("camera heal: frozen, but the last heal was %.0f s ago and the "
                        "floor is %.0f s; not healing", now - last, self.min_heal_gap_s)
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
                "camera heal: CEILING HIT -- the camera is STILL frozen (%s) after %d app "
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

        result = self._restart(app=app, base=self.daemon_base,
                               call=self._call, sleep=self.sleep)
        row["restart_ok"] = bool(result.get("ok"))
        row["why"] = result.get("why")
        row["steps"] = len(result.get("steps") or ())
        repair = result.get("repair")
        if repair:
            # THE WEDGE. Fail loudly into it; never retry into it.
            self.wedged = True
            row["repair"] = repair
            log.critical(
                "camera heal: the daemon's own state is wedged (%s). Healing has STOPPED. "
                "The only lever is the daemon PROCESS and it is sudo on the Pi: %s",
                result.get("why"), repair)

        if not row["restart_ok"]:
            self.restarts_failed += 1
            row["elapsed_s"] = round(self.clock() - started, 3)
            log.error("camera heal: the two-call restart of %r failed: %s", app, row["why"])
            self._row(row)
            self.last_outcome = self._episode_outcome = row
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
            await asyncio.sleep(self.period_s)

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
            return READING_WEDGED
        now = self.clock()
        if len([t for t in self._heal_times if now - t < HOUR_S]) >= self.heals_per_hour:
            return READING_CEILING
        if self.consecutive > 0:
            if self._episode_outcome is not None:
                return READING_NOT_HEALED
            if not self.arm and self.consecutive >= self.consecutive_required:
                return READING_DISARMED
            return READING_FROZEN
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
            # the bound, printed
            "bound_s": self.bound_s,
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
            "heals": self.heals,
            "restarts_failed": self.restarts_failed,
            "heals_not_healed": self.heals_not_healed,
            "would_have_healed": self.would_have_healed,
            "refused_ceiling": self.refused_ceiling,
            "refused_interval": self.refused_interval,
            "wedged": self.wedged,
            "repair": self.wedge_repair if self.wedged else None,
            # the last reading, and the last OUTCOME rather than the last attempt
            "last_frame_age_ms": None if probe is None or probe.age_ms is None
            else round(probe.age_ms, 3),
            "last_frame_seq": None if probe is None else probe.seq,
            "last_frame_sha16": None if probe is None else probe.sha16,
            "last_observation_why": (None if self.last_observation is None
                                     else self.last_observation.why),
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
    "DEFAULT_CAMERA_URL",
    "FETCH_TIMEOUT_S",
    "FROZEN_BOUND_S",
    "HEALS_PER_HOUR",
    "HOUR_S",
    "LEDGER_SOURCE",
    "MIN_HEAL_GAP_S",
    "PAIR_GAP_S",
    "READING_BLIND",
    "READING_CEILING",
    "READING_DISARMED",
    "READING_FROZEN",
    "READING_HEALED",
    "READING_NOT_HEALED",
    "READING_WATCHING",
    "READING_WEDGED",
    "REASON_DISARMED",
    "REASON_FROZEN",
    "REASON_REFUSED_CEILING",
    "REASON_REFUSED_INTERVAL",
    "REASON_REFUSED_WEDGED",
    "RUN_CLOSED_BLIND",
    "RUN_CLOSED_HEALED",
    "RUN_CLOSED_RECOVERED",
    "RUN_CLOSED_STOPPED",
    "RUN_ROW_CLOSE",
    "RUN_ROW_OPEN",
    "RUN_ROW_SUPPRESSED",
    "WATCH_PERIOD_S",
    "WRITER",
    "CameraHealWatcher",
    "Observation",
    "Probe",
    "probe_camera",
]
