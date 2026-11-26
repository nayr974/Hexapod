"""BRIEF 652c: the side of a voice is proven, and the head turns toward it.

652b landed the certain half (90 is ahead) and left `orient.DOA_LEFT_END`
None, so a voice far to one side turned nothing. THE PROOF is
`tests/fixtures/doa_side_652c.json`: every one of Ryan's voice turns on
`reachy` from 2026-11-26T22:54Z (read on gx10-1 at 23:00:27Z with 652b's
`proof.py`), 8 turns, each with a `body.doa` row at most 0.51 s away and
`n_present` 1. He stood to one side on purpose, and WHICH side comes from the
camera, not his word: the settled `follow` poses on `id:Ryan` before and after
hold the head at yaw +78.9 to +89.5 deg (positive LEFT, contracts 3.5/4.10),
so he stood ~85 deg to the robot's left. With the head turned to him (H +78 to
+85) the reading sat near 90 (93, 94, 85, 64, 84: ahead). With the head
turned toward ahead (H -41.8, -6.8, +3.7) it read 48, 21, 25: the LOW side.
So low is the robot's left, and the bearing (positive left) is `90 - doa_deg`.
"""

from __future__ import annotations

import json
import pathlib

from brain.body import orient
from brain.body.gaze_policy import Explore, Orient
from brain.body.orient import MIN_OFF_DEG

from tests.rules.test_social_orient import reflex_rig

REPO = pathlib.Path(__file__).resolve().parents[2]
ROWS = json.loads((REPO / "tests" / "fixtures" / "doa_side_652c.json").read_text("utf-8"))["rows"]
#: his side from the camera: the head's yaw while it held his face, settled
HIS_YAW = [r["P"] for r in ROWS if r["P"] is not None]
#: the head on him: a reading of where he is is a reading of ahead
AHEAD = [r for r in ROWS if r["P"] is not None]
#: the head toward ahead while he stood far to its left
DECISIVE = [r for r in ROWS if r["P"] is None]


def two(reflex, clock, a: float, b: float, head_yaw: float = 0.0) -> bool:
    reflex.feed(a, None, head_yaw, clock.at)
    clock.at += 1.0
    return reflex.feed(b, None, head_yaw, clock.at)


def test_the_rows_are_the_proof_as_read() -> None:
    """The fixture is the read, unedited: 8 voice turns, each in view, each
    with a doa row within 0.51 s; the camera puts him ~85 deg left."""
    assert len(ROWS) == 8 and {r["src"] for r in ROWS} == {"voice"}
    assert all(r["n_present"] == 1 and r["gap"] <= 0.51 for r in ROWS)
    assert min(HIS_YAW) >= 78.0 and max(HIS_YAW) <= 90.0
    assert [r["doa"] for r in AHEAD] == [93.0, 94.0, 85.0, 64.0, 84.0]
    assert [(r["H"], r["doa"]) for r in DECISIVE] == [(-41.8, 48.0), (-6.8, 21.0), (3.7, 25.0)]


def test_low_is_the_robots_left() -> None:
    """The three decisive rows: the head toward ahead, he far to its left,
    the reading low. The module names that end and reads each as left."""
    assert orient.DOA_LEFT_END == "low"
    for r in DECISIVE:
        bearing = orient.head_bearing_deg(r["doa"])
        assert bearing is not None and bearing > 0, r
        assert bearing == 90.0 - r["doa"]


def test_with_the_head_on_him_his_voice_reads_ahead_and_turns_nothing(tmp_path) -> None:
    """The five rows with the head on him (H +78..+85): each reading is a
    bearing within `MIN_OFF_DEG` of ahead, and the live pairs 93/94 and 84/85
    move no head."""
    for r in AHEAD:
        bearing = orient.head_bearing_deg(r["doa"])
        assert bearing is not None and abs(bearing) < MIN_OFF_DEG, r
    for a, b, h in ((93.0, 94.0, 84.2), (84.0, 85.0, 81.4)):
        clock, relay, reflex = reflex_rig(tmp_path)
        assert two(reflex, clock, a, b, head_yaw=h) is False
        assert isinstance(relay.policy.policy, Explore)
        assert reflex.counts["orients"] == 0 and reflex.counts["near"] == 2


def test_his_voice_from_the_left_turns_the_head_left(tmp_path) -> None:
    """22:58:26 and 22:58:55: the head near ahead, readings 21 and 25. The
    head is sent toward + (left), where the camera had him."""
    clock, relay, reflex = reflex_rig(tmp_path)
    assert two(reflex, clock, 21.0, 25.0, head_yaw=0.0) is True
    policy = relay.policy.policy
    assert isinstance(policy, Orient) and policy.yaw_deg > 0
    assert reflex.counts["side_unknown"] == 0


def test_a_voice_on_the_high_side_turns_the_head_right(tmp_path) -> None:
    """The mirror: 155 and 158 are 65 and 68 deg to the robot's right."""
    assert orient.head_bearing_deg(155.0) == -65.0
    clock, relay, reflex = reflex_rig(tmp_path)
    assert two(reflex, clock, 155.0, 158.0, head_yaw=0.0) is True
    policy = relay.policy.policy
    assert isinstance(policy, Orient) and policy.yaw_deg < 0
