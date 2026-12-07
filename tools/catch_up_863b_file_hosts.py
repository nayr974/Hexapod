#!/usr/bin/env python3
"""Brief 863b catch-up: the web reads made since the pages existed, filed on
their pages with their hosts, BY THE STRICT SUBJECT MATCH.

personality.md 7 (the position paragraph); the reasoned-opinions design,
sections 2 and 3. 863b files each night's reads (`pages.collect_reads` in the
nightly pass); this files the ones made before, BY THE SAME CODE:
`pages.read_of` (the row as a read: its subject, hosts and words),
`pages.run_links` (what the pass that made it was working) and
`pages.plan_reads` ((i) the pass's own link, else (ii) a page's whole
subject phrase in the read's query or title; never a page named for a
speaker; no page minted), then `pages.file` (the one filer, hosts stored at
filing). A read already on its page files nothing twice.

"SINCE THE PAGES EXISTED" is from the first `page.filed` ledger row.

`--dry` IS THE DEFAULT: the store opened read-only (`Store.open_read_only`),
every filing planned through `pages.file` on copies of the pages against a
store double that keeps what it would append, and printed: how many reads
file (by link, by phrase), to which pages, how many pages then hold two
hosts or more AND pass the refusal, the census by `position.eligible`, and a
SEEDED SAMPLE of filed reads (`--sample N --seed S`, `random.Random(S)
.sample`) for a reader to mark right or wrong.

`--apply --expect N` (N, the dry run's filings) is REFUSED while
`brain.service` is active (`systemctl --user is-active`); with the brain
stopped it re-plans, refuses unless the plan is still N, and files through
`pages.file_reads`. No row is deleted.

USAGE
    tools/catch_up_863b_file_hosts.py [--db PATH] [--dry] [--sample N --seed S]
        [--json] [--apply --expect N]
"""

from __future__ import annotations

import argparse
import copy
import json
import random
import subprocess
import sys
import time
from collections import Counter
from pathlib import Path
from typing import Any

DB = Path.home() / ".local/share/hexapod/hexapod.db"
BRAIN_UNIT = "brain.service"


class _Kept:
    """A store double for the dry run's `pages.file`: nothing is written."""

    def __init__(self) -> None:
        self.rows: list[dict[str, Any]] = []

    def append(self, table: str, row: dict[str, Any], *, writer: str) -> int:
        self.rows.append({"table": table, "row": row, "writer": writer})
        return len(self.rows)


def since(store: Any) -> str:
    from mind import pages

    got = store.read_sql(
        "SELECT min(ts) FROM ledger WHERE source=? AND json_extract(json,'$.event')=?",
        (pages.LEDGER_SOURCE, pages.EV_FILED))
    return str(got[0][0]) if got and got[0][0] else ""


def plan(store: Any, *, now: float | None = None) -> dict[str, Any]:
    """Every read since the pages started, as it would file; the census.
    Reads only."""
    from mind.common import epoch

    from mind import interests, pages
    from mind import position as P

    now = time.time() if now is None else float(now)
    start = since(store)
    begin = epoch(start) if start else None
    rows = pages.read_rows(store, start=begin)
    reads = [r for r in (pages.read_of(x) for x in rows) if r]
    links = pages.run_links(store, {r["run"] for r in reads},
                            start=None if begin is None else begin - 86400.0)
    state = interests.load(store)
    before = {str(p["id"]): p for p in pages.all_pages(store)}
    planned = pages.plan_reads(state, before.values(), reads, links,
                               forgotten=pages.forgotten_ids(store))
    after = copy.deepcopy(before)
    double = _Kept()
    filed: list[tuple[dict[str, Any], str, str]] = []
    for read, pid, how in planned:
        page = after.get(pid)
        if page is None or page.get("forgotten"):
            continue
        item = pages.read_filing(read, pid)
        if pages.file(double, page, item["ref"], kind=item["kind"], via=pages.VIA_KEY,
                      standing=item["standing"], now=now, of=item["of"], text=item["text"],
                      hosts=item["hosts"]):
            filed.append((read, pid, how))
    legacy = P.legacy_hosts(store)
    live_after = [p for p in after.values() if not p.get("merged_into")
                  and not p.get("forgotten")]
    return {
        "since": start, "reads": len(rows), "url_rows": len(reads),
        "no_page": len(reads) - len(planned), "filings": filed,
        "by_page": Counter(pid for _r, pid, _h in filed),
        "by_how": Counter(how for _r, _p, how in filed),
        "names": {pid: str(p.get("name") or "") for pid, p in after.items()},
        "two_hosts_pass": sorted(str(p["id"]) for p in live_after if not P.refusal(p)
                                 and len(P._eligible_hosts(p, legacy)) >= P.HOSTS_MIN),
        "eligible_before": sorted(str(p["id"]) for p in before.values()
                                  if P.eligible(p, legacy)),
        "eligible_after": sorted(str(p["id"]) for p in after.values()
                                 if P.eligible(p, legacy)),
    }


