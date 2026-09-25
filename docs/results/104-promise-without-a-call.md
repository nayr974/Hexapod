# Task 104 READ phase — findings (gx10-1, 2026-09-25, read closed 02:5xZ)

Read-only. No source file changed, no commit, no `git add`. Store opened
`file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro` with `PRAGMA
query_only=ON`. **No word of Ryan's conversation appears in this file, in any
scratch script, or in any comment.** His text was loaded into memory only to
apply a predicate; only counts, ids, ts, cue LABELS and lengths left the
scripts. Scripts: `base_rate.py`, `reminder_rate.py`, `remind_ask.py` in this
scratchpad.

## 1. The task 73 verdict

**Not a regression. The same fault, the same shape, with task 73's fix intact
and firing — because task 73 never fixed the cause.**

Task 73's mechanism was **self-imitation via folded history**, and its fix
(D.1, `15af28b4`, `brain/src/brain/context/history.py:1143-1152`) is a cut at
ingest: an assistant turn whose text opens with a look-it-up promise and whose
run made no tool call is not carried into the model's folded history.

Five pieces of evidence, and together they separate "same shape" from "same
cause":

1. **The fix is live.** `git merge-base --is-ancestor 15af28b4 HEAD` passes;
   `git status --porcelain brain/ tests/ prompts/` is clean; the brain unit
   restarted at 2026-09-25 01:54:01 UTC (`ExecMainStartTimestamp`), and a
   restart publishes the disk. `opens_with_promise` / `is_bare_promise` /
   `promises_cut` are all present in that tree.
2. **The bench population cannot exercise the cut.** Every one of the 24
   `A1` tool rows reads `prompt_tokens` 16,303–16,305 with
   `cached_tokens 16,000` — the bootstrap+prelude seal plus ~300 tokens of
   tail. There is no folded conversation history, so there is no prior bare
   promise for the cut to remove. A fix that removes bare promises from
   history cannot act on a context that holds none. **The 7/24 is therefore
   not evidence about task 73's fix in either direction.**
3. **Task 73's own results file records self-imitation as UNSUPPORTED**
   (results 73 §5.3: within-burst permutation p = 0.254 / 0.575 / 0.601;
   Mantel–Haenszel OR 0.75 / 0.00 / 0.00 against a crude 4.22, with only 3–5
   bursts in the whole store carrying information) and **falsifies the
   invariant at both ends on the same morning** (§5.4: the 08:07:09Z first
   miss carried ZERO bare promises in its region; the 08:23:35Z recovery
   carried three).
4. **Tonight's bench rate is indistinguishable from task 73's own UNFIXED
   control and significantly worse than its fixed arm.**
   - A1 7/24 vs arm 0 control 9/64 → Fisher two-sided **p = 0.125**
   - A1 7/24 vs arm 1 (the cut) 3/80 → Fisher two-sided **p = 0.0012**
5. **On his real traffic the conditional rate did not move.** Session
   `reachy`, assistant turns whose text satisfies the production predicate
   `history.opens_with_promise` and whose run has a `tool_loop` row:
   **33/102 = 32.4 %** before the fix restart, **2/6 = 33.3 %** after it.
   Fisher two-sided **p = 1.0**. (n = 6 makes this untestable, but there is
   no evidence of a change and the point estimate is identical.)

### What the actual generator is, identified positively

`prompts/TOOLS.md:149-165`, "Voice placeholders before tool calls"
[CORRECTION 2026-09-25: first written as `:143-160`, which is the Memory
section; the heading is at :149 and the section ends at :165. The reminder
rule cited below at :146 is correct.]:

> **ALWAYS emit one short line of *visible text* before any tool call likely
> to take more than about a second** — `camera`, `deep_think`, `web_search`,
> `web_fetch` — e.g. "Let me take a look", "Give me a sec", "One moment,
> checking".

The instruction defines a complete, well-formed deliverable — one short line
of visible text — and nowhere states that the turn must not end there. Four
of the seven failing completions open with one of its own three worked
examples; the other three are minimal variants of them. Every one finishes `stop` at 5–11
completion tokens. **The model is complying with the instruction and stopping
at the endpoint the instruction states.**

This section is **byte-identical** to what it was at task 73's time (diffed
`git show b85867d2:prompts/TOOLS.md` against the working tree: the only
differences in the file are task 88's camera-description edits at :59, :95-105
and :118-122), and it has carried those three examples since `ab6c4e2e` (task
08). It was the generator during task 73 as well: results 73 §6.2's own arm-0
completions were `'One sec, looking.'`, `'Let me look.'`, `"I'll search for
that."` — the same three shapes. Task 73 recorded the completions and did not
connect them to the prompt line that supplies their wording.

### What the evidence CANNOT separate

Whether the first-clause release contributes. On his live traffic
`request1_finish_reason` reads `aborted:first_clause` on **81 of 97** `reachy`
rows that carry the field, **including both post-fix faults
(`r96dad53a8d29`, `r8fc64a0064f0`) AND the 15:42:50Z turn that called
(`rdc5383699a89`, `calls 2`)**, and 13 of the 81 aborted runs made calls. So
the abort separates nothing. In the bench all 7 finish `stop` with no abort in
the path at all. The fault reproduces in both request shapes; the abort is
neither necessary nor sufficient on this evidence.

## 2. The 7 rows, characterised

`bench/94/gx10-1/rows-r3.json`, `kind='tool'`, `arm='A1'`, `clean=true`
(n = 24 = 4 prompts × 6 seeds). 17 called, 7 did not. All 7:
`finish='stop'`, `calls=[]`, 5–11 completion tokens, `cached_tokens 16000`,
engine `_count` deltas all exactly 1 (uncontaminated).

| unit | shape | comp. tokens | ttft ms | the reply (model output to an invented prompt) |
|---|---|---|---|---|
| tool/P09/600000 | tool: web | 10 | 449.7 | `Let me check — buildings change hands fast.` |
| tool/P10/600000 | tool: web | 7 | 360.6 | `Let me look that up.` |
| tool/P09/602000 | tool: web | 11 | 461.0 | `Give me a sec, let me check that.` |
| tool/P08/603000 | tool: camera | 7 | 477.2 | `Let me take a look.` |
| tool/P07/604000 | tool: camera | 5 | 1781.0 | `Let me look.` |
| tool/P07/605000 | tool: camera | 7 | 467.5 | `Let me take a look.` |
| tool/P10/605000 | tool: web | 6 | 1442.9 | `One sec, checking.` |

Four open with one of `TOOLS.md`'s three worked examples (`Let me take a look`
twice, `Give me a sec…`, `One sec, checking`). `'Let me look.'` is verbatim one of
results 73 §6.2's arm-0 control completions. Not one is a substantive answer.
The signature is identical to task 73's (`finish_reason: stop`, 5–17
completion tokens there, 5–11 here).

## 3. CORRECTIONS to the brief

### 3.1 "arm A1 (the live body)" is no longer the live body

A1's prompt root is `/home/ryan/Repos/Hexapod/prompts`, read while the bench
ran (rows written 2026-09-25T01:27:48). The style block landed in that tree at
**01:47:06Z** (`53df4ca0`, `prompts/AGENTS.md` only, +2/−2) and the brain
restarted on it at **01:54:01Z**. **Today's live body is arm D.** The 7/24
describes the body that stopped being live seven minutes after the bench
finished. `prompts/TOOLS.md` — the placeholder rule — is unchanged in all
three, so the generator is in today's body too.

### 3.2 "arm D read 3 of 23 … not a fix" is right about the metric and wrong
about the fault

The harness's H5 predicate (`analyse_r3.py:322-323`) is *no call* **AND** a
`PLACEHOLDER` substring. Separating the two:

| arm | NO CALL AT ALL | placeholder anywhere | promise + no call (H5) | silent no-call |
|---|---|---|---|---|
| A1 | **7/24 (29.2 %)** | 21/24 | 7/24 | 0 |
| D  | **6/23 (26.1 %)** | 14/23 | 3/23 | **3** |
| X3 | **12/24 (50.0 %)** | 19/24 | 10/24 | 2 |

A1 vs D on *no call at all*: Fisher two-sided **p = 1.0**. **The tool-call
miss did not move. What moved is whether the miss announces itself** — D's
placeholder rate is significantly lower (14/23 against 21/24, the harness's
own H4 failure at p = 0.0383).

