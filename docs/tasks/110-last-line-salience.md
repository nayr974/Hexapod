# Task 110: the robot's own last line is the least salient thing in its prompt (gx10-1 reads and benches; gx10-2 builds)

Written 2026-09-25 by the planning session from gx10-1's row read of Ryan's
16:40Z exchange (results 108/96 addenda, hash to follow). Ryan's report,
verbatim: "does the robot get it's previous lines in context? I've had it
happen a number of times where I reference a prior line it's spoken and it
doesn't seem to understand", with the exchange 16:40:17Z "You've been gone
eight hours. I noticed." / 16:40:24Z "Did you notice?" / 16:40:27Z
"Notice what?". After task 109's bench; ahead of everything else on the
reply's quality, because it is the fault he reports most.

## What is established (gx10-1, rows and source)

THE LINE WAS IN THE PROMPT. `turn_request` row 644660 (16:40:24.532Z) has
`history_row_ids = [7579, 7580, 7581, 7582]`, and 7582 is the 16:40:17Z
reply; 36 of 36 `reachy` exchanges today carry the previous same-session
assistant turn (29 before the 11:11:45Z lever, 7 after; the one exception
is the first turn after a restart, where the region starts empty and the
history lives in the bootstrap prefix). The deferred re-seal was not even
pending (sealed 16:40:20.320Z, 4.16 s before his utterance). So the fault
is not the plumbing and not the lever.

THE SHAPE IS THE FAULT. The request's `messages` were `[system 69,222
chars, user 820 chars]`: the transcript is concatenated into the SYSTEM
string, and the robot's own replies are never assistant-role messages;
roles are a text label (`history.py:1201`, robot label `"reachy"`). The
19,200-token prefix laid out: aligned base 16,000; history lines for
7579/7580 ~75 tokens; FILLER 1,525; lines for 7581/7582 ~45; FILLER 1,555;
then the user tail 289. Conversation content in the region ~120 tokens
against 3,080 of filler (96.1 percent padding). Each filler run opens with
`ALIGN_HEAD` (`align.py:118-119`), whose text says "Padding only ... It
carries no instruction and no content; ignore it", and nothing
re-establishes the transcript after it. Read top-down the model sees two
conversation lines, an explicit ignore-everything header, 1,521 filler
words, then his question; its own last line ends ~1,555 tokens before the
end of the system message and ~1,844 before the generation point.

## Part A: the measurement (gx10-1, on the style harness)

A.1. A bench set of reference-the-prior-line prompts in Ryan's shape: the
robot's reply R (from the archive's real replies, by id, never his text),
then a user line that refers back to R without restating it ("did you?",
"why that?", "say that again", "what do you mean by the second part"),
twenty or more, with the live layout as arm A, interleaved control, the
three-class scoring extended with a fourth class UNDERSTOOD / LOST (the
reply engages R's content, or asks what was meant, or answers something
else). Pre-registered before the run: the base rate on arm A, the n by the
power line, the reading rule per band.

A.2. The same set under each candidate layout as its own arm, the harness
building the prefix as the assembler would (the layout is the assembler's,
not a hand-made string), SEV paused for the window per task 106 D, the
engine's `_count` deltas per row.

## Part B: the candidates, smallest first, each behind a knob defaulting to today

B.1. (d) The `ALIGN_HEAD` text: "Padding only ... ignore it" rewritten so
it says the conversation continues after the padding and that the lines
above are the robot's own recent speech (a header whose last instruction
is "ignore" immediately before the user's question is the cheapest
suspect). Cost: zero tokens if the header's length is held; a re-align.

B.2. (b) A recap tail: the last exchange (the robot's last line and the
user's previous line, by their real lengths) repeated immediately before
the user's new line, inside the uncached tail. Cost: ~50 to 150 uncached
tokens a turn (~30 to 90 ms on the fit), no alignment change, content
duplicated in the prompt.

B.3. (a) Head-padding within the open block: filler placed at the START of
the current block so the history lines end flush against the user tail.
Cost: the open block's lines are no longer a stable prefix within the
block (the filler shrinks as content grows), so the current block is
re-prefilled each turn (up to one block, ~100 ms); sealed blocks
unchanged. Read `align.py` for whether the block's token count is known
before the filler is emitted (it must be) and what the seal does.

B.4. (c) Assistant-role messages: the transcript as real `assistant` and
`user` turns rather than a labelled string in the system message. The
largest change: it touches the seal, the fold, the prefix cache's
boundary logic and the chat template; state its cost before anyone builds
it, and bench it only if B.1 to B.3 leave the fault standing.

B.5. Whichever clears the bench lands at a gated restart under the
landing sequence (worktree, green, commit, apply, green, commit, restart,
the aligner's line quoted), the live arm read on Ryan's exchanges by the
same UNDERSTOOD / LOST rule and his ear.

## Note from 109 B (2026-09-25 18:58Z)

A rule placed in the aligned base, 16,000 tokens before the generation
point, bound on 79 of 80 arm-T rows that wrote a line, so the finding here
is not that nothing before the filler has force; it is that the robot's
own last LINE (content, not a rule) loses to the layout, and that a plain
prohibition did not bind where a structural rule did. And the aligner
absorbed a +440-char prompt change at zero cost (16,139 prefix tokens both
arms; TTFT unchanged), so B.1's header rewrite and B.2's recap tail are
free in tokens if they stay under the headroom.

## Hazards

Ryan's conversation: the archive's replies by id and length for the bench
set, never his text in a row or a results line. A prompt-shape change is a
re-align and re-warm; the aligner's `skipped` and slack quoted at every
landing (B.3 in particular changes what the aligner does). The bench on
Tier A at the four-clause gate with SEV paused.

## Record

`docs/results/110-last-line-salience.md`; `docs/rules/brain-core.md`'s
prompt-layout section gains the finding and the fix.
