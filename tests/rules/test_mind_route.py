"""Route's rules: the pressure formula, five dampers, three gains, four gates.

`docs/rules/mind-affect.md` section 5 (rules 126-148). Rule ids are in each
docstring as `[rules N, M]`.

The property the whole section turns on is asserted first: affect is a gain,
never a source. "never-alone-sufficient is STRUCTURAL -- no drive => drive_net
0 => act_p 0" (2026-06-22).
"""

from __future__ import annotations

import datetime as _dt
from zoneinfo import ZoneInfo

import pytest
from brain.store import Store
from mind.route import Bid, Context

from mind import route

TZ = ZoneInfo("America/Vancouver")


def at(hour: int, minute: int = 0, *, day: int = 7) -> float:
    return _dt.datetime(2026, 9, day, hour, minute, tzinfo=TZ).timestamp()


NOON = at(12)
NIGHT = at(3)
COLD = route.cold_start(NOON - 10 * 3600)   # far enough back that recency is spent


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as handle:
        yield handle


def ctx(**kwargs):
    kwargs.setdefault("now", NOON)
    return Context(**kwargs)


# ------------------------------------------------------------- constants


def test_constants():
    """[rules 126, 127, 128, 130, 131, 132, 133, 134, 136, 137, 138, 139] the numbers."""
    assert (route.PRESSURE_HALFLIFE_S, route.PRESSURE_FLOOR) == (300, 0.05)
    assert (route.PRESSURE_CAP, route.BIND_BONUS) == (20, 12)
    assert (route.ESCALATE_PRESSURE, route.ACT_BID) == (14, 16)
    assert (route.W_RECENCY, route.ACT_RECOVER_S) == (40, 600)
    assert route.W_QUIET == 22
    assert (route.W_TOLD_SILENT, route.TOLD_SILENT_HL_S, route.TOLD_SILENT_FLOOR) == (26, 600, 0.1)
    assert (route.W_CONVERSING, route.CONVERSING_WINDOW_S) == (20, 10)
    assert (route.W_RESTING, route.REST_FRESH_S) == (22, 90)
    assert route.FEEL_REFRACT_S == 45
    assert (route.DEEP_NIGHT_START, route.DEEP_NIGHT_END) == (2, 6)
    assert (route.NEED_GATE_FLOOR, route.G_NEED) == (0.30, 0.45)
    assert route.G_MOOD == 0.50
    assert (route.K_TASTE, route.TASTE_CONF_SOLO) == (0.40, 0.8)


def test_act_bid_clears_theta_on_its_own():
    """[rule 128] "> theta, so a bare bid fires": 16 > 14."""
    assert route.ACT_BID > route.ESCALATE_PRESSURE


def test_recency_damper_fully_suppresses_a_just_fired_act():
    """[rule 130] ">= ACT_BID+PRESSURE_CAP, so a just-fired act is fully suppressed"."""
    assert route.W_RECENCY >= route.ACT_BID + route.PRESSURE_CAP


# -------------------------------------------------------------- pressure


def test_pressure_decays_and_drops():
    """[rule 126] one half-life is 300 s; anything under 0.05 is dropped."""
    out = route.decay_pressure({"social": 8.0, "play": 0.08}, NOON + 300, NOON)
    assert out["social"] == pytest.approx(4.0)
    assert "play" not in out


def test_zero_is_a_valid_last_tick():
    """[rule 126] "NOT `or now` -- 0.0 is falsy (the recurring init trap)".

    With `last_tick_at = 0.0` the elapsed time is enormous and everything
    decays away; with `None` (never ticked) nothing decays at all. A truthiness
    test would confuse the two.
    """
    assert route.decay_pressure({"social": 8.0}, NOON, 0.0) == {}
    assert route.decay_pressure({"social": 8.0}, NOON, None) == {"social": 8.0}


