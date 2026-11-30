"""BRIEF 705: the appraiser has written nothing for seven weeks, and the wish for
company reads zero.

Two findings from 698's build, each with its cause read off gx10-1 (bench/705):

* `state.mind.appraisal` was last written 2026-10-10T06:57:55Z (ledger id
  1470380, "appraiser unreachable": Tier A was stopped 06:55Z for a receipt and
  stayed down 62 h); the room row then went stale, and at 2026-10-12T22:39:50Z
  `BRAIN_SOCIAL_MOMENT=1` superseded `mind_appraise` BY DESIGN
  (`MindLoop.superseded_jobs`, task 136 D2; decisions 71 and 173; brief 457:
  "the old jobs stay retired"). A recorded switch-off: not undone here. What is
  fixed is the silence -- a consumer of a row older than its writer's period
  says STALE.
* the connection need read 0.0 on every one of 1,348 mood-history rows over 14
  days because `mind/drives.py:read_presence_samples` reads `perception` ledger
  rows carrying `present` and nothing ever wrote one (2,857,410 perception rows
  since 2026-09-11, none with `present`); and the walk's start, the "last
  exchange", was the newest `turns` row of ANY kind, so the robot's own
  inner-life turns and overheard speech discharged it as if he had spoken.
"""

from __future__ import annotations

import pathlib
import time

import pytest
from brain.console import overview_views
from brain.mind_loop import freshness, residents
from brain.mind_loop.loop import DRIVES_S, TICK_S, MindConfig, MindLoop
from brain.store import Store
from mind.common import iso

from mind import drives, rhythm

ROOT = pathlib.Path(__file__).resolve().parents[2]
#: 2026-09-07 12:00 America/Vancouver: daytime, outside rule 106's quiet hours.
NOON = 1_789_066_800.0


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as handle:
        yield handle


def _samples(store):
    rows = store.query("ledger", where={"source": drives.PRESENCE_SAMPLE_SOURCE,
                                        "event": drives.PRESENCE_SAMPLE_EVENT}, order="id")
    return [r["json"] for r in rows]


def _append_sample(store, ts: float, present: bool) -> None:
    store.append("ledger", {"source": drives.PRESENCE_SAMPLE_SOURCE,
                            "json": {"event": drives.PRESENCE_SAMPLE_EVENT, "ts": iso(ts),
                                     drives.PRESENCE_SAMPLE_PRESENT: present,
                                     "camera_ok": True}}, writer="test")


def _room(store, now: float, *, people: int = 0, camera_ok: bool = True) -> None:
    store.set("state", "room_now", {"json": {"ts": iso(now), "camera_ok": camera_ok,
                                             "people": people, "unknowns": 0}},
              writer="perception.room")


# ------------------------------------------------- (B) the need's input


def test_the_residents_tick_writes_a_sample_on_a_change_and_once_a_minute(store):
    now = NOON
    _room(store, now, people=1)
    assert residents.sample_presence(store, now)[drives.PRESENCE_SAMPLE_PRESENT] is True
    #: unchanged presence: one row a `PRESENCE_SAMPLE_S`, never one a tick
    for _ in range(int(3 * residents.PRESENCE_SAMPLE_S / TICK_S)):
        now += TICK_S
        _room(store, now, people=1)
        residents.sample_presence(store, now)
    assert len(_samples(store)) == 4, _samples(store)
    #: he leaves: the flip is written on the tick that sees it, not a minute on
    now += TICK_S
    _room(store, now, people=0)
    row = residents.sample_presence(store, now)
    assert row is not None and row[drives.PRESENCE_SAMPLE_PRESENT] is False
    assert [s[drives.PRESENCE_SAMPLE_PRESENT] for s in _samples(store)] == [True] * 4 + [False]


def test_a_blind_camera_is_absence_and_a_silent_perception_is_no_sample(store):
    _room(store, NOON, people=1, camera_ok=False)
    row = residents.sample_presence(store, NOON)
    assert row[drives.PRESENCE_SAMPLE_PRESENT] is False and row["camera_ok"] is False
    #: perception stopped publishing: a gap, which rule 100 caps, never "alone"
    assert residents.sample_presence(store, NOON + 3600) is None


def test_the_tick_wires_the_sample_before_the_need_is_elected():
    """`tick_residents` calls the writer, ahead of `need_lane`, by source."""
    import inspect

    src = inspect.getsource(MindLoop.tick_residents)
    assert "residents.sample_presence" in src
    assert src.index("residents.sample_presence") < src.index("residents.need_lane")


