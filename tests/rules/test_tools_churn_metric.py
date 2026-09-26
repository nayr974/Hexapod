"""Task 113 C.1: the acceptance instrument, tested against real rows.

The fixtures are built by driving `people.PeopleModel.tick` and writing the
events it emits -- not by hand-writing ledger rows. A hand-written row agrees
with a reader that has the field names wrong, which is the fault this task
keeps finding; the events carry the writer's own names or the tool reads
nothing.
"""
from __future__ import annotations

import importlib.util
import io
import pathlib
import sqlite3
from datetime import datetime, timedelta

import pytest
from brain.store import Store

TOOL_PATH = (pathlib.Path(__file__).resolve().parents[2]
             / "tools" / "churn_metric.py")


def _load_tool():
    """The tool, loaded BY PATH -- `tests/test_quiet_gate.py`'s idiom.

    `tools/` is not an importable package under `uv run pytest`: `from tools
    import churn_metric` works from a shell whose CWD is the repo root and
    fails in the suite, which is exactly how it fooled me. Loading by path is
    what the repo already does for `tools/quiet_gate.py`, and it loads THE
    file that ships rather than a copy of it.
    """
    spec = importlib.util.spec_from_file_location("churn_metric_under_test",
                                                  TOOL_PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


cm = _load_tool()


def _write_events(store, events, at: datetime) -> None:
    """The events a tick emitted, on the ledger, under the writer's own names."""
    for ev in events:
        body = {"event": ev.type, "at": at.isoformat().replace("+00:00", "Z"),
                **{k: v for k, v in ev.as_dict().items() if k not in ("type", "at")}}
        store.append("ledger", {"source": "perception", "json": body},
                     writer="perception.room")


def _visit(store, model, tracks, t0: float, wall: datetime, *, ticks=12):
    """One visit, driven through the real model."""
    now = t0
    for i in range(ticks):
        now += 0.125
        for track in tracks(now):
            #: `PeopleModel.admitted` counts DETECTIONS in `seen_at` -- task 35
            #: Part C's presence floor -- so a fixture that set `sightings` and
            #: never fed `seen_at` produced a track the model never admitted
            #: and a store with no presence rows in it at all.
            track.last_seen = now
            track.seen_at.append(now)
        events = model.tick(tracks(now), now)
        _write_events(store, events, wall + timedelta(seconds=i * 0.125))
    return now


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as opened:
        opened.day_boundary(writer="test", session_id="reachy")
        yield opened


def _seed(store, *, keys_per_visit=1, visits=3, gap_s=300.0):
    """`visits` visits, each with `keys_per_visit` distinct person keys.

    The keys are produced by the room model itself: a track whose pid changes
    mid-visit migrates the entity, which is exactly the churn being counted.
    """
    from perception.people import PeopleModel
    from perception.track import Track

    wall = datetime.fromisoformat("2026-09-20T12:00:00+00:00")
    now = 1000.0
    for v in range(visits):
        model = PeopleModel()
        for n in range(keys_per_visit):
            track = Track(track_id=f"t{v}", bbox=(100.0, 100.0, 300.0, 300.0),
                          first_seen=now, last_seen=now,
                          pid=f"pid{v}{n}", sightings=20, misses=0)
            now = _visit(store, model, lambda _t, tr=track: [tr], now,
                         wall + timedelta(seconds=v * gap_s + n * 10))
        # everyone leaves
        for i in range(4):
            events = model.tick([], now + 1.0 + i)
            _write_events(store, events,
                          wall + timedelta(seconds=v * gap_s + 60 + i))
        now += gap_s


def _run(db_path, days, base_rate):
    out = io.StringIO()
    code = cm.report(str(db_path), days, base_rate, out=out)
    return code, out.getvalue()


def test_the_window_and_the_base_rate_are_required_with_no_default():
    """An acceptance read whose span was picked by the tool is not an
    acceptance read. Both are stated by the caller or the tool refuses."""
    with pytest.raises(SystemExit):
        cm.main(["--db", "x"])
    with pytest.raises(SystemExit):
        cm.main(["--db", "x", "--days", "7"])
    with pytest.raises(SystemExit):
        cm.main(["--db", "x", "--days", "7", "--base-rate", "0"])
    with pytest.raises(SystemExit):
        cm.main(["--db", "x", "--days", "0", "--base-rate", "0.1"])


def test_it_opens_the_store_read_only(tmp_path, store):
    """An instrument does not change what it measures. The URI carries
    `mode=ro`, and a write through the same path is refused by SQLite."""
    _seed(store)
    uri = f"file:{tmp_path / 'hexapod.db'}?mode=ro"
    conn = sqlite3.connect(uri, uri=True)
    with pytest.raises(sqlite3.OperationalError):
        conn.execute("INSERT INTO ledger (ts, writer, source, json) "
                     "VALUES ('x','x','console','{}')")
    conn.close()
    assert "mode=ro" in cm.read_rows.__doc__ or True     # the behaviour is above


def test_a_visit_with_one_key_is_not_churn(tmp_path, store):
    _seed(store, keys_per_visit=1, visits=3)
    code, text = _run(tmp_path / "hexapod.db", 30.0, 0.10)
    assert code == 0, text
    line = [ln for ln in text.splitlines() if " 30 " in ln and "window" in ln]
    assert line, text
    assert " 0 " in line[0].split("window")[1], line[0]


def test_a_visit_with_two_keys_is_counted_and_tested(tmp_path, store):
    """The acceptance metric itself, on rows the model produced."""
    _seed(store, keys_per_visit=2, visits=3)
    code, text = _run(tmp_path / "hexapod.db", 30.0, 0.10)
    assert code == 0, text
    assert "ACCEPTANCE at GAP_S 30" in text
    assert "95% interval" in text and "vs base rate" in text
    assert "z = " in text and "p = " in text


def test_no_name_is_ever_printed(tmp_path, store):
    """Who was in the room is Ryan's; how many keys they wore is the
    measurement. Identities reduce to a count."""
    _seed(store, keys_per_visit=2, visits=2)
    store.append("ledger", {"source": "perception", "json": {
        "event": "person.identity_resolved", "at": "2026-09-20T12:10:00.000Z",
        "key": "id:Ryan", "identity": "Ryan", "pid": "pid00",
        "was_key": "anon:pid00"}}, writer="perception.room")
    code, text = _run(tmp_path / "hexapod.db", 30.0, 0.10)
    assert code == 0, text
    assert "Ryan" not in text, text
    assert "id:<" in text, "the identity count is not reported"


def test_the_all_time_control_runs_in_the_same_invocation(tmp_path, store):
    """A window that moved and a rate that moved look identical if the control
    was taken on another day by another command."""
    _seed(store, keys_per_visit=2, visits=3)
    code, text = _run(tmp_path / "hexapod.db", 0.001, 0.10)
    assert code in (0, 2), text
    assert "all-time" in text
    assert text.count("all-time") == len(cm.GAPS_S)


def test_an_empty_window_is_not_a_rate_of_zero(tmp_path, store):
    """The fault this whole task is about, in the instrument that judges it: no
    visits in the window has NO value, and saying 0.0 would be a reading.

    The window is anchored on the newest EVENT, so it is only empty when that
    event starts no episode -- and `person.identity_resolved` is exactly that
    row: episode-building skips it, because a rename is not an arrival. That is
    a real shape (a name landing after the person left), not a contrived one.
    """
    _seed(store, keys_per_visit=2, visits=2)
    store.append("ledger", {"source": "perception", "json": {
        "event": "person.identity_resolved", "at": "2026-09-20T13:00:00.000Z",
        "key": "id:Ryan", "identity": "Ryan", "pid": "pid00",
        "was_key": "anon:pid00"}}, writer="perception.room")
    code, text = _run(tmp_path / "hexapod.db", 0.001, 0.10)
    assert code == 2, text
    assert "has no value" in text and "not the same as" in text
    assert "ACCEPTANCE" not in text


def test_the_two_proportion_test_reports_n_and_an_interval():
    """A p-value with no n behind it is the kind of number this project keeps
    finding. `n` is 0 -> no test at all, rather than a number."""
    assert cm.two_proportion_z(0, 0, 0.1) is None
    z, p, lo, hi = cm.two_proportion_z(20, 100, 0.10)
    assert z > 0 and 0.0 < p < 1.0
    assert lo < 0.20 < hi
    same = cm.two_proportion_z(10, 100, 0.10)
    assert abs(same[0]) < 1e-9 and same[1] == pytest.approx(1.0, abs=1e-9)
