"""Brief 649 slice 5 (the plan's 7.5): rest and sleep with its day ribbon, and
the mute with its history and its countdown.

Two views in `brain.console.rest_views`, one per card. What is asserted:

  * every state key and event name a view reads is its WRITER'S constant;
  * the ribbon is read from rows the REAL writers wrote: a `RestScalar` under
    a `RestWatcher` decays into a doze and surfaces by itself, with the mind's
    own `rest_beats` job beside it, and the view says awake, dozing, awake
    with `decay` and `rested` as the causes;
  * a change is two consecutive rows disagreeing and never a row's `reason`
    (a restart mid-doze writes a `resting` row with no change behind it); a
    silence in the rows is a stretch nothing is said about; "since when" is a
    `body.rest` row's stamp and never `mind.rest_beats`' `at`, which moves on
    every look;
  * the mute's history is the five kinds of row the REAL `MuteSwitch` and
    `GestureRecogniser` leave, each a sentence, and "who set it" is the row
    beside the state's own last write;
  * THE COUNTDOWN IS `presence.due_leave`'s OWN: the release the view names
    is the instant that function first answers at the mute code's cooldown; a
    return inside the wait cancels it; none runs when the mute is off, when
    he has not left since it was set, or when the one who left is not him;
  * every bad parameter is a 400, the row caps hold, the routes shed, and
    nothing is written.

The arms that take `client` go through the route.
"""

from __future__ import annotations

import dataclasses
import datetime as _dt
import json
import re
import time
from pathlib import Path
from typing import Any

import pytest
from brain.console import ledger_views, rest_views, social_views
from brain.console.errors import ConsoleError

from . import test_console_api as _console_api
from .test_console_api import auth
from .test_console_social import BAD

#: 838: THIS MODULE OWNS THE CONSOLE FIXTURES IT USES. A module-level fixture is
#: bound to its module; `tests/contract/conftest.py`'s re-exports were bound to a
#: Dir node that a root-level `tests/` path in the same run replaces, and then
#: they were "not found" (tests/test_838_collection_order_owns_its_fixtures.py).
store = _console_api.store
seeded = _console_api.seeded
hub = _console_api.hub
systemctl = _console_api.systemctl
app = _console_api.app
client = _console_api.client

REPO_ROOT = Path(__file__).resolve().parents[2]
CONTRACT = REPO_ROOT / "docs" / "contracts" / "console-api.md"

WRITER = "test-649-s5"
ROUTES = ("/api/body/rest", "/api/body/mute")
HOUR = 3600.0


def _stamp(at: float) -> str:
    """The store's own stamp for an epoch (`brain.store.store.utcnow`'s shape)."""
    return (_dt.datetime.fromtimestamp(at, _dt.UTC)
            .isoformat(timespec="milliseconds").replace("+00:00", "Z"))


