#!/usr/bin/env python3
"""Brief 943 (d) (decision 393, the rows split as 941 split the pages): the
catch-up that writes each split row's STANDING row (`mind.standing.<row>`)
from the whole row as it stands, for stores written before the row's one
writer kept it.

The turn-side readers read the standing row only (`goals.load_standing`, the
self block's `Working toward`, the gate's lexicon and affect reads), so a
store with no standing row shows the turn nothing of that row (a
`load_standing` reader cuts the whole row once) until the next save or this
run. Nothing is deleted and no whole row is written: only standing rows. The
whole row stays the record and the archive, read off the turn.

The default is a DRY RUN: the store opened READ-ONLY (`Store.open_read_only`)
and, per row, the counts printed: the whole row's bytes and items, the
standing row's bytes and items as it should be, whether one is held and
whether it differs. `--apply` writes every missing or differing standing row;
it is REFUSED while `brain.service` is active (the brain writes these rows and
would write between this read and this write). IDEMPOTENT: a second dry run
after the apply shows `to_write: 0`.

USAGE
    tools/catch_up_943d_standing.py [--db PATH] [--row goals]
    tools/catch_up_943d_standing.py --apply [--db PATH] [--row goals]
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

DB = Path.home() / ".local/share/hexapod/hexapod.db"
BRAIN_UNIT = "brain.service"


def brain_active() -> str:
    got = subprocess.run(["systemctl", "--user", "is-active", BRAIN_UNIT],
                         capture_output=True, text=True, timeout=10, check=False)
    return (got.stdout or "").strip() or "unknown"


def rows() -> dict[str, tuple[str, str, Callable[[Any], dict[str, Any]], str, str]]:
    """Each split row: `(whole key, standing key, standing_row, writer, the
    items' list name)`."""
    from mind import asked, goals, taste

    return {
        "taste": (taste.STATE, taste.STANDING_STATE, taste.standing_row, taste.WRITER,
                  "targets"),
        "goals": (goals.STATE, goals.STANDING_STATE, goals.standing_row, goals.WRITER,
                  goals.ITEMS_MEMBER),
        "asked": (asked.STATE, asked.STANDING_STATE, asked.standing_row, asked.WRITER,
                  asked.ITEMS),
    }


def _count(row: Any, member: str) -> int:
    got = row.get(member) if isinstance(row, dict) else None
    return len(got) if isinstance(got, (list, dict)) else 0


def plan(store: Any, names: list[str]) -> dict[str, Any]:
    """Each named row's standing row as it should be, beside the one held."""
    from mind.common import read_state

    out: dict[str, Any] = {"writes": []}
    table = rows()
    for name in names:
        whole_key, standing_key, standing_row, writer, member = table[name]
        whole = read_state(store, whole_key)
        held = read_state(store, standing_key)
        got: dict[str, Any] = {"whole": whole is not None, "held": held is not None}
        if not isinstance(whole, dict):
            out[name] = {**got, "to_write": False}
            continue
        want = standing_row(whole)
        got.update(whole_bytes=len(json.dumps(whole, ensure_ascii=False)),
                   standing_bytes=len(json.dumps(want, ensure_ascii=False)),
                   whole_items=_count(whole, member), standing_items=_count(want, member),
                   differing=held is not None and held != want)
        got["to_write"] = held != want
        if got["to_write"]:
            out["writes"].append((standing_key, want, writer))
        out[name] = got
    return out


def run(db: str, *, apply: bool, names: list[str] | None = None,
        active: Any = brain_active) -> dict[str, Any]:
    from brain.store import Store

    from mind import common

    names = list(names or rows())
    if not apply:
        with Store.open_read_only(db) as store:
            got = plan(store, names)
    else:
        word = active()
        if word not in ("inactive", "failed"):
            raise SystemExit(f"refused: {BRAIN_UNIT} is {word!r}; stop the brain first: it "
                             "writes these rows and would write over this")
        with Store.open(db) as store:
            got = plan(store, names)
            got["written"] = sum(
                1 for key, row, writer in got["writes"]
                if common.write_state(store, key, row, writer=writer))
    writes = got.pop("writes")
    return {"dry_run": not apply, **got, "to_write": len(writes)}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    ap.add_argument("--db", default=str(DB))
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--row", action="append", choices=sorted(rows()),
                    help="one split row (repeatable); every row when left out")
    args = ap.parse_args(argv)
    print(json.dumps(run(args.db, apply=args.apply, names=args.row), indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
