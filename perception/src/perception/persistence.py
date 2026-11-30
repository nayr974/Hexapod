"""Persistence, admission and forgetting -- and the one place the brief and the
rules file say opposite things. Task 31 Part B.2.

=========================================================================
THE CONFLICT, AND HOW IT IS RESOLVED. READ THIS FIRST.
=========================================================================

`docs/tasks/31-head-perception-slice-1.md` Part B.2 asks for

    "the persistence ramp and decay, admit at 0.35 and forget below 0.10
     across two viewpoints"

and `docs/rules/perception.md` **caveat 4** says, in as many words, that those
are the wrong rules for a person:

    "**People do not ramp.** The plan's '+0.25 per sighting' and 'forget below
     0.10' are **object** rules; a person is set to 1.0 on every sighting and
     forgotten at **0.05** after **60 s** (section 1)."

Section 1 confirms it twice over. Its "Linear decay, people" row reads
`persistence -= dt / 60 s`, "**people do not ramp**: every sighting sets
persistence to 1.0"; its "Forget threshold, people" row reads `age > 60 s`
**and** `persistence < 0.05`, "**no viewpoint condition**", with the port note
"carry; note the plan's 'forget below 0.10' is the object number". The
"Not found" section at the end of the rules file lists, as things that do not
exist in the source at all: "A `person` ramp; a viewpoint condition on
`person.leave`".

**RESOLVED IN FAVOUR OF THE RULES FILE: this module implements the PERSON
rules.** The precedent is Part B.1's (results 31, B.1.3, the ArcFace/AdaFace
conflict): "Where the two documents genuinely disagree, the rules file wins,
because the brief's own Part A preamble names `docs/rules/perception.md` as
'**the specification this slice implements against**'." The same sentence in
the same brief settles this one. It is also the reading that makes the brief
coherent rather than self-contradicting: the ramp, 0.35 and 0.10 ARE
implemented here -- as the object rules they are, in the object half below --
so nothing in the brief's sentence is discarded, only attached to the entity
kind it belongs to.

What it would have cost to do it the brief's literal way: a person would enter
the room model at 0.25 and need two sightings (0.25 s at 8 Hz) to cross 0.35,
which is harmless; and would be forgotten at 0.10 rather than 0.05, which at
the person decay rate is 3 s earlier -- also nearly harmless. The damage is the
third clause. "across two viewpoints" gates `person.leave` on a viewpoint
counter (below) that **cannot increment on this slice at all**, so a person who
walked out would be held in `n_present` **forever**, and the floor gate's solo
bypass would never come back. That is the fourteen-hour fault's shape, one
level up, and it is the reason this is resolved loudly rather than quietly.

=========================================================================
TWO VIEWPOINTS CANNOT BE IMPLEMENTED THIS SLICE, AND THAT IS A FACT ABOUT
THE HARDWARE, NOT A CHOICE
=========================================================================

Section 1's "What counts as a new viewpoint" row: `bump_head_position()` when
the **LK camera-motion estimate** is `>= 1.0 px`, with the port note
"re-derive: the plan uses TF pose, not optical flow". Neither input exists:

  * **No head pose.** `docs/rules/perception.md` section 12: "There is no gaze
    frame in `docs/contracts/body-protocol-v1.md`: sections 3 and 4 list
    `chat.send`, `chat.abort`, `chat.overheard`, `chat.bind` up and twelve
    frames down, **none carrying a face or a head target**".
    `docs/contracts/proposals/gaze-frame-v2.md` is a proposal, not a frozen
    contract, and the brief puts gaze out of scope: "the Pi's tracker stands
    until a gaze frame exists in the contract".
  * **No optical flow.** The frame is decoded once and handed to the stages
    (`ingest_head`, `tick.py`); nothing retains the previous frame, and the LK
    estimate would be a new grayscale copy plus a new per-tick cost inside a
    97 ms budget. See `track.CameraMotion` for the re-derivation and the seam.

So the head moves -- the Pi's Coral tracker pans it closed-loop and the brain
can neither steer it nor observe it (brief, Part A: "the brain cannot steer
it") -- and **this slice cannot tell**. `head_positions_since_seen` is
therefore always 0 and `VIEWPOINTS = 1`. For people that costs nothing, because
section 1 gives `person.leave` no viewpoint condition. For objects it is the
whole of the ego-motion sanity check and it is recorded as such below.

THE SEAM. `Viewpoints` is one object with one method that nothing calls today.
When a head-pose frame is frozen into the body contract, `Viewpoints.bump()`
gets called from the pose delta and every object's counter starts moving, with
no other change here.

=========================================================================
THE SEAM IS FILLED. TASK 38 PART E.2, 2026-09-14.
=========================================================================

Contract 3.5 froze `pose`; `brain/body/telemetry.py` relays it into
`state.body_pose`; `perception/body_pose.py` reads it back and
`HeadPoseMotion._maybe_bump` is the caller the paragraph above promised. The
prediction held exactly: nothing else in this file changed. `VIEWPOINT_SHIFT_PX`
is the same 0.8333 px, applied to the same `|dx| + |dy|`, from a pose delta
instead of an optical-flow estimate -- which is rules 1's port note, "the plan
uses TF pose, not optical flow", with the THRESHOLD carried and only the
ESTIMATOR re-derived.

**The two-viewpoint clause on `object.leave` becomes satisfiable for the first
time**, and what that changes is worth saying plainly: before this, an admitted
object was never declared gone on this stack, whatever its persistence did.
Now it is -- once the head has moved twice without seeing it. `person.leave`
is unaffected, because section 1 gives it no viewpoint condition at all and
caveat 4 is the whole reason this module resolves that in the rules file's
favour.

STILL FROZEN WHENEVER THERE IS NO POSE, WHICH IS MOST RUNS TODAY. A body with
no motion sends no `pose`, `PoseReader.latest()` returns None, `shift()` is
`(0.0, 0.0)` and `bump()` is never called -- byte for byte the behaviour above.
`HeadPoseMotion.skipped_no_pose` counts those ticks so a run cannot report
compensation it did not have.
"""

