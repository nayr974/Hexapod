"""BRIEF 971 ADDENDUM: the names it answers to are a console knob.

Ryan: "You said I could change the robots name in the console, I don't see
that setting". `robot.wake_names` is a list of names, validated at the API
boundary (1 to 8, letters only, 2 to 24 characters; anything else a 400), the
robot's own name always in it; a write replaces the running gate's
`wake_names` (live, no restart), and a console-written row is installed on
the running stack at the console's mount. Dropping the former name drops its
seeded mishearings with it.

The real console route mounted on a temporary store, never the live one.
Every clock derives from a row the rig seeds; no date literal, no sleep.
"""

from __future__ import annotations

import dataclasses
from types import SimpleNamespace

import pytest
from brain.body import Hub
from brain.console import EventBus, mount_console
from brain.console import knobs as knobmod
from brain.store import Store
from brain.turn import Admission
from brain.turn.gates import GateConfig
from fastapi import FastAPI
from fastapi.testclient import TestClient

TOKEN = "console-token-for-the-971b-tests"
KNOB = "robot.wake_names"


def _console(store: Store, tmp_path, brain) -> TestClient:
    app = FastAPI()
    static = tmp_path / "console"
    static.mkdir(parents=True, exist_ok=True)
    (static / "index.html").write_text("<h1>not built here</h1>", encoding="utf-8")
    api = mount_console(
        app, store=store, hub=Hub(), bus=EventBus(), token=TOKEN, session_id="reachy",
        static_dir=static, brain=brain,
    )
    assert api is not None
    return TestClient(app)


def _auth() -> dict[str, str]:
    return {"Authorization": f"Bearer {TOKEN}"}


def _brain(config: GateConfig | None = None):
    return SimpleNamespace(body_telemetry=None,
                           gates=SimpleNamespace(config=config or GateConfig()))


@pytest.fixture
def store(tmp_path) -> Store:
    with Store.open(tmp_path / "hexapod.db") as handle:
        yield handle


def test_a_set_list_reaches_the_gates_wake_names_live(store, tmp_path) -> None:
    """SEEN TO FAIL on the pre-addendum tree: no such knob (404)."""
    brain = _brain()
    console = _console(store, tmp_path, brain)
    answer = console.put(f"/api/knobs/{KNOB}", headers=_auth(),
                         json={"value": ["Runa", "Owlbert"]})
    assert answer.status_code == 200, answer.text
    assert brain.gates.config.wake_names == ("Runa", "Owlbert")
    #: The former name dropped: its mishearings go with it.
    assert brain.gates.config.wake_aliases == ()
    assert set(brain.gates.config.all_names) == {"runa", "owlbert"}
    listed = {k["key"]: k for k in console.get("/api/knobs", headers=_auth()).json()["knobs"]}
    assert listed[KNOB]["value"] == "Runa,Owlbert"
    assert listed[KNOB]["source"] == "console" and listed[KNOB]["live"] is True


def test_the_table_is_the_source_until_the_console_writes(store, tmp_path) -> None:
    console = _console(store, tmp_path, _brain())
    listed = {k["key"]: k for k in console.get("/api/knobs", headers=_auth()).json()["knobs"]}
    assert listed[KNOB]["source"] == "table"
    assert listed[KNOB]["value"] == "Runa,Reachy,Reggie"


@pytest.mark.parametrize("value", [
    [], ["Reachy"], ["Runa", "R2D2"], ["Runa", "x"], ["Runa", "a" * 25],
    ["Runa", *(f"Name{c}" for c in "abcdefgh")], ["Runa", "two words"], "Runa,", 7,
    {"names": ["Runa"]},
])
def test_a_bad_value_is_a_400_and_nothing_changes(store, tmp_path, value) -> None:
    """SEEN TO FAIL on the pre-addendum tree: 404 (no knob)."""
    brain = _brain()
    before = brain.gates.config
    console = _console(store, tmp_path, brain)
    answer = console.put(f"/api/knobs/{KNOB}", headers=_auth(), json={"value": value})
    assert answer.status_code == 400, answer.text
    assert brain.gates.config is before
    assert store.get("knobs", KNOB)["writer"] != knobmod.WRITER


def test_a_console_written_list_is_installed_at_the_mount(store, tmp_path) -> None:
    """A restart keeps his list: the row the console wrote is put on the new
    stack when the console mounts."""
    _console(store, tmp_path, _brain()).put(f"/api/knobs/{KNOB}", headers=_auth(),
                                             json={"value": "Runa, Reachy"})
    fresh = _brain()
    _console(store, tmp_path, fresh)
    assert fresh.gates.config.wake_names == ("Runa", "Reachy")


@pytest.mark.asyncio
@pytest.mark.parametrize("text,admitted", [
    ("Runa, what time is it?", True),
    ("Reachy, what time is it?", False),
    ("Richie, come here.", False),
])
async def test_a_removed_name_no_longer_passes_the_gate(store, text, admitted) -> None:
    """SEEN TO FAIL on the pre-addendum tree: no `apply_wake_names`. With
    nobody in view only a call by name admits a line (671); after the console
    drops Reachy, a call by it (or by its mishearing) is overheard."""
    from tests.rules.test_520_his_answer_to_the_robots_question_is_his_turn import (
        gate_rows,
    )
    from tests.rules.test_671_with_nobody_in_view_only_a_call_wakes_it import alone

    rig = alone(store)
    rig.stack.config = dataclasses.replace(rig.stack.config,
                                           wake_names=GateConfig().wake_names)
    apply = getattr(knobmod, "apply_wake_names", None)
    assert apply is not None, "no console knob for the names"
    apply(SimpleNamespace(gates=rig.stack), knobmod.wake_names_value(["Runa"]))
    got = await rig.say(text)
    assert (got is not Admission.DROPPED) is admitted
    assert gate_rows(store)[-1]["admit"] is admitted
