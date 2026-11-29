"""BRIEF 632's bench (planning's rider 3): the lull after its reply, on 660's
as-of bench, at a RAISED engagement level.

A harness, not a test (no `test_` prefix, so pytest does not collect it).

Each turn of 660's populations (`tests/bench645/dump.py --turns-of
bench/646/arms-own.jsonl`, re-taken read-only) is replayed by 660's own arm
(`arms.one_turn`, arm `both`: the fold and the afterthought check) on its own
as-of store (`make_copy.build_copy(before=<turn ts>)`), on a bench session
`<prefix>-<population>-<i>` (never `reachy`). The as-of copy has no agenda
(the row was touched after every turn), so the agenda put in it is the dumped
agenda's items THAT WERE ALIVE AT THE TURN by their own `created_ts` and shelf
(an under-count: an item since raised or expired is gone from today's row).

Then THE LULL, through THIS tree's one decider: a `Moment`, its `Gate` and the
`MomentTask` over that copy, their wall clock at the turn's own instant plus
the reply's time plus `rows.PAUSE_AFTER_SPEECH_S`; the engagement level of the
person it is talking with set to `--level`; `volunteered_since_turn` true when
660's check offered a follow-up he would hear (Rider 2: then no turn of
topic); a scene with him attending and a `pause_after_speech` opening; one
tick. His turn's damper is the gate's own arithmetic at that age (`W_HIS_TURN`
fading over `HIS_TURN_FADE_S`; the copy holds no turns of his). A spoken
decision there is a turned topic: its item, its price, and its words written
by the words job's own frame (`l4.words_frame(..., topic_turn=True)`, a remark
turn on the same bench session). It stops at `--want` turned lulls.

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
sys.path.insert(0, str(HERE.parents[1]))

import arms  # noqa: E402
from make_copy import build_copy  # noqa: E402

POPULATIONS = ("ordinary", "followup", "search")


def alive_items(dump: dict, at: float) -> list[dict]:
    """The dumped agenda's items alive at `at` by their own stamps."""
    row = next((r for r in dump.get("state") or () if r[0] == "mind.agenda"), None)
    if row is None:
        return []
    items = (json.loads(row[4]) or {}).get("items") or []
    out = []
    for it in items:
        made = float(it.get("created_ts") or 0.0)
        shelf = float(it.get("shelf_life_s") or 0.0)
        if made and made < at < made + shelf:
            out.append(it)
    return out


def engine_for(store, gateway, registry, stamps):
    from brain.context.assembly import ContextAssembler, LiveBlockSource
    from brain.context.blocks import approx_tokens
    from brain.context.history import HistorySource
    from brain.context.recall import recall_for_turn
    from brain.turn import RunEngine

    asm = ContextAssembler(arms.REPO / "prompts", count_tokens=approx_tokens,
                           live=LiveBlockSource(store), history=HistorySource(store))
    asm.align(approx_tokens)
    return RunEngine(store=store, gateway=gateway, assembler=asm, broadcast=stamps,
                     tools=registry, recall=recall_for_turn, priority=arms.PRIORITY,
                     merge_window_s=0.0)