from __future__ import annotations

from dataclasses import dataclass

from .pixel_scale import rescale_px

# =========================================================================
# PEOPLE -- section 1, the three person rows
# =========================================================================

#: rules 1, "Linear decay, people" (`room_model.py:84`, `613`, `642`,
#: `1348-1349`): "**people do not ramp**: every sighting sets persistence to
#: 1.0". CARRY. This is the constant caveat 4 exists to protect: it is NOT
#: `+0.25` and there is no starting value below it.
PERSON_SIGHTING_PERSISTENCE = 1.0

#: RRRobot's person TTL, kept so the derivation below is legible and testable.
#: rules 1, "Linear decay, people": `persistence -= dt / 60 s`.
PERSON_TTL_S_AT_RRROBOT = 60.0

#: **RE-DERIVED, 60 s -> 30 s.** rules 1's port note is "carry the shape;
#: **re-derive 60 s against the plan's departure latency**", and the reason
#: column carries the source's own warning about the value:
#:
#:     "Person decay is gentler -- the face tracker upstream already debounces
#:      ... Raised 30->60s (2026-06-18). WARNING: This delays person.leave /
#:      departure-event routing ... by up to ~30s" (`room_model.py:80-83`)
#:
#: So the recorded reason for 60 is only "gentler than objects", and the
#: recorded COST of 60 is a departure reported up to 30 s late. The plan's
#: departure latency is not a prose number; it is a consumer, and it is
#: measurable:
#:
#:   * `brain/src/brain/turn/gates.py:481` `n_present_from` -- `n_present =
#:     people + unknowns` -- and `:804` `solo = n_present <= 1`. A person who
#:     has left but is still held in the room model keeps `n_present >= 2`,
#:     which **withholds the floor gate's solo bypass** and runs the floor
#:     classifier instead. `REWRITE-PLAN.md` section 7, the Phase 2 gate:
#:     the classifier "runs only for a room row under 90 s old with two or more
#:     people, and costs about **0.8 s** when it does run". Every second of
#:     over-hold is a second in which a genuinely one-on-one turn pays 0.8 s of
#:     TTFT it does not owe.
#:
#: THE DERIVATION. The floor on how fast a departure may be declared is the
#: shortest absence that must NOT be called a departure -- and the rules file
#: already names that number, in section 4's Phase 4 reason column:
#:
#:     "Resurrection (**30s bbox** / 300s identity) still covers legitimate
#:      brief absences" (`presence.py:295-301`)
#:
#: An absence shorter than the 30 s graveyard window is re-linked by the
#: tracker to the same track and needs no departure at all (`track.py`,
#: Phase 2). So a person TTL of 30 s declares the departure at exactly the
#: moment the tracker stops covering the absence itself -- not before, not a
#: minute after -- and the 12 s leave hold (section 5, CARRIED verbatim, and
#: cancelled by a re-enter) covers the boundary.
#:
#: The chain, end to end:
#:     last sighting -> 4.0 s TRACK_TTL (track dies)
#:                   -> 30 s person TTL (persistence 0.05 at 28.5 s, the age
#:                      clause binds at 30 s) -> person.leave held
#:                   -> 12.0 s leave hold -> person.leave delivered at 42 s
#: against RRRobot's 72 s. Thirty seconds of spurious `n_present >= 2` removed
#: per departure, which is what the port note asked to be weighed.
#:
#: It is also, exactly, the value the 2026-06-18 commit raised FROM, and the
#: only recorded thing that raise bought ("gentler") is already bought three
#: times over by TRACK_TTL, the graveyard and the leave hold.
PERSON_TTL_S = 30.0

