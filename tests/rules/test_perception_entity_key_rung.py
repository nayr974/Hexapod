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
     rung reads the STATUS WORD. `track.carried_identity(now)` answers "Ryan"
     at the same instant. **Not fixed here**, and the reason is measured
     below, not argued: see `test_a_stranger_may_not_wear_his_key_*`.

  CAUSE B, `anon: -> tr:` (429 all-time).  `track.pid = token if minted else
     None` overwrote the pid unconditionally every tick under a comment two
     lines down reading "Sticky by design: once minted, always minted", so an
     unminted provisional cluster id took away a pid the track already held.
     **Fixed**, and red first.

WHAT IS PINNED HERE, AND EVERY RUNG IS DRIVEN, including the ones where the
WEAKER key is the right answer -- a test in which a wrong reader and a right
one agree proves nothing, so the untidy fixtures are the point:

  * the linger LIVE and the track detected: `id:` is right, `anon:` is what
    ships today (`xfail(strict=True)`, so the day Cause A is fixed this goes
    XPASS and the marker must come off);
  * the linger EXPIRED: `anon:` IS correct and a fix must not keep `id:`;
  * a track that was NEVER known: `anon:` correct;
  * a track with no pid either: `tr:` correct;
  * a stranger absorbed onto his live track, and a stranger resurrecting his
    dead one: `id:Ryan` must NOT be published, which is the gate any fix to
    Cause A has to pass;
  * Cause B's pid surviving an unminted token;
  * the three direction counters, so a change that reintroduces a demotion
    moves a number rather than going silent.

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


