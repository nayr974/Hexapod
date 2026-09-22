"""Task 61 C offline lifecycle controls over the production admission classes."""
from __future__ import annotations

import asyncio
import json
import tempfile
from pathlib import Path

from brain.app import Brain, Config
from brain.context import ContextAssembler
from brain.gateway import TextDelta, UsageDelta
from brain.mind_loop import MindLoop
from brain.speech_onset import OnsetWriter, set_writer
from brain.store import Store
from brain.turn import Admission, RunEngine, Turn

ROOT = Path(__file__).resolve().parents[3]


class ControlledGateway:
    """Known stream with explicit send, first-content and close witnesses."""

    def __init__(self) -> None:
        self.sent = asyncio.Event()
        self.release = asyncio.Event()
        self.closed = asyncio.Event()
        self.requests = []
        self.ambient_aborts: dict[str, int] = {}

    async def stream_turn(self, request):
        self.requests.append(request)
        self.sent.set()
        try:
            await self.release.wait()
            yield TextDelta(text='{"available":75,"unit":"sample units"}')
            yield UsageDelta(prompt_tokens=1617, cached_tokens=1600, completion_tokens=7)
        finally:
            self.closed.set()

    def abort_ambient(self, **_kwargs):
        # VoiceAdmission owns and cancels the issue task.  This records that
        # the same production callback was invoked; no server claim follows.
        self.ambient_aborts["warm"] = self.ambient_aborts.get("warm", 0) + 1
        return ["warm"]


def private_objects(root: Path, gateway: ControlledGateway, *, enabled: bool):
    store = Store.open(root / "private.db")
    assembler = ContextAssembler(ROOT / "prompts")
    brain = Brain(Config(prompts_root=str(ROOT / "prompts"), voice_admission=enabled))
    brain.assembler = assembler
    brain.gateway = gateway
    brain.store = store
    engine = RunEngine(store=store, gateway=gateway, assembler=assembler,
                       broadcast=lambda *_args, **_kwargs: None,
                       thinking=False, deadline_s=5)
    brain.engine = engine
    mind = MindLoop(store=store, gateway=gateway, engine=engine)
    brain.mind = mind
    brain.voice_admission.enabled = enabled
    return brain, engine, mind, store


async def arm(enabled: bool) -> dict:
    with tempfile.TemporaryDirectory(prefix="task61-c-") as raw:
        root = Path(raw)
        now = [100.0]
        writer = OnsetWriter(str(root / "onset.json"), clock=lambda: now[0])
        old = set_writer(writer)
        writer.start()
        gateway = ControlledGateway()
        brain, engine, mind, store = private_objects(root, gateway, enabled=enabled)
        events: list[str] = []

        async def issue():
            events.append("http_send")
            async for _delta in gateway.stream_turn(object()):
                events.append("background_content")

        background = asyncio.create_task(brain.voice_admission.run_warm(issue))
        await asyncio.wait_for(gateway.sent.wait(), 1)
        events.append("onset")
        writer.note_onset(first_voiced_wall=100, open_wall=100, session_id="private")
        await asyncio.sleep(.08)
        # A real RunEngine submission is included because it has an independent
        # ambient abort.  Its stream is then released and drained privately.
        events.append("foreground_arrival")
        run_id, admission = await engine.submit(Turn(
            text="Return the known arithmetic result.", session_id="private",
            trigger="voice", via="voice"))
        gateway.release.set()
        await engine.settle(timeout_s=2)
        events.append("foreground_complete")

        if enabled:
            outcome = await asyncio.gather(background, return_exceptions=True)
            assert gateway.closed.is_set()
            assert not any(event == "background_content" for event in events)
            assert gateway.ambient_aborts.get("warm", 0) >= 1
            background_state = type(outcome[0]).__name__
        else:
            await asyncio.wait_for(background, 1)
            assert "background_content" in events
            background_state = "completed"

        # Exercise the detached private mind's hold/drain state without a
        # scheduler or production store.  This is lifecycle evidence only.
        mind.hold(True, "private foreground")
        assert mind.held()
        mind.hold(False, "private foreground complete")
        assert not mind.held()
        events.append("deferred_drain")
        health = brain.voice_admission.health()
        await engine.aclose()
        store.close()
        set_writer(old)
        return {
            "enabled": enabled,
            "events": events,
            "run_id_present": bool(run_id),
            "admission": admission.value if isinstance(admission, Admission) else str(admission),
            "background": background_state,
            "ambient_aborts": dict(gateway.ambient_aborts),
            "voice_health": health,
            "private_store": True,
            "private_mind": True,
        }


async def run() -> dict:
    enabled = await arm(True)
    disabled = await arm(False)
    assert enabled["events"].index("http_send") < enabled["events"].index("onset")
    assert disabled["events"].index("http_send") < disabled["events"].index("onset")
    assert enabled["events"][-1] == disabled["events"][-1] == "deferred_drain"
    # Failing controls: each corrupted ordering must be rejected by the same
    # predicate used above, so the checker cannot pass by merely containing
    # all desired labels.
    corrupted = [
        ["onset", "http_send", "foreground_arrival", "deferred_drain"],
        ["http_send", "onset", "deferred_drain", "foreground_arrival"],
    ]
    rejected = 0
    for events in corrupted:
        valid = (events.index("http_send") < events.index("onset")
                 and events[-1] == "deferred_drain")
        if not valid:
            rejected += 1
    assert rejected == len(corrupted)
    return {"status": "passed", "enabled": enabled, "disabled": disabled,
            "negative_sequences_rejected": rejected,
            "server_acceptance": "not tested by offline control"}


if __name__ == "__main__":
    print(json.dumps(asyncio.run(run()), indent=2))
