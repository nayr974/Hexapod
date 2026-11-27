"""The three gates and structural silence, against `docs/rules/brain-core.md`.

Task 11 Part B: "Tests: `tests/rules/test_gates.py`, table-driven from the
rules doc's constants, plus the classifier deadline with a slow stub."

Same shape as `tests/rules/test_run_engine.py`: the store is a real SQLite
file in `tmp_path` (so `runs.gate` and the `ledger` rows are asserted against
the real schema), the gateway is a stub, the broadcast sink is a list, and
time is `brain.turn.ManualClock` plus a wall clock the test moves by hand --
two clocks, because the rest decay and the floor windows are durations on a
monotonic base while `state.room_now.ts` is wall time another process wrote.

Every case names the rules-doc row or the RRRobot line that fixed it, so a
constant that changes has one place to look. The one test that really sleeps
is the classifier deadline, which is the point of it.
"""

from __future__ import annotations

import asyncio
import dataclasses
import math
import time

import pytest
from brain.context.emotion_tags import parse_reply
from brain.gateway import TierUnavailable
from brain.store import Store
from brain.turn import Admission, ManualClock, RunEngine, RunState, Turn
from brain.turn.gates import (
    FLOOR_GAZE_WINDOW_S,
    FLOOR_MARGIN_HI,
    FLOOR_TAU_E_S,
    FLOOR_THETA_MAX,
    FLOOR_W_E,
    FLOOR_W_GAZE,
    FLOOR_W_PRESENT,
    FLOOR_W_SPEAKERS,
    HEAD_HOLD_MAX_CHARS,
    HYST_BAND,
    MODE_ENFORCE,
    MODE_OFF,
    MODE_SHADOW,
    REST_DROWSY_AT,
    REST_REST_AT,
    REST_STIR,
    REST_TAU_MIN,
    SILENT_SENTINEL,
    VOICE_PRESENCE_FRESH_S,
    VOICE_PRESENCE_GRACE_S,
    FloorTracker,
    GateConfig,
    GateStack,
    RestScalar,
    SilenceHold,
    classify_head,
    contains_sentinel,
    floor_score,
    gaze_on_robot,
    is_quiet,
    n_present_from,
    name_in,
    parse_verdict,
    presence_decision,
    rest_gate_decision,
    strip_lead,
)

pytestmark = pytest.mark.asyncio


# --------------------------------------------------------------------------
# doubles and fixtures
# --------------------------------------------------------------------------


class WallClock:
    """UTC seconds a test moves by hand, for `state.room_now.ts` only."""

    def __init__(self, start: float = 1_700_000_000.0) -> None:
        self.t = float(start)

    def __call__(self) -> float:
        return self.t

    def advance(self, seconds: float) -> None:
        self.t += float(seconds)


class ClassifierGateway:
    """A `complete_json` stand-in for the floor classifier.

    `verdict` is the value it answers with, `error` an exception it raises,
    and `delay_s` a real sleep -- the "slow stub" the brief asks for, since
    `asyncio.wait_for` runs on the loop's clock and not on `ManualClock`.
    """

    def __init__(
        self,
        verdict: str | None = "RESPOND",
        *,
        error: Exception | None = None,
        delay_s: float = 0.0,
        payload: object = None,
    ) -> None:
        self.verdict = verdict
        self.error = error
        self.delay_s = delay_s
        self.payload = payload
        self.calls: list[object] = []

    async def complete_json(self, request):
        self.calls.append(request)
        if self.delay_s:
            await asyncio.sleep(self.delay_s)
        if self.error is not None:
            raise self.error
        if self.payload is not None:
            return self.payload
        return {"verdict": self.verdict}


class Sink:
    def __init__(self) -> None:
        self.frames: list[tuple[str, dict]] = []

    def __call__(self, session_id: str, frame: dict) -> None:
        self.frames.append((session_id, dict(frame)))

    def types(self) -> list[str]:
        return [f["type"] for _, f in self.frames]

    def of(self, kind: str) -> list[dict]:
        return [f for _, f in self.frames if f["type"] == kind]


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


def write_room(store, wall, **fields) -> dict:
    """The `state.room_now` row of `docs/contracts/store.md`, task 11 Part B."""
    room = {"ts": wall(), "camera_ok": True, "people": 0, "unknowns": 0}
    room.update(fields)
    store.set("state", "room_now", {"json": room}, writer="perception.room")
    return room


def make_stack(store, clock, wall, gateway=None, **knobs) -> GateStack:
    #: TASK 228: THIS HARNESS IS ABOUT ANOTHER GATE, so it pins the
    #: addressing gate OFF rather than inheriting the live default, which is
    #: `enforce`. 195's lesson in one line: an arm that drives a
    #: mode-selected feature pins its mode, or its coverage is a property of
    #: whatever the tree currently defaults to.
    knobs.setdefault("addressing_mode", MODE_OFF)
    return GateStack(
        config=dataclasses.replace(GateConfig(), **knobs),
        store=store,
        gateway=gateway,
        clock=clock,
        wall_clock=wall,
    )


# ==========================================================================
# 1. gate 1: the voice-presence gate
# ==========================================================================


@dataclasses.dataclass
class PresenceCase:
    name: str
    room: dict | None
    age_s: float
    respond: bool
    reason: str
    with_ts: bool = True


#: Rules 3, "**Presence gate** decision": "drop only when snapshot is fresh
#: AND `camera_ok` AND zero people AND zero unknowns; respond on
#: no-perception, daemon-stale, camera-dark, present" (`engine.py:79-104`).
PRESENCE_CASES = [
    PresenceCase("no row at all", None, 0.0, True, "no-perception"),
    PresenceCase("payload is not a mapping", "nope", 0.0, True, "no-perception"),
    PresenceCase("no ts", {"camera_ok": True, "people": 0, "unknowns": 0}, 0.0, True,
                 "no-perception", with_ts=False),
    PresenceCase("unparseable ts", {"ts": "soon", "camera_ok": True}, 0.0, True, "no-perception"),
    PresenceCase("stale past the 60 s window", {"camera_ok": True, "people": 0, "unknowns": 0},
                 VOICE_PRESENCE_FRESH_S + 1.0, True, "daemon-stale"),
    PresenceCase("camera dark", {"camera_ok": False, "people": 0, "unknowns": 0}, 0.0, True,
                 "camera-dark"),
    PresenceCase("one person", {"camera_ok": True, "people": 1, "unknowns": 0}, 0.0, True,
                 "present"),
    PresenceCase("one unknown", {"camera_ok": True, "people": 0, "unknowns": 1}, 0.0, True,
                 "present"),
    PresenceCase("roster as a list (RRRobot's shape)",
                 {"camera_ok": True, "people": ["ryan"], "unknowns": 0}, 0.0, True, "present"),
    PresenceCase("unknown_count, RRRobot's spelling",
                 {"camera_ok": True, "people": 0, "unknown_count": 2}, 0.0, True, "present"),
    PresenceCase("fresh, camera ok, empty", {"camera_ok": True, "people": 0, "unknowns": 0},
                 0.0, False, "nobody-visible"),
    PresenceCase("just inside the window", {"camera_ok": True, "people": 0, "unknowns": 0},
                 VOICE_PRESENCE_FRESH_S - 1.0, False, "nobody-visible"),
]


@pytest.mark.parametrize("case", PRESENCE_CASES, ids=lambda c: c.name)
async def test_presence_decision_table(case, wall):
    """The pure decision, `engine.py:91-121`: respond on everything except a
    fresh, camera-reachable snapshot that shows nobody."""
    room = case.room
    if isinstance(room, dict) and case.with_ts:
        room = {"ts": wall() - case.age_s, **room}
    respond, reason = presence_decision(room, wall(), fresh_s=VOICE_PRESENCE_FRESH_S)
    assert (respond, reason) == (case.respond, case.reason)


