#!/usr/bin/env python3
"""Brief 935 (c): the links held now, put through the new judgement.

personality.md 7.2 (topic pages; decision 330). Before 935 a kept row on two
pages linked them with no model (`source` shared), and a goal's page was
linked to its broad interest the same way (`source` goal). Now a link exists
only when the writer judged that the two pages' subjects connect, citing a
ground that exists (`mind.page_links.judge_verdict`, the writer's rule). Each held shared or
goal link not yet judged is put through ONE call (`judge_pair`: the two
cards and the grounds, `page_links.judge_messages`); a vector link, judged
when kept, stays unless its ground is gone (every cited row unfiled from
either page or on neither: counted, and withdrawn with the rest).

The DEFAULT IS A DRY RUN: the store opened READ-ONLY (`Store.open_read_only`);
it prints the counts kept and withdrawn by route, the vector links whose
ground is gone, links per page before and after (median, p90, top ten), the
median ms a call, and THIRTY of each verbatim with their grounds; it writes
the plan (`--plan`).

`--apply --plan P --expect N` settles the plan BY ROW
(`page_links.settle_pair`, a guarded writer): a withdrawn pair is moved to
`retracted_links` on both pages with ONE `page.link_withdrawn` row (nothing
deleted); a kept one is marked judged with its reason. IDEMPOTENT: a pair no
longer held is skipped. REFUSED while `brain.service` is active.

THE ENGINE: the card writer's (`brain.context.page_reads.card_call`: Tier A),
at `--url`, else `BRAIN_TIER_A_URL` read from `--env` by a non-executing
parser (one name each; nothing printed). Bench session `bench-935`.

USAGE
    tools/catch_up_935_links.py [--db PATH] [--env PATH] [--url URL] [--plan PATH]
    tools/catch_up_935_links.py --apply --plan PATH --expect N
"""

from __future__ import annotations

import argparse
import asyncio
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
ENV = Path.home() / ".config/hexapod/brain.env"
BRAIN_UNIT = "brain.service"
PLAN = Path("catch_up_935_plan.json")
#: A bench session: never his ('reachy').
SESSION = "bench-935"
CONSUMER = "pages.link_judge"
DEADLINE_S = 120.0
EXAMPLES = 30
#: The rule a catch-up withdrawal names.
RULE = "judged_935"
HELD_SOURCES = ("shared", "goal")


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


def gateway_from(args: argparse.Namespace) -> Any:
    """The brain's own gateway client at the card writer's tier (A)."""
    from brain.gateway import GatewayConfig, ModelGateway, TierConfig

    url = args.url or env_value(args.env, "BRAIN_TIER_A_URL")
    if not url:
        raise SystemExit("refused: no --url and no BRAIN_TIER_A_URL in --env")
    tier = TierConfig(base_url=url,
                      served_model_name=env_value(args.env, "BRAIN_TIER_A_MODEL") or "tier-a",
                      api_key="")
    return ModelGateway(GatewayConfig(a=tier, b=tier))


async def ask_pair(gw: Any, messages: Sequence[Mapping[str, Any]], *,
                   schema: Mapping[str, Any] | None = None, session: str = SESSION,
                   deadline_s: float = DEADLINE_S) -> tuple[Any, str, float]:
    """ONE call, the card writer's tier and sampling (JUDGING; a structured
    call carries presence 0, `JsonRequest`), bounded by `cap_of` of its
    schema (935b's by default; BRIEF 944: a person pair's carries `about`).
    `(reply, why, ms)`; never raises."""
    from brain.gateway import AMBIENT_PRIORITY, JsonRequest
    from brain.turn import sampling
    from mind.position import cap_of

    from mind import page_links

    schema = dict(schema if schema is not None else page_links.JUDGE_SCHEMA)
    request = JsonRequest(
        tier="a", priority=AMBIENT_PRIORITY, deadline_s=float(deadline_s),
        tags={"consumer": CONSUMER, "component": "bench", "session_id": session},
        messages=[dict(m) for m in messages], schema=schema,
        schema_name="link", max_tokens=cap_of(schema),
        **sampling.request_kwargs(sampling.JUDGING))
    t0 = time.monotonic()
    try:
        reply = await gw.complete_json(request)
    except Exception as exc:  # noqa: BLE001 - a failed call settles nothing
        return None, f"{type(exc).__name__}: {exc}", (time.monotonic() - t0) * 1000.0
    return reply, "", (time.monotonic() - t0) * 1000.0


