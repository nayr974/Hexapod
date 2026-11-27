"""Golden: gate 2, the rest scalar and the resting name-gate.

Ported from RRRobot `brain/tests/golden/test_rest_gate.py` at commit `fae7481`.

Disposition of the source file: 28 tests -- 24 carried, 2 re-derived, 2
dropped. Full mapping in `bench/13/golden/dispositions.tsv`.

`RestTracker` became `brain.turn.gates.RestScalar`: the same W, the same
exponential relaxation, the same hysteresis band, the same frame gating. Three
things moved and the port note in `docs/rules/brain-core.md` section 6 named
each: the knobs file became `GateConfig` ("re-derive: becomes a typed knob"),
`state/rest.json` became the store's `state.rest` row ("re-derive: becomes a
store row"), and time is injected rather than read from `time.time()`, so the
decay tests advance a `ManualClock` instead of passing timestamps.
"""

from __future__ import annotations

import dataclasses
import math
import time as _time

import pytest
from brain.gateway import TextDelta
from brain.store import Store
from brain.turn import Admission, ManualClock, RunEngine, Turn
from brain.turn.gates import (
    HYST_BAND,
    MODE_ENFORCE,
    MODE_OFF,
    REST_STIR,
    SEEDED_WAKE_ALIASES,
    VOICE_PRESENCE_GRACE_S,
    GateConfig,
    GateStack,
    RestScalar,
    rest_gate_decision,
)

pytestmark = pytest.mark.asyncio

NAMES = ("reachy",)


# --------------------------------------------------------------------------
# harness
# --------------------------------------------------------------------------


class WallClock:
    def __init__(self, start: float = 1_700_000_000.0) -> None:
        self.t = float(start)

    def __call__(self) -> float:
        return self.t

    def advance(self, seconds: float) -> None:
        self.t += float(seconds)


class ScriptedGateway:
    """RRRobot's `_Prov`."""

    def __init__(self, text: str = "hi") -> None:
        self.calls = 0
        self.text = text

    def stream_turn(self, request):
        self.calls += 1
        return self._run()

    async def _run(self):
        if self.text:
            yield TextDelta(text=self.text)

    async def aclose(self) -> None:
        pass


class Sink:
    def __init__(self) -> None:
        self.frames: list[dict] = []

    def __call__(self, session_id: str, frame: dict) -> None:
        self.frames.append(dict(frame))

    def of(self, kind: str) -> list[dict]:
        return [f for f in self.frames if f["type"] == kind]


@pytest.fixture
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as store:
        yield store


@pytest.fixture
def clock():
    return ManualClock(1_000.0)


@pytest.fixture
def wall():
    return WallClock()


def never_quiet() -> _time.struct_time:
    """RRRobot's `quiet_start == quiet_end` trick: a fixed noon."""
    return _time.struct_time((2026, 9, 6, 12, 0, 0, 6, 249, 0))


def always_quiet() -> _time.struct_time:
    """RRRobot's `monkeypatch.setattr(rest_mod, "_is_quiet", lambda ...: True)`."""
    return _time.struct_time((2026, 9, 6, 2, 0, 0, 6, 249, 0))


def scalar(clock, *, localtime=never_quiet, **knobs) -> RestScalar:
    """RRRobot's `_tracker(tmp_path, **knobs)`."""
    knobs.setdefault("rest_mode", MODE_ENFORCE)
    return RestScalar(dataclasses.replace(GateConfig(), **knobs), clock, localtime=localtime)


def make_engine(store, clock, wall, *, text: str = "hi", **knobs):
    """RRRobot's `_engine(tmp_path, text, **knobs)`, with the gates wired."""
    knobs.setdefault("floor_mode", MODE_OFF)
    knobs.setdefault("rest_mode", MODE_ENFORCE)
    knobs.setdefault("wake_names", NAMES)
    knobs.setdefault("wake_aliases", ())
    #: TASK 228: THIS HARNESS IS ABOUT ANOTHER GATE, so it pins the
    #: addressing gate OFF rather than inheriting the live default, which is
    #: `enforce`. 195's lesson in one line: an arm that drives a
    #: mode-selected feature pins its mode, or its coverage is a property of
    #: whatever the tree currently defaults to.
    knobs.setdefault("addressing_mode", MODE_OFF)
    stack = GateStack(
        config=dataclasses.replace(GateConfig(), **knobs),
        store=store,
        clock=clock,
        wall_clock=wall,
        localtime=never_quiet,
        #: 652d: up past its buffer -- an empty room here is evidence
        started_at=wall() - VOICE_PRESENCE_GRACE_S - 1.0,
    )
    gateway = ScriptedGateway(text)
    sink = Sink()
    engine = RunEngine(
        store=store, gateway=gateway, broadcast=sink, clock=clock, gate=stack
    )
    return engine, gateway, sink, stack


