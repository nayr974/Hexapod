"""GX1 live wrapper for Task 62 with a hard 60 s wall around each arm.

Each arm contains at most six sequential POSTs, so this bound is stricter than
the manifest's 60 s per-request ceiling.  SIGALRM interrupts synchronous httpx
in the main thread; the supervised actor still supplies the process backstop.
"""
from __future__ import annotations

import argparse
import importlib.util
import signal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
ADAPTER = ROOT / "bench/62/gx10-2/transport_adapter.py"


class ArmWallTimeout(BaseException):
    """Must bypass production calibration's deliberate ``except Exception``."""

    pass


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    spec = importlib.util.spec_from_file_location("task62_adapter", ADAPTER)
    assert spec and spec.loader
    adapter = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(adapter)
    original = adapter.run_case
    recorder_type = adapter.LiveRecorder

    class ExactTransportRecorder(recorder_type):
        def __init__(self, out):
            super().__init__(out, post_ceiling=144, time_ceiling_s=300)

    adapter.LiveRecorder = ExactTransportRecorder

    def alarm(_signum, _frame):
        raise ArmWallTimeout("60 second whole-arm wall deadline")

    def bounded(*pos, **kw):
        previous = signal.signal(signal.SIGALRM, alarm)
        signal.setitimer(signal.ITIMER_REAL, 60)
        try:
            return original(*pos, **kw)
        finally:
            signal.setitimer(signal.ITIMER_REAL, 0)
            signal.signal(signal.SIGALRM, previous)

    adapter.run_case = bounded
    ns = argparse.Namespace(out=args.out, base="http://127.0.0.1:18300",
                            api_key_env=None)
    adapter.live_measure(ns)


if __name__ == "__main__":
    main()
