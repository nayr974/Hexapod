"""Task 113 Part A.2: the synthetic sequences, as tests.

The harness is `tests/rules/churn_sequences.py` (task 112 C.14 moved it out of
`bench/`; the run's tables stay there) and it drives the DEPLOYED
stages -- `track.TrackManager`, `persons.AnonLedger`, `people.PeopleModel`,
through `people.PersonsStage` -- on scripted detections under the live
constants. This file asserts the findings so **Part B runs against the same
sequences**: a guard that changes one of these numbers has to say so here.

Nothing is re-implemented. Every constant is read from the module that owns it,
and a sweep that moves one (`PROV_TTL_S`, in the lifetime sweep) says which
value it ran at and puts it back.
"""
from __future__ import annotations

import pytest
from perception.persistence import VIEWPOINT_SHIFT_PX
from perception.pixel_scale import MIN_BBOX_MOTION_PX

#: TASK 112 C.14: IMPORTED, NOT LOADED BY PATH.
#:
#: This used to `importlib.util.spec_from_file_location` the harness out of
#: `bench/113/gx10-2/sequences.py`, and its own comment explained the care that
#: took: `bench/` is not a package, so the module had to be REGISTERED in
#: `sys.modules` before execution or the first `@dataclass` failed with a bare
#: `AttributeError: 'NoneType' object has no attribute '__dict__'` while
#: resolving its annotations.
#:
#: All of that was the cost of a bench file being a live dependency of the
#: suite. `bench/` is the frozen record of a run and is ruff-excluded for that
#: reason, so the harness was unlinted AND load-bearing -- and C.13 had to edit
#: it, because adding one field to `gallery.Match` broke the stub inside it. The
#: code now lives beside this test and the run's tables stay in `bench/113/`.
#: The module object, so the 49 `S.` call sites below read as they did.
from tests.rules import churn_sequences as S

# ------------------------------------------------------------ the controls


@pytest.mark.parametrize("name", sorted(S.SWEEPS))
@pytest.mark.parametrize("known", [False, True])
def test_every_sweeps_control_is_one_person(name, known):
    """**The rig is wrong before it is trusted if a control splits.**

    A control is the sweep at its null value -- no gap, no displacement, no
    drift, no pan -- and it must be ONE PERSON. Not one key: a known identity
    legitimately migrates `tr:` -> `anon:` -> `id:` and that is one person with
    three keys. Counting keys instead of people is the first thing this
    harness got wrong, and every known-identity control caught it.
    """
    out = S.run_sweep(name, known=known)
    assert out["ok"], out.get("why")
    assert out["control_people"] == 1


# --------------------------------------------- the phantom: Ryan's own case


def test_a_picture_on_the_wall_is_minted_and_admitted_and_banked():
    """RYAN, task 113: most face ids are false positives -- "my face in
    different lighting or a hallucination of background detail or a picture on
    the wall".

    A face at one fixed bbox with one stable embedding, which is what a picture
    is. `Track.motion_validated` is False for it and the status never leaves
    `identifying`, so the motion guard works exactly where it is wired -- and
    it is wired to ONE transition. `PeopleModel.admitted` and the ledger's mint
    never consult it, so the phantom is minted, admitted, entered, and after
    the dwell floor it earns a DURABLE PROTOTYPE, which is the matching surface
    every future stranger is compared against.

    **RYAN RULED THE GUARD ON 2026-09-28 ("Yes.") AND THIS TEST IS NOW ITS
    RECEIPT.** The paragraph above is what the store holds and what results 34
    recorded; it is not what the robot does any more. The phantom is still
    detected, still admitted, still enters the room -- presence was never the
    problem and the ruling does not touch it -- and it is NEVER MINTED, so it
    never reaches the durable bank that every future stranger would be matched
    against. He was asked whether there is a picture with a face in the outer
    third of the robot's view and answered "yes, a record cover"; this is the
    sequence that record cover used to run.
    """
    p = S.phantom(400)

    #: PRESENCE IS UNTOUCHED, which is the half of the ruling that had to not
    #: move: admission counts DETECTIONS, so the thing on the wall is still seen.
    assert p.admitted_at is not None and p.entered_at is not None
    assert p.motion_validated is False
    assert p.status == "identifying", "a still face left `identifying`"

    #: AND IT IS NEVER AN IDENTITY. These three were the fault; they are now the
    #: fix, and each one is a separate claim: no pid, so no bank, so no matching
    #: surface for the next stranger to be compared against.
    assert p.minted_at is None, "the guard minted a photograph"
    assert p.banked == 0, "a face with no pid earned a durable prototype"
    assert p.mint_withheld >= 1, (
        "the refusal was not counted, so nobody can price the guard afterwards")


