"""Mood's rules, table-driven from `docs/rules/mind-affect.md` section 1.

Every test names the rule ids it covers in its docstring as `[rules N, M]`;
`docs/results/14-mind-slice-1.md` Part A's coverage table is built from those
markers, so a rule with no test is visible rather than assumed.

Nothing here reads a clock: `AT` is a fixed local timestamp and every duration
is added to it by hand. The store is a real SQLite file in `tmp_path`, so the
`state` row and the `ledger` source are asserted against the real schema.
"""

from __future__ import annotations

import datetime as _dt
from zoneinfo import ZoneInfo

import pytest
from brain.store import Store
from mind.common import clamp

from mind import mood

TZ = ZoneInfo("America/Vancouver")


def at(hour: int, minute: int = 0, *, day: int = 7) -> float:
    """A local wall-clock time in September 2026, as epoch seconds."""
    return _dt.datetime(2026, 9, day, hour, minute, tzinfo=TZ).timestamp()


AT = at(15)  # 15:00 local: the circadian peak, so the cosine is exactly CIRC_CENTER+AMP


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as handle:
        yield handle


# ------------------------------------------------------------ core affect


def test_core_constants():
    """[rules 1, 2, 3, 5, 6, 7, 8, 15, 21, 23, 33, 34] the verbatim numbers.

    Discrepancy 9: these arrived in one June snapshot with no rationale and the
    spec they cite is absent, so the table *is* the reason. A change here is a
    change to the personality and has to be argued in the rules document first.
    """
    assert mood.BASE_V == 0.28
    assert (mood.V_FLOOR, mood.V_CEIL) == (-0.5, 1.0)
    assert (mood.A_FLOOR, mood.A_CEIL) == (0.0, 1.0)
    assert mood.HL_VALENCE_MIN == 240
    assert mood.HL_AROUSAL_MIN == 90
    assert mood.HL_OFFSET_MIN == 480
    assert mood.HL_DAY_OFFSET_MIN == 1080
    assert mood.NUDGE_CAP == 0.5
    assert mood.DAY_OFFSET_V_RANGE == (-0.20, 0.12)
    assert mood.DAY_OFFSET_A_RANGE == (-0.22, 0.12)
    assert mood.EPISODE_FLOOR == 0.08
    assert mood.EPISODE_DOMINANT == 0.20


@pytest.mark.parametrize(
    ("hour", "expected"),
    [(15.0, 0.69), (3.0, 0.15), (9.0, 0.42), (21.0, 0.42)],
)
def test_circadian(hour, expected):
    """[rule 4] center 0.42, amp 0.27, peak 15:00, range 0.15 to 0.69."""
    assert mood.circadian(hour) == pytest.approx(expected, abs=1e-9)


@pytest.mark.parametrize(
    ("cur", "d", "baseline", "expected"),
    [
        (0.28, 0.2, 0.28, 0.48),        # at baseline: full effect
        (0.9, 0.2, 0.28, 0.9 + 0.2 * (1.0 - 0.9) / (1.0 - 0.28)),  # near the ceiling: damped
        (1.0, 0.2, 0.28, 1.0),          # pinned: nothing more gets in
        (-0.5, -0.2, 0.28, -0.5),       # pinned low the other way
        (0.0, -0.2, 0.28, 0.0 - 0.2 * (0.0 + 0.5) / (0.28 + 0.5)),
        (0.5, 0.0, 0.28, 0.5),          # a zero delta is a no-op
    ],
)
def test_soft_add(cur, d, baseline, expected):
    """[rule 16] the saturating add, which is why negatives can form at all.

    "mood used to pin at the +1.0 ceiling, so negatives could never form and
    'restless' (needs v<0.30) was unreachable".
    """
    assert mood.soft_add(cur, d, baseline, mood.V_FLOOR, mood.V_CEIL) == pytest.approx(expected)


def test_valence_baseline_layers():
    """[rules 9, 12, 37] every term of the valence baseline, one at a time."""
    assert mood.valence_baseline() == pytest.approx(mood.BASE_V)
    assert mood.valence_baseline(alone=True) == pytest.approx(mood.BASE_V + mood.ALONE_VALENCE)
    assert mood.valence_baseline(bored=1.0) == pytest.approx(mood.BASE_V + mood.BORED_V_PULL)
    assert mood.valence_baseline(frustration=1.0) == pytest.approx(mood.BASE_V + mood.FRUST_V_PULL)
    assert mood.valence_baseline(offset=-0.2, day_offset_v=0.1) == pytest.approx(
        mood.BASE_V - 0.2 + 0.1
    )
    assert (mood.ALONE_VALENCE, mood.ALONE_AFTER_S) == (-0.08, 3600)


def test_arousal_baseline_is_keyed_up():
    """[rules 10, 37] restlessness raises arousal; it never sedates it."""
    base = mood.arousal_baseline(15)
    assert mood.arousal_baseline(15, bored=1.0) > base
    assert mood.arousal_baseline(15, frustration=1.0) > mood.arousal_baseline(15, bored=1.0)
    assert (mood.BORED_A_RISE, mood.FRUST_A_RISE) == (0.06, 0.18)


