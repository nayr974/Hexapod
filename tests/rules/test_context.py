"""Task 08 Part D: the context assembly rules.

`docs/rules/brain-core.md` section 8 (assembly order) and REWRITE-PLAN 6.1
(stable prefix on a 1,600-token block boundary, volatile tail at or under
500 tokens). The tokenizer is injected everywhere, so the rules are asserted
against a deterministic word-budget stub; the one test that talks to Tier A
is marked `live` and skips when the tier is down.
"""

from __future__ import annotations

import datetime
import pathlib
import random
import urllib.error
import urllib.request

import pytest
from brain.context import (
    BLOCK_TOKENS,
    SYSTEM_CONTEXT_DELIM,
    SYSTEM_CONTEXT_HEADER,
    TAIL_BUDGET_TOKENS,
    ContextAssembler,
    PrefixAligner,
    TailBlock,
    TurnUsage,
    align_filler,
    apply_system_context,
    fit_tail,
    load_bootstrap,
    render_now,
    tier_a_counter,
)

REPO = pathlib.Path(__file__).resolve().parents[2]
PROMPTS = REPO / "prompts"
TIER_A_BASE = "http://127.0.0.1:8000"
TIER_A_MODEL = "tier-a"


# -- the stub tokenizer ----------------------------------------------------
def stub_tokens(text: str) -> int:
    """bench/03/loadgen.py's convention: words = tokens * 0.75. Deterministic,
    monotone in words, and it can hit every multiple of 4 -- so 1,600 is
    reachable."""
    return int(round(len(text.split()) / 0.75))


