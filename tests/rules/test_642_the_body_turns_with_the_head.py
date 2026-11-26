"""Brief 642: the body turns with the head to follow someone walking past.

HIS WORDS (decision 242): "I would like the body to start turning sooner so I
can follow a person walking past."

THE FAULT, read from the body's journal after the first wake that followed
637's restart (20 relative-yaw episodes in its first eight minutes). Two body rules:
SPILL, a fraction of the head's yaw DEMAND past 40 degrees, and FOLLOW, the
5 s consensus, sticky, arbitrated "larger magnitude wins, sign kept". Spill
reads the demand from the body's ZERO, the 65 degree bound is on the head
against where the body IS. After the consensus has turned the body to one
side (-46.3 deg), a target on the other side (+48.75, demand +46.3) is 92.6
degrees off the body but 46.3 off zero, so spill asks for +2.4 deg, and the
sticky -46.3 out-ranks it: the head runs to the bound (+19.6, head-body
65.9) and sits there until the consensus re-fires 5 s later. 19 of the 20
episodes had the follow target on the far side of the head's new aim.

THE FIX (`bodyfollow.BodyFollow.pursue`). While a target is live the body
turns with the head: once the head's demand is `TURN_START_DEG` (25) off the
body's SENT yaw the body is aimed at where the head is going (its demand plus
the target's own angular speed times `LEAD_S`) and keeps turning until that is
back inside the dead zone. A pressure through the body channel's own spring:
it grows with the angle and the speed, and there is no counter, timer or cap.
Spill and the arbitration are gone; the 5 s consensus stays for what the
pursuit leaves alone (a still target 5 to 25 deg off).

THE RIG is 639's (`Loop`): the real `MovementManager` with 629c's send
limiter, `PoseReporter`, the brain's telemetry, perception's `PoseReader`,
`PersonsStage` and `GazeStage`, and the body's `GazeConsumer`; a daemon that
moves the head only to a pose the IK solves; a camera that draws the face
where it is seen from the MEASURED head. The only additions here are the
body-follow clock (the rig's monotonic one, not the process's) and, on the
fixed code, the body's sent yaw bound to the pursuit as the shell binds it.

Each test was run red on origin/main 84f4ea44 (body 0.8.27).
"""

from __future__ import annotations

import logging
import math

import pytest
from body.motion import limiter as body_limiter
from body.motion import workspace as ws
from body.motion.channels import (
    CH_BODY_YAW,
    CH_HEAD_YAW,
    build_default_channels,
)
from body.motion.gaze import TARGET_GAIN
from perception.pixel_scale import DECODED_W, focal_px

from tests.body.test_shell_motion_wiring import Sink, shell
from tests.rules.test_639_gaze_works_from_where_the_head_is import TICK_S, Loop

#: The rig's camera sees a face only inside 100 px of the frame's edge
#: (`Loop._camera`): that is the field the aim error must stay inside.
FIELD_DEG = math.degrees(math.atan((DECODED_W / 2.0 - 100.0) / focal_px(DECODED_W)))
BOUND_DEG = math.degrees(ws.MAX_RELATIVE_YAW_RAD)
HEAD_LIMIT_DEG = math.degrees(build_default_channels()[CH_HEAD_YAW].soft_hi)


class Rig(Loop):
    """639's loop, with body-follow on the rig's clock and the body bound."""

    def __init__(self) -> None:
        super().__init__()
        self.consumer.body_follow._now = lambda: self.mono
        bind = getattr(self.consumer, "bind_body_yaw", None)
        if bind is not None:  # the fixed code; the pre-fix code has no such source
            bind(self.mgr.get_commanded_body_yaw)
        #: Every tick: (t, face yaw, head sent, body sent, aim error), degrees.
        self.rows: list[tuple[float, float, float, float, float]] = []

    def step(self) -> None:
        super().step()
        head = math.degrees(self.mgr._sent[CH_HEAD_YAW])
        body = math.degrees(self.mgr._sent[CH_BODY_YAW])
        face = self.face[0] if self.face is not None else float("nan")
        self.rows.append((self.t, face, head, body,
                          abs(self.daemon.head_deg()[0] - face)))

    def move(self, to: float, rate_deg_s: float) -> None:
        """The person walks to `to` (deg) at a constant angular speed."""
        y = self.face[0]
        step = rate_deg_s * TICK_S
        while abs(y - to) > 1e-9:
            y = min(to, y + step) if to > y else max(to, y - step)
            self.face = (y, 0.0)
            self.step()

    def stand(self, seconds: float) -> None:
        self.run(seconds)

    def since(self, t0: float) -> list[tuple[float, float, float, float, float]]:
        return [r for r in self.rows if r[0] >= t0]

    @property
    def head(self) -> float:
        return math.degrees(self.mgr._sent[CH_HEAD_YAW])

    @property
    def body(self) -> float:
        return math.degrees(self.mgr._sent[CH_BODY_YAW])

    def refused(self) -> dict[str, int]:
        detail = self.mgr._limiter.detail()
        return {k: detail[k]["ticks"] for k in ("position", "relative_yaw", "workspace")}


