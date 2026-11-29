"""BRIEF 690 (ii): 632's ten-lull bench, with the words through 690's logic.

A harness, not a test (no `test_` prefix, so pytest does not collect it).

Everything up to the words is 632's own harness (`tests/bench632/lulls.py`):
660's as-of populations, each turn replayed by 660's arm `both` on its as-of
copy, the lull's one tick of this tree's decider at `--level`. The words are
then asked for the way production asks: `l4.words` (the run's state named,
each line held to 690's checks by the remark hold this engine is built with --
`RemarkHold(speak=l4.speakable, check=l4.check_run)`, as `app.py` wires it --
and a failing line asked for once more with the reason), on the same bench
session. Its frame's inputs are 632's (`subject`, `origin`, the opening's kind,
`topic_turn`), so the two benches differ only by 690.

l4's own door is opened (`want=1e3`): the as-of copy holds the day's live
`social.l4` rows, whose pressure would refuse calls 632's bench never asked
the door about; what is measured is the words.

Usage: lulls.py DUMP.json OUT.jsonl [--level 0.9] [--want 10] [--dry]
       [--tier-b-url URL] [--tier-b-key-env NAME] [--session-prefix P]
"""
import argparse
import asyncio
import dataclasses
import json
import os
import pathlib
import shutil
import sys
import tempfile
import time
import types

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "bench645"))
sys.path.insert(0, str(HERE.parent / "bench632"))
sys.path.insert(0, str(HERE.parents[1]))

import arms  # noqa: E402
import lulls as l632  # noqa: E402
from make_copy import build_copy  # noqa: E402

POPULATIONS = l632.POPULATIONS


def remark_engine(store, gateway, registry, stamps):
    """632's engine, with the remark hold production gives it."""
    from brain.context.assembly import ContextAssembler, LiveBlockSource
    from brain.context.blocks import approx_tokens
    from brain.context.history import HistorySource
    from brain.context.recall import recall_for_turn
    from brain.social import l4
    from brain.turn import RunEngine
    from brain.turn.gates import RemarkHold

    asm = ContextAssembler(arms.REPO / "prompts", count_tokens=approx_tokens,
                           live=LiveBlockSource(store), history=HistorySource(store))
    asm.align(approx_tokens)
    return RunEngine(store=store, gateway=gateway, assembler=asm, broadcast=stamps,
                     tools=registry, recall=recall_for_turn, priority=arms.PRIORITY,
                     merge_window_s=0.0,
                     remark_silence=lambda: RemarkHold(speak=l4.speakable,
                                                       check=l4.check_run))


