"""BRIEF 661b (2): soma's disk vital carries the speech box's root beside the brain's.

gx10-2's `/health` on the TTS unit (`deploy/tts-qwen3-vc/run_server.py`) carries
`disk_root_free_bytes` and `disk_root_total_bytes`. The brain reads it through
its own TTS client (`Qwen3TtsEngine.health()`, at `BRAIN_VOICE_TTS_URL`), on the
loop, bounded; `mind.vitals.read_voice_disk` is the boundary that refuses a
malformed figure; `combine_disks` puts the two roots in one vital. The floor is
the same `DISK_MIN_GB` (25 GB): gx10-2's own lock, `deploy/gx10-2/models.lock`,
pins the same largest file the brain's floor was derived from.
"""

from __future__ import annotations

import asyncio
import datetime as _dt
from zoneinfo import ZoneInfo

import pytest
from brain.store import Store
from mind.common import epoch
from mind.vitals import Reading

from mind import soma, vitals

TZ = ZoneInfo("America/Vancouver")
GB = 1_000_000_000
TOTAL = 916 * GB


def health(free, total=TOTAL, **extra):
    return {"status": "ok", "model_loaded": True,
            "disk_root_free_bytes": free, "disk_root_total_bytes": total, **extra}


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as handle:
        yield handle


@pytest.fixture()
def steady(monkeypatch):
    monkeypatch.setattr(soma, "read_disk", lambda: Reading("ok", "455 GB free", 455.0))
    monkeypatch.setattr(soma, "read_memory", lambda: Reading("ok"))
    monkeypatch.setattr(soma, "_default_probe", lambda: Reading("ok"))


def _noon(store):
    store.append("turns", {"session_id": "bench-661b", "turn_seq": 1, "role": "user",
                           "source": "web", "text": "x"}, writer="test.661b")
    stamped = epoch(store.query("turns", order="id desc", limit=1)[0]["ts"])
    day = _dt.datetime.fromtimestamp(stamped, TZ)
    return day.replace(hour=12, minute=0, second=0, microsecond=0).timestamp()


# ------------------------------------------------------------- the reader


def test_the_floor_is_the_brains_and_the_lock_says_why():
    assert vitals.VOICE_DISK_MIN_GB == vitals.DISK_MIN_GB == 25.0
    assert vitals.VOICE_BOX == "gx10-2"
    got = vitals.read_voice_disk(health(400 * GB))
    assert got.status == "ok", got
    assert got.value == {"box": "gx10-2", "free_gb": 400.0, "total_gb": 916.0}


def test_under_the_floor_it_is_bad_and_names_the_box_that_carries_the_voice():
    got = vitals.read_voice_disk(health(12 * GB))
    assert got.status == "bad", got
    assert "the box that carries my voice" in got.reason.lower()
    assert "gx10-2" in got.reason and "12 GB" in got.reason
    #: just over is not under
    assert vitals.read_voice_disk(health(25 * GB + 1)).status == "ok"


@pytest.mark.parametrize("body", [
    None,                                         # it did not answer (timeout, refused)
    {"status": "ok", "model_loaded": True},       # an engine without the fields
    {"status": "ok", "disk_root_free_bytes": 5 * GB},   # half of them
    "ok",                                         # not an object
])
def test_no_answer_or_no_fields_is_unknown_never_ok(body):
    got = vitals.read_voice_disk(body)
    assert got.status == "unknown", got


@pytest.mark.parametrize("free,total", [
    ("12000000000", TOTAL),     # a string
    (-1, TOTAL),                # a negative
    (12 * GB, -5),
    (True, TOTAL),              # a bool is not a count
    (12.5e9, TOTAL),            # not a whole byte count
    (TOTAL + 1, TOTAL),         # more free than there is
    (0, 0),                     # a disk of no size
])
def test_a_malformed_figure_is_refused_at_the_boundary_not_trusted(free, total):
    got = vitals.read_voice_disk(health(free, total))
    assert got.status == "unknown", got
    assert got.reason.startswith("refused"), got
    assert got.value is None


# ------------------------------------------------------------ the vital


