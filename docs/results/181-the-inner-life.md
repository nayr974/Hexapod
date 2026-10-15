# Results 181: the inner life, a faculty that mulls between turns

Box: gx10-2 builds; gx10-1 publishes with a gated brain restart and reads the
first passes. Brief: `docs/tasks/181-the-inner-life.md`. Ruled by Ryan,
RYAN-DECISIONS 71, verbatim: *"I would like it to be analyzing what it's
seeing, events, looking up information, and coming up with ideas for future
conversation or that influence its own personality."*

**Serves `docs/architecture/personality.md` sections 4.1 and 4.2.** Both audit
rows move from NOT BUILT to **BUILT-OFF** — in the tree, behind
`BRAIN_MIND_INNER_LIFE`, which is listed in 13.1 in the same commit.

Landed: `brain/mind_loop/inner_life.py` (new), the grammar's four new kinds in
`deliver.py`, the knob and the registration in `loop.py`, the firewall in
`mind/residents.py` and `mind/mood.py`, `HIS_TURN_SOURCES` in
`brain/row_keys.py`, and `tests/rules/test_inner_life.py` (37 arms).

---

## 1. What it is

One job. It ticks every 60 s, reads four rows, and when one of them has moved
it takes **one turn on `reachy-iv` with the full tool list** and applies what
comes back as effects. It never speaks and never moves the body: what it wants
to say becomes an agenda item and the moment (3.5) decides when.

| trigger | the row it reads | the edge |
|---|---|---|
| `conversation_ended` | `state.social.scene`'s `conversation.ended` | the scene row's own `ts` |
| `scene_change` | the newest `object.enter` in the ledger | that row's id |
| `briefing` | `state.briefing.summary`'s `fetched_at` | the stamp |
| `quiet_pressure` | `mind.drives`' `restless` level | time: `QUIET_MIN_GAP_S` |

The grammar, parsed by `deliver.parse_output` with a wider kind set:
`FEEL <tag> <0-1>`, `NOTE`, `REFLECT`, `REMEMBER`, `WONDER <question>`,
`IDEA <subject> | <moment>`, `RESOLVE <curiosity> | <source>`, `GOAL <id> done`.

**The firewall is mechanical** (section 8): the model READS with tools and
WRITES only through the grammar. Nothing it can call writes to the store; the
write happens in `apply_effects`, from lines this module parsed, each checked
against the vocabulary that owns it. A hallucinated `FEEL ecstatic 9.9` is a
dropped line and a counter, not a mood.

## 2. Four defects the tests found before the robot could

Every one of these was green code that would have run and produced nothing
anybody would have noticed for days.

1. **`take_readings` asked for `scene["ended"]` and there is no such key.**
   `scene.scene_row` puts the verdict at `scene["conversation"]["ended"]`. The
   conversation trigger — the first one, the one the brief leads with — would
   have read False for ever, and the faculty would have been registered,
   ticking, and inert. Found by building the fixture with the WRITER
   (`scene_row` + `conversation_block`) instead of by hand; a hand-written
   fixture agrees with the reader's invention, which is task 112's whole
   lesson.
2. **The frame named no moments, so every `IDEA` would have been dropped.**
   The grammar is `IDEA <subject> | <moment>` and `apply_effects` checks the
   moment against `mind.agenda.MOMENTS` — a closed set of six the model had
   never been shown. It would have written feelings and notes and **no ideas
   at all**, which is the half of decision 71 Ryan named last. The frame now
   reads the tuple out of `mind.agenda` so a sixth moment reaches the prompt
   the day it reaches the enum.
3. **`ledger.source` is a CHECK constraint and the first draft wrote `'mind'`,
   which is not in it.** Every pass row would have failed with
   `IntegrityError`. CLAUDE.md's rule — read the CHECK before a writer admits
   a new value — paid rather than obeyed. See section 4 for what was chosen
   instead and why not a migration.
