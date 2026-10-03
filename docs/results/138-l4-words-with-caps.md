# Results 138: E3, L4 words with caps, and the Tier B bench of the interpretation job

**Box:** gx10-2 builds; gx10-1 lands. **Brief:**
`docs/tasks/138-l4-words-with-caps.md`. **Plan:** E3; designs 3.8 and 3.9.
**Written:** 2026-10-03, this box's `date -u`. **Raw:** `bench/138/`.

**NOTHING SPEAKS.** `BRAIN_SOCIAL_SPEECH` and `BRAIN_SOCIAL_INTERPRET` are both off
in code and absent from gx10-1's `brain.env`. Part A is on this box's tests only;
Part B is a measurement of one Tier B call and arms nothing.

## 1. Part A: the two jobs that are built, and the third that is not

`brain/src/brain/social/l4.py`. Design 3.8's three jobs: **words** and **scene
interpretation** are here; the **stream of thought** is loom and reverie as they
are today and this task touches neither — the name exists in `rows.L4_JOBS` so a
census can say the third is somebody else's rather than missing.

### 1a. The caps are derived by query, and the words cap is arithmetic

Design 3.5 sets the rule for the refractory ("by query over `social.act`") and a
rate is the same problem: a counter in the process is forgotten at a restart, and a
restart mid-hour would hand the job a fresh six. So `used_this_hour` counts the
job's own `social.l4` rows over the window, through migration 0016's index on
`(source, json_extract(json,'$.event'), id DESC)`.

**`L4_CAPS[words]` is computed, not typed:** `int(L4_WINDOW_S //
RUNG4_REFRACTORY_S)`. "The rung-4 refractory's rate" is a rate, and 6 written beside
a 600 is two numbers to keep in step.

Three decisions inside the cap, each with a reason a reader can check:

* **only ADMITTED rows count.** A refusal is not a model call, and counting it would
  make a capped hour cap itself harder the more often it was asked — the record
  changing the behaviour it records.
* **an unreadable ledger returns the CAP**, not zero: an unreadable hour is not an
  empty one, and the cost of failing closed is one deliberation while the cost of
  failing open is an uncapped robot for as long as the ledger stays unreadable.
* **a row that cannot be dated is not counted**, which is the fail-OPEN direction
  here and deliberately so: such a row can only come from an older build's writer,
  and the alternative is an undatable row capping the robot for an hour it cannot
  prove.

### 1b. Words is ONE Tier A call

Ruled 2026-10-03 after I put both readings to planning. The remark turn **is** the
deliberation: E2's submitter puts it on Ryan's own session, so it carries his
prefix — which is why words is Tier A and the interpretation is not — and the run's
reply is the words. The brief's earlier "nothing submitted" reading would have cost
a second Tier A call per remark, one of them possibly while he is mid-sentence,
and it was withdrawn.

So **`stay_silent` means the robot chose not to speak, not that nothing was
submitted**: the run happened and the row says which. That is the honest account of
a one-call design.

**The seam is one parameter.** L4's deliberation frame rides the SYSTEM position of
E2's turn (`submit(..., system_context=WORDS_FRAME)`) and E2's fixed marker stays
the user-position text. The submitter reads nothing in the reply, so one module
decides what the outs ARE.

**`STAY_SILENT` is `deliver.SENTINELS[0]` reused**, never respelled, and it is
checked BEFORE `INSTEAD`: a reply carrying both is declining, which is the quieter
reading of an ambiguous answer and the direction this layer errs in. An EMPTY reply
is also a decline, because this brain persists `""` for a SILENT run.

**`INSTEAD: <n>` is anchored and the rung is a NUMBER**, the vocabulary the gate,
the act row and `bid.compose` already use; naming the rungs in words would be the
second vocabulary this repo keeps paying for. A 4 or 5 in an `INSTEAD` reads as
WORDS, since "something smaller" naming a speech rung is not smaller and acting on
it would be the model choosing its own ladder.

### 1c. The interpretation job

Tier B, ambient priority, **no frame** (design 3.8 allows one and phase F has it),
and a CLOSED `kind` with a one-line note that is ours. Its input is the scene row
and the opening row; its output is a kind and a LENGTH.

**The prompt carries counts and enums this module BUILDS, not the scene row copied
through.** A text-bearing field added to either row tomorrow cannot arrive in a
prompt, because nothing is passed along: `scene_brief` reads a fixed set of keys and
derives the counts. A whitelist is the wrong instrument for a reader — it drops the
field that answers the question (results 118 8.1a) — and the right one for a writer
that must never carry words.

