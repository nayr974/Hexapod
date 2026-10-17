# Task 214: the reflection is handed the conversation it reflects on (gx10-2 builds; gx10-1 publishes and reads)

Box: gx10-2 for the code (`brain/src/brain/mind_loop/inner_life.py`, its
`deliver` helpers, tests). gx10-1 for the publish and the first read after it.
Results: `docs/results/214-the-reflection-is-handed-the-conversation-it-reflects-on.md`.
Author: the planning session, 2026-10-17. **Serves `docs/architecture/personality.md`
section 4.1** (mulling after a conversation ends is thinking about WHAT WAS
SAID; a pass that cannot see the conversation is not that). Ryan, 2026-10-17 01:27Z,
verbatim: "Another example of a timestamp or prompt issue missing conversation context. The robot was asked to reflect on a conversation that just ended, but was again convinced that there was no conversation". He pasted the pass's own thinking: it noticed its frame says it
cannot speak or move while its history carries emotion tags, found the recalled
events' stamps at odds with the clock, and concluded that the last real
conversation was that morning and everything since was system prompts and
briefings. (The robot's text is not quoted here; those are its claims.) The
conversation it was asked about had ended minutes earlier.

## What is known before the brief is sent (read 2026-10-17 01:27Z in the tree at origin/main)

- The ended-trigger pass is ONE turn whose text is the directive alone
  (`inner_life.py:409-414`: "The conversation just ended. Think about what was
  said, and whether any of it is worth returning to later.") on the session
  `proposer_session`, which is `reachy-iv` (`inner_life.py:1066`,
  `deliver.py:155`, `loop.py:276`), with `system_context=FRAME` and every tool
  read-only. The history region is PER SESSION (`assembly.py:885-887`), so the
  pass's history is the inner life's own previous passes and their replies.
  **What was said is on `reachy`, and nothing in the pass's turn carries it.**
  The model is told a conversation just ended and shown a history in which it
  talked only to system prompts, which is exactly what it concluded.
- The one path by which Ryan's conversation can reach the pass is recall over
  the corpus, whose line stamps render in UTC with no zone beside a local Now
  line (211's defect, unfixed on the live robot at the time of his report), so a
  conversation twenty minutes old reads as a different time of day; and the
  FRAME says "nobody will hear this ... you cannot speak and you cannot move"
  while the shared prompt head (decision 70: the pass carries his prefix) and
  the pass's own past replies carry the speaking persona's tag grammar, which
  is the contradiction the pass noticed.
- The old proposer had a grounding block of the session's last turns
  (`deliver.py:166,678,711`, `GROUNDING_TURNS = 12`, built from `turns` by
  `session_id`); nothing of that shape is built for the ended-trigger pass.
- 4.1's text says the pass "runs on its own hidden" session by design (the
  idea's route is the agenda, never speech), and that design is not in
  question here: the pass stays on `reachy-iv`; what changes is what it is shown.

LANDED de04d741 at 2026-10-17T06:52:15Z (gx10-2; results 214; LIGHT receipt green on
the second run, the first red on two of 213's own pins); NOT PUBLISHED until
gx10-1's next gated restart, whose step line reads the first ended-trigger pass by
effects kind.

## Steps

1. **Census, gx10-2 in the tree, gx10-1 on the store.** In the tree: every block
   the ended-trigger pass's prompt is assembled from (the Now line, the room,
   the self block, recall, the `reachy-iv` history, the FRAME, the directive),
   and for each whether anything of the `reachy` conversation can reach it and
   in which zone it is stamped. On the store (counts only, never text): the
   ended-trigger passes since 202 went live (`mind.inner_life` rows with
   `trigger = conversation_ended` and a `run_id`), and for each the gap from
   the conversation's last `reachy` turn to the pass, and the `reachy-iv`
   history's length in turns at the time; and the effects they produced by kind
   (FEEL/NOTE/REFLECT/REMEMBER/WONDER/IDEA counts). The after-read repeats it.
2. **The pass is handed the conversation.** The ended-trigger turn carries, in
   the system position beside `FRAME`, the conversation it is to think about:
   the exchange's turns on `reachy` bounded by the scene's own conversation span
   (its start and `ended` stamps from `scene.conversation`, never a fixed count;
   `GROUNDING_TURNS` is the old shape and a ceiling at most) [CORRECTED 2026-10-17 05:12Z,
   gx10-2's measurement: `scene.conversation` has no start field and its `ended`
   is a boolean, so no span exists on the scene row; the span is DERIVED from the
   `reachy` turns, anchored on the end instant `scene.ts` minus
   `since_last_turn_end_s`, walked back while consecutive gaps stay under a stated
   threshold, `GROUNDING_TURNS` the ceiling; 4(b)'s arm places its turn beyond
   the gap, not beyond a count], his turns and the
   robot's replies as the robot already renders history, each line stamped in
   the robot's zone through 211's one renderer (211 lands first), with a head
   line saying when it ended ("ended N minutes ago", from the scene row's stamp
   and the pass's `now`, computed once). On `reachy-iv` the directive stays the
   user-position text, so the hidden session's own rows carry no words of his;
   the conversation rides in the system position, which the engine does not
   persist as a turn (the worker verifies that claim against `_persist_user_turn`
   and says where the bytes go; if the system context is persisted anywhere, it
   stops and says so, because that would put his words into a second session's
   rows). The block is bounded in tokens (the worker names the bound and reads
   the pass's prompt size before and after on the existing fixtures).
3. **The frame stops contradicting itself.** `FRAME` says, in one line, that the
   grammar lines are the whole of its output and that the speaking persona's
   tags (`[EMOTION:…]`, `[LOOK:…]`) do not belong in a pass; `malformed_effects`
   already counts stray lines, and the census reads whether tag lines appear in
   past passes' replies (a count). No other wording change.
4. **Tests, red first.** (a) An ended-trigger pass built against a store holding a
   `reachy` conversation inside the scene's span renders a system context that
   contains its lines in the robot's zone and the ended-ago head; on the pre-fix
   code the context is `FRAME` alone (the red is in the results). (b) A
   conversation OUTSIDE the span is not rendered (the bound is the span, not a
   count). (c) The `reachy-iv` session's persisted rows after the pass carry
   none of the fixture conversation's text (a privacy pin with a fixture line
   that would be easy to leak). (d) A mutant that drops the block or renders a
   UTC stamp goes red. (e) The quiet-trigger and briefing-trigger passes render
   NO conversation block (only the ended trigger asks about what was said).
5. **Receipt and publish.** Brain code only, LIGHT; announced per run to gx10-1
   directly; gx10-1 publishes at its next gated restart after 211 and 213, names
   the passengers from the span's diff, and reads the first ended-trigger pass
   after it: its effects by kind and whether it produced an IDEA, never text.
6. **The architecture of record.** The planning session adds the sentence to
   4.1; the worker moves the 4.1 row's note and says so.

## Done means

The census in the tree and on the store; the conversation block bounded by the
scene's span and stamped in the robot's zone; the frame's one line; the five arms
with their red-first evidence; the persistence claim verified at the writer; a
LIGHT receipt; gx10-1's publish step line and first-pass read. Not done: a block
built from a fixed count of turns, a stamp outside the robot's zone, or his words
in a `reachy-iv` row.
