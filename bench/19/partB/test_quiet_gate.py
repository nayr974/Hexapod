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
import os
import pathlib
import re
import sqlite3
import subprocess
import sys
import time

import pytest

HERE = pathlib.Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from speak_trace import (  # noqa: E402
    ANNOUNCE_CLOSE_STATE,
    ANNOUNCE_KEY,
    ANNOUNCE_OPEN_STATE,
    ANNOUNCE_SWEEP_STATE,
    ANNOUNCED_FLAG,
    BENCH_RUN_ID_PREFIX,
    BENCH_WRITER,
    CONTAMINATED_FLAG,
    CONTAMINATION_KEY,
    MEASUREMENT_VERSION,
    PROVENANCE_FIELDS,
    PROVENANCE_KEY,
    UNKNOWN,
    commit_at,
    contamination,
    gist_state,
    infer_measurement_version,
    iso,
    judge_record,
    live_turns,
    parse_ts,
    parse_unit_stamp,
    provenance,
    provenance_key,
    provenance_resolved,
    quiet_at_start,
    tier_a_engine,
)
from speak_trace import RunAnnouncement, sweep_stale_announcements  # noqa: E402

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


def write_run_json(root: pathlib.Path, cell: str, n: int, rtf: float, flag, why="",
                   prov: dict | None = None, announced=None) -> None:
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
    if prov is not None:
        record[PROVENANCE_KEY] = prov
    if announced is not None:
        record["summary"][ANNOUNCED_FLAG] = announced
        record[ANNOUNCE_KEY] = {ANNOUNCED_FLAG: announced}
    out = root / cell / str(n)
    out.mkdir(parents=True)
    (out / "run.json").write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")


def cell_table_rows(text: str) -> list[str]:
    """The body of the FIRST table only -- the per-cell/per-state medians. The
    per-run table repeats the same two leading columns, so a naive startswith
    matches both."""
    lines = text.splitlines()
    start = next(i for i, line in enumerate(lines) if line.startswith("| cell | state | runs used"))
    rows = []
    for line in lines[start + 2:]:
        if not line.startswith("|"):
            break
        rows.append(line)
    return rows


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


# ================================================================ Part E.2:
# the provenance key, and the refusal to print one row across two states.


def block(*, version=3, brain="a" * 40, perception="b" * 40,
          tier_a="qwen3.8-flash-next", revision="7b71922524", tts="http://192.168.200.2:8013",
          gist="on") -> dict:
    """A provenance block with every field set, for the key tests."""
    return {
        "instrument": {"schema": "bench19-speak-trace/1", "measurement_version": version},
        "brain": {"commit": brain},
        "perception": {"commit": perception},
        "engine": {
            "tier_a": {"model": tier_a, "revision": revision},
            "tts": {"url": tts, "model": None, "revision": None},
        },
        "gist": {"state": gist},
    }


def test_the_key_has_the_five_fields_the_brief_names():
    key = provenance_key(block())
    assert len(key) == len(PROVENANCE_FIELDS) == 5
    assert PROVENANCE_FIELDS == ("instrument", "brain", "perception", "engine", "gist")
    assert key[0] == "v3"
    assert key[1] == "a" * 7
    assert key[2] == "b" * 7
    assert key[3] == "tierA qwen3.8-flash-next@7b71922524 / tts http://192.168.200.2:8013"
    assert key[4] == "on"


def test_two_runs_in_the_same_state_share_one_key():
    assert provenance_key(block()) == provenance_key(block())
    assert provenance_resolved(block()) is True


@pytest.mark.parametrize(
    "field,changed",
    [
        ("instrument", {"version": 2}),
        ("brain", {"brain": "c" * 40}),
        ("perception", {"perception": "d" * 40}),
        ("engine model", {"tier_a": "some-other-model"}),
        ("engine revision", {"revision": "0000000000"}),
        ("tts url", {"tts": "http://127.0.0.1:8013"}),
        ("gist", {"gist": "off"}),
    ],
)
def test_any_field_changing_is_a_different_state(field, changed):
    assert provenance_key(block()) != provenance_key(block(**changed)), field


