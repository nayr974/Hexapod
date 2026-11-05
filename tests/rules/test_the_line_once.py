"""TASK 366 item (1): THE LINE ONCE.

Task 360 appends `TOOL_RESULT_ALREADY_SAID` to the last tool result of an
iteration. The tool messages accumulate and every request carries all of
them, so on the pre-366 tree a turn with a second tool call sent its third
request with the line TWICE, once per tool result. The line now rides on the
latest tool result only; the earlier one is stripped before the next request
is built. A one-tool turn is unchanged, and a promise ("Let me look.") still
earns no line. The 360 arms in `test_echo_guard_similar.py` are unedited.

The two two-tool arms were run against the pre-366 tree and seen to fail there
(`[0, 1, 2]`); the one-tool and promise arms are pins of unchanged behaviour
and pass on both trees by design.
"""

from __future__ import annotations

import pytest
from brain.gateway import ToolCallDelta, UsageDelta
from brain.store import Store
from brain.turn import ManualClock

from tests.rules.test_tool_loop import echo_registry, make_engine, run_turn, text

pytestmark = pytest.mark.asyncio

#: A literal, as in the 360 file, so the arms fail by assertion and not import.
LINE = "(you have already said the above aloud; go on from there, do not say it again)"


class Gateway:
    def __init__(self, passes) -> None:
        self.passes = [list(p) for p in passes]
        self.requests: list[object] = []

    def stream_turn(self, req):
        self.requests.append(req)
        return self._run(self.passes[min(len(self.requests), len(self.passes)) - 1])

    async def _run(self, items):
        for item in items:
            yield item
        yield UsageDelta(prompt_tokens=10, cached_tokens=0, completion_tokens=5)

    async def aclose(self) -> None:
        pass


def look(ident: str) -> ToolCallDelta:
    return ToolCallDelta(id=ident, name="look", arguments_json="{}")


@pytest.fixture
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as store:
        yield store


@pytest.fixture
def clock():
    return ManualClock(1_000.0)


def counts(gateway) -> list[int]:
    return [sum(str(m.get("content") or "").count(LINE) for m in r.messages)
            for r in gateway.requests]


def tools(req) -> list[dict]:
    return [m for m in req.messages if m.get("role") == "tool"]


async def run(store, clock, passes) -> Gateway:
    gateway = Gateway(passes)
    engine, _ = make_engine(store, gateway, clock, echo_registry())
    await run_turn(engine, "what is in the kitchen")
    return gateway


ANSWER = "The kitchen has a kettle on the counter by the window. "
MORE = "There is also a blue mug beside the sink, still warm. "
END = "That is everything I can see from here."


async def test_a_two_tool_turn_carries_the_line_once_on_the_last_tool_result(store, clock):
    gateway = await run(store, clock, [
        [*text(ANSWER), look("c1")],
        [*text(MORE), look("c2")],
        [*text(END)],
    ])
    assert len(gateway.requests) == 3
    assert counts(gateway) == [0, 1, 1]
    first, last = tools(gateway.requests[2])
    assert LINE not in first["content"]
    assert last["content"].endswith("\n" + LINE)
    assert gateway.requests[2].messages[-1]["role"] == "tool"
    # The stripped result is byte-identical to its pre-line content.
    assert first["content"] + "\n" + LINE == tools(gateway.requests[1])[0]["content"]


async def test_the_line_moves_to_the_latest_result_when_the_second_pass_says_nothing(
        store, clock):
    gateway = await run(store, clock, [
        [*text(ANSWER), look("c1")],
        [look("c2")],
        [*text(END)],
    ])
    assert counts(gateway) == [0, 1, 1]
    first, last = tools(gateway.requests[2])
    assert LINE not in first["content"]
    assert last["content"].endswith("\n" + LINE)


async def test_a_one_tool_turn_is_unchanged(store, clock):
    gateway = await run(store, clock, [
        [*text(ANSWER), look("c1")],
        [*text(END)],
    ])
    assert counts(gateway) == [0, 1]
    (only,) = tools(gateway.requests[1])
    assert only["content"].endswith("\n" + LINE)


async def test_a_promise_still_earns_no_line(store, clock):
    gateway = await run(store, clock, [
        [*text("Let me look. "), look("c1")],
        [*text(END)],
    ])
    assert counts(gateway) == [0, 0]
