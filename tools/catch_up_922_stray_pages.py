#!/usr/bin/env python3
"""Brief 922: the three stray pages set back to candidates, by rows. Nothing
is deleted.

personality.md 7.2 (topic pages). Before 922 a card writer's `not_about`
ruling on a web read minted a page under the name the model gave, with no
test of relevance. Live 12-07..12-09: 42 of 279 pages began from a web read
by that re-file; three were truly stray (`PAGES`: against-the-day-novel from
tool_call 3367, sara-lewis-hartley, storygirl-sarah).

What it writes, per page, through the stores' own writers:
* each page-born curiosity (a question its gaps armed, `origin: page`, still
  standing) is WITHDRAWN (`turn_marks.withdraw`: one `curiosity.withdrawn`
  row, the row archived `retracted`, unfiled from its pages);
* ONE `page.candidate` row (`pages.hold_candidate`) naming the page's
  subject, its first web read and the entry it holds back (`entry`);
* one `page.unfiled` row per member left, reason `pages.WHY_SET_BACK` (a
  reason a later filing may undo, `REFILED_AFTER`); the findings among them
  are kept where they are (the goals' rows are not touched);
* the page row saved as a tombstone marked `candidate: true`, and the
  interest entry marked `held_candidate` and faded (`interests.HELD_FIELD`):
  no filing, card or touch reaches it until a second, independent mention
  makes it a page again (`pages.revive`).

IDEMPOTENT: a page already held back (its entry marked, its candidate open,
no member, no standing page-born question) is left; a second run writes
nothing and its dry run says `to_do: 0`.

The default is a DRY RUN: the store opened READ-ONLY
(`Store.open_read_only`), what it would write printed. `--apply` writes, and
is REFUSED while `brain.service` is active (`systemctl --user is-active`:
the brain holds the interests and page rows and would write over this); run
it with the brain stopped.

USAGE
    tools/catch_up_922_stray_pages.py [--db PATH]
    tools/catch_up_922_stray_pages.py --apply [--db PATH]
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
PAGES = ("against-the-day-novel", "sara-lewis-hartley", "storygirl-sarah")
BY = "catch_up_922"
WHY = "its page was set back to a candidate (922)"
BRAIN_UNIT = "brain.service"


def _first_read(store: Any, pid: str) -> dict[str, Any]:
    """The page's first web read as filed (the read that started it), as a
    member; {} when none was filed."""
    from mind import pages

    for row in pages.series(store):
        if str(row.get("page") or "") == pid and row.get("event") == pages.EV_FILED \
                and pages.is_read_ref(row.get("ref")):
            return pages._member_of(row)
    return {}


def _page_born(store: Any, page: Mapping[str, Any]) -> list[str]:
    """The page's own questions (its gaps', `origin: page`) still standing:
    open or closed but not yet retracted."""
    from mind import page_cards, pages

    keys = [str((a or {}).get("key") or "") for a in (page.get("asks") or {}).values()
            if isinstance(a, Mapping)]
    keys += [str(m.get("ref") or "") for m in pages.members(page)
             if m.get("kind") == pages.K_CURIOSITY]
    out = []
    for key in dict.fromkeys(k for k in keys if k):
        row = (store.get("state", key) or {}).get("json")
        if isinstance(row, Mapping) and row.get("origin") == page_cards.ASK_ORIGIN \
                and row.get("retracted_by") is None:
            out.append(key)
    return out


def plan(store: Any) -> dict[str, Any]:
    """What a run would write, per page in `PAGES`. Reads only."""
    from mind import interests, pages

    state = interests.load(store)
    out: list[dict[str, Any]] = []
    for pid in PAGES:
        entry = interests.by_id(state, pid)
        page = pages.load_page(store, pid)
        if entry is None or page is None:
            out.append({"id": pid, "state": "absent"})
            continue
        held = bool(entry.get(interests.HELD_FIELD))
        cand = pages.candidate_for(store, entry_id=pid)
        members = pages.members(page)
        asks = _page_born(store, page)
        first = _first_read(store, pid)
        item = {"id": pid, "name": str(page.get("name") or entry.get("topic") or ""),
                "kind": interests.kind_of(entry),
                "hold_entry": not held, "candidate_row": cand is None,
                "first_read": str(first.get("ref") or ""),
                "unfile": [str(m.get("ref")) for m in members],
                "findings_kept": sum(1 for m in members if m.get("kind") == pages.K_FINDING),
                "withdraw": asks}
        item["to_do"] = bool(item["hold_entry"] or item["candidate_row"] or item["unfile"]
                             or asks or not page.get("candidate"))
        item["state"] = "to set back" if item["to_do"] else "held already"
        item["_first"] = first
        out.append(item)
    return {"pages": out, "to_do": sum(1 for p in out if p.get("to_do"))}


def _set_back(store: Any, item: Mapping[str, Any], *, now: float) -> dict[str, int]:
    from mind import pages, turn_marks

    pid = str(item["id"])
    done = {"withdrawn": 0, "candidate": 0, "unfiled": 0}
    for key in item["withdraw"]:
        done["withdrawn"] += int(turn_marks.withdraw(store, key, by=BY, why=WHY, now=now))
    if item["candidate_row"] and pages.candidate_for(store, entry_id=pid) is None:
        first = dict(item["_first"]) or {"ref": "", "kind": pages.K_READ,
                                         "standing": pages.FOUND}
        if pages.hold_candidate(store, item["name"], kind=str(item["kind"]), member_=first,
                                from_page=pid, now=now, entry=pid) is not None:
            done["candidate"] += 1
    page = pages.load_page(store, pid) or pages.empty_page(pid, name=str(item["name"]))
    for ref in [str(m.get("ref")) for m in pages.members(page)]:
        done["unfiled"] += int(pages.unfile(store, page, ref, why=pages.WHY_SET_BACK,
                                            now=now, strike=False))
    stone = pages.tombstone(page)
    stone["kind"] = str(item["kind"])
    stone["name"] = str(item["name"])
    stone["candidate"] = True
    pages.save_page(store, stone, now=now)
    return done


def run_apply(store: Any, made: Mapping[str, Any], *, now: float) -> dict[str, Any]:
    """`plan`'s writes. The interests row last, through the one writer."""
    from mind import interests, pages

    todo = [p for p in made["pages"] if p.get("to_do")]
    counts = {p["id"]: _set_back(store, p, now=now) for p in todo}

    @interests.one_writer
    def hold() -> int:
        state = interests.load(store)
        n = 0
        for p in todo:
            entry = interests.by_id(state, str(p["id"]))
            if entry is None or entry.get(interests.HELD_FIELD):
                continue
            entry[interests.HELD_FIELD] = pages.iso(now)
            entry["status"] = interests.FADED
            entry["faded_at"] = pages.iso(now)
            n += 1
        if n:
            interests.save(store, state, now=now)
        return n

    return {"pages": counts, "entries_held": hold() if todo else 0}


