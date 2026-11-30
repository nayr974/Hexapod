"""BRIEF 709's bench: sixty of his voice turns (twenty lively by the
engagement row, twenty ordinary, twenty with a tool call, `dump.py`), each
replayed as sent with the OLD sealed wording and with each of THREE candidate
wordings, three samples each.

A harness, not a test (no `test_` prefix, so pytest does not collect it).

633's harness (`tests/bench633/pairs.py`) rebuilds the prompt: 645's arm
`today` (`tests/bench645/arms.one_turn`: the reply alone, no judgement, no
fold, no afterthought) on the turn's own as-of copy
(`make_copy.build_copy(before=<turn ts>)`), the sealed prelude built from the
copy at the turn's instant with its On-my-mind items carried and held, and
632's row (`state.mind.engagement`) as it stood at the turn's instant (the
newest `social.engagement` row before it, its age kept), so the mood line
says what it said then. 633's `seed_mind` puts back the agenda, curiosities
and concerns alive at the turn.

THE TOOL LOOP RUNS WITH STUBBED RESULTS (660's bench stubbed its search by a
cache): every core tool is registered with its real spec, its executor
replaced by one that returns what that tool returned on the live run (the
dump's `tool_calls` rows, in order; a tool the live run did not call answers
"not on the bench"), so the second leg is written over the same result he
heard about.

The arms differ only by 709's prompt changes, set per arm in THIS tree: the
two sealed lines (`prompts/AGENTS.md`'s "one plain sentence" line, from a
per-arm copy of `prompts/`, and `blocks.ON_MY_MIND_INSTRUCTION`), and the
second leg's paragraph in AGENTS.md's Tools section (`AFTER_TOOL`, absent on
`old`, present on every candidate).

Sessions `bench-709-<arm>-<population>-<i>-s<k>`, never `reachy`. Tier A at
priority 2 (645's `PRIORITY`) by `ssh ryan@192.168.88.1 curl`.

Per reply, one JSON line: the arm, the turn, the reply as written (all legs)
and split at the post-tool request (`second_leg`), the mood line and the talk
state the prompt carried, the tools it called, and timings.

Usage: replay.py DUMP.json OUT.jsonl [--arms old,A,B,C] [--samples 3]
       [--populations lively,ordinary,tool] [--limit N] [--dry]
       [--tier-b-key-env NAME]
"""
import argparse
import asyncio
import dataclasses
import datetime as dt
import json
import pathlib
import shutil
import sys
import tempfile
import time

HERE = pathlib.Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(HERE.parent / "bench645"))
sys.path.insert(0, str(HERE.parent / "bench633"))
sys.path.insert(0, str(REPO))

import arms  # noqa: E402
import pairs  # noqa: E402
from make_copy import build_copy  # noqa: E402

#: The two sealed lines as they stand (633), and the three candidates. Each
#: AGENTS entry replaces `AGENTS_OLD` in `prompts/AGENTS.md`; each MIND entry
#: replaces `MIND_OLD` in `blocks.ON_MY_MIND_INSTRUCTION`.
AGENTS_OLD = ("one plain sentence with a subject and a verb, then stop; a second "
              "sentence only when it adds something, or, when your mood line says "
              "the talk is lively, one that moves it forward.")
MIND_OLD = ("I bring one of these in only where it bears on his turn, or, when my "
            "mood line says the talk is lively, after answering where it touches "
            "what he just said.")
