"""BRIEF 831: an object row never seen again after its first day is deleted.

personality.md section 2.1 (the room model's objects), on Ryan's word:
"unless objects can be consistantly identified they should truely expire and
be deleted". On gx10-1 12-06, 377,790 object rows; 305,940 of them were made
more than 7 note days before, seen on no later day and referred to by nothing.

`mind.objects_expiry` is the nightly leg (`objects_expiry`): an `entities`
row of kind `object` whose `ts` and `last_seen` fall in one note day, made
more than `objects.unseen_expire_days` (7) note days before the leg's day and
referred to by nothing, is DELETED (`Store.delete_if`, compare-and-delete),
with its crops under the things root; one `memory` ledger row a night.

EVERY DAY HERE IS DERIVED FROM THE ROW IT SEEDS: the store stamps `ts` from
the clock the suite runs under (shifted by `make test-clock`), the test reads
it back, and the leg's day is that row's note day (`mind.daynotes`, 04:00 to
04:00 local) plus 8 (deleted), plus 6 (kept) or plus 400.
"""

from __future__ import annotations

import datetime as _dt
import importlib.util
import json
import pathlib
import sqlite3
import time
from zoneinfo import ZoneInfo

import pytest
from brain.store import Store
from mind.common import DEFAULT_TZ

from tests.rules.live_state import no_live_state_dir  # noqa: F401

DAY_S = 86400.0
WRITER = "perception.objects"
REPO = pathlib.Path(__file__).resolve().parents[2]


def _iso(ts: float) -> str:
    return _dt.datetime.fromtimestamp(ts, _dt.UTC).isoformat(timespec="milliseconds") \
        .replace("+00:00", "Z")


def _epoch(text: str) -> float:
    return _dt.datetime.fromisoformat(text.replace("Z", "+00:00")).timestamp()


def _day_of(ts: float) -> _dt.date:
    """The robot's day (04:00 to 04:00 local) the stamp falls in."""
    local = _dt.datetime.fromtimestamp(ts, ZoneInfo(DEFAULT_TZ))
    return (local - _dt.timedelta(hours=4)).date()


@pytest.fixture
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as handle:
        yield handle


@pytest.fixture(autouse=True)
def _no_live_crops(tmp_path, monkeypatch):
    """No test reads or rewrites the box's own crops: the root is tmp's."""
    monkeypatch.setenv("PERCEPTION_THING_CROPS_DIR", str(tmp_path / "no-things"))


@pytest.fixture
def leg(monkeypatch):
    """The leg, with perception's rehydration window narrowed to ONE row (the
    `fresh` thing each seed writes last), so the rows under test are outside
    it as they are on the box, where 1000 rows are hours old."""
    from mind import objects_expiry

    monkeypatch.setattr(objects_expiry, "REHYDRATE_LIMIT", 1)
    return objects_expiry


def _thing(store: Store, key: str, label: str, *, seen: float | None = None) -> dict:
    """An object row as perception writes it, seen now (or at `seen`)."""
    store.set("entities", key, {
        "kind": "object", "label": label, "confidence": 0.5, "yaw": 0.1,
        "frame": "head_camera", "source": "head",
        "last_seen": _iso(time.time() if seen is None else seen)}, writer=WRITER)
    row = store.get("entities", key)
    assert row is not None
    return row


def _fresh(store: Store, made: float) -> None:
    """The newest row by `last_seen`: what perception would rehydrate."""
    _thing(store, "obj:clock:1", "clock", seen=made + 900 * DAY_S)


def _crop(root: pathlib.Path, key: str, at: float, n: int) -> pathlib.Path:
    day = root / _dt.datetime.fromtimestamp(at, _dt.UTC).strftime("%Y-%m-%d")
    day.mkdir(parents=True, exist_ok=True)
    name = f"crop-{n}.jpg"
    (day / name).write_bytes(b"\xff\xd8" + bytes(100 + n))
    with open(day / "crops.jsonl", "a", encoding="utf-8") as handle:
        handle.write(json.dumps({"thing_key": key, "file": name, "crop_id": f"c{n}"}) + "\n")
    return day / name


def _rows(store: Store, event: str) -> list[dict]:
    return store.query("ledger", where={"source": "becoming", "event": event})


# ================================================================ the rule


