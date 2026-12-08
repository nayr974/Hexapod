"""Brief 536 (decision 199): the console sets the level of the beeps.

Ryan, told the body has a per-family balance the console cannot reach:
"please add those to the console, I'd like to lower the beeps relative to the
volume of other sound". Three knobs -- `robot.beep_volume`,
`robot.chirp_volume`, `robot.thinking_volume`, 0 to 4, default 1.0 -- whose
write is validated (400 outside 0-4), stored, sent as ONE contract 4.16
`sfx_levels` frame and applied by `SfxBanks.set_scales`; re-pushed at converge
(2.1 step 6); and shown on the console as the levels the body REPORTS holding
(`status.sfx_levels`, 3.10), with "not applied" for a body that predates it.

Every test drives the real halves: the console route mounted for real, the
real `/robot` socket's converge push, the body's real `frames.apply` and a
real `AudioService` whose `SfxBanks` is the setter.
"""

from __future__ import annotations

import json
import pathlib
import threading
from types import SimpleNamespace
from typing import Any

import jsonschema
import pytest
from body.shell import audio as audiomod
from body.shell import link as linkmod
from brain.body import BrainIdentity, ConvergeState, Hub, build_app, v2
from brain.body.telemetry import SFX_LEVELS_SINCE, BodyTelemetry
from brain.console import EventBus, mount_console
from brain.console import knobs as knobmod
from brain.store import Store
from fastapi import FastAPI
from fastapi.testclient import TestClient

import body
from body import frames as body_frames

REPO = pathlib.Path(__file__).resolve().parents[2]
V2_SCHEMA = json.loads(
    (REPO / "docs" / "contracts" / "body-protocol-v2.schema.json").read_text("utf-8")
)
TOKEN = "console-token-for-the-536-tests"
KNOBS = ("robot.beep_volume", "robot.chirp_volume", "robot.thinking_volume")
DEADLINE_S = 5.0


class _Engine:
    async def submit(self, turn):  # pragma: no cover -- no turn is submitted here
        raise AssertionError("no turn is submitted in these tests")


class _Clock:
    def mono(self) -> float:
        return 1000.0

    def uptime_s(self) -> float:
        return 1000.0


@pytest.fixture
def store(tmp_path) -> Store:
    """A temporary store. NEVER the live one."""
    return Store.open(tmp_path / "hexapod.db")


def _console(store: Store, hub: Hub, tmp_path, telemetry: Any = None) -> TestClient:
    app = FastAPI()
    static = tmp_path / "console"
    static.mkdir(parents=True, exist_ok=True)
    (static / "index.html").write_text("<h1>not built here</h1>", encoding="utf-8")
    api = mount_console(
        app, store=store, hub=hub, bus=EventBus(), token=TOKEN, session_id="reachy",
        static_dir=static, brain=SimpleNamespace(body_telemetry=telemetry),
    )
    assert api is not None
    return TestClient(app)


def _auth() -> dict[str, str]:
    return {"Authorization": f"Bearer {TOKEN}"}


def _service(state: body_frames.BodyState) -> audiomod.AudioService:
    return audiomod.AudioService(
        audiomod.AudioConfig(voice_url="ws://127.0.0.1:1/v1/realtime"),
        _Clock(), state, send_frame=lambda frame: True, backend_factory=lambda: None,
        connect=lambda *a, **k: (_ for _ in ()).throw(OSError("no gateway in a test")),
    )


