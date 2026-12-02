#!/usr/bin/env python3
"""Brief 738 (2): the realisations "settled by what he told me" that his words
did not address are marked, not reopened.

personality.md 4.3 and 8 ("A reflection cites something real"). 737's audit:
the 638c judge closed 254 realisations in a week as settled by his words, 21
on one turn (47724, "There's absolutely nothing in the log about that.") and
14 on another (44554, "Robot, you wouldn't ever take over, would you?"), and
the audit counted them as value. 738 settles a realisation only when his turn
shares a content word with it and the judgement's statement quotes that word
of his (`curiosity_answers.answers_it`, a conclusion); this tool applies that
rule to every close that stands.

WHAT IT OFFERS: every curiosity row resolved with `curiosity.SETTLED_WHY`,
not marked yet. Its judgement is its `curiosity.answered` ledger row (the
same turn, the key among `settled`); the statement that row kept for it, if
any (725c onward; before 725c no statement was asked for). The row is
offered when the 738 rule refuses it: his words (the row's `answer`) a
question or request (725c (i)), no statement, or `answers_it` refusing it.

MARK, NOT REOPEN (the brief asks which, and why): each offered row keeps its
status and gains `curiosity.SETTLE_UNFOUNDED_FIELD` (when, by what, the
rule's reason), which takes it out of `answered_by_him`: it is no longer
counted as his answer or as value, and no longer cites his turn as its
ground. It is not reopened: a realisation is the robot's own conclusion, not
a question owed to him; most of them are past their shelf life (loom five
days, reverie two: `expires_at`), and one still inside it would go back on
the agenda as a third-person line (737's proposal 4, not built). The dry run
prints how many are still inside their shelf life, for that reading.

DRY RUN IS THE DEFAULT and opens the store read-only. `--apply --expect M`
re-reads, refuses unless the count equals the dry run's, writes ONE ledger
row (`curiosity.repair_738_settled`, source `memory`), then each mark by
`cas_row`. NOTHING IS DELETED; a second run offers nothing.

USAGE
    tools/repair_738_settled.py [--db PATH] [--apply --expect M]
"""

from __future__ import annotations

import argparse
import collections
import json
import sys
import time
from pathlib import Path
from typing import Any

DB = Path.home() / ".local/share/hexapod/hexapod.db"
EVENT = "curiosity.repair_738_settled"
WRITER = "tools.repair_738_settled"
LEDGER_SOURCE = "memory"
JUDGED_EVENT = "curiosity.answered"


def _iso(wall: float) -> str:
    import datetime as _dt
    return (_dt.datetime.fromtimestamp(wall, _dt.UTC).isoformat(timespec="milliseconds")
            .replace("+00:00", "Z"))


def settled_rows(store: Any) -> list[tuple[str, dict[str, Any]]]:
    from mind import curiosity, residents

    return [(k, r) for k, r in residents.read_resolved_curiosities(store)
            if str(r.get("resolved_why") or "") == curiosity.SETTLED_WHY
            and not r.get(curiosity.SETTLE_UNFOUNDED_FIELD)]


def judgements(store: Any, since: str) -> dict[tuple[int, str], str | None]:
    """(turn, key) -> the statement its judgement kept (None: none asked).
    The `curiosity.answered` rows from the min id whose ts is at `since`."""
    first = store.query("ledger", where={"ts": {">=": since}}, order="id", limit=1)
    low = int(first[0]["id"]) if first else 0
    out: dict[tuple[int, str], str | None] = {}
    rows = store.query("ledger", where={"source": LEDGER_SOURCE, "id": {">=": low},
                                        "event": JUDGED_EVENT}, order="id")
    for row in rows:
        body = row.get("json")
        if not isinstance(body, dict) or body.get("event") != JUDGED_EVENT:
            continue
        turn = body.get("turn")
        stated = body.get("statements") if isinstance(body.get("statements"), dict) else {}
        for key in body.get("settled") or ():
            if isinstance(turn, int):
                out[(turn, str(key))] = stated.get(key)
    return out