class StoreClock:
    """THE STORE'S CLOCK, MOVED BY HAND. Every row is stamped by the store at
    its append, so a day of rows is written by moving that clock; the arm's
    `now` is the same clock, and no arm names a date or an hour."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch, at: float) -> None:
        from brain.store import store as store_mod

        self.at = float(at)
        monkeypatch.setattr(store_mod, "utcnow", lambda: _stamp(self.at))

    def set(self, at: float) -> float:
        self.at = float(at)
        return self.at


def _led(store: Any, source: str, payload: dict[str, Any]) -> int:
    return store.append("ledger", {"source": source, "json": payload}, writer=WRITER)


def _rest_row(row_id: int, at: float, *, resting: bool, sleep: float | None = 0.0,
              reason: str = "cadence", need: float = 0.5) -> dict[str, Any]:
    """One `body.rest` ledger row as the store hands it back, in the keys
    `RestWatcher._write_row` writes (held to that writer by the arm below)."""
    return {"id": row_id, "ts": _stamp(at), "source": rest_views.REST_SOURCE,
            "json": {"event": rest_views.REST_EVENT, "session_id": "reachy", "reason": reason,
                     "w": 0.1 if resting else 0.9, "depth": 1.0 if resting else 0.0,
                     "resting": resting, "quiet": resting, "sent": False, "tau_s": 3600.0,
                     "mode": "enforce", "tau_mult": 1.0, "wake_ceiling": 1.0,
                     "need": need, "sleep": sleep}}


# ---- the names --------------------------------------------------------------


def test_every_name_a_view_reads_is_its_writers_own() -> None:
    """THE PLAN'S NAMES WERE LEADS. Each state key, source and event is held
    equal to the constant of the module that writes it, and each event is a
    name `/api/ledger` would take."""
    from brain.body import mute, rest_watch, telemetry
    from brain.console import api as apimod
    from brain.mind_loop import loop
    from brain.turn import gates

    from brain import row_keys
    from mind import residents

    assert rest_views.REST_STATE == gates.REST_STATE_KEY == residents.REST_ROW
    assert rest_views.BEATS_STATE == residents.REST_STATE
    assert (rest_views.REST_SOURCE, rest_views.REST_EVENT) == (
        rest_watch.LEDGER_SOURCE, row_keys.BODY_REST_EVENT)
    assert (rest_views.BEAT_SOURCE, rest_views.BEAT_EVENT) == (
        residents.MEMORY_SOURCE, residents.MOMENT_EVENT)
    #: The beat's mark is the `source` the job hands `admit_moment`.
    beats = (REPO_ROOT / "mind/src/mind/residents.py").read_text(encoding="utf-8")
    job = beats.split("\ndef rest_beats(", 1)[1].split("\n\n\n", 1)[0]
    assert f'admit_moment(store, prose, now=now, source="{rest_views.BEAT_MARK}")' in job
    assert 'reason = str(payload.get("cause") or payload.get("reason") or "")' in job
    assert 'prose = f"{prose} ({reason})"' in job
    #: The row is rewritten on every run, whatever it found: its `at` is when
    #: the job last looked.
    assert ('    write_state(\n        store, REST_STATE, {"resting": resting, "ts": now, '
            '"at": iso(now)}, writer=WRITER\n    )\n    return out') in job

    assert rest_views.MUTE_STATE == mute.MUTE_STATE_KEY
    assert rest_views.MUTE_SOURCE == telemetry.LEDGER_SOURCE
    assert rest_views.MUTE_EVENTS == (
        row_keys.BODY_MUTE_RELEASED_EVENT, row_keys.BODY_MUTE_BY_VOICE_EVENT,
        row_keys.BODY_MUTE_TAKEN_BACK_EVENT, row_keys.BODY_GESTURE_EVENT)
    assert set(rest_views.MUTE_COUNTED) < set(rest_views.MUTE_EVENTS)
    assert rest_views.CONSOLE_SOURCE == apimod.LEDGER_SOURCE
    source = (REPO_ROOT / "brain/src/brain/console/api.py").read_text(encoding="utf-8")
    assert (f'ledger=lambda act, payload: api.ledger(request, "{rest_views.CONSOLE_EVENT}", '
            "payload),") in source
    assert (rest_views.BY_CONSOLE, rest_views.BY_GESTURE, rest_views.BY_LEAVE,
            rest_views.BY_VOICE) == (mute.SOURCE_CONSOLE, mute.SOURCE_GESTURE,
                                     mute.SOURCE_LEAVE, mute.SOURCE_VOICE)
    assert set(rest_views.BY_WORDS) == set(mute.MUTE_SOURCES)
    assert rest_views.RELEASE_JOB == loop.RESIDENTS_JOB
    tick = (REPO_ROOT / "brain/src/brain/mind_loop/loop.py").read_text(encoding="utf-8")
    assert "await asyncio.to_thread(self._leave_release, now)" in tick.split(
        "    async def tick_residents(self)", 1)[1].split("\n    async def ", 1)[0]
    #: The causes the page puts into words are the rest gate's own.
    for word in (gates.REST_CAUSE_DECAY, gates.REST_CAUSE_RESTED, *gates.WAKE_TRIGGERS):
        assert word in rest_views.REST_WORDS, word
    for source_name, events in ((rest_views.REST_SOURCE, (rest_views.REST_EVENT,)),
                                (rest_views.MUTE_SOURCE, rest_views.MUTE_EVENTS),
                                (rest_views.BEAT_SOURCE, (rest_views.BEAT_EVENT,)),
                                (rest_views.CONSOLE_SOURCE, (rest_views.CONSOLE_EVENT,))):
        ask = ledger_views.parse({"source": source_name, "event": ",".join(events)})
        assert ask.events == tuple(events)


# ---- rest: the ribbon, from the writers' own rows ----------------------------


def _a_doze(store: Any, clock: StoreClock, start: float) -> tuple[Any, float]:
    """A REAL `RestScalar` under a REAL `RestWatcher`, with the mind's own
    `rest_beats` job looking at every tick, run from `start` until the scalar
    has dozed off by itself and surfaced by itself. Returns the scalar and the
    wall instant the run ended at."""
    from brain.body.rest_watch import LEDGER_SOURCE, RestWatcher
    from brain.body.rest_watch import WRITER as REST_WRITER
    from brain.turn import ManualClock
    from brain.turn.gates import MODE_ENFORCE, GateConfig, RestScalar

    from mind import residents

    mono = ManualClock(1_000.0)
    #: Noon by the scalar's own injected hour: outside the quiet hours, so a
    #: full sleep need is spent in the day's thirty minutes. Tau is five
    #: minutes so the decay takes ten, not two hours.
    scalar = RestScalar(dataclasses.replace(GateConfig(), rest_mode=MODE_ENFORCE,
                                            rest_tau_min=5.0),
                        mono, localtime=lambda: time.gmtime(12 * 3600))
    watcher = RestWatcher(
        scalar, push=lambda frame, session=None: 1, store=store, session_id="reachy",
        ledger=lambda row: store.append("ledger", {"source": LEDGER_SOURCE, "json": row},
                                        writer=REST_WRITER),
        clock=mono)
    wall = start
    seen: list[bool] = []
    woke_at: float | None = None
    for _ in range(400):
        clock.set(wall)
        watcher.tick()
        residents.rest_beats(store, wall)
        if not seen or seen[-1] is not scalar.resting:
            seen.append(scalar.resting)
            if seen == [False, True, False]:
                woke_at = wall
        #: Awake, dozing, awake again, and five minutes into being awake.
        if woke_at is not None and wall - woke_at >= 300.0:
            break
        mono.advance(watcher.period_s)
        wall += watcher.period_s
    assert seen == [False, True, False], f"the scalar went {seen}"
    assert watcher.errors == 0, watcher.last_error
    return scalar, wall


def test_the_ribbon_is_read_from_rows_the_rest_watcher_and_the_beats_wrote(
        store: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    """THROUGH THE WRITERS. The scalar decays into a doze and, its sleep need
    spent, surfaces by itself (brief 637); the watcher writes its rows and
    the mind's job its beats. The view reads awake, dozing, awake; names
    `decay` and `rested` as the causes from the beats; and says since when."""
    from brain.body import rest_watch
    from brain.turn import gates

    base = time.time()
    clock = StoreClock(monkeypatch, base - 2 * HOUR)
    scalar, now = _a_doze(store, clock, base - 2 * HOUR)
    clock.set(now)
    got = rest_views.rest(store, now=now)

    states = [s["state"] for s in got["ribbon"]["stretches"]]
    assert states == [rest_views.UNREAD, rest_views.AWAKE, rest_views.DOZING, rest_views.AWAKE]
    unread, awake, dozed, up = got["ribbon"]["stretches"]
    #: Before the watcher's first row nothing is known, and it is not "awake".
    assert unread["from_ts"] == got["ribbon"]["from_ts"] and unread["cause"] is None
    #: A full need by day is a thirty-minute doze, to a tick either side.
    spend = gates.REST_NEED_SPEND_MIN * 60.0
    assert abs(dozed["s"] - spend) <= 3 * rest_watch.WATCH_PERIOD_S, dozed
    assert (dozed["cause"], dozed["cause_from"]) == (gates.REST_CAUSE_DECAY, "rest beat")
    assert (up["cause"], up["cause_from"]) == (gates.REST_CAUSE_RESTED, "rest beat")
    assert up["open"] is True and dozed["open"] is False and awake["cause"] is None
    assert sum(s["s"] for s in got["ribbon"]["stretches"]) == pytest.approx(
        rest_views.RIBBON_HOURS * HOUR, abs=1.0)
    assert got["ribbon"]["totals_s"][rest_views.DOZING] == dozed["s"]
    assert got["ribbon"]["totals_s"][rest_views.ASLEEP] == 0.0, "a day's doze is never deep"

    #: Each change is a sentence, newest first, from closed words.
    woke, fell = got["changes"]
    assert (woke["from"], woke["to"], woke["cause"]) == ("dozing", "awake", "rested")
    assert woke["sentence"].startswith(
        f"Woke from a doze after {gates.REST_NEED_SPEND_MIN:.0f} min dozing: ")
    assert woke["sentence"].endswith(rest_views.REST_WORDS["rested"])
    assert (fell["from"], fell["to"], fell["cause"]) == ("awake", "dozing", "decay")
    assert fell["sentence"].startswith("Fell into a doze after ")
    assert got["changes_n"] == 2

    #: NOW, from the gate's own row, and SINCE WHEN from the ribbon's row.
    assert got["now"]["state"] == rest_views.AWAKE and got["now"]["resting"] is False
    assert got["now"]["cause"] == "rested" == scalar.flip_cause
    assert got["now"]["cause_words"] == rest_views.REST_WORDS["rested"]
    assert got["now"]["since_ts"] == up["from_ts"] and got["now"]["since_at_least"] is False
    assert got["now"]["since_age_s"] == pytest.approx(up["s"], abs=0.5)
    assert got["now"]["need"] == pytest.approx(scalar.need, abs=1e-3)
    #: The need over the day: full before the doze, spent at the end of it.
    values = [point["v"] for point in got["need"]["points"]]
    assert values[0] == pytest.approx(1.0, abs=0.01) and min(values) < 0.1
    assert got["absent"] == {}, got["absent"]
    #: The watcher's row carries every key the view reads off it.
    row = store.query("ledger", where={"source": "gateway", "event": "body.rest"},
                      order="id desc", limit=1)[0]["json"]
    assert {"resting", "sleep", "need", "reason"} <= set(row)
    assert set(_rest_row(1, now, resting=True)["json"]) == set(row)


def test_since_when_is_never_the_rest_beats_own_stamp(
        store: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    """THE PLAN'S LEAD, AND IT IS WRONG. `mind.rest_beats` is rewritten on
    every run of its ten-second job, so its `at` is when the job last looked.
    The overview has served it as `quiet.resting_at`; this view does not use
    it for since-when, and says how old the look is under its own name."""
    from mind import residents

    base = time.time()
    clock = StoreClock(monkeypatch, base - 2 * HOUR)
    _scalar, now = _a_doze(store, clock, base - 2 * HOUR)
    for later in (now + 10.0, now + 20.0):
        clock.set(later)
        residents.rest_beats(store, later)
    got = rest_views.rest(store, now=now + 20.0)
    assert got["beats"]["looked_age_s"] == pytest.approx(0.0, abs=0.5)
    assert got["now"]["since_age_s"] > 250.0, "since-when followed the job's last look"
    assert got["beats"]["found"] == 2 and got["beats"]["scan"]["capped"] is False


def test_a_change_is_two_rows_disagreeing_never_a_rows_reason() -> None:
    """THE DAY RIBBON'S STRETCHES FROM SEEDED TRANSITIONS, as a pure function
    over rows in the watcher's shape. Awake, a doze, the night's sleep, awake
    again; a row written at a restart says `resting` as its reason and
    changes nothing; a silence longer than the gap is a stretch of its own."""
    now = time.time()
    start = now - 24 * HOUR
    gap = 620.0
    at = lambda hours: start + hours * HOUR  # noqa: E731
    rows = [_rest_row(1, at(-0.05), resting=False),                 # before the window
            _rest_row(2, at(0.05), resting=False),
            _rest_row(3, at(0.1), resting=False),
            _rest_row(4, at(0.2), resting=True, sleep=0.1, reason="resting"),
            #: A brain restarted mid-doze: the watcher's first row says
            #: `resting`, and nothing changed.
            _rest_row(5, at(0.3), resting=True, sleep=0.2, reason="resting"),
            _rest_row(6, at(0.4), resting=True, sleep=0.5),         # deep: the night's sleep
            _rest_row(7, at(0.5), resting=True, sleep=0.6),
            _rest_row(8, at(0.6), resting=False, reason="resting"),
            _rest_row(9, at(0.7), resting=False),
            #: ... and nothing for ten hours, then rows again to now.
            _rest_row(10, at(10.6), resting=False),
            _rest_row(11, now - 60.0, resting=False)]
    #: Holes inside a stretch are filled so only the two named gaps are gaps.
    filled = list(rows)
    t = at(10.6)
    while t < now - 60.0:
        t += 300.0
        filled.append(_rest_row(100 + len(filled), t, resting=False))
    cuts = rest_views.stretches(list(reversed(filled)), start=start, now=now, gap_s=gap)
    assert [c["state"] for c in cuts] == [
        "awake", "dozing", "asleep", "awake", "unread", "awake"]
    assert cuts[0]["from"] == start and cuts[0]["opened"] is False, "the row before opened it"
    assert cuts[1]["from"] == pytest.approx(at(0.2)) and cuts[1]["row_id"] == 4
    assert cuts[2]["from"] == pytest.approx(at(0.4)) and cuts[3]["from"] == pytest.approx(at(0.6))
    #: The awake stretch ends at its LAST ROW, and the silence is its own.
    assert cuts[3]["to"] == pytest.approx(at(0.7))
    assert cuts[4]["state"] == "unread" and cuts[4]["to"] == pytest.approx(at(10.6))
    assert cuts[-1].get("open") is True and cuts[-1]["to"] == now
    assert sum(c["to"] - c["from"] for c in cuts) == pytest.approx(24 * HOUR)
    #: Every stretch joins the next: no instant is in two, none in neither.
    for one, two in zip(cuts, cuts[1:], strict=False):
        assert one["to"] == two["from"]
    #: No row since the last gap: the ribbon ends unread, not "awake to now".
    late = rest_views.stretches(rows[:9], start=start, now=now, gap_s=gap)
    assert late[-1]["state"] == "unread" and late[-1]["to"] == now
    assert not any(c.get("open") for c in late)
    assert rest_views.stretches([], start=start, now=now, gap_s=gap) == []
    #: A row from before brief 637 cannot tell a doze from sleep, and says so.
    old = rest_views.stretches([_rest_row(1, now - 100, resting=True, sleep=None)],
                               start=start, now=now, gap_s=gap)
    assert old[-1]["state"] == rest_views.RESTING


def test_the_states_are_the_rest_gates_own_line() -> None:
    """Dozing against asleep is the gate's `REST_DEEP_AT` through the
    overview's one reader of it; a moment that is not a rest beat is not one."""
    from brain.turn import gates

    from mind import residents

    deep = gates.REST_DEEP_AT
    assert rest_views.state_of({"resting": False, "sleep": 0.9}) == "awake"
    assert rest_views.state_of({"resting": True, "sleep": deep}) == "asleep"
    assert rest_views.state_of({"resting": True, "sleep": deep - 0.01}) == "dozing"
    assert rest_views.state_of({"resting": True}) == "resting"
    assert rest_views.state_of({"depth": 1.0}) is None
    assert rest_views.beat_of({"source": "rest", "moment": residents.DOZE_TEXT + " (decay)"}) == (
        True, "decay")
    assert rest_views.beat_of({"source": "rest", "moment": residents.WAKE_TEXT}) == (False, None)
    assert rest_views.beat_of(
        {"source": "rest", "moment": residents.WAKE_TEXT + " (self-doze:doze)"}) == (
        False, "self-doze:doze")
    #: His own moment in the same words is not a beat, nor is another's text.
    assert rest_views.beat_of({"source": "tool", "moment": residents.DOZE_TEXT}) is None
    assert rest_views.beat_of({"source": "rest", "moment": "something else"}) is None
    #: A cause that is not a word of the code's is not carried into a sentence.
    assert rest_views.beat_of(
        {"source": "rest", "moment": residents.WAKE_TEXT + " (he said wake up now)"}) == (
        False, None)
    #: A cause is the beat that went the SAME WAY and stands nearest, and no
    #: beat within the match window is no cause: a wake's beat beside a doze's
    #: row does not explain the doze.
    beats = [{"at": 995.0, "resting": False, "cause": "name"},
             {"at": 1030.0, "resting": True, "cause": "decay"},
             {"at": 1005.0, "resting": True, "cause": "self-doze:doze"}]
    assert rest_views._cause_for(1000.0, True, beats) == "self-doze:doze"
    assert rest_views._cause_for(1000.0, False, beats) == "name"
    assert rest_views._cause_for(1000.0 + rest_views.BEAT_MATCH_S + 40.0, True, beats) is None
    assert rest_views._cause_for(1000.0, True, []) is None
    assert rest_views.rest_sentence("asleep", "awake", "name", 7200.0) == (
        "Woke from sleep after 2.0 h asleep: it heard its name")
    assert rest_views.rest_sentence("dozing", "asleep", None, 600.0) == (
        "Sank from a doze into sleep after 10 min dozing")
    assert rest_views.rest_sentence("unread", "dozing", "an-unknown-word", None) == (
        "Fell into a doze: an-unknown-word")


