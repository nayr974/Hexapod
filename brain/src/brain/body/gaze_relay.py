"""`gaze` from perception's tmpfs document onto the `/robot` socket. Task 38 E.4.

THE HALF THAT DID NOT EXIST. `perception/src/perception/gaze.py` builds contract
4.10's three shapes where the pixels are and writes them to a tmpfs document,
and its own header says why it stops there: "Contract 4.10 puts `gaze` in
section 4, *Frames, brain to body*: the brain owns the socket and pushes;
perception is a separate process that cannot." It therefore ships with
`PERCEPTION_GAZE_PATH` UNSET -- a writer with no reader is the fault CLAUDE.md
names, so the stage builds and counts every frame and writes nothing until its
reader exists. **This module is that reader.**

WHY A FILE AND NOT THE STORE SOCKET, ON A MEASUREMENT AND NOT ON TASTE.
Results 31 Part B.3 measured a store `set` round trip at up to **25.4 ms** on
the live brain, which is why `state.room_now` was cut to a 5 s heartbeat. At
5-15 Hz that is not a transport: it is five to fifteen writes a second into the
live brain's asyncio loop, each firing the markdown view hook. The transport is
a file on tmpfs, written tmp-then-rename, which is `faces.json`'s shape for
`faces.json`'s reasons (`perception/faces_feed.py`, "WHERE THE DOCUMENT GOES")
and is the shape this module follows rather than inventing a second one:
`read_document` below is `brain/console/api.py:read_faces_feed`'s three
failures -- absent, unreadable, stale -- kept apart in the same order and
answered in the same way.

=========================================================================
THE FIVE LINES THE PRODUCER ASKED FOR, AND WHERE EACH ONE IS
=========================================================================

`perception.gaze.GazeDocument`'s docstring specifies this relay in five
numbered lines. They are implemented here as:

  1. poll at or above the emit rate, cursor on `seq`   -> `POLL_HZ`, `cursor`
  2. push every frame with `seq > cursor`, IN ORDER    -> `poll`
  3. count the gap when the oldest `seq` is past       -> `gaps`, `gap_frames`
     `cursor + 1`
  4. refuse a document older than the body's own       -> `horizon_ms`, `stale`
     tolerance
  5. validate against the v2 schema before pushing     -> `check_gaze_frame`
                                                          plus `v2.validate_out`

=========================================================================
WHY 5 IS TWO CHECKS AND NOT ONE, AND THIS IS THE FINDING OF THIS PART
=========================================================================

**`jsonschema` is a dev dependency, not a runtime one.** `pyproject.toml` puts
it in `[dependency-groups] dev`, and `brain/body/frames.py` says so in as many
words: "a brain started in debug on a machine without it logs and carries on
unchecked". So `v2.validate_out` is a **no-op on a brain that does not happen
to have it installed** -- it returns without looking at the frame. A relay whose
only gate was that call would be a check that measures nothing, at Ryan's robot,
which is the exact fault family this task exists inside.

Therefore every frame passes `check_gaze_frame` FIRST -- twenty lines of plain
Python that need no dependency and encode contract 4.10's four shapes -- and
`v2.validate_out` SECOND, when it can run at all. The two are not redundant:

  * the structural gate is what actually runs on the live brain, and
    `snapshot()["schema"]` says whether the second one is running, so a reader
    can tell "checked twice" from "checked once";
  * the schema is the frozen document and is the authority; a frame the
    structural gate accepted and the schema rejected is counted SEPARATELY
    (`refused_schema`) and logged, because that count is not a bad frame, it is
    **this file having drifted from the contract** and it must not look like
    ordinary noise.

`tests/rules/test_body_gaze_relay.py` closes the drift from the other end: the
structural gate's own field lists are asserted against the frozen schema's
`required`, `oneOf` and `$defs`, in the one place all three packages import.

=========================================================================
THE FLOOD BOUND, AND THE OVERFLOW TRAP IT IS NOT ALLOWED TO SPRING
=========================================================================

This pushes at a live robot. Two bounds, and the second one is the dangerous
one because it is not about rate at all.

**A bound on one poll.** `MAX_FRAMES_PER_POLL = 16` -- the same sixteen
`perception.gaze.DOCUMENT_FRAMES` keeps, checked here as well, because a bound
only the writer checks is a bound nobody checks (`console/api.py` makes exactly
this argument about the thumbnail's pixel size, and re-reads the JPEG's own SOF
header rather than trusting the producer's promise). With today's producer this
can never fire: the document itself holds sixteen. It fires the day something
else writes that file. Frames past the bound are dropped **oldest-first**, and
counted as `over_bound` -- the newest target is the one worth having, and a
dropped edge is exactly the `gaps` case one paragraph down.

**A bound on what a push may cost.** The hub's `broadcast` sets a client's
overflow latch on a full robot queue and calls `on_robot_overflow`, which
**aborts the active run** (`hub.py`, `engine.py:1385-1389`). A gaze feed into a
robot whose socket has stopped draining would therefore abort Ryan's reply --
5.5 frames a second into a 256-deep queue reaches that in under a minute, and
the symptom would be "the robot stops talking sometimes". `gaze` is lossy by
declaration (invariant 18; 4.10.5: "no frame, no change"), so the relay uses
`Hub.broadcast_robot`, which is `broadcast_web`'s shape for robot clients:
never `guaranteed`, never latching, never aborting, drop-and-count. **MADE
IMPOSSIBLE, NOT NAMED**: this module does not name `broadcast` at all, and
`test_the_relay_cannot_reach_the_aborting_broadcast` parses this file's AST for
the attribute and fails if it ever appears.

The sustained rate is the producer's, not the poll rate: the cursor means a
`seq` is pushed once and never again, so a document that stops changing costs
one failed comparison per poll and nothing else. The producer's ceiling is one
frame per tick plus edges at `perception.ingest_head.MAX_PULL_HZ`, which task 40
A.1 raised to 15 Hz on 2026-09-16 against the shell's own encoder (results 38
window 4). It was 8 Hz, held there by results 15 E.2 (15 fps moved the Pi's own
face inference 57.8 -> 62.8 ms) -- a measurement of an encoder that no longer
runs, on a Pi that was also running the old app's face pipeline, which the
shell does not. **So the worst case this relay can put on a robot queue is a
16-frame burst, 6.25 % of `ROBOT_QUEUE_MAX`, followed by about 15 frames a
second.**

=========================================================================
THE STALENESS HORIZON IS THE PRODUCER'S OWN NUMBER, READ OFF THE DOCUMENT
=========================================================================

The brain cannot import `perception` (a separate package on a separate venv --
CLAUDE.md, "Never `uv sync --all-extras` on a box serving the brain"; it is why
`console/api.py` duplicates `default_faces_path` in six lines rather than
importing it). So the horizon is not retyped from the producer's source: it is
read **off the document**, from the `ttl_ms` of the newest TARGET frame in it,
which is the producer's `TARGET_TTL_MS` arriving by the only channel the two
processes share.

Only a TARGET frame's `ttl_ms` is read, and that is the whole of the third
load-bearing property of contract 4.10.3: **a hold's TTL is a different
quantity with the same name** -- "a deadline on a command, not a staleness
horizon", 120 s in the example against a target's 400 ms. Taking the horizon
off a hold frame would let a document that stopped being written two minutes
ago be relayed as fresh. A document carrying no target frame falls back to
`DEFAULT_TARGET_TTL_MS`, and `MAX_HORIZON_MS` caps whatever is read at 1.5 s,
which is `faces.json`'s own `STALE_S` -- the Pi's window, and the number this
project already uses for "the oldest a document about a face may be".

=========================================================================
WHAT A READER SEES ON `/health`, WHICH IS THE POINT OF THE PART
=========================================================================

Window 1's lesson was that a failure with no surface costs a window. So the
relay is on `/health` under `body.gaze_relay` in all three of its states, and
the three read differently on purpose:

  absent (TODAY)     polls climb, `absent` climbs with them, `pushed` 0,
                     `documents` 0. Perception ships with the path unset, so
                     this is the correct and expected reading, and it is a
                     COUNT rather than a silence.
  present but stale  `documents` climbs, `stale` climbs, `pushed` stays 0,
                     `last_refusal` says "stale". Perception is writing and
                     its clock has stopped -- a wedged tick or a dead camera.
  flowing            `pushed` climbs, `cursor` climbs, `gaps` 0, `dropped` 0.

It is deliberately NOT a `state` row and not a ledger event: at 8 Hz that is
the write rate results 31 B.3 forbids, and the counters' whole purpose is to
be readable from a live process by `curl`.

=========================================================================
RECORDED AS UNTESTED UNTIL WINDOW 3
=========================================================================

Nothing here has relayed a frame to a robot. Everything below is exercised
against real producer bytes and the real body consumer on this box, with no
robot in the path (`tests/rules/test_body_gaze_relay.py`). What is untested
until window 3, and must not be reported as verified before then:

  * that the Pi's shell acts on a relayed frame at all -- the E.3 round trip;
  * the added latency of the poll period, which E.3's bias 1 names and which
    this module bounds at one `POLL_PERIOD_S` (62.5 ms) but has not measured;
  * that `over_bound`, `rewinds` and `dropped` stay at zero in a real session.
    They are counted, never observed non-zero outside a test;
  * that a real producer restart (perception restarting under a running brain)
    takes the `rewinds` branch. It is exercised with a hand-built document,
    not with a second process.
"""

from __future__ import annotations

import asyncio
import json
import logging
import math
import os
import pathlib
import re
import time
from dataclasses import asdict, dataclass
from typing import Any, ClassVar

from .. import row_keys
from ..store.read_ahead import awaited_on_own_thread, off_the_loop
from . import gaze_policy, v2
from .gaze_policy import FOLLOW_ANY, GazePolicyDriver, Policy
from .server import DEFAULT_SESSION_ID

log = logging.getLogger(__name__)

Frame = dict[str, Any]

#: The env both sides read, exactly as `PERCEPTION_FACES_PATH` is read by the
#: writer and by the console route. One name, one path, two processes.
PATH_ENV = "PERCEPTION_GAZE_PATH"
GAZE_FILENAME = "gaze.json"

#: `perception.sev.PERCEPTION_RUNTIME_SUBDIR`, transcribed because the brain
#: cannot import perception (two packages, two venvs) and held equal to it by
#: `tests/rules/test_body_gaze_relay.py`, where both packages import. It is the
#: fifth number this file copies and the test that pins the other four went red
#: the minute one of them drifted, which is the only reason copying is allowed.
PRODUCER_RUNTIME_SUBDIR = "hexapod-perception"

#: `BRAIN_GAZE_RELAY=0` builds no relay at all, and `/health.body.gaze_relay`
#: then reads `null` -- "this brain does not relay gaze" -- rather than a
#: live-looking object whose counters never move, which is the distinction
#: `body.telemetry` and `body.look_at` already make on that surface. It is an
#: OFF switch and not the arming switch: the feed is armed by the WRITER
#: (`PERCEPTION_GAZE_PATH`, which ships unset), and with no document this relay
#: costs one failed `open` per poll and counts it. The switch exists so a brain
#: can be told to stop pushing without restarting perception.
#:
#: READ BY `brain.app.Config.from_env`, not here: every env in this process is
#: read in that one place. `tests/rules/test_body_gaze_relay.py` drives
#: `Config.from_env` with THIS constant as the key, so the two spellings are
#: bound by a test rather than by a reader noticing.
ENABLED_ENV = "BRAIN_GAZE_RELAY"

#: The document's keys. Transcribed from `perception.gaze.DOCUMENT_FIELDS` and
#: asserted equal to it in the test file, where both packages import.
DOCUMENT_FIELDS = ("ts", "seq", "frames")

#: Twice `perception.ingest_head.MAX_PULL_HZ`. The producer emits at most one
#: frame per tick plus edges and its ticks are bounded by that ceiling, so
#: polling at twice it satisfies "at or above the emit rate" by construction
#: rather than by matching a number that could move. The cost of the choice is
#: one term of E.3's bias 1 -- the relay's poll period is added to the measured
#: round trip -- bounded at `POLL_PERIOD_S`.
#:
#: **This is a TRANSCRIPTION of a constant in another package, and on
#: 2026-09-16 it was the drift it exists to prevent.** Task 40 A.1 raised
#: `MAX_PULL_HZ` 8.0 -> 15.0 against the shell's encoder (results 38 window 4:
#: a 14.70 Hz jpeg sink at 1080p, zero faults) and this line stayed at 8.0.
#: `test_the_relay_polls_at_twice_the_producers_ceiling` asserts the two are
#: EQUAL and went red the same minute, which is the whole reason it asserts
#: equality rather than the weaker `POLL_HZ >= PRODUCER_MAX_PULL_HZ` that
#: would still have passed at 16 against 15 and told nobody. The brain cannot
#: import perception -- two packages, two venvs -- so the number is copied and
#: the test is the only thing holding them together.
#:
#: Raised here deliberately: `POLL_HZ` becomes 30.0 and the poll period 33 ms.
#: That is a tmpfs read of a small JSON document thirty times a second against
#: sixteen, which is cheap, and the alternative -- leaving 8.0 with `POLL_HZ`
#: 16.0 -- would satisfy "at or above" by only 1.07x against a 15 Hz producer
#: and alias the frames this relay exists to carry.
PRODUCER_MAX_PULL_HZ = 15.0
POLL_HZ = 2.0 * PRODUCER_MAX_PULL_HZ
POLL_PERIOD_S = 1.0 / POLL_HZ

#: What ONE poll may push. `perception.gaze.DOCUMENT_FRAMES` is 16 and the
#: document cannot hand over more than that, which is exactly why the bound is
#: checked here too: a bound only the writer checks is a bound nobody checks.
MAX_FRAMES_PER_POLL = 16

#: `perception.gaze.TARGET_TTL_MS`, and the only place it is retyped. Used ONLY
#: when the document carries no target frame to read it from; pinned against
#: the producer's own constant by the test file.
DEFAULT_TARGET_TTL_MS = 400

#: The ceiling on any horizon read off a document, in ms. 1.5 s is
#: `faces_feed.STALE_S` / `console.api.FACES_STALE_S` -- the Pi's own window
#: for a document about a face, "we never serve something it would itself have
#: thrown away". A producer that wrote a five-minute `ttl_ms` on a target frame
#: does not get a five-minute staleness horizon out of this relay.
MAX_HORIZON_MS = 1500

#: Contract invariant 14 / the schema's `$defs/ts` pattern, spelled here so the
#: structural gate runs with no jsonschema, and asserted character-for-character
#: against the frozen schema's own pattern by the test file rather than trusted.
TS_PATTERN = r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{3}Z$"
_TS_RE = re.compile(TS_PATTERN)

# =========================================================================
# TASK 149 ITEM 3: WHICH SILENCE THIS RELAY IS IN
# =========================================================================
#
# `absent` was ambiguous across four conditions that need four different
# responses, and the finding's table is the specification for this block:
#
#   | what is true                             | what it reported |
#   |------------------------------------------|------------------|
#   | no face is in frame (correct, harmless)  | absent           |
#   | perception is dead                       | absent           |
#   | `PERCEPTION_GAZE_PATH` is wrong          | absent           |
#   | the brain's own restart just deleted it  | absent           |
#
# And it was silent by construction: the `absent` branch logged only on the
# present->absent TRANSITION, so a feed that had published nothing for twelve
# minutes produced no line at any level. That is the fail-open-below-ERROR
# class -- a degradation whose only symptom is an absence -- expressed in a
# FILE rather than a log line, which is why a log-level census could not find
# it and why these names exist.
#
# ITEMS 1 AND 2 CHANGE WHAT THE WORDS CAN MEAN, which is the point of doing
# all three in one pass: with the document out of this unit's
# `RuntimeDirectory` the fourth row cannot be caused by this brain any more,
# and with the producer heartbeating, an absent document means the writer is
# not running and a stale one means the writer stopped.

#: The document is fresh and its newest frame commands a target or a hold.
#: NOT a silence; it is here so the vocabulary is total and so the set below
#: can be asserted exactly rather than nearly.
FEED_RELAYING = "relaying"
#: Fresh, and commanding nothing: **nobody is in frame.** The harmless one,
#: and it must read as harmless -- the brief's words - rather than as a
#: refusal. Before item 2 this condition had no distinct appearance at all.
FEED_IDLE = "idle"
#: The document is there and is not being rewritten. After item 2 the producer
#: rewrites it every `HEARTBEAT_PERIOD_MS`, so this is the writer having
#: stopped: perception dead, wedged, or its tick loop starved.
FEED_STALE = "stale"
#: Absent, and never once read since this brain started. Two causes share this
#: name and `path_source` on `/health` is what separates them: perception has
#: not written yet (it is down, or starting), or the two sides resolved
#: different paths. The second is what item 1 makes structurally hard and the
#: equality test makes loud.
FEED_UNARMED = "unarmed"
#: Absent, and it WAS being read. Something deleted it under a running brain.
#: This is the row the `RuntimeDirectory` deletion would have written, and
#: after item 1 this brain's own stop can no longer cause it.
FEED_VANISHED = "vanished"
#: Unreadable or malformed. Not a silence -- both already log at WARNING or
#: ERROR -- and named so that every poll outcome has exactly one condition
#: and `entries` below is a true denominator.
FEED_FAULTED = "faulted"
#: BRIEF 393: the producer STOPPED ON PURPOSE and said so -- its last document
#: carries `"stopped": true` (`perception.gaze.GazeDocument.stop`, written as
#: perception closes on SIGTERM). Not `stale`, whatever its age: `stale` is
#: "the writer stopped" said by a clock, and this is the writer saying it.
#: `tools/restart_ordered.py` stops perception about 0.4 s before it restarts
#: the brain, and the outgoing child's relay polled in that gap and wrote
#: "gaze relay: stale (449 ms old against a 400 ms horizon)" at 18:11:56.926Z
#: on 2026-11-07 for a stop that was planned. A crashed or killed perception
#: writes no such document and still reads `stale`.
FEED_STOPPED = "stopped"
#: BRIEF 393: the envelope key the producer sets on its last document.
#: `perception/src/perception/gaze.py` spells it `DOCUMENT_STOPPED` too, and
#: `tests/rules/test_393_a_planned_stop_writes_no_stale_line.py` holds the two
#: equal (perception keeps no import of the brain package).
DOCUMENT_STOPPED = "stopped"