CANDIDATES = {
    #: A: the rule, then the exception as its own sentence, "one more".
    "A": (("one plain sentence with a subject and a verb, then stop. Only when your "
           "mood line says the talk is lively may you add one more sentence, and only "
           "one, that moves it forward; never a second thing."),
          ("I bring one of these in only where it bears on his turn, or, when my mood "
           "line says the talk is lively, as the one more sentence after my answer, "
           "where it touches what he just said.")),
    #: B: the rule says it is the whole reply; the exception says "exactly one".
    "B": (("one plain sentence with a subject and a verb, then stop: that is the whole "
           "reply. When your mood line says the talk is lively, the reply may go on by "
           "exactly one sentence that moves the talk forward, and then it stops; "
           "nothing else is added."),
          ("I bring one of these in only where it bears on his turn, or, when my mood "
           "line says the talk is lively, in exactly one sentence after answering, "
           "where it touches what he just said, and nothing after it.")),
    #: C: the exception named as THE exception, with what it is for.
    "C": (("one plain sentence with a subject and a verb, then stop. The one exception: "
           "when your mood line says the talk is lively, add a single sentence that "
           "moves it forward (a question back, or the next thing), and end there."),
          ("I bring one of these in only where it bears on his turn, or, when my mood "
           "line says the talk is lively, as the single sentence I add after "
           "answering, where it touches what he just said.")),
}
ARMS = ("old", *CANDIDATES)
#: 709 (2): the second leg's instruction, in AGENTS.md's Tools section.
AFTER_TOOL = (
    "\n**After a tool comes back, the answer is short.** He is waiting on what he "
    "asked: give it in one or two sentences from what came back. Do not tell him "
    "the search again or list everything it found, and offer more only when there "
    "is more he would want. A briefing or a reading he asked for (\"read me the "
    "news\", \"read it out\") is the exception: give him that whole.\n")
PREFIX = "bench-709"


def prompts_for(arm: str, root: pathlib.Path) -> pathlib.Path:
    """A copy of this tree's `prompts/` with the arm's AGENTS line."""
    out = root / f"prompts-{arm}"
    if out.exists():
        return out
    shutil.copytree(REPO / "prompts", out)
    agents = (out / "AGENTS.md").read_text("utf-8")
    current = current_agents_line(agents)
    new = AGENTS_OLD if arm == "old" else CANDIDATES[arm][0]
    text = agents.replace(current, new)
    anchor = "See \"Voice placeholders before tool calls\" in `TOOLS.md`.\n"
    assert anchor in text
    text = text.replace(AFTER_TOOL, "")
    if arm != "old":
        text = text.replace(anchor, anchor + AFTER_TOOL)
    (out / "AGENTS.md").write_text(text, "utf-8")
    assert new in text and (AFTER_TOOL in text) == (arm != "old")
    return out


def current_agents_line(agents: str) -> str:
    """The tree's own "one plain sentence" clause, whichever wording it carries."""
    for text in (AGENTS_OLD, *(c[0] for c in CANDIDATES.values())):
        if text in agents:
            return text
    sys.exit("prompts/AGENTS.md carries none of the bench's wordings")


def set_arm(arm: str) -> None:
    """The arm's On-my-mind line, in this process."""
    from brain.context import blocks

    mind = blocks.ON_MY_MIND_INSTRUCTION
    current = next(t for t in (MIND_OLD, *(c[1] for c in CANDIDATES.values()))
                   if t in mind)
    blocks.ON_MY_MIND_INSTRUCTION = mind.replace(
        current, MIND_OLD if arm == "old" else CANDIDATES[arm][1])


def stub_registry(item: dict):
    """Every core tool, real spec, executor answering from the live run."""
    from brain.tools import ToolRegistry, ToolsConfig, build_core_families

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
    asked: list[str] = []

    def executor_for(name: str):
        async def run(arguments, ctx):
            asked.append(name)
            got = recorded.get(name)
            if not got:
                return {"error": f"{name} is not on the bench"}
            n = sum(1 for a in asked if a == name) - 1
            return got[min(n, len(got) - 1)]
        return run

    registry = ToolRegistry()
    cfg = dataclasses.replace(ToolsConfig.from_env({}), memory_sessions=())
    for family, tools in build_core_families(cfg).items():
        registry.register_family(family, [dataclasses.replace(t, executor=executor_for(t.name))
                                          for t in tools])
    return registry, asked


def talk_state_now(item: dict) -> dict | None:
    """The engagement row at the turn's instant, re-stamped to now (its age kept)."""
    from mind import engagement

    row = item.get("engagement_row")
    if not row:
        return None
    st = engagement.fresh()
    who = row["who"]
    st["current"] = who
    st["people"] = {who: {"level": row["level"], "at": time.time() - float(row["age_s"]),
                          "trace": row["trace"], "momentum": row["momentum"],
                          "last_kind": row["last_kind"]}}
    return st


