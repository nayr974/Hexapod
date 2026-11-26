"""BRIEF 652b: a voice from straight ahead does not turn the head away.

THE FAULT. `OrientReflex.feed` read `body.doa`'s `doa_deg` as the contract
said (`body-protocol-v2.md` 3.9: "in the head frame, positive left"), so a
reading's distance from ahead was `|doa_deg|`. The body sends the ReSpeaker's
angle in degrees with no sign change (`body/shell/audio.py:
maybe_send_sensors`): 0 to 180 with 90 straight ahead. A voice from in front
of the head (live median 88, 569 of his in-view voice turns 11-19..11-26)
passed `MIN_OFF_DEG` and the head was sent to `head_yaw + ~90`, clamped: the
head turning away from him as he spoke.

THE PROOF (read-only, gx10-1's store; the query is the scratch `proof.py`
named in the commit): his voice/web turns on `reachy`, each against the
nearest `body.doa` row (max gap 2.92 s) and his bearing in the head's frame
from the settled `follow` pose on `id:Ryan` (`body.pose.yaw_deg`) less the
head's yaw on the doa row (`head_yaw_deg`). 580 turns in view. AHEAD IS
SETTLED: with his face within 10 deg of the head's forward line (569), the
reading's median is 88 and 557 lie within `MIN_OFF_DEG` of 90. THE SIDE IS
NOT: of the 12 turns with his face 8 deg or more to a side, 7 put him on the
side `90 - doa` names (correlation 0.16; 0.05 over all 580). So the certain
half lands: 90 is ahead and a reading within `MIN_OFF_DEG` of it turns
nothing; a reading far off turns nothing either, because which way to turn is
unproven (`DOA_LEFT_END` is None), and the arm that would turn toward a side
is skipped with that reason.
"""

from __future__ import annotations

import pathlib
import re

import pytest
from brain.body import orient
from brain.body.gaze_policy import Explore, Orient
from brain.body.orient import MIN_OFF_DEG, OrientReflex

from tests.rules.test_social_orient import reflex_rig

REPO = pathlib.Path(__file__).resolve().parents[2]
CONSOLE = REPO / "console" / "index.html"
CONTRACT = REPO / "docs" / "contracts" / "body-protocol-v2.md"


def two(reflex: OrientReflex, clock, a: float, b: float, head_yaw: float = 0.0) -> bool:
    reflex.feed(a, None, head_yaw, clock.at)
    clock.at += 1.0
    return reflex.feed(b, None, head_yaw, clock.at)


def test_a_voice_at_90_straight_ahead_moves_no_head(tmp_path) -> None:
    """His report: he speaks from in front and the head turns away. On the
    pre-fix code 90 and 91 are `>= MIN_OFF_DEG` "off the current yaw" and the
    second sets an `Orient` to the clamp."""
    clock, relay, reflex = reflex_rig(tmp_path)
    assert two(reflex, clock, 90.0, 91.0) is False
    assert isinstance(relay.policy.policy, Explore)
    assert reflex.counts["orients"] == 0 and reflex.counts["near"] == 2
    # the live median and quartiles of his in-view turns, from a turned head
    for a, b in ((88.0, 86.0), (73.0, 75.0), (93.0, 95.0), (83.0, 81.0)):
        clock.at += 1.0
        assert two(reflex, clock, a, b, head_yaw=40.0) is False
    assert reflex.counts["orients"] == 0


def test_the_edge_of_near_is_measured_from_90(tmp_path) -> None:
    """`MIN_OFF_DEG` either side of 90 is near; one past it is far."""
    assert orient.off_ahead_deg(90.0) == 0.0
    assert orient.off_ahead_deg(90.0 - MIN_OFF_DEG + 1) < MIN_OFF_DEG
    assert orient.off_ahead_deg(90.0 + MIN_OFF_DEG - 1) < MIN_OFF_DEG
    assert orient.off_ahead_deg(0.0) == orient.off_ahead_deg(180.0) == 90.0


