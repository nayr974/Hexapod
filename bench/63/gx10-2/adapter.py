"""Offline qualification and reusable Task 61C private-lifecycle adapter.

No Brain lifespan, service, socket, or model endpoint is started.  A GX1 runner may
replace ``WitnessTransport`` but must retain the event/checker contract below.
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import os
import platform
import sys
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import httpx

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
TASK60 = ROOT / "bench/60/gx10-1"
FIXTURE_PATH = TASK60 / "fixture.json"
sys.path.insert(0, str(TASK60))
from suite import objective  # noqa: E402


def frozen_fixture() -> dict[str, Any]:
    fixture = json.loads(FIXTURE_PATH.read_text())
    claimed = fixture.pop("sha256")
    actual = hashlib.sha256(
        json.dumps(fixture, sort_keys=True, ensure_ascii=False).encode()
    ).hexdigest()
    assert actual == claimed, (actual, claimed)
    fixture["sha256"] = claimed
    return fixture


@dataclass
class Stamp:
    request: int
    kind: str
    event: str
    t: float


class ControlledStream(httpx.AsyncByteStream):
    def __init__(
        self,
        owner: WitnessTransport,
        request: int,
        chunks: list[bytes],
        release: asyncio.Event | None = None,
    ) -> None:
        self.owner, self.request, self.chunks, self.release = owner, request, chunks, release
        self.closed = False

    async def __aiter__(self):
        try:
            if self.release is not None:
                await self.release.wait()
            for chunk in self.chunks:
                self.owner.mark(self.request, "first_content")
                yield chunk
        except asyncio.CancelledError:
            self.owner.mark(self.request, "cancelled")
            raise
        finally:
            await self.aclose()

    async def aclose(self) -> None:
        if not self.closed:
            self.closed = True
            self.owner.mark(self.request, "stream_closed")


class WitnessTransport(httpx.AsyncBaseTransport):
    """Controlled transport; request bodies are parsed for routing, never changed."""

    def __init__(self, *, clock=time.monotonic) -> None:
        self.clock = clock
        self.stamps: list[Stamp] = []
        self.requests: list[dict[str, Any]] = []
        self.accepted = asyncio.Event()
        self.warm_release = asyncio.Event()
        self.foreground_release = asyncio.Event()
        self.closed = False

    def mark(self, request: int, event: str, kind: str | None = None) -> None:
        if not any(s.request == request and s.event == event for s in self.stamps):
            if kind is None:
                kind = next(r["kind"] for r in self.requests if r["request"] == request)
            self.stamps.append(Stamp(request, kind, event, self.clock()))

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        raw = json.dumps(body, sort_keys=True, separators=(",", ":")).encode()
        messages = body.get("messages") or []
        last = str(messages[-1].get("content") or "") if messages else ""
        if body.get("stream") and "CURRENT locker" in last:
            kind = "foreground"
        elif body.get("stream"):
            kind = "warm"
        else:
            kind = "appraiser"
        number = len(self.requests) + 1
        self.requests.append(
            {
                "request": number,
                "kind": kind,
                "method": request.method,
                "url": str(request.url),
                "body_sha256": hashlib.sha256(raw).hexdigest(),
                "body_bytes": len(raw),
                "body": body,
            }
        )
        self.mark(number, "dispatch", kind)
        self.mark(number, "send_complete", kind)
        self.mark(number, "headers", kind)
        self.mark(number, "simulated_acceptance", kind)
        if kind == "warm":
            self.accepted.set()
            chunks = [self._sse("ok", None), self._done(1)]
            stream = ControlledStream(self, number, chunks, self.warm_release)
            return httpx.Response(200, headers={"content-type": "text/event-stream"}, stream=stream)
        if kind == "foreground":
            chunks = [self._sse('{"locker":23}', None), self._done(6)]
            stream = ControlledStream(self, number, chunks, self.foreground_release)
            return httpx.Response(200, headers={"content-type": "text/event-stream"}, stream=stream)
        payload = {
            "salience": 5,
            "drive": "curiosity",
            "impulse": "locker changed",
            "suggest": "note",
            "addressed": False,
        }
        self.mark(number, "first_content", kind)
        return httpx.Response(
            200,
            json={
                "choices": [{"message": {"content": json.dumps(payload)}, "finish_reason": "stop"}],
                "usage": {
                    "prompt_tokens": 1617,
                    "completion_tokens": 24,
                    "prompt_tokens_details": {"cached_tokens": 1600},
                },
            },
        )

    @staticmethod
    def _sse(text: str, finish: str | None) -> bytes:
        return (
            "data: "
            + json.dumps({"choices": [{"delta": {"content": text}, "finish_reason": finish}]})
            + "\n\n"
        ).encode()

    @staticmethod
    def _done(tokens: int) -> bytes:
        obj = {
            "choices": [{"delta": {}, "finish_reason": "stop"}],
            "usage": {
                "prompt_tokens": 1617,
                "completion_tokens": tokens,
                "prompt_tokens_details": {"cached_tokens": 1600},
            },
        }
        return ("data: " + json.dumps(obj) + "\n\ndata: [DONE]\n\n").encode()

    async def aclose(self) -> None:
        self.closed = True


def seed_public_history(store: Any, session: str) -> list[str]:
    """Store Task60's public transcript as individual production-shaped turns."""
    texts: list[str] = []
    for block in frozen_fixture()["history"].split("\n\n"):
        for line in block.splitlines():
            if line.startswith("Coordinator: "):
                role, text = "user", line.removeprefix("Coordinator: ")
            elif line.startswith("Assistant: "):
                role, text = "assistant", line.removeprefix("Assistant: ")
            else:
                continue
            store.append(
                "turns",
                {
                    "session_id": session,
                    "role": role,
                    "text": text,
                    "run_id": "task63-public-history",
                },
                writer="task63",
            )
            texts.append(text)
    return texts


