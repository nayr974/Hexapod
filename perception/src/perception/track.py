"""The four-phase association, the identity vote and the attention flag.
Task 31 Part B.2, against `docs/rules/perception.md` sections 2, 3 and 4.

WHAT THIS OWNS. One `TrackManager` and the `Track` objects it holds: the
DeepSORT-shaped greedy association (section 4, four phases), the graveyard and
the two merges, the identity voting state machine (section 2: strict entry,
hysteresis hold, unknown-stable, the motion-validated guard), and attention as
a median yaw ratio (section 3). What it does NOT own: who a person *is* across
track churn -- that is `persons.AnonLedger`, keyed on embeddings, because
"anything keyed on a track id starves the moment a still person's bbox shifts"
(section 5) -- and the room model, which is `people.py`.

CAVEAT 8 REACHES HERE UNCHANGED. `tick.py` calls every stage on every tick and
`faces_stage.FaceStage` publishes `FrameFaces(fresh=False, faces=[])` on a
frozen or dark camera. `TrackManager.assign([], now)` on such a tick ages every
track exactly as an empty room does -- which is the whole point: "A frozen frame
ages tracks exactly as no frame does" (brief, Part A.1).

-------------------------------------------------------------------------
THE RE-DERIVES IN THIS FILE, IN ONE PLACE
-------------------------------------------------------------------------
  * `IOU_MATCH` 0.2 -> **0.5** (caveat 9's stale reason, re-derived at 8 Hz)
  * `RESURRECT_IOU` **stays 0.2** -- and the reason it does is the same
    derivation, applied honestly to a different gap. See both constants.
  * `ASSIGN_COMBINED_THRESHOLD` 0.3 -> **0.3**, re-derived rather than ported:
    it comes out of `ASSIGN_BETA_EMBEDDING x EMBEDDING_MERGE_THRESHOLD`.
  * `ASSIGN_ALPHA_IOU` / `ASSIGN_BETA_EMBEDDING` 0.4 / 0.6 -> **0.4 / 0.6**,
    with the reason the source never recorded now recorded, and the one
    measurement that could move them named as open.
  * Camera-motion compensation -> **identity**, with the seam. See
    `CameraMotion`.
Everything else in this file is a CARRY with its row in the comment.
"""

from __future__ import annotations

import math
import secrets
import statistics
from collections import deque
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any, Protocol

from .gallery import BELOW_BAND_NAMES, below_band
from .persistence import VIEWPOINT_SHIFT_PX
from .pixel_scale import MIN_BBOX_MOTION_PX, MIN_BBOX_MOTION_SAMPLES

# ======================================================================
# section 2 -- the identity vote. Every value here is a CARRY.
# ======================================================================

#: rules 2, "Voting window" (`presence.py:293`, `302`): `WINDOW_SECONDS = 10.0`
#: -> `WINDOW_FRAMES = 40` at a 0.25 s tick, "identity voting smooths over this
#: much history". CARRY -- **as seconds**, which is what the row itself names
#: and what makes it independent of our 8 Hz tick (at 0.125 s it is 80
#: observations, not 40; the history smoothed is the same 10 s either way).
WINDOW_SECONDS = 10.0

#: rules 2, "Strict entry" (`presence.py:275-276`, `284`, `1284-1290`):
#: `age >= 2.0 s` AND best share `>= 0.70` AND best mean cosine `>= 0.40`.
#: CARRY, all three. The recorded reasons: "Lowered 2026-05 (3->2s known,
#: 6->3s unknown) once SCRFD-1280 + CoreML AdaFace + the frontality gates made
#: recognition reliable enough"; and for the 0.40, "the 70 % vote-share gate
#: above is the real confidence guard ... At 0.5 the strict entry test could
#: take 30+ s to clear; at 0.4 it commits in ~2 s".
KNOWN_MIN_AGE_S = 2.0
LABEL_AGREEMENT = 0.70
LABEL_MIN_MEAN_CONF = 0.40

#: rules 2, "Hysteresis hold" (`presence.py:287-288`, `1295-1302`): already
#: known on the **same** label, share `>= 0.50` and mean `>= 0.30` keeps it.
#: CARRY. "Prevents flicker when a few borderline frames slip through ... Only
#: the *same* label is held".
LABEL_AGREEMENT_HOLD = 0.50
LABEL_MIN_MEAN_CONF_HOLD = 0.30

#: rules 2, "Unknown-stable" (`presence.py:289`, `1306-1311`): `age >= 3.0 s`
#: and none-share `>= 0.70` -- the same `LABEL_AGREEMENT` -- or else
#: `identifying`. CARRY.
UNKNOWN_STABLE_SECONDS = 3.0

STATUS_IDENTIFYING = "identifying"
STATUS_UNKNOWN_STABLE = "unknown_stable"
STATUS_KNOWN = "known"

#: TASK 36 PART H.1. THE FOURTH STATUS, AND THE ONLY ONE ON THIS LIST THAT IS
#: ABOUT THE PAST: this track WAS `known` and its match is gone.
#:
#: WHY IT HAD TO BE A STATUS AND NOT A PUBLISHED LABEL. `people.identity_states`
#: already computes rules 6's tri-state, but it computes it from
#: `identity_last_seen` -- a time-since-last-SEEN measure over NAMES -- and it
#: is only a published string: it touches no track, and nothing downstream
#: reads it to decide anything. The fact this slice needs is different in both
#: halves. It is about a TRACK ("this track was Ryan a second ago") and it is
#: about CONTINUITY ("and it is still being detected, right now"), and that
#: fact was represented nowhere before this part.
#:
#: WHAT IT IS FOR (results 36, "the crops answered the drift"). A hand over the
#: side of a face embeds nowhere near its own bank -- `anon:968b92`'s five
#: prototypes score 0.267 to 0.330 best-single against Ryan's canonical twelve,
#: against `persons.ANON_THETA` 0.48 -- so the vote loses him, the ledger mints
#: a fresh pid, and twenty seconds later the robot asks the man it greeted by
#: name who he is. No threshold fixes that (results 36 F.2: his own bank's
#: internal spread reaches down to 0.4215, BELOW the mint bar, and at 0.40
#: fifteen of 68 phantom prototypes match him). What fixes it is refusing to
#: treat a face we were looking at one tick ago as a new arrival.
#:
#: IT ONLY EVER REPLACES `identifying` OR `unknown_stable`. `known` is never
#: demoted to it (rules 2's motion guard reason applies unaltered), and a track
#: that was never `known` can never reach it. So every reader that compares
#: against `STATUS_KNOWN` -- Phase 2's resurrection guard, `people.entity_key`,
#: `people.PeopleModel.admitted`, `brain`'s gates -- behaves exactly as it did
#: before this part, for exactly the tracks it did before.
STATUS_UNCERTAIN = "uncertain"

#: rules 6, "`IDENTITY_LINGER_S`" (`presence.py:328`): `600.0` s, because
#: "absence-of-evidence is not evidence-of-absence (the 'miss Ryan while
#: looking at him' fix)"; the value's own reason is not recorded. CARRY.
#:
#: MOVED HERE FROM `people.py` BY TASK 36 PART H.1, AND IT IS STILL ONE
#: CONSTANT. `people.py` imports it back and re-exports it, so
#: `people.IDENTITY_LINGER_S` is the same object `room.py` and four test files
#: already import; nothing had to change at any call site. It moves because
#: this module is now its first reader and `track.py` cannot import `people.py`
#: (`people.py` imports this one). CLAUDE.md's rule is that "a reader and a
#: writer share the key as one constant, never as two strings", and a second
#: `600.0` in this file would have been exactly the two strings.
#:
#: WHAT IT MEASURES HERE, SAID EXACTLY, BECAUSE IT IS NOT WHAT THE TRI-STATE
#: MEASURES. It is ABSENCE, not unrecognisability. On a track that is still
#: being detected the linger does not run at all -- the uncertain state holds
#: for as long as the track lives, whether that is twenty seconds or twenty
#: minutes -- and this 600 s starts only at the moment the track is LOST. A man
#: with his chin on his fist is not absent; he is right there.
IDENTITY_LINGER_S = 600.0

# ======================================================================
# section 3 -- attention. CARRY, with the window "carried as seconds".
# ======================================================================

#: rules 3, "`ATTENTION_YAW_MAX`" (`presence.py:314`, `1212-1217`): median
#: yaw ratio `<= 0.35` -> attentive. CARRY. "This is head-pose attention, not
#: pupil gaze"; rules 3's scale: "~0.3 at 30 deg, ~0.5 at 45 deg, ~0.8 at
#: 60 deg", so 0.35 is a head within roughly 35 degrees of the camera.
ATTENTION_YAW_MAX = 0.35

#: rules 3, "`ATTENTION_YAW_HYST`" (`presence.py:316`, `1214-1215`, hard-coded):
#: stay attentive until the median `> 0.35 + 0.12`, "so a momentary glance away
#: doesn't flip it". CARRY.
ATTENTION_YAW_HYST = 0.12

#: rules 3, "Window": `ATTENTION_WINDOW = 6` frames (~1.5 s at 0.25 s), port
#: note "**carry as seconds**". CARRIED AS SECONDS: 1.5 s. At our 0.125 s tick
#: that is up to 12 samples rather than 6, which is the point of carrying the
#: duration -- the medianed history is the same 1.5 s of head movement on both
#: boxes, where 6 frames would have been 0.75 s here and a twitchier flag.
ATTENTION_WINDOW_S = 1.5

#: rules 3, same row: `ATTENTION_MIN_SAMPLES = 2`, hard-coded. CARRY -- a count
#: of observations, not a duration; below it the flag holds its last value
#: rather than guessing.
ATTENTION_MIN_SAMPLES = 2

#: TASK 227 STEP 3 ACT TWO, 2026-10-19. THE MINIMUM AWAY-TIME BEFORE A NEW
#: ATTENTIVE EPISODE COUNTS -- the repair of `ATTENTION_YAW_HYST`'s OWN STATED
#: INTENT, which is above this line in angle where the comment it carries is
#: about time ("so a momentary glance away doesn't flip it").
#:
#: WHAT IT DOES, AND WHAT IT IS NOT. Once the flag is attentive and the median
#: has risen past the hysteresis bar, the flag is held attentive until an
#: above-bar reading has persisted for this long. A drop and a return inside
#: the window is therefore THE SAME EPISODE CONTINUING, not a new one -- which
#: is the quantity the brain's look input is keyed on (it raises focus once per
#: EPISODE EDGE, read as a drop in the scene's `attentive_since`). It is NOT a
#: floor on how long a look must be held to count: a 0.89 s look preceded by a
#: long absence is still its own episode after this change, and discounting it
#: is the ramp's job (227 step 2) and not this knob's.
#:
#: WHERE 10.0 COMES FROM -- THE DESIGN'S OWN NUMBER FIRST. `person.attentive_
#: flip`'s row note in `docs/rules/perception.md` section 3, and
#: `people.PeopleModel._attention_flips`' own docstring, both already name the
#: bar for a NEW look: "the design's 'a look' opening is 'to true after >= 10 s
#: not attentive'". That bar was written as a CONSUMER's rule and left to a
#: consumer that never applied it (`prior_s` is on the row for exactly this
#: arithmetic and no reader does it). This is that same 10 s, applied where the
#: episode is defined instead of where somebody was supposed to re-derive it.
#:
#: AND THE MEASUREMENT AGREES, WITH ITS COST PRICED. gx10-1 measured his 31
#: attentive episodes of 2026-10-18 21:53:03Z to 22:43:44Z; this session read
#: the same 31 back out of `person.attentive_flip.prior_s` (the holds reproduce
#: the brief's list exactly) and took the AWAY GAPS from the `prior_s` of each
#: flip to attentive: n=31, median 23.47 s, mean 52.25 s, min 2.48 s, max
#: 264.38 s.
#:
#: THE MERGE COUNT IS 5 OF 31, DRIVEN THROUGH THIS CODE AND NOT COMPUTED FROM
#: THE GAPS -- and the two methods disagree, which is why the product's figure
#: is the one here. Arithmetic on the raw gaps says SIX are under 10 s (2.48,
#: 3.31, 4.21, 6.58, 8.49, 9.52). Replaying that (gap, hold) sequence through
#: the real `TrackManager` at this value merges FIVE: the 2.48 s gap is the
#: FIRST episode's, and an episode with no predecessor inside the window has
#: nothing to merge into. A count of short gaps is not a count of merges, and
#: the gap-arithmetic figure would have overstated the change by one.
#:
#: So: 31 episodes become 26, and the episode arrival rate falls from one per
#: 98.1 s to one per 117.0 s over the same 3,041 s. THE COST, read off the same
#: run: every one of the five merged episodes was ITSELF a short look (holds
#: 1.02, 2.19, 5.57, 7.63, 9.32 s, all under ten seconds) -- a return inside
#: ten seconds into a look under ten seconds is the flapping the hysteresis
#: comment was written about, and none of the five reads as a man leaving the
#: robot's attention and coming back to it. 12 s is the first value that merges
#: a sustained look: it takes 7, and two of them held 21.13 s and 22.22 s
#: across gaps of 10.16 and 10.83 s. 15 s absorbs a 281.80 s look into the
#: 1.37 s flap before it. So the cost cliff is between 10 and 12 s and this
#: sits under it. There is no empty band in the gap distribution at 10 s --
#: 9.52 s and 10.16 s are neighbours -- so the discriminator is the cost
#: column, not a hole in the data, and that is said here rather than implied.
#:
#: ONE EVENING WITH ONE MAN AT A DESK IS NOT A BASE RATE. The figures above are
#: his, on one track, over fifty minutes; act one publishes the yaw ratio so
#: the same cut can be taken over a day before any of it is tuned again.
ATTENTION_AWAY_MIN_S = 10.0

