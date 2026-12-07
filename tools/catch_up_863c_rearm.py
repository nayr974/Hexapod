#!/usr/bin/env python3
"""Brief 863c (3): re-arm the pages a position pass spent under the old filter.

personality.md section 7, audit row 7.2; decision 372. Until 863c, step 1's
`source_rows` dropped every row whose text named him before counting hosts,
while `want` counted them, so a page armed that step 1 could not form: at
04:54:57Z 12-07 the want armed on the hard-manager page (4 hosts) and the pass
marked it tried, "its sources rest on fewer than two hosts", hosts []. A tried
mark is wanted again only when a host it has not seen arrives, so such a page
would never be weighed again under the fixed rule. This tool clears those
marks, once.

THE PAGES: every page whose CURRENT `position_tried` mark was written by a
pass that found fewer than two hosts (`why == position.WHY_ONE_HOST`) at or
after 863 published (`SINCE`, 2026-12-07T04:53:40Z, by the mark's own `ts`).

--dry (the default): lists them, each with the hosts its mark holds and the
    hosts the shared rule (`position.source_hosts`) counts now, and the
    page count `position.eligible` gives over the whole store. The store is
    opened READ-ONLY; nothing is written.

--apply --expect N: REFUSED while `brain.service` is active (`systemctl
    --user is-active`: the brain holds the page rows and its want) and
    REFUSED unless exactly N pages are found. Each page is re-armed by
    `position.rearm`: its mark cleared through the store (set to None) and ONE
    `page.position` ledger row, `what: "rearmed"`, saying why and holding the
    mark it cleared. No row is deleted.

USAGE
    tools/catch_up_863c_rearm.py [--dry] [--db PATH]
    tools/catch_up_863c_rearm.py --apply --expect N [--db PATH]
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
BY = "catch_up_863c"
#: 863 published (f925b0d25's restart).
SINCE_ISO = "2026-12-07T04:53:40Z"
WHY = ("863c: step 1 dropped the rows naming him before counting hosts, so a page "
       "the want armed could not form; the want and step 1 now count the same "
       "sources (decision 372)")


def since_epoch(text: str = SINCE_ISO) -> float:
    from mind.common import epoch

    got = epoch(text)
    if got is None:
        raise SystemExit(f"refused: {text!r} is not a time")
    return float(got)


def spent(store: Any, since: float) -> list[dict[str, Any]]:
    """The pages to re-arm (see the module doc), by id, each `{page, name,
    tried_ts, tried_hosts, hosts_now}`. Reads only."""
    from mind.common import epoch

    from mind import pages
    from mind import position as P

    legacy = P.legacy_hosts(store)
    out = []
    for page in pages.all_pages(store):
        tried = page.get(P.TRIED_FIELD)
        if not isinstance(tried, Mapping) or tried.get("why") != P.WHY_ONE_HOST:
            continue
        at = epoch(tried.get("ts"))
        if at is None or at < since or page.get("merged_into") or page.get("forgotten"):
            continue
        out.append({"page": str(page.get("id") or ""), "name": page.get("name"),
                    "tried_ts": tried.get("ts"), "tried_hosts": list(tried.get("hosts") or ()),
                    "hosts_now": P.source_hosts(page, legacy)})
    return out


def eligible_count(store: Any) -> int:
    """How many pages `position.eligible` (the want's rule, on the shared
    `source_hosts`) would want now. Reads only."""
    from mind import pages
    from mind import position as P

    legacy = P.legacy_hosts(store)
    return sum(1 for page in pages.all_pages(store) if P.eligible(page, legacy))


def dry(db: str, *, since: float) -> dict[str, Any]:
    from brain.store import Store

    with Store.open_read_only(db) as store:
        return {"since": SINCE_ISO, "pages": spent(store, since),
                "eligible_now": eligible_count(store)}


def brain_active() -> str:
    """`systemctl --user is-active brain.service`'s word."""
    got = subprocess.run(["systemctl", "--user", "is-active", BRAIN_UNIT],
                         capture_output=True, text=True, timeout=10, check=False)
    return (got.stdout or "").strip() or "unknown"


def rearm_all(store: Any, *, expect: int, since: float, now: float) -> dict[str, Any]:
    """Re-arm every page `spent` finds, REFUSED unless there are exactly
    `expect`. Returns the ids re-armed."""
    from mind import position as P

    found = spent(store, since)
    if len(found) != expect:
        raise SystemExit(f"refused: {len(found)} pages found, --expect {expect}")
    done = [row["page"] for row in found
            if P.rearm(store, row["page"], now=now, why=WHY, by=BY)]
    if len(done) != expect:
        raise SystemExit(f"stopped: {len(done)} of {expect} re-armed: {done}")
    return {"rearmed": done}


def apply(db: str, *, expect: int, since: float, now: float) -> dict[str, Any]:
    from brain.store import Store

    word = brain_active()
    if word not in ("inactive", "failed"):
        raise SystemExit(f"refused: {BRAIN_UNIT} is {word!r}; stop the brain first: it "
                         "holds the page rows and the want")
    with Store.open(db) as store:
        return rearm_all(store, expect=expect, since=since, now=now)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument("--dry", action="store_true", help="list only (the default)")
    mode.add_argument("--apply", action="store_true")
    ap.add_argument("--expect", type=int, default=None)
    ap.add_argument("--db", default=str(DB))
    args = ap.parse_args(argv)
    since = since_epoch()
    if args.apply:
        if args.expect is None:
            ap.error("--apply needs --expect N (the dry run's page count)")
        out = apply(args.db, expect=args.expect, since=since, now=time.time())
    else:
        out = dry(args.db, since=since)
    print(json.dumps(out, indent=2, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())