#: rules 1, "Forget threshold, people" (`room_model.py:85`, `1350-1358`):
#: `age > TTL` **and** `persistence < 0.05` -> `person.leave` via `_hold_leave`,
#: "**no viewpoint condition**". CARRY. Caveat 14 records that 0.05 has no
#: reason beyond the decay comment; caveat 4 records that the brief's 0.10 is
#: the object number.
PERSON_FORGET_TH = 0.05

#: rules 1, "In-view grace" (`room_model.py:61`, `1533-1536`): 4.0 s since the
#: last sighting still counts as "currently in view". CARRY (caveat 14: value
#: reason not recorded).
IN_VIEW_GRACE_S = 4.0


# =========================================================================
# OBJECTS -- the brief's three numbers, on the entity kind they belong to.
# Nothing detects an object this slice (that is Part D); these are here so the
# rules have one home and so the 300 s re-derive the brief asks for is done
# where it can be read beside the person rules it is so easily confused with.
# =========================================================================

#: rules 1, "Persistence ramp per object sighting" (`room_model.py:50`,
#: `975-976`, `1028`): `+0.25` clipped at 1.0, a new entity starts at 0.25.
#: CARRY. **This is the brief's "+0.25 per sighting", and it is an object.**
OBJECT_SIGHTING_BOOST = 0.25

#: rules 1, "Admit threshold, objects" (`room_model.py:58`): `0.35`, with the
#: recorded reason "~2 sightings to admit (after boost)". CARRY. **This is the
#: brief's "admit at 0.35".**
OBJECT_ADMIT_TH = 0.35

#: rules 1, "Forget threshold, objects" (`room_model.py:59-60`, `1323-1337`):
#: `< 0.10` **and** `head_positions_since_seen >= 2`. CARRY. **This is the
#: brief's "forget below 0.10 across two viewpoints"** -- and BOTH halves run:
#: the viewpoint half was unsatisfiable until task 38 E.2 filled the seam, and
#: the sentence saying it could not run was left here afterwards (274 step 6).
OBJECT_FORGET_TH = 0.10

#: rules 1, same row: "'leave' is only declared when the object has been absent
#: across multiple distinct head positions over the decay window"
#: (`room_model.py:12-15`). CARRY the rule. **`object.leave` FIRES**: task 38
#: E.2 gave `Viewpoints.bump()` its caller (`body_pose.HeadPoseMotion.
#: _maybe_bump`, off a head-pose delta) and `objects.ObjectModel.tick`'s leave
#: branch is the sole writer of the rows. The sentence that stood here -- "with
#: `Viewpoints` frozen at one, `object.leave` can never fire ... Part D must
#: either bring a pose or drop the clause" -- was written before that landing
#: and read as a present tense for a month after it (corrected 274 step 6).
OBJECT_LEAVE_HEAD_POSITIONS = 2

#: RRRobot's object TTL, kept for the derivation.
OBJECT_TTL_S_AT_RRROBOT = 300.0

#: **RE-DERIVED, 300 s -> 60 s.** rules 1, "Linear decay, objects", port note:
#: "re-derive: the reason is 'stationary robot', which the hexapod is not". The
#: reason, in full:
#:
#:     "Raised 60->300s (2026-06-18): **the robot is stationary in a
#:      mostly-static room**, so a remembered object is almost certainly still
#:      where it was -- a long memory is honest" (`room_model.py:51-56`)
#:
#: Every word of that is a premise about a robot bolted to a desk. The hexapod
#: walks: `REWRITE-PLAN.md` Phase 6's gate is "the robot walks to a named
#: place in the map ... and the room model survives a translation".
#:
#: WHY THE RAISE DOES NOT SURVIVE THE MOVE. What decays is not the object's
#: existence but the usefulness of what is remembered about it, and what is
#: remembered is **robot-relative**: rules 13, "Object entity ... bearing
#: overwritten, no EMA", with the store-mapping column "today's bearing is
#: robot-relative and stationary-only"; and rules 9's off-camera recall prints
#: it as a direction phrase under the identical premise, "**The robot is
#: stationary**, so these directions stay valid while the object is out of
#: frame". Once the base moves, a 300 s memory is not a long honest memory, it
#: is five minutes of confidently wrong directions.
#:
#: SO THE VALUE REVERTS TO THE ONE THE RAISE REPLACED: 60 s. That is the
#: minimal, defensible act -- undo the change whose sole recorded reason is
#: false here -- and not an invented number. It cannot be measured on this
#: slice: there is no base, no body pose feed and no object detector, so there
#: is nothing to measure a displacement against.
#:
#: THE SEAM, AND WHEN 300 BECOMES HONEST AGAIN. The premise is not "the robot
#: is still", it is "what is remembered stays true". A position in the **map
#: frame** (`REWRITE-PLAN.md` Phase 4, "Spatial in the map frame from the
#: start"; Phase 6, "the room model survives a translation") is true however
#: the robot moves, and the moment an entity carries one, 300 s is honest again
#: and should be restored **for entities that carry it**. That is a spatial
#: slice's decision, with a measurement behind it, and this constant is where
#: it lands.
OBJECT_TTL_S = 60.0

