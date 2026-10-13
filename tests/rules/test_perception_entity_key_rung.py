"""Task 149: rules 5's ladder goes DOWN, and what that cost Ryan.

HIS WORDS, 2026-10-09: the robot stopped tracking his face. The measured
symptom is a head that looks away from a face it is looking straight at, and
the measured mechanism is a ROSTER KEY, not a missing person: perception
carried him under `anon:450ed9` while his conversational focus history lived
under `id:Ryan`, so the social layer's `best_focus` asked `focus_of` for a key
with no history, got 0.0, and `render` fell through both Follow arms into
Explore with no log line. Twelve instances with a live face
(`last_face_delivery_age_s` <= 2.0 s), nine reading `policy explore`.

THE LADDER'S OWN DOCSTRING ASSERTED THE OPPOSITE OF THE DATA. It said "an
entity only ever migrates *up* the list as evidence improves". Over all 1,311
key migrations this store has held: 466 UP, 681 DOWN, 164 lateral -- 52.0%
down. The two columns of the DOWN half have two different causes and this file
drives both on the real stage:

  CAUSE A, `id: -> anon:` (252 all-time).  The gallery vote lets go,
     `track.py`'s identity-linger clause makes the track `uncertain` with
     `label = None` while `was_known_as` stays "Ryan", and `entity_key`'s top
     rung read the STATUS WORD. `track.carried_identity(now)` answers "Ryan"
     at the same instant. **FIXED 2026-10-13**: the top rung asks
     `carried_identity(now)`, with `now` threaded from the caller.

  CAUSE B, `anon: -> tr:` (429 all-time).  `track.pid = token if minted else
     None` overwrote the pid unconditionally every tick under a comment two
     lines down reading "Sticky by design: once minted, always minted", so an
     unminted provisional cluster id took away a pid the track already held.
     **Fixed**, and red first.

THE TRADE CAUSE A'S FIX MAKES, AND WHO MADE IT. Keying on a carried name means
a stranger absorbed onto his LIVE track inherits `id:Ryan`, because rules 4's
Phase 1 associates on geometry alone and no threshold closes it (results 36
Part F). That was measured and put to Ryan, who ruled on 2026-10-13
(RYAN-DECISIONS 62): **"this is an edge case that seems unlikely to be a
practical concern."** So it is an ACCEPTED RISK, documented by
`test_a_stranger_on_his_live_track_inherits_his_key_which_ryan_accepted` --
named for the ruling so a future tightening goes red on purpose and finds the
decision. The RESURRECTION case is a different hazard, is NOT accepted, and is
brief 159's `xfail`.

WHAT IS PINNED HERE, AND EVERY RUNG IS DRIVEN, including the ones where the
WEAKER key is the right answer -- a test in which a wrong reader and a right
one agree proves nothing, so the untidy fixtures are the point:

  * the linger LIVE and the track detected: `id:` is right, and now published;
  * the linger EXPIRED: `anon:` IS correct and the fix does not keep `id:`;
  * a track that was NEVER known: `anon:` correct;
  * a track with no pid either: `tr:` correct;
  * a stranger on his live track: `id:Ryan`, the accepted risk, documented;
  * a stranger resurrecting his dead track: `id:Ryan` must NOT be published
    (`xfail`, brief 159 -- a known gap with an owner, never deleted);
  * Cause B's pid surviving an unminted token;
  * the opportunity counter and the demotion counters as a PAIR: N > 0 with
    M == 0 is the fix, and 0 / 0 would be untested rather than passing.

EVERY FIXTURE IS BUILT BY CALLING THE WRITER. The `Track`s come out of
`TrackManager` through `PersonsStage.assign_stage`/`update_stage` with the real
`Gallery` and `MATCH_THRESHOLD`, and the demotion is driven by feeding a
hand-occluded embedding until the state machine lets go -- nothing here sets
`status`, `label`, `was_known_as` or `pid` by hand. The harness is task 36 Part
H's (`test_perception_identity_linger.py`), reused rather than re-invented:
one file added a field to `Match` and broke seven hand-written stubs at once
(task 112 C.13), and a reader's fixture that invents the shape passes for the
wrong reason.

No embedding here is a real person's: `RYAN`, `HAND` and `STRANGER` are
synthetic axis vectors, with `HAND`'s 0.30 cosine taken from results 36's
measured 0.267-0.330 band. Offline: no ONNX, no GPU, no camera, no store.
"""

from __future__ import annotations

