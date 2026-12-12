"""Task 13 Part E: the session's history in the stable prefix.

`REWRITE-PLAN.md:496-503` ("History compaction is append-only with periodic
reseed so the cached prefix extends past the system prompt ... reseed when the
appended history crosses one 1,600-token attention block (task 01's cache
granularity)"), `docs/rules/brain-core.md` section 8 ("History placement":
history rows precede the per-turn user message), section 5 ("History snapshot
precedes persist") and section 11 (the compaction shape, and what of it is
carried -- see `brain/context/history.py`).

The block is the engine's own (`BLOCK_TOKENS`, 1,568 on gx10-1), never a
literal, and the tokenizer is the same deterministic word-budget stub
`tests/rules/test_context.py` uses, so the arithmetic here is checkable by
hand. The one test that talks to Tier A is marked `live` and skips when the
tier is down.
"""

from __future__ import annotations

import asyncio
import pathlib
import time

import pytest
from brain.context import (
    BLOCK_TOKENS,
    DEFAULT_ROBOT_LABEL,
    HISTORY_HEADER,
    SILENT_MARKER,
    SUMMARY_RETRY_MAX_S,
    SUMMARY_RETRY_MIN_S,
    ContextAssembler,
    HistorySource,
    PrefixAligner,
    SessionHistory,
    summary_deadline_s,
    summary_state_key,
)
from brain.store import Store

from tests.conftest import OFFLINE_TIER_A
from tests.rules.live_state import no_live_state_dir  # noqa: F401

REPO = pathlib.Path(__file__).resolve().parents[2]
PROMPTS = REPO / "prompts"
SESSION = "reachy"
#: BRIEF 971: the history's default robot label (the robot's name, lower case).
LABEL = DEFAULT_ROBOT_LABEL


def stub_tokens(text: str) -> int:
    """`tests/rules/test_context.py`'s stub, verbatim: words / 0.75."""
    return int(round(len(text.split()) / 0.75))


def assembler(store=None, **kw) -> ContextAssembler:
    """Everything above the Part E.2 section is about the `spend_down` layout,
    which is still a supported one, so it is pinned here rather than left to
    the default (`per_turn` since task 14 Part E.2)."""
    kw.setdefault("history_layout", "spend_down")
    return ContextAssembler(
        PROMPTS, count_tokens=stub_tokens,
        history=HistorySource(store) if store is not None else None, **kw)


def aligned(asm: ContextAssembler) -> ContextAssembler:
    asm.align(stub_tokens)
    return asm


# -- the store fixture ------------------------------------------------------
@pytest.fixture()
def store(tmp_path):
    st = Store.open(tmp_path / "hexapod.db")
    yield st
    st.close()


def say(store, session: str, run: str, user: str, reply: str | None,
        *, speaker: str | None = None) -> None:
    """One exchange, persisted the way `RunEngine` persists one.

    User row first ("persist the user turn BEFORE acking", rules section 5),
    assistant row at `_finalize`. `reply=None` is the run that never wrote one
    (the superseded-merge abort); `reply=""` is a SILENT run, which this brain
    persists as the empty string.
    """
    store.append("turns", {"session_id": session, "role": "user", "text": user,
                           "speaker": speaker, "run_id": run}, writer="test")
    if reply is not None:
        store.append("turns", {"session_id": session, "role": "assistant",
                               "text": reply, "run_id": run}, writer="test")


# -- what goes in the block -------------------------------------------------
def test_a_turn_joins_the_history_only_once_its_run_is_terminal(store):
    asm = aligned(assembler(store))
    say(store, SESSION, "r1", "what is the kitchen light doing", "it is off")
    # The in-flight turn: its user row is written before the reply exists.
    store.append("turns", {"session_id": SESSION, "role": "user",
                           "text": "and the hallway", "run_id": "r2"}, writer="test")

    built = asm.build("and the hallway", session_id=SESSION)
    system = built.messages[0]["content"]

    assert built.history_turns == 2, "only the terminal run's two rows"
    assert "what is the kitchen light doing" in system
    assert "it is off" in system
    # Rules section 5, "History snapshot precedes persist": the live turn is in
    # the tail, once, and not in the history as well.
    assert system.count("and the hallway") == 0
    assert built.messages[1]["content"].count("and the hallway") == 1


def test_the_block_sits_between_the_prelude_and_the_tail(store):
    asm = aligned(assembler(store, prelude="## Daily prelude\n\nToday is a day."))
    say(store, SESSION, "r1", "hello", "hi")
    built = asm.build("next", session_id=SESSION)
    system = built.messages[0]["content"]

    assert system.index("## Daily prelude") < system.index(HISTORY_HEADER)
    # And above the last block boundary: the tail is the *user* message.
    assert HISTORY_HEADER not in built.messages[1]["content"]
    assert system.startswith(asm.aligned.text[:200])


def test_role_labels_are_the_speaker_and_the_robot(store):
    asm = aligned(assembler(store, history_robot_label="reachy"))
    say(store, SESSION, "r1", "morning", "morning to you", speaker="ryan")
    say(store, SESSION, "r2", "and again", "and again", speaker=None)
    lines = asm.build("x", session_id=SESSION).messages[0]["content"].splitlines()

    assert "ryan: morning" in lines
    assert "reachy: morning to you" in lines
    assert "user: and again" in lines, "`compaction.py:_who`: 'user' with no speaker"


def test_a_silent_run_replays_as_the_marker_not_as_a_reply(store):
    """`compaction.py:43-52`, verbatim: 'replaying that draft lets the resident
    misread its own unspoken prose as something it said'."""
    asm = aligned(assembler(store))
    say(store, SESSION, "r1", "someone else was talking", "")
    system = asm.build("x", session_id=SESSION).messages[0]["content"]
    assert f"{LABEL}: {SILENT_MARKER}" in system


def test_a_run_that_never_wrote_a_reply_does_not_wedge_the_region(store):
    """The superseded-merge abort (rules section 5, D10): no assistant row. The
    pending user row is flushed as it stands when a later run appears, so one
    missing reply cannot stop every turn after it from being replayed."""
    asm = aligned(assembler(store))
    say(store, SESSION, "r1", "first thing", None)
    say(store, SESSION, "r2", "second thing", "answered")
    system = asm.build("x", session_id=SESSION).messages[0]["content"]
    assert "first thing" in system
    assert "second thing" in system
    assert "answered" in system


def test_a_turn_is_one_collapsed_line_and_is_clipped(store):
    asm = aligned(assembler(store, history_turn_chars=40))
    say(store, SESSION, "r1", "# a heading\nand a second line", "x" * 200)
    body = asm.build("x", session_id=SESSION).messages[0]["content"]
    line = next(ln for ln in body.splitlines() if ln.startswith("user: "))
    assert line == "user: a heading and a second line", "collapsed, and no leading #"
    reply = next(ln for ln in body.splitlines() if ln.startswith(f"{LABEL}: "))
    assert len(reply) == len(f"{LABEL}: ") + 40 and reply.endswith("…")


def test_no_session_id_is_the_prompt_this_brain_sent_before(store):
    asm = aligned(assembler(store))
    say(store, SESSION, "r1", "hello", "hi")
    built = asm.build("x")
    assert built.history_turns == 0
    assert built.messages[0]["content"] == asm.aligned.text
    assert built.prefix_tokens == asm.aligned.tokens_after


def test_history_is_per_session(store):
    asm = aligned(assembler(store))
    say(store, SESSION, "r1", "the robot's own session", "yes")
    say(store, "partf-probe", "r2", "a probe session", "also yes")
    robot = asm.build("x", session_id=SESSION).messages[0]["content"]
    probe = asm.build("x", session_id="partf-probe").messages[0]["content"]
    assert "the robot's own session" in robot and "a probe session" not in robot
    assert "a probe session" in probe and "the robot's own session" not in probe


# -- the block arithmetic ---------------------------------------------------
def test_the_region_is_sealed_on_a_whole_block_and_the_prefix_still_is(store):
    asm = aligned(assembler(store))
    base = asm.aligned.tokens_after
    assert base % BLOCK_TOKENS == 0

    say(store, SESSION, "r1", "one question", "one answer")
    built = asm.build("x", session_id=SESSION)
    assert asm.histories[SESSION].needs_reseal, "a fresh region has no seal yet"

    asm.seal_history(SESSION, stub_tokens)
    built = asm.build("x", session_id=SESSION)
    system = built.messages[0]["content"]
    assert stub_tokens(system) % BLOCK_TOKENS == 0
    assert stub_tokens(system) == base + BLOCK_TOKENS
    assert built.history_blocks == 1
    assert built.prefix_tokens == base + BLOCK_TOKENS


def test_appending_spends_the_padding_and_does_not_move_the_seal(store):
    """The whole cache argument: the region grows *inside* its block, so every
    byte below the growth point is untouched and the prefix keeps ending on a
    boundary."""
    asm = aligned(assembler(store))
    say(store, SESSION, "r1", "one question", "one answer")
    asm.build("x", session_id=SESSION)
    asm.seal_history(SESSION, stub_tokens)
    first = asm.build("x", session_id=SESSION).messages[0]["content"]
    region = asm.histories[SESSION]
    filler_before = region.filler_words

    say(store, SESSION, "r2", "a second question", "a second answer")
    second = asm.build("x", session_id=SESSION).messages[0]["content"]

    assert region.sealed_blocks == 1, "no reseal: the padding paid for it"
    assert region.filler_words < filler_before
    assert stub_tokens(second) == stub_tokens(first), "the region did not grow"
    # Append-only: the new prompt agrees with the old one up to where the old
    # text stopped, which is what `cached_tokens` counts.
    grew_at = first.index(f"{LABEL}: one answer") + len(f"{LABEL}: one answer")
    assert second[:grew_at] == first[:grew_at]


def test_a_region_that_outgrows_its_padding_reseals_one_block_higher(store):
    asm = aligned(assembler(store))
    base = asm.aligned.tokens_after
    say(store, SESSION, "r1", "q", "a")
    asm.build("x", session_id=SESSION)
    asm.seal_history(SESSION, stub_tokens)
    region = asm.histories[SESSION]

    # Enough exchanges to eat the whole block of padding. One giant turn cannot
    # do it: `HISTORY_TURN_CHARS` clips a replayed turn at 1,200 chars, which is
    # the RRRobot cap (`compaction.py:20`) and the bound on the region's growth
    # rate.
    for i in range(8):
        say(store, SESSION, f"r{i + 2}", f"question {i}", "word " * 400)
        asm.build("x", session_id=SESSION)
    assert region.needs_reseal

    reseed = asm.seal_history(SESSION, stub_tokens)
    assert reseed is not None
    assert reseed.blocks_after > reseed.blocks_before
    assert reseed.prefix_tokens_after % BLOCK_TOKENS == 0
    system = asm.build("x", session_id=SESSION).messages[0]["content"]
    assert stub_tokens(system) == base + region.sealed_blocks * BLOCK_TOKENS


def test_the_reseal_hook_fires_once_the_padding_is_gone(store):
    seen: list[str] = []
    asm = aligned(assembler(store, on_history_reseed=lambda r: seen.append(r.session_id)))
    say(store, SESSION, "r1", "q", "a")
    asm.build("x", session_id=SESSION)
    assert seen == [SESSION], "an unsealed region asks for its first seal"
    asm.seal_history(SESSION, stub_tokens)
    seen.clear()
    asm.build("x", session_id=SESSION)
    assert seen == [], "a sealed region with padding left asks for nothing"


def test_a_hook_that_raises_never_costs_the_turn(store):
    def boom(_region):
        raise RuntimeError("no")

    asm = aligned(assembler(store, on_history_reseed=boom))
    say(store, SESSION, "r1", "q", "a")
    built = asm.build("x", session_id=SESSION)
    assert built.history_turns == 2


# -- the ceiling ------------------------------------------------------------
def test_the_ceiling_drops_the_oldest_whole_block_and_never_summarises(store):
    asm = aligned(assembler(store, history_max_blocks=2))
    for i in range(14):
        say(store, SESSION, f"r{i}", f"question {i}", f"answer {i} " + "filler " * 300)
        asm.build("x", session_id=SESSION)
        if asm.histories[SESSION].needs_reseal:
            asm.seal_history(SESSION, stub_tokens)

    region = asm.histories[SESSION]
    assert region.sealed_blocks <= 2, "the ceiling holds"
    assert region.dropped > 0, "the oldest turns went"
    system = asm.build("x", session_id=SESSION).messages[0]["content"]
    assert "question 0" not in system, "oldest dropped first"
    assert "question 13" in system, "newest kept"
    # No model call, and nothing condensed: what is left is verbatim.
    assert "answer 13" in system