def test_a_row_made_8_days_before_with_no_later_sighting_is_deleted(store, leg, tmp_path):
    row = _thing(store, "obj:lamp:7", "lamp")
    made = _epoch(row["ts"])
    _fresh(store, made)
    leg_day = _day_of(made) + _dt.timedelta(days=8)
    root = tmp_path / "things"
    crop = _crop(root, "obj:lamp:7", made, 1)
    kept_crop = _crop(root, "obj:clock:1", made, 2)
    #: A person row as old: never deleted.
    store.set("entities", "anon:0a0a0a", {"kind": "person", "last_seen": row["last_seen"]},
              writer="perception.room")
    out = leg.nightly(store, None, leg_day, env={leg.CROPS_DIR_ENV: str(root)})
    assert out["deleted"] == 1 and out["by_label"] == {"lamp": 1}, out
    assert store.get("entities", "obj:lamp:7") is None
    assert store.get("entities", "anon:0a0a0a") is not None
    assert store.get("entities", "obj:clock:1") is not None
    #: Its crop goes with it, by its sidecar line; another thing's stays.
    assert not crop.exists() and kept_crop.exists()
    assert out["crops"]["files"] == 1 and out["crops"]["bytes"] == 103
    lines = (crop.parent / "crops.jsonl").read_text().splitlines()
    assert [json.loads(x)["thing_key"] for x in lines] == ["obj:clock:1"]
    rows = _rows(store, leg.LEDGER_EVENT)
    assert len(rows) == 1 and rows[0]["json"]["deleted"] == 1
    assert rows[0]["json"]["day"] == leg_day.isoformat()


def test_a_row_made_6_days_before_is_not_deleted(store, leg):
    row = _thing(store, "obj:lamp:7", "lamp")
    made = _epoch(row["ts"])
    _fresh(store, made)
    out = leg.nightly(store, None, _day_of(made) + _dt.timedelta(days=6))
    assert out["deleted"] == 0, out
    assert store.get("entities", "obj:lamp:7") is not None


def test_a_row_seen_on_a_second_day_is_never_deleted(store, leg):
    row = _thing(store, "obj:shelf:3", "shelf")
    made = _epoch(row["ts"])
    #: Seen again the next note day: consistently identified.
    _thing(store, "obj:shelf:3", "shelf", seen=made + DAY_S + 60)
    assert _epoch(store.get("entities", "obj:shelf:3")["ts"]) == made
    _fresh(store, made)
    for days in (8, 400):
        out = leg.nightly(store, None, _day_of(made) + _dt.timedelta(days=days))
        assert out["deleted"] == 0, out
    assert out["kept"] == {"seen_later": 1}, out
    assert store.get("entities", "obj:shelf:3") is not None


def test_a_row_a_curiosity_refers_to_is_kept(store, leg):
    row = _thing(store, "obj:poster:2", "poster")
    made = _epoch(row["ts"])
    _fresh(store, made)
    #: The subconscious's wonder about a thing seen cites the ledger row of
    #: its sighting (`subconscious.Event.cite`), whose key is the thing's.
    seen = store.append("ledger", {"source": "perception", "json": {
        "event": "object.enter", "key": "obj:poster:2", "label": "poster"}},
        writer="perception.objects")
    store.set("state", "curiosity.what-is-on-the-poster", {"json": {
        "question": "what is on the poster?", "status": "open",
        "cites": [{"table": "ledger", "id": seen, "kind": "object.enter"}]}},
        writer="mind.residents")
    out = leg.nightly(store, None, _day_of(made) + _dt.timedelta(days=8))
    assert out["deleted"] == 0, out
    assert out["kept"] == {"referred:curiosity": 1}, out
    assert store.get("entities", "obj:poster:2") is not None


def test_a_row_named_in_the_names_row_or_held_by_perception_is_kept(store, leg, monkeypatch):
    row = _thing(store, "obj:bottle:4", "bottle")
    made = _epoch(row["ts"])
    _fresh(store, made)
    store.set("state", "perception.objects.names", {"json": {"things": {
        "obj:bottle:4": {"label": "bottle", "names": {"bottle": 3, "vase": 1}}}}},
        writer=WRITER)
    leg_day = _day_of(made) + _dt.timedelta(days=8)
    assert leg.plan(store, leg_day)["kept"] == {"referred:names": 1}
    store.set("state", "perception.objects.names", {"json": {"things": {}}}, writer=WRITER)
    #: Inside perception's rehydration window (the leg's own 1000): kept.
    monkeypatch.setattr(leg, "REHYDRATE_LIMIT", 1000)
    assert leg.plan(store, leg_day)["kept"] == {"referred:perception": 1}


