"""BRIEF 787 part 1: the bake-off harness (`tools/bakeoff.py`).

It reads the frozen `state.yardstick.sample` row and the newest
`yardstick.label` row per clip, and nothing else; runs ONE arm over every item
and writes one JSON line per item and arm (ids and text only, never a frame);
scores the closed questions against his labels per stratum with every count
shown; and writes, for the best two arms against the current path, a blind
pair list of descriptions with the arm names held in a separate file.

These tests hold: the reads are those two rows only, on a read-only store; a
scoring table from seeded labels; an arm that errors on an item is a row, not a
crash; the bench guard is honoured (an arm stops at his onset and resumes).

Doubles only: the store is a temp file, the guard's watch a scripted source.
Nothing here reaches gx10-1, gx10-2's engines or any live unit.
"""
from __future__ import annotations

import datetime as dt
import json
import pathlib
import queue
import random
import re
import sqlite3
import sys
import time
from typing import Any

import pytest
from brain.console import yardstick as ys
from brain.store import Store

REPO = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "tools"))

import bakeoff  # noqa: E402
import benchguard  # noqa: E402

JPEG = b"\xff\xd8\xff\xd9"


@pytest.fixture(autouse=True)
def _no_ssh(monkeypatch):
    """No test here reaches another box: an ssh from code under test is an error."""
    import subprocess

    real_popen = subprocess.Popen

    def popen(argv, *a, **k):
        first = argv[0] if isinstance(argv, list | tuple) else str(argv).split()[0]
        if "ssh" in str(first):
            raise AssertionError(f"a test tried to ssh: {argv!r}")
        return real_popen(argv, *a, **k)

    monkeypatch.setattr(subprocess, "Popen", popen)


def _iso(at: float) -> str:
    return dt.datetime.fromtimestamp(at, dt.UTC).isoformat(
        timespec="milliseconds").replace("+00:00", "Z")


def _strata(kind: str, people: str, light: str) -> dict[str, str]:
    return {"kind": kind, "people": people, "activity": "unread" if kind == "clip" else "desk",
            "light": light, "trigger": "motion" if kind == "clip" else "quiet",
            "corrected": "false", "confirmed": "false"}


class Sample:
    """A store holding a frozen sample (as 780's `freeze` writes it), its hard
    links on disk, his labels, and rows the harness must never read."""

    def __init__(self, tmp: pathlib.Path) -> None:
        self.db = tmp / "brain.db"
        self.store = Store.open(self.db)
        self.linked = tmp / "yardstick"
        now = time.time()
        day = dt.datetime.fromtimestamp(now, dt.UTC).strftime("%Y-%m-%d")
        (self.linked / day).mkdir(parents=True)
        spec = [("clip-1", "clip", "1", "daylight", 3), ("clip-2", "clip", "2+", "lamp", 2),
                ("gist-3", "gist", "1", "daylight", 1), ("gist-4", "gist", "0", "lamp", 1)]
        clips: dict[str, Any] = {}
        for n, (cid, kind, people, light, frames) in enumerate(spec):
            files = [f"{cid}-{i:02d}.jpg" for i in range(frames)]
            for f in files:
                (self.linked / day / f).write_bytes(JPEG + f.encode())
            reading = ({"description": f"He moves {n}.", "speech_stopped": False}
                       if kind == "clip" else
                       {"count": int(people[0]), "activity": "desk", "interruptible": 0.4,
                        "text": "A man at a desk."})
            clips[cid] = {"kind": kind, "day": day, "ts": _iso(now - 3600 + n), "files": files,
                          "event_id": f"ev{n}" if kind == "clip" else None,
                          "trigger": "motion" if kind == "clip" else None,
                          "candidate": ys._candidate({"kind": kind, "reading": reading,
                                                      "names": ["Ryan"]}),
                          "strata": _strata(kind, people, light)}
        self.sample = {"version": ys.SAMPLE_VERSION, "frozen_at": _iso(now - 60),
                       "clip_ids": [s[0] for s in spec], "clips": clips}
        assert self.store.set_if("state", ys.SAMPLE_KEY, {"json": self.sample}, expect=None,
                                 writer="console")
        # rows the harness must not read
        self.store.set("state", "yardstick.decoy", {"json": {"clip_ids": ["x"]}},
                       writer="console")
        self.store.append("ledger", {"source": "perception", "json": {
            "event": ys.LABEL_EVENT, "clip": "clip-1", "people": "0"}}, writer="perception")
        self.store.append("ledger", {"source": "console", "json": {
            "event": "yardstick.other", "clip": "clip-1", "people": "0"}}, writer="console")

    def label(self, clip: str, **answers: Any) -> None:
        body = {"clip": clip, **answers}
        held = self.sample
        names = ["Ryan"]
        row = ys.validate_label(body, held, names)
        self.store.append("ledger", {"source": ys.LABEL_SOURCE, "json": row}, writer="console")

    def uri(self) -> str:
        return f"file:{self.db}?mode=ro"


