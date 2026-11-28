"""`tools/window_cost.py`: what a receipt window cost (193 step 7).

The tool is gx10-1's to run against a store; gx10-2 built it and has none, so
every arm here drives its `--self-test`, which seeds its own database. That is
the shape `bench/189/admission_correlation.py` took for the same reason, and
the reason is worth repeating: a script published unrun is a claim.
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
TOOL = REPO / "tools/window_cost.py"


def _run(*args: str):
    return subprocess.run([sys.executable, str(TOOL), *args],
                          capture_output=True, text=True, cwd=REPO)


def test_THE_SELF_TEST_PASSES_AND_EXERCISES_THE_DISCRIMINATOR():
    """**The fixture is built where a wrong reader and a right one differ.**

    Its window holds one of HIS turns and two the social layer wrote, so a bare
    `role='user'` reads 3 against his 1. A tidy fixture would have agreed with
    both readers, which is the "chosen where the old reader and the new one
    agree" fault -- and this is the exact predicate that made the quiet gate
    read 255 s of quiet when his last voice turn was 71 minutes old.
    """
    got = _run("--self-test")
    assert got.returncode == 0, got.stdout + got.stderr
    assert "1 of HIS turns against a bare role='user' of 3" in got.stdout
    assert "6 faculty passes eaten in the window, 7 all time" in got.stdout


def test_THE_COST_LINE_NAMES_BOTH_POPULATIONS():
    """198's finding: 24 inner-life ERROR passes sat inside four receipt
    windows -- six per window, the whole hourly budget -- while the cost line
    read "0 of his turns". The line was TRUE and measured the wrong
    population, so the fixed line carries both and says they are different."""
    out = _run("--self-test").stdout
    assert "of HIS turns," in out and "faculty pass(es) eaten at gate" in out
    assert "reachy-iv 6" in out, out
    assert "DIFFERENT populations" in out


def test_IT_PRINTS_ITS_QUERIES_AND_ITS_CONTROLS():
    """A count is reported with the query that produced it, and a zero is only
    a reading beside a non-zero control."""
    out = _run("--self-test").stdout
    assert out.count("query: ") >= 5, out
    assert "all-time ERROR runs at gate" in out
    assert "runs rows all time:" in out


def test_IT_REFUSES_WITHOUT_A_WINDOW_and_names_whose_tool_it_is():
    got = _run()
    assert got.returncode == 2
    assert "--start and --end are required" in got.stdout
    got = _run("--start", "2026-10-16T01:00:00", "--end", "2026-10-16T02:00:00",
               "--db", "/nonexistent/hexapod.db")
    assert got.returncode == 2
    assert "gx10-2 has no store and must never have one" in got.stdout


def test_THE_CALLER_IS_READ_FROM_gate_NOT_writer():
    """`runs.writer` is `brain.turn` on 14,025 of 14,037 rows and identifies
    nothing; `gate` carries `gates:not-voice`. Pinned on the source because
    the whole step turns on which column answers."""
    text = TOOL.read_text()
    assert 'NOT_VOICE_GATE = "gates:not-voice"' in text
    assert "AND gate = ?" in text
    assert "writer = ?" not in text, "the tool is filtering on writer, which names no caller"


# --------------------------- 308: clause 3, the tier read and its equal control

import json  # noqa: E402
import sqlite3  # noqa: E402
import sys as _sys  # noqa: E402

_sys.path.insert(0, str(REPO / "tools"))
import window_cost as wc  # noqa: E402
from brain.store.store import Store  # noqa: E402


def _gateway_store(tmp_path, rows):
    """A REAL-SCHEMA store with `model_gateway` rows at chosen stamps.

    The rows are the writer's -- `Store.append`, so the `source` CHECK and the
    column set are the brain's and not this file's -- and only `ts` is moved
    afterwards, because `ts` is what the window is about and the writer takes
    it from the clock. The schema matters here beyond the columns: the arm
    below reads `EXPLAIN QUERY PLAN` and the plan only exists because
    `ledger_source_ts` does.
    """
    path = tmp_path / "gateway-store.sqlite3"
    with Store.open(path) as store:
        for _ts, payload in rows:
            store.append("ledger", {"source": wc.GATEWAY_SOURCE, "json": payload},
                         writer=wc.GATEWAY_SOURCE)
    conn = sqlite3.connect(path)
    ids = [r[0] for r in conn.execute("select id from ledger order by id")]
    for row_id, (ts, _payload) in zip(ids, rows, strict=True):
        conn.execute("update ledger set ts = ? where id = ?", (ts, row_id))
    conn.commit()
    conn.close()
    return sqlite3.connect(f"file:{path}?mode=ro", uri=True)


def test_THE_SELF_TEST_READS_ONE_ERROR_PER_TIER_AND_ITS_EQUAL_CONTROL():
    """Clause 3 of the window-cost rule, which this tool did not answer until
    308: `model_gateway` errors by tier inside the window, with an
    equal-length control immediately before it. `window_cost.py`,
    `census.py` and `window_receipt.sh` had ZERO reads of it between them
    (results 248 section 8.3(c)) while 248's wording called the delegation
    "193 step 7 as landed"."""
    out = _run("--self-test")
    assert out.returncode == 0, out.stdout + out.stderr
    assert "ERRORS BY TIER, AND AN EQUAL-LENGTH CONTROL" in out.stdout
    assert "one model_gateway error per tier (a, b, embed) in the window" in out.stdout
    assert "IN THE EQUAL-LENGTH CONTROL BEFORE IT:" in out.stdout
    assert "3 model_gateway error(s) by tier (a 1, b 1, embed 1) against 1 " \
           "in the equal-length control before it" in out.stdout
    assert "THREE DIFFERENT populations" in out.stdout


def test_THE_TIER_PREDICATE_USES_THE_LEDGER_INDEX_AND_THE_PLAN_IS_PINNED(tmp_path):
    """`source` and `ts` are the two columns of `ledger_source_ts` and they
    are compared BARE; the JSON accessors sit in the SELECT and in a residual
    clause. An accessor hoisted into the leading predicate turns this into a
    scan of the largest table in the store and nothing in the output says so
    (`json LIKE ...` cannot use the expression index, CLAUDE.md)."""
    conn = _gateway_store(tmp_path, [("2026-10-16T01:05:00",
                                      {"tier": "a", "error": "TierUnavailable"})])
    sql = (f"SELECT COALESCE(json_extract({wc.UNWRAPPED}, '$.tier'), 'x'), "
           f"COUNT(*) FROM ledger WHERE source = ? AND ts >= ? AND ts <= ? "
           f"AND json_extract({wc.UNWRAPPED}, '$.error') IS NOT NULL GROUP BY 1")
    plan = " ".join(r[3] for r in conn.execute(
        "EXPLAIN QUERY PLAN " + sql, (wc.GATEWAY_SOURCE, "a", "b")))
    assert "USING INDEX ledger_source_ts" in plan, plan
    assert "SCAN ledger" not in plan, plan


def test_NO_ROW_IS_IN_BOTH_THE_WINDOW_AND_ITS_CONTROL(tmp_path):
    """**A CONTROL POPULATION THAT CONTAINS THE ROWS IT CONTROLS FOR** is the
    shape this box has paid for before. This tool's window is CLOSED
    (`ts <= hi`) where `census.py`'s is half-open (results 248 section
    8.4(B)); an equal-length control written the same way would count a row
    sitting exactly on `lo` twice. The control is half-open at its top, and
    the row on the boundary is the arm that shows it."""
    lo, hi = "2026-10-16T01:00:00", "2026-10-16T02:00:00"
    conn = _gateway_store(tmp_path, [
        (lo, {"tier": "a", "error": "OnTheBoundary"}),
        ("2026-10-16T00:30:00", {"tier": "b", "error": "InTheControl"}),
        (hi, {"tier": "a", "error": "OnTheFarBoundary"})])
    before = wc.control_bound(conn, lo, wc.span_days(conn, lo, hi))
    assert before == "2026-10-16T00:00:00.000", before
    window, _wt, _ws = wc.errors_by_tier(conn, lo, hi, closed=True)
    control, _ct, _cs = wc.errors_by_tier(conn, before, lo, closed=False)
    #: the boundary row and the closed top bound are both the window's
    assert dict(window) == {"a": 2}, window
    assert dict(control) == {"b": 1}, control
    assert sum(n for _t, n in window) + sum(n for _t, n in control) == 3


def test_THE_UNWRAP_IS_LOAD_BEARING_ON_A_DOUBLE_ENCODED_ROW(tmp_path):
    """`model_gateway` rows hold `json` as a JSON-encoded STRING, so a reader
    that calls `json_extract(json,'$.tier')` straight reads NULL on every one
    of them -- and `json_type(json_extract(json,'$'))` cannot tell the shapes
    apart, because it unwraps first. The control is `json_type(json)`
    directly. The discriminator is here: the same row, two readers."""
    conn = _gateway_store(tmp_path, [
        ("2026-10-16T01:05:00",
         json.dumps({"tier": "a", "error": "TierUnavailable"}))])
    assert conn.execute("select json_type(json) from ledger").fetchone()[0] == "text"
    naive = conn.execute(
        "select json_extract(json, '$.tier') from ledger").fetchone()[0]
    assert naive is None, "a row that needs no unwrap cannot discriminate"
    by_tier, total, shapes = wc.errors_by_tier(
        conn, "2026-10-16T01:00:00", "2026-10-16T02:00:00", closed=True)
    assert dict(by_tier) == {"a": 1}, by_tier
    assert total == 1 and dict(shapes) == {"text": 1}


#: 683's shape: a speculative request's row, its stream cancelled because the
#: speculation was not adopted. Double-encoded, as the live sink writes it.
SPECULATIVE_CANCELLED = json.dumps({
    "tier": "a", "method": "chat", "error": "CancelledError", "speculative": True,
    "speculation": {"spec_id": "s-1", "outcome": "not_adopted",
                    "cause": "superseded"}})


def test_A_SPECULATIVE_START_NOT_ADOPTED_IS_NOT_A_TIER_ERROR(tmp_path):
    """683 marks a speculative request `speculative: true`; one not adopted is
    cancelled and recorded WITH an error. Pre-fix this window read 2 tier-a
    errors -- his early starts as engine faults. Fixed: 1 error, and the
    speculative one counted on its own named line, not silently dropped."""
    lo, hi = "2026-10-16T01:00:00", "2026-10-16T02:00:00"
    conn = _gateway_store(tmp_path, [
        ("2026-10-16T01:05:00", json.dumps({"tier": "a", "error": "TierUnavailable"})),
        ("2026-10-16T01:06:00", SPECULATIVE_CANCELLED),
        #: speculative:false is an ordinary call, and its error IS an error
        ("2026-10-16T01:07:00", {"tier": "b", "error": "HTTPStatusError",
                                 "speculative": False})])
    by_tier, total, _shapes = wc.errors_by_tier(conn, lo, hi, closed=True)
    assert dict(by_tier) == {"a": 1, "b": 1}, by_tier
    assert total == 3
    assert wc.speculative_not_adopted(conn, lo, hi, closed=True) == 1
