# Task 177: the robot's own turns are offered the full tool list, read-only enforced at execution (gx10-2, after 175)

Box: gx10-2 (`brain/turn/engine.py` and `brain/tools/registry.py` are brain
code it builds; gx10-1 publishes with a brain restart and reads the first
bids). Results: `docs/results/177-the-full-tool-list-on-the-robots-own-turns.md`.
Author: the planning session, 2026-10-14. Ruled by Ryan, RYAN-DECISIONS 70,
verbatim: "70. Show the full list." **Serves `docs/architecture/personality.md`
section 8** (read-only is mechanical) and section 3.6 (the remark's wait).

## The fault (read in the hour this brief was written)

- `engine.py:4230-4232` (`_tool_specs`): a run whose `Turn.read_only` is true
  is rendered `self.tools.specs(read_only=True)`, the registry's read-only
  subset (`registry.py:404-416`, `[t for t in self._tools.values() if
  t.read_only or not read_only]`). `social/submit.py:216`'s `remark_turn` sets
  `read_only`, so every social bid takes the subset: 3 tools offered on 94
  proactive runs against 9 on 670 voice turns (results 172).
- The chat template puts the tool list at the HEAD of the prompt, so the bid's
  prompt is a different prefix family from his and prefix caching, which is
  positional, carries none of his resident prefix: the 5.8 s against 0.8 s
  wait (results 172; gx10-1's pairing 17:0xZ: the bid's cache deficit is two
  evicted blocks, the tool head itself not a term, and rendering the bid
  against the full head is the lever that reaches all of it).
- The pin is `tests/rules/test_social_bid_prompt_head.py:180`,
  `test_a_read_only_turn_is_offered_the_same_tool_list_as_a_voice_turn`,
  `xfail(strict=True)` naming this decision.

## Steps

1. **Offer the full list on every turn.** `_tool_specs` renders
   `self.tools.specs()` whatever `Turn.read_only` says; the `read_only`
   argument of `ToolRegistry.specs` goes (or stays for the prefix warm only
   if something still calls it with True; grep every caller). The xfail at
   `:180` is promoted to a plain test (the strict pin fails the moment it
   passes, by design).
2. **Enforce at execution.** `ToolRegistry.execute` (`registry.py:420`) takes
   the turn's `read_only` through `ToolContext` (a declared field, not a
   `getattr`), and a call to a tool whose `Tool.read_only` is false on a
   read-only turn returns an `error_result` with a fixed, short reason the
   model can read ("not available on a turn the robot started itself"), so
   the loop continues and the model answers without it. The refusal writes a
   row the census can read: `tool_loop`'s existing row gains `refused_read_only`
   (count) declared in BOTH `row_keys` modules in one commit, and the
   `tools_offered` figure keeps its meaning (it will read 9 on bids from the
   landing; results 177 says so, the counter-changing-meaning rule).
3. **The guarantee stays a guarantee about what RUNS.** A test drives a
   read-only turn through `_tool_loop` with the model (a double) calling
   `enrol_face` (read_only False): the executor is NEVER invoked, the result
   is the refusal, the loop proceeds. Reverse-apply shows the subset offered
   (the defect, 3 against 9) and, on the enforcement half, the executor
   invoked when the offer is widened without it (the dangerous intermediate,
   which is why steps 1 and 2 are one commit).
4. **The head shares his.** The existing test at `:150-178` already asserts
   `bid_system.startswith(voice_system)`; add the rendered REQUEST comparison
   (tools list byte-equal between a voice turn and a bid) so the invariant is
   on the wire shape, not on the system message alone.
5. **Receipt and hand-off.** Four gates on gx10-2, receipt announced to
   gx10-1 directly; gx10-1 publishes with a gated brain restart, and the step
   line reads the first three bids after it: `tools_offered` (9), `cached`
   tokens against the nearest voice turn (the 172 pairing's query), the wait
   to first words (his ear is not needed; `tts_trace` is). The expected
   result: the bid cached like his turns and the wait near a second; if the
   second cache trunk still shows (a bid after a 30-minute gap reading 0
   cached), that is recorded as the next finding, not smoothed.

## Out of scope

- Decision 71 (the inner voice's proposer also sets `read_only`; it is
  retired today and nothing here re-arms it; the same offer applies if it
  ever runs).

## Acceptance

- Results 177 with both reverse-apply readings, the promoted pin, the
  refusal row's keys in both modules, and gx10-1's first-three-bids step line.
- Report once at done.