@pytest.mark.parametrize(
    "field,missing",
    [
        ("instrument", {"version": None}),
        ("brain", {"brain": None}),
        ("perception", {"perception": None}),
        ("engine", {"tier_a": None}),
        ("gist", {"gist": None}),
    ],
)
def test_unknown_never_equals_known(field, missing):
    """`?` is a value, not a blank. An unknown field can never group with a
    known one -- the coordinator's rule, and the whole point of the marker."""
    unknown = block(**missing)
    assert provenance_key(unknown) != provenance_key(block()), field
    assert UNKNOWN in " ".join(provenance_key(unknown)), field
    assert provenance_resolved(unknown) is False, field


def test_the_unknown_marker_is_a_value_not_a_blank():
    """`?` has to be something a reader can see and a key can carry. A blank
    would read as "nothing to say" and would quietly compare equal to itself in
    a way that hides the field."""
    assert UNKNOWN == "?"
    assert UNKNOWN and UNKNOWN.strip()


def test_a_run_with_no_provenance_block_is_unknown_in_every_field():
    assert provenance_key(None) == (UNKNOWN,) * 5
    assert provenance_key({}) == (UNKNOWN,) * 5, "no block and an empty block are equally unknown"
    assert provenance_resolved(None) is False


def test_two_equally_unknown_runs_group_together_and_nowhere_else():
    """They agree on being unknown, which is why the group is printed as
    unresolved rather than as a matched state."""
    assert provenance_key(None) == provenance_key({})
    assert provenance_key(None) != provenance_key(block())


# ------------------------------------------------- the instrument's version


def test_the_measurement_version_is_inferred_and_never_assumed_current():
    """A run written by version 1 must not be labelled with today's version:
    that would be this file claiming credit for a measurement it did not take."""
    assert infer_measurement_version({}) == (
        1, "no provenance block and no contamination judged at run time")
    assert infer_measurement_version(
        {CONTAMINATION_KEY: {"judged": "at run"}})[0] == 2
    assert infer_measurement_version(
        {CONTAMINATION_KEY: {"judged": "backfill"}})[0] == 1, "backfill is not a run-time judge"
    assert infer_measurement_version({PROVENANCE_KEY: block(version=7)})[0] == 7
    assert MEASUREMENT_VERSION == 4


# ------------------------------------------------------------- the gist


def test_the_gist_is_on_when_the_variable_is_unset():
    """The trap. `PERCEPTION_GIST` is in neither `perception.env` nor the
    running process's environment, and `_env_on(name, default=True)`
    (perception/src/perception/tick.py:724) makes that ON. Reading the env file
    and finding nothing gives exactly the wrong answer."""
    state = gist_state(os.getpid())
    assert state["raw"] is None, "this test process has no PERCEPTION_GIST"
    assert state["state"] == "on"
    assert "unset is the default" in state["why"]


@pytest.mark.parametrize(
    "value,want", [("0", "off"), ("off", "off"), ("no", "off"), ("1", "on"), ("on", "on"),
                   ("true", "on"), ("", "on")],
)
def test_the_gist_is_read_from_the_running_process_environment(value, want):
    env = dict(os.environ, PERCEPTION_GIST=value)
    proc = subprocess.Popen(
        [sys.executable, "-c", "import sys; print('ready', flush=True); sys.stdin.read()"],
        env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True,
    )
    try:
        # wait for the exec: before it, /proc/<pid>/environ is still the
        # parent's, which is a race that reads as "unset" and therefore "on"
        assert proc.stdout.readline().strip() == "ready"
        state = gist_state(proc.pid)
    finally:
        proc.stdin.close()
        proc.wait(timeout=10)
    assert state["state"] == want, state
    assert state["raw"] == value


def test_no_perception_process_is_unknown_not_off():
    state = gist_state(None)
    assert state["state"] == UNKNOWN
    assert "no running perception process" in state["why"]


