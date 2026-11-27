"""BRIEF 655 (amended on decision 257): the body reports what only the Pi
shows, and it feels its motors.

Before 655 the v2 `status` frame carried none of what the Pi's own `/status`
showed: no motor's hardware error flags (the daemon logs `Motor
'right_antenna' hardware errors: ['Overheating Error']` once a second and
nothing read it), no frozen-head watch, no send limiter, no body-follow
counters, no touch switch, no last emotion, no eyes, and no record at all of
which tone clip was played. So soma could not feel a motor.

(1) THE BODY, SDK FAKED: the flags are read off the daemon's own log stream
(the one place its API gives them; no packet on the motor bus), and every
reading appears in a frame built from a seeded body; `pick` records the clip.
(2) THE BRAIN: one `state.body_status` row of current values, a ledger row
only for an EVENT (a fault appearing or clearing, a frozen-head episode
starting, a tone played), never one per frame; an older body writes nothing.
(3) SOMA: heat, motor-fault and head-follow on 656's `motion` pattern: the
right antenna's standing fault is felt ONCE at the first tick, naming the
joint, silent while it stands, once when it clears; through 653's admission.
"""

from __future__ import annotations

import datetime as _dt
from zoneinfo import ZoneInfo

import pytest
from body.motion import motors as motorsmod
from body.shell import config as configmod
from body.shell import sfx as sfxmod
from body.shell.app import BodyShell
from brain.body import v2
from brain.body.telemetry import BodyTelemetry
from brain.row_keys import (
    BODY_HEAD_FOLLOW_EVENT,
    BODY_MOTOR_FAULT_EVENT,
    BODY_STATUS_STATE_KEY,
    BODY_TONE_EVENT,
)
from brain.store import Store
from mind.common import epoch, read_state, write_state

from body import frames as protocol
from mind import soma, vitals

TZ = ZoneInfo("America/Vancouver")
#: `reachy_mini/daemon/backend/robot/backend.py:333`, as the journal streams it.
ANTENNA_LINE = ("2026-11-26T21:03:56-0700 reachy-mini reachy-mini-daemon[812]: "
                "ERROR:reachy_mini.daemon.backend.robot.backend:"
                "Motor 'right_antenna' hardware errors: ['Overheating Error']")


# ============================================================== the body


class Sink:
    """A `ReachyMini` stand-in: the motion seam and the measured head."""

    def set_target(self, *, head, antennas, body_yaw) -> None:
        pass


class FakeStream:
    """The daemon's `/logs/ws/daemon`: some lines, then the socket ends."""

    def __init__(self, lines, watch_box) -> None:
        self.lines = list(lines)
        self.watch_box = watch_box
        self.closed = False

    def recv(self) -> str:
        if self.lines:
            return self.lines.pop(0)
        self.watch_box[0].stop()
        raise OSError("eof")

    def close(self, code: int = 1000) -> None:
        self.closed = True


def test_the_daemons_line_is_parsed_into_a_motor_and_its_flags():
    when, motor, flags = motorsmod.parse_line(ANTENNA_LINE)
    assert (motor, flags) == ("right_antenna", ["Overheating Error"])
    assert when == _dt.datetime.fromisoformat("2026-11-26T21:03:56-07:00").timestamp()
    two = "Motor 'body_rotation' hardware errors: ['Input Voltage Error', 'Overload Error']"
    assert motorsmod.parse_line(two)[1:] == (
        "body_rotation", ["Input Voltage Error", "Overload Error"])
    assert motorsmod.parse_line("Motor 'x' hardware errors: [os.system('id')]") is None
    assert motorsmod.parse_line("INFO: control loop at 50 Hz") is None


def test_the_watch_reads_the_daemons_log_stream_and_never_the_motor_bus():
    """SDK faked: the only thing the watch ever opens is the log stream URL."""
    asked: list[str] = []
    box: list = [None]
    table = motorsmod.MotorErrors(clock=lambda: 1000.0)
    lines = ["", "Motor 'right_antenna' hardware errors: ['Overheating Error']",
             "unrelated line"]

    def connect(url, timeout=None):
        asked.append(url)
        return FakeStream(lines, box)

    watch = motorsmod.MotorErrorWatch(
        motorsmod.daemon_log_url(configmod.DEFAULT_DAEMON_BASE), table=table,
        connect=connect)
    box[0] = watch
    watch.run()
    assert asked == ["ws://127.0.0.1:8000/logs/ws/daemon"]
    assert table.errors(now=1001.0) == {"right_antenna": ["Overheating Error"]}
    assert table.errors(now=1000.0 + motorsmod.STALE_S + 1) == {}, "unseen 5 s is cleared"
    detail = table.detail(now=1001.0)
    assert detail["connected"] is False and detail["connects"] == 1
    assert detail["reports"] == 1 and detail["lines"] == 2
    assert "temperature" not in str(detail), "the daemon exposes no temperature"


