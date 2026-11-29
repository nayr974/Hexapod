"""BRIEF 659's bench: results 94's 36 reply-style prompts, the soul before and
after, nothing else changed.

A harness, not a test (no `test_` prefix, so pytest does not collect it).

Justified because he called it an experiment (decision 259). Each prompt is
sent through THIS TREE's `RunEngine` and `ContextAssembler` over the
`tests/bench645/make_copy.py` copy of the store, arm `today` of 645 (no early
judgement, no lookups, no Tier B key), on a bench session of its own,
`bench-659-<arm>-<Pnn>-<draw>` (never his `reachy`), with no history: the
prompt is the session's first turn.

Two arms, and the soul is the only thing between them:
  before  the SOUL.md the running brain loads: Ryan's own console override
          on gx10-1 (2026-11-05, sha 15d77ef0), exactly as it is
  after   the tree's `prompts/SOUL.md` as 659 lands it
Each arm's assembler reads a private prompts root (this tree's `prompts/`
with that arm's SOUL.md) and an EMPTY state directory, so no override on this
box can leak into either. The order alternates per prompt and draw, so a
drift in the engine falls on both arms alike.

Per turn the system message the engine was sent is checked for its arm's own
soul line (`ARM_LINE`); a turn whose prompt carried the other arm's soul is an
error, not a row.

Tools (`--tools`): the live turn's 27, by name the list gx10-1's `/health`
publishes (`tools.names`), built from the brain's own builders (the core
families, rest, Home Assistant, the briefing, Roon's paired transport) with
every executor replaced by one stub that answers `{"ok": false, "error": "not
on the bench"}`. Nothing is executed; the model sees the schema a live turn
sends and a refusal for any call, and the turn goes on to its reply.

Tier A: gx10-1's live engine, its port and served name from the live argv in
the dump, reached by `ssh ryan@192.168.88.1 curl` (645's `SshTierA`), at
priority 2 (nightly), so his own turns are served first.

Usage: soul.py DUMP.json MASTER.db PROMPTS36.json SOUL_BEFORE SOUL_AFTER OUT.jsonl
               [--draws N] [--limit N] [--tools NAMES.json] [--dry]
--dry: no ssh, no engine: 645's scripted Tier A, a dashed reply for `before`
and a plain one for `after`, so the scorer has something to tell apart.
"""
import argparse
import asyncio
import contextlib
import dataclasses
import json
import pathlib
import shutil
import sys
import tempfile
import time

from brain.context import bootstrap as _bootstrap
from brain.context.assembly import ContextAssembler, LiveBlockSource
from brain.context.blocks import approx_tokens
from brain.context.history import HistorySource
from brain.gateway import GatewayConfig, ModelGateway, TierConfig
from brain.store import Store
from brain.tools import ToolRegistry
from brain.turn import RunEngine
from brain.turn.turns import Turn

REPO = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
from tests.bench645.arms import DryGateway, SshTierA  # noqa: E402

BENCH_PREFIX = "bench-659"
PRIORITY = 2
TURN_WAIT_S = 90.0
ARMS = ("before", "after")
#: A line only that arm's soul carries, looked for in the system message sent.
ARM_LINE = {"before": "'high reach' was never going to get past me",
            "after": "I talk like someone who lives here. Short and warm."}
DRY_REPLY = {"before": "Morning — the kettle's on, and I'd rather you had tea.",
             "after": "Morning. The kettle's on."}


class Frames:
    def __init__(self) -> None:
        self.text: dict[str, str] = {}
        self.done: dict[str, asyncio.Event] = {}
        self.run_of: dict[str, str] = {}

    def __call__(self, session_id, frame) -> None:
        kind = frame.get("type")
        if kind == "user_message_ack" and frame.get("run_id"):
            self.run_of[session_id] = frame["run_id"]
        elif kind == "assistant_delta":
            self.text[frame["run_id"]] = self.text.get(frame["run_id"], "") + (
                frame.get("text") or "")
        elif kind == "run_state" and frame.get("state") in ("final", "silent", "aborted",
                                                             "error"):
            self.done.setdefault(session_id, asyncio.Event()).set()


#: Every stubbed call, by session: `[(session, tool name)]`.
CALLS: list[tuple[str, str]] = []


def _stub(name: str):
    async def _not_on_the_bench(arguments, ctx):
        CALLS.append((str(getattr(ctx, "session_id", "") or ""), name))
        return {"ok": False, "error": "not on the bench"}
    return _not_on_the_bench


def live_tools(names_path: str) -> ToolRegistry:
    """The live turn's tool schemas, every executor a stub (module docstring)."""
    from brain.integrations import briefing, roon
    from brain.integrations import home_assistant as ha
    from brain.integrations.base import IntegrationStatus
    from brain.tools import ToolsConfig, build_core_families
    from brain.tools import rest as rest_tools
    from brain.tools.families import CORE_FAMILIES

    cfg = dataclasses.replace(ToolsConfig.from_env({}), families=tuple(CORE_FAMILIES),
                              memory_sessions=())
    fams = build_core_families(cfg)
    fams["rest"] = rest_tools.build(lambda: None)
    fams["home_assistant"] = ha.build_family(None)
    fams["briefing"] = briefing.build_tools(None)
    fams["roon"] = roon.build_transport(IntegrationStatus(name="roon"), "127.0.0.1", None)
    live = set(json.load(open(names_path)))
    built = {t.name for ts in fams.values() for t in ts}
    if built != live:
        raise SystemExit(f"tool names differ from the live list: missing "
                         f"{sorted(live - built)}, extra {sorted(built - live)}")
    registry = ToolRegistry()
    for family, ts in fams.items():
        registry.register_family(family, [dataclasses.replace(t, executor=_stub(t.name))
                                          for t in ts])
    return registry