@pytest.fixture
def sample(tmp_path: pathlib.Path):
    s = Sample(tmp_path)
    yield s
    s.store.close()


def _label_all(s: Sample) -> None:
    s.label("clip-1", people="0", who=[], doing="desk", interruptible="free",
            description="right")  # superseded below
    s.label("clip-1", people="1", who=["Ryan"], doing="moving", interruptible="partly",
            description="right")
    s.label("clip-2", people="2+", who=["Ryan", "someone else"], doing="talking",
            interruptible="occupied", description="wrong")
    s.label("gist-3", people="1", who=["Ryan"], doing="desk", interruptible="free")
    s.label("gist-4", skip=True)


# ---- (1) the reads are those two rows only, on a read-only store -----------


def test_the_vocabulary_and_row_names_are_the_yardsticks():
    assert bakeoff.SAMPLE_KEY == ys.SAMPLE_KEY
    assert bakeoff.LABEL_EVENT == ys.LABEL_EVENT and bakeoff.LABEL_SOURCE == ys.LABEL_SOURCE
    assert bakeoff.PEOPLE_ANSWERS == ys.PEOPLE_ANSWERS
    assert bakeoff.DOING_ANSWERS == ys.DOING_ANSWERS
    assert bakeoff.GIST_ACTIVITIES == ys.GIST_ACTIVITIES
    assert bakeoff.INTERRUPTIBLE_ANSWERS == ys.INTERRUPTIBLE_ANSWERS
    assert bakeoff.KIND_CLIP == ys.KIND_CLIP and bakeoff.KIND_GIST == ys.KIND_GIST
    assert bakeoff.YARDSTICK_DEFAULT_DIR == ys.YARDSTICK_DEFAULT_DIR
    assert bakeoff.SCENES_DEFAULT_DIR == ys.SCENES_DEFAULT_DIR
    assert bakeoff.SIDECAR == ys.SIDECAR
    assert bakeoff.STORE_URI == benchguard.DB_URI


def test_the_sample_and_labels_are_read_from_those_rows_only(sample):
    _label_all(sample)
    seen: list[str] = []
    conn = bakeoff.open_store(sample.uri())
    conn.set_trace_callback(seen.append)
    held = bakeoff.read_sample(conn)
    latest = bakeoff.read_labels(conn)
    conn.close()
    assert held == sample.sample
    assert set(latest) == {"clip-1", "clip-2", "gist-3", "gist-4"}
    assert latest["clip-1"]["people"] == "1", "a clip's label is its newest row"
    assert latest["gist-4"]["skip"] is True
    statements = {" ".join(s.split()) for s in seen}
    assert statements <= {" ".join(bakeoff.SAMPLE_SQL.split()),
                          " ".join(bakeoff.LABELS_SQL.split())}, statements


def test_the_store_is_opened_read_only(sample):
    with pytest.raises(ValueError):
        bakeoff.open_store(f"file:{sample.db}")
    conn = bakeoff.open_store(sample.uri())
    with pytest.raises(sqlite3.OperationalError):
        conn.execute("insert into state(key, ts, updated_at, writer, json) "
                     "values ('x', 'a', 'a', 'w', '{}')")
    conn.close()


def test_no_sample_frozen_refuses_a_scored_run(tmp_path):
    store = Store.open(tmp_path / "b.db")
    store.close()
    conn = bakeoff.open_store(f"file:{tmp_path / 'b.db'}?mode=ro")
    with pytest.raises(SystemExit) as e:
        bakeoff.load_items(conn, linked=tmp_path)
    assert "not frozen" in str(e.value.code)


