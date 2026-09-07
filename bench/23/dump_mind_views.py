#!/usr/bin/env python3
"""Dump one payload per mind view, so the results file quotes real shapes.

Box: gx10-2. Reads nothing live: builds a temporary store, seeds it with the
same rows `tests/contract/test_console_mind_views.py::_seed` writes, and calls
the four readers directly. No engine, no GPU, no HTTP.

    uv run python bench/23/dump_mind_views.py > bench/23/partA-payloads.json
"""

from __future__ import annotations

import datetime as _dt
import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tests"))

from brain.console import mind_views  # noqa: E402
from brain.store import Store  # noqa: E402
from contract.test_console_mind_views import _seed  # noqa: E402


def main() -> int:
    with tempfile.TemporaryDirectory() as tmp:
        with Store.open(Path(tmp) / "hexapod.db") as store:
            store.day_boundary(writer="test", session_id="reachy")
            day = _seed(store)
            out = {
                "box": "gx10-2",
                "at": _dt.datetime.now(_dt.UTC).isoformat(timespec="seconds"),
                "date": day,
                "affect": mind_views.affect(store, days=30),
                "route": mind_views.route(store),
                "night": mind_views.night(store, date=day),
                "speech": mind_views.speech(store, date=day),
            }
    json.dump(out, sys.stdout, indent=2, default=str)
    print()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