import pytest
from perception.people import PersonsStage, entity_key
from perception.track import (
    GRAVEYARD_PURGE_S,
    IDENTITY_LINGER_S,
    RESURRECT_MIN_COS,
    STATUS_IDENTIFYING,
    STATUS_KNOWN,
    STATUS_UNCERTAIN,
    STATUS_UNKNOWN_STABLE,
    cosine,
)

# THE WRITER-DRIVEN HARNESS, IMPORTED RATHER THAN COPIED (task 112 C.13's rule
# applied to a rig instead of a dataclass): `_rig` builds a real `PersonsStage`
# over a real `Gallery` holding one enrolled vector, `_run` drives both stages
# at the unit's own 8 Hz, and `_roster_row` reads the row a consumer sees.
from tests.rules.test_perception_identity_linger import (
    HAND,
    RYAN,
    STRANGER,
    TICK,
    _rig,
    _roster_row,
    _run,
    axis,
    face,
    mix,
    moving_face,
)

#: 3 px a tick is `moving_face`'s step, and the motion guard needs motion
#: before an anonymous track may mint (task 113 B.3).
RYAN_KEY = "id:Ryan"


def _known_then_occluded(seconds_occluded: float = 20.0):
    """Ryan recognised, then behind his hand: THE TWELVE ROWS' SHAPE.

    Ten seconds of a face that clears `MATCH_THRESHOLD` against the enrolled
    vector (so the tracker's own state machine says `known` and the ledger
    mints), then `seconds_occluded` of embeddings at cosine 0.30, which is
    below the gallery's bar and below the ledger's -- the whole defect in one
    vector, and the only thing this helper does by hand is choose which face
    the camera sees.
    """
    stage, faces, clock = _rig()
    pids = _run(stage, faces, clock, [face(emb=RYAN)], 10.0)
    assert len(pids) == 1, f"the mint is the premise of this fixture: {pids}"
    pid = pids.pop()
    _run(stage, faces, clock, [face(emb=HAND)], seconds_occluded)
    return stage, faces, clock, pid


# =====================================================================
# the 1:1 fact, true before the fix and after it
# =====================================================================


def test_the_key_names_him_whenever_the_track_can_name_him():
    """CAUSE A, FIXED, at the function -- the two readers agree.

    Before the fix this was a contradiction inside one object at one instant:
    `carried_identity` answered "Ryan" while `entity_key` published
    `anon:<pid>`. It is the anchor the rest of the file is read against.
    """
    stage, _faces, _clock, pid = _known_then_occluded()
    track = stage.tracker.live()[0]
    now = stage.now

    # the state the vote left behind, read off the writer
    assert track.status == STATUS_UNCERTAIN, track.status
    assert track.label is None
    assert track.was_known_as == "Ryan"
    assert track.in_identity_linger(now) is True
    assert track.pid == pid, "H.2: a lingering track keeps its pid"

    # and the two readers now AGREE about the same track at the same `now`.
    # Before the fix they did not: `carried_identity` answered "Ryan" while
    # `entity_key` published `anon:<pid>`, which is the `id: -> anon:` column,
    # 252 rows all-time, and the twelve gaze samples Ryan felt.
    assert track.carried_identity(now) == "Ryan", (
        "`carried_identity` is the honest question and it answers it: the "
        "name this track is evidence of, whether the vote is naming it this "
        "tick or let go while the track went on being followed")
    assert entity_key(track, now) == RYAN_KEY, (
        "the top rung reads the NAME THE TRACK CAN CARRY, not the status "
        f"word -- it must not publish anon:{pid} for a man the same object "
        "can name at the same instant")


# =====================================================================
# CAUSE A, the defect Ryan saw, reproduced through the roster
# =====================================================================


