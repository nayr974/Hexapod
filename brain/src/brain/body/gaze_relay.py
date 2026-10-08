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
import os
import pathlib
import re
import time
from dataclasses import asdict, dataclass
from typing import Any

from . import v2
from .gaze_policy import FOLLOW_ANY, GazePolicyDriver, Policy
from .server import DEFAULT_SESSION_ID

log = logging.getLogger(__name__)

Frame = dict[str, Any]

#: The env both sides read, exactly as `PERCEPTION_FACES_PATH` is read by the
#: writer and by the console route. One name, one path, two processes.
PATH_ENV = "PERCEPTION_GAZE_PATH"
GAZE_FILENAME = "gaze.json"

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

    def refuse(self, policy: Policy, at: float) -> str | None:
        """The reason this policy may not take the head, or None to proceed.

        Pure: the budget is spent by `spend()` AFTER the policy has actually
        changed, never here. A predicate that spends is a predicate that lies
        the second time it is asked, and `GazePolicyDriver.set` can answer False
        ("already in force") on a policy that moved nothing.
        """
        if not self.in_force(at):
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

    def spend(self, policy: Policy, at: float) -> None:
        """Charge a glance that really took the head to this episode's budget."""
        if not self.in_force(at):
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



def default_gaze_path() -> pathlib.Path:
    """`$XDG_RUNTIME_DIR/hexapod/gaze.json`, else under the state directory.

    The same two-branch default `perception.faces_feed.default_faces_path` and
    `console.api.default_faces_path` both compute, duplicated in six lines for
    the third time and for the same stated reason: the brain's venv is the one
    `brain.service` runs from and `perception` is not in it.

    Unlike the producer, this side HAS a default, and the asymmetry is the
    point. The producer refuses a default because a writer with no reader is
    the fault; a reader with no writer is cheap, counted, and is what makes
    `PERCEPTION_GAZE_PATH=/run/user/1000/hexapod/gaze.json` on the perception
    side the ONLY step needed to arm the feed. The default here is that exact
    path, which is the path `deploy/perception.env.example` carries commented
    out, so the two sides meet with no second env edit to forget.
    """
    runtime = os.environ.get("XDG_RUNTIME_DIR")
    if runtime:
        return pathlib.Path(runtime) / "hexapod" / GAZE_FILENAME
    return pathlib.Path("~/.local/state/hexapod/" + GAZE_FILENAME).expanduser()


def gaze_path_from_env(env: Any = None) -> pathlib.Path:
    e = os.environ if env is None else env
    return pathlib.Path(e.get(PATH_ENV) or default_gaze_path())


