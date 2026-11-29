"""TASK 172: where the robot's own bid parts company with his cached prefix.

Invariant 17's open sentence (`docs/rules/turn-latency-invariants.md`, "why the
prompts diverge at ~13.1k tokens is NOT established") and results 169 section
1: his voice turns run 97.4 percent cached at 812 ms, the robot's own
`proactive` bids 66.3 percent at 5,751 ms on a prompt 3,600 tokens SMALLER, 17
of 89 landing in 10.12 to 14.85 s.

**MEASURED ON gx10-2 (results 172, by `bench/172/gx10-2/prompt_diff.py`): the
two prompts part company at TOKEN 392 of 20,857, inside the `<tools>` block, at
the first tool that is not `read_only` -- not at ~13.1k, and not in the
history.** `submit.remark_turn` sets `Turn.read_only=True`;
`RunEngine._tool_specs` then renders `ToolRegistry.specs(read_only=True)`,
which was 3 tools of 9 on that measurement; and this model's chat template
renders the tool definitions at the HEAD of the system message, above the
merged system content (`brain/context/tokenizer.py`'s module docstring, and
results 12 measured the no-tools and tools streams diverging at index 3; its
1,436-token figure for the tool text was a seven-tool registry in September and
the same head is 2,170 today). So the whole aligned prefix -- bootstrap,
prelude, filler, sealed history -- sits 1,324 tokens EARLIER in the bid's
prompt than in his, and prefix caching is positional: the bid reuses none of
it, and the prefix warm (`Brain.warm_tool_specs`, the FULL list) never warmed
the bid's head either.

**CONFIRMED LIVE** (gx10-1, measured there, 2026-10-14): `tools_offered` is 3
on all 94 `proactive` runs against 9 on all 670 voice turns with no exceptions,
`turn_request.tool_count` is [3] across 119 bid requests and [9] across 292
voice requests, `system_sha` has zero intersection between any two triggers (94
distinct shas for 94 bids), and **10 of 47 measurable bids read `cached_tokens`
exactly 0** while his own turns never did -- a bid reading 0 with his prefix hot
is this fork and nothing else. The 1,324 holds on that box too, by three routes
including the engine rendering its own template; results 172 section 2a records
why this box first read 1,419.

The three tests are the three things a reader of that finding needs pinned:
the template's order (the premise, and the one claim a future reader will
doubt), that the ASSEMBLER is not the cause (brief 172's four candidates,
refuted in one assertion), and the invariant a fix would establish -- as
`xfail(strict=True)`, so it flips to a FAILURE the moment someone makes it
pass, which is the pin asking to be promoted rather than a test defending
today's behaviour.
"""

from __future__ import annotations

import json
import pathlib
import sys
import time

import pytest
from brain.context import ContextAssembler, HistorySource, LiveBlockSource
from brain.social.submit import remark_turn
from brain.store import Store
from brain.tools.registry import Tool, ToolRegistry
from brain.turn.engine import RunEngine
from brain.turn.turns import Run, Turn

from tests.rules.live_state import no_live_state_dir  # noqa: F401

REPO = pathlib.Path(__file__).resolve().parents[2]
PROMPTS = REPO / "prompts"
SESSION = "reachy"

sys.path.insert(0, str(REPO / "tools"))
import declared_tokenizers as dt  # noqa: E402

#: The engine that tokenizes every prompt this file is about, declared with its
#: reason in `tools/declared_tokenizers.py`: the glob is DISCOVERY and the
#: declaration is what the assertion is about, so a box without the snapshot
#: skips BY NAME and both boxes collect the same count (160 B.1).
TIER_A = "local-inference-lab/Qwen3.8-Flash-Next-NVFP4"


def stub_tokens(text: str) -> int:
    """`tests/rules/test_context.py`'s stub, verbatim: words / 0.75."""
    return int(round(len(text.split()) / 0.75))


async def _nothing(arguments, context):  # pragma: no cover - never executed
    return "nothing"


def _tool(name: str, *, read_only: bool) -> Tool:
    return Tool(name=name, description=f"{name} does {'nothing' if read_only else 'something'}",
                parameters={"type": "object", "properties": {}},
                executor=_nothing, family="task172", read_only=read_only)


def _registry() -> ToolRegistry:
    """One read-only tool and one writer, which is the whole of the shape:
    `specs()` renders both and `specs(read_only=True)` renders one."""
    return ToolRegistry([_tool("a_read_tool", read_only=True),
                         _tool("z_write_tool", read_only=False)])


def _run(turn: Turn) -> Run:
    return Run(run_id="r000000000000", session_id=SESSION, turn=turn,
               generation=0, started_at=time.time())


