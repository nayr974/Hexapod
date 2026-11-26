"""Brief 629c: the last bound before the SDK, and a frozen head made visible.

Ryan, on body 0.8.23: "the robots head is jerking around quite a bit, I feel
like our movement limit / safety is missing". Body 0.8.21 bounded a pose only
INSIDE the integrator (`integrator.py` rate limit, head-speed budget, soft
limits): a writer that moves a channel other than through the springs, a head
yaw far from the body, and a pose the daemon's IK refuses all reached
`set_target` untouched. A refused pose froze the head behind acknowledged
sends, and nothing on the body said so.

Every test here drives the real `MovementManager` and reads what reaches the
sink's `set_target` (decomposed from the 4x4 the manager sends), or the
limiter's per-tick output where a quantity needs every tick. Each was run
red against body 0.8.24 first.
"""

from __future__ import annotations

import logging
import math
import random

import pytest
from body.motion import limiter as lim
from body.motion import workspace as ws
from body.motion.attention import AttentionTarget
from body.motion.channels import (
    CH_BODY_YAW,
    CH_HEAD_PITCH,
    CH_HEAD_ROLL,
    CH_HEAD_TX,
    CH_HEAD_TY,
    CH_HEAD_TZ,
    CH_HEAD_YAW,
)
from body.motion.emotion_specs import EMOTION_SPECS
from body.motion.manager import HEAD_PITCH_OFFSET_RAD, MovementManager

TICK_S = 1.0 / 47.0
REL = math.radians(65.0)


# ---------------------------------------------------------------------------
# The rig: a sink that records set_target, decomposed back to channels
# ---------------------------------------------------------------------------


def decompose(head, antennas, body_yaw) -> list[float]:
    """A sent pose back to the nine channels (the stdlib factory's
    Rz @ Ry @ Rx, translation in the last column; pitch less the manager's
    offset, so it reads in channel terms)."""
    r = head
    yaw = math.atan2(r[1][0], r[0][0])
    pitch = -math.asin(max(-1.0, min(1.0, r[2][0])))
    roll = math.atan2(r[2][1], r[2][2])
    return [r[0][3], r[1][3], r[2][3], roll, pitch - HEAD_PITCH_OFFSET_RAD, yaw,
            float(body_yaw), float(antennas[0]), float(antennas[1])]


class Sink:
    """Acknowledges every send and records it with the tick it came on."""

    def __init__(self) -> None:
        self.sent: list[tuple[int, list[float]]] = []
        self.tick = 0

    def set_target(self, head=None, antennas=None, body_yaw=None) -> None:
        self.sent.append((self.tick, decompose(head, antennas, body_yaw)))


class Look:
    """A gaze target the test moves."""

    def __init__(self, yaw: float = 0.0, pitch: float = 0.0,
                 body_yaw: float | None = None) -> None:
        self.yaw, self.pitch, self.body_yaw = yaw, pitch, body_yaw

    def get_attention_target(self) -> AttentionTarget:
        return AttentionTarget((0.0, 0.0, 0.0, 0.0, self.pitch, self.yaw),
                               self.body_yaw, 1.0, "gaze", 1.0)


def rig(look: Look | None = None, sink: Sink | None = None):
    sink = sink or Sink()
    mgr = MovementManager(current_robot=sink)
    mgr.camera_worker = look or Look()
    return mgr, sink


