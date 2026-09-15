"""Task 39 Part E: the double tap, its values, and the traps around them.

Ryan's decision, 2026-09-15 05:57Z: "I would like the robot's 'double tap'
action to persist, but the mute action can trigger the console's mute it does
not need a separate mute mechanism."

The two faults this file exists to make impossible:

  **0.9** is `DoubleBumpDetector.__init__`'s own default for `max_gap_s`
  (`RRRobot/robot/src/rrrobot/touch.py:185-186`) and is the value MEASURED
  WRONG on 2026-07-11 -- "natural bump-bump cadence measured ~1.0-1.1 s; 0.9
  expired real pairs" (`config.py:572`). The deployed app never meets it
  because `TouchSensor` passes the config's 1.4 (`touch.py:247-251`). A lift
  that took the defaults would give a gesture that works sometimes, which does
  not read as a wrong constant -- it reads as a flaky touch sensor.

  **The 10 s warm-up** (`TOUCH_WARMUP_S`, `config.py:558`) exists because
  "motor enable, neutral goto, load spikes" all read as touch. Whoever owns the
  gesture owns the suppression, or the robot mutes itself on every start.
"""

from __future__ import annotations

import inspect

import pytest
from brain.body.gesture import (
    BUMP_COOLDOWN_S,
    BUMP_MAX_GAP_S,
    BUMP_MIN_GAP_S,
    MAX_GAP_FLOOR_S,
    SUPPRESSED_WARMUP,
    TOUCH_WARMUP_S,
    DoubleTap,
    GestureRecogniser,
    Tap,
    Thresholds,
)

#: Ten seconds of body uptime: past the warm-up, so a case that is not about
#: the warm-up is not silently about it.
WARM = -100.0


# =========================================================================
# 1. the values, written out
# =========================================================================


def test_the_four_values_are_the_configs_and_not_the_constructors():
    """`config.py:571-573` and `:558`, verified against the read-only checkout
    on 2026-09-15."""
    assert BUMP_MIN_GAP_S == 0.15
    assert BUMP_MAX_GAP_S == 1.4, "the config's, not DoubleBumpDetector's 0.9"
    assert BUMP_COOLDOWN_S == 2.0
    assert TOUCH_WARMUP_S == 10.0
    th = Thresholds()
    assert (th.min_gap_s, th.max_gap_s, th.cooldown_s, th.warmup_s) == (
        0.15, 1.4, 2.0, 10.0)


# =========================================================================
# 2. 0.9 is unreachable, twice over
# =========================================================================


def test_the_detector_has_no_gap_argument_to_pass_zero_nine_to():
    """TRAP 1. There is no `max_gap_s=` on the detector at all."""
    params = inspect.signature(DoubleTap.__init__).parameters
    assert [p for p in params if "gap" in p] == []
    assert [p for p in params if "cooldown" in p or "warmup" in p] == []
    assert set(params) == {"self", "thresholds"}


def test_the_thresholds_refuse_the_value_measured_wrong():
    """TRAP 2, AND THE SEEN-TO-FAIL. `Thresholds(max_gap_s=0.9)` raises, and
    the message carries the 2026-07-11 measurement."""
    with pytest.raises(ValueError) as exc:
        Thresholds(max_gap_s=0.9)
    message = str(exc.value)
    assert "0.9" in message and "1.0-1.1" in message and "2026-07-11" in message
    # The floor sits between the measured cadence and the shipped value, so it
    # admits what works and refuses what was measured not to.
    assert 1.1 < MAX_GAP_FLOOR_S < BUMP_MAX_GAP_S
    Thresholds(max_gap_s=MAX_GAP_FLOOR_S)  # the edge is admitted
    with pytest.raises(ValueError):
        Thresholds(max_gap_s=MAX_GAP_FLOOR_S - 0.001)


def test_seen_to_fail_a_detector_built_on_zero_nine_expires_real_pairs():
    """THE FAULT ITSELF, RUN AGAINST THE MEASUREMENT. At the measured cadence
    of 1.0 to 1.1 s, a 0.9 s max gap fires on NONE of the pairs -- which is the
    intermittently dead gesture, demonstrated rather than asserted."""
    class _Unchecked:
        """The original's shape: four floats, no floor. Not importable from
        `gesture.py`, which is the point -- this is what the guard prevents."""

        min_gap_s, max_gap_s, cooldown_s, warmup_s = 0.15, 0.9, 2.0, 10.0

    bad = DoubleTap.__new__(DoubleTap)
    bad.thresholds = _Unchecked()
    bad._first_t = None
    bad._last_fire_t = None
    bad.detected = bad.fired = bad.cooldown_spikes = 0
    bad.suppressed = {SUPPRESSED_WARMUP: 0}

    good = DoubleTap()
    for cadence in (1.0, 1.05, 1.1):
        bad._first_t = bad._last_fire_t = None
        good.reset()
        good._last_fire_t = None
        assert bad.update(True, 0.0, armed_at=WARM).detected is False
        assert bad.update(True, cadence, armed_at=WARM).fired is False, (
            f"0.9 expired the pair at {cadence} s -- the measurement, reproduced")
        assert good.update(True, 0.0, armed_at=WARM).detected is False
        assert good.update(True, cadence, armed_at=WARM).fired is True