async def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("dump")
    ap.add_argument("out")
    ap.add_argument("--level", type=float, default=0.9)
    ap.add_argument("--want", type=int, default=10)
    ap.add_argument("--dry", action="store_true")
    ap.add_argument("--tier-b-url", default="http://192.168.88.3:8004")
    ap.add_argument("--tier-b-model", default="tier-b")
    ap.add_argument("--tier-b-key-env", default="")
    ap.add_argument("--session-prefix", default="bench-690")
    args = ap.parse_args()
    from brain.gateway import GatewayConfig, ModelGateway, TierConfig
    from brain.social import l4, rows
    from brain.store import Store
    from brain.tools import ToolRegistry, ToolsConfig, build_core_families
    from brain.tools import web as web_tool
    from mind.common import epoch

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
    targs = types.SimpleNamespace(all_kinds=False, dry=args.dry)
    work = pathlib.Path(tempfile.mkdtemp(prefix="b690-", dir=str(out.parent)))
    turned = 0
    with open(out, "w") as fh:
        for population in POPULATIONS:
            for i, item in enumerate(dump["populations"].get(population) or ()):
                if turned >= args.want:
                    break
                at_turn = epoch(item.get("ts"))
                items = l632.alive_items(dump, at_turn)
                if not items:
                    continue
                session = f"{args.session_prefix}-{population}-{i}"
                assert session != "reachy" and session.startswith("bench-")
                db = work / f"turn-{population}-{i}.db"
                copied = build_copy(dump, db, before=str(item.get("ts") or ""))
                with Store.open(db) as store:
                    from mind import agenda

                    state = agenda.empty_state()
                    state["items"] = items
                    agenda.save(store, state)
                    row = await arms.one_turn("both", store, gateway, registry, stamps, sends,
                                              cache, targs, session, population, i, item)
                    after = row.get("afterthought") or {}
                    heard = bool(after.get("would_hear")) and after.get("outcome") == "offered"
                    reply_s = float(row.get("reply_ms") or 0) / 1000.0
                    since = reply_s + rows.PAUSE_AFTER_SPEECH_S
                    spoken, initiate, damper, other = l632.lull(
                        store, at=at_turn + since, since_his_s=since, level=args.level,
                        volunteered=heard)
                    rec = {"population": population, "i": i, "turn_id": item["id"],
                           "turn_ts": item.get("ts"), "session": session,
                           "he": item.get("text"), "reply": row.get("reply"),
                           "reply_ms": row.get("reply_ms"), "since_his_turn_s": round(since, 2),
                           "his_turn_damper": round(damper, 3), "level": args.level,
                           "afterthought_heard": heard,
                           "afterthought_kind": after.get("kind"),
                           "agenda_alive": len(items), "memory_copy": copied,
                           "chosen": (initiate or {}).get("chosen"),
                           "turned": bool(spoken), "other_spoken": other}
                    if spoken:
                        d = spoken[0]
                        rec["decision"] = {k: d.get(k) for k in (
                            "origin", "subject", "agenda_id", "value", "want", "floor",
                            "bar_factor", "topic_turn")}
                        engine = remark_engine(store, gateway, registry, stamps)
                        newest = store.query("turns", order="id desc", limit=1)
                        before = int(newest[0].get("id") or 0) if newest else 0
                        said = await l4.words(
                            engine, store, enabled=True, rest_factor=1.0, asleep=False,
                            hold=None, tts_ok=lambda: True, session_id=session, who=None,
                            agenda_id=str(d.get("agenda_id") or ""),
                            why=rows.OPENING_PAUSE_AFTER_SPEECH,
                            subject=str(d.get("subject") or ""),
                            origin=str(d.get("origin") or ""),
                            topic_turn=bool(d.get("topic_turn")),
                            item_why=rec_why(initiate),
                            listener="id:Ryan", want=1e3, now=at_turn + since)
                        await engine.settle(timeout_s=300.0)
                        attempts = [r.get("text") or "" for r in store.query(
                            "turns", where={"session_id": session, "role": "assistant"},
                            order="id") if int(r.get("id") or 0) > before]
                        rec["attempts"] = attempts
                        rec["outcome"] = said.get("outcome")
                        rec["unspeakable"] = said.get("unspeakable")
                        rec["retried"] = (said.get("row") or {}).get("retried")
                        rec["first_unspeakable"] = (
                            l4.unspeakable(attempts[0], subject=str(d.get("subject") or ""),
                                           why=rec_why(initiate), who="id:Ryan")
                            if attempts else "")
                        rec["words"] = said.get("text") or ""
                        await engine.aclose()
                        turned += 1
                    fh.write(json.dumps(rec, default=str) + "\n")
                    fh.flush()
                    print(population, i, "turned" if spoken else "held",
                          rec.get("outcome"), rec.get("unspeakable"),
                          repr((rec.get("words") or "")[:80]), flush=True)
                for leftover in work.glob(f"turn-{population}-{i}.db*"):
                    leftover.unlink()
    await gateway.aclose()
    shutil.rmtree(work)
    print("turned", turned, "at", time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))


def rec_why(initiate) -> str:
    return str(((initiate or {}).get("chosen") or {}).get("candidate_why") or "")


if __name__ == "__main__":
    asyncio.run(main())