def drive(mgr: MovementManager, sink: Sink, seconds: float, *, t0: float = 0.0,
          at: dict | None = None, every=None) -> tuple[float, list[dict]]:
    """Tick for `seconds`; flush each committed pose to the sink inline.
    Returns the end time and, per tick, the limiter's output, the channels'
    positions, the leased channels and whether the guard held."""
    at = dict(at or {})
    ticks: list[dict] = []
    t = t0
    end = t0 + seconds
    while t < end - 1e-9:
        for when in sorted(w for w in at if t >= w - 1e-9):
            at.pop(when)()
        if every is not None:
            every(mgr, t)
        rows = mgr._head_budget.per_channel
        before = {i: row.leased_ticks for i, row in rows.items()}
        mgr._tick(t, TICK_S)
        pose = mgr._pending_pose
        mgr._pending_pose = None
        if pose is not None:
            mgr._send_pose(*pose)
        ticks.append({"t": t, "sent": list(mgr._sent),
                      "chan": [ch.p for ch in mgr.channels],
                      "guarded": mgr._limiter.last_guarded,
                      "leased": frozenset(i for i, row in rows.items()
                                          if row.leased_ticks > before[i])})
        sink.tick += 1
        t += TICK_S
    return t, ticks


def check_stream(mgr: MovementManager, sink: Sink, ticks: list[dict]) -> None:
    """Every bound on what reached `set_target`, and on every tick's output."""
    chans = mgr.channels
    caps = mgr._head_budget.caps
    lo = [max(ch.soft_lo, -ws.TXY_BOUND_M) if i in (CH_HEAD_TX, CH_HEAD_TY) else ch.soft_lo
          for i, ch in enumerate(chans)]
    hi = [min(ch.soft_hi, ws.TXY_BOUND_M) if i in (CH_HEAD_TX, CH_HEAD_TY) else ch.soft_hi
          for i, ch in enumerate(chans)]
    for _tick, p in sink.sent:
        for i in range(9):
            assert lo[i] - 1e-9 <= p[i] <= hi[i] + 1e-9, ("position", i, p[i])
        assert abs(p[CH_HEAD_YAW] - p[CH_BODY_YAW]) <= REL + 1e-9, ("relative", p)
        assert ws.reachable(p[CH_HEAD_TZ], p[CH_HEAD_ROLL],
                            p[CH_HEAD_PITCH] + HEAD_PITCH_OFFSET_RAD,
                            p[CH_HEAD_YAW] - p[CH_BODY_YAW]), ("workspace", p)
    for (ta, a), (tb, b) in zip(sink.sent, sink.sent[1:], strict=False):
        k = tb - ta
        for i, ch in enumerate(chans):
            assert abs(b[i] - a[i]) <= ch.rate_limit * TICK_S * k + 1e-6, ("speed", i, tb)
    vel_prev = None
    for a, b in zip(ticks, ticks[1:], strict=False):
        v = [(y - x) / TICK_S for x, y in zip(a["sent"], b["sent"], strict=True)]
        for i, ch in enumerate(chans):
            capped = i in caps and i not in b["leased"]
            vmax = min(ch.rate_limit, caps[i]) if capped else ch.rate_limit
            assert abs(v[i]) <= vmax + 1e-6, ("speed", i, b["t"], v[i])
            if vel_prev is not None and not b["guarded"]:
                acc = abs(v[i] - vel_prev[i]) / TICK_S
                assert acc <= ch.rate_limit / (2.0 * TICK_S) + 1e-3, ("accel", i, b["t"], acc)
        vel_prev = v


class Rogue:
    """A writer that moves a channel's POSITION, outside the springs -- what
    every bound inside the integrator never sees."""

    name = "RogueVoice"

    def __init__(self, writes: dict[int, float], from_t: float) -> None:
        self.writes, self.from_t, self.channels = writes, from_t, None

    def is_alive(self, t: float) -> bool:
        return True

    def contribute(self, t, dt, bus, my_factor) -> None:
        if t >= self.from_t:
            for i, p in self.writes.items():
                self.channels[i].p = p
                self.channels[i].v = 0.0


def add_rogue(mgr: MovementManager, writes: dict[int, float], from_t: float) -> None:
    rogue = Rogue(writes, from_t)
    rogue.channels = mgr.channels
    mgr.voices.append(rogue)
    mgr._always_on = tuple(mgr._always_on) + (rogue,)


# ---------------------------------------------------------------------------
# The briefed tests
# ---------------------------------------------------------------------------


