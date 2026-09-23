"""GX1 supervisor shim over reviewed Task61 window_c with Task65 child."""

from __future__ import annotations

import importlib.util
import os
import sys
from pathlib import Path

ROOT = Path("/home/ryan/Repos/Hexapod")
SOURCE = ROOT / "bench/61/gx10-1/window_c.py"
RUNNER = ROOT / "bench/65/gx10-2/live_entry.py"

assert "TASK65_OFFLINE_LIVE" not in os.environ, "mock mode forbidden in GX1 supervisor"
sys.path.insert(0, str(SOURCE.parent))
spec = importlib.util.spec_from_file_location("task65_window_c", SOURCE)
assert spec and spec.loader
window = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = window
spec.loader.exec_module(window)
window.RUNNER = RUNNER
window.MEASURE_CEILING_S = 900


if __name__ == "__main__":
    window.main()