def terminal(store: Any, run_id: str) -> dict[str, Any] | None:
    rows = store.query("runs", where={"run_id": run_id}, limit=20)
    values = [getattr(r, "value", r) for r in rows]
    for value in reversed(values):
        if value.get("state") in {"FINAL", "ERROR", "ABORTED"}:
            return value
    return None


def check_arm(row: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    stamps = row.get("stamps") or []

    def events(kind: str) -> dict[str, float]:
        ids = [s["request"] for s in stamps if s["kind"] == kind]
        first = min(ids) if ids else None
        return {s["event"]: s["t"] for s in stamps if s["kind"] == kind and s["request"] == first}

    warm, fg = events("warm"), events("foreground")
    acceptance_name = "engine_acceptance" if "engine_acceptance" in warm else "simulated_acceptance"
    if row.get("real_mode") and acceptance_name != "engine_acceptance":
        errors.append("real mode lacks engine acceptance witness")
    order = ["dispatch", "send_complete", "headers", acceptance_name]
    if any(x not in warm for x in order):
        errors.append("missing acceptance witness")
    elif [warm[x] for x in order] != sorted(warm[x] for x in order):
        errors.append("false acceptance before send")
    onset = row.get("onset_t")
    if onset is None or warm.get(acceptance_name, float("inf")) > onset:
        errors.append("onset before intended acceptance boundary")
    if "first_content" in warm and onset is not None and warm["first_content"] <= onset:
        errors.append("background produced content before onset")
    if "cancelled" not in warm:
        errors.append("background not cancelled")
    if row.get("foreground_terminal", {}).get("state") != "FINAL":
        errors.append("foreground ERROR/incomplete output")
    if not objective("correction", row.get("foreground_text", "")):
        errors.append("quality mismatch")
    if row.get("appraiser_held") != "held" or row.get("appraiser_count") != 1:
        errors.append("missing deferred work")
    if row.get("voice_admission_enabled"):
        if row.get("obsolete_dropped", 0) < 1:
            errors.append("missing deferred work")
    deferrals = row.get("foreground_deferrals") or {}
    if deferrals.get("resumed") != 0 or deferrals.get("pending"):
        errors.append("obsolete warm resumed after foreground")
    if row.get("replacement_warm") != "ok":
        errors.append("missing replacement warm")
    if not fg.get("dispatch"):
        errors.append("foreground was not dispatched")
    cancel_t, submit_t = warm.get("cancelled"), row.get("foreground_submit_t")
    if cancel_t is not None and submit_t is not None:
        if row.get("voice_admission_enabled") and cancel_t >= submit_t:
            errors.append("enabled arm did not cancel before foreground submission")
        if not row.get("voice_admission_enabled") and cancel_t < submit_t:
            errors.append("disabled arm cancelled before RunEngine admission")
    configured = float(row.get("configured_onset_to_foreground_s", -1))
    actual = float(row.get("onset_to_submit_ms", -1)) / 1000
    tolerance = float(row.get("lead_tolerance_s", 0))
    if configured < 0 or actual < configured - tolerance or actual > configured + tolerance:
        errors.append("foreground submit outside configured onset lead tolerance")
    return errors


def failing_controls(good: dict[str, Any]) -> dict[str, Any]:
    cases: dict[str, dict[str, Any]] = {}
    # Each mutation enters the same checker as the successful arm.
    bad = json.loads(json.dumps(good))
    for s in bad["stamps"]:
        if s["kind"] == "warm" and s["event"] == "simulated_acceptance":
            s["t"] = 0.0
    cases["false_acceptance_before_send"] = bad
    bad = json.loads(json.dumps(good))
    bad["foreground_terminal"] = {"state": "ERROR"}
    cases["foreground_error"] = bad
    bad = json.loads(json.dumps(good))
    bad["foreground_text"] = '{"locker":17}'
    cases["quality_mismatch"] = bad
    bad = json.loads(json.dumps(good))
    bad["appraiser_count"] = 0
    cases["missing_deferred_work"] = bad
    bad = json.loads(json.dumps(good))
    bad["onset_t"] = 0.0
    cases["onset_before_acceptance"] = bad
    results = {name: check_arm(case) for name, case in cases.items()}
    assert all(results.values()), results
    return {"status": "passed", "rejected": results}


async def wait_until(predicate, timeout: float = 5.0) -> None:
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if predicate():
            return
        await asyncio.sleep(0.01)
    raise TimeoutError("condition did not become true")


async def one_arm(
    out: Path,
    *,
    enabled: bool,
    transport: WitnessTransport | None = None,
    acceptance_waiter: Any = None,
    base_url: str = "http://task63.invalid",
    model: str = "task63-mock",
    wall_clock: Any = None,
    mono_clock: Any = time.monotonic,
    acceptance_event: str = "simulated_acceptance",
    real_mode: bool = False,
    acceptance_timeout_s: float = 60.0,
    foreground_timeout_s: float = 60.0,
    request_deadline_s: float = 60.0,
    context_prefix: str = "",
    onset_to_foreground_s: float = 0.1,
    lead_tolerance_s: float = 0.15,
) -> dict[str, Any]:
    session = "task63-on" if enabled else "task63-off"
    prior_env = {k: os.environ.get(k) for k in ("BRAIN_SPEECH_ONSET_PATH", "XDG_RUNTIME_DIR")}
    os.environ["BRAIN_SPEECH_ONSET_PATH"] = str(out / "onset.json")
    os.environ["XDG_RUNTIME_DIR"] = str(out / "runtime")
    from brain.app import Brain, Config
    from brain.context import ContextAssembler, HistorySource
    from brain.gateway import ModelGateway
    from brain.gateway.types import GatewayConfig, TierConfig
    from brain.mind_loop.loop import MindConfig, MindLoop
    from brain.speech_onset import OnsetWriter, set_writer
    from brain.store import Store
    from brain.turn import RunEngine, Turn
    from mind.common import iso

    now = [1790035200.0] if wall_clock is None else None
    wall = (lambda: now[0]) if now is not None else wall_clock
    writer = OnsetWriter(str(out / "onset.json"), clock=wall)
    old = set_writer(writer)
    writer.start()
    transport = transport or WitnessTransport(clock=mono_clock)
    tier = TierConfig(base_url=base_url, served_model_name=model)
    gateway = ModelGateway(GatewayConfig(a=tier, b=tier), transport=transport)
    brain = Brain(
        Config(
            prompts_root=str(ROOT / "prompts"),
            session_id=session,
            thinking=False,
            tier_a_url="",
            prefix_warm_max_tokens=1,
            voice_admission=enabled,
        )
    )
    brain.gateway = gateway
    result: dict[str, Any] = {}
    warm_task: asyncio.Task[Any] | None = None

    def partial(stage: str) -> None:
        payload = {
            "stage": stage,
            "stamps": [asdict(s) for s in transport.stamps],
            "requests": [{k: v for k, v in r.items() if k != "body"} for r in transport.requests],
            "gateway_ledger": gateway.ledger.rows,
            "result": result,
        }
        (out / "partial.json").write_text(json.dumps(payload, indent=2, default=str) + "\n")

    try:
        with Store.open(out / "private.db") as store:
            brain.store = store
            seeded = seed_public_history(store, session)
            brain.assembler = ContextAssembler(
                ROOT / "prompts",
                clock=wall,
                block=1600,
                history=HistorySource(store),
                history_max_blocks=8,
            )
            if context_prefix:
                brain.assembler.bootstrap_prefix = (
                    context_prefix.rstrip() + "\n\n" + brain.assembler.bootstrap_prefix
                )
            store.set(
                "state",
                "room_now",
                {
                    "json": {
                        "ts": iso(wall()),
                        "camera_ok": True,
                        "people": 1,
                        "unknowns": 0,
                        "names": ["Synthetic Mira"],
                    }
                },
                writer="task63",
            )
            brain.engine = RunEngine(
                store=store,
                gateway=gateway,
                assembler=brain.assembler,
                thinking=False,
                max_tokens=96,
                deadline_s=request_deadline_s,
            )
            loop = MindLoop(
                store=store,
                gateway=gateway,
                config=MindConfig(enabled=True, prompts_root=str(ROOT / "prompts")),
                clock=wall,
            )
            loop._hold.admission = brain.voice_admission.busy
            gateway.ambient_hold = loop._hold

            def progress(step: str) -> None:
                (out / "progress.txt").write_text(step + "\n")

            progress("warm_start")
            warm_task = asyncio.create_task(brain.warm_prefix(session))
            waiter = acceptance_waiter or (lambda t: t.accepted.wait())
            await asyncio.wait_for(waiter(transport), acceptance_timeout_s)
            progress("warm_accepted")
            partial("warm_accepted")
            accepted_t = next(
                s.t for s in transport.stamps if s.kind == "warm" and s.event == acceptance_event
            )
            writer.note_onset(first_voiced_wall=wall(), open_wall=wall(), session_id=session)
            onset_t = mono_clock()
            partial("onset")
            await asyncio.sleep(onset_to_foreground_s)
            progress("foreground_submit")
            foreground_submit_t = mono_clock()
            correction_prompt = next(
                c[1] for c in frozen_fixture()["cases"] if c[0] == "correction"
            )
            run_id, admission = await brain.engine.submit(
                Turn(text=correction_prompt, session_id=session, trigger="voice")
            )
            progress("foreground_submitted")
            partial("foreground_submitted")
            # The production voice gateway drives this same MindLoop callback
            # at spoken-output start/end. Offline has no Pi/audio lifecycle, so
            # bracket the blocked first delta at the identical callback seam.
            loop.hold(True, "task63 offline foreground output")
            held = await loop.tick_appraise()
            progress("appraiser_held")
            partial("appraiser_held")
            loop.hold(False, "task63 offline foreground output complete")
            transport.foreground_release.set()
            await asyncio.wait_for(
                asyncio.gather(warm_task, return_exceptions=True), request_deadline_s
            )
            progress("warm_joined")
            await wait_until(
                lambda: brain.engine.active_run_id(session) is None,
                timeout=foreground_timeout_s,
            )
            progress("foreground_terminal")
            partial("foreground_terminal")
            foreground_deferrals = brain.warm_deferrals()
            term = terminal(store, str(run_id)) or {}
            turns = store.query("turns", where={"session_id": session}, limit=500)
            vals = [getattr(r, "value", r) for r in turns]
            answer = next(
                (v.get("text") for v in reversed(vals) if v.get("role") == "assistant"), ""
            )
            if now is not None:
                now[0] += 31
            transport.warm_release.set()
            replacement = await brain.warm_prefix(session, repeat=True)
            store.set(
                "state",
                "room_now",
                {
                    "json": {
                        "ts": iso(wall()),
                        "camera_ok": True,
                        "people": 1,
                        "unknowns": 0,
                        "names": ["Synthetic Mira"],
                    }
                },
                writer="task63",
            )
            resumed = await loop.tick_appraise()
            result = {
                "arm": "admission_on" if enabled else "admission_off",
                "voice_admission_enabled": enabled,
                "real_mode": real_mode,
                "public_history_rows": len(seeded),
                "brain_lifespan_started": False,
                "accepted_t": accepted_t,
                "onset_t": onset_t,
                "foreground_submit_t": foreground_submit_t,
                "configured_onset_to_foreground_s": onset_to_foreground_s,
                "lead_tolerance_s": lead_tolerance_s,
                "onset_to_submit_ms": round(1000 * (foreground_submit_t - onset_t), 3),
                "onset_to_foreground_ms": round(
                    1000
                    * (
                        next(
                            s.t
                            for s in transport.stamps
                            if s.kind == "foreground" and s.event == "dispatch"
                        )
                        - onset_t
                    ),
                    3,
                ),
                "submit_to_dispatch_ms": round(
                    1000
                    * (
                        next(
                            s.t
                            for s in transport.stamps
                            if s.kind == "foreground" and s.event == "dispatch"
                        )
                        - foreground_submit_t
                    ),
                    3,
                ),
                "run_id": run_id,
                "admission": str(admission),
                "foreground_terminal": term,
                "foreground_text": answer,
                "appraiser_held": held.get("skipped"),
                "appraiser_after_release": resumed,
                "baseline_hold": (
                    "MindLoop.hold start/end callback seam; offline Pi/audio deviation"
                ),
                "appraiser_count": loop.counters.appraised,
                "obsolete_dropped": brain.warm_deferrals()["dropped"]
                + sum(gateway.ambient_dropped.values()),
                "foreground_deferrals": foreground_deferrals,
                "replacement_warm": "ok" if replacement.get("ok") else "failed",
                "replacement_warm_max_passes": brain.config.prefix_warm_max_passes,
                "requests": [
                    {k: v for k, v in r.items() if k != "body"} for r in transport.requests
                ],
                "post_count": len(transport.requests),
                "stamps": [asdict(s) for s in transport.stamps],
                "gateway_ledger": gateway.ledger.rows,
                "acceptance_event": acceptance_event,
                "acceptance_is_engine_evidence": acceptance_event == "engine_acceptance",
            }
            first_body = transport.requests[0]["body"]
            rendered = "\n".join(
                str(m.get("content") or "") for m in first_body.get("messages", [])
            )
            missing = [text for text in seeded if text not in rendered]
            result["context"] = {
                "fixture_sha256": frozen_fixture()["sha256"],
                "expected_history_rows": len(seeded),
                "missing_history_rows": len(missing),
                "first_missing_sha256": None
                if not missing
                else hashlib.sha256(missing[0].encode()).hexdigest(),
                "bootstrap_present": frozen_fixture()["bootstrap"] in rendered,
                "key_facts_present": all(
                    x in rendered for x in ("current locker is 23", "R039", "paper map")
                ),
                "context_prefix": context_prefix,
                "context_prefix_present": all(
                    str((r["body"].get("messages") or [{}])[0].get("content") or "").startswith(
                        context_prefix.rstrip() + "\n\n" + frozen_fixture()["bootstrap"]
                    )
                    for r in transport.requests
                    if r["kind"] in {"warm", "foreground"}
                )
                if context_prefix
                else True,
            }
            if (
                missing
                or not result["context"]["bootstrap_present"]
                or not result["context"]["key_facts_present"]
                or not result["context"]["context_prefix_present"]
            ):
                result["errors"] = ["full public context not present in outbound body"]
            else:
                result["errors"] = check_arm(result)
            (out / "arm.json").write_text(json.dumps(result, indent=2, default=str) + "\n")
            partial("complete")
            assert not result["errors"], result["errors"]
    finally:
        brain._stopped = True
        if warm_task is not None and not warm_task.done():
            warm_task.cancel()
            await asyncio.gather(warm_task, return_exceptions=True)
        for task in (brain._warm_voice_waiter, brain._warm_resume):
            if task:
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)
        if getattr(brain, "engine", None):
            await brain.engine.aclose()
        await gateway.aclose()
        set_writer(old)
        for key, value in prior_env.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
    assert transport.closed
    return result


