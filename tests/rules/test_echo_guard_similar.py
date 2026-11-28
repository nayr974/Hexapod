"""TASK 360: an answer is said once across a tool call.

Turn 13306 (run r3d3c192efa21, 2026-11-01 18:32:43Z) was one assistant row
spoken in eleven clauses, two copies of one answer: request 2 wrote copy one
and a `remember_fact` call, the tool ran, and request 3 -- the post-tool
continuation -- wrote copy two with two words changed. `_EchoGuard` caught only
a LITERAL re-say and stood down at the first differing word.

THE CLAUSE STRINGS BELOW ARE THE LIVE `tts_trace`'s, VERBATIM, AND THE
SEGMENTATION IS THE LIVE ONE. Copy one's clause 0 is "Juan Atkins. The
Belleville three."; copy two splits it in two. An index-aligned comparison is
off by one from the start and scores clause 5 against clause 0 at a token-set
ratio of 0.667 (clause 6 against clause 1: 0.0), under the 0.8 bound, so a
guard that compared clause k to prior clause k would stand down and speak the
whole second copy. The rule built is CONTAINMENT: each post-tool clause's
normalised token sequence is matched against everything the run has already
said, wherever it sits (`brain.turn.echo`).

Each arm here was run against the pre-360 tree and seen to fail there.
"""

from __future__ import annotations

import pytest
from brain.gateway import ToolCallDelta, UsageDelta
from brain.store import Store
from brain.turn import ManualClock
from brain.turn.pacing import (
    MODE_FIRST_CLAUSE_HOLD,
    PacingConfig,
    SpeechProgress,
    cut_at_first_clause,
)

from tests.rules.test_tool_loop import (
    Sink,
    echo_registry,
    make_engine,
    run_turn,
    text,
)

pytestmark = pytest.mark.asyncio

#: Spelled here as literals, not imported, so the engine arms below fail on the
#: pre-360 tree by ASSERTION (copy two spoken, no row) rather than by an import
#: error; `test_the_names_are_the_modules` holds them equal to `brain.turn.echo`.
JUDGED_LITERAL = "literal"
JUDGED_SIMILAR = "similar"
JUDGED_NONE = "none"
TOOL_RESULT_ALREADY_SAID = (
    "(you have already said the above aloud; go on from there, do not say it again)")

TAGS = "[EMOTION:curious] [LOOK:ryan] "

#: Copy one, clauses 0 to 4 of the live trace.
COPY_ONE = [
    "Juan Atkins. The Belleville three.",
    "Detroit techno, started it with the other two in the early eighties.",
    "Died Friday, sixty-four.",
    "[long pause] What keeps turning it over is that the three of them were barely adults.",
    "Seventeen, eighteen, building something nobody had a word for yet.",
]
#: Copy two, clauses 5 to 10 of the live trace: post-tool, re-segmented, with
#: "Belleville Three" for "The Belleville three" and "Thursday" for "Friday".
COPY_TWO = [
    "Juan Atkins.",
    "Belleville Three.",
    "Detroit techno, started it with the other two in the early eighties.",
    "Died Thursday, sixty-four.",
    "[long pause] What keeps turning it over is that the three of them were barely adults.",
    "Seventeen, eighteen, building something nobody had a word for yet.",
]
SPOKEN_ONE = TAGS + " ".join(COPY_ONE)


class Gateway:
    """One delta list per request; a callable in a list is RUN, not yielded.

    The callable is how a test moves the manual clock in the middle of a
    stream, between two deltas, which is where a hold's timer has to fire.
    """

    def __init__(self, passes) -> None:
        self.passes = [list(p) for p in passes]
        self.requests: list[object] = []

    def stream_turn(self, req):
        self.requests.append(req)
        index = min(len(self.requests) - 1, len(self.passes) - 1)
        return self._run(self.passes[index])

    async def _run(self, items):
        for item in items:
            if callable(item):
                item()
                continue
            yield item
        yield UsageDelta(prompt_tokens=10, cached_tokens=0, completion_tokens=5)

    async def aclose(self) -> None:
        pass


def look(ident: str = "c1") -> ToolCallDelta:
    return ToolCallDelta(id=ident, name="look", arguments_json="{}")


@pytest.fixture
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as store:
        yield store


@pytest.fixture
def clock():
    return ManualClock(1_000.0)


def guard_rows(store) -> list[dict]:
    return [r["json"] for r in store.query("ledger", where={"source": "gateway"},
                                           order="id asc")
            if (r["json"] or {}).get("event") == "echo_guard"]


