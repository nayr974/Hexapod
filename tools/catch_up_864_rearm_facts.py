#!/usr/bin/env python3
"""Brief 864 (rider 2): re-arm the three views formed on a question of fact.

personality.md section 7, audit row 7.2. Until 864 the FORM call's verdict
line called a subject "a fact, not a view" only when it was a SETTLED matter
of fact, so a question of fact the rows had not settled (what a thing is,
what happened, who or which) came back as a view. Planning named three such
pages (PAGES). Each is re-armed by `position.rearm_fact`: its position moved
to the page's `position_history` with why "a question of fact", the position
and any tried mark cleared, ONE `page.position` row (`what: "rearmed"`)
holding the position it moved. No row is deleted. The want then forms each
page again under the new verdict line.

--dry (the default): the store opened READ-ONLY; lists each page with the
    claim it holds. Nothing is written.

--apply --expect 3: REFUSED while `brain.service` is active (`systemctl
    --user is-active`: the brain holds the page rows and the want), and
    REFUSED unless exactly N of the pages hold a position.

USAGE
    tools/catch_up_864_rearm_facts.py [--dry] [--db PATH]
    tools/catch_up_864_rearm_facts.py --apply --expect 3 [--db PATH]
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from collections.abc import Mapping
from pathlib import Path
from typing import Any

DB = Path.home() / ".local/share/hexapod/hexapod.db"
BRAIN_UNIT = "brain.service"
BY = "catch_up_864_rearm_facts"
PAGES: tuple[str, ...] = ("gaming-boat", "desk-display",
                          "whether-the-hard-manager-line-he-struggled-with")


def found(store: Any, ids: tuple[str, ...] = PAGES) -> list[dict[str, Any]]:
    """The pages that hold a position: `[{page, claim, call, state}]`. Reads only."""
    from mind import pages
    from mind import position as P

    out = []
    for pid in ids:
        page = pages.load_page(store, pid)
        held = (page or {}).get(P.FIELD)
        if page is not None and not page.get("forgotten") and isinstance(held, Mapping):
            out.append({"page": pid, "claim": held.get("claim"), "call": held.get("call"),
                        "state": held.get("state")})
    return out


def brain_active() -> str:
    got = subprocess.run(["systemctl", "--user", "is-active", BRAIN_UNIT],
                         capture_output=True, text=True, timeout=10, check=False)
    return (got.stdout or "").strip() or "unknown"


def apply(db: str, *, expect: int, now: float) -> dict[str, Any]:
    word = brain_active()
    if word not in ("inactive", "failed"):
        raise SystemExit(f"refused: {BRAIN_UNIT} is {word!r}; stop the brain first: it "
                         "holds the page rows and the position want")
    from brain.store import Store

    from mind import position as P

    with Store.open(db) as store:
        todo = found(store)
        if len(todo) != int(expect):
            raise SystemExit(f"refused: {len(todo)} of the pages hold a position, not "
                             f"--expect {expect}")
        done = [t["page"] for t in todo if P.rearm_fact(store, t["page"], now=now, by=BY)]
    return {"dry_run": False, "found": len(todo), "rearmed": done}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    ap.add_argument("--db", default=str(DB))
    ap.add_argument("--dry", action="store_true", help="the default: list, write nothing")
    ap.add_argument("--apply", action="store_true", help="re-arm them")
    ap.add_argument("--expect", default=None, help="N, the dry run's count; required")
    args = ap.parse_args(argv)
    if args.apply:
        if args.dry or args.expect is None:
            print("refused: --apply needs --expect N and no --dry", file=sys.stderr)
            return 2
        print(json.dumps(apply(args.db, expect=int(args.expect), now=time.time())))
        return 0
    from brain.store import Store

    with Store.open_read_only(args.db) as store:
        todo = found(store)
    for t in todo:
        print(f"{t['page']}: {t['state']} {t['call']}: {str(t['claim'])[:140]}")
    print(f"{len(todo)} of {len(PAGES)} hold a position; apply (brain stopped): "
          f"--apply --expect {len(todo)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
