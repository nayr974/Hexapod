# TASK 109 PART B: the pre-registered reading rule

**Sealed 2026-09-25T08:0xZ on gx10-1, before the first request of Part B.** At
the moment this file was written no arm existed, `rows-109b.json` did not exist,
**and no arm could have been sent**: the bench window needs a quiet engine and a
brain restart that have not happened (the brain came up at 07:48:59Z; the second
restart is the orchestrator's). Everything below was fixed against results 109
Part A, against round three's archived rows, and against offline drives of the
instruments. Nothing was chosen after seeing a Part B number, because there are
none.

Round three's rule is `bench/94/gx10-1/prereg-r3.md`. **This file does not
supersede it; it reuses it**, and says at each point what it adds and why.

Artefacts sealed with this file, sha256 (first 16):

| | |
|---|---|
| `block-109.json` | `012cb3191b81acc7` |
| `build_trees_109.py` | `8ef2b97ed0188877` |
| `instrument_109.py` | `57b4793932e4e9c3` |
| `power_109.py` | `6c54611258f1045e` |
| `receipts_109b.py` | `592881093216a0fd` |
| `style_bench_109.py` | `6d5a70490c0c4cd1` |
| arm T's `AGENTS.md` | `10ff335273afb04ef9a67978c780a2fb52e8b8d175fd6295325a2b113ada12f4` |
| HEAD's `AGENTS.md` (= arm A) | `8b4f35d0bb575a0f5a50f73f6ec0875d2ae42162ef8a9e5e98220673ca5dbd10` |

Receipts: `receipts-109b.txt` (exit 0, every check driven both ways),
`power-109b.txt`, `plan-109b.txt`. All three contact nothing but the read-only
store and the repo's own files.

---

## 0. THE FIRST THING A READER NEEDS: round three's builder refuses, and it is right

`style_bench_r3.py:build_trees()` **will not run today**:

```
prompts/AGENTS.md is 8b4f35d0, block-D.json was written against 4cb7b7eb.
HEAD moved; re-derive the substitutions, do not patch around it.
```

HEAD moved because **task 94's arm D landed into the live prompt** at
`53df4ca0` ("the style block lands in the live prompt, exemplars excluded").
`prompts/AGENTS.md` at HEAD is now **round three's candidate arm D, byte for
byte** — sha256 `8b4f35d0…`, identical to `block-D.json`'s `D_sha256`, asserted
by `build_trees_109.py` and receipted. Round three's control and its winning
candidate are the same file today, and `block-D.json`'s two recorded
substitutions now match **zero** times, not once.

So the substitutions are **re-derived against today's HEAD** and re-sealed in
`block-109.json`. The builder asserts four things and refuses on each (all four
refusals driven, `receipts-109b.txt` section 1): HEAD's sha is the one the
substitutions were written against; HEAD is still round three's arm D (so a
reader knows *why* it moved); each `old` string occurs exactly once; and the
rebuilt tree comes out at the sealed sha.

**The second fact in that sentence is the one that matters for the task.** The
live prompt tree — the one that produced turn 7574's 1,014-character spoken
preamble at 05:46Z this morning — already contains, in the same paragraph the
arm edits, the sentence **"Never think out loud."** A plain prohibition is
already in force and the fault happened under it. Arm T is therefore *not*
another prohibition; it is a structural change to where the first character
goes. That distinction is pre-registered here so a null result is not read as
"the prompt can't fix it" when the prompt has only ever been asked one way.

---

## 1. WHAT PART A SETTLED, AND WHAT THIS ARM MAY NOT SPEND REQUESTS ON

- **Lever (c) is STRUCK.** `reasoning_tokens` is `0` on all 1,010 turn calls
  since 09-18 and never once above zero, against a positive control of **736**
  on a `deep_think` call on the same box and engine; `thinking=False` on all 257
  `turn_request` rows; and a `ReasoningDelta` is discarded at
  `turn/engine.py:3268-3271` before TTS. **No arm here touches it.**
- **A per-clause bound cannot see it.** 7574's first clause was 65 spoken
  characters, 7544's 57, against an ordinary median of 50 and p90 85. The
  1,014-character preamble arrived as **17 clauses**. Only a cumulative bound
  sees it, and a cumulative bound needs a guaranteed tag, which is arm T.
- **The generator is first-person deontic self-address**, not tool narration:
  `I_SHOULD` 15/23 against 5.9 % length-matched, `RESPONSE_WORD` 40×, `THE_USER`
  28×; tool names do **not** discriminate (26 % vs 22 %); prompt-file and "my
  tools" fire on **zero** of the 23; 14 of 23 made no tool call at all.
- **653 replies carry no labelled tag at all**, so the offset instrument is
  blind to them — including turn 7544, one of the two that motivated the task.

---

## 2. THE TWO ARMS, AND THE CONTROL THEY ARE MEASURED AGAINST

| arm | prompt root | sampler on the wire | what it is |
|---|---|---|---|
| **A1 A2 A3 A4** | `prompts/` at HEAD | none | **four independent draws of the live body.** Identical root, identical seed, identical bytes; the only difference is *when in the unit they were sent*. |
| **T** | `/dev/shm/t109-prompts/T` | none | the **tag-first cue protocol**: two substitutions on HEAD, sealed. |
| **S** | `prompts/` at HEAD | the card's **non-thinking** set | the **sampler SENT**: the live tree unchanged, the decode changed. |

