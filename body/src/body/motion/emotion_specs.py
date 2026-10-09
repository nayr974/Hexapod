"""Emotion behavior specs — THIS is the file to edit.

Each entry in `EMOTION_SPECS` declaratively describes what a given
emotion does to the integrator's bus. `EmotionVoice` evaluates these
rules every tick, scaling each by α (intensity / MAX_INTENSITY ∈ [0, 1]).

To tweak an existing emotion: change a number.
To add a new emotion:
    1. Add an entry below.
    2. Add the name to `core_tools.py`'s `emotion` tool enum.
       (And to `dispatch_tool_call`'s known list, if you care about
       validation — `EmotionVoice` silently skips unknown emotion names.)

Reference for the rule types (see `emotion.py` for full docstrings):

  Modulation(ch, mass=, stiffness=, damping=)
      Multiplier offsets on a channel's dynamics. mass=1.0 doubles
      effective mass at full intensity. stiffness=-0.3 makes the
      channel ~30 % softer. damping=0.5 makes it ~50 % more damped.

  GlobalModulation(mass=, stiffness=, damping=)
      Same as Modulation, applied to every channel.

  StaticPull(ch, target, weight)
      Constant `bus.pull(ch, target, weight * α)`. Channel reaches
      a weighted average of `target` and other voices' targets.

  OscillatingPull(ch, amplitude, freq_hz, weight,
                  phase=0.0, shape="sin",
                  noise_freq_hz=0.0, noise_amp=0.0)
      Sinusoidal target. `shape="abs_sin"` for positive-only bounces.
      `noise_*` adds a secondary sinusoid to the phase for irregular
      oscillation (used by "confused").

  Gravity(ch, force)
      Constant force bias on a channel (`bus.gravity(ch, force * α)`).
      Use for "weight" feel — sad antennas droop because gravity pulls
      them outward against the rest-pose spring.

Channel constants (CH_*) are imported below. Soft limits for reference,
READ OUT OF `channels.build_default_channels()` RATHER THAN COPIED:

  head.tx/ty:  ±0.04 m
  head.tz:     ±0.03 m
  head.roll:   ±0.6 rad  (~34°)
  head.pitch:  ±0.6 rad
  head.yaw:    ±1.6 rad  (~92°)
  body_yaw:    ±1.6 rad  (~92°)
  ant_left/right: ±3.0 rad (~172°)

CORRECTED ON THE LIFT (2026-09-14, task 38 D.1). The two last lines said
`body_yaw: ±1.05 rad (~60°)` and `ant_left/right: ±2.7 rad (~155°)` in the
source this was lifted from. Both were the PRE-RAISE values, and
`channels.py` documents both raises in its own comments (60° → 92° for the
body, ±2.7 → ±3.0 for the antennas). This crib is the worst place in the
package for a stale number, because it exists to be trusted by whoever
writes a new emotion and is never executed: an author who believed it
would clamp a droop at 155° that the hardware will take to 172°.
`docs/rules/body-motion.md` section 17 lists this as one of thirteen
comment-versus-code disagreements, and the code is the rule in every one.
`test_the_soft_limit_crib_matches_the_channels` now reads the numbers out
of the builder, so this comment cannot go stale again without a red test.
"""

from __future__ import annotations

import math

from .channels import (
    CH_ANT_LEFT,
    CH_ANT_RIGHT,
    CH_BODY_YAW,
    CH_HEAD_PITCH,
    CH_HEAD_ROLL,
    CH_HEAD_TX,
    CH_HEAD_TY,
    CH_HEAD_TZ,
    CH_HEAD_YAW,
)
from .emotion import (
    EmotionSpec,
    GlobalModulation,
    Gravity,
    Modulation,
    OscillatingPull,
    StaticPull,
)