async def test_presence_grace_holds_a_live_conversation_through_a_stale_empty_sample(
    store, clock, wall
):
    """`engine.py:469-479`: occupancy is committed-tracks-only on a write
    throttle, so "one stale sample must never deafen a live conversation
    (07-04: 10 drops, silent to a room of guests all evening)". 643: the
    grace is the addressing decision's now -- inside it an empty sample is
    not "nobody in view"; past it only the name is answered."""
    stack = make_stack(store, clock, wall, rest_mode=MODE_OFF, floor_mode=MODE_OFF,
                       addressing_mode=MODE_ENFORCE)
    write_room(store, wall, people=1)
    assert (await stack.decide(Turn(text="Reachy, hi"))).admit, "someone is visible"

    write_room(store, wall, people=0)
    wall.advance(VOICE_PRESENCE_GRACE_S - 1.0)
    write_room(store, wall, people=0)
    decision = await stack.decide(Turn(text="still here"))
    assert decision.admit
    assert decision.which == "addressing:open"

    wall.advance(2.0)
    write_room(store, wall, people=0)
    decision = await stack.decide(Turn(text="anyone?"))
    assert not decision.admit
    assert decision.which == "addressing:nobody-visible"


async def test_there_is_no_presence_knob_and_no_second_enforcing_gate(store, clock, wall):
    """643 (decision 243): the presence gate's `off | shadow | enforce` knob
    is gone. `enforce` refused every voice turn in an empty room, the name
    too -- a second enforcing gate beside addressing -- and `shadow` only
    recorded what the addressing row now says. An env that still sets it
    changes nothing: in an empty room the name is answered."""
    cfg = GateConfig.from_env({"BRAIN_GATE_PRESENCE": "enforce"})
    assert not hasattr(cfg, "presence_mode")
    stack = GateStack(config=dataclasses.replace(cfg, rest_mode=MODE_OFF, floor_mode=MODE_OFF),
                      store=store, clock=clock, wall_clock=wall)
    write_room(store, wall, people=0)
    decision = await stack.decide(Turn(text="Reachy, hello"))
    assert decision.admit
    assert decision.which == "addressing:name"


async def test_presence_gate_is_voice_only(store, clock, wall):
    """`engine.py:777`: all three gates run for `trigger == "voice"` only."""
    stack = make_stack(store, clock, wall, rest_mode=MODE_OFF, floor_mode=MODE_OFF,
                       addressing_mode=MODE_ENFORCE)
    write_room(store, wall, people=0)
    decision = await stack.decide(Turn(text="hello", trigger="web", via="web"))
    assert decision.admit
    assert decision.which == "gates:not-voice"


async def test_a_gate_that_raises_fails_open(store, clock, wall):
    """Rules 3, "Gate failure mode": "every gate fails OPEN (respond) on any
    exception" -- `engine.py:71`, "going mute on a camera or daemon hiccup is
    a worse failure than answering an empty room"."""

    class Exploding:
        def get(self, *a, **k):
            raise RuntimeError("store on fire")

        def query(self, *a, **k):
            raise RuntimeError("store on fire")

        def append(self, *a, **k):
            raise RuntimeError("store on fire")

        def set(self, *a, **k):
            raise RuntimeError("store on fire")

    stack = make_stack(Exploding(), clock, wall, addressing_mode=MODE_ENFORCE,
                       rest_mode=MODE_ENFORCE, floor_mode=MODE_ENFORCE)
    decision = await stack.decide(Turn(text="hello"))
    assert decision.admit, "a dead store must never deafen the robot"


# ==========================================================================
# 2. gate 2: rest, the scalar and the name-gate
# ==========================================================================


def resting_stack(store, clock, wall, **knobs) -> GateStack:
    """A stack whose rest scalar has already fallen into the resting band."""
    stack = make_stack(store, clock, wall, floor_mode=MODE_OFF, **knobs)
    stack.rest.tick(clock.now())
    stack.rest.w = REST_REST_AT - 0.01
    stack.rest._recompute(clock.now())
    assert stack.rest.resting
    return stack


async def test_rest_decay_is_the_rules_exponential(clock):
    """Rules 6, "Wakefulness `W`": `W *= exp(-dt/tau)` per tick, tau =
    `rest_tau_min` 60 min (`rest.py:36`, `142-155`)."""
    scalar = RestScalar(GateConfig(rest_mode=MODE_ENFORCE), clock, localtime=_daytime)
    scalar.tick(clock.now())
    tau = REST_TAU_MIN * 60.0
    clock.advance(tau)
    scalar.tick(clock.now())
    assert scalar.w == pytest.approx(math.exp(-1.0), abs=1e-9), "one tau is one 1/e"


async def test_rest_night_multiplier_halves_tau(clock):
    """Rules 6, `rest_night_mult` 2.0: "sleepier faster at night"."""
    day = RestScalar(GateConfig(rest_mode=MODE_ENFORCE), clock, localtime=_daytime)
    night = RestScalar(GateConfig(rest_mode=MODE_ENFORCE), clock, localtime=_nighttime)
    assert night.tau_s() == pytest.approx(day.tau_s() / 2.0)


async def test_rest_knob_off_holds_it_awake(clock):
    """`rest.py:147-150`: "knob off => held awake (flipping off wakes it)"."""
    scalar = RestScalar(GateConfig(rest_mode=MODE_OFF), clock, localtime=_daytime)
    scalar.tick(clock.now())
    clock.advance(100 * REST_TAU_MIN * 60.0)
    scalar.tick(clock.now())
    assert scalar.w == 1.0
    assert scalar.resting is False
    assert scalar.depth == 0.0


@dataclasses.dataclass
class HysteresisCase:
    name: str
    start_resting: bool
    w: float
    resting: bool


#: Rules 6, `_HYST_BAND` 0.06: "enter resting at `W < rest_at`, exit at
#: `W >= rest_at + 0.06`" -- "stir jitter can't flap it" (`rest.py:42`,
#: `197-203`). `rest_at` is 0.15, so the two edges are 0.15 and 0.21.
HYSTERESIS_CASES = [
    HysteresisCase("awake, just above the enter edge", False, REST_REST_AT, False),
    HysteresisCase("awake, just below the enter edge", False, REST_REST_AT - 1e-9, True),
    HysteresisCase("resting, still under the exit edge", True, REST_REST_AT + HYST_BAND - 1e-9,
                   True),
    HysteresisCase("resting, at the exit edge", True, REST_REST_AT + HYST_BAND, False),
    HysteresisCase("resting, inside the band that would have flipped it", True,
                   REST_REST_AT + 0.01, True),
]


@pytest.mark.parametrize("case", HYSTERESIS_CASES, ids=lambda c: c.name)
async def test_rest_hysteresis_edges(case, clock):
    scalar = RestScalar(GateConfig(rest_mode=MODE_ENFORCE), clock, localtime=_daytime)
    scalar.resting = case.start_resting
    scalar.w = case.w
    scalar._recompute(clock.now())
    assert scalar.resting is case.resting


@pytest.mark.parametrize(
    ("w", "depth"),
    [
        (1.0, 0.0),
        (REST_DROWSY_AT, 0.0),
        ((REST_DROWSY_AT + REST_REST_AT) / 2, 0.5),
        (REST_REST_AT, 1.0),
        (0.0, 1.0),
    ],
)
async def test_rest_depth_formula(clock, w, depth):
    """Rules 6, "Depth": clamp((drowsy - W) / (drowsy - rest_at), 0, 1)."""
    scalar = RestScalar(GateConfig(rest_mode=MODE_ENFORCE), clock, localtime=_daytime)
    scalar.w = w
    assert scalar.depth == pytest.approx(depth)


async def test_rest_stir_bumps_w_by_the_constant(clock):
    """Rules 6, `rest_stir` +0.15 "on overheard non-name speech"."""
    scalar = RestScalar(GateConfig(rest_mode=MODE_ENFORCE), clock, localtime=_daytime)
    scalar.w = 0.10
    scalar.stir("speech", clock.now())
    assert scalar.w == pytest.approx(0.10 + REST_STIR)
    assert scalar.resting is False or scalar.w < REST_REST_AT + HYST_BAND


@dataclasses.dataclass
class NameCase:
    name: str
    text: str
    hit: bool


#: Rules 3, "Wake names": word-boundary, case-insensitive (`rest.py:46-56`),
#: and `floor.py:72-73`: "'preachy' and 'reachyness' must NOT hit". The alias
#: rows come from `cortex/config/stt_substitutions.json:1-51`.
NAME_CASES = [
    NameCase("bare canonical", "reachy", True),
    NameCase("capitalised", "Reachy, are you there?", True),
    NameCase("the second seeded name", "hey Reggie", True),
    NameCase("shouted", "REACHY!", True),
    NameCase("mid-sentence", "I asked reachy about it", True),
    NameCase("an ASR fixup alias", "richie can you hear me", True),
    NameCase("another fixup alias", "Ritchie?", True),
    NameCase("preachy must not hit", "that was a bit preachy", False),
    NameCase("reachyness must not hit", "the reachyness of it all", False),
    NameCase("a longer word must not hit", "unreachable", False),
    NameCase("no name at all", "pass the salt", False),
    NameCase("empty", "", False),
]


