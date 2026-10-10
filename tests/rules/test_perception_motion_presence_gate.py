"""Task 111 E.9: the motion trigger's presence gate, with a grace window,
behind a knob that defaults OFF.

WHAT THIS EXISTS FOR, AND THE MEASUREMENT IT IS JUDGED BY.
`docs/results/106-sev-describe-cost-and-visibility.md` D.6.3 (and D.6.2, which
lives in `docs/tasks/106-sev-describe-cost-and-visibility.md`):

  After the room emptied at 2026-09-25T18:23:33.256Z: **1,286 describes over
  7.47 h, 1,264 of them finding nothing, 3,570 s -- 59.5 minutes of Tier A
  inference on an empty room.** It is the MOTION trigger (1,909 of the day's
  1,932 describes) firing above its 8.0 threshold with nobody there; the
  low-motion trigger has been presence-gated since task 47 and fired 23 times
  all day.

  Motion rows by occupancy: **occupied n=622 yield 20.4 % events, empty n=1,289
  yield 1.7 %** -- twelvefold -- and **`gate_motion` does not separate them**
  (occupied p50 13.53, empty p50 10.46; a threshold of 20.0 keeps 24.0 % of the
  occupied calls and still keeps 10.2 % of the empty ones). So a raised
  threshold is the wrong lever and presence is the right one.

  **21 of the 22 empty-room events fall between 18:26:26Z and 18:40:42Z**,
  inside seventeen minutes of the leave; exactly ONE is later, at
  **23:16:30.936Z**. That is why this is a gate WITH A GRACE WINDOW and not a
  bare gate: the grace keeps 21 of the 22 and still drops the seven hours, and
  the single 23:16:30.936Z event is the whole of what the gate is known to cost
  in 7.5 h.

THE FOUR STATES, and the fourth is the one that is easy to get wrong:

  1. occupied                      -> fires
  2. empty, INSIDE the grace       -> fires (the departure tail, 21 of 22)
  3. empty, PAST the grace         -> declines, counted, `filtered_absent`
  4. somebody comes back           -> fires again

(4) is driven explicitly because a gate that never re-opens passes (1), (2) and
(3) perfectly and looks fine for hours -- task 47's `test_the_transition_both_ways`
is the same test for the other trigger and the same reason.

AND THE KNOB-OFF ARM, which is not a formality: a default that changes
behaviour is the fault this whole pattern exists to avoid. With the knob at its
0.0 default the tick does not ask the gate AT ALL, and that is asserted as the
gate method never being called -- task 106 D.4's paused arm proved that the
weak form ("a counter did not move") passes a gate that ran and threw its
answer away.

NO OVERLAY. Every test here runs under plain `make test`, with no `cv2` on the
path: `cv2` is the deployed unit's `uv run --with` overlay and is deliberately
absent from this workspace's venv, so a test that reaches it is one only
`make test-overlay` runs -- and a seen-to-fail receipt that skips is a receipt
nobody takes (`test_perception_part_d_sev.py`'s own docstring, after the
version of it that claimed this and was wrong). The ONE overlay call on the
tick path is `score_sequence`, replaced at the module by `_gate` below, whose
call log is itself an assertion. Everything between is the production path.
"""

from __future__ import annotations

import contextlib

import pytest
from perception.row_keys import (
    SEV_CALL,
    SEV_CALL_WRITES,
    SEV_MOTIONFIRE_FAILOPEN,
    SEV_PRESENCE_COUNTERS,
    SEV_RESULT_FILTERED_ABSENT,
    SEV_SKIPPED_MOTION_ABSENT,
)
from perception.sev import (
    COOLDOWN_S,
    LOWFIRE_ABSENT,
    LOWFIRE_FAILOPEN,
    LOWFIRE_GATE_OFF,
    LOWFIRE_PRESENT,
    LOWMOTION_INTERVAL_S,
    MOTION_THRESH,
    MOTIONFIRE_ABSENT_GRACE_S,
    MOTIONFIRE_GRACE_ENV,
    POSTROLL_S,
    RESULT_CLASSES,
    RESULT_FILTERED_ABSENT,
    TRIGGER_LOWMOTION,
    TRIGGER_MOTION,
    MotionScore,
    SevStage,
)

#: The grace window every arm uses. It is not 1,020 s (D.6.3's seventeen
#: minutes) because the number Ryan sets is his; what is tested is that the
#: window is honoured on both sides of itself, which any positive value drives.
GRACE_S = 600.0

#: A fire's whole refractory: the post-roll it arms for plus the cooldown. A
#: DECLINE stamps the same refractory (`_last_motionfire_skip_at`), so one count
#: is one fire that would have happened rather than one tick.
REFRACTORY_S = POSTROLL_S + COOLDOWN_S


class _Store:
    def __init__(self) -> None:
        self.appended: list[dict] = []

    def append(self, row, writer=None):  # noqa: ANN001, ARG002
        self.appended.append(row)

    def rows(self, event: str) -> list[dict]:
        return [r for r in self.appended if r.get("event") == event]


class _Client:
    """The engine. `calls` is an assertion: a declined fire must never reach
    it, and that is the 3.17 s of Tier A the gate exists to save."""

    def __init__(self) -> None:
        self.calls: list[list[dict]] = []

    def complete(self, messages, *, on_sent=None):  # noqa: ANN001
        self.calls.append(messages)
        if on_sent is not None:
            on_sent()
        return "DOING: x\nEVENT: stands up\nSIGNIFICANCE: 0.9", {}, "stop"

    def describe(self):
        return {"url": "http://127.0.0.1:18300", "model": "test"}


class _Faces:
    def __init__(self) -> None:
        self.last = type("L", (), {"fresh": True, "etag": "e1",
                                   "frame_wh": (1920, 1080)})()


