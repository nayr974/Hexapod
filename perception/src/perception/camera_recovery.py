"""BRIEF 275 STEP 2: the camera recovery ladder, in perception's camera leg.

Ryan's word, RYAN-DECISIONS 109, 2026-10-24, his own session: *"the camera is
already fixed. I would prefer the boxes do any fix themselves"*; and 110,
*"no, you understood my answer. gx10-1 may use sudo if it has access"*.

WHAT THIS IS FOR. The camera stalled 2026-10-23 22:57Z and stayed stalled
until Ryan restarted the body app himself at 04:59Z: six hours blind with the
robot telling its ledger every tick and him once, at 04:38Z (results 272).
The automatic path that existed, `ingest_head.AppRestarter`, returns None
unless the state is `dark` -- 4 of 47 outages all-time -- and the 2026-10-23
stall was `frozen` throughout (brief 275's 19:22Z amendment: 0 of its 2,160
`camera_fault` rows carry `state='error'`), so it fired nothing. Driven here
on the pre-fix tree before this file existed: 625 s of frozen-then-refused by
the production path wrote 62 `camera_fault` rows, 0 `camera_recovery` and 0
`app_restart_requested`.

ONE OWNER, AND THE SECOND ACTUATOR IS EXCLUDED MECHANICALLY. The live brain
constructs `brain.body.camera_heal.CameraHealWatcher` against the same camera
and it is DISARMED (`BRAIN_CAMERA_HEAL_ARM` absent in the brain child's
environ, its boot line `armed=False`, both `camera heal` lines in `brain.log`
at the 09:05:15 restart). Brief 275's 2026-10-25 11:02Z amendment rules that
perception owns the ladder, the brain's watcher stays disarmed, and the
exclusion is MECHANICAL rather than written down: rung 1 REFUSES on store
evidence of a recent brain-side heal (`_second_actuator` below). Arming both
is a config error whose lever is Ryan's `BRAIN_CAMERA_HEAL_ARM` line in
`brain.env`.

THE RETIRED `AppRestarter` IS NOT WIDENED AND NOT DELETED. Its
`if health.state != CAMERA_DARK: return None` stays exactly as it is (the
11:02Z amendment), so the restart POST it owns and the ladder here are two
separate legs with two separate arms and two separate rows.

RUNG 1 IS A PYTHON LEG AND NOT A WRAP OF `tools/camera_wayback.sh` (brief
275's 11:04Z amendment, on three readings): perception spawns no process on
the HTTP path and must still spawn none; `tests/conftest.py`'s outbound-socket
guard says in its own text that it does not reach a subprocess (`:377-378`,
blob f67a4a8ce885fd12f2442e196f92a481cf29e074), so step 3's "a test must not
be able to restart the real Pi" would have no mechanism behind a shell-out and
`inspect.signature` nothing to bind to; and the script imports
`brain.console.perception_views`, which would make a perception fault decision
depend on `brain/console` through a shell. The script stays the hand tool and
step 4's dry-run proof. The two routes' URL PATHS are the constants below and
`tests/rules/test_perception_camera_recovery.py` reads the script's own text
for each one, so the hand tool and the live leg cannot drift.

NOTHING HERE BLOCKS THE LOOP. `tick()` runs at `1/pull_hz` (15 Hz), so every
wait in the ladder is TICK-SPANNING STATE and never a sleep: one phase, at
most one request, per tick. The one blocking call is that request --
`timeout_s` 3 s on the HTTP leg, `SSH_TIMEOUT_S` on rung 2 -- and it is paid
only while the camera has ALREADY been blind past the bound, never against a
healthy loop.

AND THAT SENTENCE WAS FALSE WHERE IT MATTERED MOST, WHICH IS WHY THE STOP IS
ITS OWN PHASE. Brief 275's review measured rung 1's FIRING tick paying two
bounded requests -- GET `/status` for the app name and POST
`stop-current-app` -- for a worst case of 6.0 s at `timeout_s` 3.0 against a
1/15 s tick, on exactly the tick the ladder first touches the robot. The app
read and the stop are two phases now (`_fire_app_way_back` reads the app name
and opens the walk at `_PHASE_STOP`, which issues the stop on the next tick),
so the claim above is true of every phase of every rung: one request, one
`timeout_s`, a 3.0 s worst case. It costs one tick -- ~1/pull_hz, 67 ms at
15 Hz -- before the stop is issued, and `_PHASE_STOP` abandons the walk
instead if the camera came back inside that tick.
"""

from __future__ import annotations

import json
import logging
import os
import subprocess
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable
from typing import Any

from .ingest_head import (
    CAMERA_OK,
    FRESH,
    CameraHealth,
    Config,
    _env_flag,
    _iso,
    _post,
    under_test,
    utcnow,
)
from .row_keys import (
    CAMERA_HEAL_DECIDED_EVENT,
    CAMERA_HEAL_OUTCOME_EVENT,
    CAMERA_RECOVERY,
)

log = logging.getLogger(__name__)

# =====================================================================
# THE BOUND, AND WHERE IT CAME FROM
# =====================================================================

#: BRIEF 275 STEP 1's BOUND, RE-DERIVED BY THE 2026-10-25 15:35Z AND 16:12Z
#: AMENDMENTS. THE RULE SENTENCE IS THE DERIVATION:
#:
#:   the bound is the MAXIMUM time-to-close over the MERGED episodes that
#:   closed on a genuinely fresh frame with no evidenced intervention, plus one
#:   tick interval, so that every qualifying self-heal in the record is
#:   STRICTLY below it and none of them is restarted.
#:
#: THE SUBJECT IS A MERGED EPISODE, AND THAT IS WHY THE BOUND MOVED. The
#: quantity this ladder compares is `health.fault_s`, anchored at the first
#: fault and cleared only by a fresh frame: `ingest_head._recompute` re-anchors
#: only when `was == CAMERA_OK` (`ingest_head.py:1522`, blob f8d9b8ad, with the
#: hold at `:1499`), so a `dark`->`error` or `frozen`->`error` succession
#: inside one process is ONE episode to this code however many
#: `camera_fault.$.since` keys it wrote. The record's 47 recorded outages are
#: 39 merged episodes; a bound derived over the 47 was a bound measured on a
#: quantity this code cannot read.
#:
#: THE ARITHMETIC IN FULL, because it is the one thing a later reader must not
#: have to reconstruct:
#:
#:      maximum qualifying merged episode  M = 205.663 s
#:      one tick interval                  T = 1 / pull_hz = 1 / 14.0
#:                                           = 0.0714285714... s
#:      M + T = 205.73442857...  ->  BOUND_S = 205.734  (3 dp; the rounding
#:                                           goes DOWN, which is what keeps
#:                                           M < BOUND_S true)
#:      margin = BOUND_S - M = 0.071 s
#:
#: THE MARGIN IS A SAMPLING INTERVAL AND NOT SAFETY SLACK -- the 15:37Z
#: amendment's own words are "no physical safety margin is intended". `T` is
#: the cadence at which this ladder SAMPLES `fault_s`: `Config.period_s` is
#: `1.0 / pull_hz` (`ingest_head.py:405-406`, blob f8d9b8ad) and `tick()` calls
#: `consider` once per tick (`perception/src/perception/tick.py`'s
#: `PerceptionTick._publish`, blob 5f9c49a3). The margin exists
#: so that "the maximum is rung 0" is a STRICT inequality instead of a float
#: equality, and for nothing else: a false rung-0/rung-1 boundary costs one way
#: back on a camera that was about to heal. THE MEASURED ACTUAL TICK PERIOD IS
#: 0.088 s -- the loop never reaches 14 Hz -- so the margin is SHORTER than one
#: real tick and may not be read as a tick of slack. It is built from the LIVE
#: `pull_hz` 14.0 while this module's default is 15.0; at 15.0 the margin is
#: 0.067 s, which changes its size and never its sign.
#:
#: WHAT IS EXCLUDED, NAMED, because an unnamed exclusion is not a population:
#:
#: (1) THE 267.947 s EPISODE IS OUT OF THE POPULATION, on the COLD-START
#:     ground alone (16:12Z). Its span opens 8 ms after the `tick_started`
#:     that ends a seven-hour perception outage: a cold start finding no
#:     frames, not a camera stalling under watch, and the camera stalling
#:     under watch is what this bound protects. It is NOT excluded on its
#:     frame-identity reading -- that reading would equally invalidate the
#:     108.604 s episode which set the landed bound and which still qualifies.
#: (2) THE 169.929 s EPISODE FAILS QUALIFICATION, measured and not assumed: an
#:     `app_restart_requested` row sits 0.108 s inside the predecessor half of
#:     its merged span, so that camera's return followed an intervention and
#:     was never a self-heal. Immaterial to the maximum, which is above it, and
#:     recorded because the old census counted it as one.
#:
#: TWO THINGS THAT ARE TRUE AND UNFLATTERING, kept here because a threshold
#: whose weaknesses live only in a results file is a threshold whose next
#: reader does not know them:
#:
#: (a) THE DISTRIBUTION DOES NOT SEPARATE SELF-HEALS FROM STALLS. Episodes
#:     that never healed on their own sit inside the qualifying band, so this
#:     is a PROTECTION FLOOR and not a predictor: it says which episodes must
#:     not be touched and says nothing about which of the rest a restart would
#:     have fixed. The band and the overlap are in results 275, dated.
#: (b) THE EPISODE THAT USED TO SET IT IS A FRAGMENTATION ARTEFACT, AND
#:     MERGING DOES NOT ABSORB IT. The 108.604 s episode ($.since
#:     2026-09-15T03:22:22.527Z) is a NEW perception child finding the camera
#:     already faulted 4 ms after its own `tick_started` -- brief 274 step 2's
#:     defect, the second half of the 105.875 s outage that starts 113.002 s
#:     earlier -- and a new process's `_fault_since` is `None`, so this ladder
#:     cannot see across that split either. It is KEPT deliberately, for the
#:     same reason the merge is made: the live ladder reads the child's own
#:     `$.since` (`CameraHealth.fault_since_ts`) and sees exactly what the
#:     derivation saw. `MIN_ATTEMPT_GAP_S` below is what pays for it.
#:
#: NO CENSUS LIVES IN THIS FILE (the 15:37Z amendment). The rung projection, the population, the
#: blindness trade and the per-episode table are in
#: `docs/results/275-the-boxes-fix-the-camera-themselves.md`, part 6 (the bound re-derived on
#: MERGED episodes); part 1's 47-outage census is the SUPERSEDED one, kept and labelled, each
#: figure carrying its own population. A comment restating a census went stale twice in one day;
#: this one states the bound's own arithmetic and points at the dated file for everything projected
#: FROM it.
BOUND_S = 205.734
#: `brain.body.camera_heal.WRITER`, the `writer` column every row of the
#: brain's own camera actuator carries. Spelled here and not imported, for the
#: reason every other mirrored name in this package is: `perception` takes no
#: dependency on `brain` and must run in its own venv on the other box.
#: `tests/rules/test_perception_camera_recovery.py` asserts this string equals
#: `brain.body.camera_heal.WRITER`, so the two cannot drift.
BRAIN_CAMERA_HEAL_WRITER = "brain.body.camera_heal"