def test_a_90_degree_step_reaches_the_sdk_as_a_ramp() -> None:
    """A writer puts head yaw and body yaw at 90 degrees in one tick. What
    reaches `set_target` is a ramp: no send more than the speed bound away
    from the one before, and it gets there. RED on 0.8.24: one 90 degree step."""
    mgr, sink = rig()
    add_rogue(mgr, {CH_HEAD_YAW: math.pi / 2, CH_BODY_YAW: math.pi / 2}, from_t=1.0)
    _t, ticks = drive(mgr, sink, 6.0)
    check_stream(mgr, sink, ticks)
    yaws = [p[CH_HEAD_YAW] for _k, p in sink.sent]
    assert max(abs(b - a) for a, b in zip(yaws, yaws[1:], strict=False)) <= (
        mgr._head_budget.caps[CH_HEAD_YAW] * TICK_S + 1e-9)
    # it gets where the channel is (the writer's 90 deg, less the one tick of
    # spring the gaze pulls it back by before the writer writes again)
    assert yaws[-1] == pytest.approx(ticks[-1]["chan"][CH_HEAD_YAW], abs=1e-6)
    assert yaws[-1] > math.radians(85.0)
    ramp_ticks = sum(1 for k in ticks if 0.01 < k["sent"][CH_HEAD_YAW] < math.radians(85.0))
    assert ramp_ticks >= int(math.radians(85.0) / (mgr._head_budget.caps[CH_HEAD_YAW] * TICK_S)) - 2


def test_a_pitch_target_of_minus_one_rad_is_clipped_to_the_bound() -> None:
    """-1.0 rad of pitch, asked through the gaze and written past the springs:
    the sent pitch never passes the channel's -0.6 rad, and what the body
    reports as commanded (the `pose` frame, body-follow) is what it sent.
    The gaze half is green on 0.8.24 too (the integrator's soft limit clips
    it); RED on 0.8.24 for the written half: -1.0 rad went out."""
    mgr, sink = rig(Look(pitch=-1.0))
    _t, ticks = drive(mgr, sink, 3.0)
    floor = mgr.channels[CH_HEAD_PITCH].soft_lo - 1e-9
    assert min(p[CH_HEAD_PITCH] for _k, p in sink.sent) >= floor
    # ... and written AFTER the springs, between the integrator and the send
    # (the integrator's own soft-limit clamp never sees such a writer)
    mgr2, sink2 = rig()
    after_step = mgr2._prune_dead_voices

    def write_after_the_springs(t):
        after_step(t)
        if t >= 0.5:
            mgr2.channels[CH_HEAD_PITCH].p = -1.0

    mgr2._prune_dead_voices = write_after_the_springs
    _t, ticks2 = drive(mgr2, sink2, 3.0)
    check_stream(mgr2, sink2, ticks2)
    assert sink2.sent[-1][1][CH_HEAD_PITCH] == pytest.approx(-0.6, abs=1e-6)
    assert mgr2.get_commanded_pose()["head_pitch_rad"] == pytest.approx(-0.6, abs=1e-6)


def test_the_head_never_turns_more_than_65_degrees_from_the_body() -> None:
    """A look 86 degrees to the left with the body held at 0: the head stops
    at the IK's own 65 degrees from the body. RED on 0.8.24: 86."""
    mgr, sink = rig(Look(yaw=1.5))
    _t, ticks = drive(mgr, sink, 4.0)
    rel = [abs(p[CH_HEAD_YAW] - p[CH_BODY_YAW]) for _k, p in sink.sent]
    assert max(rel) <= REL + 1e-9
    assert max(rel) == pytest.approx(REL, abs=1e-3)
    check_stream(mgr, sink, ticks)


