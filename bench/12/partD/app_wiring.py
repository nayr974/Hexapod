"""Task 12 Part D: what `Brain.start` and the lifespan actually wire, on this box.

    uv run python bench/12/partD/app_wiring.py 2>&1 | tee bench/12/partD/02-app-wiring.txt

It builds a whole `Brain` against a **throwaway store in a temp directory**,
with the prefix alignment and the prefix warm off and the voice gateway off, so
no engine and no robot is contacted; enters and leaves the ASGI lifespan, which
is where the scheduler and the integration probe jobs are armed; and prints
`/health`'s `tools` and `integrations` and the scheduler's job list.

Nothing is restarted. The live `~/.local/share/hexapod/hexapod.db` is not
opened: `brain.service` holds it and this script must not.
"""

from __future__ import annotations

import asyncio
import datetime as _dt
import json
import logging
import os
import pathlib
import sys
import tempfile

REPO = pathlib.Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO / "brain" / "src"))
os.chdir(REPO)

from brain.app import Brain, Config  # noqa: E402


def stamp() -> str:
    return _dt.datetime.now(_dt.UTC).isoformat(timespec="seconds").replace("+00:00", "Z")


async def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s %(message)s")
    print(f"# task 12 Part D app wiring, {stamp()}", file=sys.stderr)
    with tempfile.TemporaryDirectory(prefix="hexapod-partD-app-") as tmp:
        cfg = Config.from_env()
        cfg.store_path = str(pathlib.Path(tmp) / "hexapod.db")
        cfg.store_socket = None
        cfg.align = False
        cfg.prefix_warm = False
        cfg.views_dir = str(pathlib.Path(tmp) / "views")
        cfg.memory_dir = str(pathlib.Path(tmp) / "memory")
        if cfg.voice is not None:
            cfg.voice.enabled = False
        brain = Brain(cfg)
        await brain.start()
        health = brain.health()
        print("\n## /health tools", file=sys.stderr)
        print(json.dumps(health["tools"], indent=2), file=sys.stderr)
        print("\n## /health integrations (before the first probe)", file=sys.stderr)
        print(json.dumps(health["integrations"], indent=2), file=sys.stderr)
        async with brain._lifespan(brain.app):  # noqa: SLF001 - that is the point
            await asyncio.sleep(0)
            print("\n## scheduler jobs", file=sys.stderr)
            for job in brain.scheduler.health()["jobs"]:
                print(f"  {job['name']}: schedule={job['schedule']} "
                      f"misfire={job['misfire']} quiet={job['quiet']} "
                      f"cap={job['wall_cap_s']}s next={job['next_fire']}", file=sys.stderr)
    print(f"\n# done {stamp()}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
