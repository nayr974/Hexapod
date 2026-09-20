"""Task 54 Part C: the two abort regimes, with the numbers the labels rest on.

`tests/rules/test_sev_speech_onset.py` asserts that an abort taken at once
reads `admission` and one taken 4x the admission window later reads
`post_admission`. A label is not a measurement, so this prints the elapsed
figures the labels were derived from, against `ADMISSION_S`, so a reader can
see the margin rather than trust the arm.

    uv run --with opencv-python-headless==5.0.0.93 \
        python bench/54/gx10-1/C/regimes.py

It reaches only the stand-in HTTP server this file starts on an ephemeral
127.0.0.1 port. Nothing goes to 127.0.0.1:18300, the live brain, the live
perception, the Pi or gx10-2.
"""

from __future__ import annotations

import importlib.util
import json
import os
import pathlib
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[4]
TESTS = ROOT / "tests" / "rules" / "test_sev_speech_onset.py"


def _load():
    spec = importlib.util.spec_from_file_location("t54c", TESTS)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def main() -> int:
    t = _load()
    from brain.speech_onset import OnsetWriter
    from perception.sev import ADMISSION_S

    stamp = subprocess.run(["date", "-u", "+%Y-%m-%dT%H:%M:%SZ"],
                           capture_output=True, text=True, check=True).stdout.strip()
    print(f"# task 54 Part C, the abort regimes -- {stamp} (this box's date -u)")
    print(f"# ADMISSION_S = {ADMISSION_S} s = {ADMISSION_S * 1000.0} ms")
    print(f"# watch period = {0.005} s (the arm's), default ONSET_WATCH_S = 0.05 s")
    for wait_s in (0.0, 4 * ADMISSION_S):
        root = pathlib.Path(tempfile.mkdtemp(prefix="hexapod-54c-"))
        path = str(root / "speech-onset.json")
        writer = OnsetWriter(path)
        stage, store, client, engine = t._run_abort_arm(
            root, path, writer, hold_s=5.0, wait_before_onset=wait_s)
        row = store.rows("sev_aborted")[0]
        print(json.dumps({
            "arm_wait_s": wait_s,
            "regime": row["regime"],
            "elapsed_since_send_ms": row["elapsed_since_send_ms"],
            "elapsed_since_post_ms": row["elapsed_since_post_ms"],
            "onset_to_read_ms": row["onset"]["onset_to_read_ms"],
            "read_us": row["onset"]["read_us"],
            "onset_watch_reads": stage.counters.onset_watch_reads,
            "calls_failed": stage.counters.calls_failed,
            "aborts_unattributed": stage.counters.aborts_unattributed,
            "client_aborts": client.aborts,
        }, sort_keys=True))
        for name in os.listdir(root):
            try:
                os.unlink(root / name)
            except OSError:
                pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
