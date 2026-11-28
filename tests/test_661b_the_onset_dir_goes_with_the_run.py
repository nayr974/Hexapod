"""BRIEF 661b (B): `tests/conftest.py`'s `hexapod-onset-*` directory no longer leaks.

`pytest_configure` points the speech-onset writer and perception's reader at a
`mkdtemp` directory of the run's own, and until 661b nothing removed it: every
hand-run outside a gate left one in the system temp dir. Driven end to end: a
child pytest over this file's probe, with its own TMPDIR, records where its
directory was; after the child exits the directory is gone and nothing named
`hexapod-onset-*` is left in that TMPDIR.
"""

from __future__ import annotations

import os
import pathlib
import subprocess
import sys

import pytest

HERE = pathlib.Path(__file__).resolve()
REPO = HERE.parents[1]
PROBE_ENV = "HEXAPOD_661B_ONSET_PROBE"


def test_probe_records_the_onset_dir_of_its_run():
    """The child's half: a no-op unless the parent arm set the probe file."""
    out = os.environ.get(PROBE_ENV)
    if not out:
        return
    onset = pathlib.Path(os.environ["BRAIN_SPEECH_ONSET_PATH"]).parent
    assert onset.is_dir(), onset
    pathlib.Path(out).write_text(str(onset))


def test_the_onset_dir_is_removed_when_the_session_ends(tmp_path):
    tmp = tmp_path / "t"
    tmp.mkdir()
    record = tmp_path / "onset.txt"
    env = {k: v for k, v in os.environ.items() if k not in (
        "HEXAPOD_TEST_ONSET_LIVE_PATH", "BRAIN_SPEECH_ONSET_PATH", "PERCEPTION_SEV_ONSET_PATH")}
    env.update(TMPDIR=str(tmp), **{PROBE_ENV: str(record)})
    got = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "-p", "no:randomly",
         f"{HERE.relative_to(REPO)}::test_probe_records_the_onset_dir_of_its_run"],
        cwd=REPO, env=env, capture_output=True, text=True, timeout=120)
    assert got.returncode == 0, got.stdout + got.stderr
    onset = pathlib.Path(record.read_text())
    assert onset.parent == tmp and onset.name.startswith("hexapod-onset-"), onset
    assert not onset.exists(), f"the run left its onset dir {onset}"
    assert sorted(p.name for p in tmp.glob("hexapod-onset-*")) == []


def test_only_the_dir_this_run_made_is_removed(tmp_path):
    """The remover reads the path the maker recorded and nothing else."""
    from tests import conftest

    class Config:
        def __init__(self) -> None:
            self.stash = pytest.Stash()

    other = tmp_path / "hexapod-onset-not-ours"
    other.mkdir()
    conftest._onset_dir_remove(Config())        # nothing recorded: nothing removed
    assert other.is_dir()
    saved = {k: os.environ.get(k) for k in ("BRAIN_SPEECH_ONSET_PATH",
                                            "PERCEPTION_SEV_ONSET_PATH")}
    try:
        cfg = Config()
        made = conftest._onset_dir_make(cfg)
        assert made.is_dir()
        conftest._onset_dir_remove(cfg)
        assert not made.exists() and other.is_dir()
    finally:
        for k, v in saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
