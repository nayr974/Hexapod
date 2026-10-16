"""`tools/window_cost.py`: what a receipt window cost (193 step 7).

The tool is gx10-1's to run against a store; gx10-2 built it and has none, so
every arm here drives its `--self-test`, which seeds its own database. That is
the shape `bench/189/admission_correlation.py` took for the same reason, and
the reason is worth repeating: a script published unrun is a claim.
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
TOOL = REPO / "tools/window_cost.py"


def _run(*args: str):
    return subprocess.run([sys.executable, str(TOOL), *args],
                          capture_output=True, text=True, cwd=REPO)


def test_THE_SELF_TEST_PASSES_AND_EXERCISES_THE_DISCRIMINATOR():
    """**The fixture is built where a wrong reader and a right one differ.**

    Its window holds one of HIS turns and two the social layer wrote, so a bare
    `role='user'` reads 3 against his 1. A tidy fixture would have agreed with
    both readers, which is the "chosen where the old reader and the new one
    agree" fault -- and this is the exact predicate that made the quiet gate
    read 255 s of quiet when his last voice turn was 71 minutes old.
    """
    got = _run("--self-test")
    assert got.returncode == 0, got.stdout + got.stderr
    assert "1 of HIS turns against a bare role='user' of 3" in got.stdout
    assert "6 faculty passes eaten in the window, 7 all time" in got.stdout


def test_THE_COST_LINE_NAMES_BOTH_POPULATIONS():
    """198's finding: 24 inner-life ERROR passes sat inside four receipt
    windows -- six per window, the whole hourly budget -- while the cost line
    read "0 of his turns". The line was TRUE and measured the wrong
    population, so the fixed line carries both and says they are different."""
    out = _run("--self-test").stdout
    assert "of HIS turns," in out and "faculty pass(es) eaten at gate" in out
    assert "reachy-iv 6" in out, out
    assert "DIFFERENT populations" in out


def test_IT_PRINTS_ITS_QUERIES_AND_ITS_CONTROLS():
    """A count is reported with the query that produced it, and a zero is only
    a reading beside a non-zero control."""
    out = _run("--self-test").stdout
    assert out.count("query: ") >= 5, out
    assert "all-time ERROR runs at gate" in out
    assert "runs rows all time:" in out


def test_IT_REFUSES_WITHOUT_A_WINDOW_and_names_whose_tool_it_is():
    got = _run()
    assert got.returncode == 2
    assert "--start and --end are required" in got.stdout
    got = _run("--start", "2026-10-16T01:00:00", "--end", "2026-10-16T02:00:00",
               "--db", "/nonexistent/hexapod.db")
    assert got.returncode == 2
    assert "gx10-2 has no store and must never have one" in got.stdout


def test_THE_CALLER_IS_READ_FROM_gate_NOT_writer():
    """`runs.writer` is `brain.turn` on 14,025 of 14,037 rows and identifies
    nothing; `gate` carries `gates:not-voice`. Pinned on the source because
    the whole step turns on which column answers."""
    text = TOOL.read_text()
    assert 'NOT_VOICE_GATE = "gates:not-voice"' in text
    assert "AND gate = ?" in text
    assert "writer = ?" not in text, "the tool is filtering on writer, which names no caller"
