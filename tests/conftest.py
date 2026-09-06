"""Shared pytest configuration for the Hexapod test tree.

Empty of fixtures on purpose at task 07: the test tree exists and runs, and
the fixtures arrive with the code they serve. What is here now is the one
piece of wiring that is already decided -- where the replay corpora live.

`docs/tasks/07-phase2-box-kickoff.md`, "Ryan's parts": the RRRobot runtime
data (``sessions.db``, the JSONL ledgers, a day of ``state/`` snapshots,
recorded microphone audio with transcripts) is wanted on the GX10 under
``~/corpora/rrrobot/`` and is **not in git**. `REWRITE-PLAN.md` section 8
makes that corpus the replay harness's oracle.
"""

from __future__ import annotations

import pathlib

import pytest

DEFAULT_REPLAY_ROOT = pathlib.Path.home() / "corpora" / "rrrobot"


def pytest_addoption(parser: pytest.Parser) -> None:
    """Add ``--live`` and ``--replay-root``."""
    parser.addoption(
        "--live",
        action="store_true",
        default=False,
        help=(
            "Run the tests marked `live` even when their tier's /health is not "
            "answering, instead of letting them skip themselves (task 08)."
        ),
    )
    parser.addoption(
        "--replay-root",
        action="store",
        default=str(DEFAULT_REPLAY_ROOT),
        metavar="DIR",
        help=(
            "Root of the recorded RRRobot corpora used by tests/replay/. "
            f"Default: {DEFAULT_REPLAY_ROOT}. Not in git (task 07, Ryan's parts)."
        ),
    )


@pytest.fixture(scope="session")
def replay_root(request: pytest.FixtureRequest) -> pathlib.Path:
    """The ``--replay-root`` directory as a Path. Existence is not asserted.

    Tests that need the corpus skip themselves when it is absent; the corpus
    is Ryan's to deliver and the rest of the suite must run without it.
    """
    return pathlib.Path(request.config.getoption("--replay-root")).expanduser()