# ------------------------------------------------------------ the engine


def test_tier_a_revision_comes_from_the_snapshot_path(monkeypatch):
    """Tier A answers for itself; the revision is the HF snapshot directory,
    carried whole (the `-fp8hybrid` suffix is part of what is serving)."""
    import speak_trace

    monkeypatch.setattr(speak_trace, "get_json", lambda url, timeout=5.0: {
        "data": [{
            "id": "qwen3.8-flash-next",
            "root": "/hf/hub/models--RadixArk--Qwen3.8-Flash-Next-NVFP4/snapshots/"
                    "7b719225242aacd3dbd3f9407468c2ee9a9d2594-fp8hybrid",
        }]
    })
    got = speak_trace.tier_a_engine("http://127.0.0.1:18300")
    assert got["model"] == "qwen3.8-flash-next"
    assert got["revision"] == "7b719225242aacd3dbd3f9407468c2ee9a9d2594-fp8hybrid"
    assert got["source"] == "GET http://127.0.0.1:18300/v1/models"


def test_an_engine_that_does_not_answer_is_unknown_not_a_guess(monkeypatch):
    import speak_trace

    monkeypatch.setattr(speak_trace, "get_json", lambda url, timeout=5.0: None)
    got = speak_trace.tier_a_engine("http://127.0.0.1:18300")
    assert got["model"] is None
    assert "did not answer" in got["why"]
    assert UNKNOWN in provenance_key({"engine": {"tier_a": got, "tts": {}}})[3]


def test_the_tts_engine_is_honestly_unknown_from_this_box():
    """It runs on gx10-2 and this script never touches gx10-2."""
    import speak_trace

    got = speak_trace.tts_engine({"BRAIN_VOICE_TTS_URL": "http://192.168.200.2:8013",
                                  "tts_host": "192.168.200.2"})
    assert got["model"] is None and got["revision"] is None
    assert "never touches gx10-2" in got["why"]
    assert got["request_model"] == "tts-1", "the adapter's placeholder identifies nothing"


def test_systemd_start_timestamps_parse():
    assert parse_unit_stamp("Sun 2026-09-13 21:35:12 UTC") == parse_ts("2026-09-13T21:35:12Z")
    assert parse_unit_stamp("") is None
    assert parse_unit_stamp("nonsense") is None


# --------------------------------------------------- cells.py: two states


def test_cells_refuses_to_print_one_row_across_two_states(tmp_path):
    """The Part E.2 fault, in miniature: two states in one cell come out as two
    rows, the split is announced, and no combined median is printed anywhere."""
    root = tmp_path / "runs"
    old = block(brain="c" * 40, gist="off")
    new = block(brain="d" * 40, gist="on")
    write_run_json(root, "remote-idle", 1, 1.268, False, prov=old)
    write_run_json(root, "remote-idle", 2, 1.270, False, prov=old)
    write_run_json(root, "remote-idle", 3, 1.236, False, prov=new)
    write_run_json(root, "remote-idle", 4, 1.238, False, prov=new)
    text = run_cells(root)
    assert "`remote-idle` is 2 provenance states, not one" in text
    cell_rows = cell_table_rows(text)
    assert len(cell_rows) == 2, cell_rows
    assert "1.269" in cell_rows[0], cell_rows[0]   # median(1.268, 1.270)
    assert "1.237" in cell_rows[1], cell_rows[1]   # median(1.236, 1.238)
    # the combined median over all four would be 1.253, and it appears nowhere
    assert "1.253" not in text
    assert "ccccccc" in text and "ddddddd" in text, "the keys are shown, not just the ids"