def test_decay_pulls_to_baseline_on_its_own_clock():
    """[rule 13] one `dt`, four half-lives, and the ranges are clamped."""
    state = mood.fresh_state(AT, alone=False)
    state["valence"] = 1.0
    state["arousal"] = 1.0
    state["valence_baseline_offset"] = 0.4
    state["day_offset_v"] = 0.12
    mood.decay_state(state, AT + 240 * 60, vb=0.28, ab=0.42)
    assert state["valence"] == pytest.approx(0.28 + (1.0 - 0.28) * 0.5)          # one valence HL
    assert state["arousal"] == pytest.approx(0.42 + (1.0 - 0.42) * 0.5 ** (240 / 90))
    assert state["valence_baseline_offset"] == pytest.approx(0.4 * 0.5 ** (240 / 480))
    assert state["day_offset_v"] == pytest.approx(0.12 * 0.5 ** (240 / 1080))
    assert state["ts"] == AT + 240 * 60


@pytest.mark.parametrize(
    ("dv", "da", "offset", "cleared"),
    [
        (0.0, 0.0, 0.0, True),
        (0.05, 0.0, 0.0, True),
        (0.07, 0.0, 0.0, False),   # 0.06 is the valence edge
        (0.0, 0.09, 0.0, False),   # 0.08 is the arousal edge
        (0.0, 0.0, 0.03, False),   # any offset at 0.03 holds the explanation
    ],
)
def test_why_clearing(dv, da, offset, cleared):
    """[rule 14] "clearing here would strip the explanation for a mood that's
    still visibly shifted"."""
    state = mood.fresh_state(AT, alone=False)
    state["why"] = "something happened"
    state["valence"] = 0.28 + dv
    state["arousal"] = 0.42 + da
    state["valence_baseline_offset"] = offset
    mood.maybe_clear_why(state, 0.28, 0.42)
    assert (state["why"] == "") is cleared


def test_nudge_clamps_rings_and_stamps_the_day():
    """[rules 15, 17, 18] the cap, the ten-entry ring, the per-day accumulator."""
    state = mood.fresh_state(AT, alone=False)
    mood.nudge(state, 5.0, -5.0, now=AT, vb=0.28, ab=0.42, reason="huge", source="manual")
    assert state["recent_nudges"][-1]["dv"] == mood.NUDGE_CAP
    assert state["recent_nudges"][-1]["da"] == -mood.NUDGE_CAP
    assert state["why"] == "huge"
    for index in range(12):
        mood.nudge(state, 0.01, 0.0, now=AT, vb=0.28, ab=0.42, source=f"s{index}")
    assert len(state["recent_nudges"]) == mood.RECENT_NUDGES_MAX


def test_reflective_source_firewall():
    """[rules 18, 19] a reflective source moves the mood and never the day.

    "REFLECTIVE-SOURCE FIREWALL ... a confabulated regret stamps every moment
    admitted today".
    """
    day = _dt.datetime.fromtimestamp(AT, TZ).strftime("%Y-%m-%d")
    state = mood.fresh_state(AT, alone=False)
    mood.nudge(state, 0.2, 0.0, now=AT, vb=0.28, ab=0.42, source="replay")
    assert state["day_felt"][day] == 0.0
    assert state["valence"] > mood.BASE_V
    slow = state["slow_valence"]
    mood.nudge(state, 0.2, 0.0, now=AT, vb=0.28, ab=0.42, source="music")
    #: BRIEF 847: the day takes what the slow layer took, not what was asked
    #: (above the baseline the saturating add takes less than 0.2).
    assert state["day_felt"][day] == pytest.approx(state["slow_valence"] - slow)
    assert 0.0 < state["day_felt"][day] < 0.2
    #: TASK 183: ONE owner, so this is about the IMPORT GRAPH and not the
    #: members -- restating them here would be the second literal copy 183
    #: removed. The membership is asserted once, in
    #: `tests/rules/test_reflective_sources_owner.py`, in the architecture's
    #: words. Identity and not equality: two frozensets that are equal today
    #: can diverge tomorrow, and the point of an owner is that there is
    #: nothing to diverge from.
    from mind import common
    from mind import residents as residents_mod

    assert mood.REFLECTIVE_SOURCES is common.REFLECTIVE_SOURCES
    assert residents_mod.REFLECTIVE_SOURCES is common.REFLECTIVE_SOURCES


def test_day_felt_pruned_to_fourteen():
    """[rule 18] fourteen days of felt valence, and no more."""
    state = mood.fresh_state(AT, alone=False)
    for day in range(1, 20):
        mood.nudge(state, 0.05, 0.0, now=at(12, day=day), vb=0.28, ab=0.42, source="music")
    assert len(state["day_felt"]) == mood.DAY_FELT_DAYS


