"""BRIEF 718's bench: eighty of his recent turns (`dump.py`: twenty lively,
twenty ordinary, twenty with a tool call, twenty arrival wakes), each replayed
as sent with the OLD standing instructions (`prompts/AGENTS.md` and
`prompts/TOOLS.md` as origin/main has them, `--old-ref`) and with THIS tree's,
five samples each.

A harness, not a test (no `test_` prefix, so pytest does not collect it).

The prompt is the robot's (BRIEF 724, `tests/bench645/live_shape.py`): 645's
arm `today` (`arms.one_turn`: the brain's own `build_assembler`, the day's
rows with their own ids under the boundary that held, walked row by row) on
the turn's own as-of copy (`make_copy.build_copy(before=<turn ts>)`), with
709's two additions: the sealed prelude from the copy at the turn's instant
(`bench633.pairs.bench_assembler`, `seed_mind`) and 632's engagement row as
it stood (`bench709.replay.talk_state_now`), so the mood line says what it
said then. Every figure is `rebuilt` (724 (c)): no past sealed prefix can be
recovered.

What the robot sends beside the prompt is the live request's (`dump.py`'s
`live_request`, the newest reply request on the live session): the TOOLS it
offered (all of them, by their live specs, each executor replaying what that
tool returned on the live run, else "not on the bench"), the reply's
SAMPLING (temperature, top_p, top_k from the row) and its WORD LIST (the
row's `logit_bias`), thinking off. An arrival wake is submitted as
`presence.turn_for` makes it (trigger `presence`, the arrival's directive in
its instruction position).

The arms differ by the two files alone: `prompts-old/` is this tree's
`prompts/` with AGENTS.md and TOOLS.md from `--old-ref`; `prompts-new/` is
this tree's.

Sessions `bench-718-<arm>-<population>-<i>-s<k>`, never `reachy`. Tier A at
priority 2 by `ssh ryan@192.168.88.1 curl` (645's `SshTierA`), one call at a
time; no Tier B call (arm `today`).

Per reply one JSON line: the arm, the turn, the reply (all legs) and its
first leg, the tools it called (valid: run by the registry; refused: the
registry's error on the copy's `tool_calls` row), the planning heads the
think filter dropped (`reply_thinking` rows), requests, timings, the first
request's prompt and cached tokens.

Usage: replay.py DUMP.json OUT.jsonl [--arms old,new] [--samples 5]
       [--populations lively,ordinary,tool,presence] [--limit N] [--old-ref REF]
       [--arm NAME=DIR ...]   (a further arm: DIR's AGENTS.md and TOOLS.md)
"""
import argparse
import asyncio
import datetime as dt
import json
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(HERE.parent / "bench645"))
sys.path.insert(0, str(HERE.parent / "bench633"))
sys.path.insert(0, str(HERE.parent / "bench709"))
sys.path.insert(0, str(REPO))

import arms  # noqa: E402
import pairs  # noqa: E402
from make_copy import build_copy  # noqa: E402
from replay import talk_state_now  # noqa: E402

PREFIX = "bench-718"
ARMS = ("old", "new")
FILES = ("AGENTS.md", "TOOLS.md")


#: `--arm NAME=DIR`: a further arm whose AGENTS.md and TOOLS.md are DIR's.
EXTRA: dict[str, pathlib.Path] = {}


def prompts_for(arm: str, root: pathlib.Path, old_ref: str) -> pathlib.Path:
    """This tree's `prompts/`, with the two files from `old_ref` on `old`
    and from the named directory on an `--arm`."""
    out = root / f"prompts-{arm}"
    if out.exists():
        return out
    shutil.copytree(REPO / "prompts", out)
    if arm in EXTRA:
        for name in FILES:
            (out / name).write_text((EXTRA[arm] / name).read_text("utf-8"), "utf-8")
    elif arm == "old":
        for name in FILES:
            text = subprocess.run(["git", "-C", str(REPO), "show", f"{old_ref}:prompts/{name}"],
                                  capture_output=True, text=True, check=True).stdout
            (out / name).write_text(text, "utf-8")
    return out


def live_registry(item: dict, tools_json: list):
    """Every tool the live request offered, by its live spec; each executor
    answers with what that tool returned on the live run, in order."""
    from brain.tools import ToolRegistry
    from brain.tools.registry import Tool

    recorded: dict[str, list] = {}
    for call in item.get("calls") or ():
        if call.get("error"):
            body = {"error": call["error"]}
        else:
            try:
                body = json.loads(call.get("result") or "null")
            except (TypeError, ValueError):
                body = call.get("result")
        recorded.setdefault(call["name"], []).append(body)
    asked: list[dict] = []

    def executor_for(name: str):
        async def run(arguments, ctx):
            asked.append({"name": name, "arguments": arguments})
            got = recorded.get(name)
            if not got:
                return {"error": f"{name} is not on the bench"}
            n = sum(1 for a in asked if a["name"] == name) - 1
            return got[min(n, len(got) - 1)]
        return run

    registry = ToolRegistry()
    tools = []
    for spec in tools_json:
        fn = spec.get("function", spec)
        tools.append(Tool(name=fn["name"], description=fn.get("description") or "",
                          parameters=fn.get("parameters") or {"type": "object"},
                          executor=executor_for(fn["name"]), family="bench718"))
    registry.register_family("bench718", tools)
    return registry, asked


