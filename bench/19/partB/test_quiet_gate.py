#!/usr/bin/env python3
"""bench/19/partB/test_quiet_gate.py -- task 36 Part E's check, and its boundary.

Run it on its own, never through `make test`; it lives beside the instrument it
tests and `bench/` is outside `testpaths`:

    uv run pytest bench/19/partB/test_quiet_gate.py -v

WHAT IS BEING CHECKED. `speak_trace.py` marks a run contaminated when a turn it
did not itself start was live inside the run's window. Two kinds of input:

  1. THE LABELLED FIXTURE. The nine `remote-idle` runs of 2026-09-13, numbered
     7-15, under `runs/remote-idle/`. Results 33 A.3.6 excluded run 8 by hand
     -- a live `reachy` turn arrived seventeen seconds into it -- and kept the
     other eight. The rule has to reproduce exactly that, from the store,
     read-only, with no hand in it. If the store is not on this box the fixture
     tests skip; the synthetic ones do not need it.

  2. THE BOUNDARY, synthetically, in a throwaway SQLite file with the real
     `runs` schema. A turn entirely before the window, entirely after,
     straddling the start, straddling the end, entirely inside, and -- the case
     the hand query in results 33 A.3.6 could not see -- spanning the whole
     window with no row inside it at all. That last one is the reason the rule
     is an interval intersection and not `ts BETWEEN started_ts AND
     finished_ts`, and `test_the_old_row_containment_rule_is_blind_to_it`
     shows the old rule failing on it.

SEEN TO FAIL. Every assertion here was run once against input that must fail
it, and the failures are recorded in the task 36 results beside the passes
(CLAUDE.md: a check is not trusted until it has been seen to fail).
"""

from __future__ import annotations

import json
import pathlib
import sqlite3
import subprocess
import sys

import pytest

HERE = pathlib.Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from speak_trace import (  # noqa: E402
    CONTAMINATED_FLAG,
    CONTAMINATION_KEY,
    contamination,
    iso,
    judge_record,
    live_turns,
    parse_ts,
    quiet_at_start,
)

#: The real store, read-only. The fixture tests need it; nothing writes to it.
STORE = pathlib.Path("~/.local/share/hexapod/hexapod.db").expanduser()
RUNS = HERE / "runs" / "remote-idle"
#: Results 33 A.3.6: nine runs, run 8 contaminated, the rest clean.
CLEAN_RUNS = (7, 9, 10, 11, 12, 13, 14, 15)
CONTAMINATED_RUN = 8
#: The turn Ryan's words became, from the store:
#: `select run_id, ts, session_id, state from runs where ts between
#:  '2026-09-13T21:40:07.990Z' and '2026-09-13T21:40:29.753Z'`
#:  -> three rows, one run_id.
RYANS_TURN = "r4e0bc08f7c53"

#: The synthetic window every boundary case is judged against.
SINCE = 1_000_000_000.0
UNTIL = SINCE + 100.0


# ------------------------------------------------------------ a throwaway store

SCHEMA = """
CREATE TABLE runs (
    id                 INTEGER PRIMARY KEY,
    ts                 TEXT NOT NULL,
    writer             TEXT NOT NULL,
    run_id             TEXT NOT NULL,
    session_id         TEXT NOT NULL,
    state              TEXT NOT NULL CHECK (state IN (
                           'PENDING', 'STREAMING', 'FINAL', 'SILENT', 'ABORTED', 'ERROR')),
    admission_priority INTEGER,
    gate               TEXT,
    ttft_ms            INTEGER,
    total_ms           INTEGER,
    prompt_tokens      INTEGER,
    cached_tokens      INTEGER,
    completion_tokens  INTEGER,
    error              TEXT
);
"""


def make_store(tmp_path: pathlib.Path, turns) -> pathlib.Path:
    """`turns` is `(run_id, session, [(state, epoch), ...])`, terminal last.

    `total_ms` is filled from the first and last row the way the brain fills it
    (checked against the real store: the two agree to within -18..+31 ms over
    all 2499 turns that carry both).
    """
    path = tmp_path / "store.db"
    conn = sqlite3.connect(path)
    conn.executescript(SCHEMA)
    for run_id, session, rows in turns:
        first = rows[0][1]
        for state, at in rows:
            total = None
            if state in ("FINAL", "ABORTED", "ERROR", "SILENT"):
                total = int(round((at - first) * 1000.0))
            conn.execute(
                "insert into runs (ts, writer, run_id, session_id, state, total_ms) "
                "values (?,?,?,?,?,?)",
                (iso(at), "brain.turn", run_id, session, state, total),
            )
    conn.commit()
    conn.close()
    return path


