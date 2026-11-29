"""What the gaze relay pushes: the policy L3 sets. Social autonomy, package A1.

`docs/architecture/social-autonomy-design.md` 3.1 and the plan's A1.

THE PROBLEM THIS SOLVES. The relay (`gaze_relay.py`) is the one writer of the
gaze slot, and until this module it relayed perception's face target verbatim:
whenever perception had a face the head was locked on it. Two reviews found
that every social act built on top of that was either a no-op or a stare. A
`gaze hold` is released by the next relay target (`body/frames.py:873-875`,
contract 4.10.3 rule 2) and a `look_at kind=person` is provisional and
superseded within a frame. With Ryan alone in the room, "glance at him" did
nothing because the head was already on him, and "look away" lasted 181 ms.

So no other layer touches the slot. The relay stays its only writer and asks
THIS module, frame by frame, what to do:

  * `Follow(who)`: perception's face frames; with `who=None`, all of them
    (today's relay);
  * `Glance(who, dwell_s, then)`: the face for `dwell_s`, then `then` (or the
    policy before it);
  * `Explore(...)`: its own targets around the room at a slew limit (a new
    goal every `EXPLORE_PERIOD_S`, moving at `SLEW_DEG_PER_S`; both are half
    what first went live -- see `SLEW_DEG_PER_S`), with a check-in: the face
    passed through for `checkin_dwell_s` every `checkin_s` while a face is
    present;
  * `Away(who)`: explore targets that avoid `who`'s last bearing; `who`'s
    frames dropped;
  * `Orient(yaw, ttl_s, then)`: one target at a bearing for `ttl_s`, then
    `then`; a face ends it early.

A TARGET THIS MODULE MAKES IS A REAL CONTRACT 4.10.1 FRAME, built by
`v2.build_gaze_target`, and it passes the relay's two gates like any other.
Four fields say it is ours and not perception's, and they are the reading
rule for anyone who later measures the feed on the body:

  * `label` and `track_id` are null (4.10.1: "`label` is the identity or
    null"); a synthetic target has no person;
  * there is no `image`, so a body with a local tracker gets no ROI hint;
  * `frame_ts` equals `ts`. 4.10.4's `ts - frame_ts` is perception's latency,
    and for a synthetic frame it is ZERO, which would pull the body's latency
    distribution down if pooled. `GazePolicyDriver.synthetic` counts them and
    the body's reader must exclude `track_id is null and image is absent`.

HOLDS ARE NEVER FILTERED. A `hold` or hold release is a command from
perception (task 31's recording pin), not a face; it passes in every policy.

WHAT THIS MODULE DOES NOT DO. It does not decide WHICH policy: L3 does
(`brain/social/moment.py`, phase C), and until then the relay runs
`Follow(None)`, today's behaviour, unless `BRAIN_GAZE_POLICY=1` makes the
boot policy `Explore`. It does not see speech, so "switch `Follow` to a new
speaker after 2 s of speech from the new bearing" (the plan's A1 test list)
cannot live here: it needs the DoA row (A2) and the scene's speech state
(B1), and it is recorded as C1's.

ONE PERSON AT A TIME. Perception selects one face and keeps a sticky lock
(`perception/gaze.py`, `select`/`emit_target`), so the relay sees at most one
person's frames at once. A policy naming someone perception is not currently
locked on cannot make perception look at them; it can only refuse the frames of
the one it is locked on (`Away`) or wait (`Follow`, `Glance`).

THE TWO SIDES MATCH IN ROSTER-KEY SPACE, and from 2026-10-09 this module is
the side that converts. A policy's `who` is a roster key (`id:<name>`, rules 5)
because L3 takes it off `social.scene`; a frame's identity is the contract's
`label`, the bare name (`body-protocol-v2.md` 4.10.1: "`label` is the identity
or null"). `frame_who` returns `id:<label>`, else `track:<track_id>`, and its
docstring carries the whole reading, the live measurement that found it, and
the half of it that is still unfixed.
"""

from __future__ import annotations

import datetime as _dt
import logging
import math
import random
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from . import v2

log = logging.getLogger(__name__)

Frame = dict[str, Any]

#: HOW THE DRIVER READS THE REST STATE: a zero-argument callable returning
#: `(depth, resting)` -- the two numbers `turn/gates.py`'s `RestScalar` already
#: holds in this process (`depth` at `:742`, `resting` at `:715`, maintained
#: with hysteresis at `:892-898`). `None` means "nothing is watching the rest
#: state", which reads as wide awake: `(0.0, False)`.
#:
#: WHY A CALLABLE AND NOT THE SCALAR. Four reasons, in the order they bind:
#:
#:   1. THE SOURCE MUST STAY ONE OBJECT. `app.py` binds this to the SAME
#:      `self.gates.rest` that `GateStack._decide` ticks and wakes and that
#:      `RestWatcher` broadcasts -- not a second scalar and NOT the `body.rest`
#:      ledger row, which is the RECORD of that object and can lag it. A
#:      late-bound callable reads the live attribute at the moment of the tick;
#:      a reference captured at construction time could not be re-pointed, and
#:      `app.start` builds the gate stack (`app.py:1864`) and the gaze relay
#:      (`app.py:2140`) 280 lines apart, so the binding must not depend on that
#:      order surviving.
#:   2. IT IS STRUCTURALLY READ-ONLY. The scalar's own object carries `wake`,
#:      `stir`, `surface` and `request_doze`. The wake path is the scalar's
#:      business and not the gaze policy's: handing the driver the object would
#:      make "the head may not wake the robot" a convention instead of a type.
#:   3. IT KEEPS THE GATE STACK OUT OF THIS MODULE. `from ..turn.gates import
#:      RestScalar` here is LATENTLY CYCLIC -- `body/gaze_policy` ->
#:      `turn/gates` -> (`gates.py:99`) `from ..body import frames` ->
#:      `body/__init__` -> `body/gaze_relay` -> `body/gaze_policy`. Probed on
#:      2026-10-02 it does not in fact raise, but only because
#:      `turn/__init__` imports `.engine` before `.gates` and `.engine` already
#:      loads `brain.body` to completion, so `gates.py:99` is a cache hit and
#:      the chain never re-enters this module. That is an accident of one
#:      import order, not a guarantee. It also costs: importing `turn.gates`
#:      pulls 103 `brain.*` modules, asyncio and the gateway into what is
#:      otherwise a module of geometry.
#:   4. THE TEST DRIVES THE REAL SCALAR THROUGH IT. A lambda over a real
#:      `RestScalar` means the test exercises the shipped dynamics (decay,
#:      hysteresis, `wake`) with no type coupling here and nothing stubbed.
RestRead = Callable[[], tuple[float, bool]]

#: TASK 226: the look-aside period band as of NOW, or None for "no asides in
#: this band". Wired to `social/moment.py:glance_aside_period_s`, which owns the
#: bands and the speaking and rest modifiers; read at the moment an aside is
#: drawn, never cached, so the cadence follows `f` and the robot's own speech
#: instead of freezing at whatever they were when the policy was set.
#:
#: **IT TAKES THE DRIVER'S OWN REST FACTOR** rather than reading rest for
#: itself. The driver already computed `rest_factor(depth)` from `_rest()` this
#: tick, and two readings of one quantity taken microseconds apart is the
#: shared-input fault with nothing gained: the cadence and the slew that
#: executes it must scale by the SAME number or the aside stretches while the
#: head does not. `f` and `robot_speaking` are the caller's to supply --
#: `robot_speaking` is NOT retained on the `Moment` (it is threaded through the
#: decision pass from the scene's `conversation.speaking` and discarded), so a
#: wiring that read it off the moment would read a value that is not there.
AsideBandRead = Callable[[float], "tuple[float, float] | None"]

#: TASK 226: how long to wait before asking the cadence seam again after it
#: returned None. Two seconds, and the number is bounded on both sides rather
#: than picked: shorter and a quiet `Explore` pays a store read for nothing
#: several times a second; longer and the first aside after `f` climbs back
#: into the trailing band is delayed by the recheck instead of by the band,
#: which would be this module deciding a cadence that `glance_aside_period_s`
#: owns. Two seconds is under a third of the shortest band's floor (6 s), so
#: the delay it can add is smaller than the jitter already in the draw.
ASIDE_RECHECK_S = 2.0

#: BRIEF 378: is the addressing gate's conversation OPEN (or OPENING)? The same
#: `() -> bool | None` the relay stamps on every frame (`GateStack.
#: conversation_open`, contract 4.15): True open, False closed, None cannot say.
#: Read per tick, never cached, the seam shape of `rest_read` and `aside_band`.
ConversationRead = Callable[[], "bool | None"]

#: BRIEF 378 (decision 146, "the face should always face the object being
#: looked at"): THE CAMERA'S HALF-ANGLE. Not typed here: it is half the head
#: camera's horizontal field of view, `perception_views.HEAD_CAMERA_HFOV_DEG`
#: (98 deg, IMX708 wide, with its provenance at that constant). Read lazily
#: through `frame_half_angle_deg`, because `brain.console` imports `brain.body`
#: and a module-level import the other way is a cycle.
def frame_half_angle_deg() -> float:
    """Half the head camera's horizontal field of view, in degrees."""
    from ..console.perception_views import HEAD_CAMERA_HFOV_DEG

    return float(HEAD_CAMERA_HFOV_DEG) / 2.0


def open_aside_bound_deg() -> float:
    """BRIEF 378: how far an aside may take the head from him in an OPEN conversation.

    The face stays inside the camera frame while the head is away: a face at
    bearing F seen by a head at A sits at F - A in the camera, which is inside
    the frame while |F - A| is under the half-angle. The bound is HALF the
    half-angle -- his face stays in the inner half of the frame -- because the
    edge of the frame is where the face detector loses a face that is half cut
    off, and the body's 5 to 10 % HFOV tolerance (`body/motion/gaze.py`'s
    `TARGET_GAIN` note) is spent at the edge and not at the centre. At 98 deg
    this is 24.5 deg. Derived from the half-angle, never typed.
    """
    return frame_half_angle_deg() / 2.0


#: BRIEF 378: "at most one a minute" while the conversation flag is open. The
#: brief's own number. Outside an open conversation the band alone decides.
OPEN_ASIDE_MIN_GAP_S = 60.0


#: BRIEF 386: does the room still hold `who` present? `(who, since, at) ->`
#: one of `ROOM_HOLDS`, `ROOM_LEFT` (a `person.leave` naming him was written
#: after `since`, his last face sent), `ROOM_EXPIRED` (the room's own
#: `IDENTITY_LINGER_S` test, `turn/binder.room_holds`, no longer holds him), or
#: None for "cannot say", which releases: presence unknown is not presence.
#: `brain/app.py` owns the store reads; this module stays geometry.
RoomHoldRead = Callable[[str, float, float], "str | None"]
ROOM_HOLDS = "holds"
ROOM_LEFT = "left"
ROOM_EXPIRED = "expired"

#: BRIEF 386: is the face key `key` bound to the identity `who` in the room
#: (`entities[key].merged_into == who`)? `(key, who) -> bool | None`.
BoundRead = Callable[[str, str], "bool | None"]

#: BRIEF 386: how often a hold re-reads the room. The release it waits for is
#: perception's `person.leave` (42 s after the last sighting) or the 600 s
#: linger, so a second of lag is noise against either, and a ledger query per
#: 0.1 s poll for the length of a departure is not.
ROOM_RECHECK_S = 1.0




#: TASK 226 STEP 2: is a turn of HIS in flight right now?
#:
#: Design 3.1: "somewhat more often while the robot speaks (a speaker looks away
#: to think; a listener looks at the speaker)". The first half is the band's,
#: halved inside `glance_aside_period_s`. The second half is THIS: while HE
#: speaks the robot keeps looking at him, so a due aside is DEFERRED rather than
#: dropped -- the draw stands and fires when he stops. Dropping it would make a
#: talkative person produce fewer asides for ever, which is backwards: a listener
#: who never looks away is the stare 226 exists to end, just with a better excuse.
AsideDeferRead = Callable[[], bool]

#: The knob. OFF in code: the relay then runs `Follow(None)`, which passes
#: every face frame exactly as before this module existed. `1` makes the boot
#: policy `Explore`, the design's default for "available". Read by
#: `brain.app.Config.from_env` with this constant as the key.
POLICY_ENV = "BRAIN_GAZE_POLICY"

#: The head's reach for an explore target, in degrees either side. `idle.py`'s
#: `REFRESH_YAW_MAX_RAD` (60 deg), the body's own number for the same job.
YAW_MAX_DEG = 60.0
#: BRIEF 640 (decision 240; Ryan, 2026-11-25: "I'd like to add a slight upward
#: looking bias towards looking around. The robot is usually below any people
#: around it not directly at head-height"). THE CENTRE OF EVERY IDLE VERTICAL
#: CHOICE, in the gaze target's frame (contract 4.10, `+pitch_deg = UP`). In
#: that frame a pitch is the elevation of the thing looked at: perception sends
#: a face at its measured elevation (`perception/gaze.py:head_frame_target`,
#: through the MEASURED pose) and the head is commanded there, so 0.0 is level
#: and this is 8 degrees above it -- the planning session's starting figure.
#: The head's own rest pose is the body's and is not this (`SLEEP_PITCH_DEG`).
#: Against the head camera's vertical field (`camera_vertical_field_deg`,
#: 65.8 deg, so 32.9 either side of the camera's axis): the head stands lower
#: than its target by the body's 5 deg pitch offset and 0.95 gain
#: (`headframe.py`), so at this centre the camera's axis is about 2.6 deg above
#: level and the frame's top edge about 35.5 deg up, where before 640 (centre
#: +2) they were 3.1 deg below level and 29.8 up.
PITCH_CENTRE_DEG = 8.0
#: The spread about that centre, unchanged: the band before 640 was -6 to +10.
PITCH_SPREAD_DEG = 16.0
#: The pitch band an explore target is drawn from before the face map holds
#: enough (`FaceMap`): 0 to 16 deg, centred `PITCH_CENTRE_DEG` up.
PITCH_RANGE_DEG = (PITCH_CENTRE_DEG - PITCH_SPREAD_DEG / 2.0,
                   PITCH_CENTRE_DEG + PITCH_SPREAD_DEG / 2.0)
#: BRIEF 640: no idle choice, biased or learned, asks for a pitch past this. The
#: body's limiter (629c) is the authority and clips whatever reaches it; this
#: keeps the idle head's ASK inside the limiter's position bound, never the
#: other way round: 30 deg through the body's `TARGET_GAIN` (0.95) is 0.497 rad
#: of pitch channel, under its 0.6 rad soft limit with the mood posture's
#: 0.045 on top (`tests/rules/test_640_*` holds it against the body's numbers).
PITCH_REACH_DEG = 30.0


def camera_vertical_field_deg() -> float:
    """BRIEF 640: the head camera's vertical field, derived, never typed.

    The same 98 deg horizontal field (`frame_half_angle_deg`) over the 16:9
    frame every branch of the Pi's graph serves (`perception/pixel_scale.py`,
    2304x1296): `2 atan(tan(49 deg) * 9 / 16)`, 65.8 deg.
    """
    half = math.radians(frame_half_angle_deg())
    return math.degrees(2.0 * math.atan(math.tan(half) * 9.0 / 16.0))