def prompts_root(work: pathlib.Path, arm: str, soul: pathlib.Path) -> pathlib.Path:
    root = work / f"prompts-{arm}"
    shutil.copytree(REPO / "prompts", root)
    shutil.copyfile(soul, root / "SOUL.md")
    return root


def system_text(req) -> str:
    for m in req.messages:
        if m.get("role") == "system":
            c = m.get("content")
            return c if isinstance(c, str) else json.dumps(c)
    return ""


async def main() -> None:
    ap = argparse.ArgumentParser()
    for a in ("dump", "master", "prompts", "soul_before", "soul_after", "out"):
        ap.add_argument(a)
    ap.add_argument("--draws", type=int, default=2)
    ap.add_argument("--limit", type=int, default=36)
    ap.add_argument("--tools", default="",
                    help="the live tool names (JSON list); offer those schemas")
    ap.add_argument("--dry", action="store_true")
    args = ap.parse_args()
    registry = live_tools(args.tools) if args.tools else ToolRegistry([])
    print(json.dumps({"tools": len(registry.specs() or ())}))
    dump = json.load(open(args.dump))
    prompts = json.load(open(args.prompts))[: args.limit]
    souls = {"before": pathlib.Path(args.soul_before), "after": pathlib.Path(args.soul_after)}
    for arm, path in souls.items():
        assert ARM_LINE[arm] in path.read_text(encoding="utf-8"), (arm, path)
        other = ARM_LINE["after" if arm == "before" else "before"]
        assert other not in path.read_text(encoding="utf-8"), (arm, path)

    out = pathlib.Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    work = pathlib.Path(tempfile.mkdtemp(prefix="b659-", dir=str(out.parent)))
    #: No override from this box's state directory reaches either arm.
    (work / "state").mkdir()
    _bootstrap.STATE_DIR = str(work / "state")
    db = work / "bench.db"
    shutil.copyfile(args.master, db)
    db.chmod(0o600)

    if args.dry:
        gateway = DryGateway()
    else:
        port = str((dump.get("tier_a") or {}).get("--port") or "")
        model = str((dump.get("tier_a") or {}).get("--served-model-name") or "")
        if not port.isdigit():
            sys.exit("no Tier A port in the dump: dump.py reads it from the live argv")
        gateway = ModelGateway(GatewayConfig(a=TierConfig(
            base_url=f"http://127.0.0.1:{port}", served_model_name=model),
            #: Arm `today` makes no Tier B call; the tier is named, not keyed.
            b=TierConfig(base_url="http://192.168.88.3:8004", served_model_name="tier-b")),
            transport=SshTierA(port))
    sent: dict[str, str] = {}
    real_stream = gateway.stream_turn

    def watched(req):
        session = str((req.tags or {}).get("session") or "")
        sent.setdefault(session, system_text(req))
        return real_stream(req)

    gateway.stream_turn = watched
    frames = Frames()
    try:
        with Store.open(db) as store, open(out, "w") as fh:
            from brain.context.recall import recall_for_turn

            engines = {}
            for arm in ARMS:
                asm = ContextAssembler(prompts_root(work, arm, souls[arm]),
                                       count_tokens=approx_tokens,
                                       live=LiveBlockSource(store),
                                       history=HistorySource(store))
                asm.align(approx_tokens)
                soul = next(f for f in asm.files if f.name == "SOUL")
                assert soul.source == "tree" and ARM_LINE[arm] in soul.text, arm
                print(json.dumps({"arm": arm, "soul_sha256": soul.sha256,
                                  "soul_bytes": soul.bytes,
                                  "soul_approx_tokens": approx_tokens(soul.text)}))
                engines[arm] = RunEngine(
                    store=store, gateway=gateway, assembler=asm, broadcast=frames,
                    tools=registry, recall=recall_for_turn, priority=PRIORITY,
                    merge_window_s=0.0)
            k = 0
            for draw in range(args.draws):
                for pid, kind, text in prompts:
                    order = ARMS if k % 2 == 0 else ARMS[::-1]
                    k += 1
                    for arm in order:
                        session = f"{BENCH_PREFIX}-{arm}-{pid}-{draw}"
                        assert session != "reachy" and session.startswith(BENCH_PREFIX)
                        if args.dry:
                            gateway.replies[session] = DRY_REPLY[arm]
                        frames.done[session] = asyncio.Event()
                        t0 = time.monotonic()
                        await engines[arm].submit(Turn(text=text, session_id=session,
                                                       trigger="voice", via="voice"))
                        try:
                            await asyncio.wait_for(frames.done[session].wait(), TURN_WAIT_S)
                            finished = True
                        except TimeoutError:
                            finished = False
                        await engines[arm].settle()
                        system = sent.get(session, "")
                        other = ARM_LINE["after" if arm == "before" else "before"]
                        if ARM_LINE[arm] not in system or other in system:
                            raise SystemExit(f"{session}: the system message did not carry "
                                             f"the {arm} soul")
                        run_id = frames.run_of.get(session)
                        line = {"session": session, "arm": arm, "prompt_id": pid,
                                "kind": kind, "prompt": text, "draw": draw,
                                "finished": finished, "run_id": run_id,
                                "ms": int((time.monotonic() - t0) * 1000),
                                "tool_calls": [n for sid, n in CALLS if sid == session],
                                "reply": frames.text.get(run_id, "")}
                        fh.write(json.dumps(line) + "\n")
                        fh.flush()
                        print(json.dumps({x: line[x] for x in (
                            "arm", "prompt_id", "draw", "finished", "ms")}))
            for e in engines.values():
                await e.aclose()
    finally:
        with contextlib.suppress(Exception):
            await gateway.aclose()
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    asyncio.run(main())