#: rules 1, "Per-frame boost once" (`room_model.py:884-891`): N detections of
#: one class boost that class once per frame. CARRY.
OBJECT_BOOST_ONCE_PER_FRAME = True

#: rules 1, "Object match across frames" (`room_model.py:70`, `396`,
#: `940-969`): same class and (same 4x4 grid cell **or** IoU `>= 0.25`), cell
#: wins. Port note "re-derive in the map frame" -- Part D's and the spatial
#: slice's, not this one's; the value is here so the row has a home.
#:
#: **THE IoU HALF IS CARRIED AND THE GRID HALF IS DROPPED (task 36 C.1,
#: 2026-09-13).** `OBJECT_MATCH_GRID` stays defined because the rules row it
#: comes from is still the row, and because dropping a constant silently is how
#: a re-derivation becomes unreadable -- but `objects.ObjectModel._match` no
#: longer reads it. See `OBJECT_MATCH_BEARING_RAD` for what replaced it and
#: why.
OBJECT_MATCH_IOU = 0.25
OBJECT_MATCH_GRID = 4

#: **THE ASSOCIATION TOLERANCE, MEASURED (task 36 Part C.1, 2026-09-13).**
#: `1.236 deg`, `0.021572 rad`. Two detections of one class are one object when
#: their bearings differ by less than this (and their sizes by less than
#: `OBJECT_MATCH_SIZE_RATIO`), or when their boxes overlap at
#: `OBJECT_MATCH_IOU`.
#:
#: WHAT IT REPLACES AND WHY. The 4x4 grid cell is a pan tolerance with hard
#: edges: on the 1920-wide decoded frame a cell is 480 px, so "same cell" is
#: "within the same 20-to-30 deg bucket" -- it merges a shelf and another shelf
#: a quarter of the field of view apart, and it forks one shelf into two rows
#: the moment a 1 deg drift carries its box centre over a boundary. Neither
#: failure is hypothetical: gx10-1's `entities` held **662 object rows across 26
#: labels** for a room with one shelf and one armchair
#: (`SELECT COUNT(*), COUNT(DISTINCT label) FROM entities WHERE kind='object'`,
#: 2026-09-13T21:56Z), and `object_bearing` answered `ambiguous: true` with
#: `n_matches` 23 for `shelf` (results 35, "The route answers today").
#:
#: THE DERIVATION, FROM TWO REAL QUANTITIES AND NO ROUND NUMBER.
#:
#: 1. **The bearing formula's own resolution.** The detector sees a 640-wide
#:    letterbox of the 1920-wide decoded frame (`detect_objects.letterbox`), so
#:    the smallest box step it can express is `1920/640 = 3.0` decoded px, which
#:    on the optical axis is `atan(3 / 834.515) = 0.206 deg` (`pixel_scale`).
#:    Nothing finer than that can be a real change; a tolerance below it would
#:    split one object on quantisation alone.
#: 2. **What a static object's box actually does between two detector frames
#:    with the head still**, measured on both recorded sequences
#:    (`~/bench-archive/31/34-c3-one-person` and `34-c3-enter-dwell-leave`,
#:    370 + 682 fresh frames) by `bench/36/gx10-1/object_jitter.py` and
#:    `derive_tolerance.py`. The head MOVES in both recordings, so a raw
#:    frame-to-frame delta is pan plus jitter; pan is common mode, so the
#:    per-pair median delta over every class seen once in both frames is the
#:    pan and each object's residual is what the detector did that the camera
#:    did not. "Still" is quantity 1: a pair whose common-mode pan is under
#:    0.206 deg is a pair the detector cannot tell from a still head. Over the
#:    90 same-object pairs that survive (1-D IoU >= `OBJECT_MATCH_IOU` on the
#:    two boxes, which is what makes them the same box independently of the
#:    threshold being derived), the residual is **median 0.049 deg, p95 0.892,
#:    max 1.179**; mean + 3 sd is 0.887.
#:
#: THE VALUE: `6 x 0.206 = 1.236 deg` -- the smallest whole number of the
#: detector's own resolution steps that covers every static-object jitter
#: measured (1.179 deg) and the 3-sigma bound (0.887 deg). Six steps, not the
#: observed max, because the max of a 90-pair sample is not a bound; and in
#: units of the grid step, because that is the only quantum this measurement
#: has.
#:
#: WHAT IT COSTS, SAID OUT LOUD. Two objects of one class closer together than
#: 1.236 deg AND within `OBJECT_MATCH_SIZE_RATIO` in apparent size become one
#: row: 4.3 cm apart at 2 m. And because there is still no head-pose frame
#: (`Viewpoints`, rules 12), a head pan larger than this between two detector
#: frames that also breaks the IoU clause mints a NEW row for the same physical
#: object -- the brief's own rule ("a new row needs a new bearing beyond the
#: tolerance or a new class"). The pan between two detector frames was measured
#: at p50 0.13 deg, p90 1.41 deg, max 18.28 deg, so that happens; what bounds
#: it is that the row is re-found when the head comes back, because
#: `ObjectsStage` now rehydrates the remembered objects from `entities` instead
#: of minting the room afresh on every restart (`objects.py`).
OBJECT_MATCH_BEARING_DEG = 1.236
OBJECT_MATCH_BEARING_RAD = 0.021572

