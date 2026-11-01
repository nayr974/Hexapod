"""Task 358: three tools tell the truth.

(a) `tools/window_receipt.sh` cites `four_gates.sh` by anchor text, never by a
    line number that drifts with every edit above it;
(b) `tools/brain_env_set.py --dedupe KEY` keeps the LAST assignment, prints
    line numbers and the key name only, backs the file up first, exits 2 when
    there is no duplicate;
(c) `tools/hexapod-bootcount.py` is in the repo and its one function counts a
    fixed log fixture by the parsed (or inherited) stamp.
"""

from __future__ import annotations

import datetime as dt
import importlib.util
import os
import pathlib
import re
import subprocess
import sys

import pytest

REPO = pathlib.Path(__file__).resolve().parents[1]

# ------------------------------------------------------------------ (a)


def test_window_receipt_cites_no_four_gates_line_number():
    text = (REPO / "tools" / "window_receipt.sh").read_text()
    hits = [n for n, line in enumerate(text.splitlines(), start=1)
            if re.search(r"four_gates\.sh:[0-9]", line)]
    assert hits == [], f"line-number citations of four_gates.sh at lines {hits}"
    # and the anchors it cites instead are really there, by their text
    gates = (REPO / "tools" / "four_gates.sh").read_text()
    for anchor in ("declared with no --window-minutes",
                   'OUTAGES="${OUTAGES:+$OUTAGES,}$1"',
                   "ALREADY HOLDS"):
        assert anchor in gates, f"four_gates.sh lost the anchor {anchor!r}"
        assert anchor in text, f"window_receipt.sh no longer cites {anchor!r}"


# ------------------------------------------------------------------ (b)

TOOL = REPO / "tools" / "brain_env_set.py"
SECRET = "sk-live-358-DO-NOT-PRINT-9a7c41e2"
OLDER = "sk-live-358-OLDER-ALSO-SECRET-55b0"


def _env(tmp_path: pathlib.Path, body: str) -> pathlib.Path:
    p = tmp_path / "brain.env"
    p.write_text(body)
    os.chmod(p, 0o600)
    return p


def _run(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(TOOL), *args],
                          capture_output=True, text=True, check=False)


def test_dedupe_keeps_the_last_prints_lines_and_name_never_a_value(tmp_path):
    body = (f"BRAIN_A=1\nSTT_SECOND_PASS_URL={OLDER}\nBRAIN_B=2\n"
            f"STT_SECOND_PASS_URL={SECRET}\nBRAIN_C=3\n")
    p = _env(tmp_path, body)
    before = p.read_bytes()

    r = _run("--dedupe", "STT_SECOND_PASS_URL", "--path", str(p))
    out = r.stdout + r.stderr
    assert r.returncode == 0, out
    for value in (SECRET, OLDER, "sk-live"):
        assert value not in out, "a value reached the output"
    assert "STT_SECOND_PASS_URL" in out
    assert re.search(r"lines 2, 4\b", out), out
    assert "keeping line 4" in out

    after = p.read_text()
    assert after == f"BRAIN_A=1\nBRAIN_B=2\nSTT_SECOND_PASS_URL={SECRET}\nBRAIN_C=3\n"
    assert (os.stat(p).st_mode & 0o777) == 0o600

    backups = sorted(tmp_path.glob("brain.env.*.bak"))
    assert len(backups) == 1, backups
    assert backups[0].read_bytes() == before, "the backup is the whole file, as it was"
    assert (os.stat(backups[0]).st_mode & 0o777) == 0o600
    assert re.fullmatch(r"brain\.env\.\d{8}T\d{6}Z\.bak", backups[0].name)
    assert str(backups[0]) in out


@pytest.mark.parametrize("body", [f"STT_SECOND_PASS_URL={SECRET}\nX=1\n", "X=1\n"])
def test_dedupe_refuses_one_assignment_or_none_with_exit_2(tmp_path, body):
    p = _env(tmp_path, body)
    r = _run("--dedupe", "STT_SECOND_PASS_URL", "--path", str(p))
    assert r.returncode == 2, r.stdout + r.stderr
    # the tool's own refusal, not argparse's usage exit
    expected = "1 time(s)" if "STT_SECOND_PASS_URL=" in body else "0 time(s)"
    assert f"assigned {expected}" in r.stdout, r.stdout + r.stderr
    assert "not duplicated" in r.stderr
    assert SECRET not in r.stdout + r.stderr
    assert p.read_text() == body
    assert list(tmp_path.glob("*.bak")) == []


def test_dedupe_dry_run_writes_nothing(tmp_path):
    body = f"K=a\nK={SECRET}\n"
    p = _env(tmp_path, body)
    r = _run("--dedupe", "K", "--path", str(p), "--dry-run")
    assert r.returncode == 0, r.stdout + r.stderr
    assert SECRET not in r.stdout + r.stderr
    assert p.read_text() == body
    assert list(tmp_path.glob("*.bak")) == []


# ------------------------------------------------------------------ (c)

BOOTCOUNT = REPO / "tools" / "hexapod-bootcount.py"


def _bootcount():
    spec = importlib.util.spec_from_file_location("hexapod_bootcount", BOOTCOUNT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


#: A fixed log, in the brain log's own shape. The window is DERIVED from its
#: first stamped line, never typed into the test.
JOURNAL = """\
uvicorn preamble with no stamp, before any stamp: skipped
2026-10-31 01:14:50,100 INFO brain: the old child is stopping
2026-10-31 01:14:56,000 INFO brain: boot
2026-10-31 01:14:56,500 WARNING gaze relay: stale
ERROR:    Cancel 1 running task(s), timeout graceful shutdown exceeded
2026-10-31 01:15:20,000 ERROR brain: shutdown did not finish inside its 3.0 s budget
2026-10-31 01:15:55,999 WARNING mind: mind_propose is not registered either
2026-10-31 01:15:56,000 WARNING outside the window by one millisecond
ERROR:    inherits the out-of-window stamp above
"""


def test_bootcount_counts_by_the_parsed_and_the_inherited_stamp():
    bc = _bootcount()
    lines = JOURNAL.splitlines(keepends=True)
    boot = bc.parse(lines[2])
    assert boot is not None and boot.tzinfo is not None
    name = boot.strftime("%Y-%m-%dT%H:%M:%SZ")
    windows = {name: bc.boot_stamp(name)}
    seen, hits = bc.count(lines, windows)
    assert seen[name] == 5, seen          # boot, warning, the inherited ERROR, error, warning
    assert len(hits[name]["WARNING"]) == 2
    assert len(hits[name]["ERROR"]) == 2
    assert any(h.startswith("ERROR:    Cancel") for h in hits[name]["ERROR"]), (
        "the untimestamped uvicorn line inherits the stamp beside it")
    assert not any("outside the window" in h or "out-of-window" in h
                   for h in hits[name]["WARNING"] + hits[name]["ERROR"])


def test_bootcount_wants_a_utc_qualified_stamp(tmp_path):
    bc = _bootcount()
    boot = bc.parse(JOURNAL.splitlines()[2])
    naive = boot.replace(tzinfo=None).isoformat(sep=" ")
    with pytest.raises(ValueError):
        bc.boot_stamp(naive)
    log = tmp_path / "brain.log"
    log.write_text(JOURNAL)
    assert bc.main([naive, "--log", str(log)]) == 2
    assert bc.main([(boot + dt.timedelta(0)).strftime("%Y-%m-%dT%H:%M:%SZ"),
                    "--log", str(log)]) == 0
