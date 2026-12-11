#!/usr/bin/env python3
"""Brief 941 (decision 393, the page split): the catch-up that builds each
page's INDEX row (`mind.page_index.<id>`, `mind.pages.index_row`) for the
pages written before the page's one writer (`pages.save_page`) kept it.

The turn-side readers (`brain.tools.memory.his_subject_cards`,
`brain.context.findings._page_index`) read the index rows only, so a page
with no index row is not seen on the turn until its next save or this run.
Nothing is deleted and no page row is written: only index rows.

The default is a DRY RUN: the store opened READ-ONLY (`Store.open_read_only`)
and the counts printed: pages, index rows held, missing, differing from the
page as it stands, dead marks, and the bytes of the page rows against the
index rows. `--apply` writes every missing or differing index row; it is
REFUSED while `brain.service` is active (the brain is the page's writer and
would write between this read and this write). IDEMPOTENT: a second dry run
after the apply shows `to_write: 0`.

USAGE
    tools/catch_up_941_page_index.py [--db PATH]
    tools/catch_up_941_page_index.py --apply [--db PATH]
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

DB = Path.home() / ".local/share/hexapod/hexapod.db"
BRAIN_UNIT = "brain.service"


def brain_active() -> str:
    got = subprocess.run(["systemctl", "--user", "is-active", BRAIN_UNIT],
                         capture_output=True, text=True, timeout=10, check=False)
    return (got.stdout or "").strip() or "unknown"


def plan(store: Any) -> dict[str, Any]:
    """Each page's index row as it should be, beside the one held."""
    from mind import pages

    held = {str(r.get("id") or ""): r for r in pages.page_index(store)}
    page_rows = pages.all_pages(store)
    out: dict[str, Any] = {"pages": len(page_rows), "index_held": len(held), "missing": 0,
                           "differing": 0, "dead": 0, "page_bytes": 0, "index_bytes": 0,
                           "writes": []}
    for page in page_rows:
        want = pages.index_row(page)
        pid = str(page["id"])
        out["page_bytes"] += len(json.dumps(page, ensure_ascii=False))
        out["index_bytes"] += len(json.dumps(want, ensure_ascii=False))
        if want.get("merged_into") or want.get("forgotten"):
            out["dead"] += 1
        have = held.get(pid)
        if have is None:
            out["missing"] += 1
        elif have != want:
            out["differing"] += 1
        else:
            continue
        out["writes"].append((pid, want))
    return out


def run(db: str, *, apply: bool, active: Any = brain_active) -> dict[str, Any]:
    from brain.store import Store

    from mind import common, pages

    if not apply:
        with Store.open_read_only(db) as store:
            got = plan(store)
    else:
        word = active()
        if word not in ("inactive", "failed"):
            raise SystemExit(f"refused: {BRAIN_UNIT} is {word!r}; stop the brain first: it "
                             "is the pages' writer and would write over this")
        with Store.open(db) as store:
            got = plan(store)
            got["written"] = sum(
                1 for pid, row in got["writes"]
                if common.write_state(store, pages.index_key(pid), row, writer=pages.WRITER))
    writes = got.pop("writes")
    return {"dry_run": not apply, **got, "to_write": len(writes)}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    ap.add_argument("--db", default=str(DB))
    ap.add_argument("--apply", action="store_true")
    args = ap.parse_args(argv)
    print(json.dumps(run(args.db, apply=args.apply), indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