def _gated_on(source: str, name: str) -> bool:
    """Does `name` appear in the TEST of any branch in this source?

    A substring check cannot tell a guard from a recorder, and after task 113
    B.0.2 `people.py` legitimately READS `motion_validated` to put it on the
    mint row. What must stay true is that nothing outside the tracker DECIDES
    on it -- so the question is whether the identifier reaches a conditional,
    not whether it occurs.
    """
    import ast
    import textwrap

    tree = ast.parse(textwrap.dedent(source))
    for node in ast.walk(tree):
        tests = []
        if isinstance(node, (ast.If, ast.While, ast.IfExp)):
            tests = [node.test]
        elif isinstance(node, ast.comprehension):
            tests = list(node.ifs)
        for test in tests:
            for inner in ast.walk(test):
                if isinstance(inner, ast.Name) and inner.id == name:
                    return True
                if isinstance(inner, ast.Attribute) and inner.attr == name:
                    return True
    return False


def test_nothing_outside_the_tracker_DECIDES_on_motion_validated():
    """The claim the phantom sequence rests on, asserted over the source.

    `motion_validated` gates the `unknown_stable` transition and nothing else.
    B.0.2 added a READER of it in `people.py` -- the mint row carries the flag
    so the guard can be priced -- and a reader is not a gate. If either module
    ever BRANCHES on it, this fails and the sequence's premise has to be
    re-read.
    """
    import inspect

    from perception import people, persons

    #: BOTH MODULES ASKED THE SAME QUESTION THE SAME WAY (task 113 B.3).
    #:
    #: This used to substring-check `persons` and `_gated_on` only `people`, and
    #: B.3's guard broke it on a COMMENT -- the comment explaining that the guard
    #: rests on the track's STATUS and deliberately not on the flag. A test whose
    #: two halves check one claim two ways fails on the half that is blunter, and
    #: the blunter half cannot tell a guard from a sentence about a guard. Its own
    #: docstring above already said why (`_gated_on` exists because "a substring
    #: check cannot tell a guard from a recorder"); it was applied to one module
    #: and not the other. "When two registries do one job, the second is read
    #: against the first."
    for module in (persons, people):
        assert not _gated_on(inspect.getsource(module), "motion_validated"), (
            f"{module.__name__} now decides on motion_validated")


@pytest.mark.parametrize("pan,compensated,validated", [
    (0.0, False, False),      # a still picture, nobody panning: not validated
    (2.0, False, True),       # the head pans, the tracker is not told: VALIDATED
    (2.0, True, False),       # the tracker is told: not validated
    (0.5, True, True),        # BELOW the compensation gate: validated anyway
])
def test_a_slow_pan_validates_a_picture_even_when_the_tracker_is_told(
    pan, compensated, validated,
):
    """The answer to "can a phantom guard rest on the existing motion check".

    It cannot. `VIEWPOINT_SHIFT_PX` is the gate below which a reported camera
    shift is NOT applied, and `MIN_BBOX_MOTION_PX` is the spread at which the
    tracker calls a bbox moving. They are different scales, so a pan too slow
    to be compensated still accumulates past the motion threshold: a picture on
    the wall is validated as a moving person by the robot's own head.
    """
    assert MIN_BBOX_MOTION_PX > VIEWPOINT_SHIFT_PX, (
        "the two thresholds no longer straddle; re-read this test's premise")
    p = S.phantom(400, pan_px_per_tick=pan, compensated=compensated)
    assert p.motion_validated is validated


