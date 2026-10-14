# Results 180: a receipt refuses to start inside a scheduled model call's window

Box: gx10-2 (it builds tools; gx10-1 is the box whose receipts take the Tier A
outage). Brief: `docs/tasks/180-a-receipt-consults-the-job-grid.md`.
**Serves: none** — receipt tooling. No row of `docs/architecture/personality.md`
moved and none should: this changes nothing about what the robot does. What it
protects is section 9's briefing and every ambient model call the nightly pass
(7.3) makes, by keeping a receipt from killing one.

Landed: `tools/job_grid.py` (new), `tests/test_job_grid.py` (new, 36 arms),
`tools/four_gates.sh` (the grid flags and the refusal), `tests/test_four_gates.py`
(13 new arms), and the deferred citation fix in `tools/record_check.py` with its
planted red (section 8).

---

## 1. The brief's premise was wrong, and the way it was wrong is the finding

The brief says the helper "parses `jobs.yaml`'s cron lines … (the briefing
summarise, the nightly faculties …)".

**`jobs.yaml` declares two jobs and the briefing is not one of them.** The
file's own header says so at `brain/src/brain/scheduler/jobs.yaml:22-28`:
"Not every job is here … `briefing_fetch` is added the same way, next to the
integration it consults." The briefing's cron lives at
`integrations/briefing.py:117` and is registered at runtime by
`integrations/supervisor.py`; the nightly's is **computed** at
`scheduler/nightly.py:316` from the configured window.

A helper that read only `jobs.yaml` would have found **one** model fire (the
04:00 boundary) and printed a confident CLEAR through every briefing fire in
the record — including both of the near misses the brief was written about. It
is the blind-instrument family arriving as the subject's absence: not a wrong
number, a missing one.

So the grid has two halves:

* **`jobs.yaml` is PARSED** for what it declares: the timezone, the 04:00
  boundary's cron, and the two wall caps. A value the tool could read and did
  not is a value that can drift.
* **the runtime jobs are a DECLARED TABLE** in `job_grid.py`, each row naming
  the module and constant it mirrors — and pinned:
  `test_THE_RUNTIME_TABLE_MATCHES_THE_BRAIN` imports the brain's own constants
  and asserts equality, and
  `test_EVERY_CRON_BEARING_SPEC_IN_THE_BRAIN_IS_ACCOUNTED_FOR` walks every
  `JobSpec(... cron=...)` site in `brain/src` by AST and asserts the set. **A
  new scheduled job in the brain reds the suite** until somebody decides
  whether its handler can reach a model. That is the `row_keys` /
  `HEALTH_WRITES` pin pattern; it is the only shape that cannot go quietly
  stale, and importing `brain` from the helper is unavailable because this
  runs before the gates under the system interpreter (a `uv run` in the live
  tree is a small publish of its own, and in a worktree a 249 MB venv).

## 2. The grid, as the tool reads it (2026-10-14)

Five cron jobs exist in the brain. Three can reach a model:

