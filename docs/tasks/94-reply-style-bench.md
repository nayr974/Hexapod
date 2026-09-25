# Task 94: the reply-style bench (gx10-1, the voice engine, a quiet window)

Box: **gx10-1**. Written 2026-09-24 by the planning session from
`docs/tasks/drafts/reply-style-investigation.md` (a Fable research agent
on the planning box; every claim there is marked [read]/[inferred]/
[proposed] with file:line). Ryan's ask, verbatim: "an investigation on
how to improve the conversational responses of the particular
Qwen3.8-flash-next model we're using. The way it talks is unconventional,
and I even wonder if some Chinese grammar or slang is influencing the
English text ... I'm wondering if something we could include in the
user.md, system prompt, or some other context could improve this?"

## What the draft established (read sections 1, 3, 4 first)

- The Chinese-transfer hypothesis is not supported by the repo's 1,275
  distinct replies (211 hand-read): no dropped articles, plurals, tense
  or word-order transfer, no CJK. The register is dash-chains (76 percent
  of replies carry an em dash, spoken as a comma), wry tails, one-word
  verdict openers, the person's name as punctuation, a closing question a
  third of the time, and narrated machinery ("my face stack"). 84 percent
  of replies carry at least one; the synthetic fact suites score near
  zero on every marker, so it rides on persona and history, not the
  model's English (draft 1.3, 1.4; sample bias stated in 1.1: the
  live-conversation subset is n = 54).
- Our prompt feeds it: SOUL.md's Voice paragraph is written in the same
  register; the history block shows the model its own last replies;
  AGENTS.md:50 asks for emotion tags "very often, multiple per reply"
  (draft 3.2).
- The voice turn sends NO sampling parameters (`gateway.py:1089-1090`
  forwards temperature only when set; `turn/engine.py:3484,3515` set
  none), so the checkpoint's `generation_config.json` applies:
  temperature 1.0, top_p 0.95, top_k 20, no penalty, which are Qwen's
  THINKING-mode settings, while we run thinking off; the card's
  non-thinking settings are temperature 0.7, top_p 0.8, top_k 20,
  presence penalty 1.5 (draft 3.3, 2.4, with URLs).

## Part A: the code, behind knobs that default to today

A.1. `TurnRequest` gains optional `top_p`, `top_k`, `min_p`,
`presence_penalty`, `seed` (`gateway/types.py:150-175`), forwarded by
`_body` exactly as `temperature` is; the two voice-turn constructions set
them from `BRAIN_TURN_TEMPERATURE`, `BRAIN_TURN_TOP_P`, `BRAIN_TURN_TOP_K`,
`BRAIN_TURN_PRESENCE_PENALTY` (unset = today's body, byte-identical; a
test asserts the body is unchanged when unset and carries each field when
set). Per-request on the turn path only; no engine-wide override (the
recipe's argv is the recipe's; a penalty under the JSON-schema consumers
is not wanted).

A.2. The candidate prompt files live OUTSIDE `prompts/` for the bench (a
candidate prompts directory under `/dev/shm`, the task 73 Part C pattern,
draft 5.1), so the live prefix never changes until Ryan has read the
block. The style block is the draft's 4.2 text verbatim as arm D; arm D2
appends the same block as the last prefix section; arm E adds the four
exemplar exchanges of 4.3 with the exemplar-leak hard fail (the lighthouse
precedent, e9e30ce7); arm F is 4.4's line edits (AGENTS.md:50 and :149).

## Part B: the bench (draft section 5, binding)

B.1. Off Ryan's session as 5.1 says: engine-direct through the brain's
own assembler, a bench session id the Pi never speaks, nothing
synthesised, at the quiet gate (three clauses in one call, Ryan asleep).
36 invented prompts (5.3, verbatim), five arms x two decodes (temperature
0 and one seeded production decode) = 360 requests, per-request stamps,
TTFT, prompt and completion tokens, the `_count` deltas per row.

B.2. Scoring: the 21 regex markers of 5.4 over the spoken text (tags
stripped as the driver strips them), each driven once against a line
built to trip it before the run (the failure in the results beside the
pass); the reading rule of 5.5 stated before the run and unchanged;
tool-call validity and placeholder presence on the six tool-shaped
prompts; CJK characters a hard fail (the card's language-mixing warning
under presence penalty); clause count and reply length per row so the
cutter's behaviour is visible.

B.3. Ryan's blind pairwise read (5.6): the pairs file with opaque ids and
the key separate, the question and n written before he reads; his
answers added as a dated section.

## Part C: what lands, and when

C.1. Sampling (4.1) lands at the next gated restart IF the bench shows
Q13/Q12 down with tool validity unchanged and no CJK; the knobs set in
brain.env by the parser route, printed from the child at the restart.

