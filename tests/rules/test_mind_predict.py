"""Predict's rules: the gate, the null, the Brier, the skill file and consume.

`docs/rules/mind-faculties.md` s9 and `mind-affect.md` rules 162-164. The null
is `mind.rhythm.null_probabilities` and is not re-derived here -- only the fact
that predict scores against *it* is tested, which is the whole of
`REWRITE-PLAN.md` 6.4's "the port defines the null explicitly".
"""

from __future__ import annotations

import datetime as _dt
from zoneinfo import ZoneInfo

import pytest
from brain.store import Store
from mind.common import iso, read_state, write_state

from mind import predict, rhythm

TZ = ZoneInfo("America/Vancouver")
NOW = _dt.datetime(2026, 9, 7, 12, 0, tzinfo=TZ).timestamp()


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as handle:
        yield handle


def room(store, *, people=1, ok=True, at=NOW):
    store.set(
        "state",
        "room_now",
        {"json": {"ts": iso(at), "camera_ok": ok, "people": people, "names": []}},
        writer="test",
    )


def perception(store, payload, *, at=NOW):
    store.append(
        "ledger", {"source": "perception", "json": {**payload, "at": iso(at)}}, writer="test"
    )


# --------------------------------------------------------------- constants


def test_constants_carry_verbatim():
    """s9: the vocabulary, the horizon, the clamp, the windows and the rings."""
    assert predict.EVENTS == (
        "music_start", "leaves_room", "arrives", "exchange", "desk_activity", "quiet", "drinks",
    )
    assert "music_stop" not in predict.EVENTS, "removed 2026-06-12"
    assert predict.HORIZON_S == 900.0
    assert (predict.P_FLOOR, predict.P_CEIL) == (0.05, 0.95)
    assert (predict.ROOM_FRESH_S, predict.PERSON_EVENT_S) == (60.0, 1800.0)
    assert (predict.MAX_TOKENS, predict.TIMEOUT_S, predict.ATTEMPTS) == (120, 8.0, 1)
    assert (predict.TIER, predict.PRIORITY) == ("b", 1)
    assert predict.HISTORY_WINDOW == 400
    assert predict.KEEP_ROWS == 4000
    assert predict.SURPRISE_NEVER == {"quiet", "desk_activity", "arrives", "drinks"}
    assert predict.SURPRISES_KEPT == 5
    assert (predict.LIKELY_NEXT_AT, predict.OFFER_AT) == (0.6, 0.7)
    assert predict.DESK_ACTIONS == {
        "reached_for", "drank", "ate", "touched", "picked_up", "placed_down",
    }


# -------------------------------------------------------------------- gate


GATE_CASES = [
    ("a fresh room with a person is open", {"people": 1}, None, True),
    ("an empty room is closed", {"people": 0}, None, False),
    ("a stale room row is closed", {"people": 1, "at": NOW - 61}, None, False),
    ("a dark camera is closed", {"people": 1, "ok": False}, None, False),
    ("no room row at all is closed", None, None, False),
    ("an identified person event inside 1800 s opens it", None, 1700.0, True),
    ("the same event past 1800 s does not", None, 1900.0, False),
]


@pytest.mark.parametrize(
    "name,kwargs,event_age,expected", GATE_CASES, ids=[c[0] for c in GATE_CASES]
)
def test_the_gate(store, name, kwargs, event_age, expected):
    """`predict.py:42,223-234,438-445`: "no predictions of an empty room"."""
    if kwargs is not None:
        room(store, **kwargs)
    if event_age is not None:
        perception(store, {"identity": "ryan", "action": "reached_for"}, at=NOW - event_age)
    assert predict.gate(store, NOW).open is expected


def test_a_person_event_with_no_identity_does_not_open_the_gate(store):
    perception(store, {"action": "reached_for"}, at=NOW - 10)
    assert predict.gate(store, NOW).open is False


def test_prepare_returns_nothing_when_the_gate_is_shut(store):
    assert predict.prepare(store, NOW) is None