#: The size half of the same rule, from the same 90 pairs: the widest a single
#: object's box was measured to change between two detector frames with the
#: head still. `1.774` is the toy aeroplane's box breathing between 2.8 and
#: 5.0 deg wide at 1-D IoU 0.54 -- the same object, so a size clause tighter
#: than this would fork it -- and it is above the 3-sigma bound (1.419), which
#: is why the measured worst case is carried rather than the sigma.
#:
#: Its job is NOT to catch jitter (the bearing clause does that). It is to keep
#: two instances of one class at nearly one bearing and very different apparent
#: size apart: a bottle on the desk in front of a bottle across the room.
OBJECT_MATCH_SIZE_RATIO = 1.774


# =========================================================================
# BRIEF 702b: THE SIGHTING, ADMIT AND FORGET NUMBERS, RE-DERIVED FOR YOLOE-26 s
# =========================================================================
#
# Scores differ between models, so the numbers above were re-derived on the
# recorded sequences for the new detector and NOT carried: 702's 133 frames
# (every 8th fresh frame of `34-c3-one-person` and `34-c3-enter-dwell-leave`,
# the 1 fps cadence), perception's own `ObjectDetector` through the 160-slot
# class input with the fixed 40, beside the live YOLO-World plan's 702 run on
# the same frames (`bench/702b/scripts/rederive.py.txt` ->
# `bench/702b/raw/rederive.json`). What came out, each one stated:
#
# * SIGHTING (`OBJECT_SIGHTING_SCORE`, the detector's score threshold): on the
#   634 boxes BOTH models found (same label, IoU >= 0.5, same frame), the live
#   model's 0.35 passes 55.7% of them, and the YOLOE score at that same
#   quantile is 0.317; the median per-box ratio YOLOE/live is 1.019. Carried
#   UP to the grid's 0.05 step so the new threshold is never looser than the
#   old: **0.35**. At it YOLOE keeps 0.651 of its boxes into the next tick
#   against the live model's 0.555.
# * ADMIT (`OBJECT_SIGHTING_BOOST` 0.25, `OBJECT_ADMIT_TH` 0.35: two sightings
#   within 9 ticks): YOLOE at 0.35 admits 50 objects from 673 boxes (7.43 per
#   100 boxes) against the live model's 47 from 456 (10.31), each admitted
#   object carrying 11.86 boxes against 8.66 -- more boxes, FEWER objects per
#   box. The two-sighting rule admits no more per box than it did, so it
#   stands: **0.25 and 0.35**.
# * FORGET (`OBJECT_FORGET_TH` 0.10: an admitted object is under it 15 ticks
#   after its last sighting at the least): of the gaps between sightings of
#   an admitted object, YOLOE's run past 15 ticks 4 times in 543 (0.7%), the
#   live model's 9 in 360 (2.5%); p90 gap 1 tick against 5. It forgets a
#   present object less often than the old model did at the same line, so
#   the line stands: **0.10**.
#
# Beside the runs: the live perception unit, the Tier A engine, and 661b-2's
# gate unit (`gates-bd8405780f`), all on gx10-1 (`bench/702b/raw/sequences.json`).
OBJECT_SIGHTING_SCORE = 0.35


