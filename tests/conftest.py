"""Shared pytest configuration for the Hexapod test tree.

Two pieces of wiring live here because more than one test directory needs
them.

The first is where the replay corpora live.
`docs/tasks/07-phase2-box-kickoff.md`, "Ryan's parts": the RRRobot runtime
data (``sessions.db``, the JSONL ledgers, a day of ``state/`` snapshots,
recorded microphone audio with transcripts) is wanted on the GX10 under
``~/corpora/rrrobot/`` and is **not in git**. `REWRITE-PLAN.md` section 8
makes that corpus the replay harness's oracle.

The second is where the tests marked `live` write what they measured: one
directory per pytest run under ``bench/08/live/``, see ``live_out_dir``.
"""

from __future__ import annotations

import datetime
import os
import pathlib
import tempfile

import pytest

REPO_ROOT = pathlib.Path(__file__).resolve().parents[1]
DEFAULT_REPLAY_ROOT = pathlib.Path.home() / "corpora" / "rrrobot"
LIVE_ROOT = REPO_ROOT / "bench" / "08" / "live"


def pytest_configure(config: pytest.Config) -> None:
    """TASK 54 PART B: keep the suite off the LIVE speech-onset state file.

    `brain.speech_onset` publishes
    `$XDG_RUNTIME_DIR/hexapod/speech-onset.json` and perception's SEV stage
    reads it to decide whether Ryan is speaking. A suite run on gx10-1 beside
    the live robot that wrote that file would hold or abort the robot's real
    describes for up to the ceiling -- "the robot's live session is Ryan's
    conversation, not a bench", and a file is as much a publish as a turn.

    So both ends are pointed at this run's own directory before any module is
    imported, because the writer is a process singleton built on first use.
    A test that wants the real default path sets it back itself.
    """
    if not os.environ.get("HEXAPOD_TEST_ONSET_LIVE_PATH"):
        root = pathlib.Path(tempfile.mkdtemp(prefix="hexapod-onset-"))
        os.environ["BRAIN_SPEECH_ONSET_PATH"] = str(root / "speech-onset.json")
        os.environ["PERCEPTION_SEV_ONSET_PATH"] = str(root / "speech-onset.json")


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


@pytest.fixture(scope="session")
def live_out_dir() -> pathlib.Path:
    """Where this run's `live` tests write: ``bench/08/live/<UTC stamp>/``.

    One directory per pytest run, named for the UTC time the first `live`
    test asked for it (``bench/08/live/20260906T053000Z/``), and one file per
    test inside it -- ``gateway-live.txt`` from
    `tests/contract/test_model_gateway.py::test_live_smoke`,
    ``context-align.txt`` from
    `tests/rules/test_context.py::test_live_prefix_alignment_against_tier_a_tokenize`.
    Session-scoped, so the two tests of one run land in the same directory.

    Every file is written whole, never appended: a run's numbers are its own,
    and nothing outside its own directory is touched. The historical
    ``bench/08/gateway-live.txt`` and ``bench/08/context-align.txt`` are frozen
    at their committed content -- task 08 Part B's table and Part D's alignment
    record cite them -- and no test writes to them any more.

    The directory is not created here. A `live` test decides to skip itself
    inside its own body, after its fixtures have been set up, so creating the
    directory eagerly would leave an empty one behind on every offline run.
    Each test calls ``mkdir(parents=True, exist_ok=True)`` on this path once it
    knows it is going to run. ``HEXAPOD_LIVE_OUT_DIR`` overrides the whole
    path for a one-off run that wants its output somewhere else.
    """
    override = os.environ.get("HEXAPOD_LIVE_OUT_DIR")
    if override:
        return pathlib.Path(override).expanduser()
    stamp = datetime.datetime.now(datetime.UTC).strftime("%Y%m%dT%H%M%SZ")
    return LIVE_ROOT / stamp


@pytest.fixture(autouse=True)
def _empty_speech_floor():
    """Task 30 Part C: no test inherits another test's speaker.

    `gateway_voice.floor.FLOOR` is process-wide and keyed by session id, which
    is right in service -- the microphone socket, the speaking socket and the
    run engine are three objects and the first two are different sockets, so
    the floor cannot live on any of them -- and it means a test that leaves a
    driven socket attached leaves that socket holding the floor. The next test
    on the same session id (`reachy`, which is most of them) would then be
    QUEUED and would speak nothing, which is the correct behaviour and a
    useless test failure.

    Cleared after as well as before, so a failure leaves the registry empty for
    whatever runs next.
    """
    from brain.gateway_voice.floor import FLOOR

    FLOOR.clear()
    yield
    FLOOR.clear()
