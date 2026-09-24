"""Task 97 D.2: the module-granularity test-order shuffler.

WHY THIS EXISTS. Task 97's three remaining intermittents were one defect --
a bounded poll waiting on one event while the assertion below it read another
(D.1) -- and the receipt Part B.2 asks for is the whole tree green in three
DIFFERENT orders. A green run in the one order pytest happens to collect is
not evidence that the tests are independent of each other; three green runs in
three orders are. This plugin produces the orders, and `make test-orders`
drives it (see the Makefile's comment for the target).

NO NEW DEPENDENCY. `pytest-randomly` and `pytest-random-order` are both absent
from this workspace and CLAUDE.md forbids `uv sync --all-extras` on a box
serving the brain (the perception `faces` extra would put `onnxruntime-gpu`
over the brain's CPU `onnxruntime` in the shared `.venv`). So this is a
stdlib-only single file under `tools/`, loaded with `-p pytest_order_shuffle`
off PYTHONPATH -- no `conftest.py` change, no package, nothing installed.
`tools/test_orders.py` puts this directory on PYTHONPATH for you.

MODULE GRANULARITY, EACH FILE'S OWN ORDER INTACT. The defect class B.2 is a
receipt for is cross-FILE leakage: an event loop still holding a task, a
socket left open, a module-level singleton, a clock patched and not restored.
A full intra-file shuffle would additionally break tests that legitimately
share a module-scoped fixture, and those failures would not be real ones. So
the files are shuffled and the items inside each file keep the order pytest
collected them in.

THE SEED IS THE REPLAY. `PYTEST_ORDER_SEED` names it, and the seed is printed
on every run, so a failing order is re-runnable exactly:

    PYTEST_ORDER_SEED=1234567 PYTHONPATH=tools \\
        uv run pytest -p pytest_order_shuffle tests/test_thing.py

`PYTEST_ORDER_SEED` unset, empty, `off`, `none` or `0-` prefixed nonsense is
NOT a silent no-op that looks like a shuffle: unset/empty/`off`/`none` leave
the order alone and say so on the printed line, and anything else that is not
an integer is an error, because a typo'd seed that quietly stopped shuffling
would turn the whole receipt into three identical runs.

THE COUNT RECEIPT. `PYTEST_ORDER_COUNT_FILE` names a path this plugin writes
one JSON object to, after it has reordered: the seed, the number of items and
the number of files it is handing back to pytest. That file is the instrument
`make test-orders` compares against the unshuffled baseline, and it is written
from `len(items)` rather than scraped from pytest's output, because `pytest -q`
wraps its progress output and the `N passed` line is not reliably greppable
from a tail. The check matters because A TRUNCATED COLLECTION ALSO EXITS 0 --
if a reordering ever dropped items, three green runs would prove nothing.

`PYTEST_ORDER_EXPECT=<tests>:<files>` is the same check enforced HERE, at the
point of truth, so a mismatched order fails in about two seconds instead of
running for six and a half minutes to produce a green nobody can use. The
driver sets it from the unshuffled baseline. It fails as a `UsageError`, which
is loud and exits 4.

PYTEST_ORDER_DROP IS THE FAULT INJECTOR, and it is here on purpose. A check
that has never been seen to fail has not been tested (CLAUDE.md). Setting
`PYTEST_ORDER_DROP=N` discards N items after the shuffle, which is exactly the
silent truncation the count check exists to catch; `make test-orders DROP=1`
drives it end to end. It prints a loud banner whenever it is non-zero, so a
run that has it set can never be mistaken for a receipt.
"""

from __future__ import annotations

import json
import os
import random

SEED_ENV = "PYTEST_ORDER_SEED"
COUNT_ENV = "PYTEST_ORDER_COUNT_FILE"
DROP_ENV = "PYTEST_ORDER_DROP"
EXPECT_ENV = "PYTEST_ORDER_EXPECT"

_OFF = {"", "off", "none", "no"}


class OrderSeedError(Exception):
    """A seed that is neither an integer nor one of the OFF words."""


