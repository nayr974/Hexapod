"""Preoccupation: the slice, the anti-echo gate, the cap, the decay, the cool.

`docs/rules/mind-faculties.md` s10.3 (`preoccupation.py`,
`inner_voice.py:809-900`).
"""

from __future__ import annotations

import datetime as _dt
from zoneinfo import ZoneInfo

import pytest
from brain.store import Store
from mind.common import iso, write_state

from mind import preoccupation, residents
from tests.rules.test_mind_loom import residents_line

TZ = ZoneInfo("America/Vancouver")
NOW = _dt.datetime(2026, 9, 7, 12, 0, tzinfo=TZ).timestamp()
DAY = 86400.0


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as handle:
        yield handle


def moment(store, text, *, source="felt_unnamed", at=NOW - 60):
    return residents.admit_moment(store, text, now=at, source=source)


def lived(store, text, *, at=NOW - 60):
    return store.append(
        "ledger",
        {
            "source": residents.MEMORY_SOURCE,
            "json": {
                "event": residents.LIVED_EVENT, "family": residents.MEMORY_FAMILY,
                "text": text, "at": iso(at), "source": "lived",
            },
        },
        writer="test",
    )


def three_beats(store):
    """One lived beat and two moments: enough rows, and one non-reflective."""
    return [
        f"l{lived(store, 'Ryan said the deadline moved again', at=NOW - 300)}",
        f"m{moment(store, 'he checked the calendar twice', at=NOW - 200)}",
        f"m{moment(store, 'the deadline came up again', at=NOW - 100)}",
    ]


def answer(ids, terms=("deadline",), concern="the deadline is still unsettled"):
    return {"concern": concern, "beat_ids": list(ids), "watch_terms": list(terms),
            residents.TO_HIM_FIELD: residents_line(concern)}


# --------------------------------------------------------------- constants


def test_constants_carry_verbatim():
    """s10 and s10.3: 1800 s, offset 450 s, two alive, 21600 s opportunity
    refractory, a 172800 s arm TTL, decay 0.5/day alive at 0.25, prune at 7 d."""
    assert preoccupation.REFRACTORY_S == 1800.0
    assert preoccupation.OFFSET_S == 450.0
    assert preoccupation.MAX_ALIVE == 2
    assert preoccupation.OPPORTUNITY_REFRACTORY_S == 21600.0
    assert preoccupation.ARM_TTL_S == 172800.0
    assert preoccupation.HALF_LIFE_S == DAY
    assert preoccupation.ALIVE_AT == 0.25
    assert preoccupation.STALE_AFTER_S == 7 * DAY
    assert preoccupation.COOL_FACTOR == 0.5
    assert preoccupation.CONCERN_CHARS == 160
    assert preoccupation.BEAT_IDS_MAX == 8
    assert preoccupation.SLICE == (("lived", 7), ("felt", 4), ("inner_voice", 3), ("soma", 2))
    assert preoccupation.SLICE_MIN == 3
    assert preoccupation.MIN_BEATS == 2
    assert (preoccupation.TIER, preoccupation.PRIORITY) == ("b", 1)


def test_the_arm_ttl_is_the_decay_not_a_second_policy():
    """"dies BY CONSTRUCTION in step with the store's own decay (1.0 -> 0.25 at
    0.5/day = 2 days)" (Ryan-approved 2026-07-02)."""
    assert preoccupation.ARM_TTL_S == 2 * preoccupation.HALF_LIFE_S
    assert preoccupation.BORN_STRENGTH * 0.5**2 == preoccupation.ALIVE_AT


def test_the_knob_defaults_to_the_recorded_live_value():
    assert preoccupation.ENABLED_DEFAULT is True


# ------------------------------------------------------------- the window


def test_the_slice_is_not_a_recent_n(store):
    """`inner_voice.py:851-869`: "else a plain recent-N slice is all
    inner_voice and the concern navel-gazes"."""
    for i in range(9):
        moment(store, f"a thought {i}", source="inner_voice", at=NOW - 900 + i)
    for i in range(9):
        moment(store, f"a body beat {i}", source="soma", at=NOW - 800 + i)
    for i in range(9):
        lived(store, f"he said something {i}", at=NOW - 700 + i)
    for i in range(9):
        moment(store, f"a felt thing {i}", source="felt_unnamed", at=NOW - 600 + i)
    beats = preoccupation.window(store, NOW)
    kinds = [b.kind if b.kind == "lived" else b.source for b in beats]
    assert kinds.count("lived") == 7
    assert kinds.count("felt_unnamed") == 4
    assert kinds.count("inner_voice") == 3
    assert kinds.count("soma") == 2
    assert beats == sorted(beats, key=lambda b: b.ts), "sorted by ts"