#: THE BOUND'S RULE SENTENCE, ON EVERY ROW. One string, so the row, this
#: module's docstring and the results file quote the same sentence.
BOUND_RULE = (
    "the bound is the MAXIMUM time-to-close over the MERGED episodes that closed on "
    "a genuinely fresh frame with no evidenced intervention, plus one tick interval, "
    "so that every qualifying self-heal in the record is strictly below it and none "
    "of them is restarted"
)

# =====================================================================
# THE RUNG BUDGETS: READ FROM THE TREE, OR A NAMED CHOSEN CEILING
# =====================================================================

#: THE THREE CEILINGS OF THE WAY BACK, read from `tools/camera_wayback.sh`
#: (`:104-106`, blob 92bea8a903a675149498fb80d4db5e8075957906) rather than
#: retyped from a brief: `STOP_CEILING_S=60`, `START_CEILING_S=90`,
#: `CAMERA_CEILING_S=60`. The hand tool has run this walk against the live Pi
#: with these ceilings; they are the one place the walk's cost is written down.
STOP_CEILING_S = 60.0
START_CEILING_S = 90.0
CAMERA_CEILING_S = 60.0

#: How long rung 1 may take in the worst case: its three ceilings, in series.
RUNG1_BUDGET_S = STOP_CEILING_S + START_CEILING_S + CAMERA_CEILING_S  # 210.0

#: THE DAEMON RESTART'S CEILING, AND IT IS A CHOSEN GUARD, NOT A MEASUREMENT.
#: **NO MEASUREMENT OF A `systemctl restart reachy-mini-daemon` DURATION
#: EXISTS ANYWHERE IN THIS TREE** -- the command has never been run from here
#: (step 0 read `sudo -n true`, not this), so there is no distribution to set
#: it from and the floor rule does not govern it: a floor is set from the
#: question's measured distribution, and this is a CEILING on how long we wait
#: before calling the attempt failed. It is taken from the start budget's
#: neighbourhood (`START_CEILING_S` 90 s, the measured ceiling for the app to
#: come back after its own restart) because the daemon restarting and then
#: bringing its app back is that same work plus the daemon's own start, and
#: that is the whole reason -- stated, so the next reader does not mistake it
#: for a reading. It is NOT `START_CEILING_S` reused as if it had been measured
#: for this: it is its own name with its own value, so a measurement of the
#: real thing lands here and nowhere else.
DAEMON_CEILING_S = 90.0

#: Rung 2's worst case: the three ceilings its walk waits on, in series --
#: the daemon answering after its restart (`DAEMON_CEILING_S`, from firing),
#: the app it then starts running (`START_CEILING_S`, brief 601) and the fresh
#: frame rung 1 ends with too (`CAMERA_CEILING_S`). Brief 606: before it this
#: was the daemon and the camera alone, 150 s, while the walk 601 built takes
#: 240 s, so rung 3 fell due 90 s before rung 2 could have returned.
RUNG2_BUDGET_S = DAEMON_CEILING_S + START_CEILING_S + CAMERA_CEILING_S  # 240.0

#: THE THREE THRESHOLDS, BY SHAPE AND NOT BY FIGURE (brief 275's 2026-10-25
#: 15:37Z amendment). Each rung waits for the one below it to have had its
#: whole budget, so a rung never fires while the previous one could still be
#: working: `BOUND_S`, `BOUND_S + 210` (`RUNG1_BUDGET_S`) and `BOUND_S + 450`
#: (`RUNG1_BUDGET_S + RUNG2_BUDGET_S`). Not one of the three is a literal, and
#: the two offsets are the ceilings each rung's walk waits on, summed above.
#:
#: EACH WAIT IS COMPUTED FROM THE RUNG BELOW IT (brief 606): its threshold plus
#: its worst case, read from the same ceilings its walk sets its deadlines
#: from, so there is no second number to drift from the first.
#: `test_606_the_wait_before_a_rung_is_computed_from_the_rung_below_it` reads
#: these assignments off the source. THIS IS A BOUND THAT EXISTS TO KEEP A
#: RESTORE CERTAIN, and nothing else: a rung that fell due while the rung below
#: was still walking would give up on (or act over) a restore that rung could
#: yet have finished. It holds a ceiling's worth and not the requests' own
#: seconds or a tick's lag between phases; across those, the walk owning the
#: tick (`consider`) is what keeps two rungs from overlapping.
#:
#: THERE IS NO CENSUS IN THIS COMMENT AND THAT ABSENCE IS THE POINT. `BOUND_S` is
#: derived in `docs/results/275-the-boxes-fix-the-camera-themselves.md`, part 6 (MERGED
#: episodes; part 1's 47-outage census is SUPERSEDED), and the per-rung projection of
#: the record's episodes lives in that same file, each figure carrying the bound and the
#: population it was projected under. The census that used to stand here went stale
#: twice in one day: a dated figure belongs in the file that dates it, beside its own
#: denominator.
RUNG1_AFTER_S = BOUND_S
RUNG2_AFTER_S = RUNG1_AFTER_S + RUNG1_BUDGET_S
RUNG3_AFTER_S = RUNG2_AFTER_S + RUNG2_BUDGET_S

#: The three rungs, as numbers that go on the row.
RUNG_APP_WAY_BACK = 1
RUNG_DAEMON_RESTART = 2
RUNG_GIVE_UP = 3

#: `rung -> the fault age past which it may fire`, so the row's `rung` and the
#: predicate behind it read off one table.
RUNG_AFTER_S: dict[int, float] = {
    RUNG_APP_WAY_BACK: RUNG1_AFTER_S,
    RUNG_DAEMON_RESTART: RUNG2_AFTER_S,
    RUNG_GIVE_UP: RUNG3_AFTER_S,
}

# =====================================================================
# THE RATE BOUND. PERCEPTION HAD NONE; THE STRUCTURE IS camera_heal's AND
# EVERY NUMBER IS THIS CENSUS's.
# =====================================================================
#
# `brain/body/camera_heal.py:CameraHealWatcher._decide` is the shape ported
# here: a rolling list of attempt times pruned to the last hour, and the gates
# read in an order that makes the FIRST refusal the recorded one. Its
# CONSTANTS are not adopted -- brief 275's 11:02Z amendment says so in as many
# words (bound 120 s, floor 900 s, 3 an hour) -- and none of the three numbers
# below is near one of them.

#: THE ROLLING WINDOW. One hour, the same window `camera_heal` prunes against
#: and the same window `ingest_head.RESTART_COOLDOWN_S` (3600.0, read from the
#: tree) already uses for the retired restart POST.
HOUR_S = 3600.0

#: THE FLOOR BETWEEN TWO ACTUATIONS, AND IT IS CENSUS-DERIVED. 113.002 s is
#: the gap between the one FRAGMENT PAIR the census identifies -- outage
#: $.since 2026-09-15T03:20:29.525Z and its continuation at 03:22:22.527Z,
#: which are one physical outage split by a perception restart (brief 274 step
#: 2's defect, and note (b) on `BOUND_S`). Two outage STARTS closer together
#: than that known fragmentation therefore get ONE actuation and not two,
#: which is the right answer because they are one outage.
#:
#: ONE MEASURED GAP FALLS UNDER THIS FLOOR, NOT THREE, and the count moved with
#: the 15:35Z amendment's subject rather than with the data. Over the 39 MERGED
#: episode starts the minimum gap is still 69.430 s and it is the only one
#: under the floor; the other two this comment used to name, 76.491 s and
#: 107.283 s, are now INSIDE merged episodes and are not gaps between starts at
#: all. THE FLOOR'S OWN VALUE SURVIVES THE MERGE UNCHANGED, which is why it is
#: still 113.002: that pair is split by a perception restart (`tick_started
#: 2026-09-15T03:22:22.523Z`) and a new process's `_fault_since` is `None`, so
#: merging cannot join it and the fragmentation this floor exists for is still
#: in the record.
#:
#: AND IT IS STRICTLY BELOW `RUNG1_BUDGET_S` (210 s) ON PURPOSE, so it can
#: never refuse the ladder's own designed escalation: rung 2's threshold is
#: exactly 210 s after rung 1's, and a floor at or above that would hold rung 2
#: for ever on a near miss of a few milliseconds.
MIN_ATTEMPT_GAP_S = 113.002

#: THE CEILING: four actuations in a rolling hour, then nothing. Derived, with
#: the arithmetic: replaying the census's per-outage rung table over the 47
#: outages, the maximum number of rung firings in any rolling hour is **2**
#: (the hour from 2026-09-13T11:21:09.074Z, computed 2026-10-25 from
#: `275-census/12c`'s table: rung-1 outages contribute one firing, rung-3
#: outages two). Four is double the worst hour in the record, so no hour the
#: store has ever seen is refused by this ceiling, and a camera that four
#: attempts have not fixed is not a camera an attempt fixes.
#:
#: THE INVARIANT IS THE PRODUCT, and `camera_heal`'s own 2026-10-12 incident
#: is why it is asserted rather than assumed:
#:
#:      MIN_ATTEMPT_GAP_S * ATTEMPTS_PER_HOUR < HOUR_S
#:      113.002 * 4 = 452.008 < 3600        -- reachable, with margin
#:
#: At 900 x 4 = 3600, dead equal, the ceiling is UNREACHABLE for ever: the
#: fifth decision cannot come before 3600 s and by then the first has left the
#: window. That pair shipped once and healed twelve times in a row under a cap
#: of four. The agreement with `camera_heal` here is the INVARIANT's FORM, not
#: either number: 900 and 3 are its, 113.002 and 4 are this census's.
ATTEMPTS_PER_HOUR = 4

#: WHAT RUNG 3 IS. Having walked rung 1 and rung 2 and still not seen a frame,
#: the ladder gives up for an hour and says so on a row. One hour is the
#: rolling window's own length, so "gave up" and "hit the ceiling" clear at
#: the same scale -- and it is the figure perception's own retired restart leg
#: already waits (`ingest_head.RESTART_COOLDOWN_S` 3600.0, read from the
#: tree). It is NOT `camera_heal.MIN_HEAL_GAP_S` (900.0), which is a floor
#: between heals and a different quantity.
COOLDOWN_S = HOUR_S

#: HOW FAR BACK THE SECOND-ACTUATOR INTERLOCK LOOKS. A brain-side heal inside
#: the time our own rung 1 needs for one whole way back is a heal we would be
#: acting on top of: the two actuators would be inside one another's blast
#: radius, each reading the other's restart as the camera's own behaviour. So
#: the window is `RUNG1_BUDGET_S` -- derived from the three ceilings read off
#: the hand tool, not from `camera_heal`'s own floor.
INTERLOCK_LOOKBACK_S = RUNG1_BUDGET_S

#: How many of the brain's own rows the interlock reads. The brain's watcher
#: writes at most a couple of rows per episode (its own change-of-reason rule),
#: so 50 is far past anything `INTERLOCK_LOOKBACK_S` can hold, and a bound is
#: here because an unbounded read inside a tick is not one.
INTERLOCK_ROWS_LIMIT = 50

# =====================================================================
# THE ROUTES. ONE SPELLING EACH, SHARED WITH THE HAND TOOL.
# =====================================================================

