#!/usr/bin/env python3
"""Brief 971 (decision 416): the stored rows the rename to Runa settles.

Ryan: "after the taste work - before the vision model test - we are going to
rename the robot to Runa". The code says Runa from the landing on; these are
the rows it had written while the name was open. Each is changed by its
store's own route, with a row, and NOTHING IS DELETED:

  * the name ask (`mind.asked`, `ASK_ID`, state told) is closed as ANSWERED
    with his words (`asked.answer`, one `asked.answered` row);
  * the four active name goals (`mind.goals`, `GOAL_IDS`) are closed as
    resolved by the rename (`goals.close_resolved`, one `goals.closed` row
    each, no mood nudge);
  * the self page (`mind.page.self`) is marked DUE (`dirty` and one jump
    saying why, as 972 did) so its own writer, the nightly card pass, re-cuts
    it; a page the cite check refused unchanged is reported `blocked`;
  * ONE memory row in its own voice that it was renamed Runa on
    `RENAMED_ON` (`mind.residents.admit_moment`, the `mark_moment` route),
    not written twice (a row with `MOMENT_SOURCE` already there is found).

--dry (the default): what would change, each item named. The store is opened
    READ-ONLY; nothing is written.

--apply --expect N: REFUSED while `brain.service` is active (`systemctl
    --user is-active`: the brain holds these rows) and REFUSED unless the dry
    run's count is exactly N.

USAGE
    tools/catch_up_971_rename.py [--dry] [--db PATH]
    tools/catch_up_971_rename.py --apply --expect N [--db PATH]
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
WRITER = "tools.catch_up_971"
BY = "rename_971"
#: The name ask, as gx10-1's store holds it (read 12-12, state told).
ASK_ID = "t55029"
#: Decision 416, verbatim.
HIS_WORDS = ("after the taste work - before the vision model test - we are going to "
             "rename the robot to Runa")
#: The four active name goals, by their stored ids (read 12-12).
GOAL_IDS: tuple[str, ...] = (
    "generate unique name candidates for reachy",
    "identify preferred nickname variant",
    "determine ryan s current stance on the name owlb",
    "clarify the meaning of rune as a people",
)
SELF_PAGE = "self"
MOMENT_SOURCE = "rename_971"


def came_to() -> str:
    from mind.robot_name import CANONICAL_NAME

    return f"resolved by the rename: Ryan named me {CANONICAL_NAME} ({HIS_WORDS!r})"


def why_page() -> str:
    from mind.robot_name import CANONICAL_NAME, FORMER_NAME

    return f"971: renamed {CANONICAL_NAME} (was {FORMER_NAME}); the page is cut again"


def moment_text() -> str:
    from mind.robot_name import CANONICAL_NAME, FORMER_NAME, RENAMED_ON

    return (f"On {RENAMED_ON} I was renamed: I'm {CANONICAL_NAME} now. Ryan gave me the "
            f"name I had said I liked best. I was called {FORMER_NAME} until then, and "
            "my body is still a Reachy Mini.")


def _moment_written(store: Any) -> bool:
    from mind.residents import MEMORY_SOURCE, MOMENT_EVENT

    for row in store.query("ledger", where={"source": MEMORY_SOURCE}, order="id desc",
                           limit=5000):
        body = row.get("json")
        if isinstance(body, str):
            try:
                body = json.loads(body)
            except ValueError:
                continue
        if isinstance(body, dict) and body.get("event") == MOMENT_EVENT \
                and body.get("source") == MOMENT_SOURCE:
            return True
    return False


def found(store: Any) -> dict[str, Any]:
    """What `apply` would change. Reads only."""
    from mind import asked, goals, pages
    from mind import page_cards as PC

    item = asked.by_key(store, f"{asked.KEY_PREFIX}{ASK_ID}")
    ask = ({"id": ASK_ID, "state": item.get("state"), "subject": item.get("subject")}
           if item is not None and item.get("state") in (asked.OPEN, asked.HAS, asked.TOLD)
           else None)
    state = goals.load(store)
    open_goals = []
    for ident in GOAL_IDS:
        goal = goals.find(state, ident)
        if goal is not None and str(goal.get("status") or goals.ACTIVE) in goals.OPEN_STATUSES:
            open_goals.append({"id": ident, "title": goal.get("title"),
                               "status": goal.get("status")})
    page = pages.load_page(store, SELF_PAGE)
    #: A self page already due (its writer will cut it at the next night) is
    #: reported, not counted: there is nothing to mark.
    already_due = page is not None and PC.wants_card(page, time.time())
    page_row = (None if page is None or page.get("forgotten") or already_due else
                {"page": SELF_PAGE, "dirty": bool(page.get("dirty")),
                 "blocked": bool(PC.refused_unchanged(page))})
    moment = None if _moment_written(store) else {"text": moment_text()}
    count = (ask is not None) + len(open_goals) + (page_row is not None) + (moment is not None)
    return {"count": count, "ask": ask, "goals": open_goals, "page": page_row,
            "page_already_due": already_due, "moment": moment}


def dry(db: str) -> dict[str, Any]:
    from brain.store import Store

    with Store.open_read_only(db) as store:
        return found(store)


def brain_active() -> str:
    """`systemctl --user is-active brain.service`'s word."""
    got = subprocess.run(["systemctl", "--user", "is-active", BRAIN_UNIT],
                         capture_output=True, text=True, timeout=10, check=False)
    return (got.stdout or "").strip() or "unknown"