#: TASK 227 STEP 3 ACT ONE: the bucket edges the published yaw-ratio
#: distribution is counted into, and they are the THRESHOLD TABLE's own values.
#: Ryan's table is to be read at 0.30 / 0.25 / 0.20 (RYAN-DECISIONS 93, brief
#: 227 step 3), so the edges are those three plus today's two bars -- the enter
#: bar `ATTENTION_YAW_MAX` 0.35 and the hysteresis bar 0.47. A reader asking
#: "how many of his readings would a 0.25 cone have called attentive" adds the
#: buckets at or below 0.25 and divides by `n`, with no interpolation and no
#: second definition of the bar.
#:
#: rules 3's scale, quoted so the degrees are on the row's own page:
#: "~0.3 at 30 deg, ~0.5 at 45 deg, ~0.8 at 60 deg" (`docs/rules/
#: perception.md` section 3, "Yaw ratio").
YAW_DIST_EDGES: tuple[float, ...] = (
    0.20, 0.25, 0.30, ATTENTION_YAW_MAX, ATTENTION_YAW_MAX + ATTENTION_YAW_HYST)

#: The resolution the tally keeps a median to. The tally is a COUNTER keyed on
#: the rounded ratio rather than a list of every sample, because a non-attentive
#: state can hold for hours at 8 Hz and a list would grow without bound inside a
#: live unit; at 0.001 the key space is bounded by `YAW_TALLY_CAP / YAW_TALLY_
#: STEP` and the median is exact to a thousandth, which is twenty times finer
#: than the coarsest step in Ryan's threshold table.
YAW_TALLY_STEP = 0.001

#: Ratios at or above this are tallied into one over-bucket. 2.0 is already a
#: head turned far past profile on rules 3's scale (0.8 at 60 deg), and the
#: detector's own embed gate refuses past 0.35, so nothing downstream reads a
#: distinction above it.
YAW_TALLY_CAP = 2.0

# ======================================================================
# section 4 -- the four phases. Two re-derives and the rest carries.
# ======================================================================

#: RRRobot's Phase 1 weights, kept for the derivation. rules 4, "Phase 1, live
#: tracks" (`presence.py:365-367`): greedy on `0.4*IoU + 0.6*cos`.
ASSIGN_ALPHA_IOU_AT_RRROBOT = 0.4
ASSIGN_BETA_EMBEDDING_AT_RRROBOT = 0.6
ASSIGN_COMBINED_THRESHOLD_AT_RRROBOT = 0.3

#: **RE-DERIVED, and it lands on the same pair: 0.4 / 0.6.** rules 4's port
#: note is "carry the shape; **re-derive weights**", and caveat 14 lists
#: `ASSIGN_ALPHA_IOU 0.4` and `ASSIGN_BETA_EMBEDDING 0.6` among the constants
#: whose "numeric value has no recorded reason". So there is no reason to
#: invalidate -- there is a missing reason to supply, and a tick-rate change to
#: check them against.
#:
#: WHAT OUR CHANGE DOES TO THE TWO TERMS. The cosine term is a property of two
#: face crops and is untouched by how often we look. The IoU term is not: at
#: 0.125 s instead of 0.25 s a real head moves half as far between ticks, so
#: the SAME-person IoU rises while the DIFFERENT-person IoU (two people
#: standing where they stand) is unchanged. The IoU term therefore becomes
#: **more** discriminative at 8 Hz, not less. There is no argument from our
#: change for moving weight away from the cosine, and there is a standing
#: argument for keeping the cosine dominant that section 4 states outright:
#: "a DIFFERENT person standing where a known track died must NOT inherit its
#: identity history" (`presence.py:1424-1428`) -- the failure this weighting
#: exists to prevent is spatial evidence overruling identity evidence.
#: `beta > alpha` is that rule in arithmetic, and 0.6/0.4 is kept.
#:
#: WHAT IS STILL OPEN, NAMED. A data fit of the pair needs labelled
#: associations with **two people in frame**, which is Part C.3's third
#: recorded sequence and does not exist yet. The empty room B.1 measured
#: cannot produce one. Recorded as open rather than guessed at.
ASSIGN_ALPHA_IOU = 0.4
ASSIGN_BETA_EMBEDDING = 0.6

#: **RE-DERIVED, and it lands on 0.3 for a reason the source did not record.**
#: The combined gate's behaviour at the two extremes is what the threshold
#: actually sets:
#:
#:   * cosine alone (IoU 0, a face that moved clear of its own box):
#:     matches when `cos >= T / beta`
#:   * IoU alone (cos 0, which a real face pair never produces):
#:     matches when `IoU >= T / alpha`
#:
#: The first is the one that decides real behaviour, and the rules file already
#: fixes the cosine at which two crops "in the same lighting / pose context"
#: are the same person: `EMBEDDING_MERGE_THRESHOLD = 0.5`, chosen
#: "conservative (above gallery MATCH_THRESHOLD) because both embeddings come
#: from real face crops in the same lighting / pose context" (section 4). A
#: pair that the *merge* would join after the fact must be joined by the *live*
#: association first -- section 4 says why in the camera-motion row: "a fresh
#: track gets forked (and absorbed later by embedding-merge -- but the brief
#: fork still costs a wake cycle)". So:
#:
#:     T = ASSIGN_BETA_EMBEDDING * EMBEDDING_MERGE_THRESHOLD = 0.6 * 0.5 = 0.30
#:
#: which is exactly the value, now with a derivation behind it and tied to two
#: constants that are themselves carries. Its other edge, `T / alpha = 0.75`,
#: is the IoU-only floor and it is deliberately far above `IOU_MATCH`: the bare
#: IoU path exists for detections with no embedding at all, and a pair that HAS
#: embeddings and still scores zero cosine is not the same face.
ASSIGN_COMBINED_THRESHOLD = 0.3

#: RRRobot's bare-IoU gate, kept for the derivation. rules 4, "Phase 1":
#: "else bare IoU `>= 0.2`", with the reason "lenient enough to tolerate head
#: motion between 500 ms ticks" (`presence.py:352-353`) -- which **caveat 9**
#: flags as stale: "`IOU_MATCH`'s reason cites '500 ms ticks'; the tick is
#: 250 ms."
IOU_MATCH_AT_RRROBOT = 0.2

#: **RE-DERIVED, 0.2 -> 0.5.** The gate is on how far a face may move BETWEEN
#: TICKS, so it is a gate on head *speed* wearing a tick's clothing, and our
#: tick is half RRRobot's and a quarter of the reason's.
#:
#: THE ARITHMETIC. Two equal boxes of side `s` offset by `d` have
#: `IoU = (s - d) / (s + d)`, so a threshold `t` tolerates
#: `d = s * (1 - t) / (1 + t)`:
#:
#:     t = 0.2  ->  d = 0.667 s     (RRRobot)
#:     t = 0.5  ->  d = 0.333 s     (here)
#:     t = 0.714 -> d = 0.167 s     (what the stale 500 ms reason would give)
#:
#: THE CHOICE, AND WHY IT IS THE LOOSER OF THE TWO. Caveat 9 leaves two
#: readings and they give different numbers:
#:
#:   (a) the REASON is authoritative -- 0.2 tolerates 500 ms of head motion.
#:       Our 125 ms is a quarter of that, so `d` shrinks fourfold to 0.167 s
#:       and `t` rises to **0.714**.
#:   (b) the VALUE is authoritative -- 0.2 ran at 250 ms and was not observed
#:       to be wrong. Our 125 ms is half of that, `d` halves to 0.333 s and
#:       `t` rises to **0.5**.
#:
#: Take (b), 0.5, for a reason (a) does not account for: the tolerated
#: displacement is not all head motion. A share of it is detector bbox jitter,
#: and **jitter does not shrink when the tick does**. Scaling the whole budget
#: by the tick rate implicitly scales the jitter allowance too, which
#: over-tightens. 0.5 preserves exactly the physical head speed the deployed
#: system tolerated (0.667 s per 250 ms = 0.333 s per 125 ms, the same
#: 2.7 bbox-sides per second) while still satisfying the stale reason with
#: room to spare, and it leaves a third of a bbox side of jitter budget, which
#: is an order of magnitude more than SCRFD's centre noise.
#:
#: AND THE COST OF BEING WRONG IS ASYMMETRIC AND SMALL. Too strict forks a
#: track; the fork is re-joined by the embedding merge (cos >= 0.5, <= 120 s)
#: and, since 2026-07-05, costs no wake at all, because the wake is keyed on
#: the anonymous person and not the track id (section 5). Too lenient hands one
#: person's track to another person's face, which is the failure section 4
#: calls out by name. The strictly-tighter direction is the safe one.
IOU_MATCH = 0.5

#: **CARRIED AT 0.2, AND THE FACT THAT IT IS NOT `IOU_MATCH` IS THE POINT.**
#: rules 4, "Phase 2, graveyard resurrection" (`presence.py:321`, `324`,
#: `1407-1441`): "dead `< 30 s`, IoU `>= 0.2` on the last bbox".
#:
#: The rules file shows one number, 0.2, in two rows, and the single reason it
#: records for it -- "lenient enough to tolerate head motion **between ticks**"
#: -- describes only Phase 1. Phase 2 compares a detection against a bbox that
#: may be **thirty seconds old**, and thirty seconds is thirty seconds whether
#: the tick is 4 Hz or 8 Hz. The re-derivation above has no purchase on it, so
#: applying `IOU_MATCH`'s new 0.5 here would have been a port of the arithmetic
#: into a place its premise does not reach -- and a strictly harmful one: it
#: would refuse to resurrect a person who stepped out and came back a pace to
#: the left, forcing a fresh track and a fresh `person.enter`.
#: Splitting the constant is the honest reading of caveat 9.
RESURRECT_IOU = 0.2

#: rules 4, "Phase 2": dead `< 30 s`. CARRY. Its recorded reason is the one
#: `persistence.PERSON_TTL_S` is re-derived against: "Resurrection (30s bbox /
#: 300s identity) still covers legitimate brief absences".
RESURRECT_WINDOW_S = 30.0

#: rules 4, "Phase 2": a `known` dead track also needs cos `>= 0.40`, because
#: "a DIFFERENT person standing where a known track died must NOT inherit its
#: identity history". CARRY.
RESURRECT_MIN_COS = 0.40

#: rules 4, "Phase 3, new tracks with NMS" (`presence.py:359`, `1464-1519`):
#: an unmatched detection overlapping a **matched** live track at IoU `> 0.4`
#: is dropped; overlapping an **unmatched** one is absorbed into it. CARRY.
#: "SCRFD emitted TWO boxes for one face this tick (a split detection)".
NEW_TRACK_NMS_IOU = 0.4

#: rules 4, "Phase 4, ageing" (`presence.py:294-303`, `1523-1542`):
#: `misses > TRACK_TTL_MISSES` (`4.0 s` -> 16 ticks) moves the track to the
#: graveyard. CARRY **as seconds** -- the row itself gives the seconds and
#: derives the tick count from them; at 8 Hz the same 4.0 s is 32 ticks.
#: "Shorter = orphan tracks from robot-head pans ... die faster".
TRACK_TTL_S = 4.0

#: rules 4, "Graveyard purge" (`presence.py:1347-1355`): after
#: `max(30, 300) s`. CARRY, and expressed as the max of the two windows it
#: exists to outlive rather than as a literal 300.
IDENTITY_MERGE_WINDOW_S = 300.0
GRAVEYARD_PURGE_S = max(RESURRECT_WINDOW_S, IDENTITY_MERGE_WINDOW_S)

#: rules 4, "Embedding merge" (`presence.py:343-344`, `1582-1684`): cos
#: `>= 0.5` into an **orphan** live track (`misses > 0`) or a dead track
#: `< 120 s` old. CARRY, both numbers.
EMBEDDING_MERGE_THRESHOLD = 0.5
EMBEDDING_MERGE_GRAVEYARD_S = 120.0

#: rules 4, "Velocity prediction" (`presence.py:1219-1260`): mean velocity over
#: the last `<= 3` deltas, offset "capped at one bbox short-side to avoid
#: runaway extrapolation", w/h held. CARRY.
VELOCITY_MAX_DELTAS = 3


# ======================================================================
# geometry
# ======================================================================


