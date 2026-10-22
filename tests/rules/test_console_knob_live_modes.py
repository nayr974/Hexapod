"""TASK 244: the console's knobs table tells Ryan the RUNNING gate modes.

Serves `docs/architecture/personality.md` section 11 (the console shows the
mind as it is).

THE FAULT THIS FILE PINS, measured by gx10-1 on 2026-10-22 (results 228's
census part): the `knobs` table read `gate.rest|shadow` while the live robot
ran `BRAIN_GATE_REST=enforce` -- three surfaces agreeing on enforce, including
the `modes` object on 507 of 507 gate rows that week -- and `gate.floor_theta0`
read 0.5 against a `FLOOR_THETA0` of 0.35. `GateConfig.from_env` reads the
ENVIRONMENT at the brain's build and never this table, so the row's value and
the running value had two sources with nothing holding them equal.

**AND THE ROWS ARE NOT A DEAD MIRROR, WHICH IS WHAT MAKES A WRONG DISPLAY
WORSE RATHER THAN HARMLESS.** `knobs.APPLIERS` replaces the frozen
`GateConfig` on the live `GateStack` (`_gate_field`), so a console write
changes the gate mode for the next turn. The figure Ryan reads is the figure a
reader would type back, and it was wrong.

The arms are mostly direct calls on `knobs`, with one through the mounted route
because "the console's rendered value" is a claim about the route's answer and
not about a helper (the badge lesson from 228 step 1, one task over).
"""

from __future__ import annotations

import dataclasses
from typing import Any

import pytest
from brain.console import knobs as knobmod
from brain.console import mount_console
from brain.store import Store
from brain.turn.gates import MODE_ENFORCE, MODE_OFF, MODE_SHADOW, GateConfig

TOKEN = "t"


class StubGates:
    def __init__(self, config: GateConfig) -> None:
        self.config = config


class StubBrain:
    """Only what the knob appliers and the overlay read off a brain."""

    def __init__(self, store: Store, config: GateConfig | None = None) -> None:
        self.store = store
        self.gates = None if config is None else StubGates(config)
        self.engine = None
        self.store_server = None
        self.tts = None
        self.scheduler = None
        self.hub = None

    def health(self) -> dict[str, Any]:
        return {"status": "ok"}


@pytest.fixture
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as opened:
        yield opened


# --------------------------------------------------------------------------
# the discriminating row: the mirror and the truth disagree
# --------------------------------------------------------------------------


def test_THE_RENDERED_VALUE_FOLLOWS_THE_RUNNING_CONFIG_WHEN_THE_ROW_DISAGREES(store):
    """**THE FIXTURE IS CHOSEN WHERE THE OLD READER AND THE NEW ONE DISAGREE.**

    The live config says `enforce` and the row says `shadow` -- which is the
    live robot exactly. A fixture where both say the same thing would pass on
    the mirror and on the overlay alike, and the tidiest input usually does
    (CLAUDE.md, 2026-09-26).
    """
    knobmod.seed(store)
    store.set("knobs", "gate.rest", {"value": MODE_SHADOW}, writer="test")
    brain = StubBrain(store, dataclasses.replace(GateConfig(), rest_mode=MODE_ENFORCE))

    row = store.get("knobs", "gate.rest")
    rendered = knobmod.public(row, live=knobmod.live_values(brain))

    assert rendered["value"] == MODE_ENFORCE, "the console reads the robot"
    assert rendered["source"] == "live"
    #: KEPT, NOT DROPPED: a reader who sees both can tell the mirror was
    #: wrong, where a silently corrected row looks like a table that was
    #: always right and teaches nobody.
    assert rendered["stored_value"] == MODE_SHADOW


def test_WITHOUT_THE_OVERLAY_THE_SAME_ROW_RENDERS_THE_WRONG_MODE(store):
    """The control for the arm above, and the pre-244 reading: the same row,
    the same brain, rendered with no overlay, is the figure that misreported
    his robot for the week to 2026-10-22."""
    knobmod.seed(store)
    store.set("knobs", "gate.rest", {"value": MODE_SHADOW}, writer="test")

    rendered = knobmod.public(store.get("knobs", "gate.rest"))

    assert rendered["value"] == MODE_SHADOW
    assert rendered["source"] == "stored"
    assert "stored_value" not in rendered


