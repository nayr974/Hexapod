"""BRIEF 633's bench (planning's rider 3): twenty of his exchanges at a RAISED
engagement level, each reply as it stands today and as it comes out with 633.

A harness, not a test (no `test_` prefix, so pytest does not collect it).

660's as-of populations (`tests/bench645/dump.py --turns-of
bench/646/arms-own.jsonl`, re-taken read-only): the first `--ordinary` of the
ordinary population and the first `--followup` of the follow-ups. Each turn is
replayed by 645's arm `today` (the reply alone: no judgement, no fold, no
afterthought; rider 2 adds nothing to the after-reply check) on its own as-of
copy (`make_copy.build_copy(before=<turn ts>)`), on a bench session
`<prefix>-<population>-<i>` (never `reachy`).

Two things the production build has and 645's arm does not are put in, the
same in both trees, so the arms differ only by 633:

  * THE SEALED PRELUDE, built from the copy at the turn's own instant
    (`prelude.prelude_for_store`), with its On-my-mind items carried and held
    (`on_my_mind_held`, `on_my_mind_carried`), as `prelude.rebuild` installs
    them;
  * 632's ROW (`state.mind.engagement`) at `--level` for "Ryan" (the arm's
    speaker), last move a rise, stamped at the build: a raised, lively talk.

Run it once from a tree of `f5c783bba` (before) and once from w633 (after).
Each line: the turn, the reply, the state of the talk the prompt was told
(after only), the tail's talk clause and On-my-mind section as sent, and any
`agenda.raised` row of origin `taken_up` the reply wrote.

Usage: pairs.py DUMP.json OUT.jsonl [--level 0.8] [--ordinary 12] [--followup 8]
       [--held HELD.json] [--tier-b-url URL] [--tier-b-key-env NAME]
       [--session-prefix P] [--dry]

`--held HELD.json` (planning's amendment): instead, the turns it names by id,
each with ONE item seeded on its subject (`seed_on_turn`): a curiosity, the
agenda item standing on it, installed as held, so the tail's "On my mind, on
what he just said" fires on that turn.
"""
import argparse
import asyncio
import dataclasses
import datetime as dt
import json
import os
import pathlib
import shutil
import sys
import tempfile
import time

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "bench645"))
sys.path.insert(0, str(HERE.parents[1]))

import arms  # noqa: E402
from make_copy import build_copy  # noqa: E402

TALK_HEADER = "## On my mind, on what he just said"
#: The assemblers built for the turn in hand, newest last.
MADE: list = []
#: `(key, question)` of the item seeded ON the turn in hand (`--held`), put in
#: the held list as `prelude.rebuild` installs a held item.
HELD: list = []


def bench_assembler(at_turn: float):
    """645's assembler class, with the prelude built from the copy at the
    turn's instant and its On-my-mind items installed (`prelude.rebuild`'s
    two assignments)."""
    from brain.context import prelude as prelude_mod
    from brain.context.assembly import ContextAssembler

    class BenchAssembler(ContextAssembler):
        def __init__(self, prompts, **kw):
            store = kw["live"].store
            when = dt.datetime.fromtimestamp(at_turn, dt.UTC)
            pre = prelude_mod.prelude_for_store(store, None, now=when,
                                                count_tokens=kw["count_tokens"])
            super().__init__(prompts, prelude=pre.text, **kw)
            self.on_my_mind_held = tuple(pre.on_my_mind_held) + tuple(HELD)
            self.on_my_mind_carried = tuple(pre.on_my_mind_wording.items())
            self.bench_prompts = []
            MADE.append(self)

        def build(self, *a, **kw):
            built = super().build(*a, **kw)
            self.bench_prompts.append(built)
            return built

    return BenchAssembler