class _Persons:
    """`test_perception_sev.py`'s `_Persons`, copied rather than imported
    (`--import-mode=importlib`, no package under `tests/`) -- the one method the
    gate reads.

    `n_present()` is `PersonsStage.n_present`, which is
    `PeopleModel.occupancy(now).n_present`: the single pass `room` publishes as
    `state.room_now.n_present` one stage later. `raises` is the UNREADABLE case,
    which is not zero and must never be collapsed into it.
    """

    def __init__(self, n: int = 0, raises: bool = False) -> None:
        self.n = n
        self.raises = raises
        self.calls = 0

    def n_present(self, now=None) -> int:  # noqa: ANN001, ARG002
        self.calls += 1
        if self.raises:
            raise RuntimeError("the room model is unreadable")
        return self.n


class _Slot:
    frame = type("F", (), {"payload": b"\xff\xd8jpeg"})()


def _stage(clock, persons, *, store=None, client=None, **kw) -> SevStage:
    """No worker thread, no speech probe, no pause file, and `wall` on the
    test's own clock -- `_started_at` is taken in `__init__`, so a stage whose
    clock is swapped afterwards has a silence floor 1.79e9 seconds in the past,
    which is a check that can never fire."""
    kw.setdefault("pause_enabled", False)
    return SevStage(_Faces(), client=client or _Client(),
                    store=store if store is not None else _Store(),
                    persons=persons, pose=None, start=False,
                    yield_to_speech=False, onset_enabled=False,
                    wall=lambda: clock[0], **kw)


@contextlib.contextmanager
def _gate(motion: float):
    """THE ONE OVERLAY CALL ON THE TICK PATH, REPLACED -- AND COUNTED.

    `SevStage.__call__` scores the gate with `score_sequence`, which reaches
    `motion_and_shift`, which imports `cv2` for `phaseCorrelate`. Replaced at
    the module, exactly as `test_perception_part_d_sev.py` does it; the call log
    is yielded so an arm can assert the gate was reached at all, which is what
    makes "it did not fire" a measurement instead of an absence.
    """
    import perception.sev as sev

    calls: list[int] = []

    def fake(grays, *, pose_px=None, min_conf=0.0):  # noqa: ANN001, ARG001
        calls.append(len(grays))
        return MotionScore(motion=motion, pairs=max(0, len(grays) - 1),
                           shift_px=1.0, shift_conf=0.9)

    real = sev.score_sequence
    sev.score_sequence = fake
    try:
        yield calls
    finally:
        sev.score_sequence = real


def _grays():
    import numpy as np
    quiet = np.zeros((90, 160), dtype=np.uint8)
    loud = np.full((90, 160), 255, dtype=np.uint8)
    return quiet, loud


def _tick(stage, clock, at: float, gray) -> None:
    clock[0] = at
    stage._gray = lambda slot: gray  # noqa: ARG005
    stage(_Slot())


def _run(stage, clock, *, start: float, ticks: int, step: float = 1.0):
    """Tick a moving scene. The clip is assembled on the tick thread, so a fire
    that arms is also allowed to disarm, exactly as in production."""
    quiet, loud = _grays()
    for i in range(ticks):
        _tick(stage, clock, start + i * step, loud if i % 2 else quiet)
    return clock[0]


def _declines(stage) -> list[dict]:
    stage._drain_rows()
    return [r for r in stage.store.rows(SEV_CALL)
            if r["result_class"] == RESULT_FILTERED_ABSENT]


# =====================================================================
# the knob
# =====================================================================


def test_the_default_is_off_and_off_is_the_number_zero():
    """A default that changes behaviour is the fault the pattern avoids, so the
    default is asserted in the module, in the constructor and on the surface --
    three places a reader could take it from, one value."""
    assert MOTIONFIRE_ABSENT_GRACE_S == 0.0
    clock = [1_000.0]
    stage = _stage(clock, _Persons(n=0))
    assert stage.motionfire_absent_grace_s == 0.0
    trigger = stage.describe()["trigger"]
    assert trigger["motionfire_absent_grace_s"] == 0.0
    assert trigger["motionfire_absent_grace_s_default"] == 0.0
    assert trigger["motionfire_env"] == "PERCEPTION_SEV_MOTIONFIRE_GRACE_S"
    assert trigger["motionfire_env"] == MOTIONFIRE_GRACE_ENV
    # And the verdict a health reader gets with nobody having turned it on --
    # `gate_off` and not `present`, so "nobody set it" and "it is on and the
    # room is occupied" are different answers.
    assert stage.presence()["motionfire_why"] == LOWFIRE_GATE_OFF
    assert stage.presence()["motionfire_allowed"] is True


@pytest.mark.parametrize("raw", [None, "", "   ", "off", "yes", "nonsense",
                                 "0", "-1", "-0.5"])
def test_an_absent_or_non_numeric_or_non_positive_value_is_off(monkeypatch, raw):
    """The knob is read through `tick._env_float`, the reader task 54 B.6 built
    for exactly this: a setting that cannot be read is the DEFAULT, never a
    crash and never a spin, because a stage that will not build is a camera
    that goes blind for a config line."""
    from perception.tick import _env_float

    if raw is None:
        monkeypatch.delenv(MOTIONFIRE_GRACE_ENV, raising=False)
    else:
        monkeypatch.setenv(MOTIONFIRE_GRACE_ENV, raw)
    assert _env_float(MOTIONFIRE_GRACE_ENV, MOTIONFIRE_ABSENT_GRACE_S) == 0.0


