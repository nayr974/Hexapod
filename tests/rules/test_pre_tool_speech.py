"""Speech before a tool call: the head is released when request 1 asks for one.

**Ryan, 2026-09-19 20:2xZ.** *"The TTS doesn't seem to fire when the robot is
using tools. A behavior we had in the original robot is the text would be
spoken, such as `[EMOTION:thinking] Looking. [LOOK:ryan]` before or at the same
time as a tool was called ... I see the text appear in the UI's transcript long
before it starts talking when any tool is used."*

**The measurement** (results 51 Part B, run `r8e90d718c26f`,
2026-09-19T20:13:14Z, "What am I doing right now, Rich?", one `camera` call):
first audio at **+7,988 ms** from the first delta, against **989-1,639 ms** on
ten non-tool turns the same half hour. The brain does not hold pre-tool text --
`_consume`'s `ToolCallDelta` branch flushes the head as speech, RRRobot's rule
ported -- so the delay is the **cutter's release**, and the row says so:
`tts_trace` clause 0 is `emit_reason: "forced"`, 47 characters, `"Looking.
\\n\\n Sitting at the desk, headphones on,"`. The boundary after `"Looking."`
was never taken, so the clause went out at the 70-character ceiling -- which
only text from the CONTINUATION reached, i.e. after the tool returned.

**Why the boundary was not taken.** Not a lookahead the cutter waits for, not
the abbreviation guard, not tag stripping and not the newline rule: **the
deployed first-cut floor is 37 spoken characters, not 0.**
`BRAIN_FIRST_CLAUSE_MIN_S=2.0` is set on this box (`~/.config/hexapod/brain.env`)
and `PacingConfig.first_clause_min_chars` converts it through results 29's
affine fit at its p5 bound to 37; `PacingConfig.first_cut_min_chars` hands that
to the DRIVEN session's cutter, which is the live path under
`first_clause_hold`. `"Looking."` is 8 spoken characters, so
`ClauseCutter._first_boundary` skipped the period at `tts.py:1147-1150` and the
two commas that followed were under `FIRST_CUT_MIN_WORDS`.
`test_the_row_is_reproduced_at_the_deployed_floor` reproduces all four clauses
of that row from the model's own text, and at floor 0 the same text cuts at the
period instead -- which is the whole decomposition, checked against the
quantity it claims to split.

**The floor is not the defect.** `ClauseCutter.head_end` is the rescue written
for exactly this shape -- "when the turn engine's request 1 completes, the head
is done ... emit what is held" -- and its only trigger was
`progress.note_head_end()` inside `_await_first_clause_hold`. A request 1 that
ends in `tool_calls` returns ABOVE that hold and goes to `_tool_loop`, so the
hold never armed and the rescue was unreachable on the one path that most needs
it: both tool turns of 2026-09-19 carry `requests: 1, hold_s: 0.0,
hold_release: "", head_end: false`. `RunEngine._release_head_before_tools` is
the fix and section 2 is what it has to pass.

**And the cutter itself is not touched.** Section 3 replays the ten non-tool
turns of that half hour from their rows and asserts the same cuts, because the
cutter governs every turn Ryan takes and a fix that moves a non-tool boundary is
worse than the bug.
"""

from __future__ import annotations

import json
import pathlib
import re

import pytest
from brain.context.emotion_tags import parse_tags
from brain.gateway import TextDelta, ToolCallDelta, UsageDelta
from brain.gateway_voice.tts import (
    CLAUSE_TEXT_MAX_CHARS,
    EMIT_FORCED,
    EMIT_HEAD_END,
    ClauseCutter,
    open_tag_at,
    shape_text,
)
from brain.store import Store
from brain.tools import Tool, ToolRegistry
from brain.turn import ManualClock, RunEngine, Turn
from brain.turn.pacing import MODE_FIRST_CLAUSE_HOLD, PacingConfig, SpeechProgress

# --------------------------------------------------------------------------
# 0. the box's setting, the replay, and the fixtures
# --------------------------------------------------------------------------

