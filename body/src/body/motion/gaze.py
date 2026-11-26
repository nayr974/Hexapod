"""The brain's `gaze` frame, as the thing `AttentionVoice` reads every tick.

TASK 38 D.2 (contract 4.10, all three shapes) and D.4 (contract 4.11,
`look_at`). `docs/rules/body-motion.md` sections 6, 7 and 8.

THE SEAM, IN ONE SENTENCE

  `AttentionVoice.contribute` calls `camera_worker.get_attention_target()`
  once per tick and pulls the channels toward what comes back
  (`voices.py:1297-1368`). `GazeConsumer` satisfies that duck type. The old
  app's producer was a 1,842-line camera worker with its own state machine;
  over v2 the state machine is perception's and what arrives is a target.

  Everything that used to be producer-side and is now perception's is gone
  from here on purpose: the face selection (rules section 8), the producer
  velocity lead (rules 7's `_FACE_VEL_LEAD_S`), the intrinsics solve
  (section 9). What stays is what the BODY must own because it is about the
  body's own dynamics or about a brain that went quiet:

    * the voice-side velocity lead (`AttentionVoice.LATENCY_COMP_S`, which
      leads on the HEAD's velocity, not the target's -- rules 6 records that
      these are two independent leads cancelling different terms, and only
      the head-velocity one can live on the body);
    * the edge gain, because it is a weight on the body's own springs;
    * the acquire ramp, because it eases the body's own step;
    * the WAITING decay, because a brain that stopped sending must not read
      as a person who left (rules 7's port note, in as many words).

WHY THE STATE LIVES IN `BodyState` AND NOT HERE

  `body/frames.py:_apply_gaze` is already the contract's consumer: it is
  what `tests/contract/test_body_protocol_v2.py` asserts against, and it is
  called from the link's receive thread for every inbound frame. A second
  copy of "what is the current target" would be two sources of truth for one
  wire field, which is the fault family CLAUDE.md names twice. So this class
  READS `BodyState` and enforces the two rules the pure applier cannot
  (expiry, which needs a clock, and the local lock, which needs a tracker).

  Thread note, and it is the manager's own discipline: `apply` writes
  `state.target` / `state.hold` from the receive thread while `tick` and
  `get_attention_target` read them from the 47 Hz tick thread. Each is a
  single attribute read of an immutable-in-practice dataclass, copied into a
  local before use -- the same pattern `manager.get_commanded_pose` uses and
  for the same reason. No lock is taken on the tick path.

THE FOUR LOAD-BEARING PROPERTIES OF `gaze.hold` (contract 4.10.3)

  Each is a test in `tests/body/motion/test_gaze_consumer.py`, and three of
  the four are what a quick read misses.

  1. A HOLD SUPPRESSES THE BODY'S LOCAL TRACKER. Nothing else in the
     protocol does -- `rest` "suppresses sound-seeking turns and idle
     glances but not face-following, and parks no pose" (4.8). This frame
     exists because task 31 C.3 could not record a person sequence: the
     Pi's own face tracker panned the head across the room during the take
     and nothing in the brain could stop it.

  2. IT SUPPRESSES THE LOCAL TRACKER **EVEN IN FALLBACK MODE**. 6.3 keeps
     the Coral tracker behind a flag, and a body on that fallback ignores
     `gaze` TARGETS -- it does not ignore a hold. "A hold that the fallback
     could override would not solve the problem it exists for."

     MADE IMPOSSIBLE, NOT NAMED (the D.1 pattern). The local tracker is a
     private constructor argument with no accessor, `get_attention_target`
     is the only method that consults it, and the hold branch returns
     BEFORE the fallback branch is reached. The obvious-and-wrong form --
     test fallback first, because "fallback means the local tracker wins"
     reads as the whole point of a fallback -- is written out as a subclass
     in the tests, where it fails.

  3. ITS TTL IS A DEADLINE ON A COMMAND, NOT A STALENESS HORIZON. A
     target's `ttl_ms` is short (400 ms) and answers "how long is this
     measurement good for"; a hold's is long (120 s) and answers "how long
     am I under orders". Same field, same release rule, different quantity
     -- so the consumer must not apply a staleness policy to a hold, and
     must not treat a long TTL as a suspicious target.

  4. A HOLD EXPIRES ON ITS OWN, WITH OR WITHOUT A LINK (invariant 17). It
     is not converge state and is never replayed: `brain.body.v2.
     CONVERGE_ORDER` is `("mood", "mute", "beeps", "rest")` and the test
     asserts `"gaze"` is absent from the BRAIN's own constant rather than
     from a string typed here.

     MADE IMPOSSIBLE: the deadline is computed by `frames.hold_expired`
     from the frame's own `ts`, a wire timestamp set once at construction.
     Nothing in this module refreshes `Hold.since`, and nothing measures the
     hold against "when a frame last arrived". A consumer that refreshed the
     deadline on each tick would pin the head for ever after a LAN flap;
     that form is a subclass in the tests and it fails.

     This module also ends a hold AT ONCE when the socket dies
     (`on_link_down`), which is stricter than invariant 17's floor and
     inside it: the invariant guarantees a hold always ends, and ending
     sooner cannot violate that. The floor is tested separately, with
     `on_link_down` never called, so the TTL path is proved not to depend on
     the hook.

UNTESTED UNTIL THE ROBOT (window 3), recorded here and not only in a report

  * Nothing here has moved a motor. Every weight below is carried
    arithmetic from `docs/rules/body-motion.md`, not a measurement on this
    box, and `HOLD_WEIGHT` in particular is taste with no source.
  * `TARGET_GAIN` is the old app's `tracking_scale = 0.95`, "a deliberate
    stability margin we must not spend" against this lens's +-5-10 % HFOV
    tolerance (rules section 9). Over v2 the pixel-to-angle conversion
    happens in PERCEPTION, so the margin must be applied on EXACTLY ONE
    SIDE. It is applied here, once, and Part E must not apply another.
    Applying it twice undershoots by 9.75 %, which is the safe direction
    (a gain above 1 rings; a gain below 1 only falls short) but is still
    wrong, and it is the reason the constant has a name instead of being
    multiplied in inline.
  * BODY-FOLLOW IS NOW CARRIED, AND IT WAS NOT (task 39 Part G,
    2026-09-15). This paragraph used to say follow was dropped because "a
    hexapod's body turn is a gait, not a servo" -- which was true of the
    six-legged base and irrelevant to the body actually being written:
    Ryan's scope correction on 2026-09-15 put the base out of the rewrite,
    so "the body" is the Reachy Mini's own body-yaw servo, and rules 7's
    "re-derive" collapses to a carry. `bodyfollow.BodyFollow` is the
    five-second consensus and, since brief 642, the pursuit that turns the
    body WITH the head (it replaced `body_spill_rad` and the spill-versus-
    follow arbitration; `bodyfollow.py` says why); `_body_target` is the one
    place a body yaw leaves this package. What Ryan reported missing in
    window 3 -- "standing far off-axis, the head reaches its limit and the
    body does not slowly rotate to let it re-centre" -- is this.
"""

