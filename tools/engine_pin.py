#!/usr/bin/env python3
"""The live engine's container name, read from the brain's pin. Brief 399.

THE ONE SOURCE. Every script and unit that names the robot's live inference
engine reads it from `BRAIN_ENGINE_CONTAINER` in the brain's own env file
(`$BRAIN_ENV_FILE`, else `~/.config/hexapod/brain.env`, the file
`deploy/brain.service`'s `EnvironmentFile=` reads), never from a literal. 395
phase P is why: three tools spelled the Qwen container's name, so after a swap
a FULL receipt would have stopped nothing and its guard would have started the
old engine beside the new one, two engines on one box.

THE PARSER DOES NOT EXECUTE AND READS ONE NAME. The file holds secrets. This
reads the one key, by name, in the shape `tools/quiet_gate.py`'s
`read_env_file_key` and `deploy/wait-engine.sh` read a key (optional leading
whitespace, `KEY=value`, the LAST assignment wins, one layer of matching quotes
off, no interpolation). No other key's value and no line of the file is ever
printed; a diagnostic carries the path, the key name and counts.

THREE OUTCOMES, AND NO DEFAULT NAME:
  exit 0  the pin names a container; the name is the one line on stdout.
  exit 4  the pin is present and EMPTY: the brain's own meaning ("Empty
          disables the Docker read", `deploy/brain.env.example`), i.e. this box
          declares no engine. Nothing on stdout.
  exit 2  REFUSED: the file is unreadable, it has no `BRAIN_ENGINE_CONTAINER=`
          line, or the value is not a container name. Nothing on stdout; the
          reason on stderr. A caller that gets 2 refuses to run.

Usage: tools/engine_pin.py [--env-file PATH]
"""
from __future__ import annotations

import argparse
import os
import re
import sys

KEY = "BRAIN_ENGINE_CONTAINER"
DEFAULT_BRAIN_ENV_FILE = "~/.config/hexapod/brain.env"
#: Docker's own rule for a container name.
NAME_RE = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9_.-]*")

OK, REFUSED, DECLARED_NONE = 0, 2, 4


def default_env_file() -> str:
    return os.environ.get("BRAIN_ENV_FILE") or os.path.expanduser(DEFAULT_BRAIN_ENV_FILE)


def _unquote(value: str) -> str:
    for q in ('"', "'"):
        if len(value) >= 2 and value.startswith(q) and value.endswith(q):
            return value[1:-1]
    return value


def read_pin(path: str) -> tuple[int, str | None, str]:
    """`(outcome, name, detail)`. `detail` never carries a value but the pin's."""
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            lines = fh.read().splitlines()
    except OSError as exc:
        return REFUSED, None, f"{path}: UNREADABLE ({type(exc).__name__})"
    prefix = f"{KEY}="
    value, hits = None, 0
    for raw in lines:
        stripped = raw.lstrip(" \t")
        if stripped.startswith(prefix):
            hits += 1
            value = _unquote(stripped[len(prefix):].strip())
    if hits == 0:
        return REFUSED, None, f"{path}: no {KEY}= line in {len(lines)} lines"
    if not value:
        return DECLARED_NONE, None, (f"{path}: {KEY}= is EMPTY ({hits} assignment(s)): "
                                     "this box declares no engine")
    if not NAME_RE.fullmatch(value):
        return REFUSED, None, f"{path}: {KEY} is not a container name ({len(value)} chars)"
    return OK, value, f"{path}: {KEY}={value}, the last of {hits} assignment(s)"


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--env-file", default=None,
                   help="the brain's env file; default $BRAIN_ENV_FILE, else "
                        f"{DEFAULT_BRAIN_ENV_FILE}")
    args = p.parse_args(argv)
    outcome, name, detail = read_pin(args.env_file or default_env_file())
    if outcome == OK:
        print(name)
    elif outcome == REFUSED:
        print(f"engine_pin: REFUSED -- {detail}; no engine name is assumed", file=sys.stderr)
    else:
        print(f"engine_pin: {detail}", file=sys.stderr)
    return outcome


if __name__ == "__main__":
    raise SystemExit(main())