def _shell(tmp_path, **env) -> BodyShell:
    cfg = configmod.load({"BODY_MOTION": "1", **env}, env_file=str(tmp_path / "absent.env"))
    cfg.brain_url = ""
    cfg.tick_s = 0.01
    return BodyShell(cfg, robot_sink=Sink(), install_logging=False)


class Eyes:
    def snapshot(self):
        return {"state": "ok", "awake": True, "resting": "idle", "last_rgb": [0, 80, 255],
                "last_emotion": "happy", "writes": 7, "write_errors": 0,
                "last_write_error": None, "port": "/dev/ttyACM0", "device": "eyes"}


class Audio:
    def __init__(self) -> None:
        self.banks = sfxmod.SfxBanks()

    def state_name(self) -> str:
        return "ok"


def test_every_reading_rides_the_status_frame_of_a_seeded_body(tmp_path):
    shell = _shell(tmp_path)
    assert shell.motor_errors is not None, "built with the motion system"
    shell.motor_errors.table.connected = True
    shell.motor_errors.table.note_line(
        "Motor 'right_antenna' hardware errors: ['Overheating Error']")
    shell.eyes = Eyes()
    shell.audio = Audio()
    shell.audio.banks.pick("ack", 5)
    shell.motion._follow.episodes = 2
    shell.motion_frames.emotion.last_tag = "happy"

    frame = shell.status.emit()
    motors = frame["motor_detail"]
    assert motors["connected"] is True
    assert motors["errors"] == {"right_antenna": ["Overheating Error"]}
    motion = frame["motion_detail"]
    assert motion["head_follow"]["episodes"] == 2
    assert "relative_yaw" in motion["send_limiter"]
    assert set(motion["body_follow"]) == {"bound", "turns", "fires", "resets", "turning",
                                          "stable_for_s", "reads_failed"}
    assert "target_deg" not in motion["body_follow"], "counters, never a bearing"
    assert frame["touch_detail"] == {"enabled": False}
    assert frame["emotion_detail"]["last_tag"] == "happy"
    assert frame["eyes_detail"]["last_rgb"] == [0, 80, 255]
    assert "port" not in frame["eyes_detail"]
    n = len(shell.audio.banks.banks["ack"])
    assert frame["tone_detail"] == {"plays": 1, "last": {"bank": "ack", "variant": 5 % n,
                                                         "of": n}}


def test_a_body_with_nothing_to_read_sends_none_of_them(tmp_path):
    cfg = configmod.Config(brain_url="", motion_enabled=False, eyes_enabled=False,
                          audio_enabled=False, tick_s=0.01)
    frame = BodyShell(cfg, install_logging=False).status.emit()
    for name in ("motor_detail", "emotion_detail", "eyes_detail", "tone_detail",
                 "motion_detail"):
        assert name not in frame
    assert frame["touch_detail"] == {"enabled": False}, "the switch is a fact anyway"


def test_the_switch_and_counters_of_head_touch(tmp_path):
    shell = _shell(tmp_path, BODY_TOUCH="1")
    touch = shell.health()["touch_detail"]
    assert touch["enabled"] is True and touch["samples"] == 0 and "frames_sent" in touch


def test_pick_records_the_variant_it_resolved_even_a_random_one():
    banks = sfxmod.SfxBanks()
    assert banks.played() == {"plays": 0, "last": None}
    banks.pick("thinking")
    last = banks.played()["last"]
    assert last["bank"] == "thinking" and 0 <= last["variant"] < last["of"]
    assert banks.pick("no-such-bank") == b"" and banks.played()["plays"] == 1


def test_the_builder_refuses_a_field_it_does_not_have():
    with pytest.raises(TypeError):
        protocol.status(app_version="0.8.30", uptime_s=1.0, motor_flags={})


# ============================================================== the brain


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as handle:
        yield handle


def frame(*, errors=None, connected=True, episodes=0, active=False, plays=0, **extra):
    raw = {
        "type": "status", "ts": "2026-11-26T12:00:00.000Z", "app_version": "0.8.30",
        "uptime_s": 10.0, "brain_reachable": True, "camera": "ok", "audio": "ok",
        "motion": "ok", "reconnects": 0,
        "motion_detail": {"faults": 0, "last_fault": None, "sends_attempted": 5,
                          "sends_acknowledged": 5,
                          "head_follow": {"available": True, "episodes": episodes,
                                          "active": active, "last_gap_deg": 30.0 if active
                                          else 1.0, "worst_gap_deg": 30.0},
                          "send_limiter": {"relative_yaw": {"episodes": 1}},
                          "body_follow": {"turns": 3, "fires": 1}},
        "motor_detail": {"source": "daemon_log", "connected": connected,
                         "errors": errors or {}},
        "touch_detail": {"enabled": True, "samples": 9},
        "emotion_detail": {"last_tag": "happy", "applied": 4},
        "eyes_detail": {"state": "ok", "last_rgb": [1, 2, 3]},
        "tone_detail": {"plays": plays, "last": {"bank": "ack", "variant": 1, "of": 4}},
    }
    raw.update(extra)
    return v2.parse(raw).data