def test_day_dv_never_uses_today_for_a_past_day():
    """[rule 20] a stored day is the stored value; a past day with none is 0."""
    state = mood.fresh_state(AT, alone=False)
    state["day_felt"] = {"2026-09-05": 0.5}
    state["valence"] = 0.28 + 0.4
    assert mood.day_dv(state, "2026-09-05", now=AT, vb=0.28) == 0.5
    assert mood.day_dv(state, "2026-09-01", now=AT, vb=0.28) == 0.0
    assert mood.day_dv(state, "2026-09-07", now=AT, vb=0.28) == pytest.approx(1.0)


def test_day_offset_clamps():
    """[rule 23] Becoming's verdict, clamped and truncated. (Rules 21-22's
    rebalance was removed by brief 626: it never had a caller.)"""
    state = mood.fresh_state(AT, alone=False)
    mood.apply_day_offset(state, -9.0, 9.0, "x" * 200, AT)
    assert len(state["why"]) == mood.WHY_CHARS
    assert state["day_offset_v"] == mood.DAY_OFFSET_V_RANGE[0]
    assert state["day_offset_a"] == mood.DAY_OFFSET_A_RANGE[1]


def test_fresh_state():
    """[rule 24] valence at rest, arousal on the cosine, `empty_since` if alone."""
    state = mood.fresh_state(AT, alone=True)
    assert state["valence"] == mood.BASE_V
    assert state["arousal"] == pytest.approx(mood.circadian(15))
    assert state["empty_since"] == AT
    assert mood.fresh_state(AT, alone=False)["empty_since"] is None
    assert state["last_engaged_at"] == AT  # rule 39: "fresh state isn't instantly 'bored'"


# ------------------------------------------------------------ presence


@pytest.mark.parametrize(
    ("warmth", "preset", "nudge_value"),
    [
        (0.5, "arrival_warm", (0.20, 0.22)),
        (0.3, "arrival_warm", (0.20, 0.22)),
        (0.0, "arrival", (0.12, 0.18)),
        (-0.1, "arrival_cool", (0.0, 0.10)),
        (-0.5, "arrival_cool", (0.0, 0.10)),
        (None, "unknown", (0.0, 0.15)),
    ],
)
def test_arrival_presets(warmth, preset, nudge_value):
    """[rules 26, 27] "a warm/familiar face arriving brightens more" (C1)."""
    assert mood.arrival_preset(warmth) == preset
    assert mood.PRESET_NUDGES[preset] == nudge_value
    assert preset in mood.ARRIVAL_EPISODES


def test_departure_nudge_and_presence_prev(store):
    """[rules 28, 29] a known name that has gone is a departure; unknowns are not."""
    room = {"ts": _iso(AT), "camera_ok": True, "people": 1, "unknowns": 0, "names": ["ryan"]}
    store.set("state", "room_now", {"json": room}, writer="test")
    mood.tick(store, AT, inputs=mood.MoodInputs(present=("ryan",)))
    state = store.get("state", "mind.mood")["json"]
    assert state["presence_prev"] == ["ryan"]

    later = AT + 900
    result = mood.tick(store, later, inputs=mood.MoodInputs(present=()))
    assert result["presence_prev"] == []
    departure = [n for n in result["recent_nudges"] if n["source"] == "tick"]
    assert departure and departure[-1]["da"] == mood.N_DEPARTURE[1]
    assert departure[-1]["reason"] == "the room's quiet now"


# ------------------------------------------------------------- episodes


def test_emotion_tags_are_the_closed_set():
    """[rule 30] "internal vocabulary == the output's closed set"."""
    assert len(mood.EMOTION_TAGS) == 11
    assert set(mood.EMOTION_TAGS) == {
        "happy", "sad", "surprised", "curious", "thinking", "confused",
        "excited", "affectionate", "sleepy", "focused", "angry",
    }
    state = mood.fresh_state(AT, alone=False)
    mood.raise_episode(state, "smug", 0.9, now=AT)
    assert state["episodes"] == {}


def test_episode_build_saturates():
    """[rule 31] "re-firing deepens but saturates"; nuance is kept if none is given."""
    state = mood.fresh_state(AT, alone=False)
    mood.raise_episode(state, "happy", 0.5, now=AT, nuance="a" * 200, source="manual")
    assert state["episodes"]["happy"]["intensity"] == 0.5
    assert len(state["episodes"]["happy"]["nuance"]) == mood.NUANCE_CHARS
    mood.raise_episode(state, "happy", 0.5, now=AT, source="manual")
    assert state["episodes"]["happy"]["intensity"] == pytest.approx(0.75)
    assert state["episodes"]["happy"]["nuance"] == "a" * mood.NUANCE_CHARS


@pytest.mark.parametrize(
    ("source", "half_life"),
    [
        ("presence", 10), ("object", 12), ("ritual", 12), ("curiosity", 30),
        ("goals", 35), ("manual", 30), ("appraise", 40), ("replay", 20),
        ("appraise:frustrated", 40), ("appraise:cool", 40), ("inner_voice", 45),
        (None, 45), ("", 45),
    ],
)
def test_episode_half_lives(source, half_life):
    """[rule 32] exact source, then the prefix before ':', then 45."""
    assert mood.episode_half_life(source) == half_life


