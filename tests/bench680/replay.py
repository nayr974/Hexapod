"""BRIEF 680's bench: twenty replayed turns, the reply in one request or two.

A harness, not a test (no `test_` prefix, so pytest does not collect it).

Justified because the gain is a time: request 2's lead (679's read: cut to
its first delta, median 731 ms on 18 traces) leaves the hand-over only on the
wire. The route is 672's (`tests/bench672/replay.py`): the `ordinary`
population of `tests/bench645/dump.py` (his own voice turns of four words or
more, no tool call, read READ-ONLY from gx10-1's store), replayed through THIS
TREE's `RunEngine` and `ContextAssembler` over the `tests/bench645/make_copy.py`
copy, arm `today` of 645 (no early judgement, no lookups, no Tier B key), each
turn on a bench session of its own, `bench-680-<arm>-<i>` (never `reachy`),
its eight turns before seeded as its history. No speculation.

Two arms per utterance, back to back, the order alternated per utterance (the
second arm finds the first arm's prefix cached):
  one   `BRAIN_FIRST_CLAUSE_ONE_REQUEST` on: one request, read to its end
  two   off: request 1 aborted at clause 0's cut, request 2 from the cut

The voice is the session's own `ClauseCutter` (default rule: clause 0 at its
first boundary, later clauses at sentence ends -- 679's mark cut is not
used), fed every `assistant_delta` as it arrives, with the engine's head
release wired as the session wires it. No TTS is called (the voice box is
live). Per turn, one JSON line:
  cut_to_c1_ms     clause 0's voice request (its cut) -> clause 1's voice
                   request, both as the cutter emits them
  gap_ms           the hand-over gap as sent, MODELLED: clause 1's request
                   less clause 0's, less clause 0's expected audio (results
                   29's fit, `PacingConfig.first_clause_audio_ms`), at 0 when
                   negative; the same text-to-voice is taken on both clauses,
                   so it cancels. Dries INSIDE a clause are not modelled (they
                   are the voice engine's rate); they are read from the live
                   `tts_trace` `handovers` rows after landing.
  c0               clause 0's words, compared across the arms per utterance
  lead_ms          arm `two`: request 2's send -> its first delta (the
                   `decode_pacing` row's own stamps)
  requests         requests that left for the turn

Tier A: gx10-1's live engine, its port and served name from the live argv in
the dump, reached by `ssh ryan@192.168.88.1 curl` to 127.0.0.1:<port> (645's
`SshTierA`) over ONE multiplexed ssh connection (a ControlMaster this script
starts and stops), so a second request does not also pay an ssh handshake,
at priority 2 (nightly), so his own turns are served first.

Usage: replay.py DUMP.json MASTER.db OUT.jsonl [--limit 20] [--dry]
"""
import argparse
import asyncio
import contextlib
import json
import pathlib
import shutil
import subprocess
import sys
import tempfile
import time

from brain.context.assembly import ContextAssembler, LiveBlockSource
from brain.context.blocks import approx_tokens
from brain.context.emotion_tags import spoken_len
from brain.context.history import HistorySource
from brain.gateway import GatewayConfig, ModelGateway, TierConfig
from brain.gateway_voice.tts import ClauseCutter
from brain.store import Store
from brain.tools import ToolRegistry
from brain.turn import RunEngine
from brain.turn.pacing import MODE_FIRST_CLAUSE_HOLD, PacingConfig, SpeechProgress
from brain.turn.turns import Turn

REPO = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
from tests.bench645 import arms as arms645  # noqa: E402
from tests.bench645.arms import DryGateway, SshTierA, seed  # noqa: E402

BENCH_PREFIX = "bench-680"
PRIORITY = 2
TURN_WAIT_S = 60.0
ARMS = {"one": True, "two": False}