def test_the_legs_second_run_deletes_nothing(store, leg):
    row = _thing(store, "obj:lamp:7", "lamp")
    made = _epoch(row["ts"])
    _thing(store, "obj:lamp:8", "lamp", seen=made)
    _fresh(store, made)
    leg_day = _day_of(made) + _dt.timedelta(days=8)
    assert leg.nightly(store, None, leg_day)["deleted"] == 2
    again = leg.nightly(store, None, leg_day)
    assert again["deleted"] == 0 and again["moved"] == 0, again
    assert len(_rows(store, leg.LEDGER_EVENT)) == 1, "one ledger row for the night"


def test_a_row_that_moved_since_the_read_is_not_deleted(store, leg):
    row = _thing(store, "obj:lamp:7", "lamp")
    made = _epoch(row["ts"])
    #: Read as it was; a sighting has landed since.
    _thing(store, "obj:lamp:7", "lamp", seen=made + DAY_S)
    assert store.delete_if("entities", {"obj:lamp:7": {
        "ts": row["ts"], "last_seen": row["last_seen"]}}) == []
    assert store.get("entities", "obj:lamp:7") is not None


def test_a_bulk_night_deletes_nothing(store, leg, monkeypatch):
    row = _thing(store, "obj:lamp:7", "lamp")
    made = _epoch(row["ts"])
    _fresh(store, made)
    monkeypatch.setattr(leg, "NIGHT_MAX", 0)
    out = leg.nightly(store, None, _day_of(made) + _dt.timedelta(days=8))
    assert out["refused"] == "bulk" and out["deleted"] == 0, out
    assert store.get("entities", "obj:lamp:7") is not None


def test_the_days_are_a_console_setting_read_live(store, leg):
    from brain.console import knobs

    from perception import thing_crops

    spec = knobs.CATALOGUE_BY_NAME[leg.EXPIRE_DAYS_KNOB]
    assert spec.value == leg.EXPIRE_DAYS == 7
    assert leg.EXPIRE_DAYS_KNOB in knobs.READ_BY_THE_NIGHT
    assert knobs.public({"key": spec.name, "value": 7})["live"] is True
    #: The floor is above the crops' ring, so the writer never appends to a
    #: day directory the leg rewrites.
    assert spec.min == leg.EXPIRE_DAYS_MIN > thing_crops.KEEP_DAYS
    row = _thing(store, "obj:lamp:7", "lamp")
    made = _epoch(row["ts"])
    _fresh(store, made)
    store.set("knobs", spec.name, {"value": 10}, writer="brain.console")
    assert leg.expire_days(store) == 10
    assert leg.nightly(store, None, _day_of(made) + _dt.timedelta(days=8))["deleted"] == 0
    store.set("knobs", spec.name, {"value": 1}, writer="brain.console")
    assert leg.expire_days(store) == leg.EXPIRE_DAYS_MIN


def test_the_leg_is_a_registered_nightly_faculty():
    from mind import faculties

    live = {f.name: f for f in faculties.assemble()}
    assert "objects_expiry" in live and live["objects_expiry"].timeout_s == 120.0
    assert faculties.skipped() == {}


def test_the_spellings_are_perceptions():
    from mind import objects_expiry as leg
    from perception import objects, row_keys, thing_crops

    assert leg.KIND == objects.ENTITY_KIND and leg.KEY_PREFIX == objects.KEY_PREFIX
    assert leg.REHYDRATE_LIMIT == objects.OBJECT_REHYDRATE_LIMIT
    assert leg.NAMES_STATE_KEY == row_keys.OBJECT_NAMES_STATE_KEY
    assert leg.ROOM_STATE_KEY == row_keys.ROOM_STATE_KEY
    assert leg.CROPS_DIR_ENV == thing_crops.DIR_ENV
    assert leg.CROPS_DEFAULT_DIR == thing_crops.DEFAULT_DIR
    assert leg.CROPS_SIDECAR == thing_crops.SIDECAR


# ============================================================ the first run