def iou(a: Sequence[float], b: Sequence[float]) -> float:
    """Intersection over union of two `(x1, y1, x2, y2)` boxes."""
    ax1, ay1, ax2, ay2 = a
    bx1, by1, bx2, by2 = b
    ix1, iy1 = max(ax1, bx1), max(ay1, by1)
    ix2, iy2 = min(ax2, bx2), min(ay2, by2)
    iw, ih = max(0.0, ix2 - ix1), max(0.0, iy2 - iy1)
    inter = iw * ih
    if inter <= 0.0:
        return 0.0
    area_a = max(0.0, ax2 - ax1) * max(0.0, ay2 - ay1)
    area_b = max(0.0, bx2 - bx1) * max(0.0, by2 - by1)
    union = area_a + area_b - inter
    return 0.0 if union <= 0.0 else inter / union


def cosine(a: Any, b: Any) -> float:
    """Cosine of two embeddings. A dot product when both are unit vectors,
    which `embed_faces.l2_normalise` guarantees (rules 11: "512-d
    L2-normalized"); normalised defensively so a caller that hands over a raw
    vector gets a cosine and not a magnitude."""
    if a is None or b is None:
        return 0.0
    import numpy as np

    x = np.asarray(a, dtype=np.float32).reshape(-1)
    y = np.asarray(b, dtype=np.float32).reshape(-1)
    nx, ny = float(np.linalg.norm(x)), float(np.linalg.norm(y))
    if nx <= 1e-12 or ny <= 1e-12:
        return 0.0
    return float(np.dot(x, y) / (nx * ny))


def displacement_for_iou(t: float) -> float:
    """The centre offset, in bbox short sides, that an IoU threshold tolerates.

    `IoU = (s - d) / (s + d)` for equal boxes, so `d/s = (1 - t) / (1 + t)`.
    Exported because it is the arithmetic `IOU_MATCH`'s re-derivation rests on
    and `tests/rules/test_perception_tracker.py` checks it rather than trusting
    the comment.
    """
    return (1.0 - t) / (1.0 + t)


# ======================================================================
# camera motion -- the re-derive, and the seam
# ======================================================================


class CameraMotion(Protocol):
    """How far the whole image moved since the last tick, in decoded pixels."""

    name: str

    def shift(self, now: float) -> tuple[float, float]: ...


@dataclass
class NoCameraMotion:
    """**The re-derivation of section 4's last row: it becomes identity.**

    rules 4, "Camera-motion compensation" (`presence.py:209-215`,
    `3204-3282`): "sparse 50-point LK (`winSize 21`, 3 levels), points inside
    track bboxes +10 % masked, median vector, applied when `|dx|+|dy| >= 1.0
    px` to live and dead bboxes, centres and landmarks", port note
    "**re-derive: the plan's head pose comes from the body, and the frame is
    decoded once**".

    BOTH HALVES OF THAT PORT NOTE COME BACK NEGATIVE ON THIS SLICE.

      * *The plan's head pose comes from the body* -- and it does not, yet.
        rules 12: "There is no gaze frame in `docs/contracts/body-protocol-v1.md`
        ... none carrying a face or a head target".
        `docs/contracts/proposals/gaze-frame-v2.md` is a proposal, and the
        brief puts gaze out of scope. There is no pose to compensate with.
      * *The frame is decoded once* -- and nothing keeps the previous one.
        `ingest_head` decodes into a single-slot `FrameSlot`; an LK estimate
        would need the previous frame retained, a grayscale conversion of both,
        and 50 tracked points inside a 97 ms budget that Part C has yet to
        measure with people in it. That is a cost with no measurement behind
        it and no consumer that needs it (below).

    SO THE COMPENSATION IS ZERO, AND WHAT THAT COSTS IS SMALL AND KNOWN.
    Section 4 records the failure the LK pass prevents: "an orphan track at the
    user's *previous* position can't IoU-match ... a fresh track gets forked
    (and absorbed later by embedding-merge -- **but the brief fork still costs
    a wake cycle**)" (`presence.py:200-208`). Read the parenthesis: the
    mechanism that repairs the fork already exists here (the embedding merge,
    cos >= 0.5 within 120 s, carried), and the cost the sentence complains
    about -- the wake -- **was removed by a later change that this slice also
    carries.** Section 5, 2026-07-05: the anonymous ledger is keyed on
    embeddings and "track ids appear nowhere in it", and the wake fires once
    per *person*, not per track. A forked track re-joins the same pid and fires
    no second wake.

    What is left of the cost, stated plainly: during a head pan, tracks fork
    and re-merge; `person.enter` is protected by the 3.0 s enter hold and the
    re-enter path (section 5), and `n_present` can read high for a fraction of
    a second before the merge lands. That is the price of one viewpoint.

    A SECOND CONSUMER THAT LOSES SOMETHING, RECORDED BY B.1 AND SETTLED HERE.
    `pixel_scale.MIN_BBOX_MOTION_PX`'s docstring: "The bar only separates a
    real head from a picture of one while the CAMERA is still ... that
    re-derivation is **Part B.2's**". It is: with no compensation, a head pan
    moves every bbox and validates motion that is really the camera's. The
    direction is safe -- it *admits* a track (and only ever promotes
    `identifying` to `unknown_stable`), never drops one -- and a picture on a
    wall that is validated this way still votes `None` forever and never
    becomes a person. Left as-is, deliberately.

    THE SEAM. Swap this object for one whose `shift()` reads a head-pose delta
    (when a gaze frame is frozen) or an LK estimate (when the tick has room and
    the previous frame is retained). `TrackManager` applies whatever it
    returns, under the same `>= VIEWPOINT_SHIFT_PX` gate, to live and dead
    bboxes, centres and landmarks -- and that gate's threshold is already
    re-derived for the decoded frame in `persistence.VIEWPOINT_SHIFT_PX`
    (0.833 px, from 1.0 px at 2304 wide).

    **THE SEAM IS FILLED, AND THIS CLASS IS STILL THE FALLBACK.** Task 38 Part
    E.2: `body_pose.HeadPoseMotion` is the head-pose-delta estimator the
    paragraph above describes, and nothing in this file changed to accept it.
    This class remains what a tracker gets with no `PoseReader`, and
    `HeadPoseMotion` degrades INTO it -- returning `(0.0, 0.0)` and counting
    `skipped_no_pose` -- whenever the pose is missing or older than
    `body_pose.POSE_STALE_S`, which is every tick of every run against a body
    that is not reporting. So this docstring's account of what one viewpoint
    costs is still the live description of those runs and is not history.
    """

    name: str = "none"

    def shift(self, now: float) -> tuple[float, float]:  # noqa: ARG002
        return (0.0, 0.0)

    def describe(self) -> dict[str, Any]:
        return {
            "estimator": self.name,
            "applied_at_px": round(VIEWPOINT_SHIFT_PX, 4),
            "why": ("no head pose in body protocol v1 (rules 12) and no previous "
                    "frame retained (the frame is decoded once); the fork this "
                    "would prevent is repaired by the embedding merge and costs "
                    "no wake, because the wake is keyed on the person (rules 5)"),
        }


# ======================================================================
# TASK 227 STEP 3 ACT ONE -- the published yaw-ratio tally
# ======================================================================


#: The bucket names, in the order `YAW_DIST_EDGES` defines, declared here and
#: MIRRORED in `row_keys.YAW_BUCKET_KEYS`, which the row-keys round trip holds
#: equal. The spellings carry the edge values so a reader of a `tick_summary`
#: row needs neither this file nor the threshold table to know what the band
#: is: `le_020` is "at or below 0.20".
YAW_BUCKET_NAMES: tuple[str, ...] = (
    "le_020", "le_025", "le_030", "le_035", "le_047", "gt_047")


class YawTally:
    """A bounded tally of DECISION-WINDOW yaw medians, with its own median.

    WHAT IT TALLIES, AND WHY THAT IS THE ONE QUANTITY. Every value added here
    is a reading of the SAME number the threshold acts on: the median yaw ratio
    over `ATTENTION_WINDOW_S` that `Track._update_attention` compares against
    `ATTENTION_YAW_MAX` (or the hysteresis bar). It is NOT the per-frame ratio
    and NOT a per-episode average of anything else, so a threshold table built
    from the buckets or the median reads straight off the live comparison with
    no second definition of "attentive" anywhere.

    WHY A COUNTER AND NOT A LIST. A not-attentive state can hold for hours at
    the 8 Hz tick, and a list of samples on a long-lived entity grows without
    bound inside a live unit. Keying on `round(ratio, 3)` bounds the key space
    at `YAW_TALLY_CAP / YAW_TALLY_STEP` + 1 whatever the duration, and the
    median is still EXACT to a thousandth -- twenty times finer than the
    coarsest step in the threshold table this exists to make measurable.

    ABSENT IS NOT ZERO, AND THAT IS THE WHOLE POINT OF `median()` RETURNING
    `None`. A perfectly frontal head reads 0.0, which is a legitimate
    measurement; nothing added at all is ABSENT. A `median()` that returned 0.0
    for an empty tally would make the two identical on every published surface,
    which is the getattr-default fault with a different spelling. `n` is the
    denominator a reader checks: `n == 0` exactly when `median()` is `None`.
    """

    __slots__ = ("counts", "n")

    def __init__(self) -> None:
        self.counts: dict[float, int] = {}
        self.n = 0

    def add(self, ratio: float) -> None:
        """One decision-window median. A NaN or an infinity is not a reading
        and is refused: `Track.yaw_ratio` defaults to `inf` and
        `_update_attention` already keeps non-finite ratios out of `yaws`, so
        this only ever fires on a caller that has stopped doing that."""
        r = float(ratio)
        if r != r or r in (float("inf"), float("-inf")):
            return
        key = round(min(max(r, 0.0), YAW_TALLY_CAP), 3)
        self.counts[key] = self.counts.get(key, 0) + 1
        self.n += 1

    def median(self) -> float | None:
        """The exact-to-`YAW_TALLY_STEP` median, or `None` for ABSENT.

        The lower of the two middle keys on an even count, not their mean: the
        value published must be one the threshold could have compared, and the
        mean of two tallied keys is not necessarily a reading that happened.
        """
        if self.n == 0:
            return None
        target = self.n // 2 if self.n % 2 else self.n // 2 - 1
        seen = 0
        for key in sorted(self.counts):
            seen += self.counts[key]
            if seen > target:
                return key
        # Unreachable while `n` equals the sum of the counts; a tally that
        # disagrees with itself returns ABSENT rather than a wrong number.
        return None  # pragma: no cover

    def buckets(self) -> dict[str, int]:
        """The counts per `YAW_DIST_EDGES` band, every band present at zero.

        Every band is always a key, so a reader can tell "no reading landed in
        this band" from "this band is not published": a band missing from the
        dict would be the absent-against-zero fault one level down from
        `median()`'s own.
        """
        out = {name: 0 for name in YAW_BUCKET_NAMES}
        for key, count in self.counts.items():
            out[YAW_BUCKET_NAMES[_yaw_band(key)]] += count
        return out

    def reset(self) -> None:
        self.counts = {}
        self.n = 0


def _yaw_band(ratio: float) -> int:
    """The index into `YAW_BUCKET_NAMES` for one ratio. `<=` on each edge, so
    a ratio exactly AT a threshold falls on the attentive side of it, which is
    what `median <= bar` at `Track._update_attention` does."""
    for i, edge in enumerate(YAW_DIST_EDGES):
        if ratio <= edge:
            return i
    return len(YAW_DIST_EDGES)


# ======================================================================
# the track
# ======================================================================


@dataclass
class Vote:
    ts: float
    label: str | None
    cos: float


