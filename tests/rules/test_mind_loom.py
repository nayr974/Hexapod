"""Loom: the arm-and-fire mechanism, its grounding gate and its cap.

`docs/rules/mind-faculties.md` s10.1, and s10's table for the refractory, the
phase offset and the arm cap. Reverie is the same mechanism with a second
`Spec` and is tested in `test_mind_reverie.py`.
"""

from __future__ import annotations

import datetime as _dt
from zoneinfo import ZoneInfo

import pytest
from brain.store import Store
from mind.common import iso

from mind import loom, residents

TZ = ZoneInfo("America/Vancouver")
NOW = _dt.datetime(2026, 9, 7, 12, 0, tzinfo=TZ).timestamp()


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as handle:
        yield handle


def beats(store, n=3, *, text="the kettle boiled twice before he came back"):
    return [residents.admit_moment(store, f"{text} ({i})", now=NOW - 60 * (n - i),
                                   source="felt_unnamed") for i in range(n)]


def answer(ids, terms=("kettle",), realization="he waits for the kettle"):
    return {"realization": realization, "beat_ids": ids, "watch_terms": list(terms)}


# --------------------------------------------------------------- constants


def test_constants_carry_verbatim():
    """s10's table: loom is 900 s, offset 0, four live arms, 10800 s
    opportunity refractory; `iv_loom_writeback` is True in code."""
    assert loom.REFRACTORY_S == 900.0
    assert loom.OFFSET_S == 0.0
    assert loom.ARM_CAP == 4
    assert loom.OPPORTUNITY_REFRACTORY_S == 10800.0
    assert loom.WRITEBACK_DEFAULT is True
    assert (loom.TIER, loom.PRIORITY) == ("b", 1)
    assert (loom.MOMENTS_S, loom.LIVED_S) == (3 * 86400.0, 5 * 86400.0)


def test_the_knob_defaults_to_the_recorded_live_value():
    """All five are default-OFF in code (2026-06-30), but arch.md s3.9 records
    that Loom, Reverie and Preoccupation "have since earned arm-and-fire voice
    paths" -- which is the live value the port defaults to."""
    assert loom.ENABLED_DEFAULT is True


# ---------------------------------------------------------------- prepare


def test_no_substrate_no_pass(store):
    assert loom.prepare(store, NOW) is None


def test_three_beats_are_enough(store):
    beats(store, 3)
    pass_ = loom.prepare(store, NOW)
    assert pass_ is not None
    assert len(pass_.beats) == 3
    assert pass_.tier == "b" and pass_.priority == 1


def test_the_arm_cap_is_checked_before_the_model_call(store):
    """`curiosity.py:576-591` and the 2026-07-03 REFLECTIVE_CAP reason: "26
    arms went straight to archived" -- an arm the budget would abandon on
    write is a call nobody needed."""
    beats(store, 5)
    for i in range(loom.ARM_CAP):
        residents.arm_curiosity(
            store, now=NOW, faculty="loom", arm_id=f"loom-{i}", question=f"q{i}",
            watch_terms=["kettle"], refractory_s=loom.OPPORTUNITY_REFRACTORY_S,
        )
    assert loom.prepare(store, NOW) is None


def test_an_archived_arm_does_not_count_against_the_cap(store):
    beats(store, 5)
    for i in range(loom.ARM_CAP):
        residents.arm_curiosity(
            store, now=NOW, faculty="loom", arm_id=f"loom-{i}", question=f"q{i}",
            watch_terms=["kettle"], refractory_s=loom.OPPORTUNITY_REFRACTORY_S,
        )
    residents.drop_curiosity(store, "curiosity.loom-0", NOW, "test")
    assert loom.prepare(store, NOW) is not None


# ------------------------------------------------------------- the arm


def test_a_grounded_realization_arms_a_durable_curiosity(store):
    """`inner_voice.py:655`, `curiosity.py:50-59`: salience 0.5, a trigger of
    `{verbs: [], classes: watch_terms, refractory_s: opp_refract}`."""
    ids = [f"m{i}" for i in beats(store, 3)]
    pass_ = loom.prepare(store, NOW)
    out = loom.apply(store, NOW, answer(ids), pass_)
    row = store.get("state", out["armed"])["json"]
    assert out["armed"].startswith("curiosity.loom-")
    assert row["salience"] == 0.5
    assert row["ephemeral"] is False
    assert row["origin"] == "loom"
    assert row["trigger"] == {
        "verbs": [], "classes": ["kettle"], "person": None, "refractory_s": 10800.0,
    }


