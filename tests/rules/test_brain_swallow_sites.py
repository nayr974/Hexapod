"""Task 123: the seven brain handlers the census chose write their row.

Each is driven through its REAL object with the failure raised inside that
handler's own `try`, never beside it, and the recorder is a list. Built after a
probe showed that the existing `test_a_gate_that_raises_fails_open` (an
exploding store) never reaches any of the three fail-open handlers: the room
read has its own handler first, so presence reads `no-perception`, rest
`awake` and floor `solo`. A test of a handler must put the failure where the
handler is.
"""

from __future__ import annotations

import asyncio
import dataclasses
import time
from typing import Any

import brain.row_keys as bk
import pytest
from brain.context.history import HistorySource
from brain.gateway import AmbientHeld, GatewayConfig, TierConfig
from brain.gateway.gateway import ModelGateway
from brain.store import Store
from brain.turn import ManualClock, Turn
from brain.turn import gates as gates_mod
from brain.turn.gates import MODE_ENFORCE, MODE_OFF, GateConfig, GateStack
from brain.voice_admission import SWALLOW_EVERY_S, VoiceAdmission

from tests.rules.live_state import no_live_state_dir  # noqa: F401


class Recorder(list):
    def __call__(self, site: str, exc: BaseException) -> None:
        self.append((site, type(exc).__name__))


def boom(*_a: Any, **_k: Any) -> Any:
    raise RuntimeError("inside the handler's own try")


# ------------------------------------------------------------ the three gates


def stack_for(gate: str, rec: Recorder, store: Any = None) -> GateStack:
    knobs = {f"{g}_mode": (MODE_ENFORCE if g == gate else MODE_OFF)
             #: TASK 228: `addressing` JOINS THE FOUR, which is what pins it off
             #: for the other three gates' arms and gives the new gate its own.
             #: 643: the presence gate's knob is gone; its reading's fault
             #: site is the addressing arm's (`_room_word`).
             for g in ("rest", "floor", "addressing")}
    return GateStack(config=dataclasses.replace(GateConfig(), **knobs), store=store,
                     clock=ManualClock(1_000.0), wall_clock=time.time, swallowed=rec)


@pytest.fixture
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as s:
        s.set("state", "room_now", {"json": {"ts": time.time(), "camera_ok": True,
                                             "people": 1, "unknowns": 0}},
              writer="perception.room")
        yield s


def test_the_presence_gate_fails_open_and_says_which_exception(store, monkeypatch):
    """643: the room reading (the old presence gate's, now the addressing
    decision's input) fails open -- not an empty room -- and says which."""
    rec = Recorder()
    monkeypatch.setattr(gates_mod, "presence_decision", boom)
    decision = asyncio.run(stack_for("addressing", rec, store).decide(
        Turn(text="hello reachy")))
    assert decision.admit and decision.which == "addressing:name"
    assert rec == [(bk.SWALLOWED_SITE_GATE_PRESENCE, "RuntimeError")]


def test_the_rest_gate_fails_open_and_says_which_exception(store, monkeypatch):
    """Resting, so the gate reaches `rest_gate_decision`, which raises INSIDE
    the gate's own `try`. (A `rest` object that raises on `.resting` is caught
    earlier, by the stack's outer handler: `gates:fail-open`, not this site.)"""
    rec = Recorder()
    stack = stack_for("rest", rec, store)
    # `test_gates.resting_stack`'s way into the resting band.
    stack.rest.tick(stack.clock.now())
    stack.rest.w = gates_mod.REST_REST_AT - 0.01
    stack.rest._recompute(stack.clock.now())
    assert stack.rest.resting
    monkeypatch.setattr(gates_mod, "rest_gate_decision", boom)
    decision = asyncio.run(stack.decide(Turn(text="hello")))
    assert decision.admit and "rest:fail-open" in decision.which
    assert rec == [(bk.SWALLOWED_SITE_GATE_REST, "RuntimeError")]


