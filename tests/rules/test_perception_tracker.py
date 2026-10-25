"""Task 31 Part B.2: the tracker, the anonymous ledger and the room model's
person half, against `docs/rules/perception.md` sections 1, 2, 3, 4, 5, 6, 7
and caveats 4, 8, 9, 10, 13.

OFFLINE AND MODEL-FREE, like B.1's. No ONNX file is opened, no GPU is touched
and no camera is polled; detections are built by hand with the real
`Detection`/`Pose`/`Face` types so the seam B.1 published is the seam that is
tested, and embeddings are 8-d unit vectors because cosine does not care how
many dimensions it is taken over.

THE SEVEN THINGS THESE TESTS EXIST TO PIN:

  1. **People do not ramp** (caveat 4). The brief asks for the object rules by
     name; section 1 and caveat 4 say a person is SET to 1.0 and forgotten at
     0.05 with NO viewpoint condition. Both sets of rules are implemented, on
     the entity kind each belongs to, and these tests hold them apart.
  2. **The two re-derived TTLs**, with the arithmetic of the chain they sit in.
  3. **`IOU_MATCH` is re-derived and `RESURRECT_IOU` is not**, because the
     stale reason caveat 9 flags describes only one of the two places the
     source used one number.
  4. **The combined threshold is derived, not ported**: `T = beta x
     EMBEDDING_MERGE_THRESHOLD`.
  5. Section 2's state machine in order, including the guard's asymmetry:
     `unknown_stable` is demoted without motion, `known` is not.
  6. Section 5's ledger: the mint boundary keeps the id, the wake fires once
     per person, and an empty tick clears the live tokens (FATAL-1).
  7. **Caveat 8 all the way down**: a frozen camera ages tracks, clears tokens
     and empties the room at exactly the rate a dark one does.
"""

from __future__ import annotations

import numpy as np
import pytest
from perception.align import Pose
from perception.detect_faces import Detection
from perception.faces_stage import Face, FrameFaces
from perception.gallery import Match
from perception.people import (
    IDENTITY_LINGER_S,
    PERSON_ENTER_REFRACTORY_S,
    PERSON_LEAVE_HOLD_S,
    REGREET_AFTER_SECONDS,
    ROOM_EVENT_TYPES,
    PeopleModel,
    PersonsStage,
    entity_key,
    may_mint_for,
)
from perception.persistence import (
    IN_VIEW_GRACE_S,
    OBJECT_ADMIT_TH,
    OBJECT_FORGET_TH,
    OBJECT_SIGHTING_BOOST,
    OBJECT_TTL_S,
    OBJECT_TTL_S_AT_RRROBOT,
    PERSON_FORGET_TH,
    PERSON_TTL_S,
    PERSON_TTL_S_AT_RRROBOT,
    Viewpoints,
    decay,
    object_should_leave,
    person_should_leave,
    sight_object,
    sight_person,
)
from perception.persons import (
    ABSORB_MIN_COS,
    ANON_THETA,
    ANON_THETA_BRACKET,
    ANON_THETA_PRE,
    ANON_WAKE_DWELL_S,
    DWELL_CONTINUOUS_GAP_S,
    K_PROTOTYPES,
    MINT_FRAMES,
    MINT_WINDOW_S,
    AnonLedger,
    Observation,
)
from perception.pixel_scale import MIN_BBOX_MOTION_PX, MIN_BBOX_MOTION_SAMPLES
from perception.track import (
    ASSIGN_ALPHA_IOU,
    ASSIGN_BETA_EMBEDDING,
    ASSIGN_COMBINED_THRESHOLD,
    ATTENTION_AWAY_MIN_S,
    ATTENTION_MIN_SAMPLES,
    ATTENTION_WINDOW_S,
    ATTENTION_YAW_HYST,
    ATTENTION_YAW_MAX,
    EMBEDDING_MERGE_GRAVEYARD_S,
    EMBEDDING_MERGE_THRESHOLD,
    IOU_MATCH,
    IOU_MATCH_AT_RRROBOT,
    KNOWN_MIN_AGE_S,
    LABEL_AGREEMENT,
    LABEL_AGREEMENT_HOLD,
    LABEL_MIN_MEAN_CONF,
    LABEL_MIN_MEAN_CONF_HOLD,
    NEW_TRACK_NMS_IOU,
    RESURRECT_IOU,
    RESURRECT_MIN_COS,
    RESURRECT_WINDOW_S,
    STATUS_IDENTIFYING,
    STATUS_KNOWN,
    STATUS_UNKNOWN_STABLE,
    TRACK_TTL_S,
    UNKNOWN_STABLE_SECONDS,
    WINDOW_SECONDS,
    YAW_BUCKET_NAMES,
    YAW_DIST_EDGES,
    YAW_TALLY_CAP,
    NoCameraMotion,
    TrackManager,
    YawTally,
    displacement_for_iou,
)

from perception import people as people_mod

TICK = 0.125  # 8 Hz, the pull rate Part A runs at


# ------------------------------------------------------------------ helpers


from tests.rules.wake_kinds import (  # noqa: E402
    arrivals,
    one_arrival_per_pid,
    speaking,
)


def unit(*values: float) -> np.ndarray:
    v = np.asarray(values, dtype=np.float32)
    return v / float(np.linalg.norm(v))


A = unit(1, 0, 0, 0, 0, 0, 0, 0)
B = unit(0, 1, 0, 0, 0, 0, 0, 0)
A_ISH = unit(0.95, 0.32, 0, 0, 0, 0, 0, 0)     # cos ~0.948 with A


#: TASK 112 C.13: THE REAL `Match`, NOT A STAND-IN OF THE SAME NAME.
#:
#: This was a hand-written `_Match` carrying the five fields the tracker happened
#: to read, and when `Match` gained `gap` the stub did not: three tests raised
#: `AttributeError: '_Match' object has no attribute 'gap'`. That is the
#: hand-written-fixture fault in its purest form -- a reader's stub shaped like
#: the writer's type, diverging the moment the type moves -- and the temptation
#: was to soften the tracker with `getattr(det.match, "gap", None)`, which would
#: have let the NEXT divergence pass in silence. Building it from the real class
#: makes that impossible: a field added to `Match` is a field this fixture has.
#: TASK 113 B.3: AN OBSERVATION AS `PeopleModel.tick` BUILDS ONE.
#:
#: `may_mint` is derived from a track STATUS through the product's own
#: `may_mint_for`, never written as a literal here. A fixture that said
#: `may_mint=True` would be asserting a fact about a track it does not have, and
#: would go on asserting it after the product's rule changed -- the eight
#: hand-written `Match` stubs of task 112 C.13, in a predicate instead of a type.
#:
#: The default status is `unknown_stable`: these tests drive the ledger's mint
#: ARITHMETIC (eight hits in five seconds, the clustering, the hysteresis bar),
#: and their subject is a face that has already been seen to move. A phantom case
#: passes `status=STATUS_IDENTIFYING` and says so.
def obs(key: str, embedding, *, status: str = STATUS_UNKNOWN_STABLE, **kw):
    return Observation(key, embedding, may_mint=may_mint_for(status), **kw)


def _match(label: str, score: float, *, gap: float | None = None) -> Match:
    return Match(label=label, key=label, score=score, best=score, n_compared=1,
                 gap=gap)


def face(x: float = 100.0, y: float = 100.0, s: float = 200.0, *,
         emb=None, label: str | None = None, cos: float = 0.0,
         gap: float | None = None,
         yaw: float = 0.1, roll: float = 0.0) -> Face:
    det = Detection(
        bbox=(x, y, x + s, y + s), score=0.9,
        landmarks=np.zeros((5, 2), dtype=np.float32),
        pose=Pose(yaw_ratio=yaw, eye_roll_deg=roll),
        admitted=True, identifiable=True,
    )
    return Face(detection=det, embedding=emb,
                match=_match(label, cos, gap=gap) if label else None)


def run(mgr: TrackManager, faces, now: float):
    result = mgr.assign(list(faces), now)
    mgr.update(now, result)
    return result


def _minted(mgr: TrackManager, prefix: str = "pid") -> None:
    """Task 35 Part B.1: stand in for the ledger's word -- the IDENTITY side.

    These tests drive the tracker WITHOUT a ledger (no embeddings, no
    `PersonsStage`), so the attestation `people.PersonsStage.update_stage`
    would make is made here, by hand and visibly, rather than by a default
    that would hide the floor.

    TASK 35 PART C SPLIT WHAT THIS USED TO STAND IN FOR. A minted pid is the
    ledger's answer about WHO, and since Part C's correction it is no longer
    what admits a track to `entities` -- `_present` below is. Both are kept,
    separately, because a test that needs one and not the other is exactly the
    test the split exists for.
    """
    for track in mgr.live():
        if track.pid is None:
            track.pid = f"{prefix}{track.track_id}"
        track.pid_minted = True