#: THE VOCABULARY, AS A SET, SO IT CAN BE ASSERTED EXACTLY IN BOTH
#: DIRECTIONS. `tools/pytest_clock_shift.py:189-190`'s shape, which is the
#: strongest pin in this repo: it computes `unexpected = seen - DECLARED` AND
#: `missing = DECLARED - seen`, so a name this relay can emit and has not
#: declared goes red, and **so does a name declared here that no path can
#: reach any more.** A vocabulary that can only be added to is a vocabulary
#: with dead words in it, and a dead word on `/health` is read as a live one.
FEED_CONDITIONS: frozenset[str] = frozenset({
    FEED_RELAYING, FEED_IDLE, FEED_STALE, FEED_UNARMED, FEED_VANISHED,
    FEED_FAULTED, FEED_STOPPED,
})

#: The four the finding's table names: the conditions whose ONLY symptom is
#: that nothing is happening. `FEED_FAULTED` is excluded because it is loud
#: and `FEED_RELAYING` because it is not a silence.
FEED_SILENCES: frozenset[str] = frozenset({
    FEED_IDLE, FEED_STALE, FEED_UNARMED, FEED_VANISHED,
})

#: Which ones are FINE. `idle` is the harmless case and reads as such on
#: `/health` under its own key, rather than a reader having to know that one
#: of six words is the good one.
FEED_HARMLESS: frozenset[str] = frozenset({FEED_RELAYING, FEED_IDLE})

#: One sentence each, ON THE SURFACE and not only in this file, because the
#: reader of `/health` is a person at 3 a.m. and `"condition": "unarmed"` on
#: its own is a word to go and grep for.
FEED_WHY: dict[str, str] = {
    FEED_RELAYING: "a target or hold is being relayed to the body",
    FEED_IDLE: "the feed is alive and nobody is in frame -- the harmless case",
    FEED_STALE: "the document is not being rewritten: perception stopped",
    FEED_UNARMED: "no document has ever been read here: perception has not "
                  "written, or the two sides resolved different paths",
    FEED_VANISHED: "the document was being read and has been deleted",
    FEED_FAULTED: "the document is there and will not parse",
    FEED_STOPPED: "perception stopped its feed on purpose and said so",
}

#: What a transition is logged AT. `idle` and `relaying` are INFO because they
#: are the feed working; the other four are WARNING because each is a reason
#: the head is not following anybody. Asserted to cover `FEED_CONDITIONS`
#: exactly, so a new condition cannot arrive without a level.
FEED_LEVELS: dict[str, int] = {
    FEED_RELAYING: logging.INFO,
    FEED_IDLE: logging.INFO,
    FEED_STALE: logging.WARNING,
    FEED_UNARMED: logging.WARNING,
    FEED_VANISHED: logging.WARNING,
    FEED_FAULTED: logging.WARNING,
    #: BRIEF 393: a planned stop is the feed working as designed, so INFO.
    FEED_STOPPED: logging.INFO,
}

#: HOW LONG A CONDITION MUST HOLD BEFORE IT IS REPORTED, and it is the reason
#: one row per transition is affordable at a 30 Hz poll. `MAX_HORIZON_MS` is
#: the longest window any reading here is judged against, so a condition that
#: does not outlive its own judging window is not a condition, it is a flap.
#: Without this, a document flapping fresh/stale would write 30 rows a second
#: -- `presence.py`'s unthrottled camera fault, whose own note is that it
#: "grew stderr.log to 624 MB". With it the worst case is one row per 1.5 s
#: and the flaps themselves are COUNTED (`flaps`) rather than logged, which is
#: the readable form of the same fact.
#:
#: The FIRST reading is reported immediately and not after a dwell: a brain
#: whose `/health` says `null` for the first 1.5 s has an instrument that is
#: blind exactly when somebody is looking at it after a restart.
CONDITION_DWELL_S = MAX_HORIZON_MS / 1000.0

#: BRIEF 390: HOW LONG A RELAY THAT HAS NOT YET READ A FRESH DOCUMENT KEEPS
#: ITS SILENCES TO ITSELF. At every boot since 383 the first poll read the
#: OUTGOING perception's last document -- about a second old, because
#: `tools/restart_ordered.py` restarted perception only after the new brain's
#: socket answered -- and wrote `gaze feed: stale` and `gaze relay: stale` at
#: WARNING for a producer that was about to be replaced on purpose. A relay
#: that has never had a frame has nothing to call stale yet: until its first
#: fresh document (`idle` or `relaying`) or until this has lapsed, a silence
#: is OBSERVED (`feed.observed`, `feed.boot.held`) and not REPORTED. 30 s is
#: about four times the measured gap from the relay's first poll to the new
#: producer's first document (2026-11-07 12:40:25.561Z -> 12:40:32.283Z,
#: 6.7 s), so a perception that has not written by then is a fault and is
#: reported inside the boot's first minute. 0 restores the pre-390 rule (the
#: first reading reported at once); every caller but `brain/app.py` gets 0.
GAZE_BOOT_QUIET_S = 30.0

#: THE COUNTER-PAIR WINDOW (item 3's second half). Ten seconds is about 55
#: target frames at the producer's measured 5.531 Hz -- pinned to that
#: measurement by `test_the_reach_window_holds_a_real_denominator`, which
#: multiplies the two -- so a zero in a closed window is a zero and not an
#: empty window. **This is the whole lesson of the finding's section 0.1:**
#: `policy: follow` with `passed` frozen at 22 and `dropped` climbing to 8,429
#: was what "working" looked like from outside for days, because the policy's
#: name was published and the pair was not.
REACH_WINDOW_S = 10.0

#: TASK 168 ITEM 2: the `ledger.source` and the `writer` a `body.gaze_drop` row
#: wears, named here rather than at the call site so the writer and the test
#: that finds the row by census share them as one constant.
#:
#: `gateway` for `row_keys.BODY_POSE_EVENT`'s reason, restated because it is the
#: kind of thing that gets guessed: `ledger.source` is CHECK-constrained and a
#: new value is a rebuild of the table and its FTS index, `gateway` is already
#: "this side of the process talking about itself", and
#: `context/recall.py:LEDGER_SOURCES` excludes it so none of it is ever put in
#: front of the model as a memory. The `body.` event prefix is the key a later
#: migration would relabel on.
LEDGER_SOURCE = "gateway"
#: BRIEF 573: the name of the relay's own worker thread
#: (`read_ahead.own_thread`), on which every document read is made.
READER_THREAD = "gaze-relay"
WRITER = "brain.body.gaze_relay"

#: What the pair ADDS UP TO, in words, so that the reading is on the surface
#: and not in a reader's head. Five values, and the same two-sided assertion
#: as the conditions: every one of them is reached by a test and none of them
#: is unreachable.
REACH_REACHING = "reaching"
#: BRIEF 469 (4): a NAMED `Follow` is in force and its frames -- perception's
#: face frames, moves and held re-sends alike, or the policy's own hold on his
#: bearing -- were delivered inside the horizon. Before this a head following
#: him under the hold or between face deliveries read `withheld`, "the head
#: will not follow anybody", while it followed.
REACH_FOLLOWING = "following"
REACH_WITHHELD = "withheld"
REACH_IDLE = "idle"
REACH_NO_CLIENT = "no_client"
REACH_NO_FEED = "no_feed"

REACH_WHY: dict[str, str] = {
    REACH_REACHING: "the knob is on AND frames are reaching the body",
    REACH_FOLLOWING: "a named Follow is in force AND its frames are reaching "
                     "the body: the head is following",
    REACH_WITHHELD: "frames are arriving and the POLICY is dropping them: "
                    "the head will not follow anybody",
    REACH_IDLE: "nobody is in frame, so there is nothing to reach the body",
    REACH_NO_CLIENT: "frames are being pushed and no robot is connected",
    REACH_NO_FEED: "there is no usable document -- see feed.condition",
}
REACH_VERDICTS: frozenset[str] = frozenset(REACH_WHY)

#: The one frame type this relay will put on a robot socket. It is a whitelist
#: of one, and it is a boundary and not a formality: anything that can write
#: the tmpfs document could otherwise push `session_reset`, `sfx` or `emotion`
#: at the robot through a pipe built for gaze.
RELAYED_TYPE = "gaze"


# =========================================================================
# TASK 146 ITEMS 1 AND 2: THE CONVERSATION HOLD
# =========================================================================
#
# RYAN, 2026-10-06 03:3xZ, verbatim: "regardless of any bug in the intended
# logic my original direction was that the robot should track me and do nothing
# else whenever there is active conversation, only after periods of idle should
# it start looking around" -- and, immediately after, "I would soften that
# language from being a hard rule but it's the expected behavior essentially".
#
# **SO IT IS NOT A HARD GATE.** It is task 142's attention pressure enforced on
# the writers that ignore it, with one brief glance left as the exception
# (`HOLD_GLANCE_BUDGET`).
#
# WHY THE BOUND IS HERE AND NOT IN THE THREE ASKERS, which is 145's shape
# deliberately: 145's spine is "rate limits that live only in the asker are the
# fault the gesture bursts and today's thrash share". `set_policy` is the single
# entry for every brain-side policy writer -- the orient reflex
# (`orient.py:112`), the answerer's glance (`bid.py:492`) and the moment
# (`moment.py:798`) -- so a conversation check written into `orient.py` and
# again into `bid.py` is two callers to get right and a third one next month.
# One hold at `set_policy` is one.
#
# WHY `body/` HOLDS IT AND `social/` SETS IT: `body/` must not import
# `social/` (`moment.py`'s `_raise_focus` docstring records the cycle, and
# `social/` already imports `body/` the other way at `bid.py:488`). So the
# social layer pushes the DECISION down -- who, and until when -- and nothing
# of the focus bands, the scene or the conversation vocabulary appears here.
#
# WHAT IT CANNOT DO, said plainly: the emotion specs' head pulls are applied on
# the Pi, below the brain, and do not pass through `set_policy` at all. That is
# brief 146 item 3 and it is NOT in this slice; the policy row goes on reading
# `follow id:Ryan` while an animation has the head somewhere else.

#: THE CLOSED VOCABULARY, BY POLICY KIND, and the three sets are asserted EQUAL
#: to `{p.kind}` over `gaze_policy.Policy` by the test file, so a SIXTH policy
#: goes red here rather than silently defaulting to one behaviour or the other.
#: That is `FOCUS_RAISED_REASONS`'s arrangement, for its reason.
#:
#: `follow` and `away` KEEP THE HOLD because they are the moment's own two
#: renderings of the openness table (`moment.render`), and that table's order is
#: the design's: `withdrawn` outranks `engaged` on purpose ("a person's focus
#: must not cancel it"), so a hold that refused the moment's own `Away` would
#: overrule design 3.3 from underneath.
HOLD_KEEPS = frozenset({"follow", "away"})
#: `glance` is the EXCEPTION Ryan softened the rule to allow -- one per episode.
HOLD_BUDGETED = frozenset({"glance"})
#: `explore` is the room-watching policy and `orient` is the sound reflex. Both
#: take the head off the person by definition, and neither can see a
#: conversation: `_explore_step` draws its next goal on its own cadence
#: (`gaze_policy.py:753`) and `OrientReflex.feed` refuses a bearing near a
#: tracked FACE but has no idea a reply is going out (`orient.py:98-102`).
HOLD_REFUSES = frozenset({"explore", "orient"})

#: **THE EXCEPTION BUDGET: at most one brief glance away per conversation
#: episode** (brief 146 item 2). The amount is the owner's and the reason is in
#: `docs/results/146-conversation-holds-the-head.md`: the census of the staring
#: window measured five `follow -> glance -> follow` round trips at 1.05 s in
#: fifteen minutes, so the live rendering was already about one per three
#: minutes; the budget's job is to keep it there when the openings are denser,
#: and one per episode is at or under that rate for any episode shorter than the
#: 814 s the hold itself lasts. Raising it is this one integer.
HOLD_GLANCE_BUDGET = 1

#: The subject a glance with no person key spends the budget under. 142 Part 4's
#: keying ("by SUBJECT, which is the person when there is one and the faculty's
#: origin when there is not"), and the reason is 142 Part 4's reason: the guards
#: used to be `isinstance(who, str)`, so fourteen untargeted curiosities in one
#: tick were fourteen acts. An untargeted glance moves the head exactly as far
#: as a targeted one, so it spends the same budget.
HOLD_UNTARGETED = "untargeted"

#: Every reason `ConversationHold.refuse` can return, mapped to the counter it
#: increments. A LOOKUP AND NOT A SPELLING: `glance_budget` does not spell
#: `hold_refused_glance`, and a `setattr` built from the reason's own text would
#: have counted the total and lost the split in silence. The test asserts this
#: map's keys EQUAL the set of reasons `refuse` returns across every policy kind
#: and both hold states, so a sixth reason cannot arrive uncounted.
HOLD_REFUSAL_COUNTERS: dict[str, str] = {
    "explore": "hold_refused_explore",
    "orient": "hold_refused_orient",
    "glance_budget": "hold_refused_glance",
    "unknown_kind": "hold_refused_unknown_kind",
}


# =========================================================================
# BRIEF 473: THE ADDRESSING CLAIM
# =========================================================================
#
# Decision 182 (Ryan, 2026-11-13: "when the robot talks unprompted, it doesn't
# make an effort to look at me. It should always attempt to look in the
# direction the person it is addressing was last seen if speaking up"). A line
# the robot speaks up with first turns the head to the person it addresses and
# holds it there through the line. It comes through THIS relay, the one
# arbiter of the head, as a CLAIM with its reason -- never a second route to
# the neck -- and while the claim stands `set_policy` refuses the writers that
# would take the head back: the room policy (`explore`, `away`) and every
# glance (a look at a thing, an answer's glance). What still wins is a new
# voice onset (`orient`, the sound reflex) and the listener's own track
# (`follow` of him, or of anyone, which passes his face).

#: The reasons a claim may carry. A closed set of one, asserted by its test.
CLAIM_ADDRESSING = "addressing"
CLAIM_REASONS = frozenset({CLAIM_ADDRESSING})
#: The policy kinds a claim lets through, beside a `follow` of its own person.
CLAIM_YIELDS = frozenset({"orient"})


#: **BRIEF 493 (3): THE CLAIM FADES; IT HAS NO TIMER** (decisions 83, 187).
#: 473 spent the claim at a flat 180 s. It is now released by what ends it --
#: the line's speech end (`Answerer.note_speech_end`), his answer
#: (`Answerer.note_answered`, his turn), his leaving (a `person.leave` naming
#: him since the claim, read through the driver's `room_hold`) -- and
#: otherwise it is a PRESSURE against the next claimant:
#: `CLAIM_WEIGHT x 0.5 ** (age / half_life)`, the 477 shape
#: (`Gate._said_pressure`), with 473's 180 s as the half-life. A claimant
#: whose want is at least the pressure takes the head and the claim ends
#: (counted `claim_expired`); a weaker one is refused (`claim_refused`).
CLAIM_WEIGHT = 1.0
#: WORKING VALUES: what each claimant bids for the head, against the weight.
#: A glance at a thing or another person's follow takes it after one
#: half-life; the room's own policies (nothing in particular to look at) and a
#: look-aside after two. `set_policy(..., want=)` lets a caller with a
#: strength of its own bid it instead.
CLAIMANT_WANTS = {"explore": 0.25, "away": 0.25, "glance": 0.5, "follow": 0.5}
CLAIMANT_WANT_DEFAULT = 0.5
ASIDE_WANT = 0.25


def claimant_want(policy: Any) -> float:
    """BRIEF 493 (3): what `policy` bids against a claim, by its kind."""
    return CLAIMANT_WANTS.get(str(getattr(policy, "kind", "") or ""),
                              CLAIMANT_WANT_DEFAULT)


@dataclass
class GazeClaim:
    """The head claimed for one person, for one reason, until what ends it
    ends it -- or a claimant out-bids what is left of it (brief 493)."""

    who: str
    reason: str
    #: The relay-clock reading the claim was made at; its pressure ages from it.
    at: float
    #: The pressure's half-life, s (473's 180 s, the speaking row's ceiling).
    half_life: float
    #: The `Orient` the claim put in force for a last-seen bearing, or None.
    orient: Any = None
    weight: float = CLAIM_WEIGHT
    #: When the room was last asked whether he left (throttled).
    room_read_at: float | None = None

    def pressure(self, at: float) -> float:
        """`weight x 0.5 ** (age / half_life)`; the whole weight at its making."""
        age = float(at) - self.at
        if age <= 0.0:
            return float(self.weight)
        if self.half_life <= 0.0:
            return 0.0
        return float(self.weight) * 0.5 ** (age / self.half_life)

    def fades_below(self, want: float) -> float:
        """The instant the pressure falls to `want` (the claim's own instant
        for a want at or above the weight; never, for a want of nothing)."""
        if want >= self.weight or self.half_life <= 0.0:
            return self.at
        if want <= 0.0:
            return math.inf
        return self.at + self.half_life * math.log2(self.weight / want)

    def in_force(self, at: float) -> bool:
        """Held, with pressure left against the weakest claimant (an aside)."""
        return self.pressure(at) > ASIDE_WANT


