"""Golden: the STT substitution table.

Ported from RRRobot `cortex/tests/test_substitutions.py` at commit `fae7481`.
(Location: `cortex/`, not `brain/tests/` -- see the note at the top of
`tests/golden/test_turn_end.py`.)

Disposition of the source file: 11 tests -- 0 carried, 6 re-derived, 5
dropped. Full mapping in `bench/13/golden/dispositions.tsv`.

Nothing is carried, and the reason is one fact: **there is no substitution
service in this brain.** `grep -rn substitut brain/src` finds one hit, a
comment in `brain/turn/gates.py:138-157` explaining where
`SEEDED_WAKE_ALIASES` came from. `apply_substitutions`, `set_substitutions`,
`reload()`, the mtime cache and the two `/v1/stt_substitutions` endpoints all
have no successor here:

* `docs/rules/voice-gateway.md` section 5 carries the mechanism with the port
  note "carry: **re-check whether the chosen STT runtime has a biasing hook**"
  -- the rewrite is allowed to replace the surface rewrite with decoder
  biasing, and until task 04's engine is settled nothing implements either.
* The console half moved: `docs/contracts/console-api.md:44` makes the table
  `PUT /api/stt/substitutions`, which is Part A of this task and another
  agent's file.

What the table's *content* still does in this brain is wake the robot: the
seven entries whose `to` is its name are the wake names and aliases the rest
and floor gates match on (`brain/turn/gates.py:139-157`). So the four tests
below re-derive the six RRRobot tests that pinned semantics -- whole-word,
case-insensitive, normalising, fail-open -- onto the consumer that survived,
and pin the table itself against the rules doc. The five that tested the
config file, the mtime hot reload and the two HTTP endpoints are dropped.
"""

from __future__ import annotations

import dataclasses

import pytest
from brain.turn.gates import (
    DEFAULT_WAKE_NAMES,
    SEEDED_WAKE_ALIASES,
    GateConfig,
    name_in,
    name_pattern,
    rest_gate_decision,
)

pytestmark = pytest.mark.asyncio

#: `docs/rules/voice-gateway.md` section 5, entries 1-8, verbatim.
TABLE = (
    ("Richie", "Reachy"),
    ("Ritchie", "Reachy"),
    ("Reachie", "Reachy"),
    ("Rachine", "Reachy"),
    ("Ricci", "Reachy"),
    ("Sydney", "Sidney"),
    ("Reggie", "Reachy"),
    ("Richia", "Reachy"),
)


async def test_the_table_is_the_eight_recorded_entries():
    """RE-DERIVED from `cortex/tests/test_substitutions.py::test_apply_basic_and_case`.

    Decision: `docs/rules/voice-gateway.md` section 5, entries 1-8, each
    "carry" except entry 6 (`Sydney -> Sidney`), "carry only if the person is
    still in scope". The table has no runtime here, so what is asserted is
    that every entry whose `to` is the robot's name is a name the gates match,
    and that the one whose `to` is a person is not.
    """
    names = GateConfig().all_names
    for src, dst in TABLE:
        if dst == "Reachy":
            assert src.lower() in names, f"{src} -> {dst} is not a wake name"
        else:
            assert src.lower() not in names
            assert dst.lower() not in names

    # and the split between the two knobs, which is where they actually live
    assert set(SEEDED_WAKE_ALIASES) == {
        "Richie", "Ritchie", "Reachie", "Rachine", "Ricci", "Richia",
    }
    assert "Reggie" in DEFAULT_WAKE_NAMES and "Reachy" in DEFAULT_WAKE_NAMES


async def test_apply_basic_and_case():
    """RE-DERIVED from `::test_apply_basic_and_case`.

    The original asserted `apply_substitutions("Hey Richie, look.") == "Hey
    Reachy, look."` and that the match is case-insensitive. The rewrite does
    not rewrite the text -- the port note leaves that to the STT runtime --
    so what is carried is the effect the rewrite existed for: the mishearing
    still reaches the robot's name, in any case.
    """
    names = GateConfig().all_names
    assert name_in("Hey Richie, look.", names)
    assert name_in("hey richie!", names)
    assert name_in("RICHIE", names)
    assert rest_gate_decision("Hey Richie, look.", True, names) == ("wake", "name-heard")


async def test_apply_word_boundary():
    """RE-DERIVED from `::test_apply_word_boundary`.

    "never mid-token" -- `apply_substitutions("enriched Richies")` was a
    no-op. `name_pattern` is the `\\b...\\b` alternation that keeps the same
    promise (`floor.py:72-73`, "'preachy' and 'reachyness' must NOT hit").
    """
    names = GateConfig().all_names
    assert not name_in("enriched Richies", names)
    assert not name_in("that sermon was preachy", names)
    assert not name_in("reachyness intensifies", names)
    assert name_pattern(names) is not None


async def test_malformed_entries_skipped_fail_open():
    """RE-DERIVED from `::test_malformed_entries_skipped_fail_open` and
    `::test_set_normalizes_defaults`.

    "a bad config must never break the STT path" (`substitutions.py:63-78`).
    `GateConfig.all_names` is the normaliser now: blanks dropped, whitespace
    stripped, lowercased, deduped, canonical first -- and a table of nothing
    but junk leaves the gate with no pattern rather than an exception.
    """
    config = dataclasses.replace(
        GateConfig(),
        wake_names=("  Reachy  ",),
        wake_aliases=("Richie", "richie", "", "   ", "REGGIE"),
    )
    assert config.all_names == ("reachy", "richie", "reggie")

    empty = dataclasses.replace(GateConfig(), wake_names=(), wake_aliases=("", "  "))
    assert empty.all_names == ()
    assert name_pattern(empty.all_names) is None
    assert name_in("reachy are you there", empty.all_names) is False  # no crash, no match
    assert rest_gate_decision("reachy?", True, empty.all_names) == ("stir", "resting-no-name")