@pytest.mark.parametrize("case", NAME_CASES, ids=lambda c: c.name)
async def test_wake_name_matching(case):
    assert name_in(case.text, GateConfig().all_names) is case.hit


@pytest.mark.parametrize(
    ("resting", "text", "action", "reason"),
    [
        (False, "anything", "pass", "not-resting"),
        (True, "reachy wake up", "wake", "name-heard"),
        (True, "did you see the game", "stir", "resting-no-name"),
    ],
)
async def test_rest_gate_decision_table(resting, text, action, reason):
    """Rules 3, "**Rest name-gate** decision" (`rest.py:59-69`), verbatim."""
    assert rest_gate_decision(text, resting, GateConfig().all_names) == (action, reason)


async def test_rest_stir_drop_emits_the_stir_frame_and_no_run(store, clock, wall):
    """Rules 3, "Stir on drop pushes a frame" (`engine.py:756-759`): "push the
    stir (body eases up, eyes ember)". The turn itself is a plain drop."""
    stack = resting_stack(store, clock, wall, rest_mode=MODE_ENFORCE)
    before = stack.rest.w
    decision = await stack.decide(Turn(text="did you see the game"))
    assert decision.admit is False
    assert decision.which == "rest:stir"
    assert stack.rest.w == pytest.approx(before + REST_STIR)
    assert [f["type"] for f in decision.frames] == ["rest"]
    assert decision.frames[0]["event"] == "stir"


async def test_rest_wake_on_the_name_admits_and_wakes_fully(store, clock, wall):
    """Rules 3: "resting and name heard -> `wake`". Rules 6, "Reset tiers",
    EARLY: W snaps to 1.0 and the awake frame precedes any speech."""
    stack = resting_stack(store, clock, wall, rest_mode=MODE_ENFORCE)
    decision = await stack.decide(Turn(text="reachy, what time is it"))
    assert decision.admit
    assert "rest:wake:name" in decision.which
    assert stack.rest.w == 1.0
    assert stack.rest.resting is False
    assert [f["event"] for f in decision.frames] == ["wake"]
    assert decision.frames[0]["reason"] == "name"


async def test_rest_shadow_records_the_stir_but_admits(store, clock, wall):
    """Shadow: "log the decision, admit the turn". No stir frame either -- a
    body event the turn did not take is not something to broadcast."""
    stack = resting_stack(store, clock, wall, rest_mode=MODE_SHADOW)
    decision = await stack.decide(Turn(text="did you see the game"))
    assert decision.admit
    assert "rest:shadow:stir" in decision.which
    assert [f["event"] for f in decision.frames] == ["wake"], "the admitted turn wakes it"


async def test_an_arrival_wakes_the_resting_robot(store, clock, wall):
    """TASK 43 PART B.1. An arrival reaches the brain as `trigger="presence"`
    (`brain/mind_loop/presence.py:118`), and the old app woke on it EARLY --
    `rest.wake("presence")` plus a broadcast, "so the awake frame precedes the
    greet's speech" (`RRRobot/brain/reachyd/app.py:594-599`). Before this part
    the early wake fired for `("voice", "web")` only, so a person walking in
    was greeted by a robot still asleep.
    """
    stack = resting_stack(store, clock, wall, rest_mode=MODE_ENFORCE)
    decision = await stack.decide(Turn(text="someone arrived", trigger="presence"))
    assert decision.admit, "a presence turn is not voice-gated"
    assert stack.rest.w == 1.0
    assert stack.rest.resting is False
    assert [f["event"] for f in decision.frames] == ["wake"]
    assert decision.frames[0]["reason"] == "presence", "the frame names the arrival"


async def test_a_presence_turn_does_not_wake_when_the_knob_is_off(store, clock, wall):
    """The same guard the voice path has: `rest_mode=off` is "held awake" and
    the gate does nothing at all (`rest.py:147-150`)."""
    stack = resting_stack(store, clock, wall, rest_mode=MODE_OFF)
    decision = await stack.decide(Turn(text="someone arrived", trigger="presence"))
    assert decision.admit
    assert decision.frames == ()


async def test_the_stir_drop_writes_its_ledger_row_with_the_reason(store, clock, wall):
    """TASK 43 PART B.2. A dropped turn has no `runs` row, so the
    `turn_null_run` row is the whole record of it (task 30 Part B). For a
    stir-drop that record has to carry WHY -- the gate's name and the reason
    string with the `W` the gate read -- or a night of unanswered turns leaves
    nothing to read.
    """
    stack = resting_stack(store, clock, wall, rest_mode=MODE_ENFORCE)
    decision = await stack.decide(Turn(text="did you see the game", trigger="voice"))
    assert decision.admit is False

    rows = [
        row["json"]
        for row in store.query("ledger", where={"source": "gateway"}, order="id asc")
        if row["json"].get("event") == "turn_null_run"
    ]
    assert len(rows) == 1, "one row per turn that got no run"
    assert rows[0]["gate"] == "rest:stir"
    assert "no wake name" in rows[0]["reason"], "the row says why it was dropped"
    assert "W=" in rows[0]["reason"], "and what W was when it was"
    assert rows[0]["trigger"] == "voice"


async def test_rest_survives_a_restart_through_the_state_row(store, clock, wall):
    """`docs/contracts/store.md`, `state.rest`; `rest.py:257-282`, "survive a
    reachyd restart mid-doze"."""
    first = make_stack(store, clock, wall, rest_mode=MODE_ENFORCE, floor_mode=MODE_OFF)
    first.rest.tick(clock.now())
    first.rest.w = 0.12
    first.rest._recompute(clock.now())
    first.rest.save(store)

    row = store.get("state", "rest")
    assert row["writer"] == "brain.turn.gates", "the sole writer of state.rest"
    assert row["json"]["resting"] is True

    second = make_stack(store, clock, wall, rest_mode=MODE_ENFORCE, floor_mode=MODE_OFF)
    assert second.rest.resting is True
    assert second.rest.w == pytest.approx(0.12, abs=1e-3)


@pytest.mark.parametrize(
    ("hour", "quiet"),
    [(22, False), (23, True), (0, True), (7, True), (8, False), (12, False)],
)
async def test_quiet_hours_wrap(hour, quiet):
    """Rules 6, "Quiet hours": 23 to 8, wrap-aware (`rest.py:72-85`)."""
    assert is_quiet(hour, 23, 8) is quiet


async def test_quiet_hours_same_start_and_end_is_never_quiet():
    """`rest.py:80-81`: "the naive `h >= qs or h < qe` is TRUE 24/7"."""
    assert is_quiet(3, 8, 8) is False


# ==========================================================================
# 3. gate 3: the floor
# ==========================================================================


@dataclasses.dataclass
class ScoreCase:
    name: str
    kwargs: dict
    a: float
    theta: float
    respond: bool


def _theta(theta0: float, load: float) -> float:
    return theta0 + (FLOOR_THETA_MAX - theta0) * math.tanh(load)


#: Rules 7: `A = 0.6*E + 0.6*gaze`; `load = 0.25*(n_speakers-1) +
#: 0.15*(n_present-1)`; `theta = theta0 + (0.9 - theta0)*tanh(load)`; the
#: deterministic RESPOND margin is `A - theta >= 0.10` (`floor.py:41-46`).
SCORE_CASES = [
    ScoreCase("the name clears any bar",
              {"name_hit": True, "n_present": 6, "n_speakers": 5, "engagement": 0.0,
               "gaze": False}, 1.0, 0.0, True),
    ScoreCase("a solo room is normal chat",
              {"name_hit": False, "n_present": 1, "n_speakers": 1, "engagement": 0.0,
               "gaze": False}, 0.0, _theta(0.35, 0.0), False),
    ScoreCase("fresh engagement plus gaze, quiet room",
              {"name_hit": False, "n_present": 2, "n_speakers": 1, "engagement": 1.0,
               "gaze": True}, FLOOR_W_E + FLOOR_W_GAZE, _theta(0.35, FLOOR_W_PRESENT), True),
    ScoreCase("gaze alone in a quiet two-person room",
              {"name_hit": False, "n_present": 2, "n_speakers": 1, "engagement": 0.0,
               "gaze": True}, FLOOR_W_GAZE, _theta(0.35, FLOOR_W_PRESENT), True),
    ScoreCase("nothing at all in a busy room",
              {"name_hit": False, "n_present": 4, "n_speakers": 3, "engagement": 0.0,
               "gaze": False}, 0.0,
              _theta(0.35, 2 * FLOOR_W_SPEAKERS + 3 * FLOOR_W_PRESENT), False),
    ScoreCase("stale engagement in a busy room is not enough",
              {"name_hit": False, "n_present": 4, "n_speakers": 3, "engagement": 0.2,
               "gaze": False}, FLOOR_W_E * 0.2,
              _theta(0.35, 2 * FLOOR_W_SPEAKERS + 3 * FLOOR_W_PRESENT), False),
]


