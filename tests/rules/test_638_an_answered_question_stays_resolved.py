"""Brief 638 (4): a question he has answered stays resolved.

The instance: after his second answer the inner life minted the same
question about the glow again and again (its WONDER, its IDEA, the
subconscious's `add`, the `note_curiosity` tool, the topic page's gap), each
under a new ident. Now every writer of a question asks `curiosity.answered`
first: a question his stored answer already covers -- its content words held
by the answered question and his words -- is not written; a new question on
the topic asks something the answer does not hold, and is. The inner life is
shown what he has answered, with his words.

No date literal; synthetic fixtures shaped like the instance.
"""

from __future__ import annotations

from typing import Any

import pytest

from mind import curiosity

from .test_638_an_answer_he_gives_resolves_it import (
    ANSWER,
    SIBLING,
    row,
    seed,
    start,
    turn,
)


@pytest.fixture()
def store(tmp_path):
    from brain.store import Store

    with Store.open(tmp_path / "bench-638b.db") as handle:
        yield handle

#: The same question again, in the inner life's words after his answer.
AGAIN = "What is that green glow on the desk at night?"
#: A genuinely new question on the topic: his answer does not say this.
NEW = "Does the mouse charger's light blink while charging, or stay steady once full?"


async def answered(store: Any) -> tuple[str, float]:
    """His answer, stored as the judgement (or any caller of the asked
    route) stores it: resolved with his words, his turn as its source."""
    t0 = start(store)
    key = seed(store, "curiosity.what-is-the-green-glow-on-the-desk", SIBLING, born=t0 - 3600)
    his = turn(store, "user", ANSWER, run_id="r-1", source="voice")
    assert curiosity.resolve(store, key, ANSWER, now=t0, via=curiosity.ROUTE_ASKED,
                             source=f"turn:{his}")["ok"]
    return key, t0


def open_questions(store: Any) -> list[str]:
    return [str(r.get("question")) for _k, r in curiosity.open_rows(store)]


@pytest.mark.asyncio
async def test_THE_SAME_QUESTION_IS_NOT_MINTED_AGAIN_AND_A_NEW_ONE_IS(store):
    """`curiosity.add` (the subconscious, the page's gap) and the inner
    life's WONDER (`route_effects.note_curiosity_outcome`) both refuse the
    same question once he has answered it, and both mint a new one.

    MUTATION IT REDS ON: no guard on a writer; a guard that refuses every
    question on the topic (the new one dropped); a guard reading the
    question AND his answer (BRIEF 879 (a): the question alone)."""
    from brain.mind_loop import route_effects

    key, t0 = await answered(store)
    got = curiosity.add(store, AGAIN, now=t0 + 60, origin="subconscious")
    assert got["action"] == "dropped" and key in got["why"]
    outcome, landed = route_effects.note_curiosity_outcome(store, AGAIN, now=t0 + 60,
                                                           why="inner_life", rests_on="guess")
    assert (outcome, landed) == (route_effects.WONDER_ANSWERED, None)
    #: BRIEF 879 (a): the match reads stored QUESTIONS only, never his
    #: answer's words: a question sharing words only with his answer (as an
    #: overheard "answer" made the Aeonglass row cover 56003) asks anew.
    restated = "Is it the mouse charger making that green glow?"
    assert curiosity.answered(store, restated) == ""
    assert AGAIN not in open_questions(store)

    assert curiosity.add(store, NEW, now=t0 + 120, origin="subconscious")["action"] == "added"
    other = "Where does he keep the spare batteries for the mouse?"
    outcome, landed = route_effects.note_curiosity_outcome(store, other, now=t0 + 120,
                                                           why="inner_life", rests_on="guess")
    assert outcome == route_effects.WONDER_MINTED and landed
    assert NEW in open_questions(store) and other in open_questions(store)
    assert row(store, key)["status"] == curiosity.RESOLVED, "never written over"
    assert curiosity.answered(store, AGAIN) == key
    assert curiosity.answered(store, NEW) == ""


@pytest.mark.asyncio
async def test_THE_TOOL_IS_TOLD_HIS_ANSWER_AND_THE_PASS_IS_SHOWN_IT(store):
    """The `note_curiosity` tool (the robot's own, in a reply or a pass) is
    told his answer instead of noting the question again; the inner life's
    frame carries what he answered, with his words.

    MUTATION IT REDS ON: the tool writing the answered question open again
    (its upsert over the resolved row); the block left out of the frame."""
    from brain.mind_loop import inner_life
    from brain.tools import ToolContext
    from brain.tools import memory as memory_tool
    from brain.tools.config import ToolsConfig

    key, _t0 = await answered(store)
    tools = {t.name: t for t in memory_tool.build(ToolsConfig())}
    ctx = ToolContext(store=store, session_id="reachy", run_id="r-tool")
    out = await tools["note_curiosity"].executor({"question": SIBLING}, ctx)
    assert out["status"] == "answered" and ANSWER in out["note"]
    assert row(store, key)["status"] == curiosity.RESOLVED

    from brain.mind_loop.loop import MindConfig, MindLoop

    loop = MindLoop(store=store, gateway=None, engine=None, config=MindConfig(enabled=True),
                    clock=lambda: _t0)
    frame = inner_life.InnerLife(loop)._frame_for(inner_life.quiet_trigger(0.5))
    block = inner_life.answered_block(store)
    assert block.startswith(inner_life.ANSWERED_HEAD) and block in frame
    assert SIBLING in block and ANSWER in block
