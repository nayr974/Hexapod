#!/usr/bin/env python3
"""Brief 716: the head-wobble lines of 11-30 are closed as not his.

The live session, 11-30 22:24Z and 12-01 01:09Z: the robot raised its head
wobble twice (turns 47719 and 47769). His replies -- "When did you ask
that?", "Show me the line.", "There's absolutely nothing in the log about
that." (47724) and, to the confession, "That is true." (47770) -- were read
as answers: two questions closed with his rebuke as their answer, the
confession's own curiosity closed with his assent as its answer, and three
more questions on the same made-up premise left open, one of them on the
agenda. Each is put right by the EXISTING routes, with its 716 reason:

* NOT HIS (`mind.curiosity.decline`, brief 654's route: `status` resolved
  with no answer, `not_his` = `turn:<id>`, `resolved_why` NOT_HIS_WHY, no
  fact, never minted again): the three open questions, and the two closed
  with 47724 as their answer (decline re-closes a resolved row and keeps the
  old answer as `answer_was`).
* THEIR AGENDA ITEMS leave by the agenda's own route: `agenda.load` drops
  every item whose source record is resolved (`drop_closed_sources`, brief
  654 (4)), one `agenda.source_closed` row each, and saves.
* TOLD, NOT ANSWERED (6bd61f12, the confession's curiosity). There is no
  told route on a curiosity in the live tree; this is written by the one
  primitive every curiosity route writes through (`mind.common.cas_row`,
  writer `mind.curiosity`) on these fields: `answer` "" with the old one kept
  as `answer_was`, `resolved_source` `told:turn:47769` (the robot's own
  line, so `curiosity.answered_by_him` reads False: it needs `turn:`),
  `told` = {line_turn 47769, reply_turn 47770}, `resolved_why` the 716
  reason. `status` stays `resolved`, so its items stay off the agenda. No
  `fact.*` row was filed for it (checked 12-01), so none is retired.

DRY RUN IS THE DEFAULT and opens the store read-only: each key with its
BEFORE state and the AFTER it would write. `--apply` writes ONE ledger row
`subject.retire` (source `memory`), then each by its route. IDEMPOTENT: a
row already declined, or already told, is left. NOTHING IS DELETED.

USAGE
    tools/subject_retire_716.py [--db PATH] [--apply]
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

DB = Path.home() / ".local/share/hexapod/hexapod.db"
EVENT = "subject.retire"
LEDGER_SOURCE = "memory"
WRITER = "tools.subject_retire_716"

#: His turns the closes rest on.
NOTHING_IN_THE_LOG = 47724
THAT_IS_TRUE = 47770
CONFESSION_LINE = 47769

#: key -> (his turn, reason): closed as not his to answer.
NOT_HIS = {
    "curiosity.did-the-head-wobble-he-called-an-earthq-ee8b407f": (
        THAT_IS_TRUE,
        "brief 716: rests on the head-wobble premise he confirmed was made up "
        "(turn 47770); on the agenda, next in line after 01:09Z"),
    "curiosity.loom-1a22eab59ee": (
        THAT_IS_TRUE,
        "brief 716: asks him about the head-wobble premise he confirmed was "
        "made up (turn 47770)"),
    "curiosity.since-the-antennas-are-turned-off-and-s-e80dfc09": (
        THAT_IS_TRUE,
        "brief 716: asks him about the head-wobble premise he confirmed was "
        "made up (turn 47770)"),
}
#: key -> (his turn, reason): closed with his rebuke as the answer; re-closed.
RECLOSE = {
    "curiosity.still-haven-t-asked-whether-the-head-wo-6eb89e27": (
        NOTHING_IN_THE_LOG,
        "brief 716: closed with his rebuke \"There's absolutely nothing in the "
        "log about that.\" as its answer; he refused the premise, he did not answer"),
    "curiosity.do-your-head-wobbles-bother-you-or-are-2a68a1b7": (
        NOTHING_IN_THE_LOG,
        "brief 716: closed with his rebuke \"There's absolutely nothing in the "
        "log about that.\" as its answer; he refused the premise, he did not answer"),
}
#: key -> reason: an own-error finding the robot TOLD him; his assent is no answer.
TOLD = {
    "curiosity.something-i-said-to-you-on-friday-about-6bd61f12": (
        "brief 716: its own error, told to him at turn 47769; his \"That is "
        "true.\" (turn 47770) acknowledged it, it did not answer a question of his"),
}
TOLD_SOURCE = f"told:turn:{CONFESSION_LINE}"


def _row(store, key: str) -> dict:
    got = store.get("state", key)
    body = got.get("json") if isinstance(got, dict) else None
    return body if isinstance(body, dict) else {}


def _state(body: dict) -> dict:
    """The fields a reader of this row's close reads."""
    return {k: body.get(k) for k in ("status", "answer", "resolved_source",
                                      "resolved_why", "not_his", "told")
            if body.get(k) not in (None, "")}