@pytest.mark.parametrize("case", SCORE_CASES, ids=lambda c: c.name)
async def test_floor_score_table(case):
    score = floor_score(theta0=0.35, **case.kwargs)
    assert score.a == pytest.approx(case.a)
    assert score.theta == pytest.approx(case.theta)
    assert (score.margin >= FLOOR_MARGIN_HI) is case.respond


async def test_the_busyness_bar_saturates_and_never_caps(clock):
    """Rules 7, "Bar `theta`": tanh, "back-pressure, never a hard cap"
    (`floor.py:7-9`). It approaches 0.9 and never reaches it."""
    thetas = [
        floor_score(name_hit=False, n_present=n, n_speakers=n, engagement=0.0, gaze=False,
                    theta0=0.35).theta
        for n in (1, 2, 4, 8, 40)
    ]
    assert thetas == sorted(thetas), "the bar rises with the room"
    assert all(t < FLOOR_THETA_MAX for t in thetas), "tanh never reaches the ceiling"
    assert thetas[-1] == pytest.approx(FLOOR_THETA_MAX, abs=1e-3)


async def test_engagement_decays_with_tau_e_and_only_for_the_addressee(clock):
    """Rules 7, "Engagement `E`": exp(-dt/25) "iff the speaker is the last
    FINAL addressee, else 0" (`floor.py:40`, `163-170`)."""
    tracker = FloorTracker()
    tracker.engaged("ryan", 100.0)
    assert tracker.engagement("ryan", 100.0) == pytest.approx(1.0)
    assert tracker.engagement("ryan", 100.0 + FLOOR_TAU_E_S) == pytest.approx(math.exp(-1.0))
    assert tracker.engagement("sam", 100.0) == 0.0, "a different speaker gets no credit"
    assert tracker.engagement(None, 100.0) == 0.0


async def test_n_speakers_is_the_45_second_window(clock):
    """Rules 7, "Observe window": 45 s, pruned at 4x (`floor.py:47`, `145`)."""
    tracker = FloorTracker()
    tracker.observe("a", 0.0)
    tracker.observe("b", 40.0)
    assert tracker.n_speakers(44.0) == 2
    assert tracker.n_speakers(46.0) == 1, "a fell out of the window"
    tracker.observe("c", 200.0)
    assert "a" not in tracker._heard, "pruned at 4x the window"


@pytest.mark.parametrize(
    ("speaker", "gaze", "expected"),
    [
        ("ryan", {"ryan": 0.0}, True),
        ("ryan", {"sam": 0.0}, False),
        ("speaker_3", {"sam": 0.0}, True),
        ("speaker_3", {}, False),
        ("ryan", {"ryan": {"last_at_robot_ts": 0.0}}, True),
        ("ryan", {"ryan": -FLOOR_GAZE_WINDOW_S - 1.0}, False),
    ],
)
async def test_gaze_window_and_the_unbound_fallback(speaker, gaze, expected):
    """`engine.py:581-601`: a bound speaker is asked about specifically, an
    unbound one falls back to the aggregate -- "degrade, never penalize the
    unresolved (plan #4)"; missing data is False."""
    assert gaze_on_robot({"gaze": gaze}, speaker, 0.0) is expected


@pytest.mark.parametrize(
    ("room", "age_s", "n"),
    [
        (None, 0.0, 1),
        ({"people": 0, "unknowns": 0}, 0.0, 0),
        ({"people": 2, "unknowns": 1}, 0.0, 3),
        ({"people": 3, "unknowns": 0}, 91.0, 1),
    ],
)
async def test_n_present_falls_back_to_solo_when_blind(wall, room, age_s, n):
    """Rules 3, "`n_present` source": "missing or stale > 90 s => 1", and
    `engine.py:532-533`: "fail-open means SOLO means respond"."""
    payload = None if room is None else {"ts": wall() - age_s, **room}
    assert n_present_from(payload, wall(), fresh_s=90.0) == n


async def test_floor_name_bypass_skips_the_classifier(store, clock, wall):
    """Rules 3, "Name bypass": "Two absolutes clear any bar with zero added
    latency: the robot's NAME, and a SOLO room" (`floor.py:9`)."""
    gateway = ClassifierGateway("SILENT")
    stack = make_stack(store, clock, wall, gateway=gateway, rest_mode=MODE_OFF,
                       floor_mode=MODE_ENFORCE)
    write_room(store, wall, people=4)
    decision = await stack.decide(Turn(text="reachy, what time is it", speaker="ryan"))
    assert decision.admit
    assert decision.which == "floor:name"
    assert gateway.calls == [], "zero added latency"


async def test_floor_solo_bypass_skips_the_classifier(store, clock, wall):
    gateway = ClassifierGateway("SILENT")
    stack = make_stack(store, clock, wall, gateway=gateway, rest_mode=MODE_OFF,
                       floor_mode=MODE_ENFORCE)
    write_room(store, wall, people=1)
    decision = await stack.decide(Turn(text="what time is it", speaker="ryan"))
    assert decision.admit
    assert decision.which == "floor:solo"
    assert gateway.calls == []


async def test_continuations_are_never_re_gated(store, clock, wall):
    """Rules 3, "Continuations never re-gated" (`engine.py:674-680`): a
    supersede resend "would vanish" if a stale gaze AMBIENT-dropped it."""
    gateway = ClassifierGateway("SILENT")
    stack = make_stack(store, clock, wall, gateway=gateway, rest_mode=MODE_OFF,
                       floor_mode=MODE_ENFORCE)
    write_room(store, wall, people=4)
    decision = await stack.decide(
        Turn(text="and the other thing", speaker="ryan", supersedes_run_id="rabc123456789")
    )
    assert decision.admit
    assert decision.which == "floor:continuation"
    assert gateway.calls == []
    assert stack.floor.n_speakers(clock.now()) == 0, "no observe either"


@dataclasses.dataclass
class VerdictCase:
    name: str
    gateway: ClassifierGateway
    engagement: bool
    admit: bool
    which: str


def _busy_room_stack(store, clock, wall, gateway, engaged: bool, **knobs) -> GateStack:
    """A four-person room, and a speaker the margin either backs or does not.

    `engaged=True` gives that speaker a fresh exchange (E ~ 1) AND gaze, so
    `A = 0.6 + 0.6 = 1.2` against a bar of `0.35 + 0.55*tanh(3*0.15) = 0.58`:
    margin 0.62, comfortably over `_MARGIN_HI`. `engaged=False` leaves A at 0,
    which is as comfortably under it. So each row below is unambiguous about
    which way the deterministic layer would have gone.
    """
    knobs.setdefault("rest_mode", MODE_OFF)
    knobs.setdefault("floor_mode", MODE_ENFORCE)
    stack = make_stack(store, clock, wall, gateway=gateway, **knobs)
    write_room(store, wall, people=4, gaze={"ryan": wall()} if engaged else {})
    if engaged:
        stack.floor.engaged("ryan", clock.now())
    return stack


