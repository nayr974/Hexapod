"""BRIEF 698: how it feels scales how readily it speaks, at half strength.

Ryan's ruling (2026-11-29): "Wire in mood, but half the suggested effect."
`Gate._gain` was a flat 0.25 for a want whose person is present. It is now
0.25 times the three affect terms `mind/gate.py` computes (`mood_gain`,
`need_gain`, `taste_gain`), each as a factor `1 + AFFECT_SHARE x term`, so
the share of each term's designed excursion from 1.0 is one number
(`moment.AFFECT_SHARE`, 0.5). Absent and resting stay 0; a want with no
drive is refused at every mood (a gain times zero drive is zero).

BRIEF 698b moved the product from the aimed gain to every want's VALUE while
a known person is present (`tests/rules/test_698b_...`): the gain is the flat
0.25 again and the row's one affect term is `affect`. The terms, ranges and
night clamp here stand; an aimed remark's want is value x product x 1.25.

Every store here is a real `Store` under tmp_path; the rows are written by
`mind.common.write_state`, the writer the mind uses.
"""

from __future__ import annotations

import pytest
from brain.console import social_views
from brain.mind_loop import residents
from brain.social import moment as moment_mod
from brain.social import rows
from brain.store import Store
from mind.common import write_state

from mind import gate as gate_math
from mind import mood as mood_mod

from .test_social_gate import BASE_WALL, _Rest, build, candidate

#: Rung 4's floor today (696), against which the margins below are set.
FLOOR = moment_mod.RUNG_COST[rows.RUNG_WORDS]


def _hour(hour: int) -> float:
    """A wall instant at `hour` local (the robot's zone), derived, not typed."""
    import datetime as dt
    from zoneinfo import ZoneInfo

    from mind.common import DEFAULT_TZ

    day = dt.datetime.fromtimestamp(BASE_WALL, ZoneInfo(DEFAULT_TZ))
    return day.replace(hour=hour, minute=30, second=0, microsecond=0).timestamp()


#: `BASE_WALL` is 01:53 in the robot's zone, inside rule 140's night, so the
#: day's arithmetic is driven at 14:30 the same day.
DAY = _hour(14)


@pytest.fixture()
def store(tmp_path):
    """A real `Store` on tmp_path. Never the live one."""
    with Store.open(tmp_path / "bench-698.db") as handle:
        yield handle


def _feel(store, *, readiness: float | None = None, connection: float | None = None) -> None:
    if readiness is not None:
        write_state(store, mood_mod.STATE,
                    {"stance": {"vector": {"readiness": readiness}}}, writer="test")
    if connection is not None:
        write_state(store, residents.NEED_STATE,
                    {"levels": {"connection": connection}, "acted_at": {}}, writer="test")


def _remark(store, value: float, *, who: str | None = "id:Ryan", rest=None, present=None):
    now = [1000.0]
    _m, g = build(store, clock=lambda: now[0], seed=None, rest=rest)
    g._wall = lambda: DAY
    return g.decide(candidate(value=value, rung=rows.RUNG_WORDS, who=who),
                    episode="e698", present=["id:Ryan"] if present is None else present)


def test_the_share_is_one_named_number_at_half():
    assert moment_mod.AFFECT_SHARE == 0.5
    assert moment_mod.GAIN_PRESENT == 0.25
    #: The row the router read the need through, by its writer's name.
    assert moment_mod.NEED_STATE == residents.NEED_STATE


def test_each_terms_designed_and_halved_range():
    """Mood 0.5..1.5 designed, 0.75..1.25 here; need 1.0..1.315, 1.0..1.1575;
    taste 0.6..1.4, 0.8..1.2. The product 0.6..1.73625 at half."""
    t = moment_mod.affect_terms
    lo = t(mood={"stance": {"vector": {"readiness": -1.0}}}, need=None, now=DAY)
    hi = t(mood={"stance": {"vector": {"readiness": 1.0}}},
           need={"levels": {"connection": 1.0}}, now=DAY)
    assert lo["mood"] == pytest.approx(0.75) and hi["mood"] == pytest.approx(1.25)
    assert lo["need"] == pytest.approx(1.0) and hi["need"] == pytest.approx(1.1575)
    assert 1.0 + gate_math.mood_gain(1.0) == pytest.approx(1.5)
    assert 1.0 + gate_math.need_gain("social", {"connection": 1.0}, now=0.0)[0] \
        == pytest.approx(1.315)
    assert hi["product"] == pytest.approx(1.25 * 1.1575)


