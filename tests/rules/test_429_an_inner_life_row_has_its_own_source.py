"""BRIEF 429: an inner-life row has its own source.

THE DEFECT. The inner life's pass writes a `role='user'` row on `reachy-iv`
with a NULL `source` (the fifth internal path), so the history renderer --
total over `ROBOT_ROW_MARKERS` -- fell through and rendered the robot's own
directive as a `user:` line. 398 kept it from being SPOKEN, not from being
READ. Driven here through the production builder (`InnerLife.turn`) and the
real `RunEngine`, never a hand-typed row.

THE MIGRATION is tested on a fixture store built in `tmp_path` with the
PRE-MIGRATION `turns` (0021's seven-value CHECK), seeded with gapped ids and
FTS-indexed text, then brought forward by the production migrator.
"""

from __future__ import annotations

import pathlib
import sqlite3
from typing import Any

import pytest
from brain.context import history as history_mod
from brain.gateway import TextDelta
from brain.mind_loop import deliver as deliver_mod
from brain.mind_loop import inner_life as il
from brain.mind_loop.loop import MindConfig, MindLoop
from brain.store import Store
from brain.turn import RunEngine, states

from brain import row_keys as bk

_async = pytest.mark.asyncio

REPO = pathlib.Path(__file__).resolve().parents[2]
MIGRATIONS = REPO / "brain" / "src" / "brain" / "store" / "migrations"
MIGRATION_0021 = MIGRATIONS / "0021_turns_source_internal_paths.sql"
IV_SESSION = deliver_mod.PROPOSER_SESSION
NOW = 1_800_000_000.0
THOUGHT = "THOUGHT: the room feels settled."
MARKER = "[thought to itself]"


class _Sink:
    def __init__(self) -> None:
        self.frames: list[dict[str, Any]] = []

    def __call__(self, session_id: str, frame: dict) -> None:
        self.frames.append({"session_id": session_id, **dict(frame)})


class _Gateway:
    def __init__(self, text: str) -> None:
        self.text = text

    def stream_turn(self, request):
        return self._run()

    async def _run(self):
        yield TextDelta(text=self.text)

    async def aclose(self) -> None:
        pass


@pytest.fixture()
def store(tmp_path):
    return Store.open(tmp_path / "hexapod.db")


def _engine(store) -> RunEngine:
    return RunEngine(store=store, gateway=_Gateway(THOUGHT), broadcast=_Sink(),
                     merge_window_s=0.0)


def _pass_turn(store):
    """The inner life's pass turn, built by the production builder."""
    loop = MindLoop(store=store, gateway=None, engine=None,
                    config=MindConfig(enabled=True, inner_life=True),
                    clock=lambda: NOW)
    return il.InnerLife(loop).turn(
        il.Trigger(il.TRIGGER_ENDED, "the conversation just ended; think about it",
                   "think about it"))


async def _drive_pass(store, engine) -> str:
    turn = _pass_turn(store)
    assert turn.session_id == IV_SESSION and turn.trigger == il.SOURCE
    run_id, _admission = await engine.submit(turn)
    await engine.settle()
    return run_id


def _user_rows(store, session_id: str = IV_SESSION) -> list[dict]:
    return [r for r in store.query("turns", where={"session_id": session_id}, order="id")
            if r["role"] == "user"]


# ======================================================= (2) the row's source


@_async
async def test_A_PASSES_ROW_CARRIES_SOURCE_INNER_LIFE(store):
    """RED on the pre-429 tree: `inner_life` was absent from
    `ROBOT_TURN_SOURCES`, so `_turn_source` fell through `via` (None) to NULL."""
    await _drive_pass(store, _engine(store))
    rows = _user_rows(store)
    assert len(rows) == 1, rows
    assert rows[0]["source"] == "inner_life", rows[0]
    assert states.ROBOT_TURN_SOURCES[states.INNER_LIFE_TRIGGER] == "inner_life"
    assert states.INNER_LIFE_TRIGGER == il.SOURCE


# ===================================================== (3) the rendered history


@_async
async def test_THE_REACHY_IV_HISTORY_SHOWS_THE_MARKER_NEVER_USER(store):
    """RED on the pre-429 tree: the pass's row rendered as `user: <directive>`,
    the robot's own instruction under the person's label."""
    turn = _pass_turn(store)
    await _drive_pass(store, _engine(store))
    region = history_mod.SessionHistory(IV_SESSION, block=1568)
    history_mod.HistorySource(store).refresh(region)
    text = region.lines_text()
    assert MARKER in text, text
    assert f"{history_mod.USER_LABEL}:" not in text, text
    assert turn.text not in text, "the directive itself was rendered"
    assert history_mod.ROBOT_ROW_MARKERS["inner_life"] == MARKER


# ========================================= (5) /health.mind.inner_life.rows_sourced


@_async
async def test_HEALTH_COUNTS_ROWS_SOURCED_SINCE_BOOT_and_the_key_is_declared(store):
    """RED on the pre-429 tree: no such key, no declaration."""
    engine = _engine(store)
    mind = MindLoop(store=store, gateway=None, engine=engine,
                    config=MindConfig(enabled=True, inner_life=True),
                    clock=lambda: NOW)
    assert mind.health()["inner_life"]["rows_sourced"] == 0
    await _drive_pass(store, engine)
    await _drive_pass(store, engine)
    block = mind.health()["inner_life"]
    assert block["rows_sourced"] == 2, block
    assert set(bk.HEALTH_MIND_INNER_LIFE_ADDS) == {"rows_sourced", "spoke_instead"}
    assert set(bk.HEALTH_MIND_INNER_LIFE_ADDS) <= set(block)
    #: The top-level equality still holds with the nested key in.
    assert bk.HEALTH_MIND in bk.HEALTH_WRITES
    assert "rows_sourced" not in bk.HEALTH_WRITES


