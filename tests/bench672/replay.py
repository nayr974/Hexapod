"""BRIEF 672's bench: twenty replayed utterances, with and without the
speculative start.

A harness, not a test (no `test_` prefix, so pytest does not collect it).

Justified because the gain shows only in timing. The utterances are the
`ordinary` population of `tests/bench645/dump.py` (his own voice turns of four
words or more whose run made no tool call, read READ-ONLY from gx10-1's store)
replayed through THIS TREE's `RunEngine` and `ContextAssembler` over the
`tests/bench645/make_copy.py` copy, arm `today` of 645 (no early judgement, no
lookups, no Tier B key), each on a bench session of its own,
`bench-672-<arm>-<kind>-<i>` (never his `reachy`), its eight turns before
seeded as its history.

Two kinds, ten each:
  same   the final equals the pause-time transcript: the pause's speculation
         at `PAUSE_AT_S` (the pause watch's 0.128 s plus a second listen),
         the commit's submit at `SUBMIT_AT_S` (his end of speech to submit,
         p50 702 ms over 14 days)
  more   he goes on speaking: the pause's speculation is on the first half of
         his words, aborted `more_speech` at `RESUME_AT_S`; the whole sentence
         ends `MORE_S` later, its own pause speculates on the whole, and the
         commit submits at the same offsets from that second end
Two arms per utterance, run back to back on separate sessions:
  spec   the speculative start as it lands
  none   no speculation: the turn is submitted at the same instant

Per turn, one JSON line: whether the speculation was adopted and the ms it
saved (`commit_to_submit.speculation`), submit to first delta, submit to first
clause (`cut_at_first_clause` on the delta stream, the speaker's own rule),
the requests made. Commit to first clause is submit to first clause plus the
commit-to-submit leg, which this bench does not replay (p50 92 ms, 667).

Tier A: gx10-1's live engine, its port and served name from the live argv in
the dump, reached by `ssh ryan@192.168.88.1 curl` to 127.0.0.1:<port> (645's
`SshTierA`, no tunnel, no listener), at priority 2 (nightly), so his own turns
are served first. Decode mode `first_clause_hold`, as live.

Usage: replay.py DUMP.json MASTER.db OUT.jsonl [--limit N] [--dry]
--dry: no ssh, no engine: 645's scripted Tier A (with a first-token delay).
"""
import argparse
import asyncio
import json
import pathlib
import shutil
import sys
import tempfile
import time

from brain.context.assembly import ContextAssembler, LiveBlockSource
from brain.context.blocks import approx_tokens
from brain.context.history import HistorySource
from brain.gateway import GatewayConfig, ModelGateway, TierConfig
from brain.store import Store
from brain.tools import ToolRegistry
from brain.turn import RunEngine
from brain.turn.pacing import (
    MODE_FIRST_CLAUSE_HOLD,
    PacingConfig,
    SpeechProgress,
    cut_at_first_clause,
)
from brain.turn.turns import Turn

REPO = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
from tests.bench645.arms import DryGateway, SshTierA, seed  # noqa: E402

BENCH_PREFIX = "bench-672"
PRIORITY = 2
#: The pause watch's four windows plus a second listen at its p50.
PAUSE_AT_S = 0.17
#: His end of speech to the commit's submit, p50 over 14 days (the brief).
SUBMIT_AT_S = 0.702
#: `more`: his voice resumes this long after the first end, and the rest of
#: the sentence takes `MORE_S`.
RESUME_AT_S = 0.30
MORE_S = 1.2
#: A reply's whole wait, past which the turn is recorded as unfinished.
TURN_WAIT_S = 60.0


class Stamps:
    """The broadcast sink: each run's delta arrivals and its terminal."""

    def __init__(self) -> None:
        self.deltas: dict[str, list[tuple[float, str]]] = {}
        self.done: dict[str, asyncio.Event] = {}
        self.run_of: dict[str, str] = {}

    def __call__(self, session_id, frame) -> None:
        now = time.monotonic()
        kind = frame.get("type")
        if kind == "user_message_ack" and frame.get("run_id"):
            self.run_of[session_id] = frame["run_id"]
        elif kind == "assistant_delta":
            self.deltas.setdefault(frame["run_id"], []).append((now, frame.get("text") or ""))
        elif kind == "run_state" and frame.get("state") in ("final", "silent", "aborted",
                                                             "error"):
            self.done.setdefault(session_id, asyncio.Event()).set()


class DelayedDry(DryGateway):
    """645's dry Tier A with a first-token time, so the dry run has a head
    start to measure."""

    TTFT_S = 0.6

    async def _run(self, req):
        await asyncio.sleep(self.TTFT_S)
        async for delta in super()._run(req):
            yield delta


def first_clause_ms(deltas, t0) -> int | None:
    text = ""
    for at, piece in deltas:
        text += piece
        if cut_at_first_clause(text, 0)[0]:
            return int((at - t0) * 1000)
    return int((deltas[-1][0] - t0) * 1000) if deltas else None


ADOPTED: dict[str, object] = {}


def request1_ttft(engine, gateway, run_id, t_submit, deltas) -> int | None:
    spec = ADOPTED.get(run_id)
    if spec is not None:
        if spec.first_delta_at is None or spec.sent_at is None:
            return None
        return int((spec.first_delta_at - spec.sent_at) * 1000)
    after = [t for t in getattr(gateway, "sent", []) if t >= t_submit]
    if not after or not deltas:
        return None
    return int((deltas[0][0] - after[0]) * 1000)


def speculation_row(store, run_id) -> dict | None:
    for row in store.query("ledger", where={"source": "gateway"}, order="id desc", limit=200):
        body = row["json"] if isinstance(row["json"], dict) else json.loads(row["json"])
        if body.get("event") == "commit_to_submit" and body.get("run_id") == run_id:
            return body.get("speculation")
    return None


