#!/usr/bin/env python3
"""Brief 863 (b) catch-up: the web reads made since the pages existed, filed
on their subjects' pages with their hosts.

personality.md 7 (the position paragraph), and the reasoned-opinions design
sections 2 and 3. Before 863 only a goal's findings reached a page with the
hosts they were read from; every other web read (a mull's, a goal step's, an
ask's pass, a reply's lookup, a briefing turn's) was a `tool_calls` row no
filing route collected. 863 files each night's reads (`pages.collect_reads`
in the nightly pass); this files the ones made before, BY THE SAME CODE:
`pages.read_filing` (the row as a filing: its subject, its hosts, its words),
`pages.plan_reads` (route 1's subject rule, `resolve_entry`: one page, the
strongest; no page minted) and `pages.file` (the one filer, hosts stored at
filing). A read already on its page files nothing twice.

"SINCE THE PAGES EXISTED" is from the first `page.filed` ledger row.

DRY RUN IS THE DEFAULT: the store opened read-only (`Store.open_read_only`),
every filing planned through `pages.file` on copies of the pages against a
store double that keeps the rows it would append, and printed:
  - how many reads would file, and to which pages;
  - how many pages would then hold two hosts or more AND pass 863's
    refusal (by share);
  - THE CENSUS, by `position.eligible` (want's own rule for a new
    formation): pages eligible before 863 (the old refusal: any one fact
    about him, or most rows told), after (a) alone, after (a)+(b).

`--apply --expect N` (N, the dry run's filings) is REFUSED while
`brain.service` is active (`systemctl --user is-active`: the brain rewrites
page rows and the nightly pass would race it); with the brain stopped it
re-plans, refuses unless the plan is still N, and files through
`pages.file_reads`. No row is deleted.

USAGE
    tools/catch_up_863_file_hosts.py [--db PATH] [--json] [--apply --expect N]
"""

from __future__ import annotations

import argparse
import copy
import json
import subprocess
import sys
import time
from collections import Counter
from pathlib import Path
from typing import Any

DB = Path.home() / ".local/share/hexapod/hexapod.db"
BRAIN_UNIT = "brain.service"


class _Kept:
    """A store double for the dry run's `pages.file`: the ledger rows it
    would append are kept here, nothing is written."""

    def __init__(self) -> None:
        self.rows: list[dict[str, Any]] = []

    def append(self, table: str, row: dict[str, Any], *, writer: str) -> int:
        self.rows.append({"table": table, "row": row, "writer": writer})
        return len(self.rows)


def since(store: Any) -> str:
    """The first `page.filed` row's stamp: when the pages started."""
    from mind import pages

    got = store.read_sql(
        "SELECT min(ts) FROM ledger WHERE source=? AND json_extract(json,'$.event')=?",
        (pages.LEDGER_SOURCE, pages.EV_FILED))
    return str(got[0][0]) if got and got[0][0] else ""


def old_refusal(page: dict[str, Any]) -> str:
    """The refusal before 863, for the census's "before" column only."""
    from mind import pages
    from mind import position as P

    if page.get("forgotten"):
        return P.WHY_FORGOTTEN
    kept = pages.members(page, held=pages.HELD_KEPT)
    if any(str(m.get("kind") or "") == pages.K_FACT
           and pages.fact_who(m.get("ref")) == pages.PRIMARY for m in kept):
        return "a fact about him"
    told = sum(1 for m in kept if str(m.get("standing") or "") == pages.TOLD)
    if kept and told > 0.5 * len(kept):
        return "most told"
    return ""


def _eligible(all_pages: list[dict[str, Any]], legacy: Any, *, old: bool = False
              ) -> list[str]:
    from mind import position as P

    out = []
    for page in all_pages:
        if old:
            if page.get("merged_into") or page.get("forgotten") or isinstance(
                    page.get(P.FIELD), dict) or old_refusal(page):
                continue
            hosts = P._eligible_hosts(page, legacy)
            tried = page.get(P.TRIED_FIELD) if isinstance(page.get(P.TRIED_FIELD),
                                                          dict) else None
            if tried is not None and set(hosts) <= set(tried.get("hosts") or ()):
                continue
            if len(hosts) >= P.HOSTS_MIN:
                out.append(str(page["id"]))
        elif P.eligible(page, legacy):
            out.append(str(page["id"]))
    return sorted(out)