def plan(store: Any, *, now: float | None = None) -> dict[str, Any]:
    from brain.mind_loop import curiosity_answers as ca
    from mind.common import epoch

    now = time.time() if now is None else float(now)
    rows = settled_rows(store)
    stamps = [str(r.get("resolved_at") or "") for _k, r in rows if r.get("resolved_at")]
    since = min(stamps)[:19] if stamps else _iso(now)
    judged = judgements(store, since) if rows else {}
    offered, kept = [], []
    by_turn: collections.Counter[int] = collections.Counter()
    for key, row in rows:
        src = str(row.get("resolved_source") or "")
        turn = int(src.split(":", 1)[1]) if src.startswith("turn:") and src[5:].isdigit() else 0
        heard = str(row.get("answer") or "")
        question = str(row.get("question") or row.get("text") or "")
        statement = judged.get((turn, key))
        reading = ca.turn_asks(heard)
        if reading:
            why = f"his words are a {reading}"
        elif not statement:
            why = "no statement quoting his words (closed before 725c asked for one)"
        else:
            why = ca.answers_it(question, statement, heard, conclusion=True)
        item = {"key": key, "turn": turn, "heard": heard[:120], "question": question[:160],
                "statement": statement, "why": why}
        if why:
            expires = epoch(row.get("expires_at"))
            item["live_shelf"] = bool(expires is not None and expires > now)
            offered.append(item)
            by_turn[turn] += 1
        else:
            kept.append(item)
    return {"counts": [len(offered)], "kept": len(kept), "since": since,
            "inside_shelf_life": sum(1 for o in offered if o["live_shelf"]),
            "top_turns": by_turn.most_common(5),
            "by_why": collections.Counter(o["why"].split(":")[0] for o in offered),
            "offered": offered, "kept_rows": kept}


def apply(store: Any, *, expect: int | None = None, dry: dict[str, Any] | None = None,
          now: float | None = None) -> dict[str, Any]:
    from mind.common import cas_row

    from mind import curiosity

    now = time.time() if now is None else float(now)
    p = plan(store, now=now)
    if dry is not None and p["counts"] != list(dry["counts"]):
        raise SystemExit(f"refused: the store now gives {p['counts']}, the dry run read "
                         f"{list(dry['counts'])}")
    if expect is not None and p["counts"] != [int(expect)]:
        raise SystemExit(f"refused: the store gives {p['counts']}, --expect said {expect}")
    if not p["offered"]:
        return {"written": False, **p}
    by = store.append("ledger", {"source": LEDGER_SOURCE, "json": {
        "event": EVENT, "brief": "738", "at": round(now, 3), "ts": _iso(now),
        "counts": p["counts"], "keys": [o["key"] for o in p["offered"]],
        "why": "settled by words of his that did not address it (738 (2)); marked, "
               "not reopened"}}, writer=WRITER)
    done = 0
    for o in p["offered"]:
        mark = {"at": _iso(now), "by": WRITER, "ledger": by, "why": o["why"]}

        def change(row: dict[str, Any] | None, mark: dict[str, Any] = mark
                   ) -> dict[str, Any] | None:
            if row is None or row.get(curiosity.SETTLE_UNFOUNDED_FIELD) or str(
                    row.get("resolved_why") or "") != curiosity.SETTLED_WHY:
                return None
            return {**row, curiosity.SETTLE_UNFOUNDED_FIELD: mark}

        if cas_row(store, o["key"], change, writer=WRITER) is not None:
            done += 1
    return {"written": True, "ledger": by, "marked": done, **p}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    ap.add_argument("--db", default=str(DB))
    ap.add_argument("--apply", action="store_true", help="write (default: dry run)")
    ap.add_argument("--expect", default=None, help="M from the dry run; required to apply")
    ap.add_argument("--rows", action="store_true", help="print every offered row")
    args = ap.parse_args(argv)
    from brain.store import Store

    with Store.open_read_only(args.db) as store:
        dry = plan(store)
    if not args.rows:
        dry_out = {k: v for k, v in dry.items() if k not in ("offered", "kept_rows")}
    else:
        dry_out = dry
    if not args.apply:
        print(json.dumps({"dry_run": True, **dry_out}, indent=1, ensure_ascii=False,
                         default=str))
        return 0
    if not args.expect:
        print("refused: --apply needs --expect M from the dry run", file=sys.stderr)
        return 2
    with Store.open(args.db) as store:
        out = apply(store, expect=int(args.expect), dry=dry)
    out = {k: v for k, v in out.items() if k not in ("offered", "kept_rows")}
    print(json.dumps({"dry_run": False, **out}, indent=1, ensure_ascii=False, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())
