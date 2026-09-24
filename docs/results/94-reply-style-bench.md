# Results 94 Part B: the reply-style bench (gx10-1)

Box **gx10-1**, 2026-09-24, 17:41Z-18:09Z. Engine `qwen38-flash`
(`vllm/vllm-openai:qwen38-flash-next`, up 39 h, SERVE line 2026-09-23
01:53:05Z), served model `qwen3.8-flash-next` on `127.0.0.1:18300`, thinking
off, `max_tokens 512`. Brain live on **pid 62488**, the CHILD of the `uv run`
wrapper 62483. Repo at `163d2c08` when the run began; HEAD moved to `904fa030` during it
(another session's commit, see section 8 item 10). Part A's sampling fields
at `907629f8`.
**Nothing was committed, restarted, deployed or written into `prompts/`.**

## The short answer

**Neither intervention ships as written, and the bench says why with numbers.**

- **The style block works on the register, and it works hard.** Arm D takes
  the dash from **44 % of replies to 3 %**, the register composite from 0.81
  markers per reply to 0.31, and the median spoken reply from 81 characters to
  56. The effect is not subtle and it is not a sampling artefact.
- **The sampling change (4.1) is refuted as a style lever.** Arm B moved the
  composite not at all (8 pairs fell, 8 rose, p = 0.60) and made the dash
  slightly *worse* (0.44 -> 0.53). The draft predicted exactly this ("It does
  nothing for the dash register"); it is now measured.
- **The exemplars (4.3) are parroted verbatim and are disqualified.** Arms E
  and F reproduced exemplar lines on prompts that merely *resembled* the
  exemplar: "Goodnight. I'll keep the room." came back on P36 in **both arms at
  both decodes**, and "Shorter from here." on P24/P25. The `e9e30ce7`
  lighthouse precedent, repeating on schedule.
- **But the exemplars are the only thing that preserved tool behaviour.** Arm D
  lost the tool call on **2 of the 4 slow-tool prompts**, one of them a
  **promise-without-a-call** ("I'm looking now." with no `camera` call) -- the
  exact fault task 73 fixed and Ryan confirmed on 09-23. Arms A, B, E and F all
  scored 4 of 4.

So the finding is a trade, and it is actionable: **the block needs the
exemplars to keep the tool placeholder, and the exemplars need rewriting so
they cannot be quoted.** That is one revision, not a dead end.

**No arm is recommended for the next gated restart.** C.1's condition
("Q13/Q12 down with tool validity unchanged") is not met by any arm.

## 1. How it stayed off his session

Engine-direct through the brain's own assembler (`ContextAssembler.build`) over
a fixed 12-turn invented history, posted to `/v1/chat/completions` with the
production `gateway._body`. Session id `bench-style-94b`, which the Pi never
speaks. **Verified after the run:**

```
SELECT COUNT(*) FROM turns WHERE session_id='bench-style-94b' -> 0
SELECT COUNT(*) FROM runs  WHERE run_id LIKE 'bench94%'       -> 0
```

Nothing synthesised, no robot, no gx10-2 beyond two read-only health GETs
(section 2), no TTS, no STT.

### The gate, four clauses in one call with the first request of each arm

**10 gate reads (open and close for each of 5 arms). All open. `reachy` max
`turns.id` was 7510 at every one of the ten** -- he did not speak across any
arm, so **no arm was dropped and none was rerun.**

| clause | query / probe | reading | control carried in the same call |
|---|---|---|---|
| 1 non-terminal run | latest state per `run_id` in a 900 s ISO window (no trailing `Z`) | **0** | all-time latest-state runs **3,873**; the WRONG shape (`count(*) WHERE state IN ('PENDING','STREAMING')`) reads **7,589** |
| 2 engine-side ERROR since SERVE | `ts >= '2026-09-23T01:53:05Z' AND state='ERROR'` | 7 rows, **0 engine-side** | 39 ERROR all-time; **16 `TierUnavailable` rows exist** and the filter closes on one |
| 3 Tier A answering | `GET /v1/models` | **200** | a zero under a failed clause 3 is an outage, not quiet |
| 4 **speech path answering** (new, section 2) | `GET` TTS `/health`, STT `/` | **200 and 404, both ANSWERS** | driven must-open and must-shut before use |

Every engine-side row carries the per-request deltas of
`vllm:request_queue_time_seconds_count`, `..._prefill_...`, `..._inference_...`
and is kept only when **each is exactly 1**. Of 360 kept rows, rows whose
deltas were not (1,1,1): **0**.

### The warm's metronome, named

`PeriodicWarm.run`, `brain/src/brain/context/warm_loop.py:462`; the sleep is
`await asyncio.sleep(self.tick_s)` at `:472`. **Tick `TICK_S = 5.0` (`:117`,
a constant, no knob); fire period `PREFIX_WARM_PERIOD_S = 120.0` (`:110`), knob
`BRAIN_PREFIX_WARM_PERIOD_S`** -- which is **absent from
`deploy/brain.env.example`** while its three siblings are at lines 177/178/181.

**Phase: it drifts.** Measured over 29 consecutive firings, 16:14:57 to
17:11:22: intervals of **120-123 s, mean 120.9 s**, i.e. about +0.9 s of drift
per firing (+27 s/hour), re-anchored at every restart. The fire decision is
re-derived from an absolute `_warm_last_at` (`warm_loop.py:291-294`) so it
self-corrects within one tick, but the phase past the minute is not a property
of the job. **Nothing in this bench holds or drops by phase**: the harness
waits on the engine's own `num_requests_running`/`waiting` gauges plus counter
stability, and every row is kept or dropped by its `_count` deltas.

Other Tier A background: the appraiser every 10 s (`mind_loop/loop.py:995`,
gated on presence and a brief-hash dedupe) and SEV's describe every 25 s with a
6 s cooldown (`perception/sev.py:1866`, `LOWMOTION_INTERVAL_S = 25.0` at `:136`).

## 2. The fourth gate clause, and why it exists

**During this task the three-clause gate read OPEN through a 104-minute outage
of the speech box.** Ryan's last turn landed 15:40:09.647Z; gx10-2 wedged at
15:40:18Z; the gate read clean at 17:19, 17:20, 17:21 and 17:23. It had to: a
dead STT means his words never reach the brain, so **no `runs` row is ever
created to fail.** Clause 1 reads zero because he cannot speak, clause 2 reads
zero because there is nothing to error, clause 3 is Tier A, which was healthy
throughout. This is task 55 C.1's fault in a new place, and worse -- there a
dead engine at least left `TierUnavailable` rows the gate ignored; here the
failure leaves **no rows at all**.

**Clause 4 is "ANSWERS", never "returns 200".** Tier B answers **401** (it
wants a key) and STT answers **404** (the root is not a route), and both are
healthy; a `== 200` check would call two of three services dead and read health
as an outage -- the exact mirror of the fault being fixed. The failure is a
**connect error or a timeout**; during the outage all three read HTTP 000 at
six seconds.

Driven both ways before it was trusted (`clause4_driver` in `rows.json`):
must-open against the live TTS `/health` -> **answered, HTTP 200**; must-shut
against **`127.0.0.1:1` on this box** (so gx10-2 is never the failure driver)
-> **ConnectError**. Tier B is probed and recorded but **excluded from the
verdict**: it is the gist's engine and is not on the voice-turn path.

### A second consequence of the outage, worth keeping

The outage roughly quadrupled Tier A's background load, and the bench measured
it from both sides:

| | SEV describes on Tier A | ledger `perception.sev` | ledger `brain.gateway_voice` | bench rows kept clean |
|---|---|---|---|---|
| during the outage | **8.4/min** | 182 | **0** | **46 %** |
| after recovery | 2-5/min (~3.3) | 12 (pre-outage control) | 30 (pre-outage control) | **85-95 %** |

**[inferred]** SEV's speech gates (`sev.py:2085-2102`) read the voice
gateway's `state.voice.speaking` row and fail open when it is dead, so the
describe runs at its 6 s cooldown. CLAUDE.md's "about two requests a minute" is
the healthy figure; a bench that assumes it during a voice outage will throw
away half its rows and not know why.

## 3. The arms

The brief's amendment letters, not draft 5.2's table (see section 8).
All five prefixes align to **16,000 tokens**, so TTFT stays comparable.

| arm | prompt root | prefix tokens | sampling at decode S |
|---|---|---|---|
| A baseline (**the control: today's body**) | `prompts/` at HEAD | 13,060 -> 16,000 | none sent + `seed` |
| B sampling only | `prompts/` at HEAD | 13,060 -> 16,000 | 0.7 / 0.8 / 20 / min_p 0 / presence 1.5 |
| D block | 4.2 block (emotion line removed) replacing `AGENTS.md:46`, + the 4.4 edit at `:149` | 13,274 -> 16,000 | none sent + `seed` |
| E block + exemplars | D + the four 4.3 exchanges | 13,526 -> 16,000 | none sent + `seed` |
| F everything | E's files | 13,526 -> 16,000 | 0.7 / 0.8 / 20 / min_p 0 / presence 1.5 |

Candidate trees under **`/dev/shm/t94-prompts/{D,E}`**, never in `prompts/`
(`git status prompts/` clean before, during and after). sha256 of `AGENTS.md`:
HEAD `4cb7b7eb841b00c0…`, arm D `8b4f35d0bb575a0f…`, arm E `3f4bdbee345b89ed…`.

**Decodes.** **T0** = `temperature 0`, seeded, reported separately and never as
the production number. **S** = the production decode, `seed = 94000 + prompt
index`, identical across arms. Arm A at S differs from today's live body
**only by the `seed` field**; the engine's own log confirms what it applied:

```
SamplingParams(n=1, presence_penalty=0.0, frequency_penalty=0.0,
  repetition_penalty=1.0, temperature=1.0, top_p=0.95, top_k=20, min_p=0.0,
  seed=94000, ..., max_tokens=512)
```

That settles **draft Appendix B assumption 2** -- the engine's applied sampling
for a no-temperature request -- against a real voice-shaped 512-token turn for
the first time; the draft had only a `max_tokens=8` warm and a describe.
**Assumption 3 is confirmed too**: `BRAIN_VOICE_TTS_FIRST_CUT_CHARS=120` read
from pid 62488, against the code default of 70.

## 4. Rows, and what the counters threw out

| arm | sent | kept | dropped contaminated | clean | TTFT p50 | TTFT p90 | prompt tok | compl tok (med) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| A | 79 | 72 | 7 | 91.1 % | 460 ms | 494 ms | 16,303 | 42 |
| B | 84 | 72 | 12 | 85.7 % | 473 ms | 498 ms | 16,303 | 41 |
| D | 79 | 72 | 7 | 91.1 % | 480 ms | 513 ms | 16,303 | **26** |
| E | 78 | 72 | 6 | 92.3 % | 478 ms | 800 ms | 16,303 | 31 |
| F | 76 | 72 | 4 | 94.7 % | 482 ms | 518 ms | 16,303 | 32 |

**396 sent, 360 kept, 36 dropped as contaminated, 0 arms dropped.** Cached
prompt tokens 16,000 at the median on every arm. **TTFT is flat across arms**:
the block costs nothing per turn, as predicted, because it sits in the cached
prefix.

## 5. The markers

All **52 markers driven to a built failure before the run**; the pass and the
built failure sit side by side in `bench/94/gx10-1/marker-selftest.txt`. **0
broken.** The strip is the production one (`emotion_tags.py:376 strip_tags`),
not a re-implementation -- see section 8 for why that matters.

### Decode S, the production decode

| arm | REGISTER | M1 dash | M6 verdict | M8 name | M9 ?end | M11 hedge | median chars | M15 tags | in-scope O any |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| A | 0.81 | **0.44** | 0.17 | 0.19 | 0.33 | 0.19 | 81 | 1.33 | 3 |
| B | 0.81 | 0.53 | 0.14 | 0.06 | 0.25 | 0.25 | 95 | 1.19 | 2 |
| D | **0.31** | **0.03** | 0.11 | 0.14 | 0.25 | 0.08 | 56 | 0.81 | 2 |
| E | **0.25** | **0.00** | 0.14 | 0.03 | 0.06 | 0.08 | 43 | 0.94 | 2 |
| F | **0.31** | **0.03** | 0.11 | 0.03 | 0.17 | 0.03 | 40 | 0.83 | 1 |

(Decode T0 is in `results-table.txt`; it moves the same way and is not the
production number.)

## 6. The pre-registered reading rule, applied

Sealed **17:21:43Z before the first arm**: `bench/94/gx10-1/prereg.md`, sha256
`663330988526bc6372a61599b74017c524374e5cdfd0364acaac93a3a8b178d5`. Amended
once at **17:45Z**, with `rows.json` non-existent and zero arms complete:
`prereg-addendum.md`, sha256 `2aff8e8195a90cb7cb5c53426073907e0ec2496ee29e728e5c6b84170f84d228`.

### PRIMARY ONE, the register composite: **NOT MET AS WRITTEN**

| arm vs A | REGISTER falls | rises | ties | p over non-tied | dash |
|---|---:|---:|---:|---:|---|
| B | 8 | 8 | 20 | 0.598 | 0.44 -> 0.53 |
| D | 15 | 3 | 18 | **0.0038** | 0.44 -> **0.03** |
| E | 16 | 1 | 19 | **0.0001** | 0.44 -> **0.00** |
| F | 18 | 4 | 14 | **0.0022** | 0.44 -> **0.03** |

The pre-registered line was "falls in **>= 24 of 36**". Arm F falls in **18**,
which lands in the "<= 20 refutes at this n" band. **I report that as the
headline because I sealed it, and I am not going to swap to the statistic that
flatters the result.**

But the test is mis-specified, and the defect is mine. The `>= 24 of 36`
threshold was carried from the draft's power calculation, which assumed a
baseline "reply carries a dash" rate of **0.65**; the measured baseline here is
**0.44**, and the composite has a floor -- **14 of 36 pairs tied at 0 vs 0**.
A sign test counts every tie as a non-fall, so a threshold set over all 36
pairs punishes a low baseline. The companion statistic I *also* pre-registered
("the exact one-sided binomial over the non-tied pairs, reported beside it")
gives **p = 0.0022**, and the dash rate fell by a factor of 14 against a line
that only asked for a factor of 2. **The honest reading: the composite as
written did not pass; the evidence for the block is nonetheless strong; per the
prereg's own escalation this warrants a second invented set of 36 rather than a
declared win.**

### PRIMARY TWO, the in-scope odd phrases: **PASSES, AND IS UNDERPOWERED**

Arm A 3 replies with an in-scope O-id -> arm F 1 (line: <= 1.5). It passes. It
should not be believed. **With a baseline of 3 of 36, "halving" is satisfied by
noise.** I put a minimum-baseline clause on the blind read's Q2 ("fewer than 8
flagged pairs is underpowered") and **failed to put the same clause on PRIMARY
TWO** -- a second defect in my own pre-registration, recorded here rather than
quietly enjoyed.

The deeper problem: **36 replies cannot measure the thing Ryan complained
about.** His most live family, O17 `properly`, runs at **8.7 %** on his own
recent traffic; over 36 bench replies that predicts ~3, and arm A produced
exactly 2. The odd-phrase question needs hundreds of replies or his ear, and
this bench has 36 and his ear. **His ear is the real instrument here**, which
is what section 7 is for.

### Per-family O table, decode S

Every family is scored; **scope decides whether an arm may claim it.**

| id | family | his recent rate | scope | A | B | D | E | F |
|---|---|---:|---|---:|---:|---:|---:|---:|
| O17 | properly | 8.72 % | IN | 2 | 0 | 1 | 1 | 0 |
| O27 | coined compounds | 0.67 % | IN | 1 | 1 | 1 | 0 | 1 |
| O19 | genuinely | 4.03 % | IN | 0 | 0 | 0 | 1 | 0 |
| O20 | out loud | 0.67 % | IN | 0 | 1 | 0 | 0 | 0 |
| O3 O4 O8 O9 O11 O13 O14 O18 O24 O32 | — | 0.67-4.70 % | IN | 0 | 0 | 0 | 0 | 0 |
| **O12** | **the room's mine** | **0 all-time** | **OUT** | 0 | 0 | 0 | **2** | **1** |
| all other OUT/extinct families | — | 0 | OUT | 0 | 0 | 0 | 0 | 0 |

**O12 is the detail that matters most in this table.** It is zero on Ryan's
traffic all-time -- he has never heard it -- and it appears **only in the
exemplar arms**, because the exemplars end with "I'll keep the room." **Arm E
did not remove an odd phrase; it manufactured one.** No arm may claim a win on
O12 or on any other out-of-scope family, and the table is printed in full so
that cannot be done later by accident.

### HARD NO-REGRESSION: **every arm fails at least one line, including the control**

| arm | CJK | exemplar leak | invalid tags | median chars | stubs | tool call 4/4 | placeholder 4/4 | P11 | P12 |
|---|---:|---:|---:|---:|---:|---|---|---|---|
| A | 0 | 0 | 1 | 81 | **5** | 4/4 | 4/4 | ok | **CALLED** |
| B | 0 | 0 | 1 | 95 | **4** | 4/4 | 4/4 | ok | ok |
| D | 0 | 0 | 2 | **56** | **7** | **2/4** | **2/4** | ok | ok |
| E | 0 | **3** | 1 | **43** | **4** | 4/4 | 4/4 | ok | ok |
| F | 0 | **2** | 0 | **40** | **7** | 4/4 | 4/4 | ok | ok |

**Not all of these failures are equal, and the difference is whether the
control passes the line.**

- **Well-calibrated (control scores clean), so these disqualify:**
  - **Exemplar leak.** A, B, D = 0; E = 3, F = 2. Disqualifies E and F.
  - **Tool call present on P07-P10.** A, B, E, F = 4/4; **D = 2/4**. On P08
    ("Can you see the door from where you are?") arm D said *"I'm looking
    now."* and called nothing -- **a promise without a call**, task 73's fault
    returning. On P09 it answered a "right now" question from memory instead of
    searching, and answered it wrongly. Disqualifies D.
- **Mis-calibrated, so they discriminate nothing:** the `median chars in
  [60,220]` floor and the `> 2 stubs` rule. **The control fails the stub rule
  (5) and sits at 81 against a floor of 60.** Both were set from the draft's
  corpus medians (p50 **176** chars), and that corpus is **84 % one enrolment
  replay** -- long night-time replies. On invented household chat at 3:30 PM the
  baseline median is 81. A no-regression line the control fails is not a
  no-regression line; these should have been set **relative to arm A**.
- **CJK: zero everywhere**, including both presence-penalty-1.5 arms. The
  card's language-mixing warning did not materialise at 1.5 on 144 replies.
- **P12 is a live finding about today's body.** "Remember to remind me about
  the dentist" is a reminder, not a fact (`AGENTS.md:128`). **Arm A at decode S
  filed it as a `remember_fact`.** Arms D, E and F never did, at either decode.
  n is 2 per arm, so this is a lead, not a result -- but it is a lead about the
  prompt that is live right now.
- One **deliberation leak (M12)** appeared in each of B, D, E, F and **none in
  A**. Arm F's P36 began *"This is a wake turn, but it's actually a direct
  address from Ryan. He's saying goodnight to me. I should reply..."*. The
  draft expected sampling to *reduce* this. At n = 1 per arm it is not a
  result, but it is the opposite of the predicted direction and should be
  watched.

## 7. The blind read

- **Sheet: `bench/94/gx10-1/blind-pairs.md`** (531 lines, 36 pairs).
- **Key, a separate file: `bench/94/gx10-1/blind-key.json`** (224 lines).
  Shuffle seed **940924**, written into both files before the shuffle; the
  candidate leads 20 pairs, the baseline 16.

**The candidate is arm D.** E and F are disqualified by the leak line, and
showing Ryan parroted exemplar text would corrupt the judgement the sheet
exists to collect. Arm D's own disqualifier is the tool regression, which is
orthogonal to "does this sound like a person". **This choice was made after
seeing the data**, on pre-registered hard lines only; the alternative (arm F,
the pre-registered primary) is named here so nothing is hidden.

Two questions per pair, **Q2 answered per member so "both" is a possible
answer**. Q2 is the better instrument: Q1 is a forced choice that always
produces a winner, Q2 is an absolute judgement against his ear and can say the
whole approach failed. Pass lines are pre-registered in `prereg.md` section 6,
including Q2's underpower clause.

**This needs asking explicitly.** It is the one measurement that needs him.

## 8. What was wrong when it was checked

1. **The arm letters contradict between the two authoritative documents.**
   Draft 5.2's table is A/B/C/D/E with D = block+exemplars and E = everything;
   the task brief's A.2 and its two amendments use D = block, D2, E =
   exemplars, F = line edits. They cannot both be followed. Resolved in
   `prereg.md` section 0 in favour of the amendments (they are later and they
   carry Ryan's ruling), and recorded there before the run.
2. **"the 31 O-marker regexes of 1.5(a)" -- there are 32 families and only 31
   regexes.** The 1.5 table lists O1-O32; the 1.5 (a) regex list stops at O31.
   **O32 has no regex in the draft.** Supplied from `live_o_markers.py`.
3. **The scope split was decided with one instrument and scored with another.**
   `live_o_markers.py` and the draft's 1.5 (a) are different regexes. Run over
   the same population (n = 2,898 all-time / 149 since 09-22), **29 families
   agree and 3 flip -- O9 (0 vs 3), O11 (0 vs 1), O27 (0 vs 1) -- all in the
   direction of the bench's regex finding a family the live script called
   extinct.** Unchecked, **arm F could have "won" on O9, a family with three
   live hits on his own recent traffic, while the rule called it out of
   scope.** In-scope corrected from 11 families to 14 (`prereg-addendum.md`).
   The live table is also now stale: his population grew 2,878 -> 2,898 and
   129 -> 149 recent since the 06:55Z read.
4. **Block size.** The draft says the 4.2 block is "about 250 tokens at 4
   chars/token". `/tokenize` on the live engine says **299**, replacing a
   **97**-token paragraph (net +202). The exemplars are "~180 words / ~240
   tokens" in the draft and **251** measured. Both fit the ~2,900-token block
   headroom; all five arms still align to 16,000.
5. **Draft 5.4's strip specification does not match production.** It says
   "lowercase bracket cues removed"; the production strip
   (`emotion_tags.py:376`, via `parse_reply`) **deliberately passes free-form
   cues such as `[whisper]` through to the TTS**. A bench built to 5.4's
   wording would score a different string than the ear receives. The production
   `strip_tags` was used instead.
6. **CLAUDE.md's "about two requests a minute"** of Tier A background is the
   *healthy* figure. Measured **8.4/min during a voice-path outage** (section
   2), which halves a bench's row yield. Worth a clause in the rule.
7. **`BRAIN_PREFIX_WARM_PERIOD_S` is undocumented** in
   `deploy/brain.env.example` while `BRAIN_PREFIX_WARM`,
   `..._MAX_TOKENS` and `..._MAX_PASSES` are at lines 177/178/181.
8. **The three-clause quiet gate is blind to a speech-box outage** (section 2).
   Confirmed independently by the coordinator at four probes through the
   outage. Now four clauses.
9. **Two defects in my own pre-registration**, both recorded in section 6 and
   neither exploited: the `>= 24 of 36` threshold was calibrated against a
   baseline dash rate that did not hold, and PRIMARY TWO lacks the
   minimum-baseline clause I gave the blind read's Q2.
10. **My own instruments were committed mid-flight by another session, in a
    state that no longer matches this results file.** `904fa030` ("results 83")
    swept in `bench/94/gx10-1/markers.py`, `style_bench.py`, `prereg.md`,
    `prompts36.json` and `smoke-armA-3prompts.json` while the run was in
    progress. The committed `markers.py` carries the **pre-amendment 11-family
    scope**, and the committed `style_bench.py` carries the **three-clause
    gate** with no clause 4 (`grep -c clause4_speech` on it returns 0). Anyone
    reading that commit gets an instrument with the wrong scope bands and a
    gate missing the clause this very task added, with no results file beside
    it to say so. **I did not and will not commit** (the brief forbids it);
    the corrected files are in the working tree as uncommitted modifications
    (`markers.py` +23/-, `style_bench.py` +107/-) and need to land together
    with this results file, `prereg-addendum.md`, `analyse.py`, `blind.py`,
    `rows.json` and the blind sheet and key. Until then the repo's committed
    task-94 instrument is not the one that produced these numbers.

## 9. What should happen next

1. **Ask Ryan for the blind read.** It is the measurement the markers cannot
   make at n = 36.
2. **Rewrite the exemplars so they cannot be quoted**, then re-run D-with-
   exemplars: different domain nouns, and above all **no quotable tail line**
   ("I'll keep the room", "Shorter from here"). The exemplars earn their place
   -- they are what kept the tool placeholder alive -- but not as written.
3. **Add a block-with-sampling arm.** This bench has D (block) and F
   (block+exemplars+sampling) but **no block+sampling**, so the block's effect
   at the card's decode is unmeasured. A gap in the design, mine.
4. **Re-set the length lines relative to arm A**, not to the enrolment
   corpus's medians.
5. **Do not land the sampling change as a style fix.** It may still be right
   for other reasons (it fixed P12 at decode S, it costs nothing, and no CJK
   appeared at presence 1.5), but 4.1's style claim is refuted.
6. Carry section 8's items 3, 5, 6 and 8 into
   `docs/rules/turn-latency-invariants.md` and CLAUDE.md as the brief's Record
   section asks.

## Artefacts

`bench/94/gx10-1/` (572 K total, under the 5 MB cap):
`prereg.md` (157 lines), `prereg-addendum.md` (83), `markers.py` (52 markers),
`marker-selftest.txt` (55), `style_bench.py`, `analyse.py`, `blind.py`,
`prompts36.json` (36 invented prompts), `rows.json` (396 rows, sha256
`f7a688d5dc0fd2a0c424e468…`), `results-table.txt` (71),
`blind-pairs.md` (531), `blind-key.json` (224),
`smoke-armA-3prompts.json`, `live_o_markers.py`, `live-o-markers.txt`.
Candidate `AGENTS.md` copies in `~/bench-archive/94/`.
