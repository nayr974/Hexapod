#!/usr/bin/env python3
"""Brief 864 catch-up: route 1's existing members RE-FILED BY THEIR MEANING.

personality.md 7 (the position row); the reasoned-opinions design, sections 2
and 3. Route 1 put questions, goals, findings and notes on subject pages by one
shared word (`pages.resolve_entry` / the evidence `interests.touch` kept).
From 864 such a row is judged in the brain's leg (`page_reads.file_reads`).
This judges the ones already filed BY THE SAME CODE: `pages.keyed_filings`
(route 1's rows `by_meaning`), `pages.keyed_item` (the row as the mechanism's
item), `page_reads.plan` (the nearest pages, the phrase nominees and its
pass's own link; ONE Tier B call a row; the code holds the verdict; never
mints, never a speaker page), then `pages.refile` (the move).

THE POPULATION: every kept member of a live subject page (not merged, not
forgotten) of route 1's kinds (`pages.KEYED_KINDS`), filed by key or by its
writer. One route 1 no longer lists (its key gone from the entry's kept
evidence, its question closed) is judged by its own words. A question's answer (`#answer`) is
not judged: it moves with its question (3.6).

A member whose verdict is its own page STAYS (no row). Every other is MOVED:
to the verdict's page (`page.filed` with `from`, then `page.unfiled` with
`to`), or to no page (`page.unfiled` with no `to`, and one
`page.read_nowhere` row so it is judged): kept on no page, NEVER DELETED. A
failed call moves nothing.

`--dry` IS THE DEFAULT: the store opened read-only (`Store.open_read_only`),
every row judged (Tier B at the nightly's priority, this tool's own session id,
never the robot's), NOTHING WRITTEN to the store; the plan goes to `--plan`
(JSON) with N (the moves), the stays, the failed, and the pages
`position.eligible` names before and after.

`--apply --expect N --plan PATH` is REFUSED while `brain.service` is active
(`systemctl --user is-active`); with the brain stopped it reads the plan,
refuses unless it holds N moves, and makes each through `pages.refile` (a
member no longer on its page moves nothing). No model call.

Tier B is found from the brain's env file (`--env`), ONE NAME PER READ by a
non-executing parser; its key is never printed.

USAGE
    tools/catch_up_864_refile.py [--db PATH] [--env PATH] [--dry] --plan PATH
    tools/catch_up_864_refile.py --apply --expect N --plan PATH [--db PATH]
"""

from __future__ import annotations

import argparse
import asyncio
import copy
import json
import subprocess
import sys
import time
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Any

DB = Path.home() / ".local/share/hexapod/hexapod.db"
ENV = Path.home() / ".config/hexapod/brain.env"
BRAIN_UNIT = "brain.service"
SESSION = "catch-up-864"
SOURCE_VIA = ("key", "writer")


class _Kept:
    """A store double for the dry census: nothing is written."""

    def __init__(self) -> None:
        self.rows: list[dict[str, Any]] = []

    def append(self, table: str, row: dict[str, Any], *, writer: str) -> int:
        self.rows.append({"table": table, "row": row, "writer": writer})
        return len(self.rows)


def env_value(path: str | Path, name: str) -> str:
    """ONE name's value from an env file, by a non-executing parser."""
    try:
        lines = Path(path).read_text().splitlines()
    except OSError:
        return ""
    for line in lines:
        text = line.strip()
        if text.startswith("export "):
            text = text[len("export "):].strip()
        if text.startswith(f"{name}="):
            return text.split("=", 1)[1].strip().strip('"').strip("'")
    return ""


def gateway(url: str, model: str, key: str) -> Any:
    from brain.gateway import GatewayConfig, ModelGateway, TierConfig

    tier = TierConfig(base_url=url, served_model_name=model, api_key=key)
    return ModelGateway(GatewayConfig(a=tier, b=tier))