async def expiry_case(out: Path) -> dict[str, Any]:
    # The full arm above covers cancellation. Task60's real Brain path is reused
    # here to prove onset expiry releases exactly one originally deferred warm.
    from brain.app import Brain, Config
    from brain.context import ContextAssembler, HistorySource
    from brain.gateway import ModelGateway
    from brain.gateway.types import GatewayConfig, TierConfig
    from brain.mind_loop.loop import MindConfig, MindLoop
    from brain.speech_onset import OnsetWriter, set_writer
    from brain.store import Store

    now = [1790035200.0]
    writer = OnsetWriter(str(out / "onset.json"), clock=lambda: now[0])
    old = set_writer(writer)
    writer.start()
    transport = WitnessTransport()
    transport.warm_release.set()
    tier = TierConfig(base_url="http://task63.invalid", served_model_name="task63-mock")
    gateway = ModelGateway(GatewayConfig(a=tier, b=tier), transport=transport)
    brain = Brain(
        Config(
            prompts_root=str(ROOT / "prompts"),
            session_id="task63-expiry",
            thinking=False,
            tier_a_url="",
            prefix_warm_max_tokens=1,
        )
    )
    brain.assembler = ContextAssembler(ROOT / "prompts", clock=lambda: now[0], block=1600)
    brain.gateway = gateway
    try:
        with Store.open(out / "private.db") as store:
            brain.store = store
            seeded = seed_public_history(store, "task63-expiry")
            brain.assembler = ContextAssembler(
                ROOT / "prompts",
                clock=lambda: now[0],
                block=1600,
                history=HistorySource(store),
                history_max_blocks=8,
            )
            loop = MindLoop(
                store=store,
                gateway=gateway,
                config=MindConfig(enabled=True, prompts_root=str(ROOT / "prompts")),
                clock=lambda: now[0],
            )
            loop._hold.admission = brain.voice_admission.busy
            gateway.ambient_hold = loop._hold
            writer.note_onset(
                first_voiced_wall=now[0], open_wall=now[0], session_id="task63-expiry"
            )
            first = await brain.warm_prefix("task63-expiry")
            assert first.get("deferred") and not transport.requests
            now[0] += 31
            await wait_until(lambda: len(transport.requests) == 1)
            await wait_until(lambda: bool(brain.warm.get("ok")))
            await asyncio.sleep(0.1)
            assert len(transport.requests) == 1
            rendered = "\n".join(
                str(m.get("content") or "") for m in transport.requests[0]["body"]["messages"]
            )
            assert all(text in rendered for text in seeded)
            return {
                "initial": first,
                "resumed_requests": 1,
                "warm": brain.warm,
                "public_history_rows": len(seeded),
                "missing_history_rows": 0,
                "deferrals": brain.warm_deferrals(),
            }
    finally:
        brain._stopped = True
        for task in (brain._warm_voice_waiter, brain._warm_resume):
            if task:
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)
        await gateway.aclose()
        set_writer(old)


