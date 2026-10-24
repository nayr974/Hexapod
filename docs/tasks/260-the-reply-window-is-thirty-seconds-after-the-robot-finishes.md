# 260: the reply window is 30 seconds after the robot FINISHES speaking, and gaze decay waits for it

**Serves `docs/architecture/personality.md` section 3** (3.2 openness, 3.3
answering); the planning session moves rows 3.2 and 3.3 and writes the prose.
Box: gx10-2 (social code, worktree). Results:
`docs/results/260-the-reply-window-is-thirty-seconds-after-the-robot-finishes.md`.
Receipt by the classifier, mode as it falls, the reason line quoted in results.
Publish is gx10-1's at its next gated restart.

Ryan, 2026-10-23 15:2xZ (RYAN-DECISIONS 103, his words): "I think this is too
agressive let's up this to 30 seconds after the robot has last finished
speaking (important that it's after the robot finishes speaking, not when it
starts speaking), and gaze dropping should only matter after this duration".
Context: brief 259 (three of his turns went overheard right after a
conversation; the state machine is `brain/src/brain/social/addressing.py`).

## What the planning session read (tree 929d42cc; verify each line)

- `addressing.REPLY_WINDOW_S = 20.0` (decision 94). `window_left` returns None
  unless the state is OPENING, so an OPEN conversation never closes by
  `silence`; it closes by `decay` (`step_tick`: `best_f < follow_f`), `departure`,
  `mute` or a confirmed `dismissal`, with no regard to when the robot last spoke.
- `spoke_at` has ONE production writer: `moment.py` `_note_spoke(decision)`
  called BEFORE `await perform(...)`, so the base is the START of the robot's
  speech (its own comment says so and argues for it). The reply path (the robot
  answering his turn) appears to stamp nothing; `gates.py:2986` says the voice
  path set it. Census every writer by AST before changing one.
- `_open` sets `spoke_at=None`; a restored row drops `spoke_at` (`from_row`).

## Steps

1. `REPLY_WINDOW_S` 30.0, the constant's comment quoting 103 above 94.
2. THE BASE IS THE END OF SPEECH. Re-stamp `spoke_at` when the robot's speech
   finishes, on both paths: the robot-initiated act (where `perform` returns
   or the speech outcome records played audio; brief 228 step 4 named
   `speech_outcome` as the mark) and the reply to his turn (the turn engine's
   TTS completion). The start-of-speech stamp may stay as a provisional base
   so a turn arriving mid-sentence is not judged against nothing, but the end
   re-stamps it. Name the end-of-speech site you chose and why, and what a
   `perform` that declines to speak does to the stamp (it should not move it).
3. GAZE DECAY WAITS FOR THE WINDOW. In `step_tick`, `decay` closes only when
   `spoke_at` is not None and `now - spoke_at >= REPLY_WINDOW_S`. With
   `spoke_at` None in OPEN (he spoke, the robot has not finished answering),
   decay closes nothing. `departure`, `mute` and `dismissal` are unchanged.
   Say in results whether `silence` should also close an OPEN conversation
   30 s after speech end with no reply; do not add it, Ryan rules that (104).
4. Tests that FAIL ON THE PRE-FIX CODE: (a) OPEN, robot finished 10 s ago,
   `best_f < follow_f`: no close today's code closes; (b) same at 31 s: `decay`;
   (c) OPENING, robot started at t, finished at t+10, his turn at t+35: a
   `reply` (25 s after the end) where today's base makes it overheard; (d)
   OPEN with `spoke_at` None and low gaze: no close. Fixtures use the gate's
   clock, never `time.time()`. Every stub of the store carries the production
   `append` signature.
5. `tools/restart_ordered.py` and `/health.social.addressing` need nothing new
   unless `spoke_at`'s meaning on the health surface is documented as "start";
   if it is, fix the word.
6. Results: the AST census of `spoke_at` writers before and after, the chosen
   end-of-speech sites, the four tests' pre-fix failures quoted, the receipt
   reason line.