def test_episode_decay_and_floor():
    """[rule 33] an episode decays at its own half-life and dies below 0.08."""
    state = mood.fresh_state(AT, alone=False)
    mood.raise_episode(state, "happy", 0.4, now=AT, source="presence")
    mood.decay_episodes(state, AT + 10 * 60)
    assert state["episodes"]["happy"]["intensity"] == pytest.approx(0.2)
    mood.decay_episodes(state, AT + 40 * 60)
    assert "happy" not in state["episodes"]


def test_dominant_and_suggested_emotion():
    """[rules 34, 35] the dominant episode is the suggested emotion, or nothing."""
    episodes = {"happy": {"intensity": 0.19}, "sad": {"intensity": 0.0}}
    assert mood.dominant(episodes) is None
    episodes["happy"]["intensity"] = 0.2
    assert mood.dominant(episodes) == "happy"
    episodes["sad"] = {"intensity": 0.5}
    assert mood.dominant(episodes) == "sad"


# --------------------------------------------------- boredom and frustration


@pytest.mark.parametrize(
    ("idle_min", "hour", "bored", "frust"),
    [
        (0, 12, 0.0, 0.0),
        (75, 12, 0.0, 0.0),
        (142.5, 12, 0.5, 0.0),
        (210, 12, 1.0, 0.0),
        (315, 12, 1.0, 0.5),
        (420, 12, 1.0, 1.0),
        (600, 12, 1.0, 1.0),
        (600, 22, 0.0, 0.0),   # night: both zero
        (600, 3, 0.0, 0.0),
    ],
)
def test_boredom_ramps(idle_min, hour, bored, frust):
    """[rules 36, 104] the two ramps and the 21:00-06:00 silence."""
    assert mood.bored_frustration(idle_min, hour) == (pytest.approx(bored), pytest.approx(frust))


def test_frustration_episode():
    """[rule 38] "restless -> frustrated, not sad": the angry episode, clamped."""
    assert mood.FRUST_EPISODE_K == 0.55
    for frust, expected in ((0.1, 0.12), (0.5, 0.275), (1.0, 0.55), (2.0, 0.7)):
        assert clamp(frust * mood.FRUST_EPISODE_K, 0.12, 0.7) == pytest.approx(expected)


def test_engaged_recently_ignores_the_absence_of_engagement():
    """[rules 39, 40] "Appraise/boredom/tick sources DON'T count"."""
    state = mood.fresh_state(AT, alone=False)
    mood.raise_episode(state, "sad", 0.3, now=AT, source="appraise:ignored")
    assert mood.engaged_recently(state, AT + 60) is False
    mood.raise_episode(state, "happy", 0.3, now=AT, source="presence")
    assert mood.engaged_recently(state, AT + 60) is True
    assert mood.engaged_recently(state, AT + mood.ENGAGE_FRESH_S + 1) is False


def test_mark_engaged_has_no_other_effect():
    """[rule 41] the op resets the clock and touches nothing else."""
    state = mood.fresh_state(AT, alone=False)
    before = {k: v for k, v in state.items() if k != "last_engaged_at"}
    mood.mark_engaged(state, AT + 5000)
    assert state["last_engaged_at"] == AT + 5000
    assert {k: v for k, v in state.items() if k != "last_engaged_at"} == before


# ------------------------------------------------------ standing appraisal


def _inputs(**kwargs):
    return mood.MoodInputs(**kwargs)


def test_appraisal_order_first_match_wins():
    """[rules 42, 43, 44, 45, 46, 47, 48] one episode per tick, in source order."""
    state = mood.fresh_state(AT, alone=False)
    people = {"sam": mood.Person(display="Sam", warmth=-0.2)}

    # 42 cool company beats everything below it.
    cool = mood.standing_appraisal(
        state, _inputs(present=("sam",), people=people,
                       focus_goal=mood.Goal("the base", AT - 86400)), AT)
    assert (cool.tag, cool.source) == ("focused", "appraise:cool")

    # 43 a fresh focus goal with anyone present.
    goal = mood.standing_appraisal(
        state, _inputs(present=("ryan",), focus_goal=mood.Goal("the base", AT - 86400)), AT)
    assert (goal.tag, goal.source, goal.nuance) == ("focused", "appraise:goal", "deep in the base")

    # 44 a stalled goal, presence irrelevant.
    stalled = mood.standing_appraisal(
        state, _inputs(focus_goal=mood.Goal("the base", AT - 5 * 86400)), AT)
    assert (stalled.tag, stalled.source) == ("confused", "appraise:goalstall")

    # 45 here together, but quiet.
    quiet_state = dict(state, last_engaged_at=AT - 46 * 60)
    ignored = mood.standing_appraisal(quiet_state, _inputs(present=("ryan",)), AT)
    assert (ignored.tag, ignored.intensity, ignored.source) == ("sad", 0.16, "appraise:ignored")

    # 46 a missed regular, with the tri-state guard.
    alone_state = dict(state, empty_since=AT - 3 * 3600)
    regulars = {
        "ryan": mood.Person(display="Ryan", warmth=0.9, cadence_days=1.0, last_seen=AT - 3 * 86400)
    }
    miss = mood.standing_appraisal(alone_state, _inputs(people=regulars), AT)
    assert (miss.tag, miss.nuance) == ("sad", "miss Ryan")
    seen = {"ryan": mood.Person(display="Ryan", warmth=0.9, cadence_days=1.0,
                                last_seen=AT - 3 * 86400, identity_state="uncertain")}
    assert mood.standing_appraisal(alone_state, _inputs(people=seen), AT) is None

    # 47 alone at night, nobody missed.
    night = mood.standing_appraisal(alone_state, _inputs(), at(22))
    assert (night.tag, night.intensity, night.source) == ("sleepy", 0.18, "appraise:night")

    # 48 a live curiosity, last.
    curious = mood.standing_appraisal(
        state, _inputs(curiosity_salience=0.6, curiosity_question="q" * 60), AT)
    assert curious.tag == "curious"
    assert curious.nuance == "still wondering: " + "q" * mood.CURIOSITY_QUESTION_CHARS
    assert mood.standing_appraisal(state, _inputs(curiosity_salience=0.59), AT) is None


