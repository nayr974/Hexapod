# Task 172: where the robot's own bid parts company with his prefix (gx10-2)

Box: gx10-2 (the assembler, the social submit and L4 are brain code it
builds); gx10-1 runs the one live read at the end. Results:
`docs/results/172-the-social-bid-cold-prefix.md`. The follow-up invariant 17
named (`docs/rules/turn-latency-invariants.md:905-912`): "why the prompts
diverge at ~13.1k tokens is NOT established". Author: the planning session.

## Why

Measured by gx10-1 for 169 (results 169 section 1): Ryan's voice turns run
97.4 percent cached at 812 ms; the robot's own bids (`proactive`, 89 since
2026-10-05) run 66.3 percent cached at 5,751 ms, 6,529 uncached tokens of
19,657 on a prompt 3,600 tokens smaller than his, and 17 of 89 land in
10.12 to 14.85 s, the wait Ryan hears. 13,127 cached is about the static
prefix (bootstrap, prelude, filler: 13,412 at task 104's base), so the two
prompts part company where the SESSION HISTORY begins, and roughly two
3,184-token blocks are recomputed on every bid. The social turn carries
L4's deliberation frame as `system_context` (`submit.py:255-261`), which
`apply_system_context` (`assembly.py:199-215`) appends to the FIRST system
message as a final section; the assembler's own header (`assembly.py:5-14`)
places the history INSIDE the system message above that section, so the
section alone should not uncache the history. Something else does, and the
candidates are: the social request built without the session's sealed
history (a different seal or none); the history re-sealed or re-aligned for
the social turn; the frame inserted before the history on this path; or the
bid landing in a different `session_id` with its own cold prefix. Nothing
here is asserted until the two prompts are diffed.

## Steps

1. **Reproduce both prompts offline through the real assembler** against one
   fixture session (a sealed history of about 6,000 tokens built by the
   writer): his voice turn and a `proactive` bid built by `remark_turn` with
   a deliberation frame, through `RunEngine._request_for` or the production
   caller that builds the request. Tokenise both with the engine's tokenizer
   (the Qwen tokenizer the align tests already use) and report the index of
   the FIRST differing token and the text around it, kinds only if his words
   would appear (the fixture is synthetic, so the text can be shown whole).
2. **Name the mechanism from the diff**, one of the candidates above or a
   fifth, with the line that produces it. If the divergence is the frame's
   position or a path that skips the sealed history, the fix is to send the
   bid with the same sealed prefix his turns carry and the frame AFTER it
   (where `apply_system_context` already puts a per-turn directive); if it
   is a separate session, the fix is a design question (does the bid belong
   in his session's history? today the `social` row DOES land in `turns`
   with his session, by 163) and comes back here before building.
3. **The fix, if it is a position or a path**: the smallest change that
   makes the first differing token sit at or after the sealed history's end,
   asserted by a test that tokenises both prompts and requires the common
   prefix to cover the whole sealed region; red on the pre-fix tree.
4. **The live read is gx10-1's at the publish**: `prompt_tokens` against
   `cached_tokens` on the first ten `proactive` runs after the restart, by
   the 169 queries, against 66.3 percent and 5,751 ms before; the figure
   into `turn-latency-invariants.md` beside invariant 17 in the same push,
   closing its open sentence or restating it narrower.

## Acceptance

- The first-differing-token index and its cause named in results 172 with
  the two prompts' token counts; the test red pre-fix; one receipt announced
  to gx10-1; the live before/after in the invariants file.
- Report once at done.
