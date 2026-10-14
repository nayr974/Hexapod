# Task 181: the inner life, a faculty that mulls between turns and writes into the robot (gx10-2 builds, gx10-1 publishes; after 177)

Box: gx10-2 builds (`brain/mind_loop/`, `mind/`, brain tools); gx10-1 publishes
with a gated brain restart and reads the first passes. Results:
`docs/results/181-the-inner-life.md`. Author: the planning session,
2026-10-14. **Serves `docs/architecture/personality.md` sections 4.1 and 4.2**
(the inner life: mulling and research); it moves the 4.1 and 4.2 audit rows.
Ruled by Ryan, RYAN-DECISIONS 71, verbatim: "I would like it to be analyzing
what it's seeing, events, looking up information, and coming up with ideas for
future conversation or that influence its own personality."

## What it is, in one paragraph

One faculty, `brain/mind_loop/inner_life.py`, that takes a turn on the robot's
own hidden session when there is something to mull, with the full tool list
(decision 70; 177 lands first) including `web_search`, `web_fetch`, `memory`,
`briefing_read`, `camera` and `deep_think`, and whose output is EFFECTS applied
deterministically by the mind: a feeling, a note, a memory, a question, an idea
for later, a step. It never speaks and never moves the body; what it wants to
say becomes an agenda item, and the moment (3.5) chooses when. It replaces the
retired appraise -> propose -> deliver chain's purpose (173) with one job, and
reuses its parts.

## The parts that exist (read in the hour this brief was written)

- The hidden session: `deliver.PROPOSER_SESSION = "reachy-iv"`
  (`deliver.py:146`), excluded from conversational recall by design.
- The effects grammar and its parser: `deliver.parse_output` (`deliver.py:305`,
  GOAL / NOTE / REFLECT / REMEMBER lines lifted from the whole output, verbatim
  from the old robot) and `loop.apply_self_effects` (`loop.py:1530`): a NOTE
  becomes a moment, REFLECT and REMEMBER become memories, a GOAL is recorded.
- The agenda: `mind.agenda.Item` (subject, origin, target, best_moment,
  value_asked, shelf_life_s, must_by, why) and `agenda.add` (`agenda.py:154,
  317`); `Item.ident()` is readable English, so an agenda row's subject is the
  robot's words about his and is stored in the mind's own store only.