def test_the_items_come_from_the_frozen_rows_hard_links(sample):
    conn = bakeoff.open_store(sample.uri())
    items = bakeoff.load_items(conn, linked=sample.linked)
    conn.close()
    assert [i["clip"] for i in items] == sample.sample["clip_ids"]
    assert all(i["scored"] for i in items)
    first = items[0]
    assert first["paths"] == [str(sample.linked / first["day"] / f) for f in first["files"]]
    assert bakeoff.read_frames(first)[0] == JPEG + b"clip-1-00.jpg"


# ---- one arm over every item, one line per item: ids and text only ----------


class FakeArm:
    """An arm that answers from a script; `live` False needs no guard."""

    live = False

    def __init__(self, name: str, answers: dict[str, dict[str, Any]],
                 raises: dict[str, Exception] | None = None) -> None:
        self.name = name
        self.answers = answers
        self.raises = raises or {}
        self.seen: list[tuple[str, int]] = []

    def answer(self, item, frames, guard):
        self.seen.append((item["clip"], len(frames)))
        if item["clip"] in self.raises:
            raise self.raises[item["clip"]]
        return self.answers[item["clip"]]


def _answers(**over: dict[str, Any]) -> dict[str, dict[str, Any]]:
    base = {
        "clip-1": {"people": "1", "doing": "moving", "interruptible": "partly",
                   "description": "He stands up.", "tokens": {"in": 900, "out": 40}},
        "clip-2": {"people": "1", "doing": "talking", "interruptible": "occupied",
                   "description": "Two people talk.", "tokens": {"in": 700, "out": 30}},
        "gist-3": {"people": "1", "doing": "desk", "interruptible": "partly",
                   "tokens": {"in": 500, "out": 12}},
        "gist-4": {"people": "0", "doing": "idle", "interruptible": "free",
                   "tokens": {"in": 500, "out": 12}},
    }
    base.update(over)
    return base


def _items(sample: Sample) -> list[dict[str, Any]]:
    conn = bakeoff.open_store(sample.uri())
    try:
        return bakeoff.load_items(conn, linked=sample.linked)
    finally:
        conn.close()


def _rows(path: pathlib.Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text().splitlines()]


def test_one_line_per_item_with_the_pages_answers_wall_time_and_tokens(sample, tmp_path):
    arm = FakeArm("A9", _answers())
    out = tmp_path / "raw"
    path = bakeoff.run_arm(arm, _items(sample), out)
    rows = _rows(path)
    assert path == out / "A9.jsonl"
    assert [r["clip"] for r in rows] == sample.sample["clip_ids"]
    assert [n for _, n in arm.seen] == [3, 2, 1, 1], "every frame of the item is handed over"
    for r in rows:
        assert set(r) == bakeoff.ROW_FIELDS
        assert r["arm"] == "A9" and r["scored"] is True and r["error"] is None
        assert isinstance(r["wall_s"], float) and r["wall_s"] >= 0.0
    assert rows[0]["description"] == "He stands up."
    assert rows[2]["description"] is None, "a description is asked of a scene item only"
    assert rows[0]["tokens"] == {"in": 900, "out": 40}


def test_raw_holds_no_frame_only_ids_and_text(sample, tmp_path):
    arm = FakeArm("A9", _answers(**{"clip-1": {
        "people": "1", "doing": "moving", "interruptible": "partly", "description": "x",
        "image": "data:image/jpeg;base64,/9j/", "frames": [JPEG.hex()]}}))
    path = bakeoff.run_arm(arm, _items(sample), tmp_path / "raw")
    text = path.read_text()
    assert "base64" not in text and JPEG.hex() not in text
    for r in _rows(path):
        assert set(r) == bakeoff.ROW_FIELDS
        for value in r.values():
            assert value is None or isinstance(value, str | int | float | bool | dict)


def test_an_answer_off_the_page_is_kept_as_given_and_scored_wrong(sample, tmp_path):
    arm = FakeArm("A9", _answers(**{"gist-3": {"people": 1, "doing": "typing",
                                               "interruptible": 0.4}}))
    rows = _rows(bakeoff.run_arm(arm, _items(sample), tmp_path / "raw"))
    g = rows[2]
    assert g["people"] == "1", "a bare count is put on the page's scale"
    assert g["doing"] == "typing" and g["interruptible"] == "0.4"


