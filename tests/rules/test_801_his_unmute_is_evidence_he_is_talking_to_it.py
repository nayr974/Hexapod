"""BRIEF 801: his console unmute is evidence that what follows is said to the robot.

Ryan's ruling, asked whether what he says right after unmuting counts as said
to the robot: "yes, if I unmute it's probably _to_ talk to the robot".

STEP 0 (gx10-1, read-only, `?mode=ro`), 2026-12-05:

* ledger 8725935, 03:46:27.694Z, `source='console'`: `{"event":
  "robot_action", "path": "/api/robot/unmute", "action": "unmute", "muted":
  false, "clients": 2, "source": "console"}` -- brain.log's "mute: unmute by
  console (2 clients took the frame)";
* ledger 8725973, 03:46:33.579Z, the gate row: speaker_1, `admit: false`,
  `addressing:overheard`, trace rest:awake floor:solo addressing:overheard,
  floor n_present 1 n_speakers 1 gaze false, addressing closed -> closed,
  token null, roster fresh, room present, question `window`;
* turn 52840, `overheard`, "We beat the knowledge demon." (the second pass;
  the first read "Rebeat the knowledge demon.");
* turn 52841, 03:46:37.406Z, "Reachy, we beat the knowledge demon." -- opened
  by `name` and answered.

The case is rebuilt from those fields: him alone and in view, one voice,
nothing pending, his console unmute, and the unnamed line the gate row's
distance after it. The store is never named `hexapod.db`.
"""

from __future__ import annotations

import pytest
from brain.body.mute import MuteSwitch
from brain.social import rows as social_rows
from brain.store import Store
from mind.common import epoch

from tests.rules.test_359_a_glance_waits_only_for_the_one_it_was_aimed_at import Rig

#: The two rows' own stamps, used only for the distance between them.
UNMUTE_TS = "2026-12-05T03:46:27.694Z"
GATE_TS = "2026-12-05T03:46:33.579Z"
GAP_S = epoch(GATE_TS) - epoch(UNMUTE_TS)
LINE = "We beat the knowledge demon."
SPEAKER = "speaker_1"
EPOCH = "cebf71ac"


@pytest.fixture
def store(tmp_path):
    with Store.open(tmp_path / "bench-801.db") as handle:
        yield handle


def console_switch(store) -> MuteSwitch:
    """The switch as the console route builds it: its ledger is the route's
    request-aware one (`ConsoleAPI.ledger`), `source='console'`."""

    def ledger(_action, payload):
        store.append("ledger", {"source": "console", "json": {
            "event": "robot_action", "remote": "10.0.0.37",
            "path": f"/api/robot/{payload['action']}", **payload}},
            writer="brain.console")

    return MuteSwitch(store, broadcast=lambda _frame, _session=None: 2,
                      writer="brain.console", ledger=ledger)


def gate_rows(store):
    return [r["json"] for r in store.query("ledger", where={"source": "gateway"},
                                           order="id asc")
            if (r.get("json") or {}).get("kind") == "gate"]


def last_source(store):
    return store.query("turns", where={"session_id": "reachy", "role": "user"},
                       order="id desc", limit=1)[0]["source"]


# ============================================================ the 03:46:33Z case


@pytest.mark.asyncio
async def test_THE_03_46_33_CASE_his_unnamed_line_6s_after_his_unmute_is_addressed(store):
    """RED on the pre-801 code: ruled `addressing:overheard`, stored overheard."""
    rig = Rig(store)
    console_switch(store).set(True, source="console")
    console_switch(store).set(False, source="console")
    rig.advance(GAP_S)
    await rig.say(LINE, speaker=SPEAKER, speaker_epoch=EPOCH)

    assert last_source(store) == "voice", "his line after his unmute was overheard"
    row = gate_rows(store)[-1]
    assert row["admit"] is True
    assert "addressing:unmute" in row["trace"]
    #: The row names the evidence that carried it.
    seen = row["detail"]["addressing"]
    assert seen["why"] == social_rows.ADDRESSING_BY_UNMUTE
    assert seen["unmute"]["admits"] is True and seen["unmute"]["against"] == []
    assert seen["unmute"]["utterances"] == 0
    assert seen["unmute"]["age_s"] == pytest.approx(GAP_S, abs=0.5)
    assert rig.transitions()[-1]["reason"] == social_rows.ADDRESSING_BY_UNMUTE