def test_add_pressure_caps_damps_and_bonuses():
    """[rule 127] the cap, the damped tick, and the bind bonus."""
    pressure = {}
    route.add_pressure(pressure, "social", 5.0)
    assert pressure["social"] == 5.0
    route.add_pressure(pressure, "social", 100.0)
    assert pressure["social"] == route.PRESSURE_CAP
    damped = {}
    route.add_pressure(damped, "play", 9.0, damp=True)
    assert damped["play"] == 0.0
    bound = {}
    route.add_pressure(bound, "play", 3.0, bind=True)
    assert bound["play"] == 3.0 + route.BIND_BONUS


# --------------------------------------------------------------- dampers


@pytest.mark.parametrize(
    ("dt", "expected"),
    [(0, 40.0), (300, 20.0), (600, 0.0), (1200, 0.0)],
)
def test_recency_damper_ramps_off(dt, expected):
    """[rule 130] the refractory decays linearly over ten minutes."""
    damp = route.dampers(
        NOON, last_act_at=NOON - dt, quiet=False, addressed=False, addressed_strong=False,
        told_silent_at=None, last_turn_at=None, lane=None, resting_depth=0.0)
    assert damp.recency == pytest.approx(expected)


def test_quiet_damper_lifts_on_a_plain_address():
    """[rule 131] "strong: only a near-maxed sustained pull overcomes it;
    addressed lifts it"."""
    kwargs = dict(last_act_at=None, told_silent_at=None, last_turn_at=None, lane=None,
                  resting_depth=0.0, addressed_strong=False)
    assert route.dampers(NIGHT, quiet=True, addressed=False, **kwargs).quiet == 22
    assert route.dampers(NIGHT, quiet=True, addressed=True, **kwargs).quiet == 0


@pytest.mark.parametrize(
    ("dt", "expected"),
    [(0, 26.0), (600, 13.0), (1200, 6.5), (4800, 0.1015625), (5400, 0.0)],
)
def test_told_silent_fades(dt, expected):
    """[rule 132] "~10 min to fade, ~30 min to clear"; zeroed under 0.1.

    The last two rows are the floor: at eight half-lives the damper is still
    0.10, and at nine it crosses under 0.1 and is zeroed outright, so a
    told-silent never leaves a hundredth of a point behind for ever.
    """
    damp = route.dampers(
        NOON, last_act_at=None, quiet=False, addressed=False, addressed_strong=False,
        told_silent_at=NOON - dt, last_turn_at=None, lane=None, resting_depth=0.0)
    assert damp.told_silent == pytest.approx(expected)


def test_told_silent_is_lifted_only_by_a_strong_address():
    """[rule 132] "zero when addressed_strong"."""
    damp = route.dampers(
        NOON, last_act_at=None, quiet=False, addressed=True, addressed_strong=True,
        told_silent_at=NOON, last_turn_at=None, lane=None, resting_depth=0.0)
    assert damp.told_silent == 0


def test_conversing_damper_is_lane_bound_and_never_lifted():
    """[rule 133] "a lift fired the IV once per turn (the 'butting in' Ryan saw)"."""
    kwargs = dict(last_act_at=None, quiet=False, told_silent_at=None, resting_depth=0.0)
    assert route.dampers(NOON, addressed=True, addressed_strong=True, last_turn_at=NOON - 5,
                         lane="connection", **kwargs).conversing == 20
    assert route.dampers(NOON, addressed=False, addressed_strong=False, last_turn_at=NOON - 5,
                         lane="stimulation", **kwargs).conversing == 0
    assert route.dampers(NOON, addressed=False, addressed_strong=False, last_turn_at=NOON - 11,
                         lane="connection", **kwargs).conversing == 0


def test_resting_damper_scales_with_depth():
    """[rule 134] "matches quiet (22) at full depth, deliberately ... never a veto"."""
    for depth, expected in ((0.0, 0.0), (0.5, 11.0), (1.0, 22.0)):
        damp = route.dampers(
            NOON, last_act_at=None, quiet=False, addressed=False, addressed_strong=False,
            told_silent_at=None, last_turn_at=None, lane=None, resting_depth=depth)
        assert damp.resting == pytest.approx(expected)


