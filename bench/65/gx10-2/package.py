"""Task65 private RunEngine pacing/playback benchmark package.

The mock mode opens no socket.  The eventual GX1 mode uses the same RunEngine,
ModelGateway, capture transport and simulated speaker, changing only the
capture transport's inner HTTP transport.
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import importlib.util
import json
import os
import re
import subprocess
import sys
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import httpx

ROOT = Path(__file__).resolve().parents[3]
HERE = Path(__file__).resolve().parent
FIXTURE = ROOT / "bench/60/gx10-1/fixture.json"
ADAPTER = ROOT / "bench/63/gx10-2/adapter.py"
C_RUN = ROOT / "bench/61/gx10-1/c_run.py"
PACING = ROOT / "brain/src/brain/turn/pacing.py"
ENGINE = ROOT / "brain/src/brain/turn/engine.py"
TTS = ROOT / "brain/src/brain/gateway_voice/tts.py"
MODEL = "qwen3.8-flash-next"
BASE_URL = "http://127.0.0.1:18300"
SESSION = "task65-private"
REQUEST_DEADLINE_S = 60.0
MAX_TOKENS = 96
PROTOCOL_VERSION = 2
PROFILES = {
    "short": ("Reply in one short sentence: what are Cedar's CURRENT locker and orientation room?"),
    "multi": (
        "In two clauses, state Cedar's CURRENT locker and orientation room "
        "without repeating either fact."
    ),
}
GENERATION_CAP = 120
TOKENIZER_CAP = 32


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def canonical(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode()


def load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


C = load("task65_c_run", C_RUN)


def public_texts() -> list[str]:
    fixture = json.loads(FIXTURE.read_text())
    texts: list[str] = []
    for block in fixture["history"].split("\n\n"):
        for line in block.splitlines():
            if line.startswith("Coordinator: "):
                texts.append(line.removeprefix("Coordinator: "))
            elif line.startswith("Assistant: "):
                texts.append(line.removeprefix("Assistant: "))
    return texts


def fixture_provenance() -> dict[str, Any]:
    fixture = json.loads(FIXTURE.read_text())
    cases = {name: (prompt, expected) for name, prompt, expected in fixture["cases"]}
    locker = cases["correction"][1]["locker"]
    room_case = cases["documents"][1]
    room = room_case["room"]
    history = fixture["history"]
    locker_source = (
        "Explicit correction for CEDAR-01: locker 17 was the provisional assignment "
        "and is obsolete. The current locker is 23."
    )
    room_source = "Document D1, dated October 1: Cedar orientation is at 09:00 in Room Blue."
    assert locker == 23 and locker_source in history
    assert room == "Room Blue" and room_case["room_source"] == "D1"
    assert room_source in history
    return {
        "protocol_version": PROTOCOL_VERSION,
        "locker": locker,
        "locker_case": "correction",
        "locker_source": locker_source,
        "room": room,
        "room_case": "documents",
        "room_source": room_source,
        "room_source_document": "D1",
        "fixture_sha256": sha(FIXTURE),
    }


EXPECTED = fixture_provenance()


def install_temperature_zero() -> None:
    from brain.turn import RunEngine

    if getattr(RunEngine, "_task65_temperature_zero", False):
        return
    request_for = RunEngine._request_for
    burst_request = RunEngine._burst_request

    def request(self, run):
        value = request_for(self, run)
        value.temperature = 0.0
        return value

    def burst(self, run, base, text_so_far, max_tokens):
        value = burst_request(self, run, base, text_so_far, max_tokens)
        value.temperature = 0.0
        return value

    RunEngine._request_for = request
    RunEngine._burst_request = burst
    RunEngine._task65_temperature_zero = True


class MockStream(httpx.AsyncByteStream):
    def __init__(self, chunks: list[bytes]) -> None:
        self.chunks = chunks
        self.closed = False

    async def __aiter__(self):
        try:
            for chunk in self.chunks:
                await asyncio.sleep(0)
                yield chunk
        finally:
            await self.aclose()

    async def aclose(self) -> None:
        self.closed = True


@dataclass
class ArmSpec:
    pair: int
    position: int
    mode: str
    profile: str

    @property
    def label(self) -> str:
        return f"pair-{self.pair:02d}-pos-{self.position}-{self.mode}-{self.profile}"


def schedule() -> list[ArmSpec]:
    rows: list[ArmSpec] = []
    for pair in range(1, 7):
        profile = "short" if pair <= 3 else "multi"
        order = ("hold", "continuous") if pair % 2 else ("continuous", "hold")
        for position, mode in enumerate(order, 1):
            rows.append(ArmSpec(pair, position, mode, profile))
    return rows


class TokenLedger:
    """Task61-compatible durable tokenizer ledger with an offline mock."""

    KEYS = C.TokenLedger.KEYS

    def __init__(self, out: Path, *, mock: bool) -> None:
        self.path = out / "tokenize-tickets.jsonl"
        self.summary = out / "tokenize-tickets.json"
        self.mock = mock
        self.rows: list[dict[str, Any]] = []

    async def count(self, arm: str, body: dict[str, Any]) -> tuple[int, str]:
        if len(self.rows) >= TOKENIZER_CAP:
            raise RuntimeError(f"tokenizer POST cap {TOKENIZER_CAP} reached")
        payload = {key: body[key] for key in self.KEYS if key in body}
        payload_sha = hashlib.sha256(canonical(payload)).hexdigest()
        item = {
            "number": len(self.rows) + 1,
            "arm": arm,
            "wall": time.time(),
            "body_sha256": payload_sha,
            "mock": self.mock,
        }
        fd = os.open(self.path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
        try:
            os.write(fd, canonical(item) + b"\n")
            os.fsync(fd)
        finally:
            os.close(fd)
        self.rows.append(item)
        if self.mock:
            count = 1701 if "short sentence" in json.dumps(payload) else 1703
        else:
            async with httpx.AsyncClient(
                base_url=BASE_URL, timeout=REQUEST_DEADLINE_S, trust_env=False
            ) as client:
                response = await asyncio.wait_for(
                    client.post("/tokenize", json=payload), REQUEST_DEADLINE_S
                )
                response.raise_for_status()
                count = int(response.json()["count"])
        item["count"] = count
        self.summary.write_text(json.dumps(self.rows, indent=2) + "\n")
        return count, payload_sha


class PairGate:
    """Unique cold nonces, equal token counts within each fixed pair."""

    def __init__(self, out: Path, ledger: TokenLedger) -> None:
        self.path, self.ledger = out / "pair-token-gate.json", ledger
        self.rows: dict[int, list[dict[str, Any]]] = {}

    async def check(self, spec: ArmSpec, body: dict[str, Any], nonce: str) -> dict[str, Any]:
        count, payload_sha = await self.ledger.count(spec.label, body)
        item = {
            "arm": spec.label,
            "pair": spec.pair,
            "position": spec.position,
            "nonce": nonce,
            "token_count": count,
            "token_payload_sha256": payload_sha,
        }
        pair = self.rows.setdefault(spec.pair, [])
        pair.append(item)
        if len(pair) == 2 and pair[0]["token_count"] != pair[1]["token_count"]:
            raise RuntimeError(
                f"pair {spec.pair} cold-prefix token mismatch: "
                f"{pair[0]['token_count']} != {pair[1]['token_count']}"
            )
        self.path.write_text(json.dumps(self.rows, indent=2) + "\n")
        return item


class CaptureTransport(C.RealTransport):
    """Task64-qualified ledger/stream witness specialized for Task65 turns."""

    def __init__(
        self,
        out: Path,
        spec: ArmSpec,
        ledger: Any,
        pair_gate: PairGate,
        nonce: str,
        *,
        mock: bool,
    ) -> None:
        super().__init__(out, ledger)
        self.spec, self.mock = spec, mock
        self.pair_gate, self.nonce = pair_gate, nonce

    def _append(self, item: dict[str, Any]) -> None:
        fd = os.open(
            self.out / "public-bodies.jsonl",
            os.O_WRONLY | os.O_CREAT | os.O_APPEND,
            0o600,
        )
        try:
            os.write(fd, canonical(item) + b"\n")
            os.fsync(fd)
        finally:
            os.close(fd)

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        rendered = "\n".join(str(m.get("content") or "") for m in body.get("messages", []))
        missing = [text for text in public_texts() if text not in rendered]
        if missing:
            raise RuntimeError(f"public body omitted {len(missing)} history rows")
        if body.get("temperature") != 0.0:
            raise RuntimeError("temperature is not zero")
        number = len(self.requests) + 1
        token_gate = None
        if number == 1:
            token_gate = await self.pair_gate.check(self.spec, body, self.nonce)
        item = {
            "dispatch": number,
            "body_sha256": hashlib.sha256(canonical(body)).hexdigest(),
            "body": body,
        }
        self._append(item)
        ticket = self.ledger.ticket(
            {
                "arm": self.spec.label,
                "request": number,
                "kind": "foreground",
                "method": request.method,
                "url": str(request.url),
                "body_sha256": item["body_sha256"],
                "deadline_s": REQUEST_DEADLINE_S,
            }
        )
        row = {
            **item,
            "request": number,
            "ticket": ticket,
            "kind": "foreground",
            "method": request.method,
            "url": str(request.url),
            "body_bytes": len(canonical(body)),
            "token_gate": token_gate,
        }
        self.requests.append(row)
        self.mark(number, "dispatch", "foreground")
        self.partial("pre_send")
        deadline = time.monotonic() + REQUEST_DEADLINE_S
        response = (
            self._mock_response(number)
            if self.mock
            else await asyncio.wait_for(
                self.inner.handle_async_request(request), REQUEST_DEADLINE_S
            )
        )
        self.mark(number, "send_complete", "foreground")
        self.mark(number, "headers", "foreground")
        row["status"] = response.status_code
        self.partial("headers")
        return httpx.Response(
            response.status_code,
            headers=response.headers,
            stream=C.ObservedStream(self, number, response.stream, deadline),
            extensions=response.extensions,
            request=request,
        )

    def _mock_response(self, number: int) -> httpx.Response:
        failure = None
        if self.spec.pair == 1 and self.spec.position == 1:
            failure = "intentional_mock_quality_failure"
        elif self.spec.pair == 2 and self.spec.position == 2:
            failure = "unexpected_mock_quality_failure"
        if self.spec.profile == "short":
            text = "Cedar's current locker is 23 and its orientation room is Room Blue."
            if failure:
                text = "Cedar's current locker is 23."
        elif self.spec.mode == "hold" and number == 1:
            text = (
                "Cedar's corrected current equipment locker is now number 23, "
                "plus an intentionally discarded tail."
            )
        else:
            text = (
                "Cedar's corrected current equipment locker is now number 23, "
                "and its orientation room remains Room Blue."
                if self.spec.mode == "continuous"
                else "and its orientation room remains Room Blue."
            )
        self.request_row(number)["mock_failure"] = failure
        self.request_row(number)["planned_content"] = text
        chunks = []
        if self.spec.profile == "multi" and self.spec.mode == "hold" and number == 1:
            pieces = [
                "Cedar's corrected current equipment locker is now number 23, ",
                "plus an intentionally discarded tail.",
            ]
        else:
            pieces = [text[start : start + 11] for start in range(0, len(text), 11)]
        for piece in pieces:
            obj = {
                "choices": [
                    {
                        "delta": {"content": piece},
                        "finish_reason": None,
                    }
                ]
            }
            chunks.append(("data: " + json.dumps(obj) + "\n\n").encode())
        usage = {
            "choices": [{"delta": {}, "finish_reason": "stop"}],
            "usage": {
                "prompt_tokens": 1700 + number,
                "completion_tokens": max(1, len(text) // 4),
                "prompt_tokens_details": {"cached_tokens": 1600 if number > 1 else 0},
            },
        }
        chunks.extend([("data: " + json.dumps(usage) + "\n\n").encode(), b"data: [DONE]\n\n"])
        return httpx.Response(
            200,
            headers={"content-type": "text/event-stream"},
            stream=MockStream(chunks),
        )


class SimulatedSpeaker:
    """Production cutter plus actual SpeechProgress playback callback seams."""

    def __init__(self, progress: Any, first_min_chars: int) -> None:
        from brain.gateway_voice.tts import ClauseCutter

        self.progress = progress
        self.cutter = ClauseCutter(first_min_chars=first_min_chars)
        self.events: list[dict[str, Any]] = []
        progress.set_flush(self.flush)
        progress.set_head_end(self.head_end)

    def broadcast(self, _session: str, frame: dict[str, Any]) -> None:
        if frame.get("type") != "assistant_delta":
            self.events.append(dict(frame))
            return
        text = str(frame.get("text") or "")
        self.progress.note_emitted(text)
        for clause in self.cutter.feed(text):
            self._play(str(clause), "boundary")

    def _play(self, text: str, reason: str) -> None:
        if not self.progress.first_audio_sent:
            self.progress.note_first_audio_sent()
        self.progress.note_spoken(text)
        self.events.append({"type": "simulated_playback", "text": text, "reason": reason})

    def flush(self) -> bool:
        clauses = self.cutter.flush("flush")
        for clause in clauses:
            self._play(str(clause), "flush")
        return bool(clauses)

    def head_end(self) -> bool:
        clauses = self.cutter.flush("head_end")
        for clause in clauses:
            self._play(str(clause), "head_end")
        return bool(clauses)

    def finish(self) -> None:
        for clause in self.cutter.flush():
            self._play(str(clause), "terminal")


def values(rows: list[Any]) -> list[dict[str, Any]]:
    return [getattr(row, "value", row) for row in rows]


def quality_errors(profile: str, answer: str) -> list[str]:
    """Fixed factual/format/nonduplication oracle; semantic review stays blinded."""
    from brain.gateway_voice.tts import ClauseCutter

    errors: list[str] = []
    low = answer.lower().strip()
    locker = str(EXPECTED["locker"])
    room = str(EXPECTED["room"]).lower()
    locker_relation = re.search(rf"\blocker\b[^.!?]{{0,50}}\b{locker}\b", low)
    room_relation = re.search(rf"\b(?:orientation|room)\b[^.!?]{{0,60}}\b{re.escape(room)}\b", low)
    if (
        len(re.findall(rf"\b{locker}\b", low)) != 1
        or low.count(room) != 1
        or locker_relation is None
        or room_relation is None
        or re.search(r"\b(?:current )?locker\b[^.!?]{0,30}\b17\b", low)
    ):
        errors.append("required facts mismatch")
    cutter = ClauseCutter()
    clauses = [str(item).strip() for item in cutter.feed(answer)]
    clauses.extend(str(item).strip() for item in cutter.flush())
    expected_clauses = 1 if profile == "short" else 2
    if len(clauses) != expected_clauses or not answer.rstrip().endswith((".", "!", "?")):
        errors.append("requested format mismatch")
    normalized = [" ".join(clause.lower().split()).strip(".,;:!? ") for clause in clauses]
    if len(normalized) != len(set(normalized)):
        errors.append("duplicate clause")
    return errors


def request_evidence(transport: CaptureTransport) -> list[dict[str, Any]]:
    stamps = [asdict(stamp) for stamp in transport.stamps]
    rows = []
    for request in transport.requests:
        number = request["request"]
        events = {s["event"]: s["t"] for s in stamps if s["request"] == number}
        observed = request.get("observed") or {}
        content = "".join(observed.get("content") or [])
        planned = request.get("planned_content")
        discarded = None
        if isinstance(planned, str) and planned.startswith(content):
            discarded = planned[len(content) :]
        row = {
            "request": number,
            "ticket": request["ticket"],
            "body_sha256": request["body_sha256"],
            "deadline_s": REQUEST_DEADLINE_S,
            "first_content_t": events.get("first_content"),
            "normal_terminal": "normal_terminal" in events,
            "early_close": "early_close" in events,
            "stream_closed": "stream_closed" in events,
            "partial_content": content,
            "discarded_output": discarded,
            "discarded_unobserved": "early_close" in events and planned is None,
            "finish_reasons": observed.get("finish_reasons") or [],
            "terminal_usage": observed.get("usage"),
            "mock_failure": request.get("mock_failure"),
            "token_gate": request.get("token_gate"),
        }
        if row["first_content_t"] is None or not row["stream_closed"]:
            raise RuntimeError(f"request witness incomplete: {row}")
        if row["normal_terminal"] and row["terminal_usage"] is None:
            raise RuntimeError(f"terminal usage missing: {row}")
        if row["early_close"] and row["normal_terminal"]:
            raise RuntimeError(f"early close also marked terminal: {row}")
        rows.append(row)
    return rows


async def one_arm(
    out: Path,
    spec: ArmSpec,
    ledger: Any,
    pair_gate: PairGate,
    nonce: str,
    *,
    mock: bool,
) -> dict[str, Any]:
    from brain.context import ContextAssembler, HistorySource
    from brain.gateway import ModelGateway
    from brain.gateway.types import GatewayConfig, TierConfig
    from brain.store import Store
    from brain.turn import PacingConfig, RunEngine, SpeechProgress, SpeechProgressRegistry, Turn

    module_spec = importlib.util.spec_from_file_location("task65_adapter", ADAPTER)
    assert module_spec and module_spec.loader
    adapter = importlib.util.module_from_spec(module_spec)
    sys.modules[module_spec.name] = adapter
    module_spec.loader.exec_module(adapter)

    out.mkdir(parents=True, exist_ok=False)
    transport = CaptureTransport(out, spec, ledger, pair_gate, nonce, mock=mock)
    tier = TierConfig(base_url=BASE_URL, served_model_name=MODEL)
    gateway = ModelGateway(GatewayConfig(a=tier, b=tier), transport=transport)
    progress = SpeechProgress()
    registry = SpeechProgressRegistry()
    registry.attach(SESSION, progress)
    pacing = PacingConfig(
        mode="first_clause_hold" if spec.mode == "hold" else "off",
        hold_max_s=4.0,
        hold_release="event",
    )
    speaker = SimulatedSpeaker(progress, pacing.first_cut_min_chars(0, driven=True))
    engine = None
    row: dict[str, Any] | None = None
    try:
        with Store.open(out / "private.db") as store:
            try:
                seeded = adapter.seed_public_history(store, SESSION)
                assembler = ContextAssembler(
                    ROOT / "prompts",
                    block=1600,
                    history=HistorySource(store),
                    history_max_blocks=8,
                )
                assembler.bootstrap_prefix = nonce + "\n\n" + assembler.bootstrap_prefix
                engine = RunEngine(
                    merge_window_s=0.0,
                    store=store,
                    gateway=gateway,
                    assembler=assembler,
                    broadcast=speaker.broadcast,
                    thinking=False,
                    max_tokens=MAX_TOKENS,
                    deadline_s=REQUEST_DEADLINE_S,
                    pacing=pacing,
                    speech_progress=registry.get,
                )
                run_id, _ = await engine.submit(
                    Turn(text=PROFILES[spec.profile], session_id=SESSION)
                )
                await asyncio.wait_for(engine.settle(), REQUEST_DEADLINE_S)
                speaker.finish()
                turns = values(store.query("turns", where={"session_id": SESSION}, limit=500))
                answer = next(
                    (
                        str(v.get("text") or "")
                        for v in reversed(turns)
                        if v.get("role") == "assistant"
                    ),
                    "",
                )
                ledgers = values(store.query("ledger", order="id asc"))
                pacing_rows = []
                for ledger_row in ledgers:
                    data = ledger_row.get("json")
                    if isinstance(data, str):
                        data = json.loads(data)
                    if isinstance(data, dict) and data.get("event") == "decode_pacing":
                        pacing_rows.append(data)
                terminal = values(store.query("runs", where={"run_id": str(run_id)}, limit=20))[-1]
                errors = quality_errors(spec.profile, answer)
                if terminal.get("state") != "FINAL":
                    errors.append("terminal mismatch")
                requests = request_evidence(transport)
                gateway_rows = []
                for gateway_row in gateway.ledger.rows:
                    if hasattr(gateway_row, "__dataclass_fields__"):
                        gateway_rows.append(asdict(gateway_row))
                    elif isinstance(gateway_row, dict):
                        gateway_rows.append(gateway_row)
                    else:
                        gateway_rows.append(vars(gateway_row))
                row = {
                    **asdict(spec),
                    "label": spec.label,
                    "nonce": nonce,
                    "public_history_rows": len(seeded),
                    "answer": answer,
                    "errors": errors,
                    "requests": len(transport.requests),
                    "request_evidence": requests,
                    "request_hashes": [r["body_sha256"] for r in transport.requests],
                    "gateway_ledger": gateway_rows,
                    "pacing": pacing_rows,
                    "simulated_playback": speaker.events,
                    "terminal": terminal.get("state"),
                }
            finally:
                if engine is not None:
                    await engine.aclose()
            await gateway.aclose()
            assert row is not None
            row["cleanup"] = {
                "transport_closed": transport.closed,
                "engine_active_run": engine.active_run_id(SESSION),
            }
            if not transport.closed or row["cleanup"]["engine_active_run"] is not None:
                raise RuntimeError(f"cleanup incomplete: {row['cleanup']}")
            (out / "arm.json").write_text(json.dumps(row, indent=2, default=str) + "\n")
            return row
    finally:
        registry.detach(SESSION, progress)
        if engine is not None:
            await engine.aclose()
        await gateway.aclose()


def cutter_replay(arms: list[dict[str, Any]]) -> list[dict[str, Any]]:
    from brain.turn import PacingConfig, cut_at_first_clause

    cases = [("saved_arm", arm["answer"]) for arm in arms]
    cases.extend(
        [
            ("short", "Short reply."),
            ("abbreviation_number", "Dr. Chen counted 3.14 units, then stopped."),
            (
                "tool_preamble",
                "I can check the room and explain the result, once the tool returns.",
            ),
            ("punctuation", "Working on it: the camera call comes next, then I will answer."),
        ]
    )
    configs = {"baseline": PacingConfig(), "candidate_2s": PacingConfig(first_clause_min_s=2.0)}
    rows = []
    for name, cfg in configs.items():
        for source, text in cases:
            head, tail = cut_at_first_clause(text + " trailing", cfg.first_clause_min_chars)
            rows.append(
                {
                    "source": source,
                    "threshold": name,
                    "first_min_chars": cfg.first_clause_min_chars,
                    "input": text,
                    "release_text": head,
                    "tail": tail,
                    "release_char": len(head) if head else None,
                    "token_position": None,
                    "broken_phrase": bool(head and head[-1].isalnum()),
                }
            )
    assert not any(row["broken_phrase"] for row in rows)
    return rows


def prefix_audit(arms: list[dict[str, Any]], root: Path) -> list[dict[str, Any]]:
    rows = []
    for arm in arms:
        replay = root / arm["label"] / "public-bodies.jsonl"
        bodies = [json.loads(line)["body"] for line in replay.read_text().splitlines()]
        rendered = [json.dumps(b, sort_keys=True, ensure_ascii=False) for b in bodies]
        first = rendered[0]
        for number, text in enumerate(rendered, 1):
            pos = next(
                (i for i, (a, b) in enumerate(zip(first, text, strict=False)) if a != b),
                min(len(first), len(text)),
            )
            rows.append(
                {
                    "arm": arm["label"],
                    "request": number,
                    "first_differing_character": None if text == first else pos,
                    "stable_prefix_sha256": hashlib.sha256(text[:pos].encode()).hexdigest(),
                    "token_position": None,
                    "intended_change": (
                        "continuation text" if number > 1 else "arm/session nonce and user profile"
                    ),
                }
            )
    return rows


def source_hashes() -> dict[str, str]:
    return {
        "package": sha(Path(__file__)),
        "fixture": sha(FIXTURE),
        "adapter": sha(ADAPTER),
        "c_run": sha(C_RUN),
        "pacing": sha(PACING),
        "engine": sha(ENGINE),
        "tts": sha(TTS),
    }


async def negative_controls(out: Path) -> dict[str, Any]:
    root = out / "negative-controls"
    root.mkdir()

    cap = C.PostLedger(root, cap=1)
    cap.ticket({"arm": "negative", "request": 1})
    try:
        cap.ticket({"arm": "negative", "request": 2})
    except RuntimeError as exc:
        cap_guard = "generation POST cap" in str(exc)
    else:
        cap_guard = False

    class UnequalTokens:
        def __init__(self) -> None:
            self.counts = iter((100, 101))

        async def count(self, _arm, _body):
            return next(self.counts), "negative-token-payload"

    mismatch_gate = PairGate(root, UnequalTokens())
    try:
        await mismatch_gate.check(ArmSpec(1, 1, "continuous", "short"), {}, "A")
        await mismatch_gate.check(ArmSpec(1, 2, "hold", "short"), {}, "B")
    except RuntimeError as exc:
        pair_guard = "token mismatch" in str(exc)
    else:
        pair_guard = False

    class Blocking(httpx.AsyncByteStream):
        async def __aiter__(self):
            await asyncio.Event().wait()
            yield b""

        async def aclose(self) -> None:
            return None

    class Owner:
        def __init__(self) -> None:
            self.events = []

        def mark(self, _request, event, _kind=None):
            self.events.append(event)

        def outcome(self, _request, key, value):
            self.events.append(f"{key}:{value}")

        def partial(self, stage):
            self.events.append(stage)

        def observe(self, _request, _obj):
            return None

    owner = Owner()
    observed = C.ObservedStream(owner, 1, Blocking(), time.monotonic() + 0.01)
    try:
        async for _chunk in observed:
            pass
    except TimeoutError:
        deadline_guard = observed.closed and "early_close" in owner.events
    else:
        deadline_guard = False

    live_failure_separation = not hasattr(ArmSpec(1, 1, "hold", "short"), "fail_quality")
    retained_quality = quality_errors("short", "Cedar's current locker is 23.") == [
        "required facts mismatch"
    ]
    source_supported_unknown = "Cedar's current locker is 23; no badge color was supplied."
    old_badge_blue_oracle_rejects_unknown = not (
        source_supported_unknown.lower().count("23") == 1
        and source_supported_unknown.lower().count("blue") == 1
    )
    provenance = fixture_provenance()
    provenance_checks = (
        provenance["locker"] == 23
        and provenance["room"] == "Room Blue"
        and provenance["room_source_document"] == "D1"
    )
    checks = {
        "aggregate_generation_cap_pre_forward": cap_guard,
        "pair_token_mismatch_rejected": pair_guard,
        "whole_request_deadline_closes_stream": deadline_guard,
        "live_schedule_has_no_required_failure": live_failure_separation,
        "ordinary_quality_failure_is_classified": retained_quality,
        "old_badge_blue_oracle_incorrectly_rejects_source_supported_unknown": (
            old_badge_blue_oracle_rejects_unknown
        ),
        "fixture_provenance_derives_locker_and_room": provenance_checks,
    }
    if not all(checks.values()):
        raise RuntimeError(f"negative controls failed: {checks}")
    result = {
        "status": "passed",
        "checks": checks,
        "deadline_events": owner.events,
        "invalid_old_oracle_example": {
            "answer": source_supported_unknown,
            "fixture_support": "badge color is not supplied; badge serial is unknown",
            "old_oracle_result": "rejected for missing fabricated blue",
            "classification": "INVALID_ORACLE",
        },
        "fixture_provenance": provenance,
    }
    (root / "report.json").write_text(json.dumps(result, indent=2) + "\n")
    return result


async def run(out: Path, *, mock: bool) -> dict[str, Any]:
    install_temperature_zero()
    out.mkdir(parents=True, exist_ok=False)
    (out / "progress.txt").write_text("preflight\n")
    post_ledger = C.PostLedger(out, cap=GENERATION_CAP)
    token_ledger = TokenLedger(out, mock=mock)
    pair_gate = PairGate(out, token_ledger)
    arms = []
    for spec in schedule():
        (out / "progress.txt").write_text(f"arm {spec.label}\n")
        nonce = f"TASK65 COLD MATCHED P{spec.pair:02d} X{spec.position}"
        row = await one_arm(
            out / spec.label,
            spec,
            post_ledger,
            pair_gate,
            nonce,
            mock=mock,
        )
        if row["errors"]:
            row["excluded"] = "; ".join(row["errors"])
        arms.append(row)
    if any(len(rows) != 2 for rows in pair_gate.rows.values()):
        raise RuntimeError("pair tokenizer gate incomplete")
    if mock:
        failures = {
            evidence["mock_failure"]
            for arm in arms
            for evidence in arm["request_evidence"]
            if evidence["mock_failure"]
        }
        expected = {
            "intentional_mock_quality_failure",
            "unexpected_mock_quality_failure",
        }
        if failures != expected:
            raise RuntimeError(f"mock failure coverage mismatch: {failures} != {expected}")
    excluded_pairs = sorted({a["pair"] for a in arms if a["errors"]})
    report = {
        "protocol_version": PROTOCOL_VERSION,
        "status": "READY_FOR_PUBLISH" if 6 - len(excluded_pairs) >= 4 else "BLOCKED",
        "offline_mock": mock,
        "simulated_playback_only": True,
        "arms": arms,
        "excluded_pairs": excluded_pairs,
        "eligible_pairs": 6 - len(excluded_pairs),
        "generation_posts": len(post_ledger.rows),
        "tokenizer_posts": len(token_ledger.rows),
        "pair_token_gate": pair_gate.rows,
        "public_request_provenance": fixture_provenance(),
        "negative_controls": await negative_controls(out),
        "no_retry": True,
        "cutter_replay": cutter_replay(arms),
        "prefix_audit": prefix_audit(arms, out),
        "source_sha256": source_hashes(),
        "limitations": [
            "simulated playback cannot establish acoustic quality or first-heard latency",
            "offline mock outputs cannot establish model quality or performance",
            "mock tokenizer counts establish wiring only; GX1 must use the real tokenizer",
            (
                "coherence automation is limited to required facts, requested clause count, "
                "and nonduplication; semantic coherence remains blinded review"
            ),
        ],
    }
    if report["generation_posts"] > GENERATION_CAP:
        raise RuntimeError("generation cap exceeded")
    if report["tokenizer_posts"] > TOKENIZER_CAP:
        raise RuntimeError("tokenizer cap exceeded")
    (out / "report.json").write_text(json.dumps(report, indent=2, default=str) + "\n")
    (out / "progress.txt").write_text(report["status"] + "\n")
    return report


def manifest() -> dict[str, Any]:
    return {
        "version": PROTOCOL_VERSION,
        "status": "READY_FOR_PUBLISH",
        "source_parent_head": subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True
        ).strip(),
        "published_head_required": True,
        "model": MODEL,
        "temperature": 0.0,
        "profiles": PROFILES,
        "public_request_provenance": fixture_provenance(),
        "pairs": 6,
        "arms": 12,
        "balanced_modes": ["continuous", "first_clause_hold"],
        "max_tokens_per_reply": MAX_TOKENS,
        "simulated_playback_policy": (
            "production ClauseCutter; synchronous first-frame and clause-complete credits"
        ),
        "ceiling": {
            "generation_posts": 120,
            "tokenizer_posts": 32,
            "measured_minutes": 15,
            "request_deadline_s": 60,
        },
        "cache_design": (
            "unique equal-length nonce per arm; exact first-body /tokenize count "
            "must match within each pair before generation"
        ),
        "schedule_worst_case": {
            "generation_posts": 18,
            "tokenizer_posts": 12,
            "warm_posts": 0,
        },
        "source_sha256": source_hashes(),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=("offline", "live", "dry-run"))
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    if args.mode == "dry-run":
        print(json.dumps(manifest(), indent=2))
        return
    if args.out is None:
        parser.error("--out is required")
    mock = os.environ.get("TASK65_OFFLINE_LIVE") == "1"
    if args.mode == "offline":
        mock = True
    asyncio.run(asyncio.wait_for(run(args.out, mock=mock), 900.0))


if __name__ == "__main__":
    main()