def _present(mgr: TrackManager, now: float) -> None:
    """Task 35 Part C: stand in for the ledger-free PRESENCE evidence.

    `PeopleModel.admitted` counts `MINT_FRAMES` detections inside
    `MINT_WINDOW_S` on one track. A test that drives `mgr.assign` once has one
    detection, so it fills the rest of the window here -- at the tick rate, as
    the camera would have delivered them, ending at `now` so the track's own
    `_prune` keeps them.
    """
    from perception.persons import MINT_FRAMES

    for track in mgr.live():
        for i in range(MINT_FRAMES):
            track.seen_at.appendleft(now - i * TICK)


# =====================================================================
# 1. THE CONFLICT: people do not ramp (caveat 4, section 1)
# =====================================================================


def test_a_person_is_set_to_one_on_every_sighting_and_never_ramps():
    """caveat 4: "**People do not ramp.** The plan's '+0.25 per sighting' ...
    are **object** rules; a person is set to 1.0 on every sighting"."""
    assert sight_person(0.0) == 1.0
    assert sight_person(0.9) == 1.0
    # and the object rule, on an object, is the brief's number
    assert sight_object(0.0) == OBJECT_SIGHTING_BOOST == 0.25
    assert sight_object(0.9) == 1.0


def test_a_person_is_forgotten_at_zero_point_zero_five_not_the_briefs_zero_one():
    """section 1, "Forget threshold, people": `age > TTL` AND `< 0.05`.
    caveat 4: "forget below 0.10" is the OBJECT number, and it is."""
    assert PERSON_FORGET_TH == 0.05
    assert OBJECT_FORGET_TH == 0.10
    assert OBJECT_ADMIT_TH == 0.35
    assert person_should_leave(PERSON_TTL_S + 1, 0.04) is True
    assert person_should_leave(PERSON_TTL_S + 1, 0.06) is False    # 0.06 < 0.10
    assert person_should_leave(PERSON_TTL_S - 1, 0.0) is False     # the age clause


def test_person_leave_has_no_viewpoint_condition_and_object_leave_does():
    """section 1 and the rules file's "Not found" list: "a viewpoint condition
    on `person.leave`" does not exist. `person_should_leave` takes no viewpoint
    argument at all -- the rule cannot be given one by accident."""
    import inspect

    assert list(inspect.signature(person_should_leave).parameters) == [
        "age_s", "persistence"]
    assert "head_positions_since_seen" in inspect.signature(object_should_leave).parameters


def test_object_leave_needs_two_viewpoints_and_bump_is_what_supplies_them():
    """THE RULE, BOTH ARMS, AND THE SEAM THAT FEEDS IT -- all these four lines
    ever asserted. Renamed 274 step 6 from `..._can_never_fire_this_slice`,
    whose prose said `object.leave` is unsatisfiable: false since task 38 E.2."""
    vp = Viewpoints()
    assert vp.is_frozen and vp.index == 0
    assert object_should_leave(0.0, vp.index) is False
    assert object_should_leave(0.0, 2) is True          # the rule itself is right
    assert vp.bump() == 1 and not vp.is_frozen          # the seam works when fed


# =====================================================================
# 2. THE TWO RE-DERIVED TTLs
# =====================================================================


def test_person_ttl_is_re_derived_to_the_graveyard_window_not_ported():
    """section 1's port note: "re-derive 60 s against the plan's departure
    latency". The floor is the shortest absence the tracker already covers,
    which section 4 names: the 30 s graveyard resurrection window."""
    assert PERSON_TTL_S_AT_RRROBOT == 60.0
    assert PERSON_TTL_S == 30.0 == RESURRECT_WINDOW_S
    # persistence crosses 0.05 just before the age clause binds, so the leave
    # is declared by the age clause at the TTL and not earlier.
    assert decay(1.0, 0.95 * PERSON_TTL_S, PERSON_TTL_S) == pytest.approx(0.05)
    assert person_should_leave(PERSON_TTL_S + 1e-3, 0.0) is True


def test_the_whole_departure_chain_is_forty_two_seconds_against_seventy_two():
    """TRACK_TTL 4.0 s -> person TTL -> the 12 s leave hold."""
    assert TRACK_TTL_S == 4.0
    assert PERSON_LEAVE_HOLD_S == 12.0
    assert PERSON_TTL_S + PERSON_LEAVE_HOLD_S == 42.0
    assert PERSON_TTL_S_AT_RRROBOT + PERSON_LEAVE_HOLD_S == 72.0


def test_object_ttl_reverts_the_stationary_robot_raise():
    """section 1's port note: "the reason is 'stationary robot', which the
    hexapod is not". The raise 60->300 is undone; nothing is invented."""
    assert OBJECT_TTL_S_AT_RRROBOT == 300.0
    assert OBJECT_TTL_S == 60.0


# =====================================================================
# 3. IOU_MATCH re-derived; RESURRECT_IOU deliberately not (caveat 9)
# =====================================================================


def test_iou_match_is_re_derived_for_the_eight_hertz_tick():
    """caveat 9: the reason cites 500 ms ticks, the old tick was 250 ms, ours
    is 125 ms. `IoU = (s-d)/(s+d)`, so the same physical head speed at half the
    tick is half the displacement, which is 0.5 and not 0.2."""
    assert IOU_MATCH_AT_RRROBOT == 0.2
    assert IOU_MATCH == 0.5
    assert displacement_for_iou(0.2) == pytest.approx(2 / 3)
    assert displacement_for_iou(0.5) == pytest.approx(1 / 3)
    # the same tolerated speed: 0.667 sides per 250 ms == 0.333 per 125 ms
    assert (displacement_for_iou(0.2) / 0.25) == pytest.approx(
        displacement_for_iou(0.5) / 0.125)


def test_the_resurrection_gate_stays_at_zero_point_two():
    """The tick-rate argument has no purchase on a bbox up to 30 s old, so the
    constant is SPLIT rather than re-derived with `IOU_MATCH`."""
    assert RESURRECT_IOU == 0.2
    assert RESURRECT_IOU != IOU_MATCH


def test_the_combined_threshold_is_beta_times_the_embedding_merge_threshold():
    """Re-derived, not ported: the cosine-only edge of the live gate must admit
    what the embedding merge would join afterwards anyway."""
    assert ASSIGN_ALPHA_IOU == 0.4
    assert ASSIGN_BETA_EMBEDDING == 0.6
    assert EMBEDDING_MERGE_THRESHOLD == 0.5
    assert ASSIGN_COMBINED_THRESHOLD == pytest.approx(
        ASSIGN_BETA_EMBEDDING * EMBEDDING_MERGE_THRESHOLD)
    assert ASSIGN_ALPHA_IOU + ASSIGN_BETA_EMBEDDING == pytest.approx(1.0)


def test_the_bbox_motion_bar_comes_from_pixel_scale_and_is_not_re_derived_again():
    """The brief: "`MIN_BBOX_MOTION_PX` is already re-derived in
    `pixel_scale.py` (4.167 px @1920x1080) -- use that module"."""
    import perception.track as track_mod

    assert MIN_BBOX_MOTION_PX == pytest.approx(4.1666, abs=1e-3)
    assert MIN_BBOX_MOTION_SAMPLES == 4
    assert track_mod.MIN_BBOX_MOTION_PX is MIN_BBOX_MOTION_PX


# =====================================================================
# 4. Every carried constant, with its row
# =====================================================================


def test_every_carried_constant_is_the_carried_value():
    assert WINDOW_SECONDS == 10.0                      # rules 2, voting window
    assert (KNOWN_MIN_AGE_S, LABEL_AGREEMENT, LABEL_MIN_MEAN_CONF) == (2.0, 0.70, 0.40)
    assert (LABEL_AGREEMENT_HOLD, LABEL_MIN_MEAN_CONF_HOLD) == (0.50, 0.30)
    assert UNKNOWN_STABLE_SECONDS == 3.0
    assert (ATTENTION_YAW_MAX, ATTENTION_YAW_HYST) == (0.35, 0.12)
    assert ATTENTION_WINDOW_S == 1.5 and ATTENTION_MIN_SAMPLES == 2
    assert NEW_TRACK_NMS_IOU == 0.4                    # rules 4, Phase 3
    assert (RESURRECT_WINDOW_S, RESURRECT_MIN_COS) == (30.0, 0.40)
    assert EMBEDDING_MERGE_GRAVEYARD_S == 120.0
    assert IN_VIEW_GRACE_S == 4.0                      # rules 1
    assert IDENTITY_LINGER_S == 600.0                  # rules 6
    # TASK 35 PART B.1: `PERSON_ENTER_STABLE_S` (3.0) IS GONE, and the row it
    # pinned is now pinned in one place, `persons.py`. The tracker's admission
    # floor is the anonymous ledger's mint floor -- 8 consistent hits within
    # 5.0 s -- so there is no second number here to keep equal to it. rules 5's
    # 12 s leave hold is untouched.
    assert PERSON_LEAVE_HOLD_S == 12.0                 # rules 5
    assert not hasattr(people_mod, "PERSON_ENTER_STABLE_S"), (
        "the 3.0 s unknown-enter hold was deleted in task 35 Part B.1; a "
        "re-added constant here is a second floor again")
    assert (MINT_FRAMES, MINT_WINDOW_S) == (8, 5.0)    # rules 5, `Mint`
    assert PERSON_ENTER_REFRACTORY_S == IDENTITY_LINGER_S == 600.0
    assert REGREET_AFTER_SECONDS == 300.0              # rules 7
    assert ROOM_EVENT_TYPES == ("person.enter", "person.leave",
                                "person.identity_resolved", "scene.lighting_change")