def test_the_ceiling_is_a_knob_and_the_default_is_sixteen(store):
    """**The ceiling is a count of blocks, so the region it buys moves when the
    block moves** -- and the block moved (task 46, 2026-09-18).

    Eight until task 14 Part E, four after it (the ceiling was the latency knob
    under `spend_down`), eight again after Part E.2 (under `per_turn` a held
    block costs 45 ms and eight of them are 972 ms against `spend_down`'s
    1,127 ms at TWO, `docs/results/14-mind-slice-1.md` E.2) -- and **sixteen**
    since task 46. Eight was sized as 8 x 1,568 = 12,544 tokens of region;
    `BRAIN_PREFIX_BLOCK` has been 800 since 2026-09-11, which halved the same
    eight to 6,400 tokens and said so nowhere. 16 x 800 = 12,800 restores it,
    and `docs/results/46-turn-chain.md` Part J measures the prompt there at
    26,896 tokens, 7.5 % of the pool, with task 14's 45 ms a held block gone at
    the 800-token block.

    The three readings that have to agree, because two of them disagreeing
    silently for two weeks is the whole defect: the code default, the config
    the brain reads, and the deployment record.
    """
    from brain.app import Config
    from brain.context.align import resolve_block_size
    from brain.context.history import HISTORY_SPAN_TOKENS, history_ceiling

    # 1. the constant, read the way the brain reads it -- through Config, with
    #    the live brain.env's own two lines.
    #: 395 stage (ii): the block in force is Gemma 4's 32, and the ceiling
    #: the same 12,800-token span (was 16 x 800 and, live, 8 x 1,600).
    live = {"BRAIN_HISTORY": "1", "BRAIN_PREFIX_BLOCK": "32"}
    cfg = Config.from_env(live)
    block = resolve_block_size(override=cfg.prefix_block).tokens
    assert block == 32, "BRAIN_PREFIX_BLOCK wins over probe and default (align.py)"
    #: 432: the default is the span, turned into blocks on the block in force.
    assert HISTORY_SPAN_TOKENS == 12_800
    assert cfg.history_max_blocks is None, "no env line: the default is derived at boot"
    ceiling = history_ceiling(cfg.history_max_blocks, block)
    assert ceiling == 400
    assert block * ceiling == 12_800, (
        "the region the constant's docstring claims, at the block now in force")
    assert Config.from_env({"BRAIN_HISTORY_MAX_BLOCKS": "3"}).history_max_blocks == 3
    assert Config.from_env({"BRAIN_HISTORY": "0"}).history is False

    # 2. the deployment record says the same thing the default does -- as a
    #    TOKEN SPAN, which is the quantity (395: "the span is the quantity").
    #    427 repinned the example to the live Qwen container (8 x 1,600), so
    #    the example's block count no longer equals the default's (400, at the
    #    32-token block); what must not drift is the 12,800 tokens both buy.
    example = (REPO / "deploy" / "brain.env.example").read_text(encoding="utf-8")
    ex = dict(ln.split("=", 1) for ln in example.splitlines()
              if ln.startswith(("BRAIN_HISTORY_MAX_BLOCKS=", "BRAIN_PREFIX_BLOCK=")))
    example_span = int(ex["BRAIN_HISTORY_MAX_BLOCKS"]) * int(ex["BRAIN_PREFIX_BLOCK"])
    assert example_span == HISTORY_SPAN_TOKENS == 12_800, (
        "the example env and the code default drifting apart is the defect")
    assert history_ceiling(None, int(ex["BRAIN_PREFIX_BLOCK"])) == int(
        ex["BRAIN_HISTORY_MAX_BLOCKS"]), "432: the default at the example's block IS its line"

    # 3. and sixteen of those blocks land the seal ON an 800 boundary: the
    #    region is held at the ceiling and the sealed prefix is a whole number
    #    of blocks, which is what the prefix cache charges by.
    #: 395: part 3 keeps ITS OWN era -- sixteen 800-token blocks -- because
    #: what it proves (the ceiling holds and the seal lands on a boundary) is
    #: about a block larger than the per_turn valve; at the 32-token block
    #: the valve reseals every turn past the ceiling until the fold, which
    #: is `test_395_the_gemma_engine_shape_and_seal.py`'s to pin.
    block = 800
    cfg = Config.from_env({"BRAIN_HISTORY": "1", "BRAIN_PREFIX_BLOCK": "800",
                           "BRAIN_HISTORY_MAX_BLOCKS": "16"})
    asm = aligned(assembler(store, block=block,
                            history_max_blocks=cfg.history_max_blocks))
    base_tokens = asm.aligned.tokens_after
    assert base_tokens % block == 0, "the base prefix is sealed first"
    reseed = None
    for i in range(80):
        say(store, SESSION, f"r{i}", f"question {i}", f"answer {i} " + "filler " * 400)
        asm.build("x", session_id=SESSION)
        if asm.histories[SESSION].needs_reseal:
            reseed = asm.seal_history(SESSION, stub_tokens)

    region = asm.histories[SESSION]
    assert reseed is not None, "the fixture must reach a seal"
    assert region.sealed_blocks == cfg.history_max_blocks == 16, (
        f"the ceiling holds at sixteen, not {region.sealed_blocks}")
    assert reseed.prefix_tokens_after % block == 0, (
        f"the seal lands on an {block} boundary: {reseed.prefix_tokens_after}")
    assert reseed.prefix_tokens_after - base_tokens == 16 * block == 12_800, (
        "sixteen whole blocks of region above the base prefix")


# -- the session boundary ---------------------------------------------------
def test_the_0400_boundary_empties_the_region_without_deleting_a_turn(store):
    """`Store.day_boundary`: 'the boundary key is the highest turn id at the
    moment of the boundary ... so history queries scope with id > boundary_seq'
    (rules section 9, 'Boundary, not delete')."""
    asm = aligned(assembler(store))
    say(store, SESSION, "r1", "yesterday's question", "yesterday's answer")
    assert "yesterday's question" in asm.build("x", session_id=SESSION).messages[0]["content"]

    store.day_boundary(writer="test", session_id=SESSION)
    built = asm.build("x", session_id=SESSION)
    assert built.history_turns == 0
    assert "yesterday's question" not in built.messages[0]["content"]
    assert len(store.query("turns", where={"session_id": SESSION})) == 2, "nothing deleted"

    say(store, SESSION, "r2", "today's question", "today's answer")
    built = asm.build("x", session_id=SESSION)
    assert built.history_turns == 2
    assert "yesterday's question" not in built.messages[0]["content"]


# -- the counter ------------------------------------------------------------
def test_the_running_count_is_word_bookkeeping_rebased_at_every_seal(store):
    """One `/tokenize` call per reseal, none per turn. Between reseals the
    region's size is tracked in words, which is exact under the same
    approximation `align_filler` is sized with."""
    calls: list[str] = []

    def counting(text: str) -> int:
        calls.append(text)
        return stub_tokens(text)

    asm = aligned(assembler(store))
    say(store, SESSION, "r1", "q", "a")
    for _ in range(5):
        asm.build("x", session_id=SESSION)
    assert calls == [], "no turn asked the tokenizer anything"

    asm.seal_history(SESSION, counting)
    assert calls, "the seal is the one place the real counter is used"
    region = asm.histories[SESSION]
    assert 0.5 <= region.scale <= 2.0


def test_history_health_is_the_six_fields_the_brief_asks_for(store):
    asm = aligned(assembler(store))
    say(store, SESSION, "r1", "q", "a")
    asm.build("x", session_id=SESSION)
    asm.seal_history(SESSION, stub_tokens)
    health = asm.history_health(SESSION)
    for field in ("session", "turns", "tokens", "blocks", "sealed_at", "reseeds"):
        assert field in health
    assert health["session"] == SESSION
    assert health["turns"] == 2
    assert health["blocks"] == 1
    assert health["reseeds"] == 1
    assert health["sealed_at"] is not None
    assert health["enabled"] is True


# -- the aligner's new floor ------------------------------------------------
def test_the_aligner_pads_past_a_floor_when_one_is_given():
    """`PrefixAligner.align(minimum=)`, task 13 Part E's one additive change to
    `align.py`: without it a region that reseals a few tokens short of a
    boundary would be handed a seal with no padding at all."""
    aligner = PrefixAligner(stub_tokens, block=BLOCK_TOKENS)
    text = " ".join(["word"] * int(BLOCK_TOKENS * 0.75))
    assert stub_tokens(text) % BLOCK_TOKENS == 0

    plain = aligner.align(text)
    assert plain.tokens_after == stub_tokens(text), "already aligned: unchanged"

    floored = aligner.align(text, minimum=stub_tokens(text) + 1)
    assert floored.tokens_after == stub_tokens(text) + BLOCK_TOKENS
    assert floored.filler_words > 0


# -- through the engine -----------------------------------------------------
def test_the_engine_reaches_the_history_with_the_session_id_it_already_has(store):
    """The integration point, exercised through a stand-in for the one line
    `RunEngine._messages_for` needs (`engine.py:1715-1721`,
    `session_id=run.session_id`). The engine file is owned by another change in
    this task, so the call is made here exactly as it will be made there.
    """
    asm = aligned(assembler(store))
    say(store, SESSION, "r1", "what did I just ask you", "you asked about the light")

    class FakeRun:
        session_id = SESSION
        recall_block = ""

        class turn:
            text = "and the second one?"
            speaker = "ryan"
            system_context = ""

    run = FakeRun()
    built = asm.build(
        run.turn.text,
        recall=run.recall_block,
        speaker=run.turn.speaker,
        system_context=run.turn.system_context,
        session_id=run.session_id,
    )
    system, user = built.messages[0]["content"], built.messages[1]["content"]
    assert "what did I just ask you" in system
    assert "you asked about the light" in system
    assert "ryan: and the second one?" in user
    assert built.history_turns == 2


def test_the_tool_loop_and_the_continuation_see_the_same_history(store):
    """`_messages_for` is called again for every tool iteration and once per
    streaming path; `continue_final_message` requires burst k+1 to be burst k's
    prompt plus its tokens, so the region must not move mid-turn."""
    asm = aligned(assembler(store))
    say(store, SESSION, "r1", "q", "a")
    asm.build("x", session_id=SESSION)
    asm.seal_history(SESSION, stub_tokens)

    # The live turn's user row is written before the stream, as the engine
    # writes it; every rebuild inside the turn must still agree.
    store.append("turns", {"session_id": SESSION, "role": "user", "text": "live",
                           "run_id": "r2"}, writer="test")
    prompts = {asm.build("live", session_id=SESSION).messages[0]["content"]
               for _ in range(4)}
    assert len(prompts) == 1


def test_the_tail_stays_under_its_budget_with_a_full_history(store):
    from brain.context import TAIL_BUDGET_TOKENS

    asm = aligned(assembler(store, history_max_blocks=2))
    for i in range(10):
        say(store, SESSION, f"r{i}", f"q{i}", "answer " * 300)
        asm.build("x", session_id=SESSION)
        if asm.histories[SESSION].needs_reseal:
            asm.seal_history(SESSION, stub_tokens)

    built = asm.build("a long user turn " * 200, recall="recall " * 200,
                      session_id=SESSION)
    assert built.tail_tokens <= TAIL_BUDGET_TOKENS
    assert stub_tokens(built.messages[1]["content"]) <= TAIL_BUDGET_TOKENS


# -- the store never costs a turn -------------------------------------------
def test_a_store_that_raises_costs_no_turn():
    class Broken:
        def get(self, *a, **k):
            raise RuntimeError("down")

        def query(self, *a, **k):
            raise RuntimeError("down")

    asm = aligned(assembler(Broken()))
    built = asm.build("hello", session_id=SESSION)
    assert built.history_turns == 0
    assert built.messages[1]["content"].endswith("hello")


def test_a_bare_session_history_counts_and_seals_by_hand():
    """The unit under the assembler, so the arithmetic is readable on its own."""
    region = SessionHistory("s", block=BLOCK_TOKENS, max_blocks=2,
                            layout="spend_down")
    region.append_rows([
        {"id": 1, "role": "user", "text": "hello there", "run_id": "r1"},
        {"id": 2, "role": "assistant", "text": "hello yourself", "run_id": "r1"},
    ])
    assert region.turns == 2
    assert region.needs_reseal and region.blocks == 0
    # Unsealed: the lines are there, the padding is not.
    assert "hello there" in region.region_text()
    assert region.filler_words == 0

    aligner = PrefixAligner(stub_tokens, block=BLOCK_TOKENS)
    base = " ".join(["base"] * int(BLOCK_TOKENS * 0.75 * 9))
    reseed = region.seal(base, stub_tokens(base), aligner)
    assert reseed is not None and reseed.blocks_after == 1
    assert stub_tokens(base + region.region_text()) % BLOCK_TOKENS == 0


# -- the process's half: reseal, re-warm, one ledger row --------------------
class _WarmGateway:
    """`tests/test_prefix_warm.py`'s stub, cut to what a re-warm needs."""

    def __init__(self) -> None:
        self.requests: list = []

    def stream_turn(self, req):
        self.requests.append(req)
        return self._run()

    async def _run(self):
        from brain.gateway import UsageDelta

        yield UsageDelta(prompt_tokens=17_400, cached_tokens=17_248, completion_tokens=3)


@pytest.mark.asyncio
async def test_the_brain_reseals_rewarms_and_writes_one_ledger_row(store, monkeypatch):
    from brain.app import Brain, Config

    brain = Brain(Config(prompts_root=str(PROMPTS), tier_a_url=OFFLINE_TIER_A, session_id=SESSION,
                         history_reseal_min_s=0.0, history_layout="spend_down"))
    brain.store = store
    brain.gateway = _WarmGateway()
    brain.assembler = assembler(store, on_history_reseed=lambda r: None)
    brain.aligned = brain.assembler.align(stub_tokens)
    # The reseal builds its own `/tokenize` counter; the stub is the one this
    # file counts with everywhere else.
    monkeypatch.setattr(Brain, "prefix_token_counter", lambda self, specs=None: stub_tokens)

    say(store, SESSION, "r1", "what did I just ask you", "you asked about the light")
    brain.assembler.build("x", session_id=SESSION)

    result = await brain.reseal_history(SESSION)
    assert result["ran"] is True and result["ok"] is True
    assert result["reseed"]["blocks_after"] == 1
    assert result["reseed"]["prefix_tokens_after"] % BLOCK_TOKENS == 0
    assert result["warm"]["ok"] is True

    # The warm turn carries the region, or it would warm a prefix one block
    # short of the one every real turn sends.
    warmed = brain.gateway.requests[0].messages[0]["content"]
    assert "you asked about the light" in warmed
    assert stub_tokens(warmed) % BLOCK_TOKENS == 0

    rows = [r for r in store.query("ledger", where={"source": "gateway"})
            if (r["json"] or {}).get("event") == "history_reseed"]
    assert len(rows) == 1
    assert rows[0]["json"]["session_id"] == SESSION
    assert rows[0]["json"]["reason"] == "first"

    health = brain.health()["history"]
    assert (health["session"], health["turns"], health["blocks"]) == (SESSION, 2, 1)
    assert brain.health()["history_reseed"]["ok"] is True


