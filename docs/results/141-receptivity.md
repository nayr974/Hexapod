# Results 141: receptivity (G1) — the `welcome` term, and the posteriors that feed it

**Box:** gx10-2 (builds). **Brief:** `docs/tasks/141-receptivity.md`.
**Written:** 2026-10-06 by the gx10-2 session.
**Commits:** commit 1 `783a6a2c`; commit 2 — the hash at the end of this file.

---

## 0. What changes in the room, in plain words

> **THE KNOB'S WINDOW, NOT A PRESENT TENSE — SWEPT 2026-10-09T19:07:24Z.** This paragraph
> read "`BRAIN_SOCIAL_MOMENT=0` on the robot since 2026-10-06T03:24:17.528Z" and
> that stopped being true twice. The knob went to **1 at 2026-10-08T08:04:14.606Z**
> (brief 146's re-arm, gx10-1's box) and back to **0 at 2026-10-09T16:13:15Z**, as
> half of the head-tracking mitigation — the other half being `BRAIN_GAZE_POLICY`,
> whose `1` installs an Explore boot policy and waits to be told a name, the
> opposite of what it sounds like. So everything this file describes was LIVE for
> **32 h 9 min** and is inert again now. A window with two stamps cannot go stale
> the way a present tense can, which is why it is written as one (the argv-sweep
> rule: a results file is a claim about a live system).
>
> **INERT AGAIN AS OF 16:13:15Z, AND IT RAN FOR THIRTY-TWO HOURS BEFORE THAT.**
> With the knob at 0 `MomentTask` is not constructed, `tick` does not run, and the
> scorer this task wired into it does not write a row — which is the state now and
> was the state when this file was written. What is new is that it is no longer the
> state for the whole interval in between.
> **The scorer ran: `scored` 164 over that window against `answered` 270** (gx10-1,
> results 146 §4.7), which is this task's own discriminator answering that commit
> 2 did not fail silently. No person reached the thirty-outcome threshold: the
> `plainer` count is 0. **No person will reach the thirty-outcome threshold until the knob is
> re-armed**, because the knob gates the only writer of the rows the posterior reads.
> This section describes what happens on the first day after the re-arm, and the
> re-arm waits on gx10-1's items: the animation hand-back seam, the stale/phantom
> Follow, 145's body-side speed cap, and RYAN-DECISIONS 46. Everything below the
> line is therefore a prediction with its mechanism, and section 3a's numbers are a
> simulation; the live read is owed at the re-arm and is named in that step line.
>
> Written here rather than left to a reader because a results file is a claim about a
> live system and the system changed under this one between the receipt and the push
> (the argv-sweep rule).


Before this task the robot's social gate compared the drive behind a want against
the cost of the act, and design 3.6's third term — `welcome`, "how well does this
person receive this" — **was never computed at all**. Commit 1 made the robot draw
it, from one shared Beta(4, 4) for everybody, so the robot became sometimes bolder
and sometimes shyer with the same drive, and no bolder or shyer about one person
than another. Commit 2 gives it a memory: after thirty recorded outcomes about one
person, the draw comes from **that person's own** posterior.

So, standing in the room with it:

- **Nothing changes for a stranger, or for anybody in their first thirty outcomes.**
  The shared prior's mean is 0.5, and at 0.5 the whole comparison reduces to exactly
  the arithmetic the robot used before commit 1. This is why the change is safe to
  land on an armed robot, and it is also the design's intent: strangers may start
  conversations (RYAN-DECISIONS 26.3).
- **For somebody the robot has approached thirty times and who kept walking away,
  it approaches about HALF as often, and it almost stops initiating altogether.**
  Measured, not asserted (§3a, 40 paired simulated hours per condition): acts at
  rungs 0–2 fall **15.98 → 8.10 an hour (×0.507)**, and the initiations proper, at
  rungs 2 and 3, fall **8.00 → 0.125 an hour (×0.016)**. The cheap glance survives;
  the "come over and express something" act is what goes. Not never, either — the
  exploration budget stays, which is what the 0.125 is.