def test_the_track_can_still_name_him_at_the_instant_the_key_cannot():
    """CAUSE A, as a contradiction inside one object at one instant.

    This is the whole diagnosis in four assertions, and it is deliberately
    NOT xfail: it holds today and must hold after any fix, so it is the
    anchor the rest of the file is read against.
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

    # and the two readers disagree about the same track at the same `now`
    assert track.carried_identity(now) == "Ryan", (
        "`carried_identity` is the honest question and it answers it: the "
        "name this track is evidence of, whether the vote is naming it this "
        "tick or let go while the track went on being followed")
    assert entity_key(track) == f"anon:{pid}", (
        "`entity_key`'s top rung reads the STATUS WORD, so it publishes an "
        "anonymous key for a man the same object can name -- this is the "
        "`id: -> anon:` column, 252 rows all-time")


# =====================================================================
# CAUSE A, the defect Ryan saw, reproduced through the roster
# =====================================================================


def test_a_lingering_identity_is_published_without_its_name_in_the_roster():
    """The consequence at the surface the brain reads, not at the function.

    `room.RoomStage` publishes these rows verbatim, and `in_view` is the set
    the social layer's `best_focus` iterates. Every assertion below is a
    measured live value from 2026-10-09, spelled out literally.
    """
    stage, _faces, _clock, pid = _known_then_occluded()

    snap = stage.people.snapshot(stage.now)
    assert snap["in_view"] == [f"anon:{pid}"], (
        "the key the social layer gets handed; it has no focus history under "
        "this spelling, `focus_of` returns 0.0, and `render` falls into "
        "Explore with his face on the wire")
    assert snap["names"] == [], (
        "`occupancy` buckets on `entity.identity`, which `sight` copies from "
        "`track.label` -- blanked by the demotion")
    assert snap["unknowns"] == 1
    assert snap["n_present"] == 1, (
        "so `room_now.people` is 0 while `n_present` is 1: the brain's own "
        "context block says nobody is here with a recognised man in frame")
    assert snap["identity_states"] == {"Ryan": "uncertain"}, (
        "rules 6's tri-state still knows his name -- the roster key is the "
        "only place it was lost")

    row = _roster_row(stage)
    assert row["identity"] is None
    assert row["was_known_as"] == "Ryan"
    assert row["pid"] == pid


@pytest.mark.xfail(
    strict=True,
    reason=(
        "CAUSE A IS DIAGNOSED AND THE FIX IS HELD, 2026-10-13. Keying the top "
        "rung on `track.carried_identity(now)` is the root fix and it hands "
        "`id:Ryan` to a DIFFERENT PERSON in two cases measured on this box: "
        "Phase 1 absorbs a stranger at cosine 0.0 onto his live track (bare "
        "IoU clears `0.4*iou + 0.6*cos >= 0.3`), and Phase 2 resurrects a "
        "track that died UNCERTAIN on overlap alone because its cosine guard "
        "is written `if dead.status == STATUS_KNOWN`. Both are pinned below. "
        "A stranger wearing his name is worse than a head that explores, so "
        "the Phase 2 guard has to cover `uncertain` first. When that lands "
        "and the rung is fixed, this goes XPASS, the marker comes off, and "
        "the two stranger tests below are the gate it must still pass."),
)
def test_a_lingering_identity_keeps_its_id_key():
    """THE ROOT, as the assertion a fix has to satisfy.

    Pre-fix this fails with `assert 'anon:<pid>' == 'id:Ryan'`. It is written
    against the ROSTER rather than against `entity_key` so it is independent
    of that function's signature: a fix that threads a clock through it still
    answers this test.
    """
    stage, _faces, _clock, _pid = _known_then_occluded()
    row = _roster_row(stage)
    assert row["key"] == RYAN_KEY, (
        "a face we were looking at a tick ago is not an anonymous stranger: "
        "the track can still NAME him (`carried_identity` -> 'Ryan') and the "
        "roster key must say so, or every consumer keyed on identity reads "
        "an empty room")
    assert stage.people.snapshot(stage.now)["in_view"] == [RYAN_KEY]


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
    assert entity_key(track) == f"anon:{pid}", (
        "the second rung is the honest answer once the linger is gone")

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
    assert entity_key(track) == f"anon:{pid}"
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
    assert entity_key(track) == f"tr:{track.track_id}"
    assert _roster_row(stage)["key"] == f"tr:{track.track_id}"


# =====================================================================
# THE GATE ANY FIX TO CAUSE A HAS TO PASS
# =====================================================================


def test_a_stranger_may_not_wear_his_key_when_absorbed_onto_his_live_track():
    """PHASE 1, measured: association is geometric enough to swap people.

    `track.py`'s Phase 1 scores `ASSIGN_ALPHA_IOU*iou +
    ASSIGN_BETA_EMBEDDING*cos >= ASSIGN_COMBINED_THRESHOLD` (0.4, 0.6, 0.3),
    so an overlap of 1.0 contributes 0.4 and clears the bar on geometry ALONE,
    whatever the embedding says. A stranger detected at the bbox Ryan's live
    track occupies therefore joins THAT track -- same `track_id` -- and
    `carried_identity` answers "Ryan" with `misses == 0`.

    So the roster must not be keyed `id:Ryan` here, and this test is the
    reason the root fix is held rather than shipped. It passes today because
    the status-word rung happens to refuse; it must go on passing under any
    fix, which means a fix needs a discriminator this fixture cannot defeat.
    """
    stage, faces, clock = _rig()
    _run(stage, faces, clock, [face(emb=RYAN)], 10.0)
    his_track = stage.tracker.live()[0].track_id

    # cosine 0.0: as unlike his enrolled vector as two unit vectors get
    assert float(cosine(RYAN, STRANGER)) == 0.0

    _run(stage, faces, clock, [face(emb=STRANGER)], 20.0)
    live = stage.tracker.live()
    assert len(live) == 1, live
    track = live[0]
    assert track.track_id == his_track, (
        "the premise of this test, and it is a measurement: Phase 1 absorbed "
        "a face at cosine 0.0 onto his track on overlap alone")
    assert track.misses == 0, (
        "and with no detection gap, so a continuity guard cannot tell this "
        "from a hand in front of his own face")
    assert track.carried_identity(stage.now) == "Ryan", (
        "which is exactly why keying the top rung on `carried_identity` "
        "would hand a stranger his name")

    assert _roster_row(stage)["key"] != RYAN_KEY, (
        "A STRANGER MUST NOT WEAR HIS KEY. If this goes red, a fix to Cause A "
        "has made the robot address someone else as Ryan and focus them as "
        "him -- worse than the head that explores")


def test_a_stranger_may_not_wear_his_key_by_resurrecting_his_dead_track():
    """PHASE 2, and a GUARD THAT DOES NOT COVER THE STATE H.1 ADDED.

    `track.py:1041-1047` refuses a resurrection to a face that does not clear
    `RESURRECT_MIN_COS` against the dead track -- the rule exists in those
    words: "a DIFFERENT person standing where a known track died must NOT
    inherit its identity history". It is written `if dead.status ==
    STATUS_KNOWN`, and task 36 Part H.1 introduced a state that carries an
    identity and is NOT `known`: `uncertain`. So a track that dies inside its
    linger is resurrected on overlap alone.

    Measured on 2026-10-13, both arms: the known-at-death control is refused
    and the stranger gets a fresh `tr:` track; the uncertain-at-death arm
    resurrects the SAME `track_id`, inherits `was_known_as`, inherits his pid,
    and `carried_identity` answers "Ryan".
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
        "A STRANGER MUST NOT WEAR HIS KEY, by this route either. This arm is "
        "reachable in the house -- chin on hand for a few seconds, he leaves, "
        "somebody else sits down within 30 s -- so it is the one that decides "
        "whether Cause A's root fix can ship")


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
        seen.append((live[0].pid, entity_key(live[0])))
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
    assert entity_key(track) == f"tr:{track.track_id}"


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
    assert entity_key(track) == f"anon:{track.pid}", (
        "and here the weaker key is the RIGHT answer")
    assert mgr.identity_let_go == 1, (
        "the expiry is not an occasion either -- the counter moved in exactly "
        "ONE of these two fixtures, which is the whole discrimination")


@pytest.mark.xfail(
    strict=True,
    reason=(
        "THE LANDING CRITERION FOR CAUSE A, AS AN EXECUTABLE ASSERTION. Today "
        "opportunity and outcome are the same event, so this reads 1 / 1. The "
        "fix makes it 1 / 0 while the opportunity count keeps moving at its "
        "old rate (252 demotions all-time, 7 since 2026-10-13T03:00:00, about "
        "2 per live hour). It is xfail for the same reason "
        "`test_a_lingering_identity_keeps_its_id_key` is: the rung fix is "
        "held until Phase 2's resurrection guard covers `uncertain`. When it "
        "lands this goes XPASS and the marker comes off."),
)
def test_an_opportunity_does_not_have_to_become_a_demotion():
    """N opportunities, M demotions, M expected 0 -- the pair, read.

    And the third reading the pair exists to make visible: `0 / 0` is
    UNTESTED, not fixed. Pinned here as an assertion on N so this test can
    never pass by the subject never occurring.
    """
    stage, _faces, _clock, _pid = _known_then_occluded()
    model = stage.people

    assert stage.tracker.identity_let_go == 1, (
        "N > 0 FIRST: with no opportunity in the window, a zero demotion "
        "count says nothing at all")
    assert model.key_demoted_from_id == 0, (
        "the identity was never lost -- `carried_identity` still answers "
        "'Ryan' -- so the roster key had no business falling off the top rung")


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


def test_a_demotion_is_counted_and_counted_as_a_demotion():
    """The counter nothing had before 2026-10-13.

    `retired_write_summary` counts REDIRECTS, which rises while this fault is
    active and reads like a healthy resolver, so these are named for the
    direction. The three are closed: up + down + lateral is every rekey.
    """
    stage, faces, clock = _rig()
    model = stage.people
    assert (model.key_migrated_up, model.key_migrated_down,
            model.key_migrated_lateral) == (0, 0, 0)

    # he arrives and is recognised: tr: -> anon: -> id: is the UP direction
    _run(stage, faces, clock, [face(emb=RYAN)], 10.0)
    assert model.key_migrated_up >= 1, (
        "the ladder going the way its docstring described")
    assert model.key_migrated_down == 0
    up_before = model.key_migrated_up

    # the hand goes up: id: -> anon: is the DOWN direction, and it is the
    # 252-row column Ryan felt
    _run(stage, faces, clock, [face(emb=HAND)], 20.0)
    assert model.key_migrated_down == 1, (
        "one demotion, and now it is a number somebody can read rather than "
        "a silence")
    assert model.key_migrated_up == up_before

    assert model.key_demoted_from_id == 1, (
        "and the DOWN column is split by its top rung, because `id: -> anon:` "
        "and `anon: -> tr:` are two faults with two fixes and one number "
        "cannot be read for either")

    described = stage.describe()["counters"]
    assert described == {
        "key_migrated_up": model.key_migrated_up,
        "key_migrated_down": 1,
        "key_migrated_lateral": model.key_migrated_lateral,
        "key_demoted_from_id": 1,
    }, described
    assert isinstance(stage, PersonsStage)
    # THE PAIR, ON ONE ROW: `persons.key_demoted_from_id` is the outcome and
    # `persons.tracker.identity_let_go` is the opportunity, and a reader of one
    # `tick_summary` has both without joining anything.
    assert stage.describe()["tracker"]["counters"]["identity_let_go"] == 1