@dataclass
class Track:
    """One face followed across ticks, and everything section 2 votes on."""

    track_id: str
    bbox: tuple[float, float, float, float]
    first_seen: float
    last_seen: float
    score: float = 0.0
    landmarks: Any = None
    yaw_ratio: float = float("inf")
    eye_roll_deg: float = 0.0
    embedding: Any = None
    last_embedded: float = 0.0
    #: The sharpness of the tile `embedding` came from
    #: (`faces_stage.tile_sharpness`), carried beside it so the anonymous
    #: ledger can record it on the prototype it banks. Task 32 Part A.2. It
    #: votes on nothing and gates nothing here.
    quality: float | None = None
    status: str = STATUS_IDENTIFYING
    label: str | None = None
    confidence: float = 0.0
    #: TASK 112 C.13: THE REST OF THE WINDOW THAT DECIDED, kept because
    #: `confidence` alone is one number out of four and a resolution carried no
    #: evidence at all.
    #:
    #: `confidence` is `best_mean` -- the mean cosine of the votes for the
    #: winning label -- and the status machine also computes the vote COUNT and
    #: the AGREEMENT (`best_share`, the winner's share of the window) and then
    #: throws both away. A reader of `person.identity_resolved` could not tell
    #: three confident votes from three votes out of eleven at the same mean,
    #: and those are different claims about whether Ryan was in the room.
    #:
    #: All four are written in the SAME place from the SAME window, so a row
    #: carrying them cannot pair a mean from one tick with a share from another
    #: -- the `runs`-row fault ("a row that summarises several calls is read for
    #: which call wrote each column") designed out rather than warned about.
    #: They mirror `confidence`'s convention and go to zero with no label.
    vote_n: int = 0
    vote_total: int = 0
    agreement: float = 0.0
    #: The gallery's own numbers for the last frame that voted, from the `Match`
    #: the vote was derived from. The tracker reads `det.match.label` and
    #: `.score` and drops the Match, so without these the event can carry the
    #: window's view and not the matcher's -- and `gap` is the one that answers
    #: "was this a close call", which is the question `MATCH_THRESHOLD` needs.
    #: `None` until a frame with an embedding has voted.
    last_match_score: float | None = None
    last_match_gap: float | None = None
    #: TASK 237: THE SAME TWO NUMBERS FOR THE FRAME WHERE THE VOTE LOST.
    #:
    #: `last_match_score` is `None` whenever no label came back, by the line
    #: below in `vote` -- and the docstring there says why the vote still
    #: counts: "a `None` here means 'embedded, and the gallery did not name
    #: it', which is a real vote and the one unknown-stable counts". The vote
    #: survived and only the NUMBER was thrown away, which is why the night of
    #: results 231 -- 26 min 52 s following Ryan as `anon:` -- left no score
    #: anywhere: every tick voted, every vote counted, and not one recorded
    #: how close the gallery came.
    #:
    #: These two are that number. `last_match_below` is the best top-K mean
    #: that did not clear `gallery.MATCH_THRESHOLD`; `last_match_below_gap` is
    #: its distance to the next LABEL, `None` for a one-label gallery and
    #: never 0.0, which is a dead heat between two refused banks.
    #:
    #: EXACTLY ONE OF THE TWO PAIRS IS FILLED PER VOTED FRAME, which is what
    #: makes a row carrying all four readable: a winner has
    #: `last_match_score` and no `last_match_below`, a loser has
    #: `last_match_below` and no `last_match_score`, and a loser against an
    #: empty or unscorable gallery has neither -- ABSENT, not a zero.
    #:
    #: No label, no key, no pid of the bank that nearly won: brief 237's
    #: privacy requirement, which is why this is two floats and not a Match.
    last_match_below: float | None = None
    last_match_below_gap: float | None = None
    misses: int = 0
    sightings: int = 1
    motion_validated: bool = False
    attentive: bool = False
    #: TASK 227 STEP 3 ACT ONE: THE DECISION-WINDOW MEDIAN THIS TICK'S
    #: COMPARISON ACTED ON, stashed so it can be published. Before this task
    #: the number `ATTENTION_YAW_MAX` is a threshold on was a local in
    #: `_update_attention` and reached no surface at all -- not the
    #: `person.attentive_flip` row, not a perception ledger row, not
    #: `room_now`, not the scene, not `/health`, not `faces.json` -- so the
    #: cone could not be re-cut at a tighter value and a live sample had
    #: nothing to sample (brief 227 step 3, gx10-1's read).
    #:
    #: `None` MEANS NOT COMPUTED THIS TICK, which is a different fact from a
    #: perfectly frontal head's 0.0: `_update_attention` returns early below
    #: `ATTENTION_MIN_SAMPLES` yaws and leaves the flag as it was, and that is
    #: the state this `None` records. It is set to `None` at the top of every
    #: `_update_attention` so a stale median from an earlier tick can never be
    #: published as this tick's reading.
    yaw_median: float | None = None
    #: TASK 227 STEP 3 ACT TWO: WHEN THE MEDIAN FIRST ROSE PAST THE
    #: HYSTERESIS BAR while the flag was attentive, in the TRACKER's clock (the
    #: `now` the tick hands `update`, never a fresh `time.monotonic()`).
    #: `None` whenever the newest reading is attentive, or whenever the flag is
    #: not attentive -- there is no away period to time in either case.
    #: `ATTENTION_AWAY_MIN_S` is measured from this.
    attention_away_since: float | None = None
    pid: str | None = None
    #: TASK 35 PART B.1. `pid` is the anonymous ledger's answer, and before the
    #: mint that answer is a PROVISIONAL cluster id -- the same string the pid
    #: will be, by rules 5's design ("the provisional id becomes the pid"), so
    #: the string itself cannot say which side of the mint it is on. This flag
    #: does, and it is set in exactly one place: `people.PersonsStage`, which
    #: is the only object that holds both the tracker and the ledger.
    #:
    #: `people.PeopleModel` will not open an `entities` row for an anonymous
    #: track without it -- "a track becomes a person on the same evidence the
    #: ledger needs to mint it" -- so the default is False: nothing has
    #: attested to this track, and nothing may be admitted on no evidence.
    pid_minted: bool = False
    dead_at: float | None = None
    became_known_at: float | None = None
    #: TASK 36 PART H.1: the label this track last held as `known`, and the
    #: moment it stopped holding it. Together they are the whole of the
    #: uncertain state: `was_known_as` says there is an identity to be
    #: uncertain ABOUT (a track that was never known has none and can never go
    #: uncertain), and `identity_lost_at` is stamped once, when the vote lets
    #: go, so a reader of the row can see how long this has been true.
    #:
    #: `identity_lost_at` is NOT what the linger is measured from -- see
    #: `in_identity_linger`, which measures the track's death. Being unmatched
    #: for ten minutes while sitting in front of the camera is the case this
    #: part exists for; it must not expire.
    was_known_as: str | None = None
    identity_lost_at: float | None = None
    votes: deque[Vote] = field(default_factory=deque)
    yaws: deque[tuple[float, float]] = field(default_factory=deque)
    centres: deque[tuple[float, float, float]] = field(default_factory=deque)
    deltas: deque[tuple[float, float, float]] = field(default_factory=deque)
    #: TASK 35 PART C'S CORRECTION TO PART B: one timestamp per DETECTION that
    #: landed on this track, pruned to `WINDOW_SECONDS` with everything else.
    #:
    #: This is the PRESENCE counter. `people.PeopleModel.admitted` counts the
    #: entries inside `persons.MINT_WINDOW_S` and admits at
    #: `persons.MINT_FRAMES` -- the same floor the anonymous ledger applies to
    #: EMBEDDINGS to mint a pid, applied here to detections. "Consistent" means
    #: the same thing on both sides: the ledger's hits are consistent because
    #: they cluster above `ANON_THETA_PRE`, and these are consistent because
    #: rules 4's association put them on one track. Two counters, one constant,
    #: two questions -- is somebody there, and who are they.
    #:
    #: Not `sightings` (a lifetime total, never pruned, so a face seen twice an
    #: hour apart would reach eight in a day) and not `centres` (rules 2's
    #: motion history, which exists to answer a different question and whose
    #: window is free to change).
    seen_at: deque[float] = field(default_factory=deque)
    merged_from: list[str] = field(default_factory=list)

    # ---- geometry -----------------------------------------------------

    @property
    def centre(self) -> tuple[float, float]:
        x1, y1, x2, y2 = self.bbox
        return ((x1 + x2) / 2.0, (y1 + y2) / 2.0)

    @property
    def short_side(self) -> float:
        x1, y1, x2, y2 = self.bbox
        return min(x2 - x1, y2 - y1)

    def age_s(self, now: float) -> float:
        return now - self.first_seen

    def in_identity_linger(self, now: float) -> bool:
        """TASK 36 PART H.1: is this track still carrying an identity it has
        lost the match for?

        THE LINGER MEASURES ABSENCE, NOT UNRECOGNISABILITY, and the two clauses
        below are that sentence:

          * **alive** -- `dead_at is None` -- and the answer is True for as
            long as the track lives, with no clock at all. A continuously
            detected track is not absent from anything. Twenty seconds of hand
            over the face and twenty minutes of it are the same case, and the
            twenty-minute one is the one that was breaking (results 36, "the
            crops answered the drift": four re-mints in one hour).
          * **dead** -- and `IDENTITY_LINGER_S` runs from `dead_at`, which is
            the moment rules 4's Phase 4 gave up on it.

        WHAT THE 600 s CAN AND CANNOT REACH, SAID HERE SO NOBODY READS MORE
        INTO IT. A dead track is purged from the graveyard at
        `GRAVEYARD_PURGE_S` (300 s), so nothing can ask this question of a
        track that died more than five minutes ago -- the object is gone. The
        dead branch therefore governs the window from 0 to 300 s, and the 600 s
        is the looser of the two bounds in every case this slice can build.
        It is written as the rule anyway, and not as 300, because it is rules
        6's constant and because the graveyard's horizon is rules 4's business
        and free to change.

        AND THE LINGER IS NEVER INHERITED ACROSS A TRACK. It lives on this
        object and dies with it. rules 4 is explicit that "a DIFFERENT person
        standing where a known track died must NOT inherit its identity
        history", so a fresh face at a fresh bbox is a stranger the instant the
        old track is gone, whatever the clock says.
        """
        # NOT "was ever known" -- "was known and is not now". `recompute`
        # stamps `identity_lost_at` when the vote lets go and clears it the
        # moment the vote names the track again, so a person who is being
        # recognised RIGHT NOW has no linger to be in and takes the ordinary
        # path through the ledger: matched, absorbed, banked. Without this
        # clause the rule applies to every known track, the ledger short-
        # circuits on every observation of a named person, and nobody ever
        # banks a prototype again -- which is the "too widely" direction, and
        # `test_the_tracker_publishes_the_linger_gauge_at_the_ticks_own_clock`
        # is the check that caught it.
        if self.was_known_as is None or self.identity_lost_at is None:
            return False
        if self.dead_at is None:
            return True
        return (now - self.dead_at) <= IDENTITY_LINGER_S

    def carried_identity(self, now: float) -> str | None:
        """TASK 36 PART H.5: whose face this track is evidence of, right now.

        THE NAME, NOT THE STATUS WORD, AND THAT IS THE WHOLE POINT OF THE
        METHOD. Two facts about this track answer the same question:

          * it is voting a label this tick (`known`), or
          * it was, and the vote has let go of it while the track went on being
            followed (`in_identity_linger`).

        Either way the honest sentence is the same -- *we know whose face this
        is and we are looking at it* -- and every rule that wants that sentence
        should ask for it once, here, instead of re-deriving it from a status
        string. `people.PeopleModel.tick` stamps `identity_last_seen` from it
        (H.5) and `people.PersonsStage.update_stage` decides `identity_pid`
        from it (H.2); before this method those were two spellings of one idea
        in two files, which is the shape CLAUDE.md's constant rule exists to
        stop.

        It says nothing about whether the track is being DETECTED this tick --
        that is `misses == 0`, and it is the caller's guard, kept where it
        already is (`PeopleModel.tick`'s sighting loop) so a frozen camera
        still ages everybody out (caveat 8).
        """
        if self.status == STATUS_KNOWN and self.label:
            return self.label
        if self.in_identity_linger(now):
            return self.was_known_as
        return None

    def detections_in(self, now: float, window_s: float) -> int:
        """How many detections landed on this track in the last `window_s`.

        Task 35 Part C's correction: the PRESENCE side of the one floor. The
        window must be no longer than `WINDOW_SECONDS`, which is where
        `_prune` cuts the history off; `persons.MINT_WINDOW_S` (5.0 s) is half
        of it. A track that is not being detected simply stops adding to it,
        so the count decays on its own and nothing has to reset it.
        """
        cutoff = now - float(window_s)
        return sum(1 for t in self.seen_at if t >= cutoff)

    def predict(self, now: float) -> tuple[float, float, float, float]:
        """rules 4, "Velocity prediction": mean velocity over the last <= 3
        deltas, offset capped at one bbox short side, width and height held.

        The deltas are stored **per second**, not per tick, so the prediction
        is the same physical extrapolation at 4 Hz and at 8 Hz; the cap is the
        carried one and does the rest ("to avoid runaway extrapolation").
        """
        if not self.deltas:
            return self.bbox
        dt = max(0.0, now - self.last_seen)
        if dt <= 0.0:
            return self.bbox
        vx = statistics.fmean(d[0] for d in self.deltas)
        vy = statistics.fmean(d[1] for d in self.deltas)
        ox, oy = vx * dt, vy * dt
        cap = self.short_side
        mag = math.hypot(ox, oy)
        if cap > 0 and mag > cap:
            ox, oy = ox * cap / mag, oy * cap / mag
        x1, y1, x2, y2 = self.bbox
        return (x1 + ox, y1 + oy, x2 + ox, y2 + oy)

    def translate(self, dx: float, dy: float) -> None:
        """Apply a camera-motion shift to the bbox, the centre history and the
        landmarks (rules 4's last row). Never called while `NoCameraMotion` is
        the estimator; here so the seam is a swap and not an edit."""
        x1, y1, x2, y2 = self.bbox
        self.bbox = (x1 + dx, y1 + dy, x2 + dx, y2 + dy)
        self.centres = deque((t, cx + dx, cy + dy) for t, cx, cy in self.centres)
        if self.landmarks is not None:
            import numpy as np

            self.landmarks = np.asarray(self.landmarks, dtype=np.float32) + (dx, dy)

    # ---- observation --------------------------------------------------

    def observe(self, *, bbox, landmarks, score, yaw_ratio, eye_roll_deg,
                now: float) -> None:
        """A detection landed on this track this tick."""
        cx0, cy0 = self.centre
        dt = now - self.last_seen
        if dt > 1e-6:
            ncx, ncy = ((bbox[0] + bbox[2]) / 2.0, (bbox[1] + bbox[3]) / 2.0)
            self.deltas.append(((ncx - cx0) / dt, (ncy - cy0) / dt, now))
            while len(self.deltas) > VELOCITY_MAX_DELTAS:
                self.deltas.popleft()
        self.bbox = tuple(float(v) for v in bbox)  # type: ignore[assignment]
        self.landmarks = landmarks
        self.score = float(score)
        self.yaw_ratio = float(yaw_ratio)
        self.eye_roll_deg = float(eye_roll_deg)
        self.last_seen = now
        self.misses = 0
        self.sightings += 1
        self.seen_at.append(now)
        cx, cy = self.centre
        self.centres.append((now, cx, cy))
        if math.isfinite(yaw_ratio):
            self.yaws.append((now, float(yaw_ratio)))

    def vote(self, label: str | None, cos: float, now: float,
             *, gap: float | None = None,
             below: float | None = None,
             below_gap: float | None = None) -> None:
        """One identity observation.

        rules 2, "Inline embed failure" (`presence.py:2771-2775`, `2819`):
        `embed_ok=False` skips `update_obs` **entirely** so no `None` vote is
        injected -- "no None injection that could flip a known track to
        unknown_stable". The caller honours that by not calling this at all
        when the face was not embedded (a profile past the yaw gate, a failed
        embed); a `None` here means "embedded, and the gallery did not name
        it", which is a real vote and the one unknown-stable counts.
        """
        self.votes.append(Vote(ts=now, label=label, cos=float(cos)))
        #: The matcher's own view of THIS frame, kept for the resolution event.
        #: `cos` is the Match's `score` where there was a Match, so this is that
        #: number under its own name, plus the gap the caller reads off the Match.
        self.last_match_score = float(cos) if label is not None else None
        self.last_match_gap = gap
        #: TASK 237: AND THE LOSING FRAME'S NUMBER, which until now was the
        #: half of this statement that did not exist. Both default to `None`,
        #: so a caller that passes neither (a unit test predating this task, a
        #: replay) leaves both ABSENT rather than zero -- and absent is exactly
        #: the reading the whole night of results 231 produced, which is what
        #: `tests/rules/test_perception_losing_vote.py` reverse-applies to.
        #:
        #: NOT conditioned on `label is None`. The gallery decides which pair
        #: it filled (`MatchOutcome`: `best_below` is populated only on a
        #: losing vote) and this stores what it was handed. A second condition
        #: here would be this module re-deciding a question the matcher has
        #: already answered, and the two could then disagree.
        self.last_match_below = below
        self.last_match_below_gap = below_gap

    # ---- the state machine --------------------------------------------

    def _prune(self, now: float) -> None:
        cutoff = now - WINDOW_SECONDS
        while self.votes and self.votes[0].ts < cutoff:
            self.votes.popleft()
        while self.centres and self.centres[0][0] < cutoff:
            self.centres.popleft()
        while self.seen_at and self.seen_at[0] < cutoff:
            self.seen_at.popleft()
        acut = now - ATTENTION_WINDOW_S
        while self.yaws and self.yaws[0][0] < acut:
            self.yaws.popleft()

    def _update_motion(self) -> None:
        """rules 2, "`MIN_BBOX_MOTION_PX`": range of the bbox centre over the
        window, `>= 4` samples, **once set stays set** ("a real person who
        later sits very still is still a real person"). The pixel value is
        `pixel_scale.MIN_BBOX_MOTION_PX`, re-derived for the 1920x1080 decoded
        frame in Part B.1 -- **not re-derived again here** (brief B.2)."""
        if self.motion_validated or len(self.centres) < MIN_BBOX_MOTION_SAMPLES:
            return
        xs = [c[1] for c in self.centres]
        ys = [c[2] for c in self.centres]
        spread = max(max(xs) - min(xs), max(ys) - min(ys))
        if spread >= MIN_BBOX_MOTION_PX:
            self.motion_validated = True

    def _update_attention(self, now: float) -> bool:
        """rules 3: the **median** yaw ratio over the window, with hysteresis,
        and TASK 227 ACT TWO's minimum away-time on the falling edge.
        Returns True if the flag flipped (the `person.attentive_flip` event).

        `now` IS THE TRACKER'S CLOCK, handed down from `TrackManager.update`,
        which the tick calls with its own reading. Nothing here reads a clock,
        so `attention_away_since` and the `now - attention_away_since` the
        debounce turns on are in the same domain as `last_seen`, the yaw
        window's own stamps and the `prior_s` `people.py` writes from them.

        THE TWO KNOBS COMPOSE AND NEITHER IS REDUNDANT. `ATTENTION_YAW_HYST`
        decides WHICH READINGS COUNT AS AWAY AT ALL: while the flag is
        attentive the bar is the wide one, so a median between 0.35 and 0.47
        is not an away reading and starts no timer. `ATTENTION_AWAY_MIN_S`
        then decides HOW LONG such a reading must persist before the episode
        ends. Removing the angle hysteresis would start the timer on every
        wobble past 0.35; removing the time debounce ends an episode on the
        first 1.5 s window past 0.47, which is what 31 measured episodes with
        four under two seconds and one at 0.89 s are the evidence against.

        WHAT THE HOLD COSTS, SAID AT THE SITE. The flag -- and so
        `roster[].attentive`, `faces.json.attentive`, `gaze`'s attentive pool
        and `persons.bank_is_open`'s second arm -- now reads attentive for up
        to `ATTENTION_AWAY_MIN_S` after he has looked away, and the published
        `prior_s` of the episode is inflated by however much of the debounce
        elapsed before the drop. Every one of those consumers is widened, not
        narrowed, by the hold, which is the safe direction for each: the head
        keeps aiming at the person it was aiming at, and the banking gate's
        other arm is a 20 s dwell. It is the honest consequence of "a drop and
        a return inside the debounce is the same episode", and the reason the
        row carries `ATTENTIVE_FLIP_SCHEMA`.

        NO READING IS NOT AN ATTENTIVE READING. Below
        `ATTENTION_MIN_SAMPLES` this returns early and the away timer keeps
        running on a clock it is not re-anchored against, so a face lost
        mid-away still ends its episode on time. That is deliberate: the timer
        measures "how long since the last attentive reading", and crediting a
        detection gap to the away side errs toward RELEASING the flag rather
        than holding it on no evidence. A track with no detections at all dies
        at `TRACK_TTL_S` 4 s, well inside the debounce, and its flag is then
        nobody's reading.
        """
        self.yaw_median = None
        if len(self.yaws) < ATTENTION_MIN_SAMPLES:
            return False
        median = statistics.median(y for _, y in self.yaws)
        self.yaw_median = median
        bar = ATTENTION_YAW_MAX + ATTENTION_YAW_HYST if self.attentive else ATTENTION_YAW_MAX
        reads_attentive = median <= bar
        if reads_attentive or not self.attentive:
            #: An attentive reading cancels any away period outright, and
            #: while the flag is already not attentive there is nothing to
            #: debounce -- the RISING edge is unchanged by this task, because
            #: discounting a short look is the ramp's job (227 step 2) and not
            #: this knob's.
            self.attention_away_since = None
            now_attentive = reads_attentive
        else:
            if self.attention_away_since is None:
                self.attention_away_since = now
            #: WRITTEN SO THAT `ATTENTION_AWAY_MIN_S = 0.0` IS EXACTLY THE
            #: PRE-227 BEHAVIOUR, which is what makes the replay arm's BEFORE
            #: and AFTER one measurement on one tree: on the first above-bar
            #: tick the elapsed is 0.0, so `0.0 < 0.0` is False and the flag
            #: drops that tick, as `median <= bar` alone used to. An earlier
            #: cut set the anchor and returned True unconditionally on that
            #: first tick, which held the flag one tick longer at every value
            #: including zero and would have made the BEFORE arm a third
            #: behaviour belonging to neither side.
            now_attentive = (now - self.attention_away_since) < ATTENTION_AWAY_MIN_S
            if not now_attentive:
                self.attention_away_since = None
        flipped = now_attentive != self.attentive
        self.attentive = now_attentive
        return flipped

    def attention_reading_counts(self) -> bool:
        """Is this tick's `yaw_median` a reading OF THE PUBLISHED STATE?

        TASK 227, FOUND BY ACT ONE'S OWN TEST BEFORE IT SHIPPED. While act
        two holds the flag attentive through a short away period, the medians
        arriving are ABOVE the bar: they are readings the flag is deliberately
        ignoring, not readings of the look. Crediting them to the episode's own
        median corrupts the one figure act one exists to publish -- measured on
        the fixture that caught it, a 6 s look followed by a sustained
        look-away published a per-episode median of 0.8 (the away value)
        instead of 0.1 (the look), because the 10 s debounce contributed twice
        as many ticks to the episode's tally as the look itself did.
        `prior_yaw_median` would then have been a figure about the debounce,
        and Ryan's threshold table would have been cut on it.

        So the tally takes only the ticks where the reading and the published
        state agree. Under today's two knobs that set is exactly "not inside
        an away hold", which is what this reads -- and it is the writer's own
        field for it, never a second `median <= bar` comparison here
        (`persons.py:326-329`: a re-test of the ratio "would be a second,
        worse answer to the same question").

        The cost is stated on the row rather than hidden: `prior_yaw_n` falls
        short of `prior_s / tick` by exactly the held ticks on a flip away,
        which is why the denominator is published beside the median.
        """
        return self.attention_away_since is None

    def recompute(self, now: float) -> tuple[str, str | None]:
        """rules 2 in order: strict entry, hysteresis hold, unknown-stable, the
        motion guard. Returns the (status, label) before this call, so the
        caller can emit `person.status_change` / `person.identity_resolved`."""
        was = (self.status, self.label)
        self._prune(now)
        self._update_motion()
        total = len(self.votes)
        if total == 0:
            return was

        counts: dict[str | None, int] = {}
        sums: dict[str | None, float] = {}
        for v in self.votes:
            counts[v.label] = counts.get(v.label, 0) + 1
            sums[v.label] = sums.get(v.label, 0.0) + v.cos
        named = {k: c for k, c in counts.items() if k is not None}
        best_label = max(named, key=lambda k: named[k]) if named else None
        best_share = named[best_label] / total if best_label else 0.0
        best_mean = sums[best_label] / named[best_label] if best_label else 0.0
        none_share = counts.get(None, 0) / total
        age = self.age_s(now)

        status, label = STATUS_IDENTIFYING, None
        if (best_label is not None and age >= KNOWN_MIN_AGE_S
                and best_share >= LABEL_AGREEMENT and best_mean >= LABEL_MIN_MEAN_CONF):
            # rules 2, "Strict entry".
            status, label = STATUS_KNOWN, best_label
        elif (self.status == STATUS_KNOWN and best_label is not None
                and best_label == self.label
                and best_share >= LABEL_AGREEMENT_HOLD
                and best_mean >= LABEL_MIN_MEAN_CONF_HOLD):
            # rules 2, "Hysteresis hold" -- "Only the *same* label is held".
            status, label = STATUS_KNOWN, self.label
        elif age >= UNKNOWN_STABLE_SECONDS and none_share >= LABEL_AGREEMENT:
            # rules 2, "Unknown-stable" -- the same LABEL_AGREEMENT, on None.
            status = STATUS_UNKNOWN_STABLE

        # rules 2, "Motion-validated guard": `unknown_stable` without motion is
        # forced back to `identifying` with no label -- and **`known` is never
        # demoted**, which is the load-bearing half. The reason is explicit:
        # "a frame never matches an enrolled embedding -- so a recognized person
        # who stands/sits still ... must NOT be demoted/dropped. Recognition is
        # a far stronger real-face signal than motion" (`presence.py:1316-1320`).
        if status == STATUS_UNKNOWN_STABLE and not self.motion_validated:
            status, label = STATUS_IDENTIFYING, None

        # TASK 36 PART H.1, AND IT IS THE LAST CLAUSE ON PURPOSE. Everything
        # above decides what THIS window of votes says; this decides what to do
        # when it says nothing and the track was somebody a moment ago.
        #
        # `known` is untouched: the first branch keeps the identity fresh and
        # clears the loss stamp, so a person who is being recognised right now
        # has no linger to be in. The moment the vote lets go -- the strict
        # entry fails and the hysteresis hold fails, which on this box means
        # the gallery stopped naming the face at all -- the stamp lands once
        # and the status becomes `uncertain` instead of `identifying` or
        # `unknown_stable`. The LABEL is dropped either way: an uncertain track
        # is not evidence that Ryan is in the room, it is evidence that we must
        # not treat this face as a stranger. `entity_key` and the roster read
        # `label`, so leaving it set would have published a presence the votes
        # do not support.
        if status == STATUS_KNOWN:
            self.was_known_as = label
            self.identity_lost_at = None
        elif self.was_known_as is not None:
            if self.identity_lost_at is None:
                self.identity_lost_at = now
            if self.in_identity_linger(now):
                status, label = STATUS_UNCERTAIN, None

        self.status, self.label = status, label
        self.confidence = best_mean if label else 0.0
        #: The same window, in the same statement group as `confidence`.
        self.vote_total = total
        self.vote_n = named.get(best_label, 0) if label else 0
        self.agreement = best_share if label else 0.0
        if status == STATUS_KNOWN and was[0] != STATUS_KNOWN:
            self.became_known_at = now
        return was

    def as_dict(self, now: float) -> dict[str, Any]:
        return {
            "track_id": self.track_id,
            "status": self.status,
            "identity": self.label,
            "pid": self.pid,
            "pid_minted": self.pid_minted,
            "confidence": round(self.confidence, 4),
            "vote_n": self.vote_n,
            "vote_total": self.vote_total,
            "agreement": round(self.agreement, 4),
            "first_seen": self.first_seen,
            "seconds_present": round(now - self.first_seen, 3),
            "last_seen_age_s": round(now - self.last_seen, 3),
            "misses": self.misses,
            "sightings": self.sightings,
            "attentive": self.attentive,
            "motion_validated": self.motion_validated,
            # TASK 36 PART H.1: what a reader of the row sees. `status` is the
            # word; these two say whose identity it is uncertain about and for
            # how long the row has been saying so. Both are None on every track
            # that has never been `known`, which is most of them.
            "was_known_as": self.was_known_as,
            "identity_lost_age_s": (None if self.identity_lost_at is None
                                    else round(now - self.identity_lost_at, 3)),
            "bbox": [round(float(v), 2) for v in self.bbox],
            "yaw_ratio": (round(self.yaw_ratio, 4)
                          if math.isfinite(self.yaw_ratio) else None),
        }