def test_the_floor_gate_fails_open_and_says_which_exception(store, monkeypatch):
    rec = Recorder()
    stack = stack_for("floor", rec, store)
    monkeypatch.setattr(stack.floor, "observe", boom)
    decision = asyncio.run(stack.decide(Turn(text="hello")))
    assert decision.admit and "floor:fail-open" in decision.which
    assert rec == [(bk.SWALLOWED_SITE_GATE_FLOOR, "RuntimeError")]


def test_the_addressing_gate_fails_open_and_says_which_exception(store, monkeypatch):
    """TASK 228, AND THIS GATE'S FAIL-OPEN MATTERS MORE THAN ITS THREE
    SIBLINGS': it is the only one that ships in ENFORCE, so the failure mode
    it can have is a robot that stops answering the man in the room. The
    exception admits the turn, says `addressing:fail-open` in the verdict, and
    counts under its own declared site -- "an admitted turn" and "an admitted
    turn because the state machine raised" are the same outcome and different
    facts.
    """
    rec = Recorder()
    stack = stack_for("addressing", rec, store)
    monkeypatch.setattr(gates_mod, "_addressing_mod", boom)
    decision = asyncio.run(stack.decide(Turn(text="hello", speaker="id:Ryan")))
    assert decision.admit and "addressing:fail-open" in decision.which
    assert decision.overhear is False, "a fail-open stores nothing as overheard"
    #: TASK 253: TWO ROWS, AND THE ORDER IS THE PATH. `_addressing_mod` is
    #: reached first by the dismissal question's candidate read, which fails
    #: under ITS OWN site and withdraws nothing, and then by the gate, which
    #: fails open under the gate's. "The state machine raised" and "the
    #: dismissal question could not tell whether this was a candidate" are
    #: the same broken import and different facts, and only the second is a
    #: reason to look at the decision service. 843b: the gate's own read of
    #: who it knows (`_known_names`, part of the addressing gate) reaches the
    #: same broken import first and counts under the gate's site, then the
    #: gate fails open under it.
    assert rec == [(bk.SWALLOWED_SITE_GATE_DISMISSAL, "RuntimeError"),
                   (bk.SWALLOWED_SITE_GATE_ADDRESSING, "RuntimeError"),
                   (bk.SWALLOWED_SITE_GATE_ADDRESSING, "RuntimeError")]


def test_a_gate_stack_built_without_a_recorder_still_fails_open(store, monkeypatch):
    monkeypatch.setattr(gates_mod, "presence_decision", boom)
    stack = stack_for("presence", Recorder(), store)
    stack._swallowed = None
    assert asyncio.run(stack.decide(Turn(text="hello"))).admit


# ----------------------------------------------------------- voice admission


class Brain:
    def __init__(self, engine: Any) -> None:
        self.engine = engine
        self.rows = Recorder()

    def _record_swallow(self, site: str, exc: BaseException) -> None:
        self.rows(site, exc)


class RaisingEngine:
    def voice_in_flight(self) -> bool:
        raise RuntimeError("inside the handler's own try")


def test_admission_reads_not_busy_on_a_raising_engine_and_says_so_once_a_minute():
    now = [100.0]
    brain = Brain(RaisingEngine())
    admission = VoiceAdmission(brain, monotonic=lambda: now[0])
    assert admission.busy() is False
    assert admission.busy() is False
    assert brain.rows == [(bk.SWALLOWED_SITE_ADMISSION_ENGINE, "RuntimeError")]
    assert admission.swallow_suppressed == {bk.SWALLOWED_SITE_ADMISSION_ENGINE: 1}
    assert admission.read_errors == 2
    now[0] += SWALLOW_EVERY_S
    admission.busy()
    assert [r[0] for r in brain.rows] == [bk.SWALLOWED_SITE_ADMISSION_ENGINE] * 2


