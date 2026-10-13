# Task 152: the re-arm, rehearsed offline before Ryan's window (gx10-2 builds; gx10-1 reads it at the re-arm)

**Box:** gx10-2. **Written:** 2026-10-09 by the planning session. **Results:**
`docs/results/152-rearm-rehearsal.md`.

## Why

Both head knobs are 0 since 2026-10-09T16:13:15Z (RYAN-DECISIONS 49): plain face
tracking, which Ryan confirmed. Under them now sit, untested together on the robot:
body 0.8.9 (gaze the base pull, emotions bounded to 3 deg), the `frame_who` roster-key
fix (3cf370a4), 146 items 1 and 2 (a conversation holds the head; the idle releases it
at 814 s), 149 (the gaze document heartbeats; the condition reader; passed/dropped on
/health), 141 commit 2, 142 Parts 2 and 3, and the `/health.social` block. The last
re-arm (2026-10-08 08:04Z) was read on counters that had no surface and ended in a
mitigation. Ryan's window is for CONFIRMING, not experimenting: every path the flip
enables is driven offline first, in sequence, through the production constructors.

## Build

1. **One sequence test, the production path end to end**, with `BRAIN_SOCIAL_MOMENT=1`
   and `BRAIN_GAZE_POLICY=1` set the way `app.py` reads them (the allowlist and the
   denylist parsers, `app.py:1331-1337`, read as they are): a `MomentTask` built by
   the app's own constructor path, a `GazeRelay` with a real snapshot shape (the
   key list read from `GazeRelay.snapshot()`'s source in the hour the test is
   written, asserted as a LIST and never as a count; no key containing "yaw" at
   any level, which is what 149 established; AMENDED 2026-10-13 on gx10-2's read,
   the count having rotted 19 -> 18 -> 20), perception frames built by the WRITER
   (`perception/gaze.py`'s frame, `label` and `track_id` on the frame), a roster with
   `id:Ryan` present and identified. Drive: boot (policy Explore, as the knob makes it)
   -> his first turn -> the policy becomes `Follow(id:Ryan)` AND `passed` climbs while
   `dropped` stays 0 (the frame_who fix proving itself through the real policy) ->
   a `curious` act fires and the commanded head goal stays within 3 deg of the face
   (body 0.8.9's bound, exercised through the real emotion spec) -> a glance aside and
   back -> 814 s of idle -> Explore at the restless drive's period (Part 3) -> a look
   from him raises focus (Part 2) -> Follow again. Assert the counts at each stage
   from `/health.social` (enabled and the task's counters) and
   `/health.social.moment` (views_held, curiosities_noted, discharges, restless,
   period_s, dwelling, dwell_subject), BY THOSE KEY PATHS (the previous arming
   instruction named a block, `social_moment`, that never existed), never from
   doubles' attributes. The relay snapshot's shape is asserted through gx10-1's
   two-sided key-set pin once it lands, or until then only that this brief's own
   code reads no yaw key; its key list is not re-typed on gx10-2's side (a
   consumer re-deriving a producer's contract, dropped once already today).
   Red on the pre-fix tree for each of the three fixes it exercises (frame_who, the
   emotion bound, the heartbeat) by reverse-applying each alone.
2. **The simulated hour** (`bench/136/simulate_hour.py`) re-run with Part 3's
   instrument live, against results 136's bands; any moved band named with the
   change that moved it. 40 paired hours, interleaved.
3. **The arming step line, written as a script gx10-1 runs** at the re-arm:
   `tools/rearm_read.py` (stdlib), reading in ONE call `/health.social` (enabled,
   plainer, scored, looks_raised, thoughts_raised, hold_offers, views_held,
   period_s), the relay's snapshot (`condition`, `passed`, `dropped`, `verdict`),
   `state.mute`, the pose stream's last 60 s peak deg/s and big-and-fast count, and
   the newest `social.gaze_policy` row's `who` against the roster. It prints every
   key with its type (the whitelist rule), exits 0 only when `passed` is climbing
   with `dropped` 0 AND the peak is under the explore slew, and names which clause
   failed otherwise. Tests drive both exits with writer-built fixtures.
4. `BRAIN_GAZE_POLICY=1` installs an Explore boot policy and waits for the social
   layer to name a person; with the `frame_who` fix a named Follow now matches the
   frames, which is exactly the claim item 1 exists to ESTABLISH, not assume (the
   15:37:50Z flip to 1 worsened the head for 36 minutes before the fix). The DoA
   sign (146 item 5) stays Ryan's physical step and gates ONLY
   `BRAIN_GAZE_POLICY`'s orient reflex; the brief states that the two knobs may be
   re-armed in Ryan's window with orient still off if the sign is unmeasured, and
   says how (the knob set that gives Follow-by-name and the hold without orient).

## Done

Results 152: the sequence test's stages with their counts; the three reverse-apply
reds; the simulated hour's bands; `tools/rearm_read.py` driven both ways; the exact
knob set for the window with and without the DoA sign. Four gates, announced to
gx10-1. One report. Then the re-arm itself is gx10-1's, in Ryan's window, running
the script as its step line.