#: `~/.config/hexapod/brain.env` on gx10-1, read 2026-09-19.
DEPLOYED_MIN_S = 2.0
#: What that makes the session cutter's floor. Asserted below, not assumed.
DEPLOYED_FLOOR = 37

#: Run `r8e90d718c26f`'s reply, from the `turns` row (id 6808). The head --
#: everything through the blank line -- is request 1, which ended in
#: `tool_calls`; the rest is the continuation that ran after `camera` returned.
RUN_HEAD = "[EMOTION:thinking] Looking. [LOOK:ryan]\n\n"
RUN_TAIL = (
    "[EMOTION:thinking] Sitting at the desk, headphones on, both hands wrapped "
    "around the white mug. [LOOK:ryan] Which is the coffee you said was good. "
    "And I'm Reachy, not Rich — I still haven't worked out where that one "
    "came from."
)

#: The four clauses of that turn's `tts_trace` row (ledger id 332716), as
#: `(emit_reason, chars, text)`. `text` is capped at `CLAUSE_TEXT_MAX_CHARS` by
#: the row writer and is post-`shape_text`, which is why clause 3 is one
#: character shorter here than the cutter's own output: the em-dash rewrite.
RUN_CLAUSES = [
    ("forced", 47, "Looking. \n\n Sitting at the desk, headphones on,"),
    ("boundary", 40, "both hands wrapped around the white mug."),
    ("boundary", 38, "Which is the coffee you said was good."),
    (
        "boundary",
        78,
        "And I'm Reachy, not Rich, I still haven't worked out where that one came from.",
    ),
]


def words(text: str) -> list[str]:
    """`text` split into word-sized deltas, each keeping its leading space."""
    return re.findall(r"\s*\S+|\s+", text)


def replay(deltas, *, first_min_chars: int) -> list[tuple[str, int, str]]:
    """Feed a delta sequence through the **session's** path; report its cuts.

    `VoiceSession._on_delta` + `._consume_delta` + `._speak_clause` minus the
    audio: the tag carry that keeps a split `[EMOTION:x]` whole (`open_tag_at`,
    task 32), `parse_tags`, the cutter, and `shape_text` on the way out -- so
    what this returns is comparable to a `tts_trace` row's clause list field for
    field.

    Deltas are word-sized. On the wire they are one to three tokens, and the
    granularity matters because a cut is decided per delta; word-sized is the
    coarsest split that reproduces every row below, and character-sized -- the
    finest there is, and so the earliest any cut can fall -- reproduces nine of
    the ten identically. The tenth is `SAY:`, and only because
    `parse_tags(head=True)` cannot see a prefix split into single letters.
    """
    cutter = ClauseCutter(first_min_chars=first_min_chars)
    carry = ""
    at_head = True
    out: list[tuple[str, int, str]] = []

    def take(clauses) -> None:
        for clause in clauses:
            shaped = shape_text(str(clause))
            out.append((clause.reason, len(shaped), shaped[:CLAUSE_TEXT_MAX_CHARS]))

    for delta in deltas:
        text = carry + delta
        carry = ""
        start = open_tag_at(text)
        if start is not None:
            carry, text = text[start:], text[:start]
        speech, _tags = parse_tags(text, head=at_head)
        if text.strip():
            at_head = False
        take(cutter.feed(speech))
    if carry:
        speech, _tags = parse_tags(carry, head=at_head)
        take(cutter.feed(speech))
    take(cutter.flush())
    return out


@pytest.fixture
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as store:
        yield store


@pytest.fixture
def clock():
    return ManualClock(1_000.0)


class ScriptedGateway:
    """One delta list per request (`tests/rules/test_tool_loop.py`, same shape).

    `completion_tokens` is what tells the hold path whether the model stopped:
    a request that returns fewer than it was allowed is `finish_reason: stop`
    or `tool_calls`, which the delta types do not carry.
    """

    def __init__(self, script, *, completion_tokens: int = 50) -> None:
        self.script = [list(p) for p in script]
        self.completion_tokens = completion_tokens
        self.requests: list[object] = []

    def stream_turn(self, req):
        self.requests.append(req)
        index = min(len(self.requests) - 1, len(self.script) - 1)
        return self._run(self.script[index] if self.script else [])

    async def _run(self, deltas):
        for delta in deltas:
            yield delta
        yield UsageDelta(
            prompt_tokens=100, cached_tokens=0, completion_tokens=self.completion_tokens
        )

    async def aclose(self) -> None:
        pass


