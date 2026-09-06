#!/usr/bin/env python3
"""Task 11 Part A arms 3 and 4: the full driven path, with the real container.

The wiring is the C.2 contract fixtures' own (`tests/contract/
test_voice_protocol_v1.py`: `build`, `SteppedRunEngine`, `add_submit_route`,
`wait_for_driven`, the `{"type":"tts","driven":true}` attach) with two
substitutions: the TTS double is replaced by the real
`Qwen3TtsEngine` against `127.0.0.1:8013`, and the run engine emits **one
clause and then stops** -- no tail, no terminal -- so the only thing between
the clause cut and the first PCM frame is the gateway.

Fine-grained timestamps are installed as wrappers, not edits: `_speak_clause`
(the cut, where `first_clause` is stamped), `_enqueue` (the queue), `_speak`
(the worker picked it up), `Qwen3TtsEngine.stream` (the adapter call and its
first yielded chunk), `_begin_audio` (where `first_audio` is stamped) and the
client's own receipt of the first binary frame.

Arm 4 is the same with a ~300-token streaming completion running against Tier
A on :8000 for the whole measurement.

Usage: uv run python bench/11/partA/arm34.py --arm 3|4 [--reps 1]
"""
from __future__ import annotations

import argparse
import contextlib
import json
import pathlib
import statistics
import sys
import threading
import time

ROOT = pathlib.Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "brain" / "src"))
sys.path.insert(0, str(ROOT / "tests" / "contract"))

from brain.body import Hub, frames  # noqa: E402
from brain.gateway_voice import VoiceConfig, StubSttEngine, mount_voice  # noqa: E402
from brain.gateway_voice import session as session_mod  # noqa: E402
from brain.gateway_voice.tts import Qwen3TtsEngine  # noqa: E402
from fastapi import FastAPI  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

CLAUSES = json.loads((pathlib.Path(__file__).with_name("clauses.json")).read_text())
URL = "http://127.0.0.1:8013"

MARKS: list[tuple[str, float, object]] = []


def mark(name, extra=None):
    MARKS.append((name, time.monotonic(), extra))


# ------------------------------------------------------------------ probes


def install_probes() -> None:
    VS = session_mod.VoiceSession
    orig_speak_clause = VS._speak_clause
    orig_enqueue = VS._enqueue
    orig_speak = VS._speak
    orig_begin = VS._begin_audio
    orig_send_frames = VS._send_frames
    orig_stream = Qwen3TtsEngine.stream

    async def _speak_clause(self, clause):
        mark("clause_cut", clause[:40])
        return await orig_speak_clause(self, clause)

    async def _enqueue(self, text, instruct):
        mark("enqueue_enter", None)
        r = await orig_enqueue(self, text, instruct)
        mark("enqueue_done", None)
        return r

    async def _speak(self, item):
        mark("worker_picked_up", None)
        return await orig_speak(self, item)

    async def _begin_audio(self):
        mark("begin_audio", None)
        return await orig_begin(self)

    async def _send_frames(self, pcm):
        mark("send_frames_enter", len(pcm))
        r = await orig_send_frames(self, pcm)
        mark("send_frames_done", len(pcm))
        return r

    async def stream(self, text, instruct=None):
        mark("adapter_call", instruct)
        first = True
        async for chunk in orig_stream(self, text, instruct):
            if first:
                mark("adapter_first_chunk", len(chunk))
                first = False
            yield chunk

    VS._speak_clause = _speak_clause
    VS._enqueue = _enqueue
    VS._speak = _speak
    VS._begin_audio = _begin_audio
    VS._send_frames = _send_frames
    Qwen3TtsEngine.stream = stream


# ---------------------------------------------------------------- the app


class OneClauseEngine:
    """A run engine that acks, emits one clause's worth of text, and stops."""

    def __init__(self, hub, text):
        self.hub = hub
        self.text = text
        self.run_id = "r0123456789ab"
        self.turns = []

    async def submit(self, turn):
        self.turns.append(turn)
        sid = turn.session_id
        self.hub.broadcast(sid, frames.user_message_ack(turn.client_msg_id, self.run_id))
        self.hub.broadcast(sid, frames.assistant_delta(self.run_id, 0, self.text))
        return self.run_id, None


def build(engine, hub, tts):
    from brain.turn import Turn

    app = FastAPI()
    config = VoiceConfig(debug_frames=False, drive_turns=False)
    mount_voice(app, config=config, stt_engine=StubSttEngine(), tts_engine=tts,
                engine=engine, hub=hub, ledger=None, vad_factory=lambda: None)

    @app.post("/test/chat-send")
    async def _chat_send(text: str = "hello"):  # noqa: ANN202
        await engine.submit(Turn(text=text, session_id="reachy", trigger="voice",
                                 via="robot"))
        return {"ok": True}

    return app


