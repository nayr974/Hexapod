# Task 20 results: mind slice 3, what happened to the audio, and the owed wiring

Brief: `docs/tasks/20-mind-slice-3-speech-outcomes-and-loose-ends.md`
Host: **`gx10-2`**, code and tests only. No GPU was used, no engine was called
and no brain was started on this box for any of it; the three speech engines
served `gx10-1`'s task 19 throughout, and the two window loggers ran alongside.

Test output: `bench/20/`. Every part was committed and pushed as it landed,
rebased onto `main` first, because `gx10-1` pushes to the same branch.

## Part A: the spoken outcome of every reply

> ### CORRECTION, 2026-09-07: this wiring did not work. Five defects.
>
> Task 21's live check on `gx10-1` ran the recorder against real replies on the
> running brain and found **five** defects in what Part A describes below. The
> evidence and the fixes are in `docs/results/21-*.md`; this section is left as
> written, because it is what was believed at the time, and corrected here
> rather than quietly edited.
>
> Everything below about the schema, the corpus marks, the counts and the drain
> still holds — the defects are in the **recorder**, the four call sites that
> fill the column, not in the column or in what reads it.
>
> 1. **The mark keys on the wrong run.** `note_audio` re-reads
>    `observer.run_id` at `audio.end`, and `driven._begin()` moves it on the
>    next `user_message_ack`. A reply still draining when the next ack lands
>    resolves its turn by the **new** run and writes onto the wrong row. The run
>    id had to be captured at `audio.start` and carried through; it was not.
> 2. **A finished reply is re-marked `cut`.** `_started.pop` returns None the
>    second time, so `audio_started` is False; with `emitted > 0` `classify`
>    takes the ended-early branch, and `"closed"` is in `CANCEL_MARKERS` to
>    catch `aclose`'s "observer closed". A reply that already wrote `spoken` is
>    overwritten when the Pi closes its per-reply socket. There is no
>    "already written for this run" guard and there should be.
> 3. **A mark that arrives before the turn row is dropped.** `_turn_for` returns
>    None and the write is abandoned. Worse, the comment beside it calls that
>    "not an error" — true for a reply a gate dropped, wrong for the driven
>    path, where the audio can end before the turn is persisted. **The comment
>    made a bug look like a decision**, which is the worst of the five.
> 4. **`spoken_ms` is the send window, not audio.** It is the monotonic gap
>    between `audio.start` and the end as the brain saw them. The docstring did
>    say "the gateway's own clock, not the Pi's", so the field is not lying, but
>    it is named as if it were audio duration.
> 5. **`chunks` is credited to the wrong run too** — found here after the other
>    four were reported. `note_chunk` also reads `observer.run_id` at call time
>    and `session.py` calls it per clause while audio drains, so once the next
>    ack lands the remaining clauses land on the next run's counter: short on
>    the turn that spoke them, inflated on one that did not. `note_run_end`'s
>    `if str(run_id) in self._started` guard is stale for the same reason. All
>    three entry points share defect 1's root and have to be fixed together.
>
> **Why the tests missed it.** They covered a terminal arriving while audio was
> open — the adjacent ordering hazard — and treated that as the ordering
> question. A second run *starting* mid-audio was never tested, and every one of
> defects 1, 2 and 5 lives in that gap.
>
> This is exactly the item this file's own "what is left for the live
> verification" list put first: *nothing in this task has watched a real reply
> go out and come back marked*. It had not, and this is what that was worth.

### A.1 Migration 0009, and the one method that writes it

`speech_outcome` (`spoken`, `cut`, `cancelled`, `silent`, or NULL), `spoken_ms`
and `chunks`, on every turn.

**Why a full rebuild and not three `ADD COLUMN`s.** Migration 0002 set the rule
for everything after it: "a migration that changes `schema.sql` must also be
correct when run against a database that already has the new shape". `schema.sql`
is the head of the schema and 0001 includes it, so a fresh database is created
*with* these columns and then runs 0009 anyway; `ALTER TABLE ... ADD COLUMN` has
no `IF NOT EXISTS` and would fail there. A rebuild is a no-op in content when the
columns already exist. Verified both directions: forward from a schema-8 database
with rows, where the rows and the FTS index survive, and on a fresh database.