def _payload(reply: Any) -> Any:
    got = getattr(reply, "payload", reply)
    return got if isinstance(got, Mapping) else getattr(reply, "data", got)


async def judge_pair(store: Any, gw: Any, a: Mapping[str, Any], b: Mapping[str, Any],
                     refs: Sequence[str], *, card_a: str = "", card_b: str = "",
                     grounds: Sequence[Mapping[str, Any]] | None = None,
                     session: str = SESSION, deadline_s: float = DEADLINE_S
                     ) -> dict[str, Any]:
    """The new judgement on one pair: `{survives, why, refs, grounds, ms,
    failed}`. BRIEF 944: a pair with a person's page is asked with
    `page_links.judge_schema`'s `about`. Writes nothing."""
    from mind import page_links

    shown = list(grounds) if grounds is not None else page_links.judge_grounds(
        store, a, b, refs)
    reply, failed, ms = await ask_pair(
        gw, page_links.judge_messages(a, b, shown, card_a=card_a, card_b=card_b),
        schema=page_links.judge_schema(a, b), session=session, deadline_s=deadline_s)
    if failed:
        return {"survives": None, "why": failed, "refs": [], "grounds": shown, "ms": ms,
                "failed": True}
    ok, why, cited = page_links.judge_verdict(_payload(reply), a, b, shown)
    return {"survives": ok, "why": why, "refs": cited, "grounds": shown, "ms": ms,
            "failed": False}


def held_pairs(store: Any) -> dict[str, Any]:
    """The held links by pair: `shared`/`goal` not yet judged (to judge), and
    `vector_gone` (judged, ground gone). `{pairs: [...], per_page: {pid: n}}`."""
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
            a, b = rows[pair[0]], rows[pair[1]]
            twin = page_links.link_of(rows[oid], pid) or {}
            refs = list(dict.fromkeys(str(r) for r in (*(link.get("refs") or ()),
                                                       *(twin.get("refs") or ()))))
            source = str(link.get("source") or "")
            if source in HELD_SOURCES and not (link.get("judged") or twin.get("judged")):
                out.append({"a": pair[0], "b": pair[1], "route": source, "refs": refs})
            elif ground_gone(refs, a, b):
                out.append({"a": pair[0], "b": pair[1], "route": "vector_gone", "refs": refs})
    return {"pairs": out, "per_page": dict(per_page), "rows": rows}


def ground_gone(refs: Sequence[str], a: Mapping[str, Any], b: Mapping[str, Any]) -> bool:
    """Every cited row (not a roll-up) unfiled from either page, or on
    neither. Pure."""
    from mind import page_links, pages

    def gone(ref: str) -> bool:
        if ref in (a.get("unfiled") or {}) or ref in (b.get("unfiled") or {}):
            return True
        return pages.member(a, ref) is None and pages.member(b, ref) is None

    real = [r for r in refs if not page_links.rollup(r, a, b)]
    return bool(real) and all(gone(r) for r in real)


async def judge_all(store: Any, gw: Any, held: Mapping[str, Any]) -> list[dict[str, Any]]:
    rows = held["rows"]
    out = []
    for p in held["pairs"]:
        if p["route"] == "vector_gone":
            out.append({**p, "verdict": "withdrawn", "why": "its ground is gone",
                        "grounds": [], "ms": None})
            continue
        got = await judge_pair(store, gw, rows[p["a"]], rows[p["b"]], p["refs"])
        verdict = "failed" if got["failed"] else ("kept" if got["survives"] else "withdrawn")
        out.append({**p, "verdict": verdict, "why": got["why"], "cited": got["refs"],
                    "grounds": got["grounds"], "ms": got["ms"]})
    return out


