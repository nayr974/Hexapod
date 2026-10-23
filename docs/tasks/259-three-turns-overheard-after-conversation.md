# 259: three of Ryan's turns went overheard right after a conversation

**Serves `docs/architecture/personality.md` section 3** (3.2 openness, 3.3
answering). Box: gx10-1 (the store). A READ, no code, no restart; rows 2.5, 3.2, 3.3 are moved by the
planning session, not this brief. Results: `docs/results/259-three-turns-overheard-after-conversation.md`.

Ryan, 2026-10-23 (his words): "three turns were incorrectly marked as
overheard this morning. The turns were directly after active conversation, is
the time since last conversation a data point fed to the data model?"

The planning session's reading of `brain/src/brain/social/addressing.py`
(tree f7344168): there is no model in this classification and no "time since
last conversation" input. An OPEN conversation closes only by `decay` (his gaze
figure `best_f` below `follow_f`), `departure` (perception's `present` false),
`mute`, or a confirmed `dismissal`; `silence` (20 s after the robot's speech
ends) closes only an OPENING. From CLOSED only the name opens; a turn without
it is `overheard`. So the three turns were preceded by a close, and the row
says which.

## Steps

1. His morning (America/Los_Angeles, 2026-10-23, 06:00 to 12:00 local, converted
   to UTC in the query and printed): list `social.addressing` transition rows
   (`$.from`, `$.to`, `$.reason`, `$.roster`, `ts`) in order, counts by
   `$.reason`. Census the event name first.
2. His `turns` rows in the same window with `source IN ('voice','overheard')`:
   per row `ts`, `source`, `length(text)` or the stored length, never the text.
   Place the three overheard turns against step 1's closes: which close came
   before them, how many seconds before, and what the robot last said ended at
   (`spoke_at` is monotonic; use the turn and `tts_trace` rows' `ts`).
3. If the close is `decay`: the `best_f` and `follow_f` on the social moment
   rows around the close (`$.gaze_decision.best_f`; key list with `type()`
   first). If `departure`: the `person.leave`/`in_view` rows around it with
   their query. If `silence` on an OPENING: say the robot had opened and he
   replied after 20 s.
4. One paragraph answering his question in plain words: what closed the
   conversation, with the row and the gap in seconds.

Constraints: the live session is his conversation, not a bench; nothing is
sent to it. Rows carry lengths, never his text. `brain.log` returns counts
only. `-m "not live"` on any test run. Report once at DONE in the fixed shape.

DONE 2026-10-23 15:52Z (gx10-1; b2d4f6a2, results 259). Two of the three turns followed a `departure` close taken 7 ms after a `person.leave` for his track, which re-keyed 13.5 s later: a detection gap, not a departure (9 leaves and 12 re-key enters for one track in fifteen minutes; `_tick_addressing` passes `present=bool(present)` with no hysteresis). The third followed a `silence` close. `decay` has fired once in 109 rows ever because `best_f` reads 0.0 on a dropped track (results 259's 3.2 and 3.3 parts). Brief corrections: `$.gaze_decision.best_f` does not exist (`best_f` is top-level on `social.gaze_policy`; `follow_f` is on no row; `in_view` and `room_now` are not event names). Fix moved to 260's amendment.
