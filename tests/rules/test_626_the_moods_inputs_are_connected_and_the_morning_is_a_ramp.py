"""Brief 626: the mood's inputs are connected, and the morning is a ramp.

Section 5.1 says arrivals, music, a curiosity resolved and a goal stepped nudge
the mood. Before 626 none did: the arrival presets had no caller, `read_inputs`
set `track=None`, and `curiosity.resolve` and `goals.archive_closed` were
called with `mood=None`. Each now reaches the mood row through the existing
hooks (`mood.nudge`, the emote) at the size the code already defines.
BRIEF 627: a nudge is the SLOW layer's, so its size is read there; the felt
mood also carries the fast layer the emote pushes (627's own tests).

And the morning: boredom and frustration are zero from 21:00 to 06:00 while
`last_engaged_at` kept ageing, so at 06:00 both jumped to 1.0 and an `angry`
episode was raised on the first tick. The idle time that feeds them now counts
waking time only: at 06:00 they resume from where the evening left them and
climb by their own ramps.

No date literal: every instant is a local time on the day of a row this test's
store stamped. The ticks are handed their `now` (the fake clock); the mood
tick's 15-minute schedule is walked, never replaced.
"""

from __future__ import annotations

import datetime as _dt
from typing import Any
from zoneinfo import ZoneInfo

import pytest
from brain.store import Store
from mind.common import DEFAULT_TZ, epoch, iso, read_state, write_state

from mind import curiosity, goals, mood, music, people

TICK_S = 900.0  # the mood tick's schedule (`jobs.yaml:35`), walked here
EXACT = 1e-9
#: BRIEF 848 (3): what three minutes of an empty room take off a soft-added arousal
#: nudge (`mood.alone_flat` lowers the baseline the saturating add reads).
ALONE_HAIR = 1e-3
PLAN = ["what it is about and the feeling", "a first draft", "a revision"]


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "bench-626.db") as handle:
        yield handle


def _day(store: Any) -> _dt.date:
    """The local day of a row the store stamped: no date literal."""
    store.append("ledger", {"source": "mood", "json": {"event": "anchor.626"}},
                 writer="test.626")
    stamp = epoch(store.query("ledger", order="id desc", limit=1)[0]["ts"])
    assert stamp is not None
    return _dt.datetime.fromtimestamp(stamp, ZoneInfo(DEFAULT_TZ)).date()


def _at(day: _dt.date, hour: int, minute: int = 0, *, days: int = 0) -> float:
    zone = ZoneInfo(DEFAULT_TZ)
    when = _dt.datetime.combine(day + _dt.timedelta(days=days), _dt.time(hour, minute), zone)
    return when.timestamp()


def _row(store: Any) -> dict[str, Any]:
    return dict(read_state(store, mood.STATE) or {})


def _room(store: Any, now: float, names: list[str]) -> None:
    """Perception's `state.room_now`, as `perception.room` writes it."""
    store.set("state", "room_now", {"json": {
        "ts": iso(now), "camera_ok": True, "people": len(names), "unknowns": 0,
        "names": list(names)}}, writer="test.626")


def _people(store: Any, warmth: float) -> None:
    write_state(store, people.STATE, {"version": people.STATE_VERSION, "people": {
        "ryan": {"display": "Ryan", "warmth": warmth}}, "forgotten": {}},
        writer="test.626")


# --------------------------------------------------------------- the arrival


@pytest.mark.parametrize(("warmth", "preset"), [
    (0.1, "arrival"), (0.9, "arrival_warm"), (-0.5, "arrival_cool"), (None, "unknown")])