def said(sink: Sink) -> str:
    """Every `assistant_delta` in order: what the Pi would have spoken."""
    return "".join(f["text"] for f in sink.of("assistant_delta"))


def post_tool(sink: Sink, before: str) -> str:
    reply = said(sink)
    assert reply.startswith(before), reply
    return reply[len(before):]


# --------------------------------------------------------------------------
# the rule, on the live strings, clause by clause
# --------------------------------------------------------------------------


async def test_the_names_are_the_modules():
    from brain.turn import echo

    assert (echo.JUDGED_LITERAL, echo.JUDGED_SIMILAR, echo.JUDGED_NONE) == (
        JUDGED_LITERAL, JUDGED_SIMILAR, JUDGED_NONE)
    assert echo.TOOL_RESULT_ALREADY_SAID == TOOL_RESULT_ALREADY_SAID


async def test_every_live_copy_two_clause_is_contained_in_copy_one():
    """Clauses 5..10 each, against what had been said. Clause 8 carries the
    model's corrected fact ("Thursday") and is a re-say by design: four tokens,
    one changed, which is the one-word allowance."""
    from brain.turn.echo import contained, normalise

    for clause in COPY_TWO:
        assert contained(clause, SPOKEN_ONE), clause
    assert normalise("[long pause] The Belleville three.") == ["belleville", "three"]
    assert normalise(TAGS + "Juan Atkins.") == ["juan", "atkins"]


async def test_new_clauses_are_not_contained():
    from brain.turn.echo import contained

    for clause in ("I saved that for later.", "He was sixty-four.",
                   "Want me to put something of his on?", "Yes."):
        assert not contained(clause, SPOKEN_ONE), clause


# --------------------------------------------------------------------------
# the replay of turn 13306, on the live hold path
# --------------------------------------------------------------------------


def replay_passes(pacing: PacingConfig):
    """Request 1 (aborted at the first clause), request 2 (the rest of copy
    one and the tool call, `continue_final_message`), request 3 (copy two,
    one delta per live clause, tags first, as the live text began).

    Where request 1's abort falls depends on the opening floor, so request 2
    is whatever copy one has left after the head the engine will keep."""
    head, _ = cut_at_first_clause(SPOKEN_ONE, pacing.first_clause_min_chars)
    assert head, "the replay needs request 1 to reach a clause boundary"
    # The delta that crosses the boundary is released whole by the abort, so
    # request 1 streams the head as one delta and the rest after it, as Tier
    # A's tokens would arrive.
    request1 = [*text(head, SPOKEN_ONE[len(head):])]
    request2 = [*text(SPOKEN_ONE[len(head):]), look()]
    request3 = [*text(TAGS), *text(*[c + " " for c in COPY_TWO[:-1]]),
                *text(COPY_TWO[-1])]
    return [request1, request2, request3]


@pytest.mark.parametrize("min_s", [0.0, 1.0], ids=["floor-default", "floor-live-1.0s"])
async def test_the_replay_of_turn_13306_speaks_copy_one_only(store, clock, min_s):
    progress = SpeechProgress()
    pacing = PacingConfig(mode=MODE_FIRST_CLAUSE_HOLD, one_request=False, hold_max_s=0.0,
                          first_clause_min_s=min_s)
    gateway = Gateway(replay_passes(pacing))
    engine, sink = make_engine(store, gateway, clock, echo_registry(), pacing=pacing,
                               speech_progress=lambda sid: progress)
    run_id = await run_turn(engine, "did you hear about Juan Atkins")

    assert len(gateway.requests) == 3
    assert gateway.requests[1].continue_final_message is True
    assert gateway.requests[2].continue_final_message is False
    reply = said(sink)
    assert reply == SPOKEN_ONE, reply
    assert "Thursday" not in reply, "copy two's clause 8 went out with the re-say"
    assert reply.count("Juan Atkins") == 1
    (row,) = guard_rows(store)
    assert row["run_id"] == run_id
    assert row["judged_by"] == JUDGED_SIMILAR
    assert row["suppressed_clauses"] == 6
    assert row["suppressed_chars"] == len(TAGS + " ".join(COPY_TWO))
    health = engine.echo_guard_health()
    assert health["last"]["judged_by"] == JUDGED_SIMILAR
    assert health["last"]["suppressed_clauses"] == 6
    assert health["judged"][JUDGED_SIMILAR] == 1


# --------------------------------------------------------------------------
# the three states, and the partial
# --------------------------------------------------------------------------


ANSWER = "Juan Atkins was one of the Belleville three. He died on Friday."