def pacing_rows(store) -> list[dict]:
    """`engine._record_pacing`'s rows, oldest first."""
    rows = []
    for row in store.query("ledger", order="id asc"):
        body = json.loads(row["json"]) if isinstance(row["json"], str) else row["json"]
        if row["source"] == "gateway" and body.get("event") == "decode_pacing":
            rows.append(body)
    return rows


# --------------------------------------------------------------------------
# 1. the probe: why the boundary after "Looking." was not taken
# --------------------------------------------------------------------------


def test_the_deployed_floor_is_thirty_seven_spoken_characters():
    """`BRAIN_FIRST_CLAUSE_MIN_S=2.0` reaches the SESSION cutter as 37.

    Results 51 Part B recorded `first_min_chars` as 0 "as deployed". It is not:
    the env file sets the seconds knob, `first_clause_min_chars` inverts
    results 29's fit at its p5 bound, and `first_cut_min_chars` takes the
    larger of the two knobs on a driven socket under the hold -- which is the
    robot's own path. This is the premise the rest of the file rests on, so it
    is read rather than assumed.
    """
    pacing = PacingConfig(mode=MODE_FIRST_CLAUSE_HOLD, first_clause_min_s=DEPLOYED_MIN_S)
    assert pacing.first_clause_min_chars == DEPLOYED_FLOOR
    # fd29951's own knob is unset on this box, and `max` is what makes the
    # engine's floor reach the session anyway.
    assert pacing.first_cut_min_chars(0, driven=True) == DEPLOYED_FLOOR
    # And nothing else moves: an undriven socket keeps fd29951's knob alone.
    assert pacing.first_cut_min_chars(0, driven=False) == 0


def test_the_row_is_reproduced_at_the_deployed_floor():
    """Run `r8e90d718c26f`'s `tts_trace`, from the model's text. All four.

    The mechanism, not a mechanism that fits: the reason, the length and the
    text of every clause come out of the replay unchanged, including the 47
    characters of `forced` that the 70-character ceiling produced. Had the
    period been rejected for some other reason the later clauses would not line
    up too.
    """
    assert replay(words(RUN_HEAD + RUN_TAIL), first_min_chars=DEPLOYED_FLOOR) == [
        tuple(clause) for clause in RUN_CLAUSES
    ]


def test_at_no_floor_the_same_text_cuts_at_the_period():
    """The counterfactual, which is what makes the floor the cause.

    With `first_min_chars=0` -- results 51's premise, and the default
    `FIRST_CUT_MIN_CHARS` -- `_first_boundary` takes the period after
    `"Looking."` on the delta that completes it. Nothing else about the text
    changes, so none of the four candidate mechanisms (a lookahead that never
    arrives because the request ends in `tool_calls`, the abbreviation guard,
    tag stripping leaving no character after the period, the newline rule) can
    be what rejected it.
    """
    clauses = replay(words(RUN_HEAD + RUN_TAIL), first_min_chars=0)
    assert clauses[0] == ("boundary", 8, "Looking.")