- Mood: `mood.raise_episode` (the old `feel` effect's port, `route_effects.py`).
- Curiosity: `route_effects.note_curiosity` behind `BRAIN_MIND_CURIOSITY_CREATE`.
- The scene's `ended` flag (`scene.py:173, 365`), the gist's confirmed activity
  change, `object.enter`, the briefing's `fetched` row and `state.briefing.summary`:
  the events a pass can be armed on.
- The yield rule (`BRAIN_MIND_YIELD`) and `AMBIENT_PRIORITY`: an ambient call
  yields to his voice and is abortable without registering anywhere.
- The research tools: `tools/web.py` (`web_search`, `web_fetch`, no key, `ddgs`),
  `tools/memory.py`, `tools/camera.py`, `tools/deep_think.py`, the `briefing`
  family. Nothing new is needed on the tool side for the first version.

## Steps

1. **Triggers, not a clock.** The faculty is an armed job (like `mind_propose`
   was) armed by four events, each a row it reads: (a) a conversation ended
   (`ended` flips true), to mull what was said; (b) a confirmed activity change
   or a new object (the gist's confirmed enum, `object.enter`), to analyse what
   it is seeing; (c) a briefing fill (the `briefing_fetch` success row), to read
   the news for ideas; (d) a quiet stretch with pressure (the stimulation need
   above a floor and no pass in the last N minutes), to research an open
   curiosity. Each trigger names its kind on the pass's row. No pass while a
   run is in flight on `reachy`, inside 120 s of his last turn, or while
   `resting` (the sleep rule, 67: the inner life is not a bid for attention,
   but a model call on the robot's engine while he sleeps costs nothing he
   wants; ruled quiet, and the nightly pass has the night).
2. **The pass.** One turn on `reachy-iv` at `AMBIENT_PRIORITY`, abortable, with
   the full tool list; the prompt frame (ours, a constant, `prompts/`) gives it
   what the trigger brought (the scene rows, the day's turns on his session as
   the model already sees them in context, the briefing summary, the open
   curiosities, its own last reflections) and asks for effects in the grammar
   below, no transcript for anyone. Up to K tool calls per pass (K a constant
   with its reason); `web_search` and `web_fetch` are how it looks things up;
   an answer carries its source or is refused as a resolution.
3. **The grammar and the writes.** `parse_output` is extended, not replaced:
   `FEEL <tag> <intensity>` -> `mood.raise_episode` (source `inner_life`);
   `NOTE` -> a moment (source `inner_life`, tagged reflective); `REMEMBER` and
   `REFLECT` -> memories (as today); `WONDER <question>` -> `note_curiosity`
   with provenance `inner_life`; `IDEA <subject> | <best moment>` -> an agenda
   `Item` (origin `inner_life`, `best_moment` from a closed set, a shelf life,
   never a must-by); `RESOLVE <curiosity id> | <source>` -> the curiosity
   resolved with its citation, refused without one; `GOAL` as today. Every
   effect is applied by `apply_self_effects`, never by the model's own tool
   calls to the store (the model reads with tools and writes only through the
   grammar, which is what makes the firewall mechanical). Each pass writes one
   ledger row `mind.inner_life` with the trigger kind, the counts per effect
   kind, tool calls, tokens and latency: never its text.
4. **Budgets, as backstops not as cadence.** At most P passes an hour by query
   over its own rows (the L4 cap shape, `l4.py`), at most A agenda items a day
   from this origin, each stated with its reason; a cap hit writes a row.
5. **Firewalls.** Its rows and moments are source-tagged `inner_life` and
   excluded from the lived ground becoming treats as fact, while its notes DO
   enter becoming's corpus as "the robot's own jotted notes" (7.3), which is
   how it influences the personality: through the nightly pass, never by
   editing an identity file. `reachy-iv` stays out of recall's sources. The
   rows carry kinds and counts; the agenda carries the robot's words, in the
   mind's store, as today.
6. **Fixtures by calling the writer.** Each trigger armed by its real row
   through the scheduler double (the real `add_job` signature); a pass whose
   model double returns every grammar line, asserting each effect landed in
   its store (the mood episode, the moment with its tag, the curiosity with
   provenance, the agenda item with origin and shelf life); a `RESOLVE` without
   a source refused; the budgets red on the (P+1)th pass; a pass refused while
   a run is in flight, inside 120 s of his turn, and while resting (the
   production rest scalar driven by its own `_recompute`); the yield test
   (his voice aborts a pass). Reverse-apply is the absence: with the job
   unregistered, the four triggers fire nothing, shown.
7. **Knob and audit.** `BRAIN_MIND_INNER_LIFE`, allowlist form, listed in
   personality.md 13.1 in the same commit (the record check reds otherwise);
   the 4.1 and 4.2 audit rows move to LIVE at the publish with the first
   pass's counts; `BRAIN_MIND_PROPOSER_SESSION` is reused for the session.
8. **Receipt and hand-off.** Four gates on gx10-2; the receipt announced to
   gx10-1; gx10-1 publishes with a gated brain restart and reads the first
   three passes (trigger, effects by kind, tool calls, latency, and the cost on
   his turns: TTFT of any voice turn that overlapped a pass against the
   baseline, the 106 describe-collision read's shape).

## Out of scope

- Own activities and the body signature (4.4), the Glance (4.5), goals (6.1):
  their own briefs; a `GOAL` line is recorded as today and goes nowhere until
  6.1 exists.
- Speaking: an `IDEA` is raised only by the moment through the agenda.

## Acceptance

- Results 181 with the four triggers driven, the grammar's effects landed, the
  budgets, the firewall tests, the reverse-apply absence; the first three live
  passes with their cost on his turns; the 4.1 and 4.2 audit rows moved.
- Report once at done.
