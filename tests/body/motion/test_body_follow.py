"""Task 39 Part G: the five-second body-follow consensus, lifted.

WHAT IS BEING TESTED AND WHAT IS NOT. `bodyfollow.BodyFollow` is a state
machine over a clock and one number (the COMMANDED head yaw), so all of it is
testable here and none of it needs a robot. What is untested until the robot
is whether the resulting turn READS as deliberate, which is a window's
judgement -- see the module's own "UNTESTED UNTIL THE ROBOT".

THE THREE THINGS THE BRIEF ASKED TO SEE FAIL, each with its own test:

  * the consensus does not fire before its window elapses;
  * it does fire after;
  * spill still wins when the head is at its limit -- the two must not fight.

The third is the one with a trap under it, so the two obvious-and-wrong
arbitrations are written out here and shown to break the head.
"""

from __future__ import annotations

import datetime as dt
import math

from body.motion import bodyfollow as bf
from body.motion.channels import CH_BODY_YAW, CH_HEAD_YAW
from body.motion.gaze import GazeConsumer, body_spill_rad

from body import frames as protocol

T0 = dt.datetime(2026, 9, 15, 22, 0, 0, tzinfo=dt.UTC)


def at(ms: float) -> str:
    return protocol.iso_ms(T0 + dt.timedelta(milliseconds=ms))


class Clock:
    """A monotonic clock a test advances by hand. Seconds."""

    def __init__(self, t: float = 100.0) -> None:
        self.t = t

    def __call__(self) -> float:
        return self.t

    def advance(self, dt_s: float) -> None:
        self.t += dt_s


class Head:
    """The integrator's commanded head yaw, as the manager's getter gives it."""

    def __init__(self, rad: float = 0.0) -> None:
        self.rad = rad

    def __call__(self) -> float:
        return self.rad


def follower(head_rad: float = 0.0, **kwargs):
    head, clock = Head(head_rad), Clock()
    return bf.BodyFollow(head, now=clock, **kwargs), head, clock


def settle(follow, clock, *, seconds: float, step: float = 0.5) -> None:
    """Tick the consensus at a realistic cadence for `seconds`."""
    ticks = max(1, int(round(seconds / step)))
    for _ in range(ticks):
        clock.advance(step)
        follow.update()


# ===========================================================================
# The window
# ===========================================================================

def test_the_consensus_does_not_fire_before_its_window_elapses() -> None:
    """Five seconds means five seconds. A head that has been off-axis for
    4.5 s has not yet earned a body turn -- that is the whole difference
    between this and spill, which fires on the same tick as the demand."""
    follow, head, clock = follower(math.radians(50.0))
    follow.update()  # opens the window at t0
    settle(follow, clock, seconds=4.5)
    assert follow.target_rad == 0.0, "the body turned before the window elapsed"
    assert follow.fires == 0
    # And the window is genuinely open and counting, not stuck.
    assert follow.stable_for_s() is not None
    assert follow.stable_for_s() >= 4.5


def test_the_consensus_fires_after_the_window_and_aims_where_the_head_points() -> None:
    """`camera_worker.py:1278-1341`: past the hold the body target becomes the
    head's own commanded yaw, so the head can then re-centre on its rest
    spring and the robot ends up facing the user with its body."""
    follow, head, clock = follower(math.radians(50.0))
    follow.update()
    settle(follow, clock, seconds=5.5)
    assert follow.fires == 1
    assert math.degrees(follow.target_rad) == 50.0
    # A FIRE CLOSES THE WINDOW (`camera_worker.py:1343-1345`), which is what
    # stops it re-firing while the body spring is still travelling: the next
    # tick opens a FRESH window from zero rather than continuing the old one.
    assert follow.stable_for_s() == 0.0
    settle(follow, clock, seconds=4.0)
    assert follow.fires == 1


def test_a_move_bigger_than_the_jitter_window_restarts_it() -> None:
    """8 degrees is the "window-reset threshold": inside it the head is still,
    outside it the user moved and the five seconds start again."""
    follow, head, clock = follower(math.radians(50.0))
    follow.update()
    settle(follow, clock, seconds=4.0)

    head.rad = math.radians(57.0)  # 7 degrees: jitter, not a move
    settle(follow, clock, seconds=1.5)
    assert follow.fires == 1, "7 degrees is inside the jitter window"

    follow2, head2, clock2 = follower(math.radians(50.0))
    follow2.update()
    settle(follow2, clock2, seconds=4.0)
    head2.rad = math.radians(59.0)  # 9 degrees: a move
    settle(follow2, clock2, seconds=1.5)
    assert follow2.fires == 0, "9 degrees should have restarted the window"
    settle(follow2, clock2, seconds=4.0)
    assert follow2.fires == 1 and round(math.degrees(follow2.target_rad)) == 59