async def test_a_literal_re_say_still_reads_literal(store, clock):
    gateway = Gateway([[*text(ANSWER), look()], text("\n\n" + ANSWER)])
    engine, sink = make_engine(store, gateway, clock, echo_registry())
    await run_turn(engine)
    assert said(sink) == ANSWER
    (row,) = guard_rows(store)
    assert row["judged_by"] == JUDGED_LITERAL
    assert row["suppressed_chars"] == len("\n\n" + ANSWER)
    assert row["suppressed_clauses"] == 2


async def test_a_genuine_continuation_is_released_whole_with_one_clause_held(store, clock):
    new = ["Saved that for later. ", "Want me to put ", "something of his on?"]
    gateway = Gateway([[*text(ANSWER), look()], text(*new)])
    engine, sink = make_engine(store, gateway, clock, echo_registry())
    await run_turn(engine)
    assert post_tool(sink, ANSWER) == "".join(new)
    deltas = [f["text"] for f in sink.of("assistant_delta")]
    # Request 3's first clause is the only thing held; every delta after it
    # goes out as it came.
    assert deltas[-3:] == new
    (row,) = guard_rows(store)
    assert row == {**row, "judged_by": JUDGED_NONE, "suppressed_chars": 0,
                   "suppressed_clauses": 0}


async def test_similar_first_clause_new_third_releases_from_the_third(store, clock):
    passes = [[*text(ANSWER), look()],
              text("Juan Atkins, one of the Belleville three. ", "He died on Friday. ",
                   "I saved it, so I will remember him. ", "Want to hear one?")]
    gateway = Gateway(passes)
    engine, sink = make_engine(store, gateway, clock, echo_registry())
    await run_turn(engine)
    assert post_tool(sink, ANSWER) == "I saved it, so I will remember him. Want to hear one?"
    (row,) = guard_rows(store)
    assert row["judged_by"] == JUDGED_SIMILAR
    assert row["suppressed_clauses"] == 2


# --------------------------------------------------------------------------
# the hold is bounded
# --------------------------------------------------------------------------


async def test_the_hold_releases_at_400_ms_without_a_clause_boundary(store, clock):
    seen: list[str] = []
    sink_box: list[Sink] = []

    def stall():
        clock.advance(0.399)
        seen.append(said(sink_box[0]))
        clock.advance(0.001)
        seen.append(said(sink_box[0]))

    passes = [[*text(ANSWER), look()],
              [*text("Juan Atkins and "), stall, *text("the others, later.")]]
    gateway = Gateway(passes)
    engine, sink = make_engine(store, gateway, clock, echo_registry())
    sink_box.append(sink)
    await run_turn(engine)
    assert seen[0] == ANSWER, "still held at 399 ms"
    assert seen[1] == ANSWER + "Juan Atkins and ", "released at 400 ms, no boundary"
    assert post_tool(sink, ANSWER) == "Juan Atkins and the others, later."
    (row,) = guard_rows(store)
    assert row["judged_by"] == JUDGED_NONE


# --------------------------------------------------------------------------
# the prompt side
# --------------------------------------------------------------------------


async def test_the_tool_result_line_is_in_request_3_once_and_not_before(store, clock):
    progress = SpeechProgress()
    pacing = PacingConfig(mode=MODE_FIRST_CLAUSE_HOLD, one_request=False, hold_max_s=0.0)
    gateway = Gateway(replay_passes(pacing))
    engine, _ = make_engine(store, gateway, clock, echo_registry(), pacing=pacing,
                            speech_progress=lambda sid: progress)
    await run_turn(engine)

    def count(req) -> int:
        return sum(str(m.get("content") or "").count(TOOL_RESULT_ALREADY_SAID)
                   for m in req.messages)

    assert [count(r) for r in gateway.requests] == [0, 0, 1]
    tool_message = gateway.requests[2].messages[-1]
    assert tool_message["role"] == "tool"
    assert tool_message["content"].endswith("\n" + TOOL_RESULT_ALREADY_SAID)


async def test_the_knobs_are_read_from_the_environment():
    from brain.app import Config

    cfg = Config.from_env({"BRAIN_ECHO_GUARD_SIMILARITY": "0.9",
                           "BRAIN_ECHO_GUARD_HOLD_MS": "250"})
    assert (cfg.echo_similarity, cfg.echo_hold_ms) == (0.9, 250.0)
    default = Config.from_env({})
    assert (default.echo_similarity, default.echo_hold_ms) == (0.8, 400.0)
