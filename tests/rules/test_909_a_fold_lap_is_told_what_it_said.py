"""Brief 909: a fold lap is told exactly what it has already said aloud.

`docs/architecture/personality.md` section 3, the late-context fold of 645.
The fold lap's tool message carried the tool lap's line, "(you have already
said the above aloud; ...)", AFTER the search results, so "the above" read as
the results and about one fold in four restated its first sentence. On a FOLD
lap the trailing line now quotes the words already spoken, after the results;
a tool lap's line is unchanged; the echo guard is unchanged.

The four real fold cases run through the bench path (`bench/909/fold_restate.py`,
session `bench-909`) with a scripted Tier A, which proves the bench builds
the fold lap with the new line; the live verdict is the bench's run.

Rider: `mind.position.TEST_BATCH` 5 -> 3, from the 12-09 live calls.

No date literal, no sleep, no model.
"""

from __future__ import annotations

import importlib.util
import pathlib
import sys

import pytest
from brain.gateway import TextDelta, ToolCallDelta, UsageDelta
from brain.store import Store
from brain.turn import ManualClock

from tests.rules.live_state import no_live_state_dir  # noqa: F401
from tests.rules.test_645_a_lookup_starts_early_and_folds_into_the_reply import (
    fold_scenario,
    his_turn,
    tool_messages,
)
from tests.rules.test_tool_loop import echo_registry, make_engine, run_turn, text

REPO = pathlib.Path(__file__).resolve().parents[2]
#: Literals, so an arm fails by assertion and not by import on the old tree.
TOOL_LINE = "(you have already said the above aloud; go on from there, do not say it again)"
FOLD_OPEN = "(you have already said aloud «"
FOLD_CLOSE = ("»; go on from their last word and say none of those words again; if "
              "what was found corrects them, you may say so in a new sentence, only "
              "if you must)")
FOLDED = "The trail is steep near the top and the view is wide."


def fold_line(said: str) -> str:
    return f"{FOLD_OPEN}{said}{FOLD_CLOSE}"


def bench():
    spec = importlib.util.spec_from_file_location(
        "bench_909_fold_restate", REPO / "bench" / "909" / "fold_restate.py")
    module = importlib.util.module_from_spec(spec)
    #: Registered while it runs: its dataclass reads its own module.
    sys.modules[spec.name] = module
    try:
        spec.loader.exec_module(module)
    finally:
        sys.modules.pop(spec.name, None)
    return module


@pytest.fixture
def store(tmp_path):
    with Store.open(tmp_path / "hexapod-909.db") as handle:
        yield handle


# ------------------------------------- 1. the fold lap quotes what it said


@pytest.mark.asyncio
async def test_the_fold_laps_last_message_quotes_the_spoken_words_after_the_results(store):
    engine, _sink, gateway, _calls = fold_scenario(store)
    await his_turn(engine, "How is the ridge trail for tomorrow's hike?")
    second = gateway.requests[1]
    assert second.messages[-1]["role"] == "tool", "the fold lap's last message"
    (result,) = tool_messages(second)
    content = result["content"]
    assert content.endswith("\n" + fold_line(FOLDED)), content[-300:]
    assert TOOL_LINE not in content, "the tool lap's 'the above' line on a fold"
    #: After the results: the quote is the last thing, the forecast before it.
    assert content.index("Rain from noon") < content.index(FOLD_OPEN)


@pytest.mark.asyncio
async def test_a_fold_then_a_tool_lap_carries_one_line_on_the_latest_result(store):
    look = ToolCallDelta(id="c9", name="web_search", arguments_json='{"query": "x"}')
    engine, _sink, gateway, _calls = fold_scenario(store, second_pass=[
        TextDelta(text="Rain is forecast from noon. "), look])
    gateway.passes.append([TextDelta(text="So start early.")])
    await his_turn(engine, "How is the ridge trail for tomorrow's hike?")
    assert len(gateway.requests) == 3
    fold_result, tool_result = tool_messages(gateway.requests[2])
    assert FOLD_OPEN not in fold_result["content"] and TOOL_LINE not in fold_result["content"]
    assert tool_result["content"].endswith("\n" + TOOL_LINE)


# --------------------------------------------- 2. a tool lap is unchanged


@pytest.mark.asyncio
async def test_a_tool_laps_line_is_unchanged(tmp_path):
    """A pin: passes on both trees by design."""
    class Gateway:
        def __init__(self, passes):
            self.passes, self.requests = passes, []

        def stream_turn(self, req):
            self.requests.append(req)
            return self._run(self.passes[len(self.requests) - 1])

        async def _run(self, items):
            for item in items:
                yield item
            yield UsageDelta(prompt_tokens=1, cached_tokens=0, completion_tokens=1)

        async def aclose(self):
            pass

    with Store.open(tmp_path / "tool.db") as handle:
        gateway = Gateway([
            [*text("The kitchen has a kettle by the window. "),
             ToolCallDelta(id="c1", name="look", arguments_json="{}")],
            [*text("That is all.")]])
        engine, _ = make_engine(handle, gateway, ManualClock(1_000.0), echo_registry())
        await run_turn(engine, "what is in the kitchen")
    (only,) = [m for m in gateway.requests[1].messages if m.get("role") == "tool"]
    assert only["content"].endswith("\n" + TOOL_LINE)
    assert "«" not in only["content"]


# ------------------------------ 3. the four real cases, through the bench path


def _scripted_tier_a(reply: str):
    async def stream(req):
        yield TextDelta(text=reply)
        yield UsageDelta(prompt_tokens=1, cached_tokens=0, completion_tokens=1)
    return stream


@pytest.mark.asyncio
@pytest.mark.parametrize("index", range(4))
async def test_the_four_real_fold_cases_fold_with_the_new_line_on_a_bench_session(
        tmp_path, index):
    b = bench()
    case = b.CASES[index]
    out = await b.run_case(case, _scripted_tier_a(case.live_fold), db=tmp_path / "b.db")
    fold = out["fold_request"]
    assert fold is not None, "the bench did not fold"
    assert out["sessions"] == {"bench-909"}, "a bench turn reached another session"
    assert "reachy" not in out["sessions"]
    assert fold.messages[-1]["role"] == "tool"
    content = fold.messages[-1]["content"]
    assert content.endswith("\n" + fold_line(case.spoken)), content[-300:]
    assert case.result.split(",")[0] in content
    assert content.index(case.result.split(",")[0]) < content.index(FOLD_OPEN)
    assert out["raw"] == case.live_fold


def test_the_benchs_restate_test_reads_the_four_live_folds_as_restating() -> None:
    """The yardstick against the live rows: every case's live fold restated
    (case 2 as its allowed correction)."""
    b = bench()
    verdicts = {c.name: b.restates(c.spoken, c.live_fold)[0] for c in b.CASES}
    assert verdicts == {"vice-city": True, "analogue": True, "saturday": True, "qwen": True}
    assert [c.name for c in b.CASES if c.correction] == ["analogue"]
    assert not b.restates("Qwen3 voice.", "It ships with nine voices.")[0]


# ------------------------------------------------------------- 4. the rider


def test_a_test_call_weighs_three_arguments() -> None:
    from mind import position as P
    assert P.TEST_BATCH == 3