def test_what_the_rung_fixed_and_what_it_did_not():
    """The surface the brain reads, with the fix's EDGE drawn on it.

    `room.RoomStage` publishes these rows verbatim and `in_view` is the set
    the social layer's `best_focus` iterates, so the first assertion is the
    one Ryan felt. The rest are here because the symptom is HALF shared and a
    green key fix must not be read as curing the other half.
    """
    stage, _faces, _clock, pid = _known_then_occluded()

    snap = stage.people.snapshot(stage.now)

    # --- FIXED: the key the social layer is handed. Before the fix this was
    # `['anon:<pid>']`, which has no focus history under that spelling, so
    # `focus_of` returned 0.0 and `render` fell into Explore with his face on
    # the wire -- twelve measured instances on 2026-10-09, nine reading
    # `policy explore`.
    assert snap["in_view"] == [RYAN_KEY], (
        "the roster key the brain joins its focus history on")
    assert _roster_row(stage)["key"] == RYAN_KEY

    # --- NOT FIXED, and deliberately so: `occupancy` buckets on
    # `entity.identity`, which `sight` copies from `track.label` and the
    # demotion still blanks. `identity` stays None by task 36 Part H.1's own
    # decision (see `PersonEntity.was_known_as`), and `identity_states` reads
    # it to reach rules 6's `uncertain`, so changing it collapses the
    # tri-state. That is a separate ruling, not a loose end of this one.
    assert snap["names"] == [], (
        "still empty: the KEY now names him, the `identity` FIELD does not")
    assert snap["unknowns"] == 1
    assert snap["n_present"] == 1, (
        "so `room_now.people` still reads 0 while `n_present` reads 1 -- the "
        "brain's context block still says nobody is here with a recognised "
        "man in frame. Fixing the key did not fix this, by design")
    assert snap["identity_states"] == {"Ryan": "uncertain"}, (
        "and rules 6's tri-state still reaches `uncertain`, which is what "
        "setting `identity` would have taken away")

    row = _roster_row(stage)
    assert row["identity"] is None
    assert row["was_known_as"] == "Ryan"
    assert row["pid"] == pid


def test_a_lingering_identity_keeps_its_id_key():
    """THE ROOT, as the assertion the fix had to satisfy.

    On pre-fix code this fails with `assert 'anon:<pid>' == 'id:Ryan'`. It is
    written against the ROSTER rather than against `entity_key` so it is
    independent of that function's signature -- which is what let it be the
    red run both before and after `now` was threaded through.
    """
    stage, _faces, _clock, _pid = _known_then_occluded()
    row = _roster_row(stage)
    assert row["key"] == RYAN_KEY, (
        "a face we were looking at a tick ago is not an anonymous stranger: "
        "the track can still NAME him (`carried_identity` -> 'Ryan') and the "
        "roster key must say so, or every consumer keyed on identity reads "
        "an empty room")
    assert stage.people.snapshot(stage.now)["in_view"] == [RYAN_KEY]
    assert row["status"] == STATUS_UNCERTAIN, (
        "and the status word is untouched -- the row still says what it is "
        "uncertain ABOUT; only the KEY stopped reading that word")


# =====================================================================
# THE DISCRIMINATING RUNGS: where the WEAKER key is the right answer
# =====================================================================


def test_an_expired_linger_is_correctly_anonymous():
    """RUNG 2 -> 1, and here the demotion is RIGHT.

    `in_identity_linger` has TWO clauses and only one of them has a clock: it
    is True for as long as the track LIVES, with no arithmetic at all, and
    `IDENTITY_LINGER_S` runs only from `dead_at`. So an expired linger is
    only reachable on a DEAD track, which is driven here by letting Phase 4
    age it out rather than by stamping `dead_at`.

    A fix to Cause A must not keep `id:` here, which is why this fixture is
    in the file: it is the one where the two readers part company the other
    way.
    """
    stage, faces, clock, pid = _known_then_occluded()
    track = stage.tracker.live()[0]
    assert track.in_identity_linger(stage.now) is True

    # he walks out: no detections at all, and rules 4's Phase 4 gives up
    _run(stage, faces, clock, [], 40.0)
    assert stage.tracker.live() == [], "the premise: the track is dead"
    assert track.dead_at is not None

    past = track.dead_at + IDENTITY_LINGER_S + 1.0
    assert track.in_identity_linger(past) is False
    assert track.carried_identity(past) is None, (
        "600 s past the death there is no name to carry")
    assert track.pid == pid, "the pid outlives the name"
    assert entity_key(track, past) == f"anon:{pid}", (
        "the second rung is the honest answer once the linger is gone, "
        "and `past` is the clock that makes it so -- the SAME instant the "
        "two assertions above read, never a fresh one")

    # AND WHAT THE 600 s CAN ACTUALLY REACH, so nobody reads a bound into it
    # that the graveyard already took away.
    assert GRAVEYARD_PURGE_S < IDENTITY_LINGER_S

    # THE LINGER'S REAL BOUND ON A LIVE TRACK IS NOT 600 s, IT IS THE TRACK'S
    # LIFE. Pinned because the brief for this task assumed 600 s, and the
    # difference is the whole size of Cause A's fix risk.
    alive = stage.tracker.live()
    assert alive == [], alive
    assert track.in_identity_linger(track.dead_at - 1.0) is True, (
        "before the death, at an age far past 600 s, the linger held")