#: Rules 3, "Verdict precedence" and discrepancy D3: "The classifier is the
#: arbiter, not a tie-breaker: when it returns a verdict it overrides the
#: margin in either direction ... The margin decides only when the classifier
#: is unavailable, times out, is unparseable, or the robot is mid-reply."
VERDICT_CASES = [
    VerdictCase("classifier RESPOND admits a turn below the margin",
                ClassifierGateway("RESPOND"), False, True, "floor:classifier:respond"),
    VerdictCase("classifier SILENT drops a turn above the margin",
                ClassifierGateway("SILENT"), True, False, "floor:classifier:ambient"),
    VerdictCase("ACKNOWLEDGE folds to AMBIENT",
                ClassifierGateway("ACKNOWLEDGE"), True, False, "floor:classifier:ambient"),
    VerdictCase("unavailable falls back to the margin (respond)",
                ClassifierGateway(error=TierUnavailable("tier b down", tier="b")), True, True,
                "floor:margin:respond"),
    VerdictCase("unavailable falls back to the margin (ambient)",
                ClassifierGateway(error=TierUnavailable("tier b down", tier="b")), False, False,
                "floor:margin:ambient"),
    VerdictCase("unparseable falls back to the margin",
                ClassifierGateway(payload={"verdict": "MAYBE"}), True, True,
                "floor:margin:respond"),
    VerdictCase("a non-object reply falls back to the margin",
                ClassifierGateway(payload={"nope": 1}), False, False, "floor:margin:ambient"),
]


@pytest.mark.parametrize("case", VERDICT_CASES, ids=lambda c: c.name)
async def test_floor_verdict_precedence(store, clock, wall, case):
    stack = _busy_room_stack(store, clock, wall, case.gateway, case.engagement)
    decision = await stack.decide(Turn(text="hmm okay, but why though?", speaker="ryan"))
    assert decision.admit is case.admit
    assert decision.which == case.which


async def test_floor_classifier_deadline_with_a_slow_stub(store, clock, wall):
    """Rules 3, "Classifier deadline": 1.0 s, "fail-open `None` -> margin path"
    (`engine.py:650`, `658-660`).

    The one test here that sleeps for real: `asyncio.wait_for` runs on the
    loop's clock, not on `ManualClock`, so the deadline is shortened rather
    than the stub sped up. The engaged margin is above 0.10, so the margin
    path admits and the assertion is that the verdict never arrived.
    """
    gateway = ClassifierGateway("SILENT", delay_s=5.0)
    stack = _busy_room_stack(store, clock, wall, gateway, True, floor_deadline_s=0.05)
    t0 = time.monotonic()
    decision = await stack.decide(Turn(text="hmm okay, but why though?", speaker="ryan"))
    elapsed = time.monotonic() - t0
    assert decision.which == "floor:margin:respond", "a late verdict never decides"
    assert decision.admit
    assert elapsed < 1.0, f"the gate waited {elapsed:.2f}s past its 0.05 s deadline"
    assert gateway.calls, "it was asked; it was just too slow"


async def test_the_classifier_is_not_run_mid_reply(store, clock, wall):
    """Rules 3, "Classifier run condition": "only when robot not mid-reply
    (`robot_busy` false); mid-reply = margin only" (`engine.py:700-705`)."""
    gateway = ClassifierGateway("SILENT")
    stack = _busy_room_stack(store, clock, wall, gateway, True)
    stack.bind(robot_busy=lambda session_id: True)
    decision = await stack.decide(Turn(text="hmm okay, but why though?", speaker="ryan"))
    assert gateway.calls == [], "the classifier is not asked mid-reply"
    assert decision.which == "floor:margin:respond"


async def test_the_classifier_call_shape(store, clock, wall):
    """Rules 3, "Classifier call shape": temperature 0, max_tokens 24,
    thinking off, `priority: 1`, and the prompt carried verbatim."""
    from brain.turn.gates import FLOOR_CLASSIFY_SYS

    gateway = ClassifierGateway("RESPOND")
    stack = _busy_room_stack(store, clock, wall, gateway, False)
    await stack.decide(Turn(text="should we ask the robot?", speaker="ryan"))
    request = gateway.calls[0]
    assert request.tier == "b"
    assert request.temperature == 0.0
    assert request.max_tokens == 24
    assert request.thinking is False
    assert request.priority == 1
    assert request.deadline_s == 1.0
    assert request.messages[0] == {"role": "system", "content": FLOOR_CLASSIFY_SYS}
    assert 'Utterance: "should we ask the robot?"' in request.messages[1]["content"]


@pytest.mark.parametrize(
    ("payload", "verdict"),
    [
        ({"verdict": "RESPOND"}, "respond"),
        ({"verdict": "respond"}, "respond"),
        ({"verdict": "ACKNOWLEDGE"}, "ambient"),
        ({"verdict": "SILENT"}, "ambient"),
        ({"verdict": "SILENT."}, "ambient"),
        ({"verdict": "RESPOND — addressed"}, "respond"),
        ({"verdict": ""}, None),
        ({}, None),
        ("RESPOND", "respond"),
    ],
)
async def test_verdict_parsing(payload, verdict):
    assert parse_verdict(payload) == verdict


async def test_ambient_drop_stirs_a_dozing_body_but_never_wakes_it(store, clock, wall):
    """Rules 3, "AMBIENT drop side effects" (C4): "room talk keeps the doze
    light, never wakes"."""
    gateway = ClassifierGateway("SILENT")
    stack = _busy_room_stack(store, clock, wall, gateway, True, rest_mode=MODE_ENFORCE)
    stack.rest.tick(clock.now())
    # Drowsy (depth > 0) but not resting, so the rest gate is inert and the
    # floor gate is the one that decides -- which is the ordering under test.
    stack.rest.w = (REST_DROWSY_AT + REST_REST_AT) / 2
    stack.rest._recompute(clock.now())
    assert stack.rest.resting is False and stack.rest.depth > 0.0
    before = stack.rest.w
    decision = await stack.decide(Turn(text="did you see the game", speaker="ryan"))
    assert decision.admit is False
    assert decision.which == "floor:classifier:ambient"
    assert stack.rest.w == pytest.approx(before + REST_STIR)
    assert stack.rest.w < 1.0, "a stir is not a wake"
    assert [e["text"] for e in stack.floor.overheard] == ["did you see the game"]


async def test_floor_shadow_admits_and_records(store, clock, wall):
    gateway = ClassifierGateway("SILENT")
    stack = _busy_room_stack(store, clock, wall, gateway, True)
    stack.config = dataclasses.replace(stack.config, floor_mode=MODE_SHADOW)
    decision = await stack.decide(Turn(text="did you see the game", speaker="ryan"))
    assert decision.admit
    assert "floor:shadow:classifier:ambient" in decision.which


async def test_observe_not_log_counts_the_speech_that_is_dropped(store, clock, wall):
    """Rules 3, "Observe-not-log": "the busyness signal must see speech that
    never persists" (`floor.py:140-142`)."""
    gateway = ClassifierGateway("SILENT")
    stack = _busy_room_stack(store, clock, wall, gateway, False)
    await stack.decide(Turn(text="one", speaker="a"))
    await stack.decide(Turn(text="two", speaker="b"))
    assert stack.floor.n_speakers(clock.now()) == 2


# ==========================================================================
# 4. the gate order
# ==========================================================================


async def test_the_gate_order_is_presence_then_rest_then_floor(store, clock, wall):
    """Rules 3, "Gate order": the room (643: the addressing decision's
    `nobody-visible`, which replaced the presence gate) -> rest -> floor ->
    early `rest.wake`.

    An empty room with a dozing body: the empty-room refusal decides, and the
    rest scalar is untouched, because `engine.py:494` says rest "Runs AFTER
    the presence gate so an empty-room drop (TV) never stirs".
    """
    gateway = ClassifierGateway("RESPOND")
    stack = make_stack(store, clock, wall, gateway=gateway, addressing_mode=MODE_ENFORCE,
                       rest_mode=MODE_ENFORCE, floor_mode=MODE_ENFORCE)
    stack.rest.tick(clock.now())
    stack.rest.w = REST_REST_AT - 0.01
    stack.rest._recompute(clock.now())
    #: 652d: an empty room is evidence only once the buffer has run since start
    wall.advance(VOICE_PRESENCE_GRACE_S + 1.0)
    write_room(store, wall, people=0)
    before = stack.rest.w

    decision = await stack.decide(Turn(text="a voice from the television", speaker="tv"))
    assert decision.which == "addressing:nobody-visible"
    assert stack.rest.w == before, "an empty-room drop never stirs the sleeper"
    assert decision.frames == (), "and pushes no rest frame"
    assert gateway.calls == [], "the floor gate never ran"