def _items(store, key: str) -> list[str]:
    """The agenda items standing on this record, read without the load's sweep."""
    from mind import agenda

    got = store.get("state", agenda.STATE)
    body = got.get("json") if isinstance(got, dict) else None
    rows = (body or {}).get("items") or [] if isinstance(body, dict) else []
    return [str(r.get("id") or "") for r in rows
            if isinstance(r, dict) and agenda.source_of(r) == key]


def plan(store) -> list[dict]:
    """What `--apply` would do, written nowhere: BEFORE and AFTER per key."""
    from mind import curiosity

    out = []
    for key, (turn, why) in {**NOT_HIS, **RECLOSE}.items():
        body = _row(store, key)
        act = bool(body) and not curiosity.declined_by_him(body) and (
            curiosity.is_open(body) or str(body.get("status") or "") == curiosity.RESOLVED)
        after = {"status": curiosity.RESOLVED, "resolved_source": f"turn:{turn}",
                 "resolved_why": curiosity.NOT_HIS_WHY, "not_his": f"turn:{turn}"}
        if body.get("answer"):
            after["answer_was"] = body.get("answer")
        out.append({"key": key, "route": "curiosity.decline", "exists": bool(body),
                    "before": _state(body), "after": after if act else None,
                    "agenda_items": _items(store, key), "why": why, "would_act": act})
    for key, why in TOLD.items():
        body = _row(store, key)
        act = bool(body) and str(body.get("resolved_source") or "") != TOLD_SOURCE
        after = {"status": curiosity.RESOLVED, "answer": "",
                 "answer_was": body.get("answer"), "resolved_source": TOLD_SOURCE,
                 "told": {"line_turn": CONFESSION_LINE, "reply_turn": THAT_IS_TRUE},
                 "resolved_why": why}
        out.append({"key": key, "route": "cas_row (told)", "exists": bool(body),
                    "before": _state(body), "after": after if act else None,
                    "agenda_items": _items(store, key), "why": why, "would_act": act})
    return out


def _told(store, key: str, why: str, *, now: float) -> bool:
    from mind.common import cas_row

    from mind import curiosity

    def change(row):
        if row is None or str(row.get("resolved_source") or "") == TOLD_SOURCE:
            return None
        if row.get("answer"):
            row["answer_was"] = row.get("answer")
        row["status"] = curiosity.RESOLVED
        row["answer"] = ""
        row["resolved_source"] = TOLD_SOURCE
        row["told"] = {"line_turn": CONFESSION_LINE, "reply_turn": THAT_IS_TRUE}
        row["resolved_why"] = why
        row["last_touched_ts"] = now
        return row

    return cas_row(store, key, change, writer=curiosity.ROW_WRITER) is not None


def apply(store, *, now: float | None = None) -> list[dict]:
    """One ledger row, then each by its route, then the agenda's own sweep."""
    from mind.common import append_ledger, iso

    from mind import agenda, curiosity

    now = time.time() if now is None else now
    todo = [r for r in plan(store) if r["would_act"]]
    append_ledger(store, LEDGER_SOURCE, {
        "event": EVENT, "at": iso(now), "brief": 716,
        "keys": {r["key"]: r["why"] for r in todo}}, writer=WRITER)
    done = []
    for r in todo:
        key = r["key"]
        if key in TOLD:
            ok = _told(store, key, r["why"], now=now)
        else:
            turn = {**NOT_HIS, **RECLOSE}[key][0]
            ok = curiosity.decline(store, key, turn_id=turn, now=now)
        done.append({"key": key, "done": bool(ok)})
    #: The agenda's own route: its load drops what stands on a closed record.
    agenda.load(store, now=now)
    for d in done:
        d["agenda_items_left"] = _items(store, d["key"])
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
        print(json.dumps({"dry_run": True, "to_act": sum(r["would_act"] for r in rows),
                          "rows": rows}, indent=1, ensure_ascii=False))
        return 0
    with Store.open(args.db) as store:
        rows = apply(store)
    print(json.dumps({"dry_run": False, "done": sum(r["done"] for r in rows),
                      "rows": rows}, indent=1, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
