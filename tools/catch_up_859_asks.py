#!/usr/bin/env python3
"""Brief 859: his asks to think something over, caught up over past turns.

personality.md 4 and 3.4. The backstop (`mind.asked.backstop`, the mind
loop's residents tick) reads his turns after their reply from its cursor on,
and seeds that cursor at his newest turn on first sight, so an ask made
before it ran -- or during an outage -- is never judged by it. This tool runs
THE SAME JUDGEMENT (`mind.asked.plan_turns`, `apply_plan`) over his turns in
a window: each long-tail ask (`asked.is_ask`) whose run kept no item gets
one, citing the turn; a bare "just think it over" joins the open item of
the same exchange. The live cursor is not moved.

DRY RUN IS THE DEFAULT and opens the store read-only (`Store.open_read_only`):
it prints each ask it would keep (opened or joined) with the turn, its time
and his words, and N, the items it would open. `--apply --expect N` plans
again on the writable store and refuses unless N matches.

USAGE
    tools/catch_up_859_asks.py --since ISO [--until ISO] [--session reachy]
                               [--db PATH] [--json] [--apply --expect N]
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path
from typing import Any

DB = Path.home() / ".local/share/hexapod/hexapod.db"
SCAN = 5000


def his_turns(store: Any, *, since: str, until: str | None, session: str) -> list[dict]:
    """The session's `user` turns in [since, until], oldest first (the plan
    keeps only his words: `common.is_his_words`)."""
    ts: dict[str, Any] = {">=": since}
    if until:
        ts["<="] = until
    return [dict(r) for r in store.query(
        "turns", where={"session_id": session, "role": "user", "ts": ts},
        order="id asc", limit=SCAN)]


def plan(store: Any, *, since: str, until: str | None, session: str,
         now: float) -> dict[str, Any]:
    from mind import asked

    state = asked.copy_state(store)
    rows = his_turns(store, since=since, until=until, session=session)
    actions, last = asked.plan_turns(store, state, rows, now=now)
    return {"turns": len(rows), "last_judged": last, "actions": actions,
            "opened": sum(1 for a in actions if a["outcome"] == "opened"),
            "joined": sum(1 for a in actions if a["outcome"] == "joined")}


def words(dry: dict[str, Any]) -> str:
    out = [f"his turns judged: {dry['turns']}"]
    for a in dry["actions"]:
        out.append(f"  {a['outcome']:7} asked.{a['id']}  turn {a['turn']} at {a['at']}: "
                   f"{a['kw']['what']!r}")
    out.append(f"N (items opened) = {dry['opened']}; joined = {dry['joined']}")
    return "\n".join(out)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    ap.add_argument("--db", default=str(DB))
    ap.add_argument("--since", required=True, help="ISO stamp, e.g. 2026-12-06T19:29:00Z")
    ap.add_argument("--until", default=None, help="ISO stamp (default: now)")
    ap.add_argument("--session", default="reachy")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--apply", action="store_true", help="write (default: dry run)")
    ap.add_argument("--expect", default=None, help="N, the dry run's count; required to apply")
    args = ap.parse_args(argv)
    from brain.store import Store

    now = time.time()
    with Store.open_read_only(args.db) as store:
        dry = plan(store, since=args.since, until=args.until, session=args.session, now=now)
    if not args.apply:
        shown = {k: v for k, v in dry.items() if k != "actions"}
        shown["actions"] = [{k: v for k, v in a.items() if k != "kw"} for a in dry["actions"]]
        print(json.dumps({"dry_run": True, **shown}, indent=1, ensure_ascii=False)
              if args.json else words(dry))
        return 0
    if args.expect is None:
        print("refused: --apply needs --expect N from the dry run", file=sys.stderr)
        return 2
    from mind import asked

    with Store.open(args.db) as store:
        again = plan(store, since=args.since, until=args.until, session=args.session, now=now)
        if again["opened"] != int(args.expect):
            print(f"refused: the plan opens {again['opened']}, not --expect {args.expect}",
                  file=sys.stderr)
            return 3
        wrote = asked.apply_plan(store, again["actions"])
    print(json.dumps({"dry_run": False, "opened": again["opened"], "joined": again["joined"],
                      "written": wrote is not None,
                      "items": [a["id"] for a in again["actions"]]}, indent=1))
    return 0 if (wrote is not None or not again["actions"]) else 4


if __name__ == "__main__":
    sys.exit(main())
