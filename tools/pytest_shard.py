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

import pytest

REPORT_ENV = "PYTEST_SHARD_REPORT"
#: 776b: THE SERIAL TAIL. A test marked `serial_tail` drives a tool end to end under
#: its OWN wall-clock limit (the 337 family's `push_gate.sh --land`, 90 s), a limit
#: written for a suite that ran alone. `PYTEST_SHARD_TAIL=exclude` deselects those
#: tests (the shards, the clock arms), `=only` deselects every other (the tail, run
#: after every shard has exited). Unset, nothing is deselected and the report still
#: counts them under `tail`, so the one collection says how big the tail is.
TAIL_MARK = "serial_tail"
TAIL_ENV = "PYTEST_SHARD_TAIL"

_state: dict = {"collected": {}, "paths": {}, "tests": {}, "durations": {}, "deselected": 0,
                "tail": {}, "tail_mode": "", "tail_deselected": 0}


def pytest_configure(config):
    config.addinivalue_line(
        "markers", f"{TAIL_MARK}: runs after every shard has exited, alone (776b)")


def _in_tail(item) -> bool:
    return item.get_closest_marker(TAIL_MARK) is not None


@pytest.hookimpl(trylast=True)
def pytest_collection_modifyitems(config, items):
    mode = os.environ.get(TAIL_ENV, "")
    #: the mode it RAN with, in the report: the driver checks it against the one
    #: it set (776b: an inherited `exclude` filtered a nested run's one collection)
    _state["tail_mode"] = mode
    if mode not in ("exclude", "only"):
        return
    want = mode == "only"
    gone = [i for i in items if _in_tail(i) != want]
    _state["tail_deselected"] = sum(1 for i in gone if _in_tail(i))
    if gone:
        items[:] = [i for i in items if _in_tail(i) == want]
        config.hook.pytest_deselected(items=gone)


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
        if _in_tail(item):
            _state["tail"][f] = _state["tail"].get(f, 0) + 1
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
        "tail": _state["tail"],
        "tail_mode": _state["tail_mode"],
        "tail_deselected": _state["tail_deselected"],
        "exitstatus": int(exitstatus),
    }
    tmp = f"{path}.tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(doc, fh)
    os.replace(tmp, path)
