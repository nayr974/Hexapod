"""BRIEF 616: a hold inside a reply is seen, and the tokenizer call leaves the loop.

TWO THINGS.

(1) `loop_watch` named only holds of 200 ms or more, so 612 could count one
hold inside 469 replies and nothing shorter: a 60 ms hold is two audio blocks
late and was invisible. While `SpeechHold.reply_coming` is up, and until the
reply's last audio, the watch's floor is ONE AUDIO BLOCK (`cut.FRAME_S`, the
VAD window over the up-path's rate, read and not typed), and each such hold is
ONE ledger row naming its frame (`row_keys.LOOP_REPLY_HOLD_EVENT`), not a
WARNING line. Outside a reply the floor and the line are as they were.

(2) At 11:00:00Z on 11-24 the loop was held 297 ms in `tokenizer._post`: the
04:00 rebuild's re-alignment (`context.prelude._realign` -> `assembler.align`)
ran its synchronous `/tokenize` POSTs on the loop. It now measures on a worker
thread (`prepare_prelude`) and installs on the loop; and the seal's stale-base
count, which the sealed prefix's known length answers when the same prompt
rendering counted it, no longer calls out at all.

Seen to fail first: on the pre-616 tree the watch has no reply floor and no
row writer (a 50 ms hold inside a reply writes nothing), the 04:00 counter
runs on the loop thread (the probe cannot tick until the call returns), and
`seal_history` re-counts the aligned prefix through the counter every time.
"""

from __future__ import annotations

import asyncio
import logging
import threading
import time
from types import SimpleNamespace
from typing import Any

import pytest
from brain.app import Brain, Config
from brain.scheduler.hold import SpeechHold

from tests.conftest import OFFLINE_TIER_A
from tests.rules.live_state import no_live_state_dir  # noqa: F401

#: The bound on a wait for something the code under test must produce. Only
#: the pre-616 tree ever reaches it (nothing is produced there).
WAIT_S = 5.0
#: The hold the brief names: under the 200 ms line, over one 32 ms block.
HOLD_S = 0.05


def _holds_the_loop(seconds: float) -> None:
    """The stand-in for the synchronous callee inside a reply."""
    time.sleep(seconds)


async def _a_reply_step(seconds: float) -> None:
    await asyncio.sleep(0)
    _holds_the_loop(seconds)


class Ledger:
    """A store double with the production `append` signature; wakes a waiter."""

    def __init__(self, loop: asyncio.AbstractEventLoop) -> None:
        self.loop = loop
        self.rows: list[tuple[str, dict[str, Any], str]] = []
        self._changed = asyncio.Event()
        self.threads: list[str] = []

    def append(self, table: str, value: dict, *, writer: str) -> int:
        self.rows.append((table, value, writer))
        self.threads.append(threading.current_thread().name)
        self.loop.call_soon_threadsafe(self._changed.set)
        return len(self.rows)

    async def wait_rows(self, n: int) -> None:
        async def until() -> None:
            while len(self.rows) < n:
                self._changed.clear()
                if len(self.rows) >= n:
                    return
                await self._changed.wait()
        await asyncio.wait_for(until(), WAIT_S)


def _brain_with_a_reply_watch(loop: asyncio.AbstractEventLoop):
    """The production wiring: `_start_loop_watch` builds the watch with the
    brain's row writer, and `Brain._lifespan` hands it to the speech hold
    (`_wire_reply_watch`). Absent (the pre-616 tree), nothing is wired and the
    tests below fail on what they observe."""
    brain = Brain(Config(tier_a_url=OFFLINE_TIER_A, loop_lag_ms=200.0))
    brain.ready = True
    brain.store = Ledger(loop)
    hold = SpeechHold()
    brain.scheduler = SimpleNamespace(speech_hold=hold)
    watch = brain._start_loop_watch()
    getattr(brain, "_wire_reply_watch", lambda: None)()
    return brain, hold, watch


def _beats(watch: Any) -> asyncio.Event:
    """Set after every heartbeat: the beat that runs after a hold is the one
    that measured it, so a test waits for it instead of sleeping."""
    beaten = asyncio.Event()
    beat = watch._beat

    def counted() -> None:
        beat()
        beaten.set()

    watch._beat = counted
    return beaten


def _held_lines(caplog) -> list[logging.LogRecord]:
    return [r for r in caplog.records if "event loop was held" in r.getMessage()]