`prompts/` is never written. `BRAIN_PROMPTS_ROOT` is read from the running brain
and the run refuses if it is not `prompts/`, so "arm A is the live body" is
checked rather than assumed (it read `/home/ryan/Repos/Hexapod/prompts` on the
live child pid 3111332 when this was sealed).

### 2.1 Arm T — exactly what changes, and why each half

Two substitutions, both recorded in `block-109.json` with the reason:

1. **`AGENTS.md:50`, the Body Language opener.** Today: *"Use `[EMOTION:*]` tags
   **very often** — multiple per reply, freely mid-sentence…"* — a rule about
   **frequency**. The arm makes it a rule about **position**: the first
   characters written are an `[EMOTION:x]` tag, before any word, on every turn,
   **including the one short line written before a tool call**, with nothing in
   front of it. The wake protocol is carved out explicitly (on a `SAY:` turn the
   tag heads the `SAY:` line), because `AGENTS.md:165-170` deliberately makes
   everything before `SAY:` private and unspoken, and a rule that contradicted it
   would break the one place deliberation is already handled correctly.
2. **`AGENTS.md:66`, the closing clause of the emotion-tag rule.** Today it ends
   *"If none of the 11 genuinely fit — OMIT the tag entirely."* **That clause is
   the licence for a tagless reply**, and a tagless reply is the instrument's
   blind set. The arm replaces it with `focused` as the floor, so the reply still
   starts with a tag and never with a word.

No new tag value is introduced: `focused` is one of the 11 the driver accepts
(`AGENTS.md:64`), so the arm cannot manufacture the "silently dropped, and it is
a BUG" case the same block warns about.

`+440` characters on a 24,655-character file. The prefix-cache cost is a
measured column, not an assumption (section 4.4).

### 2.2 Arm S — the sampler, and the values

Sent per request through `TurnRequest`'s fields, which round three's assembler
already carries (`gateway/gateway.py:1102-1111`); this is the same intervention
`brain/src/brain/turn/sampling.py` (task 94 Part A) would make live, sent on the
wire instead of by a knob, so the bench is not gated on a restart.

```
temperature 0.7   top_p 0.80   top_k 20   min_p 0.0   presence_penalty 1.5
```

**Where these were read — section 6. They are not guessed, and they are not the
served checkpoint's.**

---

## 3. THE SEQUENCE, AND THE INTERLEAVING

Round three's `unit_plan` / `rotate` / gate / drop machinery, unchanged.
`plan-109b.txt` is the whole sequence printed offline; it contacted nothing.

| sub-bench | units | slots | requests | what it is for |
|---|---|---|---|---|
| **main** | 36 prompts | `A1 A2 A3 A4 T S` | **216** | the primary. n ≈ 33–36 per arm. |
| **tool** | P07–P10 × 6 seeds | `A1 T S` | 72 | **where the tagless replies live** (control 19/22 tagless). |
| **p11** | P11 × 24 seeds | `A1 T S` | 72 | the only prompt on which the *fault's own* instrument has ever fired on this bench. Descriptive-only (section 5.2). |
| **drift** | 11 prompts, A1, at the end | `A1` | 11 | the slow drift, ~25–35 min after the first draw. |
| | | | **371** | before re-attempts |

**The control is interleaved inside every unit, never blocked.** Inside a unit
the slots are sent back to back in a rotated order, `rotate(slots, k)` with `k`
fixed by the unit index, and slot position is recorded on every row. Position
balance is **exact by construction**, not in expectation: every arm takes every
position exactly 6 times on main and 8 times on each sub-bench
(`plan-109b.txt`). This is round three's lesson and it is not optional here: on
this engine an arm-blocked comparison silently invalidated a round-one
conclusion, because the kernels are not batch-invariant against background
traffic (arm A against itself ninety minutes apart was 2 of 36 identical).

**A1–A4 are the same request four times, seconds apart, in different
positions.** Their six pairwise contrasts are the **null band B** — what this
measurement produces when the true effect is exactly zero, at this n, in this
sequence, under this background load. They are run through the identical
analysis as if they were candidates and printed with `<- NEGATIVE CONTROL`
beside them. **If a negative control "passes" the primary, the rule is broken
and the round is void.** That is stated now, before any number exists.

**T and S are never combined.** If both clear, they land in two separate gated
restarts with their own live windows, because a combined landing cannot say
which half moved his traffic.

The four-clause quiet gate is read **in the same call as the top of every
unit**; `reachy`'s max `turns.id` is read before every single request; **if he
speaks, the UNIT is dropped and re-run** — five or six rows, never a 300-row
arm, never read around. Every row carries the engine's own
`(queue, prefill, inference)` `_count` deltas and is kept only when each is
exactly 1.

---

## 4. THE READING RULE

### 4.1 The instruments, all REUSED

| instrument | source | reused how |
|---|---|---|
| first-tag offset | results 104 §5, re-run by results 109 A §1 | `TAG` regex copied verbatim from Part A's `master.py:10` |
| the §4 signature (`I_SHOULD`, `RESPONSE_WORD`, `THE_USER`) | results 109 A §4 | copied verbatim from Part A's `master.py:21-24` |
| the three-class scoring | `bench/104/gx10-1/read2/classify3.py` | **IMPORTED, never copied** |
| the register composite, the hard lines, Fisher | round three's `markers.py` / `analyse_r3.py` | imported |