def test_a_number_turns_it_on_and_the_constructor_rejects_junk(monkeypatch):
    """`monkeypatch` and not `os.environ` directly: the environment is a
    process-wide singleton, and a test file that leaves one set fails an
    unrelated test in another collection order (task 110 B.5)."""
    from perception.tick import _env_float

    monkeypatch.setenv(MOTIONFIRE_GRACE_ENV, "1020")
    assert _env_float(MOTIONFIRE_GRACE_ENV, MOTIONFIRE_ABSENT_GRACE_S) == 1020.0
    clock = [1_000.0]
    assert _stage(clock, _Persons(), motionfire_absent_grace_s=1020.0
                  ).motionfire_absent_grace_s == 1020.0
    # A caller can pass what an env reader would have refused. OFF, not a raise.
    assert _stage(clock, _Persons(), motionfire_absent_grace_s="soon"
                  ).motionfire_absent_grace_s == 0.0
    assert _stage(clock, _Persons(), motionfire_absent_grace_s=-5.0
                  ).motionfire_absent_grace_s == 0.0


# =====================================================================
# the four states
# =====================================================================


def test_state_1_an_occupied_room_fires():
    """THE CONTROL. Without it, states 2 to 4 cannot tell a working gate from a
    motion trigger that has stopped firing for some other reason."""
    clock = [1_000.0]
    persons = _Persons(n=1)
    stage = _stage(clock, persons, motionfire_absent_grace_s=GRACE_S)
    with _gate(motion=99.0) as scored:
        _run(stage, clock, start=1_000.0, ticks=12)
    assert scored, "the gate was never scored, so this arm proves nothing"
    assert stage.counters.fires_motion >= 1, stage.counters.fires_motion
    assert stage.counters.skipped_motion_absent == 0
    assert stage.counters.motionfire_failopen == 0
    assert _declines(stage) == []
    assert persons.calls > 0, "the gate never asked the presence signal"
    assert stage.presence()["motionfire_why"] == LOWFIRE_PRESENT


def test_state_2_empty_but_inside_the_grace_still_fires():
    """THE DEPARTURE TAIL, which is 21 of the 22 empty-room events D.6.3 read.
    The room is empty; the leave is recent; the gate must not touch it."""
    clock = [1_000.0]
    persons = _Persons(n=1)
    stage = _stage(clock, persons, motionfire_absent_grace_s=GRACE_S)
    with _gate(motion=99.0) as scored:
        _run(stage, clock, start=1_000.0, ticks=6)
        fired_present = stage.counters.fires_motion
        assert fired_present >= 1, "the occupied half never fired"

        persons.n = 0                                  # the room empties
        inside = 1_000.0 + GRACE_S - 60.0              # 540 s absent, of 600
        _run(stage, clock, start=inside, ticks=12)

    assert scored
    assert stage.counters.fires_motion > fired_present, (
        "a fire inside the grace window was declined")
    assert stage.counters.skipped_motion_absent == 0
    assert _declines(stage) == []
    p = stage.presence()
    assert p["motionfire_why"] == LOWFIRE_PRESENT
    assert p["motionfire_allowed"] is True
    assert 0.0 < p["absent_s"] < GRACE_S, p["absent_s"]


def test_state_3_empty_past_the_grace_declines_and_says_so_on_the_row():
    """THE 59.5 MINUTES. The room has been empty longer than the grace window;
    the fire is declined, the counter moves, the engine is never reached, and
    the decline is a `sev_call` row with `result_class='filtered_absent'` so it
    is as visible as every other class."""
    clock = [1_000.0]
    persons = _Persons(n=1)
    store = _Store()
    client = _Client()
    stage = _stage(clock, persons, store=store, client=client,
                   motionfire_absent_grace_s=GRACE_S)
    with _gate(motion=99.0) as scored:
        _run(stage, clock, start=1_000.0, ticks=6)
        fired_present = stage.counters.fires_motion
        assert fired_present >= 1
        calls_present = len(scored)

        persons.n = 0
        past = 1_000.0 + GRACE_S + 60.0                # 660 s absent, of 600
        _run(stage, clock, start=past, ticks=12)

    assert len(scored) > calls_present, (
        "the gate was never reached after the room emptied, so nothing here "
        "measures the presence gate")
    assert stage.counters.fires_motion == fired_present, (
        "a motion fire was taken with the room empty past the grace window")

    # THE COUNTER MOVED, and it moved once per FIRE and not once per TICK: 12
    # ticks a second apart span 11 s, one refractory (postroll 2.5 + cooldown
    # 6.0 = 8.5 s), so the declines are one or two and never twelve.
    skipped = stage.counters.skipped_motion_absent
    assert 1 <= skipped <= 2, f"{skipped} declines over 11 s of a moving room"
    assert stage.counters.motionfire_failopen == 0

    # AND IT IS READ BACK OFF THE SURFACE A HEALTH READER USES, through the
    # row_keys constant, never off the writer's own attribute.
    assert stage.describe()["counters"][SEV_SKIPPED_MOTION_ABSENT] == skipped
    assert stage.describe()["health"][SEV_SKIPPED_MOTION_ABSENT] == skipped
    assert SEV_SKIPPED_MOTION_ABSENT in SEV_PRESENCE_COUNTERS
    assert SEV_MOTIONFIRE_FAILOPEN in SEV_PRESENCE_COUNTERS

    # THE ENGINE WAS NEVER REACHED. This is the 3.17 s of Tier A per describe
    # that the 59.5 minutes is made of.
    assert client.calls == [], "a declined fire reached the engine"
    assert stage._armed is None

    # THE ROW.
    rows = _declines(stage)
    assert len(rows) == skipped, (
        "a decline moved the counter and left no row, which is the exact "
        "invisibility task 106 D.1 fixed one step later in the same path")
    row = rows[0]
    assert row["result_class"] == SEV_RESULT_FILTERED_ABSENT
    assert row["result_class"] == RESULT_FILTERED_ABSENT, (
        "the writer and the reader must share ONE constant")
    assert row["result_class"] in RESULT_CLASSES
    assert row["trigger"] == TRIGGER_MOTION
    # `gate_motion` IS set: it is the number that would have fired, and it is
    # the column D.6.3's whole distribution is read from.
    assert row["gate_motion"] == 99.0
    assert row["gate_motion"] >= MOTION_THRESH
    # AND EVERY FIELD THAT DESCRIBES A CALL IS `None`, because there was no
    # call -- `None` and not 0, which would read as a call that returned
    # nothing (task 106 D.1's own `emitted` argument).
    for key in ("describe_n", "call_ms", "started_at", "form", "raw_chars",
                "event_chars", "prompt_tokens", "completion_tokens",
                "finish_reason", "motion", "clip_frames", "clip_bytes",
                "non_event_reason", "emitted"):
        assert row[key] is None, key
    # ONE WRITER, ONE KEY SET. `tests/rules/test_row_keys.py` asserts
    # `set(row) == SEV_CALL_WRITES` on equality for the describe row; the
    # decline row goes through the same builder, so it must satisfy it too.
    assert set(row) == SEV_CALL_WRITES

    # And `describe_n IS NOT NULL` is the predicate D.3's reconciliation now
    # needs: no decline row may carry one, or the sequence gets a hole in it.
    assert all(r["describe_n"] is None for r in rows)
    p = stage.presence()
    assert p["motionfire_allowed"] is False
    assert p["motionfire_why"] == LOWFIRE_ABSENT
    assert p["motionfire_last_skip"]["why"] == LOWFIRE_ABSENT
    assert p["motionfire_last_skip"]["grace_s"] == GRACE_S
    assert p["motionfire_last_skip"]["absent_s"] >= GRACE_S