def judge(store: pathlib.Path, *, since=SINCE, until=UNTIL, now=None, **kwargs) -> dict:
    return contamination(store, since=since, until=until, now=now or UNTIL, **kwargs)


def one_turn(rows, run_id="rOTHER", session="reachy"):
    return [(run_id, session, rows)]


# ------------------------------------------------------------ the boundary cases

BOUNDARY = [
    # name, the turn's rows (state, epoch), contaminated?
    (
        "entirely before the window",
        [("PENDING", SINCE - 100), ("STREAMING", SINCE - 99), ("FINAL", SINCE - 1)],
        False,
    ),
    (
        "entirely after the window",
        [("PENDING", UNTIL + 1), ("STREAMING", UNTIL + 2), ("FINAL", UNTIL + 50)],
        False,
    ),
    (
        "straddling the start",
        [("PENDING", SINCE - 10), ("STREAMING", SINCE - 9), ("FINAL", SINCE + 10)],
        True,
    ),
    (
        "straddling the end",
        [("PENDING", UNTIL - 10), ("STREAMING", UNTIL - 9), ("FINAL", UNTIL + 10)],
        True,
    ),
    (
        "entirely inside",
        [("PENDING", SINCE + 10), ("STREAMING", SINCE + 11), ("FINAL", SINCE + 20)],
        True,
    ),
    (
        "spanning the whole window, no row inside it",
        [("PENDING", SINCE - 60), ("STREAMING", SINCE - 59), ("FINAL", UNTIL + 60)],
        True,
    ),
    (
        "ending exactly on the run's first instant",
        [("PENDING", SINCE - 10), ("STREAMING", SINCE - 9), ("FINAL", SINCE)],
        True,
    ),
    (
        "admitted exactly on the run's last instant",
        [("PENDING", UNTIL), ("STREAMING", UNTIL + 1), ("FINAL", UNTIL + 9)],
        True,
    ),
]


@pytest.mark.parametrize("name,rows,want", BOUNDARY, ids=[b[0] for b in BOUNDARY])
def test_the_boundary_of_the_window(tmp_path, name, rows, want):
    """The four corners the brief names, plus the two the hand query missed."""
    store = make_store(tmp_path, one_turn(rows))
    block = judge(store)
    assert block[CONTAMINATED_FLAG] is want, f"{name}: {block['why']}"
    assert (block["n_turns"] == 1) is want
    if want:
        assert block["turns"][0]["rows"] == 3, "three rows are one turn, not three"


def test_a_turn_is_one_run_id_not_three_rows(tmp_path):
    """Run 8's contamination is three rows and ONE turn. The count that goes in
    a results table is the turn count; the row count is evidence beside it."""
    store = make_store(
        tmp_path,
        one_turn([("PENDING", SINCE + 5), ("STREAMING", SINCE + 6), ("FINAL", SINCE + 9)]),
    )
    block = judge(store)
    assert block["n_turns"] == 1
    assert block["n_rows"] == 3
    assert block["turns"][0]["states"] == ["PENDING", "STREAMING", "FINAL"]


def test_the_old_row_containment_rule_is_blind_to_a_spanning_turn(tmp_path):
    """The rule that was replaced, run against the case that replaced it.

    `SELECT COUNT(*) FROM runs WHERE ts BETWEEN started_ts AND finished_ts` --
    results 33 A.3.6's hand query -- returns 0 for a turn admitted before the
    run and finished after it, and the interval rule returns contaminated. That
    difference is the whole of this change.
    """
    rows = [("PENDING", SINCE - 60), ("STREAMING", SINCE - 59), ("FINAL", UNTIL + 60)]
    store = make_store(tmp_path, one_turn(rows))
    conn = sqlite3.connect(f"file:{store}?mode=ro", uri=True)
    try:
        rows_in_window = conn.execute(
            "select count(*) from runs where ts between ? and ? and session_id = 'reachy'",
            (iso(SINCE), iso(UNTIL)),
        ).fetchone()[0]
    finally:
        conn.close()
    assert rows_in_window == 0, "the old rule sees nothing"
    assert judge(store)[CONTAMINATED_FLAG] is True, "the new rule sees the turn"