def force_resting(stack: GateStack) -> None:
    """RRRobot's `_force_resting(eng)`."""
    stack.rest.w = 0.05
    stack.rest._recompute(stack.clock.now())
    assert stack.rest.resting is True


def turns_of(store, session_id: str = "reachy") -> list[dict]:
    return store.query("turns", where={"session_id": session_id}, order="id asc")


# ==========================================================================
# the pure gate decision
# ==========================================================================


async def test_decision_not_resting_passes():
    """CARRIED from `test_rest_gate.py::test_decision_not_resting_passes`."""
    assert rest_gate_decision("pass the salt", False, NAMES) == ("pass", "not-resting")


async def test_decision_name_wakes_case_insensitive():
    """CARRIED from `test_rest_gate.py::test_decision_name_wakes_case_insensitive`."""
    assert rest_gate_decision("hey REACHY, you up?", True, NAMES) == ("wake", "name-heard")
    assert rest_gate_decision("Reachy?", True, NAMES) == ("wake", "name-heard")


async def test_decision_non_name_stirs():
    """CARRIED from `test_rest_gate.py::test_decision_non_name_stirs`."""
    assert rest_gate_decision("pass the salt", True, NAMES) == ("stir", "resting-no-name")
    assert rest_gate_decision("", True, NAMES) == ("stir", "resting-no-name")


async def test_decision_word_boundary_no_substring_match():
    """CARRIED from `test_rest_gate.py::test_decision_word_boundary_no_substring_match`.

    `floor.py:72-73`: "'preachy' and 'reachyness' must NOT hit".
    """
    assert rest_gate_decision("that sermon was preachy", True, NAMES)[0] == "stir"
    assert rest_gate_decision("reachyness intensifies", True, NAMES)[0] == "stir"


async def test_decision_matches_fixup_aliases():
    """CARRIED from `test_rest_gate.py::test_decision_matches_fixup_aliases`.

    The ASR mis-hearings wake her from RAW text too -- exact aliases, NOT
    fuzzy (commit `cc0bd41` 2026-07-07: "edit-distance scores
    'reach'/'preachy' above the real mishearings, so it would false-wake and
    miss").
    """
    names = ["reachy", "richie", "ritchie", "ricci", "reggie"]
    for heard in ("hey richie you there", "RITCHIE?", "ok ricci", "reggie can you"):
        assert rest_gate_decision(heard, True, names) == ("wake", "name-heard"), heard
    for heard in ("reach for the mouse", "that was preachy", "which region"):
        assert rest_gate_decision(heard, True, names)[0] == "stir", heard


async def test_wake_names_merges_aliases():
    """RE-DERIVED from `test_rest_gate.py::test_wake_names_merges_aliases`.

    Decision: `docs/rules/brain-core.md` section 3, "Name aliases", port note
    "verbatim rule; **source of aliases moves to the new STT table**". There
    is no `set_aliases` call from a live cortex any more:
    `brain/turn/gates.py:145-157` seeds `SEEDED_WAKE_ALIASES` from
    `cortex/config/stt_substitutions.json` and `GateConfig.all_names` is the
    merge. The rule under test -- canonical first, lowercased, blanks dropped,
    deduped -- is unchanged.
    """
    config = dataclasses.replace(GateConfig(), wake_names=("Reachy",), wake_aliases=())
    assert config.all_names == ("reachy",)

    merged = dataclasses.replace(
        GateConfig(), wake_names=("Reachy",), wake_aliases=("Richie", "ritchie", "  ", "REGGIE")
    )
    names = merged.all_names
    assert names[0] == "reachy"
    assert set(names) == {"reachy", "richie", "ritchie", "reggie"}  # blanks dropped, lowercased


