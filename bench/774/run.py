"""Brief 774's launcher, run on gx10-2: sends bench_interruptible.py to gx10-1 on
ssh stdin with `tools/benchguard.py`'s `preamble()` prepended, so the quiet
check's query (benchguard.LAST_TURN_SQL) has one copy. Its stdout is the run's
JSON; arguments pass through to the script.

    python3 bench/774/run.py --pairs 19 > bench/774/run-<UTC>.json
"""
import os
import shlex
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "tools"))
import benchguard  # noqa: E402

REMOTE_PY = "PYTHONDONTWRITEBYTECODE=1 /home/ryan/Repos/Hexapod/.venv/bin/python -"


def script() -> str:
    with open(os.path.join(HERE, "bench_interruptible.py")) as f:
        return benchguard.preamble() + f.read()


def main(argv: list[str]) -> int:
    remote = " ".join([REMOTE_PY, *(shlex.quote(a) for a in argv)])
    return subprocess.run(["ssh", "-o", "BatchMode=yes", benchguard.HOST, remote],
                          input=script(), text=True).returncode


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