#: How fast an EXPLORE (or `Away`) target moves: HALF `idle.py`'s
#: `REFRESH_SLEW_DEG_PER_S` (35 deg/s), which is where this started. The relay
#: steps the target toward the goal at this rate rather than jumping, so the
#: body's springs see a moving target and not a 60-degree step.
#:
#: WHY HALF. Ryan watched an hour of live `Explore` (`BRAIN_GAZE_POLICY=1`
#: from 05:49:42Z) and rejected the rendering on 2026-10-02: "I would say the
#: robot is a little too active in looking around right now while idle. I
#: would half the frequency of movement and speed of movement for these idle
#: motions". This is the SPEED half; `EXPLORE_PERIOD_S` is the frequency half.
SLEW_DEG_PER_S = 17.5
#: `Orient` keeps the body's original 35 deg/s, and this is the one place the
#: two differ. An orient is a REFLEX toward a sound, not an idle motion: it is
#: not what Ryan was watching, and halving it would break it arithmetically.
#: `orient.py`'s `ORIENT_TTL_S` is 3.0 s and its reach is +-`YAW_MAX_DEG`
#: (60 deg), so 60 deg takes 1.71 s at 35 deg/s and 3.43 s at 17.5 -- the head
#: would be handed back before it ever arrived at the bearing it turned for.
ORIENT_SLEW_DEG_PER_S = 35.0
#: The longest step the slew takes in one call; a stalled loop must not turn
#: into one large jump (`idle.py`'s `REFRESH_SLEW_DT_MAX_S`).
SLEW_DT_MAX_S = 0.2
#: How often a synthetic target is pushed: perception's measured fresh rate
#: (contract 4.10, 5.5 Hz), so the body sees the same cadence either way.
SYNTH_PERIOD_S = 0.18
#: A synthetic target's `ttl_ms`: perception's `TARGET_TTL_MS`, so a relay
#: that stops pushing releases on the body exactly as perception's would.
SYNTH_TTL_MS = 400
#: A face frame newer than this means a person is present for a check-in.
PRESENT_S = 2.0

#: BRIEF 469 (decision 179 and its ruling): MOVE, THEN LOOK. The camera rides
#: the head, and perception's target is the head pose it last RECEIVED plus the
#: face's bearing in an image CAPTURED up to ~170 ms earlier
#: (`perception/gaze.py:head_frame_target`). A frame captured while the head
#: was still moving therefore carries the head's own motion back as a new
#: demand, and passed straight through at the body's gain 0.95 that is a loop:
#: Ryan's "it looks at it's taret and wobbles on a exact 3hz frequency". So
#: under `Follow` a face frame opens a new look only when it was captured
#: after the head settled on the last target sent; the step it sends is
#: `FOLLOW_STEP_FRACTION` of the error, so the loop cannot overshoot; and an
#: error inside `FOLLOW_DEADBAND_DEG` (yaw and pitch) sends nothing new. Every
#: frame that opens no look re-sends the LAST target sent with the new frame's
#: `ts`, so the body's 400 ms TTL never lapses into WAITING while he sits still.
#: No exponential mean: smoothing is delay, and delay is what feeds the loop.
FOLLOW_DEADBAND_DEG = 2.0
FOLLOW_STEP_FRACTION = 0.5
#: A not-moving pose this soon after a move was sent predates the move (link,
#: body tick, `pose_out`'s 10 Hz): it is not the settle edge.
FOLLOW_MOVE_START_S = 0.15
#: With no pose stream (`note_pose` never called, or silent this long), the head
#: is taken to have settled this long after the move was sent -- the move's own
#: end, estimated from the head's ~86 deg/s spring on a deadband-sized step.
FOLLOW_SETTLE_FALLBACK_S = 0.5
#: A move whose settle is never seen (a pose stream stuck `moving`, a person
#: walking) is taken as settled at this age, so the head can never freeze.
FOLLOW_SETTLE_MAX_S = 1.0
#: A `frame_ts` further than this from the relay's clock is not a capture time
#: on this box's clock; the frame's arrival is used instead.
FOLLOW_CAPTURE_SANE_S = 5.0
#: The last target sent older than this is not where the head is: the next face
#: frame is an acquisition and is sent whole.
FOLLOW_STALE_S = PRESENT_S
#: BRIEF 469 (3), ONE WHO: a named (`id:`) face frame seen this recently means a
#: named person is present, and while one is, `Follow`'s `who` is never an
#: unnamed key (459's and 468's rule: his own face mints them).
NAMED_PRESENT_S = PRESENT_S
#: BRIEF 386: how long his face may go unsent before the hold pushes his last
#: bearing. DERIVED, not picked: the body releases a target `ttl_ms` past its
#: `ts` (`body/motion/gaze.py`'s TTL release, perception's 400 ms, the same as
#: `SYNTH_TTL_MS`), so the first hold push has to leave at least one push period
#: (`SYNTH_PERIOD_S`) before that deadline. 0.22 s.
HOLD_GAP_S = SYNTH_TTL_MS / 1000.0 - SYNTH_PERIOD_S
#: `Away` keeps its targets at least this far from the person's last bearing.
AWAY_CLEAR_DEG = 35.0
#: `ExploreBuckets`, ported from `body/motion/idle.py`: twelve buckets over
#: +-120 deg, of which the reachable ones are used.
N_BUCKETS = 12
BUCKET_RANGE_DEG = 120.0
#: The "available" rendering: a new explore goal every 8-20 s, a check-in
#: every 30-90 s held 1.5 s. The design's 3.3 says 4-10 s for the goal and
#: that is what went live; Ryan rejected it as too active (see
#: `SLEW_DEG_PER_S`) and this is the FREQUENCY half of his halving. The
#: check-in cadence he did not complain about and it is unchanged.
#: **DOUBLED TO 16-40 s BY RYAN (task 142 Part 1, RYAN-DECISIONS 43)**, who asked for a
#: calmer head: at 8-20 s the room-watching robot picked a new goal three to seven times a
#: minute. The check-in cadence he has never complained about and is unchanged, so the
#: ratio between "look somewhere new" and "look back at the person" doubles too.
EXPLORE_PERIOD_S = (16.0, 40.0)
CHECKIN_S = (30.0, 90.0)

#: **TASK 210 RULING 3: THE ARRIVAL GLANCE.** A person the robot has no focus
#: history for, appearing while it is exploring or looking away, is looked at
#: once -- "a new person is detected" (design 67). Without this a stranger
#: waits for the next CHECK-IN, which is `CHECKIN_S` above: 30 to 90 s of a
#: robot that has plainly seen somebody arrive and does not turn its head.
#: That wait is the stranger's path and was never Ryan's, which is why
#: results 210 found his own look latency fine (a median 1,463 ms over 24
#: arrivals) while his report was about a robot that seemed not to notice.
#:
#: **GATED ON THE MINT, NOT ON A TIMER, AND THAT IS RULING 1's LESSON REUSED.**
#: A glance is owed to a PERSON. Perception mints `anon:<pid>` (or resolves
#: `id:<name>`) once a track has earned it; before that a `track:` handle is a
#: candidate that may be a coat on a chair, and gx10-1's replay arm caught the
#: arrival WAKE firing on exactly such a handle 19 s before the person behind
#: it minted. So a ghost that never mints is glanced ZERO times by
#: construction rather than by a 2 s timer somebody has to keep correct, and
#: a flickering track draws one glance when its person appears, not one per
#: flicker.
GLANCE_KEY_SPACES = ("id:", "anon:")

#: How long a `who` stays in the driver's focus history, after which an
#: arrival is a new arrival and earns another glance. **NOT INVENTED HERE**:
#: it is the 600 s the reappear refractory already uses for the same judgement
#: one layer up (task 36's `person.reappear` window, kept by 210 ruling 1(c)),
#: so a person who steps out and comes back inside ten minutes is the same
#: visit to the head as to the roster. Declared rather than imported because
#: `brain` must not import `perception`; the two are held together by this
#: comment and by `test_social_gaze_arrival_glance.py`, which names the
#: precedent.
GLANCE_HISTORY_S = 600.0
CHECKIN_DWELL_S = 1.5

#: HOW LONG THE SLEEP DRIFT TAKES. **RYAN, RYAN-DECISIONS 68, 2026-10-13,
#: verbatim: "no, it should drift into a sleep pose with head centered."** It
#: sits beside `EXPLORE_PERIOD_S` because it is the same kind of number -- the
#: period of one idle motion -- and not beside the slew constants, because what
#: Ryan ruled on is the DURATION of the move into sleep and the rate below is
#: derived from it rather than chosen.
#:
#: 6.0 s, and the reach it has to cover is `YAW_MAX_DEG` (60 deg), so the drift
#: completes from ANYWHERE the head can be inside one period. It is slower than
#: `SLEW_DEG_PER_S` (17.5 deg/s) on purpose: a head falling asleep must not move
#: faster than the same head watching the room, which is the whole of Ryan's
#: 2026-10-02 halving.
SLEEP_DRIFT_S = 6.0
#: The rate the drift runs at, DERIVED so the two cannot disagree: the worst
#: case in the envelope divided by the period Ryan ruled on. 10.0 deg/s.
SLEEP_SLEW_DEG_PER_S = YAW_MAX_DEG / SLEEP_DRIFT_S

#: WHERE THE DRIFT ENDS, in pitch, AND WHY IT IS NOT A NUMBER PICKED HERE.
#: Yaw is 0 -- "head centered" has one meaning -- and pitch is THE HEAD'S OWN
#: REST POSE, expressed in the convention THIS FRAME IS READ IN.
#:
#: **TWO CONVENTIONS MEET AND ONE AXIS IS INVERTED BETWEEN THEM**
#: (`body/src/body/motion/headframe.py`, which exists to say so): the body's
#: motion CHANNELS are `+pitch = head DOWN`, while contract 3.5/4.10 -- which
#: is what a 4.10.1 gaze target like this one carries -- is `+pitch_deg = UP`.
#: The body owns one rest-pitch constant across that boundary,
#: `manager.py:147` `HEAD_PITCH_OFFSET_RAD = math.radians(5.0)`, "a global
#: head-pitch offset applied right before pose is sent to the SDK ... +pitch =
#: head down on this hardware".
#:
#: **THE OFFSET IS APPLIED ON EXACTLY ONE SIDE, AND IT IS NOT THIS ONE.**
#: Inbound, a gaze target becomes channel radians at `motion/gaze.py:302`
#: through `headframe.to_channels` (`pitch_rad = -radians(pitch_deg)`) and the
#: offset is NOT subtracted; outbound, `motion/pose_out.py:222` adds it through
#: `headframe.commanded_pitch_rad` before building the `pose` frame. So:
#:
#:   * the gaze target that commands the head's rest pose (channel pitch 0, the
#:     pose with no pitch voice pulling at all) is `pitch_deg = 0.0` -- THIS
#:     constant;
#:   * that same pose READS BACK on `body.pose` as `pitch_deg = -5.0`, which is
#:     the number to expect from the live instrument and NOT the number to
#:     send. Sending -5.0 would command 5 deg BELOW rest, nodding the head
#:     down into sleep instead of centring it.
#:
#: Named rather than written as a bare `0.0` at the use site for exactly that
#: reason: the two readings differ by five degrees and the next reader must not
#: have to re-derive which one this is.
#:
#: The SLEEP POSE ITSELF -- the head sinking, the ~25 deg up-tilt, the antenna
#: droop, the breathing fade -- is the body's and already runs at `resting`
#: (`motion/voices.py:606` `RestingVoice`, `config.py:100`
#: `rest_pitch_target = -0.55` rad of channel). This constant deliberately does
#: NOT go there: the gaze policy's job at sleep is to stop contributing a
#: bearing of its own, and a gaze target chasing the doze pose would be a
#: second speller of a pose the body renders.
SLEEP_PITCH_DEG = 0.0


# ---- the idle head and the rest scalar ------------------------------------
#
# RYAN'S SECOND RULE ON THE IDLE HEAD, verbatim, 2026-10-02 07:1xZ: "more
# feedback on the looking around, if the robot is falling asleep it should
# essentially stop moving. The closer to falling asleep, the less the movement.
# Once the eyes are blank it should stop completely."
#
# Two clauses, and they are two different mechanisms:
#
#   * THE GRADIENT. `Explore` (and `Away`, which is explore with an exclusion)
#     is scaled by `rest_factor(depth) == 1 - depth`: the period is DIVIDED by
#     it (sleepier means longer between goals) and the yaw amplitude and the
#     slew rate are MULTIPLIED by it (sleepier means smaller and slower).
#   * THE STOP. At `resting` true -- the one boolean that also turns the eyes
#     off -- EVERY policy stops: `Explore` and `Away` pick no goal, `Orient` is
#     off, and `Follow`/`Glance` stop passing perception's face frames. Not
#     less: none. A sleeping robot does not turn to a sound and does not track
#     whoever walks past.
#
#     **AND THE STOP IS A DRIFT, NOT A FREEZE.** RYAN-DECISIONS 68,
#     2026-10-13: "no, it should drift into a sleep pose with head centered."
#     The head slews to yaw 0 / `SLEEP_PITCH_DEG` over `SLEEP_DRIFT_S` and then
#     pushes nothing at all; the sleep pose itself (sink, up-tilt, antenna
#     droop, breathing fade) is the body's `RestingVoice` and is not spelled
#     here. Before 176 the stop was immediate and silent from the first resting
#     tick, which froze the head wherever the last target was -- the 27.449 s
#     stare Ryan reported on 2026-10-13. See `_asleep`.
#
# WHY THERE IS NO FLOOR UNDER `1 - depth`, WHICH IS ALSO WHY THE GRADIENT MEETS
# THE STOP WITHOUT A CLIFF. The period divides by the factor, so a factor of
# zero is a division by zero and has to be answered. The answer is NOT a small
# epsilon chosen for arithmetic safety, and it is not read off the hysteresis
# either; it falls out of the scalar's own curve once that curve is actually
# read (`gates.py:742` and `:892-898`):
#
#     depth   = clamp((drowsy_at - W) / (drowsy_at - rest_at), 0, 1)
#     resting = W < rest_at                     (entering)
#             = W < rest_at + HYST_BAND         (while resting -- the exit)
#
# `depth` reaches 1.0 at exactly `W == rest_at`, and `resting` turns true at
# exactly `W < rest_at`. THE TWO COINCIDE: the factor hits zero at the same W
# where the motion stops anyway. So the gradient already runs continuously down
# to zero motion and hands over to the stop at the same point -- there is no
# cliff to remove, and a floor would CREATE one. Flooring at the hysteresis
# EXIT factor (`HYST_BAND / (drowsy_at - rest_at)` = 0.30 with the shipped
# 0.06/0.35/0.15) would pin the factor at 0.30 for all depth >= 0.70, and the
# robot is awake and exploring across that whole band for 20.2 minutes at the
# shipped tau (3600 s: W 0.21 -> 0.15) -- the last twenty minutes before it
# falls asleep, which is precisely the stretch he is watching.
#
# So `rest_factor` is exactly `1 - depth`, and the division is never performed
# at zero: `_explore_step` answers factor 0 by its own limit -- the goal is the
# origin, the slew rate is 0, and the interval between DISTINCT goals is
# therefore infinite, which is what "divided by `1 - depth`" says as
# `depth -> 1`. The head holds its last target and moves no further; `resting`
# then stops the push entirely. No constant was invented, nothing can divide by
# zero, and the goal SCHEDULE stays finite so a wake re-arms it (see the
# comment at that branch for why `math.inf` there would freeze the head).
#
# (Reachability, for whoever reads this next: `depth == 1.0` with `resting`
# still false is the single point `W == rest_at` EXACTLY. On the live robot W
# arrives there by exponential decay, so it is a measure-zero float
# coincidence -- the guard is for correctness, not for a state the robot sits
# in. `tests/rules/test_social_gaze_rest.py` reaches it on purpose.)


def rest_factor(depth: float) -> float:
    """`1 - depth`, clamped into [0, 1]. The scale on every idle motion.

    Zero is a legal answer and means "do not move and do not pick a new goal";
    see the block above for why there is no floor under it.
    """
    return 1.0 - max(0.0, min(1.0, float(depth)))


# ---- the policies ---------------------------------------------------------


@dataclass(frozen=True)
class Follow:
    """Pass the face frames of `who`, or of anyone when `who` is None."""

    who: str | None = None
    kind: str = "follow"


@dataclass(frozen=True)
class Glance:
    """Pass `who`'s face for `dwell_s`, then `then` (None: the previous one).

    BRIEF 452 RULING (6): OR A THING. With `yaw_deg` set the glance is at a
    BEARING -- a scene object resolved by its `label` (`look.glance_for`, the
    `[LOOK:]` tag's own route and hold) or a bearing given outright: the head
    slews to it as an `Orient` does, passes no face while it dwells, and
    returns. A person glance (`yaw_deg` None) is exactly what it always was.
    """

    who: str | None
    dwell_s: float
    then: Any = None
    kind: str = "glance"
    label: str | None = None
    yaw_deg: float | None = None
    pitch_deg: float = 0.0


def is_bearing_glance(policy: Any) -> bool:
    """BRIEF 452 (6): a `Glance` at a bearing (an object), not at a face."""
    return isinstance(policy, Glance) and policy.yaw_deg is not None