def test_a_track_that_was_never_known_is_anonymous_and_that_is_the_top_rung_it_has():
    """RUNG 1, with nothing above it: no `was_known_as`, no name to carry."""
    stage, faces, clock = _rig()
    pids = _run(stage, faces, clock,
                lambda n: [moving_face(emb=STRANGER, tick_n=n)], 10.0)
    assert len(pids) == 1, pids
    pid = pids.pop()

    track = stage.tracker.live()[0]
    assert track.status == STATUS_UNKNOWN_STABLE
    assert track.label is None
    assert track.was_known_as is None, (
        "a track that was never `known` can never go uncertain and has no "
        "identity to linger about")
    assert track.carried_identity(stage.now) is None
    assert track.pid == pid
    assert entity_key(track, stage.now) == f"anon:{pid}"
    assert _roster_row(stage)["key"] == f"anon:{pid}"


def test_a_track_with_no_pid_is_the_track_id_rung():
    """RUNG 0, the floor, and task 113 B.3's reason for it.

    A motionless unrecognised face is refused its mint by the motion guard
    (`may_mint_for` says no at `identifying`), so it is admitted on DETECTIONS
    and carries no pid -- the third rung by construction, and the case Cause
    B's fix must leave exactly as it was.
    """
    stage, faces, clock = _rig()
    pids = _run(stage, faces, clock, [face(emb=STRANGER)], 10.0)
    assert pids == set(), f"a photograph gets no pid: {pids}"

    track = stage.tracker.live()[0]
    assert track.status == STATUS_IDENTIFYING
    assert track.pid is None
    assert track.was_known_as is None
    assert entity_key(track, stage.now) == f"tr:{track.track_id}"
    assert _roster_row(stage)["key"] == f"tr:{track.track_id}"


# =====================================================================
# THE GATE ANY FIX TO CAUSE A HAS TO PASS
# =====================================================================


def test_a_stranger_on_his_live_track_inherits_his_key_which_ryan_accepted():
    """THE ACCEPTED RISK OF THE RUNG FIX, DOCUMENTED, NOT A GAP.

    **RYAN RULED ON THIS, 2026-10-13, RYAN-DECISIONS 62, on exactly the
    measurement below: "this is an edge case that seems unlikely to be a
    practical concern."** So the behaviour this test asserts is the behaviour
    he chose, knowing it. It is written down here, in a test named for the
    ruling, so that whoever tightens it later goes red ON PURPOSE and finds
    the decision instead of a mystery.

    WHAT HE WAS SHOWN. rules 4's Phase 1 scores `ASSIGN_ALPHA_IOU*iou +
    ASSIGN_BETA_EMBEDDING*cos >= ASSIGN_COMBINED_THRESHOLD`
    (`track.py:1010-1016`; 0.4, 0.6, 0.3), so an overlap of 1.0 contributes 0.4
    and clears the bar against a `0.6 * 0.5 = 0.30` embedding term -- on
    GEOMETRY ALONE, whatever the face says. A stranger detected at the bbox
    Ryan's live track occupies joins THAT track, same `track_id`, keeps his
    pid, and `carried_identity` answers "Ryan". The top rung then publishes
    `id:Ryan` for somebody else, for as long as that track lives.

    WHY IT WAS A TRADE AND NOT A BUG TO FIX. No threshold closes it: results 36
    Part F measured his own bank's spread down to 0.4215 while fifteen of 68
    phantom prototypes clear 0.40, so every bar is wrong in one direction or
    the other. And `misses == 0` below rules out the obvious alternative, a
    detection-continuity guard -- asserted here because it was measured before
    it was proposed, not after. The hazard is also not new to this rung: the
    same `carried_identity` already governed the pid the ledger keeps and the
    `identity_last_seen` clock the re-greet rule reads.

    NOT THE SAME HAZARD AS THE RESURRECTION CASE BELOW, which is a
    DISCONTINUOUS track, is NOT accepted, and is brief 159.
    """
    stage, faces, clock = _rig()
    _run(stage, faces, clock, [face(emb=RYAN)], 10.0)
    his_track = stage.tracker.live()[0].track_id

    # cosine 0.0: as unlike his enrolled vector as two unit vectors get.
    # Both vectors are synthetic axis vectors; no real embedding is here.
    assert float(cosine(RYAN, STRANGER)) == 0.0

    _run(stage, faces, clock, [face(emb=STRANGER)], 20.0)
    live = stage.tracker.live()
    assert len(live) == 1, live
    track = live[0]
    assert track.track_id == his_track, (
        "the premise, and it is a measurement: Phase 1 absorbed a face at "
        "cosine 0.0 onto his track on overlap alone")
    assert track.misses == 0, (
        "and with NO detection gap, which is why a continuity guard cannot "
        "tell this from a hand in front of his own face")
    assert track.carried_identity(stage.now) == "Ryan"

    assert _roster_row(stage)["key"] == RYAN_KEY, (
        "THE ACCEPTED BEHAVIOUR (Ryan, 2026-10-13, RYAN-DECISIONS 62: 'this "
        "is an edge case that seems unlikely to be a practical concern'). If "
        "you are here because this went RED, you have tightened the rung: "
        "that is allowed, but read 62 and `entity_key`'s accepted-risk note "
        "first, and keep the linger case green -- it is the fault this rung "
        "was changed to fix")


