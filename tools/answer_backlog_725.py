#!/usr/bin/env python3
"""Brief 725: the backlog of questions he has answered, judged by 725's rules.

His voice and web turns on the robot's session since the oldest open question
was born, oldest first, each judged as the live judgement now judges an
exchange (`brain.mind_loop.curiosity_answers.AnswerJudge`): the line before
his turn booked against what it asked, the rows it voiced shown first, the
open rows nearest in meaning beside them, a request of his answering nothing.

DRY RUN IS THE DEFAULT: the store is opened read-only, every vector is held
in this process, and nothing is written -- not a booking, a mint, a close nor
a ledger row (the gateway's own call rows go nowhere). It prints the counts
and every closing it WOULD make, each with his words and his turn, a row it
would mint as `(minted)`; a row is counted once, at the first turn that
closes it. `--apply` runs the same turns through the live path (`judge`,
ledger pass `backlog`): bookings, mints, closes and their facts, as the hook.

The tiers' addresses come from the brain's env file, read by the brain's own
non-executing parser (`brain.app.load_env_file`); nothing from it is printed.
Tier B's calls go through the gateway at priority 1 like the hook's.

USAGE
    tools/answer_backlog_725.py [--db PATH] [--env-file PATH] [--limit N]
                                [--apply] [--out FILE]
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import pathlib
import sys
import time

DB = pathlib.Path.home() / ".local/share/hexapod/hexapod.db"
ENV_FILE = pathlib.Path.home() / ".config/hexapod/brain.env"


def gateway(env_file: pathlib.Path):
    from brain.app import Config, load_env_file
    from brain.gateway import GatewayConfig, ModelGateway, TierConfig
    from brain.gateway.embed import default_embedder

    env = load_env_file(env_file)
    env.update(os.environ)
    cfg = Config.from_env(env)
    return ModelGateway(
        GatewayConfig(
            a=TierConfig(base_url=cfg.tier_a_url or cfg.tier_b_url,
                         served_model_name=cfg.tier_a_model),
            b=TierConfig(base_url=cfg.tier_b_url, served_model_name=cfg.tier_b_model,
                         api_key=cfg.tier_b_key)),
        embedder=default_embedder()), cfg.session_id or "reachy"


async def run(args: argparse.Namespace) -> dict:
    from brain.mind_loop.curiosity_answers import AnswerJudge
    from brain.store import Store

    gw, session = gateway(pathlib.Path(args.env_file).expanduser())
    opener = Store.open if args.apply else Store.open_read_only
    with opener(args.db) as store:
        judge = AnswerJudge(store, gw, hold=lambda: None, session_id=session)
        t0 = time.monotonic()
        report = await judge.backlog(apply=args.apply, upto=args.upto)
        report["seconds"] = round(time.monotonic() - t0, 1)
        report["dry_run"] = not args.apply
        report["counters"] = judge.health()
    return report


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    ap.add_argument("--db", default=str(DB))
    ap.add_argument("--env-file", default=str(ENV_FILE))
    ap.add_argument("--upto", type=int, default=None, help="his last turn id to judge")
    ap.add_argument("--apply", action="store_true", help="write (default: dry run)")
    ap.add_argument("--out", default="", help="also write the report here")
    args = ap.parse_args(argv)
    report = asyncio.run(run(args))
    text = json.dumps(report, indent=1, ensure_ascii=False)
    if args.out:
        pathlib.Path(args.out).write_text(text, encoding="utf-8")
    summary = {k: report[k] for k in ("dry_run", "turns", "judged", "mints", "requests",
                                       "errors", "seconds")}
    summary["closes"] = len(report["closes"])
    summary["settles"] = len(report["settles"])
    print(json.dumps(summary))
    for c in report["closes"][:20]:
        print(json.dumps(c, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
