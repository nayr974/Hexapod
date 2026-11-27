"""Golden: gate 1, the voice-presence gate.

Ported from RRRobot `brain/tests/golden/test_voice_presence_gate.py` at commit
`fae7481`.

Disposition of the source file: 15 tests -- 14 carried, 1 re-derived, 0
dropped. Full mapping in `bench/13/golden/dispositions.tsv`.

The pure decision is the same function under a new name
(`voice_presence_decision` -> `brain.turn.gates.presence_decision`). The engine
wiring moved from an env var read per turn and a `state/room_now.json` file to
the store's `state.room_now` row (`docs/contracts/store.md`), which is the port
note on that rule, so the fixtures move and the assertions do not.

**643 (decision 243) RE-DERIVED THE ENGINE WIRING.** The presence gate and its
`off | shadow | enforce` knob are gone: its reading is the addressing
decision's input, and with nobody visible only the robot's name is answered
(no second enforcing gate). So `enforce` drops become the addressing
decision's `nobody-visible` overhearing, the name is answered in an empty
room, the shadow arm has no knob to test, and `off` is the addressing gate's.
The pure decision's arms are unchanged.
"""

from __future__ import annotations

import dataclasses

import pytest
from brain.gateway import TextDelta
from brain.store import Store
from brain.turn import Admission, ManualClock, RunEngine, Turn
from brain.turn.gates import (
    MODE_ENFORCE,
    MODE_OFF,
    VOICE_PRESENCE_GRACE_S,
    GateConfig,
    GateStack,
    presence_decision,
)

pytestmark = pytest.mark.asyncio


# --------------------------------------------------------------------------
# harness (tests/rules/test_gates.py's)
# --------------------------------------------------------------------------


class WallClock:
    def __init__(self, start: float = 1_700_000_000.0) -> None:
        self.t = float(start)

    def __call__(self) -> float:
        return self.t

    def advance(self, seconds: float) -> None:
        self.t += float(seconds)


class ScriptedGateway:
    """RRRobot's `_Prov`: counts calls, streams one delta."""

    def __init__(self, text: str = "hi") -> None:
        self.calls = 0
        self.text = text

    def stream_turn(self, request):
        self.calls += 1
        return self._run()

    async def _run(self):
        yield TextDelta(text=self.text)

    async def aclose(self) -> None:
        pass


class Sink:
    def __init__(self) -> None:
        self.frames: list[dict] = []

    def __call__(self, session_id: str, frame: dict) -> None:
        self.frames.append(dict(frame))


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


def write_room(store, wall, **fields) -> None:
    """RRRobot's `_write_room_now`: the same snapshot, as the store row."""
    room = {"ts": wall(), "camera_ok": True, "people": 0, "unknowns": 0}
    room.update(fields)
    store.set("state", "room_now", {"json": room}, writer="perception.room")


def make_engine(store, clock, wall, **knobs):
    """RRRobot's `_engine(tmp_path)`: engine + provider, with the gates wired."""
    knobs.setdefault("rest_mode", MODE_OFF)
    knobs.setdefault("floor_mode", MODE_OFF)
    #: 643: the empty room is the addressing decision's now, so this harness
    #: pins that gate ENFORCING (195's lesson: an arm pins its mode).
    knobs.setdefault("addressing_mode", MODE_ENFORCE)
    stack = GateStack(
        config=dataclasses.replace(GateConfig(), **knobs),
        store=store,
        clock=clock,
        wall_clock=wall,
        #: 652d: up past its buffer -- an empty room here is evidence
        started_at=wall() - VOICE_PRESENCE_GRACE_S - 1.0,
    )
    gateway = ScriptedGateway()
    sink = Sink()
    engine = RunEngine(
        store=store, gateway=gateway, broadcast=sink, clock=clock, gate=stack
    )
    return engine, gateway, sink


def turns_of(store, session_id: str = "reachy") -> list[dict]:
    return store.query("turns", where={"session_id": session_id}, order="id asc")


# ==========================================================================
# the pure decision
# ==========================================================================


async def test_decision_nobody_visible_blocks():
    """CARRIED from `test_voice_presence_gate.py::test_decision_nobody_visible_blocks`."""
    rn = {"ts": 1000.0, "camera_ok": True, "people": [], "unknown_count": 0}
    assert presence_decision(rn, 1000.0, fresh_s=60) == (False, "nobody-visible")


