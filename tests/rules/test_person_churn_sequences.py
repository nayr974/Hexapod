"""Task 113 Part A.2: the synthetic sequences, as tests.

The harness lives in `bench/113/gx10-2/sequences.py` and drives the DEPLOYED
stages -- `track.TrackManager`, `persons.AnonLedger`, `people.PeopleModel`,
through `people.PersonsStage` -- on scripted detections under the live
constants. This file asserts the findings so **Part B runs against the same
sequences**: a guard that changes one of these numbers has to say so here.

Nothing is re-implemented. Every constant is read from the module that owns it,
and a sweep that moves one (`PROV_TTL_S`, in the lifetime sweep) says which
value it ran at and puts it back.
"""
from __future__ import annotations

import importlib.util
import pathlib
import sys

import pytest
from perception.persistence import VIEWPOINT_SHIFT_PX
from perception.pixel_scale import MIN_BBOX_MOTION_PX


def _harness():
    """The bench harness, loaded by path.

    Loaded rather than imported because `bench/` is not a package and putting
    it on `sys.path` at module scope is an import-order edit every linter is
    right to object to. The file is THE harness the bench table was produced
    with -- not a copy of it -- so a sweep that changes there changes here.
    """
    path = (pathlib.Path(__file__).resolve().parents[2]
            / "bench" / "113" / "gx10-2" / "sequences.py")
    spec = importlib.util.spec_from_file_location("churn_sequences", path)
    assert spec and spec.loader, path
    module = importlib.util.module_from_spec(spec)
    # REGISTERED BEFORE IT IS EXECUTED. `@dataclass` resolves its annotations
    # through `sys.modules[cls.__module__]`, so a module executed while absent
    # from that table fails on its first dataclass with a bare
    # `AttributeError: 'NoneType' object has no attribute '__dict__'`.
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


S = _harness()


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
    """
    p = S.phantom(400)
    assert p.minted_at is not None, "a still face was never minted"
    assert p.minted_at <= S.LIVE["MINT_FRAMES"] + 1, p.minted_at
    assert p.admitted_at is not None and p.entered_at is not None
    assert p.motion_validated is False
    assert p.status == "identifying"
    assert p.banked >= 1, "the phantom did not reach a durable bank"


def test_nothing_outside_the_tracker_reads_motion_validated():
    """The claim the sequence above rests on, asserted over the source.

    `motion_validated` gates the `unknown_stable` transition and nothing else.
    If a guard is ever added in `people.py` or `persons.py` that reads it, this
    test fails and the phantom sequence's premise has to be re-read.
    """
    import inspect

    from perception import people, persons

    for module in (people, persons):
        assert "motion_validated" not in inspect.getsource(module), module.__name__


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
    longer than it re-mints. At today's 10 s a 20 s gap costs a second pid; at
    30 s and beyond the same sequence is one pid and one key.

    The swept rows say which value they ran at, so no reader takes one for a
    measurement of today."""
    today = S.sweep_evidence_lifetime(S.LIVE["PROV_TTL_S"])
    assert today["today"] is True
    assert today["pids"] == 2, "today's TTL no longer splits a 20 s gap"
    assert today["people"] == 1, "the split is joined only by the was_key edge"
    for ttl in (30.0, 60.0, 300.0):
        row = S.sweep_evidence_lifetime(ttl)
        assert row["pids"] == 1, (ttl, row)
        assert row["keys"] == 1, (ttl, row)


def test_the_provisional_ttl_is_what_splits_a_live_track():
    """The mechanism, not just the effect: an occlusion shorter than
    `PROV_TTL_S` is one pid and one longer than it is two, on a track the
    tracker itself never lost."""
    ttl = S.LIVE["PROV_TTL_S"]
    assert len(S.sweep_occlusion(ttl - 2.0).pids) == 1
    assert len(S.sweep_occlusion(ttl + 2.0).pids) == 2