def test_cells_keeps_one_state_as_one_row(tmp_path):
    """The other direction: runs that genuinely share a key must NOT be split."""
    root = tmp_path / "runs"
    same = block()
    for n, rtf in ((1, 1.24), (2, 1.25), (3, 1.26)):
        write_run_json(root, "remote-idle", n, rtf, False, prov=same)
    text = run_cells(root)
    assert "provenance states, not one" not in text
    cell_rows = cell_table_rows(text)
    assert len(cell_rows) == 1, cell_rows
    assert "| 3 | 0 | 0 |" in cell_rows[0], cell_rows[0]


def test_cells_never_groups_an_unknown_state_with_a_known_one(tmp_path):
    root = tmp_path / "runs"
    write_run_json(root, "remote-idle", 1, 1.24, False, prov=block())
    write_run_json(root, "remote-idle", 2, 1.25, False)          # no provenance at all
    text = run_cells(root)
    assert "`remote-idle` is 2 provenance states, not one" in text
    assert "carry no `provenance` block at all" in text
    assert "state(s) are unresolved" in text


def test_cells_marks_a_state_with_any_unknown_field_unresolved(tmp_path):
    root = tmp_path / "runs"
    write_run_json(root, "remote-idle", 1, 1.24, False, prov=block(gist=None))
    text = run_cells(root)
    assert "1 state(s) are unresolved: s1" in text
    assert "| s1 | `remote-idle` | 1 | **no** |" in text


def test_the_same_state_in_two_cells_gets_the_same_id(tmp_path):
    root = tmp_path / "runs"
    same = block()
    write_run_json(root, "remote-idle", 1, 1.24, False, prov=same)
    write_run_json(root, "remote-busy", 1, 1.25, False, prov=same)
    text = run_cells(root)
    assert "| s1 | `remote-idle`, `remote-busy` | 2 |" in text
    assert "s2" not in text


# ------------------------------------------- the fifteen, as a labelled fixture

ALL_RUNS = HERE / "runs" / "remote-idle"
#: The six of 2026-09-07 and the nine of 2026-09-13, from results 19 and 33.
OLD_RUNS = (1, 2, 3, 4, 5, 6)
NEW_RUNS = tuple(sorted((CONTAMINATED_RUN, *CLEAN_RUNS)))
#: HEAD at each evening's brain start, from this clone's reflog.
OLD_BRAIN = "c0956acf19563e9a01724f05faa100eac16c1b8c"
NEW_BRAIN = "42b592422f3181fee0f3b3193fbd8c492eb3c13d"

needs_box = pytest.mark.skipif(
    not STORE.is_file() or not ALL_RUNS.is_dir()
    or subprocess.run(["git", "-C", str(HERE.parents[2]), "rev-parse", "HEAD"],
                      capture_output=True).returncode != 0,
    reason="needs the store, the runs and this clone's git",
)


@needs_box
def test_the_commit_comes_from_the_reflog_at_an_instant_not_from_head_now():
    """A restart is a publish, so the live tree is the tree at the process's
    start. Two instants, two different commits, from the same HEAD today."""
    old = commit_at("2026-09-07T10:17:01Z")
    new = commit_at("2026-09-13T21:35:12Z")
    assert old["commit"] == OLD_BRAIN
    assert new["commit"] == NEW_BRAIN
    assert old["commit"] != new["commit"]
    assert "rev-parse 'HEAD@{2026-09-13 21:35:12 +0000}'" in new["source"]
    assert new["tree_verified"] is False, "a dirty tree at that instant is not recoverable"


@needs_box
def test_a_commit_cannot_be_resolved_without_a_start_instant():
    assert commit_at(None)["commit"] is None
    assert commit_at("not a timestamp")["commit"] is None