**`interruptible` is excluded on purpose.** Task 132 measured it agreeing with
itself 3 times in 19 on byte-identical frames and 135 demoted it to telemetry.
Feeding one model's unreproducible output to another as fact is how a number nobody
can reproduce acquires authority.

**An unknown kind is `unparseable`, not `unclear`.** "The model said something we do
not have" and "the model could not tell" are different facts, and mapping the first
to the second would hide an engine that ignored the enum. **An abort is named apart
from a failure**, because an abort is the priority system working and a census that
read the robot's good manners as an error rate would measure the wrong thing.

### 1d. The gate widens to 0-5, and mute does not come back as a veto

Ruled 2026-10-03: `rows.BUILT_RUNGS` is `(0, 1, 2, 3, 4, 5)` and is the one place
that set lives. Until now the gate refused 4 and 5 with `rung_not_built` — a
refusal a census can read rather than a silence — and the refusal stays for anything
outside the set, which is now any rung nobody has designed.

**The plan's "mute blocks rungs 4-5" is struck and does NOT return with the
widening.** RYAN-DECISIONS 27 makes mute a stop-LISTENING state, and 137 kept it as
the 1800 s post-unmute DAMPER. A test drives a muted robot with a rung-4 candidate
through the gate to the words job, and a second asserts that a candidate which
cannot afford 8 is refused on COST rather than on mute — which is the assertion that
tells a damper from a veto.

**`bid` cannot perform a speech rung**: `compose(4)` and `compose(5)` return no
parts, so `initiate` declines them structurally rather than by a check somebody
could edit away. Pinned, because the gate now chooses those rungs and two performers
of one rung would write two act rows for one remark.

The costs are **8 and 14**, Ryan's ruling, corrected in results 136 on the same day
this task would have been priced by the stale table.

### 1e. Two faults my own tests found

| # | what | how |
| --- | --- | --- |
| 1 | three INVENTED scene keys — `SCENE_N_PRESENT`, `SCENE_N_ATTENTIVE`, `SCENE_AGE_S` — none of which exists | grepped the writer's module instead of trusting what I had typed; the real row is `{people (a list), conversation (a dict), activity, interruptible}` and the counts are derived from the list |
| 2 | **a clock-domain crossing in the cap** | the rows were aged against `ledger.ts`, which the STORE stamps, while the window came from the clock the job was given |

Fault 2 is the same shape as migration 0019's and was found the same way — by a test
that injected a clock. **In production both are wall clocks and agree to the
millisecond, so it was not wrong in the field; it was UNTESTABLE, which is worse.**
The row now carries the job's own `ts` in epoch seconds and the cap ages against
that: 135's rule in a new place, and the writer stamps from the clock its reader
uses.

### 1f. Part A's audit

`bench/138/mutate_138.py`: **22 mutants, 0 holes**, anchor counts asserted 1 before
any patch and the baseline run green before each mutant. Output in
`bench/138/mutants-138.txt`. The mutants worth naming are the ones that would be
silent in production: the cap counting refusals, the cap ageing against the wrong
clock, mute becoming a veto on the speech rungs, the speech rungs priced at the
stale table's 12 and 20, and arming speech starting the interpretation job too.

## 2. Part B: THE PRE-REGISTERED READING RULE, written before the bench runs

**This section is committed BEFORE the bench exists**, which is what makes it a
prediction rather than a description — 136's lesson, in the planning session's
words: *a bench that chose its own bands afterwards would be describing its output
rather than testing a prediction.*

### 2a. The question

What one interpretation call costs on this box's Tier B (`call_ms` p50, p90, max;
completion tokens; parse failures), and **whether the closed vocabulary survives the
model's variance**.

### 2b. The reading rule

| # | reading | the test |
| --- | --- | --- |
| 1 | the `kind` is CONSUMED by anything only if the duplicate arm agrees with itself on **at least 17 of 20 pairs** | the same scene bytes twice, nonadjacent; agreement is the two kinds being equal |
| 2 | below 17 of 20 the `kind` is **telemetry**: written to its row, read by nothing, and E3 ships saying so | the 135 ruling's shape, and 132's precedent where `interruptible` agreed 3 times in 19 |
| 3 | `call_ms` is **reported, not passed or failed** | results 102's classifier on this engine read p50 370, p90 525, max 710; an interpretation call is longer and the figure is the measurement |
| 4 | a parse failure rate above 1 in 40 is a **finding about the schema**, not noise | the closed enum is the thing under test |

