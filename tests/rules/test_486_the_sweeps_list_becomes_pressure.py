"""Brief 486: the list 485's sweep found becomes pressure, or competes, or is
kept for what it protects.

Decisions 83 ("no hard counters or timers, only triggers and pressure") and 187
("no hard limits just pressure gates"), as 484 and 485 did it
(`mind.common.pressure`): having just done the thing raises the bar for doing
it again, the raise decays continuously, a strong enough want clears it at any
time, nothing resets at a day boundary and no count refuses. A capacity (how
many may be held) is where competition begins: a stronger newcomer is taken
and the weakest by its own charge is let go.

Every instant is derived from a row this file seeds.
"""

from __future__ import annotations

import datetime as _dt
from typing import Any
from zoneinfo import ZoneInfo

import pytest
from brain.store import Store
from mind.common import DEFAULT_TZ, append_ledger, epoch

from mind import agenda

HOUR = 3600.0


@pytest.fixture()
def store(tmp_path):
    """A real store under tmp_path, NOT named `hexapod.db`."""
    with Store.open(tmp_path / "bench-486.db") as handle:
        yield handle


def seeded_now(store) -> float:
    """Noon of the local day of a row this file seeds."""
    append_ledger(store, agenda.LEDGER_SOURCE, {"event": "bench.486.seed"}, writer="test")
    got = store.query("ledger", order="id desc", limit=1)
    ts = epoch(got[0].get("ts"))
    assert ts is not None
    local = _dt.datetime.fromtimestamp(float(ts), ZoneInfo(DEFAULT_TZ))
    return local.replace(hour=12, minute=0, second=0, microsecond=0).timestamp()


def _row(state, ident: str) -> dict[str, Any]:
    return next(dict(r) for r in state["items"] if r["id"] == ident)


# ------------------------------------------- seconds: CONDITION_RECHECK_S 3600


def test_S1_A_CONDITION_SUPERSEDE_IS_PRESSURE_NOT_AN_HOUR(store):
    now = seeded_now(store)
    plain = agenda.Item(subject="welcome-back", origin="ritual", ritual_id="welcome-back")
    strong = agenda.Item(subject="welcome-back-loud", origin="ritual",
                         ritual_id="welcome-back-loud",
                         value_asked=3.0 * agenda.VALUE_BY_ORIGIN["ritual"])
    state = agenda.load(store, now=now)
    for item in (plain, strong):
        agenda.add(state, item, now=now - 600.0)
    agenda.save(store, state)
    for item in (plain, strong):
        assert agenda.supersede_condition(store, item.ident(), now=now,
                                          detail={"absence_h": 7.0})
    at = now + 0.25 * HOUR
    state = agenda.load(store, now=at)
    #: inside the old hour a strong want is due again (and re-checked at its raise)
    assert agenda.due_refusal(state, _row(state, strong.ident()), now=at,
                              moment=agenda.MOMENT_ANY) == ""
    #: and a plain one is held, the pressure named
    assert agenda.due_refusal(state, _row(state, plain.ident()), now=at,
                              moment=agenda.MOMENT_ANY) == agenda.DUE_CONDITION_PRESSURE
    assert agenda.condition_pressure(_row(state, plain.ident()), now=at) > \
        agenda.item_want(state, _row(state, plain.ident()), now=at)
    #: it decays: past one half-life the plain one is due
    later = now + agenda.CONDITION_HL_S + 60.0
    state = agenda.load(store, now=later)
    assert agenda.due_refusal(state, _row(state, plain.ident()), now=later,
                              moment=agenda.MOMENT_ANY) == ""


# ------------------------------------------- seconds: SOCIAL_BEAT_SPACING_S 1800


def _morning(store) -> float:
    """08:30 local on the seeded day: inside the morning greeting's window."""
    return seeded_now(store) - 3.5 * HOUR