def test_the_attention_window_is_carried_as_seconds_not_six_frames():
    """rules 3's port note is "carry as **seconds**". Six frames would be
    0.75 s at our tick and a twitchier flag; 1.5 s is the same head movement
    RRRobot medianed."""
    assert ATTENTION_WINDOW_S == pytest.approx(6 * 0.25)
    assert ATTENTION_WINDOW_S / TICK == pytest.approx(12.0)


# =====================================================================
# 5. Section 2's state machine
# =====================================================================


def _known_track(mgr: TrackManager, *, label: str = "ryan", cos: float = 0.6,
                 seconds: float = 3.0, start: float = 1000.0):
    t = start
    while t <= start + seconds:
        run(mgr, [face(emb=A, label=label, cos=cos)], t)
        t += TICK
    return mgr.live()[0], t


def test_strict_entry_needs_two_seconds_seventy_percent_and_mean_cosine_forty():
    mgr = TrackManager()
    track, _ = _known_track(mgr, seconds=1.5)
    assert track.status != STATUS_KNOWN           # under 2.0 s
    track, _ = _known_track(TrackManager(), seconds=2.5)
    assert (track.status, track.label) == (STATUS_KNOWN, "ryan")


def test_a_mean_cosine_under_the_floor_never_enters():
    mgr = TrackManager()
    track, _ = _known_track(mgr, cos=0.39, seconds=4.0)
    assert track.status != STATUS_KNOWN


def test_the_hysteresis_hold_keeps_only_the_same_label():
    mgr = TrackManager()
    track, t = _known_track(mgr, seconds=2.5)
    assert track.status == STATUS_KNOWN
    # borderline frames: 60 % agreement at mean 0.35 -- below strict entry,
    # above the hold. rules 2: "Prevents flicker when a few borderline frames
    # slip through ... Only the *same* label is held".
    track.votes.clear()
    for i in range(10):
        track.vote("ryan" if i < 6 else None, 0.35 if i < 6 else 0.0, t)
    track.recompute(t)
    assert (track.status, track.label) == (STATUS_KNOWN, "ryan")
    # the same evidence for a DIFFERENT label does not hold
    track.votes.clear()
    for i in range(10):
        track.vote("sam" if i < 6 else None, 0.35 if i < 6 else 0.0, t)
    track.recompute(t)
    assert track.status != STATUS_KNOWN


def test_unknown_stable_needs_three_seconds_and_seventy_percent_none_share():
    mgr = TrackManager()
    t = 1000.0
    # a face that moves, so the motion guard is satisfied (below)
    for i in range(40):
        run(mgr, [face(x=100 + 3 * i, emb=A)], t)
        t += TICK
    track = mgr.live()[0]
    assert track.motion_validated is True
    assert track.status == STATUS_UNKNOWN_STABLE
    assert track.age_s(t) >= UNKNOWN_STABLE_SECONDS


def test_the_motion_guard_demotes_unknown_stable_and_never_demotes_known():
    """rules 2: "`unknown_stable` with `motion_validated=False` is forced back
    to `identifying` with no label; **`known` is never demoted**" -- because
    "Recognition is a far stronger real-face signal than motion"."""
    still = TrackManager()
    t = 1000.0
    for _ in range(40):                       # a perfectly still face
        run(still, [face(emb=A)], t)
        t += TICK
    track = still.live()[0]
    assert track.motion_validated is False
    assert track.status == STATUS_IDENTIFYING          # demoted by the guard

    known = TrackManager()
    ktrack, _ = _known_track(known, seconds=3.0)       # also perfectly still
    assert ktrack.motion_validated is False
    assert ktrack.status == STATUS_KNOWN               # NOT demoted


def test_a_face_that_was_not_embedded_injects_no_none_vote():
    """rules 2, "Inline embed failure": "no None injection that could flip a
    known track to unknown_stable"."""
    mgr = TrackManager()
    t = 1000.0
    run(mgr, [face(emb=None)], t)
    assert len(mgr.live()[0].votes) == 0
    run(mgr, [face(emb=A)], t + TICK)
    assert len(mgr.live()[0].votes) == 1


# =====================================================================
# 6. Section 3: attention as a median yaw ratio
# =====================================================================


def test_attention_is_the_median_yaw_ratio_with_hysteresis():
    """rules 3's angle hysteresis, UNCHANGED by task 227 act two.

    The third leg used to be 12 ticks (1.5 s) past the hysteresis bar and
    asserted the flag False. Act two adds a minimum AWAY-TIME
    (`ATTENTION_AWAY_MIN_S`), so 1.5 s past the bar no longer ends the
    episode and the leg is extended past the debounce. The leg that this test
    is ABOUT -- a median between 0.35 and 0.47 not ending the episode -- is
    untouched, and `test_the_angle_hysteresis_and_the_time_debounce_are_two_
    knobs` below is what tells the two mechanisms apart.
    """
    mgr = TrackManager()
    t = 1000.0
    for _ in range(6):                     # looking at the camera
        run(mgr, [face(emb=A, yaw=0.1)], t)
        t += TICK
    track = mgr.live()[0]
    assert track.attentive is True
    for _ in range(12):                    # a glance away, inside the hysteresis
        run(mgr, [face(emb=A, yaw=ATTENTION_YAW_MAX + 0.05)], t)
        t += TICK
    assert track.attentive is True
    assert track.attention_away_since is None, (
        "a median inside the angle hysteresis is not an away reading and "
        "must not start act two's timer")
    away_bar = ATTENTION_YAW_MAX + ATTENTION_YAW_HYST + 0.05
    for _ in range(12):                    # past 0.35 + 0.12, 1.5 s of it
        run(mgr, [face(emb=A, yaw=away_bar)], t)
        t += TICK
    assert track.attentive is True, (
        "1.5 s past the bar is inside ATTENTION_AWAY_MIN_S -- act two")
    #: Past the debounce, in the TRACKER'S OWN CLOCK: `t` is the only clock
    #: `run` hands `assign`/`update`, and the round trip is asserted against
    #: `attention_away_since + ATTENTION_AWAY_MIN_S` below, never against this
    #: process's wall clock.
    while track.attentive:
        run(mgr, [face(emb=A, yaw=away_bar)], t)
        t += TICK
        assert t < 1000.0 + ATTENTION_AWAY_MIN_S + 10.0, "the flag never dropped"
    assert track.attentive is False


def test_attention_holds_its_value_below_the_minimum_sample_count():
    mgr = TrackManager()
    run(mgr, [face(emb=A, yaw=0.05)], 1000.0)
    assert len(mgr.live()[0].yaws) < ATTENTION_MIN_SAMPLES
    assert mgr.live()[0].attentive is False


# ---------------------------------------------------------------- task 227
# ACT TWO: the minimum away-time, and ACT ONE: the median on a surface.
#
# WHAT MAKES EACH OF THESE FAIL, read before what makes it pass:
#   * the debounce test fails if `_update_attention` drops the flag on the
#     first above-bar window (the pre-227 behaviour) -- driven as a flap
#     shorter than `ATTENTION_AWAY_MIN_S` producing a flip;
#   * the two-knobs test fails if either knob is removed: delete the angle
#     hysteresis and the 0.40 leg starts the timer; delete the debounce and
#     the 0.60 leg ends the episode in 1.5 s;
#   * the published-median test fails if `yaw_median` is left at a previous
#     tick's value (driven by a tick that computes none) or is 0.0-by-default
#     on a tick that computed nothing;
#   * the distribution test fails if the tally counts a per-FRAME ratio rather
#     than the decision-window median (the frames differ from their median by
#     construction in its fixture), and if a band is dropped from the dict.


