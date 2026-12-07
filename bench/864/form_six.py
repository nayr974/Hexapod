"""864 rider 2 bench (uncollected): ONE FORM call of the new verdict line per page,
on gx10-1, the store read-only. The messages are the pass's own
(`position.form_messages` over `source_rows`, `own_rows`, `care_lines`,
`state_lines_of`, the soul from `bootstrap.soul_section`); the other side's
search is NOT run (hits empty: "the search found nothing"). Tier A from the
brain's env file, ONE NAME PER READ by a non-executing parser; session id
`bench-864`, never the robot's. Nothing is written.

    python bench/864/form_six.py
"""
import asyncio
import json
import time
from pathlib import Path

from brain.context import bootstrap
from brain.gateway import GatewayConfig, JsonRequest, ModelGateway, TierConfig
from brain.store import Store
from brain.turn import sampling

from mind import position as P

DB = Path.home() / ".local/share/hexapod/hexapod.db"
ENV = Path.home() / ".config/hexapod/brain.env"
PAGES = ["gaming-boat", "desk-display", "whether-the-hard-manager-line-he-struggled-with",
         "fix-you", "mofi-records", "coastal-animals-octopus-otter-porpoise"]


def env_value(name: str) -> str:
    for line in ENV.read_text().splitlines():
        text = line.strip().removeprefix("export ").strip()
        if text.startswith(f"{name}="):
            return text.split("=", 1)[1].strip().strip('"').strip("'")
    return ""


async def main() -> None:
    url, model = env_value("BRAIN_TIER_A_URL"), env_value("BRAIN_TIER_A_MODEL")
    key = env_value("BRAIN_TIER_A_KEY")
    root = env_value("BRAIN_PROMPTS_ROOT") or str(Path.home() / "Repos/Hexapod/prompts")
    tier = TierConfig(base_url=url, served_model_name=model or "tier-a", api_key=key)
    gw = ModelGateway(GatewayConfig(a=tier, b=tier))
    files = bootstrap.load_bootstrap(root, state_dir=Path.home() / ".local/share/hexapod")
    soul = bootstrap.soul_section(files)
    print(f"tier a {url} soul chars {len(soul)}", flush=True)
    now = time.time()
    with Store.open_read_only(DB) as store:
        legacy = P.legacy_hosts(store)
        for pid in PAGES:
            from mind import pages
            page = pages.load_page(store, pid)
            rows = P.source_rows(store, page, legacy=legacy)
            own = P.own_rows(store, page, legacy=legacy)
            care = P.care_lines(store, page)
            msgs = P.form_messages(page, rows, [], P.opposing_query(page), self_block=soul,
                                   care=care, state=P.state_lines_of(store, now), own=own)
            reply = await gw.complete_json(JsonRequest(
                tier="a", priority=1, deadline_s=180.0, messages=msgs, schema=P.FORM_SCHEMA,
                schema_name="position_form", max_tokens=P.FORM_MAX_TOKENS,
                **sampling.request_kwargs(sampling.THINKING),
                tags={"consumer": "bench.864.form", "session_id": "bench-864"}))
            held = (page.get(P.FIELD) or {}).get("claim") if page else None
            print(json.dumps({"page": pid, "rows": len(rows), "own": len(own),
                              "verdict": (reply or {}).get("verdict"),
                              "claim": (reply or {}).get("claim"), "held_claim": held},
                             ensure_ascii=False), flush=True)


asyncio.run(main())
