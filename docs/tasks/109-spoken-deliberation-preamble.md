# Task 109: the spoken deliberation preamble (gx10-1)

Box: **gx10-1**. Written 2026-09-25 by the planning session from results 104
section 5 (40568782). Ryan's word: the shape "is not a new issue from the
style changes, the robot exhibited this behavior before several times
before today". After task 106 Part E's design; before Part D.

## Why

Twice in three hours the robot spoke a long stretch of deliberation aloud
before its reply: turn 7544 (03:20Z, 788 chars, 62 s) and turn 7574
(05:46Z, 1,399 chars, first cue tag at offset 1,014, 1 min 45 s, 25
chunks, every one spoken). Turn 7474 on 09-24 ran 1,463 chars for 2 min
28 s. 23 replies with a first-tag offset of 300 or more exist since
09-06, at 4/340 in the baseline and 1/11 on the current body: a standing
fault of the body, not of any prompt landed this week. Task 104's fix
targets a promise without a call and does not reach this: 7574 came
after it. The offset of the first cue tag is the instrument that sees it
(results 104 section 5), and it is structural: no text is read.

## Part A: what the preamble is (read, structural, no text in any row)

A.1. Over the 23 turns and a matched sample of ordinary replies: the
first-tag offset; chars before the tag against chars after it; whether
the preamble names a tool, a prompt file, "my tools" or the user
(marker counts, never quotes); whether the turn made a tool call and
whether the preamble preceded or followed it; the request's thinking
setting and the engine's reasoning-content field on those requests
(is the model's reasoning being returned as content, or is the model
writing deliberation as prose because the cue protocol lets prose stand
before the first tag); the sampling in force; the prompt tree hash. Per
turn, with the query. State which generator the 23 share, or that they
split, with counts.

A.2. What the speech path did with it: the first-clause release and the
chunker spoke all 25 chunks of 7574; read `decode_pacing`, `tts_trace`
and the clause rows for that turn and 7544, chars only, and say what
the pipeline COULD have known at the first clause (no tag yet; a clause
whose shape is deliberation) and at what character it could have
decided.

## Part B: the levers, each with what it costs a good reply

B.1. Read against results 74 and 94 before proposing: (a) the cue
protocol in `prompts/` made tag-first (the reply's first characters are
a cue tag, deliberation is not spoken content), benched on the style
harness with the three-class scoring and an interleaved control; (b) a
speech-side guard: text before the first cue tag is held, not spoken,
beyond a bound (from A.1's distribution of ordinary replies' first-tag
offsets, so a normal reply never trips it), and a turn that exceeds the
bound with no tag is cut with a short spoken fallback; state the bound
and how many of the 340 baseline replies it would have touched; (c) if
A.1 says the engine is returning reasoning as content, the request-side
fix that stops it, which is not a prompt change. The smallest lever that
A.1's generator supports, behind a knob defaulting to today.

B.2. The power line: 23 in about 460 spoken replies is 5 percent; a
zero on the live arm clears one-sided p < 0.05 at about 60 spoken
replies of his; the first-tag offset is the reading rule, pre-registered
here at the bound A.1 chooses.

## Part A answered (2026-09-25 07:44Z, results 109 at 6da78b8a); Part B ruled

THE GENERATOR: the model writing first-person deliberation as ordinary
content. Not a reasoning field: `thinking=False` on all 257 turn requests,
`reasoning_tokens` 0 on every turn call since 09-18 with a live positive
control (736 on a deep_think call), and a `ReasoningDelta` is discarded at
`turn/engine.py:3268-3271` before TTS. Lever (c) REFUTED. The markers that
discriminate at matched length are `I_SHOULD` (65 against 5.9 percent),
`RESPONSE_WORD` (40x) and `THE_USER` (28x); tool names do not, prompt-file
names and "my tools" fire on zero of the 23. 7544 is NOT in the 23 (no
labelled tag at all, the instrument cannot see it): two sub-shapes, the
tagged preamble and the tagless reply. A per-clause bound could NOT have
caught it: 7574's preamble arrived as 17 clauses, the first 65 chars, the
largest 170; a speech-side hold must be cumulative (258 of 311 s saved at
N 300, touching 1.07 percent of tagged replies) and is not implementable
until a tag is guaranteed, because 7.8 to 23 percent of replies carry no
labelled tag. Sampling: the voice turn sends NO sampler (null or {} on
all rows, temperature None) and decodes at the checkpoint's thinking-mode
defaults (temperature 1.0, top_p 0.95) with thinking off; task 94 A built
the module. Corrections to this brief: 12 of the 23 were never spoken;
the spoken rate is 11/1,157 (offset instrument) or 17/1,157 (with the
tagless signature); a true zero clears at ~200 to 314 all-time, ~60 only
inside the 69-reply window since 09-23T21:21 if that window is
pre-registered. THE RATE CLAIM: on the spoken denominator the recent
prompt trees carry the shape 5/69 against 12/1,088 before (6.6x, p
0.0023), robust to most cut points and not a length artefact; recorded as
EXPLORATORY (the cut chosen after the table; the denominators not yet
reconciled from outside: 2,342/79 on `first_audio` against 1,088/69),
not established. Ryan's statement (the shape predates the changes) stands
and does not license "the rate is unchanged"; both can be true.