def test_the_compensation_gate_is_where_the_blind_band_ends():
    """The boundary, measured rather than asserted from the constant alone: a
    compensated pan validates below `VIEWPOINT_SHIFT_PX` and not above it."""
    below = S.phantom(300, pan_px_per_tick=VIEWPOINT_SHIFT_PX - 0.01,
                      compensated=True)
    above = S.phantom(300, pan_px_per_tick=VIEWPOINT_SHIFT_PX + 0.01,
                      compensated=True)
    assert below.motion_validated is True
    assert above.motion_validated is False


# ------------------------------------------------------- the two levers


def test_the_bank_floor_needs_the_dwell_AND_the_attention():
    """`bank_is_open` wants both, and the sweep separates them: at a dwell past
    the floor, a face that is looking away still banks nothing. Ryan is
    choosing between these, so they are measured apart."""
    floor = S.LIVE["ANON_WAKE_DWELL_S"]
    assert S.sweep_bank_floor(floor - 0.5, attentive=True)["banked"] == 0
    assert S.sweep_bank_floor(floor + 1.0, attentive=True)["banked"] >= 1
    assert S.sweep_bank_floor(floor + 1.0, attentive=False)["banked"] == 0


def test_a_longer_evidence_lifetime_holds_a_twenty_second_gap_together():
    """`Person.evidence` dies at `PROV_TTL_S` and is never persisted, so a gap
    longer than it re-mints.

    **RYAN RULED THE HOLD ON 2026-09-28 AND "TODAY" MOVED FROM THE FIRST ROW TO
    THE LAST.** At the old 10 s a 20 s gap cost a second pid; the hold is now
    300 s and the same sequence is ONE pid. Both are asserted, with the old value
    swept explicitly so the thing the ruling changed is still on the record.

    The swept rows say which value they ran at, so no reader takes one for a
    measurement of today."""
    #: TODAY, after B.4: the 20 s gap no longer splits.
    today = S.sweep_evidence_lifetime(S.LIVE["PROV_TTL_S"])
    assert today["today"] is True
    assert today["prov_ttl_s"] == 300.0, "the hold is not the ruled value"
    assert today["pids"] == 1, "the 300 s hold let a 20 s gap split"

    #: WHAT THE OLD 10 s DID, which is why he was asked.
    before = S.sweep_evidence_lifetime(10.0)
    assert before["today"] is False
    assert before["pids"] == 2, "the old TTL no longer splits a 20 s gap"
    assert before["people"] == 1, "the split is joined only by the was_key edge"
    assert before["keys"] == 3, "two pids plus the tr: rung each visit now opens"
    for ttl in (30.0, 60.0, 300.0):
        row = S.sweep_evidence_lifetime(ttl)
        assert row["pids"] == 1, (ttl, row)
        #: **ONE KEY BECAME TWO WHEN THE GUARD LANDED, and the pid count did
        #: not.** Task 113 B.3 delays the mint past admission, so every person
        #: now enters the room as `tr:<track>` and is rekeyed to `anon:<pid>` when
        #: they move -- the `tr:` rung of rules 5's ladder, which used to be rare
        #: (Part A found 86 episodes) and is now universal. The pid is still one,
        #: the person is still one, and the extra key is a MIGRATION joined by a
        #: `was_key` edge, not a second identity.
        #:
        #: This is the number to watch in Ryan's own acceptance metric:
        #: `tools/churn_metric.py` counts raw keys per visit AND residual
        #: components after joining `was_key` (`:139-140`), so the RAW column will
        #: jump for every visit after this publish and the RESIDUAL column is the
        #: one comparable with the pre-decision baseline in results 113 section 16.
        assert row["keys"] == 2, (ttl, row)
        assert row["people"] == 1, (ttl, row)


def test_the_provisional_ttl_is_what_splits_a_live_track():
    """The mechanism, not just the effect: an occlusion shorter than
    `PROV_TTL_S` is one pid and one longer than it is two, on a track the
    tracker itself never lost."""
    ttl = S.LIVE["PROV_TTL_S"]
    assert len(S.sweep_occlusion(ttl - 2.0).pids) == 1
    assert len(S.sweep_occlusion(ttl + 2.0).pids) == 2


# ------------------------------- task 113 B.0.2: the person.minted instrument


