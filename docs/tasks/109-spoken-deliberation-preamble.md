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