def test_S2_INSIDE_THE_OLD_SPACING_A_STRONG_BEAT_IS_CLAIMED_AND_A_PLAIN_ONE_HELD(store):
    from mind import rituals
    now = _morning(store)
    state = rituals.load(store)
    rituals.find(state, "welcome-back")["last_fired"] = now - 600.0
    rituals.save(store, state)
    #: ten minutes after another beat, a plain beat is held and the pressure named
    assert rituals.claim(store, now=now, present=["ryan"]) is None
    held = rituals.load(store).get(rituals.SPACING_HELD_KEY) or {}
    assert held.get("id") == "morning-greeting", held
    assert held.get("held_by") == rituals.SPACING_HELD_BY, held
    assert held["pressure"] > held["want"] == 1.0, held
    #: a beat its faculty wants three times as much is claimed inside the old 1800 s
    state = rituals.load(store)
    rituals.find(state, "morning-greeting")["priority"] = 3 * rituals.DEFAULT_PRIORITY
    rituals.save(store, state)
    got = rituals.claim(store, now=now + 60.0, present=["ryan"])
    assert got is not None and got["id"] == "morning-greeting", got


# ------------------------------- seconds: the intention refractories 3600/86400


def _intention(store, do: str, *, at: float, refractory: float, on: str | None = None):
    from mind import intentions
    trigger: dict[str, Any] = {"refractory_s": refractory}
    if on:
        trigger["on"] = on
    row = intentions.add(store, intentions.new_intention(
        do, date=_dt.date.fromtimestamp(at).isoformat(), now=at - 600.0,
        trigger=trigger, fire_mode="recurring"))
    assert intentions.fired(store, row["id"], now=at) is not None
    return row


def _offered(store, *, now: float) -> set[str]:
    from mind import intentions
    return {i.subject for i in intentions.agenda_items(store, now=now)}


def test_S3_INSIDE_THE_OLD_REFRACTORY_AN_ARMED_INTENTION_IS_OFFERED_A_PLAIN_ONE_HELD(store):
    from mind import intentions
    now = seeded_now(store)
    plain = _intention(store, "water the tomatoes", at=now,
                       refractory=intentions.DEFAULT_REFRACTORY_S)
    waits = _intention(store, "ask how the climb went", at=now,
                       refractory=intentions.DEFAULT_REFRACTORY_S, on="arrival")
    at = now + 0.5 * HOUR
    #: the opening it waited for arms it inside the old hour, and it is offered
    assert intentions.arm_on(store, waits["id"], on="arrival", ledger_id=1, now=at)
    assert _offered(store, now=at) == {waits["id"]}
    #: the plain one is held, its pressure over its want
    row = next(r for r in intentions.load(store)["intentions"] if r["id"] == plain["id"])
    assert intentions.refractory_pressure(row, now=at) > intentions.intention_want(row, now=at)
    #: and past one half-life it is back
    assert plain["id"] in _offered(store, now=now + HOUR + 60.0)


def test_S3_THE_DAY_LONG_REFRACTORY_HALVES_IN_HOURS(store):
    from mind import intentions
    now = seeded_now(store)
    row = _intention(store, "tell him what the lived plan was", at=now,
                     refractory=intentions.MINT_REFRACTORY_S)
    assert row["id"] not in _offered(store, now=now + 6 * HOUR)
    #: thirteen hours on, inside the old 86400 s: the pressure is under its want
    assert row["id"] in _offered(store, now=now + 13 * HOUR)


# ------------------------------------------------- seconds: FEEL_REFRACT_S 45


def test_S4_INSIDE_THE_OLD_45_S_A_STRONG_FEEL_IS_FELT_AND_A_PLAIN_ONE_HELD(store):
    from mind import route
    now = seeded_now(store)
    state = dict(route.cold_start(now - 3600.0), last_feel_at=now - 10.0)
    ctx = route.Context(now=now)
    strong = route.resolve(state, route.Bid(drive="play", salience=12.0, suggest="feel"), ctx)
    assert strong["tier"] == "feel", strong
    plain = route.resolve(state, route.Bid(drive="play", salience=5.0, suggest="feel"), ctx)
    assert (plain["tier"], plain["why"]) == ("hold", "feel_pressure"), plain
    assert plain["gates"]["feel_pressure"] > plain["gates"]["feel_want"] == 1.0, plain