@pytest.mark.xfail(
    strict=True,
    reason=(
        "BRIEF 159, OPEN AND OWNED -- NOT the risk Ryan accepted in "
        "RYAN-DECISIONS 62. He accepted a stranger on his LIVE, continuously "
        "detected track (the test above). This is a DISCONTINUOUS track: he "
        "leaves, the track dies inside its linger, and a stranger resurrects "
        "it within RESURRECT_WINDOW_S 30 s at RESURRECT_IOU 0.2 on overlap "
        "ALONE, because rules 4's Phase 2 cosine refusal -- which exists in "
        "these words, 'a DIFFERENT person standing where a known track died "
        "must NOT inherit its identity history' -- is gated `if dead.status "
        "== STATUS_KNOWN` at track.py:1125 and a track that dies in its "
        "linger is `uncertain`. Wrong under either answer to 62, and "
        "reachable in the house: chin on hand, he leaves, somebody sits down "
        "within half a minute. This xfail is the known gap WITH AN OWNER: "
        "brief 159 makes the guard read a CARRIED identity rather than a "
        "voted one, and the day it lands this goes XPASS and the marker comes "
        "off. Do not delete it -- a deleted test is a gap nobody can find."),
)
def test_a_stranger_may_not_wear_his_key_by_resurrecting_his_dead_track():
    """PHASE 2, and a GUARD THAT DOES NOT COVER THE STATE H.1 ADDED.

    `track.py:1121-1128` refuses a resurrection to a face that does not clear
    `RESURRECT_MIN_COS` against the dead track -- the rule exists in those
    words: "a DIFFERENT person standing where a known track died must NOT
    inherit its identity history". It is written `if dead.status ==
    STATUS_KNOWN` (`:1125`), and task 36 Part H.1 introduced a state that
    carries an identity and is NOT `known`: `uncertain`. So a track that dies
    inside its linger is resurrected on overlap alone.

    Measured on 2026-10-13, both arms: the known-at-death CONTROL is refused
    and the stranger gets a fresh `tr:` track -- asserted below, so this test
    cannot pass or fail for want of the guard existing at all; the
    uncertain-at-death arm resurrects the SAME `track_id`, inherits
    `was_known_as`, inherits his pid, and `carried_identity` answers "Ryan".

    The control's assertions run BEFORE the xfailing one on purpose: if the
    guard broke for `known` too, this would still be xfail and nobody would
    know, so the control failing is a different and louder event.
    """
    assert RESURRECT_MIN_COS == 0.40
    assert float(cosine(RYAN, STRANGER)) < RESURRECT_MIN_COS

    # --- the control: he was KNOWN when the track died
    stage, faces, clock = _rig()
    _run(stage, faces, clock, [face(emb=RYAN)], 10.0)
    known_tid = stage.tracker.live()[0].track_id
    assert stage.tracker.live()[0].status == STATUS_KNOWN
    _run(stage, faces, clock, [], 5.0)
    _run(stage, faces, clock, [face(emb=STRANGER)], 3.0)
    control = stage.tracker.live()
    assert len(control) == 1, control
    assert control[0].track_id != known_tid, (
        "the guard working: a stranger at a dead KNOWN track's bbox is a "
        "fresh track, not an inheritance")
    assert control[0].was_known_as is None
    assert control[0].carried_identity(stage.now) is None

    # --- the arm: his hand was up, so the track died UNCERTAIN
    stage, faces, clock = _rig()
    _run(stage, faces, clock, [face(emb=RYAN)], 10.0)
    his_tid = stage.tracker.live()[0].track_id
    _run(stage, faces, clock, [face(emb=HAND)], 5.0)
    _run(stage, faces, clock, [], 5.0)
    assert stage.tracker.live() == []
    dead = stage.tracker.graveyard[his_tid]
    assert dead.was_known_as == "Ryan"
    assert dead.status == STATUS_UNCERTAIN, (
        "the gap in the guard, named: the cosine check reads `== STATUS_KNOWN`")
    his_pid = dead.pid

    _run(stage, faces, clock, [face(emb=STRANGER)], 3.0)
    arm = stage.tracker.live()
    assert len(arm) == 1, arm
    assert arm[0].track_id == his_tid, (
        "a stranger resurrected his track on IoU alone, 30 s wide")
    assert arm[0].pid == his_pid, "and inherited his pid"
    assert arm[0].carried_identity(stage.now) == "Ryan"

    assert _roster_row(stage)["key"] != RYAN_KEY, (
        "A STRANGER MUST NOT WEAR HIS KEY BY THIS ROUTE. Brief 159: this is "
        "the DISCONTINUOUS case, not the continuous one Ryan accepted in "
        "RYAN-DECISIONS 62, and Phase 2 already has the refusal that would "
        "stop it -- it is simply gated on `STATUS_KNOWN` instead of on a "
        "carried identity")


