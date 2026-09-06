"""Task 14 Part C: the appraiser's JSON contract, checked live on Tier A.

Sends N briefs through the same code path the `mind_appraise` job uses --
`brain.mind_loop.appraise.appraise` over the real `ModelGateway` -- and records
what came back, whether it satisfied `validate`, the latency and the tokens.

The briefs are RRRobot's held-out eval bank at `fae7481`
(`workspace-engines/scripts/inner_voice_evals/holdout.json`, 16 unseen
scenarios). That bank is the only appraiser corpus in RRRobot; it carries
`ideal_drive` / `ideal_suggest` / `ideal_salience` per scenario but NO recorded
model outputs -- `run_eval.py --out` writes to a path outside the repo -- so
"recorded appraiser outputs" do not exist to check against, and these are
briefs to re-run rather than transcripts to replay.

    uv run python bench/14/partC/appraiser_probe.py --n 5 --out bench/14/partC/
"""

from __future__ import annotations

import argparse
import asyncio
import json
import pathlib
import subprocess
import time

from brain.gateway import GatewayConfig, ModelGateway, TierConfig
from brain.mind_loop.appraise import AppraiserConfig, appraise, load_prompt

HOLDOUT = "workspace-engines/scripts/inner_voice_evals/holdout.json"


def holdout(repo: str, commit: str) -> list[dict]:
    raw = subprocess.run(
        ["git", "-C", repo, "show", f"{commit}:{HOLDOUT}"],
        capture_output=True, check=True,
    ).stdout
    return json.loads(raw)


async def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", default=str(pathlib.Path.home() / "Repos" / "RRRobot"))
    ap.add_argument("--commit", default="fae7481")
    ap.add_argument("--n", type=int, default=5)
    ap.add_argument("--tier", default="a")
    ap.add_argument("--tier-url", default="http://127.0.0.1:8000")
    ap.add_argument("--prompts", default="prompts")
    ap.add_argument("--out", default="bench/14/partC")
    args = ap.parse_args()

    scenarios = holdout(args.repo, args.commit)[: args.n]
    prompt = load_prompt(args.prompts)
    gateway = ModelGateway(
        GatewayConfig(
            a=TierConfig(base_url=args.tier_url, served_model_name="tier-a"),
            b=TierConfig(base_url=args.tier_url, served_model_name="tier-a"),
        )
    )
    cfg = AppraiserConfig(tier=args.tier, priority=1)
    rows = []
    started = time.time()
    for scenario in scenarios:
        verdict, telemetry = await appraise(
            gateway, scenario["brief"], prompt=prompt, config=cfg
        )
        rows.append(
            {
                "id": scenario["id"],
                "title": scenario["title"],
                "ideal": {
                    "salience": scenario.get("ideal_salience"),
                    "drive": scenario.get("ideal_drive"),
                    "suggest": scenario.get("ideal_suggest"),
                },
                "got": verdict.as_dict() if verdict else None,
                "contract_ok": verdict is not None,
                "telemetry": telemetry,
            }
        )
        got = rows[-1]["got"] or {}
        print(
            f"{scenario['id']:<14} ok={rows[-1]['contract_ok']!s:<5} "
            f"sal={got.get('salience')} drive={got.get('drive')} "
            f"suggest={got.get('suggest')} {telemetry.get('latency_ms')} ms"
        )
    await gateway.aclose()
    summary = {
        "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "tier": args.tier,
        "url": args.tier_url,
        "prompt_chars": len(prompt),
        "n": len(rows),
        "contract_ok": sum(1 for r in rows if r["contract_ok"]),
        "drive_match": sum(
            1 for r in rows if r["got"] and r["got"]["drive"] == r["ideal"]["drive"]
        ),
        "suggest_match": sum(
            1 for r in rows if r["got"] and r["got"]["suggest"] == r["ideal"]["suggest"]
        ),
        "wall_s": round(time.time() - started, 2),
        "latency_ms": sorted(
            r["telemetry"].get("latency_ms") or 0 for r in rows
        ),
        "rows": rows,
    }
    out = pathlib.Path(args.out) / "appraiser-probe.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(summary, indent=1), encoding="utf-8")
    print(json.dumps({k: v for k, v in summary.items() if k != "rows"}, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
