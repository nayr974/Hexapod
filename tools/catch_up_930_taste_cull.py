#!/usr/bin/env python3
"""Brief 930 (b): the cull. The tastes held now, judged for their origin; the
caught ones retired by row. Nothing is deleted.

Decision 391, Ryan: "yes, let's cull that list - I'd rather them not be
recorded". personality.md 5.3 (tastes): the robot's likes are its own, not
mirrored. The judgement is the miner's own at the write (`mind.taste_origin`:
the evidence by row, `SCHEMA`, `check`; the request `brain.mind_loop.
taste_verdict.origin_request`): OWN, SHARED or CAUGHT, every cited row checked
to exist and be of the kind claimed; a judgement that fails the check is
REFUSED and is never a retirement.

What is judged: every `mind.taste` target not retired, and every active
`mind.opinions` row not retired (`taste_origin.held`). For a held taste its
own row and its opinion are what is being judged, so they are not its own
grounds; its evidence is his turns before its first verdict, his facts, its
own earlier lines, findings, positions and the soul.

The default is a DRY RUN: the store opened READ-ONLY (`Store.open_read_only`)
and the counts by class printed, with `--examples` (40) of each class
verbatim with their cited grounds. `--apply` judges again on the store and
RETIRES each caught one by row (`taste_origin.retire`: `retired` on the taste
row, `status: retired` on the opinion, a `taste.retired` ledger row, the
gated lines rebuilt); it is REFUSED while `brain.service` is active (the
brain holds the taste and opinion rows and would write over this).
IDEMPOTENT: a retired row is not held, so a second dry run after the apply
shows `to_retire: 0`.

Tier A: `--url`, else `BRAIN_TIER_A_URL` read (one name, a non-executing
parser) from `--env`, else `http://127.0.0.1:18300/v1` (gx10-1). Every call
is tagged with the bench session `SESSION`, never the robot's. The evidence
reads his turns in the robot's live session (`BRAIN_SESSION_ID` in `--env`,
else the loop's default) -- a read, never a turn.

USAGE
    tools/catch_up_930_taste_cull.py [--db PATH] [--env PATH] [--url URL] [--limit N]
    tools/catch_up_930_taste_cull.py --apply [--db PATH] [--env PATH] [--url URL]
"""

from __future__ import annotations

import argparse
import asyncio
import json
import subprocess
import sys
import time
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

DB = Path.home() / ".local/share/hexapod/hexapod.db"
ENV = Path.home() / ".config/hexapod/brain.env"
URL = "http://127.0.0.1:18300/v1"
BRAIN_UNIT = "brain.service"
#: The bench session the calls carry (CLAUDE.md: never the robot's).
SESSION = "bench930-taste-cull"
EXAMPLES = 40
CLASSES = ("own", "shared", "caught", "refused", "failed")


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
    """The brain's own gateway client, both tiers on Tier A's address."""
    from brain.gateway import GatewayConfig, ModelGateway, TierConfig

    url = args.url or env_value(args.env, "BRAIN_TIER_A_URL") or URL
    tier = TierConfig(base_url=url,
                      served_model_name=env_value(args.env, "BRAIN_TIER_A_MODEL") or "tier-a",
                      api_key=env_value(args.env, "BRAIN_TIER_A_KEY"))
    return ModelGateway(GatewayConfig(a=tier, b=tier))


def live_session(env: str | Path) -> str:
    from brain.mind_loop.loop import MindConfig

    return env_value(env, "BRAIN_SESSION_ID") or MindConfig().session_id


def class_of(result: Mapping[str, Any]) -> str:
    if result.get("failed"):
        return "failed"
    if result.get("refused"):
        return "refused"
    return str(result.get("origin"))