class Voice:
    """The session's cutter on the hub's deltas, each clause stamped as it
    is handed to the voice (`_on_delta`), plus the head release."""

    def __init__(self) -> None:
        self.progress = SpeechProgress()
        self.cutter = ClauseCutter()
        self.clauses: list[tuple[float, str]] = []
        self.progress.set_head_end(self.head_end)

    def hear(self, text: str) -> None:
        self.progress.note_emitted(text)
        now = time.monotonic()
        self.clauses += [(now, c) for c in self.cutter.feed(text)]

    def head_end(self) -> bool:
        out = self.cutter.head_end()
        now = time.monotonic()
        self.clauses += [(now, c) for c in out]
        return bool(out)

    def end(self) -> None:
        now = time.monotonic()
        self.clauses += [(now, c) for c in self.cutter.flush("end")]


class Hub:
    def __init__(self) -> None:
        self.voices: dict[str, Voice] = {}
        self.done: dict[str, asyncio.Event] = {}
        self.run_of: dict[str, str] = {}
        self.first: dict[str, float] = {}

    def __call__(self, session_id, frame) -> None:
        kind = frame.get("type")
        if kind == "user_message_ack" and frame.get("run_id"):
            self.run_of[session_id] = frame["run_id"]
        elif kind == "assistant_delta":
            self.first.setdefault(session_id, time.monotonic())
            voice = self.voices.get(session_id)
            if voice is not None:
                voice.hear(frame.get("text") or "")
        elif kind == "run_state" and frame.get("state") in ("final", "silent", "aborted",
                                                             "error"):
            self.done.setdefault(session_id, asyncio.Event()).set()


def pacing_row(store, run_id) -> dict | None:
    for row in store.query("ledger", where={"source": "gateway"}, order="id desc", limit=200):
        body = row["json"] if isinstance(row["json"], dict) else json.loads(row["json"])
        if body.get("event") == "decode_pacing" and body.get("run_id") == run_id:
            return body
    return None


async def one_turn(engines, store, hub, gateway, arm, i, item) -> dict:
    session = f"{BENCH_PREFIX}-{arm}-{i}"
    assert session != "reachy" and session.startswith(BENCH_PREFIX)
    seed(store, session, item.get("before") or ())
    if isinstance(gateway, DryGateway):
        gateway.replies[session] = item.get("reply") or "All right."
    voice = Voice()
    hub.voices[session] = voice
    hub.done[session] = asyncio.Event()
    engine = engines[arm]
    engine.speech_progress = lambda sid, v=voice: v.progress if sid == session else None
    sent_before = len(gateway.sent)
    t_submit = time.monotonic()
    await engine.submit(Turn(text=item["text"], session_id=session, trigger="voice",
                             via="voice"))
    try:
        await asyncio.wait_for(hub.done[session].wait(), TURN_WAIT_S)
        finished = True
    except TimeoutError:
        finished = False
    await engine.settle()
    voice.end()
    run_id = hub.run_of.get(session)
    row = pacing_row(store, run_id) or {}
    clauses = voice.clauses
    c0 = clauses[0] if clauses else None
    c1 = clauses[1] if len(clauses) > 1 else None
    cfg = engine.pacing
    out = {
        "session": session, "arm": arm, "i": i, "finished": finished, "run_id": run_id,
        "requests": len(gateway.sent) - sent_before,
        "first_delta_ms": (int((hub.first[session] - t_submit) * 1000)
                           if session in hub.first else None),
        "c0": c0[1] if c0 else None,
        "c0_ms": int((c0[0] - t_submit) * 1000) if c0 else None,
        "c1_ms": int((c1[0] - t_submit) * 1000) if c1 else None,
        "clauses": len(clauses),
        "lead_ms": row.get("continuation_first_token_ms"),
        "hold_release": row.get("hold_release"),
        "one_request": row.get("one_request"),
    }
    if c0 and c1:
        out["cut_to_c1_ms"] = int((c1[0] - c0[0]) * 1000)
        audio0 = cfg.first_clause_audio_ms(spoken_len(c0[1], head=True))
        out["c0_audio_ms"] = round(audio0, 1)
        out["gap_ms"] = max(0, int((c1[0] - c0[0]) * 1000 - audio0))
    return out