def test_the_sample_the_tick_writes_is_the_one_the_need_reads(store):
    """The writer's own rows, through the real store, to the need's level."""
    start = NOON - 4 * 3600
    for k in range(0, 4 * 3600, TICK_S):
        _room(store, start + k, people=0)
        residents.sample_presence(store, start + k)
    samples = drives.read_presence_samples(store, NOON)
    assert len(samples) == 4 * 60 and not any(s.present for s in samples)
    #: four hours alone at the absent rate (0.5/min) is 120 min: the full need
    assert drives.social_level(samples, NOON) == pytest.approx(1.0)
    assert residents.drives_tick(store, NOON)["levels"]["social"] == pytest.approx(1.0)


def test_the_samples_are_found_under_a_flood_of_other_perception_rows(store):
    """THE LIVE SHAPE: gx10-1's newest 2000 perception rows span 50 minutes and
    are object and SEV rows, so a reader of "the newest N perception rows"
    would find no sample however many were written. Read by event."""
    _append_sample(store, NOON - 3 * 3600, False)
    for i in range(2100):
        store.append("ledger", {"source": "perception",
                                "json": {"event": "object.re_mint", "i": i}},
                     writer="test")
    samples = drives.read_presence_samples(store, NOON)
    assert len(samples) == 1 and samples[0].present is False


# ----------------------------------------------- (B) what discharges it


@pytest.mark.parametrize(("role", "source", "superseded", "counts"), [
    ("user", "voice", None, True),
    ("user", "web", None, True),
    ("user", "voice", 99, False),        # a line he talked past (brief 687)
    ("user", "inner_life", None, False),  # the robot's own mulling
    ("user", "overheard", None, False),   # speech not to it
    ("user", "social", None, False),
    ("user", "presence", None, False),
    ("assistant", None, None, False),     # its own words, said or bid
])
def test_only_his_words_discharge_the_connection_need(store, role, source, superseded, counts):
    store.append("turns", {"session_id": "s", "role": "user", "source": "voice",
                           "text": "earlier"}, writer="test")
    before = drives.read_last_exchange_ts(store)
    assert before > 0
    #: the store stamps `ts` at millisecond resolution; two rows a few
    #: milliseconds apart are two instants, so "which row" is visible
    time.sleep(0.02)
    store.append("turns", {"session_id": "s", "role": role, "source": source,
                           "superseded_by": superseded, "text": "later"}, writer="test")
    later = drives.epoch(store.query("turns", order="id desc", limit=1)[0]["ts"])
    assert later > before
    assert drives.read_last_exchange_ts(store) == (later if counts else before)


def test_the_drives_row_says_what_the_connection_need_was_read_from(store):
    """`growth_sources`' rule for the connection need: 0 samples is an EMPTY
    read and not a measured "he was just here"."""
    row = residents.drives_tick(store, NOON)
    assert row["social_sources"] == {"samples": 0, "newest_at": None}
    _append_sample(store, NOON - 600, True)
    row = residents.drives_tick(store, NOON)
    assert row["social_sources"]["samples"] == 1
    assert row["social_sources"]["newest_at"] == iso(NOON - 600)


# ------------------------------------------------ the silence made loud


def test_a_row_older_than_its_writers_period_is_stale():
    assert freshness.staleness(NOW_TS := NOON - TICK_S - 0.5, now=NOON, period_s=TICK_S) == {
        "age_s": round(NOON - NOW_TS, 1), "period_s": float(TICK_S), "stale": True}
    assert freshness.staleness(NOON - TICK_S + 0.5, now=NOON, period_s=TICK_S)["stale"] is False
    assert freshness.staleness(None, now=NOON, period_s=TICK_S) == {
        "age_s": None, "period_s": float(TICK_S), "stale": None}
    assert freshness.APPRAISAL_PERIOD_S == TICK_S
    assert freshness.NEED_LANE_PERIOD_S == TICK_S
    assert freshness.DRIVES_PERIOD_S == DRIVES_S


def _seed_feel(store, *, appraisal_age: float, need_age: float) -> None:
    store.set("state", "mind.appraisal",
              {"json": {"ts": NOON - appraisal_age, "at": iso(NOON - appraisal_age),
                        "tier": "a", "route": "hold", "why": "appraiser unreachable"}},
              writer="test")
    store.set("state", residents.NEED_STATE,
              {"json": {"ts": NOON - need_age, "lane": None,
                        "levels": {"connection": 0.4, "stimulation": 0.0, "growth": 0.0}}},
              writer="test")
    store.set("state", residents.DRIVES_STATE,
              {"json": {"ts": NOON - 60, "levels": {"social": 0.4},
                        "social_sources": {"samples": 7, "newest_at": iso(NOON - 60)}}},
              writer="test")


