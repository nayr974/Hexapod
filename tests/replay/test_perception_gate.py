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


#: 647: THE REPLAY'S OVERLAYS RESOLVE OFFLINE, FROM THE BOX'S uv CACHE. A gate
#: does not need the internet: `uv run --with` would otherwise ask the index for
#: each pin, and a dropped uplink would end the replay arm red hours into the
#: window. `make uv-cache-check UV_CACHE_REPLAY=1` proves the cache holds these
#: pieces before the engine is stopped; `make uv-cache-fill` fills it online.
UV_RUN_OFFLINE = ["uv", "run", "--no-sync", "--offline"]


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

    cmd = ([*UV_RUN_OFFLINE, *_overlay(), "perception-tick",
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


# =====================================================================
# TASK 227 STEP 3 ACT TWO: the recordings' attentive episodes, before and
# after the away-time debounce.
#
# THE RULE THAT READS THEM, NAMED: there is none. `perception/replay.py`
# declares R1, R2, R3, R3b, R4 and R5 and `grep -c attentive` over it is 0, so
# no replay rule has ever asserted anything about the attention flag and none
# can report a count before and after. The instrument is therefore BUILT here
# and named here: `count_attentive_episodes`, which counts
# `person.attentive_flip` rows with `attentive` true in the replay report's own
# `events` array (`RunObserver.__call__` records every event the people model
# emits, and `room.py` flattens the detail onto the row, so the new act-one
# fields ride it too).
#
# BEFORE AND AFTER ARE ONE MEASUREMENT ON ONE TREE. The BEFORE arm runs the
# same tree with `ATTENTION_AWAY_MIN_S` overridden to 0.0 in the child, which
# `_update_attention` is written to make exactly the pre-227 behaviour (the
# elapsed on the first above-bar tick is 0.0 and `0.0 < 0.0` is False, so the
# flag drops that tick as `median <= bar` alone used to). Nothing in the tree
# is edited, no production knob is added, and the override is visible in the
# command. That the override TOOK is not assumed: the arm asserts the child
# printed the value it was given, and the two arms' counts are reported
# whatever they are.
#
# WHAT MAKES THIS FAIL: a debounce that SPLITS episodes (after > before), a
# debounce that erases a recording's attention entirely (after == 0 where
# before > 0), a debounce that SHORTENS the total attentive time (the flag is
# held longer, never less), or an override that did not take (the two arms
# reading identical counts on a recording that has any flap at all is reported,
# not asserted, because a recording may legitimately contain none).
# =====================================================================

#: The override the BEFORE arm runs with, and the one the AFTER arm runs with
#: (None = the tree's own value, read back from the child so the report carries
#: what actually ran rather than what this file believes).
_PRE_227_AWAY_MIN_S = 0.0


def _replay_cmd(seq: pathlib.Path, report: pathlib.Path,
                derived: pathlib.Path, away_min_s: float | None) -> list[str]:
    """`perception-tick --replay ...`, optionally with the away minimum
    overridden in the child.

    The override runs the console script's own entry point
    (`perception.tick:main`, `perception/pyproject.toml:69`) rather than a
    reimplementation of it, so the BEFORE arm exercises the same code path as
    the AFTER arm and differs in one float.
    """
    tail = ["--replay", str(seq), "--assert-rules", "--report", str(report),
            "--derived-dir", str(derived)]
    if away_min_s is None:
        return [*UV_RUN_OFFLINE, *_overlay(), "perception-tick", *tail]
    prelude = (
        "import sys;"
        "import perception.track as _t;"
        f"_t.ATTENTION_AWAY_MIN_S = {away_min_s!r};"
        "print('### MARKER 227-cone-agent replay child "
        "ATTENTION_AWAY_MIN_S =', _t.ATTENTION_AWAY_MIN_S, flush=True);"
        "from perception.tick import main as _m;"
        "sys.exit(_m())"
    )
    return [*UV_RUN_OFFLINE, *_overlay(), "python", "-c", prelude, *tail]


def count_attentive_episodes(report: dict) -> dict[str, float]:
    """THE INSTRUMENT, and it prints what it matched.

    An EPISODE is one `person.attentive_flip` row whose `attentive` is true --
    the opening edge -- which is the same definition `brain`'s look input uses
    (one raise per episode edge). The closing edges carry `prior_s`, the
    episode's own length, so the total attentive time comes off the same rows.

    Returns the count, the closed-episode count, the total attentive seconds,
    and the per-key breakdown, so a zero can be told from a blind read: a
    report with no `events` array at all raises rather than returning 0.
    """
    events = report["events"]            # KeyError, not a zero, if absent
    flips = [e for e in events
             if e.get("type") == "person.attentive_flip"
             or e.get("event") == "person.attentive_flip"]
    opened = [e for e in flips if e.get("attentive") is True]
    closed = [e for e in flips if e.get("attentive") is False]
    return {
        "flips": len(flips),
        "episodes": len(opened),
        "closed": len(closed),
        "attentive_s": round(sum(float(e.get("prior_s") or 0.0) for e in closed), 3),
        "keys": len({e.get("key") for e in flips}),
    }


@pytest.mark.slow
@pytest.mark.replay
@pytest.mark.parametrize("name,frames", sorted(SEQUENCES.items()))
def test_the_recordings_attentive_episodes_survive_the_away_debounce(
        tmp_path, name, frames):
    """TASK 227 ACT TWO's check on the recordings: known attentive episodes
    survive the minimum away-time -- they are merged, never split, never
    erased, and the attentive time never shrinks."""
    seq = ARCHIVE / name
    if not seq.is_dir():
        pytest.skip(
            f"no recording at {seq} -- this gate runs on gx10-1, where the "
            f"sequences live outside the repo (CLAUDE.md's 5 MB rule).")
    if shutil.which("uv") is None:                         # pragma: no cover
        pytest.skip("no uv on PATH to build the overlay with")

    from perception.track import ATTENTION_AWAY_MIN_S

    watched = [seq / "manifest.jsonl", seq / "meta.json"]
    before_sha = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in watched}
    listing_before = sorted(p.name for p in seq.iterdir())

    arms: dict[str, dict] = {}
    for arm, override in (("before", _PRE_227_AWAY_MIN_S), ("after", None)):
        report = tmp_path / f"{name}-{arm}.json"
        derived = tmp_path / f"{name}-{arm}-derived"
        cmd = _replay_cmd(seq, report, derived, override)
        run = subprocess.run(cmd, capture_output=True, text=True,
                             timeout=TIMEOUT_S, cwd=str(UNIT.parents[1]),
                             env={**os.environ, "PERCEPTION_MINT_CROPS": "0"})
        assert run.returncode == 0, (
            f"[{arm}] `{' '.join(cmd)}` exited {run.returncode}\n"
            f"--- stdout tail ---\n{run.stdout[-2000:]}\n"
            f"--- stderr, whole ---\n{run.stderr}")
        #: THE ARTEFACT'S SIZE AND CONTENT BEFORE ITS EXIT CODE: an empty
        #: instrument exits 0, and e3b0c442 is the sha256 of nothing.
        assert report.is_file(), f"[{arm}] no report at {report}"
        raw = report.read_bytes()
        print(f"### MARKER 227-cone-agent replay {name} {arm}: report "
              f"{len(raw)} bytes sha16 "
              f"{hashlib.sha256(raw).hexdigest()[:16]}")
        assert len(raw) > 1000, f"[{arm}] report is {len(raw)} bytes"
        data = json.loads(raw)
        assert data["ticks"] > 0, data

        #: THE OVERRIDE TOOK, asserted and not assumed. The child prints the
        #: value it is running with; the AFTER arm runs the console script and
        #: so prints nothing, and its value is the tree's own.
        if override is not None:
            marker = f"ATTENTION_AWAY_MIN_S = {override}"
            assert marker in run.stdout, (
                f"[{arm}] the child never printed the override; "
                f"stdout tail:\n{run.stdout[-2000:]}")
        arms[arm] = data

    #: The recording is read-only input, on both arms.
    after_sha = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in watched}
    assert after_sha == before_sha, f"the replay changed the recording at {seq}"
    assert sorted(p.name for p in seq.iterdir()) == listing_before

    counts = {arm: count_attentive_episodes(data) for arm, data in arms.items()}
    print(f"### MARKER 227-cone-agent {name} ATTENTION_AWAY_MIN_S "
          f"{_PRE_227_AWAY_MIN_S} -> {ATTENTION_AWAY_MIN_S}: {counts}")

    b, a = counts["before"], counts["after"]

    #: A BLIND READ IS NOT A ZERO. If the pre-227 arm found no episodes at all
    #: there is nothing for this gate to say, and it says so rather than
    #: passing on two zeros.
    if b["episodes"] == 0:
        pytest.skip(
            f"{name} carries no attentive episode even at "
            f"ATTENTION_AWAY_MIN_S {_PRE_227_AWAY_MIN_S} "
            f"(flips {b['flips']}, keys {b['keys']}), so there is nothing "
            f"for the debounce to merge; the counts are printed above")

    #: THE ARM DECLARES ITS OWN COVERAGE, AND THIS IS NOT COSMETIC.
    #:
    #: Read on 2026-10-19 after the arm went green: `34-c3-one-person` carries
    #: ZERO attentive episodes (skipped above) and `34-c3-enter-dwell-leave`
    #: carries exactly ONE, which never closes (`closed` 0, so `attentive_s` 0
    #: on both sides). So on these two recordings:
    #:   * the MERGE property is NOT EXERCISED -- a merge needs two episodes
    #:     and a gap between them, and one episode cannot be merged into
    #:     anything. 1 -> 1 satisfies "merged, never split" vacuously;
    #:   * the ATTENTIVE-TIME property is NOT EXERCISED -- with no closing
    #:     edge, `attentive_s` is 0 either side and the clause compares 0
    #:     against 0.
    #: Only "never erased" (after >= 1) carries content here.
    #:
    #: THE RECORDINGS SIMPLY DO NOT CONTAIN THE SUBJECT, which is a fact about
    #: them and not a defect to fix -- there are two sequences on this box and
    #: neither holds a second episode. What WOULD be a defect is a green that
    #: hides it, so the arm prints its coverage and a reader of a pass sees
    #: which clauses were exercised. The evidence for the merge is elsewhere
    #: and is named rather than implied: the measured cut of his 31 live
    #: episodes (5 merged at 10 s, driven through the real tracker) and the
    #: unit arms in `tests/rules/test_perception_tracker.py`.
    merge_exercised = b["episodes"] >= 2
    time_exercised = b["closed"] >= 1
    print(f"### MARKER 227-cone-agent {name} COVERAGE: "
          f"merge {'exercised' if merge_exercised else 'NOT EXERCISED'} "
          f"(before {b['episodes']} episode(s); a merge needs 2), "
          f"attentive-time {'exercised' if time_exercised else 'NOT EXERCISED'} "
          f"(before {b['closed']} closed episode(s))")

    #: 1. MERGED, NEVER SPLIT.
    assert a["episodes"] <= b["episodes"], (
        f"the debounce SPLIT episodes on {name}: "
        f"{b['episodes']} -> {a['episodes']}")

    #: 2. NEVER ERASED. The recordings' known attention survives: a person who
    #: looked at the robot still produces an episode.
    assert a["episodes"] >= 1, (
        f"the debounce erased every attentive episode on {name}: "
        f"{b['episodes']} -> 0")

    #: 3. THE ATTENTIVE TIME DOES NOT SHRINK -- only where there is any. The
    #: flag is held longer by the debounce and never less, so the summed
    #: episode length can only rise. Measured on the CLOSED episodes, which is
    #: what `prior_s` reports; guarded on `time_exercised` so the clause is
    #: skipped out loud rather than comparing 0 against 0 and reading as
    #: passed (neither recording closes an episode today).
    if time_exercised:
        assert a["attentive_s"] >= b["attentive_s"] - 0.125, (
            f"the debounce lost attentive time on {name}: "
            f"{b['attentive_s']} s -> {a['attentive_s']} s")

    #: 4. ACT ONE RODE THE SAME RUN. The ratio is on the flip rows and the
    #: distribution is on the persons block, measured on real frames rather
    #: than a fixture -- and a row that carries the keys with nothing in them
    #: would pass a presence check, so the values are read.
    after_events = [e for e in arms["after"]["events"]
                    if e.get("type") == "person.attentive_flip"
                    or e.get("event") == "person.attentive_flip"]
    assert after_events, "no flip row on the after arm to read act one off"
    for row in after_events:
        assert row["version"] == 2, row
        assert row["yaw_median"] is not None, row
        assert (row["prior_yaw_median"] is None) == (row["prior_yaw_n"] == 0), (
            f"ABSENT and 0.0 are not distinguishable on this row: {row}")
    persons = arms["after"]["persons"]["counters"]
    assert persons["yaw_n"] > 0, (
        f"the yaw distribution is empty on a recording of a face: {persons}")
    bands = {k: v for k, v in persons.items() if k.startswith("yaw_")
             and k != "yaw_n"}
    assert sum(bands.values()) == persons["yaw_n"], (persons["yaw_n"], bands)
    print(f"### MARKER 227-cone-agent {name} yaw distribution: "
          f"n={persons['yaw_n']} {bands}")