**The power line.** 20 pairs is the n, and at a true self-agreement of 0.95 the
binomial chance of seeing 17 or more is 0.98, while at 0.75 it is 0.23 — so the rule
separates a stable vocabulary from an unstable one and will not pass a coin-flip
field. At 17 of 20 the 95 % interval on the true rate is about 0.62 to 0.97, which is
why 17 is a floor for CONSUMING the field and not a claim that it is 0.85 reliable.

### 2c. What the bench will and will not do

* **Ambient-priority HTTP calls to the ALREADY-RUNNING Tier B on
  `192.168.200.2:8004`, and nothing else.** Nothing is started, stopped, reloaded or
  recreated. Ruled with the planning session before the run.
* **The speech units are named first, and one of them is why.**
  `tts-qwen3-vc.service` **Requires** `tier-b-qwen36-a3b.service` and
  `tier-b-qwen36-a3b-watchdog.service` is **BoundBy** it — so stopping Tier B would
  take the robot's voice down with it. `stt-nemo-speech.service` (`:18801`) and
  `stt-second-pass.service` (`:18804`) are the ears and are untouched.
* **The body is production's, built by production's own code**: the bench calls
  `l4.interpret_request` and the gateway's own `_body`, so it cannot drift from what
  the robot would send. `chat_template_kwargs.enable_thinking` is `False`, which is
  `JsonRequest.thinking`'s default — CLAUDE.md's n = 1 lesson, where a dry run that
  omitted it burned 200 tokens into an empty content field.
* **The key is read by a non-executing parser** from `~/.config/hexapod/
  speech-box.env` (`VLLM_API_KEY`), never sourced, never printed, never on a command
  line. The 2026-09-20 rotation is why.
* **Instruments:** `/metrics` on `:8004` before and after; the per-request `_count`
  deltas (queue, prefill, inference) kept only when **each is exactly 1**, so a row
  that shared its window with another request is dropped as contaminated rather than
  averaged; and this box's own 1 Hz record across the run.
* **40 distinct scenes and 20 duplicate pairs, interleaved and nonadjacent**, with
  every scene built by calling 131's own writer (`SceneTask.compute` over a seeded
  `room_now`) rather than hand-written.

## 3. Part B's result: the rule passes at exactly 17 of 20, and it passes by DEGENERACY

Run `2026-10-03T06:36:54Z` to `06:38:07Z`, 60 ambient calls to the already-running
Tier B on `192.168.200.2:8004`. Nothing was started, stopped or reloaded; the speech
units were named first and are in the raw output. Raw:
`bench/138/interpret.json`, log `bench/138/interpret-run.log`, script
`bench/138/bench_interpret.py`.

### 3a. The table

| | |
| --- | --- |
| calls | **60** (40 distinct scenes, 20 repeats placed nonadjacently) |
| kept | **59** |
| dropped as contaminated | **1** — position 41, where all three `_count` counters moved by **2** |
| errors / parse failures | **0 / 0** |
| `call_ms` | p50 **859**, p90 **1131**, max **1346** |
| completion tokens | p50 **44**, max **74** |
| duplicate pairs agreeing | **17 of 20** |

**`call_ms` is reported, not passed or failed**, as rule 3 pre-registered. Against
results 102's classifier on this same engine (p50 370, p90 525, max 710) an
interpretation call is **about 2.3× the p50 and 2.1× the p90** — consistent with its
longer prompt and a 44-token structured answer, and the figure is the measurement.

**The keep rule earned itself on the first run.** One row in sixty had all three
counters move by 2, meaning another consumer shared its window — this box's Tier B
also serves TTS — and it was dropped rather than averaged in (task 53 F2's lesson,
where one row in twelve was contaminated and announced itself three ways).

### 3b. The verdict as pre-registered, and why I am not acting on it

**The rule says CONSUMED: 17 ≥ 17.** I am not moving the threshold — that is the
whole point of having written it first. But the result does not mean what the rule
was built to mean, and the split that shows it is this:

| the 20 pairs | count |
| --- | --- |
| agreed, **both sides `unclear`** | **14** |
| agreed on an informative kind | **3** (`looking_for_something` ×2, `settled_in`) |
| disagreed | **3** — and all three are an informative first answer collapsing to `unclear` on the repeat (`looking_for_something`→`unclear`, `resting`→`unclear`, `resting`→`unclear`) |