# ------------------------------------------------------- objects and music


def test_music_track_change_nudge():
    """[rules 50, 51, 53] one impulse per change, and only above the charge floor.

    "The Smile +0.20 -> +0.08; a -0.6 dislike -> -0.24", which is what
    `MUSIC_V_GAIN` 0.40 does to the resolved charge.
    """
    state = mood.fresh_state(AT, alone=False)
    smile = _inputs(track="the smile|wall of eyes", track_label="The Smile — Wall of Eyes",
                    charge=lambda key: 0.2)
    assert mood.music_change(state, smile, AT, vb=0.28, ab=0.42) is None  # first sight only seeds
    assert state["last_track"] == "the smile|wall of eyes"
    changed = _inputs(track="the smile|bending hectic", track_label="The Smile — Bending Hectic",
                      charge=lambda key: 0.2)
    dv, da = mood.music_change(state, changed, AT + 60, vb=0.28, ab=0.42)
    assert (dv, da) == (pytest.approx(0.08), pytest.approx(0.024))
    assert state["recent_nudges"][-1]["reason"].startswith("into ")

    lukewarm = _inputs(track="x|y", track_label="X", charge=lambda key: 0.11)
    assert mood.music_change(state, lukewarm, AT + 120, vb=0.28, ab=0.42) is None
    assert state["last_track"] == "x|y"  # updated regardless


def test_object_appraisal_seeds_then_cools_down():
    """[rules 49, 52] first sight seeds, a liked class fires once, then waits
    under its pressure (BRIEF 484 (10); was an hour)."""
    state = mood.fresh_state(AT, alone=False)
    charge = {"teapot": 0.8}.get
    seed = _inputs(objects=("teapot",), charge=lambda k: charge(k) or 0.0)
    assert mood.object_appraisal(state, seed, AT, vb=0.28, ab=0.42) is None

    state["last_objects"] = ["floor"]  # a baseline without the teapot (829)
    fired = mood.object_appraisal(state, seed, AT + 60, vb=0.28, ab=0.42)
    assert (fired.tag, fired.source) == ("affectionate", "object")
    assert fired.intensity == pytest.approx(0.4)

    state["last_objects"] = []
    assert mood.object_appraisal(state, seed, AT + 120, vb=0.28, ab=0.42) is None  # pressure (484)
    assert state["object_held"]["held_by"] == mood.OBJECT_BAR
    state["last_objects"] = []
    again = mood.object_appraisal(state, seed, AT + mood.OBJECT_HL_S + 120, vb=0.28, ab=0.42)
    assert again is not None

    weak = _inputs(objects=("bowl",), charge=lambda k: 0.29)
    state["last_objects"] = []
    assert mood.object_appraisal(state, weak, AT + 8000, vb=0.28, ab=0.42) is None
    assert mood.object_appraisal(state, _inputs(objects=None), AT, vb=0.28, ab=0.42) is None


def test_object_appraisal_negative_is_confused():
    """[rule 52] a disliked class reads confused, and the nudge is signed."""
    state = mood.fresh_state(AT, alone=False)
    state["last_objects"] = ["floor"]  # a baseline without the clock (829)
    fired = mood.object_appraisal(
        state, _inputs(objects=("clock",), charge=lambda k: -0.8), AT, vb=0.28, ab=0.42)
    assert fired.tag == "confused"
    assert state["recent_nudges"][-1]["dv"] == pytest.approx(-0.8 * mood.OBJECT_V_GAIN)


def test_association_ledger_is_gone():
    """[rules 54, 55, 56] the co-occurrence ledger is dropped (discrepancy 1).

    "the affect_assoc CO-OCCURRENCE ledger is deliberately NOT imported
    (2026-06-22, Ryan) ... every frequent object (bowl, teapot, a PHANTOM
    wall_clock) drifts to +0.9". Nothing in the port writes or reads it.
    """
    state = mood.fresh_state(AT, alone=False)
    assert "affect_assoc" not in state
    assert not [name for name in dir(mood) if "assoc" in name.lower()]


