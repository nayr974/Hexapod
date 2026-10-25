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

#: BRIEF 275 STEP 1's BOUND, AND THE RULE SENTENCE IS THE DERIVATION:
#:
#:   the bound is the MAXIMUM time-to-close over the 11 outages that closed on
#:   a genuinely fresh frame with no evidenced human intervention, so that
#:   11 of 11 self-healed outages are not restarted.
#:
#: Census of 2026-10-25 over the 47 distinct `camera_fault.$.since` all-time
#: (results 272's query, each outage's per-row truth re-derived by 274's step
#: 0). The 11 self-heal durations, `camera_recovered.$.at` minus `$.since`:
#: 29.416 30.179 30.682 36.293 36.409 40.835 46.808 48.543 48.787 49.325
#: 108.604 s. A ladder armed at `t > 108.604` restarts 0 of 11 of them; at
#: 49.325 (the second largest) or at 272's stale 60.348 it restarts 1 of 11.
#:
#: THREE THINGS THAT ARE TRUE AND UNFLATTERING, kept here because a threshold
#: whose weaknesses live only in a results file is a threshold whose next
#: reader does not know them:
#:
#: (a) THE DISTRIBUTION DOES NOT SEPARATE SELF-HEALS FROM STALLS. The
#:     self-heal band is [29.416, 108.604] s and 11 of the 36 non-self-heal
#:     outages have their time-to-first-fresh-frame (or censored row span)
#:     INSIDE that band -- 31.321, 33.460, 33.836, 36.673, 39.886, 43.955,
#:     55.382, 60.379, 96.558, 98.835, 105.875 s. So this is a PROTECTION
#:     FLOOR and not a predictor: it says which outages must not be touched,
#:     and says nothing about which of the rest a restart would have fixed.
#: (b) THE ROW THAT SETS IT IS A FRAGMENTATION ARTEFACT. The 108.604 s outage
#:     ($.since 2026-09-15T03:22:22.527Z) is a NEW perception child finding
#:     the camera already faulted 4 ms after its own `tick_started` -- brief
#:     274 step 2's defect, the second half of the 105.875 s outage that
#:     starts 113.002 s earlier. It is KEPT deliberately: the live ladder
#:     reads the child's own `$.since` (`CameraHealth.fault_since_ts`) and will
#:     see fragments exactly the same way, so a bound derived without them
#:     would be a bound measured on a quantity the code cannot read.
#: (c) THE ALTERNATIVES WERE MEASURED AND REJECTED. 49.325 s protects 10 of
#:     11; 221.606 s (the fragment pair merged: 108.604 + 113.002) protects
#:     11 of 11 and buys +113.002 s of blindness on every stall.
BOUND_S = 108.604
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
    "the bound is the MAXIMUM time-to-close over the 11 outages that closed on a "
    "genuinely fresh frame with no evidenced human intervention, so that 11 of 11 "
    "self-healed outages are not restarted"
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

#: Rung 2's worst case: the daemon's own ceiling plus the same wait for a
#: fresh frame rung 1 ends with.
RUNG2_BUDGET_S = DAEMON_CEILING_S + CAMERA_CEILING_S  # 150.0

#: THE THREE THRESHOLDS. Each rung waits for the one below it to have had its
#: whole budget, so a rung never fires while the previous one could still be
#: working: 108.604, 318.604, 468.604 s. These are the numbers the census
#: replayed the 47 outages against (rung 0: 28, rung 1: 6, rung 2: 0 under the
#: pessimistic assumption that nothing the ladder does changes the outcome,
#: rung 3: 13).
RUNG1_AFTER_S = BOUND_S
RUNG2_AFTER_S = BOUND_S + RUNG1_BUDGET_S
RUNG3_AFTER_S = BOUND_S + RUNG1_BUDGET_S + RUNG2_BUDGET_S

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
#: which is the right answer because they are one outage. The measured minimum
#: gap between any two of the 47 starts is 69.43 s and three of the measured
#: gaps fall under this floor (69.43, 76.491, 107.283 s), all of them pairs of
#: the same shape.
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

# The phases of a walk. Internal; they reach a reader as the row's `steps`.
_PHASE_STOP = "stop"
_PHASE_AWAIT_STOPPED = "await-stopped"
_PHASE_START = "start"
_PHASE_AWAIT_RUNNING = "await-running"
_PHASE_SSH = "ssh"
_PHASE_AWAIT_FRAME = "await-frame"