Constraints: worktree with `UV_PROJECT_ENVIRONMENT` and `UV_NO_SYNC=1`; no
turn to the robot's live session; rows carry lengths, never text; receipt
hold announced one line; report once at DONE in the fixed shape.

## AMENDMENT 2026-10-23 15:52Z (the planning session, on results 259): DEPARTURE IS A DETECTION GAP UNTIL IT PERSISTS

Two of Ryan's three overheard turns followed a `departure` close taken 7 ms after a `person.leave` for a track that re-keyed 13.5 s later; he never left (results 259's 3.2 part: 9 leaves and 12 re-key enters for one track in fifteen minutes; at 08:15:51 Pacific he said the name, reopened, and was dropped again 4.3 s later). `_tick_addressing` passes `present=bool(present)` (`moment.py:1629`, `moment.py:3117`, tree b2d4f6a2) with no hysteresis, so one empty-roster tick closes a live conversation. As written this brief lands green and he still sees it.

Step 3 is therefore extended: `departure` closes only when `present` has been false CONTINUOUSLY for at least `REPLY_WINDOW_S` (a first absent tick starts the clock, a present tick clears it), and, like decay, never inside the window after speech end. The state carries the absence start (`absent_since`, on the row and in `from_row`). `mute` and `dismissal` stay immediate. Test (e): OPEN, present false for one tick then true: no close; present false for 31 s: `departure`. Read results 259's 3.3 part for decay: `best_f` reads 0.0 on a dropped track, so decay is starved by the same gaps; a dropped track's 0.0 is an ABSENCE and not a low reading, and `step_tick`'s `best_f is None closes nothing` rule should see it as None (name the site that turns 0.0-on-no-track into None, or record why not). Correction to this brief's own figures: `best_f` is a top-level key on `social.gaze_policy` rows, `follow_f` is `rows.FOCUS_FOLLOW_F` (0.6) on no row.

## AMENDMENT 2 2026-10-23 20:07Z (the planning session, on Ryan's 20:04Z transcript, brief 261): A NAME INSIDE A DISMISSAL IS NOT AN OPENER

Ryan said "Not now, Reachy." and the robot answered. In `step_voice` clause 2 (the name) runs before clause 3 (the confirmed dismissal), so an utterance carrying both OPENS by name and the dismissal is never reached; his natural phrasing is exactly this case. Step 7: when `dismissal_candidate_in(text)` is not None AND `dismissal_confirmed`, the dismissal wins over the name; a candidate the engine did not confirm falls through to the name clause as today. The dismissal row keeps the token it saw. Test (f), failing on the pre-fix code: OPEN or CLOSED, text with a name and a confirmed candidate -> `_close` by `dismissal`, never `_open` by `name`. Note in results whether a confirmed dismissal should still be ANSWERED (`_close(admit=True)` is 228's design: 'Okay' is the robot's reply to being told to be quiet); Ryan rules that (105), do not change it here.