# ==========================================================================
# the scalar's dynamics
# ==========================================================================


async def test_decay_one_tau_reaches_1_over_e(clock):
    """CARRIED from `test_rest_gate.py::test_decay_one_tau_reaches_1_over_e`."""
    rest = scalar(clock, rest_tau_min=60.0)
    rest.tick()  # establish the base
    clock.advance(3600.0)  # one tau
    rest.tick()
    assert abs(rest.w - math.exp(-1)) < 1e-6


async def test_decay_clock_guard_never_backwards(clock):
    """CARRIED from `test_rest_gate.py::test_decay_clock_guard_never_backwards`."""
    rest = scalar(clock)
    rest.tick()
    rest.tick(clock.now() - 500.0)  # clock jumped back -> dt clamps to 0
    assert rest.w == 1.0


async def test_night_mult_accelerates(clock):
    """CARRIED from `test_rest_gate.py::test_night_mult_accelerates`."""
    rest = scalar(clock, rest_tau_min=60.0, rest_night_mult=2.0, localtime=always_quiet)
    rest.tick()
    clock.advance(3600.0)  # tau halved -> two tau elapsed
    rest.tick()
    assert abs(rest.w - math.exp(-2)) < 1e-6


async def test_wake_resets_and_records_reason(clock):
    """CARRIED from `test_rest_gate.py::test_wake_resets_and_records_reason`."""
    rest = scalar(clock)
    rest.w = 0.1
    rest.wake("presence")
    assert rest.w == 1.0 and rest.resting is False
    assert rest.last_reset_reason == "presence"


async def test_groggy_stamp_only_when_waking_from_sleep(clock):
    """CARRIED from `test_rest_gate.py::test_groggy_stamp_only_when_waking_from_sleep`.

    A wake FROM sleep stamps the grogginess clock (`self_block.py:228-252`,
    "so her first post-sleep response reads sleepy"); a wake while already
    awake does not.
    """
    rest = scalar(clock)
    rest.w = 0.1
    rest._recompute(clock.now())
    rest.wake("name")
    stamped = rest.woke_from_rest_at
    assert stamped == clock.now()

    clock.advance(50.0)
    rest.wake("voice")  # already awake -> must NOT re-stamp
    assert rest.woke_from_rest_at == stamped


async def test_stir_adds_and_clamps(clock):
    """CARRIED from `test_rest_gate.py::test_stir_adds_and_clamps`."""
    rest = scalar(clock, rest_stir=0.15)
    rest.w = 0.05
    rest.stir("speech")
    assert abs(rest.w - 0.20) < 1e-9
    rest.w = 0.95
    rest.stir("speech")
    assert rest.w == 1.0  # clamped


async def test_depth_endpoints_and_ramp(clock):
    """CARRIED from `test_rest_gate.py::test_depth_endpoints_and_ramp`."""
    rest = scalar(clock, rest_drowsy_at=0.35, rest_rest_at=0.15)
    rest.w = 0.80
    assert rest.depth == 0.0  # above drowsy -> fully up
    rest.w = 0.35
    assert rest.depth == 0.0  # ramp start
    rest.w = 0.25
    assert abs(rest.depth - 0.5) < 1e-9  # midpoint
    rest.w = 0.15
    assert rest.depth == 1.0  # ramp end
    rest.w = 0.01
    assert rest.depth == 1.0  # saturates, no overshoot


async def test_resting_hysteresis_no_flap(clock):
    """CARRIED from `test_rest_gate.py::test_resting_hysteresis_no_flap`.

    `rest.py:42`: "resting exits at rest_rest_at + band (stir jitter can't
    flap it)". `HYST_BAND` is 0.06.
    """
    rest = scalar(clock, rest_rest_at=0.15)
    assert HYST_BAND == 0.06
    rest.w = 0.14
    rest._recompute(clock.now())
    assert rest.resting is True
    rest.w = 0.18  # inside the +0.06 band -> still resting
    rest._recompute(clock.now() + 1)
    assert rest.resting is True
    rest.w = 0.22  # past the band -> up
    rest._recompute(clock.now() + 2)
    assert rest.resting is False
    rest.w = 0.18  # re-entry needs < rest_at, not < rest_at + band
    rest._recompute(clock.now() + 3)
    assert rest.resting is False