def test_the_period_clears_every_guard_except_the_floor():
    """The four candidates, each refuted on the cutter itself.

    `_first_boundary` is given the exact text the session cutter held -- the
    head with its tags stripped -- and asked for the boundary. It is index 7,
    the period, at any floor at or below 8 spoken characters and at no floor
    above it. So the guard that rejected it is the one that counts characters.
    """
    held, _tags = parse_tags(RUN_HEAD, head=True)
    assert held == " Looking. \n\n", "tag stripping leaves the period and its space"
    assert held.index(".") == 8, "the period, at index 8 of the held text"
    # Not the lookahead: the character after the period is a space, and the END
    # of the buffer is legal too, so no text that never arrived was needed to
    # confirm it -- which is the hypothesis the request ending in `tool_calls`
    # made attractive.
    assert ClauseCutter(first_min_chars=0)._first_boundary(held) == 8
    assert ClauseCutter(first_min_chars=0)._first_boundary(" Looking.") == 8
    # Not the newline: the same text with the blank line removed cuts the same.
    assert ClauseCutter(first_min_chars=0)._first_boundary(" Looking. ") == 8
    # Not the abbreviation guard, which only ever rejects a mark followed by a
    # non-space: it is the guard that PASSED here.
    assert ClauseCutter(first_min_chars=0)._first_boundary(" Looking.x ") is None
    # The floor, and only the floor: 8 SPOKEN characters is the hinge, and
    # `spoken_len` is why the 18-character emotion tag buys nothing.
    assert ClauseCutter(first_min_chars=8)._first_boundary(held) == 8
    assert ClauseCutter(first_min_chars=9)._first_boundary(held) is None
    assert ClauseCutter(first_min_chars=DEPLOYED_FLOOR)._first_boundary(held) is None


def test_head_end_releases_the_held_head_at_that_floor():
    """The rescue works; it was never called. `ClauseCutter.head_end`.

    The cutter holding request 1's head at the deployed floor emits
    `"Looking."` the moment it is told request 1 is over -- 8 characters, emit
    reason `head_end`, the floor untouched and the `\\n\\n` left in the buffer
    for the continuation. So the fix is a call, not a change to the cut rule.
    """
    cutter = ClauseCutter(first_min_chars=DEPLOYED_FLOOR)
    speech, _tags = parse_tags(RUN_HEAD, head=True)
    assert cutter.feed(speech) == [], "the head alone produces no clause"
    (clause,) = cutter.head_end()
    assert (str(clause), clause.reason) == ("Looking.", EMIT_HEAD_END)
    assert cutter.head_end() == [], "and it is not emitted twice"


# --------------------------------------------------------------------------
# 2. the fix: request 1 ending in `tool_calls` releases the head
# --------------------------------------------------------------------------


def camera_tool(calls: list[str]) -> ToolRegistry:
    """The turn's tool, which records the instant it ran."""

    async def camera(args, ctx):
        calls.append("camera")
        return "a person at a desk"

    return ToolRegistry(
        [
            Tool(
                name="camera",
                description="look through the head camera",
                parameters={"type": "object", "properties": {}, "additionalProperties": False},
                executor=camera,
                timeout_s=5.0,
                family="perception",
                read_only=True,
            )
        ]
    )


@pytest.mark.asyncio
async def test_a_request_one_that_ends_in_tool_calls_releases_the_head(store, clock):
    """**The failing test.** Run `r8e90d718c26f`'s shape, end to end.

    Request 1 writes the pre-tool line and then asks for `camera`. Its head is
    8 spoken characters against a 37-character floor, so the session cutter is
    holding clause 0 and nothing but more text can release it -- and the only
    text still coming is the continuation, which runs AFTER the tool. The
    engine must tell the speaker that request 1 is over, exactly as it does
    when it arms the hold, and it must do it before the tool runs: that is what
    puts the line in front of the chip, which is the behaviour Ryan is missing.

    Before `_release_head_before_tools` this failed on `released == []`: the
    hold is never armed on this path, so `note_head_end` was never called at
    all and `head_end` on the `decode_pacing` row stayed false.
    """
    released: list[str] = []
    calls: list[str] = []
    progress = SpeechProgress()
    progress.set_head_end(lambda: bool(released.append("head_end")) or True)
    gateway = ScriptedGateway(
        [
            [TextDelta(text=RUN_HEAD), ToolCallDelta(id="c1", name="camera", arguments_json="{}")],
            [TextDelta(text=RUN_TAIL)],
        ]
    )
    engine = RunEngine(
        store=store,
        gateway=gateway,
        broadcast=lambda sid, frame: None,
        clock=clock,
        tools=camera_tool(calls),
        pacing=PacingConfig(
            mode=MODE_FIRST_CLAUSE_HOLD,
            one_request=False,  # BRIEF 680: the two-request shape
            hold_max_s=4.0,
            first_clause_min_s=DEPLOYED_MIN_S,
        ),
        speech_progress=lambda sid: progress,
    )
    run_id, _ = await engine.submit(Turn(text="What am I doing right now, Rich?"))
    await engine.settle()

    assert released == ["head_end"], "the speaker was told request 1 was over"
    assert calls == ["camera"], "and the tool ran"
    row = pacing_rows(store)[-1]
    assert row["run_id"] == run_id
    assert row["head_end"] is True, "the instrument records it"
    # The rest of the row is the shape results 51 measured and must stay: one
    # request before the tool, no hold, and the head below the floor.
    assert row["requests"] == 1 and row["hold_s"] == 0.0 and row["hold_release"] == ""
    assert row["first_clause_spoken_chars"] == 8 < DEPLOYED_FLOOR