#: THE PI's FOUR ROUTES, AND THE ALLOWLIST IS EXACTLY THESE. Brief 275: the
#: grant widens from GET to the app way back and to ONE root command, "no
#: other `sudo`, no other Pi route, nothing on gx10-2". Each path appears once
#: here and once in `tools/camera_wayback.sh`, and
#: `tests/rules/test_perception_camera_recovery.py` reads the script's text for
#: each of these four constants so the hand tool and this leg cannot drift.
STOP_PATH = "/api/apps/stop-current-app"
APP_STATUS_PATH = "/api/apps/current-app-status"
START_PATH = "/api/apps/start-app/"
SHELL_STATUS_PATH = "/status"

#: THE APP RUNG 2 STARTS AFTER THE DAEMON RESTART, AND IT IS THE ROUTE'S OWN
#: STEP (brief 601): `POST <daemon>:8000/api/apps/start-app/body`, the name the
#: body is deployed under. Rung 1 reads the name off `/status` because it
#: starts back what it stopped; after a daemon restart `/status` on :8765 has
#: no app behind it to answer (11-23 07:35:48Z: daemon active, no app, :8765
#: not listening), so there is nothing to read and the route's name is used.
BODY_APP = "body"

#: How often a poll is taken while a phase waits, in seconds -- the hand
#: tool's own `POLL_EVERY_S` (`tools/camera_wayback.sh:108`, default 2). The
#: tick runs at 15 Hz and the daemon is not polled at 15 Hz.
POLL_EVERY_S = 2.0

#: "ANSWERING IS NOT SEEING" (CLAUDE.md: a camera that answers 200 can serve
#: one frame for a day). A frame older than this is not a return, whatever the
#: status code. The hand tool's own `FRAME_FRESH_MS`
#: (`tools/camera_wayback.sh:116`, default 2000).
FRAME_FRESH_MS = 2000.0

#: THE ONE ROOT COMMAND, AS A CONSTANT TUPLE, AND IT IS THE WHOLE GRANT.
#: Brief 275: "the ssh key path comes from the environment with no code
#: default, the command is a constant, nothing of the Pi's enters an argv but
#: that constant."
DAEMON_UNIT = "reachy-mini-daemon"
DAEMON_RESTART_COMMAND: tuple[str, ...] = ("sudo", "-n", "systemctl", "restart", DAEMON_UNIT)

#: The ssh options, fixed by the brief's own argv:
#: `ssh -o BatchMode=yes -o IdentitiesOnly=yes -i <key> <target> <command>`.
#: `BatchMode=yes` is what makes a missing key a non-zero exit instead of a
#: prompt nobody is there to answer; `IdentitiesOnly=yes` is what makes `-i`
#: the key that is used rather than the first one an agent offers.
SSH_OPTIONS: tuple[str, ...] = ("-o", "BatchMode=yes", "-o", "IdentitiesOnly=yes")

#: THE ONE BLOCKING CALL OF RUNG 2, BOUNDED. A CHOSEN ceiling: no measurement
#: of this command's duration exists (see `DAEMON_CEILING_S`), and unlike that
#: budget this one is paid INSIDE a tick, so it is small on purpose. A
#: `systemctl restart` that has not answered in 10 s is reported as a timeout
#: and rung 2's frame wait still runs its course.
SSH_TIMEOUT_S = 10.0

# =====================================================================
# THE ENVIRONMENT: THE ARM, AND RUNG 2's TWO NAMES WITH NO CODE DEFAULT
# =====================================================================

#: ARMS THE WHOLE LADDER, AND IT SHIPS OFF. Landing this file changes no
#: behaviour on the live box until this name says yes: with it unset the
#: ladder is constructed, decides nothing, acts not at all and writes no row.
#:
#: WHY NOTHING IS WRITTEN WHILE DISARMED, which is the opposite of
#: `camera_heal`'s choice to write "this is where a heal would have fired".
#: That watcher writes the disarmed row because the Pi's own journal keeps no
#: record of the fault at all; perception already writes a `camera_fault` row
#: every 10 s carrying `$.since` and `$.seconds`, so "which rung would this
#: outage have reached" is a query over rows the box already has -- it is
#: exactly the query the census ran to build the per-outage rung table. A
#: second row saying the same thing would be a new event name for a quantity
#: already recorded, and the brief's own instruction is that landing the code
#: changes no behaviour until the name is set.
ARM_ENV = "PERCEPTION_ALLOW_CAMERA_RECOVERY"

#: RUNG 2's KEY AND TARGET, WITH **NO CODE DEFAULT**, which is the point.
#: `body/deploy/_common.py`'s `RRROBOT_SSH_KEY` is disqualified as the name to
#: reuse precisely because it carries a default: a service URL -- or a key
#: path, or a `user@host` -- comes from the env with no code default
#: (CLAUDE.md, incident 162), so that a box without the grant cannot fire by
#: inheriting one. With either name absent, rung 2 is UNAVAILABLE in the row's
#: vocabulary and no argv is built.
SSH_KEY_ENV = "PERCEPTION_PI_SSH_KEY"
SSH_TARGET_ENV = "PERCEPTION_PI_SSH_TARGET"

# =====================================================================
# THE OUTCOME VOCABULARY. CLOSED, AND ENUMERATED HERE.
# =====================================================================

#: The rung fired and a genuinely fresh frame came back inside the wait: a new
#: `seq` and an `X-Frame-Age-Ms` under `FRAME_FRESH_MS`, not an ETag-only test.
OUTCOME_FRAME_RETURNED = "fired-and-the-frame-returned"

#: The rung was attempted and no fresh frame came. **IT COVERS EVERY WAY THE
#: WALK CAN END WITHOUT A FRAME**, and `why` on the row is the discriminator: a
#: step whose POST failed, a daemon that would not answer (which is state
#: UNKNOWN, never "not running"), a terminal `error` state, or one of the three
#: ceilings passing. One word, because they are one fact for the reader who
#: asks "did the camera come back"; `steps` and `why` carry which.
OUTCOME_NO_FRAME = "fired-and-no-frame"

#: THE RUNG COULD NOT BE RUN AT ALL, decided BEFORE anything was issued. Two
#: cases, each named in `why`: rung 2 with `PERCEPTION_PI_SSH_KEY` or
#: `PERCEPTION_PI_SSH_TARGET` absent (no key, no target -- the brief's case),
#: and rung 1 when `/status` carries no app name, because the app to start
#: back is the one thing that cannot be guessed and starting a guessed name is
#: how a stop becomes permanent.
OUTCOME_UNAVAILABLE = "unavailable"

#: RUNG 2's SSH OR SUDO SAID NO AT FIRING TIME, AND IT IS A DISTINCT READING
#: FROM `unavailable`. Step 0's reading -- `sudo -n true; echo $?` printing 0
#: from gx10-1's own Pi login (pollen@reachy-mini) at
#: 2026-10-25T10:49:09.054394303Z, ssh exit 0, stderr 0 bytes -- proves
#: non-interactive sudo for `true` and does NOT prove that
#: `systemctl restart reachy-mini-daemon` is permitted by the sudoers policy.
#: The restart is not run against a healthy robot to find out (its live session
#: is not a bench), so rung 2's first real exit code is a reading still to be
#: taken, and this word is where it lands: sudo or ssh refused AT FIRING, as
#: against unavailable AT BUILD.
OUTCOME_REFUSED_FIRING = "refused-at-firing"

#: THE SECOND-ACTUATOR INTERLOCK FIRED: the store holds evidence that the
#: brain's own `CameraHealWatcher` acted on this camera inside
#: `INTERLOCK_LOOKBACK_S`. Rung 1 refuses rather than stacking a second
#: restart on top of the brain's.
OUTCOME_REFUSED_SECOND_ACTUATOR = "refused-second-actuator"

#: THE INTERLOCK COULD NOT BE READ, WHICH IS NOT THE SAME AS NO HEAL. A sink
#: that is not store-bound, a socket that is down, a query that raised: an
#: absent reading is ABSENT and never a zero, so it gets its own word and rung
#: 1 refuses on it. This is the honest cost of a mechanical interlock: with no
#: store, the ladder does not act.
OUTCOME_REFUSED_SECOND_ACTUATOR_BLIND = "refused-second-actuator-unreadable"

#: THE RATE BOUND REFUSED IT: either the floor since the last actuation
#: (`MIN_ATTEMPT_GAP_S`) or the rolling-hour ceiling (`ATTEMPTS_PER_HOUR`).
#: `why` names which, and `attempts_in_hour`/`attempts_per_hour` are on the row
#: so the bound is ON the row and not only in this file.
OUTCOME_REFUSED_RATE = "refused-rate"

#: EITHER RUNG 3 ITSELF -- the give-up, `rung: 3` -- or a lower rung refused
#: because the cooldown rung 3 started is still in force. `rung` tells them
#: apart and `cooldown_left_s` is on the row.
OUTCOME_COOLING_DOWN = "cooling-down"

#: THE CLOSED SET. A row carries one of exactly these eight and nothing else;
#: `tests/rules/test_perception_camera_recovery.py` asserts every row every arm
#: produces is in here, so a ninth word cannot arrive without this line moving.
OUTCOMES: tuple[str, ...] = (
    OUTCOME_FRAME_RETURNED,
    OUTCOME_NO_FRAME,
    OUTCOME_UNAVAILABLE,
    OUTCOME_REFUSED_FIRING,
    OUTCOME_REFUSED_SECOND_ACTUATOR,
    OUTCOME_REFUSED_SECOND_ACTUATOR_BLIND,
    OUTCOME_REFUSED_RATE,
    OUTCOME_COOLING_DOWN,
)

#: THE REFUSALS THAT ARE ABOUT THIS BOX RATHER THAN ABOUT ONE RUNG. The
#: cooldown and the rate bound (the floor and the hourly ceiling) say "this box
#: does not actuate this camera now": a fact about rungs 1 and 2 together, and
#: no fact at all about rung 3, which actuates nothing. Enumerated as a named
#: set because `_next_rung` has to ask whether a rung's box-scoped refusal is
#: already on the record, and a membership test over a set declared beside the
#: vocabulary cannot drift from it the way a retyped pair of strings would.
_BOX_SCOPED_OUTCOMES: tuple[str, ...] = (OUTCOME_COOLING_DOWN, OUTCOME_REFUSED_RATE)

# The phases of a walk. Internal; they reach a reader as the row's `steps`.
#: RUNG 1's STOP, AND IT IS A PHASE OF ITS OWN SINCE BRIEF 275's REVIEW
#: (finding 3). It was declared with the others and never used, because the
#: stop POST was issued in the same call as the GET that reads the app name --
#: which made "at most one request per tick" false on the firing tick, measured
#: at 2 requests and 6.0 s. It is the only phase of the walk that sits BEFORE
#: an actuation, so it is the only one that may abandon the walk.
_PHASE_STOP = "stop"
_PHASE_AWAIT_STOPPED = "await-stopped"
_PHASE_START = "start"
_PHASE_AWAIT_RUNNING = "await-running"
_PHASE_SSH = "ssh"
#: RUNG 2, AFTER THE RESTART: wait (inside `DAEMON_CEILING_S`, the deadline set
#: at firing) for the daemon to answer `current-app-status`, then start the app
#: unless it already runs (brief 601).
_PHASE_AWAIT_DAEMON = "await-daemon"
_PHASE_AWAIT_FRAME = "await-frame"

