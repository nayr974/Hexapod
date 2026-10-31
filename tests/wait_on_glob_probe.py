"""Harness, not a test (no `test_` prefix, never collected): brief 345's glob
self-exclusion arm as ONE function, runnable from pytest's own process AND
from inside a transient unit of either type (brief 349).

Why a file and not a closure: 2026-10-31's nightly went red because that arm's
verdict depended on what KIND of unit ran it -- its control expected its own
unit to read the literal `active`, which a `Type=simple` receipt produces and
the `Type=oneshot` nightly (`activating` for its whole run) never does. The
only way to show the arm now holds under both is to run the same code inside a
real unit of each type, and a nested `pytest` would be a foreign pytest to any
gate census running around it. So the unit runs this module, and the pytest
arm imports it: one body of assertions' evidence, three runners.

"Running" is never spelled here. It is asked of the tool's own `unit_running`,
extracted from `tools/wait_on.sh` and executed, so the control and the tool
cannot disagree about which words mean a unit is still going.
"""

from __future__ import annotations

import json
import os
import pathlib
import subprocess
import sys

TOOL = pathlib.Path(__file__).resolve().parents[1] / "tools" / "wait_on.sh"


def my_unit() -> str:
    """This process's own unit or scope, from `/proc/self/cgroup`."""
    try:
        text = pathlib.Path("/proc/self/cgroup").read_text()
    except OSError:
        return ""
    last = ""
    for row in text.splitlines():
        for comp in row.partition("0::")[2].split("/"):
            if comp.endswith((".service", ".scope")):
                last = comp
    return last


def tool_says_running(word: str) -> bool:
    """The tool's OWN classifier, run: `unit_running` cut out of the script."""
    got = subprocess.run(
        ["bash", "-c",
         'eval "$(sed -n "/^unit_running() {/,/^}/p" "$1")" && unit_running "$2"',
         "_", str(TOOL), word],
        capture_output=True, text=True)
    return got.returncode == 0


def glob_drops_self(poll: int = 1) -> dict:
    """The control (`list-units` over this unit's own glob) and the tool's
    answer over that same glob, as one record."""
    mine = my_unit()
    rec: dict = {"mine": mine}
    if not mine:
        return rec
    glob = mine[:-1] + "*"
    control = subprocess.run(
        ["systemctl", "--user", "list-units", "--all", "--plain", "--no-legend",
         "--no-pager", glob], capture_output=True, text=True)
    rows = [r.split() for r in control.stdout.splitlines() if r.split()]
    state = next((r[2] for r in rows if r[0] == mine and len(r) > 2), "")
    env = {**os.environ, "WAIT_ON_POLL_S": str(poll)}
    got = subprocess.run(["bash", str(TOOL), "unit", glob, "--max", "2"],
                         capture_output=True, text=True, env=env, timeout=60)
    rec.update(glob=glob, control=control.stdout, state=state,
               control_running=tool_says_running(state) if state else False,
               rc=got.returncode, stdout=got.stdout, stderr=got.stderr)
    return rec


if __name__ == "__main__":
    pathlib.Path(sys.argv[1]).write_text(json.dumps(glob_drops_self()))