def lull(store, *, at: float, since_his_s: float, level: float, volunteered: bool):
    """One tick of the decider at the pause after its reply."""
    from brain.social import moment as moment_mod
    from brain.social import rows

    from mind import engagement
    from tests.rules import test_social_initiate as si

    clock_now = [1000.0]

    def clock() -> float:
        return clock_now[0]

    def wall() -> float:
        return at

    moment = moment_mod.Moment(store, rest=si._Rest(0.0), clock=clock, wall=wall)
    gate = moment_mod.Gate(store, moment, clock=clock, wall=wall, rng=None)
    damper = moment_mod.W_HIS_TURN * max(0.0, 1.0 - since_his_s / moment_mod.HIS_TURN_FADE_S)
    gate._his_turn_damper = types.MethodType(lambda self, now: damper, gate)
    task = moment_mod.MomentTask(store, moment, answerer=si._Answerer(), gate=gate,
                                 clock=clock)
    st = engagement.fresh()
    st["current"] = "speaker_1"
    st["people"] = {"speaker_1": {"level": level, "at": at, "trace": 0.0, "momentum": 0.0,
                                  "last_kind": "rise"}}
    st["volunteered_since_turn"] = bool(volunteered)
    moment.engagement = st
    si.scene_row(store, speaking=False, wall=at)
    si.an_opening(store, kind=rows.OPENING_PAUSE_AFTER_SPEECH, wall=at)
    out = task.tick() or {}
    #: A turned topic is a spoken decision AT THE LULL (`TOPIC_TURN_KEY`); a
    #: spoken decision of another occasion in the tick (an obligation's own,
    #: such as an afterthought correction still on the copy's agenda) is not.
    spoken = [d for d in out.get("decisions") or ()
              if int(d.get("rung") or 0) in (rows.RUNG_WORDS, rows.RUNG_OPEN)
              and d.get(moment_mod.TOPIC_TURN_KEY)]
    other = [d for d in out.get("decisions") or ()
             if int(d.get("rung") or 0) in (rows.RUNG_WORDS, rows.RUNG_OPEN)
             and not d.get(moment_mod.TOPIC_TURN_KEY)]
    task.other_spoken = [{k: d.get(k) for k in ("origin", "subject", "episode")} for d in other]
    initiate = next((r["json"] for r in store.query(
        "ledger", where={"source": rows.SOURCE}, order="id desc", limit=20)
        if isinstance(r.get("json"), dict) and r["json"].get("event") == rows.INITIATE), None)
    return spoken, initiate, damper, task.other_spoken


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
    ap.add_argument("--session-prefix", default="bench-632")
    args = ap.parse_args()
    from brain.gateway import GatewayConfig, ModelGateway, TierConfig
    from brain.social import rows
    from brain.social.l4 import directive_for, words_frame
    from brain.social.submit import remark_turn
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
    work = pathlib.Path(tempfile.mkdtemp(prefix="b632-", dir=str(out.parent)))
    turned = 0
    with open(out, "w") as fh:
        for population in POPULATIONS:
            for i, item in enumerate(dump["populations"].get(population) or ()):
                if turned >= args.want:
                    break
                at_turn = epoch(item.get("ts"))
                items = alive_items(dump, at_turn)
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
                    spoken, initiate, damper, other = lull(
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
                           "passed_over": (initiate or {}).get("passed_over"),
                           "chosen": (initiate or {}).get("chosen"),
                           "turned": bool(spoken), "other_spoken": other}
                    if spoken:
                        d = spoken[0]
                        rec["decision"] = {k: d.get(k) for k in (
                            "origin", "subject", "agenda_id", "value", "want", "floor",
                            "dampers", "welcome", "engagement", "bar_factor",
                            "his_turn_factor", "pressures", "topic_turn")}
                        frame = words_frame(subject=str(d.get("subject") or ""),
                                            origin=str(d.get("origin") or ""),
                                            why=rows.OPENING_PAUSE_AFTER_SPEECH,
                                            topic_turn=bool(d.get("topic_turn")))
                        engine = engine_for(store, gateway, registry, stamps)
                        run_id, _adm = await engine.submit(remark_turn(
                            session_id=session, agenda_id=str(d.get("agenda_id") or ""),
                            system_context=frame,
                            directive=directive_for(str(d.get("origin") or ""))))
                        await engine.settle(timeout_s=300.0)
                        rec["words"] = "".join(t for _x, t in stamps.t.get(run_id or "", []))
                        rec["words_state"] = stamps.states.get(run_id or "")
                        await engine.aclose()
                        turned += 1
                    fh.write(json.dumps(rec, default=str) + "\n")
                    fh.flush()
                    print(population, i, "turned" if spoken else "held",
                          repr((rec.get("words") or "")[:80]), flush=True)
                for leftover in work.glob(f"turn-{population}-{i}.db*"):
                    leftover.unlink()
    await gateway.aclose()
    shutil.rmtree(work)
    print("turned", turned, "at", time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))


if __name__ == "__main__":
    asyncio.run(main())