GROUNDING_CASES = [
    ("a fabricated anchor arms nothing", ["m9999"], ("kettle",), "no cited anchor resolves"),
    ("a watch term that traces to nothing arms nothing", None, ("submarine",),
     "no watch term traces to a cited beat"),
    ("no watch terms at all arms nothing", None, (), "no watch term traces to a cited beat"),
]


@pytest.mark.parametrize(
    "name,ids,terms,why", GROUNDING_CASES, ids=[c[0] for c in GROUNDING_CASES]
)
def test_the_grounding_gate_refuses(store, name, ids, terms, why):
    """`inner_voice.py:616-667`: "a glib analogy armed on a fabricated id can
    never reach behavior"."""
    real = [f"m{i}" for i in beats(store, 3)]
    pass_ = loom.prepare(store, NOW)
    out = loom.apply(store, NOW, answer(ids if ids is not None else real, terms), pass_)
    assert out["armed"] is None
    assert out["why"] == why
    assert not [k for k, _ in residents.read_curiosities(store)]


EMPTY_CASES = [
    ("no answer at all", None, "no answer"),
    ("an empty realization", {"realization": "", "beat_ids": [], "watch_terms": []},
     "nothing connected"),
]


@pytest.mark.parametrize("name,reply,why", EMPTY_CASES, ids=[c[0] for c in EMPTY_CASES])
def test_an_empty_pass_is_recorded_not_dropped(store, name, reply, why):
    beats(store, 3)
    pass_ = loom.prepare(store, NOW)
    out = loom.apply(store, NOW, reply, pass_)
    assert out["why"] == why
    row = store.query("ledger", where={"source": "appraiser"}, order="id desc", limit=1)[0]
    assert row["json"]["event"] == "reflective_pass"
    assert row["json"]["family"] == "loom"


# ------------------------------------------------------------ the writeback


def test_a_fire_records_a_pending_writeback(store):
    """`IV:2395-2403`: the reflective fire ledger the voiced gate drains."""
    entry = loom.fired(store, NOW, arm_id="loom-1", run_id="r1", text="he waits")
    assert entry["faculty"] == "loom" and entry["run_id"] == "r1"
    from mind.common import read_state

    assert len(read_state(store, residents.WRITEBACK_STATE)["pending"]) == 1


def test_only_a_voiced_realization_folds_back(store):
    """`inner_voice.py:515-526`: "no confab-laundering of glib thoughts"."""
    loom.fired(store, NOW, arm_id="loom-1", run_id="r1", text="he waits for the kettle")
    residents.writeback_drain(store, NOW + 30, voiced=lambda _s, _r: False)
    assert not _moments(store)
    loom.fired(store, NOW, arm_id="loom-2", run_id="r2", text="he waits for the kettle")
    residents.writeback_drain(store, NOW + 30, voiced=lambda _s, _r: True)
    assert [m["source"] for m in _moments(store)] == ["loom"]


def _moments(store):
    return [
        r["json"] for r in store.query("ledger", where={"source": "memory"}, limit=50)
        if r["json"].get("event") == "mark_moment"
    ]


# ---------------------------------------------------------------- the tick


def test_tick_without_a_model_does_nothing(store):
    beats(store, 3)
    assert loom.tick(store, NOW)["skipped"] == "no model"


def test_tick_end_to_end(store):
    ids = [f"m{i}" for i in beats(store, 3)]
    out = loom.tick(store, NOW, ask=lambda _p: answer(ids))
    assert out["armed"]


# ------------------------------------------------------------- the nightly


def test_the_nightly_counts_the_live_arms_on_the_target_date(store):
    from mind import nightly as nightly_mod

    residents.arm_curiosity(
        store, now=NOW, faculty="loom", arm_id="loom-1", question="q",
        watch_terms=["kettle"], refractory_s=loom.OPPORTUNITY_REFRACTORY_S,
    )
    row = loom.nightly(store, None, _dt.date(2026, 9, 6))
    assert row == {"date": "2026-09-06", "faculty": "loom", "live_arms": 1, "cap": 4}
    nightly_mod.unregister("loom")
    loom.register_faculties()
    assert nightly_mod.get("loom").tier == "b"
    nightly_mod.unregister("loom")


def test_an_arm_that_expired_before_the_target_date_is_not_live(store):
    store.set(
        "state",
        "curiosity.loom-old",
        {"json": {"question": "q", "salience": 0.5, "expires_at": iso(NOW - 10)}},
        writer="test",
    )
    assert loom.nightly(store, None, _dt.date(2026, 9, 7))["live_arms"] == 0