async def test_disabled_holds_awake(clock):
    """CARRIED from `test_rest_gate.py::test_disabled_holds_awake`.

    `rest.py:147-150`: "knob off => held awake (flipping off wakes it)".
    """
    rest = scalar(clock, rest_mode=MODE_OFF)
    rest.w = 0.1
    rest.resting = True
    rest.tick()
    assert rest.w == 1.0 and rest.resting is False and rest.depth == 0.0


async def test_take_frame_change_gated(clock):
    """CARRIED from `test_rest_gate.py::test_take_frame_change_gated`."""
    rest = scalar(clock)
    f1 = rest.take_frame()
    assert f1 is not None and f1["type"] == "rest"  # first emit always goes out
    clock.advance(1)
    assert rest.take_frame() is None  # unchanged -> gated
    rest.w = 0.20  # depth jumps well past 0.05
    clock.advance(1)
    assert rest.take_frame() is not None
    rest.stir("speech")  # an event forces an emit even at ~the same depth
    clock.advance(1)
    f = rest.take_frame()
    assert f is not None and f["event"] == "stir"


async def test_take_frame_keepalive_while_down(clock):
    """CARRIED from `test_rest_gate.py::test_take_frame_keepalive_while_down`.

    A steady doze re-emits every ~60 s (`rest.py:238-240`, "the KEEPALIVE the
    robot's 5-min staleness fade counts on"); a steady AWAKE state stays
    silent forever.
    """
    rest = scalar(clock)
    rest.w = 0.20  # depth > 0 (drowsy)
    assert rest.take_frame() is not None
    clock.advance(30)
    assert rest.take_frame() is None  # unchanged, inside the keepalive window
    clock.advance(31)
    assert rest.take_frame() is not None  # keepalive

    awake = scalar(clock)  # awake scalar: no keepalives
    assert awake.take_frame() is not None
    clock.advance(3600)
    assert awake.take_frame() is None


async def test_surface_settle_are_overlays_not_state_changes(clock):
    """CARRIED from `test_rest_gate.py::test_surface_settle_are_overlays_not_state_changes`.

    `surface()`/`settle()` emit a body-overlay event but NEVER touch W or
    `resting`, and both are resting-gated.
    """
    rest = scalar(clock)
    rest.w = 0.10
    rest._recompute(clock.now())
    assert rest.resting is True
    w0 = rest.w

    rest.surface("iv")
    assert rest.w == w0 and rest.resting is True  # untouched
    f = rest.take_frame()
    assert f is not None and f["event"] == "surface"

    rest.settle("iv")
    assert rest.w == w0 and rest.resting is True
    clock.advance(1)
    f = rest.take_frame()
    assert f is not None and f["event"] == "settle"

    rest.wake("voice")  # awake -> surface is a no-op (nothing to surface from)
    clock.advance(1)
    rest.take_frame()  # consume the wake event
    rest.surface("iv")
    assert rest._event is None


async def test_persistence_roundtrip(store, clock):
    """CARRIED from `test_rest_gate.py::test_persistence_roundtrip`.

    RE-TARGETED storage: `docs/rules/brain-core.md` section 6, "Persistence",
    port note "re-derive: becomes a store row" -- `state.rest`
    (`docs/contracts/store.md`), not `state/rest.json`. The rule, "survive a
    restart mid-doze", is the assertion.
    """
    rest = scalar(clock)
    rest.w = 0.12
    rest._recompute(clock.now())
    rest.save(store)

    restored = scalar(clock)
    restored.load(store)
    assert abs(restored.w - 0.12) < 1e-3
    assert restored.resting is True


# ==========================================================================
# the engine wiring
# ==========================================================================