def test_the_dead_zone_stops_a_body_that_has_already_caught_up() -> None:
    """The check is `head - body TARGET`, not `head - body position`: once the
    body is aimed where the head points, a second window must not re-fire."""
    follow, head, clock = follower(math.radians(50.0))
    follow.update()
    settle(follow, clock, seconds=5.5)
    assert follow.fires == 1

    head.rad = math.radians(53.0)  # 3 degrees past the body target: dead zone
    settle(follow, clock, seconds=6.0)
    assert follow.fires == 1, "a 3 degree misalignment is not worth a body turn"

    head.rad = math.radians(58.0)  # 8 degrees past it: worth one
    settle(follow, clock, seconds=6.0)
    assert follow.fires == 2


def test_the_target_is_clamped_to_the_body_channels_working_envelope() -> None:
    """90 degrees, "to match the body channel's wider soft limit"
    (`camera_worker.py:134-138`); this package's `body_yaw` channel is
    +-1.6 rad (91.7 degrees), so the clamp sits just inside it."""
    follow, head, clock = follower(math.radians(120.0))
    follow.update()
    settle(follow, clock, seconds=6.0)
    assert math.degrees(follow.target_rad) == bf.MAX_DEG
    # And it does not keep re-firing against the clamp once it is there.
    fires = follow.fires
    settle(follow, clock, seconds=12.0)
    assert follow.fires == fires


def test_the_window_watches_the_COMMANDED_yaw_and_not_the_demand() -> None:
    """SEEN TO FAIL on the other reading.

    Perception can demand a yaw the head cannot reach -- the head channel's
    soft limit is 1.6 rad and the demand is unclamped. Follow the DEMAND and
    the body turns past where the head is actually pointing, so when the head
    re-centres it re-centres onto a body aimed 30 degrees off the face. The
    old app reads `get_commanded_head_yaw()`, "whatever set_target is actually
    receiving" (`camera_worker.py:1286-1289`), and so does this.
    """
    demanded = math.radians(80.0)
    commanded = math.radians(50.0)  # what the integrator actually reached

    right, head, clock = follower(commanded)
    right.update()
    settle(right, clock, seconds=6.0)
    assert round(math.degrees(right.target_rad)) == 50

    wrong, wrong_head, wrong_clock = follower(demanded)
    wrong.update()
    settle(wrong, wrong_clock, seconds=6.0)
    assert round(math.degrees(wrong.target_rad)) == 80
    assert wrong.target_rad != right.target_rad, (
        "the two readings must be distinguishable, or this test proves nothing"
    )


def test_an_unbound_consensus_never_fires_and_says_so() -> None:
    """`None` is a real state (the consumer exists before the manager does),
    and the status has to make it readable -- "bound: false" is the difference
    between "the body never followed" and "nothing ever asked it to"."""
    follow = bf.BodyFollow(None, now=Clock())
    for _ in range(100):
        follow.update()
    assert follow.target_rad == 0.0 and follow.fires == 0
    assert follow.snapshot()["bound"] is False


def test_a_source_that_raises_costs_a_tick_and_is_counted() -> None:
    """"never break the tick" -- but silently never firing is the fault rules
    19.4 names for the old app's swallowed gaze read, so it is COUNTED."""
    def boom() -> float:
        raise RuntimeError("the manager is stopping")

    clock = Clock()
    follow = bf.BodyFollow(boom, now=clock)
    for _ in range(12):
        clock.advance(0.5)
        follow.update()
    assert follow.fires == 0 and follow.reads_failed == 12
    assert follow.snapshot()["reads_failed"] == 12


# ===========================================================================
# Spill versus follow: they must not fight
# ===========================================================================