SOURCES = {
    "attention": lambda m, look: {0.5: lambda: setattr(look, "yaw", 0.9),
                                  2.0: lambda: setattr(look, "pitch", -0.5)},
    "body_follow": lambda m, look: {0.5: lambda: (setattr(look, "yaw", 1.2),
                                                  setattr(look, "body_yaw", 1.2))},
    "look": lambda m, look: {0.5: lambda: m.queue_look("left", 1.0),
                             2.5: lambda: m.queue_look("up", 1.0)},
    "nod": lambda m, look: {0.5: m.nod_acknowledge},
    "mood_arrival": lambda m, look: {0.5: lambda: m.set_mood("happy", 0.9)},
    "sleep_and_wake": lambda m, look: {0.5: lambda: m.set_resting(1.0, True, "doze", "test"),
                                       4.0: lambda: m.set_resting(0.0, False, "wake", "test")},
    "park": lambda m, look: {0.5: lambda: m.queue_park(1.0)},
    **{f"emotion_{name}": (lambda n: lambda m, look: {0.5: lambda: m.queue_emotion(n, 1.0)})(name)
       for name in EMOTION_SPECS},
}


@pytest.mark.parametrize("source", sorted(SOURCES))
def test_the_limiter_sits_after_every_voice(source: str) -> None:
    """Each source the body has -- the gaze, body-follow, the looks, the nod,
    every emotion (the surprised kick and the confused shake among them), the
    mood's arrival, the doze and the wake, the park -- under a raised look:
    every `set_target` is exactly the limiter's output of the tick it was
    built on, the limiter ran on every tick, and the stream keeps every
    bound. RED on 0.8.24: there is no limiter."""
    look = Look(yaw=0.3, pitch=-0.35)
    mgr, sink = rig(look)
    calls = {"n": 0}
    real = mgr._limiter.apply

    def counted(*args, **kwargs):
        calls["n"] += 1
        return real(*args, **kwargs)

    mgr._limiter.apply = counted
    _t, ticks = drive(mgr, sink, 8.0, at=SOURCES[source](mgr, look))
    assert calls["n"] == len(ticks)
    by_tick = {i: k["sent"] for i, k in enumerate(ticks)}
    for tick, p in sink.sent:
        for i in range(9):
            if i == 8:      # the right antenna: offline, the held value goes out
                continue
            assert p[i] == pytest.approx(by_tick[tick][i], abs=1e-9), (source, tick, i)
    check_stream(mgr, sink, ticks)


class RandomVoice:
    """Random pulls far past every limit, random weights and impulses, and now
    and then a position written past the springs."""

    name = "RandomVoice"

    def __init__(self, seed: int, channels) -> None:
        self.rnd = random.Random(seed)
        self.channels = channels
        self.targets = [0.0] * 9
        self.weights = [0.0] * 9

    def is_alive(self, t: float) -> bool:
        return True

    def contribute(self, t, dt, bus, my_factor) -> None:
        r = self.rnd
        if r.random() < 0.05:
            for i in range(9):
                span = 2.0 * max(abs(self.channels[i].soft_lo), self.channels[i].soft_hi)
                self.targets[i] = r.uniform(-span, span)
                self.weights[i] = r.choice([0.0, 0.5, 2.0, 9.0])
        for i in range(9):
            if self.weights[i] > 0.0:
                bus.pull(i, self.targets[i], self.weights[i])
        if r.random() < 0.02:
            bus.impulse(r.randrange(9), r.uniform(-5.0, 5.0))
        if r.random() < 0.01:
            i = r.randrange(9)
            self.channels[i].p = r.uniform(-3.0, 3.0)


@pytest.mark.parametrize("seed", range(12))
def test_a_sweep_of_random_voice_output_never_breaks_a_bound(seed: int) -> None:
    """The property: whatever the voices do, the stream sent keeps position,
    relative yaw, workspace, speed, and acceleration (except on the rare tick
    the workspace guard holds a turn back, where reachability wins and the
    deceleration may be sharper; those ticks are counted and few)."""
    mgr, sink = rig(Look(yaw=0.4, pitch=-0.3))
    voice = RandomVoice(seed, mgr.channels)
    mgr.voices.append(voice)
    mgr._always_on = tuple(mgr._always_on) + (voice,)
    _t, ticks = drive(mgr, sink, 15.0)
    check_stream(mgr, sink, ticks)
    assert sum(1 for k in ticks if k["guarded"]) <= len(ticks) // 20