- **For somebody who stays with it, it approaches only a LITTLE more — and most of
  even that is certainty rather than warmth.** 15.98 → 16.80 an hour (×1.052), and
  the control (thirty outcomes split evenly, whose posterior mean is exactly the
  prior's 0.5) reads ×1.044 on its own. So of the +5.2 %, about +4.4 points is the
  posterior being NARROWER rather than higher. **Learning is much stronger downward
  than upward**, which is Ryan's "learns downward from 'not now'" falling out of the
  arithmetic rather than being built in.
- **It never learns to ignore somebody who looks at it.** A low posterior makes an
  ANSWER plainer — rung 1 (a look plus an expression) falls back to rung 0 (a bare
  look) — and never refuses one. Design section 4 makes reciprocity foundational,
  and a refusal would also starve the very posterior that produced it: a person
  never answered writes no outcome rows, so the counts would freeze for ever at the
  reading that caused the silence.
- **The two things it learns are kept apart.** "Does he mind being answered" and
  "does he mind being approached" are different questions about different acts
  (design 3.4, HRI 8). Thirty warm answers do not make the robot bolder about
  interrupting; that is the one inference the design refuses, and it is pinned by a
  test with a person whose two posteriors disagree.
- **A month of silence undoes it.** Each night every count is multiplied by 0.9,
  `rows` included, so a posterior nobody feeds falls back below the thirty-row
  threshold and the shared prior answers again. The discount is applied to the
  counts and never to the prior, so a long-quiet posterior drifts back toward
  Beta(4, 4) and not toward nothing.
- **It is a person's own record.** The counts live at
  `mind.people.people.<key>.receptivity.<kind>`, inside the record `people` keeps,
  so the wipe that takes a person takes what the robot learned about them. A record
  of how somebody receives the robot is as much theirs as their name.

No new knob. It rides `BRAIN_SOCIAL_MOMENT`, already armed, and goes live on
gx10-1's next brain restart (RYAN-DECISIONS 41, no staged arming).

---

## 1. Commit 1 (`783a6a2c`): the term nothing had ever drawn

Recorded here because the brief's own premise was wrong and the correction is the
result. The brief said "point the draw at the posterior"; **there was no draw.**
Read before building:

| what the design says | what the tree did |
|---|---|
| `benefit = drive x (1 + gain) x welcome` | `act_p` compared against `cost x penalty` |
| `intrude = cost x penalty x (1 - welcome)` | not computed |
| "ONE draw per (person, rung) per episode" | `grep betavariate` over `brain/` and `mind/` — empty |
| `PRIOR_ALPHA` / `PRIOR_BETA` | reported in `describe()`, read nowhere else |
| `_drawn` | recorded acts PERFORMED, not draws |

`welcome` was the **sixth** piece of this phase found declared and unwired, after
`l4.words`, the whole social stack, `pressure=0.0`, the availability penalty and
told_silent. Planning ruled (b): build the term and feed it, two commits, one
receipt.

What commit 1 landed:

- `Gate._welcome_for(who, rung, episode)` — one draw per `(who, rung, episode)`,
  cached, from `self._rng.betavariate(alpha, beta)`. A draw per candidate would let
  a person's welcome be re-rolled until it said yes, which is the opposite of
  learning; a draw per tick would do the same more slowly.
- `benefit = act_p * welcome` against `intrude = floor * (1.0 - welcome)`, which is
  3.6 as written. **At the prior's mean the decision is unchanged**: with
  `w = 0.5`, `benefit > intrude` reduces to `act_p > floor` exactly, so the only
  change commit 1 made to the robot's behaviour was the draw's variance.
- `_drawn` renamed `_acted`, because it recorded acts and not draws. One name, one
  meaning.
- With `rng=None` the mean is used rather than a draw, so every test that builds a
  gate without an rng sees today's arithmetic exactly, and a sequence that wants to
  see the variance passes a seeded `random.Random`.

**My own fault inside it:** the first version incremented `self.draws` in the
welcome draw, so one counter meant acts *and* draws and a `NO_DAILY_CAP` test
asserting 30 read 60. Removed; `len(self._welcome)` reports draws under their own
name in `describe()`.

The simulated hour after commit 1 is `bench/141/simulate_hour-after-141-commit1.json`.

---

## 2. Commit 2: five things that were unwired, found while wiring one

The brief named one consumer to point at the posterior. Reading for that consumer
found that **the posterior could not have had a single row to read**, for four
independent reasons, each of which was live on both boxes. The fifth would have
been mine.

### 2.1 `Bid.score` had NO production caller

`_pending` was appended to in `Answerer.answer` (`bid.py:293`) and read only by
`Answerer.score`, and `grep -rn "\.score(" brain/src mind/src` returned **nothing
outside its own definition**. The acts went onto the pending list and the window
closed on a list nobody read, so **`social.outcome` has never been written in
production**, however long the robot has run. Both posteriors were fed by nothing.

**gx10-1 checked it against the live store and the denominator is the better half of
the claim:** `social.outcome` is **0 rows all-time** against **21,438** other
`social.*` rows — gaze_policy 11,740, act 3,707, l4 2,706, submit 1,869, opening
799, initiate 542, openness 40, focus 35 — with `.score(` at 0 call sites. I had the
writer's source, which is what CLAUDE.md requires for a "no writer" claim; a census
with a live denominator beside it is what tells that claim from a key nobody has
written yet, and gx10-1 also grepped its four published documents for readings that
rested on the structural zero and found none.

Fixed in `MomentTask.tick`, after the answers and the initiations, so an act made
this tick is never scored in the same tick: its window has not closed, and scoring
it then would read the level at the instant of the act, which is the EDGE this
design deliberately does not score (plan C2's own mutant).

### 2.2 `initiate` registered nothing pending

Even with a caller, `Answerer.initiate` wrote its act row and appended **nothing**
to `_pending`. So "does he mind being approached" — the one question the initiate
path exists to learn the answer to — had no evidence by construction.

### 2.3 `outcome_row` stamped the literal `ANSWERED` on every row

`bid.py:160` was `"posterior": rows.POSTERIOR_ANSWERED`, a literal. The INITIATED
posterior could not have had a row whatever else was fixed. This is `pressure=0.0`
(139.1) in one key of one row: **a literal where a designed quantity belongs.**

`posterior` is now a REQUIRED keyword with no default and is validated against the
kinds, because a default would let a new caller mislabel an initiation as an answer
silently, and that row would teach the wrong posterior.

### 2.4 `Gate._welcome_params` was `del who, rung`

Commit 1's own placeholder, as its docstring said. Now reads
`receptivity.posterior(store, who, KIND_INITIATED, context=f"rung{rung}")` —
**INITIATED and never ANSWERED, because this gate only ever decides initiations.**

### 2.5 The two vocabularies: the write that would silently never have landed

`mind.people`'s records are keyed by `slug(name)` (`ryan`). The social layer's
`who` is a ROSTER KEY (`id:Ryan`). `write_counts` refuses to mint a record, so
**every write would have returned False and the only sign would have been
`written: 0` beside a happy `folded`** — a convincing zero of exactly the shape
CLAUDE.md records twice (eleven invented keys; a suffix join that read 0 of 521).

The mapping is the `entities` table and nothing else. `people.record_key_for`
(new, beside its sibling `roster_keys_for`) does that lookup in the other
direction, and `receptivity.record_key` is the **one seam** both the reader
(`posterior`) and the writer (`write_counts`) come through, because a reader and a
writer that resolve a key two ways is the oldest fault in this repo's list.

The discriminating fixture is a label that is NOT the key's suffix: `id:Ryan`
labelled "Ryan Rondeau" resolves to `ryan rondeau`, where `key.split(":", 1)[1]
.lower()` gives `ryan` and `slug(key)` gives `id ryan`. The tidy case (`id:Ryan`
labelled "Ryan") is where a wrong resolver and a right one **agree**, which is why
it is not the only fixture.

---

## 3. The engineering choices, and why (all mine, per the brief)

| choice | why |
|---|---|
| **The fold reads `social.outcome` only** — not `social.act`, not `social.initiate` | An act row says the robot did something and carries no verdict, so folding it would count the robot's own activity as evidence about the person — `update`'s reason for ignoring a neutral, one row type up. A `social.initiate` row says the gate was ASKED and what it decided; a refusal is the robot's decision, not the person's response, and learning from it would be a posterior that confirms itself. |
| **A cursor by ROW ID, in its own `state` row (`mind.receptivity`)** | `update` ADDS, and the nightly window catches up after a day the brain was down, so a fold that re-read a night would count it twice. A row id is in nobody's clock; a `ts` window would put this reader in the ledger writer's clock domain, which is the crossing 139.3 paid for. The cursor is NOT a field of a person's record: it is a fact about this reader's progress, and putting it in one person's record would make a wipe of that person rewind the fold for everyone. |
| **The cursor moves past rows no posterior took** | A row with no identity behind it will not grow one, and leaving the cursor behind it would make every later night re-read it for ever. |
| **The read is on the `event` column** (migration 0016 indexes `json_extract(json,'$.event')`) | The `social` source is dominated by `social.moment` ticks, so a capped scan would return a page of ticks and whatever outcomes happened to fall in it — `store.py:80-83`'s measured 94 percent. **The plan was read, not assumed**, from the application's own SQL through the same driver with bound parameters: `SEARCH ledger USING INDEX ledger_source_event_id (source=? AND <expr>=? AND id>?)`, so all three terms of the fold's `where` — source, event and the cursor — are served by that index. A dry run with a shorter select list once read `SCAN` where the application gets `SEARCH` (CLAUDE.md), which is why this is the application's own. |
| **Paged (`PAGE=500`, `MAX_PAGES=40`)** rather than one blind `limit` | A blind limit silently drops the oldest rows, which is 139.2b's count cap starving the mechanism it was meant to bound. |
| **The nightly discounts FIRST and folds SECOND** | The opposite of the obvious order. The day's own outcomes should count at full weight; folding before discounting would shrink them on the night they arrived. |
| **Order 97, no `deps`** | Beside `rhythm_fold`'s 98, the other deterministic fold, and after `people`'s 50, which mints the records this writes into. A hard dependency would make a model faculty's failure cost this deterministic fold for the night, and the fold is correct in any order anyway: `write_counts` refuses to mint, and a person minted later simply keeps no counts until the next night. |
| **`WELCOME_PLAIN_BELOW = 0.40`** | A two-thirds majority of negatives over the threshold's own 30 rows: 10 wins/20 losses reads 0.368 and fires, 12/18 reads 0.421 and does not, 15/15 reads 0.452 and does not. It takes a settled pattern, not a bad evening. Pinned by a test, because a threshold nothing asserts is a number somebody will round. |
| **The plain demotion is SKIPPED where the policy is already `follow`** | `rung_for` declines a glance at somebody the head is already following, because the person cannot see it. Demoting into that case would turn a plainer answer into NO answer, which is the refusal the rule exists not to make. |
| **The kinds and verdicts are spelled in BOTH packages and held equal by a test** | `mind` cannot import `brain` — the dependency runs the other way — so `brain/social/rows.py` imports `KIND_ANSWERED`/`KIND_INITIATED` from `mind.receptivity` (that direction is legal and already exists, `mind_loop/route_effects.py`), while `SOCIAL_SOURCE`, `OUTCOME_EVENT` and the three verdicts are declared in `mind` and asserted equal to `brain`'s in both directions. `brain/row_keys.py` and `perception/row_keys.py` are the same pair held the same way, and `mind/agenda.py:66` already holds `OPENING_KINDS` against `brain/social/rows.py` by a test for this exact reason, so this follows the house pattern rather than inventing one. 141 deleted `RUNG_MAX_BUILT` for being that shape unasserted. |
| **A forgotten person is enforced by the record's ABSENCE, not by a second tombstone check** | `forget` pops the whole record, so `write_counts`'s refusal to mint is already the refusal. One point of enforcement. |

### The brief's "discount under the clock shift"

**The module is clock-insulated by construction, so there is nothing for the clock
shift to find, and that is itself the result.** The discount is a multiply per
night, not a half-life against a stamp; the fold's cursor is a row id; `time.time()`
appears exactly once in the module, in `nightly`, and only to stamp the cursor row.
`time.monotonic` does not appear. A test asserts those two facts about the source
**and** folds the same rows with the wall 400 days on for identical counts, so it
goes red the day somebody gives the discount a half-life or the fold a `ts` window
— which is the shape that is green offline and absent in the field.

---

## 3a. The simulated hour, twice: once blind, once seeing

**The pre-registered re-run moved nothing, and could not have.**
`bench/136/simulate_hour.py` re-run on commit 2's tree produced a summary
**byte-identical** to commit 1's (`bench/141/simulate_hour-after-141-commit1.json`
against `-commit2.json`, compared as parsed JSON). That is the right answer to "does
the posterior path change the arithmetic at the prior" — it does not, which is the
claim that makes this safe on an armed robot — **and it is blind to the posterior
path by construction**: that harness builds a fresh empty store per hour, so every
person in it resolves to no record and reads the shared prior. A reading that cannot
move is not evidence that nothing moved.

So `bench/141/simulate_hour_learned.py` runs the same hour with the store SEEDED,
through `people.new_record`, a real `entities` row and `receptivity.update` /
`write_counts` — and it reads the seeding back and refuses to run an arm whose
posterior still equals the prior, because a `write_counts` that silently declined
would leave the arm measuring the prior under the LEARNED label, which is where a
wrong arm and a right one agree.

**POST HOC. It reports no band and replaces no reading.** Task 136's bands were
pre-registered at 637d47aa before the gate existed; this arm was written after, to
answer one question for §0. Paired and interleaved, identical seed per pair, 40 hours
per condition, one-sided sign test over the pairs (136's own statistic).

| arm | posterior | acts rungs 0–2 /h, prior → learned | ratio | initiations rungs 2–3 /h | sign test |
|---|---|---|---|---|---|
| `cold_30_negative` | Beta(4, 34), mean 0.105, sd 0.049 | 15.98 → **8.10** | **0.507** | 8.00 → **0.125** | 40 of 40 pairs fewer, p = 9.1e-13 |
| `warm_30_positive` | Beta(34, 4), mean 0.895, sd 0.049 | 15.98 → 16.80 | 1.052 | 8.00 → 9.80 | 0 of 40 fewer (19 tied) |
| `even_15_15` **(control)** | Beta(19, 19), mean **0.500**, sd 0.080 | 15.98 → 16.68 | 1.044 | 8.00 → 9.33 | 0 of 40 fewer (21 tied) |

Three things the control earns that the two treatment arms alone could not say:

1. **The upward direction is almost all CONCENTRATION, not mean.** The control's mean
   is exactly the prior's 0.5 and it still reads ×1.044, because the gate's refusals
   come from LOW draws and a tighter Beta makes them rarer (sd 0.080 against the
   prior's 0.167). The warm arm's ×1.052 is therefore about +0.8 points of mean on
   top of +4.4 points of certainty. An arm set that looked only at cold and warm
   would have reported a symmetric ±5 % learner, and the asymmetry is the finding.
2. **The downward direction is the mean, and it is large.** ×0.507 overall and
   ×0.016 on the initiations, far outside anything the concentration explains.
3. **The thing that disappears is the costly act, not the cheap one.** Rung 0 and 1
   survive at a lower rate; rungs 2 and 3 all but stop. That is design 3.6 working as
   written — `intrude = cost x penalty x (1 - welcome)` scales the refusal by the
   rung's cost — and it is the behaviour to want: the robot keeps looking at somebody
   it has learned to leave alone, and stops walking up to them.

One additive, defaulted-off change to the 136 harness made this possible
(`seed_store=None`, passed through `one_hour`); with it unset every band of that
harness reads exactly as before, which the byte-identical summary above is the proof
of.

---

## 4. Tests: 30 in `tests/rules/test_receptivity.py`, and 10 reverse-apply arms

Every fixture is built by calling the writer: the outcome rows come from
`Answerer.initiate`/`answer` and `Answerer.score`, the person's record from
`people.new_record`, the roster mapping from a real `entities` row. A hand-written
dict shaped like an outcome row would share this reader's invented spelling with
its own mutant and pass for the wrong reason.

**Ten reverse-apply arms** (`bench/141/reverse_141c2.py`): each puts one file back
to the code that was live before this commit and runs the test meant to catch it.
The baseline is run on the unmutated tree first and the harness stops if it is red;
each anchor's count is asserted 1 before the edit; every write drops the module's
`.pyc` and pushes the source mtime forward, because CPython validates bytecode on
whole-second mtime and size and most of these edits keep the length.

| reverse-applied | test | what it printed |
|---|---|---|
| `initiate` registers nothing pending | `test_THE_INITIATE_PATH_IS_SCORED_AT_ALL` | `assert 0 == 1` |
| `outcome_row` stamps the literal ANSWERED | `test_AN_ANSWER_AND_AN_INITIATION_NEVER_POOL` | `assert 'answered' == 'initiated'` |
| `_welcome_params` is `del who, rung` | `test_THE_GATES_WELCOME_DRAW_READS_...` | `assert (4.0, 4.0) == (4.0, 34.0)` |
| the tick never calls `score` | `test_THE_TICK_SCORES_AT_ALL_and_after_the_acts` | `assert 0 == 1` |
| no plainer answer | `test_a_LOW_ANSWERED_POSTERIOR_MAKES_THE_ANSWER_PLAINER...` | `rung 1 became rung 0` |
| `record_key` strips the prefix | `test_a_roster_key_resolves_through_ENTITIES...` | `assert 'ryan' == 'ryan rondeau'` |
| the fold has no cursor | `test_the_fold_is_IDEMPOTENT_because_its_cursor_is_a_ROW_ID` | `assert (5 == 0)` |
| the fold scans the source, not the event column | `test_THE_FOLD_READS_OUTCOMES_AND_NOT_ACTS_OR_INITIATE_ROWS` | `the fold queried the outcomes, not the source` |
| `write_counts` mints a record | `test_THE_WIPE_THAT_TAKES_A_PERSON_TAKES_WHAT_THE_ROBOT_LEARNED` | `assert 1 == 0` |
| the fold windows on `ts` | `test_NOTHING_HERE_READS_A_STAMP_AGAINST_A_WINDOW` | `assert 0 == 5` |

**10 of 10 reproduced; 0 still green.** Files restored and the anchors re-counted
after the run.

Two assertions in that file are there because the obvious version of them cannot
discriminate:

- `test_THE_FOLD_READS_OUTCOMES_...` asserts `unknown_kind == 0` **as well as**
  `folded == 0`. A fold that dropped the `event` filter and scanned the whole
  source would also report `folded: 0` — it would meet the act and initiate rows,
  find no `posterior` on either and count them as unknown kinds. Only the pair
  tells a reader that queries the outcomes from one that reads everything and
  discards it.
- `test_a_CONTEXT_CELL_needs_PER_PERSON_ROWS_OF_ITS_OWN` drives the pooled case
  and the cell case in one test, because thirty rows spread over two rungs and
  thirty rows inside one rung are where a right hierarchy and a wrong one part.

---

## 4a. Two tests of OTHER files that this commit made red

Both are the pins working, not collateral, and both are recorded because the next
faculty or the next answerer method will hit them again.

1. **`tests/rules/test_nightly.py::test_every_faculty_timeout_is_the_rules_number`**
   went red the moment the faculty registered: the test asserts the live registry's
   name set EQUALS `RULE_TIMEOUTS`, so a new faculty cannot be added without a line
   saying what its timeout is and which rule gives it. `receptivity` is 60 s with
   "no rule (design 3.10 gives no cap; it is model-free)", the same reasoning
   `rhythm_fold` carries.
2. **Twelve tests in `tests/rules/test_social_initiate.py`** raised
   `AttributeError: '_Answerer' object has no attribute 'score'` — a hand-written
   double of a writer's type, which is task 112 C.13's fault in a class. **The
   repair I refused is `getattr(self._answerer, "score", None)` at the call site**,
   because that is the `getattr(match, "gap", None)` CLAUDE.md records as refused:
   it would make every future method read as absent on every double in the tree.
   The double gained the method, and the file gained a pin that reads BOTH
   `moment.py`'s attribute accesses on `self._answerer` and `perform.py`'s on its
   `answerer` parameter and asserts the double covers them. `moment.py` alone finds
   two of the three names (`initiate` is reached through the pass-through), which is
   why the three are asserted present in the read before any verdict about the
   double — my first version of that pin asserted `len(wanted) >= 3` on the narrow
   read and went red on its own blindness, which is the honest way round.

## 5. My own instrument faults in this task

Recorded because the pattern is the window's, not because either changed a result.

1. **A `grep -c` with an unescaped `[`.** Checking that the reverse-apply harness
   had restored `write_counts`, I ran `grep -c -- 'record = roster[record_slug]'`
   and read **0**, which looks exactly like a file left mutated. `[record_slug]` is
   a bracket expression matching one character, so the pattern can never match the
   line it was copied from. `grep -nF` read 1. The eighth instrument-shaped fault
   of this window on this box, and the same family as the wrapped-call grep and the
   `grep -c` on a nonexistent file: **the instrument printed a number about nothing
   and the number was the answer I was afraid of.**
2. **`nvrm-zero-check` fixed, and the cause was the quoting, not the window.**
   Carried open since 2026-10-03 and diagnosed in this task's wait. Every
   `journalctl -k --since \"$WSTART\"` in my receipt script passed **literal quote
   characters** inside the argument; journalctl answered `Failed to parse timestamp:
   "2026-10-06T00:43:53Z"` on stderr, `2>/dev/null` swallowed it, and `grep -c NVRM`
   counted zero lines of nothing. So **`nvrm-prior-hour`, `nvrm-in-window` and the
   zero-check were all structurally 0 in every receipt this script has written**, for
   a reason with nothing to do with the zero-length window I had previously blamed
   and nothing to do with `uptime -s` either. Three faults in one field, found in
   order, each one hiding the next.

   Fixed and **driven both ways before it is trusted**: 73 NVRM lines over a window
   that must contain them (`--since @btime`, equal to the unbounded boot-scoped
   count, so the bound is not truncating), 0 over a window that must not (since
   2026-09-26) with 859 kernel lines inside it proving the bound is live, and
   `since-mechanism-check` now prints the 2,675-line since-boot denominator
   **unconditionally** rather than only on a zero. The boot's start comes from
   `/proc/stat`'s `btime`, which is epoch seconds and cannot be misread as a local
   time — `date -u -d "$(uptime -s)"` reads this box's local 10:33:52 as UTC and
   lands 7 h before the boot.

   **Open, and not mine to close inside 141:** this script is still UNTRACKED, in the
   session scratchpad. CLAUDE.md's ruling that a receipt's instruments are tracked
   (`tools/box_census.sh`, 2026-10-03) applies to it exactly, and a blind field in an
   untracked instrument is how this one survived three receipts. It wants to be
   `tools/four_gates.sh` with a test over its NVRM block driven positive and
   negative, as its own task.

3. **The faculty's hook was named `register_faculty`** (singular) and the module was
   missing from `faculties.ENGINE_MODULES`. `assemble()` calls the hook by `getattr`
   and records `"no register_faculties()"` in `skipped()` — **it does not raise** —
   so either half alone is a faculty that silently never runs. Caught by driving
   `assemble()` before writing a test, and now pinned by one that asserts both
   halves and the order's neighbours.

---

## 6. Carried from gx10-1: the words job was bound with `tts_ok=None`

Owed to this file because it reframes what 139 and 141 measured. gx10-1's reading:
the words job (`l4.words`, rungs 4 and 5) was bound with `tts_ok=None`, so every
remark was refused as `tts_down` while TTS was up — **799 `tts_down` rows between
2026-10-04T21:51:19Z and 2026-10-05T16:05:55Z, zero `admitted=1` rows in the
store's life, 7 of the 799 inside 15 ms.**

So 139's finding that *no rung 0-3 candidate can clear its cost* and 141's rung-5
arithmetic were both **true and downstream of a words job that could never have
spoken.** The arithmetic stands; what it was arithmetic about does not. Fixed by
gx10-1 at `8f3b9afc` (the TTS probe the app never wired).

## 7. A practice finding: a patch held for later is not green until it is applied

Not mine, kept here because 141 is where I would next have done it: a gist prompt
held as a file under `bench/132/` from 2026-10-02 to 2026-10-05 could never have
passed `assert len(GIST_SYSTEM) < len(DESCRIBE_SYSTEM)` (660 against 603 for its
two lines alone), and nobody knew until it was applied. CLAUDE.md now carries the
rule. The corollary that bit the same patch: **that assertion was a proxy moving
opposite to its subject** — Ryan's ruling was about the ANSWER's length, and a
prompt asking for closed fields is longer as text while making the reply shorter.

---

## 8. NOT A FIX FOR THE HEAD SWAY, although it touches the same frame

Named because the arithmetic invites the wrong conclusion. The `curious` emotion
animation is `emotion_specs.py:257`'s `OscillatingPull(CH_HEAD_YAW, amplitude 0.85 =
48.7 deg, 0.2 Hz, weight 0.8)`, and `bid.py:466-468` emits that same tag at **both**
rung 1 (intensity `RUNG1_INTENSITY` 0.2) and rung 2 (`RUNG2_INTENSITY`). So two
things this task landed do reduce how often that frame is sent:

- the plainer answer drops rung 1 to rung 0 for a person whose ANSWERED posterior is
  below 0.40, and rung 0 carries no emotion frame at all;
- the gate's INITIATED posterior cuts rung-2 and rung-3 initiations by ×0.016 in the
  simulated hour for a person with thirty negatives (§3a).

**It is not a fix and must not be read as one**, for three reasons, each sufficient:
it needs thirty recorded outcomes about one person before it does anything; it does
nothing for the first thirty, which is when a new fault is loudest; and it is
per-person, where the sway fired on every reply to anybody. The fixes are gx10-1's —
the animation's hand-back seam (`manager.py:142` applies the emotion as a final
offset on the commanded pose, so the slew believes the head is at `commanded` while
`on_frame` refreshes `last_face_yaw` from frames taken under the offset) and the
stale/phantom Follow — and 145's body-side speed cap is what refuses the result
whatever the writer. A posterior that makes a bad frame rarer for one person is not a
reason to leave the frame wrong.

---

## 9. The receipt and the hashes

**Receipt `gates141c2`** (`bench/141/gates141c2-receipt.txt`), one transient `--user`
unit in its own cgroup, pytest census 0 printed before the start:

| | |
|---|---|
| start → end | 2026-10-06T03:05:45Z → 03:53:25Z |
| HEAD / tree | `5a8cf302` / `5e174873c79601412242063e3c1f57c9789af6ce` |
| the four gates | lint 0, test 0, test-orders 0, test-clock 0; **sum-of-exits 0** |
| anchored `^FAILED` / `^ERROR` | 0 / 0 at every gate |
| collected | **7,874 passed**, 24 skipped, 2 deselected, 1 xfailed — ×4 (test + three orders) |
| test-clock | "OK: the 5 known artefacts and nothing else" at +30, +180 and +400 days |
| dirty lines | 0 before, 0 after; tree id identical at both ends |
| NVRM | `since-mechanism-check` 2,675 lines since boot by the same `--since` form; `nvrm-prior-hour` 0; in-window 0 with 2 kernel lines and 2,677 since boot — **a real reading, for the first time** (§5) |

Taken on the **union** with gx10-1's teleport fix: rebased onto `fb5ea164` first, and
`union_check` on the incoming span exited **3, CODE ARRIVED**
(`brain/src/brain/body/gaze_policy.py`, `tests/rules/test_social_gaze_policy.py`), so
the receipt certifies the union and not my own tree.

**On origin**, each verified by `git merge-base --is-ancestor <hash> origin/main`
*after* the push:

| landed | pre-rebase | what |
|---|---|---|
| `22f041ea` | `2a0e7be1` | commit 2a: the posteriors and the nightly faculty |
| `1d1552e8` | `6693fbb5` | commit 2b: the two consumers, and the four things that fed them nothing |
| `64a31241` | `e826008f` | results 141 and `bench/141` |
| `3efbe927` | `5a8cf302` | the query-plan line |

The pre-rebase hashes are cited beside the landed ones because a rebase renames and
a hash that resolves locally is not a hash that landed (CLAUDE.md, 2026-10-03).

**The push went by the docs-only union route, not by a second receipt.** Between the
receipt ending and the push, origin moved six commits — all of them the planning
session's `CLAUDE.md`, `docs/HANDOFF-PLANNING-SESSION.md` and `docs/RYAN-DECISIONS.md`
— so `union_check` on that span exited 0 with 0 read dependencies over 308 scanned
tracked files, and the union requirement was `make lint` (green) plus the assertion
that every **code subtree** was byte-identical to the receipted tree. All eleven
compared equal by tree hash: `brain`, `mind`, `perception`, `body`, `tests`, `tools`,
`deploy`, `prompts`, `Makefile`, `pyproject.toml`, `uv.lock`. That assertion is what
the tree-id check becomes when the tree id itself legitimately moves, and it lives in
the push script rather than in my judgement, because the exception exists only as a
check. Driven against a wrong baseline first: it named `brain`, `mind` and `tests` as
DIFFERS and exited 6.