def test_resting_depth_reader():
    """[rule 134] `state.rest` when enabled and fresher than 90 s, else zero."""
    fresh = {"enabled": True, "depth": 0.7,
             "ts": _iso(NOON - 10)}
    assert route.resting_depth(fresh, NOON) == pytest.approx(0.7)
    assert route.resting_depth({**fresh, "ts": _iso(NOON - 200)}, NOON) == 0.0
    assert route.resting_depth({**fresh, "enabled": False}, NOON) == 0.0
    assert route.resting_depth(None, NOON) == 0.0


@pytest.mark.parametrize(
    ("kwargs", "why"),
    [
        (dict(last_act_at=NOON, quiet=False, addressed=False, addressed_strong=False,
              told_silent_at=None, last_turn_at=None, lane=None, resting_depth=0.0), "refractory"),
        (dict(last_act_at=None, quiet=True, addressed=False, addressed_strong=False,
              told_silent_at=None, last_turn_at=None, lane=None, resting_depth=0.0),
         "quiet_hours"),
        (dict(last_act_at=None, quiet=False, addressed=False, addressed_strong=False,
              told_silent_at=NOON, last_turn_at=None, lane=None, resting_depth=0.0),
         "told_silent"),
        (dict(last_act_at=None, quiet=False, addressed=False, addressed_strong=False,
              told_silent_at=None, last_turn_at=NOON, lane="connection", resting_depth=0.0),
         "in_conversation"),
        (dict(last_act_at=None, quiet=False, addressed=False, addressed_strong=False,
              told_silent_at=None, last_turn_at=None, lane=None, resting_depth=1.0), "resting"),
        (dict(last_act_at=None, quiet=False, addressed=False, addressed_strong=False,
              told_silent_at=None, last_turn_at=None, lane=None, resting_depth=0.0), None),
    ],
)
def test_dampers_why(kwargs, why):
    """[rule 135] the largest damper gets the blame, and none is None."""
    assert route.dampers(NOON, **kwargs).why == why


def test_five_dampers_not_four():
    """[discrepancy 4] the design doc lists four; `resting` arrived 2026-07-07."""
    assert set(route.Dampers().as_dict()) == {
        "recency", "quiet", "told_silent", "conversing", "resting", "total", "why",
    }


# ----------------------------------------------------------------- gains


@pytest.mark.parametrize(
    ("drive", "lane"),
    [("social", "connection"), ("care", "connection"), ("restless", "stimulation"),
     ("play", "stimulation"), ("curiosity", "stimulation"), ("calm", None)],
)
def test_lane_of_drive(drive, lane):
    """[rule 137] `LANE_OF_DRIVE`, and `growth` has no drive that reaches it."""
    assert route.LANE_OF_DRIVE[drive] == lane
    assert "growth" not in route.LANE_OF_DRIVE.values()


@pytest.mark.parametrize(
    ("level", "expected"),
    [(0.0, 0.0), (0.30, 0.0), (0.80, 0.45 * 0.5), (1.0, 0.45 * 0.7)],
)
def test_need_gain_above_the_floor(level, expected):
    """[rule 137] only the part of the level above 0.30 is a drive."""
    gain, lane = route.need_gain("social", {"connection": level}, now=NOON)
    assert gain == pytest.approx(expected)
    assert lane == "connection"


@pytest.mark.parametrize(
    ("dt", "factor"),
    [(0, 0.0), (300, 0.5), (600, 1.0), (5000, 1.0)],
)
def test_need_gain_ramps_after_an_act(dt, factor):
    """[rule 137] the lane's gain recovers over `ACT_RECOVER_S` after it acted."""
    gain, _ = route.need_gain(
        "social", {"connection": 1.0}, now=NOON, need_acted_at={"connection": NOON - dt})
    assert gain == pytest.approx(0.45 * 0.7 * factor)


def test_mood_gain_is_readiness():
    """[rule 138] `g_mood = mult * 0.50 * readiness`, and it can be negative."""
    assert route.mood_gain(1.0) == pytest.approx(0.5)
    assert route.mood_gain(-1.0) == pytest.approx(-0.5)
    assert route.mood_gain(0.5, pressure_mult_mood=2.0) == pytest.approx(0.5)


