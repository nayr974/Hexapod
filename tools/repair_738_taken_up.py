#!/usr/bin/env python3
"""Brief 738 (4): the take-ups that were no take-up, read again by 738's rule.

personality.md 3 and 8 (what the mind learns from how he took a line).
737's audit: `social.own_line.taken_up` fired for 13 lines he denied and 9 he
never answered (22 of the week's 53 flags, by the audit's reading). 738 reads
his first turn after the line for what it was (`own_line.outcome_of`); this
tool applies that rule, as code can, to every flag that stands.

WHAT IT READS: every `social.own_line.taken_up` row (source `social`) from
the min ledger id whose ts is at `--since` (default: the first such row).
For each, the line (`line_turn`) and his turn (`turn`) from `turns`:
* UNANSWERED: his turn came after the reply window (`cooling.WINDOW_S`), or
  it only wakes the robot ("Robot.": `own_line.only_wakes`);
* DENIED: his words refuse the line (`cooling.reading` REFUSED), or a
  curiosity row holds his premise denial on that turn
  (`worth.DENIED_FIELD`'s `turn`);
* TOLD: his hearing of a confession; else the flag stands.
A denial code cannot see in the words ("Which black case.", "Who's Orion?")
is the audit's reading and stays a take-up here.

WHAT THE FLAG MOVED, AND WHAT IS CORRECTED: the take-up's one learned value
is `reach_out.answered` (the line's part of the gate's reach-out pressure
halves every `SAID_ANSWERED_HL_S` instead of `SAID_HL_S`); a line leaves the
row when its part is under `SAID_PRUNE`. A wrong flag's stamp still in the
row is unstamped (`reach_out.unanswered`); one already pruned has decayed
out, and the dry run counts both. No kind standing (`mind.ask_worth`) and no
taste (`mind.spent`, which reads the agenda family's take-up) ever read this
flag, so there is nothing there to correct; the denial's count against a
kind is 738's from here on.

DRY RUN IS THE DEFAULT and opens the store read-only: counts
`[denied, unanswered, told, stamps to unstamp]`, the decayed-out count and
every row. `--apply --expect D,U,T,S` re-reads, refuses unless all four
equal the dry run's, writes ONE ledger row (`social.own_line.repair_738`,
source `social`) naming each reclassified flag, then the unstampings, and
the kept line's own row when it is one. NOTHING IS DELETED.

USAGE
    tools/repair_738_taken_up.py [--db PATH] [--since ISO] [--apply --expect D,U,T,S]
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path
from typing import Any

DB = Path.home() / ".local/share/hexapod/hexapod.db"
EVENT = "social.own_line.repair_738"
WRITER = "tools.repair_738_taken_up"
SOURCE = "social"
TAKEN_UP = "social.own_line.taken_up"
SINCE = "2026-11-01T00:00:00"


def _iso(wall: float) -> str:
    import datetime as _dt
    return (_dt.datetime.fromtimestamp(wall, _dt.UTC).isoformat(timespec="milliseconds")
            .replace("+00:00", "Z"))


def _turn(store: Any, ident: Any) -> dict[str, Any] | None:
    if not isinstance(ident, int) or isinstance(ident, bool):
        return None
    got = store.query("turns", where={"id": ident}, limit=1)
    return dict(got[0]) if got else None


def premise_denials(store: Any) -> set[int]:
    """The turns of his a curiosity row holds as its premise denial."""
    from mind import residents, worth

    out: set[int] = set()
    for _key, row in [*residents.read_curiosities(store),
                      *residents.read_resolved_curiosities(store)]:
        mark = row.get(worth.DENIED_FIELD)
        if isinstance(mark, dict) and isinstance(mark.get("turn"), int):
            out.add(int(mark["turn"]))
    return out


def repaired(store: Any) -> set[int]:
    """The flags (their ledger ids) an earlier repair row named."""
    out: set[int] = set()
    for r in store.query("ledger", where={"source": SOURCE, "event": EVENT}, order="id"):
        body = r.get("json")
        if not isinstance(body, dict) or body.get("event") != EVENT:
            continue
        for pairs in (body.get("flags") or {}).values():
            for pair in pairs or ():
                if isinstance(pair, list) and pair and isinstance(pair[0], int):
                    out.add(int(pair[0]))
    return out


def plan(store: Any, since: str = SINCE) -> dict[str, Any]:
    from brain.social import own_line
    from mind.common import epoch

    from mind import cooling, reach_out

    first = store.query("ledger", where={"ts": {">=": since}}, order="id", limit=1)
    low = int(first[0]["id"]) if first else 0
    flags = [r for r in store.query("ledger", where={"source": SOURCE, "id": {">=": low},
                                                     "event": TAKEN_UP}, order="id")
             if isinstance(r.get("json"), dict) and r["json"].get("event") == TAKEN_UP]
    #: BRIEF 763 (9): a flag an earlier repair row named is not offered again.
    done = repaired(store)
    flags = [r for r in flags if int(r["id"]) not in done]
    denials = premise_denials(store)
    held = (store.get("state", reach_out.STATE) or {}).get("json") or {}
    lines = held.get("lines") or []
    out: dict[str, list[dict[str, Any]]] = {"denied": [], "unanswered": [], "told": []}
    stamps, decayed, unread, stands = [], 0, 0, 0
    for r in flags:
        body = r["json"]
        line, his = _turn(store, body.get("line_turn")), _turn(store, body.get("turn"))
        if his is None or line is None:
            unread += 1
            continue
        gap = (epoch(his.get("ts")) or 0.0) - (epoch(line.get("ts")) or 0.0)
        if gap > cooling.WINDOW_S or own_line.only_wakes(his.get("text")):
            outcome = "unanswered"
        elif int(his["id"]) in denials:
            outcome = "denied"
        else:
            read = cooling.reading(his.get("text"), line.get("text"), heard=False)
            outcome = ("denied" if read == cooling.READ_REFUSED else
                       "told" if read == cooling.READ_TOLD else "")
        if not outcome:
            stands += 1
            continue
        item = {"ledger": r["id"], "line_turn": line["id"], "turn": his["id"],
                "gap_s": round(gap, 1), "words": str(his.get("text") or "")[:120],
                "agenda": body.get("agenda"), "at": body.get("at")}
        out[outcome].append(item)
        if body.get("said_answered"):
            match = [ln for ln in lines if ln.get("ref") == body.get("agenda")
                     and isinstance(ln.get("answered_at"), (int, float))
                     and abs(float(ln["answered_at"]) - float(body.get("at") or 0)) < 0.01]
            if match:
                stamps.append(item)
            else:
                decayed += 1
    counts = [len(out["denied"]), len(out["unanswered"]), len(out["told"]), len(stamps)]
    return {"since": since, "flags": len(flags), "stands": stands, "unread": unread,
            "counts": counts, "said_answered_decayed_out": decayed,
            "reach_out_lines_now": len(lines), **out, "stamps": stamps}


def apply(store: Any, *, since: str = SINCE, expect: tuple[int, int, int, int] | None = None,
          dry: dict[str, Any] | None = None, now: float | None = None) -> dict[str, Any]:
    from brain.social import own_line

    from mind import reach_out

    now = time.time() if now is None else float(now)
    p = plan(store, since)
    if dry is not None and p["counts"] != list(dry["counts"]):
        raise SystemExit(f"refused: the store now gives {p['counts']}, the dry run read "
                         f"{list(dry['counts'])}")
    if expect is not None and p["counts"] != list(expect):
        raise SystemExit(f"refused: the store gives {p['counts']}, --expect said "
                         f"{list(expect)}")
    if not any(p["counts"][:3]):
        return {"written": False, **p}
    by = store.append("ledger", {"source": SOURCE, "json": {
        "event": EVENT, "brief": "738", "at": round(now, 3), "ts": _iso(now),
        "counts": p["counts"], "decayed_out": p["said_answered_decayed_out"],
        "flags": {k: [[i["ledger"], i["turn"]] for i in p[k]]
                  for k in ("denied", "unanswered", "told")},
        "why": "taken up means taken up (738 (4)): no reply, a denial or his hearing "
               "of a confession is no take-up"}}, writer=WRITER)
    unstamped = sum(1 for s in p["stamps"]
                    if reach_out.unanswered(store, ref=str(s["agenda"]), at=float(s["at"]),
                                            now=now))
    row = own_line.read(store)
    kept = False
    for outcome in ("denied", "unanswered", "told"):
        for item in p[outcome]:
            if row and row.get("turn_id") == item["line_turn"] \
                    and row.get("taken_up_at") is not None:
                row.update(taken_up_at=None, outcome=outcome, outcome_turn=item["turn"],
                           repaired_by={"ledger": by, "by": WRITER})
                store.set("state", own_line.STATE_KEY, {"json": row}, writer=WRITER)
                kept = True
    return {"written": True, "ledger": by, "unstamped": unstamped, "kept_row": kept, **p}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    ap.add_argument("--db", default=str(DB))
    ap.add_argument("--since", default=SINCE)
    ap.add_argument("--apply", action="store_true", help="write (default: dry run)")
    ap.add_argument("--expect", default=None, help="D,U,T,S from the dry run; to apply")
    args = ap.parse_args(argv)
    from brain.store import Store

    with Store.open_read_only(args.db) as store:
        dry = plan(store, args.since)
    if not args.apply:
        print(json.dumps({"dry_run": True, **dry}, indent=1, ensure_ascii=False, default=str))
        return 0
    if not args.expect:
        print("refused: --apply needs --expect D,U,T,S from the dry run", file=sys.stderr)
        return 2
    d, u, t, s = (int(x) for x in args.expect.split(","))
    with Store.open(args.db) as store:
        out = apply(store, since=args.since, expect=(d, u, t, s), dry=dry)
    print(json.dumps({"dry_run": False, **out}, indent=1, ensure_ascii=False, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())
