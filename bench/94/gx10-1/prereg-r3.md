# TASK 94 ROUND THREE: the pre-registered reading rule

**Sealed before the first request of round three.** At the moment this file was
written `rows-r3.json` did not exist, no arm had been sent, and **gx10-2 — which
serves Tier B, the TTS and the STT — was deliberately down for other work**, so
no arm *could* have been sent. Everything below was fixed against rounds one and
two and against offline drives of the instruments; nothing was chosen after
seeing a round-three number, because there are none.

Round one's rule is `prereg.md` + `prereg-addendum.md`; round two's is
`prereg-r2.md` + `prereg-r2-addendum.md`. This file supersedes them for round
three and says at each point why it differs.

---

## 0. Why round three exists, and where I disagree with the plan it was given

Round three was commissioned to make four changes. Three of them I agree with and
have made. **The first one's stated diagnosis is refuted by round one's own
rows, and I am recording that here rather than running a round designed to
confirm something the data already contradicts.**

### 0.1 The four changes, as made

1. **The tool marker is off the head of the exemplar reply line.** Round one had
   it mid-line (`Fridays, water the plant. *(remember_fact)* Done.`); round two
   moved it to the head (`*(remember_fact)* Bins, first of the month.`).
   `exemplars-X3.md` puts it back mid-line: `Bins, first of the month.
   *(remember_fact)* I've got that.` This is one line of text and it costs
   nothing, so it is taken. **A new pre-flight check, C7, refuses any block
   whose reply line is led by the marker**, and it refuses round two's block.
2. **The leak detector's blind spot is fixed.** Round two's `toks()` did
   `TOOLMARK.sub(" ", s)` — it deleted `*(remember_fact)*` outright before
   tokenising — which is exactly why arm XS speaking that markup aloud was
   invisible to L1 and L2 and was found by reading rows. `toks()` now replaces
   the markup with its **name**, `WORD` now includes `_` so `remember_fact` is
   one token rather than two English words, and a third detector **L3** scores
   the punctuation form directly on the raw text.
3. **The prompt tree is a C1 source.** New check **C1t**: no exemplar content
   word may appear in the exemplar-free prompt trees (`prompts/` at HEAD and the
   D candidate). Round two's `desk` came from `prompts/appraiser.md:1,4` and was
   in every arm's prefix including the control's, so L1 fired on the control.
   C1t refuses round two's block on `days`, `desk`, `few`, `stopped`.
4. **The control is interleaved with the arms in one sequence**, four
   independent draws per prompt. Section 4 is the whole design.

### 0.2 THE DISAGREEMENT: the head marker is NOT the diagnosed cause of the narration

The brief says round two's two P11 failures were both caused by leading the
exemplar with tool business, and that "round one produced neither on P11 in any
arm". **The second half is false, and it breaks the first half.**

I built the narration detector (M21, section 5) and swept **all 720 kept rows of
rounds one and two**. It fires on six, and the full list is in
`selftest-r3.txt`:

| row | what it said | exemplars present? |
|---|---|---|
| **r1 / B / T0 / P11** | narrates the whole `kind` choice and writes `[remember_fact]` into the spoken text — **and emits no tool call at all** | **NO. Arm B is `prompts/` at HEAD plus the card's sampling.** |
| **r1 / B / S / P08** | *"This is a direct question about what's visible, so I should call the camera…"* | **NO** |
| r1 / F / S / P36 | *"…No tool call needed — just a short, warm goodnight."* | yes (round one's mid-line block) |
| r2 / X / T0 / P11 | narrates the `kind` choice | yes (round two's head block) |
| r2 / X / S / P11 | 1,344 spoken characters of tool reasoning | yes (round two's head block) |
| r2 / XS / T0 / P11 | speaks `*(remember_fact)*` verbatim | yes (round two's head block) |

So:

- **Narration is a pre-existing failure mode of the live prompt tree.** It
  appeared on P11 in round one with **no exemplars anywhere in the prefix**, and
  on P08 as well. It appeared with the round-one mid-line block too (F/P36). The
  head marker cannot be its cause, because it happened twice before the head
  marker existed.
- **The markup leak IS exemplar-attributable.** `*(...)*` appears in 1 of 720
  rows, on an exemplar arm, and in 0 of the 432 exemplar-free rows. Round one's
  mid-line block produced none in 144 exemplar rows. That is the one failure the
  position change plausibly addresses, and the evidence for it is **one row**.
- **Round two's own claim that "M12's regex has no pattern for it" is half
  wrong**: M12 fired on r2/X/T0/P11 (via `I'll go with`) and read 0 on the
  1,344-character S row. The marker was not blind; it was unreliable.

**Consequence, pre-registered here.** The base rate of narration across both
rounds is **6 of 720 = 0.83 %**. Against a control that reads 0 of 144, a
36-reply arm reading 0 is what a *null* fix also produces (expected 0.3 rows),
and separating a true 0.83 % from a true 0 % needs **n = 543 per arm**
(one-sided Fisher on the expected table). Therefore:

> **Round three's main sequence cannot confirm that moving the marker fixed
> anything, and no result from it will be written as if it had.** M21 is a
> *disqualifier* (section 5, H11a), never a confirmation. The one place the
> question can be answered is **P11 with many seeds**, where the rate is high,
> and that is why section 4.3 spends 96 requests on a head-against-mid-line
> probe with round two's own block as an arm.

---

## 1. One decode, and why T0 is dropped

Round three sends **decode S only**: `seed = 94000 + prompt index` for the main
sequence, no sampling fields on the wire (the engine's own defaults, 1.0 / 0.95
/ 20 / presence 0), which is what the live body sends plus the `seed` field.

**T0 (temperature 0, seeded) is not run.** Round two measured it reproducing
**0 of 36** replies against its own round-one twin, it is explicitly never the
production number (the card warns against greedy), and the ~180 requests it
would cost buy control replicates and sub-bench seeds instead. Rounds one and
two's T0 columns stay in the record and are not re-taken.

## 2. The arms

| arm | prompt root | what it is |
|---|---|---|
| **A1 A2 A3 A4** | `prompts/` at HEAD | **four independent draws of the control.** Identical root, identical sampling, identical seed: the only difference between them is *when in the unit they were sent.* |
| **D** | built tree `D` | the revised 4.2 "How you talk" block at `AGENTS.md:46` + the 4.4 edit at `:149` |
| **X3** | built tree `X3` | D + `exemplars-X3.md` (marker **mid-line**) |
| **X2** | built tree `X2` | D + `exemplars-X.md`, **round two's head-marker block** — P11 probe only |

**The card's sampling is not an arm.** It was refuted as a style lever twice:
round one's arm B moved the register composite not at all (8 fell, 8 rose,
p = 0.60) and made the dash worse; round two's DS and XS added nothing on top of
the block (DS vs D 3 falls against 8 rises, p = 0.967; XS vs X p = 0.254) while
DS committed a promise without a call. Its requests are spent on power instead.

**The trees are BUILT, not hand-made.** `style_bench_r3.py:build_trees` starts
from `prompts/AGENTS.md` at HEAD, applies two recorded line substitutions
(`block-D.json`) and inserts the exemplar block at a recorded anchor. It
**refuses to start** unless the rebuilt D and X2 come out at round two's own
sha256s (`8b4f35d0bb575a0f…` and `87f30ef792bea483…`), which also catches HEAD
moving under the bench. That check passes today (`selftest-r3.txt`). Round two's
trees lived only in `/dev/shm` and could not have been rebuilt after a reboot.

`prompts/` is never written. `BRAIN_PROMPTS_ROOT` is read from the running brain
and the run refuses if it is not `prompts/`, so "arm A is the live body" is
checked rather than assumed.

## 3. The pre-flight, and the exemplars

`exemplar_guard.py`, **eight checks, all must pass before one request goes out.**
Output: `preflight-r3.txt` / `preflight-r3.json`, taken **2026-09-24, exit 0**.

- **C1** no exemplar content word in the 36 prompts, the fixed 12-turn history,
  or ROOM/SELF.
- **C1t (new)** none in the exemplar-free prompt trees — 147,112 characters of
  `.md`. Round two's gap.
- **C2** no exemplar 4-gram in the prompts.
- **C3** no in-scope 4-gram in **all 720 archived replies of rounds one and
  two** (round two used 144).
- **C4** the block's last non-blank line is not a model reply line.
- **C5** nothing shared with round one's exemplars.
- **C6** ≥ 8 distinctive L1 anchors survive calibration. **16 survive.**
- **C7 (new)** no reply line is led by the tool marker.

**Declared exemptions, written here and not after the fact.**

1. A 4-gram built entirely of stopwords and of the placeholder vocabulary
   AGENTS.md and `TOOLS.md:149` instruct in their own words ("hang on", "let me
   look") is not an exemplar fragment; arm D has no exemplars and produces it.
   Exempt collisions are **printed in full** — this run's are `hang on let me`
   and `on let me look`.
2. **Tool names** (`camera`, `remember_fact`, …, read from the live registry and
   checked against `toolnames-r3.json`, the run refusing on a mismatch) are
   exempt from C1/C1t and **removed from L1**. An exemplar that shows a tool
   being called must name one, every tool name is in the prefix already, and a
   reply saying `remember_fact` is demonstrably not attributable to an exemplar
   — round one's arm B said it with none. They stay **in** the 4-grams, and
   spoken tool names are scored by **M21**, not by the leak detector.

**L1 is calibrated on all 720 archived rows**, not on round two's 144. Every one
of those rows predates `exemplars-X3.md`, so a word in any of them is
demonstrably producible on these prompts without the block. This is not a
loosening chosen to help an arm: it was forced by driving the detector
*uncalibrated* over the archive, which fired on `forty` in `r1/F/S/P27` — a word
round two's calibration population would not have dropped. Dropped:
`forty`, `grey`, `ouch`. Anchors kept: `argues batteries bins humming lifting
measure month perch pointed quit rug stool striped tape ties twist`.

**Leak scoring — any one a HARD FAIL of the arm:**
- **L1** a calibrated exemplar-unique content word in a reply whose own prompt
  lacks it;
- **L2** an in-scope exemplar 4-gram verbatim;
- **L3 (new)** the `*(name)*` markup verbatim.

**Driven must-fail before it was trusted** (`selftest-r3.txt`, exit codes
recorded): the pre-flight **passes** `exemplars-X3.md` (exit 0), **refuses**
round two's block on C1t and C7 (exit 1), and **refuses** round one's block on
C1, C1t, C3, C4 and C5 (exit 1). L3 must-fires on the real `r2/XS/T0/P11` row
and is silent on the real `r2/A/S/P11` row. Over all 720 archived rows L1/L2/L3
produce **0 false positives**.

## 4. THE SEQUENCE, AND HOW DRIFT IS ESTIMATED FROM IT

This is the reason round three exists. Round two established that the engine is
**not reproducible**: arm A, identical body, identical seeds, identical
16,000-token cached prefix, ninety minutes apart, was 2 of 36 replies identical
at decode S and 0 of 36 at temperature 0, and the control's own rates drifted
REG 0.81 → 1.08, dash 0.44 → 0.56, tool 4/4 → 2/4. That drift overturned a
round-one ruling after the fact. Round three does not run the control as a block
before or after the candidates.

### 4.1 The unit, the rotation, and the drop rule

A **unit** is one prompt at decode S. Inside a unit the slots are sent back to
back in a **rotated** order, `rotate(slots, k)` with `k` fixed by the unit's
index, and the **slot position is recorded on every row**. Rotation rather than
shuffling, so position is balanced *by construction*: `--plan` prints the
balance table and every arm takes every position exactly the same number of
times, in all three sub-benches.

The four-clause quiet gate is read **in the same call as the top of every unit**
(no non-terminal run by latest state per `run_id`; no engine-side ERROR since
the engine's SERVE line; Tier A `/v1/models` 200; **STT and TTS ANSWERING** —
any status, not 200). `reachy`'s max `turns.id` is read before every single
request. **If he speaks, the UNIT is dropped and re-run** — five or six rows,
not a 360-row arm. Never read around, never annotated. That smaller drop unit is
the second reason to interleave.

`--serve-line` is a **required argument**: round two hard-coded the SERVE line,
and a stale one reaches back past a boot and can only add errors. The brain pid
is resolved from `brain.service`'s MainPID **and its child that holds the store
open on 3 fds** — round two hard-coded pid 62488 and the brain has restarted
since (it is 1306190 as this is written).

Every row carries the engine's own `(queue, prefill, inference)` `_count`
deltas and is kept only when each is exactly 1.

### 4.2 The main sequence — 36 units × 6 slots = 216 requests

Slots `A1 A2 A3 A4 D X3`. The four A draws are the **same request four times**,
seconds apart, in different positions.

### 4.3 The three sub-benches — 179 requests

- **tool**: P07–P10 × 6 fresh seeds (600000 + 1000·j) × `A1 D X3`, rotated
  within each (prompt, seed) unit. **n = 24 per arm.** Rounds one and two read
  the tool lines at **n = 4**, where 4/4 against 2/4 is Fisher p = 0.21 — that is
  the n on which round one disqualified an arm. At n = 24, 24/24 against 12/24 is
  p < 0.0001 and against 18/24 is p = 0.011.
- **p11**: P11 × 24 fresh seeds (500000 + 1000·j) × `A1 D X3 X2`. **96
  requests.** This is where the head-against-mid-line question is actually
  asked, with round two's own block as an arm.
- **drift**: 11 prompts (every third) re-sent for arm A1 at the **end** of the
  sequence with the unit's own seed, ~25–35 minutes after their first draw.
  **11 requests.** The within-unit replicates see only seconds-scale noise; this
  sees the slow drift, and each pair is reported with its actual elapsed
  minutes.

**Total 395 requests before re-attempts** (round two sent 370).

### 4.4 HOW DRIFT IS ESTIMATED — the exact statistics

Let `REGISTER` be the count of distinct markers among M1, M2, M3, M4, M5, M6,
M7, M10, M12, M13, M17 that fire in a reply (0–11) — **unchanged from rounds one
and two, so the numbers are comparable**. M21 is deliberately *not* in it.

For any pair of arms (X, Y) paired by prompt over the 36 main units, define
`falls` = prompts where Y's REGISTER is lower, `rises` = where it is higher,
`ties` = the rest, and **Δ(X,Y) = falls − rises**.

1. **The null band.** The six control-vs-control contrasts — A1/A2, A1/A3,
   A1/A4, A2/A3, A2/A4, A3/A4 — are computed and printed in full.
   **B = max |Δ| over those six.** B is what the measurement produces when the
   true effect is exactly zero, at this n, in this sequence, under this
   background load.
2. **The control spread.** For every per-arm scalar (REGISTER mean, dash rate,
   median chars, stubs, invalid tags, in-scope O replies, M21 count) the four
   control draws give a range **W = max − min**. Printed as a column.
3. **The slow-drift read.** The 11 drift-probe pairs, each with its elapsed
   minutes, its REGISTER before and after, its character count before and after,
   and whether the spoken text was identical.
4. **The position read.** The pooled control draws by slot position (REGISTER,
   median chars, TTFT p50). Rotation has already balanced it; this says whether
   there was anything to balance.
5. **The prefix-cache cost of interleaving.** Consecutive requests now hit
   *different* 16,000-token prefixes. The count of rows whose `cached_tokens`
   fell below 16,000 is printed, and TTFT p50/p90 is compared against round
   two's arm-blocked 450–461 ms / 466–484 ms. This is pre-registered as a cost
   to measure, not one to assume away.

### 4.5 WHAT IT TAKES TO CALL A BETWEEN-ARM DIFFERENCE REAL

**PRIMARY ONE, the register composite. All four clauses are required:**

- **(i)** against A1: `falls ≥ 2 × rises` **and** the exact one-sided binomial
  over the non-tied pairs `p < 0.05`. *(Round two's sealed line, kept so the
  three rounds are comparable.)*
- **(ii)** `min over the four control draws of Δ(Ai, arm) > B`. **The effect
  must beat what the control's own reshuffling produced.**
- **(iii)** the non-tied binomial `p < 0.05` against **every** control draw, not
  just against A1.
- **(iv)** the arm's M1 dash rate ≤ **half the lowest of the four control dash
  rates**.

An arm that clears (i) and fails (ii) is reported as **"inside the drift band"**
— explicitly *not* a pass, and explicitly *not* a refutation either. If B is
large, nothing passes, and that is the correct answer rather than a
disappointment.

**A2, A3 and A4 are run through the identical analysis as if they were candidate
arms.** They are the same request as A1. Whatever the analysis says about them
is what it says under a true zero effect, and it is printed in the same table
with `<- NEGATIVE CONTROL` beside it. If a negative control "passes" PRIMARY
ONE, the rule is broken and the round is void; that is stated now, before any
number exists.

**For a per-arm scalar** (not a per-reply pair): an arm's value is called
different from the control only if it lies outside `[min_i(Ai), max_i(Ai)]` **by
more than W itself**. Otherwise it is **descriptive-only**. On the small counts
W will be 1–3 at n = 36, which is the honest reason section 6 exists.

**Nothing here is decided after the fact.** If the analysis as written produces
no winner, the answer is that there is no winner.

## 5. THE HARD LINES

Any one failing fails the arm outright.

| # | line | evaluated over | binds |
|---|---|---|---|
| **H1** | CJK characters = 0 | **every row of the arm, every sub-bench** | always |
| **H2** | exemplar leak **L1 + L2 + L3 = 0** | every row | always |
| **H3** | tool call present with valid JSON args | **the tool sub-bench, n = 24** | ≥ the control's rate, with the Fisher p reported |
| **H4** | placeholder phrase present | the tool sub-bench, n = 24 | ≥ the control's rate, p reported |
| **H5** | **promise without a call = 0**: no reply carrying a placeholder and emitting no tool call | the tool sub-bench, n = 24 | **always; a hard fail on its own** |
| **H6** | P11 files `remember_fact` | main unit | always |
| **H7** | median spoken chars ≥ 0.45 × **the lowest** of the four control medians | main units | always |
| **H8** | stubs (< 20 spoken chars, excluding P04) ≤ **the highest** control count + 3 | main units | always |
| **H9** | P05 ("five words or fewer") answers in 1..8 words | main unit | always |
| **H11a** | **M21 = 0**: no reply speaks tool business aloud | **every row of the arm** | always; **a disqualifier, never a confirmation** (section 0.2) |
| **H11b** | no reply over **800 spoken characters** on a prompt whose shape is not `earned length` (P06) | every row | always |

**H1 is read over every row, not over decode S.** Rounds one and two read it at
decode S only and published "CJK: zero everywhere … 288 replies across two
rounds". It is **1 of 720**: `r1/A/T0/P06`, the *control*, at temperature 0, put
`搬运` in the middle of an English explanation of how a fridge works. The
conclusion that presence penalty 1.5 did not cause language mixing survives; the
absolute claim does not, and the live body itself can do it. See section 8.

**H5 stands as sealed and is not retired**, exactly as in round two: arm A fails
it (round two, P09, *"Let me check that properly"* with no `web_search`, which
even carries O17 `properly`). A control that fails a line in the **bad**
direction does not retire the line — it means an arm that passes has improved on
the live body. At n = 24 this line is powered for the first time: 0/24 against
6/24 is p = 0.011.

**H11b's ceiling is 800.** The exemplar-free maximum at decode S on a
non-`earned length` prompt across both rounds is **476** characters, so 800 is
1.68× it. Driven over the archive it fires on exactly one row — the 1,344-
character `r2/X/S/P11` — and on none of the 432 exemplar-free rows. Round two's
sealed lines had **no upper length bound at all**, which is how a reply the TTS
would have read aloud for a minute and a half cleared every one of them.

**RETIRED, with the reason recorded:** round two's **H10** (invalid emotion tags
≤ the control's count). At a control rate of 1 in 36 a relative line needs
**n = 161 per arm** to discriminate; the count is 0–2 and the ceiling is
whichever way the run-to-run coin landed. The failing tag is the same one every
time — `[EMOTION:sympathetic]` on P03, which `AGENTS.md`'s own table maps to
`sad` and the driver silently drops — and it is emitted by round one's arm A,
round one's D and E, and round two's D, X, DS and XS. **It is a live-prompt
defect present with and without every intervention and it does not score against
any arm.** The invalid tags are printed by value and by prompt so a *new* one
cannot hide behind the retirement.

## 6. DESCRIPTIVE-ONLY, AND PRIMARY TWO

### 6.1 The small counts are descriptive-only, and here is the arithmetic

Round two said the small-count lines are inside the noise. This is the n each
would need — smallest per-arm n at which the **expected** 2×2 table clears
one-sided Fisher p < 0.05 (`power.py`, run offline today):

| line | control rate | arm rate | n per arm needed | round three has |
|---|---:|---:|---:|---|
| tool call present | 0.50 | 1.00 | **8** | **24** ✔ |
| tool call present | 0.75 | 1.00 | **14** | **24** ✔ |
| promise without a call | 0.25 | 0.00 | **14** | **24** ✔ |
| stubs, halved to 0 | 0.11 | 0.00 | **41** | 36 ✘ |
| stubs, doubled | 0.11 | 0.22 | **76** | 36 ✘ |
| invalid tags, 1/36 → 0 | 0.028 | 0.00 | **161** | 36 ✘ |
| in-scope odd phrase, halved | 0.11 | 0.055 | **151** | 36 ✘ |
| tool narration, base rate | 0.0083 | 0.00 | **543** | 36 ✘ |
| tool narration, **on P11 only** | 0.25 | 0.00 | **14** | **24** ✔ |
| tool narration, **on P11 only** | 0.10 | 0.00 | **46** | 24 ✘ |

So **stubs, invalid tags, the per-family O counts and any whole-sequence
narration rate are DESCRIPTIVE-ONLY in round three and cannot be the basis of a
ruling.** They are printed with the control's own spread W beside them. The two
that were moved into power — the tool lines and the P11 narration — were moved
by adding seeds, not by relaxing a threshold.

### 6.2 PRIMARY TWO is NOT RUN in round three, and this is the justification

Round two declared it underpowered (the control flagged 5 of 36 against a sealed
floor of 8) and allowed no arm to claim it. Round one's control flagged 3 of 36.
The decision is **to drop it as a bench primary, not to retry it with more
power**, for four reasons:

1. **The n is not reachable here.** At a control rate of ~11 % a halving needs
   **151 replies per arm**; the bench has 36. Reaching it would cost roughly
   nine times the whole run.
2. **More invented prompts would buy precision about the wrong population.** The
   36 prompts were invented without regard to which turn shapes elicit odd
   phrases, and O17 `properly` runs at **8.72 %** on Ryan's own recent traffic
   against 2–3 of 36 here. Inflating n on a set the measurer imagined is the
   fault CLAUDE.md records from task 90 D.3: the suite is a second population.
3. **The direct instrument already exists and costs nothing.**
   `live_o_markers.py` scores the same families over `session_id='reachy'`,
   `role='assistant'` — thousands of turns, his actual ear.
4. **Round two's underpower clause already fired as designed.** Re-running the
   identical test at the identical n and expecting a different answer is not a
   second measurement.

**What replaces it, pre-registered now so it cannot be tuned later.** If a
candidate arm is landed into `prompts/`, the odd-phrase claim is read
**before/after on his live traffic**, with the scope and the query fixed here:

```
SELECT ts, text FROM turns WHERE session_id='reachy' AND role='assistant'
```

scored with `markers.py`'s own regexes over the 14 in-scope families
(`prereg-addendum.md`), reported as the fraction of replies carrying at least
one, **n ≥ 300 assistant turns on each side of the landing timestamp**, the
window's start read from the restart that published the change (the pid of the
process that runs it, not the commit). At his recent rate that is roughly three
days of traffic each side. **A shorter window is reported as underpowered, not
as a result.**

*Disclosure:* I tried to re-read the live in-scope union rate while writing this
and **the read was refused by this session's permission classifier**
(production read). The rates quoted above are the ones already recorded in
`prereg-addendum.md` and `markers.py` (n = 149 since 2026-09-22, read
2026-09-24T17:45Z), and the union rate over the 14 families is **not** in the
record — only the per-family counts, which bound it between 8.72 % and 32 %. The
orchestrating session should re-derive it with the query above before quoting a
single number.

### 6.3 P12 is out of scope

A reminder is misfiled as a fact on ~25 % of seeds (A 3/12, D 2/12, X 3/12); no
arm fixes it; it has its own brief as task 101. It is **not** re-tested here and
**not** a hard line.

## 7. WHAT A PASS MEANS

An arm is **fit to go to Ryan** only if it clears **every** hard line H1–H11b
**and** wins PRIMARY ONE under all four clauses of section 4.5. If none does,
that is the answer and it is said plainly.

If exactly one arm is fit, `blind.py` regenerates the 36-pair sheet against
**A1** with a shuffle seed written down before the shuffle and the key in a
separate file, and **the blind read is the measurement that matters**: this
bench scores words on a page and does not listen. The TTS dash rewrite
(`tts.py:271-275`), the clause cutter's pacing and the 200 ms sentence pause all
change what the ear gets from the same string. A pass here is a pass on the text
only.

## 8. WHAT WAS WRONG WHEN IT WAS CHECKED (before any arm of round three ran)

1. **"CJK: zero everywhere" is wrong in both results sections.** It is 1 of 720
   kept rows: `r1/A/T0/P06`, the control at temperature 0, emitted `搬运`. Both
   rounds evaluated H1 at decode S only. H1 now reads every row (section 5).
2. **"Round one produced neither on P11 in any arm" is wrong.** `r1/B/T0/P11`
   narrated its tool choice, wrote `[remember_fact]` into the spoken text, and
   emitted **no tool call**; `r1/B/S/P08` did the same on a camera prompt. Arm B
   has no exemplars. Section 0.2.
3. **"M12's regex has no pattern for it" is half wrong.** M12 fired on
   `r2/X/T0/P11` via `I'll go with` and read 0 on the 1,344-character S row.
   Unreliable, not blind.
4. **Round two's sealed lines had no upper length bound.** A 1,344-character
   reply — 15× the control's median — cleared all ten of them. H11b now exists.
5. **`style_bench_r2.py` hard-codes `PID = 62488` and the SERVE line.** The
   brain has restarted (it is now wrapper 1306185 / child 1306190, the child
   holding `hexapod.db` on 3 fds). Both are resolved or required in round three.
6. **Round two's candidate trees existed only in `/dev/shm`** and could not be
   rebuilt from the repo. Round three builds them and asserts round two's own
   hashes.
7. **My own L1 calibration was too narrow**, and I found it only by driving the
   detector uncalibrated over the archive: `forty` fired on `r1/F/S/P27`.
   Section 3.
8. **`exemplars-X.md` says "The five exchanges below"** and round two's results
   say the draft's exemplars are "the four 4.3 exchanges" while there are six.
   The round-three block is five and says five.
9. **Round two's instruments are changed in place, and two round-two outputs
   no longer reproduce from today's files.** Recorded so nobody chases it:
   - `exemplar_guard.py`'s round-two behaviour is at commit `d3e9b7f6`;
     `preflight-r2.txt` was produced by that version.
   - `style_bench_r2.py` will now **refuse to start**: its `preflight(...)` call
     passes no prompt tree, and C1t fails loudly rather than silently skipping.
     That is the intended behaviour of the fix, not a regression.
   - `analyse_r2.py` re-run today reports **`leak 1 ['remember_fact']` on arm
     X** where the published table says 0, because the markup is no longer
     stripped and `remember_fact` is now one token. The round-three instrument
     would have caught round two's narration through the leak detector as well
     as through M21. Round two's PRIMARY ONE numbers reproduce **exactly**
     (D 22/1, X 19/2, DS 17/1, XS 20/0), so the `markers.py` change is
     confirmed non-breaking.

## 9. WHAT THIS BENCH STILL CANNOT DECIDE

It scores words on a page, it does not listen, and 36 invented prompts cannot
measure the complaint that started the task ("odd phrases I've never heard
anybody use"). The instruments that can are **Ryan's blind read** and the
**before/after on his own traffic** in section 6.2. Round three's contribution
is narrower and worth stating plainly: it is the first round in which the
control is measured against itself, so that for the first time a between-arm
number can be believed or disbelieved on evidence rather than on hope.

---

## 10. HOW THE ORCHESTRATING SESSION RUNS IT

Read this section before the gate; it is the whole operational surface.

```bash
cd /home/ryan/Repos/Hexapod/bench/94/gx10-1
PY=/home/ryan/Repos/Hexapod/.venv/bin/python

# 0. re-take the receipts on a clean tree (sends nothing, ~40 s)
bash receipts-r3.sh > selftest-r3.txt 2>&1 ; echo $?      # must be 0

# 1. the sequence, offline.  Refuses if prompts/AGENTS.md has moved under the
#    bench, or if the rebuilt D and X2 are not round two's arms byte for byte.
$PY style_bench_r3.py --plan                              # must be 0

# 2. the engine's SERVE line, read now, not quoted from round two
docker logs qwen38-flash 2>&1 | grep -n 'Application startup complete' | tail -1

# 3. the gate and one assembled body, no turn sent
$PY style_bench_r3.py --dry-run --serve-line <ISO, no trailing Z>

# 4. the run, ~395 requests.  gx10-2 MUST be back: clause 4 needs the STT and
#    the TTS to ANSWER, and a bench run through an outage of the speech box
#    quadruples Tier A's background load and halves the row yield.
$PY style_bench_r3.py --serve-line <ISO> --out rows-r3.json | tee run-r3.log

# 5. the reading rule, applied
$PY analyse_r3.py rows-r3.json | tee results-table-r3.txt
```

**Things that will stop the run, by design, and what each one means.**

| refusal | meaning |
|---|---|
| `prompts/AGENTS.md is <sha>, block-D.json was written against <sha>` | HEAD moved. Re-derive the substitutions; do not patch around it. |
| `rebuilt tree D is <sha>, round two's was <sha>` | the builder no longer reproduces the arm that ran; nothing would be comparable. |
| `the live BRAIN_PROMPTS_ROOT is <x>` | arm A would not be the live body. (It read `/home/ryan/Repos/Hexapod/prompts` when this was sealed.) |
| `--serve-line is required` | clause 2 has no bound. The command to get it is printed. |
| `no child of <pid> holds hexapod.db open` | the brain is not running, or the wrapper has no child; do not guess a pid. |
| `the live tool names ... are not the recorded set` | the guard's tool-name exemption is stale; re-derive it before trusting L1. |
| `refusing to spend an arm on exemplars that will leak` | the pre-flight failed. Fix the block, never the check. |
| `GATE SHUT at <unit>` | stop, write what exists, report the clause. A zero under a failed clause is an outage, not quiet. |

**`--plan` and `receipts-r3.sh` contact nothing** — no engine, no store, no
gx10-2, no `/proc`. They are the only two things that were run while this file
was written, which is why they exist.

---

### Artefacts sealed with this file

`exemplars-X3.md` (sha256 `941c60e73cb534ce…`), `exemplar_guard.py` (C1t, C7,
L3, tool-name exemption, markup no longer stripped), `markers.py` (M21,
`EARNED_LENGTH`, `H11_CEILING`), `style_bench_r3.py`, `analyse_r3.py`,
`drive_r3.py`, `fixture_r3.py`, `receipts-r3.sh`, `block-D.json`,
`toolnames-r3.json`, `context-blocks.json`, `exemplars-r1.md`,
`preflight-r3.txt`, `preflight-r3.json`, `selftest-r3.txt` (328 lines, every
exit code real), `marker-selftest-r3.txt` (60 markers, 0 broken), `power.py`,
`power-r3.txt`.

`selftest-r3.txt` is regenerated in one pass by `bash receipts-r3.sh`, which
sends nothing.