# ===================================================== (1)(4) the migration


def _pre_429_store(path: pathlib.Path) -> None:
    """A store whose `turns` is the PRE-MIGRATION table: the production
    migrator (through `Store.open`, which loads `vec0`) to the newest version,
    then `turns` rebuilt with 0021's SQL (the seven-value CHECK) and the 0023
    record removed, so the next `migrate` is what the live store sees at boot."""
    Store.open(path).close()
    conn = sqlite3.connect(path)
    conn.executescript(MIGRATION_0021.read_text("utf-8"))
    conn.execute("DELETE FROM schema_migrations WHERE version > 22")
    conn.commit()
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute("INSERT INTO turns (ts, writer, session_id, role, source) "
                     "VALUES ('t', 'w', 's', 'user', 'inner_life')")
    conn.rollback()
    conn.close()


def _seed(path: pathlib.Path, n: int = 600) -> None:
    conn = sqlite3.connect(path)
    sources = [None, "voice", "web", "overheard", "social", "presence",
               "iv_proposal", "iv_proposal_deliver"]
    for i in range(n):
        conn.execute(
            "INSERT INTO turns (id, ts, writer, session_id, turn_seq, role, text, "
            "source, speech_outcome, spoken_ms, chunks, source_proposal_run) "
            "VALUES (?, ?, 'brain.turn', ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (3 * i + 7, f"2026-11-10T00:{i // 60 % 60:02d}:{i % 60:02d}Z",
             IV_SESSION if i % 3 == 0 else "reachy", i,
             "user" if i % 2 == 0 else "assistant",
             f"row {i} kettle{i % 5}", sources[i % len(sources)],
             "spoken" if i % 2 else None, i if i % 2 else None,
             2 if i % 2 else None, f"r{i}" if i % 7 == 0 else None))
    conn.commit()
    conn.close()


def _snapshot(path: pathlib.Path) -> dict[str, Any]:
    conn = sqlite3.connect(path)
    try:
        return {
            "rows": conn.execute("SELECT * FROM turns ORDER BY id").fetchall(),
            "fts": conn.execute("SELECT rowid FROM turns_fts WHERE turns_fts MATCH "
                                "'kettle3' ORDER BY rowid").fetchall(),
            "objects": conn.execute(
                "SELECT type, name FROM sqlite_master WHERE tbl_name IN ('turns', "
                "'turns_fts') AND type IN ('index', 'trigger') ORDER BY name").fetchall(),
            "version": conn.execute(
                "SELECT MAX(version) FROM schema_migrations").fetchone()[0],
        }
    finally:
        conn.close()


def test_THE_MIGRATION_KEEPS_EVERY_ROW_AND_ID_AND_FTS_and_admits_inner_life(tmp_path):
    """RED on the pre-429 tree: no migration widens the CHECK, so the insert
    of an `inner_life` row after the migrator ran is an IntegrityError."""
    path = tmp_path / "hexapod.db"
    _pre_429_store(path)
    _seed(path)
    before = _snapshot(path)
    assert before["version"] == 22
    assert len(before["rows"]) == 600 and before["fts"]

    #: The brain-boot path: `Store.open` runs the migrator.
    Store.open(path).close()

    after = _snapshot(path)
    assert after["version"] >= 23  # 496: 0024 follows it
    assert len(after["rows"]) == len(before["rows"])
    assert [r[0] for r in after["rows"]] == [r[0] for r in before["rows"]]
    #: BRIEF 687: 0029 appends `superseded_by`, NULL on every row it copies;
    #: the fifteen columns before it are unchanged.
    assert [r[:15] for r in after["rows"]] == before["rows"], "a column's value changed"
    assert {r[15] for r in after["rows"]} == {None}
    assert after["fts"] == before["fts"]
    #: BRIEF 797: 0030 adds `turns_session_id`; nothing of before's is lost.
    assert [o for o in after["objects"] if o != ("index", "turns_session_id")] == \
        before["objects"], "an index or trigger was lost"
    assert {name for kind, name in after["objects"] if kind == "index"} >= {
        "turns_session_seq", "turns_run", "turns_ts", "turns_speech", "turns_proposal"}

    #: (4) THE OLD NULLs ARE NOT RELABELLED: a guess is not a label.
    conn = sqlite3.connect(path)
    nulls = conn.execute("SELECT COUNT(*) FROM turns WHERE source IS NULL").fetchone()[0]
    assert nulls == sum(1 for r in before["rows"] if r[9] is None) > 0
    assert conn.execute("SELECT COUNT(*) FROM turns WHERE source = 'inner_life'"
                        ).fetchone()[0] == 0

    #: The new value is admitted, the FTS triggers still sync, and an undeclared
    #: value is still refused.
    conn.execute("INSERT INTO turns (ts, writer, session_id, role, text, source) "
                 "VALUES ('t', 'w', ?, 'user', 'zebracrossing', 'inner_life')",
                 (IV_SESSION,))
    new_id = conn.execute("SELECT MAX(id) FROM turns").fetchone()[0]
    assert new_id > max(r[0] for r in before["rows"])
    assert conn.execute("SELECT rowid FROM turns_fts WHERE turns_fts MATCH "
                        "'zebracrossing'").fetchall() == [(new_id,)]
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute("INSERT INTO turns (ts, writer, session_id, role, source) "
                     "VALUES ('t', 'w', 's', 'user', 'proposer')")
    conn.close()