def test_state_4_a_return_resets_the_window_and_it_fires_again():
    """THE ONE THAT IS EASY TO GET WRONG. A gate that never re-opens passes
    states 1 to 3 perfectly and looks fine for hours.

    A `person.reappear` or a fresh enter reaches this stage as
    `n_present` rising, because `_note_presence` stamps `_last_present_at` on
    every tick with a frame whether or not anything fired -- so the reset is
    the presence signal's, not the trigger's, and the recovery is bounded by
    the room model's mint rather than by the grace window.
    """
    clock = [1_000.0]
    persons = _Persons(n=1)
    stage = _stage(clock, persons, motionfire_absent_grace_s=GRACE_S)
    with _gate(motion=99.0):
        _run(stage, clock, start=1_000.0, ticks=6)
        fired_present = stage.counters.fires_motion
        assert fired_present >= 1

        persons.n = 0                                  # they leave
        past = 1_000.0 + GRACE_S + 60.0
        end = _run(stage, clock, start=past, ticks=12)
        declined = stage.counters.skipped_motion_absent
        assert declined >= 1, "the gate never closed, so the reset is untested"
        assert stage.counters.fires_motion == fired_present

        # THEY COME BACK. One tick with `n_present` 1 advances the stamp; the
        # refractory the decline started has to run out, exactly as a taken
        # fire's would, so the next fire is the first tick past it.
        persons.n = 1
        _run(stage, clock, start=end + 1.0, ticks=int(REFRACTORY_S) + 6)

    assert stage.counters.fires_motion > fired_present, (
        "the gate LATCHED: a person came back and the motion trigger never "
        "fired again, which is the failure mode that looks fine for hours")
    assert stage.counters.skipped_motion_absent == declined, (
        "it went on declining after the room filled")
    p = stage.presence()
    assert p["motionfire_allowed"] is True
    assert p["motionfire_why"] == LOWFIRE_PRESENT
    assert p["absent_s"] == 0.0 or p["absent_s"] < GRACE_S


# =====================================================================
# the knob OFF is today's behaviour
# =====================================================================


def test_with_the_knob_off_the_gate_is_never_even_asked():
    """BYTE-IDENTICAL, ASSERTED THE STRONG WAY. Task 106 D.4's paused arm is
    the precedent: the weak form of this ("a counter did not move") passes a
    gate that ran and threw its answer away, so the assertion is that the gate
    METHOD IS NEVER CALLED on the tick at the 0.0 default.

    The input is the one that would trip the gate hardest: an empty room, for
    hours, with motion above the threshold throughout -- the exact seven hours
    of 2026-09-25 that D.6.2 priced at 59.5 minutes of Tier A.
    """
    asked: list[float] = []

    def watched(stage):
        real = stage._motionfire_allowed

        def spy(now):
            asked.append(now)
            return real(now)
        stage._motionfire_allowed = spy
        return stage

    clock = [1_000.0]
    off = watched(_stage(clock, _Persons(n=0)))          # the default
    assert off.motionfire_absent_grace_s == 0.0
    with _gate(motion=99.0) as scored:
        _run(off, clock, start=1_000.0, ticks=40)
        # hours later, still empty, still moving
        _run(off, clock, start=20_000.0, ticks=40)

    assert scored, "the gate was never scored, so nothing here is a measurement"
    assert asked == [], (
        "with the knob OFF the tick asked the presence gate; the 0.0 default "
        "must not reach it at all")
    assert off.counters.fires_motion >= 2, off.counters.fires_motion
    assert off.counters.skipped_motion_absent == 0
    assert off.counters.motionfire_failopen == 0
    assert off._last_motionfire_skip_at is None
    assert off.last_motionfire_skip is None
    assert _declines(off) == []

    # AND THE SAME INPUT WITH THE KNOB ON DECLINES, which is what makes the arm
    # above a measurement of the default rather than of a quiet room.
    clock2 = [1_000.0]
    on = _stage(clock2, _Persons(n=0), motionfire_absent_grace_s=GRACE_S)
    with _gate(motion=99.0):
        _run(on, clock2, start=1_000.0, ticks=40)
        _run(on, clock2, start=20_000.0, ticks=40)
    assert on.counters.skipped_motion_absent >= 1, (
        "the ON arm never declined on the input the OFF arm ran clean, so the "
        "OFF arm proves nothing")
    assert on.counters.fires_motion < off.counters.fires_motion