**Conditioned on the first answer being informative, the field reproduces itself 3
times in 6.** The 17 of 20 is carried by a constant: `unclear` is **45 of the 59
kept calls, 76 %**. That is the same shape as task 132's `interruptible` (3 of 19 on
byte-identical input) and it is the fault CLAUDE.md names from the other side — *a
reading that is constant across arms in which the measured thing demonstrably
changed is a broken reader, not agreement.*

**So the pre-registered rule was insufficient, and that is a finding about the
rule.** It measured self-agreement without conditioning on informativeness, and a
field that answers one value three times in four passes it on arithmetic. Written
after the fact and labelled as such: a reproducibility rule for a CLOSED vocabulary
needs a second clause — **agreement conditioned on the first answer not being the
"cannot tell" value**, at its own threshold — or a degenerate field clears it.
Recommended for whoever writes the next one; the rule as it stood is in § 2b
unedited.

**My recommendation on the field itself: do NOT consume it.** `kind` ships as
TELEMETRY — written to its `social.l4` row, read by nothing — which is what § 2b's
rule 2 would have said at 16 of 20 and what the conditioned split says at 17.

### 3c. But the degeneracy may be the PROMPT being honest, not the model failing

The system prompt ends *"If the numbers do not distinguish the kinds, answer
'unclear' — that is a real answer and the right one more often than it looks."* A
model answering `unclear` 76 % of the time on these scenes may be doing exactly as
told, and the reading that follows is about the DESIGN rather than the model:

**the scene row may not carry enough to distinguish design 3.8's seven kinds.** What
reaches the prompt is a count of people, how many are attentive, the gist's activity
enum, the conversation state, the scene's age and the opening — and nothing in that
set separates "settled in" from "resting", or "about to leave" from
"focused on something", except the activity enum, whose own discrimination task 132
recorded as **"not established"** pending gx10-1's empty-room control.