RULED Part B: (a) the tag-first cue protocol is the lever, the
prerequisite for (b), benched on the style harness with the three-class
scoring, an interleaved control and the first-tag offset as the reading
rule; (d) the sampler SENT (temperature and top_p from task 94 A's module
at the non-thinking recommended values, read from the model card, not
guessed) benched beside (a) on the same harness as its own arm, since
both are request-or-prompt-side; (c) struck; (b) built on (a) only after a
tag is guaranteed, cumulative, bound from the ordinary-reply offset
distribution. Pre-registered reading rule for the live arm: the 69-reply
window since 09-23T21:21 as the base (5/69), a zero at ~60 of his spoken
replies clears one-sided p < 0.05, and the two denominators reconciled
(session reachy, spoken, one instrument) before the base is quoted. The
two docstrings disagreeing on `reasoning_tokens` 0 against None
(`gateway/ledger.py:47-53`, `gateway/gateway.py:186-188`) reconciled in
the same change.

## Part B sealed (2026-09-25 08:21Z, gx10-1)

HEAD's AGENTS.md IS round three's arm D byte for byte, so round three's
builder refuses to run today (four refusals driven) and is right. The
live prompt already says "Never think out loud" and 7574 spoke 1,014
chars of preamble under it, so arm T is STRUCTURAL (tag-first), not
another prohibition, pre-registered so a null is not read as "the prompt
cannot fix it". Primary: the tagless mechanism, 25.5 percent on the
pooled control, 0/36 clearing at p 0.000098; the offset fault line is
descriptive only (3 in 1,011 archived rows; n 1,009 to clear). A
regression gate fails the arm on any CONFAB with a fall in ANNOUNCED or
REFUSED whatever the p. Arm S (the sampler sent) beside it. Corrections
to gx10-1's own record: `speech_outcome` begins 09-07, not 09-23; there
is no `turn_marks` table in this store (the 2,342 was pooled across bench
sessions); the denominators reconcile on one definition (1,157 / 1,088 /
69), the union numerator is 7, and "81 of 97 aborted:first_clause" does
not reproduce (93 all-time; 53 of 78 since 09-24).

## The arm's quiet engine (2026-09-25 08:48Z, ruled)

Task 106 D's runtime pause exists and is driven, so 109 B's arm pauses SEV
for its window (no perception restart, no counter reset). RULED: use it,
as the per-run deviation the pre-registration allows, with the yield
read before and after and the `sev_paused` / `sev_resumed` rows' stamps
bracketing the arm in the results; the arm still records the engine's
`_count` deltas per row and its clean rate, since the pause quiets SEV and
not the gist, the warm, the appraiser or the inner voice.

## Part B's verdict (2026-09-25 18:58Z, gx10-1, results 109 at 19ac2554); RULED: arm T lands

