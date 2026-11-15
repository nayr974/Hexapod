"""Brief 484: the standing timers and caps 483's survey named become pressure.

Decisions 83 ("no hard counters or timers, only triggers and pressure") and 187
("no hard limits just pressure gates"). Each item of the survey stops being a
refusal: what was just done raises the bar for doing that kind of thing again
(`mind.common.pressure`, 477's shape), the raise decays continuously, falls
faster once he took the last one up, and a strong enough want clears it at any
time. Nothing resets at a day boundary and no count refuses.

One section per survey item, in the survey's order. Every instant is derived
from the clock (`_local`) or from the row a test seeds, never a date literal.
"""

from __future__ import annotations

import datetime as _dt
import re
import time
from pathlib import Path

import pytest
from brain.social import moment as moment_mod
from brain.social import rows
from brain.store import Store
from mind.candidates import Candidate
from mind.common import DEFAULT_TZ, epoch, iso, local_date, read_state, stamps_pressure

from mind import goals, mood, rhythm

ROOT = Path(__file__).resolve().parents[2]
HOUR = 3600.0


def _local(hour: int, minute: int = 0, *, days: int = 0) -> float:
    from zoneinfo import ZoneInfo

    zone = ZoneInfo(DEFAULT_TZ)
    today = _dt.datetime.fromtimestamp(time.time(), zone).date() + _dt.timedelta(days=days)
    return _dt.datetime.combine(today, _dt.time(hour, minute), zone).timestamp()


AFTERNOON = _local(14)


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as handle:
        yield handle


def _gate(store, wall0: float):
    """The real gate on a real moment; the wall clock moves with `now[0]`."""
    now = [wall0]
    m = moment_mod.Moment(store, relay=None, rest=None, clock=lambda: now[0],
                          wall=lambda: now[0])
    g = moment_mod.Gate(store, m, clock=lambda: now[0], wall=lambda: now[0], rng=None)
    return g, now