def test_fewer_than_three_rows_is_no_pass(store):
    moment(store, "one thing")
    assert preoccupation.prepare(store, NOW) is None


# -------------------------------------------------------- the anti-echo gate


GROUNDING_CASES = [
    ("two resolving beats, one non-reflective, is grounded", "ok", None),
    ("one resolving beat is not", "one", "fewer than two beats resolve"),
    ("fabricated ids are not", "fake", "fewer than two beats resolve"),
    ("every cited beat reflective is not", "reflective", "every cited beat is reflective"),
]


@pytest.mark.parametrize(
    "name,mode,why", GROUNDING_CASES, ids=[c[0] for c in GROUNDING_CASES]
)
def test_the_grounding_gate(store, name, mode, why):
    """`inner_voice.py:876-882`: ">=2 distinct resolving beats and >=1 whose
    source is not in REFLECTIVE_SOURCES" -- anti-echo."""
    ids = three_beats(store)
    if mode == "one":
        ids = ids[:1]
    elif mode == "fake":
        ids = ["m9998", "m9999"]
    elif mode == "reflective":
        ids = [
            f"m{moment(store, 'a thought about the deadline', source='loom', at=NOW - 50)}",
            f"m{moment(store, 'another thought on the deadline', source='reverie', at=NOW - 40)}",
        ]
    pass_ = preoccupation.prepare(store, NOW)
    out = preoccupation.apply(store, NOW, answer(ids), pass_)
    if why is None:
        assert out["concern"] is not None
    else:
        assert out["concern"] is None and out["why"] == why


def test_the_same_beat_cited_twice_is_one_beat(store):
    """">=2 **distinct** resolving beats"."""
    ids = three_beats(store)
    pass_ = preoccupation.prepare(store, NOW)
    out = preoccupation.apply(store, NOW, answer([ids[0], ids[0]]), pass_)
    assert out["why"] == "fewer than two beats resolve"


# ------------------------------------------------------ add, reinforce, cap


def test_a_shared_beat_reinforces_instead_of_adding(store):
    """`preoccupation.py:61-87`: "shares >=1 beat id with an existing concern
    -> reinforce (strength 1.0, merge beats, refresh text)"."""
    ids = three_beats(store)
    pass_ = preoccupation.prepare(store, NOW)
    first = preoccupation.apply(store, NOW, answer(ids[:2]), pass_)
    later = NOW + 12 * 3600
    second = preoccupation.apply(
        store, later, answer([ids[1], ids[2]], concern="still the deadline"),
        preoccupation.prepare(store, later),
    )
    assert second["outcome"] == "reinforced"
    assert second["concern"] == first["concern"]
    concern = preoccupation.load(store)["concerns"][0]
    assert concern["strength"] == 1.0
    assert concern["concern"] == "still the deadline"
    assert set(concern["beat_ids"]) == set(ids)


def test_no_count_cuts_the_concerns(store):
    """BRIEF 590 (was `test_the_store_is_capped_by_construction`,
    `preoccupation.py:25,61-87`'s "CAP BY CONSTRUCTION"): the write keeps
    every concern; `prune` lets one go by its fade or staleness and `alive`
    shows the strongest."""
    write_state(
        store,
        preoccupation.STATE,
        {"concerns": [
            {"id": "po-a", "concern": "a", "beat_ids": ["m901"], "strength": 1.0,
             "last": NOW},
            {"id": "po-b", "concern": "b", "beat_ids": ["m902"], "strength": 0.9,
             "last": NOW},
        ]},
        writer="test",
    )
    ids = three_beats(store)
    preoccupation.apply(store, NOW, answer(ids), preoccupation.prepare(store, NOW))
    concerns = preoccupation.load(store)["concerns"]
    assert len(concerns) == 3
    assert {"po-a", "po-b"} <= {c["id"] for c in concerns}, "nothing is dropped on write"


# ----------------------------------------------------------- decay and cool