def test_NO_GATE_STACK_IS_A_DIFFERENT_SILENCE_FROM_A_DISAGREEMENT(store):
    """A brain that has not built its gates yet must not publish the mirror as
    live. `source` says `stored` and the envelope's `live_source` is None --
    two readings that would otherwise be one blank."""
    knobmod.seed(store)
    brain = StubBrain(store, config=None)

    assert knobmod.live_config(brain) is None
    assert knobmod.live_values(brain) == {}
    rendered = knobmod.public(store.get("knobs", "gate.rest"),
                              live=knobmod.live_values(brain))
    assert rendered["source"] == "stored"


# --------------------------------------------------------------------------
# the fourth gate, which the catalogue could not show
# --------------------------------------------------------------------------


def test_THE_ADDRESSING_GATE_IS_IN_THE_CATALOGUE_AND_IS_LIVE(store):
    """228 shipped the addressing gate in ENFORCE and the catalogue listed
    three gates, so Ryan's console could neither SHOW nor SET the only gate
    that decides whether the robot answers him."""
    knobmod.seed(store)
    row = store.get("knobs", "gate.addressing")

    assert row is not None, "the fourth gate has a row"
    assert knobmod.public(row)["live"] is True, "and an applier, so it is not restart-only"
    assert knobmod.row_bounds(row)["choices"] == list(knobmod.GATE_MODES)
    assert row["value"] == GateConfig().addressing_mode == MODE_ENFORCE


def test_EVERY_GATE_MODE_ON_THE_CONFIG_HAS_A_KNOB_AND_EVERY_KNOB_A_FIELD():
    """**THE DECLARED-SET REPAIR, so a FIFTH gate cannot arrive in silence.**

    Asserted in both directions against `GateConfig`'s own fields rather than
    against a count: a count rots on the next commit and teaches a reader to
    check a number instead of listing the keys (241's lesson on this very
    file's sibling). `floor_theta0` is in the map and is not a mode, so the
    mode half is filtered by name.
    """
    fields = {f.name for f in dataclasses.fields(GateConfig)}
    for key, field in knobmod.LIVE_FROM_CONFIG.items():
        assert field in fields, f"{key} names no GateConfig field {field!r}"
        assert key in knobmod.CATALOGUE_BY_NAME, f"{key} has no catalogue row"
        assert key in knobmod.APPLIERS, f"{key} has no applier, so it is not live"

    modes = {f for f in fields if f.endswith("_mode")}
    mapped = {f for f in knobmod.LIVE_FROM_CONFIG.values() if f.endswith("_mode")}
    assert modes == mapped, (
        "a gate mode with no knob is a gate Ryan's console cannot see: "
        f"missing {sorted(modes - mapped)}"
    )


def test_THE_FLOOR_BAR_IS_THE_GATES_OWN_CONSTANT_AND_NOT_A_SECOND_NUMBER():
    """The catalogue said 0.5 and the gate's constant is 0.35. One number, read
    from the gate, so the two cannot drift again."""
    from brain.turn import gates as gates_mod

    spec = knobmod.CATALOGUE_BY_NAME["gate.floor_theta0"]
    assert spec.value == gates_mod.FLOOR_THETA0 == 0.35


# --------------------------------------------------------------------------
# the seeder, and the applier that must not make the display stale again
# --------------------------------------------------------------------------


def test_A_FRESH_STORE_SEEDS_THE_GATE_ROWS_FROM_THE_RUNNING_CONFIG(store):
    """So a new store does not start by misreporting the robot. The catalogue
    default is what a knob with no live source gets, and nothing else."""
    config = dataclasses.replace(
        GateConfig(), rest_mode=MODE_ENFORCE, floor_mode=MODE_OFF, floor_theta0=0.42
    )
    added = knobmod.seed(store, live=StubBrain(store, config))

    assert "gate.rest" in added
    assert store.get("knobs", "gate.rest")["value"] == MODE_ENFORCE
    assert store.get("knobs", "gate.floor")["value"] == MODE_OFF
    assert store.get("knobs", "gate.floor_theta0")["value"] == pytest.approx(0.42)
    #: A knob that is not a view of the config keeps the catalogue's default.
    assert store.get("knobs", "turn.max_tokens")["value"] == (
        knobmod.CATALOGUE_BY_NAME["turn.max_tokens"].value
    )