# =====================================================================
# TASK 229: THE REPLAY ARM, AND WHAT A REPLAY CAN AND CANNOT SAY
#
# BRIEF 229 step 3 asks for "the replay arm on gx10-1 (perception is in the
# span)". IT CANNOT EXERCISE THE BACKOFF, and saying so is the point of this
# block rather than something to discover from a green run.
#
# `--replay` does not use `HeadFetcher` at all: `tick.py:_replay` builds
# `HeadIngest(config, fetcher=ReplayFetcher(seq, clock), clock=clock.mono)`,
# and `ReplayFetcher.fetch` reads a row from the manifest. There is no socket,
# no `ConnectionRefusedError`, no `TimeoutError`, and therefore no outage and
# no backoff. An arm here asserting "the backoff held" would be asserting it
# about a code path the replay never enters -- a green that means nothing.
#
# WHAT THE REPLAY IS THE RIGHT INSTRUMENT FOR, and it is not small: 229 adds a
# FIFTH `FetchResult.kind`, a branch to `CameraHealth.observe`, a branch to
# `PerceptionTick._count`, a new top-level key on every `tick_summary`, and a
# new method contract every fetcher must answer. The replay runs the real
# tick, the real health, the real counters and the real summary row over 370
# and 682 recorded frames. So the arm is a REGRESSION arm: the recorded
# sequences still replay clean, their rules still pass, and the new counter is
# on their summary rows with the values a replay should produce.
#
# IT ALREADY CAUGHT ITS DEFECT, BEFORE IT RAN. `head_fetch_snapshot()` asks
# the fetcher for three methods; `ReplayFetcher` had none of them, so
# `summary_row()` would have raised `AttributeError` on the first summary of
# every replay. Found by reading which fetcher `--replay` installs rather than
# by watching this go red -- recorded here because the next person to add a
# field to that row will reach for the live fetcher and forget this one.
#
# WHAT MAKES THIS FAIL: the sequence not replaying clean (the sibling arm's
# own conditions), the `head_fetch` block missing or mis-keyed on the summary
# row, or its values disagreeing with what a replay must produce -- `skipped`
# 0 and no outage, because a replay declines nothing and has nothing to back
# off from.
# =====================================================================