from __future__ import annotations

import logging
import math
from typing import Any

from .. import frames as protocol
from .attention import FACE_LOST_DELAY_S, AttentionTarget, waiting_weight
from .bodyfollow import BodyFollow
from .headframe import to_channels

log = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# The constants, each with the rules-file row it comes from.
# ---------------------------------------------------------------------------

#: Rules section 9, `camera_worker.py:470`. The closed-loop target gain, held
#: below 1.0 as a stability margin. Applied ONCE, here. See the module
#: docstring: Part E must not apply a second one.
TARGET_GAIN = 0.95

#: Rules section 7, `camera_worker.py:278-281`. The edge gain's curve. `r` is
#: the aim point's normalised radius from frame centre; below R0 there is no
#: boost (a dead zone covering ordinary jitter), above R1 it is maxed, and
#: smoothstep between so there is no kink.
EDGE_BOOST_MAX = 0.40
EDGE_BOOST_R0 = 0.45
EDGE_BOOST_R1 = 0.95

#: Rules section 7, `camera_worker.py:167`. The acquire ramp: smoothstep on
#: the target WEIGHT over this window, armed on a NEW track and not on the
#: same track reappearing. Rules 7's port note names the v2 mapping in as
#: many words: "a new track is an acquire (ramp), the same track reappearing
#: is not".
ACQUIRE_RAMP_S = 0.4

#: Rules section 7, `camera_worker.py:177`. After WAITING has decayed to zero
#: the head drifts home on the rest spring and does NOT scan for this long.
#: "Prevents the head from saccading the room when the user briefly looks
#: away (phone glance, looking at a screen, side-eye)".
CALM_HOLD_S = 30.0

#: BRIEF 642. How many successive target-to-target speeds the target's
#: angular speed is read over: it counts as moving only when all of them move
#: the same way, and then at the slowest of them. A glance (one step, then
#: still) and jitter (alternating signs) read as zero; a walk reads as its
#: speed within this many frames (about 0.4 s at perception's 7.8 Hz), and a
#: stop reads as zero on the first still frame.
RATE_SAMPLES = 3

#: A hold's authority. Taste, with no source in the old app -- there is no
#: hold there. 1.0 puts it level with a locked face, which is the reading
#: that makes "hold this pose" mean what it says.
HOLD_WEIGHT = 1.0

#: What produced the target now on the slot. Spelled ONCE, here, and asserted
#: exhaustively by `test_every_source_the_consumer_can_emit_is_declared` so a
#: new branch cannot invent a source string nothing knows about.
SOURCES: tuple[str, ...] = (
    "hold",      # a standing `gaze.hold` (4.10.3)
    "gaze",      # a live `gaze.target` from perception (4.10.1)
    "look",      # a `look_at` the brain resolved (4.11), provisional
    "local",     # the body's own tracker, in fallback mode (6.3)
    "waiting",   # the release decay: no target, weight falling 1.0 -> 0.0
    "neutral",   # no opinion at all
)

#: Contract 4.11's `kind` set, spelled from the schema's enum order.
LOOK_KINDS: tuple[str, ...] = ("person", "object", "place", "raw")


def smoothstep(u: float) -> float:
    """`u^2 (3 - 2u)` on a clamped `u`. The old app's easing, twice over."""
    u = min(1.0, max(0.0, u))
    return u * u * (3.0 - 2.0 * u)


def edge_gain(x_norm: float, y_norm: float) -> float:
    """Rules section 7's curve: `1 + 0.40 * smoothstep(r between R0 and R1)`.

    `x_norm` and `y_norm` are the aim point in `[-1, 1]` from frame centre.

    WHY THE GAIN IS ON THE WEIGHT AND NOT ON THE TARGET, carried verbatim
    because rules 7 calls it the cleanest statement in the tree: "look_at_image
    returns the geometrically exact centring pose, so the *target* gain is a
    closed-loop gain that must stay <= 1.0 -- a >1 target aims past the face
    and rings. ... The pull WEIGHT is a different knob entirely: the
    integrator recomputes damping every tick as 2*sqrt(m*k), so the channel
    stays critically damped at ANY weight -- raising it is pure speed with no
    overshoot and no ring, and it leaves the loop gain (and that margin)
    untouched at 0.95." (`camera_worker.py:255-268`)

    Speed is free, gain is not. That is why `TARGET_GAIN` is 0.95 and fixed
    while this returns up to 1.40.

    Self-attenuating, and that is the rule rather than a nicety: as the head
    turns toward an edge face, the face projects back toward centre, `r`
    shrinks and the boost relaxes toward 1.
    """
    r = math.hypot(x_norm, y_norm)
    if r <= EDGE_BOOST_R0:
        return 1.0
    span = EDGE_BOOST_R1 - EDGE_BOOST_R0
    u = 1.0 if span <= 0.0 else (r - EDGE_BOOST_R0) / span
    return 1.0 + EDGE_BOOST_MAX * smoothstep(u)