@dataclass(frozen=True)
class Explore:
    """Watch the room; check in on a present face now and then."""

    period_s: tuple[float, float] = EXPLORE_PERIOD_S
    checkin_s: tuple[float, float] = CHECKIN_S
    checkin_dwell_s: float = CHECKIN_DWELL_S
    kind: str = "explore"


@dataclass(frozen=True)
class Away:
    """Explore, avoiding `who`'s bearing; never pass `who`'s frames."""

    who: str | None
    period_s: tuple[float, float] = EXPLORE_PERIOD_S
    kind: str = "away"


@dataclass(frozen=True)
class Orient:
    """One target at a bearing for `ttl_s` (a sound, A2), then `then`."""

    yaw_deg: float
    pitch_deg: float = 0.0
    ttl_s: float = 3.0
    then: Any = None
    kind: str = "orient"


Policy = Follow | Glance | Explore | Away | Orient

#: The default when the knob is off: today's behaviour, every face passed.
FOLLOW_ANY = Follow(None)


def boot_policy(enabled: bool) -> Policy:
    """`Explore()` when the knob is on, else `Follow(None)` (today)."""
    return Explore() if enabled else FOLLOW_ANY


def describe(policy: Policy) -> dict[str, Any]:
    """The row a policy change writes: its kind and its target key, no more.

    No bearing of a person goes into the row (the plan's A1 "Rows" line):
    `room_now` already carries where people are, and a second copy in the
    ledger is a second place to wipe.
    """
    out: dict[str, Any] = {"policy": policy.kind}
    who = getattr(policy, "who", None)
    if who is not None:
        out["who"] = who
    if isinstance(policy, Glance):
        #: An object's LABEL, never its bearing: the row carries kinds and keys.
        if policy.label is not None:
            out["label"] = policy.label
        out["dwell_s"] = round(float(policy.dwell_s), 3)
    if isinstance(policy, Orient):
        out["ttl_s"] = round(float(policy.ttl_s), 3)
    return out


# ---- frames ---------------------------------------------------------------


#: rules 5's top rung, DUPLICATED HERE FOR THE REASON `brain/row_keys.py` is
#: duplicated in `perception/`: there is no package both may import, and this
#: module imports only `. import v2`. The three copies are
#: `perception/people.py:387` (the WRITER of the key), this one, and
#: `brain/tools/enrolment.py:209`; the last two are held equal by
#: `tests/rules/test_social_gaze_policy.py::test_the_id_prefix_is_one_constant`,
#: which is the bargain the two `row_keys` modules already make.
ID_KEY_PREFIX = "id:"

#: The frame's OTHER handle, for a person perception has not named. It is the
#: WIRE track id (`perception/gaze.py:_wire_track_id` maps the tracker's 6-hex
#: id to the contract's integer), so it is deliberately NOT rules 5's `tr:`
#: rung: nothing can turn it back into the tracker's id, and a policy naming an
#: unnamed person therefore still waits. See `frame_who`'s docstring.
TRACK_WHO_PREFIX = "track:"


def frame_who(frame: Frame) -> str | None:
    """Who a perception frame is about, **IN ROSTER-KEY SPACE**: `id:<label>`,
    else `track:<track_id>`, else None.

    **THE `id:` IS WHY THIS FUNCTION EXISTS AND WHAT IT USED TO GET WRONG.**
    This returned the bare `label` until 2026-10-09, and every `Follow` L3 can
    render carries a ROSTER KEY: `moment.MomentTask.tick` takes `present` off
    `social.scene`'s people, whose `who` is `id:<name>` by
    `social/scene.py:scene_person`'s own docstring ("`who` is the roster key as
    `room_now` already carries it"), and `render` passes it straight into
    `Follow(who=who)`. So `on_frame`'s `passes = policy.who is None or who ==
    policy.who` compared `'Ryan'` against `'id:Ryan'` and was False for EVERY
    frame: measured live on 2026-10-09 with Ryan in the room, the wire carrying
    `label='Ryan'`, `track_id=6` on all 16 frames of the document at 16:16:15Z
    and `social.scene`'s `who` reading `'id:Ryan'` at 16:17:27Z. The symptom is
    a head that never moves while `/health` says `policy: follow`.

    **IT IS NOT THE INVENTED JOIN `moment.py:1388` FORBIDS.** That warning is
    about `"id:" + slug`, where the slug is a DIFFERENT STRING from the label
    (`slug('Ryan Rondeau')` is `ryan-rondeau`). The frame's `label` is
    `entity.identity`, which is `track.label` (`perception/people.py:315`), and
    `perception/people.py:386-387` builds the roster key from that same
    attribute: `if track.status == STATUS_KNOWN and track.label: return
    f"id:{track.label}"`. One expression, one source string -- so this is the
    key by construction and not a join across two namespaces.

    **THE OTHER HALF IS CLOSED BY THE FRAME, TASK 224, AND THE DOCSTRING
    ABOVE IS HISTORY FROM HERE DOWN.** It used to say a person perception had
    not named was unreachable, because `anon:<pid>` was a rung the frame could
    not spell and the wire integer was its only other handle. Contract 4.10.1
    now carries `who`, the roster key off perception's own entity row
    (`perception/gaze.py:build_target`, `PersonEntity.key`), so all three
    rungs arrive and a `Follow('anon:…')` matches the person it is about.

    **THE FALLBACK IS FOR A BRAIN THAT RESTARTED BEFORE PERCEPTION, NOT FOR A
    MISSING KEY.** The two processes publish independently, so a brain on this
    code can be handed frames from a perception that predates it; those frames
    have no `who` and the old ladder is what they can still be read by. A
    frame that carries `who` is read by it alone -- the fallback is never
    consulted beside a key, or a null `who` from a keyed producer would be
    silently rewritten into `id:<label>` and the two eras would be
    indistinguishable.

    **IT IS STILL NOT CURED BY LETTING AN UNMATCHED FRAME PASS**, which would
    take away the only thing a targeted policy does -- refuse the frames of
    the person it is not about. A frame for `anon:aaaa` under
    `Follow('anon:bbbb')` is dropped, and `test_a_frame_for_another_person_is_
    still_dropped` asserts it beside the arm that flipped.
    """
    who = frame.get("who")
    if isinstance(who, str) and who:
        return who
    #: Only a frame from a perception that predates task 224 reaches here.
    label = frame.get("label")
    if isinstance(label, str) and label:
        return f"{ID_KEY_PREFIX}{label}"
    track = frame.get("track_id")
    if isinstance(track, int) and not isinstance(track, bool):
        return f"{TRACK_WHO_PREFIX}{track}"
    return None


def _unnamed(who: Any) -> bool:
    """BRIEF 469 (3): a person key that is not a name (`anon:`, `tr:`,
    `track:`). `None` -- every face -- is not an unnamed key."""
    return isinstance(who, str) and bool(who) and not who.startswith(ID_KEY_PREFIX)


def is_face_target(frame: Any) -> bool:
    return isinstance(frame, dict) and isinstance(frame.get("target"), dict)


def is_hold(frame: Any) -> bool:
    return isinstance(frame, dict) and "hold" in frame


def is_release(frame: Any) -> bool:
    """Contract 4.10.2: perception's target release, `target: null`, once."""
    return (isinstance(frame, dict) and "target" in frame
            and frame.get("target") is None and "hold" not in frame)


def _iso(at: float) -> str:
    return v2.iso_ms(_dt.datetime.fromtimestamp(float(at), _dt.UTC))


def synthetic_target(yaw_deg: float, pitch_deg: float, *, at: float) -> Frame:
    """A 4.10.1 target the relay made: no person, no image, `frame_ts == ts`."""
    ts = _iso(at)
    return v2.build_gaze_target(
        yaw_deg=round(float(yaw_deg), 2), pitch_deg=round(float(pitch_deg), 2),
        frame_ts=ts, ttl_ms=SYNTH_TTL_MS, ts=ts)


def slew(current: float, goal: float, dt_s: float, *,
         rate: float = SLEW_DEG_PER_S) -> float:
    """Move at most `rate` deg/s toward `goal`; `dt_s` clamped.

    The default is the explore rate. The ONLY caller that passes anything else
    is the `Orient` branch of `_step_and_push`, which passes
    `ORIENT_SLEW_DEG_PER_S`. The face-follow path does not come through here
    at all: `on_frame` returns perception's frame untouched, so neither rate
    has any bearing on how fast the robot tracks a face.
    """
    step = float(rate) * min(max(0.0, dt_s), SLEW_DT_MAX_S)
    delta = goal - current
    if abs(delta) <= step:
        return goal
    return current + math.copysign(step, delta)