def _shown(made: Mapping[str, Any]) -> dict[str, Any]:
    return {"to_do": made["to_do"],
            "pages": [{k: v for k, v in p.items() if not k.startswith("_")}
                      for p in made["pages"]]}


def brain_active() -> str:
    got = subprocess.run(["systemctl", "--user", "is-active", BRAIN_UNIT],
                         capture_output=True, text=True, timeout=10, check=False)
    return (got.stdout or "").strip() or "unknown"


def run(db: str, *, apply: bool, now: float) -> dict[str, Any]:
    from brain.store import Store

    if not apply:
        with Store.open_read_only(db) as store:
            return {"dry_run": True, **_shown(plan(store))}
    word = brain_active()
    if word not in ("inactive", "failed"):
        raise SystemExit(f"refused: {BRAIN_UNIT} is {word!r}; stop the brain first: it "
                         "holds the interests and page rows and would write over this")
    with Store.open(db) as store:
        made = plan(store)
        wrote = run_apply(store, made, now=now)
    return {"dry_run": False, **_shown(made), "wrote": wrote}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    ap.add_argument("--db", default=str(DB))
    ap.add_argument("--apply", action="store_true")
    args = ap.parse_args(argv)
    print(json.dumps(run(args.db, apply=args.apply, now=time.time()), indent=1,
                     ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