# ======================================================================
# the manager
# ======================================================================


@dataclass
class AssignResult:
    """What one association tick did. Every list is track ids."""

    matched: list[str] = field(default_factory=list)
    resurrected: list[str] = field(default_factory=list)
    born: list[str] = field(default_factory=list)
    absorbed: int = 0
    nms_dropped: int = 0
    aged_out: list[str] = field(default_factory=list)
    det_to_track: dict[int, str] = field(default_factory=dict)
    identity_merged: list[tuple[str, str]] = field(default_factory=list)
    embedding_merged: list[tuple[str, str]] = field(default_factory=list)
    shift: tuple[float, float] = (0.0, 0.0)


def _new_id() -> str:
    """rules 4, Phase 3: "else new **6-hex** id"."""
    return secrets.token_hex(3)


class TrackManager:
    """`TrackManager.assign` -- rules 4's four phases, then the two merges."""

    def __init__(self, *, motion: CameraMotion | None = None) -> None:
        self.tracks: dict[str, Track] = {}
        self.graveyard: dict[str, Track] = {}
        self.motion = motion or NoCameraMotion()
        self.births = 0
        self.deaths = 0
        #: TASK 227 STEP 3 ACT ONE: every decision-window yaw median this
        #: process has computed, over every track, tallied for publication as
        #: a DISTRIBUTION on `tick_summary`. CUMULATIVE FOR THE LIFE OF THE
        #: PROCESS, like every other stage counter on that row
        #: (`tick.PerceptionTick.stage_counters`' own note), which is the right
        #: shape here rather than a per-window reset: the threshold table at
        #: 0.30 / 0.25 / 0.20 is to be built from a DAY of his real desk
        #: posture, and a cumulative tally is read as the newest row's counts
        #: minus the first row's of the same process with no risk of a lost
        #: window in between.
        #:
        #: IT IS NOT A COORDINATE. A count per dimensionless-ratio band carries
        #: no bearing, no bbox, no landmark, no angle and no person: the bands
        #: are the threshold table's own values and the counts are integers
        #: over all tracks together, with no key and no identity on the row.
        #: Raw yaw ANGLES, bearings, boxes and landmarks stay unpublished.
        self.yaw_dist = YawTally()
        #: TASK 149, 2026-10-13: THE OPPORTUNITY TO DEMOTE AN IDENTITY, counted
        #: where the opportunity happens.
        #:
        #: ONE EPISODE PER INCREMENT: the tick on which `recompute` stamps
        #: `identity_lost_at` for a track that `was_known_as` somebody -- the
        #: vote letting go of a name the track can still carry
        #: (`carried_identity` answers it on that same tick and for the rest of
        #: the episode). `_update_status` clears the stamp the moment the vote
        #: names the track again, so a face that is lost and found twice counts
        #: twice, which is what makes this 1:1 with the `id: -> anon:` key
        #: migration the episode can produce.
        #:
        #: **IT IS A TOTAL, NOT A GAUGE, AND THAT IS THE POINT.** Its two
        #: neighbours in `describe()['counters']` -- `identity_lingering_live`
        #: and `_dead` -- are gauges: they read 0 on any tick where nobody
        #: happens to be lingering, so they cannot tell "the fault is fixed"
        #: from "the subject never occurred", which is the free zero this
        #: stack has filed five times. This one only ever rises, so it is the
        #: DENOMINATOR a demotion count is read against.
        #:
        #: WHY IT HAS TO EXIST SEPARATELY FROM THE OUTCOME. Today every
        #: opportunity produces a `person.key_migrated` row, so opportunity and
        #: outcome are the SAME EVENT and the ledger has been witnessing the
        #: opportunity all along under the outcome's name -- precisely because
        #: the fault made them coincide. The moment `entity_key`'s top rung
        #: keys on `carried_identity`, the vote goes on letting go exactly as
        #: often, NO migration row is written, and the occasion would leave no
        #: trace anywhere: `perception.log` carries zero lines for `linger`,
        #: `uncertain`, `entity_key`, `key_migrated`, `redirect` or `pid`
        #: (563 lines, read 2026-10-13), so that row was the only witness. A
        #: silent success and a silently broken fix would read identically.
        #:
        #: WHERE THIS SITS, AND WHY NO FIX TO THE KEY CAN SILENCE IT. It
        #: observes `identity_lost_at` going None -> set across `recompute`.
        #: That stamp is written at `:889-891`, inside `elif self.was_known_as
        #: is not None:` and ABOVE the `if self.in_identity_linger(now):` guard
        #: at `:892-893` that does the demoting -- so the occasion is recorded
        #: by a clause that only OBSERVES the state, never by the branch that
        #: acts on it. This counter reads no status, no label, no pid and no
        #: key, and `entity_key` lives in another module. Silencing it takes a
        #: change to the occasion's own definition at `:889-891`, which is a
        #: different edit from any fix to the keying.
        #:
        #: THE PRE-FIX FIGURES, so the prediction is a VALUE and not a
        #: direction. Counted on gx10-1 at 2026-10-13T06:23:48Z over
        #: `person.key_migrated`, `was_key LIKE 'id:%'` against the
        #: reconstructed new rung: 252 all-time, 7 since 2026-10-13T03:00:00,
        #: against 1,314 migrations of every direction. Spread over 99 UTC
        #: hours that carry at least one, which is 2.55 per ACTIVE hour -- an
        #: upper bound on the rate, because an hour with none is excluded from
        #: that denominator; gx10-2's presence-weighted figure is 2.0-2.1 per
        #: LIVE hour and is the one to predict against. So after the fix:
        #: opportunities continue at about 2 an hour, demotions 0.
        #:
        #: HOW TO READ THE PAIR -- THREE OUTCOMES, NOT TWO, and the third is
        #: the one that would otherwise be filed as success:
        #:
        #:     N>0 opportunities, 0 demotions   ->  FIXED
        #:     N>0 opportunities, M>0 demotions ->  RED
        #:     0   opportunities, 0 demotions   ->  UNTESTED, extend the
        #:                                          window. NOT fixed.
        #:
        #: The third row is unavoidable rather than a gap: the two arms
        #: coincide pre-fix, so no window tests one without the other, and at
        #: the ~1.4-1.5 live hours the demotion arm needs to clear p = 0.05 the
        #: opportunity arm sits at lambda ~ 3.0, i.e. P(zero opportunities) =
        #: 0.050 on a perfectly working fix. One run in twenty lands in the
        #: untestable state legitimately, so a reader who sees 0 / 0 beside the
        #: words "demotions expected 0" must NOT call it fixed.
        #:
        #: And that row catches the worse reading too: if this count collapses
        #: as well, the fix suppressed the OPPORTUNITY rather than the
        #: demotion -- the linger clause's behaviour changed, or a later edit
        #: moved this counter above the branch it watches. That is the failure
        #: a counter inside the demotion path could not see, and it is why this
        #: one is where it is.
        #:
        #: NOT TO BE CONFUSED WITH `retired_write_summary`, which counts writes
        #: REDIRECTED off a retired row: that one rises when the keying fault is
        #: ACTIVE and so reads like a healthy resolver. Both names here say the
        #: direction they are about.
        self.identity_let_go = 0
        # ------------------------------------------------------- task 237
        # THE VOTE CENSUS. Four questions the store could not answer about
        # the night of results 231: how many votes ran, how many were named,
        # how many lost, and HOW CLOSE THE LOSERS CAME. The first three were
        # reconstructible with effort; the fourth had no source at all,
        # because `Gallery.match` computed the losing best score and
        # `Track.vote` dropped it (see `last_match_below`).
        #
        # WHERE THEY APPEAR. In `describe()["counters"]`, which
        # `tick.PerceptionTick.stage_counters` walks and publishes at
        # `tick_summary.stage_counters["persons.tracker"]`. That is the
        # designed route and it takes no edit in `tick.py` at all -- "the one
        # thing a stage must do to be visible here is put its counters in a
        # dict called `counters`" -- and the cost of not taking it has been
        # paid three times in this repo (`absorbs` and `bank_withheld`
        # appeared in NO ledger row for thirteen days).
        #
        # READ THEM WITH `json_each`, NEVER `json_extract`: the parent key is
        # `persons.tracker`, with a literal dot, and `json_extract` parses
        # that dot as nested objects and returns NULL for ever. The form that
        # works is `json_each(stage_counters) AS j1 WHERE
        # j1.key='persons.tracker'` and then `json_each(j1.value)`.
        #
        # THESE ARE CUMULATIVE FOR THE LIFE OF THE PROCESS, like every other
        # stage counter on that row and unlike `window_s`/`ticks`/`faults`
        # beside them. A RATE IS THE DELTA BETWEEN TWO SCRAPES OF ONE
        # PROCESS, found by the reset or by `tick_started`/`tick_stopped`,
        # never the figure itself over a window. The brief calls them
        # "per-tick counts"; they are not, and this is the sentence that says
        # so rather than leaving a reader to divide by the wrong denominator.
        #
        # THE PARTITION IS CLOSED AND ASSERTED, NOT ASSUMED:
        #   votes_seen == votes_cleared + votes_lost
        #   votes_lost == votes_lost_no_candidate + sum(votes_lost_bands)
        # `tests/rules/test_perception_losing_vote.py` asserts both over a
        # driven run, which is what makes a band of 0 mean "nothing landed
        # there" instead of "something landed somewhere this table cannot
        # name".
        #
        # ZERO IS NOT ABSENT, AND THE DENOMINATOR IS WHAT TELLS THEM APART.
        # `votes_seen` 0 is a process that has embedded no face -- nobody in
        # frame, or no camera -- and every band 0 under it says nothing about
        # the gallery. `votes_seen` large with `votes_lost` 0 is a process
        # that recognised everyone it saw. The two readings are otherwise one
        # absence, which is the fault pattern this repo keeps meeting.
        #
        # NO IDENTITY ON ANY OF THEM. Counts only, over all tracks together:
        # no label, no person key, no pid, and no per-person cosine. The
        # losing bank's name is not published here, is not a counter name,
        # and does not reach a log line (brief 237's privacy requirement).
        self.votes_seen = 0
        self.votes_cleared = 0
        self.votes_lost = 0
        #: A losing vote the gallery could not put a number on: it held no
        #: bank, or every bank was unscorable. ABSENT, and deliberately NOT
        #: folded into the lowest band.
        self.votes_lost_no_candidate = 0
        #: Band name -> count, every band present from construction so a zero
        #: band is a measured zero and not a band somebody forgot to emit.
        #: The names and their edges are `gallery.BELOW_BAND_NAMES` and
        #: `gallery.BELOW_BAND_EDGES`, whose top edge IS `MATCH_THRESHOLD`.
        self.votes_lost_bands: dict[str, int] = dict.fromkeys(BELOW_BAND_NAMES, 0)
        #: The clock the last `assign` ran at. Task 36 Part I: `describe()`
        #: reports two linger GAUGES and a gauge needs an instant to be read
        #: at; this is the tick's own reading, taken where every other ageing
        #: decision in this file is taken, rather than a fresh `time.monotonic`
        #: that would belong to no tick.
        self._last_now: float | None = None

    # ---- phases -------------------------------------------------------

    def assign(self, faces: Sequence[Any], now: float) -> AssignResult:
        """One association pass.

        `faces` are `faces_stage.Face` objects, or anything with the same
        `.detection` / `.embedding` shape. **An empty sequence is a legal,
        expected call** -- an empty room, a dark camera and a frozen camera all
        arrive that way (caveat 8), and all three age identically.
        """
        result = AssignResult()
        self._last_now = now

        # rules 4, last row: the camera-motion shift, before anything is
        # compared. Zero on this slice; see `NoCameraMotion`.
        dx, dy = self.motion.shift(now)
        result.shift = (dx, dy)
        if abs(dx) + abs(dy) >= VIEWPOINT_SHIFT_PX:
            for t in list(self.tracks.values()) + list(self.graveyard.values()):
                t.translate(dx, dy)

        dets = [f for f in faces if getattr(f.detection, "admitted", True)]
        unmatched = set(range(len(dets)))

        # -------- Phase 1: live tracks, greedy on the combined score --------
        # rules 4: "The greedy sort takes the highest-scoring matches first so
        # close-but-similar pairs ... never displace correct matches".
        candidates: list[tuple[float, str, int]] = []
        predicted = {tid: t.predict(now) for tid, t in self.tracks.items()}
        for tid, track in self.tracks.items():
            for i in unmatched:
                det = dets[i]
                overlap = iou(predicted[tid], det.detection.bbox)
                if track.embedding is not None and det.embedding is not None:
                    score = (ASSIGN_ALPHA_IOU * overlap
                             + ASSIGN_BETA_EMBEDDING * cosine(track.embedding, det.embedding))
                    if score >= ASSIGN_COMBINED_THRESHOLD:
                        candidates.append((score, tid, i))
                elif overlap >= IOU_MATCH:
                    candidates.append((overlap, tid, i))
        candidates.sort(key=lambda c: c[0], reverse=True)
        taken_tracks: set[str] = set()
        matched_det: dict[int, str] = {}
        for _score, tid, i in candidates:
            if tid in taken_tracks or i not in unmatched:
                continue
            taken_tracks.add(tid)
            unmatched.discard(i)
            matched_det[i] = tid
            self._apply(self.tracks[tid], dets[i], now)
            result.matched.append(tid)

        # -------- Phase 2: graveyard resurrection --------
        for i in sorted(unmatched):
            det = dets[i]
            best: tuple[float, str] | None = None
            for tid, dead in self.graveyard.items():
                if dead.dead_at is None or (now - dead.dead_at) >= RESURRECT_WINDOW_S:
                    continue
                overlap = iou(dead.bbox, det.detection.bbox)
                if overlap < RESURRECT_IOU:
                    continue
                # rules 4: a dead track that CARRIES AN IDENTITY also needs
                # cos >= 0.40 -- "a DIFFERENT person standing where a known
                # track died must NOT inherit its identity history".
                #
                # TASK 159: THE TEST IS THE CARRIED IDENTITY, NOT THE STATUS
                # WORD, which is the same correction `people.entity_key` took.
                # This read `dead.status == STATUS_KNOWN`, which is all rules 4
                # could say before task 36 Part H.1 existed; H.1 then added a
                # state that CARRIES an identity and is not `known`
                # (`uncertain`: `label` dropped, `was_known_as` kept), so a
                # track that died with a hand over its face was resurrected on
                # `RESURRECT_IOU` 0.2 alone, 30 s wide, with no cosine check at
                # all, inheriting `was_known_as` AND the pid. Measured on the
                # real stage with a synthetic stranger at cosine 0.0 (results
                # 159 arm A). That is a DISCONTINUOUS track and so is NOT the
                # live-track absorption Ryan accepted in RYAN-DECISIONS 62; it
                # is wrong under either answer to that question.
                #
                # STRICTLY WIDER THAN WHAT IT REPLACES, so no resurrection that
                # was refused before is admitted now: `recompute`'s two
                # `STATUS_KNOWN` assignments both set a non-empty label, and a
                # falsy `best_label` scores `best_share` 0.0 and cannot clear
                # `LABEL_AGREEMENT`, so `known` with no label is unreachable --
                # therefore `status == STATUS_KNOWN` IMPLIES
                # `carried_identity(now) is not None` and the old test is a
                # subset of this one. The pair would be redundancy, not depth.
                #
                # AND THE CLOCK IS LIVE HERE, UNLIKE AT THE RUNG -- state it at
                # the site, because a reader who carries the live-track
                # intuition into this line will think the guard never expires.
                # `in_identity_linger` has NO CLOCK for a LIVE track ("if
                # self.dead_at is None: return True", deliberately: twenty
                # minutes of a hand over the face must not expire, results 36),
                # so `carried_identity` is UNBOUNDED where `entity_key` reads
                # it. Every track in `self.graveyard` has `dead_at` set, so the
                # branch that runs HERE is the DEAD one and the
                # `IDENTITY_LINGER_S` arithmetic DOES apply: this guard is
                # bounded. In practice it cannot expire at this site at all --
                # the window check above has already skipped anything
                # `RESURRECT_WINDOW_S` (30 s) dead and the linger runs
                # `IDENTITY_LINGER_S` (600 s) off the same stamp, so the dead
                # branch is True for every track that reaches this line
                # (results 159 arm E, pinned by a test on the two constants).
                if dead.carried_identity(now) is not None:
                    if det.embedding is None or dead.embedding is None:
                        continue
                    if cosine(dead.embedding, det.embedding) < RESURRECT_MIN_COS:
                        continue
                if best is None or overlap > best[0]:
                    best = (overlap, tid)
            if best is not None:
                tid = best[1]
                track = self.graveyard.pop(tid)
                track.dead_at = None
                self.tracks[tid] = track
                taken_tracks.add(tid)
                unmatched.discard(i)
                matched_det[i] = tid
                self._apply(track, det, now)
                result.resurrected.append(tid)

        # -------- Phase 3: new tracks, with NMS against this tick's tracks ----
        for i in sorted(unmatched):
            det = dets[i]
            drop = False
            absorb_into: str | None = None
            for tid, track in self.tracks.items():
                if iou(track.bbox, det.detection.bbox) <= NEW_TRACK_NMS_IOU:
                    continue
                if tid in taken_tracks:
                    # rules 4: "SCRFD emitted TWO boxes for one face this tick
                    # (a split detection)" -- the second box is noise.
                    drop = True
                    break
                absorb_into = tid
            if drop:
                result.nms_dropped += 1
                continue
            if absorb_into is not None:
                taken_tracks.add(absorb_into)
                matched_det[i] = absorb_into
                self._apply(self.tracks[absorb_into], det, now)
                result.absorbed += 1
                continue
            tid = _new_id()
            while tid in self.tracks or tid in self.graveyard:
                tid = _new_id()
            x1, y1, x2, y2 = det.detection.bbox
            track = Track(track_id=tid, bbox=(float(x1), float(y1), float(x2), float(y2)),
                          first_seen=now, last_seen=now)
            self.tracks[tid] = track
            taken_tracks.add(tid)
            matched_det[i] = tid
            self._apply(track, det, now, fresh_track=True)
            self.births += 1
            result.born.append(tid)

        # -------- Phase 4: ageing --------
        for tid, track in list(self.tracks.items()):
            if tid in taken_tracks:
                continue
            track.misses += 1
            if (now - track.last_seen) > TRACK_TTL_S:
                track.dead_at = now
                self.graveyard[tid] = self.tracks.pop(tid)
                self.deaths += 1
                result.aged_out.append(tid)
        for tid, dead in list(self.graveyard.items()):
            if dead.dead_at is not None and (now - dead.dead_at) > GRAVEYARD_PURGE_S:
                del self.graveyard[tid]

        self._detected_now = {matched_det[i] for i in matched_det}
        result.det_to_track = dict(matched_det)
        return result

    def _apply(self, track: Track, det: Any, now: float, *, fresh_track: bool = False) -> None:
        d = det.detection
        if fresh_track:
            track.last_seen = now - 1e-9
        track.observe(bbox=d.bbox, landmarks=d.landmarks, score=d.score,
                      yaw_ratio=d.pose.yaw_ratio, eye_roll_deg=d.pose.eye_roll_deg,
                      now=now)
        if det.embedding is not None:
            track.embedding = det.embedding
            track.last_embedded = now
            track.quality = getattr(det, "quality", None)
            label = det.match.label if det.match is not None else None
            score = det.match.score if det.match is not None else 0.0
            #: TASK 112 C.13: the gap travels with the score, from the same
            #: Match, or the event would carry one of the pair and not the other.
            gap = det.match.gap if det.match is not None else None
            #: TASK 237: AND SO DOES THE REFUSAL'S NUMBER, off the same
            #: `MatchOutcome` the detection was given, with `getattr` defaults
            #: so a detection object from before this task (a replay fixture, a
            #: stub) votes exactly as it did rather than raising inside the
            #: tick. The default is `None` and NOT 0.0 for the reason this
            #: whole task exists: a zero would be counted in `lt_020` and read
            #: as "the gallery scored him very badly", which is a measurement,
            #: where `None` reads as "nobody recorded it", which is the truth.
            below = getattr(det, "best_below", None)
            below_gap = getattr(det, "below_gap", None)
            track.vote(label, score, now, gap=gap,
                       below=below, below_gap=below_gap)
            #: TASK 237: THE VOTE CENSUS, counted at the ONE call of the ONE
            #: method that records a vote -- the same placement, and for the
            #: same reason, as task 227's `yaw_dist.add` in `update`: a count
            #: taken anywhere else would be a second enumeration of the votes
            #: and could disagree with the votes themselves.
            self.votes_seen += 1
            if label is not None:
                self.votes_cleared += 1
            else:
                self.votes_lost += 1
                if below is None:
                    #: The gallery had no bank it could score (empty, or every
                    #: bank unscorable). A real vote with no number, which is
                    #: ABSENT and must not land in a band, or a box with no
                    #: enrolment would publish a confident distribution of
                    #: near misses it never measured.
                    self.votes_lost_no_candidate += 1
                else:
                    self.votes_lost_bands[below_band(below)] += 1
        # else: rules 2, "Inline embed failure" -- no vote at all, not a None.

    # ---- the update phase: votes, attention, merges --------------------

    def update(self, now: float, result: AssignResult | None = None) -> list[dict[str, Any]]:
        """Recompute every live track, then run the two merges in order.

        Returns the per-track transitions the room model turns into events
        (`person.status_change`, `person.identity_resolved`,
        `person.attentive_flip`).
        """
        transitions: list[dict[str, Any]] = []
        for track in list(self.tracks.values()):
            #: TASK 149: the EDGE, read off the writer's own field either side
            #: of the call that writes it, in the same statement group as
            #: `was_status`/`was_label` and for the same reason -- a transition
            #: is only visible to whoever holds both values. `is None` and not
            #: truthiness: `identity_lost_at` is a clock reading and 0.0 is a
            #: legal one.
            lost_before = track.identity_lost_at
            was_status, was_label = track.recompute(now)
            if lost_before is None and track.identity_lost_at is not None:
                self.identity_let_go += 1
            flipped = track._update_attention(now)
            #: TASK 227 ACT ONE: tallied HERE, at the one call of the one
            #: method that computes the quantity, so the published distribution
            #: cannot be a second derivation of it. `is not None` and not
            #: truthiness: 0.0 is a perfectly frontal head and a reading that
            #: counts.
            if track.yaw_median is not None:
                self.yaw_dist.add(track.yaw_median)
            if (track.status, track.label) != (was_status, was_label) or flipped:
                transitions.append({
                    "track_id": track.track_id,
                    "was_status": was_status, "status": track.status,
                    "was_label": was_label, "label": track.label,
                    "attentive": track.attentive, "attentive_flip": flipped,
                })
        self._identity_merge(now, result)
        self._embedding_merge(now, result)
        return transitions

    def _identity_merge(self, now: float, result: AssignResult | None) -> None:
        """rules 4, "Identity merge": a track that **just turned known** adopts
        the newest dead track with the same label dead `< 300 s`, inheriting
        `first_seen`. "Safer than extending RESURRECT_WINDOW_SECONDS (which is
        bbox-based) because identity is verified before merging". CARRY."""
        for track in self.tracks.values():
            if track.status != STATUS_KNOWN or track.became_known_at != now:
                continue
            best: tuple[float, str] | None = None
            for tid, dead in self.graveyard.items():
                if dead.label != track.label or dead.dead_at is None:
                    continue
                if (now - dead.dead_at) >= IDENTITY_MERGE_WINDOW_S:
                    continue
                if best is None or dead.dead_at > best[0]:
                    best = (dead.dead_at, tid)
            if best is not None:
                dead = self.graveyard.pop(best[1])
                self._absorb(track, dead)
                if result is not None:
                    result.identity_merged.append((track.track_id, dead.track_id))

    def _embedding_merge(self, now: float, result: AssignResult | None) -> None:
        """rules 4, "Embedding merge": every currently-detected track with an
        embedding merges into an **orphan** live track (`misses > 0`) or a dead
        track `< 120 s` old when cos `>= 0.5`; older `first_seen` survives.

        THE CONCURRENT-DETECTION EXCLUSION IS THE MULTI-PERSON RULE and it is
        the whole reason the candidate set is written the way it is: "a merge
        candidate must NOT be another currently-detected track ... **Two faces
        detected in the same frame are two distinct people by construction**"
        (`presence.py:1597-1602`). Without it, two siblings in one frame merge
        into one person and the room loses a human being.

        CAVEAT 10, FIXED IN PASSING. "The embedding-merge history 'cap' is a
        no-op: the slice at `presence.py:1677` keeps the whole concatenation."
        Here the vote history is pruned by `WINDOW_SECONDS` on every
        `recompute`, so a merged history is bounded by the 10 s window by
        construction and there is no cap to be a no-op.
        """
        detected = getattr(self, "_detected_now", set())
        for tid in list(detected):
            track = self.tracks.get(tid)
            if track is None or track.embedding is None:
                continue
            best: tuple[float, str, bool] | None = None
            for otid, other in self.tracks.items():
                if otid == tid or otid in detected or other.misses <= 0:
                    continue  # the concurrent-detection exclusion
                if other.embedding is None:
                    continue
                c = cosine(track.embedding, other.embedding)
                if c >= EMBEDDING_MERGE_THRESHOLD and (best is None or c > best[0]):
                    best = (c, otid, False)
            for otid, dead in self.graveyard.items():
                if dead.dead_at is None or (now - dead.dead_at) >= EMBEDDING_MERGE_GRAVEYARD_S:
                    continue
                if dead.embedding is None:
                    continue
                c = cosine(track.embedding, dead.embedding)
                if c >= EMBEDDING_MERGE_THRESHOLD and (best is None or c > best[0]):
                    best = (c, otid, True)
            if best is None:
                continue
            _c, otid, from_grave = best
            other = self.graveyard.pop(otid) if from_grave else self.tracks.pop(otid)
            self._absorb(track, other)
            if result is not None:
                result.embedding_merged.append((tid, otid))

    @staticmethod
    def _absorb(track: Track, other: Track) -> None:
        """The surviving track keeps the **older** `first_seen` (rules 4) and
        inherits the other's votes; the other's id is recorded so the room
        model can migrate an entity keyed on it (rules 5, "Room-model keying":
        "token churn on one live track migrates the entity")."""
        track.first_seen = min(track.first_seen, other.first_seen)
        track.sightings += other.sightings
        track.motion_validated = track.motion_validated or other.motion_validated
        # Task 35 Part C's correction: the detection history merges with the
        # vote history, for the same reason -- two fragments of one person are
        # one person, and the presence floor must not be re-served from zero
        # because rules 4 forked and re-joined a track around a head pan.
        track.seen_at = deque(sorted(set(track.seen_at) | set(other.seen_at)))
        merged = sorted(list(track.votes) + list(other.votes), key=lambda v: v.ts)
        track.votes = deque(merged)
        track.merged_from.append(other.track_id)
        if track.pid is None:
            track.pid = other.pid
            # The attestation travels with the pid it attests to, and only
            # with it: inheriting `pid_minted` beside a pid this track already
            # had would claim the ledger minted a string it never saw.
            track.pid_minted = track.pid_minted or other.pid_minted

    # ---- views --------------------------------------------------------

    def live(self) -> list[Track]:
        return list(self.tracks.values())

    def detected(self) -> list[Track]:
        """Tracks with a detection on the last tick -- rules 12's `faces.json`
        is built from exactly these ("live tracks (`misses == 0`)")."""
        return [t for t in self.tracks.values() if t.misses == 0]

    def lingering_pids(self, now: float) -> set[str]:
        """TASK 36 PART H: the pids whose track is in its identity linger.

        Live tracks AND the graveyard, because the two consumers ask different
        questions of it. The ledger is asked about an observation, which can
        only come from a live detected track; `due_wakes` is asked about a pid,
        and a pid outlives the track that carried it -- so a dwell wake owed to
        a pid whose track died forty seconds ago, inside `IDENTITY_LINGER_S`,
        is still the wake this part exists to withhold.
        """
        out: set[str] = set()
        for track in list(self.tracks.values()) + list(self.graveyard.values()):
            if track.pid and track.in_identity_linger(now):
                out.add(track.pid)
        return out

    def snapshot(self, now: float) -> list[dict[str, Any]]:
        return [t.as_dict(now) for t in self.tracks.values()]

    def describe(self, now: float | None = None) -> dict[str, Any]:
        """`now` is optional so every existing caller is unchanged: it falls
        back to the clock the last `assign` ran at, which is the tick's own
        reading, and to 0.0 before the first tick (when there are no tracks to
        count anyway). Nothing here invents a clock."""
        at = self._last_now if now is None else now
        if at is None:
            at = 0.0
        return {
            "live": len(self.tracks),
            "graveyard": len(self.graveyard),
            "births": self.births,
            "deaths": self.deaths,
            "camera_motion": self.motion.describe(),  # type: ignore[attr-defined]
            # TASK 36 PART I's contract, in the one word it asks for: a dict
            # called `counters`, scalars only, so `tick.stage_counters` collects
            # it without anybody editing `tick.py`. The first two are GAUGES,
            # not totals -- how many tracks are carrying a lost identity at this
            # instant. On a healthy tick with Ryan recognised both read 0; the
            # live one goes to 1 the moment his hand covers his face and back to
            # 0 when the vote finds him again.
            #
            # TASK 149 ADDS A TOTAL BESIDE THEM, and the mixture is deliberate
            # and labelled: a gauge answers "is anyone lingering now" and
            # cannot answer "how often did this happen", which is the question
            # a demotion count needs a denominator for. See
            # `identity_let_go`'s own note.
            "counters": {
                "identity_lingering_live": sum(
                    1 for t in self.tracks.values() if t.in_identity_linger(at)),
                "identity_lingering_dead": sum(
                    1 for t in self.graveyard.values() if t.in_identity_linger(at)),
                "identity_let_go": self.identity_let_go,
                # TASK 237: the vote census and the losing distribution. See
                # `__init__` for the route, the cumulative-for-the-process
                # warning, the closed partition and why a zero band is not an
                # absent one. Flat integers, because `stage_counters` collects
                # SCALARS ONLY and would drop a nested `{"bands": {...}}`
                # object -- loudly, but drop it.
                "votes": self.votes_seen,
                "votes_cleared": self.votes_cleared,
                "votes_lost": self.votes_lost,
                "votes_lost_no_candidate": self.votes_lost_no_candidate,
                **{f"votes_lost_{name}": self.votes_lost_bands[name]
                   for name in BELOW_BAND_NAMES},
            },
        }


