#!/usr/bin/env python3
"""Brief 947a, THE JOIN's replay against its own bar. READ-ONLY.

docs/research/taste-depth-design-2026-12-11.md 3.1 Part A (items 3, 4, 6, 7
and the Bar); planning's ruling on the form (12-11): A CODE TIE FIRST, THE
JUDGE ONLY REFUSES (`mind.taste_join`).

For each pair `{a_key, b_key}` of the pairs file (a JSON object `item ->
{a_key, b_key, ...}`, or a list of `{item, a_key, b_key}`; any other member
is ignored), from the store opened READ-ONLY (`Store.open_read_only`):

  1. both rows found among the held tastes (`taste_origin.held`; a key is a
     held row's key, or `what<TAB>key` as the 945 journal writes it, a taste
     row before an opinion of the same key);
  2. THE TIE, in code: the recall embedder's vector of every held label
     (`BgeSmallEmbedder`), each row's six nearest other labels, the pair's
     cosine; tied when each is inside the other's six and the cosine is at
     or over `TASTE_TIE_COSINE`;
  3. THE SIGN, in code: the stored signs, settled by the full pass's
     `shown_sign` (`--full-pass JOURNAL`, the 945 full pass's journal) when
     given;
  4. only a tied, same-signed pair is put to the judge (Tier A, the brain's
     `taste_verdict.judge_join`, both rows' evidence exchanges, the bench
     session `SESSION`, never the robot's; the cap is `cap_of` the schema);
  5. WOULD JOIN: the tie, the sign and the judge's standing `same`.

Written per item to `--out`: the keys and labels, `cosine`, `a_in_b_top`,
`b_in_a_top`, `sign`, `tie` (`tied`, `why` when out), `judge` (verdict,
reason, cited grounds, refused; null when not asked) and `would_join`.
NOTHING IS WRITTEN TO THE STORE; no join is made.

Tier A: `--url`, else `BRAIN_TIER_A_URL` read (one name, a non-executing
parser) from `--env`, else `http://127.0.0.1:18300/v1`. The evidence reads
the robot's live session (`BRAIN_SESSION_ID` in `--env`, else the loop's
default) -- a read, never a turn.

USAGE
    tools/replay_947_joins.py --pairs key.json --out joins.json
        [--full-pass catch_up_945_full.jsonl] [--db PATH] [--env PATH] [--url URL]
        [--deadline S]
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Any

DB = Path.home() / ".local/share/hexapod/hexapod.db"
ENV = Path.home() / ".config/hexapod/brain.env"
URL = "http://127.0.0.1:18300/v1"
#: The bench session every call carries (CLAUDE.md: never the robot's).
SESSION = "bench947a-joins"
CONSUMER = "tools.replay_947_joins"
DEADLINE_S = 60.0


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
    """The brain's own gateway client on Tier A's address."""
    from brain.gateway import GatewayConfig, ModelGateway, TierConfig

    url = args.url or env_value(args.env, "BRAIN_TIER_A_URL") or URL
    tier = TierConfig(base_url=url,
                      served_model_name=env_value(args.env, "BRAIN_TIER_A_MODEL") or "tier-a",
                      api_key=env_value(args.env, "BRAIN_TIER_A_KEY"))
    return ModelGateway(GatewayConfig(a=tier, b=tier))


def live_session(env: str | Path) -> str:
    from brain.mind_loop.loop import MindConfig

    return env_value(env, "BRAIN_SESSION_ID") or MindConfig().session_id


def embedder() -> Callable[[Sequence[str]], list[list[float]]]:
    """The recall embedder's encode (bge-small, CPU)."""
    from brain.gateway.embed import BgeSmallEmbedder

    return BgeSmallEmbedder().encode


def read_pairs(path: str | Path) -> dict[str, dict[str, str]]:
    """`item -> {a_key, b_key}` from an object or a list; other members dropped."""
    got = json.loads(Path(path).read_text(encoding="utf-8"))
    rows = got.items() if isinstance(got, Mapping) else \
        ((str(r.get("item")), r) for r in got if isinstance(r, Mapping))
    return {str(item): {"a_key": str(r.get("a_key") or ""), "b_key": str(r.get("b_key") or "")}
            for item, r in rows if isinstance(r, Mapping)}


def read_shown(path: str | Path | None) -> dict[str, str]:
    """The full pass's `shown_sign` by journal key (`what<TAB>key`)."""
    out: dict[str, str] = {}
    if not path:
        return out
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        try:
            got = json.loads(line)
        except ValueError:
            continue
        if isinstance(got, dict) and isinstance(got.get("result"), dict) and got.get("key"):
            out[str(got["key"])] = str(got["result"].get("shown_sign") or "")
    return out