def _converge(store: Store, *, expect: str = "sfx_levels") -> list[dict]:
    """Every frame the REAL socket queues at connect, read under a deadline."""
    out: list[dict] = []
    done = threading.Event()
    app = build_app(engine=_Engine(), hub=Hub(),
                    converge=ConvergeState(store, clock=lambda: 1_000.0),
                    debug_frames=True, health=lambda: {"status": "ok"},
                    identity=BrainIdentity(store))
    with TestClient(app) as client, client.websocket_connect("/robot") as ws:

        def read() -> None:
            try:
                while True:
                    frame = ws.receive_json()
                    out.append(frame)
                    if frame["type"] == expect:
                        return
            except Exception:  # noqa: BLE001 -- the socket closing is fine
                return
            finally:
                done.set()

        threading.Thread(target=read, daemon=True).start()
        arrived = done.wait(DEADLINE_S)
    assert arrived and out and out[-1]["type"] == expect, (
        f"no {expect!r} frame in {DEADLINE_S}s; the push was {[f['type'] for f in out]}")
    return out


def _knob(client: TestClient, name: str) -> dict[str, Any]:
    rows = client.get("/api/knobs", headers=_auth()).json()["knobs"]
    return next(r for r in rows if r["key"] == name)


def _status_frame(version: str, levels: dict[str, float] | None) -> dict[str, Any]:
    """A status frame built by the BODY's own builder, through the brain's parser."""
    frame = body_frames.status(app_version=version, uptime_s=10.0, sfx_levels=levels)
    jsonschema.Draft202012Validator(V2_SCHEMA).validate(frame)
    return v2.parse(frame).data


# ==========================================================================
# 1. A knob change reaches the body's setter with the value
# ==========================================================================


def test_a_knob_change_reaches_the_bodys_setter_with_the_value(store, tmp_path) -> None:
    hub = Hub()
    robot = hub.register("reachy", "robot")
    console = _console(store, hub, tmp_path)
    answer = console.put("/api/knobs/robot.chirp_volume", headers=_auth(),
                         json={"value": 0.4})
    assert answer.status_code == 200, answer.text
    sent = [f for f in robot.queue if f.get("type") == "sfx_levels"]
    assert len(sent) == 1, "one frame, carrying all three"
    frame = sent[0]
    v2.validate_out(frame)
    assert (frame["beep"], frame["chirp"], frame["thinking"]) == (1.0, 0.4, 1.0)
    assert store.get("state", "sfx_levels")["json"] == {
        "beep": 1.0, "chirp": 0.4, "thinking": 1.0}
    assert store.get("knobs", "robot.chirp_volume")["value"] == pytest.approx(0.4)

    # The body: the real applier, then the real audio service and its setter.
    state = body_frames.BodyState()
    assert body_frames.apply(state, frame) is True
    service = _service(state)
    calls: list[dict] = []
    real = service.banks.set_scales

    def spy(**kw):
        calls.append(kw)
        return real(**kw)

    service.banks.set_scales = spy
    renders = service.banks.renders
    service.handle(frame)
    assert calls == [{"beep": 1.0, "chirp": 0.4, "thinking": 1.0}]
    assert service.banks.scales() == {"beep": 1.0, "chirp": 0.4, "thinking": 1.0}
    assert service.banks.renders == renders + 1, "the banks were re-rendered"


def test_the_three_knobs_are_declared_with_the_bodys_bounds_and_todays_default() -> None:
    for name in KNOBS:
        spec = knobmod.CATALOGUE_BY_NAME[name]
        assert (spec.type, spec.value, spec.min, spec.max) == ("float", 1.0, 0.0, 4.0)
        assert (spec.min, spec.max) == (v2.SFX_LEVEL_MIN, v2.SFX_LEVEL_MAX)
        assert spec.value == v2.DEFAULT_SFX_LEVEL
        assert "1.0 is today's level" in spec.description
        assert "robot.volume still scales everything" in spec.description
        assert name not in knobmod.APPLIERS
    assert (body_frames.SFX_LEVEL_FIELDS, body_frames.SFX_LEVEL_MIN,
            body_frames.SFX_LEVEL_MAX) == (v2.SFX_LEVEL_FIELDS, v2.SFX_LEVEL_MIN,
                                           v2.SFX_LEVEL_MAX)
    names = [s.name for s in knobmod.CATALOGUE]
    at = names.index("robot.volume")
    assert names[at + 1: at + 4] == list(KNOBS), "shown with robot.volume"