def wait_for_driven(app, timeout=5.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        for s in list(app.state.voice_sessions):
            if s.driven:
                return s
        time.sleep(0.002)
    raise AssertionError("no driven socket")


# ------------------------------------------------------------- Tier A load


class TierALoad:
    """One background streaming completion of ~300 tokens against :8000."""

    def __init__(self, url="http://127.0.0.1:8000", tokens=300):
        self.url = url
        self.tokens = tokens
        self.stop = threading.Event()
        self.thread = None
        self.bursts = 0

    def _run(self):
        import httpx

        body = {
            "model": "tier-a",
            "messages": [{"role": "user",
                          "content": "Write a long, detailed description of a "
                                     "mountain range at dawn."}],
            "max_tokens": self.tokens, "stream": True, "temperature": 0.8,
        }
        with httpx.Client(timeout=300.0) as c:
            while not self.stop.is_set():
                try:
                    with c.stream("POST", f"{self.url}/v1/chat/completions",
                                  json=body) as r:
                        for _ in r.iter_lines():
                            if self.stop.is_set():
                                break
                    self.bursts += 1
                except Exception as exc:  # noqa: BLE001
                    print("  tier-a load error:", exc)
                    return

    def __enter__(self):
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()
        time.sleep(2.0)  # let decode actually be running
        return self

    def __exit__(self, *a):
        self.stop.set()
        if self.thread:
            self.thread.join(timeout=20)


# ----------------------------------------------------------------- one run


def one(clause, tts) -> dict:
    MARKS.clear()
    hub = Hub()
    engine = OneClauseEngine(hub, clause["prefix"])
    app = build(engine, hub, tts)
    with TestClient(app) as client, client.websocket_connect("/v1/realtime") as ws:
        ws.send_json({"type": "tts", "driven": True})
        wait_for_driven(app)
        t_submit = time.monotonic()
        client.post("/test/chat-send?text=hello")
        first_binary = None
        audio_start = None
        deadline = time.monotonic() + 30
        while time.monotonic() < deadline:
            m = ws.receive()
            if m.get("type") == "websocket.close":
                break
            if m.get("bytes") is not None:
                first_binary = time.monotonic()
                break
            if m.get("text"):
                f = json.loads(m["text"])
                if f.get("type") == "audio.start":
                    audio_start = time.monotonic()
    if first_binary is None:
        raise AssertionError("no PCM in 30 s for %r; marks=%s"
                             % (clause["prefix"], [m[0] for m in MARKS]))
    marks = {name: t for name, t, _ in MARKS}
    cut = marks.get("clause_cut")
    row = {
        "text": clause["text"], "chars": len(clause["text"]),
        "instruct": clause["instruct"],
        "submit_to_cut_ms": (cut - t_submit) * 1e3 if cut else None,
    }

    def d(a, b):
        if marks.get(a) is None or marks.get(b) is None:
            return None
        return (marks[b] - marks[a]) * 1e3

    row.update({
        "cut_to_enqueue_ms": d("clause_cut", "enqueue_done"),
        "enqueue_to_worker_ms": d("enqueue_done", "worker_picked_up"),
        "worker_to_adapter_ms": d("worker_picked_up", "adapter_call"),
        "adapter_to_first_chunk_ms": d("adapter_call", "adapter_first_chunk"),
        "first_chunk_to_begin_audio_ms": d("adapter_first_chunk", "begin_audio"),
        "cut_to_first_audio_ms": d("clause_cut", "begin_audio"),
        "cut_to_client_first_pcm_ms": (first_binary - cut) * 1e3
        if first_binary and cut else None,
        "audio_start_after_cut_ms": (audio_start - cut) * 1e3
        if audio_start and cut else None,
        "first_chunk_bytes": next((e for n, _, e in MARKS
                                   if n == "adapter_first_chunk"), None),
    })
    return row


def p50(xs):
    xs = [x for x in xs if x is not None]
    return statistics.median(xs) if xs else float("nan")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--arm", default="3")
    ap.add_argument("--reps", type=int, default=1)
    ap.add_argument("--tag", default="")
    ap.add_argument("--limit", type=int, default=0)
    args = ap.parse_args()
    install_probes()
    tts = Qwen3TtsEngine(url=URL)
    rows = []
    ctx = TierALoad() if args.arm == "4" else contextlib.nullcontext()
    print(f"ARM {args.arm}: driven path, real container"
          + (" + Tier A decoding" if args.arm == "4" else " (Tier A idle)"))
    with ctx:
        for rep in range(args.reps):
            for c in (CLAUSES[: args.limit] if args.limit else CLAUSES):
                r = one(c, tts)
                r["rep"] = rep
                rows.append(r)
                print("  cut->first_audio %6.0f ms  (adapter %6.0f, queue %5.1f, "
                      "worker->call %5.1f)  client_pcm %6.0f  %r"
                      % (r["cut_to_first_audio_ms"] or -1,
                         r["adapter_to_first_chunk_ms"] or -1,
                         r["cut_to_enqueue_ms"] or -1,
                         r["worker_to_adapter_ms"] or -1,
                         r["cut_to_client_first_pcm_ms"] or -1,
                         c["text"][:36]))
                time.sleep(8.0)  # let the abandoned clause finish inside the container
    print("--- ARM %s ---" % args.arm)
    for k in ("submit_to_cut_ms", "cut_to_enqueue_ms", "enqueue_to_worker_ms",
              "worker_to_adapter_ms", "adapter_to_first_chunk_ms",
              "first_chunk_to_begin_audio_ms", "cut_to_first_audio_ms",
              "cut_to_client_first_pcm_ms"):
        vals = [r[k] for r in rows]
        print("  %-32s p50 %8.1f ms   min %8.1f  max %8.1f"
              % (k, p50(vals), min(v for v in vals if v is not None),
                 max(v for v in vals if v is not None)))
    name = f"arm{args.arm}{args.tag}.json"
    (pathlib.Path(__file__).with_name(name)).write_text(json.dumps(rows, indent=1))


if __name__ == "__main__":
    main()