def derivation_record() -> dict[str, Any]:
    """The re-derives in this module, as data (same shape as `pixel_scale`)."""
    return {
        "constants": [
            {
                "name": "IOU_MATCH",
                "rules_row": 'section 4, "Phase 1, live tracks" (presence.py:352)',
                "port_note": "carry the shape; re-derive weights (caveat 9: the "
                             "stated reason cites 500 ms ticks, the tick was 250 ms)",
                "was": IOU_MATCH_AT_RRROBOT, "now": IOU_MATCH,
                "why": ("the gate is on head motion between ticks and our tick is "
                        "125 ms. IoU=(s-d)/(s+d): 0.2 tolerates 0.667 bbox sides, "
                        "0.5 tolerates 0.333 -- the same physical head speed at "
                        "half the tick. The reason's own 500 ms premise would give "
                        "0.714; 0.5 is taken because bbox jitter does not shrink "
                        "with the tick"),
                "means": "2.7 bbox sides per second, unchanged from the deployed value",
            },
            {
                "name": "RESURRECT_IOU",
                "rules_row": 'section 4, "Phase 2, graveyard resurrection"',
                "port_note": "carry",
                "was": IOU_MATCH_AT_RRROBOT, "now": RESURRECT_IOU,
                "why": ("SPLIT from IOU_MATCH rather than re-derived with it: "
                        "Phase 2's gap is the 30 s graveyard window, not one tick, "
                        "and the tick-rate argument has no purchase on it"),
                "means": "a person who steps out and returns a pace to the left "
                         "still resurrects their own track",
            },
            {
                "name": "ASSIGN_COMBINED_THRESHOLD",
                "rules_row": 'section 4, "Phase 1, live tracks" (presence.py:367)',
                "port_note": "re-derive weights",
                "was": ASSIGN_COMBINED_THRESHOLD_AT_RRROBOT,
                "now": ASSIGN_COMBINED_THRESHOLD,
                "why": ("re-derived, not ported: T = beta * EMBEDDING_MERGE_THRESHOLD "
                        "= 0.6 * 0.5. The cosine-only edge of the gate must admit "
                        "what the embedding merge would join anyway, or the live "
                        "association forks a track the merge then repairs"),
                "means": "a face that moved clear of its own box still matches at "
                         "cos >= 0.5; IoU alone would need 0.75",
            },
            {
                "name": "ASSIGN_ALPHA_IOU / ASSIGN_BETA_EMBEDDING",
                "rules_row": 'section 4, "Phase 1, live tracks" (presence.py:365-366)',
                "port_note": "re-derive weights",
                "was": [ASSIGN_ALPHA_IOU_AT_RRROBOT, ASSIGN_BETA_EMBEDDING_AT_RRROBOT],
                "now": [ASSIGN_ALPHA_IOU, ASSIGN_BETA_EMBEDDING],
                "why": ("unchanged after re-derivation, with the missing reason now "
                        "recorded: at 8 Hz the IoU term becomes MORE discriminative "
                        "(same-person IoU rises, different-person IoU does not), so "
                        "our change gives no argument for shifting weight off the "
                        "cosine, and section 4's stated failure mode -- a different "
                        "person inheriting an identity -- argues for beta > alpha"),
                "open": ("a data fit needs labelled associations with two people in "
                         "frame: Part C.3's third recorded sequence, which does not "
                         "exist yet"),
            },
            {
                "name": "camera-motion compensation",
                "rules_row": 'section 4, last row (presence.py:3204-3282)',
                "port_note": "re-derive: the plan's head pose comes from the body, "
                             "and the frame is decoded once",
                "was": "sparse 50-point LK, median vector, applied at >= 1.0 px",
                "now": "identity (zero shift); the >= threshold is derived and unused",
                "why": ("no head pose exists (body protocol v1 has no gaze or "
                        "head_pose frame, rules 12) and no previous frame is "
                        "retained. The fork it prevented is repaired by the "
                        "embedding merge and, since the 2026-07-05 anon ledger, "
                        "costs no wake -- the wake is keyed on the person"),
                "means": "one viewpoint; tracks fork and re-merge through a head pan",
            },
        ],
        "carried_as_seconds": {
            "WINDOW_SECONDS": WINDOW_SECONDS,
            "ATTENTION_WINDOW_S": ATTENTION_WINDOW_S,
            "TRACK_TTL_S": TRACK_TTL_S,
        },
    }


