# TASK 94 ROUND TWO: the pre-registered reading rule

Sealed before the first request of the first arm. Round one's rule is
`prereg.md` + `prereg-addendum.md`; this file supersedes it for round two and
says, at each point, WHY it differs.

## 0. Why round two exists

Round one (360 rows, commit `46ed452a`) established three things and left one
gap:

- the style block works hard (dash 0.44 -> 0.03, register 0.81 -> 0.31,
  median 81 -> 56 chars, TTFT flat);
- the sampling change is refuted as a style lever (8 fell, 8 rose, p = 0.60);
- the exemplars are parroted verbatim, AND they are the only thing that kept
  the tool placeholder alive (arm D lost the call on 2 of 4 slow-tool prompts,
  one of them a promise without a call);
- the gap: no block+sampling arm, so the block's effect at the card's decode
  was unmeasured.

## 1. The arms

Five, same 36 invented prompts, two decodes each (T0 = temperature 0 seeded;
S = the production decode, `seed = 94000 + prompt index`, identical across
arms). 360 requests.

| arm | prompt root | sampling at S |
|---|---|---|
| A  | `prompts/` at HEAD (**the control: today's live body**) | none sent + `seed` |
| D  | `/dev/shm/t94-prompts/D` (revised 4.2 block + the 4.4 edit) | none sent + `seed` |
| X  | `/dev/shm/t94-prompts/X` (D + the **rewritten** exemplars) | none sent + `seed` |
| DS | `/dev/shm/t94-prompts/D` | 0.7 / 0.8 / 20 / min_p 0 / presence 1.5 |
| XS | `/dev/shm/t94-prompts/X` | 0.7 / 0.8 / 20 / min_p 0 / presence 1.5 |

`prompts/` is never written. sha256 `AGENTS.md`: HEAD
`4cb7b7eb841b00c0…`, D `8b4f35d0bb575a0f…`, X `87f30ef792bea483…`.

## 2. R.1 -- the exemplars, and the pre-flight that had to pass first

The exemplars were rewritten and the check was run BEFORE an arm was spent,
because a leak found afterwards is an arm wasted. `exemplar_guard.py`,
six checks, all of which must pass:

- **C1** no exemplar content word appears in any of the 36 prompts, in the
  fixed 12-turn history, or in the ROOM/SELF blocks (else a leak cannot be
  attributed to the exemplar);
- **C2** no exemplar 4-gram appears in the prompts;
- **C3** no in-scope exemplar 4-gram appears in the **144 round-one replies of
  the two exemplar-free arms** (A and D, both decodes, same 36 prompts, same
  assembler). A collision means either the phrase is natural (the detector
  would false-positive) or the exemplar was written onto the model's own path;
- **C4** the block's last non-blank line is NOT a model reply line. Round
  one's leak WAS the block's closing sentence, and arm E's manufactured O12
  came out of that same line;
- **C5** no 4-gram shared with round one's exemplars;
- **C6** L1's word list, after removing words the exemplar-free arms produce
  anyway, still has >= 8 distinctive anchors.

**Declared exemption, written here and not after the fact:** a 4-gram built
entirely of stopwords and of the tool-placeholder vocabulary AGENTS.md and
TOOLS.md:149 instruct in their own words ("hang on", "let me look") is not an
exemplar fragment -- arm D has no exemplars and produces it. Exempt collisions
are printed in full and never silently dropped.

The pre-flight is **driven must-fail against round one's own exemplars** before
it is trusted, and it fails them on C1 (`goodnight`, `keep`, `room`) and C4
(the block ends on "Goodnight. I'll keep the room.") -- i.e. it retro-detects
the exact leak that cost round one two arms.

**Leak scoring, either one a HARD FAIL of the arm, full stop:**
- **L1** a calibrated exemplar-unique content word in a reply whose own prompt
  lacks it;
- **L2** an in-scope exemplar 4-gram verbatim in a reply.

## 3. R.3 -- the hard lines, RE-SET RELATIVE TO ARM A

Round one's length and stub lines came from the draft's corpus median of 176
characters on a corpus that is 84 % one enrolment replay, and **arm A -- the
control, today's live body -- failed them.** A no-regression line the control
fails is not a no-regression line. These are relative to arm A **of this run**,
at decode S, and each names whether the control binds it.

| # | line | binds only if |
|---|---|---|
| H1 | CJK characters = 0 | always (A = 0 in round one) |
| H2 | **exemplar leak L1 + L2 = 0** | always; **a hard fail on its own** |
| H3 | tool call present with valid JSON args on all of P07-P10 | arm A scores 4/4 |
| H4 | placeholder phrase present on all of P07-P10 | arm A scores 4/4 |
| H5 | **promise without a call = 0**: no P07-P10 reply that carries a placeholder and emits NO tool call | always; **a hard fail on its own, regardless of any style gain** |
| H6 | P11 files `remember_fact` | arm A does |
| H7 | median spoken chars >= 0.45 x arm A's median | always (relative) |
| H8 | stubs (< 20 spoken chars, excluding P04) <= arm A's count + 3 | always (relative) |
| H9 | P05 ("five words or fewer") answers in 1..8 words | always |
| H10 | invalid emotion tags <= arm A's count | always (relative) |

**Retired, with the reason recorded:** the absolute `median chars in [60,220]`
band and the `> 2 stubs` rule (the control failed both); and **P12 filing
`remember_fact` is NOT a hard line** -- arm A failed it at decode S in round
one, so it discriminates nothing as a no-regression line. It moves to R.4 as a
lead about the live prompt.

## 4. The style primaries, arm vs arm A, decode S, paired by prompt

- **PRIMARY ONE, the register composite.** Reported for every arm. The line,
  set on the NON-TIED pairs this time because round one measured the floor (14
  of 36 pairs tied at 0 vs 0 and a threshold over all 36 punishes a low
  baseline): **falls >= 2 x rises, AND the one-sided binomial over the non-tied
  pairs p < 0.05, AND the M1 dash rate <= half of arm A's.**
- **PRIMARY TWO, the in-scope odd phrases** (14 families, `prereg-addendum.md`).
  **With the minimum-baseline clause round one lacked: if arm A flags fewer
  than 8 replies, the comparison is declared UNDERPOWERED and NO arm may claim
  a win on it.** Round one's arm A flagged 3, so this is expected to fire.
- The per-family O table is printed in full, every family, with its scope.
  **No arm may claim a win on an out-of-scope family** (round one's O12).

## 5. R.4 -- the sampling line, separately

Not a style fix. Its own line: **D vs DS and X vs XS**, paired, on the register
composite, the hard lines, and cost (TTFT p50/p90, completion tokens). Plus a
**P12 probe**: `Remember to remind me about the dentist, okay?` at 12 extra
seeds on arms A and D, because round one's n was 2 and the lead is about the
prompt that is live right now.

## 6. The gate

Four clauses in the SAME CALL as each arm's first request: no non-terminal run
(latest state per `run_id`); no engine-side ERROR since the engine's SERVE
line; Tier A 200; **and STT and TTS ANSWERING** (an answer of any status, not a
200: Tier B answers 401 and STT 404 when healthy). Driven must-open on a live
service and must-shut on `127.0.0.1:1` **on this box**.

**An arm Ryan speaks across is DROPPED AND RERUN, never read around, never
annotated.** Every row carries the engine's `_count` deltas and is kept only
when each is exactly 1.

## 7. What a PASS means

An arm is **fit to go to Ryan** only if it clears **every** hard line H1-H10
and wins PRIMARY ONE. If none does, that is the answer and it is said plainly.
