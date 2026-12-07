#!/usr/bin/env python3
"""Brief 863b2 catch-up: the web reads made since the pages existed, filed on
their pages with their hosts, BY THEIR MEANING.

personality.md 7 (the position row); the reasoned-opinions design, sections 2
and 3. 863b2 files each night's reads (`brain.context.page_reads.file_reads`,
the nightly's `page_reads` leg); this judges the ones made before BY THE SAME
CODE: `pages.read_of` (the row as a read), `pages.read_plan_inputs` (the
subject pages a read may file to, and the pass's own link),
`page_reads.plan` (the three nearest pages by the embedder plus the link,
ONE Tier B call a read; the code holds the verdict), then `pages.file_read`
(the one filer, hosts stored at filing; never mints, never a speaker page).

"SINCE THE PAGES EXISTED" is from the first `page.filed` ledger row.

`--dry` IS THE DEFAULT: the store opened read-only (`Store.open_read_only`),
every read judged (the calls go to Tier B at the nightly's priority with this
tool's own session id, never the robot's), NOTHING WRITTEN to the store; the
plan is written to `--plan` (JSON) and its counts printed: N (reads that would
file), by page, nowhere, failed (asked again by a later run), the calls and
their median ms, and the pages `position.eligible` names before and after.

`--apply --expect N --plan PATH` is REFUSED while `brain.service` is active
(`systemctl --user is-active`); with the brain stopped it reads the plan,
refuses unless it files N, and files each through `pages.file_read` (a read
already judged, or a page no longer a target, files nothing). No row is
deleted. No model call.

Tier B is found from the brain's env file (`--env`), ONE NAME PER READ by a
non-executing parser; its key is never printed.

USAGE
    tools/catch_up_863b2_file_hosts.py [--db PATH] [--env PATH] [--dry] --plan PATH
    tools/catch_up_863b2_file_hosts.py --apply --expect N --plan PATH [--db PATH]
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
#: The calls' session: this tool's own, never the robot's (CLAUDE.md).
SESSION = "catch-up-863b2"


class _Kept:
    """A store double for the dry run's `pages.file`: nothing is written."""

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
    """The brain's own gateway client: Tier B, and the in-process embedder."""
    from brain.gateway import GatewayConfig, ModelGateway, TierConfig

    tier = TierConfig(base_url=url, served_model_name=model, api_key=key)
    return ModelGateway(GatewayConfig(a=tier, b=tier))


def since(store: Any) -> str:
    from mind import pages

    got = store.read_sql(
        "SELECT min(ts) FROM ledger WHERE source=? AND json_extract(json,'$.event')=?",
        (pages.LEDGER_SOURCE, pages.EV_FILED))
    return str(got[0][0]) if got and got[0][0] else ""


def reads(store: Any, *, upto: int | None = None) -> list[dict[str, Any]]:
    """Every host-bearing web read since the first filing (to `tool_calls`
    id `upto`), not yet judged, oldest first. Reads only."""
    from mind.common import epoch

    from mind import pages

    start = since(store)
    begin = epoch(start) if start else None
    done = pages.judged_refs(store)
    out = []
    for row in pages.read_rows(store, start=begin):
        if upto is not None and int(row["id"]) > upto:
            break
        read = pages.read_of(row)
        if read and read["ref"] not in done:
            out.append(read)
    return out


async def plan(store: Any, gw: Any, todo: Sequence[Mapping[str, Any]], *,
               session: str = SESSION,
               on_step: Callable[[int, int], Any] | None = None) -> dict[str, Any]:
    """Every read judged by the nightly's own code; nothing written."""
    from brain.context import page_reads

    return await page_reads.plan(store, gw, todo, tags={"session_id": session},
                                 on_step=on_step)


def census(store: Any, filings: Sequence[tuple[Mapping[str, Any], str]], *,
           now: float) -> dict[str, Any]:
    """The filings applied to copies of the pages (a store double): which
    pages `position.eligible` names before and after. Reads only."""
    from mind import pages
    from mind import position as P

    before = {str(p["id"]): p for p in pages.all_pages(store)}
    after = copy.deepcopy(before)
    double = _Kept()
    for read, pid in filings:
        page = after.get(pid)
        if page is None or not pages.is_read_target(page):
            continue
        pages.file(double, page, str(read["ref"]), kind=pages.K_READ,
                   via=pages.VIA_MEANING, standing=pages.FOUND, now=now, of=read.get("of"),
                   text=str(read.get("text") or ""), hosts=list(read.get("hosts") or ()))
    legacy = P.legacy_hosts(store)
    return {"names": {pid: str(p.get("name") or "") for pid, p in after.items()},
            "eligible_before": sorted(p for p, page in before.items()
                                      if P.eligible(page, legacy)),
            "eligible_after": sorted(p for p, page in after.items()
                                     if P.eligible(page, legacy)),
            "after": after}