def test_with_the_knob_off_the_refractory_comparison_is_the_one_it_was():
    """The second half of "nothing changed": the cooldown test now reads
    `_last_motionfire_skip_at`, and that stamp is `None` for ever unless the
    gate declined. Same fires, same `skipped_cooldown`, on the same input."""
    clock = [1_000.0]
    off = _stage(clock, _Persons(n=0))
    with _gate(motion=99.0):
        _run(off, clock, start=1_000.0, ticks=60)
    assert off._last_motionfire_skip_at is None
    fires, cooled = off.counters.fires_motion, off.counters.skipped_cooldown
    assert fires >= 2 and cooled >= 1, (fires, cooled)

    # The same 60 ticks through a stage whose skip stamp cannot exist at all,
    # which is what the pre-change comparison was.
    clock2 = [1_000.0]
    ref = _stage(clock2, _Persons(n=0))
    with _gate(motion=99.0):
        quiet, loud = _grays()
        for i in range(60):
            clock2[0] = 1_000.0 + i
            ref._gray = lambda slot, g=(loud if i % 2 else quiet): g  # noqa: ARG005
            assert ref._last_motionfire_skip_at is None
            ref(_Slot())
    assert (ref.counters.fires_motion, ref.counters.skipped_cooldown) == (fires, cooled)


# =====================================================================
# fail open, and the low-motion gate left alone
# =====================================================================


def test_an_unreadable_presence_signal_fires_as_it_did_before_the_gate():
    """FAIL OPEN, the requirement the whole change stands on -- a closed
    failure is the robot going blind with a person present, which is exactly
    the state the presence signal is least able to contradict.

    And the fail-open is COUNTED, because it is silent by construction: with
    the gate ON and the signal broken, `skipped_motion_absent` reads 0 exactly
    as it does in an occupied room, and `motionfire_failopen` is the only thing
    that tells them apart.
    """
    clock = [1_000.0]
    stage = _stage(clock, _Persons(raises=True),
                   motionfire_absent_grace_s=GRACE_S)
    with _gate(motion=99.0):
        _run(stage, clock, start=1_000.0, ticks=40)
    assert stage.counters.skipped_motion_absent == 0, (
        "an unreadable presence signal must not gate")
    assert stage.counters.fires_motion >= 1
    assert stage.counters.motionfire_failopen >= 1, (
        "the gate went inert and no number said so")
    assert stage.presence()["motionfire_why"] == LOWFIRE_FAILOPEN
    assert stage.describe()["counters"][SEV_MOTIONFIRE_FAILOPEN] == \
        stage.counters.motionfire_failopen

    # And a stage with NO presence signal at all -- `persons=None`, which is
    # every replay -- behaves the same. A stage that cannot ask is one that
    # fires.
    clock2 = [1_000.0]
    blind = _stage(clock2, None, motionfire_absent_grace_s=GRACE_S)
    with _gate(motion=99.0):
        _run(blind, clock2, start=1_000.0, ticks=40)
    assert blind.counters.skipped_motion_absent == 0
    assert blind.counters.fires_motion >= 1


def test_the_two_gates_are_one_mechanism_and_two_intervals():
    """`_lowfire_allowed` and `_motionfire_allowed` are both
    `_presence_verdict`, differing only in `enabled` and `window_s`. Two
    implementations of "has the room been empty for longer than X" is how they
    drift, and drift here is silent: a gate with the wrong verdict looks
    exactly like a quiet room."""
    clock = [10_000.0]
    stage = _stage(clock, _Persons(n=0), motionfire_absent_grace_s=GRACE_S)
    stage._presence_readable = True
    stage._last_present_at = 10_000.0 - 100.0            # 100 s absent

    # 100 s is past the low-fire's 25.0 s interval and inside the 600 s grace,
    # so the SAME absence gives opposite verdicts -- which is the whole point
    # of one mechanism with two windows.
    assert stage._lowfire_allowed(10_000.0) == (False, LOWFIRE_ABSENT, 100.0)
    assert stage._motionfire_allowed(10_000.0) == (True, LOWFIRE_PRESENT, 100.0)

    # Past both.
    at = 10_000.0 + GRACE_S
    assert stage._lowfire_allowed(at)[0] is False
    assert stage._motionfire_allowed(at)[0] is False
    assert stage._motionfire_allowed(at)[1] == LOWFIRE_ABSENT


def test_the_low_motion_gate_is_untouched_by_this_change():
    """Task 47's gate keeps its own knob, its own interval and its own
    counters. A change to the motion trigger that quietly moved the low-motion
    one would be invisible in an empty room, where both are silent."""
    clock = [1_000.0]
    on = _stage(clock, _Persons(n=0), motionfire_absent_grace_s=GRACE_S)
    assert on.lowfire_needs_presence is True
    assert on.describe()["trigger"]["lowfire_needs_presence"] is True
    assert on.describe()["trigger"]["lowfire_env"] == \
        "PERCEPTION_SEV_LOWFIRE_PRESENCE"
    # A declined MOTION fire must not postpone the low-fire: the two timers are
    # separate on purpose (`_last_fire_at` is the low-motion interval's base).
    before = on._last_fire_at
    with _gate(motion=99.0):
        _run(on, clock, start=1_000.0, ticks=6)
    fired_at = on._last_fire_at
    assert fired_at is not None and fired_at != before
    with _gate(motion=99.0):
        _run(on, clock, start=1_000.0 + GRACE_S + 60.0, ticks=12)
    assert on.counters.skipped_motion_absent >= 1
    assert on._last_fire_at == fired_at, (
        "a DECLINED motion fire stamped `_last_fire_at`, which would postpone "
        "the low-motion trigger and the cooldown together")