# ==========================================================================
# 2. 4.1 and -1 are refused 400
# ==========================================================================


@pytest.mark.parametrize("name", KNOBS)
@pytest.mark.parametrize("value", [4.1, -1, "loud", True])
def test_out_of_range_is_refused_400_and_nothing_is_sent(store, tmp_path, name, value) -> None:
    hub = Hub()
    robot = hub.register("reachy", "robot")
    console = _console(store, hub, tmp_path)
    answer = console.put(f"/api/knobs/{name}", headers=_auth(), json={"value": value})
    assert answer.status_code == 400, answer.text
    assert not [f for f in robot.queue if f.get("type") == "sfx_levels"]
    assert store.get("state", "sfx_levels") is None
    assert store.get("knobs", name)["value"] == 1.0
    with pytest.raises(ValueError):
        v2.build_sfx_levels(1.0, value if not isinstance(value, str) else 9, 1.0)


# ==========================================================================
# 3. Converge re-pushes the three after a reconnect
# ==========================================================================


def test_converge_re_pushes_the_three_after_a_reconnect(store, tmp_path) -> None:
    console = _console(store, Hub(), tmp_path)
    for name, value in zip(KNOBS, (0.5, 0.25, 2.0), strict=True):
        assert console.put(f"/api/knobs/{name}", headers=_auth(),
                           json={"value": value}).status_code == 200

    # A NEW connection: the body rebooted, or the brain restarted.
    push = _converge(store)
    assert [f["type"] for f in push] == ["hello", "mute", "beeps", "volume", "sfx_levels"]
    # brief 894 added `antennas` (4.17) after it as step 7
    assert v2.CONVERGE_ORDER[-3:-1] == ("volume", "sfx_levels")
    levels = push[-1]
    assert (levels["beep"], levels["chirp"], levels["thinking"]) == (0.5, 0.25, 2.0)

    state = body_frames.BodyState()
    for frame in push[1:]:
        assert body_frames.apply(state, frame) is True
    service = _service(state)
    for frame in push[1:]:
        service.handle(frame)
    assert service.banks.scales() == {"beep": 0.5, "chirp": 0.25, "thinking": 2.0}


def test_an_empty_store_converges_to_todays_level(store) -> None:
    frame = ConvergeState(store).sfx_levels_frame()
    assert (frame["beep"], frame["chirp"], frame["thinking"]) == (1.0, 1.0, 1.0)
    store.set("state", "sfx_levels", {"json": {"beep": 9, "chirp": 0.2}}, writer="test")
    frame = ConvergeState(store).sfx_levels_frame()
    assert (frame["beep"], frame["chirp"], frame["thinking"]) == (1.0, 0.2, 1.0)


# ==========================================================================
# 4. The console reads back the body's own values
# ==========================================================================


def test_the_console_reads_back_the_bodys_own_values(store, tmp_path) -> None:
    telemetry = BodyTelemetry(None, clock=lambda: 1_000.0)
    console = _console(store, Hub(), tmp_path, telemetry)
    assert console.put("/api/knobs/robot.thinking_volume", headers=_auth(),
                       json={"value": 0.5}).status_code == 200

    # The body reports what its banks HOLD -- here not yet what was sent.
    telemetry.note_status(_status_frame(body.__version__,
                                        {"beep": 1.0, "chirp": 1.0, "thinking": 0.75}))
    row = _knob(console, "robot.thinking_volume")
    assert row["value"] == 0.75 and row["source"] == "body"
    assert row["stored_value"] == 0.5 and row["applied"] is False

    # ... and once it holds the sent value, the knob says applied.
    telemetry.note_status(_status_frame(body.__version__,
                                        {"beep": 1.0, "chirp": 1.0, "thinking": 0.5}))
    row = _knob(console, "robot.thinking_volume")
    assert (row["value"], row["source"], row["applied"]) == (0.5, "body", True)
    one = console.get("/api/state/knobs/robot.thinking_volume", headers=_auth()).json()
    assert one["row"]["value"] == 0.5 and one["row"]["source"] == "body"


