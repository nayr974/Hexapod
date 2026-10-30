#!/usr/bin/env python3
"""TASK 314: ask the live engine the verdict question AND its target, by hand.

RUN BY ITS AUTHOR ON gx10-1, 2026-10-30. Three arms, one harness, and the
PRODUCTION call in all three: `taste_verdict.gateway_ask` over a real
`ModelGateway`, the production `VerdictClassifier`, and `taste.accept_verdict`
for the minting column -- so what this measures is what the miner would do and
not a second spelling of it.

**IT IS A BENCH CALL AND NOT A TURN.** No store is opened by any route, so
there is no session to touch: nothing is spoken, played, unmuted or written,
and the robot's conversation is not read. The engine is asked and the answers
are counted.

**THE SECRET IS NEVER ECHOED, GREPPED OR PUT ON A COMMAND LINE** (CLAUDE.md).
`_env_file` is a NON-EXECUTING parser over `~/.config/hexapod/brain.env`; the
tier's key is held in memory, handed to `TierConfig`, and never printed.

    PYTHONPATH=<four src dirs> uv run python bench/314/ask_verdict_target.py \
        --lines bench/300/store-lines-verdicts.json \
        --ids 3478,4204,4372,4394,6240,6706,6770,9241,9551 \
        --repeats 1 --out bench/314/nine-run.json

`--replay <out.json>` re-reads a finished arm and re-runs ONLY the production
acceptance over its recorded answers, asking the engine nothing. That is what
makes a mutation arm cheap: the engine's answers are a fixed input and the
code under test is the part that moves.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import pathlib
import sys
import time

ENV_FILE = pathlib.Path.home() / ".config" / "hexapod" / "brain.env"


def _env_file(path: pathlib.Path) -> dict[str, str]:
    """A NON-EXECUTING reader. `KEY=value`, `#` comments, nothing else."""
    out: dict[str, str] = {}
    if not path.exists():
        return out
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        out[key.strip()] = value.strip().strip('"').strip("'")
    return out


def _verdict_rows(items, answers, repeats: int = 1):
    """The production acceptance over one arm's answers. No engine, no store.

    `answers` are item-major (every repeat of a line before the next line), so
    the item list is expanded by `repeats` and `strict=True` is what says the
    two agree: a mismatch is a harness fault, not a finding.
    """
    from mind import taste
    from brain.mind_loop import taste_verdict as tv

    rows = []
    expanded = [item for item in items for _ in range(max(1, repeats))]
    for item, answer in zip(expanded, answers, strict=True):
        verdict = tv.verdict_of(answer["chosen"], answer["target"])
        minted = taste.accept_verdict(verdict, primed=[])
        room = {taste.slug(c) for c in (item.get("candidates") or [])}
        key = taste.slug(verdict.target or "")
        rows.append({
            "id": item["id"], "kind": item.get("kind"), "rep": answer["rep"],
            "chosen": answer["chosen"], "target": verdict.target,
            "minted": minted,
            #: Which store would take it. The arm's own candidate list stands
            #: in for the room here: the export's `candidates_query` reads
            #: `state.curiosity.view.object.%`, which is the room's objects.
            "store": None if not minted else ("targets" if key in room else "concepts"),
            "state_chars": answer["state_chars"], "wall_ms": answer["wall_ms"],
        })
    return rows


def _summarise(name: str, rows) -> dict:
    minted = [r for r in rows if r["minted"]]
    by_answer: dict[str, int] = {}
    for r in rows:
        by_answer[r["chosen"]] = by_answer.get(r["chosen"], 0) + 1
    waits = sorted(r["wall_ms"] for r in rows if r["wall_ms"] is not None)
    out = {
        "arm": name, "calls": len(rows),
        "minted": len(minted),
        "minted_with_a_target": sum(1 for r in minted if (r["target"] or "").strip()),
        "lines_minted": len({r["id"] for r in minted}),
        "to_concepts": sum(1 for r in minted if r["store"] == "concepts"),
        "to_targets": sum(1 for r in minted if r["store"] == "targets"),
        "by_answer": by_answer,
    }
    if waits:
        out["wall_ms_min_max"] = [waits[0], waits[-1]]
    return out


async def _ask_all(items, repeats, tier, cfg):
    from brain.gateway import ModelGateway
    from brain.gateway.types import GatewayConfig, TierConfig
    from brain.mind_loop import taste_verdict as tv

    def _tier(letter: str) -> TierConfig:
        return TierConfig(
            base_url=cfg.get(f"BRAIN_TIER_{letter}_URL", ""),
            served_model_name=cfg.get(f"BRAIN_TIER_{letter}_MODEL", ""),
            api_key=cfg.get(f"BRAIN_TIER_{letter}_KEY", ""),
        )

    gateway = ModelGateway(GatewayConfig(a=_tier("A"), b=_tier("B")))
    loop = asyncio.get_running_loop()
    #: The PRODUCTION ask, and the production deadline is lifted nowhere: a
    #: bench that answered inside 10 s is a bench the live miner could run.
    ask = tv.gateway_ask(gateway, loop, tier=tier)
    shim = tv.VerdictClassifier(ask)

    def drive() -> list[dict]:
        answers: list[dict] = []
        for item in items:
            for rep in range(repeats):
                state = tv.build_state(item["line"], item.get("candidates") or [])
                t0 = time.perf_counter()
                try:
                    verdict = shim(item["line"], item.get("candidates") or [])
                    chosen, target = verdict.answer, verdict.target
                except tv.VerdictUnavailable as exc:
                    chosen, target = f"UNAVAILABLE:{exc}", None
                answers.append({
                    "rep": rep, "chosen": chosen, "target": target,
                    "state_chars": len(state),
                    "wall_ms": int(round((time.perf_counter() - t0) * 1000)),
                })
        return answers

    try:
        answers = await asyncio.to_thread(drive)
    finally:
        await gateway.aclose()
    return answers, shim.counters()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--lines")
    ap.add_argument("--ids", default="", help="comma-separated subset, in file order")
    ap.add_argument("--repeats", type=int, default=1)
    ap.add_argument("--kind", default="", help="keep only items whose kind starts with this")
    ap.add_argument("--arm", default="")
    ap.add_argument("--out")
    ap.add_argument("--replay", help="re-run the acceptance over a finished arm")
    ap.add_argument("--tier", default="")
    args = ap.parse_args()

    from brain.mind_loop import taste_verdict as tv

    if args.replay:
        payload = json.loads(pathlib.Path(args.replay).read_text())
        rows = _verdict_rows(payload["items"], payload["answers"],
                             int(payload.get("repeats") or 1))
        print(json.dumps(_summarise(payload["arm"] + " (replayed)", rows), indent=1))
        return 0

    if not args.lines or not args.out:
        print("REFUSING: --lines and --out are required without --replay")
        return 2
    payload = json.loads(pathlib.Path(args.lines).read_text())
    items = list(payload["items"])
    if args.ids:
        wanted = {int(x) for x in args.ids.split(",") if x.strip()}
        items = [i for i in items if int(i["id"]) in wanted]
        missing = wanted - {int(i["id"]) for i in items}
        if missing:
            print(f"REFUSING: these ids are not in {args.lines}: {sorted(missing)}")
            return 2
    if args.kind:
        items = [i for i in items if str(i.get("kind") or "").startswith(args.kind)]
    if not items:
        print("REFUSING: the selection is empty; an empty arm passes by construction")
        return 2

    cfg = _env_file(ENV_FILE)
    tier = args.tier or tv.TIER
    arm = args.arm or pathlib.Path(args.lines).stem
    print(f"plan: arm={arm}, {len(items)} line(s) x {args.repeats} = "
          f"{len(items) * args.repeats} call(s) on tier {tier}, "
          f"schema={tv.VERDICT_SCHEMA['properties'][tv.ANSWER_KEY]['enum']}, "
          f"deadline={tv.DEADLINE_S}s, no store opened")
    if os.environ.get("DRY_RUN") == "1":
        print("DRY_RUN=1: nothing asked")
        return 0

    answers, counters = asyncio.run(_ask_all(items, args.repeats, tier, cfg))
    rows = _verdict_rows(items, answers, args.repeats)
    summary = _summarise(arm, rows)
    out = {
        "box": "gx10-1", "arm": arm, "lines_file": args.lines,
        "ids": args.ids, "repeats": args.repeats, "tier": tier,
        "question": tv.VERDICT_SCHEMA["properties"][tv.ANSWER_KEY]["enum"],
        "counters": counters, "summary": summary,
        "items": [{"id": i["id"], "kind": i.get("kind"),
                   "candidates": i.get("candidates") or []} for i in items],
        "answers": answers, "rows": rows,
    }
    pathlib.Path(args.out).write_text(json.dumps(out, indent=1))
    print(json.dumps(summary, indent=1))
    for r in rows:
        print(f"  {r['id']}\t{r['chosen']}\t{r['store']}\t{(r['target'] or '')!r}")
    print(f"out={args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
