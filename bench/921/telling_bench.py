#!/usr/bin/env python3
"""BRIEF 921 bench: four never-raised items worded with the new frame.

Builds the REAL frame (the repo's own code: `telling.he_knows_of`,
`telling.he_knows_lines`, `telling.ground_lines`, `l4.words_frame`, the
remark's `submit.DIRECTIVE`) for four items that were never raised with him,
calls Tier A once per item through the repo's gateway client
(`ModelGateway.complete`) on a BENCH session id, and prints each reply
verbatim. Reads no store, writes nothing, touches no live session.

Run on gx10-1 from a checkout of review/921 (Tier A's port and served name
from the live argv):

  /home/ryan/repos/Hexapod/.venv/bin/python -I bench/921/telling_bench.py \
    --base-url http://127.0.0.1:<port>/v1 --model <served name>

Add --frames to print each frame before its line.
"""

from __future__ import annotations

import argparse
import asyncio
import pathlib
import sys
import time

#: The checkout's own src dirs first, so the run reads this tree's code even
#: under `python -I` (which drops PYTHONPATH) and never an installed package.
_REPO = pathlib.Path(__file__).resolve().parents[2]
for _src in ("perception/src", "body/src", "mind/src", "brain/src"):
    sys.path.insert(0, str(_REPO / _src))

from brain.gateway.gateway import ModelGateway  # noqa: E402
from brain.gateway.types import CompletionRequest, GatewayConfig, TierConfig  # noqa: E402
from brain.social import l4, submit  # noqa: E402

from mind import telling  # noqa: E402

SESSION = "bench-921"
assert SESSION != "reachy"
DAY = 86400.0

#: The four items: the live 17:29:04Z one (item a39bb0ff69ceb301, its one
#: ground finding 9338848), and three never-raised shapes.
ITEMS = [
    {"name": "against-the-day", "origin": "topic", "subject": "Against the Day",
     "store_key": "curiosity.about-against-the-day-novel-how-was-against-the",
     "note": "How was Against the Day received when it came out?",
     "ground": ("The prize half of the reception story, and a correction to it. Against "
                "the Day was not shortlisted for anything in 2007 and won no prize; the "
                "reviews were split. The line crediting it as a finalist for the "
                "Rosenthal award came from a bookseller blurb that had copied it from "
                "The Crying of Lot 49's blurb; the blurb was wrong.",
                "https://www.bookcritics.org/", 1.0)},
    {"name": "news-feed", "origin": "feed", "subject": "feed story",
     "store_key": "feed.b21c", "note": (
         "ESA says the Rosalind Franklin rover will launch in 2028 on a NASA-built "
         "landing platform, after the original Russian lander was dropped in 2022."),
     "ground": ("ESA confirmed a 2028 launch for the Rosalind Franklin rover; NASA "
                "supplies the landing engines and heater units.",
                "https://www.esa.int/", 0.2)},
    {"name": "research-finding", "origin": "found", "subject": "octopus arms taste",
     "store_key": "found.o77", "note": (
         "Octopus suckers carry chemotactile receptors, so an arm tastes what it "
         "touches and can decide on its own whether to grab it."),
     "ground": ("Chemotactile receptors in octopus suckers let each arm taste by touch; "
                "the arm's own nerve cord acts on it before the brain does.",
                "https://www.cell.com/", 0.6)},
    {"name": "project-result", "origin": "goal", "subject": "how radio drama sound was made",
     "store_key": "goal.finding.g12#3", "note": (
         "Finished a project of mine on old radio sound: the 1938 War of the Worlds "
         "used a bathroom for the echo of the Martian cylinder's lid."),
     "ground": ("The 1938 broadcast's sound man unscrewed a jar lid in a bathroom for "
                "the cylinder opening, for the echo.",
                "https://www.otrr.org/", 1.4)},
]


def frame_of(item: dict, now: float) -> str:
    text, source, days_ago = item["ground"]
    ground = telling.Ground(standing=telling.FOUND, text=text, source=source,
                            at=now - days_ago * DAY)
    row = {"id": item["name"], "origin": item["origin"], "subject": item["subject"],
           "store_key": item["store_key"]}
    #: Never raised: no turn of his, no line of its own, no position held.
    stamp = telling.he_knows_of(row, turns=[], about=item["subject"], note=item["note"],
                                page=None, rode={})
    assert stamp["kind"] == telling.NEVER_RAISED, stamp
    return l4.words_frame(
        subject=item["subject"], origin=item["origin"], why="gate", note=item["note"],
        store_key=item["store_key"], grounds=telling.ground_lines([ground]),
        form=telling.TELL,
        he_knows=telling.he_knows_lines(stamp, origin=item["origin"], grounds=[ground]))


async def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base-url", required=True)
    ap.add_argument("--model", required=True)
    ap.add_argument("--temperature", type=float, default=0.7)
    ap.add_argument("--frames", action="store_true")
    args = ap.parse_args()
    cfg = GatewayConfig(a=TierConfig(base_url=args.base_url, served_model_name=args.model),
                        b=TierConfig(base_url=args.base_url, served_model_name=args.model))
    now = time.time()
    async with ModelGateway(cfg) as gw:
        for i, item in enumerate(ITEMS, 1):
            frame = frame_of(item, now)
            if args.frames:
                print(f"--- frame {i} ({item['name']}) ---\n{frame}\n")
            got = await gw.complete(CompletionRequest(
                tier="a", priority=0, deadline_s=120.0, thinking=False,
                messages=[{"role": "system", "content": frame},
                          {"role": "user", "content": submit.DIRECTIVE}],
                max_tokens=300, temperature=args.temperature,
                tags={"consumer": "bench", "session": SESSION, "run_id": f"bench-921-{i}"}))
            print(f"[{i}] {item['name']} ({item['origin']}):\n{got.text.strip()}\n", flush=True)


if __name__ == "__main__":
    asyncio.run(main())