DECAY_CASES = [
    ("fresh is full strength", 0.0, 1.0, True),
    ("one day halves it", DAY, 0.5, True),
    ("two days reach the alive floor", 2 * DAY, 0.25, True),
    ("three days are below it", 3 * DAY, 0.125, False),
]


@pytest.mark.parametrize(
    "name,age,strength,alive", DECAY_CASES, ids=[c[0] for c in DECAY_CASES]
)
def test_the_decay(store, name, age, strength, alive):
    """`preoccupation.py:26-27,49-58`: "a preoccupation fades"; alive at 0.25."""
    concern = {"id": "po-1", "concern": "c", "beat_ids": ["m1"], "strength": 1.0, "last": NOW}
    assert preoccupation.strength_of(concern, NOW + age) == pytest.approx(strength, abs=1e-6)
    write_state(store, preoccupation.STATE, {"concerns": [concern]}, writer="test")
    assert bool(preoccupation.alive(store, NOW + age)) is alive


def test_alive_returns_the_top_two(store):
    write_state(
        store,
        preoccupation.STATE,
        {"concerns": [
            {"id": f"po-{i}", "concern": str(i), "beat_ids": [], "strength": 0.4 + i * 0.1,
             "last": NOW}
            for i in range(3)
        ]},
        writer="test",
    )
    assert [c["id"] for c in preoccupation.alive(store, NOW)] == ["po-2", "po-1"]


PRUNE_CASES = [
    ("below the alive floor is pruned", 0.2, NOW, 0),
    ("above it is kept", 0.9, NOW, 1),
    ("last older than seven days is pruned however strong", 1.0, NOW - 8 * DAY, 0),
]


def test_the_seven_day_arm_is_subsumed_by_the_decay():
    """Both prune arms are implemented (`preoccupation.py:28,111-122`), but
    under these constants the second can never fire alone: at half a day, a
    concern is at 0.5^7 = 0.008 long before `last` is seven days old. Recorded
    the way belief's inert graduation is -- the rule is carried, not the
    accident that it is unreachable."""
    assert preoccupation.BORN_STRENGTH * 0.5 ** 7 < preoccupation.ALIVE_AT


@pytest.mark.parametrize(
    "name,strength,last,kept", PRUNE_CASES, ids=[c[0] for c in PRUNE_CASES]
)
def test_prune(store, name, strength, last, kept):
    """`preoccupation.py:28,111-122`, run at pass start and nightly."""
    write_state(
        store,
        preoccupation.STATE,
        {"concerns": [{"id": "po-1", "concern": "c", "beat_ids": [], "strength": strength,
                       "last": last}]},
        writer="test",
    )
    preoccupation.prune(store, NOW)
    assert len(preoccupation.load(store)["concerns"]) == kept


def test_pruning_a_concern_deletes_its_arm(store):
    """`inner_voice.py:842-850`: "arms whose concern is no longer alive are
    deleted at pass start"."""
    write_state(
        store,
        preoccupation.STATE,
        {"concerns": [{"id": "po-1", "concern": "c", "beat_ids": [], "strength": 0.1,
                       "last": NOW}]},
        writer="test",
    )
    residents.arm_curiosity(
        store, now=NOW, faculty="preoccupation", kind="preoccupation",
        arm_id="preoccupation-po-1", question="c",
        watch_terms=["deadline"], refractory_s=preoccupation.OPPORTUNITY_REFRACTORY_S,
    )
    preoccupation.prune(store, NOW)
    assert store.get("state", "curiosity.preoccupation-po-1")["json"]["status"] == "archived"


def test_the_cool_halves_the_decayed_strength_and_rebaselines(store):
    """`preoccupation.py:95-108`: "said out loud, it weighs less" (2026-07-03).

    Halving the *decayed* strength and moving `last` is what makes the cool
    compose with the decay instead of being undone by it.
    """
    write_state(
        store,
        preoccupation.STATE,
        {"concerns": [{"id": "po-1", "concern": "c", "beat_ids": [], "strength": 1.0,
                       "last": NOW}]},
        writer="test",
    )
    assert preoccupation.cool(store, NOW + DAY, "po-1") == pytest.approx(0.25)
    concern = preoccupation.load(store)["concerns"][0]
    assert concern["last"] == NOW + DAY
    assert preoccupation.strength_of(concern, NOW + DAY) == pytest.approx(0.25)