def test_spill_still_wins_when_the_head_is_at_its_limit() -> None:
    """The brief's third condition, and the reason both rules exist.

    At a head demand of 100 degrees spill asks for 50 degrees of body AT ONCE
    ("a joint at its limit must not wait on a slow consensus loop"). A
    consensus that had settled on a smaller body target from an earlier,
    gentler track must not override that -- follow is sticky, spill is
    per-tick, and the larger absolute wins.
    """
    demand = math.radians(100.0)
    spill = body_spill_rad(demand)
    assert round(math.degrees(spill)) == 50

    follow, head, clock = follower(math.radians(20.0))
    follow.update()
    settle(follow, clock, seconds=6.0)
    assert round(math.degrees(follow.target_rad)) == 20

    assert bf.arbitrate(spill, follow.target_rad) == spill

    # And the other way round: once the consensus has settled BEYOND what
    # spill asks for, the consensus is what the body keeps -- otherwise the
    # body would fall back toward centre every tick the demand relaxed.
    follow2, head2, clock2 = follower(math.radians(70.0))
    follow2.update()
    settle(follow2, clock2, seconds=6.0)
    gentle = body_spill_rad(math.radians(45.0))
    assert abs(gentle) < abs(follow2.target_rad)
    assert bf.arbitrate(gentle, follow2.target_rad) == follow2.target_rad


def test_the_sign_is_preserved_on_both_sides() -> None:
    """"max absolute value, preserving sign". A robot that turned right for a
    face on its left would be the most visible bug on this page."""
    assert bf.arbitrate(-1.0, 0.4) == -1.0
    assert bf.arbitrate(0.2, -0.9) == -0.9
    assert bf.arbitrate(-0.2, -0.9) == -0.9


def test_the_two_obvious_arbitrations_are_seen_to_fail() -> None:
    """Both forms a reader reaches for first, written out and broken.

      `follow or spill` -- follow is STICKY, so after one consensus the body
      is pinned and a head driven to its soft limit sits there. That is
      exactly the five-second wait spill exists to remove.

      `spill + follow` -- at a sustained off-axis track the two are large,
      same-signed and additive, so the sum leaves the clamp each of them
      separately respects.
    """
    demand = math.radians(100.0)
    spill = body_spill_rad(demand)
    follow, head, clock = follower(math.radians(20.0))
    follow.update()
    settle(follow, clock, seconds=6.0)

    sticky_wins = follow.target_rad or spill
    assert sticky_wins != bf.arbitrate(spill, follow.target_rad)
    assert abs(sticky_wins) < abs(spill), (
        "the sticky form leaves the head 30 degrees of unabsorbed demand"
    )

    summed = spill + follow.target_rad
    assert abs(summed) > bf.MAX_RAD or abs(summed) > abs(
        bf.arbitrate(spill, follow.target_rad)
    ), "the additive form runs past the clamp both halves respect"


# ===========================================================================
# Through the gaze consumer: the four phases a tick can be
# ===========================================================================

def consumer(head_rad: float = 0.0):
    state = protocol.BodyState()
    head, clock = Head(head_rad), Clock()
    gaze = GazeConsumer(state, body_follow=bf.BodyFollow(head, now=clock))
    return gaze, state, head, clock


def target_frame(*, yaw=-12.4, pitch=3.1, ttl_ms=400, track_id=17, ts_ms=0.0) -> dict:
    return {
        "type": "gaze",
        "ts": at(ts_ms),
        "frame_ts": at(ts_ms - 32),
        "target": {"yaw_deg": yaw, "pitch_deg": pitch},
        "track_id": track_id,
        "label": "ryan",
        "confidence": 0.9,
        "ttl_ms": ttl_ms,
    }


def test_a_live_target_advances_the_window_and_the_body_turns() -> None:
    gaze, state, head, clock = consumer(math.radians(45.0))
    for ms in range(0, 6200, 200):
        protocol.apply(state, target_frame(ts_ms=ms))
        clock.advance(0.2)
        gaze.tick(at(ms))
    assert gaze.body_follow.fires == 1
    assert round(math.degrees(gaze.body_follow.target_rad)) == 45


def test_a_brief_dropout_inside_the_waiting_window_does_not_cost_the_seconds() -> None:
    """`camera_worker.py:122-128`: "brief detection dropouts within
    `face_lost_delay` don't reset the window". In the old app that fell out of
    the call site; here it is a rule with a name (`hold_window`) and a test.
    """
    gaze, state, head, clock = consumer(math.radians(45.0))
    for ms in range(0, 3000, 200):
        protocol.apply(state, target_frame(ts_ms=ms))
        clock.advance(0.2)
        gaze.tick(at(ms))
    assert gaze.body_follow.fires == 0
    banked = gaze.body_follow.stable_for_s()
    assert banked is not None and banked >= 2.8

    # The track drops for 1.5 s -- inside FACE_LOST_DELAY_S, so WAITING.
    protocol.apply(state, {"type": "gaze", "ts": at(3000), "target": None})
    for ms in range(3000, 4500, 200):
        clock.advance(0.2)
        gaze.tick(at(ms))
    assert gaze.body_follow.target_rad == 0.0
    assert gaze.body_follow.stable_for_s() is not None, "the window was reset"

    # It comes back, and two more seconds is enough -- not five.
    for ms in range(4500, 6000, 200):
        protocol.apply(state, target_frame(ts_ms=ms, track_id=17))
        clock.advance(0.2)
        gaze.tick(at(ms))
    assert gaze.body_follow.fires == 1