def _mints(run_ticks, *, ticks=40, then=None):
    """Drive a rig and collect every `person.minted` event it emitted.

    `run_ticks` and `then` take the TICK NUMBER, so the face they build can move.
    It has to: after task 113 B.3 a face held at one bbox is never minted, so a
    fixture about the mint ROW has to produce a mint first, and a still one would
    collect an empty list and assert nothing (the tests here would have passed on
    `rows == []` if they had been written the other way round).
    """
    rig = S.Rig()
    rows = []
    for i in range(ticks):
        rig.tick([run_ticks(i)])
        rows += [e for e in rig.stage.last_events if e.type == "person.minted"]
    for i in range(0 if then is None else ticks):
        rig.tick([then(ticks + i)])
        rows += [e for e in rig.stage.last_events if e.type == "person.minted"]
    return rows


def _moving(x=1200.0, **kw):
    """A face factory for `_mints`: `x` advances with the tick number."""
    return lambda n, _x=x, _kw=kw: S.face(
        _x + S.DWELL_MOVE_PX_PER_TICK * n, **_kw)


def test_a_mint_records_the_cosine_it_was_refused_at():
    """TASK 113 B.0.2, and this is the number history never wrote.

    `_assign_one` `continue`s past every pid under its bar, so the score a
    refused match got was retained NOWHERE -- and of 164 churn pairs where the
    ledger held a face live while minting another pid, the store cannot say
    whether the match failed narrowly or not at all (Part A.3).
    """
    rows = _mints(_moving(emb=S.A),
                  then=_moving(emb=S.drifted(S.A, 0.3)))
    assert len(rows) == 2, [r.detail for r in rows]
    first, second = rows[0].detail, rows[1].detail

    assert first["reason"] == "none_live" and first["best_cos"] is None
    assert first["live_pids"] == 0

    assert second["reason"] == "theta"
    assert second["best_cos"] == pytest.approx(0.3, abs=0.01)
    assert second["live_pids"] == 1
    assert second["theta"] == S.LIVE["ANON_THETA"]
    assert second["best_pid"] is not None


def test_the_mint_row_carries_the_tracks_status_and_motion_flag():
    """The two fields that PRICE the guard. A proposal of the form "mint only
    at `unknown_stable` or `known`" refuses every `identifying`-only mint, and
    that includes a real person who never moves four compensated pixels. These
    two fields together turn that cost into a count."""
    rows = _mints(_moving(emb=S.A))
    assert rows, "nothing minted, so the row's fields prove nothing"
    detail = rows[0].detail

    #: **THIS ASSERTION INVERTED WHEN THE GUARD LANDED, and the inversion is the
    #: guard's own receipt.** It read `status == "identifying"`, which is what a
    #: mint looked like before task 113 B.3: a face minted while the tracker was
    #: still deciding what it was. After Ryan's ruling a mint can only happen at
    #: `unknown_stable` or `known`, so a `person.minted` row that says
    #: `identifying` would mean the guard had been bypassed. The field that used
    #: to record the cost now proves the rule.
    assert detail["status"] in ("unknown_stable", "known"), detail
    assert detail["status"] != "identifying", (
        "a mint happened at `identifying`: the guard was bypassed")
    #: And `unknown_stable` is gated on the motion flag, so a mint at that status
    #: carries it -- the two fields agree, which is what makes either readable.
    if detail["status"] == "unknown_stable":
        assert detail["motion_validated"] is True, detail


def test_the_mint_row_carries_no_embedding():
    """Counts and flags. A vector on a ledger row is a face in the store."""
    rows = _mints(_moving(emb=S.A),
                  then=_moving(emb=S.drifted(S.A, 0.0)))
    for row in rows:
        blob = repr(row.detail)
        assert "array" not in blob and "ndarray" not in blob
        for key, value in row.detail.items():
            assert isinstance(value, (str, int, float, bool, type(None))), key