__all__ = [
    "ASSIGN_ALPHA_IOU", "ASSIGN_BETA_EMBEDDING", "ASSIGN_COMBINED_THRESHOLD",
    "ATTENTION_AWAY_MIN_S",
    "ATTENTION_MIN_SAMPLES", "ATTENTION_WINDOW_S", "ATTENTION_YAW_HYST",
    "ATTENTION_YAW_MAX", "AssignResult", "CameraMotion",
    "EMBEDDING_MERGE_GRAVEYARD_S", "EMBEDDING_MERGE_THRESHOLD",
    "GRAVEYARD_PURGE_S", "IDENTITY_MERGE_WINDOW_S", "IOU_MATCH",
    "IOU_MATCH_AT_RRROBOT", "KNOWN_MIN_AGE_S", "LABEL_AGREEMENT",
    "LABEL_AGREEMENT_HOLD", "LABEL_MIN_MEAN_CONF", "LABEL_MIN_MEAN_CONF_HOLD",
    "NEW_TRACK_NMS_IOU", "NoCameraMotion", "RESURRECT_IOU", "RESURRECT_MIN_COS",
    "IDENTITY_LINGER_S",
    "RESURRECT_WINDOW_S", "STATUS_IDENTIFYING", "STATUS_KNOWN",
    "STATUS_UNCERTAIN",
    "STATUS_UNKNOWN_STABLE", "TRACK_TTL_S", "Track", "TrackManager",
    "UNKNOWN_STABLE_SECONDS", "VELOCITY_MAX_DELTAS", "Vote", "WINDOW_SECONDS",
    "YAW_BUCKET_NAMES", "YAW_DIST_EDGES", "YAW_TALLY_CAP", "YAW_TALLY_STEP",
    "YawTally",
    "cosine", "derivation_record", "displacement_for_iou", "iou",
]
