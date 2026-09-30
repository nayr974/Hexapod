"""Task 124's mutation audit: the console review's verified fixes.

Each mutant edits one file once, drops its bytecode, pushes its mtime forward
(CLAUDE.md: a same-length mutant in the same second otherwise runs the previous
compile), runs the affected suites, counts anchored FAILED/ERROR lines, and
restores the file; every file's sha256 is asserted identical at the end. The
unmutated run goes first and must be green.

    uv run --no-sync python bench/124/cloud/mutate.py
"""
import hashlib
import os
import pathlib
import re
import subprocess
import sys
import time

SUITES = ["tests/contract/test_console_danger.py", "tests/contract/test_console_people.py",
          "tests/contract/test_console_api.py", "tests/contract/test_console_spa.py"]
DG = "brain/src/brain/console/danger.py"
AP = "brain/src/brain/console/api.py"
VO = "brain/src/brain/console/voice.py"
UI = "console/index.html"

MUTANTS = [
    (DG, "H1: the wipe keeps the robot's facts about people",
     '"mind.", "curiosity.", "fact.", "enrolment.",', '"mind.", "curiosity.", "enrolment.",'),
    (AP, "M5: a retired row can be named",
     '        if str(row.get("retired_reason") or "").strip():',
     "        if False:"),
    (AP, "H2: a known name is given to another face",
     "            if label and label.casefold() == wanted and held and held != pid:",
     "            if False:"),
    (AP, "H2: the name is compared with case",
     "        wanted = name.casefold()", "        wanted = name"),
    (AP, "M3: a second wipe is launched",
     "        if api.wipe_launched is not None:", "        if False:"),
    (AP, "M1: the route writes no launch line",
     "        await asyncio.to_thread(danger.note_launch, api.wipe_log, unit)\n", ""),
    (DG, "M1: the verdict ignores a launch line",
     '              if line.startswith("begin ") or line.startswith("launch ")]',
     '              if line.startswith("begin ")]'),
    (DG, "M8: any running app is taken for this one",
     "            if seen_name[0] is not None and seen_name[0] != app:", "            if False:"),
    (AP, "M3: a second app restart runs",
     "        if api.app_restart_lock.locked():", "        if False:"),
    (VO, "M6: the speech box's 401 logs the console out",
     "        if status in (401, 403):", "        if False:"),
    (AP, "M4: unit actions block on the status timeout",
     '    rc, out, err = await api.systemctl([action, "--no-block", unit])',
     "    rc, out, err = await api.systemctl([action, unit])"),
    (AP, "sec L1: a non-ASCII token is a 500",
     '    return hmac.compare_digest(a.encode("utf-8"), b.encode("utf-8"))',
     "    return hmac.compare_digest(a, b)"),
    (UI, "M10: the page claims the robot was told",
     '      out.textContent = r.name + " is stored as the voice of turn " + r.turn_seq;',
     '      out.textContent = r.name + " for turn " + r.turn_seq + ", and the robot was told";'),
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
