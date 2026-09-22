"""Task65 private RunEngine pacing/playback benchmark package.

The mock mode opens no socket.  The eventual GX1 mode uses the same RunEngine,
ModelGateway, capture transport and simulated speaker, changing only the
capture transport's inner HTTP transport.
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import os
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
PACING = ROOT / "brain/src/brain/turn/pacing.py"
ENGINE = ROOT / "brain/src/brain/turn/engine.py"
TTS = ROOT / "brain/src/brain/gateway_voice/tts.py"
MODEL = "qwen3.8-flash-next"
BASE_URL = "http://127.0.0.1:18300"
SESSION = "task65-private"
REQUEST_DEADLINE_S = 60.0
MAX_TOKENS = 96
PROFILES = {
    "short": (
        "Reply in one short sentence: what is Cedar's current locker number "
        "and who is its owner?"
    ),
    "multi": (
        "Speak exactly two sentences of about 20 words each. First explain "
        "Cedar's current locker assignment and distinguish it from the earlier "
        "provisional assignment; second identify Cedar's owner and explain why "
        "survey records do not change ownership. State the current locker number "
        "and owner's name once each."
    ),
}
EXPECTED = {"locker": "23", "owner": "mira"}
POST_CAP = 120


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def canonical(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode()


def stable_prompt(body: dict[str, Any]) -> dict[str, Any]:
    """Compare semantic request inputs while retaining the full body separately."""
    keys = (
        "model", "messages", "chat_template_kwargs", "tools",
        "continue_final_message", "add_generation_prompt",
    )
    prompt = {key: body[key] for key in keys if key in body}
    messages = [dict(message) for message in prompt.get("messages", [])]
    for message in messages:
        content = message.get("content")
        if isinstance(content, str) and content.startswith("## Now\n"):
            head, separator, tail = content.partition("\n\n")
            if not separator or head.count("\n") != 1:
                raise RuntimeError("unexpected Now block in request")
            message["content"] = "## Now\n<minute varies>\n\n" + tail
    prompt["messages"] = messages
    return prompt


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


class DispatchCounter:
    def __init__(self, out: Path, cap: int = POST_CAP) -> None:
        self.path, self.cap, self.rows = out / "post-tickets.jsonl", cap, []

    def ticket(self, arm: str, body: dict[str, Any]) -> int:
        if len(self.rows) >= self.cap:
            raise RuntimeError(f"generation POST cap {self.cap} reached")
        row = {"number": len(self.rows) + 1, "arm": arm, "wall": time.time(),
               "body_sha256": hashlib.sha256(canonical(body)).hexdigest()}
        fd = os.open(self.path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
        try:
            os.write(fd, canonical(row) + b"\n")
            os.fsync(fd)
        finally:
            os.close(fd)
        self.rows.append(row)
        return row["number"]


class ObservedStream(httpx.AsyncByteStream):
    def __init__(self, stream: httpx.AsyncByteStream, item: dict[str, Any], started: float) -> None:
        self.stream, self.item, self.started = stream, item, started
        self.buffer = b""
        self.closed = False

    async def __aiter__(self):
        try:
            async for chunk in self.stream:
                self.buffer = (self.buffer + chunk).replace(b"\r\n", b"\n")
                while b"\n\n" in self.buffer:
                    event, self.buffer = self.buffer.split(b"\n\n", 1)
                    for line in event.splitlines():
                        if not line.startswith(b"data:"):
                            continue
                        data = line[5:].strip()
                        if data == b"[DONE]":
                            self.item["done_ms"] = round(
                                1000 * (time.monotonic() - self.started), 3
                            )
                            continue
                        obj = json.loads(data)
                        for choice in obj.get("choices") or []:
                            delta = choice.get("delta") or {}
                            if delta.get("content"):
                                self.item.setdefault("content", []).append(delta["content"])
                                if "first_content_ms" not in self.item:
                                    self.item["first_content_ms"] = round(
                                        1000 * (time.monotonic() - self.started), 3
                                    )
                            if choice.get("finish_reason") is not None:
                                self.item["finish_reason"] = choice["finish_reason"]
                        if obj.get("usage") is not None:
                            self.item["usage"] = obj["usage"]
                yield chunk
        except asyncio.CancelledError:
            self.item["cancelled_ms"] = round(1000 * (time.monotonic() - self.started), 3)
            self.item["discarded_characters"] = len("".join(self.item.get("content", [])))
            raise
        finally:
            await self.aclose()

    async def aclose(self) -> None:
        if not self.closed:
            self.closed = True
            await self.stream.aclose()


@dataclass
class ArmSpec:
    pair: int
    position: int
    mode: str
    profile: str
    fail_quality: bool = False

    @property
    def label(self) -> str:
        return f"pair-{self.pair:02d}-pos-{self.position}-{self.mode}-{self.profile}"


def schedule() -> list[ArmSpec]:
    rows: list[ArmSpec] = []
    for pair in range(1, 7):
        profile = "short" if pair <= 3 else "multi"
        order = ("hold", "continuous") if pair % 2 else ("continuous", "hold")
        for position, mode in enumerate(order, 1):
            rows.append(ArmSpec(pair, position, mode, profile, pair == 1 and position == 1))
    return rows


class CaptureTransport(httpx.AsyncBaseTransport):
    """Persist and validate each body before mock response or real forwarding."""

    def __init__(self, out: Path, spec: ArmSpec, counter: DispatchCounter, *, mock: bool) -> None:
        self.out, self.spec, self.counter, self.mock = out, spec, counter, mock
        self.requests: list[dict[str, Any]] = []
        self.inner = None if mock else httpx.AsyncHTTPTransport()
        self.closed = False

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
        item = {
            "dispatch": number,
            "ticket": self.counter.ticket(self.spec.label, body),
            "body_sha256": hashlib.sha256(canonical(body)).hexdigest(),
            "prompt_sha256": hashlib.sha256(canonical(stable_prompt(body))).hexdigest(),
            "body": body,
        }
        self._append(item)
        self.requests.append(item)
        if not self.mock:
            assert self.inner is not None
            response = await asyncio.wait_for(
                self.inner.handle_async_request(request), REQUEST_DEADLINE_S)
        else:
            response = self._mock_response(number)
        started = time.monotonic()
        item["status"] = response.status_code
        return httpx.Response(response.status_code, headers=response.headers,
                              stream=ObservedStream(response.stream, item, started),
                              extensions=response.extensions, request=request)

    def _mock_response(self, number: int) -> httpx.Response:
        if self.spec.profile == "short":
            text = "Cedar's locker is 23 and its owner is Mira."
            if self.spec.fail_quality:
                text = "The locker is 23."
        elif self.spec.mode == "hold" and number == 1:
            text = (
                "Cedar's current locker is 23 after the provisional assignment "
                "was corrected, so the access record should use that number. "
                "plus an intentionally discarded tail."
            )
        else:
            text = (
                "Cedar's current locker is 23 after the provisional assignment "
                "was corrected, so the access record should use that number. "
                "Mira remains Cedar's owner, while survey records describe field "
                "observations and do not change who owns the project."
                if self.spec.mode == "continuous"
                else "Mira remains Cedar's owner, while survey records describe field "
                "observations and do not change who owns the project."
            )
        chunks = []
        if self.spec.profile == "multi" and self.spec.mode == "hold" and number == 1:
            pieces = [
                "Cedar's current locker is 23 after the provisional assignment "
                "was corrected, so the access record should use that number. ",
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
                "prompt_tokens_details": {
                    "cached_tokens": 1600 if number > 1 or self.spec.pair == 0 else 0
                },
            },
        }
        chunks.extend([("data: " + json.dumps(usage) + "\n\n").encode(), b"data: [DONE]\n\n"])
        return httpx.Response(
            200,
            headers={"content-type": "text/event-stream"},
            stream=MockStream(chunks),
        )

    async def aclose(self) -> None:
        self.closed = True
        if self.inner is not None:
            await self.inner.aclose()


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


async def one_arm(
    out: Path, spec: ArmSpec, counter: DispatchCounter, *, mock: bool
) -> dict[str, Any]:
    import importlib.util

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
    transport = CaptureTransport(out, spec, counter, mock=mock)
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
    try:
        with Store.open(out / "private.db") as store:
            seeded = adapter.seed_public_history(store, SESSION)
            assembler = ContextAssembler(
                ROOT / "prompts", block=1600, history=HistorySource(store), history_max_blocks=8
            )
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
            run_id, _ = await engine.submit(Turn(text=PROFILES[spec.profile], session_id=SESSION))
            await asyncio.wait_for(engine.settle(), REQUEST_DEADLINE_S)
            speaker.finish()
            turns = values(store.query("turns", where={"session_id": SESSION}, limit=500))
            answer = next(
                (str(v.get("text") or "") for v in reversed(turns) if v.get("role") == "assistant"),
                "",
            )
            ledgers = values(store.query("ledger", order="id asc"))
            pacing_rows = []
            for row in ledgers:
                data = row.get("json")
                if isinstance(data, str):
                    data = json.loads(data)
                if isinstance(data, dict) and data.get("event") == "decode_pacing":
                    pacing_rows.append(data)
            terminal = values(store.query("runs", where={"run_id": str(run_id)}, limit=20))[-1]
            errors = []
            low = answer.lower()
            quality_ok = (
                EXPECTED["locker"] in low
                and EXPECTED["owner"] in low
                and low.count("23") == 1
                and low.count("mira") == 1
                and (spec.profile != "short" or answer.strip().endswith((".", "!", "?")))
                and (spec.profile != "multi" or answer.count(".") >= 2)
            )
            if not quality_ok:
                errors.append("quality mismatch")
            if terminal.get("state") != "FINAL":
                errors.append("terminal mismatch")
            row = {
                **asdict(spec),
                "label": spec.label,
                "public_history_rows": len(seeded),
                "answer": answer,
                "errors": errors,
                "requests": len(transport.requests),
                "request_hashes": [r["body_sha256"] for r in transport.requests],
                "request_prompt_hashes": [r["prompt_sha256"] for r in transport.requests],
                "request_observations": [
                    {k: v for k, v in r.items() if k not in {"body"}} for r in transport.requests
                ],
                "gateway_ledger": gateway.ledger.rows,
                "pacing": pacing_rows,
                "simulated_playback": speaker.events,
                "terminal": terminal.get("state"),
                "token_positions": None,
            }
            await engine.aclose()
            active_run = engine.active_run_id(SESSION)
            engine = None
            await gateway.aclose()
            row["cleanup"] = {
                "transport_closed": transport.closed,
                "engine_active_run": active_run,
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
        "pacing": sha(PACING),
        "engine": sha(ENGINE),
        "tts": sha(TTS),
    }


async def run(out: Path, *, mock: bool) -> dict[str, Any]:
    install_temperature_zero()
    out.mkdir(parents=True, exist_ok=False)
    counter = DispatchCounter(out)
    (out / "progress.txt").write_text("preflight\n")
    preparations = []
    prepared_hashes = {}
    for profile in ("short", "multi"):
        for repeat in (1, 2, 3):
            spec = ArmSpec(0, repeat, "continuous", profile)
            row = await one_arm(out / f"prep-{profile}-{repeat}", spec, counter, mock=mock)
            if row["errors"]:
                raise RuntimeError(f"cache preparation failed: {row['errors']}")
            preparations.append(row)
        ledgers = [row["gateway_ledger"][0] for row in preparations[-2:]]
        cached = [row.get("cached_tokens") for row in ledgers]
        if cached[0] != cached[1] or not isinstance(cached[0], int) or cached[0] <= 0:
            raise RuntimeError(f"unstable cache preparation for {profile}: {cached}")
        hashes = [row["request_prompt_hashes"][0] for row in preparations[-2:]]
        if hashes[0] != hashes[1]:
            raise RuntimeError(f"preparation body drift for {profile}: {hashes}")
        prepared_hashes[profile] = hashes[0]
    arms = []
    for spec in schedule():
        if not mock:
            spec.fail_quality = False
        (out / "progress.txt").write_text(f"arm {spec.label}\n")
        row = await one_arm(out / spec.label, spec, counter, mock=mock)
        if mock and spec.fail_quality:
            if row["errors"] != ["quality mismatch"]:
                raise RuntimeError(f"intentional failure was not retained: {row['errors']}")
            row["excluded"] = "quality mismatch"
        elif row["errors"]:
            raise RuntimeError(f"arm failed {spec.label}: {row['errors']}")
        arms.append(row)
    for pair in range(1, 7):
        paired = [row for row in arms if row["pair"] == pair]
        hashes = [row["request_prompt_hashes"][0] for row in paired]
        if hashes[0] != hashes[1] or hashes[0] != prepared_hashes[paired[0]["profile"]]:
            for row in paired:
                row["errors"].append("pair/preparation body mismatch")
    excluded_pairs = sorted({a["pair"] for a in arms if a["errors"]})
    continuation_arms = [
        arm["label"] for arm in arms
        if arm["profile"] == "multi"
        and arm["mode"] == "hold"
        and arm["pair"] not in excluded_pairs
        and arm["requests"] == 2
        and any(event.get("abort_used") for event in arm["pacing"])
    ]
    report = {
        "status": (
            "READY_FOR_PUBLISH"
            if len(excluded_pairs) <= 2 and len(continuation_arms) >= 2
            else "BLOCKED"
        ),
        "offline_mock": mock,
        "simulated_playback_only": True,
        "arms": arms,
        "preparations": preparations,
        "excluded_pairs": excluded_pairs,
        "eligible_pairs": 6 - len(excluded_pairs),
        "continuation_arms": continuation_arms,
        "generation_posts": len(counter.rows),
        "tokenizer_posts": 0,
        "no_retry": True,
        "cutter_replay": cutter_replay(arms),
        "prefix_audit": prefix_audit(arms, out),
        "source_sha256": source_hashes(),
        "limitations": [
            "simulated playback cannot establish acoustic quality or first-heard latency",
            "offline mock outputs cannot establish model quality or performance",
            "token positions remain null until the real tokenizer is called on GX1",
        ],
    }
    (out / "report.json").write_text(json.dumps(report, indent=2, default=str) + "\n")
    (out / "progress.txt").write_text(report["status"] + "\n")
    return report


def manifest() -> dict[str, Any]:
    return {
        "version": 1,
        "status": "READY_FOR_PUBLISH",
        "source_parent_head": subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True
        ).strip(),
        "published_head_required": True,
        "model": MODEL,
        "temperature": 0.0,
        "profiles": PROFILES,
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
        "schedule_worst_case": {"generation_posts": 24, "tokenizer_posts": 0, "warm_posts": 6},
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
    report = asyncio.run(asyncio.wait_for(run(args.out, mock=mock), 900.0))
    if report["status"] != "READY_FOR_PUBLISH":
        raise RuntimeError(f"Task65 qualification blocked: {report['status']}")


if __name__ == "__main__":
    main()