@pytest.mark.parametrize(
    ("offered", "cls", "corroborated", "conf", "expected"),
    [
        (True, "situation", True, 0.5, 0.4 * 0.8 * 0.5),
        (True, "situation", False, 0.5, 0.0),        # D2: uncorroborated and under 0.8
        (True, "situation", False, 0.8, 0.4 * 0.8 * 0.8),
        (False, "situation", True, 0.9, 0.0),        # not offered this tick
        (True, "theme", True, 0.9, 0.0),             # only `situation` drives the gate
    ],
)
def test_taste_gain(offered, cls, corroborated, conf, expected):
    """[rule 139] "D2: uncorroborated recognition never drives the gate"."""
    out = route.taste_gain(stored_charge=0.8, recognition_conf=conf, offered_this_tick=offered,
                           concept_class=cls, corroborated=corroborated)
    assert out == pytest.approx(expected)


def test_quiet_clamp_re_attributes_the_trio():
    """[rule 140] "the displayed/A-B trio always sums to affect_mult"."""
    gains = route.Gains(need=0.4, mood=0.2, taste=0.2, lane="connection")
    clamped = route.clamp_gains(gains, quiet=True, addressed_strong=False)
    assert clamped.total == 0.0
    assert (clamped.need, clamped.mood, clamped.taste) == (0.0, 0.0, 0.0)

    negative = route.Gains(need=0.2, mood=-0.6, taste=0.0)
    still = route.clamp_gains(negative, quiet=True, addressed_strong=False)
    assert still.total == pytest.approx(-0.4)
    assert still.need + still.mood + still.taste == pytest.approx(still.total)

    lifted = route.clamp_gains(gains, quiet=True, addressed_strong=True)
    assert lifted.total == pytest.approx(0.8)


def test_two_address_flags_gate_the_same_night():
    """[discrepancy 4] the damper lifts on `addressed`, the clamp on `addressed_strong`.

    Carried as found: a plain address lifts the quiet *damper* (rule 131) while
    the quiet *gain clamp* (rule 140) needs a strong one.
    """
    kwargs = dict(last_act_at=None, told_silent_at=None, last_turn_at=None, lane=None,
                  resting_depth=0.0, addressed_strong=False)
    assert route.dampers(NIGHT, quiet=True, addressed=True, **kwargs).quiet == 0
    gains = route.Gains(need=0.5)
    assert route.clamp_gains(gains, quiet=True, addressed_strong=False).total == 0.0


# ----------------------------------------------------------------- gates


def test_hard_gates():
    """[rule 136] deep night, a live call, a private moment, and the feel refractory.

    "the daily act cap was REMOVED per Ryan (2026-06-13: 'I don't want a cap on
    acting')" -- there is no fifth gate.
    """
    assert route.gates(NIGHT, addressed_strong=False).deep_night is True
    assert route.gates(NIGHT, addressed_strong=True).deep_night is False
    assert route.gates(NOON, addressed_strong=False).deep_night is False
    assert route.gates(NOON, addressed_strong=False, live_call=True).blocked == "live_call"
    assert route.gates(NOON, addressed_strong=False, private_moment=True).blocked == (
        "private_moment"
    )
    assert route.gates(NOON, addressed_strong=True, private_moment=True).blocked is None
    assert route.gates(NOON, addressed_strong=False, last_feel_at=NOON - 44).feel_refractory
    assert not route.gates(NOON, addressed_strong=False, last_feel_at=NOON - 46).feel_refractory
    assert "acts_today" not in route.Gates().__dict__


# --------------------------------------------------------------- resolve


def test_no_drive_no_act():
    """[rule 129] "never-alone-sufficient is STRUCTURAL": affect is only a gain."""
    out = route.resolve(dict(COLD), Bid(drive="social", salience=0.0, suggest="note"),
                        ctx(readiness=1.0, need_levels={"connection": 1.0}))
    assert out["drive_net"] <= 0
    assert out["act_pressure"] == 0.0
    assert out["tier"] == "note"