async def test_the_floor_gate_runs_before_the_early_wake(store, clock, wall):
    """`engine.py:760-761`: the floor gate is "LAST of the three, and BEFORE
    the early rest.wake below: an un-addressed group line must neither wake
    the doze nor become a turn (plan #6)"."""
    gateway = ClassifierGateway("SILENT")
    stack = _busy_room_stack(store, clock, wall, gateway, True, rest_mode=MODE_ENFORCE)
    stack.rest.tick(clock.now())
    stack.rest.w = REST_DROWSY_AT - 0.05  # drowsy but not resting: the gate is inert
    stack.rest._recompute(clock.now())
    assert stack.rest.resting is False
    decision = await stack.decide(Turn(text="did you see the game", speaker="ryan"))
    assert decision.admit is False
    assert stack.rest.w < 1.0, "a floor drop must not have woken it"


async def test_an_admitted_turn_traces_every_gate_that_ran(store, clock, wall):
    """`runs.gate` is one column and there are three gates, so the value is
    the whole trace (`docs/contracts/store.md`, "which of the three gates
    decided, and how")."""
    gateway = ClassifierGateway("RESPOND")
    stack = make_stack(store, clock, wall, gateway=gateway,
                       rest_mode=MODE_ENFORCE, floor_mode=MODE_ENFORCE)
    write_room(store, wall, people=1)
    decision = await stack.decide(Turn(text="what time is it", speaker="ryan"))
    assert decision.which == "rest:awake floor:solo"


# ==========================================================================
# 5. what the store records
# ==========================================================================


async def test_a_drop_is_recorded_on_the_ledger_and_writes_no_runs_row(store, clock, wall):
    """`engine.py:239`: a dropped turn is "no run, nothing persisted", so
    `runs.gate` cannot hold its decision. The `ledger` does, `source='gateway'`.
    """
    stack = make_stack(store, clock, wall, addressing_mode=MODE_ENFORCE, rest_mode=MODE_OFF,
                       floor_mode=MODE_OFF)
    #: 652d: an empty room is evidence only once the buffer has run since start
    wall.advance(VOICE_PRESENCE_GRACE_S + 1.0)
    write_room(store, wall, people=0)
    await stack.decide(Turn(text="hello", speaker="tv", session_id="reachy"))

    assert store.query("runs") == [], "a dropped turn has no run and no row"
    rows = [r for r in store.query("ledger") if r["json"].get("kind") == "gate"]
    assert len(rows) == 1
    payload = rows[0]["json"]
    assert rows[0]["source"] == "gateway"
    assert rows[0]["writer"] == "brain.turn.gates"
    assert payload["admit"] is False
    assert payload["gate"] == "addressing:nobody-visible"
    assert payload["trace"] == ["addressing:nobody-visible"]
    assert payload["modes"]["addressing"] == MODE_ENFORCE
    #: 643: the presence knob is gone, and so is its mode on the row.
    assert "presence" not in payload["modes"]


async def test_an_admitted_turns_gate_trace_lands_on_the_runs_row(store, clock, wall):
    """The other half: an admitted turn becomes a run, and the run's `gate`
    column carries the same trace the ledger row does."""
    gateway = ClassifierGateway("RESPOND")
    gates = make_stack(store, clock, wall, gateway=gateway,
                       rest_mode=MODE_OFF, floor_mode=MODE_ENFORCE)
    write_room(store, wall, people=1)

    engine = RunEngine(store=store, gateway=_ScriptedGateway(["hi"]), broadcast=Sink(),
                       clock=clock, gate=gates)
    run_id, admission = await engine.submit(Turn(text="what time is it", speaker="ryan"))
    await engine.drain()
    assert admission is Admission.RUN_NOW
    rows = [r for r in store.query("runs", order="id asc") if r["run_id"] == run_id]
    assert rows[0]["gate"] == "floor:solo"
    assert rows[-1]["state"] == RunState.FINAL.stored


# ==========================================================================
# 6. the engine seam: ack and terminal shapes for a dropped turn
# ==========================================================================


class _ScriptedGateway:
    """The minimum `stream_turn` the engine needs, plus `complete_json`."""

    def __init__(self, texts) -> None:
        self.texts = list(texts)

    def stream_turn(self, req):
        return self._run()

    async def _run(self):
        from brain.gateway import TextDelta

        for text in self.texts:
            yield TextDelta(text=text)

    async def complete_json(self, req):
        return {"verdict": "RESPOND"}


async def test_gate_dropped_turn_is_a_null_run_ack_and_no_terminal(store, clock, wall):
    """Contract 4.1 and invariant 11: "a gate-dropped `chat.send` has no run
    and therefore no `run_state`; its null-`run_id` ack is the only frame"."""
    gates = make_stack(store, clock, wall, addressing_mode=MODE_ENFORCE, rest_mode=MODE_OFF,
                       floor_mode=MODE_OFF)
    write_room(store, wall, people=0)
    sink = Sink()
    engine = RunEngine(store=store, gateway=_ScriptedGateway(["hi"]), broadcast=sink,
                       clock=clock, gate=gates)

    run_id, admission = await engine.submit(Turn(text="hello", client_msg_id="m1"))
    await engine.drain()

    assert (run_id, admission) == (None, Admission.DROPPED)
    assert sink.types() == ["user_message_ack"]
    assert sink.of("user_message_ack")[0] == {
        "type": "user_message_ack",
        "client_msg_id": "m1",
        "run_id": None,
    }
    assert store.query("runs") == []
    #: 643: the empty room's drop is the addressing gate's, which keeps the
    #: line as room speech -- never as a turn of his.
    assert [t["source"] for t in store.query("turns")] == ["overheard"]


async def test_a_stir_drop_acks_null_then_pushes_the_rest_frame(store, clock, wall):
    """Contract 4.9's `rest` frame is body state and carries no run id, so it
    is not a run frame: the ack is still the only frame the *turn* produced.
    `engine.py:756-759` pushes the stir after the drop, and that is the order.
    """
    gates = resting_stack(store, clock, wall, rest_mode=MODE_ENFORCE)
    sink = Sink()
    engine = RunEngine(store=store, gateway=_ScriptedGateway(["hi"]), broadcast=sink,
                       clock=clock, gate=gates)

    run_id, admission = await engine.submit(Turn(text="did you see the game", client_msg_id="m1"))
    await engine.drain()

    assert (run_id, admission) == (None, Admission.DROPPED)
    assert sink.types() == ["user_message_ack", "rest"]
    assert sink.of("user_message_ack")[0]["run_id"] is None
    assert sink.of("rest")[0]["event"] == "stir"
    assert sink.of("run_state") == [], "a dropped turn never gets a terminal"


async def test_the_early_wake_frame_precedes_any_speech(store, clock, wall):
    """Rules 6, "Reset tiers", EARLY: "admitted voice/web: `wake` before
    speech" (`rest.py:12-15`, `engine.py:765-768`)."""
    gates = resting_stack(store, clock, wall, rest_mode=MODE_ENFORCE)
    sink = Sink()
    engine = RunEngine(store=store, gateway=_ScriptedGateway(["hello"]), broadcast=sink,
                       clock=clock, gate=gates)

    await engine.submit(Turn(text="reachy, hello", client_msg_id="m1"))
    await engine.drain()

    types = sink.types()
    assert types.index("rest") < types.index("assistant_delta")
    assert sink.of("rest")[0]["event"] == "wake"


async def test_a_final_run_marks_engagement_and_a_silent_one_does_not(store, clock, wall):
    """Rules 7, "Engagement is marked on FINAL only": "a SILENT decline or an
    abort is not an exchange" (`engine.py:1483-1490`)."""
    gates = make_stack(store, clock, wall, rest_mode=MODE_OFF,
                       floor_mode=MODE_OFF)
    engine = RunEngine(store=store, gateway=_ScriptedGateway(["hi"]), broadcast=Sink(),
                       clock=clock, gate=gates)
    await engine.submit(Turn(text="hello", speaker="ryan"))
    await engine.drain()
    assert gates.floor.engaged_with == "ryan"

    gates.floor.engaged_with = None
    engine2 = RunEngine(store=store, gateway=_ScriptedGateway([]), broadcast=Sink(),
                        clock=clock, gate=gates)
    await engine2.submit(Turn(text="hello", speaker="sam"))
    await engine2.drain()
    assert gates.floor.engaged_with is None, "a zero-delta SILENT is not an exchange"


# ==========================================================================
# 7. structural silence
# ==========================================================================


@dataclasses.dataclass
class HeadCase:
    name: str
    head: str
    verdict: str


