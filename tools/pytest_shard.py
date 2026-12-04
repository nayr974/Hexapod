"""Brief 776: the per-process half of `tools/test_shards.py`.

Loaded with `-p pytest_shard` off PYTHONPATH (the driver puts `tools/` there),
the way `pytest_order_shuffle` is: no conftest change, nothing installed.

It does one thing per run, and writes it to the JSON file named by
`PYTEST_SHARD_REPORT`:

  * `collected`: the number of items handed to the run AFTER every
    deselection (`-m`), by file -- read at `pytest_collection_finish`, from
    `len(session.items)` and never scraped from `-q` output, which wraps;
  * `outcomes`: passed / failed / error / skipped / xfailed / xpassed counts,
    one per TEST (a setup error and a call failure of one test are one red);
  * `failed` / `errors`: the red node ids, so the driver can name them -- a
    `-rs` run prints no `FAILED` line of its own;
  * `durations`: seconds per FILE (setup + call + teardown), which is what the
    driver's timings file balances on.

The report is written at `pytest_sessionfinish`, so a shard that crashed or
was killed writes NONE, and the driver reads a missing report as a red: a
shard that said nothing is never a shard that passed.

The fault injector is the driver's (`--drop-shard K`: shard K is never
launched), because the fault the count check exists for is a whole shard's
files going missing, not an item inside one.
"""

from __future__ import annotations

import json
import os

REPORT_ENV = "PYTEST_SHARD_REPORT"

_state: dict = {"collected": {}, "paths": {}, "tests": {}, "durations": {}, "deselected": 0}


def _file_of(nodeid: str) -> str:
    return nodeid.split("::", 1)[0]


def pytest_deselected(items):
    _state["deselected"] += len(items)


def pytest_collection_finish(session):
    by_file: dict[str, int] = {}
    for item in session.items:
        f = _file_of(item.nodeid)
        by_file[f] = by_file.get(f, 0) + 1
        #: the file's REAL path: a nodeid is rootdir-relative, and a path handed
        #: from outside the rootdir does not resolve from its nodeid (776).
        _state["paths"].setdefault(f, str(item.path))
    _state["collected"] = by_file


def pytest_runtest_logreport(report):
    f = _file_of(report.nodeid)
    _state["durations"][f] = _state["durations"].get(f, 0.0) + float(report.duration or 0.0)
    prev = _state["tests"].get(report.nodeid)
    if report.when == "call":
        if hasattr(report, "wasxfail"):
            outcome = "xfailed" if report.skipped else "xpassed"
        else:
            outcome = report.outcome  # passed / failed / skipped
    elif report.failed:
        outcome = "error"
    elif report.skipped and report.when == "setup":
        outcome = "xfailed" if hasattr(report, "wasxfail") else "skipped"
    else:
        return
    #: one outcome per test, and a red never overwritten by a later phase's
    #: green: a call failure followed by a teardown error stays "failed".
    if prev in ("failed", "error"):
        return
    _state["tests"][report.nodeid] = outcome


def pytest_sessionfinish(session, exitstatus):
    path = os.environ.get(REPORT_ENV)
    if not path:
        return
    outcomes: dict[str, int] = {}
    for outcome in _state["tests"].values():
        outcomes[outcome] = outcomes.get(outcome, 0) + 1
    doc = {
        "collected": _state["collected"],
        "paths": _state["paths"],
        "outcomes": outcomes,
        "failed": sorted(k for k, v in _state["tests"].items() if v == "failed"),
        "errors": sorted(k for k, v in _state["tests"].items() if v == "error"),
        "durations": _state["durations"],
        "deselected": _state["deselected"],
        "exitstatus": int(exitstatus),
    }
    tmp = f"{path}.tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(doc, fh)
    os.replace(tmp, path)