# -------------------------------------------------------------- the null


def test_the_prior_in_the_prompt_is_the_rhythm_null(store):
    """s9's prompt row: "baseline odds from the null model given as the prior".
    The null is `mind.rhythm.null_probabilities` (rule 162), and this asserts
    the identity rather than re-deriving the numbers."""
    room(store)
    pass_ = predict.prepare(store, NOW)
    observed = rhythm.observe({"ts": iso(NOW), "camera_ok": True}, NOW, identities_present=1)
    expected = rhythm.null_probabilities(None, observed)
    assert pass_.null == expected
    for event, prob in expected.items():
        assert f"  {event}: {prob:.2f}" in pass_.user
    assert "START from" in pass_.system


def test_the_null_falls_back_to_the_stated_constants(store):
    """Discrepancy 6: `exchange` is 0.25 by decision now (`HEARD_PER_HR_NULL`
    0.5), not because the coarse expectation forgot to return the field."""
    room(store)
    assert predict.prepare(store, NOW).null["exchange"] == 0.25


# ------------------------------------------------------------------ parse


PARSE_CASES = [
    ("an unknown key is dropped", {"teleports": 0.9}, "teleports", None),
    ("a high value is clamped to the ceiling", {"quiet": 1.4}, "quiet", 0.95),
    ("a low value is clamped to the floor", {"quiet": 0.0}, "quiet", 0.05),
    ("a value is rounded to two places", {"quiet": 0.123456}, "quiet", 0.12),
    ("a non-number is ignored", {"quiet": "yes"}, "quiet", None),
]


@pytest.mark.parametrize(
    "name,reply,key,expected", PARSE_CASES, ids=[c[0] for c in PARSE_CASES]
)
def test_parse(name, reply, key, expected):
    """`predict.py:86-89,511-527`: "anything else dropped at parse", and the
    clamp -- "hedging is punished by Brier anyway"."""
    null = {e: 0.3 for e in predict.EVENTS}
    out = predict.parse(reply, null)
    if expected is None:
        assert out.get(key) in (None, 0.3)
    else:
        assert out[key] == expected


def test_an_unanswered_event_keeps_the_nulls_own_odds():
    """The prompt says "START from them", so silence is agreement."""
    null = {e: 0.42 for e in predict.EVENTS}
    assert predict.parse({"quiet": 0.9}, null)["arrives"] == 0.42


def test_a_missing_answer_is_the_null_itself():
    null = {e: 0.42 for e in predict.EVENTS}
    assert predict.parse(None, null) == {e: 0.42 for e in predict.EVENTS}


# ------------------------------------------------------------------ brier


BRIER_CASES = [
    ("a confident hit", {"quiet": 0.9}, {"quiet"}, round((0.9 - 1) ** 2, 4)),
    ("a confident miss", {"quiet": 0.9}, set(), round(0.9**2, 4)),
    (
        "an occurred but unpredicted event counts as 0.05",
        {},
        {"arrives"},
        round((0.05 - 1) ** 2, 4),
    ),
    (
        "the union, not the intersection",
        {"quiet": 0.9},
        {"arrives"},
        round((0.9**2 + (0.05 - 1) ** 2) / 2, 4),
    ),
    ("nothing at all is zero", {}, set(), 0.0),
]


@pytest.mark.parametrize(
    "name,p,occurred,expected", BRIER_CASES, ids=[c[0] for c in BRIER_CASES]
)
def test_brier(name, p, occurred, expected):
    """`predict.py:240-249`: "over the union of predicted and occurred events
    ... an occurred but unpredicted event counts as p = 0.05" -- "you said
    ~nothing would happen; it did"."""
    assert predict.brier(p, occurred) == expected


# ------------------------------------------------------------- surprises


SURPRISE_CASES = [
    ("an occurred event at p<=0.05 is a surprise", {"music_start": 0.05}, {"music_start"},
     ["music_start"]),
    ("the same event at p=0.06 is not", {"music_start": 0.06}, {"music_start"}, []),
    ("an unforecast event while quiet>=0.8 is", {"quiet": 0.85}, {"music_start"},
     ["music_start"]),
    ("the four excluded events never are", {"quiet": 0.85, "arrives": 0.05},
     {"quiet", "desk_activity", "arrives", "drinks"}, []),
]