def test_at_the_top_of_readiness_a_want_that_just_fails_flat_is_afforded(store):
    """3.95 x 1.25 = 4.94 fails a floor of 5; at readiness +1 the value is
    x1.25 (698b) and 3.95 x 1.25 x 1.25 = 6.17 clears it."""
    flat = _remark(store, 3.95)
    assert flat["gain"] == pytest.approx(0.25) and flat["act"] is False, flat
    _feel(store, readiness=1.0)
    keyed = _remark(store, 3.95)
    assert keyed["gain"] == pytest.approx(0.25)
    assert keyed["affect"]["factor"] == pytest.approx(1.25)
    assert keyed["act"] is True, keyed


def test_it_is_at_half_strength_and_not_full(store):
    """3.0 would clear the floor at the design's full mood term (x 1.5:
    3.0 x 1.5 x 1.25 = 5.63) and is refused at half (3.0 x 1.25 x 1.25 =
    4.69). BRIEF 698b: on the value, the gain flat."""
    _feel(store, readiness=1.0)
    d = _remark(store, 3.0)
    assert 3.0 * (1.0 + gate_math.mood_gain(1.0)) * 1.25 > FLOOR
    assert d["act"] is False and d["why"] == "cost", d


def test_at_the_bottom_of_readiness_a_want_that_just_passes_flat_is_refused(store):
    """4.05 x 1.25 = 5.06 clears 5; at readiness -1 (698b, on the value),
    4.05 x 0.75 x 1.25 = 3.80."""
    assert _remark(store, 4.05)["act"] is True
    _feel(store, readiness=-1.0)
    flat_mood = _remark(store, 4.05)
    assert flat_mood["affect"]["factor"] == pytest.approx(0.75)
    assert flat_mood["act"] is False and flat_mood["why"] == "cost", flat_mood


def test_its_wish_for_company_makes_it_readier(store):
    """The connection need at 1.0: 3.95 x 1.1575 x 1.25 = 5.72 (698b)."""
    _feel(store, connection=1.0)
    d = _remark(store, 3.95)
    assert d["affect"]["need"] == pytest.approx(1.1575)
    assert d["act"] is True, d


@pytest.mark.parametrize("readiness", [-1.0, -0.5, 0.0, 0.5, 1.0])
def test_a_want_with_no_drive_is_refused_at_every_mood(store, readiness):
    _feel(store, readiness=readiness, connection=1.0)
    d = _remark(store, 0.0)
    assert d["drive"] == 0.0 and d["want"] == 0.0
    assert d["act"] is False and d["why"] == "no_drive", d


def test_resting_and_absent_stay_zero(store):
    _feel(store, readiness=1.0, connection=1.0)
    assert _remark(store, 3.95, rest=_Rest(0.3))["gain"] == 0.0
    assert _remark(store, 3.95, present=["id:Someone"])["gain"] == 0.0
    assert _remark(store, 3.95, who=None)["gain"] == 0.0


def test_the_taste_term_is_rule_139s_at_half():
    """BRIEF 707 moved the term's SOURCE (`mind.spent`); its arithmetic is
    rule 139's `K_TASTE x` a taste in (-1, 1), at `AFFECT_SHARE`: designed
    0.6..1.4, here 0.8..1.2."""
    t = moment_mod.affect_terms
    got = t(mood=None, need=None, now=DAY, taste={"taste": 0.5, "source": "record"})
    assert got["taste"] == pytest.approx(1.0 + 0.5 * gate_math.K_TASTE * 0.5)
    assert t(mood=None, need=None, now=DAY, taste={"taste": -1.0})["taste"] \
        == pytest.approx(0.8)


