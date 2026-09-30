# Task 123: the brain's swallow census, seven rows, and one defect fixed

Ryan, 2026-09-30, in the cloud session ("all, in order"), item 3: take for the
brain what results 113 took for perception. That means a census of every
`except Exception` that swallows, ranked by what it decides, with the top ones
instrumented.

- **Who and where:** a cloud Claude Code session, directly on `main` from
  `a0aaca4`.
- **Repo only.** This is brain code, live after a gated brain restart on
  gx10-1.

## 1. The census

The script is perception's AST census with its root made an argument
(`bench/123/cloud/swallow_census.py`); its raw output is `brain_census.txt`.

| | |
|---|---|
| `except Exception` handlers in `brain/` | **336** |
| re-raise | 12 |
| swallow | 324 |
| …silent | 71 |
| …debug (not emitted: the unit runs at INFO) | 60 |
| …warning | 97 |
| …exception | 89 |
| …info | 6 |
| …error | 1 |

Before this task the brain had four sites, all aimed at the 2026-09-25 tzinfo
defect: `context.prefix_warm`, `context.warm_outer`, `history.reseal` and
`history.reseed_row`. No brain-wide census had been taken.

## 2. Reading the 131 invisible handlers

**A read-only agent classified all 131** (`bench/123/cloud/brain_census_classified.md`,
read at `fbb65a6`), with file:line evidence for what each outcome causes. Its
brief carried the refusals: no writes to the repo, no logs, no stores, no
network. It reported one temporary file on `/dev/shm`, deleted.

| class | count |
|---|---|
| decides on a turn's path | 27 |
| decides in a loop | 19 |
| returns a value the caller visibly handles | 19 |
| already reports through its own instrument | 19 |
| a tool, a probe, a read-only view, cleanup, or a record write | 46 |
| already instrumented (`app.py:4424`) | 1 |

**The census script over-counts invisibility.** It reads only the handler's
own body, and 12 handlers report through a helper it does not follow:
- `rest_watch._fault` calls `log.exception` (7 handlers);
- `gaze_relay._log_once` logs at ERROR (2);
- `turn_end.commit_failed` logs a WARNING (2);
- `integrations/base.py:413` writes the error into its state row (1).

So the brain's truly invisible count is 119, not 131. The script is
unchanged, and this limitation is recorded here.

**Every candidate below was re-read by me before it was instrumented.** The
agent's ranking was the input, not the verdict.

## 3. The seven instrumented

Each swallows, protects a turn or a loop, is invisible, and DECIDES. All
seven decide in the direction that keeps work happening, the one nobody
notices.

| site | where | what the swallow decides |
|---|---|---|
| `voice_admission.onset` | `VoiceAdmission.busy`, the onset read | the speech onset is ignored; if no run is in flight, NOT BUSY |
| `voice_admission.engine` | `VoiceAdmission.busy`, the engine read | NOT BUSY: a warm is admitted, or not aborted, over a live voice run |
| `gateway.ambient_hold` | `ModelGateway._check_ambient_hold` | not held: an ambient call runs while the robot speaks; the one place the yield rule is enforced for every request |
| `history.boundary` | `HistorySource.boundary_seq` | see section 4: this one was a defect |
| `turn.gate.presence` | `GateStack._presence` | fail-open: the turn is admitted |
| `turn.gate.rest` | `GateStack._rest` | fail-open: the turn is admitted |
| `turn.gate.floor` | `GateStack._floor` | fail-open: the turn is admitted |

**Why the three gates qualify.** They already record the ruling
`<gate>:fail-open`, but the exception itself went to DEBUG. B.7's argument
applies directly: the ruling says a gate failed, and the row says which
exception, with what identity, how long after start.

**How the recorder arrives.** Each object takes a `swallowed` callable,
defaulting to none, and `app.py` passes `Brain._record_swallow`. That method
already never raises and is bounded at two write attempts.
`VoiceAdmission` already holds the brain.

**A rate limit, only where it is needed.** `VoiceAdmission.busy` is polled
every 50 ms, so a read that kept raising would write twenty rows a second.
Its two sites write at most one row per site per `SWALLOW_EVERY_S` (60 s),
and count the rest in `swallow_suppressed`. The other five fire at most once
per turn or per ambient request.

**Considered and left out:** `driven._is_barge`, ranked fourth by the agent.
Its `try` covers a local import and a string classifier, so it can only fire
on a broken install, and a row would add nothing there.

The rest of the ranked list is in `brain_census_classified.md` for a later
pass, and its "decides" candidates are real:
- `body/hub.py:202 pump`;
- `turn/engine.py:1101 _abort_ambient_for`;
- `mind_loop/residents.py:622 last_turn_at`;
- `scheduler/hold.py:182 held`;
- `turn/engine.py:2028 _binding_disagrees`;
- the nightly `target_date`;
- the app's speech-valve cluster (`app.py:4009` to `:4155`).

## 4. The defect: one store hiccup emptied the day's conversation