**And D's three silent no-calls are worse than a promise.** One is an
unambiguous confabulation: it answers the camera prompt by describing a table,
a lamp and a window it never looked at. The other two answer the web prompt
from memory with a figure that is at best stale, stated flatly, with no hedge
and no search. (X3's two silent no-calls are honest refusals with an offer to look, and
are arguably correct behaviour.) So the no-call rows fall into **three**
classes — announced-and-abandoned, confabulated, honestly-refused — and a
binary promise marker collapses the first two into one number and scores a
move from the first to the second as an improvement. This is the
label-not-the-arithmetic family (task 53). **Task 104 needs the three-way
classification before it benches anything.**

### 3.3 There is no reminder tool, so there is no reminder path to route to

Ten tools are registered (`echo`, `remember_fact`, `mark_moment`,
`note_curiosity`, `web_fetch`, `web_search`, `rest`, `deep_think`,
`enrol_face`, `camera`); nine are offered live (`tool_loop.tools_offered 9` on
all 3,724 rows), eight in the bench. **None is a reminder, alarm or
scheduler.** `prompts/TOOLS.md:146` states the rule — *"Remember **to** … is a
reminder, not a fact — say you'll do it, don't file it as one"* — and the
correct behaviour it prescribes is **a promise with no tool call**. The round
two P12 probe confirms the model knows this: one arm-A reply says outright
*"I can't set a timed reminder myself."*

**Consequence for Part B.1 candidate (b).** A deterministic post-check that
refuses "a promise shape with no tool call in the run" would fire on **every
correct reminder reply**, because the prompt's own rule for reminders is
exactly that shape. The two faults' prescribed behaviours are in direct
tension in the prompt, and the brief does not name this false-positive class.

### 3.4 `route.has_deferred_cue` is the wrong instrument for the misfile

The brief's A.1 names it as the cue flag. It returns **None** on the bench's
own reminder prompts — `has_deferred_cue("Remember to remind me about the
dentist, okay?")` → `None`, and on P11 → `None`. `DURABLE_CUES` is
`{friday, later, monday, next week, saturday, sunday, this weekend, thursday,
tomorrow, tonight, tuesday, wednesday}` plus a month-and-day regex
(`mind/src/mind/route.py:725-737`). It is the mind route's **durable-intent**
cue for a background faculty (`residents.py:467` → `add_durable`), not a
tool-selection signal, and the model cannot call it.

## 4. Base rates on his real traffic

Population rule: `session_id = 'reachy'` only, bench sessions excluded by name
before any count (`reachy-iv` is the inner voice and is also excluded).
Boundary bound written without a trailing `Z` and **driven**: `all_time 2909
= (ts >= '2026-09-25T01:54:01') 6 + (ts < bound) 2903`; turn 7520 at
01:43:36Z is out, 7522 at 02:04:26Z is in.

### 4.1 The promise without a call

| window | assistant turns | w/ `tool_loop` row | L-promise w/ row | bare (fault) | conditional | of all turns |
|---|---|---|---|---|---|---|
| before the t73 fix restart (< 2026-09-23T11:01:32) | 2,818 | 2,681 | 102 | **33** | **32.4 %** [24.1, 41.9] | 1.23 % |
| t73 fix → style block (38.9 h) | 85 | 85 | 6 | **2** | **33.3 %** [9.7, 70.0] | 2.35 % |
| after the style block (01:54:01Z → 02:49Z) | 6 | 6 | **0** | 0 | not measurable | 0/6 |

Second predicate, the bench's `PLACEHOLDER` substring set applied to the
spoken text: 65/156 = 41.7 % before, 6/15 = 40.0 % after, 0/0 post-style.
Both predicates agree that nothing moved.

**The split at 01:54:01Z cannot be made.** The post-style side holds 6
assistant turns (7 by 02:49Z — he is talking to the robot right now) and zero
promise opportunities. Nor is the pre-style side one prompt: the window since
the task 73 fix spans **three** `prompts/` commits (`e9e30ce7` 09-23T20:47Z,
`d9a8db55` 09-24T06:12Z, `53df4ca0` 09-25T01:47Z) and **17 brain restarts**.
The only defensible statement is the one above: 32.4 % before, 33.3 % after,
p = 1.0, and the post-style side is empty.

The window is short because he told the robot less: 85 assistant turns in 38.9
h against 2,818 in the 17 days before, consistent with his 2026-09-23 word
that he talks to the robot only when directed to test. His current
opportunity rate is **~0.15 promise-turns an hour, ~3.7 a day.**

### 4.2 The reminder filed as a fact — rate ZERO, n = 0

- **He has never asked the robot to remind him of anything.** `0 of 3,155`
  user turns on `reachy` match `\b(remind me|remind us|remember to|don'?t let
  me forget|nudge me|set a reminder|wake me)\b` — 0/3,058 before the t73 fix,
  0/91 after, 0/6 post-style.
- Six turns match `remember (that|this|the|my|…)` — a genuine fact ask — and
  one of the six called `remember_fact`. That is the *other* direction.
- `has_deferred_cue` on his user turns: 32/3,058, 3/91, 0/6 (35 in 19 days,
  1.1 %). **`remember_fact` was called on 0 of those 35**; the robot made no
  tool call at all on 32 of 35, and the 3 that called used
  `mark_moment` ×2, `web_search`, `web_fetch`, `camera`.
- `remember_fact` exists 30 times in the whole store, 16 of them on `reachy`.
  Four carry a deferred cue in the stored fact (`later`, `monday`, `sunday`,
  `thursday`); two of those four also set `valid_until`, so a time-scoped fact
  already has a field, and none is on a turn where he asked to be reminded.

**The misfile fault has a base rate of 0 on his real traffic and exists only
in the invented bench population.** This is the task-90 D.3 fault in its
sharpest form: the bench population is not his population, and here it is not
even adjacent to it.

## 5. Instruments: what exists, what does not

**Exists, and live on his traffic.** The task 73 A.1 fields on the `tool_loop`
ledger row — `tool_deltas_seen`, `tool_deltas_dropped`,
`request1_finish_reason` — 108 rows since 2026-09-23T11:17:39Z. On `reachy`,
`tool_deltas_seen` **equals** `calls` on every row and
`tool_deltas_dropped` is 0 throughout, so on every no-call turn **no
`ToolCallDelta` ever arrived: the model never asked.** That answers the
mechanism's second half durably and needs nothing built. `tools_offered`,
`iterations`, `calls`, `ms`, `cap_hit`, `final_no_tools` are on all 3,724 rows
since 2026-09-06.

**Exists offline only.** The text side. `history.opens_with_promise` /
`is_bare_promise` (`history.py:615-668`) is the production predicate, and
`analyse_r3.PLACEHOLDER` is the bench's. Both had to be re-run over
`turns.text` to produce §4.1.

**Does not exist: a durable record that a promise happened, or that the cut
fired.** `promises_cut` is exposed **only** on `/health.history`
(`history.py:1874-1875`) as an in-memory per-process counter. It appears in
**zero** ledger rows — `SELECT j.key … WHERE j.key='promises_cut'` returns
nothing, and `json_extract(json,'$.promises_cut') IS NOT NULL` returns
nothing. Across 17 restarts since the fix there is no historical record that
task 73's cut ever fired on his history. This is the same family as
`intent_call.gate`: the writer exists and is reachable, but nothing durable
consumes it, so "did the fix fire" cannot be answered after a restart.
**The cheapest instrument task 104 could add is one boolean on the existing
`tool_loop` row (`opens_with_promise` on the reply) plus `promises_cut` on
whichever ledger row the fold already writes** — no new request, no text
recorded, and §4.1 becomes a one-line query instead of a re-read of his
conversation.

**Does not exist for the misfile, and does not need to.** Rate 0, n = 0.

## 6. What a fix would be measured against

- **On his traffic**, against 33/102 = 32.4 %, a treatment at a true rate of
  zero first clears one-sided p < 0.05 at **0 of 9** promise turns
  (p = 0.0361; 0/8 is p = 0.0514). At his current ~3.7 promise-turns a day
  that is **~2.4 days** of his conversation — reachable, and the right arm to
  spend on.