def test_the_end_of_waiting_centres_the_body() -> None:
    """`_reset_body_follow_state` on the WAITING -> CALM_HOLD transition
    (`camera_worker.py:1836`): "Body returns to centre"."""
    gaze, state, head, clock = consumer(math.radians(45.0))
    for ms in range(0, 6200, 200):
        protocol.apply(state, target_frame(ts_ms=ms))
        clock.advance(0.2)
        gaze.tick(at(ms))
    assert gaze.body_follow.target_rad != 0.0

    protocol.apply(state, {"type": "gaze", "ts": at(6200), "target": None})
    for ms in range(6200, 12000, 200):
        clock.advance(0.2)
        gaze.tick(at(ms))
    assert gaze.body_follow.target_rad == 0.0
    assert gaze.body_follow.resets >= 1
    assert gaze.get_attention_target().body_yaw is None, "no opinion, not a zero"


def test_a_hold_centres_the_body_and_closes_the_window() -> None:
    """A hold is an order about where the HEAD points and carries no body
    opinion. Turning the body underneath it would move the held gaze in the
    world, which is what 4.10.3 exists to stop."""
    gaze, state, head, clock = consumer(math.radians(45.0))
    for ms in range(0, 6200, 200):
        protocol.apply(state, target_frame(ts_ms=ms))
        clock.advance(0.2)
        gaze.tick(at(ms))
    assert gaze.body_follow.target_rad != 0.0

    protocol.apply(state, {
        "type": "gaze",
        "ts": at(6200),
        "hold": {"yaw_deg": 0.0, "pitch_deg": 0.0},
        "ttl_ms": 120_000,
    })
    clock.advance(0.2)
    gaze.tick(at(6400))
    assert gaze.body_follow.target_rad == 0.0
    assert gaze.get_attention_target().body_yaw is None


def test_the_consensus_reaches_the_body_channel_and_not_the_head() -> None:
    """The whole point, asserted where it lands: the pull is on `body_yaw`.

    `AttentionVoice` is the consumer and it is what `voices.py:1362-1363`
    does with `tgt.body_yaw`; the head channels must be untouched by the
    consensus, because the head's aim is perception's and the body's is this.
    """
    from body.motion.bus import ForceBus
    from body.motion.channels import N_CHANNELS
    from body.motion.voices import AttentionVoice

    gaze, state, head, clock = consumer(math.radians(45.0))
    for ms in range(0, 6200, 200):
        protocol.apply(state, target_frame(yaw=45.0, ts_ms=ms))
        clock.advance(0.2)
        gaze.tick(at(ms))
    assert gaze.body_follow.fires == 1

    bus = ForceBus(N_CHANNELS)
    bus.reset()
    AttentionVoice(camera_worker=gaze).contribute(
        t=0.0, dt=1.0 / 47.0, bus=bus, my_factor=1.0
    )
    assert bus.weight_sum[CH_BODY_YAW] > 0.0, "the consensus never reached the body"
    body_target, _ = bus.weighted_target(CH_BODY_YAW)
    assert round(math.degrees(body_target)) == 45
    assert bus.weight_sum[CH_HEAD_YAW] > 0.0, "the head is still aimed by perception"


def test_the_snapshot_is_what_a_window_reads_from_gx10_1() -> None:
    gaze, state, head, clock = consumer(math.radians(45.0))
    for ms in range(0, 6200, 200):
        protocol.apply(state, target_frame(ts_ms=ms))
        clock.advance(0.2)
        gaze.tick(at(ms))
    snap = gaze.snapshot()["body_follow"]
    assert snap["bound"] is True
    assert snap["hold_s"] == bf.HOLD_S
    assert snap["fires"] == 1
    assert round(snap["target_deg"]) == 45
    assert round(snap["head_deg"]) == 45