def test_AN_ARRIVAL_MOVES_THE_MOOD_BY_ITS_PRESET(tmp_path, warmth, preset):
    """Rules 26-27: a known face arriving nudges by the preset its warmth picks
    and raises the episode it pairs with. Read through the tick's own reader
    (`room_now`, `mind.people`), against a twin store where nobody comes.

    A name with no person record is rule 27's `unknown` (0, 0.15), surprised.

    MUTATION IT REDS ON: drop the arrival branch from `tick`; or select the
    preset without the person's warmth (every arrival reads `unknown`)."""
    moved: dict[str, dict[str, Any]] = {}
    for arm, arrives in (("came", True), ("twin", False)):
        with Store.open(tmp_path / f"{arm}.db") as handle:
            day = _day(handle)
            t0 = _at(day, 14)
            if warmth is not None:
                _people(handle, warmth)
            _room(handle, t0, [])
            mood.tick(handle, t0)
            _room(handle, t0 + 60.0, ["ryan"] if arrives else [])
            moved[arm] = mood.tick(handle, t0 + 60.0)
    dv, da = mood.PRESET_NUDGES[preset]
    came, twin = moved["came"], moved["twin"]
    assert came["slow_valence"] - twin["slow_valence"] == pytest.approx(dv, abs=EXACT)
    #: BRIEF 848 (3): an empty room a minute is a hair flatter (`mood.alone_flat`).
    assert came["slow_arousal"] - twin["slow_arousal"] == pytest.approx(da, abs=ALONE_HAIR)
    tag, strength = mood.ARRIVAL_EPISODES[preset]
    if preset == "arrival_cool":
        #: A cool face in the room is also rule 42's `focused` 0.2, which
        #: builds on the arrival's (rule 31) in the same tick.
        strength = mood.build_intensity(strength, 0.2)
    else:
        assert moved["came"]["episodes"][tag]["source"] == "presence"
    assert moved["came"]["episodes"][tag]["intensity"] == pytest.approx(strength)


# ------------------------------------------------------------ the track start


def test_A_TRACK_STARTING_MOVES_THE_MOOD_BY_ITS_TASTE_CHARGE(tmp_path):
    """Rules 50-51: the scrobbler's PLAYING track reaches the tick, and a change
    of track nudges by `charge * (MUSIC_V_GAIN, MUSIC_A_GAIN)`, the charge read
    for "artist — title". The first track only seeds (no startup burst).

    MUTATION IT REDS ON: `read_inputs` back to `track=None`; or read the track
    while the zone is stopped."""
    charge, asked = 0.5, []

    def taste(label: str) -> float:
        asked.append(label)
        return charge

    moved: dict[str, dict[str, Any]] = {}
    for arm, second in (("changed", "Bending Hectic"), ("same", "Wall of Eyes")):
        with Store.open(tmp_path / f"{arm}.db") as handle:
            t0 = _at(_day(handle), 14)
            music.scrobble(handle, {"state": "playing", "artist": "The Smile",
                                    "title": "Wall of Eyes"}, t0)
            mood.tick(handle, t0, inputs=mood.read_inputs(handle, t0, charge=taste))
            music.scrobble(handle, {"state": "playing", "artist": "The Smile",
                                    "title": second}, t0 + 60.0)
            moved[arm] = mood.tick(handle, t0 + 60.0,
                                   inputs=mood.read_inputs(handle, t0 + 60.0, charge=taste))
    assert moved["changed"]["slow_valence"] - moved["same"]["slow_valence"] == pytest.approx(
        charge * mood.MUSIC_V_GAIN, abs=EXACT)
    assert moved["changed"]["slow_arousal"] - moved["same"]["slow_arousal"] == pytest.approx(
        charge * mood.MUSIC_A_GAIN, abs=ALONE_HAIR)  # BRIEF 848 (3): the room is empty
    assert asked == ["The Smile — Bending Hectic"]


def test_A_STOPPED_ZONE_IS_NO_TRACK(store):
    """The track is the scrobbler's PLAYING reading only (`music.playing`)."""
    t0 = _at(_day(store), 14)
    music.scrobble(store, {"state": "playing", "artist": "A", "title": "B"}, t0)
    assert mood.read_inputs(store, t0).track is not None
    music.scrobble(store, {"state": "stopped"}, t0 + 60.0)
    assert mood.read_inputs(store, t0 + 60.0).track is None


# ------------------------------------------------------ the curiosity resolved


