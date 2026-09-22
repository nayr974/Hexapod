"""Task 64 deterministic admission-v2 package and passive prompt audit.

Offline is the only mode exercised on gx10-2.  ``live`` is an eventual GX1
entry point over the already reviewed Task61 C runner; it is not invoked here.
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import importlib.util
import json
import os
import platform
import sys
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[3]
HERE = Path(__file__).resolve().parent
C_RUN = ROOT / "bench/61/gx10-1/c_run.py"
C_CHECKS = ROOT / "bench/61/gx10-1/c_checks.py"
ADAPTER = ROOT / "bench/63/gx10-2/adapter.py"
FIXTURE = ROOT / "bench/60/gx10-1/fixture.json"
RESULT = ROOT / "docs/results/64-autonomous-performance-benchmark-package.md"
VERSION = 1
FIXED_NAMESPACE = "TASK64-FROZEN-ADMISSION-V2-001"


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def install_temperature_zero() -> dict[str, Any]:
    """Use TurnRequest's supported field without changing production files."""
    from brain.turn.engine import RunEngine

    if getattr(RunEngine, "_task64_temperature_zero", False):
        return {"temperature": 0.0, "already_installed": True}
    original_request = RunEngine._request_for
    original_burst = RunEngine._burst_request

    def request(self, run):
        value = original_request(self, run)
        value.temperature = 0.0
        return value

    def burst(self, run, base, text_so_far, max_tokens):
        value = original_burst(self, run, base, text_so_far, max_tokens)
        value.temperature = 0.0
        return value

    RunEngine._request_for = request
    RunEngine._burst_request = burst
    RunEngine._task64_temperature_zero = True
    return {
        "temperature": 0.0,
        "seam": "TurnRequest.temperature via benchmark-only RunEngine request wrappers",
        "production_files_changed": False,
    }


def first_difference(left: str, right: str) -> int | None:
    for index, (a, b) in enumerate(zip(left, right, strict=False)):
        if a != b:
            return index
    return None if len(left) == len(right) else min(len(left), len(right))


