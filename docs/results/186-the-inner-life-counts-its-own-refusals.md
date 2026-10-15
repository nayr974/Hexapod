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