**`turns` stays append-only except for one method**, `set_speech_outcome`. What
became of a reply's audio is not known when the turn is written: the row lands as
the reply is persisted and `audio.end` or `audio.cancelled` arrives seconds
later. The alternatives were a second table keyed by `turns.id` — a join the
contract forbids `query` from doing — or a `ledger` row the corpus would have to
correlate per turn. The method leaves `writer` alone (the turn's author is
whoever produced the turn; this is an annotation, not a rewrite of authorship),
rejects an outcome outside the four rather than letting a typo reach the CHECK as
an opaque `IntegrityError`, and returns False rather than raising when `turn_id`
matches nothing — a reply a gate dropped has no row to mark, and that is a normal
day. `docs/contracts/store.md` records that no other update to an append table
should be added without the same argument.

**`cut` versus `cancelled` is decided on "was any of it heard"**, not "did
`audio.start` fire". A reply whose `audio.start` went out and whose first PCM
frame did not was heard by nobody, and marking it `cut off: 0.0s heard` would put
a falsehood in the corpus where `cancelled` belongs. Tested explicitly.

### A.2 The corpus marks, on the fixture day

The fixture is task 18's audit shape (results 18, F.8.3): four sessions, 501
replies, 190 heard, a dozen fragments looping. Rendered output:
`bench/20/fixture-day-corpus.txt`.

```
03:22 assistant: Let me think about that for a moment.
03:22 assistant: That is interesting. [cut off: only 0.9s of this was heard]
03:22 assistant: I did not quite catch that. [not spoken: cancelled before any audio]
```

A spoken reply is unmarked, so the marks that do appear stand out. **NULL is
also unmarked**, and that is deliberate: NULL means the turn never reached the
voice gateway — a web turn, a user or system row — which is not a fact about
audio and must not read as one. A second fixture with every reply spoken renders
no marks at all.

The comprehension prompt gains a seventh rule saying what the marks mean and that
repetition in the record may be the robot's own replies being cut off and retried
rather than the person repeating themselves. That is the sentence that would have
stopped task 18's first digest reading 2026-09-06 as Ryan repeating himself.

### A.3 The counts, from one reader

`daily_digest` gains a line per session — "s0: 48 of 126 replies spoken, 78
cancelled before any audio, 10 cut off part-way" — and episodic gains a beat:
"Much of what I said was never heard: 190 of 501 replies reached the speaker
across 4 sessions." Both go through `becoming.speech_counts`, the same reader the
corpus marks use, so the three cannot drift apart.

A `silent` reply is **not** counted as an attempt: a tag-only reply never tried to
speak, and counting it would make a quiet day look like a failed one.

**One new constant**, recorded against the rules the way F3 was.
`episodic.SPEECH_BEAT_RATIO = 0.8` with `SPEECH_BEAT_MIN_ATTEMPTS = 5`: a day
earns the beat when that share or less of its attempted replies were heard.
`mind-faculties.md` s6 predates this column so there was nothing to carry
verbatim. 0.8 is chosen so ordinary conversation earns no beat — being talked over
once or twice in a day is what talking to someone is — while 2026-09-06, at 0.38,
does.

### A.4 The four call sites, and what each is for

The brief allowed one call site in `driven.py`. The hook is therefore its own
module, `brain/mind_loop/speech_outcome.py`, and the planning session then asked
for the other three as additive lines so the column is actually written. All four:

| File | Function | Line |
|---|---|---|
| `brain/gateway_voice/driven.py` | `RunObserver.note_audio` | `RECORDER.note_audio(self, open_, why …)` |
| `brain/gateway_voice/driven.py` | `RunObserver.on_frame`, the `not self.audio_open` arm | `RECORDER.note_run_end(self, self.done)` |
| `brain/gateway_voice/session.py` | beside `progress.note_spoken` | `RECORDER.note_chunk(self._observer)` |
| `brain/app.py` | `RunApp._start`, after `Store.open` | `RECORDER.bind(self.store)` |

