"""Brief 898 (decision 380): speech not addressed to the robot weighs on its
speaking first.

His words: "the robot overheard a bunch of stuff this morning, which is fine,
but then it asked a question without asking if I was busy - does it make a
judgement on overheard talk to see if I'm interruptable?"

(a) A damper on the initiate gate from overheard speech: how much of it there
was lately, decayed by its age with the half-life `social.overheard_half_life_s`,
beside the his-turn damper and named in `damper_why`; pressure can still
outweigh it. (b) The same reading is a ground for the busy frame beside the
gist's; his arrival greeting is not weighed by talk heard before he came into
view. No timer that forbids, no count that triggers, no quota.

Every instant is derived from a row this file seeds (an anchor turn's own
store stamp); every store is a real `Store` under tmp_path.
"""

from __future__ import annotations

import asyncio
import datetime as _dt

import pytest
from brain.context.blocks import as_epoch
from brain.social import l4, perform, rows
from brain.store import Store
from mind.candidates import Candidate

from mind import agenda, telling

from .test_453_the_gates_two_dead_parts import _Clocks, _Seen, build

WHO = "id:Ryan"
SESSION = "reachy"
KNOB = "social.overheard_half_life_s"


@pytest.fixture()
def store(tmp_path, monkeypatch):
    """A real `Store` on tmp_path. Never the live one."""
    monkeypatch.delenv("BRAIN_SESSION_ID", raising=False)
    with Store.open(tmp_path / "bench-898.db") as handle:
        yield handle


def _iso(at: float) -> str:
    return _dt.datetime.fromtimestamp(at, _dt.UTC).isoformat(
        timespec="milliseconds").replace("+00:00", "Z")


def _anchor(store) -> float:
    """The test's `now`: the store's own stamp on a row it writes."""
    rid = store.append("turns", {"session_id": "bench-898-anchor", "role": "assistant",
                                 "text": "anchor"}, writer="brain.turn.engine")
    got = store.read_sql("SELECT ts FROM turns WHERE id = ?", (rid,))
    return float(as_epoch(next(iter(got))[0])) + 1.0


def _overheard(store, at: float, seconds: float, speaker: str = "speaker_2") -> None:
    """One overheard utterance ending at `at`, and the gateway's final mark for it."""
    rid = store.append("turns", {"session_id": SESSION, "role": "user", "text": "mm",
                                 "speaker": speaker, "source": "overheard"},
                       writer="brain.turn.engine")
    store._conn.execute("UPDATE turns SET ts = ? WHERE id = ?", (_iso(at), int(rid)))
    store.append("ledger", {"source": "gateway", "json": {
        "event": "turn_marks", "reason": "final", "session_id": SESSION,
        "turn_started_utc": _iso(at - 0.6 - seconds),
        "speech_end_key": _iso(at - 0.6)}}, writer="gateway")


def _room_talk(store, now: float, *, minutes: float, ended_ago: float = 0.0,
               speakers: tuple[str, ...] = ("speaker_2",)) -> None:
    """Steady talk: a 6 s utterance every 10 s for `minutes`, ending `ended_ago`."""
    n = int(minutes * 6)
    for i in range(n):
        at = now - ended_ago - (n - 1 - i) * 10.0 - 1.0
        _overheard(store, at, 6.0, speakers[i % len(speakers)])


def _decide(store, now: float, *, pressure: float = 0.0, value: float = 9.0) -> dict:
    clocks = _Clocks(now)
    moment, gate, task = build(store, clocks)
    if pressure:
        moment.pressure_of = lambda key, now=None: float(pressure)
    seen = _Seen(gate)
    want = Candidate(source="curiosity", target=WHO, value=value, lowest_rung=rows.RUNG_WORDS,
                     why="q898")
    task._decide(want, episode="e1", present=[WHO], opening=None, speaking=False)
    (decision,) = seen.decisions
    return decision


# ================================================================ (a) the gate


def test_TEN_MINUTES_OF_ROOM_TALK_HOLDS_A_LOW_PRESSURE_WANT(store):
    now = _anchor(store)
    quiet = _decide(store, now)
    assert quiet["act"] is True, ("the control: the same want speaks in a quiet room", quiet)
    _room_talk(store, now, minutes=10)
    held = _decide(store, now)
    assert held["act"] is False, ("not submitted after ten minutes of room talk", held)
    assert held["why"] in ("cost", "posterior", "no_drive")
    assert held["damper_why"] == "overheard"