DONE 2026-10-23 20:48Z (gx10-2; on origin a937bb79, docs d85ca1ef; gates260 LIGHT, tree 7b742897, 2 gates at 0, 10,134 passed, 14 skipped, 17 deselected, 1 xfailed). Window 30 s from the END of speech (one hook, `VoiceSession._note_speaking(False, DRAINED)`, both paths converge there; a `perform` that declines moves no stamp, results 260's 2.4 part), decay and departure wait for the window, departure needs 30 s of continuous absence (`absent_since`), a confirmed dismissal wins over the name. Amendment 2 was a latent fault fixed before it fired, not the cause of the 20:04Z exchange (6.0 part; 261). 104 and 105 left to Ryan. Publish gx10-1's.

## AMENDMENT 2026-10-24 02:28Z (the planning session): THE DEPARTURE ROW CARRIES ITS ABSENCE

Results 266 (gx10-1): `absent_for_s` is on 0 of 313 `social.addressing` transition rows; it lives on `/health` only, and `absent_since` on a state row that keeps no history, so a departure close cannot be read back for how long the person was gone. gx10-2, after 252 and 250: the departure close row carries `absent_for_s` (the value the decision read, taken from the same quantity /health publishes, never recomputed), the key added to `brain/row_keys.py` if that file lists transition fields; a test builds the departure through the production path and asserts the field on the row, failing on the pre-fix code first; results 260's section 8. `mind.inner_life`'s `resolved_at` is written as a float on one live row and a string on forty (results 262, gx10-1's live read): the writer takes the string form the others use, a test pins the type, the one live row is listed, not repaired (memory reset after development). Receipt by the classifier, mode as it falls; publish gx10-1's.

## AMENDMENT 2026-10-24 02:44Z (the planning session): THE WINDOW'S BASE IS THE ROOM'S SILENCE

Results 267 (gx10-1): 260's hook reads the GATEWAY's drain, not the room's. On the sentence before Ryan's complaint the three instants were turn stamp 20:05:39.162Z, gateway drain 20:05:44.999Z (260's base) and room drained 20:05:46.928Z; the first overheard turn at 20:06:15.753Z missed the window by 0.754 s from the gateway's drain and would have been INSIDE it from the room's. Ryan's words (decision 103): "30 seconds after the robot has last finished speaking"; the robot finishes speaking when the room goes quiet. gx10-2, after 252, 250 and the departure amendment: the window's base becomes the room's drained instant where the store already carries it (the `turn_marks` row's own `ts`, written in `_finish_turn`; results 267 names the writer), the gateway's drain the fallback when the room's is absent, which base was used written on the decision's row; a test with the two instants apart by 2 s drives a reply at 29 s from the room's end and asserts OPEN, failing on the pre-fix code first. Results 260's section 9; row 3.2 moves with the landing.

## AMENDMENT 2026-10-24 05:09Z: WHERE THE BASE IS WRITTEN (ruled on gx10-2's objection, gx10-1 concurring)

"Which base was used written on the decision's row" is withdrawn: `step_speech_ended` writes no transition row, so the base would reach a row only for the minority of speech ends a transition follows (320 `social.addressing` rows against 12,598 `turn_marks`, gx10-1's counts) and could report the base in force at the close rather than the one measured from. Ruled (a): the base used (room drain or gateway fallback) is ONE key on the `turn_marks` row written at the DRAINED edge inside `_finish_turn` (results 267), the instant the fact is true; the key's name is a constant the addressing layer owns and the gateway imports; the close row carries nothing about the base. The memory-reset premise in the 02:28Z amendment is Ryan's word: said 2026-09-23 (the stray-rows ruling), recorded as decision 14 and answered 2026-10-01 ("I'll reset it manually now that there's a console feature for this."); an intent, not an event, so the no-repair call rests on cost (results 260's 8.4 part).

## AMENDMENT 2026-10-24 07:37Z: THE CARRIER WAS WRONG; THE BASE IS RE-STAMPED WHEN THE SPEAKER REPORT LANDS (ruled on gx10-2's stop, results 260's 9 part)

The 02:44Z amendment named the `turn_marks` row's `ts` as the room's drained instant; results 267's 1.5 part labels that row the GATEWAY's drain, so the amendment as written was a no-op, and ruling (a) could not be filled where it sat because `_finish_turn` runs before the room has drained. Ruled: the window's base is RE-STAMPED when the Pi's speaker report for the turn's `run_id` lands: `spoke_at` becomes the `body.speaker` row's own `ts` (the brain's clock at receipt, `Store.append`'s stamp, 1.5 to 2.0 s after the gateway's drain by `marks.py`'s own comment; never the Pi's `frame_ts`), the gateway's drain standing as the provisional base in between and as the fallback when no report arrives inside a bound gx10-2 sets from the measured lag and states in results. The base kind rides the `body.speaker` row (the row written at the instant the fact is true); a turn with no speaker row is on the gateway base by that absence, which results say. The test: gateway drain at t, speaker report at t + 1.9, his reply at t + 30.5 asserts OPEN, red on the pre-fix code; a second arm with no report asserts the fallback at t. On 267's numbers the change moves 1 turn in 19; the brief says so.