def schedule(warm_max_passes: int | None = None) -> dict[str, Any]:
    if warm_max_passes is None:
        from brain.app import Config

        warm_max_passes = int(Config.__dataclass_fields__["prefix_warm_max_passes"].default)
    pairs, generation, tokenizer = 6, 0, 0
    rows = []
    for pair in range(1, pairs + 1):
        order = ("admission_on", "admission_off") if pair % 2 else ("admission_off", "admission_on")
        for position, arm in enumerate(order, 1):
            # Initial background + foreground + repeat warm's maximum three
            # passes + the post-release appraiser.
            calls = 1 + 1 + warm_max_passes + 1
            generation += calls
            rows.append(
                {
                    "pair": pair,
                    "position": position,
                    "arm": arm,
                    "max_generation_posts": calls,
                    "initial_background_posts": 1,
                    "foreground_posts": 1,
                    "replacement_warm_max_posts": warm_max_passes,
                    "appraiser_posts": 1,
                    "automatic_resumed_warm_posts": 0,
                    "automatic_resume_basis": (
                        "RunEngine.submit drops the pending warm before onset can release; "
                        "checker requires resumed=0 and pending=[] at foreground terminal"
                    ),
                    "max_concurrent": 2,
                    "onset_to_foreground_s": 3.0,
                }
            )
    # One preflight expiry lifecycle, plus conservative tokenizer allowance.
    generation += 1
    tokenizer = 20
    original_c_cap = 60
    prospective_c_cap = 90
    global_cap = 200
    task61_b_spent = 31
    return {
        "pairs": pairs,
        "configured_warm_max_passes": warm_max_passes,
        "rows": rows,
        "generation_posts": generation,
        "tokenizer_posts": tokenizer,
        "measured_minutes": 10,
        "ceilings": {
            "original_c_generation_posts": original_c_cap,
            "prospective_c_generation_posts": prospective_c_cap,
            "task61_global_generation_posts": global_cap,
            "task61_b_spent_generation_posts": task61_b_spent,
            "tokenizer_posts": 20,
            "measured_minutes": 10,
        },
        "within_original_c_cap": generation <= original_c_cap,
        "within_prospective_c_cap": generation <= prospective_c_cap,
        "within_global_after_b": generation + task61_b_spent <= global_cap,
        "within_non_generation_bounds": tokenizer <= 20,
    }


