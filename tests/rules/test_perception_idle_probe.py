"""Task 36 Part L: the state of a run is the state on its newest row.

`StoreIdleProbe.idle()` asked `runs WHERE state IN ('PENDING','STREAMING')
ORDER BY id desc LIMIT 1`. `runs` is **append-only** -- one row per state
transition -- so that returns the newest such row *ever written*, not a run that
is actually in flight. On this box, 2026-09-13: over **2503 runs, ZERO have a
non-terminal newest row**, and yet that query returned `r4e0bc08f7c53` STREAMING
from 21:40:25.483Z, a run that reached FINAL 462 ms later.

So the probe has answered "not idle" since the first run of its life, and
`AppRestarter`'s idle gate -- one of the four conditions on the camera self-heal
-- has never passed. A rule that cannot fire is not a rule; it is a comment.

The test that matters is the **2503-run shape**: a store full of finished runs,
one of which was STREAMING at some point, must read idle.
"""

from __future__ import annotations

import datetime as dt

from perception.ingest_head import RUN_LOOKBACK_S, StoreIdleProbe

NOW = 1_800_000_000.0


def _iso(epoch):
    return dt.datetime.fromtimestamp(epoch, dt.UTC).isoformat(
        timespec="milliseconds").replace("+00:00", "Z")


def _rows(*runs):
    """`runs` newest-first, as the store returns them for `order='id desc'`."""
    out = []
    for run_id, states in runs:
        for i, (state, age) in enumerate(states):
            out.append({"run_id": run_id, "state": state, "ts": _iso(NOW - age),
                        "id": 10_000 - len(out) - i})
    return sorted(out, key=lambda r: r["ts"], reverse=True)


def _probe(runs_rows, turns_rows=()):
    """A stub that HONOURS `where` and `limit`, because one that does not
    cannot fail.

    The first cut of this file returned every row whatever was asked for. The
    old, broken query (`where={"state": [...]}, limit=1`) then got the same
    answer as the new one, the mutation that restored it was a no-op, and nine
    tests passed against the bug they were written to catch. That is this
    week's fault in miniature, inside the test for it -- so the stub filters.
    """
    def query(table, where=None, order=None, limit=None):
        rows = list(runs_rows) if table == "runs" else list(turns_rows)
        for key, want in (where or {}).items():
            if isinstance(want, dict):                     # {">=": value}
                for op, value in want.items():
                    if op == ">=":
                        rows = [r for r in rows if str(r.get(key, "")) >= str(value)]
                    else:                                  # pragma: no cover
                        raise AssertionError(f"stub does not implement {op!r}")
            elif isinstance(want, (list, tuple, set)):
                rows = [r for r in rows if r.get(key) in want]
            else:
                rows = [r for r in rows if r.get(key) == want]
        if limit is not None:
            rows = rows[:limit]
        return rows
    return StoreIdleProbe(query, now=lambda: NOW)


def test_a_finished_run_whose_trail_contains_streaming_is_idle():
    """THE 2503-RUN FACT. Every run on this box ends; the old rule saw the
    STREAMING row in a finished run's trail and called the robot busy."""
    rows = _rows(("rFINISHED", [("FINAL", 30.0), ("STREAMING", 31.0), ("PENDING", 32.0)]))
    idle, why = _probe(rows).idle()
    assert idle, why
    assert why == "no run in flight, nothing speaking"


def test_a_run_whose_newest_row_is_streaming_is_not_idle():
    rows = _rows(("rLIVE", [("STREAMING", 1.0), ("PENDING", 2.0)]))
    idle, why = _probe(rows).idle()
    assert not idle
    assert "rLIVE" in why


def test_a_run_whose_newest_row_is_pending_is_not_idle():
    idle, why = _probe(_rows(("rQUEUED", [("PENDING", 0.5)]))).idle()
    assert not idle and "rQUEUED" in why


def test_one_live_run_among_many_finished_ones_is_found():
    rows = _rows(
        ("rOLD1", [("FINAL", 300.0), ("STREAMING", 301.0)]),
        ("rLIVE", [("STREAMING", 2.0), ("PENDING", 3.0)]),
        ("rOLD2", [("ABORTED", 100.0), ("STREAMING", 101.0)]),
    )
    idle, why = _probe(rows).idle()
    assert not idle and "rLIVE" in why


def test_every_terminal_state_closes_a_run():
    for state in ("FINAL", "SILENT", "ABORTED", "ERROR"):
        idle, why = _probe(_rows(("r", [(state, 5.0), ("STREAMING", 6.0)]))).idle()
        assert idle, f"{state} should close the run: {why}"


def test_an_empty_store_is_idle():
    idle, why = _probe([]).idle()
    assert idle, why


def test_a_read_that_raises_is_not_idle():
    """Unknown is not quiet -- the direction this probe has always had."""
    def query(table, **kw):
        raise OSError("socket gone")
    idle, why = StoreIdleProbe(query, now=lambda: NOW).idle()
    assert not idle and "OSError" in why


def test_the_window_is_the_shared_constant():
    """One question, one spelling: `gist.py` imports this from here."""
    from perception import gist
    assert gist.RUN_LOOKBACK_S is RUN_LOOKBACK_S
    assert gist.RUN_LIVE is __import__(
        "perception.ingest_head", fromlist=["RUN_LIVE"]).RUN_LIVE


def test_an_unspoken_reply_still_blocks_after_the_runs_fix():
    """Part L changes the runs half only; the turns half is untouched."""
    turns = [{"role": "assistant", "speech_outcome": None, "ts": _iso(NOW - 5.0)}]
    idle, why = _probe([], turns).idle()
    assert not idle and "speaking" in why
