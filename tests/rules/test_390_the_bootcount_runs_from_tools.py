"""BRIEF 390 (3): `tools/hexapod-bootcount.py` is the instrument, run from tools/.

The script came into the repo with brief 358; gx10-1's
`~/.local/bin/hexapod-bootcount.py` (2199 bytes, sha256 c0ba01fe..., read
2026-11-07) is the legacy copy and names this file as SOURCE. 390 gives the
script its command in the module header and an EMPTY known-lines list, and a
verdict per window, so a restart's step line reads `clean` or `NOT CLEAN`
rather than "ERROR 2 / WARNING 3 all known lines".

Run as a process, the way the route manual runs it, against a log fixture cut
from gx10-1's `brain.log` around the 2026-11-07 12:40:21Z restart (the five
lines, verbatim to 150 characters, and the INFO lines around them).
"""

from __future__ import annotations

import ast
import pathlib
import subprocess
import sys

REPO = pathlib.Path(__file__).resolve().parents[2]
SCRIPT = REPO / "tools" / "hexapod-bootcount.py"
FIXTURES = pathlib.Path(__file__).resolve().parent / "fixtures"

#: gx10-1 brain.log, 2026-11-07, lines 68294-68491 abridged (the traceback's
#: frames dropped; the lines with no stamp kept, since they inherit one).
BOOT_1240 = (FIXTURES / "390-boot-1240.log").read_text()

#: The same restart as 390 means it to read.
BOOT_CLEAN = (FIXTURES / "390-boot-clean.log").read_text()


def _run(tmp_path, text: str, *stamps: str) -> subprocess.CompletedProcess:
    log = tmp_path / "brain.log"
    log.write_text(text)
    return subprocess.run([sys.executable, str(SCRIPT), "--log", str(log), *stamps],
                          capture_output=True, text=True, check=False, cwd=tmp_path)


def test_the_five_lines_are_counted_and_none_of_them_is_known(tmp_path):
    """RED BEFORE 390: no verdict line; the step line called these known."""
    done = _run(tmp_path, BOOT_1240, "2026-11-07T12:40:21Z")
    assert done.returncode == 0, done.stderr
    lines = done.stdout.splitlines()
    assert lines[0].startswith("2026-11-07T12:40:21Z: window [12:40:21, +60s)")
    assert "WARNING 3  ERROR 2" in lines[0]
    #: BRIEF 503: the ten-minute window's lines follow; the first minute's
    #: verdict is its own line still.
    assert "2026-11-07T12:40:21Z: NOT CLEAN (5 line(s), none known)" in lines
    first = lines[:next(i for i, line in enumerate(lines) if ": ten minutes [" in line)]
    assert not any("outside the first minute" in line for line in first)


def test_a_clean_boot_reads_clean(tmp_path):
    done = _run(tmp_path, BOOT_CLEAN, "2026-11-08T09:00:00Z")
    assert done.returncode == 0, done.stderr
    assert "WARNING 0  ERROR 0" in done.stdout
    assert "2026-11-08T09:00:00Z: clean" in done.stdout.splitlines()
    #: ...and a naive stamp is still refused, as 358 built it.
    naive = _run(tmp_path, BOOT_CLEAN, "2026-11-08 09:00:00")
    assert naive.returncode == 2 and "not UTC-qualified" in naive.stderr


def test_the_known_lines_list_is_empty_and_the_command_is_in_the_header():
    tree = ast.parse(SCRIPT.read_text())
    doc = ast.get_docstring(tree) or ""
    assert ('python3 /home/ryan/Repos/Hexapod/tools/hexapod-bootcount.py '
            '"2026-11-07T12:40:21Z"') in doc
    assert "ssh ryan@192.168.88.1 'python3 /home/ryan/Repos/Hexapod/tools/" in doc
    known = [node for node in tree.body if isinstance(node, ast.AnnAssign)
             and getattr(node.target, "id", None) == "KNOWN_LINES"]
    assert len(known) == 1
    assert isinstance(known[0].value, ast.Tuple) and known[0].value.elts == []
