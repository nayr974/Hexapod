"""BRIEF 779 (personality.md 2.5, 7.1): when the two listens disagree in words,
the reply is shown both readings.

778 found that no model setting fixes the short turns: each listen is right
where the other is wrong ("Hey Robot." against "A robot?"; "Sleepy" against
"Slippy."), and 775 already tells the reply to take the word that fits. So
his turn's TAIL carries one line beside his words giving the other listen's
reading; the stored turn, the history and every writer keep the text that
stood, and nothing is added when the two agree in words.

DOUBLES ONLY: real `Store`s under tmp_path, a word-count token counter, a
scripted gateway. The session is `bench-779`.

Each test here was seen RED on the pre-779 tree (review/775).
"""

from __future__ import annotations

import contextlib
import datetime as _dt
import itertools
import json
import pathlib
import re
import shutil
import time
from collections.abc import Iterator
from typing import Any

import pytest
from brain.context import history as history_mod
from brain.context.assembly import ContextAssembler, LiveBlockSource
from brain.gateway import TextDelta
from brain.store import Store
from brain.store import store as store_mod
from brain.turn import ManualClock, RunEngine
from brain.turn.turns import Turn

from mind import common
from tests.rules.live_state import no_live_state_dir  # noqa: F401

try:
    from brain.turn import readings as readings_mod
except ImportError:  # the pre-779 tree: every arm fails by assertion
    readings_mod = None

REPO = pathlib.Path(__file__).resolve().parents[2]
SESSION = "bench-779"
WHO = "Ryan"
BLOCK = 1600
#: Literals, so an arm fails by assertion and not by import on the old tree.
LINE_HEAD = "My other listen heard:"
STOOD, FIRST = "A robot?", "Hey Robot."
FIXTURE_SOUL = "# Soul\n\nA fixture soul, owned by brief 779's test.\n"


def stub_tokens(text: str) -> int:
    return len(text.split())


def fixture_prompts(tmp_path: pathlib.Path) -> pathlib.Path:
    root = tmp_path / "prompts"
    shutil.copytree(REPO / "prompts", root)
    (root / "SOUL.md").write_text(FIXTURE_SOUL, "utf-8")
    return root


class ScriptedGateway:
    def __init__(self) -> None:
        self.requests: list = []

    def stream_turn(self, req):
        self.requests.append(req)
        return self._run()

    async def _run(self):
        yield TextDelta(text="Okay.")

    async def aclose(self) -> None:
        pass


def _note(stood: str, first: str | None, second: str | None) -> None:
    if readings_mod is not None:
        readings_mod.READINGS.note(SESSION, stood, first, second)


def a_wall() -> float:
    """One wall instant for a test's runs: this run's clock, at the start of
    its minute plus a second, so a run's stamps never straddle a minute."""
    now = time.time()
    return now - now % 60.0 + 1.0


@contextlib.contextmanager
def pinned_stamps(wall: float) -> Iterator[None]:
    """BRIEF 958 (4): THE STORE'S STAMPS ON A STEPPED CLOCK FROM `wall`, a
    millisecond a row. The tail's idle rule (`history.tail_start`,
    `TAIL_IDLE_S` 300 s) reads the gap between the rows' own stamps, which
    the store took from the WALL while the engine ran on its `ManualClock`;
    a stalled shard that put 300 s between two of one run's turns rolled his
    first exchange into the region on that run only, and the two runs'
    histories differed (red once in the +180 clock arm's shard on 12-11).
    The stamps are the test's now, the same on both runs."""
    real = store_mod.utcnow
    step = itertools.count()

    def stamp() -> str:
        at = _dt.datetime.fromtimestamp(wall + next(step) / 1000.0, _dt.UTC)
        return at.isoformat(timespec="milliseconds").replace("+00:00", "Z")

    store_mod.utcnow = stamp
    try:
        yield
    finally:
        store_mod.utcnow = real


async def _three_turns(tmp_path: pathlib.Path, *, first: str | None,
                       second: str | None, wall: float | None = None
                       ) -> tuple[list[Any], list[str]]:
    """A turn, then `STOOD` with the two listens' texts noted, then a third
    turn; the three requests' messages and the stored user texts."""
    with pinned_stamps(a_wall() if wall is None else wall):
        return await _three_turns_pinned(tmp_path, first=first, second=second)


async def _three_turns_pinned(tmp_path: pathlib.Path, *, first: str | None,
                              second: str | None) -> tuple[list[Any], list[str]]:
    if readings_mod is not None:
        readings_mod.READINGS.clear()
    with Store.open(tmp_path / "bench-779.db") as store:
        asm = ContextAssembler(fixture_prompts(tmp_path), count_tokens=stub_tokens,
                               block=BLOCK,
                               live=LiveBlockSource(store, count_tokens=stub_tokens),
                               history=history_mod.HistorySource(store, tail=True),
                               history_layout=history_mod.LAYOUT_PER_TURN)
        asm.align(stub_tokens)
        gw = ScriptedGateway()
        engine = RunEngine(store=store, gateway=gw, assembler=asm,
                           broadcast=lambda s, f: None, clock=ManualClock(1000.0),
                           merge_window_s=0.0)
        for words in ("I fixed the desk lamp", STOOD, "It works now"):
            if words == STOOD:
                _note(STOOD, first, second)
            await engine.submit(Turn(text=words, session_id=SESSION, speaker=WHO,
                                     via="voice"))
            await engine.settle()
        said = [r["text"] for r in store.query("turns", where={"role": "user"},
                                                order="id")]
    return [req.messages for req in gw.requests], said


