# Task 168: the gaze policy's held `who` does not follow a roster promotion, and the head freezes until the old key leaves (gx10-1)

Box: gx10-1 (its module, the named-Follow repair of 2026-10-09). Results:
`docs/results/168-the-gaze-policy-follows-the-promoted-key.md`. Found by
gx10-1 reading Ryan's 23:42Z report (2026-10-13) against the live tree;
ruled 2026-10-14 00:5xZ. Author: the planning session. The brain half ships
in gx10-1's next brain receipt beside the dead-port default and the stale
deployment prose; the body half (the phase surfaced) rides the next body
wheel, after the camera watcher's ordering precondition is honoured.

## The standing fault, in full

Ryan, 2026-10-13 23:42Z: after "Hey, you're back" the head went down and
right, did not track his detected face, and stayed frozen with only the
antennas moving, then resumed. Measured (gx10-1, the brain's rows): the
head motionless 23:40:12.420 to 23:40:39.869, 27.449 s.

The mechanism, read at source and matched to the rows:

```
23:39:31.959  person.enter        anon:4d3e23
23:39:33.345  social.gaze_policy  follow who=anon:4d3e23 from=explore
23:40:03.383  person.enter        id:Ryan        (the same man, now identified)
23:40:03.409  social.focus        who=id:Ryan    (focus follows in 26 ms)
23:40:39.808  person.leave        anon:4d3e23
23:40:39.810  social.gaze_policy  follow who=id:Ryan from=follow  (36.401 s later)
```

`brain/src/brain/body/gaze_policy.py:704` is `passes = policy.who is None
or who == policy.who`. The policy held `Follow(who='anon:4d3e23')` while
every face frame carried `frame_who() == 'id:Ryan'`, so every frame was
dropped for 36.4 s. The roster key was PROMOTED `anon:<pid>` to `id:<label>`
and the policy's held `who` was never re-keyed: the 2026-10-09 namespace
mismatch (`passed` 22 against `dropped` 8,429) and decision 60's demotion,
arriving in the promotion direction; the module's own docstring at :325-355
says the earlier fix "IS PARTIAL AND THE OTHER HALF IS NAMED". This is that
half. With frames stopped, the shell's attention voice decayed to weight 0
at 5 s (`attention.py:118-119`) and went silent entirely
(`voices.py:1379-1380` returns on `weight <= 0`), the head settling on its
0.04 rest spring; idle glances could not rescue it (`idle.py:238-250`,
`REFRESH_HOLDOFF_S` 60 s after the last interaction). The 35.0 s envelope
was never the end: the policy re-targeted 59 ms before the head moved. The
emotion is exonerated for the lurch (happy's only head pull is chin UP,
`emotion_specs.py:296`, began 1.43 s after the lurch, has no yaw pull); it
explains only the antennas (its antenna pulls carry no lifetime).

## Steps

1. **The policy's `who` follows the roster.** When the roster promotes or
   migrates a key (perception's `person.key_migrated` edge, or the
   `social.focus` re-target that already happens in 26 ms), a `Follow` or
   `Glance` holding the OLD key is re-keyed to the new one in the same tick,
   or `passes` compares the frame's key and the policy's key through the
   roster's current spelling for that entity. The shape is yours; the test
   is the SEQUENCE the rows show (enter anon, follow anon, enter id for the
   same track, frames carrying id), asserting frames PASS from the first
   id frame, red on the pre-fix policy; and the demotion direction
   (id to anon, decision 60's fix landed) is driven too, so the two halves
   are one rule.
2. **The counter pair reaches a row.** `gaze_relay.ReachWindow`
   (`gaze_relay.py:780-831`) carries `passed` / `policy_dropped` and
   publishes to `/health` only; a dropped-while-present window is the one
   thing that would have proven this in 70 minutes and it is unrecoverable.
   One row per CHANGE of the drop state (frames dropping with a present
   face, then not), carrying the counts and the policy's `who` and the
   frame's `who` (both roster keys, ours), never per tick; a census can then
   find the next one. Not a new instrument: an existing pair made durable
   at state changes, the camera watcher's change-of-reason rule.
3. **The attention phase is surfaced (body half, next wheel).**
   `GazeConsumer._waiting_phase()` exists at `body/src/body/motion/gaze.py:496-504`
   returning `"waiting" | "past" | None` and `snapshot()` at `:710` never
   calls it; `/status` `motion.gaze` has 12 keys and none names the phase.
   Wire the existing function into `snapshot()` with the release stamp
   beside it, a test asserting the key present in every phase (None as
   `null`, not an absent key: the conditional-key rule). Rides the next
   body wheel; the ordering precondition (the camera watcher armed and
   proven healing before the body-side 503 lands) is unchanged and this
   item does not touch the camera route.
4. **Record, not fix, the open questions**, each with its number: the
   9.636 s during which the head was held 25 to 55 deg UP and motionless
   before the lurch (`body.pose` edges; wire pitch is +UP, `headframe.py:103-106`,
   rest pitch −5.0 at `manager.py:147`); the lurch at 23:40:04.768, 2 ms
   after `turn_request`; the ~4.1 s between `person.enter id:Ryan` and the
   release during which frames evidently still passed; and whether the
   47 Hz loop ran through the freeze (no windowed instrument; `tick_hz` is
   cumulative). Propose nothing on them in this brief.
5. **167's after-instrument, corrected**: `facing_off` increments only on
   an explicit `facing: false` (`consumer.py:312-349`), so it reads a true,
   meaningless zero over 326 applied emotions today and becomes valid the
   moment the tap sends `facing` (brief 167). After 167's publish, the first
   greeting inside a conversation must move it; gx10-1 reads it at that
   step line; this brief does not.

## Acceptance

- The sequence test red pre-fix and green after, both directions.
- The state-change row written and found by a census over a driven
  sequence; the row keys declared in both `row_keys.py` modules.
- The phase key in `snapshot()` with its test; the wheel's deploy named
  separately with the precondition.
- Results 168 with the rows above, the open questions numbered, and the
  cost line of any window it takes (his turns and ERROR runs, by the
  filters).
- Report once at done.