def seed_mind(store, dump: dict, at_turn: float) -> dict:
    """What was on its mind at the turn, as far as today's rows can say (an
    under-count, 632's way for the agenda): the agenda's items alive at the
    turn by their own stamps (`tests/bench632/lulls.alive_items`), every
    curiosity open today first seen before the turn, and every concern born
    before it (its last touch held at the turn). The as-of copy has none of
    these rows: each was touched after every turn."""
    from mind.common import epoch, write_state

    from mind import agenda

    sys.path.insert(0, str(HERE.parent / "bench632"))
    import lulls

    counts = {"agenda": 0, "curiosities": 0, "concerns": 0}
    items = lulls.alive_items(dump, at_turn)
    if items:
        state = agenda.empty_state()
        state["items"] = items
        agenda.save(store, state)
        counts["agenda"] = len(items)
    for key, _ts, _up, writer, body in dump.get("state") or ():
        if key.startswith("curiosity."):
            row = json.loads(body) or {}
            seen = epoch(row.get("first_seen"))
            if row.get("status") in ("open", "pursuing") and seen and seen < at_turn:
                #: The row's own key: `write_state` would file it under `mind.`.
                store.set("state", key, {"json": row}, writer=writer)
                counts["curiosities"] += 1
        elif key == "mind.preoccupation":
            row = json.loads(body) or {}
            kept = []
            for c in row.get("concerns") or ():
                if float(c.get("born") or 0) < at_turn:
                    kept.append({**c, "last": min(float(c.get("last") or 0), at_turn)})
            if kept:
                write_state(store, key, {**row, "concerns": kept}, writer=writer)
                counts["concerns"] = len(kept)
    return counts


def seed_on_turn(store, held: dict, at_turn: float) -> tuple[str, str]:
    """`--held`: a curiosity on the turn's subject and the agenda item standing
    on it (origin curiosity, `store_key` the curiosity), both made before the
    turn; the item is then installed as held (`HELD`), so a turn ON it gets
    the tail's "On my mind, on what he just said" section."""
    from mind import agenda, curiosity

    key = curiosity.add(store, held["question"], now=at_turn - 3600.0)["key"]
    agenda.offer(store, agenda.Item(subject=held["question"], origin="curiosity",
                                    store_key=key), now=at_turn - 1800.0)
    return key, held["question"]


def lively(level: float) -> dict:
    from mind import engagement

    st = engagement.fresh()
    st["current"] = "Ryan"
    st["people"] = {"Ryan": {"level": level, "at": time.time(), "trace": 0.5,
                             "momentum": 1.0, "last_kind": "rise"}}
    return st


