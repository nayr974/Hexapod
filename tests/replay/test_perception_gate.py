"""Task 35 Part E: the two recorded sequences as `make test`'s perception gate.

Task 31 Part E named this gate and task 35 Part E is where it lands: presence
and wake on recorded sequences, asserted by running the replay itself rather
than by reading a report somebody ran by hand. `tests/rules/test_perception_floors.py`
reads the stored reports and is the fast half; this is the half that proves the
current tree still produces them.

THREE THINGS THIS FILE IS CAREFUL ABOUT, each of them a fault that already
happened on this box.

1.  **THE OVERLAY IS IN THE COMMAND, NEVER ASSUMED.** The workspace `.venv`
    deliberately carries no `cv2`, no `nvimgcodec` and no `tensorrt`
    (`perception/pyproject.toml:27-66`: installing them there would put
    `onnxruntime-gpu` over the CPU `onnxruntime` the live brain loads from the
    same directory), so the tick -- live or replayed -- only ever runs under the
    `uv run --with` overlay `deploy/perception.service` carries. On 2026-09-13
    the replays were run without it, `detect_faces.preprocess` raised
    `ModuleNotFoundError: No module named 'cv2'` on all 370 and 682 frames,
    `FaceStage.detect_stage` swallowed it per tick by design, and the runs
    produced complete green reports in which no person ever appeared -- exit 0,
    zero `fail` verdicts, and R3 PASSING VACUOUSLY on an all-zero roster. The
    overlay is read from the unit file here so the two cannot drift.

2.  **A PID LITERAL IS NEVER ASSERTED.** `persons.py` mints with
    `secrets.token_hex(3)`, so the same frames gave `4f0a43`, `c9ce67` and
    `2f6f43` on three runs of the same recording (task 35 Part A). Behaviour is
    deterministic; pid strings are not. The wake is asserted by its SHAPE.

3.  **A SKIP SAYS WHAT IS MISSING AND HOW TO GET IT.** The recordings live
    under `~/bench-archive/31/` on gx10-1 and are not in the repo (CLAUDE.md's
    5 MB rule), so this gate is skipped, not failed, anywhere else.
"""

from __future__ import annotations

import json
import os
import pathlib
import re
import shutil
import subprocess

import pytest

#: The recordings, and what each is for. `frames` is the manifest's fresh-frame
#: count, quoted here only so a mangled archive is caught as a skip rather than
#: as a mysterious failure.
SEQUENCES = {
    "34-c3-one-person": 370,
    "34-c3-enter-dwell-leave": 682,
}

ARCHIVE = pathlib.Path("~/bench-archive/31").expanduser()

UNIT = pathlib.Path(__file__).resolve().parents[2] / "deploy" / "perception.service"

#: A replay is not a latency measurement and the models are loaded cold, so the
#: budget is generous; it exists to fail a hang, not to time anything.
TIMEOUT_S = 600


def _overlay() -> list[str]:
    """The `--with` flags, read out of the unit file rather than retyped.

    If they are ever retyped here, the gate and the deployed tick can drift and
    this file would be testing a configuration nothing runs.
    """
    if not UNIT.exists():                                  # pragma: no cover
        pytest.skip(f"no unit file at {UNIT} to read the overlay from")
    line = next((ln for ln in UNIT.read_text(encoding="utf-8").splitlines()
                 if ln.startswith("ExecStart=") and "perception-tick" in ln), None)
    if line is None:                                       # pragma: no cover
        pytest.skip(f"no ExecStart line naming perception-tick in {UNIT}")
    flags: list[str] = []
    for spec in re.findall(r"--with\s+(\S+)", line):
        flags += ["--with", spec]
    if not flags:                                          # pragma: no cover
        pytest.skip(f"{UNIT}'s ExecStart carries no --with overlay to reuse")
    return flags


@pytest.mark.slow
@pytest.mark.parametrize("name,frames", sorted(SEQUENCES.items()))
def test_the_recorded_sequence_replays_clean(tmp_path, name, frames):
    seq = ARCHIVE / name
    if not seq.is_dir():
        pytest.skip(
            f"no recording at {seq} -- this gate runs on gx10-1, where the "
            f"sequences live outside the repo (CLAUDE.md's 5 MB rule). "
            f"Record one with `perception-tick --record {name}`.")
    if shutil.which("uv") is None:                         # pragma: no cover
        pytest.skip("no uv on PATH to build the overlay with")

    report = tmp_path / f"{name}.json"
    cmd = (["uv", "run", "--no-sync", *_overlay(), "perception-tick",
            "--replay", str(seq), "--assert-rules", "--report", str(report)])
    run = subprocess.run(cmd, capture_output=True, text=True, timeout=TIMEOUT_S,
                         cwd=str(UNIT.parents[1]),
                         env={**os.environ, "PERCEPTION_MINT_CROPS": "0"})

    # The replay's own guard (task 35, `tick.py::_replay`) returns 2 and writes
    # no report when the detector ran on no fresh frame. Surface its words: it
    # names the overlay, which is the thing most likely to be wrong.
    assert run.returncode == 0, (
        f"`{' '.join(cmd)}` exited {run.returncode}\n"
        f"--- stderr tail ---\n{run.stderr[-3000:]}")
    assert report.is_file(), f"no report written to {report}"

    data = json.loads(report.read_text(encoding="utf-8"))
    assert data["ticks"] > 0, data

    # EVERY rule the run could assert must pass. `not-exercised` and
    # `cannot-assert` are verdicts with reasons attached and are not failures;
    # a `fail` is.
    checks = {c["name"]: c for c in data["checks"]}
    failed = {n: c.get("detail") for n, c in checks.items()
              if c.get("status") == "fail"}
    assert not failed, failed

    # R3 is the one that failed on real data before task 35 Part B.3 (published
    # `n_present` 1 against a roster of 2 at tick 157), so it is named rather
    # than left to the blanket assertion above -- a rule that stopped being
    # emitted would otherwise pass this test by absence.
    r3 = next((c for c in data["checks"] if c["name"].startswith("R3 ")), None)
    assert r3 is not None and r3["status"] == "pass", r3

    # AND THE RUN MUST HAVE SEEN A PERSON. This is what the 2026-09-13
    # detector-less runs did not do while reporting zero failures.
    assert data["room"]["counters"]["entity_writes"] > 0, data["room"]["counters"]
    assert data["wakes"], "no wake in a recording of a person dwelling"

    # BY SHAPE, NEVER BY PID LITERAL (see the module docstring).
    for wake in data["wakes"]:
        assert re.fullmatch(r"unknown:[0-9a-f]{6}:dwell", wake["kind"]), wake
        assert wake["dwell_s"] >= 20.0, wake