# ---------------------------------------------------------------------------
# The workspace
# ---------------------------------------------------------------------------


def test_the_table_is_the_measurement_it_says() -> None:
    """Its source is named, its lowest row solves everything (so lowering the
    head always finds a pose), and rising never gains room."""
    assert len(ws.KINEMATICS_DATA_SHA256) == 64
    assert "1.0.3" in ws.SDK_IK
    for table in (ws.CHIN_UP_DEG, ws.CHIN_DOWN_DEG):
        assert len(table) == len(ws.YAW_BUCKETS)
        for bucket in table:
            assert len(bucket) == len(ws.TZ_ROWS)
            assert all(c == 45 for c in bucket[0])
            for j in range(len(ws.ROLL_COLS)):
                col = [row[j] for row in bucket]
                assert col == sorted(col, reverse=True)
    # spot readings of the measurement
    assert ws.reachable(0.0, 0.0, 0.0, 0.0)
    assert not ws.reachable(0.030, 0.0, 0.0, 0.0)
    assert ws.max_tz(0.0, -math.radians(30.0), 0.0) < 0.010


def test_a_happy_reply_looking_up_at_a_person_to_the_side_stays_reachable() -> None:
    """Happy's chin-up and tz bounce while the head looks 25 degrees up at a
    person 40 degrees to the side: every pose sent is one the table solves,
    the head lowered where the IK needs it. RED on 0.8.24: the raised,
    turned head goes out unsolvable."""
    look = Look(yaw=0.7, pitch=-0.44)
    mgr, sink = rig(look)
    _t, ticks = drive(mgr, sink, 12.0, at={2.0: lambda: mgr.queue_emotion("happy", 1.0)})
    check_stream(mgr, sink, ticks)
    assert any(k["chan"][CH_HEAD_TZ] > k["sent"][CH_HEAD_TZ] + 1e-4 for k in ticks), (
        "the scenario never needed the head lowered; it proves nothing")


def test_the_start_pose_is_inside_every_bound_and_the_limiter_starts_there() -> None:
    """The start assert's goto (every channel 0, the head level as SENT) is
    inside every bound and solves; the limiter starts from it, so the first
    sends ramp to the rest's +5 degrees instead of stepping."""
    mgr, sink = rig()
    start = list(mgr._limiter.out)
    assert start[CH_HEAD_PITCH] == pytest.approx(-HEAD_PITCH_OFFSET_RAD)
    assert all(v == 0.0 for i, v in enumerate(start) if i != CH_HEAD_PITCH)
    assert mgr._limiter.reachable(start)
    _t, ticks = drive(mgr, sink, 1.0)
    check_stream(mgr, sink, ticks)
    assert sink.sent[-1][1][CH_HEAD_PITCH] == pytest.approx(0.0, abs=1e-6)


# ---------------------------------------------------------------------------
# A frozen head, made visible
# ---------------------------------------------------------------------------


class FreezingSink(Sink):
    """Acknowledges every send; the MEASURED pose is the last one it let
    through, and while `frozen` it lets none through."""

    def __init__(self) -> None:
        super().__init__()
        self.frozen = False
        self.measured = None

    def set_target(self, head=None, antennas=None, body_yaw=None) -> None:
        super().set_target(head, antennas, body_yaw)
        if not self.frozen or self.measured is None:
            self.measured = head

    def get_current_head_pose(self):
        return self.measured


def _follow_warnings(caplog) -> int:
    return sum(1 for r in caplog.records
               if r.levelno == logging.WARNING and r.getMessage().startswith("head follow"))


