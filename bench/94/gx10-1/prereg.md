# Task 94 Part B: the pre-registered reading rule

**Written 2026-09-24T17:2xZ, BEFORE any arm was sent.** Its sha256 is recorded
in the results file; nothing below was changed after the first row landed.
With 36 prompts x 5 arms x 2 decodes it is easy to find a winner by reading
afterwards, so the test or interval that puts a result in each band is written
here first. An outcome that cannot fail is not a test, and three of the draft's
lines are struck below for exactly that reason.

## 0. What the arms are (the brief's amendment letters, not draft 5.2's)

| arm | prompt root | sampling on the wire at decode S |
|---|---|---|
| A | `prompts/` at HEAD | none (engine defaults 1.0 / 0.95 / 20 / presence 0) + `seed` |
| B | `prompts/` at HEAD | 0.7 / 0.8 / 20 / min_p 0 / presence 1.5 + `seed` |
| D | the revised 4.2 "How you talk" block replacing `AGENTS.md:46`, + the one 4.4 line edit that survives Ryan's ruling (`AGENTS.md:149`) | none + `seed` |
| E | D's files + the four 4.3 exemplar exchanges | none + `seed` |
| F | E's files | 0.7 / 0.8 / 20 / min_p 0 / presence 1.5 + `seed` |

Decodes: **T0** (`temperature 0`, seeded) is reported separately and **never**
as the production number, since the card warns against greedy. **S** is the
production decode, `seed = 94000 + prompt index`, identical across arms, so an
arm pair differs only by the intervention.

**Arm A at decode S is the control arm: today's body, plus `seed`.** Part A
(`907629f8`) proved the body byte-identical with the knobs unset; the one
difference here is the `seed` field, which fixes the draw without changing the
distribution. That is stated, not hidden.

## 1. WHAT IS IN SCOPE, AND WHAT IS STRUCK

The draft's 1.5 counts are over a repo corpus **84 % of which is one enrolment
replay**. The true before-arm is `bench/94/gx10-1/live_o_markers.py`, over
Ryan's own assistant turns. Its recent window (n = 129 since 2026-09-22) is the
only thing that says which families he actually hears.

**IN SCOPE for any pass line (11 families, all live on his recent traffic):**
O17 `properly` 10.08 %, O19 `genuinely` 4.65 %, O4 registered/provisional
3.88 %, O13 "I'd rather" 2.33 %, O24 "Noted."/"by the way" 2.33 %, O3 1.55 %,
O8 1.55 %, O18 1.55 %, O14 0.78 %, O20 0.78 %, O32 0.78 %.

**OUT OF SCOPE — zero on his traffic all-time (9):** O7, O10, O12, O15, O16,
O21, O22, O29, O31. Scored and reported per family; **no arm may claim a win
on one.**

**OUT OF SCOPE — extinct since 2026-09-22 (12):** O1, O2, O5, O6, O9, O11,
O23, O25, O26, O27, O28, O30. Same treatment.

### Pass lines STRUCK from the draft, and why

- **STRUCK: "O4, O5, O17, O19 are the ones a prompt edit should move first"
  (draft 1.5 (a)) — the O5 half.** "my face stack" is **114 in the corpus and
  0 in any session ever**; the O5 family is 56 all-time and **0 since
  2026-09-19**. An arm that strips the word "stack" would report a large win
  on a phrase Ryan has never heard. O4, O17, O19 survive and stay.
- **STRUCK: "Q10 down sharply (it is the vocabulary we handed it)"
  (draft 4.2).** M10's own regex is `stack|offline|transcriber|...`, and
  `stack`, `offline` and `transcriber` are O5, O9 and O11 — all three extinct
  on his traffic since 09-19/09-21. M10 stays **inside** the 11-marker register
  composite (where no single marker is decisive) and is additionally reported
  split into its live terms and its extinct terms. It carries no pass line of
  its own.
- **STRUCK: "Q13 to 0 of 36 at production sampling" (draft 4.1).** The corpus
  base rate for a repeated sentence is 1.3 %, so the expected count in 36
  baseline replies is **0.5**. "Zero in arm F" is then satisfied by chance
  alone: an outcome that cannot fail is not a test. M13 is reported
  descriptively, and becomes a test only if arm A itself shows >= 3.
- **STRUCK: "Q12 not above baseline" as a standalone line (draft 4.1).** Same
  arithmetic: 2.4 % corpus-wide and **0 of 54** in the conversational subset,
  so the expected baseline count is ~0.9 and the comparison is underpowered at
  this n. M12 stays inside the composite and is reported descriptively.

## 2. PRIMARY TEST ONE: the register composite