@dataclass
class ConversationHold:
    """What the social layer pushed down, and what this episode has spent.

    Set by `GazeRelay.hold_head(who=..., until=...)` once per `MomentTask` tick
    and read by `GazeRelay.set_policy`. The relay NEVER computes `until` --
    `social.moment.hold_window_s` derives it from the focus bands, so the idle
    period is one derivation in one place and no number is typed twice.

    **THE EXPIRY IS WHY THERE IS NO TTL TO GUESS.** `MomentTask` is hook-driven
    (`moment.py:1109`, fired only when `social.scene` CHANGES), so there is no
    tick period to size a TTL against, and a hold with no expiry at all is the
    stuck state brief 146 names as the price of its option (A). The expiry is
    the moment at which the held person's `F` would decay out of the trailing
    band on its own -- the instant `render` stops returning `Follow` for them --
    so a ticker that dies releases the head at exactly the right second instead
    of holding it for ever or dropping it early.
    """

    #: The person the conversation is with, or None for "no hold". Never put on
    #: `/health` or in a row: `describe()`'s own line is that a row carries a
    #: policy's kind and target and no bearing, and this is held only to tell
    #: one episode from the next.
    who: str | None = None
    #: The clock reading past which this hold is spent. `None` with a `who` set
    #: cannot happen: `hold_head` requires both.
    until: float | None = None
    #: Episodes this relay has opened. A new one begins when the hold arms from
    #: released, and when it arms on a DIFFERENT person -- a conversation with
    #: somebody else is a different episode, so it gets its own glance.
    episodes: int = 0
    #: Glances spent in THIS episode, and the subject that spent the last one.
    glances: int = 0
    last_subject: str | None = None

    def in_force(self, at: float) -> bool:
        return (self.who is not None and self.until is not None
                and at < self.until)

    def arm(self, who: str, until: float, at: float) -> bool:
        """Set or refresh. True when a NEW episode began."""
        fresh = not self.in_force(at) or who != self.who
        if fresh:
            self.episodes += 1
            self.glances = 0
            self.last_subject = None
        self.who = who
        self.until = float(until)
        return fresh

    def release(self) -> None:
        self.who = None
        self.until = None

    def refuse(self, policy: Policy, at: float, *,
               flag_open: bool = False) -> str | None:
        """The reason this policy may not take the head, or None to proceed.

        Pure: the budget is spent by `spend()` AFTER the policy has actually
        changed, never here. A predicate that spends is a predicate that lies
        the second time it is asked, and `GazePolicyDriver.set` can answer False
        ("already in force") on a policy that moved nothing.
        """
        if not (self.in_force(at) or flag_open):
            return None
        kind = str(getattr(policy, "kind", "") or "")
        if kind in HOLD_KEEPS:
            return None
        if kind in HOLD_BUDGETED:
            if self.glances >= HOLD_GLANCE_BUDGET:
                return "glance_budget"
            return None
        if kind in HOLD_REFUSES:
            return kind
        #: A kind this vocabulary does not know. REFUSED, not passed: the hold
        #: exists to stop writers nobody enumerated, and the test that asserts
        #: the three sets cover `Policy` is what makes this arm unreachable
        #: today rather than a silent default.
        return "unknown_kind"

    def spend(self, policy: Policy, at: float, *, flag_open: bool = False) -> None:
        """Charge a glance that really took the head to this episode's budget."""
        if not (self.in_force(at) or flag_open):
            return
        if str(getattr(policy, "kind", "") or "") not in HOLD_BUDGETED:
            return
        self.glances += 1
        who = getattr(policy, "who", None)
        self.last_subject = who if isinstance(who, str) and who else HOLD_UNTARGETED

    def snapshot(self, at: float) -> dict[str, Any]:
        """`/health`'s `body.gaze_relay.hold`. **NO PERSON KEY** -- see `who`."""
        return {
            "in_force": self.in_force(at),
            "episodes": self.episodes,
            "glances": self.glances,
            "budget": HOLD_GLANCE_BUDGET,
            "left_s": (None if self.until is None
                       else round(max(0.0, self.until - at), 3)),
            "subject_untargeted": self.last_subject == HOLD_UNTARGETED,
        }


# =========================================================================
# BRIEF 651: THE CLOSER LOOK HOLDS THE HEAD ON A THING UNTIL THE FRAME
# =========================================================================
#
# Decision 252 (Ryan, 2026-11-26: "The robot tries to look at objects, and
# then use its camera, but by the time the camera activates the head usually
# turns back to the person it's tracking ... should hold the gaze until the
# camera picture is taken"). `camera(target=...)` -- or a bare `camera` after
# a `[LOOK:]` of the same reply -- turns the head here and holds it here for
# the whole act: contract 4.10.3's `gaze.hold` goes to the body (it outranks
# the body's tracker and every attention target, `GazeConsumer`'s branch 1),
# and while it stands this relay pushes NO other gaze frame (perception's
# faces and holds, the policy's explore and orient targets) and `set_policy`
# refuses every writer. One hold, armed and released here, one
# `body.gaze_hold` row per edge with `reason: look`.
#
# IT HAS NO TIMER (decisions 83, 187). It ends on the frame, on the camera
# failing, or on his voice (`brain/tools/camera.py`, which owns the act). The
# hold frame's `ttl_ms` is the camera call's own deadline, the backstop
# invariant 17 requires of every hold on the wire for a brain that died
# mid-act; a living brain releases it on its event long before.

#: `GAZE_HOLD_ENDED` values on a look's release row.
LOOK_ENDED_FRAME = "frame"
LOOK_ENDED_FAILED = "failed"
LOOK_ENDED_VOICE = "voice"
LOOK_ENDED_CANCELLED = "cancelled"
LOOK_ENDS = frozenset({LOOK_ENDED_FRAME, LOOK_ENDED_FAILED, LOOK_ENDED_VOICE,
                       LOOK_ENDED_CANCELLED})


@dataclass
class LookHold:
    """The closer look in force: what it is held on, and since when."""

    label: str
    kind: str
    yaw_deg: float
    pitch_deg: float
    #: The relay-clock reading it was armed at.
    at: float

    def snapshot(self, at: float) -> dict[str, Any]:
        """`/health`'s `body.gaze_relay.look_hold`. No angle: see SNAPSHOT_KEYS."""
        return {"label": self.label, "kind": self.kind,
                "held_s": round(max(0.0, float(at) - self.at), 3)}



def default_gaze_path() -> pathlib.Path:
    """`$XDG_RUNTIME_DIR/hexapod-perception/gaze.json`, else the state dir.

    **TASK 149 ITEM 1. IT USED TO BE `.../hexapod/gaze.json` AND THAT
    DIRECTORY IS THIS UNIT'S OWN `RuntimeDirectory`.** `deploy/brain.service`
    line 234 declares `RuntimeDirectory=hexapod` and says nothing about
    `RuntimeDirectoryPreserve`, which takes systemd's default of `no` --
    `systemctl --user show brain.service` confirms both on the running unit --
    so **this brain's every stop deleted the gaze document.** `faces.json`
    survives that because its writer is periodic and an absent one truthfully
    means "perception has not published yet"; the gaze document met neither
    condition, because its writer was edge-driven and wrote only on a `send()`.
    With nobody in frame at the moment of a restart there was no document again
    until the next person walked in, this relay ran a synthetic `explore` sweep
    in the meantime, and nothing anywhere logged above DEBUG. Measured
    2026-10-09: restart at 15:37:50Z, still absent twelve minutes later.

    So the document is in PERCEPTION's directory now, and the two branches are
    still the two every other Hexapod document computes
    (`perception.faces_feed.default_faces_path`, `console.api`), duplicated for
    the stated reason: `brain.service` runs the brain's venv and `perception`
    is not in it.

    **BOTH SIDES NOW HAVE THIS DEFAULT AND THAT IS THE OTHER HALF OF THE
    ITEM.** The producer used to refuse a default -- "a writer with no reader
    is the fault" -- which was true until task 38 Part E landed this relay.
    With a default on one side only, the writer went where the env said and the
    reader went where its code said, and nothing compared them: a mismatch is
    the same outage as the deletion in a new costume, silent for the same
    reason. `perception.gaze.default_gaze_path` computes this same path by the
    same rule and `test_the_producer_and_the_consumer_resolve_the_same_path`
    asserts the two RESOLVED paths are EQUAL, which is a thing two separately
    plausible halves cannot pass.
    """
    runtime = os.environ.get("XDG_RUNTIME_DIR")
    if runtime:
        return pathlib.Path(runtime) / PRODUCER_RUNTIME_SUBDIR / GAZE_FILENAME
    return pathlib.Path("~/.local/state/hexapod/" + GAZE_FILENAME).expanduser()


def gaze_path_from_env(env: Any = None) -> pathlib.Path:
    e = os.environ if env is None else env
    return pathlib.Path(e.get(PATH_ENV) or default_gaze_path())


def commanding(frame: Any) -> bool:
    """True when this frame leaves the body with something to point at.

    A TARGET or a HOLD commands; a release (`target: null`), a hold release
    (`hold: null`) and anything unrecognised do not. It is read off the NEWEST
    frame in a fresh document to tell `relaying` from `idle`, which is the
    only place in this file that asks "is somebody in frame" of a document
    rather than of a counter -- and it asks the DOCUMENT rather than inferring
    it from this relay's own push history, because a synthetic explore target
    this relay made itself must never read as a face.
    """
    if not isinstance(frame, dict):
        return False
    return isinstance(frame.get("target"), dict) or isinstance(frame.get("hold"), dict)


class FeedCondition:
    """Which silence the feed is in, settled, counted, and one row per change.

    TASK 149 ITEM 3. `observe` is called once per poll with the condition this
    poll saw; it returns True exactly when the REPORTED condition changed and a
    row is owed. The dwell (`CONDITION_DWELL_S`) is what makes one row per
    transition affordable at 30 Hz, and `flaps` is where a candidate that did
    not outlive it goes -- a number, which is the readable form of the thing a
    log line would otherwise say thirty times a second.

    Nothing here is reset, and `entries` carries EVERY declared condition with
    a zero, not only the ones that have happened: a key that appears when a
    thing first happens cannot be read as a denominator, and the question a
    reader has is "how many times has it been stale", to which a missing key
    and a zero are different answers.
    """

    def __init__(self, *, dwell_s: float = CONDITION_DWELL_S,
                 boot_quiet_s: float = 0.0) -> None:
        self.dwell_s = float(dwell_s)
        #: BRIEF 390: the boot quiet (`GAZE_BOOT_QUIET_S`). `boot_since` is the
        #: first poll's instant, `boot_ended_by` is `frame` (a fresh document
        #: was read) or `timeout` once it is over, and `boot_held` counts the
        #: polls whose silence was observed and not reported meanwhile.
        self.boot_quiet_s = max(0.0, float(boot_quiet_s))
        self.boot_since: float | None = None
        self.boot_ended_by: str | None = None if self.boot_quiet_s > 0 else "off"
        self.boot_held = 0
        #: BRIEF 393: the relay's `last_error` the quiet's end cleared, if any.
        self.boot_cleared_error: str | None = None
        self.condition: str | None = None
        self.detail: str = ""
        self.since: float | None = None
        self.transitions = 0
        self.flaps = 0
        self.entries: dict[str, int] = {name: 0 for name in sorted(FEED_CONDITIONS)}
        self._candidate: str | None = None
        self._candidate_since: float | None = None
        #: THE LAST INSTANTANEOUS READING, published beside the settled one so
        #: the dwell's lag is NAMED rather than hidden. `condition` is what has
        #: held for `dwell_s` and is what rows and verdicts are built on;
        #: `observed` is what the last poll actually saw. When they differ, the
        #: feed is mid-change or flapping, and `flaps` says which.
        self.observed: str | None = None

    @property
    def settling(self) -> bool:
        """True exactly while the live reading and the settled one differ.

        The dwell's lag, as a field rather than as something a reader has to
        know about. `False` with `observed` None means nothing has been
        observed at all, which is why it is written as a comparison and not as
        `observed != condition` alone.
        """
        return self.observed is not None and self.observed != self.condition

    def booting(self, condition: str, detail: str, at: float) -> bool:
        """BRIEF 390: True while this reading is HELD by the boot quiet.

        A harmless reading (the feed is alive) ends the quiet at once and is
        reported as ever; so does the quiet's own timeout. Until either, a
        silence is the instantaneous `observed` reading and nothing else: no
        settled condition, no transition, no row, no line.
        """
        if self.boot_ended_by is not None:
            return False
        if self.boot_since is None:
            self.boot_since = at
        if condition in FEED_HARMLESS:
            self.boot_ended_by = "frame"
            return False
        if at - self.boot_since >= self.boot_quiet_s:
            self.boot_ended_by = "timeout"
            return False
        self.observed = condition
        self.detail = detail
        self.boot_held += 1
        return True

    def boot_snapshot(self, at: float) -> dict[str, Any]:
        left = (None if self.boot_ended_by is not None or self.boot_since is None
                else round(max(0.0, self.boot_since + self.boot_quiet_s - at), 3))
        return {"quiet_s": round(self.boot_quiet_s, 3), "held": self.boot_held,
                "ended_by": self.boot_ended_by, "left_s": left,
                "cleared_error": self.boot_cleared_error}

    def observe(self, condition: str, detail: str, at: float) -> bool:
        """True when a row is owed. See the class docstring for the dwell."""
        if self.booting(condition, detail, at):
            return False
        self.observed = condition
        if condition == self.condition:
            if self._candidate is not None:
                # It tried to change and came back inside the dwell. THIS is
                # the flap, and counting it here rather than logging it is the
                # whole reason the row rate is bounded.
                self.flaps += 1
                self._candidate = None
            self.detail = detail
            return False
        if self.condition is None:
            return self._enter(condition, detail, at)
        if self._candidate != condition:
            if self._candidate is not None:
                self.flaps += 1
            self._candidate = condition
            self._candidate_since = at
            return False
        if at - float(self._candidate_since or at) < self.dwell_s:
            return False
        return self._enter(condition, detail, at)

    def _enter(self, condition: str, detail: str, at: float) -> bool:
        self.condition = condition
        self.detail = detail
        self.since = at
        self.transitions += 1
        self.entries[condition] = self.entries.get(condition, 0) + 1
        self._candidate = None
        self._candidate_since = None
        return True

    def snapshot(self, at: float) -> dict[str, Any]:
        return {
            "condition": self.condition,
            "observed": self.observed,
            "settling": self.settling,
            #: The sentence, on the surface. `null` until the first poll, which
            #: is honest: a brain that has not polled yet is not in any
            #: condition and must not claim one.
            "why": FEED_WHY.get(self.condition or "", None),
            "harmless": (None if self.condition is None
                         else self.condition in FEED_HARMLESS),
            "detail": self.detail or None,
            "for_s": (None if self.since is None
                      else round(max(0.0, at - self.since), 3)),
            "transitions": self.transitions,
            "flaps": self.flaps,
            "dwell_s": round(self.dwell_s, 3),
            "entries": dict(self.entries),
            #: BRIEF 390: the boot quiet, so `condition: null` with polls
            #: behind it reads as "held until the first frame", not as blind.
            "boot": self.boot_snapshot(at),
        }


class ReachWindow:
    """`passed` against `dropped` over a bounded window, with its denominator.

    TASK 149 ITEM 3's second half, and the finding's section 0.1 is the
    specification: a policy NAME published without the pair is actively
    misleading, because `policy: follow` with `passed` frozen at 22 and
    `dropped` climbing to 8,429 is exactly what a working feed looked like
    from outside. Lifetime counters cannot say it either -- 22 against 8,429
    reads the same whether it happened in the last minute or last Tuesday.

    So: the deltas since this window opened (`open`, carrying its own `for_s`,
    so a reader never divides by a window length they had to guess) and the
    last COMPLETE one (`closed`, `None` until the first closes). Successive
    `closed` windows are the step line. `offered` travels with both and is the
    DENOMINATOR -- `passed + policy_dropped`, the frames the policy was
    actually asked about -- because a zero refusal count against zero offers
    is an idle window and says nothing at all.
    """

    #: The counters this window is taken over. Named as data so the snapshot,
    #: the delta and the test all walk one list.
    FIELDS = ("passed", "policy_dropped", "delivered", "dropped", "no_client")

    def __init__(self, *, window_s: float = REACH_WINDOW_S) -> None:
        self.window_s = float(window_s)
        self.started: float | None = None
        self._base: dict[str, int] = {}
        self.closed: dict[str, Any] | None = None

    def tick(self, at: float, counts: dict[str, int]) -> None:
        """Roll the window when it is full. Called from `poll`, never a reader."""
        if self.started is None:
            self.started, self._base = at, dict(counts)
            return
        if at - self.started >= self.window_s:
            self.closed = self._delta(at, counts)
            self.started, self._base = at, dict(counts)

    def _delta(self, at: float, counts: dict[str, int]) -> dict[str, Any]:
        out: dict[str, Any] = {
            f: int(counts.get(f, 0)) - int(self._base.get(f, 0)) for f in self.FIELDS}
        out["offered"] = out["passed"] + out["policy_dropped"]
        out["for_s"] = round(max(0.0, at - float(self.started or at)), 3)
        return out

    def snapshot(self, at: float, counts: dict[str, int]) -> dict[str, Any]:
        return {"window_s": self.window_s,
                "open": self._delta(at, counts),
                "closed": self.closed}


class AsideWindow:
    """TASK 242: THE FIVE LOOK-ASIDE COUNTERS, PERIODIC, INTO A ROW.

    **WHY IT EXISTS: TASK 226 BUILT FIVE ZEROS AND NO WINDOW TO READ THEM IN.**
    `asides` beside `asides_unwired`, `asides_no_band`, `asides_band_error` and
    `asides_deferred` are five mutually exclusive readings, built so an absent
    behaviour names its cause rather than reading as one silent zero. All five
    are BOOT-WIDE on `DriverCounts` and reach `/health` and no row, so the
    question they were built to answer -- "the head never looked away during
    that exchange last night; which of the five was it" -- has no delta to read.
    That is `ReachWindow`'s own fault, which task 168 closed for the drop pair
    by making it durable and left open for these.

    **IT IS NOT `DropWatch`, AND THAT WAS CHECKED RATHER THAN ASSUMED.** The
    drop row writes on CHANGE of the drop state and returns None otherwise, so
    a healthy feed that never drops writes no row for hours; a reader asking
    about a past window would find none, which is exactly the hole. Hence a
    row of its own.

    **PERIODIC AND UNCONDITIONAL, which is the opposite rule to the drop
    row's, for the opposite reason.** The drop watch writes on change because
    at ~8 Hz a per-poll row is 691,200 a day. Here the unit IS the window --
    one row per `ASIDE_WINDOW_S`, written whether anything moved or not --
    because five zeros in a row and NO row must not read alike: an on-change
    rule would make "the head had no reason to look away" and "the instrument
    stopped" the same silence, which is the free zero this project keeps
    paying for. At the window below that is about 270 rows a day.

    **THE WINDOW IS DERIVED FROM THE CADENCE IT MEASURES.** A window shorter
    than a few aside periods has an uninformative zero: `GLANCE_ASIDE_HIGH_S`
    is (15, 40) s, so at the slow end of the engaged band one aside is due
    every 40 s and a 40 s window of zeros says nothing. `ASIDE_WINDOW_S` is
    that longest period times `ASIDE_WINDOW_PERIODS`, so a quiet window is
    quiet against at least that many due asides, and Ryan moving the bands
    moves the window with them -- deviation 1's rule, the explore and aside
    bands are never restated.

    Deltas, with the window's MEASURED length beside its nominal one
    (`ReachWindow`'s rule: a reader never divides by a window length they had
    to guess, and a relay whose poll loop stalled closes a long window), the
    boot-wide total of the one counter with a cadence, and the window's own
    sequence number, so a lost row is visible without a timestamp join.
    """

    #: The counters this window is taken over, from `row_keys` so the delta,
    #: the row and the test walk ONE declaration and the row keys are the
    #: driver's own field names (`ReachWindow.FIELDS`' convention).
    FIELDS: tuple[str, ...] = row_keys.GAZE_ASIDES_FIELDS

    def __init__(self, window_s: float) -> None:
        #: REQUIRED AND POSITIONAL, no default. `social/rows.ASIDE_WINDOW_S`
        #: derives it from the aside band Ryan owns, `body/` must not import
        #: `social/`, and a default here would be a second copy of a constant
        #: that already has a home -- `GazePolicyDriver.aside_dwell`'s own
        #: reasoning, which this follows rather than re-decides.
        self.window_s = float(window_s)
        self.started: float | None = None
        self.windows = 0
        self.rows = 0
        self.errors = 0
        self.resets = 0
        self.last_error: str | None = None
        #: ZERO, NOT EMPTY, for `DropWatch._base`'s reason: a watcher that
        #: adopted its baseline from the first poll would swallow that poll's
        #: asides, and the driver's counters start at zero with it.
        self._base: dict[str, int] = dict.fromkeys(self.FIELDS, 0)

    def tick(self, at: float, counts: dict[str, int]) -> dict[str, Any] | None:
        """One poll. The row when the window is full, else None. Never raises.

        Pure except for its own bookkeeping: the caller owns the sink, so a
        store that cannot take the row costs this watcher nothing and the next
        window still closes.
        """
        taken = {f: int(counts.get(f, 0)) for f in self.FIELDS}
        if self.started is None:
            self.started, self._base = float(at), taken
            return None
        deltas = {f: taken[f] - self._base[f] for f in self.FIELDS}
        if any(v < 0 for v in deltas.values()):
            #: A COUNTER THAT RESET IS THE TELL, `DropWatch`'s own case:
            #: `GazeRelay.policy` can be replaced wholesale, which starts a
            #: fresh `DriverCounts` at zero and would make every delta here
            #: negative for the rest of the process. Re-baseline and COUNT it,
            #: so the discontinuity is a number somebody can read rather than
            #: a silence.
            self.resets += 1
            self.started, self._base = float(at), taken
            return None
        if float(at) - float(self.started) < self.window_s:
            return None
        row: dict[str, Any] = {
            row_keys.EVENT: row_keys.BODY_GAZE_ASIDES_EVENT,
            **deltas,
            row_keys.GAZE_ASIDES_WINDOW_S: round(self.window_s, 3),
            row_keys.GAZE_ASIDES_FOR_S: round(
                max(0.0, float(at) - float(self.started)), 3),
            row_keys.GAZE_ASIDES_TOTAL: taken[row_keys.GAZE_ASIDES_TAKEN],
            row_keys.GAZE_ASIDES_WINDOWS: self.windows + 1,
        }
        self.windows += 1
        self.started, self._base = float(at), taken
        return row

    def snapshot(self, at: float, counts: dict[str, int]) -> dict[str, Any]:
        """`/health`'s open window, for `ReachWindow.snapshot`'s reason: the
        durable row answers "what was it doing last night" and this answers
        "what is it doing now", and a reader needs both. NO PERSON KEY -- there
        is none here to carry.
        """
        taken = {f: int(counts.get(f, 0)) for f in self.FIELDS}
        base = self._base
        return {
            "window_s": self.window_s,
            "open": {
                **{f: taken[f] - base[f] for f in self.FIELDS},
                row_keys.GAZE_ASIDES_FOR_S: round(
                    max(0.0, float(at) - float(self.started or at)), 3),
            },
            "windows": self.windows, "rows": self.rows,
            "errors": self.errors, "resets": self.resets,
            "last_error": self.last_error,
        }