def test_a_frozen_head_behind_acknowledged_sends_warns_once_per_episode(caplog) -> None:
    """The head stops following (the daemon refused the pose) while every
    send is acknowledged: ONE WARNING for the episode however long it lasts,
    one more for a second episode after the head followed again, none while
    it follows, and the count on `/status`. RED on 0.8.24: nothing at all."""
    caplog.set_level(logging.INFO)
    look = Look(yaw=0.0)
    sink = FreezingSink()
    mgr, _ = rig(look, sink)
    t, _ = drive(mgr, sink, 3.0)
    assert _follow_warnings(caplog) == 0                       # following: quiet
    sink.frozen = True
    look.yaw = 0.8
    t, _ = drive(mgr, sink, 6.0, t0=t)
    assert _follow_warnings(caplog) == 1
    assert mgr.head_follow_detail()["active"] is True
    sink.frozen = False
    look.yaw = 0.0
    t, _ = drive(mgr, sink, 3.0, t0=t)
    assert mgr.head_follow_detail()["active"] is False
    sink.frozen = True
    look.yaw = -0.8
    t, _ = drive(mgr, sink, 6.0, t0=t)
    assert _follow_warnings(caplog) == 2
    detail = mgr.head_follow_detail()
    assert detail["episodes"] == 2 and detail["available"] is True


def test_a_following_head_never_warns(caplog) -> None:
    """A head that follows through a happy reply, a look and a doze and wake
    raises nothing: the bound is not tripped by ordinary motion."""
    caplog.set_level(logging.INFO)
    sink = FreezingSink()
    look = Look(yaw=0.5, pitch=-0.2)
    mgr, _ = rig(look, sink)
    drive(mgr, sink, 12.0, at={1.0: lambda: mgr.queue_emotion("happy", 1.0),
                               5.0: lambda: mgr.queue_look("right", 1.0),
                               7.0: lambda: mgr.set_resting(1.0, True, "doze", "t"),
                               10.0: lambda: mgr.set_resting(0.0, False, "wake", "t")})
    assert _follow_warnings(caplog) == 0
    assert mgr.head_follow_detail()["episodes"] == 0


def test_a_bound_that_binds_is_logged_once_per_episode(caplog) -> None:
    """The relative-yaw bound held for seconds is one episode, not one line
    per tick, and `/status` counts the episode and its ticks. Brief 642
    ranked the head's line: it opens at INFO, and with the body held still
    it is one WARNING once the head has stayed on the bound past body-
    follow's hold."""
    from body.motion.bodyfollow import HOLD_S

    caplog.set_level(logging.INFO)
    mgr, sink = rig(Look(yaw=1.5))
    # the head reaches the bound about a second in (61.25 deg/s to 65 deg)
    drive(mgr, sink, HOLD_S + 2.0)
    lines = [r for r in caplog.records if "send limiter: the relative_yaw" in r.getMessage()]
    assert [r.levelno for r in lines] == [logging.INFO, logging.WARNING]
    detail = mgr.send_limiter_detail()["relative_yaw"]
    assert detail["episodes"] == 1 and detail["ticks"] > 47
    assert detail["warnings"] == 1


def test_the_limiter_alone_passes_ordinary_motion_through_unchanged() -> None:
    """With nothing binding, what is sent is the integrator's output to the
    float (a happy reply, a look, the gaze): the limiter is a bound, not a
    second smoother."""
    look = Look(yaw=0.3, pitch=-0.1)
    mgr, sink = rig(look)
    rest = [ch.p for ch in mgr.channels]
    mgr._limiter.reset(rest)
    _t, ticks = drive(mgr, sink, 6.0, at={1.0: lambda: mgr.queue_look("left", 1.0)})
    detail = mgr.send_limiter_detail()
    assert all(detail[kind]["episodes"] == 0 for kind in lim.KINDS), detail
    for k in ticks:
        for i in range(9):
            assert k["sent"][i] == pytest.approx(k["chan"][i], abs=1e-9), (k["t"], i)
