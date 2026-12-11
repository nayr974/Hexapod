#!/usr/bin/env python3
"""Brief 942 (rider): the catch-up for the link sides left out of step by
935a's one-sided `ground_gone` (the other page's side withdrawn with its
ground, this side still listed until the next link pass's `retract`): each
such side withdrawn now (`page_links.withdraw_stale_twins`, under
`interests.one_writer`), moved to `retracted_links` with the other side's
reason. Nothing deleted.

The default is a DRY RUN: the store opened READ-ONLY and the counts printed
(pages, link entries listed, stale sides). `--apply` writes them; it is
REFUSED while `brain.service` is active. IDEMPOTENT: a second dry run after
the apply shows `to_withdraw: 0`.

USAGE
    tools/catch_up_942_link_twins.py [--db PATH]
    tools/catch_up_942_link_twins.py --apply [--db PATH]
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

DB = Path.home() / ".local/share/hexapod/hexapod.db"
BRAIN_UNIT = "brain.service"


def brain_active() -> str:
    got = subprocess.run(["systemctl", "--user", "is-active", BRAIN_UNIT],
                         capture_output=True, text=True, timeout=10, check=False)
    return (got.stdout or "").strip() or "unknown"


def plan(store: Any) -> dict[str, Any]:
    from mind import page_links, pages

    held = {str(p["id"]): p for p in pages.all_pages(store)}
    return {"pages": len(held),
            "link_entries": sum(len(p.get("links") or ()) for p in held.values()),
            "stale": page_links.stale_twins(held)}


def run(db: str, *, apply: bool, active: Any = brain_active,
        now: float | None = None) -> dict[str, Any]:
    from brain.store import Store

    from mind import page_links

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
            got["withdrawn"] = page_links.withdraw_stale_twins(
                store, now=time.time() if now is None else now)
    stale = got.pop("stale")
    return {"dry_run": not apply, **got, "to_withdraw": len(stale)}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    ap.add_argument("--db", default=str(DB))
    ap.add_argument("--apply", action="store_true")
    args = ap.parse_args(argv)
    print(json.dumps(run(args.db, apply=args.apply), indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