def journal_key(item: Mapping[str, Any]) -> str:
    return f"{item['what']}\t{item['key']}"


def index(held: Sequence[Mapping[str, Any]]) -> dict[str, Mapping[str, Any]]:
    """Held items by journal key, and by bare key (a taste row first)."""
    out: dict[str, Mapping[str, Any]] = {journal_key(i): i for i in held}
    for what in ("taste", "opinion"):
        for i in held:
            if i["what"] == what:
                out.setdefault(str(i["key"]), i)
    return out


async def replay(store: Any, gateway: Any, pairs: Mapping[str, Mapping[str, str]], *,
                 embed: Callable[[Sequence[str]], Sequence[Sequence[float]]],
                 session_id: str, shown: Mapping[str, str] | None = None,
                 deadline_s: float = DEADLINE_S) -> dict[str, Any]:
    """Every pair: the tie and the sign in code, the judge only on a pair
    they offer. Reads only."""
    from brain.mind_loop.taste_verdict import judge_join

    from mind import taste_join, taste_origin

    shown = shown or {}
    held = taste_origin.held(store)
    by_key = index(held)
    labels = sorted({str(i["target"]) for i in held})
    vectors = dict(zip(labels, embed(labels), strict=True)) if labels else {}
    near = taste_join.neighbours(labels, [vectors[label] for label in labels])
    items: dict[str, Any] = {}
    for name, pair in pairs.items():
        a, b = by_key.get(pair["a_key"]), by_key.get(pair["b_key"])
        row: dict[str, Any] = {"a_key": pair["a_key"], "b_key": pair["b_key"],
                               "a_label": a and a["target"], "b_label": b and b["target"],
                               "cosine": None, "a_in_b_top": False, "b_in_a_top": False,
                               "sign": None, "tie": None, "judge": None, "would_join": False}
        items[name] = row
        if a is None or b is None:
            row["tie"] = {"tied": False, "why": "a key is not a held row"}
            continue
        tied = taste_join.tie(a["target"], b["target"], vectors, near)
        signs = taste_join.sign_check(int(a["polarity"]), int(b["polarity"]),
                                      a_shown=shown.get(journal_key(a)),
                                      b_shown=shown.get(journal_key(b)))
        ok, why = taste_join.offer(tied, signs)
        row.update(cosine=tied["cosine"], a_in_b_top=tied["a_in_b_top"],
                   b_in_a_top=tied["b_in_a_top"], sign=signs,
                   tie={"tied": tied["tied"], "why": tied["why"]}, offered=ok,
                   out_why=why)
        if not ok:
            continue
        rows = taste_join.pair_rows(
            taste_origin.gather(store, target=a["target"], session_id=session_id, ref=a["ref"]),
            taste_origin.gather(store, target=b["target"], session_id=session_id, ref=b["ref"]))
        try:
            result = await judge_join(gateway.complete_json, a, b, rows,
                                      tags={"consumer": CONSUMER, "session": SESSION},
                                      deadline_s=deadline_s)
        except Exception as exc:  # noqa: BLE001 - a failed call is reported, never a join
            result = {"verdict": None, "reason": "", "grounds": [], "refused": "",
                      "failed": f"{type(exc).__name__}: {exc}"[:200]}
        row["judge"] = {k: result.get(k) for k in (
            "verdict", "reason", "grounds", "refused", "asked", "failed") if k in result}
        row["would_join"] = taste_join.joins(result)
    counts = {"pairs": len(items),
              "offered": sum(1 for r in items.values() if r.get("offered")),
              "would_join": sum(1 for r in items.values() if r["would_join"])}
    return {"dry_run": True, "tie_cosine": taste_join.TASTE_TIE_COSINE,
            "top_k": taste_join.TIE_TOP_K, "held_labels": len(labels), "counts": counts,
            "items": items}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    ap.add_argument("--pairs", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--full-pass", default="", help="the 945 full pass's journal (shown_sign)")
    ap.add_argument("--db", default=str(DB))
    ap.add_argument("--env", default=str(ENV))
    ap.add_argument("--url", default="")
    ap.add_argument("--deadline", type=float, default=DEADLINE_S)
    args = ap.parse_args(argv)

    from brain.store import Store

    with Store.open_read_only(args.db) as store:
        got = asyncio.run(replay(store, gateway_from(args), read_pairs(args.pairs),
                                 embed=embedder(), session_id=live_session(args.env),
                                 shown=read_shown(args.full_pass),
                                 deadline_s=args.deadline))
    Path(args.out).write_text(json.dumps(got, indent=2, ensure_ascii=False) + "\n",
                              encoding="utf-8")
    print(json.dumps(got["counts"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