@pytest.mark.asyncio
async def test_a_reseal_with_nothing_to_do_costs_no_warm(store, monkeypatch):
    from brain.app import Brain, Config

    brain = Brain(Config(prompts_root=str(PROMPTS), tier_a_url=OFFLINE_TIER_A, session_id=SESSION,
                         history_layout="spend_down"))
    brain.store = store
    brain.gateway = _WarmGateway()
    brain.assembler = assembler(store)
    brain.aligned = brain.assembler.align(stub_tokens)
    monkeypatch.setattr(Brain, "prefix_token_counter", lambda self, specs=None: stub_tokens)

    result = await brain.reseal_history(SESSION)
    assert result["ran"] is False and result["ok"] is False
    assert brain.gateway.requests == []


def test_history_off_sends_the_prompt_this_brain_sent_before(store):
    from brain.app import Brain, Config

    brain = Brain(Config(prompts_root=str(PROMPTS), tier_a_url=OFFLINE_TIER_A, history=False))
    assert brain.config.history is False
    # `start()` hands the assembler `history=None` in that case, which is what
    # `assembler(None)` is here.
    asm = aligned(assembler(None))
    say(store, SESSION, "r1", "hello", "hi")
    built = asm.build("x", session_id=SESSION)
    assert built.history_turns == 0
    assert built.messages[0]["content"] == asm.aligned.text


# -- E.14: the two defects the closing pass found in the warm ---------------
#
# D-E1  a reseal re-warmed `BRAIN_SESSION_ID`'s region, not the region it had
#       just sealed. All five reseals of 2026-09-06 -- three of them on probe
#       sessions -- warmed a prompt carrying `reachy`'s transcript
#       (`docs/results/13-console-and-golden-tests.md` E.13.5).
# D-E3  the startup warm built the robot session's region for the first time
#       from INSIDE the warm, so it warmed an unsealed region and the reseed
#       it signalled re-warmed the same prefix again: 6.9 s at `cached 14112`
#       plus 6.7 s at `cached 23520`, against 402 ms before Part E.
# --------------------------------------------------------------------------
PROBE = "history-probe"


def _brain_for_warm(store, monkeypatch, *, live_hook: bool = False, **cfg):
    """A brain wired for the warm path, `/tokenize` stubbed.

    `live_hook` wires the assembler's reseed signal to the process's real
    `_on_history_reseed`, which schedules a reseal task; the reseal tests want
    the inert hook so that the only reseal is the one they ask for.
    """
    from brain.app import Brain, Config

    brain = Brain(Config(prompts_root=str(PROMPTS), tier_a_url=OFFLINE_TIER_A, session_id=SESSION,
                         history_reseal_min_s=0.0, history_layout="spend_down", **cfg))
    brain.store = store
    brain.gateway = _WarmGateway()
    brain.assembler = assembler(
        store, on_history_reseed=brain._on_history_reseed if live_hook else lambda r: None)
    brain.aligned = brain.assembler.align(stub_tokens)
    monkeypatch.setattr(Brain, "prefix_token_counter", lambda self, specs=None: stub_tokens)
    return brain


@pytest.mark.asyncio
async def test_a_reseal_rewarms_the_session_it_sealed_and_not_the_robots(store, monkeypatch):
    """D-E1. Two sessions with two different transcripts; the probe's reseal
    must warm the PROBE's prefix, and the robot's line must not be in it."""
    brain = _brain_for_warm(store, monkeypatch)
    say(store, SESSION, "r1", "is the kitchen light on", "the kitchen light is off")
    say(store, PROBE, "p1", "what did I just ask you", "you asked about the light")
    brain.assembler.build("x", session_id=SESSION)
    brain.assembler.build("x", session_id=PROBE)

    result = await brain.reseal_history(PROBE)

    assert result["ran"] is True and result["ok"] is True
    assert result["session"] == PROBE
    assert result["warm"]["session"] == PROBE
    warmed = brain.gateway.requests[-1].messages[0]["content"]
    assert "you asked about the light" in warmed, "the region it just sealed"
    assert "the kitchen light is off" not in warmed, "not BRAIN_SESSION_ID's"
    assert stub_tokens(warmed) % BLOCK_TOKENS == 0, "and it is the sealed prefix"
    # The robot's own reseal still warms the robot's own region.
    brain.gateway.requests.clear()
    result = await brain.reseal_history(SESSION)
    assert result["warm"]["session"] == SESSION
    assert "the kitchen light is off" in brain.gateway.requests[-1].messages[0]["content"]


@pytest.mark.asyncio
async def test_a_rewarm_after_a_reseal_reprefills_only_the_new_block(store, monkeypatch):
    """D-E1's consequence, and the reason the warm has to carry the region.

    The warm request's system message must be the sealed prefix -- the same
    bytes the next turn of that session sends -- so everything below the seal
    is already in Tier A's prefix cache and only the block the reseal added
    is re-prefilled. Asserted as an identity against `build`, which is what
    makes `cached_tokens` on the live warm row readable as "one block".
    """
    brain = _brain_for_warm(store, monkeypatch)
    say(store, PROBE, "p1", "what did I just ask you", "you asked about the light")
    brain.assembler.build("x", session_id=PROBE)
    await brain.reseal_history(PROBE)
    warmed = brain.gateway.requests[-1].messages[0]["content"]

    turn = brain.assembler.build("the next thing anybody says", session_id=PROBE)
    assert turn.messages[0]["content"] == warmed
    assert turn.history_blocks == 1


@pytest.mark.asyncio
async def test_the_startup_warm_seals_first_and_warms_once(store, monkeypatch):
    """D-E3. One request, on a sealed region, and no reseed left to signal."""
    brain = _brain_for_warm(store, monkeypatch, live_hook=True)
    say(store, SESSION, "r1", "is the kitchen light on", "the kitchen light is off")

    result = await brain.warm_prefix(seal_first=True)

    assert result["ok"] is True
    assert result["sealed"]["ran"] is True
    assert result["sealed"]["reseed"]["reason"] == "first"
    assert result["history_blocks"] == 1, "the warm ran on the SEALED region"
    assert len(brain.gateway.requests) == 2, "task 57 adds a confirmation pass, not a reseal"
    assert result["pass_state"] == "stable" and result["pass_count"] == 2
    assert brain.gateway.requests[0].messages == brain.gateway.requests[1].messages
    warmed = brain.gateway.requests[0].messages[0]["content"]
    assert "the kitchen light is off" in warmed
    assert stub_tokens(warmed) % BLOCK_TOKENS == 0
    # Nothing left to re-seal, so nothing schedules a second warm.
    assert brain.assembler.histories[SESSION].needs_reseal is False
    assert brain._history_task is None


@pytest.mark.asyncio
async def test_the_startup_warm_without_the_seal_is_what_D_E3_measured(store, monkeypatch):
    """The before-picture, kept as a test so the fix cannot quietly regress.

    Without `seal_first` the warm builds an unsealed region, `build` signals
    the reseed from inside it, and a second warm follows.
    """
    brain = _brain_for_warm(store, monkeypatch, live_hook=True)
    say(store, SESSION, "r1", "is the kitchen light on", "the kitchen light is off")

    result = await brain.warm_prefix()

    assert result.get("sealed") is None
    assert result["history_blocks"] == 0, "unsealed: the padding was never taken"
    assert brain._history_task is not None, "and a reseal was scheduled behind it"
    await brain._history_task
    assert len(brain.gateway.requests) == 3, "unsealed request plus the reseal confirmation pair"


@pytest.mark.asyncio
async def test_the_pre_warm_seal_never_costs_the_start(store, monkeypatch):
    """A `/tokenize` that is down leaves the warm exactly where it was."""
    from brain.app import Brain

    brain = _brain_for_warm(store, monkeypatch)
    say(store, SESSION, "r1", "is the kitchen light on", "the kitchen light is off")

    def broken(self, specs=None):
        def _count(text: str) -> int:
            raise RuntimeError("tier a: connection refused")
        return _count

    monkeypatch.setattr(Brain, "prefix_token_counter", broken)
    result = await brain.warm_prefix(seal_first=True)

    assert result["ok"] is True and brain.ready is True
    assert "error" in result["sealed"]
    assert len(brain.gateway.requests) == 2
    assert result["pass_state"] == "stable"


# ==========================================================================
# Task 14 Part E.2: the `per_turn` layout
#
# `spend_down` (everything above) re-renders the region from its lines plus one
# trailing filler, so appending a turn moves every byte after the transcript's
# end and the block it is growing into is re-read on EVERY turn -- Part E
# measured that at +914 ms of first-token time at any ceiling. `per_turn`
# seals after every terminal turn with the padding interleaved, so the seal is
# append-only, a request between two seals is byte-identical to the last seal,
# and the re-warm pays one block.
# ==========================================================================
from brain.context.history import (  # noqa: E402
    DEFAULT_FOLD_BACKSTOP_BLOCKS,
    LAYOUT_PER_TURN,
    SUMMARY_MARKER,
)

PER_TURN = {"history_layout": LAYOUT_PER_TURN}


def per_turn_assembler(store, **kw):
    """An aligned assembler on the per-turn layout."""
    return aligned(assembler(store, history_layout=LAYOUT_PER_TURN, **kw))


def turn_and_seal(asm, store, n: int, *, session: str = SESSION, words: int = 40) -> None:
    """One exchange, then the seal the process runs after a terminal turn."""
    say(store, session, f"pt{n}", f"question {n} " + "word " * words,
        f"answer {n} " + "word " * words)
    asm.refresh_history(session)
    if asm.histories[session].needs_reseal:
        asm.seal_history(session, stub_tokens)


def test_per_turn_seals_after_every_turn_and_each_seal_is_one_block(store):
    """`blocks` is a count of TURNS, and the seal is the only thing that grows
    it. Ten turns, ten blocks, one reseed each."""
    asm = per_turn_assembler(store, history_max_blocks=12)
    base = asm.aligned.tokens_after
    region = None
    for n in range(1, 11):
        turn_and_seal(asm, store, n)
        region = asm.histories[SESSION]
        assert region.blocks == n, "one terminal turn, one block"
        system = asm.build("x", session_id=SESSION).messages[0]["content"]
        assert stub_tokens(system) == base + n * BLOCK_TOKENS
    assert region.reseeds == 10
    assert region.dropped == 0, "per_turn never drops"


def test_the_open_block_is_empty_when_the_next_request_is_built(store):
    """The whole latency claim, as an identity on the bytes.

    A request built after a per-turn seal is EXACTLY the text that seal
    produced (and that its re-warm put in front of the engine), so the whole
    region is a prefix-cache hit and the turn's uncached tokens are the tail's.
    """
    asm = per_turn_assembler(store)
    turn_and_seal(asm, store, 1)
    first = asm.build("x", session_id=SESSION).messages[0]["content"]
    again = asm.build("a different live message", session_id=SESSION).messages[0]["content"]
    assert again == first, "nothing was appended between two requests"

    turn_and_seal(asm, store, 2)
    second = asm.build("x", session_id=SESSION).messages[0]["content"]
    # Append-only: the new prompt is the old one plus one block. Not "agrees up
    # to the growth point" -- literally a prefix, which is what makes the
    # re-warm cost one block instead of the region.
    assert second.startswith(first)
    assert stub_tokens(second) - stub_tokens(first) == BLOCK_TOKENS
    assert "answer 2" in second and "answer 1" in second


def test_the_spend_down_layout_still_moves_the_bytes_it_always_moved(store):
    """The contrast, kept as a test: `spend_down` is untouched by Part E.2."""
    asm = aligned(assembler(store))
    say(store, SESSION, "r1", "question 1", "answer 1")
    asm.build("x", session_id=SESSION)
    asm.seal_history(SESSION, stub_tokens)
    first = asm.build("x", session_id=SESSION).messages[0]["content"]
    say(store, SESSION, "r2", "question 2", "answer 2")
    second = asm.build("x", session_id=SESSION).messages[0]["content"]
    assert not second.startswith(first), "the append spent the padding down"
    assert asm.histories[SESSION].layout == "spend_down"


def test_a_turn_that_lands_before_the_seal_costs_its_own_tokens_only(store):
    """The warm-in-flight race, on the region's side.

    A turn that arrives before the seal has run is served the sealed text plus
    its own new lines appended AFTER the last filler -- so it pays for those
    lines and invalidates nothing that was already cached.
    """
    asm = per_turn_assembler(store)
    turn_and_seal(asm, store, 1)
    sealed = asm.build("x", session_id=SESSION).messages[0]["content"]

    # The next turn lands, and no seal runs before the request is built.
    say(store, SESSION, "pt2", "question 2", "answer 2")
    racing = asm.build("x", session_id=SESSION).messages[0]["content"]
    assert racing.startswith(sealed), "still append-only, seal or no seal"
    assert asm.histories[SESSION].needs_reseal, "and the seal is owed"

    asm.seal_history(SESSION, stub_tokens)
    settled = asm.build("x", session_id=SESSION).messages[0]["content"]
    assert settled.startswith(racing), "the seal only added the padding"
    assert stub_tokens(settled) % BLOCK_TOKENS == 0