def test_a_turn_with_no_terminal_row_runs_to_now(tmp_path):
    """A turn still decoding has no end yet, so it runs to the moment of the
    read. Admitted before the window, no terminal: contaminated."""
    store = make_store(
        tmp_path, one_turn([("PENDING", SINCE - 30), ("STREAMING", SINCE - 29)])
    )
    block = judge(store, now=UNTIL + 5)
    assert block[CONTAMINATED_FLAG] is True
    assert block["turns"][0]["still_open"] is True


def test_the_lookback_bounds_how_far_back_an_open_turn_is_looked_for(tmp_path):
    """The one stated limit. A turn admitted longer ago than `--contamination-
    lookback` and never terminated is not found. It is bounded deliberately:
    900 s is above the longest turn this store has ever held (753.6 s)."""
    store = make_store(
        tmp_path, one_turn([("PENDING", SINCE - 5000), ("STREAMING", SINCE - 4999)])
    )
    assert judge(store, lookback_s=900.0, now=UNTIL)[CONTAMINATED_FLAG] is False
    assert judge(store, lookback_s=6000.0, now=UNTIL)[CONTAMINATED_FLAG] is True


def test_a_finished_turn_is_found_with_no_lookback_at_all(tmp_path):
    """Why the lookback is not load-bearing for the common case: a turn that
    has finished and overlaps the window has its terminal row at `ts >= since`
    by construction, so it is in range even at lookback 0."""
    store = make_store(
        tmp_path, one_turn([("PENDING", SINCE - 300), ("STREAMING", SINCE - 299),
                            ("FINAL", SINCE + 1)])
    )
    assert judge(store, lookback_s=0.0)[CONTAMINATED_FLAG] is True


# ------------------------------------------------------------- whose turns count


def test_the_drivers_own_session_is_excused(tmp_path):
    """`bench19-speak` has written turn rows before (101 of them, 2026-09-11/12),
    so the exemption is named rather than assumed."""
    rows = [("PENDING", SINCE + 5), ("STREAMING", SINCE + 6), ("FINAL", SINCE + 9)]
    store = make_store(tmp_path, one_turn(rows, session="bench19-speak"))
    assert judge(store)[CONTAMINATED_FLAG] is True, "not excused unless named"
    assert judge(store, ours_sessions={"bench19-speak"})[CONTAMINATED_FLAG] is False


def test_the_busy_probe_is_the_effect_in_a_busy_cell_and_contamination_in_an_idle_one(tmp_path):
    """`--busy` starts a `busy-probe` turn on purpose: in a `-busy` cell it is
    the effect under study. In an `-idle` cell nothing excuses it and a stray
    probe turn IS contamination."""
    rows = [("PENDING", SINCE + 5), ("STREAMING", SINCE + 6), ("FINAL", SINCE + 40)]
    store = make_store(tmp_path, one_turn(rows, run_id="rBUSY", session="busy-probe"))
    assert judge(store)[CONTAMINATED_FLAG] is True, "the idle cell"
    assert judge(store, ours_sessions={"busy-probe"})[CONTAMINATED_FLAG] is False
    assert judge(store, ours_run_ids={"rBUSY"})[CONTAMINATED_FLAG] is False


def test_a_second_reachy_turn_inside_a_run_borne_trace_is_still_contamination(tmp_path):
    """`--via run` traces a turn on `reachy`; that turn is excused by its
    `run_id`, never by its session, so Ryan speaking during it is still caught."""
    store = make_store(
        tmp_path,
        [
            ("rMINE", "reachy", [("PENDING", SINCE + 1), ("FINAL", SINCE + 30)]),
            ("rRYAN", "reachy", [("PENDING", SINCE + 40), ("FINAL", SINCE + 50)]),
        ],
    )
    block = judge(store, ours_run_ids={"rMINE"})
    assert block[CONTAMINATED_FLAG] is True
    assert [t["run_id"] for t in block["turns"]] == ["rRYAN"]


def test_any_session_counts_not_a_whitelist_of_reachy(tmp_path):
    """Tier A and the TTS are shared by every turn whatever session it is on."""
    rows = [("PENDING", SINCE + 5), ("STREAMING", SINCE + 6), ("FINAL", SINCE + 9)]
    store = make_store(tmp_path, one_turn(rows, session="some-future-harness"))
    assert judge(store)[CONTAMINATED_FLAG] is True


