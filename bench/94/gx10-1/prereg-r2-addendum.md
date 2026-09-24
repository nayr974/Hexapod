# ROUND TWO ADDENDUM: two corrections, both forced by the sealed rule, both
# recorded here rather than quietly enjoyed

Written 2026-09-24 ~19:25Z, AFTER the rows existed. That is the wrong order
for a threshold and the right order for a defect report, so nothing below
moves a threshold to flatter an arm; each says what the sealed rule already
said and what the data showed about my own instrument.

## 1. L1's word list drops `desk`, because the CONTROL produced it

`prereg-r2.md` section 2, clause C6, sealed before the run: *"a word the
exemplar-free arms produce anyway ... cannot attribute a leak"*. L1 was
calibrated against the 144 exemplar-free replies of ROUND ONE, the only ones
that existed at sealing time. Round two's arm A -- exemplar-free, today's live
body -- said **`desk`** on P32 ("I'm Reachy, the owl-shaped robot on your
desk"). So did DS (no exemplars in it either, on P19) and XS (P31).

`desk` is not the exemplar's word at all: `prompts/appraiser.md:1,4` calls
Reachy *"a small owl-shaped desk robot"* who *"lives on Ryan's desk"*. It is in
the prefix of **every arm including the control**. C6 therefore removes it,
and the removal is required by the sealed clause, not chosen after seeing who
it helps.

**THE PRE-FLIGHT GAP IS MINE.** C1 compared the exemplars against the 36
prompts, the fixed 12-turn history and the ROOM/SELF blocks. **It did not
compare them against the candidate prompt tree itself**, which is exactly
where `desk` lives. Re-run with the tree included, C1 flags four words --
`days`, `desk`, `few`, `stopped` -- and **no 4-gram** (C2-extended is empty).
A future exemplar pre-flight must carry the prompt tree as a C1 source.

**This changes no conclusion about the leak.** The strong detector, L2 (the
in-scope 4-gram), reads **0 on all 360 rows of round two**, on every arm, at
both decodes.

## 2. H10 (invalid emotion tags <= arm A's count) does not discriminate, and
   the reason is a live bug, not an arm

H10 was sealed as a relative line. Arm A read **0** invalid tags this run and
**1** in round one -- the same ceiling is 0 or 1 depending on which run you
happen to have. The failing tag is the same one every time:
**`[EMOTION:sympathetic]` on P03** ("It's pouring out there again"), emitted by
round one's **arm A (today's live body)**, by round one's D and E, and by round
two's D, X, DS and XS. `AGENTS.md`'s own mapping table says
`sympathetic -> sad`, and the driver silently drops the invented value.

So the tag is a defect of the live prompt on a sympathy-shaped turn, present
with and without every intervention, and H10 penalises whichever arm the
run-to-run coin lands on. **It fails as sealed and it is reported as failing
as sealed**; it is also recorded here as mis-specified, for the same reason
round one's length and stub lines were: I set a line on a count too small to
be stable, this time relative instead of absolute, which was not enough.

## 3. What is NOT corrected

- **H5 (a promise without a call) stands exactly as sealed.** Arm A fails it.
  A control that fails a line in the *bad* direction does not retire the line
  -- it means an arm that passes has improved on the live body. Round one's
  retirement rule was for lines an arm fails merely by matching the control.
- **H3/H4 did not bind**, exactly as sealed: they were written to bind only if
  arm A scored 4/4, and arm A scored 2/4 and 3/4. The relative design did its
  job without any amendment.
- **PRIMARY ONE and PRIMARY TWO are applied as sealed**, including PRIMARY
  TWO's underpower clause, which fired (arm A flagged 5 < 8).