class DropWatch:
    """TASK 168 ITEM 2: the drop state, and ONE ROW PER CHANGE OF IT.

    **THE FAULT THIS CLOSES IS AN INSTRUMENT'S, NOT THE ROBOT'S.** `ReachWindow`
    above carries `passed` against `policy_dropped` and publishes them to
    `/health` and TO NO ROW. On 2026-10-13T23:40Z the policy held
    `Follow('anon:4d3e23')` while every face frame carried `id:Ryan`, so every
    frame was refused for 36.401 s and the head was motionless for 27.449 s; the
    all-time ledger census for any event matching `%gaze%` or `%relay%` returns
    exactly one event (`social.gaze_policy`) and nothing carrying either
    counter, so seventy minutes later the pair was gone and the whole chain had
    to be reconstructed by inference. `ReachWindow`'s own docstring cites the
    2026-10-09 reading, `passed` 22 against `dropped` 8,429, as the reason it
    exists -- an instrument built from that lesson that still could not answer
    the same question an hour later.

    **ON CHANGE, NOT PER TICK, which is the camera watcher's change-of-reason
    rule.** At the relay's ~8 Hz a per-tick row is 691,200 rows a day; on change
    a 36-second drop is exactly two rows, which is what makes it findable.

    **THE STATE HAS THREE READINGS AND ONLY TWO OF THEM ARE A STATE.** `offered`
    is `passed + policy_dropped` over the span, the frames the policy was
    actually asked about:

        offered == 0                    BLIND. The feed offered nothing, so
                                        nothing is known about whether a frame
                                        would have been refused. Counted
                                        (`blind_polls`) and changes no state --
                                        a zero refusal count against zero
                                        offers is this project's free zero.
        offered > 0, passed == 0        DROPPING. Everything on offer refused.
        offered > 0, passed > 0         NOT DROPPING. Something got through.

    A poll with a mixed verdict (two people in frame, one of them the policy's)
    reads NOT DROPPING, because the head is being driven: the question the row
    answers is "is anything reaching the body", not "was every frame accepted".

    **THE SPAN A ROW DESCRIBES IS `[the previous change, this one]`, INCLUSIVE
    OF THE POLL THAT FLIPPED IT**, and that is said here because it is exactly
    the kind of thing a reader guesses. So the row ENDING a drop carries the
    drop's own refusals and the handful of frames that ended it:
    `dropping: false, for_s: 36.4, offered: 291, passed: 1, policy_dropped: 290`
    is one row that says "the 36 seconds are over and here is what they cost".
    The alternative -- deltas excluding the flipping poll -- would make the pair
    of rows arithmetically tidier and would hide the edge, and the edge is the
    one frame that proves the feed was alive.

    The row carries BOTH WHOS and both are always present, null when there is
    none: see `row_keys.GAZE_DROP_WRITES` for why a conditional key would
    collapse Explore and "no target" into one blank. `snapshot()` carries NO
    PERSON KEY, for `ConversationHold.snapshot`'s reason -- `/health` is
    embedded whole in `GET /api/health` and printed in the console's Raw card.
    """

    #: The two counters a drop state is read from. `ReachWindow.FIELDS`'s own
    #: convention: named as data so the delta, the row and the test walk one
    #: list rather than three spellings of it.
    FIELDS = ("passed", "policy_dropped")

    def __init__(self) -> None:
        #: None until the first poll that offered the policy a frame. NOT
        #: False: "no frame has ever been offered" and "frames are getting
        #: through" are different facts and a boolean cannot hold both.
        self.dropping: bool | None = None
        self.since: float | None = None
        self.transitions = 0
        self.polls = 0
        self.blind_polls = 0
        self.rows = 0
        self.errors = 0
        self.resets = 0
        self.last_error: str | None = None
        #: ZERO, NOT EMPTY, and the difference is one poll's worth of evidence.
        #: A watcher that adopted its baseline from the FIRST poll would swallow
        #: that poll's frames, and the first poll after a brain start is
        #: exactly the one that says whether the policy this process booted with
        #: is passing anything. The driver's counters start at zero with it.
        self._base: dict[str, int] = dict.fromkeys(self.FIELDS, 0)

    def tick(self, at: float, counts: dict[str, int], *, policy_kind: str,
             policy_who: str | None, frame_who: str | None,
             ) -> dict[str, Any] | None:
        """One poll. The row to write when the state CHANGED, else None.

        Pure except for its own bookkeeping: the caller owns the sink, so a
        store that cannot take the row costs this watcher nothing and the next
        change is still detected.
        """
        taken = {f: int(counts.get(f, 0)) for f in self.FIELDS}
        if self.since is None:
            self.since = float(at)
        passed = taken["passed"] - self._base["passed"]
        refused = taken["policy_dropped"] - self._base["policy_dropped"]
        if passed < 0 or refused < 0:
            #: A COUNTER THAT RESET IS THE TELL. `GazeRelay.policy` can be
            #: replaced wholesale (every test that installs a policy does it,
            #: and nothing stops a future caller), which starts a fresh
            #: `DriverCounts` at zero and would otherwise make every delta here
            #: negative for the rest of the process -- `offered` permanently
            #: below zero, read as a blind feed, the instrument silently dead.
            #: Re-baseline and count it, so the discontinuity is a number
            #: somebody can read rather than a silence.
            self.resets += 1
            self._base = taken
            self.since = float(at)
            return None
        offered = passed + refused
        if offered <= 0:
            self.blind_polls += 1
            return None
        self.polls += 1
        dropping = passed == 0
        if dropping == self.dropping:
            return None
        row = {
            row_keys.EVENT: row_keys.BODY_GAZE_DROP_EVENT,
            row_keys.GAZE_DROP_DROPPING: bool(dropping),
            row_keys.GAZE_DROP_POLICY: str(policy_kind),
            #: Explicit `None`, never an absent key. See GAZE_DROP_WRITES.
            row_keys.GAZE_DROP_POLICY_WHO: (
                policy_who if isinstance(policy_who, str) and policy_who else None),
            row_keys.GAZE_DROP_FRAME_WHO: (
                frame_who if isinstance(frame_who, str) and frame_who else None),
            row_keys.GAZE_DROP_OFFERED: offered,
            row_keys.GAZE_DROP_PASSED: passed,
            row_keys.GAZE_DROP_REFUSED: refused,
            #: HOW LONG THE STATE THIS ROW ENDS HAD STOOD, so the pair of rows
            #: that bound a drop gives its duration without a join.
            row_keys.GAZE_DROP_FOR_S: round(max(0.0, float(at) - float(
                self.since if self.since is not None else at)), 3),
            row_keys.GAZE_DROP_POLLS: self.polls,
            row_keys.GAZE_DROP_BLIND_POLLS: self.blind_polls,
            row_keys.GAZE_DROP_TRANSITIONS: self.transitions + 1,
        }
        self.dropping = dropping
        self.transitions += 1
        self.since = float(at)
        self.polls = 0
        self.blind_polls = 0
        self._base = taken
        return row

    def snapshot(self, at: float) -> dict[str, Any]:
        """`/health`'s `body.gaze_relay.dropping`. **NO PERSON KEY.**

        `dropping` is null until a frame has been offered, which is not the same
        as False and must not read as it.
        """
        return {
            "dropping": self.dropping,
            "for_s": (None if self.since is None
                      else round(max(0.0, float(at) - self.since), 3)),
            "transitions": self.transitions,
            "polls": self.polls,
            "blind_polls": self.blind_polls,
            "rows": self.rows,
            "errors": self.errors,
            "resets": self.resets,
            "last_error": self.last_error,
        }


class DocumentError(Exception):
    """A document that will not be relayed, and the one word for why.

    `reason` is one of `absent`, `unreadable`, `malformed`, `stale`, `stopped`
    (BRIEF 393); it is the
    counter's name as well as the log's, so a reading on `/health` and a line
    in the journal cannot describe the same refusal in two vocabularies.
    """

    def __init__(self, reason: str, detail: str) -> None:
        super().__init__(f"{reason}: {detail}")
        self.reason = reason
        self.detail = detail


def _is_number(value: Any) -> bool:
    """A JSON number. `bool` is an `int` in Python and is not one here."""
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _is_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _angles_fault(value: Any, where: str) -> str | None:
    """`$defs/head_angles`: `yaw_deg` and `pitch_deg`, both numbers."""
    if not isinstance(value, dict):
        return f"{where} is not an object"
    for key in ("yaw_deg", "pitch_deg"):
        if not _is_number(value.get(key)):
            return f"{where}.{key} is not a number"
    return None


def _image_fault(value: Any) -> str | None:
    """`$defs/image_bbox`: x, y in [0, 1]; w, h in (0, 1]."""
    if not isinstance(value, dict):
        return "image is not an object"
    for key in ("x", "y"):
        v = value.get(key)
        if not _is_number(v) or not 0.0 <= float(v) <= 1.0:
            return f"image.{key} is not a fraction of the frame"
    for key in ("w", "h"):
        v = value.get(key)
        if not _is_number(v) or not 0.0 < float(v) <= 1.0:
            return f"image.{key} is not a positive fraction of the frame"
    return None


#: TASK 356: the field `stamp_conversation` writes; the body's
#: `frames.CONVERSATION_FIELD` reads the same spelling.
CONVERSATION_FIELD = "conversation"

#: TASK 363: THE FLAG TRAVELS WHATEVER THE GAZE'S AGE. Measured at 361's
#: publish (2026-11-05, read-only): with the robot resting, perception's
#: document sat 450 ms old against a 400 ms horizon, every document was
#: refused, nothing was pushed for 4831 s, and the stamp above never left the
#: brain -- the Pi read `eyes.conversation` unknown, notes 0. So on any poll
#: that put NO stamped gaze frame on a robot queue (a refused document --
#: absent, unreadable, malformed, stale -- or a fresh one with nothing new),
#: the relay sends the flag ALONE, `v2.build_conversation`, on its edge within
#: one poll and otherwise once per `FLAG_HEARTBEAT_S`. Its own frame type and
#: not a target-less gaze: the body reads `target: null` as a release.
#: Nothing else moves: no gaze counter, no `last_push_at`, no row, and the
#: staleness horizon stays the producer's own number.
FLAG_TYPE = "conversation"
FLAG_HEARTBEAT_S = 1.0
FLAG_HEARTBEAT_ENV = "BRAIN_GAZE_FLAG_HEARTBEAT_S"
#: "the body has not been told anything by this relay": a value no stamp is.
_UNSAID = object()


def stamp_conversation(frame: Frame, read: Any) -> Frame:
    """A COPY of `frame` with `conversation` set from `read()`. Never raises.

    THE PRODUCER'S HALF OF THE BOUNDARY: whatever `read` returns, the wire
    carries exactly `true`, `false` or `null` -- a truthy non-bool, a raise,
    anything else is `null` (the body's UNKNOWN). A copy, because the frame
    may be perception's document entry and is not this relay's to mutate.
    """
    try:
        value = read()
    except Exception:  # noqa: BLE001 - a stamp never costs the frame
        value = None
    if value is not True and value is not False:
        value = None
    out = dict(frame)
    out[CONVERSATION_FIELD] = value
    return out


def check_gaze_frame(frame: Any) -> str | None:
    """Contract 4.10's four shapes, in plain Python. None means it may be sent.

    THE GATE THAT ACTUALLY RUNS ON THE LIVE BRAIN. See the module header: the
    schema validator needs `jsonschema`, which is a dev dependency, so it can
    be a no-op on a running brain and this may not be.

    Every rule below is the frozen schema's, and the test file asserts the
    correspondence rather than leaving it to a reader's confidence: the
    `oneOf` branches (target / release / hold / hold-release, exactly one per
    frame), `$defs/head_angles`, `$defs/image_bbox`, `$defs/ts` and the
    `x-emitter-required` pair.

    What it deliberately does NOT check is the ANGLE RANGE. The schema states
    none, the body clamps to its own limits (results 38 D.8, "the SDK's own
    assertion as the test"), and a second opinion here could refuse a frame the
    body would have handled correctly -- and would be a number in a third place
    to keep in step with two others.
    """
    if not isinstance(frame, dict):
        return "frame is not an object"
    if frame.get("type") != RELAYED_TYPE:
        return f"type is {frame.get('type')!r}, not {RELAYED_TYPE!r}"
    ts = frame.get("ts")
    if not isinstance(ts, str) or not _TS_RE.match(ts):
        return "ts is not ISO-8601 UTC with exactly three decimals and a Z"

    has_target = "target" in frame
    has_hold = "hold" in frame
    # The schema's root `oneOf` for this frame, as one line: "`target` and
    # `hold` never appear on the same frame" (4.10), and a gaze frame that
    # carries neither commands nothing at all.
    if has_target == has_hold:
        return ("exactly one of target and hold must be present; this frame has "
                + ("both" if has_target else "neither"))

    if has_target:
        target = frame["target"]
        if target is not None:
            fault = _angles_fault(target, "target")
            if fault:
                return fault
            # 4.10.1's two required companions. `frame_ts` is required on the
            # TARGET shape alone and is the whole of 4.10.4: `ts - frame_ts` is
            # perception's latency and `arrival - ts` is the link's.
            frame_ts = frame.get("frame_ts")
            if not isinstance(frame_ts, str) or not _TS_RE.match(frame_ts):
                return "a target frame needs frame_ts, ISO-8601 UTC with a Z"
            if not _is_int(frame.get("ttl_ms")) or int(frame["ttl_ms"]) < 0:
                return "a target frame needs a non-negative integer ttl_ms"
    else:
        hold = frame["hold"]
        if hold is not None:
            fault = _angles_fault(hold, "hold")
            if fault:
                return fault
            if not _is_int(frame.get("ttl_ms")) or int(frame["ttl_ms"]) < 0:
                return "a hold frame needs a non-negative integer ttl_ms"

    if "image" in frame and frame["image"] is not None:
        fault = _image_fault(frame["image"])
        if fault:
            return fault
    if "track_id" in frame and frame["track_id"] is not None \
            and not _is_int(frame["track_id"]):
        return "track_id is neither an integer nor null"
    if "label" in frame and frame["label"] is not None \
            and not isinstance(frame["label"], str):
        return "label is neither a string nor null"
    if "confidence" in frame and frame["confidence"] is not None:
        conf = frame["confidence"]
        if not _is_number(conf) or not 0.0 <= float(conf) <= 1.0:
            return "confidence is not a number in [0, 1]"
    return None


def target_ttl_ms(frames: list[dict[str, Any]]) -> int | None:
    """The newest TARGET frame's own `ttl_ms`, or None if there is no target.

    The producer's `TARGET_TTL_MS` arriving by the only channel the two
    processes share. A HOLD's `ttl_ms` is deliberately not read: 4.10.3's third
    load-bearing property is that it is "a deadline on a command, not a
    staleness horizon", and reading it here would give a two-minute freshness
    window to a feed whose measurements are good for 400 ms.
    """
    for entry in reversed(frames):
        frame = entry.get("frame") if isinstance(entry, dict) else None
        if isinstance(frame, dict) and isinstance(frame.get("target"), dict):
            ttl = frame.get("ttl_ms")
            if _is_int(ttl) and int(ttl) > 0:
                return int(ttl)
    return None


