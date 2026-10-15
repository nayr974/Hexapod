"""Golden: history compaction, and the speech-grounding guard on top of it.

Ported from RRRobot `brain/tests/golden/test_compaction_labels.py`, the
compaction half of `brain/tests/golden/test_health_ops.py`, and
`brain/tests/golden/test_speech_grounding.py` at commit `fae7481`.

Disposition: `test_compaction_labels.py` 2 tests -- all 2 dropped;
`test_health_ops.py`'s 4 compaction tests -- all 4 dropped;
`test_speech_grounding.py` 5 tests -- 4 re-derived, 1 dropped. Full
mapping in `bench/13/golden/dispositions.tsv`.

**There is no history compaction in this brain.** `grep -rniE
'compact|condens' brain/src/brain/` returns nothing, and
`RunEngine._messages_for` (`brain/turn/engine.py:1703-1726`) builds a turn's
messages from `assembler.build(user_text, recall=...)` plus the tool loop's
own messages -- there is no conversation history in the request at all.
`brain.context.assembly.ContextAssembler.build` is the whole of it: a stable
prefix and a budgeted tail of live blocks, recall and the user's words.

That is not a decision recorded anywhere. `docs/rules/brain-core.md` section
11 carries the compaction rules with port notes "verbatim (plan states 12)"
and "verbatim (plan states 6k)"; `REWRITE-PLAN.md:496` says "History
compaction is append-only with periodic reseed so the cached prefix stays
valid"; and the rules doc's discrepancy D1 already records that the "reseed
at 12 turns or 6k chars" trigger the plan describes does not exist in
RRRobot either. What the port found is one step further on: neither the
compaction nor any history exists in the new brain yet, so the seven
RRRobot tests of `compact_history` and `compact_transcript` have no function
to call. They are dropped as unimplemented rather than as gone, and the gap
is a line in `docs/results/13-...`, Part C.

What survives is the *reason* compaction had a rule about silence: a
STAY_SILENT draft must never read back as something the robot SAID (the
2026-06-28 "Eyes are back..." confabulation). RRRobot persisted the whole
draft and then filtered it on four read paths; this brain persists the empty
string, which is the stronger form of the same rule and the only place it can
still be asserted. The narrower half of that guard -- a decline with prose
attached to the sentinel -- did NOT survive, and its carried test is
`test_structural_silence.py::test_a_trailing_sentinel_wake_decline_is_not_spoken`,
which is marked xfail.
"""

from __future__ import annotations

import pytest
from brain.context.recall import recall
from brain.gateway import TextDelta
from brain.store import Store
from brain.turn import ManualClock, RunEngine, SilenceHold, Turn

pytestmark = pytest.mark.asyncio

#: RRRobot's `test_speech_grounding._DRAFT` was the whole 2026-06-28 draft with
#: the sentinel on the end. Both engines classify that as prose and speak it
#: (see the xfail named above); the shape both classify as silence is the
#: sentinel alone, so that is what these two assert the persistence of.
_DECLINE = "STAY_SILENT"
_TOPIC = "the camera came back, eyes are back, the feed went dark ten hours ago"


class ScriptedGateway:
    def __init__(self, text: str) -> None:
        self.text = text

    def stream_turn(self, request):
        return self._run()

    async def _run(self):
        yield TextDelta(text=self.text)

    async def aclose(self) -> None:
        pass


@pytest.fixture
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as store:
        yield store


@pytest.fixture
def clock():
    return ManualClock(1_000.0)


async def run_a_declined_turn(store, clock, user_text: str):
    engine = RunEngine(
        store=store,
        gateway=ScriptedGateway(_DECLINE),
        broadcast=lambda s, f: None,
        clock=clock,
        silence=SilenceHold,
    )
    run_id, _ = await engine.submit(Turn(text=user_text))
    await engine.settle()
    return run_id


async def test_a_silent_run_persists_no_draft(store, clock):
    """RE-DERIVED from `test_speech_grounding.py::test_turn_spoken_flag` and
    `::test_compact_history_collapses_silent_draft`.

    Decision: `docs/rules/brain-core.md` section 4, "SILENT persistence" --
    "assistant row text `""`, meta `was_silent: true`", verbatim -- plus
    `docs/contracts/store.md`, whose `turns` row has no `meta` column. RRRobot
    persisted the draft and marked it unspoken on every read path
    (`_turn_spoken`, `lcm_grep`, `compact_history`, `compact_transcript`);
    this brain persists the empty string and the terminal state, so there is
    no draft to mis-read. The guarantee those five tests bought is asserted
    here at the write instead of four times at the reads.
    """
    run_id = await run_a_declined_turn(store, clock, f"anything to say about {_TOPIC}?")

    rows = store.query("turns", where={"run_id": run_id}, order="id asc")
    assistant = [r for r in rows if r["role"] == "assistant"]
    assert len(assistant) == 1
    assert assistant[0]["text"] == ""  # the decline is not the log
    assert "STAY_SILENT" not in assistant[0]["text"]
    assert store.query("runs", where={"run_id": run_id}, order="id asc")[-1]["state"] == "SILENT"


async def test_a_silent_run_cannot_come_back_through_recall(store, clock):
    """RE-DERIVED from `test_speech_grounding.py::test_lcm_grep_marks_silent_and_inlines_marker`
    and `::test_lcm_grep_spoken_only_excludes_the_draft`.

    Same decision. RRRobot's `lcm_grep` had to filter the unspoken row out of
    the corpus it searched -- "replaying that draft lets the resident misread
    its own unspoken prose as something it said -- the confabulation seed"
    (`compaction.py:43-52`). Here the corpus carries no assistant text for a
    declined turn at all, so the filter has nothing to filter: the user's own
    words come back, and nothing the robot did not say does.
    """
    await run_a_declined_turn(store, clock, f"anything to say about {_TOPIC}?")

    # TASK 185 STEP 1: `recall` refuses a call that names no session, and a
    # refusal returns an empty hit set -- which is exactly what this test
    # asserts, so an unscoped call here would pass for the wrong reason. The
    # session is read off the row the turn just wrote; the last assertion
    # below is the denominator that proves the corpus was searched at all.
    session_id = store.query("turns", order="id asc")[0]["session_id"]
    result = recall(store, "what did you say about the camera feed going dark",
                    session_id=session_id)
    assistant_hits = [
        h for h in result.hits if getattr(h, "role", None) == "assistant"
    ]
    assert assistant_hits == [], "a declined turn contributes nothing to recall"
    assert "STAY_SILENT" not in result.block
    # the user's own turn is still in the corpus -- a boundary, not a delete
    assert any("camera came back" in (h.text or "") for h in result.hits)