# =========================================================================
# 3. the state machine, statement for statement
# =========================================================================


def test_two_spikes_inside_the_window_fire():
    d = DoubleTap()
    assert d.update(True, 0.0, armed_at=WARM).detected is False
    tap = d.update(True, 0.5, armed_at=WARM)
    assert tap.detected and tap.fired and tap.gap_s == pytest.approx(0.5)


def test_a_second_spike_inside_the_min_gap_is_one_knocks_ringing():
    """`touch.py:204-205`: "same knock still ringing -- keep waiting", and the
    pending first is NOT cleared, or a bouncing sensor could never complete a
    pair."""
    d = DoubleTap()
    d.update(True, 0.0, armed_at=WARM)
    assert d.update(True, 0.05, armed_at=WARM).detected is False
    assert d.update(True, 0.4, armed_at=WARM).fired is True, (
        "the first knock is still pending, so the real second one completes it")


def test_a_lone_first_spike_expires_after_the_max_gap():
    d = DoubleTap()
    d.update(True, 0.0, armed_at=WARM)
    assert d.update(True, 2.0, armed_at=WARM).detected is False, (
        "too far apart: two unrelated knocks, and this becomes the new first")
    assert d.update(True, 2.5, armed_at=WARM).fired is True


def test_a_non_spike_sample_expires_the_pending_first():
    """`touch.py:194-197`. The body sends both edges (contract 3.6), so the
    release is the non-spike sample and the detector needs no timer."""
    d = DoubleTap()
    d.update(True, 0.0, armed_at=WARM)
    d.update(False, 2.0, armed_at=WARM)
    assert d.update(True, 2.2, armed_at=WARM).detected is False, "the first was dropped"


def test_the_cooldown_debounces_the_mute_toggle():
    """The 2.0 s whose own comment in the source is "debounce the mute toggle"
    -- the proof this gesture was always the mute."""
    d = DoubleTap()
    d.update(True, 0.0, armed_at=WARM)
    assert d.update(True, 0.5, armed_at=WARM).fired is True
    d.update(True, 1.0, armed_at=WARM)
    d.update(True, 1.5, armed_at=WARM)
    assert d.fired == 1, "the whole pair inside the cooldown is swallowed"
    assert d.cooldown_spikes == 2
    d.update(True, 3.0, armed_at=WARM)
    assert d.update(True, 3.5, armed_at=WARM).fired is True


# =========================================================================
# 4. the warm-up: detected, logged, suppressed
# =========================================================================


def test_a_double_tap_inside_the_warm_up_is_detected_and_suppressed():
    """It is not ignored and it is not fired: motor enable, the neutral goto
    and start-up load spikes all read as touch, so the robot would mute itself
    on every start."""
    d = DoubleTap()
    d.update(True, 1.0, armed_at=0.0)
    tap = d.update(True, 1.5, armed_at=0.0)
    assert tap.detected is True
    assert tap.fired is False
    assert tap.reason == SUPPRESSED_WARMUP
    assert d.suppressed[SUPPRESSED_WARMUP] == 1 and d.fired == 0


def test_a_suppressed_tap_does_not_start_the_cooldown():
    """Or the real tap two seconds later would be eaten by a fire that never
    happened."""
    d = DoubleTap()
    d.update(True, 1.0, armed_at=0.0)
    assert d.update(True, 1.5, armed_at=0.0).fired is False
    d.update(True, 10.5, armed_at=0.0)
    assert d.update(True, 11.0, armed_at=0.0).fired is True, "past the warm-up"


def test_an_unknown_body_start_suppresses_rather_than_fires():
    """The failure this guards is the robot muting itself at boot, so an
    unknown start is treated as inside the warm-up."""
    d = DoubleTap()
    d.update(True, 0.0, armed_at=None)
    tap = d.update(True, 0.5, armed_at=None)
    assert tap.detected is True and tap.fired is False
    assert tap.reason == SUPPRESSED_WARMUP


def test_the_result_has_no_truth_value():
    """`if detector.update(...)` must not compile into "a suppressed warm-up
    tap toggled the mute"."""
    with pytest.raises(TypeError, match="fired"):
        bool(Tap(detected=True, fired=False, reason=SUPPRESSED_WARMUP))


def test_seen_to_fail_a_bare_boolean_would_have_fired_on_the_warm_up():
    """THE FAULT, RUN. Read `detected` where `fired` was meant -- the shape a
    boolean return would have collapsed to -- and the warm-up tap toggles."""
    tap = Tap(detected=True, fired=False, reason=SUPPRESSED_WARMUP)
    assert tap.detected is True, "what a bare bool would have returned"
    assert tap.fired is False, "what the caller must read"


# =========================================================================
# 5. the recogniser: the body's clock, the head's sensor, one mute
# =========================================================================