#: The live case, byte for byte. Task 11 Part F, both arms: the input "Went to
#: sleep." produced this reply, the run ended FINAL rather than SILENT, and the
#: Pi's `turn_marks` row for `re94a637bd4ae` carries `first_audio` and 2.32 s
#: of PCM -- **the robot said it out loud**. Read off the arms' own store
#: snapshots rather than retyped:
#:
#:     $ sqlite3 bench/11/partF/runs/*/store-snapshot.sqlite \
#:         "select hex(text) from turns where run_id='re94a637bd4ae'"
#:     5341593A20535441595F53494C454E54
#:
#: which is 16 bytes, `SAY: STAY_SILENT`, with no tag, no newline and no
#: trailing space. `r1a3d65c9ecaf` in arm 2 is byte-identical.
LIVE_SILENCE = bytes.fromhex("5341593a20535441595f53494c454e54").decode()

#: Rules 4, "Head-hold classify": deltas are held "while lead-stripped text is
#: a prefix of a sentinel"; `_heartbeat_class` (`engine.py:358-370`).
HEAD_CASES = [
    HeadCase("empty is still undecided", "", "maybe"),
    HeadCase("a leading tag alone is still undecided", "[EMOTION:thinking] ", "maybe"),
    HeadCase("a partial sentinel", "STAY_SI", "maybe"),
    HeadCase("the sentinel itself", SILENT_SENTINEL, "yes"),
    HeadCase("the sentinel behind a tag", "[EMOTION:sad] STAY_SILENT", "yes"),
    HeadCase("prose", "Hello there", "no"),
    HeadCase("prose that starts with S", "Sure, one moment", "no"),
    HeadCase("the dropped legacy alias is prose now", "HEARTBEAT_OK", "no"),
    # Task 11 addendum. `prompts/AGENTS.md:175` defines the decline as
    # `SAY: STAY_SILENT`, and Part F caught the robot saying those bytes aloud
    # (2.32 s of PCM on `re94a637bd4ae`) because the classifier stripped tags
    # and not the cue. Every form the model has actually been seen to write:
    HeadCase("the live case, byte for byte", LIVE_SILENCE, "yes"),
    HeadCase("the cue and a tag, in either order", "SAY: [EMOTION:sad] STAY_SILENT", "yes"),
    HeadCase("a tag and then the cue", "[EMOTION:sad] SAY: STAY_SILENT", "yes"),
    HeadCase("the cue, quoted as the model quotes it", "`SAY: STAY_SILENT`", "yes"),
    HeadCase("the sentinel with a full stop on it", "STAY_SILENT.", "yes"),
    HeadCase("lower case, because contains_sentinel is", "say: stay_silent", "yes"),
    HeadCase("trailing space and newline", " SAY: STAY_SILENT\n", "yes"),
    # ... and the partial heads on the way to it, which must not be called
    # prose one delta before the colon that makes them a cue. This is the
    # exact failure: the first delta was `SAY`, `classify_head` said "no", and
    # the hold released the whole reply to the speaker.
    HeadCase("the cue, one character in", "S", "maybe"),
    HeadCase("the cue, two characters in", "SA", "maybe"),
    HeadCase("the cue, before its colon", "SAY", "maybe"),
    HeadCase("the cue and nothing after it yet", "SAY: ", "maybe"),
    HeadCase("the cue and a partial sentinel", "SAY: STAY_SI", "maybe"),
    HeadCase("a tag that has not closed yet", "[EMOTI", "maybe"),
    # ... and the prose that must NOT be swallowed by any of that.
    HeadCase("a reply that opens with Say,", "Say, that is a good question", "no"),
    HeadCase("a reply that opens with a name", "Sam is at the door", "no"),
    HeadCase("the cue in front of real words", "SAY: Hey Ryan!", "no"),
    HeadCase("stay, as an ordinary word", "Stay right there", "no"),
]


@pytest.mark.parametrize("case", HEAD_CASES, ids=lambda c: c.name)
async def test_head_classification_table(case):
    assert classify_head(case.head) == case.verdict


async def test_the_hold_releases_prose_at_the_first_divergence():
    """`STOp` is not on its way to the sentinel or to the cue, so it is prose
    the moment the second character lands, and it is released whole and in
    order. (The prefix test folds case since the task 11 addendum -- see
    `test_the_classifier_is_no_stricter_than_the_test_it_feeds` -- but folding
    case does not make `STOP` a prefix of `STAY_SILENT`.)"""
    hold = SilenceHold()
    assert hold.feed("ST") == "", "still a maybe"
    assert hold.feed("Op right there") == "STOp right there", "released whole, in order"
    assert hold.feed(" longer") == " longer", "and passes through from here"
    assert hold.flush() == ("", False)


async def test_ordinary_prose_is_never_held_at_all():
    """Discrepancy D8's other half, deliberately not carried: RRRobot holds
    plain untagged prose until a line-start `SAY:`. Here the first character
    that is not a sentinel prefix streams immediately."""
    hold = SilenceHold()
    assert hold.feed("Sure, one moment") == "Sure, one moment"


async def test_the_hold_declines_on_the_sentinel():
    hold = SilenceHold()
    assert hold.feed("STAY") == ""
    assert hold.feed("_SILENT") == ""
    assert hold.flush() == ("", True)
    assert hold.declined is True


async def test_the_hold_declines_on_a_sentinel_anywhere_in_the_head():
    """Rules 4, "Whole-turn SILENT test": "the held text contains a sentinel
    token anywhere" -- `engine.py:163-170`, "positional checks were
    whack-a-mole"."""
    hold = SilenceHold()
    hold.feed("[EMOTION:thinking] STAY_SILENT")
    assert hold.flush() == ("", True)


async def test_the_512_char_fail_open():
    """Rules 4, `HEAD_HOLD_MAX_CHARS` 512: "over the cap the hold flushes as
    speech". The pathological input is a head that stays a `maybe` forever --
    a leading tag that never closes -- which without the cap would buffer the
    whole turn."""
    hold = SilenceHold()
    # A head that strips to empty is "maybe" forever: a model emitting nothing
    # but action tags. Without the cap it would buffer the whole turn.
    tag = "[EMOTION:thinking]"
    n = HEAD_HOLD_MAX_CHARS // len(tag)
    under = tag * n
    assert len(under) <= HEAD_HOLD_MAX_CHARS
    assert hold.feed(under) == "", f"under the {HEAD_HOLD_MAX_CHARS} cap, still held"
    released = hold.feed(tag)
    assert released == under + tag, "over the cap it flushes as speech"
    assert len(released) > HEAD_HOLD_MAX_CHARS
    assert hold.classifying is False
    assert hold.flush() == ("", False)


async def test_the_hold_flush_is_idempotent():
    """`_terminal_for` and `_finalize` both call it; only one may emit."""
    hold = SilenceHold()
    hold.feed("STAY")  # still a maybe when the run ends
    assert hold.flush() == ("STAY", False)
    assert hold.flush() == ("", False)


async def test_the_live_say_cue_never_reaches_the_speaker(store, clock, wall):
    """Task 11 addendum, item 2, from the live case.

    Part F: "Went to sleep." -> `SAY: STAY_SILENT`, streamed as ordinary
    deltas, and the robot spoke them. The bytes are `LIVE_SILENCE` above and
    the split here is the one that broke it -- the first delta is the cue,
    which `classify_head` used to call prose on sight.
    """
    sink = Sink()
    engine = RunEngine(
        store=store,
        gateway=_ScriptedGateway(["SAY", ":", " STAY", "_SILENT"]),
        broadcast=sink,
        clock=clock,
        silence=SilenceHold,
    )
    await engine.submit(Turn(text="Went to sleep.", client_msg_id="m1"))
    await engine.drain()

    assert sink.of("assistant_delta") == [], "zero deltas: nothing reached the cutter"
    terminal = sink.of("run_state")[0]
    assert (terminal["state"], terminal["reason"]) == ("silent", "structural-silence")
    assistant = [r for r in store.query("turns") if r["role"] == "assistant"]
    assert assistant[0]["text"] == "", "and the draft is not persisted as speech"