# ------------------------------------ seconds: curiosity 90 s attempt, 1200 s create


def _bubble(store, *, at: float, salience: int, impulse: str):
    import brain.mind_loop.appraise as ap
    from brain.mind_loop import route_effects
    got = ap.validate({"salience": salience, "drive": "curiosity", "impulse": impulse,
                       "suggest": "note", "addressed": False})
    return route_effects.apply(store, got, {"tier": "note"},
                               route_effects.LoopContext(now=at), curiosity_create=True)


def test_S5_INSIDE_THE_OLD_WINDOWS_A_STRONG_CURIOSITY_IS_NOTED_A_PLAIN_ONE_HELD(store):
    from brain.mind_loop import route_effects
    from mind.common import write_state

    from mind import route as route_engine
    now = seeded_now(store)
    write_state(store, route_engine.STATE, route_engine.cold_start(now - 2 * HOUR),
                writer="test")
    first = _bubble(store, at=now, salience=6, impulse="why does that lamp flicker")
    assert first["curiosity"] == "curiosity.why-does-that-lamp-flicker", first
    #: 60 s on: inside both old windows (90 s attempt, 1200 s create)
    plain = _bubble(store, at=now + 60.0, salience=4, impulse="what is in the box")
    skipped = plain["curiosity"]["skipped"]
    assert skipped.startswith(route_effects.CURIOSITY_HELD_BY), plain
    state = route_engine.load(store, now + 60.0)
    p, w = route_effects.curiosity_pressure(state, now + 60.0), route_effects.curiosity_want(4)
    assert p > w == 1.0
    strong = _bubble(store, at=now + 120.0, salience=10, impulse="where did the cat go")
    assert strong["curiosity"] == "curiosity.where-did-the-cat-go", strong


# --------------------------------------------------------- seconds: REBOUND_S 14400


def _soma_run(store, script, *, start: float, step: float = 600.0):
    from mind.vitals import Reading

    from mind import soma, vitals
    out, now = [], start
    for status in script:
        readings = {name: Reading("ok") for name in vitals.VITALS}
        readings["disk"] = Reading(status)
        state = soma.tick(store, now, inputs=soma.SomaInputs(readings=readings, quiet=False),
                          intent=soma.Intent(True, start))
        out.append((now, state["vitals"]["disk"], list(state["beats"])))
        now += step
    return out


def test_S6_A_SUSTAINED_DEGRADE_AFTER_A_RECOVERY_IS_FELT_BEFORE_THE_OLD_FOUR_HOURS(store):
    from mind import soma
    start = seeded_now(store) - 2 * HOUR
    _soma_run(store, ["bad", "bad", "bad", "ok", "ok"], start=start)        # arc 1
    after = start + 5 * 600.0
    flap = _soma_run(store, ["bad", "bad", "bad"], start=after)
    row = flap[-1][1]
    recovery_ts = row["last_beat"]["ts"]
    #: a fresh degrade just after the recovery is held, the pressure named
    assert [b for _, _, bs in flap for b in bs] == []
    assert soma.rebound_pressure(row, flap[-1][0]) > soma.degrade_want(row, flap[-1][0])
    #: and held, it grows: it is felt once, inside the old 14400 s
    late = _soma_run(store, ["bad"] * 30, start=after + 3 * 600.0)
    beats = [(now, b) for now, _, bs in late for b in bs]
    assert len(beats) == 1 and beats[0][1]["kind"] == "degraded", beats
    assert beats[0][0] < recovery_ts + 14400.0, (beats[0][0] - recovery_ts)


# ------------------------------------------- counts: goals ACTIVE_CAP 5, META_CAP 1

DAY = 86400.0
_SOURCES = {"i1": {"kind": "interest", "ref": "barn owls", "text": "barn owls"}}


def _goal(state, title: str, *, at: float, about: str = "him") -> dict[str, Any]:
    from mind import goals
    made = goals.mint(state, title=title, now=at, next_step="check it tomorrow")
    assert made is not None
    made[goals.CITES_FIELD] = ["i1"]
    made[goals.ABOUT_FIELD] = about
    return made