class Buckets:
    """`body/motion/idle.py`'s `ExploreBuckets`, in degrees, brain-side.

    Twelve azimuth buckets; the one the head points into is stamped as swept;
    the next goal is the longest un-swept reachable one. `exclude` drops the
    buckets whose centre lies within `AWAY_CLEAR_DEG` of a bearing (`Away`).
    """

    def __init__(self) -> None:
        self.swept_at: list[float | None] = [None] * N_BUCKETS

    @staticmethod
    def centre(index: int) -> float:
        width = 2.0 * BUCKET_RANGE_DEG / N_BUCKETS
        return -BUCKET_RANGE_DEG + width * (index + 0.5)

    @staticmethod
    def index_for(yaw_deg: float) -> int | None:
        if abs(yaw_deg) > BUCKET_RANGE_DEG:
            return None
        width = 2.0 * BUCKET_RANGE_DEG / N_BUCKETS
        return min(N_BUCKETS - 1, max(0, int((yaw_deg + BUCKET_RANGE_DEG) // width)))

    def sweep(self, yaw_deg: float, at: float) -> None:
        index = self.index_for(yaw_deg)
        if index is not None:
            self.swept_at[index] = at

    def coldest(self, at: float, *, exclude: float | None = None,
                weight: Callable[[int], float] | None = None) -> float:
        """The longest un-swept reachable bucket's centre.

        BRIEF 640: `weight` (the face map's `yaw_weight`, or None) multiplies
        each bucket's age, so a bucket where faces are found wins sooner. It
        never removes one: an empty bucket still wins once it is old enough,
        and a never-swept one (age infinite) still wins outright.
        """
        best: int | None = None
        best_age = -1.0
        for index in range(N_BUCKETS):
            centre = self.centre(index)
            if abs(centre) > YAW_MAX_DEG:
                continue
            if exclude is not None and abs(centre - exclude) < AWAY_CLEAR_DEG:
                continue
            swept = self.swept_at[index]
            age = math.inf if swept is None else at - swept
            if weight is not None and math.isfinite(age):
                age *= weight(index)
            if age > best_age:
                best, best_age = index, age
        if best is None:
            # Every reachable bucket is excluded: look to the far side of the
            # envelope from the person, which is what "away" means.
            side = -1.0 if (exclude or 0.0) >= 0.0 else 1.0
            return side * YAW_MAX_DEG
        return self.centre(best)


#: ---- BRIEF 640: WHERE FACES HAVE BEEN FOUND ----------------------------------
#:
#: Ryan's second half of decision 240: "or some other algorithm for looking up
#: more frequently". The idle head's choice is weighted by a slowly learned,
#: slowly fading map of the directions and elevations at which the head has
#: come to rest on a face. THE SOURCE IS THE `body.pose` LEDGER ROW (source
#: `gateway`, writer `brain.body`, `telemetry.BodyTelemetry.pose`): an edge row
#: with `moving` false (`edge` "moving": the head came to rest) under policy
#: `follow` with a `who` is one look that settled on a face, at its `yaw_deg`
#: and `pitch_deg`. Live, the same edge reaches `GazePolicyDriver.note_pose`
#: from the same telemetry call; at a start the rows of the last
#: `FACE_MAP_SEED_S` are read back (`telemetry.settled_face_poses`), so a
#: restart keeps what was learned.
#:
#: A WEIGHTING, NEVER A RULE: no counter, timer or cap decides where the head
#: may look. The map shifts the centre of the pitch draw (the spread is the
#: same) and multiplies each yaw bucket's age; the head still goes everywhere
#: it went before, only more often where faces are.

#: How fast the map fades: each look's weight halves every day, so a robot
#: moved to a new desk has re-learned most of its map in two days of company.
FACE_MAP_HALF_LIFE_S = 86400.0
#: How much the map must hold, in settled looks (faded), before it weighs
#: anything; below it the upward centre alone applies. Also the weight the
#: upward centre carries against the map once it does (a prior of this many
#: looks), so a bucket with a handful of faces moves the centre a little and
#: one with hundreds moves it to where they were. Live gx10-1 wrote 45,042 such
#: rows in the four days to 2026-11-26 (about 11,000 a day), so with company
#: this is minutes; for a robot just unpacked it is a few minutes of faces.
FACE_MAP_ENOUGH = 50.0
#: How far back a start reads the rows: four half-lives, past which a look
#: weighs under a sixteenth.
FACE_MAP_SEED_S = 4.0 * FACE_MAP_HALF_LIFE_S
#: A `body.pose` row is the pose the body SENT, offset included
#: (`body/motion/headframe.py`): `pose = TARGET_GAIN * target - offset`, the
#: body's `motion/gaze.py:TARGET_GAIN` (0.95) and `motion/manager.py:
#: HEAD_PITCH_OFFSET_RAD` (5 deg). Declared, not imported (`brain` does not
#: import `body`), and held equal to the body's by `tests/rules/test_640_*`.
BODY_TARGET_GAIN = 0.95
POSE_PITCH_OFFSET_DEG = 5.0


def target_of_pose(yaw_deg: float, pitch_deg: float) -> tuple[float, float]:
    """BRIEF 640: the gaze target (contract 4.10) that put the head at a
    `body.pose` -- the frame the map learns and the idle head chooses in."""
    return (float(yaw_deg) / BODY_TARGET_GAIN,
            (float(pitch_deg) + POSE_PITCH_OFFSET_DEG) / BODY_TARGET_GAIN)


class FaceMap:
    """BRIEF 640: per yaw bucket (`Buckets`'), the faded count of settled
    looks on a face and the faded sum of their elevations. Fades lazily: every
    read or write first ages the whole map to its instant."""

    def __init__(self, half_life_s: float = FACE_MAP_HALF_LIFE_S) -> None:
        self.half_life_s = float(half_life_s)
        self.weight = [0.0] * N_BUCKETS
        self.pitch_sum = [0.0] * N_BUCKETS
        self.at: float | None = None
        #: Looks learned live and read back at a start, for `/health`.
        self.learned = 0
        self.seeded = 0

    def _fade_to(self, at: float) -> None:
        if self.at is None:
            self.at = at
            return
        if at <= self.at:
            return
        k = 0.5 ** ((at - self.at) / self.half_life_s)
        self.weight = [w * k for w in self.weight]
        self.pitch_sum = [p * k for p in self.pitch_sum]
        self.at = at

    def learn(self, yaw_deg: float, pitch_deg: float, at: float) -> bool:
        """One look that settled on a face, in the gaze target's frame. A look
        older than the map's clock (a row read back) weighs what it has faded
        to. False when its bearing is outside every bucket."""
        index = Buckets.index_for(float(yaw_deg))
        if index is None or not math.isfinite(pitch_deg):
            return False
        self._fade_to(float(at))
        w = 0.5 ** (max(0.0, float(self.at) - float(at)) / self.half_life_s)
        pitch = max(-PITCH_REACH_DEG, min(PITCH_REACH_DEG, float(pitch_deg)))
        self.weight[index] += w
        self.pitch_sum[index] += w * pitch
        return True

    def mass(self, at: float) -> float:
        self._fade_to(float(at))
        return sum(self.weight)

    def enough(self, at: float) -> bool:
        return self.mass(at) >= FACE_MAP_ENOUGH

    def centre_deg(self, yaw_deg: float, at: float) -> float:
        """The centre of the pitch draw at this bearing: `PITCH_CENTRE_DEG`
        until the map holds enough, then the bucket's faces against the whole
        map's, each against a prior of `FACE_MAP_ENOUGH` looks."""
        if not self.enough(at):
            return PITCH_CENTRE_DEG
        prior = FACE_MAP_ENOUGH
        whole = (sum(self.pitch_sum) + prior * PITCH_CENTRE_DEG) / (sum(self.weight) + prior)
        index = Buckets.index_for(float(yaw_deg))
        if index is None:
            return whole
        return (self.pitch_sum[index] + prior * whole) / (self.weight[index] + prior)

    def yaw_weight(self, at: float) -> Callable[[int], float] | None:
        """The multiplier on each yaw bucket's age: `1 + n * share`, n the
        reachable buckets, so an even map changes no choice and a bucket with
        every face is n + 1 times as eager. None until the map holds enough."""
        if not self.enough(at):
            return None
        total = sum(self.weight)
        n = sum(1 for i in range(N_BUCKETS) if abs(Buckets.centre(i)) <= YAW_MAX_DEG)
        weight = list(self.weight)
        return lambda index: 1.0 + n * weight[index] / total

    def snapshot(self, at: float) -> dict[str, Any]:
        return {"looks": round(self.mass(at), 1), "enough": self.enough(at),
                "learned": self.learned, "seeded": self.seeded}


@dataclass
class DriverCounts:
    """Counters for `/health`; never state."""

    passed: int = 0
    dropped: int = 0
    synthetic: int = 0
    checkins: int = 0
    changes: int = 0
    #: Ticks held silent because the scalar said `resting`. The one observable
    #: on `/health` that says the stop half of the rule is in force live.
    asleep: int = 0
    #: BRIEF 459: ticks held still because the scalar said `quiet` (from the
    #: first heavy blink) while not yet `resting`: no explore goal, no orient.
    quiet: int = 0
    #: DISTINCT EXPLORE GOALS MINTED -- a bearing this driver newly chose to
    #: look at, counted once each. It is here, beside `passed`/`dropped`/
    #: `synthetic`, because THIS CLASS OWNS THE GOAL TIMER (`_next_goal_at`).
    #: `GazeRelay.snapshot()` publishing a number it does not own is the
    #: borrowed-number shape, and the relay already nests this whole dict under
    #: its `policy` key, so nothing new has to be plumbed to publish it.
    #:
    #: WHAT IT IS FOR. `social/moment.py`'s F1 ("looking at something new
    #: discharges a little restlessness") could only observe the policy
    #: BECOMING `explore`, so it shipped one discharge per EPISODE and recorded
    #: the per-GOAL version as owed (`_discharge_on_explore`'s docstring names
    #: it). This is the observable that version needs: its consumer discharges
    #: on the DELTA of this count, not on the edge into the policy.
    #:
    #: `explore_`, NOT a bare `goals`: `_explore_step` also serves `Away`, whose
    #: goals are the same act under a different policy, and F1's consumer only
    #: discharges while `kind == "explore"`. A count that moved under `Away`
    #: would hand that consumer a delta of goals it must NOT discharge for, so
    #: the restriction is in the name and enforced at the increment.
    explore_goals: int = 0
    #: TASK 226: look-asides taken while `Follow` was in force, BOOT-WIDE on
    #: this counter and not on the policy instance -- an aside is a timed state
    #: inside one `Follow`, never a policy swap, so nothing about it may reset
    #: 210's per-instance `glances`/`glances_refused`.
    asides: int = 0
    #: TASK 226: why no aside was taken, counted so a ZERO SAYS WHICH ZERO IT IS.
    #: `asides 0` alone cannot tell "the band says none in this focus state"
    #: (correct, and what `Explore` gets) from "nothing is wired" (the robot back
    #: to staring with nothing saying why). The second is possible in production:
    #: the cadence reads `f` off `self.social_moment`, which `app.py` builds only
    #: under `BRAIN_SOCIAL_MOMENT`, so with that knob off the seam is None and the
    #: asides vanish silently -- the fail-open-below-ERROR family, which this repo
    #: has five recorded instances of. These are the three readings a `/health`
    #: reader needs beside `asides`.
    asides_unwired: int = 0
    asides_no_band: int = 0
    asides_band_error: int = 0
    #: TASK 226 step 2: ticks on which an aside was due and held back because a
    #: turn of HIS was live. A FIFTH distinguishable zero -- `asides 0` with
    #: `asides_deferred` high is "he has been talking", which is the robot
    #: behaving correctly, and reads nothing like the other four.
    asides_deferred: int = 0
    #: BRIEF 378: ticks on which the deferral seam could not answer (it raised,
    #: or said None). Such a tick DEFERS -- fails closed -- because the failure
    #: it replaces is the robot looking away while he speaks: from 226 to 378
    #: the seam's import failed on every call and read False, so three asides
    #: fired inside his sentences with nothing on `/health` but `last_error`.
    asides_defer_failed: int = 0
    #: BRIEF 378: ticks a due aside was held because the conversation flag is
    #: open and the last aside was under `OPEN_ASIDE_MIN_GAP_S` ago.
    asides_spaced: int = 0
    #: BRIEF 378: asides whose dwell ended with the RETURN sent to his last
    #: bearing. Beside `asides`, so `asides - aside_returns` is the asides that
    #: had no bearing to come back to (or are still in flight).
    aside_returns: int = 0
    #: BRIEF 386: his face lost while the room holds him -- holds begun, each
    #: one keeping his last bearing as the target so the body's TTL never
    #: lapses; and how each ended. `released_on_leave` a `person.leave` naming
    #: him, `released_on_expiry` the room's linger, `hold_resumed` his face
    #: back, `hold_room_unknown` a room read that could not say (released).
    held_after_loss: int = 0
    released_on_leave: int = 0
    released_on_expiry: int = 0
    hold_resumed: int = 0
    hold_room_unknown: int = 0
    #: BRIEF 386: face frames passed under `Follow(who)` because their key is
    #: bound to `who` (a re-keyed track), counted once per key per `Follow`.
    rekeyed_followed: int = 0
    #: BRIEF 469: Follow face frames that opened a new look (a MOVE); that were
    #: inside the deadband of the last target sent (re-sent HELD); and that
    #: were captured before the head settled on the last move (re-sent held).
    follow_moves: int = 0
    follow_held: int = 0
    follow_unsettled: int = 0
    #: BRIEF 469 (3): a `Follow` naming an unnamed key while a named person
    #: was present, replaced by the named one.
    unnamed_refused: int = 0


class GazePolicyDriver:
    """The policy in force, and what it does with each frame and each tick.

    Two calls from the relay, both with the relay's clock:

      * `on_frame(frame, at)` for every perception frame that passed the
        cursor: returns the frame to push, or None to drop it;
      * `tick(at)` once per poll: returns a synthetic frame when one is due.

    Deterministic under an injected `rng`, so a test's sequence is the robot's.
    """

    def __init__(self, policy: Policy = FOLLOW_ANY, *, rng: random.Random | None = None,
                 on_change: Any = None, at: float = 0.0,
                 rest: RestRead | None = None,
                 aside_band: AsideBandRead | None = None,
                 aside_dwell: tuple[float, float] | Callable[[], tuple[float, float]]
                 | None = None,
                 on_aside: Any = None,
                 aside_defer: AsideDeferRead | None = None,
                 conversation: ConversationRead | None = None,
                 room_hold: RoomHoldRead | None = None,
                 bound: BoundRead | None = None,
                 on_look_around: Callable[[float], Any] | None = None) -> None:
        self.rng = rng or random.Random()
        #: BRIEF 668: told each time an idle goal is chosen (`_explore_step`),
        #: the opening where it would otherwise look around: the brain's
        #: `body.look_first.LookFirst.opening`, which may take a close look
        #: there. None on every caller that wired none: the head as before.
        self.on_look_around = on_look_around
        #: BRIEF 386: the room's hold on him, and his re-keyed tracks. Both
        #: None on every caller that is not `brain/app.py`: no hold, no
        #: re-key, the pre-386 head.
        self.room_hold = room_hold
        self.bound = bound
        #: BRIEF 386: HIS last face sent under `Follow(who)` -- when and where.
        #: Not `last_face_*`, which any face frame moves, dropped or not.
        self._his_who: str | None = None
        self._his_sent_at: float | None = None
        self._his_yaw = 0.0
        self._his_pitch = 0.0
        #: The hold in force (when it began), whether this loss's hold has
        #: been released (re-armed by his face), the cached room reading, and
        #: the keys the room has bound to him under this `Follow`.
        self._hold_since: float | None = None
        self._hold_spent = False
        self._room_read_at: float | None = None
        self._room_state: str | None = None
        self._bound_keys: set[str] = set()
        #: When the last synthetic target went out, so a hold starting right
        #: after his face knows the head is on his face and not mid-slew.
        self._last_synth_at: float | None = None
        #: `(depth, resting)` from the brain's one in-process `RestScalar`, or
        #: None for "awake". See `RestRead`. READ ONLY, never ticked or woken
        #: from here: the wake path is the scalar's own business.
        self.rest_read = rest
        #: BRIEF 459: the last face bearing `_follow_scaled` / `_follow_step` sent.
        self._follow_sent: tuple[float, float] | None = None
        #: BRIEF 469: when a Follow target last went out (a move or a held
        #: re-send), when the last MOVE went out, and when the head was seen
        #: settled on it (None: not yet). `_pose_moved` is whether a pose since
        #: that move said `moving`; `_pose_seen_at` the last pose at all.
        self._follow_sent_at: float | None = None
        self._follow_moved_at: float | None = None
        self._follow_settled_at: float | None = None
        self._pose_moved = False
        self._pose_seen_at: float | None = None
        #: BRIEF 469 (3): `id:` key -> when a face frame of theirs was last seen.
        self._named_seen: dict[str, float] = {}
        #: **TASK 226: THE LOOK ASIDE'S CADENCE, READ LIVE AND NOT COPIED.**
        #:
        #: `social/moment.py:glance_aside_period_s` is the one owner of the bands
        #: (`rows.GLANCE_ASIDE_HIGH_S` 15-40 s, `GLANCE_ASIDE_TRAILING_S` 6-12 s,
        #: halved while the robot speaks, stretched by `rest_factor`). This module
        #: CANNOT import it: `social/moment.py:62` already imports from this file,
        #: so the dependency runs social -> body and the reverse is a cycle. The
        #: seam is therefore forced by the layering rather than chosen, which is
        #: the same shape `brain/room_sight.py` took for task 230.
        #:
        #: AND IT IS A READER, NOT A VALUE PASSED AT `set`. The brief offered
        #: both; they are not equivalent. `set` fires only on a POLICY CHANGE and
        #: an aside fires repeatedly while one `Follow` stays in force, so values
        #: handed over at `set` would freeze while `f` decays on its 407 s
        #: half-life and the robot starts and stops speaking -- and the
        #: speaking-halves-the-band clause could then never fire at all, a knob
        #: wired to a constant. `rest_read` above is the same seam for the same
        #: reason; this one is its sibling.
        #:
        #: None means NO ASIDES, which is today's behaviour and what every
        #: existing caller gets.
        self.aside_band = aside_band
        #: `rows.GLANCE_ASIDE_DWELL_S`, handed in by the owner rather than
        #: defaulted here, because a default would be a second copy of a
        #: constant that already has a home. Asides need both this and
        #: `aside_band`; either alone leaves them off.
        self.aside_dwell = aside_dwell
        #: The wall of the current dwell, and when the next aside falls due.
        #: Both None on a driver with no aside seam, so the whole feature is
        #: inert rather than merely unused.
        self._aside_until: float | None = None
        self._aside_due: float | None = None
        #: TASK 226: when to ask the cadence seam again after it said "no asides
        #: in this band". Without it the seam is asked on EVERY tick while the
        #: band is None -- 10 Hz -- and the wiring behind it reads the scene's
        #: conversation row for `robot_speaking`, so a quiet `Explore` would
        #: have cost a store read ten times a second for nothing. In the healthy
        #: path the seam is already asked once per aside (every 15-40 s), so this
        #: only bounds the refusing case.
        self._aside_recheck_at: float = 0.0
        #: The dwell actually drawn for the aside in flight, as a degenerate
        #: band. See `_aside_step`: handing `_explore_step` the BAND instead of
        #: the draw gave some asides two targets.
        self._aside_period: tuple[float, float] = (0.0, 0.0)
        #: called with `(policy, previous, at)` on every change; the relay's
        #: owner writes the `social.gaze_policy` row from it. Never raises
        #: into the relay (see `set`).
        self.on_change = on_change
        #: TASK 226: called once per aside. Separate from `on_change` because
        #: an aside is deliberately NOT a policy change -- `set` is never called
        #: for one -- so the row that records it cannot ride the change
        #: callback. Never raises into the tick, for the reason `set` does not:
        #: a row never stops the head.
        #:
        #: **BRIEF 378: CALLED AT THE RETURN, NOT AT THE START**, with
        #: `(dwell_s, bearing_deg, at, return_deg, conversation_open)`, so the
        #: ONE row per aside says where the head went, for how long, and where
        #: it was sent back to (`return_deg` None: there was no bearing of his
        #: to return to, or the aside was cut off by a policy change).
        self.on_aside = on_aside
        #: TASK 226 step 2. True while a turn of HIS is live. Read at the
        #: moment an aside would START, never cached -- the same seam shape as
        #: `rest_read` and `aside_band`, and for the same reason. None means
        #: "never defer", which is the pre-226 behaviour of a feature that did
        #: not exist.
        self.aside_defer = aside_defer
        #: BRIEF 378: the addressing gate's conversation flag. None means "no
        #: flag on this process", which reads as not open: the pre-378 aside.
        self.conversation = conversation
        #: BRIEF 378: the aside in flight -- when it began, the bearing it went
        #: to, whether the flag was open at its start -- and when the last one
        #: began, which is what spaces them to one a minute in the open.
        self._aside_started_at: float | None = None
        self._aside_bearing: float | None = None
        self._aside_open = False
        self._aside_dwell = 0.0
        self._last_aside_at: float | None = None
        #: BRIEF 378: THE RETURN. Until this clock reading the tick slews a
        #: synthetic target back to his last bearing; the first face of his
        #: that passes ends it early. None when no return is in flight.
        self._return_until: float | None = None
        #: BRIEF 473: THE ADDRESSING CLAIM'S HOLD ON THE ASIDE. Set by the relay
        #: (`GazeRelay.claim_head`, the one arbiter) to the claim's expiry while
        #: the robot speaks up to somebody, and None again at its release: no
        #: look-aside STARTS inside it, so the head stays on the listener for
        #: the line. Not a policy -- an aside is never one (226) -- so it is a
        #: bound on the aside's own clock, read in `_aside_step`.
        self.claimed_until: float | None = None
        self.counts = DriverCounts()
        self.buckets = Buckets()
        #: BRIEF 640: where faces have been found. Learned live in `note_pose`
        #: and read back at a start (`seed_face_map`); weighs every idle choice.
        self.face_map = FaceMap()
        #: BRIEF 640: the last pose's `moving`, for the edge a settled look is.
        self._pose_was_moving: bool | None = None
        self.policy: Policy = policy
        self.previous: Policy = FOLLOW_ANY
        self.since = float(at)
        self.last_face_at: float | None = None
        self.last_face_yaw: float | None = None
        self.last_face_pitch: float | None = None
        self.last_face_who: str | None = None
        #: WHEN A FACE TARGET LAST *PASSED* -- i.e. when the body was last sent
        #: a face, not when one was last SEEN. `last_face_at` is the seen time
        #: and it moves on every frame including the dropped ones, so it cannot
        #: answer "is the head on the face right now", which is the only
        #: question the sleep drift's starting point depends on. Set in
        #: `on_frame` at the one place a face is returned to the relay.
        self.last_sent_face_at: float | None = None
        #: TASK 210 RULING 3. `who` -> when the head was last sent to them,
        #: which IS this driver's focus history: a who absent from here has
        #: never been looked at by this process and is owed a glance.
        #: Written at the one place a face is returned to the relay, so it
        #: cannot drift from `last_sent_face_at` above.
        self._focus_history: dict[str, float] = {}
        #: Glances given, and glances a policy refused. Two numbers because a
        #: zero in the first means "no stranger arrived" OR "the glance is not
        #: reaching the head", and the second tells them apart.
        self.glances = 0
        self.glances_refused = 0
        # the synthetic target's state
        self.yaw = 0.0
        self.pitch = 0.0
        self.goal_yaw = 0.0
        self.goal_pitch = 0.0
        self._last_step_at: float | None = None
        self._next_goal_at = float(at)
        self._next_push_at = float(at)
        self._next_checkin_at = self._draw_checkin(float(at))
        self._checkin_until: float | None = None
        #: WHEN THE CURRENT SLEEP BEGAN, or None while awake. The one piece of
        #: state the sleep drift needs and it is an EDGE MARKER, not a reading:
        #: `_asleep` starts the drift where the head actually is, which can only
        #: be decided on the first resting tick (on every later one the head is
        #: already partway to centre and re-deciding would restart the drift for
        #: ever while a face kept arriving). `tick` clears it the moment
        #: `resting` goes false, so a wake cannot leave it latched.
        self._asleep_since: float | None = None
        self.last_error: str | None = None
        self._enter(policy, float(at))

    # ---- setting the policy ------------------------------------------

    def set(self, policy: Policy, at: float) -> bool:
        """Put `policy` in force. False when it is already the one in force.

        BRIEF 469 (3), ONE WHO: a `Follow` naming an unnamed key while a named
        person is present is put in force as a `Follow` of the named person.
        This is the one door every writer comes through (the moment's render,
        the activities, the answerer), so the rule is one check here.
        """
        if isinstance(policy, Follow) and _unnamed(policy.who):
            named = self._named_present(float(at))
            if named is not None:
                self.counts.unnamed_refused += 1
                policy = Follow(who=named)
        if policy == self.policy:
            return False
        previous = self.policy
        # A glance or an orient returns to what was in force before it, so a
        # chain of them must not return to one another: the one to return to
        # is the last policy that was not transient.
        if not isinstance(previous, (Glance, Orient)):
            self.previous = previous
        self.policy = policy
        self.since = float(at)
        self.counts.changes += 1
        #: BRIEF 378: a policy change ends any aside or return in flight; the
        #: new policy decides where the head goes. The aside's row is written
        #: now, with no return, so every aside still has exactly one row.
        self._abandon_aside(float(at))
        #: BRIEF 386: a policy change ends a hold; his bearing survives only
        #: into a `Follow` of the same person.
        self._end_hold()
        self._bound_keys.clear()
        #: BRIEF 469: a new policy decides where the head goes, so the next
        #: Follow face frame is an acquisition and no move is in flight.
        self._follow_reset()
        if not (isinstance(policy, Follow) and policy.who == self._his_who):
            self._his_who = None
            self._his_sent_at = None
        # `previous`, NOT `self.previous`: the two are different policies
        # whenever the outgoing one is transient. `self.previous` is the
        # RETURN target (the last non-transient policy, assigned above only
        # when `previous` is neither a `Glance` nor an `Orient`), so leaving a
        # glance it still holds whatever ran before the glance. `_enter` needs
        # the policy actually being LEFT, which is this local.
        self._enter(policy, float(at), leaving=previous)
        if self.on_change is not None:
            try:
                self.on_change(policy, previous, float(at))
            except Exception as exc:  # noqa: BLE001 - a row never stops the head
                self.last_error = f"on_change: {type(exc).__name__}: {exc}"
        return True

    def _adopted_face_yaw(self, leaving: Policy | None) -> float | None:
        """`last_face_yaw`, but ONLY when the head was actually on the face.

        THE FAULT THIS CLOSES (Ryan, 2026-10-06 01:1xZ: "the robot's head has
        started making large fast movements randomly"). Both branches of
        `_enter` used to move the slew's internal yaw to `last_face_yaw`
        unconditionally, and the `Explore`/`Away` branch's own comment states
        the premise it rests on: "Start the synthetic target where the head
        last was, so entering explore from a face is a turn away from the
        face, not a jump." That is an assumption about where the head IS, and
        it is true only of a policy that was PASSING FACE FRAMES -- `Follow`
        or `Glance`. Leaving `Explore` or `Orient` the head is on a synthetic
        target of our own and `last_face_yaw` is a bearing it is nowhere near,
        so the assignment was a TELEPORT of the slew's idea of the head, and
        the first target pushed afterwards was the whole teleport distance in
        one frame -- not one slew step. Nothing downstream re-limits it:
        `body/src/body/motion/channels.py:127-131` gives head.yaw
        `rate_limit=8.0` rad/s (458 deg/s, no cap in practice) against
        `stiffness_base=36.0`, so the spring executes the step at its own
        natural speed (~86 deg/s measured), 2.5x past this module's own
        declared `ORIENT_SLEW_DEG_PER_S`.

        MEASURED (depth-matched windows, `body.rest` depth < 0.05 both sides):
        moves over 40 deg AND over 40 deg/s went 0.9/h -> 7.4/h, x8, while the
        move rate FELL 36% and the mean amplitude FELL 20%. All 23 of the
        over-35 deg/s moves were the `explore -> orient` transition at a mean
        lag of 0.05 s, and all 23 turned AWAY from the sound, landing near
        -24 deg -- a face bearing, which `doa_deg` can never be (0 negatives
        in 100,818 rows, min 0.0, max 180.0). A face frame at that bearing
        then cancelled the orient inside ~0.8 s of its 3.0 s TTL.

        PRE-EXISTING, exposed and not caused by task 142 Part 0: the teleport
        is a no-op unless `last_face_yaw` is fresh AND far from the head, and
        Part 0's focus caller is what finally kept a tracked face
        continuously in the loop. Nothing in Part 0 is reverted -- `follow` is
        the CALMEST policy in that data (109.5 moves/h, mean 33.2 deg, ZERO
        over 35 deg/s).

        `leaving` is None for the constructor, which has no outgoing policy
        and no face bearing yet either.
        """
        if isinstance(leaving, (Follow, Glance)) and not is_bearing_glance(leaving):
            return self.last_face_yaw
        return None

    def _enter(self, policy: Policy, at: float, *,
               leaving: Policy | None = None) -> None:
        face_yaw = self._adopted_face_yaw(leaving)
        if isinstance(policy, (Explore, Away)):
            # Start the synthetic target where the head last was, so entering
            # explore from a face is a turn away from the face, not a jump.
            # CONDITIONAL since 2026-10-06: see `_adopted_face_yaw`. This
            # branch is the same fault as the `Orient` one below and accounts
            # for 2 of the 23 fast moves (`glance -> explore`); it is fixed in
            # the same commit because leaving half of one fault in place is
            # how the family comes back.
            if face_yaw is not None:
                self.yaw = face_yaw
                self.pitch = self.last_face_pitch or 0.0
            self._last_step_at = at
            self._next_goal_at = at
            self._next_push_at = at
            self._checkin_until = None
            if isinstance(policy, Explore):
                self._next_checkin_at = self._draw_checkin(at, policy)
        elif isinstance(policy, Orient) or is_bearing_glance(policy):
            # The reflex starts its slew from where the head IS. Adopting the
            # face bearing here is right only when the policy being left was
            # holding the head on that face (see `_adopted_face_yaw`); from
            # `Explore` it was the x8 in large fast moves Ryan reported.
            self.yaw = face_yaw if face_yaw is not None else self.yaw
            self.goal_yaw = max(-YAW_MAX_DEG, min(YAW_MAX_DEG, float(policy.yaw_deg)))
            self.goal_pitch = float(policy.pitch_deg)
            self._last_step_at = at
            self._next_push_at = at

    # ---- the rest state ----------------------------------------------

    def _rest(self) -> tuple[float, bool]:
        """`(depth, resting)` now. See `_rest3`."""
        depth, resting, _quiet = self._rest3()
        return depth, resting

    def _rest3(self) -> tuple[float, bool, bool]:
        """`(depth, resting, quiet)` now: the scalar's, clamped, or awake.

        BRIEF 459: `rest_read` may answer a third element, `RestScalar.quiet`
        (`app.py` does); a two-element reader reads `quiet` as `resting`,
        which is the pre-459 stop exactly.

        Never raises into the relay, for the reason `set` does not: a rest read
        that throws must not stop the head. A throw reads as awake, which is
        the pre-rule behaviour, and lands in `last_error` where `/health` sees
        it -- the head keeps moving and the fault is visible, rather than the
        robot going still for a reason nobody can see.
        """
        if self.rest_read is None:
            return 0.0, False, False
        try:
            got = tuple(self.rest_read())
            depth, resting = got[0], bool(got[1])
            quiet = resting or (len(got) > 2 and bool(got[2]))
            return max(0.0, min(1.0, float(depth))), resting, quiet
        except Exception as exc:  # noqa: BLE001 - a rest read never stops the head
            self.last_error = f"rest: {type(exc).__name__}: {exc}"
            return 0.0, False, False

    def _resolve_then(self, then: Any) -> Policy:
        return then if then is not None else self.previous

    def _draw_checkin(self, at: float, policy: Any = None) -> float:
        lo, hi = policy.checkin_s if isinstance(policy, Explore) else CHECKIN_S
        return at + self.rng.uniform(lo, hi)

    # ---- the per-frame decision --------------------------------------

    def _glance_due(self, frame: Frame, who: str | None, at: float,
                    resting: bool) -> bool:
        """Is this frame the arrival glance a new person is owed? TASK 210.

        Five clauses, each one a case ruling 3 names:

        * a FACE frame -- a glance is a look at somebody, not at a synthetic
          target;
        * a MINTED `who` (`id:` or `anon:`), never a `track:` handle: a ghost
          that never mints is glanced zero times BY CONSTRUCTION, which is
          ruling 1's own lesson after the replay arm caught the arrival wake
          firing on a bare track;
        * no focus history inside `GLANCE_HISTORY_S` -- "one per arrival", and
          a track flickering three times in ten seconds draws ONE glance
          because the first one writes the history the other two read;
        * AWAKE. Asleep every policy stops and the head drifts centred
          (RYAN-DECISIONS 68), and a glance is a push like any other. A
          stranger arriving at a sleeping robot is ruling 1's rest wake's
          business, not this one's -- it ends sleep, and the glance follows
          when the robot is awake;
        * and it is counted when a policy REFUSES it, so a zero in `glances`
          can be told from a glance that never reached the head.
        """
        if not is_face_target(frame) or not who:
            return False
        if not who.startswith(GLANCE_KEY_SPACES):
            return False
        last = self._focus_history.get(who)
        if last is not None and (at - last) < GLANCE_HISTORY_S:
            return False
        if resting:
            self.glances_refused += 1
            return False
        return True

    def on_frame(self, frame: Frame, at: float) -> Frame | None:
        """The frame to push for this perception frame, or None to drop it."""
        self._expire(at)
        if is_hold(frame):
            self.counts.passed += 1
            return frame
        if is_face_target(frame):
            self.last_face_at = at
            self.last_face_yaw = float(frame["target"]["yaw_deg"])
            self.last_face_pitch = float(frame["target"]["pitch_deg"])
            self.last_face_who = frame_who(frame)
            seen_who = self.last_face_who
            if isinstance(seen_who, str) and seen_who.startswith(ID_KEY_PREFIX):
                #: BRIEF 469 (3): what `set` reads for "a named person is
                #: present". Recorded, never acted on here: the rule is at the
                #: one door policies come through, so a `Follow(anon)` already
                #: in force (the 10-09 retired-key freeze) is still the
                #: migration row's to end, and the moment's next render of it
                #: is what `set` turns back to him.
                self._named_seen[seen_who] = at
        policy = self.policy
        who = frame_who(frame) if is_face_target(frame) else self.last_face_who
        #: **THE STOP LIVES HERE AS WELL AS IN `tick`, AND FOR `Follow` AND
        #: `Glance` IT LIVES *ONLY* HERE.** RYAN-DECISIONS 68, 2026-10-13. A
        #: face-passing policy does not push a synthetic target: it returns
        #: perception's own frame from this method, so a resting stop that lived
        #: in `tick` alone would silence nothing -- the head would go on
        #: tracking the face at perception's arrival rate with the eyes off,
        #: which is the fault task 176 fixes. `tick` drifts the head to centre;
        #: this is what stops perception's frames fighting that drift.
        #: BRIEF 459: every pass below reads `quiet` (from the first heavy
        #: blink, latched), not `resting`: no glance, no check-in, no
        #: face-follow once the eyes blink. The name `resting` is kept for the
        #: clauses below, which are unchanged in shape.
        depth, _asleep, resting = self._rest3()
        passes = False
        if is_bearing_glance(policy):
            #: BRIEF 452 (6): looking at a thing, so no face is passed while it
            #: dwells; the glance ends on its time and the policy before it
            #: takes the faces back.
            pass
        elif isinstance(policy, (Follow, Glance)):
            passes = (policy.who is None or who == policy.who) and not resting
            #: BRIEF 386: OR a re-keyed track the room has bound to him. His
            #: face re-keyed to a new track and `Follow(id:Ryan)` passed none
            #: of its frames (11-06 23:28Z); now the first frame whose key is
            #: bound to him passes, in the poll it arrives in.
            rekeyed = (not passes and not resting and isinstance(policy, Follow)
                       and is_face_target(frame)
                       and self._rekeyed(frame, who, policy, at))
            passes = passes or rekeyed
            #: **TASK 226: AND NOT MID-ASIDE.** The stop for a face-passing
            #: policy has to live here as well as in `tick` -- RYAN-DECISIONS 68's
            #: reason, one block up: `on_frame` returns perception's own frame, so
            #: an aside that only pushed a synthetic target from `tick` would be
            #: fighting the face frames arriving at ~9 Hz and the head would never
            #: leave him. `Glance` is included by the isinstance it shares with
            #: `Follow` but can never be mid-aside: `_aside_step` runs only under
            #: `Follow`, so `_aside_until` is None for a glance unless one was
            #: already in flight when the glance took force -- in which case
            #: refusing the frame is right, the head is away.
            if passes and self._aside_until is not None and at < self._aside_until:
                passes = False
            #: BRIEF 378: the first face that passes after an aside ends the
            #: return -- the head is back on him and perception has him again.
            if passes and is_face_target(frame) and self._return_until is not None:
                self._return_until = None
            #: BRIEF 386: perception's release while the room holds him is
            #: DROPPED -- the hold sends his last bearing instead, so the body
            #: neither releases at once nor on the TTL.
            if (passes and is_release(frame) and isinstance(policy, Follow)
                    and self._hold_applies(at, policy)):
                passes = False
            if passes and is_face_target(frame) and isinstance(policy, Follow):
                self._note_his_face(frame, policy, at, his=rekeyed or who == policy.who)
                #: BRIEF 459: face-follow scales by `1 - depth`, like the idle
                #: head: each passed frame moves the head that fraction of the
                #: way from the last bearing sent, so a drowsy robot follows
                #: slowly and stops at quiet (above). Awake it is the frame.
                #: BRIEF 469: a NAMED Follow moves, then looks (see
                #: `FOLLOW_DEADBAND_DEG`). `Follow(None)` is the knob-off relay,
                #: byte for byte today's, with 459's easing alone.
                frame = (self._follow_step(frame, depth, at) if policy.who is not None
                         else self._follow_scaled(frame, depth))
        elif isinstance(policy, Explore):
            # A check-in passes a real face frame, which moves the head. Asleep
            # that is a push, and the rule says NONE -- so it is gated here as
            # well as in `tick`, which clears `_checkin_until`: `on_frame` is
            # driven by perception's arrival rate and not by the tick, so it
            # must not depend on a tick having run first.
            passes = (self._checkin_until is not None and at < self._checkin_until
                      and not resting)
            #: TASK 210 RULING 3: or a new person, now rather than at the next
            #: check-in. OR'd in rather than replacing the clause above, so the
            #: check-in path is untouched and a reverse-apply of this one line
            #: puts the stranger back on the 30-to-90 s wait.
            if not passes and self._glance_due(frame, who, at, resting):
                passes = True
                self.glances += 1
        elif isinstance(policy, Orient):
            if is_face_target(frame):
                # A face where the sound was: the orient found what it turned
                # for, and the policy it interrupted takes over from here.
                self.set(self._resolve_then(policy.then), at)
                return self.on_frame(frame, at)
        # Away never passes a face: it is exploring away from one.
        #: EXCEPT FOR A NEW PERSON (ruling 3 names `Away` beside `Explore`).
        #: `Away` is a deliberate look-elsewhere and a stranger walking in is
        #: exactly the event that outranks it for one frame; the policy is not
        #: changed and the next frame is refused again, so this is a glance
        #: and not a takeover.
        #: **AND NEVER THE PERSON `Away` IS AVOIDING.** `Away(who=X)` means
        #: "explore, avoiding X's bearing; never pass X's frames", so a
        #: glance at X would be this policy doing the one thing it exists to
        #: refuse -- and X is exactly the who most likely to have no focus
        #: history on a fresh process. Found by the arm below, not by review.
        elif (isinstance(policy, Away) and who != policy.who
                and self._glance_due(frame, who, at, resting)):
            passes = True
            self.glances += 1
        if passes:
            self.counts.passed += 1
            if is_face_target(frame):
                self.last_sent_face_at = at
                if who:
                    #: THE FOCUS HISTORY IS WRITTEN WHERE THE FACE IS SENT,
                    #: not where it is seen: a who the head was never aimed at
                    #: has no history with this robot, whatever perception saw.
                    self._focus_history[who] = at
            return frame
        self.counts.dropped += 1
        return None

    def _follow_scaled(self, frame: Frame, depth: float) -> Frame:
        """BRIEF 459: a passed `Follow(None)` face frame eased by `rest_factor(depth)`.

        Depth 0 returns the frame itself (byte-identical awake). Otherwise the
        target is `last + (target - last) * (1 - depth)` from the last bearing
        this method sent, so the head's speed along his face scales with the
        factor the idle head uses. A named `Follow` takes `_follow_step`.
        """
        target = frame["target"]
        yaw, pitch = float(target["yaw_deg"]), float(target["pitch_deg"])
        last = self._follow_sent
        if depth <= 0.0 or last is None:
            self._follow_sent = (yaw, pitch)
            return frame
        f = rest_factor(depth)
        eased_yaw = last[0] + (yaw - last[0]) * f
        eased_pitch = last[1] + (pitch - last[1]) * f
        self._follow_sent = (eased_yaw, eased_pitch)
        return {**frame, "target": {**target, "yaw_deg": eased_yaw,
                                    "pitch_deg": eased_pitch}}

    def _follow_step(self, frame: Frame, depth: float, at: float) -> Frame:
        """BRIEF 469: MOVE, THEN LOOK, on a passed `Follow` face frame.

        Returns the frame to push: either a MOVE (a new target, a fraction of
        the error from the last target sent) or the last target sent, re-sent
        HELD with this frame's `ts` so the body's TTL does not lapse. A move
        happens only when (a) the frame was captured after the head settled on
        the last move and (b) its target is outside `FOLLOW_DEADBAND_DEG` of
        the last target sent. The first frame of a `Follow` (or after the last
        target went stale) is an acquisition and is sent whole.

        BRIEF 459's drowsy easing is kept as a scale on the step: the fraction
        is `FOLLOW_STEP_FRACTION * rest_factor(depth)`.
        """
        target = frame["target"]
        yaw, pitch = float(target["yaw_deg"]), float(target["pitch_deg"])
        last = self._follow_sent
        fresh = (last is not None and self._follow_sent_at is not None
                 and at - self._follow_sent_at <= FOLLOW_STALE_S)
        if not fresh or last is None:
            self._follow_move(yaw, pitch, at)
            return frame
        edge = self._settle_edge(at)
        if edge is None or self._captured_at(frame, at) < edge:
            self.counts.follow_unsettled += 1
            return self._follow_held(frame, last, at)
        err_yaw, err_pitch = yaw - last[0], pitch - last[1]
        if abs(err_yaw) <= FOLLOW_DEADBAND_DEG and abs(err_pitch) <= FOLLOW_DEADBAND_DEG:
            self.counts.follow_held += 1
            return self._follow_held(frame, last, at)
        f = FOLLOW_STEP_FRACTION * rest_factor(depth)
        step_yaw, step_pitch = last[0] + err_yaw * f, last[1] + err_pitch * f
        self._follow_move(step_yaw, step_pitch, at)
        return {**frame, "target": {**target, "yaw_deg": step_yaw,
                                    "pitch_deg": step_pitch}}

    def _follow_move(self, yaw: float, pitch: float, at: float) -> None:
        self._follow_sent = (yaw, pitch)
        self._follow_sent_at = at
        self._follow_moved_at = at
        self._follow_settled_at = None
        self._pose_moved = False
        self.counts.follow_moves += 1

    def _follow_held(self, frame: Frame, last: tuple[float, float], at: float) -> Frame:
        self._follow_sent_at = at
        return {**frame, "target": {**frame["target"], "yaw_deg": last[0],
                                    "pitch_deg": last[1]}}

    def _follow_reset(self) -> None:
        self._follow_sent = None
        self._follow_sent_at = None
        self._follow_moved_at = None
        self._follow_settled_at = None
        self._pose_moved = False

    def _settle_edge(self, at: float) -> float | None:
        """The instant from which a captured frame may open the next look.

        The body's pose rows give it (`note_pose`: the first not-moving pose
        after the move started); with no pose stream it is the move's own end,
        estimated (`FOLLOW_SETTLE_FALLBACK_S`); and a settle never seen is
        taken at `FOLLOW_SETTLE_MAX_S`. None: the head is still on its way.
        """
        moved = self._follow_moved_at
        if moved is None:
            return None
        if self._follow_settled_at is not None:
            return self._follow_settled_at
        if at - moved >= FOLLOW_SETTLE_MAX_S:
            return moved + FOLLOW_SETTLE_MAX_S
        no_pose = (self._pose_seen_at is None
                   or at - self._pose_seen_at > FOLLOW_SETTLE_MAX_S)
        if no_pose and at - moved >= FOLLOW_SETTLE_FALLBACK_S:
            return moved + FOLLOW_SETTLE_FALLBACK_S
        return None

    @staticmethod
    def _captured_at(frame: Frame, at: float) -> float:
        """The frame's capture instant (`frame_ts`) on the relay's clock, or
        its arrival `at` when `frame_ts` is absent or not on this clock."""
        raw = frame.get("frame_ts")
        if isinstance(raw, str) and raw:
            try:
                cap = _dt.datetime.fromisoformat(raw.replace("Z", "+00:00")).timestamp()
            except ValueError:
                return at
            if abs(at - cap) <= FOLLOW_CAPTURE_SANE_S:
                return cap
        return at

    def note_pose(self, yaw_deg: float | None, pitch_deg: float | None,
                  moving: bool, at: float) -> None:
        """BRIEF 469: one body pose (contract 3.5), for the settle edge.

        Fed by `BodyTelemetry.on_pose` through the relay. Only `moving` and the
        instant are read: the settle edge is the first pose saying the head is
        still after the move began -- after a pose said `moving`, or at least
        `FOLLOW_MOVE_START_S` after the move was sent.
        """
        at = float(at)
        self._pose_seen_at = at
        #: BRIEF 640: a head that came to rest on a face it was following is
        #: one look for the face map -- the live twin of the `body.pose` edge
        #: row `seed_face_map` reads back.
        was, self._pose_was_moving = self._pose_was_moving, bool(moving)
        if (was and not moving and isinstance(self.policy, Follow)
                and self._sent_a_face(at) and yaw_deg is not None
                and pitch_deg is not None):
            if self.face_map.learn(*target_of_pose(yaw_deg, pitch_deg), at):
                self.face_map.learned += 1
        moved = self._follow_moved_at
        if moved is None or self._follow_settled_at is not None or at < moved:
            return
        if moving:
            self._pose_moved = True
            return
        if self._pose_moved or at - moved >= FOLLOW_MOVE_START_S:
            self._follow_settled_at = at

    def _named_present(self, at: float) -> str | None:
        """BRIEF 469 (3): the named key seen most recently inside
        `NAMED_PRESENT_S`, or None when no named person is in frame."""
        best: tuple[float, str] | None = None
        for who, seen in self._named_seen.items():
            if at - seen <= NAMED_PRESENT_S and (best is None or seen > best[0]):
                best = (seen, who)
        return None if best is None else best[1]

    # ---- the per-poll tick -------------------------------------------

    def tick(self, at: float) -> Frame | None:
        """A synthetic target when one is due, else None.

        Scaled by the rest state: see the "idle head and the rest scalar" block
        above.

        **ASLEEP, EVERY POLICY STOPS, AND THE HEAD DRIFTS TO A CENTRED SLEEP
        POSE.** Ryan, RYAN-DECISIONS 68, 2026-10-13, verbatim: "no, it should
        drift into a sleep pose with head centered." That REVERSES the premise
        the 2026-10-02 sentence here recorded (`Follow` and `Glance` "NOT
        scaled and not silenced ... a face being tracked"): the carve-out let
        the two face-passing policies fall through to the tracking branches, and
        gx10-2 measured that asleep the policy in force is an UNTARGETED
        `Follow(None)`, so the sleeping robot tracked whoever was in frame.
        `resting` ALONE gates it now -- `if resting`, no isinstance tuple, so
        the stop cannot be bypassed by a policy class added later. (The tuple
        form would have had to list every member of `Policy`, which is a list
        that goes stale silently; `if resting` is the predicate the rule is
        actually written in, and it is the same one boolean the quiet doors and
        the eyes use.)
        """
        self._expire(at)
        policy = self.policy
        depth, resting, quiet = self._rest3()
        if resting:
            #: BRIEF 386: asleep, the head drifts centred (RYAN-DECISIONS 68),
            #: and a hold in force is over -- waking does not send it back.
            if self._hold_since is not None:
                self._end_hold(spent=True)
            return self._asleep(at)
        #: BRIEF 459: QUIET (the first heavy blink, latched until a wake) and
        #: not yet asleep: no explore goal, no orient, nothing pushed. The
        #: head holds; the sleep pose is still `resting`'s. Above `_on_wake`,
        #: so a stir out of sleep does not "wake" the head either.
        if quiet:
            self.counts.quiet += 1
            return None
        if self._asleep_since is not None:
            self._on_wake(at)
        factor = rest_factor(depth)
        if isinstance(policy, Explore):
            if self._checkin_until is not None:
                if at < self._checkin_until:
                    return None
                # The check-in is over: resume from where the face was.
                self._checkin_until = None
                if self.last_face_yaw is not None:
                    self.yaw = self.last_face_yaw
                    self.pitch = self.last_face_pitch or 0.0
                self._next_goal_at = at
            if at >= self._next_checkin_at:
                self._next_checkin_at = self._draw_checkin(at, policy)
                if self._present(at):
                    self._checkin_until = at + float(policy.checkin_dwell_s)
                    self.counts.checkins += 1
                    return None
            return self._explore_step(at, policy.period_s, exclude=None,
                                      factor=factor)
        if isinstance(policy, Away):
            exclude = self.last_face_yaw if self.last_face_who == policy.who \
                or policy.who is None else None
            return self._explore_step(at, policy.period_s, exclude=exclude,
                                      factor=factor)
        if isinstance(policy, Orient) or is_bearing_glance(policy):
            # UNSCALED, at `ORIENT_SLEW_DEG_PER_S`, and the only motion here
            # that is not. An orient is a reflex toward a sound on a 3.0 s TTL
            # and 60 deg of reach: scaling its rate by `1 - depth` would hand
            # the head back before it ever arrived at the bearing it turned
            # for, which is the same arithmetic that kept it out of the halving
            # (see `ORIENT_SLEW_DEG_PER_S`). Sleep does not slow the reflex; it
            # switches it OFF, above.
            return self._step_and_push(at)
        if isinstance(policy, Follow):
            frame = self._aside_step(at, policy, factor=factor)
            if (frame is not None or self._aside_until is not None
                    or self._return_until is not None):
                return frame
            #: BRIEF 386: no aside or return in flight -- the hold, if his
            #: face is lost while the room holds him.
            return self._hold_step(at, policy, factor=factor)
        return None

    def _aside_step(self, at: float, policy: Follow, *,
                    factor: float = 1.0) -> Frame | None:
        """**TASK 226: FOLLOWING A FACE INCLUDES LOOKING AWAY FROM IT.**

        Ryan, 2026-10-18, verbatim: *"have we disabled the robot's idle
        behavior? It now is just looking at me 100% of the time"*. Nothing was
        disabled; the look-aside had never been built. `moment.render` returns
        `Follow(who)` for the engaged band with a comment promising "a look
        aside every 6-12 s", `glance_aside_period_s` has owned the cadence
        since, and it had NO PRODUCTION CALLER -- pinned as such by
        `test_STAGE_3_THE_PERIODIC_ASIDE_HAS_NO_PRODUCTION_CONSUMER`, which
        this landing flips. `tick` had no `Follow` branch at all: a
        face-passing policy pushes nothing from here, so the head held his face
        at perception's ~9 Hz arrival rate with no break. Measured on gx10-1:
        `follow` in force unbroken 18 m 43 s, 9,868 of 9,876 frames passed,
        `glances 0`, 28 to 75 asides due over the span and 0 taken.

        **AN ASIDE IS A TIMED STATE INSIDE ONE `Follow`, NEVER A POLICY SWAP**,
        and the reason is stronger than tidiness: `set` reassigns the
        glance/orient return target, bumps the boot-wide `changes`, and routes
        through `_adopted_face_yaw` -- the repair for Ryan's "large fast
        movements randomly", where moving the slew's idea of the head to
        `last_face_yaw` on the wrong transition produced a teleport executed in
        ONE frame at ~86 deg/s, 2.5x this module's declared slew. An aside
        every 15-40 s would re-enter that path several times a minute, on
        exactly its `last_face_yaw`-is-fresh-and-far precondition.

        **EXACTLY ONE SYNTHETIC TARGET PER ASIDE.** `_explore_step` is
        goal-gated on `_next_goal_at`, so the aside forces one goal at its
        start and hands the DWELL as the period: the next draw would land at
        the dwell's end, by which time the aside is over and the face passes
        again. Every later tick inside the dwell only slews toward that one
        goal.

        The bearing comes from the `Away` machinery -- `coldest(exclude=...)`
        with the person's own last bearing excluded -- so the robot looks at
        the coldest part of the room that is not him, rather than anywhere.
        """
        if self.aside_band is None or self.aside_dwell is None:
            #: NOT a silent return: see `DriverCounts.asides_unwired`. A reader
            #: of `/health` must be able to tell this from a band that correctly
            #: says there are no asides in the current focus state.
            self.counts.asides_unwired += 1
            return None
        if self.claimed_until is not None and at < self.claimed_until:
            #: BRIEF 473: speaking up to him, the head holds on him: no aside
            #: begins and the cadence is redrawn after the claim's release.
            self._aside_due = None
            return None
        if self._aside_until is not None:
            if at < self._aside_until and not self._cut_short():
                #: Mid-dwell: keep slewing to the one goal already drawn. The
                #: face is refused in `on_frame` for the same window, which is
                #: where a face-passing policy's stop has to live (RYAN-DECISIONS
                #: 68: `tick` alone silences nothing).
                return self._explore_step(at, self._aside_period,
                                          exclude=self._aside_exclude(policy),
                                          factor=factor)
            self._aside_until = None
            self._aside_due = None           # redrawn below against live inputs
            #: **BRIEF 378: THE DWELL ENDS WITH THE HEAD SENT BACK TO HIM.**
            #: Before 378 nothing was sent here: the face was refused during the
            #: dwell, perception lost him when the aside took his face out of
            #: frame, and the body released on the target TTL, waited its 5 s
            #: face-lost delay and drifted home -- 12 of 36 asides in six open
            #: conversations became look-aways of 8.5 to 35 s. Open or not.
            return self._begin_return(at, policy, factor=factor)
        if self._return_until is not None:
            if at < self._return_until:
                return self._step_and_push(at, factor=factor)
            self._return_until = None
        if self._aside_due is None:
            if at < self._aside_recheck_at:
                #: Backing off a seam that said no. Counted as `asides_no_band`
                #: anyway, so the counter still measures TICKS spent without a
                #: band rather than only the ticks that asked -- a reader of
                #: `/health` wants "how long was there no cadence", not "how
                #: often did we enquire".
                self.counts.asides_no_band += 1
                return None
            band, errored = self._aside_band(factor)
            if errored:
                #: MUTUALLY EXCLUSIVE WITH `asides_no_band`. The first cut let a
                #: throwing seam increment both, so a reader saw `no_band 600,
                #: err 600` and could not tell whether that was 600 events or
                #: 1,200 -- an ambiguity in the very counter added to remove one.
                return None
            if band is None:
                #: The CORRECT zero: `Explore` has check-ins rather than asides,
                #: and `glance_aside_period_s` returns None below the trailing
                #: band. Counted separately from the unwired case above.
                self.counts.asides_no_band += 1
                self._aside_recheck_at = at + ASIDE_RECHECK_S
                return None
            low, high = band
            self._aside_due = at + self.rng.uniform(low, high)
            return None
        if at < self._aside_due:
            return None
        if self._his_turn_live():
            #: DEFERRED, NOT DROPPED: `_aside_due` is left where it is, so the
            #: aside fires on the first tick after he stops rather than being
            #: re-drawn to a fresh 15-40 s away. A re-draw would mean the more
            #: he talks the less the robot ever looks away, which inverts the
            #: design's own reason for the rule.
            self.counts.asides_deferred += 1
            return None
        open_now = self._conversation_open()
        if (open_now and self._last_aside_at is not None
                and at - self._last_aside_at < OPEN_ASIDE_MIN_GAP_S):
            #: BRIEF 378: at most one a minute while the flag is open. Held,
            #: not redrawn, for the deferral's reason one block up.
            self.counts.asides_spaced += 1
            return None
        #: BRIEF 633 (4): a callable dwell is asked per draw (the band moves
        #: with the engagement level); a pair is the band as before.
        band_now = self.aside_dwell() if callable(self.aside_dwell) else self.aside_dwell
        dwell = self.rng.uniform(*band_now)
        self._aside_until = at + dwell
        #: **THE DRAWN DWELL, KEPT, AND NOT THE BAND IT CAME FROM.** Passing the
        #: BAND to `_explore_step` drew a SECOND goal inside about half of all
        #: asides: the goal interval and the dwell come from the same (0.6, 1.5)
        #: and `_explore_step` schedules `_next_goal_at = at + uniform(band)`, so
        #: whenever that draw came out shorter than the dwell draw, the aside got
        #: two targets. Measured at seed 7 over 120 s: asides 1, 2 and 4 took one
        #: goal and aside 3 took two (-50.0 and 50.0). Passing the DRAWN dwell as
        #: a degenerate band puts `_next_goal_at` exactly at `_aside_until`, and
        #: the dwell-expiry check above runs BEFORE `_explore_step`, so the aside
        #: ends on that tick instead of redrawing. One target per aside by
        #: construction rather than by luck.
        self._aside_period = (dwell, dwell)
        self._aside_due = None
        self.counts.asides += 1
        exclude = self._aside_exclude(policy)
        #: BRIEF 378: THE SLEW STARTS WHERE THE HEAD IS. Under `Follow` the
        #: head is on his face, not on whatever synthetic yaw a previous aside
        #: or explore left in `self.yaw`; starting from the stale one made the
        #: first push of an aside a jump.
        if self._sent_a_face(at) and self.last_face_yaw is not None:
            self.yaw = self.last_face_yaw
            self.pitch = self.last_face_pitch or 0.0
        if open_now:
            #: BRIEF 378: IN AN OPEN CONVERSATION THE ASIDE IS SMALL: a bearing
            #: that keeps his face inside the camera frame (`open_aside_bound_deg`),
            #: so perception keeps him and the face passes again at dwell end.
            base = exclude if exclude is not None else self.yaw
            self.goal_yaw = self._open_aside_goal(base)
            self.goal_pitch = self.pitch
            self._next_goal_at = self._aside_until
            frame = self._step_and_push(at, factor=factor)
        else:
            #: FORCE the goal draw: without this the aside would slew toward
            #: whatever goal a previous `Explore` or `Away` left scheduled, which
            #: is a bearing chosen for a different policy and possibly the
            #: person's own.
            self._next_goal_at = at
            frame = self._explore_step(at, self._aside_period, exclude=exclude,
                                       factor=factor)
        self._aside_started_at = at
        self._last_aside_at = at
        self._aside_bearing = float(self.goal_yaw)
        self._aside_open = bool(open_now)
        self._aside_dwell = dwell
        return frame

    # ---- brief 386: the hold after his face is lost ------------------

    def _note_his_face(self, frame: Frame, policy: Follow, at: float, *,
                       his: bool) -> None:
        """His face (or his re-keyed track's) went to the body: his bearing,
        and the end of any hold -- the head is on him again."""
        if policy.who is None or not his:
            return
        self._his_who = policy.who
        self._his_sent_at = at
        self._his_yaw = float(frame["target"]["yaw_deg"])
        self._his_pitch = float(frame["target"]["pitch_deg"])
        if self._hold_since is not None:
            self.counts.hold_resumed += 1
        self._end_hold()

    def _end_hold(self, *, spent: bool = False) -> None:
        self._hold_since = None
        self._hold_spent = spent
        self._room_read_at = None
        self._room_state = None

    def _rekeyed(self, frame: Frame, who: str | None, policy: Follow,
                 at: float) -> bool:
        """Is this frame's key bound to the person `Follow` names? BRIEF 386.

        By the frame's own `label` (his name on a key that is not his), or by
        the room: `bound(key, who)`, perception's `entities[key].merged_into`.
        The room is asked only while his own face is not live -- while it is,
        another key is somebody else -- and a key once bound stays bound for
        this `Follow`.
        """
        target = policy.who
        if not target or not target.startswith(ID_KEY_PREFIX) or not who:
            return False
        if who in self._bound_keys:
            return True
        name = target[len(ID_KEY_PREFIX):]
        label = frame.get("label")
        bound = isinstance(label, str) and label == name
        if (not bound and self.bound is not None
                and who.startswith(GLANCE_KEY_SPACES)
                and (self._his_sent_at is None or at - self._his_sent_at > HOLD_GAP_S)):
            try:
                bound = self.bound(who, target) is True
            except Exception as exc:  # noqa: BLE001 - a read never stops the head
                self.last_error = f"bound: {type(exc).__name__}: {exc}"
                bound = False
        if bound:
            self._bound_keys.add(who)
            self.counts.rekeyed_followed += 1
        return bound

    def _read_room(self, at: float, who: str) -> str | None:
        """The room's hold on `who`, re-read at most every `ROOM_RECHECK_S`."""
        if self._room_read_at is not None and at - self._room_read_at < ROOM_RECHECK_S:
            return self._room_state
        self._room_read_at = at
        since = self._his_sent_at if self._his_sent_at is not None else at
        try:
            state = self.room_hold(who, since, at) if self.room_hold is not None else None
        except Exception as exc:  # noqa: BLE001 - a read never stops the head
            self.last_error = f"room_hold: {type(exc).__name__}: {exc}"
            state = None
        self._room_state = state if state in (ROOM_HOLDS, ROOM_LEFT, ROOM_EXPIRED) else None
        return self._room_state

    def _hold_applies(self, at: float, policy: Follow) -> bool:
        """BRIEF 386: should the head keep his last bearing NOW? Begins the
        hold, or releases it, as the room says. Never raises.

        Only under `Follow(id:<name>)` with a bearing of his sent under it,
        once per loss (a released hold stays released until his face is back),
        and only while the room holds him. The release is the first of
        `person.leave` (`ROOM_LEFT`) and the room's expiry (`ROOM_EXPIRED`);
        a room that cannot be read releases, counted -- the pre-386 head.
        """
        who = policy.who
        if (self.room_hold is None or self._hold_spent or not who
                or not who.startswith(ID_KEY_PREFIX) or self._his_who != who
                or self._his_sent_at is None):
            return False
        state = self._read_room(at, who)
        if state == ROOM_HOLDS:
            if self._hold_since is None:
                self._hold_since = at
                self.counts.held_after_loss += 1
                self.goal_yaw = self._his_yaw
                self.goal_pitch = self._his_pitch
                #: The head IS on his face when his face was the last thing
                #: sent; otherwise it slews there from the synthetic yaw.
                if self._last_synth_at is None or self._last_synth_at <= self._his_sent_at:
                    self.yaw = self._his_yaw
                    self.pitch = self._his_pitch
                self._last_step_at = at
                self._next_push_at = at
            return True
        if self._hold_since is not None:
            if state == ROOM_LEFT:
                self.counts.released_on_leave += 1
            elif state == ROOM_EXPIRED:
                self.counts.released_on_expiry += 1
            else:
                self.counts.hold_room_unknown += 1
        elif state is None:
            self.counts.hold_room_unknown += 1
        self._end_hold(spent=True)
        return False

    def _hold_step(self, at: float, policy: Follow, *,
                   factor: float = 1.0) -> Frame | None:
        """BRIEF 386: his face lost while the room holds him -- send his last
        bearing at the synthetic cadence, so the body's target TTL never
        lapses and the head waits where he was."""
        if self._his_sent_at is None or at - self._his_sent_at < HOLD_GAP_S:
            return None
        if self._hold_since is None and self._hold_spent:
            return None
        if not self._hold_applies(at, policy):
            return None
        self.goal_yaw = self._his_yaw
        self.goal_pitch = self._his_pitch
        return self._step_and_push(at, factor=factor)

    def _open_aside_goal(self, base: float) -> float:
        """BRIEF 378: one bearing `open_aside_bound_deg` off `base`, inside reach.

        The side is drawn; the clamp to `YAW_MAX_DEG` can only bring the goal
        CLOSER to him, so the bound holds on both sides of the envelope.
        """
        side = 1.0 if self.rng.random() < 0.5 else -1.0
        goal = base + side * open_aside_bound_deg()
        if abs(goal) > YAW_MAX_DEG:
            goal = base - side * open_aside_bound_deg()
        return max(-YAW_MAX_DEG, min(YAW_MAX_DEG, goal))

    def _cut_short(self) -> bool:
        """BRIEF 378: end a dwell early when his turn goes live mid-aside."""
        if self.aside_defer is None:
            return False
        return self._his_turn_live()

    def _begin_return(self, at: float, policy: Follow, *,
                      factor: float = 1.0) -> Frame | None:
        """BRIEF 378: send the head back to his last bearing; write the aside's row.

        The return SLEWS (at the aside's own rate) rather than stepping, for
        `_adopted_face_yaw`'s reason: a one-frame jump of tens of degrees is the
        "large fast movements" fault. It lasts the slew time back plus
        `PRESENT_S`, perception's own window for a face to count as present,
        and the first face of his that passes ends it (`on_frame`).
        """
        ret = self._aside_exclude(policy)
        self._write_aside_row(at, ret)
        if ret is None:
            return None
        self.counts.aside_returns += 1
        self.goal_yaw = float(ret)
        self.goal_pitch = self.last_face_pitch or 0.0
        rate = SLEW_DEG_PER_S * factor
        back_s = abs(self.yaw - self.goal_yaw) / rate if rate > 0.0 else 0.0
        self._return_until = at + back_s + PRESENT_S
        #: The return frame goes NOW, on the dwell's last tick, not a push
        #: period later: the body's target TTL is running.
        self._next_push_at = at
        return self._step_and_push(at, factor=factor)

    def _write_aside_row(self, at: float, return_deg: float | None) -> None:
        """The ONE row per aside. Never raises into the tick."""
        bearing = self._aside_bearing
        self._aside_started_at = None
        self._aside_bearing = None
        if self.on_aside is None or bearing is None:
            return
        try:
            self.on_aside(self._aside_dwell, float(bearing), at,
                          None if return_deg is None else float(return_deg),
                          self._aside_open)
        except Exception as exc:  # noqa: BLE001 - a row never stops the head
            self.last_error = f"on_aside: {type(exc).__name__}: {exc}"

    def _abandon_aside(self, at: float) -> None:
        """BRIEF 378: a policy change cuts off an aside or a return in flight."""
        if self._aside_until is not None:
            self._aside_until = None
            self._write_aside_row(at, None)
        self._return_until = None

    def _conversation_open(self) -> bool:
        """BRIEF 378: the conversation flag, True only on a True. Never raises.

        A throw reads as OPEN -- the small, rare aside -- because the failure it
        guards against is a full look-away in his conversation; the throw lands
        in `last_error`.
        """
        if self.conversation is None:
            return False
        try:
            return self.conversation() is True
        except Exception as exc:  # noqa: BLE001 - a read never stops the head
            self.last_error = f"conversation: {type(exc).__name__}: {exc}"
            return True

    def _his_turn_live(self) -> bool:
        """True while a turn of his is in flight. Never raises into the tick.

        **BRIEF 378: A SEAM THAT CANNOT ANSWER DEFERS (FAILS CLOSED).** Until
        378 a throw read as NOT live and the aside went ahead, on the argument
        that a seam fault must not silently restore the stare. It was not
        silent and it was not rare: `app._aside_defer` imported `his_turn_live`
        from a module it does not live in from 226 on, every call raised, and
        three asides fired inside his sentences. Now a throw, or a None
        ("could not tell"), defers, is counted in `asides_defer_failed` on
        `/health`, and lands in `last_error` -- the stare it costs is visible,
        the look-away mid-sentence it prevents is not something he should see.
        """
        if self.aside_defer is None:
            return False
        try:
            live = self.aside_defer()
        except Exception as exc:  # noqa: BLE001 - a read never stops the head
            self.last_error = f"aside_defer: {type(exc).__name__}: {exc}"
            self.counts.asides_defer_failed += 1
            return True
        if live is None:
            self.counts.asides_defer_failed += 1
            return True
        return bool(live)

    def _aside_exclude(self, policy: Follow) -> float | None:
        """The bearing an aside must NOT pick: the person being followed.

        `last_face_yaw` only when it is HIS -- the same test the `Away` branch
        makes, because a stale bearing from somebody else is not an exclusion
        worth making and `Follow(None)` has no particular person to avoid.
        """
        if policy.who is not None and self.last_face_who != policy.who:
            return None
        return self.last_face_yaw

    def _aside_band(self, factor: float) -> tuple[tuple[float, float] | None, bool]:
        """The live period band, or None. Never raises into the tick.

        Returns `(band, errored)`. `errored` is what keeps `asides_no_band` and
        `asides_band_error` MUTUALLY EXCLUSIVE, so neither double-counts the
        other and a reader can add them.

        The same contract `_rest` keeps and for the same reason: a cadence read
        that throws must not stop the head. A throw reads as "no asides", which
        is the pre-226 behaviour, and lands in `last_error` where `/health` sees
        it -- the head goes on following and the fault is visible, rather than
        the robot staring with nobody able to say why.
        """
        try:
            band = self.aside_band(factor) if self.aside_band is not None else None
        except Exception as exc:  # noqa: BLE001 - a cadence read never stops the head
            self.last_error = f"aside_band: {type(exc).__name__}: {exc}"
            self.counts.asides_band_error += 1
            return None, True
        if band is None:
            return None, False
        low, high = band
        return (float(low), float(high)), False

    def _asleep(self, at: float) -> Frame | None:
        """The stop half: DRIFT to the centred sleep pose, then move nothing.

        **RYAN, RYAN-DECISIONS 68, 2026-10-13: "no, it should drift into a
        sleep pose with head centered."** Until task 176 this method pushed
        nothing and moved nothing from the first resting tick, which is why
        widening the stop to `Follow` could not be the whole fix: the head would
        have HELD at the last face target, and a stop that looks like a freeze
        is what Ryan reported on 2026-10-13 (a 27.449 s frozen stare). So:

          * `goal_yaw` is 0.0 and `goal_pitch` is `SLEEP_PITCH_DEG` -- "head
            centered", in the convention this frame is read in (see the
            constant; the five degrees are not ours to add);
          * the slew runs at `SLEEP_SLEW_DEG_PER_S`, so the move takes up to
            `SLEEP_DRIFT_S` and is NEVER a snap. The rate is passed explicitly
            rather than left to `_step_and_push`'s default, because that default
            is `SLEW_DEG_PER_S * factor` and `factor` is `1 - depth`, which is
            ~0 at `resting` -- the drift would have a rate of zero and the head
            would freeze exactly as before, silently;
          * ONCE ARRIVED it is the old stop verbatim: push nothing, move
            nothing, return None. The body's synthetic target then releases on
            its own `SYNTH_TTL_MS` (400 ms) and the doze pose -- the sink, the
            up-tilt, the antenna droop, the breathing fade -- is the body's,
            which is where RYAN-DECISIONS 34 ("totally silent while sleeping")
            put it. Nothing is pushed for the rest of the sleep.

        **WHERE THE DRIFT STARTS FROM is decided once, on the resting EDGE, and
        it is the 2026-10-06 teleport in reverse.** `self.yaw` is the synthetic
        slew's idea of where the head is, and under `Follow`/`Glance` it is
        stale: those policies return perception's frames untouched and never
        touch it. Drifting from the stale value would push a first target the
        whole distance from the real head position in one frame -- the body's
        springs execute that at ~86 deg/s (`_adopted_face_yaw`), i.e. the snap
        this method exists to avoid. So on the edge the drift adopts the face
        bearing, under exactly `_adopted_face_yaw`'s condition (the policy being
        slept was actually PASSING faces) AND only while the body was really
        SENT one inside the last `PRESENT_S` (`_sent_a_face`, which is NOT
        `_present` -- see its docstring): a bearing the head was never sent to is
        a place the head is not. On every later
        resting tick the adoption must NOT be redone -- a face arriving each
        tick would reset the drift to the face for ever and it would never
        converge, which is a behaviour indistinguishable from the fault.

        The clocks are levelled with `at` so the first tick after a wake has a
        small `dt` and draws a fresh goal, instead of resuming against a base
        that is hours old. `_checkin_until` is dropped because a check-in armed
        in the last awake second would otherwise keep passing faces through
        `on_frame` while the eyes are off.
        """
        self.counts.asleep += 1
        self._checkin_until = None
        self._next_goal_at = at
        if self._asleep_since is None:
            self._asleep_since = at
            face_yaw = self._adopted_face_yaw(self.policy)
            if face_yaw is not None and self._sent_a_face(at):
                self.yaw = face_yaw
                if self.last_face_pitch is not None:
                    self.pitch = self.last_face_pitch
            self._last_step_at = at
            self._next_push_at = at
        self.goal_yaw = 0.0
        self.goal_pitch = SLEEP_PITCH_DEG
        if (self.yaw, self.pitch) == (0.0, SLEEP_PITCH_DEG):
            # Arrived (or never left): the stop, unchanged. `slew` returns the
            # goal EXACTLY once it is within one step, so this equality is the
            # same arrival test `_explore_step` already relies on and not a
            # float tolerance invented here.
            self._last_step_at = at
            self._next_push_at = at
            return None
        return self._step_and_push(at, rate=SLEEP_SLEW_DEG_PER_S)

    def _on_wake(self, at: float) -> None:
        """`resting` has gone false: re-arm the head. Task 176, step 2.

        **`_on_wake`, NOT `_wake`.** `wake()` is the `RestScalar`'s own method
        and the head must never call it (`test_social_gaze_rest.py::test_the_
        scaling_touches_no_constant_and_no_wake_path` asserts exactly that):
        this is the head's REACTION to the scalar having woken, read off
        `rest_read`, and the name says which side of that line it is on.

        The clocks go to `at` -- `_asleep` levelled them every tick, so this is
        belt and braces -- and `_next_goal_at` to `at`, so an `Explore` picks a
        FRESH goal on the next tick rather than waiting out a period measured
        from before the sleep. A `Follow` or `Glance` resumes by the only route
        it has: `on_frame`'s resting gate opens and the next perception frame
        passes verbatim, so the first thing that reaches the body after a wake
        with a face in frame IS that face.

        **`self.yaw` IS DELIBERATELY NOT MOVED TO `last_face_yaw` HERE**, which
        is what the check-in resume does (`tick`'s `Explore` branch) and what
        task 176's own brief asked for in those words. The check-in may do it
        because during a check-in the head WAS on the face; after a drift it is at
        CENTRE, and `self.yaw` is 0.0 because the drift put it there -- that is
        the true reading. Assigning the face bearing would make the slew's idea
        of the head jump to a place it is not, and the next pushed target would
        be the whole distance in one frame: precisely the fault
        `_adopted_face_yaw` was written to close on 2026-10-06, re-armed on the
        wake path. A later `_enter` into `Explore` still adopts the face bearing
        when the policy it leaves was a face-passing one, so nothing is lost.
        """
        self._asleep_since = None
        self._last_step_at = at
        self._next_push_at = at
        self._next_goal_at = at

    def tracking(self, who: str, at: float) -> bool:
        """BRIEF 378: is a live face track on `who` -- a face of theirs inside
        `PRESENT_S`? Asked by the look, which does not send a stale bearing to
        a person the head can already see."""
        return bool(who) and self.last_face_who == who and self._present(at)

    def _present(self, at: float) -> bool:
        return self.last_face_at is not None and at - self.last_face_at <= PRESENT_S

    def _sent_a_face(self, at: float) -> bool:
        """Was the body sent a face inside the last `PRESENT_S`?

        **NOT `_present`, AND THE DIFFERENCE IS A FAULT THIS CAUGHT.** `_present`
        answers "a face was SEEN recently", which is true of every dropped frame
        too, and the sleep drift's starting point needs "the head IS on the
        face". A driver that was BORN resting -- a brain restart while the robot
        sleeps, which `tests/rules/test_social_gaze_promotion.py`'s rig is --
        renders `Follow` with faces arriving and drops every one of them, so
        `_present` is true while the head has never been sent anywhere. Adopting
        the face bearing there would have drifted the head FROM a place it is not
        TO centre: a 22 deg snap away from centre followed by a slow return, the
        exact shape this drift exists to remove, and measured on that test
        before this predicate replaced `_present` here.
        """
        return (self.last_sent_face_at is not None
                and at - self.last_sent_face_at <= PRESENT_S)

    def _explore_step(self, at: float, period: tuple[float, float], *,
                      exclude: float | None, factor: float = 1.0) -> Frame | None:
        if at >= self._next_goal_at:
            if factor <= 0.0:
                # THE ONE PLACE `1 - depth == 0` IS ANSWERED, and it is answered
                # without a constant. At factor 0 the goal is the origin
                # whatever bucket is coldest and the slew rate is 0, so the head
                # holds still -- the INTERVAL BETWEEN DISTINCT GOALS is infinite,
                # which is what "period divided by `1 - depth`" means in the
                # limit, and nothing is divided.
                #
                # Three things this shape gets right that `_next_goal_at =
                # math.inf` did not. (a) The SCHEDULE STAYS FINITE: parked at
                # infinity, a wake that did not pass through `resting` -- and
                # `W == rest_at` exactly can be left by a `wake` without ever
                # crossing into resting -- would leave `at >= inf` false for
                # ever and the head frozen on its last goal for the rest of the
                # process. (b) NO `rng` DRAW IS BURNED, so the goal sequence a
                # seeded test (or the robot) sees does not depend on how many
                # ticks were spent at depth 1. (c) It is idempotent: re-entering
                # every tick costs two assignments and changes nothing.
                self.goal_yaw = 0.0
                self.goal_pitch = 0.0
                self._next_goal_at = at
            else:
                # The bucket rotation is chosen at FULL reach and the amplitude
                # is scaled after, so the head still works its way around the
                # room in the same order when sleepy -- just over a narrower
                # arc. Each `rng` draw happens before its scaling, so the
                # sequence a seeded test sees is the sequence at any depth.
                #:
                #: BRIEF 640: THE ONE IDLE CHOOSER OF A BEARING, shared by
                #: `Explore`, `Away` and the look aside. The bucket is weighted
                #: by the face map and the pitch is drawn about the upward
                #: centre, moved toward where faces were found at that bearing;
                #: the draw itself (one `rng.uniform` over the same spread) is
                #: the same draw, so the sequence is the same sequence.
                full_yaw = self.buckets.coldest(
                    at, exclude=exclude, weight=self.face_map.yaw_weight(at))
                self.goal_yaw = full_yaw * factor
                draw = self.rng.uniform(*PITCH_RANGE_DEG)
                self.goal_pitch = self._idle_pitch(full_yaw, draw, at) * factor
                self._next_goal_at = at + self.rng.uniform(*period) / factor
                #: ONE PER DISTINCT GOAL, AND IT HAS TO BE IN *THIS* BRANCH.
                #: The enclosing `if` is not "a goal was minted" -- at factor 0
                #: the arm above parks the goal at the origin and sets
                #: `_next_goal_at = at`, so the condition is true again on the
                #: NEXT tick and stays true for as long as the head is at depth
                #: 1. An increment one level up would therefore count TICKS
                #: SPENT ASLEEP, at the poll rate, and read as a storm of new
                #: goals while the head was deliberately still -- the
                #: instrument reporting the attempt instead of the result. The
                #: parked arm chooses no bearing and burns no `rng` draw (see
                #: its own note), so there is no goal there to count.
                #:
                #: Guarded on the policy's `kind` rather than
                #: `isinstance(self.policy, Explore)` so this agrees with F1's
                #: consumer BY CONSTRUCTION: `moment.py` discriminates on
                #: `kind`, and `Away` is a separate frozen dataclass carrying
                #: `kind = "away"` that reaches this same method.
                #:
                #: `.kind` DIRECTLY, never `getattr(self.policy, "kind", None)`:
                #: every member of the `Policy` union declares `kind` as a
                #: field, so the attribute is not a maybe, and a default here
                #: would turn a future rename into this counter silently
                #: freezing at 0 -- a guard that cannot fail -- instead of an
                #: AttributeError that says so.
                if self.policy.kind == "explore":
                    self.counts.explore_goals += 1
                #: BRIEF 668: THE OPENING, offered once per distinct idle goal
                #: (this branch, for the reason the count above gives). What
                #: takes it holds the head through the relay; nothing here
                #: waits for it, and a seam that raises costs the head nothing.
                if self.on_look_around is not None:
                    try:
                        self.on_look_around(at)
                    except Exception:  # noqa: BLE001
                        log.warning("gaze policy: the look-around seam raised",
                                    exc_info=True)
        return self._step_and_push(at, factor=factor)

    def _idle_pitch(self, yaw_deg: float, draw: float, at: float) -> float:
        """BRIEF 640: a pitch drawn about `PITCH_CENTRE_DEG`, its centre moved
        to the face map's at `yaw_deg`, inside `PITCH_REACH_DEG`."""
        shifted = draw + self.face_map.centre_deg(yaw_deg, at) - PITCH_CENTRE_DEG
        return max(-PITCH_REACH_DEG, min(PITCH_REACH_DEG, shifted))

    def look_pitch(self, yaw_deg: float, at: float) -> float:
        """BRIEF 640: where to look vertically at a bearing chosen without a
        face -- the orient reflex's turn toward a sound: the centre of the idle
        draw there, upward and weighted by the face map, inside reach."""
        centre = self.face_map.centre_deg(float(yaw_deg), float(at))
        return max(-PITCH_REACH_DEG, min(PITCH_REACH_DEG, centre))

    def seed_face_map(self, rows: Any, at: float) -> int:
        """BRIEF 640: the start's read-back of settled looks on a face, as
        `(epoch_s, pose_yaw_deg, pose_pitch_deg)` (`telemetry.
        settled_face_poses`), each faded to `at`. Returns how many it took."""
        self.face_map._fade_to(float(at))
        taken = 0
        for when, yaw, pitch in rows or ():
            try:
                if self.face_map.learn(*target_of_pose(yaw, pitch), float(when)):
                    taken += 1
            except (TypeError, ValueError):
                continue
        self.face_map.seeded += taken
        return taken

    def _step_and_push(self, at: float, *, factor: float = 1.0,
                       rate: float | None = None) -> Frame | None:
        dt = 0.0 if self._last_step_at is None else at - self._last_step_at
        self._last_step_at = at
        if rate is None:
            # The two awake rates. `rate` is passed explicitly by exactly one
            # caller, `_asleep`, whose drift must not be scaled by `1 - depth`
            # (which is ~0 at `resting`): see that method.
            rate = (ORIENT_SLEW_DEG_PER_S
                    if isinstance(self.policy, Orient) or is_bearing_glance(self.policy)
                    else SLEW_DEG_PER_S * factor)
        self.yaw = slew(self.yaw, self.goal_yaw, dt, rate=rate)
        self.pitch = slew(self.pitch, self.goal_pitch, dt, rate=rate)
        # Swept at the bearing this yaw STANDS FOR at full reach, not at the
        # compressed one: otherwise a sleepy head never reaches the outer
        # buckets, `coldest` returns the same one for ever, and the robot stops
        # rotating its attention as well as narrowing it.
        self.buckets.sweep(self.yaw / factor if factor > 0.0 else self.yaw, at)
        if at < self._next_push_at:
            return None
        self._next_push_at = at + SYNTH_PERIOD_S
        self._last_synth_at = at
        self.counts.synthetic += 1
        return synthetic_target(self.yaw, self.pitch, at=at)

    def _expire(self, at: float) -> None:
        """End a `Glance` or an `Orient` whose time is up."""
        policy = self.policy
        if isinstance(policy, Glance) and at - self.since >= float(policy.dwell_s):
            self.set(self._resolve_then(policy.then), at)
        elif isinstance(policy, Orient) and at - self.since >= float(policy.ttl_s):
            self.set(self._resolve_then(policy.then), at)

    # ---- what a reader sees ------------------------------------------

    def snapshot(self, *, at: float) -> dict[str, Any]:
        depth, resting, quiet = self._rest3()
        return {
            **describe(self.policy),
            #: What the idle motion is being scaled BY, so the rule can be read
            #: off `/health` live rather than inferred from the head.
            "rest": {"depth": round(depth, 3), "resting": resting, "quiet": quiet,
                     "factor": round(rest_factor(depth), 3)},
            "since_s": round(max(0.0, at - self.since), 3),
            "checkin": self._checkin_until is not None and at < self._checkin_until,
            "counts": dict(self.counts.__dict__),
            #: TASK 210 RULING 3, AS A PAIR. `glances` alone cannot say
            #: whether a zero is an empty house or a glance that never
            #: reaches the head; `refused` beside it is the discriminator,
            #: and `known` is the focus history's size so a reader can tell
            #: "nobody new" from "this process has never seen anybody".
            "glances": self.glances,
            "glances_refused": self.glances_refused,
            "focus_known": len(self._focus_history),
            #: BRIEF 640: how much the face map holds and whether it weighs.
            "face_map": self.face_map.snapshot(at),
            "last_error": self.last_error,
        }


__all__ = [
    "CHECKIN_DWELL_S",
    "CHECKIN_S",
    "GLANCE_HISTORY_S",
    "HOLD_GAP_S",
    "ROOM_EXPIRED",
    "ROOM_HOLDS",
    "ROOM_LEFT",
    "ROOM_RECHECK_S",
    "BoundRead",
    "RoomHoldRead",
    "is_release",
    "GLANCE_KEY_SPACES",
    "EXPLORE_PERIOD_S",
    "FACE_MAP_ENOUGH",
    "FACE_MAP_HALF_LIFE_S",
    "FACE_MAP_SEED_S",
    "FaceMap",
    "PITCH_CENTRE_DEG",
    "PITCH_RANGE_DEG",
    "PITCH_REACH_DEG",
    "PITCH_SPREAD_DEG",
    "camera_vertical_field_deg",
    "target_of_pose",
    "FOLLOW_ANY",
    "FOLLOW_CAPTURE_SANE_S",
    "FOLLOW_DEADBAND_DEG",
    "FOLLOW_MOVE_START_S",
    "FOLLOW_SETTLE_FALLBACK_S",
    "FOLLOW_SETTLE_MAX_S",
    "FOLLOW_STALE_S",
    "FOLLOW_STEP_FRACTION",
    "NAMED_PRESENT_S",
    "ID_KEY_PREFIX",
    "ORIENT_SLEW_DEG_PER_S",
    "POLICY_ENV",
    "SLEEP_DRIFT_S",
    "SLEEP_PITCH_DEG",
    "SLEEP_SLEW_DEG_PER_S",
    "SLEW_DEG_PER_S",
    "SYNTH_PERIOD_S",
    "SYNTH_TTL_MS",
    "TRACK_WHO_PREFIX",
    "YAW_MAX_DEG",
    "Away",
    "Buckets",
    "Explore",
    "Follow",
    "Glance",
    "is_bearing_glance",
    "GazePolicyDriver",
    "Orient",
    "Policy",
    "AsideBandRead",
    "RestRead",
    "boot_policy",
    "describe",
    "frame_who",
    "rest_factor",
    "slew",
    "synthetic_target",
]