def test_the_vital_carries_both_roots_and_either_one_under_its_floor_is_bad():
    ok_here = Reading("ok", "455 GB free", 455.0)
    both = vitals.combine_disks(ok_here, vitals.read_voice_disk(health(400 * GB)))
    assert both.status == "ok"
    assert both.value["gx10-1"] == {"status": "ok", "free_gb": 455.0}
    assert both.value["gx10-2"]["free_gb"] == 400.0
    voice_full = vitals.combine_disks(ok_here, vitals.read_voice_disk(health(3 * GB)))
    assert voice_full.status == "bad" and "gx10-2" in voice_full.reason
    here_full = vitals.combine_disks(Reading("bad", "I'm nearly out of room to keep "
                                             "things (3 GB left)", 3.0),
                                     vitals.read_voice_disk(health(400 * GB)))
    assert here_full.status == "bad" and "gx10-2" not in here_full.reason


def test_an_unanswering_voice_box_makes_the_vital_unknown_not_ok():
    got = vitals.combine_disks(Reading("ok", "455 GB free", 455.0),
                               vitals.read_voice_disk(None))
    assert got.status == "unknown", got
    assert got.value["gx10-1"]["status"] == "ok"
    assert got.value["gx10-2"]["status"] == "unknown"


def test_the_line_names_the_voice_box_when_it_is_the_full_one(store, steady):
    now = _noon(store)
    for i in range(soma.BAD_TICKS + 1):
        state = soma.tick(store, now + i * 600, tz=str(TZ),
                          voice_disk=vitals.read_voice_disk(health(9 * GB)))
    disk = state["vitals"]["disk"]
    assert disk["status"] == "degraded", disk
    assert "the box that carries my voice" in disk["line"].lower(), disk["line"]
    assert "gx10-2" in disk["line"]
    assert disk["value"]["gx10-2"]["free_gb"] == 9.0
    assert disk["value"]["gx10-1"]["free_gb"] == 455.0


def test_without_a_voice_box_wired_the_vital_is_the_brains_disk_alone(store, steady):
    now = _noon(store)
    state = soma.tick(store, now, tz=str(TZ))
    assert state["vitals"]["disk"]["value"] == 455.0


# --------------------------------------------- the brain reads it on its loop


def _loop(store, voice_health):
    from brain.mind_loop import MindConfig, MindLoop

    return MindLoop(store=store, gateway=None, config=MindConfig(enabled=True),
                    voice_health=voice_health)


def _run_tick(store, voice_health):
    loop = _loop(store, voice_health)
    loop.now = lambda: _noon(store)
    return asyncio.run(loop.tick_soma())


def test_the_brain_reads_the_voice_box_through_its_tts_clients_health(store, steady):
    calls = []

    async def tts_health():
        calls.append(1)
        return health(300 * GB)

    state = _run_tick(store, lambda: tts_health())
    assert calls == [1]
    assert state["vitals"]["disk"]["value"]["gx10-2"]["free_gb"] == 300.0


def test_a_tts_health_that_times_out_reads_unknown(store, steady, monkeypatch):
    from brain.mind_loop import loop as loop_mod

    monkeypatch.setattr(loop_mod, "VOICE_DISK_TIMEOUT_S", 0.05)

    async def hangs():
        await asyncio.sleep(5)
        return health(300 * GB)

    state = _run_tick(store, lambda: hangs())
    assert state["vitals"]["disk"]["status"] == "unknown", state["vitals"]["disk"]
    assert state["vitals"]["disk"]["value"]["gx10-2"]["status"] == "unknown"


def test_a_tts_health_that_raises_reads_unknown(store, steady):
    async def refused():
        raise ConnectionError("refused")

    state = _run_tick(store, lambda: refused())
    assert state["vitals"]["disk"]["status"] == "unknown"


def test_the_app_hands_the_mind_its_tts_clients_health():
    import pathlib

    app = (pathlib.Path(__file__).resolve().parents[2]
           / "brain" / "src" / "brain" / "app.py").read_text(encoding="utf-8")
    assert "voice_health=self._voice_health_door," in app
    door = app.split("def _voice_health_door(self)", 1)[1].split("\n    def ", 1)[0]
    assert "self.tts.health()" in door
