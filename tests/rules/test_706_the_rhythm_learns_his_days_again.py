"""BRIEF 706: the rhythm learns his days again.

705's read (bench/705/09): `state.mind.rhythm_baseline` was last written
2026-10-12T20:29:58Z, folding only 2026-09-11, 10-09 and 10-10, each from rows
that were not presence samples, so its eight cells (n 1-2) all read presence
0.0; `rhythm_fold` reported success every night after while folding nothing,
and the false baseline raised 245 `presence_unexpected` deviations (10-19 to
11-28, listed in bench/706/12). 705 pointed the fold at the presence samples.
This brief:

(1) retires the false baseline WITHOUT DELETION, under a dated key beside it,
    and starts the live one empty; a baseline under its minimum of folded days
    (per class: `COARSE_MIN_N` days of weekdays, or of weekends) raises no
    deviation, because the class mean's `n` counts cells, not days;
(2) rebuilds his presence from perception's person rows by a stated rule and
    folds the last 28 days in ONE catch-up, refused when the rebuild disagrees
    with the evidence beyond `DISAGREE_BOUND`;
(3) makes `rhythm_fold` say what it folded and fail its step at zero samples
    on a day perception was publishing;
(5) carries the rhythm's age and sample count on 705's staleness marks.

The store's `ts` column is always the write's own clock, so rows whose TIME is
the evidence are written here with raw SQL, as the live writers would have
stamped them; every instant derives from `NOON`, never from today.
"""

from __future__ import annotations

import datetime as _dt
import importlib.util
import json
import pathlib
import sqlite3
import sys

import pytest
from brain.console import overview_views
from brain.mind_loop import freshness
from brain.mind_loop.loop import MindConfig, MindLoop
from brain.store import Store
from mind.common import iso, local_date
from mind.rhythm import DayCell

from mind import drives, nightly, rhythm

ROOT = pathlib.Path(__file__).resolve().parents[2]
#: 2026-09-10 12:00 America/Vancouver, a Thursday (705's constant; its comment says
#: 09-07, the epoch reads 09-10).
NOON = 1_789_066_800.0
DAY = 86400.0
TZ = rhythm.DEFAULT_TZ


