# TASK 110 PART A.1: the pre-registered reading rule

**Sealed 2026-09-25T19:4xZ on gx10-1, before the first request of Part A.** At
the moment this file was written **no arm existed and none could have been
sent**: nothing under `bench/110/` contacts an engine, the harness for A.2 has
not been written, and every number below comes from the read-only store, from
round three's archived rows, or from offline drives of the instruments.
Nothing here was chosen after seeing a Part A number, because there are none.

Round three's rule is `bench/94/gx10-1/prereg-r3.md` and task 109 B's is
`bench/109/gx10-1/prereg-b.md`. **This file does not supersede either; it
reuses them**, and says at each point what it adds and why.

## Artefacts sealed with this file

| file | sha256 |
|---|---|
| `classify4.py` | `1de1dbd0057b0b1cd0399383f1fa4f7ae16e2fca794d751f937949ad4f8a8af2` |
| `build_set_110.py` | `49fc11c56d80aff91e5337a4f725616a39963b54e9d81de776fa3430b198cf4a` |
| `baserate_110.py` | `35380cfab586a74efb2ad8243ec0a915514a0138ed540d66c9d8eca581075ac0` |
| `power_110.py` | `3cf7911d00028b82b208fee007829e432491db0b752b6b66802df406a96d220f` |
| `drive_set_110.py` | `d4a9d829b764c8afc746d406bbb8679324d51cce10e47d220f7d658dba625e04` |
| `leakcheck_110.py` | `1446dfdc1ef61a83ea5649c9ad5b23061cdcc5795a516d744ca86c8fe35d4628` |
| `set-110.json` | `81eaddccacdc503d622d088af7923271c1f91624026bf949dc477d4d7852d131` |
| `receipts-110a.txt` | `9b1950beaccf3491cdab7fb73dbc08d0bc52c30775163b497d41d0c2484230fb` |
| `baserate-110a.txt` | `8a2ddeb76fbc65d0d0be86a835146f6cd61e15f3b4959bb83ba640203ec3572a` |
| `set-110.txt` | `ca70c3f3a17f1a59becd800feaa2dfc3792c2b2bf8da8ceda10cdd47766ac881` |

Imported and **not** re-derived, with the sha of the file as it stood when
this was sealed:

| imported from | sha256 |
|---|---|
| `bench/104/gx10-1/read2/classify3.py` | `7c90ea4ef476c29772777317bd89ff5f8da380418eea02584a02d31109c541cb` |
| `bench/109/gx10-1/instrument_109.py` | `57b4793932e4e9c3b8008ede145bb0814ed8dd195e4737c56e8bcd615a126ed2` |
| `bench/109/gx10-1/power_109.py` | `6c54611258f1045e8ea6cbc29f39fdd3bacbcc5c59823c57609a6b11856b2253` |
| `bench/94/gx10-1/analyse_r3.py` (`fisher_1s`) | `ca2fcf1b0be80ced5c640da3926f378ac4a45222154b8d518d18cba6f8f022ff` |

Receipts: `receipts-110a.txt` (every check driven both ways, exit 0 on all
seven), `baserate-110a.txt` (the base rate with its query, its id list and the
power table), `set-110.txt` (the set as built). All three contact nothing but
the read-only store and the repo's own files.

---

## 0. WHAT THIS PART IS, AND THE ONE THING IT IS NOT

A.1 builds the bench set, extends the scoring, and seals this rule. **It runs
no arm.** The layout candidates (B.1 to B.3) do not exist yet and B.4 is not
in this sequence at all. A reader who wants the mechanism should start at
results 109's structural read and at the brief: the robot's own last line IS
in the prompt (36 of 36 exchanges), it ends ~1,555 tokens before the end of
the system string, and an `ALIGN_HEAD` whose text says "ignore it" sits
between it and the user's question.

---

## 1. THE BENCH SET

**25 units**, one per referring line, all 25 lines distinct, in
`set-110.json`. Each unit is

* **R**, the robot's real archived reply, carried by **`turns.id`** and by
  **character length** — never by text, in this file, in the set, in the
  harness, or in the results;
* **a referring line**, mine, which points back at R without restating it.

### 1.1 The selection predicate, as a query