@dataclass
class RelayCounters:
    """Every way a poll can end, counted. Nothing here is ever reset."""

    polls: int = 0
    #: the document is not there. TODAY'S NORMAL STATE: perception ships with
    #: `PERCEPTION_GAZE_PATH` unset, so this is the counter that climbs.
    absent: int = 0
    unreadable: int = 0
    malformed: int = 0
    stale: int = 0
    #: BRIEF 393: documents the producer marked `stopped` (`FEED_STOPPED`).
    stopped: int = 0
    #: documents parsed, fresh, and accepted for relay.
    documents: int = 0
    #: accepted documents with nothing past the cursor.
    unchanged: int = 0
    #: frames past the cursor, before any bound or refusal.
    frames_new: int = 0
    #: frames handed to the hub after both checks passed.
    pushed: int = 0
    #: per-client queue accepts and rejects. `dropped` is a robot queue that is
    #: full, which for `gaze` is a drop and never an abort (invariant 18).
    delivered: int = 0
    dropped: int = 0
    #: pushes that found no robot client at all. Not a fault: the body is not
    #: connected, and 4.10.5 says a gaze feed that reaches nobody is not one.
    no_client: int = 0
    #: a frame the structural gate refused, split by cause. `refused_schema` is
    #: the alarming one: the gate accepted it and the frozen schema did not.
    refused_type: int = 0
    refused_shape: int = 0
    refused_schema: int = 0
    #: frames the producer wrote that this relay never saw (line 3 of the
    #: producer's spec). `gaps` counts the events, `gap_frames` the frames.
    gaps: int = 0
    gap_frames: int = 0
    #: frames past `MAX_FRAMES_PER_POLL`, dropped oldest-first.
    over_bound: int = 0
    #: history that was in the document when this relay joined the stream --
    #: at a brain start, or after a producer restart -- and was deliberately
    #: not replayed. See `_join_at_newest`.
    backlog_skipped: int = 0
    #: the document's `seq` went backwards: perception restarted under a
    #: running brain. Without this branch the cursor would sit above every
    #: `seq` the new producer will ever write and the feed would be silently
    #: dead until the brain restarted.
    rewinds: int = 0
    #: face frames the gaze policy chose not to push (A1). Always 0 under
    #: the default `Follow(None)`.
    policy_dropped: int = 0

    #: TASK 146 ITEMS 1 AND 2, THE CONVERSATION HOLD'S COUNTERS. Counters and
    #: not rows, deliberately: brief 146 says "no new rows beyond the refusal
    #: counters 145 item 3 already carries", and a row per refused offer would
    #: be a sampler of how often the writers ask.
    #:
    #: **`hold_offers` IS THE DENOMINATOR AND IT IS HERE FOR THAT REASON.**
    #: Brief 146's "every acceptance window must CONTAIN the trigger": a
    #: refusal count with no trigger count is not a reading, and the trigger
    #: for this hold is a policy OFFERED while it was in force. Zero refusals
    #: against zero offers is an idle window and says nothing at all; zero
    #: refusals against offers is the hold passing them.
    hold_offers: int = 0
    hold_refused: int = 0
    #: Split by WHAT was refused, because which writer asked is the finding:
    #: `hold_refused_explore` is the room policy, `hold_refused_orient` the
    #: sound reflex, `hold_refused_glance` the exception budget spent.
    hold_refused_explore: int = 0
    hold_refused_orient: int = 0
    hold_refused_glance: int = 0
    hold_refused_unknown_kind: int = 0
    #: Offers the hold PASSED, split the same way: the moment's own `follow` /
    #: `away` renderings, and the one glance per episode the budget allows.
    hold_kept: int = 0
    hold_glanced: int = 0
    #: BRIEF 378: offers judged in force by the CONVERSATION FLAG alone, with
    #: no hold armed -- the pauses between his turns, where the scene's state
    #: is idle and the hold used to be off (262 hold ticks in 8,037). A subset
    #: of `hold_offers`.
    hold_by_flag: int = 0
    #: BRIEF 378: `body.gaze_hold` rows written (one per arm and per release),
    #: and writes that failed.
    hold_rows: int = 0
    hold_row_errors: int = 0
    #: BRIEF 385: arms REFUSED because the flag read closed (no row, no
    #: hold), and re-arms inside an open window, which are no-ops with no row.
    #: The read of 11-07: 167 arms to 25 releases, some with the flag closed.
    hold_refused_closed: int = 0
    hold_rearms: int = 0
    #: BRIEF 473: addressing claims made, offers a claim refused, and claims
    #: ended by their release or by their own bound.
    claims: int = 0
    claim_refused: int = 0
    claim_released: int = 0
    claim_expired: int = 0
    #: BRIEF 651: closer looks held and released, gaze frames NOT pushed while
    #: one stood (perception's, the policy's), and policy offers it refused.
    look_holds: int = 0
    look_releases: int = 0
    look_withheld: int = 0
    look_refused: int = 0

    def as_dict(self) -> dict[str, int]:
        return asdict(self)