def _his_message(messages: list[dict[str, Any]]) -> str:
    return str(messages[-1]["content"])


def _history(messages: list[dict[str, Any]]) -> str:
    """Everything ahead of his last message: the sealed prefix, the region and
    the conversation's tail of earlier messages."""
    return json.dumps(messages[:-1], sort_keys=True, ensure_ascii=False)


@pytest.mark.asyncio
async def test_differing_words_put_both_readings_in_his_turns_tail(tmp_path):
    requests, said = await _three_turns(tmp_path, first=FIRST, second=STOOD)
    his = _his_message(requests[1])
    assert STOOD in his
    assert f'{LINE_HEAD} "{FIRST}"' in his, his[-400:]
    #: Beside his words, after them, and never in the prefix.
    assert his.index(STOOD) < his.index(LINE_HEAD)
    assert all(LINE_HEAD not in str(m["content"]) for m in requests[1][:-1])
    #: The stored turn is the text that stood.
    assert said == ["I fixed the desk lamp", STOOD, "It works now"]
    #: The line is that turn's only: the next turn carries none.
    assert LINE_HEAD not in json.dumps(requests[2])
    #: The first listen stood (746's rules): the other is the second's.
    assert readings_mod is not None
    assert readings_mod.other_reading("Sleepy", "Sleepy", "Slippy.") == "Slippy."
    assert readings_mod.other_reading(STOOD, FIRST, STOOD) == FIRST


@pytest.mark.asyncio
async def test_a_difference_in_punctuation_only_puts_nothing(tmp_path):
    assert readings_mod is not None, "no readings module: nothing compares the listens"
    assert readings_mod.other_reading("A robot", "A robot", STOOD) is None
    assert readings_mod.READINGS.note(SESSION, STOOD, "a ROBOT", STOOD) is None
    #: Nor when either listen is missing or empty.
    for first, second in ((None, STOOD), ("", STOOD), (FIRST, None), (FIRST, "  ")):
        assert readings_mod.other_reading(STOOD, first, second) is None
    requests, _said = await _three_turns(tmp_path, first="a ROBOT", second=STOOD)
    assert LINE_HEAD not in json.dumps(requests)


@pytest.mark.asyncio
async def test_a_non_voice_turn_takes_no_reading(tmp_path):
    assert readings_mod is not None
    readings_mod.READINGS.clear()
    readings_mod.READINGS.note(SESSION, STOOD, FIRST, STOOD)
    turn = Turn(text=STOOD, session_id=SESSION, trigger="web", via="web")
    with Store.open(tmp_path / "bench-779-web.db") as store:
        engine = RunEngine(store=store, gateway=ScriptedGateway(),
                           broadcast=lambda s, f: None, clock=ManualClock(1000.0),
                           merge_window_s=0.0)
        await engine.submit(turn)
        await engine.settle()
    assert turn.other_reading is None


@pytest.mark.asyncio
async def test_the_history_block_is_byte_identical_with_and_without(tmp_path):
    with_dir, without_dir = tmp_path / "with", tmp_path / "without"
    with_dir.mkdir()
    without_dir.mkdir()
    wall = a_wall()
    shown, said_shown = await _three_turns(with_dir, first=FIRST, second=STOOD, wall=wall)
    plain, said_plain = await _three_turns(without_dir, first=None, second=None, wall=wall)
    #: Not vacuous: the reading was shown on the one side.
    assert LINE_HEAD in _his_message(shown[1])
    assert LINE_HEAD not in _his_message(plain[1])
    assert said_shown == said_plain
    for a, b in zip(shown, plain, strict=True):
        assert _history(a) == _history(b)
    #: His message differs by the one line and nothing else.
    line = f'{LINE_HEAD} "{FIRST}"'
    assert _his_message(shown[1]).replace("\n\n" + line, "") == _his_message(plain[1])


def test_the_sentences_name_no_count_and_say_a_reading_may_be_shown():
    """613's rule: no count in the wording, neither a digit nor a number word."""
    line = common.MISHEARD_WORD_LINE
    assert "reading may be shown" in line
    assert "other listen" in line
    from brain.context import blocks

    shown = blocks.render_other_reading(FIRST)
    assert shown == f'{LINE_HEAD} "{FIRST}"'
    assert blocks.render_other_reading("") == ""
    for text in (line, blocks.OTHER_READING_LINE):
        assert not re.search(r"\d", text)
        words = set(re.findall(r"[a-z]+", text.lower()))
        assert not words & {"two", "three", "both", "once", "twice", "second", "first"}