def test_A_RESOLVED_CURIOSITY_MOVES_THE_MOOD_BY_ITS_NUDGE(store):
    """s11: "nudges mood (0.15, 0.05)", "emotes happy 0.2" -- with no hook
    handed in, as every production caller calls it.

    MUTATION IT REDS ON: leave `resolve`'s hooks at None; or nudge by a
    different size."""
    t0 = _at(_day(store), 14)
    before = mood.tick(store, t0, inputs=mood.MoodInputs(present=()))
    key = curiosity.add(store, "Why does the fridge hum at night?", now=t0)["key"]
    assert curiosity.resolve(store, key, "the compressor", now=t0 + 60.0)["ok"]
    after = _row(store)
    dv, da = curiosity.RESOLVE_MOOD
    assert after["slow_valence"] - before["slow_valence"] == pytest.approx(dv, abs=EXACT)
    #: BRIEF 848 (3): the room is empty, its arousal baseline a hair flatter.
    assert after["slow_arousal"] - before["slow_arousal"] == pytest.approx(da, abs=ALONE_HAIR)
    tag, strength = curiosity.RESOLVE_EMOTE
    assert after["episodes"][tag]["intensity"] == pytest.approx(strength)


# ------------------------------------------------------- the goal step and end


def test_A_FINISHED_GOAL_MOVES_THE_MOOD_AND_A_STEP_EMOTES(store):
    """s12: "done -> archived, mood nudge (0.2, 0.1)"; "a positive live delta
    emotes focused 0.15" -- the step's emote, the finish's nudge.

    MUTATION IT REDS ON: drop the mood hook from `record_step`'s archive; or
    drop the step's emote."""
    t0 = _at(_day(store), 14)
    before = mood.tick(store, t0, inputs=mood.MoodInputs(present=()))
    made = goals.create_enrichment(store, choice="make", title="a poem about the kettle",
                                   why="it would settle me", plan=PLAN, now=t0)
    assert made is not None
    goals.record_step(store, made["id"], "the kettle, a held calm", now=t0 + 60.0)
    stepped = _row(store)
    tag, strength = goals.STEP_EMOTE
    assert stepped["episodes"][tag]["intensity"] == pytest.approx(strength)
    assert stepped["slow_valence"] == pytest.approx(before["slow_valence"], abs=EXACT)
    goals.record_step(store, made["id"], "a first draft", now=t0 + 120.0)
    out = goals.record_step(store, made["id"], "The kettle hums its one held note.",
                            now=t0 + 180.0)
    assert out["final"] is True
    after = _row(store)
    dv, da = goals.DONE_NUDGE
    assert after["slow_valence"] - before["slow_valence"] == pytest.approx(dv, abs=EXACT)
    #: BRIEF 848 (3): the room is empty, its arousal baseline a hair flatter.
    assert after["slow_arousal"] - before["slow_arousal"] == pytest.approx(da, abs=ALONE_HAIR)


# ------------------------------------------------------------------ the morning


def _walk(store: Any, start: float, end: float) -> list[dict[str, Any]]:
    """The mood tick on its schedule, alone, from `start` to `end` inclusive."""
    rows, now = [], start
    while now <= end + 1e-6:
        rows.append(mood.tick(store, now, inputs=mood.MoodInputs(present=())))
        now += TICK_S
    return rows


#: The evening leaves the robot just past full boredom and barely frustrated:
#: last engaged 216 minutes before 21:00 (frustration 6/210 of its ramp).
EVENING_IDLE_MIN = 216.0


def _a_night_alone(store: Any) -> tuple[float, float, list[dict[str, Any]]]:
    day = _day(store)
    nine, six = _at(day, 21), _at(day, 6, days=1)
    engaged = nine - EVENING_IDLE_MIN * 60.0
    mood.tick(store, engaged, inputs=mood.MoodInputs(present=()))  # the anchor
    rows = _walk(store, engaged + (nine - engaged) % TICK_S, six)
    return nine, six, rows