def test_the_ceiling_is_a_count_of_turns_and_nothing_is_dropped(store):
    asm = per_turn_assembler(store, history_max_blocks=3)
    for n in range(1, 7):
        turn_and_seal(asm, store, n)
    region = asm.histories[SESSION]
    assert region.blocks == 3, "the ceiling holds, in turns"
    assert region.dropped == 0, "no drop-oldest: Part E.6 measured it at 8.2 s"
    assert region.needs_summary, "the summary is what replaces the drop"
    system = asm.build("x", session_id=SESSION).messages[0]["content"]
    assert "question 1" in system, "the region is intact until the summary lands"
    assert "question 6" in system


def test_the_first_seal_of_a_process_honours_the_ceiling(store):
    """E.4.1, fixed for both layouts.

    `seal` computed `want = sealed_blocks + 1`, which is 1 on a first seal
    however long the transcript is: every arm of Part E, and the robot at every
    restart, sealed a rebuilt region at NINE blocks against a ceiling of four
    and served that until the next reseal caught it ~31 s later (E.8).
    """
    for layout, expect_dropped in ((None, True), (LAYOUT_PER_TURN, False)):
        kw = {} if layout is None else {"history_layout": layout}
        asm = aligned(assembler(store, history_max_blocks=2, **kw))
        session = f"first-seal-{layout}"
        for n in range(30):
            say(store, session, f"f{n}", f"question {n} " + "word " * 60,
                f"answer {n} " + "word " * 60)
        asm.refresh_history(session)
        region = asm.histories[session]
        assert region.sealed_blocks == 0, "nothing has been sealed yet"
        assert region.estimated_blocks > region.max_blocks, "and it is over the ceiling"

        reseed = asm.seal_history(session, stub_tokens)
        assert reseed is not None
        assert reseed.reason == "ceiling", "the first seal saw the ceiling"
        assert region.blocks <= region.max_blocks or layout == LAYOUT_PER_TURN
        assert (region.dropped > 0) is expect_dropped
        if layout == LAYOUT_PER_TURN:
            assert region.needs_summary, "per_turn asks for the summary instead"


# -- the summary that replaces the drop ------------------------------------
def test_the_summary_replaces_the_sealed_blocks_and_the_count_restarts(store):
    asm = per_turn_assembler(store, history_max_blocks=3)
    for n in range(1, 5):
        turn_and_seal(asm, store, n)
    region = asm.histories[SESSION]
    assert region.needs_summary

    marks = region.foldable_blocks()
    text, upto, turns = region.begin_summary()
    assert region.summary_in_flight is True
    # Task 14 Part D.10: the OLDEST HALF, not the whole region. On `reachy` the
    # whole region was 16,590 tokens into a call with a 30 s deadline (D-D1).
    # Task 14 Part F.6: the half is counted in BLOCKS, with the newest sealed
    # block excluded before the half is taken -- three blocks sealed leaves
    # two foldable and the fold takes the oldest one.
    assert turns == marks[0], "the oldest half of the foldable blocks"
    assert "question 1" in text and "answer 4" not in text
    # A turn arrives while the call is in flight: it stays verbatim.
    say(store, SESSION, "pt99", "question 99", "answer 99")
    asm.refresh_history(SESSION)

    folded = region.install_summary("Ryan asked four things about gaits.", upto)
    assert folded == turns
    assert region.summary_in_flight is False
    assert region.summaries == 1 and region.summarised == turns
    assert region.summary_upto == upto
    assert region.sealed_blocks == 0, "the region is unsealed: its first bytes moved"

    reseed = asm.seal_history(SESSION, stub_tokens)
    assert reseed.reason == "summary"
    # The count restarts at the summary block plus what the kept turns measure,
    # which is the estimate the first seal of a process uses.
    assert 1 <= region.blocks <= region.max_blocks
    system = asm.build("x", session_id=SESSION).messages[0]["content"]
    assert SUMMARY_MARKER in system
    assert "Ryan asked four things about gaits." in system
    assert "question 1" not in system, "the summarised turns are out of the prompt"
    assert "question 4" in system, "the newest half is still verbatim"
    assert "question 99" in system, "and so are the turns since"
    # Nothing was deleted: every folded turn is still a `turns` row.
    kept = store.query("turns", where={"session_id": SESSION}, order="id asc")
    assert any("question 1" in (r["text"] or "") for r in kept)


def test_a_failed_summary_keeps_the_region_and_is_retried(store):
    asm = per_turn_assembler(store, history_max_blocks=2)
    for n in range(1, 4):
        turn_and_seal(asm, store, n)
    region = asm.histories[SESSION]
    before = asm.build("x", session_id=SESSION).messages[0]["content"]
    assert region.needs_summary

    region.begin_summary()
    assert region.needs_summary is False, "one call at a time"
    now = 1_000.0
    wait = region.fail_summary(now=now)

    assert region.summary_failures == 1
    assert region.summaries == 0 and region.summary == ""
    assert asm.build("x", session_id=SESSION).messages[0]["content"] == before
    # Task 14 Part D.10, the third part of the D-D1 fix: not "the next terminal
    # turn" -- 60 s, doubling to a 10-minute cap. On `reachy` the old rule made
    # 34 calls that could not succeed, one every ~50 s.
    assert wait == SUMMARY_RETRY_MIN_S
    assert region.may_summarise(now + 1) is False
    assert region.may_summarise(now + wait + 0.1) is True
    region.begin_summary()
    assert region.fail_summary(now=now + 100) == 2 * SUMMARY_RETRY_MIN_S
    for n in range(10):
        region.begin_summary()
        region.fail_summary(now=now + 200 + n)
    assert region.summary_backoff_s == SUMMARY_RETRY_MAX_S, "capped at ten minutes"


def test_a_summary_that_is_only_markup_is_not_installed(store):
    """`summary_body` collapses every line; a reply that survives as nothing is
    a failed summary, not an empty block in the prompt."""
    asm = per_turn_assembler(store, history_max_blocks=2)
    for n in range(1, 4):
        turn_and_seal(asm, store, n)
    region = asm.histories[SESSION]
    region.begin_summary()
    assert region.install_summary("###\n>\n*", region.entries[-1].row_id) == 0
    assert region.summary == "" and region.summaries == 0


def test_the_layout_is_a_knob_and_the_default_is_per_turn():
    from brain.app import Config
    from brain.context.history import DEFAULT_LAYOUT, LAYOUT_SPEND_DOWN

    assert DEFAULT_LAYOUT == LAYOUT_PER_TURN
    assert Config.from_env({}).history_layout == LAYOUT_PER_TURN
    assert Config.from_env({"BRAIN_HISTORY_LAYOUT": "spend_down"}).history_layout == (
        LAYOUT_SPEND_DOWN)
    # A typo must not silently change the shape of every prompt.
    assert Config.from_env({"BRAIN_HISTORY_LAYOUT": "pre_turn"}).history_layout == \
        LAYOUT_PER_TURN


# -- the process's half of the layout --------------------------------------
class _SummaryGateway(_WarmGateway):
    """`_WarmGateway` plus a scripted STREAM for the summary call.

    Task 18 Part E moved the summary from `complete` to `stream_turn`, because
    a non-streaming call has no observable "past its prefill" moment and the
    backstop's exemption needs one. Both the warm turn and the summary arrive
    here now, and the `consumer` tag is what tells them apart.
    """

    def __init__(self, text: str = "Ryan asked about gaits and the kitchen.",
                 error: Exception | None = None) -> None:
        super().__init__()
        self.completions: list = []
        self.text = text
        self.error = error

    def stream_turn(self, req):
        if (req.tags or {}).get("consumer") != "history_summary":
            return super().stream_turn(req)
        self.completions.append(req)
        return self._summary()

    async def _summary(self):
        from brain.gateway import TextDelta, UsageDelta

        if self.error is not None:
            raise self.error
        yield TextDelta(text=self.text)
        yield UsageDelta(prompt_tokens=900, cached_tokens=0, completion_tokens=42)


def _per_turn_brain(store, monkeypatch, **cfg):
    from brain.app import Brain, Config

    # Task 18 Part E: every test above this section was written before the
    # fold learned to wait for silence, and asserts the fold that follows the
    # seal it just made. Zero silence is exactly that behaviour; the two
    # branches of the ruling get their own tests, with their own knobs, in
    # section "the deferred fold" below.
    cfg.setdefault("history_fold_silence_s", 0.0)
    brain = Brain(Config(prompts_root=str(PROMPTS), tier_a_url=OFFLINE_TIER_A, session_id=SESSION,
                         history_reseal_min_s=30.0, history_layout=LAYOUT_PER_TURN,
                         **cfg))
    brain.store = store
    brain.gateway = _SummaryGateway()
    brain.assembler = assembler(store, history_layout=LAYOUT_PER_TURN,
                                history_max_blocks=cfg.get("history_max_blocks", 4),
                                history_fold_silence_s=cfg["history_fold_silence_s"],
                                history_fold_backstop_blocks=cfg.get(
                                    "history_fold_backstop_blocks",
                                    DEFAULT_FOLD_BACKSTOP_BLOCKS),
                                #: BRIEF 971: a test may pin the label it was
                                #: recorded under (605's fixture).
                                history_robot_label=cfg.get("history_robot_label",
                                                            DEFAULT_ROBOT_LABEL),
                                on_history_reseed=brain._on_history_reseed)
    brain.aligned = brain.assembler.align(stub_tokens)
    monkeypatch.setattr(Brain, "prefix_token_counter", lambda self, specs=None: stub_tokens)
    return brain


@pytest.mark.asyncio
async def test_a_per_turn_seal_is_not_throttled_and_warms_the_new_block(store, monkeypatch):
    """`BRAIN_HISTORY_RESEAL_MIN_S` is 30 s here. A per-turn seal that waited
    for it would leave the open block in every prompt inside the window."""
    brain = _per_turn_brain(store, monkeypatch)
    say(store, SESSION, "r1", "is the kitchen light on", "the kitchen light is off")

    result = await brain.per_turn_seal(SESSION)

    assert result["ran"] is True
    seal = result["seals"][0]
    assert seal["throttled"] is False and "throttled_s" not in seal
    assert seal["reseed"]["layout"] == LAYOUT_PER_TURN
    assert seal["warm"]["ok"] is True
    # The warm carries the sealed region, so the block the seal added is the
    # only cold one and the next turn sends exactly these bytes.
    warmed = brain.gateway.requests[-1].messages[0]["content"]
    assert brain.assembler.build("anything", session_id=SESSION).messages[0]["content"] \
        == warmed
    # And the throttle a `spend_down` reseal sets is untouched.
    assert brain._history_after == 0.0


@pytest.mark.asyncio
async def test_the_ceiling_fires_one_summary_at_priority_one(store, monkeypatch):
    brain = _per_turn_brain(store, monkeypatch, history_max_blocks=2)
    for n in range(1, 4):
        say(store, SESSION, f"r{n}", f"question {n}", f"answer {n}")
        await brain.per_turn_seal(SESSION)

    summary = brain.history_summary
    assert summary is not None and summary["ok"] is True
    assert summary["event"] == "history_summary"
    assert summary["prompt_tokens"] == 900 and summary["completion_tokens"] == 42
    assert summary["turns"] > 0 and summary["ms"] >= 0

    req = brain.gateway.completions[-1]
    assert req.tier == "a" and req.priority == 1
    assert req.max_tokens == brain.config.history_summary_max_tokens == 256
    assert req.thinking is False, "a thinking summary spends the budget reasoning"
    assert req.tags["consumer"] == "history_summary"
    first = brain.gateway.completions[0].messages[-1]["content"]
    assert "question 1" in first, "the region's oldest text goes in"
    if len(brain.gateway.completions) > 1:
        # A ceiling of two summarises often, and a later call carries the
        # earlier summary at the front of its text: a condensation is folded
        # forward, never dropped.
        assert "Ryan asked about gaits" in req.messages[-1]["content"]
    # D-D1 (a): the deadline is the floor plus what the call itself costs.
    expected = summary_deadline_s(
        summary["input_tokens"], req.max_tokens,
        floor=brain.config.history_summary_deadline_s,
        per_input_token=brain.config.history_summary_s_per_input,
        per_output_token=brain.config.history_summary_s_per_output)
    assert req.deadline_s == pytest.approx(expected)
    assert req.deadline_s > brain.config.history_summary_deadline_s

    region = brain.assembler.histories[SESSION]
    # A ceiling of two on three turns: the oldest half is folded whenever the
    # region reaches it, and nothing is ever dropped.
    assert region.summaries >= 1 and region.dropped == 0
    system = brain.assembler.build("x", session_id=SESSION).messages[0]["content"]
    assert SUMMARY_MARKER in system and "Ryan asked about gaits" in system
    assert stub_tokens(system) % BLOCK_TOKENS == 0, "and it was re-sealed"

    rows = [r for r in store.query("ledger", where={"source": "gateway"})
            if (r["json"] or {}).get("event") == "history_summary"]
    assert rows and rows[0]["json"]["session_id"] == SESSION
    # D-D1 (d): the summary is persisted, so a restart adopts it instead of
    # paying Tier A for the same condensation again.
    row = store.get("state", summary_state_key(SESSION))
    assert row is not None
    saved = row["json"]
    assert saved["text"] == region.summary and saved["upto_row_id"] == region.summary_upto
    assert saved["covered"] == region.summarised