def _read_seed(env: dict) -> int | None:
    """None means 'do not shuffle'. Anything unparseable raises."""
    raw = env.get(SEED_ENV)
    if raw is None:
        return None
    raw = raw.strip()
    if raw.lower() in _OFF:
        return None
    try:
        return int(raw)
    except ValueError as exc:
        raise OrderSeedError(
            f"{SEED_ENV}={raw!r} is not an integer and not one of "
            f"{sorted(w for w in _OFF if w)}. Refusing to run: a seed that "
            f"silently stopped shuffling would make every order the same one."
        ) from exc


def _read_drop(env: dict) -> int:
    raw = (env.get(DROP_ENV) or "0").strip()
    try:
        n = int(raw)
    except ValueError as exc:
        raise OrderSeedError(f"{DROP_ENV}={raw!r} is not an integer") from exc
    if n < 0:
        raise OrderSeedError(f"{DROP_ENV}={raw!r} is negative")
    return n


def shuffled(items: list, seed: int | None) -> tuple[list, int]:
    """Return (reordered items, number of distinct files).

    Pure, so the ordering is testable without a pytest run. `seed is None`
    returns the items untouched, which is how the baseline collection is taken
    through this same code path.
    """
    by_file: dict[str, list] = {}
    order: list[str] = []
    for item in items:
        key = item.nodeid.split("::", 1)[0]
        if key not in by_file:
            by_file[key] = []
            order.append(key)
        by_file[key].append(item)
    if seed is not None:
        random.Random(seed).shuffle(order)
    return [it for key in order for it in by_file[key]], len(order)


def _say(config, line: str) -> None:
    """Write past pytest's capture if the terminal reporter is up."""
    reporter = config.pluginmanager.get_plugin("terminalreporter")
    if reporter is not None:
        reporter.write_line(line)
    else:  # pragma: no cover - only when -p no:terminal
        print(line)


def pytest_collection_modifyitems(session, config, items):
    env = os.environ
    seed = _read_seed(env)
    drop = _read_drop(env)

    items[:], _ = shuffled(items, seed)

    if drop:
        _say(config, "")
        _say(config, "  " + "!" * 68)
        _say(config, f"  !! {DROP_ENV}={drop}: DROPPING {drop} collected item(s) ON PURPOSE.")
        _say(config, "  !! This run is a fault injection for the collection-count check.")
        _say(config, "  !! It is NOT a receipt. Unset " + DROP_ENV + " for a real run.")
        _say(config, "  " + "!" * 68)
        _say(config, "")
        del items[:drop]

    # Counted AFTER the drop, so the receipt describes what pytest will
    # actually run, not what the shuffler was handed.
    n_files = len({it.nodeid.split("::", 1)[0] for it in items})
    where = "unshuffled (baseline)" if seed is None else f"seed={seed}"
    first = items[0].nodeid.split("::", 1)[0] if items else "<none>"
    last = items[-1].nodeid.split("::", 1)[0] if items else "<none>"
    _say(
        config,
        f"[order-shuffle] {where} files={n_files} tests={len(items)} "
        f"first={first} last={last}",
    )
    if seed is not None:
        _say(config, f"[order-shuffle] replay this order with {SEED_ENV}={seed}")

    path = env.get(COUNT_ENV)
    if path:
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(
                {
                    "seed": seed,
                    "tests": len(items),
                    "files": n_files,
                    "dropped": drop,
                    "first": first,
                    "last": last,
                },
                fh,
            )
            fh.write("\n")

    # The count file above is written FIRST, so the driver can report the
    # mismatch even though the line below stops the run.
    expect = (env.get(EXPECT_ENV) or "").strip()
    if expect:
        import pytest

        try:
            want_tests, want_files = (int(x) for x in expect.split(":"))
        except ValueError as exc:
            raise pytest.UsageError(f"{EXPECT_ENV}={expect!r} is not TESTS:FILES") from exc
        if (len(items), n_files) != (want_tests, want_files):
            raise pytest.UsageError(
                f"COLLECTION-COUNT CHECK FAILED: this order collected {len(items)} tests "
                f"in {n_files} files; the unshuffled baseline has {want_tests} in "
                f"{want_files}. A truncated collection also exits 0, so the run is "
                "stopped here rather than spend six minutes on a green that would prove "
                "nothing. Two causes, told apart by `git status`: the reordering dropped "
                "items, or a test file was added or removed under the run (an agent still "
                "editing the tree)."
            )
