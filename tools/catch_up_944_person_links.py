#!/usr/bin/env python3
"""Brief 944: the held links touching a person's page, judged again.

personality.md 7.2 (decision 394): that two pages concern the same person
is not a connection between their subjects; a link to a person's page is
kept only when its ground says something about the person beyond the thing
being theirs or done by them (`mind.page_links.JUDGE_PERSON_RULE`, told for
any person's page, `pages.is_person_page`). Every held link with a person's
page on either side, judged or not and whatever its route, is put through
ONE call (`catch_up_935_links.judge_pair`: the two cards and the grounds the
pair rests on, with 944's `about`).

The DEFAULT IS A DRY RUN: the store opened READ-ONLY; it prints the counts
kept and withdrawn (and failed), the median ms a call, and THIRTY of each
with their grounds; it writes the plan (`--plan`): the withdrawals only.

`--apply --plan P --expect N` withdraws the plan BY ROW
(`page_links.settle_pair`, keep false, rule `judged_944`): each side moved
to `retracted_links` with ONE `page.link_withdrawn` row (nothing deleted). A
kept link is left as it is. IDEMPOTENT: a pair no longer held is skipped.
REFUSED while `brain.service` is active.

The engine as 935's catch-up (Tier A: `--url`, else `BRAIN_TIER_A_URL` read
from `--env` by a non-executing parser); bench session `bench-944`; each call
bounded by `--deadline`.

USAGE
    tools/catch_up_944_person_links.py [--db PATH] [--env PATH] [--url URL]
                                       [--plan PATH] [--deadline S]
    tools/catch_up_944_person_links.py --apply --plan PATH --expect N
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
import time
from collections import Counter
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))

import catch_up_935_links as C  # noqa: E402

PLAN = Path("catch_up_944_plan.json")
#: A bench session: never his ('reachy').
SESSION = "bench-944"
EXAMPLES = 30
#: The rule a withdrawal names.
RULE = "judged_944"
brain_active = C.brain_active


def held_person_pairs(store: Any) -> dict[str, Any]:
    """Every held link with a person's page on either side, by pair:
    `{pairs: [{a, b, route, refs}], rows}`. Reads only."""
    from mind import page_links, pages

    rows = {str(p["id"]): p for p in pages.all_pages(store) if page_links.live(p)}
    out: list[dict[str, Any]] = []
    seen: set[tuple[str, str]] = set()
    for pid in sorted(rows):
        for link in rows[pid].get("links") or ():
            oid = str(link.get("to")) if isinstance(link, Mapping) else ""
            pair = (min(pid, oid), max(pid, oid))
            if oid not in rows or pair in seen or not page_links.person_pair(
                    rows[pid], rows[oid]):
                continue
            seen.add(pair)
            twin = page_links.link_of(rows[oid], pid) or {}
            refs = list(dict.fromkeys(str(r) for r in (*(link.get("refs") or ()),
                                                       *(twin.get("refs") or ()))))
            out.append({"a": pair[0], "b": pair[1],
                        "route": str(link.get("source") or ""), "refs": refs})
    return {"pairs": out, "rows": rows}


async def judge_all(store: Any, gw: Any, held: Mapping[str, Any], *,
                    deadline_s: float = C.DEADLINE_S) -> list[dict[str, Any]]:
    rows = held["rows"]
    out = []
    for p in held["pairs"]:
        got = await C.judge_pair(store, gw, rows[p["a"]], rows[p["b"]], p["refs"],
                                 session=SESSION, deadline_s=deadline_s)
        verdict = "failed" if got["failed"] else ("kept" if got["survives"] else "withdrawn")
        out.append({**p, "verdict": verdict, "why": got["why"], "cited": got["refs"],
                    "grounds": got["grounds"], "ms": got["ms"]})
    return out


def report(judged: Sequence[Mapping[str, Any]], held: Mapping[str, Any]) -> list[str]:
    names = {pid: str(p.get("name") or pid) for pid, p in held["rows"].items()}
    counts = Counter(j["verdict"] for j in judged)
    ms = sorted(j["ms"] for j in judged if j.get("ms") is not None)
    out = [f"person links judged: {len(judged)}; "
           + ", ".join(f"{v} {counts.get(v, 0)}" for v in ("kept", "withdrawn", "failed"))
           + f"; calls {len(ms)}, median ms {round(ms[len(ms) // 2], 1) if ms else None}"]
    for verdict in ("kept", "withdrawn"):
        some = [j for j in judged if j["verdict"] == verdict][:EXAMPLES]
        out.append(f"--- {verdict} ({counts.get(verdict, 0)}; {len(some)} shown)")
        for j in some:
            out.append(json.dumps({
                "a": names.get(j["a"], j["a"]), "b": names.get(j["b"], j["b"]),
                "route": j["route"], "why": j["why"], "cited": j.get("cited") or [],
                "grounds": [f"[{g['token']}] on {'+'.join(g['on']) or 'neither'}: "
                            f"{g['text'][:200]}" for g in j["grounds"]] or j["refs"]},
                ensure_ascii=False))
    return out


def plan_of(judged: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """The withdrawals: a kept link is left as it is."""
    return [{"a": j["a"], "b": j["b"], "route": j["route"], "why": j["why"],
             "refs": j.get("cited") or j["refs"]}
            for j in judged if j["verdict"] == "withdrawn"]


def apply_plan(store: Any, plan: Sequence[Mapping[str, Any]], *, now: float) -> dict[str, int]:
    from mind import page_links

    done: Counter[str] = Counter()
    for p in plan:
        changed = page_links.settle_pair(
            store, str(p["a"]), str(p["b"]), keep=False, why=str(p["why"]),
            refs=[str(r) for r in p.get("refs") or ()], rule=RULE, now=now)
        done["withdrawn" if changed else "skipped"] += 1
    return dict(done)


def apply_checked(store: Any, plan: Sequence[Mapping[str, Any]]) -> int:
    """`apply_plan`, refused (2) while the brain is active; 0 when applied."""
    word = brain_active()
    if word not in ("inactive", "failed"):
        print(f"refused: {C.BRAIN_UNIT} is {word!r}; stop the brain first", file=sys.stderr)
        return 2
    print(json.dumps(apply_plan(store, plan, now=time.time())))
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    ap.add_argument("--db", default=str(C.DB))
    ap.add_argument("--env", default=str(C.ENV))
    ap.add_argument("--url", default="", help="Tier A's base URL (else BRAIN_TIER_A_URL)")
    ap.add_argument("--plan", default=str(PLAN))
    ap.add_argument("--deadline", type=float, default=C.DEADLINE_S,
                    help="seconds a call (default %(default)s)")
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
        if brain_active() not in ("inactive", "failed"):
            return apply_checked(None, plan)
        with Store.open(args.db) as store:
            return apply_checked(store, plan)
    gw = C.gateway_from(args)
    with Store.open_read_only(args.db) as store:
        held = held_person_pairs(store)
        judged = asyncio.run(judge_all(store, gw, held, deadline_s=args.deadline))
    print("\n".join(report(judged, held)))
    plan = plan_of(judged)
    Path(args.plan).write_text(json.dumps(plan, ensure_ascii=False))
    print(f"plan ({len(plan)} withdrawals) written to {args.plan}; apply: --apply "
          f"--plan {args.plan} --expect {len(plan)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
