"""Task 12 Part D: probe the three integrations on this box, once, for the record.

    uv run python bench/12/partD/probe_live.py | tee bench/12/partD/00-live-probe.txt

What it does and does not do:

* It builds the integrations exactly as `brain.app.Brain.start` does --
  `build_integrations(registry=..., store=..., config=Config.from_env())` --
  and runs **one** probe each, then prints the `state.integration.<name>` rows
  and the Self block those rows render to.
* The store is a throwaway file in a temp directory. The live
  `~/.local/share/hexapod/hexapod.db` is open for writing by `brain.service`
  and this script does not touch it.
* `~/.config/hexapod/integrations.env` is tested for existence with `stat`
  only. No env file is read into the output, here or anywhere.
* Nothing is restarted and no scheduler is started.
"""

from __future__ import annotations

import asyncio
import datetime as _dt
import json
import pathlib
import stat
import sys
import tempfile

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "brain" / "src"))

from brain.app import Config  # noqa: E402
from brain.context.blocks import SELF_LINES, render_self  # noqa: E402
from brain.integrations import build_integrations  # noqa: E402
from brain.store import Store  # noqa: E402
from brain.tools import ToolRegistry  # noqa: E402


def stamp() -> str:
    return _dt.datetime.now(_dt.UTC).isoformat(timespec="seconds").replace("+00:00", "Z")


def stat_only(path: pathlib.Path) -> str:
    try:
        info = path.stat()
    except OSError as exc:
        return f"{path}: {type(exc).__name__} ({exc.strerror})"
    return f"{path}: mode {stat.S_IMODE(info.st_mode):o}, {info.st_size} bytes"


async def main() -> int:
    print(f"# task 12 Part D live probe, {stamp()}")
    print()
    print("## the credentials file (stat only, never read into this output)")
    home = pathlib.Path.home() / ".config" / "hexapod"
    for name in ("integrations.env", "brain.env", "robot-secrets.env"):
        print("  " + stat_only(home / name))
    print()

    config = Config.from_env()
    print("## config")
    print(f"  BRAIN_INTEGRATIONS           = {config.integrations}")
    print(f"  BRAIN_INTEGRATIONS_ENV       = {config.integrations_env}")
    print(f"  backoff                      = {config.integration_min_interval_s:g} .. "
          f"{config.integration_max_interval_s:g} s")
    print(f"  first probe after start      = {config.integration_first_probe_s:g} s")
    print(f"  probe timeout                = {config.integration_probe_timeout_s:g} s")
    print()

    with tempfile.TemporaryDirectory(prefix="hexapod-partD-") as tmp:
        store = Store.open(pathlib.Path(tmp) / "probe.db")
        registry = ToolRegistry()
        supervisor = build_integrations(registry=registry, store=store, config=config)
        print("## one probe each")
        for runner in supervisor:
            started = _dt.datetime.now(_dt.UTC)
            status = await runner.probe_once()
            ms = (_dt.datetime.now(_dt.UTC) - started).total_seconds() * 1000.0
            print(f"  {status.name}: reachable={status.reachable} "
                  f"last_error={status.last_error!r} detail={status.detail!r} "
                  f"next probe in {status.next_probe_s:g} s ({ms:.1f} ms)")
        print()

        print("## the state rows")
        for row in store.query("state", order="key asc"):
            if str(row["key"]).startswith("integration."):
                print(f"  state.{row['key']}  writer={row['writer']}")
                print("    " + json.dumps(row["json"], sort_keys=True))
        print()

        print("## the ledger rows (one per transition)")
        for row in store.query("ledger", where={"source": "integration"}, order="id asc"):
            print("  " + json.dumps(row["json"], sort_keys=True))
        print()

        print("## the tool registry after the probes")
        print(f"  families: {registry.families() or '()'}")
        print(f"  tools:    {registry.names() or '()'}")
        print(f"  specs:    {registry.specs()!r}")
        print()

        print("## the Self block those rows render to")
        rows = {key: None for key, _ in SELF_LINES}
        for row in store.query("state"):
            if str(row["key"]).startswith("integration."):
                rows[row["key"]] = row["json"]
        for line in render_self(rows, now=_dt.datetime.now().timestamp()).splitlines():
            print("  " + line)
        await supervisor.aclose()
        store.close()
    print()
    print(f"# done {stamp()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