# ------------------------------------------------------------------- the gate


def test_the_start_gate_asks_the_same_question_at_one_instant(tmp_path):
    store = make_store(
        tmp_path, one_turn([("PENDING", SINCE - 5), ("FINAL", SINCE + 5)])
    )
    assert quiet_at_start(store, SINCE)[CONTAMINATED_FLAG] is True
    assert quiet_at_start(store, SINCE + 100)[CONTAMINATED_FLAG] is False
    assert quiet_at_start(store, SINCE)["judged"] == "at start"


def test_a_store_that_will_not_read_is_not_judged_clean(tmp_path):
    """A check that could not do its work says so; it never reports a clean
    zero (CLAUDE.md, after task 35's replays passed over an empty list)."""
    empty = tmp_path / "no-runs-table.db"
    sqlite3.connect(empty).close()
    block = judge(empty)
    assert block[CONTAMINATED_FLAG] is None
    assert "NOT JUDGED" in block["why"]
    assert "no such table" in block["error"]


def test_every_block_carries_its_query(tmp_path):
    store = make_store(tmp_path, one_turn([("PENDING", SINCE + 1), ("FINAL", SINCE + 2)]))
    block = judge(store)
    assert "select run_id, session_id, state, ts, total_ms from runs" in block["query"]
    assert iso(UNTIL) in block["query"]
    assert block["judged_ts"]


# --------------------------------------------------- the nine-run labelled fixture

needs_store = pytest.mark.skipif(
    not STORE.is_file() or not RUNS.is_dir(),
    reason=f"needs {STORE} and {RUNS} on this box",
)


def load_run(n: int) -> dict:
    return json.loads((RUNS / str(n) / "run.json").read_text(encoding="utf-8"))


@needs_store
@pytest.mark.parametrize("n", (CONTAMINATED_RUN, *CLEAN_RUNS))
def test_the_nine_runs_of_2026_09_13(n):
    """Run 8 contaminated, runs 7 and 9-15 clean -- the hand exclusion in
    results 33 A.3.6, reproduced by rule from the store."""
    record = load_run(n)
    block = judge_record(record, STORE, lookback_s=900.0, judged="backfill")
    want = n == CONTAMINATED_RUN
    assert block[CONTAMINATED_FLAG] is want, f"run {n}: {block['why']}"


@needs_store
def test_run_8_names_the_turn_that_contaminated_it():
    """Not just 'contaminated': which turn, on which session, for how long."""
    block = judge_record(load_run(8), STORE, lookback_s=900.0, judged="backfill")
    assert block["n_turns"] == 1
    assert block["n_rows"] == 3, "three rows, one turn"
    turn = block["turns"][0]
    assert turn["run_id"] == RYANS_TURN
    assert turn["session_id"] == "reachy"
    assert turn["states"] == ["PENDING", "STREAMING", "FINAL"]
    assert 1.0 < turn["overlap_s"] < 1.3, turn["overlap_s"]
    assert block["judged"] == "backfill"


@needs_store
def test_the_nine_runs_windows_are_what_results_33_says_they_are():
    """The fixture is only a fixture if its labels are checked.

    Results 33 A.3.6 heads the series "2026-09-13 21:39:41.655Z to
    21:44:07.396Z". The start is run 7's `started_ts` to the millisecond. The
    end is NOT a run boundary: the last run, 15, finishes at 21:44:05.940Z,
    1.456 s earlier, so the results file's closing timestamp is the harness's
    own finish and not the last measurement's. Asserted here as the runs
    actually have it, with the discrepancy named rather than rounded away --
    this assertion failed on its first run, which is how the discrepancy was
    found.
    """
    first = load_run(7)["window"]["since"]
    last = load_run(15)["window"]["until"]
    assert first.startswith("2026-09-13T21:39:41")
    assert load_run(7)["started_ts"] == "2026-09-13T21:39:41.655Z"
    assert last == "2026-09-13T21:44:05.940Z"
    for n in (CONTAMINATED_RUN, *CLEAN_RUNS):
        record = load_run(n)
        assert parse_ts(record["window"]["until"]) > parse_ts(record["window"]["since"])