def plan(store: Any, *, now: float | None = None) -> dict[str, Any]:
    """Every read since the pages started, as it would file; the pages after;
    the census. Reads only."""
    from mind.common import epoch

    from mind import interests, pages
    from mind import position as P
    from mind import subject as _subject

    now = time.time() if now is None else float(now)
    start = since(store)
    reads = pages.read_rows(store, start=epoch(start) if start else None)
    filings = [f for f in (pages.read_filing(r) for r in reads) if f is not None]
    state = interests.load(store)
    planned = pages.plan_reads(state, filings,
                               lexicon=_subject.lexicon(store, interests_state=state),
                               forgotten=pages.forgotten_ids(store))
    before = {str(p["id"]): p for p in pages.all_pages(store)}
    after = copy.deepcopy(before)
    double = _Kept()
    filed: list[tuple[dict[str, Any], str]] = []
    for item, pid in planned:
        page = after.get(pid)
        if page is None:
            entry = interests.by_id(state, pid) or {}
            page = after[pid] = pages.empty_page(
                pid, name=str(entry.get("topic") or ""), kind=interests.kind_of(entry))
        if page.get("forgotten"):
            continue
        if pages.file(double, page, item["ref"], kind=item["kind"], via=pages.VIA_KEY,
                      standing=item["standing"], now=now, of=item["of"], text=item["text"],
                      hosts=item["hosts"]):
            filed.append((item, pid))
    legacy = P.legacy_hosts(store)
    pages_now, pages_after = list(before.values()), list(after.values())
    two_hosts_pass = sorted(
        str(p["id"]) for p in pages_after
        if not p.get("merged_into") and not p.get("forgotten") and not P.refusal(p)
        and len(P._eligible_hosts(p, legacy)) >= P.HOSTS_MIN)
    return {
        "since": start, "reads": len(reads), "url_rows": len(filings),
        "no_page": len(filings) - len(planned), "filings": filed,
        "by_page": Counter(pid for _f, pid in filed),
        "names": {pid: str(after[pid].get("name") or "") for _f, pid in filed},
        "two_hosts_pass_a": two_hosts_pass,
        "eligible_before": _eligible(pages_now, legacy, old=True),
        "eligible_after_a": _eligible(pages_now, legacy),
        "eligible_after_ab": _eligible(pages_after, legacy),
        "hosts_after": {str(p["id"]): P._eligible_hosts(p, legacy) for p in pages_after
                        if str(p["id"]) in set(two_hosts_pass)},
    }


def words(got: dict[str, Any]) -> str:
    lines = [f"since {got['since']}: {got['reads']} web reads, {got['url_rows']} came back "
             f"with a host; {got['no_page']} on no page's subject (file nowhere)",
             f"N (reads that would file) = {len(got['filings'])}, on "
             f"{len(got['by_page'])} pages:"]
    for pid, n in got["by_page"].most_common():
        lines.append(f"    {n:4}  {pid}  ({got['names'].get(pid, '')})")
    lines.append(f"pages then holding 2+ hosts AND passing 863's refusal: "
                 f"{len(got['two_hosts_pass_a'])}")
    for pid in got["two_hosts_pass_a"]:
        hosts = got["hosts_after"].get(pid) or []
        lines.append(f"    {pid}: {len(hosts)} hosts")
    lines.append(f"eligible (position.eligible): before 863 {len(got['eligible_before'])}, "
                 f"after (a) alone {len(got['eligible_after_a'])}, after (a)+(b) "
                 f"{len(got['eligible_after_ab'])}")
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
        got = pages.file_reads(store, [f for f, _pid in planned["filings"]], now=now)
        return {"dry_run": False, "planned": len(planned["filings"]), **got}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    ap.add_argument("--db", default=str(DB))
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--dry", action="store_true", help="the default: read and print")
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
    if args.json:
        out = {k: v for k, v in got.items() if k != "filings"}
        out["filings"] = [{"ref": f["ref"], "page": pid, "hosts": f["hosts"]}
                          for f, pid in got["filings"]]
        print(json.dumps({"dry_run": True, **out}, indent=1, ensure_ascii=False))
    else:
        print(words(got))
    return 0


if __name__ == "__main__":
    sys.exit(main())