def edge_gain_from_image(image: dict[str, float] | None) -> float:
    """The edge gain from contract 4.10.1's `image` bbox, or 1.0 without one.

    `image` is "the same target as a normalised bbox of the frame perception
    decoded, for the body's own tracker to lock onto -- the ROI hint it uses
    today -- so a body with a local tracker and a body without one both work
    from one frame." Its `x, y, w, h` are fractions of the frame in `[0, 1]`,
    so the centre is `x + w/2` and the conversion to the curve's `[-1, 1]` is
    `2c - 1`.

    A target with no `image` returns 1.0 -- exactly what
    `voices.py:1357`'s `getattr(tgt, "head_gain", 1.0) or 1.0` does for a
    target without the field, so a perception that omits the hint behaves as
    the un-boosted case rather than as an error.
    """
    if not image:
        return 1.0
    try:
        cx = float(image.get("x", 0.0)) + float(image.get("w", 0.0)) / 2.0
        cy = float(image.get("y", 0.0)) + float(image.get("h", 0.0)) / 2.0
    except (TypeError, ValueError):
        return 1.0
    return edge_gain(2.0 * cx - 1.0, 2.0 * cy - 1.0)


def _head_xyzrpy(yaw_deg: float, pitch_deg: float) -> tuple[float, ...]:
    """Contract head-frame degrees to `AttentionTarget.head_xyzrpy`.

    Six components, because the field is six or `None` and "no opinion" is a
    third state that must not be spelled as zeros by accident. The three
    translations ARE zeros here and that is a decision, not a gap: over v2
    perception sends two angles, so the body has no opinion about head
    translation and the honest way to say "sit at the zero pose" in a
    six-tuple is zeros. Roll is zero and is discarded by the voice anyway
    (`voices.py:1314`).

    THE PITCH SIGN IS INVERTED HERE and it does not happen in this function:
    `headframe.to_channels` is the one place either direction is spelled, so
    this file and `pose_out.py` cannot disagree about which way up the robot
    is. See `headframe.py`'s docstring -- the sign was wrong in the source
    tree until its own v5.

    UNTESTED UNTIL THE ROBOT: the old app's targets carried real tx/ty/tz out
    of the IK solve, so a face far off-axis got a small translation as well as
    a rotation. Whether the difference is visible has never been measured.
    """
    angles = to_channels(yaw_deg=yaw_deg, pitch_deg=pitch_deg)
    return (
        0.0,
        0.0,
        0.0,
        0.0,
        angles.pitch_rad * TARGET_GAIN,
        angles.yaw_rad * TARGET_GAIN,
    )