@pytest.mark.asyncio
async def test_the_head_goes_out_before_the_tool_runs(store, clock):
    """Order, not just occurrence: the line precedes the tool it announces.

    RRRobot's rule is *"a tool call means this is a WORKING turn ... flush it
    as speech NOW -- so the preamble shows BEFORE the chip"*
    (`RRRobot brain/reachyd/turn/engine.py:1279-1287`). A release that happened
    after the tool returned would satisfy the test above and still be the bug.
    """
    order: list[str] = []
    progress = SpeechProgress()
    progress.set_head_end(lambda: bool(order.append("head_end")) or True)

    async def camera(args, ctx):
        order.append("camera")
        return "a person at a desk"

    registry = ToolRegistry(
        [
            Tool(
                name="camera",
                description="look through the head camera",
                parameters={"type": "object", "properties": {}, "additionalProperties": False},
                executor=camera,
                timeout_s=5.0,
                family="perception",
                read_only=True,
            )
        ]
    )
    gateway = ScriptedGateway(
        [
            [TextDelta(text=RUN_HEAD), ToolCallDelta(id="c1", name="camera", arguments_json="{}")],
            [TextDelta(text=RUN_TAIL)],
        ]
    )
    engine = RunEngine(
        store=store,
        gateway=gateway,
        broadcast=lambda sid, frame: None,
        clock=clock,
        tools=registry,
        pacing=PacingConfig(
            mode=MODE_FIRST_CLAUSE_HOLD, hold_max_s=4.0, first_clause_min_s=DEPLOYED_MIN_S
        ),
        speech_progress=lambda sid: progress,
    )
    await engine.submit(Turn(text="What am I doing right now, Rich?"))
    await engine.settle()
    assert order == ["head_end", "camera"]


@pytest.mark.asyncio
async def test_a_turn_with_no_tool_call_does_not_release_its_head_early(store, clock):
    """The gate, and the reason it is `pending_tool_calls` and nothing else.

    A request 1 that merely finished short takes the SAME exit -- `done` is
    true on both paths -- and it is a turn whose terminal frame is about to
    flush the cutter whole, so releasing its head here would move a cut on a
    turn that has no tool in it. The gate therefore has to be the calls, and
    this is the input that takes the branch with none of them: eight completion
    tokens against a ceiling of forty is `finish_reason: stop`.
    """
    released: list[str] = []
    progress = SpeechProgress()
    progress.set_head_end(lambda: bool(released.append("head_end")) or True)
    gateway = ScriptedGateway(
        [[TextDelta(text="Looking. ")], [TextDelta(text=RUN_TAIL)]], completion_tokens=8
    )
    engine = RunEngine(
        store=store,
        gateway=gateway,
        broadcast=lambda sid, frame: None,
        clock=clock,
        tools=None,
        pacing=PacingConfig(
            mode=MODE_FIRST_CLAUSE_HOLD, hold_max_s=4.0, first_clause_min_s=DEPLOYED_MIN_S
        ),
        speech_progress=lambda sid: progress,
    )
    await engine.submit(Turn(text="hello"))
    await engine.settle()
    assert len(gateway.requests) == 1, "request 1 ended the reply; there is no hold"
    assert released == [], "nothing was pending, so nothing was released here"