# =====================================================================
# seen to fail -- the receipts, as tests of their own
# =====================================================================


def test_the_grace_window_is_seen_to_fail_against_a_bare_gate():
    """SEEN TO FAIL. State 2 (empty, inside the grace, fires) is only a
    measurement if a gate WITHOUT the grace declines the same fire -- which is
    what a bare presence gate would have done, and what would have cost 21 of
    D.6.3's 22 empty-room events instead of 1.

    The bare gate is this one with the window set to nothing.
    """
    clock = [1_000.0]
    persons = _Persons(n=1)
    # 1e-9 s of grace: on, and effectively bare.
    bare = _stage(clock, persons, motionfire_absent_grace_s=1e-9)
    with _gate(motion=99.0):
        _run(bare, clock, start=1_000.0, ticks=6)
        fired_present = bare.counters.fires_motion
        assert fired_present >= 1
        persons.n = 0
        _run(bare, clock, start=1_000.0 + GRACE_S - 60.0, ticks=12)
    assert bare.counters.fires_motion == fired_present, (
        "a bare gate fired inside what the graced gate calls its window")
    assert bare.counters.skipped_motion_absent >= 1, (
        "the bare gate declined nothing, so state 2 proves nothing")


def test_the_reset_is_seen_to_fail_against_a_gate_that_latches():
    """SEEN TO FAIL. State 4 is only a measurement if a LATCHING gate fails
    it. This is the latch: `_last_present_at` frozen at the moment of the
    leave, which is what a gate that stamped presence only on a fire would
    have.
    """
    clock = [1_000.0]
    persons = _Persons(n=1)
    stage = _stage(clock, persons, motionfire_absent_grace_s=GRACE_S)
    with _gate(motion=99.0):
        _run(stage, clock, start=1_000.0, ticks=6)
        fired_present = stage.counters.fires_motion
        persons.n = 0
        end = _run(stage, clock, start=1_000.0 + GRACE_S + 60.0, ticks=12)
        assert stage.counters.skipped_motion_absent >= 1

        # THE LATCH: presence comes back and the stamp does not.
        frozen = stage._last_present_at
        stage._note_presence = lambda now: None  # noqa: ARG005
        persons.n = 1
        _run(stage, clock, start=end + 1.0, ticks=int(REFRACTORY_S) + 6)

    assert stage._last_present_at == frozen
    assert stage.counters.fires_motion == fired_present, (
        "the latched gate fired anyway, so state 4 is not testing the reset")


def test_the_row_is_seen_to_fail_against_a_counter_only_decline():
    """SEEN TO FAIL. "The decline carries `filtered_absent` on the row" is only
    an assertion if a decline that writes no row fails it -- which is exactly
    what the low-motion gate has done since task 47, and what made 76 % of
    SEV's engine calls invisible one step later in the same path (106 D.1).
    """
    clock = [1_000.0]
    persons = _Persons(n=1)
    stage = _stage(clock, persons, motionfire_absent_grace_s=GRACE_S)
    stage._queue_row = lambda row: None                  # noqa: ARG005
    with _gate(motion=99.0):
        _run(stage, clock, start=1_000.0, ticks=6)
        persons.n = 0
        _run(stage, clock, start=1_000.0 + GRACE_S + 60.0, ticks=12)
    assert stage.counters.skipped_motion_absent >= 1, "nothing was declined"
    assert _declines(stage) == [], (
        "the row-less decline left a row, so the row assertion in state 3 "
        "cannot fail and is not a check")


def test_the_per_fire_count_is_seen_to_fail_against_a_per_tick_one():
    """SEEN TO FAIL, and this is the counter fault task 47 named: a decline
    that does not start a refractory counts TICKS, which is what makes
    `skipped_cooldown` unusable (17,605, results 42 Part D).

    With the stamp suppressed, the same 12 ticks decline 12 times.
    """
    clock = [1_000.0]
    persons = _Persons(n=1)
    stage = _stage(clock, persons, motionfire_absent_grace_s=GRACE_S)
    with _gate(motion=99.0):
        _run(stage, clock, start=1_000.0, ticks=6)
        persons.n = 0
        _run(stage, clock, start=1_000.0 + GRACE_S + 60.0, ticks=12)
    per_fire = stage.counters.skipped_motion_absent
    assert 1 <= per_fire <= 2, per_fire

    clock2 = [1_000.0]
    persons2 = _Persons(n=1)
    leaky = _stage(clock2, persons2, motionfire_absent_grace_s=GRACE_S)
    with _gate(motion=99.0):
        _run(leaky, clock2, start=1_000.0, ticks=6)
        persons2.n = 0
        quiet, loud = _grays()
        for i in range(12):
            clock2[0] = 1_000.0 + GRACE_S + 60.0 + i
            leaky._gray = lambda slot, g=(loud if i % 2 else quiet): g  # noqa: ARG005
            leaky(_Slot())
            leaky._last_motionfire_skip_at = None        # the missing stamp
    assert leaky.counters.skipped_motion_absent > per_fire * 3, (
        f"{leaky.counters.skipped_motion_absent} against {per_fire}: without "
        "the refractory the decline counts ticks, and the per-fire assertion "
        "in state 3 could not fail")


# =====================================================================
# TASK 153 B: the LOW-FIRE decline's row -- the other half of E.9's ruling
# =====================================================================
#
# IT IS IN THIS FILE AND NOT IN `test_perception_sev.py`, which owns the
# low-fire gate's other arms, for one reason: "a decline carries a
# `filtered_absent` row" is ONE rule about TWO branches, and the two rows must
# agree on every field but `trigger`. Held apart in two files they drift, and
# the drift is silent -- a row with the wrong `trigger` reads like a row. So
# `_declines()` above, the `SEV_CALL_WRITES` equality and the two triggers are
# asserted side by side, in the same helpers, against the same stage.
#
# THE 36 MINUTES. `docs/results/130-phase-a-arming.md`:1813 names `sev.py`'s
# low-fire decline as the shape of a whole family -- "a decline that writes no
# row is an outcome no reader can find" -- and the counter and
# `last_lowfire_skip` that the branch DID set cannot answer the question,
# because a monotonic counter carries no timestamps and a sticky dict carries
# exactly one.

