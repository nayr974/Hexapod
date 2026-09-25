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