def test_a_voice_far_off_turns_nothing_while_its_side_is_unproven(tmp_path) -> None:
    """The certain half. 175 was "175 deg left" to the pre-fix code, which
    orients; 5 was "near". Neither side is proven, so neither turns."""
    assert orient.DOA_LEFT_END is None, (
        "the side is unproven by the rows (652b); whoever proves it changes this "
        "and un-skips the side arm below")
    assert orient.head_bearing_deg(10.0) is None
    clock, relay, reflex = reflex_rig(tmp_path)
    assert two(reflex, clock, 175.0, 176.0) is False
    clock.at += 1.0
    assert two(reflex, clock, 5.0, 6.0) is False
    assert isinstance(relay.policy.policy, Explore)
    assert reflex.counts["orients"] == 0 and reflex.counts["side_unknown"] == 2


@pytest.mark.skip(reason="652b: the live rows do not settle which end of 0..180 is the "
                         "robot's left (7 of 12 off-centre turns agree with 90 - doa), so "
                         "there is no proven side to turn toward")
def test_a_voice_well_to_a_side_turns_toward_that_side(tmp_path) -> None:  # pragma: no cover
    clock, relay, reflex = reflex_rig(tmp_path)
    assert two(reflex, clock, 10.0, 12.0) is True
    assert relay.policy.policy.yaw_deg > 0


@pytest.mark.parametrize(("end", "sign"), [("low", 1.0), ("high", -1.0)])
def test_once_a_side_is_named_the_turn_follows_it(tmp_path, monkeypatch, end, sign) -> None:
    """The mechanism the skipped arm will use, so a proof is a one-line change:
    `low` means `90 - doa` is the bearing, positive left; `high` its mirror."""
    monkeypatch.setattr(orient, "DOA_LEFT_END", end)
    assert orient.head_bearing_deg(10.0) == sign * 80.0
    clock, relay, reflex = reflex_rig(tmp_path)
    assert two(reflex, clock, 10.0, 14.0) is True
    policy = relay.policy.policy
    assert isinstance(policy, Orient) and policy.yaw_deg == sign * 60.0
    # and ahead is still ahead whichever end is left
    clock, relay, reflex = reflex_rig(tmp_path)
    assert two(reflex, clock, 90.0, 92.0) is False


def test_the_console_prints_how_far_off_ahead_and_claims_no_side() -> None:
    """The Body senses card printed the raw reading ("83°") under a note that
    said under 90 is left. It now prints the distance from ahead, the one
    proven half ("7° off ahead"), and does not name a side."""
    source = CONSOLE.read_text("utf-8")
    m = re.search(r"const soundFrom = v => (.*?);\n", source, re.S)
    assert m, "no soundFrom"
    body = m.group(1)
    assert "Math.abs(v - 90)" in body and "off ahead" in body
    senses = source.split("function sensesGlance(", 1)[1]
    senses = senses.split("el(\"h3\", null, \"touches and double taps", 1)[0]
    assert "soundFrom((sound.json || {}).doa_deg)" in senses
    assert "soundFrom((sounds[0].json || {}).doa_deg)" in senses
    assert "degree((sound.json || {}).doa_deg)" not in senses
    assert "to its left" not in senses and "to its right" not in senses
    # mirror the arrow in Python on the live figures: 90 -> 0, 83 -> 7, 150 -> 60
    for v, want in ((90.0, "0° off ahead"), (83.0, "7° off ahead"), (150.0, "60° off ahead")):
        assert f"{round(abs(v - 90))}° off ahead" == want


def test_the_contract_says_what_the_body_sends() -> None:
    text = CONTRACT.read_text("utf-8")
    sec = text.split("### 3.9 `sensors`", 1)[1].split("### 3.10", 1)[0]
    assert "positive left" not in sec
    assert "90" in sec and "straight ahead" in sec