def test_a_flap_shorter_than_the_away_minimum_is_the_same_episode():
    """ACT TWO, the whole point. A drop and a return inside
    `ATTENTION_AWAY_MIN_S` produces NO flip at all: it is one episode
    continuing, not two episodes with a gap.

    REVERSE-APPLY shows a 0.89 s flap (the shortest of his 31 measured
    episodes) counting as its own episode, which is the behaviour this
    replaces.
    """
    mgr = TrackManager()
    t = 1000.0
    away = ATTENTION_YAW_MAX + ATTENTION_YAW_HYST + 0.2
    flips = 0

    def tick(yaw: float) -> None:
        nonlocal t, flips
        before = mgr.live()[0].attentive if mgr.live() else False
        run(mgr, [face(emb=A, yaw=yaw)], t)
        after = mgr.live()[0].attentive
        flips += int(before != after)
        t += TICK

    for _ in range(24):                   # 3 s of looking: the episode opens
        tick(0.1)
    track = mgr.live()[0]
    assert track.attentive is True
    assert flips == 1, "the rising edge is one flip"

    #: A FLAP: away for 0.89 s (7 ticks), the shortest hold in the 31
    #: episodes measured on his track 2026-10-18, then back.
    for _ in range(7):
        tick(away)
    assert track.attentive is True, "the flag must hold through a 0.875 s away"
    for _ in range(24):
        tick(0.1)
    assert track.attentive is True
    assert flips == 1, (
        "a drop and a return inside the debounce must produce no flip: "
        f"saw {flips}")
    assert track.attention_away_since is None, (
        "an attentive reading cancels the away period outright")


def test_the_away_minimum_is_measured_in_the_trackers_own_clock():
    """A TIMING ARM STATES WHOSE CLOCK ITS STAMP IS BUILT IN.

    `run` hands `assign` and `update` one float, `t`, and
    `_update_attention` reads no clock of its own, so
    `attention_away_since` is in that domain and nothing here is compared
    against this process's wall clock. The round trip asserted is the
    subject's own `attention_away_since + ATTENTION_AWAY_MIN_S`: the flag is
    still attentive on the last tick strictly before it and not attentive on
    the first tick at or after it.
    """
    mgr = TrackManager()
    t = 1000.0
    away = ATTENTION_YAW_MAX + ATTENTION_YAW_HYST + 0.2
    for _ in range(24):
        run(mgr, [face(emb=A, yaw=0.1)], t)
        t += TICK
    track = mgr.live()[0]
    assert track.attentive is True

    #: The timer starts on the tick whose MEDIAN first rises past the bar,
    #: which is several ticks after the first away FRAME: the median is over
    #: `ATTENTION_WINDOW_S`, so one away frame among a window of attentive
    #: ones does not move it. The fixture reads the anchor off the subject
    #: rather than predicting which tick it lands on.
    first_away_tick = None
    while track.attention_away_since is None:
        assert t < 1000.0 + 60.0, "the median never rose past the bar"
        first_away_tick = t
        run(mgr, [face(emb=A, yaw=away)], t)
        t += TICK
    assert track.attention_away_since == first_away_tick, (
        "the anchor is the tick the median rose, in the clock that tick was "
        f"handed: {track.attention_away_since} against {first_away_tick}")
    assert track.attentive is True, "the episode is held open, not ended"
    deadline = track.attention_away_since + ATTENTION_AWAY_MIN_S

    last_attentive_at = None
    dropped_at = None
    while dropped_at is None:
        assert t < first_away_tick + ATTENTION_AWAY_MIN_S + 5.0, "never dropped"
        at = t
        run(mgr, [face(emb=A, yaw=away)], t)
        t += TICK
        if track.attentive:
            last_attentive_at = at
        else:
            dropped_at = at

    assert last_attentive_at is not None
    assert last_attentive_at < deadline, (
        f"held attentive at {last_attentive_at} which is at or past the "
        f"subject's own deadline {deadline}")
    assert dropped_at >= deadline, (
        f"dropped at {dropped_at}, before the subject's own deadline {deadline}")
    #: And one tick of slack is all the grid can cost: the drop is on the
    #: first tick at or after the deadline, not later.
    assert dropped_at - deadline < TICK + 1e-9


def test_the_angle_hysteresis_and_the_time_debounce_are_two_knobs():
    """`ATTENTION_YAW_HYST` is NOT made redundant by act two, and this is the
    fixture where removing either one changes the answer.

    A median of 0.40 is above `ATTENTION_YAW_MAX` 0.35 and below the
    hysteresis bar 0.47: the angle knob says it is not an away reading at
    all, so no timer starts and the episode never ends however long it holds.
    A median of 0.60 is above both: the timer starts and the episode ends
    after `ATTENTION_AWAY_MIN_S`. Delete the angle hysteresis and the first
    leg ends the episode; delete the debounce and the second ends it in 1.5 s.
    """
    mgr = TrackManager()
    t = 1000.0
    for _ in range(24):
        run(mgr, [face(emb=A, yaw=0.1)], t)
        t += TICK
    track = mgr.live()[0]
    assert track.attentive is True

    inside = 0.40
    assert ATTENTION_YAW_MAX < inside < ATTENTION_YAW_MAX + ATTENTION_YAW_HYST
    held_for = 3.0 * ATTENTION_AWAY_MIN_S
    end = t + held_for
    while t < end:
        run(mgr, [face(emb=A, yaw=inside)], t)
        t += TICK
    assert track.attentive is True, (
        "a median inside the angle hysteresis never ends an episode, however "
        "long it holds -- that is the angle knob, not the time knob")
    assert track.attention_away_since is None

    outside = 0.60
    assert outside > ATTENTION_YAW_MAX + ATTENTION_YAW_HYST
    #: AND THE SECOND LEG IS ASSERTED ON ITS TIMING, not only on its end
    #: state. The first cut of this arm ran until the flag dropped and
    #: asserted False, which pre-227 code also satisfies (it drops on the
    #: first above-bar window) -- a green-first arm for half of what the
    #: docstring claims, caught by reverse-applying act two and watching this
    #: one pass. The drop must take at least the away minimum.
    leg_started = t
    end = t + ATTENTION_AWAY_MIN_S + 3.0
    while t < end and track.attentive:
        run(mgr, [face(emb=A, yaw=outside)], t)
        t += TICK
    assert track.attentive is False, (
        "a median past the hysteresis bar does end the episode, after the "
        "away minimum -- that is the time knob")
    assert t - leg_started >= ATTENTION_AWAY_MIN_S, (
        "the episode ended in "
        f"{t - leg_started:.3f} s, under ATTENTION_AWAY_MIN_S "
        f"{ATTENTION_AWAY_MIN_S}: the time knob is not holding")


def test_the_decision_window_median_is_published_on_the_track():
    """ACT ONE at the writer: `Track.yaw_median` is the value `median <= bar`
    acted on THIS tick, and `None` when no median was computed.

    A tick below `ATTENTION_MIN_SAMPLES` must leave `None` and not a stale
    value from an earlier tick: a reader cannot tell a stale median from a
    fresh one, and the flag's own early return is exactly the state this
    `None` records.
    """
    mgr = TrackManager()
    t = 1000.0
    run(mgr, [face(emb=A, yaw=0.1)], t)
    track = mgr.live()[0]
    assert len(track.yaws) < ATTENTION_MIN_SAMPLES
    assert track.yaw_median is None, "one yaw is not a reading"

    t += TICK
    run(mgr, [face(emb=A, yaw=0.3)], t)
    assert track.yaw_median == pytest.approx(0.2), (
        "the median of (0.1, 0.3) over the 1.5 s window")

    #: THE ONE VALUE THE THRESHOLD ACTS ON. The flag agrees with the
    #: published median against the live bar, by construction rather than by
    #: a second comparison in the test.
    bar = ATTENTION_YAW_MAX + ATTENTION_YAW_HYST if track.attentive else ATTENTION_YAW_MAX
    assert (track.yaw_median <= bar) is track.attentive

    #: A tick with no detection computes nothing once the window drains, and
    #: the stashed median goes back to ABSENT rather than lingering.
    t += ATTENTION_WINDOW_S + TICK
    run(mgr, [], t)
    assert track.yaw_median is None, (
        "a tick that computed no median must publish None, not the last one")


def test_the_tracker_tallies_the_medians_not_the_frames():
    """ACT ONE's distribution counts the DECISION-WINDOW MEDIAN, which is the
    quantity the threshold acts on, and not the per-frame ratio.

    The expectation is BUILT FROM THE SUBJECT'S OWN PER-TICK
    `Track.yaw_median`, collected tick by tick, rather than from this test's
    arithmetic about the window's length -- which is how the first cut of this
    fixture was wrong (a 1.5 s window at a 0.125 s tick holds 13 samples, not
    12, so an alternating fixture's median alternates with the parity rather
    than settling).

    The DISCRIMINATION is asserted, not assumed: the same frames tallied
    per-FRAME give a different distribution, so a tracker that counted frames
    would fail this.
    """
    mgr = TrackManager()
    t = 1000.0
    frames: list[float] = []
    expected = YawTally()
    for i in range(40):
        yaw = 0.10 if i % 2 else 0.50
        run(mgr, [face(emb=A, yaw=yaw)], t)
        frames.append(yaw)
        #: Read off the writer's own field, the one the comparison acted on.
        if mgr.live()[0].yaw_median is not None:
            expected.add(mgr.live()[0].yaw_median)
        t += TICK

    dist = mgr.yaw_dist
    assert dist.n == expected.n == 39, (
        "one median per tick that computed one: 40 ticks, the first below "
        f"ATTENTION_MIN_SAMPLES, saw n={dist.n}")
    assert dist.buckets() == expected.buckets(), (
        f"the tally is not the per-tick medians: {dist.buckets()} against "
        f"{expected.buckets()}")
    assert dist.median() == expected.median()
    assert sum(dist.buckets().values()) == dist.n, "the bands must sum to n"
    assert set(dist.buckets()) == set(YAW_BUCKET_NAMES), (
        "every band is always a key, at zero if nothing landed in it")

    #: AND THE FIXTURE DISCRIMINATES. A tally of the frames themselves is a
    #: different distribution, so this test can tell the two apart.
    per_frame = YawTally()
    for yaw in frames:
        per_frame.add(yaw)
    assert per_frame.buckets() != dist.buckets(), (
        "the fixture cannot tell a frame tally from a median tally, so it "
        "proves nothing about which one the tracker counts")


