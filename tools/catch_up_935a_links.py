#!/usr/bin/env python3
"""Brief 935a: the links held now whose ground is gone, withdrawn by row.

personality.md 7.2 (topic pages; decision 330). A LINK FOLLOWS ITS GROUND
(`mind.page_links.ground_left`): a SHARED link stands only on a row still
kept on both pages; any other link (the writer's, a goal's) only on a cited
row still on either page and unfiled from neither. From 935a on, `unfile`
withdraws such a link as it happens; the links held before it are cleared
here. No model is called.

The DEFAULT IS A DRY RUN: the store opened READ-ONLY (`Store.open_read_only`);
it prints the counts held and withdrawn by route, links per page before and
after (median, p90, top ten), and up to thirty withdrawn verbatim with their
refs; it writes the plan (`--plan`).

`--apply --plan P --expect N` withdraws the plan BY ROW
(`page_links.settle_pair`, a guarded writer): each side moved to
`retracted_links` (nothing deleted), ONE `page.link_withdrawn` row a pair
with `RULE`. IDEMPOTENT: a pair no longer held is skipped. REFUSED while
`brain.service` is active (run it between the stop and the start).

USAGE
    tools/catch_up_935a_links.py [--db PATH] [--plan PATH]          # dry run
    tools/catch_up_935a_links.py --apply --plan PATH --expect N
"""

from __future__ import annotations

import argparse
import json
import statistics
import subprocess
import sys
import time
from collections import Counter
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

DB = Path.home() / ".local/share/hexapod/hexapod.db"
BRAIN_UNIT = "brain.service"
PLAN = Path("catch_up_935a_plan.json")
EXAMPLES = 30
RULE = "ground_gone_935a"
WHY = "its ground is gone (brief 935a)"


def held(store: Any) -> dict[str, Any]:
    """Every kept link between two live pages, by pair: `{pairs: [{a, b,
    route, refs, gone}], per_page: {pid: n}, names}`. Reads only."""
    from mind import page_links, pages

    rows = {str(p["id"]): p for p in pages.all_pages(store) if page_links.live(p)}
    out: list[dict[str, Any]] = []
    seen: set[tuple[str, str]] = set()
    per_page: Counter[str] = Counter()
    for pid in sorted(rows):
        for link in rows[pid].get("links") or ():
            oid = str(link.get("to")) if isinstance(link, Mapping) else ""
            if oid not in rows:
                continue
            per_page[pid] += 1
            pair = (min(pid, oid), max(pid, oid))
            if pair in seen:
                continue
            seen.add(pair)
            twin = page_links.link_of(rows[oid], pid) or {}
            refs = list(dict.fromkeys(str(r) for r in (*(link.get("refs") or ()),
                                                       *(twin.get("refs") or ()))))
            whole = {**link, "refs": refs}
            out.append({"a": pair[0], "b": pair[1], "route": str(link.get("source") or ""),
                        "refs": refs,
                        "gone": not page_links.ground_left(whole, rows[pair[0]], rows[pair[1]])})
    return {"pairs": out, "per_page": dict(per_page),
            "names": {k: str(v.get("name") or k) for k, v in rows.items()}}


def _spread(per_page: Mapping[str, int], names: Mapping[str, str]) -> str:
    counts = sorted(v for v in per_page.values() if v > 0)
    if not counts:
        return "none"
    p90 = counts[min(len(counts) - 1, int(round(0.9 * (len(counts) - 1))))]
    top = sorted(((k, v) for k, v in per_page.items() if v > 0),
                 key=lambda kv: (-kv[1], kv[0]))[:10]
    return (f"pages {len(counts)}, median {statistics.median(counts)}, p90 {p90}, top ten "
            + ", ".join(f"{names.get(k, k)} {v}" for k, v in top))


def report(got: Mapping[str, Any]) -> list[str]:
    pairs, names = got["pairs"], got["names"]
    by_route = Counter((p["route"], p["gone"]) for p in pairs)
    after: Counter[str] = Counter(got["per_page"])
    for p in pairs:
        if p["gone"]:
            after[p["a"]] -= 1
            after[p["b"]] -= 1
    out = [f"links held: {len(pairs)} pairs; withdrawn {sum(p['gone'] for p in pairs)}"]
    for route in sorted({p["route"] for p in pairs}):
        out.append(f"{route or '-'}: held {by_route[(route, False)] + by_route[(route, True)]}, "
                   f"withdrawn {by_route[(route, True)]}")
    out.append("links per page before: " + _spread(got["per_page"], names))
    out.append("links per page after:  " + _spread(after, names))
    some = [p for p in pairs if p["gone"]][:EXAMPLES]
    out.append(f"--- withdrawn ({sum(p['gone'] for p in pairs)}; {len(some)} shown)")
    for p in some:
        out.append(json.dumps({"a": names.get(p["a"], p["a"]), "b": names.get(p["b"], p["b"]),
                               "route": p["route"], "refs": p["refs"]}, ensure_ascii=False))
    return out


def plan_of(got: Mapping[str, Any]) -> list[dict[str, Any]]:
    return [{"a": p["a"], "b": p["b"], "route": p["route"], "refs": p["refs"]}
            for p in got["pairs"] if p["gone"]]


def apply_plan(store: Any, plan: Sequence[Mapping[str, Any]], *, now: float) -> dict[str, int]:
    from mind import page_links

    done: Counter[str] = Counter()
    for p in plan:
        changed = page_links.settle_pair(store, str(p["a"]), str(p["b"]), keep=False, why=WHY,
                                         refs=[str(r) for r in p.get("refs") or ()],
                                         rule=RULE, now=now)
        done["withdrawn" if changed else "skipped"] += 1
    return dict(done)


def brain_active() -> str:
    got = subprocess.run(["systemctl", "--user", "is-active", BRAIN_UNIT],
                         capture_output=True, text=True, timeout=10, check=False)
    return (got.stdout or "").strip() or "unknown"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    ap.add_argument("--db", default=str(DB))
    ap.add_argument("--plan", default=str(PLAN))
    ap.add_argument("--apply", action="store_true", help="withdraw the plan (default: dry run)")
    ap.add_argument("--expect", default=None, help="N, the dry run's plan size; with --apply")
    args = ap.parse_args(argv)
    from brain.store import Store

    if args.apply:
        if args.expect is None:
            print("refused: --apply needs --expect N from the dry run", file=sys.stderr)
            return 2
        plan = json.loads(Path(args.plan).read_text())
        if len(plan) != int(args.expect):
            print(f"refused: the plan holds {len(plan)}, not {args.expect}", file=sys.stderr)
            return 2
        word = brain_active()
        if word not in ("inactive", "failed"):
            print(f"refused: {BRAIN_UNIT} is {word!r}; stop the brain first", file=sys.stderr)
            return 2
        with Store.open(args.db) as store:
            print(json.dumps(apply_plan(store, plan, now=time.time())))
        return 0
    with Store.open_read_only(args.db) as store:
        got = held(store)
    print("\n".join(report(got)))
    plan = plan_of(got)
    Path(args.plan).write_text(json.dumps(plan, ensure_ascii=False))
    print(f"plan ({len(plan)} pairs) written to {args.plan}; apply: --apply "
          f"--plan {args.plan} --expect {len(plan)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