async def test_resting_nonname_voice_dropped_and_stirred(store, clock, wall):
    """CARRIED from `test_rest_gate.py::test_resting_nonname_voice_dropped_and_stirred`.

    DROPPED, no run, nothing persisted, W stirred up by `rest_stir` -- and
    still asleep. The last assertion (`state/rest.json` exists) is re-targeted
    onto the `state.rest` row the stir broadcast writes.
    """
    engine, gateway, sink, stack = make_engine(store, clock, wall)
    force_resting(stack)

    _run_id, admission = await engine.submit(Turn(text="pass the salt", trigger="voice"))
    await engine.settle()

    assert admission is Admission.DROPPED
    assert gateway.calls == 0  # the gateway never streamed
    assert turns_of(store) == []  # nothing persisted
    assert abs(stack.rest.w - (0.05 + REST_STIR)) < 1e-9  # stirred up
    assert stack.rest.resting is True  # ... but still asleep
    assert store.get("state", "rest") is not None  # the broadcast path persisted state
    # "Stir on drop pushes a frame" (`engine.py:756-759`, verbatim).
    assert [f for f in sink.of("rest") if f.get("event") == "stir"]


async def test_resting_name_voice_wakes_and_responds(store, clock, wall):
    """CARRIED from `test_rest_gate.py::test_resting_name_voice_wakes_and_responds`."""
    engine, gateway, _sink, stack = make_engine(store, clock, wall)
    force_resting(stack)

    _run_id, admission = await engine.submit(
        Turn(text="hey reachy, what time is it?", trigger="voice")
    )
    await engine.settle()

    assert admission is Admission.RUN_NOW
    assert gateway.calls == 1
    assert stack.rest.w == 1.0 and stack.rest.resting is False


async def test_awake_voice_not_gated(store, clock, wall):
    """CARRIED from `test_rest_gate.py::test_awake_voice_not_gated`."""
    engine, gateway, _sink, _stack = make_engine(store, clock, wall)  # W=1, not resting
    _run_id, admission = await engine.submit(Turn(text="no name needed", trigger="voice"))
    await engine.settle()

    assert admission is Admission.RUN_NOW
    assert gateway.calls == 1


async def test_web_turn_never_gated_and_resets(store, clock, wall):
    """CARRIED from `test_rest_gate.py::test_web_turn_never_gated_and_resets`.

    Web turns are never gated, and a direct interaction resets W fully
    (`docs/rules/brain-core.md` section 6, "Reset tiers", EARLY).
    """
    engine, gateway, _sink, stack = make_engine(store, clock, wall)
    force_resting(stack)

    _run_id, admission = await engine.submit(
        Turn(text="typed message", trigger="web", via="web")
    )
    await engine.settle()

    assert admission is Admission.RUN_NOW
    assert gateway.calls == 1
    assert stack.rest.w == 1.0


async def test_disabled_knob_no_gating(store, clock, wall):
    """CARRIED from `test_rest_gate.py::test_disabled_knob_no_gating`."""
    engine, gateway, _sink, stack = make_engine(store, clock, wall, rest_mode=MODE_OFF)
    stack.rest.w = 0.05
    stack.rest.resting = True  # even if state says resting, knob off -> inert

    _run_id, admission = await engine.submit(Turn(text="no name", trigger="voice"))
    await engine.settle()

    assert admission is Admission.RUN_NOW
    assert gateway.calls == 1