def test_the_tally_separates_absent_from_a_frontal_zero():
    """A published ratio that is ABSENT must be distinguishable from a
    published 0.0 (a perfectly frontal head). `median()` is `None` for the
    first and 0.0 for the second, and `n` is the independent witness.
    """
    empty = YawTally()
    assert empty.median() is None and empty.n == 0
    assert empty.buckets() == {name: 0 for name in YAW_BUCKET_NAMES}

    frontal = YawTally()
    frontal.add(0.0)
    assert frontal.median() == 0.0 and frontal.n == 1
    assert frontal.buckets()["le_020"] == 1
    #: And the two are not equal under any reader that checks the pair, which
    #: is the distinction a `.get(key, 0.0)` destroys.
    assert (empty.median(), empty.n) != (frontal.median(), frontal.n)


def test_the_tally_is_bounded_and_its_median_is_exact_to_the_step():
    """A not-attentive state can hold for hours at 8 Hz, so the tally is a
    counter and not a list. The key space is bounded by `YAW_TALLY_CAP` over
    the step whatever the duration, and the median is still a value that was
    really tallied.
    """
    tally = YawTally()
    for i in range(20_000):
        tally.add((i % 1000) / 1000.0)
    assert tally.n == 20_000
    assert len(tally.counts) <= int(YAW_TALLY_CAP / 0.001) + 1
    assert tally.median() in tally.counts, (
        "the published median must be a value the threshold could have "
        "compared, not the mean of two keys")

    #: A non-finite ratio is not a reading. `Track.yaw_ratio` defaults to
    #: `inf`, so this is the value a caller that stopped filtering would send.
    bad = YawTally()
    bad.add(float("inf"))
    bad.add(float("nan"))
    assert bad.n == 0 and bad.median() is None

    #: Over the cap everything lands in one over-bucket rather than growing
    #: the key space without limit.
    over = YawTally()
    over.add(YAW_TALLY_CAP + 50.0)
    assert over.n == 1 and over.median() == YAW_TALLY_CAP
    assert over.buckets()["gt_047"] == 1


def test_the_bands_are_ryans_threshold_table_and_todays_two_bars():
    """The published bands are not a choice of the tally's: they are the
    values Ryan's threshold table is to be read at (0.30 / 0.25 / 0.20,
    RYAN-DECISIONS 93) plus the live enter bar and the live hysteresis bar, so
    a day of counts IS the table with no interpolation."""
    assert YAW_DIST_EDGES == (0.20, 0.25, 0.30, ATTENTION_YAW_MAX,
                              ATTENTION_YAW_MAX + ATTENTION_YAW_HYST)
    assert len(YAW_BUCKET_NAMES) == len(YAW_DIST_EDGES) + 1
    #: `<=` on each edge, matching `median <= bar` at the live comparison, so
    #: a ratio exactly AT a threshold is counted on the attentive side of it.
    for edge, name in zip(YAW_DIST_EDGES, YAW_BUCKET_NAMES, strict=False):
        tally = YawTally()
        tally.add(edge)
        assert tally.buckets()[name] == 1, (edge, name, tally.buckets())


def test_the_away_minimum_is_the_value_the_derivation_names():
    """The knob's own value, pinned so a change has to be a deliberate edit
    to a test that names the measurement it rests on.

    10.0 s: the design's own "a look" opening already names 10 s not-attentive
    as the bar for a NEW look (`docs/rules/perception.md` section 3's
    `person.attentive_flip` row; `PeopleModel._attention_flips`' docstring),
    and his 31 measured episodes of 2026-10-18 replayed through this code at
    this value become 26 -- five merged, every one of them itself a look under
    10 s. (Arithmetic on the raw gaps says six; the sixth is the first
    episode's gap, and an episode with no predecessor has nothing to merge
    into. The product's count is the one in the record.) 12 s is the first
    value that merges a sustained look, and takes two of 21 s and over.

    AND `ATTENTION_YAW_MAX` STAYS AT 0.35 IN THIS TASK: the cone narrows only
    after a day of his real desk posture, on Ryan's word on the table.
    `test_every_carried_constant_is_the_carried_value` pins the two carried
    constants; this says in one place that act two did not move them.
    """
    assert ATTENTION_AWAY_MIN_S == 10.0
    assert (ATTENTION_YAW_MAX, ATTENTION_YAW_HYST) == (0.35, 0.12)


# =====================================================================
# 7. Section 4: the four phases
# =====================================================================


def test_phase_one_matches_a_moving_face_to_its_own_track():
    mgr = TrackManager()
    t = 1000.0
    for i in range(10):
        run(mgr, [face(x=100 + 20 * i, emb=A)], t)
        t += TICK
    assert len(mgr.live()) == 1
    assert mgr.births == 1


def test_phase_three_drops_a_split_detection_and_absorbs_an_overlapping_one():
    """rules 4, Phase 3: overlapping a MATCHED live track at IoU > 0.4 is
    dropped ("SCRFD emitted TWO boxes for one face this tick"); overlapping an
    UNMATCHED one is absorbed into it."""
    mgr = TrackManager()
    t = 1000.0
    run(mgr, [face(x=100, emb=A)], t)
    t += TICK
    # two boxes for one face: the second overlaps the now-matched track
    r = run(mgr, [face(x=100, emb=A), face(x=110, emb=A)], t)
    assert r.nms_dropped == 1
    assert len(mgr.live()) == 1


def test_phase_two_resurrects_a_dead_track_and_guards_a_known_one():
    mgr = TrackManager()
    t = 1000.0
    run(mgr, [face(x=100, emb=A)], t)
    tid = mgr.live()[0].track_id
    t += TRACK_TTL_S + TICK
    run(mgr, [], t)                                    # aged into the graveyard
    assert tid in mgr.graveyard
    t += 1.0
    r = run(mgr, [face(x=105, emb=A)], t)              # same place, same face
    assert r.resurrected == [tid]

    # a KNOWN dead track needs cos >= 0.40 as well: a different face standing
    # in the same place must not inherit the identity.
    mgr2 = TrackManager()
    t = 2000.0
    track, t = _known_track(mgr2, seconds=2.5, start=t)
    ktid = track.track_id
    t += TRACK_TTL_S + TICK
    run(mgr2, [], t)
    assert ktid in mgr2.graveyard
    t += 1.0
    r = run(mgr2, [face(x=100, emb=B)], t)             # cos(A, B) = 0
    assert r.resurrected == []


def test_a_dead_track_older_than_the_resurrection_window_is_not_resurrected():
    mgr = TrackManager()
    t = 1000.0
    run(mgr, [face(emb=A)], t)
    t += TRACK_TTL_S + TICK
    run(mgr, [], t)
    t += RESURRECT_WINDOW_S + 1.0
    r = run(mgr, [face(emb=A)], t)
    assert r.resurrected == [] and r.born


def test_the_embedding_merge_never_joins_two_faces_seen_in_one_frame():
    """rules 4: "a merge candidate must NOT be another currently-detected track
    ... **Two faces detected in the same frame are two distinct people by
    construction**". Identical twins in one frame stay two people."""
    mgr = TrackManager()
    t = 1000.0
    for _ in range(20):
        run(mgr, [face(x=100, emb=A), face(x=600, emb=A)], t)   # same embedding
        t += TICK
    assert len(mgr.live()) == 2


def test_the_embedding_merge_joins_an_orphan_fork_the_way_a_head_pan_makes_one():
    """The fork `NoCameraMotion` accepts: a track orphaned by a jump, a fresh
    track at the new position, re-joined at cos >= 0.5 with the OLDER
    `first_seen` surviving."""
    mgr = TrackManager()
    t = 1000.0
    for _ in range(4):
        run(mgr, [face(x=100, emb=A)], t)
        t += TICK
    first_seen = mgr.live()[0].first_seen
    run(mgr, [face(x=1200, emb=A_ISH)], t)      # a jump no IoU can bridge
    t += TICK
    run(mgr, [face(x=1200, emb=A_ISH)], t)
    assert len(mgr.live()) == 1
    assert mgr.live()[0].first_seen == first_seen


