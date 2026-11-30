"""BRIEF 698b: how it feels scales every remark.

Ryan's ruling (2026-11-30): "1. Mood should scale every remark." 698's
affect product (mood, need and taste, each at `AFFECT_SHARE`, capped at 1.0
in quiet hours) reached only a want AIMED at a present person, through the
gain. It now multiplies the VALUE of every want of the robot's own while a
known person (`id:` or `anon:`) is present, aimed or not; the gain is the
flat `GAIN_PRESENT` again, so the product is applied once. An obligation and
a correction of its own reply are exempt; absent and resting stay as they
are; a drive that is zero at the want's own value is refused at every mood.
The row carries ONE affect term (`affect`): the product, its three factors
with their sources, why it applied, the factor and the value it made.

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

#: Rung 4's floor today (696), and an obligation's (its cost stands).
FLOOR = moment_mod.RUNG_COST[rows.RUNG_WORDS]
OBLIGATION_FLOOR = moment_mod.OBLIGATION_REMARK_COST
#: The halved mood factor at readiness +1 and -1, from the gate's own terms.
KEYED = 1.0 + moment_mod.AFFECT_SHARE * gate_math.mood_gain(1.0)
FLAT = 1.0 + moment_mod.AFFECT_SHARE * gate_math.mood_gain(-1.0)
FULL_KEYED = 1.0 + gate_math.mood_gain(1.0)
FULL_FLAT = 1.0 + gate_math.mood_gain(-1.0)


def _day() -> float:
    """14:30 local on `BASE_WALL`'s day (outside rule 140's night), derived."""
    import datetime as dt
    from zoneinfo import ZoneInfo

    from mind.common import DEFAULT_TZ

    day = dt.datetime.fromtimestamp(BASE_WALL, ZoneInfo(DEFAULT_TZ))
    return day.replace(hour=14, minute=30, second=0, microsecond=0).timestamp()


DAY = _day()


@pytest.fixture()
def store(tmp_path):
    """A real `Store` on tmp_path. Never the live one."""
    with Store.open(tmp_path / "bench-698b.db") as handle:
        yield handle


def _feel(store, *, readiness: float | None = None, connection: float | None = None,
          samples: int | None = None) -> None:
    if readiness is not None:
        write_state(store, mood_mod.STATE,
                    {"stance": {"vector": {"readiness": readiness}}}, writer="test")
    if connection is not None:
        write_state(store, residents.NEED_STATE,
                    {"levels": {"connection": connection}, "acted_at": {}}, writer="test")
    if samples is not None:
        write_state(store, residents.DRIVES_STATE,
                    {"social_sources": {"samples": samples, "newest_at": None}},
                    writer="test")


def _decide(store, cand, *, present=("id:Ryan",), rest=None, muted=False):
    now = [1000.0]
    _m, g = build(store, clock=lambda: now[0], seed=None, rest=rest)
    g._wall = lambda: DAY
    return g.decide(cand, episode="e698b", present=list(present), muted=muted)


def _unaimed(value: float):
    return candidate(value=value, rung=rows.RUNG_WORDS, who=None)


def test_the_constants_the_row_names():
    assert moment_mod.AFFECT_SHARE == 0.5
    assert moment_mod.GAIN_PRESENT == 0.25
    assert moment_mod.KNOWN_PREFIXES == ("id:", "anon:")
    assert moment_mod.DRIVES_STATE == residents.DRIVES_STATE
    assert moment_mod.known_present(["tr:7", "anon:450ed9"])
    assert not moment_mod.known_present(["tr:7", "id:", None])


# --------------------------------------- an unaimed remark, within the half range


def test_an_unaimed_remark_that_just_fails_flat_is_afforded_keyed_up(store):
    """Unaimed, so no gain: its want is its value. Just under the floor at a
    flat (neutral) mood; at readiness +1 the value is x1.25 and clears it."""
    value = FLOOR * 0.9
    assert value * KEYED > FLOOR
    flat = _decide(store, _unaimed(value))
    assert flat["gain"] == 0.0 and flat["act"] is False and flat["why"] == "cost", flat
    _feel(store, readiness=1.0)
    keyed = _decide(store, _unaimed(value))
    assert keyed["gain"] == 0.0
    assert keyed["affect"]["applied"] is True
    assert keyed["affect"]["value"] == pytest.approx(value * KEYED, abs=1e-3)
    assert keyed["act"] is True, keyed


def test_an_unaimed_remark_that_just_passes_is_refused_at_a_flat_mood(store):
    value = FLOOR * 1.1
    assert _decide(store, _unaimed(value))["act"] is True
    _feel(store, readiness=-1.0)
    d = _decide(store, _unaimed(value))
    assert d["affect"]["factor"] == pytest.approx(FLAT)
    assert d["act"] is False and d["why"] == "cost", d


def test_it_is_within_the_halved_range_and_not_the_designs(store):
    """Refused keyed up at half (x1.25) where the design's full term (x1.5)
    would clear it; afforded flat at half (x0.75) where the full (x0.5) would
    refuse it."""
    lo, hi = FLOOR * 0.75, FLOOR * 1.5
    assert lo * FULL_KEYED > FLOOR > lo * KEYED
    assert hi * FULL_FLAT < FLOOR < hi * FLAT
    _feel(store, readiness=1.0)
    keyed = _decide(store, _unaimed(lo))
    assert keyed["affect"]["factor"] == pytest.approx(KEYED)
    assert keyed["act"] is False, keyed
    _feel(store, readiness=-1.0)
    flat = _decide(store, _unaimed(hi))
    assert flat["affect"]["factor"] == pytest.approx(FLAT)
    assert flat["act"] is True, flat


def test_an_aimed_remark_takes_the_product_once(store):
    """The aimed gain is the flat 0.25 and the product is on the value only:
    want = value x product x 1.25, not value x (1 + 0.25 x product) x product."""
    _feel(store, readiness=1.0)
    d = _decide(store, candidate(value=3.0, rung=rows.RUNG_WORDS, who="id:Ryan"))
    assert d["gain"] == pytest.approx(moment_mod.GAIN_PRESENT)
    assert d["want"] == pytest.approx(3.0 * KEYED * (1.0 + moment_mod.GAIN_PRESENT),
                                      abs=1e-3)


def test_a_stranger_track_alone_and_absence_and_rest_stay_as_they_are(store):
    _feel(store, readiness=1.0)
    value = FLOOR * 0.9
    for present in ((), ("tr:7",)):
        d = _decide(store, _unaimed(value), present=present)
        assert d["affect"]["applied"] is False and d["affect"]["factor"] == 1.0
        assert d["affect"]["why"] == moment_mod.AFFECT_NO_KNOWN
    rested = _decide(store, _unaimed(value), rest=_Rest(0.3))
    assert rested["affect"]["why"] == moment_mod.AFFECT_RESTING
    assert rested["affect"]["factor"] == 1.0 and rested["gain"] == 0.0
    #: An `anon:` face is a known person (696's population).
    assert _decide(store, _unaimed(value), present=("anon:450ed9",))["act"] is True


# --------------------------------------------------------------- the exemptions


@pytest.mark.parametrize("who", ["id:Ryan", None])
def test_an_obligations_decision_is_the_same_at_every_mood(store, who):
    """What it owes him is not a matter of mood: its value and its cost of 8
    stand. A value that clears 8 at the flat gain would not at x0.75."""
    value = OBLIGATION_FLOOR * 0.8
    seen = []
    for readiness in (-1.0, 0.0, 1.0):
        _feel(store, readiness=readiness, connection=1.0)
        d = _decide(store, candidate(value=value, rung=rows.RUNG_WORDS, who=who,
                                     obligation=True))
        assert d["affect"]["why"] == moment_mod.AFFECT_OBLIGATION
        assert d["affect"]["factor"] == 1.0 and d["affect"]["value"] == value
        seen.append((d["drive"], d["want"], d["floor"], d["act"], d["why"]))
    assert len(set(seen)) == 1, seen
    assert seen[0][2] == pytest.approx(OBLIGATION_FLOOR)


def test_a_correction_of_its_own_reply_is_exempt(store, monkeypatch):
    monkeypatch.setattr(moment_mod, "corrects_its_own_reply", lambda c: True)
    _feel(store, readiness=-1.0)
    value = FLOOR * 1.1
    d = _decide(store, _unaimed(value))
    assert d["affect"]["why"] == moment_mod.AFFECT_CORRECTION
    assert d["affect"]["factor"] == 1.0 and d["act"] is True, d


# ----------------------------------------------------------------- the thesis


@pytest.mark.parametrize("readiness", [-1.0, -0.5, 0.0, 0.5, 1.0])
def test_zero_drive_is_refused_at_every_mood(store, readiness):
    _feel(store, readiness=readiness, connection=1.0)
    d = _decide(store, _unaimed(0.0))
    assert d["affect"]["applied"] is True
    assert d["drive"] == 0.0 and d["want"] == 0.0
    assert d["act"] is False and d["why"] == "no_drive", d


def test_a_drive_the_dampers_zero_is_not_lifted_by_any_mood(store):
    """The mute's damper is larger than the value and smaller than the value
    keyed up: scaling the value first would lift it. It stays zero."""
    _feel(store, readiness=1.0, connection=1.0)
    d = _decide(store, _unaimed(FLOOR * 1.8), muted=True)
    assert d["dampers"] > FLOOR * 1.8 > 0.0
    assert FLOOR * 1.8 * d["affect"]["factor"] > d["dampers"], d
    assert d["drive"] == 0.0 and d["want"] == 0.0 and d["act"] is False, d


@pytest.mark.parametrize("factor", [0.6, 1.0, 1.25, 1.73625, 100.0])
def test_felt_drive_never_lifts_a_zero(factor):
    assert moment_mod.felt_drive(value=5.0, factor=factor, pressure=1.0,
                                 damper_total=6.0) == 0.0
    assert moment_mod.felt_drive(value=0.0, factor=factor, pressure=0.0,
                                 damper_total=0.0) == 0.0
    got = moment_mod.felt_drive(value=5.0, factor=factor, pressure=1.0, damper_total=2.0)
    assert got == pytest.approx(max(0.0, 5.0 * factor + 1.0 - 2.0))


# --------------------------------------------------------------------- the row


def test_the_row_carries_one_affect_product_and_its_three_sources(store):
    _feel(store, readiness=0.4, connection=0.8, samples=12)
    d = _decide(store, _unaimed(9.0))
    assert "gain_terms" not in d
    a = d["affect"]
    assert a["product"] == pytest.approx(a["mood"] * a["need"] * a["taste"], abs=1e-3)
    assert a["mood_source"] == moment_mod.MOOD_SOURCE_ROW
    assert a["readiness"] == pytest.approx(0.4)
    assert a["need_source"] == moment_mod.NEED_SOURCE_PRESENCE
    assert a["connection"] == pytest.approx(0.8)
    assert a["taste_source"] == "none"
    assert a["factor"] == pytest.approx(a["product"]) and a["applied"] is True
    assert d["value"] == 9.0 and a["value"] == pytest.approx(9.0 * a["product"], abs=1e-3)
    choice = moment_mod.choice_of(_unaimed(9.0), d)
    assert choice["affect"] == a and "gain_terms" not in choice


def test_the_sources_say_when_nothing_was_read(store):
    a = _decide(store, _unaimed(9.0))["affect"]
    assert a["mood_source"] == moment_mod.MOOD_SOURCE_NONE
    assert a["need_source"] == moment_mod.NEED_SOURCE_UNREAD
    _feel(store, samples=0)
    assert _decide(store, _unaimed(9.0))["affect"]["need_source"] \
        == moment_mod.NEED_SOURCE_EMPTY


def test_speaking_up_shows_the_value_before_and_after_and_the_sources(store):
    _feel(store, readiness=0.4, connection=0.8, samples=12)
    d = _decide(store, _unaimed(9.0))
    a = d["affect"]
    choice = moment_mod.choice_of(_unaimed(9.0), d)
    _standing, sentence = social_views.decision_sentence(
        "social.initiate", {"event": "social.initiate", "opening": "social.opening",
                            "decided": 1, "chosen": choice})
    for word in (f"value 9 -> {a['value']:g}", f"floor {FLOOR:g}",
                 f"x{a['product']:.2f}", f"mood {a['mood']:.2f}",
                 f"need {a['need']:.2f} (presence)", f"taste {a['taste']:.2f} (none)",
                 moment_mod.AFFECT_APPLIED):
        assert word in sentence, sentence


def test_speaking_up_names_an_exemption(store):
    d = _decide(store, candidate(value=9.0, rung=rows.RUNG_WORDS, who=None,
                                 obligation=True))
    choice = moment_mod.choice_of(_unaimed(9.0), d)
    _standing, sentence = social_views.decision_sentence(
        "social.initiate", {"event": "social.initiate", "opening": "social.opening",
                            "decided": 1, "chosen": choice})
    assert "not applied: obligation" in sentence, sentence