# =========================================================================
# VIEWPOINTS -- the seam, and the caller that filled it (task 38 E.2)
# =========================================================================

#: RRRobot's trigger, kept for the derivation. rules 1, "What counts as a new
#: viewpoint" (`presence.py:2695-2702`, `215`): `bump_head_position()` when the
#: LK camera-motion estimate is `>= 1.0 px`.
VIEWPOINT_SHIFT_PX_AT_2304 = 1.0

#: RE-DERIVED for the decoded frame, by the same exact width ratio
#: `pixel_scale` derived in Part B.1 (1920/2304): 0.8333 px. It is derived now,
#: not when the seam is filled, because it is a pixel length carried between
#: two scalings of one field of view and that arithmetic does not depend on
#: what eventually measures the shift. **IT IS READ**: `body_pose.py` imports it
#: in `HeadPoseMotion._maybe_bump` and again in that class's `describe()`, which
#: is what task 38 E.2 promised when this said "nothing reads it today".
VIEWPOINT_SHIFT_PX = rescale_px(VIEWPOINT_SHIFT_PX_AT_2304)


@dataclass
class Viewpoints:
    """The ego-motion sanity check's counter. One viewpoint, this slice.

    rules 1: "so the room model can distinguish 'object hasn't been seen
    because the camera's been pointed elsewhere' from 'object genuinely left
    the room'" (`presence.py:2698-2701`).

    `bump()` WAS the seam and nothing called it. **Task 38 Part E.2 is its
    first caller**: `body_pose.HeadPoseMotion._maybe_bump`, off a head-pose
    delta, under this module's own `VIEWPOINT_SHIFT_PX`. The other candidate --
    a sparse-LK estimate over a retained previous frame -- still does not
    exist and is still not needed.

    With no pose (a body with no motion, a pose older than
    `body_pose.POSE_STALE_S`, a brain that has never had a `pose` frame) this
    is exactly what it always was: `index` stays 0, `since_seen` returns 0 for
    every entity, the two-viewpoint clause on `object.leave` is unsatisfiable,
    and `person.leave` -- which has no viewpoint clause at all (section 1) --
    is unaffected either way.

    UNTESTED UNTIL THE ROBOT (window 3): that the pose deltas a real head
    produces cross this threshold at a sane rate. 0.8333 px is about 0.057 deg
    of head rotation at the decoded frame's focal length, which is well inside
    the servos' own jitter, so a moving head may bump a viewpoint on nearly
    every tick and a still one on none. What that does to the object-forget
    rule cannot be judged off this box: `object_should_leave` needs two
    viewpoints AND persistence under 0.10, and the persistence term is minutes
    long, so a high bump rate cannot make an object leave early. That is the
    argument for leaving the threshold alone until it has been watched.
    """

    index: int = 0
    bumps: int = 0

    def bump(self) -> int:
        """Call when the camera has moved by >= `VIEWPOINT_SHIFT_PX`.

        Returns the new viewpoint index. Every object's
        `head_positions_since_seen` increments with it unless it was just seen
        (rules 1, `room_model.py:1282-1304`) -- that bookkeeping belongs to the
        object entity and arrives with Part D's detector.
        """
        self.index += 1
        self.bumps += 1
        return self.index

    @property
    def is_frozen(self) -> bool:
        """True while no viewpoint has ever been bumped.

        NOT "the whole slice" any more, which is what this line said: it is now
        true of a run with no pose (see the module docstring's last paragraph)
        and false from the first head-pose delta over `VIEWPOINT_SHIFT_PX`.
        """
        return self.bumps == 0

    def describe(self) -> dict[str, object]:
        return {
            "index": self.index,
            "bumps": self.bumps,
            "frozen": self.is_frozen,
            "shift_px": round(VIEWPOINT_SHIFT_PX, 4),
            "shift_px_at_2304": VIEWPOINT_SHIFT_PX_AT_2304,
            "why_frozen": (
                "no head pose (body protocol v1 carries no gaze or head_pose "
                "frame, rules 12) and no optical flow (the frame is decoded "
                "once and no previous frame is retained). One viewpoint."
            ),
        }


# =========================================================================
# the decay itself
# =========================================================================