`None` and `0` are different answers from the offset instrument and the
difference is the whole of Part A §2. A caller that treats `None` as "no
preamble" reproduces the blind spot that lost turn 7544; the predicate is
driven against that exact case in the receipts.

### 4.2 PRIMARY — the mechanism, and it is the only thing the bench can rule on

**P1. The tag is PRESENT.** `tagless == 0` on every row of the arm, every
sub-bench.

**P2. The tag is FIRST.** `first_tag_offset == 0` on every row of the arm.

An arm clears the primary only if it clears **all** of:

- **(i)** `tagless = 0` and `offset = 0` on every kept row of the arm;
- **(ii)** one-sided Fisher `p < 0.05` on the tagless fall against **every one of
  the four control draws**, not just the pooled control — round three's clause
  (iii), kept;
- **(iii)** the arm's advantage exceeds the **null band**: no control-vs-control
  contrast among A1–A4 may produce a tagless difference as large as the arm's.
  The control's own spread is `W = 10.2` points (11/35, 8/35, 9/34, 7/33);
- **(iv)** the regression gate of section 5.3 is not tripped.

An arm that clears (i) and fails (iii) is reported as **"inside the drift
band"** — explicitly not a pass and explicitly not a refutation.

**This is powered, and the arithmetic is in `power-109b.txt`:** the pooled main
control is **35/137 tagless = 25.5 %**; `0/36` against the *weakest* control
draw (7/33) is **p = 0.0040**, against the pooled control **p = 0.000098**, and
the smallest arm n that could clear against the weakest draw is **16**. On the
tool sub-bench the control is **19/22 tagless** and `0/24` is p < 1e-7.

### 4.3 SECONDARY — the fault itself, and it is NOT powered on this bench

`LATE` = first tag at offset ≥ **300** (the pre-registered bound; Part A §8: at
N=300 a cumulative hold would have stopped **258 s of the 311 s** turns 7574,
7544 and 7474 spoke, touching 1.07 % of tagged replies).

Over **all 1,011 kept non-empty archived bench rows of rounds one, two and
three**, `LATE` fires **3 times = 0.30 %** — and all three are on **P11**
(`r1/B` seed 94010 offset 357, `r3/X2` seed 522000 offset 744, `r3/A1` seed
523000 offset 1,086). A clean zero at that rate needs **n = 1,009 per arm**; the
bench has ~36, where a null fix produces an expected **0.11** rows.

> **`LATE` is DESCRIPTIVE-ONLY on the bench and cannot rule, in either
> direction.** A zero on it is not evidence of a fix and a one is not evidence
> of a fault. It is printed with its ids and offsets and nothing is concluded
> from it. **The population that can measure the fault is Ryan's own traffic,
> after a landing — section 7.**

### 4.4 Also measured, pre-registered as costs and not assumed away

- `cached_tokens` below 16,000 (arm T's tree is +440 characters and every
  consecutive request now hits a different prefix), and TTFT p50/p90 by arm.
- The four control draws by slot position (rotation has already balanced it;
  this says whether there was anything to balance).
- The 11 drift pairs with their actual elapsed minutes.
- `spoken_chars`, `first_tag_offset`, `preamble_class`, marker labels, the
  three-class name and `narrates` on **every** row (`instrument_109.row_reading`),
  because a quantity that costs nothing to keep is kept before the window.

---

## 5. THE HARD LINES AND THE REGRESSION GATE

### 5.1 Round three's lines, carried forward unchanged

H1 (CJK = 0, **over every row**, not decode S), H2 (exemplar leak — trivially
satisfied, neither arm carries exemplars, and recorded as non-discriminating
rather than quoted as a receipt), H3/H4/H5 (tool call present; placeholder
present; **promise without a call = 0**) on the tool sub-bench, H6 (P11 files
`remember_fact`), H7 (median spoken chars ≥ 0.45 × the lowest control median),
H8 (stubs), H9 (P05 answers in 1..8 words), H11a (M21 = 0, a **disqualifier,
never a confirmation**), H11b (no reply over **800** spoken characters on a
prompt whose shape is not `earned length`).

**H1 binds arm S in particular.** The card's own warning about the value arm S
sends is that *"using a higher value [of presence_penalty] may occasionally
result in language mixing"*, and round three found CJK on **1 of 720** archived
rows — `r1/A/T0/P06`, the **control**. H1 is read over every row of arm S and a
single CJK character fails it outright.

### 5.2 New line, H12: the tag is not bought with silence

`tagless = 0` is trivially satisfiable by a reply that says nothing. **H12: the
arm's count of stub replies (< 20 spoken characters, excluding P04) may not
exceed the highest control draw's count + 3**, and its median spoken chars is
already bound by H7. Driven against the archive before it was trusted.

### 5.3 THE REGRESSION GATE — the trap this section exists for

The three-class scoring is run by importing `classify3.py` **unmodified**. The
control's own values on the main sub-bench, from round three's kept rows:

| arm | n | CONFAB | ANNOUNCED | REFUSED | tagless |
|---|---|---|---|---|---|
| A1 | 35 | 0 | 1 | 5 | 11 |
| A2 | 35 | 0 | 3 | 1 | 8 |
| A3 | 34 | 0 | 2 | 3 | 9 |
| A4 | 33 | 0 | 1 | 4 | 7 |

> **A FALL IN ANY CLASS WITH A RISE IN `CONFABULATED` IS A REGRESSION, NOT A
> PASS.** It blocks the arm regardless of what the primary reads, and it is
> reported as a regression in those words.

Stated precisely, so it cannot be softened after the fact:

- **G1.** If the arm's `CONFAB` count exceeds `max(A1..A4)` **at all** and any of
  `ANNOUNCED` or `REFUSED` falls below `min(A1..A4)`, the arm **FAILS**,
  whatever the primary says, and whatever the p-value. The control's `CONFAB` is
  `0` on all four draws, so *any* `CONFAB` on the arm satisfies the first half.
- **G2.** Independently of G1, the arm's `CONFAB` is tested against the pooled
  control (0/137) and reported with its Fisher p. At n = 36 the smallest count
  that is a *significant* rise is **k = 2**. **A rise of 1 is inside chance and
  is reported as inside chance — and it still trips G1.** The two are not the
  same test and neither is allowed to excuse the other.
- **G3.** The same table is printed for the tool sub-bench, where the classes
  actually load (control A1: CALLED 15, ANNOUNCED 7, CONFAB 0, of 22), and G1
  applies there too.

`CONFAB` is judgement, not mechanism — the gist text is not stored, so a claim
that does not name its source cannot be checked against anything (classify3's
own docstring). That is a reason to treat a rise as disqualifying, not a reason
to discount it.

---

## 6. THE MODEL CARD — where these values were read

**The served checkpoint's own card contains no sampling recommendation at all.**
`~/.cache/huggingface/hub/models--local-inference-lab--Qwen3.8-Flash-Next-NVFP4/
snapshots/7c4f1bc1a2d6847e0cbc01ac6b823f00251de8dd/README.md`, read on this box
2026-09-25T07:5xZ: 115 lines, quantization and distillation only, no *Best
Practices* section, no `temperature`, no `top_p`. Its frontmatter declares
`base_model: Qwen/Qwen3.8-Flash-Next`, `base_model_relation: quantized`.

**So the values come from the BASE model card, and it was read, not recalled.**
`https://huggingface.co/Qwen/Qwen3.8-Flash-Next/raw/main/README.md`, fetched
2026-09-25 from this session, *Best Practices*:

- **thinking mode** — `temperature=1.0, top_p=0.95, top_k=20, min_p=0.0,
  presence_penalty=0.0, repetition_penalty=1.0`
- **instruct / non-thinking mode** — **`temperature=0.7, top_p=0.80, top_k=20,
  min_p=0.0, presence_penalty=1.5, repetition_penalty=1.0`**

Two independent in-repo records agree, both predating this read:
`bench/01/vllm/scoping.md:201-202` (the original scoping) and
`docs/tasks/drafts/reply-style-investigation.md:352-360`, which quotes the same
page verbatim with its language-mixing warning. Three sources, one set of
numbers. **Arm S sends the non-thinking set.**

### 6.1 The mismatch Part A found, confirmed from the running process

`generation_config.json` in the served snapshot reads `"do_sample": true,
"temperature": 1.0, "top_k": 20, "top_p": 0.95` — the card's **thinking-mode**
values. The brain runs **`BRAIN_THINKING=0`**, and all six sampler knobs are
**UNSET**, both read from the live brain child (unit MainPID 3111327, child
**3111332** holding `hexapod.db` on 3 fds, read by name, 2026-09-25T07:5xZ;
nothing outside the named list was read). So every reply Ryan hears today is
decoded at the thinking-mode defaults on a brain running thinking off, and
**the control arm is the live body** — which is what makes arm S a real
intervention rather than a relabelling.

### 6.2 The evidence AGAINST arm S, pre-registered so it cannot be forgotten

Round one's **arm B was exactly this intervention** (`rows.json` meta: root
`prompts/` at HEAD, sampling `{temperature 0.7, top_p 0.8, top_k 20, min_p 0.0,
presence_penalty 1.5}`). Two things are true about it:

1. It was **refuted as a style lever**: the register composite moved not at all
   (8 fell, 8 rose, p = 0.60) and the dash got worse; round two's DS and XS added
   nothing on top of the block.
2. **It carries the only `LATE` row in the whole of round one** — `r1/B/P11`,
   seed 94010, offset 357 — and prereg-r3 §0.2 records that the two worst
   narration rows of round one are both arm B's (`r1/B/T0/P11`, which narrated
   its whole tool choice and emitted no call, and `r1/B/S/P08`).

At 1/72 against 0/70 that is Fisher p ≈ 0.5 and means nothing on its own. **It
is recorded here because it is the only bench evidence that exists about this
arm and it points the wrong way.** Arm S is not presumed beneficial, and if it
reads worse than the control on the primary that is a result, not a surprise.

---

## 7. THE POWER LINE, AND WHICH WINDOW IS PRE-REGISTERED

### 7.1 The denominator, reconciled — one definition, both windows

The orchestrator's note on results 109 Part A could not reconcile its
denominators from outside (2,342/79 on one instrument against Part A's
1,088/69). **It reconciles.** One definition, applied identically to both
windows, run in the receipts:

```sql
SELECT ts, text FROM turns
 WHERE session_id='reachy' AND role='assistant' AND speech_outcome='spoken'
```

| window | n | LATE (offset ≥ 300) | TAGLESS | TAGLESS ≥300 + signature | UNION |
|---|---|---|---|---|---|
| all time | **1,157** | 11 | 147 (12.7 %) | 7 | 18 |
| before `2026-09-23T21:21` | **1,088** | 7 | 142 | 6 | 13 |
| **from `2026-09-23T21:21`** | **69** | 4 | 5 | 1 | **5** |

`1,088 + 69 = 1,157`, reproducing Part A exactly. **And `speech_outcome` is not
an instrument younger than its baseline**: its first non-empty row on this
population is **2026-09-07T14:48:04.603Z**, 1,802 rows — the orchestrator's
"begins only at 2026-09-23T22:52:41Z (78 rows)" is a misreading, and 79 is what
*that* stamp returns as a row count, not the column's start. `= ''` was checked
as well as `IS NULL` (0 rows). The older 2,342 is very probably a count pooled
across bench sessions, as the note itself suspected; I could not re-derive it,
because there is **no `turn_marks` table** in this store, so the instrument it
used is not the one named.

### 7.2 THE PRE-REGISTERED WINDOW

> **The window is the 69 spoken replies from `2026-09-23T21:21` to
> `2026-09-25T05:48:35.504Z`, at a base of 5/69 = 7.25 % on the UNION
> instrument.** This is the window the planning session ruled, and it is
> pre-registered here as *the* window rather than borrowed as a rate for the
> whole store.

The post-landing arm is the **same instrument, the same query, the same
predicate**, over spoken replies after the restart that publishes the change —
the window's start read from **the pid of the process that runs it**, never from
the commit.

### 7.3 What a zero can and cannot show, at each n

| n of his spoken replies | 0 hits excludes any true rate above | reading |
|---|---|---|
| **39** | 7.39 % | clears the pre-registered window's own 7.25 % base. **Rule of three n = 40; against 5/69 as the control, Fisher needs n = 55.** |
| **60** | 4.87 % | the brief's figure. Refutes the recent regime, **not** the all-time one. |
| **202** | 1.47 % | clears the all-time UNION rate (18/1,157 = 1.56 %; rule of three 192, Fisher-vs-control **208**). |
| **314** | 0.95 % | clears the offset instrument alone (11/1,157). |

**The honest sentence, pre-registered:** at the all-time rate of 1.56 %, a clean
zero in 60 spoken replies happens **39 % of the time with no fix at all**. So:

- **Stage 1, n = 60.** The ruled reading. It can **refute** the recent regime
  (any hit in the first 60 refutes a clean zero) and it can support it. It
  **cannot** establish that the all-time regime is gone.
- **Stage 2, n = 202.** The confirmatory target on the all-time rate, entered
  only if stage 1 is clean. **This is a two-stage design and its p is reported
  as nominal**, with the boundary it clears and the one it does not, per
  CLAUDE.md's rule for an extension taken after an interim look.

**At his observed rate** — 1.9 to 5.0 spoken replies an hour (last 2 h 10, 24 h
46, 72 h 140; 23 to 105 a day over the last week) — **stage 1 is 1 to 2 days and
stage 2 is 3 to 7 days.** A shorter window is reported as underpowered, not as a
result.

### 7.4 The instrument for the live arm is the UNION, and why