# =====================================================================
# CAUSE B: the second rung is sticky, as its comment has always said
# =====================================================================


def test_a_pid_survives_an_unminted_token_on_the_same_track():
    """CAUSE B, driven on one live track with no detection gap.

    Pre-fix this fails: `track.pid = token if minted else None` overwrites
    unconditionally, so the first drifted embedding -- a fresh provisional
    cluster the ledger has NOT minted -- takes the pid away and the key falls
    to `tr:`. 429 all-time `anon: -> tr:` migrations, and the
    `anon:450ed9 <-> tr:fc6421` flap measured eight times in eight seconds.

    The drift is driven, not stamped: the embedding moves to cosine 0.10 from
    the vector the ledger banked, which is below `ANON_THETA`, so the ledger
    answers with a provisional id by its own arithmetic.
    """
    stage, faces, clock = _rig()
    pids = _run(stage, faces, clock,
                lambda n: [moving_face(emb=STRANGER, tick_n=n)], 10.0)
    assert len(pids) == 1, pids
    pid = pids.pop()
    track = stage.tracker.live()[0]
    tid = track.track_id
    assert track.pid == pid
    assert track.pid_minted is True
    assert _roster_row(stage)["key"] == f"anon:{pid}"

    drift = mix(STRANGER, axis(7), 0.10)
    seen = []
    for i in range(6):
        faces.see([moving_face(emb=drift, tick_n=80 + i)])
        stage.assign_stage(None)
        stage.update_stage(None)
        live = stage.tracker.live()
        assert len(live) == 1, live
        assert live[0].track_id == tid, (
            "the premise: ONE track throughout, so a cleared pid is a "
            "demotion and not a new person")
        seen.append((live[0].pid, entity_key(live[0], stage.now)))
        clock[0] += TICK

    assert seen == [(pid, f"anon:{pid}")] * 6, (
        "once minted, always minted -- which the comment beside the "
        "assignment has claimed since task 113 B.3 while the line overwrote "
        f"the pid every tick: {seen}")
    assert _roster_row(stage)["key"] == f"anon:{pid}"


def test_an_unminted_track_is_still_refused_a_pid():
    """CAUSE B'S FIX MUST NOT UNDO TASK 113 B.3, which is the opposite case.

    A photograph admitted on detections and refused its mint must stay on the
    `tr:` rung: the guard was about a track with NO pid, and making the
    assignment sticky leaves the dataclass default doing that job.
    """
    stage, faces, clock = _rig()
    _run(stage, faces, clock, [face(emb=STRANGER)], 10.0)
    track = stage.tracker.live()[0]
    assert track.pid is None, (
        "a provisional cluster id is not a pid and must not be published as "
        "`anon:` -- a phantom wearing an anonymous person's key")
    assert track.pid_minted is False
    assert entity_key(track, stage.now) == f"tr:{track.track_id}"


# =====================================================================
# THE INSTRUMENT: the direction of every rekey, counted
# =====================================================================