#: The app states that mean "still on its way" while waiting for a stop, and
#: the ones that mean running. Lowercased before the test, and matched as
#: SUBSTRINGS exactly as `tools/camera_wayback.sh`'s `case` does -- the daemon
#: answers `{"state": "running"}` and the shapes it answers with are the
#: robot's, not ours.
_SHELL_STATES = ("running", "starting", "stopping")
_RUNNING_STATES = ("running",)
_ERROR_STATES = ("error",)


# =====================================================================
# EVERY ATTRIBUTE THE LADDER HOLDS, IN FOUR GROUPS, EACH WITH WHERE IT IS
# CLEARED -- BECAUSE THE FIELD THAT WAS CLEARED NOWHERE WAS NOT CAUGHT BY CARE
# =====================================================================
#
# `_since_ts` was initialised in `__init__`, set in `_fire` and cleared NOWHERE,
# so a new episode's refusal row carried the PREVIOUS outage's `$.since`
# (brief 275's review, finding 1; driven: a `refused-rate` row belonging to the
# 2026-10-24T00:00:00.000Z outage carrying 2026-10-23T22:57:25.524Z, which a
# census grouping by `$.since` would file under an outage that closed hours
# earlier). It survived the arm written for exactly that defect because the arm
# asserted four fields while `_verdict`'s comment claimed "EVERY FIELD OF THE
# WALK IS CLEARED HERE" over a set nobody had enumerated -- a prose claim
# standing in for a count.
#
# So the set is DATA, the four groups are closed and disjoint, and
# `tests/rules/test_perception_camera_recovery.py::
# test_every_attribute_of_the_ladder_is_enumerated_with_where_it_is_cleared`
# asserts this union is EXACTLY the ladder's own `vars()`. A thirteenth walk
# field cannot arrive without a clearing decision being taken for it.

#: THE WALK IN FLIGHT. Every one is set by `_fire` or by a step of the walk,
#: and every one is cleared by `_clear_walk()` -- which `_verdict` calls on the
#: tick a walk ends and `_step_stop` calls when it abandons a walk that has
#: issued nothing. SIX ARE READ BY `_row` and are why clearing is not tidiness:
#: `_started` (`elapsed_s`), `_steps`, `_app`, `_seq_before`, `_since_ts`
#: (`since`) and `_decided_fault_s` (`fault_s`). The other six are read only
#: inside the walk -- `_phase` and `_rung` (which rung, and where it is),
#: `_deadline` (the current ceiling), `_next_poll` (the 2 s poll pace),
#: `_age_before_ms` (the last frame age seen, for the ceiling row) and `_argv`
#: (rung 2's one command, built at firing and held across the one tick that
#: spawns it) -- and they are cleared in the same place anyway, so "where is
#: this field cleared" has ONE answer for all twelve instead of twelve.
_WALK_FIELDS: tuple[str, ...] = (
    "_phase", "_rung", "_deadline", "_next_poll", "_steps", "_app",
    "_started", "_seq_before", "_age_before_ms", "_since_ts",
    "_decided_fault_s", "_argv",
)

#: THE EPISODE'S OWN STATE, cleared in `consider` on the tick
#: `health.fault_since_ts` differs from `_episode`: a new outage resets the
#: climb. `_episode` is REPLACED there rather than emptied, which is the same
#: event; `_rungs_done`, `_rowed` and `_blocked` are `.clear()`ed in those same
#: lines and `_needs_person` is set back to None beside them.
_EPISODE_FIELDS: tuple[str, ...] = (
    "_episode", "_rungs_done", "_rowed", "_blocked", "_needs_person")

#: THE BOX'S OWN STATE, AND IT DELIBERATELY SURVIVES AN EPISODE: the rate bound
#: and the cooldown are about this box over the last hour and not about this
#: outage, which is exactly what makes a flapping camera ONE budget instead of
#: one per flap. `_attempts` is pruned to `HOUR_S` at the top of every
#: `_decide`; `_cooldown_until` is set back to None in `_decide` on the first
#: actuating decision after it expires, and is re-armed by `_give_up`.
_BOX_FIELDS: tuple[str, ...] = ("_attempts", "_cooldown_until")

#: WHAT IS NEVER CLEARED, AND MUST NOT BE. The injected collaborators and the
#: two derived bases are construction-time and immutable for the life of the
#: ladder. `rows` and `attempts` are PUBLIC counters over the life of the
#: PROCESS -- `tick_summary` reads the first through its own per-window counter
#: -- so clearing either at an episode or a verdict would make a lifetime
#: figure count a window it never measured.
_LADDER_FIELDS: tuple[str, ...] = (
    "_cfg", "_clock", "_wall", "_post", "_get", "_run_ssh", "_query",
    "_arm", "_env", "shell_base", "daemon_base", "rows", "attempts",
)


def recovery_arm_reason() -> str | None:
    """Why the ladder may not act now, or None if it may.

    Read at DECISION time and never at construction, which is
    `ingest_head.restart_block_reason`'s own stated reason: a long-running
    process must not carry an arming decision taken minutes earlier.
    """
    if not _env_flag(ARM_ENV):
        raw = os.environ.get(ARM_ENV)
        how = "is not set" if raw is None else f"is set to {raw.strip()!r}, which is not a yes"
        return (
            f"{ARM_ENV} {how}; the camera recovery ladder is armed only by the "
            "deployed unit's env file (deploy/perception.service)"
        )
    return None


def _get(url: str, timeout: float) -> tuple[int | None, str, str | None]:
    """One GET, as `(status, body, error)`. The layer `_post` already uses.

    `urllib` and not the keep-alive `http.client` connection the frame fetch
    holds: these are one-off control-plane calls on a different port, and the
    frame socket is not shared with them.
    """
    try:
        with urllib.request.urlopen(url, timeout=timeout) as resp:
            return resp.status, resp.read().decode("utf-8", "replace"), None
    except urllib.error.HTTPError as exc:
        return exc.code, "", f"HTTPError: {exc.reason}"
    except (TimeoutError, urllib.error.URLError, OSError) as exc:
        return None, "", f"{type(exc).__name__}: {exc}"


def _run_ssh(argv: tuple[str, ...], timeout: float) -> tuple[int | None, str]:
    """Run rung 2's one command. `(returncode, text)`; None means it did not run.

    **A TEST CAN NEVER REACH THE REAL PI THROUGH THIS FUNCTION.**
    `tests/conftest.py`'s outbound-socket guard is this interpreter's only and
    says so itself -- "subprocesses, which talk over pipes, and anything in
    another process -- this patch is this interpreter's only" (`:377-378`, blob
    f67a4a8ce885fd12f2442e196f92a481cf29e074) -- so the mechanism that covers
    the HTTP leg cannot cover this one, and the refusal is here instead, one
    statement before the spawn, in the shape
    `ingest_head.restart_block_reason` already uses: being under pytest blocks
    it unconditionally and no environment variable lifts it. A test that drives
    rung 2 injects its own `run_ssh` and this body is never entered.
    """
    if under_test():
        raise RuntimeError(
            "this is a test run (pytest); rung 2's ssh is never spawned from "
            "one, and no environment variable lifts this. A test drives rung 2 "
            "through an injected `run_ssh`."
        )
    try:
        #: A LIST, NEVER A SHELL, and `shell=` is not passed: the argv is
        #: built from two module constants and two env values, so there is
        #: no string for a shell to re-split.
        done = subprocess.run(
            list(argv), capture_output=True, text=True, timeout=timeout, check=False,
        )
    except subprocess.TimeoutExpired:
        return None, f"timed out after {timeout:.0f} s"
    except OSError as exc:
        return None, f"{type(exc).__name__}: {exc}"
    tail = (done.stderr or done.stdout or "").strip()
    return done.returncode, tail[-200:]


def shell_base(camera_url: str) -> str:
    """The shell's own base, derived from the configured camera URL.

    NO ADDRESS IS SPELLED HERE. `/status` lives on the shell that serves the
    frames (`http://<host>:8765/status`, CLAUDE.md: "Which app the robot runs
    is read from the robot (`/status` on :8765)"), so the host and port come
    off `Config.camera_url` -- which is itself an env value -- and a box
    pointed at a different camera reads that camera's status and no other.
    """
    parts = urllib.parse.urlsplit(camera_url)
    return f"{parts.scheme}://{parts.netloc}"


def _app_state(body: str) -> str:
    """`current-app-status`'s state, lowercased, or "" for "no current app".

    A PARSER AND NEVER A GREP. The daemon answers
    `{"info": {...}, "state": "running", "error": null}` while an app is up and
    a bare `null` between a stop and a start -- a JSON document that is not an
    object, and the shape that made a hand-run stop-poll print `parse_fail`
    twelve times on 2026-10-04 in the one state it was waiting for. An
    unparseable body is "" as well, and "" is terminal: the caller treats it as
    state UNKNOWN or as the app being gone depending on which wait it is in,
    and never as "running".
    """
    try:
        node = json.loads(body)
    except (ValueError, TypeError):
        return ""
    if not isinstance(node, dict):
        return ""
    state = node.get("state")
    return "" if state is None else str(state).strip().lower()


def _shell_app(body: str) -> str | None:
    """`/status`'s `$.app`: the app that is running, or None.

    THE APP TO START BACK IS THE ONE THAT WAS RUNNING, read from the robot
    before anything is stopped -- the same field, by the same path, that
    `tools/camera_wayback.sh` reads (`json_get "$STATUS" app`). None is ABSENT
    and the caller refuses on it; nothing here falls back to a name.
    """
    try:
        node = json.loads(body)
    except (ValueError, TypeError):
        return None
    if not isinstance(node, dict):
        return None
    app = node.get("app")
    if app is None or not str(app).strip():
        return None
    return str(app).strip()