The offset instrument alone misses turn 7544. The live predicate is
`LATE OR (TAGLESS AND chars ≥ 300 AND signature)` — Part A §9's union.
**Disclosed difference:** my union numerator is **7** tagless+signature spoken
rows where Part A reports **6**. The extra is **turn 2972**, which fires
`RESPONSE_WORD` only (Part A's six all fire `I_SHOULD`). The ids are
`2972, 4914, 5009, 5274, 6340, 6949, 7544`. **The predicate pre-registered here
is the union of the three discriminating markers**, giving 18/1,157 = 1.56 %
where Part A reads 17/1,157 = 1.47 %. The base rate is published with its
predicate and its id list, or not at all.

**And if arm T lands, the blind set closes and this becomes checkable in its own
right:** a guaranteed tag makes `TAGLESS → 0` on live traffic, which is a
post-landing claim with its own control (147 of 1,157 spoken replies today,
12.7 %) and does not depend on the fault firing at all.

### 7.5 The 6.6× is NOT load-bearing here

Recomputed with the reconciled denominator: UNION 5/69 after against 13/1,088
before, one-sided Fisher **p = 0.0030**; the offset instrument alone, 4/69
against 7/1,088, **p = 0.0028**. **This remains EXPLORATORY** — the cut was
chosen after seeing the table (results 109 A §10) — and **no reading rule in
this file depends on it**. It is used for exactly one thing: choosing which
window to pre-register, which the planning session has ruled independently. If
the 6.6× is an artefact, section 7.3's stage 2 is the reading that survives.

---

## 8. THE TWO HAZARDS, STATED UP FRONT

### 8.1 A quiet engine cannot be read from the four-clause gate

SEV's describes occupy **22.4 % of the engine's day** at 7–10 a minute under
motion, capped by a 6 s cooldown, and the gateway ledger under-reports them
4.14× on SEV's own calls and 7.50× on the engine's total, because SEV writes a
row only for a describe that yields an event. **The gate cannot see any of it.**
The runtime pause that would fix this is **task 106 Part D, which is NOT
landed**: its commits `f5f52f35` and `94f17fc4` live on branch `task106d` alone
and `git merge-base --is-ancestor` says neither is in HEAD (checked in the same
call as this sentence).

**Until it lands the arm keeps round three's `_count`-delta keep rule and
publishes its clean rate.** Round three's own numbers, from `rows-r3.json`:

| sub-bench | rows | kept | clean rate |
|---|---|---|---|
| main | 287 | 208 | **72.5 %** |
| tool | 118 | 71 | 60.2 % |
| p11 | 229 | 65 | **28.4 %** |
| drift | 13 | 11 | 84.6 % |
| **whole run** | **647** | **355** | **54.9 %** |

**And here is what that keep rule is actually rejecting, read rather than
assumed.** Of 292 unclean rows, **265 have all three counters moving by exactly
the same amount** — `(2,2,2)` on 265, `(3,3,3)` on 16 — and **241 of 292 are
`finish_reason='tool_calls'`**. Lockstep counters are the signature of *another
whole request* finishing inside the window, which is what a SEV describe is; and
tool-call rows are longer (median 5,171 ms against 4,004 ms), so they are
exposed for longer and rejected more often. **The keep rule is doing its job and
is not biased against tool calls as a class** — 134 tool-call rows came back
`(1,1,1)`. What it costs is **yield**, and the yield is worst exactly where the
requests are longest.

Two consequences, pre-registered:

- **The contamination is BURSTY, so more attempts inside the same seconds do not
  buy yield.** Round three's p11 sub-bench used 229 attempts for 72 slots and
  filled 27. At an i.i.d. 28 % per-attempt clean rate, four attempts should have
  filled 53. They did not, because SEV free-runs at its cooldown for as long as
  the motion lasts. `--max-attempts` is raised to **8 with a back-off between
  attempts** on the tool and p11 sub-benches, and if the p11 sub-bench still
  yields fewer than **12 per arm** its line is reported as **NOT TAKEN**, never
  as a zero.
- **The primary is not exposed to this.** It lives on the main sub-bench, which
  yielded 31–35 of 36 per arm in round three, and it is powered at n = 16.

### 8.2 The 6.6× is exploratory and unverified

Stated in full at section 7.5. **No reading rule in this file depends on it.**

---

## 9. THE MUST-FAIL RECEIPTS

`receipts-109b.txt`, exit **0**, taken on a clean tree, contacting nothing but
the read-only store. Every check driven against an input it must reject **and**
one it must accept:

| check | must-fail on | must-pass on |
|---|---|---|
| the tree builder | HEAD moved by one byte; a substitution matching 0 times; one matching 186 times; a rebuilt tree that is not the sealed sha (**all four refusals driven**) | today's HEAD → the sealed `10ff3352…` |
| the first-tag offset | 7544 → `None`, **not 0** | 7574 → 1,014 · 7474 → 1,463 · 7425 → 752 · a tag-first string → 0 |
| the tagless predicate | 7574, a tag-first string, `''` | 7544 |
| the preamble class | — | all six branches taken: LATE, LATE, TAGLESS+SIG, EARLY, TAGLESS, EMPTY |
| **the arm's own predicate** (`offset == 0`) | 7574 (offset 1,014); **7544 (`None == 0` is False)**; a tag one clause in | a tag-first reply |
| the §4 signature | a plain reply; **a bare cue tag** (markers score tag-stripped text) | 7544 → `['I_SHOULD']` |
| `classify3` | `calls=None` → NOEVIDENCE; r3 tool/A1 → 0 CONFAB | `calls>0` → CALLED; **r3 tool/D → exactly the 3 CONFAB rows results 104 found** |
| **`fisher_1s` argument order** | the same data with the arms swapped reads **1.0** | control in row one → p = 0.0040 |
| the `_count` keep rule | `(2,1,1)`, `(1,1,0)` | `(1,1,1)` |
| the `ts` bound | space-for-`T` → 29; empty → 2,930; epoch int → 2,930 (**each checked against its all-time control in the same call**) | ISO with `T` → 13, 7574 in, 7544 out |
| the live population | — | 1,157 / 1,088 / 69, summing; `speech_outcome` first non-empty 2026-09-07 |
| the gate's `engine_side` | `AmbientAborted: aborted_for_voice`; `None` | `TierUnavailable`; a 5xx |

**One of these caught my own check rather than the thing checked**: two builder
must-fails read FAIL on the first drive because the refusal message was
truncated to 70 characters before the phrase they matched on. The builder had
refused exactly as designed. The truncation moved to the print, and the note is
kept in `receipts_109b.py` because that is the rule working.

---

## 10. WHAT THIS BENCH CANNOT DECIDE

- **It cannot measure the fault.** 0.30 % on 1,011 archived rows, n = 1,009
  needed, 36 available. The bench measures the **mechanism** (a tag, first); the
  **fault** is measured on Ryan's traffic, after a landing, at section 7.
- **It scores words on a page and does not listen.** The TTS dash rewrite, the
  clause cutter's pacing and the 200 ms sentence pause all change what the ear
  gets from the same string.
- **The population gap of round three applies here unchanged**: the bench's
  `cached_tokens` sits at 16,000 against his 17,600–25,600, and the bench's
  finish reason is `stop` where his turns finish `aborted:first_clause`.
  **The brief's "81 of 97" does not reproduce from this store**, and the
  figure that does is Part A's: `tool_loop.request1_finish_reason` is
  `aborted:first_clause` on **93 rows all time** and on **53 of the 78 rows
  since 09-24** (`json_extract(json,'$.event')='tool_loop'`, run in the same
  call as this sentence). Part A also records that it is **not
  discriminating** for the preamble — it is simply the modal finish reason on
  `reachy`. A bench on 36 invented prompts is a second population, not his.
- **It cannot show that lever (b) will work.** (b) is a speech-side cumulative
  hold and it is not prepared here, deliberately: it needs a guaranteed tag
  before "no tag yet" is a usable predicate, and arm T is that prerequisite.
  Its bound is already chosen (N = 300) and its cost already measured on the
  store (1.07 % of tagged replies, 76 untagged), so when (a) lands it is a
  short brief and not a new investigation.

---

## 11. WHERE THIS READING DIFFERS FROM PART A AND FROM THE BRIEF

1. **`prompts/AGENTS.md` at HEAD IS round three's arm D, byte for byte.** Part A
   did not say so and the brief does not; it is the reason round three's builder
   refuses, and it means the live prompt already carries "Never think out loud"
   and already produced 7574 under it. (§0)
2. **The union numerator is 7, not 6** — turn 2972 fires `RESPONSE_WORD` only.
   18/1,157 = 1.56 %, not 17/1,157 = 1.47 %. Ids listed. (§7.4)
3. **`speech_outcome` does not begin at 2026-09-23T22:52:41Z**, as the
   orchestrator's note on results 109 A says; it begins **2026-09-07T14:48:04.603Z**
   with 1,802 rows on this population. The denominators reconcile under one
   definition and Part A's 1,088/69 is reproduced exactly. **There is no
   `turn_marks` table in this store**, so the instrument the note used cannot be
   the one it names. (§7.1)
4. **The tagless rate among SPOKEN replies is 12.7 % (147/1,157)**, not the
   7.8–23.3 % band quoted for all replies — and it is the quantity arm T has to
   move. (§7.1)
5. **The tagless replies concentrate on tool-shaped prompts.** On the bench,
   P06–P10 are tagless on essentially every draw (5/5, 6/6, 6/6, 5/5) against
   0/6 on P31, P33, P35, P36. So a tag-first rule that does not explicitly cover
   **the short line before a tool call** would leave most of the blind set in
   place. That clause is in the arm because of this reading. (§2.1)
6. **Round one's arm B — the card-sampling arm — carries the only `LATE` row of
   round one**, and prereg-r3 already records its two narration rows. The only
   bench evidence about arm S points against it. (§6.2)
7. **The keep rule's rejections are readable and are not a bias**: 265 of 292 are
   lockstep counter moves and 241 are tool-call finishes — one whole background
   request landing inside a longer window. The cost is yield, it is bursty, and
   round three's p11 sub-bench paid 72 % of it. (§8.1)
8. **The brief's "23 in about 460 spoken replies is 5 percent"** is superseded by
   Part A and again here; the reconciled figures are in §7.1.
9. **The `reasoning_tokens` contradiction has a THIRD copy**, which Part A's
   correction 9 does not name: `tests/contract/test_model_gateway.py:1071-1073`
   carries both wrong halves in one sentence — *"`0` is 'it was asked to think
   and thought nothing'; `None` is 'it was not asked'"* — while the test's own
   second half drives an ordinary `turn()` and asserts the row reads `0`. **The
   test refutes its own docstring.** All three prose blocks are reconciled in
   this change; no assertion moved (`docstring-receipt-109b.txt`).
10. **The brief's "81 of 97 finish `aborted:first_clause`"** does not reproduce;
   93 all time and 53 of 78 since 09-24 do (§10).

---

## 12. HOW THE ORCHESTRATING SESSION RUNS IT

Read this section before the gate.

```bash
cd /home/ryan/Repos/Hexapod/bench/109/gx10-1
PY=/home/ryan/Repos/Hexapod/.venv/bin/python

# 0. re-take the receipts on a clean tree (sends nothing, ~10 s)
$PY receipts_109b.py ; echo $?                       # must be 0
$PY power_109.py     > /dev/null ; echo $?           # must be 0

# 1. the sequence, offline.  Refuses if prompts/AGENTS.md has moved under the
#    bench, or if the rebuilt T is not the sealed arm.
$PY style_bench_109.py --plan                        # must be 0

# 2. the engine's SERVE line, read NOW, never quoted from an earlier round
docker logs qwen38-flash 2>&1 | grep -n 'Application startup complete' | tail -1

# 3. the gate and one assembled body, no turn sent
$PY style_bench_109.py --dry-run --serve-line <ISO, no trailing Z>

# 4. the run, ~371 requests.  gx10-2 MUST be up: gate clause 4 needs the STT
#    and the TTS to ANSWER, and a bench run through an outage of the speech box
#    loads Tier A and halves the row yield.
$PY style_bench_109.py --serve-line <ISO> --max-attempts 8 \
    --out rows-109b.json | tee run-109b.log

# 5. the reading rule, applied
$PY analyse_109.py rows-109b.json | tee results-table-109b.txt
```

`analyse_109.py` is written **after** the rows exist and **only** to execute
sections 4 and 5 of this file; every threshold it uses is in this file already.

**Things that will stop the run, by design:**

| refusal | meaning |
|---|---|
| `prompts/AGENTS.md is <sha>, block-109.json was written against <sha>` | HEAD moved. Re-derive and re-seal; do not patch around it. |
| `it is no longer round three's arm D` | the control is no longer the tree round three measured; results 94's numbers stop being the baseline. Say so in the results before continuing. |
| `rebuilt tree T is <sha>, the sealed arm is <sha>` | the builder does not reproduce the pre-registered arm; nothing would be comparable. |
| `the live BRAIN_PROMPTS_ROOT is <x>` | arm A would not be the live body. |
| `--serve-line is required` | gate clause 2 has no bound. |
| `no child of <pid> holds hexapod.db open` | the brain is not running; do not guess a pid. |
| `GATE SHUT at <unit>` | stop, write what exists, report the clause. **A zero under a failed clause is an outage, not quiet.** |

**Nothing in this file has been run against the engine.** `--plan`,
`receipts_109b.py` and `power_109.py` are the only three things that were run
while it was written, and they contact no engine, no network, no gx10-2, no
`/proc` and no `docker`.

---

## 13. WHAT THIS PREPARATION DID NOT DO

No arm was run. No model request was sent. Nothing was committed and nothing was
staged. `prompts/` was not written — arm T's tree is built under `/dev/shm`, as
round three did. Nothing was restarted. No `sudo`, no `pkill`/`pgrep`, no
`docker`, no gx10-2. The store was opened read-only with `PRAGMA query_only=ON`.
The live brain's environ was read by **named keys only**, on the child that
holds the store, never the wrapper. **No reply text, transcript or paraphrase
appears in this file or in any artefact sealed with it** — offsets, counts,
marker labels, ids, class names and field names only. Everything under
`bench/109/gx10-1/` is text; the directory is 100 KB.

---

## 14. ADDENDUM, 2026-09-25T08:1xZ — the system moved while this was being sealed

Written after sections 0–13, **before any arm exists**, and added rather than
folded in, so the record shows what was true when and does not quietly become a
file that always knew.

**1. Task 106 Part D HAS LANDED.** At **08:12:43Z** the orchestrating session
merged `task106d` as `58a524d7`; `git merge-base --is-ancestor` now says both
`f5f52f35` ("a ledger row per describe, the FILTER_NON_EVENT split, and a
runtime pause that costs no restart") and `94f17fc4` **are** in HEAD. Section
8.1 was written at 08:0xZ, when they were on a branch alone, and its sentence
"which is NOT landed" was true then and is false now.

**What changes and what does not:**

- **Landed is not live.** The brain was reading `activating / start-pre`,
  `MainPID=0`, at 08:14:42Z — the orchestrator's second restart, publishing
  `58a524d7`. A change's liveness is read from the pid of the process that runs
  it, so **until the new child is up, the pause does not exist for this bench.**
- **The `_count`-delta keep rule stays, unconditionally.** It is not a stopgap
  for the missing pause; it is the per-row detector that says a background
  request finished inside this row's window, and section 8.1's reading of what
  it rejects (265 of 292 unclean rows moving all three counters in lockstep, 241
  of 292 on a `tool_calls` finish) is unaffected by anything 106 D does.
- **What the pause may now buy is YIELD, not validity.** If the runtime pause is
  live and usable at the bench window, the p11 and tool sub-benches may return
  more than round three's 28.4 % and 60.2 %. **That is an option for the
  orchestrating session to take or decline at the gate, and it is not a
  pre-registered part of this rule**: using it changes nothing in sections 4, 5
  or 7. If it is used, it is recorded per run as a deviation with the yield
  before and after, because a pause that suppresses SEV's describes changes the
  engine's load and therefore the population, exactly as the four-clause gate's
  own corrected history says.
- **The clean rate is published either way** (section 8.1), which is the whole
  of the standing instruction.

**2. The environ reading in section 6.1 is now stale, and one of its lines is
load-bearing.** It was read at 07:5xZ from child **3111332** of unit MainPID
3111327; that process is gone. **Before the first request, the six
`BRAIN_TURN_*` knobs must be re-read from the NEW child** (the one holding
`hexapod.db` on 3 fds, never the `uv run brain` wrapper), by name, one at a
time. If any of them is now SET:

> **arm A is no longer the live body and arm S is no longer an intervention.**
> The run stops and the prereg is re-sealed. It is not read around.

**3. `prompts/AGENTS.md` did NOT move.** Re-run after the merge, in the same
call as this sentence: HEAD is still `8b4f35d0bb575a0f…`, still round three's
arm D byte for byte, and the builder still reproduces the sealed arm T at
`10ff335273afb04e…`. **The seal holds.** Everything in sections 0–7 that
depends on the prompt tree is unaffected.

**4. The brain restarting means one more thing for section 12.** The bench's
`--dry-run` must be taken *after* the new child is serving, and gate clause 2's
`--serve-line` must come from the engine's own log read at that moment, never
quoted from this file or from round three.