def test_a_track_is_aged_out_after_four_seconds_of_misses():
    mgr = TrackManager()
    t = 1000.0
    run(mgr, [face(emb=A)], t)
    t += TRACK_TTL_S - TICK
    run(mgr, [], t)
    assert len(mgr.live()) == 1
    t += 2 * TICK
    r = run(mgr, [], t)
    assert r.aged_out and not mgr.live()


def test_camera_motion_compensation_is_identity_and_says_why():
    motion = NoCameraMotion()
    assert motion.shift(1000.0) == (0.0, 0.0)
    why = motion.describe()["why"]
    assert "no head pose" in why and "rules 12" in why


# =====================================================================
# 8. Section 5: the anonymous ledger
# =====================================================================


def test_theta_is_carried_as_an_untuned_seed_inside_its_recorded_bracket():
    """caveat 13: "**`ANON_THETA = 0.48` was never tuned**". It cannot be tuned
    here (no labelled faces) so it is carried, labelled, and bracketed."""
    assert ANON_THETA == 0.48
    assert ANON_THETA_BRACKET == (0.38, 0.5)
    assert ANON_THETA_BRACKET[0] <= ANON_THETA <= ANON_THETA_BRACKET[1]
    assert ANON_THETA_PRE == pytest.approx(0.40)
    assert "UNTUNED SEED" in AnonLedger().describe()["theta_is"]


def test_eight_hits_in_five_seconds_mint_a_person_and_the_id_survives():
    """rules 5, "Mint": "the provisional id **becomes** the pid ... so every
    downstream key ... stays continuous across the mint boundary"."""
    ledger = AnonLedger()
    t = 1000.0
    first = ledger.assign_tick([obs("t1", A)], t)["t1"]
    for _ in range(MINT_FRAMES - 1):
        t += TICK
        token = ledger.assign_tick([obs("t1", A)], t)["t1"]
    assert token == first                       # the id never changed
    assert token in ledger.persons
    assert ledger.minted == 1
    assert (MINT_FRAMES - 1) * TICK < MINT_WINDOW_S


def test_an_empty_tick_clears_the_live_tokens():
    """rules 5, "Occupancy", code-review FATAL-1: "an empty tick must clear
    `_live_tokens`, or `unknown_count` freezes ... permanently defeating the
    voice gate's nobody-visible drop". Caveat 8, one layer up."""
    ledger = AnonLedger()
    t = 1000.0
    for _ in range(MINT_FRAMES):
        ledger.assign_tick([obs("t1", A)], t)
        t += TICK
    assert ledger.unknown_count == 1
    ledger.assign_tick([], t + TICK)
    assert ledger.unknown_count == 0
    assert ledger.live_tokens == set()


def test_one_wake_per_person_at_twenty_seconds_of_dwell_and_only_once():
    ledger = AnonLedger()
    t = 1000.0
    while t < 1000.0 + ANON_WAKE_DWELL_S - 1.0:
        ledger.assign_tick([obs("t1", A)], t)
        assert ledger.due_wakes(t) == []
        t += TICK
    while t < 1000.0 + ANON_WAKE_DWELL_S + 1.0:
        ledger.assign_tick([obs("t1", A)], t)
        t += TICK
    wakes = ledger.due_wakes(t)
    assert len(wakes) == 1 and wakes[0].kind == f"unknown:{wakes[0].pid}:dwell"
    ledger.mark_wake_fired(wakes[0].pid, t)
    assert ledger.due_wakes(t) == []
    # and a track fork does not fire a second one: the wake is keyed on the pid
    t += TICK
    ledger.assign_tick([obs("a-brand-new-track-id", A)], t)
    assert ledger.due_wakes(t) == []


def test_a_wake_only_fires_for_a_person_who_is_still_in_the_room():
    """rules 5: "from live tokens only"."""
    ledger = AnonLedger()
    t = 1000.0
    while t < 1000.0 + ANON_WAKE_DWELL_S + 1.0:
        ledger.assign_tick([obs("t1", A)], t)
        t += TICK
    ledger.assign_tick([], t)              # they left before 20 s was noticed
    assert ledger.due_wakes(t) == []


def test_a_gap_over_five_seconds_restarts_the_visit():
    ledger = AnonLedger()
    t = 1000.0
    for _ in range(MINT_FRAMES):
        ledger.assign_tick([obs("t1", A)], t)
        t += TICK
    pid = next(iter(ledger.persons))
    t += DWELL_CONTINUOUS_GAP_S + 1.0
    ledger.assign_tick([obs("t1", A)], t)
    assert ledger.persons[pid].dwell_s(t) == pytest.approx(0.0, abs=1e-6)


def test_the_bank_learns_conservatively_and_stays_capped():
    """rules 5, "Absorb": learn only at cos >= 0.6, `K = 12`. "match
    generously, learn conservatively -- the anti-drift defense"."""
    ledger = AnonLedger()
    t = 1000.0
    for _ in range(MINT_FRAMES):
        ledger.assign_tick([obs("t1", A)], t)
        t += TICK
    person = ledger.persons[next(iter(ledger.persons))]
    assert len(person.prototypes) <= K_PROTOTYPES
    before = len(person.prototypes)
    # a face that matches (above theta) but not well enough to learn from
    boundary = unit(0.5, 0.866, 0, 0, 0, 0, 0, 0)         # cos 0.5 with A
    assert ANON_THETA <= 0.5 < ABSORB_MIN_COS
    ledger.assign_tick([obs("t1", boundary)], t)
    assert len(person.prototypes) == before

    for i in range(40):                                    # many distinct poses
        t += TICK
        ledger.assign_tick([obs("t1", A, yaw_ratio=0.05 * (i % 15),
                                        eye_roll_deg=3.0 * (i % 15),
                                        brightness=0.1 * (i % 9))], t)
    assert len(person.prototypes) <= K_PROTOTYPES


# =====================================================================
# 9. The room model: keying, hysteresis, linger
# =====================================================================


def test_the_entity_key_prefers_a_name_then_a_pid_then_a_track_id():
    """rules 5, "Room-model keying", the 2026-07-11 phantom-flap fix for "the
    7-rows-for-1-human / 8-enter flood"."""
    mgr = TrackManager()
    now = 1000.0
    run(mgr, [face(emb=A)], now)
    track = mgr.live()[0]
    # TASK 149: `entity_key` takes the caller's clock, because its top rung
    # asks `carried_identity(now)`. This track was never `known`-then-lost, so
    # it has no linger and every rung answers exactly as it did before.
    assert entity_key(track, now) == f"tr:{track.track_id}"
    track.pid = "abc123"
    assert entity_key(track, now) == "anon:abc123"
    track.status, track.label = STATUS_KNOWN, "ryan"
    assert entity_key(track, now) == "id:ryan"


def test_one_human_stays_one_row_as_the_key_migrates():
    mgr = TrackManager()
    model = PeopleModel()
    t = 1000.0
    run(mgr, [face(emb=A)], t)
    track = mgr.live()[0]
    track.pid, track.pid_minted = "abc123", True   # the ledger minted them
    _present(mgr, t)                               # task 35 C: and it is seen
    model.tick([track], t)
    assert len(model.entities) == 1
    assert list(model.entities) == ["anon:abc123"]
    t += TICK
    track.misses = 0
    model.tick([track], t)
    assert len(model.entities) == 1 and "anon:abc123" in model.entities
    track.status, track.label = STATUS_KNOWN, "ryan"
    t += TICK
    model.tick([track], t)
    assert len(model.entities) == 1 and "id:ryan" in model.entities


def test_an_unknown_enter_waits_for_the_ledgers_mint_and_not_for_a_timer():
    """TASK 35 PART B.1, and this test replaces `..._is_held_three_seconds`.

    The rule it asserted is gone: there is no 3.0 s hold. A track becomes a
    person on the evidence the ledger needs to mint its pid, and nothing else,
    so a track the ledger has not spoken for never enters -- for three seconds,
    for thirty, or for ever.
    """
    mgr = TrackManager()
    model = PeopleModel()
    t = 1000.0
    kinds: list[str] = []
    seen = 0
    while t < 1030.0:                       # ten times the old hold
        run(mgr, [face(emb=A)], t)
        # TASK 35 PART C AMENDS WHAT THIS TEST CAN ASSERT, and the amendment
        # is the correction itself. Part B.1 asserted that a track the ledger
        # never spoke for NEVER enters -- "for three seconds, for thirty, or
        # for ever" -- and that sentence was the defect: the only real person
        # it describes is one in profile, past rules 4's yaw gate, who the
        # embedder is never allowed to look at. Presence is now served on
        # detections, so what survives of this test is the half that was
        # always right: there is no TIMER. The eighth detection admits, the
        # seventh does not, and no amount of elapsed time does it on its own.
        if seen < MINT_FRAMES - 1:
            seen += 1
            kinds += [e.type for e in model.tick(mgr.live(), t)]
            assert model.entities == {}, (
                f"{seen} detections opened a row before the floor")
        else:
            # Detections stop arriving; the track coasts on its TTL, which is
            # where a timer would have entered it and a counter does not.
            for track in mgr.live():
                track.misses = 0            # still live, simply not re-detected
            kinds += [e.type for e in model.tick([], t)]
        t += TICK
    assert "person.enter" not in kinds, (
        "a track that never reached the floor entered the room on a timer")
    assert model.entities == {}, "and it must not even have a row"
    assert model.not_admitted > 0

    # Now the detections arrive, which is the only thing that changes.
    track = mgr.live()[0]
    track.pid, track.pid_minted = "abc123", True
    _present(mgr, t)
    kinds = [e.type for e in model.tick(mgr.live(), t)]
    assert kinds.count("person.enter") == 1
    assert list(model.entities) == ["anon:abc123"]