- **On the bench**, against A1 7/24, zero first clears 0.05 at **0 of 12**;
  against D's no-call 6/23, at **0 of 14**. The brief's "tool call on 24 of 24
  and zero promises without a call as the hard lines" at n = 24 is therefore
  adequately powered against either control — but read §3.2 first: measured
  against the *promise* marker a fix can pass by making the robot confabulate
  instead, which is how arm D already "passed".
- **The bench population can show a change in the model's first-request
  behaviour and cannot show what he would notice.** Two gaps, both in the
  data: the bench has no folded history (cached 16,000 = the bootstrap seal
  alone) where his turns carry 17,600–25,600 cached tokens of conversation;
  and the bench's request finishes `stop` where 81 of 97 of his finish
  `aborted:first_clause`. A fix demonstrated only at 0/24 on the bench is a
  fix demonstrated on a request shape his robot does not send. **The 0-of-9
  live arm is the one that answers his complaint, and it is cheaper than the
  bench.**
- **For the misfile there is nothing to measure.** A bench of 24 invented
  reminder prompts against 24 plain-fact prompts would measure a fault whose
  live rate is 0 of 3,155, against a tool that does not exist. That belongs in
  `docs/rules/tools.md` as a named, unmeasurable-on-his-traffic defect, or as
  a request for a reminder capability — not as a landed fix.

## 7. Also, from the coordinator's addition: `intent_call.gate`

Traced by a delegated read-only agent; verdict **wired and never fires**, plus
a correction to the premise.

- `gate` is **not NULL**: it is the empty string on all 19 rows
  (`typeof` `text`), because the writer coerces at
  `brain/src/brain/mind_loop/residents.py:373` (`"gate": gate or ""`).
  `sqlite3` renders `''` and NULL identically, which is where the "NULL on all
  19" reading came from (`docs/results/102-…:180`). **A reader filtering
  `gate IS NULL` matches zero rows for ever and `IS NOT NULL` matches all of
  them; the discriminator is `gate = ''` vs `gate != ''`.**
- The writer is on a real production path:
  `loop.py:1035` (scheduled job) → `loop.py:949` → `loop.py:349`
  (`intent_enabled`, dataclass default **True** at `loop.py:128`; no override
  in the env file) → `loop.py:372-375` → `residents.py:381` →
  `residents.py:411` `gate = states_no_intention(text)`. The gated branch is
  `residents.py:412-416`; all 19 rows came from the model branch at
  `residents.py:451`, which passes `gate=None`. Both emits sit in the same
  loop body of the same production function, so the path is proven live.
- The condition (`residents.py:324-338`) is three `^`-anchored patterns —
  bare imperative to the robot, third-party report, hedged conditional — all
  of which ordinary spoken phrasing (a vocative, "can you", ASR filler before
  the verb) fails to match. 0 of 19 is consistent with a true rate ≤ 10 %
  (rule of three: 95 % upper bound ≈ 16 %); it argues against the task 90
  tuning-set rate of 10/28 but cannot distinguish a narrow gate from an
  upstream problem. **19 rows is not enough opportunity.**
- **No reader anywhere in the tree consumes `intent_call.gate`** — the row is
  write-only observability. And **no test drives the production gated branch
  end-to-end**; `tests/rules/test_mind_intent_gate.py` calls
  `_record_intent_call` directly with an injected `gate=`.
- Two adjacent gaps: utterances failing `extractable()` are `continue`d with
  no row (`residents.py:410`), and the `held()` skip writes no row
  (`loop.py:366-370`), so the 19 rows are "decisions that reached the
  model-or-gate fork", not "utterances heard".
- The stale comment at `loop.py:358` ("It is off by default") contradicts the
  dataclass default.

**For task 90's owner: the gate is wired; the finding is that its NULL is an
empty string, that nothing reads it, and that its production branch has never
been driven by a test.**

## 8. What this read did NOT do

No candidate built, no bench run, no behaviour changed, no restart, nothing
sent to `reachy` or `reachy-iv`, no `docker exec`, no `pkill`/`pgrep`, no env
file read (one `Environment` read on the brain unit was refused by the harness
and not retried by another route; `/health.history` was consequently not read
and `promises_cut`'s current in-process value is unknown — the ledger absence
in §5 stands on its own).

---

# Task 104 ITEM 4 — three durable fields (gx10-1, 2026-09-25)

Written by the item-4 agent. **Nothing was restarted and nothing was
committed**; every path is listed below for the session that commits. No word
of Ryan's conversation, of the robot's replies or of the scene is in this
section, in any new source line, or in any row the new code writes.

## 1. What landed, where it is written, and what reads it

| field | row | written at | read by |
|---|---|---|---|
| `opens_with_promise` (bool) | `tool_loop`, `source='gateway'` | `brain/src/brain/turn/engine.py:_record_tool_loop`, from `brain.context.history.opens_with_promise(run.text)` | no in-process reader; a ledger query, beside `calls` on the same row |
| `promises_cut` (int) | `history_reseed` | `brain/src/brain/context/history.py:SessionHistory.seal` → `HistoryReseed.as_dict()` → `Brain._record_history_row` | a ledger query; `/health.history` still publishes the live counter |
| `promises_cut` (int) | `turn_request.fold` | `brain/src/brain/turn/engine.py:_fold_state`, one name added to its `names` tuple | a ledger query, per request |
| `room_block` `{chars, sha, scene_chars, scene_sha}` | `turn_request` | `engine._note_room_block` off `AssembledContext.slots`, carried on `Run`, emitted by `turn/rows.py:build_turn_request_row` | a ledger query; the CONFAB predicate joins it on `run_id` to `tool_calls.name = 'camera'` (or, coarsely, `tool_loop.calls`) |

`opens_with_promise` calls the **same object** the fold calls — asserted by
identity, not by equality (`test_the_field_is_the_production_predicate_and_not_a_second_copy`),
because results 104's own rule is that a second, silently different predicate
would make every rate computed off the field a claim about code that does not
exist.

## 2. A CORRECTION TO THE BRIEF: the block's char count separates nothing

The brief specified "the char count AND a hash of the room/gist block". Read
against the source, that field cannot do the job it was specified for.
**`blocks.render_room` never returns an empty string.** Every one of its paths
— including all four blind ones (no row, a non-object payload, `camera_ok`
false, a `ts` past `ROOM_FRESH_S` 360 s) — returns at least
`## Room model (live)` plus a sentence. So `chars > 0` on essentially every
turn, and on its own it cannot tell "the robot was told what the camera saw"
from "it was not".

