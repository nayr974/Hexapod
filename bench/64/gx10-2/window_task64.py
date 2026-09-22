"""GX1 supervisor shim over reviewed Task61 window_c with Task64 child."""

from __future__ import annotations

import importlib.util
import os
import sys
from pathlib import Path

ROOT = Path("/home/ryan/Repos/Hexapod")
SOURCE = ROOT / "bench/61/gx10-1/window_c.py"
RUNNER = ROOT / "bench/64/gx10-2/live_entry.py"

sys.path.insert(0, str(SOURCE.parent))
spec = importlib.util.spec_from_file_location("task64_window_c", SOURCE)
assert spec and spec.loader
window = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = window
spec.loader.exec_module(window)
window.RUNNER = RUNNER
window.MEASURE_CEILING_S = 600


if __name__ == "__main__":
    assert "TASK64_OFFLINE_LIVE" not in os.environ
    window.main()