def test_AT_SIX_AFTER_A_NIGHT_ALONE_THE_MOOD_RESUMES_FROM_THE_EVENING(store):
    """The idle time counts waking time only: at 06:00 frustration is its 21:00
    value and no `angry` episode is raised on the first tick (it was 1.0 and
    0.55 before 626).

    MUTATION IT REDS ON: count the idle from `last_engaged_at` in wall time
    (the cliff); or count the night as waking."""
    nine, six, rows = _a_night_alone(store)
    bored_9, frust_9 = mood.bored_frustration(EVENING_IDLE_MIN, 20)
    assert 0.0 < frust_9 < mood.FRUST_EPISODE_AT
    night = [r for r in rows if r["updated_at"] < six]
    assert night and all(r["frustration"] == 0.0 for r in night if r["updated_at"] >= nine)
    first = rows[-1]
    assert first["updated_at"] == six
    assert first["frustration"] == pytest.approx(frust_9, abs=EXACT)
    assert first["bored"] == pytest.approx(bored_9, abs=EXACT)
    assert "angry" not in (first.get("episodes") or {})


def test_IGNORED_THROUGH_THE_MORNING_IT_REACHES_THE_OLD_LEVEL_BY_ITS_RAMP(store):
    """No cliff: each tick climbs at most one tick's share of the ramp, and left
    alone it reaches the level 06:00 used to jump to, with its `angry`."""
    _nine, six, _rows = _a_night_alone(store)
    full = six + (mood.FRUST_FULL_MIN - EVENING_IDLE_MIN) * 60.0
    morning = _walk(store, six + TICK_S, full + TICK_S)
    levels = [r["frustration"] for r in [_rows[-1], *morning]]
    steps = [b - a for a, b in zip(levels, levels[1:], strict=False)]
    assert all(0.0 <= s <= TICK_S / 60.0 / (mood.FRUST_FULL_MIN - mood.BORED_FULL_MIN) + EXACT
               for s in steps), steps
    assert levels[-1] == pytest.approx(1.0)
    assert morning[-1]["episodes"]["angry"]["intensity"] >= mood.FRUST_EPISODE_K - EXACT
    early = [r for r in morning if r["updated_at"] < full - TICK_S]
    assert early and all(r["frustration"] < 1.0 for r in early)


def test_THE_WAKING_IDLE_SKIPS_EVERY_NIGHT_IT_SPANS(store):
    """Two nights alone count as two evenings and a day of waking time."""
    day = _day(store)
    since = _at(day, 20)
    assert mood.waking_idle_min(since, _at(day, 6, days=1)) == pytest.approx(60.0)
    assert mood.waking_idle_min(since, _at(day, 7, days=2)) == pytest.approx(
        60.0 + 15 * 60.0 + 60.0)
    assert mood.waking_idle_min(_at(day, 23), _at(day, 5, days=1)) == 0.0


# ------------------------------------------------- the hooks inside a guarded run


def test_A_RE_RUN_WRITER_NUDGES_ONCE_AND_TWO_REASONS_ARE_TWO_NUDGES(store):
    """BRIEF 552's guard: a writer whose row moved runs again from its read, so
    a hook called inside it must not nudge twice; and two hooks built in one
    run (two goals' archives, two resolves) are two nudges, not one.

    MUTATION IT REDS ON: call `nudge_row` without `once` (six nudges); or key
    `once` by the call's place alone (the second hook's nudge is swallowed)."""
    from mind import common

    t0 = _at(_day(store), 14)
    mood.tick(store, t0, inputs=mood.MoodInputs(present=()))
    attempts: list[int] = []

    def writer() -> None:
        attempts.append(len(attempts))
        state = {"goals": [{"id": "g1", "title": "the kettle", "status": goals.DONE},
                           {"id": "g2", "title": "the window", "status": goals.DONE}],
                 "archived": []}
        goals.archive_closed(state, now=t0 + 60.0, mood=goals.mood_hooks(store, t0 + 60.0)["mood"])
        mood.nudge_hook(store, now=t0 + 60.0, source=goals.MOOD_SOURCE)(0.05, 0.0, "another")
        if len(attempts) == 1:
            raise common.mark_moved("mind.goals")

    common.run_guarded(writer)
    assert len(attempts) == 2
    reasons = [n["reason"] for n in _row(store)["recent_nudges"] if n["source"] == "goals"]
    assert reasons == ["finished a goal: the kettle", "finished a goal: the window", "another"]