@pytest.mark.parametrize(
    ("tag", "intensity", "nuance", "expected"),
    [
        ("sad", 0.5, "the wall clock again", ("wall clock", "object", -0.5)),
        ("angry", 0.9, "wall clock", ("wall clock", "object", -0.6)),   # clamped at 0.6
        ("angry", 0.1, "wall clock", None),                             # below 0.25
        ("happy", 0.9, "wall clock", None),                             # positives don't capture
        ("sad", 0.5, "nothing in particular", None),
    ],
)
def test_dislike_capture(tag, intensity, nuance, expected):
    """[rule 57] "positive episodes don't capture"; the taste write is what remains."""
    assert mood.dislike_capture(tag, intensity, nuance, objects=["wall clock"]) == expected


# --------------------------------------------------------------- stance


def test_stance_vector_and_documented_error():
    """[rules 58, 59, 60, 63] readiness, approach, warmth, talk, and their bands.

    Rule 58 carries a *known* error: at the arousal ceiling steady-state
    readiness "settles slightly NEGATIVE (~-0.14 worst case)", "accepted".
    """
    out = mood.stance(mood.BASE_V, mood.circadian(15), hour=15)
    assert out["vector"]["readiness"] == pytest.approx(0.0)
    assert out["vector"]["approach"] == pytest.approx(0.0)
    assert out["vector"]["warmth"] == pytest.approx(0.5)
    assert out["vector"]["talk"] == pytest.approx(0.5)
    assert out["line"] == ""

    bright = mood.stance(mood.BASE_V + 0.3, mood.circadian(15) + 0.35, hour=15)
    assert bright["vector"]["readiness"] == pytest.approx(1.0)
    assert bright["vector"]["approach"] == pytest.approx(1.0)
    assert bright["bands"] == {
        "readiness": "high", "approach": "high", "warmth": "high", "talk": "high",
    }
    assert bright["vector"]["talk"] == pytest.approx(1.0)


def test_stance_readiness_is_boredom_free():
    """[rule 58] the boredom and frustration rises are removed before readiness."""
    hour, bored = 15, 1.0
    arousal = mood.arousal_baseline(hour, bored=bored)
    out = mood.stance(mood.BASE_V, arousal, hour=hour, bored=bored)
    assert out["vector"]["readiness"] == pytest.approx(0.0)


@pytest.mark.parametrize("tag", sorted(mood.STANCE_DELTA))
def test_stance_targets(tag):
    """[rules 61, 62] every tag's targets, and `sad` never mutes readiness."""
    out = mood.stance(mood.BASE_V, mood.circadian(15), hour=15,
                      episode=(tag, mood.STANCE_FULL_INTENSITY))
    for dim, target in mood.STANCE_DELTA[tag].items():
        assert out["vector"][dim] == pytest.approx(target)
    if tag == "sad":
        assert "readiness" not in mood.STANCE_DELTA["sad"]


def test_stance_blend_is_partial_below_full_intensity():
    """[rule 61] `blend = min(1, intensity / 0.6)`."""
    out = mood.stance(mood.BASE_V, mood.circadian(15), hour=15, episode=("sad", 0.3))
    assert out["vector"]["warmth"] == pytest.approx(0.5 + 0.5 * (0.1 - 0.5))


def test_stance_line_is_imperative():
    """[rule 64] "Imperative, NOT permission (Ryan 2026-06-22, 'too soft')"."""
    keyed = mood.stance(mood.BASE_V + 0.3, mood.circadian(15) + 0.35, hour=15)
    assert keyed["line"] == (
        "Keyed up — say what you notice; don't sit on it · Warm — lead with it, openly"
    )
    low = mood.stance(mood.BASE_V - 0.3, mood.circadian(15) - 0.35, hour=15)
    assert low["line"] == (
        "Low energy — be sparse; a line or nothing, and don't perform · "
        "Guarded — keep your distance; don't volunteer warmth you don't feel"
    )


def test_stance_staleness_constant():
    """[rule 65] 22 minutes, and the neutral stance a stale consumer falls back to.

    The *application* is the self block's (task 14 Part B); the constant and
    the fallback vector are carried here so there is one copy.
    """
    assert mood.MOOD_STALE_S == 22 * 60
    assert mood.NEUTRAL_STANCE == {"readiness": 0.0, "approach": 0.0, "warmth": 0.5, "talk": 0.5}


# ------------------------------------------------------- label and line


