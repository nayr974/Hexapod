"""BRIEF 656: it feels its actual body.

Before 656 soma read nothing physical: the v2 status frame's `motion` flag
was parsed and dropped (`BodyTelemetry.note_status` kept only the version, the
sfx levels and the head-speed budget), so a body reporting a motion fault was
never felt; and the `mind` vital read `unknown` for ever ("no engine units are
probed on this box", task 77) because the engines moved off this box.

(1) THE BODY VITAL. `motion`, from the flag the brain already receives, with
`motion_detail`'s words for the reason: degraded at the first fault tick, felt
once, silent while it stands, one beat when it clears. The frame carries no
motor temperature, per-motor error or frozen-head watch (brief 655's list),
so nothing here reads them.
(2) THE MIND VITAL probes the engines the running config names.
(3) A fault standing when this lands is beaten at the first tick, once.
(4) The beat takes 653's route: a moment, held while muted or resting.
"""

from __future__ import annotations

import datetime as _dt
from zoneinfo import ZoneInfo

import pytest
from brain.store import Store
from mind.common import epoch, read_state, write_state
from mind.vitals import Reading

from mind import soma, vitals
from tests.rules.live_state import no_live_state_dir  # noqa: F401

TZ = ZoneInfo("America/Vancouver")


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as handle:
        yield handle


def _noon(store):
    """Local noon of the day the store stamps a row on (no date literal)."""
    store.append("turns", {"session_id": "reachy", "turn_seq": 1, "role": "user",
                           "source": "voice", "text": "morning"}, writer="test.656")
    stamped = epoch(store.query("turns", order="id desc", limit=1)[0]["ts"])
    day = _dt.datetime.fromtimestamp(stamped, TZ)
    return day.replace(hour=12, minute=0, second=0, microsecond=0).timestamp()


@pytest.fixture()
def steady(monkeypatch):
    """Every other reader steady; the body and the probe are the test's."""
    monkeypatch.setattr(soma, "read_disk", lambda: Reading("ok"))
    monkeypatch.setattr(soma, "read_memory", lambda: Reading("ok"))
    monkeypatch.setattr(soma, "_default_probe", lambda: Reading("ok"))


def status(motion, now, **detail):
    """`BodyTelemetry.motion_health()`'s shape, from a parsed frame."""
    from brain.body.telemetry import BodyTelemetry

    tel = BodyTelemetry(None)
    frame = {"app_version": "0.8.29", "motion": motion, "camera": "ok", "audio": "ok"}
    if detail:
        frame["motion_detail"] = {"faults": 1, "last_fault": None, "sends_attempted": 5,
                                  "sends_acknowledged": 5, **detail}
    tel.note_status(frame, now=now)
    return tel.motion_health()


def beats(store, vital="motion"):
    return [r["json"] for r in store.query("ledger", where={"source": soma.LEDGER_SOURCE},
                                           order="id asc", limit=500)
            if (r.get("json") or {}).get("event") == "beat"
            and r["json"].get("vital") == vital]


def tick(store, now, body, **kw):
    return soma.tick(store, now, tz=str(TZ), body=body, **kw)


# ------------------------------------------------------------ the source


def test_the_telemetry_holds_the_frames_motion_flag_and_its_words():
    from brain.body.telemetry import BodyTelemetry

    tel = BodyTelemetry(None)
    assert tel.motion_health() is None, "no frame: no claim"
    got = status("fault", 100.0, dead="sdk: daemon gone", stalled={"tick": False,
                                                                   "send": True})
    assert got == {"motion": "fault", "at": 100.0,
                   "detail": {"dead": "sdk: daemon gone", "last_fault": None,
                              "stalled": {"tick": False, "send": True}},
                   #: Brief 655's two readings; this frame carries neither.
                   "motors": None, "head_follow": None}


def test_the_reader_takes_health_from_the_flag_and_words_from_the_detail():
    now = 1000.0
    assert vitals.read_motion(None, now).status == "unknown"
    assert vitals.read_motion(status("ok", now - 2 * vitals.BODY_STATUS_STALE_S),
                              now).status == "unknown", "a silent body is not healthy"
    assert vitals.read_motion(status("unknown", now), now).status == "unknown"
    assert vitals.read_motion(status("ok", now, stalled={"send": True}), now).status == "ok"
    sent = vitals.read_motion(status("fault", now, stalled={"tick": False, "send": True}), now)
    assert sent == Reading("bad", "my head is not taking what it is sent")
    dead = vitals.read_motion(status("fault", now, dead="no daemon"), now)
    assert dead.status == "bad" and "no daemon" in dead.reason


# ------------------------------------------------------ felt once, cleared once


def test_a_motion_fault_is_one_beat_silent_while_it_stands_and_one_when_it_clears(
        store, steady):
    now = _noon(store)
    out = tick(store, now, status("fault", now, last_fault="set_target: reset by peer"))
    assert out["vitals"]["motion"]["status"] == "degraded"
    assert [b["kind"] for b in beats(store)] == ["degraded"]
    assert "set_target: reset by peer" in beats(store)[0]["text"]

    for _ in range(10):
        now += 600.0
        tick(store, now, status("fault", now, last_fault="set_target: reset by peer"))
    assert [b["kind"] for b in beats(store)] == ["degraded"], "a standing fault is not re-felt"

    for _ in range(soma.GOOD_TICKS + 3):
        now += 600.0
        out = tick(store, now, status("ok", now))
    assert out["vitals"]["motion"]["status"] == "ok"
    assert [b["kind"] for b in beats(store)] == ["degraded", "recovered"]