def test_the_opportunity_is_counted_at_the_occasion_not_at_the_demotion():
    """`identity_let_go`: the vote letting go while a name is still carried.

    THIS IS THE DENOMINATOR, AND IT MUST SURVIVE THE FIX. Today every occasion
    produces a `person.key_migrated` row, so the opportunity and the outcome
    are the same event; once `entity_key`'s top rung keys on
    `carried_identity`, no row is written and this counter is the only witness
    left (`perception.log` carries zero lines for `linger`, `uncertain`,
    `entity_key`, `key_migrated`, `redirect` or `pid`).

    So it is asserted HERE, where the vote lets go, and it is counted in a
    clause that only OBSERVES the stamp (`track.py:889-891`, above the
    `in_identity_linger` guard at `:892-893` that does the demoting). Nothing
    in a fix to the keying can reach it.
    """
    stage, faces, clock = _rig()
    mgr = stage.tracker
    _run(stage, faces, clock, [face(emb=RYAN)], 10.0)
    assert mgr.identity_let_go == 0, (
        "a man who is being recognised has no linger to be in and no "
        "opportunity to demote")

    _run(stage, faces, clock, [face(emb=HAND)], 20.0)
    track = stage.tracker.live()[0]
    assert track.carried_identity(stage.now) == "Ryan"
    assert mgr.identity_let_go == 1, (
        "ONE occasion: the edge where `identity_lost_at` is stamped, not one "
        "per tick of the episode -- the episode is what can produce a single "
        "key migration")

    # ONE episode, not one a tick: twenty more seconds behind the hand add
    # nothing, which is what makes this 1:1 with the migration row.
    _run(stage, faces, clock, [face(emb=HAND)], 20.0)
    assert mgr.identity_let_go == 1

    # and the vote finding him again, then letting go again, IS a second
    # occasion -- `_update_status` clears the stamp on `known`
    _run(stage, faces, clock, [face(emb=RYAN)], 10.0)
    assert stage.tracker.live()[0].identity_lost_at is None
    _run(stage, faces, clock, [face(emb=HAND)], 20.0)
    assert mgr.identity_let_go == 2

    assert stage.describe()["tracker"]["counters"]["identity_let_go"] == 2, (
        "and it reaches `tick_summary.stage_counters['persons.tracker']`, "
        "which is the row a reader already has once a minute")


def test_the_opportunity_is_not_counted_where_there_is_no_identity_to_lose():
    """THE OTHER HALF OF THE DISCRIMINATION: it must NOT move here.

    A counter that moves in both cases measures the tick rate. Two fixtures
    where the answer is no:

      * a track that was never `known` -- `was_known_as` is None, so
        `_update_status`'s `elif` is never entered and no stamp is written;
      * the linger EXPIRING -- that is not an occasion, it is the end of one,
        and `anon:` is the correct key from there on.
    """
    # never known
    stage, faces, clock = _rig()
    _run(stage, faces, clock,
         lambda n: [moving_face(emb=STRANGER, tick_n=n)], 20.0)
    assert stage.tracker.live()[0].was_known_as is None
    assert stage.tracker.identity_let_go == 0, (
        "a track that was never known can never go uncertain, so there was "
        "no identity to lose and no opportunity to count")

    # known, lost once, then the track dies and the linger expires
    stage, faces, clock, _pid = _known_then_occluded()
    mgr = stage.tracker
    assert mgr.identity_let_go == 1
    track = stage.tracker.live()[0]
    _run(stage, faces, clock, [], 40.0)
    assert stage.tracker.live() == []
    assert mgr.identity_let_go == 1, (
        "the death is not a second occasion")
    past = track.dead_at + IDENTITY_LINGER_S + 1.0
    assert track.in_identity_linger(past) is False
    assert track.carried_identity(past) is None
    assert entity_key(track, past) == f"anon:{track.pid}", (
        "and here the weaker key is the RIGHT answer")
    assert mgr.identity_let_go == 1, (
        "the expiry is not an occasion either -- the counter moved in exactly "
        "ONE of these two fixtures, which is the whole discrimination")


def test_an_opportunity_does_not_have_to_become_a_demotion():
    """THE LANDING CRITERION FOR CAUSE A, AS A LIVE ASSERTION.

    Pre-fix, opportunity and outcome were the SAME EVENT -- every occasion the
    vote let go produced a `person.key_migrated` row -- so this pair read
    **1 / 1**. The fix makes it **1 / 0**: the vote still lets go exactly as
    often and the key no longer falls. Measured before: 252 demotions
    all-time, 7 since 2026-10-13T03:00:00, about 2 per live hour; after: the
    same opportunity rate, demotions 0.

    THE THIRD READING THIS PAIR EXISTS TO MAKE VISIBLE: `0 / 0` is UNTESTED,
    not fixed. N is asserted FIRST and non-zero, so this test can never pass
    by the subject never occurring -- which is the free zero this repo has
    filed five times.
    """
    stage, _faces, _clock, _pid = _known_then_occluded()
    model = stage.people

    assert stage.tracker.identity_let_go == 1, (
        "N > 0 FIRST: with no opportunity in the window, a zero demotion "
        "count says nothing at all")
    assert model.key_demoted_from_id == 0, (
        "the identity was never lost -- `carried_identity` still answers "
        "'Ryan' -- so the roster key has no business falling off the top rung")
    assert model.key_migrated_down == 0, (
        "and no other demotion either: Cause B made `track.pid` sticky, so "
        "the `anon: -> tr:` column has no producer left on a live track")

    # AND THE COUNTER THAT MUST STILL MOVE: with both columns at 0 the only
    # way to tell a working fix from a dead instrument is the UP arm.
    assert model.key_migrated_up >= 1, (
        "he arrived and was recognised in this fixture, so the ladder moved "
        "UP -- if this were 0 too, the counters would be measuring nothing")