def test_a_bare_act_bid_fires():
    """[rules 128, 129, 141] bid 16 over theta 14, with the dampers spent."""
    out = route.resolve(dict(COLD), Bid(drive="social", salience=0.0, suggest="act"), ctx())
    assert out["ready"] is True
    assert out["tier"] == "act"
    assert out["act_pressure"] == pytest.approx(route.ACT_BID)


def test_a_just_fired_act_is_suppressed():
    """[rules 130, 141] the recency damper takes the whole bid, and the note says why."""
    state = dict(COLD, last_act_at=NOON)
    out = route.resolve(state, Bid(drive="social", salience=5.0, suggest="act"), ctx())
    assert out["tier"] == "note"
    assert out["why"] == "refractory"


def test_a_gated_act_becomes_a_note_naming_the_gate():
    """[rule 141] "act->note (gated: ...)"."""
    out = route.resolve(dict(COLD), Bid(drive="social", suggest="act"),
                        ctx(now=NIGHT, quiet=True))
    assert out["tier"] == "note"
    assert out["why"] == "act->note (gated: deep_night)"


def test_muted_when_the_multiplier_is_zero():
    """[rule 141] "muted" when `act_mult <= 0`, before any damper is blamed."""
    out = route.resolve(dict(COLD), Bid(drive="social", suggest="act"), ctx(act_mult=0.0))
    assert (out["tier"], out["why"]) == ("note", "muted")


def test_a_note_escalates_when_the_pressure_is_there():
    """[rule 141] "escalation should fire on a NOVEL tick, not a reworded repeat"."""
    state = dict(COLD, pressure={"social": 14.0}, last_tick_at=NOON)
    out = route.resolve(state, Bid(drive="social", salience=2.0, suggest="note"), ctx())
    assert (out["tier"], out["why"]) == ("act", "escalate")

    damped = route.resolve(state, Bid(drive="social", salience=2.0, suggest="note",
                                      damp_pressure=True), ctx())
    assert damped["tier"] == "note"


def test_feel_is_held_inside_the_refractory():
    """[rules 136, 141] a feel inside 45 s is held, not felt."""
    state = dict(COLD, last_feel_at=NOON - 10)
    out = route.resolve(state, Bid(drive="play", suggest="feel"), ctx())
    assert (out["tier"], out["why"]) == ("hold", "feel_refractory")
    free = route.resolve(dict(COLD, last_feel_at=NOON - 100),
                         Bid(drive="play", suggest="feel"), ctx())
    assert free["tier"] == "feel"


def test_affect_multiplies_an_existing_drive():
    """[rules 129, 137, 138] the same bid, with and without the gains."""
    flat = route.resolve(dict(COLD), Bid(drive="social", salience=1.0, suggest="act"), ctx())
    lifted = route.resolve(
        dict(COLD), Bid(drive="social", salience=1.0, suggest="act"),
        ctx(readiness=1.0, need_levels={"connection": 1.0}))
    assert lifted["act_pressure"] > flat["act_pressure"]
    assert lifted["affect_mult"] == pytest.approx(0.5 + 0.45 * 0.7)


def test_apply_decision_discharges_the_drive():
    """[rule 142] "discharge the drive's pressure on a wake"."""
    state = dict(COLD, pressure={"social": 10.0}, last_tick_at=NOON)
    bid = Bid(drive="social", salience=6.0, suggest="act")
    decision = route.resolve(state, bid, ctx())
    route.apply_decision(state, decision, bid, NOON)
    assert state["pressure"]["social"] == 0.0
    assert state["acts"] == 1
    assert state["last_act_at"] == NOON

    note_state = dict(COLD, last_tick_at=NOON)
    note_bid = Bid(drive="social", salience=0.1, suggest="note")
    route.apply_decision(note_state, route.resolve(note_state, note_bid, ctx()), note_bid, NOON)
    assert note_state["notes"] == 1


# ------------------------------------------------------------ feel and cold