def facing(at: float) -> Rig:
    """Tracking someone straight ahead, then they step to `at` and stand."""
    rig = Rig()
    rig.face = (0.0, 0.0)
    rig.run(2.0)
    assert rig.targets, "the rig never tracked"
    return rig


# ---------------------------------------------------------------------------
# 1. A walk past at 2 m: 150 degrees of arc at 40 degrees a second
# ---------------------------------------------------------------------------


def test_a_walk_past_is_followed_without_the_head_reaching_the_bound() -> None:
    """He stands 75 deg to one side long enough for the body to square up to
    him, then walks past to 75 deg on the other side at 40 deg/s (1.4 m/s at
    2 m). The head-to-body angle never reaches 65 deg, the face never leaves
    the camera's field and targets never stop. RED on 0.8.27: the sticky
    follow target holds the body at -68 deg, the head pins at the bound at
    -2.8 deg and he walks out of view (aim error 78 deg)."""
    rig = facing(0.0)
    rig.move(-75.0, 15.0)
    rig.stand(6.0)
    t0 = rig.t
    rig.move(75.0, 40.0)
    rig.stand(1.0)
    walk = rig.since(t0)
    worst_rel = max(abs(h - b) for _, _, h, b, _ in walk)
    worst_aim = max(e for *_, e in walk)
    assert worst_rel < BOUND_DEG - 5.0, (
        f"the head came within {BOUND_DEG - worst_rel:.1f} deg of the bound "
        f"(head-body {worst_rel:.1f}); body at the end {rig.body:.1f}")
    assert rig.refused()["relative_yaw"] == 0
    assert worst_aim < FIELD_DEG, f"he left the field: aim error {worst_aim:.1f} deg"
    stamps = [t for t, *_ in rig.targets_since(t0)]
    assert max(b - a for a, b in zip(stamps, stamps[1:], strict=False)) < 0.5, (
        "the track dropped")


def test_the_body_turns_at_his_speed_and_does_not_trail_a_steady_walk() -> None:
    """He stands 60 deg to one side, then walks across at a steady 40 deg/s:
    once the body has started it turns at his speed (the target's angular
    speed fed forward) behind the head, and does not fall further behind as
    he walks. RED on 0.8.27: the body does not turn with him at all (the
    sticky consensus target holds it where he stood)."""
    rig = facing(0.0)
    rig.move(-60.0, 15.0)
    rig.stand(3.0)
    t0 = rig.t
    rig.move(60.0, 40.0)
    mid = [r for r in rig.since(t0) if t0 + 1.5 <= r[0] <= t0 + 2.9]
    speed = (mid[-1][3] - mid[0][3]) / (mid[-1][0] - mid[0][0])
    assert speed == pytest.approx(40.0 * TARGET_GAIN, rel=0.2), speed
    lag = [h - b for _, _, h, b, _ in mid]
    assert min(lag) > 0.0, "the body overtook the head"
    assert lag[-1] <= lag[0] + 1.0, f"the body fell behind: {lag[0]:.1f} -> {lag[-1]:.1f}"
    # Fed forward, the body trails by its stopping distance (v / omega) and
    # the head's own lag; without it, by the spring's whole lag (2 v / omega,
    # 30.7 deg here). Three quarters of that is the line between the two.
    from body.motion.bodyfollow import LEAD_S

    spring_lag = 40.0 * TARGET_GAIN * 2.0 * LEAD_S
    assert lag[-1] < 0.75 * spring_lag, f"the body trails a steady walk by {lag[-1]:.1f} deg"