def test_THE_SAME_WITH_HIGH_PRESSURE_IS_SUBMITTED_WITH_THE_BUSY_GROUND(store, monkeypatch):
    now = _anchor(store)
    _room_talk(store, now, minutes=10)
    decision = _decide(store, now, pressure=10.0)
    assert decision["act"] is True, ("pressure outweighs it: a weight, not a refusal",
                                     decision)
    assert decision["damper_why"] == "overheard" and decision["dampers"] > 0.0

    calls: list[dict] = []

    async def words(engine, store, **kw):
        calls.append(kw)
        return {"admitted": True, "reason": "stay_silent", "outcome": "silent",
                "run_id": "r-898"}

    monkeypatch.setattr(l4, "words", words)
    item = agenda.Item(subject="the window", origin="becoming", target=None, why="becoming")
    state = agenda.load(store, now=now)
    agenda.add(state, item, now=now)
    assert agenda.save(store, state)
    act = {"act": True, "rung": rows.RUNG_WORDS, "agenda_id": item.ident(),
           "origin": "becoming", "subject": "the window", "why": "becoming", "who": WHO}
    asyncio.run(perform.perform(act, store=store, answerer=None, speech_enabled=True,
                                now=now, in_conversation=False))
    assert calls, "the line went to L4"
    busy = calls[-1]["busy"]
    heard = f"{telling.STANDING_WORDS[telling.OVERHEARD]}: talk in the room"
    assert heard in busy, busy
    assert "s of it in the last 5 minutes, the last 1 s ago" in busy
    frame = l4.words_frame(subject="the window", origin="becoming", busy=busy)
    assert heard in frame and "FIRST:" in frame and "STAY_SILENT" in frame


def test_TALK_AN_HOUR_OLD_HAS_NO_EFFECT(store):
    now = _anchor(store)
    base = _decide(store, now)
    _room_talk(store, now, minutes=10, ended_ago=3600.0)
    old = _decide(store, now)
    assert old["dampers"] == base["dampers"] and old["damper_why"] != "overheard"
    assert old["act"] is True
    #: the control: the same amount of talk a minute old does weigh.
    _room_talk(store, now, minutes=1, ended_ago=60.0)
    assert _decide(store, now)["damper_why"] == "overheard"


def test_TWO_PEOPLES_TALK_AND_ONES_ARE_COUNTED_ALIKE(tmp_path):
    got = []
    for name, speakers in (("one", ("speaker_2",)), ("two", ("speaker_2", "speaker_3"))):
        with Store.open(tmp_path / f"{name}.db") as handle:
            now = _anchor(handle)
            _room_talk(handle, now, minutes=4, speakers=speakers)
            got.append(_decide(handle, now))
    assert got[0]["dampers"] > 0.0
    assert got[0]["dampers"] == pytest.approx(got[1]["dampers"], abs=1e-3)
    assert got[0]["damper_why"] == got[1]["damper_why"] == "overheard"


def test_THE_GATE_ROW_NAMES_THE_DAMPER(store):
    now = _anchor(store)
    _overheard(store, now - 20.0, 30.0)
    decision = _decide(store, now)
    assert decision["damper_why"] == "overheard"
    assert decision["dampers"] > 0.0


def test_TALK_BEFORE_HIS_ARRIVAL_DOES_NOT_WEIGH_ON_HIS_GREETING(store):
    from brain.social import overheard_talk

    now = _anchor(store)
    _room_talk(store, now, minutes=10, ended_ago=40.0)
    store.append("ledger", {"source": "perception", "json": {
        "event": "wake", "kind": "arrival:id:Ryan"}}, writer="perception.wake")
    #: the arrival's own stamp, then everything read after it.
    (stamp,) = next(iter(store.read_sql(
        "SELECT ts FROM ledger WHERE source = 'perception' ORDER BY id DESC LIMIT 1")))
    arrived = float(as_epoch(stamp))
    later = max(now, arrived + 1.0)
    decision = _decide(store, later)
    assert decision["damper_why"] != "overheard" and decision["act"] is True
    assert overheard_talk.ground_now(store, now=later) == ""


# ================================================================ the setting


def test_THE_HALF_LIFE_IS_A_LIVE_CONSOLE_SETTING():
    from brain.console import knobs
    from brain.social import overheard_talk

    spec = knobs.CATALOGUE_BY_NAME.get(KNOB)
    assert spec is not None and spec.type == "float" and not spec.restart_required
    assert spec.value == overheard_talk.OVERHEARD_HALF_LIFE_S == 60.0
    assert knobs.public({"key": KNOB, "value": 60.0})["live"] is True
    assert KNOB in knobs.READ_BY_THE_GATE


def test_THE_SETTING_IS_READ_FROM_THE_STORE(store):
    from brain.social import overheard_talk

    now = _anchor(store)
    _overheard(store, now - 120.0, 30.0)
    short = overheard_talk.damper_now(store, now=now)
    store.set("knobs", KNOB, {"value": 600.0}, writer="brain.console")
    long = overheard_talk.damper_now(store, now=now)
    assert long > short > 0.0
    assert overheard_talk.half_life_s(store) == 600.0