@pytest.mark.asyncio
async def test_a_summary_call_that_fails_never_costs_a_turn(store, monkeypatch):
    brain = _per_turn_brain(store, monkeypatch, history_max_blocks=2)
    brain.gateway.error = RuntimeError("tier a: connection refused")
    for n in range(1, 4):
        say(store, SESSION, f"r{n}", f"question {n}", f"answer {n}")
        await brain.per_turn_seal(SESSION)

    region = brain.assembler.histories[SESSION]
    assert region.summary_failures >= 1 and region.summaries == 0
    system = brain.assembler.build("x", session_id=SESSION).messages[0]["content"]
    assert "question 1" in system, "the region is exactly as it was"
    assert brain.history_summary["ok"] is False
    assert "connection refused" in brain.history_summary["error"]
    # Recorded either way, and the next turn retries.
    rows = [r for r in store.query("ledger", where={"source": "gateway"})
            if (r["json"] or {}).get("event") == "history_summary"]
    assert rows and rows[-1]["json"]["ok"] is False
    # Not "at the next seal": the backoff holds the next attempt off for a
    # minute, and one failed call is one ledger row rather than one per turn.
    assert region.needs_summary is False
    assert region.summary_backoff_s == SUMMARY_RETRY_MIN_S
    assert len(rows) == 1, "one failure, one call, one row"
    assert region.may_summarise(time.time() + SUMMARY_RETRY_MIN_S + 1) is True


@pytest.mark.asyncio
async def test_the_store_hook_seals_the_session_whose_turn_landed(store, monkeypatch):
    """The trigger: `Store.register_view_hook` on `turns`, and only a reply."""
    brain = _per_turn_brain(store, monkeypatch)
    brain._arm_per_turn_seal()
    assert "history-per-turn" in store.view_hooks

    store.append("turns", {"session_id": PROBE, "role": "user", "text": "hello",
                           "run_id": "h1"}, writer="test")
    await asyncio.sleep(0)
    assert brain._history_task is None, "a user row is not a terminal turn"

    store.append("turns", {"session_id": PROBE, "role": "assistant", "text": "hi",
                           "run_id": "h1"}, writer="test")
    await asyncio.sleep(0)
    assert brain._history_task is not None
    await brain._history_task
    assert brain.assembler.histories[PROBE].blocks == 1
    assert SESSION not in brain.assembler.histories, "and only that session"


# -- task 14 Part D.10: the summariser that could not finish ----------------
def test_the_deadline_is_sized_from_the_call_and_not_a_constant():
    """Defect D-D1's arithmetic, as an assertion.

    `docs/results/14-mind-slice-1.md` D.9.6: 34 `history_summary` calls on
    `reachy`, 34 `DeadlineExceeded` at 30 s. The one that completed (23:36:01Z)
    carried **16,590 prompt tokens** and decoded **306 completion tokens in
    29,692 ms** -- 10.3 tok/s -- so the old bound of 384 output tokens was
    ~37 s of decode alone and no 30 s deadline could ever have covered it.
    """
    from brain.context.history import (
        DEFAULT_SUMMARY_DEADLINE_S,
        DEFAULT_SUMMARY_MAX_TOKENS,
    )

    # What the robot actually sent, under the deadline it actually had.
    assert DEFAULT_SUMMARY_MAX_TOKENS * 0.097 > 0.8 * DEFAULT_SUMMARY_DEADLINE_S, (
        "the output alone is most of the floor: the floor cannot be the deadline")
    sized = summary_deadline_s(16_590, 384, floor=30.0)
    assert sized > 30.0 + 384 * 0.1, "the output allowance dominates"
    assert sized > 70.0, "and the 30 s that failed 34 times is not near it"
    # The shipped shape: the oldest half of a robot-sized region, 256 out.
    assert 60.0 < summary_deadline_s(8_300, 256, floor=30.0) < 90.0
    # Every term is linear and every term is a knob.
    assert summary_deadline_s(0, 0, floor=12.0) == 12.0
    assert summary_deadline_s(1_000, 0, floor=0.0, per_input_token=0.001) == 1.0
    assert summary_deadline_s(0, 100, floor=0.0, per_output_token=0.5) == 50.0


def test_the_oldest_half_is_cut_on_a_run_boundary(store):
    """A person's line and the robot's answer to it are folded together."""
    asm = per_turn_assembler(store, history_max_blocks=3)
    for n in range(1, 7):
        turn_and_seal(asm, store, n)
    region = asm.histories[SESSION]
    cut = region.summary_split()
    assert cut == region.foldable_blocks()[0], "a whole block, never half of one"
    assert region.entries[cut - 1].run_id != region.entries[cut].run_id
    text, upto, turns = region.begin_summary()
    assert upto == region.entries[cut - 1].row_id
    assert turns == cut
    # And the newest half never reaches the model.
    assert "question 6" not in text and "question 1" in text


def test_a_reply_cut_at_max_tokens_loses_its_partial_line():
    """`finish_reason == "length"`: the last line is half a sentence, and half
    a sentence in the system prompt is worse than nine lines instead of ten."""
    from brain.context.history import summary_body

    text = "Ryan said hello.\nHe asked about gaits.\nThe robot began to expl"
    assert summary_body(text).endswith("began to expl")
    assert summary_body(text, drop_partial=True) == (
        "Ryan said hello.\nHe asked about gaits.")
    # One line and nothing else is kept whole: dropping it is dropping the
    # summary, and an empty summary is a failed summary.
    assert summary_body("one line only", drop_partial=True) == "one line only"


def test_a_restart_adopts_the_persisted_summary_and_never_replays_its_turns(store):
    """D-D1 (d). Part E.2 kept the summary in memory only, so a restart rebuilt
    the region from `turns`, found it over the ceiling and paid Tier A for the
    same condensation again -- and on `reachy`, where the call never came back,
    it paid the failed call from every start for ever."""
    asm = per_turn_assembler(store, history_max_blocks=3)
    for n in range(1, 5):
        turn_and_seal(asm, store, n)
    region = asm.histories[SESSION]
    _text, upto, turns = region.begin_summary()
    region.install_summary("Ryan asked about gaits and the kitchen.", upto)
    store.set("state", summary_state_key(SESSION), {"json": {
        "session": SESSION, "text": region.summary, "upto_row_id": upto,
        "covered": turns, "boundary_seq": region.boundary_seq,
        "chars": len(region.summary), "at": region.summary_at,
    }}, writer="test")

    # The restart: a new region, the same store.
    fresh = SessionHistory(SESSION, block=BLOCK_TOKENS, max_blocks=3,
                           layout=LAYOUT_PER_TURN)
    source = HistorySource(store)
    source.refresh(fresh)

    assert fresh.summary == region.summary, "the summary came back"
    assert fresh.summary_upto == upto
    assert fresh.turns == len(region.entries), "and only the turns it does not cover"
    assert all(e.row_id > upto for e in fresh.entries)
    rendered = fresh.lines_text()
    assert "question 1" not in rendered and "Ryan asked about gaits" in rendered

    # A row from another day is not adopted: the region resets on the boundary.
    other = SessionHistory(SESSION, block=BLOCK_TOKENS, max_blocks=3,
                           layout=LAYOUT_PER_TURN)
    other.boundary_seq = 999_999
    assert source.adopt_summary(other) is False


@pytest.mark.asyncio
async def test_the_summariser_yields_while_the_robot_is_speaking(store, monkeypatch):
    """`REWRITE-PLAN.md` 6.1's final form: the summariser is an ambient Tier A
    consumer like any other, so it yields to speech. D.9.6 measured all 34 of
    its calls going out *under* the robot's own audio with the hold up, because
    it is not a scheduler job and the Part D gate only held jobs."""
    import types

    from brain.scheduler.hold import SpeechHold

    brain = _per_turn_brain(store, monkeypatch, history_max_blocks=2)
    hold = SpeechHold()
    brain.scheduler = types.SimpleNamespace(speech_hold=hold)
    hold.hold("first token")

    for n in range(1, 4):
        say(store, SESSION, f"r{n}", f"question {n}", f"answer {n}")
        await brain.per_turn_seal(SESSION)

    region = brain.assembler.histories[SESSION]
    assert brain.gateway.completions == [], "not one call while it speaks"
    assert region.summary_deferred >= 1 and region.summary_failures == 0, (
        "deferred is not failed: the backoff is untouched")
    assert region.at_ceiling and region.summary == ""
    assert "question 1" in brain.assembler.build("x", session_id=SESSION).messages[0][
        "content"], "and the region is served verbatim in the meantime"

    hold.release("audio.end")
    # The deferral asks the caller to come back in a few seconds rather than
    # spinning on the valve; the next terminal turn is normally sooner.
    assert region.summary_retry_at > 0.0
    region.summary_retry_at = 0.0
    result = await brain.summarise_history(SESSION)
    assert result["ok"] is True and brain.gateway.completions


@pytest.mark.asyncio
async def test_only_one_summary_is_in_flight_in_the_whole_process(store, monkeypatch):
    """One per region was Part E.2's rule; on a robot with a second session
    open that is two priority-1 Tier A calls at once, which is the load D-D1
    was made of."""
    brain = _per_turn_brain(store, monkeypatch, history_max_blocks=2)
    brain._summary_session = "reachy-iv"  # one is already running elsewhere
    for n in range(1, 4):
        say(store, SESSION, f"r{n}", f"question {n}", f"answer {n}")
        say(store, PROBE, f"p{n}", f"probe {n}", f"reply {n}")
        await brain.per_turn_seal(SESSION)
        await brain.per_turn_seal(PROBE)

    assert brain.gateway.completions == [], "neither session made the second call"
    for session in (SESSION, PROBE):
        region = brain.assembler.histories[session]
        assert region.at_ceiling and region.summary == ""
        assert region.summary_in_flight is False, "and neither one claimed it"
        assert region.summary_failures == 0

    result = await brain.summarise_history(SESSION)
    assert result["ran"] is False and "in flight" in result["reason"]

    brain._summary_session = None
    result = await brain.summarise_history(SESSION)
    assert result["ok"] is True and len(brain.gateway.completions) == 1


@pytest.mark.asyncio
async def test_a_deferred_summary_comes_back_on_its_own(store, monkeypatch):
    """`needs_summary` is only asked after a seal, so a region that reaches its
    ceiling on the LAST turn of a conversation -- or that is over it at a
    restart -- would wait for the next person to speak. Task 14 Part D.10 arms
    a retry instead, and the retry re-asks every condition when it wakes."""
    import types

    from brain.scheduler.hold import SpeechHold

    brain = _per_turn_brain(store, monkeypatch, history_max_blocks=2)
    brain._history_loop = asyncio.get_running_loop()
    hold = SpeechHold()
    brain.scheduler = types.SimpleNamespace(speech_hold=hold)
    hold.hold("first token")
    for n in range(1, 4):
        say(store, SESSION, f"r{n}", f"question {n}", f"answer {n}")
        await brain.per_turn_seal(SESSION)

    region = brain.assembler.histories[SESSION]
    assert region.summary_deferred >= 1 and brain.gateway.completions == []
    assert brain._summary_retry is not None, "and it is coming back"

    # The retry wakes while the robot is still speaking: it defers again
    # rather than sending, and arms itself once more.
    brain._summary_retry.cancel()
    brain._summary_retry = None
    region.summary_retry_at = 0.0
    brain._arm_summary_retry(SESSION, 1.0)
    await asyncio.wait_for(brain._summary_retry, timeout=5)
    assert brain.gateway.completions == [], "still speaking, still nothing sent"

    # The audio ends; the next retry sends.
    hold.release("audio.end")
    region.summary_retry_at = 0.0
    brain._summary_retry = None
    brain._arm_summary_retry(SESSION, 1.0)
    await asyncio.wait_for(brain._summary_retry, timeout=10)
    assert len(brain.gateway.completions) == 1
    assert region.summaries == 1 and region.summary


# ==========================================================================
# Task 14 Part F.6: the fold keeps the robot's register
#
# `docs/results/14-mind-slice-1.md` F.0 diagnosed the "I hear you." collapse:
# the first persisted summary landed at 00:12:56Z and the next nine replies
# were "I hear you." Its ten lines were every one of them about what Ryan
# said, it had replaced several hundred verbatim examples of the robot's own
# voice, and the fold kept shortening the verbatim tail until every exchange
# left in the region was `fragment` -> `"I hear you."`.
#
# The ruling, 2026-09-07, verbatim: "The history summary carries the robot's
# register: it is written in the first person as the robot's own recap of both
# sides, it keeps the robot's last two replies verbatim inside the summary
# block, and the newest sealed block is never folded, so the model always sees
# recent examples of its own voice. Add a test that a fold leaves at least one
# verbatim assistant line and the register line in the prompt."
# ==========================================================================
from brain.context.history import (  # noqa: E402
    DEFAULT_ROBOT_LABEL,
    SUMMARY_MIN_INTERVAL_S,
    SUMMARY_REGISTER,
    SUMMARY_VERBATIM_NOTE,
    SUMMARY_VERBATIM_REPLIES,
    summary_messages,
)


def _fold(asm, session=SESSION, text="I asked them about gaits and they told me."):
    """Fold this region once, the way the process does: claim, install, seal."""
    region = asm.histories[session]
    _sent, upto, turns = region.begin_summary()
    folded = region.install_summary(text, upto)
    asm.seal_history(session, stub_tokens)
    return region, upto, turns, folded


