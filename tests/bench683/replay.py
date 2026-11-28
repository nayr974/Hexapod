"""BRIEF 683's bench: the early start on twenty turns driven with the LIVE
path's volatility scripted.

A harness, not a test. 672's bench (`tests/bench672/replay.py`, which this
copies) adopted 39 of 40 while live adopted 0 of 23, because the bench's
pause and commit were the same request in everything the live path varies.
Scripted here, per turn, on sessions `bench-683-<arm>-<kind>-<i>` (never his
`reachy`):

  the speaker   the pause's turn carries NO diarizer tag (live: the tags ride
                the engine's final only); the commit's carries `speaker_1` and
                its epoch; one named face (`Ryan`) is in view, as live had it
  the room      `state.room_now` is written 0.4 s before the pause, so the room
                line reads `Seen 0 s ago` at the pause and `Seen 1 s ago` at
                the commit
  the clock     the assembler's clock is set so the pause is at :59.8 of a
                minute and the commit in the next one (`## Now` differs)
  recall        every second read of the same words finds one more line (the
                jitter of a read half a second later)

Per turn one JSON line: the commit's `speculation` outcome (adopted, or the
cause, `differs` and `block`), the recall reads made, submit to first delta.
BAR (the brief): 18 of 20 adopted.

Usage: replay.py DUMP.json MASTER.db OUT.jsonl [--limit N] [--dry-tier-a]
--dry-tier-a: the dump's real turns over the copy, Tier A scripted (645's dry
Tier A with a first-token delay): adoption is decided before Tier A answers.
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
from brain.turn import binder as binder_mod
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

BENCH_PREFIX = "bench-683"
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
#: The room row's age at the pause, and where in its minute the pause falls.
ROOM_AGE_AT_PAUSE_S = 0.4
PAUSE_SECOND = 59.8
EPOCH = "bench683e"


class Binder:
    """One named face in view, as live had it on 12 of the 13."""

    clock = staticmethod(time.time)

    def look(self, now=None):
        return binder_mod.Decision(outcome=binder_mod.BOUND, pid="bench683", name="Ryan",
                                   confidence=0.95, faces=1, age_s=0.2)


class Scripted:
    """The assembler's clock (an offset over the wall) and the room row."""

    def __init__(self) -> None:
        self.offset = 0.0

    def now(self) -> float:
        return time.time() + self.offset

    def set_pause_at(self, wall_pause: float) -> None:
        shifted = wall_pause + self.offset
        self.offset += (PAUSE_SECOND - shifted % 60.0) % 60.0

    def room(self, store, at: float) -> None:
        import datetime as _dt

        row = store.get("state", "room_now") or {}
        held = row.get("json") if isinstance(row, dict) else None
        body = dict(json.loads(held) if isinstance(held, str) else (held or {}))
        stamp = _dt.datetime.fromtimestamp(at, _dt.UTC).isoformat(timespec="milliseconds")
        body.update({"ts": stamp.replace("+00:00", "Z"), "camera_ok": True})
        store.set("state", "room_now", {"json": body}, writer="bench.683")


class JitterRecall:
    """`recall_for_turn`, and a second read of the same words finds one more
    line: the live jitter of a read half a second later."""

    def __init__(self, inner) -> None:
        self.inner = inner
        self.reads: dict[str, int] = {}

    async def __call__(self, store, text, **kwargs):
        import dataclasses

        result = await self.inner(store, text, **kwargs)
        key = f"{kwargs.get('session_id')}|{text}"
        self.reads[key] = self.reads.get(key, 0) + 1
        if self.reads[key] > 1:
            extra = "- (a line that landed half a second later)"
            block = (result.block + "\n" + extra) if result.block else extra
            result = dataclasses.replace(result, block=block)
        return result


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


