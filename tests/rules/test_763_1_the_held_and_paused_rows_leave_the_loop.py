"""BRIEF 763 (1): 738's `held_row` and `_paused_row` are written OFF the event loop.

Both are a synchronous `store.append` at the moment a reply or his onset takes
the call. With the write lock held elsewhere that blocks the loop for up to
the store's busy_timeout (5,000 ms) just as his turn starts. The row is now
appended in a worker thread (`asyncio.to_thread`), and every call site in an
async path awaits it there.

The two mull scenarios are 598's own (driven as 738's test drives them), with
the thread that appended each held row asserted; the pass site and the two
subconscious sites are held by the call shape.
"""

from __future__ import annotations

import ast
import inspect
import textwrap
import threading

import pytest
from brain.mind_loop import inner_life, speech_outcome, subconscious
from brain.store import Store

from .test_598_the_hold_is_up_from_the_moment_a_reply_is_coming import (
    test_a_mull_due_before_a_greetings_first_token_starts_after_its_last_audio as _held_case,
)
from .test_598_the_hold_is_up_from_the_moment_a_reply_is_coming import (
    test_a_mull_in_flight_when_a_greeting_starts_is_aborted_due_again_and_reruns as _cancelled,
)


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "rows-763.db") as handle:
        yield handle


@pytest.fixture()
def recorder(monkeypatch):
    fresh = speech_outcome.SpeechOutcomeRecorder()
    monkeypatch.setattr(speech_outcome, "RECORDER", fresh)
    return fresh


@pytest.fixture()
def held_threads(monkeypatch):
    """The thread each `mind.inner_life.held` row was appended on."""
    seen: list[int] = []
    real = inner_life.append_ledger

    def spy(store, source, payload, **kw):
        if isinstance(payload, dict) and payload.get("event") == inner_life.HELD_EVENT:
            seen.append(threading.get_ident())
        return real(store, source, payload, **kw)

    monkeypatch.setattr(inner_life, "append_ledger", spy)
    return seen


@pytest.mark.asyncio
async def test_a_held_mulls_row_is_appended_off_the_loop(store, recorder, held_threads):
    loop_thread = threading.get_ident()
    await _held_case(store, recorder)
    assert held_threads, "the held row was written"
    assert loop_thread not in held_threads, "the held row was appended on the event loop"


@pytest.mark.asyncio
async def test_a_cancelled_mulls_row_is_appended_off_the_loop(store, recorder, held_threads):
    loop_thread = threading.get_ident()
    await _cancelled(store, recorder)
    assert held_threads, "the cancelled row was written"
    assert loop_thread not in held_threads, "the cancelled row was appended on the event loop"


def _calls_of(fn, name: str) -> tuple[int, int]:
    """(bare calls of `name`, calls of `name` handed to `asyncio.to_thread`)."""
    tree = ast.parse(textwrap.dedent(inspect.getsource(fn)))

    def named(node) -> bool:
        return ((isinstance(node, ast.Name) and node.id == name)
                or (isinstance(node, ast.Attribute) and node.attr == name))

    bare = threaded = 0
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        if named(node.func):
            bare += 1
        elif (isinstance(node.func, ast.Attribute) and node.func.attr == "to_thread"
              and node.args and named(node.args[0])):
            threaded += 1
    return bare, threaded


@pytest.mark.parametrize(("fn", "name", "sites"), [
    (inner_life.InnerLife._pass, "held_row", 1),
    (inner_life.InnerLife.mull, "held_row", 2),
    (subconscious.Subconscious.pass_once, "_paused_row", 2),
])
def test_every_site_on_the_voice_path_hands_the_row_to_a_thread(fn, name, sites):
    bare, threaded = _calls_of(fn, name)
    assert (bare, threaded) == (0, sites), \
        f"{fn.__qualname__}: {bare} bare {name}() on the loop, {threaded} via to_thread"


def test_the_save_after_each_pause_is_off_the_loop_too():
    """Planning's follow-up to 763 (1): the `self._save(state)` that follows
    each paused row is a synchronous state write on the same path; it goes to
    a thread the same way."""
    lines = inspect.getsource(subconscious.Subconscious.pass_once).splitlines()
    at = [i for i, line in enumerate(lines) if "_paused_row" in line]
    assert len(at) == 2
    for i in at:
        save = next(line for line in lines[i + 1:] if "self._save" in line)
        assert "to_thread(self._save" in save, f"bare save after the pause: {save.strip()}"