async def test_decision_known_person_responds():
    """CARRIED from `test_voice_presence_gate.py::test_decision_known_person_responds`."""
    rn = {"ts": 1000.0, "camera_ok": True, "people": ["ryan"], "unknown_count": 0}
    assert presence_decision(rn, 1000.0, fresh_s=60) == (True, "present")


async def test_decision_unknown_visitor_responds():
    """CARRIED from `test_voice_presence_gate.py::test_decision_unknown_visitor_responds`.

    An unfamiliar face (no name) must still be heard.
    """
    rn = {"ts": 1000.0, "camera_ok": True, "people": [], "unknown_count": 1}
    assert presence_decision(rn, 1000.0, fresh_s=60) == (True, "present")


async def test_decision_camera_dead_responds():
    """CARRIED from `test_voice_presence_gate.py::test_decision_camera_dead_responds`.

    Feed unreachable -> camera DEAD -> deliberate carve-out: don't go mute on
    a camera hiccup.
    """
    rn = {"ts": 1000.0, "camera_ok": False, "people": [], "unknown_count": 0}
    assert presence_decision(rn, 1000.0, fresh_s=60) == (True, "camera-dark")


async def test_decision_daemon_down_responds():
    """CARRIED from `test_voice_presence_gate.py::test_decision_daemon_down_responds`."""
    rn = {"ts": 1000.0, "camera_ok": True, "people": [], "unknown_count": 0}
    assert presence_decision(rn, 1000.0 + 999, fresh_s=60) == (True, "daemon-stale")


async def test_decision_no_snapshot_responds():
    """CARRIED from `test_voice_presence_gate.py::test_decision_no_snapshot_responds`."""
    assert presence_decision(None, 1000.0, fresh_s=60) == (True, "no-perception")
    assert presence_decision({}, 1000.0, fresh_s=60) == (True, "no-perception")
    assert presence_decision({"ts": "soon"}, 1000.0, fresh_s=60) == (True, "no-perception")


async def test_decision_ms_timestamp_tolerated():
    """CARRIED from `test_voice_presence_gate.py::test_decision_ms_timestamp_tolerated`.

    A ms heartbeat (1.7e12) is /1000'd to seconds; fresh + nobody => block.
    """
    rn = {"ts": 1_700_000_000_000, "camera_ok": True, "people": [], "unknown_count": 0}
    assert presence_decision(rn, 1_700_000_000 + 1, fresh_s=60) == (False, "nobody-visible")


# ==========================================================================
# the engine wiring
# ==========================================================================


async def test_enforce_drops_when_nobody_visible(store, clock, wall):
    """CARRIED from `test_voice_presence_gate.py::test_enforce_drops_when_nobody_visible`,
    RE-DERIVED by 643: the addressing decision's `nobody-visible`.

    DROPPED, the provider never streamed, no run; the line is kept as room
    speech (`overheard`), never as a turn of his.
    """
    write_room(store, wall)  # camera_ok, fresh, nobody
    engine, gateway, _ = make_engine(store, clock, wall)
    run_id, admission = await engine.submit(Turn(text="anyone there?", trigger="voice"))
    await engine.settle()

    assert admission is Admission.DROPPED
    assert run_id is None
    assert gateway.calls == 0
    assert [t["source"] for t in turns_of(store)] == ["overheard"]
    assert store.query("runs") == []
    rows = [r for r in store.query("ledger") if r["json"].get("kind") == "gate"]
    assert rows[-1]["json"]["gate"] == "addressing:nobody-visible"


async def test_enforce_responds_when_person_present(store, clock, wall):
    """CARRIED from `test_voice_presence_gate.py::test_enforce_responds_when_person_present`."""
    write_room(store, wall, people=["ryan"])
    engine, gateway, sink = make_engine(store, clock, wall)
    _run_id, admission = await engine.submit(Turn(text="hi reachy", trigger="voice"))
    await engine.settle()

    assert admission is Admission.RUN_NOW
    assert gateway.calls == 1
    assert sink.frames[-1]["state"] == "final"


