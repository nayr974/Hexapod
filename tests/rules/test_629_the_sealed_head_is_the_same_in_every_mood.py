"""Brief 629 (3): the mood line rides the live self block, never the sealed head.

583's sealed head is the prompt's cached prefix: the bytes every request
begins with, warmed before he speaks. A line that changes with the mood must
not be in it, or every shift of the mood would cost the whole prefix's
prefill. So: the mood moves from calm to irritated, with a trend and a cause;
the sealed build is byte-identical across the two, and the live build of a
turn carries the new line (where the self block already rides).

DOUBLES ONLY: a real `Store` under tmp_path, a word-count token counter.
"""

from __future__ import annotations

import json
import pathlib
import time
from typing import Any

import pytest
from brain.context import history as history_mod
from brain.context.assembly import ContextAssembler, LiveBlockSource
from brain.store import Store
from mind.common import write_state

from mind import mood
from tests.rules.live_state import no_live_state_dir  # noqa: F401

REPO = pathlib.Path(__file__).resolve().parents[2]
PROMPTS = REPO / "prompts"
SESSION = "bench-629"
BLOCK = 1600
CAUSE = "ryan:cut it off"


@pytest.fixture
def store(tmp_path):
    with Store.open(tmp_path / "bench-629.db") as s:
        yield s


def stub_tokens(text: str) -> int:
    return len(text.split())


def assembler(store: Any) -> ContextAssembler:
    asm = ContextAssembler(PROMPTS, count_tokens=stub_tokens, block=BLOCK,
                           live=LiveBlockSource(store, count_tokens=stub_tokens),
                           history=history_mod.HistorySource(store, tail=True),
                           history_layout=history_mod.LAYOUT_PER_TURN)
    asm.align(stub_tokens)
    return asm


def _calm(now: float) -> dict[str, Any]:
    state = mood.fresh_state(now, alone=False)
    state["valence"] = state["slow_valence"] = mood.BASE_V
    state["arousal"] = state["slow_arousal"] = 0.45
    mood.derive(state, now)
    state["updated_at"] = now
    return state


def _irritated(now: float) -> dict[str, Any]:
    state = _calm(now)
    for i in range(3):
        mood.push(state, *mood.DISLIKE, cause=CAUSE, now=now + i * 60.0)
    state["updated_at"] = now + 120.0
    return state


def _bytes(messages) -> str:
    return json.dumps(messages, sort_keys=True, ensure_ascii=False)


def test_the_sealed_prefix_is_byte_identical_across_moods(store) -> None:
    now = time.time()
    asm = assembler(store)
    write_state(store, mood.STATE, _calm(now), writer=mood.WRITER)
    sealed_calm = asm.build("", session_id=SESSION, sealed_only=True)
    live_calm = asm.build("what are you up to", speaker="Ryan", session_id=SESSION)

    irritated = _irritated(now)
    line = irritated["mood_line"]
    assert "getting irritated" in line and "Ryan cut it off" in line, line
    write_state(store, mood.STATE, irritated, writer=mood.WRITER)
    sealed_sour = asm.build("", session_id=SESSION, sealed_only=True)
    live_sour = asm.build("what are you up to", speaker="Ryan", session_id=SESSION)

    assert _bytes(sealed_calm.messages) == _bytes(sealed_sour.messages), (
        "the sealed head changed with the mood")
    assert line not in _bytes(sealed_sour.messages)
    assert line in _bytes(live_sour.messages), "the live self block lost the mood line"
    assert line not in _bytes(live_calm.messages)
    assert live_sour.messages[0] == live_calm.messages[0], (
        "the mood line reached the system message")