@needs_box
def test_the_fifteen_remote_idle_runs_are_two_states_six_and_nine():
    """The Part E.2 hazard on the real fixture: the six of 2026-09-07 and the
    nine of 2026-09-13 must not share a key."""
    keys: dict[tuple[str, ...], list[int]] = {}
    for path in sorted(ALL_RUNS.glob("*/run.json")):
        record = json.loads(path.read_text(encoding="utf-8"))
        at = parse_ts((record.get("window") or {}).get("since"))
        prov_block = provenance(arm=record.get("arm") or {}, judged="backfill",
                                at=at, record=record)
        keys.setdefault(provenance_key(prov_block), []).append(int(path.parent.name))
    # THE ASSERTION IS THE RULE, NOT THE COUNT. This read `len(keys) == 2`
    # until task 36 B.3 added runs 16-21 on 2026-09-13 at 23:34-23:37, which
    # are a THIRD state and correctly so: measurement version 4 (the
    # announcement), a different brain commit, and a perception commit and
    # `gist: on` that both resolve because the process serving them is still
    # running. A test that pinned "two" would have failed for the key doing
    # exactly what it exists to do. What must hold is that the six and the
    # nine do not share a key and that any later group is its own.
    by_runs = {tuple(sorted(v)): k for k, v in keys.items()}
    assert OLD_RUNS in by_runs, sorted(by_runs)
    assert NEW_RUNS in by_runs, sorted(by_runs)
    assert by_runs[OLD_RUNS] != by_runs[NEW_RUNS]
    for runs, key in by_runs.items():
        assert len(set(by_runs.values())) == len(by_runs), (
            "two groups of runs share a key", {k: sorted(v) for k, v in keys.items()})
    old_key = by_runs[OLD_RUNS]
    new_key = by_runs[NEW_RUNS]
    assert old_key[1] == OLD_BRAIN[:7]
    assert new_key[1] == NEW_BRAIN[:7]
    # perception did not exist on 2026-09-07, and its process is long gone
    assert old_key[2] == UNKNOWN and old_key[4] == UNKNOWN
    assert new_key[2] != UNKNOWN, "the reflog resolves the commit whatever has restarted since"
    # THE GIST FIELD IS NOT A CONSTANT, AND MUST NOT BE ASSERTED AS ONE. It is
    # `on` only while the perception process that served those runs is STILL
    # RUNNING -- that is the one case where its environment is authoritative
    # for them. Perception restarted at 23:15:49Z, after the nine, so the same
    # judgement that read `on` at 22:18Z reads `?` now. That is the rule
    # working: it loses a fact it can no longer observe instead of reporting
    # today's state as that evening's. So the assertion is on the RULE.
    import speak_trace

    live = speak_trace.unit_process("perception.service")
    started = parse_ts(live.get("started_ts"))
    ran_at = parse_ts(load_run(7)["window"]["since"])
    still_the_same_process = bool(live.get("pid")) and started is not None and started <= ran_at
    assert new_key[4] == ("on" if still_the_same_process else UNKNOWN), (
        f"perception started {live.get('started_ts')}, the runs began {iso(ran_at)}"
    )
    # and the arms differ too: the ConnectX-7 link landed between the evenings
    assert "10.0.0.46" in old_key[3] and "192.168.200.2" in new_key[3]


@needs_box
def test_a_still_running_perception_is_authoritative_only_for_runs_inside_its_life():
    """The one exception in the backfill, tested on the rule and not on a
    calendar date.

    A run's gist state is recoverable after the fact ONLY when the perception
    process that served it is still running -- then its `/proc/<pid>/environ`
    IS the environment that run saw. This asserts both sides from the live
    unit, so it keeps its teeth across restarts: the perception restart at
    2026-09-13T23:15:49Z is what took them away from
    `test_the_fifteen_remote_idle_runs_are_two_states_six_and_nine`, which
    until then was the only thing checking this branch.
    """
    import speak_trace

    live = speak_trace.unit_process("perception.service")
    started = parse_ts(live.get("started_ts"))
    if not live.get("pid") or started is None:
        pytest.skip("perception is not running on this box")
    arm = {"BRAIN_VOICE_TTS_URL": "http://192.168.200.2:8013", "tts_host": "192.168.200.2"}
    inside = provenance(arm=arm, judged="backfill", at=started + 60.0, record={})
    before = provenance(arm=arm, judged="backfill", at=started - 60.0, record={})
    assert inside["gist"]["state"] in ("on", "off"), inside["gist"]
    assert "is still running" in inside["gist"]["authoritative_for"]
    assert str(live["pid"]) in inside["gist"]["authoritative_for"]
    assert inside["gist"]["pid"] == live["pid"]
    assert before["gist"]["state"] == UNKNOWN
    assert "is gone" in before["gist"]["why"]
    assert provenance_key(inside)[4] != provenance_key(before)[4]