EMOTION_SPECS: dict[str, EmotionSpec] = {
    # -----------------------------------------------------------------
    "sad": EmotionSpec(
        name="sad",
        # Heavy, sluggish antennas. mass↑ means the channel resists
        # quick movement; stiffness↓ makes its spring softer, so other
        # voices have less authority. damping↑ kills any quick swings.
        modulations=[
            Modulation(CH_ANT_LEFT,  mass=1.0, stiffness=-0.3, damping=0.3),
            Modulation(CH_ANT_RIGHT, mass=1.0, stiffness=-0.3, damping=0.3),
            Modulation(CH_HEAD_PITCH, mass=0.3),
        ],
        # Strong target pull toward droop. v5: dialed back from v4
        # (which pinned at -3.0 / 172°) per live feedback "a bit too
        # much". target ±2.7 + gravity ±10 settles at -2.82 ≈ 161°
        # alone — between v3-update (155°) and v4 (172°). With
        # listening active, sad still drops antennas to ~125°.
        # Head-channel pulls have lifetime_s=3.0: the head slumps down
        # for ~3 s after a bump, then linearly fades back, releasing
        # the head to face-tracking. Without the fade, sad locked the
        # head onto the floor and lost the user it was looking at.
        # Antennas have no lifetime_s so they keep the full 12 s
        # half-life — the droop reads as a lingering mood.
        static_pulls=[
            StaticPull(CH_ANT_LEFT,   -2.7, 2.0),
            StaticPull(CH_ANT_RIGHT,  +2.7, 2.0),
            StaticPull(CH_HEAD_PITCH,  0.32, 0.8, lifetime_s=3.0),
            StaticPull(CH_HEAD_TZ,    -0.012, 0.7, lifetime_s=3.0),
            StaticPull(CH_HEAD_ROLL,  -0.10, 0.3, lifetime_s=3.0),
            StaticPull(CH_BODY_YAW,   -0.20, 0.3, lifetime_s=3.0),
        ],
        # Gravity provides the constant force bias. ±10 keeps the
        # antennas deep without slamming the soft limit. The ±3.0
        # soft-limit headroom (from channels.py) is left intact so
        # the integrator doesn't fight a wall in the steady state.
        gravity_pulls=[
            Gravity(CH_ANT_LEFT,  -10.0),
            Gravity(CH_ANT_RIGHT, +10.0),
            Gravity(CH_HEAD_PITCH, +0.5, lifetime_s=3.0),  # fades with head pose
        ],
    ),

    # -----------------------------------------------------------------
    "excited": EmotionSpec(
        name="excited",
        # Long enough for the bouncy oscillations (antennas at 3 Hz,
        # head-tz at 2 Hz, body-yaw at 2.5 Hz) to actually register as
        # rhythmic excitement rather than a single twitch. We tried 4 s
        # but it cut the bounce short — the cartoon-snap character
        # needs duration to read.
        half_life_s=12.0,
        # Whole-body lightening + stiffening + heavily underdamped.
        # Every voice (gaze, wobble, look, ...) becomes more reactive
        # and overshoots — that ringing is the cartoon snap.
        global_modulation=GlobalModulation(mass=-0.5, stiffness=0.7, damping=-0.45),
        # Held chin-up between bounces — gives the antenna oscillation
        # an "alert" baseline to rock around instead of returning to
        # the gaze pitch.
        static_pulls=[
            StaticPull(CH_HEAD_PITCH, -0.15, 0.5),   # chin-up (-pitch = up)
        ],
        # Antenna bouncing — sin and its 60°-shifted partner so the
        # antennas don't move in lockstep. Amplitude past the antenna
        # rate limit on purpose: the trapezoidal clamp reads as cartoon
        # snap, not as bug.
        oscillating_pulls=[
            OscillatingPull(CH_ANT_LEFT,  amplitude= 2.0, freq_hz=3.0, weight=0.9),
            OscillatingPull(CH_ANT_RIGHT, amplitude=-2.0, freq_hz=3.0, weight=0.9,
                            phase=math.pi / 3.0),
            # Z-bob using abs(sin): positive-only, twice the visual
            # frequency. Reads as "perky".
            OscillatingPull(CH_HEAD_TZ, amplitude=0.025, freq_hz=2.0, weight=0.7,
                            shape="abs_sin"),
            # Body wiggle — whole-body engagement, slightly off the
            # antenna frequency so the motions don't beat in sync.
            OscillatingPull(CH_BODY_YAW, amplitude=0.15, freq_hz=2.5, weight=0.4),
        ],
    ),

    # -----------------------------------------------------------------
    "surprised": EmotionSpec(
        name="surprised",
        # Short fuse — surprise fades faster than other emotions.
        half_life_s=4.0,
        # Whole-body stiffness spike for the duration: sharper
        # reactions to anything that happens during the surprise window.
        # The JOLT (impulse antennas + head-tz kick) is fired separately
        # by SurprisedImpulseVoice at bump time — impulses are one-shot
        # velocity changes rather than persistent spec contributions.
        global_modulation=GlobalModulation(stiffness=1.5),
        # Held surprised pose: head snaps back, pops up, antennas shoot
        # up. Gives the impulse something to settle INTO instead of
        # returning to the gaze position.
        static_pulls=[
            StaticPull(CH_HEAD_PITCH, -0.35, 0.8),   # head snaps UP (-pitch = up)
            StaticPull(CH_HEAD_TZ,     0.015, 0.6),
            StaticPull(CH_ANT_LEFT,    1.8, 0.6),
            StaticPull(CH_ANT_RIGHT,  -1.8, 0.6),
        ],
    ),

    # -----------------------------------------------------------------
    "thinking": EmotionSpec(
        name="thinking",
        # Brief "hmm let me think" beat — long enough for the strong
        # tilt pose to read but short enough that it doesn't linger
        # once the agent moves on. Bump up if the silhouette feels
        # rushed in practice.
        half_life_s=4.0,
        # Extra damping on head channels: deliberate motion, no
        # quick reactions while pondering.
        modulations=[
            Modulation(CH_HEAD_TX,    damping=0.3),
            Modulation(CH_HEAD_TY,    damping=0.3),
            Modulation(CH_HEAD_TZ,    damping=0.3),
            Modulation(CH_HEAD_ROLL,  damping=0.3),
            Modulation(CH_HEAD_PITCH, damping=0.3),
            Modulation(CH_HEAD_YAW,   damping=0.3),
        ],
        # Strong "hmm let me think" pose — pronounced tilt + downward
        # gaze + off-axis, with one antenna perked forward like a
        # "thinking finger". Replaces the v1 big sinusoidal sway which
        # read more as "scanning the room" than "pondering".
        static_pulls=[
            StaticPull(CH_HEAD_ROLL,  0.40, 0.5),    # pronounced side-tilt
            StaticPull(CH_HEAD_PITCH, 0.18, 0.4),    # eyes lowered (+pitch = down)
            StaticPull(CH_HEAD_YAW,   0.30, 0.3),    # look off-axis
            StaticPull(CH_ANT_LEFT,   0.65, 0.4),    # "thinking finger" perked — 0.65 offsets twitch dilution
            StaticPull(CH_ANT_RIGHT, -0.10, 0.4),    # the other slightly back
        ],
        # Subtle slow drift so the pose isn't completely frozen —
        # period ~10s, much slower than the v1 sway.
        #
        # The perked "thinking finger" antenna also gets a small,
        # irregular twitch — a restless quiver, like a finger tapping
        # while pondering. freq 2.8 Hz reads as a flick, not a wag;
        # the noise term breaks the metronome so it looks involuntary.
        # weight 0.25 dilutes the static pull (hence its 0.40 → 0.65
        # bump above): mean ant_left settles ~0.38 rad, twitching
        # ~±0.16. Antennas carry no damping modulation, so the flick
        # stays crisp.
        oscillating_pulls=[
            OscillatingPull(CH_HEAD_YAW, amplitude=0.15, freq_hz=0.1, weight=0.3),
            OscillatingPull(CH_ANT_LEFT, amplitude=0.45, freq_hz=2.8, weight=0.25,
                            noise_freq_hz=1.7, noise_amp=0.6),
        ],
    ),

    # -----------------------------------------------------------------
    "curious": EmotionSpec(
        name="curious",
        # Brief "dog head tilt" reaction — show, hold for a beat, fade.
        # Was using the 12 s default which left the head visibly tilted
        # for nearly a minute after each trigger; 4 s matches the
        # surprised emotion's "moment of interest" character.
        half_life_s=4.0,
        # Strong asymmetric antenna lean — one perked forward, one back.
        # Chin-up + head cock for the "dog-head-tilt" silhouette.
        static_pulls=[
            StaticPull(CH_ANT_LEFT,    1.2, 0.7),
            StaticPull(CH_ANT_RIGHT,  -0.6, 0.5),
            StaticPull(CH_HEAD_PITCH, -0.22, 0.4),    # chin-up alert (-pitch = up)
            StaticPull(CH_HEAD_ROLL,   0.15, 0.4),    # head cocks to one side
        ],
        # Head sway + matched body lean — "I'm looking around at this
        # thing" with the whole body, not just the head.
        oscillating_pulls=[
            OscillatingPull(CH_HEAD_YAW, amplitude=0.85, freq_hz=0.2, weight=0.8),
            OscillatingPull(CH_BODY_YAW, amplitude=0.20, freq_hz=0.2, weight=0.3),
        ],
    ),

    # -----------------------------------------------------------------
    # confused carries NO declarative rules on purpose. Its motion is a
    # one-shot, finite "no" head-shake — a brisk left-right yaw shake
    # with the antenna wag + head-roll tilt on top — driven by
    # ConfusedShakeVoice, which the manager registers on the `confused`
    # emotion bump (same pattern as surprised → SurprisedImpulseVoice).
    #
    # A persistent spec can't express "a couple of shakes, then stop":
    # OscillatingPull is phase-locked to wall-clock time and runs until
    # the half-life decays it out. The empty spec just keeps `confused`
    # a known emotion; half_life_s only governs how long it reads as the
    # dominant emotion in debug output, NOT any motion.
    "confused": EmotionSpec(
        name="confused",
        half_life_s=0.5,
    ),

    # -----------------------------------------------------------------
    "happy": EmotionSpec(
        name="happy",
        # Lightened body — happy is responsive. v3: more aggressive
        # so the bounciness reads at a glance.
        global_modulation=GlobalModulation(mass=-0.5, stiffness=0.3),
        # Chin-up + perky antennas + bouncy z-bob. v5: pitch sign
        # corrected — NEGATIVE pitch is chin-up on this hardware
        # (verified via create_head_pose: +pitch rotates head-forward
        # toward -Z, i.e. looking down). Target -0.55 near the soft limit,
        # weight 2.0.
        #
        # THE WEIGHT NO LONGER DOMINATES GAZE TRACKING, AND IT USED TO SAY
        # SO HERE (task gazeweights, 2026-10-09, out of Ryan's "the robot is
        # not tracking my face"). Measured at the real integrator with the
        # head already on the face, this pull took the head 31.60 deg off it.
        # The 2.0 is kept as the AUTHORING intent -- what happy wants of the
        # pitch channel when nothing else cares -- and `EmotionVoice` bounds
        # the facing channels to `gazefirst.FACING_TOL_RAD` (3.00 deg) while
        # a face is tracked. So: ~20 deg of chin-up alone, ~3 deg while
        # looking at someone. The number here is an intent, not an outcome;
        # `gazefirst`'s docstring carries the arithmetic.
        # lifetime_s=3.0 on the chin-up (mirrors sad's head-pitch fade):
        # the up-tilt holds then linearly fades over 3 s, releasing the
        # head back to face tracking instead of lingering looking up —
        # the antennas/bounce/wiggle keep the full half-life so the
        # cheerfulness still reads.
        static_pulls=[
            StaticPull(CH_HEAD_PITCH, -0.55, 2.0, lifetime_s=3.0),
            StaticPull(CH_ANT_LEFT,    1.0,  0.8),
            StaticPull(CH_ANT_RIGHT,  -1.0,  0.8),
        ],
        # The signature is *motion*, not the held pose: antennas
        # wagging cheerfully (in-phase, like ears flapping), body
        # wiggling, head bouncing on tz. v6: bumped tz and antenna
        # amplitudes/weights so the bouncing reads clearly even when
        # other voices are pulling (gaze, speech wobble).
        oscillating_pulls=[
            # abs_sin tz: positive-only bounces — "boing boing" not
            # "swing swing". Pushed to the 0.03 m soft limit; weight 1.0,
            # which does still out-weigh gaze's tz contribution AND IS LEFT
            # THAT WAY (task gazeweights, 2026-10-09). head.tz is height,
            # not bearing: the channel's whole +-0.03 m range is 1.72 deg of
            # bearing at a conversational 1 m, under the 3.00 deg facing
            # tolerance, so the boing cannot cost the face more than the
            # tolerance even at full authority. Only head.yaw and head.pitch
            # are bounded -- `gazefirst.FACING_CHANNELS` and its docstring
            # say why for each of the other four.
            OscillatingPull(CH_HEAD_TZ, amplitude=0.050, freq_hz=1.5, weight=1.0,
                            shape="abs_sin"),
            # Antenna wag — symmetric (in-phase), so they wag together
            # like a happy dog's ears. Distinct from confused (180° out
            # of phase) and excited (60° offset, faster, bigger).
            # Bumped amp 0.5 → 0.7 and weight 0.6 → 0.8 for visible
            # flap.
            OscillatingPull(CH_ANT_LEFT,   amplitude= 1.0, freq_hz=1.2, weight=0.8),
            OscillatingPull(CH_ANT_RIGHT,  amplitude=-1.0, freq_hz=1.2, weight=0.8),
            # Body wiggle — slower than the antennas, lower amplitude,
            # so the body looks playful rather than frantic.
            OscillatingPull(CH_BODY_YAW,   amplitude= 0.30, freq_hz=0.9, weight=0.4),
        ],
    ),

    # -----------------------------------------------------------------
    "affectionate": EmotionSpec(
        name="affectionate",
        # Brief warm beat — a couple seconds of gentle sway, then gone.
        # Was 15 s, which stretched the 0.2 Hz sway into ~80 s of
        # metronome (intensity 0.8 → prune takes ~5.7 half-lives);
        # affection reads better as a short gesture than a held state.
        half_life_s=2.0,
        # v3 silhouette: chin-up + symmetric antennas forward + soft
        # body lean. Deliberately NO held head_roll — the v2 roll=0.28
        # held tilt read as "thinking" (which also holds a tilt). The
        # affection cue here is *gentle swaying* (see oscillations
        # below), not a static tilt.
        static_pulls=[
            StaticPull(CH_HEAD_PITCH, -0.25, 0.7),   # clear chin-up (-pitch = up)
            StaticPull(CH_ANT_LEFT,   0.65, 0.6),    # ears forward (symmetric)
            StaticPull(CH_ANT_RIGHT, -0.65, 0.6),
            StaticPull(CH_BODY_YAW,   0.15, 0.3),    # subtle lean toward partner
        ],
        # The signature of affection on this body: SLOW, COUPLED
        # SWAYING. Head rocks side-to-side, body follows in phase, tz
        # breathes, pitch gently rises and falls. Period ~5s (0.2 Hz)
        # — much slower than confused (1Hz) or excited (3Hz). The
        # coupling between roll + body_yaw makes it look like nuzzling,
        # not surveying the room.
        oscillating_pulls=[
            OscillatingPull(CH_HEAD_ROLL,  amplitude=0.22, freq_hz=0.2, weight=0.5),
            OscillatingPull(CH_BODY_YAW,   amplitude=0.18, freq_hz=0.2, weight=0.3),
            OscillatingPull(CH_HEAD_PITCH, amplitude=0.06, freq_hz=0.2, weight=0.3),
            OscillatingPull(CH_HEAD_TZ,    amplitude=0.020, freq_hz=0.3, weight=0.4),
        ],
    ),

    # -----------------------------------------------------------------
    "sleepy": EmotionSpec(
        name="sleepy",
        # Sustains — low-energy states fade slowly.
        half_life_s=20.0,
        # Sluggish across the board: everything responds slowly. Lower
        # stiffness AND high damping means the body has trouble
        # holding anything sharp.
        global_modulation=GlobalModulation(stiffness=-0.2, damping=0.8),
        # Heavy droop — like sad but more total collapse. No gravity
        # rule (just held with moderate weight), so listening/other
        # voices can still lift the antennas. Sad antennas resist;
        # sleepy ones just hang there. The head both HANGS FORWARD and
        # SINKS DOWN: pitch target 0.55 / weight 0.7 settles ~0.37 rad
        # (~21° nod-down) despite dilution from the nodding oscillation;
        # tz target -0.022 / weight 0.6 lowers the head ~1.2 cm. Both
        # stay well inside their soft limits (±0.6 rad, ±0.03 m).
        static_pulls=[
            StaticPull(CH_HEAD_PITCH,  0.55, 0.7),   # head hangs forward (+pitch = down)
            StaticPull(CH_HEAD_TZ,    -0.022, 0.6),  # head sunk low (-tz = down)
            StaticPull(CH_ANT_LEFT,   -1.6,  0.4),   # antennas truly hanging
            StaticPull(CH_ANT_RIGHT,   1.6,  0.4),
        ],
        # Slow z-breathing + slower head nods — "almost falling
        # asleep". The nod is below the pitch's heavy damping, so it
        # comes through as a gentle bob, not a shake. tz amplitude
        # bumped 0.018 → 0.024 so the breathing still reads through the
        # dilution from the new static tz pull.
        oscillating_pulls=[
            OscillatingPull(CH_HEAD_TZ,    amplitude=0.024, freq_hz=0.2,  weight=0.5),
            OscillatingPull(CH_HEAD_PITCH, amplitude=0.06,  freq_hz=0.15, weight=0.3),
        ],
    ),

    # -----------------------------------------------------------------
    "focused": EmotionSpec(
        name="focused",
        # Attention should outlast brief distractions.
        half_life_s=12.0,
        # v4: focused is "RIGID, CHIN HELD HIGH". The cartoon-readable
        # cue is the SUDDEN STILLNESS paired with an alert head-up
        # posture — antennas snap from breathing-sway to perfectly
        # centered, the head lifts and locks chin-high, body doesn't
        # drift. Stiffness UP for snappy lock-in; damping UP hard to
        # kill every oscillation that would otherwise show through.
        global_modulation=GlobalModulation(stiffness=0.6, damping=1.0),
        # Roll / antenna / body channels pinned to 0 with weights high
        # enough to swamp BreathingVoice (weight 0.08) and any small
        # voice contributions. head_pitch + head_tz instead hold an
        # alert lift: head raised about as high as those channels
        # reasonably reach. head_yaw is intentionally NOT pinned —
        # gaze should still track the speaker; focus is about posture,
        # not about staring straight ahead.
        # v5: head pushed closer to the soft limit AND every static
        # pull has lifetime_s=3.0. Pose holds for ~3 s after the LLM
        # tags [EMOTION:focused], then linearly fades so face tracking
        # regains the head — matches the same fade-back model used by
        # sad's head channels. The /emotion/focused?hold debug path
        # still holds the full pose for the duration (hold worker
        # refreshes bump_times each tick).
        static_pulls=[
            # Chin-up near the -0.6 rad soft limit; target -0.60 with
            # weight 2.0 settles ~-0.588 (against rest_weight 0.04),
            # also fighting the +5° global pitch offset applied at SDK
            # send. -pitch = up.
            StaticPull(CH_HEAD_PITCH, -0.60, 2.0, lifetime_s=3.0),
            StaticPull(CH_HEAD_ROLL,   0.0, 0.5, lifetime_s=3.0),     # no tilt
            # Head physically lifted to the +0.03 m soft limit; weight
            # 1.0 settles ~0.029. +tz = up.
            StaticPull(CH_HEAD_TZ,     0.030, 1.0, lifetime_s=3.0),   # head lifted up
            StaticPull(CH_ANT_LEFT,    0.0, 1.5, lifetime_s=3.0),     # antennas centered
            StaticPull(CH_ANT_RIGHT,   0.0, 1.5, lifetime_s=3.0),
            StaticPull(CH_BODY_YAW,    0.0, 0.8, lifetime_s=3.0),     # body locked center
        ],
    ),

    # -----------------------------------------------------------------
    "angry": EmotionSpec(
        name="angry",
        # Moderate persistence — anger fades slower than surprise but
        # faster than sadness.
        half_life_s=8.0,
        # v2 angry: stronger everywhere. Previous version "hardly
        # registered" — 5° forward was too subtle, tremor too small,
        # antennas not pinned hard enough. Reworked into a clearly
        # aggressive pose: lean-in head + forward translation +
        # bigger shake + sharper recovery.
        global_modulation=GlobalModulation(stiffness=1.2, damping=0.4),
        # Held aggressive pose:
        #   - head tilted ~12° forward (0.20 rad) — visibly glaring
        #     from below
        #   - head physically pushed forward 2 cm (head_tx) — "in
        #     your face" lean. Within the ±0.04 m head_tx soft limit.
        #   - shoulders-up tz lift (head pops UP into the brace)
        #   - antennas pinned back HARD at ±1.2 weight 1.0
        #   - body locked center, weight 1.0 — no drift at all
        static_pulls=[
            StaticPull(CH_HEAD_PITCH,  0.20, 1.0),    # 12° forward glare
            StaticPull(CH_HEAD_TX,     0.020, 0.5),   # forward lean
            StaticPull(CH_HEAD_TZ,    -0.015, 0.7),   # shoulders up
            StaticPull(CH_ANT_LEFT,   -1.2, 1.0),     # pinned back hard
            StaticPull(CH_ANT_RIGHT,   1.2, 1.0),
            StaticPull(CH_BODY_YAW,    0.0, 1.0),     # locked
        ],
        # Bigger, faster tremor + bigger huff bob:
        #   - yaw tremor amp 0.15 (8.6°), freq 6 Hz — clearly visible
        #     shake (not the prior subtle vibration that hid behind
        #     other motion)
        #   - pitch tremor amp 0.10 (5.7°), freq 6 Hz — head trembles
        #     vertically too, doubles the visual energy
        #   - tz huff amp 0.025, freq 1.5 Hz — seething "breath"
        #     bobbing close to the soft limit
        oscillating_pulls=[
            OscillatingPull(CH_HEAD_YAW,   amplitude=0.15,  freq_hz=6.0, weight=0.7),
            OscillatingPull(CH_HEAD_PITCH, amplitude=0.10,  freq_hz=6.0, weight=0.5),
            OscillatingPull(CH_HEAD_TZ,    amplitude=0.025, freq_hz=1.5, weight=0.7),
        ],
    ),
}