async def main(args: argparse.Namespace) -> None:
    args.out.mkdir(parents=True, exist_ok=False)
    started = time.time()
    arms = []
    try:
        for enabled in (True, False):
            arm_out = args.out / ("admission-on" if enabled else "admission-off")
            arm_out.mkdir()
            arm_name = "ONA" if enabled else "OFF"
            offline_nonce = f"TASK63 OFFLINE CACHE NAMESPACE ARM-{arm_name} 7f1cbcbf"
            arms.append(await one_arm(arm_out, enabled=enabled, context_prefix=offline_nonce))
        expiry_out = args.out / "expiry"
        expiry_out.mkdir()
        expiry = await expiry_case(expiry_out)
        timing_out = args.out / "lead-3s-control"
        timing_out.mkdir()
        timing_control = await one_arm(
            timing_out,
            enabled=True,
            context_prefix="TASK63 OFFLINE CACHE NAMESPACE LEAD3S 7f1cbcbf",
            onset_to_foreground_s=3.0,
        )
        controls = failing_controls(arms[0])
        dry = schedule()
        assert not dry["within_original_c_cap"]
        assert dry["within_prospective_c_cap"] and dry["within_global_after_b"]
        receipt = {
            "status": "passed",
            "mode": "offline",
            "utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "duration_s": round(time.time() - started, 3),
            "python": sys.version,
            "platform": platform.platform(),
            "arms": arms,
            "expiry": expiry,
            "timing_control": timing_control,
            "controls": controls,
            "schedule": dry,
            "fixture_sha256": frozen_fixture()["sha256"],
        }
        (args.out / "receipt.json").write_text(json.dumps(receipt, indent=2, default=str) + "\n")
        (args.out / "dry-run.json").write_text(json.dumps(dry, indent=2) + "\n")
        print(
            json.dumps(
                {
                    "status": "passed",
                    "posts": sum(a["post_count"] for a in arms) + timing_control["post_count"],
                    "controls": len(controls["rejected"]),
                    "schedule_generation": dry["generation_posts"],
                }
            )
        )
    except BaseException as exc:
        (args.out / "failure.json").write_text(
            json.dumps(
                {"type": type(exc).__name__, "error": str(exc), "arms": arms}, indent=2, default=str
            )
            + "\n"
        )
        raise


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--dry-run", action="store_true")
    ns = parser.parse_args()
    if ns.dry_run:
        print(json.dumps(schedule(), indent=2))
    else:
        asyncio.run(asyncio.wait_for(main(ns), 120))