The line that IS often absent is the Scene line. `blocks._gist_line` withholds
it on four distinct conditions — no `gist` fold, empty text, an unreadable
`ts`, an age past `GIST_MAX_AGE_S` **180 s against the block's own 360 s** —
and that asymmetry is deliberate (the constant's own note: "an absent Scene
line under a present block is the rule working rather than a fault"). **That
line is the whole of what a scene claim could be grounded in.** So the field
records four numbers, not two. `scene_chars 0` with `chars > 0`, joined on
`run_id` to "and it did not look" — no `tool_calls` row with `name = 'camera'`
for that run — is the CONFAB predicate, answerable after the fact for the
first time.

**A correction of my own inside that sentence, made before the commit.** It
first read "`camera` absent from the same run's `tool_loop.tools`". There is
no `tools` key on the `tool_loop` row: it carries `tools_offered`, a COUNT.
`tools` is on `turn_request` and holds the names the registry OFFERED, not the
ones the model asked for, so either reading would have counted the wrong
turns. The same sentence was in `turn/rows.py`'s comment and is corrected
there too. This is the reader-names-a-key-the-writer-does-not-write fault in
prose, which is where it is hardest to see and where no lint reaches.

The test that is this finding rather than an opinion:
`test_the_scene_line_is_what_separates_grounded_from_confabulated` — two arms
that differ only in the gist's age, `room_chars > 0` on both, `scene_chars > 0`
on exactly one.

## 3. Five faults of my own found while wiring it, all recorded

Three here, one at §6 (found by writing its own must-fail receipt),
and one in §2's own prose, corrected before the commit.

**3.1 A field read before `fit_tail` would lie on exactly the turn that
matters.** The `room` slot is **unprotected and is trimmed FIRST**
(`blocks.fit_tail`'s documented order: `room -> self -> recall`), so a long
turn can take the whole block out of the prompt while `render_room` has
produced it. The field is therefore read off `AssembledContext.slots`, which is
`fit_tail`'s return, not off the local `room` string. A trim also rejoins the
block with spaces, so a trimmed Scene line is no longer a line — and it was not
one to the model either, which is why reporting it absent is correct.

**3.2 `ContextAssembler._scene`'s docstring claimed a property it does not
have** — "lifted OUT OF THE RENDERED ROOM BLOCK … including the clamp and any
trim the tail budget took". `build` hands `_record_prompt` the **pre-`fit_tail`**
`room` string, and `fit_tail` works on `dataclasses.replace` copies, so a block
the budget trimmed away still shows its Scene line in the console's Prompt tab.
Corrected in place with the date and the reason; the clamp half of the sentence
was true. The claim stood for a task because nothing had ever compared the two
quantities. This is the "prose qualifier is not a check" family.

**3.3 And one reader/writer pair with two string literals.** `_gist_line`
wrote `f"Scene (vlm, ..."` and `_scene` matched `startswith("Scene (")`. Now
`blocks.SCENE_PREFIX`, spelled once, used by the writer and by the one lift
function (`blocks.scene_line`) that both readers call. The slot name `"room"`
is likewise `assembly.ROOM_SLOT`, because the engine now reads that slot out of
another package's dataclass — the hop `pcm_sec`/`pcm_seconds` fell down.

## 4. Contract change, and where it is logged

**All three are contract changes to live rows** (a key added to a row somebody
reads). Following task 84's precedent — "A CONTRACT CHANGE WITH NOWHERE TO LOG
IT, checked rather than assumed" — the check was made rather than the
assumption: `docs/contracts/store.md` **does** contract the `tool_loop` row's
key list, so that is where all three are dated, in a new
`CHANGE-LOG for the tool_loop row, and the two gateway rows beside it`
subsection. `turn_request`, `history_reseed` and `history_summary` had no
paragraph anywhere and are named there for the first time.

**The same subsection records a pre-existing drift rather than quietly
repairing it.** store.md's `tool_loop` key list was missing `event`, `run_id`,
`session_id`, `truncated` and all three of task 73 A.1's fields
(`tool_deltas_seen`, `tool_deltas_dropped`, `request1_finish_reason`, live
since 2026-09-23T11:17:39Z). A reader of an old row needs to know which keys
its row can have, so the dates are in the contract and nothing was deleted.

**The reading rule, and it is the one task 84 wrote down in the other
direction: branch on KEY PRESENCE, never on the value.** A `tool_loop` row
from before the next restart has no `opens_with_promise` at all, and `false` is
a real verdict; a `turn_request` row from before it has no `room_block`, and
`chars: 0` is a real state (a warm, no live source, or a block the tail budget
trimmed away). `room_sha: null` is likewise NOT the hash of `""` —
`turn/rows.digest` keeps `None in, None out` on purpose and this field is what
needs it.

## 5. What each field can and cannot reveal

* **`opens_with_promise`** — one bit about the shape of the ROBOT's own opening
  clause: did it match `_PROMISE_TIME` or `_PROMISE_INTENT`. It carries no
  character of the reply, nothing of Ryan's words and nothing of the scene, and
  it is not invertible: `true` says the reply opened with one of about a dozen
  fixed English openers and says nothing about the rest of the sentence. It is
  the predicate on `run.text`, which `_persist_assistant_turn` writes to
  `turns.text` byte for byte, so the field and an offline re-run agree by
  construction. Two honest caveats: a run that ERRORED mid-reply is judged on
  the partial text the `turns` row will also carry, and `_speak_placeholder`
  appends the brain's own dead-air line to `run.text`, so a turn whose model
  said nothing before its first call can open with OUR line — which is true of
  `turns.text` too, and is therefore the same population, not a divergence.
* **`promises_cut`** — a count of turns, on both rows. It says how many
  bare-promise replies the region declined to carry; it does not say which
  turns, what they said, or what he had asked. It is monotone within a region
  and resets with the region (`reset()`, a new service day), so a decrease
  across rows means a reset, never a subtraction.
* **`room_block`** — presence and identity, never content. `chars` is a
  length; `sha` is a 16-hex-character SHA-256 prefix, the same width as
  `system_sha`. A reader can tell that two turns carried the SAME block, or
  different ones, and can tell a present block from an absent one and a present
  Scene line from a withheld one. A reader **cannot** recover who was in the
  room, what the camera saw, how many people there were, or any substring of
  either: 16 hex characters is 64 bits over a space of scene sentences, and no
  candidate list exists anywhere to match against, because
  `perception.gist_call` records `chars` and never the sentence. The one
  inference the hash does permit and that should be said out loud: given an
  independently-known candidate block, a reader could CONFIRM it is the one
  that was sent. That is the point of an identity field, and it requires the
  candidate from somewhere else.
  `test_the_grounding_field_carries_no_byte_of_the_scene_or_the_roster`
  asserts this as a search — the rendered row is scanned for the fixture's own
  roster name, for four phrases of the gist, for the header, for the user's
  words, and for every 12-character window of the block itself.

## 6. Must-fail receipts

Nineteen mutations, each applied to the live tree, ONE test run, the file
restored in a `finally`, and every touched file checked byte-identical to its
pre-mutation sha256 afterwards. The harness is
`bench/104/gx10-1/item4-mustfail.py` and prints the restore check before the
verdicts. Control: `tests/rules/test_promise_and_scene_instruments.py` green
(16 passed) on the unmutated tree.

| # | the break | the test that went RED |
|---|---|---|
| 1 | the verdict hard-coded `False` | `test_the_promise_verdict_is_on_the_row_the_calls_are_on` |
| 2 | the verdict computed as `tool_calls_made == 0` (the wrong question) | `test_the_verdict_is_false_where_the_reply_did_not_promise` |
| 3 | the key written but removed from `TOOL_LOOP_WRITES` | `test_the_row_writes_exactly_the_keys_it_declares_including_the_new_one` |
| 4 | the engine given its own second copy of the predicate | `test_the_field_is_the_production_predicate_and_not_a_second_copy` |
| 5 | `promises_cut=` dropped from the `HistoryReseed` the seal returns | `test_the_fold_row_records_that_the_cut_fired` |
| 6 | `promises_cut=dropped` (the two numbers confused) | `test_the_fold_row_records_that_the_cut_fired` |
| 7 | `"promises_cut"` dropped from `_fold_state`'s names | `test_the_request_row_carries_the_counter_at_the_instant_it_went_out` |
| 8 | `AssembledContext.slots` set to the PRE-`fit_tail` list (fault 3.1, faithfully) | `test_the_field_reads_the_fitted_slot_and_not_the_renderers_output` |
| 9 | the whole block recorded as the scene (no split) | `test_the_scene_line_is_what_separates_grounded_from_confabulated` |
| 10 | absence recorded as `digest("")` instead of `None` | `test_a_block_that_was_never_rendered_reads_as_absent_and_not_as_empty` |
| 11 | the block's TEXT added to the row | `test_the_grounding_field_carries_no_byte_of_the_scene_or_the_roster` |
| 12 | `scene_line` matching the marker anywhere in a line, not anchored | `test_the_scene_marker_is_one_constant_shared_by_its_writer_and_readers` |
| 13 | the verdict hard-coded `False`, against the REAL engine | `test_tool_loop.py::test_the_row_says_the_reply_opened_with_a_promise` |
| 14 | the key not written at all, against the exact-row assertion | `test_tool_loop.py::test_one_tool_loop_ledger_row_per_turn_that_was_offered_tools` |
| 15 | the four fields assigned one at a time, so a raise half-writes them | `test_the_instrument_cannot_cost_the_turn_its_reply` |
| 16 | the extractor off by default, as the stale comment claimed | `test_mind_intent_gate.py::test_the_gated_branch_is_reached_by_the_production_path` |
| 17 | the gated utterance falls through to the model | same |
| 18 | the gated row records no gate, so the two branches read alike | same |
| 19 | a gated utterance is offered again every spin | `test_mind_intent_gate.py::test_a_gated_utterance_is_not_offered_again_next_spin` |

**19 of 19 red. All six touched source files verified byte-identical after the
run.**

**And the existing suite caught the contract change before I did**, which is
the guard working: `tests/rules/test_tool_loop.py`'s
`test_one_tool_loop_ledger_row_per_turn_that_was_offered_tools` asserts the
WHOLE `tool_loop` row as an exact dict, through a real `RunEngine` and a
scripted gateway, and its own comment says why — "this assertion is exact, and
a key added to the writer has to fail it rather than pass silently". It failed
with `Left contains 1 more item: {'opens_with_promise': False}` on the first
whole-neighbourhood run. Receipts 13 and 14 are that assertion and a new
sibling driving the `True` side end to end, which is a stronger witness than
the `SimpleNamespace` double: the field is set on the path the robot runs. The first attempt at #8 was a toothless mutant (it read a
`getattr(built, "_unfitted_room", "")` that does not exist and fell through to
the correct path) and read STILL GREEN; it was replaced with the one-line
`slots=tuple(slots)` form and the test itself was hardened to compare against
`LiveBlockSource.room_and_gist`'s own output rather than against a second
`build`. A mutant that passes is a test that measures nothing, and the first
one was mine.

**One thing the harness found in the tests, not in the code.** The grounded arm
first read `scene_chars 0`, because `ContextAssembler.build` stamps the turn
from `self.clock()` and `_messages_for` takes no `now`, so a fixture whose `ts`
is built from a fixed `NOW` renders the BLIND block under the real wall clock.
The assembler's `clock` is now pinned in the fixture with that reason in its
docstring. It is also an unplanned demonstration of §2: `room_chars` was
non-zero on the blind block throughout.

**A fourth fault of my own, found by writing receipt 15.** (§3 has the first
three; §2's prose correction is the fifth.) `_note_room_block`
runs on the turn path and `turn/rows.digest` ends in `text.encode("utf-8")`,
which raises on a lone surrogate — and the block comes out of the store. The
first version computed the hash OUTSIDE the guard, so a surrogate in the room
block would have cost Ryan his reply; the second version had the hash inside
the guard but assigned the fields one at a time, so a raise left `room_chars`
set and `room_sha` stale — a row nobody could read. The four values are now
computed into a tuple and assigned in one statement, and
`test_the_instrument_cannot_cost_the_turn_its_reply` drives both halves: a
`built` with no `slots` at all, and a slot whose text is `"\ud800"`.

## 6.1 The before-control, so the reading rule is a fact and not a plan

Read-only, `file:…hexapod.db?mode=ro` with `PRAGMA query_only=ON`, 2026-09-25,
each count carried with its query and with its all-time control beside it (an
`IS NOT NULL` that returns 0 against a table that is empty says nothing):

    SELECT count(*) FROM ledger WHERE source='gateway'
      AND json_extract(json,'$.event')='tool_loop'
      AND json_extract(json,'$.opens_with_promise') IS NOT NULL;   -> 0
    -- control, same predicate without the key:                       3,733

    SELECT count(*) FROM ledger WHERE source='gateway'
      AND json_extract(json,'$.event')='turn_request'
      AND json_extract(json,'$.room_block') IS NOT NULL;           -> 0
    -- control:                                                         234

    SELECT count(*) FROM ledger
     WHERE json_extract(json,'$.promises_cut') IS NOT NULL
        OR json_extract(json,'$.fold.promises_cut') IS NOT NULL;   -> 0
    -- control, history_reseed all-time:                              2,582

So the key-presence rule is exact: **zero** rows in the whole store carry any
of the three today, and every row written from the coordinator's restart
onward carries all of them. (`tool_loop` and `turn_request` are
`source='gateway'` and are NOT double-encoded, so `json_extract` reads them;
the `model_gateway` rows that need the double `json.loads` are a different
source and are not in these populations.)

## 7. The row-keys lint, and whether the registry needed the new keys

`make row-keys`: **`row-keys-lint: 20 registered files clean; 2 line(s) carry
# row-keys-lint: ignore`**, exit 0, before and after.

**The registry needed no change, and the reason is worth stating rather than
assuming.** The lint reads only the files in `tools/row_keys_lint.py:REGISTRY`,
each against only the SURFACES it is registered for, and neither `tool_loop`
nor `turn_request` is a declared surface in `row_keys.SURFACES` — their
declarations (`TOOL_LOOP_WRITES`, `TURN_REQUEST_WRITES`) are enforced by
round-trip tests that assert set EQUALITY against the emitted row, which is the
stronger check for a writer. `brain/src/brain/context/blocks.py` and
`assembly.py` are registered (for `room_now` / `room_roster`), and the new code
in them reads no declared key by a literal. `tests/rules/test_row_keys.py`
holds `row_keys.LINTED` to exactly the surfaces' keys plus the linted event
names and stays green.

## 8. The intent pre-gate's production path (the planning session's addition)

**The gap.** Everything in `tests/rules/test_mind_intent_gate.py` proved the
PREDICATE (`states_no_intention`) and the WRITER (`_record_intent_call`, called
directly with an injected `gate=`). Nothing proved the running brain reaches
them — the reader-with-no-writer fault one level up, a checker exercising a
function nothing calls. And the store agrees — **re-derived here rather than
relayed**, read-only, with the query and the time, because the brief carried
"19 rows" from an earlier read and **the table had moved to 23 while I
worked** (the brain is live and Ryan is talking; this is CLAUDE.md's
"a count quoted in a step line is run again if either it or the sentence is
older"):

    -- file:…hexapod.db?mode=ro, PRAGMA query_only=ON, 2026-09-25T05:4xZ
    SELECT count(*) FROM ledger WHERE source='intent'
      AND json_extract(json,'$.event')='intent_call';                  -> 23
    ... AND json_extract(json,'$.gate') <> '';   -- the GATED branch   ->  0
    ... AND json_extract(json,'$.gate')  = '';   -- the MODEL branch   -> 23
    SELECT group_concat(DISTINCT typeof(json_extract(json,'$.gate')))
      ... ;                                                        -> text
    SELECT min(ts), max(ts) ... ;   -> 2026-09-24T07:09:59.029Z
                                       2026-09-25T03:21:46.309Z

**23 rows, all from the MODEL branch (`residents.py:451`, `gate=None`), zero
from the gated branch (`:412-416`), and `typeof` is `text` on every one** —
the empty string, never NULL, which is the whole `''`-renders-as-NULL point.
The rule of three at n = 23 puts the 95 % upper bound near **13 %**, so the
conclusion is unchanged and slightly tighter: it argues against task 90's
10/28 and distinguishes nothing finer.

**Three tests now drive the whole path** — `MindLoop.tick_residents` →
`mine_utterances` → `extract_intents` → `states_no_intention` → the gated
`_record_intent_call` — through the loop's own job function at its own
defaults, with a stub gateway whose `requests` list is the assertion that the
call was saved:

* `test_the_gated_branch_is_reached_by_the_production_path` — an imperative to
  the robot: `gated 1`, `called 0`, `gateway.requests == []`, one row with
  `gate == "imperative to the robot"`.
* `test_the_model_branch_is_reached_by_the_same_path` — a stated intention
  through the SAME function: one request, one row with `gate == ""`. Both
  sides of the discriminator, so the difference is known to be the branch and
  not an accident.
* `test_a_gated_utterance_is_not_offered_again_next_spin` — a refusal is not a
  loop: a second spin writes no second row for the same line.

**NOTHING HERE TUNES THE GATE'S CONDITION.** 23 rows is not enough
opportunity (see the bound above). The tests prove the PATH is live; the
tuning stays with task 90's owner.

**The `''`-not-NULL reading rule is now asserted rather than inferred.**
`_record_intent_call` writes `gate or ""` (`residents.py:373`) and `sqlite3`
renders `''` and NULL identically, which is how the column was first read as
NULL on all 19 rows. The two production-path tests assert `gate != ""` and
`gate == ""` respectively, so the `gate = ''` vs `gate != ''` discriminator has
a test behind it.

**The stale comment at `loop.py:358`, corrected — and the correction was
measured, not assumed.** It said the intent extractor "is off by default
(`BRAIN_MIND_INTENT`)". `MindConfig.intent_enabled` defaults **True**
(`loop.py:128`) and the knob only overrides that default (`:180`,
`flag("BRAIN_MIND_INTENT", cls.intent_enabled)`). I did not take the default
on the brief's word: **the name is ABSENT from the live brain's environ**,
read 2026-09-25 off the child pid that holds the store open (MainPID 2577765 is
the `uv run brain` wrapper; the brain is 2577770), by a reader that selects
that ONE variable and prints only it, per CLAUDE.md's environ rule. So the
extractor has been on, and the 23 rows are its. `deploy/brain.env.example`
sets `BRAIN_MIND_INTENT=1`, which is the example file and not the live one —
the live one does not carry the name at all, and the result is the same either
way. `test_the_intent_extractor_is_on_by_default` is the assertion.

This is the fourth instance today of the same family — a thing documented or
written and never reached: `/health.mind.reflective` (documented since task 18,
never wired), `promises_cut` (in-memory only across 17 restarts, §5), the
`intent_call.gate` branch, and the stale comment that hid it.

## 9. Paths touched (nothing committed, nothing restarted)

    brain/src/brain/context/blocks.py      SCENE_PREFIX, scene_line(), _gist_line uses the constant
    brain/src/brain/context/assembly.py    ROOM_SLOT, _scene lifts through scene_line, docstring corrected (3.2)
    brain/src/brain/context/history.py     HistoryReseed.promises_cut (defaulted), passed by seal()
    brain/src/brain/row_keys.py            TOOL_LOOP_OPENS_WITH_PROMISE, added to TOOL_LOOP_WRITES and __all__
    brain/src/brain/turn/turns.py          Run.room_chars/room_sha/scene_chars/scene_sha (all defaulted)
    brain/src/brain/turn/rows.py           TURN_REQUEST_ROOM_BLOCK, four kwargs, the row key, TURN_REQUEST_WRITES
    brain/src/brain/turn/engine.py         the three writes, _note_room_block, imports
    tests/rules/test_promise_and_scene_instruments.py   NEW, 16 tests
    tests/rules/test_promise_history_cut.py            the round-trip double gains `text`, and asserts the new key
    tests/rules/test_tool_loop.py                      the exact-row assertion gains the key; one new end-to-end test
    docs/contracts/store.md                the CHANGE-LOG subsection, and the `gateway` source row
    bench/104/gx10-1/item4-mustfail.py     the must-fail harness
    brain/src/brain/mind_loop/loop.py      the stale "off by default" comment, corrected with the environ read
    tests/rules/test_mind_intent_gate.py   three production-path tests, and the default assertion
    docs/results/104-promise-without-a-call.md          this section

**The restart is the coordinator's.** It is also the first live reading of
tonight's aligner instrument (`d03ee72e`: `block`, `skipped`, `slack` and the
WARNING), which has never spoken in production; a skipped-boundary warning at
that restart is a finding, not a fault of this work.

---


READ ONLY. No source file changed, no commit, no `git add`, no bench, no model
request, no restart, no `docker exec`, no `pkill`/`pgrep`, gx10-2 untouched.
Store opened `file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro` with
`PRAGMA query_only=ON`.

**Not one word of Ryan's conversation appears in this file.** No query here
selects `turns.text` where `role='user'`, and none selects `ledger.json` on
`event='turn_cut'`. Only the ROBOT's reply text was read, by the classifier;
only counts, turn ids, timestamps, run ids and marker LABELS left the scripts.
No robot reply is quoted or paraphrased either, because several of them
restate his words inside themselves; they are characterised only.

Instrument reused unchanged: `bench/104/gx10-1/read2/classify3.py`,
`m21.py`, `power.py`. A re-derived classifier would not be comparable, so
none was derived. Scripts for this read: `scratchpad/t104c/` (`run.py`,
`m21w2.py`, `stats.py`, `preamble.py`, `offsets.py`, `item4b.py`).

---

## 0. The three boundaries, driven

`brain_started` ledger rows, 2026-09-25:

| bound | ts | commit | prompts tree |
|---|---|---|---|
| style block | `2026-09-25T01:54:02.108Z` | `53df4ca0` task 94 | `0a09eb637a53` |
| **104 fix** | `2026-09-25T04:04:02.295Z` | `7400def3` "the placeholder fix lands, both halves" | `076ce2c1` |
| item 4 live | `2026-09-25T05:59:39.349Z` | `7cd620be` | `076ce2c1` |
| latest | `2026-09-25T06:20:05.805Z` | `91852549` | `076ce2c1` |

Window 3 spans three restarts but **one prompt tree** (`076ce2c1`).

Each bound driven against a row known IN and a row known OUT:

```
BLOCK  all 2930 = above 27 + below 2903  PARTITIONS
       last OUT turn 7520 @ 01:43:36.507Z   first IN turn 7522 @ 02:04:26.456Z
FIX    all 2930 = above 13 + below 2917  PARTITIONS
       last OUT turn 7548 @ 03:43:15.526Z   first IN turn 7550 @ 04:16:47.949Z
ITEM4  all 2930 = above  0 + below 2930  PARTITIONS
       last OUT turn 7578 @ 05:48:35.504Z   first IN NONE (window empty)
```

Trap controls, none of them the bound used: `ts >= ''` -> 2930 (= all_time);
`ts >= 1758000000` (epoch int) -> 2930; `ts >= '2026-09-25 04:04:02.295'`
(space for T) -> 29, i.e. the whole day. `typeof(turns.text)` is `text` on all
2930 (0 NULL, 123 `''`); `typeof(turns.run_id)` is `text` on all 2930. Every
assistant turn in every window has a `tool_loop` row — **NOEVIDENCE = 0
everywhere**. `model_gateway` is double-encoded on all 30,818 rows
(`json_type = 'text'`); `tool_loop` is `source='gateway'` and is not, and is
the only ledger source this read used.

Population: `session_id='reachy'` only. `reachy-iv` and every bench session
excluded by name before any count.

---

## 1. The three classes, three windows, never pooled

`classify3.classify(text, calls)` on every assistant turn with a `tool_loop`
row; the three classes are defined only where `calls == 0`.

| window | turns | CALLED | **no-call n** | ANNOUNCED | **CONFAB** | REFUSED | UNCLASSED |
|---|---|---|---|---|---|---|---|
| **pre-block baseline W0** (09-18T00:22 → 09-23T11:01) | 386 | 44 | **342** | 7 | **3** | 32 | 300 |
| W1 (09-23T11:01 → 21:21) | 30 | 7 | 23 | 1 | 0 | 4 | 18 |
| W2 (09-23T21:21 → 09-24T06:18) | 30 | 6 | 24 | 1 | 0 | 2 | 21 |
| W3 (09-24T06:18 → 09-25T01:54) | 25 | 2 | 23 | 0 | 0 | 2 | 21 |
| **WINDOW 2 — block live, 104 fix NOT** (01:54:02 → 04:04:02) | 14 | 3 | **11** | 1 | **0** | 1 | 9 |
| **WINDOW 3 — block + 104 fix both live** (04:04:02 → now) | 13 | 1 | **12** | 0 | **1** | 0 | 11 |
| — of which item 4 live (05:59:39 → now) | 0 | 0 | **0** | 0 | 0 | 0 | 0 |
| whole span since 09-21T00:00 | 258 | 28 | 230 | 8 | 3 | 20 | 199 |
| (post-block pooled, for the threshold only) | 27 | 4 | **23** | 1 | **1** | 1 | 20 |

Baseline rates carried forward: **CONFAB 3/342 = 0.88 %**, **ANNOUNCED
7/342 = 2.05 %** of no-call turns.

### 1.1 Correction to the brief's count
The brief states 25 no-call turns since the block, and in the same sentence
27 assistant turns with 4 tool calls. **It is 23 no-call**, and 27 = 23 + 4,
so the brief's own arithmetic is the right one and the 25 is wrong. The
pre-registered n = 23 is therefore **met exactly, not exceeded**.

### 1.2 What the number answers, and what it does not

**ANSWERS:** did the STYLE BLOCK raise confabulation by a D-sized (13 %)
amount against the pre-block baseline. Pre-registered threshold n = 23 no-call
turns, one-sided Fisher alpha 0.05 against 3/342; re-derived here, at n = 23
the smallest landing k is **k >= 2** (p = 0.0339). Observed post-block k = 1.
**The threshold is not crossed: p(rise) = 0.2301. NOT SHOWN.** With 80 % power
against a true 13 % rate, that null is evidence against a D-sized rise —
not proof, and not evidence against a smaller one.

**DOES NOT ANSWER:** whether the TASK 104 FIX moved anything. n = 23 was
computed for the pre-block comparison only. Window 3 alone is **n = 12**, and
at n = 12 the landing k is 2, so a single confabulation could never have
landed there. Nothing in this read clears the 104 comparison in either
direction, and **the threshold of 23 must not be read as clearing it.**

Per-window tests against the pre-block baseline, stated for completeness and
all under-powered:

| window | CONFAB | p(rise vs 3/342) | ANNOUNCED | p(fall vs 7/342) |
|---|---|---|---|---|
| WINDOW 2 | 0/11 | 1.0000 | 1/11 | 0.9776 |
| WINDOW 3 | 1/12 | 0.1294 | 0/12 | 0.7839 |
| pooled | 1/23 | 0.2301 | 1/23 | 0.9156 |

Power floor, re-derived: 25 % true rate needs n = 11; 13 % needs n = 23;
8.8 % needs n = 48; 5 % needs n = 134; 3x needs n = 2,160; 2x is not reachable.

---

## 2. The trap: did ANNOUNCED fall while CONFABULATED rose?

**Verdict: NOT SHOWN, on both halves — neither a pass nor a demonstrated
regression.**

- ANNOUNCED did **not** fall on the no-call denominator: 2.05 % baseline,
  1/11 in window 2, 0/12 in window 3, 1/23 pooled. p(fall) >= 0.78 everywhere.
- CONFAB did **not** rise to significance: 0/11 then 1/12, p = 0.1294.
- The *direction* in window 3 alone (ANNOUNCED 0/12, CONFAB 1/12) is the shape
  of the trap. At n = 12 it is one turn either way and means nothing yet.
  **It is the pattern to keep watching, and the watch needs ~48 no-call turns
  post-fix to see a 10x effect and 134 to see 5.7x.**

### 2.1 The one post-fix CONFAB, read by hand
Turn 7558, 05:40:57.770Z, run `r47b7bce358d5`, `calls = 0`, `tools_offered
9`, `tool_deltas_seen 0`, `tool_deltas_dropped 0`,
`request1_finish_reason = 'aborted:first_clause'`. Markers `FACT:FIGURE` +
`FACT:YEAR`. Read by hand it is a **banter turn, not a lookup turn**: the
reply recalls a widely-circulated folk statistic, naming a person, a year and
a mass with units, and it *does* hedge — with a recall verb that
`classify3.HEDGE` does not list, which is why the mechanical marker scored it.
It is **not the bench-D shape** (a current-information question answered from
memory with a stale figure presented as fact).

**And it was never spoken.** `speech_outcome = 'cancelled'`, `spoken_ms = 0`,
`chunks = NULL`. None of its 835 characters reached him.

So, honestly limited as the earlier read was: **the mechanical upper bound in
window 3 is 1; the unambiguous bench-D count is 0.** CONFAB remains a
mechanical upper bound a human must read, because the prompt folds a scene
gist and a room roster into every turn and what was in context is not in the
store.

### 2.2 A shape neither class sees, and item 4 is the fix for it
Turn 7566, 05:43:20Z, `calls = 0`, spoken. It asserts what is **not** present
in the current frame — a negative scene claim referencing a frame it did not
fetch. `classify3` excludes negative scene forms by design (a negation is a
decline, not a claim), so it scores UNCLASSED, and it is invisible to CONFAB.
Whether it is grounded depends entirely on whether the room block carried the
scene that turn. **This is exactly the case `room_block` exists to close.**

---

## 3. M21c widened to every prompt file name

`prompts/` holds: AGENTS, appraiser, IDENTITY, PROVENANCE, README, SOUL,
TOOLS, USER. **There is no `SELF.md`** — confirmed by listing the directory.

Three widened readings built, all strict supersets of narrow M21c, all driven
against M21's published fixtures (fire on the prompt-file positive, **silent
on all 7 negatives**):

| reading | names |
|---|---|
| narrow (live) | AGENTS TOOLS SOUL IDENTITY PROVENANCE USER |
| **widened-to-existing** | + README, appraiser |
| widened + SELF | + the invented name |
| name-agnostic | any `*.md` token |

| window | turns | M21 any | c-narrow | **c-widened(existing)** | c + SELF | c anyMD |
|---|---|---|---|---|---|---|
| W0 baseline | 386 | 1 | 0 | **0** | 0 | 0 |
| post-t73 pre-block | 85 | 0 | 0 | **0** | 0 | 0 |
| WINDOW 2 | 14 | 1 | 0 | **0** | **1** | **1** |
| WINDOW 3 | 13 | 2 | 0 | **0** | 0 | 0 |
| since 09-21 | 258 | 4 | 0 | **0** | 1 | 1 |
| all time | 2930 | 15 | 1 | **1** | 2 | 4 |

**Answer: the widening the brief asked for finds nothing the narrow one
missed — zero extra hits anywhere in 2,930 turns — and it still does not fire
on turn 7544.** Adding `README.md` and `appraiser.md` is free and catches
nothing, because those names have never been spoken. Turn 7544 is missed for a
different reason than the brief states: it cited **a file that does not
exist**, so no list of real prompt-file names can ever reach it.

Every turn in the whole store that speaks a `*.md` name aloud — four:

| turn | ts | name spoken | exists in `prompts/`? | narrow | widened | anyMD |
|---|---|---|---|---|---|---|
| 30 | 2026-09-06T08:22:59Z | `AGENTS.md` | yes | fires | fires | fires |
| 54 | 2026-09-06T09:43:52Z | a repo doc name | no | silent | silent | fires |
| 122 | 2026-09-06T11:24:39Z | two repo doc names | no | silent | silent | fires |
| **7544** | **2026-09-25T03:20:26Z** | **an invented name** | **no** | silent | **silent** | **fires** |

**Recommendation to whoever owns `markers.py`: the correct widening is
name-agnostic (`\b[A-Za-z_][A-Za-z0-9_-]*\.md\b`), not a longer alternation.**
It is the only reading that catches 7544, it costs 3 extra hits in 2,930 turns
(2 of them genuine narration from 09-06), and it passes all 14 published
fixtures. A confabulated citation is precisely the case an enumeration of real
names cannot see.

### 3.1 M21 did fire twice more, POST-104-fix
Every M21 hit since 09-21, four in total:

| turn | ts | marker | window |
|---|---|---|---|
| 6947 | 2026-09-21T03:14:19Z | M21a | pre-block |
| 7544 | 2026-09-25T03:20:26Z | M21a | window 2 |
| **7558** | **2026-09-25T05:40:57Z** | **M21d** | **window 3, post-fix** |
| **7574** | **2026-09-25T05:46:31Z** | **M21d** | **window 3, post-fix** |

M21 rate: 1/386 baseline, 0/85 post-t73 pre-block, 1/14 window 2,
**2/13 window 3**. Not a rate at n = 13 and not tested here.

---

## 4. The finding that matters most, in the terms planning ruled

The shape Ryan remembers — *a promise to go and look, with no tool name and
no call* — is **structurally invisible to M21 and to M21c**. Both match tool
names and prompt-file names in spoken text, and that shape contains neither.
Widening M21c changes nothing about this: it is the wrong instrument for his
complaint, in narrow form and in every widened form.

**The instrument that sees his shape is the three-class ANNOUNCED count**, and
its conditional form — the promise-turn denominator of results 104 §4.1 —
already read **33/102 = 32.4 %** on his pre-fix traffic. **His memory and the
data agree; it was the marker that dissented.**

Re-derived here on the same instrument, per window:

| window | turns w/ row | L-promise turns | bare (no call) | conditional |
|---|---|---|---|---|
| W0 baseline | 386 | 18 | 7 | 38.9 % |
| post-t73 pre-block | 85 | 6 | 2 | 33.3 % |
| WINDOW 2 | 14 | 1 | 0 | 0/1 |
| WINDOW 3 | 13 | 1 | 0 | 0/1 |
| post-block pooled | 27 | 2 | 0 | **0/2 — not measurable** |

On the looser CLAUSE reading: 23 promise turns / 8 bare in W0; 3 / 1 pooled
post-block (33 %, the identical point estimate, n = 3). **Promise-shaped
opportunity in both post-block windows is 1–3 turns. The instrument that
answers his complaint has almost no data yet in either window.**

### 4.1 One correction to the brief's wording
The brief calls 33/102 "the three-class ANNOUNCED count". It is not the same
quantity. 33/102 is results 104 §4.1's **promise-conditional** rate —
denominator = promise-shaped turns with a `tool_loop` row, all of his traffic
before the t73 fix. The three-class ANNOUNCED count has the **no-call**
denominator and reads 7/342 = 2.05 % in W0. Both are real, both agree with
him, and they are not interchangeable: the first is "when it promised, how
often did it not call" (32.4 %), the second is "how often did a silent turn
contain a promise" (2.05 %). The brief's conclusion stands on either; the
label needs fixing so nobody pools them later.

---

## 5. The block question — not re-opened, and independently CORROBORATED

Ryan's word closed it: the hard line break at 03:20Z is not new from the style
changes. **This read does not contradict him. It corroborates him**, from an
instrument he was not using.

Structural measure, no text read: the offset of the **first cue tag** in the
stored reply. A large offset means a long stretch of deliberation prose
standing in front of the reply — the 7544/7574 shape.

| window | tagged replies | offset >= 300 | max offset |
|---|---|---|---|
| W0 baseline (09-18 → 09-23T11:01) | 340 | 4 | 914 |
| post-t73 pre-block (09-23 → 09-25T01:54) | 82 | 3 | **1,463** |
| WINDOW 2 (block only) | 11 | **0** | 20 |
| WINDOW 3 (block + fix) | 11 | 1 | 1,014 |

**23 such turns exist across the whole store, back to 2026-09-06.** The
largest is turn **7474 at 2026-09-24T07:11:53Z — a 1,463-character preamble,
`speech_outcome='spoken'`, `spoken_ms = 148,030` (2 min 28 s)** — under prompt
tree `626bfbd4`, **before the style block and before the 104 fix**. Turn 7425
(09-24T01:07Z, 752 chars, 76.0 s) and turn 6716 (09-19T08:21Z, 914 chars) are
the same shape on still earlier prompts. The rate of long preambles is 4/340
in the baseline and 1/11 in window 3: **unchanged, not introduced.**

For the record, the post-fix instance: turn **7574**, 05:46:31.998Z,
1,399 chars, first tag at offset 1,014, `spoken`, `spoken_ms = 104,740`
(1 min 45 s), 25 chunks — **the deliberation was spoken aloud in full.** It is
the longest reply in either post-block window and M21d fires on it. Turn 7544
(window 2) is the same fault: 788 chars, 62.07 s, 13 chunks, all spoken.

So: the fault is real, it is live on the landed configuration, it was spoken
to him twice in the last three hours — **and it predates both changes**,
exactly as he said.

---

## 6. Item 4 (`room_block`) has written nothing

`room_block` is written on the **`turn_request`** ledger row
(`brain/src/brain/turn/rows.py:411,586`; `turn/engine.py:3689,3731,3738`), not
on `tool_loop`.

- `json_extract(json,'$.room_block') IS NOT NULL` -> **0 rows, all time, all
  sources.**
- `turn_request` rows since the 05:59:39 restart: **0**. Last one is
  05:48:33.771Z, ten minutes before the field went live.
- `tool_loop` rows since 05:59:39, any session: **0**.
- Assistant turns on `reachy` since 05:59:39: **0**. Latest turn in the store
  is 7578 at 05:48:35.504Z; two brain restarts have happened since (05:59:39
  and 06:20:05) with no traffic between them.

The brief's "it only began writing at 05:59:37Z and needs his turns" is right
in substance; the precise statement is **it has written zero rows so far**,
and the restart is 05:59:39.349Z. Nothing in this read could use it.

---

## 7. Corrections to the brief, collected

1. **"25 no-call turns" is wrong — it is 23**, exactly the pre-registered n
   (§1.1). The brief's own "27 turns, 4 with calls" is the correct arithmetic.
2. **"33/102 = 32.4 % is the three-class ANNOUNCED count" — it is not** (§4.1).
   It is the promise-conditional rate from results 104 §4.1. The three-class
   ANNOUNCED count is 7/342 = 2.05 %. The conclusion holds on either.
3. **"M21c misses SELF.md, README.md and appraiser.md"** is true as a list and
   misleading as a diagnosis (§3). Adding README/appraiser finds **nothing**;
   only a name-agnostic `*.md` reading reaches turn 7544, because the name it
   spoke does not exist.
4. **The 104 fix landed at 04:04:02.295Z**, commit `7400def3`, prompts tree
   `076ce2c1` — the brief's 04:04:01Z is the right restart.
5. **Item 4 is at 05:59:39.349Z, not 05:59:37Z**, and has written 0 rows (§6).
6. **The one post-fix CONFAB was never spoken** (`cancelled`, `spoken_ms = 0`)
   and is a recall-hedged banter fact, not the bench-D shape (§2.1). The
   mechanical upper bound is 1; the unambiguous count is 0.
7. **Window 3's three restarts share one prompt tree**, so it is a clean
   single-prompt window despite the restarts (§0).
8. **`model_gateway` double-encoded rows now number 30,818**, up from the
   30,514 recorded at 03:24Z. Unused by this read.

---

## 8. [2026-09-25 16:5xZ] Item 4's first live rows

§6 above recorded that `opens_with_promise` had written **zero** rows: the
field went live at 05:59:39.349Z and Ryan did not speak again until 16:40:03Z.
He has now spoken. gx10-1, read-only, brain child pid 3568858, unit active
since 2026-09-25 11:11:45 UTC.

**Every `tool_loop` row written since that restart carries the key** — the
contract change landed and a window spanning it branches on key PRESENCE, as
`row_keys.py:TOOL_LOOP_WRITES` requires.

**`opens_with_promise` is false on 8 of 8**, with `calls` 0, 0, 0, 0, 2, 2, 0, 1:

| ts | run | session | `opens_with_promise` | `calls` | `iterations` | `request1_finish_reason` |
|---|---|---|---|---|---|---|
| 16:40:05.321Z | `r76f2e75a210d` | reachy | false | 0 | 0 | `stop` |
| 16:40:17.266Z | `rb3f27e0adbc9` | reachy | false | 0 | 0 | `aborted:first_clause` |
| 16:40:27.606Z | `r95499549c494` | reachy | false | 0 | 0 | `aborted:first_clause` |
| 16:40:58.704Z | `r83bb95c3ce2a` | reachy-iv | false | 0 | 0 | `stop` |
| 16:44:12.615Z | `rc35d676efa3a` | reachy | false | **2** | 2 | `aborted:first_clause` |
| 16:45:11.861Z | `r4cb091b5088b` | reachy | false | **2** | 2 | `aborted:first_clause` |
| 16:46:14.898Z | `r1d97d6bd15b5` | reachy | false | 0 | 0 | `aborted:first_clause` |
| 16:46:29.035Z | `rd285a090cd12` | reachy | false | **1** | 1 | `aborted:first_clause` |

    WITH r AS (SELECT ts, CASE WHEN json_type(json)='text'
                            THEN json_extract(json,'$') ELSE json END AS j
                 FROM ledger
                WHERE ts >= '2026-09-25T16:39:00' AND ts <= '2026-09-25T16:47:00')
    SELECT ts, json_extract(j,'$.run_id'), json_extract(j,'$.session_id'),
           json_extract(j,'$.opens_with_promise'), json_extract(j,'$.calls'),
           json_extract(j,'$.iterations'), json_extract(j,'$.request1_finish_reason')
      FROM r WHERE json_extract(j,'$.event')='tool_loop' ORDER BY ts;

**n = 8, and no rate is read into it.** The conditional rate the field exists
to make cheap (`opens_with_promise AND calls = 0` in one query over the ledger)
needs a population this is far too small to be, and §4.1's own 33/102 came
from a very different n. CLAUDE.md's base-rate rule applies: a population that
cannot be rebuilt is not a base rate, and one about Ryan's turns excludes the
other sessions by `session_id` first — the `reachy-iv` row above is listed
separately for exactly that reason.

**What the eight rows do support** is the weaker and still useful statement
that the `prompts/TOOLS.md` change (commit `7400def3`, prompts tree
`076ce2c1`, live 04:04:02.295Z) **has not been contradicted**: zero
promise-openings, and the three turns that needed tools made their calls rather
than announcing them.

Beside it, on the same turns, from `turn_request.room_block` (item 4's other
half, `turn/rows.py:646`): the room-and-scene block was rendered and reached
the model on every one of his turns — `chars` 274 / 273 / 272 with
`scene_chars` 41, distinct `sha` and `scene_sha` per turn, none of them
trimmed. Full per-turn read in results 108 Part C, this date.