@pytest.mark.parametrize(
    "name,p,occurred,expected", SURPRISE_CASES, ids=[c[0] for c in SURPRISE_CASES]
)
def test_surprises(name, p, occurred, expected):
    """`predict.py:58-66,252-265`, and the 2026-06-25 exclusion: desk_activity
    and arrives "aren't experientially surprising in a continuously-present
    household"."""
    assert predict.surprises(p, occurred) == expected


# --------------------------------------------------------------- the truth


def test_a_user_turn_in_the_window_is_an_exchange(store):
    """`predict.py:142-174`: "recent_utterances row -> exchange". The turn's
    `ts` is the store's own wall clock, so the window is read back from it."""
    from mind.common import epoch

    store.append(
        "turns",
        {"session_id": "reachy", "turn_seq": 1, "role": "user", "text": "hello"},
        writer="test",
    )
    at = epoch(store.query("turns", limit=1)[0]["ts"])
    occurred, observable = predict.truth(store, at - 1, at + 1)
    assert "exchange" in occurred and "exchange" in observable
    assert "quiet" not in occurred, "quiet is the nothing-happened fallback"
    assert predict.truth(store, at + 10, at + 20)[0] == {"quiet"}


def test_nothing_observed_is_quiet(store):
    """`predict.py:142-174`: "nothing -> quiet"."""
    occurred, _ = predict.truth(store, NOW - 900, NOW)
    assert occurred == {"quiet"}


def test_drinking_is_desk_activity_and_a_drink(store):
    perception(store, {"identity": "ryan", "action": "drank"}, at=NOW - 10)
    occurred, _ = predict.truth(store, NOW - 900, NOW)
    assert {"desk_activity", "drinks"} <= occurred


def test_an_unobservable_source_is_left_out_of_the_vocabulary(store):
    """The port's re-derivation, recorded: person events and the music log are
    perception (6.3) and Part D, and scoring an unreadable source as "did not
    happen" would credit the forecaster with a truth nobody observed."""
    _occurred, observable = predict.truth(store, NOW - 900, NOW)
    assert "desk_activity" not in observable
    assert set(observable) == {"exchange", "quiet"}


# ------------------------------------------------- scoring and the skill


def open_row(store, *, p, null, t1, observable=("quiet", "exchange")):
    state = read_state(store, predict.STATE) or {}
    rows = state.get("open") or []
    rows.append({
        "id": f"f{len(rows)}", "ts": t1 - 900, "t0": t1 - 900, "t1": t1, "cell": "wkdy:12",
        "p": p, "null": null, "observable": list(observable),
    })
    state["open"] = rows
    write_state(store, predict.STATE, state, writer="test")


def test_only_a_row_whose_horizon_passed_is_scored(store):
    open_row(store, p={"quiet": 0.9}, null={"quiet": 0.1}, t1=NOW + 10)
    assert predict.score_due(store, NOW)["scored"] == 0
    assert predict.score_due(store, NOW + 10)["scored"] == 1


def test_scoring_compares_the_llm_against_the_null_row_it_stored(store):
    """s9's scoring row: "llm Brier vs null Brier (the stored null dict)"."""
    open_row(store, p={"quiet": 0.9}, null={"quiet": 0.1}, t1=NOW)
    predict.score_due(store, NOW)
    entry = read_state(store, predict.STATE)["history"][0]
    assert entry["llm"] == round((0.9 - 1) ** 2, 4)
    assert entry["null"] == round((0.1 - 1) ** 2, 4)
    assert entry["disagree"] is True


