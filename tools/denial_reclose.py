#!/usr/bin/env python3
"""Brief 688: re-close the questions his refusal was stored as answering.

654 taught `cooling.declined` that "I don't know what you're talking about"
is not an answer, and its one-time start pass (`brain.mind_loop.cut_lines`,
`STATE` mind.cut_lines, `done` once on 2026-11-27T01:17Z) re-closed the six
curiosities a denial had resolved. 688 widens the same rule to a reply that
calls the question nonsense or vague, asks what the robot is talking about,
or tells it to look for itself. Two rows resolved after 654's pass by such a
reply (2026-11-27T21:59Z "Now you're talking nonsense, Regina.", turn 44755;
22:19Z "That's a pretty vague question, Rijit.", turn 44771) are still read as
his answers, each with a told fact written as his words, and 654's pass will
not run again.

THIS IS 654'S ROUTE, NOT A NEW ONE. The population is `cut_lines.denials`
(a curiosity resolved by his turn on the asked route whose answer
`cooling.declined` now refuses), and each is repaired by
`cut_lines.repair_denial`: re-closed as not his to answer (`curiosity.decline`:
still `resolved`, its answer kept as `answer_was`, `not_his` its mark) and the
one told fact that resolve wrote withdrawn by the single-fact route
(`tools.memory._withdraw`, marked `retracted`; decision 205).

DRY RUN IS THE DEFAULT and opens the store read-only (`Store.open_read_only`).
`--apply` writes, one ledger row `curiosity.denial_reclose` with the counts.
IDEMPOTENT: a row already closed as not his is outside the population, and a
fact already withdrawn is left. NOTHING IS DELETED.

USAGE
    tools/denial_reclose.py [--db PATH] [--apply]
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

DB = Path.home() / ".local/share/hexapod/hexapod.db"
EVENT = "curiosity.denial_reclose"


def plan(store) -> list[dict]:
    """What `--apply` would do, written nowhere: each row, his words, the
    turn, and the told fact it would withdraw ("" when none stands)."""
    from brain.mind_loop import cut_lines
    from mind.people import FACT_WITHDRAWN

    out = []
    for key, row in cut_lines.denials(store):
        fact = cut_lines.told_key(row)
        got = store.get("state", fact)
        body = got.get("json") if isinstance(got, dict) else None
        live = (isinstance(body, dict) and str(body.get("curiosity") or "") == key
                and str(body.get("told_in") or "") == str(row.get("resolved_source") or "")
                and str(body.get("status") or "") not in FACT_WITHDRAWN)
        out.append({"key": key, "turn": str(row.get("resolved_source") or ""),
                    "answer": str(row.get("answer") or ""),
                    "resolved_at": str(row.get("resolved_at") or ""),
                    "fact": fact if live else ""})
    return out


def apply(store, *, now: float | None = None) -> list[dict]:
    """Re-close each by `cut_lines.repair_denial`; one ledger row."""
    from brain.mind_loop import cut_lines
    from mind.common import append_ledger, iso

    now = time.time() if now is None else now
    done = []
    for key, row in cut_lines.denials(store):
        fact = cut_lines.repair_denial(store, key, row, now=now)
        done.append({"key": key, "turn": str(row.get("resolved_source") or ""),
                     "fact": fact})
    append_ledger(store, cut_lines.LEDGER_SOURCE, {
        "event": EVENT, "at": iso(now), "brief": 688, "denials": len(done),
        "facts_withdrawn": sum(1 for d in done if d["fact"]),
        "keys": [d["key"] for d in done]}, writer=cut_lines.WRITER)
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
        print(json.dumps({"dry_run": True, "denials": len(rows),
                          "facts_to_withdraw": sum(1 for r in rows if r["fact"]),
                          "rows": rows}, indent=1, ensure_ascii=False))
        return 0
    with Store.open(args.db) as store:
        rows = apply(store)
    print(json.dumps({"dry_run": False, "denials": len(rows),
                      "facts_withdrawn": sum(1 for r in rows if r["fact"]),
                      "rows": rows}, indent=1, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
