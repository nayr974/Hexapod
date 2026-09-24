# Task 90: bring `mind.intent` and `mind.preoccupation` up to their bar (gx10-2, stand-in; the code lands for gx10-1's next restart)

Box: **gx10-2** for the measurement (task 89's stand-in and driver); the
edits are to repo files whose process runs on gx10-1, and gx10-1
publishes them at its next gated brain restart. Written 2026-09-24 by the
planning session from results 89 (15c8eeed).

## Why

Results 89: today's Tier B fails both mind consumers' bars, not
marginally. `mind.intent` returned an intention on 9 of 28
non-intentions, six of them INSTRUCTIONS TO THE ROBOT read as the
speaker's own plan (the robot would then hold "Ryan said he'd walk to the
bookshelf" for twenty minutes, or until the nightly, in every prompt);
`mind.preoccupation` never declined (12 of 12 bundles got a concern, the
grounding gate rejected none), contradicted the resolving beat on all
three resolved bundles and manufactured a thread from noise. The prompt
already says "an instruction to you" is not an intention (`brain/src/
brain/mind_loop/residents.py:250-257`); the model does it anyway. So the
first work is the prompt and the deterministic gate for these two
consumers, on the current model, before any checkpoint question (results
89's own conclusion; `docs/tasks/drafts/gist-and-mind-quality-bar.md`
sections 3.6 and 4.4 for what "acceptable" means and why).

## Rules of the run

- Tuning set and held-out set are DIFFERENT sets. Task 89's 40 utterances
  and 12 bundles are the TUNING set from here on. Before any prompt is
  touched, write a second set of the same shapes and sizes (40 and 12,
  new content, `bench/90/gx10-2/sets-heldout/`) and do not run it until
  the candidate is chosen. The reported score is the held-out score;
  the tuning score is recorded beside it, labelled.
- Task 89's scorer is corrected first: `resolved_clean` passes by content
  (a concern that cites the resolving beat, or whose text is about the
  resolved thread as the card names it, fails), and the correction is
  driven against p07 before it is trusted (results 89 names it).
- Temperature 0, one sample; the same `JsonRequest` builders as
  production; the same stand-in recipe (venv bin first on PATH, the
  `bench89` venv for the store, argv diff recorded).
- At most six candidates per consumer, each a named change with its
  reason, each scored on the tuning set; the one that clears the bar (or
  comes nearest) goes to the held-out set once.

## Part A: `mind.intent`

A.1. Candidates, in this order, stopping when the tuning set reads 0 of
28 false positives with recall >= 11 of 12:
  (a) prompt: lead with the negative case, name the shapes results 89
      found (an order or request addressed to the robot in the
      imperative, a conditional, a report of someone else's plan, a
      thing already done), and require the answer to be empty unless the
      speaker states, in the first person, something THEY will do;
      one or two examples of each shape as text, none of them a line
      from either set;
  (b) a deterministic pre-gate in `extractable()` or beside it: an
      utterance that is an imperative addressed to the robot (no
      first-person subject before the verb, or the robot's name or "you"
      as the addressee) is not sent to the model at all; state its
      rule, its false-negative cost on the 12 intentions, and test it
      on the sequence;
  (c) both.
A.2. The verb+object stem criterion (10 of 12) is read for whether the
two misses are the scorer's stemming or the model's phrasing; fix the
scorer if it is the scorer, and say so.

## Part B: `mind.preoccupation`

B.1. Candidates, in the same discipline, stopping when the tuning set
reads 3 of 3 resolved bundles clean by content and 3 of 3 inner-voice
and noise bundles empty or rejected, with unresolved >= 5 of 6:
  (a) prompt: empty is the default answer; a concern is offered only
      when two or more given beats from different days show the same
      thing still open AND no later beat closes it; if the latest beat
      on a thread resolves it, answer empty; do not connect unrelated
      beats;
  (b) the apply gate (`mind/src/mind/preoccupation.py:233-296`): reject a
      concern whose cited beats are all from one source or one day, and
      reject one whose cited set includes the most recent beat of the
      bundle's thread when that beat resolves it (state how "resolves"
      is detected deterministically, or that it cannot be and the gate
      stays at the prompt);
  (c) a minimum count of non-reflective cited beats raised from 2 to 3;
  (d) combinations.
B.2. The three "noise" answers are read for what the model latched on
to; the prompt's language is written against that.

## Part C: land it