def events(store):
    return [r["json"] for r in store.query("ledger", where={"source": "gateway"},
                                           order="id asc", limit=500)
            if (r.get("json") or {}).get("event") in
            (BODY_MOTOR_FAULT_EVENT, BODY_HEAD_FOLLOW_EVENT, BODY_TONE_EVENT)]


def test_the_parser_carries_each_reading_and_refuses_a_malformed_motor_object():
    data = frame(errors={"right_antenna": ["Overheating Error"]})
    assert data["motor_detail"]["errors"] == {"right_antenna": ["Overheating Error"]}
    assert data["motion_detail"]["head_follow"]["episodes"] == 0
    assert data["eyes_detail"]["last_rgb"] == [1, 2, 3]
    assert frame(motor_detail={"connected": "yes", "errors": {}})["motor_detail"] is None
    assert frame(motor_detail={"connected": True,
                               "errors": {"x": "Overheating"}})["motor_detail"] is None


def test_the_brain_keeps_one_state_row_and_a_ledger_row_only_per_event(store):
    tel = BodyTelemetry(store)
    tel.note_status(frame(), now=100.0)
    row = store.get("state", BODY_STATUS_STATE_KEY)["json"]
    assert row["touch"]["enabled"] is True and row["eyes"]["last_rgb"] == [1, 2, 3]
    assert row["tone"]["plays"] == 0 and row["body_follow"]["turns"] == 3
    assert events(store) == [], "the first frame is a baseline, not an event"

    hot = {"right_antenna": ["Overheating Error"]}
    for i in range(10):
        tel.note_status(frame(errors=hot), now=105.0 + i)
    assert [(e["motor"], e["kind"]) for e in events(store)] == [("right_antenna", "appeared")]

    tel.note_status(frame(errors=hot, connected=False), now=200.0)
    assert len(events(store)) == 1, "unread flags are no edge"
    tel.note_status(frame(), now=205.0)
    tel.note_status(frame(episodes=1, active=True, plays=3), now=210.0)
    tel.note_status(frame(episodes=1, active=True, plays=3), now=215.0)
    got = [(e["event"], e.get("kind") or e.get("new")) for e in events(store)]
    assert got == [(BODY_MOTOR_FAULT_EVENT, "appeared"), (BODY_MOTOR_FAULT_EVENT, "cleared"),
                   (BODY_HEAD_FOLLOW_EVENT, 1), (BODY_TONE_EVENT, 3)]
    assert store.get("state", BODY_STATUS_STATE_KEY)["json"]["head_follow"]["active"] is True


def test_an_older_body_writes_nothing_and_reads_no_source(store):
    tel = BodyTelemetry(store)
    tel.note_status(v2.parse({"type": "status", "app_version": "0.8.29",
                              "motion": "ok"}).data, now=100.0)
    assert store.get("state", BODY_STATUS_STATE_KEY) is None
    assert events(store) == [] and tel.body_status() is None
    health = tel.motion_health()
    assert health["motors"] is None and health["head_follow"] is None
    for read in (vitals.read_heat, vitals.read_motor_fault, vitals.read_head_follow):
        assert read(health, 100.0).status == "unknown"


# ============================================================== soma


def _noon(store):
    """Local noon of the day the store stamps a row on (no date literal)."""
    store.append("turns", {"session_id": "reachy", "turn_seq": 1, "role": "user",
                           "source": "voice", "text": "morning"}, writer="test.655")
    stamped = epoch(store.query("turns", order="id desc", limit=1)[0]["ts"])
    day = _dt.datetime.fromtimestamp(stamped, TZ)
    return day.replace(hour=12, minute=0, second=0, microsecond=0).timestamp()


@pytest.fixture()
def steady(monkeypatch):
    monkeypatch.setattr(soma, "read_disk", lambda: vitals.Reading("ok"))
    monkeypatch.setattr(soma, "read_memory", lambda: vitals.Reading("ok"))
    monkeypatch.setattr(soma, "_default_probe", lambda: vitals.Reading("ok"))


