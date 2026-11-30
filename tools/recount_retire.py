#!/usr/bin/env python3
"""Brief 715 (8): retire the two false facts and the false curiosity of 11-30.

The live session, 11-30: an inner-life IDEA, "I asked you that one straight
and you gave me the name of the thing instead of an answer, and I think
that's the better of the two.", was stored as a curiosity's question
(`curiosity.i-asked-you-that-one-straight-and-you-g-4756bfac`), and at 22:24Z
a remark on it voiced a question never put to him. At 22:25:12Z two told
facts were filed pairing questions never asked aloud with his "There's
absolutely nothing in the log about that." as the answer. Each is RETIRED,
NOT DELETED, by the existing route with its reason:

* the facts by the single-fact route (`tools.memory._withdraw`, status
  `retracted`, its `why`; decision 205, 688's route);
* the curiosity by curiosity's own retirement (`mind.curiosity.retire`,
  `retracted_by` the ledger row this script writes first, `retracted_why`).

DRY RUN IS THE DEFAULT and opens the store read-only (`Store.open_read_only`):
it prints each row, its status and words now, the reason, and whether
`--apply` would act. `--apply` writes ONE ledger row `recount.retire` (source
`memory`) and then retires each. IDEMPOTENT: a fact already withdrawn and a
curiosity already stamped are left. NOTHING IS DELETED.

USAGE
    tools/recount_retire.py [--db PATH] [--apply]
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

DB = Path.home() / ".local/share/hexapod/hexapod.db"
EVENT = "recount.retire"
LEDGER_SOURCE = "memory"
WRITER = "tools.recount_retire"

FACTS = {
    "fact.do-your-head-wo-2a68a1b7.state.asked-do-your-head-wobbles-bother-you-o-b8425ab4":
        ("brief 715: filed as his answer to a question never asked aloud; his words "
         "\"There's absolutely nothing in the log about that.\" answered a remark that "
         "claimed it had been asked"),
    "fact.still-haven-t-a-6eb89e27.state.asked-still-haven-t-asked-whether-the-h-a7734e17":
        ("brief 715: an inner-life IDEA filed as asked, with \"There's absolutely nothing "
         "in the log about that.\" as his answer; the question was never put to him"),
}
CURIOSITIES = {
    "curiosity.i-asked-you-that-one-straight-and-you-g-4756bfac":
        ("brief 715: a first-person recount (an inner-life IDEA) stored as a question; "
         "at 22:24Z a remark on it voiced a question never asked"),
}


def _row(store, key: str) -> dict:
    got = store.get("state", key)
    body = got.get("json") if isinstance(got, dict) else None
    return body if isinstance(body, dict) else {}


def plan(store) -> list[dict]:
    """What `--apply` would do, written nowhere."""
    from mind.people import FACT_WITHDRAWN

    out = []
    for key, why in FACTS.items():
        body = _row(store, key)
        status = str(body.get("status") or "")
        out.append({"key": key, "kind": "fact", "exists": bool(body), "status": status,
                    "text": str(body.get("fact") or ""), "why": why,
                    "would_retire": bool(body) and status not in FACT_WITHDRAWN})
    for key, why in CURIOSITIES.items():
        body = _row(store, key)
        out.append({"key": key, "kind": "curiosity", "exists": bool(body),
                    "status": str(body.get("status") or ""),
                    "text": str(body.get("question") or ""), "why": why,
                    "would_retire": bool(body) and body.get("retracted_by") is None})
    return out


def apply(store, *, now: float | None = None) -> list[dict]:
    """One ledger row, then each retired by its own route."""
    from brain.tools.memory import FAMILY, _withdraw
    from mind.common import append_ledger, iso
    from mind.people import FACT_RETRACTED

    from mind import curiosity

    now = time.time() if now is None else now
    todo = [r for r in plan(store) if r["would_retire"]]
    by = append_ledger(store, LEDGER_SOURCE, {
        "event": EVENT, "at": iso(now), "brief": 715,
        "keys": [r["key"] for r in todo]}, writer=WRITER)
    done = []
    for r in todo:
        if r["kind"] == "fact":
            _withdraw(store, FAMILY, r["key"],
                      {"event": EVENT, "family": FAMILY, "run_id": None, "session_id": None},
                      status=FACT_RETRACTED, why=r["why"])
            done.append({"key": r["key"], "retired": True})
        else:
            ok = curiosity.retire(store, r["key"], now=now, by=int(by or 0), why=r["why"])
            done.append({"key": r["key"], "retired": bool(ok)})
    return done


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    ap.add_argument("--db", default=str(DB))
    ap.add_argument("--apply", action="store_true", help="write (default: dry run)")
    args = ap.parse_args(argv)
    from brain.store import Store

    if not args.apply:
        with Store.open_read_only(args.db) as store:
            rows = plan(store)
        print(json.dumps({"dry_run": True, "to_retire": sum(r["would_retire"] for r in rows),
                          "rows": rows}, indent=1, ensure_ascii=False))
        return 0
    with Store.open(args.db) as store:
        rows = apply(store)
    print(json.dumps({"dry_run": False, "retired": sum(r["retired"] for r in rows),
                      "rows": rows}, indent=1, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