def test_a_departure_is_declared_at_the_ttl_and_delivered_after_the_hold():
    mgr = TrackManager()
    model = PeopleModel()
    t = 1000.0
    while t < 1005.0:
        run(mgr, [face(emb=A)], t)
        _minted(mgr)                           # task 35 B.1: the ledger's word
        model.tick(mgr.live(), t)
        t += TICK
    left = 1005.0
    kinds: list[tuple[float, str]] = []
    while t < left + PERSON_TTL_S + PERSON_LEAVE_HOLD_S + 2.0:
        run(mgr, [], t)
        kinds += [(t, e.type) for e in model.tick(mgr.live(), t)]
        t += TICK
    leaves = [at for at, kind in kinds if kind == "person.leave"]
    assert len(leaves) == 1
    assert leaves[0] - left == pytest.approx(
        PERSON_TTL_S + PERSON_LEAVE_HOLD_S, abs=0.5)


def test_a_re_enter_cancels_the_leave_hold():
    """rules 5: leaves are "held `12.0 s` and cancelled by a re-enter"."""
    mgr = TrackManager()
    model = PeopleModel()
    t = 1000.0
    while t < 1005.0:
        run(mgr, [face(emb=A)], t)
        _minted(mgr)
        model.tick(mgr.live(), t)
        t += TICK
    while t < 1005.0 + PERSON_TTL_S + 2 * TICK:      # into the hold
        run(mgr, [], t)
        model.tick(mgr.live(), t)
        t += TICK
    assert any(e.leave_pending_since for e in model.entities.values())
    kinds: list[str] = []
    while t < 1005.0 + PERSON_TTL_S + PERSON_LEAVE_HOLD_S + 2.0:
        run(mgr, [face(emb=A)], t)                   # they came back
        _minted(mgr)
        kinds += [e.type for e in model.tick(mgr.live(), t)]
        t += TICK
    assert "person.leave" not in kinds


def test_the_event_queue_is_capped_at_five_hundred():
    model = PeopleModel()
    assert model.events.maxlen == 500


def test_occupancy_counts_each_person_once_and_never_double_counts_a_name():
    """`brain/src/brain/turn/gates.py:481`: `n_present = people + unknowns`, and
    `:804`: `solo = n_present <= 1`. One human must be one."""
    model = PeopleModel()
    mgr = TrackManager()
    run(mgr, [face(x=100, emb=A), face(x=900, emb=B)], 1000.0)
    known, stranger = mgr.live()
    known.pid, known.status, known.label = "abc123", STATUS_KNOWN, "ryan"
    stranger.pid, stranger.pid_minted = "def456", True     # task 35 B.1
    _present(mgr, 1000.0)                                  # task 35 C
    model.tick([known, stranger], 1000.0)
    assert model.names(1000.0) == ["ryan"]
    assert model.unknowns(1000.0, ["abc123", "def456"]) == 1      # not 2
    snap = model.snapshot(1000.0, live_tokens=["abc123", "def456"])
    assert snap["n_present"] == 2


def test_occupancy_does_not_flap_across_a_stale_tick():
    """The reason `unknowns` counts entities in view and not this tick's live
    tokens: at 8 Hz about a quarter of ticks carry no fresh frame (caveat 8 is
    why they still reach the room model), and a token count would flap 1, 0, 1
    several times a second under `solo = n_present <= 1`."""
    clock = [1000.0]
    faces = _StubFaces()
    stage = PersonsStage(faces, clock=lambda: clock[0])
    counts = set()
    before_mint = set()
    for i in range(40):
        if i % 3 != 2:                 # two fresh ticks, then a stale one
            faces.see([face(emb=A)])
        else:
            faces.freeze(TICK)
        stage.assign_stage(None)
        stage.update_stage(None)
        clock[0] += TICK
        n = stage.snapshot()["n_present"]
        (counts if stage.ledger.persons else before_mint).add(n)
    # TASK 35 PART B.1 ADDED THE FIRST HALF OF THIS ASSERTION. Until the ledger
    # mints, the room is EMPTY: a face the ledger has not spoken for is not a
    # person in `entities`, so `n_present` reads 0 for the first second or so
    # of a new face where it used to read 1 from the very first frame. That is
    # the floor, and it is asserted here rather than tolerated.
    #: **THIS FIXTURE NEVER MINTS NOW, AND THE ASSERTION SAYS SO.**
    #:
    #: `face(emb=A)` is one bbox for forty ticks, so after task 113 B.3 (Ryan,
    #: 2026-09-28) it is a photograph and the ledger never speaks for it. The old
    #: assertion was `before_mint == {0}` on the reading that "until the ledger
    #: mints, the room is EMPTY" -- which was true when the mint arrived about a
    #: second in. It no longer does, and the room is NOT empty: admission counts
    #: detections, so `n_present` goes to 1 and stays there with no pid behind it.
    #:
    #: That is Ryan's accepted trade, visible as an assertion: "counted present
    #: but never get an id". The thing this test is actually for -- no flap across
    #: a stale tick -- is asserted on the sequence being monotone rather than on
    #: the pid arriving: 0 before admission, 1 after, and never back to 0.
    assert counts == set(), "a motionless face was minted"
    assert before_mint == {0, 1}, before_mint
    assert stage.snapshot()["n_present"] == 1, "the last tick lost the person"
    assert stage.ledger.describe()["counters"]["mint_withheld"] >= 1


# =====================================================================
# 10. Caveat 8, end to end through both new stages
# =====================================================================


class _StubFaces:
    """A `FaceStage` seen through the one attribute B.2 reads."""

    def __init__(self) -> None:
        self.last = FrameFaces(fresh=False, camera="ok", age_s=float("inf"))
        self.frame = None

    def see(self, faces, camera: str = "ok") -> None:
        self.last = FrameFaces(fresh=True, camera=camera, age_s=0.0, faces=list(faces))

    def freeze(self, age: float) -> None:
        self.last = FrameFaces(fresh=False, camera="frozen", age_s=age)

    def dark(self, age: float) -> None:
        self.last = FrameFaces(fresh=False, camera="dark", age_s=age)


def _drive(stage: PersonsStage, clock: list[float], seconds: float, action) -> None:
    end = clock[0] + seconds
    while clock[0] < end:
        action()
        stage.assign_stage(None)
        stage.update_stage(None)
        clock[0] += TICK


def test_a_frozen_camera_empties_the_room_exactly_as_a_dark_one_does():
    """caveat 8: "A 304 streak looks like presence ... a camera that freezes on
    one frame keeps everyone present until the fetch errors." Not here."""
    out = {}
    for name, blind in (("frozen", "freeze"), ("dark", "dark")):
        clock = [1000.0]
        faces = _StubFaces()
        stage = PersonsStage(faces, clock=lambda c=clock: c[0])
        _drive(stage, clock, 5.0, lambda f=faces: f.see([face(emb=A)]))
        assert stage.people.entities, f"{name}: nobody entered"
        blind_at = clock[0]
        _drive(stage, clock, PERSON_TTL_S + PERSON_LEAVE_HOLD_S + 2.0,
               lambda f=faces, b=blind, c=clock, a=blind_at: getattr(f, b)(c[0] - a))
        assert stage.people.entities == {}, f"{name}: the room never emptied"
        assert stage.ledger.unknown_count == 0
        out[name] = [e["type"] for e in
                     (ev.as_dict() for ev in stage.people.events)]
    assert out["frozen"] == out["dark"]


def test_the_two_stages_carry_the_names_the_rules_files_phase_table_uses():
    """rules 10, "Tick phases": "fetch, decode, motion, detect, identify,
    **assign**, **update**, publish"."""
    stage = PersonsStage(_StubFaces())
    assert [s.name for s in stage.stages()] == ["assign", "update"]