@needs_box
def test_the_nine_runs_are_measurement_version_1_not_todays():
    for n in (CONTAMINATED_RUN, *CLEAN_RUNS):
        record = load_run(n)
        version, why = infer_measurement_version(record)
        assert version == 1, f"run {n}: {why}"


# ================================================================ Part E.4:
# the instrument is visible to the yield it measures.
#
# The pairing under test is the real one: `RunAnnouncement` writes with raw
# sqlite3, and `perception.gist.SpeechProbe` reads through the real
# `brain.store.Store.query` -- imported, never reimplemented -- over a
# THROWAWAY store. Nothing here touches `~/.local/share/hexapod/hexapod.db`.


@pytest.fixture
def live_store(tmp_path):
    """A real, empty store: `Store.open` creates and migrates it."""
    from brain.store import Store

    store = Store.open(tmp_path / "hexapod.db")
    try:
        yield store
    finally:
        store.close()


@pytest.fixture
def probe(live_store):
    from perception.gist import SpeechProbe

    return SpeechProbe(live_store.query)


def announcement(live_store, session="bench19-speak", **kwargs) -> RunAnnouncement:
    return RunAnnouncement(pathlib.Path(live_store.path), session, **kwargs)


# ------------------------------------------------------------ the yield sees it


def test_the_gist_yields_to_an_announced_run_and_stops_when_it_closes(live_store, probe):
    """The whole of Part E.4, in three reads of the same probe."""
    ann = announcement(live_store)
    assert probe.busy()[0] is False, "nothing has started"

    ann.open()
    busy, reason, detail = probe.busy()
    assert busy is True
    assert reason == "run_queued"
    assert detail["session_id"] == "bench19-speak"
    assert detail["run_id"] == ann.run_id

    ann.close(ttft_ms=586.4, total_ms=21763.7)
    assert probe.busy()[0] is False, "the terminal row ends the yield"


def test_without_the_rows_the_yield_never_sees_the_run(live_store, probe):
    """Today's behaviour, and the bug: nine bench replies the gist called
    straight through. `--no-announce` reproduces it exactly."""
    ann = announcement(live_store, enabled=False)
    ann.open()
    assert probe.busy() == (False, "", {}), "the gist would call Tier B here"
    ann.close(total_ms=21763.7)
    assert probe.busy()[0] is False
    assert ann.record()[ANNOUNCED_FLAG] is None
    assert "did not yield to it" in ann.record()["why"]
    assert live_store.query("runs") == []


def test_the_states_written_are_the_states_the_probe_reads():
    """One constant, not two strings. If perception's states ever move, this
    fails rather than the instrument writing a row the yield ignores."""
    from perception.ingest_head import RUN_LIVE, RUN_QUEUED, RUN_TERMINAL

    assert ANNOUNCE_OPEN_STATE == RUN_QUEUED
    assert ANNOUNCE_OPEN_STATE in RUN_LIVE
    assert ANNOUNCE_CLOSE_STATE in RUN_TERMINAL
    assert ANNOUNCE_SWEEP_STATE in RUN_TERMINAL


def test_the_announcement_writes_nothing_to_turns(live_store, probe):
    """`turns` is what the robot's history reads. It is never touched."""
    ann = announcement(live_store)
    ann.open()
    ann.close(total_ms=1000.0)
    assert live_store.query("turns") == []
    assert len(live_store.query("runs")) == 2