def _offer_goal(state, title: str, *, now: float, about: str = "him") -> dict[str, int]:
    from mind import goals
    counts = {"minted": 0, "matched": 0, "uncited_archived": 0, "meta_refused": 0}
    refused: list[dict[str, Any]] = []
    goals._take_new(state, [{"title": title, "cites": ["i1"], "about": about}],
                    _SOURCES, allowed=1, counts=counts, refused=refused, now=now)
    counts["refused_rows"] = len(refused)
    return counts


def test_C1_A_FULL_SET_OF_GOALS_TAKES_A_STRONGER_NEWCOMER_AND_LETS_THE_STALEST_GO(store):
    from mind import goals
    now = seeded_now(store)
    state = goals.empty_state()
    for n in range(goals.ACTIVE_CAP):
        _goal(state, f"Watch the owls on night {n}", at=now - (n + 1) * DAY)
    out = _offer_goal(state, "Learn which owl is calling", now=now)
    assert out["minted"] == 1 and not out.get("new_over_cap"), out
    stalest = goals.find(state, goals.goal_id(f"Watch the owls on night {goals.ACTIVE_CAP - 1}"))
    assert stalest["status"] == goals.PAUSED and stalest.get(goals.DISPLACED_BY_FIELD), stalest
    assert len(goals.active_goals(state)) == goals.ACTIVE_CAP


def test_C1_A_FULL_SET_OF_FRESH_GOALS_HOLDS_A_NEWCOMER_THAT_IS_NO_STRONGER(store):
    from mind import goals
    now = seeded_now(store)
    state = goals.empty_state()
    for n in range(goals.ACTIVE_CAP):
        _goal(state, f"Watch the owls on night {n}", at=now)
    out = _offer_goal(state, "Learn which owl is calling", now=now)
    assert out["minted"] == 0 and out.get("new_over_cap") == 1, out


def test_C1_A_SECOND_SELF_GOAL_COMPETES_WITH_THE_FIRST(store):
    from mind import goals
    now = seeded_now(store)
    state = goals.empty_state()
    old = _goal(state, "Get steadier at answering briefly", at=now - 3 * DAY, about="self")
    out = _offer_goal(state, "Notice more about how I feel", now=now, about="self")
    assert out["minted"] == 1 and out["meta_refused"] == 0, out
    assert goals.find(state, old["id"])["status"] == goals.PAUSED
    assert sum(1 for g in goals.active_goals(state) if goals.about_self(g)) == goals.META_CAP
    #: and a third, no stronger than the fresh one it would displace, is held
    held = _offer_goal(state, "Understand my own patience", now=now, about="self")
    assert held["minted"] == 0 and held["refused_rows"] == 1, held


# ------------------------------------------------------- counts: rituals ACTIVE_CAP 12


def test_C2_A_FULL_SET_OF_RITUALS_TAKES_A_STRONGER_NEWCOMER_AND_RETIRES_THE_WEAKEST(store):
    from mind import rituals
    now = seeded_now(store)
    state = rituals.load(store)
    for row in state["rituals"]:
        row["status"] = "retired"          # the two seeds out of the way
    rituals.save(store, state)
    for i in range(rituals.ACTIVE_CAP):
        assert rituals.propose(store, title=f"t{i}", prompt=f"p{i}", person="sam",
                               kind="first_presence_in_window",
                               now=now - (10 + i) * DAY) is not None
    #: a fresh newcomer against a full set of ten-day-old candidates enters
    state = rituals.load(store)
    assert len(rituals.active(state)) == rituals.ACTIVE_CAP
    got = rituals.propose(store, title="Tea", prompt="Offer tea.", person="sam",
                          kind="first_presence_in_window", now=now)
    assert got is not None and got["status"] == "candidate", got
    state = rituals.load(store)
    assert len(rituals.active(state)) == rituals.ACTIVE_CAP
    weakest = rituals.find(state, "t11")
    assert weakest["status"] == "retired" and weakest.get(rituals.DISPLACED_BY_FIELD), weakest
    #: the remaining ten-day-old rows are still weaker, so a second one enters too
    assert rituals.propose(store, title="Cake", prompt="Offer cake.", person="sam",
                           kind="first_presence_in_window", now=now) is not None