def test_the_row_carries_the_three_terms_and_the_console_shows_them(store):
    _feel(store, readiness=0.4, connection=0.8)
    d = _remark(store, 9.0)
    terms = d["affect"]
    assert set(terms) >= {"mood", "need", "taste", "product", "readiness"}
    assert terms["product"] == pytest.approx(terms["mood"] * terms["need"] * terms["taste"],
                                             abs=1e-3)
    choice = moment_mod.choice_of(candidate(value=9.0, rung=rows.RUNG_WORDS), d)
    assert choice["affect"] == terms and choice["gain"] == d["gain"]
    _standing, sentence = social_views.decision_sentence(
        "social.initiate", {"event": "social.initiate", "opening": "social.opening",
                            "decided": 1, "chosen": choice})
    for word in ("value 9", "floor 5", f"mood {terms['mood']:.2f}",
                 f"need {terms['need']:.2f}", f"taste {terms['taste']:.2f}",
                 f"x{terms['product']:.2f}"):
        assert word in sentence, sentence


# ------------------------------------------- rule 140: at night, only subtract


HIGH = {"mood": {"stance": {"vector": {"readiness": 1.0}}},
        "need": {"levels": {"connection": 1.0}}}
FLAT = {"mood": {"stance": {"vector": {"readiness": -1.0}}}, "need": None}


def test_at_night_affect_only_subtracts_by_the_routers_quiet_hours():
    """Rule 140 (`gate.clamp_gains`'s `quiet`, `mind.common.quiet_hours` as
    `route_effects.context_for` reads it): at night the product is capped at
    1.0, so a keyed-up mood with the need high gives the flat 0.25; a flat
    mood still subtracts; by day nothing changes."""
    from mind.common import quiet_hours

    night, day = _hour(2), _hour(14)
    assert quiet_hours(night) and not quiet_hours(day)
    t = moment_mod.affect_terms
    hi_n = t(**HIGH, now=night)
    hi_d = t(**HIGH, now=day)
    lo_n = t(**FLAT, now=night)
    lo_d = t(**FLAT, now=day)
    assert hi_n["product"] == pytest.approx(1.0) and hi_n["night"] is True
    assert hi_d["product"] == pytest.approx(1.25 * 1.1575) and hi_d["night"] is False
    assert lo_n["product"] == pytest.approx(0.75) == lo_d["product"]


def test_at_night_the_gate_gives_a_keyed_up_robot_the_flat_gain(store):
    _feel(store, readiness=1.0, connection=1.0)
    now = [1000.0]
    _m, g = build(store, clock=lambda: now[0], seed=None)
    g._wall = lambda: _hour(2)
    d = g.decide(candidate(value=3.95, rung=rows.RUNG_WORDS), episode="n",
                 present=["id:Ryan"])
    assert d["gain"] == pytest.approx(0.25) and d["act"] is False, d


# ---------------- a taste with no source says so (planning's amend, 2026-11-29)


def test_a_want_with_no_source_of_taste_is_one_and_says_none(store):
    """BRIEF 707: the appraiser stays retired and is no longer read; a want
    with neither a record nor an opinion reading is 1.0 and says `none`."""
    d = _remark(store, 3.95)
    assert d["affect"]["taste"] == pytest.approx(1.0)
    assert d["affect"]["taste_source"] == "none"


def test_speaking_up_says_where_the_taste_came_from(store):
    d = _remark(store, 9.0)
    choice = moment_mod.choice_of(candidate(value=9.0, rung=rows.RUNG_WORDS), d)
    _standing, sentence = social_views.decision_sentence(
        "social.initiate", {"event": "social.initiate", "opening": "social.opening",
                            "decided": 1, "chosen": choice})
    assert "taste 1.00 (none)" in sentence, sentence
