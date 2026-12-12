"""Brief 965: a BOOLEAN KNOB set through the console API keeps its type.

Live: `PUT /api/knobs/body.antennas_present {"value": true}` answered 400
"body.antennas_present is true or false", because `knobs.coerce` turned the
bool into `1`/`0` and the typed writer (`_antennas_write`) refuses anything
not a bool. The fix is at the cause: `coerce` hands back a bool for a bool
knob, so every typed writer after `validate` sees one. The store still
persists `1`/`0` (its `_coerce_knob`), so the rows existing readers know are
unchanged.

The real console route mounted on a temporary store, never the live one.
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest
from brain.body import Hub, v2
from brain.console import EventBus, mount_console
from brain.console import knobs as knobmod
from brain.store import Store
from fastapi import FastAPI
from fastapi.testclient import TestClient

TOKEN = "console-token-for-the-965-tests"
BOOL_KNOBS = tuple(s.name for s in knobmod.CATALOGUE if s.type == "bool")


@pytest.fixture
def store(tmp_path) -> Store:
    """A temporary store. NEVER the live one."""
    return Store.open(tmp_path / "hexapod.db")


def _console(store: Store, hub: Hub, tmp_path) -> TestClient:
    app = FastAPI()
    static = tmp_path / "console"
    static.mkdir(parents=True, exist_ok=True)
    (static / "index.html").write_text("<h1>not built here</h1>", encoding="utf-8")
    api = mount_console(
        app, store=store, hub=hub, bus=EventBus(), token=TOKEN, session_id="reachy",
        static_dir=static, brain=SimpleNamespace(body_telemetry=None),
    )
    assert api is not None
    return TestClient(app)


def _auth() -> dict[str, str]:
    return {"Authorization": f"Bearer {TOKEN}"}


@pytest.mark.parametrize("present", [True, False])
def test_the_antennas_knob_takes_a_bool_and_sends_the_frame(store, tmp_path, present) -> None:
    hub = Hub()
    robot = hub.register("reachy", "robot")
    console = _console(store, hub, tmp_path)
    answer = console.put(f"/api/knobs/{knobmod.ANTENNAS_KNOB}", headers=_auth(),
                         json={"value": present})
    assert answer.status_code == 200, answer.text
    body = answer.json()
    assert body["value"] is present
    sent = [f for f in robot.queue if f.get("type") == "antennas"]
    assert len(sent) == 1, "one antennas frame"
    v2.validate_out(sent[0])
    assert sent[0]["present"] is present
    assert store.get("state", knobmod.ANTENNAS_STATE_KEY)["json"] is present
    assert store.get("knobs", knobmod.ANTENNAS_KNOB)["value"] == int(present)


@pytest.mark.parametrize("value", ["maybe", 2])
def test_a_non_bool_is_still_refused_400_and_nothing_is_sent(store, tmp_path, value) -> None:
    hub = Hub()
    robot = hub.register("reachy", "robot")
    console = _console(store, hub, tmp_path)
    answer = console.put(f"/api/knobs/{knobmod.ANTENNAS_KNOB}", headers=_auth(),
                         json={"value": value})
    assert answer.status_code == 400, answer.text
    assert not [f for f in robot.queue if f.get("type") == "antennas"]
    assert store.get("state", knobmod.ANTENNAS_STATE_KEY) is None


def test_the_census_has_bool_knobs() -> None:
    assert knobmod.ANTENNAS_KNOB in BOOL_KNOBS
    assert len(BOOL_KNOBS) >= 3


@pytest.mark.parametrize("name", BOOL_KNOBS)
def test_every_bool_knob_round_trips_true_and_false_as_a_bool(store, tmp_path, name) -> None:
    console = _console(store, Hub(), tmp_path)
    for value in (True, False, True):
        answer = console.put(f"/api/knobs/{name}", headers=_auth(), json={"value": value})
        assert answer.status_code == 200, answer.text
        assert answer.json()["value"] is value, f"{name} answered {answer.json()['value']!r}"
        #: What the store persists stays the 0/1 its existing readers know.
        assert store.get("knobs", name)["value"] == int(value)


@pytest.mark.parametrize("name", BOOL_KNOBS)
def test_validate_hands_back_a_bool_for_every_bool_knob(store, name) -> None:
    row = store.get("knobs", name) or {"type": "bool"}
    row = {**row, "type": "bool"}
    for raw, want in ((True, True), (False, False), (1, True), (0, False),
                      ("on", True), ("off", False)):
        got = knobmod.validate(name, row, raw)
        assert got is want, f"{name}: {raw!r} -> {got!r}"