@pytest.mark.asyncio
async def test_the_same_line_long_after_the_unmute_is_judged_as_before(store):
    rig = Rig(store)
    console_switch(store).set(True, source="console")
    console_switch(store).set(False, source="console")
    rig.advance(600.0)
    await rig.say(LINE, speaker=SPEAKER, speaker_epoch=EPOCH)

    assert last_source(store) == "overheard"
    row = gate_rows(store)[-1]
    assert row["gate"] == "addressing:overheard"
    assert "unmute" not in row["detail"]["addressing"], "a faded unmute was weighed"


@pytest.mark.asyncio
async def test_a_music_line_just_after_his_unmute_is_still_the_music(store):
    """The unmute is weighed and the music outweighs it; the row says so.
    RED on the pre-801 code by its row: nothing weighed an unmute."""
    from mind import music

    rig = Rig(store)
    music.scrobble(store, {"state": "playing", "title": "Fix You", "artist": "Coldplay",
                           "zone": "Office"}, rig.at)
    console_switch(store).set(True, source="console")
    console_switch(store).set(False, source="console")
    rig.advance(3.0)
    await rig.say("Lights will guide you home.", speaker=SPEAKER, speaker_epoch=EPOCH)

    assert last_source(store) == "overheard", "the music was answered"
    weighed = gate_rows(store)[-1]["detail"]["addressing"]["unmute"]
    assert weighed["against"] == ["music"] and weighed["admits"] is False
    assert weighed["weight"] > 0.5, "the unmute itself was fresh"


@pytest.mark.asyncio
@pytest.mark.parametrize("reopening", ["leave_release", "double_tap", "own_speech_end",
                                       "no_unmute_at_all"])
async def test_a_mic_reopening_that_is_not_his_unmute_gives_no_evidence(store, reopening):
    rig = Rig(store)
    if reopening == "leave_release":
        console_switch(store).set(True, source="console")
        console_switch(store).release_on_leave(
            {"event": "person.leave", "identity": "id:Ryan"}, row_id=1, ts=None,
            gone_s=600.0)
    elif reopening == "double_tap":
        console_switch(store).set(True, source="console")
        MuteSwitch(store, broadcast=lambda _f, _s=None: 2,
                   writer="brain.body").set(False, source="gesture")
    elif reopening == "own_speech_end":
        rig.stack.note_speech_started("speaking")
        rig.stack.note_speech_ended("drained")
    rig.advance(3.0)
    await rig.say(LINE, speaker=SPEAKER, speaker_epoch=EPOCH)

    assert last_source(store) == "overheard", reopening
    assert "unmute" not in gate_rows(store)[-1]["detail"]["addressing"]


# ============================================================ the weighing


def test_the_weight_fades_by_time_and_by_each_line_with_no_window_and_no_count():
    from brain.social import unmute_evidence as ue

    hl = ue.UNMUTE_HALF_LIFE_S
    assert ue.weight(0.0, 0, hl) == 1.0
    assert ue.weight(hl, 0, hl) == pytest.approx(0.5)
    assert ue.weight(2 * hl, 0, hl) == pytest.approx(0.25)
    assert ue.weight(0.0, 1, hl) == pytest.approx(0.5)
    assert ue.weight(hl, 1, hl) == pytest.approx(0.25)
    #: Graded all the way down: no step anywhere along it.
    steps = [ue.weight(t / 10.0, 0, hl) for t in range(0, 600)]
    assert all(a > b for a, b in zip(steps, steps[1:], strict=False))


def _reading(**kw):
    base = {"row_id": 1, "age_s": 5.885, "utterances": 0, "half_life_s": 10.0,
            "music": None, "music_playing": False, "last_tag": SPEAKER,
            "last_epoch": EPOCH}
    return {**base, **kw}