# ---------------------------------------------------------------------------
# 2. A glance stays a glance
# ---------------------------------------------------------------------------


def test_a_15_degree_glance_moves_no_body_and_30_degrees_turns_it_at_once() -> None:
    """Under `TURN_START_DEG` the head looks and the body stays still; past it
    the body turns without waiting. RED on 0.8.27 on the second half: at 30
    deg nothing turns the body for 5 s (spill starts at 40 deg of demand)."""
    rig = facing(0.0)
    t0 = rig.t
    rig.move(15.0, 60.0)
    rig.stand(1.5)
    rig.move(0.0, 60.0)
    rig.stand(1.0)
    assert max(abs(b) for _, _, _, b, _ in rig.since(t0)) < 0.5, "a glance moved the body"
    t1 = rig.t
    rig.move(30.0, 40.0)
    rig.stand(2.0)
    assert rig.body > 20.0, f"the body had not turned 2 s after a 30 deg look: {rig.body:.1f}"
    assert all(abs(h - b) < BOUND_DEG - 20.0 for _, _, h, b, _ in rig.since(t1))


# ---------------------------------------------------------------------------
# 3. A still target off to one side is faced without a wait
# ---------------------------------------------------------------------------


def test_a_still_target_at_50_degrees_is_faced_without_a_wait() -> None:
    """He steps to 50 deg and stands. Within 2.5 s the body faces him and
    the head is back on the body (the springs' rest weights hold both a
    few percent short of the demand, as they always have). RED on 0.8.27:
    the body is at spill's 2 deg until the 5 s consensus fires."""
    rig = facing(0.0)
    rig.move(50.0, 40.0)
    t0 = rig.t
    rig.stand(2.5)
    demand = 50.0 * TARGET_GAIN
    assert rig.body == pytest.approx(demand, rel=0.1), rig.body
    assert abs(rig.head - rig.body) < 3.0
    assert max(abs(h - b) for _, _, h, b, _ in rig.since(t0 - 1.25)) < BOUND_DEG - 20.0


# ---------------------------------------------------------------------------
# 4. When he stops, the body settles on him without overshoot
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("rate", [20.0, 40.0])
def test_when_the_target_stops_the_body_settles_without_overshoot(rate: float) -> None:
    """He walks from ahead to 60 deg and stops. The body never passes where
    the head is aimed at him, and it settles with the head re-centred. RED
    on 0.8.27: 3 s after he stops the head is still ~49 deg off the body."""
    rig = facing(0.0)
    rig.move(60.0, rate)
    t0 = rig.t
    rig.stand(3.0)
    demand = 60.0 * TARGET_GAIN
    body = [b for _, _, _, b, _ in rig.since(t0 - 2.0)]
    assert max(body) < demand, "the body passed where the head is aimed at him"
    back = max(body) - body[-1]
    assert back < 0.5, f"the body overshot and came back {back:.1f} deg"
    assert abs(rig.head - rig.body) < 2.0, (rig.head, rig.body)
    assert rig.body == pytest.approx(demand, rel=0.1)


# ---------------------------------------------------------------------------
# 5. Past the body's range: both at their bounds, nothing refused
# ---------------------------------------------------------------------------


def test_a_sweep_past_the_bodys_range_ends_at_both_bounds_with_no_refusal() -> None:
    """He walks from ahead to 130 deg and stands: past where the body turns
    and past where the head turns, still inside what the camera sees from
    there. The body ends at its range (body-follow's 90 deg clamp, inside the
    channel's 91.7, its spring's rest weight a little short of it), the head
    at its own bound (91.7 deg), and the limiter never refused a pose. RED
    on 0.8.27: the body stops at 60 deg, spill's half of the demand."""
    from body.motion.bodyfollow import MAX_DEG

    rig = facing(0.0)
    rig.move(130.0, 40.0)
    rig.stand(3.0)
    assert MAX_DEG - 2.5 < rig.body <= MAX_DEG, rig.body
    assert rig.head == pytest.approx(HEAD_LIMIT_DEG, abs=0.5)
    assert rig.refused() == {"position": 0, "relative_yaw": 0, "workspace": 0}
    assert rig.since(rig.t - 0.2)[-1][4] < FIELD_DEG, "he is out of view"


# ---------------------------------------------------------------------------
# 6. The limiter's relative-yaw line: INFO while the body turns, WARNING when not
# ---------------------------------------------------------------------------


