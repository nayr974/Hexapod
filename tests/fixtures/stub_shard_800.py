"""BRIEF 800 (b): a STUB SHARD for `tools/test_shards.py`, standing where the
test runner would stand (`--pytest "<python> tests/fixtures/stub_shard_800.py"`).

It speaks the driver's half of `tools/pytest_shard.py`'s report (the JSON at
`$PYTEST_SHARD_REPORT`) and runs nothing: on `--collect-only` it reports one
test per `.py` path it was handed; as a shard it writes its OWN nice (from
`/proc/self/stat`, field 19) and I/O class (`ionice -p`: ioprio_get, which /proc
has no field for) to `$YIELD_RECORD_DIR/<pid>`, then reports each file passed.
"""
from __future__ import annotations

import json
import os
import pathlib
import subprocess
import sys


def _nice() -> int:
    raw = pathlib.Path("/proc/self/stat").read_text()
    return int(raw[raw.rindex(")") + 2:].split()[16])


def _io_class() -> str:
    out = subprocess.run(["ionice", "-p", str(os.getpid())], capture_output=True,
                         text=True, timeout=10).stdout
    return out.strip().split(":", 1)[0]


def _expand(argv: list[str]) -> list[str]:
    """pytest's `@file` (851: a shard's files come in an args file, one per
    line), so the stub reads the list the driver hands it as pytest does."""
    out: list[str] = []
    for a in argv:
        if a.startswith("@"):
            out += pathlib.Path(a[1:]).read_text(encoding="utf-8").splitlines()
        else:
            out.append(a)
    return out


def main(argv: list[str]) -> int:
    argv = _expand(argv)
    files = [a for a in argv if a.endswith(".py")]
    report = os.environ["PYTEST_SHARD_REPORT"]
    names = {pathlib.Path(f).name: str(pathlib.Path(f).resolve()) for f in files}
    doc = {"collected": {n: 1 for n in names}, "paths": names, "outcomes": {},
           "failed": [], "errors": [], "durations": {}, "deselected": 0, "exitstatus": 0}
    if "--collect-only" in argv and os.environ.get("YIELD_RECORD_COLLECT"):
        #: 804: the arm's one collection is a child too, and recorded as one
        record = pathlib.Path(os.environ["YIELD_RECORD_DIR"]) / f"collect-{os.getpid()}"
        record.write_text(f"{_nice()}\n{_io_class()}\n")
    if "--collect-only" not in argv:
        record = pathlib.Path(os.environ["YIELD_RECORD_DIR"]) / str(os.getpid())
        record.write_text(f"{_nice()}\n{_io_class()}\n")
        doc["outcomes"] = {"passed": len(names)}
    pathlib.Path(report).write_text(json.dumps(doc))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
