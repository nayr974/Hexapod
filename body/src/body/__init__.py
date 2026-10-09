"""body: the thin Reachy CM4 app.

REWRITE-PLAN.md section 4.

0.8.9 (task gazeweights, 2026-10-09) -- GAZE IS THE BASE PULL; AN EMOTION IS
AN OFFSET ON TOP OF IT.

  Ryan, 2026-10-09 15:3xZ: "I'm still seeing strange jerky motion and the
  robot is not tracking my face or looking at anything. In the original pi
  app, there as a vector based motion system with weight. Movements were only
  addative force to th motions and they all blended. Did we not port that
  over?"

  YES, IT WAS PORTED, AND IT IS `motion/bus.py`: `pull` / `impulse` /
  `gravity` / `modulate`, weight-averaged per channel, integrated by one
  spring-mass-damper per DOF. Nothing was missing. The WEIGHTS were wrong, and
  they were wrong on purpose, in writing -- `emotion_specs.py` carried "weight
  2.0 to dominate gaze tracking" and `AttentionVoice` carried
  `EMOTION_SUPPRESSION = 0.5`, so the one voice whose job is to look at the
  person was the one voice that stood down the moment any emotion arrived.

  Measured at the real integrator at 47 Hz, head already on the face, worst
  |head - face| over 6 s: ELEVEN of twelve rows over 3 deg, worst `curious` at
  **55.04 deg**, `happy` 31.60, `focused` 30.95. `confused`, which carries no
  motion rules at all, read 3.04 deg against gaze-alone's 1.56 -- the
  suppression's cost with every other variable removed. AFTER: worst **3.78
  deg**, and the excess over 3.00 is gaze's own rest-spring undershoot.

  `motion/gazefirst.py` is the one arithmetic: a single scale factor per
  facing channel, applied over EVERY facing pull one spec evaluation produced,
  so two pulls on a channel and two concurrent emotions cannot sum past the
  bound. The tolerance is not taste -- it is 0.05 (gaze's own `TARGET_GAIN`
  stability margin) times the design's +-60 deg reach = 3.00 deg, the pointing
  error the tracker already spends. Only head.yaw and head.pitch are bounded;
  roll (which gaze discards), the three translations, body_yaw and every
  mass/stiffness/damping modulation are untouched, which is why a sad robot
  still tracks sluggishly and an excited one snappily. An emotion keeps
  45-65 % of its designed facing pose when nothing is being tracked and is
  bounded to 3 deg while a face is.

  And the fastest continuous head.yaw path, re-derived over 26 always-alive
  voices rather than one candidate, falls 55.10 -> 17.80 deg/s, so
  `budget.py`'s floor two no longer binds and floor one does. HEADROOM stays
  1.75 deliberately; retuning the one bound no writer can reach is its own
  decision.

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

__version__ = "0.8.9"