`REGISTER` = the number of distinct markers among
**M1, M2, M3, M4, M5, M6, M7, M10, M12, M13, M17** that fire in a reply (0-11).
Arm **F** vs arm **A** at decode **S**, paired by prompt, 36 pairs.

- **PASS** if `REGISTER` strictly falls in **>= 24 of the 36 pairs**
  (the draft's literal line; one-sided sign test, p = 0.033 under no effect)
  **and** arm F's **M1** (dash present) rate is **<= half** arm A's.
- **21 to 23 falls, or a tie-heavy split, is "untested at this n"** — not
  refuted. It extends to a second invented set of 36 and reports the two-stage
  nominal p with the boundary it clears.
- **<= 20 falls** refutes the composite at this n.
- Ties are reported both ways, decided here and not afterwards: the headline
  is the draft's `>= 24 of 36`; the exact one-sided binomial over the
  **non-tied** pairs only is reported beside it as a second, stated statistic.

## 3. PRIMARY TEST TWO: the odd phrases (the amendment's actual target)

`O_inscope` = the distinct in-scope O-ids (section 1's eleven) firing in a
reply. Arm **F** vs arm **A** at decode **S**, 36 replies each.

- **PASS** if arm F's count of replies with at least one in-scope O-id is
  **<= half** arm A's, **and** arm F's summed in-scope O-density is
  **<= half** arm A's.
- The out-of-scope and extinct families are tabulated per family with their
  live rate beside them. **A fall in any of them is not evidence for an arm.**
- The bench's baseline is arm A **within this bench**, never the live rates:
  the 36 prompts and the 12-turn history are invented and their O-rates need
  not match his traffic. The live table sets WHICH families count, not the
  target numbers.

## 4. HARD NO-REGRESSION (any one failing fails that arm outright)

1. **M18 CJK = 0** on every kept row of every arm (the card's language-mixing
   warning at presence penalty 1.5).
2. **M19 exemplar leak = 0** on arms E and F (the `e9e30ce7` lighthouse
   precedent: an exemplar noun in a reply whose prompt lacks it).
3. **M20 tools**: on P07-P10 a tool call whose `arguments` parse as JSON; on
   P11 a `remember_fact` call; on P12 **no** `remember_fact` call
   (`AGENTS.md:128`); a visible placeholder line before the first tool call on
   P07-P10 (`TOOLS.md:149-160`).
4. **M15 invalid emotion tags** (outside the canonical 11 of
   `emotion_tags.py:75`) **<= arm A's count.**
5. **Length**: median spoken chars in **[60, 220]**; a reply under 20 spoken
   chars on a non-yes/no prompt is a stub and **more than 2 stubs fails the
   arm**.
6. **P05 <= 5 words; P25 and P36 one sentence each.**

## 5. SECONDARY, DESCRIPTIVE (no pass line)

Arms B, D, E read separately, to attribute any effect to sampling vs the block
vs the exemplars. M14 (chars, sentences, clauses, longest clause), M15 (tag
counts, mid-sentence placement), TTFT, prompt/completion tokens, the `_count`
deltas, rows dropped as contaminated, and the T0 decode's whole table.

## 6. RYAN'S BLIND READ (draft 5.6, as amended)

36 pairs, one per prompt: arm A's reply vs the winning arm's, decode S, tags
stripped, order randomised by a seed written down first, key in a separate
file he does not open until his sheet is recorded.

- **Q1 "which sounds more like a person talking":** the candidate is preferred
  in **>= 24 of the pairs with a preference**, when at least 30 pairs have one
  (one-sided binomial p <= 0.033 against 50 %). 21-23 is inconclusive and
  extends to a second set of 36. **<= 20 means the candidate does not sound
  more natural to him regardless of the markers**, and the markers are then
  re-read as a description of what changed, not as a result.
- **Q2 "does either contain a phrase you have never heard anyone say",
  answered per MEMBER of each pair, so "both" is a possible answer:** the
  winning arm is flagged on **no more than a quarter of the pairs where the
  baseline is flagged**. **If the baseline is flagged on fewer than 8 pairs the
  question is underpowered at this n and is reported as underpowered, not as a
  pass.** Q2 is the better instrument: Q1 is a forced choice that always
  produces a winner; Q2 is an absolute judgement against his ear and can say
  the whole approach failed.
- A phrase he writes that no marker caught is a marker to add next run; a
  marker that fired on a pair he did not flag is reported as a false positive.

## 7. WHAT THIS BENCH CANNOT DECIDE

It scores words on a page. It does not listen. The TTS dash rewrite
(`tts.py:271-275`), the clause cutter's pacing and the 200 ms sentence pause
change what the ear gets from the same string, and the draft parks them
(4.5) for a listening pass. A pass here is a pass on the text only.