@needs_store
def test_the_driver_wrote_no_turn_rows_of_its_own_in_the_nine_windows():
    """Why the eight are clean is not 'the query found nothing to look at': the
    `--via tts` path writes no `runs` rows, so with the exemption LIFTED the
    eight are still clean and only run 8 changes."""
    for n in CLEAN_RUNS:
        record = load_run(n)
        block = contamination(
            STORE,
            since=parse_ts(record["window"]["since"]),
            until=parse_ts(record["window"]["until"]),
            ours_sessions=(),
            lookback_s=900.0,
        )
        assert block[CONTAMINATED_FLAG] is False, f"run {n}: {block['why']}"


@needs_store
def test_the_store_is_opened_read_only():
    """It is Ryan's live store. Nothing here may write to it."""
    turns = live_turns(STORE, parse_ts("2026-09-13T21:40:07.990Z"),
                       parse_ts("2026-09-13T21:40:29.753Z"), lookback_s=900.0)
    assert [t["run_id"] for t in turns] == [RYANS_TURN]
    conn = sqlite3.connect(f"file:{STORE}?mode=ro", uri=True)
    try:
        with pytest.raises(sqlite3.OperationalError):
            conn.execute("create table hexapod_test_should_never_exist (x)")
    finally:
        conn.close()


# ---------------------------------------------------------------- cells.py


def write_run_json(root: pathlib.Path, cell: str, n: int, rtf: float, flag, why="") -> None:
    record = {
        "schema": "bench19-speak-trace/1",
        "cell": cell,
        "run": n,
        "via": "tts",
        "fixed_text": True,
        "started_ts": f"2026-09-13T21:{39 + n}:00.000Z",
        "trace": {"totals": {}},
        "summary": {
            "first_chunk_engine_ms": 580.0,
            "produce_audio_s_per_wall_s": rtf,
            "produce_wall_s_per_audio_s": round(1.0 / rtf, 4),
            "audio_seconds": 18.72,
            "produce_wall_s": round(18.72 / rtf, 3),
            "chunks": 60,
        },
    }
    if flag is not None or why:
        record["summary"]["contaminated"] = flag
        record[CONTAMINATION_KEY] = {
            "contaminated": flag, "why": why, "query": "select ... -- the query",
        }
    out = root / cell / str(n)
    out.mkdir(parents=True)
    (out / "run.json").write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")


def run_cells(runs_dir: pathlib.Path) -> str:
    proc = subprocess.run(
        [sys.executable, str(HERE / "cells.py"), "--runs-dir", str(runs_dir)],
        capture_output=True, text=True, check=True,
    )
    return proc.stdout


def test_cells_excludes_by_rule_and_says_that_it_did(tmp_path):
    """The median is over the kept runs, the excluded one is counted in the
    first table, and its reason is printed. A cell whose median silently
    dropped a run is its own kind of lie."""
    root = tmp_path / "runs"
    write_run_json(root, "remote-idle", 7, 1.2445, False)
    write_run_json(root, "remote-idle", 8, 0.8611, True, "a live reachy turn ran inside it")
    write_run_json(root, "remote-idle", 9, 1.2383, False)
    text = run_cells(root)
    assert "Runs excluded by rule: 1 of 3" in text
    assert "a live reachy turn ran inside it" in text
    assert "## Runs excluded by rule" in text
    # the cell row: 2 used, 1 excluded, and the median is the two clean ones'
    row = next(line for line in text.splitlines() if line.startswith("| `remote-idle`"))
    assert "| 2 | **1** | 0 |" in row, row
    assert "1.241" in row, row  # median(1.2445, 1.2383); 0.8611 took no part


def test_cells_counts_the_unjudged_separately_and_never_as_clean(tmp_path):
    root = tmp_path / "runs"
    write_run_json(root, "remote-idle", 1, 1.24, None)
    write_run_json(root, "remote-idle", 2, 1.23, False)
    text = run_cells(root)
    assert "1 run(s) predate the check and are counted as **unjudged**" in text
    row = next(line for line in text.splitlines() if line.startswith("| `remote-idle`"))
    assert "| 2 | 0 | 1 |" in row, row
    assert "contamination not judged" in text


def test_cells_says_nothing_was_excluded_when_nothing_was(tmp_path):
    root = tmp_path / "runs"
    write_run_json(root, "remote-idle", 1, 1.24, False)
    text = run_cells(root)
    assert "Nothing was excluded" in text
    assert "Runs excluded by rule: 0 of 1" in text