async def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("dump")
    ap.add_argument("out")
    ap.add_argument("--arms", default=",".join(ARMS))
    ap.add_argument("--samples", type=int, default=3)
    ap.add_argument("--populations", default="lively,ordinary,tool")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--dry", action="store_true")
    ap.add_argument("--tier-b-url", default="http://192.168.88.3:8004")
    ap.add_argument("--tier-b-model", default="tier-b")
    ap.add_argument("--tier-b-key-env", default="")
    args = ap.parse_args()
    import os

    from brain.gateway import GatewayConfig, ModelGateway, TierConfig
    from brain.store import Store
    from mind.common import epoch, write_state

    from mind import engagement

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
    stamps, sends = arms.Stamps(), arms.SendStamps(gateway)
    sends.wrap()
    cache = arms.CachedRoute(out.with_suffix(".search-cache.json"), arms.dry_search, dry=True)
    targs = argparse.Namespace(all_kinds=False, dry=args.dry)
    work = pathlib.Path(tempfile.mkdtemp(prefix="b709-", dir=str(out.parent)))
    arm_list = args.arms.split(",")
    roots = {arm: prompts_for(arm, work) for arm in arm_list}
    real_init = pairs.bench_assembler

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
                        set_arm(arm)
                        made = pairs.MADE
                        made.clear()
                        cls = real_init(at_turn)
                        root = roots[arm]

                        class ArmAssembler(cls):
                            def __init__(self, _prompts, _root=root, **kw):
                                super().__init__(_root, **kw)

                        arms.ContextAssembler = ArmAssembler
                        registry, asked = stub_registry(item)
                        if args.dry:
                            gateway.replies[session] = item.get("reply") or "All right."
                            gateway.population = population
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
                            built = made[-1].bench_prompts if made else []
                            tail = built[0].messages[-1]["content"] if built else ""
                            mood = next((ln for ln in tail.splitlines()
                                         if ln.startswith("Mood:")
                                         or "he is keeping his answers short" in ln
                                         or "the talk is lively" in ln.lower()), "")
                            system = json.dumps(built[0].messages[:-1]) if built else ""
                            want_agents = AGENTS_OLD if arm == "old" else CANDIDATES[arm][0]
                            want_mind = MIND_OLD if arm == "old" else CANDIDATES[arm][1]
                            wording = {"agents": json.dumps(want_agents)[1:-1] in system,
                                       "mind": json.dumps(want_mind)[1:-1] in system
                                       or want_mind in tail,
                                       "after_tool": json.dumps(AFTER_TOOL.strip())[1:-1]
                                       in system}
                            run_texts = [t for t in (row.get("reply"),)]
                        sent = row.get("request_sent_ms") or []
                        second = ""
                        deltas = None
                        for _run_id, ds in stamps.t.items():
                            if ds and "".join(x for _t, x in ds) == row.get("reply"):
                                deltas = ds
                                break
                        if deltas and len(sent) >= 2:
                            t0 = deltas[0][0] - (row.get("first_delta_ms") or 0) / 1000.0
                            cut = t0 + sent[1] / 1000.0
                            second = "".join(x for t, x in deltas if t >= cut)
                        rec = {"arm": arm, "sample": k, "population": population, "i": i,
                               "turn_id": item["id"], "turn_ts": item.get("ts"),
                               "session": session, "he": item.get("text"),
                               "reply": row.get("reply"), "second_leg": second,
                               "said_then": [s.get("text") for s in item.get("said") or ()],
                               "talk_then": item.get("talk"), "mood_line": mood,
                               "talk": getattr(built[0], "talk", None) if built else None,
                               "tools_then": item.get("tools"), "tools_called": asked,
                               "requests": row.get("requests"),
                               "request_sent_ms": sent, "state": row.get("state"),
                               "first_delta_ms": row.get("first_delta_ms"),
                               "reply_ms": row.get("reply_ms"), "seeded": seeded,
                               "memory_copy": copied, "texts": run_texts,
                               "wording_sent": wording}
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
