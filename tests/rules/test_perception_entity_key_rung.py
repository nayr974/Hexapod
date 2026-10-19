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

from perception.people import PersonsStage, entity_key
from perception.row_keys import YAW_DIST_KEYS, YAW_DIST_N
from perception.track import (
    GRAVEYARD_PURGE_S,
    IDENTITY_LINGER_S,
    KNOWN_MIN_AGE_S,
    RESURRECT_MIN_COS,
    RESURRECT_WINDOW_S,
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


def _in_view_keys(stage) -> list[str]:
    """The keys the social layer iterates, which is the surface Ryan felt.

    `_roster_row` asserts a single entity and a REFUSED resurrection
    legitimately leaves two -- the retired one out of view and the fresh track
    in it -- so the arms below read the in-view set instead of one row. It is
    the writer's own field: `people.PeopleModel.snapshot()['in_view']`.
    """
    return list(stage.people.snapshot(stage.now)["in_view"])


def _dead_uncertain():
    """He is recognised, puts his hand up, then leaves: A TRACK THAT DIED
    `uncertain` WHILE CARRYING HIS NAME.

    Writer-driven throughout, as the whole file is: ten seconds of a face that
    clears the gallery's bar, five of embeddings at cosine 0.30 until the real
    clause lets go, then five seconds of an empty room so rules 4's Phase 4
    stamps `dead_at` and pops it to the graveyard. Nothing sets `status`,
    `label`, `was_known_as` or `pid`.
    """
    stage, faces, clock = _rig()
    pids = _run(stage, faces, clock, [face(emb=RYAN)], 10.0)
    assert len(pids) == 1, f"the mint is the premise of this fixture: {pids}"
    pid = pids.pop()
    _run(stage, faces, clock, [face(emb=HAND)], 5.0)
    _run(stage, faces, clock, [], 5.0)
    assert stage.tracker.live() == [], "the premise: the track is dead"
    return stage, faces, clock, pid


def test_a_stranger_may_not_wear_his_key_by_resurrecting_his_dead_track():
    """PHASE 2, ARMS A AND B -- BRIEF 159, LANDED. Was `xfail(strict=True)`.

    `track.py`'s Phase 2 refuses a resurrection to a face that does not clear
    `RESURRECT_MIN_COS` against the dead track, and the rule exists in those
    words: "a DIFFERENT person standing where a known track died must NOT
    inherit its identity history". It was written `if dead.status ==
    STATUS_KNOWN`, and task 36 Part H.1 had added a state that CARRIES an
    identity and is not `known`: `uncertain`, `label` dropped and
    `was_known_as` kept. So a track that died inside its linger was
    resurrected on `RESURRECT_IOU` 0.2 alone, `RESURRECT_WINDOW_S` 30 s wide,
    with NO cosine check at all, inheriting `was_known_as` and the pid.

    THE GUARD NOW READS `dead.carried_identity(now) is not None`, and this test
    is the two stranger arms of it:

      * ARM B, THE CONTROL -- he was KNOWN when the track died. Refused before
        the change and after it, and that is structural rather than lucky:
        `recompute`'s two `known` assignments both set a non-empty label, and a
        falsy `best_label` scores `best_share` 0.0 so `known` with no label is
        unreachable, therefore `status == STATUS_KNOWN` IMPLIES
        `carried_identity(now) is not None`. The new test is a STRICT SUPERSET
        of the old one and no previously-refused resurrection became allowed.
      * ARM A, THE FIX -- his hand was up, so the track died `uncertain`
        carrying "Ryan". A stranger at cosine 0.0 is refused, gets a fresh
        track, and inherits no name, no pid and no history.

    NOT the risk Ryan accepted in RYAN-DECISIONS 62. He accepted a stranger on
    his LIVE, continuously detected track (the test above), where `misses == 0`
    and no criterion can tell the stranger from a hand in front of his own
    face. This is a DISCONTINUOUS track -- he left, the track DIED, somebody
    else arrived -- so it is wrong under either answer to 62, and it is
    reachable in his house: chin on hand, he leaves, somebody sits down within
    half a minute.

    The control's assertions run BEFORE the arm's on purpose: if the guard
    broke for `known` too, the arm alone could still pass and nobody would
    know, so the control failing is a different and louder event.

    AND ARM C, THE LEGITIMATE RETURN, IS THE ACCEPTANCE CRITERION FOR THIS
    CHANGE, NOT THIS TEST -- a guard that refused every resurrection would
    satisfy everything below and would forget him every time he turned his
    head. It is the next test, and it is where a correct guard and a
    refuse-everything guard part.
    """
    assert RESURRECT_MIN_COS == 0.40
    assert float(cosine(RYAN, STRANGER)) < RESURRECT_MIN_COS

    # --- ARM B, the control: he was KNOWN when the track died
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

    # --- ARM A, the fix: his hand was up, so the track died UNCERTAIN
    stage, faces, clock, his_pid = _dead_uncertain()
    his_tid = next(iter(stage.tracker.graveyard))
    dead = stage.tracker.graveyard[his_tid]
    assert dead.was_known_as == "Ryan"
    assert dead.status == STATUS_UNCERTAIN, (
        "the state the old guard could not see: it read `== STATUS_KNOWN`")
    assert dead.carried_identity(stage.now) == "Ryan", (
        "and this is what the guard reads instead -- the name the dead track "
        "is still evidence of, which is the whole of brief 159")
    assert dead.pid == his_pid

    _run(stage, faces, clock, [face(emb=STRANGER)], 3.0)
    arm = stage.tracker.live()
    assert len(arm) == 1, arm
    assert arm[0].track_id != his_tid, (
        "A STRANGER MUST NOT INHERIT HIS TRACK BY THIS ROUTE. Brief 159: the "
        "cosine refusal now applies to a CARRIED identity and not only to a "
        "voted one, so a face at cosine 0.0 gets its own track")
    assert arm[0].pid != his_pid, "and does not inherit his pid"
    assert arm[0].was_known_as is None
    assert arm[0].carried_identity(stage.now) is None
    assert his_tid in stage.tracker.graveyard, (
        "the refusal leaves his dead track where it was, so his OWN return "
        "inside the window can still have it -- which is the next test")

    assert _in_view_keys(stage) != [RYAN_KEY], (
        "and the brain is not handed his key for somebody else: this is the "
        "DISCONTINUOUS case, not the continuous one Ryan accepted in "
        "RYAN-DECISIONS 62")
    assert RYAN_KEY not in _in_view_keys(stage)


def test_the_same_face_returning_inside_the_window_still_resurrects_his_track():
    """ARM C -- THE ACCEPTANCE CRITERION FOR BRIEF 159, AND NOT ARM A.

    Arm A is satisfied by a guard that refuses everything, and a guard that
    refuses everything is a robot that forgets him every time he turns his
    head: a worse robot than the bug. A test in which a correct guard and a
    refuse-everything guard agree proves nothing, so THIS is the one that
    decides the change, and it is the reason the fix is a cosine test and not
    a flat refusal for a carried identity.

    THE CRITERION THAT SEPARATES THEM is the one rules 4 already applied to a
    `known` death, used unchanged: the cosine of the returning face against THE
    DEAD TRACK'S OWN LAST EMBEDDING. `_apply` assigns `track.embedding =
    det.embedding` outright, with no EMA, so that vector is the last thing the
    camera saw on this track -- a continuity test, not a gallery test. He goes
    away behind his hand and comes back behind his hand at cosine 1.0, clears
    the 0.40 bar, and his track, his pid and his carried name come back with
    him. The stranger of the test above scores 0.0 on the very same comparison,
    which is the whole separation in one number.
    """
    stage, faces, clock, his_pid = _dead_uncertain()
    his_tid = next(iter(stage.tracker.graveyard))
    dead = stage.tracker.graveyard[his_tid]
    assert dead.carried_identity(stage.now) == "Ryan"

    # the returning face, measured against the dead track rather than asserted:
    # cosine 1.0, where the stranger is 0.0 and the bar is 0.40.
    assert float(cosine(dead.embedding, HAND)) >= RESURRECT_MIN_COS

    _run(stage, faces, clock, [face(emb=HAND)], 3.0)
    back = stage.tracker.live()
    assert len(back) == 1, back
    assert back[0].track_id == his_tid, (
        "THE LEGITIMATE RETURN MUST STILL BE A RESURRECTION. If you are here "
        "because this went red, the guard has stopped separating his face "
        "from a stranger's and is refusing both -- read brief 159's stop "
        "condition before changing anything else")
    assert back[0].pid == his_pid, "with his pid, so no re-mint and no re-greet"
    assert back[0].was_known_as == "Ryan"
    assert back[0].carried_identity(stage.now) == "Ryan"
    assert _in_view_keys(stage) == [RYAN_KEY], (
        "and the brain gets his key back, with the focus history under it")
    assert his_tid not in stage.tracker.graveyard, "popped, not copied"


def test_his_own_return_with_a_changed_face_costs_two_seconds_and_not_his_pid():
    """ARM C's UNTIDY HALF: WHAT THIS CHANGE REALLY COSTS HIM, DRIVEN.

    The guard separates on appearance ACROSS THE GAP, so it cannot tell "the
    same man, who has since taken his hand down" from a stranger. His track
    dies `uncertain` holding a hand-occluded embedding; he comes back face
    clear; that is cosine 0.30 against the last thing the camera saw, below the
    0.40 bar, and 0.30 is results 36's MEASURED hand-occlusion number
    (0.267-0.330), not an invented one. Pre-fix this resurrected on overlap
    alone. Now it is refused and he gets a fresh track.

    WHAT THAT COSTS, MEASURED RATHER THAN ARGUED: two seconds, which is
    `KNOWN_MIN_AGE_S`, and NOT his identity. The anonymous ledger re-matches
    his clear face to the bank it already holds, so the fresh track carries THE
    SAME PID; the roster reads `anon:<pid>` for about a second and `id:Ryan`
    from 2.0 s. Set against it: a stranger wearing `id:Ryan` for as long as a
    resurrected track lives, 30 s wide. That is the trade, taken deliberately,
    and it is the SAME cost rules 4's `known` branch has always paid for the
    same reason -- the change makes the `uncertain` case behave like the
    `known` one, which is brief 159's whole goal.

    THE LEVER THAT WOULD REMOVE THIS COST IS NAMED AND NOT TAKEN: the detection
    carries the gallery's own verdict (`det.match.label`, which `_apply`
    already reads), so Phase 2 could admit a resurrection whose match NAMES the
    identity the dead track carries, and his clear face would come straight
    back. That reaches the gallery into Phase 2 and is a different change from
    brief 159's, which is scoped to the refusal; it is written down here so the
    next reader finds the option instead of the cost alone.
    """
    stage, faces, clock, his_pid = _dead_uncertain()
    his_tid = next(iter(stage.tracker.graveyard))
    dead = stage.tracker.graveyard[his_tid]

    # the number that does the work, read off the writer, not stated
    assert float(cosine(dead.embedding, RYAN)) < RESURRECT_MIN_COS

    t0 = stage.now
    _run(stage, faces, clock, [face(emb=RYAN)], 3.0)
    back = stage.tracker.live()
    assert len(back) == 1, back
    assert back[0].track_id != his_tid, (
        "refused: his own face, but not the one that died here")
    assert back[0].pid == his_pid, (
        "AND THIS IS THE HALF THAT MAKES THE TRADE ACCEPTABLE -- the ledger "
        "re-matched his clear face to the bank it already held, so the "
        "refusal cost him a track_id and not his identity")
    assert back[0].status == STATUS_KNOWN
    assert _in_view_keys(stage) == [RYAN_KEY], (
        "and the roster names him again by the end of the third second")
    assert stage.now - t0 <= 3.0

    # and the cost is bounded at KNOWN_MIN_AGE_S, not merely "eventually"
    assert KNOWN_MIN_AGE_S == 2.0
    stage2, faces2, clock2, pid2 = _dead_uncertain()
    t0 = stage2.now
    _run(stage2, faces2, clock2, [face(emb=RYAN)], 2.0 + TICK)
    assert _in_view_keys(stage2) == [RYAN_KEY], (
        f"id:Ryan is back {stage2.now - t0:.3f} s after his return")
    assert stage2.tracker.live()[0].pid == pid2


def test_a_dead_track_with_no_carried_identity_is_untouched_by_this_guard():
    """ARM D, THE UNTIDY ONE, AND IT IS NOT SKIPPABLE.

    This is the arm that says whether brief 159 is scoped to carried identities
    or has quietly become a change to ALL resurrection. A track the gallery
    never named carries nothing, `carried_identity` is None, the cosine clause
    is never reached, and Phase 2 goes on resurrecting on overlap alone --
    including for a face at cosine 0.0, which is the untidy half. It looks
    wrong in isolation and it is rules 4's deliberate choice: with no identity
    to protect there is nothing for a stranger to inherit, and the alternative
    is a fresh `tr:` key on every detection gap, which is the churn task 113
    B.3 went and fixed.

    BOTH HALVES ARE PINNED because a wrong reader and a right one agree on the
    tidy one: a guard that had leaked past its scope would still resurrect the
    same face at cosine 1.0, and only the cosine-0.0 half catches it.
    """
    def _dead_anonymous():
        stage, faces, clock = _rig()
        _run(stage, faces, clock, [face(emb=STRANGER)], 10.0)
        tid = stage.tracker.live()[0].track_id
        _run(stage, faces, clock, [], 5.0)
        assert stage.tracker.live() == []
        dead = stage.tracker.graveyard[tid]
        assert dead.was_known_as is None
        assert dead.carried_identity(stage.now) is None, (
            "the premise of this arm: nothing to inherit")
        return stage, faces, clock, tid

    # the tidy half: the same face back, cosine 1.0
    stage, faces, clock, tid = _dead_anonymous()
    _run(stage, faces, clock, [face(emb=STRANGER)], 3.0)
    live = stage.tracker.live()
    assert len(live) == 1, live
    assert live[0].track_id == tid, "unchanged: resurrected on overlap"

    # THE UNTIDY HALF: a DIFFERENT face at cosine 0.0, and it still resurrects,
    # because this guard is about a carried identity and this track has none.
    stage, faces, clock, tid = _dead_anonymous()
    dead = stage.tracker.graveyard[tid]
    assert float(cosine(dead.embedding, RYAN)) < RESURRECT_MIN_COS
    _run(stage, faces, clock, [face(emb=RYAN)], 3.0)
    live = stage.tracker.live()
    assert len(live) == 1, live
    assert live[0].track_id == tid, (
        "STILL RESURRECTED, and that is this change's SCOPE being asserted: "
        "brief 159 touched the carried-identity case and nothing else. If "
        "this went red, the guard has reached every track and the churn "
        "metric and phantom suppression moved with it -- which brief 159 "
        "names as out of scope")
    assert live[0].carried_identity(stage.now) is None


def test_the_carried_identity_cannot_have_expired_where_this_guard_runs():
    """ARM E, PINNED AS WHAT IT IS: UNREACHABLE, BY AN ORDERING OF CONSTANTS.

    The brief asks for the expired-linger rung to be pinned so the expiry's
    meaning cannot drift. At THIS site the expiry cannot be reached at all, and
    the reason is arithmetic rather than a measurement that happened to come
    out this way: Phase 2 has already skipped every dead track with `(now -
    dead_at) >= RESURRECT_WINDOW_S` (30 s), while `in_identity_linger`'s DEAD
    branch holds for `(now - dead_at) <= IDENTITY_LINGER_S` (600 s) off the
    SAME stamp. 30 < 600, so every dead track that reaches the guard is inside
    its linger and `carried_identity` has not expired; `GRAVEYARD_PURGE_S`
    (300 s) removes the object long before 600 s as well.

    THE ASYMMETRY THIS PINS, which is the other half of the site's own comment.
    For a LIVE track `in_identity_linger` returns True with NO CLOCK AT ALL
    (`if self.dead_at is None: return True`) -- deliberately, because twenty
    minutes of a hand over a face must not expire (results 36). So
    `carried_identity` is UNBOUNDED at `entity_key`, which reads live tracks,
    and BOUNDED here, which reads dead ones. A reader who carries the
    live-track intuition into this line will think this guard never expires,
    and a reader who carries this line's intuition to the rung will think the
    rung expires. Both are wrong in opposite directions.

    If anybody raises `RESURRECT_WINDOW_S` past `IDENTITY_LINGER_S` this goes
    red, and the expiry becomes reachable and earns a real arm.
    """
    assert RESURRECT_WINDOW_S < IDENTITY_LINGER_S, (
        f"the whole of arm E: {RESURRECT_WINDOW_S} s of resurrection window "
        f"inside {IDENTITY_LINGER_S} s of linger, so the linger is live for "
        "every track Phase 2 can reach")
    assert GRAVEYARD_PURGE_S < IDENTITY_LINGER_S

    stage, _faces, _clock, _pid = _dead_uncertain()
    tid = next(iter(stage.tracker.graveyard))
    dead = stage.tracker.graveyard[tid]
    assert dead.dead_at is not None, (
        "a track in `tracks` always has `dead_at is None` -- Phase 4 stamps it "
        "and pops to the graveyard in one statement group -- so 'dead' means "
        "'in the graveyard', and that is where this guard's subject lives")

    # every instant Phase 2 can still reach this track, the linger is live
    for extra in (0.0, 1.0, 10.0, 25.0, RESURRECT_WINDOW_S - 1e-6):
        at = dead.dead_at + extra
        assert dead.in_identity_linger(at) is True, extra
        assert dead.carried_identity(at) == "Ryan", extra

    # and the expiry itself, which only exists far outside that window
    assert dead.in_identity_linger(dead.dead_at + IDENTITY_LINGER_S) is True
    assert dead.carried_identity(dead.dead_at + IDENTITY_LINGER_S + 1.0) is None, (
        "the expiry is real -- it is simply unreachable from Phase 2")

    # THE LIVE/DEAD ASYMMETRY, driven on a LIVE track of the same shape.
    # `_known_then_occluded` is this file's own writer-driven helper and its
    # 20 s of occlusion is load-bearing: at FIVE seconds the 10 s vote window
    # still holds 50 percent named votes, which is exactly
    # `LABEL_AGREEMENT_HOLD`, so the hysteresis hold keeps the LIVE track
    # `known` and the asymmetry this test exists to pin cannot be observed.
    # (`_dead_uncertain` reaches `uncertain` on five because the empty-room
    # seconds that kill the track prune the named votes out of the window.)
    stage, _faces, _clock, _pid = _known_then_occluded()
    alive = stage.tracker.live()[0]
    assert alive.dead_at is None
    assert alive.status == STATUS_UNCERTAIN, (
        "the premise of the asymmetry: a LIVE track carrying an identity")
    assert alive.in_identity_linger(stage.now + 10 * IDENTITY_LINGER_S) is True, (
        "NO CLOCK for a live track, which is why `entity_key`'s carried "
        "identity is unbounded and this guard's is not")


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
    # TASK 227 ACT ONE: the yaw-ratio distribution's seven keys joined this
    # block, and this equality caught them -- which is what it is for. They are
    # split out rather than folded into the literal below for the same reason
    # the arrival pair is read from the stage: their subject is the attention
    # cone, not the ladder, and their values belong to
    # test_person_attentive_flip.py. MEMBERSHIP STAYS STRICT IN BOTH
    # DIRECTIONS: the names come from `row_keys`' declaration, never from the
    # writer, so a key the writer invents still reds here, and a declared key
    # the writer drops reds too.
    yaw = {k: v for k, v in described.items() if k in YAW_DIST_KEYS}
    assert set(yaw) == set(YAW_DIST_KEYS), (
        f"the declared yaw keys and the stage's disagree: {sorted(yaw)} "
        f"against {sorted(YAW_DIST_KEYS)}")
    assert yaw[YAW_DIST_N] > 0, (
        "a run with a face in frame tallied no median at all")
    assert sum(v for k, v in yaw.items() if k != YAW_DIST_N) == yaw[YAW_DIST_N]
    described = {k: v for k, v in described.items() if k not in YAW_DIST_KEYS}
    assert described == {
        "key_migrated_up": model.key_migrated_up,
        "key_migrated_down": 0,
        "key_migrated_lateral": model.key_migrated_lateral,
        "key_demoted_from_id": 0,
        # TASK 210's ARRIVAL PAIR, ADDED HERE 2026-10-17 BECAUSE THIS
        # EQUALITY IS THE STAGE'S COUNTERS-BLOCK MEMBERSHIP PIN AND IT DID
        # ITS JOB. The publish of `arrival_wakes_minted`/`_latched` read the
        # TRACKER's exact-dict pin in test_perception_identity_linger.py,
        # deliberately stayed out of that block to avoid reddening a file it
        # had no business in, and did not look one level up at this one: the
        # stage's own counters are pinned the same way, and the 211 receipt
        # went red in three gates on it.
        #
        # READ FROM THE STAGE, NOT AS LITERALS, ON PURPOSE. This assertion's
        # subject is the LADDER; these two are a foreign pair whose values
        # are owned by test_perception_arrival_wake.py, which drives them
        # through this same block. Pinned as literals here, a legitimate
        # change to the arrival wake would red the ladder test and send the
        # reader to the wrong file; read from the stage, membership stays
        # pinned (a third counter arriving still reds here, which is what
        # this equality exists for) and the values stay where they belong.
        # This episode produces minted 1 / latched 0 -- one arrival, nothing
        # latched -- asserted as values in the file that owns them.
        "arrival_wakes_minted": stage.arrival_wakes_minted,
        "arrival_wakes_latched": stage.arrival_wakes_latched,
    }, described
    assert isinstance(stage, PersonsStage)
    # THE PAIR, ON ONE ROW: `persons.key_demoted_from_id` is the outcome and
    # `persons.tracker.identity_let_go` is the opportunity, and a reader of one
    # `tick_summary` has both without joining anything.
    assert stage.describe()["tracker"]["counters"]["identity_let_go"] == 1


# =====================================================================
# THE PIN: THE DOWN TRANSITIONS NO PRODUCTION PATH CAN PRODUCE, AS A SET
#
# WHY THIS EXISTS AND WHO ASKED FOR IT. 5c39abd9's own message disclosed, as
# a "limitation stated rather than hidden", that with the top rung always
# answering `id:` for a live track that was ever known and a sticky pid never
# cleared, the DOWN counters have NO LIVE PRODUCER -- "alarms whose healthy
# value is 0". gx10-2 read that and named it the fault gx10-1 had handed IT
# that morning with the sign flipped: AN ALARM NO PRODUCTION PATH CAN MOVE
# CANNOT FAIL, so asserting it is 0 is a test that passes by construction --
# `migrated`-counting-the-attempt in a mirror (f5bc04bb, 2026-10-13). A
# DISCLOSURE IS NOT A GUARD. The repo's own remedy is 139.1's pressure pin
# (`test_social_value_scales.py`): assert the UNREACHABLE SET **EQUAL**, so a
# fix to the rung AND a new producer arriving both go red and send the reader
# to the decision rather than to a quiet zero.
# =====================================================================

#: rules 5's ladder as the three prefixes `entity_key` can write, SPELLED OUT
#: HERE rather than imported from `_RUNGS`. The expectation must not be
#: computed by the code under test (task 130 s2.3: a must-fail routed its
#: expected value through the function it mutated and the mutant poisoned the
#: expectation), and the equality against `_RUNGS` below is then a real
#: assertion -- a fourth rung added there reds this file instead of silently
#: widening every set derived from it.
RUNG_PREFIXES: dict[str, int] = {"id:": 2, "anon:": 1, "tr:": 0}

#: Every ordered pair of distinct prefixes that LOSES rung: the closed class
#: this pin's denominator comes from, spelled out literally and cross-checked
#: against `RUNG_PREFIXES` so editing one and not the other goes red.
DOWN_PAIRS: frozenset[tuple[str, str]] = frozenset({
    ("id:", "anon:"),
    ("id:", "tr:"),
    ("anon:", "tr:"),
})

#: **THE DECLARED SET: the rung-losing transitions with NO PRODUCTION PRODUCER
#: as of 5c39abd9.** Every one of the three, which is the whole content of the
#: claim -- the DOWN half of rules 5's ladder is empty on the production path.
#:
#: DERIVED FROM THE CODE'S OWN REACHABILITY ARGUMENT, re-read 2026-10-13:
#:
#:   1. `entity_key` is called from ONE production site, `PeopleModel.tick`'s
#:      sighting loop (`people.py:758`), under `if track.misses != 0: continue`
#:      (`:751-752`) -- so only for a LIVE, DETECTED-THIS-TICK track; and a
#:      track in `TrackManager.tracks` always has `dead_at is None`, because
#:      Phase 4 moves it to the graveyard when it stamps one (`track.py:1185`)
#:      and Phase 2 clears it before putting it back (`:1135`).
#:   2. So `in_identity_linger(now)` (`track.py:656-660`) has NO CLOCK on this
#:      path: it is True whenever `was_known_as` and `identity_lost_at` are
#:      both set, and both are set together by `_update_status`'s last clause
#:      (`track.py:886-893`) the tick the vote lets go.
#:   3. `was_known_as` has ONE assignment (`track.py:887`), inside
#:      `if status == STATUS_KNOWN`, where `label` is non-None by construction
#:      (both `known` branches assign one, `track.py:851` and `:857`). **It is never
#:      cleared.** So once a live track has been `known`, `carried_identity`
#:      (`track.py:662-690`) answers a name for the rest of that track's life,
#:      and the top rung answers `id:`.
#:   4. `track.pid` has THREE writers and not one of them can clear it:
#:      `people.py:1643` (`if minted: track.pid = token` -- cause B's fix),
#:      `people.py:1884` (`track.pid = canonical`, an enrolment re-point) and
#:      `track.py:1336-1337` (`if track.pid is None: track.pid = other.pid`,
#:      the absorb). So a pid once held is never taken away.
#:
#: (2) and (3) kill `id: -> anon:` and `id: -> tr:`; (4) kills `anon: -> tr:`.
#: THAT IS THE WHOLE DOWN HALF, which is why this set is `DOWN_PAIRS` entire.
#:
#: **UNREACHABLE BY PRODUCTION IS NOT UNREACHABLE BY ANY FIXTURE**, and that
#: is gx10-2's condition on this shape: a test fixture can reach a transition
#: no production path can, and then the pin is measuring the fixture. So THE
#: EQUALITY IS OVER WHAT `PeopleModel._bind`'S COUNTING SITE (`people.py:980-
#: 988`) IS REACHED WITH when the two production entry points
#: (`PersonsStage.assign_stage` / `update_stage`) are driven -- never over what
#: `entity_key` can be made to return. A fixture may construct any of these
#: three deliberately and this pin stays green: calling `entity_key(track,
#: past)` on a DEAD track past its linger returns `anon:` after `id:` for the
#: same track (`test_an_expired_linger_is_correctly_anonymous`, and driven
#: again at the foot of the pin so the distinction is executable and not a
#: sentence). That is correct behaviour, it is not a production path, and it is
#: deliberately outside this set's population.
#:
#: WHERE A RED SENDS THE READER: RYAN-DECISIONS 60 (the dropout this fix is
#: for) and 62 (the trade he accepted to get it), and `entity_key`'s own
#: accepted-risk note (`people.py:467-493`). The set SHRINKING means a
#: demotion became producible again -- the rung reverted, or a fourth writer
#: of `track.pid` or `was_known_as` arrived -- and the decision is whether the
#: new producer is wanted. The set GROWING means the ladder itself changed.
NO_PRODUCTION_PRODUCER: frozenset[tuple[str, str]] = frozenset({
    ("id:", "anon:"),
    ("id:", "tr:"),
    ("anon:", "tr:"),
})

#: THE ONE PAIR WITH NO DRIVEABLE OCCASION, DECLARED AS SUCH WITH ITS
#: DENOMINATOR, because "the pin covers it" and "the pin exercised it" are
#: different sentences and a blind control means ABSENT, not zero.
#: `id: -> tr:` needs `carried_identity` to go None AND `pid` to be None at the
#: same instant, and a track that ever reached `id:` has minted
#: (`may_mint_for` admits `known`, `people.py:570`), so no state produces its
#: occasion -- which the record agrees with: 0 of the 1,314 `person.key_
#: migrated` rows on gx10-1 at 2026-10-13T06:20:05Z are `id: -> tr:`
#: (468 `tr: -> anon:`, 430 `anon: -> tr:`, 252 `id: -> anon:`, 164 lateral;
#: `entity_key`'s docstring carries the query). The two pairs that DO have an
#: occasion are driven below, each with its occasion asserted first.
NO_DRIVEABLE_OCCASION: frozenset[tuple[str, str]] = frozenset({("id:", "tr:")})


def _prefix(key: str) -> str:
    """The rung prefix of a roster key, INCLUDING the colon.

    `partition` rather than `split(":")[0] + ":"` so a key with no colon is a
    loud assertion here instead of a silent `"tr"` that matches nothing in
    `RUNG_PREFIXES` and quietly leaves a transition out of the population.
    """
    head, sep, _rest = key.partition(":")
    assert sep == ":", f"not a rung key: {key!r}"
    return head + sep


def _counted(model) -> int:
    """up + down + lateral: `_bind`'s OWN closed denominator.

    `PeopleModel`'s comment at `people.py:642-645` says it -- "up + down +
    lateral is every rekey `_bind` performs" -- so this is the number the
    walk's observation count must equal, and the cross-check is what stops the
    walk from being a reconstruction wearing an instrument's name. If `_bind`
    ever rekeys a row WITHOUT counting (its merge branch keeps `existing.key`
    and is deliberately uncounted), the two disagree and the pin reds.
    """
    return (model.key_migrated_up + model.key_migrated_down
            + model.key_migrated_lateral)


def _walk(stage, faces, clock, frames, seconds: float,
          rows: dict[str, str], *, from_tick: int = 0):
    """Drive the production entry points ONE TICK AT A TIME, reading the row.

    `PersonEntity.key` is not a reconstruction of the migration: it is the
    field `_bind` assigns at the counting site (`moving.key = key`,
    `people.py:989`), so the row's key before a tick IS that tick's `old_key`
    and after it IS `key`. `rows` is the CALLER'S, threaded across every walk
    of one rig, because a per-walk dict would take the first tick of each
    segment as a fresh baseline and miss a demotion that lands on it -- which
    is exactly where cause A's used to land.

    Returns the OCCURRENCES as a list, never a set: pre-fix cause B flapped
    `anon: <-> tr:` eight times in eight seconds, and a set length compared
    against a counter would have read 1 against 8.
    """
    pairs: list[tuple[str, str]] = []
    n = from_tick
    for _ in range(int(round(seconds / TICK))):
        _run(stage, faces, clock, frames, TICK, from_tick=n)
        n += 1
        for entity in stage.people.entities.values():
            was = rows.get(entity.track_id)
            if was is not None and was != entity.key:
                pairs.append((_prefix(was), _prefix(entity.key)))
            rows[entity.track_id] = entity.key
    return pairs, n


def test_the_down_migrations_with_no_production_producer_are_this_exact_set():
    """THE UNREACHABLE SET, ASSERTED EQUAL -- not "the counters are 0".

    The difference is the whole point. `key_migrated_down == 0` is an alarm
    with no live producer and cannot fail; an EQUALITY over a DECLARED set
    fails in both directions:

      * the set SHRINKS -- somebody fixes the rung back, or a fourth writer of
        `track.pid` or `was_known_as` arrives -- and the reader is sent to
        RYAN-DECISIONS 60/62 to decide whether the new producer is wanted;
      * the set GROWS -- a fourth rung in `_RUNGS`, a new occasion -- and the
        ladder's own shape is back on the table.

    AND IT CANNOT PASS BY THE SUBJECT NEVER OCCURRING, which is the three-
    outcome rule `test_an_opportunity_does_not_have_to_become_a_demotion`
    already carries and this follows rather than re-invents: each occasion's
    OPPORTUNITY is asserted first and non-zero (`identity_let_go` for cause A;
    a fresh unminted provisional cluster beside the one minted pid for cause
    B), the walk's observation count is asserted EQUAL to `_bind`'s own
    up+down+lateral so a silent instrument reds, and the UP arm is asserted
    non-empty so a rig that migrated nothing at all cannot read as a refusal.
    `0 / 0` is UNTESTED and this test says so by failing.
    """
    from perception.people import _RUNGS

    # ---- 0. THE CLASS IS CLOSED, and closed by MY literals, not the
    # subject's. A fourth rung reds here first, before any walk runs.
    assert _RUNGS == RUNG_PREFIXES, (
        f"rules 5's ladder changed shape: {_RUNGS} -- every set below is "
        "derived from three prefixes and this pin's denominator with it")
    assert DOWN_PAIRS == frozenset(
        (above, below) for above in RUNG_PREFIXES for below in RUNG_PREFIXES
        if RUNG_PREFIXES[below] < RUNG_PREFIXES[above]), DOWN_PAIRS
    assert NO_PRODUCTION_PRODUCER <= DOWN_PAIRS, (
        "the declared set is a subset of the rung-losing class by definition")

    observed: list[tuple[str, str]] = []
    #: WHICH DECLARED PAIR'S OCCASION EACH BLOCK BELOW DRIVES, recorded at the
    #: site rather than inferred, so step 2a can state the denominator: how
    #: many of the three declared pairs were EXERCISED and which was not.
    occasions_driven: list[tuple[str, str]] = []

    # ---- 1. OCCASION `id: -> anon:`: CAUSE A, the 252-row column Ryan felt.
    stage, faces, clock = _rig()
    model, mgr = stage.people, stage.tracker
    rows: dict[str, str] = {}
    up_pairs, n = _walk(stage, faces, clock, [face(emb=RYAN)], 10.0, rows)
    assert mgr.identity_let_go == 0, (
        "the premise: a man being recognised has no linger to be in")
    track = mgr.live()[0]
    tid, pid = track.track_id, track.pid
    assert pid is not None, (
        "this occasion needs the track to HOLD a pid, or the pre-fix answer "
        f"would have been `tr:` and not `anon:`: {track.as_dict()['pid']!r}")

    # the hand goes up: the gallery lets go of a face it is still looking at
    down_pairs, _n = _walk(stage, faces, clock, [face(emb=HAND)], 20.0, rows,
                           from_tick=n)

    # THE OPPORTUNITY, FIRST AND NON-ZERO.
    assert mgr.identity_let_go == 1, (
        "N > 0 FIRST: with no occasion in the window, an empty DOWN set says "
        "nothing at all -- that is the 0 / 0 row, UNTESTED and not a pass")
    assert mgr.live() and mgr.live()[0].track_id == tid, (
        "ONE track throughout, so a key change is a migration of this row "
        "and not a second person arriving")
    track = mgr.live()[0]
    assert track.was_known_as == "Ryan", track.was_known_as
    assert track.identity_lost_at is not None, (
        "the stamp the pre-fix demotion rode on")
    assert track.dead_at is None and track.misses == 0, (
        "live and detected this tick, which is the only state "
        "`PeopleModel.tick` calls `entity_key` in")
    assert track.pid == pid, (
        "and the pid is STILL HELD, so this occasion could only ever have "
        f"produced `id: -> anon:`: {track.pid!r} against {pid!r}")
    #: ...which is what makes the three assertions above an occasion for THIS
    #: pair and no other: a carried name to lose, and a pid under it to fall to.
    occasions_driven.append(("id:", "anon:"))

    # THE INSTRUMENT AGREES WITH `_bind`'s OWN DENOMINATOR, or the walk is a
    # reconstruction and its empty DOWN set is worth nothing.
    assert _counted(model) == len(up_pairs) + len(down_pairs), (
        f"the walk saw {len(up_pairs) + len(down_pairs)} rekeys and `_bind` "
        f"counted {_counted(model)} -- one of them is blind")
    observed += up_pairs + down_pairs

    # ---- 2. OCCASION `anon: -> tr:`: CAUSE B, the 430-row column.
    stage, faces, clock = _rig()
    model, mgr, led = stage.people, stage.tracker, stage.ledger
    rows = {}
    up_pairs, n = _walk(stage, faces, clock,
                        lambda k: [moving_face(emb=STRANGER, tick_n=k)],
                        10.0, rows)
    assert len(led.persons) == 1 and led.provisional == {}, (
        f"the premise: one minted pid and nothing provisional yet -- "
        f"{sorted(led.persons)} / {sorted(led.provisional)}")
    track = mgr.live()[0]
    tid, pid = track.track_id, track.pid
    assert track.pid_minted is True and pid is not None

    # the embedding drifts below `ANON_THETA`, so the ledger answers this same
    # track with a FRESH PROVISIONAL id by its own arithmetic -- the unminted
    # token the pre-fix `track.pid = token if minted else None` wrote as None.
    drift = mix(STRANGER, axis(7), 0.10)
    down_pairs, _n = _walk(stage, faces, clock,
                           lambda k: [moving_face(emb=drift, tick_n=k)],
                           6 * TICK, rows, from_tick=80)

    # THE OPPORTUNITY, FIRST AND NON-ZERO: a provisional cluster that exists
    # and is NOT a person, with one track in the room, is the ledger handing
    # this track an unminted token.
    assert len(led.provisional) == 1, (
        "N > 0 FIRST: no fresh provisional cluster means the drift never "
        f"happened and an empty DOWN set is the 0 / 0 row: "
        f"{sorted(led.provisional)}")
    assert len(led.persons) == 1, (
        "and it was not MINTED -- a second person would be a different "
        f"event with a different fix: {sorted(led.persons)}")
    assert mgr.live() and mgr.live()[0].track_id == tid, "ONE track throughout"
    assert _counted(model) == len(up_pairs) + len(down_pairs), (
        f"the walk saw {len(up_pairs) + len(down_pairs)} rekeys and `_bind` "
        f"counted {_counted(model)} -- one of them is blind")
    observed += up_pairs + down_pairs
    #: CAUSE B'S OUTCOME IS READ AFTER THE PIN (step 4a) AND NOT HERE. It was
    #: written here first and, with cause B's one line reverse-applied, it
    #: failed BEFORE the set equality -- so the red named the sticky pid and
    #: never showed the reader the set, which is the thing gx10-2 asked for.
    #: An outcome assertion placed ahead of the pin hides the pin.
    sticky = (mgr.live()[0].pid, pid)
    #: an unminted token handed to a track holding a minted pid: the occasion
    #: for `anon: -> tr:` and no other, since nothing here touches a name.
    occasions_driven.append(("anon:", "tr:"))

    # ---- 2a. THE DENOMINATOR, STATED: two of the three declared pairs have
    # an occasion driven above and one has none. "The pin covers it" and "the
    # pin exercised it" are different sentences, and this is the one assertion
    # that keeps them apart -- a pair that GAINS a driveable occasion must be
    # added to both sides here, and a declared pair quietly losing its occasion
    # is a finding and not a tidy-up.
    assert frozenset(occasions_driven) <= NO_PRODUCTION_PRODUCER, occasions_driven
    assert (NO_PRODUCTION_PRODUCER - frozenset(occasions_driven)
            == NO_DRIVEABLE_OCCASION), (
        f"declared: {sorted(NO_PRODUCTION_PRODUCER)}\n"
        f"occasion driven here: {sorted(set(occasions_driven))}\n"
        f"declared as having NO driveable occasion: "
        f"{sorted(NO_DRIVEABLE_OCCASION)}\n"
        "These three must partition: a pair in the declared set with neither "
        "a driven occasion nor an entry in `NO_DRIVEABLE_OCCASION` is covered "
        "by this pin in name only.")

    # ---- 3. THE UP ARM MOVED, so an empty DOWN set is a refusal and not a
    # rig in which nothing was ever keyed.
    up = {p for p in observed if RUNG_PREFIXES[p[1]] > RUNG_PREFIXES[p[0]]}
    assert up, (
        "the ladder never moved UP in either rig, so these walks are "
        f"measuring nothing and the DOWN set below is free: {observed}")

    # ---- 4. **THE PIN.**
    observed_down = {p for p in observed if p in DOWN_PAIRS}
    assert DOWN_PAIRS - observed_down == NO_PRODUCTION_PRODUCER, (
        "THE DOWN HALF OF rules 5's LADDER CHANGED ITS PRODUCERS.\n"
        f"declared with no production producer: {sorted(NO_PRODUCTION_PRODUCER)}\n"
        f"still with none, measured:            "
        f"{sorted(DOWN_PAIRS - observed_down)}\n"
        f"produced by the driven production path: {sorted(observed_down)}\n"
        "The equality is over what `PeopleModel._bind`'s counting site is "
        "reached with when `PersonsStage.assign_stage`/`update_stage` are "
        "driven -- NOT over what `entity_key` can be made to return, which a "
        "fixture may do deliberately for any of the three.\n"
        "A SHRUNK set means a demotion is producible again: the rung reverted "
        "to the status word, or a fourth writer of `track.pid` or "
        "`was_known_as` arrived. A GROWN set means the ladder changed shape.\n"
        "This is a DECISION, not a regression to patch: read RYAN-DECISIONS "
        "60 (the dropout the rung fix is for) and 62 (the stranger-on-his-"
        "live-track trade he accepted to get it), and `entity_key`'s "
        "accepted-risk note, before changing either side of this equality.")

    # ---- 4a. THE TWO FIXES AS THE NUMBERS THEY PRODUCE, read AFTER the
    # set so that neither can hide it. Cause B's sticky pid is the reason
    # `anon: -> tr:` has no producer, and `key_demoted_from_id` is cause A's:
    # both are the alarms-with-no-producer the set equality above replaces,
    # kept as the specific readings a reader of one `tick_summary` has.
    assert sticky[0] == sticky[1], (
        "once minted, always minted: the sticky assignment at "
        "`people.py:1642-1643` is why the `anon: -> tr:` occasion above "
        f"produced no migration at all: {sticky[0]!r} against {sticky[1]!r}")
    assert model.key_migrated_down == 0 and model.key_demoted_from_id == 0, (
        "and the two counters agree with the set, which is the only thing "
        "they can still be read for now that neither has a live producer")

    # ---- 5. AND THE DISTINCTION THE PIN RESTS ON, DRIVEN rather than
    # asserted in prose: the same pair a fixture CAN construct through the
    # real function, on a dead track past its linger, where `anon:` is the
    # correct answer and `PeopleModel.tick` never asks.
    assert ("id:", "anon:") in NO_PRODUCTION_PRODUCER
    stage, faces, clock, pid = _known_then_occluded()
    dead = stage.tracker.live()[0]
    assert _prefix(entity_key(dead, stage.now)) == "id:", (
        "alive and lingering: the top rung, which is the fix")
    _run(stage, faces, clock, [], 40.0)
    assert stage.tracker.live() == [], (
        "the production guard: a dead track is not in `live()` and the "
        "sighting loop never reaches it")
    past = dead.dead_at + IDENTITY_LINGER_S + 1.0
    assert _prefix(entity_key(dead, past)) == "anon:", (
        "SO THE PAIR IS CONSTRUCTIBLE BY A FIXTURE AND NOT BY PRODUCTION: "
        "one track, `id:` then `anon:`, at a clock no production caller "
        "hands this function -- which is why the equality above is over the "
        "`_bind` call site's population and not over this function's range")
    assert dead.pid == pid, "and the pid outlived the name, as it must"