#: The low-fire interval the gate measures absence against, and the interval it
#: re-asks itself on. Both are `lowmotion_interval_s`; the gate is ON by
#: default (task 47), which is why these arms need no knob.
LOWFIRE_INTERVAL_S = LOWMOTION_INTERVAL_S


def _lowfire_decline(clock, *, store=None, client=None):
    """Drive ONE low-fire decline and return the stage.

    THE SHAPE, and every step of it is a condition of the branch:
      * `motion=0.0` from the gate, so `gate.motion >= motion_thresh` is False
        and the tick falls through to the `elif self._lowfire_due(now)` --
        this is the branch under test and the motion branch is not reached;
      * `_Persons(n=0)` from the first tick, so `_last_present_at` is never
        stamped and `_lowfire_allowed` measures absence from `_first_tick_at`;
      * the FIRST tick fires anyway (`absent_s` 0 < the interval): that is
        `_lowfire_allowed`'s documented "a restart into an empty room still
        takes exactly one clip, which is also the only proof the engine is
        reachable";
      * **A SECOND TICK IS NEEDED PAST `postroll_s` TO DISARM IT**, and this
        is the thing a two-tick version of this helper got wrong and read a
        false zero for: `__call__` returns inside `if self._armed is not None`
        and never reaches the trigger block at all, so the tick after a fire
        assembles the clip and decides nothing. Without it the arm reads
        `fires_lowmotion=1, skipped_lowmotion_absent=0` and the decline this
        file is about is never driven;
      * the tick at `+interval+1` is then due again (`_lowfire_due`: 26 s past
        the fire, of 25), out of cooldown (26 s, of `POSTROLL_S + COOLDOWN_S`
        8.5) and `absent_s` is past the interval, so it DECLINES. That is the
        row.
    """
    persons = _Persons(n=0)
    stage = _stage(clock, persons, store=store, client=client)
    quiet, _loud = _grays()
    fire_at = 1_000.0
    with _gate(motion=0.0) as scored:
        _tick(stage, clock, fire_at, quiet)                       # fires, arms
        assert stage.counters.fires_lowmotion == 1, (
            "the first clip did not fire, so the interval this arm measures "
            "from does not exist")
        assert stage._armed is not None
        _tick(stage, clock, fire_at + POSTROLL_S + 0.5, quiet)    # disarms
        assert stage._armed is None, (
            "still armed, so the next tick returns before the trigger block "
            "and no decision is taken")
        _tick(stage, clock, fire_at + LOWFIRE_INTERVAL_S + 1.0, quiet)
    assert scored, "the gate was never scored, so nothing here reached the branch"
    return stage


def test_the_lowfire_decline_writes_the_row_the_motion_decline_writes():
    """TASK 153 B. The branch incremented a counter and returned for as long
    as the gate has existed, so `sev_call` could stop for 36 minutes with
    nothing on the ledger saying why.

    It now writes the SAME row, through the SAME writer, with the low-fire
    reason -- and the `SEV_CALL_WRITES` equality is what makes "the same row"
    an assertion rather than a claim.
    """
    clock = [1_000.0]
    store = _Store()
    client = _Client()
    stage = _lowfire_decline(clock, store=store, client=client)

    # THE COUNTER AND THE STICKY FIELD ARE STILL THERE. They are live
    # surfaces (`/health`, `presence()["last_skip"]`) and the row is BESIDE
    # them, never instead of them.
    assert stage.counters.skipped_lowmotion_absent == 1, (
        f"{stage.counters.skipped_lowmotion_absent} declines; the arm did not "
        "drive exactly one")
    skip = stage.last_lowfire_skip
    assert skip is not None and skip["why"] == LOWFIRE_ABSENT
    assert skip["n_present"] == 0
    assert skip["absent_s"] >= LOWFIRE_INTERVAL_S
    assert stage.presence()["last_skip"] is skip

    # AND NOW THE ROW.
    rows = _declines(stage)
    assert len(rows) == 1, f"{len(rows)} filtered_absent rows for one decline"
    row = rows[0]

    # The same key set as every other `sev_call` row, on EQUALITY. One writer,
    # `None` where nothing happened -- `_call_row`'s own rule.
    assert set(row) == SEV_CALL_WRITES
    assert row["event"] == SEV_CALL
    assert row["result_class"] == SEV_RESULT_FILTERED_ABSENT == RESULT_FILTERED_ABSENT

    # THE TRIGGER DECISION, ASSERTED BOTH WAYS: through the constant, so a
    # renamed constant moves the test with it, AND against the literal string,
    # so a constant that is re-POINTED at "motion" is caught.
    assert row["trigger"] == TRIGGER_LOWMOTION
    assert row["trigger"] == "lowmotion"
    assert row["trigger"] != TRIGGER_MOTION

    # AND WHY IT IS NOT `motion`: the condition for being in this branch is
    # that the gate's own number was BELOW the motion threshold, and the row
    # carries that number. A row claiming a motion trigger would contradict
    # its own `gate_motion` field.
    assert row["gate_motion"] == 0.0
    assert row["gate_motion"] < MOTION_THRESH

    # NO ENGINE CALL WAS MADE, so every call-shaped field is `None` and not 0 --
    # 0 would read as a call that returned nothing.
    assert client.calls == [], "a declined low-fire reached the engine"
    for field in ("describe_n", "call_ms", "started_at", "finish_reason",
                  "event_chars", "raw_chars", "non_event_reason",
                  "clip_frames", "clip_bytes", "emitted", "motion",
                  "prompt_tokens", "completion_tokens"):
        assert row[field] is None, f"{field} = {row[field]!r}, expected None"

    # The row is findable by the one query a reader has: `result_class` over a
    # window, which is what the 36 minutes needed.
    assert row["result_class"] in RESULT_CLASSES
    assert row["at"] == row["ts"]
    assert row["fire_at"] == pytest.approx(1_000.0 + LOWFIRE_INTERVAL_S + 1.0)