class GazeConsumer:
    """Contract 4.10 and 4.11, as an `AttentionVoice` producer.

    Construct it with the shell's `BodyState` (the one `frames.apply` writes)
    and drive it with `tick(now_iso)` once per motion tick;
    `get_attention_target()` is what the voice calls, with no arguments,
    which is why the tick hands the time in rather than the getter reading a
    clock of its own.

    `local_tracker` is D.5's Coral tracker or `None`. It is stored private
    and has no accessor on purpose -- see property 2 in the module docstring.
    """

    __slots__ = (
        "state",
        "_tracker",
        "fallback",
        "_now_iso",
        "_locked_track_id",
        "_acquired_at",
        "_released_at",
        "_last_target",
        "_last_pose",
        "_last_head_gain",
        "_look",
        "_look_until_iso",
        "_channels",
        "_body_follow",
        "_rates",
        "lock_drops",
        "acquires",
        "releases",
        "holds",
        "hold_releases",
        "looks",
    )

    def __init__(
        self,
        state: protocol.BodyState,
        *,
        local_tracker: Any = None,
        fallback: bool = False,
        channels: list | None = None,
        body_follow: BodyFollow | None = None,
    ) -> None:
        self.state = state
        self._tracker = local_tracker
        #: Contract 4.10.4 / REWRITE-PLAN 6.3: when the measured round trip
        #: is worse than the body's own loop, the body IGNORES `gaze` targets
        #: and keeps its own. It does NOT ignore a hold. The threshold is
        #: Part E.3's to measure; this flag is what it sets.
        self.fallback = bool(fallback)
        self._channels = channels

        #: Task 39 Part G: the five-second body-follow consensus. ALWAYS
        #: constructed, never optional, so there is one object to read on
        #: `/status` whether or not anything has bound a head-yaw source to
        #: it -- "bound: false" and "no body follow at all" are different
        #: facts and a window has to be able to tell them apart. The source
        #: is bound by `BodyShell._build_motion` one line after the manager
        #: exists, because this consumer is constructed BEFORE it.
        self._body_follow = body_follow if body_follow is not None else BodyFollow()
        #: BRIEF 642: the last `RATE_SAMPLES` target-to-target speeds of the
        #: locked track, rad/s of head demand. Emptied on a new track, a
        #: release and a look, so a speed never spans two people.
        self._rates: list[float] = []

        #: The wire-clock "now" the current tick is evaluating at. Set by
        #: `tick`, read by `get_attention_target`. `None` before the first
        #: tick, which is a real state: the voice can be called first.
        self._now_iso: str | None = None

        #: The local lock, as `track_id`. A CHANGE drops it (4.10.1, and
        #: rules 8's sticky rule read the other way round: sticky keeps the
        #: robot from swapping people mid-sentence, and a `track_id` change is
        #: exactly what has to override it).
        self._locked_track_id: Any = None
        self._acquired_at: str | None = None
        self._released_at: str | None = None
        self._last_target: protocol.Target | None = None
        #: The last real aim, held through WAITING. Rules 7: WAITING holds
        #: the LAST target, and it keeps the last `head_gain` too -- "matters
        #: when the face was lost while off-centre" (`camera_worker.py:1818`).
        self._last_pose: tuple[float, float] | None = None
        self._last_head_gain: float = 1.0

        #: A `look_at` the brain resolved, held as a provisional target until
        #: perception's next `gaze` frame supersedes it. See `look_at`.
        self._look: tuple[float, float] | None = None
        self._look_until_iso: str | None = None

        self.lock_drops = 0
        self.acquires = 0
        self.releases = 0
        self.holds = 0
        self.hold_releases = 0
        self.looks = 0

    # -- the deadlines ------------------------------------------------------

    def tick(self, now_iso: str) -> None:
        """Notice new frames, enforce every deadline. Once per motion tick.

        `now_iso` is a wire-shaped timestamp because every deadline in 4.10
        is measured from a `ts` the BRAIN wrote, and mixing that with a local
        monotonic clock would be a second clock-domain crossing -- rules 19.3
        records that the motion system has exactly one, and this is not it.
        The shell's `Clock.wall_iso()` is the caller.

        The order is the contract's: a frame that arrived is noticed before
        its deadline is checked, so a target that was already stale when it
        landed releases on the same tick rather than getting one free one.
        """
        self._now_iso = now_iso

        target = self.state.target
        if target is not None and target is not self._last_target:
            self._on_new_target(target)
        elif target is None and self._last_target is not None:
            # 4.10.2, the RELEASE shape. `frames.apply` clears `state.target`
            # on its own thread, so from here the only evidence a release
            # frame arrived is that the target this consumer was holding has
            # gone. Entering WAITING here rather than only in the TTL branch
            # is what makes "releases at once, without waiting for a TTL"
            # true -- and it is a DECAY, not a step, for the reason in
            # `release_target`. The gap this closes was found by a test, not
            # by reading: without it an explicit release fell straight
            # through to `neutral` and the head snapped home in one tick.
            self.release_target(now_iso)

        hold = self.state.hold
        if hold is not None and _expired(protocol.hold_expired, hold, now_iso):
            # Invariant 17, the ordinary path: a hold ends at its TTL. Note
            # what is NOT here -- no check on whether a frame arrived, and no
            # refresh of `hold.since`. See property 4.
            self._release_hold("ttl")

        target = self.state.target
        if target is not None and _expired(protocol.target_expired, target, now_iso):
            # 4.10.1: "the body holds the target this long past `ts` and then
            # releases to its own behaviour (idle glances)". The release is
            # the WAITING decay, not a step -- see `release_target`.
            self.release_target(now_iso)

        if self._look_until_iso is not None:
            elapsed = _ms_between_or_none(self._look_until_iso, now_iso)
            if elapsed is not None and elapsed >= 0.0:
                self._look = None
                self._look_until_iso = None

        # LAST, after every deadline above has been applied, so the consensus
        # sees the phase this tick actually ended in rather than the one it
        # started in.
        self._drive_body_follow()

    # -- body follow, task 39 Part G ----------------------------------------

    def bind_head_yaw(self, source: Any) -> None:
        """Give the consensus the integrator's COMMANDED head yaw to watch.

        `MovementManager.get_commanded_head_yaw` on the robot -- the same
        cross-thread getter the old app's camera worker read, and whose
        docstring in this package still names this caller: "Cross-thread
        getter for camera_worker's body-follow stability check".

        It is a separate call rather than a constructor argument because the
        manager does not exist yet when this consumer is built: `BodyShell.
        _build_motion` passes the consumer INTO `MovementManager(...)`. Rules
        19.4 records what that shape costs when the follow-up line is
        forgotten -- in the old app, dropping the two re-bind lines means
        "gaze never sees a camera, the head never follows a face, and nothing
        errors" -- so `tests/body/test_shell_motion_wiring.py` asserts the
        binding by identity and by behaviour rather than trusting it.
        """
        self._body_follow.head_yaw_source = source

    def bind_body_yaw(self, source: Any) -> None:
        """Give the pursuit the body's SENT yaw to measure from. Brief 642.

        `MovementManager.get_commanded_body_yaw` on the robot: what the send
        limiter last sent, which is the yaw its 65 degree head-to-body bound
        holds the head against -- so the pursuit and the bound read the same
        body. Bound beside `bind_head_yaw` by `BodyShell._build_motion`, for
        the same reason it is not a constructor argument.
        """
        self._body_follow.body_yaw_source = source

    def target_rate_rad_s(self) -> float:
        """The target's own angular speed, rad/s of head demand, or 0.0.

        Brief 642. Read off the targets perception builds from the MEASURED
        head (brief 639), so it is the person's speed across the room and not
        the head's: nonzero only when the last `RATE_SAMPLES` speeds all move
        the same way, and then the slowest of them.
        """
        rates = self._rates
        if len(rates) < RATE_SAMPLES:
            return 0.0
        if all(r > 0.0 for r in rates):
            return min(rates)
        if all(r < 0.0 for r in rates):
            return max(rates)
        return 0.0

    @property
    def body_follow(self) -> BodyFollow:
        """The consensus, for `/status` and for the wiring test."""
        return self._body_follow

    def _released_s(self) -> float | None:
        """Seconds since the last release, as of THIS TICK's `_now_iso`.

        TASK 168 ITEM 3. **EXTRACTED FROM `_waiting_phase`, WHICH NOW READS IT,
        so the phase and the age on `/status` cannot be two spellings of one
        elapsed that disagree.** That is the fault family this repo pays for
        most often and the cheapest place to refuse it is before the second
        reader exists.

        `None` means the question has no answer rather than zero: nothing has
        been released (the head is on a face, or never was), the tick has no
        clock yet, or the two stamps do not subtract. A zero here would read as
        "released this instant".
        """
        if self._released_at is None or self._last_pose is None:
            return None
        if self._now_iso is None:
            return None
        elapsed_ms = _ms_between_or_none(self._released_at, self._now_iso)
        if elapsed_ms is None or elapsed_ms < 0.0:
            return None
        return elapsed_ms / 1000.0

    def _waiting_phase(self) -> str | None:
        """`"waiting"`, `"past"`, or `None` if nothing was ever tracked.

        The same three-phase machine `_waiting_target` reads, expressed as a
        phase so the consensus and the head weight cannot disagree about
        which one the tick is in.
        """
        elapsed_s = self._released_s()
        if elapsed_s is None:
            return None
        return "waiting" if elapsed_s < FACE_LOST_DELAY_S else "past"

    def _drive_body_follow(self) -> None:
        """Which of the four things this tick is, for the consensus window.

          a HOLD          -> RESET. A hold is an order about where the HEAD
                             points, and it carries `body_yaw: None` -- "no
                             opinion". Turning the body underneath a held
                             head would move the held gaze in the world,
                             which is the one thing 4.10.3 exists to stop. So
                             a hold centres the body and closes the window.
          a live TARGET
          or a `look_at`  -> UPDATE. This is the old app's `_on_face_tick`
                             call site (`camera_worker.py:1687`).
          WAITING         -> HOLD THE WINDOW. Neither advance nor clear: a
                             brief dropout inside `face_lost_delay` must not
                             cost the five seconds already banked.
          anything else   -> RESET. CALM_HOLD onward, and the never-tracked
                             case: "Body returns to centre"
                             (`camera_worker.py:1753-1755`, `1836`).
        """
        follow = self._body_follow
        if self.state.hold is not None:
            self._log_reset(follow.reset())
            return
        target = self.state.target
        if target is not None or self._look is not None:
            # Brief 642: the body turns with the head first, on this tick's
            # demand and the target's speed; the consensus after, and only
            # when the pursuit is not turning.
            yaw_deg, pitch_deg = (
                (target.yaw_deg, target.pitch_deg) if target is not None else self._look
            )
            rate = self.target_rate_rad_s() if target is not None else 0.0
            follow.pursue(_head_xyzrpy(yaw_deg, pitch_deg)[5], rate)
            follow.update()
            return
        if self._waiting_phase() == "waiting":
            follow.hold_window()
            return
        self._log_reset(follow.reset())

    @staticmethod
    def _log_reset(line: str | None) -> None:
        """`BodyFollow.reset` returns `None` when there was nothing to reset,
        which is what stops this logging once per tick at 47 Hz."""
        if line is not None:
            log.info("%s", line)

    def on_link_down(self) -> None:
        """The socket died. End any hold at once (D.2's fourth end condition).

        Contract 4.10.3 names three end conditions and invariant 17 adds "a
        hold whose connection dies still ends at its TTL". Ending it AT ONCE
        is stricter and inside that guarantee: nothing can extend a hold, and
        a head pinned on a pose by a brain that can no longer release it is
        the failure the invariant exists to forbid.

        The TTL path does not depend on this hook, and
        `test_a_hold_ends_at_its_deadline_with_no_link_and_no_hook` proves it
        by never calling it.
        """
        if self.state.hold is not None:
            self._release_hold("link down")
        # A target is left alone deliberately: it has its own short TTL and
        # lapses into WAITING within `ttl_ms`, which is the hold-then-relax
        # behaviour rules 7 asks for. Dropping it here would make a 250 ms
        # reconnect read as the person leaving.

    def on_session_reset(self) -> None:
        """Contract 4.9: a session boundary releases a held gaze."""
        if self.state.hold is not None:
            self._release_hold("session reset")

    # -- `look_at`, contract 4.11 (D.4) -------------------------------------

    def look_at(
        self,
        yaw_deg: float,
        pitch_deg: float,
        *,
        kind: str = "raw",
        hold_ms: int | None = None,
        now_iso: str,
    ) -> bool:
        """A `person` look, as a provisional target. Returns True if taken.

        THE DECISION, MADE AGAINST THE REAL MOTION CODE (Pi-side item 14).

        Contract 4.11 leaves the room named: "Whether a `person` answer arms
        the body's selector rather than turning open-loop is Pi-side item 14,
        a slice-2 decision that has to be made against the real motion code."

        With the Coral fallback OFF -- which is how D.5 ships it, and which
        returns `HEAD_TRACKER_TYPE` to its own code default -- THERE IS NO
        SELECTOR TO ARM. The body has no local face tracker running at all;
        every target it has comes from perception over the socket. So the
        only thing a `person` look can do is drive the target and let
        perception's next `gaze` frame take over, and the decision is forced
        rather than chosen.

        WHAT MAKES IT A REAL DECISION IS THE MECHANISM, AND IT IS WHERE A
        QUICK READ GOES WRONG. The obvious implementation is the old app's:
        `manager.look_yaw_with_hold(yaw_deg, 0.5, 2.5)`, which is what task
        35 Part H's fall-through replacement would have used. That registers
        a `DirectedTurnVoice`, and `DirectedTurnVoice.GAZE_SUPPRESSION` is
        `0.0` -- "gaze fully silenced during turn+hold" (`voices.py:1502`).
        A person look implemented that way SUPPRESSES THE VERY MECHANISM the
        answer depends on: perception's next gaze frame cannot take over,
        because `AttentionVoice` is silenced for the whole turn-and-hold
        window. Three seconds, no lock, no re-acquire -- precisely the open
        loop results 36 G.5 says an answer would replace a closed loop with.

        So a `person` look does NOT go through `look_yaw_with_hold`. It
        occupies the gaze slot itself, at the same weight and through the
        same voice, so the next real `gaze.target` supersedes it in one tick
        with no suppression to wait out. `hold_ms` bounds how long the
        provisional aim stands if perception never speaks; `None` means it
        stands until a target or a release arrives.

        Every other `kind` is treated as `raw` and belongs to the caller's
        `look_yaw_with_hold` path -- an open-loop directed turn is the right
        shape for a shelf, which is not going to be tracked. A body that
        treated EVERY kind as raw would also be conformant (4.11).

        UNTESTED UNTIL THE ROBOT, AND STRUCTURALLY SO: task 35 Part H's
        person branch is OFF, so no `look_at` with `kind: "person"` is sent
        today. This branch cannot be exercised live until that flag flips,
        and flipping it is not this task's.
        """
        if kind != "person":
            return False
        self._look = (float(yaw_deg), float(pitch_deg))
        self._rates = []
        self._look_until_iso = (
            None if hold_ms is None else _iso_plus_ms(now_iso, int(hold_ms))
        )
        self.looks += 1
        log.info(
            "look_at(person) taken as a provisional gaze target: "
            "yaw=%.1f pitch=%.1f hold_ms=%s -- perception's next gaze frame "
            "supersedes it (contract 4.11, task 38 D.4)",
            yaw_deg, pitch_deg, hold_ms,
        )
        return True

    # -- what the voice reads -----------------------------------------------

    def get_attention_target(self) -> AttentionTarget:
        """One target per tick. The ORDER of these branches is the contract.

        1. A HOLD wins over everything, including the local tracker and
           including fallback mode (property 2). This branch is first and
           returns, which is what makes the suppression structural rather
           than a flag someone has to remember to check.
        2. In FALLBACK mode the body ignores `gaze` targets and uses its own
           tracker (6.3) -- reached only because there is no hold.
        3. A live `gaze.target`, with the acquire ramp and the edge gain.
        4. A provisional `look_at` (4.11, `kind: person`).
        5. WAITING: the linear decay after a release or a TTL lapse.
        6. No opinion.
        """
        # -- 1. the hold ----------------------------------------------------
        hold = self.state.hold
        if hold is not None:
            return AttentionTarget(
                head_xyzrpy=_head_xyzrpy(hold.yaw_deg, hold.pitch_deg),
                body_yaw=None,
                weight=HOLD_WEIGHT,
                source="hold",
                head_gain=1.0,
            )

        # -- 2. the fallback ------------------------------------------------
        if self.fallback and self._tracker is not None:
            local = self._tracker.get_attention_target()
            if local is not None:
                return local

        # -- 3. a live target -----------------------------------------------
        target = self.state.target
        if target is not None:
            return self._target_to_attention(target)

        # -- 4. a resolved look ---------------------------------------------
        if self._look is not None:
            yaw_deg, pitch_deg = self._look
            head = _head_xyzrpy(yaw_deg, pitch_deg)
            return AttentionTarget(
                head_xyzrpy=head,
                body_yaw=self._body_target(head[5]),
                weight=1.0,
                source="look",
                head_gain=1.0,
            )

        # -- 5. the release decay -------------------------------------------
        waiting = self._waiting_target()
        if waiting is not None:
            return waiting

        # -- 6. no opinion --------------------------------------------------
        return AttentionTarget(
            head_xyzrpy=None, body_yaw=None, weight=0.0, source="neutral"
        )

    def local_tracker_suppressed(self) -> bool:
        """Property 1, as a readable fact. True exactly while a hold stands.

        `frames.BodyState.local_tracker_suppressed` is the applier's copy of
        the same fact; this reads it off the hold itself so the two cannot
        drift, and `test_the_suppression_flag_and_the_hold_cannot_disagree`
        asserts they agree over every transition.
        """
        return self.state.hold is not None

    def snapshot(self) -> dict[str, Any]:
        """What `/status` shows. Counts, not judgements."""
        hold = self.state.hold
        target = self.state.target
        return {
            "hold": None if hold is None else {
                "yaw_deg": hold.yaw_deg,
                "pitch_deg": hold.pitch_deg,
                "ttl_ms": hold.ttl_ms,
                "since": hold.since,
            },
            "target_track_id": None if target is None else target.track_id,
            "locked_track_id": self._locked_track_id,
            "local_tracker_suppressed": self.local_tracker_suppressed(),
            "fallback": self.fallback,
            "holds": self.holds,
            "hold_releases": self.hold_releases,
            "acquires": self.acquires,
            "releases": self.releases,
            "lock_drops": self.lock_drops,
            "looks": self.looks,
            #: Task 39 Part G. `bound` is the one to read first: false means
            #: nothing wired the commanded head yaw and the consensus can
            #: never fire, which looks exactly like "the body never followed".
            "body_follow": self._body_follow.snapshot(),
            #: TASK 168 ITEM 3: WHICH PHASE OF THE FACE-LOST MACHINE THIS IS.
            #:
            #: `_waiting_phase` has existed since the machine did and was
            #: called by `_drive_body_follow` ALONE, so `motion.gaze` published
            #: twelve keys and not one of them named the attention phase:
            #: WAITING, CALM_HOLD, past-envelope and never-tracked were
            #: indistinguishable from outside the process. On 2026-10-13 the
            #: head was motionless for 27.449 s with the shell's attention
            #: voice decayed to weight 0 and nothing on `/status` could say so
            #: -- and `releases` (576 on the live robot) carries no timestamp,
            #: so it cannot even date the release the silence began at.
            #:
            #: **NULL, NEVER AN ABSENT KEY.** A key that disappears when there
            #: is nothing to report is the conditional-key fault this repo
            #: records against `social.gaze_policy`'s own `who` (present on
            #: 1,372 of 12,861 rows on this box on 2026-10-14, 10.7
            #: percent; brief 168's 1,332 of 12,749 is the same rate a few
            #: hours earlier, so the RATE is the figure and the count
            #: carries its date). An absent key reads to a `.get()` as "no
            #: target" rather than "Explore". Every key in
            #: this block is present in every phase.
            #:
            #: THE FOUR STATES, AND THE PAIR THAT SEPARATES THEM:
            #:
            #:   phase null,  released_at null   never tracked, OR on a face
            #:                                   right now -- `target_track_id`
            #:                                   above is the discriminator and
            #:                                   is already published.
            #:   phase waiting                   inside `face_lost_delay_s`,
            #:                                   the head still held, weight
            #:                                   decaying 1.0 -> 0.0.
            #:   phase past, age <  the sum      CALM_HOLD: weight 0, the head
            #:                                   drifting home, no scanning.
            #:   phase past, age >= the sum      past the envelope; whatever the
            #:                                   head does now is `idle.py`'s.
            #:
            #: `released_age_s` IS COMPUTED HERE AND NOT LEFT TO THE READER, for
            #: the cross-host clock rule: the Pi runs BST and the GX10s run UTC,
            #: so a reader subtracting `released_at` from its own clock is an
            #: hour out and would read every CALM_HOLD as past-envelope. Both
            #: are published -- the stamp dates the release, the age classifies
            #: it -- and the age is this process's own arithmetic, as of the
            #: last tick, through the one expression `_waiting_phase` reads.
            #: The two envelope constants travel with them so the block can be
            #: classified without the source.
            "attention": {
                "phase": self._waiting_phase(),
                "released_at": self._released_at,
                "released_age_s": (None if (age := self._released_s()) is None
                                   else round(age, 3)),
                "face_lost_delay_s": FACE_LOST_DELAY_S,
                "calm_hold_s": CALM_HOLD_S,
            },
        }

    # -- counting, which is never state -------------------------------------

    def note_frame(self, frame: dict) -> None:
        """Count what an inbound `gaze` frame was, for `/status`.

        `frames.apply` returns a bool and nothing else, so the COUNTS live
        here. They are counts and never state: every decision above reads
        `BodyState`, so a missed `note_frame` costs a number on a status page
        and changes no behaviour.
        """
        if frame.get("type") != "gaze":
            return
        if "hold" in frame:
            if frame.get("hold") is None:
                self.hold_releases += 1
            else:
                self.holds += 1
        elif "target" in frame and frame.get("target") is None:
            self.releases += 1

    # -- internals ----------------------------------------------------------

    def _on_new_target(self, target: protocol.Target) -> None:
        """A target the consumer has not seen before: the lock and the ramp."""
        previous = self._last_target
        self._note_rate(previous, target)
        self._last_target = target
        self._last_pose = (target.yaw_deg, target.pitch_deg)
        self._last_head_gain = edge_gain_from_image(target.image)
        # A real target ends a provisional look -- 4.11's whole point is that
        # perception takes over.
        self._look = None
        self._look_until_iso = None
        self._released_at = None
        if previous is not None and target.track_id != self._locked_track_id:
            # 4.10.1: "`track_id` is stable while the person is tracked; a
            # change drops the body's local lock, as today."
            self.lock_drops += 1
            drop = getattr(self._tracker, "drop_lock", None)
            if callable(drop):
                drop()
        if previous is None or target.track_id != self._locked_track_id:
            # Rules 7's acquire ramp, and its EXCEPTION, which is the
            # interesting half: a NEW track ramps; the SAME track reappearing
            # does not, "since that path was holding the last target anyway"
            # (`camera_worker.py:155-160`). Ramping a path that was already
            # holding the target adds a stall for nothing.
            self._locked_track_id = target.track_id
            self._acquired_at = target.ts
            self.acquires += 1

    def _note_rate(self, previous: protocol.Target | None,
                   target: protocol.Target) -> None:
        """One target-to-target speed of the locked track, from the camera
        frames' own instants (`frame_ts`). Brief 642."""
        if previous is None or previous.track_id != target.track_id:
            self._rates = []
            return
        elapsed_ms = _ms_between_or_none(previous.frame_ts, target.frame_ts)
        if elapsed_ms is None or elapsed_ms <= 0.0:
            return
        moved = (_head_xyzrpy(target.yaw_deg, target.pitch_deg)[5]
                 - _head_xyzrpy(previous.yaw_deg, previous.pitch_deg)[5])
        self._rates = (self._rates + [moved / (elapsed_ms / 1000.0)])[-RATE_SAMPLES:]

    def release_target(self, now_iso: str) -> None:
        """Enter WAITING. The release is a DECAY, never a step.

        Rules section 7 calls the step-down "the single most transferable bug
        on the page": a discrete confidence step in a weighted-sum controller
        is visible as a twitch, and "the v2 `gaze` consumer must not step its
        weight when a frame is late". `attention.waiting_weight` is D.1's
        function and this is the caller it was lifted for.

        THE READING OF 4.10.2 THIS MAKES, SAID OUT LOUD because it is a
        judgement and not a transcription: "Releases at once, without waiting
        for a TTL" means the RELEASE PATH starts at once -- it does not mean
        the weight steps to zero in one tick. An explicit release and a TTL
        lapse both enter WAITING; the difference is only that the explicit one
        does not wait out the remaining TTL. Ryan's eye in window 3 is what
        confirms it, and a step here would reintroduce the head ping-pong in
        the one place he is judging the head.
        """
        self._released_at = now_iso
        self.state.target = None
        self._last_target = None
        self._acquired_at = None
        self._rates = []

    def _release_hold(self, why: str) -> None:
        hold, self.state.hold = self.state.hold, None
        self.state.local_tracker_suppressed = False
        self.hold_releases += 1
        if hold is not None:
            log.info(
                "gaze hold released (%s): it stood from %s for %d ms",
                why, hold.since, hold.ttl_ms,
            )

    def _waiting_target(self) -> AttentionTarget | None:
        """The three-phase face-lost machine (rules section 7), over v2.

        WAITING for `FACE_LOST_DELAY_S` with the weight decaying LINEARLY
        1.0 -> 0.0; then CALM_HOLD for `CALM_HOLD_S` at weight 0, the head
        drifting home on the rest spring, and NO scanning -- "prevents the
        head from saccading the room when the user briefly looks away (phone
        glance, looking at a screen, side-eye)". Beyond that this returns
        `None` and the idle behaviour is `idle.py`'s.
        """
        if self._released_at is None or self._last_pose is None:
            return None
        if self._now_iso is None:
            return None
        elapsed_ms = _ms_between_or_none(self._released_at, self._now_iso)
        if elapsed_ms is None or elapsed_ms < 0.0:
            return None
        elapsed_s = elapsed_ms / 1000.0
        if elapsed_s >= FACE_LOST_DELAY_S + CALM_HOLD_S:
            return None
        weight = waiting_weight(elapsed_s)
        yaw_deg, pitch_deg = self._last_pose
        head = _head_xyzrpy(yaw_deg, pitch_deg)
        return AttentionTarget(
            head_xyzrpy=head,
            body_yaw=self._body_target(head[5]),
            weight=weight,
            source="waiting",
            # Rules 7: "Hold the last lock's edge boost so the WAITING hold
            # weights the head channels consistently with the track it's
            # holding (matters when the face was lost while off-centre)."
            head_gain=self._last_head_gain,
        )

    def _body_target(self, head_yaw_rad: float) -> float | None:  # noqa: ARG002
        """The body yaw this tick asks for, or `None`.

        THE ONE PLACE A BODY YAW LEAVES THIS PACKAGE. Since brief 642 it is
        `BodyFollow.target_rad` and nothing else: the pursuit (the body
        turning with the head, from the body's SENT yaw) and the consensus
        both write that one target, so there is no second rule to arbitrate
        against. The spill this replaced read the head's demand from the
        body's ZERO while the 65 degree bound holds the head against where the
        body IS, and the arbitration let a sticky target on the far side
        out-rank it (`bodyfollow.py`'s docstring has the 20 episodes).
        `head_yaw_rad` is kept in the signature for the three callers, which
        still compute it for the head.

        `None` is "no opinion", the third state `AttentionTarget.body_yaw`
        carries: at zero the body channel rests on its own spring rather than
        being pulled to a zero somebody asserted.
        """
        value = self._body_follow.target_rad
        return None if value == 0.0 else value

    def _target_to_attention(self, target: protocol.Target) -> AttentionTarget:
        head = _head_xyzrpy(target.yaw_deg, target.pitch_deg)
        weight = 1.0
        if self._acquired_at is not None and self._now_iso is not None:
            elapsed = _ms_between_or_none(self._acquired_at, self._now_iso)
            ramp_ms = ACQUIRE_RAMP_S * 1000.0
            if elapsed is not None and 0.0 <= elapsed < ramp_ms:
                weight = smoothstep(elapsed / ramp_ms)
        return AttentionTarget(
            head_xyzrpy=head,
            body_yaw=self._body_target(head[5]),
            weight=weight,
            source="gaze",
            head_gain=edge_gain_from_image(target.image),
        )