async def test_enforce_responds_when_camera_dead(store, clock, wall):
    """CARRIED from `test_voice_presence_gate.py::test_enforce_responds_when_camera_dead`,
    RE-DERIVED by 643: a dark camera is not an empty room, so the line meets
    the ordinary addressing rules (here the name) and the row says `camera-dark`."""
    write_room(store, wall, camera_ok=False)  # feed unreachable -> not "nobody"
    engine, gateway, _ = make_engine(store, clock, wall)
    _run_id, admission = await engine.submit(Turn(text="reachy, you still with me?",
                                                  trigger="voice"))
    await engine.settle()

    assert admission is Admission.RUN_NOW
    assert gateway.calls == 1
    rows = [r for r in store.query("ledger") if r["json"].get("kind") == "gate"]
    assert rows[-1]["json"]["detail"]["addressing"]["room"] == "camera-dark"


async def test_the_name_is_answered_with_nobody_visible(store, clock, wall):
    """643, in place of the shadow arm (there is no knob to shadow): with
    nobody visible the robot's name is answered, and the row says why."""
    write_room(store, wall)
    engine, gateway, _ = make_engine(store, clock, wall)
    _run_id, admission = await engine.submit(Turn(text="reachy, testing", trigger="voice"))
    await engine.settle()

    assert admission is Admission.RUN_NOW
    assert gateway.calls == 1
    rows = [r for r in store.query("ledger") if r["json"].get("kind") == "gate"]
    assert rows[-1]["json"]["gate"] == "addressing:name"
    assert rows[-1]["json"]["detail"]["addressing"]["room"] == "nobody-visible"


async def test_off_disables_gate(store, clock, wall):
    """CARRIED from `test_voice_presence_gate.py::test_off_disables_gate`:
    643, the addressing gate's `off`."""
    write_room(store, wall)  # nobody, but gate off -> respond
    engine, gateway, _ = make_engine(store, clock, wall, addressing_mode=MODE_OFF)
    _run_id, admission = await engine.submit(Turn(text="gate off", trigger="voice"))
    await engine.settle()

    assert admission is Admission.RUN_NOW
    assert gateway.calls == 1


async def test_web_turn_never_gated(store, clock, wall):
    """CARRIED from `test_voice_presence_gate.py::test_web_turn_never_gated`.

    `docs/rules/brain-core.md` section 3: "Voice-only: all three gates run only
    for `trigger == 'voice'`".
    """
    write_room(store, wall)
    engine, gateway, _ = make_engine(store, clock, wall)
    _run_id, admission = await engine.submit(
        Turn(text="typed message", trigger="web", via="web")
    )
    await engine.settle()

    assert admission is Admission.RUN_NOW
    assert gateway.calls == 1


async def test_no_perception_row_fails_open(store, clock, wall):
    """CARRIED from `test_voice_presence_gate.py::test_no_workspace_fails_open`.

    No snapshot written at all -> no perception -> respond (dev-box /
    service-absent safety). RRRobot's "no workspace" is "no `state.room_now`
    row" here; the failure mode is the same one.
    """
    engine, gateway, _ = make_engine(store, clock, wall)
    _run_id, admission = await engine.submit(Turn(text="dev box", trigger="voice"))
    await engine.settle()

    assert admission is Admission.RUN_NOW
    assert gateway.calls == 1


async def test_grace_recent_presence_overrides_empty_snapshot(store, clock, wall):
    """CARRIED from `test_voice_presence_gate.py`,
    `::test_grace_recent_presence_overrides_empty_snapshot`.

    (07-05 full-room-mute fix) an empty churn snapshot must NOT drop voice
    turns within the grace window of the last seen-person snapshot; an expired
    grace still drops (643: the addressing decision's `nobody-visible`).
    """
    engine, _gateway, _ = make_engine(store, clock, wall)
    stack = engine.gate

    write_room(store, wall, people=1)  # present -> responds + remembers seen-ts
    assert (await stack.decide(Turn(text="hi reachy", trigger="voice"))).admit

    write_room(store, wall)  # churn-empty snapshot, fresh
    decision = await stack.decide(Turn(text="still here", trigger="voice"))
    assert decision.admit  # graced
    assert decision.which == "addressing:open"

    wall.advance(VOICE_PRESENCE_GRACE_S + 5)
    write_room(store, wall)
    decision = await stack.decide(Turn(text="anyone?", trigger="voice"))
    assert not decision.admit  # grace expired -> drops
    assert decision.which == "addressing:nobody-visible"