def test_cool_from_writeback_ignores_another_facultys_entry(store):
    assert preoccupation.cool_from_writeback(store, NOW, {"faculty": "loom"}) is None


# ------------------------------------------------------------------- arm


def test_the_arm_is_person_locked_and_expires_in_two_days(store):
    """`inner_voice.py:809-834`: salience 0.5, about ryan, person-locked ryan,
    refractory 21600 s, expires in 172800 s."""
    ids = three_beats(store)
    out = preoccupation.apply(store, NOW, answer(ids), preoccupation.prepare(store, NOW))
    row = store.get("state", out["armed"])["json"]
    assert out["armed"] == f"curiosity.preoccupation-{out['concern']}"
    assert row["salience"] == 0.5
    assert row["topic"] == "ryan"
    assert row["trigger"]["person"] == "ryan"
    assert row["trigger"]["refractory_s"] == 21600.0
    assert row["expires_at"] == iso(NOW + 172800.0)


def test_a_watch_term_that_is_not_in_the_cited_beats_arms_nothing(store):
    """`inner_voice.py:809-834`: "watch terms that appear in the cited beats'
    text" -- the same trace loom's grounding demands."""
    ids = three_beats(store)
    out = preoccupation.apply(
        store, NOW, answer(ids, terms=("submarine",)), preoccupation.prepare(store, NOW)
    )
    assert out["concern"] is not None, "the concern is still recorded"
    assert out["armed"] is None, "but nothing is armed"


# --------------------------------------------------------------- nightly


def test_the_nightly_prunes_against_the_target_date(store):
    """D2/D3: the target date, never `date.today()`.

    The same concern, last touched midday on the 6th, is half a day old for
    the 6th's night and two and a half days old for the 8th's -- alive for one
    and below the 0.25 floor for the other. Nothing here reads a wall clock.
    """
    from mind import nightly as nightly_mod

    last = _dt.datetime(2026, 9, 6, 12, 0, tzinfo=TZ).timestamp()
    row = {"id": "po-1", "concern": "c", "beat_ids": [], "strength": 1.0, "last": last}
    write_state(store, preoccupation.STATE, {"concerns": [dict(row)]}, writer="test")
    assert preoccupation.nightly(store, None, _dt.date(2026, 9, 6))["dropped"] == 0
    write_state(store, preoccupation.STATE, {"concerns": [dict(row)]}, writer="test")
    assert preoccupation.nightly(store, None, _dt.date(2026, 9, 8))["dropped"] == 1
    nightly_mod.unregister("preoccupation")
    preoccupation.register_faculties()
    assert nightly_mod.get("preoccupation").tier == "b"
    nightly_mod.unregister("preoccupation")


# ------------------------------------------- the second read (task 90 D.6)


def test_recheck_is_off_unless_a_caller_passes_it(store):
    """Default `recheck=None` leaves `apply` exactly as it was.

    The whole commit is inert until a caller opts in, which is why it could
    land scoped to this module.
    """
    ids = three_beats(store)
    out = preoccupation.apply(store, NOW, answer(ids), preoccupation.prepare(store, NOW))
    assert out["concern"] is not None


def test_recheck_true_refuses_the_concern(store):
    """Task 90 D.6: a second read that finds the thread settled suppresses it.

    This is the paraphrase case `_refused_by_resolution` cannot see -- there
    are no shared words to overlap on.
    """
    ids = three_beats(store)
    out = preoccupation.apply(
        store, NOW, answer(ids), preoccupation.prepare(store, NOW),
        recheck=lambda text, beats: True,
    )
    assert out["concern"] is None
    assert out["why"] == "a second read finds the thread resolved"


def test_recheck_false_lets_the_concern_through(store):
    ids = three_beats(store)
    out = preoccupation.apply(
        store, NOW, answer(ids), preoccupation.prepare(store, NOW),
        recheck=lambda text, beats: False,
    )
    assert out["concern"] is not None


def test_recheck_that_raises_fails_CLOSED(store):
    """A check we could not run is a reason to stay quiet.

    Reversed from fail-open on the planning ruling of 2026-09-24. D.6 measured
    the bench's fail-open behaviour and that is what first landed; D.3 and the
    bar's 4.4 say restraint beats recall, and planning ruled for restraint. A
    wrongly voiced concern outranks a missed one.
    """
    ids = three_beats(store)

    def boom(text, beats):
        raise RuntimeError("the second read fell over")

    out = preoccupation.apply(
        store, NOW, answer(ids), preoccupation.prepare(store, NOW), recheck=boom,
    )
    assert out["concern"] is None
    assert out["why"] == "check failed"