async def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("dump")
    ap.add_argument("out")
    ap.add_argument("--level", type=float, default=0.8)
    ap.add_argument("--ordinary", type=int, default=12)
    ap.add_argument("--followup", type=int, default=8)
    ap.add_argument("--dry", action="store_true")
    ap.add_argument("--tier-b-url", default="http://192.168.88.3:8004")
    ap.add_argument("--tier-b-model", default="tier-b")
    ap.add_argument("--tier-b-key-env", default="")
    ap.add_argument("--session-prefix", default="bench-633")
    ap.add_argument("--held", default="",
                    help="a JSON list of {turn_id, question}: replay those turns "
                         "(from any population) with the item seeded on each")
    args = ap.parse_args()
    from brain.gateway import GatewayConfig, ModelGateway, TierConfig
    from brain.store import Store
    from brain.tools import ToolRegistry, ToolsConfig, build_core_families
    from brain.tools import web as web_tool
    from mind.common import epoch, write_state

    from mind import agenda, engagement

    dump = json.load(open(args.dump))
    out = pathlib.Path(args.out)
    port = str((dump.get("tier_a") or {}).get("--port") or "")
    model = str((dump.get("tier_a") or {}).get("--served-model-name") or "")
    if args.dry:
        gateway = arms.DryGateway()
    else:
        key = os.environ.get(args.tier_b_key_env, "") if args.tier_b_key_env else ""
        config = GatewayConfig(
            a=TierConfig(base_url=f"http://127.0.0.1:{port}", served_model_name=model),
            b=TierConfig(base_url=args.tier_b_url, served_model_name=args.tier_b_model,
                         api_key=key))
        gateway = ModelGateway(config, transport=arms.SshTierA(port))
    registry = ToolRegistry()
    tools_cfg = dataclasses.replace(ToolsConfig.from_env({}), memory_sessions=())
    for family, tools in build_core_families(tools_cfg).items():
        if family == "memory":
            registry.register_family(family, tools)
    live = arms.dry_search if args.dry else web_tool._route_search
    cache = arms.CachedRoute(out.with_suffix(".search-cache.json"), live, dry=args.dry)
    registry.register_family("web", web_tool.build(tools_cfg, search=cache,
                                                   pacer=web_tool.PACER))
    stamps, sends = arms.Stamps(), arms.SendStamps(gateway)
    sends.wrap()
    targs = argparse.Namespace(all_kinds=False, dry=args.dry)
    work = pathlib.Path(tempfile.mkdtemp(prefix="b633-", dir=str(out.parent)))
    plan = [("ordinary", args.ordinary), ("followup", args.followup)]
    held_by_turn = {}
    if args.held:
        held_by_turn = {int(h["turn_id"]): h for h in json.load(open(args.held))}
    todo = []
    for population, n in plan:
        for i, item in enumerate(dump["populations"].get(population) or ()):
            if held_by_turn:
                if int(item["id"]) in held_by_turn:
                    todo.append((population, i, item))
            elif i < n:
                todo.append((population, i, item))
    with open(out, "w") as fh:
        for population, i, item in todo:
            at_turn = epoch(item.get("ts"))
            session = f"{args.session_prefix}-{population}-{i}"
            assert session != "reachy" and session.startswith("bench-")
            db = work / f"turn-{population}-{i}.db"
            copied = build_copy(dump, db, before=str(item.get("ts") or ""))
            MADE.clear()
            arms.ContextAssembler = bench_assembler(at_turn)
            made = MADE
            with Store.open(db) as store:
                seeded = seed_mind(store, dump, at_turn)
                HELD.clear()
                if held_by_turn:
                    HELD.append(seed_on_turn(store, held_by_turn[int(item["id"])],
                                             at_turn))
                write_state(store, engagement.STATE, lively(args.level),
                            writer=engagement.WRITER)
                mark = max([int(r["id"]) for r in store.query(
                    "ledger", order="id desc", limit=1)] or [0])
                row = await arms.one_turn("today", store, gateway, registry, stamps,
                                          sends, cache, targs, session, population, i,
                                          item)
                built = made[-1].bench_prompts[-1] if made and made[-1].bench_prompts \
                    else None
                tail = built.messages[-1]["content"] if built is not None else ""
                mood_line = next((ln for ln in tail.splitlines()
                                  if ln.startswith(("Mood:", "Talk:"))), "")
                section = ""
                if TALK_HEADER in tail:
                    section = tail[tail.index(TALK_HEADER):].split("\n\n")[0]
                raised = [r["json"] for r in store.query(
                    "ledger", where={"source": agenda.LEDGER_SOURCE}, order="id")
                    if int(r["id"]) > mark and isinstance(r["json"], dict)
                    and r["json"].get("event") == agenda.EVENT_RAISED]
                rec = {"population": population, "i": i, "turn_id": item["id"],
                       "turn_ts": item.get("ts"), "session": session,
                       "he": item.get("text"), "reply": row.get("reply"),
                       "reply_then": item.get("reply"), "state": row.get("state"),
                       "reply_ms": row.get("reply_ms"), "level": args.level,
                       "talk": getattr(built, "talk", None),
                       "offered": [list(x) for x in getattr(built, "offered", ()) or ()],
                       "mood_line": mood_line, "on_turn_section": section,
                       "carried": len(made[-1].on_my_mind_carried) if made else 0,
                       "held": len(made[-1].on_my_mind_held) if made else 0,
                       "raised": [{k: r.get(k) for k in ("origin", "agenda_ref", "topic")}
                                  for r in raised],
                       "seeded": seeded, "seeded_on_turn": list(HELD),
                       "memory_copy": copied}
                fh.write(json.dumps(rec, default=str) + "\n")
                fh.flush()
            for leftover in work.glob(f"turn-{population}-{i}.db*"):
                leftover.unlink()
    await gateway.aclose()
    shutil.rmtree(work)
    print("done at", time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))


if __name__ == "__main__":
    asyncio.run(main())