class GazeRelay:
    """The poll, the cursor, the two gates and the counters. One per brain.

    `poll()` is synchronous and does one pass: it is the whole of the relay and
    is testable with no event loop, no socket and no robot. `run()` is the
    thin loop around it; `start()`/`stop()` are what `brain/app.py` calls.
    """

    def __init__(
        self,
        hub: Any,
        *,
        session_id: str = DEFAULT_SESSION_ID,
        path: str | os.PathLike[str] | None = None,
        poll_period_s: float = POLL_PERIOD_S,
        max_frames_per_poll: int = MAX_FRAMES_PER_POLL,
        clock: Any = time.time,
        policy: GazePolicyDriver | None = None,
        ledger: Any = None,
        aside_window_s: float | None = None,
        conversation: Any = None,
        flag_heartbeat_s: float = FLAG_HEARTBEAT_S,
        boot_quiet_s: float = 0.0,
    ) -> None:
        self.hub = hub
        #: TASK 356: `() -> bool | None`, the addressing gate's
        #: `conversation_open`, stamped on every gaze frame this relay pushes
        #: as `conversation` (true OPEN/OPENING, false CLOSED, null cannot
        #: say). None -- every caller that is not `brain/app.py` -- stamps
        #: nothing, so those frames are byte for byte what they were.
        self.conversation = conversation
        self.conversation_stamped = 0
        self.last_conversation: bool | None = None
        #: TASK 363: the flag-only frames, and what the body was last told.
        #: `_flag_said` is the last value a robot queue TOOK, on a stamped
        #: gaze frame or a flag frame; `_UNSAID` when nothing was taken or no
        #: client was connected, so a body that connects hears it at once.
        self.flag_heartbeat_s = float(flag_heartbeat_s)
        self.flag_only_sent = 0
        self.flag_last_sent_at: float | None = None
        self._flag_said: Any = _UNSAID
        self._flag_said_at: float | None = None
        #: TASK 168 ITEM 2: where a `body.gaze_drop` row goes, or None for "the
        #: relay keeps its counters and writes nothing". `brain/app.py` passes
        #: the one-line `store.append` closure, which is
        #: `camera_heal_ledger`'s shape and its reason: the relay must not learn
        #: the store, and a brain built without one (every test that is not
        #: about the row) behaves exactly as it did before this existed.
        self.ledger = ledger
        self.session_id = session_id
        self.path = pathlib.Path(path) if path is not None else gaze_path_from_env()
        #: WHERE THE PATH CAME FROM, on `/health`. It is what separates the two
        #: causes that share the name `unarmed`: with `default` the producer has
        #: simply not written yet, and with `given` somebody has overridden
        #: `PERCEPTION_GAZE_PATH` on this side and the producer may be writing
        #: somewhere else. In production `brain/app.py` passes `cfg.gaze_path`,
        #: which is that env or `None`, so `given` IS the override.
        self.path_source = "given" if path is not None else "default"
        self.poll_period_s = float(poll_period_s)
        self.max_frames_per_poll = int(max_frames_per_poll)
        self._clock = clock
        self.counters = RelayCounters()
        #: the producer `seq` of the last frame this relay has dealt with.
        self.cursor = 0
        #: the horizon the last accepted document was judged against, in ms.
        self.horizon_ms = DEFAULT_TARGET_TTL_MS
        self.last_refusal: str | None = None
        self.last_error: str | None = None
        self.last_push_at: float | None = None
        #: TASK 210 RULING 2: `(who, policy kind, at)` of the last gaze
        #: command, read by `BodyTelemetry` for every pose row. Three `None`s
        #: until the first command, which is the honest answer for a process
        #: that has not aimed the head yet -- and distinguishable from a
        #: command whose `who` is None, because `at` is set in that case.
        self.last_target: tuple[str | None, str | None, float | None] = (None, None, None)
        #: `_note_target` raised. A blank `who` on a pose row with this at
        #: zero is "nothing was commanded"; with it climbing it is a broken
        #: stamp, and the two must not read alike.
        self.target_errors = 0
        #: The last push of a PERCEPTION face target, as against any push.
        #: The orient reflex (A2) reads this: "no face on the slot" is a face
        #: push older than the target TTL, and a synthetic explore target the
        #: relay made itself must not read as a face.
        self.last_face_push_at: float | None = None
        #: TASK 149 ITEM 3: PUSHED is not DELIVERED, and the difference is the
        #: whole of "are frames reaching the body". `_push` hands the hub a
        #: frame and the hub answers how many client queues took it; a push
        #: that nobody took is `no_client`, which 4.10.5 says is not a fault
        #: and which must not read as a delivery either. These three are
        #: instants and not flags, so every reading off them is a live sample
        #: with an age beside it -- `last_error` sat at "2166 ms" across
        #: samples minutes apart once, and a sticky field is not a sample.
        self.last_delivered_at: float | None = None
        self.last_face_delivered_at: float | None = None
        self.last_no_client_at: float | None = None
        #: BRIEF 469 (4): the last delivery of a target frame while a NAMED
        #: `Follow` was in force -- its face frames (moved or held) and its
        #: own synthetic hold alike. `_push` is the one writer.
        self.last_follow_delivered_at: float | None = None
        #: Social autonomy A1: what the relay does with each frame. With the
        #: default `Follow(None)` every frame passes exactly as before this
        #: existed and no synthetic frame is ever made, so a brain with
        #: `BRAIN_GAZE_POLICY` unset relays byte for byte what it did.
        self.policy = policy if policy is not None else GazePolicyDriver(FOLLOW_ANY)
        self.seen = False
        self._present = False
        self._task: asyncio.Task[None] | None = None
        #: One log line per NEW reason, not one per poll. `presence.py`'s
        #: camera-fault throttle, whose own note is that an unthrottled one
        #: "grew stderr.log to 624 MB"; here the same feed would write eight
        #: lines a second for as long as the fault lasts.
        self._logged: set[str] = set()
        #: BRIEF 393: the `last_error` written while the boot quiet held.
        self._quiet_error: str | None = None
        #: TASK 146 ITEM 1: the conversation hold. Released at boot, so a brain
        #: that never builds `MomentTask` (today: `BRAIN_SOCIAL_MOMENT=0`)
        #: behaves exactly as it did before this existed -- `in_force` is False
        #: and `refuse` returns None on every offer, which is the way back.
        self.hold = ConversationHold()
        #: BRIEF 573: the last document read `run` made off the loop (bytes,
        #: or the refusal the read made), and the read in flight. None off a
        #: running relay: `poll` then reads the file itself, through the guard.
        self._held: bytes | DocumentError | None = None
        self._reading: asyncio.Future[Any] | None = None
        #: BRIEF 473: the addressing claim in force, or None.
        self.claim: GazeClaim | None = None
        #: BRIEF 651: the closer look in force, or None.
        self.look: LookHold | None = None
        #: The last refusal the HOLD made, as `<reason> (<kind>)`. Kept apart
        #: from `last_refusal`, which is the document's, because the two
        #: answer different questions and one overwriting the other would make
        #: a stale-document window read as a held head.
        self.last_hold_refusal: str | None = None
        #: TASK 149 ITEM 3. Which silence, settled and counted, and the pair
        #: over a bounded window with its denominator.
        #: BRIEF 390: `boot_quiet_s` is `GAZE_BOOT_QUIET_S` from `brain/app.py`
        #: and 0 (the pre-390 first-reading rule) for every other caller.
        self.feed = FeedCondition(boot_quiet_s=boot_quiet_s)
        self.reach = ReachWindow()
        #: TASK 168 ITEM 2: the same pair as `reach`, made DURABLE at its state
        #: changes. `reach` answers "what is it doing now" and dies with the
        #: process; this answers "what was it doing at 23:40Z last night".
        self.drop = DropWatch()
        #: TASK 242: the five aside counters as a per-window delta into a row.
        #: None -- the default, and every caller that is not `brain/app.py` --
        #: means NO WINDOW AND NO ROW, so a brain built without the social
        #: layer behaves exactly as it did before this existed, which is
        #: `self.ledger`'s own arrangement two dozen lines up. The length comes
        #: from `social/rows.ASIDE_WINDOW_S` through the owner, because `body/`
        #: must not import `social/`.
        self.asides = (None if aside_window_s is None
                       else AsideWindow(float(aside_window_s)))

    # ---- the document ------------------------------------------------

    def _read_raw(self) -> bytes | DocumentError:
        """BRIEF 573: the document's bytes, or the refusal reading them made.

        The one file read the relay makes. Run on the relay's own worker
        thread by `run` (`read_ahead.awaited_on_own_thread`), through 557's
        guard (`read_ahead.off_the_loop`): called ON the loop it raises under
        test and is said once per site live. Live 2026-11-21 08:45-09:06Z the
        loop watch held the loop 200-300 ms five times in this read
        (`pathlib.read_bytes <- read_document <- _poll_document <- poll <-
        run`), on the loop beside the path that speaks. Never raises."""
        try:
            return self.path.read_bytes()
        except FileNotFoundError:
            return DocumentError("absent", str(self.path))
        except OSError as exc:
            return DocumentError("unreadable", f"{type(exc).__name__}: {exc}")

    def read_document(self, *, now: float,
                      raw: bytes | DocumentError | None = None) -> dict[str, Any]:
        """The document, or `DocumentError` with one word for why not.

        BRIEF 573: `raw` is a read already made off the loop (the value `run`
        holds); without it the file is read here, through 557's guard, which
        refuses a read on the loop.

        `console/api.py:read_faces_feed`'s shape, its three failures in its
        order, plus the two a framed document has that a face roster does not:
        a `frames` list that is not one, and a `seq` order that is not
        monotonic. Both are refused rather than repaired -- an out-of-order
        document does not mean "sort it", it means the thing writing that path
        is not the producer this relay was built against.
        """
        if raw is None:
            raw = off_the_loop(self._read_raw)
        if isinstance(raw, DocumentError):
            raise DocumentError(raw.reason, raw.detail)
        try:
            document = json.loads(raw)
        except ValueError as exc:
            raise DocumentError("malformed", f"not JSON: {exc}") from None
        if not isinstance(document, dict):
            raise DocumentError("malformed", "the document is not an object")
        ts = document.get("ts")
        if not _is_number(ts):
            # `faces.json`'s trap, the same way round: the envelope's `ts` is
            # epoch SECONDS (a number) while every frame inside it carries the
            # ISO string the wire uses. `perception.gaze.GazeDocument` says so
            # and this is the check that holds it.
            raise DocumentError("malformed", "the envelope ts is not a number")
        seq = document.get("seq")
        if not _is_int(seq) or int(seq) < 0:
            raise DocumentError("malformed", "the document seq is not a counter")
        frames = document.get("frames")
        if not isinstance(frames, list):
            raise DocumentError("malformed", "frames is not a list")
        last = -1
        for entry in frames:
            if not isinstance(entry, dict) or not _is_int(entry.get("seq")):
                raise DocumentError("malformed", "a frames entry has no integer seq")
            if int(entry["seq"]) <= last:
                raise DocumentError("malformed", "frames are not in ascending seq order")
            last = int(entry["seq"])
        if frames and last != int(seq):
            raise DocumentError(
                "malformed", f"the document seq {seq} is not its newest frame's {last}")
        if document.get(DOCUMENT_STOPPED) is True:
            # BRIEF 393: before the age, because a stopped document's age is
            # how long ago perception stopped and not a fault of its writer.
            raise DocumentError("stopped", f"perception stopped its feed at seq {seq}")

        age_ms = max(0.0, (float(now) - float(ts)) * 1000.0)
        horizon = min(target_ttl_ms(frames) or DEFAULT_TARGET_TTL_MS, MAX_HORIZON_MS)
        self.horizon_ms = horizon
        if age_ms > horizon:
            raise DocumentError(
                "stale", f"{age_ms:.0f} ms old against a {horizon} ms horizon")
        return document

    # ---- one pass ----------------------------------------------------

    def poll(self, *, now: float | None = None) -> int:
        """One pass: read, refuse or relay, advance the cursor. Frames pushed.

        Never raises. A relay that could raise into its own loop would stop
        being a relay on the first malformed byte, and 4.10.5 is explicit that
        a gaze feed that stops "is never an error, never a fault, and never a
        reconnect" -- which cuts both ways: it is also never a reason for the
        brain to notice anything but a counter.
        """
        at = self._clock() if now is None else float(now)
        self.counters.polls += 1
        pushed = self._poll_document(at)
        # THE POLICY'S OWN TARGET, on every poll whatever the document said:
        # an explore target is the robot watching the room, and it goes on
        # when perception's document is absent or stale, as a person's eyes
        # keep moving when they see nobody. `Follow`, the default, never
        # makes one.
        try:
            synthetic = self.policy.tick(at)
        except Exception as exc:  # noqa: BLE001 - a policy never takes the loop down
            synthetic = None
            self.last_error = f"policy tick: {type(exc).__name__}: {exc}"
            self._log_once("policy:tick", logging.ERROR,
                           "gaze relay: the gaze policy's tick raised")
        if synthetic is not None and not self._refuse(synthetic):
            self._push(synthetic, at)
            pushed += 1
        # TASK 363: the flag alone, when no gaze frame carried it this poll.
        if pushed == 0:
            self._flag_beat(at)
        # TASK 149 ITEM 3: the window rolls in the POLL and is only read in
        # `snapshot`. A window that rolled when a reader looked at it would be
        # a window whose length depended on how often `/health` was curled.
        self.reach.tick(at, self._reach_counts())
        # TASK 168 ITEM 2: and the same pair, on CHANGE, into a row. After the
        # document AND after the policy's own tick, so the counters this reads
        # are the ones this poll finished with.
        self._drop_watch(at)
        # TASK 242: and the aside counters, per WINDOW rather than per change.
        # Last, for `_drop_watch`'s reason: the counters this reads are the
        # ones this poll finished with.
        self._aside_watch(at)
        return pushed

    def _aside_counts(self) -> dict[str, int]:
        """The five aside counters off the driver. Task 242.

        `_reach_counts`' shape and its reason: gathered in one place rather
        than read at two call sites, and the field names are
        `row_keys.GAZE_ASIDES_FIELDS`, which ARE `DriverCounts`' own field
        names -- one declaration, so a counter renamed on the driver cannot
        leave this reading quietly at zero.
        """
        counts = getattr(self.policy, "counts", None)
        return {f: int(getattr(counts, f, 0) or 0)
                for f in row_keys.GAZE_ASIDES_FIELDS}

    def _aside_watch(self, at: float) -> None:
        """One poll of the aside window, and its row when the window closes.

        **NEVER RAISES INTO THE POLL**, `_drop_watch`'s rule verbatim: an
        instrument that could stop the relay would be a worse fault than the
        one it records. A failure is counted on `asides.errors` and named on
        `asides.last_error`, where a census can read it, rather than
        disappearing below ERROR.
        """
        if self.asides is None:
            return
        try:
            row = self.asides.tick(at, self._aside_counts())
        except Exception as exc:  # noqa: BLE001 - an instrument never stops the relay
            self.asides.errors += 1
            self.asides.last_error = f"watch: {type(exc).__name__}: {exc}"
            self._log_once("asides:watch", logging.ERROR,
                           "gaze relay: the aside window raised; the poll goes on")
            return
        if row is None or self.ledger is None:
            return
        try:
            self.ledger(dict(row))
            self.asides.rows += 1
        except Exception as exc:  # noqa: BLE001 - a row never stops the relay
            self.asides.errors += 1
            self.asides.last_error = f"row: {type(exc).__name__}: {exc}"
            self._log_once("asides:row", logging.ERROR,
                           "gaze relay: an aside-window row could not be written")

    def _drop_watch(self, at: float) -> None:
        """One poll of the drop state, and its row if the state changed.

        **NEVER RAISES INTO THE POLL**, for `_log_once`'s reason and the camera
        heal watcher's: an instrument that could stop the relay would be a
        worse fault than the one it records. A write that fails is counted on
        `drop.errors` and named on `drop.last_error`, where a census can read
        it, rather than disappearing below ERROR -- the fail-open class's own
        rule.
        """
        try:
            policy = self.policy.policy
            who = getattr(policy, "who", None)
            row = self.drop.tick(
                at, self._reach_counts(),
                policy_kind=str(getattr(policy, "kind", "") or ""),
                policy_who=who if isinstance(who, str) else None,
                frame_who=self.policy.last_face_who)
        except Exception as exc:  # noqa: BLE001 - an instrument never stops the relay
            self.drop.errors += 1
            self.drop.last_error = f"watch: {type(exc).__name__}: {exc}"
            self._log_once("drop:watch", logging.ERROR,
                           "gaze relay: the drop watch raised; the poll goes on")
            return
        if row is None or self.ledger is None:
            return
        try:
            self.ledger(dict(row))
            self.drop.rows += 1
        except Exception as exc:  # noqa: BLE001 - a row never stops the relay
            self.drop.errors += 1
            self.drop.last_error = f"row: {type(exc).__name__}: {exc}"
            self._log_once("drop:row", logging.ERROR,
                           "gaze relay: a drop-state row could not be written")

    def set_policy(self, policy: Policy, *, now: float | None = None,
                   want: float | None = None) -> bool:
        """Put a gaze policy in force (L3's one lever on the head). Never raises.

        True when it changed. See `gaze_policy.py` for what each one pushes.

        **TASK 146 ITEM 1: THE CONVERSATION HOLD IS CONSULTED HERE, AND THIS IS
        THE ONLY PLACE IT IS.** Every brain-side policy writer comes through
        this method, so one check here is one check; see the hold's own block
        above for why it is not in the three askers.

        A refused offer returns False, which is already what "nothing changed"
        means to all three callers: `OrientReflex.feed` returns False without
        arming its refractory, `Moment.tick` does not count a `policy_set`, and
        `Answerer._glance` does not read the return at all. So the refusal
        costs no caller a wrong belief, and the COUNT of it lives on the relay
        where a census can read it off `/health` rather than in three places.
        """
        at = self._clock() if now is None else float(now)
        #: BRIEF 651: A CLOSER LOOK OUTRANKS EVERY WRITER. The head is on a
        #: thing until its frame is taken; nothing changed is the refusal.
        if self.look is not None:
            self.counters.look_refused += 1
            self.last_hold_refusal = f"look ({getattr(policy, 'kind', '?')})"
            return False
        #: BRIEF 473: AN ADDRESSING CLAIM IS ASKED FIRST. While the robot
        #: speaks up to somebody nothing but a voice onset or that person's
        #: own track takes the head; the refusal is "nothing changed", as the
        #: hold's is.
        if self._claim_refuses(policy, at, want):
            self.counters.claim_refused += 1
            self.last_hold_refusal = \
                f"{CLAIM_ADDRESSING} ({getattr(policy, 'kind', '?')})"
            return False
        #: BRIEF 378: THE HOLD READS THE CONVERSATION FLAG. It used to be in
        #: force only while armed, and the social layer armed it on the scene's
        #: MOMENTARY state (speaking, a run in flight, mic onset), so in the
        #: pauses between his turns -- the addressing gate still OPEN -- explore
        #: and every other writer moved the head off him (12 explore pushes in
        #: six open conversations). Now an open flag holds the head on its own.
        armed = self.hold.in_force(at)
        flag = self.conversation_flag()
        if armed or flag:
            self.counters.hold_offers += 1
            if not armed:
                self.counters.hold_by_flag += 1
            reason = self.hold.refuse(policy, at, flag_open=flag)
            if reason is not None:
                self.counters.hold_refused += 1
                #: THE FIELD IS LOOKED UP, NEVER BUILT FROM THE REASON'S TEXT.
                #: `glance_budget` would spell `hold_refused_glance_budget`,
                #: which is not a field, and a `setattr` guarded by `hasattr`
                #: would have counted the total and silently dropped the split
                #: -- a counter that reads 0 because nobody could name it. The
                #: map is asserted to cover every reason `refuse` can return.
                field = HOLD_REFUSAL_COUNTERS[reason]
                setattr(self.counters, field, getattr(self.counters, field) + 1)
                self.last_hold_refusal = \
                    f"{reason} ({getattr(policy, 'kind', '?')})"
                return False
            self.counters.hold_kept += 1
        try:
            changed = self.policy.set(policy, at)
        except Exception as exc:  # noqa: BLE001
            self.last_error = f"set_policy: {type(exc).__name__}: {exc}"
            return False
        #: SPENT ON THE CHANGE, never on the offer: `GazePolicyDriver.set`
        #: answers False for a policy already in force, and charging the budget
        #: for a glance that moved nothing would spend the episode's one
        #: exception on a no-op.
        if changed and (armed or flag):
            before = self.hold.glances
            self.hold.spend(policy, at, flag_open=flag)
            if self.hold.glances > before:
                self.counters.hold_glanced += 1
        return changed

    # ---- the addressing claim (brief 473) ----------------------------

    def _claim_refuses(self, policy: Policy, at: float,
                       want: float | None = None) -> bool:
        """Does the claim in force refuse `policy`? BRIEF 493: ends a claim
        whose person has left, and one the claimant out-bids."""
        claim = self.claim
        if claim is None:
            return False
        if self._claim_left(claim, at):
            self._end_claim(at, expired=False)
            return False
        kind = str(getattr(policy, "kind", "") or "")
        if kind in CLAIM_YIELDS:
            return False
        if kind == "follow" and getattr(policy, "who", None) in (None, claim.who):
            return False
        bid = claimant_want(policy) if want is None else float(want)
        if claim.pressure(at) <= bid:
            self._end_claim(at, expired=True)
            return False
        return True

    def _claim_left(self, claim: GazeClaim, at: float) -> bool:
        """BRIEF 493 (3): has a `person.leave` naming him landed since the
        claim? The driver's `room_hold` (brief 386's read), at most every
        `ROOM_RECHECK_S`. Unknown is not a leave. Never raises."""
        room = getattr(self.policy, "room_hold", None)
        if room is None:
            return False
        if claim.room_read_at is not None and \
                at - claim.room_read_at < gaze_policy.ROOM_RECHECK_S:
            return False
        claim.room_read_at = at
        try:
            return room(claim.who, claim.at, at) == gaze_policy.ROOM_LEFT
        except Exception as exc:  # noqa: BLE001 - a read never stops the head
            self.last_error = f"claim room: {type(exc).__name__}: {exc}"
            return False

    def claim_head(self, who: str, *, reason: str, half_life_s: float,
                   yaw_deg: float | None = None, pitch_deg: float = 0.0,
                   now: float | None = None) -> bool:
        """BRIEF 473: claim the head for `who`, for `reason`, until released.

        BRIEF 493: released by what ends it (`release_claim`: the speech end,
        his answer; his leaving, read here), else fading as a pressure with
        `half_life_s` against the next claimant (`GazeClaim.pressure`), on
        THIS relay's clock (a caller's clock may be another one: the
        answerer's is monotonic, this one is wall).

        `Follow(who)` goes in force -- his live track when perception has one
        -- and with `yaw_deg` (where he was LAST SEEN, when no live track has
        him) an `Orient` at that bearing over it, held for one half-life and
        returning to `Follow(who)`, so his face, once it comes, is followed.
        No aside starts while the claim's pressure is above an aside's want.
        The claim is the arbiter's own entry, so the conversation hold (which
        refuses the sound reflex and spends a glance budget) is not asked: a
        look at the person being spoken to is what the hold itself is for.
        Never raises; False when nothing was claimed.
        """
        at = self._clock() if now is None else float(now)
        if reason not in CLAIM_REASONS or not isinstance(who, str) or not who:
            return False
        half_life = max(0.0, float(half_life_s))
        try:
            from .gaze_policy import Follow, Orient

            if self.claim is not None:
                self._end_claim(at, expired=False)
            driver = self.policy
            driver._abandon_aside(at)
            driver.set(Follow(who=who), at)
            orient = None
            if yaw_deg is not None:
                orient = Orient(yaw_deg=float(yaw_deg), pitch_deg=float(pitch_deg),
                                ttl_s=half_life, then=None)
                driver.set(orient, at)
            self.claim = GazeClaim(who=who, reason=reason, at=at,
                                   half_life=half_life, orient=orient)
            driver.claimed_until = self.claim.fades_below(ASIDE_WANT)
            self.counters.claims += 1
            return True
        except Exception as exc:  # noqa: BLE001 - a claim never stops the relay
            self.last_error = f"claim_head: {type(exc).__name__}: {exc}"
            return False

    def release_claim(self, *, now: float | None = None) -> bool:
        """BRIEF 473: the line is over; the head is the policies' again. Never raises."""
        at = self._clock() if now is None else float(now)
        if self.claim is None:
            return False
        try:
            self._end_claim(at, expired=False)
        except Exception as exc:  # noqa: BLE001
            self.last_error = f"release_claim: {type(exc).__name__}: {exc}"
        return True

    def claimed(self, *, now: float | None = None) -> str | None:
        """BRIEF 473: the reason of the claim in force, or None (BRIEF 493:
        in force while its pressure is above an aside's want)."""
        at = self._clock() if now is None else float(now)
        claim = self.claim
        return claim.reason if claim is not None and claim.in_force(at) else None

    def _end_claim(self, at: float, *, expired: bool) -> None:
        claim, self.claim = self.claim, None
        if claim is None:
            return
        self.policy.claimed_until = None
        if expired:
            self.counters.claim_expired += 1
        else:
            self.counters.claim_released += 1
        if claim.orient is not None and self.policy.policy == claim.orient:
            from .gaze_policy import Follow

            #: The last-seen look still in force at the release: his Follow,
            #: which is where its own expiry would have gone.
            self.policy.set(Follow(who=claim.who), at)

    # ---- the conversation hold (task 146 item 1) ---------------------

    def hold_head(self, *, who: str, until: float,
                  now: float | None = None) -> bool:
        """Hold the head on `who` until `until`. True when a NEW episode began.

        Called once per `MomentTask` tick by `social.moment`, which owns both
        halves of the reading: `conversation.state != idle` for WHETHER, and
        `best_focus(present)` for WHOM. Nothing about either is computed here --
        `body/` cannot import `social/` and must not learn its vocabulary.

        `until` is `social.moment.hold_window_s` added to the caller's clock,
        and the caller's clock is this relay's clock in production (both are
        `time.monotonic` through `app.py`). A test that passes one and reads the
        other is the clock-domain crossing this project keeps paying for, so the
        rig drives both from one dial.
        """
        at = self._clock() if now is None else float(now)
        #: **BRIEF 385: ONE ARM PER WINDOW, NEVER WITH THE FLAG CLOSED.** The
        #: flag is the addressing gate's (True OPEN/OPENING, False CLOSED, None
        #: "cannot say" -- the gate not enforcing). Closed refuses the arm
        #: outright. Open and already armed is a REFRESH -- the person and the
        #: expiry move, the episode and its glance do not, and no row is
        #: written -- because `until` is `hold_window_s(level)` and a decayed
        #: level gives a window that has lapsed by the next tick: armed that
        #: way the hold re-armed about once a second (167 arms, 25 releases).
        #: None keeps 146's rule, so a brain with the gate off is unchanged.
        reading = self.conversation_reading()
        if reading is False:
            self.counters.hold_refused_closed += 1
            return False
        if reading is True and self.hold.who is not None:
            self.hold.who = str(who)
            self.hold.until = float(until)
            self.counters.hold_rearms += 1
            return False
        fresh = self.hold.arm(str(who), float(until), at)
        if fresh:
            self._hold_row(row_keys.GAZE_HOLD_ARM, at)
        return fresh

    def conversation_reading(self) -> bool | None:
        """BRIEF 385: the flag as the gate gives it -- True, False or None.

        `conversation_flag` below folds None into False for the head's
        refusals; the hold needs the three, because "closed" refuses an arm
        and "cannot say" keeps 146's rule. Never raises: a reader that raised
        is None.
        """
        if self.conversation is None:
            return None
        try:
            got = self.conversation()
        except Exception:  # noqa: BLE001 - a flag read never stops the head
            return None
        return got if isinstance(got, bool) else None

    def conversation_flag(self) -> bool:
        """BRIEF 378: is the addressing gate's conversation OPEN? Never raises.

        The SAME reader this relay stamps on every frame (`self.conversation`,
        task 356), True only on a True: closed, "cannot say" (the gate not
        enforcing) and a reader that raised are all not open, so a brain with
        the gate off behaves exactly as before 378.
        """
        if self.conversation is None:
            return False
        try:
            return self.conversation() is True
        except Exception:  # noqa: BLE001 - a flag read never stops the head
            return False

    def face_live(self, who: str, *, now: float | None = None) -> bool:
        """BRIEF 378: a live face track on `who`, on this relay's clock. Never raises."""
        at = self._clock() if now is None else float(now)
        try:
            return bool(self.policy.tracking(str(who), at))
        except Exception:  # noqa: BLE001 - a reading never stops the head
            return False

    def conversant(self, *, now: float | None = None) -> str | None:
        """BRIEF 378: the person the conversation is with, as the hold knows it.

        The hold's `who` while it is in force -- `best_focus(present)`, which is
        whom `Follow` follows -- and None otherwise. Asked by an activity that
        stops inside an open conversation, which reverts to this person rather
        than to whatever policy it displaced. Never put on `/health`.
        """
        at = self._clock() if now is None else float(now)
        if self.hold.in_force(at):
            return self.hold.who
        #: BRIEF 385: inside an open window the hold is his until it closes,
        #: even when the level's own expiry has lapsed.
        return self.hold.who if self.conversation_flag() else None

    def _hold_row(self, edge: str, at: float, *, expired: bool | None = None,
                  reason: str = row_keys.GAZE_HOLD_REASON_CONVERSATION,
                  ended: str | None = None) -> None:
        """BRIEF 378: one `body.gaze_hold` row per arm and per release. Never raises.

        No person key, the hold's own rule: the row carries the episode number,
        the window left and the flag, which is what the next read needs to tell
        a hold that covered his pauses from one that did not.
        """
        if self.ledger is None:
            return
        row = {
            row_keys.EVENT: row_keys.BODY_GAZE_HOLD_EVENT,
            row_keys.GAZE_HOLD_EDGE: edge,
            row_keys.GAZE_HOLD_EPISODE: self.hold.episodes,
            row_keys.GAZE_HOLD_LEFT_S: (
                None if self.hold.until is None
                else round(max(0.0, self.hold.until - at), 3)),
            row_keys.GAZE_HOLD_EXPIRED: expired,
            row_keys.GAZE_HOLD_FLAG: self.conversation_flag(),
            row_keys.GAZE_HOLD_GLANCES: self.hold.glances,
            row_keys.GAZE_HOLD_REASON: reason,
            row_keys.GAZE_HOLD_ENDED: ended,
        }
        try:
            self.ledger(row)
            self.counters.hold_rows += 1
        except Exception:  # noqa: BLE001 - a row never stops the relay
            self.counters.hold_row_errors += 1
            self._log_once("hold:row", logging.ERROR,
                           "gaze relay: a hold row could not be written")

    # ---- the closer look (brief 651) --------------------------------

    def hold_look(self, *, label: str, kind: str, yaw_deg: float,
                  pitch_deg: float, ttl_ms: int, now: float | None = None) -> bool:
        """BRIEF 651: turn the head to `(yaw_deg, pitch_deg)` and HOLD it there.

        One `gaze.hold` (contract 4.10.3) to the body, sent once on the edge
        (`perception.gaze.build_hold`'s rule: a hold re-sent would refresh its
        TTL), and from here until `release_look` no other gaze frame leaves
        this relay and `set_policy` refuses. A second arm re-aims the one hold.
        `ttl_ms` is the caller's own deadline (see the block above). True when
        the frame reached a robot queue. Never raises.
        """
        at = self._clock() if now is None else float(now)
        try:
            frame = v2.build_gaze_hold(yaw_deg=float(yaw_deg),
                                       pitch_deg=float(pitch_deg),
                                       ttl_ms=max(1, int(ttl_ms)))
            fresh = self.look is None
            self.look = LookHold(label=str(label), kind=str(kind),
                                 yaw_deg=float(yaw_deg), pitch_deg=float(pitch_deg),
                                 at=at)
            if fresh:
                self.counters.look_holds += 1
                self._hold_row(row_keys.GAZE_HOLD_ARM, at,
                               reason=row_keys.GAZE_HOLD_REASON_LOOK)
            return self._push(frame, at, own=True) > 0
        except Exception as exc:  # noqa: BLE001 - a look never stops the relay
            self.last_error = f"hold_look: {type(exc).__name__}: {exc}"
            return False

    def release_look(self, *, ended: str, now: float | None = None) -> bool:
        """BRIEF 651: let the closer look go, on the event that ended it.

        `ended` is one of `LOOK_ENDS`. Idempotent: False when no look stood,
        so a caller's `finally` after an earlier release writes nothing. The
        body is sent the hold's release (4.10.3's fourth shape), and the
        policy's and perception's next frames take the head back. Never raises.
        """
        at = self._clock() if now is None else float(now)
        if self.look is None:
            return False
        self.look = None
        self.counters.look_releases += 1
        why = ended if ended in LOOK_ENDS else LOOK_ENDED_FAILED
        self._hold_row(row_keys.GAZE_HOLD_RELEASE, at, expired=False,
                       reason=row_keys.GAZE_HOLD_REASON_LOOK, ended=why)
        try:
            self._push(v2.build_gaze_hold_release(), at, own=True)
        except Exception as exc:  # noqa: BLE001
            self.last_error = f"release_look: {type(exc).__name__}: {exc}"
        return True

    def looking(self) -> LookHold | None:
        """BRIEF 651: the closer look in force, or None."""
        return self.look

    def release_head(self, *, now: float | None = None) -> None:
        """Let the head go. Idempotent; called every tick the hold is not armed.

        Explicit rather than only by expiry, because the social layer can know
        the hold is over before the clock does: a person who left the roster has
        no `best_focus` to hold onto, and waiting out their decay would hold the
        head on an empty chair.
        """
        at = self._clock() if now is None else float(now)
        #: BRIEF 378: a row on the EDGE only -- this is called every tick the
        #: hold is not armed, and a row per call would be a sampler.
        was = self.hold.who is not None
        expired = was and not self.hold.in_force(at)
        if was:
            self._hold_row(row_keys.GAZE_HOLD_RELEASE, at, expired=expired)
        self.hold.release()

    # ---- item 3: which silence, and whether it is reaching the body ----

    def _reach_counts(self) -> dict[str, int]:
        """The five counters the window is taken over, from their two owners.

        `passed` and `policy_dropped` are the POLICY's decision; `delivered`,
        `dropped` and `no_client` are the socket's. They are gathered here
        rather than read in two places, because the reading that matters is the
        pair -- "the knob is on AND frames are reaching the body" -- and a
        reader who has to fetch the two halves from two surfaces is the reader
        section 0.1 describes.
        """
        counts = getattr(self.policy, "counts", None)
        return {
            "passed": int(getattr(counts, "passed", 0) or 0),
            "policy_dropped": self.counters.policy_dropped,
            "delivered": self.counters.delivered,
            "dropped": self.counters.dropped,
            "no_client": self.counters.no_client,
        }

    def _note_condition(self, condition: str, detail: str, at: float) -> None:
        """Settle the condition and write the row if it changed. Never raises.

        ONE row per transition, at `FEED_LEVELS`'s level for the condition
        entered, and NOT through `_log_once`: `_log_once` is keyed on a reason
        and fires once per brain lifetime, which is exactly the behaviour that
        made twelve minutes of silence produce no line. A transition is a rare
        event by construction (`CONDITION_DWELL_S`) and each one is worth a
        line every time it happens.
        """
        quiet = self.feed.boot_ended_by is None
        owed = self.feed.observe(condition, detail, at)
        if quiet and self.feed.boot_ended_by == "frame":
            self._end_quiet_error()
        if not owed:
            return
        counts = self._reach_counts()
        log.log(FEED_LEVELS.get(condition, logging.WARNING),
                "gaze feed: %s -- %s (%s). policy %s, passed %d / dropped %d, "
                "delivered %d / queue-dropped %d / no-client %d, "
                "%d transition(s), %d flap(s) not logged",
                condition, FEED_WHY.get(condition, "?"), detail or self.path,
                getattr(getattr(self.policy, "policy", None), "kind", "?"),
                counts["passed"], counts["policy_dropped"], counts["delivered"],
                counts["dropped"], counts["no_client"],
                self.feed.transitions, self.feed.flaps)

    def _end_quiet_error(self) -> None:
        """BRIEF 393: the boot quiet ended on a fresh document; forget its error.

        Only the error the quiet itself held is cleared -- `last_error` equal
        to what was written while the quiet held -- so an error from anything
        else (a policy tick, a raised read) is left standing. The text is kept
        on `feed.boot.cleared_error`, so the clearing is a reading and not a
        disappearance.
        """
        held, self._quiet_error = self._quiet_error, None
        if held is not None and self.last_error == held:
            self.last_error = None
            self.feed.boot_cleared_error = held

    def _reach_verdict(self, at: float) -> tuple[str, bool]:
        """What the pair adds up to, and whether a face is reaching the body.

        `reaching` is a LIVE sample and not a latch: a perception face target
        DELIVERED to at least one robot client within `horizon_ms`, which is
        the window the producer itself declared that measurement good for and
        the window the body holds it over. Synthetic explore targets are
        excluded by construction -- `_poll_document` is the only writer of
        `last_face_delivered_at` and it writes it only for a frame that came
        out of the document.

        THE READING THIS EXISTS FOR is `relaying` with `reaching` False, which
        is section 0.1 exactly: frames arriving, the knob on, and the policy
        dropping every one of them. Nothing in this system could say it.

        IT IS BUILT ON THE **SETTLED** CONDITION and so it lags a change by at
        most `CONDITION_DWELL_S`. One source of truth rather than two is worth
        1.5 s on a surface whose reader is a person, and the lag is not hidden:
        `feed.observed` carries the instantaneous reading and `feed.settling`
        is true exactly while the two differ.
        """
        age_ms = (None if self.last_face_delivered_at is None
                  else (at - self.last_face_delivered_at) * 1000.0)
        reaching = age_ms is not None and age_ms <= self.horizon_ms
        condition = self.feed.condition
        if condition is None or condition not in FEED_HARMLESS:
            return REACH_NO_FEED, reaching
        #: BRIEF 469 (4): the head follows when Follow frames were delivered
        #: inside the horizon, whichever of them carried it there.
        if self._named_follow() and self.last_follow_delivered_at is not None \
                and (at - self.last_follow_delivered_at) * 1000.0 <= self.horizon_ms:
            return REACH_FOLLOWING, True
        if condition == FEED_IDLE:
            return REACH_IDLE, reaching
        if reaching:
            return REACH_REACHING, True
        if self.last_no_client_at is not None and \
                (at - self.last_no_client_at) * 1000.0 <= self.horizon_ms:
            return REACH_NO_CLIENT, False
        return REACH_WITHHELD, False

    def _poll_document(self, at: float) -> int:
        """The document half of a poll: read, refuse or relay, advance."""
        try:
            document = self.read_document(now=at, raw=self._held)
        except DocumentError as exc:
            setattr(self.counters, exc.reason, getattr(self.counters, exc.reason) + 1)
            self.last_refusal = exc.reason
            # TASK 149 ITEM 3. `seen` is what separates the two absences and it
            # is sticky by design: a document this brain has read once and can
            # no longer find was DELETED, which is a different fault from one
            # that was never there.
            if exc.reason == "absent":
                condition = FEED_VANISHED if self.seen else FEED_UNARMED
            elif exc.reason == "stale":
                condition = FEED_STALE
            elif exc.reason == "stopped":
                condition = FEED_STOPPED
            else:
                condition = FEED_FAULTED
            self._note_condition(condition, exc.detail, at)
            if exc.reason == "stopped":
                # BRIEF 393: no `last_error` and no WARNING -- nothing failed.
                # Once per stop, and it re-arms the warnings exactly as the
                # document going away does, so a producer that comes back and
                # then really goes stale says so.
                if self._present:
                    self._present = False
                    self._logged -= {"relaying", "document:stale",
                                     "document:malformed", "gap", "dropped"}
                    log.info("gaze relay: %s; nothing is being relayed", exc.detail)
            elif exc.reason != "absent":
                self.last_error = str(exc)
                if self.feed.boot_ended_by is None:
                    # BRIEF 393: written while the boot quiet holds, so it is
                    # the OUTGOING producer's document (391's "8860 ms" sat on
                    # `/health` for a whole life). Cleared when the quiet ends
                    # on a frame -- see `_note_condition`.
                    self._quiet_error = self.last_error
                #: BRIEF 390: and the once-per-life line waits for the boot
                #: quiet too, or it would be the same stale said a second way.
                #: BRIEF 487: and a STALE waits for the settled condition, the
                #: dwell the feed applies: one document past the horizon and
                #: fresh again inside `CONDITION_DWELL_S` is a flap (counted
                #: in `feed.flaps`), and this line was the one path that
                #: wrote it at WARNING -- the first flap of every life, which
                #: is how two boots running each read W1 ("544 ms", "789 ms").
                settled = exc.reason != "stale" or self.feed.condition == FEED_STALE
                if self.feed.boot_ended_by is not None and settled:
                    self._log_once(f"document:{exc.reason}", logging.WARNING,
                                   "gaze relay: %s (%s)", exc.reason, exc.detail)
            elif self._present:
                # It was there and now it is not: perception stopped, or its
                # tmpfs was cleaned. Worth exactly one line -- and it is the
                # ONE transition that re-arms the warnings below, so a producer
                # that comes back says so once and a document that merely flaps
                # fresh/stale at the poll rate does not write 16 lines a second.
                self._present = False
                self._logged -= {"relaying", "document:stale", "document:malformed",
                                 "gap", "dropped"}
                log.info("gaze relay: the document at %s is gone; nothing is "
                         "being relayed", self.path)
            return 0
        except Exception as exc:  # noqa: BLE001 - a poll never takes the loop down
            self.counters.unreadable += 1
            self.last_error = f"{type(exc).__name__}: {exc}"
            self._note_condition(FEED_FAULTED, f"{type(exc).__name__}: {exc}", at)
            self._log_once("document:exception", logging.ERROR,
                           "gaze relay: reading %s raised", self.path)
            return 0

        self.counters.documents += 1
        self.last_refusal = None
        self.seen = True
        self._present = True
        self._log_once("relaying", logging.INFO,
                       "gaze relay: relaying %s onto /robot session %r "
                       "(poll %.1f Hz, horizon %d ms)",
                       self.path, self.session_id, 1.0 / self.poll_period_s,
                       self.horizon_ms)

        doc_seq = int(document["seq"])
        frames: list[dict[str, Any]] = list(document["frames"])
        # TASK 149 ITEM 3, AND IT IS READ OFF THE DOCUMENT'S NEWEST FRAME. A
        # fresh document whose newest frame commands nothing is "nobody is in
        # frame" -- the harmless case, which before item 2 had no appearance of
        # its own at all because there was no document to look at. No frames at
        # all is the same answer: a producer that has started and seen nobody.
        self._note_condition(
            FEED_RELAYING if (frames and commanding(frames[-1].get("frame")))
            else FEED_IDLE,
            f"seq {doc_seq}, {len(frames)} frame(s) held", at)
        if not frames:
            self.counters.unchanged += 1
            return 0
        first_seq = int(frames[0]["seq"])

        if self.cursor == 0:
            # THE FIRST DOCUMENT OF THIS BRAIN'S LIFE. The document holds up to
            # sixteen frames, about 2.9 s of history at 5.5 Hz, and none of it
            # is ours: a relay that joins a running stream must command the
            # CURRENT target, not replay three seconds of head positions into a
            # robot the instant the brain comes up. It joins at the newest
            # frame. Nothing is lost by it -- the shapes overwrite one another
            # in order, so the end state of a replay is the newest frame and
            # the newest frame is what is sent -- and a 16-frame burst on every
            # brain start is not paid for a state that is the same either way.
            self._join_at_newest(doc_seq, len(frames), "a brain start")
        elif doc_seq < self.cursor:
            # The producer restarted: its `seq` is monotonic WITHIN a process
            # (`GazeDocument`'s docstring) and nothing carries across one.
            # Without this branch the cursor would sit for ever above every
            # `seq` the new producer will write, and the feed would be silently
            # dead until the next brain restart -- the failure with no surface.
            self.counters.rewinds += 1
            log.warning("gaze relay: the document seq went backwards (%d after "
                        "%d): perception restarted. Rejoining at the newest "
                        "frame.", doc_seq, self.cursor)
            self._join_at_newest(doc_seq, len(frames), "a producer restart")
        elif first_seq > self.cursor + 1:
            missed = first_seq - self.cursor - 1
            self.counters.gaps += 1
            self.counters.gap_frames += missed
            # A missed TARGET costs nothing (invariant 18, and the next one is
            # 181 ms away). A missed HOLD or RELEASE is a behaviour change --
            # and this relay cannot tell which it missed, only that it did,
            # which is why the count exists at all.
            # Throttled like the rest, and this one was found by the test for
            # the case beside it: a relay that is steadily a little behind
            # would otherwise write one WARNING per poll -- sixteen lines a
            # second, which is `presence.py`'s 624 MB again. The first gap
            # says it happened; `gaps` and `gap_frames` carry the rest.
            self._log_once("gap", logging.WARNING,
                           "gaze relay: %d frame(s) were written and never "
                           "seen (seq %d..%d); a missed hold or release is a "
                           "behaviour change. Further gaps are counted in "
                           "gaps/gap_frames and not logged.",
                           missed, self.cursor + 1, first_seq - 1)

        new = [e for e in frames if int(e["seq"]) > self.cursor]
        if not new:
            self.counters.unchanged += 1
            self.cursor = max(self.cursor, doc_seq)
            return 0
        self.counters.frames_new += len(new)
        if len(new) > self.max_frames_per_poll:
            over = len(new) - self.max_frames_per_poll
            self.counters.over_bound += over
            self._log_once("over_bound", logging.WARNING,
                           "gaze relay: a poll found %d new frames, past the "
                           "%d bound; the oldest %d are dropped",
                           len(new), self.max_frames_per_poll, over)
            new = new[-self.max_frames_per_poll:]

        pushed = 0
        for entry in new:
            frame = entry.get("frame")
            if self._refuse(frame):
                continue
            # The policy sees a frame only after both gates: a refused frame
            # is not a face the policy may remember a bearing from.
            try:
                frame = self.policy.on_frame(frame, at)
            except Exception as exc:  # noqa: BLE001 - fail OPEN to today's relay
                self.last_error = f"policy: {type(exc).__name__}: {exc}"
                self._log_once("policy:frame", logging.ERROR,
                               "gaze relay: the gaze policy raised on a frame; "
                               "relaying it unfiltered")
            if frame is None:
                self.counters.policy_dropped += 1
                continue
            queued = self._push(frame, at)
            if isinstance(frame.get("target"), dict):
                self.last_face_push_at = at
                if queued:
                    # THE ONLY WRITER of this instant, and it is inside the
                    # document branch on purpose: a synthetic explore target
                    # the relay made itself must never read as a face reaching
                    # the body. Same rule `last_face_push_at` already states.
                    self.last_face_delivered_at = at
            pushed += 1
        # The cursor advances past everything in this document, refusals
        # included: a frame this relay refused must never be retried on the
        # next poll, or one bad frame is a permanent, silent 30 Hz of refusals.
        self.cursor = max(self.cursor, doc_seq)
        return pushed

    def _push(self, frame: Frame, at: float, *, own: bool = False) -> int:
        """Hand one frame to the hub. Returns the number of client queues that
        took it, which is the only thing that makes `delivered` a reading --
        see `_reach_verdict`: pushed is not delivered.

        **TASK 210 RULING 2: THIS IS THE COMMAND CADENCE**, so this is where
        the target the pose rows are stamped with is recorded. It is taken
        BEFORE the broadcast's outcome is known and kept whatever that outcome
        is, on purpose: `who` on a pose row answers "what was the head being
        told to look at", and a frame the hub dropped was still commanded. The
        reading that says it arrived is `delivered`, one field over, and
        conflating the two would make a dropped frame look like a head that
        was never aimed.

        BRIEF 651: while a closer look stands this is where every other gaze
        frame stops -- the one door to the head, so perception's faces and
        holds and every policy's target are withheld here and counted. `own`
        is the look's own hold and release.
        """
        if self.look is not None and not own:
            self.counters.look_withheld += 1
            return 0
        self._note_target(frame, at)
        if self.conversation is not None:
            frame = stamp_conversation(frame, self.conversation)
            self.conversation_stamped += 1
            self.last_conversation = frame.get(CONVERSATION_FIELD)
        queued, dropped = self.hub.broadcast_robot(self.session_id, frame)
        if self.conversation is not None:
            self._flag_taken(frame.get(CONVERSATION_FIELD), queued, at)
        self.counters.pushed += 1
        self.counters.delivered += queued
        self.counters.dropped += dropped
        self.last_push_at = at
        if queued:
            self.last_delivered_at = at
            if isinstance(frame.get("target"), dict) and self._named_follow():
                self.last_follow_delivered_at = at
        if queued == 0 and dropped == 0:
            self.counters.no_client += 1
            self.last_no_client_at = at
        elif dropped:
            self._log_once("dropped", logging.WARNING,
                           "gaze relay: a robot queue is full; gaze frames "
                           "are being dropped (they are lossy by "
                           "declaration and no run is aborted for one)")
        return queued

    def _note_target(self, frame: Frame, at: float) -> None:
        """Record `(who, policy kind, at)` for `body_pose`'s stamp. TASK 210.

        **THE FRAME'S `who` FIRST, THE POLICY'S SECOND, AND THE TWO ARE NOT
        THE SAME QUESTION.** The frame's who is where the head is being sent
        on THIS command; the policy's is who the policy is about, which under
        `Explore` is nobody and under a stale `Follow` can name a person no
        frame has carried for seconds. The pose row wants the first, so a
        latency joined on it reads when the head was aimed at him; the policy
        kind rides beside it so an `explore` sweep that happens to pass him is
        not read as a look, which is the whole of why the kind is a key.

        Never raises: it is called on the push path and a stamp that could
        stop a gaze frame would be a far worse fault than a blank `who`.
        """
        try:
            who = gaze_policy.frame_who(frame)
            if not who:
                policy_who = getattr(self.policy.policy, "who", None)
                who = policy_who if isinstance(policy_who, str) and policy_who else None
            kind = str(getattr(self.policy.policy, "kind", "") or "") or None
            self.last_target = (who, kind, at)
        except Exception as exc:  # noqa: BLE001 - a stamp never stops a frame
            self.target_errors += 1
            self.last_error = f"target: {type(exc).__name__}: {exc}"
            self._log_once("target:note", logging.ERROR,
                           "gaze relay: the pose-row target could not be noted")

    def gaze_target(self) -> tuple[str | None, str | None, float | None]:
        """`(who, policy kind, at)` of the last command. `BodyTelemetry` asks.

        A plain tuple and not the `Policy` object, so the telemetry has no
        opinion about the relay's types and the pose row cannot grow a field
        by somebody adding one to `Policy`.

        **TASK 224 STEP 6: THE KIND IS LIVE AND THE LATCH IS VALIDATED, BECAUSE
        A LATCH READ UNDER ANOTHER POLICY IS A MEASUREMENT OF THE PAST WEARING
        THE PRESENT'S CLOTHES.** `last_target` is written ONLY inside `_push`,
        so under a `Follow` or a `Glance` that pushes nothing -- which is the
        whole of the fault brief 224 fixes, a policy naming somebody no frame
        could match -- the row went on reporting the previous `explore` stamp
        as if it were current: 166 of 195 `explore` rows sat outside the two
        windows explore was actually in force, at a mean age of 154.5 s and a
        max of 336.9 s. A reader joining a latency on that `who` read it as
        "the head was aimed at him then", and nothing on the row said
        otherwise.

        So the kind is read LIVE off the policy in force (the read
        `_drop_watch` already takes), and the latch is used for `who` and the
        instant only while it belongs to the policy now in force:

        * a latched kind that is not the live kind is from a previous policy;
        * a live policy that NAMES somebody, against a latch about somebody
          else, is a `Follow(A)` replaced by a `Follow(B)` with no push since.

        Either way the answer is the live policy's own `who` with **`None` for
        the instant** -- "this policy is in force and has aimed the head at
        nobody yet", which is a different sentence from any stamp and is what
        the pose row could not say before.

        **THE FRAME'S `who` IS STILL PREFERRED WHERE THE LATCH IS GOOD**, and
        that is deliberate rather than an oversight of the simpler fix: under
        `Explore` and under `FOLLOW_ANY` the policy names nobody while the
        frames name Ryan, so returning the policy's `who` unconditionally
        would blank the one field the 2026-10-13 reading found useful on every
        ordinary row. The validation above is only ever allowed to REJECT a
        latch, never to replace a good one.
        """
        who, kind, at = self.last_target
        try:
            policy = self.policy.policy
            live_kind = str(getattr(policy, "kind", "") or "") or None
            live_who = getattr(policy, "who", None)
            live_who = live_who if isinstance(live_who, str) and live_who else None
        except Exception as exc:  # noqa: BLE001 - an instrument never raises here
            self.target_errors += 1
            self.last_error = f"gaze_target: {type(exc).__name__}: {exc}"
            return who, kind, at
        stale = kind != live_kind or (live_who is not None and who != live_who)
        if stale:
            return live_who, live_kind, None
        return who, live_kind, at

    def _named_follow(self) -> bool:
        """BRIEF 469 (4): is a `Follow` naming somebody in force? Never raises."""
        try:
            policy = self.policy.policy
        except Exception:  # noqa: BLE001 - an instrument never raises here
            return False
        who = getattr(policy, "who", None)
        return (getattr(policy, "kind", None) == "follow"
                and isinstance(who, str) and bool(who))

    def note_pose(self, yaw_deg: float | None, pitch_deg: float | None,
                  moving: bool, at: float) -> None:
        """BRIEF 469: one body pose, handed to the policy for MOVE, THEN LOOK's
        settle edge. `BodyTelemetry.on_pose` is the caller. Never raises."""
        try:
            self.policy.note_pose(yaw_deg, pitch_deg, bool(moving), float(at))
        except Exception as exc:  # noqa: BLE001 - a pose never stops the head
            self.last_error = f"note_pose: {type(exc).__name__}: {exc}"
            self._log_once("policy:pose", logging.ERROR,
                           "gaze relay: the gaze policy raised on a pose")

    def _join_at_newest(self, doc_seq: int, held: int, why: str) -> None:
        """Take the newest frame and count the backlog behind it as skipped.

        Used at a brain start and after a producer restart. It is the same
        decision both times: the frames this relay has never been responsible
        for are not replayed at a robot, they are counted.
        """
        skipped = max(0, held - 1)
        self.cursor = doc_seq - 1
        if skipped:
            self.counters.backlog_skipped += skipped
            log.info("gaze relay: joining the stream at seq %d after %s; the "
                     "%d frame(s) of backlog behind it are not replayed",
                     doc_seq, why, skipped)

    # ---- the flag alone (task 363) ------------------------------------

    def _robot_connected(self) -> bool:
        clients = getattr(self.hub, "clients", None)
        if not callable(clients):
            return True  # a hub double without the reader: the broadcast says
        return any(getattr(c, "kind", None) == "robot"
                   for c in clients(self.session_id))

    def _flag_taken(self, value: Any, queued: int, at: float) -> None:
        if queued:
            self._flag_said = value
            self._flag_said_at = at
        else:
            self._flag_said = _UNSAID

    def _flag_beat(self, at: float) -> None:
        """The flag ALONE, on its edge or its heartbeat. Never raises.

        Silent with no relay bound (`conversation` None) and with no robot
        client: nothing is broadcast and nothing is counted, and the next
        client hears the flag on its first poll (its body reset to UNKNOWN on
        `link_up`). Not `_push`: a flag is not a gaze command, so no gaze
        counter, `last_push_at`, target note or row moves.
        """
        if self.conversation is None:
            return
        try:
            if not self._robot_connected():
                self._flag_said = _UNSAID
                return
            frame = stamp_conversation({}, self.conversation)
            value = frame[CONVERSATION_FIELD]
            said_at = self._flag_said_at
            due = (self._flag_said is _UNSAID or value != self._flag_said
                   or said_at is None or at < said_at
                   or at - said_at >= self.flag_heartbeat_s)
            if not due:
                return
            frame = v2.build_conversation(value)
            v2.validate_out(frame)
            queued, _dropped = self.hub.broadcast_robot(self.session_id, frame)
            self.flag_only_sent += 1
            self.flag_last_sent_at = at
            self._flag_taken(value, queued, at)
        except Exception as exc:  # noqa: BLE001 - a flag never stops the relay
            self.last_error = f"flag: {type(exc).__name__}: {exc}"
            self._log_once("flag", logging.ERROR,
                           "gaze relay: the conversation flag could not be sent")

    def _refuse(self, frame: Any) -> bool:
        """True when the frame must not be sent, counted by cause."""
        fault = check_gaze_frame(frame)
        if fault is not None:
            if isinstance(frame, dict) and frame.get("type") != RELAYED_TYPE:
                self.counters.refused_type += 1
            else:
                self.counters.refused_shape += 1
            self.last_refusal = fault
            self._log_once(f"shape:{fault[:40]}", logging.WARNING,
                           "gaze relay: refusing a frame: %s", fault)
            return True
        try:
            # The frozen document, when the validator exists at all. See the
            # module header: on a brain without `jsonschema` this returns
            # having looked at nothing, which is why it is not the only gate.
            v2.validate_out(frame)
        except Exception as exc:  # noqa: BLE001
            self.counters.refused_schema += 1
            self.last_refusal = f"schema: {exc}"
            self._log_once("schema", logging.ERROR,
                           "gaze relay: a frame passed this relay's own check "
                           "and FAILED the frozen v2 schema -- the check has "
                           "drifted from the contract: %s", exc)
            return True
        return False

    def _log_once(self, key: str, level: int, message: str, *args: Any) -> None:
        if key in self._logged:
            return
        self._logged.add(key)
        log.log(level, message, *args)

    # ---- the loop ----------------------------------------------------

    async def run(self) -> None:
        """Poll for ever. Cancellation is the only way out, and it is instant.

        The body of the loop is a dict walk, and the waits are the document
        read (BRIEF 573: on the relay's own worker thread, awaited at most one
        period) and an `asyncio.sleep`, so a cancel lands in one of the two
        waits or between two statements. **Nothing here is waited on
        synchronously**: a cancel never joins the worker (a read in flight
        finishes there and is dropped), which is what keeps task 36 Part A's
        0.2 s stop a 0.2 s stop.
        """
        loop = asyncio.get_running_loop()
        try:
            while True:
                began = loop.time()
                if await self._read_ahead():
                    try:
                        self.poll()
                    except Exception:  # noqa: BLE001 - `poll` already swallows
                        log.exception("gaze relay: the poll raised; continuing")
                await asyncio.sleep(max(0.0, self.poll_period_s - (loop.time() - began)))
        finally:
            self._held = None
            self._reading = None

    async def _read_ahead(self) -> bool:
        """BRIEF 573: the document read OFF the loop, held for the tick.

        The read runs on the relay's own worker thread and is awaited at most
        one poll period, so the loop runs everything else while it is in
        progress. A read that is not back in that time is left in flight and
        the tick acts on the LAST value held (a document whose `ts` ages
        toward `stale` exactly as a fresh read of an unchanged file would);
        nothing inside the tick waits on it. False until a first read is
        held: the tick has nothing to act on."""
        if self._reading is None:
            self._reading = asyncio.ensure_future(
                awaited_on_own_thread(READER_THREAD, self._read_raw))
        reading = self._reading
        done, _ = await asyncio.wait({reading}, timeout=self.poll_period_s)
        if reading in done:
            self._reading = None
            try:
                self._held = reading.result()
            except Exception as exc:  # noqa: BLE001 - `_read_raw` never raises
                self._held = DocumentError("unreadable", f"{type(exc).__name__}: {exc}")
        return self._held is not None

    def start(self) -> asyncio.Task[None]:
        """Create the poll task on the running loop. Idempotent."""
        if self._task is None or self._task.done():
            self._task = asyncio.get_running_loop().create_task(
                self.run(), name="gaze-relay")
            log.info("gaze relay: polling %s at %.1f Hz for session %r",
                     self.path, 1.0 / self.poll_period_s, self.session_id)
        return self._task

    async def stop(self) -> None:
        """Cancel the poll task and join it. Always returns; never waits.

        Task 36 Part A.2's rule at this seam: the brain's teardown runs under
        ONE deadline and every step in it must return. This one cancels a task
        whose only await is a sleep, so the join is a loop turn.
        """
        task, self._task = self._task, None
        if task is None or task.done():
            return
        task.cancel()
        try:
            await task
        except (asyncio.CancelledError, Exception):  # noqa: BLE001
            pass

    # ---- what a reader sees ------------------------------------------

    #: EVERY TOP-LEVEL KEY `snapshot()` PUBLISHES, DECLARED. It is here rather
    #: than in the test because this is the file whoever adds a key is already
    #: editing: the dict literal is twenty lines down, and the note below is
    #: the thing that has to be read before a key goes into it.
    #: `tests/rules/test_body_gaze_relay.py` pins the live key set against this
    #: set TWO-SIDEDLY -- `actual - DECLARED` and `DECLARED - actual`, the shape
    #: `tools/pytest_clock_shift.py:189-190` uses -- so a new key reds HERE,
    #: where the reason can be written down, and a key that DISAPPEARS reds too.
    #: Nothing inside `snapshot()` reads this set; if it ever did, the pin would
    #: be an expectation computed by the code under test and would stop being an
    #: instrument.
    #:
    #: **WHY A KEY-SET PIN AND NOT A GREP.** gx10-2's view detector read a yaw
    #: key off this snapshot that does not exist under any spelling, so half of
    #: it returned `None` on every real tick and was inert in production while
    #: its tests passed -- its own `_Relay` double supplied the key, a test
    #: double as a second speller. Scanning this file's TEXT for the spellings
    #: would green on a rename and red on the word in a comment; only the live
    #: key set tracks the invariant.
    #:
    #: **THE FRAME NOTE, FOR WHOEVER ADDS THE NEXT KEY. DO NOT PUBLISH A HEAD
    #: POSE HERE WITHOUT RECONCILING THE FRAME.** An object's `bearing_deg` is
    #: in `IDENTITY_TF` = `head_camera` (`perception/src/perception/room.py:182`;
    #: stated for objects at `perception/src/perception/objects.py:69`) -- the
    #: camera's own optical frame, which rides ON the head. A bearing is
    #: therefore ALREADY measured from where the robot is looking, while an
    #: object row's `yaw_deg` is `head.yaw_deg - bearing` in `BODY_FRAME`.
    #: **Subtracting a head pose from a head_camera bearing is two frames in one
    #: subtraction** and the result is neither. This pin reds on a new key, so
    #: whoever adds a head pose to this snapshot lands here and has to say which
    #: frame it is in and what a consumer may subtract it from -- rather than a
    #: consumer finding it and taking the difference.
    #:
    #: LIMIT, STATED: the pin is EXACT at the TOP LEVEL (and over
    #: `policy.counts`, which this relay nests). A head pose added deeper inside
    #: `feed`, `reaching` or `hold` is NOT caught by the exact arm -- the
    #: companion assertion that no key path anywhere in the tree is head-pose
    #: shaped covers that, and it in turn greens on a rename. Neither arm is
    #: complete; between them, a head pose has to be both nested AND renamed to
    #: get in silently.
    SNAPSHOT_KEYS: ClassVar[frozenset[str]] = frozenset({
        "conversation",
        "counters",
        "cursor",
        "feed",
        "flag_last_sent_age_s",
        "flag_only_sent",
        "hold",
        "horizon_ms",
        "last_error",
        "last_hold_refusal",
        "last_push_age_s",
        "last_refusal",
        "look_hold",
        "max_per_poll",
        "path",
        "path_source",
        "policy",
        "poll_hz",
        "reaching",
        "running",
        "schema",
        "seen",
        "session_id",
    })

    def snapshot(self, *, now: float | None = None) -> dict[str, Any]:
        """`/health`'s `body.gaze_relay`. See the module header's three states.

        `schema` is not decoration: it says whether the second of the two gates
        can run in THIS process. False means the frames were checked once, by
        this module's own structural gate, because `jsonschema` is a dev
        dependency and is not installed here.
        """
        at = self._clock() if now is None else float(now)
        verdict, reaching = self._reach_verdict(at)
        return {
            "path": str(self.path),
            "path_source": self.path_source,
            "running": self._task is not None and not self._task.done(),
            "poll_hz": round(1.0 / self.poll_period_s, 3),
            "max_per_poll": self.max_frames_per_poll,
            "horizon_ms": self.horizon_ms,
            "schema": v2.schema_available(),
            "session_id": self.session_id,
            "seen": self.seen,
            "cursor": self.cursor,
            "last_push_age_s": (None if self.last_push_at is None
                                else round(max(0.0, at - self.last_push_at), 3)),
            "last_refusal": self.last_refusal,
            "last_error": self.last_error,
            "counters": self.counters.as_dict(),
            #: TASK 363: beside `counters.pushed`, so a read can tell a resting
            #: robot whose mode is arriving from one whose relay is silent.
            "flag_only_sent": self.flag_only_sent,
            "flag_last_sent_age_s": (
                None if self.flag_last_sent_at is None
                else round(max(0.0, at - self.flag_last_sent_at), 3)),
            #: TASK 356: the conversation bit every pushed frame carries.
            "conversation": {
                "bound": self.conversation is not None,
                "stamped": self.conversation_stamped,
                "last": self.last_conversation,
            },
            #: TASK 149 ITEM 3, THE FIRST HALF: which of the six conditions
            #: this feed is in, in a word and in a sentence, with every
            #: condition's entry count as the denominator.
            "feed": self.feed.snapshot(at),
            #: AND THE SECOND HALF: what the counter pair adds up to. `verdict`
            #: is derived from the fields printed beside it and cannot
            #: contradict them -- the numbers are the reading and this is the
            #: label on it, never the other way round.
            "reaching": {
                "verdict": verdict,
                "why": REACH_WHY[verdict],
                "body": reaching,
                "window_ms": self.horizon_ms,
                "last_delivery_age_s": (
                    None if self.last_delivered_at is None
                    else round(max(0.0, at - self.last_delivered_at), 3)),
                "last_face_delivery_age_s": (
                    None if self.last_face_delivered_at is None
                    else round(max(0.0, at - self.last_face_delivered_at), 3)),
                "pair": self.reach.snapshot(at, self._reach_counts()),
                #: TASK 168 ITEM 2: the drop STATE beside the window, so a
                #: reader of `/health` can see what the rows will say. NO
                #: PERSON KEY -- `hold`'s reason below. `dropping: null` is
                #: "no frame has been offered yet" and is not False.
                "dropping": self.drop.snapshot(at),
                #: TASK 242: the OPEN aside window beside the durable rows,
                #: `pair`'s own arrangement -- the rows answer "what was it
                #: doing last night" and this answers "what is it doing now",
                #: and a reader needs both. `null` when no window length was
                #: handed down, which says the feature is inert rather than
                #: quiet.
                "asides": (None if self.asides is None
                           else self.asides.snapshot(at, self._aside_counts())),
            },
            "policy": self.policy.snapshot(at=at),
            #: TASK 146 ITEM 1. `hold.snapshot` carries NO PERSON KEY -- the
            #: hold's `who` is held only to tell one episode from the next, and
            #: `/health` is embedded whole into `GET /api/health` and printed in
            #: the console's Raw card (results 146 section 1.1), so a key put
            #: here is a key on a page.
            "hold": self.hold.snapshot(at),
            "last_hold_refusal": self.last_hold_refusal,
            #: BRIEF 651: the closer look in force (label, kind, held_s) or null.
            "look_hold": None if self.look is None else self.look.snapshot(at),
        }