def as_json(got: Mapping[str, Any]) -> dict[str, Any]:
    ms = sorted(got["ms"])

    def r(read: Mapping[str, Any]) -> dict[str, Any]:
        return {k: read[k] for k in ("ref", "query", "title", "show", "hosts", "of", "text",
                                     "run")}

    return {"filings": [{"read": r(read), "page": pid} for read, pid in got["filings"]],
            "nowhere": [{"read": r(read), "candidates": ids} for read, ids in got["nowhere"]],
            "failed": [{"read": r(read), "why": why} for read, why in got["failed"]],
            "candidates": got["candidates"], "calls": got["calls"],
            "median_ms": round(ms[len(ms) // 2], 1) if ms else None, "ms": got["ms"]}


def brain_active() -> str:
    got = subprocess.run(["systemctl", "--user", "is-active", BRAIN_UNIT],
                         capture_output=True, text=True, timeout=10, check=False)
    return (got.stdout or "").strip() or "unknown"


def apply(db: str, plan_path: str, *, expect: int, now: float) -> dict[str, Any]:
    from brain.store import Store

    from mind import pages

    word = brain_active()
    if word not in ("inactive", "failed"):
        raise SystemExit(f"refused: {BRAIN_UNIT} is {word!r}; stop the brain first: it "
                         "rewrites the page rows and its nightly leg files reads too")
    got = json.loads(Path(plan_path).read_text())
    filings = got["filings"]
    if len(filings) != int(expect):
        raise SystemExit(f"refused: the plan files {len(filings)}, not --expect {expect}")
    filed = 0
    with Store.open(db) as store:
        done = pages.judged_refs(store)
        for item in filings:
            if item["read"]["ref"] in done:
                continue
            filed += 1 if pages.file_read(store, item["read"], item["page"], now=now) else 0
    return {"dry_run": False, "planned": len(filings), "filed": filed}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    ap.add_argument("--db", default=str(DB))
    ap.add_argument("--env", default=str(ENV))
    ap.add_argument("--plan", required=True, help="the plan file: written dry, read to apply")
    ap.add_argument("--dry", action="store_true", help="the default: judge, write nothing")
    ap.add_argument("--apply", action="store_true", help="file the plan (default: dry run)")
    ap.add_argument("--expect", default=None, help="N, the dry run's filings; required")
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

    url = env_value(args.env, "BRAIN_TIER_B_URL")
    model = env_value(args.env, "BRAIN_TIER_B_MODEL") or "tier-b"
    key = env_value(args.env, "BRAIN_TIER_B_KEY")
    if not url:
        print("refused: no BRAIN_TIER_B_URL in --env", file=sys.stderr)
        return 2
    with Store.open_read_only(args.db) as store:
        todo = reads(store)
        got = asyncio.run(plan(store, gateway(url, model, key), todo))
        seen = census(store, got["filings"], now=now)
    out = as_json(got)
    Path(args.plan).write_text(json.dumps(out, ensure_ascii=False))
    by_page = Counter(pid for _r, pid in got["filings"])
    print(f"since {since_text(args.db)}: {len(todo)} host-bearing reads not yet judged")
    print(f"N (reads that would file) = {len(got['filings'])} on {len(by_page)} pages; "
          f"nowhere {len(got['nowhere'])}; failed {len(got['failed'])} (asked again)")
    for pid, n in by_page.most_common():
        print(f"    {n:4}  {pid}  ({seen['names'].get(pid, '')})")
    print(f"calls {out['calls']}, median {out['median_ms']} ms")
    print(f"eligible (position.eligible): now {len(seen['eligible_before'])}, after "
          f"{len(seen['eligible_after'])}")
    print(f"plan written to {args.plan}; apply: --apply --expect {len(got['filings'])} "
          f"--plan {args.plan}")
    return 0


def since_text(db: str) -> str:
    from brain.store import Store

    with Store.open_read_only(db) as store:
        return since(store)


if __name__ == "__main__":
    sys.exit(main())