def test_the_ribbons_read_is_capped_and_says_so(
        store: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    """More rows in the day than the read takes: the ribbon starts at the
    oldest row read, and the answer names the cap that stopped it."""
    base = time.time()
    clock = StoreClock(monkeypatch, base)
    for index in range(12):
        clock.set(base - (12 - index) * 300.0)
        _led(store, "gateway", _rest_row(0, clock.at, resting=False)["json"])
    monkeypatch.setattr(rest_views, "RIBBON_ROWS", 5)
    got = rest_views.rest(store, now=base)
    assert got["ribbon"]["rows"] == 5
    assert got["ribbon"]["scan"] == {"name": "RIBBON_ROWS", "value": 5, "scanned": 5,
                                     "capped": True}
    assert "ribbon.scan" in got["absent"]
    assert got["ribbon"]["stretches"][0]["state"] == rest_views.UNREAD
    monkeypatch.undo()
    assert rest_views.RIBBON_ROWS >= 2 * 24 * 12, "under two rows a cadence for a day"
    assert rest_views.BEAT_SCAN <= ledger_views.COUNT_SCAN


# ---- the mute: its history ---------------------------------------------------


def _switch(store: Any, *, console: bool) -> Any:
    """The REAL `MuteSwitch` over the store, with the console's own ledger
    line (`ConsoleAPI.ledger`'s row: `event`, `remote`, `path`, the payload)
    or, as the double tap and the leave hold it, with none."""
    from brain.body.mute import MuteSwitch
    from brain.body.telemetry import WRITER as TELEMETRY_WRITER
    from brain.console.api import WRITER as CONSOLE_WRITER

    def line(_action: str, payload: dict[str, Any]) -> None:
        store.append("ledger", {"source": "console", "json": {
            "event": "robot_action", "remote": "127.0.0.1", "path": "/api/robot/mute",
            **payload}}, writer=CONSOLE_WRITER)

    return MuteSwitch(store, broadcast=lambda frame, session=None: 1,
                      writer=CONSOLE_WRITER if console else TELEMETRY_WRITER,
                      ledger=line if console else None)


def _leave(store: Any, *, who: str | None = "Ryan", key: str = "id:Ryan",
           stayed: float = 90.0) -> tuple[dict[str, Any], int, float]:
    """One `person.leave` row as `perception/room.py:_ledger_event` writes it.
    Returns `(the payload, its ledger id, its store stamp)`."""
    from brain.row_keys import PERSON_LEAVE

    payload = {"event": PERSON_LEAVE, "at": "", "key": key, "identity": who, "pid": None,
               "present_s": stayed}
    row_id = _led(store, "perception", payload)
    (row,) = store.query("ledger", where={"id": row_id}, limit=1)
    return payload, row_id, ledger_views._epoch(row["ts"])


def _double_tap(store: Any, switch: Any, at: float) -> None:
    """Two knocks through the REAL `GestureRecogniser`, which toggles the
    switch and writes its own `body.gesture` row."""
    from brain.body.gesture import GESTURE_SENSOR, GestureRecogniser
    from brain.body.telemetry import LEDGER_SOURCE
    from brain.body.telemetry import WRITER as TELEMETRY_WRITER

    taps = GestureRecogniser(switch, ledger=lambda row: store.append(
        "ledger", {"source": LEDGER_SOURCE, "json": dict(row)}, writer=TELEMETRY_WRITER))
    taps.note_connect("reachy", now=at - 600.0)
    fired = False
    for offset, touched in ((0.0, True), (0.08, False), (0.5, True), (0.58, False)):
        tap = taps.touch({"sensor": GESTURE_SENSOR, "touched": touched, "held_ms": 80},
                         session_id="reachy", now=at + offset)
        fired = fired or tap.fired
    assert fired, "the two knocks did not fire the gesture"


def _a_day_of_mutes(store: Any, clock: StoreClock, t0: float) -> dict[str, float]:
    """Each of the five askers once, through the code that asks: the console
    mutes; he leaves and the leave releases it; two knocks mute; the console
    unmutes; his voice mutes; his next words take a second request back."""
    console, quiet = _switch(store, console=True), _switch(store, console=False)
    at: dict[str, float] = {}
    at["console_mute"] = clock.set(t0)
    console.set(True, source="console")
    clock.set(t0 + 100)
    leave, row_id, stamp = _leave(store)
    at["released"] = clock.set(t0 + 700)
    assert quiet.release_on_leave(leave, row_id=row_id, ts=stamp, gone_s=600.0) is not None
    at["knocks"] = clock.set(t0 + 800)
    _double_tap(store, quiet, 5_000.0)
    at["console_unmute"] = clock.set(t0 + 900)
    console.set(False, source="console")
    at["voice"] = clock.set(t0 + 1000)
    cause = {"event": "turn", "run_id": "run-9", "who": "speaker_0", "phrase_index": 1,
             "chars": 13, "at": _stamp(t0 + 995)}
    quiet.mute_by_voice({**cause, "ack": "heard", "ack_end": "drained"})
    at["taken_back"] = clock.set(t0 + 1100)
    quiet.mute_taken_back({**cause, "ack": "cut", "ack_end": "barge_in",
                           "taken_back_by": {"run_id": "run-10", "phrase_index": 0,
                                             "chars": 9, "at": _stamp(t0 + 1099)}})
    return at


def test_each_mute_and_release_is_a_sentence_from_the_row_its_asker_wrote(
        store: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    """THROUGH THE WRITERS: the real `MuteSwitch` and the real double-tap
    recogniser. Six rows, newest first, each naming who and what the mute
    became; who set the mute NOW is the row beside the state's last write."""
    t0 = time.time() - HOUR
    clock = StoreClock(monkeypatch, t0)
    at = _a_day_of_mutes(store, clock, t0)
    now = clock.set(t0 + 1200)
    got = rest_views.mute(store, now=now)

    assert got["muted"] is True
    assert got["since_ts"] == _stamp(at["voice"]) and got["since_age_s"] == pytest.approx(200.0)
    assert got["set_by"]["by"] == "voice" and got["set_by"]["ts"] == _stamp(at["voice"])
    assert got["set_by"]["words"] == rest_views.BY_WORDS["voice"]
    told = [(e["by"], e["action"], e["muted"], e["sentence"]) for e in got["history"]]
    assert told == [
        ("voice", "taken_back", True,
         "A “mute yourself” was taken back by what he said next (its acknowledgement was "
         "cut off); the mute stayed on"),
        ("voice", "mute", True,
         "Muted by voice: he said to mute itself (its acknowledgement was heard out)"),
        ("console", "unmute", False, "Unmuted from the console"),
        ("gesture", "toggle", True, "Muted by two knocks on its head"),
        ("leave", "unmute", False, "Unmuted by his leaving: he had been out of view 10 min"),
        ("console", "mute", True, "Muted from the console"),
    ]
    assert [e["set"] for e in got["history"]] == [False, True, True, True, True, True]
    assert [e["ts"] for e in got["history"]] == [_stamp(at[k]) for k in (
        "taken_back", "voice", "console_unmute", "knocks", "released", "console_mute")]
    #: Today's counts are of the rows whose own stamp is today's.
    today = _stamp(now)[:10]
    mine = [e for e in got["history"] if e["ts"][:10] == today and e["set"]]
    assert got["summary"]["mutes_today"] == sum(1 for e in mine if e["muted"])
    assert got["summary"]["unmutes_today"] == sum(1 for e in mine if not e["muted"])
    assert got["summary"]["last_change_age_s"] == pytest.approx(100.0)
    assert got["counts"]["events"]["body.mute_released"]["total"] == 1
    #: No word he said is on the route: a row's cause carries lengths and ids.
    body = json.dumps(got)
    assert "speaker_0" not in body and '"chars"' not in body
    #: A volume or a beeps row shares the console's event and is not a mute;
    #: a tap the warm-up suppressed did not move it.
    _led(store, "console", {"event": "robot_action", "action": "beeps", "enabled": False})
    _led(store, "gateway", {"event": "body.gesture", "fired": False, "suppressed": "warmup",
                            "muted": None})
    again = rest_views.mute(store, now=now)
    assert [e["id"] for e in again["history"]] == [e["id"] for e in got["history"]]
    #: The page's `limit` bounds the list, newest kept.
    short = rest_views.mute(store, now=now, limit=2)["history"]
    assert [e["action"] for e in short] == ["taken_back", "mute"]


def test_who_set_it_is_only_said_when_a_row_stands_beside_the_write(
        store: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    """A mute set by a writer that leaves no row (or longer ago than the rows
    read) is "not known", never the newest row that happens to agree."""
    t0 = time.time() - HOUR
    clock = StoreClock(monkeypatch, t0)
    _switch(store, console=True).set(True, source="console")
    assert rest_views.mute(store, now=t0 + 5)["set_by"]["by"] == "console"
    #: The same value written again an hour's half later, with no ledger line.
    clock.set(t0 + 1800)
    _switch(store, console=False).set(True, source="gesture")
    got = rest_views.mute(store, now=t0 + 1805)
    assert got["muted"] is True and got["set_by"] is None
    assert "no history row stands beside" in got["absent"]["set_by"]
    assert got["since_ts"] == _stamp(t0 + 1800)


# ---- the mute: the countdown -------------------------------------------------


def test_the_countdown_is_the_mute_codes_own_derivation(
        store: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    """THE RELEASE THE VIEW NAMES IS WHERE `presence.due_leave` FIRST ANSWERS
    at the mute code's own cooldown, on the same rows: not a second before,
    and from that instant on. The view holds no copy of the rule."""
    from brain.body.mute import MUTE_LEAVE_COOLDOWN_S
    from brain.mind_loop import presence

    t0 = time.time() - HOUR
    clock = StoreClock(monkeypatch, t0)
    _switch(store, console=True).set(True, source="console")
    clock.set(t0 + 60)
    _payload, row_id, left_at = _leave(store)
    assert left_at == pytest.approx(t0 + 60, abs=0.001)

    now = t0 + 260.0
    got = rest_views.mute(store, now=now)
    wait = got["release"]
    assert wait is not None and wait["due"] is False
    assert wait["leave_row"] == row_id and wait["leave_ts"] == _stamp(left_at)
    assert wait["gone_s"] == pytest.approx(200.0, abs=0.01)
    assert wait["after_s"] == MUTE_LEAVE_COOLDOWN_S == got["cooldown_s"]
    assert wait["left_s"] == pytest.approx(MUTE_LEAVE_COOLDOWN_S - 200.0, abs=0.01)
    assert wait["released_by"] == rest_views.RELEASE_JOB and wait["who"] == "id:Ryan"
    assert "release" not in got["absent"]
    #: THE EQUALITY: the instant named is the instant the code's own rule
    #: turns, asked of the code.
    release_at = ledger_views._epoch(wait["release_ts"])
    assert release_at == pytest.approx(now + wait["left_s"], abs=0.01)
    ask = lambda at: presence.due_leave(  # noqa: E731
        store, now=at, after_s=MUTE_LEAVE_COOLDOWN_S)
    assert ask(release_at - 0.5) is None, "the code would not release yet"
    due = ask(release_at + 0.001)
    assert due is not None and due[0].row_id == row_id
    assert due[1] == pytest.approx(MUTE_LEAVE_COOLDOWN_S, abs=0.01)
    #: Past the wait it is due (the mind's next tick takes it off), never
    #: a negative time.
    late = rest_views.mute(store, now=release_at + 30.0)["release"]
    assert late["due"] is True and late["left_s"] == 0.0
    assert late["gone_s"] == pytest.approx(MUTE_LEAVE_COOLDOWN_S + 30.0, abs=0.01)
    #: And the view's module spells no rule of its own.
    code = (REPO_ROOT / "brain/src/brain/console/rest_views.py").read_text(encoding="utf-8")
    body = code.split("\ndef release(", 1)[1].split("\ndef mute(", 1)[0]
    assert "presence.due_leave(store, now=now, after_s=0.0)" in body
    assert "MUTE_LEAVE_COOLDOWN_S" in body
    assert not re.search(r"\b600(\.0)?\b", code), "the view spells the cooldown itself"
    for own in ("person.leave", "person.enter", "identity_resolved", "PRIMARY"):
        assert own not in body, f"the view re-derives the release ({own})"


def test_a_return_inside_the_ten_minutes_cancels_the_countdown(
        store: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    """His `person.enter` since his last leave: no countdown, and the reason
    says so. His next leave starts a fresh one from its own stamp."""
    from brain.body.mute import MUTE_LEAVE_COOLDOWN_S
    from brain.mind_loop import presence
    from brain.row_keys import PERSON_ENTER

    t0 = time.time() - HOUR
    clock = StoreClock(monkeypatch, t0)
    _switch(store, console=True).set(True, source="console")
    clock.set(t0 + 60)
    _leave(store)
    assert rest_views.mute(store, now=t0 + 200)["release"] is not None
    clock.set(t0 + 300)
    _led(store, "perception", {"event": PERSON_ENTER, "at": "", "key": "id:Ryan",
                               "identity": "Ryan", "pid": None})
    got = rest_views.mute(store, now=t0 + 400)
    assert got["muted"] is True and got["release"] is None
    assert "he has come back" in got["absent"]["release"]
    assert f"{MUTE_LEAVE_COOLDOWN_S:g} s" in got["absent"]["release"]
    #: The code agrees, however long after: that leave will never release.
    assert presence.due_leave(store, now=t0 + 5000, after_s=MUTE_LEAVE_COOLDOWN_S) is None
    clock.set(t0 + 500)
    _payload, row_id, left_at = _leave(store)
    fresh = rest_views.mute(store, now=t0 + 560)["release"]
    assert fresh["leave_row"] == row_id
    assert fresh["left_s"] == pytest.approx(MUTE_LEAVE_COOLDOWN_S - 60.0, abs=0.01)
    assert fresh["release_ts"] == _stamp(left_at + MUTE_LEAVE_COOLDOWN_S)


def test_no_countdown_when_not_muted_or_when_he_is_in_view(
        store: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    """Not muted; muted with no leave of his since; muted AFTER he left (it
    waits for his next leave); and a leave that is not his. None counts down,
    and each says why in the one place a reader looks."""
    t0 = time.time() - HOUR
    clock = StoreClock(monkeypatch, t0)
    #: Never set: no row, which the robot reads as hearing.
    got = rest_views.mute(store, now=t0)
    assert got["muted"] is None and got["release"] is None and got["set_by"] is None
    assert "no row yet" in got["absent"]["muted"] and "no row yet" in got["absent"]["release"]
    console = _switch(store, console=True)
    #: He left while it was NOT muted, and it was muted after: he was already
    #: gone when it was set, so nothing counts down.
    _leave(store)
    clock.set(t0 + 30)
    console.set(True, source="console")
    got = rest_views.mute(store, now=t0 + 400)
    assert got["muted"] is True and got["release"] is None
    assert "has not left since the mute was set" in got["absent"]["release"]
    #: Someone else leaves: a stranger's key, and a named other.
    clock.set(t0 + 60)
    _leave(store, who=None, key="anon:4f1c22")
    _leave(store, who="Allison", key="id:Allison")
    assert rest_views.mute(store, now=t0 + 400)["release"] is None
    #: Unmuted: nothing to release, though he has left since.
    clock.set(t0 + 90)
    _leave(store)
    assert rest_views.mute(store, now=t0 + 100)["release"] is not None
    clock.set(t0 + 120)
    console.set(False, source="console")
    got = rest_views.mute(store, now=t0 + 400)
    assert got["muted"] is False and got["release"] is None
    assert got["absent"]["release"] == "the mute is off, so there is nothing to release"


# ---- an empty store, the boundary, the caps, the routes ----------------------


def test_an_empty_store_answers_both_views_and_says_what_is_missing(store: Any) -> None:
    """Nothing written yet is not a fault and is not "awake" or "hearing"."""
    now = time.time()
    rest = rest_views.rest(store, now=now)
    assert rest["now"] is None and "has no row yet" in rest["absent"]["now"]
    assert rest["ribbon"]["stretches"] == [] and "no `body.rest` row" in rest["absent"]["ribbon"]
    assert rest["changes"] == [] and rest["need"]["points"] == [] and rest["beats"] is None
    assert set(rest["ribbon"]["totals_s"].values()) == {0.0}
    mute = rest_views.mute(store, now=now)
    assert mute["muted"] is None and mute["since_ts"] is None and mute["history"] == []
    assert mute["summary"] == {"mutes_today": 0, "unmutes_today": 0, "last_change_age_s": None}
    assert mute["cooldown_s"] > 0


def test_the_parameters_are_the_social_views_and_refused_the_same() -> None:
    """VALIDATED AT THE BOUNDARY (CLAUDE.md): both routes take `limit` and
    `days` through the one parser slice 4's take, which is handed no store."""
    source = (REPO_ROOT / "brain/src/brain/console/api.py").read_text(encoding="utf-8")
    for name in ("rest_views.rest", "rest_views.mute"):
        assert f"return await _social_view(request, {name})" in source, name
    helper = source.split("    async def _social_view(", 1)[1].split("\n    @router", 1)[0]
    assert helper.index("social_views.parse(request.query_params)") < helper.index(
        "asyncio.to_thread(view, api.store")
    for params, word in BAD:
        with pytest.raises(ConsoleError) as refused:
            social_views.parse(params)
        assert refused.value.status == 400 and word in refused.value.message, params


def test_the_views_write_nothing(store: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    """Read-only: asking for the countdown asks the mind's own function,
    which reads; no ledger row and no state write comes of either view."""
    t0 = time.time() - HOUR
    clock = StoreClock(monkeypatch, t0)
    _a_day_of_mutes(store, clock, t0)
    clock.set(t0 + 1150)
    _leave(store)
    _led(store, "gateway", _rest_row(0, t0, resting=True)["json"])
    last = store.query("ledger", order="id desc", limit=1)[0]["id"]
    states = {row["key"]: row for row in store.query("state", limit=1000)}
    clock.set(t0 + 5000)
    assert rest_views.mute(store, now=t0 + 5000, limit=10, days=3)["release"]["due"] is True
    rest_views.rest(store, now=t0 + 5000, limit=10)
    assert store.query("ledger", order="id desc", limit=1)[0]["id"] == last
    assert {row["key"]: row for row in store.query("state", limit=1000)} == states
    code = (REPO_ROOT / "brain/src/brain/console/rest_views.py").read_text(encoding="utf-8")
    for write in ("store.set(", "store.append(", "write_state(", ".save(", "release_on_leave("):
        assert write not in code, f"the views call {write}"


def test_the_two_routes_answer_behind_the_token(
        client: Any, seeded: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    """Through the route: each answers its view's keys, takes `limit`, and
    asks for the token before anything else."""
    t0 = time.time() - HOUR
    clock = StoreClock(monkeypatch, t0)
    _a_day_of_mutes(seeded, clock, t0)
    _led(seeded, "gateway", _rest_row(0, t0, resting=False)["json"])
    clock.set(t0 + 1200)
    keys = {
        "/api/body/rest": ("now", "beats", "ribbon", "changes", "need", "absent"),
        "/api/body/mute": ("muted", "since_ts", "set_by", "release", "cooldown_s", "summary",
                           "history", "counts", "absent"),
    }
    assert tuple(keys) == ROUTES
    for route, wanted in keys.items():
        assert client.get(route).status_code in (401, 403), route
        response = client.get(f"{route}?limit=3&days=2", headers=auth())
        assert response.status_code == 200, (route, response.status_code)
        body = response.json()
        for key in wanted:
            assert key in body, (route, key)
        assert body["limit"] == 3
    assert len(client.get("/api/body/mute?limit=3", headers=auth()).json()["history"]) == 3


def test_the_routes_answer_400_in_the_contracts_error_shape(client: Any) -> None:
    for route in ROUTES:
        for params, word in BAD:
            query = "&".join(f"{key}={value}" for key, value in params.items())
            response = client.get(f"{route}?{query}", headers=auth())
            assert response.status_code == 400, (route, query, response.status_code)
            error = response.json()["error"]
            assert error["code"] == 400 and word in error["message"], (route, query)
        assert client.get(f"{route}?limit=0").status_code in (401, 403)


def test_the_routes_shed_rather_than_queue(
        client: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    """Each walks a day of rows, so each goes through the gate the overview
    shares and answers 503 rather than wait; released, it answers."""
    from brain.console import api as apimod

    from .test_console_ledger import ShutGate

    monkeypatch.setattr(apimod, "_overview_gate", ShutGate())
    for route in ROUTES:
        shed = client.get(route, headers=auth())
        assert shed.status_code == 503, route
        assert shed.json()["error"]["detail"]["retry_after_s"] == 1
    monkeypatch.undo()
    for route in ROUTES:
        for _ in range(2):
            assert client.get(route, headers=auth()).status_code == 200, route


def test_the_contract_carries_the_two_routes_and_their_bounds() -> None:
    """`docs/contracts/console-api.md`: the routes in its table, a section
    that names what each reads, the bounds by value and the 400."""
    text = CONTRACT.read_text(encoding="utf-8")
    for row in ("| `GET /api/body/rest?limit=` |", "| `GET /api/body/mute?limit=&days=` |"):
        assert row in text, row
    section = text.split("## Rest and sleep, and the mute (brief 649 slice 5)", 1)
    assert len(section) == 2, "the contract has no section for slice 5's rest and mute"
    body = section[1].split("\n## ", 1)[0]
    for said in ("`state.rest`", "`mind.rest_beats`", "`body.rest`", "`mark_moment`",
                 "`body.mute_released`", "`body.mute_by_voice`", "`body.mute_taken_back`",
                 "`body.gesture`", "`robot_action`", "`since_ts`", "`since_at_least`",
                 "`stretches`", "`unread`", "`cause_from`", "`sentence`", "`set_by`",
                 "`release`", "`left_s`", "`release_ts`", "`due`", "`due_leave`",
                 "`MUTE_LEAVE_COOLDOWN_S`", "`mind_residents`", "**400**", "**503**",
                 "No index and no migration"):
        assert said in body, f"the contract does not say {said}"
    for value in (rest_views.RIBBON_HOURS, social_views.ROWS_DEFAULT, social_views.ROWS_MAX):
        assert f"**{value}**" in body, value
    for scanned in (rest_views.RIBBON_ROWS, rest_views.BEAT_SCAN, rest_views.CONSOLE_SCAN,
                    rest_views.GESTURE_SCAN):
        assert f"{scanned:,}" in body, scanned