def test_C2_A_FULL_SET_OF_FRESH_RITUALS_HOLDS_A_NEWCOMER(store):
    from mind import rituals
    now = seeded_now(store)
    for i in range(rituals.ACTIVE_CAP):
        rituals.propose(store, title=f"t{i}", prompt=f"p{i}", person="sam",
                        kind="first_presence_in_window", now=now)
    assert len(rituals.active(rituals.load(store))) == rituals.ACTIVE_CAP
    assert rituals.propose(store, title="Tea", prompt="Offer tea.", person="sam",
                           kind="first_presence_in_window", now=now) is None


# ------------------------------------------------------ counts: interests META_CAP 2


def test_C3_A_THIRD_SELF_INTEREST_STRONGER_THAN_THE_WEAKEST_TAKES_ITS_PLACE(store):
    from mind import interests
    now = seeded_now(store)
    state = interests.empty_state()
    old = ("how my own memory works", "reading my code")
    for topic in old:
        assert interests.touch(state, topic, source=interests.SOURCE_MUSIC, ref="r",
                               now=now - 8 * DAY) == interests.ADDED
    #: eight days on (two 4-day half-lives), each is a quarter of its 0.1
    got = interests.touch(state, "what self-awareness is",
                          source=interests.SOURCE_TOPIC, ref="r", now=now)
    assert got == interests.ADDED, got
    metas = [e["topic"] for e in interests.entries(state) if e.get("meta")]
    assert len(metas) == interests.META_CAP and "what self-awareness is" in metas
    gone = [e for e in interests.entries(state, status=None)
            if e.get(interests.DISPLACED_BY_FIELD)]
    assert len(gone) == 1 and gone[0]["status"] == interests.FADED, gone
    #: a weak newcomer against two fresh strong ones is held on its charge
    survivor = next(t for t in metas if t != "what self-awareness is")
    assert interests.touch(state, survivor, source=interests.SOURCE_TOPIC, ref="r2",
                           now=now) == interests.REINFORCED
    assert interests.touch(state, "how my own code is tested", source=interests.SOURCE_MUSIC,
                           ref="r", now=now) == interests.META_REFUSED


# ----------------------------------------------- counts: loom/reverie ARM_CAP 4/3


@pytest.mark.parametrize("faculty", ["loom", "reverie"])
def test_C4_A_FULL_SET_OF_ARMS_TAKES_A_NEWCOMER_AND_LETS_THE_WEAKEST_GO(store, faculty):
    from mind import loom, residents, reverie
    spec = loom.LOOM if faculty == "loom" else reverie.REVERIE
    now = seeded_now(store)
    ids = [f"m{residents.admit_moment(store, f'the kettle boiled twice ({i})', now=now - 60 * (5 - i), source='felt_unnamed')}"  # noqa: E501
           for i in range(5)]
    keys = [residents.arm_curiosity(store, now=now, faculty=faculty, kind=faculty,
                                    arm_id=f"{spec.prefix}{i}", question=f"q{i}",
                                    watch_terms=["kettle"],
                                    refractory_s=spec.opportunity_refractory_s)
            for i in range(spec.arm_cap)]
    #: a full set of fresh arms: no newcomer is stronger, and no call is made
    assert loom.prepare(store, now, spec) is None
    #: one arm has faded under a newcomer's salience: the pass runs ...
    faded = dict(store.get("state", keys[1])["json"], salience=0.2)
    store.set("state", keys[1], {"json": faded}, writer="test")
    pass_ = loom.prepare(store, now, spec)
    assert pass_ is not None and pass_.displace == keys[1], pass_
    out = loom.apply(store, now, {"realization": "he waits for the kettle",
                                  "beat_ids": ids, "watch_terms": ["kettle"]}, pass_)
    #: ... the newcomer is armed and the weakest is let go, the set still full
    assert out["armed"] and out.get("displaced") == keys[1], out
    assert store.get("state", keys[1])["json"]["status"] == "archived"
    assert len(residents.live_arms(store, spec.prefix, now)) == spec.arm_cap