def body(now, **kw):
    """`BodyTelemetry.motion_health()` from a parsed frame (rows tested above)."""
    tel = BodyTelemetry(None)
    tel._set = tel._append = lambda *a, **k: None
    tel.note_status(frame(**kw), now=now)
    return tel.motion_health()


def beats(store, vital):
    return [r["json"] for r in store.query("ledger", where={"source": soma.LEDGER_SOURCE},
                                           order="id asc", limit=500)
            if (r.get("json") or {}).get("event") == "beat"
            and r["json"].get("vital") == vital]


HOT = {"right_antenna": ["Overheating Error"]}


def test_the_right_antennas_fault_is_felt_once_names_the_joint_and_clears_once(
        store, steady):
    now = _noon(store)
    out = soma.tick(store, now, tz=str(TZ), body=body(now, errors=HOT))
    assert out["vitals"]["heat"]["status"] == "degraded"
    felt = beats(store, "heat")
    assert [b["kind"] for b in felt] == ["degraded"] and "right antenna" in felt[0]["text"]
    assert beats(store, "motor-fault") == [], "one fault is felt once, not twice"
    for _ in range(10):
        now += 600.0
        soma.tick(store, now, tz=str(TZ), body=body(now, errors=HOT))
    assert [b["kind"] for b in beats(store, "heat")] == ["degraded"]
    for _ in range(soma.GOOD_TICKS + 2):
        now += 600.0
        out = soma.tick(store, now, tz=str(TZ), body=body(now))
    assert out["vitals"]["heat"]["status"] == "ok"
    assert [b["kind"] for b in beats(store, "heat")] == ["degraded", "recovered"]


def test_a_fault_standing_at_landing_is_beaten_at_the_first_tick(store, steady):
    """The row a pre-655 soma left: six vitals, a recent tick, no `heat`."""
    now = _noon(store)
    before = {name: soma.fresh_vital(now - 600.0) for name in
              ("sight", "room-sense", "mind", "memory-pressure", "disk", "motion")}
    for row in before.values():
        row["status"] = "ok"
    write_state(store, soma.STATE, {"version": soma.STATE_VERSION, "updated": now - 600.0,
                                    "last_tick_ts": now - 600.0, "intent_seen": {},
                                    "vitals": before}, writer="test.655")
    soma.tick(store, now, tz=str(TZ), body=body(now, errors=HOT))
    assert [b["kind"] for b in beats(store, "heat")] == ["degraded"], "not grandfathered"


def test_a_motor_fault_and_a_frozen_head_are_each_felt_and_named(store, steady):
    now = _noon(store)
    reading = body(now, errors={"body_rotation": ["Overload Error"]}, episodes=1, active=True)
    out = soma.tick(store, now, tz=str(TZ), body=reading)
    assert out["vitals"]["motor-fault"]["status"] == "degraded"
    assert "body rotation: overload error" in beats(store, "motor-fault")[0]["text"]
    assert out["vitals"]["head-follow"]["status"] == "degraded"
    assert "30 degrees" in beats(store, "head-follow")[0]["text"]
    assert out["vitals"]["heat"]["status"] != "degraded" and beats(store, "heat") == []


def test_unread_flags_are_unknown_never_ok_and_never_a_beat(store, steady):
    now = _noon(store)
    out = soma.tick(store, now, tz=str(TZ), body=body(now, errors=HOT, connected=False))
    assert out["vitals"]["heat"]["status"] == "unknown"
    assert beats(store, "heat") == []


@pytest.mark.asyncio
async def test_the_beat_is_a_moment_held_while_muted(store, steady):
    from brain.mind_loop.loop import MindConfig, MindLoop

    from tests.rules.test_653_three_faculties_that_read_or_write_nothing import soma_moments

    clock = [_noon(store)]
    muted = [True]
    loop = MindLoop(store=store, gateway=None, config=MindConfig(enabled=True, tz=str(TZ)),
                    clock=lambda: clock[0], body_status=lambda: body(clock[0], errors=HOT))
    for _ in range(2):
        store.set("state", "mute", {"json": muted[0]}, writer="test.655")
        await loop.tick_soma()
        clock[0] += 600.0
    assert beats(store, "heat") == [] and soma_moments(store) == []
    muted[0] = False
    for _ in range(2):
        store.set("state", "mute", {"json": muted[0]}, writer="test.655")
        await loop.tick_soma()
        clock[0] += 600.0
    felt = beats(store, "heat")
    moments = soma_moments(store)
    assert len(felt) == 1 and len(moments) == 1 and felt[0]["moment_id"] == moments[0]["id"]
    assert "right antenna" in moments[0]["json"]["moment"]
    assert read_state(store, soma.STATE)["vitals"]["heat"]["status"] == "degraded"