C.2. The style block (4.2) and any SOUL.md Voice change are Ryan's to
read before they enter `prompts/`: the winning arm's exact text goes into
results 94 and to the planning session; it lands only after his word
(a design choice about how his robot talks, not an operational step).

## Hazards

The voice engine is Ryan's; the bench runs at the gate with the periodic
warm's metronome named (results 71: a harness that occupies the engine
collides with every warm), `_count` deltas on every row, the box's own
load beside it. Nothing of Ryan's in any prompt (the 36 are invented);
robot replies in `bench/94/` only as marker counts and the scored text of
the INVENTED prompts' replies (those carry nothing of his); the reply
samples the draft counted stay where they are. `bench/94/` under 5 MB.

## Record

`docs/results/94-reply-style-bench.md`; the sampling finding into
`docs/rules/turn-latency-invariants.md`'s migration checklist (a new
engine's generation_config is read against the mode we run).

## Amendment 2026-09-24 07:0xZ: the target, in Ryan's words

Ryan, verbatim, after reading the summary: "In any case, the style
doesn't come across as especially casual and conversational, and it uses
odd phrases often that I've never heard anybody use before."

So the bar the bench scores against is those two things, not only the
draft's markers:

- The draft gains a section 1.5 (the odd-phrase inventory: unusual
  collocations, coined idioms, literary words in casual talk,
  Briticisms odd to a North American ear, recurring tics, each with a
  count and its likely source) and a regex list for them; B.2 scores
  that list as markers alongside the 21, each driven to a built failure
  first. Arm D's style block is the REVISED 4.2 text (DOs for casual
  North American household talk: common words, contractions, short
  sentences, the way people answer in a kitchen; the top odd phrases as
  don'ts), still near 250 tokens.
- Arm E (the exemplar exchanges) matters more than the ranking implied,
  because idiom is shown more than told; keep it as its own arm.
- Ryan's blind read (5.6) asks two questions per pair: which sounds more
  like a person talking, and does either contain a phrase he has never
  heard anyone say. The pre-registered pass line for the second: the
  winning arm is flagged on no more than a quarter of the pairs where
  baseline is flagged.
- The style block still lands only after he reads it (C.2).

## Amendment 2026-09-24 07:2xZ: Ryan approved the block, minus the emotion line

Ryan, verbatim: "you can remove the emotion direction, I'm happy with it's
use of emotions. Otherwise that looks good." The arm D text is the 4.2
block with the `[EMOTION:x]` sentence removed (the draft carries the
edit). Arm F does not touch AGENTS.md:50 (the emotion-tag line); its
edits are the parroted-jargon lines only. C.2 is satisfied for this text:
if the bench supports arm D (or D2/E built on it), the block lands at the
next gated restart without a further word from him; a changed text would
need his read again.

## Round two (added 2026-09-24 18:42Z from results 94 section 9)

R.1. The exemplars rewritten so they cannot be quoted: different domain
nouns from any bench prompt, no quotable tail line, each exemplar's
reply checked against the 36 prompts' replies for any 4-gram overlap
before the arm runs (the leak line stays a hard fail).

R.2. Arms: A control; D the approved block; D+X the block with the
rewritten exemplars; D+S the block with the card's sampling (the arm the
first round lacked); D+X+S. Same 36 prompts, both decodes, same gate
(four clauses), same markers.

R.3. The hard lines re-set: tool placeholder and tool call present on
4 of 4 slow-tool prompts (the promise-without-a-call is a hard fail on
its own); length lines relative to arm A's medians, not the corpus's;
the register composite and the in-scope O-families as before; Ryan's
blind read of the first round stands as the human instrument and is not
re-asked until an arm clears every hard line.

R.4. C.1 stands: the sampling change is not landed as a style fix; if
it lands it is for P12 and cost, as a separate line with its own
reason. C.2 stands: the block text Ryan approved lands only with an arm
that clears the hard lines.

## Ryan's ruling 2026-09-25 00:5xZ: round three is the last round

Verbatim: "I think this should be the last effort on the style unless
there's a strong concern. I'll evaluate the actual responses live on the
robot subjectively after." So: round three finishes and is analysed
against its sealed rules; the block Ryan approved (the 4.2 text minus the
emotion line) LANDS at the next gated restart with whatever companions
clear the hard lines (the rewritten exemplars if arm X3 clears them,
the block alone if not; the sampling change not as a style fix); the
blind pairs read is no longer asked of him; the live measurement is his
ear on the robot, plus the pre-registered before/after on his own traffic
(the O-markers over n >= 300 assistant turns each side of the landing
restart, results 94's PRIMARY TWO replacement), which runs itself. A
strong concern means a hard line failing in the BAD direction on the
landed configuration (a lost tool call, a promise without a call, a leak
or narration in his live replies), and only that reopens the bench.
