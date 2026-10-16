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

import hashlib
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

# --------------------------------------------------- the healthy-stderr baseline
#
# TASK 113: **THE HEALTHY STDERR OF THIS REPLAY IS A FIXED STRING**, and that is
# a better instrument than any pattern list.
#
# It came out of gx10-1's diagnosis of a SIGSEGV on 2026-09-28 rather than out of
# anyone designing it. Five full-stderr captures from PASSING runs -- two
# sequences, three occasions -- were byte-for-byte identical at 826 bytes of
# nvjpeg2k/nvtiff loader noise. So a run whose stderr is not 826 bytes has
# something novel in it, WHATEVER the something is: no pattern to maintain, and
# no new failure mode hiding because nobody thought to grep for it.
#
# What this replaces: `run.stderr[-3000:]`, a truncated tail that looks identical
# on healthy and unhealthy runs. On the segfault it showed the usual noise and
# the real cause was outside the window; the exit code (139, neither the rule
# failure's 1 nor the overlay guard's 2) was the only discriminator, and finding
# that cost an hour.
#
# **THE BASELINE IS FOR ONE DECODER BUILD AND ONE DRIVER**, recorded here with
# what produced it so the day it legitimately changes is a deliberate
# re-baselining and not an hour spent on a diff that is really a version bump:
#
#     nvidia-nvimgcodec-cu13==0.9.0.20   opencv-python-headless==5.0.0.93
#     tensorrt==11.3.0.99                cuda-python==13.4.1
#     driver 580.173.02                  kernel 6.17.0-1032-nvidia
#     measured on gx10-1, 2026-09-28
HEALTHY_STDERR_BYTES = 826
#: sha256 of those bytes, first 16 hex as gx10-1 recorded it.
HEALTHY_STDERR_SHA16 = "763a40a4588f6103"
#: The baseline's CONTENT is not committed (the bytes live on gx10-1). With it
#: this gate would print a DIFF; without it it prints the observed stderr IN
#: FULL, which at this size is the same information and never truncated.
HEALTHY_STDERR_FILE = UNIT.parents[1] / "bench" / "113" / "gx10-1" / "healthy-replay-stderr.txt"