`HistorySource.boundary_seq` returned **0** when `state.day_boundary` could
not be read ("a store hiccup must not cost a turn"). Read in its caller:
1. `refresh` compares that 0 with `history.boundary_seq`, sees a new day, and
   calls `history.reset(0)`, which clears the region's entries and summary.
2. `reset` keeps `last_row_id` at its old high value, so the next query
   (`id > last_row_id`) does not bring the day's turns back.
3. When the store answers again, the real boundary differs from 0, and
   `refresh` resets again.

So one failed read took the day's conversation out of the prompt until a
restart, and logged nothing at the deployed level.

**The fix:** `boundary_seq(unreadable=...)` returns the given value on a
failed read, and `refresh` passes the boundary the history already has. An
unreadable boundary is not a new day. The row still records the exception.

**The test shows the defect, not only the fix.**
`test_an_unreadable_day_boundary_keeps_the_day_in_the_prompt` builds
yesterday's turns, a boundary, and three of today's exchanges, all through
`Store.append` and `Store.day_boundary`. It then refreshes, makes the
boundary read raise once, and refreshes twice more. The entries are
unchanged throughout. With `refresh` reverted to `boundary_seq()` (mutant 1
below), the test is red.

## 5. A test that never reached its handler

`tests/rules/test_gates.py::test_a_gate_that_raises_fails_open` builds the gate
stack on an exploding store and asserts the turn is admitted. A probe with a
recorder on each fail-open handler showed that **none of the three is
entered**. The room read has its own handler first, so presence reads
`no-perception`, rest reads `awake`, and floor reads `solo`.

The test proves that a dead store does not deafen the robot, which is true
and worth keeping. It is not a test of the fail-open handlers its name
promises. The new tests put the failure inside each gate's own `try`:
- presence's `presence_decision`, with a real room row;
- rest's `rest_gate_decision`, from a real resting scalar;
- floor's tracker `observe`.

The old test is left as it is.

## 6. Verified

**`tests/rules/test_brain_swallow_sites.py` (8, new).** Every site is driven
through its real object: `GateStack`, `VoiceAdmission` with a fake brain whose
`_record_swallow` is a list, `ModelGateway`, and `HistorySource` over a real
`Store`. The tests cover:
- the turn is still admitted;
- the site and the exception class are recorded;
- a working valve writes no row;
- a stack with no recorder still fails open;
- the rate limit's second row arrives only after 60 s, with the suppressed
  one counted.

`tests/rules/test_swallowed_exception.py`'s site-set test now names all
eleven.

**Mutation audit** (`bench/123/cloud/mutate.py`, `mutate.txt`):
- the unmutated run was green first;
- each mutant dropped its bytecode and pushed its mtime forward;
- **9 of 9 caught,** including THE DEFECT mutant (the boundary read as day
  zero again), with all 4 files sha256-identical afterwards.

**The audit's own counter was wrong at first, and the harness caught it.** It
counted `^(FAILED|ERROR) ` lines, and these suites print captured log lines
beginning `ERROR    brain.app:`. The unmutated baseline therefore read "5
failed", and the harness stopped on its own red-baseline assertion instead of
scoring mutants. The counter now matches only test verdicts
(`^(FAILED|ERROR) \S+::`).

Task 121's audit used the same counter, and its suites print no ERROR lines,
so its baseline was a true 0. But a mutant producing only a log line would
have scored as caught. **Its counter was corrected and the audit re-run: 14 of
14, identical per-mutant counts, and `bench/121/cloud/mutate.txt`
byte-identical.**

## 7. Found, not fixed

1. **The census script's helper blindness** (section 2), recorded rather than
   fixed.
2. **The tzinfo-island shape.** The agent notes `render_now` and `_quiet`
   (ranked 21st): a zone that `ZoneInfo(tz)` rejects silently becomes the
   box's UTC, and the model is told the wrong time. That is CLAUDE.md's
   tzinfo lesson again. It is not changed here: it needs its own read against
   the live zone knobs.

## 8. Gates

- **`make lint`:** ruff clean, and shadow-lint clean on 492 files. `bench/`
  is in ruff's `extend-exclude` (`pyproject.toml`), which is why the committed
  `bench/121` script's long lines never reached the gate. The new bench
  scripts were ruff-checked by path anyway.
- **`make test`** on the final tree, 2026-09-30 04:34:36Z to 04:42:28Z:
  - **6,895 passed, 30 skipped, 1 xfailed, exit 0**, with zero test-verdict
    `^(FAILED|ERROR) path::` lines;
  - no file was written during the run;
  - the 30 skips are results 114 section 6's population.

## 9. For gx10-1

Brain code, live after a gated brain restart. The restart's step line already
counts first-minute WARNING and ERROR lines. Add the `swallowed_exception`
rows by `site`, counted and never listed. Zero is the healthy state, and a
row at `history.boundary` means the day's context was saved from a reset
that would have happened before this change.
