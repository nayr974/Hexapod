# Task 20: mind slice 3, what happened to the audio, and the owed wiring

For the worker on `gx10-2`, as code and tests in the repository only. This
box serves the speech engines for `gx10-1`'s task 19 while this task runs,
so nothing here touches its GPU, starts an engine, or makes a model call;
every test runs against fixtures and stubs, as task 18's Parts B to D did.
The live verification on `gx10-1` is a separate brief once task 19 is
closed. Pull `main` before starting and rebase onto it before every push;
`gx10-1` pushes to the same branch during task 19.

Task 18's first digest (results 18, F.8.3) read the collapse day of
2026-09-06 as Ryan's: "repeated loops of identical phrases", "identity
confusion with multiple names". It was the robot's own replies looping,
and most of them were cancelled before they were spoken; 190 of 501
replies in the four worst sessions reached the robot's speaker. The digest
could not know, because becoming's corpus is `turns`, and a turn does not
carry what happened to its audio. That is Part A. Parts B to D are the
wiring task 18 recorded as owed to whoever came next, with the file it
named for each.

Specification: `docs/rules/mind-faculties.md`, `mind-inner-voice.md` and
`mind-affect.md`, with `REWRITE-PLAN.md` 6.4 as corrected; task 18's
results for the shapes already built (`mind/nightly.py`'s `Faculty`,
`digest.gaps`, the stamping per target date, the sized deadline formula in
F.8.7). Constants carry verbatim unless 6.4 says otherwise.

Results go to `docs/results/20-mind-slice-3.md`. Test output under
`bench/20/`.

## Ownership, so two workers do not collide

Yours: `mind/src/mind/**`, `brain/src/brain/mind_loop/**`,
`brain/src/brain/store/migrations/0009_*.sql` and the store's Python for
it, `tests/**`, and new files anywhere. In `brain/src/brain/gateway_voice/`
you may edit `driven.py` at one call site only, to record the outcome Part
A defines; everything else under `gateway_voice/`, `deploy/`, the
`Makefile` and `brain/src/brain/app.py` belong to task 19 on `gx10-1` until
it closes. If Part A needs more than that one call site, write the hook as
a new module and record what the call site must be.

## Part A: the spoken outcome of every reply

1. Migration 0009: each assistant turn carries what happened to its audio.
   The smallest shape that holds it: `speech_outcome` (`spoken`, `cut`,
   `cancelled`, `silent` for a tag-only or text-only reply, `null` for a
   turn that never reached the gateway), `spoken_ms` and `chunks`, from
   what the gateway itself knows at `audio.end` or `audio.cancelled`
   (`driven.py`'s `note_audio` path). The Pi's own `underruns` and
   `behind` never reach the brain; voice protocol v1 has no frame for
   them and it is frozen, so they stay in the Pi's journal and out of
   this column. The store contract (`docs/contracts/store.md`) gains
   the columns and the one method that sets them; the console's history
   view shows the outcome as a mark, if that is a one-line change in a
   template you own, and is otherwise recorded for the console's owner.
2. becoming's corpus (rules s4.2) renders each assistant turn with its
   outcome in a form a model reads without instruction: a cancelled reply
   marked as such, a cut reply with how much was heard, a spoken one
   unmarked. The corpus caps are unchanged. The comprehension prompt gains
   one sentence saying what the marks mean and that the robot's own
   replies may be the source of a day's repetition.
3. episodic's beats and the daily digest's counts read the same field:
   replies spoken against replies attempted, per session, is a line in
   `daily_digest`.
4. Tests: a fixture day built from task 18's audit shape (four sessions,
   501 replies, 190 spoken, the same dozen fragments looping) renders a
   corpus whose marks are visible, and the prompt's fixture assertion
   shows the sentence. A second fixture with every reply spoken renders
   no marks.

## Part B: the owed wiring

Each of these was built by task 18 and left unconnected because the file
that connects it belonged to another part. Connect them.

1. Every engine whose `nightly` still returns `common.nightly_stub`
   (`route` among them; the durable reconcile lives in
   `intentions.reconcile_durable`): give it the rules' shape or remove the
   stub and record which, with the rule that decides it.
2. The `ON MY MIND:` brief line from `preoccupation.alive()`, one call in
   `brain/src/brain/mind_loop/brief.py` (task 18 Part C.5's note).
3. `route_effects.mark_moment` calls `mind.residents.admit_moment`, so the
   moment and curiosity writers exist once (task 18 C9).
4. The curiosity engine: `mind-faculties.md` section 11's rules for `add`,
   `spike`, `progress`, `resolve`, the near-duplicate reinforce and the
   resolved-frivolous refractory, as `mind/src/mind/curiosity.py`
   registered in `ENGINE_MODULES`, with the decay commit task 18 built
   moved in beside them. Table-driven tests from s11.
5. `source_proposal_run` on the delivering assistant turn, so the writeback
   drain task 18 built folds proposals back (C1 and "what the store still
   owes" item 2). Test the drain end to end on a fixture.

## Part C: the weekly jobs

`reflect` (Sunday 23:50) and `eras` (Sunday 23:40, knob `eras_enabled`,
default off, no-op with no open era) from `mind-faculties.md`'s job table,
as faculties in the pool with the target date, Tier A at priority 2,
stamped per target week the way the nightly ones are stamped per date.
Tests over a fake month with the fake clock task 18 Part A used, including
a Sunday the brain is down.

## Part D: deadlines and the small owed items

1. The eight integration prompts still carry the rules' 90 s; episodic's
   curate used 50 s of it on the first digest (F.8.5). Size each from its
   input with the F.8.7 formula and record the change against the rules
   the same way F3 was recorded.
2. `inline_runner` gets a timeout (task 18 A.10 item 8).
3. A contract test for `ModelGateway.stream_json` under `tests/` (F.7.7).
4. The console's jobs listing filters the `nightly:` prefix, if the
   listing is in a file you own; otherwise record it for task 19's owner.

## Acceptance

- Migration 0009 applies forward on a copy of a store carrying task 18's
  schema 8, and the corpus renders the marks on the fixture day.
- Parts B to D with tests; every rule in s11 has a test or a reason.
- `make test` and `make lint` clean on the rebased tree; no engine call,
  no GPU use on this box, nothing under `bench/20/` over 5 MB.
- The results name every file changed outside the ownership list above,
  with the reason, and every item left for the live verification on
  `gx10-1`.

## Ryan's parts, none blocking

- The persona files, still the anchor for the digest's voice.

## Out of scope

Anything live: no brain restart anywhere, no window run, no engine call.
Perception, body protocol v2, the pair and the cable. If something blocks
a step, record it and continue.