class CameraRecoveryLadder:
    """Brief 275's ladder: one owner, one rung per tick, no sleep.

    Everything that reaches the robot or the store is injected, so a test
    drives the whole walk offline and the real Pi is never addressed: `post`
    (`ingest_head._post`'s signature), `get` (`_get`'s), `run_ssh`
    (`_run_ssh`'s) and `query` (the store sink's read leg, which RAISES and
    never guesses).
    """

    def __init__(
        self,
        config: Config,
        *,
        clock: Callable[[], float] = time.monotonic,
        wall: Callable[[], float] = time.time,
        post: Callable[[str, float], tuple[int | None, str | None]] | None = None,
        get: Callable[[str, float], tuple[int | None, str, str | None]] | None = None,
        run_ssh: Callable[[tuple[str, ...], float], tuple[int | None, str]] | None = None,
        query: Callable[..., list[dict]] | None = None,
        arm: bool | None = None,
        env: dict[str, str] | None = None,
    ) -> None:
        self._cfg = config
        self._clock = clock
        #: TWO CLOCKS, DIFFERENT JOBS, the arrangement `camera_heal` states:
        #: `clock` is monotonic and every bound, floor, ceiling and deadline
        #: here is measured against it; `wall` exists only so the interlock's
        #: `ts >=` filter can be an ISO stamp the store understands. No
        #: duration is ever differenced out of two wall stamps.
        self._wall = wall
        self._post = post if post is not None else _post
        self._get = get if get is not None else _get
        self._run_ssh = run_ssh if run_ssh is not None else _run_ssh
        self._query = query
        #: `None` means "read `ARM_ENV` at decision time", which is what
        #: production does. A test passes True to drive the firing path.
        self._arm = arm
        #: `None` means `os.environ`, read at firing time for the same reason
        #: the arm is.
        self._env = env
        self.shell_base = shell_base(config.camera_url)
        self.daemon_base = config.daemon_base.rstrip("/")

        #: The open episode's `$.since`, so a new outage resets the rungs.
        self._episode: str | None = None
        #: Rungs this episode has SPENT: the rung issued its actuation (or was
        #: built and found unavailable) and a result was rowed for it. A
        #: refusal that could pass later -- the rate bound, the cooldown --
        #: does NOT spend one.
        self._rungs_done: set[int] = set()
        #: RUNGS BLOCKED FOR THE REST OF THIS EPISODE BY A RUNG-SCOPED REFUSAL,
        #: AND IT CANNOT BE `_rungs_done`. Brief 275's review ruling, verbatim:
        #: "The interlock is rung-1-scoped: when it refuses, rung 1 is
        #: UNAVAILABLE FOR THIS EPISODE and `_next_rung` must offer rung 2 once
        #: rung 2's threshold is passed. Rung 1 must NOT be counted as an
        #: attempt against the hourly ceiling -- so carry 'blocked this
        #: episode' in its own set, distinct from `_rungs_done`, and say in a
        #: comment why the two cannot be one."
        #:
        #: WHY THEY CANNOT BE ONE SET. `_rungs_done` means SPENT and `_blocked`
        #: means NEVER RAN, and three readers tell them apart:
        #:
        #:  1. THE GIVE-UP ROW. `_climb_words` builds rung 3's sentence out of
        #:     these two sets. Merged, the row would say the app way back was
        #:     walked and brought no frame on an episode where the ladder never
        #:     touched the robot -- a figure about the wrong subject, and a
        #:     sentence prescribed by a comment rather than measured.
        #:  2. THE RATE BUDGET. An interlock refusal appends nothing to
        #:     `_attempts`, so an honest ABSENT costs the hourly ceiling
        #:     nothing. A rung in `_rungs_done` is one the ladder reports as
        #:     having acted; the two words would then disagree about whether
        #:     anything was issued.
        #:  3. A FUTURE RE-ARM. "Spent" is terminal by design and "blocked" is
        #:     an episode-scoped fact about a DIFFERENT actuator; whoever
        #:     widens either one needs to know which they are widening.
        self._blocked: set[int] = set()
        #: `(rung, outcome)` already rowed this episode, so a refusal that
        #: holds for a thousand ticks is one row and not a thousand. The same
        #: once-per-distinct-reason shape `_publish` already uses for
        #: `app_restart_suppressed`.
        self._rowed: set[tuple[int, str]] = set()
        #: Monotonic times of the actuations of the last hour, pruned on every
        #: decision. `camera_heal._decide`'s rolling list.
        self._attempts: list[float] = []
        #: When the cooldown rung 3 started ends, monotonic.
        self._cooldown_until: float | None = None
        #: WHICH STEP FAILED, for rung 3's line (brief 601, widened by 606 to
        #: every end): the STOP, the DAEMON RESTART, the app START or the
        #: CAMERA check, of the last walk that ended without a frame. None
        #: until a walk so ends, and the line then says nothing was issued.
        self._needs_person: str | None = None

        # the walk in flight
        self._phase: str | None = None
        self._rung: int | None = None
        self._deadline: float | None = None
        self._next_poll: float = 0.0
        self._steps: list[str] = []
        self._app: str | None = None
        self._started: float | None = None
        self._seq_before: int | None = None
        self._age_before_ms: float | None = None
        self._since_ts: str | None = None
        #: THE OUTAGE'S AGE AT THE MOMENT THE DECISION WAS TAKEN, captured
        #: because it cannot be read back later: the row for a rung whose frame
        #: RETURNED is written on the very tick `observe` cleared the fault, so
        #: `health.fault_s` there is a true 0.0 about a different question. A
        #: row carrying that zero would say the ladder acted on a well camera.
        self._decided_fault_s: float | None = None
        #: Rung 2's argv, built at firing and held across the one tick that
        #: spawns it. Empty until then, and rebuilt from the env every firing.
        self._argv: tuple[str, ...] = ()

        #: Rows written, for `tick_summary`'s counter.
        self.rows = 0
        #: Actuations issued over the life of the process.
        self.attempts = 0

    # -- the public call, once per tick ------------------------------------

    def consider(self, health: CameraHealth, result: Any = None) -> dict[str, Any] | None:
        """One tick's worth of ladder. A row to append, or None.

        At most ONE row and at most ONE request per call: the walk is
        tick-spanning state, so `tick()` never waits on the Pi for longer than
        a single bounded request. BOTH HALVES OF THAT ARE DRIVEN, the request
        half because it was false: rung 1's firing tick paid the app-name GET
        and the stop POST together, measured at 2 requests and 6.0 s at
        `timeout_s` 3.0 (brief 275's review, finding 3). The stop has its own
        phase now and
        `tests/rules/test_perception_camera_recovery.py::
        test_rung_1_pays_at_most_one_request_per_tick_and_the_stop_is_its_own_phase`
        counts the requests PER TICK across a whole walk -- a total over the
        walk cannot tell one tick paying two from two ticks paying one.
        """
        now = self._clock()
        if self._phase is not None:
            # A WALK IN FLIGHT OWNS THE TICK, and it is not abandoned when the
            # camera comes back: once the stop POST has been issued, the start
            # POST has to follow or the app stays stopped. The frame wait is
            # what notices the return.
            return self._advance(health, result, now)

        since_ts = health.fault_since_ts
        if since_ts != self._episode:
            self._episode = since_ts
            self._rungs_done.clear()
            self._rowed.clear()
            #: AND THE BLOCKED SET, which is episode-scoped for the same reason
            #: the spent set is: a new outage is a new question about the
            #: second actuator, and last outage's ABSENT reading is not an
            #: answer about this one.
            self._blocked.clear()
            self._needs_person = None
        if since_ts is None or health.state == CAMERA_OK:
            return None
        if not self._armed():
            return None
        rung = self._next_rung(health.fault_s)
        if rung is None:
            return None
        return self._decide(rung, health, now)

    #: THERE IS NO `snapshot()`, AND ITS ABSENCE IS A DECISION (brief 275's
    #: review, finding 5). One existed, with no caller anywhere in
    #: `perception/`, `brain/` or `tests/`, and it published `_rung` -- which
    #: `_fire` set and nothing cleared -- so the first reader it ever got would
    #: have been handed the rung of a walk that ended an hour ago under the
    #: name of a live reading. Dead code that reports a stale reading gets a
    #: caller or gets deleted, and 275 gives it none: the ladder's whole state
    #: reaches a reader as the `camera_recovery` ROW, and the counter
    #: `tick_summary.faults.recovery_rows` is `tick.py`'s own.
    #: `test_the_ladders_public_surface_is_exactly_what_production_calls` pins
    #: the census, so a second uncalled reader cannot arrive quietly.

    # -- the gates, in the order that makes the FIRST refusal the record ----

    def _armed(self) -> bool:
        if self._arm is not None:
            return bool(self._arm)
        return recovery_arm_reason() is None

    def _next_rung(self, fault_s: float) -> int | None:
        """WHICH RUNG THIS TICK IS ABOUT, AND THE SCOPES DECIDE WHAT IS LEFT.

        The ACTUATING rungs (1 and 2) are offered lowest first and never out of
        order: an outage already past rung 3's threshold when this process
        started still gets rung 1 first, because "give up" without having tried
        is not a ladder, and the floor between actuations paces the climb from
        there. A rung is passed over when it is SPENT (`_rungs_done`), BLOCKED
        for this episode (`_blocked`, the interlock's scope) or when its own
        box-scoped refusal is already on a row this episode.

        RUNG 3 IS NOT IN THAT LOOP, which is finding 2's whole shape: it
        actuates nothing, so no actuation scope can hold it, and past its
        threshold it is offered whatever happened below it -- including when
        every rung below is blocked and the store cannot be read at all. Once
        per episode, because it spends itself.

        THE EARLY `return None` RESTS ON ONE FACT: the thresholds are strictly
        increasing (`BOUND_S` < `BOUND_S + 210` < `BOUND_S + 450`, the values
        `test_the_rung_budgets_are_the_hand_tools_own_ceilings` pins), so if the
        lowest rung still available is not due, nothing above it is either.

        THE TWO COMPARISONS BELOW ARE ONE SENSE, written down because they read
        differently: rungs 1 and 2 `return None` while
        `fault_s <= RUNG_AFTER_S[rung]`, and rung 3 is offered while
        `fault_s > RUNG_AFTER_S[RUNG_GIVE_UP]`. Those are complements, not two
        senses -- at every rung the threshold VALUE is the rung below, and
        firing needs an age STRICTLY past it. `BOUND_S` carries a margin of one
        tick interval for exactly that reason (brief 275's 15:35Z amendment):
        the landed 108.604 s WAS the maximum qualifying self-heal, the same
        double bit for bit, so the boundary rested on a float equality holding.
        `test_the_bound_is_driven_from_both_sides_through_the_production_path`
        drives both sides of it, and
        `test_the_bound_is_strictly_above_the_census_maximum_and_the_rule_sentence_travels`
        reds if a re-derivation ever sets the two equal again.
        """
        for rung in (RUNG_APP_WAY_BACK, RUNG_DAEMON_RESTART):
            if rung in self._rungs_done or rung in self._blocked:
                continue
            if fault_s <= RUNG_AFTER_S[rung]:
                return None
            if self._box_refusal_rowed(rung):
                continue
            return rung
        if RUNG_GIVE_UP not in self._rungs_done and fault_s > RUNG_AFTER_S[RUNG_GIVE_UP]:
            return RUNG_GIVE_UP
        return None

    def _box_refusal_rowed(self, rung: int) -> bool:
        """Is this rung's BOX-SCOPED refusal already on the record this episode?

        A box-scoped refusal spends no rung on purpose: the cooldown expires
        and the rolling hour rolls, so the rung must still be able to fire
        later. But an unspent rung is offered again on the very next tick,
        `_row`'s once-per-(rung, outcome) dedupe swallows the identical
        refusal, and the decision never reaches any other rung -- so one
        `cooling-down` row for rung 1 held rung 3's give-up for a whole episode
        exactly as the interlock did (finding 2 again, by the other scope).
        What matters is the RECORD: once this rung's refusal is on a row,
        offering it again writes nothing, and the tick is better spent asking
        about the next rung. `_rowed` is cleared per episode, so this is a
        per-episode answer like every other one here.
        """
        return any((rung, outcome) in self._rowed for outcome in _BOX_SCOPED_OUTCOMES)

    def _decide(self, rung: int, health: CameraHealth, now: float) -> dict[str, Any] | None:
        """`camera_heal._decide`'s ORDER -- cooldown, floor, ceiling, interlock,
        act -- WITH THE SCOPE CORRECTION OF BRIEF 275's REVIEW, FINDING 2.

        The first refusal is the one recorded, which is the whole reason the
        order is fixed and written down. What the review's ruling changes is
        not that order but WHICH RUNGS each refusal is about:

          * THE INTERLOCK IS RUNG-1-SCOPED. It says the brain's own actuator
            acted on this camera, or that nobody can tell; neither is a fact
            about the daemon restart and neither is a fact about giving up.
          * THE RATE FLOOR, THE HOURLY CEILING AND THE COOLDOWN ARE
            BOX-SCOPED, and they keep blocking ACTUATION -- rungs 1 and 2.
          * RUNG 3 IS NOT AN ACTUATION. It is the give-up record -- "this needs
            a person" -- so it is decided ABOVE the gates that bound actuation
            and stays reachable past its threshold under every refusal scope,
            including a store that cannot be read at all.

        PRE-FIX: 80 minutes of outage past rung 3's threshold with the store
        unreadable wrote ONE `refused-second-actuator-unreadable` row and then
        nothing, for ever -- one non-spending refusal of rung 1 held the whole
        ladder, so a box whose store socket had not yet bound could neither
        escalate nor give up on a camera that was blind the whole time.
        """
        self._attempts = [t for t in self._attempts if now - t < HOUR_S]
        self._decided_fault_s = health.fault_s

        if rung == RUNG_GIVE_UP:
            return self._give_up(health, now)

        if self._cooldown_until is not None and now < self._cooldown_until:
            return self._row(rung, OUTCOME_COOLING_DOWN, health,
                             why="the ladder gave up on this camera and the cooldown holds",
                             extra={"cooldown_left_s": round(self._cooldown_until - now, 3)})
        self._cooldown_until = None

        last = self._attempts[-1] if self._attempts else None
        if last is not None and (now - last) < MIN_ATTEMPT_GAP_S:
            return self._row(rung, OUTCOME_REFUSED_RATE, health,
                             why=(f"the last actuation was {now - last:.3f} s ago and the "
                                  f"floor is {MIN_ATTEMPT_GAP_S:.3f} s"),
                             extra={"next_allowed_in_s": round(
                                 MIN_ATTEMPT_GAP_S - (now - last), 3)})

        if len(self._attempts) >= ATTEMPTS_PER_HOUR:
            taken = len(self._attempts)
            log.critical(
                "camera recovery: CEILING HIT -- the camera is still faulted (%s) after "
                "%d actuations inside the last hour, at a ceiling of %d an hour. Nothing "
                "further will be attempted: a camera %d actuations did not fix is not a "
                "camera an actuation fixes. This needs a person.",
                health.state, taken, ATTEMPTS_PER_HOUR, taken)
            return self._row(rung, OUTCOME_REFUSED_RATE, health,
                             why=(f"{taken} actuations in the last hour, at a ceiling of "
                                  f"{ATTEMPTS_PER_HOUR}"))

        if rung == RUNG_APP_WAY_BACK:
            blocked, why = self._second_actuator(now)
            if blocked is not None:
                #: RUNG-1-SCOPED, AND THAT IS THE WHOLE OF FINDING 2's FIX:
                #: this episode's rung 1 is over, and `_next_rung` offers rung 2
                #: at its own threshold instead of offering rung 1 for ever.
                #: Carried in `_blocked` and NOT in `_rungs_done` -- see
                #: `_blocked`'s comment in `__init__` for the three readers that
                #: tell "never ran" from "spent".
                self._blocked.add(RUNG_APP_WAY_BACK)
                return self._row(rung, blocked, health, why=why)

        return self._fire(rung, health, now)

    def _give_up(self, health: CameraHealth, now: float) -> dict[str, Any] | None:
        """RUNG 3: GIVE UP, LOUDLY, FOR A COOLDOWN. It actuates nothing.

        Decided before the gates that bound actuation, because it is the record
        that this camera needs a person and not an attempt on it: a box that has
        spent its hourly ceiling, or whose store cannot be read, is exactly the
        box that has to be able to say so. Once per episode -- it spends itself
        -- and `_row`'s dedupe is the second guard on that.
        """
        self._cooldown_until = now + COOLDOWN_S
        self._rungs_done.add(RUNG_GIVE_UP)
        climb = self._climb_words()
        #: WHICH STEP, ON THE LINE, AT EVERY END (briefs 601 and 606): the
        #: stop, the daemon restart, the app start or the camera check -- and a
        #: climb that issued nothing says that, rather than ending on no clause.
        which = ("; needs a person: "
                 + (self._needs_person or "no step of the way back was issued"))
        log.critical(
            "camera recovery: GIVING UP on the head camera: %s, and no fresh frame "
            "came%s. It has been faulted (%s) for %.0f s, past %.3f s. Nothing further "
            "will be attempted for %.0f s. This needs a person.",
            climb, which, health.state, health.fault_s, RUNG3_AFTER_S, COOLDOWN_S)
        return self._row(RUNG_GIVE_UP, OUTCOME_COOLING_DOWN, health,
                         why=(f"{climb} and no fresh frame came{which}; "
                              f"nothing further for {COOLDOWN_S:.0f} s"),
                         extra={"cooldown_left_s": round(COOLDOWN_S, 3)})

    def _climb_words(self) -> str:
        """WHAT THE CLIMB ACTUALLY DID, FOR RUNG 3's OWN SENTENCE AND LOG LINE.

        The give-up row said "rungs 1 and 2 are spent" unconditionally, and the
        log line said "neither the app way back nor the daemon restart brought
        a frame". Both were true only while rung 3 was unreachable unless
        rungs 1 and 2 had really walked -- and finding 2's fix makes rung 3
        reachable with rung 1 blocked for the episode and never run, or with
        both held by the hourly ceiling. A sentence that then reported a walk
        that never happened would be a comment prescribing the report, which
        is a defect this repo has shipped before. So the sentence is BUILT from
        `_rungs_done` and `_blocked`, and the both-spent case keeps its exact
        old words, because for that case they were right.
        """
        if {RUNG_APP_WAY_BACK, RUNG_DAEMON_RESTART} <= self._rungs_done:
            return "rungs 1 and 2 are spent"
        words = []
        for rung in (RUNG_APP_WAY_BACK, RUNG_DAEMON_RESTART):
            if rung in self._rungs_done:
                words.append(f"rung {rung} is spent")
            elif rung in self._blocked:
                words.append(f"rung {rung} was blocked for this episode and never ran")
            else:
                words.append(f"rung {rung} never ran")
        return "; ".join(words)

    # -- the interlock -----------------------------------------------------

    def _second_actuator(self, now: float) -> tuple[str | None, str]:
        """Has the brain's own watcher acted on this camera recently?

        KEYED BY DATAFLOW AND NOT BY A GUESSED PATH. `brain/app.py` builds the
        watcher's sink as `self.store.append("ledger", {"source":
        TELEMETRY_SOURCE, "json": dict(row)}, writer=CAMERA_HEAL_WRITER)`, and
        `camera_heal.WRITER` is `"brain.body.camera_heal"` -- so the `writer`
        COLUMN is the one field that is this actuator's and nobody else's, read
        at the writer rather than guessed. The event name then separates an
        ACTUATION from a poll: `_heal` is the only producer of
        `body.camera_heal_outcome`, and it is reached only after `_decide` has
        set `healing: true` on its own row.
        **AND THE DISTINCTION MATTERS MORE THAN IT LOOKS**: the brain's
        watcher writes a `decided` row on every episode whatever it does, so an
        interlock keyed on the writer alone would refuse rung 1 for ever while
        a DISARMED watcher polled -- an inert ladder, which is the failure a
        floor that never fires already taught this repo.

        Returns `(outcome or None, why)`. A read that could not be taken is
        ABSENT and refuses: `OUTCOME_REFUSED_SECOND_ACTUATOR_BLIND`, never a
        false zero.
        """
        if self._query is None:
            return (OUTCOME_REFUSED_SECOND_ACTUATOR_BLIND,
                    "this sink has no read leg, so the brain's own camera actuator "
                    "cannot be ruled out; an absent reading is not a zero")
        cut = _iso(self._wall() - INTERLOCK_LOOKBACK_S)
        try:
            rows = self._query(
                "ledger",
                where={"writer": BRAIN_CAMERA_HEAL_WRITER, "ts": {">=": cut}},
                order="id desc", limit=INTERLOCK_ROWS_LIMIT,
            ) or []
        except Exception as exc:  # noqa: BLE001 -- unknown is not "no heal"
            return (OUTCOME_REFUSED_SECOND_ACTUATOR_BLIND,
                    f"the interlock read raised ({type(exc).__name__}: {exc}); the "
                    "brain's own camera actuator cannot be ruled out")
        for row in rows:
            payload = row.get("json")
            if isinstance(payload, str):
                # ONE UNWRAP, because some writers' rows hold `json` as a
                # string (CLAUDE.md's `model_gateway` trap). `Store._decode`
                # decodes `("ledger", "json")` already, so this is the belt and
                # not the braces.
                try:
                    payload = json.loads(payload)
                except ValueError:
                    continue
            if not isinstance(payload, dict):
                continue
            event = payload.get("event")
            if event == CAMERA_HEAL_OUTCOME_EVENT or (
                event == CAMERA_HEAL_DECIDED_EVENT and payload.get("healing")
            ):
                return (OUTCOME_REFUSED_SECOND_ACTUATOR,
                        f"the brain's own camera heal acted inside the last "
                        f"{INTERLOCK_LOOKBACK_S:.0f} s ({event}, ledger id "
                        f"{row.get('id')} at {row.get('ts')}); two actuators on one "
                        "camera is a config error and the lever is "
                        "BRAIN_CAMERA_HEAL_ARM in brain.env")
        return None, f"no brain-side heal in the last {INTERLOCK_LOOKBACK_S:.0f} s"

    # -- firing, and the walk -----------------------------------------------

    def _fire(self, rung: int, health: CameraHealth, now: float) -> dict[str, Any] | None:
        self._rung = rung
        self._steps = []
        self._started = now
        self._since_ts = health.fault_since_ts
        #: THE FRAME IDENTITY THE WALK IS MEASURED AGAINST: the camera's own
        #: last FRESH frame, which `CameraHealth` holds and nothing else does.
        #: Read as an attribute and not through `getattr(..., None)`: a default
        #: returned in place of a reading is a valid value that parses, and
        #: `None` here is a real state (no frame has ever arrived) that the
        #: freshness test below treats as "the seq cannot discriminate".
        self._seq_before = health.last_fresh_seq
        self._age_before_ms = None
        if rung == RUNG_DAEMON_RESTART:
            return self._fire_daemon(health, now)
        return self._fire_app_way_back(health, now)

    def _fire_app_way_back(self, health: CameraHealth, now: float) -> dict[str, Any] | None:
        """RUNG 1, FIRST PHASE: READ THE APP NAME. ONE REQUEST, AND NO ACTUATION.

        The stop POST used to be issued in this same call, which made this
        module's own "at most one request per tick" false on exactly the tick
        that first touches the robot: brief 275's review measured 2 bounded
        requests and a 6.0 s worst case at `timeout_s` 3.0 against a 1/15 s
        tick. It is `_PHASE_STOP` now, one tick later (~1/pull_hz, 67 ms at
        15 Hz), and nothing has been actuated when this call returns.

        `now` IS DELIBERATELY UNUSED HERE: this phase starts no clock and sets
        no ceiling, and the stop's ceiling is measured from the `now` of the
        tick that actually posts it. The parameter stays for the symmetry
        `_fire` dispatches on (`_fire_daemon(health, now)`), so the two rungs'
        firing calls have one shape.
        """
        app_url = f"{self.shell_base}{SHELL_STATUS_PATH}"
        status, body, error = self._get(app_url, self._cfg.timeout_s)
        if status != 200 or error is not None:
            return self._verdict(OUTCOME_UNAVAILABLE, health,
                                 why=f"GET {app_url} answered {status} ({error})")
        app = _shell_app(body)
        if app is None:
            return self._verdict(
                OUTCOME_UNAVAILABLE, health,
                why=(f"{SHELL_STATUS_PATH} carries no app name: there is nothing to "
                     "start again after a stop, and a guessed name is how a stop "
                     "becomes permanent"))
        self._app = app
        self._steps.append(f"app read ({app})")
        self._phase = _PHASE_STOP
        return None

    def _step_stop(self, health: CameraHealth, now: float) -> dict[str, Any] | None:
        """RUNG 1, SECOND PHASE: THE STOP -- AND THE ONE PHASE THAT MAY ABANDON.

        THE CAMERA MAY HAVE COME BACK IN THE TICK SINCE THE APP NAME WAS READ.
        This is the only phase where that can be acted on: nothing has been
        issued yet, so there is no stop that a start POST has to follow. Past
        this point the walk owns the tick whatever the camera does, which is
        `consider`'s own rule and the reason it is written there.

        THE WINDOW IS 67 ms AT 15 Hz AND IT IS STILL HONOURED, because the
        bound exists so that no qualifying self-heal in the record is restarted
        and restarting a camera that came back inside the split is that same error
        at a smaller scale. NO ROW on the abandon: nothing was issued, nothing
        was decided that is not already rowed, and perception writes
        `camera_recovered` for the return itself -- a `camera_recovery` row
        here would be a second writer on one fact.
        """
        if health.state == CAMERA_OK or health.fault_since_ts is None:
            log.warning(
                "camera recovery: rung 1 ABANDONED before the stop -- the camera came "
                "back (%s) in the tick between the app read and the stop POST, so "
                "nothing was issued", health.state)
            self._clear_walk()
            return None
        # THE ACTUATION STARTS HERE: counted before the POST, so a POST that
        # lands and then raises cannot be uncounted.
        self._attempts.append(now)
        self.attempts += 1
        url = f"{self.daemon_base}{STOP_PATH}"
        status, error = self._post(url, self._cfg.timeout_s)
        log.warning("camera recovery: rung 1, POST %s -> %s%s (camera %s for %.0f s)",
                    url, status, f" ({error})" if error else "",
                    health.state, health.fault_s)
        if error is not None or status is None or status >= 400:
            #: A STOP IS ALWAYS FOLLOWED BY A START (brief 601): a stop that
            #: answered badly may still have landed, and a start of an app that
            #: still runs is refused harmlessly.
            return self._start_anyway(f"the stop POST answered {status} ({error})")
        self._steps.append("stop posted")
        self._phase = _PHASE_AWAIT_STOPPED
        self._deadline = now + STOP_CEILING_S
        self._next_poll = now + POLL_EVERY_S
        return None

    def _start_anyway(self, reason: str) -> None:
        """RUNG 1 NEVER ENDS ON ITS STOP (brief 601). Once the stop has been
        issued, a failure before the start goes to the start and not to the
        verdict, so the walk's last request is always the start."""
        self._steps.append(f"stop not confirmed: {reason}")
        self._phase = _PHASE_START
        return None

    def _fire_daemon(self, health: CameraHealth, now: float) -> dict[str, Any] | None:
        env = os.environ if self._env is None else self._env
        key = (env.get(SSH_KEY_ENV) or "").strip()
        target = (env.get(SSH_TARGET_ENV) or "").strip()
        if not key or not target:
            missing = [n for n, v in ((SSH_KEY_ENV, key), (SSH_TARGET_ENV, target)) if not v]
            self._rungs_done.add(RUNG_DAEMON_RESTART)
            return self._verdict(
                OUTCOME_UNAVAILABLE, health,
                why=(f"rung 2 is UNAVAILABLE: {' and '.join(missing)} absent, and these "
                     "names have no code default, so no argv was built"))
        self._attempts.append(now)
        self.attempts += 1
        argv = ("ssh", *SSH_OPTIONS, "-i", key, target, *DAEMON_RESTART_COMMAND)
        self._phase = _PHASE_SSH
        self._deadline = now + DAEMON_CEILING_S
        self._argv = argv
        return self._advance(health, None, now)

    def _advance(self, health: CameraHealth, result: Any,
                 now: float) -> dict[str, Any] | None:
        """One step of the walk in flight. At most one request."""
        phase = self._phase
        if phase == _PHASE_STOP:
            return self._step_stop(health, now)
        if phase == _PHASE_SSH:
            return self._step_ssh(health, now)
        if phase == _PHASE_AWAIT_DAEMON:
            return self._step_await_daemon(health, now)
        if phase == _PHASE_AWAIT_STOPPED:
            return self._step_await(health, now, stopping=True)
        if phase == _PHASE_START:
            return self._step_start(health, now)
        if phase == _PHASE_AWAIT_RUNNING:
            return self._step_await(health, now, stopping=False)
        if phase == _PHASE_AWAIT_FRAME:
            return self._step_await_frame(health, result, now)
        return None

    def _step_ssh(self, health: CameraHealth, now: float) -> dict[str, Any] | None:
        rc, text = self._run_ssh(self._argv, SSH_TIMEOUT_S)
        log.warning("camera recovery: rung 2, `%s` -> rc %s %s",
                    " ".join(DAEMON_RESTART_COMMAND), rc, text)
        self._rungs_done.add(RUNG_DAEMON_RESTART)
        if rc is None:
            #: A RESTART THAT DID NOT FINISH MAY STILL HAVE HAPPENED (brief 601):
            #: the daemon may be coming back without its app, so the walk goes
            #: on to the daemon wait, the start and the frame exactly as after a
            #: clean exit. Its row stays distinct by its first step.
            self._steps.append(f"daemon restart timed-out ({text or '<no output>'})")
        elif rc != 0:
            # A NON-ZERO EXIT AT FIRING TIME IS ITS OWN READING. Step 0's 0 was
            # `sudo -n true`; this is the first exit code of the real command.
            return self._verdict(OUTCOME_REFUSED_FIRING, health,
                                 why=(f"ssh/sudo exited {rc}: {text or '<no output>'}. Step "
                                      "0 proved non-interactive sudo for `true`, not for "
                                      f"`{' '.join(DAEMON_RESTART_COMMAND)}`"))
        else:
            self._steps.append("daemon restart issued")
        #: THE RESTART STOPPED THE APP, SO THE WALK STARTS IT (brief 601): on
        #: 11-23 the daemon came back active with no app, and a frame wait
        #: alone left the body down for hours. The deadline stays the one
        #: `_fire_daemon` set, `DAEMON_CEILING_S` from firing.
        self._app = BODY_APP
        self._phase = _PHASE_AWAIT_DAEMON
        self._next_poll = now + POLL_EVERY_S
        return None

    def _step_await_daemon(self, health: CameraHealth, now: float) -> dict[str, Any] | None:
        """RUNG 2, AFTER THE RESTART: THE DAEMON ANSWERS, THEN THE START.

        A daemon still coming up refuses the connection, so a non-answer is
        polled again until `DAEMON_CEILING_S` (from firing) passes; then the
        start could not be issued and the verdict says so. An app the daemon
        already runs is not started twice: the walk goes to the frame wait.
        """
        if self._deadline is not None and now >= self._deadline:
            return self._verdict(
                OUTCOME_NO_FRAME, health,
                why=(f"ceiling: {DAEMON_CEILING_S:.0f} s passed waiting for the daemon "
                     f"to answer after its restart, so start-app/{self._app} was never "
                     "issued"))
        if now < self._next_poll:
            return None
        self._next_poll = now + POLL_EVERY_S
        status, body, error = self._get(f"{self.daemon_base}{APP_STATUS_PATH}",
                                        self._cfg.timeout_s)
        if error is not None or status != 200:
            return None                          # still coming up
        state = _app_state(body)
        if any(s in state for s in _RUNNING_STATES):
            self._steps.append("app running")
            self._phase = _PHASE_AWAIT_FRAME
            self._deadline = now + CAMERA_CEILING_S
            return None
        if any(s in state for s in ("starting", "stopping")):
            return None                          # on its way; poll again
        self._steps.append(f"daemon answered (state {state!r})")
        self._phase = _PHASE_START
        return None

    def _step_await(self, health: CameraHealth, now: float, *,
                    stopping: bool) -> dict[str, Any] | None:
        ceiling = STOP_CEILING_S if stopping else START_CEILING_S
        if self._deadline is not None and now >= self._deadline:
            if stopping:
                return self._start_anyway(
                    f"ceiling: {ceiling:.0f} s passed waiting for the app to stop")
            return self._verdict(
                OUTCOME_NO_FRAME, health,
                why=(f"ceiling: {ceiling:.0f} s passed waiting for the app to "
                     f"{'stop' if stopping else 'run'}"))
        if now < self._next_poll:
            return None
        self._next_poll = now + POLL_EVERY_S
        url = f"{self.daemon_base}{APP_STATUS_PATH}"
        status, body, error = self._get(url, self._cfg.timeout_s)
        if error is not None or status != 200:
            # A DAEMON THAT WILL NOT ANSWER IS STATE UNKNOWN, never "not
            # running" -- the hand tool's own rule, and a 400 is state unknown.
            if stopping:
                return self._start_anyway(
                    f"GET {APP_STATUS_PATH} answered {status} ({error}); state UNKNOWN")
            return self._verdict(OUTCOME_NO_FRAME, health,
                                 why=f"GET {APP_STATUS_PATH} answered {status} ({error}); "
                                     "a daemon that will not answer is state UNKNOWN")
        state = _app_state(body)
        if any(bad in state for bad in _ERROR_STATES):
            if stopping:
                return self._start_anyway(f"the daemon reports a terminal error state ({state!r})")
            return self._verdict(OUTCOME_NO_FRAME, health,
                                 why=f"the daemon reports a terminal error state ({state!r})")
        if stopping:
            if any(s in state for s in _SHELL_STATES):
                return None                      # still on its way out
            self._steps.append(f"app stopped (state {state!r})")
            self._phase = _PHASE_START
            return None
        if any(s in state for s in _RUNNING_STATES):
            self._steps.append("app running")
            self._phase = _PHASE_AWAIT_FRAME
            self._deadline = now + CAMERA_CEILING_S
            return None
        if not state:
            return self._verdict(OUTCOME_NO_FRAME, health,
                                 why="an empty status is state UNKNOWN")
        return None

    def _step_start(self, health: CameraHealth, now: float) -> dict[str, Any] | None:
        url = f"{self.daemon_base}{START_PATH}{self._app}"
        status, error = self._post(url, self._cfg.timeout_s)
        log.warning("camera recovery: rung 1, POST %s -> %s%s", url, status,
                    f" ({error})" if error else "")
        if error is not None or status is None or status >= 400:
            return self._verdict(OUTCOME_NO_FRAME, health,
                                 why=f"the start POST answered {status} ({error})")
        self._steps.append(f"start posted ({self._app})")
        self._phase = _PHASE_AWAIT_RUNNING
        self._deadline = now + START_CEILING_S
        self._next_poll = now + POLL_EVERY_S
        return None

    def _step_await_frame(self, health: CameraHealth, result: Any,
                          now: float) -> dict[str, Any] | None:
        """THE WAIT IS FOR A FRAME, NOT FOR A STATUS CODE.

        Read off the tick's OWN fetch result, which is the production path and
        the one place a frame's identity is already parsed: `kind == FRESH` is
        a new ETag that decoded, `seq` is the hardware encoder's capture
        counter out of that ETag, and `frame_age_ms` is the Pi's own
        `X-Frame-Age-Ms`. So this is a NEW seq AND a fresh age, never an
        ETag-only test, and no second fetch and no second parser exist to
        drift from the first.
        """
        if result is not None and result.kind == FRESH:
            #: ATTRIBUTES, NOT `getattr(..., None)`. Every `result` reaching
            #: `_publish` is a `FetchResult` -- `tick.py:_count` already reads
            #: `result.kind` the same way -- and on that type `seq` and
            #: `frame_age_ms` are declared fields whose `None` means the header
            #: was not served. A `getattr` default here would turn "this object
            #: is the wrong type" into "the Pi served no sequence number".
            seq = result.seq
            age = result.frame_age_ms
            self._age_before_ms = age
            new_seq = seq is None or self._seq_before is None or seq != self._seq_before
            # AN ABSENT AGE IS ABSENT. The header was not served, so the
            # verdict rests on the new seq alone and the row says so by
            # carrying `age_ms_after: null`.
            fresh_age = age is None or age < FRAME_FRESH_MS
            if new_seq and fresh_age:
                return self._verdict(OUTCOME_FRAME_RETURNED, health,
                                     why="a fresh frame arrived",
                                     extra={"seq_after": seq, "age_ms_after": age})
        if self._deadline is not None and now >= self._deadline:
            return self._verdict(
                OUTCOME_NO_FRAME, health,
                why=f"ceiling: {CAMERA_CEILING_S:.0f} s passed waiting for a fresh frame",
                extra={"age_ms_after": self._age_before_ms})
        return None

    # -- the row ------------------------------------------------------------

    def _clear_walk(self) -> None:
        """CLEAR EVERY FIELD OF A WALK IN FLIGHT -- `_WALK_FIELDS`, one each.

        AND IT IS NOT TIDINESS. Six of the twelve are read by `_row`
        (`_started` as `elapsed_s`, `_steps`, `_app`, `_seq_before`,
        `_since_ts` as `since`, `_decided_fault_s` as `fault_s`), so a value
        left standing is published on the NEXT row -- which may be a refusal
        that started no walk at all: an `elapsed_s` measured from a walk that
        ended minutes ago, a `steps` list naming calls that decision never
        made, and the one that shipped, a `since` naming the PREVIOUS outage on
        a refusal belonging to a new episode. A figure about the wrong subject
        is worse than an absent one, and every one of these fields is honestly
        empty for a decision that did not walk.

        THE PREVIOUS VERSION OF THIS CLEARED FOUR OF THE TWELVE under a comment
        claiming it cleared them all, which is why the twelve are now a
        declared tuple above and `vars()` is censused against it in the arms.
        Called from `_verdict` (a walk that ended in a row) and from
        `_step_stop` (a walk abandoned before it issued anything).
        """
        self._phase = None
        self._rung = None
        self._deadline = None
        self._next_poll = 0.0
        self._steps = []
        self._app = None
        self._started = None
        self._seq_before = None
        self._age_before_ms = None
        self._since_ts = None
        self._decided_fault_s = None
        self._argv = ()

    def _verdict(self, outcome: str, health: CameraHealth, *, why: str,
                 extra: dict[str, Any] | None = None) -> dict[str, Any] | None:
        """End the walk and row its RESULT, never its attempt (decision 4)."""
        rung = self._rung
        #: NO `else RUNG_APP_WAY_BACK` FALLBACK ANY MORE, because it was
        #: unreachable and an unreachable fallback is a second answer nobody
        #: can check (brief 275's review, finding 5): every path into
        #: `_verdict` is inside a walk, and `_fire` sets `_rung` one statement
        #: before the walk's first request. It read as a tolerance for a
        #: verdict outside a walk while really encoding "attribute any such row
        #: to rung 1" -- the same fault as a stale field on a row, a figure
        #: about the wrong subject. A caller outside a walk is a defect and
        #: says so here.
        if rung is None:
            raise AssertionError(
                "a verdict outside a walk: `_rung` is None, so there is no rung "
                f"this {outcome!r} row belongs to")
        if outcome in (OUTCOME_FRAME_RETURNED, OUTCOME_NO_FRAME, OUTCOME_REFUSED_FIRING,
                       OUTCOME_UNAVAILABLE):
            self._rungs_done.add(rung)
        if outcome in (OUTCOME_NO_FRAME, OUTCOME_REFUSED_FIRING, OUTCOME_UNAVAILABLE):
            self._needs_person = self._failed_step(rung, outcome, why)
        elif outcome == OUTCOME_FRAME_RETURNED:
            self._needs_person = None
        row = self._row(rung, outcome, health, why=why, extra=extra)
        self._clear_walk()
        return row

    def _failed_step(self, rung: int, outcome: str, why: str) -> str:
        """WHICH STEP OF THIS WALK FAILED, for rung 3's line (briefs 601, 606).

        Read off the phase the walk ended in, so it names the step that was in
        hand: before rung 1's stop (its app name unreadable) it is the STOP;
        rung 2 before or at its ssh, or waiting for the daemon to answer after
        it, is the DAEMON RESTART; the start POST or the wait for `running` is
        the app START; the frame wait, reached only with the app confirmed
        running, is the CAMERA. A stop that was never confirmed (rung 1 goes on
        to the start anyway) rides beside whichever step ended the walk.
        """
        phase = self._phase
        after = "the daemon restart" if rung == RUNG_DAEMON_RESTART else "the stop"
        if phase == _PHASE_AWAIT_FRAME:
            step = f"the CAMERA gave no fresh frame with the app running after {after} ({why})"
        elif phase in (_PHASE_START, _PHASE_AWAIT_RUNNING):
            step = f"the app START after {after} failed ({why})"
        elif rung == RUNG_DAEMON_RESTART:
            step = ("the DAEMON RESTART could not be issued" if outcome == OUTCOME_UNAVAILABLE
                    else "the DAEMON RESTART left no daemon answering"
                    if phase == _PHASE_AWAIT_DAEMON else "the DAEMON RESTART was refused")
            step = f"{step} ({why})"
        else:
            step = f"the STOP could not be issued ({why})"
        unconfirmed = [s for s in self._steps if s.startswith("stop not confirmed")]
        if unconfirmed:
            step += f"; the STOP was not confirmed ({unconfirmed[0].partition(': ')[2]})"
        return step

    def _row(self, rung: int, outcome: str, health: CameraHealth, *, why: str,
             extra: dict[str, Any] | None = None) -> dict[str, Any] | None:
        if outcome not in OUTCOMES:
            raise AssertionError(f"{outcome!r} is not one of the closed vocabulary {OUTCOMES}")
        if (rung, outcome) in self._rowed:
            # ONCE PER DISTINCT (rung, outcome) PER EPISODE. A refusal that
            # holds for a thousand ticks is one row: `store.md` rule 2 never
            # prunes `ledger`, and this is the shape `_publish` already uses
            # for `app_restart_suppressed`.
            return None
        self._rowed.add((rung, outcome))
        at = utcnow()
        #: THE OUTAGE THE ROW IS ABOUT IS THE ONE THE WALK STARTED IN. A walk
        #: that spans a perception-visible kind change keeps its own `since`
        #: (`tick.py:_publish` keeps `_fault_started_ts` across kind changes for
        #: the same reason), and once the camera returns `fault_since_ts` is
        #: None -- which is exactly the tick the `fired-and-the-frame-returned`
        #: row is written on, so reading it there would publish a row with no
        #: outage on it.
        since = self._since_ts or health.fault_since_ts
        row: dict[str, Any] = {
            "event": CAMERA_RECOVERY,
            "rung": rung,
            "outcome": outcome,
            "since": since,
            "at": at,
            "bound_s": BOUND_S,
            "rung_after_s": RUNG_AFTER_S[rung],
            "state": health.state,
            #: THE AGE AT THE DECISION, not at the write. See
            #: `_decided_fault_s`.
            "fault_s": (None if self._decided_fault_s is None
                        else round(self._decided_fault_s, 3)),
            #: How long this rung's own walk took, or None for a refusal that
            #: never started one.
            "elapsed_s": (None if self._started is None
                          else round(self._clock() - self._started, 3)),
            "why": why,
            "steps": list(self._steps),
            "app": self._app,
            "seq_before": self._seq_before,
            "attempts_in_hour": len(self._attempts),
            "attempts_per_hour": ATTEMPTS_PER_HOUR,
            "min_attempt_gap_s": MIN_ATTEMPT_GAP_S,
            #: THE BOUND'S OWN PROVENANCE, ON THE ROW. A threshold whose
            #: derivation lives only in a results file is one the next reader
            #: cannot check from the row in front of them.
            "bound_rule": BOUND_RULE,
        }
        if outcome == OUTCOME_FRAME_RETURNED:
            # HOW LONG NO FRAME ARRIVED, by brief 274 step 3's ONE formula and
            # its owner's -- imported at call time because `tick` imports this
            # module, so a module-level import would be a cycle. `None` on an
            # absent `since` or a stamp that does not parse, never 0.0.
            from .tick import _span_s
            row["blind_for_s"] = _span_s(since, at)
        if extra:
            row.update(extra)
        self.rows += 1
        return row