def _limiter() -> body_limiter.SendLimiter:
    lim = body_limiter.SendLimiter(build_default_channels(), pitch_offset_rad=0.0)
    lim.reset([0.0] * len(lim.lo))
    return lim


def _drive(lim, *, head: float, body_rate: float, seconds: float, t: float) -> float:
    """Ask the head for `head` rad while the body is asked to turn at
    `body_rate` rad/s from where it was sent; returns the time reached."""
    end = t + seconds
    while t < end - 1e-9:
        t += TICK_S
        desired = list(lim.out)
        desired[CH_HEAD_YAW] = head
        desired[CH_BODY_YAW] = lim.out[CH_BODY_YAW] + body_rate * TICK_S
        lim.apply(desired, TICK_S, t)
    return t


def _rel_lines(caplog) -> list[tuple[int, str]]:
    return [(r.levelno, r.getMessage()) for r in caplog.records
            if r.name == body_limiter.log.name and "relative_yaw" in r.getMessage()]


def test_the_relative_yaw_line_is_info_while_the_body_turns_toward_the_head(caplog) -> None:
    """The head on the bound while the body is turning after it is the bound
    doing its job: INFO. RED on 0.8.27: a WARNING at the first tick."""
    from body.motion.bodyfollow import HOLD_S

    caplog.set_level(logging.INFO, logger=body_limiter.log.name)
    lim = _limiter()
    lim.out[CH_HEAD_YAW] = ws.MAX_RELATIVE_YAW_RAD - 0.01
    _drive(lim, head=1.5, body_rate=0.3, seconds=HOLD_S + 1.0, t=0.0)
    lines = _rel_lines(caplog)
    assert lines, "the bound never bound"
    assert all(level == logging.INFO for level, _ in lines), lines


def test_the_relative_yaw_line_warns_when_the_head_stays_on_the_bound_past_the_hold(
        caplog) -> None:
    """The head on the bound for longer than body-follow's hold with no body
    turn following: one WARNING, and only then. RED on 0.8.27: the WARNING is
    at the first tick, not after the hold."""
    from body.motion.bodyfollow import HOLD_S

    caplog.set_level(logging.INFO, logger=body_limiter.log.name)
    lim = _limiter()
    lim.out[CH_HEAD_YAW] = ws.MAX_RELATIVE_YAW_RAD - 0.01
    t = _drive(lim, head=1.5, body_rate=0.0, seconds=HOLD_S - 0.5, t=0.0)
    assert [lvl for lvl, _ in _rel_lines(caplog) if lvl >= logging.WARNING] == []
    _drive(lim, head=1.5, body_rate=0.0, seconds=1.0, t=t)
    warnings = [m for lvl, m in _rel_lines(caplog) if lvl >= logging.WARNING]
    assert len(warnings) == 1, _rel_lines(caplog)


# ---------------------------------------------------------------------------
# 7. The wiring: the shell binds the body's sent yaw, so this is live
# ---------------------------------------------------------------------------


def test_the_shell_binds_the_bodys_sent_yaw_to_the_pursuit() -> None:
    """Decision 220: live by default. The pursuit reads where the body WAS
    SENT, which only the manager knows. RED on 0.8.27: no such source."""
    app = shell(sink=Sink())
    assert app.gaze is not None and app.motion is not None
    source = app.gaze.body_follow.body_yaw_source
    assert source == app.motion.get_commanded_body_yaw
    assert source.__self__ is app.motion
    assert app.gaze.snapshot()["body_follow"]["body_bound"] is True


def test_the_lead_is_half_the_body_springs_lag_from_its_own_constants() -> None:
    """`LEAD_S` is 1 / omega of the body channel under the gaze's pull, read
    from the channel and the voice, so a retune of either cannot leave the
    pursuit feeding forward a lag the spring no longer has."""
    from body.motion.bodyfollow import BODY_PULL_WEIGHT, LEAD_S
    from body.motion.voices import AttentionVoice

    ch = build_default_channels()[CH_BODY_YAW]
    assert BODY_PULL_WEIGHT == AttentionVoice.BASE_WEIGHT
    omega = math.sqrt(ch.stiffness_base * (AttentionVoice.BASE_WEIGHT + ch.rest_weight)
                      / ch.mass_base)
    assert pytest.approx(1.0 / omega) == LEAD_S