@pytest.mark.parametrize(
    ("valence", "arousal", "bored", "label", "energy", "lean"),
    [
        (0.3, 0.1, 0.0, "drowsy", "winding down", "sleepy"),
        (-0.2, 0.1, 0.0, "weary", "winding down", "sleepy"),
        (0.2, 0.5, 0.5, "restless", "moderate", "thinking"),
        (0.5, 0.7, 0.0, "bright", "lively", "excited"),
        #: BRIEF 848: the neutral cells sit about the rest (`BASE_V`), not below it.
        (0.28, 0.7, 0.0, "alert", "lively", "curious"),
        (-0.3, 0.7, 0.0, "angry", "lively", "angry"),
        (0.5, 0.5, 0.0, "content", "moderate", "happy"),
        (0.28, 0.5, 0.0, "steady", "moderate", "curious"),
        (-0.3, 0.5, 0.0, "irritable", "moderate", "angry"),
        (0.5, 0.3, 0.0, "mellow", "quiet", "affectionate"),
        (0.28, 0.3, 0.0, "subdued", "quiet", "thinking"),
        (-0.3, 0.3, 0.0, "sullen", "quiet", "sad"),
    ],
)
def test_label_grid(valence, arousal, bored, label, energy, lean):
    """[rules 66, 67, 68, 69] the night band, the restless label, the 3x3 grid."""
    out = mood.label_grid(valence, arousal, bored)
    assert (out["label"], out["energy"], out["lean"][0]) == (label, energy, lean)


def test_restless_needs_all_three_conditions():
    """[rule 68] "a core-affect LABEL, not a 12th emotion tag"."""
    assert mood.label_grid(0.2, 0.5, 0.29)["label"] != "restless"
    assert mood.label_grid(0.31, 0.5, 0.5)["label"] != "restless"
    assert mood.label_grid(0.2, 0.73, 0.5)["label"] != "restless"


@pytest.mark.parametrize(
    ("kwargs", "expected"),
    [
        (dict(valence=0.28, arousal=0.5, label="steady", energy="moderate", lean=["curious"],
              why=None, episode=("happy", "a good morning")),
         "Mood: happy — a good morning; underneath, steady, awake"),
        (dict(valence=0.6, arousal=0.5, label="content", energy="moderate", lean=["happy"],
              why=None, episode=("happy", None)),
         "Mood: happy; underneath, happy, awake"),
        (dict(valence=0.28, arousal=0.5, label="steady", energy="moderate", lean=["curious"],
              why="", episode=None),
         "Mood: steady, awake"),  # BRIEF 848: at rest, the neutral word
        (dict(valence=0.28, arousal=0.5, label="steady", energy="moderate", lean=["curious"],
              why="nothing's pulling at me", episode=None),
         "Mood: steady, awake — nothing's pulling at me"),
        (dict(valence=0.7, arousal=0.5, label="content", energy="moderate", lean=["happy"],
              why=None, episode=None),
         "Mood: bright, awake (leaning happy)"),
        (dict(valence=0.28, arousal=0.1, label="drowsy", energy="winding down", lean=["sleepy"],
              why=None, episode=None),
         "Mood: subdued, drowsy (leaning sleepy)"),
    ],
)
def test_mood_line(kwargs, expected):
    """[rule 70] the one line the blocks print, in all six of its shapes.

    BRIEF 629: in `feel_words` (a word per tenth of each scale) rather than
    the grid's label and energy, the episode always with what is underneath."""
    assert mood.mood_line(**kwargs) == expected


# ------------------------------------------------------------ the tick


def _iso(epoch: float) -> str:
    return (
        _dt.datetime.fromtimestamp(epoch, _dt.UTC)
        .isoformat(timespec="milliseconds")
        .replace("+00:00", "Z")
    )


def test_tick_writes_the_state_row_and_the_history_ledger(store):
    """[rules 13, 35, 71] one `state` row, one `ledger` row per tick.

    Rule 71's port note is "re-derive as a store table": `mood_history.jsonl`
    is a `ledger` row with `source = "mood"`, which is what `drives.chronic`
    reads back.
    """
    state = mood.tick(store, AT, inputs=mood.MoodInputs(present=("ryan",),
                                                        drives={"social": 0.4}))
    row = store.get("state", "mind.mood")
    assert row["writer"] == "mind.mood"
    assert row["json"]["mood_line"].startswith("Mood: ")
    assert row["json"]["drives"] == {"social": 0.4}

    ledger = store.query("ledger", where={"source": "mood"})
    assert len(ledger) == 1
    payload = ledger[0]["json"]
    assert payload["event"] == "mood_history"
    #: TASK 212: `circadian_mult` -- the night curve's divisor the `drives`
    #: beside it grew under, read through `state.mind.drives`. `None` here
    #: because this tick's `MoodInputs` were built by hand and carry none,
    #: which is the honest reading for a row with no drives row behind it.
    #: TASK 338: `growth_sources` -- the growth need's two counts and its
    #: newest stamp, read through the same `state.mind.drives` row. `None` for
    #: the same reason `circadian_mult` is: these inputs were built by hand and
    #: carry none, and a row with no drives row behind it must not publish a
    #: measured-looking empty ledger.
    #: BRIEF 627: `v`/`a` are the felt mood, and its two layers ride beside.
    #: BRIEF 847: the line's word and felt words, and the tick's moves.
    assert set(payload) == {"event", "ts", "v", "a", "label", "bored", "r",
                            "drives", "circadian_mult", "growth_sources",
                            "v_slow", "a_slow", "v_fast", "a_fast",
                            "word", "feel", "moves", "alone_flat"}  # 848 (3)
    assert payload["circadian_mult"] is None, payload["circadian_mult"]
    assert payload["growth_sources"] is None, payload["growth_sources"]
    assert payload["drives"] == {"social": 0.4}
    assert state["suggested_emotion"] in ("", *mood.EMOTION_TAGS)