def _spread(per_page: Mapping[str, int], names: Mapping[str, str]) -> str:
    counts = sorted(per_page.values())
    if not counts:
        return "none"
    p90 = counts[min(len(counts) - 1, int(round(0.9 * (len(counts) - 1))))]
    top = sorted(per_page.items(), key=lambda kv: (-kv[1], kv[0]))[:10]
    return (f"pages {len(counts)}, median {statistics.median(counts)}, p90 {p90}, top ten "
            + ", ".join(f"{names.get(k, k)} {v}" for k, v in top))


def report(judged: Sequence[Mapping[str, Any]], held: Mapping[str, Any]) -> list[str]:
    rows = held["rows"]
    names = {pid: str(p.get("name") or pid) for pid, p in rows.items()}
    counts = Counter((j["route"], j["verdict"]) for j in judged)
    ms = sorted(j["ms"] for j in judged if j.get("ms") is not None)
    after: Counter[str] = Counter(held["per_page"])
    for j in judged:
        if j["verdict"] == "withdrawn":
            after[j["a"]] -= 1
            after[j["b"]] -= 1
    out = [f"held links judged: {len(judged)}; calls {len(ms)}, median ms "
           f"{round(ms[len(ms) // 2], 1) if ms else None}"]
    for route in (*HELD_SOURCES, "vector_gone"):
        out.append(f"{route}: " + ", ".join(f"{v} {counts.get((route, v), 0)}"
                                            for v in ("kept", "withdrawn", "failed")))
    out.append("links per page before: " + _spread(held["per_page"], names))
    out.append("links per page after:  " + _spread({k: v for k, v in after.items() if v > 0},
                                                   names))
    for verdict in ("kept", "withdrawn"):
        some = [j for j in judged if j["verdict"] == verdict][:EXAMPLES]
        out.append(f"--- {verdict} ({sum(1 for j in judged if j['verdict'] == verdict)}; "
                   f"{len(some)} shown)")
        for j in some:
            out.append(json.dumps({
                "a": names.get(j["a"], j["a"]), "b": names.get(j["b"], j["b"]),
                "route": j["route"], "why": j["why"], "cited": j.get("cited") or [],
                "grounds": [f"[{g['token']}] on {'+'.join(g['on']) or 'neither'}: "
                            f"{g['text'][:200]}" for g in j["grounds"]] or j["refs"]},
                ensure_ascii=False))
    return out


def plan_of(judged: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    return [{"a": j["a"], "b": j["b"], "route": j["route"], "keep": j["verdict"] == "kept",
             "why": j["why"], "refs": j.get("cited") or j["refs"]}
            for j in judged if j["verdict"] in ("kept", "withdrawn")]


def brain_active() -> str:
    got = subprocess.run(["systemctl", "--user", "is-active", BRAIN_UNIT],
                         capture_output=True, text=True, timeout=10, check=False)
    return (got.stdout or "").strip() or "unknown"


def apply_plan(store: Any, plan: Sequence[Mapping[str, Any]], *, now: float) -> dict[str, int]:
    from mind import page_links

    done = Counter()
    for p in plan:
        changed = page_links.settle_pair(
            store, str(p["a"]), str(p["b"]), keep=bool(p["keep"]), why=str(p["why"]),
            refs=[str(r) for r in p.get("refs") or ()], rule=RULE, now=now)
        done[("kept" if p["keep"] else "withdrawn") if changed else "skipped"] += 1
    return dict(done)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    ap.add_argument("--db", default=str(DB))
    ap.add_argument("--env", default=str(ENV))
    ap.add_argument("--url", default="", help="Tier A's base URL (else BRAIN_TIER_A_URL)")
    ap.add_argument("--plan", default=str(PLAN))
    ap.add_argument("--apply", action="store_true", help="settle the plan (default: dry run)")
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
    gw = gateway_from(args)
    with Store.open_read_only(args.db) as store:
        held = held_pairs(store)
        judged = asyncio.run(judge_all(store, gw, held))
    print("\n".join(report(judged, held)))
    plan = plan_of(judged)
    Path(args.plan).write_text(json.dumps(plan, ensure_ascii=False))
    print(f"plan ({len(plan)} pairs) written to {args.plan}; apply: --apply "
          f"--plan {args.plan} --expect {len(plan)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