def test_a_fold_leaves_the_register_line_and_a_verbatim_reply_in_the_prompt(store):
    """The ruling's own test, asserted on the assembled messages.

    Not on the region's internals: what matters is what the model is shown, so
    this goes through the assembler and reads the system message.
    """
    asm = per_turn_assembler(store, history_max_blocks=8)
    for n in range(1, 10):
        turn_and_seal(asm, store, n)
    region = asm.histories[SESSION]
    assert region.needs_summary

    _region, _upto, turns, folded = _fold(asm)
    assert folded == turns
    system = asm.build("x", session_id=SESSION).messages[0]["content"]

    # 1. the register line, in the first person, with the robot's own name.
    register = SUMMARY_REGISTER.format(robot=DEFAULT_ROBOT_LABEL)
    assert register in system
    assert "I am " in register and DEFAULT_ROBOT_LABEL in register

    # 2. at least one verbatim assistant line -- inside the summary block.
    assert SUMMARY_VERBATIM_NOTE in system
    quoted = [line for line in system.splitlines()
              if line.startswith(f'{DEFAULT_ROBOT_LABEL}: "')]
    assert len(quoted) >= 1
    assert len(region.summary_verbatim) == SUMMARY_VERBATIM_REPLIES
    for line in region.summary_verbatim:
        assert line in system
        assert line.startswith(f'{DEFAULT_ROBOT_LABEL}: "') and line.endswith('"')
    # They are the robot's replies from the turns the fold took away, so the
    # prompt keeps examples of its own voice even where the transcript is gone.
    assert any(f'answer {n}' in line for n in range(1, 10)
               for line in region.summary_verbatim)

    # 3. and the model's own recap is there, under the marker.
    assert SUMMARY_MARKER in system and "I asked them about gaits" in system


def test_the_fold_never_touches_the_newest_sealed_block(store):
    """"fold the oldest half of the blocks EXCLUDING the newest".

    One `per_turn` seal is one turn is one block, so at a ceiling of eight the
    fold takes four of the seven foldable blocks and the newest sealed turn
    stays verbatim whatever happens -- which is the property Part F.0's
    collapse did not have.
    """
    asm = per_turn_assembler(store, history_max_blocks=8)
    for n in range(1, 10):
        turn_and_seal(asm, store, n)
    region = asm.histories[SESSION]
    marks = region.foldable_blocks()
    assert len(marks) == 7, "eight blocks sealed, seven of them foldable"

    cut = region.summary_split()
    assert cut == marks[3], "the oldest four of the seven"
    newest_block = region.entries[marks[-1]:region.sealed_entries]
    assert newest_block, "the newest sealed block has entries of its own"
    assert cut <= marks[-1] < region.sealed_entries

    _region, _upto, turns, _folded = _fold(asm)
    assert turns == cut
    system = asm.build("x", session_id=SESSION).messages[0]["content"]
    for entry in newest_block:
        assert entry.line in system, "the newest sealed block is untouched"
    assert "question 1" not in system, "and the oldest blocks are folded away"
    assert "question 9" in system


def test_two_sealed_blocks_fold_one(store):
    """The ruling's edge case: "if only two blocks are sealed, fold one"."""
    asm = per_turn_assembler(store, history_max_blocks=2)
    for n in range(1, 3):
        turn_and_seal(asm, store, n)
    region = asm.histories[SESSION]
    assert region.blocks == 2 and len(region.foldable_blocks()) == 1
    assert region.summary_split() == 2, "one block, which is one exchange"

    _region, _upto, turns, folded = _fold(asm)
    assert turns == folded == 2
    system = asm.build("x", session_id=SESSION).messages[0]["content"]
    assert "question 1" not in system and "question 2" in system


def test_a_re_summary_carries_the_prior_summary_and_the_two_newest_replies(store):
    """A second fold condenses the first rather than dropping it, and the
    quoted replies move on to the newer ones."""
    asm = per_turn_assembler(store, history_max_blocks=3)
    for n in range(1, 5):
        turn_and_seal(asm, store, n)
    region, _upto, _turns, _folded = _fold(asm, text="First: I asked about gaits.")
    first_verbatim = list(region.summary_verbatim)
    assert first_verbatim

    # The next fold's request carries the first summary: since brief 605 as
    # the note its turns extend (`fold_prior`), not as part of their text.
    for n in range(5, 9):
        turn_and_seal(asm, store, n)
    region.summary_at = None  # the minute-long floor is not what is under test
    assert region.needs_summary
    sent, upto, _turns = region.begin_summary()
    assert region.fold_prior == "First: I asked about gaits."
    request = summary_messages(sent, robot=DEFAULT_ROBOT_LABEL, prior=region.fold_prior)
    assert "First: I asked about gaits." in request[-1]["content"], \
        "the prior summary is folded forward"

    region.install_summary("Second: I answered about the kitchen too.", upto)
    asm.seal_history(SESSION, stub_tokens)
    system = asm.build("x", session_id=SESSION).messages[0]["content"]
    assert "Second: I answered" in system
    assert "First: I asked about gaits." not in system, "condensed, not stacked"
    assert len(region.summary_verbatim) == SUMMARY_VERBATIM_REPLIES
    assert region.summary_verbatim != first_verbatim, "the newest replies won"
    assert SUMMARY_REGISTER.format(robot=DEFAULT_ROBOT_LABEL) in system
    for line in region.summary_verbatim:
        assert line in system


def test_the_summary_prompt_asks_for_a_first_person_recap_of_both_sides(store):
    """Part F.0's mechanism, closed in the prompt: the old instruction asked
    for facts, and on that corpus every fact was Ryan's."""
    messages = summary_messages("reachy: answer 1\nryan: question 1", robot="reachy")
    system, user = messages[0]["content"], messages[1]["content"]
    assert "reachy" in system and "first person" in system
    assert "what you said" in system, "both sides, not only theirs"
    assert "in the first person as reachy" in user
    assert '"I said"' in user or "I said" in user
    assert user.endswith("reachy: answer 1\nryan: question 1")


def test_the_persisted_row_carries_the_quoted_replies(store):
    """The row shape in `docs/contracts/store.md`, and a restart that keeps the
    robot's own examples of its own voice."""
    asm = per_turn_assembler(store, history_max_blocks=3)
    for n in range(1, 5):
        turn_and_seal(asm, store, n)
    region, upto, turns, _folded = _fold(asm)
    row = {
        "session": SESSION, "text": region.summary,
        "verbatim": list(region.summary_verbatim),
        "upto_row_id": upto, "covered": turns,
        "boundary_seq": region.boundary_seq, "chars": len(region.summary),
        "at": region.summary_at, "summaries": region.summaries,
    }
    store.set("state", summary_state_key(SESSION), {"json": row}, writer="test")

    fresh = SessionHistory(SESSION, block=BLOCK_TOKENS, max_blocks=3,
                           layout=LAYOUT_PER_TURN)
    HistorySource(store).refresh(fresh)
    assert fresh.summary == region.summary
    assert fresh.summary_verbatim == region.summary_verbatim
    rendered = fresh.lines_text()
    assert SUMMARY_REGISTER.format(robot=DEFAULT_ROBOT_LABEL) in rendered
    for line in fresh.summary_verbatim:
        assert line in rendered

    # A row written before Part F.6 has no `verbatim` key at all, and adopting
    # it is not an error: the region simply has none until its next fold.
    older = dict(row)
    older.pop("verbatim")
    store.set("state", summary_state_key(PROBE), {"json": dict(older, session=PROBE)},
              writer="test")
    other = SessionHistory(PROBE, block=BLOCK_TOKENS, max_blocks=3,
                           layout=LAYOUT_PER_TURN)
    assert HistorySource(store).adopt_summary(other) is True
    assert other.summary_verbatim == []
    assert other.summary == region.summary
    # (an empty region renders nothing at all, summary or no summary -- the
    # block is only in the prompt once there is a conversation under it.)
    assert other.summary_block_lines() and SUMMARY_VERBATIM_NOTE not in "".join(
        other.summary_block_lines())


def test_two_folds_of_one_region_are_a_minute_apart_at_least(store):
    """The fold is a fraction of the BLOCKS now, so a ceiling low enough that
    one fold cannot get under it would otherwise summarise on every seal."""
    asm = per_turn_assembler(store, history_max_blocks=2)
    for n in range(1, 3):
        turn_and_seal(asm, store, n)
    region, _upto, _turns, _folded = _fold(asm)
    at = region.summary_at
    assert at is not None
    for n in range(3, 6):
        turn_and_seal(asm, store, n)
    assert region.at_ceiling
    assert region.may_summarise(at + 1.0) is False, "not twice inside the minute"
    assert region.may_summarise(at + SUMMARY_MIN_INTERVAL_S + 1.0) is True
    # And the region is served whole while it waits, exactly as it is while a
    # call is in flight.
    assert "question 3" in asm.build("x", session_id=SESSION).messages[0]["content"]


def test_a_silence_marker_is_not_an_example_of_the_robots_voice(store):
    """Task 14 Part F.6.2.3, from the first live fold: it kept
    `reachy: "[stayed silent]"` and sixteen characters of a superseded reply.
    Neither is an example of anything, and the block has room for two."""
    from brain.context.history import SUMMARY_VERBATIM_MIN_CHARS, _pick_verbatim

    asm = per_turn_assembler(store, history_max_blocks=8)
    say(store, SESSION, "v1", "question 1", "This is a real reply, long enough to read.")
    asm.refresh_history(SESSION)
    asm.seal_history(SESSION, stub_tokens)
    say(store, SESSION, "v2", "question 2", "")          # a SILENT run
    asm.refresh_history(SESSION)
    asm.seal_history(SESSION, stub_tokens)
    say(store, SESSION, "v3", "question 3", "Roger — we")  # superseded mid-reply
    asm.refresh_history(SESSION)
    asm.seal_history(SESSION, stub_tokens)
    for n in range(4, 11):
        turn_and_seal(asm, store, n)
    region = asm.histories[SESSION]

    region.begin_summary()
    region.install_summary("I recapped it.", region.entries[5].row_id)
    # Three replies were folded: one real one, one SILENT run and ten
    # characters of a superseded one. Only the real one is quotable, and a
    # short list is not padded with the others.
    assert region.summary_verbatim == [
        f'{LABEL}: "This is a real reply, long enough to read."']
    for line in region.summary_verbatim:
        assert SILENT_MARKER not in line, "silence is not a voice"
        assert "Roger — we" not in line, "and half a superseded reply is not one either"

    # The floor gives way rather than leaving the block with no example at all.
    only_bad = ['reachy: "ok"', 'reachy: "[stayed silent]"']
    picked = _pick_verbatim([], only_bad)
    assert len(picked) == 2 and picked == only_bad
    assert SUMMARY_VERBATIM_MIN_CHARS > len("ok")

    # And a later fold with two good replies in it fills the block again.
    region.summary_at = None
    for n in range(11, 20):
        turn_and_seal(asm, store, n)
    region.begin_summary()
    region.install_summary("I recapped it again.", region.entries[3].row_id)
    assert len(region.summary_verbatim) == SUMMARY_VERBATIM_REPLIES
    assert all("answer" in line for line in region.summary_verbatim)


# ==========================================================================
# Task 18 Part E: the fold waits for silence, with a backstop
# ==========================================================================
#
# The ruling task 14 left for this slice, recorded verbatim at
# `docs/rules/brain-core.md` section 8:
#
#   "The summariser under continuous speech: the fold is deferred until 20 s
#   of silence on the session (a knob), since it is background work, and the
#   region may run over its ceiling meanwhile at ~45 ms a block. One backstop:
#   at ceiling plus four blocks the summariser runs exempt from the voice
#   abort once it is past its prefill, so a long conversation cannot grow the
#   region without bound."
#
# Source: task 14 F.6.2.3 -- summaries 0, deferrals 52, blocks 8 -> 10 under
# speech, cleared the moment the room went quiet. Both branches below. The
# gateway's half of the exemption (abortable before the first token, left
# alone after it) is `tests/rules/test_ambient_abort.py` section 4.

#: A turn long enough that a few of them close one 1,568-token block, so a
#: test can actually reach `max_blocks + fold_backstop_blocks` sealed blocks.
LONG_TURN = " ".join(["word"] * 400)


def _fold_brain(store, monkeypatch, **cfg):
    """`_per_turn_brain` with the silence gate at its shipped default."""
    cfg.setdefault("history_fold_silence_s", 20.0)
    return _per_turn_brain(store, monkeypatch, **cfg)


def test_the_two_fold_knobs_are_read_and_carried_to_the_region():
    from brain.app import Config
    from brain.context.history import (
        DEFAULT_FOLD_BACKSTOP_BLOCKS,
        DEFAULT_FOLD_SILENCE_S,
    )

    assert DEFAULT_FOLD_SILENCE_S == 20.0
    assert DEFAULT_FOLD_BACKSTOP_BLOCKS == 4
    assert Config.from_env({}).history_fold_silence_s == DEFAULT_FOLD_SILENCE_S
    assert Config.from_env({}).history_fold_backstop_blocks == DEFAULT_FOLD_BACKSTOP_BLOCKS
    assert Config.from_env(
        {"BRAIN_HISTORY_FOLD_SILENCE_S": "45"}).history_fold_silence_s == 45.0
    assert Config.from_env(
        {"BRAIN_HISTORY_FOLD_BACKSTOP_BLOCKS": "2"}).history_fold_backstop_blocks == 2
    # Negatives are clamped rather than rejected: 0 silence is "fold at the
    # ceiling, as before", 0 backstop is "the backstop IS the ceiling".
    assert Config.from_env(
        {"BRAIN_HISTORY_FOLD_SILENCE_S": "-5"}).history_fold_silence_s == 0.0

    asm = assembler(history_layout=LAYOUT_PER_TURN, history_max_blocks=8,
                    history_fold_silence_s=20.0, history_fold_backstop_blocks=4)
    region = asm.session_history(SESSION)
    assert region.fold_silence_s == 20.0 and region.fold_backstop_blocks == 4
    region.sealed_blocks = 11
    assert region.at_ceiling and not region.at_backstop
    region.sealed_blocks = 12
    assert region.at_backstop, "ceiling 8 + 4 blocks is the backstop"