@pytest.mark.slow
@pytest.mark.replay
@pytest.mark.parametrize("name,frames", sorted(SEQUENCES.items()))
def test_the_recorded_sequences_carry_the_head_fetch_counter(
        tmp_path, name, frames):
    """TASK 229's regression arm: the recordings still replay clean with the
    fifth fetch kind and the new counter, and the counter is on their rows."""
    seq = ARCHIVE / name
    if not seq.is_dir():
        pytest.skip(
            f"no recording at {seq} -- this gate runs on gx10-1, where the "
            f"sequences live outside the repo (CLAUDE.md's 5 MB rule).")
    if shutil.which("uv") is None:                         # pragma: no cover
        pytest.skip("no uv on PATH to build the overlay with")

    from perception.row_keys import (
        TICK_HEAD_ATTEMPTS,
        TICK_HEAD_BACKOFF_S,
        TICK_HEAD_FAIL_CLASS,
        TICK_HEAD_FAILURES,
        TICK_HEAD_FETCH,
        TICK_HEAD_FETCH_WRITES,
        TICK_HEAD_OUTAGE_S,
        TICK_HEAD_OUTAGE_SINCE,
        TICK_HEAD_SKIPPED,
    )

    watched = [seq / "manifest.jsonl", seq / "meta.json"]
    before = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in watched}
    listing_before = sorted(p.name for p in seq.iterdir())

    report = tmp_path / f"{name}-229.json"
    derived = tmp_path / f"{name}-229-derived"
    cmd = ([*UV_RUN_OFFLINE, *_overlay(), "perception-tick",
            "--replay", str(seq), "--assert-rules", "--report", str(report),
            "--derived-dir", str(derived)])
    run = subprocess.run(cmd, capture_output=True, text=True, timeout=TIMEOUT_S,
                         cwd=str(UNIT.parents[1]),
                         env={**os.environ, "PERCEPTION_MINT_CROPS": "0"})

    assert {p.name: hashlib.sha256(p.read_bytes()).hexdigest()
            for p in watched} == before, f"the replay changed {seq}"
    assert sorted(p.name for p in seq.iterdir()) == listing_before

    verdict = _stderr_verdict(run.stderr, tmp_path / f"{name}-229.stderr.txt")
    assert run.returncode == 0, (
        f"`{' '.join(cmd)}` exited {run.returncode}\n" + (verdict or "stderr clean"))
    assert not verdict, verdict

    #: THE ARTEFACT'S SIZE AND CONTENT BEFORE ITS EXIT CODE.
    assert report.is_file(), f"no report at {report}"
    raw = report.read_bytes()
    print(f"### MARKER 227-cone-agent replay 229 {name}: report {len(raw)} bytes "
          f"sha16 {hashlib.sha256(raw).hexdigest()[:16]}")
    assert len(raw) > 1000, f"report is {len(raw)} bytes"
    data = json.loads(raw)
    assert data["ticks"] > 0, data

    failed = {c["name"]: c.get("detail") for c in data["checks"]
              if c.get("status") == "fail"}
    assert not failed, failed
    assert data["room"]["counters"]["entity_writes"] > 0, "the run saw nobody"

    #: THE REPORT'S EMBEDDED `summary` IS A POST-RUN FRESH WINDOW, and that is
    #: the whole lesson of this arm's first red.
    #:
    #: `_replay` calls `tick.run(...)`, whose `finally` writes the last summary
    #: and then replaces `WindowCounters`; the report's `"summary":
    #: tick.summary_row()` in `tick.py`'s `_replay` is called AFTER that. So every
    #: window-scoped field on it reads empty -- measured on a 559-tick replay:
    #: `ticks` 0, `frames_in` 0, `window_s` 0.0, `stages` {}. That has been
    #: true since the report existed and is not a 229 defect.
    #:
    #: THE FIRST CUT OF THIS ARM ASSERTED `attempts > 0` ON THAT ROW. It went
    #: red in the receipt, correctly: it was asking a row that carries no
    #: window for a count, the same way asking it for `ticks` would. The row to
    #: read is the one the replay WROTE.
    summary = data["summary"]
    assert TICK_HEAD_FETCH in summary, sorted(summary)
    block = summary[TICK_HEAD_FETCH]
    assert set(block) == set(TICK_HEAD_FETCH_WRITES), (
        f"the writer's keys and the declared set disagree: {sorted(block)}")
    assert summary["ticks"] == 0, (
        "this row is expected to be a post-run fresh window; if `ticks` is no "
        "longer 0 the report's assembly has moved and the three counters "
        f"below should be read instead of pinned at 0: {summary['ticks']}")
    for key in (TICK_HEAD_ATTEMPTS, TICK_HEAD_SKIPPED, TICK_HEAD_FAILURES):
        assert block[key] == 0, (
            f"{key} on the embedded summary should be 0 for the same reason "
            f"`ticks` is: {block}")

    #: THE GAUGES ARE NOT WINDOW-SCOPED AND DO SURVIVE, so they are the part of
    #: this row that carries a fact: a replay has no outage and no backoff.
    assert block[TICK_HEAD_BACKOFF_S] == 0.0, block
    assert block[TICK_HEAD_FAIL_CLASS] is None, block
    assert block[TICK_HEAD_OUTAGE_SINCE] is None, block
    assert block[TICK_HEAD_OUTAGE_S] is None, block

    #: THE ROWS THE REPLAY ACTUALLY WROTE, which is what a census reads. They
    #: reach us as `LogLedger.append`'s own INFO lines (`--replay` forces the
    #: log sink), so the subprocess's stdout IS the ledger here.
    written = []
    for line in run.stdout.splitlines():
        match = re.search(r"ledger\[perception\] writer=\S+ (\{.*\})$", line)
        if match is None:
            continue
        try:
            row_json = json.loads(match.group(1))
        except json.JSONDecodeError:                       # pragma: no cover
            continue
        if row_json.get("event") == "tick_summary":
            written.append(row_json)
    assert written, (
        "no tick_summary row in the replay's own log output -- either the log "
        "sink changed or the run wrote no summary, and either way the counter "
        "below would be read off nothing")
    print(f"### MARKER 227-cone-agent replay 229 {name}: "
          f"{len(written)} tick_summary rows written")

    for row_json in written:
        hf = row_json[TICK_HEAD_FETCH]
        assert set(hf) == set(TICK_HEAD_FETCH_WRITES), sorted(hf)
        #: A replay attempts on every tick (it reads the manifest) and declines
        #: none. `skipped` above zero would mean the live fetcher's backoff had
        #: somehow reached the replay path.
        assert hf[TICK_HEAD_ATTEMPTS] > 0, row_json
        assert hf[TICK_HEAD_SKIPPED] == 0, row_json
        assert hf[TICK_HEAD_FAIL_CLASS] is None, row_json
        assert hf[TICK_HEAD_OUTAGE_SINCE] is None, row_json
        #: WITHIN ONE, NOT EXACT: `tick()` polls first and `_count`s last and
        #: the summary is written from `_publish` in between, so the tick that
        #: wrote the row has its fetch counted and its tick not. See
        #: `row_keys.TICK_HEAD_SKIPPED`.
        assert abs(hf[TICK_HEAD_ATTEMPTS] + hf[TICK_HEAD_SKIPPED]
                   - row_json["ticks"]) <= 1, row_json
        assert 0 <= hf[TICK_HEAD_FAILURES] <= hf[TICK_HEAD_ATTEMPTS], row_json
        print(f"###   ticks {row_json['ticks']:>5} window_s "
              f"{row_json['window_s']:>8}  head_fetch {hf}")

    #: AND THE EXACT IDENTITY, ACROSS THE PROCESS: the off-by-one cancels at
    #: every boundary, so the sums agree. This is the form a census should use
    #: and the form that would catch a counter drifting rather than slipping.
    assert (sum(r[TICK_HEAD_FETCH][TICK_HEAD_ATTEMPTS]
                + r[TICK_HEAD_FETCH][TICK_HEAD_SKIPPED] for r in written)
            == sum(r["ticks"] for r in written)), written

    #: AND NO CLOSING ROW: a replay has no outage, so `head_fetch_recovered`
    #: must never appear. This is the arm that would see the recovery record
    #: leaking out of a path that never had an outage.
    from perception.row_keys import HEAD_FETCH_RECOVERED

    events = [e for e in data["events"]
              if e.get("type") == HEAD_FETCH_RECOVERED
              or e.get("event") == HEAD_FETCH_RECOVERED]
    assert events == [], f"a replay produced a recovery row: {events}"

    print(f"### MARKER 227-cone-agent replay 229 {name} embedded summary "
          f"head_fetch (a post-run fresh window): {block}")