def test_the_mint_reason_never_claims_a_refusal_that_cannot_happen():
    """`concurrent` is NOT one of the values, and that is a finding rather than
    an omission: `_live_tokens` is not consulted anywhere between the match
    search and the mint -- only in the merge and consolidate paths -- so the
    mint path cannot refuse for concurrency. The fact is carried by
    `best_was_live` instead, so a reader can still see whether a concurrent
    exclusion would have applied without the row claiming one did."""
    import inspect

    from perception import persons

    src = inspect.getsource(persons.AnonLedger._assign_one)
    # B.0.2 RECORDS whether the best pid was live (`best_was_live`), so the
    # identifier occurs here now. What must not happen is the mint path
    # DECIDING on it -- that would be a third refusal reason.
    assert not _gated_on(src, "_live_tokens"), (
        "the mint path now decides on the live tokens; `reason` may need a "
        "third value and this test's premise has to be re-read")
    rows = _mints(_moving(emb=S.A),
                  then=_moving(emb=S.drifted(S.A, 0.0)))
    for row in rows:
        assert row.detail["reason"] in ("theta", "none_live")
        assert "best_was_live" in row.detail


def test_the_minted_row_is_not_a_room_event():
    """It is an instrument. ROOM.md does not need a line saying a stranger was
    minted, and putting it in `ROOM_EVENT_TYPES` would change what the robot is
    told about its own room as a side effect of adding a counter."""
    from perception.people import ROOM_EVENT_TYPES
    from perception.row_keys import PERSON_MINTED

    assert PERSON_MINTED == "person.minted"
    assert PERSON_MINTED not in ROOM_EVENT_TYPES


# --------------------------------- task 113 B.1, priced before it is built


#: The deployed pull rate (`PERCEPTION_PULL_HZ` 14 on gx10-1). The gate is a
#: per-TICK threshold, so the angular rate it corresponds to depends on it.
DEPLOYED_DT = 1.0 / 14.0


def test_the_compensation_gate_is_a_rate_that_depends_on_the_pull_rate():
    """`VIEWPOINT_SHIFT_PX` is per TICK, so **the blind band widens as the
    robot looks faster**: 0.4577 deg/s at 8 Hz, 0.8009 deg/s at the deployed
    14 Hz. gx10-1 computed 0.80 deg/s from the store side; this reaches the
    same number from the code side through the writer's own `pose_shift_px`,
    which is two derivations agreeing rather than one being fitted."""
    from perception.body_pose import pose_shift_px

    px_per_deg = abs(pose_shift_px(d_yaw_deg=1.0, d_pitch_deg=0.0)[0])
    per_tick = VIEWPOINT_SHIFT_PX / px_per_deg
    assert per_tick * 8 == pytest.approx(0.4577, abs=0.001)
    assert per_tick * 14 == pytest.approx(0.8009, abs=0.001)


@pytest.mark.parametrize("deg_per_s", [0.2, 0.4, 0.79])
def test_today_a_slow_pan_validates_a_picture_on_the_wall(deg_per_s):
    """Below the gate the reported shift is DISCARDED and the pose reference
    has already advanced, so the residual is lost -- and the picture drifts
    across the frame uncompensated until it passes `MIN_BBOX_MOTION_PX`."""
    row = S.phantom_panned(deg_per_s, mode="today", dt=DEPLOYED_DT)
    assert row["validated"] is True
    assert row["validated_after_s"] is not None


def test_b1_carrying_the_residual_stops_the_picture_being_validated():
    """B.1's whole claim, priced without building it: the sub-threshold shift
    is held and added to the next tick, so a slow pan accumulates into a shift
    that IS applied rather than into nothing."""
    for deg_per_s in (0.2, 0.4, 0.79, 2.0, 10.0):
        row = S.phantom_panned(deg_per_s, mode="residual", dt=DEPLOYED_DT)
        assert row["validated"] is False, row


@pytest.mark.parametrize("deg_per_s", [0.2, 0.4, 0.79])
def test_b1_holds_against_the_REAL_module_and_not_only_the_stand_in(deg_per_s):
    """The sequence-level claim, re-measured against `body_pose.HeadPoseMotion`
    itself rather than the harness's stand-in.

    The stand-in priced B.1 before it existed; once it exists, a test that only
    exercised the stand-in would go on passing if the real module were reverted.
    The mutation audit caught exactly that.
    """
    today = S.phantom_panned(deg_per_s, mode="today", dt=DEPLOYED_DT)
    real = S.phantom_panned(deg_per_s, mode="real", dt=DEPLOYED_DT)
    assert today["validated"] is True, "this rate is not in the blind band"
    assert real["validated"] is False, real
    person = S.phantom_panned(deg_per_s, mode="real", moving=True,
                              dt=DEPLOYED_DT)
    assert person["validated"] is True
    assert person["validated_after_s"] < 1.0