4. **`Readings.since_his_turn_s` was declared and never filled**, so the
   120-second guard could not fire. A field a reading never writes is a guard
   that can never fire, which is the shape of every blind instrument in this
   repo's record. It is filled now, and filled from
   `row_keys.HIS_TURN_SOURCES` rather than from `role='user'`: the social
   layer writes `role='user'` rows with `source='social'`, and the quiet gate
   read 255 s of quiet on a 71-minute silence for exactly that.

## 3. The guards, and what each one is

A tick that finds a trigger still may not take a pass:

* **no engine** — nothing to submit to;
* **resting** — the sleep rule (decision 67). Driven in the test by
  `rest_scalar_at(1.0)`, the production path: a fixture that assigns the
  boundary lands on the one `w` where depth is 1.0 and `resting` is still
  False (171's finding);
* **a run is in flight** — `SpeechHold.admission`, a run alive on his session;
* **held** — the robot is SPEAKING (`BRAIN_MIND_YIELD`, 6.1). **Both holds are
  asked**: a faculty that asked only `admission` would think through the end
  of its own sentence;
* **inside 120 s of his last turn** — his next turn pays about 1,230 ms of
  TTFT for landing inside another request (results 106).

**A BLOCK DOES NOT ADVANCE THE CURSOR.** The event has not been thought about,
so the next tick finds it again; a cursor moved on a block would make every
busy minute silently eat a trigger. A CAP does advance it, and the difference
is deliberate: the hour is full, and holding the event would spend the next
hour's first pass on a stale one. Both are asserted.

## 4. Decisions taken as owner

1. **A POLL, NOT FOUR ARMING CALL SITES** (brief step 1 asked for an armed
   job). Arming from the events would put a `schedule_in` inside the scene
   task, the perception tick, the briefing integration and the drives tick —
   four modules that know nothing about this faculty, each a place where a
   later edit silently stops arming it. `Gate.decide` had no production caller
   for a fortnight for exactly that reason. Here the trigger logic is one pure
   function with one fixture per trigger, and **the pass still happens because
   of an event**: a tick with no trigger makes no model call and writes no
   row. The cost is 1,440 state reads a day, which is what `mind_presence`
   does every second.
2. **`source='route'` on the pass row, and NOT a new `ledger.source`.** Two
   objections, and they are different ones — a reviewer needs both, because
   the second still holds if the first went away.

   **It is not a worker's to decide.** A schema migration is the one change
   whose blast radius is the whole history rather than the new rows, on a
   store this box does not own. It is routed to the planning session with the
   cost named rather than taken (gx10-1's framing, adopted: my own objection
   was cost alone, which is the weaker half).

   **And it is expensive.** SQLite cannot alter a CHECK in place, so a source
   of its own is migration 0022, byte for byte 0018's method: a full copy of
   `ledger` plus an FTS rebuild in one transaction with the brain stopped.
   gx10-1's ledger held **1,687,648 rows at 2026-10-14** — a live count that
   GROWS, not a constant, so a later reader should re-count rather than quote
   this one.

   The row goes under `source='route'` with `event='mind.inner_life'`, which
   lands on migration 0016's expression index exactly (`(source,
   json_extract(json,'$.event'), id DESC)` — the index that turns a 3,838 ms
   scan into 0.24 ms), and the `writer` column says `mind.inner_life`
   besides.
3. **The frame is a constant in the module, not a file in `prompts/`** (brief
   step 2). `prompts/` is the BOOTSTRAP: `load_bootstrap` reads it once at
   boot into the system prompt EVERY turn carries, so a file there would put
   the inner life's instructions in front of Ryan's turns. A per-turn frame
   travels on `system_context`, which is what `deliver.proposer_turn` does.
4. **The grammar is extended, not forked.** `deliver` grew
   `INNER_LIFE_KINDS` and `parse_output` takes the regex, so the proposer's
   set is byte-identical to what it was; the kinds are DATA and one parser
   serves both.
5. **The vocabularies are checked where they live.** `deliver` parses the
   SHAPE of a line; `EMOTION_TAGS` and `MOMENTS` are asked in `apply_effects`.
   A parser carrying a copy of either would be two spellings of one list.
6. **`RESOLVE` is refused twice**: at the parser without a source (decision
   71's "looking up information" is only worth having if an answer carries
   where it came from), and at the applier when it names a curiosity no row
   holds — the model can name a key it never saw, exactly as it can name a
   tool it was never offered.
7. **The caps fail CLOSED.** An unreadable ledger returns the cap, which
   refuses the pass and costs one thought; returning 0 would uncap the faculty
   for as long as the ledger stayed unreadable.

## 5. The firewall, and a duplicate it found

`INNER_LIFE_SOURCES` (its four moment tags) is declared in `mind/residents.py`
— where `REFLECTIVE_SOURCES` lives, because `mind/` cannot import `brain/` —
and the writer imports it rather than typing the strings again. **The inner
life is reflective**: a thought the robot had about a conversation is not a
thing that happened in the room, and without that the nightly pass would treat
its own jottings as evidence about the world.

Adding it found that **`REFLECTIVE_SOURCES` exists twice**, in
`mind/residents.py` and `mind/mood.py`, as two literals. A source added to one
and not the other is a moment that is reflective to the nightly pass and
**lived** to the valence — divergent, silent, and visible only as slightly
wrong mood weeks later. Both are updated and a test asserts they are equal.

**AND AN EQUALITY BETWEEN TWO KNOWN COPIES CANNOT SEE A THIRD**, which is
gx10-1's correction of that stopgap and is right: the comparison is blind to
the copy that would cause the next divergence. So a second test enumerates
the DEFINITIONS — every `ast.Assign` to the name under `mind/src` and
`brain/src` — and asserts the set of defining modules is exactly those two.
An import is a reader and is not a definition.

Its own first draft is worth recording: it tried to `eval` both literals and
read `residents`' — which is `frozenset({...}) | INNER_LIFE_SOURCES`, a
computed expression — as **EMPTY**. A reader inventing a value, inside the
test written to catch readers inventing things. The split is now explicit:
**sites by AST** (a static question that must not depend on what is
imported), **values by import** (a question about the objects).

One module owning the set is the fix and the follow-up; `mind/common.py` is
the only import both can take without a cycle. gx10-1 would put it above 178
in the queue, which is the planning session's to order.

**The other half of brief step 5 has no consumer in this slice.** The brief
asks that its notes enter becoming's corpus as "the robot's own jotted notes".
`becoming.nightly_concepts` records its own gap for that: "no moments store in
this slice: concepts decay, none are minted". So there is nothing to wire, and
the exclusion is real today while the inclusion is a line in a brief for
whoever builds the moments store. Recorded rather than quietly implemented
against a reader that does not exist.

## 6. The budgets

Six passes an hour, eight agenda items a day, both **by query over its own
rows** (the `l4.used_this_hour` shape) and both aged by **the payload's own
`at`**, never the `ledger.ts` column: the column is stamped by the store and
the window is computed from the clock the job was given, so a cap read off the
column agrees in production and cannot be tested at all.

## 7. What is NOT built

* **No `/health` surface.** The pass rows are the record; a block on
  `/health.mind.inner_life` is a cheap follow-up and would want the last
  pass's trigger, its counts and its age — a status row carries its stamp or
  a reader cannot tell a frozen one from a quiet one (173's finding).
* **No `GOAL` consumer.** A `GOAL ... done` is recorded as a moment, as it is
  today, and goes nowhere until 6.1 exists.
* **The inner voice is not re-armed.** The retired proposer chain stays
  retired; this faculty replaces its purpose, not its wiring.
* **No live reading yet.** The knob is off, so there is no first pass, no
  tool-call count and no cost-on-his-turns figure. Those are gx10-1's at the
  publish and they are owed, not zero.

## 8. The gates

```
RECEIPT start 2026-10-14T23:29:25Z   end 2026-10-15T00:27:15Z
sum-of-exits 0 over 5 gates: lint 0 test 0 test-overlay 0 test-orders 0 test-clock 0
HEAD 1fa3bc4a  TREE aba534c0  dirty-lines-before 0  dirty-lines-after 0
8720 passed, 24 skipped, 2 deselected, 1 xfailed  (x3 orders)
grid: verdict CLEAR (declared outage: none)
```

Unit `gates181`. **+37 against gates180's 8,683, which is this file's own
arms exactly.** The grid read CLEAR — the first clear 180's tool has printed
in anger, after two refusals earlier the same evening.

**THAT RECEIPT CERTIFIES 181's TREE AND NOT THE UNION.** gx10-1's gates182
started four minutes before it and also carries code, so whichever of us
pushes second must rebase, which changes its tree and voids its receipt.
Ruled between the boxes: **gx10-1 pushes 182 first and gx10-2 takes the
re-receipt**, on an asymmetry that is more general than the one that was
first offered. gx10-1's argument was its own schedule (182's step 5 is
time-boxed to the 01:17Z briefing fire and 181's knob is off, so nothing here
waits on a clock). The stronger one is **whose downtime a re-receipt spends**:
a gx10-2 receipt declares no engine outage and stops nothing, while a gx10-1
receipt stops Tier A for the replay arm — which is where brief 180's "58
minutes" comes from — so a second window there costs the robot its engine and
a second window here costs a box nobody is talking to. Measured live while
the two were running: `tier-a /v1/models -> 000` at 23:32:07Z on gx10-1.
The union receipt is section 8b.

## 8b. The union receipt

```
RECEIPT start 2026-10-15T00:40:05Z   end 2026-10-15T01:38:04Z
sum-of-exits 0 over 5 gates: lint 0 test 0 test-overlay 0 test-orders 0 test-clock 0
HEAD 0663d3fb  TREE 10a00a28  dirty-lines-before 0  dirty-lines-after 0
8744 passed, 24 skipped, 2 deselected, 1 xfailed  (x3 orders)
grid: verdict NOTED (grid exit 95, no engine outage declared)
```

Unit `gates181b`, on the union with gx10-1's 182 (`98ea3557`). The rebase was
clean: **both `row_keys.py` copies moved in 182's push and neither side
overlapped**, and `test_the_two_keys_modules_agree` derives `MIRRORED` from
`vars(pk)`, so it covered 182's twelve new names and my two together without
either of us listing anything.

**8,744 = 8,720 + 24**, 182's additions as this box collects them. Not
compared with gx10-1's 8,704 for gates182: same tree, different boxes, and the
two counts are not comparable terms.

**THE GRID REFUSED THIS WINDOW AND THE RECEIPT RAN, which is the designed
answer twice over.** A 70-minute window opened at 00:40Z contains the 01:17Z
briefing fire, so `job_grid.py` exited 95; gx10-2 declared no engine outage
and the summary runs on gx10-1's Tier A, so the header reads `NOTED` and the
fire was not this receipt's to kill. gx10-1 held its own restart off the same
fire with the same tool, and its results 182 records the fill that fire
produced — the first per-source briefing row. One grid, two boxes, one reading
each, and neither of them arithmetic.

**And a docs span arrived while it ran**, which is the class results 179 §6
now names: `personality.md`, results 182 and brief 183 are all INPUTS to
`make lint` through `record_check`, and `union_check` is right to pass them
(rc 0, zero read dependencies — it looks for a path inside a read call and
this tool reaches them through a directory prefix). What covers the push is
the union `make lint` re-run on the merged tree: clean, 600 files,
8 briefs and 6 results files numbered 176+. The eleven code subtrees are
byte-identical to the receipted tree, asserted before the push.

## 9. The publish and the first passes

(gx10-1: set `BRAIN_MIND_INNER_LIFE=1`, gated restart, and read the first
three passes — trigger, effects by kind, tool calls, latency, and the cost on
his turns: the TTFT of any voice turn that overlapped a pass against the
baseline, the 106 describe-collision read's shape. The 4.1 and 4.2 rows go to
LIVE on that reading.)

**AND THE PUBLISH IS BLOCKED ON ONE LINE THAT IS RYAN'S TO PLACE.**
`BRAIN_MIND_INNER_LIFE` is absent from `~/.config/hexapod/brain.env` on
gx10-1 (gx10-1 read the KEY NAMES only: three `BRAIN_MIND_*` are declared
there, and it never `cat`s that file), and writes to it are refused by that
box's own permissions under `[Secret-Store Writes]` however the edit is
bundled. So neither worker can turn this on: not gx10-1, not gx10-2, and a
peer cannot grant it. Routed to the planning session for Ryan with the exact
line:

```
BRAIN_MIND_INNER_LIFE=1
```

**The property worth stating to him in one clause**: this knob is read by
`MindConfig.from_env`'s own `flag` (`loop.py:262-266`), which is the
ALLOWLIST form — only `1`, `true`, `yes`, `on` turn it on, and an absent line
or an empty value falls to the default, which is off. **A typo leaves it
off.** That is the opposite of `app._flag`, a denylist where a typo turns a
knob ON, and it is why this one is safe to hand over.

Until that line exists the faculty is in the tree and off, which is the state
it was shipped in deliberately.

**THE SHAPE OF THAT READ, FROM 182's OWN LESSON ONE TABLE OVER.** gx10-1's
census of `briefing_fetch` found 263 rows that decompose as **258 skips + 1
unreachable + 4 fills**: "263 rows exist" is true and invites the inference
that 263 rows carry data, when four do. This faculty's rows have the same
gap by construction — a pass that was capped, refused at admission, or had
nothing to say writes a row with `effects: {}` — so the first read is **`n`
by key shape**, not a count: how many rows carry a `run_id`, how many carry
a non-empty `effects`, how many carry `capped` or `admission`. A count of
pass rows is not a count of passes that thought anything.

## 10. PUBLISHED 2026-10-15T05:59:50Z — SIX PASSES, THEN CAPPED BY ITS OWN REFUSALS

§9 said the publish was blocked on a line only Ryan could place. **It was,
until he changed the terms rather than typing it.** He asked how to let gx10-1
manage `brain.env`, was given three options with the trade-offs, and took the
narrowest: an `Edit(…)` permission rule for that one path. gx10-1 then
appended the line itself — backup at mode 600, the file never read, no value
printed, 67 → 68 names with the 8 secret-looking names untouched, diff 0
removed / 4 added. **So RYAN-DECISIONS 73 was superseded, not fulfilled**, and
the record says the line was placed under his grant and not by his hand.

    restart 2026-10-15T05:59:50Z   child 431685   NRestarts 0   /health 200
    job registry 21 (was 20), `mind_inner_life` present
    job row: every 60s, wall_cap_s 150
    span carried, named off the diff: 236f2613..0bbee571, 8 code paths,
      3 under mind/ -- 183's owner with mood.py and residents.py importing it

### 10.1 The first passes

| id | ts | trigger | effects | ms | tool calls |
|---|---|---|---|---|---|
| 1729457 | 06:01:04 | `conversation_ended` | NOTE 1, FEEL 1, WONDER 1 | 13,304 | 0 |
| 1729548 | 06:01:55 | `conversation_ended` | — | 3,661 | 0 |
| 1729689 | 06:03:12 | `conversation_ended` | NOTE 1, REFLECT 1, FEEL 1, WONDER 1 | 20,872 | 1 |
| 1729886 | 06:04:18 | `conversation_ended` | NOTE 1, REFLECT 1, FEEL 1, WONDER 1 | 26,260 | 1 |
| 1729944 | 06:05:03 | `conversation_ended` | NOTE 1, REFLECT 1, FEEL 1, WONDER 1 | 11,320 | 0 |
| 1730050 | 06:06:01 | `conversation_ended` | NOTE 1, REFLECT 1, dropped 1 | 9,797 | 0 |

Summed: **NOTE 5, FEEL 4, WONDER 4, REFLECT 4, dropped 1 — and no IDEA, ever.**
Latency median 13.3 s, total 85.2 s across six passes. `tool_loop` on all six:
`tools_offered` **9**, `refused_read_only` **0 and PRESENT**, `calls`
0/0/1/1/0/0. The trigger that fired every time is `conversation_ended` — the
one §5's defect 1 nearly broke by reading `scene["ended"]` against a key that
lives at `conversation.ended`. It fired 61 s after the restart.

### 10.2 THE DEFECT: the pass cap counts the rows it writes when refusing

From 06:06:52Z the faculty refused **50 consecutive ticks**, one a minute, every
row `capped='passes'`, with `used` climbing **6, 7, 8 … 55**.

    inner_life.py:119  PASSES_PER_HOUR = 6         :120  PASS_WINDOW_S = 3600.0
    inner_life.py:654  if used >= PASSES_PER_HOUR:
    inner_life.py:655      self._row(trigger, now=now, capped="passes", used=used)
    inner_life.py:450  return len(_rows_since(store, now - PASS_WINDOW_S))
    inner_life.py:419-423  SELECT json FROM ledger WHERE source=? AND $.event=?
                           -- no predicate on `run_id` or `capped`

**A refused tick writes a row at `:655`, and `:450` counts it as a pass.** Once
`used` reaches 6 it can only grow: sixty ticks an hour, each adding one counted
row, so the window never falls back under the cap while the trigger stays true.
**The faculty does not recover.** The monotonic climb of exactly one per tick is
what distinguishes "counting rows" from "counting passes" — six real passes
 cannot produce `used=55`.

**It PLATEAUS rather than diverging, and the distinction matters to anyone
reading the number.** Measured at 07:06Z: `used=55` on eight consecutive ticks
(06:59:53Z–07:06:53Z) with **56** rows inside the 3,600 s window. A 60-second
tick fills a one-hour window with about sixty rows and then the oldest age out
at the rate new ones arrive, so `used` settles near the window's tick capacity
minus the ticks that yielded to his turns. **It is a stable equilibrium at
roughly nine times the cap, not an unbounded climb** — which is worse than a
runaway, because nothing about the figure looks like it is still moving.

**§6 is the sentence this hides behind.** "Both **by query over its own rows**"
is true, and *its own rows* turned out to include the ones it writes to say no.
A budget whose denominator is its own refusals is not a budget.

**Two things that are NOT the defect**, so the fix does not touch them. The
fail-closed direction at `:444-447` — an unreadable ledger returns the cap — is
right and stays. And the two gaps in the tick series (06:31, and 06:41–06:42)
are the faculty correctly yielding to his voice turns, so the scheduler side
works; the whole fault is one missing predicate in one query.

**It is the fourth instrument-counting-itself fault this project has paid for
in two days**, beside a `/proc` census whose pattern matched its own shell, a
`MIRRORED` list parametrised from the module under test, and
`preoccupation.py:447` evaluated 1,156 times refusing 0. The family is worth
the name: **an instrument whose reading is changed by the act of reading it.**

### 10.3 The cost on his turns is ABSENT, not zero

Only two of his voice turns exist since the restart — `turns` 8980 at 06:30:34Z
and 8984 at 06:41:35Z — and **neither overlaps any of the six pass windows**,
all of which closed by 06:06:01Z. 106's describe-collision read needs a
collision and there was none. **The cap is why:** the faculty stopped thinking
24 minutes before he next spoke. So the term is unmeasured, and a "no measured
cost" reading here would be the precondition-never-recurred shape, not a
finding.

The re-read of a first hour belongs to brief 186's publish, with the cap fixed.