@pytest.mark.asyncio
async def test_a_50_ms_hold_inside_a_reply_is_one_row_naming_its_frame_and_no_warning(caplog):
    from brain.row_keys import EVENT

    loop = asyncio.get_running_loop()
    brain, hold, watch = _brain_with_a_reply_watch(loop)
    try:
        assert hold.reply_coming("run-616")
        with caplog.at_level(logging.INFO, logger="brain.loop_watch"):
            await asyncio.create_task(_a_reply_step(HOLD_S), name="reply:the_held_one")
            await brain.store.wait_rows(1)
    finally:
        hold.reply_over("run-616", "test")
        watch.stop()

    assert len(brain.store.rows) == 1, brain.store.rows
    table, value, writer = brain.store.rows[0]
    from brain.gateway_voice.cut import FRAME_S
    from brain.row_keys import LOOP_REPLY_HOLD_EVENT, LOOP_REPLY_HOLD_SOURCE, LOOP_REPLY_HOLD_WRITES

    assert table == "ledger" and writer == "brain.loop_watch"
    assert value["source"] == LOOP_REPLY_HOLD_SOURCE
    row = value["json"]
    assert row[EVENT] == LOOP_REPLY_HOLD_EVENT
    assert set(row) == LOOP_REPLY_HOLD_WRITES
    assert row["frame"].startswith("_holds_the_loop"), row
    assert row["task"] == "reply:the_held_one", row
    assert row["run_ids"] == ["run-616"]
    assert row["floor_ms"] == round(FRAME_S * 1000)
    assert row["floor_ms"] <= row["ms"] < 200, row
    assert brain.store.threads == ["loop-lag-watch"], "the row is written off the loop"
    assert not _held_lines(caplog), [r.getMessage() for r in _held_lines(caplog)]


@pytest.mark.asyncio
async def test_the_floor_is_a_block_only_from_the_rise_to_the_last_audio(caplog):
    """With the reply hold down a 50 ms hold writes nothing -- before the rise
    and after the fall -- and between them the same hold is one row."""
    loop = asyncio.get_running_loop()
    brain, hold, watch = _brain_with_a_reply_watch(loop)
    beaten = _beats(watch)
    try:
        with caplog.at_level(logging.INFO, logger="brain.loop_watch"):
            beaten.clear()
            await asyncio.create_task(_a_reply_step(HOLD_S), name="before")
            await asyncio.wait_for(beaten.wait(), WAIT_S)

            assert hold.reply_coming("run-616")
            await asyncio.create_task(_a_reply_step(HOLD_S), name="inside")
            await brain.store.wait_rows(1)
            assert hold.reply_over("run-616", "last audio")

            beaten.clear()
            await asyncio.create_task(_a_reply_step(HOLD_S), name="after")
            await asyncio.wait_for(beaten.wait(), WAIT_S)
    finally:
        watch.stop()   # joins the thread and writes whatever it still held

    assert [v["json"]["task"] for _t, v, _w in brain.store.rows] == ["inside"]
    assert not _held_lines(caplog), [r.getMessage() for r in _held_lines(caplog)]
    assert watch.stalls == 0, "a hold under the 200 ms line is no stall, as before"


@pytest.mark.asyncio
async def test_outside_a_reply_a_hold_over_the_line_is_still_the_warning(caplog):
    loop = asyncio.get_running_loop()
    brain, hold, watch = _brain_with_a_reply_watch(loop)
    beaten = _beats(watch)
    try:
        with caplog.at_level(logging.INFO, logger="brain.loop_watch"):
            beaten.clear()
            await asyncio.create_task(_a_reply_step(0.3), name="job:outside")
            await asyncio.wait_for(beaten.wait(), WAIT_S)
    finally:
        watch.stop()
    (line,) = _held_lines(caplog)
    assert line.levelno == logging.WARNING and "_holds_the_loop" in line.getMessage()
    assert brain.store.rows == []


def test_the_reply_floor_is_the_audio_block_constant():
    from brain.gateway_voice.cut import FRAME_S

    from brain import loop_watch

    assert loop_watch.AUDIO_BLOCK_S is FRAME_S
    assert loop_watch.LoopLagWatch().reply_floor_s == FRAME_S


# ------------------------------------------------------- (2) the tokenizer


def _on_a_loop_thread() -> bool:
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return False
    return True