async def judge_all(store: Any, gateway: Any, items: Sequence[dict[str, Any]], *,
                    session_id: str) -> list[dict[str, Any]]:
    """One origin judgement per held taste, in order. A call that fails is
    `failed` (never a retirement)."""
    from brain.mind_loop.taste_verdict import origin_request

    from mind import taste_origin

    out = []
    for item in items:
        evidence = taste_origin.subject_evidence(store, item, session_id=session_id)
        messages = taste_origin.messages(target=item["target"], polarity=item["polarity"],
                                         line=item["line"], evidence=evidence)
        try:
            reply = await gateway.complete_json(origin_request(
                messages, tags={"consumer": "tools.catch_up_930", "session": SESSION}))
            result = taste_origin.check(reply, evidence)
        except Exception as exc:  # noqa: BLE001 - a failed call is counted, not retired
            result = {"origin": None, "grounds": [], "why": "",
                      "refused": "", "failed": f"{type(exc).__name__}: {exc}"[:200]}
        out.append({**item, "result": result})
    return out


def report(judged: Sequence[Mapping[str, Any]], *, examples: int) -> dict[str, Any]:
    by_class = {c: 0 for c in CLASSES}
    by_what: dict[str, dict[str, int]] = {}
    shown: dict[str, list[dict[str, Any]]] = {c: [] for c in CLASSES}
    for j in judged:
        c = class_of(j["result"])
        by_class[c] = by_class.get(c, 0) + 1
        sign = "gated+" if j["gated"] > 0 else "gated-" if j["gated"] < 0 else "ungated"
        what = f"taste:{sign}" if j["what"] == "taste" else "opinion"
        by_what.setdefault(what, {}).setdefault(c, 0)
        by_what[what][c] += 1
        if len(shown.setdefault(c, [])) < examples:
            r = j["result"]
            shown[c].append({"what": j["what"], "key": j["key"], "target": j["target"],
                             "polarity": j["polarity"], "line": j["line"],
                             "why": r.get("why"), "refused": r.get("refused") or None,
                             "failed": r.get("failed"),
                             "grounds": [f"{g['kind']} {g['ref']}: {g['text']}"
                                         for g in r.get("grounds") or ()]})
    return {"held": len(judged), "by_class": by_class, "by_what": by_what,
            "to_retire": by_class["caught"], "examples": shown}


def brain_active() -> str:
    got = subprocess.run(["systemctl", "--user", "is-active", BRAIN_UNIT],
                         capture_output=True, text=True, timeout=10, check=False)
    return (got.stdout or "").strip() or "unknown"


async def _run(store: Any, gateway: Any, *, apply: bool, now: float, session_id: str,
               limit: int | None, examples: int) -> dict[str, Any]:
    from mind import taste_origin

    items = taste_origin.held(store)
    if limit is not None:
        items = items[:limit]
    judged = await judge_all(store, gateway, items, session_id=session_id)
    out = {"dry_run": not apply, **report(judged, examples=examples)}
    if apply:
        out["retired"] = taste_origin.retire(store, judged, now=now)
    return out


def run(db: str, *, apply: bool, now: float, gateway: Any, session_id: str,
        limit: int | None = None, examples: int = EXAMPLES,
        active: Any = brain_active) -> dict[str, Any]:
    from brain.store import Store

    kw = {"apply": apply, "now": now, "session_id": session_id, "limit": limit,
          "examples": examples}
    if not apply:
        with Store.open_read_only(db) as store:
            return asyncio.run(_run(store, gateway, **kw))
    word = active()
    if word not in ("inactive", "failed"):
        raise SystemExit(f"refused: {BRAIN_UNIT} is {word!r}; stop the brain first: it "
                         "holds the taste and opinion rows and would write over this")
    with Store.open(db) as store:
        return asyncio.run(_run(store, gateway, **kw))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    ap.add_argument("--db", default=str(DB))
    ap.add_argument("--env", default=str(ENV))
    ap.add_argument("--url", default="")
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--limit", type=int, default=None)
    ap.add_argument("--examples", type=int, default=EXAMPLES)
    args = ap.parse_args(argv)
    print(json.dumps(run(args.db, apply=args.apply, now=time.time(),
                         gateway=gateway_from(args), session_id=live_session(args.env),
                         limit=args.limit, examples=args.examples),
                     indent=1, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