def test_the_tier_a_template_puts_the_tool_definitions_BEFORE_the_system_content():
    """THE PREMISE, read off the template the engine actually renders.

    Every consequence in this file follows from the ORDER inside the
    template's `{%- if tools ... %}` branch: the `# Tools` header and the tool
    JSON are emitted first and `messages[0].content` -- our whole aligned
    prefix -- is appended after them. A reader who doubts that the bid's
    shorter tool list can move the history is doubting this, so it is asserted
    against the file rather than cited.

    `brain/context/tokenizer.py` carries the same fact as prose and results 12
    measured it live (the two token streams diverge at index 3); this is the
    structural check that the template on THIS box still does it.
    """
    snapshots = sorted((pathlib.Path.home() / ".cache" / "huggingface" / "hub"
                        / dt.hub_dir(TIER_A)).glob("snapshots/*/chat_template.jinja"))
    if not snapshots:
        pytest.skip(f"declared {TIER_A}: no chat_template.jinja on this box")
    text = snapshots[0].read_text()
    branch = text.split("{%- if tools and tools is iterable")[1]
    branch = branch.split("{%- else %}")[0]
    tools_at = branch.find("# Tools")
    content_at = branch.find("messages[0].content")
    assert tools_at >= 0, "the tools branch no longer emits a `# Tools` header"
    assert content_at >= 0, "the tools branch no longer merges the system message"
    assert tools_at < content_at, (
        "the template now puts the system content ABOVE the tool definitions: "
        "task 172's whole mechanism is that it does the opposite, and the "
        "prefix alignment counts the tool block as the head of the prefix "
        "(`brain/context/tokenizer.py`, `Brain.prefix_token_counter`)")


def test_the_two_turns_system_messages_differ_ONLY_by_the_directive(tmp_path):
    """BRIEF 172's FOUR CANDIDATES, REFUTED IN ONE ASSERTION.

    The brief's candidates were: the bid built without the session's sealed
    history, the history re-sealed or re-aligned for the bid, the frame
    inserted BEFORE the history, or the bid landing in another session. All
    four are claims about the system MESSAGE, and the system message the
    engine builds for a bid is the voice turn's byte for byte with the
    deliberation frame appended as the final section -- which is where
    `apply_system_context` has always put a per-turn directive, below every
    cached block.

    So the divergence is not in here, and the next reader does not have to
    re-chase it. What diverges is the `tools` field, which the template
    renders ABOVE this message (the test above).
    """
    frame = "You may say something now, or stay silent."
    with Store.open(tmp_path / "hexapod.db") as store:
        for i in range(6):
            store.append("turns", {"session_id": SESSION, "role": "user",
                                   "text": f"turn {i} about the kettle",
                                   "run_id": f"r{i}"}, writer="task172")
            store.append("turns", {"session_id": SESSION, "role": "assistant",
                                   "text": f"reply {i} about the kettle",
                                   "run_id": f"r{i}"}, writer="task172")
        asm = ContextAssembler(PROMPTS, count_tokens=stub_tokens,
                               live=LiveBlockSource(store),
                               history=HistorySource(store))
        asm.align(stub_tokens)
        engine = RunEngine(store=store, gateway=object(), assembler=asm,
                           tools=_registry())

        voice = engine._messages_for(_run(Turn(
            text="what is the kettle doing", session_id=SESSION,
            speaker="Ryan", trigger="voice", via="voice")))
        bid = engine._messages_for(_run(remark_turn(
            session_id=SESSION, agenda_id="kettle", system_context=frame)))

        voice_system, bid_system = voice[0]["content"], bid[0]["content"]
        assert bid_system.startswith(voice_system), (
            "the bid's system message is NOT his with a section appended: the "
            "prefix or the history region differs, which is a different fault "
            "from the one task 172 measured")
        assert frame in bid_system[len(voice_system):]
        #: The history is IN there and identical, so "the bid carries no
        #: sealed history" is refuted rather than merely unmentioned.
        assert "kettle" in voice_system and "reply 5 about the kettle" in voice_system


#: **PROMOTED IN TASK 177** from `xfail(strict=True)`, which is what a strict
#: pin is for: it was pre-registered as the invariant a fix would establish,
#: before Ryan had ruled, and the day the fix lands the pin fails and has to
#: become a plain test. The ruling is decision 70, verbatim: "Show the full
#: list." The read-only guarantee did not go with the subset -- it moved to
#: `ToolRegistry.execute`, driven by the arms below this one.
def test_a_read_only_turn_is_offered_the_same_tool_list_as_a_voice_turn(tmp_path):
    """THE INVARIANT A FIX WOULD ESTABLISH, pre-registered before the ruling.

    The two lists are what the template puts at the head of the prompt, so
    they are what decides whether the bid can share his resident prefix at
    all. Equal lists, one prompt shape, one cached prefix; different lists,
    the bid's whole prefix sits at a different offset and the 5.7 s wait is
    structural.
    """
    with Store.open(tmp_path / "hexapod.db") as store:
        engine = RunEngine(store=store, gateway=object(), tools=_registry())
        voice = engine._tool_specs(_run(Turn(text="x", session_id=SESSION)))
        bid = engine._tool_specs(_run(remark_turn(session_id=SESSION)))
        assert [s["function"]["name"] for s in bid or ()] == \
               [s["function"]["name"] for s in voice or ()]
        #: **AND BYTE-EQUAL ON THE WIRE, NOT ONLY EQUAL BY NAME** (task 177
        #: step 4). The names are what a reader checks; what the template
        #: puts at the head of the prompt is the SERIALISED list, so a
        #: description or a parameter schema that differed between the two
        #: would leave them in different prefix families with this
        #: assertion green. The invariant is about the bytes the engine
        #: sends, so it is asserted on the bytes.
        assert json.dumps(bid, sort_keys=True) == json.dumps(voice, sort_keys=True)