@pytest.mark.parametrize(
    ("drive", "expected"),
    [
        ("social", (0.15, 0.05, "affectionate")),
        ("care", (0.05, 0.05, "thinking")),
        ("curiosity", (0.05, 0.10, "curious")),
        ("play", (0.20, 0.15, "excited")),
        ("restless", (-0.05, 0.15, "focused")),
        ("calm", (0.0, -0.10, "happy")),
        ("something else", (0.05, 0.0, "thinking")),
    ],
)
def test_feel_affect_map(drive, expected):
    """[rule 143] the feel channel's (dv, da, tag). Reason not recorded."""
    out = route.feel_effect(drive, 5.0, "an impulse")
    assert (round(out["dv"], 6), round(out["da"], 6), out["tag"]) == expected
    assert out["nuance"] == "an impulse"


@pytest.mark.parametrize(
    ("salience", "scale"),
    [(0.0, 0.4), (2.0, 0.4), (5.0, 1.0), (7.0, 1.4), (100.0, 1.4)],
)
def test_feel_salience_scale(salience, scale):
    """[rule 143] `clamp(salience / 5, 0.4, 1.4)`."""
    assert route.feel_effect("play", salience, "")["dv"] == pytest.approx(0.20 * scale)


def test_cold_start_cannot_wake_on_the_first_tick():
    """[rule 144] "a torn/missing state file can't ... let the first present tick wake"."""
    state = route.cold_start(NOON)
    out = route.resolve(state, Bid(drive="social", salience=5.0, suggest="act"), ctx())
    assert out["dampers"]["recency"] == route.W_RECENCY
    assert out["tier"] == "note"
    assert route.cold_start()["last_act_at"] == float("-inf")


# --------------------------------------------------------------- intents


def test_intent_ledger_ttl_cap_and_key():
    """[rule 145] "20 min: a stated intent older than this can't bind"."""
    state = {"intents": []}
    route.add_intent(state, now=NOON, speaker="ryan", text="I'll water the plants",
                     intent="water the plants")
    assert state["intents"][0]["_key"] == "i ll water the plants"[:40]
    route.add_intent(state, now=NOON + 60, speaker="ryan", text="I'll water the plants",
                     intent="water the plants")
    assert len(state["intents"]) == 1                     # refreshed by key
    for index in range(20):
        route.add_intent(state, now=NOON + 100 + index, speaker="ryan",
                         text=f"thing {index}", intent=f"thing {index}")
    assert len(state["intents"]) == route.INTENT_MAX

    stale = {"intents": [{"ts": NOON - 2000, "_key": "old", "intent": "old", "fired": False}]}
    route.add_intent(stale, now=NOON, speaker="ryan", text="new", intent="new")
    assert [i["_key"] for i in stale["intents"]] == ["new"]


@pytest.mark.parametrize(
    ("intent", "observed", "matched"),
    [
        ("water the plants", "watering the plants now", True),   # whole-word overlap
        ("make a cup", "made a mug", True),                      # class synonym
        ("feed the cats", "feeding the cat", True),              # stem match
        ("water the plants", "reading a book", False),
    ],
)
def test_intent_matching(intent, observed, matched):
    """[rule 146] "binds were 0/26 in a week ... Validated live 2026-06-13"."""
    state = {"intents": [{"ts": NOON, "_key": "k", "intent": intent, "fired": False}]}
    assert (route.match_intent(state, observed, NOON) is not None) is matched


def test_intent_fires_once():
    """[rule 145] a fired intent is pruned, not left to match twice."""
    state = {"intents": [{"ts": NOON, "_key": "k", "intent": "water the plants", "fired": False}]}
    assert route.match_intent(state, "watering the plants", NOON) is not None
    route.fire_intent(state, "k", NOON)
    assert route.match_intent(state, "watering the plants", NOON) is None


def test_expired_intents_do_not_bind():
    """[rule 145] the twenty-minute decay guard."""
    state = {"intents": [{"ts": NOON - 1201, "_key": "k", "intent": "water the plants",
                          "fired": False}]}
    assert route.match_intent(state, "watering the plants", NOON) is None