# ------------------------------------------------------ counts: curiosity ADD_MAX 3


def test_C5_EVERY_NEW_QUESTION_OF_THE_NIGHT_COMPETES_AND_NONE_GOES_ON_A_COUNT(
        store, monkeypatch):
    from mind import becoming, curiosity, residents
    day = _dt.datetime.fromtimestamp(seeded_now(store), ZoneInfo(DEFAULT_TZ)).date()
    ref = becoming.ref_epoch(day, tz=DEFAULT_TZ)
    old = [curiosity.add(store, q, now=ref - 600.0, salience=0.3)["key"]
           for q in ("when do tomatoes ripen", "how deep is the lake", "who built the bridge",
                     "what makes bread rise", "where do swallows winter",
                     "why is copper green", "how old is the cedar", "what keeps a kite up")]
    assert len(set(old)) == residents.ACTIVE_CAP
    new = [f"why does the {w} heron stand so still" for w in
           ("grey", "blue", "white", "small", "lone")]
    monkeypatch.setattr(becoming, "call_json", lambda *a, **k: (
        {"add": [{"question": q, "salience": 0.9} for q in new]}, ""))
    out = curiosity.nightly(store, None, day, tz=DEFAULT_TZ)
    #: all five were offered past the old three; none was refused on the count
    assert out["added"] == len(new) > curiosity.ADD_MAX, out
    open_q = {str(r.get("question")) for _k, r in curiosity.open_rows(store)}
    assert set(new) <= open_q, open_q
    #: BRIEF 568: and none of the older ones goes either -- the durable class
    #: has no cap; they compete by want at the gate, the weakest leave by decay
    assert len(open_q) == len(old) + len(new)


# ------------------------------- days: the family cooling 1-14 d, TAKEN_UP 14 d


def _family_items(at: float):
    state = agenda.empty_state()
    plain = agenda.Item(subject="the tide tables", origin="becoming", family="curiosity.tide")
    strong = agenda.Item(subject="the tide is the highest of the year", origin="becoming",
                         family="curiosity.tide",
                         value_asked=4.0 * agenda.VALUE_BY_ORIGIN["becoming"])
    for item in (plain, strong):
        agenda.add(state, item, now=at - 600.0)
    return state, plain, strong


def test_D1_A_COOLED_FAMILY_IS_PRESSURE_THAT_HALVES_IN_HOURS(store):
    raised = seeded_now(store) - 6 * HOUR
    state, plain, strong = _family_items(raised)
    agenda.note_family_raise(state, "curiosity.tide", now=raised)
    agenda.family_cool(state, "curiosity.tide", raised_ts=raised)
    at = raised + 6 * HOUR
    #: inside the old one-day step: the plain one is held by the family, named
    p_row = _row(state, plain.ident())
    assert agenda.family_blocked(state, p_row, now=at) == agenda.FAMILY_COOLING
    assert agenda.family_pressure(state, "curiosity.tide", now=at) > \
        agenda.item_want(state, p_row, now=at)
    #: a strong one of the same family is not held by it
    assert agenda.family_blocked(state, _row(state, strong.ident()), now=at) == ""
    #: and the plain one is due again inside the old day
    later = raised + 13 * HOUR
    assert agenda.due_refusal(state, p_row, now=later, moment=agenda.MOMENT_ANY) == ""


def test_D1_A_TAKEN_UP_FAMILY_IS_PRESSURE_NOT_FOURTEEN_DAYS(store):
    raised = seeded_now(store) - 6 * HOUR
    state, plain, _strong = _family_items(raised)
    agenda.note_family_raise(state, "curiosity.tide", now=raised)
    agenda.family_take_up(state, "curiosity.tide", raised_ts=raised, at=raised + 60.0)
    p_row = _row(state, plain.ident())
    assert agenda.family_blocked(state, p_row, now=raised + 1 * DAY) == agenda.FAMILY_TAKEN_UP
    #: four days on, inside the old fourteen, the pressure is under a plain want
    assert agenda.family_blocked(state, p_row, now=raised + 4 * DAY) == ""