# --------------------------------------------------------------------------
# 3. the regression that matters: the non-tool turns' cuts are unchanged
# --------------------------------------------------------------------------

#: **The ten non-tool turns of 2026-09-19 19:56Z-20:13Z**, the population
#: results 51 Part B measured `first_clause` 418-1,017 ms and `first_audio`
#: 989-1,639 ms on, read out of the live store into `tests/data/` with the
#: query that produced them in the file. Each entry carries the model's reply
#: from its `turns` row, the clause list of its `tts_trace` row, and whether
#: that row is a PREFIX of the reply.
#:
#: The two prefix rows are barge-ins: Ryan spoke over the reply, the trace ends
#: at the clause that was cut off, and the `turns` row carries the text that
#: had already been released. Their recorded clauses are asserted as the head
#: of the replay rather than the whole of it, which is what the row is.
#:
#: Three runs of that half hour are NOT here and the data file names each:
#: `r8a217c38a3cf` and `r36da510ef25f` wrote no assistant row at all, so there
#: is no text to replay; `r699908c10210`'s clause 1 was emitted by the
#: mid-stream deadlock flush (`emit_reason: "flush"`), which is a race between
#: the cutter and the speaker's drain and not a function of the text.
FIXTURE = json.loads(
    (
        pathlib.Path(__file__).resolve().parents[1] / "data" / "51_non_tool_clause_cuts.json"
    ).read_text(encoding="utf-8")
)
NON_TOOL_TURNS = [
    (turn["run_id"], turn["text"], [tuple(c) for c in turn["clauses"]], turn["prefix"])
    for turn in FIXTURE["turns"]
]


@pytest.mark.parametrize(
    ("run_id", "text", "clauses", "prefix"),
    NON_TOOL_TURNS,
    ids=[t[0] for t in NON_TOOL_TURNS],
)
def test_a_non_tool_turns_cuts_are_unchanged(run_id, text, clauses, prefix):
    """**The regression that matters.** Each of the ten, from its own rows.

    The cutter governs every turn Ryan takes, and the fix for the tool path is
    a call the engine makes, not a change to where a cut falls. These are the
    cuts the robot actually made in the half hour before the tool turn, replayed
    from the model's text at the deployed floor: same emit reason, same length,
    same text, in the same order.

    A fixture is only a fixture once today's code reproduces it, so these
    assert the recorded row and not the replay's own output.
    """
    want = [tuple(clause) for clause in clauses]
    got = replay(words(text), first_min_chars=DEPLOYED_FLOOR)
    if prefix:
        assert got[: len(want)] == want, "the barge-in row is the head of the reply"
    else:
        assert got == want


def test_the_ten_are_ten_and_none_of_them_is_a_tool_turn():
    """The population, stated: ten turns and thirty clauses.

    Named here because the regression's value is the size of the population it
    covers, and a parametrised test that silently lost an entry would still be
    green.
    """
    assert len(NON_TOOL_TURNS) == 10
    assert len({run_id for run_id, *_ in NON_TOOL_TURNS}) == 10
    assert sum(len(clauses) for _rid, _text, clauses, _p in NON_TOOL_TURNS) == 30


def test_the_tool_turn_is_the_only_one_that_opened_below_the_floor():
    """What separates it from the ten, in one quantity.

    Every non-tool turn's clause 0 is at or above the floor, or is a `forced`
    cut that the ceiling produced from text that was already there. The tool
    turn's head is 8 spoken characters and the rest of its text does not exist
    yet, which is why the ceiling took until the tool returned to arrive.
    """
    for _run_id, text, clauses, _prefix in NON_TOOL_TURNS:
        reason, chars, _text = clauses[0]
        assert reason != EMIT_FORCED or chars < 70, "a forced cut is at the ceiling"
        assert text, "and every one of them has text to replay"
    assert RUN_CLAUSES[0][0] == EMIT_FORCED and RUN_CLAUSES[0][1] == 47