@pytest.mark.parametrize(
    ("text", "cue"),
    [
        ("I'll do it tomorrow", "tomorrow"),
        ("let's talk tonight", "tonight"),
        ("next week maybe", "next week"),
        ("on Saturday then", "saturday"),
        ("September 12 works", "date"),
        ("I'll do it now", None),
    ],
)
def test_durable_cue(text, cue):
    """[rule 147] "review #16: intent follow-through" -- what makes one durable."""
    assert route.has_deferred_cue(text) == cue


def test_durable_ledger_caps_at_thirty():
    """[rule 147] cap 30, status open, the text and intent truncated."""
    durable = {}
    for index in range(35):
        route.add_durable(durable, now=NOON + index, date="2026-09-07", speaker="ryan",
                          text="x" * 300, intent="y" * 200, when_hint="tomorrow")
    assert len(durable["intents"]) == route.DURABLE_MAX
    row = durable["intents"][0]
    assert (len(row["text"]), len(row["intent"])) == (200, 80)
    assert row["status"] == "open"


def test_legacy_act_refract_is_not_in_resolve():
    """[rule 148] "still bounds the deep_focus held-act flush"; `resolve` never reads it.

    The constant is recorded so the deep-focus flush can find it, and the name
    says it is legacy. Rule 148's port note is "drop from route".
    """
    assert route.ACT_REFRACT_S_LEGACY == 600
    source = (route.__file__ or "")
    with open(source, encoding="utf-8") as handle:
        body = handle.read().split("def resolve(", 1)[1].split("\ndef ", 1)[0]
    assert "ACT_REFRACT_S_LEGACY" not in body


# ------------------------------------------------------------------ tick


def test_tick_without_a_bid_only_decays(store):
    """[rule 126] a tick that reaches no appraiser still keeps the ledger honest."""
    store.set("state", "mind.route", {"json": dict(COLD, pressure={"social": 8.0},
                                                   last_tick_at=NOON)}, writer="test")
    out = route.tick(store, NOON + 300)
    assert out["tier"] == "hold"
    assert out["pressure"]["social"] == pytest.approx(4.0)
    assert store.get("state", "mind.route")["json"]["last_tick_at"] == NOON + 300


def test_tick_resolves_and_saves(store):
    """[rules 129, 142] the decision's shape is the one the job ledger carries."""
    store.set("state", "mind.route", {"json": dict(COLD)}, writer="test")
    decision = route.tick(store, NOON, bid=Bid(drive="social", salience=6.0, suggest="act"),
                          ctx=ctx())
    assert set(decision) >= {
        "tier", "decision", "why", "pressure", "act_pressure", "need_gain", "lane",
        "mood_gain", "taste_gain", "affect_mult", "dampers", "gates",
    }
    saved = store.get("state", "mind.route")["json"]
    assert saved["acts"] == 1
    assert saved["affect_mult"] == decision["affect_mult"]


def test_bind_is_an_intent_ledger_row(store):
    """[rules 145, 146] the bind lands in `ledger` with `source = "intent"`.

    The *spoken* intent, never soma's robot on/off intent, which is a `soma`
    row (`docs/contracts/store.md`).
    """
    route.record_bind(store, now=NOON, intent={"speaker": "ryan", "intent": "water the plants",
                                               "_key": "k"}, observed="watering the plants")
    rows = store.query("ledger", where={"source": "intent"})
    assert len(rows) == 1
    assert rows[0]["json"]["event"] == "bind"
    assert rows[0]["writer"] == "mind.route"


def test_route_has_no_nightly_half_the_intentions_faculty_owns_rule_147(store):
    """[rule 147] the durable ledger is reconciled by the `intentions` faculty,
    not by route.

    Task 20 Part B.1: rule 147's reconcile is `intentions.reconcile_durable`,
    registered at ORDER 54, and s4.5 puts it in becoming because it reads the
    digest -- which route does not. The task 15 stub that raised here is gone.
    """
    from mind import faculties, intentions

    assert not hasattr(route, "nightly")
    assert intentions.reconcile_durable is not None
    assert "intentions" in faculties.ORDER


def _iso(epoch: float) -> str:
    return (
        _dt.datetime.fromtimestamp(epoch, _dt.UTC)
        .isoformat(timespec="milliseconds")
        .replace("+00:00", "Z")
    )