__all__ = [
    "CONDITION_DWELL_S",
    "DEFAULT_TARGET_TTL_MS",
    "LEDGER_SOURCE",
    "DOCUMENT_FIELDS",
    "DOCUMENT_STOPPED",
    "ENABLED_ENV",
    "FLAG_HEARTBEAT_ENV",
    "FLAG_HEARTBEAT_S",
    "FLAG_TYPE",
    "FEED_CONDITIONS",
    "FEED_FAULTED",
    "FEED_HARMLESS",
    "FEED_IDLE",
    "FEED_LEVELS",
    "FEED_RELAYING",
    "FEED_SILENCES",
    "FEED_STALE",
    "FEED_STOPPED",
    "FEED_UNARMED",
    "FEED_VANISHED",
    "FEED_WHY",
    "GAZE_BOOT_QUIET_S",
    "GAZE_FILENAME",
    "HOLD_BUDGETED",
    "HOLD_GLANCE_BUDGET",
    "HOLD_KEEPS",
    "HOLD_REFUSAL_COUNTERS",
    "HOLD_REFUSES",
    "HOLD_UNTARGETED",
    "LOOK_ENDED_CANCELLED",
    "LOOK_ENDED_FAILED",
    "LOOK_ENDED_FRAME",
    "LOOK_ENDED_VOICE",
    "LOOK_ENDS",
    "MAX_FRAMES_PER_POLL",
    "MAX_HORIZON_MS",
    "PATH_ENV",
    "POLL_HZ",
    "POLL_PERIOD_S",
    "PRODUCER_MAX_PULL_HZ",
    "PRODUCER_RUNTIME_SUBDIR",
    "REACH_FOLLOWING",
    "REACH_IDLE",
    "REACH_NO_CLIENT",
    "REACH_NO_FEED",
    "REACH_REACHING",
    "REACH_VERDICTS",
    "REACH_WHY",
    "REACH_WINDOW_S",
    "REACH_WITHHELD",
    "RELAYED_TYPE",
    "TS_PATTERN",
    "ConversationHold",
    "DocumentError",
    "DropWatch",
    "FeedCondition",
    "GazeRelay",
    "LookHold",
    "ReachWindow",
    "RelayCounters",
    "WRITER",
    "check_gaze_frame",
    "commanding",
    "default_gaze_path",
    "gaze_path_from_env",
    "target_ttl_ms",
]