| job | cron | zone-local | model span | why |
|---|---|---|---|---|
| `boundary_0400` | `0 4 * * *` | 04:00 | 180 s | its own handler is two store writes; it **triggers** `prefix_rewarm`, which is one Tier A `/tokenize` plus an 8-token generation, so the span is both wall caps (60 + 120) |
| `briefing_fetch` | `17 */3 * * *` | :17 every 3 h | 480 s | the fetch is network; the **summary** is the model call, armed by the fetch's success as a trigger, so the span is both caps (300 + 180, the 300 being task 175's) |
| `nightly_window` | `45 1 * * *` | 01:45 | 11,400 s | the faculties' model calls run the whole window (3 h + the 600 s cap margin) |
| `mind_taste` | `*/15 6-22 * * *` | — | — | **no model today**: `tick_taste` calls `taste.tick` with no classifier (`loop.py:474`; `classify=None` is `taste.py:551`'s dry run). It becomes a model job the day a classifier is wired, which is what the row is for |
| `mind_music_scrobble` | `*/10 6-23 * * *` | — | — | a Roon HTTP read and store writes |

The two excluded rows are **written down with their reasons** on purpose: an
excluded job that is not in the table is indistinguishable from a job nobody
thought about. And `mind_taste` matters: it fires every 15 minutes from 06:00
to 22:00 local, so if it counted, no daytime receipt could ever start.

`prefix_rewarm` carries no cron and gets no row of its own — it is folded into
the boundary's span. A grid that listed it separately would refuse twice for
one fire.

## 3. Driven against fires already in the record

The brief asks for this before the tool is trusted, and the point is that the
ground truth is **not** this file's invention: three sessions and three
instruments already recorded these.

* **briefing `17 */3`** → `07:17, 10:17, 13:17, 16:17, 19:17, 22:17Z` on
  2026-10-14. Results 175 records the **13:17Z** fetch and the **19:17Z** fill
  (18 of 18 sources, 86 items) that `personality.md` section 9's audit row
  stands on.
* **nightly** → `2026-10-15T08:45:00Z`. CLAUDE.md: "the nightly window is
  01:45 Vancouver, 08:45Z, seven days of rows say so".
* **boundary_0400** → `11:00:00Z`, not 04:00Z. results 53:3006 observed it
  firing at 11:00:03Z.

**My own first expectation was wrong, and the tool refused it.** The briefing
arm was written as the six fires of the UTC day; starting the walk at
`2026-10-14T00:00Z` is 17:00 **the previous day** in the room, so the first
fire is 18:17 local = `01:17Z`. The wrong list is in the test's comment,
because it is the evidence that this walk does something a person gets wrong —
CLAUDE.md's jobs.yaml-zone entry arriving in a test instead of in a watcher
armed at the wrong hour.

## 3b. The table confirmed against the live `jobs` table on gx10-1

gx10-1 read its own `jobs` table (mode=ro) at ~21:3xZ and every row of
section 2 matches what is REGISTERED on the box that runs the brain:

```
nightly_window      schedule='45 1 * * *'    wall_cap_s=11400.0  last_start 2026-10-14T08:45:00.012Z
boundary_0400       schedule='0 4 * * *'     wall_cap_s=60.0     last_start 2026-10-14T11:00:00.001Z
briefing_fetch      schedule='17 */3 * * *'  wall_cap_s=300.0
briefing_summarize  schedule=None            wall_cap_s=180.0
mind_taste          '*/15 6-22 * * *'        wall_cap_s=120.0
mind_music_scrobble '*/10 6-23 * * *'        wall_cap_s=45.0
```

Two things that were arguments are now measurements:

* **the trigger chain**: `boundary_0400` last started 11:00:00.001Z and
  `prefix_rewarm` 11:00:00.080Z — **79 ms later**, the chain in the data. The
  60 s cap on the boundary bounds its own two store writes, not the re-warm it
  kicks off, which is why the span here is both caps;
* **the nightly's window** is the source default on the live box: the
  registered cron is `45 1 * * *` and `last_start` is 08:45:00Z = 01:45 local
  at UTC-7, so whatever `BRAIN_NIGHTLY_WINDOW` holds it is not changing the
  fire. gx10-1 read the REGISTERED JOB rather than the env file, which is the
  better instrument anyway (a knob is upstream of the thing that fires) and
  touched no secret to do it. Section 9's limit is narrowed accordingly.

**AND THE STORE IS NOT THE GRID EITHER, WHICH IS THE OTHER HALF OF SECTION 1.**
That same table holds **746 rows, 746 distinct keys**, and **713 of them are
dated one-shot registrations that can never fire again** — `nightly:*` 701
keys (`nightly:becoming@2026-09-05` … `nightly:self_intentions@2026-10-13`,
about 17-18 fresh keys a night over 40 days) and `weekly:*` 12. A helper that
enumerated `jobs` would have carried 713 phantom fires, every one
`last_status=success`, every one permanently in the past, and it would have
looked authoritative because it came from the store. `last_status success` is
not can-run, at scale. The `weekly:*` pair carries
`schedule='01:45-04:45'` — the window STRING, not a cron — so both are
sub-jobs inside the nightly span this table already declares, and neither is a
sixth row.

And the excluded pair is worse than section 2's note implies, which makes the
exclusion more load-bearing, not less: `*/15 6-22` and `*/10 6-23` local is a
fire every ~5 minutes for 17 hours a day between them, so counting them would
refuse **every receipt either box takes**, not merely the daytime ones.
(`social_interpret` is `every_s=300`, not a cron, and is outside this grid by
construction — noted so a reader does not go looking for it.)

## 3c. The span is a CAP, and the 22:17Z fire measured what it actually costs

The 22:17Z briefing — the fire this receipt's own grid read named — ran while
gates180 was in its test gate, and gx10-1 read it: **185 s fetch, 16.2 s
summarize**, 18 of 18 sources, 86 items, reddit waits 61/60/59, `retried 0`,
`skipped 0`. It reproduces the 19:17Z fill exactly, so 175 now has two
independent fills behind it.

**So `briefing_summarize` cost 16.2 s against the 180 s cap this tool adds to
the span, and the cap is still the right number.** A refusal bounds the worst
case: the cap is what the scheduler will let the handler take before it
cancels the row, and a receipt that started 17 s after the fire would kill a
summary that was going to succeed just as surely as one that started at the
fire. The measured span describes the day; the cap describes what may happen.
They are not interchangeable and the tool must not quietly prefer the smaller
number — which is also why section 2's table calls the column `model span` and
not `duration`. (gx10-1's 170 section 12.8 records the same distinction from
the briefing's side.)

The cost of the cap being generous is 8 minutes of refusal every 3 hours, or
about 4.4 percent of the day's windows; the cost of it being tight is a fill
killed after its network work succeeded, which is the thing 180 exists to
prevent and which the record shows happening by luck twice in one day.

## 4. The zone, and a check that could not fail

The walk is minute-by-minute **in `America/Vancouver`**, because that is where
a cron line means what it says.

`test_THE_ZONE_HAS_NO_FALL_BACK_AFTER_2026_03_08` asserts, as a measurement of
this host's tzdata rather than as a belief, that every day from 2026-03-09 to
2027-03-01 is UTC-7 — British Columbia's permanent DST, the premise
`test_rest_circadian` was corrected for on 2026-10-01. If that ever stops being
true, some crons fire twice in a fall-back hour and this file should go red
rather than quietly become wrong.

**The spring-forward arm found the guard it was written to confirm.** The first
`next_fire` skipped a nonexistent wall minute with
`candidate.astimezone(zone) != naive` — and **an aware datetime converted to
the zone it is already in returns self**, so the comparison was a value against
itself and the branch could never be taken. Driven at the 2026-03-08 gap with
`30 2 * * *`, it returned `10:30Z` — the nonexistent 02:30 resolved as PST, an
hour the scheduler never fires at. The round trip now goes through UTC and the
arm reads 2026-03-09, with the day before the transition as the control. A
check that cannot fail, inside the file whose whole subject is checks that
cannot fail.

## 5. The refusal

`job_grid.py` exits **0 CLEAR, 95 REFUSED, 2 usage**.

**95 and not the brief's 97.** 97 is taken: `four_gates.sh:256` documents it as
a census VOID and three call sites emit it. Two conditions sharing one code
would make a grid refusal indistinguishable from a void in exactly the place a
reader looks — a VOID says the measurement cannot be read, a REFUSAL says it
must not be taken yet, and no gate ran at all. 96 is the caller's stale-pin
refusal. 95 was free. (Deviation from the brief, recorded here.)

Replaying the day's two near misses:

```
$ tools/job_grid.py --window-minutes 70 --at 2026-10-14T18:26:00Z
grid: REFUSED -- briefing_fetch fires at 2026-10-14T19:17:00Z and its model
call can be in flight to 2026-10-14T19:25:00Z, inside this receipt's window;
earliest clean start 2026-10-14T19:25:00Z            (exit 95)
```

That is the receipt gx10-1 deferred **by hand** at 18:26Z. The tool's clean
start is 19:25Z, five minutes later than the ~19:20Z it chose, because the
summary can still be in flight for 180 s after a 300 s fetch; the hand answer
was right about the fetch and early on the summary.

```
$ tools/job_grid.py --window-minutes 70 --at 2026-10-15T08:00:00Z
grid: REFUSED -- nightly_window ... earliest clean start 2026-10-15T13:25:00Z
```

The clean start **clears the next fire too, not only the first**: stepping past
the nightly's 11:55Z end leaves a 70-minute window that would take in the
13:17Z briefing, so the answer is 13:25Z.

## 6. Decisions taken as owner, with their reasons

1. **The ceiling is an argument, never a literal** (brief step 3).
   `four_gates.sh` cannot derive it — the guard lives in the caller, which arms
   the engine's restart timer at it — so `--window-minutes T` is passed and the
   header records it. Driven end to end: at 21:30Z a 20-minute receipt clears
   the 22:17Z fire and a 70-minute one does not.

2. **The margin is 15 minutes by default, and it is not a round number.**
   Tier A takes **minutes** to load (about nine on the record). A fire landing
   just after the ceiling meets an engine that is up as a container and still
   loading, and a model call into a loading engine is `TierUnavailable` — the
   outage this tool exists to prevent, arriving one minute later.
   `--margin-minutes` is a flag; the test drives the same instant at 15 and 0
   to opposite verdicts.

3. **The outage is DECLARED, not detected** — `--engine-outage <name>`,
   repeatable. This file does not stop the engine (its own header line 29 says
   so), and a gx10-2 receipt stops nothing the grid's jobs need, so an
   unconditional refusal would be a false refusal on every receipt this box
   takes. A gate that cries wolf is a gate that gets forced, which is
   CLAUDE.md's "a gate that fails on the clock trains the push past it". With
   nothing declared the grid is still **read and printed** and the verdict says
   `NOTED` rather than `CLEAR`, so a receipt taken during an *undeclared*
   outage cannot be read afterwards as having cleared anything.
   **The residual is named in section 9.**

4. **An outage with no ceiling is exit 2**, not a receipt taken against a
   window this file invented.

5. **`--force-window` requires a reason** (non-empty, exit 2 otherwise) and the
   reason lands in `receipt.txt`. An override whose reason lives in somebody's
   terminal is an override nobody can audit.

6. **Stdlib only, including the YAML.** `yaml` is not in the standard library
   and this must run under `/usr/bin/python3` before the gates, so the reader
   is a strict reader of the exact shape `jobs.yaml` has and **raises on every
   line it cannot classify**. A parser that skipped what it did not understand
   would read a moved cron as no cron at all. Six planted shapes (no timezone,
   no jobs, a nested value, a line that is not a mapping, an unknown zone, a
   trigger the file does not declare) are each a refusal, with the real file as
   the control so the red arms are not red for free.

7. **An unparseable cron is a refusal and never a clear** (brief step 2), and
   **every** cron in the grid is parsed before any verdict — a parser run only
   on the jobs that matter is a parser that reports CLEAR on a grid it could
   not read. Eleven shapes are driven red: four and six fields, `@daily`,
   `MON`, `*/0`, `99`, `0-99`, an inverted `5-1`, quartz `?` and `L`, and the
   empty line.

## 7. What the build cost, and the one crossing

**A test of mine started a real receipt.** The first draft of
`test_THE_WINDOW_IS_THE_CALLERS_CEILING_end_to_end` pointed the **real**
`four_gates.sh` at the **real** tree with a clearing window, and a CLEAR
verdict there runs the gates: it launched `uv run pytest -m "not replay"` —
the whole suite — from inside the suite, twice across two attempts, before it
was found by `pgrep` and killed **by PID** (347890, 347893, 347896, 347956,
348119-348123, 361907, 362086-362087; `pgrep -af` after the kill printed
nothing but its own shell). No receipt of either box was running on this box at
the time, nothing was published, and the arms now run in a planted repo with
`make` stubbed. Recorded as a crossing: a test that can start the thing it
tests is the 2026-10-02 overlap with the actor reversed, and it is exactly the
"two strands one session starts on one box" rule pointed at a test file.

Two smaller ones, both my own instruments:

* I ran the new arms through `pytest … | tail -15` and watched an empty file
  for five minutes — the pipe buffers everything until exit, so the run looked
  hung and the selection looked wrong. The same family as "the flags you chose
  can remove the evidence you then reason from", in the diagnostic rather than
  the gate.
* A first diagnostic loop read `$?` after `python3 … | grep` and printed
  `exit 0` under three refusals. **The pipe-exit fault, in the same session it
  was last paid for.** Re-run without the pipe, the exits are 95.

## 8. The deferred citation fix (results 179 section 6's hole)

`record_check.py`'s `CITATION` was `\bsections?\s+(\d+(?:\.\d+)?)` — one number
after the word — so brief 181's "**Serves … sections 4.1 and 4.2**" was read as
`4.1` alone and `"Serves section 4.1 and 99.9"` **passed**.

Now a run is consumed, **but only where it is safe**, because the dangerous
direction is a gate red on good input:

* a **plural** head takes the whole run: `sections 9, 13 and 14` → `9, 13, 14`;
* a **singular** head takes a further member only if it is dotted:
  `section 4.1 and 4.2` → both, while `section 3.6 and 86 items` stays `3.6`.

The planted red is the arm the old pattern passed (a list whose second member
does not exist), beside four good shapes that must stay green, and the stated
limit — `section 3 and 9` reads as one citation — is **pinned by its own
test** so it is a decision and not an accident. It under-detects and never
reds good input, which is the direction that file errs in everywhere.
Results 179 section 6 is dated and marked landed.

## 8b. And 179's checker reddened this very file, twice over

Writing results 180 put a third hole in `record_check.py` in front of the
gate, which is the second time pointing it at the NEXT file has found one:

* its audit-date clause triggers on a results file containing "audit row",
  and results 180's first paragraph says **"No row of `personality.md` moved
  and none should"** — matched on the very words it used to say nothing
  moved;
* and it then took **`2027-03-01`**, the upper bound of this file's timezone
  assertion, as a landing date later than the audit's.

Both narrowed, each with a red beside it: a file that states no row moved is
exempt (and the control is the same future date in a file that *does* claim a
move, still red), and the dates come from lines that name a move, a landing or
the audit rather than from every date in the prose. The second narrowing
**under-detects** — a landing date written on a line of its own is missed, and
that cost is pinned by its own test. Both failures were in the same direction
as the citation hole: the clause fired on good input or read a number that was
never a claim, and the fix keeps the file's standing bias toward never
reddening correct work.

## 9. Limits

* **The outage is declared by the caller, so a window script that forgets
  `--engine-outage` is not protected.** The mitigation is that the header says
  `declared outage: none` either way, so a receipt taken during an outage
  without the flag is legible afterwards; and gx10-1's receipt template takes
  the flag with the announcement (section 10). A detector would have to probe
  the other box's engine, which is a cross-box dependency inside the one tool
  that must work when the engine is down.
* **The nightly window is read from the source default `01:45-04:45`**, not
  from `BRAIN_NIGHTLY_WINDOW`. **Measured closed on gx10-1 today** (section
  3b: the registered cron is `45 1 * * *` and the last fire was 08:45:00Z), so
  the table is right on the box that matters as of 2026-10-14 — but the
  reading is a fact about that box at that moment and not a property of the
  tool. If the knob is ever set the row goes wrong and nothing here says so.
  The cheap fix, unbuilt: read the one named key with a non-executing parser,
  or better, read the REGISTERED cron out of the `jobs` table by name — which
  is the instrument gx10-1 used and is downstream of the knob rather than
  upstream of it. A `--jobs-table` arm would have to tell a registered job
  from the 713 dated one-shots beside it (section 3b), which is the reason it
  is a follow-up and not a line.
* **It knows nothing about `every_s` jobs**, which include model callers
  (`mind_predict` every 300 s, the appraiser every tick). They cannot be dodged
  by a 58-minute window, and the receipt stopping Tier A is already their
  outage; the tool is about the scheduled call that was **about to succeed**.
* **It does not reschedule anything.** It refuses, names the job and prints the
  earliest clean start. Moving a job's schedule is out of scope by the brief.

## 10. The receipt, and gx10-1

Receipt: section 11 below, taken with the tool consulted on itself.

Announced to gx10-1 with the new call shape, per brief step 5. gx10-1 takes
the script on its next receipt and records the first grid read made in anger;
its window script passes `--window-minutes <its guard>` and
`--engine-outage tier-a`, and a refusal there is the first time the mechanism
replaces the arithmetic it has done by hand three times in one day.

## 11. The gates

```
RECEIPT start 2026-10-14T21:55:06Z   end 2026-10-14T22:52:58Z
sum-of-exits 0 over 5 gates: lint 0 test 0 test-overlay 0 test-orders 0 test-clock 0
HEAD 922ea641  TREE a46a9c3b  dirty-lines-before 0  dirty-lines-after 0
8683 passed, 24 skipped, 2 deselected, 1 xfailed in 488.86s  (x3 orders: 488.69 / 487.27 / 491.03)
test-overlay 34 passed;  test-clock: the 5 known artefacts and nothing else at +30/+180/+400
nvrm-in-window 0, kernel-lines 2 in-window against 1,574 since boot
```

Unit `gates180`, on the union of 180, 177 and gx10-1's 176 (`34bb4c33`),
rebased with no conflict. **+61 against 179's 8,622, and it reconciles
exactly**: 36 (`test_job_grid.py`) + 13 (the receipt's grid arms) + 4
(`record_check`'s new reds) + 4 (177's loop arms) + 1 (177's promoted xfail,
2 -> 1 xfailed) + 3 (176's net on gx10-1's count).

**THE RECEIPT'S OWN HEADER CARRIES THE FIRST LIVE GRID READ, AND IT IS A
REFUSAL THAT WAS NOT TAKEN.** The window opened at 21:55:06Z with a
70-minute ceiling, so the 22:17Z briefing fire is inside it and `job_grid.py`
exited 95; gx10-2 declared no engine outage, so the header printed the whole
read and then:

```
grid: verdict NOTED (grid exit 95, no engine outage declared --
      the fire above is not this receipt's to kill)
```

The premise was checked rather than trusted: `briefing.py:1189` sends the
summary at `tier="a"`, gx10-1's engine, which this box's receipt does not
stop. A refusal there would have been exactly the false refusal
`--engine-outage` exists to prevent. gx10-1's reading of the same line, which
is the one worth keeping: the printed listing IS the finding and the
inaction is DECLARED — the opposite of a gate that prints a listing and runs
anyway.