def _tool():
    path = ROOT / "tools" / "rhythm_relearn.py"
    spec = importlib.util.spec_from_file_location("rhythm_relearn", path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules["rhythm_relearn"] = mod
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture()
def db(tmp_path):
    path = tmp_path / "hexapod.db"
    with Store.open(path):
        pass
    return path


def _store(path):
    return Store.open(path)


def _put(path, source: str, at: float, payload: dict) -> None:
    """One ledger row stamped `at`, as its writer would have stamped it."""
    with sqlite3.connect(path) as conn:
        conn.execute("INSERT INTO ledger (ts, writer, source, json) VALUES (?, ?, ?, ?)",
                     (iso(at), "test", source, json.dumps(payload)))


def _day(at: float) -> str:
    return local_date(at, TZ)


def _local(at_day: float, hour: int, minute: int = 0, second: int = 0) -> float:
    """`hour:minute:second` local on the local day of `at_day`."""
    from zoneinfo import ZoneInfo

    d = _dt.date.fromisoformat(_day(at_day))
    return _dt.datetime(d.year, d.month, d.day, hour, minute, second,
                        tzinfo=ZoneInfo(TZ)).timestamp()


def _seed_false_baseline(path) -> dict:
    """The poison as 705 read it: three days folded from non-samples, every
    cell presence 0.0."""
    baseline = rhythm.empty_baseline()
    for back in (3, 2, 1):
        rhythm.fold_day(baseline, _day(NOON - back * 20 * DAY),
                        {"wkdy:16": DayCell(observations=1, present=0),
                         "wkdy:19": DayCell(observations=1, present=0)})
    with _store(path) as store:
        store.set("state", rhythm.BASELINE_STATE, {"json": baseline}, writer=rhythm.WRITER)
        return dict(store.get("state", rhythm.BASELINE_STATE))


def _state(path, key):
    with _store(path) as store:
        return store.get("state", key)


def _counts(path) -> tuple[int, int]:
    with sqlite3.connect(path) as conn:
        return (conn.execute("SELECT count(*) FROM state").fetchone()[0],
                conn.execute("SELECT count(*) FROM ledger").fetchone()[0])


def _retired_keys(path) -> list[str]:
    with sqlite3.connect(path) as conn:
        return [r[0] for r in conn.execute(
            "SELECT key FROM state WHERE key LIKE ?", (rhythm.BASELINE_STATE + ".retired-%",))]


# ------------------------------------------------- (1) the retire


def test_retire_keeps_the_old_row_under_its_dated_key_and_the_live_one_is_empty(db):
    tool = _tool()
    old = _seed_false_baseline(db)
    stamp = old["updated_at"][:10].replace("-", "")
    key = f"{rhythm.BASELINE_STATE}.retired-{stamp}"
    before = _counts(db)

    #: --dry-run is the default: it counts and writes nothing
    assert tool.main(["--db", str(db), "--now", str(NOON)]) == 0
    assert _state(db, rhythm.BASELINE_STATE)["json"] == old["json"]
    assert _retired_keys(db) == []

    report = tool.run(db, apply=True, now=NOON)
    assert report["retire"]["to"] == key
    kept = _state(db, key)
    assert kept["json"] == old["json"]
    assert (kept["ts"], kept["updated_at"], kept["writer"]) == (
        old["ts"], old["updated_at"], old["writer"])
    live = _state(db, rhythm.BASELINE_STATE)["json"]
    assert live["days_folded"] == [] and live["cells_coarse"] == {} and live["class_means"] == {}
    assert live[tool.MARK]["retired_to"] == key

    #: idempotent, and it deletes nothing
    again = tool.run(db, apply=True, now=NOON)
    assert again["retire"]["action"] == "already retired"
    assert _retired_keys(db) == [key]
    assert _state(db, key)["json"] == old["json"]
    assert _state(db, rhythm.BASELINE_STATE)["json"] == live
    after = _counts(db)
    assert after[0] == before[0] + 1 and after[1] >= before[1]


# ------------------------------------------------- (1) the minimum


def _at(day: int, hour: int, minute: int = 0) -> float:
    """2026-09 local; the 3rd/4th are Thursday/Friday, the 7th a Monday."""
    from zoneinfo import ZoneInfo

    return _dt.datetime(2026, 9, day, hour, minute, tzinfo=ZoneInfo(TZ)).timestamp()


def _tick_present(store, now: float):
    return rhythm.tick(store, now, inputs=rhythm.RhythmInputs(
        room={"camera_ok": True, "ts": iso(now)}, identities_present=1))


def test_a_baseline_under_its_minimum_of_folded_days_raises_no_deviation(tmp_path):
    """ONE weekday folded, nobody at 10-17h. The 9h cell is absent, so the
    expectation is the CLASS MEAN, whose `n` is 8 (one per cell per day) --
    "confident" by `COARSE_MIN_N` from a single day. That is how the false
    baseline raised `presence_unexpected` at 9h, 10h-15h and 0h, hours it had
    no cell for (bench/706/12). Under `MIN_CLASS_DAYS` folded days of the
    class, the comparator raises nothing; at the minimum it raises it."""
    cells = {f"wkdy:{h}": DayCell(observations=4, present=0) for h in range(10, 18)}
    with Store.open(tmp_path / "hexapod.db") as store:
        baseline = rhythm.empty_baseline()
        rhythm.fold_day(baseline, _day(_at(4, 12)), cells)
        assert baseline["class_means"]["wkdy"]["n"] >= rhythm.COARSE_MIN_N
        store.set("state", rhythm.BASELINE_STATE, {"json": baseline}, writer="test")
        first = _tick_present(store, _at(7, 9))
        later = _tick_present(store, _at(7, 9, 11))
        assert first["deviations_raw"] == [] and later["deviations"] == []
        assert later["class_days"] == 1
        assert store.query("ledger", where={"source": rhythm.LEDGER_SOURCE}) == []

        assert rhythm.MIN_CLASS_DAYS == rhythm.COARSE_MIN_N
        rhythm.fold_day(baseline, _day(_at(3, 12)), cells)
        store.set("state", rhythm.BASELINE_STATE, {"json": baseline}, writer="test")
        _tick_present(store, _at(7, 9, 20))
        ripe = _tick_present(store, _at(7, 9, 31))
        assert [d["kind"] for d in ripe["deviations"]] == ["presence_unexpected"]
        assert ripe["class_days"] == 2


def test_the_live_baseline_after_the_retire_raises_nothing(db):
    tool = _tool()
    _seed_false_baseline(db)
    tool.run(db, apply=True, now=NOON)
    with _store(db) as store:
        _tick_present(store, NOON)
        row = _tick_present(store, NOON + rhythm.DEV_PERSIST_S + 1)
        assert row["deviations_raw"] == [] and row["class_days"] == 0


# ------------------------------------------------- (2) the rebuild and the catch-up


def test_the_rebuild_rule():
    """enter/reappear open a key (an enter's `retired_from` hands its opening
    on), its leave closes it, a perception restart closes all, and a key that
    falls silent with no leave for `MAX_SILENT_S` has closed AT ITS LAST ROW
    (planning on 706's review: a silence is not presence; `MAX_SILENT_S` only
    decides that the key is gone)."""
    tool = _tool()
    t0 = NOON
    rows = [
        (t0, {"event": "person.enter", "key": "anon:1"}),
        (t0 + 100, {"event": "person.enter", "key": "id:Ryan", "retired_from": "anon:1"}),
        (t0 + 200, {"event": "person.leave", "key": "id:Ryan", "present_s": 200.0}),
        (t0 + 300, {"event": "person.reappear", "key": "id:Ryan"}),
        (t0 + 400, {"event": "tick_stopped"}),
        (t0 + 500, {"event": "person.enter", "key": "tr:ghost"}),
        (t0 + 900, {"event": "person.enter", "key": "tr:ghost"}),
    ]
    spans = tool.presence_spans(rows, end=t0 + 10 * 3600)
    assert spans == [(t0, t0 + 200), (t0 + 300, t0 + 400), (t0 + 500, t0 + 900)]
    present = tool.Presence(spans)
    assert present.at(t0 + 150) and not present.at(t0 + 250) and present.at(t0 + 350)
    assert not present.at(t0 + 450) and present.at(t0 + 600)
    #: A SILENT KEY CLOSES AT ITS LAST ROW, not a silence later
    assert not present.at(t0 + 901) and not present.at(t0 + 900 + tool.MAX_SILENT_S)
    #: and the close is decided by the silence, not by the key's next row: a
    #: ghost that shows again two hours on is two visits, not one of two hours
    back = t0 + 900 + 2 * tool.MAX_SILENT_S
    spans = tool.presence_spans(rows + [(back, {"event": "person.enter", "key": "tr:ghost"}),
                                        (back + 60, {"event": "person.leave", "key": "tr:ghost"})],
                                end=t0 + 10 * 3600)
    assert spans[-2:] == [(t0 + 500, t0 + 900), (back, back + 60)]
    #: a key still inside `MAX_SILENT_S` of the read's end is open at the end
    assert tool.presence_spans(rows, end=t0 + 1000)[-1] == (t0 + 500, t0 + 1000)
    #: the bound sits under the nearer deviation edge, so a day mis-read by
    #: up to the bound cannot carry a never-here hour past 0.15 or an
    #: always-here one under 0.85
    assert tool.DISAGREE_BOUND < min(rhythm.PRESENCE_UNEXPECTED_BELOW,
                                     1.0 - rhythm.ABSENCE_UNEXPECTED_ABOVE)


def _seed_day(path, at_day: float, *, gate_lies: bool = False, samples_lie: bool = False,
              gate: bool = True, samples: bool = False) -> None:
    """08:00-12:00 local on `at_day`: perception's minute heartbeat; he comes
    in at 09:00 and leaves at 09:50; the gate's room read each minute."""
    enter, leave = _local(at_day, 9), _local(at_day, 9, 50)
    _put(path, "perception", enter, {"event": "person.enter", "at": iso(enter), "key": "id:Ryan"})
    _put(path, "perception", leave, {"event": "person.leave", "at": iso(leave), "key": "id:Ryan",
                                     "present_s": leave - enter})
    for k in range(240):
        at = _local(at_day, 8) + 60 * k + 30
        _put(path, "perception", at, {"event": "tick_summary", "from": iso(at - 60),
                                      "to": iso(at), "camera_ok": True})
        here = enter <= at < leave
        if gate:
            said = (not here) if (gate_lies and at < _local(at_day, 10, 30)) else here
            _put(path, "gateway", at + 5, {"kind": "gate", "detail": {"addressing": {
                "room": "present" if said else "nobody-visible"}}})
        if samples:
            said = (not here) if (samples_lie and at < _local(at_day, 10, 30)) else here
            _put(path, drives.PRESENCE_SAMPLE_SOURCE, at + 10, {
                "event": drives.PRESENCE_SAMPLE_EVENT, "ts": iso(at + 10),
                drives.PRESENCE_SAMPLE_PRESENT: said, "camera_ok": True})


def test_the_catch_up_folds_the_rebuilt_days_after_the_retire(db):
    tool = _tool()
    _seed_false_baseline(db)
    for back in (2, 1):
        _seed_day(db, NOON - back * DAY)
    report = tool.run(db, apply=True, now=NOON)
    days = [_day(NOON - 2 * DAY), _day(NOON - DAY)]
    catch = report["catch_up"]
    assert catch["refused"] is None, catch
    assert catch["check"]["gate"]["minutes"] == 480 and catch["check"]["gate"]["disagree"] == 0
    assert catch["folded"] == days
    live = _state(db, rhythm.BASELINE_STATE)["json"]
    assert live["days_folded"] == days
    assert live["samples_by_day"] == {d: 240 for d in days}
    assert live[tool.MARK]["rebuilt_days"] == days
    cells = live["cells_coarse"]
    #: Tue and Wed: he was here 09:00-09:50 and at no other hour seen
    assert sorted(cells) == ["wkdy:10", "wkdy:11", "wkdy:8", "wkdy:9"]
    assert cells["wkdy:9"]["presence_p"] == pytest.approx(50 / 60, abs=0.02)
    assert cells["wkdy:8"]["presence_p"] == 0.0 and cells["wkdy:11"]["presence_p"] == 0.0
    #: idempotent: a second run folds nothing again
    again = tool.run(db, apply=True, now=NOON)
    assert again["catch_up"]["folded"] == []
    assert _state(db, rhythm.BASELINE_STATE)["json"]["days_folded"] == days


@pytest.mark.parametrize("lie", ["gate", "samples", "no_check"])
def test_the_catch_up_refuses_beyond_the_bound(db, lie):
    tool = _tool()
    _seed_false_baseline(db)
    for back in (2, 1):
        _seed_day(db, NOON - back * DAY, gate_lies=lie == "gate", gate=lie != "no_check",
                  samples=lie == "samples", samples_lie=lie == "samples")
    report = tool.run(db, apply=True, now=NOON)
    catch = report["catch_up"]
    assert catch["refused"], catch
    assert catch["folded"] == []
    if lie != "no_check":
        check = catch["check"]["gate" if lie == "gate" else "samples"]
        assert check["disagree"] / check["minutes"] > tool.DISAGREE_BOUND
    #: the retire still happened: the live baseline is empty, the old one kept
    assert _state(db, rhythm.BASELINE_STATE)["json"]["days_folded"] == []
    assert len(_retired_keys(db)) == 1


# ------------------------------------------------- (3) the nightly says what it folded


def test_rhythm_fold_fails_at_zero_samples_on_a_day_perception_was_publishing(db):
    target = _dt.date.fromisoformat(_day(NOON))
    yesterday = _day(NOON - DAY)
    _put(db, "perception", NOON - DAY, {"event": "tick_summary", "to": iso(NOON - DAY)})
    with _store(db) as store:
        out = rhythm.nightly(store, None, target, now=NOON)
    assert out["ok"] is False
    assert out["no_samples_while_publishing"] == [yesterday]
    assert out["folded"] == [] and out["samples"] == {}
    assert nightly.failed_outcome(nightly.DONE, out) == nightly.FAILED


def test_rhythm_fold_reports_the_days_and_samples_it_folded(db):
    target = _dt.date.fromisoformat(_day(NOON))
    yesterday = _day(NOON - DAY)
    for k in range(30):
        at = NOON - DAY + 60 * k
        _put(db, "perception", at, {"event": drives.PRESENCE_SAMPLE_EVENT, "ts": iso(at),
                                    drives.PRESENCE_SAMPLE_PRESENT: k < 10, "camera_ok": True})
    with _store(db) as store:
        out = rhythm.nightly(store, None, target, now=NOON)
        saved = store.get("state", rhythm.BASELINE_STATE)["json"]
    assert out["ok"] is True
    assert out["folded"] == [yesterday] and out["samples"] == {yesterday: 30}
    assert out["no_samples_while_publishing"] == []
    assert saved["samples_by_day"] == {yesterday: 30}
    assert saved["updated"] == NOON


def test_a_day_the_robot_was_off_is_no_failure(db):
    """No perception row at all on the day: the robot being off is not
    evidence (rule 149), and not a failed fold either."""
    with _store(db) as store:
        out = rhythm.nightly(store, None, _dt.date.fromisoformat(_day(NOON)), now=NOON)
    assert out["ok"] is True and out["no_samples_while_publishing"] == []


# ------------------------------------------------- (5) the staleness marks


def _end_of(day: str) -> float:
    from zoneinfo import ZoneInfo

    d = _dt.date.fromisoformat(day) + _dt.timedelta(days=1)
    return _dt.datetime(d.year, d.month, d.day, tzinfo=ZoneInfo(TZ)).timestamp()


def _seed_learned(store, newest_back: int) -> str:
    baseline = rhythm.empty_baseline()
    newest = _day(NOON - newest_back * DAY)
    older = _day(NOON - (newest_back + 1) * DAY)
    for day in (older, newest):
        rhythm.fold_day(baseline, day, {"wkdy:9": DayCell(observations=4, present=2)})
    baseline["samples_by_day"] = {older: 900, newest: 1234}
    store.set("state", rhythm.BASELINE_STATE, {"json": baseline}, writer="test")
    return newest


def test_the_rhythm_period_is_two_nights_and_the_window(db):
    """The fold on the night after day T writes day T-1 (rule 160: past days
    only), so the newest folded day ends two days before the window's end at
    the latest. Bound from the same literals and held equal here."""
    h, m = (int(x) for x in nightly.WINDOW_END.split(":"))
    assert freshness.RHYTHM_PERIOD_S == 2 * DAY + h * 3600 + m * 60


def test_the_staleness_marks_carry_the_rhythm(db):
    with _store(db) as store:
        newest = _seed_learned(store, newest_back=1)
        feel = overview_views.overview(store, now=NOON)["feel"]
        assert feel["rhythm_age_s"] == pytest.approx(NOON - _end_of(newest))
        assert feel["rhythm_stale"] is False
        assert feel["rhythm_days_n"] == 2 and feel["rhythm_samples_n"] == 1234
        loop = MindLoop(store=store, gateway=None,
                        config=MindConfig(enabled=True, prompts_root="prompts"),
                        clock=lambda: NOON)
        mark = loop.health()["rhythm"]
        assert mark["stale"] is False and mark["period_s"] == float(freshness.RHYTHM_PERIOD_S)
        assert mark["days_folded"] == 2 and mark["samples"] == 1234
        assert mark["newest_day"] == newest

        _seed_learned(store, newest_back=10)
        assert overview_views.overview(store, now=NOON)["feel"]["rhythm_stale"] is True
        assert loop.health()["rhythm"]["stale"] is True


def test_an_empty_rhythm_is_absent_with_its_reason_and_never_fresh(db):
    with _store(db) as store:
        store.set("state", rhythm.BASELINE_STATE, {"json": rhythm.empty_baseline()}, writer="t")
        got = overview_views.overview(store, now=NOON)
        assert got["feel"]["rhythm_days_n"] == 0
        for name in ("rhythm_age_s", "rhythm_stale", "rhythm_samples_n"):
            assert got["feel"][name] is None, name
            assert len(got["absent"][f"feel.{name}"]) > 20, name


def test_the_feel_page_shows_the_rhythm():
    page = (ROOT / "console" / "index.html").read_text(encoding="utf-8")
    for name in ("rhythm_age_s", "rhythm_stale", "rhythm_days_n", "rhythm_samples_n"):
        assert f'"{name}"' in page, name