def test_tick_is_alone_after_an_hour_and_bored_after_seventy_five_minutes(store):
    """[rules 12, 36, 39] the empty room, then the ramp, on a fake clock."""
    mood.tick(store, at(9), inputs=mood.MoodInputs(present=()))
    assert store.get("state", "mind.mood")["json"]["empty_since"] == at(9)
    later = mood.tick(store, at(11), inputs=mood.MoodInputs(present=()))
    assert later["bored"] > 0
    assert later["frustration"] == 0
    much_later = mood.tick(store, at(16), inputs=mood.MoodInputs(present=()))
    assert much_later["bored"] == 1.0
    assert much_later["frustration"] > 0
    assert "angry" in much_later["episodes"]


def test_mood_has_no_nightly_half_the_mood_integrate_faculty_owns_rule_23(store):
    """[rule 23] the day offset is written by `becoming.nightly_mood`.

    Task 20 Part B.1: rule 23's own source line names becoming as the caller
    ("caller becoming.py:340, 364-365"), and the `mood_integrate` faculty is
    that call. The task 15 stub that raised here is gone; what remains is
    `apply_day_offset`, which becoming calls.
    """
    from mind import faculties

    assert not hasattr(mood, "nightly")
    assert hasattr(mood, "apply_day_offset")
    assert "mood_integrate" in faculties.ORDER


# ------------------------------------------- 192 step 0a: the drives producer


def _history_rows(store):
    """The `mood_history` rows as the ledger actually holds them."""
    import json as _json

    out = []
    for row in store.query("ledger", where={"source": mood.LEDGER_SOURCE},
                           order="id asc"):
        payload = row["json"]
        if isinstance(payload, str):
            payload = _json.loads(payload)
        if isinstance(payload, dict) and payload.get("event") == "mood_history":
            out.append(payload)
    return out


def test_THE_TICK_WRITES_A_NON_EMPTY_DRIVES_OBJECT(store):
    """**192 step 0a, driven through `tick` with no injected inputs.**

    `$.drives` was an empty object on 3,103 of 3,103 `mood_history` rows -- the
    entire life of the table, 2026-09-06 to 2026-10-15 -- with `$.v`, `$.a`,
    `$.label` and `$.bored` populated on every one as the control.

    The row writer was NEVER at fault: `history_row` already wrote the key.
    `read_inputs` omitted the `drives=` argument, so `MoodInputs.drives` took
    its `None` default on every tick ever run and the assignment was skipped.
    A declared field with NO PRODUCER -- `Gate.decide`-has-no-caller, hiding in
    a dataclass default where nothing fails and nothing is logged.

    So the arm calls `tick(store, AT)` with **no `inputs=`**, which is the
    production path and the only one that exercises the builder, and reads the
    row out of the ledger rather than a helper's return value. A test against
    `history_row` would have agreed with the fix and could never have found
    the fault, because `history_row` was always right.
    """
    from brain.mind_loop import residents

    residents.write_state(store, residents.DRIVES_STATE,
                          {"ts": AT, "levels": {"social": 0.25, "restless": 0.75,
                                                "competence": 0.5},
                           "chronic": {"social": 0.1}}, writer="test")

    mood.tick(store, AT)

    rows = _history_rows(store)
    assert len(rows) == 1, rows
    assert rows[0]["drives"] == {"social": 0.25, "restless": 0.75,
                                 "competence": 0.5}
    #: the four siblings that were populated throughout are still present, so
    #: this cannot pass by the row having changed shape underneath.
    for key in ("v", "a", "label", "bored"):
        assert key in rows[0], key


def test_AN_ABSENT_DRIVES_ROW_LEAVES_THE_TICK_FAILING_OPEN(store):
    """Every source in this builder fails open, and this one must too.

    With no `mind.drives` row the field stays None and the row keeps the
    pre-192 shape exactly. That is what makes the change safe to publish on a
    box whose unit restarts into the working tree.
    """
    assert mood.read_inputs(store, AT).drives is None
    mood.tick(store, AT)
    assert _history_rows(store)[0]["drives"] == {}


def test_AN_EMPTY_LEVELS_DICT_IS_NOT_A_READING(store):
    """`{}` means the drives engine wrote nothing, not that every drive is 0.0.

    Passing it through would overwrite a real reading with an absence and let
    `drives.chronic` average it -- relocating the fault instead of ending it.
    """
    from brain.mind_loop import residents

    residents.write_state(store, residents.DRIVES_STATE,
                          {"ts": AT, "levels": {}}, writer="test")
    assert mood.read_inputs(store, AT).drives is None
