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

import pathlib

import pytest
from brain.context import (
    BLOCK_TOKENS,
    HISTORY_HEADER,
    SILENT_MARKER,
    ContextAssembler,
    HistorySource,
    PrefixAligner,
    SessionHistory,
)
from brain.store import Store

REPO = pathlib.Path(__file__).resolve().parents[2]
PROMPTS = REPO / "prompts"
SESSION = "reachy"


def stub_tokens(text: str) -> int:
    """`tests/rules/test_context.py`'s stub, verbatim: words / 0.75."""
    return int(round(len(text.split()) / 0.75))


def assembler(store=None, **kw) -> ContextAssembler:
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
    assert f"reachy: {SILENT_MARKER}" in system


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
    reply = next(ln for ln in body.splitlines() if ln.startswith("reachy: "))
    assert len(reply) == len("reachy: ") + 40 and reply.endswith("…")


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
    grew_at = first.index("reachy: one answer") + len("reachy: one answer")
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


def test_the_ceiling_is_a_knob_and_the_default_is_four_blocks():
    # Four since task 14 Part E measured first-token time against the ceiling
    # (`docs/results/14-mind-slice-1.md` Part E, 2026-09-06); eight until then.
    from brain.app import Config
    from brain.context.history import DEFAULT_MAX_BLOCKS

    assert DEFAULT_MAX_BLOCKS == 4
    assert Config.from_env({}).history_max_blocks == DEFAULT_MAX_BLOCKS
    assert Config.from_env({"BRAIN_HISTORY_MAX_BLOCKS": "3"}).history_max_blocks == 3
    assert Config.from_env({"BRAIN_HISTORY": "0"}).history is False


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
    region = SessionHistory("s", block=BLOCK_TOKENS, max_blocks=2)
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

    brain = Brain(Config(prompts_root=str(PROMPTS), session_id=SESSION,
                         history_reseal_min_s=0.0))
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

    brain = Brain(Config(prompts_root=str(PROMPTS), session_id=SESSION))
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

    brain = Brain(Config(prompts_root=str(PROMPTS), history=False))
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

    brain = Brain(Config(prompts_root=str(PROMPTS), session_id=SESSION,
                         history_reseal_min_s=0.0, **cfg))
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
    assert len(brain.gateway.requests) == 1, "one warm, not warm-reseal-warm"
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
    assert len(brain.gateway.requests) == 2, "the second warm D-E3 is about"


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
    assert len(brain.gateway.requests) == 1