def test_the_rows_are_recognisably_the_instruments(live_store):
    ann = announcement(live_store)
    ann.open()
    ann.close(total_ms=1000.0)
    rows = live_store.query("runs")
    for row in rows:
        assert row["run_id"].startswith(BENCH_RUN_ID_PREFIX)
        assert row["writer"] == BENCH_WRITER != "brain.turn"
        assert row["session_id"] == "bench19-speak"
    # the brain's ids are `r` + 12 hex; this cannot be mistaken for one
    assert not re.fullmatch(r"r[0-9a-f]{12}", ann.run_id)
    assert len(set(RunAnnouncement(pathlib.Path(live_store.path), "s").run_id
                   for _ in range(200))) == 200


def test_the_terminal_row_carries_the_numbers_the_contamination_rule_needs(live_store):
    """`total_ms` on the terminal row is how Part E reconstructs a turn's start."""
    ann = announcement(live_store)
    ann.open()
    ann.close(ttft_ms=586.4, total_ms=21763.7)
    final = live_store.query("runs", where={"state": ANNOUNCE_CLOSE_STATE})[0]
    assert final["ttft_ms"] == 586
    assert final["total_ms"] == 21764


# ------------------------------------------------- it does not contaminate itself


def test_the_announcement_does_not_contaminate_its_own_run(live_store):
    """Part E excuses turns on `--session`. Checked, not assumed -- and checked
    in both directions, so the pass is not an empty query."""
    ann = announcement(live_store)
    since = time.time()
    ann.open()
    ann.close(total_ms=1000.0)
    until = time.time()
    store = pathlib.Path(live_store.path)
    excused = contamination(store, since=since, until=until,
                            ours_sessions={"bench19-speak"}, now=until)
    assert excused[CONTAMINATED_FLAG] is False, excused["why"]
    unexcused = contamination(store, since=since, until=until,
                              ours_sessions=(), now=until)
    assert unexcused[CONTAMINATED_FLAG] is True, "the rows are there to be seen"
    assert unexcused["turns"][0]["run_id"] == ann.run_id


# --------------------------------------------------------------- the crash case


def test_a_driver_that_dies_between_the_rows_leaves_the_yield_busy(live_store, probe):
    """The hazard, stated before it is fixed: append-only `runs` means a run's
    state is its newest row, so a PENDING with no terminal reads busy."""
    ann = announcement(live_store)
    ann.open()
    del ann  # the driver is gone; no `finally`, no atexit
    assert probe.busy()[0] is True


def test_the_next_run_sweeps_a_dead_drivers_dangling_row(live_store, probe):
    ann = announcement(live_store)
    ann.open()
    store = pathlib.Path(live_store.path)
    closed = sweep_stale_announcements(store, "bench19-speak", older_than_s=0.0)
    assert [row["run_id"] for row in closed] == [ann.run_id]
    assert closed[0]["was"] == ANNOUNCE_OPEN_STATE
    assert closed[0]["closed_as"] == ANNOUNCE_SWEEP_STATE
    assert probe.busy()[0] is False, "the yield is free again"


def test_the_sweep_does_not_close_a_run_that_is_still_going(live_store, probe):
    """A live run must not be swept out from under itself."""
    ann = announcement(live_store)
    ann.open()
    store = pathlib.Path(live_store.path)
    assert sweep_stale_announcements(store, "bench19-speak", older_than_s=120.0) == []
    assert probe.busy()[0] is True


def test_the_sweep_touches_only_this_instruments_own_rows(live_store, probe):
    """Scoped three ways: the run id prefix, the writer, and the session. A
    dangling turn of the robot's is not this instrument's to close."""
    live_store.append("runs", {"run_id": "r4e0bc08f7c53", "session_id": "reachy",
                               "state": "PENDING"}, writer="brain.turn")
    store = pathlib.Path(live_store.path)
    assert sweep_stale_announcements(store, "bench19-speak", older_than_s=0.0) == []
    assert sweep_stale_announcements(store, "reachy", older_than_s=0.0) == []
    assert probe.busy()[0] is True, "the robot's dangling run is left exactly as it was"
    assert len(live_store.query("runs")) == 1