@pytest.mark.parametrize(
    "reply",
    [
        LIVE_SILENCE,                       # the live bytes, in one delta
        "STAY_SILENT",                      # the bare form
        "[EMOTION:thinking] STAY_SILENT",   # the bracketed form
        "`SAY: STAY_SILENT`",               # quoted, as `rfc78c09d1ace` writes it
        "SAY: STAY_SILENT.",                # with a full stop the model added
    ],
    ids=["live", "bare", "tagged", "quoted", "stopped"],
)
async def test_every_form_of_the_decline_holds_the_head(store, clock, wall, reply):
    """One turn per form, streamed four characters at a time -- the deltas are
    smaller than the cue, which is the case that failed."""
    sink = Sink()
    engine = RunEngine(
        store=store,
        gateway=_ScriptedGateway([reply[i : i + 4] for i in range(0, len(reply), 4)]),
        broadcast=sink,
        clock=clock,
        silence=SilenceHold,
    )
    await engine.submit(Turn(text="Went to sleep.", client_msg_id="m1"))
    await engine.drain()

    assert sink.of("assistant_delta") == [], f"{reply!r} reached the speaker"
    assert sink.of("run_state")[0]["state"] == "silent"


async def test_a_reply_that_opens_with_say_comma_is_not_swallowed(store, clock, wall):
    """The negative. `Say,` is not the cue, and a reply that opens with it is
    ordinary speech: the whole of it streams, in order, and the run ends FINAL.
    The hold costs it the one delta it takes to diverge -- "Say" is on its way
    to `SAY:` until the comma says it is not -- and nothing else."""
    sink = Sink()
    engine = RunEngine(
        store=store,
        gateway=_ScriptedGateway(["Say", ", that", " is a good question"]),
        broadcast=sink,
        clock=clock,
        silence=SilenceHold,
    )
    await engine.submit(Turn(text="what do you think", client_msg_id="m1"))
    await engine.drain()

    assert "".join(d["text"] for d in sink.of("assistant_delta")) == (
        "Say, that is a good question"
    )
    assert sink.of("run_state")[0]["state"] == "final"
    assistant = [r for r in store.query("turns") if r["role"] == "assistant"]
    assert assistant[0]["text"] == "Say, that is a good question"


async def test_the_classifier_is_no_stricter_than_the_test_it_feeds():
    """`classify_head` decides what is HELD; `contains_sentinel` decides,
    one method later in `flush`, whether the held text was a decline. The
    second has been case-insensitive since it was carried (`engine.py:170`,
    "positional checks were whack-a-mole"), so the first must be too -- a
    classifier stricter than the test it feeds is a classifier that speaks the
    token aloud."""
    for form in (LIVE_SILENCE, LIVE_SILENCE.lower(), LIVE_SILENCE.title()):
        assert classify_head(form) == "yes", form
        assert contains_sentinel(form) is True, form
    assert strip_lead(LIVE_SILENCE) == SILENT_SENTINEL


async def test_the_cue_is_the_one_the_speaker_strips():
    """The two spellings of "the persona's cue" must not drift: the head hold
    reads `SAY:` off the front of the reply and `emotion_tags.parse_reply`
    strips exactly that prefix for the speaker, recording it as a stripped cue
    (which is how Part F could see that the cue stripper knew about the bytes
    the classifier had already let past)."""
    speech, _tags, cues = parse_reply(LIVE_SILENCE, head=True)
    assert cues == ["SAY:"], "the speaker's stripper sees the cue"
    assert speech == SILENT_SENTINEL
    assert strip_lead(LIVE_SILENCE) == speech, "and the classifier strips the same thing"


async def test_the_fail_open_still_bounds_the_new_maybes():
    """The cue and the unclosed tag are new ways to be a `maybe`, so the
    512-char cap has to bound them too, or a model emitting `SAY:` and then
    thinking out loud would buffer the whole turn."""
    hold = SilenceHold()
    assert hold.feed("SAY: ") == "", "held: it could still be the decline"
    filler = "a" * (HEAD_HOLD_MAX_CHARS - 5)
    assert hold.feed(filler) == "SAY: " + filler, "over the cap it flushes as speech"
    assert hold.classifying is False


async def test_a_sentinel_reply_is_a_silent_terminal_with_zero_deltas(store, clock, wall):
    """Rules 4: whole-turn silence "is a typed `run_state:"silent"` frame with
    ZERO deltas" (`engine.py:5-7`, C2.1.4), and rules 4, "SILENT persistence":
    the assistant row's text is `""` -- "replaying that draft lets the resident
    misread its own unspoken prose as something it said"."""
    sink = Sink()
    engine = RunEngine(
        store=store,
        gateway=_ScriptedGateway(["[EMOTION:thinking] ", "STAY_", "SILENT"]),
        broadcast=sink,
        clock=clock,
        silence=SilenceHold,
    )
    await engine.submit(Turn(text="just background noise", client_msg_id="m1"))
    await engine.drain()

    assert sink.of("assistant_delta") == [], "zero deltas"
    terminals = sink.of("run_state")
    assert len(terminals) == 1
    assert terminals[0]["state"] == "silent"
    assert terminals[0]["reason"] == "structural-silence"
    assistant = [r for r in store.query("turns") if r["role"] == "assistant"]
    assert assistant[0]["text"] == "", "the draft is never persisted"


async def test_a_prose_reply_still_streams_and_ends_final(store, clock, wall):
    """The other side of the same switch: the hold releases at the first
    divergence, so an ordinary reply's text and order are unchanged."""
    sink = Sink()
    engine = RunEngine(
        store=store,
        gateway=_ScriptedGateway(["Sure", ", one ", "moment"]),
        broadcast=sink,
        clock=clock,
        silence=SilenceHold,
    )
    await engine.submit(Turn(text="can you look that up", client_msg_id="m1"))
    await engine.drain()

    assert "".join(d["text"] for d in sink.of("assistant_delta")) == "Sure, one moment"
    assert sink.of("run_state")[0]["state"] == "final"


async def test_an_unflushed_head_is_not_lost_at_the_terminal(store, clock, wall):
    """Rules 4, "Unflushed head at terminal" (M1): a run that ends while still
    classifying flushes the hold, "else withheld prose / a body-action tag is
    lost from wire AND log"."""
    sink = Sink()
    engine = RunEngine(
        store=store,
        gateway=_ScriptedGateway(["STAY"]),  # a maybe that never resolves
        broadcast=sink,
        clock=clock,
        silence=SilenceHold,
    )
    await engine.submit(Turn(text="hello", client_msg_id="m1"))
    await engine.drain()

    assert [d["text"] for d in sink.of("assistant_delta")] == ["STAY"]
    assert sink.of("run_state")[0]["state"] == "final"
    assistant = [r for r in store.query("turns") if r["role"] == "assistant"]
    assert assistant[0]["text"] == "STAY"


async def test_the_two_silent_definitions_agree(store, clock, wall):
    """The reconciliation task 11 Part B.4 asks for. The engine's invariant 4
    defines SILENT on the delta count (`seq == 0`); rules 4 defines it on the
    sentinel. They are the same terminal, told apart by the reason: an empty
    reply is `silent` with no reason, a declined one is `silent` with
    `structural-silence`. A run that emitted anything can still never be
    SILENT, because the hold stops classifying at the first released character.
    """
    for script, reason in ((["STAY_SILENT"], "structural-silence"), ([], "")):
        sink = Sink()
        engine = RunEngine(store=store, gateway=_ScriptedGateway(script), broadcast=sink,
                           clock=clock, silence=SilenceHold)
        await engine.submit(Turn(text="hello"))
        await engine.drain()
        terminal = sink.of("run_state")[0]
        assert terminal["state"] == "silent"
        assert terminal["reason"] == reason


async def test_silence_is_off_by_default(store, clock, wall):
    """No `silence` factory means the slice-1 path, byte for byte: the
    sentinel is spoken like any other text and the run ends FINAL."""
    sink = Sink()
    engine = RunEngine(store=store, gateway=_ScriptedGateway(["STAY_SILENT"]), broadcast=sink,
                       clock=clock)
    await engine.submit(Turn(text="hello"))
    await engine.drain()
    assert [d["text"] for d in sink.of("assistant_delta")] == ["STAY_SILENT"]
    assert sink.of("run_state")[0]["state"] == "final"


# --------------------------------------------------------------------------
# helpers
# --------------------------------------------------------------------------


def _daytime() -> time.struct_time:
    return time.struct_time((2026, 9, 6, 14, 0, 0, 6, 249, 0))


def _nighttime() -> time.struct_time:
    return time.struct_time((2026, 9, 6, 2, 0, 0, 6, 249, 0))