def test_it_never_decides_alone_music_and_a_second_voice_win():
    from brain.social import unmute_evidence as ue

    kw = {"speaker": SPEAKER, "speaker_epoch": EPOCH, "n_speakers": 1, "n_present": 1,
          "gaze": False}
    assert ue.weigh(_reading(), **kw)["admits"] is True
    fresh = _reading(age_s=0.0)
    assert ue.weigh(fresh, **{**kw, "n_speakers": 2})["admits"] is False
    assert ue.weigh(fresh, **{**kw, "gaze": True, "n_speakers": 2})["admits"] is False
    other = ue.weigh(fresh, **{**kw, "speaker": "speaker_2", "n_present": 2})
    assert other["against"] == ["second_voice"] and other["admits"] is False
    #: A relabel in a room of one is still him.
    assert ue.weigh(fresh, **{**kw, "speaker": "speaker_2"})["admits"] is True
    playing = ue.weigh(_reading(age_s=0.0, music_playing=True, music="Fix You"), **kw)
    assert playing["against"] == ["music"] and playing["admits"] is False
    #: His gaze carries a fainter unmute further; the unmute is still required.
    faint = _reading(age_s=15.0)
    assert ue.weigh(faint, **kw)["admits"] is False
    assert ue.weigh(faint, **{**kw, "gaze": True})["admits"] is True
    assert ue.weigh(_reading(age_s=1000.0), **{**kw, "gaze": True})["admits"] is False


def test_a_line_heard_since_halves_it():
    from brain.social import unmute_evidence as ue

    kw = {"speaker": SPEAKER, "speaker_epoch": EPOCH, "n_speakers": 1, "n_present": 1,
          "gaze": False}
    assert ue.weigh(_reading(age_s=1.0, utterances=0), **kw)["admits"] is True
    assert ue.weigh(_reading(age_s=1.0, utterances=1), **kw)["admits"] is False


# ============================================================ the setting


def test_the_half_life_is_a_hearing_setting_and_lands_switched_on():
    from brain.console import knobs
    from brain.social import unmute_evidence as ue

    spec = knobs.CATALOGUE_BY_NAME["hearing.unmute_half_life_s"]
    assert spec.value == ue.UNMUTE_HALF_LIFE_S == 10.0
    assert spec.min > 0.0, "a half-life of zero would land it switched off"
    assert spec.name in knobs.REFUSED_AS_400 and spec.name in knobs.READ_BY_THE_GATE
    assert knobs.public({"key": spec.name, "value": 10.0})["live"] is True


def test_the_gate_reads_the_setting_inside_its_bounds(store):
    from brain.social import unmute_evidence as ue

    assert ue.half_life_s(store) == 10.0
    store.set("knobs", ue.UNMUTE_HALF_LIFE_KNOB, {"value": 30.0}, writer="brain.console")
    assert ue.half_life_s(store) == 30.0


TOKEN = "console-token-for-the-801-tests"


@pytest.fixture
def client(tmp_path):
    from types import SimpleNamespace

    from brain.console import EventBus, mount_console
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    with Store.open(tmp_path / "bench-801-console.db") as handle:
        app = FastAPI()
        static = tmp_path / "console"
        static.mkdir(parents=True, exist_ok=True)
        (static / "index.html").write_text("<h1>not built here</h1>", encoding="utf-8")
        api = mount_console(app, store=handle, bus=EventBus(), token=TOKEN,
                            session_id="reachy", static_dir=static,
                            brain=SimpleNamespace())
        assert api is not None
        yield TestClient(app)


@pytest.mark.parametrize("bad", [0.0, -1.0, 9999, "soon", True, None, [10.0]])
def test_a_bad_half_life_is_refused_400_and_nothing_is_stored(client, bad):
    auth = {"Authorization": f"Bearer {TOKEN}"}
    r = client.put("/api/knobs/hearing.unmute_half_life_s", headers=auth,
                   json={"value": bad})
    assert r.status_code == 400, (r.status_code, r.text)
    listed = {k["key"]: k for k in client.get("/api/knobs", headers=auth).json()["knobs"]}
    assert listed["hearing.unmute_half_life_s"]["value"] == 10.0


def test_a_good_half_life_is_stored_and_live(client):
    auth = {"Authorization": f"Bearer {TOKEN}"}
    r = client.put("/api/knobs/hearing.unmute_half_life_s", headers=auth,
                   json={"value": 20.0})
    assert r.status_code == 200, r.text
    listed = {k["key"]: k for k in client.get("/api/knobs", headers=auth).json()["knobs"]}
    assert listed["hearing.unmute_half_life_s"]["value"] == 20.0
    assert listed["hearing.unmute_half_life_s"]["live"] is True