def test_the_two_declines_are_told_apart_by_trigger_and_only_by_trigger():
    """The field that carries which GATE declined, and the receipt that it
    does. The two gates sit behind different knobs
    (`motionfire_absent_grace_s` 0.0-by-default against
    `lowfire_needs_presence` True) and have different counters; `trigger` is
    the only thing on the row that separates them, so a reader asking "which
    knob would have changed this" has exactly one field to read.

    Collapsing both onto `motion` -- the literal reading of "write the row the
    motion decline writes" -- would have made that unrecoverable, and this is
    the test that would not have failed for it. So it asserts both values from
    one file.
    """
    # the LOW-FIRE decline
    low = _lowfire_decline([1_000.0])
    low_rows = _declines(low)

    # the MOTION decline, the E.9 arm, driven exactly as state 3 drives it
    clock = [1_000.0]
    persons = _Persons(n=1)
    motion = _stage(clock, persons, motionfire_absent_grace_s=GRACE_S)
    with _gate(motion=99.0):
        _run(motion, clock, start=1_000.0, ticks=6)
        persons.n = 0
        _run(motion, clock, start=1_000.0 + GRACE_S + 60.0, ticks=12)
    motion_rows = _declines(motion)

    assert low_rows and motion_rows, "one of the two arms declined nothing"
    assert {r["trigger"] for r in low_rows} == {TRIGGER_LOWMOTION}
    assert {r["trigger"] for r in motion_rows} == {TRIGGER_MOTION}
    # Same class, same key set, different trigger: the point of the pair.
    assert {r["result_class"] for r in low_rows + motion_rows} == \
        {RESULT_FILTERED_ABSENT}
    assert all(set(r) == SEV_CALL_WRITES for r in low_rows + motion_rows)
    # And the counters moved on their own sides only.
    assert low.counters.skipped_lowmotion_absent >= 1
    assert low.counters.skipped_motion_absent == 0
    assert motion.counters.skipped_motion_absent >= 1
    assert motion.counters.skipped_lowmotion_absent == 0


def test_the_lowfire_row_is_seen_to_fail_against_a_rowless_decline():
    """SEEN TO FAIL, and this arm is the one that was RED before task 153 B:
    with `_queue_row` suppressed the decline is exactly what the branch did
    for its whole life -- a counter, a sticky dict, and `return` -- and the
    row assertion above must be unable to pass on it.

    The sibling receipt is `test_the_row_is_seen_to_fail_against_a_counter_
    only_decline` for the motion branch. Both arms exist because "the decline
    carries a row" is only an assertion if a decline without one fails it.
    """
    clock = [1_000.0]
    persons = _Persons(n=0)
    stage = _stage(clock, persons)
    stage._queue_row = lambda row: None                  # noqa: ARG005
    quiet, _loud = _grays()
    with _gate(motion=0.0):
        _tick(stage, clock, 1_000.0, quiet)                       # fires, arms
        _tick(stage, clock, 1_000.0 + POSTROLL_S + 0.5, quiet)    # disarms
        _tick(stage, clock, 1_000.0 + LOWFIRE_INTERVAL_S + 1.0, quiet)
    assert stage.counters.skipped_lowmotion_absent >= 1, "nothing was declined"
    assert stage.last_lowfire_skip is not None, "the sticky field is the old surface"
    assert _declines(stage) == [], (
        "the row-less decline left a row, so the row assertion above cannot "
        "fail and is not a check")


def test_the_lowfire_row_is_one_per_declined_fire_and_not_one_per_tick():
    """The counter fault task 47 named, now asserted of the ROW as well. The
    decline stamps `_last_lowfire_skip_at`, which `_lowfire_due` reads as its
    base, so an empty room costs ONE row per `lowmotion_interval_s` and not
    one per tick -- the difference between this and `skipped_cooldown`, which
    results 42 Part D found at 17,605 and unusable.

    Driven over four whole intervals of ticks at 1 Hz: 100 s of ticking is
    four declines, never a hundred.
    """
    clock = [1_000.0]
    persons = _Persons(n=0)
    stage = _stage(clock, persons)
    quiet, _loud = _grays()
    ticks = int(LOWFIRE_INTERVAL_S * 4)
    with _gate(motion=0.0):
        for i in range(ticks + 2):
            _tick(stage, clock, 1_000.0 + i, quiet)
    rows = _declines(stage)
    assert len(rows) == stage.counters.skipped_lowmotion_absent, (
        f"{len(rows)} rows against {stage.counters.skipped_lowmotion_absent} "
        "counted declines: the row and the counter must move together")
    assert 3 <= len(rows) <= 5, (
        f"{len(rows)} rows over {ticks + 2} ticks spanning "
        f"{ticks + 1} s of a {LOWFIRE_INTERVAL_S} s interval -- a per-tick row "
        "would be about a hundred")
    # Each row's own stamp is one interval past the last, which is what makes
    # the sequence answer "when did it stop and for how long".
    stamps = [r["fire_at"] for r in rows]
    assert stamps == sorted(stamps)
    gaps = [stamps[i + 1] - stamps[i] for i in range(len(stamps) - 1)]
    assert all(g >= LOWFIRE_INTERVAL_S for g in gaps), gaps