def test_an_arm_that_errors_on_an_item_is_a_row_not_a_crash(sample, tmp_path):
    arm = FakeArm("A9", _answers(), raises={"clip-2": RuntimeError("engine said 500")})
    rows = _rows(bakeoff.run_arm(arm, _items(sample), tmp_path / "raw"))
    assert [r["clip"] for r in rows] == sample.sample["clip_ids"]
    bad = rows[1]
    assert bad["error"] == "RuntimeError: engine said 500"
    assert bad["people"] is None and bad["doing"] is None and bad["description"] is None
    assert rows[2]["error"] is None, "the next item still ran"


def test_a_missing_frame_is_a_row_not_a_crash(sample, tmp_path):
    items = _items(sample)
    pathlib.Path(items[0]["paths"][1]).unlink()
    arm = FakeArm("A9", _answers())
    rows = _rows(bakeoff.run_arm(arm, items, tmp_path / "raw"))
    assert rows[0]["error"].startswith("FileNotFoundError")
    assert arm.seen[0][0] == "clip-2", "an item without its frames is never sent"


def test_a_rerun_resumes_after_the_items_already_written(sample, tmp_path):
    out = tmp_path / "raw"
    first = FakeArm("A9", _answers(), raises={"gist-3": KeyboardInterrupt()})
    with pytest.raises(KeyboardInterrupt):
        bakeoff.run_arm(first, _items(sample), out)
    again = FakeArm("A9", _answers())
    rows = _rows(bakeoff.run_arm(again, _items(sample), out))
    assert [c for c, _ in again.seen] == ["gist-3", "gist-4"]
    assert [r["clip"] for r in rows] == sample.sample["clip_ids"]


def test_the_recorded_arm_answers_from_the_items_own_reading(sample, tmp_path):
    rows = _rows(bakeoff.run_arm(bakeoff.ARMS["recorded"](), _items(sample), tmp_path / "raw"))
    by = {r["clip"]: r for r in rows}
    assert by["clip-1"]["description"] == "He moves 0."
    assert by["clip-1"]["people"] is None
    assert by["gist-3"]["people"] == "1" and by["gist-3"]["doing"] == "desk"
    assert by["gist-3"]["interruptible"] is None, "a 0.4 is not one of the page's three"


# ---- before the freeze: 781's kept items, marked unscored -------------------


def test_before_the_freeze_781s_items_run_marked_unscored(tmp_path):
    root = tmp_path / "scenes"
    day = root / dt.datetime.fromtimestamp(time.time(), dt.UTC).strftime("%Y-%m-%d")
    day.mkdir(parents=True)
    lines = []
    for n, kind in enumerate(("clip", "gist")):
        files = [f"{kind}-{n}-{i:02d}.jpg" for i in range(2 if kind == "clip" else 1)]
        for f in files:
            (day / f).write_bytes(JPEG)
        lines.append(json.dumps({"id": f"{kind}-{n}", "kind": kind, "ts": _iso(time.time()),
                                 "files": files, "reading": {"description": "d"}}))
    lines.append(json.dumps({"id": "clip-x", "kind": "clip", "ts": _iso(time.time()),
                             "files": ["gone.jpg"], "reading": {}}))
    (day / bakeoff.SIDECAR).write_text("\n".join(lines) + "\n")
    items = bakeoff.load_unscored(root)
    assert [i["clip"] for i in items] == ["clip-0", "gist-1"]
    assert not any(i["scored"] for i in items)
    arm = FakeArm("A9", {"clip-0": {"people": "1", "description": "d"},
                         "gist-1": {"people": "0"}})
    path = bakeoff.run_arm(arm, items, tmp_path / "raw")
    assert path.name == "A9.unscored.jsonl"
    assert all(r["scored"] is False for r in _rows(path))


# ---- the bench guard: an arm stops at his onset and resumes -----------------


class ScriptedSource:
    def __init__(self, first: dict):
        self.q: queue.Queue = queue.Queue()
        self.q.put(first)

    def push(self, snap: dict) -> None:
        self.q.put(snap)

    def __iter__(self):
        while True:
            item = self.q.get()
            if item is None:
                return
            yield item

    def close(self) -> None:
        self.q.put(None)


def _quiet(now: float, age_s: float) -> dict:
    return {"now": now, "last_turn": _iso(now - age_s), "onset_wall": now - age_s - 5,
            "onset_session": "reachy"}