def test_the_body_puts_what_its_banks_hold_on_its_status_frame() -> None:
    state = body_frames.BodyState()
    service = _service(state)
    service.banks.set_scales(chirp=0.3)
    sent: list[dict] = []
    health = {"app_version": body.__version__, "uptime_s": 1.0, "brain_reachable": True,
              "camera": "unknown", "audio": "unknown", "motion": "unknown",
              "reconnects": 0, "sfx_levels": service.banks.scales()}
    reporter = linkmod.StatusReporter(SimpleNamespace(status_period_s=5.0, tick_s=0.1),
                                      lambda: health, lambda f: sent.append(f) or True)
    frame = reporter.emit()
    assert frame["sfx_levels"] == {"beep": 1.0, "chirp": 0.3, "thinking": 1.0}
    assert v2.parse(frame).data["sfx_levels"] == frame["sfx_levels"]
    before = reporter._key(health)
    health["sfx_levels"] = {"beep": 1.0, "chirp": 0.6, "thinking": 1.0}
    assert reporter._key(health) != before, "a new balance is a status change"


# ==========================================================================
# 5. A body that predates the frame is tolerated and the knob says so
# ==========================================================================


def test_an_old_body_is_tolerated_and_the_knob_says_not_applied(store, tmp_path) -> None:
    # The body this tree ships carries the frame (591 bumped past it).
    assert tuple(map(int, body.__version__.split("."))) >= tuple(
        map(int, SFX_LEVELS_SINCE.split(".")))
    telemetry = BodyTelemetry(None, clock=lambda: 1_000.0)
    hub = Hub()
    robot = hub.register("reachy", "robot")
    console = _console(store, hub, tmp_path, telemetry)
    # 0.8.19 sends a status with no `sfx_levels`, because it has none.
    telemetry.note_status(_status_frame("0.8.19", None))

    answer = console.put("/api/knobs/robot.beep_volume", headers=_auth(), json={"value": 0.5})
    assert answer.status_code == 200, "stored and sent even so: a later body converges"
    assert answer.json()["applied"] is False
    assert answer.json()["note"].startswith("not applied: the body predates")
    assert [f["type"] for f in robot.queue] == ["sfx_levels"]

    row = _knob(console, "robot.beep_volume")
    assert row["applied"] is False and row["source"] == "stored" and row["value"] == 0.5
    assert row["note"].startswith("not applied: the body predates the sfx_levels frame")
    assert "0.8.19" in row["note"]

    # The old body's side: an unknown frame type is ignored with no effect
    # (invariant 12) -- the shape an 0.8.19 `frames.apply` gives it.
    old = body_frames.BodyState()
    assert body_frames.apply(old, {**robot.queue[-1], "type": "sfx_levels_from_later"}) is False
    assert old.sfx_levels is None

    # No status at all: still "not applied", worded for that.
    fresh = _console(store, Hub(), tmp_path / "b", BodyTelemetry(None))
    assert _knob(fresh, "robot.chirp_volume")["note"] == (
        "not applied: no body has reported its levels to this brain yet")


def test_a_malformed_field_leaves_that_family_where_it_was() -> None:
    state = body_frames.BodyState()
    frame = {"type": "sfx_levels", "beep": 0.5, "chirp": 9.0, "thinking": "x"}
    assert body_frames.apply(state, frame) is True
    service = _service(state)
    service.handle(frame)
    assert service.banks.scales() == {"beep": 0.5, "chirp": 1.0, "thinking": 1.0}
    assert v2.parse({"type": "status", "sfx_levels": {"beep": 1.0}}).data["sfx_levels"] is None