@pytest.mark.asyncio
async def test_the_fold_is_deferred_while_the_turns_keep_coming(store, monkeypatch):
    """Task 14 F.6.2.3's own conditions: a turn every 15 s, a call that takes
    ~20 s, and a region at its ceiling. Not one call is made, nothing fails,
    the region is served whole -- and the seal keeps running every turn."""
    brain = _fold_brain(store, monkeypatch, history_max_blocks=2)
    region = None
    for n in range(1, 7):
        say(store, SESSION, f"r{n}", f"question {n}", f"answer {n}")
        await brain.per_turn_seal(SESSION)
        region = brain.assembler.histories[SESSION]
        # The gap before the next person speaks: 15 s, which is the shorter
        # end of the 15-30 s F.6.2.3 measured, and the fold is asked again in
        # it. Fifteen is not twenty, so it waits.
        region.last_turn_at = time.time() - 15.0
        assert region.fold_ready() is False
        if region.at_ceiling:
            asked = await brain.summarise_history(SESSION)
            assert asked["waiting_for_silence"] is True and asked["ran"] is False
            assert asked["silent_for_s"] == pytest.approx(15.0, abs=1.0)
            assert asked["retry_in_s"] == pytest.approx(5.0, abs=1.0)

    assert region.at_ceiling, "the region reached its ceiling on turn 2"
    assert brain.gateway.completions == [], "and not one summary call was made"
    assert region.deferred_silence >= 5, "every one of them counted"
    assert region.summaries == 0 and region.summary == ""
    assert region.summary_failures == 0 and region.summary_backoff_s == 0.0
    assert region.summary_deferred == 0, "a silence deferral is not the yield rule's"

    # The whole point of waiting: the region is served verbatim meanwhile, and
    # it is still sealed and warmed after every turn (the ~45 ms a block the
    # ruling says the region may run over its ceiling at).
    system = brain.assembler.build("x", session_id=SESSION).messages[0]["content"]
    assert "question 1" in system and "question 6" in system
    assert region.sealed_blocks == region.max_blocks and region.reseeds >= 2
    assert region.dropped == 0, "and nothing was dropped while it waited"
    # At the ceiling the appended lines gather in one open block rather than
    # re-padding above it every turn (task 14 Part E.2, `needs_reseal`); that
    # is unchanged, and it is the ~45 ms a block the ruling budgets for.


@pytest.mark.asyncio
async def test_the_fold_fires_once_the_room_has_been_quiet_for_the_knob(store, monkeypatch):
    brain = _fold_brain(store, monkeypatch, history_max_blocks=2)
    for n in range(1, 4):
        say(store, SESSION, f"r{n}", f"question {n}", f"answer {n}")
        await brain.per_turn_seal(SESSION)
    region = brain.assembler.histories[SESSION]
    assert brain.gateway.completions == [] and region.deferred_silence >= 1

    # Nineteen seconds is not enough...
    region.last_turn_at = time.time() - 19.0
    assert region.fold_ready() is False
    # ...and twenty-one is.
    region.last_turn_at = time.time() - 21.0
    assert region.fold_ready() is True

    result = await brain.summarise_history(SESSION)
    assert result["ok"] is True and result["backstop"] is False
    assert result["exempt"] is False, "a fold on silence has nothing to be exempt from"
    assert region.summaries == 1 and SUMMARY_MARKER in region.region_text()
    assert region.backstop_folds == 0
    assert len(brain.gateway.completions) == 1


@pytest.mark.asyncio
async def test_the_deferred_fold_comes_back_when_the_room_goes_quiet(store, monkeypatch):
    """Under silence there is no next terminal turn to restart the fold, so
    the armed retry (`Brain._arm_summary_retry`) is the schedule it runs on.
    It is asked to come back when the silence gate would open, not in 5 s."""
    brain = _fold_brain(store, monkeypatch, history_max_blocks=2)
    brain._history_loop = asyncio.get_running_loop()
    for n in range(1, 4):
        say(store, SESSION, f"r{n}", f"question {n}", f"answer {n}")
        await brain.per_turn_seal(SESSION)
    region = brain.assembler.histories[SESSION]
    assert brain._summary_retry is not None, "and it is coming back"

    # The retry was armed for the silence gate, not for the yield rule's five
    # seconds: the last turn was moments ago, so it is ~20 s out.
    assert region.next_fold_at() - time.time() > 15.0
    brain._summary_retry.cancel()
    brain._summary_retry = None

    # The room has now been quiet for 19.5 s. One second later it is 20.5.
    region.last_turn_at = time.time() - 19.5
    brain._arm_summary_retry(SESSION, 1.0)
    await asyncio.wait_for(brain._summary_retry, timeout=10)

    assert region.summaries == 1 and region.summary
    assert len(brain.gateway.completions) == 1
    assert region.summary_failures == 0


@pytest.mark.asyncio
async def test_the_backstop_folds_at_ceiling_plus_n_while_the_room_talks(store, monkeypatch):
    """The other half of the ruling. The session never stops talking, so the
    silence gate never opens; at ceiling + N sealed blocks the fold stops
    waiting, and it asks the gateway for the past-prefill exemption."""
    from brain.gateway import AMBIENT_EXEMPT_TAG, EXEMPT_PAST_PREFILL

    brain = _fold_brain(store, monkeypatch, history_max_blocks=2,
                        history_fold_backstop_blocks=1)
    region = None
    for n in range(1, 10):
        say(store, SESSION, f"r{n}", f"question {n} {LONG_TURN}",
            f"answer {n} {LONG_TURN}")
        await brain.per_turn_seal(SESSION)
        region = brain.assembler.histories[SESSION]
        if region.summaries:
            break

    assert region.summaries == 1, "the backstop fired without any silence at all"
    assert region.backstop_folds == 1
    assert region.silent_for() < region.fold_silence_s, "nobody stopped talking"
    assert region.deferred_silence >= 1, "and it had been waiting until then"

    req = brain.gateway.completions[-1]
    assert req.tags[AMBIENT_EXEMPT_TAG] == EXEMPT_PAST_PREFILL
    assert req.tier == "a" and req.priority == 1 and req.thinking is False
    assert type(req).__name__ == "TurnRequest", (
        "and it streams: a non-streaming call has no observable prefill")


@pytest.mark.asyncio
async def test_a_fold_below_the_backstop_asks_for_no_exemption(store, monkeypatch):
    """The tag is per CALL, not per consumer. A fold that ran because the room
    went quiet is abortable exactly as it always was."""
    from brain.gateway import AMBIENT_EXEMPT_TAG

    brain = _fold_brain(store, monkeypatch, history_max_blocks=2)
    for n in range(1, 4):
        say(store, SESSION, f"r{n}", f"question {n}", f"answer {n}")
        await brain.per_turn_seal(SESSION)
    region = brain.assembler.histories[SESSION]
    region.last_turn_at = time.time() - 21.0
    assert (await brain.summarise_history(SESSION))["ok"] is True

    req = brain.gateway.completions[-1]
    assert AMBIENT_EXEMPT_TAG not in req.tags
    assert req.tags["consumer"] == "history_summary"


@pytest.mark.asyncio
async def test_the_backstop_does_not_bypass_the_speech_hold(store, monkeypatch):
    """A decision worth a test. The exemption is about the abort, not about
    the hold: F.6.2.3 measured nine summary calls getting OUT under continuous
    speech and every one of them aborted, so the abort was the binding
    constraint. The hold stays exactly as the yield rule wrote it."""
    import types

    from brain.scheduler.hold import SpeechHold

    # Backstop 0 blocks: the backstop is the ceiling, so the silence gate is
    # never what is being tested here.
    brain = _fold_brain(store, monkeypatch, history_max_blocks=2,
                        history_fold_backstop_blocks=0)
    hold = SpeechHold()
    brain.scheduler = types.SimpleNamespace(speech_hold=hold)
    hold.hold("first token")
    for n in range(1, 4):
        say(store, SESSION, f"r{n}", f"question {n}", f"answer {n}")
        await brain.per_turn_seal(SESSION)

    region = brain.assembler.histories[SESSION]
    assert region.at_backstop and brain.gateway.completions == []
    assert region.summary_deferred >= 1, "the yield rule held it, backstop or not"
    assert region.summary_failures == 0

    hold.release("audio.end")
    region.summary_retry_at = 0.0
    result = await brain.summarise_history(SESSION)
    assert result["ok"] is True and result["backstop"] is True


@pytest.mark.asyncio
async def test_the_region_never_runs_more_than_one_seal_past_the_backstop(store, monkeypatch):
    """"So a long conversation cannot grow the region without bound." The
    overshoot is one seal's worth of blocks, because the fold is asked after
    the seal that crossed the line, not during it."""
    brain = _fold_brain(store, monkeypatch, history_max_blocks=2,
                        history_fold_backstop_blocks=1)
    backstop = 2 + 1
    seen: list[int] = []
    step = 0
    region = None
    for n in range(1, 21):
        # BRIEF 604: each fold's recap is its own; the prior one handed back
        # unchanged is refused and folds nothing.
        brain.gateway.text = f"I recapped the gait talk up to question {n}."
        say(store, SESSION, f"r{n}", f"question {n} {LONG_TURN}",
            f"answer {n} {LONG_TURN}")
        before = region.sealed_blocks if region is not None else 0
        await brain.per_turn_seal(SESSION)
        region = brain.assembler.histories[SESSION]
        step = max(step, region.sealed_blocks - before)
        seen.append(region.sealed_blocks)
        # A real conversation's folds are minutes apart; this one's are
        # milliseconds, so SUMMARY_MIN_INTERVAL_S (task 14 F.6's guard against
        # summarising on every seal) is stood down rather than measured here.
        if region.summary_at is not None:
            region.summary_at -= 61.0
        assert region.silent_for() < region.fold_silence_s, "still talking"

    assert region.summaries >= 2, "the backstop fired more than once"
    assert region.backstop_folds == region.summaries, "every one of them on the backstop"
    assert max(seen) <= backstop + step, (
        f"blocks {seen} went more than one seal ({step}) past the backstop {backstop}")
    assert region.dropped == 0, "and nothing was dropped to get there"


@pytest.mark.asyncio
async def test_a_fold_that_waited_for_silence_is_persisted_like_any_other(store, monkeypatch):
    """The persisted summary is untouched by any of this: the row is written
    the same way and adopted the same way, whichever gate let the fold run."""
    brain = _fold_brain(store, monkeypatch, history_max_blocks=2)
    for n in range(1, 4):
        say(store, SESSION, f"r{n}", f"question {n}", f"answer {n}")
        await brain.per_turn_seal(SESSION)
    region = brain.assembler.histories[SESSION]
    assert store.get("state", summary_state_key(SESSION)) is None, "nothing folded yet"

    region.last_turn_at = time.time() - 21.0
    assert (await brain.summarise_history(SESSION))["ok"] is True

    row = store.get("state", summary_state_key(SESSION))
    assert row is not None
    saved = row["json"]
    assert saved["text"] == region.summary
    assert saved["upto_row_id"] == region.summary_upto
    assert saved["covered"] == region.summarised

    # And the restart adopts it, with its own silence timer starting fresh.
    fresh = SessionHistory(SESSION, block=BLOCK_TOKENS, max_blocks=2,
                           layout=LAYOUT_PER_TURN, fold_silence_s=20.0,
                           fold_backstop_blocks=4)
    HistorySource(store).refresh(fresh)
    assert fresh.summary == region.summary
    assert fresh.deferred_silence == 0 and fresh.backstop_folds == 0


# ==========================================================================
# Task 70 Part A.3: the seal that landed inside a realign
# ==========================================================================
#
# The fault, from the brain's own boot log of 2026-09-22 (and
# `docs/tasks/70-tail-and-floor.md`):
#
#     02:31:56,045  prefix alignment: 12728 -> 12800      <- 8 tools on the count
#     02:31:56,207  prefix aligned 12855 -> 14400 (8 tool(s) counted)
#     02:31:56,247  tools: family rest registered ... scheduling a realign
#     02:31:56,575  prefix alignment: 12892 -> 14400      <- the SAME string, 9 tools
#     02:31:56,638  history: session reachy re-sealed (first) ... prefix 14400 -> 16000
#     02:31:56,880  prefix REaligned 13019 -> 16000 (9 tool(s) counted)
#
# 12,892 - 12,728 = 164 is the `rest` tool's rendered spec block. The seal at
# 56,638 subtracted a NINE-tool count (16,000) from an EIGHT-tool one
# (14,400) and recorded a 1,600-token region that is worth 1,436 -- and the
# region keeps the bytes, so it stayed worth 1,436 for ever. The realign that
# followed built a true 16,000-token prefix and re-sealed nothing. On the wire:
# 16,000 + 1,436 + 17 = 17,453 with `cached_tokens` 16,000, 1,453 tokens
# re-prefilled on every request of that family for two days (n=295, avg TTFT
# 1,029.6 ms, against 220-460 ms for every family whose seal is on the grid).
#
# Three tests, and deliberately not three predicates: the fault is in the
# SEQUENCE (align at N tools -> a family lands -> a region is sealed before
# the realign settles), which is what the first one drives.

