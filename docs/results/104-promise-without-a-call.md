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