async def one_turn(engine, store, stamps, gateway, arm, kind, i, item) -> dict:
    session = f"{BENCH_PREFIX}-{arm}-{kind}-{i}"
    assert session != "reachy" and session.startswith(BENCH_PREFIX)
    seed(store, session, item.get("before") or ())
    if isinstance(gateway, DryGateway):
        gateway.replies[session] = item.get("reply") or "All right."
    words = item["text"].split()
    whole = item["text"]
    half = " ".join(words[: max(2, len(words) // 2)])
    stamps.done[session] = asyncio.Event()

    def turn(text):
        return Turn(text=text, session_id=session, trigger="voice", via="voice")

    t_end = time.monotonic()
    if kind == "more":
        if arm == "spec":
            await asyncio.sleep(PAUSE_AT_S)
            await engine.speculate(turn(half))
            await asyncio.sleep(RESUME_AT_S - PAUSE_AT_S)
            engine.abandon_speculation(session, "more_speech")
        await asyncio.sleep(max(0.0, t_end + RESUME_AT_S + MORE_S - time.monotonic()))
        t_end = time.monotonic()
    if arm == "spec":
        await asyncio.sleep(PAUSE_AT_S)
        await engine.speculate(turn(whole))
    await asyncio.sleep(max(0.0, t_end + SUBMIT_AT_S - time.monotonic()))
    t_submit = time.monotonic()
    sent_before = len(getattr(gateway, "sent", []))
    await engine.submit(turn(whole))
    try:
        await asyncio.wait_for(stamps.done[session].wait(), TURN_WAIT_S)
        finished = True
    except TimeoutError:
        finished = False
    await engine.settle()
    run_id = stamps.run_of.get(session)
    deltas = stamps.deltas.get(run_id, [])
    return {
        "session": session, "arm": arm, "kind": kind, "i": i, "finished": finished,
        "words": len(words), "run_id": run_id,
        "speculation": speculation_row(store, run_id),
        "submit_to_first_delta_ms": int((deltas[0][0] - t_submit) * 1000) if deltas else None,
        "submit_to_first_clause_ms": first_clause_ms(deltas, t_submit),
        "requests_after_submit": len(getattr(gateway, "sent", [])) - sent_before,
        #: Tier A's own first-token time for the reply's request 1: the
        #: speculation's (send to first delta into its buffer) when adopted,
        #: else the request sent at or after the submit.
        "request1_ttft_ms": request1_ttft(engine, gateway, run_id, t_submit, deltas),
        "reply": "".join(p for _, p in deltas)[:200],
    }


async def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("dump")
    ap.add_argument("master")
    ap.add_argument("out")
    ap.add_argument("--limit", type=int, default=10, help="utterances per kind")
    ap.add_argument("--dry", action="store_true")
    #: The second arm on an utterance finds its history's prefix cached by the
    #: first, so the order is a knob and a fair reading runs both.
    ap.add_argument("--order", default="spec,none")
    args = ap.parse_args()
    dump = json.load(open(args.dump))
    items = list(dump["populations"].get("ordinary") or [])
    same, more = items[: args.limit], items[args.limit: 2 * args.limit]
    if args.dry:
        #: The dry dump has one ordinary turn: it stands in for every slot.
        same = (same or items)[:1] * min(args.limit, 2)
        more = (more or items)[:1] * min(args.limit, 2)
    out = pathlib.Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    work = pathlib.Path(tempfile.mkdtemp(prefix="b672-", dir=str(out.parent)))
    db = work / "bench.db"
    shutil.copyfile(args.master, db)
    db.chmod(0o600)
    if args.dry:
        gateway = DelayedDry()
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
    #: Count the requests that leave, whatever the gateway.
    gateway.sent = []
    real_stream = gateway.stream_turn

    def counted(req):
        gateway.sent.append(time.monotonic())
        return real_stream(req)

    gateway.stream_turn = counted
    stamps = Stamps()
    progress = SpeechProgress()
    try:
        with Store.open(db) as store, open(out, "w") as fh:
            from brain.context.recall import recall_for_turn

            asm = ContextAssembler(REPO / "prompts", count_tokens=approx_tokens,
                                   live=LiveBlockSource(store), history=HistorySource(store))
            asm.align(approx_tokens)
            engine = RunEngine(
                store=store, gateway=gateway, assembler=asm, broadcast=stamps,
                tools=ToolRegistry([]), recall=recall_for_turn, priority=PRIORITY,
                merge_window_s=0.0,
                pacing=PacingConfig(mode=MODE_FIRST_CLAUSE_HOLD, hold_max_s=0.0),
                speech_progress=lambda sid: progress)
            claim = engine._claim_speculation

            def watched(run, request):
                claim(run, request)
                if getattr(run, "speculation", None) is not None:
                    ADOPTED[run.run_id] = run.speculation

            engine._claim_speculation = watched
            for kind, population in (("same", same), ("more", more)):
                for i, item in enumerate(population):
                    for arm in args.order.split(","):
                        line = await one_turn(engine, store, stamps, gateway, arm, kind,
                                              i, item)
                        fh.write(json.dumps(line) + "\n")
                        fh.flush()
                        print(json.dumps({k: line[k] for k in (
                            "arm", "kind", "i", "speculation", "submit_to_first_delta_ms",
                            "submit_to_first_clause_ms", "request1_ttft_ms")}))
            print("health", json.dumps(engine.speculation_health()))
            await engine.aclose()
    finally:
        with __import__("contextlib").suppress(Exception):
            await gateway.aclose()
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    asyncio.run(main())
