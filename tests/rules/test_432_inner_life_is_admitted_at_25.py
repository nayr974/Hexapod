"""432 part (4): `inner_life` enters `PRIORITY` at 25 (planning's ruling).

Brief `docs/tasks/432-four-small-findings-from-the-425-to-431-landings.md`:
the brief said 35; planning ruled 25, below `presence` (30) and above
`proactive`/`ritual` (20), and the same row in
`docs/rules/brain-core.md` section 2. This file is the test that holds the two
tables equal: every trigger the section names with a value is a `PRIORITY`
key with that value, and nothing in `PRIORITY` is missing from the section.
"""
from __future__ import annotations

import pathlib
import re

from brain.turn import states

REPO = pathlib.Path(__file__).resolve().parents[2]
BRAIN_CORE = REPO / "docs" / "rules" / "brain-core.md"

#: A section-2 row whose first cell is one backticked trigger name and whose
#: second is its admission value. "Unknown trigger default" and "Never drop a
#: real user turn" are not triggers and do not match.
ROW = re.compile(r"^\|\s*`(?P<trigger>[a-z_]+)`\s*\|\s*(?P<value>\d+)\s*\|", re.MULTILINE)


def section_2() -> dict[str, int]:
    text = BRAIN_CORE.read_text(encoding="utf-8")
    body = text.split("## 2. Admission priorities", 1)[1].split("\n## 3.", 1)[0]
    return {m["trigger"]: int(m["value"]) for m in ROW.finditer(body)}


def test_the_brain_core_table_and_PRIORITY_agree():
    assert section_2() == states.PRIORITY


def test_inner_life_is_25_below_presence_and_above_proactive_and_ritual():
    """Planning's ruling on 432 (4): a wake ("Ryan just arrived") outranks the
    robot's own thinking pass, and that pass outranks the robot's remarks and
    rituals. The brief's 35 was an error."""
    p = states.PRIORITY
    assert p[states.INNER_LIFE_TRIGGER] == 25 == section_2()["inner_life"]
    assert p[states.INNER_LIFE_TRIGGER] < p[states.PRESENCE_TRIGGER], "a wake outranks it"
    assert p[states.INNER_LIFE_TRIGGER] > p["proactive"]
    assert p[states.INNER_LIFE_TRIGGER] > p["ritual"]
    assert states.priority_of(states.INNER_LIFE_TRIGGER) == 25, "no longer the default"


def test_inner_life_is_the_robots_own_and_never_a_wake():
    """The pass is robot-internal (read-only, on `reachy-iv`, never spoken):
    asleep, it is refused by the gate's backstop like `iv_proposal`, and it
    can never be what wakes the robot."""
    assert states.INNER_LIFE_TRIGGER in states.ROBOT_TRIGGERS
    assert states.INNER_LIFE_TRIGGER not in states.WAKE_TRIGGERS