def _expired(fn, value, now_iso: str) -> bool:
    """`frames.hold_expired` / `target_expired`, with an unparseable ts safe.

    A malformed `ts` from the brain must not wedge the deadline: the safe
    side is to treat it as expired, because a hold that cannot be measured is
    a hold that cannot be ended, which is invariant 17's failure.
    """
    try:
        return bool(fn(value, now_iso))
    except (ValueError, TypeError):
        return True


def _ms_between_or_none(start: str, end: str) -> float | None:
    try:
        return protocol._ms_between(start, end)
    except (ValueError, TypeError):
        return None


def _iso_plus_ms(now_iso: str, ms: int) -> str | None:
    try:
        when = protocol._parse(now_iso)
    except (ValueError, TypeError):
        return None
    import datetime as _dt

    return protocol.iso_ms(when + _dt.timedelta(milliseconds=max(0, ms)))


__all__ = [
    "ACQUIRE_RAMP_S",
    "BodyFollow",
    "CALM_HOLD_S",
    "EDGE_BOOST_MAX",
    "EDGE_BOOST_R0",
    "EDGE_BOOST_R1",
    "FACE_LOST_DELAY_S",
    "HOLD_WEIGHT",
    "LOOK_KINDS",
    "RATE_SAMPLES",
    "SOURCES",
    "TARGET_GAIN",
    "GazeConsumer",
    "edge_gain",
    "edge_gain_from_image",
    "smoothstep",
    "waiting_weight",
]