def presence_turn(text: str, session: str):
    """An arrival wake as `presence.turn_for` submits it: the stored wake text,
    and the arrival's directive (`presence._arrival`, which takes only the
    name for it) in its instruction position."""
    from brain.mind_loop import presence
    from brain.turn.turns import Turn

    name = re.match(r"\[camera-presence\] (.+?) just arrived\.", text).group(1)
    _wake, directive = presence._arrival(name, None, None)
    return Turn(text=text, session_id=session, trigger=presence.TRIGGER, via=None,
                system_context=directive, directives=(directive,),
                client_msg_id=f"presence:{session}")


async def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("dump")
    ap.add_argument("out")
    ap.add_argument("--arms", default=",".join(ARMS))
    ap.add_argument("--samples", type=int, default=5)
    ap.add_argument("--populations", default="lively,ordinary,tool,presence")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--old-ref", default="origin/main")
    ap.add_argument("--arm", action="append", default=[], help="NAME=DIR, a further arm")
    ap.add_argument("--tree-descriptions", default="",
                    help="comma list of tools whose description is THIS tree's, not the live one")
    args = ap.parse_args()
    for spec in args.arm:
        name, _, folder = spec.partition("=")
        EXTRA[name] = pathlib.Path(folder)

    from brain.gateway import GatewayConfig, ModelGateway, TierConfig
    from brain.store import Store
    from brain.turn import RunEngine
    from brain.turn.sampling import TurnSampling
    from brain.turn.turns import Turn
    from mind.common import epoch, write_state

    from mind import engagement

    dump = json.load(open(args.dump))
    live = dump["live_request"]
    tools_json = live["tools"] if isinstance(live["tools"], list) else json.loads(live["tools"])
    if args.tree_descriptions:
        #: Planning's 718 ruling: the offered spec carries this tree's words.
        from brain.tools import memory as memory_tool
        from brain.tools import rest as rest_tool

        tree = {"rest": rest_tool.DESCRIPTION,
                "remember_fact": memory_tool.REMEMBER_DESCRIPTION}
        for spec in tools_json:
            fn = spec.get("function", spec)
            if fn["name"] in args.tree_descriptions.split(","):
                fn["description"] = tree[fn["name"]]
    sampling = live.get("sampling") or {}
    turn_sampling = TurnSampling(temperature=live.get("temperature"),
                                 top_p=sampling.get("top_p"), top_k=sampling.get("top_k"))
    word_bias = {"speaking": {"logit_bias": dict(sampling.get("logit_bias") or {}),
                              "bad_words": list(sampling.get("bad_words") or []),
                              "entries": list(live.get("word_bias") or [])}}

    class LiveEngine(RunEngine):
        """The reply's live sampling and word list on every run."""

        def __init__(self, *a, **kw):
            super().__init__(*a, **kw)
            self.sampling = turn_sampling
            self.word_bias = word_bias

    arms.RunEngine = LiveEngine
    out = pathlib.Path(args.out)
    port = str((dump.get("tier_a") or {}).get("--port") or "")
    model = str((dump.get("tier_a") or {}).get("--served-model-name") or "")
    #: Tier B is named and never called (arm `today` asks it nothing); no key.
    config = GatewayConfig(a=TierConfig(base_url=f"http://127.0.0.1:{port}",
                                        served_model_name=model),
                           b=TierConfig(base_url="http://192.168.88.3:8004",
                                        served_model_name="tier-b"))
    gateway = ModelGateway(config, transport=arms.SshTierA(port))
    stamps, sends = arms.Stamps(), arms.SendStamps(gateway)
    sends.wrap()
    cache = arms.CachedRoute(out.with_suffix(".search-cache.json"), arms.dry_search, dry=True)
    targs = argparse.Namespace(all_kinds=False, dry=False)
    work = pathlib.Path(tempfile.mkdtemp(prefix="b718-", dir=str(out.parent)))
    arm_list = args.arms.split(",")
    roots = {arm: prompts_for(arm, work, args.old_ref) for arm in arm_list}
    real_init = pairs.bench_assembler
    real_turn = Turn

    with open(out, "a") as fh:
        for population in args.populations.split(","):
            items = dump["populations"][population][: args.limit or None]
            for i, item in enumerate(items):
                at_turn = epoch(item.get("ts"))
                base = work / f"turn-{population}-{i}.db"
                copied = build_copy(dump, base, before=str(item.get("ts") or ""))
                for k in range(args.samples):
                    for arm in arm_list:
                        session = f"{PREFIX}-{arm}-{population}-{i}-s{k}"
                        assert session != "reachy" and session.startswith("bench-")
                        db = work / f"run-{population}-{i}.db"
                        shutil.copyfile(base, db)
                        pairs.MADE.clear()
                        cls = real_init(at_turn)
                        root = roots[arm]

                        class ArmAssembler(cls):
                            def __init__(self, _prompts, _root=root, **kw):
                                super().__init__(_root, **kw)

                        arms.ContextAssembler = ArmAssembler
                        if population == "presence":
                            arms.Turn = (lambda _s=session, _t=item["text"], **_kw:
                                         presence_turn(_t, _s))
                        else:
                            arms.Turn = real_turn
                        registry, asked = live_registry(item, tools_json)
                        mark = len(getattr(gateway, "ledger", ()) or ())
                        seeded_runs = {str(c.get("run_id")) for c in
                                       ((item.get("history") or {}).get("tool_calls") or ())}
                        with Store.open(db) as store:
                            seeded = pairs.seed_mind(store, dump, at_turn)
                            pairs.HELD.clear()
                            st = talk_state_now(item)
                            if st is not None:
                                write_state(store, engagement.STATE, st,
                                            writer=engagement.WRITER)
                            row = await arms.one_turn("today", store, gateway, registry,
                                                      stamps, sends, cache, targs, session,
                                                      population, i, item)
                            built = pairs.MADE[-1].bench_prompts if pairs.MADE else []
                            tail = built[0].messages[-1]["content"] if built else ""
                            mood = [ln.strip() for ln in tail.splitlines()
                                    if "Mood" in ln or "lively" in ln
                                    or "keeping his answers short" in ln]
                            system_text = built[0].messages[0]["content"] if built else ""
                            calls = [{"name": c.get("name"), "error": c.get("error"),
                                      "arguments": c.get("arguments")}
                                     for c in store.query("tool_calls", order="id asc")
                                     if str(c.get("run_id")) not in seeded_runs]
                            thinking = [r["json"] for r in store.query(
                                "ledger", where={"source": "gateway"}, order="id asc")
                                if isinstance(r["json"], dict)
                                and r["json"].get("event") == "reply_thinking"]
                        reqs = [c for c in list(getattr(gateway, "ledger", ()) or ())[mark:]
                                if c.get("method") == "stream_turn"]
                        first = {"prompt": reqs[0].get("prompt_tokens"),
                                 "cached": reqs[0].get("cached_tokens"),
                                 "ttft_ms": reqs[0].get("ttft_ms")} if reqs else {}
                        sent = row.get("request_sent_ms") or []
                        first_leg, second = row.get("reply") or "", ""
                        for _run, ds in stamps.t.items():
                            if ds and "".join(x for _t, x in ds) == row.get("reply"):
                                if len(sent) >= 2:
                                    t0 = ds[0][0] - (row.get("first_delta_ms") or 0) / 1000.0
                                    cut = t0 + sent[1] / 1000.0
                                    first_leg = "".join(x for t, x in ds if t < cut)
                                    second = "".join(x for t, x in ds if t >= cut)
                                break
                        rec = {"arm": arm, "sample": k, "population": population, "i": i,
                               "turn_id": item["id"], "turn_ts": item.get("ts"),
                               "session": session, "he": item.get("text"),
                               "reply": row.get("reply"), "first_leg": first_leg,
                               "second_leg": second,
                               "said_then": [s.get("text") for s in item.get("said") or ()],
                               "talk_then": item.get("talk"), "mood_line": mood,
                               "tools_then": item.get("tools"), "tools_run": asked,
                               "tool_rows": calls, "thinking_dropped": thinking,
                               "requests": row.get("requests"),
                               "post_requests": row.get("post_requests"),
                               "first_request": first,
                               "request_sent_ms": sent, "state": row.get("state"),
                               "first_delta_ms": row.get("first_delta_ms"),
                               "reply_ms": row.get("reply_ms"), "seeded": seeded,
                               "history_seeded": row.get("history_seeded"),
                               "memory_copy": copied, "prompt": row.get("prompt"),
                               "system_chars": len(system_text),
                               "agents_at": system_text.find("## AGENTS.md")}
                        fh.write(json.dumps(rec, default=str) + "\n")
                        fh.flush()
                        for leftover in work.glob(f"run-{population}-{i}.db*"):
                            leftover.unlink()
                for leftover in work.glob(f"turn-{population}-{i}.db*"):
                    leftover.unlink()
    await gateway.aclose()
    shutil.rmtree(work)
    print("done at", dt.datetime.now(dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ"))


if __name__ == "__main__":
    asyncio.run(main())