def test_b1_still_validates_a_real_person_and_what_it_costs_them():
    """**The half that decides whether the guard is worth having.** A guard
    that stops validating pictures and also stops validating people is not a
    guard. A person moving slowly in the WORLD still validates under B.1 at
    every pan rate, and the cost is a fraction of a second."""
    worst = 0.0
    for deg_per_s in (0.2, 0.4, 0.79, 2.0, 10.0):
        today = S.phantom_panned(deg_per_s, mode="today", moving=True,
                                 dt=DEPLOYED_DT)
        b1 = S.phantom_panned(deg_per_s, mode="residual", moving=True,
                              dt=DEPLOYED_DT)
        assert today["validated"] is True
        assert b1["validated"] is True, (deg_per_s, b1)
        worst = max(worst, b1["validated_after_s"] - today["validated_after_s"])
    assert worst < 0.5, f"B.1 delays a real person by {worst:.3f} s"


# ------------------- the fork, the dense drift, and the mint guard's price


def test_a_second_detection_does_not_mint_when_the_embedder_agrees():
    """A.3's largest class is "the ledger held a face LIVE and minted another
    pid anyway", and a spatial fork alone does NOT do it.

    Two boxes far enough apart are two TRACKS -- the tracker's own `IOU_MATCH`
    -- but the ledger matches the second against the live pid and keeps one.
    Two pids appear only when the EMBEDDER disagrees, which points the class at
    the drift rather than at the geometry.
    """
    for px in (140.0, 260.0, 400.0):
        same = S.fork(px, same_face=True)
        assert same["tracks"] == 2, (px, same)
        assert same["pids"] == 1, (px, same)
        assert same["people"] == 1

        other = S.fork(px, same_face=False)
        assert other["pids"] == 2, (px, other)


def test_the_drift_split_is_not_at_anon_theta():
    """**The measured boundary is 0.43/0.425, not `ANON_THETA` 0.48.**

    A face below theta is still matched against the VISIT's `evidence`, which
    `_assign_one` fills on every generous match, so the cosine at which a
    person stops being themselves is where the evidence stops carrying them --
    lower than the constant, and not derivable from it. A guard or a threshold
    change aimed at 0.48 would miss the number that actually decides.
    """
    assert S.drift_split(0.43)["pids"] == 1
    assert S.drift_split(0.425)["pids"] == 2
    assert S.LIVE["ANON_THETA"] == 0.48
    assert S.drift_split(S.LIVE["ANON_THETA"])["pids"] == 1, (
        "a face AT theta already splits; the evidence is not carrying it")


def test_the_mint_guard_never_mints_a_picture_and_delays_a_person():
    """The price of "mint only at `unknown_stable` or `known`", measured rather
    than argued, and with nothing of the guard built: the two moments it would
    sit between are the mint today and the track first reaching a status the
    rule admits.

    A picture never reaches one, so the rule never mints it -- which is the
    fix. A real person moving slowly reaches it late, so the rule delays their
    identity by a couple of seconds.
    """
    picture = S.guard_price(moving=False, dt=DEPLOYED_DT)
    assert picture["never_minted"] is True, "the guard minted a photograph"
    assert picture["minted_at_s"] is None
    assert picture["guard_fired_where_the_status_says"] is True

    person = S.guard_price(moving=True, dt=DEPLOYED_DT)
    assert person["never_minted"] is False, "the guard refused a real person"
    assert person["guard_fired_where_the_status_says"] is True
    #: THE PRICE RYAN WAS QUOTED, NOW MEASURED ON THE BUILT GUARD. A.2 predicted
    #: the mint at 3.143 s and the delay at 2.571 s with nothing of the guard
    #: written; the guard measures 3.142 and 2.57. Asserted to 50 ms, which is
    #: under one tick at the deployed rate -- a band that a prediction being
    #: right by luck would not survive.
    assert person["minted_at_s"] == pytest.approx(3.143, abs=0.05), person
    assert person["delay_s"] == pytest.approx(2.571, abs=0.05), person