def test_a_closed_announcement_is_not_swept_again(live_store):
    ann = announcement(live_store)
    ann.open()
    ann.close(total_ms=1.0)
    store = pathlib.Path(live_store.path)
    assert sweep_stale_announcements(store, "bench19-speak", older_than_s=0.0) == []


def test_the_probes_lookback_is_the_hard_bound_on_a_wedged_yield(live_store, probe):
    """Even if the instrument is never run again, a dangling row ages out of
    the probe's window. That is the bound, and it is 900 s."""
    from perception.ingest_head import RUN_LOOKBACK_S

    assert RUN_LOOKBACK_S == 900.0
    old = iso(time.time() - RUN_LOOKBACK_S - 60)
    conn = sqlite3.connect(str(live_store.path), isolation_level=None)
    try:
        conn.execute("insert into runs (ts, writer, run_id, session_id, state) "
                     "values (?,?,?,?,?)",
                     (old, BENCH_WRITER, BENCH_RUN_ID_PREFIX + "deadbeef0000",
                      "bench19-speak", ANNOUNCE_OPEN_STATE))
    finally:
        conn.close()
    assert probe.busy()[0] is False


def test_the_atexit_hook_closes_an_open_announcement(live_store, probe):
    ann = announcement(live_store)
    ann.open()
    assert probe.busy()[0] is True
    ann._at_exit()
    assert probe.busy()[0] is False
    assert live_store.query("runs", where={"state": ANNOUNCE_SWEEP_STATE})[0]["error"]
    ann._at_exit()   # idempotent
    assert len(live_store.query("runs")) == 2


# ------------------------------------------------------- when the write fails


def test_a_write_that_fails_is_recorded_and_never_silent(tmp_path):
    """A bench run that could not announce itself is a run whose measurement
    means less, and it says so."""
    missing = tmp_path / "no-such-dir" / "hexapod.db"
    ann = RunAnnouncement(missing, "bench19-speak")
    ann.open()
    record = ann.record()
    assert record[ANNOUNCED_FLAG] is False
    assert record["error"]
    assert "could NOT announce itself" in record["why"]
    assert record["rows"] == []


def test_a_store_whose_runs_table_is_wrong_is_refused_not_written(tmp_path):
    """Refusing to write a row the yield cannot read."""
    path = tmp_path / "wrong.db"
    conn = sqlite3.connect(str(path))
    conn.execute("create table runs (id integer primary key, ts text, writer text)")
    conn.commit()
    conn.close()
    ann = RunAnnouncement(path, "bench19-speak")
    ann.open()
    assert ann.record()[ANNOUNCED_FLAG] is False
    assert "Refusing to write a row the yield cannot read" in ann.record()["error"]


def test_the_summary_carries_the_flag_three_valued():
    import speak_trace

    for block, want in (({ANNOUNCED_FLAG: True}, True), ({ANNOUNCED_FLAG: False}, False),
                        ({ANNOUNCED_FLAG: None}, None), (None, None)):
        record = {"trace": {"totals": {}}}
        if block is not None:
            record[ANNOUNCE_KEY] = block
        assert speak_trace.summarise(record)[ANNOUNCED_FLAG] is want


def test_the_measurement_version_is_four():
    """Part E.4 changes what the measurement DOES to the system it measures."""
    assert MEASUREMENT_VERSION == 4
    assert "announces itself" in speak_trace_versions()[4]


def speak_trace_versions():
    import speak_trace

    return speak_trace.MEASUREMENT_VERSIONS


def test_cells_says_which_runs_the_gist_could_not_see(tmp_path):
    root = tmp_path / "runs"
    write_run_json(root, "remote-idle", 1, 1.24, False, announced=True)
    write_run_json(root, "remote-idle", 2, 1.25, False, announced=False)
    text = run_cells(root)
    assert "**NOT ANNOUNCED**: the gist could not see this run" in text
    assert "runs [2] wrote no `runs` row of their own" in text
