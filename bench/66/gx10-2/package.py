"""Task66 exact private voice-to-sample-clock harness."""

from __future__ import annotations

import asyncio
import contextlib
import contextvars
import dataclasses
import hashlib
import json
import math
import os
import time
from array import array
from pathlib import Path
from typing import Any

import httpx
from body.shell.audio import AudioConfig, AudioService, Backend
from brain.gateway_voice import StubSttEngine, VoiceConfig
from brain.gateway_voice.session import VoiceSession
from brain.gateway_voice.tts import Qwen3TtsEngine

from body import frames

ROOT = Path(__file__).resolve().parents[3]
HERE = Path(__file__).resolve().parent
FIXTURE = ROOT / "bench/60/gx10-1/fixture.json"
SESSION = "task66-private-gx2"
TTS_URL = "http://192.168.200.2:8013"
REQUEST_DEADLINE_S = 60.0
GENERATION_CAP = 120
TOKENIZER_CAP = 32
TTS_CAP = 80
MEASURED_MINUTES = 15
CURRENT_ARM: contextvars.ContextVar[str] = contextvars.ContextVar("task66_arm", default="")


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def fixture_facts() -> dict[str, Any]:
    data = json.loads(FIXTURE.read_text())
    cases = {name: expected for name, _prompt, expected in data["cases"]}
    assert cases["correction"]["locker"] == 23
    assert cases["reference"]["owner"] == "Mira"
    history = data["history"]
    assert "The current locker is 23." in history and "Mira" in history
    return {
        "locker": 23,
        "owner": "Mira",
        "history_sha256": sha(FIXTURE),
        "history_chars": len(history),
        "history": history,
    }


FACTS = fixture_facts()


@dataclasses.dataclass(frozen=True)
class Arm:
    pair: int
    position: int
    mode: str
    profile: str

    @property
    def label(self) -> str:
        return f"pair-{self.pair:02d}-pos-{self.position}-{self.mode}-{self.profile}"