def _tool():
    path = REPO / "tools" / "repair_831_object_expiry.py"
    spec = importlib.util.spec_from_file_location("repair_831_object_expiry", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_the_first_run_plans_as_the_leg_does_and_refuses_a_moved_count(
        store, leg, tmp_path, monkeypatch, capsys):
    tool = _tool()
    monkeypatch.setattr(tool, "REHYDRATE_LIMIT", 1)
    for name in ("KIND", "LEDGER_SOURCE", "LEDGER_EVENT", "EXPIRE_DAYS", "EXPIRE_DAYS_MIN",
                 "EXPIRE_DAYS_MAX", "NAMES_STATE_KEY", "ROOM_STATE_KEY", "CROPS_DIR_ENV",
                 "CROPS_DEFAULT_DIR", "CROPS_SIDECAR"):
        assert getattr(tool, name) == getattr(leg, name), name
    assert tool.KNOB == leg.EXPIRE_DAYS_KNOB and tool.TZ == DEFAULT_TZ
    row = _thing(store, "obj:lamp:7", "lamp")
    made = _epoch(row["ts"])
    _thing(store, "obj:shelf:3", "shelf", seen=made)
    _thing(store, "obj:shelf:3", "shelf", seen=made + DAY_S + 60)
    _thing(store, "obj:poster:2", "poster", seen=made)
    store.set("state", "perception.objects.names", {"json": {"things": {
        "obj:poster:2": {"label": "poster"}}}}, writer=WRITER)
    _fresh(store, made)
    store.set("entities", "anon:0a0a0a", {"kind": "person", "last_seen": row["last_seen"]},
              writer="perception.room")
    leg_day = _day_of(made) + _dt.timedelta(days=8)
    root = tmp_path / "things"
    _crop(root, "obj:lamp:7", made, 1)
    db = store.path
    conn = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    try:
        found = tool.plan(conn, leg_day)
    finally:
        conn.close()
    assert {r["key"] for r in found["delete"]} == \
        {r["key"] for r in leg.plan(store, leg_day)["delete"]} == {"obj:lamp:7"}
    assert found["kept"] == {"seen_later": 2, "referred:names": 1}
    args = ["--db", str(db), "--crops-dir", str(root), "--day", leg_day.isoformat()]
    assert tool.main([*args, "--json"]) == 0
    dry = json.loads(capsys.readouterr().out)
    assert dry["would_delete"] == 1 and dry["crops"]["files"] == 1
    assert dry["referred_by_kind"] == {"names": 1}
    #: A live count other than the dry run's: nothing is deleted.
    assert tool.main([*args, "--apply", "--expect", "2"]) == 3
    assert store.get("entities", "obj:lamp:7") is not None
    monkeypatch.setattr(tool, "YIELD_S", 0.0)
    assert tool.main([*args, "--apply", "--expect", "1"]) == 0
    done = json.loads(capsys.readouterr().out)
    assert done["deleted"] == 1 and done["crops"]["files"] == 1
    assert {"page_count", "freelist_count"} <= set(done["before"]) & set(done["after"])
    assert store.get("entities", "obj:lamp:7") is None
    assert store.get("entities", "anon:0a0a0a") is not None
    assert [r["json"]["first_run"] for r in _rows(store, leg.LEDGER_EVENT)] == [True]
    #: And the night after it has nothing left.
    assert leg.nightly(store, None, leg_day)["deleted"] == 0


# ============================================ 831b: what a delete must not do


def _moment(store: Store, now: float):
    from brain.social import moment as moment_mod

    made = moment_mod.Moment.__new__(moment_mod.Moment)
    made._store = store              # noqa: SLF001
    made._view_noted = None          # noqa: SLF001
    made._wall = lambda: now         # noqa: SLF001
    made.curiosities_noted = 0
    return made


def test_a_label_whose_every_row_is_deleted_is_not_new_to_the_room(store, leg):
    from mind import residents

    row = _thing(store, "obj:candle:1", "candle")
    made = _epoch(row["ts"])
    seen = _epoch(row["last_seen"])
    _fresh(store, made)
    out = leg.nightly(store, None, _day_of(made) + _dt.timedelta(days=8))
    assert out["deleted"] == 1 and store.query(
        "entities", where={"kind": "object", "label": "candle"}) == []
    #: Ten days on, inside the 30-day horizon: the moment arms nothing, the
    #: label is held before, last seen as it was.
    wall = seen + 10 * DAY_S
    _moment(store, wall)._note_view(why="object", subject="candle")   # noqa: SLF001
    key = f"{residents.CURIOSITY_PREFIX}view.object.candle"
    assert store.get("state", key) is None, "a deleted label armed 'new to the room'"
    assert residents.label_held_before(store, "candle", wall) is True
    assert residents.label_last_seen(store, "candle", wall) == seen
    #: Its label kept its span, folded before the row went.
    kept = store.get("state", "mind.objects.label_seen")["json"]["labels"]["candle"]
    assert (_epoch(kept["first_ts"]), _epoch(kept["last_seen"]), kept["deleted"]) == \
        (made, seen, 1)
    #: Past the horizon it is new again, and the question names its last day.
    later = seen + residents.VIEW_FORGOTTEN_S + DAY_S
    assert residents.label_held_before(store, "candle", later) is False
    _moment(store, later)._note_view(why="object", subject="candle")   # noqa: SLF001
    got = store.get("state", key)["json"]
    assert got["question"] == residents.new_label_question("candle", seen)
    assert "since" in got["question"]


def test_the_nights_row_is_a_ledger_row_recall_never_takes(store, leg):
    row = _thing(store, "obj:lamp:7", "lamp")
    made = _epoch(row["ts"])
    _fresh(store, made)
    leg.nightly(store, None, _day_of(made) + _dt.timedelta(days=8))
    rows = _rows(store, leg.LEDGER_EVENT)
    assert len(rows) == 1 and leg.LEDGER_SOURCE == "becoming"
    #: The recall index's own trigger (migration 0024) names its sources.
    trigger = " ".join(r[0] for r in store.read_sql(
        "SELECT sql FROM sqlite_master WHERE type = 'trigger' AND sql LIKE "
        "'%ledger_recall_fts%'"))
    assert "'memory'" in trigger and f"'{leg.LEDGER_SOURCE}'" not in trigger
    #: The index holds no term of it (`lamp` is in its counts by label).
    assert rows[0]["json"]["by_label"] == {"lamp": 1}
    assert store.read_sql("SELECT rowid FROM ledger_recall_fts WHERE ledger_recall_fts "
                          "MATCH ?", ("lamp",)) == []


def test_a_refusing_night_warns_and_the_objects_card_says_so(store, leg, monkeypatch, caplog):
    from brain.console import domain_views

    row = _thing(store, "obj:lamp:7", "lamp")
    made = _epoch(row["ts"])
    _fresh(store, made)
    monkeypatch.setattr(leg, "NIGHT_MAX", 0)
    leg_day = _day_of(made) + _dt.timedelta(days=8)
    with caplog.at_level("WARNING", logger="mind.objects_expiry"):
        leg.nightly(store, None, leg_day)
    assert any("night's bound" in r.getMessage() for r in caplog.records
               if r.levelname == "WARNING")
    got = domain_views.objects(store)["expiry"]
    assert got["refused"] == "bulk" and got["would_delete"] == 1
    assert got["day"] == leg_day.isoformat() and got["night_max"] == 0
    html = (REPO / "console" / "index.html").read_text(encoding="utf-8")
    body = html.split("function expiryLine(", 1)[1].split("\n}\n", 1)[0]
    assert "x.refused" in body and "x.would_delete" in body and "warn" in body
    objects_body = html.split("function objectsBody(", 1)[1].split("\n}\n", 1)[0]
    assert "expiryLine(r.expiry)" in objects_body


def test_the_first_run_keeps_the_labels_as_the_leg_does(store, leg, tmp_path, monkeypatch,
                                                         capsys):
    tool = _tool()
    monkeypatch.setattr(tool, "REHYDRATE_LIMIT", 1)
    monkeypatch.setattr(tool, "YIELD_S", 0.0)
    assert tool.LABEL_SEEN_KEY == "mind." + leg.LABEL_SEEN
    now = time.time()
    rows = [{"label": "lamp", "ts": _iso(now - 3 * DAY_S), "last_seen": _iso(now - 2 * DAY_S)},
            {"label": "lamp", "ts": _iso(now - 5 * DAY_S), "last_seen": _iso(now - 4 * DAY_S)},
            {"label": "cup", "ts": _iso(now - DAY_S), "last_seen": None}]
    once = leg.fold(None, rows, {"lamp": 2})
    assert tool.fold(None, rows, {"lamp": 2}) == once
    assert tool.fold(once, rows[:1], {"cup": 1}) == leg.fold(once, rows[:1], {"cup": 1})
    row = _thing(store, "obj:candle:1", "candle")
    made = _epoch(row["ts"])
    _fresh(store, made)
    leg_day = _day_of(made) + _dt.timedelta(days=8)
    args = ["--db", str(store.path), "--crops-dir", str(tmp_path / "none"),
            "--day", leg_day.isoformat()]
    assert tool.main([*args, "--apply", "--expect", "1"]) == 0
    capsys.readouterr()
    kept = store.get("state", "mind.objects.label_seen")["json"]
    assert kept == leg.fold(None, [row], {"candle": 1})
    assert _rows(store, leg.LEDGER_EVENT)[0]["writer"] == tool.WRITER