#: What one tool's rendered spec block costs on the count. The live number,
#: for the `rest` family: 12,892 - 12,728 = 164 tokens.
TOOL_TOKENS = 164


def spec(name: str) -> dict:
    """One rendered tool spec, in `ToolRegistry.specs`' shape."""
    return {"type": "function",
            "function": {"name": name, "description": f"{name} does {name} things.",
                         "parameters": {"type": "object", "properties": {}}}}


def tools_counter(specs=None):
    """`tier_a_counter`'s stand-in: `stub_tokens`, plus a spec block per tool.

    The count is a function of the TOOLS as well as of the text, because that
    is the property the whole fault rests on -- this model's template renders
    the tool definitions INSIDE the system message, so the same string counts
    164 tokens more once one more family is registered.
    """
    extra = len(specs or ()) * TOOL_TOKENS
    return lambda text: stub_tokens(text) + extra


def _rest_tool():
    from brain.tools.registry import Tool

    async def _noop(arguments, context):  # pragma: no cover - never executed here
        return {}

    return Tool(name="rest_nap", description="rest_nap does rest_nap things.",
                parameters={"type": "object", "properties": {}}, executor=_noop,
                family="rest")


def _realigning_brain(store, monkeypatch, *, layout: str = "spend_down", **cfg):
    """A brain aligned at two tools, with a counter that can see a third.

    `_brain_for_warm`'s wiring, with the one thing that file's counter cannot
    express: `prefix_token_counter` renders the registry AS OF NOW, exactly as
    `Brain.prefix_token_counter` does, so an alignment and a seal taken either
    side of a registration are counts of two different prompts.
    """
    from brain.app import Brain, Config
    from brain.tools import ToolRegistry
    from brain.tools.registry import Tool

    async def _noop(arguments, context):  # pragma: no cover - never executed here
        return {}

    brain = Brain(Config(prompts_root=str(PROMPTS), tier_a_url=OFFLINE_TIER_A, session_id=SESSION,
                         history_reseal_min_s=0.0, history_layout=layout, **cfg))
    brain.store = store
    brain.gateway = _WarmGateway()
    brain.assembler = assembler(store, history_layout=layout,
                                on_history_reseed=lambda r: None)
    brain.tools = ToolRegistry()
    for family, name in (("camera", "camera"), ("web", "web_search")):
        brain.tools.register_family(family, [Tool(
            name=name, description=f"{name} does {name} things.",
            parameters={"type": "object", "properties": {}}, executor=_noop,
            family=family)])
    monkeypatch.setattr(
        Brain, "prefix_token_counter",
        lambda self, specs=None: tools_counter(
            self.warm_tool_specs() if specs is None else specs))
    brain._align()          # the boot alignment, two tools on the count
    assert brain.aligned is not None and len(brain.aligned_tool_specs) == 2
    return brain


def _reseed_rows(store) -> list:
    """The `history_reseed` ledger rows, as the reseal test above reads them."""
    return [r for r in store.query("ledger", where={"source": "gateway"})
            if (r["json"] or {}).get("event") == "history_reseed"]


def _sealed_prompt_tokens(brain, session: str) -> int:
    """What the ENGINE counts for that session's next request's system message.

    The brain's own belief is `aligned.tokens_after + sealed_blocks * block`
    (`assembly.build`); this is the other side of that comparison, and the two
    disagreeing by 164 tokens is what the whole task is about.
    """
    prompt = brain.assembler.build(
        "the next thing anybody says", session_id=session).messages[0]["content"]
    return brain.prefix_token_counter()(prompt)


@pytest.mark.asyncio
async def test_a_region_sealed_inside_a_realign_is_not_left_on_the_old_base(
        store, monkeypatch):
    """**The sequence.** Align at two tools -> a family lands -> a region is
    sealed before the realign settles -> the realign settles.

    Each of those steps is already tested on its own (the alignment counts the
    tools, `tests/test_prefix_warm.py`; a family that lands realigns, same
    file; a reseal seals and re-warms, above). Every one of them passed while
    the robot re-prefilled 1,453 tokens a turn for two days, because the fault
    is in their composition: between the registration and the realign's end,
    `self.aligned` holds a size counted with one tool set while every seal's
    counter renders another, and the seal subtracts one from the other.

    The assertion is the engine's arithmetic, not the brain's: the system
    message the next turn sends, counted with the tools that turn sends.
    """
    import contextlib

    brain = _realigning_brain(store, monkeypatch)
    say(store, SESSION, "r1", "what did I just ask you", "you asked about the light")
    brain.assembler.build("x", session_id=SESSION)
    #: BRIEF 670: the RAW count, before any elastic cut (436): a prompt line
    #: can move which of the two alignments the elastic span absorbs.
    text_at_boot = brain.aligned.text
    raw_at_boot = brain.aligned.tokens_before + brain.aligned.elastic_trimmed

    # 2. The family lands -- `rest` at boot, or an integration's first
    #    successful probe. The registry renders three tools from here; the
    #    prefix the brain is serving was counted with two, and stays that way
    #    until the realign this schedules has run. The throttle is what makes
    #    that window minutes rather than milliseconds.
    brain._realign_after = time.monotonic() + 300.0
    brain.tools.subscribe(brain._on_tools_changed)
    brain.tools.register_family("rest", [_rest_tool()])
    assert brain._realign_task is not None and not brain._realign_task.done()

    # 3. And the seal lands INSIDE that window, which at boot is what the
    #    startup warm's own seal does.
    sealed = await brain.reseal_history(SESSION, throttle=False)
    assert not brain._realign_task.done(), "the realign is still parked in its throttle"
    # BRIEF 404 (the boot race of 2026-11-08 05:32:48Z): with the realign owed
    # the reseal is not attempted at all -- it would be refused as stale, a
    # WARNING and a swallow row for work the realign does itself in step 4.
    # Part (3)'s refusal is still the guard below it, driven directly by
    # `test_a_seal_against_a_base_counted_with_another_tool_set_refuses`.
    assert sealed["ok"] is False and "error" not in sealed, sealed
    assert sealed["deferred_to_realign"] is True

    # 4. The realign settles.
    brain._realign_task.cancel()
    with contextlib.suppress(asyncio.CancelledError):
        await brain._realign_task
    brain._realign_after = 0.0
    realign = await brain.realign_and_rewarm()
    assert realign["ok"] is True and realign["tools"] == 3
    # The prefix moved: the same boundary now holds 164 tokens of `rest`'s
    # spec block, so the filler that reaches it is different text. (Whether
    # the TOTAL moves depends on where the old count sat in its block -- on
    # the robot it went 14,400 -> 16,000; here it does not have to, and the
    # region below is invalidated either way, which is the point.)
    assert brain.aligned.text != text_at_boot, "the prefix moved"
    assert brain.aligned.tokens_before + brain.aligned.elastic_trimmed \
        == raw_at_boot + TOOL_TOKENS, (
        "by one rendered spec block: 12,892 - 12,728 = 164 on the robot")

    # The region is sealed, onto the prefix that exists, and the two sides
    # agree: no boot log line of this shape can be produced from here.
    region = brain.assembler.histories[SESSION]
    counted = _sealed_prompt_tokens(brain, SESSION)
    assert region.sealed_blocks >= 1, "and it IS sealed"
    assert counted % BLOCK_TOKENS == 0, (
        f"the engine counts {counted}, which is {counted % BLOCK_TOKENS} tokens "
        f"past a {BLOCK_TOKENS} boundary: everything after it is re-prefilled "
        f"on every request")
    assert counted == brain.aligned.tokens_after + region.sealed_tokens, (
        "the brain's belief about its own prompt is the engine's count of it")


def test_a_seal_against_a_base_counted_with_another_tool_set_refuses(store):
    """Part (3)'s comparison, driven once against the input that must fail it.

    CLAUDE.md: "a check is seen to fail before it is trusted". The input is
    the one line of the boot log: an alignment recorded with eight tools on
    the count, and a seal whose counter renders nine.
    """
    from brain.context import StaleAlignmentError

    two, three = [spec("camera"), spec("web_search")], [
        spec("camera"), spec("rest_nap"), spec("web_search")]
    asm = assembler(store)
    asm.align(tools_counter(two))
    say(store, SESSION, "r1", "what did I just ask you", "you asked about the light")
    asm.build("x", session_id=SESSION)
    region = asm.histories[SESSION]

    with pytest.raises(StaleAlignmentError) as raised:
        asm.seal_history(SESSION, tools_counter(three))
    assert "another tool set" in str(raised.value)
    assert str(asm.aligned.tokens_after) in str(raised.value)
    # Refused whole: a half-sealed region would be the same fault with a
    # smaller number in it.
    assert region.sealed_blocks == 0 and region.sealed_tokens == 0
    assert region.needs_reseal, "and the region still asks to be sealed"

    # ... and the same seal against the base it was actually counted with goes
    # through. The check refuses a stale base, not every base.
    reseed = asm.seal_history(SESSION, tools_counter(two))
    assert reseed is not None and region.sealed_blocks == 1
    assert tools_counter(two)(
        asm.build("x", session_id=SESSION).messages[0]["content"]) % BLOCK_TOKENS == 0


@pytest.mark.asyncio
async def test_a_realign_reseals_every_region_onto_the_new_prefix(store, monkeypatch):
    """Part (2), the durable half: any realign invalidates every region sealed
    onto the old prefix, and until this task nothing said so.

    Two sessions, both sealed correctly against the boot prefix -- so this is
    not the race above, it is the ordinary case of a prefix that moved under
    seals that were right when they were taken.
    """
    brain = _realigning_brain(store, monkeypatch)
    say(store, SESSION, "r1", "is the kitchen light on", "the kitchen light is off")
    say(store, PROBE, "p1", "what did I just ask you", "you asked about the light")
    for session in (SESSION, PROBE):
        brain.assembler.build("x", session_id=session)
        result = await brain.reseal_history(session, throttle=False)
        assert result["ok"] is True, "sealed against the prefix as it stood"
        assert _sealed_prompt_tokens(brain, session) % BLOCK_TOKENS == 0

    before = {s: r.reseeds for s, r in brain.assembler.histories.items()}
    base_before = brain.aligned.text
    raw_before = brain.aligned.tokens_before + brain.aligned.elastic_trimmed
    rows_before = len(_reseed_rows(store))

    # The family lands and the realign runs. (Driven directly rather than
    # through the subscription, so the seal above is provably not inside it.)
    brain.tools.register_family("rest", [_rest_tool()])
    realign = await brain.realign_and_rewarm()

    assert realign["ok"] is True
    assert brain.aligned.text != base_before, "the prefix moved"
    assert brain.aligned.tokens_before + brain.aligned.elastic_trimmed \
        == raw_before + TOOL_TOKENS, (
        "by one rendered spec block, which is what moved it on the robot")
    resealed = {r["session_id"]: r for r in realign["resealed"]}
    assert set(resealed) == {SESSION, PROBE}, "every region, not the robot's alone"
    for session in (SESSION, PROBE):
        region = brain.assembler.histories[session]
        counted = _sealed_prompt_tokens(brain, session)
        assert region.reseeds == before[session] + 1, "re-sealed exactly once"
        assert counted % BLOCK_TOKENS == 0, (
            f"session {session} counts {counted} against the new prefix")
        assert counted == brain.aligned.tokens_after + region.sealed_tokens
        # The seal is measured from the base it now sits on, and says so.
        assert resealed[session]["prefix_tokens_after"] == counted

    assert len(_reseed_rows(store)) == rows_before + 2, "one ledger row per re-seal"


@pytest.mark.asyncio
async def test_the_realign_reseals_the_per_turn_layout_the_robot_runs(store, monkeypatch):
    """The same, on the layout the robot is actually on.

    The tests above pin `spend_down`, as everything else in this file's early
    sections does. `per_turn` (task 14 Part E.2, the default since) is the one
    that keeps the region's rendered BYTES in `_sealed_text` instead of
    re-rendering them each seal -- which is the half of task 70's fault that
    makes it permanent -- and it carries block bookkeeping (`sealed_entries`,
    `_seal_marks`) that the invalidation has to leave consistent or the fold
    has nowhere to cut. A fix exercised only on the other layout is a fix
    untested on the robot.
    """
    brain = _realigning_brain(store, monkeypatch, layout=LAYOUT_PER_TURN)
    for n in (1, 2):
        say(store, SESSION, f"pt{n}", f"question {n}", f"answer {n}")
    brain.assembler.build("x", session_id=SESSION)
    assert (await brain.reseal_history(SESSION, throttle=False))["ok"] is True
    region = brain.assembler.histories[SESSION]
    assert region._sealed_text and region.sealed_entries == len(region.entries)
    reseeds_before = region.reseeds

    brain.tools.register_family("rest", [_rest_tool()])
    realign = await brain.realign_and_rewarm()

    assert realign["ok"] is True
    assert [r["session_id"] for r in realign["resealed"]] == [SESSION]
    assert region.reseeds == reseeds_before + 1, "re-sealed, not left as it was"
    counted = _sealed_prompt_tokens(brain, SESSION)
    assert counted % BLOCK_TOKENS == 0
    assert counted == brain.aligned.tokens_after + region.sealed_tokens
    # And the per-turn bookkeeping is a description of the region as it is
    # now, not a memory of the one sealed onto the old prefix.
    assert region.sealed_entries == len(region.entries)
    assert region._seal_marks == [len(region.entries)]
    assert region._sealed_text in brain.assembler.build(
        "x", session_id=SESSION).messages[0]["content"]