def test_the_mint_guard_costs_no_presence():
    """The half that must not move. Admission is counted over DETECTIONS and
    has nothing to do with the mint, so a guard on the mint must leave the
    room's occupancy exactly as it was -- a person the robot cannot name is
    still a person in the room."""
    rows = {m: S.guard_price(moving=m, dt=DEPLOYED_DT) for m in (False, True)}
    for row in rows.values():
        assert row["entered_at_s"] is not None, "nothing entered the room"
        assert row["presence_unchanged"] is True, "the room's occupancy flickered"

    #: THE ASSERTION INVERTED WHEN THE GUARD LANDED, and the new form is the
    #: stronger one. It used to require `entered_at_s == minted_at_s`, which held
    #: only because both were 0.571 s before the guard existed. The guard's whole
    #: purpose is to separate them -- a photograph enters and never mints, a
    #: person enters and mints 2.57 s later -- so requiring equality would now
    #: assert the guard does not work.
    #:
    #: What must be true is that ENTRY IS THE SAME NUMBER in both cases while the
    #: mint is completely different: identical presence across a photograph and a
    #: person is presence not depending on the ledger, which is what this test
    #: exists to notice.
    assert rows[False]["entered_at_s"] == rows[True]["entered_at_s"], (
        "presence now depends on whether a pid was minted")
    assert rows[False]["minted_at_s"] is None and rows[True]["minted_at_s"], (
        "the two cases must differ in the MINT, or the fixture proves nothing")


# ------------------- the pair: the hold AND the hysteresis window


def test_the_hold_alone_restores_the_rejoin_but_not_the_lowered_bar():
    """gx10-1's placement of A.2's 0.43, priced as a pair.

    `PROV_TTL_S` decides whether there is anything left to match against;
    `ANON_HYSTERESIS_WINDOW_S` decides which BAR it is matched at. So:

      * with a 10 s hold, a face away 30 s cannot rejoin at any cosine -- its
        evidence is gone;
      * with the hold alone it rejoins, but at THETA, because `recent` is
        false after 1.5 s and the bar is the full one;
      * with both lengthened, it rejoins at the lowered bar -- and joins
        look-alike strangers for the same length of time, which is why the
        window was not lengthened.

    The hold is not useless on its own -- it turns "never" into "at theta" --
    and it does not move the bar. Both halves matter and the test asserts both.
    **RYAN RULED THE HOLD ON 2026-09-28 ("hold face evidence longer yes"), SO
    "TODAY" IS NOW THE MIDDLE ROW.** `PROV_TTL_S` is 300 s and
    `ANON_HYSTERESIS_WINDOW_S` is still 1.5 s, which is B.4's measured answer to
    his tension -- see `stranger_table`. The three rows below are unchanged as
    physics; which one is "today" moved.
    """
    away = 30.0

    #: TODAY, after B.4: the face rejoins, at THETA. This was the "hold alone"
    #: row before the ruling and it is the live configuration now.
    today = S.rejoin_cos(away)
    assert today["today"] is True
    assert today["never_rejoins"] is False, today
    assert today["rejoin_at_cos"] == pytest.approx(S.LIVE["ANON_THETA"], abs=0.01)

    #: WHAT THE OLD 10 s HOLD DID, kept because it is the thing the ruling
    #: changed: a face away longer than the hold could not rejoin at ANY cosine.
    before = S.rejoin_cos(away, prov_ttl_s=10.0)
    assert before["today"] is False
    assert before["never_rejoins"] is True, before

    #: THE PAIR, WHICH RYAN DID NOT GET AND B.4 EXPLAINS WHY. Lengthening the
    #: window too lowers the bar to `theta - ANON_HYSTERESIS_OFFSET`, which is
    #: what a drifted face needs -- and it joins look-alike STRANGERS for the
    #: same 300 s, because the lenient bar cannot tell the two apart. Kept as a
    #: measurement of the road not taken; `stranger_table` is the reason.
    pair = S.rejoin_cos(away, prov_ttl_s=300.0, window_s=300.0)
    assert pair["rejoin_at_cos"] < today["rejoin_at_cos"], (pair, today)
    assert pair["rejoin_at_cos"] == pytest.approx(
        S.LIVE["ANON_THETA"] - S.LIVE["ANON_HYSTERESIS_OFFSET"], abs=0.01)


