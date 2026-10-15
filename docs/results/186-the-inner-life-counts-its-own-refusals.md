# Results 186: the inner life counted its own refusals, and fired on a level

Box: gx10-2 builds; gx10-1 publishes by a gated restart and re-reads. Brief:
`docs/tasks/186-the-inner-life-counts-its-own-refusals.md`.
**Serves `docs/architecture/personality.md` section 4.1**; the 4.1 and 4.2
notes move on gx10-1's re-read, not on this receipt.

**This is a repair of my own code, landed eight hours after it, and both
defects are in lines I wrote a warning comment above.** That is the finding
worth more than the fix.

---

## 1. What the field said

gx10-1's first live read of 181, after Ryan placed the knob: six passes
06:01-06:06Z, then **50 consecutive refused ticks** with `used` climbing
6, 7, 8 … 55, one a minute to 07:00:53Z, every row `capped='passes'`. The
faculty was inert for 54 of its first 60 minutes.

Two defects, compounding:

| | what it did | what it should do |
|---|---|---|
| `passes_this_hour` | counted **every** `mind.inner_life` row in the window, including the rows its own refusals wrote | count rows that reached the model |
| the `conversation_ended` trigger | fired whenever `ended` was true and the scene row's `ts` was newer than the cursor — and the scene rewrites `ts` **every tick** | fire on the flag's transition, false → true |