**The bind is load-bearing**: without it every call is a silent no-op and the
column stays empty, which would read as a bug in the corpus rather than a missing
wire. A test asserts all four lines are present in the files that own them,
because the failure mode here is silence rather than an error.

`note_run_end` needed more than "call `classify`". `driven.py`'s terminal branch
covers four cases at once — its own comment says so: "`silent` (no text at all),
`aborted` (preempt or stall, before any PCM), `error`, or a `final` on a session
with no speaker attached". Those are not one outcome. A reply the engine
abandoned before any sound is `cancelled`; a reply that finished and never needed
audio is `silent`. The terminal state decides. A terminal arriving while audio is
still open is a no-op, because `run_state: final` lands seconds before the last
PCM frame and the write is `note_audio`'s.

**What the gateway still cannot see.** The Pi's `underruns` and `behind` never
reach the brain — voice protocol v1 has no frame for them and it is frozen — so
they stay in the Pi's journal and out of this column. Nothing here is inferred
from the Pi.

## Part B: the owed wiring

### B.1 The five nightly stubs: four removed, one built

Four were redundant rather than unimplemented. The work already existed and the
rules say where, so a function that exists only to raise is not the shape the
rules describe — the absence is:

| Engine | Rule | Where the work actually runs |
|---|---|---|
| `mood` | 23, the day offset | `becoming.nightly_mood` (`mood_integrate`, ORDER 42). The rule's own source line names becoming as the caller. |
| `taste` | 118, concept decay and prune | `becoming.nightly_concepts` (`concepts`, ORDER 58). The rule is "nightly … from the becoming digest", and becoming holds the digest. |
| `route` | 147, durable intents | `intentions.reconcile_durable` (`intentions`, ORDER 54). s4.5 puts it in becoming because it reads the digest, which route does not. |
| `soma` | — | `mind-affect.md` s2 gives soma one cadence and no becoming integrator. The stub promised a nightly the rules do not describe. |

`rhythm` is the one that needed building: rule 160's fold (every unfolded past
day, capped at the last 3, today never included because rule 152 makes
`days_folded` permanent and a partial day could not be corrected) and rule 159's
mint (≥2 dates spanning ≥2 days, budget 2 per day, salience 0.5, knob
`rhythm_mint` off by default). Registered as `rhythm_fold` at ORDER 98:
deterministic, model-free, depends on nothing the night writes.

**On a box with no perception writer the fold is a no-op**, and that is correct
rather than a gap: `vitals.py` records that the sampling clock is "absent until
Phase 4", and a day with no evidence must not move a baseline.

**Four question texts are new prose, not carried constants.** The port carried
rule 159's kinds and thresholds and never the words. They are flagged as new in
the code so the persona pass can rewrite them in the robot's register later.

### B.2 `ON MY MIND:`

Rule 21's line, the strongest live preoccupation at 120 chars, from
`preoccupation.alive()` — which task 18 Part C.5 built and left with nothing
calling it. One call in `brief.read_inputs`.

### B.3 One moment writer

`route_effects.mark_moment` now calls `mind.residents.admit_moment`, so the
payload is shaped in one place (task 18 C9). `admit_moment` gained a `writer`
parameter for a reason worth stating: the two callers are different processes — a
nightly faculty spawned with only a store, and the loop inside the brain — and the
`ledger` row's `writer` column is how a reader tells them apart. **The payload is
what must not diverge; the attribution is what must not be lost.**
`mark_moment` keeps its own `significance="high"` default.

### B.4 The curiosity engine

