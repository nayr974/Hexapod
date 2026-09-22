"""Offline cancellation controls over the actual production RunEngine."""

from __future__ import annotations

import argparse
import asyncio
import json
from pathlib import Path

from brain.gateway import TextDelta, UsageDelta
from brain.store import Store
from brain.turn import PacingConfig, RunEngine, SpeechProgress, Turn

OPENING = "I remember the locker is 23 and badge is blue, and here is more. "


class Gateway:
    def __init__(self, script: list[str | None]) -> None:
        self.script = script
        self.requests = []
        self.closed = 0

    def stream_turn(self, request):
        index = len(self.requests)
        self.requests.append(request)
        return self._run(index)

    async def _run(self, index: int):
        try:
            text = self.script[index]
            if text is None:
                await asyncio.Event().wait()
            assert text is not None
            yield TextDelta(text=text)
            yield UsageDelta(prompt_tokens=100, cached_tokens=0, completion_tokens=8)
        finally:
            self.closed += 1

    async def aclose(self) -> None:
        return None


class Sink:
    def __init__(self, progress: SpeechProgress, *, release_audio: bool) -> None:
        self.progress = progress
        self.release_audio = release_audio
        self.frames = []

    def __call__(self, _session: str, frame: dict) -> None:
        self.frames.append(dict(frame))
        if frame.get("type") == "assistant_delta":
            self.progress.note_emitted(str(frame.get("text") or ""))
            if self.release_audio:
                self.progress.note_first_audio_sent()


async def wait_for(predicate, timeout: float = 2.0) -> None:
    async with asyncio.timeout(timeout):
        while not predicate():
            await asyncio.sleep(0.005)


async def case(root: Path, phase: str) -> dict:
    progress = SpeechProgress()
    if phase == "request1":
        script, release, target = [None], False, 1
    elif phase == "hold":
        script, release, target = [OPENING], False, 1
    else:
        script, release, target = [OPENING, None], True, 2
    gateway = Gateway(script)
    sink = Sink(progress, release_audio=release)
    with Store.open(root / f"{phase}.db") as store:
        engine = RunEngine(
            merge_window_s=0.0,
            store=store,
            gateway=gateway,
            broadcast=sink,
            pacing=PacingConfig(
                mode="first_clause_hold", hold_max_s=60.0, hold_release="event"
            ),
            speech_progress=lambda _session: progress,
        )
        run_id, _ = await engine.submit(Turn(text="control", session_id="reachy"))
        await wait_for(lambda: len(gateway.requests) == target)
        if phase == "hold":
            await wait_for(lambda: gateway.closed == 1)
        assert await engine.abort("reachy", run_id, reason=f"task65-{phase}")
        await engine.settle()
        states = [f["state"] for f in sink.frames if f.get("type") == "run_state"]
        await engine.aclose()
    assert states == ["aborted"], (phase, states)
    return {
        "phase": phase,
        "status": "passed",
        "requests": len(gateway.requests),
        "closed_streams": gateway.closed,
        "terminal_states": states,
    }


async def run(out: Path) -> None:
    out.mkdir(parents=True, exist_ok=False)
    rows = [await case(out, phase) for phase in ("request1", "hold", "continuation")]
    (out / "report.json").write_text(
        json.dumps({"status": "passed", "cases": rows}, indent=2) + "\n"
    )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    asyncio.run(run(args.out))


if __name__ == "__main__":
    main()