async def one_turn(engine, store, stamps, gateway, arm, kind, i, item, script=None,
                   recall=None, asm=None) -> dict:
    session = f"{BENCH_PREFIX}-{arm}-{kind}-{i}"
    assert session != "reachy" and session.startswith(BENCH_PREFIX)
    seed(store, session, item.get("before") or ())
    if isinstance(gateway, DryGateway):
        gateway.replies[session] = item.get("reply") or "All right."
    words = item["text"].split()
    whole = item["text"]
    half = " ".join(words[: max(2, len(words) // 2)])
    stamps.done[session] = asyncio.Event()

    def turn(text, tagged=False):
        #: BRIEF 683: the pause untagged, the commit tagged, as live.
        tags = {"speaker": "speaker_1", "speaker_epoch": EPOCH} if tagged else {}
        return Turn(text=text, session_id=session, trigger="voice", via="voice", **tags)

    t_end = time.monotonic()
    wall_end = time.time()
    if kind == "more":
        if arm == "spec":
            await asyncio.sleep(PAUSE_AT_S)
            await engine.speculate(turn(half))
            await asyncio.sleep(RESUME_AT_S - PAUSE_AT_S)
            engine.abandon_speculation(session, "more_speech")
        await asyncio.sleep(max(0.0, t_end + RESUME_AT_S + MORE_S - time.monotonic()))
        t_end = time.monotonic()
        wall_end = time.time()
    if script is not None:
        script.set_pause_at(wall_end + PAUSE_AT_S)
        script.room(store, script.now() + PAUSE_AT_S - ROOM_AGE_AT_PAUSE_S)
    if arm == "spec":
        await asyncio.sleep(PAUSE_AT_S)
        await engine.speculate(turn(whole))
    await asyncio.sleep(max(0.0, t_end + SUBMIT_AT_S - time.monotonic()))
    t_submit = time.monotonic()
    #: The proof the volatility is there: the commit's own build of the same
    #: inputs, now, against the pause's (only on a tree that keeps them).
    volatile = None
    spec = engine._speculations.get(session) if arm == "spec" else None
    if spec is not None and getattr(spec, "blocks", None) and asm is not None:
        from brain.turn import speculation as _spec

        built = asm.build(whole, recall=spec.shadow.recall_block, speaker="Ryan",
                          session_id=session, system_context="")
        mine = _spec.blocks_of(built.messages, built.slots)
        volatile = {"only_volatile": _spec.volatile_difference(spec.blocks, mine),
                    "other": _spec.block_difference(spec.blocks, mine)}
    sent_before = len(getattr(gateway, "sent", []))
    reads_before = sum((recall.reads if recall else {}).values())
    await engine.submit(turn(whole, tagged=True))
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
        "pause_vs_commit_build": volatile,
        "recall_reads": sum((recall.reads if recall else {}).values()) - reads_before,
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
    ap.add_argument("--dry-tier-a", dest="dry", action="store_true")
    #: The second arm on an utterance finds its history's prefix cached by the
    #: first, so the order is a knob and a fair reading runs both.
    ap.add_argument("--order", default="spec")
    #: No face in view and no tag to guess from: the label is not known at the
    #: pause, and the abort names it (the live cause, `speaker_label`).
    ap.add_argument("--no-face", action="store_true")
    args = ap.parse_args()
    dump = json.load(open(args.dump))
    items = list(dump["populations"].get("ordinary") or [])
    same, more = items[: args.limit], items[args.limit: 2 * args.limit]
    out = pathlib.Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    work = pathlib.Path(tempfile.mkdtemp(prefix="b683-", dir=str(out.parent)))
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

            script = Scripted()
            recall = JitterRecall(recall_for_turn)
            asm = ContextAssembler(REPO / "prompts", count_tokens=approx_tokens,
                                   live=LiveBlockSource(store), history=HistorySource(store),
                                   clock=script.now)
            asm.align(approx_tokens)
            engine = RunEngine(
                store=store, gateway=gateway, assembler=asm, broadcast=stamps,
                tools=ToolRegistry([]), recall=recall, priority=PRIORITY,
                face_binder=None if args.no_face else Binder(),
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
                                              i, item, script=script, recall=recall,
                                              asm=asm)
                        fh.write(json.dumps(line) + "\n")
                        fh.flush()
                        print(json.dumps({k: line[k] for k in (
                            "arm", "kind", "i", "speculation", "recall_reads",
                            "pause_vs_commit_build", "submit_to_first_delta_ms",
                            "submit_to_first_clause_ms", "request1_ttft_ms")}))
            health = engine.speculation_health()
            print("health", json.dumps(health))
            fh.write(json.dumps({"health": health}) + "\n")
            await engine.aclose()
    finally:
        with __import__("contextlib").suppress(Exception):
            await gateway.aclose()
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    asyncio.run(main())