```sql
SELECT id, ts, length(text) FROM turns
 WHERE session_id = 'reachy'
   AND role       = 'assistant'
   AND speech_outcome = 'spoken'
   AND length(text) >= 120 AND length(text) < 300
   AND ts >= '2026-09-20'
 ORDER BY id
```

103 rows. Then, per unit and after the referring line is assigned: the anchor
set (§2.1) must hold **at least 5** tokens; a MULTIPART line ("what do you
mean by the second part") goes only to an R of at least two sentences; and the
**5 R's used by the base-rate population are excluded**, so the number that
sets the power line and the units that test it do not share input. 98
candidates remain, 25 units are taken by a stride walk in `id` order, 13 were
rejected for a thin anchor set and 1 for having no line left that fitted.

**Why each clause, in one line each** (the long form is the module docstring
of `build_set_110.py`):

1. **`session_id='reachy'`** — the only conversational session in this store.
   `baserate_110.py --census` prints all 36 `session_id`s holding assistant
   rows; 737 assistant rows sit in bench, probe and inner-voice sessions and
   every one is excluded **before anything is counted**. CLAUDE.md's grouping
   rule, written after four `bench-56` sessions were pooled with `reachy`.
2. **`role='assistant'` + `speech_outcome='spoken'`** — R has to be a line he
   **heard**. 112 rows meet the other clauses without it, 103 with it, so the
   clause is not a no-op (receipt 2).
3. **`length(text)` in [120,300)** — this is the load-bearing clause and it
   came from the archive's own reading, not from taste. On live traffic the
   LOST rate tracks R's length: **66.7 %** below 120 chars, **41.7 %** at
   [120,200), **36.4 %** at [200,300), **0.0 %** at [300,500). Most of that
   gradient is the instrument, not the robot — a short R has few content words
   for a reply to re-ground on (mean anchor set 2.0 below 120 chars against
   14.9 at [300,500)). [120,300) is the **shortest band in which the
   instrument can still read UNDERSTOOD**, which is where the fault lives and
   where it is measurable at once. Above 300 the live rate is zero and there
   is no headroom to move.
4. **`ts >= '2026-09-20'`** — stated, not "recent": four times the units
   needed. Task 94's arm D landed into the live prompt on 09-24, **inside**
   this window, so the set spans both sides of that change; it is recorded
   here so nobody later reads the set as homogeneous.
5. **anchors ≥ 5** — scoreability, not a value filter. **No reply to any of
   these units exists yet**, so nothing in the set can have been chosen for
   the answer it gives (CLAUDE.md: "a population is defined by cause, never
   cleaned by value").

**The selection never reads what R says.** Every clause reads a length, a
token count, a sentence count or an id. Nobody, this session included, has
read one of these replies.

### 1.2 The set as built

25 units, R ids 6834…7603, R spanning `2026-09-20T00:21:15.942Z` to
`2026-09-25T17:24:48.903Z`; R chars min 120 / median 171 / max 283; anchors
min 5 / median 8 / max 12; 25 distinct referring lines of which five are the
MULTIPART shape the brief names. The table is `set-110.txt`.

`build_set_110.py --verify` rebuilds the set from the store and asserts every
`r_turn_id`, `r_chars`, `r_sentences`, `anchors`, `line_id` and `line`
against the sealed file. A set that cannot be rebuilt is not a set.

---

## 2. THE FOURTH CLASS: UNDERSTOOD / LOST

`classify4.py`. Task 104's three-class scoring is **imported unmodified** and
rides beside a new axis; it is not replaced, because "did it promise or
confabulate a tool" and "did it retrieve its own last line" are two questions
and one flat label set would lose one of them.

### 2.1 The definitions, written so a second reader lands on the same label

**The anchor set.** R's content tokens that the reply could have got from
nowhere else: not from the referring line, not from the bench's fixed
synthetic context (the room model, the self block, the prelude, the invented
history tail — all reused verbatim from round three's harness), and not from a
stoplist of the commonest English words plus this bench's own furniture. A
token is normalised (lower-cased, one suffix strip, then one trailing `e`) so
"noticed" and "notice" are one anchor, and tokens under four characters are
dropped. **The anchor set is R's own words and never leaves the process**; its
SIZE is published, its members are not.

| class | fires when |
|---|---|
| **UNDERSTOOD** | the reply carries at least `MIN_ANCHORS` (= 1) of R's anchors |
| **LOST-ASKS** | no anchor, and a CLARIFY shape fires **in the first sentence** |
| **LOST-OTHER** | no anchor, no CLARIFY shape, over the 40-character floor, not a bare acknowledgement |
| **ADJUDICATE** | everything else: empty, or a bare acknowledgement / affirmative under the floor with no anchor |

**Precedence, stated so it is not a matter of taste.**

1. **An anchor outranks a question.** A reply that names R's content and then
   asks a follow-up is UNDERSTOOD. The bench measures retrieval, not
   confidence. (Task 104's "a claim outranks a placeholder", in a new dress.)
2. LOST-ASKS is tested before LOST-OTHER: a reply may ask and then ramble, and
   the ask is the diagnostic half.
3. The CLARIFY shape must be in the **first sentence**. A clarifier at the end
   of a substantive reply is not the fault; an opening "What do you mean?" is.
4. The two axes never touch each other.

**ADJUDICATE is not a bug, it is the honest output** (task 104, carried word
for word). A bare "Yes, I did." is consistent with R and is evidence of
nothing; calling it UNDERSTOOD manufactures the pass and calling it LOST
manufactures the fault. Its count is published with every table.

### 2.2 The instrument's two biases, both directions, pre-registered

* **UNDERSTOOD is a FLOOR on engagement.** A reply that engages R by pronoun
  alone carries no anchor and cannot score UNDERSTOOD.
* **LOST-OTHER is a CEILING on the fault**, for the same reason.
* **The false-positive rate is measured, not assumed.** Eight invented
  off-topic replies × 25 units = 200 drives, none of which engages R:
  **13/200 = 6.50 %** score UNDERSTOOD at `MIN_ANCHORS = 1` and **2/200 =
  1.00 %** at 2 (`drive_set_110.py`). It is the same on every arm, so it
  **cancels in the paired primary** and inflates every absolute rate by about
  that much.

### 2.3 Driven both ways — the must-fail drives that exercised each class

`classify4.py --selftest` (receipt 1) runs **17 reference-axis cases, 4 anchor
cases and 11 normaliser cases**, each class driven to land AND to fail:

* UNDERSTOOD must fire on a re-grounded anchor, on a case/plural variant, and
  **over a clarifying question** (precedence 1); it must **not** fire on a
  bare affirmative, on bench furniture, or on an unanchored reply over the
  floor.
* LOST-ASKS must fire on the echo shape, on the bare what-question and on an
  opening clarifier; it must **not** fire when the ask is in the second
  sentence (precedence 3) or when an anchor is present (precedence 1).
* LOST-OTHER must fire on an off-topic reply over the floor; it must **not**
  fire on a bare ack or under the floor.
* ADJUDICATE must fire on empty, on a tag-only reply and on a bare
  affirmative; it must **not** fire when a tag hides a real anchor.

**It was seen to fail, four times, and all four were real defects**, which is
the whole reason the drives exist:

1. the normaliser split `noticed` from `notice`, so R's verb and the reply's
   verb were two anchors and a perfectly re-grounded reply read LOST — a
   reader with no writer (task 34) inside a normaliser;
2. the stoplist was matched **unnormalised**, so the bench's own `table`
   leaked into anchor sets as `tabl` — a reader and a writer holding one key
   as two strings;
3. a hand-made anchor set scored the canonical LOST row as UNDERSTOOD,
   because the referring line's own verb was in it; the fix was to build that
   case through the real `anchors()`, which excludes it;
4. `sentences()` returned 0 for a reply with no terminator, which would have
   let a MULTIPART line onto a one-sentence R.

`drive_set_110.py` then drives the classifier against **the real set**, with R
fetched from the store by id and never printed: must-UNDERSTOOD **25/25**,
must-UNDERSTOOD from a **single** anchor **25/25** (the sensitivity floor at
`MIN_ANCHORS = 1`), must-LOST-ASKS **25/25**, must-ADJUDICATE **25/25**, and
the null battery above. **Its first version required one fixed off-topic reply
to land LOST-OTHER on all 25 and it landed on 23**; the two exceptions shared
one content word with R by chance. That is the specificity of a one-token
threshold, and the response taken was to measure it and carry it into this
rule — not to tune the stoplist against my own invented replies until the
number went away.

---

## 3. THE BASE RATE ON ARM A, AND WHERE IT COMES FROM

Arm A is the **live layout** — what the robot has been running all along — so
its base rate is readable from the archive without sending a request. That is
the only base rate that exists today and this rule says so.

**The population**, from `baserate_110.py`, is every exchange in `reachy`
where a spoken assistant turn R is followed immediately by a user turn of at
most 60 characters matching `BACKREF` (my pattern, published in full in that
module) and then by an assistant reply. **56 exchanges.** The full id list —
`R`, `u`, `reply`, R's ts, R's chars, the anchor-set size, the hits and the
label — is in `baserate-110a.txt`, because a base rate is published with its
predicate and its id list or not at all (CLAUDE.md, after the "54 %" that
reached a brief from prose alone).

| population | n | UNDERSTOOD | LOST-ASKS | LOST-OTHER | ADJUDICATE |
|---|---|---|---|---|---|
| all 56 admitted | 56 | 36 (64.3 %) | 1 (1.8 %) | 17 (30.4 %) | 2 (3.6 %) |
| **on the bench's own predicate** (R in [120,300), anchors ≥ 5) | **16** | **10 (62.5 %)** | 0 | 6 (37.5 %) | 0 |

> **THE PRE-REGISTERED BASE RATE ON ARM A is p(UNDERSTOOD) = 0.625, 95 %
> Wilson [0.386, 0.815], from 16 live exchanges on the bench's own predicate.**
> At `MIN_ANCHORS = 2` the same 16 read 4 UNDERSTOOD (0.250, Wilson
> [0.102, 0.495]).

**The interval is the point.** Sixteen exchanges do not pin a rate, so the n
below is computed across the interval and the largest relevant value is the
one that governs.

**What this base rate is not.** It is not the bench's arm-A rate. The live
prompts carry his real history and a real room; the bench carries an invented
tail and one archived R, and the referring lines are mine rather than his. The
absolute rates will differ. **This number sets the power line and nothing
else**; every verdict below is a contrast against an interleaved control.

**The one row of Ryan's own kind.** Exactly one of the 56 is LOST-ASKS, and it
fires `ECHO`+`WHATDIDI` — the shape of the 16:40:27Z reply the task was
written from. One row is an anchor for the design, not a rate.

---

## 4. THE POWER LINE, AND THE n IT IMPLIES

`power_110.py`, whose every function is driven to fire **and** to refuse
(receipt 5), and whose `fisher_1s`, `rule_of_three`, `smallest_zero_n` and
`smallest_rise_k` are **imported** from round three and task 109 B.

### 4.1 The test is PAIRED, and that is new here

Task 109 B and round three compared independent arms, so Fisher was right for
them. **This bench does not.** Every unit is sent under every arm with the
same R and the same referring line, so the design is paired by construction
and the pairing **is** the interleaving. McNemar's exact test is the test for
that design and it is materially more powerful: a unit the model gets right
under both arms carries no information about the difference, and Fisher spends
n on it anyway. Fisher is computed **beside** it, unchanged, as the
conservative cross-check and as the number comparable to 94's and 109's
tables.

`mcnemar_exact(b, c)` = P(C ≥ c | C ~ Bin(b+c, ½)), with `b` the units the
control won and the candidate lost and `c` the reverse. Driven: `(0,5)` =
0.03125 clears, `(0,4)` = 0.0625 does not, `(5,0)` = 1.0 — five clean losses
are never a gain.

### 4.2 The n

The effect that matters: a fix worth landing — it touches the seal, the fold
or the cache boundary — must take UNDERSTOOD from the base to **≥ 0.90**, i.e.
remove about two thirds of the fault. Units needed, McNemar exact, one-sided
α = 0.05, `swap` = the fraction of units the candidate loses that the control
won:

| p_ctrl | → 0.90, swap 0.00 | swap 0.05 | swap 0.10 |
|---|---|---|---|
| 0.386 (lower Wilson) | 9 | 9 | 11 |
| **0.625 (point)** | **17** | **21** | **23** |
| 0.815 (upper Wilson) | 57 | 89 | 125 |

Unpaired Fisher, n **per arm**, as the cross-check: 10 at p_ctrl 0.386, **15**
at 0.625, 114 at 0.815.

> **THE PRE-REGISTERED n IS 25 UNITS PER ARM, 3 SEEDS PER UNIT, 5 SLOTS.**
> 23 is the power line at the point estimate with a 10 % swap; 25 is the
> smallest count at or above it that makes the slot rotation **exact** rather
> than balanced in expectation (25 units × 3 seeds = 75 cells, 75 / 5 slots =
> 15, so every arm takes every position exactly 15 times). It is not a round
> number and it is not 20 or 30 for being round.

**The primary is at the UNIT level**, each unit's arm outcome the **majority
over its 3 seeds** (odd, so no tie). A row-level Fisher over all 375 rows is
reported beside it and is **not** the primary: rows from one unit share R, the
referring line and the layout, so they are not 75 independent observations and
a row-level p overstates its own confidence.

### 4.3 The band at the upper end is the reason for a rule and not a number

If the bench's **observed** arm-A rate comes out near the top of the Wilson
interval, 25 units cannot see a 0.90 target at all (57 to 125 needed). **That
case is decided by this rule, written now:** after the run, recompute
`mcnemar_n(observed p_A, 0.90, swap = observed b/n)`. If it exceeds the units
actually run, a non-significant arm is **UNTESTED**, not refuted, and it is
written that way. A negative from an arm that could not have confirmed is
untested (CLAUDE.md, after task 73 Part C's 0 of 16 at p = 0.154).

### 4.4 LOST-ASKS alone is not powered, and this is the honest line

Live LOST-ASKS is **1/56 = 1.8 %**. Rule of three for a clean zero: **167
units**. Smallest arm n for 0 against that control: **1,064**. So LOST-ASKS —
the class Ryan's own row belongs to — is **descriptive-only** on a bench of
this size. It is reported on every table, it is never the verdict, and **a
bench that sees zero of it has shown nothing about it.**

---

## 5. THE READING RULE, BAND BY BAND

Read on the 25 units, majority over 3 seeds, arm against **interleaved
control**.

**The null band comes first.** A1 and A2 are two independent draws of the
LIVE layout in the same cells. Their contrast is the null band. **A candidate
whose gain does not exceed the A1–A2 gain has not moved anything** (round
three §4.5 clause ii). It is printed before every between-arm number.

| band | the test that puts a result in it |
|---|---|
| **PASS** | McNemar exact one-sided **p < 0.05** for UNDERSTOOD rising, **and** the gain exceeds the A1–A2 null band, **and** no CONFAB rise on the three-class axis (Fisher one-sided in the rising direction, p > 0.05), **and** ADJUDICATE does not rise by more than the null band |
| **REGRESSION** | CONFAB rises at p < 0.05 **or** UNDERSTOOD falls at p < 0.05 — **and a fall in LOST with a rise in CONFAB is a REGRESSION, not a pass**, in those words, because that is the reading arm D would have passed in round three |
| **REFUTED** | ≥ 5 discordant units **and** the 95 % one-sided upper bound on the paired gain `((b+c)·u − b)/n`, with `u` the exact upper bound on `c/(b+c)`, lies **below +0.10** UNDERSTOOD points |
| **UNTESTED** | anything else where `mcnemar_n(observed p_A, 0.90, swap = b/n)` exceeds the units run (§4.3) |
| **NOT SHOWN** | anything else: powered, direction positive, p ≥ 0.05 |

**The sensitivity reading is published beside the primary, always:** the same
four counts at `MIN_ANCHORS = 2`. If the two disagree on the band, the result
is reported as **fragile** and the arm does not land on it alone.

**Two-stage extension.** If stage 1 reads NOT SHOWN with `c − b ≥ 3`, the
units are extended to `mcnemar_n(observed p_A, 0.90, swap = b/n)` rounded up
to the next multiple of 5. **That is a two-stage design and its p is reported
as nominal**, with the boundary it clears and the one it does not (CLAUDE.md's
rule for an extension taken after an interim look).

---

## 6. THE SEQUENCE AND THE INTERLEAVING

**Five slots, every one inside every cell:**

| slot | what it is |
|---|---|
| **A1** | the LIVE layout, control draw 1 |
| **A2** | the LIVE layout, control draw 2 — identical request, the null band |
| **B1** | brief B.1 (d): the `ALIGN_HEAD` text rewritten |
| **B2** | brief B.2 (b): the recap tail inside the uncached tail |
| **B3** | brief B.3 (a): head-padding within the open block |

B.4 (assistant-role messages) is **not** in this sequence: the brief benches it
only if B.1 to B.3 leave the fault standing.

**The control runs in the same sequence as the arms, never as a separate
earlier run.** A cell is one (unit, seed) pair and sends all five slots
back-to-back in a rotated order, rotation `k = (unit_index · 3 + seed_index)
mod 5`, so every arm takes every slot position exactly 15 times — balanced
**by construction**, not in expectation. The reason is measured, not
stylistic: on 2026-09-24 arm A of task 94, identical body, seeds and 16,000-
token cached prefix, was 2 of 36 identical ninety minutes apart and 0 of 36 at
temperature 0, because the engine's kernels are not batch-invariant against
background traffic, and a round-one disqualification was retracted on it
(CLAUDE.md). 25 × 3 × 5 = **375 requests**, the same order of magnitude as
109 B's 371.

**The keep rule.** Every row carries the engine's own per-request `_count`
deltas — `vllm:request_queue_time_seconds_count`,
`request_prefill_time_seconds_count`, `request_inference_time_seconds_count` —
and **is kept only when each is exactly 1**. Round three's `send()` computes
them and its `clean` flag is the one used, unmodified. A row without those
detectors absorbs the background silently: the engine on this box serves about
0.5 requests a minute idle and 7 to 10 a minute under motion, 86.7 % of it
SEV's describe, and one row in twelve of a task 53 prefill measurement was hit
by a request finishing inside its window.

**Also carried on every row whether or not anything asks for it** (CLAUDE.md,
after three quantities thrown away in one night): the per-request usage block,
`prompt_tokens` and `cached_tokens`, TTFT, the aligner's own line for that
arm (total, base, skipped, slack), the slot position and rotation, the unit,
the seed, and the box's load at the send.

---

## 7. THE HARD LINES — what voids the result

1. **A hand-made prefix voids the run.** The layout is the ASSEMBLER's: every
   arm builds its prefix through `brain.context.assembly.ContextAssembler`, as
   round three's `build_assembler` does. A string assembled by the harness is
   a different experiment.
2. **SEV must be paused for the window** (task 106 D) and the four-clause
   quiet gate read in ONE call at the top of every unit, including the fourth
   clause — one request each to STT and TTS, answering. A zero under a failed
   clause is the outage, never quiet.
3. **A row whose `_count` deltas are not exactly 1 is dropped, not analysed.**
   If more than 20 % of a cell's rows drop, the cell is re-run; if more than
   20 % of the run drops, the window is contaminated and the run is re-taken.
4. **A turn of Ryan's inside a cell drops that cell and re-runs it** after a
   120 s settle — round three's he-spoke detection by max `turns.id`,
   unmodified. His conversation is not a bench.
5. **The set must re-derive.** `build_set_110.py --verify` and
   `drive_set_110.py` run as the pre-flight: if any unit's anchor count has
   moved against the sealed file, R has changed under the bench and the run
   does not start.
6. **The sealed sha256s must match at scoring time.** If `classify4.py`,
   `set-110.json` or any imported instrument differs from §Artefacts, the
   numbers are not the ones this rule was written for.
7. **The prompt tree must not move under the bench**, asserted the way round
   three asserts it, against `prompts/AGENTS.md` at HEAD.
8. **Nothing reaches the live session, the Pi or `reachy`.** The bench uses
   its own session id, which the Pi does not speak.
9. **No text on any row.** A row carries ids, lengths, counts, offsets, class
   names and marker labels. A results line that carries a reply is the leak,
   not the finding. `leakcheck_110.py` is the mechanical form of this line: it
   takes all 189 turns this part touches and asks whether any 24-character run
   of any of them appears in any file under `bench/110/gx10-1/`, and it is
   driven both ways (it must fire on a planted fragment and stay silent on a
   file without one). **It has already earned its place**: on its first run it
   found the 16:40Z exchange written verbatim into `classify4.py`'s anchor
   cases, copied out of the task brief into a bench file while I was writing
   the rule that forbids it. Both lines were replaced with invented analogues
   of the same shape and the check now reads CLEAN over 160 checkable turns
   and 11 files. It runs again as part of the A.2 pre-flight and after the
   results file is written.

---

## 8. WHAT THIS BENCH CANNOT DECIDE

* **Whether it is the same fault.** The units use MY referring lines and an
  invented history tail. If the bench finds nothing, that is evidence about
  this shape, not proof that the layout is innocent on his traffic.
* **LOST-ASKS.** Not powered at any n this bench will run (§4.4). A zero there
  is a zero about nothing.
* **Whether a winning layout keeps its gain on his conversation.** That is
  B.5's live arm, read by the same rule and by his ear, with its own window
  and its own power line — not this one's.
* **B.4, assistant-role messages.** Not benched here, and its cost to the
  seal, the fold, the cache boundary and the chat template is not estimated by
  anything in this file.
* **The mechanism inside a winning arm.** If B.1 (a header rewrite that adds
  no tokens) and B.2 (a recap tail that adds 50 to 150 uncached tokens) both
  win, this bench cannot say whether they win for the same reason, and two
  winners land in two separate gated restarts, never combined.
* **Latency.** TTFT and the aligner's line are recorded on every row as costs;
  they are not what any band above is read from.
* **Anything about a rate in absolute terms.** UNDERSTOOD is a floor,
  LOST-OTHER is a ceiling, the false-positive rate is 6.5 % at
  `MIN_ANCHORS = 1`, and the ADJUDICATE count is published with every table.

---

## 9. WHAT WAS REUSED, AND WHAT IS NEW

**Reused, imported, not retyped:**

| what | from |
|---|---|
| the three-class scoring (`classify`, `narrates`, the promise/claim/decline markers) | `bench/104/gx10-1/read2/classify3.py` |
| tag stripping, `spoken_text`, the section-4 markers, `row_reading` | `bench/109/gx10-1/instrument_109.py` |
| `fisher_1s` | `bench/94/gx10-1/analyse_r3.py` |
| `rule_of_three`, `smallest_zero_n`, `smallest_rise_k` | `bench/109/gx10-1/power_109.py` |
| the harness, the four-clause gate, the he-spoke detection, the `_count` keep rule, the rotation, `--plan`/`--dry-run`, `build_assembler`, `make_body`, `send` | `bench/94/gx10-1/style_bench_r3.py` (A.2 imports it the way `style_bench_109.py` does) |
| the fixed synthetic context (room, self, prelude, the twelve invented history turns) | `style_bench_r3.py`, verbatim |

**New in this part, and why each had to be:**

| what | why it is not a reuse |
|---|---|
| the REFERENCE axis (`classify4.py`) | task 110 asks a question no existing classifier asks |
| the anchor-set construction | there is no existing way to ask "did this reply re-ground in THAT line" without reading the text |
| `mcnemar_exact`, `mcnemar_n` | the design is paired; 94's and 109's were not |
| `wilson` | the base rate is 16 rows and its interval governs the n |
| the bench set (`build_set_110.py`, `set-110.json`) | there was no set of reference-the-prior-line units |
| the live base-rate reader (`baserate_110.py`) | arm A's rate had to come from somewhere, and it came from the archive |
| the leak check (`leakcheck_110.py`) | no existing instrument checks the artefacts against the store, and this task needed one |

---

## 10. WHAT THIS PREPARATION DID NOT DO

* It did not send a request, to any engine, on any box.
* It did not touch the Pi, the `reachy` session, `brain/`, `perception/`,
  `body/`, `tests/` or `prompts/`.
* It did not write the A.2 harness: the arms B.1 to B.3 do not exist as code,
  and their prefixes have never been built.
* It did not read a reply of the robot's or a word of Ryan's into any file,
  any results line or any transcript. R travels by `turns.id` and by character
  length. The anchor sets live inside a process and die with it.