def test_admission_ignores_a_raising_onset_read_and_says_so(monkeypatch):
    import brain.voice_admission as va

    class Engine:
        def voice_in_flight(self) -> bool:
            return False

    monkeypatch.setattr(va, "writer", boom)
    brain = Brain(Engine())
    assert VoiceAdmission(brain).busy() is False
    assert brain.rows == [(bk.SWALLOWED_SITE_ADMISSION_ONSET, "RuntimeError")]


# ------------------------------------------------------------ the ambient hold


def test_a_raising_ambient_valve_lets_the_call_through_and_says_which_exception():
    rec = Recorder()
    #: A config, because `ModelGateway()` with none now raises rather than
    #: inventing a loopback address (147 B.2). The valve raises before any
    #: request leaves, so neither tier is dialled.
    gateway = ModelGateway(
        GatewayConfig(
            a=TierConfig(base_url="http://127.0.0.1:9000",
                         served_model_name="tier-a"),
            b=TierConfig(base_url="http://127.0.0.1:9004",
                         served_model_name="tier-b"),
        ),
        swallowed=rec,
    )

    class Valve:
        reason = "speaking"

        def held(self) -> bool:
            raise RuntimeError("inside the handler's own try")

    gateway.ambient_hold = Valve()
    req = type("Req", (), {"priority": 1, "tier": "a", "tags": {"consumer": "appraiser"}})()
    gateway._check_ambient_hold(req)  # does not raise AmbientHeld
    assert rec == [(bk.SWALLOWED_SITE_AMBIENT_HOLD, "RuntimeError")]

    class Held(Valve):
        def held(self) -> bool:
            return True

        def note_held(self, _name: str) -> None:
            pass

    gateway.ambient_hold = Held()
    with pytest.raises(AmbientHeld):
        gateway._check_ambient_hold(req)
    assert len(rec) == 1, "a working valve writes no row"


# ---------------------------------------------------- the history boundary


class FlakyStore:
    """A store whose `state.day_boundary` read raises once, then answers."""

    def __init__(self, real: Store) -> None:
        self.real = real
        self.fail_next = False

    def get(self, table: str, key: str) -> Any:
        if (table, key) == ("state", "day_boundary") and self.fail_next:
            self.fail_next = False
            raise RuntimeError("inside the handler's own try")
        return self.real.get(table, key)

    def __getattr__(self, name: str) -> Any:
        return getattr(self.real, name)


def test_an_unreadable_day_boundary_keeps_the_day_in_the_prompt(tmp_path):
    """THE DEFECT, not only the row. `boundary_seq` returned 0 on a store error;
    `refresh` read 0 as a new day and reset the region, and because
    `last_row_id` survives a reset the day's turns were not read back."""
    from brain.context import BLOCK_TOKENS
    from brain.context.history import SessionHistory

    with Store.open(tmp_path / "hexapod.db") as real:
        # Yesterday's turns first, so today's boundary is NOT zero: the case
        # the defect hits (a boundary before any turn is legitimately 0).
        def turn(seq: int, role: str, text: str) -> None:
            real.append("turns", {"session_id": "reachy", "turn_seq": seq, "role": role,
                                  "text": text}, writer="test")

        turn(1, "user", "yesterday")
        turn(2, "assistant", "yesterday reply")
        real.day_boundary(writer="test", session_id="reachy")
        for i in range(3):
            turn(3 + 2 * i, "user", f"today {i}")
            turn(4 + 2 * i, "assistant", f"reply {i}")
        rec = Recorder()
        flaky = FlakyStore(real)
        source = HistorySource(flaky, swallowed=rec)
        history = SessionHistory("reachy", block=BLOCK_TOKENS, max_blocks=3)
        source.refresh(history)
        before = [e.row_id for e in history.entries]
        assert before and history.boundary_seq > 0
        flaky.fail_next = True
        source.refresh(history)
        assert [e.row_id for e in history.entries] == before, "a store hiccup emptied the day"
        assert rec == [(bk.SWALLOWED_SITE_HISTORY_BOUNDARY, "RuntimeError")]
        source.refresh(history)  # the store answers again: still the same day
        assert [e.row_id for e in history.entries] == before