class LiveArm(FakeArm):
    """A live arm: on its first try at `clip-2` his onset arrives mid-request."""

    live = True

    def __init__(self, sources: list[ScriptedSource]) -> None:
        super().__init__("A9", _answers())
        self.sources = sources
        self.guards: list[Any] = []
        self.fired = False

    def answer(self, item, frames, guard):
        assert guard is not None
        self.guards.append(guard)
        if item["clip"] == "clip-2" and not self.fired:
            self.fired = True
            now = time.time()
            self.sources[0].push({"now": now, "last_turn": _iso(now - 900),
                                  "onset_wall": now, "onset_session": "reachy"})
            assert guard.wait_stopped(5)
            guard.check()  # raises Stopped, as a guarded request would
        return super().answer(item, frames, guard)


def test_an_arm_stops_at_his_onset_and_resumes(sample, tmp_path):
    now = time.time()
    first = ScriptedSource(_quiet(now, 900))
    young = ScriptedSource(_quiet(now, 30))
    second = ScriptedSource(_quiet(now, 700))
    order = [first, young, second]
    starts: list[Any] = []

    def guard_start():
        src = order[len(starts)]
        starts.append(src)
        return benchguard.start(source=src)

    slept: list[float] = []
    arm = LiveArm(order)
    rows = _rows(bakeoff.run_arm(arm, _items(sample), tmp_path / "raw",
                                 guard_start=guard_start, sleep=slept.append))
    assert [r["clip"] for r in rows] == sample.sample["clip_ids"]
    assert all(r["error"] is None for r in rows), "a stop is not an item's error"
    assert [c for c, _ in arm.seen] == ["clip-1", "clip-2", "gist-3", "gist-4"]
    assert len(starts) == 3, "after the stop the start check ran until he was quiet again"
    assert slept and all(s == bakeoff.RESUME_POLL_S for s in slept)
    assert arm.guards[0] is not arm.guards[-1], "the resumed arm runs under a fresh guard"


def test_a_live_arm_never_runs_without_the_guard(sample, tmp_path):
    def refuse():
        raise SystemExit("REFUSED: his last voice turn is 30 s old (< 600 s); nothing was sent")

    arm = LiveArm([ScriptedSource(_quiet(time.time(), 900))])
    with pytest.raises(SystemExit) as e:
        bakeoff.run_arm(arm, _items(sample), tmp_path / "raw", guard_start=refuse,
                        sleep=lambda s: None, resume_max_s=0)
    assert "REFUSED" in str(e.value.code)
    assert arm.seen == [] and not (tmp_path / "raw" / "A9.jsonl").exists()


def test_the_harness_runs_under_the_one_guard():
    src = (REPO / "tools/bakeoff.py").read_text()
    assert "benchguard.start(" in src
    assert "from turns" not in src and "?mode=ro" not in src


# ---- the scoring table from seeded labels -----------------------------------


def _scored(sample: Sample, tmp_path: pathlib.Path) -> tuple[dict, str]:
    _label_all(sample)
    arm = FakeArm("A9", _answers(), raises={"gist-3": RuntimeError("boom")})
    rows = _rows(bakeoff.run_arm(arm, _items(sample), tmp_path / "raw"))
    conn = bakeoff.open_store(sample.uri())
    held, latest = bakeoff.read_sample(conn), bakeoff.read_labels(conn)
    conn.close()
    table = bakeoff.score(rows, held, latest)
    return table, bakeoff.render(table)


def test_a_scoring_table_from_seeded_labels(sample, tmp_path):
    table, _ = _scored(sample, tmp_path)
    # labelled and not skipped: clip-1, clip-2, gist-3 (an error); gist-4 is a skip
    assert table["labelled"] == 3 and table["skipped"] == 1 and table["errors"] == 1
    q = table["questions"]
    assert q["people"]["all"] == {"right": 1, "n": 3}
    assert q["doing"]["all"] == {"right": 2, "n": 3}
    assert q["interruptible"]["all"] == {"right": 2, "n": 3}
    assert q["people"]["strata"]["kind"]["clip"] == {"right": 1, "n": 2}
    assert q["people"]["strata"]["kind"]["gist"] == {"right": 0, "n": 1}
    assert q["people"]["strata"]["people"]["2+"] == {"right": 0, "n": 1}
    assert q["doing"]["strata"]["light"]["lamp"] == {"right": 1, "n": 1}
    assert table["closed"] == {"right": 5, "n": 9}
    assert "description" not in q, "descriptions are not auto-scored"