#: The app states that mean "still on its way" while waiting for a stop, and
#: the ones that mean running. Lowercased before the test, and matched as
#: SUBSTRINGS exactly as `tools/camera_wayback.sh`'s `case` does -- the daemon
#: answers `{"state": "running"}` and the shapes it answers with are the
#: robot's, not ours.
_SHELL_STATES = ("running", "starting", "stopping")
_RUNNING_STATES = ("running",)
_ERROR_STATES = ("error",)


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
        #: Rungs this episode has spent. A refusal that could pass later --
        #: the rate bound, the cooldown, the interlock -- does NOT spend one.
        self._rungs_done: set[int] = set()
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
        a single bounded request.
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
        if since_ts is None or health.state == CAMERA_OK:
            return None
        if not self._armed():
            return None
        rung = self._next_rung(health.fault_s)
        if rung is None:
            return None
        return self._decide(rung, health, now)

    def snapshot(self) -> dict[str, Any]:
        """What this leg has done, for a reader that has the row but not the log."""
        return {
            "armed": self._armed(),
            "rows": self.rows,
            "attempts": self.attempts,
            "attempts_in_hour": len(self._attempts),
            "attempts_per_hour": ATTEMPTS_PER_HOUR,
            "bound_s": BOUND_S,
            "phase": self._phase,
            "rung": self._rung,
        }

    # -- the gates, in the order that makes the FIRST refusal the record ----

    def _armed(self) -> bool:
        if self._arm is not None:
            return bool(self._arm)
        return recovery_arm_reason() is None

    def _next_rung(self, fault_s: float) -> int | None:
        """The LOWEST rung this episode has not spent whose threshold has passed.

        Not the highest: an outage already past rung 3's threshold when this
        process started still gets rung 1 first, because "give up" without
        having tried is not a ladder. The floor between actuations is what
        paces the climb from there.
        """
        for rung in (RUNG_APP_WAY_BACK, RUNG_DAEMON_RESTART, RUNG_GIVE_UP):
            if rung in self._rungs_done:
                continue
            return rung if fault_s > RUNG_AFTER_S[rung] else None
        return None

    def _decide(self, rung: int, health: CameraHealth, now: float) -> dict[str, Any] | None:
        """`camera_heal._decide`'s order: cooldown, floor, ceiling, interlock, act.

        The first refusal is the one recorded, which is the whole reason the
        order is fixed and written down.
        """
        self._attempts = [t for t in self._attempts if now - t < HOUR_S]
        self._decided_fault_s = health.fault_s

        if self._cooldown_until is not None and now < self._cooldown_until:
            return self._row(rung, OUTCOME_COOLING_DOWN, health,
                             why="the ladder gave up on this camera and the cooldown holds",
                             extra={"cooldown_left_s": round(self._cooldown_until - now, 3)})
        self._cooldown_until = None

        if rung == RUNG_GIVE_UP:
            # RUNG 3: GIVE UP, LOUDLY, FOR A COOLDOWN. The rate gates below
            # are about actuations and this one actuates nothing.
            self._cooldown_until = now + COOLDOWN_S
            self._rungs_done.add(rung)
            log.critical(
                "camera recovery: GIVING UP on the head camera after rungs 1 and 2. "
                "It has been faulted (%s) for %.0f s, past %.3f s, and neither the app "
                "way back nor the daemon restart brought a frame. Nothing further will "
                "be attempted for %.0f s. This needs a person.",
                health.state, health.fault_s, RUNG3_AFTER_S, COOLDOWN_S)
            return self._row(rung, OUTCOME_COOLING_DOWN, health,
                             why=("rungs 1 and 2 are spent and no fresh frame came; "
                                  f"nothing further for {COOLDOWN_S:.0f} s"),
                             extra={"cooldown_left_s": round(COOLDOWN_S, 3)})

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
                return self._row(rung, blocked, health, why=why)

        return self._fire(rung, health, now)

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
            return self._verdict(OUTCOME_NO_FRAME, health,
                                 why=f"the stop POST answered {status} ({error})")
        self._steps.append("stop posted")
        self._phase = _PHASE_AWAIT_STOPPED
        self._deadline = now + STOP_CEILING_S
        self._next_poll = now + POLL_EVERY_S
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
        if phase == _PHASE_SSH:
            return self._step_ssh(health, now)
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
        if rc != 0:
            # A NON-ZERO EXIT AT FIRING TIME IS ITS OWN READING. Step 0's 0 was
            # `sudo -n true`; this is the first exit code of the real command.
            return self._verdict(OUTCOME_REFUSED_FIRING, health,
                                 why=(f"ssh/sudo exited {rc}: {text or '<no output>'}. Step "
                                      "0 proved non-interactive sudo for `true`, not for "
                                      f"`{' '.join(DAEMON_RESTART_COMMAND)}`"))
        self._steps.append("daemon restart issued")
        self._phase = _PHASE_AWAIT_FRAME
        self._deadline = now + CAMERA_CEILING_S
        return None

    def _step_await(self, health: CameraHealth, now: float, *,
                    stopping: bool) -> dict[str, Any] | None:
        ceiling = STOP_CEILING_S if stopping else START_CEILING_S
        if self._deadline is not None and now >= self._deadline:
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
            return self._verdict(OUTCOME_NO_FRAME, health,
                                 why=f"GET {APP_STATUS_PATH} answered {status} ({error}); "
                                     "a daemon that will not answer is state UNKNOWN")
        state = _app_state(body)
        if any(bad in state for bad in _ERROR_STATES):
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

    def _verdict(self, outcome: str, health: CameraHealth, *, why: str,
                 extra: dict[str, Any] | None = None) -> dict[str, Any] | None:
        """End the walk and row its RESULT, never its attempt (decision 4)."""
        rung = self._rung if self._rung is not None else RUNG_APP_WAY_BACK
        if outcome in (OUTCOME_FRAME_RETURNED, OUTCOME_NO_FRAME, OUTCOME_REFUSED_FIRING,
                       OUTCOME_UNAVAILABLE):
            self._rungs_done.add(rung)
        row = self._row(rung, outcome, health, why=why, extra=extra)
        #: EVERY FIELD OF THE WALK IS CLEARED HERE, AND IT IS NOT TIDINESS.
        #: `_started`, `_steps`, `_app` and `_seq_before` are read by `_row`;
        #: a value left standing would be published on the NEXT row, which may
        #: be a refusal that started no walk at all -- `elapsed_s` measured
        #: from a walk that ended minutes ago, `steps` listing calls this
        #: decision never made. A figure about the wrong subject is worse than
        #: an absent one, and every one of these fields is honestly None for a
        #: decision that did not walk.
        self._phase = None
        self._deadline = None
        self._app = None
        self._started = None
        self._steps = []
        self._seq_before = None
        return row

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
