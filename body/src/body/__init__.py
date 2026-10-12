"""body: the thin Reachy CM4 app.

REWRITE-PLAN.md section 4.

0.8.10 (task 156, 2026-10-12) -- THE EMOTION ANIMATIONS GO BACK TO THEIR FULL
RANGES, AND A COMPOSED ACT GIVES UP THE FACING CHANNELS INSTEAD.

  Ryan, 2026-10-12 23:1xZ: "it's too flat, but the emotion animations were
  never an issue before the social gazes, when the robot was just tracking
  the face. The lurching was introduced by other conflicting logic. It seems
  like we didn't actually address the real bug."

  Ryan, 2026-10-12 23:2xZ: "Let's revert it back to the full ranges, the
  lurching was a recently introduced issue but the animations have been
  working prefectly previously. My comment was corrolating the animations to
  the lurching to help trace the bug, not suggesting that the emotion
  animations were the cause"

  SO 0.8.9 IS FULLY REVERTED, AND HE IS RIGHT ABOUT THE HISTORY. 0.8.9 set
  `AttentionVoice.EMOTION_SUPPRESSION` 0.5 -> 0.0 and bounded EVERY emotion's
  pulls on head.yaw and head.pitch to 3.00 deg of facing error, on a
  measurement of `curious` taking the head 55.04 deg off a tracked face. That
  measurement was the SOCIAL layer's composed act firing `curious` on an
  answer, not the reply animations, which had coexisted with face tracking
  for weeks with nothing said. The bound cured one caller by flattening
  eleven emotions, and what it broke is everything he had been happy with.
  Restored: `EMOTION_SUPPRESSION` 0.5, `BASE_WEIGHT` 1.5 spelled here again,
  the bound and `motion/gazefirst.py` gone entirely, every spec at the range
  it has always had (0.8.9 changed no spec NUMBER -- `emotion_specs.py`'s
  diff was comments; the flattening was all bound and suppression).

  Measured after the revert, at the real integrator at 47 Hz, head seeded ON
  the face, worst |head - face| over 6 s, 11 specs x 3 bearings: worst
  **55.04 deg** (`curious` at a 60/15 deg bearing), `happy` 31.60, `focused`
  30.95, `angry` 30.14, `thinking` 24.57, `confused` 3.04 -- 0.8.9's own
  BEFORE table reproduced row for row, which is how a revert proves it
  reverted. The realised peak |head.yaw v| for `curious` is back at 55.10
  deg/s, so `budget.py`'s floor two binds again at 1.574 and HEADROOM 1.75
  (cap 61.25 deg/s) still clears it by 11 percent. The cap is NOT touched.

  AND THE REVERT ALONE WOULD HAVE BEEN A REGRESSION, which is why the second
  half is in the same version. With `EMOTION_SUPPRESSION` back at 0.5 the
  tracker halves itself to 0.75 whenever any emotion is active, AND the 48.70
  deg `curious` yaw sway (amplitude 0.85 rad, weight 0.8) is back at full
  authority: two mechanisms taking the head off the person in one tick,
  strictly worse for the lurch than 0.8.9. 0.5 was right for years because no
  49 deg FACING sway ever arrived during an answer; the social layer broke
  that precondition, and the fix belongs where the precondition broke.

  So brief 156(b)'s body half: the `emotion` frame's OPTIONAL `facing`
  (4.12, `$defs/emotion` is `additionalProperties: true`), sent `false` by
  the brain on a composed act during an active conversation. This body
  answers by withholding that activation's PULLS on
  `channels.FACING_CHANNELS` (head.pitch, head.yaw) while keeping the
  antennas, the eyes, body_yaw, head.roll, the three translations and every
  mass/stiffness/damping modulation -- the act still reads as the act, and
  the head stays on the person. ABSENT, NULL OR `true` MEANS TODAY'S FULL
  BEHAVIOUR, the `anchor_samples` pattern, so neither half waits for the
  other: an old body ignores the field, and this body with no brain sending
  it is exactly the bare revert. The parse is an ALLOWLIST -- only the JSON
  `false` disables, `0` and `"no"` keep the full animation and are counted in
  `emotion.facing_bad` -- because `BRAIN_GAZE_POLICY`'s denylist reads `00`
  as ON, and here a typo must fail safe, which means failing toward the full
  ranges Ryan asked for.

0.8.8 (task 145, 2026-10-06) -- THE HEAD'S ANGULAR SPEED IS BOUNDED AT THE BODY.

  Ryan, 2026-10-06 01:3xZ: "why would the head movement and speed not be
  throttled?" It was. The throttle lived entirely in the ASKER -- the brain's
  `gaze_policy.slew()` is the system's only angular-velocity bound and it
  computes from the slew's own internal idea of where the head is, which a
  policy entry had been teleporting to the last face bearing. So the slew was
  not bypassed, it was lied to about its origin, and the teleport went on the
  wire undamped: 91.2 deg/s measured against a declared 35.0 (results 144).
  Nothing downstream caught it, because the body's `rate_limit` of 8.0 rad/s
  (458 deg/s) is never reached by a spring that peaks at `A*omega/e` on a head
  whose soft clamp is +-91.67 deg.

  `motion/budget.py` is the backstop: a cap of
  `max(SLEW_DEG_PER_S, ORIENT_SLEW_DEG_PER_S) * HEADROOM` (61.25 deg/s at
  HEADROOM 1.75), applied in `integrator.step` -- the one place in this
  package that assigns a channel's velocity, which is what makes "regardless
  of writer" a true statement. It is a DISTINCT bound beside `rate_limit`,
  which is untouched, and it does NOT replace the brain-side slew. Its
  refusals are counters on `status.motion_detail.head_speed` (contract 3.10,
  CHANGE-LOG 2026-10-06), magnitudes and reasons only -- a person's bearing
  is their position. Two finite one-shot gestures hold a counted lease,
  because both are faster than any legal headroom and capping them would
  delete them rather than slow them.

0.8.7 (task 134, 2026-10-02) -- THREE OF RYAN'S RULINGS, each measured first:

  * SILENT AND STILL AT REST. `BreathingVoice` moved from `REST_EXEMPT` to
    `RestingVoice.SUPPRESS_TARGETS`, so at full depth the robot contributes
    nothing to the bus. "I'd rather the robot be totally silent while sleeping
    and if there is any sleeping effect it should be removed"
    (RYAN-DECISIONS 34). Measured before the change: `sends_attempted` +27 in a
    90 s resting window, 0.300/s, which was this voice's `head.tz` crossing the
    1 mm send dedup. No sleep sound effect existed to remove.
  * THE TAP TONE DEFERRED, NOT DROPPED. "A double tap while speaking should play
    the tone after" (RYAN-DECISIONS 28). The toggle still happens at once; the
    cue waits for the speaker's own drain, two toggles in one reply collapse to
    one tone (the final state's), and a tap-and-untap says nothing. The counter
    `mute_cue_suppressed_speaking` is RENAMED `mute_cue_deferred` because its
    meaning changed.
  * WHAT REACHED THE ROOM. `speaker_report` gains `samples_out` and `played_s`,
    the only fields on that row that measure playback. Results 118 8.5a had
    answered "did the robot finish saying it" from `cleared_samples`, a DISCARD
    counter, and published 0.32 s for a reply that played in full.
"""

__version__ = "0.8.10"
