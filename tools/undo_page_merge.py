#!/usr/bin/env python3
"""Brief 964 (c): undo one page merge as a RECORDED ACT, no model call.

    tools/undo_page_merge.py FOLDED KEPT [--db PATH]
        DRY RUN (read-only, `Store.open_read_only`): the refs that would go
        back from KEPT to FOLDED (`page_same.undo_plan`: what the merges of
        the pair moved, and what was filed on KEPT under FOLDED's own name
        since), the refs that stay (FOLDED's card ruled them out), and the
        count to pass as `--expect`.

    tools/undo_page_merge.py FOLDED KEPT --apply --expect N [--db PATH]
        The undo (`page_same.unmerge` with that plan): refused with nothing
        written unless the plan's count is N. ONE `page.unmerged` row; each
        ref is filed on FOLDED when it is not there, then unfiled from KEPT
        (no ref left on both by this act); nothing is deleted; both cards
        are queued; the pair is held apart for good (only his word re-opens
        it: `page_same.UNDONE`).

    tools/undo_page_merge.py --all-standing [--db PATH]
        Read-only: for every standing merge (a page whose `merged_into` is
        set), FOLDED -> KEPT by name with the counts an undo would move.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path
from typing import Any

DB = Path.home() / ".local/share/hexapod/hexapod.db"


def summary(plan: dict[str, Any]) -> dict[str, Any]:
    """One line of a plan: names, ids, counts, and the refused reason. Pure."""
    out = {k: plan.get(k) for k in ("folded", "kept", "folded_name", "kept_name", "row_id",
                                    "merges", "moved", "since")}
    out["back"] = len(plan.get("back") or ())
    out["stays"] = len(plan.get("stays") or ())
    if plan.get("refused"):
        out["refused"] = plan["refused"]
    return {k: v for k, v in out.items() if v is not None}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n", 1)[0])
    ap.add_argument("folded", nargs="?", default="")
    ap.add_argument("kept", nargs="?", default="")
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--expect", type=int, default=None)
    ap.add_argument("--all-standing", action="store_true")
    ap.add_argument("--db", default=str(DB))
    args = ap.parse_args(argv)
    from brain.store import Store

    from mind import page_same

    if args.all_standing:
        if args.apply or args.folded:
            ap.error("--all-standing is a dry run of every standing merge; it takes no pair")
        with Store.open_read_only(args.db) as store:
            plans = page_same.standing_merges(store)
        for plan in plans:
            s = summary(plan)
            print(f"{s.get('folded_name', s['folded'])} ({s['folded']}) -> "
                  f"{s.get('kept_name', s['kept'])} ({s['kept']}): back {s['back']} "
                  f"(moved {s.get('moved', 0)}, since {s.get('since', 0)}), "
                  f"stays {s['stays']}" + (f"  REFUSED: {s['refused']}" if "refused" in s else ""))
        print(json.dumps({"standing": len(plans),
                          "back": sum(len(p.get("back") or ()) for p in plans)}))
        return 0
    if not (args.folded and args.kept):
        ap.error("FOLDED and KEPT are required (or --all-standing)")
    if not args.apply:
        with Store.open_read_only(args.db) as store:
            plan = page_same.undo_plan(store, args.folded, args.kept)
        print(json.dumps({**summary(plan), "back_refs": plan.get("back") or [],
                          "stays_refs": plan.get("stays") or []}, ensure_ascii=False))
        if plan.get("refused"):
            return 1
        print(f"apply with: --apply --expect {len(plan['back'])}", file=sys.stderr)
        return 0
    if args.expect is None:
        ap.error("--apply needs --expect N, the count the dry run printed")
    with Store.open(args.db) as store:
        plan = page_same.undo_plan(store, args.folded, args.kept)
        if plan.get("refused"):
            print(json.dumps(summary(plan)))
            return 1
        if len(plan["back"]) != args.expect:
            print(json.dumps({"refused": f"live count {len(plan['back'])} is not the "
                                         f"expected {args.expect}; nothing written"}))
            return 1
        done = page_same.unmerge(store, plan["row_id"], now=time.time(), back=plan["back"],
                                 expect=args.expect)
    print(json.dumps(done))
    return 0 if done.get("unmerged") is not None else 1


if __name__ == "__main__":
    sys.exit(main())