@pytest.mark.asyncio
async def test_a_loop_probe_ticks_during_the_04_00_tokenizer_call(tmp_path):
    """The 11-24 11:00:00Z hold: the rebuild's counter, a double that BLOCKS
    until a probe on the loop has ticked. On the loop, the probe cannot."""
    from brain.context.prelude import rebuild_prelude_and_rewarm

    from tests.rules.test_407_one_seal_after_the_tools_have_registered import a_brain

    brain = a_brain()
    loop = asyncio.get_running_loop()
    inside = asyncio.Event()
    ticked = threading.Event()
    on_loop: list[bool] = []
    saw_tick: list[bool] = []
    build = brain.prefix_token_counter

    def counter(specs=None):
        inner = build(specs)

        def count(text: str) -> int:
            on_loop.append(_on_a_loop_thread())
            if not saw_tick:
                loop.call_soon_threadsafe(inside.set)
                saw_tick.append(ticked.wait(WAIT_S))
            return inner(text)

        return count

    brain.prefix_token_counter = counter  # type: ignore[method-assign]

    async def probe() -> None:
        await inside.wait()
        ticked.set()

    prober = asyncio.create_task(probe())
    result = await rebuild_prelude_and_rewarm(brain, memory_root=tmp_path, warm=False)
    prober.cancel()

    assert on_loop, "the counter was never called"
    assert saw_tick == [True], "the loop did not tick while the tokenizer call was held"
    assert not any(on_loop), f"{sum(on_loop)} of {len(on_loop)} counts ran on the loop"
    assert result.aligned and brain.aligned is brain.assembler.aligned
    assert brain.assembler.aligned.tokens_after % 8 == 0


@pytest.fixture()
def store(tmp_path):
    from brain.store import Store

    st = Store.open(tmp_path / "hexapod.db")
    yield st
    st.close()


def test_a_seal_does_not_count_the_sealed_prefix_its_known_length_answers(store):
    """The seal's stale-base count (task 70 A.3) is answered from the aligned
    prefix's recorded length when the SAME prompt rendering counted it; a
    counter of another rendering still counts, and still refuses."""
    from brain.context import StaleAlignmentError

    from tests.rules.test_history import SESSION, assembler, say, spec, tools_counter

    def keyed(specs, key):
        inner = tools_counter(specs)
        seen: list[str] = []

        def count(text: str) -> int:
            seen.append(text)
            return inner(text)

        count.prompt_key = key  # type: ignore[attr-defined]
        count.seen = seen  # type: ignore[attr-defined]
        return count

    two = [spec("camera"), spec("web_search")]
    three = [*two, spec("rest_nap")]
    asm = assembler(store)
    asm.align(keyed(two, "two"))
    say(store, SESSION, "r1", "what did I just ask you", "you asked about the light")
    asm.build("x", session_id=SESSION)

    other = keyed(three, "three")
    with pytest.raises(StaleAlignmentError):
        asm.seal_history(SESSION, other)
    assert asm.aligned.text in other.seen, "another rendering is counted"

    same = keyed(two, "two")
    reseed = asm.seal_history(SESSION, same)
    assert reseed is not None
    assert asm.aligned.text not in same.seen, "the known length was asked of /tokenize again"


def test_the_tokenize_counter_names_the_prompt_it_renders():
    from brain.context import tier_a_counter

    tools = [{"type": "function", "function": {"name": "camera"}}]
    a = tier_a_counter("http://127.0.0.1:9", "m", tools=tools)
    b = tier_a_counter("http://127.0.0.1:9", "m", tools=[dict(t) for t in tools])
    c = tier_a_counter("http://127.0.0.1:9", "m", tools=None)
    d = tier_a_counter("http://127.0.0.1:9", "m", tools=tools, enable_thinking=True)
    assert a.prompt_key == b.prompt_key
    assert len({a.prompt_key, c.prompt_key, d.prompt_key}) == 3
    assert getattr(a.with_after([{"role": "user", "content": "hi"}]), "prompt_key", None) is None


def test_the_lifespan_hands_the_watch_to_the_speech_hold_beside_the_collector():
    """`_lifespan` is not driven by a unit test, so its one line is read: the
    wiring the two watch tests above call is the wiring the process runs."""
    import inspect

    source = inspect.getsource(Brain._lifespan)
    collector = source.index("self.scheduler.speech_hold.collector")
    assert "self._wire_reply_watch()" in source[collector:collector + 400]
