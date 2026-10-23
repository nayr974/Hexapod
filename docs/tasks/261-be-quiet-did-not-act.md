# 261: "Be quiet" did not act: what the dismissal rows say about the 20:04Z exchange

**Serves `docs/architecture/personality.md` section 3** (3.3 answering, the
dismissal and `withdrawn`); the planning session moves the rows. Box: gx10-1
(the store). A READ, no code, no restart. Results:
`docs/results/261-be-quiet-did-not-act.md`.

Ryan, 2026-10-23 20:0xZ: "is the 'be quiet' logic deployed? I'm not seeing it
act". His transcript (console clock, UTC): speaker_1 20:04:32 "Not now, Reachy."
-> robot 20:04:33 answered; speaker_1 20:04:40 "Be quiet." -> robot 20:04:42
"Okay."; speaker_1 20:04:46 "Thank you." -> robot 20:04:47 "Sure." (His words
are quoted here by him; rows carry lengths only.)

What the planning session read (tree 0acfe871): 253's dismissal is LIVE at
7c39eba1 with the 255 step 3 floor (0.55). In `addressing.step_voice` the NAME
clause runs BEFORE the dismissal clause, so "Not now, Reachy" OPENS by name
instead of closing (brief 260's amendment 2 fixes the order). "Be quiet" is a
candidate (`TOLD_SILENT_PHRASES`); the engine is asked (`gates._dismissal_confirmed`)
and only a confirmed answer at the floor closes; a confirmed close still ANSWERS
that turn (`_close(admit=True)`, by design) and withdraws the robot's own bids
for 30 min; it does not refuse later voice. After a close, "Thank you" without
the name should be `overheard` unless the roster could not tell (fail-open,
`cannot_tell:<word>`) or the state was not closed.

## Steps

1. `social.dismissal` rows 20:04:00Z to 20:05:00Z (census the event name
   first): `$.phrase_index`, `$.chosen`, `$.p`, `$.ms`, `$.fallback`,
   `$.consumed`/withdrew, with the query. Was the engine asked, what did it
   answer, did it clear 0.55?
2. `social.addressing` transitions and the three turns' gate rows in the same
   window: `from`, `to`, `reason`, `token`, `roster`; for each of the three
   turns the `why` the gate wrote (`open`, `name`, `cannot_tell:*`,
   `overheard`). Lengths only.
3. Whether `Moment.withdraw` ran (the withdrawal row or `/health.social`'s
   withdrawn state at 20:04:4xZ), and the robot's bids after 20:04:42Z.
4. The dismissal floor and knob as the RUNNING child reads them (`/health`),
   not the brief.
5. One paragraph in plain words: did "Be quiet" close the conversation, and
   why did "Thank you" get an answer.

Constraints: the live session is his conversation, not a bench; nothing is
sent to it; rows carry lengths, never text; `brain.log` counts only;
`-m "not live"` on any test. Report once at DONE in the fixed shape.

DONE 2026-10-23 20:35Z (gx10-1; results 261 on origin 30af0675, docs-only, live tree fast-forwarded). `social.dismissal` has 2 rows all-time, both in this window: the engine was asked on both candidates and answered (`Not now, Reachy` p 0.467 in 194 ms; `Be quiet` p 0.512 in 97 ms; `fallback` null), neither a `dismissal` verdict at the floor. The operative refusal is not the floor: `DISMISSAL_WITHDRAWING` is `{dismissal}` only, so an `unclear` answer can never act at any floor (results 261's 2 part). `Moment.withdraw` did not run (six instruments, two positive controls); the robot answered four more prompted turns to 20:05:39Z, then the addressing closed by `departure` at 20:05:55Z, the detection gap of 259, which is the silence he eventually got. 260's amendment 2 (name before dismissal) is a latent fault, not this symptom's cause: `dismissal_confirmed` was False on both. Ryan's question is decision 106.
