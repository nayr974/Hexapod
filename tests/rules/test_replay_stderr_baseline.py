"""TASK 113: the replay gate's healthy-stderr assertion.

**THE GATE ITSELF CANNOT RUN ON THIS BOX** — no recordings, no CUDA module — so
this file drives the LOGIC with a baseline of its own. gx10-1 must drive the gate
once against a healthy replay and once against a planted line before it is
trusted, because only that box can produce the real string. Stated here rather
than left as an assumption: a green on gx10-2 says the verdict function is right
and says nothing about the constant.

WHY A LENGTH AND A SHA RATHER THAN A PATTERN. gx10-1's five full-stderr captures
from PASSING replays were byte-for-byte identical at 826 bytes, so the healthy
stderr of this replay is a FIXED STRING and anything else is novel BY
CONSTRUCTION -- no pattern list to maintain, and no new failure mode hiding
because nobody thought to grep for it. What it replaces is `run.stderr[-3000:]`,
a tail that looked the same on the healthy runs and on the 2026-09-28 segfault.
"""

from __future__ import annotations

import hashlib
import importlib.util as _u
import pathlib

_GATE = (pathlib.Path(__file__).resolve().parents[1] / "replay"
         / "test_perception_gate.py")
_spec = _u.spec_from_file_location("_replay_gate", _GATE)
_mod = _u.module_from_spec(_spec)
_spec.loader.exec_module(_mod)
_stderr_verdict = _mod._stderr_verdict

HEALTHY = "[ERROR] [nvjpeg2k] failed to load\n[ERROR] [nvtiff] failed to load\n"
SHA16 = hashlib.sha256(HEALTHY.encode()).hexdigest()[:16]
NBYTES = len(HEALTHY.encode())


def _verdict(text, tmp_path, baseline=None):
    return _stderr_verdict(text, tmp_path / "observed.txt",
                           expect_bytes=NBYTES, expect_sha16=SHA16,
                           baseline_file=baseline or tmp_path / "absent.txt")


def test_the_known_healthy_string_is_silent(tmp_path):
    """The whole point: a healthy run says nothing, so the assertion costs
    nothing on every green run."""
    assert _verdict(HEALTHY, tmp_path) == ""


def test_one_planted_line_is_caught_and_the_stderr_is_printed_WHOLE(tmp_path):
    """**THE CASE THE 3000-CHAR TAIL MISSED.** The planted line goes at the
    FRONT, where a tail would never have shown it -- which is exactly where the
    real one sat on 2026-09-28."""
    planted = "[ERROR] [nvimgcodec] Failed to retain CUDA primary context\n" + HEALTHY
    out = _verdict(planted, tmp_path)
    assert out, "a novel line must not be silent"
    assert f"{NBYTES} -> {len(planted.encode())} bytes" in out
    #: printed whole, not tailed, so the novel line is visible wherever it sits
    assert "Failed to retain CUDA primary context" in out
    assert "--- stderr, whole ---" in out


def test_a_line_REMOVED_is_caught_too(tmp_path):
    """A pattern list only catches lines it knows to look for. A fixed string
    also catches a line that STOPPED appearing -- a decoder that quietly began
    loading, say -- which no grep for known-bad would ever see."""
    assert _verdict("[ERROR] [nvtiff] failed to load\n", tmp_path)


def test_same_length_different_bytes_is_caught_by_the_sha(tmp_path):
    """Length alone is a weak check: a substituted line of equal length would
    pass it. The sha is what makes the string fixed rather than merely sized."""
    swapped = HEALTHY.replace("nvjpeg2k", "nvjpegXX")
    assert len(swapped.encode()) == NBYTES
    out = _verdict(swapped, tmp_path)
    assert out and "sha16" in out


def test_the_observed_stderr_is_written_to_a_file_for_the_reader(tmp_path):
    """The message is for the test runner; the file is for whoever looks
    afterwards. On 2026-09-28 the capture existed only because gx10-1 took it
    by hand."""
    _verdict("something else entirely\n", tmp_path)
    assert (tmp_path / "observed.txt").is_file()
    assert (tmp_path / "observed.txt").read_text() == "something else entirely\n"


def test_a_baseline_file_turns_the_report_into_a_DIFF(tmp_path):
    """With the baseline's CONTENT on disk the report is a diff rather than a
    dump. The content is NOT committed today -- it lives on gx10-1 -- so the
    gate prints the observed stderr whole instead, which at 826 bytes carries
    the same information. This asserts the better path works the moment the
    bytes are committed."""
    base = tmp_path / "healthy.txt"
    base.write_text(HEALTHY)
    out = _verdict("[ERROR] [nvimgcodec] novel\n" + HEALTHY, tmp_path, baseline=base)
    assert "--- diff against the baseline ---" in out
    assert "+[ERROR] [nvimgcodec] novel" in out


def test_the_message_says_a_version_bump_is_a_re_baseline_not_a_fault(tmp_path):
    """**A GATE THAT ALWAYS FAILS TRAINS THE PUSH PAST IT.** A decoder or driver
    upgrade legitimately changes this string, and the message must say so at the
    moment it fires, or the first person to meet it after an upgrade spends an
    hour on a diff that is really a version bump."""
    out = _verdict("anything\n", tmp_path)
    assert "deliberate re-baseline" in out
