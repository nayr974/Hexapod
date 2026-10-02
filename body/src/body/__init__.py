"""body: the thin Reachy CM4 app.

REWRITE-PLAN.md section 4.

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

__version__ = "0.8.7"