The seal intact; the analysis written after the rows, every threshold
quoted by section. AS THE RULE STATES IT: arm T fails primary clause (i)
over all rows (5 of 84) and clears (i) on main (36/36), (ii), (iii), (iv)
and EVERY hard line H1 to H12; arm S (the sampler) fails (i), (ii), (iii)
and H4, H5, H11a, H11b; the live body A1 fails H5, H11a, H11b. T's five
failures are 4 EMPTY rows (no text at all, `finish_reason=tool_calls`, a
bare tool call, where `first_tag_offset` is None and None == 0 is False)
and 1 tagless; T has 0 tag-not-first rows in 84 against 11/3/2/6 on the
controls and 9 on S; the control has 12 EMPTY rows on the same shape.
Main tagless: T 0/36 against a pooled control 34/144 (23.6 percent, on
round three's 25.5 power basis); Fisher 0.0057 / 0.0025 / 0.0005 / 0.0011
per draw, 0.0002 pooled; the tool sub-bench 20/24 tagless on control
against 0/24 on T (p 6.3e-10). Null band 8.3 points; T's advantage 19.4
over the weakest draw; S's 8.3 does not exceed the band. Regression gate
not tripped; no negative control passed. SIX GAPS in the sealed rule
printed as gaps, the load-bearing one: section 4.2 says offset == 0 on
every kept row, `tagless()` carves the empty reply out and P2 does not,
and that carve-out is the whole of T's (i) failure. Gap 4: section 5.3's
"the control's CONFAB is 0 on all four draws" is FALSE here (A2 1 on
main, A1 1 on tool); no verdict changes; not to be quoted forward. The
secondary (LATE) unpowered: 2 of 371, T 0 of 36, not read as a fix.
Deviations: SEV paused for the run (yield 8.5 to 9.5/min; clean rate 97.9
against round three's 54.9, so the clean-rate comparison is not
like-for-like, no verdict depends on it); the receipts' stale window.
Measured unasked: the aligner absorbed T's +440 chars at zero cost (both
arms 16,139 prefix tokens, TTFT p50/p90 453/474 identical), so a prompt
change of this size is free (task 110 note); T's replies are longer
(median spoken 66 chars against 45 to 56; completion 41 tokens against 31).

RULED. (1) The verdict stands AS THE RULE STATES IT in results 109: T fails
(i) as written. (2) The gap is resolved PROSPECTIVELY, stated as a post-hoc
reading and never as the sealed rule: an EMPTY reply (no text,
finish_reason tool_calls) has nothing to be tag-first, so clause (i)
applies to rows that wrote text; on that reading T is 80 of 80 with one
tagless (the 1), and the reading goes into the live arm's pre-registered
rule before the landing, not into this run's verdict. (3) ARM T LANDS as
the live body: it clears every hard line where the live body fails three,
clears (ii) to (iv), is 36/36 on main, and is the structural remedy for
the fault Ryan heard aloud twice in three hours; under the landing sequence
(worktree, green, commit; apply, green, commit; gated restart with the
aligner's line quoted, `skipped` expected 0). (4) Arm S is STRUCK: its
advantage does not exceed the null band and it fails four hard lines. (5)
The live arm's measurement: the first-tag offset and the tagless rate on
Ryan's spoken replies against the pre-registered 69-reply base (5 of 69
with the union signature), a zero clearing at about 60 of his spoken
replies, and Ryan's ear; the reply-length cost (66 against 45 to 56 chars)
read on his turns beside it and put to him if it grows. (6) For task 110:
a rule in the aligned base at 16,000 tokens of distance DID bind on 79 of
80 T rows that wrote a line, so the morning's structural read is not
"nothing before the filler has force"; the structural rule held where the
plain prohibition did not, and 110 is built on that.

## ARM T LIVE (2026-09-25 19:16Z, gx10-1): brain restart 19:14:07Z, child 368128

Commit 145cf646 (68613ffc on origin). Gate open, quiet 3,297 s, git status
read in the same call, the gate exiting non-zero before systemctl. The
running prompt hashes to the sealed arm T (10ff335273afb04e), the file it
replaced to 8b4f35d0bb575a0f, both verified before it moved; the patch held
as the sealed block-109.json plus its builder, never loose in the live tree
before the baseline was green (6,289 / 22 / 1 before and after, identical).
Knobs off the child: DEFER_RESEAL 1, PREFIX_BLOCK 1600, SECOND_PASS 1,
THINKING 0, BRAIN_TURN_* unset. Aligner: skipped 0 on every line; bootstrap
13926 -> 16000, sealed at 14400, slack 567 against 678, so T's +440 chars
cost 111 tokens of existing padding and zero blocks, as the bench measured
and as predicted before the landing. The live arm's read runs from here.

## Hazards

Ryan's conversation: the reply text is read for offsets, marker counts
and lengths only; no reply text or transcript in any row, results line
or message. A prompt change is a re-align and re-warm at a gated restart
under the landing sequence (worktree, green, commit, apply, green,
commit, restart) with the aligner's line quoted. The bench runs on Tier
A at the four-clause gate with the engine's `_count` deltas per row.

## Record

`docs/results/109-spoken-deliberation-preamble.md`; `docs/rules/tools.md`
or `docs/rules/voice.md` gains the fault with its base rate and the fix.
