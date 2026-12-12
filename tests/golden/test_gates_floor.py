"""Golden: gate 3, the floor (the group-conversation addressee gate).

Ported from RRRobot `brain/tests/golden/test_floor_gate.py` at commit
`fae7481`.

Disposition of the source file: 32 tests -- 27 carried, 1 re-derived, 4
dropped. Full mapping in `bench/13/golden/dispositions.tsv`.

`turn/floor.py` became `brain.turn.gates`: `floor_score` and `FloorTracker`
kept their names and their constants, `_name_in` became `name_in`, and the
engine's `_floor_gate` became `GateStack._floor`. Three fixture moves, each
named by a port note in `docs/rules/brain-core.md`: the knobs file became
`GateConfig`, `state/room_now.json` and `state/present_set.json` became the
store's one `state.room_now` row (`docs/contracts/store.md`, which folded
`gaze` into it), and the classifier's raw `POST /chat/completions` became the
model gateway's `complete_json` -- so the "golden payload" assertion moves
from an HTTP body to a `JsonRequest`, field for field.
"""

from __future__ import annotations

import asyncio
import dataclasses
import math

import pytest
from brain.gateway import GatewayError, TextDelta
from brain.store import Store
from brain.turn import Admission, ManualClock, RunEngine, Turn
from brain.turn.gates import (
    FLOOR_CLASSIFY_MAX_TOKENS,
    FLOOR_CLASSIFY_PRIORITY,
    FLOOR_CLASSIFY_SYS,
    FLOOR_MARGIN_HI,
    FLOOR_OBSERVE_WINDOW_S,
    FLOOR_TAU_E_S,
    FLOOR_THETA_MAX,
    MODE_ENFORCE,
    MODE_OFF,
    FloorTracker,
    GateConfig,
    GateStack,
    floor_score,
    n_present_from,
    name_in,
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
    """The provider half of RRRobot's `_Prov` and the classifier half of its
    `_post_stub`, in one object: `stream_turn` for the run, `complete_json`
    for the floor verdict."""

    def __init__(self, text: str = "hi", *, verdict: str | None = None,
                 error: Exception | None = None, delay_s: float = 0.0) -> None:
        self.calls = 0
        self.text = text
        self.verdict = verdict
        self.error = error
        self.delay_s = delay_s
        self.classify_calls: list[object] = []
        self.gate: asyncio.Event | None = None

    def stream_turn(self, request):
        self.calls += 1
        return self._run()

    async def _run(self):
        if self.gate is not None:
            await self.gate.wait()
        if self.text:
            yield TextDelta(text=self.text)

    async def complete_json(self, request):
        self.classify_calls.append(request)
        if self.delay_s:
            await asyncio.sleep(self.delay_s)
        if self.error is not None:
            raise self.error
        return {"verdict": self.verdict}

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


def write_room(store, wall, *, n_people=2, unknowns=0, gaze=None, names=None, ts=None):
    """RRRobot's `_room()` and `_present_set()`, folded into the one contract row."""
    room = {
        "ts": wall() if ts is None else ts,
        "camera_ok": True,
        "people": n_people,
        "unknowns": unknowns,
    }
    if gaze is not None:
        room["gaze"] = gaze
    if names is not None:
        room["names"] = names
    store.set("state", "room_now", {"json": room}, writer="perception.room")


def make_engine(store, clock, wall, *, gateway=None, **knobs):
    """RRRobot's `_engine(tmp_path, text, **knobs)`, floor enforcing."""
    knobs.setdefault("rest_mode", MODE_OFF)
    knobs.setdefault("floor_mode", MODE_ENFORCE)
    knobs.setdefault("wake_names", NAMES)
    knobs.setdefault("wake_aliases", ())
    knobs.setdefault("floor_classifier", False)  # RRRobot's "no set_cortex" default
    #: TASK 228: THIS HARNESS IS ABOUT ANOTHER GATE, so it pins the
    #: addressing gate OFF rather than inheriting the live default, which is
    #: `enforce`. 195's lesson in one line: an arm that drives a
    #: mode-selected feature pins its mode, or its coverage is a property of
    #: whatever the tree currently defaults to.
    knobs.setdefault("addressing_mode", MODE_OFF)
    gateway = gateway or ScriptedGateway()
    stack = GateStack(
        config=dataclasses.replace(GateConfig(), **knobs),
        store=store,
        gateway=gateway,
        clock=clock,
        wall_clock=wall,
    )
    sink = Sink()
    engine = RunEngine(
        store=store, gateway=gateway, broadcast=sink, clock=clock, gate=stack
    )
    return engine, gateway, sink, stack


def turns_of(store, session_id: str = "reachy") -> list[dict]:
    return store.query("turns", where={"session_id": session_id}, order="id asc")


# ==========================================================================
# floor_score: the pure gradient
# ==========================================================================


async def test_score_name_bypass():
    """CARRIED from `test_floor_gate.py::test_score_name_bypass`.

    The name clears ANY bar, whatever the room is doing.
    """
    s = floor_score(name_hit=True, n_present=5, n_speakers=4, engagement=0.0, gaze=False,
                    theta0=0.35)
    assert (s.a, s.theta, s.margin, s.name_hit, s.solo) == (1.0, 0.0, 1.0, True, False)


async def test_score_solo_flagged():
    """CARRIED from `test_floor_gate.py::test_score_solo_flagged`.

    An empty/failed presence read degrades to 0 -> still solo-shaped
    (fail-open respond).
    """
    assert floor_score(name_hit=False, n_present=1, n_speakers=1, engagement=0.0,
                       gaze=False, theta0=0.35).solo is True
    assert floor_score(name_hit=False, n_present=0, n_speakers=1, engagement=0.0,
                       gaze=False, theta0=0.35).solo is True


async def test_score_engaged_group_positive_margin():
    """CARRIED from `test_floor_gate.py::test_score_engaged_group_positive_margin`."""
    s = floor_score(name_hit=False, n_present=2, n_speakers=1, engagement=1.0, gaze=True,
                    theta0=0.35)
    assert s.margin > FLOOR_MARGIN_HI


async def test_score_cold_group_negative_margin():
    """CARRIED from `test_floor_gate.py::test_score_cold_group_negative_margin`."""
    s = floor_score(name_hit=False, n_present=3, n_speakers=2, engagement=0.0, gaze=False,
                    theta0=0.35)
    assert s.margin < 0


async def test_score_n_speakers_raises_bar_flips_marginal():
    """CARRIED from `test_floor_gate.py::test_score_n_speakers_raises_bar_flips_marginal`.

    The SAME evidence clears a quiet room's bar but not a busy one's --
    gradient, not a mode flip.
    """
    quiet = floor_score(name_hit=False, n_present=2, n_speakers=1, engagement=0.95, gaze=False,
                        theta0=0.35)
    busy = floor_score(name_hit=False, n_present=2, n_speakers=3, engagement=0.95, gaze=False,
                       theta0=0.35)
    assert quiet.margin >= FLOOR_MARGIN_HI > busy.margin


async def test_score_theta_soft_saturates_never_exceeds_max():
    """CARRIED from `test_floor_gate.py::test_score_theta_soft_saturates_never_exceeds_max`.

    tanh: theta rises monotonically with load and approaches -- never passes --
    `FLOOR_THETA_MAX`.
    """
    mid = floor_score(name_hit=False, n_present=8, n_speakers=8, engagement=0.0, gaze=False,
                      theta0=0.35)
    mob = floor_score(name_hit=False, n_present=50, n_speakers=50, engagement=0.0, gaze=False,
                      theta0=0.35)
    assert 0.85 < mid.theta < FLOOR_THETA_MAX
    assert mid.theta < mob.theta <= FLOOR_THETA_MAX


async def test_name_word_boundary_matcher():
    """CARRIED from `test_floor_gate.py::test_name_word_boundary_matcher`."""
    assert name_in("hey Reachy, thoughts?", ["reachy"])
    assert not name_in("that sermon was preachy", ["reachy"])  # no substring hits
    assert not name_in("reachyness intensifies", ["reachy"])
    assert name_in("ok richie?", ["reachy", "richie"])  # fixup aliases ride the same list
    assert not name_in("", ["reachy"]) and not name_in("hi", [])


# ==========================================================================
# FloorTracker
# ==========================================================================


async def test_tracker_observe_window_and_prune():
    """CARRIED from `test_floor_gate.py::test_tracker_observe_window_and_prune`."""
    t = FloorTracker()
    t0 = 1_000_000.0
    t.observe("ryan", t0)
    t.observe("guest", t0 + 10)
    assert t.n_speakers(t0 + 10) == 2
    assert t.n_speakers(t0 + 50) == 1  # ryan aged out (50 > 45), guest still in (40)
    assert t.n_speakers(t0 + 100) == 0
    t.observe("late", t0 + 4 * FLOOR_OBSERVE_WINDOW_S + 11)  # prune past 4x window
    assert set(t._heard) == {"late"}


async def test_tracker_engagement_keying_and_decay():
    """CARRIED from `test_floor_gate.py::test_tracker_engagement_keying_and_decay`."""
    t = FloorTracker()
    t0 = 1_000_000.0
    assert t.engagement("ryan", t0) == 0.0  # never engaged -> no credit
    t.engaged("ryan", t0)
    assert t.engagement("ryan", t0) == 1.0
    assert t.engagement("guest", t0) == 0.0  # a DIFFERENT speaker gets no credit
    assert t.engagement(None, t0) == 0.0
    assert abs(t.engagement("ryan", t0 + FLOOR_TAU_E_S) - math.exp(-1)) < 1e-9


async def test_tracker_knob_default_and_theta0():
    """RE-DERIVED from `test_floor_gate.py::test_tracker_knob_defaults_off`.

    Decision: `docs/rules/brain-core.md` section 3, "**Floor gate** enable",
    port note "re-derive: **the plan makes the gate a rule, so default ON, or
    drop the knob**", and discrepancy D4. The knob became the three-way mode
    of task 11 Part B, whose default is `shadow` (log, admit) rather than
    RRRobot's dark `False`; `theta0` stayed a knob at 0.35, which is the half
    of this test that is carried unchanged.
    """
    assert GateConfig().floor_mode == "shadow"
    assert GateConfig().floor_theta0 == 0.35
    assert dataclasses.replace(GateConfig(), floor_theta0=0.5).floor_theta0 == 0.5


# ==========================================================================
# the engine wiring
# ==========================================================================


async def test_knob_off_clean_bypass(store, clock, wall):
    """CARRIED from `test_floor_gate.py::test_knob_off_clean_bypass`.

    Gate off -> PASS before ANY signal read: the turn proceeds and nothing was
    observed.
    """
    engine, gateway, _sink, stack = make_engine(store, clock, wall, floor_mode=MODE_OFF)
    write_room(store, wall, n_people=2)
    _run_id, admission = await engine.submit(
        Turn(text="no name here", trigger="voice", speaker="speaker_1")
    )
    await engine.settle()

    assert admission is Admission.RUN_NOW
    assert gateway.calls == 1
    assert stack.floor._heard == {}  # the bypass exits before observe()


async def test_solo_room_responds(store, clock, wall):
    """CARRIED from `test_floor_gate.py::test_solo_room_responds`."""
    engine, gateway, _sink, _stack = make_engine(store, clock, wall)
    write_room(store, wall, n_people=1)
    _run_id, admission = await engine.submit(
        Turn(text="what time is it", trigger="voice", speaker="speaker_0")
    )
    await engine.settle()

    assert admission is Admission.RUN_NOW
    assert gateway.calls == 1


async def test_group_crosstalk_dropped_overheard_and_stirred(store, clock, wall):
    """CARRIED from `test_floor_gate.py::test_group_crosstalk_dropped_overheard_and_stirred`.

    The headline AMBIENT path: 2 people, no name, no engagement -> DROPPED (no
    run, no row), the line lands in the overheard ring, and a drowsy body is
    STIRRED light (C4) -- NOT woken (the gate runs before the early rest wake,
    so W gets the stir bump, never the reset to 1).

    RRRobot mirrored the ring to `state/overheard.jsonl`; the port note on
    that rule is "re-derive storage; keep the rule", and
    `brain/turn/gates.py:822-824` keeps the deque and drops the file, so the
    assertion is on the ring.
    """
    engine, gateway, _sink, stack = make_engine(
        store, clock, wall, rest_mode=MODE_ENFORCE
    )
    write_room(store, wall, n_people=2)
    stack.rest.w = 0.30  # drowsy (depth > 0) but not resting
    stack.rest._recompute(clock.now())
    assert stack.rest.resting is False

    _run_id, admission = await engine.submit(
        Turn(text="did you see the game last night", trigger="voice", speaker="speaker_1")
    )
    await engine.settle()

    assert admission is Admission.DROPPED
    assert gateway.calls == 0  # no run
    assert turns_of(store) == []  # no row
    assert any("did you see the game" in e["text"] for e in stack.floor.overheard)
    assert abs(stack.rest.w - 0.45) < 1e-9  # stirred by rest_stir (0.15), not woken to 1.0


async def test_group_name_responds(store, clock, wall):
    """CARRIED from `test_floor_gate.py::test_group_name_responds`."""
    engine, gateway, _sink, _stack = make_engine(store, clock, wall)
    write_room(store, wall, n_people=3)
    _run_id, admission = await engine.submit(
        Turn(text="reachy, what do you think?", trigger="voice", speaker="speaker_2")
    )
    await engine.settle()

    assert admission is Admission.RUN_NOW
    assert gateway.calls == 1


async def test_group_engaged_speaker_responds(store, clock, wall):
    """CARRIED from `test_floor_gate.py::test_group_engaged_speaker_responds`.

    Follow-up window: the person the robot JUST answered stays above the bar.
    """
    engine, gateway, _sink, stack = make_engine(store, clock, wall)
    write_room(store, wall, n_people=2)
    stack.floor.engaged("speaker_1", clock.now())  # the robot just spoke to them

    _run_id, admission = await engine.submit(
        Turn(text="and what about tomorrow", trigger="voice", speaker="speaker_1")
    )
    await engine.settle()

    assert admission is Admission.RUN_NOW
    assert gateway.calls == 1


async def test_group_gaze_flips_to_respond(store, clock, wall):
    """CARRIED from `test_floor_gate.py::test_group_gaze_flips_to_respond`.

    Someone looking at the robot while speaking clears a 2-person bar with no
    name and no engagement (the strongest addressee cue; aggregate fallback
    for the unbound speaker).
    """
    engine, gateway, _sink, _stack = make_engine(store, clock, wall)
    write_room(store, wall, n_people=2, gaze={"ryan": wall()})
    _run_id, admission = await engine.submit(
        Turn(text="so what do you think about that", trigger="voice", speaker="speaker_1")
    )
    await engine.settle()

    assert admission is Admission.RUN_NOW
    assert gateway.calls == 1


async def test_midreply_margin_only_no_classifier(store, clock, wall):
    """CARRIED from `test_floor_gate.py::test_midreply_margin_only_no_classifier`.

    Mid-reply the classifier NEVER fires (`engine.py:700-705`, "#29"): no call
    while the robot is busy; idle, the one-shot fires exactly once.
    """
    gateway = ScriptedGateway(verdict="SILENT")
    engine, _g, _sink, stack = make_engine(
        store, clock, wall, gateway=gateway, floor_classifier=True
    )
    write_room(store, wall, n_people=2)
    gateway.gate = asyncio.Event()  # hold run 1 mid-stream (robot busy)

    _r1, a1 = await engine.submit(
        Turn(text="reachy, tell me a story", trigger="voice", speaker="speaker_0")
    )
    assert a1 is Admission.RUN_NOW
    await asyncio.sleep(0)  # let it reach the gateway (active run)

    _r2, a2 = await engine.submit(
        Turn(text="anyway as I was saying to you", trigger="voice", speaker="speaker_1")
    )
    assert a2 is Admission.DROPPED
    assert gateway.classify_calls == []  # busy -> margin only, no classify

    gateway.gate.set()
    await engine.settle()

    _r3, a3 = await engine.submit(
        Turn(text="more crosstalk between us", trigger="voice", speaker="speaker_1")
    )
    assert a3 is Admission.DROPPED
    assert len(gateway.classify_calls) == 1  # idle -> one call (SILENT -> still ambient)


async def test_classifier_respond_admits_would_be_ambient_and_golden_payload(store, clock, wall):
    """CARRIED from `test_floor_gate.py`,
    `::test_classifier_respond_admits_would_be_ambient_and_golden_payload`.

    A RESPOND verdict admits a group turn the margin would have dropped -- and
    the outbound request is the golden shape (thinking off -- the cortex trap
    -- priority 1, temperature 0, max_tokens 24, a 1.0 s deadline, the fixed
    system prompt, the quoted utterance in the user block).

    RE-TARGETED transport: the call is `complete_json` on the model gateway
    rather than a raw `POST /chat/completions`
    (`brain/turn/gates.py:262-273`), so `enable_thinking: false` in the
    chat-template kwargs is `JsonRequest.thinking is False` and the one-word
    reply is a one-key schema. Every other field is asserted as it was.
    """
    gateway = ScriptedGateway(verdict="RESPOND")
    engine, _g, _sink, _stack = make_engine(
        store, clock, wall, gateway=gateway, floor_classifier=True
    )
    write_room(store, wall, n_people=2, names=["p0", "p1"])

    _run_id, admission = await engine.submit(
        Turn(text="should we ask the robot about it", trigger="voice", speaker="speaker_1")
    )
    await engine.settle()

    assert admission is Admission.RUN_NOW  # the margin was below the bar; the verdict flipped it
    assert len(gateway.classify_calls) == 1
    request = gateway.classify_calls[0]
    assert request.thinking is False
    assert request.priority == FLOOR_CLASSIFY_PRIORITY == 1
    assert request.temperature == 0.0
    assert request.max_tokens == FLOOR_CLASSIFY_MAX_TOKENS == 24
    assert request.tier == "b"
    assert request.deadline_s == 1.0

    sys_p = request.messages[0]["content"]
    user_p = request.messages[1]["content"]
    assert sys_p == FLOOR_CLASSIFY_SYS
    #: BRIEF 971: renamed Runa; the former name is named once, as former.
    assert sys_p.startswith("You decide whether a robot named Runa")
    assert '"should we ask the robot about it"' in user_p
    assert "People present: p0, p1" in user_p  # names from the room row, not the bare count
    assert "Distinct voices in this exchange: 1" in user_p
    assert "Someone looking at Runa: no" in user_p
    assert "has not spoken to anyone recently" in user_p


async def test_classifier_silent_drops_would_be_margin_pass(store, clock, wall):
    """CARRIED from `test_floor_gate.py::test_classifier_silent_drops_would_be_margin_pass`.

    A SILENT verdict drops a turn the margin would have PASSED (an engaged
    speaker) -- the semantic read outranks the deterministic one when the
    robot is idle (`docs/rules/brain-core.md` section 3, "Verdict
    precedence", and discrepancy D3).
    """
    gateway = ScriptedGateway(verdict="SILENT")
    engine, _g, _sink, stack = make_engine(
        store, clock, wall, gateway=gateway, floor_classifier=True
    )
    write_room(store, wall, n_people=2)
    stack.floor.engaged("speaker_1", clock.now())  # margin would pass

    _run_id, admission = await engine.submit(
        Turn(text="and then she told me the rest of it", trigger="voice", speaker="speaker_1")
    )
    await engine.settle()

    assert admission is Admission.DROPPED
    assert gateway.calls == 0


async def test_classifier_acknowledge_folds_to_ambient(store, clock, wall):
    """CARRIED from `test_floor_gate.py::test_classifier_acknowledge_folds_to_ambient`.

    ACKNOWLEDGE folds to AMBIENT (the cue was cut for v1): dropped, even on a
    would-pass margin.
    """
    gateway = ScriptedGateway(verdict="ACKNOWLEDGE")
    engine, _g, _sink, stack = make_engine(
        store, clock, wall, gateway=gateway, floor_classifier=True
    )
    write_room(store, wall, n_people=2)
    stack.floor.engaged("speaker_1", clock.now())

    _run_id, admission = await engine.submit(
        Turn(text="the robot did that yesterday too", trigger="voice", speaker="speaker_1")
    )
    await engine.settle()

    assert admission is Admission.DROPPED
    assert gateway.calls == 0


async def test_classifier_failure_falls_back_to_margin_drop_direction(store, clock, wall):
    """CARRIED from `test_floor_gate.py`,
    `::test_classifier_failure_falls_back_to_margin_drop_direction`.

    Transport failure / garbage verdict -> fail-open None -> the margin path
    EXACTLY (below-bar drops).
    """
    gateway = ScriptedGateway(error=GatewayError("tier b down"))
    engine, _g, _sink, _stack = make_engine(
        store, clock, wall, gateway=gateway, floor_classifier=True
    )
    write_room(store, wall, n_people=2)

    _r1, a1 = await engine.submit(
        Turn(text="anyway the weather turned", trigger="voice", speaker="speaker_1")
    )
    assert a1 is Admission.DROPPED  # the margin governs

    gateway.error = None
    gateway.verdict = "MAYBE"  # unparseable one-word -> None -> margin
    _r2, a2 = await engine.submit(
        Turn(text="and the tide was out", trigger="voice", speaker="speaker_1")
    )
    assert a2 is Admission.DROPPED
    await engine.settle()
    assert gateway.calls == 0


async def test_classifier_failure_falls_back_to_margin_pass_direction(store, clock, wall):
    """CARRIED from `test_floor_gate.py`,
    `::test_classifier_failure_falls_back_to_margin_pass_direction`.

    The same fail-open in the OTHER direction: an engaged speaker still passes
    on margin when the tier is down -- the classifier can never mute what the
    deterministic layer admits.
    """
    gateway = ScriptedGateway(error=GatewayError("tier b down"))
    engine, _g, _sink, stack = make_engine(
        store, clock, wall, gateway=gateway, floor_classifier=True
    )
    write_room(store, wall, n_people=2)
    stack.floor.engaged("speaker_1", clock.now())

    _run_id, admission = await engine.submit(
        Turn(text="so could you check it after all", trigger="voice", speaker="speaker_1")
    )
    await engine.settle()

    assert admission is Admission.RUN_NOW
    assert gateway.calls == 1


async def test_classifier_never_called_on_name_or_solo(store, clock, wall):
    """CARRIED from `test_floor_gate.py::test_classifier_never_called_on_name_or_solo`.

    Name/solo bypass upstream: the classifier is never consulted (the
    zero-latency contract).
    """
    gateway = ScriptedGateway(verdict="SILENT")  # would drop if it were ever consulted
    engine, _g, _sink, _stack = make_engine(
        store, clock, wall, gateway=gateway, floor_classifier=True
    )
    write_room(store, wall, n_people=3)
    _r1, a1 = await engine.submit(
        Turn(text="reachy, what's the plan?", trigger="voice", speaker="speaker_0")
    )
    assert a1 is Admission.RUN_NOW
    await engine.settle()

    write_room(store, wall, n_people=1)
    _r2, a2 = await engine.submit(
        Turn(text="no name needed here", trigger="voice", speaker="speaker_0")
    )
    assert a2 is Admission.RUN_NOW
    await engine.settle()

    assert gateway.classify_calls == []  # neither turn reached the classifier


async def test_classifier_unconfigured_margin_governs(store, clock, wall):
    """CARRIED from `test_floor_gate.py::test_classifier_unconfigured_margin_governs`.

    No classifier configured -> `_classify` returns None before any call:
    the margin governs both directions and the seam is never touched.
    """
    gateway = ScriptedGateway(verdict="RESPOND")  # would ADMIT if it were ever reached
    engine, _g, _sink, stack = make_engine(
        store, clock, wall, gateway=gateway, floor_classifier=False
    )
    write_room(store, wall, n_people=2)

    _r1, a1 = await engine.submit(
        Turn(text="cold group cross-talk line", trigger="voice", speaker="speaker_1")
    )
    assert a1 is Admission.DROPPED  # the margin governs

    stack.floor.engaged("speaker_1", clock.now())
    _r2, a2 = await engine.submit(
        Turn(text="follow-up from the same person", trigger="voice", speaker="speaker_1")
    )
    assert a2 is Admission.RUN_NOW  # the margin governs the pass direction too
    await engine.settle()
    assert gateway.classify_calls == []


async def test_classifier_deadline_falls_back_to_the_margin(store, clock, wall):
    """CARRIED from `test_floor_gate.py`'s fail-open family (the 1.0 s deadline half).

    `docs/rules/brain-core.md` section 3, "Classifier deadline": 1.0 s,
    fail-open `None` -> margin path. The stub sleeps past a shortened deadline;
    the real one is asserted as the default so the constant is still pinned.
    """
    assert GateConfig().floor_deadline_s == 1.0
    gateway = ScriptedGateway(verdict="RESPOND", delay_s=0.2)
    engine, _g, _sink, _stack = make_engine(
        store, clock, wall, gateway=gateway, floor_classifier=True, floor_deadline_s=0.02
    )
    write_room(store, wall, n_people=2)

    _run_id, admission = await engine.submit(
        Turn(text="a line the verdict would have admitted", trigger="voice", speaker="speaker_1")
    )
    assert admission is Admission.DROPPED  # late verdict -> None -> margin
    await engine.settle()


async def test_engagement_marked_on_final_only(store, clock, wall):
    """CARRIED from `test_floor_gate.py::test_engagement_marked_on_final_only`.

    The finalize hook keys engagement ONLY off a run that SPOKE (FINAL): a
    decline earns no follow-up credit, and an aborted run never re-keys it
    (`engine.py:1483-1490`).
    """
    engine, gateway, _sink, stack = make_engine(store, clock, wall)
    write_room(store, wall, n_people=1)  # solo -> the floor passes
    gateway.text = ""  # a silent turn

    await engine.submit(Turn(text="hmm", trigger="voice", speaker="speaker_0"))
    await engine.settle()
    assert stack.floor.engaged_with is None  # a decline is not an exchange

    gateway.text = "sure thing"
    await engine.submit(Turn(text="ok now answer", trigger="voice", speaker="speaker_0"))
    await engine.settle()
    assert stack.floor.engaged_with == "speaker_0"  # a spoken exchange keys it

    gateway.gate = asyncio.Event()  # hold run 3, then abort it
    run3, _ = await engine.submit(
        Turn(text="one more thing", trigger="voice", speaker="speaker_1")
    )
    await asyncio.sleep(0)
    await engine.abort("reachy", run3, reason="user")
    gateway.gate.set()
    await engine.settle()
    assert stack.floor.engaged_with == "speaker_0"  # ABORTED never re-keys engagement


async def test_supersede_resend_never_regated(store, clock, wall):
    """CARRIED from `test_floor_gate.py::test_supersede_resend_never_regated`.

    A merge/redirect resend (`supersedes_run_id` set) continues an
    ALREADY-ADMITTED exchange -- the floor never re-gates it. The bypass exits
    before `observe()`, so the resend leaves no floor side effects either.
    """
    engine, gateway, _sink, stack = make_engine(store, clock, wall)
    write_room(store, wall, n_people=2)  # a group where this bare line WOULD drop...

    _run_id, admission = await engine.submit(
        Turn(
            text="I want to test. The bargain logic.",
            trigger="voice",
            speaker="speaker_1",
            supersedes_run_id="r_fragment1",
        )
    )
    await engine.settle()

    assert admission is Admission.RUN_NOW  # ...but the chain admits
    assert gateway.calls == 1
    assert stack.floor._heard == {}  # the bypass exits before observe -> no side effects


async def test_failopen_corrupt_room_row(store, clock, wall):
    """CARRIED from `test_floor_gate.py::test_failopen_corrupt_room_now`.

    A corrupt room snapshot degrades to `n_present=1` -> solo -> respond
    (fail-open, never deafen).
    """
    engine, gateway, _sink, _stack = make_engine(store, clock, wall)
    store.set("state", "room_now", {"json": "{not json"}, writer="perception.room")

    _run_id, admission = await engine.submit(
        Turn(text="crosstalk-ish words", trigger="voice", speaker="speaker_1")
    )
    await engine.settle()

    assert admission is Admission.RUN_NOW
    assert gateway.calls == 1


async def test_room_people_count_stale_and_fresh(wall):
    """CARRIED from `test_floor_gate.py::test_room_people_count_stale_and_fresh`."""
    stale = {"ts": wall() - 300, "camera_ok": True, "people": 4, "unknowns": 0}
    assert n_present_from(stale, wall(), fresh_s=90.0) == 1  # stale -> solo fail-open
    fresh = {"ts": wall(), "camera_ok": True, "people": 2, "unknown_count": 1}
    assert n_present_from(fresh, wall(), fresh_s=90.0) == 3  # people + unknowns