# ------------------------------------------------------ days: a ritual fired today


def test_D2_A_BEAT_FIRED_THIS_MORNING_IS_PRESSURE_NOT_THE_CALENDAR_DAY(store):
    from mind import rituals
    morning = _morning(store) - 0.5 * HOUR                       # 08:00 local
    claimed = rituals.claim(store, now=morning, present=["ryan"])
    assert claimed is not None and claimed["id"] == "morning-greeting", claimed
    rituals.honor(store, claimed["fire_id"], now=morning + 60.0, spoken="Good morning.")
    later = morning + 2 * HOUR
    #: two hours on, the plain beat is held by its own firing, the pressure over its want
    assert rituals.claim(store, now=later, present=["ryan"]) is None
    row = rituals.find(rituals.load(store), "morning-greeting")
    assert rituals.fired_pressure(row, later) > rituals.ritual_want(row) == 1.0
    #: a beat its faculty ranks three times the default is claimed again
    state = rituals.load(store)
    rituals.find(state, "morning-greeting")["priority"] = 3 * rituals.DEFAULT_PRIORITY
    rituals.save(store, state)
    again = rituals.claim(store, now=later + 60.0, present=["ryan"])
    assert again is not None and again["id"] == "morning-greeting", again


# ------------------------------------------- days: EPSILON_PER_PERSON_DAY's day


def test_D3_THE_EXPLORATION_BUDGET_HAS_NO_DAY_BOUNDARY(store):
    from brain.social import moment as moment_mod

    class _Always:
        def random(self) -> float:
            return 0.0

    #: 23:00 UTC on the seeded day; two hours later is the next UTC day
    late = (seeded_now(store) // DAY) * DAY + 23 * HOUR
    wall = [late]
    m = moment_mod.Moment(store, relay=None, clock=lambda: 1000.0, wall=lambda: wall[0])
    g = moment_mod.Gate(store, m, clock=lambda: 1000.0, wall=lambda: wall[0], rng=_Always())
    assert g._epsilon("id:Ryan") is True
    wall[0] = late + 2 * HOUR
    assert int(wall[0] // DAY) != int(late // DAY)
    #: past midnight the old budget was new; the last decision's pressure holds it
    assert g._epsilon("id:Ryan") is False
    assert g.epsilon_pressure("id:Ryan") > moment_mod.EPSILON_WANT
    wall[0] = late + 13 * HOUR
    assert g._epsilon("id:Ryan") is True


# -------------------------------------- days: the subconscious's met-today filing


@pytest.mark.asyncio
async def test_D4_A_STRONG_CONNECT_ON_A_MET_WANT_PASSES_AND_A_PLAIN_ONE_IS_FILED(tmp_path):
    from mind import curiosity

    from .test_457_the_subconscious_notices import bench, rows, sc, sev
    from .test_457_the_subconscious_notices import seeded_now as now_of

    with Store.open(tmp_path / "bench-486-d4.db") as st:
        mod = sc()
        now = now_of(st)
        key = curiosity.add(st, "what is the black box with the antenna on the shelf?",
                            now=now)["key"]
        fac, gw, box = bench(st, [])
        q1 = mod.want_id("q", key)

        async def one(text: str, line: str, strength: int, at: float) -> None:
            box[0] = at
            gw.replies = [{"thought": line, "kind": "connect", "strength": strength,
                           "touches": "", "meets": q1, "feeling": ""}]
            sev(st, text)
            await fac.run()
            if fac._task is not None:
                await fac._task

        await one("Ryan takes the black box down", "the antenna box has a screen", 6, now)
        #: a plain connect at once after is filed met, the pressure over its want
        await one("Ryan turns the box over", "its little screen glows green", 6, now)
        assert [r["filed"] for r in rows(st)] == [None, "met"]
        state = fac._state()
        assert fac.met_pressure(state, q1, now=now) > mod.met_want(6)
        #: a connect the model holds at full strength passes the same minute
        await one("Ryan holds the box to his ear", "the radio in the box is playing a song",
                  10, now)
        assert [r["filed"] for r in rows(st)][-1] is None, rows(st)[-1]