def population(store: Any, *, day: str) -> dict[str, Any]:
    """`{members: [(page id, ref)], items: {ref: item}, names, skipped}`.
    Reads only."""
    from mind import pages

    filings = {f["ref"]: f for f in pages.keyed_filings(store, day=day)}
    members: list[tuple[str, str]] = []
    names: dict[str, str] = {}
    skipped = Counter()
    for page in pages.all_pages(store):
        if str(page.get("kind") or "") != "subject" or page.get("merged_into") \
                or page.get("forgotten"):
            continue
        pid = str(page["id"])
        names[pid] = str(page.get("name") or pid)
        for m in pages.members(page, held=pages.HELD_KEPT):
            ref = str(m.get("ref") or "")
            if str(m.get("kind") or "") not in pages.KEYED_KINDS \
                    or str(m.get("via") or "") not in SOURCE_VIA \
                    or ref.endswith(pages.ANSWER_SUFFIX):
                continue
            members.append((pid, ref))
            if ref not in filings:
                #: Its key no longer in an entry's kept evidence (`EVIDENCE_KEEP`)
                #: or its question closed: judged by its own words alone.
                skipped["judged without its keyed subject"] += 1
                filings[ref] = {"ref": ref, "kind": str(m.get("kind") or ""),
                                "standing": str(m.get("standing") or pages.THOUGHT),
                                "of": m.get("at"), "text": str(m.get("text") or ""),
                                "subject": "", "hosts": m.get("hosts")}
    items: dict[str, dict[str, Any]] = {}
    for _pid, ref in members:
        if ref not in items:
            got = pages.keyed_item(store, filings[ref])
            if got is not None:
                items[ref] = got
                got["nominees"] = []
            else:
                skipped["row unreadable"] += 1
    for pid, ref in members:
        if ref in items:
            #: The page holding it, ONLY NOMINATED (`read_plan_inputs`).
            items[ref]["nominees"].append(pid)
    return {"members": [(p, r) for p, r in members if r in items], "items": items,
            "names": names, "skipped": dict(skipped)}


async def judge(store: Any, gw: Any, items: Sequence[Mapping[str, Any]], *,
                session: str = SESSION,
                on_step: Callable[[int, int], Any] | None = None) -> dict[str, Any]:
    from brain.context import page_reads

    return await page_reads.plan(store, gw, items, tags={"session_id": session},
                                 on_step=on_step)


def decide(found: Mapping[str, Any], got: Mapping[str, Any]) -> dict[str, Any]:
    """Each member: stays, moves (to a page or ""), or failed. Pure."""
    verdict: dict[str, str] = {}
    for item, pid in got["filings"]:
        verdict[str(item["ref"])] = pid
    for item, _ids in got["nowhere"]:
        verdict[str(item["ref"])] = ""
    failed = {str(item["ref"]): why for item, why in got["failed"]}
    names = found["names"]
    moves, stays, fails = [], [], []
    for pid, ref in found["members"]:
        item = found["items"][ref]
        row = {"ref": ref, "kind": item["kind"], "standing": item["standing"],
               "of": item.get("of"), "text": item.get("text") or "", "hosts": item.get("hosts"),
               "query": item.get("query") or "", "show": item.get("show") or "",
               "from": pid, "from_name": names.get(pid, pid),
               "candidates": got["candidates"].get(ref, [])}
        if ref in failed:
            fails.append({**row, "why": failed[ref]})
        elif verdict.get(ref) == pid:
            stays.append(row)
        else:
            to = verdict.get(ref, "")
            moves.append({**row, "to": to, "to_name": names.get(to, to)})
    return {"moves": moves, "stays": stays, "failed": fails}


def census(store: Any, moves: Sequence[Mapping[str, Any]], *, now: float) -> dict[str, Any]:
    """The moves applied to copies of the pages (a store double): the pages
    `position.eligible` names before and after. Reads only."""
    from mind import pages
    from mind import position as P

    before = {str(p["id"]): p for p in pages.all_pages(store)}
    after = copy.deepcopy(before)
    double = _Kept()
    for mv in moves:
        old, new = after.get(mv["from"]), after.get(mv["to"]) if mv["to"] else None
        if new is not None:
            pages.file(double, new, mv["ref"], kind=mv["kind"], via=pages.VIA_MEANING,
                       standing=mv["standing"], now=now, of=mv.get("of"),
                       hosts=list(mv.get("hosts") or ()))
        if old is not None:
            pages.unfile(double, old, mv["ref"], why=pages.WHY_REFILED, now=now,
                         to=mv["to"], strike=False)
    legacy = P.legacy_hosts(store)
    return {"eligible_before": sorted(p for p, pg in before.items() if P.eligible(pg, legacy)),
            "eligible_after": sorted(p for p, pg in after.items() if P.eligible(pg, legacy))}


def brain_active() -> str:
    got = subprocess.run(["systemctl", "--user", "is-active", BRAIN_UNIT],
                         capture_output=True, text=True, timeout=10, check=False)
    return (got.stdout or "").strip() or "unknown"