def test_the_whole_path_runs_and_produces_one_person_one_pid_one_wake():
    clock = [1000.0]
    faces = _StubFaces()
    stage = PersonsStage(faces, clock=lambda: clock[0])
    _drive(stage, clock, ANON_WAKE_DWELL_S + 2.0,
           lambda: faces.see([face(x=100 + (clock[0] * 37) % 200, emb=A)]))
    snap = stage.snapshot(clock[0])
    assert snap["n_present"] == 1
    assert len(snap["persons"]["persons"]) == 1
    wakes = stage.take_wakes()
    # TASK 210: ONE SPEECH ACT, not one wake. The visit now also mints a
    # silent `arrival:anon:<pid>` that ends sleep and says nothing, and the
    # planning session withdrew "one wake of any kind per visit" when it
    # ruled on the five tests this one is among. Both are pinned: the speaker
    # is the dwell wake, and the arrival is latched to one per pid.
    spoke = speaking(wakes)
    assert len(spoke) == 1 and spoke[0]["kind"].endswith(":dwell"), (
        [w["kind"] for w in wakes])
    assert len(arrivals(wakes)) <= 1, [w["kind"] for w in wakes]
    one_arrival_per_pid(wakes)
    assert stage.take_wakes() == []
    assert [e["type"] for e in snap["events"]] == ["person.enter"]


# =====================================================================
# 10. task 111: the `tr:` -> `anon:` edge
# =====================================================================


def _migrate_a_track_from_tr_to_anon():
    """One human, driven up the first rung of rules 5's ladder.

    Born `tr:<track_id>` with no pid, then the ledger mints one and the row
    migrates to `anon:<pid>`. This is the transition the store recorded
    nowhere: 86 `tr:` episodes on gx10-1, none of them joinable to what they
    became.
    """
    mgr = TrackManager()
    model = PeopleModel()
    t = 1000.0
    run(mgr, [face(emb=A)], t)
    track = mgr.live()[0]
    _present(mgr, t)
    events = list(model.tick([track], t))
    tr_key = f"tr:{track.track_id}"
    assert tr_key in model.entities, list(model.entities)
    # ... and now the ledger speaks for them
    track.pid, track.pid_minted = "abc123", True
    t += TICK
    track.misses = 0
    events = list(model.tick([track], t))
    return model, events, tr_key


def test_the_tr_to_anon_migration_records_the_key_it_came_from():
    """TASK 111. One field, `was_key`, at the moment both keys exist.

    `anon:` -> `id:` has carried `was_key` since task 35 (426 rows on gx10-1);
    this rung carried nothing, so the console's person story -- which joins on
    exactly that field -- could not see across it.
    """
    model, events, tr_key = _migrate_a_track_from_tr_to_anon()
    assert list(model.entities) == ["anon:abc123"], list(model.entities)
    migrated = [e for e in events if e.type == "person.key_migrated"]
    assert len(migrated) == 1, [e.type for e in events]
    edge = migrated[0]
    assert edge.key == "anon:abc123"
    assert edge.detail["was_key"] == tr_key
    assert edge.pid == "abc123"


def test_the_tr_to_anon_migration_is_not_an_identity_resolution():
    """No identity was resolved: the person is still a stranger, with a pid.

    Two things are asserted and the second is the one that matters. It does not
    emit `person.identity_resolved` -- and it is NOT in `ROOM_EVENT_TYPES`, so
    ROOM.md gains no line saying a stranger's track id became a stranger's pid.
    What the robot is told about its own room does not change because an audit
    field was added.
    """
    from perception.people import ROOM_EVENT_TYPES

    _, events, _ = _migrate_a_track_from_tr_to_anon()
    assert not [e for e in events if e.type == "person.identity_resolved"]
    assert "person.key_migrated" not in ROOM_EVENT_TYPES


def test_the_anon_to_id_rung_is_unchanged_and_emits_exactly_one_event():
    """The rung above keeps its own event and does not gain a second one."""
    mgr = TrackManager()
    model = PeopleModel()
    t = 1000.0
    run(mgr, [face(emb=A)], t)
    track = mgr.live()[0]
    track.pid, track.pid_minted = "abc123", True
    _present(mgr, t)
    model.tick([track], t)
    assert list(model.entities) == ["anon:abc123"]
    track.status, track.label = STATUS_KNOWN, "ryan"
    t += TICK
    track.misses = 0
    events = list(model.tick([track], t))
    kinds = [e.type for e in events if e.type.startswith("person.")]
    assert kinds.count("person.identity_resolved") == 1, kinds
    assert "person.key_migrated" not in kinds, kinds
    resolved = next(e for e in events if e.type == "person.identity_resolved")
    assert resolved.detail["was_key"] == "anon:abc123"


# ------------------------------------------- C.13: the resolution's evidence

def _resolve_ryan(*, cos: float = 0.62, gap: float | None = 0.31,
                  seconds: float = 4.0) -> list:
    """Drive `TrackManager` and `PeopleModel.tick` until Ryan's key resolves.

    **BY CALLING THE WRITER**, which here means both of them: the vote window and
    the status machine are `TrackManager`'s, the event is `PeopleModel`'s, and the
    numbers on the row have to survive the whole path. A hand-built `Track` with
    `confidence` set would assert that the dict is copied, which is not the claim.
    """
    mgr, model = TrackManager(), PeopleModel()
    t, events = 1000.0, []
    emb = np.zeros(512, dtype=np.float32)
    emb[0] = 1.0
    end = t + seconds
    while t < end:
        t += 0.25
        result = mgr.assign([face(emb=emb, label="Ryan", cos=cos, gap=gap)], t)
        mgr.update(t, result)
        events.extend(model.tick(mgr.live(), t))
    return [e for e in events if e.type == "person.identity_resolved"]


def test_a_resolution_carries_the_window_that_decided_it():
    """**TASK 112 C.13.** The event carried `identity`, `pid` and `was_key` and
    nothing else, so a resolution was an assertion with no score attached and the
    426 rows on gx10-1 cannot be sorted into the confident ones and the coin
    tosses. Ryan's reading of them is that most were false, and nobody moves
    `MATCH_THRESHOLD` off 0.4 on that sentence alone.
    """
    resolved = _resolve_ryan()
    assert resolved, "precondition: the track resolved to Ryan"
    detail = resolved[-1].detail

    assert detail["was_key"].startswith(("tr:", "anon:")), detail["was_key"]
    #: The window's four, and `vote_n <= vote_total` is the invariant that says
    #: they came from one window rather than two.
    assert detail["vote_total"] >= 1
    assert 1 <= detail["vote_n"] <= detail["vote_total"]
    assert detail["agreement"] == pytest.approx(
        detail["vote_n"] / detail["vote_total"], abs=1e-4)
    assert detail["confidence"] == pytest.approx(0.62, abs=1e-3), (
        "the mean cosine of the winning label's votes")
    #: The matcher's two, from the Match the last vote came from.
    assert detail["match_score"] == pytest.approx(0.62, abs=1e-4)
    assert detail["match_gap"] == pytest.approx(0.31, abs=1e-4)
    #: Counts and scores only: no text but the identity that was already there.
    assert set(detail) == {"was_key", "confidence", "vote_n", "vote_total",
                           "agreement", "match_score", "match_gap"}


def test_the_agreement_falls_when_the_window_disagrees():
    """A mean says nothing about consistency, which is the whole reason
    `agreement` is on the row: the same `confidence` at 1.0 agreement and at a
    third is two different claims about whether he was in the room. Driven by
    feeding unnamed frames between the named ones so the window holds both."""
    mgr, model = TrackManager(), PeopleModel()
    t, events = 1000.0, []
    emb = np.zeros(512, dtype=np.float32)
    emb[0] = 1.0
    for i in range(24):
        t += 0.25
        #: Every third frame embeds and the gallery does not name it -- a real
        #: `None` vote, which is what `track.vote`'s docstring calls "embedded,
        #: and the gallery did not name it".
        named = i % 3 != 2
        result = mgr.assign([face(emb=emb, label="Ryan" if named else None,
                                 cos=0.62 if named else 0.0)], t)
        mgr.update(t, result)
        events.extend(model.tick(mgr.live(), t))
    resolved = [e for e in events if e.type == "person.identity_resolved"]
    assert resolved, "precondition"
    detail = resolved[-1].detail
    assert detail["vote_n"] < detail["vote_total"], "the None votes are in the window"
    assert 0.5 < detail["agreement"] < 1.0, detail["agreement"]
    #: ...and the mean is unmoved by them, which is exactly why the mean alone
    #: could not have told anybody this.
    assert detail["confidence"] == pytest.approx(0.62, abs=1e-3)


def test_a_one_label_gallery_leaves_the_gap_null_and_not_zero():
    """A gap of zero is a dead heat -- two identities scoring the same -- and a
    gallery with one label has no second identity at all. Writing 0 for that
    would be the badge-reading-0 fault on the one field that exists to price
    `MATCH_THRESHOLD`."""
    detail = _resolve_ryan(gap=None)[-1].detail
    assert detail["match_gap"] is None
    assert detail["match_score"] == pytest.approx(0.62, abs=1e-4)
