#!/usr/bin/env python3
"""Task 54 B.1: the MEASURED read cost of the speech-onset channel.

The brief allows three channels and says the choice is stated with the reason
and the measured read cost -- measured, not asserted. This measures the one
that was chosen: a small JSON object on tmpfs, rewritten atomically by the
gateway, read with one `open`/`read`/`close` plus `json.loads`.

It touches NOTHING the live brain or perception own. It writes into its own
directory under `$XDG_RUNTIME_DIR` and removes it, sends nothing to
127.0.0.1:18300, and does not import or start any stage.

    uv run python bench/54/gx10-1/B/read_cost.py
"""

from __future__ import annotations

import json
import os
import pathlib
import subprocess
import sys
import time

REPO = pathlib.Path(__file__).resolve().parents[4]
sys.path[:0] = [str(REPO / "brain" / "src"), str(REPO / "perception" / "src")]

from brain.speech_onset import OnsetWriter  # noqa: E402
from perception.speech_onset import OnsetReader  # noqa: E402

N = 2000


def _pct(xs: list[float], p: float) -> float:
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(round(p * (len(xs) - 1))))]


def main() -> int:
    runtime = os.environ.get("XDG_RUNTIME_DIR") or "/dev/shm"
    root = pathlib.Path(runtime) / "hexapod-bench54B"
    root.mkdir(parents=True, exist_ok=True)
    path = root / "speech-onset.json"
    def _sh(*cmd: str) -> str:
        return subprocess.run(cmd, capture_output=True, text=True).stdout.strip()

    print(f"box       : {_sh('hostname')}")
    print(f"utc       : {_sh('date', '-u', '+%Y-%m-%dT%H:%M:%SZ')}")
    print(f"python    : {sys.version.split()[0]}")
    print(f"path      : {path}")
    fs = subprocess.run(["stat", "-f", "-c", "%T", str(root)],
                        capture_output=True, text=True).stdout.strip()
    print(f"filesystem: {fs}")

    writer = OnsetWriter(str(path))
    writer.start()
    size_idle = path.stat().st_size
    reader = OnsetReader(str(path))

    # -- arm 1: the state is NOT busy (the common case, every tick) --------
    idle = []
    for _ in range(N):
        t0 = time.perf_counter()
        state = reader.read()
        idle.append((time.perf_counter() - t0) * 1e6)
    assert not state.busy, state

    # -- arm 2: the state IS busy (the case that holds or aborts a clip) ---
    now = time.time()
    writer.note_onset(first_voiced_wall=now, open_wall=now + 0.096,
                      session_id="bench54b")
    size_busy = path.stat().st_size
    busy = []
    for _ in range(N):
        t0 = time.perf_counter()
        state = reader.read()
        busy.append((time.perf_counter() - t0) * 1e6)
    assert state.busy, state

    # -- arm 3: the state is busy and STALE, so the PID syscall is taken ---
    obj = json.loads(path.read_text())
    obj["written_wall"] = time.time() - 600.0
    obj["pid"] = 2 ** 22 - 1          # a pid no process can hold on this box
    path.write_text(json.dumps(obj, separators=(",", ":")))
    stale = []
    for _ in range(N):
        t0 = time.perf_counter()
        state = reader.read()
        stale.append((time.perf_counter() - t0) * 1e6)
    assert not state.busy and state.reason == "stale_writer", state

    # -- arm 4: no file at all (a box with the behaviour switched off) -----
    path.unlink()
    absent = []
    for _ in range(N):
        t0 = time.perf_counter()
        state = reader.read()
        absent.append((time.perf_counter() - t0) * 1e6)
    assert not state.busy and state.reason == "no_state", state

    # -- the WRITE, because it sits inside `SileroVad.feed` ----------------
    writes = []
    for _ in range(200):
        t0 = time.perf_counter()
        writer.note_onset(first_voiced_wall=time.time(), open_wall=time.time(),
                          session_id="bench54b")
        writes.append((time.perf_counter() - t0) * 1e6)

    print()
    print(f"object size: idle {size_idle} B, busy {size_busy} B")
    print(f"n per arm  : {N} reads, 200 writes")
    print()
    print(f"{'arm':<26}{'p50 us':>9}{'p95 us':>9}{'max us':>9}")
    for name, xs in (("read, not busy", idle), ("read, busy", busy),
                     ("read, busy + stale (pid)", stale),
                     ("read, no file", absent),
                     ("write (note_onset)", writes)):
        print(f"{name:<26}{_pct(xs, .50):>9.1f}{_pct(xs, .95):>9.1f}{max(xs):>9.1f}")
    print()
    print("for comparison, the channel NOT chosen: gist.SpeechProbe's two "
          "store-socket queries are 0.05 ms = 50 us per check (results 52 "
          "Part D stage 1), and they are a round trip on a socket that "
          "sev._queue_row already documents as unlocked and strictly paired.")

    for leftover in root.iterdir():
        leftover.unlink()
    root.rmdir()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