def test_the_three_rungs_are_one_ordering():
    """`key_rung` is derived from the prefixes `entity_key` writes.

    Spelled out literally rather than computed, and the unknown case is -1 so
    a counter cannot raise inside the tick it was added to observe.

    Imported HERE rather than at module scope on purpose: with this name at the
    top of the file, a pre-fix run of this whole file is a collection ERROR
    instead of the anchored `FAILED ` lines the two defects produce, and the
    red run is the record.
    """
    from perception.people import key_rung

    assert key_rung("id:Ryan") == 2
    assert key_rung("anon:450ed9") == 1
    assert key_rung("tr:fc6421") == 0
    assert key_rung("person:Ryan") == -1, (
        "a spelling perception never writes; the instrument says so rather "
        "than throwing")


def test_the_ladder_only_goes_up_now_and_the_counters_say_which_way():
    """The counters nothing had before 2026-10-13, read on the fixed ladder.

    `retired_write_summary` counts REDIRECTS, which rises while the fault is
    active and so reads like a healthy resolver; these are named for the
    DIRECTION instead. The three are closed: up + down + lateral is every
    rekey `_bind` performs, and `key_demoted_from_id` splits the down column
    by its top rung because `id: -> anon:` and `anon: -> tr:` were two faults
    with two fixes.

    **THE DOWN COUNTERS ARE NOW ALARMS WITH NO LIVE PRODUCER**, which is the
    fix stated as a number: with the top rung reading `carried_identity` a
    live track that was ever known always answers `id:`, and with `track.pid`
    sticky a minted pid is never cleared, so neither down column is reachable
    on a live track. Their arithmetic rests on `key_rung`, which has its own
    literal test above; their healthy value here is 0 and the UP arm is what
    must keep moving, or these are measuring nothing.
    """
    stage, faces, clock = _rig()
    model = stage.people
    assert (model.key_migrated_up, model.key_migrated_down,
            model.key_migrated_lateral, model.key_demoted_from_id) == (0, 0, 0, 0)

    # he arrives and is recognised: tr: -> anon: -> id: is the UP direction
    _run(stage, faces, clock, [face(emb=RYAN)], 10.0)
    assert model.key_migrated_up >= 1, (
        "the ladder going the way its docstring now correctly describes")
    assert model.key_migrated_down == 0
    up_before = model.key_migrated_up

    # the hand goes up: this used to be the DOWN direction and the 252-row
    # column Ryan felt. It is now NO migration at all -- the key never moves.
    _run(stage, faces, clock, [face(emb=HAND)], 20.0)
    assert model.key_migrated_down == 0, (
        "the fix, as a number: the vote let go and the key did not fall")
    assert model.key_demoted_from_id == 0
    assert model.key_migrated_up == up_before, (
        "and nothing moved UP either -- there was no rekey, which is the "
        "point: one human, one row, one key, across the whole episode")
    assert stage.tracker.identity_let_go == 1, (
        "while the OPPORTUNITY counter did move, so this zero is a refusal "
        "and not an absence")

    described = stage.describe()["counters"]
    assert described == {
        "key_migrated_up": model.key_migrated_up,
        "key_migrated_down": 0,
        "key_migrated_lateral": model.key_migrated_lateral,
        "key_demoted_from_id": 0,
    }, described
    assert isinstance(stage, PersonsStage)
    # THE PAIR, ON ONE ROW: `persons.key_demoted_from_id` is the outcome and
    # `persons.tracker.identity_let_go` is the opportunity, and a reader of one
    # `tick_summary` has both without joining anything.
    assert stage.describe()["tracker"]["counters"]["identity_let_go"] == 1