def body_hash(body: dict[str, Any]) -> str:
    raw = json.dumps(body, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(raw).hexdigest()


async def prepare(out: Path) -> dict[str, Any]:
    out.mkdir(parents=True, exist_ok=False)
    progress = out / "progress.txt"
    progress.write_text("starting\n")
    seam = install_temperature_zero()
    c = load("task64_c_run", C_RUN)
    checks = load("task64_c_checks", C_CHECKS)
    adapter = c.adapter

    progress.write_text("running-reused-controls\n")
    controls = await checks.controls()

    class Never(c.httpx.AsyncByteStream):
        async def __aiter__(self):
            await asyncio.Event().wait()
            yield b""

        async def aclose(self):
            return None

    class DeadlineOwner:
        def __init__(self):
            self.events = []

        def mark(self, _request, event, _kind=None):
            self.events.append(event)

        def partial(self, _stage):
            return None

        def observe(self, _request, _obj):
            return None

        def outcome(self, _request, key, value):
            self.outcome_row = [key, value]

    deadline_owner = DeadlineOwner()
    deadline_stream = c.ObservedStream(deadline_owner, 1, Never(), time.monotonic() + 0.01)
    try:
        await anext(deadline_stream.__aiter__())
    except TimeoutError:
        controls["request_deadline_exhaustion"] = True
    else:
        raise AssertionError("request deadline exhaustion did not fail closed")
    restoration_files = [
        ROOT / "bench/61/gx10-1/window_c.py",
        ROOT / "bench/61/gx10-1/c-failure/final-state.json",
    ]
    controls["independent_restoration_reused"] = {
        str(path.relative_to(ROOT)): sha(path) for path in restoration_files
    }

    specs = c.arm_specs(FIXED_NAMESPACE)
    bodies: dict[str, Any] = {}
    audit_rows = []
    progress.write_text("building-production-shaped-bodies\n")
    for index, (pair, position, enabled, label, nonce) in enumerate(specs):
        arm_out = out / "scratch" / label
        arm_out.mkdir(parents=True)
        witness = adapter.WitnessTransport()
        result = await adapter.one_arm(
            arm_out,
            enabled=enabled,
            transport=witness,
            context_prefix=nonce,
            base_url=c.BASE_URL,
            model=c.MODEL,
            onset_to_foreground_s=3.0 if index == 0 else 0.1,
            lead_tolerance_s=0.15,
        )
        foreground = next(r for r in witness.requests if r["kind"] == "foreground")
        warm = witness.requests[0]
        if foreground["body"].get("temperature") != 0.0:
            raise AssertionError("foreground temperature is not pinned to zero")
        expected = c.public_texts()
        for request in witness.requests:
            if request["kind"] not in {"warm", "foreground"}:
                continue
            rendered = "\n".join(
                str(m.get("content") or "") for m in request["body"].get("messages", [])
            )
            if any(text not in rendered for text in expected):
                raise AssertionError(f"{label} request {request['request']} omitted history")
        warm_system = str(warm["body"]["messages"][0]["content"])
        fg_system = str(foreground["body"]["messages"][0]["content"])
        stable = nonce + "\n\n" + adapter.frozen_fixture()["bootstrap"]
        bodies[label] = {
            "pair": pair,
            "position": position,
            "enabled": enabled,
            "nonce": nonce,
            "warm_body_sha256": body_hash(warm["body"]),
            "foreground_body_sha256": body_hash(foreground["body"]),
            "foreground_temperature": foreground["body"].get("temperature"),
            "warm_system": warm_system,
            "foreground_system": fg_system,
            "stable_prefix_sha256": hashlib.sha256(stable.encode()).hexdigest(),
            "history_rows": result["context"]["expected_history_rows"],
        }
        audit_rows.append(
            {
                "arm": label,
                "warm_to_foreground_first_text_difference": first_difference(
                    warm_system, fg_system
                ),
                "stable_prefix_chars": len(stable),
                "stable_prefix_sha256": bodies[label]["stable_prefix_sha256"],
                "token_position": None,
                "token_position_reason": "no tokenizer instrument in offline Task64",
            }
        )

    pair_audit = []
    for pair in range(1, 7):
        rows = [bodies[label] for p, _pos, _enabled, label, _nonce in specs if p == pair]
        a, b = rows
        diff = first_difference(a["warm_system"], b["warm_system"])
        normalized_a = a["warm_system"].replace(a["nonce"], "<ARM-NONCE>")
        normalized_b = b["warm_system"].replace(b["nonce"], "<ARM-NONCE>")
        if normalized_a != normalized_b:
            raise AssertionError(f"pair {pair} has serialization churn beyond nonce")
        pair_audit.append(
            {
                "pair": pair,
                "first_text_difference": diff,
                "difference": "predeclared equal-length arm nonce",
                "normalized_prompts_equal": True,
                "character_lengths": [len(a["warm_system"]), len(b["warm_system"])],
            }
        )

    failure_arm = json.loads(
        (ROOT / "bench/61/gx10-1/c-failure/measurement/pair-01-pos-1-on/arm.json").read_text()
    )
    failure = {
        "preserved": True,
        "errors": failure_arm["errors"],
        "foreground_text": failure_arm["foreground_text"],
        "strict_oracle_passed": False,
        "diagnosis": (
            "Task61 C used the production TurnRequest default temperature=None; "
            "Task61 B explicitly used temperature=0. The answer contained prose before "
            "a correct JSON object and therefore correctly failed the strict whole-output oracle."
        ),
        "retry_authorized": False,
    }

    continuation = {
        "status": "deferred",
        "reason": (
            "Task63 one_arm constructs continuous RunEngine and manually brackets MindLoop hold; "
            "it does not inject PacingConfig, SpeechProgressRegistry, speaker flush/playback, or "
            "mock tool execution. Driving first-clause abort/hold/resume plus a tool "
            "boundary would "
            "require a separate lifecycle harness beyond this one-pass package."
        ),
        "production_path": {
            "cutter": "brain/turn/pacing.py cut_at_first_clause / gateway_voice ClauseCutter",
            "engine": "brain/turn/engine.py::_stream_first_clause_hold",
            "hold": "brain/turn/engine.py::_await_first_clause_hold",
            "continuation": "RunEngine._burst_request(continue_final_message=True)",
            "terminal_delivery": "RunEngine._finalize and SpeechProgress note_head_end",
        },
        "required_future_cases": [
            "short answer ending in request 1",
            "multi-clause abort, simulated first-audio release, continuation",
            "mocked tool boundary with cancellation and head release",
        ],
    }

    schedule = adapter.schedule()
    manifest = {
        "version": VERSION,
        "status": "READY_ADMISSION_CONTINUATION_DEFERRED",
        "source_parent_head": os.popen("git rev-parse HEAD").read().strip(),
        "published_head_required": True,
        "fixed_namespace": FIXED_NAMESPACE,
        "model": c.MODEL,
        "base_url": c.BASE_URL,
        "gx1_repo": "/home/ryan/Repos/Hexapod",
        "supervisor": "bench/64/gx10-2/window_task64.py over reviewed window_c.py",
        "live_child": "bench/64/gx10-2/live_entry.py -> package.py live",
        "admission": {
            "pairs": 6,
            "onset_lead_s": 3.0,
            "temperature": 0.0,
            "generation_posts_worst_case": schedule["generation_posts"],
            "tokenizer_posts_worst_case": 20,
            "measured_minutes": 10,
        },
        "package_ceiling": {
            "generation_posts": 120,
            "tokenizer_posts": 32,
            "measured_minutes": 15,
            "continuation_posts_reserved": 0,
        },
        "continuation": continuation,
        "source_sha256": {
            "package": sha(Path(__file__)),
            "adapter": sha(ADAPTER),
            "c_run": sha(C_RUN),
            "c_checks": sha(C_CHECKS),
            "fixture": sha(FIXTURE),
        },
    }
    report = {
        "version": VERSION,
        "status": manifest["status"],
        "utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "python": sys.version,
        "platform": platform.platform(),
        "controls": controls,
        "temperature_seam": seam,
        "known_failed_quality_case": failure,
        "passive_prefix_audit": {"arms": audit_rows, "pairs": pair_audit},
        "continuation": continuation,
        "manifest": manifest,
        "claims": {"live_speed": None, "live_quality": None, "mock_only": True},
        "original_units": {
            "offline_units_touched": [],
            "live_capture_required": True,
            "restoration_control": "reused Task61 window_c ExecStopPost/final-state evidence",
        },
    }
    (out / "bodies.json").write_text(json.dumps(bodies, indent=2) + "\n")
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    (out / "report.json").write_text(json.dumps(report, indent=2) + "\n")
    progress.write_text("complete READY_ADMISSION_CONTINUATION_DEFERRED\n")
    return report


async def live(out: Path) -> None:
    """Eventual GX1 entry: deterministic admission, strict exclusions retained."""
    install_temperature_zero()
    c = load("task64_live_c_run", C_RUN)
    base_transport = c.RealTransport

    class PublicBodyTransport(base_transport):
        instances = 0

        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            type(self).instances += 1
            if os.environ.get("TASK64_OFFLINE_LIVE") == "1":
                self.inner = MockInner(
                    quality_failure=type(self).instances == 2,
                    block_first=type(self).instances != 1,
                )

        async def handle_async_request(self, request):
            body = json.loads(request.content)
            messages = body.get("messages") or []
            last = str(messages[-1].get("content") or "") if messages else ""
            kind = (
                "foreground"
                if body.get("stream") and "CURRENT locker" in last
                else "warm"
                if body.get("stream")
                else "appraiser"
            )
            if kind in {"warm", "foreground"}:
                rendered = "\n".join(str(m.get("content") or "") for m in messages)
                missing = [text for text in c.public_texts() if text not in rendered]
                if missing:
                    raise RuntimeError(f"public body omitted {len(missing)} history rows")
                if kind == "foreground" and body.get("temperature") != 0.0:
                    raise RuntimeError("foreground temperature is not zero")
            replay = self.out / "public-bodies.jsonl"
            item = {
                "dispatch": len(self.requests) + 1,
                "kind": kind,
                "body_sha256": body_hash(body),
                "body": body,
            }
            fd = os.open(replay, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
            try:
                os.write(fd, (json.dumps(item, separators=(",", ":")) + "\n").encode())
                os.fsync(fd)
            finally:
                os.close(fd)
            return await super().handle_async_request(request)

    class Bytes(c.httpx.AsyncByteStream):
        def __init__(self, chunks, block=False):
            self.chunks, self.block, self.closed = chunks, block, False

        async def __aiter__(self):
            if self.block:
                await asyncio.Event().wait()
            for chunk in self.chunks:
                yield chunk

        async def aclose(self):
            self.closed = True

    class MockInner(c.httpx.AsyncBaseTransport):
        def __init__(self, quality_failure=False, block_first=True):
            self.quality_failure = quality_failure
            self.block_first = block_first
            self.warms = 0

        @staticmethod
        def sse(text, finish=None, usage=None):
            obj = {"choices": [{"delta": {"content": text}, "finish_reason": finish}]}
            if usage is not None:
                obj["usage"] = usage
            return ("data: " + json.dumps(obj) + "\r\n\r\n").encode()

        async def handle_async_request(self, request):
            body = json.loads(request.content)
            messages = body.get("messages") or []
            last = str(messages[-1].get("content") or "") if messages else ""
            usage = {
                "prompt_tokens": 1617,
                "completion_tokens": 8,
                "prompt_tokens_details": {"cached_tokens": 1600},
            }
            if body.get("stream") and "CURRENT locker" in last:
                text = (
                    'Prose before JSON.\n\n{"locker":23}'
                    if self.quality_failure
                    else '{"locker":23}'
                )
                return c.httpx.Response(
                    200,
                    headers={"content-type": "text/event-stream"},
                    stream=Bytes([self.sse(text, "stop", usage), b"data: [DONE]\r\n\r\n"]),
                )
            if body.get("stream"):
                self.warms += 1
                if self.warms == 1 and self.block_first:
                    return c.httpx.Response(
                        200,
                        headers={"content-type": "text/event-stream"},
                        stream=Bytes([], block=True),
                    )
                return c.httpx.Response(
                    200,
                    headers={"content-type": "text/event-stream"},
                    stream=Bytes([self.sse("ok", "stop", usage), b"data: [DONE]\r\n\r\n"]),
                )
            payload = {
                "salience": 5,
                "drive": "curiosity",
                "impulse": "locker changed",
                "suggest": "note",
                "addressed": False,
            }
            return c.httpx.Response(
                200,
                json={
                    "choices": [
                        {"message": {"content": json.dumps(payload)}, "finish_reason": "stop"}
                    ],
                    "usage": usage,
                },
            )

        async def aclose(self):
            return None

    if os.environ.get("TASK64_OFFLINE_LIVE") == "1":
        metric_values = iter(
            [
                (0.0, 0.0, 200),
                *sum(([(0.0, 0.0, 200), (1.0, 0.0, 200)] for _ in range(12)), []),
                (0.0, 0.0, 200),
            ]
        )

        async def mock_metrics(_client):
            return next(metric_values)

        c.scrape_metrics = mock_metrics

        async def mock_token_count(self, arm, body):
            if len(self.rows) >= self.cap:
                raise RuntimeError(f"tokenizer POST cap {self.cap} reached")
            item = {
                "number": len(self.rows) + 1,
                "arm": arm,
                "body_sha256": body_hash(body),
                "count": len(json.dumps(body, sort_keys=True)) // 4,
                "offline_mock": True,
            }
            self.rows.append(item)
            return item["count"]

        c.TokenLedger.count = mock_token_count

    c.RealTransport = PublicBodyTransport
    original_expiry = c.real_expiry_case

    async def validated_expiry(out_path, ledger, _factory=None):
        return await original_expiry(out_path, ledger, PublicBodyTransport)

    c.real_expiry_case = validated_expiry
    original = c.adapter.one_arm

    async def retain_quality_failure(*args, **kwargs):
        try:
            return await original(*args, **kwargs)
        except AssertionError:
            arm_path = Path(args[0]) / "arm.json"
            row = json.loads(arm_path.read_text())
            if row.get("errors") != ["quality mismatch"]:
                raise
            row["excluded"] = "quality mismatch"
            return row

    c.adapter.one_arm = retain_quality_failure
    args = argparse.Namespace(out=out, dry_run=False)
    await c.run(args)
    receipt_path = out / "receipt.json"
    receipt = json.loads(receipt_path.read_text())
    excluded_pairs = sorted({a["pair"] for a in receipt["arms"] if a.get("errors")})
    eligible = 6 - len(excluded_pairs)
    receipt.update(
        task64_status="ADMISSION_COMPLETE",
        excluded_pairs=excluded_pairs,
        eligible_pairs=eligible,
        continuation="skipped: package deferred; admission-only schedule",
    )
    if eligible < 4:
        receipt["task64_status"] = "ADMISSION_INSUFFICIENT_ELIGIBLE_PAIRS"
    receipt_path.write_text(json.dumps(receipt, indent=2, default=str) + "\n")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=("offline", "dry-run", "live"))
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    if args.mode == "dry-run":
        manifest = json.loads((HERE / "manifest.json").read_text())
        print(json.dumps(manifest, indent=2))
        return
    if args.out is None:
        parser.error("--out is required")
    if args.mode == "offline":
        report = asyncio.run(asyncio.wait_for(prepare(args.out), 600))
        print(json.dumps({"status": report["status"]}))
    else:
        asyncio.run(asyncio.wait_for(live(args.out), 900))


if __name__ == "__main__":
    main()
