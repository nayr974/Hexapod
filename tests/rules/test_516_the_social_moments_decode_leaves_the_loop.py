"""BRIEF 516: the social moment's store decode leaves the loop, and thinking
is off by default in code.

(1) Live 2026-11-17 02:10:15Z the loop watch caught the social moment holding
the event loop 205 ms in `Store._decode`, the stack `store.py:719 _decode <-
store.py:579 query <- read_ahead.py:372 _call <- read_ahead.py:404 _read <-
read_ahead.py:453 query <- people.py:434 arrival_events <- rituals.py:872
check_condition <- perform.py:540 _words <- perform.py:197 perform <-
moment.py:4268 _perform <- moment.py:4214 run`. `MomentTask._perform` runs
after the tick, outside `ReadAhead.serving()`, so every read `perform._words`
makes there is a direct read on the loop thread. The arm below raises a ritual
beat through the real `perform` over a real store, records the thread of every
`Store._decode` with the function names on its stack, and asserts that none
of the ritual branch's reads (and the pre-words reads beside them) decodes on
the loop thread -- and that they did decode, on a worker, so the arm is not
vacuous. RED before 516: `check_condition`, `_ritual_of`, `claim` (which
reads `arrival_events` too), `count_raise`, `_want_of` and the agenda count
all ran inline.

(2) `DEFAULT_THINKING` was True while the live child runs `BRAIN_THINKING=0`;
515 found the template's thinking preamble moves the sealed prefix, so a
missing env line must not turn it on. RED before 516: the unset knob read True.
"""

from __future__ import annotations

import asyncio
import sys
import threading
from typing import Any

import pytest
from brain.store import Store
from brain.store import store as store_mod

from tests.rules.test_316_a_ritual_is_claimed_and_honoured import (
    _SubmitEngine,
    decision_for,
    in_window,
    person_row,
    ritual_item,
    roster_key,
    seed_beats,
)

#: The functions whose reads must not decode on the loop: the held stack's
#: own frames (`check_condition`, `arrival_events`) and their siblings in the
#: same branch of `perform._words`.
OFF_LOOP = frozenset({"check_condition", "arrival_events", "_ritual_of", "claim",
                      "_claim_ritual", "count_raise", "_want_of",
                      "_raised_counts", "_record_names"})


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as handle:
        yield handle


def _stack_names() -> set[str]:
    names: set[str] = set()
    frame = sys._getframe(2)
    while frame is not None:
        names.add(frame.f_code.co_name)
        frame = frame.f_back
    return names


def test_the_ritual_raise_decodes_no_row_on_the_loop_thread(store, monkeypatch):
    from brain.social import perform as perform_mod

    seeded = seed_beats(store)
    key = roster_key(label="Ryan")
    person_row(store, key, label="Ryan")
    at = in_window(seeded)
    item = ritual_item(store, seeded, now=at)
    #: A presence snapshot, so `arrival_events` (the held read) has a row to
    #: decode. Its instant is derived from the seeded window.
    store.append("ledger", {"source": "perception",
                            "json": {"names": ["Ryan"], "ts": at - 60.0}},
                 writer="perception")

    seen: list[tuple[int, set[str]]] = []
    real = store_mod.Store._decode

    def spy(self: Any, info: Any, row: Any) -> Any:
        seen.append((threading.get_ident(), _stack_names()))
        return real(self, info, row)

    monkeypatch.setattr(store_mod.Store, "_decode", spy)
    engine = _SubmitEngine(store, "Good morning.")
    loop_thread: list[int] = []

    async def go() -> dict[str, Any]:
        loop_thread.append(threading.get_ident())
        return await perform_mod.perform(
            decision_for(item), store=store, engine=engine, speech_enabled=True,
            rest_factor=0.0, tts_ok=lambda: True, session_id="reachy",
            present=[key], now=at)

    result = asyncio.run(go())
    assert result["performed"] is True, result

    on_loop = [sorted(names & OFF_LOOP) for ident, names in seen
               if ident == loop_thread[0] and names & OFF_LOOP]
    assert not on_loop, f"decoded on the loop thread under {on_loop}"
    off = set().union(*(names & OFF_LOOP for ident, names in seen
                        if ident != loop_thread[0]))
    assert {"check_condition", "arrival_events", "_ritual_of", "claim"} <= off, off


# ------------------------------------------------------- (2) thinking off


def test_thinking_is_off_when_the_knob_is_unset():
    from brain.app import Config
    from brain.turn.engine import DEFAULT_THINKING

    assert DEFAULT_THINKING is False
    assert Config.from_env({}).thinking is False
    assert Config.from_env({"BRAIN_THINKING": "1"}).thinking is True


@pytest.mark.asyncio
async def test_a_voice_turn_with_the_knob_unset_requests_no_thinking(tmp_path):
    from brain.app import Config
    from brain.turn import ManualClock, Turn

    from tests.rules.test_run_engine import ScriptedGateway, make_engine, settle, text

    with Store.open(tmp_path / "hexapod.db") as handle:
        cfg = Config.from_env({})
        engine, _ = make_engine(handle, ScriptedGateway(text("Hi.")), ManualClock(1_000.0),
                                thinking=cfg.thinking, thinking_budget=cfg.thinking_budget)
        await engine.submit(Turn(text="hello", trigger="voice", via="voice"))
        await settle(engine)
        req = engine.gateway.requests[0]
        assert req.thinking is False, "a missing env line turned thinking on"
