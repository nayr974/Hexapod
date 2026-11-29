"""BRIEF 645's bench, step 2: a scratch store of this tree's schema seeded with
the memory rows `dump.py` read (all `state`, the `memory` ledger, the findings),
then made read-only: every arm copies it, nothing writes it.

BRIEF 660 (1), THE BENCH TELLS THE TRUTH: the bench replays his old turns, and
a copy of TODAY's rows let a replayed turn's deeper lookup find what happened
after it (run 3). `build_copy(..., before=<the turn's ts>)` keeps only the rows
older than the turn: a `state` row whose `updated_at` (the row as stored) is
before it, a ledger row whose `ts` is. The arms build one such copy per turn
(`arms.py --memory as_of`); `before=None` is today's copy, for comparison.

A harness, not a test. Usage: make_copy.py DUMP.json OUT.db [--before TS]"""
import json
import os
import pathlib
import sqlite3
import stat
import sys

from brain.store import Store


def build_copy(dump: dict, out, *, before: str | None = None) -> dict:
    """Seed a fresh store at `out` from the dump's rows; with `before`, only
    the rows older than that instant (the dump's own ISO text, compared as
    the store compares it). Returns the counts kept and hidden."""
    out = pathlib.Path(out)
    with Store.open(out):
        pass
    state = [tuple(r) for r in dump.get("state") or ()]
    ledger = [tuple(r) for r in dump.get("ledger") or ()]
    if before is not None:
        kept_state = [r for r in state if str(r[2] or r[1]) < before]
        kept_ledger = [r for r in ledger if str(r[1]) < before]
    else:
        kept_state, kept_ledger = state, ledger
    c = sqlite3.connect(out)
    try:
        c.executemany("INSERT OR REPLACE INTO state (key, ts, updated_at, writer, json) "
                      "VALUES (?,?,?,?,?)", kept_state)
        c.executemany("INSERT OR IGNORE INTO ledger (id, ts, writer, source, json) "
                      "VALUES (?,?,?,?,?)", kept_ledger)
        c.commit()
    finally:
        c.close()
    return {"before": before, "state": len(kept_state),
            "state_hidden": len(state) - len(kept_state),
            "state_created_after": sum(1 for r in state
                                       if before is not None and str(r[1]) >= before),
            "ledger": len(kept_ledger), "ledger_hidden": len(ledger) - len(kept_ledger)}


def main() -> None:
    args = sys.argv[1:]
    before = None
    if "--before" in args:
        i = args.index("--before")
        before = args[i + 1]
        del args[i:i + 2]
    dump = json.load(open(args[0]))
    out = pathlib.Path(args[1])
    counts = build_copy(dump, out, before=before)
    c = sqlite3.connect(out)
    print(counts, "finding_fts", c.execute("select count(*) from finding_fts").fetchone()[0])
    c.close()
    os.chmod(out, stat.S_IRUSR | stat.S_IRGRP)


if __name__ == "__main__":
    main()
