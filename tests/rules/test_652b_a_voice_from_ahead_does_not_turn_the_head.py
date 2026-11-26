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
was skipped with that reason.

BRIEF 652c proved the side (`test_652c_the_side_of_a_voice_is_proven`): low
is the robot's left, `DOA_LEFT_END` is "low", the side arm is un-skipped and
the far-off arm now turns toward the proven side.
"""

from __future__ import annotations

import json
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
SCHEMA = REPO / "docs" / "contracts" / "body-protocol-v2.schema.json"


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


def test_a_voice_far_off_turns_toward_the_proven_side(tmp_path) -> None:
    """Was the certain half ("neither side is proven, so neither turns"). 652c
    proved the end (`test_652c_the_side_of_a_voice_is_proven`): low is the
    robot's left. 175 was "175 deg left" to the pre-fix code; it is 85 deg
    RIGHT. 5 was "near"; it is 85 deg left."""
    assert orient.DOA_LEFT_END == "low", "652c proved low is the robot's left"
    assert orient.head_bearing_deg(10.0) == 80.0
    clock, relay, reflex = reflex_rig(tmp_path)
    assert two(reflex, clock, 175.0, 176.0) is True
    assert isinstance(relay.policy.policy, Orient) and relay.policy.policy.yaw_deg < 0
    assert reflex.counts["side_unknown"] == 0
    clock, relay, reflex = reflex_rig(tmp_path)
    assert two(reflex, clock, 5.0, 6.0) is True
    assert isinstance(relay.policy.policy, Orient) and relay.policy.policy.yaw_deg > 0


def test_a_voice_well_to_a_side_turns_toward_that_side(tmp_path) -> None:
    """Skipped by 652b while the side was unproven; 652c's proof un-skips it."""
    clock, relay, reflex = reflex_rig(tmp_path)
    assert two(reflex, clock, 10.0, 12.0) is True
    assert relay.policy.policy.yaw_deg > 0


@pytest.mark.parametrize(("end", "sign"), [("low", 1.0), ("high", -1.0)])
def test_once_a_side_is_named_the_turn_follows_it(tmp_path, monkeypatch, end, sign) -> None:
    """The mechanism the side arm uses: `low` (proven, 652c) means `90 - doa`
    is the bearing, positive left; `high` its mirror."""
    monkeypatch.setattr(orient, "DOA_LEFT_END", end)
    assert orient.head_bearing_deg(10.0) == sign * 80.0
    clock, relay, reflex = reflex_rig(tmp_path)
    assert two(reflex, clock, 10.0, 14.0) is True
    policy = relay.policy.policy
    assert isinstance(policy, Orient) and policy.yaw_deg == sign * 60.0
    # and ahead is still ahead whichever end is left
    clock, relay, reflex = reflex_rig(tmp_path)
    assert two(reflex, clock, 90.0, 92.0) is False


def test_the_console_prints_the_side_of_a_sound() -> None:
    """The Body senses card printed the raw reading ("83°") under a note that
    said under 90 is left. 652b printed the distance from ahead alone; 652c
    proved low is left, so it prints the side: "N° left of ahead", "N° right
    of ahead", or "ahead" within a few degrees."""
    source = CONSOLE.read_text("utf-8")
    m = re.search(r"const soundFrom = v => (.*?);\n", source, re.S)
    assert m, "no soundFrom"
    body = m.group(1)
    assert "Math.abs(v - 90)" in body and "° left of ahead" in body
    assert "° right of ahead" in body and '"ahead"' in body
    assert "off ahead" not in body
    assert re.search(r"v < 90 \? \"° left of ahead\"", body), "left must be the low side"
    senses = source.split("function sensesGlance(", 1)[1]
    senses = senses.split("el(\"h3\", null, \"touches and double taps", 1)[0]
    assert "soundFrom((sound.json || {}).doa_deg)" in senses
    assert "soundFrom((sounds[0].json || {}).doa_deg)" in senses
    assert "degree((sound.json || {}).doa_deg)" not in senses
    assert "to its left" not in senses and "to its right" not in senses
    # mirror the arrow in Python on the live figures: 90 -> ahead, 21 -> 69 left, 155 -> 65 right
    for v, want in ((90.0, "ahead"), (93.0, "ahead"), (21.0, "69° left of ahead"),
                    (155.0, "65° right of ahead")):
        assert sound_from(v) == want


def sound_from(v: float) -> str:
    """The console's `soundFrom` in Python (AHEAD_WITHIN 5)."""
    off = round(abs(v - 90))
    if off <= 5:
        return "ahead"
    return f"{off}° left of ahead" if v < 90 else f"{off}° right of ahead"


def test_the_contract_says_what_the_body_sends() -> None:
    text = CONTRACT.read_text("utf-8")
    sec = text.split("### 3.9 `sensors`", 1)[1].split("### 3.10", 1)[0]
    # the old claim (zero ahead, "positive left" as the reading itself) is gone;
    # 652c names positive left only for the bearing `90 - doa_deg`
    assert "in the head frame, positive left" not in sec
    assert "90" in sec and "straight ahead" in sec
    # 652c: the side is proven, and the contract names it
    assert "BELOW 90 is the robot's LEFT" in sec and "90 - doa_deg" in sec and "652c" in sec
    assert "NOT yet proven" not in sec
    schema = json.loads(SCHEMA.read_text("utf-8"))
    found = []

    def walk(node) -> None:
        if isinstance(node, dict):
            d = node.get("doa_deg")
            if isinstance(d, dict) and "description" in d:
                found.append(d["description"])
            for v in node.values():
                walk(v)
        elif isinstance(node, list):
            for v in node:
                walk(v)

    walk(schema)
    assert found and all("BELOW 90 is the robot's LEFT" in t and "90 - doa_deg" in t for t in found)
    assert not any("unproven" in t for t in found)