def test_the_skill_file(store):
    """`predict.py:268-322`: n_scored, the two means, the disagree subset and
    its edge and win rate -- "the aggregate Brier HIDES where the forecaster
    has signal" (2026-06-17)."""
    history = [
        {"llm": 0.1, "null": 0.2, "disagree": True},
        {"llm": 0.3, "null": 0.2, "disagree": True},
        {"llm": 0.2, "null": 0.2, "disagree": False},
    ]
    out = predict.skill(history)
    assert out["n_scored"] == 3
    assert out["llm_brier"] == pytest.approx(0.2)
    assert out["null_brier"] == pytest.approx(0.2)
    assert out["disagree"]["n"] == 2
    assert out["disagree"]["share"] == pytest.approx(2 / 3, abs=1e-4)
    assert out["disagree"]["edge"] == pytest.approx(0.0, abs=1e-4)
    assert out["disagree"]["win_rate"] == pytest.approx(0.5)


def test_the_history_window_is_400(store):
    out = predict.skill([{"llm": 0.1, "null": 0.2, "disagree": False}] * 500)
    assert out["n_scored"] == 400


# --------------------------------------------------- the gate and consume


CONSUME_CASES = [
    # (name, knob, n, llm, null, eligible)
    ("the knob is authoritative: off is off however good the skill", False, 500, 0.1, 0.9, False),
    ("on, with skill and enough rows, consumes", True, 100, 0.1, 0.9, True),
    ("on, but under 100 rows, does not", True, 99, 0.1, 0.9, False),
    ("on, but no better than the null, does not", True, 500, 0.9, 0.9, False),
]


@pytest.mark.parametrize(
    "name,knob,n,llm,null,eligible", CONSUME_CASES, ids=[c[0] for c in CONSUME_CASES]
)
def test_the_consume_gate(store, name, knob, n, llm, null, eligible):
    """Rule 164 and `rhythm.consumes`: `knob AND n_scored >= 100 AND llm <
    null`. D7: in RRRobot the skill test was advisory and the knob alone
    decided; 6.4 makes the gate real and the advisory is still recorded."""
    write_state(
        store,
        predict.STATE,
        {"skill": {"n_scored": n, "llm_brier": llm, "null_brier": null}},
        writer="test",
    )
    row = predict.consumable(store, NOW, knobs=predict.Knobs(consume=knob))
    assert row["eligible"] is eligible
    assert row.get("below_skill_gate", False) is (knob and not eligible)


def test_the_consumable_is_written_every_run_idle_or_not(store):
    """`predict.py:346-432`: "consumable + a log row written every run, idle or
    not"."""
    predict.consumable(store, NOW)
    assert read_state(store, predict.STATE)["consumable"]["at"] == iso(NOW)
    rows = store.query("ledger", where={"source": "appraiser"}, limit=10)
    assert [r["json"]["event"] for r in rows] == ["predict_consume"]
    assert rows[0]["json"]["family"] == "predict"


LIKELY_CASES = [
    ("likely-next is off by default", False, {"music_start": 0.9}, None),
    ("on, the top non-quiet event above 0.6 is offered", True, {"music_start": 0.9},
     "music_start"),
    ("quiet and desk_activity are never likely-next", True,
     {"quiet": 0.9, "desk_activity": 0.9}, None),
    ("under 0.6 nothing is", True, {"music_start": 0.59}, None),
]


@pytest.mark.parametrize(
    "name,knob,p,expected", LIKELY_CASES, ids=[c[0] for c in LIKELY_CASES]
)
def test_likely_next(store, name, knob, p, expected):
    """`predict.py:346-432`: off by default 2026-06-17 -- "the forecaster ties
    the rhythm null ~78% of the time ... the null PARAPHRASED"."""
    write_state(
        store,
        predict.STATE,
        {
            "skill": {"n_scored": 200, "llm_brier": 0.1, "null_brier": 0.9},
            "open": [{"p": p}],
        },
        writer="test",
    )
    row = predict.consumable(
        store, NOW, knobs=predict.Knobs(consume=True, likely_next=knob)
    )
    assert (row["likely_next"] or {}).get("event") == expected