class _Switch:
    def __init__(self) -> None:
        self.muted = False
        self.calls: list[tuple[str, str | None]] = []

    def toggle(self, *, source: str, session: str | None = None) -> dict:
        self.calls.append((source, session))
        self.muted = not self.muted
        return {"action": "mute" if self.muted else "unmute", "muted": self.muted}


def tap_twice(rec: GestureRecogniser, *, at: float, gap: float = 0.5,
              sensor: str = "head") -> Tap:
    rec.touch({"sensor": sensor, "touched": True}, session_id="reachy", now=at)
    return rec.touch({"sensor": sensor, "touched": True}, session_id="reachy",
                     now=at + gap)


def test_the_gesture_throws_the_consoles_switch_and_holds_no_state():
    rows: list[dict] = []
    switch = _Switch()
    rec = GestureRecogniser(switch, ledger=rows.append)
    rec.note_connect("reachy", now=0.0)
    rec.note_uptime("reachy", 3600.0, now=0.0)  # up an hour: past the warm-up
    assert tap_twice(rec, at=1.0).fired is True
    assert switch.calls == [("gesture", "reachy")]
    assert switch.muted is True
    assert not hasattr(rec, "muted"), "the recogniser holds no mute opinion"
    assert rows[-1]["event"] == "body.gesture"
    assert rows[-1]["fired"] is True and rows[-1]["muted"] is True
    assert rows[-1]["suppressed"] == ""


def test_a_suppressed_tap_still_writes_its_row():
    """A warm-up suppression leaves no other trace anywhere: without the row,
    "the gesture is dead" and "the warm-up ate it" are the same silence."""
    rows: list[dict] = []
    rec = GestureRecogniser(_Switch(), ledger=rows.append)
    rec.note_connect("reachy", now=0.0)
    rec.note_uptime("reachy", 1.0, now=0.0)  # the body booted a second ago
    tap = tap_twice(rec, at=1.0)
    assert tap.detected and not tap.fired
    assert rows[-1]["fired"] is False and rows[-1]["suppressed"] == "warmup"
    assert rows[-1]["muted"] is None


def test_the_warm_up_clock_is_the_bodys_not_the_brains():
    """A brain restart must not mute the gesture for ten seconds. The socket's
    connect time is only a BOUND, and the first `status.uptime_s` replaces it."""
    rec = GestureRecogniser(_Switch())
    rec.note_connect("reachy", now=1000.0)      # the socket opened just now
    rec.note_uptime("reachy", 7200.0, now=1000.0)  # the body has been up 2 h
    assert tap_twice(rec, at=1000.5).fired is True


def test_the_bound_only_moves_towards_the_bodys_true_start():
    """A later frame cannot re-arm the warm-up."""
    rec = GestureRecogniser(_Switch())
    rec.note_connect("reachy", now=1000.0)
    rec.note_uptime("reachy", 7200.0, now=1000.0)
    rec.note_uptime("reachy", 0.0, now=1005.0)  # a nonsense late frame
    assert tap_twice(rec, at=1005.5).fired is True


def test_only_the_head_carries_the_gesture():
    """Contract 3.6's four sensors. Pairing a head knock with an antenna knock
    would be two unrelated touches read as one gesture."""
    switch = _Switch()
    rec = GestureRecogniser(switch)
    rec.note_uptime("reachy", 3600.0, now=0.0)
    assert tap_twice(rec, at=1.0, sensor="antenna_left").detected is False
    assert switch.calls == []


def test_a_switch_that_refuses_is_counted_and_does_not_raise():
    """The instrument never stops the robot -- and "the gesture fired and the
    mute did not move" stays a different reading from "nobody tapped"."""
    class _Broken:
        def toggle(self, **_kw):
            raise RuntimeError("the store is wedged")

    rows: list[dict] = []
    rec = GestureRecogniser(_Broken(), ledger=rows.append)
    rec.note_uptime("reachy", 3600.0, now=0.0)
    assert tap_twice(rec, at=1.0).fired is True
    assert rec.errors == 1 and rec.toggles == 0
    assert rows[-1]["fired"] is True and rows[-1]["muted"] is None


def test_the_health_snapshot_tells_three_failures_apart():
    rec = GestureRecogniser(_Switch())
    rec.note_uptime("reachy", 1.0, now=0.0)
    tap_twice(rec, at=1.0)                      # suppressed by the warm-up
    rec.note_uptime("reachy", 3600.0, now=20.0)
    tap_twice(rec, at=20.0)                     # fires
    snap = rec.snapshot()
    assert snap == {"detected": 2, "fired": 1, "suppressed": {"warmup": 1},
                    "cooldown_spikes": 0, "toggles": 1, "errors": 0}


def test_the_head_pet_detector_is_not_here():
    """A negative result not to retry: it "lived here briefly -- removed
    2026-07-11, the pose-disturbance signal wasn't reliable enough"."""
    import brain.body.gesture as mod

    source = inspect.getsource(mod)
    assert "head-pet detector" in source, "the negative result is recorded"
    assert not [n for n in dir(mod) if "pet" in n.lower()]