def test_the_feel_page_marks_a_seven_week_old_appraisal_stale(store):
    _seed_feel(store, appraisal_age=50 * 86400.0, need_age=3.0)
    feel = overview_views.overview(store, now=NOON)["feel"]
    assert feel["appraisal_stale"] is True
    assert feel["appraisal_age_s"] == pytest.approx(50 * 86400.0)
    assert feel["need_stale"] is False
    assert feel["connection"] == pytest.approx(0.4)
    assert feel["presence_samples_n"] == 7


def test_the_feel_page_marks_a_need_older_than_its_period_stale(store):
    _seed_feel(store, appraisal_age=2.0, need_age=TICK_S + 5.0)
    feel = overview_views.overview(store, now=NOON)["feel"]
    assert feel["need_stale"] is True and feel["appraisal_stale"] is False


def test_no_row_is_absent_with_its_reason_and_never_fresh(store):
    got = overview_views.overview(store, now=NOON)
    for name in ("appraisal_stale", "appraisal_age_s", "need_stale", "need_age_s",
                 "connection", "presence_samples_n"):
        assert got["feel"][name] is None, name
        assert len(got["absent"][f"feel.{name}"]) > 20, name


def test_health_marks_the_need_and_a_published_appraisal(store):
    _seed_feel(store, appraisal_age=400_000.0, need_age=TICK_S + 1.0)
    loop = MindLoop(store=store, gateway=None,
                    config=MindConfig(enabled=True, prompts_root="prompts"),
                    clock=lambda: NOON)
    health = loop.health()
    assert health["need_lane"]["stale"] is True
    assert health["need_lane"]["period_s"] == float(TICK_S)
    assert health["last_appraisal"]["stale"] is True
    assert health["last_appraisal"]["period_s"] == float(TICK_S)
    assert health["need_lane"]["social_sources"] == {"samples": 7,
                                                   "newest_at": iso(NOON - 60)}


def test_the_feel_page_shows_the_marks():
    """`console/index.html` names each figure the overview serves for it."""
    page = (ROOT / "console" / "index.html").read_text(encoding="utf-8")
    for field in ("appraisal_stale", "appraisal_age_s", "need_stale", "need_age_s",
                  "connection", "presence_samples_n"):
        assert f'"{field}"' in page, field
    assert "STALE" in page


# ------------------------------- the rhythm reads the same samples (planning)


def _target():
    """The day after the seeded one, derived from the row's own instant."""
    import datetime as _dt

    from mind.common import local_date

    return _dt.date.fromisoformat(local_date(NOON, rhythm.DEFAULT_TZ))


def test_the_rhythm_folds_the_presence_samples_under_a_flood(store):
    """`rhythm._presence_samples` read the newest 4000 perception rows; on
    gx10-1 that is ninety minutes of today, so no past day ever had a sample
    and the baseline has folded nothing since 2026-10-12 (bench/705/09)."""
    day_before = NOON - 86400.0
    for k in range(0, 3 * 3600, 60):
        _append_sample(store, day_before - 3 * 3600 + k, True)
    for i in range(4100):
        store.append("ledger", {"source": "perception",
                                "json": {"event": "object.re_mint", "i": i}}, writer="test")
    out = rhythm.nightly(store, None, _target(), now=NOON)
    folded_day = (_target() - __import__("datetime").timedelta(days=1)).isoformat()
    assert out["folded"] == [folded_day]
    cells = (store.get("state", rhythm.BASELINE_STATE) or {})["json"]["cells_coarse"]
    assert cells and all(c["presence_p"] == pytest.approx(1.0) for c in cells.values()), cells


def test_a_perception_row_that_is_no_sample_is_not_an_absence(store):
    """THE POISON, as it was learned: 2026-09-11, 10-09 and 10-10 were folded
    from rows with no `present`, each counted as an observation of nobody,
    so every cell reads presence 0.0 and 245 `presence_unexpected` deviations
    followed. A non-sample row is no evidence and folds nothing."""
    day_before = NOON - 86400.0
    store.append("ledger", {"source": "perception",
                            "json": {"event": "object.enter", "ts": iso(day_before)}},
                 writer="test")
    out = rhythm.nightly(store, None, _target(), now=NOON)
    assert out["folded"] == []
    assert store.get("state", rhythm.BASELINE_STATE) is None
