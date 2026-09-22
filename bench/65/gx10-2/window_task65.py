"""GX1 supervisor shim over reviewed Task61 window_c with Task65 child."""

from __future__ import annotations

import importlib.util
import os
import sys
from pathlib import Path

ROOT = Path("/home/ryan/Repos/Hexapod")
SOURCE = ROOT / "bench/61/gx10-1/window_c.py"
RUNNER = ROOT / "bench/65/gx10-2/live_entry.py"

sys.path.insert(0, str(SOURCE.parent))
spec = importlib.util.spec_from_file_location("task65_window_c", SOURCE)
assert spec and spec.loader
window = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = window
spec.loader.exec_module(window)
window.RUNNER = RUNNER
window.MEASURE_CEILING_S = 900


def task65_plan() -> dict:
    plan = original_plan()
    plan.update(
        runner=str(RUNNER.relative_to(ROOT)),
        generation_post_ceiling=120,
        tokenizer_post_ceiling=32,
        measure_ceiling_s=900,
        unit_ceiling_s=960,
    )
    return plan


original_plan = window.plan
window.plan = task65_plan


if __name__ == "__main__":
    assert "TASK65_OFFLINE_LIVE" not in os.environ
    window.main()