def test_SEEDING_NEVER_TOUCHES_AN_EXISTING_ROW_EVEN_WITH_A_LIVE_CONFIG(store):
    """`seed`'s own contract, unchanged by 244: the catalogue is a declaration
    of what exists, not an assertion of what it should be set to -- so a bound
    Ryan edited stays edited, and the LIVE value reaches him through the
    overlay rather than by a write-back that would fight his edit."""
    knobmod.seed(store)
    store.set("knobs", "gate.rest", {"value": MODE_SHADOW, "description": "mine"},
              writer="test")

    again = knobmod.seed(
        store, live=StubBrain(store, dataclasses.replace(GateConfig(), rest_mode=MODE_ENFORCE))
    )

    assert "gate.rest" not in again
    row = store.get("knobs", "gate.rest")
    assert row["value"] == MODE_SHADOW and row["description"] == "mine"
    #: And the console still shows him the truth, because the overlay reads
    #: the object rather than the row.
    assert knobmod.public(row, live=knobmod.live_values(
        StubBrain(store, dataclasses.replace(GateConfig(), rest_mode=MODE_ENFORCE))
    ))["value"] == MODE_ENFORCE


def test_AN_APPLIER_WRITE_CANNOT_MAKE_THE_DISPLAY_STALE_AGAIN(store):
    """**WHY THE OVERLAY AND NOT A WRITE-BACK AT BOOT.** An applier changes the
    live config WITHOUT touching the row, so a display sourced from the row
    goes stale on the first write even if boot had made it true. Driven
    through the real applier."""
    knobmod.seed(store, live=StubBrain(store, GateConfig()))
    brain = StubBrain(store, GateConfig())

    knobmod.APPLIERS["gate.addressing"](brain, MODE_SHADOW)

    assert brain.gates.config.addressing_mode == MODE_SHADOW
    rendered = knobmod.public(store.get("knobs", "gate.addressing"),
                              live=knobmod.live_values(brain))
    assert rendered["value"] == MODE_SHADOW, "the display follows the live object"
    assert rendered["stored_value"] == MODE_ENFORCE, "the row still says what it said"


# --------------------------------------------------------------------------
# the route's own answer
# --------------------------------------------------------------------------


def test_THE_ROUTE_RENDERS_THE_RUNNING_MODES_AND_NAMES_ITS_SOURCE(store):
    """The claim is about the ROUTE's answer, not a helper's: the same lesson
    as 228's console badge one task over, where a whitelist would have made an
    arm on the store pass while the page published null."""
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    config = dataclasses.replace(GateConfig(), rest_mode=MODE_ENFORCE)
    app = FastAPI()
    mount_console(app, store=store, token=TOKEN, brain=StubBrain(store, config))
    #: The row is set to the WRONG value after the mount's seed, so the route
    #: has something to disagree with.
    store.set("knobs", "gate.rest", {"value": MODE_SHADOW}, writer="test")

    with TestClient(app) as client:
        body = client.get("/api/knobs", headers={"Authorization": f"Bearer {TOKEN}"}).json()

    rows = {row["key"]: row for row in body["knobs"]}
    assert body["live_source"] == "gates.config"
    assert rows["gate.rest"]["value"] == MODE_ENFORCE
    assert rows["gate.rest"]["stored_value"] == MODE_SHADOW
    assert rows["gate.rest"]["source"] == "live"
    assert rows["gate.addressing"]["value"] == MODE_ENFORCE
    #: A knob that is not a view of the config says so, in the same answer.
    assert rows["turn.max_tokens"]["source"] == "stored"


def test_THE_ROUTE_SAYS_SO_WHEN_THERE_IS_NO_GATE_STACK_TO_READ(store):
    """`live_source: null` beside every row reading `stored` -- so "this brain
    has no gate stack" is told from "none of these knobs mirrors the config"."""
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    app = FastAPI()
    mount_console(app, store=store, token=TOKEN, brain=StubBrain(store, config=None))

    with TestClient(app) as client:
        body = client.get("/api/knobs", headers={"Authorization": f"Bearer {TOKEN}"}).json()

    assert body["live_source"] is None
    assert {row["source"] for row in body["knobs"]} == {"stored"}
