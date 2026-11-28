"""Brief 678: the morning briefing is a want of its own -- arm (4), which stays.

(4) Asked, the reply reads it: 11-25's "Fair enough. Let me look." ended on a
promise after an acknowledgement, no call was made, and 670's continuation
read only a reply's OPENING -- now a reply that ends on a promise is continued
and the call is made.

BRIEF 678b moved (1)-(3), (5) and (6) off the ritual onto the briefing job's
daily task: `test_678b_the_briefing_is_his_daily_task.py`.
"""

from __future__ import annotations

import pytest
from brain.gateway import TextDelta, ToolCallDelta
from brain.store import Store


@pytest.fixture
def store(tmp_path):
    with Store.open(tmp_path / "hexapod-678.db") as handle:
        yield handle


# ====================================================================== (4)


@pytest.mark.asyncio
async def test_asked_for_it_the_reply_that_ends_on_a_promise_makes_the_call(store):
    from tests.rules.test_645_a_lookup_starts_early_and_folds_into_the_reply import (
        Gateway,
        engine_for,
        his_turn,
        judged,
        judgement_done,
        spoken,
    )
    from tests.rules.test_tool_loop import tool

    reads: list = []

    async def briefing_read(args, ctx):
        reads.append(ctx.turn_source)
        return {"ok": True, "stories": ["King tides and storms up the coast."]}

    #: 11-25 15:58:00Z, run rf00f2d556ecc, verbatim: no call, no continuation.
    gateway = Gateway([[TextDelta(text="[EMOTION:happy] Fair enough. Let me look.")],
                       [ToolCallDelta(id="c1", name="briefing_read", arguments_json="{}")],
                       [TextDelta(text=" King tides are meeting storms up the coast.")]],
                      judge=judged())
    engine, sink = engine_for(store, gateway, [tool("briefing_read", briefing_read,
                                                    family="briefing", read_only=True)])
    engine.history_gate = lambda sid: judgement_done(engine)
    await his_turn(engine, "Yeah, that one.")
    assert reads, "the briefing was read on the turn he asked"
    assert spoken(sink).endswith("King tides are meeting storms up the coast.")


def test_the_end_of_a_reply_is_read_for_a_promise():
    from brain.context.history import ends_on_promise, opens_with_promise

    for text in ("[EMOTION:happy] Fair enough. Let me look.",
                 "Something for you? Let me check what I've got.",
                 "Sure thing. One sec."):
        assert ends_on_promise(text) and not opens_with_promise(text), text
    for text in ("It's in the blue tin, I think.", "Let me look. It's raining.", ""):
        assert not ends_on_promise(text), text