__all__ = [
    "ARM_ENV",
    "ATTEMPTS_PER_HOUR",
    "BOUND_RULE",
    "BOUND_S",
    "BODY_APP",
    "BRAIN_CAMERA_HEAL_WRITER",
    "CAMERA_CEILING_S",
    "COOLDOWN_S",
    "DAEMON_CEILING_S",
    "DAEMON_RESTART_COMMAND",
    "FRAME_FRESH_MS",
    "HOUR_S",
    "INTERLOCK_LOOKBACK_S",
    "MIN_ATTEMPT_GAP_S",
    "OUTCOMES",
    "OUTCOME_COOLING_DOWN",
    "OUTCOME_FRAME_RETURNED",
    "OUTCOME_NO_FRAME",
    "OUTCOME_REFUSED_FIRING",
    "OUTCOME_REFUSED_RATE",
    "OUTCOME_REFUSED_SECOND_ACTUATOR",
    "OUTCOME_REFUSED_SECOND_ACTUATOR_BLIND",
    "OUTCOME_UNAVAILABLE",
    "POLL_EVERY_S",
    "RUNG1_AFTER_S",
    "RUNG1_BUDGET_S",
    "RUNG2_AFTER_S",
    "RUNG2_BUDGET_S",
    "RUNG3_AFTER_S",
    "RUNG_AFTER_S",
    "RUNG_APP_WAY_BACK",
    "RUNG_DAEMON_RESTART",
    "RUNG_GIVE_UP",
    "SHELL_STATUS_PATH",
    "SSH_KEY_ENV",
    "SSH_OPTIONS",
    "SSH_TARGET_ENV",
    "SSH_TIMEOUT_S",
    "START_CEILING_S",
    "START_PATH",
    "STOP_CEILING_S",
    "STOP_PATH",
    "APP_STATUS_PATH",
    "CameraRecoveryLadder",
    "recovery_arm_reason",
    "shell_base",
]