def test_no_percentage_without_its_n(sample, tmp_path):
    _, text = _scored(sample, tmp_path)
    assert "1/3" in text and "2/3" in text
    for pct in re.finditer(r"\d+%", text):
        before = text[max(0, pct.start() - 14):pct.start()]
        assert re.search(r"\d+/\d+ \($", before), f"a percentage without its n: {before!r}"


def test_unscored_rows_never_enter_a_score(sample):
    _label_all(sample)
    rows = [{**bakeoff.empty_row("A9", {"clip": "clip-1", "kind": "clip", "scored": False}),
             "people": "1", "doing": "moving", "interruptible": "partly"}]
    conn = bakeoff.open_store(sample.uri())
    table = bakeoff.score(rows, bakeoff.read_sample(conn), bakeoff.read_labels(conn))
    conn.close()
    assert table["closed"] == {"right": 0, "n": 0}


# ---- the blind pair list ----------------------------------------------------


def _arm_rows(name: str, right: int, sample: Sample) -> list[dict[str, Any]]:
    """Rows answering the first `right` labelled items right, the rest wrong."""
    truth = {"clip-1": ("1", "moving", "partly"), "clip-2": ("2+", "talking", "occupied"),
             "gist-3": ("1", "desk", "free")}
    out = []
    for n, (clip, (p, d, i)) in enumerate(truth.items()):
        item = {"clip": clip, "kind": sample.sample["clips"][clip]["kind"], "scored": True}
        good = n < right
        row = {**bakeoff.empty_row(name, item), "people": p if good else "0",
               "doing": d if good else "idle", "interruptible": i if good else "free"}
        if item["kind"] == "clip":
            row["description"] = f"{name} says {clip}"
        out.append(row)
    return out


def test_the_blind_pairs_are_the_best_two_arms_against_the_current_path(sample):
    _label_all(sample)
    conn = bakeoff.open_store(sample.uri())
    held, latest = bakeoff.read_sample(conn), bakeoff.read_labels(conn)
    conn.close()
    by_arm = {"A0": _arm_rows("A0", 0, sample), "A1": _arm_rows("A1", 3, sample),
              "A2": _arm_rows("A2", 1, sample), "A3": _arm_rows("A3", 2, sample)}
    pairs, key = bakeoff.blind_pairs(by_arm, held, latest, current="A0",
                                     rng=random.Random(7))
    assert key["current"] == "A0" and key["arms"] == ["A1", "A3"]
    assert len(pairs) == 4, "two scene items for each of the best two arms"
    text = json.dumps(pairs)
    for name in by_arm:
        assert name not in text.replace(f"{name} says", ""), "an arm's name is in the pair list"
    for p in pairs:
        assert set(p) == {"pair", "clip", "a", "b"}
        sides = key["pairs"][p["pair"]]
        assert "A0" in sides.values() and set(sides.values()) & {"A1", "A3"}
        assert p["a"] == f"{sides['a']} says {p['clip']}"
        assert p["b"] == f"{sides['b']} says {p['clip']}"
    firsts = [key["pairs"][p["pair"]]["a"] for p in pairs]
    assert "A0" in firsts and set(firsts) - {"A0"}, "the order within a pair is shuffled"


def test_the_pair_files_are_written_apart(sample, tmp_path):
    _label_all(sample)
    raw = tmp_path / "raw"
    raw.mkdir()
    for name, right in (("A0", 0), ("A1", 3), ("A2", 2)):
        with open(raw / f"{name}.jsonl", "w") as fh:
            for row in _arm_rows(name, right, sample):
                fh.write(json.dumps(row) + "\n")
    rc = bakeoff.main(["pairs", "--raw", str(raw), "--store", sample.uri(),
                       "--current", "A0"])
    assert rc == 0
    pairs = (raw / bakeoff.PAIRS_FILE).read_text()
    key = json.loads((raw / bakeoff.PAIRS_KEY_FILE).read_text())
    assert key["arms"] == ["A1", "A2"]
    assert "A1" not in pairs.replace("A1 says", "") and "A2" not in pairs.replace("A2 says", "")