def test_a_face_back_within_the_hysteresis_window_gets_the_lowered_bar_today():
    """The window is 1.5 s, so this is the only absence today's code treats
    leniently -- and it is why the drift sweep, which never leaves the frame,
    measured 0.43 rather than theta."""
    quick = S.rejoin_cos(3.0)
    assert quick["never_rejoins"] is False
    assert quick["rejoin_at_cos"] == pytest.approx(S.LIVE["ANON_THETA"], abs=0.01)
    assert S.drift_split(0.43)["pids"] == 1, (
        "the in-frame drift no longer gets the lowered bar")


# ---------------- B.4: the look-alike stranger, which sized the window

def test_the_hold_is_the_ruled_value_and_the_window_is_not_lengthened():
    """**RYAN'S RULING, AS TWO CONSTANTS** (2026-09-28): "hold face evidence
    longer yes, but there is a tension with responsive action when somebody who
    was not present approaches the robot."

    The hold went to 300 s. The window did NOT go with it, and that is B.4's
    measured answer to the tension rather than a thing left undone -- the table
    below is why. Both values are read from the module, so this test fails if
    either is edited without the reasoning beside it being revisited.
    """
    assert S.LIVE["PROV_TTL_S"] == 300.0
    assert S.LIVE["ANON_HYSTERESIS_WINDOW_S"] == 1.5


def test_a_look_alike_stranger_is_joined_for_exactly_the_windows_length():
    """**THE MEASUREMENT THAT SET THE WINDOW.** A different face arriving after
    one left is joined to the departed pid for as long as the lenient bar is in
    force -- and a joined stranger is not minted, not greeted and fires no
    arrival wake, which is the responsiveness in Ryan's tension.

    The exposure is the window's own length, so this drives both sides of the
    boundary at today's 1.5 s: a stranger at 1.0 s is joined, one at 2.0 s is a
    new person. A test that only drove the safe side would pass on a window of
    any length.
    """
    inside = S.stranger_joined(0.45, 1.0, window_s=1.5)
    assert inside["stranger_joined"] is True, inside
    assert inside["pids"] == 1

    outside = S.stranger_joined(0.45, 2.0, window_s=1.5)
    assert outside["stranger_joined"] is False, outside
    assert outside["pids"] == 2, "the stranger did not get their own identity"


def test_lengthening_the_window_to_the_hold_joins_a_stranger_five_minutes_later():
    """The proposal Ryan was offered, priced: with the window at 300 s a
    look-alike arriving FOUR AND A HALF MINUTES after he left inherits his pid.
    That is the cost he would have paid for drift tolerance, and it is why the
    window stayed where it was."""
    row = S.stranger_joined(0.45, 290.0, window_s=300.0)
    assert row["stranger_joined"] is True, row
    assert row["pids"] == 1

    #: ...and at today's window the same stranger is a new person.
    assert S.stranger_joined(0.45, 290.0, window_s=1.5)["pids"] == 2


def test_the_hold_alone_joins_no_stranger_at_any_distance():
    """The half of the ruling that is free. Outside the window the bar is the
    full `ANON_THETA` 0.48, and a look-alike at 0.43 to 0.47 is below it -- so
    the 300 s hold buys the return without buying a single wrong join. Driven at
    every cosine the lenient band covers, at the far end of the hold."""
    for cos in (0.43, 0.45, 0.47):
        row = S.stranger_joined(cos, 290.0, window_s=1.5, prov_ttl_s=300.0)
        assert row["stranger_joined"] is False, row
        assert row["pids"] == 2, (cos, row)


def test_the_window_recommendation_is_derived_from_the_table_not_chosen():
    """The default is the longest window with no join anywhere in the grid, and
    the grid says 1.5 s -- today's value. Asserted through the function that
    derives it, so the recommendation cannot drift from the rows behind it."""
    t = S.stranger_table(aways=(5.0, 30.0, 120.0, 290.0))
    assert t["longest_clean_window_s"] == 1.5, t["windows_with_no_join"]
    assert t["windows_with_no_join"] == [1.5]
    #: Every window longer than 1.5 s joins somebody in this grid.
    for w in (10.0, 30.0, 60.0, 300.0):
        assert any(r["stranger_joined"] for r in t["rows"]
                   if r["hysteresis_window_s"] == w), w