def apply(db: str, plan_path: str, *, expect: int, now: float) -> dict[str, Any]:
    word = brain_active()
    if word not in ("inactive", "failed"):
        raise SystemExit(f"refused: {BRAIN_UNIT} is {word!r}; stop the brain first: it "
                         "rewrites the page rows and its nightly legs file these rows too")
    moves = json.loads(Path(plan_path).read_text())["moves"]
    if len(moves) != int(expect):
        raise SystemExit(f"refused: the plan moves {len(moves)}, not --expect {expect}")
    from brain.store import Store

    from mind import pages

    done = Counter()
    with Store.open(db) as store:
        for mv in moves:
            got = pages.refile(store, mv, mv["from"], mv["to"], now=now)
            done[got or "no longer there"] += 1
    return {"dry_run": False, "planned": len(moves), **done}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    ap.add_argument("--db", default=str(DB))
    ap.add_argument("--env", default=str(ENV))
    ap.add_argument("--plan", required=True, help="the plan file: written dry, read to apply")
    ap.add_argument("--dry", action="store_true", help="the default: judge, write nothing")
    ap.add_argument("--apply", action="store_true", help="make the plan's moves")
    ap.add_argument("--expect", default=None, help="N, the dry run's moves; required")
    args = ap.parse_args(argv)
    now = time.time()
    if args.apply:
        if args.dry:
            print("refused: --dry and --apply together", file=sys.stderr)
            return 2
        if args.expect is None:
            print("refused: --apply needs --expect N from the dry run", file=sys.stderr)
            return 2
        print(json.dumps(apply(args.db, args.plan, expect=int(args.expect), now=now)))
        return 0
    from brain.store import Store
    from mind.reach_out import robot_day

    url = env_value(args.env, "BRAIN_TIER_B_URL")
    model = env_value(args.env, "BRAIN_TIER_B_MODEL") or "tier-b"
    key = env_value(args.env, "BRAIN_TIER_B_KEY")
    if not url:
        print("refused: no BRAIN_TIER_B_URL in --env", file=sys.stderr)
        return 2
    with Store.open_read_only(args.db) as store:
        found = population(store, day=robot_day(now))
        items = list(found["items"].values())
        got = asyncio.run(judge(store, gateway(url, model, key), items,
                                on_step=_his_quiet(store)))
        plan = decide(found, got)
        seen = census(store, plan["moves"], now=now)
    ms = sorted(got["ms"])
    plan.update(seen, members=len(found["members"]), rows=len(items),
                skipped=found["skipped"], calls=got["calls"],
                median_ms=round(ms[len(ms) // 2], 1) if ms else None)
    Path(args.plan).write_text(json.dumps(plan, ensure_ascii=False))
    print(report(plan))
    print(f"plan written to {args.plan}; apply (brain stopped): --apply --expect "
          f"{len(plan['moves'])} --plan {args.plan}")
    return 0


#: Calls between two prints of how long since his last voice turn.
STEP = 25


def _his_quiet(store: Any) -> Callable[[int, int], Any]:
    """Before each `STEP` calls, PRINT the seconds since his last voice turn
    on the robot's session (read-only); no wait (a nightly-priority call is
    deferred by the gateway's own hold)."""
    from mind.common import epoch

    async def on_step(k: int, n: int) -> None:
        if k % STEP:
            return
        rows = store.read_sql("SELECT max(ts) FROM turns WHERE session_id='reachy' "
                              "AND source='voice'", ())
        last = epoch(rows[0][0]) if rows and rows[0][0] else None
        quiet = f"{time.time() - last:.0f}" if last is not None else "unknown"
        print(f"step {k}/{n}: {quiet} s since his last voice turn "
              f"({time.strftime('%H:%M:%SZ', time.gmtime())})", flush=True)

    return on_step


def report(plan: Mapping[str, Any]) -> str:
    moves = plan["moves"]
    to_page = Counter(m["to"] for m in moves if m["to"])
    out = [f"members judged {plan['members']} ({plan['rows']} rows; skipped "
           f"{plan['skipped']}); calls {plan['calls']}, median {plan['median_ms']} ms",
           f"N (moves) = {len(moves)}: to a page {sum(to_page.values())}, to no page "
           f"{sum(1 for m in moves if not m['to'])}; stays {len(plan['stays'])}; failed "
           f"{len(plan['failed'])} (moved nothing)",
           f"eligible (position.eligible): now {len(plan['eligible_before'])}, after "
           f"{len(plan['eligible_after'])}"]
    out += [f"    {n:4}  -> {pid}" for pid, n in to_page.most_common(12)]
    return "\n".join(out)


if __name__ == "__main__":
    sys.exit(main())
