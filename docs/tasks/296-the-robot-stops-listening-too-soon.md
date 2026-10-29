# 296: the robot stops listening seconds after it finishes speaking

**Serves `docs/architecture/personality.md` section 3 (the social mind: timing; 3.2 openness and the ENGAGED pattern).** Boxes: **gx10-1** reads (step 1; the rows are on this box); **gx10-2** fixes (step 2); gx10-1 publishes. Results: `docs/results/296-the-robot-stops-listening-too-soon.md` (each box appends). Receipt by the classifier, mode as it falls, the reason line quoted in results. Author: the planning session, 2026-10-29 03:58Z, on Ryan's report (his own session, verbatim: "The robot still considers a conversation ended too soon for long responses. After putting music on, it stopped listening to me until I addressed it, even though I responded seconds after it finished speaking."). Confirmed by him, so no further confirmation step. Order: gx10-1 after 293 step 5 and the album read, before 283; gx10-2 after 295 step 1. Third person.

## Why

A reply of his seconds after the robot finished speaking was not taken as part of the conversation: the robot waited to be addressed. The architecture (section 3) says an exchange stays open while he is engaged; the engaged pattern and its window are the social decider's (`brain/social/decide.py`, the reasons as data). Whether the window closed on a clock that started at the robot's speech START rather than its END, closed on a short constant, or was closed by the music action itself (a tool turn ending the exchange) is the question, and the rows answer it.

## Step 1 (gx10-1): the rows of that exchange

Around his music ask after the 03:23:03Z restart: his turns (`source IN ('voice','web')`), the robot's spoken end (`turns.spoken_ms`, `body.speaker` `samples_out`, the Pi's `clauses_played`) and the decision rows between them (`social.*` with their reasons; the `addressed` shadow from 255; any `overheard` row for his unanswered reply). The gap between the robot's last audible frame and his next utterance, and the reason the decider gave for not taking it, named from the row. The window's current value read from the running child (knob by name, the constant it resolves to). The same read over his last day of turns: how many of his utterances within N seconds of the robot's speech end were taken as `overheard` or refused for not being addressed, with the query; N from the distribution of his reply gaps.

## Step 2 (gx10-2): the fix, from the reading

Whatever step 1 names: the engaged window anchored on the robot's speech END (the Pi's last played clause, not the request), its length a floor from his measured reply-gap distribution on his own turns (never a round number by analogy; stated with its census row), the music action not ending the exchange; a reply inside the window is his turn without an address. Tests reproduce the exchange from step 1's rows on the pre-fix code and see it refused, then taken.

## Step 3 (gx10-1): publish and read

The gated restart; the next day's count of his replies inside the window taken against refused, same query as step 1, and his word.

Constraints: `-m "not live"`; the robot's live session is never a bench; report once at DONE in the fixed shape.