async def test_final_spoken_run_wakes_silent_does_not(store, clock, wall):
    """CARRIED from `test_rest_gate.py::test_final_spoken_run_wakes_silent_does_not`,
    **AND CARRIED AGAIN THROUGH TASK 171, WHICH CHANGED ITS FIRST HALF.**

    LATE reset tier: a run that SPOKE (FINAL) wakes the body; a STAY_SILENT
    decline leaves it asleep (`engine.py:1493-1495`, "SILENT declines never
    wake it"). Proactive triggers skip the early voice/web reset, so this
    isolates the finalize hook.

    **WHAT 171 CHANGED.** This test used to force the body asleep and then
    submit a `proactive` turn, which SPOKE and woke the body -- and that is
    precisely the behaviour RYAN-DECISIONS 67 reverses ("While asleep, it
    shouldn't wake up to act"). A robot-origin turn arriving while the robot
    sleeps is now REFUSED by the rest gate before any run exists, so the old
    first half can no longer reach `_finalize` at all: nothing speaks and the
    body stays asleep. That refusal is asserted in
    `tests/rules/test_rest_asleep.py` for every robot trigger, and the first
    arm here asserts it too, because this is the file whose expectation moved.

    The finalize hook still has its own reachable case and it is driven below:
    the body sinks DURING a run that was admitted awake (the decay is
    continuous and a reply takes seconds), and the FINAL reset snaps `W` back.
    That is the hook's real job -- a robot that fell asleep mid-sentence must
    not be left asleep holding a finished reply.
    """
    #: 171: refused before the run, so the finalize hook is never reached.
    engine, _gateway, _sink, stack = make_engine(store, clock, wall, text="good morning")
    force_resting(stack)
    _run_id, admission = await engine.submit(Turn(text="(wake)", trigger="proactive"))
    await engine.settle()
    assert admission is Admission.DROPPED, "a proactive turn acted while asleep"
    assert stack.rest.resting is True and stack.rest.w == 0.05, (
        "the refused turn moved the sleeper"
    )
    assert stack.asleep_refusals == {"proactive": 1}
    assert turns_of(store) == [], "a refused turn left a history row"

    #: THE HOOK'S REACHABLE CASE: admitted awake, asleep by the time it
    #: finishes. A `web` turn, because its early wake fires on admission and
    #: this must show the LATE reset doing the work -- so the body is sunk
    #: AFTER the submit and the wake that came with it.
    engine2, _g2, _s2, stack2 = make_engine(store, clock, wall, text="good morning")
    _run2, admission2 = await engine2.submit(
        Turn(text="hello", trigger="web", via="web"))
    assert admission2 is Admission.RUN_NOW
    force_resting(stack2)
    await engine2.settle()
    assert stack2.rest.w == 1.0 and stack2.rest.resting is False

    #: And a SILENT decline on the same path never wakes it.
    engine3, _g3, _s3, stack3 = make_engine(store, clock, wall, text="")
    _run3, admission3 = await engine3.submit(
        Turn(text="hello", trigger="web", via="web"))
    assert admission3 is Admission.RUN_NOW
    force_resting(stack3)
    await engine3.settle()
    assert stack3.rest.resting is True  # a silent decline never wakes the body


async def test_presence_gate_runs_before_rest_gate(store, clock, wall):
    """CARRIED from `test_rest_gate.py::test_presence_gate_runs_before_rest_gate`.

    Empty-room speech (TV) is dropped ahead of the rest gate and must NOT stir
    the sleeper (`engine.py:494`: rest "runs AFTER the presence gate so an
    empty-room drop (TV) never stirs"). 643: the drop is the addressing
    decision's `nobody-visible`, which replaced the presence gate.
    """
    store.set(
        "state",
        "room_now",
        {"json": {"ts": wall(), "camera_ok": True, "people": 0, "unknowns": 0}},
        writer="perception.room",
    )
    engine, _gateway, _sink, stack = make_engine(
        store, clock, wall, addressing_mode=MODE_ENFORCE
    )
    force_resting(stack)
    w_before = stack.rest.w

    _run_id, admission = await engine.submit(Turn(text="tv chatter", trigger="voice"))
    await engine.settle()

    assert admission is Admission.DROPPED
    assert stack.rest.w == w_before  # no stir from an empty room


async def test_the_seeded_aliases_are_the_substitution_table(store, clock, wall):
    """RE-DERIVED cross-check, from `test_rest_gate.py::test_decision_matches_fixup_aliases`.

    `docs/rules/voice-gateway.md` section 5 lists the eight substitution
    entries. Seven have the robot's name as their `to`; six of those are the
    seeded aliases and the seventh, `Reggie`, is carried as a canonical spoken
    name in `GateConfig.wake_names` instead (`brain/turn/gates.py:139-157`).
    `Sydney -> Sidney` is neither: its `to` is a person, not the robot. This
    pins the seeded table so a name-gate regression shows up here rather than
    in the field.
    """
    assert set(SEEDED_WAKE_ALIASES) == {
        "Richie",
        "Ritchie",
        "Reachie",
        "Rachine",
        "Ricci",
        "Richia",
    }
    assert "Sydney" not in SEEDED_WAKE_ALIASES
    assert "Sidney" not in SEEDED_WAKE_ALIASES
    assert "Reggie" in GateConfig().wake_names
    # and the merge the gates actually match against carries all of them
    assert {"reachy", "reggie", "richie", "ricci"} <= set(GateConfig().all_names)