`mind/src/mind/curiosity.py`: s11's `add`, `spike`, `progress`, `resolve`, the
near-duplicate reinforce, the resolved-frivolous refractory (#31), the render,
and s4.5's integrator. Registered at ORDER 48. 33 table-driven tests, one per s11
rule.

The integrator's order is the rule's and is not an implementation detail:
resolve, then adjust, then add, then **decay LAST** — becoming's recorded reason
being that "running it before the adds let the queue drift over cap". The decay
runs even when the model call fails, because it is deterministic and the queue
still needs its budgets enforced.

**The refractory is off and stays off.** s11 gives it knob default 0 and its own
port note says "Default branch: off". It is built because the rule is a rule.

The decay commit task 18 built moved here from `residents.py`, which now forwards
so the 300 s job keeps its name; the import is inside the function because
`curiosity` imports the row helpers from `residents` and a module-level import
would be a cycle.

**A correction to the brief:** it cites `mind-inner-voice.md` s11 for these
rules. s11 is in `mind-faculties.md`. The planning session is correcting the
brief.

### B.5 The writeback drain, alive for the first time

The drain has been dead since task 18. Its gate is "an EXACT match — NOT a
timing/supersede heuristic" on `source_proposal_run`, and `turns` had no such
column, so `voiced_by_run` returned None, every entry sat pending to its 2,400 s
give-up, and no moment was ever written.

**Migration 0010 adds one column, not six.** `engine.py` names six fields on the
delivering turn — `source_proposal_run`, `shape`, `was_silent`, `structured`,
`inner_voice`, `spoken`. The drain asks two questions: *which proposal was this*
and *was it heard*. Part A's `speech_outcome` already answers the second, so only
the first needed a column. Columns for the rest would be schema for a record
nothing reads.

`spoken` and `cut` both count as voiced — some of a cut reply *was* heard, and a
realization the person heard half of has still been voiced. `cancelled` and
`silent` do not. NULL is treated as voiced: on a delivering turn it means a
text-only path, the turn exists so the proposal was delivered, and the drain must
not wait forever for audio that is not coming. **A realization nobody heard must
not become a memory of having said it**, and that is tested both ways.

## Part C: the two weekly jobs

`reflect` (Sun 23:50) and `eras` (Sun 23:40) join the same pool as the nightly
faculties, Tier A at priority 2, handed the same target date.
`Faculty.cadence="weekly"` keys the stamp on `week_of(target_date)` — the Sunday
the week **ends** — instead of the date.

**Keying on that Sunday rather than an ISO week number is what makes the catch-up
free.** Monday's target date belongs to the same Sunday-ended week, so a Sunday
the brain was down leaves the key unstamped and Monday's window runs it; the
following Sunday is a new key. There is no catch-up schedule and no second code
path — the catch-up *is* the stamp's absence, the same mechanism task 18 gave the
nightly faculties one key narrower.

Tested over a fake month on task 18's `FakeTime`: 28 nights, the nightly faculty
runs 28 times and each weekly one exactly 4, never twice in a week, each on its
own Sunday — plus the missed-Sunday case.

**`eras` has two gates in order, knob then era.** `eras_enabled` defaults False,
and even on it is a no-op with no open era, so turning the knob on does nothing by
itself to a robot with no chapter open. s17's four close conditions are each
checked and each names itself when it fails, so a dropped close can be told from a
mis-cite by its reason — the 2026-07-03 hardening, "a model mis-cite must not
close this era onto an unrelated boundary".

**`reflect`'s safety floor is satisfied by construction, not by a check.** s18
makes it a hard invariant with Ryan's reason on it: "the robot can never edit its
own guardrails" (2026-06-30). This port writes no `SOUL.md` at all, so there is no
path from a model's output to the file, and a test asserts no such function
exists. `floor_would_change` and `authored_would_change` are here for whoever
writes one, and **both treat a missing marker as a change**: if the floor cannot
be located, an edit cannot be *shown* to have left it alone, and that is not a
rule to resolve in favour of writing.

A failed `reflect` call does not advance `last_review`. A gap must not silently
eat a week of evidence.

## Part D: deadlines and the small owed items

### D.1 The eight integration deadlines, sized

Recorded the way F3 was: `bench/20/sized-deadlines.md`.

Task 18's F3 sized becoming's comprehension and left the eight integration
prompts on the rules' flat constant, reasoning they are "a digest in and 400
tokens out". F.8.5 then measured one: `episodic.curate` spent **49.9 s of its 90**
on the first real digest — 55 % of a deadline that was supposed to be generous.

`sized_deadline_s` is F.8.7's formula with the floor as a parameter:
`floor + input_tokens × 0.0006 + max_tokens × 0.13`, clamped to 780 s.

| call | rules' floor | sized | change |
|---|---|---|---|
| `becoming.mood` | 90 s | 142.2 s | +52.2 |
| `episodic.curate` | 90 s | 207.5 s | +117.5 |
| `episodic.merge` | 90 s | 207.3 s | +117.3 |
| `intentions.mint` | 90 s | 129.2 s | +39.2 |
| `intentions.reconcile` | 90 s | 129.3 s | +39.3 |
| `people.curate` | 60 s | 125.5 s | +65.5 |
| `rituals.author` | 60 s | 99.2 s | +39.2 |
| `rituals.relational` | 60 s | 99.2 s | +39.2 |

**Correction, 2026-09-07 (gx10-2, task 23 Part C).** The two `intentions` rows
read `60 s` / `125.3 s` / `+65.3` and `60 s` / `125.4 s` / `+65.4` when this
table was written. The rules' floor for both is **90 s**, not 60:
`mind/src/mind/intentions.py` has `MODEL_TIMEOUT_S = 90.0` and
`MODEL_MAX_TOKENS = 300`, used by the mint and the reconcile alike. The three
cells are recomputed with the table's own formula and nothing else in the row
is touched. `bench/20/sized-deadlines.md` carries the same correction with the
live evidence behind it: `bench/21/partA/02-sized-deadlines.txt`, where task 21
A.2 ran the real call sites against the live store and got 129.1 s for
`intents.reconcile` at 232 input tokens.

Task 21's write-up flagged these two cells and deliberately left them
(`docs/results/21-live-verification-of-slice-3.md`, "Half done" item 5): "it is
`gx10-2`'s results file and a worker does not rewrite the other worker's
record". That was the right call and this is the other half of it -- the owner
of the file making the correction the other worker found. The safety argument
is unchanged and slightly stronger: both rows are still longer than the floor.

**The rules' number is not lowered and not replaced — it becomes the floor.** Every
call can only ever get a longer deadline than s4 or s5 gives it, never shorter,
which is the same property that made F3 safe to apply without deriving a new
rule. The two rates are not re-measured: they are task 12's and task 14 D.10's
measurements of this box's Tier A, and all eight calls run on that tier.

A test that asserted the *opposite* — `test_the_integration_prompts_still_use_the_rules_90_s`
— was rewritten to assert the new rule, with the change and its reason in the
docstring rather than silently deleted.

### D.2 `inline_runner` gets a timeout

Task 18 A.10 item 8: it had none, so a faculty that hung hung the window. It now
runs the faculty on a daemon thread and stops waiting at `f.timeout_s`.

**It is an abandonment, not a kill**, and the docstring says so rather than
implying otherwise. Python cannot kill a thread, so a hung faculty keeps running,
keeps its store handle, and dies only with the process. A window that records a
timeout and moves on is strictly better than one that never ends, and the daemon
flag means a leaked thread cannot keep the process alive — but this is exactly why
the shipped path spawns, and the spawned runner really does kill its child.
`timeout=False` restores the blocking behaviour for a caller that would rather
hang than leak.

### D.3 A contract test for `ModelGateway.stream_json`

F.7.7's owed test, six cases in `tests/contract/test_model_gateway.py`: the
parsed object comes back, the request really does set `stream: true` (the whole
reason the method exists — `complete_json` has no first-token moment), the
`response_format` and `max_tokens` match `complete_json`'s byte for byte, `BadJson`
carries the same raw text, a non-object is rejected, and no delta reaches the
caller.

### D.4 The console's jobs listing — recorded, not changed

`brain/src/brain/console/api.py`'s `/jobs` reads every `jobs` row at
`MAX_LIMIT = 1000` and merges the scheduler's specs. It is **not in this task's
ownership list**, so it is recorded here for its owner rather than changed.

The problem is arithmetic and it got worse this task: **22 faculties × 7 nights =
154 `nightly:` stamp rows a week**, against a 1,000-row cap. Within about six
weeks the stamps crowd the real jobs out of the listing entirely, and they already
dominate it. Task 20 adds two more shapes — `weekly:reflect@<sunday>` and
`weekly:eras@<sunday>` — so a filter should exclude **both** the `nightly:` and
`weekly:` prefixes, not just the one the brief names.

## Files changed outside the ownership list

The brief asks these be named with the reason.

| File | Change | Why |
|---|---|---|
| `brain/src/brain/turn/turns.py` | one dataclass field, `Turn.source_proposal_run` | B.5: the delivering turn has to carry the proposal it speaks, and `Turn` is where a turn's fields live |
| `brain/src/brain/turn/engine.py` | one dict key in `_persist_assistant_turn` | B.5: the field has to reach the row |
| `brain/src/brain/store/schema.sql` | the 0009 and 0010 columns and two indexes | 0002's rule: a migration that edits the head of the schema must also be correct against a database that already has the new shape |
| `brain/src/brain/app.py` | one line, `RECORDER.bind(self.store)` | A.4, at the planning session's request; without it the feature writes nothing |
| `brain/src/brain/gateway_voice/driven.py` | two calls | A.4, one allowed by the brief and one added at the planning session's request |
| `brain/src/brain/gateway_voice/session.py` | one call | A.4, at the planning session's request; the only place a clause boundary is visible |
| `tests/deploy/test_unit_barriers.py` | loosened one assertion | It failed on this box **before any of this task's changes** — verified by stashing. See below. |

### The path-case difference, third occurrence

`test_the_brain_barriers_call_the_env_driven_waiter` derives `wait-engine.sh`'s
path from the running checkout and compares it to the absolute path hardcoded in
`deploy/brain.service`. The two boxes disagree — `gx10-1` is
`/home/ryan/Repos/Hexapod` (capital R), `gx10-2` is `/home/ryan/repos/Hexapod` —
so as written the test can only pass on the box that wrote the unit. It now
asserts what the unit actually promises: both barriers call the deploy tree's
`wait-engine.sh`, `tts` then `stt`. The hardcoded path in `deploy/brain.service`
is task 19's file and was left alone.

This is the **third** thing this difference has broken (task 17 Part B found it in
the shared units and in `models.lock`). Whether the units should carry an absolute
repo path at all is task 19's decision at close.

## What is left for the live verification on `gx10-1`

Nothing in this task ran against a model, an engine or a real brain — it is code
and tests against fixtures and stubs, as the brief required. The live pass has to
confirm:

1. **That `speech_outcome` is actually written.** Every test here drives the
   recorder directly or asserts the call sites exist; none has watched a real
   reply go out and come back marked. The first live voice turn after a brain
   restart is the check, and `brain/app.py`'s bind is what makes it possible.
2. **`chunks` against a real clause stream.** The counter is exercised by hand in
   tests; it has never counted a real TTS clause.
3. **The writeback drain end to end on a live proposal** — a realization spoken by
   a real delivering turn, folded back as a moment.
4. **The eight sized deadlines against real inputs.** Six of the eight rows in
   D.1 are shape estimates; only `becoming.mood` and `episodic.curate` have a
   measured input, both from F.8.5. The first live night with the sizing on
   replaces the estimates with numbers.
5. **`rhythm_fold` with a perception writer live.** Until Phase 4 there are no
   samples and the fold is a no-op.
6. **The weekly pair on a real Sunday**, including the first real catch-up.