def test_a_fault_standing_at_landing_is_beaten_once_at_the_first_tick(store, steady):
    """The row a pre-656 soma left: five vitals, a recent tick, no `motion`."""
    now = _noon(store)
    before = {name: soma.fresh_vital(now - 600.0) for name in
              ("sight", "room-sense", "mind", "memory-pressure", "disk")}
    for row in before.values():
        row["status"] = "ok"
    write_state(store, soma.STATE, {"version": soma.STATE_VERSION, "updated": now - 600.0,
                                    "last_tick_ts": now - 600.0, "intent_seen": {},
                                    "vitals": before}, writer="test.656")
    tick(store, now, status("fault", now, stalled={"tick": True, "send": False}))
    assert [b["kind"] for b in beats(store)] == ["degraded"], "not grandfathered"

    #: A restart (the anesthesia gap) with the fault still standing: not re-felt.
    now += soma.TICK_GAP_MAX_S + 600.0
    tick(store, now, status("fault", now, stalled={"tick": True, "send": False}))
    assert [b["kind"] for b in beats(store)] == ["degraded"]


# ---------------------------------------------------------- the mind vital


@pytest.mark.asyncio
async def test_an_unreachable_engine_degrades_mind(store, steady):
    """Through the loop the brain builds: on the pre-656 code it stays unknown."""
    from brain.mind_loop.loop import MindConfig, MindLoop

    engines = [{"name": "tier_a", "url": "http://127.0.0.1:18300/health"},
               {"name": "tier_b", "url": "http://192.0.2.3:8004/health"}]
    asked: list[str] = []

    def getter(url):
        asked.append(url)
        return "8004" not in url

    clock = [_noon(store)]
    probe = vitals.EngineProbe(lambda: engines, getter=getter, cache_s=0.0)
    loop = MindLoop(store=store, gateway=None, config=MindConfig(enabled=True, tz=str(TZ)),
                    clock=lambda: clock[0], soma_probe=probe)
    for _ in range(soma.BAD_TICKS):
        await loop.tick_soma()
        clock[0] += 600.0
    row = read_state(store, soma.STATE)["vitals"]["mind"]
    assert row["status"] == "degraded" and row["reason"] == "unreachable: tier_b"
    assert set(asked) == {e["url"] for e in engines}, "where the config says they are"
    assert [b["kind"] for b in beats(store, "mind")] == ["degraded"]


def test_the_probe_reads_ok_when_all_answer_and_unknown_with_none_configured():
    assert vitals.EngineProbe(lambda: [{"name": "a", "url": "http://x/health"}],
                              getter=lambda url: True)().status == "ok"
    assert vitals.EngineProbe(lambda: [], getter=lambda url: True)().status == "unknown"


def test_the_brain_wires_the_body_and_the_engines_it_is_configured_with(tmp_path):
    from brain.app import Brain, Config

    brain = Brain(Config.from_env({
        "BRAIN_MIND_LOOP": "1", "BRAIN_PREFIX_WARM": "0",
        "BRAIN_TIER_A_URL": "http://127.0.0.1:18300/v1",
        "BRAIN_TIER_B_URL": "http://192.0.2.3:8004/v1",
        "BRAIN_VOICE_TTS_URL": "http://192.0.2.3:8013",
        "BRAIN_VOICE_STT_URL": "ws://192.0.2.3:18801/v1/realtime",
    }))
    with Store.open(tmp_path / "hexapod.db") as handle:
        brain.store = handle
        loop = brain._build_mind()
        assert loop is not None
        assert loop.soma_probe.targets() == [
            {"name": "tier_a", "url": "http://127.0.0.1:18300/health"},
            {"name": "tier_b", "url": "http://192.0.2.3:8004/health"},
            {"name": "tts", "url": "http://192.0.2.3:8013/health"},
            {"name": "stt", "url": "http://192.0.2.3:18801/health"},
        ]
        assert loop.body_status() is None, "no telemetry yet: no claim"
        from brain.body.telemetry import BodyTelemetry

        brain.body_telemetry = BodyTelemetry(handle)
        assert loop.body_status() is None, "no frame yet: no claim"
        brain.body_telemetry.note_status({"motion": "fault"}, now=5.0)
        assert loop.body_status()["motion"] == "fault"


# ------------------------------------------------------ 653's route, held


@pytest.mark.asyncio
@pytest.mark.parametrize("hold", ["muted", "resting"])
async def test_a_body_beat_is_a_moment_held_while_muted_or_resting(store, steady, hold):
    from brain.mind_loop.loop import MindConfig, MindLoop

    from tests.rules.test_653_three_faculties_that_read_or_write_nothing import soma_moments

    clock = [_noon(store)]
    holding = [True]
    doors = {"body_status": lambda: status("fault", clock[0], dead="daemon gone")}
    if hold == "resting":
        doors["rest_row"] = lambda: {"resting": holding[0], "ts": clock[0]}
    loop = MindLoop(store=store, gateway=None, config=MindConfig(enabled=True, tz=str(TZ)),
                    clock=lambda: clock[0], **doors)

    def set_mute():
        if hold == "muted":
            store.set("state", "mute", {"json": holding[0]}, writer="test.656")

    for _ in range(3):
        set_mute()
        await loop.tick_soma()
        clock[0] += 600.0
    assert soma_moments(store) == [] and beats(store) == [], f"held while {hold}"

    holding[0] = False
    for _ in range(3):
        set_mute()
        await loop.tick_soma()
        clock[0] += 600.0
    moments = soma_moments(store)
    assert len(moments) == 1 and [b["kind"] for b in beats(store)] == ["degraded"]
    assert beats(store)[0]["moment_id"] == moments[0]["id"]
    assert "daemon gone" in moments[0]["json"]["moment"]