def _source(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8")


# ------------------------------------- (1) offering the focus: 3 d -> pressure


def _raised_goal(store) -> float:
    """A bright mood and one goal, raised; returns the raise's own stamp."""
    state = goals.empty_state()
    goals.mint(state, title="Learn his kettle", now=AFTERNOON - 86400.0,
               next_step="listen for the second click tonight")
    goals.save(store, state, now=AFTERNOON)
    row = mood.tick(store, AFTERNOON, inputs=mood.MoodInputs(present=()))
    row["valence"] = 0.9
    store.set("state", "mind.mood", {"json": row}, writer="test")
    assert goals.raised(store, "learn his kettle", now=AFTERNOON) is not None
    return float(epoch(goals.load(store)["last_proactive_at"]))


def _goal_want(value: float) -> Candidate:
    return Candidate(source="agenda", target=None, value=value,
                     lowest_rung=rows.RUNG_WORDS, why=goals.ORIGIN,
                     meta={"origin": goals.ORIGIN})


def test_1_THE_FOCUS_IS_OFFERED_AN_HOUR_AFTER_A_RAISE_AND_THE_GATE_PRICES_IT(store):
    raised = _raised_goal(store)
    #: The old limit (3 days) is reached: the offer is made all the same.
    assert len(goals.agenda_items(store, now=raised + HOUR)) == 1
    gate, now = _gate(store, raised + HOUR)
    strong = gate.decide(_goal_want(60.0), episode="e-484-1-strong", present=[])
    assert strong["act"] is True, strong
    weak = gate.decide(_goal_want(12.0), episode="e-484-1-weak", present=[])
    assert weak["act"] is False and weak["why"] == "cost", weak
    assert weak["held_by"] == goals.RAISED_BAR == "goal_raised", weak
    assert weak["bar_by"] == "goal_raised" and weak["bar"] > 0.0, weak
    #: Decayed, the same weak want clears.
    now[0] = raised + 30 * HOUR
    later = gate.decide(_goal_want(12.0), episode="e-484-1-later", present=[])
    assert later["act"] is True and later["bar"] < weak["bar"], (weak, later)


def test_1_THE_RAISE_PRESSURE_DECAYS_AND_FALLS_FASTER_ONCE_HE_ANSWERED(store):
    raised = _raised_goal(store)
    state = goals.load(store)
    soon = goals.raised_pressure(state, now=raised + HOUR)
    late = goals.raised_pressure(state, now=raised + 8 * HOUR)
    assert soon > late > 0.0, (soon, late)
    #: Not a day-boundary reset: continuous across the robot-day's 04:00.
    assert goals.raised_pressure(state, now=raised + 15 * HOUR) > 0.0
    goals.heard(store, "learn his kettle", "oh, the kettle -- yes", turn=7,
                at=raised + 30.0)
    answered = goals.raised_pressure(goals.load(store), now=raised + 8 * HOUR)
    assert answered < late, (answered, late)


def test_1_NO_COOLDOWN_REFUSES_THE_OFFER():
    text = _source("mind/src/mind/goals.py")
    assert "PROACTIVE_COOLDOWN_S" not in text
    assert moment_mod.ORIGIN_BARS[goals.ORIGIN][2] == goals.RAISED_BAR


# ------------- (2, 6, 10a) the opportunity refractories (preoccupation 6 h,
# ------------- reverie and loom 3 h, curiosity's 3600 s) -> pressure


WHO = "id:Ryan"


def _scene(store, at: float) -> None:
    store.set("state", "social.scene", {"json": {"ts": iso(at), "people": [{"who": WHO}],
                                                 "activity": ""}},
              writer="brain.social.scene")


def _preoccupation_arm(store) -> tuple[str, float]:
    """A preoccupation's arm through its real minter, and its first opportunity."""
    from mind import preoccupation, pursuit, residents

    key = residents.arm_curiosity(
        store, now=time.time(), faculty="preoccupation",
        kind=residents.KIND_PREOCCUPATION, arm_id="preoccupation-484",
        question="Will he make the deadline?", watch_terms=["deadline"],
        refractory_s=preoccupation.OPPORTUNITY_REFRACTORY_S, person="Ryan")
    born = float(store.get("state", key)["json"]["last_touched_ts"])
    pursuit.tick(store, now=born, tz="UTC")             # the cursor starts here
    _scene(store, born + 1.0)
    pursuit.tick(store, now=born + 1.0, tz="UTC")
    assert len(_opportunities(store)) == 1
    return key, born + 1.0


def _opportunities(store) -> list[dict]:
    return [r["json"] for r in store.query("ledger", where={"source": "memory"}, order="id")
            if isinstance(r.get("json"), dict)
            and r["json"].get("event") == "curiosity.opportunity"]


def test_2_INSIDE_THE_OLD_6H_HOLD_A_STRONG_CONNECT_IS_AN_OPPORTUNITY_AND_A_WORD_MATCH_IS_HELD(
        store):
    from mind import pursuit

    key, first = _preoccupation_arm(store)
    _scene(store, first + HOUR)
    counts = pursuit.tick(store, now=first + HOUR, tz="UTC")
    assert counts["held"] == 1 and counts["opportunities"] == 0, counts
    strong = pursuit.connected(store, key, label="deadline", event_id=None,
                               now=first + HOUR + 1.0, strength=10.0)
    assert strong["opportunity"] is True, strong
    weak = pursuit.connected(store, key, label="deadline", event_id=None,
                             now=first + HOUR + 2.0, strength=2.0)
    assert weak["opportunity"] is False and weak["why"] == pursuit.HELD_BY, weak
    assert weak["pressure"] > 0.0, weak
    assert len(_opportunities(store)) == 2


def test_2_THE_OPPORTUNITY_PRESSURE_IS_HOURS_DECAYS_AND_FALLS_FASTER_ONCE_LOOKED(store):
    from mind import pursuit

    key, first = _preoccupation_arm(store)
    row = dict(store.get("state", key)["json"])
    assert pursuit.half_life_s(row) == pursuit.OPPORTUNITY_HL_MAX_S <= 3 * HOUR
    soon = pursuit.opportunity_pressure(row, now=first + HOUR)
    late = pursuit.opportunity_pressure(row, now=first + 2 * HOUR)
    assert soon > late > 0.0
    #: Inside the old 6 h hold a word match is an opportunity again once the
    #: pressure is under its want (one half-life, 3 h).
    _scene(store, first + 3 * HOUR + 60.0)
    counts = pursuit.tick(store, now=first + 3 * HOUR + 60.0, tz="UTC")
    assert counts["opportunities"] == 1, counts
    looked = {**row, "opportunity": {**row["opportunity"], "looked_at": first + 60.0}}
    assert pursuit.opportunity_pressure(looked, now=first + 2 * HOUR) < late


def test_6_REVERIE_AND_LOOM_HALF_LIVES_ARE_THEIR_OLD_3H():
    from mind import loom, pursuit, reverie

    for faculty in (loom, reverie):
        row = {"trigger": {"refractory_s": faculty.OPPORTUNITY_REFRACTORY_S}}
        assert pursuit.half_life_s(row) == 3 * HOUR


def test_2_6_10_NO_OPPORTUNITY_IS_REFUSED_BY_A_WINDOW():
    text = _source("mind/src/mind/pursuit.py")
    assert "< refractory_s(row)" not in text
    assert '"refractory"' not in text


# ------------- (3) one step per goal per robot-day, the first-step ask once a day


STEP_TEXT = "Read about how a kettle's thermostat works tonight"


def _stepped_goal(store, at: float) -> str:
    """One active goal with a step it can take, stepped at `at`."""
    state = goals.empty_state()
    goal = goals.mint(state, title="Learn his kettle", now=at - 86400.0, next_step=STEP_TEXT)
    goals.save(store, state, now=at)
    assert goals.doable(goals.find(goals.load(store), goal["id"]))
    got = goals.record_daily_step(store, goal["id"], "Read how the bimetal strip clicks.",
                                  now=at)
    assert got["advanced"] is True, got
    return goal["id"]


def test_3_A_SECOND_STEP_THE_SAME_ROBOT_DAY_IS_TAKEN_ON_HIS_ANSWER_AND_HELD_WITHOUT(store):
    at = AFTERNOON
    ident = _stepped_goal(store, at)
    #: The old limit (one a robot-day) is reached; no answer: held, named.
    assert goals.prepare_daily_step(store, at + HOUR) is None
    weak = goals.record_daily_step(store, ident, "Another step.", now=at + HOUR)
    assert weak["advanced"] is False and weak["held_by"] == goals.STEP_BAR, weak
    assert weak["pressure"] > 0.0
    #: His answer waits: the want is strong, the second step is taken.
    goals.heard(store, ident, "it clicks off at boiling", turn=11, at=at + HOUR)
    pass_ = goals.prepare_daily_step(store, at + HOUR + 60.0)
    assert pass_ is not None and pass_.goal_id == ident
    strong = goals.record_daily_step(store, ident, "Noted where it clicks.",
                                     now=at + HOUR + 60.0)
    assert strong["advanced"] is True, strong


def test_3_THE_STEP_PRESSURE_CROSSES_THE_ROBOT_DAY_AND_DECAYS(store):
    at = _local(3, 50, days=1)
    ident = _stepped_goal(store, at)
    from mind import reach_out

    after_four = at + 20 * 60.0
    assert reach_out.robot_day(after_four) != reach_out.robot_day(at)
    #: Nothing resets at 04:00: the next robot-day's first minutes still hold it.
    assert goals.prepare_daily_step(store, after_four) is None
    goal = goals.find(goals.load(store), ident)
    soon = goals.stamp_pressure(goal, goals.STEP_AT_FIELD, now=at + HOUR)
    late = goals.stamp_pressure(goal, goals.STEP_AT_FIELD, now=at + 6 * HOUR)
    assert soon > late > 0.0
    assert goals.prepare_daily_step(store, at + 13 * HOUR) is not None


def test_3_THE_FIRST_STEP_ASK_IS_PRESSURE_NOT_ONCE_A_DAY(store):
    at = _local(3, 30, days=1)
    state = goals.empty_state()
    goal = goals.mint(state, title="A goal born with no step", now=at - 86400.0)
    goals.save(store, state, now=at)
    assert goals.prepare_daily_step(store, at) is not None
    refused = goals.record_first_step(store, goal["id"], "hmm", now=at)
    assert refused["step_written"] is False
    goal = goals.find(goals.load(store), goal["id"])
    #: Past 04:00 the old once-a-day rule asked again; the pressure holds it.
    assert goals.step_askable(goal, at + HOUR) is False
    assert goals.step_askable(goal, at + 13 * HOUR) is True


def test_3_NO_STEP_IS_REFUSED_BY_THE_ROBOT_DAY():
    text = _source("mind/src/mind/goals.py")
    #: `stepped_today` is left only as a fact the Self block renders
    #: (`step_today_clause`); `asked_today` only as a fact.
    assert text.count("stepped_today(") == 2, text.count("stepped_today(")
    assert text.count("asked_today(") == 1
    assert "already taken today" not in text


# ------------------------------------------- (4) rhythm's mint budget 2 a day


def _deviation(store, kind: str, *dates: str) -> None:
    for day in dates:
        store.append("ledger", {"source": rhythm.LEDGER_SOURCE,
                                "json": {"event": "deviation", "kind": kind,
                                         "cell": "wkdy:9", "date": day}},
                     writer="test")


def test_4_PAST_TWO_MINTS_A_PATTERN_SEEN_ON_THREE_DATES_IS_MINTED_AND_A_TWO_DATE_ONE_HELD(
        store):
    days = [local_date(AFTERNOON - k * 86400.0, DEFAULT_TZ) for k in (9, 5, 2)]
    store.set("knobs", rhythm.MINT_KNOB, {"value": True}, writer="test")
    for kind in ("absence_unexpected", "music_absent", "music_unusual"):
        _deviation(store, kind, days[0], days[1])
    _deviation(store, "presence_unexpected", *days)
    target = _dt.date.fromisoformat(local_date(AFTERNOON, DEFAULT_TZ))
    out = rhythm.nightly(store, None, target, now=AFTERNOON)
    assert len(out["minted"]) == 3, out
    assert any("presence_unexpected" in arm for arm in out["minted"]), out
    held = out["held"]
    assert [h["kind"] for h in held] == ["music_unusual"], held
    assert held[0]["held_by"] == "mint_pressure" and held[0]["pressure"] >= held[0]["want"]


def test_4_THE_MINT_PRESSURE_DECAYS_AND_IS_KEPT_ON_THE_BASELINE(store):
    days = [local_date(AFTERNOON - k * 86400.0, DEFAULT_TZ) for k in (9, 5)]
    store.set("knobs", rhythm.MINT_KNOB, {"value": True}, writer="test")
    _deviation(store, "absence_unexpected", *days)
    target = _dt.date.fromisoformat(local_date(AFTERNOON, DEFAULT_TZ))
    rhythm.nightly(store, None, target, now=AFTERNOON)
    stamps = read_state(store, rhythm.BASELINE_STATE)[rhythm.MINT_STAMPS]
    kw = {"weight": rhythm.MINT_W, "half_life": rhythm.MINT_HL_S}
    soon = stamps_pressure(stamps, now=AFTERNOON + HOUR, **kw)
    late = stamps_pressure(stamps, now=AFTERNOON + 20 * HOUR, **kw)
    assert soon > late > 0.0


def test_4_NO_MINT_IS_REFUSED_BY_A_DAILY_BUDGET():
    assert "MINT_BUDGET_PER_DAY" not in _source("mind/src/mind/rhythm.py")


# ------------------------ (5) seen_activity's EVENTS 8 and MINTS 4 a day


def _day_at_the_old_caps(store, noon: float) -> None:
    """Today's counts at the old caps (8 events, 4 mints), their stamps fresh."""
    from mind import seen_activity as sa

    day = sa._empty_day()  # noqa: SLF001
    day["today"] = {"date": local_date(noon, DEFAULT_TZ), sa.NOVEL: 8, "minted": 4}
    day[sa.EVENT_STAMPS] = [{"at": noon - 60.0 - k} for k in range(8)]
    day[sa.MINT_STAMPS] = [{"at": noon - 60.0 - k} for k in range(4)]
    store.set("state", sa.DAY_STATE, {"json": day}, writer=sa.WRITER)


def test_5_PAST_THE_DAYS_CAPS_A_RETURN_SURFACES_AND_A_NOVELTY_IS_HELD_THEN_DECAYS(store):
    from mind import seen_activity as sa

    from .test_381_what_is_usual import _ledger_with, seeded_noon, sight

    noon = seeded_noon(store)
    _ledger_with(store, "tuning guitar", count=5, last_seen=noon - 15 * 86400.0)
    _day_at_the_old_caps(store, noon)
    weak = sight(store, "Juggling three oranges.", noon)
    assert weak["reason"] == sa.NOVEL and weak["surfaced"] is False, weak
    assert weak["held_by"] == sa.EVENT_BAR and weak["pressure"] >= 2.0, weak
    strong = sight(store, "Tuning a guitar.", noon + 120.0)
    assert strong["reason"] == sa.RETURNING and strong["surfaced"] is True, strong
    #: The same robot-day, hours on: the pressure has decayed and it surfaces.
    later = sight(store, "Knitting a scarf.", noon + 6 * HOUR)
    assert later["reason"] == sa.NOVEL and later["surfaced"] is True, later
    assert later["minted"], later


def test_5_NO_SIGHTING_IS_REFUSED_BY_A_DAYS_COUNT():
    text = _source("mind/src/mind/seen_activity.py")
    assert "EVENTS_PER_DAY =" not in text and "MINTS_PER_DAY =" not in text
    assert ">= EVENTS_PER_DAY" not in text and "< MINTS_PER_DAY" not in text


# ------------------------------------- (7) EYES 12 a day and the 1800 s gap


@pytest.mark.asyncio
async def test_7_PAST_TWELVE_LOOKS_A_SCENE_STILL_LOOKS_AND_A_QUIET_PASS_IS_HELD_BY_PRESSURE(
        store):
    from brain.mind_loop import inner_life as il
    from mind.common import write_state

    from .test_342_the_inner_life_has_eyes import Bench, local_midnight, scene

    bench = Bench(store)
    last = max(local_midnight(bench.now), bench.now - 60.0)
    write_state(store, il.EYES_STATE, {"looks_today": 12, "last_look_at": iso(last),
                                       "last_gist": "x"}, writer="test")
    await bench.run(il.quiet_trigger(0.9))
    (weak,) = bench.rows()
    assert weak["eyes"]["looked"] is False, weak
    assert weak["eyes"]["skipped"] == "pressure" and weak["eyes"]["pressure"] > 1.0, weak
    await bench.run(scene())
    strong = bench.rows()[-1]
    assert strong["eyes"]["looked"] is True and bench.pi.calls == 1, strong


def test_7_THE_LOOKS_PRESSURE_DECAYS_AND_A_NEW_LOOK_FALLS_FASTER():
    from brain.mind_loop import inner_life as il

    at = AFTERNOON
    ignored = {il.EYES_LOOKS: [{"at": at}]}
    new = {il.EYES_LOOKS: [{"at": at, "answered_at": at}]}
    soon = il.eyes_pressure(ignored, now=at + 600.0)
    late = il.eyes_pressure(ignored, now=at + 3600.0)
    assert soon > late > 0.0
    assert il.eyes_pressure(new, now=at + 3600.0) < late
    #: A row from before 484 is one look at `last_look_at`.
    assert il.eyes_pressure({"last_look_at": iso(at)}, now=at + 600.0) == pytest.approx(soon)


def test_7_NO_LOOK_IS_REFUSED_BY_A_GAP_OR_A_DAYS_COUNT():
    text = _source("brain/src/brain/mind_loop/inner_life.py")
    assert not re.search(r"\bEYES_(CAP_PER_DAY|MIN_GAP_S)\b", text)
    assert "now - last_at >= gap" not in text


# ------------------------------------------- (8) SCENE 8 a day and the 45 s gap


def _event(novelty: float, ident: int, at: float):
    from brain.mind_loop import inner_life as il

    return il.SceneEvent(ledger_id=ident, text="lifts the kettle", novelty=novelty,
                         salience=0.7, ts=at)


def test_8_PAST_EIGHT_PASSES_AND_INSIDE_45S_A_STRONG_EVENT_ARMS_AND_A_FAINT_ONE_IS_HELD():
    from brain.mind_loop import inner_life as il

    at = AFTERNOON
    floor = il.SCENE_NOVELTY_FLOOR
    seen = {il.SCENE_DAY_KEY: il.scene_day(at), il.SCENE_TODAY_KEY: 8}
    #: The old day's cap reached: an event at the floor still arms.
    assert il.scene_verdict(_event(floor, 1, at), seen, now=at) == il.SCENE_ARMED
    seen = {**seen, il.SCENE_AT_KEY: at}
    #: One second after an arming: a weak event is held, a strong one arms.
    assert il.scene_verdict(_event(floor, 2, at), seen, now=at + 1.0) == "held"
    assert il.scene_pressure(seen, now=at + 1.0) >= 1.0
    assert il.scene_verdict(_event(1.2 * floor * 2, 3, at), seen,
                            now=at + 1.0) == il.SCENE_ARMED


def test_8_THE_SCENE_PRESSURE_DECAYS_AND_THE_PASSES_WEIGH():
    from brain.mind_loop import inner_life as il

    at = AFTERNOON
    seen = {il.SCENE_AT_KEY: at}
    assert il.scene_pressure(seen, now=at + 10.0) > il.scene_pressure(seen, now=at + 60.0) > 0
    ran = il.scene_spent(seen, now=at)
    assert il.scene_pressure(ran, now=at + HOUR) > il.scene_pressure(seen, now=at + HOUR)


def test_8_NO_SCENE_IS_REFUSED_BY_A_GAP_OR_A_DAYS_COUNT():
    text = _source("brain/src/brain/mind_loop/inner_life.py")
    assert not re.search(r"\bSCENE_(CAP_PER_DAY|MIN_GAP_S)\s*=", text)
    assert ">= SCENE_CAP_PER_DAY" not in text
    assert "IMMEDIATE_REFUSED_CAP" not in _source("brain/src/brain/mind_loop/say.py")


# ----------------- (10b, 10c) the topic offer's hour, mood's object hour


def test_10_A_TOPIC_JUST_OFFERED_IS_HELD_UNLESS_ITS_STRENGTH_CLEARS_THE_DECAYING_BAR():
    from brain.mind_loop import inner_life as il

    at = AFTERNOON
    offers = il.offer_noted({}, {"key": "k", "strength": 0.5}, now=at)
    #: Inside the old hour: a slight rise is held by the bar, named by it ...
    assert il.offered_recently(offers, "k", 0.55, now=at + 60.0) is True
    assert il.offer_bar(offers["k"], now=at + 60.0) > 0.55
    #: ... twice the strength clears it at any time ...
    assert il.offered_recently(offers, "k", 1.01, now=at + 1.0) is False
    #: ... and it decays: the same strength is offered again after the half-life.
    assert il.offer_bar(offers["k"], now=at + 600.0) > il.offer_bar(offers["k"], now=at + 1800.0)
    assert il.offered_recently(offers, "k", 0.5, now=at + il.OFFER_HL_S + 1.0) is False


def test_10_A_STRONG_OBJECT_REACTS_INSIDE_THE_OLD_HOUR_AND_A_WEAK_ONE_IS_HELD_BY_NAME():
    at = AFTERNOON
    charges = {"teapot": 1.0, "bowl": 0.5}
    inputs = mood.MoodInputs(present=(), objects=("teapot", "bowl"),
                             charge=lambda k: charges.get(k, 0.0))
    state = mood.fresh_state(at, alone=False)
    state["last_objects"] = []
    state["object_seen_at"] = {"teapot": at - 60.0, "bowl": at - 60.0}
    fired = mood.object_appraisal(state, inputs, at, vb=0.28, ab=0.42)
    assert fired is not None and fired.nuance == "teapot", fired
    bowl = mood.MoodInputs(present=(), objects=("bowl",),
                           charge=lambda k: charges.get(k, 0.0))
    state["last_objects"] = []
    state["object_seen_at"] = {**state["object_seen_at"], "bowl": at}
    assert mood.object_appraisal(state, bowl, at + 1.0, vb=0.28, ab=0.42) is None
    held = state["object_held"]
    assert held["class"] == "bowl" and held["held_by"] == mood.OBJECT_BAR, held
    assert held["pressure"] >= held["want"] == 0.5


def test_10_NO_OFFER_OR_OBJECT_IS_REFUSED_BY_A_WINDOW():
    assert not re.search(r"\bOFFER_WINDOW_S\s*=",
                         _source("brain/src/brain/mind_loop/inner_life.py"))
    assert not re.search(r"\bOBJECT_COOLDOWN_S\s*=", _source("mind/src/mind/mood.py"))


# ------------------------- (11) L4_CAPS 6 an hour and the 600 s rung-4 spacing


def _words(store, engine, at: float, **kw):
    import asyncio

    from brain.social import l4

    return asyncio.run(l4.words(engine, store, enabled=True, rest_factor=1.0, hold=None,
                                tts_ok=lambda: True, session_id="reachy", who=None,
                                why="agenda", now=at, **kw))


def test_11_INSIDE_THE_OLD_SPACING_A_STRONG_REMARK_GOES_AND_A_PLAIN_ONE_IS_HELD_BY_NAME(store):
    from brain.social import perform
    from brain.social import rows as social_rows

    from .test_social_tts_probe import _SubmitEngine

    engine = _SubmitEngine(store)
    at = AFTERNOON
    assert _words(store, engine, at)["reason"] == ""
    weak = _words(store, engine, at + 100.0)
    assert weak["admitted"] is False and weak["reason"] == "pressure", weak
    row = [r["json"] for r in store.query("ledger", where={"source": social_rows.SOURCE},
                                          order="id desc", limit=1)][0]
    assert row["reason"] == "pressure" and row["pressure"] >= row["strength"] == 1.0
    #: The gate's act cleared its floor three times over: that want clears it.
    want = perform.words_want({"act_p": 33.0, "floor": 11.0})
    assert want == pytest.approx(3.0)
    strong = _words(store, engine, at + 101.0, want=want)
    assert strong["admitted"] is True and strong["reason"] == "", strong
    assert len(engine.turns) == 2


def test_11_THE_WORDS_PRESSURE_DECAYS_AND_FALLS_FASTER_ONCE_HE_TOOK_THE_LINE_UP(store):
    from brain.social import l4
    from brain.social import rows as social_rows

    from mind import reach_out

    from .test_social_tts_probe import _SubmitEngine

    engine = _SubmitEngine(store)
    at = AFTERNOON
    _words(store, engine, at)
    soon = l4.pressure_of(store, social_rows.L4_WORDS, now=at + 60.0)
    late = l4.pressure_of(store, social_rows.L4_WORDS, now=at + 900.0)
    assert soon > late > 0.0
    store.set("state", reach_out.STATE, {"json": {
        "day": reach_out.robot_day(at), "used": 1,
        "lines": [{"at": at, "ref": "r", "caller": "becoming", "answered_at": at + 20.0}]}},
        writer=reach_out.WRITER)
    assert l4.pressure_of(store, social_rows.L4_WORDS, now=at + 900.0) < late


def test_11_NO_REMARK_OR_INTERPRETATION_IS_REFUSED_BY_A_COUNT():
    text = _source("brain/src/brain/social/l4.py")
    assert '"capped"' not in text and '"too_soon"' not in text
    rows_text = _source("brain/src/brain/social/rows.py")
    assert not re.search(r"^(L4_CAPS|RUNG4_REFRACTORY_S)\b", rows_text, re.M)


# --------- (12) WITHDRAW 1800, MUSIC_GAP 1800, ACT_COOLDOWN 30 (REGREET 300 kept)


def test_12_A_DISMISSALS_WITHDRAWAL_ENDS_SOON_AFTER_HE_SPEAKS_AGAIN_AND_LASTS_IF_HE_DOES_NOT(
        store):
    from brain.social import addressing

    base = time.time()
    gate, now = _gate(store, base - 300.0)
    moment = gate._moment  # noqa: SLF001
    moment.withdraw("id:Ryan", for_s=addressing.WITHDRAW_S)
    now[0] = base
    assert moment.withdrawn_from("id:Ryan") is True
    #: Left alone it is the old half hour's pressure, decaying.
    assert moment.withdraw_pressure("id:Ryan") > 1.0
    store.append("turns", {"session_id": "reachy", "role": "user", "text": "ok, hi again",
                           "source": "voice", "run_id": "run-484-12"},
                 writer="brain.turn.engine")
    now[0] = base + 130.0
    #: Inside the old 30 minutes, his next turn has let it go.
    assert moment.withdrawn_from("id:Ryan") is False


def test_12_A_HELD_LOOK_IS_ANSWERED_INSIDE_THE_OLD_30S_AND_A_GLANCE_IS_HELD():
    from brain.social import bid
    from brain.social import rows as social_rows

    fresh = 2.0 * 0.5 ** (5.0 / social_rows.ACT_COOLDOWN_S)   # an act 5 s ago
    glance = bid.answer_want(None)
    held_look = bid.answer_want(2 * social_rows.EPISODE_RUNG1_S)
    assert bid.answerable(kind="glance", speaking=False, resting=False,
                          pressure=fresh, want=glance) is False
    assert bid.answerable(kind="glance", speaking=False, resting=False,
                          pressure=fresh, want=held_look) is True
    #: The rules stay rules: speaking refuses whatever the want.
    assert bid.answerable(kind="glance", speaking=True, resting=False,
                          pressure=0.0, want=held_look) is False


def test_12_THE_LAST_SCROBBLES_PRESSURE_DECIDES_A_MUSIC_START():
    from mind.common import pressure

    from mind import intentions

    at = AFTERNOON
    kw = {"weight": intentions.MUSIC_W, "half_life": intentions.MUSIC_HL_S}
    assert pressure(at, now=at + 600.0, **kw) >= intentions.MUSIC_WANT
    assert pressure(at, now=at + intentions.MUSIC_HL_S + 1.0, **kw) < intentions.MUSIC_WANT


def test_12_NONE_OF_THE_FOUR_IS_A_WINDOW_THAT_REFUSES_SAVE_THE_KEPT_REGREET():
    assert "MUSIC_GAP_S" not in _source("mind/src/mind/intentions.py")
    bid_text = _source("brain/src/brain/social/bid.py")
    assert "cooldown_left_s" not in bid_text
    moment_text = _source("brain/src/brain/social/moment.py")
    assert "if self._clock() >= until:" not in moment_text
    #: KEPT, and why: it is perception's confirmed-enter re-greet window
    #: (`perception.people.REGREET_AFTER_SECONDS`), mirrored and held equal by
    #: test 452 -- the definition of an arrival, a measurement.
    from brain.social import rows as social_rows

    assert social_rows.ARRIVAL_REGREET_S == 300.0


# ------------- (9) the faculty refractories (say, preoccupation, reverie, loom,
# ------------- belief, replay, relief) -> each faculty's pressure


def test_9_INSIDE_THE_OLD_REFRACTORY_A_STRONG_WANT_IS_DUE_AND_A_PLAIN_ONE_IS_HELD():
    from mind import loom, residents

    at = AFTERNOON
    state = {residents.run_key("loom"): at - 100.0}       # loom ran 100 s ago (900 s)
    kw = {"refractory_s": loom.REFRACTORY_S, "offset_s": 0.0}
    plain, left = residents.due(state, "loom", at, **kw)
    assert plain is False and 0.0 < left <= loom.REFRACTORY_S - 100.0 + 1e-6
    assert residents.due(state, "loom", at, want=2.5, **kw) == (True, 0.0)
    #: A want between waits less than a plain one: the pressure decays to it.
    _held, sooner = residents.due(state, "loom", at, want=1.5, **kw)
    assert 0.0 < sooner < left
    #: At the old refractory a plain want is due, as before (phases hold).
    assert residents.due(state, "loom", at - 100.0 + loom.REFRACTORY_S, **kw)[0] is True


def test_9_THE_ASKED_FACULTIES_CARRY_THEIR_WANTS():
    from brain.mind_loop import activities, say

    from mind import residents

    assert say.ARRIVAL_WANT > residents.FACULTY_W      # an arrival clears it at once
    assert activities.relief_want(activities.Readings(restless=0.0)) == 1.0
    assert activities.relief_want(activities.Readings(restless=1.0)) == 1.5


def test_9_NO_FACULTY_IS_REFUSED_BY_A_WINDOW():
    text = _source("mind/src/mind/residents.py")
    assert "remaining = float(refractory_s) - (now" not in text
    assert "pressure(last, now=now, weight=FACULTY_W" in text