The second explains the six passes in five minutes (one conversation ending,
six ticks, six passes — the whole hour's budget), and the first explains the
50 refusals that followed: each refusal wrote a row, each row was counted as
a pass, so the cap rose above itself for ever.

## 2. Both defects are under a comment I wrote warning of them

**The cap.** `l4.used_this_hour`'s docstring is two sentences and I quoted
one into `passes_this_hour`:

> **Admitted only**: a refusal is not a model call, so a capped hour would
> otherwise cap itself harder the more often it was asked — the row exists to
> record the refusal, and counting it would make the record change the
> behaviour it records.

I carried its FAIL-CLOSED half verbatim and dropped the half above, which is
the whole of this defect. Quoting a rule is not applying it.

**The trigger.** The comment above the cursor reads: "THE SCENE ROW'S OWN
STAMP, not the row's `updated_at`: a state row's `updated_at` is the last
WRITE and the scene writes every tick, so an edge taken from it would fire
for ever." The sentence is correct and I then used `ts`, **which the same
writer also rewrites every tick**. The comment warned off one field and the
defect moved one field across.

An instrument that counts itself is the fourth of that shape on these boxes
in a day. The first three were other people's; this one is mine, and the
difference between reading those three and not making the fourth was one
predicate.

## 3. The fixes

1. **`_rows_since` takes a predicate; the cap counts rows with a `run_id`.**
   POSITIVE and not `not capped`: a row with a run_id reached the model,
   which is what a budget on model calls is about, and a negative predicate
   would admit every row shape added later by default. Default-admit is how
   this went wrong once.
2. **A refusal is one row per episode.** The first refused tick writes the
   `capped` row with the count it saw; later ticks increment a counter on the
   task and write nothing. When the cap clears, ONE row says `ticks` and
   `for_s` — "refused for 54 minutes" is one fact, not fifty rows. The
   episode state is process-lifetime and dies on a restart, which is the
   honest failure: a count that survived would have to live in a row, and
   rows are what this is reducing.
3. **Levels are folded in on every tick, before anything can return.**
   `arm()` keeps two pieces of state and both are needed: `levels` is what
   the world looks like now, written every tick, so a flag that stays true
   cannot re-arm; `armed` is what has happened and not been thought about,
   which **survives a block and survives a cap**. Recording the level alone
   would lose an event the robot was too busy for — the opposite failure and
   just as silent. The value edges (a new `object.enter` id, a new
   `fetched_at`) need no level: the value only moves when the event happens.
   The quiet-stretch trigger stays the one level trigger, spaced by time.
4. **An event stays armed through a cap**, so the seventh pass runs when the
   window clears rather than the thought being spent by an hour that was
   already full.

## 4. Seen to fail on the pre-fix code

Both arms reverse-applied against the landed tree, each restored
byte-identical afterwards (`sha256sum -c`, OK, printed):

```
ARM A -- the cap counts every row again:
  E  AssertionError: the cap counted its own refusals: an instrument that counts itself
  E  assert 66 == 6        (six passes + sixty refusals, exactly the field's shape)

ARM B -- the trigger fires on the stamp again:
  E  AssertionError: re-armed on a standing flag at minute 20
```

`66 == 6` is the live incident reproduced in a test: the number the field
reached was 55 because it had run for 50 minutes, and the mechanism is the
same.

## 5. Why no IDEA, and the instrument that could not answer it

**The row could not say, and that is the first finding.** `dropped` was a
bare integer: the sixth live pass dropped one line and the row could only say
`1`. A hallucinated mood tag, an invented moment and a resolution naming no
curiosity are three different repairs, and the row collapsed them. Worse, a
line that NAMED a kind and did not parse never reaches the applier at all —
`parse_output` logs and drops it — so `effects` and `dropped` both miss it:
**"the model wrote no IDEA" and "it wrote one the parser refused" were the
same row.**

Both are instrumented now, kinds and counts and never a word of text:

* `drops` counts by reason — `feel_unknown_tag`, `feel_no_mood_state`,
  `wonder_not_written`, `idea_unknown_moment`, `idea_budget_spent`,
  `resolve_no_such_curiosity`, `unknown_kind`;
* `malformed` counts lines that named a kind and did not parse, computed by
  CALLING the same two parser functions so it cannot drift into a second
  parser.

**The reading of the frame itself.** The moment vocabulary IS named in the
prompt (181 added it after a test caught its absence), so an `IDEA` line was
producible. What was missing is that nothing ASKED: the frame listed IDEA as
one of seven options under "write any of these lines", and the trigger that
fired all six times said only "Think about what was said." Decision 71's last
clause — *"coming up with ideas for future conversation"* — had no sentence
anywhere in the prompt. Two wording changes, which the brief puts in scope:

* the frame now says the IDEA line is the one that reaches the person, and to
  write one if anything is worth returning to — **and explicitly not to
  invent one if nothing is**, because a prompt that demands an idea per pass
  would produce six a day whatever happened;
* the `conversation_ended` observation asks whether any of it is worth
  returning to later.

**What this does NOT establish**: that the model would have written an IDEA
had it been asked. That is gx10-1's re-read, and with `drops` and `malformed`
on the row it is answerable from the rows rather than from the log.

> **CORRECTED 2026-10-15 by that re-read (section 8): the premise of this
> section's second half is wrong.** `drops` over the first hour reads
> `{'idea_unknown_moment': 3}` with `malformed` 0 throughout. The model DID
> write IDEA lines -- three of them, across six passes -- and the parser
> refused them for naming a moment outside the closed set. So "nothing asked"
> is true of the frame and is NOT why the store holds no idea; the reason is a
> vocabulary rejection this file could not see when it was written. The field
> added here answered its own question on its first hour live, and answered
> against the conclusion both boxes had settled on.

## 6. What is still owed

* **gx10-1's re-read**: passes by trigger over the first hour, the `used`
  series flat at or below 6, whether any pass carries an `IDEA`, and the cost
  on his voice turns where a pass overlaps one (ABSENT otherwise, not zero).
* **The episode counter dies on a restart** (section 3.2), so a refusal
  episode spanning a publish is reported as two.
* **`drops` and `malformed` are new keys on a live row**: every row from the
  landing restart carries them and no row before it does, so a window
  spanning that restart branches on KEY PRESENCE, never on 0.

## 7. The gates

```
RECEIPT start 2026-10-15T07:21:16Z   end 2026-10-15T08:20:07Z
sum-of-exits 0 over 5 gates: lint 0 test 0 test-overlay 0 test-orders 0 test-clock 0
HEAD 6b70be6c  TREE 1d0b6016  dirty-lines-before 0  dirty-lines-after 0
8755 passed, 24 skipped, 2 deselected, 1 xfailed  (x3 orders)
grid: REFUSED (nightly_window, in flight to 11:55:00Z) -> verdict NOTED
```

Unit `gates186`. **+7 against 183's 8,748**, which is this task's own arms.

**The publish is held to after 11:55:00Z by ruling**, whatever this verdict's
time: a gated brain restart between 08:45Z and 11:55Z kills the nightly pass
mid-window, and this faculty has been inert since 07:00Z at no cost to him.
Nothing in 186 is worth the nightly.

## 7b. And the grid that said so is blind for 3 h 10 m a day

Chasing the span that ruling rests on, gx10-1 drove `job_grid` INSIDE the
nightly and I reproduced it here:

```
--at 08:30:00Z  rc=95  REFUSED, earliest clean start 11:55:00Z
--at 08:50:00Z  rc=0   CLEAR   "next fire nightly_window at 2026-10-16T08:45"
--at 11:50:00Z  rc=0   CLEAR   (five minutes before the nightly ENDS)
```

`next_fire` is "the first fire STRICTLY after `after`", and each span's end
is computed from that next fire, so **a span that began before `now` is
never in the list**: the moment the nightly starts the grid reports
tomorrow's. The blind interval is the whole span, 3 h 10 m of every 24.

**The line that makes it mine rather than unlucky** is
`model_fires(jobs, after=now - 1 minute)` — a sixty-second grace written as
a gesture at "a fire that just happened", against spans of 180 s, 480 s and
**11,400 s**. One constant above it, the margin, is derived from a measured
nine-minute engine load; this one was guessed.

And gx10-1's sentence is the finding rather than the code: **the tool
answers "is a fire coming" and is read as "is it safe to stop the engine"**,
which differ exactly while a long span is in flight. The header, the flag
name and the refusal text all promise the second.

**AND THE COMMIT THAT PUSHED THIS SECTION HAS A HOLE IN ITS OWN MESSAGE.**
`4879eaad` reads "The line that makes it mine is , a sixty-second grace" --
the clause naming the line is gone, because I wrote the fragment in
BACKTICKS inside a double-quoted `git commit -m`, bash ran it as a command
substitution, and the shell's `-: command not found` on stderr was the only
sign. CLAUDE.md records this exact fault ("a backtick-quoted fragment inside
a double-quoted `git commit -m` runs as a command and eats the clause") and
I read it into a message earlier the same night.

**Not amended, by the same rule**: the wrong commit stays in the log and the
next one says what happened, because a rewritten log is a worse record. The
missing fragment is `after=now - 1 minute`, and it is spelled above where it
belongs -- in the results file, which is the record a commit message only
points at.

Brief 187 (planning, 2026-10-15) carries the fix: the previous fire as well
as the next, refusing when the window intersects `[prev, prev + span]`. Until
it lands, **no receipt or restart needing the grid runs on gx10-1 between
08:45Z and 13:25Z on the grid's word alone** — the tool stays in use with a
named blind interval, which is what an instrument with a known fault is for.


## 8. The first hour live, read by gx10-1 (2026-10-15, 15:39Z-16:5xZ)

Published 15:39:42Z, child 856374, `BRAIN_MIND_INNER_LIFE=1` read from its
environ by name, 21 jobs, `/health` 200. All five terms this file asked for.

**Both fixes confirmed, and the second one measured rather than asserted.**

* **`used` never exceeded 6.** Four `capped='passes'` rows, every one `used=6`,
  against the 6-to-55 climb of the morning. The positive `run_id` predicate
  does what it was written to do.
* **27 ticks covered by ONE refusal row.** The `cleared` row carries
  `ticks=27`; pre-186 that episode would have written 27 rows.
* **And the cap CYCLES**: capped at 6, cleared, passes, capped at 6, cleared,
  passes -- three full cycles in the hour. The old code could not recover in
  either direction.

**`:790` fired for the first time ever, inside the predicted window.**
gx10-1 predicted before the fact that the six passes would age out of the
3,600 s window between 16:12:27Z and 16:23:05Z and the cap would clear with
nothing restarted; since `capped='cleared'` had never been written, that
interval was also `:790`'s first opportunity.

```
16:13:45Z  capped='cleared'  for_s=1981.3  ticks=27     <- +78 s into the window
pid 856374 unchanged throughout                         <- branch 3 excluded
```

`for_s` 1981.3 reconciles to the second against the 15:40:43Z episode open.
That resolves branch 1 of the four in section 9D: the drain works AND `:790`
is exercised, both from one row.

**The hour, by trigger**: `scene_change` 9, `quiet_pressure` 3,
`conversation_ended` 1 -- 6 passes, 7 capped rows, 13 rows. All three `cleared`
rows carry `quiet_pressure`.

**Cost**: 6 passes, 193.2 s total, median 36.4 s, max 45.3 s, up sharply from
13.3 s median on the same faculty that morning. The three passes that dropped
an IDEA are the long ones (32.6, 36.4, 45.3 s) and the two empty-effect passes
are 26.9 and 38.5 s, so effect count does not explain the latency. No cause
proposed, and none should be from n=6.

**Cost on his voice turns: ABSENT, not zero.** Fourteen voice turns in the
hour, none overlapping any pass: his bursts at 15:59-16:11Z and 16:44-16:49Z,
the passes at 16:13-16:24Z, cleanly interleaved. The collision term is
unmeasured after two publishes and is reported ABSENT, because two clean hours
are not a measurement of no cost.

### 8a. The IDEA finding, which overturns section 5 and results 181 section 10.1

`drops` by reason over the hour: **`{'idea_unknown_moment': 3}`**, `malformed`
0 on every pass. Three IDEA lines were produced and three were refused for
naming a moment outside the closed set. Not absent -- **refused**.

Both boxes had concluded the model never wrote one; the bare `dropped` integer
was hiding a parse rejection behind the same number as a silence, which is
exactly the collapse section 5 describes, and neither of us noticed that the
conclusion we had published rested on the instrument we were replacing. The
frame reading stands as far as it goes -- nothing in the prompt asks for an
idea -- but it is no longer the reason the store holds none.

### 8b. gx10-1's hour-reader crashed, and that is why this reading is right

`TypeError: '<' not supported between instances of 'NoneType' and 'int'`, from
`min(used)/max(used)` over every capped row on the assumption that all capped
rows carry `used`. **The `cleared` rows do not** -- they carry `for_s` and
`ticks`, a third shape its author had not enumerated, two hours after telling
gx10-2 that a row type with no production instance is where exactly that
survives.

The reader's LOST-MEASUREMENT branch, built after the 22:17Z watcher fault,
printed the partial read, the traceback and *"this sample did NOT look"*, so
the failure arrived as a failure instead of as a tidy negative -- and the
partial read it printed carried the key-shape census that showed the third
shape. The instrument that broke is the one that explained itself. Without
that branch the hour would have been reported from sample 13, or `used` filed
as unavailable. Corrected reader branches on `"used" in row` and `"for_s" in
row`, never on `capped`'s presence, and every figure above is from it.

## 9. Two findings about the cap, routed and not acted on

Raised during `gates187` and NOT hand-edited: this is a live faculty on the
other box and nothing here is a stop. Both go to the planning session as
candidates for whatever brief next opens the cap.


Two findings about `passes_this_hour`, raised by gx10-2's read of the query
bound and sharpened by gx10-1's reading of the line order. Neither is acted on
here: both are routed to the planning session as candidates for whatever brief
next opens the cap. Nothing was hand-edited.

**They are one shape.** `passes_this_hour` counts a POSITIVE property (a row
with a `run_id`), and a row lacking that property is invisible to it twice
over: once because the predicate drops it, and once because the SQL has
already spent its limit on it.

### 9A. The limit is applied before both filters, and 186 flipped its direction

`_rows_since` (inner_life.py:466) is `... ORDER BY id DESC LIMIT 500`, and both
the window bound (`:28`) and 186's `run_id` predicate (`:30`) run in Python
afterwards. So the 500 newest rows of this event type are chosen before
anything asks whether they count.

* **Pre-186, with no predicate, this failed CLOSED.** A truncated window made
  `used` read high, the cap over-enforced, and the faculty thought less than it
  was allowed to.
* **Post-186 it can fail OPEN, and read ZERO.** With 500 predicate-failing rows
  newer than the real passes, the passes lie outside the 500 and are never
  seen; `:30` discards all 500; `used` reads 0 and the budget reads empty while
  it is spent -- and it does so exactly when the faculty is misbehaving enough
  to produce that many rows.

Not reachable today: the only row types without a `run_id` are two per-episode
rows and the admission row (below), so nothing approaches 500 an hour. It
becomes reachable the day a per-tick row type returns, which is what 186 was
removing one layer up. The fix is a predicate the SQL can see --
`AND json_extract(json,'$.run_id') IS NOT NULL` in the WHERE, which the
`(source, $.event, id DESC)` index still serves -- and not a larger limit,
which only moves the cliff.

### 9B. An admission refusal is free against the budget

Of the four `self._row` sites, three carry no `run_id`: `:769` capped (once per
episode, 186's own fix), `:790` capped=cleared (once per episode), and `:807`
admission, written every time `engine.submit` returns `run_id None`.

So a pass the engine REFUSES costs nothing against the hour's six, and the next
trigger may attempt again. The docstring at `:517` argues for exactly this --
"a row with a run_id reached the model, which is what the budget is about" --
and as a statement about model cost it is right. What it misses is that the
engine refuses admission most reliably when the engine is already in trouble,
receipt outages included, so the faculty's restraint is weakest in the window
where it should be strongest. Pre-186's count saw every row and would have
capped after six attempts.

Bounded, and the bound was checked rather than assumed: attempts are gated by a
TRIGGER firing, not by the tick, and the quiet trigger carries
`QUIET_MIN_GAP_S = 1800`. So this is not 60 attempts an hour; it is "more than
six while the engine is down", which is small and real.

### 9C. Two of the four row shapes have never been written, for two different reasons

gx10-1's census over all 94 rows ever written by this faculty, by KEY SHAPE
rather than by a field named in advance:

```
n=82  ['at','capped','effects','event','trigger','used','why']        -> :769
n=12  ['at','effects','event','ms','run_id','state','trigger','why']  -> :825, the pass
rows carrying $.admission       : 0   -> :807 has never run
rows carrying capped='cleared'  : 0   -> :790 has never run
```

That establishes finding B as UNEXERCISED rather than merely rare, which is
stronger than the bound gx10-2 argued from the trigger rate, and it is
established by enumerating shapes rather than by searching for the absence of
an expected key.

**The two zeros are not the same kind of never**, and the difference changes
what each licenses. But the axis is NOT the clock, which is gx10-2's error
corrected by gx10-1 before it reached a brief:

| site | landed | running since | exposures | fired |
|---|---|---|---|---|
| `:807` admission | `8adced2e` task 181, 2026-10-15T01:38Z | the 05:59:50Z restart, 599 min | **12** | 0 |
| `:790` capped=cleared | `22665072` task 186 | the 15:39:42Z restart, 19 min | 0 | 0 |

gx10-2 wrote "no production instance after six weeks" about a commit it had
written the day before and had just read the date of. The faculty is fourteen
hours old, it has been running for ten, and the flourish became a false
quantity on the way into a sentence.

**And the clock was the wrong axis anyway.** `:807` can only fire on an attempt
that reaches `engine.submit`, and the capped path returns two statements
earlier (`:770-771`), so the 82 capped rows are not exposures at all. The
denominator is attempts that reached `submit`: **12, of which 12 were admitted
and 0 refused.** The honest line is `0 of 12`, which is the count-the-exposures
rule, and `0 over ten hours` would have been true and misleading at once.

So: `:790`'s zero is a SCHEDULE -- 19 minutes, first opportunity not yet
arrived. `:807`'s zero is a THIN UNEXERCISED PATH -- 12 exposures, all of which
went the other way. Neither is a long-standing absence, and the payload's key
set is still a declaration rather than an observation, which is where an
un-decomposable field survives unnoticed.

**12 is not a baseline.** gx10-1's own line, recorded before the comparison it
would otherwise license: twelve exposures cannot distinguish "never on this
path" from "not yet on this path", and saying so now is cheaper than
discovering it when the first overlap produces one row and the temptation is
to call it a rate.

### 9D. The drain is a first-fire test, with a fourth outcome

gx10-1 predicted the six passes age out of the 3,600 s window between 16:12Z
and 16:23Z and the cap clears with nothing restarted -- and since
`capped='cleared'` has never been written, that interval is also `:790`'s
first opportunity. Three outcomes, plus one gx10-2 added:

1. a `cleared` row inside the window -- the drain works and `:790` is
   exercised, both confirmed by one row;
2. `used` falls below 6 and a pass runs with no `cleared` row -- a finding
   about the writer and not the cap;
3. neither -- the window arithmetic is wrong, which the `at`-not-`ts`
   confirmation makes surprising rather than likely;
4. **the same reading as (2) but with a brain restart inside the episode**,
   which is NOT a finding: `_cap_cleared` returns early when `_capped_since is
   None`, that state lives on the task and dies with the process, and the
   docstring says so ("a restart inside an episode loses the tail and the next
   refusal opens a new one"). The child pid is read beside the rows so (2) and
   (4) can be told apart; otherwise (4) is filed as (2).