def test_recheck_with_no_answer_also_fails_CLOSED(store):
    """`None` is the absence of an answer, not an answer of "not resolved"."""
    ids = three_beats(store)
    out = preoccupation.apply(
        store, NOW, answer(ids), preoccupation.prepare(store, NOW),
        recheck=lambda text, beats: None,
    )
    assert out["concern"] is None
    assert out["why"] == "check failed"


def test_a_broken_check_is_counted_not_silent(store):
    """"check failed" is its own reason, distinct from the resolved one, so a
    broken second read shows up in the reflective_pass rows instead of hiding
    inside a legitimate refusal."""
    ids = three_beats(store)

    def boom(text, beats):
        raise RuntimeError("down")

    broken = preoccupation.apply(
        store, NOW, answer(ids), preoccupation.prepare(store, NOW), recheck=boom,
    )
    resolved = preoccupation.apply(
        store, NOW, answer(ids), preoccupation.prepare(store, NOW),
        recheck=lambda text, beats: True,
    )
    assert broken["why"] == "check failed"
    assert resolved["why"] == "a second read finds the thread resolved"
    assert broken["why"] != resolved["why"]


def test_recheck_is_not_called_when_a_cheaper_gate_already_refused(store):
    """Deterministic first, model second: the call is only made for what
    survives the free gates, which is the order D.6 measured."""
    ids = three_beats(store)
    calls = []

    def spy(text, beats):
        calls.append(text)
        return False

    # Fewer than two distinct beats: refused before the second read.
    out = preoccupation.apply(
        store, NOW, answer([ids[0], ids[0]]), preoccupation.prepare(store, NOW),
        recheck=spy,
    )
    assert out["why"] == "fewer than two beats resolve"
    assert calls == []


def test_recheck_sees_the_concern_and_the_cited_beats(store):
    ids = three_beats(store)
    seen = {}

    def spy(text, beats):
        seen["text"] = text
        seen["beats"] = beats
        return False

    preoccupation.apply(
        store, NOW, answer(ids), preoccupation.prepare(store, NOW), recheck=spy,
    )
    assert seen["text"] == "the deadline is still unsettled"
    assert isinstance(seen["beats"], tuple) and len(seen["beats"]) == 3


def test_resolution_check_user_sends_only_the_last_three_beats(store):
    """`RESOLVED_CHECK_BEATS` is 3, and D.6 measured that width only."""
    _ids = three_beats(store)          # seeds the store; the ids are not needed here
    pass_ = preoccupation.prepare(store, NOW)
    beats = pass_.beats
    user = preoccupation.resolution_check_user("is the tyre still soft?", beats)
    assert user.startswith("CONCERN: is the tyre still soft?\nRECENT BEATS:\n")
    body = user.split("RECENT BEATS:\n", 1)[1]
    assert len(body.strip().splitlines()) == min(
        preoccupation.RESOLVED_CHECK_BEATS, len(beats))
    for b in list(beats)[-preoccupation.RESOLVED_CHECK_BEATS:]:
        assert f"{b.id}: {b.text}" in body


def test_resolution_check_schema_is_strict():
    """The second call is strict-schema, like the first."""
    s = preoccupation.RESOLVED_CHECK_SCHEMA
    assert s["additionalProperties"] is False
    assert set(s["required"]) == {"resolved", "by_beat_id"}
    assert s["properties"]["resolved"]["type"] == "boolean"


def test_a_raising_check_logs_its_cause(caplog) -> None:
    """542 (planning's ruling): the "resolved_check raised" warning carries
    the exception, so the next live occurrence shows its cause. Level and
    wording are unchanged."""
    def boom(text, beats):
        raise ValueError("the second read broke")

    with caplog.at_level("WARNING", logger="mind.preoccupation"):
        why = preoccupation._refused_by_recheck("a concern", (), boom)

    assert why == "check failed"
    (rec,) = [r for r in caplog.records
              if r.getMessage() == "resolved_check raised; concern dropped for this pass"]
    assert rec.levelname == "WARNING"
    assert rec.exc_info and rec.exc_info[0] is ValueError