def _stderr_verdict(stderr: str, where: pathlib.Path, *,
                    expect_bytes: int = HEALTHY_STDERR_BYTES,
                    expect_sha16: str = HEALTHY_STDERR_SHA16,
                    baseline_file: pathlib.Path | None = None) -> str:
    """"" when the stderr is the known-healthy string, else what changed.

    Never truncates: the healthy string is 826 bytes, so an unhealthy one is
    worth printing whole. A tail is what hid the cause on 2026-09-28.
    """
    raw = stderr.encode("utf-8", "replace")
    sha16 = hashlib.sha256(raw).hexdigest()[:16]
    if len(raw) == expect_bytes and sha16 == expect_sha16:
        return ""
    where.write_bytes(raw)
    lines = [
        f"stderr is not the known-healthy string: "
        f"{expect_bytes} -> {len(raw)} bytes, "
        f"sha16 {expect_sha16} -> {sha16}",
        f"(captured whole at {where})",
        "IF THE DECODER OR DRIVER CHANGED this is a deliberate re-baseline, not "
        "a fault: the versions the baseline was measured on are recorded beside "
        "HEALTHY_STDERR_BYTES above.",
    ]
    base_file = HEALTHY_STDERR_FILE if baseline_file is None else baseline_file
    if base_file.is_file():
        import difflib
        base = base_file.read_text("utf-8", "replace").splitlines()
        lines += ["--- diff against the baseline ---"]
        lines += list(difflib.unified_diff(
            base, stderr.splitlines(), "healthy", "observed", lineterm=""))
    else:
        lines += [f"(no baseline content at {base_file}, so the "
                  f"observed stderr is printed in full rather than diffed)",
                  "--- stderr, whole ---", stderr]
    return "\n".join(lines)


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
#: TASK 127: `replay` keeps these OUT of the main pytest run and in a second
#: invocation of their own. Not a skip and not a flaky mark -- the gate still
#: runs the real detector on the real recordings. The reason is below.
@pytest.mark.replay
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
    derived = tmp_path / f"{name}-derived"

    # THE RECORDING IS READ-ONLY INPUT, asserted by its bytes rather than
    # trusted to the flag. Until `--derived-dir` existed the replay wrote
    # `faces-replay.json` at mode 0600 into the sequence directory on every run,
    # beside these two files -- a gate that mutates its own input is not
    # re-runnable, and each run reads what the last one left. Both sequences
    # carry NO `faces-replay.json` today (they were moved aside and left
    # absent), so a run that recreates one inside the recording is a visible
    # regression and `after` below catches it by name as well as by hash.
    watched = [seq / "manifest.jsonl", seq / "meta.json"]
    before = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in watched}
    listing_before = sorted(p.name for p in seq.iterdir())

    cmd = (["uv", "run", "--no-sync", *_overlay(), "perception-tick",
            "--replay", str(seq), "--assert-rules", "--report", str(report),
            "--derived-dir", str(derived)])
    run = subprocess.run(cmd, capture_output=True, text=True, timeout=TIMEOUT_S,
                         cwd=str(UNIT.parents[1]),
                         env={**os.environ, "PERCEPTION_MINT_CROPS": "0"})

    # Before any verdict about the replay: the input it was handed is still the
    # input it was handed. Asserted even on a failing run, because a run that
    # exits non-zero can still have written.
    after = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in watched}
    assert after == before, (
        f"the replay changed the recording at {seq}: "
        f"{ {k: (before[k], after[k]) for k in before if before[k] != after[k]} }")
    assert sorted(p.name for p in seq.iterdir()) == listing_before, (
        f"the replay added or removed a file inside the recording at {seq}: "
        f"{listing_before} -> {sorted(p.name for p in seq.iterdir())}")

    # The replay's own guard (task 35, `tick.py::_replay`) returns 2 and writes
    # no report when the detector ran on no fresh frame. Surface its words: it
    # names the overlay, which is the thing most likely to be wrong.
    # TASK 113: the stderr verdict is computed FIRST and carried into both
    # assertions, because the two failures want it for different reasons -- a
    # non-zero exit wants to know whether the stderr was also novel, and a CLEAN
    # exit with novel stderr is a change nothing else in this gate would see.
    verdict = _stderr_verdict(run.stderr, tmp_path / f"{name}.stderr.txt")

    # The replay's own guard (task 35, `tick.py::_replay`) returns 2 and writes
    # no report when the detector ran on no fresh frame. Surface its words: it
    # names the overlay, which is the thing most likely to be wrong. The EXIT
    # CODE is the discriminator -- 1 is a rule failure, 2 is that guard, and on
    # 2026-09-28 a 139 (SIGSEGV) was neither.
    assert run.returncode == 0, (
        f"`{' '.join(cmd)}` exited {run.returncode}\n"
        + (verdict or f"stderr is the known-healthy {HEALTHY_STDERR_BYTES} "
                      f"bytes, so the failure is not visible there"))

    # A run can exit 0 and still have said something new. Nothing else here
    # would notice.
    assert not verdict, verdict
    assert report.is_file(), f"no report written to {report}"

    # AND THE WRITE HAPPENED, somewhere this test owns. Without this the two
    # assertions above would pass vacuously on a run whose faces feed never
    # wrote at all, which is the same shape as R2/R4 reading a key the room
    # does not publish and printing a pass over an empty list.
    assert (derived / "faces-replay.json").is_file(), (
        f"the replay's faces document is not under {derived}; "
        f"{sorted(p.name for p in derived.iterdir()) if derived.is_dir() else 'no such directory'}")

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
    #
    # TASK 210 (2026-10-16) REPLACED A COUNT-SHAPED ASSERTION WITH THE
    # PROPERTY IT WAS STANDING IN FOR, and the history is the reason the
    # property is spelled out rather than tightened back up.
    #
    # Until 210 this loop required EVERY wake to be `unknown:<pid>:dwell`,
    # which encoded "nothing wakes the robot before the 20 s dwell". 210's
    # arrival wake breaks that deliberately: a person who has just been minted
    # wakes the robot at the mint and says nothing. The first cut of 210 keyed
    # that wake on the roster key, so it fired on the `tr:` rung at ~1.1 s
    # against a person whose pid did not exist yet, and THIS LOOP CAUGHT IT --
    # 2 of 2 sequences, which is the whole reason the perception half of 210
    # runs its replays on gx10-1 before it lands.
    #
    # The repair was not to update the expectation. `unknown:<pid>:dwell` for
    # every wake would ALSO have rejected the correct `arrival:anon:<pid>`, so
    # it could not tell the defect from the feature; and "exactly N wakes"
    # would pass today and forbid the right behaviour the moment a third
    # non-speaking signal exists. Ruled by the planning session, 2026-10-16:
    # **the pin is the property, never the count -- at most one wake per visit
    # may SPEAK.**
    #
    # Four clauses, and the vocabulary is IMPORTED rather than respelled: a
    # reader and a writer that each spell "speaks" for themselves is how
    # `brain/row_keys.py` came to exist.
    from brain.mind_loop.presence import arrival_key, arrival_subject, vocabulary

    minted = {w["pid"] for w in data["wakes"] if w.get("pid")}
    spoke = []
    for wake in data["wakes"]:
        kind = wake["kind"]
        subject = arrival_subject(kind)

        # 1. NO WAKE'S SUBJECT IS ON THE `tr:` RUNG. The property the red was
        #    really about: nothing wakes the robot for a face the room has not
        #    yet decided is a person (`people.TRACK_RUNG`).
        assert subject is None or not subject.startswith("tr:"), (
            f"a wake named a bare track: {wake}")

        if subject is not None:
            # 2. AN ARRIVAL WAKE NAMES A PID THIS RECORDING ACTUALLY MINTED.
            #    If it names one no dwell wake reports, an identifier has been
            #    invented. Measured on both sequences: 51f72f and caa5de, the
            #    arrival's pid equal to the dwell's.
            key = arrival_key(kind)
            assert wake["named"] or key is not None, wake
            # THE PID CLAUSE IS THE UNNAMED ARM'S ONLY. A named arrival
            # (`arrival:Ryan`) carries no pid in its kind, so asking one of it
            # compares "" against the minted set and rejects a correct wake --
            # which is what the first draft of this loop did, caught by
            # driving a two-speaker input through it rather than by reading.
            if key is not None:
                pid = key.removeprefix("anon:")
                assert not minted or pid in minted, (
                    f"arrival wake {kind} names a pid this recording never "
                    f"minted; minted={sorted(minted)}")
        else:
            # 3. THE DWELL WAKE IS UNCHANGED, at its own time and dwell. 210
            #    is purely additive here and this says so explicitly rather
            #    than by the absence of a failure.
            assert re.fullmatch(r"unknown:[0-9a-f]{6}:dwell", kind), wake
            assert wake["dwell_s"] >= 20.0, wake

        if vocabulary(kind, wake) is not None:
            spoke.append(kind)

    # 4. THE RULED PROPERTY. One visit may produce several wakes and at most
    #    one of them may become a sentence. `unknown:<pid>:dwell` is the one
    #    speaker an unnamed person has; the arrival wake deliberately is not.
    #    This is what keeps results 35 W.4's pair -- greeted by name, then
    #    asked who he is -- from recurring through the arrival path.
    assert len(spoke) <= 1, f"more than one wake can speak in one visit: {spoke}"

    # NOT ASSERTED, DELIBERATELY, AND BOTH ARE RECORDED IN RESULTS 210:
    #   * `wake["at"]`. The arrival fires at 3.000671 s and 3.000889 s in the
    #     two recordings -- round, and within 0.9 ms of each other across
    #     different sequences, so a threshold rather than a coincidence. It is
    #     NOT `MINT_FRAMES` (8 at the replays' 8 Hz is 1.0 s), not
    #     `KNOWN_MIN_AGE_S` (2.0), and the only 3.0 s nearby is the hold task
    #     35 Part B.1 removed from `_maybe_enter`. An assertion on `at` would
    #     be an assertion on a constant nobody has identified.
    #   * `wake["delivered"]`, which is `false` on every wake here because the
    #     replay harness has no brain to deliver to. Any delivery assertion
    #     would pass vacuously (gx10-1's catch).
