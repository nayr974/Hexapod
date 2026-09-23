"""MUTANT D: the state the OLD test drain predicate could not see.

Task 71 Part A split the speech pipeline into a producer and a sender, so a
clause can be fully synthesised -- its producer task finished and collected,
its text off the queue -- with every byte it made still in the hold. Seven
test helpers waited for "speech is done" with

    if session._current is None and session._queue.empty():

which is both halves of the pre-71 pipeline and no longer the whole of it.
They passed only because the sender happened to keep up.

This script builds that state on the real `VoiceSession` -- it is not a
source mutation like mutants A-C, it is a SCHEDULE mutation: the socket is
frozen at the instant the last clause's producer finishes, which is the
window the sender normally closes too fast to observe -- and then runs the
two drain helpers, verbatim, against it:

    OLD  `_current is None and _queue.empty()`   -> returns "drained"
    NEW  `not session._speech_pending()`         -> correctly does NOT

The harness comes from `tests/rules/test_clause_lookahead.py` (`held_reply`,
the slow/stallable `Sink`, the tracing TTS stub) so that the state is reached
down the production path and not poked into the object.

Run from the repo root:  uv run python bench/71/gx10-1/mutant_d_drain_predicate.py
"""

from __future__ import annotations

import asyncio
import pathlib
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "tests" / "rules"))

import test_clause_lookahead as L  # noqa: E402

RATE = 24000
TIMEOUT_S = 1.0


def ms(nbytes: int) -> float:
    """Bytes of 24 kHz 16-bit mono PCM as milliseconds."""
    return nbytes * 1000.0 / (RATE * 2)


async def drain_old(session, timeout_s: float = TIMEOUT_S) -> None:
    """The helper as the seven sites spelled it before this change."""
    for _ in range(int(timeout_s * 1000)):
        if session._current is None and session._queue.empty():
            return
        await asyncio.sleep(0.001)
    raise AssertionError("the TTS queue never drained")


async def drain_new(session, timeout_s: float = TIMEOUT_S) -> None:
    """The same helper with the one predicate production already asks."""
    for _ in range(int(timeout_s * 1000)):
        if not session._speech_pending():
            return
        await asyncio.sleep(0.001)
    raise AssertionError("the TTS queue never drained")


async def timed(coro) -> tuple[str, float]:
    t0 = time.perf_counter()
    try:
        await coro
        return "returned: DRAINED", (time.perf_counter() - t0) * 1000.0
    except AssertionError as exc:
        return f"raised: {exc}", (time.perf_counter() - t0) * 1000.0


async def main() -> int:
    reply = await L.held_reply()
    session = reply.session
    await reply.terminal()

    # Drive to: run terminal in, text queue empty, no clause task alive, audio
    # still held. This is the state `_audio_pending` was added to see.
    for _ in range(5000):
        if (session._run_done and session._current is None
                and session._queue.empty() and reply.audio_pending()):
            break
        await asyncio.sleep(0.001)
    else:
        print("FAILED to reach the held state; nothing was measured")
        await reply.close()
        return 2

    # Freeze the socket here so the state holds still for both waits. The
    # sender blocks in `send_bytes` on its next frame; nothing else changes.
    reply.sink.hold_after = reply.sink.total
    await asyncio.sleep(0.2)

    held = reply.held_bytes()
    print("THE STATE (the socket is frozen; nothing is moving)")
    print(f"  session._current         = {session._current!r}")
    print(f"  session._queue.empty()   = {session._queue.empty()}")
    print(f"  held and unsent          = {held} bytes = {ms(held):.0f} ms of audio")
    print(f"  bytes on the socket      = {reply.sink.total}")
    print(f"  session._speech_pending()= {session._speech_pending()}")
    print(f"  frames sent so far       = {reply.sink.kinds()}")
    print()

    assert session._current is None and session._queue.empty(), "state moved"
    assert held > 0, "nothing is held; this would not be the measurement"

    print(f"THE TWO WAITS (timeout {TIMEOUT_S:.1f} s each)")
    verdict_old, took_old = await timed(drain_old(session))
    print(f"  OLD  _current is None and _queue.empty()  -> {verdict_old}  "
          f"[{took_old:.1f} ms]")
    verdict_new, took_new = await timed(drain_new(session))
    print(f"  NEW  not session._speech_pending()        -> {verdict_new}  "
          f"[{took_new:.1f} ms]")
    print()

    ok = verdict_old.startswith("returned") and verdict_new.startswith("raised")
    print(f"  the old predicate called a reply done with {ms(held):.0f} ms of it "
          "unsent;")
    print("  the new predicate did not.")
    print()

    # And the new predicate is not merely always-false: let the socket read.
    reply.sink.release()
    verdict_drained, took_drained = await timed(drain_new(session, timeout_s=10.0))
    print("AFTER THE SOCKET IS RELEASED (the control: the new wait must end)")
    print(f"  NEW  not session._speech_pending()        -> {verdict_drained}  "
          f"[{took_drained:.1f} ms]")
    print(f"  held and unsent          = {reply.held_bytes()} bytes")
    print(f"  bytes on the socket      = {reply.sink.total}")
    ok = ok and verdict_drained.startswith("returned") and reply.held_bytes() == 0
    print()
    print("RESULT:", "the new predicate is a check" if ok else "INCONCLUSIVE")

    await reply.close()
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