def stub_usage(prefix_tokens: int, tail_tokens: int) -> dict[str, object]:
    """A gateway `usage` block from a server whose prefix cache holds whole
    1,600-token blocks: everything below the last block boundary is cached."""
    prompt = prefix_tokens + tail_tokens
    return {"prompt_tokens": prompt, "completion_tokens": 20,
            "prompt_tokens_details": {"cached_tokens": (prompt // BLOCK_TOKENS) * BLOCK_TOKENS}}


def assembler(**kw) -> ContextAssembler:
    return ContextAssembler(PROMPTS, count_tokens=stub_tokens, **kw)


# -- order -----------------------------------------------------------------
def test_bootstrap_files_load_in_the_rrrobot_order(tmp_path):
    for name in ("USER", "AGENTS", "TOOLS", "MEMORY"):
        (tmp_path / f"{name}.md").write_text(f"body of {name}\n")
    (tmp_path / "SOUL.md").write_text("   \n")          # empty: skipped
    (tmp_path / "NOTES.md").write_text("not a bootstrap file\n")
    assert [f.name for f in load_bootstrap(tmp_path)] == \
        ["AGENTS", "TOOLS", "USER", "MEMORY"]
    assert [f.name for f in load_bootstrap(tmp_path, "subagent")] == ["AGENTS", "TOOLS"]


def test_repo_prompts_are_the_five_files_in_order():
    assert [f.name for f in load_bootstrap(PROMPTS)] == \
        ["AGENTS", "SOUL", "TOOLS", "IDENTITY", "USER"]


def test_assembly_order_slots_and_user_last():
    ctx = assembler().build("what time is it", now=1_788_600_000.0)
    system, user = ctx.messages
    assert system["role"] == "system" and user["role"] == "user"

    # static bootstrap files, in order, in the stable prefix
    positions = [system["content"].index(f"## {n}.md")
                 for n in ("AGENTS", "SOUL", "TOOLS", "IDENTITY", "USER")]
    assert positions == sorted(positions)

    # the empty slots are present, in order, and the user message is last
    assert ctx.slot_names == ("prelude", "now", "recall", "user", "system_context")
    by_name = {s.name: s for s in ctx.slots}
    assert by_name["prelude"].text == "" and by_name["recall"].text == ""
    assert by_name["now"].text.startswith("## Now")
    assert user["content"].startswith("## Now")
    assert user["content"].endswith("what time is it")


def test_now_block_format():
    stamp = render_now(datetime.datetime(2026, 9, 6, 15, 4,
                                         tzinfo=datetime.UTC).timestamp(),
                       tz="America/Vancouver")
    head, line = stamp.split("\n")
    assert head == "## Now"
    assert line.startswith("Sunday, September 6, 2026 · 8:04 AM")   # minute granularity, tz label
    assert line.split()[-1]


# -- the two budgets -------------------------------------------------------
def test_prefix_is_block_aligned_and_tail_fits_over_100_random_now_blocks():
    asm = assembler()
    aligned = asm.align()
    assert aligned.tokens_after % BLOCK_TOKENS == 0
    assert aligned.tokens_after >= aligned.tokens_before
    assert stub_tokens(asm.prefix) == aligned.tokens_after

    rng = random.Random(0x08D)          # seeded: the 100 blocks are the same every run
    for _ in range(100):
        # a year of clock stamps, and user text from a word to well over budget
        now = 1_767_225_600.0 + rng.random() * 365 * 86_400
        words = rng.choice([1, 5, 40, 120, 400, 900])
        text = " ".join(rng.choice(("hey", "reachy", "what", "about", "the", "kitchen",
                                    "light", "tomorrow", "please", "again"))
                        for _ in range(words))
        ctx = asm.build(text, now=now)
        assert ctx.prefix_tokens % BLOCK_TOKENS == 0
        assert ctx.tail_tokens <= TAIL_BUDGET_TOKENS
        assert stub_tokens(ctx.messages[0]["content"]) % BLOCK_TOKENS == 0
        assert stub_tokens(ctx.messages[1]["content"]) <= TAIL_BUDGET_TOKENS
        # the `Now` block survives every truncation: it anchors the tail
        assert ctx.messages[1]["content"].startswith("## Now")


def test_tail_truncates_the_oldest_content_first():
    long = " ".join(["word"] * 600)
    kept, tokens, truncated = fit_tail(
        [TailBlock("prelude", long), TailBlock("now", "## Now\nSunday", protected=True),
         TailBlock("recall", long), TailBlock("user", "hello there", protected=True)],
        budget=TAIL_BUDGET_TOKENS, count_tokens=stub_tokens)
    by_name = {b.name: b for b in kept}
    assert tokens <= TAIL_BUDGET_TOKENS
    assert by_name["prelude"].text == ""            # oldest, dropped first
    assert truncated[0] == "prelude"
    assert by_name["user"].text == "hello there"    # the user's own words are intact
    assert by_name["recall"].text.endswith("\u2026")   # next oldest, trimmed to fit
    assert by_name["now"].text == "## Now\nSunday"      # the clock is the last thing to go


# -- the per-turn directive (task 10 Part A.1) -----------------------------
#: The Pi's own wording, `audio_coordinator.py:_render_directive` in
#: ~/Repos/RRRobot: the reconciliation directive it attaches on a barge-in,
#: which is the `system_context` that cost task 09 two live turns (Part D.5).
BARGE_IN_DIRECTIVE = (
    "[The user spoke again while you were replying, so your reply was cut off. "
    "They heard only: \u00abTesting one.\u00bb \u2014 the rest was not heard. "
    "Earlier in this exchange they said: \u00abwhat did we decide about the kitchen "
    "light\u00bb. Respond to their latest message, using the earlier ones as context.]"
)
NOW = 1_788_600_000.0


def test_system_context_is_one_system_message_ending_in_the_delimited_section():
    """Task 10 Part A.1, from task 09 finding 10: Qwen3's chat template
    refuses a `system` message that is not first, so the directive joins the
    leading one -- after the aligned prefix, so no cached block moves."""
    asm = assembler()
    asm.align()
    plain = asm.build("hello", now=NOW)
    ctx = asm.build("hello", now=NOW, system_context=BARGE_IN_DIRECTIVE)

    assert [m["role"] for m in ctx.messages] == ["system", "user"]
    system, user = ctx.messages
    assert system["content"].endswith(SYSTEM_CONTEXT_DELIM + BARGE_IN_DIRECTIVE)
    assert system["content"].count(SYSTEM_CONTEXT_HEADER) == 1

    # the cached prefix is byte-identical: the section is appended after it
    assert system["content"].startswith(asm.prefix)
    assert system["content"][:len(asm.prefix)] == plain.messages[0]["content"]

    # the user message is untouched and never carries the directive
    assert user["content"] == plain.messages[1]["content"]
    assert BARGE_IN_DIRECTIVE not in user["content"]

    # charged to the tail budget, not to the prefix
    assert ctx.prefix_tokens == plain.prefix_tokens
    assert ctx.tail_tokens == plain.tail_tokens + stub_tokens(BARGE_IN_DIRECTIVE)
    assert ctx.tail_tokens <= TAIL_BUDGET_TOKENS
    assert not ctx.truncated


def test_an_empty_system_context_changes_nothing():
    asm = assembler()
    asm.align()
    plain = asm.build("hello", now=NOW)
    for empty in ("", "   \n ", None):
        ctx = asm.build("hello", now=NOW, system_context=empty or "")
        assert ctx.messages == plain.messages
        assert ctx.tail_tokens == plain.tail_tokens
        assert SYSTEM_CONTEXT_HEADER not in ctx.messages[0]["content"]


def test_an_oversized_system_context_is_cut_to_the_tail_budget():
    """It is a tail slot, so it obeys the 500-token budget like the rest --
    and it is the first protected slot to give ground: the user's own words
    outrank a directive about them, and the clock goes last of all."""
    asm = assembler()
    asm.align()
    ctx = asm.build("hello", now=NOW, system_context="[" + " ".join(["directive"] * 900) + "]")
    assert ctx.tail_tokens <= TAIL_BUDGET_TOKENS
    assert ctx.truncated == ["system_context"] or "system_context" in ctx.truncated
    by_name = {s.name: s for s in ctx.slots}
    assert by_name["user"].text == "hello"                  # the turn survives
    assert by_name["now"].text.startswith("## Now")         # so does the clock
    assert by_name["system_context"].text.endswith("\u2026")
    system = ctx.messages[0]["content"]
    assert system.startswith(asm.prefix)
    assert stub_tokens(system) - stub_tokens(asm.prefix) <= TAIL_BUDGET_TOKENS


def test_apply_system_context_never_adds_a_second_system_turn():
    """The assembler-less path (`RunEngine._request_for` with no assembler):
    there is no system message to merge into, so one is made -- still first,
    still the only one."""
    merged = apply_system_context([{"role": "user", "content": "hello"}], "[Body: standing]")
    assert [m["role"] for m in merged] == ["system", "user"]
    assert merged[0]["content"] == SYSTEM_CONTEXT_HEADER + "\n[Body: standing]"
    assert merged[1] == {"role": "user", "content": "hello"}

    messages = [{"role": "system", "content": "prefix"}, {"role": "user", "content": "hi"}]
    merged = apply_system_context(messages, "  [Body: standing]  ")
    assert [m["role"] for m in merged] == ["system", "user"]
    assert merged[0]["content"] == "prefix" + SYSTEM_CONTEXT_DELIM + "[Body: standing]"
    assert messages[0]["content"] == "prefix", "the caller's messages are not mutated"
    assert apply_system_context(messages, "") is messages


def _filler_words(n: int) -> list[str]:
    return align_filler(n).split("\n")[-2].split()


def test_align_filler_is_deterministic_and_grows_by_prefix():
    assert align_filler(0) == ""
    assert align_filler(12) == align_filler(12)          # same text every process
    assert len(_filler_words(300)) == 300                # one word per requested token
    assert _filler_words(41)[:40] == _filler_words(40)   # w is a prefix of w + 1


def test_aligner_reports_a_no_op_when_the_prefix_is_already_aligned():
    text = " ".join(["word"] * 1200)                 # 1200 / 0.75 == 1600 tokens
    aligned = PrefixAligner(stub_tokens).align(text)
    assert (aligned.tokens_before, aligned.tokens_after) == (1600, 1600)
    assert aligned.filler_words == 0 and aligned.text == text


# -- usage -> the store ----------------------------------------------------
def test_turn_usage_from_a_stubbed_gateway_reports_the_uncached_count():
    asm = assembler()
    aligned = asm.align()
    ctx = asm.build("tell me about the weather", now=1_788_600_000.0)
    usage = TurnUsage.from_usage(stub_usage(aligned.tokens_after, ctx.tail_tokens))
    assert usage.cached_tokens % BLOCK_TOKENS == 0
    assert usage.cached_tokens >= aligned.tokens_after      # the whole prefix caches
    assert usage.uncached_tokens == usage.prompt_tokens - usage.cached_tokens
    assert usage.uncached_tokens < BLOCK_TOKENS
    assert TurnUsage.from_usage(None).uncached_tokens is None
    assert TurnUsage.from_usage({"prompt_tokens": 10, "cached_tokens": 4}).uncached_tokens == 6


# -- the live alignment ----------------------------------------------------
def _tier_a_up() -> bool:
    try:
        with urllib.request.urlopen(TIER_A_BASE + "/health", timeout=3) as r:
            return r.status == 200
    except (urllib.error.URLError, OSError):
        return False


@pytest.mark.live
def test_live_prefix_alignment_against_tier_a_tokenize(live_out_dir):
    """The real aligner, the real tokenizer, the real `prompts/`. Records the
    before/after counts to `context-align.txt` in this run's own directory
    under bench/08/live/ (task 08 Part D). One file per run; the historical
    bench/08/context-align.txt is frozen and is not touched."""
    if not _tier_a_up():
        pytest.skip(f"Tier A is not answering at {TIER_A_BASE}/health")
    asm = ContextAssembler(PROMPTS, count_tokens=tier_a_counter(TIER_A_BASE, TIER_A_MODEL))
    aligned = asm.align()
    assert aligned.tokens_after % BLOCK_TOKENS == 0
    assert 0 <= aligned.padding_tokens < BLOCK_TOKENS

    ctx = asm.build("what did we decide about the kitchen light",
                    now=datetime.datetime.now().timestamp())
    live_out_dir.mkdir(parents=True, exist_ok=True)
    out = live_out_dir / "context-align.txt"
    stamp = datetime.datetime.now(datetime.UTC).isoformat(timespec="seconds")
    out.write_text("\n".join([
        "Task 08 Part D: the stable prefix, aligned by Tier A's own tokenizer.",
        "Written by tests/rules/test_context.py::"
        "test_live_prefix_alignment_against_tier_a_tokenize",
        f"at {stamp} on gx10-1.",
        "",
        f"tier A            {TIER_A_BASE}/tokenize, model {TIER_A_MODEL}",
        "count form        messages, add_generation_prompt=false, add_special_tokens=false,",
        "                  chat_template_kwargs={enable_thinking: false}",
        "                  (bench/03/loadgen.py:align_prefix, same form)",
        f"prompts/          {', '.join(f.name + '.md' for f in asm.files)}",
        f"block             {BLOCK_TOKENS} tokens",
        "",
        f"prefix tokens before   {aligned.tokens_before}",
        f"prefix tokens after    {aligned.tokens_after}  (= {aligned.tokens_after // BLOCK_TOKENS}"
        f" x {BLOCK_TOKENS})",
        f"padding added          {aligned.padding_tokens} tokens, "
        f"{aligned.filler_words} filler words",
        f"/tokenize calls        {aligned.calls}",
        f"example tail           {ctx.tail_tokens} tokens (Now + a 7-word user turn), budget 500",
        "",
        "task 03 r4/r5/r6 (docs/results/03-layout-and-prefix-levers.md, Part B):",
        "  13,630 -> 14,400 tokens, 736 filler words, 4 /tokenize calls, messages form.",
        f"This prefix lands on the same 14,400-token boundary from {aligned.tokens_before:,},",
        f"i.e. {abs(13630 - aligned.tokens_before):,} tokens "
        f"{'below' if aligned.tokens_before < 13630 else 'above'} task 03's synthetic prefix:",
        "the real prompts/ bootstrap files are a different text, so only the boundary is shared.",
        "",
    ]) + "\n")
