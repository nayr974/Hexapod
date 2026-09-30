"""Task 123's mutation audit: the seven brain swallow sites and the history fix.

Each mutant edits one file once, drops its bytecode, pushes its mtime forward
(CLAUDE.md: a same-length mutant in the same second otherwise runs the previous
compile), runs the affected suites, counts anchored FAILED/ERROR lines, and
restores the file; every file's sha256 is asserted identical at the end. The
unmutated run goes first and must be green.

    uv run --no-sync python bench/123/cloud/mutate.py
"""
import hashlib
import os
import pathlib
import re
import subprocess
import sys
import time

SUITES = ["tests/rules/test_brain_swallow_sites.py", "tests/rules/test_swallowed_exception.py",
          "tests/rules/test_gates.py", "tests/rules/test_history.py"]
HI = "brain/src/brain/context/history.py"
VA = "brain/src/brain/voice_admission.py"
GW = "brain/src/brain/gateway/gateway.py"
GT = "brain/src/brain/turn/gates.py"

MUTANTS = [
    (HI, "THE DEFECT: an unreadable boundary reads as day zero again",
     "        boundary = self.boundary_seq(unreadable=history.boundary_seq)",
     "        boundary = self.boundary_seq()"),
    (HI, "the boundary row is not written",
     "                self._swallowed(SWALLOWED_SITE_HISTORY_BOUNDARY, exc)",
     "                pass"),
    (VA, "the engine read writes no row",
     "            self._swallowed(SWALLOWED_SITE_ADMISSION_ENGINE, exc)", "            pass"),
    (VA, "the onset read writes no row",
     "            self._swallowed(SWALLOWED_SITE_ADMISSION_ONSET, exc)", "            pass"),
    (VA, "the rate limit is gone",
     "        if last is not None and now - last < SWALLOW_EVERY_S:",
     "        if False:"),
    (GW, "the ambient valve writes no row",
     "                self._swallowed(SWALLOWED_SITE_AMBIENT_HOLD, exc)", "                pass"),
    (GT, "the presence gate writes no row",
     "                self._swallowed(SWALLOWED_SITE_GATE_PRESENCE, exc)", "                pass"),
    (GT, "the rest gate writes no row",
     "                self._swallowed(SWALLOWED_SITE_GATE_REST, exc)", "                pass"),
    (GT, "the floor gate writes the presence site",
     "                self._swallowed(SWALLOWED_SITE_GATE_FLOOR, exc)",
     "                self._swallowed(SWALLOWED_SITE_GATE_PRESENCE, exc)"),
]


def run() -> int:
    argv = [sys.executable, "-m", "pytest", "-p", "no:randomly", "-rA", *SUITES]
    out = subprocess.run(argv, capture_output=True, text=True).stdout
    # A TEST verdict, `FAILED path::name` or `ERROR path::name`; never a bare
    # `^ERROR `, which also matches a captured log line (`ERROR    brain.app:`).
    return len(re.findall(r"^(FAILED|ERROR) \S+::", out, re.M))


def drop_pyc(path: pathlib.Path) -> None:
    cache = path.parent / "__pycache__"
    if cache.is_dir():
        for pyc in cache.glob(path.stem + ".*.pyc"):
            pyc.unlink()


def write(path: pathlib.Path, data: bytes) -> None:
    path.write_bytes(data)
    drop_pyc(path)
    t = time.time() + 2
    os.utime(path, (t, t))


files = {p: pathlib.Path(p).read_bytes() for p in {m[0] for m in MUTANTS}}
shas = {p: hashlib.sha256(b).hexdigest() for p, b in files.items()}
base = run()
print(f"unmutated: {base} failed")
assert base == 0, "the baseline is red; the audit proves nothing"
caught = 0
for path, name, a, b in MUTANTS:
    src = files[path].decode()
    assert src.count(a) == 1, (name, src.count(a))
    write(pathlib.Path(path), src.replace(a, b, 1).encode())
    n = run()
    caught += n > 0
    print(f"{'CAUGHT' if n else 'SURVIVED'} ({n} failed): {name}")
    write(pathlib.Path(path), files[path])
for p in files:
    assert hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest() == shas[p], p
print(f"{caught} of {len(MUTANTS)} caught; all {len(files)} files sha256-restored")