OFFER_CASES = [
    ("the offer knob off gives nothing", False, "receptive", 0, None),
    ("receptive and fresh gives the music pick", True, "receptive", 0, "music_pick"),
    ("a stale engagement read does not", True, "receptive", 121, None),
    ("any other engagement does not", True, "available", 0, None),
]


@pytest.mark.parametrize(
    "name,knob,state,age,expected", OFFER_CASES, ids=[c[0] for c in OFFER_CASES]
)
def test_the_offer(store, name, knob, state, age, expected):
    """`predict.py:346-432`: `music_start >= 0.7` -> `music_pick`, only with
    the knob and an engagement `receptive` within 120 s."""
    write_state(
        store,
        predict.STATE,
        {
            "skill": {"n_scored": 200, "llm_brier": 0.1, "null_brier": 0.9},
            "open": [{"p": {"music_start": 0.8}}],
        },
        writer="test",
    )
    write_state(store, "mind.engagement", {"state": state, "at": iso(NOW - age)}, writer="test")
    row = predict.consumable(store, NOW, knobs=predict.Knobs(consume=True, offers=knob))
    assert row["offer"] == expected


def test_a_stale_surprise_is_not_consumed(store):
    """`predict.py:346-432`: "SURPRISE if fresh within 360 s"."""
    write_state(
        store,
        predict.STATE,
        {
            "skill": {"n_scored": 200, "llm_brier": 0.1, "null_brier": 0.9},
            "surprises": [{"event": "music_start", "ts": NOW - 361}],
        },
        writer="test",
    )
    assert predict.consumable(store, NOW, knobs=predict.Knobs(consume=True))["surprise"] is None


# ---------------------------------------------------------------- the tick


def test_a_tick_scores_forecasts_and_publishes(store):
    """The order of `predict.py`: score, then forecast, then the consumable."""
    room(store)
    out = predict.tick(store, NOW, ask=lambda _p: {"quiet": 0.9})
    assert out["forecast"]["p"]["quiet"] == 0.9
    assert out["forecast"]["t1"] == NOW + 900.0
    assert out["consumable"]["consume"] is False
    events = [
        r["json"]["event"] for r in store.query("ledger", where={"source": "appraiser"}, limit=10)
    ]
    assert set(events) == {"predict_forecast", "predict_consume"}


def test_a_shut_gate_still_publishes_the_consumable(store):
    out = predict.tick(store, NOW, ask=lambda _p: {"quiet": 0.9})
    assert out["skipped"] == "gate closed"
    assert out["consumable"]["at"] == iso(NOW)


def test_the_cell_is_rhythms(store):
    room(store)
    out = predict.tick(store, NOW, ask=lambda _p: {})
    assert out["forecast"]["cell"] == rhythm.cell_key(NOW)


# ------------------------------------------------------------- the nightly


def test_the_nightly_faculty_is_tier_b_at_priority_one():
    """Part A.3: "Tier B at priority 1 for taste verdicts and predict"."""
    from mind import nightly as nightly_mod

    nightly_mod.unregister("predict")
    predict.register_faculties()
    faculty = nightly_mod.get("predict")
    assert (faculty.tier, faculty.priority) == ("b", 1)
    assert faculty.deps == ()
    nightly_mod.unregister("predict")


def test_the_nightly_grounds_on_the_target_date_not_today(store):
    """D2/D3: "the scheduler passes the target date into every
    `nightly(store, digest)` call, and every faculty grounds on it"."""
    target = _dt.date(2026, 9, 6)
    end = _dt.datetime(2026, 9, 6, 23, 59, 59, tzinfo=TZ).timestamp()
    open_row(store, p={"quiet": 0.9}, null={"quiet": 0.1}, t1=end - 100)
    open_row(store, p={"quiet": 0.9}, null={"quiet": 0.1}, t1=end + 100)
    row = predict.nightly(store, None, target)
    assert row["date"] == "2026-09-06"
    assert row["scored"] == 1, "the row that closed after the target day waits"
    assert len(read_state(store, predict.STATE)["open"]) == 1