def decay(persistence: float, dt_s: float, ttl_s: float) -> float:
    """`persistence -= dt / ttl`, floored at 0.

    One function for both kinds because the SHAPE is the thing both rows carry
    -- "Linear decay" -- and only the TTL differs. The difference that matters
    is upstream of here: an object is *boosted* by `OBJECT_SIGHTING_BOOST` and
    a person is *set* to `PERSON_SIGHTING_PERSISTENCE`. See `sight_person` and
    `sight_object`.
    """
    if ttl_s <= 0:
        raise ValueError("ttl_s must be positive")
    return max(0.0, persistence - (dt_s / ttl_s))


def sight_person(_previous: float = 0.0) -> float:
    """A person is SET to 1.0 on every sighting. rules 1; caveat 4.

    The unused argument is deliberate: it makes the call site read the same as
    `sight_object` and makes the one real difference -- that the previous value
    is discarded, not added to -- visible at the point of the difference.
    """
    return PERSON_SIGHTING_PERSISTENCE


def sight_object(previous: float) -> float:
    """An object RAMPS by +0.25 per sighting, clipped at 1.0. rules 1."""
    return min(1.0, previous + OBJECT_SIGHTING_BOOST)


def person_should_leave(age_s: float, persistence: float) -> bool:
    """rules 1, "Forget threshold, people": `age > TTL` AND `< 0.05`.

    **No viewpoint condition.** The rules file says so in the row, caveat 4
    says so again, and the "Not found" section lists "a viewpoint condition on
    `person.leave`" as something that does not exist in the source.
    """
    return age_s > PERSON_TTL_S and persistence < PERSON_FORGET_TH


def object_should_leave(persistence: float, head_positions_since_seen: int) -> bool:
    """rules 1, "Forget threshold, objects": `< 0.10` AND `>= 2` viewpoints.

    **IT RETURNS TRUE, AND THE PARAGRAPH THAT SAID OTHERWISE IS THE FINDING**
    (274 step 6, from gx10-2's reading in results 277 section 6). This said
    "Returns False for every real input on this slice, because
    `head_positions_since_seen` cannot leave 0 (`Viewpoints`)". That was true
    until task 38 E.2 and false after it: `Viewpoints.bump()` has a caller
    (`body_pose.HeadPoseMotion._maybe_bump`, off a head-pose delta over
    `VIEWPOINT_SHIFT_PX`), `objects.ObjectModel.bump_viewpoint` increments every
    unseen entity's counter on the same event, and that counter is this
    function's second argument. Its one caller --
    `objects.ObjectModel.tick`'s leave branch -- is the sole writer of the
    `object.leave` rows, of which gx10-1 counted 197,762 all-time on
    2026-10-25. A comment asserting reachability is checked against the call it
    describes, and this one was checked against nothing.

    Still False whenever there is no pose: `bump()` is never called, the
    counter stays 0, and the module docstring's last paragraph is that case.
    """
    return (persistence < OBJECT_FORGET_TH
            and head_positions_since_seen >= OBJECT_LEAVE_HEAD_POSITIONS)