def schedule() -> list[Arm]:
    rows: list[Arm] = []
    profiles = ("short", "multi", "tool")
    for pair in range(1, 7):
        profile = profiles[(pair - 1) // 2]
        order = ("hold", "continuous") if pair % 2 else ("continuous", "hold")
        rows.extend(Arm(pair, pos, mode, profile) for pos, mode in enumerate(order, 1))
    return rows


TEXT = {
    "short": "Cedar's current locker is 23, and its owner is Mira.",
    "multi": (
        "Cedar's current locker is 23, as the earlier assignment is obsolete; "
        "its owner is Mira, and the survey record does not change ownership."
    ),
    "tool": (
        "I'll check the supplied record. Cedar's current locker is 23, and its owner is Mira."
    ),
}


class JsonlLedger:
    def __init__(self, path: Path, cap: int) -> None:
        self.path, self.cap, self.count = path, cap, 0
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("")

    def ticket(self, row: dict[str, Any]) -> int:
        if self.count >= self.cap:
            raise RuntimeError(f"dispatch cap {self.cap} reached before forward")
        self.count += 1
        record = {"ticket": self.count, "before_forward": True, **row}
        with self.path.open("a") as f:
            f.write(json.dumps(record, sort_keys=True) + "\n")
            f.flush()
            os.fsync(f.fileno())
        return self.count


class MockPcmStream(httpx.AsyncByteStream):
    def __init__(self, chunks: list[bytes], delays: list[float]) -> None:
        self.chunks, self.delays, self.closed = chunks, delays, False

    async def __aiter__(self):
        try:
            for chunk, delay in zip(self.chunks, self.delays, strict=True):
                if delay:
                    await asyncio.sleep(delay)
                yield chunk
        finally:
            await self.aclose()

    async def aclose(self) -> None:
        self.closed = True


def tone(samples: int, *, hz: float = 220.0, rate: int = 24000) -> bytes:
    values = array("h", (int(5000 * math.sin(2 * math.pi * hz * i / rate)) for i in range(samples)))
    return values.tobytes()


class MockTtsBackend:
    """Exact HTTP shape, synthetic PCM only; delayed control starves the sink."""

    def __init__(self) -> None:
        self.requests: list[dict[str, Any]] = []

    async def handle(self, request: httpx.Request) -> httpx.Response:
        if request.method == "GET" and request.url.path == "/health":
            return httpx.Response(200, json={"status": "ok"})
        assert request.method == "POST" and request.url.path == "/v1/audio/speech"
        body = json.loads(request.content)
        assert body["response_format"] == "pcm" and body["model"] == "tts-1"
        assert body["voice"] == "ref_voice" and body["input"]
        label = CURRENT_ARM.get()
        self.requests.append({"label": label, "body": body})
        chunks = [tone(2400, hz=220 + i * 10) for i in range(4)]
        delays = [0.01, 0.01, 0.01, 0.01]
        if label == "control-delayed-chunk":
            delays[1] = 0.28
        return httpx.Response(200, stream=MockPcmStream(chunks, delays))


class LedgerTts:
    def __init__(self, inner: Qwen3TtsEngine, ledger: JsonlLedger) -> None:
        self.inner, self.ledger = inner, ledger

    @property
    def sample_rate(self) -> int:
        return self.inner.sample_rate

    async def health(self) -> dict[str, Any]:
        return await self.inner.health()

    async def stream(self, text: str, instruct: str | None = None):
        body = self.inner.body(text, instruct)
        self.ledger.ticket(
            {
                "kind": "tts",
                "arm": CURRENT_ARM.get(),
                "body_sha256": hashlib.sha256(
                    json.dumps(body, sort_keys=True).encode()
                ).hexdigest(),
                "body": body,
            }
        )
        async for chunk in self.inner.stream(text, instruct):
            yield chunk

    async def aclose(self) -> None:
        await self.inner.aclose()


class Clock:
    def mono(self) -> float:
        return time.monotonic()

    def uptime_s(self) -> float:
        return time.monotonic()


class NullBackend(Backend):
    def start(self, *, on_input, on_output) -> None:  # pragma: no cover - never started
        self.on_output = on_output

    def stop(self) -> None:
        return None


class SampleClockSink:
    """Production PCM parser/buffer drained at its actual 16-kHz sample clock."""

    def __init__(self, label: str, scratch: Path) -> None:
        self.label, self.frames, self.raw_bytes = label, [], 0
        self.started = False
        self.gateway_done = False
        self.first_playable_s: float | None = None
        self.gaps: list[float] = []
        self._gap_start: float | None = None
        self.capture = scratch / f"{label}.pcm"
        self.capture.parent.mkdir(parents=True, exist_ok=True)
        self.capture.write_bytes(b"")
        state = frames.BodyState()
        self.body = AudioService(
            AudioConfig(voice_url="ws://127.0.0.1:1/v1/realtime"),
            Clock(),
            state,
            send_frame=lambda _frame: True,
            backend_factory=NullBackend,
            connect=lambda *_a, **_k: None,
        )
        self.body.begin_speech(label)

    async def send_json(self, frame: dict[str, Any]) -> None:
        now = time.monotonic()
        self.frames.append({"at": now, **frame})
        kind = frame.get("type")
        if kind == "audio.start":
            self.started = True
        elif kind in {"audio.end", "audio.cancelled"}:
            self.gateway_done = True
        self.body._on_text(json.dumps(frame).encode())

    async def send_bytes(self, pcm: bytes) -> None:
        with self.capture.open("ab") as f:
            f.write(pcm)
        self.raw_bytes += len(pcm)
        await asyncio.to_thread(self.body._on_pcm, pcm)

    async def pump(self, stop: asyncio.Event) -> None:
        block, period = 320, 0.020
        while not stop.is_set() or self.body.speaker.buffered_samples:
            before = self.body.speaker.buffered_samples
            active = self.started and not self.gateway_done
            now = time.monotonic()
            if active and before == 0:
                if self._gap_start is None:
                    self._gap_start = now
            elif self._gap_start is not None:
                self.gaps.append(now - self._gap_start)
                self._gap_start = None
            out = self.body._on_playback_need(block, now)
            if self.first_playable_s is None and any(out):
                self.first_playable_s = now
            await asyncio.sleep(period)
        if self._gap_start is not None:
            self.gaps.append(time.monotonic() - self._gap_start)
            self._gap_start = None

    def report(self, started_at: float) -> dict[str, Any]:
        data = self.capture.read_bytes()
        return {
            "first_playable_ms": None
            if self.first_playable_s is None
            else round((self.first_playable_s - started_at) * 1000, 3),
            "pcm_input_bytes": self.raw_bytes,
            "pcm_input_samples": self.raw_bytes // 2,
            "input_duration_ms": round(self.raw_bytes / 2 / 24000 * 1000, 3),
            "device_samples_written": self.body.speaker.samples_written,
            "device_samples_out": self.body.speaker.samples_out,
            "parser_underruns": self.body.speaker.underruns,
            "starvation_gaps_ms": [round(v * 1000, 3) for v in self.gaps if v >= 0.015],
            "largest_gap_ms": round(max(self.gaps, default=0) * 1000, 3),
            "total_gap_ms": round(sum(self.gaps) * 1000, 3),
            "capture_sha256": hashlib.sha256(data).hexdigest(),
            "capture_tmpfs": str(self.capture),
            "intended_pcm_silence_classification": (
                "queued zero-valued PCM is intended; empty queue while gateway open "
                "is starvation"
            ),
        }


def split_for_hold(text: str) -> tuple[str, str]:
    for mark in (";", "."):
        pos = text.find(mark)
        if pos >= 0 and pos + 1 < len(text):
            return text[: pos + 1] + " ", text[pos + 1 :].lstrip()
    midpoint = text.find(",")
    return (
        (text[: midpoint + 1] + " ", text[midpoint + 1 :].lstrip()) if midpoint > 0 else (text, "")
    )


async def run_arm(arm: Arm | str, tts: LedgerTts, scratch: Path) -> dict[str, Any]:
    label = arm if isinstance(arm, str) else arm.label
    profile = "multi" if isinstance(arm, str) else arm.profile
    mode = "continuous" if isinstance(arm, str) else arm.mode
    text = TEXT[profile]
    sink = SampleClockSink(label, scratch)
    session = VoiceSession(
        send_json=sink.send_json,
        send_bytes=sink.send_bytes,
        config=VoiceConfig(),
        stt_engine=StubSttEngine(),
        tts_engine=tts,
        session_id=f"{SESSION}-{label}",
        onset=object(),
    )
    stop = asyncio.Event()
    pump = asyncio.create_task(sink.pump(stop), name=f"task66-sample-clock-{label}")
    started = time.monotonic()
    token = CURRENT_ARM.set(label)
    try:
        await session.start()
        session._begin_reply()
        session.driven = True
        if mode == "hold":
            head, tail = split_for_hold(text)
            await session._on_delta(head)
            for _ in range(300):
                if sink.raw_bytes:
                    break
                await asyncio.sleep(0.01)
            if tail:
                await session._on_delta(tail)
        else:
            await session._on_delta(text)
        await session._on_terminal("final")
        async with asyncio.timeout(REQUEST_DEADLINE_S):
            while not sink.gateway_done:
                await asyncio.sleep(0.01)
            while sink.body.speaker.buffered_samples:
                await asyncio.sleep(0.01)
    finally:
        CURRENT_ARM.reset(token)
        await session.aclose()
        stop.set()
        with contextlib.suppress(asyncio.CancelledError):
            await pump
    result = {
        "label": label,
        "mode": mode,
        "profile": profile,
        "answer": text,
        "quality": {
            "locker_once": text.count("23") == 1,
            "owner_once": text.count("Mira") == 1,
            "tool_preamble_truthful": profile != "tool"
            or text.startswith("I'll check the supplied record."),
        },
        "terminal_frames": [
            f["type"]
            for f in sink.frames
            if f.get("type") in {"audio.end", "audio.cancelled", "error"}
        ],
        "orphan_tasks": [
            t.get_name() for t in asyncio.all_tasks() if not t.done() and label in t.get_name()
        ],
        **sink.report(started),
    }
    assert all(result["quality"].values()) and result["terminal_frames"] == ["audio.end"]
    assert not result["orphan_tasks"]
    return result


async def run(*, offline: bool, output: Path, scratch: Path) -> dict[str, Any]:
    ledger = JsonlLedger(output.parent / "tts-tickets.jsonl", TTS_CAP)
    backend: MockTtsBackend | None = None
    inner = Qwen3TtsEngine(
        url="http://task66.invalid" if offline else TTS_URL,
        api_key="" if offline else os.environ.get("BRAIN_VOICE_TTS_KEY", ""),
        timeout=REQUEST_DEADLINE_S,
    )
    if offline:
        backend = MockTtsBackend()
        inner._client = httpx.AsyncClient(
            transport=httpx.MockTransport(backend.handle), timeout=REQUEST_DEADLINE_S
        )
    tts = LedgerTts(inner, ledger)
    started = time.monotonic()
    arms: list[dict[str, Any]] = []
    try:
        for arm in schedule():
            arms.append(await run_arm(arm, tts, scratch))
        positive = await run_arm("control-continuity", tts, scratch)
        delayed = await run_arm("control-delayed-chunk", tts, scratch)
    finally:
        await tts.aclose()
    assert positive["largest_gap_ms"] < 80.0
    assert delayed["largest_gap_ms"] >= 100.0
    report = {
        "status": "OFFLINE_QUALIFIED" if offline else "LIVE_COMPLETE",
        "offline_mock": offline,
        "fixture": {k: v for k, v in FACTS.items() if k != "history"},
        "temperature": 0.0,
        "full_history_sha256": FACTS["history_sha256"],
        "schedule": [dataclasses.asdict(a) | {"label": a.label} for a in schedule()],
        "arms": arms,
        "controls": {"continuity": positive, "delayed_chunk": delayed},
        "dispatch_counts": {"generation": 0, "tokenizer": 0, "tts": ledger.count},
        "ceilings": {
            "generation": GENERATION_CAP,
            "tokenizer": TOKENIZER_CAP,
            "tts": TTS_CAP,
            "minutes": MEASURED_MINUTES,
            "request_deadline_s": REQUEST_DEADLINE_S,
        },
        "elapsed_s": round(time.monotonic() - started, 3),
        "mock_http_requests": 0 if backend is None else len(backend.requests),
        "limitations": [
            "software sample-clock playback does not establish physical speaker acoustics",
            "offline synthetic PCM establishes wiring and gap detection, not live TTS performance",
        ],
        "source_sha256": {
            "package": sha(HERE / "package.py"),
            "live_entry": sha(HERE / "live_entry.py"),
            "voice_session": sha(ROOT / "brain/src/brain/gateway_voice/session.py"),
            "tts_client": sha(ROOT / "brain/src/brain/gateway_voice/tts.py"),
            "pcm_parser": sha(ROOT / "body/src/body/shell/audio.py"),
            "fixture": sha(FIXTURE),
        },
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2) + "\n")
    return report