def sample(got: dict[str, Any], n: int, seed: int) -> list[tuple[dict[str, Any], str, str]]:
    filed = list(got["filings"])
    return random.Random(seed).sample(filed, min(n, len(filed)))


def words(got: dict[str, Any], drawn: list[Any], seed: int) -> str:
    lines = [f"since {got['since']}: {got['reads']} web reads, {got['url_rows']} came back "
             f"with a host; {got['no_page']} match no page (file nowhere)",
             f"N (reads that would file) = {len(got['filings'])} "
             f"({dict(got['by_how'])}), on {len(got['by_page'])} pages:"]
    for pid, n in got["by_page"].most_common():
        lines.append(f"    {n:4}  {pid}  ({got['names'].get(pid, '')})")
    lines.append(f"pages then holding 2+ hosts AND passing the refusal: "
                 f"{len(got['two_hosts_pass'])}")
    lines.append(f"eligible (position.eligible): now {len(got['eligible_before'])}, after "
                 f"{len(got['eligible_after'])}")
    if drawn:
        lines.append(f"sample: {len(drawn)} filed reads, random.Random({seed}).sample")
        for k, (read, pid, how) in enumerate(drawn, 1):
            lines.append(f"  {k:3} {read['ref']:18} {how:6} -> {pid}  |  "
                         f"{str(read['subject'])[:110]}")
    return "\n".join(lines)


def brain_active() -> str:
    got = subprocess.run(["systemctl", "--user", "is-active", BRAIN_UNIT],
                         capture_output=True, text=True, timeout=10, check=False)
    return (got.stdout or "").strip() or "unknown"


def apply(db: str, *, expect: int, now: float) -> dict[str, Any]:
    from brain.store import Store

    from mind import pages

    word = brain_active()
    if word not in ("inactive", "failed"):
        raise SystemExit(f"refused: {BRAIN_UNIT} is {word!r}; stop the brain first: it "
                         "rewrites the page rows and its nightly pass files reads too")
    with Store.open(db) as store:
        planned = plan(store, now=now)
        if len(planned["filings"]) != int(expect):
            raise SystemExit(f"refused: the plan files {len(planned['filings'])}, not "
                             f"--expect {expect}")
        filed = pages.file_reads(store, planned["filings"], now=now)
        return {"dry_run": False, "planned": len(planned["filings"]), "filed": filed}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    ap.add_argument("--db", default=str(DB))
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--dry", action="store_true", help="the default: read and print")
    ap.add_argument("--sample", type=int, default=0, help="N filed reads to draw")
    ap.add_argument("--seed", type=int, default=863)
    ap.add_argument("--apply", action="store_true", help="write (default: dry run)")
    ap.add_argument("--expect", default=None, help="N, the dry run's filings; required to apply")
    args = ap.parse_args(argv)
    now = time.time()
    if args.apply:
        if args.dry:
            print("refused: --dry and --apply together", file=sys.stderr)
            return 2
        if args.expect is None:
            print("refused: --apply needs --expect N from the dry run", file=sys.stderr)
            return 2
        print(json.dumps(apply(args.db, expect=int(args.expect), now=now), indent=1))
        return 0
    from brain.store import Store

    with Store.open_read_only(args.db) as store:
        got = plan(store, now=now)
    drawn = sample(got, args.sample, args.seed) if args.sample else []
    if args.json:
        out = {k: v for k, v in got.items() if k != "filings"}
        out["filings"] = [{"ref": r["ref"], "page": pid, "how": how, "subject": r["subject"]}
                          for r, pid, how in got["filings"]]
        print(json.dumps({"dry_run": True, **out}, indent=1, ensure_ascii=False))
    else:
        print(words(got, drawn, args.seed))
    return 0


if __name__ == "__main__":
    sys.exit(main())