def mux_ssh(control: pathlib.Path) -> None:
    """645's SshTierA, its ssh multiplexed over one master connection."""
    real = asyncio.create_subprocess_exec

    async def exec_(*args, **kw):
        if args and args[0] == "ssh":
            args = ("ssh", "-o", f"ControlPath={control}", *args[1:])
        return await real(*args, **kw)

    arms645.asyncio.create_subprocess_exec = exec_  # the module's own name


async def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("dump")
    ap.add_argument("master")
    ap.add_argument("out")
    ap.add_argument("--limit", type=int, default=20)
    ap.add_argument("--dry", action="store_true")
    args = ap.parse_args()
    dump = json.load(open(args.dump))
    items = list(dump["populations"].get("ordinary") or [])[: args.limit]
    if args.dry:
        items = (items or [])[:1] * min(args.limit, 2)
    out = pathlib.Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    work = pathlib.Path(tempfile.mkdtemp(prefix="b680-", dir=str(out.parent)))
    db = work / "bench.db"
    shutil.copyfile(args.master, db)
    db.chmod(0o600)
    control = work / "ssh-ctl"
    master = None
    if args.dry:
        gateway = DryGateway()
    else:
        port = str((dump.get("tier_a") or {}).get("--port") or "")
        model = str((dump.get("tier_a") or {}).get("--served-model-name") or "")
        if not port.isdigit():
            sys.exit("no Tier A port in the dump: dump.py reads it from the live argv")
        master = subprocess.Popen(["ssh", "-N", "-o", "ControlMaster=yes",
                                   "-o", f"ControlPath={control}", "ryan@192.168.88.1"])
        for _ in range(100):
            if control.exists():
                break
            time.sleep(0.05)
        mux_ssh(control)
        gateway = ModelGateway(GatewayConfig(a=TierConfig(
            base_url=f"http://127.0.0.1:{port}", served_model_name=model),
            #: Arm `today` makes no Tier B call; the tier is named, not keyed.
            b=TierConfig(base_url="http://192.168.88.3:8004", served_model_name="tier-b")),
            transport=SshTierA(port))
    gateway.sent = []
    real_stream = gateway.stream_turn

    def counted(req):
        gateway.sent.append(time.monotonic())
        return real_stream(req)

    gateway.stream_turn = counted
    hub = Hub()
    try:
        with Store.open(db) as store, open(out, "w") as fh:
            from brain.context.recall import recall_for_turn

            asm = ContextAssembler(REPO / "prompts", count_tokens=approx_tokens,
                                   live=LiveBlockSource(store), history=HistorySource(store))
            asm.align(approx_tokens)
            engines = {
                arm: RunEngine(
                    store=store, gateway=gateway, assembler=asm, broadcast=hub,
                    tools=ToolRegistry([]), recall=recall_for_turn, priority=PRIORITY,
                    merge_window_s=0.0,
                    pacing=PacingConfig(mode=MODE_FIRST_CLAUSE_HOLD, hold_max_s=0.0,
                                        one_request=on),
                    speech_progress=lambda sid: None)
                for arm, on in ARMS.items()}
            for i, item in enumerate(items):
                order = ("one", "two") if i % 2 == 0 else ("two", "one")
                for arm in order:
                    line = await one_turn(engines, store, hub, gateway, arm, i, item)
                    line["order"] = order.index(arm)
                    fh.write(json.dumps(line) + "\n")
                    fh.flush()
                    print(json.dumps({k: line.get(k) for k in (
                        "arm", "i", "requests", "first_delta_ms", "cut_to_c1_ms", "gap_ms",
                        "lead_ms", "hold_release")}), flush=True)
            for engine in engines.values():
                await engine.aclose()
    finally:
        with contextlib.suppress(Exception):
            await gateway.aclose()
        if master is not None:
            subprocess.run(["ssh", "-o", f"ControlPath={control}", "-O", "exit",
                            "ryan@192.168.88.1"], capture_output=True)
            with contextlib.suppress(Exception):
                master.wait(timeout=10)
            if master.poll() is None:
                master.terminate()
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    asyncio.run(main())