def derivation_record() -> dict[str, object]:
    """The three things the brief asks of every re-derive, as data.

    Same shape as `pixel_scale.derivation_record()` so the results file, the
    tests and the ledger quote one source.
    """
    return {
        "conflict": {
            "brief": ("Part B.2: 'the persistence ramp and decay, admit at 0.35 "
                      "and forget below 0.10 across two viewpoints'"),
            "rules": ("caveat 4 + section 1: people do not ramp; set to 1.0 per "
                      "sighting; forgotten at 0.05 after the TTL; no viewpoint "
                      "condition"),
            "resolved": "rules file (it is 'the specification this slice "
                        "implements against', brief Part A); the brief's three "
                        "numbers are implemented as the OBJECT rules they are",
        },
        "viewpoints": Viewpoints().describe(),
        "constants": [
            {
                "name": "PERSON_TTL_S",
                "rules_row": 'section 1, "Linear decay, people" (room_model.py:84)',
                "port_note": "carry the shape; re-derive 60 s against the plan's "
                             "departure latency",
                "was": PERSON_TTL_S_AT_RRROBOT,
                "now": PERSON_TTL_S,
                "why": (
                    "the source's own comment records the cost of 60 ('delays "
                    "person.leave ... by up to ~30s') and no benefit beyond "
                    "'gentler'. The consumer is brain.turn.gates.n_present_from "
                    "-> solo <= 1: an over-held departure withholds the solo "
                    "bypass and runs the floor classifier, ~0.8 s per turn "
                    "(REWRITE-PLAN.md 7, Phase 2 gate). The floor on the value "
                    "is the shortest absence the tracker already covers, which "
                    "section 4 names: the 30 s graveyard resurrection window"
                ),
                "means": "person.leave delivered 42 s after the last sighting "
                         "(30 s TTL + 12 s leave hold) against RRRobot's 72 s",
            },
            {
                "name": "OBJECT_TTL_S",
                "rules_row": 'section 1, "Linear decay, objects" (room_model.py:57)',
                "port_note": "re-derive: the reason is 'stationary robot', which "
                             "the hexapod is not",
                "was": OBJECT_TTL_S_AT_RRROBOT,
                "now": OBJECT_TTL_S,
                "why": (
                    "the raise 60->300 has one recorded reason, 'the robot is "
                    "stationary in a mostly-static room', and what is remembered "
                    "is a robot-relative bearing (rules 13, rules 9). A walking "
                    "robot invalidates it. Reverting the raise is the minimal "
                    "act; 300 s becomes honest again for entities carrying a "
                    "map-frame position, which is the spatial slice's to restore"
                ),
                "means": "nothing today: no object detector runs on this slice "
                         "(Part D). The constant is derived where it can be read "
                         "beside the person rules it is confused with",
            },
            {
                "name": "VIEWPOINT_SHIFT_PX",
                "rules_row": 'section 1, "What counts as a new viewpoint" '
                             '(presence.py:2695-2702)',
                "port_note": "re-derive: the plan uses TF pose, not optical flow",
                "was": VIEWPOINT_SHIFT_PX_AT_2304,
                "now": round(VIEWPOINT_SHIFT_PX, 4),
                "why": "a pixel length at 2304 wide, carried to the 1920 decoded "
                       "frame by pixel_scale's exact width ratio (Part B.1)",
                #: **A PUBLISHED FIELD, AND IT WAS WRONG** (274 step 6). It
                #: read "nothing reads it: no pose and no optical flow, so
                #: Viewpoints.bump() is never called and VIEWPOINTS = 1" --
                #: the pre-E.2 world, served into `people.describe()` as a
                #: present tense long after contract 3.5 froze `pose`.
                "means": "read by body_pose.HeadPoseMotion._maybe_bump, which "
                         "bumps Viewpoints (and every unseen object's "
                         "head_positions_since_seen) off a head-pose delta; "
                         "VIEWPOINTS stays 1 only on a run with no pose",
            },
        ],
    }


def object_is_located(persistence: float) -> bool:
    """Is this object one the room model still believes is THERE?

    rules 1's forget threshold, read from the other side. The forget ROW
    (`object_should_leave`) needs two viewpoints and DOES fire since task 38
    E.2 -- the clause "and so cannot fire on this slice -- an admitted object
    is never *declared* gone" stood here and was the pre-E.2 world (274 step
    6). The number in it, `0.10`, is what "still there" means either way, and
    a reader deciding whether a remembered bearing is a direction or a memory
    needs that line drawn somewhere.

    It is RRRobot's own candidate rule for the reverse channel, ported:
    `resolve_object_bearing` filtered on `o.admitted and o.azimuth_rad is not
    None` (`room_model.py:1429`) where `admitted` was the LIVE model's word for
    an entity it still held -- and it held one only until the forget threshold.
    Our `entities` table cannot delete, so the same question is asked of the
    row: what persistence would the model have now?

    `brain/src/brain/console/perception_views.py` re-implements this for the
    `object_bearing` route, for the reason its alias table is re-implemented:
    the brain imports no perception module. `tests/rules/test_perception_part_d.py`
    holds the two numbers together.
    """
    return persistence >= OBJECT_FORGET_TH


__all__ = [
    "IN_VIEW_GRACE_S", "OBJECT_SIGHTING_SCORE",
    "OBJECT_ADMIT_TH", "OBJECT_BOOST_ONCE_PER_FRAME", "OBJECT_FORGET_TH",
    "OBJECT_LEAVE_HEAD_POSITIONS", "OBJECT_MATCH_BEARING_DEG",
    "OBJECT_MATCH_BEARING_RAD", "OBJECT_MATCH_SIZE_RATIO",
    "OBJECT_MATCH_GRID", "OBJECT_MATCH_IOU", "object_is_located",
    "OBJECT_SIGHTING_BOOST", "OBJECT_TTL_S", "OBJECT_TTL_S_AT_RRROBOT",
    "PERSON_FORGET_TH", "PERSON_SIGHTING_PERSISTENCE", "PERSON_TTL_S",
    "PERSON_TTL_S_AT_RRROBOT", "VIEWPOINT_SHIFT_PX", "VIEWPOINT_SHIFT_PX_AT_2304",
    "Viewpoints", "decay", "derivation_record", "object_should_leave",
    "person_should_leave", "sight_object", "sight_person",
]
