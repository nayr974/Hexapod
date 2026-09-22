"""Task 61 A: locate tokenizer cost in the real isolated assembly path."""
from __future__ import annotations

import argparse
import asyncio
import importlib.util
import json
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
TASK60 = ROOT / "bench/60/gx10-1"
sys.path.insert(0, str(TASK60))
from suite import BASE, MODEL  # noqa: E402

from brain.context import ContextAssembler  # noqa: E402
from brain.context.history import HistorySource  # noqa: E402
from brain.store import Store  # noqa: E402

ADAPTER = ROOT / "bench/62/gx10-2/transport_adapter.py"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--mock", action="store_true")
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    spec = importlib.util.spec_from_file_location("task62_assembly_adapter", ADAPTER)
    assert spec and spec.loader
    adapter = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(adapter)
    fixture = json.loads((TASK60 / "fixture.json").read_text())
    recorder = adapter.LiveRecorder(args.out, post_ceiling=56, time_ceiling_s=300)
    life = adapter.Lifecycle()
    events = []

    def before(body):
        return recorder.before(body)

    def after(result):
        recorder.after(result)

    try:
        with tempfile.TemporaryDirectory(prefix="task61-assembly-", dir="/dev/shm") as raw:
            with Store.open(Path(raw) / "assembly.db") as store:
                session = "task61-assembly"
                seeded = 0
                for paragraph in fixture["history"].split("\n\n"):
                    for line in paragraph.splitlines():
                        if line.startswith("Coordinator: "):
                            role, text = "user", line.removeprefix("Coordinator: ")
                        elif line.startswith("Assistant: "):
                            role, text = "assistant", line.removeprefix("Assistant: ")
                        else:
                            raise AssertionError("unexpected frozen transcript line")
                        assert len(text) <= 1200, "fixture turn would be clipped"
                        seeded += 1
                        store.append("turns", {"session_id": session, "role": role,
                            "text": text, "run_id": f"r61{seeded:010x}"}, writer="task61")
                transport = (__import__("httpx").MockTransport(adapter.mock_handler())
                             if args.mock else None)
                with adapter.client_scope("reuse", life, transport=transport,
                                          before_post=before, after_post=after):
                    counter = adapter.production.tier_a_counter(
                        BASE, MODEL, enable_thinking=False, tools=None, timeout=60)
                    assembler = ContextAssembler(
                        ROOT / "prompts", block=1600,
                        # Production default.  The frozen fixture seals to five
                        # blocks, so preserving it needs no benchmark-only cap.
                        history=HistorySource(store), history_max_blocks=8,
                        on_history_reseed=lambda _r: None)

                    posts = life.posts
                    started = time.monotonic()
                    aligned = asyncio.run(asyncio.to_thread(assembler.align, counter))
                    events.append({"phase": "off_event_loop_align",
                        "elapsed_ms": (time.monotonic() - started) * 1000,
                        "tokenizer_posts": life.posts - posts,
                        "aligned_tokens": aligned.tokens_after})

                    posts = life.posts
                    started = time.monotonic()
                    built = assembler.build("What is Cedar's current locker?",
                                            session_id=session)
                    events.append({"phase": "ordinary_build",
                        "elapsed_ms": (time.monotonic() - started) * 1000,
                        "tokenizer_posts": life.posts - posts,
                        "messages": len(built.messages),
                        "history_turns": built.history_turns})
                    assert built.history_turns == seeded, "fixture history absent"
                    system = built.messages[0]["content"]
                    assert "current locker is 23" in system
                    assert "D2 adds a requirement to bring a paper map" in system
                    assert events[-1]["tokenizer_posts"] == 0, (
                        "ordinary assembly unexpectedly called Tier-A tokenizer")

                    posts = life.posts
                    started = time.monotonic()
                    reseed = asyncio.run(asyncio.to_thread(
                        assembler.seal_history, session, counter))
                    events.append({"phase": "off_event_loop_reseal",
                        "elapsed_ms": (time.monotonic() - started) * 1000,
                        "tokenizer_posts": life.posts - posts,
                        "reseed": None if reseed is None else reseed.as_dict()})
                    assert reseed is not None and reseed.turns == seeded
                    assert reseed.dropped == 0
        result = {"status": "passed", "posts": life.posts, "events": events,
                  "transport": "scoped reuse", "client_closed": life.closed == 1,
                  "interpretation": "assembly path placement only; not turn TTFT"}
        (args.out / "result.json").write_text(json.dumps(result, indent=2) + "\n")
        print(json.dumps(result))
    except BaseException as exc:
        recorder.failure(exc, events)
        raise


if __name__ == "__main__":
    main()