class DocumentError(Exception):
    """A document that will not be relayed, and the one word for why.

    `reason` is one of `absent`, `unreadable`, `malformed`, `stale`; it is the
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
    ) -> None:
        self.hub = hub
        self.session_id = session_id
        self.path = pathlib.Path(path) if path is not None else gaze_path_from_env()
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
        #: The last push of a PERCEPTION face target, as against any push.
        #: The orient reflex (A2) reads this: "no face on the slot" is a face
        #: push older than the target TTL, and a synthetic explore target the
        #: relay made itself must not read as a face.
        self.last_face_push_at: float | None = None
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
        #: TASK 146 ITEM 1: the conversation hold. Released at boot, so a brain
        #: that never builds `MomentTask` (today: `BRAIN_SOCIAL_MOMENT=0`)
        #: behaves exactly as it did before this existed -- `in_force` is False
        #: and `refuse` returns None on every offer, which is the way back.
        self.hold = ConversationHold()
        #: The last refusal the HOLD made, as `<reason> (<kind>)`. Kept apart
        #: from `last_refusal`, which is the document's, because the two
        #: answer different questions and one overwriting the other would make
        #: a stale-document window read as a held head.
        self.last_hold_refusal: str | None = None

    # ---- the document ------------------------------------------------

    def read_document(self, *, now: float) -> dict[str, Any]:
        """The document, or `DocumentError` with one word for why not.

        `console/api.py:read_faces_feed`'s shape, its three failures in its
        order, plus the two a framed document has that a face roster does not:
        a `frames` list that is not one, and a `seq` order that is not
        monotonic. Both are refused rather than repaired -- an out-of-order
        document does not mean "sort it", it means the thing writing that path
        is not the producer this relay was built against.
        """
        try:
            raw = self.path.read_bytes()
        except FileNotFoundError:
            raise DocumentError("absent", str(self.path)) from None
        except OSError as exc:
            raise DocumentError("unreadable", f"{type(exc).__name__}: {exc}") from None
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
        return pushed

    def set_policy(self, policy: Policy, *, now: float | None = None) -> bool:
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
        if self.hold.in_force(at):
            self.counters.hold_offers += 1
            reason = self.hold.refuse(policy, at)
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
        if changed and self.hold.in_force(at):
            before = self.hold.glances
            self.hold.spend(policy, at)
            if self.hold.glances > before:
                self.counters.hold_glanced += 1
        return changed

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
        return self.hold.arm(str(who), float(until), at)

    def release_head(self, *, now: float | None = None) -> None:
        """Let the head go. Idempotent; called every tick the hold is not armed.

        Explicit rather than only by expiry, because the social layer can know
        the hold is over before the clock does: a person who left the roster has
        no `best_focus` to hold onto, and waiting out their decay would hold the
        head on an empty chair.
        """
        del now                          # kept for symmetry with `hold_head`
        self.hold.release()

    def _poll_document(self, at: float) -> int:
        """The document half of a poll: read, refuse or relay, advance."""
        try:
            document = self.read_document(now=at)
        except DocumentError as exc:
            setattr(self.counters, exc.reason, getattr(self.counters, exc.reason) + 1)
            self.last_refusal = exc.reason
            if exc.reason != "absent":
                self.last_error = str(exc)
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
            self._push(frame, at)
            if isinstance(frame.get("target"), dict):
                self.last_face_push_at = at
            pushed += 1
        # The cursor advances past everything in this document, refusals
        # included: a frame this relay refused must never be retried on the
        # next poll, or one bad frame is a permanent, silent 16 Hz of refusals.
        self.cursor = max(self.cursor, doc_seq)
        return pushed

    def _push(self, frame: Frame, at: float) -> None:
        queued, dropped = self.hub.broadcast_robot(self.session_id, frame)
        self.counters.pushed += 1
        self.counters.delivered += queued
        self.counters.dropped += dropped
        self.last_push_at = at
        if queued == 0 and dropped == 0:
            self.counters.no_client += 1
        elif dropped:
            self._log_once("dropped", logging.WARNING,
                           "gaze relay: a robot queue is full; gaze frames "
                           "are being dropped (they are lossy by "
                           "declaration and no run is aborted for one)")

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

        The whole body of the loop is a tmpfs read and a dict walk -- tens of
        microseconds -- and the wait is an `asyncio.sleep`, so a cancel lands
        either in the sleep or between two statements. **Nothing here is
        awaited on a socket, a lock or a thread**, which is what keeps task 36
        Part A's 0.2 s stop a 0.2 s stop.
        """
        while True:
            try:
                self.poll()
            except Exception:  # noqa: BLE001 - `poll` already swallows; belt and braces
                log.exception("gaze relay: the poll raised; continuing")
            await asyncio.sleep(self.poll_period_s)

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

    def snapshot(self, *, now: float | None = None) -> dict[str, Any]:
        """`/health`'s `body.gaze_relay`. See the module header's three states.

        `schema` is not decoration: it says whether the second of the two gates
        can run in THIS process. False means the frames were checked once, by
        this module's own structural gate, because `jsonschema` is a dev
        dependency and is not installed here.
        """
        at = self._clock() if now is None else float(now)
        return {
            "path": str(self.path),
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
            "policy": self.policy.snapshot(at=at),
            #: TASK 146 ITEM 1. `hold.snapshot` carries NO PERSON KEY -- the
            #: hold's `who` is held only to tell one episode from the next, and
            #: `/health` is embedded whole into `GET /api/health` and printed in
            #: the console's Raw card (results 146 section 1.1), so a key put
            #: here is a key on a page.
            "hold": self.hold.snapshot(at),
            "last_hold_refusal": self.last_hold_refusal,
        }


__all__ = [
    "DEFAULT_TARGET_TTL_MS",
    "DOCUMENT_FIELDS",
    "ENABLED_ENV",
    "GAZE_FILENAME",
    "HOLD_BUDGETED",
    "HOLD_GLANCE_BUDGET",
    "HOLD_KEEPS",
    "HOLD_REFUSAL_COUNTERS",
    "HOLD_REFUSES",
    "HOLD_UNTARGETED",
    "MAX_FRAMES_PER_POLL",
    "MAX_HORIZON_MS",
    "PATH_ENV",
    "POLL_HZ",
    "POLL_PERIOD_S",
    "PRODUCER_MAX_PULL_HZ",
    "RELAYED_TYPE",
    "TS_PATTERN",
    "ConversationHold",
    "DocumentError",
    "GazeRelay",
    "RelayCounters",
    "check_gaze_frame",
    "default_gaze_path",
    "gaze_path_from_env",
    "target_ttl_ms",
]