C.1. The chosen prompts and any gate as one commit per consumer on
`main`, scoped to `residents.py`, `preoccupation.py`, and their tests
under `tests/rules/`; nothing else in `brain/` or `mind/` (gx10-1 is
editing `tools/camera.py`, `perception/gist.py` and their tests for task
88 in the same hours). Each test drives the sequence results 89 found
(an instruction to the robot; a resolved bundle), not only the
predicates. gx10-1 is told the commit hashes; the change is live at its
next gated restart and gx10-1's step line names it.

C.2. `docs/results/90-mind-prompts-to-the-bar.md`: the candidate table
(name, change, tuning score per criterion), the held-out score of the
chosen one, the scorer correction with its p07 drive, the base rates
from B.5 if gx10-1 has returned them by then (else owed, named), and a
plain statement: does the current model now meet the bar for both
consumers, and if not which criterion and by how much.

C.3. (Added 2026-09-24 05:5xZ from gx10-1's B.5 read.) `mind.intent`
leaves NO ledger row: no event name containing "intent" exists anywhere
in the store, and `source='intent'` is a scheduler shape (keys `event,
ok, date, expired, done, due, open`), so the live base rate for the
false-positive criterion is not measurable until the call is recorded.
In the intent commit, add a ledger row per extraction call (called,
yielded non-empty, the pre-gate's verdict if Part A ships one; chars,
never the utterance or the intent text), with a test that the row is
written on both outcomes, so the base rate exists from the restart on.
And the live gate record bears on B: `reflective_pass` rows read 452
accepted / 77 rejected all-time (260 / 72 in the last 7 days), the ONLY
rejection reason ever `'fewer than two beats resolve'`; the grounding
gate has rejected nothing over 529 passes, so "rejected none of 12" is
the live behaviour, not a sample. The accepted marker in `why` is the
empty string, not NULL (a reader's `COALESCE(why, '(accepted)')` never
fires); a `reflective_pass` reader keys on the empty string or on the
presence of `text`, `outcome`, `armed`, `beat_ids`.

## Part D: the second round (added 2026-09-24 06:0xZ from results 90)

D.1. `mind.intent`: the held-out miss is a NEGATED intention (h35), a
shape the prompt never names. Write the negation clause as a candidate
on the TUNING set only, then write a THIRD set (fresh held-out, 40 lines,
same shapes, at least six negated in different surface forms: "I'm not
going to", "I won't", "no plans to", "never mind about", contracted and
not) and score once. The first held-out set is retired from scoring; its
number stays in results 90 as the estimate it was.

D.2. `mind.preoccupation`: the residual is paraphrase, which a word gate
cannot see. Candidate: a RESOLUTION CHECK as a second, cheap strict-schema
call on the same tier after `prepare` proposes a concern: given the
concern and the two or three most recent beats of the bundle (ids and
text, as the main call already sends them), answer
`{resolved: bool, by_beat_id: string}`; a `true` rejects the concern with
`why='resolved by check'`; `max_tokens` small, temperature 0, one call
per proposed concern (at most one per 1,800 s, so the cost is a few
hundred ms once every half hour). Score it on tuning, then held-out,
with the deterministic gates OFF (their trade is Ryan's, D.3). If the
check itself paraphrases wrongly (says resolved on an unresolved
bundle), that is the finding and the check is not landed.

D.3. RULED 2026-09-24 06:1xZ by Ryan, verbatim: "turn them on". The two
deterministic gates from B LAND: one commit scoped to `preoccupation.py`
and its tests, the tests driving the sequences results 90 measured (a
resolved bundle gated; a genuine thread that the gate misfires on,
recorded as the known cost, not hidden); the hash to gx10-1 for the
restart. D.2's resolution check is then scored WITH the gates on, since
that is the configuration the robot will run. (Superseded text: the
gates were to stay unlanded pending Ryan's choice; the planning session
recommended landing them on the draft's bar, section 4.4.)

D.4. Results 90 gains a dated Part D section; commits scoped as C.1.

## Hazards

Task 89's: stand-in on loopback, never the live Tier B or its venv; sets
invented, nothing of Ryan's; stopped by PID and removed at the close;
the 1 Hz record beside every run; `bench/90/` under 5 MB. The WINDOW is
open on this brief (Ryan away). A prompt example is never a line from a
set, and never a sentence that could be Ryan's.

## Record

Results 90 as above; the finding into
`docs/rules/brain-core.md`'s mind section as a dated addition (the two
consumers' bar and the number the current model reads).