def settle(store: Any, *, expect: int, now: float) -> dict[str, Any]:
    """Change every row `found` finds, REFUSED unless there are exactly
    `expect`. Returns what was done."""
    from mind import asked, goals, pages, residents
    from mind import page_cards as PC

    plan = found(store)
    if plan["count"] != expect:
        raise SystemExit(f"refused: {plan['count']} found, --expect {expect}")
    out: dict[str, Any] = {"ask": None, "goals": [], "page": None, "moment": None}
    if plan["ask"] is not None:
        got = asked.answer(store, ASK_ID, words=HIS_WORDS, now=now, by=BY)
        out["ask"] = None if got is None else got.get("state")
    if plan["goals"]:
        out["goals"] = goals.close_resolved(store, [g["id"] for g in plan["goals"]],
                                            came_to=came_to(), by=BY, now=now)
    if plan["page"] is not None:
        page = pages.load_page(store, SELF_PAGE)
        if page is not None and not plan["page"]["blocked"]:
            page["dirty"] = True
            PC.jump(page, why_page(), now=now, weight=0.0)
            pages.save_page(store, page, now=now)
            out["page"] = "due" if PC.wants_card(pages.load_page(store, SELF_PAGE) or {},
                                                 now) else "marked, not due"
        else:
            out["page"] = "blocked"
    if plan["moment"] is not None:
        out["moment"] = residents.admit_moment(store, moment_text(), now=now,
                                               source=MOMENT_SOURCE,
                                               significance="high", writer=WRITER)
    done = ((out["ask"] == asked.ANSWERED) + len(out["goals"])
            + (out["page"] is not None) + (out["moment"] is not None))
    if done != expect:
        raise SystemExit(f"stopped: {done} of {expect} done: {out}")
    return out


def apply(db: str, *, expect: int, now: float) -> dict[str, Any]:
    from brain.store import Store

    word = brain_active()
    if word not in ("inactive", "failed"):
        raise SystemExit(f"refused: {BRAIN_UNIT} is {word!r}; stop the brain first: it "
                         "holds these rows")
    with Store.open(db) as store:
        return settle(store, expect=expect, now=now)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument("--dry", action="store_true", help="what would change (the default)")
    mode.add_argument("--apply", action="store_true")
    ap.add_argument("--expect", type=int, default=None)
    ap.add_argument("--db", default=str(DB))
    args = ap.parse_args(argv)
    if args.apply:
        if args.expect is None:
            ap.error("--apply needs --expect N (the dry run's count)")
        out = apply(args.db, expect=args.expect, now=time.time())
    else:
        out = dry(args.db)
    print(json.dumps(out, indent=2, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())