Two things follow, and neither is this task's to settle:
* the interpretation job's vocabulary is **wider than its evidence**. Either the
  input grows (the frame is phase F's, deliberately not here) or the vocabulary
  narrows to what counts and an activity enum can actually separate.
* **this bench cannot tell the two explanations apart**, because its scenes are
  synthetic: at most two people, an activity set from a fixed rotation (declared in
  the script), and no real gist fold behind it. The arming is where real scenes
  decide it, and the measure is the `unclear` share per hour against this 76 %.

### 3d. What the run touched

Ambient HTTP only. `tts-qwen3-vc.service` **Requires** `tier-b-qwen36-a3b.service`
and the watchdog is **BoundBy** it, so stopping Tier B would have taken the robot's
voice; nothing was stopped. The ears (`stt-nemo-speech` on `:18801`,
`stt-second-pass` on `:18804`) were untouched and active throughout, and the box's
own 1 Hz record (`hexapod-1hz.service`, `~/.local/state/hexapod/1hz/`) covered the
whole window — referenced rather than duplicated, because two samplers of one
quantity is two things to reconcile. `/metrics` was captured whole before and after
and is in the raw JSON.

The body was built by **production's own code** — `l4.interpret_request` and the
gateway's `_body` — so it cannot drift from what the robot would send;
`chat_template_kwargs.enable_thinking` is `False`, which is `JsonRequest.thinking`'s
default. The API key was read from `~/.config/hexapod/speech-box.env` by a
non-executing parser, never sourced, never printed, never on a command line.

## 4. The gates, and what is owed at the arming

`gates138`, one transient `--user` unit on a still tree at `fbebf677` (rewritten by
the final rebase to `2ee1ecb1`; the TREE is what was tested:
`a87bbead374fe44d5eed8ac570c8842fe131ca5b`), 06:39:48Z to 07:25:54Z, **all four
exits 0**: lint 0; test 0 with **7525 passed**, 23 skipped, 2 deselected, 1 xfailed;
test-orders 0 across three seeds each 7525; test-clock 0 with the 5 known artefacts
at +30, +180 and +400. 0 dirty lines either side, cgroup outside the terminal scope,
zero pytest on the box at the start. Raw: `bench/138/gates138-receipt.txt`.

The replay gate reads **3 skipped, 0 passed** on this box, as it has all phase: the
two recordings live only in gx10-1's `~/bench-archive/31/` under the 5 MB rule, plus
the SEV detector's cv2 overlay. This task touches no perception code.

On origin, verified by `merge-base --is-ancestor` after the push: **`e24f9877`**
(Part A), **`e925dd64`** (this file's Part A and the pre-registration), **`2ee1ecb1`**
(Part B). The three pre-rebase hashes named in the commit messages were rewritten by
the final rebase, which is why the tree id is the thing the receipt pins.

### 4a. Untested rules, named as untested

* ~~Nothing arms the words job.~~ **NARROWED 2026-10-03 by E3.1, not struck.**
  `social/perform.py` is the hand-off: a `Gate.decide` dict in, rungs 0-3 to
  `bid.initiate`, 4 and 5 to `l4.words`, `speech_off` with the knob off, and the
  `social.act` row for a remark written from what the words job reports. All four of
  the brief's sequences are driven on it directly with REAL gate decisions.
  **What is still unwired is one level up: nothing calls `Gate.decide` in
  production.** That was the actual gap -- not a missing line at a junction but the
  junction itself: D2 shipped the gate, D3 `initiate`, E3 the words job, and nothing
  joined them. It is task 139 (the initiate path on `MomentTask`), and
  `test_social_perform.py::test_NOTHING_IN_PRODUCTION_CALLS_THE_GATE_and_this_test_says_so`
  asserts the claim so that it stops being true LOUDLY rather than quietly.
* **The interpretation `kind` is consumed by nothing**, by construction and not by
  promise: the only caller of `l4.interpret` is `tick_interpret`, which hands its row
  to the scheduler, and a grep over `brain/` and `mind/` finds no reader of the field.
  The marker is now on `parse_interpretation` itself (135's shape on `interruptible`),
  carrying the 17-of-20-by-degeneracy figures so the next reader meets them before
  wiring anything.
* **Nothing has run with either knob on**, so Part A is this box's tests only.
* **No remark has ever reached a real engine.** Part B measured the interpretation
  call; the words call is Tier A through E2's submitter and has never been made.

### 4b. Owed at the arming (gx10-1)

The brief's list, plus one this bench earned:

* L4 calls per hour per job against its cap, and the **`capped` share** — how often
  the backstop rather than the gate decided;
* the **`stay_silent` share** and the **lower-rung reroute** count;
* TTFT of Ryan's turns that collide with a words call (results 106's instrument);
* a `/metrics` snapshot before the landing;
* **NEW, from § 3c: the `unclear` share per hour on REAL scenes, against this
  bench's 76 %.** It is the only measurement that can separate "the model cannot
  reproduce its own kinds" from "the scene row does not carry enough to distinguish
  them", and the second is a finding about design 3.8's vocabulary rather than about
  the model.

### 4c. E3.1: the hand-off, and three things its own tests found

`social/perform.py`, and the four sequences the brief named — words spoken,
`STAY_SILENT`, `INSTEAD: 1` rerouted, and muted reaching the words job — each driven
with a **real `Gate.decide` dict** rather than a hand-written one, because a dict this
file invented could carry a key the gate does not write, at the seam where that would
do the most damage.

Three faults the sequences caught, all in code written minutes earlier:

1. **`l4.words` never returned the run id.** `perform` writes the remark's act row and
   needs that id as the join to the `social.l4` row; it was only inside the nested
   `row`. A caller reaching into a record to find what it should have been told.
2. **`perform` passed `answerer=None` to the words job**, so a lower-rung reply read
   as `instead_declined` and the smaller act never happened. "Answer with a lower
   rung, honoured" means PERFORMED, and the third sequence is what said so.
3. **The act row had no declared key set.** Every other row in `rows.py` has one;
   this was found by a test naming `ACT_ROW_KEYS`, which did not exist. `rows.ACT_KEYS`
   is now declared and `test_social_answer.py` holds `act_row`'s own output equal to
   it — which matters more than tidiness, because `perform` is a SECOND writer of that
   shape and two writers of one row is how a census ends up joining on a field one
   side does not write.

Two decisions in the row worth a reader's eye: `clients` is **0 and means nothing**
for a remark (it is `broadcast_robot`'s queued count for a FRAME, and a remark is a
turn on Ryan's session), and `delivered` comes from the **run's own outcome** rather
than from the submission — an act row reading `delivered: true` because a turn was
submitted would be the queued-count-versus-spoken fault in a new place.

### 4d. E3.1's receipt

`gatese31`, 07:43:02Z to 08:29:07Z, still tree at `ad20daf3`, tree
`e18fbe234cf5b568288442092ee4d97096f03950`, **all four exits 0**: lint 0; test 0 with
**7536 passed**, 23 skipped, 2 deselected, 1 xfailed; test-orders 0 across three
seeds each 7536; test-clock 0 with the 5 known artefacts at +30/+180/+400. 0 dirty
lines either side. Raw: `bench/138/gatese31-E3.1-receipt.txt`. The replay gate's 3
skipped, 0 passed on this box is unchanged and named in § 4.
