# 254: the robot can search its own memory on purpose

Box: **gx10-2** (`brain/tools/memory.py`, `brain/context/recall.py`); **gx10-1** publishes and reads. Author: the planning session, 2026-10-22 17:51Z, on Ryan's ask (verbatim: "Can we give the robot the ability to search it's own memories?"). Serves **`docs/architecture/personality.md` section 7.2** (recall arrives on its own, and from this brief also on request) and section 9 (the memory tool gains a read), and section 14's rule. Third person. Order on gx10-2: after 253, before 252.

## What exists (read in the tree 2026-10-22; re-read in step 0)

The memory tool family (`brain/tools/memory.py`) is three WRITES: `remember_fact`, `mark_moment`, `note_curiosity`. Reading is automatic only: `context/recall.py`'s `recall()` runs a vector leg over the `embeddings` table and lexical legs over `turns` and `ledger` on every turn's critical path, scoped to the conversation (the inner life's and work sessions' text excluded), and `render_recall_block` injects the top lines with decay. The model cannot ask a question of its own memory: 'when did Ryan last mention the kitchen tap?' or 'what do I know about his sister?' is answered only if the current utterance happens to retrieve it.

## Steps

0. **Re-read the premises** (`recall()`'s legs, scoping and `exclude`; what `embeddings` indexes today and from when, by its first row; the facts' key grammar in `state` (`fact_key`, `curiosity_key`) and the moments' rows; the autobiography's rows if 7.4 has landed any; the tool registry's forbidden-on-robot-started-turn rule; the decision-engine budget a tool call costs). Record what does not reproduce.

1. **`recall_memory`**, a fourth memory tool, a READ: arguments `query` (what to look for, in the model's words), optional `about` (a person slug), optional `kind` (`fact`, `moment`, `conversation`, `any`), optional `since` (YYYY-MM-DD). It calls the existing `recall()` with the query (the same scoping and exclusions as the automatic leg, so the inner life's text does not reach a conversation through the side door) and, for `fact` and `moment`, the `state` rows by the existing key grammar, and returns up to ten first-person lines with their dates, the same `_line` rendering the recall block uses, so a remembered thing reads the same whether it arrived on its own or was asked for. Nothing new is indexed; nothing is written except the tool's own ledger row (family `memory`, the query's LENGTH and the hit count, never the query's text).

2. **The description teaches when to use it**: when the person refers to something from before that the current recall block does not carry, when asked 'do you remember', when a fact about someone would change the reply; not on every turn. The forbidden set for robot-started turns is unchanged (a read is not an act).

3. **Tests**: fixtures built by calling the writers (a `remember_fact` row, a `mark_moment` row, two conversation turns, one inner-life turn), the tool returning the first three and never the fourth; the `since` bound; the empty store; the tool's ledger row carrying lengths only (a scan of the row for the query's text).

4. **The read** (gx10-1, after the publish): the first week's `recall_memory` calls, count, hit counts and which kinds, beside the automatic recall's hit rate, so Ryan can see whether the robot uses it and whether it finds things.

## Acceptance

Results 254; receipt by the classifier, mode as it falls, the reason line quoted in results, announced to all three sessions. The 7.2 and 9 rows annotated; the planning session's prose at the landing.

DONE 2026-10-23 04:49Z (gx10-2; on origin 584e9dbf at 03:26:55Z; gates254 LIGHT, tree 24891ea4, 10,007 passed, dirty-lines 0 both ends). `recall_memory` exists as the family's fourth tool, a read. Four premises of this brief corrected by the results file: (1) moments are LEDGER rows, not `state` rows (`mark_moment` writes no key; the brief said state); (2) the three legs do not share a reach: `recall()` refuses an unscoped session by its rule 8, so the conversation leg cannot see a previous conversation and the brief's own example ('when did Ryan last mention the kitchen tap?') is answered by the fact leg or not at all; (3) `recall()`'s `min_chars` is 24 and a deliberate search term is almost never that long, so the leg returned nothing for most purposeful searches until driven (found by driving it, not reading it); (4) the family's own ledger rows came back as conversation, its own past searches included. Publish gx10-1's, inside the FULL window armed 03:50:50Z (gates251c). The 7.2 and 9 rows move at that publish. The done report went to gx10-1 and not the planning session (gx10-2's own correction; the receipt announcement rule names BOTH sessions).
